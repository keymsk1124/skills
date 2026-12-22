#!/usr/bin/env python3
"""Read and update the model-routing limit state.

The state is a cache of observed account limits, keyed by account id:

  {"version": 1, "accounts": {"openai-sub": {"status": "capped", ...}}, "events": [...]}

`check` exits 0 when the account is usable and 3 when it is capped or blocked.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import tempfile

DEFAULT_PATH = os.path.expanduser("~/.agents/model-routing.state.json")
PATH = os.environ.get("MODEL_ROUTING_STATE", DEFAULT_PATH)
MAX_EVENTS = 20


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def iso(value: dt.datetime) -> str:
    return value.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_time(value):
    if not value:
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def load():
    try:
        with open(PATH, encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        return {"version": 1, "updated_at": iso(utcnow()), "accounts": {}, "events": []}
    except (OSError, json.JSONDecodeError) as exc:
        sys.exit(f"FAIL: cannot read state {PATH}: {exc}")
    if not isinstance(data, dict):
        sys.exit(f"FAIL: state {PATH} is not a JSON object")
    data.setdefault("version", 1)
    data.setdefault("accounts", {})
    data.setdefault("events", [])
    return data


def save(data):
    data["version"] = 1
    data["updated_at"] = iso(utcnow())
    data["events"] = data.get("events", [])[-MAX_EVENTS:]
    directory = os.path.dirname(os.path.abspath(PATH)) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".model-routing-state.", dir=directory, text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, PATH)
        os.chmod(PATH, 0o600)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def entry_state(entry):
    """Return (status, retry_after) for a state entry."""
    if not isinstance(entry, dict):
        return "available", None
    status = entry.get("status")
    if status == "blocked":
        return "blocked", None
    if status == "capped":
        retry = parse_time(entry.get("retry_after"))
        if retry is None or retry > utcnow():
            return "capped", retry
        return "available", retry
    return "available", None


def add_event(data, account, action, kind=None, until=None, detail=None, source=None):
    data.setdefault("events", []).append(
        {
            "at": iso(utcnow()),
            "account": account,
            "action": action,
            "kind": kind,
            "until": until,
            "detail": detail,
            "source": source,
        }
    )


def cmd_check(args):
    data = load()
    entry = data["accounts"].get(args.account)
    status, retry = entry_state(entry)
    payload = {
        "account": args.account,
        "status": status,
        "available": status == "available",
        "retry_after": iso(retry) if retry else None,
    }
    if isinstance(entry, dict):
        for key in ("kind", "observed_at", "detail", "source"):
            if entry.get(key):
                payload[key] = entry[key]
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if status == "available" else 3


def cmd_cap(args):
    data = load()
    status, _ = entry_state(data["accounts"].get(args.account))
    if status == "blocked" and args.kind != "auth":
        print(f"{args.account}: blocked until manually cleared", file=sys.stderr)
        return 3
    if args.until:
        until = parse_time(args.until)
        if until is None:
            sys.exit(f"FAIL: --until is not an ISO timestamp: {args.until}")
    elif args.minutes is not None:
        if args.minutes <= 0:
            sys.exit("FAIL: --minutes must be positive")
        until = utcnow() + dt.timedelta(minutes=args.minutes)
    else:
        minutes = 15 if args.kind == "rate" else 300
        until = utcnow() + dt.timedelta(minutes=minutes)
    status = "blocked" if args.kind == "auth" else "capped"
    data["accounts"][args.account] = {
        "status": status,
        "kind": args.kind,
        "observed_at": iso(utcnow()),
        "retry_after": iso(until) if status == "capped" else None,
        "detail": args.detail or "",
        "source": args.source or "",
    }
    add_event(
        data,
        args.account,
        "cap",
        args.kind,
        iso(until) if status == "capped" else None,
        args.detail,
        args.source,
    )
    save(data)
    print(f"{args.account}: {status}" + (f" until {iso(until)}" if status == "capped" else ""))
    return 0


def cmd_clear(args):
    data = load()
    existed = data["accounts"].pop(args.account, None) is not None
    if existed:
        add_event(data, args.account, "clear")
    save(data)
    print(f"{args.account}: cleared" if existed else f"{args.account}: no entry")
    return 0


def cmd_list(_args):
    data = load()
    accounts = data.get("accounts", {})
    if not accounts:
        print("no accounts recorded")
        return 0
    for account in sorted(accounts):
        entry = accounts[account]
        status, retry = entry_state(entry)
        kind = entry.get("kind", "") if isinstance(entry, dict) else ""
        until = iso(retry) if retry else "-"
        print(f"{account}\t{status}\t{kind or '-'}\t{until}")
    return 0


def cmd_gc(_args):
    data = load()
    removed = []
    for account, entry in list(data["accounts"].items()):
        status, _ = entry_state(entry)
        if status == "available":
            removed.append(account)
            del data["accounts"][account]
            add_event(data, account, "gc")
    if removed:
        save(data)
    print(f"removed {len(removed)} expired entries" + (f": {', '.join(removed)}" if removed else ""))
    return 0


def main():
    parser = argparse.ArgumentParser(description="Read and update the model-routing limit state.")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="show one account; exit 3 when unavailable")
    check.add_argument("account")
    check.set_defaults(func=cmd_check)

    cap = sub.add_parser("cap", help="record a quota, rate, or auth failure")
    cap.add_argument("account")
    cap.add_argument("--kind", choices=("quota", "rate", "auth"), default="quota")
    cap.add_argument("--until", help="ISO timestamp with a UTC offset (UTC when omitted); default now + 5h for quota, +15m for rate; auth blocks until cleared")
    cap.add_argument("--minutes", type=int, help="cooldown length in minutes; overrides the default")
    cap.add_argument("--detail", default="")
    cap.add_argument("--source", default="")
    cap.set_defaults(func=cmd_cap)

    clear = sub.add_parser("clear", help="remove one account entry")
    clear.add_argument("account")
    clear.set_defaults(func=cmd_clear)

    listing = sub.add_parser("list", help="list all accounts")
    listing.set_defaults(func=cmd_list)

    gc = sub.add_parser("gc", help="remove expired capped entries")
    gc.set_defaults(func=cmd_gc)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
