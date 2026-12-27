#!/usr/bin/env python3
"""Select the tests a change can affect, one Decision question per test.

select_tests.py [request.json]                  read a request (stdin by default), print the selection
select_tests.py --summarize-diff [change.patch] read a unified diff, print the `diff` object of a request
"""

import argparse
import json
import math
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
HEADER_PATHS = re.compile(r"^a/(.*) b/(.*)$")
ESCAPES = {"a": "\a", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v", '"': '"', "\\": "\\"}
FIELDS = ("id", "name", "group", "file")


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


def read_quoted(text):
    """Decode the C-style quoted name at the start of `text`; return it with the rest, or None."""
    out = bytearray()
    index = 1
    while index < len(text):
        char = text[index]
        if char == '"':
            return out.decode("utf-8", "replace"), text[index + 1:]
        if char == "\\" and index + 1 < len(text):
            index += 1
            char = text[index]
            if char in "01234567":
                digits = char
                while len(digits) < 3 and index + 1 < len(text) and text[index + 1] in "01234567":
                    index += 1
                    digits += text[index]
                out.append(int(digits, 8) & 0xFF)
            else:
                out += ESCAPES.get(char, char).encode()
        else:
            out += char.encode()
        index += 1
    return None


def header_path(rest):
    """Return the new-side path from the text after `diff --git `, or None when it cannot be read.

    Git quotes a name that holds control characters, quotes, backslashes or non-ASCII bytes
    (`core.quotePath`); each side is quoted on its own.
    """
    if rest.startswith('"'):
        first = read_quoted(rest)
        if first is None:
            return None
        second = first[1].lstrip()
    elif ' "b/' in rest:
        second = rest[rest.index(' "b/') + 1:]
    else:
        size = len(rest) - 5
        half = size // 2
        if (size % 2 == 0 and half > 0 and rest.startswith("a/")
                and rest[2 + half:2 + half + 3] == " b/" and rest[2:2 + half] == rest[-half:]):
            return rest[-half:]
        match = HEADER_PATHS.match(rest)
        return match.group(2) if match else None
    if second.startswith('"'):
        quoted = read_quoted(second)
        second = quoted[0] if quoted else None
    if second is None:
        return None
    return second[2:] if second.startswith("b/") else second


def summarize_diff(patch):
    """Reduce a unified diff to file names, hunk headings, declared names and changed line ranges.

    `lines` holds the line ranges the change adds or rewrites in the new file; a hunk that only
    deletes lines adds none.
    """
    files = []
    current = None
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            current = {"path": header_path(line[11:]) or line[11:], "status": "modified",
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
            count = int(span.group(2) or 1) if span else 0
            if count > 0:
                start = int(span.group(1))
                current["lines"].append([start, start + count - 1])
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


def number(request, key, default):
    """Return a finite number from the request, or raise Invalid."""
    value = request.get(key, default)
    if type(value) is bool or not isinstance(value, (int, float)) or (
            isinstance(value, float) and not math.isfinite(value)):
        raise Invalid(f"{key} must be a finite number")
    return value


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
        for key in ("headings", "names"):
            if key in file and not (isinstance(file[key], list) and all(isinstance(v, str) for v in file[key])):
                raise Invalid(f"diff file {key} must be a list of strings")
        if "status" in file and not isinstance(file["status"], str):
            raise Invalid("diff file status must be a string")
    if not isinstance(tests, list) or not all(isinstance(t, dict) for t in tests):
        raise Invalid("tests must be a list of objects")
    for test in tests:
        for key in ("name", "group", "file", "description"):
            if test.get(key) is not None and not isinstance(test[key], str):
                raise Invalid(f"test {key} must be a string")
    ids = [t.get("id") for t in tests]
    if not all(isinstance(i, str) and i for i in ids):
        raise Invalid("each test needs a unique string id")
    known = set(ids)
    if len(known) != len(ids):
        raise Invalid("each test needs a unique string id")
    required = request.get("required_ids", [])
    if not isinstance(required, list) or not all(
            isinstance(i, str) and i in known for i in required):
        raise Invalid("required_ids must be a list of known test ids")
    mapped = request.get("mapped")
    if mapped is not None and not (isinstance(mapped, list) and all(isinstance(g, str) for g in mapped)):
        raise Invalid("mapped must be a list of group names")
    template = request.get("arg_template", "{id}")
    if not isinstance(template, str):
        raise Invalid("arg_template must be a string")
    try:
        parsed = list(string.Formatter().parse(template))
    except ValueError:
        raise Invalid("arg_template has an unmatched brace") from None
    if any(field is not None and (field not in FIELDS or spec or conversion)
           for _, field, spec, conversion in parsed):
        raise Invalid("arg_template may use the plain fields {id}, {name}, {group} and {file}")
    threshold = number(request, "threshold", THRESHOLD)
    wide_floor = number(request, "wide_floor", WIDE_FLOOR)
    if not 0 <= threshold <= 1:
        raise Invalid("threshold ranges from 0 to 1")
    if wide_floor < 0 or wide_floor != int(wide_floor):
        raise Invalid("wide_floor must be a whole number from 0")
    max_wait = number(request, "max_wait", DEFAULT_MAX_WAIT)
    if not 0 <= max_wait < 3600:
        raise Invalid("max_wait ranges from 0 to under 3600 seconds")
    purpose = request.get("purpose", "test-selection")
    if not isinstance(purpose, str) or not purpose.strip():
        raise Invalid("purpose must be a non-empty string")
    return {"diff": diff, "tests": tests, "mapped": mapped,
            "required_ids": list(dict.fromkeys(required)),
            "template": template, "purpose": purpose, "max_wait": max_wait,
            "threshold": float(threshold), "wide_floor": int(wide_floor)}


def same_path(left, right):
    left, right = (re.sub(r"^\./", "", p.replace("\\", "/")) for p in (left, right))
    return left == right or left.endswith("/" + right) or right.endswith("/" + left)


def changed_test_ids(req):
    """Ids of the tests in every changed file that holds tests: the change edits the tests themselves."""
    paths = [file["path"] for file in req["diff"]["files"]]
    return {t["id"] for t in req["tests"]
            if isinstance(t.get("file"), str) and any(same_path(t["file"], path) for path in paths)}


def required_ids(req):
    """Ids the caller marked as required: always selected, whatever Decision answers."""
    return set(req["required_ids"])


def group_of(test):
    return test.get("group") or None


def is_wide(req):
    """True when the project's own mapping already sends the change to every test group."""
    mapped = req["mapped"]
    if mapped is None:
        return False
    groups = {group_of(t) for t in req["tests"]} - {None}
    return "*" in mapped or bool(groups) and groups <= set(mapped)


def question(test):
    text = ("Could the change in the shared input alter behavior that this test verifies, so that the "
            f"test may newly fail? Test: {test['id']}")
    for key in ("name", "group", "file"):
        if isinstance(test.get(key), str) and test[key] and test[key] not in test["id"]:
            text += f" ({key}: {test[key]})"
    if test.get("description"):
        text += f". What it does: {clip(test['description'], 400)}"
    return {"type": "noul", "instructions": text}


def estimate(client, body):
    try:
        return client.estimate(body)
    except ValueError:
        raise client.Unavailable("invalid_image_budget") from None


def pack(client, text, items):
    """Split question items into requests that fit the client's size and count limits."""
    body = {"model": client.MODEL, "input": text, "questions": dict(items)}
    if len(items) <= MAX_QUESTIONS and estimate(client, body) <= client.MAX_INPUT:
        return [items]
    if len(items) == 1:
        raise client.Unavailable("split_required")
    middle = len(items) // 2
    return pack(client, text, items[:middle]) + pack(client, text, items[middle:])


def fit_diff(client, diff, room):
    for level in range(0, 7):
        text = render_diff(diff, level)
        if estimate(client, {"model": client.MODEL, "input": text, "questions": {}}) <= room:
            return text
    raise client.Unavailable("split_required")


# ---- selection ----------------------------------------------------------------------------

def fields(test):
    return {key: test.get(key) or "" for key in FIELDS}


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


def fallback(req, reason, requests=0, changed=None):
    """Return the project's own mapping when Decision cannot answer."""
    mapped, tests = req["mapped"], req["tests"]
    if changed is None:
        changed = changed_test_ids(req)
    required = required_ids(req)
    chosen = {}
    for test in tests:
        tid = test["id"]
        if tid in required:
            chosen[tid] = "required"
        elif tid in changed:
            chosen[tid] = "changed_test_file"
    if mapped is None:
        chosen.update({t["id"]: "all" for t in tests if t["id"] not in chosen})
        source = "all"
    else:
        every = "*" in mapped
        chosen.update({t["id"]: "mapped" for t in tests
                       if t["id"] not in chosen and (every or group_of(t) in mapped)})
        source = "mapped"
    return result(req, source, chosen, reason=reason, requests=requests, wide=is_wide(req))


def choose(req, scores, wide, changed=None):
    if changed is None:
        changed = changed_test_ids(req)
    required = required_ids(req)
    chosen = {}
    for test in req["tests"]:
        tid = test["id"]
        if tid in required:
            chosen[tid] = "required"
        elif tid in changed:
            chosen[tid] = "changed_test_file"
    for test in req["tests"]:
        tid = test["id"]
        if tid not in chosen and tid in scores and scores[tid][0] >= req["threshold"]:
            chosen[tid] = "probability"
    if wide:
        every = "*" in req["mapped"]
        groups = {}
        for test in req["tests"]:
            groups.setdefault(group_of(test), []).append(test)
        fixed = required | changed if required else set()
        for group, members in groups.items():
            if every or group in req["mapped"]:
                if required:
                    need = max(0, req["wide_floor"] - sum(
                        1 for test in members if test["id"] in fixed))
                    candidates = [test for test in members if test["id"] in scores]
                else:
                    need = req["wide_floor"]
                    candidates = members
                for test in sorted(candidates, key=lambda t: -scores[t["id"]][0])[:need]:
                    chosen.setdefault(test["id"], "wide_floor")
    return chosen


def select(request):
    req = check(request)
    wide = is_wide(req)
    required = required_ids(req)
    if not req["tests"]:
        return result(req, "none", {}, wide=wide)
    if not req["diff"]["files"]:
        return result(req, "none", {t["id"]: "required" for t in req["tests"]
                                    if t["id"] in required}, wide=wide)
    changed = changed_test_ids(req)
    fixed = {}
    if required:
        for test in req["tests"]:
            tid = test["id"]
            if tid in required:
                fixed[tid] = "required"
            elif tid in changed:
                fixed[tid] = "changed_test_file"
        if len(fixed) == len(req["tests"]):
            return result(req, "none", fixed, wide=wide)
    client = load_client()
    if client is None:
        return fallback(req, "missing_client", changed=changed)
    try:
        text = fit_diff(client, req["diff"], int(client.MAX_INPUT * DIFF_TOKEN_SHARE))
        keyed = [(f"t{i}", question(t)) for i, t in enumerate(req["tests"])
                 if t["id"] not in fixed]
        requests = pack(client, text, keyed)
    except client.Unavailable as exc:
        return fallback(req, str(exc), changed=changed)
    scores, sent = {}, 0
    for items in requests:
        reply = ask(client, {"purpose": req["purpose"], "input": text, "questions": dict(items)},
                    req["max_wait"])
        if reply.get("status") == "unavailable":
            return fallback(req, reply.get("reason", "unavailable"), sent, changed=changed)
        sent += 1
        for key, _ in items:
            answer = reply["answers"][key]
            scores[req["tests"][int(key[1:])]["id"]] = (answer["noul"], answer["confidence"])
    return result(req, "decision", choose(req, scores, wide, changed=changed),
                  scores, requests=sent, wide=wide)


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
