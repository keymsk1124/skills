#!/usr/bin/env python3
"""Ask Decision about a task or an unmatched failure. Read sanitized text on stdin."""

import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

SCRIPTS = Path(__file__).resolve().parent
ROUTING_MAX_WAIT = 3
# Keep these local matches aligned with the limit signals in references/dispatch.md.
DISPATCH_SIGNALS = (
    "usage limit", "quota exceeded", "insufficient_quota", "plan limit", "weekly limit",
    "credits exhausted", "too many requests", "rate_limit_exceeded", "retry-after", "slow down",
    "invalid api key", "not logged in", "oauth token expired", "model not found", "unknown model",
    "unsupported model", "invalid model", "timeout", "connection reset", "failing tests",
    "wrong output", "refusal", "incomplete artifact",
)
DISPATCH_STATUS = re.compile(r"\b(?:401|403|429|500|502|503|504)\b")
RECORD_ID = re.compile(r"[0-9a-f]{32}")
SHADOW_LOCK_TRIES = 100
FAILURES = {
    "quota": "Account, plan, or model usage allowance exhausted.",
    "rate": "Requests arrive too quickly. A bare 429 counts here.",
    "auth": "Credentials or authorization are missing, invalid or expired.",
    "other": "Any other failure, including task, model availability or network errors.",
}


def load_config():
    result = subprocess.run(["ruby", SCRIPTS / "validate.rb", "--assist-json"],
                            check=True, capture_output=True, text=True)
    return json.loads(result.stdout)


def ask(payload, *, max_wait=None):
    sys.path.insert(0, str(SCRIPTS.parents[1] / "decision-check/scripts"))
    try:
        from decision_check import decide
    except ImportError:
        return {"status": "unavailable", "reason": "missing_client"}
    finally:
        sys.path.pop(0)
    return decide(payload, max_wait=max_wait)


def route_request(config, text, purpose="route", *, include_other=True):
    roles = config["roles"]
    criteria = dict(roles)
    instructions = "Choose the first role matching the dominant work in this order: " + ", ".join(roles) + "."
    if include_other:
        criteria["other"] = "The work falls outside the listed roles."
        instructions += " Use other if none fits."
    questions = {
        "role": {
            "type": "choice",
            "instructions": instructions,
            "criteria": criteria,
        }
    }
    for index, rule in enumerate(config["effort_adjust"]):
        questions[f"effort_{index}"] = {"type": "noul", "instructions": rule["when"]}
    for index, condition in enumerate(config["assist"].get("delegate_when", [])):
        questions[f"delegate_{index}"] = {"type": "noul", "instructions": condition}
    return {"purpose": purpose, "input": text, "questions": questions}


def applies(answer, threshold):
    if answer["confidence"] < threshold or answer["noul"] == 0.5:
        return None
    return answer["noul"] > 0.5


def adjustments(config, answers):
    threshold = config["assist"]["threshold"]
    delta = 0
    for index, rule in enumerate(config["effort_adjust"]):
        match = applies(answers[f"effort_{index}"], threshold)
        if match is not False:
            delta = rule["delta"] if match else None
            break
    conditions = [applies(answers[f"delegate_{i}"], threshold)
                  for i, _ in enumerate(config["assist"]["delegate_when"])]
    delegate = True if any(conditions) else (None if None in conditions else False)
    return {"effort_delta": delta, "delegate": delegate}


def agent(reason):
    return {"decided_by": "agent", "reason": reason}


def assist_mode(config):
    """Return off, shadow or on. Without `mode`, `enabled` decides between on and off."""
    assist = config["assist"]
    return assist.get("mode") or ("on" if assist["enabled"] else "off")


def shadow_path():
    default = Path.home() / ".agents/model-routing/shadow.jsonl"
    return Path(os.environ.get("MODEL_ROUTING_SHADOW", default)).expanduser()


class UnknownRecord(Exception):
    """Signal a `chosen` line whose id has no `suggest` line in the log."""


def has_suggestion(fd, record_id):
    """Scan the whole log through `fd` for a `suggest` line with this id."""
    chunks, offset = [], 0
    while chunk := os.pread(fd, 1 << 20, offset):
        chunks.append(chunk)
        offset += len(chunk)
    for line in b"".join(chunks).splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and entry.get("kind") == "suggest" and entry.get("id") == record_id:
            return True
    return False


