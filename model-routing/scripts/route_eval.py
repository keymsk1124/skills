#!/usr/bin/env python3
"""Extract private route examples locally, evaluate an explicit sample or summarize the shadow log."""

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys

import assist

ROOT = Path(__file__).resolve().parents[2]
ROUTE = re.compile(r"^\s*(?:[-*+]\s+)?`?route:\s+role=([^\s`]+)")
DIRECT = re.compile(r"\btarget=direct(?=\s|`|$)")
DELEGATIONS = {
    "mcp__t3-code__delegate_task": "task",
    "mcp__t3-code__t3_thread_launch": "message",
    "Agent": "prompt",
}
HEADER = re.compile(r"^[ \t]*(?:[-*+>][ \t]+)*(?:Delegated task node:.*|\[T3 Code:[^\n]*?\])", re.MULTILINE)
SENTENCE_END = re.compile(r"(?<=[。！？])|(?<=[.!?])\s+")
MIN_DESCRIPTION = 40


def description(text):
    text = re.sub(r"<task-notification>.*?</task-notification>", "", text, flags=re.DOTALL)
    text = HEADER.sub("", text)
    lines = (line.strip() for line in text.splitlines())
    body = " ".join(line for line in lines if line and not ROUTE.match(line.lstrip("> ")))
    sentences = SENTENCE_END.split(body, maxsplit=3)
    return " ".join(sentences[:3])[:600].strip()


def assistant_turns(path):
    """Collect route lines and delegation calls across tool results in each turn."""
    routes, calls = [], []
    with path.open("rb") as stream:
        for line in stream:
            try:
                event = json.loads(line)
                if not isinstance(event, dict) or event.get("type") not in ("assistant", "user"):
                    continue
                content = event["message"]["content"]
                if isinstance(content, str):
                    content = [{"type": "text", "text": content}]
                blocks = [part for part in content if isinstance(part, dict)]
                if event["type"] == "user":
                    if blocks and all(b.get("type") == "tool_result" for b in blocks):
                        continue
                    if routes:
                        yield routes, calls
                    routes, calls = [], []
                    continue
                text = "\n".join(b["text"] for b in blocks if b.get("type") == "text")
                calls.extend(b for b in blocks if b.get("type") == "tool_use" and b.get("name") in DELEGATIONS)
                if "route:" in text:
                    for line in text.splitlines():
                        match = ROUTE.match(line)
                        if match:
                            routes.append((event.get("timestamp"), match[1], line, text))
            except (ValueError, KeyError, TypeError):
                continue
    if routes:
        yield routes, calls


def brief(call):
    data = call.get("input")
    if not isinstance(data, dict):
        return ""
    title = data.get("title") or data.get("description")
    task = data.get(DELEGATIONS[call["name"]])
    return description("\n".join(part for part in (title, task) if isinstance(part, str)))


def pairs(path, roles, since):
    for routes, calls in assistant_turns(path):
        # Count all delegated routes before filtering so skipped labels keep their positions.
        delegated = sum(not DIRECT.search(line) for _, _, line, _ in routes)
        briefs = iter(calls) if len(calls) == delegated else iter(())
        for stamp, role, line, text in routes:
            call = None if DIRECT.search(line) else next(briefs, None)
            if role not in roles or "decided_by=decision" in line:
                continue
            if since is not None:
                try:
                    timestamp = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                except (ValueError, AttributeError, TypeError):
                    continue
                if timestamp.astimezone().date() < since:
                    continue
            task = brief(call) if call else ""
            if len(task) < MIN_DESCRIPTION:
                task = description(text)
            if len(task) >= MIN_DESCRIPTION:
                yield {"input": task, "role": role}


def in_worktree(output):
    """Check both the requested path and the destination of any directory links."""
    parents = set(output.absolute().parents) | set(output.resolve().parents)
    for parent in parents:
        if parent == ROOT:
            return True
        try:
            with os.scandir(parent) as entries:
                if any(entry.name.casefold() == ".git" for entry in entries):
                    return True
        except FileNotFoundError:
            continue
    return False


def extract(projects, output, roles, since):
    if not projects.is_dir() or in_worktree(output):
        raise ValueError("Use an existing history directory and an output outside all Git worktrees.")
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    counts = Counter()
    with os.fdopen(os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w",
                   encoding="utf-8") as stream:
        for path in sorted(projects.rglob("*.jsonl")):
            if path.resolve() == output.resolve():
                continue
            for row in pairs(path, roles, since):
                counts[row["role"]] += 1
                print(json.dumps(row, ensure_ascii=False), file=stream)
    return {"count": sum(counts.values()), "roles": counts}


