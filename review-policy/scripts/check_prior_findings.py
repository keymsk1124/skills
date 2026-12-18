#!/usr/bin/env python3
"""Ask Decision whether a commit range resolves each prior blocking finding.

Run it before requesting a re-review. Input: the prior findings as JSON (id,
summary, and optionally location and fix) and the diff from the commit that was
reviewed to the current commit. Output: one JSON object with a verdict per
finding (resolved, partial, unresolved or undetermined) on stdout. Exit status 1
means no finding received a verdict; continue with the ordinary re-review.
"""

import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import subprocess
import sys

SCRIPTS = Path(__file__).resolve().parent
THRESHOLD = 0.9
MAX_WAIT = 30
MARGIN = 30
PURPOSE = "prior-findings"
# Decision sorts option IDs by UTF-8 byte order and picks the first on an exact tie,
# so a tie falls to cannot_tell.
OPTIONS = {
    "resolved": "The diff removes the cause the finding describes at every place it names.",
    "partial": "The diff removes the cause in some places or cases the finding names and leaves others.",
    "unresolved": "The diff leaves the cause in place or does not touch the code the finding names.",
    "cannot_tell": "The diff does not show enough to tell, for example because the fix could lie outside it.",
}
RULES = (
    "The input is the diff from the commit that was reviewed to the current commit. "
    "Decide from the diff alone whether it resolves this prior finding. "
    "A fix that differs from the suggested one counts as resolved when it removes the cause the finding describes."
)
PARTIAL_VIEW = (
    " The input omits some changed files or hunks. "
    "Answer cannot_tell when the fix could lie in what is omitted."
)
LOCATION = re.compile(
    r"(?P<path>(?:[A-Za-z0-9_.@+~-]+/)*(?:\.[A-Za-z0-9_@+~-][A-Za-z0-9_.@+~-]*"
    r"|[A-Za-z0-9_@+~-][A-Za-z0-9_.@+~-]*\.[A-Za-z][A-Za-z0-9]*))"
    r"(?::(?P<lines>\d+(?:[-–]\d+)?(?:[・,、]\d+(?:[-–]\d+)?)*))?")
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
GENERATED = re.compile(
    r"(?:^|/)(?:package-lock\.json|pnpm-lock\.yaml|yarn\.lock|Cargo\.lock|Gemfile\.lock|poetry\.lock|"
    r"Package\.resolved|uv\.lock)$|\.min\.(?:js|css)$|\.map$")
SENSITIVE_PATH = re.compile(
    r"(?:^|/)(?:\.env(?:\..*)?|id_[a-z0-9]+|credentials(?:\..*)?|.*\.(?:pem|key|p12|pfx|keystore))$", re.I)
SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{36,}|github_pat_\w{40,}"
    r"|sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{35}|xox[abprs]-[A-Za-z0-9-]{10,}"
    r"|(?i:(?:api[_-]?key|secret|token|passw(?:or)?d)\s*[:=]\s*['\"][^'\"\s]{12,}['\"])")
OMIT_LIST = 40


@dataclass
class Hunk:
    old_start: int
    old_len: int
    new_start: int
    new_len: int
    text: str

    def counts(self):
        lines = self.text.splitlines()[1:]
        return (sum(line.startswith("+") for line in lines), sum(line.startswith("-") for line in lines))


@dataclass
class FileDiff:
    path: str = ""
    old_path: str = ""
    header: str = ""
    hunks: list = field(default_factory=list)
    binary: bool = False
    omitted: str = ""

    def counts(self):
        added = sum(hunk.counts()[0] for hunk in self.hunks)
        removed = sum(hunk.counts()[1] for hunk in self.hunks)
        return added, removed


@dataclass
class Finding:
    id: str
    summary: str
    location: str = ""
    fix: str = ""


def _name(value):
    value = value.split("\t")[0].strip()
    if value == "/dev/null":
        return ""
    return value[2:] if value[:2] in ("a/", "b/") else value


