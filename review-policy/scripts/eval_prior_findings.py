#!/usr/bin/env python3
"""Measure how well check_prior_findings.py agrees with recorded re-review verdicts.

Cases file: one JSON object per line.

    {"id": "c1", "repo": "/path/to/repository", "base": "<reviewed sha>", "head": "<current sha>",
     "findings": [{"id": "F1", "summary": "...", "location": "a.py:10", "fix": "..."}],
     "expected": {"F1": "resolved"}}

`expected` holds the recorded verdict per finding: resolved, partial or unresolved.
Findings without an entry are not scored. Keep the cases file and the cache outside the
repository: both derive from private records. The report holds counts only.

The cache maps a hash of each request to Decision's answer, so a second run, or another
threshold, costs no calls. `--max-calls` stops the run before it exceeds the quota you set.
`--reverse` swaps base and head and expects every finding to come back unresolved: a
control that checks the script does not simply answer "resolved".
"""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import check_prior_findings as pre

NOT_RESOLVED = ("partial", "unresolved")
LABELS = ("resolved", "partial", "unresolved")


class Asker:
    """Answer requests from the cache; call Decision for the rest, up to a limit."""

    def __init__(self, path, max_calls, dry_run):
        self.path, self.max_calls, self.dry_run = path, max_calls, dry_run
        self.cache = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        self.calls, self.blocked, self.hits, self.pending = 0, 0, set(), set()

    def __call__(self, payload, *, max_wait=None):
        key = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        if key in self.cache:
            self.hits.add(key)
            return self.cache[key]
        if self.dry_run:
            self.pending.add(key)
            return {"answers": {name: {"choice": "cannot_tell", "confidence": 1}
                                for name in payload["questions"]}, "usage": {"total_input_tokens": 0}}
        if self.calls >= self.max_calls:
            self.blocked += 1
            return {"status": "unavailable", "reason": "call_limit"}
        result = pre.ask(payload, max_wait=max_wait)
        self.calls += 1
        if "answers" in result:
            self.cache[key] = result
            self.path.write_text(json.dumps(self.cache), encoding="utf-8")
        return result


def load_cases(path):
    cases = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            case = json.loads(line)
            case["findings"] = pre.load_findings(json.dumps(case["findings"]))
            cases.append(case)
    return cases


def run_case(case, threshold, asker, reverse, max_wait):
    base, head = (case["head"], case["base"]) if reverse else (case["base"], case["head"])
    try:
        diff = pre.git_diff(case["repo"], base, head)
    except (OSError, ValueError, subprocess.SubprocessError):
        return pre.failed("diff_error", case["findings"])
    return pre.check(case["findings"], diff, threshold=threshold, max_wait=max_wait, asker=asker,
                     label=f"{base}..{head}")


def score(rows):
    """rows: (expected, verdict, reason) per scored finding."""
    determined = [(e, v) for e, v, _ in rows if v != "undetermined"]
    sent = [e for e, v in determined if v == "unresolved"]
    missed = sum(e in NOT_RESOLVED and v != "unresolved" for e, v, _ in rows)
    return {
        "findings": len(rows),
        "determined": len(determined),
        "undetermined": dict(Counter(r for _, v, r in rows if v == "undetermined")),
        "agreement": round(sum(e == v for e, v in determined) / len(determined), 3) if determined else None,
        "agreement_over_all_findings": round(sum(e == v for e, v in determined) / len(rows), 3) if rows else None,
        "confusion": {e: {v: sum(1 for x, y in determined if (x, y) == (e, v)) for v in LABELS}
                      for e in LABELS if any(x == e for x, _ in determined)},
        "send_back": {"count": len(sent), "recorded_unresolved": sent.count("unresolved"),
                      "recorded_partial": sent.count("partial"), "recorded_resolved": sent.count("resolved")},
        "not_resolved_not_sent_back": missed,
    }


def evaluate(cases, thresholds, asker, reverse=False, max_wait=pre.MAX_WAIT):
    report = {}
    for threshold in thresholds:
        rows = []
        for case in cases:
            result = run_case(case, threshold, asker, reverse, max_wait)
            for entry in result["findings"]:
                expected = "unresolved" if reverse else case.get("expected", {}).get(entry["id"])
                if expected in LABELS:
                    rows.append((expected, entry["verdict"], entry.get("reason")))
        report[str(threshold)] = score(rows)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("cases", type=Path)
    parser.add_argument("--cache", type=Path, required=True, help="JSON file of Decision answers, outside the repository")
    parser.add_argument("--max-calls", type=int, default=100, help="most Decision requests this run may send")
    parser.add_argument("--thresholds", default="0.5,0.7,0.9", help="comma-separated confidence thresholds")
    parser.add_argument("--reverse", action="store_true", help="control: swap base and head, expect unresolved")
    parser.add_argument("--max-wait", type=float, default=120, help="seconds to wait per request for quota")
    parser.add_argument("--dry-run", action="store_true", help="count the requests a run would send")
    args = parser.parse_args(argv)
    thresholds = [float(part) for part in args.thresholds.split(",")]
    cases = load_cases(args.cases)
    asker = Asker(args.cache, args.max_calls, args.dry_run)
    report = evaluate(cases, thresholds, asker, args.reverse, args.max_wait)
    summary = {"mode": "reverse" if args.reverse else "forward", "cases": len(cases),
               "requests": {"sent": asker.calls, "from_cache": len(asker.hits), "blocked_by_limit": asker.blocked,
                            "would_send": len(asker.pending)},
               "by_threshold": report}
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.exit(main())
