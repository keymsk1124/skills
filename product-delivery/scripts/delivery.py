#!/usr/bin/env python3
"""Offline consistency checks for product delivery records and trial summaries.

This tool only reads local JSON or JSONL files and prints a JSON result. It
never runs commands, uses the network, changes external state, or approves a
release.
"""

import importlib
import json
import math
import sys
from pathlib import Path


EXIT_OK = 0
EXIT_INSUFFICIENT = 1
EXIT_INVALID = 2

STAGES = ("ready", "released", "observed")
HANDOFF_STAGES = ("plan", "design", "implement", "verify", "release", "observe")
HANDOFF_STATUSES = ("done", "pending", "blocked")
SCHEMA_VERSION = 1
REVIEW_DEPTHS = ("D", "L", "M", "H")
EXEMPT_CATEGORIES = ("typo", "format", "link")
REVIEW_CONCLUSIONS = ("pass", "changes_requested", "blocked")
CHECK_STATUSES = ("passed", "failed", "not_run")
OBSERVATION_DIRECTIONS = ("at_least", "at_most")
OBSERVATION_RESULTS = ("met", "not_met", "abnormal")
OBSERVATION_DECISIONS = ("continue", "fix", "stop")
SMALL_SAMPLE_LIMIT = 5
USAGE = (
    "delivery.py check <record.json> --stage handoff|ready|released|observed | "
    "delivery.py view <record.json> [--format html|markdown] [--lang ja|en] | "
    "delivery.py summarize <runs.jsonl>"
)
_MISSING = object()


class CliError(Exception):
    """Raised for invalid command-line arguments."""


class Problems:
    def __init__(self):
        self.invalid = []
        self.gaps = []

    def invalid_input(self, field, message):
        self.invalid.append({"field": field, "message": message})

    def gap(self, field, message):
        self.gaps.append({"field": field, "message": message})


def emit(payload):
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def emit_error(payload):
    print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)


def reject_constant(value):
    raise ValueError("non-finite number %s" % value)


def parse_json(text, field, problems):
    try:
        return json.loads(text, parse_constant=reject_constant)
    except (json.JSONDecodeError, ValueError) as exc:
        problems.invalid_input(field, "invalid JSON: %s" % exc)
        return None


def check_text(obj, key, path, problems, label=None):
    field = path + key
    name = label or key
    if key not in obj or obj[key] is None:
        problems.gap(field, "%s is missing" % name)
        return None
    value = obj[key]
    if not isinstance(value, str):
        problems.invalid_input(field, "must be a string")
        return None
    if not value.strip():
        problems.gap(field, "%s is blank" % name)
        return None
    return value.strip()


def check_object(parent, key, path, problems, label=None):
    field = path + key
    name = label or key
    if key not in parent or parent[key] is None:
        problems.gap(field, "%s is missing" % name)
        return None
    value = parent[key]
    if not isinstance(value, dict):
        problems.invalid_input(field, "must be an object")
        return None
    return value


def check_list(parent, key, path, problems, label=None):
    field = path + key
    name = label or key
    if key not in parent or parent[key] is None:
        problems.gap(field, "%s is missing" % name)
        return None
    value = parent[key]
    if not isinstance(value, list):
        problems.invalid_input(field, "must be a list")
        return None
    return value


def check_bool(obj, key, path, problems, label=None):
    field = path + key
    name = label or key
    if key not in obj or obj[key] is None:
        problems.gap(field, "%s must be recorded as true or false" % name)
        return None
    value = obj[key]
    if not isinstance(value, bool):
        problems.invalid_input(field, "must be true or false")
        return None
    return value


def check_enum(obj, key, path, allowed, problems):
    field = path + key
    expected = "one of: %s" % ", ".join(allowed)
    if key not in obj or obj[key] is None:
        problems.gap(field, "%s is missing; expected %s" % (key, expected))
        return None
    value = obj[key]
    if not isinstance(value, str):
        problems.invalid_input(field, "must be a string; expected %s" % expected)
        return None
    if not value.strip():
        problems.gap(field, "%s is blank; expected %s" % (key, expected))
        return None
    if value not in allowed:
        problems.invalid_input(field, "unknown value %r; expected %s" % (value, expected))
        return None
    return value