def parse_diff(text):
    """Split a unified diff into files and hunks."""
    files, current, hunk = [], None, None
    for line in text.splitlines(keepends=True):
        if line.startswith("diff --git "):
            match = re.match(r"diff --git a/(.*) b/(.*)$", line.rstrip("\n"))
            current = FileDiff(old_path=match[1] if match else "", path=match[2] if match else "", header=line)
            files.append(current)
            hunk = None
        elif current is None:
            continue
        elif HUNK.match(line):
            match = HUNK.match(line)
            hunk = Hunk(int(match[1]), int(match[2] or 1), int(match[3]), int(match[4] or 1), line)
            current.hunks.append(hunk)
        elif hunk is not None:
            hunk.text += line
        else:
            current.header += line
            if line.startswith("--- "):
                current.old_path = _name(line[4:]) or current.old_path
            elif line.startswith("+++ "):
                current.path = _name(line[4:]) or current.path
            elif line.startswith("rename from "):
                current.old_path = line[12:].strip()
            elif line.startswith("rename to "):
                current.path = line[10:].strip()
            elif line.startswith("Binary files ") or line.startswith("GIT binary patch"):
                current.binary = True
    for item in files:
        item.path = item.path or item.old_path
        item.old_path = item.old_path or item.path
    return files


def mark_omitted(files):
    """Keep binary, generated and secret-bearing files out of every request."""
    for item in files:
        text = "".join(hunk.text for hunk in item.hunks)
        if SENSITIVE_PATH.search(item.path) or SECRET.search(text):
            item.omitted = "sensitive"
        elif item.binary:
            item.omitted = "binary"
        elif GENERATED.search(item.path):
            item.omitted = "generated"


def parse_lines(spec):
    ranges = []
    for part in re.split(r"[・,、]", spec or ""):
        bounds = re.split(r"[-–]", part)
        if bounds[0].isdigit():
            low = int(bounds[0])
            ranges.append((low, int(bounds[-1]) if bounds[-1].isdigit() else low))
    return ranges


def locations(finding):
    """Return (path, line ranges) pairs named in the free-text location."""
    return [(re.sub(r"^(?:\./)+", "", m["path"]), parse_lines(m["lines"]))
            for m in LOCATION.finditer(finding.location)]


def same_path(left, right):
    left, right = left.strip("/"), right.strip("/")
    return bool(left and right) and (left == right or left.endswith("/" + right) or right.endswith("/" + left))


def matched_files(files, finding):
    found = set()
    for path, _ in locations(finding):
        found.update(index for index, item in enumerate(files)
                     if same_path(path, item.path) or same_path(path, item.old_path))
    return found


def near(hunk, ranges):
    for low, high in ranges:
        low, high = low - MARGIN, high + MARGIN
        for start, length in ((hunk.old_start, hunk.old_len), (hunk.new_start, hunk.new_len)):
            if start <= high and start + max(length, 1) - 1 >= low:
                return True
    return False


def select(files, finding):
    """Map file index to hunk indexes near the finding's location."""
    chosen = {}
    for path, ranges in locations(finding):
        for index, item in enumerate(files):
            if not (same_path(path, item.path) or same_path(path, item.old_path)):
                continue
            hunks = [i for i, hunk in enumerate(item.hunks) if not ranges or near(hunk, ranges)]
            chosen.setdefault(index, set()).update(hunks or range(len(item.hunks)))
    return chosen


def render(files, selection, label):
    """Format the selected hunks; list every other changed file by name."""
    parts, rest = [], []
    for index, item in enumerate(files):
        if item.omitted:
            rest.append(f"{item.path} ({item.omitted}, not shown)")
        elif selection is None or index in selection:
            hunks = item.hunks if selection is None else [item.hunks[i] for i in sorted(selection[index])]
            parts.append(item.header + "".join(hunk.text for hunk in hunks))
        else:
            added, removed = item.counts()
            rest.append(f"{item.path} (+{added} -{removed})")
    head = f"Diff {label}".strip() + (" (narrowed to the findings' locations)" if selection is not None else "")
    if rest:
        shown = rest[:OMIT_LIST] + ([f"and {len(rest) - OMIT_LIST} more"] if len(rest) > OMIT_LIST else [])
        head += "\nOther changed files, not shown: " + ", ".join(shown)
    return head + "\n\n" + "".join(parts)