def summarize(predictions):
    matrix = defaultdict(Counter)
    for actual, predicted, _ in predictions:
        matrix[actual][predicted] += 1
    by_threshold = {}
    candidate = None
    for step in [0, *range(50, 101, 5)]:
        threshold = step / 100
        accepted = [actual == predicted for actual, predicted, p in predictions
                    if predicted != "other" and p >= threshold]
        accuracy = sum(accepted) / len(accepted) if accepted else None
        by_threshold[f"{threshold:.2f}"] = {"count": len(accepted), "agreement": accuracy}
        if step >= 50 and candidate is None and len(accepted) >= 20 and accuracy >= 0.9:
            candidate = threshold
    correct = sum(actual == predicted for actual, predicted, _ in predictions)
    return {"count": len(predictions), "agreement": correct / len(predictions) if predictions else None,
            "confusion": matrix, "accepted_by_threshold": by_threshold, "candidate": candidate}


def shadow_entries(path):
    """Yield the well-formed entries of a shadow log. Skip blank, torn and foreign lines."""
    with path.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict) and entry.get("kind") in ("suggest", "chosen") \
                    and isinstance(entry.get("id"), str):
                yield entry


def decided_role(entry):
    """Return Decision's recorded role and confidence, or None when it gave no usable role."""
    try:
        answer = entry["decision"]["answers"]["role"]
        choice, confidence = answer["choice"], answer["confidence"]
        if isinstance(choice, str) and 0 <= confidence <= 1:
            return choice, confidence
    except (KeyError, TypeError):
        pass
    return None


def evaluate_shadow(path):
    """Compare Decision's recorded role with the role the agent chose. Never call the service."""
    suggested, chosen = {}, {}
    for entry in shadow_entries(path):
        if entry["kind"] == "suggest":
            suggested[entry["id"]] = entry
        else:
            chosen[entry["id"]] = entry.get("role")  # The last line for an id wins, usable or not.
    predictions = []
    unavailable = unrecorded = 0
    for rid, entry in suggested.items():
        role = chosen.get(rid)
        decided = decided_role(entry)
        usable = isinstance(role, str) and role != "other"
        unavailable += decided is None
        unrecorded += not usable
        if decided and usable:
            predictions.append((role, *decided))
    return {"records": len(suggested), "unavailable": unavailable, "unrecorded": unrecorded,
            "orphans": len(chosen.keys() - suggested.keys()), **summarize(predictions)}


def evaluate(config, dataset, limit, *, include_other=True):
    roles = config["roles"]
    if "other" in roles or not 2 <= len(roles) + include_other <= 255:
        raise ValueError("Use 2–255 choices including the optional reserved choice other.")
    with dataset.open(encoding="utf-8") as stream:
        rows = [json.loads(line) for line in stream if line.strip()]
    if any(row["role"] == "other" for row in rows):
        raise ValueError("The reference role other is reserved.")
    if not rows or limit < 1:
        raise ValueError("A positive sample size and examples are required.")
    predictions = []
    for row in random.Random(42).sample(rows, min(limit, len(rows))):
        payload = assist.route_request(config, row["input"], "route-eval", include_other=include_other)
        result = assist.ask(payload)
        if result.get("status") == "unavailable":
            return {**result, "completed": len(predictions)}
        role = result["answers"]["role"]
        predictions.append((row["role"], role["choice"], role["confidence"]))
    return summarize(predictions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("extract", help="write a new private JSONL file without calling the API")
    build.add_argument("output", type=Path)
    build.add_argument("--projects", type=Path, default=Path.home() / ".claude/projects")
    build.add_argument("--since", type=date.fromisoformat, help="first local date (YYYY-MM-DD, default: all dates)")
    run = sub.add_parser("evaluate", help="print aggregates from sampled inputs or from the shadow log")
    run.add_argument("dataset", type=Path, nargs="?",
                     help="JSONL examples to send to Decision; with --shadow, the shadow log (default: the log's own path)")
    run.add_argument("--shadow", action="store_true",
                     help="compare the roles recorded by shadow routing without calling Decision")
    run.add_argument("--limit", type=int)
    run.add_argument("--no-other", action="store_true", help="choose only among configured roles")
    args = parser.parse_args()
    shadow = args.command == "evaluate" and args.shadow
    if shadow and (args.limit is not None or args.no_other):
        parser.error("--shadow reads recorded answers and takes neither --limit nor --no-other.")
    if args.command == "evaluate" and not shadow and args.dataset is None:
        parser.error("Pass a dataset or use --shadow.")
    try:
        if shadow:
            result = evaluate_shadow(args.dataset or assist.shadow_path())
        else:
            config = assist.load_config()
            if args.command == "extract":
                result = extract(args.projects, args.output, config["roles"], args.since)
            else:
                result = evaluate(config, args.dataset, 300 if args.limit is None else args.limit,
                                 include_other=not args.no_other)
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, TypeError):
        parser.error("Check config, input, sample size and unused output path outside all Git worktrees,"
                     " or the shadow log path.")
    print(json.dumps(result, indent=2))
    return int(result.get("status") == "unavailable")


if __name__ == "__main__":
    sys.exit(main())
