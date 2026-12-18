#!/usr/bin/env python3
"""Select the tests a change can affect, one Decision question per test.

select_tests.py [request.json]                  read a request (stdin by default), print the selection
select_tests.py --summarize-diff [change.patch] read a unified diff, print the `diff` object of a request
"""

import argparse
import json
from pathlib import Path
import re
import shlex
import string
import sys

SCRIPTS = Path(__file__).resolve().parent
MAX_QUESTIONS = 1000           # questions per Decision request
DIFF_TOKEN_SHARE = 0.5         # the shared input may use at most this share of a request
DEFAULT_MAX_WAIT = 30          # seconds one Decision request may wait for shared quota
THRESHOLD = 0.25               # select a test when the probability of impact reaches this
WIDE_FLOOR = 2                 # tests per group that a change mapped to every group still selects
LIMITS = {"headings": 12, "names": 30, "text": 160}
DECLARATION = re.compile(
    r"\b(?:func|fn|def|function|class|struct|enum|protocol|interface|trait|impl|extension|actor|"
    r"typealias|object|init)\b\s*(\w+)?")
HUNK = re.compile(r"^@@ .*? @@ ?(.*)$")
HUNK_LINES = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


class Invalid(Exception):
    """Carry the reason a request cannot be processed."""


def load_client():
    """Import the sibling decision-check client, or return None when it is not installed."""
    sys.path.insert(0, str(SCRIPTS.parents[1] / "decision-check/scripts"))
    try:
        import decision_check
    except ImportError:
        return None
    finally:
        sys.path.pop(0)
    return decision_check


def ask(client, payload, max_wait):
    return client.decide(payload, max_wait=max_wait)


# ---- diff summary -------------------------------------------------------------------------

def clip(text, size=LIMITS["text"]):
    text = " ".join(str(text).split())
    return text if len(text) <= size else text[:size - 1] + "…"


def summarize_diff(patch):
    """Reduce a unified diff to file names, hunk headings, declared names and changed line ranges."""
    files = []
    current = None
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            match = re.match(r"diff --git a/(.*) b/(.*)$", line)
            current = {"path": match.group(2) if match else line[11:], "status": "modified",
                       "headings": [], "names": [], "lines": []}
            files.append(current)
        elif current is None:
            continue
        elif line.startswith("new file mode"):
            current["status"] = "added"
        elif line.startswith("deleted file mode"):
            current["status"] = "deleted"
        elif line.startswith("rename to "):
            current["status"] = "renamed"
        elif line.startswith("@@"):
            header = HUNK.match(line)
            if header and header.group(1).strip():
                text = clip(header.group(1))
                if text not in current["headings"]:
                    current["headings"].append(text)
            span = HUNK_LINES.match(line)
            if span:
                start = int(span.group(1))
                current["lines"].append([start, start + max(int(span.group(2) or 1), 1) - 1])
        elif line[:1] in ("+", "-") and not line.startswith(("+++", "---")):
            for match in DECLARATION.finditer(line[1:]):
                name = match.group(1) or match.group(0).split()[0]
                if name not in current["names"]:
                    current["names"].append(name)
    return {"files": [{key: value for key, value in file.items() if value} for file in files]}


def render_diff(diff, level):
    """Render the shared input. Higher levels drop detail: names, headings, then trailing files."""
    files = diff["files"]
    if level >= 3:
        kept = max(1, len(files) >> (level - 2))
        lines = [f"Changed files ({len(files)}, first {kept} shown):"]
        files = files[:kept]
    else:
        lines = [f"Changed files ({len(files)}):"]
    for file in files:
        status = file.get("status", "modified")
        lines.append(f"- {file['path']}" + ("" if status == "modified" else f" ({status})"))
        if level < 2 and file.get("headings"):
            lines.append("  hunks: " + "; ".join(file["headings"][:LIMITS["headings"]]))
        if level < 1 and file.get("names"):
            lines.append("  names: " + ", ".join(file["names"][:LIMITS["names"]]))
    return "\n".join(lines)


# ---- request ------------------------------------------------------------------------------

def span(value):
    return (isinstance(value, list) and len(value) == 2 and all(type(n) is int for n in value)
            and 0 <= value[0] <= value[1])