def question(finding, partial):
    lines = [f"Prior finding {finding.id}: {finding.summary}"]
    if finding.location:
        lines.append(f"Location: {finding.location}")
    if finding.fix:
        lines.append(f"Suggested fix: {finding.fix}")
    lines.append(RULES + (PARTIAL_VIEW if partial else ""))
    return {"type": "choice", "instructions": "\n".join(lines), "criteria": dict(OPTIONS)}


def client():
    sys.path.insert(0, str(SCRIPTS.parents[1] / "decision-check/scripts"))
    try:
        import decision_check
    except ImportError:
        return None
    finally:
        sys.path.pop(0)
    return decision_check


def payload_for(findings, text, partial):
    return {"purpose": PURPOSE, "input": text,
            "questions": {f"q{i}": question(f, partial) for i, f in enumerate(findings)}}


def tokens(payload):
    decision = client()
    body = {"model": decision.MODEL, "input": payload["input"], "questions": payload["questions"]}
    return decision.estimate(body)


def ask(payload, *, max_wait=None):
    decision = client()
    if decision is None:
        return {"status": "unavailable", "reason": "missing_client"}
    return decision.decide(payload, max_wait=max_wait)


def fits(payload):
    return tokens(payload) <= client().MAX_INPUT


def pack(files, findings, label):
    """Group findings so that each request holds the union of their hunks within the limit."""
    groups, skipped = [], {}
    current, selection = [], {}
    for finding in findings:
        own = select(files, finding)
        if not own:
            skipped[finding.id] = "no_location" if not locations(finding) else "location_not_in_diff"
            continue
        merged = {i: set(h) for i, h in selection.items()}
        for index, hunks in own.items():
            merged.setdefault(index, set()).update(hunks)
        if current and fits(payload_for(current + [finding], render(files, merged, label), True)):
            current, selection = current + [finding], merged
            continue
        if current:
            groups.append((current, selection))
        if fits(payload_for([finding], render(files, own, label), True)):
            current, selection = [finding], own
        else:
            current, selection = [], {}
            skipped[finding.id] = "diff_too_large"
    if current:
        groups.append((current, selection))
    return groups, skipped


def undetermined(finding, reason, answer=None):
    entry = {"id": finding.id, "verdict": "undetermined", "reason": reason}
    if answer:
        entry.update(choice=answer["choice"], confidence=answer["confidence"])
    return entry


def verdict(finding, answer, threshold):
    choice, confidence = answer["choice"], answer["confidence"]
    if choice == "cannot_tell":
        return undetermined(finding, "cannot_tell", answer)
    if confidence < threshold:
        return undetermined(finding, "low_confidence", answer)
    return {"id": finding.id, "verdict": choice, "confidence": confidence}


def check(findings, diff_text, *, threshold=THRESHOLD, max_wait=MAX_WAIT, label="", asker=None):
    results = {}
    files = parse_diff(diff_text)
    if not files:
        reasons = {f.id: "empty_diff" for f in findings}
    elif client() is None:
        reasons = {f.id: "missing_client" for f in findings}
    else:
        reasons = {}
    mark_omitted(files)
    askable = []
    for finding in findings:
        if finding.id in reasons:
            continue
        if any(files[i].omitted for i in matched_files(files, finding)):
            reasons[finding.id] = "omitted_file"
        else:
            askable.append(finding)

    groups = []
    if askable:
        everything = payload_for(askable, render(files, None, label), any(f.omitted for f in files))
        if fits(everything):
            groups = [(askable, None)]
        else:
            groups, skipped = pack(files, askable, label)
            reasons.update(skipped)

    failure, requests = None, 0
    for group, selection in groups:
        if failure:
            reasons.update({f.id: failure for f in group})
            continue
        partial = selection is not None or any(f.omitted for f in files)
        payload = payload_for(group, render(files, selection, label), partial)
        result = (asker or ask)(payload, max_wait=max_wait)
        requests += 1
        if result.get("status") == "unavailable":
            reason = result["reason"]
            if reason == "split_required":
                reason = "diff_too_large"
            else:
                failure = reason
            reasons.update({f.id: reason for f in group})
            continue
        for index, finding in enumerate(group):
            answer = result["answers"][f"q{index}"]
            results[finding.id] = verdict(finding, {"choice": answer["choice"],
                                                    "confidence": answer["confidence"]}, threshold)

    entries = [results.get(f.id) or undetermined(f, reasons.get(f.id, "no_answer")) for f in findings]
    reason = failure or next((e["reason"] for e in entries if e["verdict"] == "undetermined"), "no_request")
    answered = [e for e in entries if e["id"] in results]
    return {
        "status": "ok" if answered else "unavailable",
        **({} if answered else {"reason": reason}),
        "threshold": threshold, "requests": requests, "findings": entries,
        "send_back": [e["id"] for e in entries if e["verdict"] == "unresolved"],
    }