def append_shadow(entry, *, after=None):
    """Append one line under an exclusive lock. Start a new line after a torn last line.

    With `after`, write only when the log already holds a `suggest` line with that id.
    """
    path = shadow_path()
    flags = os.O_RDWR | os.O_APPEND
    if after is None:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        flags |= os.O_CREAT
    try:
        fd = os.open(path, flags, 0o600)
    except FileNotFoundError:
        if after is None:
            raise
        raise UnknownRecord from None
    with os.fdopen(fd, "ab") as stream:
        for _ in range(SHADOW_LOCK_TRIES):
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                time.sleep(0.01)
        else:
            raise OSError("shadow log is locked")
        if after is not None and not has_suggestion(fd, after):
            raise UnknownRecord
        os.fchmod(fd, 0o600)
        size = os.fstat(fd).st_size
        torn = size > 0 and os.pread(fd, 1, size - 1) != b"\n"
        stream.write((b"\n" if torn else b"") + json.dumps(entry, ensure_ascii=False).encode() + b"\n")


def stamp():
    return datetime.now(timezone.utc).isoformat()


def logged_answers(payload, answers):
    """Keep only the value and confidence of each answer, as decision-check logs them."""
    return {name: {question["type"]: answers[name][question["type"]],
                   "confidence": answers[name]["confidence"]}
            for name, question in payload["questions"].items()}


def shadow(config, text):
    """Ask Decision and log its answers without letting them choose the role."""
    payload = route_request(config, text, "route-shadow")
    try:
        result = ask(payload, max_wait=ROUTING_MAX_WAIT)
        if result.get("status") == "unavailable":
            decision = {"status": "unavailable", "reason": str(result.get("reason"))}
        else:
            decision = {"answers": logged_answers(payload, result["answers"])}
    except (KeyError, TypeError, AttributeError):
        decision = {"status": "unavailable", "reason": "invalid_response"}
    except Exception:  # Observation must never stop routing.
        decision = {"status": "unavailable", "reason": "error"}
    entry = {"kind": "suggest", "id": uuid.uuid4().hex, "time": stamp(), "input": text.strip(),
             "decision": decision}
    try:
        append_shadow(entry)
    except (OSError, ValueError):
        return {**agent("shadow_log_error"), "assist": "shadow"}
    return {**agent("shadow"), "assist": "shadow", "record": entry["id"]}


def record(config, record_id, role):
    """Add the role the agent chose to the entry that `route` created. Write only in shadow mode."""
    if assist_mode(config) != "shadow":
        return {"recorded": False, "reason": "disabled"}
    if not RECORD_ID.fullmatch(record_id) or role not in config["roles"]:
        return {"recorded": False, "reason": "invalid_request"}
    try:
        append_shadow({"kind": "chosen", "id": record_id, "time": stamp(), "role": role}, after=record_id)
    except UnknownRecord:
        return {"recorded": False, "reason": "invalid_request"}
    except (OSError, ValueError):
        return {"recorded": False, "reason": "log_error"}
    return {"recorded": True}


def suggest(config, text, account=None):
    mode = assist_mode(config)
    if not text.strip():
        return agent("empty_input")
    if mode == "shadow" and account is None:
        return shadow(config, text)
    if mode != "on":
        return agent("disabled")
    if account is None:
        field, choices = "role", config["roles"]
        payload = route_request(config, text)
    else:
        if account not in config["signals"]:
            return agent("unknown_account")
        message = text.casefold()
        if any(signal.casefold() in message for signal in config["signals"][account]):
            return agent("signal")
        if DISPATCH_STATUS.search(message) or any(signal in message for signal in DISPATCH_SIGNALS):
            return agent("dispatch")
        field, choices = "failure", FAILURES
        question = {"type": "choice", "instructions": "Classify the error. Quota takes priority over rate.",
                    "criteria": choices}
        payload = {"purpose": "failure", "input": text, "questions": {field: question}}

    result = ask(payload, max_wait=ROUTING_MAX_WAIT)
    if result.get("status") == "unavailable":
        return agent(result["reason"])
    answers = result["answers"]
    choice = answers[field]["choice"]
    confidence = answers[field]["confidence"]
    if choice not in choices or confidence < config["assist"]["threshold"]:
        return agent("uncertain")
    suggestion = {"decided_by": "decision", "p": confidence, field: choice}
    if field == "role":
        suggestion.update(adjustments(config, answers))
    return suggestion


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("route")
    sub.add_parser("failure").add_argument("account")
    chosen = sub.add_parser("record", help="log the role chosen after a shadow route")
    chosen.add_argument("record")
    chosen.add_argument("role")
    args = parser.parse_args()
    try:
        if args.command == "record":
            result = record(load_config(), args.record, args.role)
        else:
            result = suggest(load_config(), sys.stdin.read(), getattr(args, "account", None))
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, TypeError):
        result = {"recorded": False, "reason": "unavailable"} if args.command == "record" else agent("unavailable")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