def check_number(obj, key, path, problems, label=None, non_negative=False):
    field = path + key
    name = label or key
    if key not in obj or obj[key] is None:
        problems.gap(field, "%s is missing" % name)
        return None
    value = obj[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        problems.invalid_input(field, "must be a finite number")
        return None
    if non_negative and value < 0:
        problems.invalid_input(field, "must be zero or greater")
        return None
    return value


def check_scope(
    item,
    path,
    problems,
    version,
    requirements_version,
    target=None,
    allow_reuse=True,
):
    """Require matching version/requirements_version(/target).

    A reuse link can satisfy a mismatch only when allow_reuse is true.
    """
    fields = [("version", version), ("requirements_version", requirements_version)]
    if target is not None:
        fields.append(("target", target))
    values = {}
    for key, _ in fields:
        values[key] = check_text(item, key, path, problems)
    if any(expected is None for _, expected in fields):
        return
    direct_mismatch = [
        (key, values[key], expected)
        for key, expected in fields
        if values[key] is not None and values[key] != expected
    ]
    reuse = item.get("reuse")
    reuse_ok = False
    if reuse is not None:
        if not isinstance(reuse, dict):
            problems.invalid_input(path + "reuse", "must be an object")
        else:
            reuse_values = {}
            for key, _ in fields:
                reuse_values[key] = check_text(reuse, key, path + "reuse.", problems)
            reuse_reason = check_text(
                reuse, "reason", path + "reuse.", problems, "reuse reason"
            )
            if (
                all(reuse_values[key] is not None for key, _ in fields)
                and reuse_reason is not None
            ):
                reuse_mismatch = [
                    (key, reuse_values[key], expected)
                    for key, expected in fields
                    if reuse_values[key] != expected
                ]
                if not reuse_mismatch:
                    reuse_ok = True
                else:
                    for key, actual, expected in reuse_mismatch:
                        problems.gap(
                            path + "reuse." + key,
                            "reuse %s %r does not match record %s %r"
                            % (key, actual, key, expected),
                        )
    if direct_mismatch and not (allow_reuse and reuse_ok):
        for key, actual, expected in direct_mismatch:
            message = "%s %r does not match record %s %r" % (
                key,
                actual,
                key,
                expected,
            )
            if allow_reuse:
                message += (
                    " (or provide a matching reuse link with a reason)"
                )
            problems.gap(
                path + key,
                message,
            )


def parse_local_pointer(pointer):
    """Split a local JSON Pointer into unescaped tokens, or return None."""
    if not pointer.startswith("/"):
        return None
    tokens = []
    for raw in pointer.split("/")[1:]:
        chars = []
        index = 0
        while index < len(raw):
            char = raw[index]
            if char == "~":
                if index + 1 >= len(raw):
                    return None
                following = raw[index + 1]
                if following == "0":
                    chars.append("~")
                elif following == "1":
                    chars.append("/")
                else:
                    return None
                index += 2
            else:
                chars.append(char)
                index += 1
        tokens.append("".join(chars))
    return tokens


def resolve_local_pointer(document, tokens):
    """Resolve local JSON Pointer tokens in document, or return _MISSING."""
    current = document
    for token in tokens:
        if isinstance(current, dict):
            if token not in current:
                return _MISSING
            current = current[token]
        elif isinstance(current, list):
            if (
                token == "-"
                or not token
                or any(char < "0" or char > "9" for char in token)
            ):
                return _MISSING
            if len(token) > 1 and token[0] == "0":
                return _MISSING
            index = int(token)
            if index >= len(current):
                return _MISSING
            current = current[index]
        else:
            return _MISSING
    return current


def check_pointer_list(document, item, key, path, problems):
    field = path + key
    if key not in item or item[key] is None:
        problems.gap(field, "%s is missing" % key)
        return None
    value = item[key]
    if not isinstance(value, list):
        problems.invalid_input(field, "must be a list of local JSON Pointer strings")
        return None
    for index, pointer in enumerate(value):
        ref_field = "%s[%d]" % (field, index)
        if not isinstance(pointer, str) or not pointer.strip():
            problems.invalid_input(
                ref_field, "must be a non-empty local JSON Pointer string"
            )
            continue
        if not pointer.startswith("/"):
            problems.invalid_input(
                ref_field,
                "must be a local JSON Pointer starting with '/': %r" % pointer,
            )
            continue
        tokens = parse_local_pointer(pointer)
        if tokens is None:
            problems.invalid_input(
                ref_field, "invalid JSON Pointer escape sequence in %r" % pointer
            )
            continue
        resolved = resolve_local_pointer(document, tokens)
        if resolved is _MISSING or resolved is None:
            problems.gap(
                ref_field,
                "JSON Pointer %r does not resolve to a recorded fact" % pointer,
            )
    return value


def check_string_list(parent, key, path, problems):
    if key not in parent or parent[key] is None:
        return None
    field = path + key
    value = parent[key]
    if not isinstance(value, list):
        problems.invalid_input(field, "must be a list of non-empty strings")
        return None
    for index, entry in enumerate(value):
        if not isinstance(entry, str) or not entry.strip():
            problems.invalid_input(
                "%s[%d]" % (field, index), "must be a non-empty string"
            )
    return value


def check_optional_text(obj, key, path, problems, label=None):
    if key not in obj or obj[key] is None:
        return None
    field = path + key
    value = obj[key]
    if not isinstance(value, str):
        problems.invalid_input(field, "must be a string")
        return None
    if not value.strip():
        problems.gap(field, "%s is blank" % (label or key))
        return None
    return value.strip()


def check_acceptance_optional(data, problems):
    acceptance_ids = []
    if "acceptance" not in data or data["acceptance"] is None:
        return acceptance_ids
    acceptance = check_list(data, "acceptance", "", problems)
    if acceptance is None:
        return acceptance_ids
    for index, item in enumerate(acceptance):
        path = "acceptance[%d]" % index
        if not isinstance(item, dict):
            problems.invalid_input(path, "must be an object with id and criterion")
            continue
        item_id = check_text(item, "id", path + ".", problems, "acceptance id")
        check_text(item, "criterion", path + ".", problems, "acceptance criterion")
        if item_id is not None:
            if item_id in acceptance_ids:
                problems.gap(path + ".id", "duplicate acceptance id %r" % item_id)
            else:
                acceptance_ids.append(item_id)
    return acceptance_ids


def check_handoff_acceptance_ids(item, path, problems, acceptance_id_set):
    if "acceptance_ids" not in item or item["acceptance_ids"] is None:
        return
    field = path + ".acceptance_ids"
    value = item["acceptance_ids"]
    if not isinstance(value, list):
        problems.invalid_input(field, "must be a list of acceptance id strings")
        return
    seen = []
    for index, ref in enumerate(value):
        ref_field = "%s[%d]" % (field, index)
        if not isinstance(ref, str) or not ref.strip():
            problems.invalid_input(
                ref_field, "must be a non-empty acceptance id string"
            )
            continue
        ref = ref.strip()
        if ref in seen:
            problems.gap(ref_field, "duplicate acceptance id %r" % ref)
            continue
        seen.append(ref)
        if ref not in acceptance_id_set:
            problems.gap(
                ref_field, "references unknown acceptance id %r" % ref
            )


def check_handoff_next(item, path, problems):
    if "next" not in item or item["next"] is None:
        return
    field = path + ".next"
    value = item["next"]
    if not isinstance(value, dict):
        problems.invalid_input(field, "must be an object with owner and action")
        return
    check_text(value, "owner", field + ".", problems, "next owner")
    check_text(value, "action", field + ".", problems, "next action")
    if "stage" in value and value["stage"] is not None:
        check_enum(value, "stage", field + ".", HANDOFF_STAGES, problems)


def validate_handoff_fields(data, problems, acceptance_ids, check_identity=True):
    if check_identity:
        check_text(data, "feature", "", problems, "feature name")
        check_text(data, "goal", "", problems, "user outcome goal")
    if "schema_version" not in data or data["schema_version"] is None:
        problems.gap("schema_version", "schema_version is missing; expected 1")
    else:
        schema_version = data["schema_version"]
        if isinstance(schema_version, bool) or not isinstance(schema_version, int):
            problems.invalid_input("schema_version", "must be the integer 1")
        elif schema_version != SCHEMA_VERSION:
            problems.invalid_input(
                "schema_version",
                "unsupported schema_version %r; expected 1" % schema_version,
            )
    work_id = check_text(data, "id", "", problems, "work id")
    handoffs = check_list(data, "handoffs", "", problems)
    if handoffs is None:
        return work_id, None
    if not handoffs:
        problems.gap("handoffs", "at least one handoff entry is required")
        return work_id, handoffs
    seen_ids = {}
    acceptance_id_set = set(acceptance_ids)
    for index, item in enumerate(handoffs):
        path = "handoffs[%d]" % index
        if not isinstance(item, dict):
            problems.invalid_input(path, "must be an object")
            continue
        handoff_id = check_text(item, "id", path + ".", problems, "handoff id")
        if handoff_id is not None:
            if handoff_id in seen_ids:
                problems.gap(
                    path + ".id",
                    "duplicate handoff id %r (also at %s)"
                    % (handoff_id, seen_ids[handoff_id]),
                )
            else:
                seen_ids[handoff_id] = path
        check_enum(item, "stage", path + ".", HANDOFF_STAGES, problems)
        check_text(item, "owner", path + ".", problems, "handoff owner")
        status = check_enum(item, "status", path + ".", HANDOFF_STATUSES, problems)
        check_pointer_list(data, item, "inputs", path + ".", problems)
        outputs = check_pointer_list(data, item, "outputs", path + ".", problems)
        if status == "done" and outputs is not None and not outputs:
            problems.gap(path + ".outputs", "a done handoff requires at least one output")
        check_optional_text(item, "decision", path + ".", problems)
        check_string_list(item, "skills", path + ".", problems)
        check_string_list(item, "evidence", path + ".", problems)
        check_handoff_acceptance_ids(item, path, problems, acceptance_id_set)
        check_handoff_next(item, path, problems)
    return work_id, handoffs


def validate_handoff_document(data):
    problems = Problems()
    if not isinstance(data, dict):
        problems.invalid_input("record", "top-level JSON value must be an object")
        return EXIT_INVALID, invalid_payload("handoff", problems.invalid)
    check_text(data, "feature", "", problems, "feature name")
    check_text(data, "goal", "", problems, "user outcome goal")
    acceptance_ids = check_acceptance_optional(data, problems)
    work_id, handoffs = validate_handoff_fields(
        data, problems, acceptance_ids, check_identity=False
    )
    if problems.invalid:
        return EXIT_INVALID, invalid_payload("handoff", problems.invalid)
    if problems.gaps:
        payload = {
            "ok": False,
            "error": "insufficient_conditions",
            "stage": "handoff",
            "problems": problems.gaps,
        }
        if work_id is not None:
            payload["id"] = work_id
        return EXIT_INSUFFICIENT, payload
    payload = {
        "ok": True,
        "stage": "handoff",
        "id": work_id,
        "handoff_count": len(handoffs),
        "problems": [],
    }
    version = data.get("version")
    if isinstance(version, str) and version.strip():
        payload["version"] = version
    target = data.get("target")
    if isinstance(target, str) and target.strip():
        payload["target"] = target
    return EXIT_OK, payload


def validate_check(data, stage):
    if stage == "handoff":
        return validate_handoff_document(data)
    problems = Problems()
    if not isinstance(data, dict):
        problems.invalid_input("record", "top-level JSON value must be an object")
        return EXIT_INVALID, invalid_payload(stage, problems.invalid)

    check_text(data, "feature", "", problems, "feature name")
    version = check_text(data, "version", "", problems)
    requirements_version = check_text(
        data, "requirements_version", "", problems, "requirements version"
    )
    target = check_text(data, "target", "", problems, "release target")
    check_text(data, "goal", "", problems, "user outcome goal")

    acceptance_ids = []
    acceptance = check_list(data, "acceptance", "", problems)
    if acceptance is not None:
        if not acceptance:
            problems.gap("acceptance", "at least one acceptance criterion is required")
        for index, item in enumerate(acceptance):
            path = "acceptance[%d]" % index
            if not isinstance(item, dict):
                problems.invalid_input(path, "must be an object with id and criterion")
                continue
            item_id = check_text(item, "id", path + ".", problems, "acceptance id")
            check_text(item, "criterion", path + ".", problems, "acceptance criterion")
            if item_id is not None:
                if item_id in acceptance_ids:
                    problems.gap(path + ".id", "duplicate acceptance id %r" % item_id)
                else:
                    acceptance_ids.append(item_id)

    if "schema_version" in data or "handoffs" in data:
        validate_handoff_fields(
            data, problems, acceptance_ids, check_identity=False
        )

    required_ids = []
    required_checks = check_list(data, "required_checks", "", problems)
    covered = set()
    if required_checks is not None:
        if not required_checks:
            problems.gap("required_checks", "at least one required check is required")
        for index, item in enumerate(required_checks):
            path = "required_checks[%d]" % index
            if not isinstance(item, dict):
                problems.invalid_input(path, "must be an object with id and acceptance")
                continue
            item_id = check_text(item, "id", path + ".", problems, "required check id")
            if item_id is not None:
                if item_id in required_ids:
                    problems.gap(path + ".id", "duplicate required check id %r" % item_id)
                else:
                    required_ids.append(item_id)
            refs = check_list(item, "acceptance", path + ".", problems, "acceptance reference list")
            if refs is None:
                continue
            if not refs:
                problems.gap(path + ".acceptance", "must reference at least one acceptance id")
            for ref_index, ref in enumerate(refs):
                ref_field = "%s.acceptance[%d]" % (path, ref_index)
                if not isinstance(ref, str) or not ref.strip():
                    problems.invalid_input(ref_field, "must be a non-empty acceptance id string")
                    continue
                ref = ref.strip()
                if acceptance_ids and ref not in acceptance_ids:
                    problems.gap(ref_field, "references unknown acceptance id %r" % ref)
                covered.add(ref)
        if acceptance_ids:
            for item_id in acceptance_ids:
                if item_id not in covered:
                    problems.gap(
                        "required_checks",
                        "acceptance id %r has no required check" % item_id,
                    )

    checks = check_list(data, "checks", "", problems)
    seen_checks = {}
    if checks is not None:
        if not checks:
            problems.gap("checks", "at least one check result is required")
        for index, item in enumerate(checks):
            path = "checks[%d]" % index
            if not isinstance(item, dict):
                problems.invalid_input(path, "must be an object")
                continue
            item_id = check_text(item, "id", path + ".", problems, "check id")
            check_scope(
                item,
                path + ".",
                problems,
                version,
                requirements_version,
                target,
            )
            status = check_enum(item, "status", path + ".", CHECK_STATUSES, problems)
            check_text(item, "evidence", path + ".", problems, "evidence reference")
            if item_id is not None:
                if item_id in seen_checks:
                    problems.gap(path + ".id", "duplicate check result id %r" % item_id)
                else:
                    seen_checks[item_id] = status
            if status is not None and status != "passed":
                problems.gap(
                    path + ".status",
                    "check %r has status %r, not 'passed'" % (item_id or "?", status),
                )
        if required_ids:
            for required_id in required_ids:
                if required_id not in seen_checks:
                    problems.gap("checks", "missing result for required check %r" % required_id)
            for item_id in seen_checks:
                if item_id not in required_ids:
                    problems.gap("checks", "result for %r is not in required_checks" % item_id)

    review = check_object(data, "review", "", problems)
    if review is not None:
        check_scope(
            review,
            "review.",
            problems,
            version,
            requirements_version,
            allow_reuse=False,
        )
        has_exempt = "exempt" in review and review["exempt"] is not None
        if has_exempt:
            conflicting = [
                key
                for key in ("depth", "independent", "conclusion", "evidence", "human_approval")
                if key in review and review[key] is not None
            ]
            if conflicting:
                problems.gap(
                    "review",
                    "review cannot combine exempt with review fields: %s"
                    % ", ".join(conflicting),
                )
            exempt = review["exempt"]
            if not isinstance(exempt, dict):
                problems.invalid_input("review.exempt", "must be an object with category and reason")
            else:
                check_enum(exempt, "category", "review.exempt.", EXEMPT_CATEGORIES, problems)
                check_text(
                    exempt,
                    "reason",
                    "review.exempt.",
                    problems,
                    "exemption reason",
                )
        else:
            depth = check_enum(review, "depth", "review.", REVIEW_DEPTHS, problems)
            independent = check_bool(review, "independent", "review.", problems)
            if independent is False:
                problems.gap(
                    "review.independent",
                    "independent review is required for depth %s" % (depth or "D/L/M/H"),
                )
            conclusion = check_enum(
                review, "conclusion", "review.", REVIEW_CONCLUSIONS, problems
            )
            if conclusion is not None and conclusion != "pass":
                problems.gap(
                    "review.conclusion",
                    "review conclusion is %r, not 'pass'" % conclusion,
                )
            check_text(review, "evidence", "review.", problems, "review evidence reference")
            check_text(review, "reason", "review.", problems, "review reason")
            if depth == "H":
                approval = check_object(
                    review, "human_approval", "review.", problems, "human approval"
                )
                if approval is not None:
                    check_scope(
                        approval,
                        "review.human_approval.",
                        problems,
                        version,
                        requirements_version,
                        allow_reuse=False,
                    )
                    approved = check_bool(
                        approval, "approved", "review.human_approval.", problems
                    )
                    if approved is False:
                        problems.gap(
                            "review.human_approval.approved",
                            "human approval is required for depth H",
                        )
                    check_text(
                        approval, "approver", "review.human_approval.", problems, "approver"
                    )
                    check_text(
                        approval,
                        "evidence",
                        "review.human_approval.",
                        problems,
                        "human approval evidence reference",
                    )

    issues = check_list(
        data,
        "open_major_issues",
        "",
        problems,
        "open_major_issues (use [] when none remain)",
    )
    if issues is not None:
        valid_issue_texts = []
        for index, issue in enumerate(issues):
            if not isinstance(issue, str) or not issue.strip():
                problems.invalid_input(
                    "open_major_issues[%d]" % index,
                    "must be a non-empty description string",
                )
            else:
                valid_issue_texts.append(issue.strip())
        if valid_issue_texts:
            problems.gap(
                "open_major_issues",
                "unresolved major issues remain: " + "; ".join(valid_issue_texts),
            )

    readiness = check_object(data, "readiness", "", problems)
    if readiness is not None:
        authority = readiness.get("authority")
        if "authority" not in readiness or authority is None:
            problems.gap("readiness.authority", "release authority is missing")
        elif isinstance(authority, str):
            problems.gap(
                "readiness.authority",
                "release authority must be an object recording version, "
                "requirements_version, target, approved_by, and evidence; "
                "a plain string is not enough",
            )
        elif not isinstance(authority, dict):
            problems.invalid_input("readiness.authority", "must be an object")
        else:
            authority_version = check_text(
                authority, "version", "readiness.authority.", problems
            )
            authority_req = check_text(
                authority, "requirements_version", "readiness.authority.", problems
            )
            authority_target = check_text(
                authority, "target", "readiness.authority.", problems
            )
            check_text(
                authority,
                "approved_by",
                "readiness.authority.",
                problems,
                "approver",
            )
            check_text(
                authority,
                "evidence",
                "readiness.authority.",
                problems,
                "authority evidence reference",
            )
            if (
                authority_version is not None
                and version is not None
                and authority_version != version
            ):
                problems.gap(
                    "readiness.authority.version",
                    "release authority is for version %r, not %r"
                    % (authority_version, version),
                )
            if (
                authority_req is not None
                and requirements_version is not None
                and authority_req != requirements_version
            ):
                problems.gap(
                    "readiness.authority.requirements_version",
                    "release authority is for requirements version %r, not %r"
                    % (authority_req, requirements_version),
                )
            if (
                authority_target is not None
                and target is not None
                and authority_target != target
            ):
                problems.gap(
                    "readiness.authority.target",
                    "release authority target %r does not match release target %r"
                    % (authority_target, target),
                )
        environment = check_text(readiness, "environment", "readiness.", problems)
        if environment is not None and target is not None and environment != target:
            problems.gap(
                "readiness.environment",
                "environment %r does not match release target %r" % (environment, target),
            )
        env_ready = check_bool(readiness, "environment_ready", "readiness.", problems)
        if env_ready is False:
            problems.gap("readiness.environment_ready", "target environment is not ready")
        check_text(readiness, "recovery", "readiness.", problems, "recovery plan")
        check_text(readiness, "stop", "readiness.", problems, "stop plan")

    if stage in ("released", "observed"):
        release = check_object(data, "release", "", problems)
        if release is not None:
            release_version = check_text(release, "version", "release.", problems)
            if (
                release_version is not None
                and version is not None
                and release_version != version
            ):
                problems.gap(
                    "release.version",
                    "release record is for version %r, not %r"
                    % (release_version, version),
                )
            release_target = check_text(release, "target", "release.", problems)
            if release_target is not None and target is not None and release_target != target:
                problems.gap(
                    "release.target",
                    "release target %r does not match record target %r"
                    % (release_target, target),
                )
            check_text(release, "released_at", "release.", problems, "release time")
            check_text(release, "evidence", "release.", problems, "release evidence reference")
            smoke = check_object(release, "smoke", "release.", problems, "smoke check")
            if smoke is not None:
                smoke_version = check_text(smoke, "version", "release.smoke.", problems)
                if (
                    smoke_version is not None
                    and version is not None
                    and smoke_version != version
                ):
                    problems.gap(
                        "release.smoke.version",
                        "smoke check is for version %r, not %r"
                        % (smoke_version, version),
                    )
                smoke_target = check_text(smoke, "target", "release.smoke.", problems)
                expected_smoke_target = (
                    release_target if release_target is not None else target
                )
                if (
                    smoke_target is not None
                    and expected_smoke_target is not None
                    and smoke_target != expected_smoke_target
                ):
                    problems.gap(
                        "release.smoke.target",
                        "smoke target %r does not match release target %r"
                        % (smoke_target, expected_smoke_target),
                    )
                smoke_status = check_enum(
                    smoke, "status", "release.smoke.", CHECK_STATUSES, problems
                )
                if smoke_status is not None and smoke_status != "passed":
                    problems.gap(
                        "release.smoke.status",
                        "smoke check has status %r, not 'passed'" % smoke_status,
                    )
                check_text(
                    smoke,
                    "evidence",
                    "release.smoke.",
                    problems,
                    "smoke evidence reference",
                )

    observation_info = None
    if stage == "observed":
        observation = check_object(data, "observation", "", problems)
        if observation is not None:
            obs_version = check_text(observation, "version", "observation.", problems)
            if obs_version is not None and version is not None and obs_version != version:
                problems.gap(
                    "observation.version",
                    "observation is for version %r, not %r" % (obs_version, version),
                )
            obs_target = check_text(observation, "target", "observation.", problems)
            if obs_target is not None and target is not None and obs_target != target:
                problems.gap(
                    "observation.target",
                    "observation target %r does not match record target %r"
                    % (obs_target, target),
                )
            check_text(observation, "metric", "observation.", problems)
            direction = check_enum(
                observation, "direction", "observation.", OBSERVATION_DIRECTIONS, problems
            )
            target_value = check_number(
                observation, "target_value", "observation.", problems, "target value"
            )
            measured_value = check_number(
                observation, "measured_value", "observation.", problems, "measured value"
            )
            if "unit" in observation and observation["unit"] is not None:
                check_text(observation, "unit", "observation.", problems)
            check_text(observation, "measured_at", "observation.", problems, "measurement time")
            check_text(
                observation, "evidence", "observation.", problems, "measurement evidence reference"
            )
            result = check_enum(
                observation, "result", "observation.", OBSERVATION_RESULTS, problems
            )
            stop_condition_met = check_bool(
                observation, "stop_condition_met", "observation.", problems
            )
            decision = check_enum(
                observation, "decision", "observation.", OBSERVATION_DECISIONS, problems
            )
            check_text(
                observation,
                "decision_reason",
                "observation.",
                problems,
                "decision reason",
            )
            check_text(
                observation,
                "decision_evidence",
                "observation.",
                problems,
                "decision evidence reference",
            )
            if (
                direction is not None
                and target_value is not None
                and measured_value is not None
            ):
                meets_target = (
                    measured_value >= target_value
                    if direction == "at_least"
                    else measured_value <= target_value
                )
                if result == "met" and not meets_target:
                    problems.gap(
                        "observation.result",
                        "recorded result 'met' contradicts measured value %s against "
                        "target %s (%s)" % (measured_value, target_value, direction),
                    )
                if result == "not_met" and meets_target:
                    problems.gap(
                        "observation.result",
                        "recorded result 'not_met' contradicts measured value %s "
                        "against target %s (%s)" % (measured_value, target_value, direction),
                    )
            if result == "abnormal":
                if stop_condition_met is False:
                    problems.gap(
                        "observation.stop_condition_met",
                        "abnormal result requires stop_condition_met: true",
                    )
                if decision == "continue":
                    problems.gap(
                        "observation.decision",
                        "abnormal result requires decision 'fix' or 'stop', not 'continue'",
                    )
            elif result in ("met", "not_met") and stop_condition_met is True:
                problems.gap(
                    "observation.stop_condition_met",
                    "stop_condition_met is true; record result as 'abnormal'",
                )
            if result is not None:
                observation_info = {
                    "result": result,
                    "goal_met": result == "met",
                    "decision": decision,
                    "stop_condition_met": stop_condition_met,
                }

    if problems.invalid:
        return EXIT_INVALID, invalid_payload(stage, problems.invalid)
    if problems.gaps:
        return EXIT_INSUFFICIENT, {
            "ok": False,
            "error": "insufficient_conditions",
            "stage": stage,
            "version": version,
            "target": target,
            "problems": problems.gaps,
        }
    payload = {
        "ok": True,
        "stage": stage,
        "version": version,
        "target": target,
        "problems": [],
    }
    if observation_info is not None:
        payload.update(observation_info)
    return EXIT_OK, payload


def invalid_payload(stage, problems):
    payload = {
        "ok": False,
        "error": "invalid_input",
        "problems": problems,
    }
    if stage is not None:
        payload["stage"] = stage
    return payload


def trial_text(obj, key, prefix, problems):
    field = prefix + key
    if key not in obj or obj[key] is None:
        problems.invalid_input(field, "is required")
        return None
    value = obj[key]
    if not isinstance(value, str):
        problems.invalid_input(field, "must be a string")
        return None
    if not value.strip():
        problems.invalid_input(field, "must not be blank")
        return None
    return value.strip()


def trial_bool(obj, key, prefix, problems):
    field = prefix + key
    if key not in obj or obj[key] is None:
        problems.invalid_input(field, "is required (true or false)")
        return None
    value = obj[key]
    if not isinstance(value, bool):
        problems.invalid_input(field, "must be true or false")
        return None
    return value


def trial_tokens(obj, prefix, problems):
    field = prefix + "tokens"
    if "tokens" not in obj or obj["tokens"] is None:
        problems.invalid_input(field, "is required")
        return None
    value = obj["tokens"]
    if isinstance(value, bool) or not isinstance(value, int):
        problems.invalid_input(field, "must be a non-negative integer")
        return None
    if value < 0:
        problems.invalid_input(field, "must be zero or greater")
        return None
    return value


def trial_elapsed(obj, prefix, problems):
    field = prefix + "elapsed_seconds"
    if "elapsed_seconds" not in obj or obj["elapsed_seconds"] is None:
        problems.invalid_input(field, "is required")
        return None
    value = obj["elapsed_seconds"]
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        problems.invalid_input(field, "must be a finite number")
        return None
    if value < 0:
        problems.invalid_input(field, "must be zero or greater")
        return None
    return value


def trial_cost(obj, prefix, problems):
    if "cost" not in obj or obj["cost"] is None:
        return None
    field = prefix + "cost"
    cost = obj["cost"]
    if not isinstance(cost, dict):
        problems.invalid_input(field, "must be an object with amount and currency")
        return None
    amount = None
    if "amount" not in cost or cost["amount"] is None:
        problems.invalid_input(field + ".amount", "is required")
    else:
        value = cost["amount"]
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            problems.invalid_input(field + ".amount", "must be a finite number")
        elif value < 0:
            problems.invalid_input(field + ".amount", "must be zero or greater")
        else:
            amount = value
    currency = None
    if "currency" not in cost or cost["currency"] is None:
        problems.invalid_input(field + ".currency", "is required")
    elif not isinstance(cost["currency"], str) or not cost["currency"].strip():
        problems.invalid_input(field + ".currency", "must be a non-empty string")
    else:
        currency = cost["currency"].strip()
    if amount is None or currency is None:
        return None
    return {"amount": amount, "currency": currency}


def summarize_trials(trials):
    groups = {}
    order = []
    for trial in trials:
        key = (
            trial["task"],
            trial["evaluation_set"],
            trial["condition"],
            trial["model"],
            trial["procedure_version"],
        )
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(trial)
    return order, groups


def summarize_group(group):
    total = len(group)
    passed = sum(1 for trial in group if trial["passed"])
    failed = total - passed
    token_values = [trial["tokens"] for trial in group]
    elapsed_values = [trial["elapsed_seconds"] for trial in group]
    tokens_total = sum(token_values)
    elapsed_total = round(sum(elapsed_values), 6)
    with_cost = [trial for trial in group if trial["cost"] is not None]
    missing_cost = [trial["trial_id"] for trial in group if trial["cost"] is None]
    if not with_cost:
        cost_total = None
        currency = None
        cost_complete = False
    elif missing_cost:
        cost_total = None
        currency = with_cost[0]["cost"]["currency"]
        cost_complete = False
    else:
        cost_total = round(sum(trial["cost"]["amount"] for trial in with_cost), 6)
        currency = with_cost[0]["cost"]["currency"]
        cost_complete = True

    if passed == 0:
        per_tokens = None
        per_elapsed = None
        per_cost = None
        reason = "no_passed_trials"
    else:
        per_tokens = round(tokens_total / passed, 6)
        per_elapsed = round(elapsed_total / passed, 6)
        if cost_complete:
            per_cost = round(cost_total / passed, 6)
            reason = None
        else:
            per_cost = None
            reason = "cost_missing" if not with_cost else "cost_incomplete"

    small_sample = total < SMALL_SAMPLE_LIMIT
    caveat = None
    if small_sample:
        caveat = (
            "Only %d trial%s: treat this pass rate as an indication from a "
            "small sample, not a definitive result."
            % (total, "" if total == 1 else "s")
        )
    return {
        "task": group[0]["task"],
        "evaluation_set": group[0]["evaluation_set"],
        "condition": group[0]["condition"],
        "model": group[0]["model"],
        "procedure_version": group[0]["procedure_version"],
        "trials": total,
        "passed": passed,
        "failed": failed,
        "pass_rate": round(passed / total, 6),
        "trial_results": [
            {"trial_id": trial["trial_id"], "passed": trial["passed"]}
            for trial in group
        ],
        "spread": {
            "tokens": {"min": min(token_values), "max": max(token_values)},
            "elapsed_seconds": {
                "min": min(elapsed_values),
                "max": max(elapsed_values),
            },
        },
        "totals": {
            "tokens": tokens_total,
            "elapsed_seconds": elapsed_total,
            "cost": cost_total,
            "cost_currency": currency,
            "cost_complete": cost_complete,
            "missing_cost_trials": missing_cost,
        },
        "cost_per_passed": {
            "tokens": per_tokens,
            "elapsed_seconds": per_elapsed,
            "cost": per_cost,
            "reason": reason,
        },
        "small_sample": small_sample,
        "caveat": caveat,
    }


def summarize(path):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return EXIT_INVALID, invalid_payload(
            None,
            [{"field": "file", "message": "cannot read %s: %s" % (path, exc)}],
        )
    problems = Problems()
    raw_rows = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        label = "line %d" % number
        try:
            row = json.loads(line, parse_constant=reject_constant)
        except (json.JSONDecodeError, ValueError) as exc:
            problems.invalid_input(label, "invalid JSON: %s" % exc)
            continue
        if not isinstance(row, dict):
            problems.invalid_input(label, "each line must be a JSON object")
            continue
        raw_rows.append((label, row))
    if problems.invalid:
        return EXIT_INVALID, invalid_payload(None, problems.invalid)
    if not raw_rows:
        return EXIT_INSUFFICIENT, {
            "ok": False,
            "error": "insufficient_data",
            "problems": [{"field": "file", "message": "no trial rows were found"}],
        }

    trials = []
    seen_ids = {}
    for label, row in raw_rows:
        prefix = label + "."
        trial_id = trial_text(row, "trial_id", prefix, problems)
        if trial_id is not None:
            if trial_id in seen_ids:
                problems.invalid_input(
                    prefix + "trial_id",
                    "duplicate trial_id %r (also on %s)" % (trial_id, seen_ids[trial_id]),
                )
            else:
                seen_ids[trial_id] = label
        trial = {
            "trial_id": trial_id,
            "task": trial_text(row, "task", prefix, problems),
            "condition": trial_text(row, "condition", prefix, problems),
            "evaluation_set": trial_text(row, "evaluation_set", prefix, problems),
            "model": trial_text(row, "model", prefix, problems),
            "procedure_version": trial_text(row, "procedure_version", prefix, problems),
            "passed": trial_bool(row, "passed", prefix, problems),
            "tokens": trial_tokens(row, prefix, problems),
            "elapsed_seconds": trial_elapsed(row, prefix, problems),
            "cost": trial_cost(row, prefix, problems),
        }
        trials.append(trial)
    if problems.invalid:
        return EXIT_INVALID, invalid_payload(None, problems.invalid)

    order, groups = summarize_trials(trials)
    for key in order:
        group = groups[key]
        currencies = sorted(
            {trial["cost"]["currency"] for trial in group if trial["cost"] is not None}
        )
        if len(currencies) > 1:
            problems.invalid_input(
                "groups",
                "trials for task %r, evaluation_set %r, condition %r, model %r, "
                "procedure_version %r mix currencies: %s"
                % (key[0], key[1], key[2], key[3], key[4], ", ".join(currencies)),
            )
    if problems.invalid:
        return EXIT_INVALID, invalid_payload(None, problems.invalid)

    summaries = [summarize_group(groups[key]) for key in order]
    return EXIT_OK, {
        "ok": True,
        "trial_count": len(trials),
        "group_count": len(summaries),
        "groups": summaries,
        "note": (
            "Groups are keyed by task, evaluation_set, condition, model, and "
            "procedure_version; totals are never pooled across groups. "
            "Cost per pass includes all trials, including failures, and is "
            "null when no trial passed or cost is missing."
        ),
    }


def parse_args(argv):
    if not argv:
        raise CliError("missing command; " + USAGE)
    if argv[0] in ("-h", "--help"):
        return "help", None, None
    command = argv[0]
    if command == "check":
        path = None
        stage = None
        index = 1
        while index < len(argv):
            arg = argv[index]
            if arg == "--stage":
                if index + 1 >= len(argv):
                    raise CliError(
                        "--stage requires handoff, ready, released, or observed"
                    )
                stage = argv[index + 1]
                index += 2
            elif arg.startswith("--stage="):
                stage = arg.split("=", 1)[1]
                index += 1
            elif arg.startswith("-"):
                raise CliError("unknown option %r; %s" % (arg, USAGE))
            elif path is None:
                path = arg
                index += 1
            else:
                raise CliError("unexpected argument %r; %s" % (arg, USAGE))
        if path is None:
            raise CliError("check requires a JSON record path; " + USAGE)
        if stage is None:
            raise CliError(
                "check requires --stage handoff|ready|released|observed"
            )
        if stage != "handoff" and stage not in STAGES:
            raise CliError(
                "unknown stage %r; expected handoff, ready, released, or observed"
                % stage
            )
        return "check", path, stage
    if command == "view":
        path = None
        fmt = "markdown"
        lang = "en"
        index = 1
        while index < len(argv):
            arg = argv[index]
            if arg == "--format":
                if index + 1 >= len(argv):
                    raise CliError("--format requires html or markdown")
                fmt = argv[index + 1]
                index += 2
            elif arg.startswith("--format="):
                fmt = arg.split("=", 1)[1]
                index += 1
            elif arg == "--lang":
                if index + 1 >= len(argv):
                    raise CliError("--lang requires ja or en")
                lang = argv[index + 1]
                index += 2
            elif arg.startswith("--lang="):
                lang = arg.split("=", 1)[1]
                index += 1
            elif arg.startswith("-"):
                raise CliError("unknown option %r; %s" % (arg, USAGE))
            elif path is None:
                path = arg
                index += 1
            else:
                raise CliError("unexpected argument %r; %s" % (arg, USAGE))
        if path is None:
            raise CliError("view requires a JSON record path; " + USAGE)
        if fmt not in ("html", "markdown"):
            raise CliError(
                "unknown format %r; expected html or markdown" % fmt
            )
        if lang not in ("ja", "en"):
            raise CliError("unknown lang %r; expected ja or en" % lang)
        return "view", path, (fmt, lang)
    if command == "summarize":
        if len(argv) != 2:
            raise CliError("summarize requires exactly one JSONL path; " + USAGE)
        return "summarize", argv[1], None
    raise CliError("unknown command %r; %s" % (command, USAGE))


def view(path, fmt, lang):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return EXIT_INVALID, {
            "ok": False,
            "error": "invalid_input",
            "stage": "handoff",
            "problems": [
                {"field": "file", "message": "cannot read %s: %s" % (path, exc)}
            ],
        }, None
    problems = Problems()
    data = parse_json(text, "file", problems)
    if problems.invalid:
        return EXIT_INVALID, invalid_payload("handoff", problems.invalid), None
    code, payload = validate_handoff_document(data)
    if code != EXIT_OK:
        return code, payload, None
    scripts_dir = str(Path(__file__).resolve().parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    try:
        module = importlib.import_module("delivery_view")
    except Exception as exc:
        return EXIT_INVALID, {
            "ok": False,
            "error": "render_unavailable",
            "problems": [
                {"field": "view", "message": "cannot load delivery_view: %s" % exc}
            ],
        }, None
    render = getattr(module, "render", None)
    if not callable(render):
        return EXIT_INVALID, {
            "ok": False,
            "error": "render_unavailable",
            "problems": [
                {"field": "view", "message": "delivery_view.render is missing"}
            ],
        }, None
    try:
        rendered = render(data, fmt, lang)
    except Exception as exc:
        return EXIT_INVALID, {
            "ok": False,
            "error": "render_failed",
            "problems": [
                {"field": "view", "message": "render failed: %s" % exc}
            ],
        }, None
    if not isinstance(rendered, str):
        return EXIT_INVALID, {
            "ok": False,
            "error": "render_failed",
            "problems": [
                {"field": "view", "message": "render must return a string"}
            ],
        }, None
    return EXIT_OK, None, rendered


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    is_view = bool(argv) and argv[0] == "view"
    try:
        command, path, option = parse_args(argv)
    except CliError as exc:
        payload = {
            "ok": False,
            "error": "invalid_input",
            "problems": [{"field": "arguments", "message": str(exc)}],
        }
        if is_view:
            emit_error(payload)
        else:
            emit(payload)
        return EXIT_INVALID
    if command == "help":
        emit({"ok": True, "usage": USAGE})
        return EXIT_OK
    if command == "check":
        stage = option
        try:
            text = Path(path).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            emit(
                {
                    "ok": False,
                    "error": "invalid_input",
                    "stage": stage,
                    "problems": [
                        {"field": "file", "message": "cannot read %s: %s" % (path, exc)}
                    ],
                }
            )
            return EXIT_INVALID
        problems = Problems()
        data = parse_json(text, "file", problems)
        if problems.invalid:
            emit(invalid_payload(stage, problems.invalid))
            return EXIT_INVALID
        code, payload = validate_check(data, stage)
        emit(payload)
        return code
    if command == "view":
        fmt, lang = option
        code, payload, rendered = view(path, fmt, lang)
        if code != EXIT_OK:
            emit_error(payload)
            return code
        sys.stdout.write(rendered)
        return EXIT_OK
    code, payload = summarize(path)
    emit(payload)
    return code


if __name__ == "__main__":
    sys.exit(main())
