#!/usr/bin/env python3
"""Extract private route examples locally or evaluate an explicit sample."""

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

ROUTE = re.compile(r"^\s*(?:[-*+]\s+)?`?route:\s+role=([^\s`]+)")
ROOT = Path(__file__).resolve().parents[2]


def message_text(event):
    content = event.get("message", {}).get("content", [])
    if isinstance(content, str):
        return content.strip()
    return "\n".join(part["text"] for part in content
                     if isinstance(part, dict) and part.get("type") == "text").strip()


def pairs(path, roles, since):
    prompt = ""
    with path.open("rb") as stream:
        for line in stream:
            try:
                event = json.loads(line)
                if not isinstance(event, dict) or event.get("type") not in ("assistant", "user"):
                    continue
                if event["type"] == "user":
                    if event.get("isMeta") or event.get("isCompactSummary"):
                        continue
                    text = message_text(event)
                    if text and not text.startswith(("<task-notification>", "<local-command-", "<command-")):
                        prompt = text[:1200]
                    continue
                if not prompt or b"route:" not in line:
                    continue
                if since is not None:
                    timestamp = datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00"))
                    if timestamp.astimezone().date() < since:
                        continue
                for route in message_text(event).splitlines():
                    match = ROUTE.match(route)
                    if match and match[1] in roles and "decided_by=decision" not in route:
                        yield {"input": prompt, "role": match[1]}
            except (ValueError, AttributeError, KeyError, TypeError):
                continue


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


def evaluate(config, dataset, limit):
    with dataset.open(encoding="utf-8") as stream:
        rows = [json.loads(line) for line in stream if line.strip()]
    if not rows or limit < 1:
        raise ValueError("A positive sample size and examples are required.")
    predictions = []
    for row in random.Random(42).sample(rows, min(limit, len(rows))):
        result = assist.ask(assist.route_request(config, row["input"], "route-eval"))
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
    run = sub.add_parser("evaluate", help="send sampled inputs to Decision and print aggregates")
    run.add_argument("dataset", type=Path)
    run.add_argument("--limit", type=int, default=300)
    args = parser.parse_args()
    try:
        config = assist.load_config()
        if args.command == "extract":
            result = extract(args.projects, args.output, config["roles"], args.since)
        else:
            result = evaluate(config, args.dataset, args.limit)
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, TypeError):
        parser.error("Check config, input, sample size and unused output path outside all Git worktrees.")
    print(json.dumps(result, indent=2))
    return int(result.get("status") == "unavailable")


if __name__ == "__main__":
    sys.exit(main())