def check(request):
    """Validate a request and return it with defaults applied."""
    if not isinstance(request, dict):
        raise Invalid("request must be an object")
    diff, tests = request.get("diff"), request.get("tests")
    if not isinstance(diff, dict) or not isinstance(diff.get("files"), list):
        raise Invalid("diff.files must be a list")
    for file in diff["files"]:
        if not isinstance(file, dict) or not isinstance(file.get("path"), str) or not file["path"]:
            raise Invalid("each diff file needs a path")
        if "lines" in file and not (isinstance(file["lines"], list) and all(span(r) for r in file["lines"])):
            raise Invalid("diff file lines must be a list of [first, last] pairs")
    if not isinstance(tests, list) or not all(isinstance(t, dict) for t in tests):
        raise Invalid("tests must be a list of objects")
    if any("lines" in t and not span(t["lines"]) for t in tests):
        raise Invalid("test lines must be a [first, last] pair")
    ids = [t.get("id") for t in tests]
    if not all(isinstance(i, str) and i for i in ids) or len(set(ids)) != len(ids):
        raise Invalid("each test needs a unique string id")
    mapped = request.get("mapped")
    if mapped is not None and not (isinstance(mapped, list) and all(isinstance(g, str) for g in mapped)):
        raise Invalid("mapped must be a list of group names")
    template = request.get("arg_template", "{id}")
    if not isinstance(template, str):
        raise Invalid("arg_template must be a string")
    try:
        list(string.Formatter().parse(template))
        template.format(id="", name="", group="", file="")
    except (KeyError, IndexError, ValueError):
        raise Invalid("arg_template may use {id}, {name}, {group} and {file}") from None
    options = {}
    for key, default, kind in (("threshold", THRESHOLD, float), ("wide_floor", WIDE_FLOOR, int)):
        value = request.get(key, default)
        if type(value) is bool or not isinstance(value, (int, float)) or (kind is int and value != int(value)):
            raise Invalid(f"{key} must be a number")
        options[key] = kind(value)
    if not 0 <= options["threshold"] <= 1 or options["wide_floor"] < 0:
        raise Invalid("threshold ranges from 0 to 1 and wide_floor from 0")
    max_wait = request.get("max_wait", DEFAULT_MAX_WAIT)
    if type(max_wait) is bool or not isinstance(max_wait, (int, float)) or not 0 <= max_wait < 3600:
        raise Invalid("max_wait must be a number of seconds")
    purpose = request.get("purpose", "test-selection")
    if not isinstance(purpose, str) or not purpose.strip():
        raise Invalid("purpose must be a non-empty string")
    return {"diff": diff, "tests": tests, "mapped": mapped, "template": template,
            "purpose": purpose, "max_wait": max_wait, **options}


def same_path(left, right):
    left, right = (re.sub(r"^\./", "", p.replace("\\", "/")) for p in (left, right))
    return left == right or left.endswith("/" + right) or right.endswith("/" + left)


def changed_test_ids(req):
    """Tests the change edits. A changed test file selects all its tests, unless line ranges are known.

    With ranges for the file's changes and for each of its tests, only the tests whose lines changed
    are selected. A change outside every test (a helper, a property, an import) selects the whole file.
    """
    ids = set()
    for file in req["diff"]["files"]:
        group = [t for t in req["tests"]
                 if isinstance(t.get("file"), str) and same_path(t["file"], file["path"])]
        ranges = file.get("lines")
        if not group:
            continue
        if not ranges or any("lines" not in t for t in group):
            ids.update(t["id"] for t in group)
            continue
        touched = [[t for t in group if t["lines"][0] <= end and start <= t["lines"][1]]
                   for start, end in ranges]
        if any(not hits for hits in touched):
            ids.update(t["id"] for t in group)
        else:
            ids.update(t["id"] for hits in touched for t in hits)
    return ids


def is_wide(req):
    """True when the project's own mapping already sends the change to every test group."""
    groups = {t["group"] for t in req["tests"] if isinstance(t.get("group"), str)}
    mapped = req["mapped"]
    return bool(groups) and mapped is not None and ("*" in mapped or groups <= set(mapped))


def question(test):
    text = ("Could the change in the shared input alter behavior that this test verifies, so that the "
            f"test may newly fail? Test: {test['id']}")
    for key in ("name", "group", "file"):
        if isinstance(test.get(key), str) and test[key] and test[key] not in test["id"]:
            text += f" ({key}: {test[key]})"
    if test.get("description"):
        text += f". What it does: {clip(test['description'], 400)}"
    return {"type": "noul", "instructions": text}


def pack(client, text, items):
    """Split question items into requests that fit the client's size and count limits."""
    body = {"model": client.MODEL, "input": text, "questions": dict(items)}
    if len(items) <= MAX_QUESTIONS and client.estimate(body) <= client.MAX_INPUT:
        return [items]
    if len(items) == 1:
        raise client.Unavailable("split_required")
    middle = len(items) // 2
    return pack(client, text, items[:middle]) + pack(client, text, items[middle:])


