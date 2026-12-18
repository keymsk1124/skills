#!/usr/bin/env python3
"""Ask Decision about a task or an unmatched failure. Read sanitized text on stdin."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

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


def suggest(config, text, account=None):
    if not config["assist"]["enabled"] or not text.strip():
        return agent("disabled" if text.strip() else "empty_input")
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
    args = parser.parse_args()
    try:
        result = suggest(load_config(), sys.stdin.read(), getattr(args, "account", None))
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, TypeError):
        result = agent("unavailable")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