def load_findings(text):
    data = json.loads(text)
    if isinstance(data, dict):
        data = data.get("findings")
    if not isinstance(data, list) or not data:
        raise ValueError("findings")
    findings, seen = [], set()
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("findings")
        ident, summary = str(item.get("id", "")).strip(), item.get("summary")
        where, fix = item.get("location", ""), item.get("fix", "")
        if isinstance(where, list):
            where = ", ".join(str(part) for part in where)
        if not ident or ident in seen or not isinstance(summary, str) or not summary.strip():
            raise ValueError("findings")
        if not isinstance(where, str) or not isinstance(fix, str):
            raise ValueError("findings")
        seen.add(ident)
        findings.append(Finding(ident, summary.strip(), where.strip(), fix.strip()))
    return findings


def git_diff(repo, base, head):
    if base.startswith("-") or head.startswith("-"):
        raise ValueError("revision")
    result = subprocess.run(
        ["git", "-C", str(repo), "-c", "core.quotepath=off", "diff", "--no-color", "--no-ext-diff",
         "--find-renames", "-U3", base, head, "--"],
        check=True, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    return result.stdout


def failed(reason, findings=()):
    return {"status": "unavailable", "reason": reason, "findings": [undetermined(f, reason) for f in findings],
            "send_back": []}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--findings", required=True, help="JSON file of prior findings, or - for stdin")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--diff", type=Path, help="unified diff file, or - for stdin")
    source.add_argument("--base", help="commit that was reviewed (with --head)")
    parser.add_argument("--head", help="current commit (with --base)")
    parser.add_argument("--repo", type=Path, default=Path("."), help="repository for --base/--head")
    parser.add_argument("--threshold", type=float, default=THRESHOLD, help="minimum confidence for a verdict")
    parser.add_argument("--max-wait", type=float, default=MAX_WAIT, help="seconds to wait per request")
    args = parser.parse_args(argv)
    if args.base and not args.head or not 0 <= args.threshold <= 1 or not args.max_wait >= 0:
        parser.error("use --head with --base, a threshold from 0 to 1, and a nonnegative --max-wait")
    try:
        text = sys.stdin.read() if args.findings == "-" else Path(args.findings).read_text(encoding="utf-8")
        findings = load_findings(text)
    except (OSError, ValueError, RecursionError):
        result = failed("invalid_findings")
    else:
        try:
            if args.base:
                diff, label = git_diff(args.repo, args.base, args.head), f"{args.base}..{args.head}"
            else:
                diff = sys.stdin.read() if str(args.diff) == "-" else args.diff.read_text(encoding="utf-8")
                label = ""
        except (OSError, ValueError, subprocess.SubprocessError):
            result = failed("diff_error", findings)
        else:
            result = check(findings, diff, threshold=args.threshold, max_wait=args.max_wait, label=label)
    print(json.dumps(result, ensure_ascii=False))
    return int(result["status"] == "unavailable")


if __name__ == "__main__":
    sys.exit(main())