def fit_diff(client, diff, room):
    for level in range(0, 7):
        text = render_diff(diff, level)
        if client.estimate({"model": client.MODEL, "input": text, "questions": {}}) <= room:
            return text
    raise client.Unavailable("split_required")


# ---- selection ----------------------------------------------------------------------------

def fields(test):
    return {key: test.get(key) or "" for key in ("id", "name", "group", "file")}


def result(req, source, chosen, scores=None, *, reason=None, requests=0, wide=False):
    """Assemble the output. `chosen` maps test id to the reason the test was selected."""
    selected, skipped = [], []
    for test in req["tests"]:
        entry = {"id": test["id"]}
        if scores and test["id"] in scores:
            entry["p"], entry["confidence"] = scores[test["id"]]
        if test["id"] in chosen:
            entry["why"] = chosen[test["id"]]
            selected.append(entry)
        else:
            skipped.append(entry)
    args = [req["template"].format(**fields(t)) for t in req["tests"] if t["id"] in chosen]
    return {
        "source": source, "fallback_reason": reason, "wide": wide, "threshold": req["threshold"],
        "counts": {"tests": len(req["tests"]), "selected": len(selected), "requests": requests},
        "selected": selected, "skipped": skipped, "args": args, "command": shlex.join(args),
    }


def fallback(req, reason, requests=0):
    """Return the project's own mapping when Decision cannot answer."""
    mapped, tests = req["mapped"], req["tests"]
    chosen = {t["id"]: "changed_test_file" for t in tests if t["id"] in changed_test_ids(req)}
    if mapped is None:
        chosen.update({t["id"]: "all" for t in tests if t["id"] not in chosen})
        source = "all"
    else:
        every = "*" in mapped
        chosen.update({t["id"]: "mapped" for t in tests
                       if t["id"] not in chosen and (every or t.get("group") in mapped)})
        source = "mapped"
    return result(req, source, chosen, reason=reason, requests=requests, wide=is_wide(req))


def choose(req, scores, wide):
    chosen = {tid: "changed_test_file" for tid in changed_test_ids(req)}
    for test in req["tests"]:
        if test["id"] not in chosen and scores[test["id"]][0] >= req["threshold"]:
            chosen[test["id"]] = "probability"
    if wide:
        groups = {}
        for test in req["tests"]:
            groups.setdefault(test.get("group"), []).append(test["id"])
        for ids in groups.values():
            for tid in sorted(ids, key=lambda i: -scores[i][0])[:req["wide_floor"]]:
                chosen.setdefault(tid, "wide_floor")
    return chosen


def select(request):
    req = check(request)
    wide = is_wide(req)
    if not req["tests"] or not req["diff"]["files"]:
        return result(req, "none", {}, wide=wide)
    client = load_client()
    if client is None:
        return fallback(req, "missing_client")
    try:
        text = fit_diff(client, req["diff"], int(client.MAX_INPUT * DIFF_TOKEN_SHARE))
        keyed = [(f"t{i}", question(t)) for i, t in enumerate(req["tests"])]
        requests = pack(client, text, keyed)
    except client.Unavailable as exc:
        return fallback(req, str(exc))
    scores, sent = {}, 0
    for items in requests:
        reply = ask(client, {"purpose": req["purpose"], "input": text, "questions": dict(items)},
                    req["max_wait"])
        if reply.get("status") == "unavailable":
            return fallback(req, reply.get("reason", "unavailable"), sent)
        sent += 1
        for key, _ in items:
            answer = reply["answers"][key]
            scores[req["tests"][int(key[1:])]["id"]] = (answer["noul"], answer["confidence"])
    return result(req, "decision", choose(req, scores, wide), scores, requests=sent, wide=wide)


def main(argv=None, stdin=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("file", nargs="?", type=Path, help="request or patch (default: stdin)")
    parser.add_argument("--summarize-diff", action="store_true", help="summarize a unified diff")
    args = parser.parse_args(argv)
    try:
        raw = args.file.read_text(encoding="utf-8") if args.file else (stdin or sys.stdin).read()
        if args.summarize_diff:
            output = summarize_diff(raw)
        else:
            output = select(json.loads(raw))
    except (OSError, ValueError, RecursionError, Invalid) as exc:
        print(json.dumps({"status": "invalid_request", "reason": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(output, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
