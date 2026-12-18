#!/usr/bin/env python3
"""Run one Gemini Decisions request with a shared local quota."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
import fcntl
from http.client import HTTPException
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time
from urllib import error, request
from zoneinfo import ZoneInfo

URL = "https://generativelanguage.googleapis.com/v1beta/decisions"
MODEL = "gemini-decision-2"
MAX_INPUT = 40_000
MINUTE_TOKENS = 45_000
MINUTE_REQUESTS = 190
DAILY_REQUESTS = 9_500
DEFAULT_MAX_WAIT = 120


class Unavailable(Exception):
    """Carry only a public reason code to the caller."""


def wait_budget(max_wait):
    try:
        seconds = float(os.environ.get("DECISION_CHECK_MAX_WAIT", DEFAULT_MAX_WAIT))
    except ValueError:
        raise Unavailable("invalid_max_wait") from None
    if not math.isfinite(seconds) or seconds < 0:
        raise Unavailable("invalid_max_wait")
    return seconds if max_wait is None else min(seconds, max_wait)


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise Unavailable("busy")
    return seconds


def pause(delay, deadline):
    if delay >= remaining(deadline):
        raise Unavailable("busy")
    time.sleep(delay)


def api_key(deadline):
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key and sys.platform == "darwin":
        try:
            result = subprocess.run(
                ["security", "find-generic-password", "-s", "gemini-decision-api", "-w"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                timeout=min(10, remaining(deadline)),
            )
            remaining(deadline)
            if result.returncode == 0:
                key = result.stdout.strip()
        except subprocess.TimeoutExpired:
            raise Unavailable("busy") from None
        except (OSError, UnicodeError):
            pass
    if not key:
        raise Unavailable("missing_key")
    return key


def estimate(body):
    """Count the full question map and replace image bytes with a per-image budget."""
    blocks = body["input"]
    if not isinstance(blocks, list):
        blocks = [blocks]
    text = []
    images = 0
    for block in blocks:
        if isinstance(block, dict) and block.get("type") == "image":
            images += 1
        else:
            text.append(block)
    image_tokens = int(os.environ.get("DECISION_CHECK_IMAGE_TOKENS", "1500"))
    if image_tokens <= 0:
        raise Unavailable("invalid_image_budget")
    content = json.dumps({**body, "input": text}, ensure_ascii=False)
    ascii_count = sum(char.isascii() for char in content)
    return 64 + (ascii_count + 2) // 3 + len(content) - ascii_count + images * image_tokens


def reserve(path, tokens, deadline=None):
    """Serialize admission across processes. Release the lock before sleeping or sending."""
    if deadline is None:
        deadline = time.monotonic() + wait_budget(None)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    pacific = ZoneInfo("America/Los_Angeles")
    while True:
        with closing(sqlite3.connect(path, timeout=min(10, remaining(deadline)))) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS attempts (at REAL, tokens INTEGER)")
            db.execute("CREATE INDEX IF NOT EXISTS by_time ON attempts(at)")
            now = time.time()
            midnight = datetime.fromtimestamp(now, pacific).replace(
                hour=0, minute=0, second=0, microsecond=0).timestamp()
            db.execute("DELETE FROM attempts WHERE at < ?", (min(midnight, now - 60),))
            daily, = db.execute("SELECT COUNT(*) FROM attempts WHERE at >= ?", (midnight,)).fetchone()
            if daily >= DAILY_REQUESTS:
                raise Unavailable("daily_limit")
            recent = db.execute(
                "SELECT at, tokens FROM attempts WHERE at > ? ORDER BY at",
                (now - 60,),
            ).fetchall()
            count = len(recent)
            used = sum(cost for _, cost in recent)
            remaining(deadline)
            if count < MINUTE_REQUESTS and used + tokens <= MINUTE_TOKENS:
                return db.execute("INSERT INTO attempts VALUES (?, ?)", (now, tokens)).lastrowid
            for at, cost in recent:
                count -= 1
                used -= cost
                if count < MINUTE_REQUESTS and used + tokens <= MINUTE_TOKENS:
                    break
        pause(max(0, at + 60 - time.time()), deadline)


def number_in(value, upper):
    return type(value) in (int, float) and 0 <= value <= upper


def parse_response(data, questions, key):
    try:
        answers, usage = data["answers"], data["usage"]
        actual = usage["total_input_tokens"]
        if type(actual) is not int or not 0 <= actual <= 262_144 or answers.keys() != questions.keys():
            raise ValueError
        for name, question in questions.items():
            answer = answers[name]
            kind = question["type"]
            if answer.get("type", kind) != kind or not number_in(answer["confidence"], 1):
                raise ValueError
            if kind == "choice":
                if answer[kind] not in question["criteria"]:
                    raise ValueError
            elif not number_in(answer[kind], 1 if kind == "noul" else len(question["criteria"]) - 1):
                raise ValueError
        result = {"answers": answers, "usage": usage}
        if key in json.dumps(result, ensure_ascii=False):
            raise ValueError
        return result
    except (AttributeError, KeyError, TypeError, ValueError):
        raise Unavailable("invalid_response") from None


def post(body, key, state, tokens, deadline):
    req = request.Request(URL, data=json.dumps(body, ensure_ascii=False).encode(),
                          headers={"Content-Type": "application/json"})
    req.add_unredirected_header("x-goog-api-key", key)
    for attempt in range(3):
        row = reserve(state, tokens, deadline)
        try:
            with request.urlopen(req, timeout=min(30, remaining(deadline))) as response:
                data = json.load(response)
        except error.HTTPError as exc:
            exc.close()
            if attempt == 2 or not (exc.code == 429 or 500 <= exc.code < 600):
                raise Unavailable(f"http_{exc.code}") from None
            pause(2 ** attempt, deadline)
            continue
        except (OSError, HTTPException):
            remaining(deadline)
            raise Unavailable("network_error") from None
        except ValueError:
            raise Unavailable("invalid_response") from None

        result = parse_response(data, body["questions"], key)
        actual = result["usage"]["total_input_tokens"]
        with closing(sqlite3.connect(state, timeout=min(10, remaining(deadline)))) as db, db:
            db.execute("UPDATE attempts SET tokens = ? WHERE rowid = ?", (actual, row))
        return result


def append_log(path, entry, deadline):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600), "a",
                   encoding="utf-8") as stream:
        while True:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                pause(0.01, deadline)
        stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
        stream.flush()


def unavailable(reason):
    return {"status": "unavailable", "reason": reason}


def decide(payload, *, max_wait=None):
    start = time.monotonic()
    deadline = start
    home = Path.home() / ".agents/decision-check"
    state = Path(os.environ.get("DECISION_CHECK_STATE", home / "state.sqlite3")).expanduser()
    log = Path(os.environ.get("DECISION_CHECK_LOG", home / "calls.jsonl")).expanduser()
    timestamp = datetime.fromtimestamp(time.time(), timezone.utc).isoformat()
    tokens = None
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    purpose = None
    try:
        deadline = start + wait_budget(max_wait)
        if not isinstance(payload, dict) or not isinstance(payload.get("purpose"), str):
            raise Unavailable("invalid_request")
        purpose = payload["purpose"]
        questions = payload["questions"]
        if not purpose.strip() or not isinstance(questions, dict) or not 1 <= len(questions) <= 1000:
            raise Unavailable("invalid_request")
        for name, question in questions.items():
            if (not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", name)
                    or question["type"] not in ("noul", "choice", "score")
                    or not question["instructions"]):
                raise Unavailable("invalid_question")
        body = {"model": MODEL, "input": payload["input"], "questions": questions}
        tokens = estimate(body)
        if tokens > MAX_INPUT:
            raise Unavailable("split_required")
        key = api_key(deadline)
        result = post(body, key, state, tokens, deadline)
    except Unavailable as exc:
        result = unavailable(str(exc))
    except sqlite3.OperationalError as exc:
        result = unavailable("busy" if "locked" in str(exc) else "state_error")
    except (sqlite3.Error, OSError):
        result = unavailable("state_error")
    except (KeyError, ValueError, TypeError, RecursionError):
        result = unavailable("invalid_request")
    logged_answers = {}
    for name, answer in result.get("answers", {}).items():
        kind = questions[name]["type"]
        logged_answers[name] = {"type": kind, kind: answer[kind], "confidence": answer["confidence"]}
    try:
        append_log(log, {
            "timestamp": timestamp, "purpose": purpose.replace(key, "[redacted]") if purpose and key else purpose,
            "estimated_tokens": tokens, "actual_tokens": result.get("usage", {}).get("total_input_tokens"),
            "elapsed_ms": round(1000 * (time.monotonic() - start)), "answers": logged_answers,
            "reason": result.get("reason"),
        }, deadline)
    except Unavailable as exc:
        return unavailable(str(exc))
    except (OSError, ValueError):
        return unavailable("log_error")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path, help="JSON request (default: stdin)")
    args = parser.parse_args()
    try:
        payload = json.loads(args.file.read_text(encoding="utf-8")) if args.file else json.load(sys.stdin)
    except (OSError, ValueError, RecursionError):
        result = unavailable("invalid_request")
    else:
        result = decide(payload)
    print(json.dumps(result, ensure_ascii=False))
    return int(result.get("status") == "unavailable")


if __name__ == "__main__":
    sys.exit(main())
