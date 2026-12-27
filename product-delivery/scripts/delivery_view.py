#!/usr/bin/env python3
"""Render a delivery handoff record as a concise HTML or Markdown view.

render(record, fmt, lang) is pure and uses only the Python standard library.
It reads a validated record, resolves local JSON Pointers, and returns text.
Missing optional data is omitted instead of invented, and recorded data is
shown once in one place.
"""

import html
import math
import re


MISSING = object()

TEXT_PAIRS = [
    ("record", "記録", "Record"),
    ("record_id", "記録ID", "Record ID"),
    ("goal", "目的", "Goal"),
    ("version", "版", "Version"),
    ("requirements_version", "要件版", "Requirements version"),
    ("target", "公開先", "Release target"),
    ("current", "現在地", "Current status"),
    ("current_heading", "現在地と判断", "Current status and judgment"),
    ("decision", "判断", "Decision"),
    ("judgment_heading", "判断", "Judgment"),
    ("next", "次", "Next"),
    ("result", "結果", "Result"),
    ("acceptance", "受入条件", "Acceptance criteria"),
    ("checks", "検証", "Checks"),
    ("review_heading", "レビューと承認", "Review and approval"),
    ("release_heading", "公開と測定", "Release and measurement"),
    ("flow_heading", "工程の流れ", "Delivery flow"),
    ("data_heading", "記録データ", "Recorded data"),
    ("details", "詳細", "Details"),
    ("owner", "担当", "Owner"),
    ("inputs", "入力", "Inputs"),
    ("outputs", "出力", "Outputs"),
    ("skills", "スキル", "Skills"),
    ("evidence", "証跡", "Evidence"),
    ("next_handoff", "次の引継ぎ", "Next handoff"),
    ("acceptance_ids", "受入条件", "Acceptance criteria"),
    ("review_approval", "承認（レビュー）", "Approval (review)"),
    ("release_authority", "公開許可", "Release authority"),
    ("coverage", "対象", "Coverage"),
    ("mismatch", "不一致", "mismatch"),
    ("record_short", "記録", "record"),
    ("release", "公開", "Release"),
    ("measurement", "効果測定", "Measurement"),
    ("review_exempt", "レビュー免除", "Review exemption"),
    ("depth", "深度", "Depth"),
    ("independent_yes", "独立レビューあり", "Independent review"),
    ("independent_no", "独立レビューなし", "No independent review"),
    ("human_approval", "人間の承認", "Human approval"),
    ("approved", "承認済み", "Approved"),
    ("not_approved", "未承認", "Not approved"),
    ("approver", "承認者", "Approver"),
    ("reason", "理由", "Reason"),
    ("environment", "環境", "Environment"),
    ("ready", "準備完了", "Ready"),
    ("not_ready", "未準備", "Not ready"),
    ("recovery_stop", "復旧・停止", "Recovery and stop"),
    ("recovery", "復旧", "Recovery"),
    ("stop", "停止", "Stop"),
    ("smoke", "スモーク", "Smoke"),
    ("metric", "指標", "Metric"),
    ("target_short", "目標", "Target"),
    ("measured_short", "実測", "Measured"),
    ("measured_at", "計測日時", "Measured at"),
    ("reuse", "再利用", "Reuse"),
    ("reuse_basis", "再利用の根拠", "Reuse basis"),
    ("decision_reason", "判断の理由", "Decision reason"),
    ("decision_evidence", "判断の根拠", "Decision evidence"),
    ("stop_condition_met", "停止条件に該当", "Stop condition met"),
    ("open_issues", "未解決の重大な問題", "Open major issues"),
    ("none", "なし", "None"),
    ("empty_string", "（空文字）", "(empty string)"),
    ("root_pointer", "（ルート）", "(root)"),
    ("ref_missing", "参照先なし", "Not found"),
    ("ref_not_local", "ローカル参照ではありません", "Not a local reference"),
    ("ref_syntax", "不正なポインタです", "Invalid pointer"),
    ("ref_not_string", "不正な参照です", "Invalid reference"),
    ("unrecorded", "未記録", "Not recorded"),
    ("separate_note", "承認・公開許可・公開・効果測定は別の記録です。", "Approval, release authority, release, and measurement are separate records."),
    ("footer", "記録された内容の要約です。", "A summary of the recorded data."),
    ("stage_plan", "企画", "Plan"),
    ("stage_design", "設計", "Design"),
    ("stage_implement", "実装", "Implement"),
    ("stage_verify", "検証", "Verify"),
    ("stage_release", "公開", "Release"),
    ("stage_observe", "公開後の確認", "Post-release"),
    ("status_done", "完了", "Done"),
    ("status_pending", "未完了", "Pending"),
    ("status_blocked", "停滞", "Blocked"),
    ("check_passed", "合格", "Passed"),
    ("check_failed", "不合格", "Failed"),
    ("check_not_run", "未実施", "Not run"),
    ("result_met", "達成", "Met"),
    ("result_not_met", "未達", "Not met"),
    ("result_abnormal", "異常", "Abnormal"),
    ("decision_continue", "継続", "Continue"),
    ("decision_fix", "修正", "Fix"),
    ("decision_stop", "停止", "Stop"),
    ("direction_at_least", "以上", "at least"),
    ("direction_at_most", "以下", "at most"),
    ("conclusion_pass", "通過", "Pass"),
    ("conclusion_changes_requested", "変更依頼", "Changes requested"),
    ("conclusion_blocked", "保留", "Blocked"),
    ("exempt_typo", "誤記", "Typo"),
    ("exempt_format", "整形", "Formatting"),
    ("exempt_link", "リンク", "Link"),
    ("comparison_meets", "実測 %s は目標「%s」を満たしています。", "Measured %s meets the target of %s."),
    ("comparison_fails", "実測 %s は目標「%s」を満たしていません。", "Measured %s does not meet the target of %s."),
]

TEXTS = {
    "ja": {key: ja for key, ja, _en in TEXT_PAIRS},
    "en": {key: en for key, _ja, en in TEXT_PAIRS},
}

CORE_POINTER_LABELS = {
    "feature": ("機能", "Feature"),
    "goal": ("目的", "Goal"),
    "id": ("記録ID", "Record ID"),
    "version": ("版", "Version"),
    "requirements_version": ("要件版", "Requirements version"),
    "target": ("公開先", "Release target"),
    "acceptance": ("受入条件", "Acceptance criteria"),
    "required_checks": ("必須確認", "Required checks"),
    "checks": ("検証", "Checks"),
    "review": ("レビュー", "Review"),
    "readiness": ("公開許可", "Release authority"),
    "release": ("公開", "Release"),
    "observation": ("効果測定", "Measurement"),
    "open_major_issues": ("重大な問題", "Open issues"),
    "handoffs": ("工程の流れ", "Delivery flow"),
    "result": ("結果", "Result"),
}

EXTRA_LABELS = {
    "problem": ("課題", "Problem"),
    "scope": ("範囲", "Scope"),
    "design": ("設計", "Design"),
    "risks": ("リスク", "Risks"),
    "implementation": ("実装", "Implementation"),
    "verification": ("検証内容", "Verification"),
    "rollout": ("段階公開", "Rollout"),
    "measurements": ("計測", "Measurements"),
    "artifacts": ("成果物", "Artifacts"),
    "note": ("注記", "Note"),
    "notes": ("注記", "Notes"),
    "change": ("変更", "Change"),
}

KEY_LABELS = dict(CORE_POINTER_LABELS)
KEY_LABELS.update(EXTRA_LABELS)

RESERVED_KEYS = frozenset(set(CORE_POINTER_LABELS) | {"schema_version"})


HTML_STYLE = """
:root{color-scheme:light dark;--bg:#f5f2ea;--surface:#fffdf8;--surface-2:#efeae0;--text:#1d232a;--muted:#5b6570;--border:#d7d0c2;--border-strong:#bfb6a5;--accent:#1d5c88;--code-bg:#f1ede4;--ok-bg:#e1f0e5;--ok-fg:#1c5a36;--warn-bg:#f6ebd2;--warn-fg:#77500e;--bad-bg:#f6e0dc;--bad-fg:#8a2e22;--radius:10px;--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;--sans:-apple-system,BlinkMacSystemFont,"Segoe UI","Hiragino Sans","Hiragino Kaku Gothic ProN","Noto Sans JP","Yu Gothic",sans-serif}
@media (prefers-color-scheme:dark){:root{--bg:#0f1216;--surface:#161a20;--surface-2:#1e242c;--text:#e7eaee;--muted:#a3adb9;--border:#323a45;--border-strong:#46505d;--accent:#8cc4ee;--code-bg:#20262e;--ok-bg:#163326;--ok-fg:#a5e2bd;--warn-bg:#362b15;--warn-fg:#f0d18b;--bad-bg:#3a1f1a;--bad-fg:#f2b1a6}}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--text);font-family:var(--sans);font-size:16px;line-height:1.65;overflow-wrap:anywhere}
main{max-width:920px;margin:0 auto;padding:clamp(18px,4vw,40px) clamp(14px,4vw,32px) 44px}
code{font-family:var(--mono);font-size:.85em;background:var(--code-bg);border-radius:4px;padding:.06em .3em;overflow-wrap:anywhere}
a{color:var(--accent);text-underline-offset:2px}
a:hover{text-decoration-thickness:2px}
h1,h2,h3{line-height:1.35}
h1{margin:4px 0 8px;font-size:clamp(1.5rem,3.4vw,2rem);letter-spacing:-.01em}
h2{margin:0 0 10px;font-size:1.18rem}
h3{margin:0 0 6px;font-size:.78rem;letter-spacing:.07em;text-transform:uppercase;color:var(--muted)}
p{margin:0 0 6px}
p:last-child{margin-bottom:0}
.doc-header{padding-bottom:16px;margin-bottom:20px;border-bottom:2px solid var(--border-strong)}
.eyebrow{margin:0 0 4px;color:var(--muted);font-size:.78rem;letter-spacing:.06em;text-transform:uppercase;display:flex;flex-wrap:wrap;gap:4px 8px;align-items:baseline}
.goal{font-size:1.02rem;margin-bottom:10px;max-width:75ch}
.goal b{color:var(--accent);margin-right:6px}
.meta{display:flex;flex-wrap:wrap;gap:4px 16px;margin:0;font-size:.82rem}
.meta>div{display:flex;gap:5px;align-items:baseline;min-width:0}
.meta dt{color:var(--muted)}
.meta dd{margin:0;min-width:0}
section{margin-top:26px}
.cards{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.card{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:12px 14px;min-width:0}
.card.wide{grid-column:1/-1}
.stage-line{display:flex;flex-wrap:wrap;gap:6px 8px;align-items:center;margin-bottom:6px}
.stage{font-size:1.08rem;font-weight:700}
.owner{font-weight:600}
.badge{display:inline-block;border-radius:999px;padding:1px 8px;font-size:.74rem;font-weight:700;background:var(--warn-bg);color:var(--warn-fg);white-space:nowrap}
.badge.done,.badge.passed,.badge.met{background:var(--ok-bg);color:var(--ok-fg)}
.badge.blocked,.badge.failed,.badge.abnormal{background:var(--bad-bg);color:var(--bad-fg)}
.badge.not_run{background:var(--code-bg);color:var(--muted)}
.kv{margin:0;display:grid;gap:4px}
.kv>div{display:grid;grid-template-columns:minmax(7em,auto) 1fr;gap:4px 10px;align-items:baseline}
.kv dt{color:var(--muted);font-size:.82rem}
.kv dd{margin:0;min-width:0}
.list{margin:0;padding-left:1.2em;display:grid;gap:4px}
.rows{list-style:none;margin:0;padding:0;display:grid;gap:8px}
.rows>li{background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:10px 12px}
.row-head{display:flex;flex-wrap:wrap;gap:4px 10px;align-items:baseline}
.muted{color:var(--muted);font-size:.86rem}
.evidence{color:var(--muted);font-size:.86rem;overflow-wrap:anywhere}
.blocks{display:grid;gap:14px}
.block{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:12px 14px}
.block>h3{font-size:.8rem;color:var(--text);text-transform:none;letter-spacing:0}
.metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:8px 0}
.metric{background:var(--surface-2);border-radius:8px;padding:8px 10px}
.metric span{display:block;font-size:.74rem;color:var(--muted)}
.metric strong{display:block;font-size:1rem;overflow-wrap:anywhere}
.comparison{margin:4px 0 8px}
.flow{list-style:none;margin:0;padding:0;display:grid;gap:10px}
.event{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);padding:12px 14px}
.event-head{display:flex;flex-wrap:wrap;gap:4px 9px;align-items:baseline}
.event-head .num{font-family:var(--mono);font-size:.76rem;color:var(--muted)}
.event-head .stage{font-size:1rem}
.event-head .owner{font-weight:500;font-size:.92rem;color:var(--muted)}
.event-head .eid{margin-left:auto;font-family:var(--mono);font-size:.72rem;color:var(--muted)}
.event-decision{margin:6px 0 4px}
.links{margin:4px 0 0;font-size:.9rem}
.links a{font-weight:600}
details{margin-top:8px;border-top:1px solid var(--border);padding-top:6px;font-size:.9rem}
details>summary{cursor:pointer;color:var(--accent);font-weight:600;font-size:.86rem}
details[open]>summary{margin-bottom:6px}
.details-body{display:grid;gap:4px}
.details-body p{margin:0}
details.data{background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:10px 12px;margin-top:8px;border-top:1px solid var(--border);padding-top:10px}
details.data>summary{color:var(--text);font-size:.95rem}
details.data>summary span{color:var(--muted);font-weight:400;font-size:.82rem;margin-left:6px}
.value-text{white-space:pre-wrap;overflow-wrap:anywhere}
.value-dl{margin:0;display:grid;gap:4px}
.value-row{display:grid;grid-template-columns:minmax(5em,auto) 1fr;gap:3px 8px;align-items:baseline}
.value-row>dt{color:var(--muted);font-size:.84rem}
.value-row>dd{margin:0;min-width:0}
.value-list{margin:0;padding-left:1.15em;display:grid;gap:2px}
.ref-error{color:var(--bad-fg)}
.unrecorded{color:var(--muted);font-style:italic}
.note{color:var(--muted);font-size:.82rem;margin-top:6px}
@media (max-width:720px){.cards{grid-template-columns:1fr}.card.wide{grid-column:auto}.metrics{grid-template-columns:1fr}.kv>div{grid-template-columns:1fr;gap:0}.event-head .eid{margin-left:0}}
@media (max-width:480px){.value-row{grid-template-columns:1fr;gap:0}}
"""


def _get(mapping, key):
    if not isinstance(mapping, dict) or key not in mapping:
        return MISSING
    value = mapping[key]
    return MISSING if value is None else value


def _opt(value):
    return None if value is MISSING else value


def _esc(value):
    return html.escape(str(value), quote=True)


def _is_number(value):
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and not (isinstance(value, float) and not math.isfinite(value))
    )


def _num(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value) if math.isfinite(value) else str(value)
    return str(value)


def _clip(text, limit):
    text = re.sub(r"\s+", " ", str(text)).strip()
    if len(text) <= limit:
        return text
    end = max(1, limit - 1)
    while (
        end > 0
        and end < len(text)
        and text[end - 1].isascii()
        and text[end - 1].isalnum()
        and text[end].isascii()
        and text[end].isalnum()
    ):
        end -= 1
    return (text[:end].rstrip() or text[: max(1, limit - 1)]) + "…"


def _enum(prefix, value, t):
    if value is MISSING or value is None:
        return t["unrecorded"]
    return t.get(prefix + value, value) if isinstance(value, str) else _value_summary(value, t, 40)


def _paren(lang, inner):
    return "（%s）" % inner if lang == "ja" else " (%s)" % inner


def _list_of(value):
    if value is MISSING or value is None:
        return []
    return value if isinstance(value, list) else [value]


def _value_summary(value, t, limit=60, depth=0):
    if value is MISSING or value is None:
        return t["unrecorded"]
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return _num(value)
    if isinstance(value, str):
        return _clip(value, limit) if value != "" else t["empty_string"]
    if depth > 3:
        return "…"
    if isinstance(value, dict):
        if not value:
            return t["none"]
        items = list(value.items())
        parts = [
            "%s: %s" % (key, _value_summary(item, t, 40, depth + 1))
            for key, item in items[:4]
        ]
        if len(items) > 4:
            parts.append("…")
        return _clip("; ".join(parts), limit)
    if isinstance(value, (list, tuple)):
        if not value:
            return t["none"]
        parts = [_value_summary(item, t, 40, depth + 1) for item in value[:4]]
        if len(value) > 4:
            parts.append("…")
        return _clip(", ".join(parts), limit)
    return _clip(str(value), limit)


def _scalar(value, t, limit=None):
    if value is MISSING or value is None:
        return t["unrecorded"]
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return _num(value)
    text = str(value)
    if text == "":
        return t["empty_string"]
    return _clip(text, limit) if limit is not None else text


def _qty(value, unit):
    if not _is_number(value):
        return None
    text = _num(value)
    if isinstance(unit, str) and unit.strip():
        cleaned = unit.strip()
        return text + "%" if cleaned == "%" else text + " " + cleaned
    return text


def _target_phrase(observation, lang, t):
    quantity = _qty(observation.get("target_value"), observation.get("unit"))
    if quantity is None:
        return None
    direction = observation.get("direction")
    if direction == "at_least":
        core = "%s 以上" % quantity if lang == "ja" else "at least %s" % quantity
        symbol = "≥ %s" % quantity
    elif direction == "at_most":
        core = "%s 以下" % quantity if lang == "ja" else "at most %s" % quantity
        symbol = "≤ %s" % quantity
    else:
        return quantity
    return "%s（%s）" % (core, symbol) if lang == "ja" else "%s (%s)" % (core, symbol)


def _unescape_token(token):
    out = []
    index = 0
    while index < len(token):
        char = token[index]
        if char == "~":
            if index + 1 >= len(token) or token[index + 1] not in "01":
                return None
            out.append("/" if token[index + 1] == "1" else "~")
            index += 2
        else:
            out.append(char)
            index += 1
    return "".join(out)


_ARRAY_INDEX = re.compile(r"^(?:0|[1-9][0-9]*)$")


def _resolve_pointer(record, pointer):
    """Resolve a local RFC 6901 JSON Pointer without file or network access."""
    if not isinstance(pointer, str):
        return False, "not_string"
    if pointer == "":
        return True, record
    if not pointer.startswith("/"):
        return False, "not_local"
    current = record
    for raw_token in pointer[1:].split("/"):
        token = _unescape_token(raw_token)
        if token is None:
            return False, "syntax"
        if isinstance(current, dict):
            if token not in current:
                return False, "missing"
            current = current[token]
        elif isinstance(current, list):
            if not _ARRAY_INDEX.match(token) or int(token) >= len(current):
                return False, "missing"
            current = current[int(token)]
        else:
            return False, "missing"
    return True, current


def _pointer_top(pointer):
    if not isinstance(pointer, str) or pointer == "" or not pointer.startswith("/"):
        return None
    return _unescape_token(pointer[1:].split("/", 1)[0])


def _is_top_pointer(pointer):
    return isinstance(pointer, str) and pointer.startswith("/") and "/" not in pointer[1:]


def _latest(record):
    handoffs = record.get("handoffs")
    if isinstance(handoffs, list) and handoffs and isinstance(handoffs[-1], dict):
        return handoffs[-1]
    return None


def _has_checks(record):
    for key in ("checks", "required_checks", "open_major_issues"):
        value = record.get(key)
        if isinstance(value, list) and value:
            return True
    return False


def _build_anchors(record):
    anchors = {}
    if _get(record, "feature") is not MISSING:
        anchors["feature"] = "fact-feature"
    if _get(record, "goal") is not MISSING:
        anchors["goal"] = "fact-goal"
    if _get(record, "id") is not MISSING:
        anchors["id"] = "fact-record-id"
    meta_keys = ("version", "requirements_version", "target")
    if any(_get(record, key) is not MISSING for key in meta_keys):
        for key in meta_keys:
            if _get(record, key) is not MISSING:
                anchors[key] = "fact-meta"
    acceptance = record.get("acceptance")
    if isinstance(acceptance, list) and acceptance:
        anchors["acceptance"] = "fact-acceptance"
    if _has_checks(record):
        for key in ("required_checks", "checks", "open_major_issues"):
            if _get(record, key) is not MISSING:
                anchors[key] = "fact-checks"
    if isinstance(record.get("review"), dict):
        anchors["review"] = "fact-review"
    if isinstance(record.get("readiness"), dict):
        anchors["readiness"] = "fact-authority"
    if isinstance(record.get("release"), dict):
        anchors["release"] = "fact-release"
    if isinstance(record.get("observation"), dict):
        anchors["observation"] = "fact-measurement"
    if _get(record, "result") is not MISSING:
        anchors["result"] = "fact-result"
    handoffs = record.get("handoffs")
    if isinstance(handoffs, list) and handoffs:
        anchors["handoffs"] = "flow"
    extras = []
    for index, (key, value) in enumerate(record.items()):
        if key in RESERVED_KEYS:
            continue
        slug = re.sub(r"[^A-Za-z0-9_-]+", "-", str(key)).strip("-").lower()
        anchor = "fact-data-%d%s" % (index, "-" + slug if slug else "")
        anchors[key] = anchor
        extras.append((key, value, anchor))
    return anchors, extras


def _core_evidence(record):
    refs = set()

    def add(value):
        if isinstance(value, str) and value.strip():
            refs.add(value.strip())

    for item in record.get("checks") or []:
        if isinstance(item, dict):
            add(item.get("evidence"))
    review = record.get("review")
    if isinstance(review, dict):
        add(review.get("evidence"))
        human = review.get("human_approval")
        if isinstance(human, dict):
            add(human.get("evidence"))
    readiness = record.get("readiness")
    if isinstance(readiness, dict) and isinstance(readiness.get("authority"), dict):
        add(readiness["authority"].get("evidence"))
    release = record.get("release")
    if isinstance(release, dict):
        add(release.get("evidence"))
        if isinstance(release.get("smoke"), dict):
            add(release["smoke"].get("evidence"))
    observation = record.get("observation")
    if isinstance(observation, dict):
        add(observation.get("evidence"))
        add(observation.get("decision_evidence"))
    return refs


def _event_evidence(event, core_refs):
    refs = event.get("evidence")
    if not isinstance(refs, list):
        return []
    out = []
    for ref in refs:
        if isinstance(ref, str):
            text = ref.strip()
            if text and text not in core_refs and text not in out:
                out.append(text)
    return out


def _flow_parts(event, core_refs):
    next_value = _get(event, "next")
    return {
        "stage": _opt(_get(event, "stage")),
        "status": _opt(_get(event, "status")),
        "owner": _opt(_get(event, "owner")),
        "decision": _opt(_get(event, "decision")),
        "inputs": _list_of(_get(event, "inputs")),
        "outputs": _list_of(_get(event, "outputs")),
        "skills": _list_of(_get(event, "skills")),
        "acceptance_ids": _list_of(_get(event, "acceptance_ids")),
        "evidence": _event_evidence(event, core_refs),
        "next": next_value if isinstance(next_value, dict) else None,
        "next_raw": (
            next_value
            if next_value is not MISSING and not isinstance(next_value, dict)
            else None
        ),
    }


def _scope_label(key, t):
    return {
        "version": t["version"],
        "requirements_version": t["requirements_version"],
        "target": t["target"],
    }[key]


def _scope_entries(record, item, keys, t, required):
    entries = []
    for key in keys:
        expected = _get(record, key)
        actual = _get(item, key)
        if actual == "":
            actual = MISSING
        if actual is MISSING and expected is MISSING and not required:
            continue
        entries.append((_scope_label(key, t), actual, expected))
    return entries


def _scope_text(record, item, keys, lang, t, required=False):
    parts = []
    for label, actual, expected in _scope_entries(record, item, keys, t, required):
        if actual is MISSING:
            parts.append(
                "%s %s%s"
                % (label, t["unrecorded"], _paren(lang, t["coverage"]))
            )
            continue
        shown = _scalar(actual, t)
        if expected is not MISSING and actual != expected:
            shown += _paren(
                lang,
                "%s: %s %s"
                % (t["mismatch"], t["record_short"], _scalar(expected, t)),
            )
        parts.append("%s %s" % (label, shown))
    return " / ".join(parts) if parts else None


def _scope_rows(record, item, keys, lang, t, required=False):
    rows = []
    for label, actual, expected in _scope_entries(record, item, keys, t, required):
        label_html = _esc(label)
        if actual is MISSING:
            value = '<span class="unrecorded">%s</span>%s' % (
                _esc(t["unrecorded"]),
                _esc(_paren(lang, t["coverage"])),
            )
        else:
            value = _esc(_scalar(actual, t))
            if expected is not MISSING and actual != expected:
                value += ' <span class="badge">%s: %s %s</span>' % (
                    _esc(t["mismatch"]),
                    _esc(t["record_short"]),
                    _esc(_scalar(expected, t)),
                )
        rows.append((label_html, value))
    return rows


def _review_summary(record, lang, t, include_evidence=True):
    review = record.get("review")
    if not isinstance(review, dict):
        return None
    exempt = review.get("exempt")
    has_decision = any(key != "exempt" for key in review)
    coverage = (
        _scope_text(
            record,
            review,
            ("version", "requirements_version"),
            lang,
            t,
            required=True,
        )
        if has_decision
        else None
    )
    if exempt is not None:
        parts = []
        if coverage is not None:
            parts.append("%s: %s" % (t["coverage"], coverage))
        if isinstance(exempt, dict):
            parts.append(
                "%s: %s — %s"
                % (
                    t["review_exempt"],
                    _enum("exempt_", exempt.get("category"), t),
                    _scalar(exempt.get("reason"), t),
                )
            )
        else:
            parts.append(
                "%s: %s" % (t["review_exempt"], _value_summary(exempt, t, 120))
            )
        return " / ".join(parts)
    parts = []
    if coverage is not None:
        parts.append("%s: %s" % (t["coverage"], coverage))
    if review.get("depth") is not None:
        parts.append("%s %s" % (t["depth"], _scalar(review.get("depth"), t)))
    if review.get("conclusion") is not None:
        parts.append(_enum("conclusion_", review.get("conclusion"), t))
    if review.get("independent") is True:
        parts.append(t["independent_yes"])
    elif review.get("independent") is False:
        parts.append(t["independent_no"])
    human = review.get("human_approval")
    if isinstance(human, dict) and human:
        approved = human.get("approved")
        state = (
            t["approved"]
            if approved is True
            else t["not_approved"]
            if approved is False
            else t["unrecorded"]
        )
        detail = "%s: %s" % (t["human_approval"], state)
        if human.get("approver") is not None:
            detail += _paren(lang, _scalar(human.get("approver"), t))
        human_coverage = _scope_text(
            record,
            human,
            ("version", "requirements_version"),
            lang,
            t,
            required=True,
        )
        if human_coverage is not None:
            detail += " / %s: %s" % (t["coverage"], human_coverage)
        parts.append(detail)
    if include_evidence:
        evidence = []
        if review.get("evidence") is not None:
            evidence.append(_scalar(review.get("evidence"), t))
        if isinstance(human, dict) and human.get("evidence") is not None:
            evidence.append(_scalar(human.get("evidence"), t))
        if evidence:
            parts.append("%s %s" % (t["evidence"], ", ".join(evidence)))
    return " / ".join(parts) if parts else None


def _authority_summary(record, lang, t, include_evidence=True):
    readiness = record.get("readiness")
    authority = readiness.get("authority") if isinstance(readiness, dict) else None
    if not isinstance(authority, dict):
        return None
    parts = []
    coverage = (
        _scope_text(
            record,
            authority,
            ("version", "requirements_version", "target"),
            lang,
            t,
            required=True,
        )
        if authority
        else None
    )
    if coverage is not None:
        parts.append("%s: %s" % (t["coverage"], coverage))
    if authority.get("approved_by") is not None:
        parts.append(_scalar(authority.get("approved_by"), t))
    if include_evidence and authority.get("evidence") is not None:
        parts.append(_scalar(authority.get("evidence"), t))
    return " — ".join(parts) if parts else None


def _release_summary(record, lang, t, include_evidence=True):
    release = record.get("release")
    if not isinstance(release, dict):
        return None
    head = [
        _scalar(release.get(key), t)
        for key in ("version", "target", "released_at")
        if release.get(key) is not None
    ]
    parts = [" / ".join(head)] if head else []
    if include_evidence and release.get("evidence") is not None:
        parts.append(_scalar(release.get("evidence"), t))
    smoke = release.get("smoke")
    if isinstance(smoke, dict):
        detail = "%s %s" % (t["smoke"], _enum("check_", smoke.get("status"), t))
        if include_evidence and smoke.get("evidence") is not None:
            detail += " " + _scalar(smoke.get("evidence"), t)
        parts.append(detail)
    return " — ".join(parts) if parts else None


def _observation_summary(record, lang, t, include_evidence=True):
    observation = record.get("observation")
    if not isinstance(observation, dict):
        return None
    parts = []
    if observation.get("metric") is not None:
        metric = _scalar(observation.get("metric"), t)
        parts.append(
            "%s「%s」" % (t["metric"], metric)
            if lang == "ja"
            else "%s: %s" % (t["metric"], metric)
        )
    state = []
    if observation.get("result") is not None:
        state.append(_enum("result_", observation.get("result"), t))
    if observation.get("decision") is not None:
        state.append(
            "%s: %s" % (t["decision"], _enum("decision_", observation.get("decision"), t))
        )
    if state:
        parts.append(" / ".join(state))
    measured = _qty(observation.get("measured_value"), observation.get("unit"))
    target = _target_phrase(observation, lang, t)
    quantities = []
    if measured is not None:
        quantities.append("%s %s" % (t["measured_short"], measured))
    if target is not None:
        quantities.append("%s %s" % (t["target_short"], target))
    if quantities:
        parts.append(" / ".join(quantities))
    if include_evidence:
        if observation.get("evidence") is not None:
            parts.append(_scalar(observation.get("evidence"), t))
        if observation.get("decision_evidence") is not None:
            parts.append(
                "%s %s"
                % (t["decision_evidence"], _scalar(observation.get("decision_evidence"), t))
            )
    return " — ".join(parts) if parts else None


def _comparison_sentence(observation, lang, t):
    if observation.get("result") == "abnormal":
        return None
    measured_value = observation.get("measured_value")
    target_value = observation.get("target_value")
    direction = observation.get("direction")
    if not (
        _is_number(measured_value)
        and _is_number(target_value)
        and direction in ("at_least", "at_most")
    ):
        return None
    measured = _qty(measured_value, observation.get("unit"))
    target = _target_phrase(observation, lang, t)
    meets = (
        measured_value >= target_value
        if direction == "at_least"
        else measured_value <= target_value
    )
    return (t["comparison_meets"] if meets else t["comparison_fails"]) % (
        measured,
        target,
    )


def _reuse_text(reuse, t):
    if not isinstance(reuse, dict):
        return None
    meta = [
        _scalar(reuse.get(key), t)
        for key in ("version", "requirements_version", "target")
        if reuse.get(key) is not None
    ]
    parts = [" / ".join(meta)] if meta else []
    if reuse.get("reason") is not None:
        parts.append(_scalar(reuse.get("reason"), t))
    return " — ".join(parts) if parts else None


def _meta_rows(record, t):
    return [
        (label, _scalar(_get(record, key), t))
        for key, label in (
            ("version", t["version"]),
            ("requirements_version", t["requirements_version"]),
            ("target", t["target"]),
        )
        if _get(record, key) is not MISSING
    ]


def _md_escape(value):
    text = str(value).replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\s*\n\s*", " ", text)
    text = text.replace("\\", "\\\\")
    text = re.sub(r"([`*_\[\]<>|~#@])", r"\\\1", text)
    text = text.replace("://", ":\\//")
    return re.sub(r"(?i)\bwww\.", lambda match: "www\\.", text)


def _md_code(value):
    text = re.sub(r"\s*\n\s*", " ", str(value).replace("\r\n", "\n").replace("\r", "\n"))
    runs = re.findall(r"`+", text)
    fence = "`" * (max(len(run) for run in runs) + 1 if runs else 1)
    padding = " " if (
        text.startswith("`")
        or text.endswith("`")
        or (text.startswith(" ") and text.endswith(" ") and text.strip() != "")
    ) else ""
    return "%s%s%s%s%s" % (fence, padding, text, padding, fence)


def _md_pointer(record, pointer, lang, t):
    lang_index = 0 if lang == "ja" else 1
    if not isinstance(pointer, str):
        return _md_escape(t["ref_not_string"])
    ok, payload = _resolve_pointer(record, pointer)
    if not ok:
        raw = pointer if pointer != "" else t["root_pointer"]
        return "%s%s" % (
            _md_code(raw),
            _md_escape(_paren(lang, t.get("ref_" + payload, payload))),
        )
    if pointer == "":
        return "%s%s" % (
            _md_escape(t["root_pointer"]),
            _md_escape(_paren(lang, t["record"])),
        )
    top_key = _pointer_top(pointer)
    known = KEY_LABELS.get(top_key)
    if known and _is_top_pointer(pointer):
        return "%s %s" % (_md_code(pointer), _md_escape(known[lang_index]))
    if known:
        return "%s %s%s" % (
            _md_code(pointer),
            _md_escape(known[lang_index]),
            _md_escape(_paren(lang, _value_summary(payload, t, 40))),
        )
    return "%s %s" % (_md_code(pointer), _md_escape(_value_summary(payload, t, 48)))


def _html_pointer(record, pointer, anchors, lang, t):
    lang_index = 0 if lang == "ja" else 1
    if not isinstance(pointer, str):
        return '<span class="ref-error">%s</span>' % _esc(t["ref_not_string"])
    ok, payload = _resolve_pointer(record, pointer)
    if not ok:
        raw = pointer if pointer != "" else t["root_pointer"]
        return '<span class="ref-error"><code>%s</code> %s</span>' % (
            _esc(raw),
            _esc(t.get("ref_" + payload, payload)),
        )
    if pointer == "":
        return '<span class="ref">%s %s</span>' % (_esc(t["root_pointer"]), _esc(t["record"]))
    top_key = _pointer_top(pointer)
    known = KEY_LABELS.get(top_key)
    if known:
        label = known[lang_index]
    elif isinstance(payload, str):
        label = _clip(payload, 32)
    else:
        label = top_key or _value_summary(payload, t, 32)
    anchor = anchors.get(top_key) if top_key is not None else None
    if anchor:
        return '<a href="#%s" title="%s">%s</a>' % (
            _esc(anchor),
            _esc(pointer),
            _esc(label),
        )
    if _is_top_pointer(pointer) and top_key:
        return "<code>%s</code>" % _esc(pointer)
    return "<code>%s</code> %s" % (_esc(pointer), _esc(_value_summary(payload, t, 40)))


def _html_value(value, t, depth=0):
    if value is MISSING or value is None:
        return '<span class="unrecorded">%s</span>' % _esc(t["unrecorded"])
    if isinstance(value, bool):
        return "<code>%s</code>" % ("true" if value else "false")
    if isinstance(value, (int, float)):
        return _esc(_num(value))
    if isinstance(value, str):
        if value == "":
            return '<span class="unrecorded">%s</span>' % _esc(t["empty_string"])
        return '<span class="value-text">%s</span>' % _esc(value)
    if depth > 8:
        return _esc(_value_summary(value, t, 80))
    if isinstance(value, dict):
        if not value:
            return '<span class="muted">%s</span>' % _esc(t["none"])
        return '<dl class="value-dl">%s</dl>' % "".join(
            '<div class="value-row"><dt>%s</dt><dd>%s</dd></div>'
            % (_esc(key), _html_value(item, t, depth + 1))
            for key, item in value.items()
        )
    if isinstance(value, (list, tuple)):
        if not value:
            return '<span class="muted">%s</span>' % _esc(t["none"])
        return '<ul class="value-list">%s</ul>' % "".join(
            "<li>%s</li>" % _html_value(item, t, depth + 1) for item in value
        )
    return '<span class="value-text">%s</span>' % _esc(str(value))


def _html_kv(rows):
    return '<dl class="kv">%s</dl>' % "".join(
        "<div><dt>%s</dt><dd>%s</dd></div>" % (dt, dd) for dt, dd in rows
    )


def _badge(kind, label):
    css = kind.replace("_", "-") if isinstance(kind, str) else ""
    if css not in (
        "done", "pending", "blocked", "passed", "failed",
        "not-run", "met", "not-met", "abnormal",
    ):
        css = ""
    return '<span class="badge %s">%s</span>' % (css, _esc(label))


def _html_header(record, t):
    feature = _opt(_get(record, "feature"))
    goal = _opt(_get(record, "goal"))
    record_id = _opt(_get(record, "id"))
    title = (
        "%s — %s" % (_scalar(feature, t), t["record"])
        if feature is not MISSING
        else t["record"]
    )
    title_tag = "<title>%s</title>" % _esc(title)
    out = [
        '<header class="doc-header">',
        '<p class="eyebrow" id="fact-record-id">%s <span>/</span> <code>%s</code></p>'
        % (_esc(t["record"]), _esc(_scalar(record_id, t))),
        '<h1 id="fact-feature">%s</h1>'
        % (_esc(_scalar(feature, t)) if feature is not MISSING else _esc(t["unrecorded"])),
    ]
    if goal is not MISSING:
        out.append(
            '<p class="goal" id="fact-goal"><b>%s</b>%s</p>'
            % (_esc(t["goal"]), _esc(_scalar(goal, t)))
        )
    meta = _meta_rows(record, t)
    if meta:
        out.append(
            '<dl class="meta" id="fact-meta">%s</dl>'
            % "".join(
                "<div><dt>%s</dt><dd>%s</dd></div>" % (_esc(label), _esc(value))
                for label, value in meta
            )
        )
    out.append("</header>")
    return title_tag, "\n".join(out)


def _html_summary(record, lang, t, latest):
    cards = []
    if latest is not None:
        stage = _opt(_get(latest, "stage"))
        status = _opt(_get(latest, "status"))
        owner = _opt(_get(latest, "owner"))
        decision = _opt(_get(latest, "decision"))
        event_id = _opt(_get(latest, "id"))
        head = []
        if stage is not None:
            head.append(
                '<span class="stage">%s</span> <code>%s</code>'
                % (_esc(_enum("stage_", stage, t)), _esc(_scalar(stage, t)))
            )
        if status is not None:
            head.append(_badge(status, _enum("status_", status, t)))
        card = '<article class="card wide"><h3>%s</h3>' % _esc(t["current"])
        if head:
            card += '<p class="stage-line">%s</p>' % " ".join(head)
        if owner is not None:
            card += '<p class="owner">%s: %s</p>' % (
                _esc(t["owner"]),
                _esc(_scalar(owner, t)),
            )
        if decision is not None:
            card += "<p>%s</p>" % _esc(_scalar(decision, t))
        if event_id is not None:
            card += '<p class="muted">#%s</p>' % _esc(_scalar(event_id, t))
        cards.append(card + "</article>")
        next_obj = _get(latest, "next")
        if isinstance(next_obj, dict):
            bits = []
            if next_obj.get("stage") is not None:
                bits.append(
                    '<p class="stage-line"><span class="stage">%s</span> <code>%s</code></p>'
                    % (
                        _esc(_enum("stage_", next_obj.get("stage"), t)),
                        _esc(_scalar(next_obj.get("stage"), t)),
                    )
                )
            if next_obj.get("owner") is not None:
                bits.append(
                    '<p class="muted">%s: %s</p>'
                    % (_esc(t["owner"]), _esc(_scalar(next_obj.get("owner"), t)))
                )
            if next_obj.get("action") is not None:
                bits.append("<p>%s</p>" % _esc(_scalar(next_obj.get("action"), t)))
            if bits:
                cards.append(
                    '<article class="card"><h3>%s</h3>%s</article>'
                    % (_esc(t["next"]), "".join(bits))
                )
    result = _get(record, "result")
    if result is not MISSING:
        if isinstance(result, dict) and len(result) == 1:
            only_key, only = next(iter(result.items()))
            if only_key == "change" and not isinstance(only, (dict, list, tuple)):
                result_html = '<p>%s</p>' % _esc(
                    _scalar(only, t) if only is not None else t["unrecorded"]
                )
            else:
                result_html = _html_value(result, t)
        else:
            result_html = _html_value(result, t)
        cards.append(
            '<article class="card wide" id="fact-result"><h3>%s</h3>%s</article>'
            % (_esc(t["result"]), result_html)
        )
    judgment_rows = []
    review_line = _review_summary(record, lang, t, include_evidence=False)
    if review_line is not None:
        judgment_rows.append((_esc(t["review_approval"]), _esc(review_line)))
    authority_line = _authority_summary(record, lang, t, include_evidence=False)
    if authority_line is not None:
        judgment_rows.append((_esc(t["release_authority"]), _esc(authority_line)))
    release_line = _release_summary(record, lang, t, include_evidence=False)
    if release_line is not None:
        judgment_rows.append((_esc(t["release"]), _esc(release_line)))
    observation_line = _observation_summary(record, lang, t, include_evidence=False)
    if observation_line is not None:
        judgment_rows.append((_esc(t["measurement"]), _esc(observation_line)))
    if judgment_rows:
        cards.append(
            '<article class="card wide"><h3>%s</h3>%s<p class="note">%s</p></article>'
            % (_esc(t["judgment_heading"]), _html_kv(judgment_rows), _esc(t["separate_note"]))
        )
    acceptance = record.get("acceptance")
    if isinstance(acceptance, list) and acceptance:
        items = []
        for item in acceptance:
            if isinstance(item, dict):
                item_id = item.get("id")
                prefix = (
                    "<code>%s</code> " % _esc(_scalar(item_id, t))
                    if item_id is not None
                    else ""
                )
                items.append("<li>%s%s</li>" % (prefix, _esc(_scalar(item.get("criterion"), t))))
            else:
                items.append("<li>%s</li>" % _esc(_value_summary(item, t, 120)))
        cards.append(
            '<article class="card wide" id="fact-acceptance"><h3>%s</h3>'
            '<ul class="list">%s</ul></article>' % (_esc(t["acceptance"]), "".join(items))
        )
    if not cards:
        return ""
    return '<section aria-label="%s"><div class="cards">%s</div></section>' % (
        _esc(t["current_heading"]),
        "".join(cards),
    )


def _html_checks_section(record, t):
    if not _has_checks(record):
        return None
    out = ['<section id="fact-checks"><h2>%s</h2>' % _esc(t["checks"])]
    checks = record.get("checks")
    required = record.get("required_checks")
    required_items = (
        [
            item
            for item in required
            if isinstance(item, dict) and item.get("id") is not None
        ]
        if isinstance(required, list)
        else []
    )
    if isinstance(checks, list) and checks:
        rows = []
        rendered_ids = set()
        for item in checks:
            if not isinstance(item, dict):
                rows.append("<li>%s</li>" % _esc(_value_summary(item, t, 120)))
                continue
            if item.get("id") is not None:
                rendered_ids.add(_scalar(item.get("id"), t))
            head = []
            if item.get("id") is not None:
                head.append("<strong>%s</strong>" % _esc(_scalar(item.get("id"), t)))
            if item.get("status") is not None:
                head.append(_badge(item["status"], _enum("check_", item["status"], t)))
            meta = [
                _esc(_scalar(item.get(key), t))
                for key in ("version", "requirements_version", "target")
                if item.get(key) is not None
            ]
            if meta:
                head.append('<span class="muted">%s</span>' % " / ".join(meta))
            row = '<div class="row-head">%s</div>' % " ".join(head)
            if item.get("evidence") is not None:
                row += '<p class="evidence">%s %s</p>' % (
                    _esc(t["evidence"]),
                    _esc(_scalar(item.get("evidence"), t)),
                )
            reuse = item.get("reuse")
            if isinstance(reuse, dict):
                basis = _reuse_text(reuse, t)
                if basis:
                    row += (
                        '<details><summary>%s</summary><p class="muted">%s</p></details>'
                        % (_esc(t["reuse"]), _esc(basis))
                    )
            rows.append("<li>%s</li>" % row)
        for item in required_items:
            if _scalar(item.get("id"), t) in rendered_ids:
                continue
            rows.append(
                '<li><div class="row-head"><strong>%s</strong> %s</div></li>'
                % (
                    _esc(_scalar(item.get("id"), t)),
                    _badge("not_run", t["unrecorded"]),
                )
            )
        out.append('<ul class="rows">%s</ul>' % "".join(rows))
    else:
        items = [
            "<li><code>%s</code> %s</li>"
            % (_esc(_scalar(item.get("id"), t)), _esc(t["unrecorded"]))
            for item in required_items
        ]
        if items:
            out.append('<ul class="list">%s</ul>' % "".join(items))
    issues = record.get("open_major_issues")
    if isinstance(issues, list) and issues:
        out.append(
            '<h3>%s</h3><ul class="list">%s</ul>'
            % (
                _esc(t["open_issues"]),
                "".join(
                    "<li>%s</li>" % _esc(_value_summary(item, t, 160))
                    for item in issues
                ),
            )
        )
    out.append("</section>")
    return "".join(out)


def _html_review_section(record, lang, t):
    review = record.get("review")
    if not isinstance(review, dict):
        return None
    out = ['<section id="fact-review"><h2>%s</h2>' % _esc(t["review_heading"])]
    summary = _review_summary(record, lang, t, include_evidence=False)
    if summary:
        out.append("<p>%s</p>" % _esc(summary))
    evidence = []
    if review.get("exempt") is None:
        if review.get("evidence") is not None:
            evidence.append(_scalar(review.get("evidence"), t))
        human = review.get("human_approval")
        if isinstance(human, dict) and human.get("evidence") is not None:
            evidence.append(_scalar(human.get("evidence"), t))
    if evidence:
        out.append(
            '<p class="evidence">%s %s</p>'
            % (_esc(t["evidence"]), _esc(", ".join(evidence)))
        )
    details = []
    if review.get("reason") is not None:
        details.append("%s: %s" % (t["reason"], _scalar(review.get("reason"), t)))
    if isinstance(review.get("reuse"), dict):
        basis = _reuse_text(review["reuse"], t)
        if basis:
            details.append("%s: %s" % (t["reuse_basis"], basis))
    if details:
        out.append(
            '<details><summary>%s</summary><div class="details-body">%s</div></details>'
            % (
                _esc(t["details"]),
                "".join("<p>%s</p>" % _esc(row) for row in details),
            )
        )
    out.append("</section>")
    return "".join(out)


def _html_release_section(record, lang, t):
    readiness = record.get("readiness")
    release = record.get("release")
    observation = record.get("observation")
    if not any(isinstance(item, dict) for item in (readiness, release, observation)):
        return None
    out = [
        '<section id="fact-release-section"><h2>%s</h2><div class="blocks">'
        % _esc(t["release_heading"])
    ]
    if isinstance(readiness, dict):
        block = ['<div class="block" id="fact-authority"><h3>%s</h3>' % _esc(t["release_authority"])]
        authority = readiness.get("authority")
        if isinstance(authority, dict):
            rows = (
                _scope_rows(
                    record,
                    authority,
                    ("version", "requirements_version", "target"),
                    lang,
                    t,
                    required=True,
                )
                if authority
                else []
            )
            if authority.get("approved_by") is not None:
                rows.append((_esc(t["approver"]), _esc(_scalar(authority.get("approved_by"), t))))
            if authority.get("evidence") is not None:
                rows.append((_esc(t["evidence"]), _esc(_scalar(authority.get("evidence"), t))))
            if rows:
                block.append(_html_kv(rows))
        env = []
        if readiness.get("environment") is not None:
            env.append("%s: %s" % (t["environment"], _scalar(readiness.get("environment"), t)))
        if readiness.get("environment_ready") is True:
            env.append(t["ready"])
        elif readiness.get("environment_ready") is False:
            env.append(t["not_ready"])
        if env:
            block.append('<p class="muted">%s</p>' % _esc(" / ".join(env)))
        rows = []
        if readiness.get("recovery") is not None:
            rows.append((_esc(t["recovery"]), _esc(_scalar(readiness.get("recovery"), t))))
        if readiness.get("stop") is not None:
            rows.append((_esc(t["stop"]), _esc(_scalar(readiness.get("stop"), t))))
        if rows:
            block.append(
                '<details><summary>%s</summary>%s</details>'
                % (_esc(t["recovery_stop"]), _html_kv(rows))
            )
        block.append("</div>")
        out.extend(block)
    if isinstance(release, dict):
        block = ['<div class="block" id="fact-release"><h3>%s</h3>' % _esc(t["release"])]
        head = [
            _esc(_scalar(release.get(key), t))
            for key in ("version", "target", "released_at")
            if release.get(key) is not None
        ]
        if head:
            block.append("<p>%s</p>" % " / ".join(head))
        if release.get("evidence") is not None:
            block.append(
                '<p class="evidence">%s %s</p>'
                % (_esc(t["evidence"]), _esc(_scalar(release.get("evidence"), t)))
            )
        smoke = release.get("smoke")
        if isinstance(smoke, dict):
            bits = []
            if smoke.get("status") is not None:
                bits.append(_badge(smoke["status"], _enum("check_", smoke["status"], t)))
            if smoke.get("evidence") is not None:
                bits.append(_esc(_scalar(smoke.get("evidence"), t)))
            block.append(
                '<p class="muted">%s %s</p>' % (_esc(t["smoke"]), " ".join(bits))
            )
        block.append("</div>")
        out.extend(block)
    if isinstance(observation, dict):
        block = ['<div class="block" id="fact-measurement"><h3>%s</h3>' % _esc(t["measurement"])]
        if observation.get("metric") is not None:
            block.append(
                '<p><span class="muted">%s</span> %s</p>'
                % (_esc(t["metric"]), _esc(_scalar(observation.get("metric"), t)))
            )
        measured = _qty(observation.get("measured_value"), observation.get("unit"))
        target = _target_phrase(observation, lang, t)
        result = observation.get("result")
        result_label = _enum("result_", result, t)
        block.append(
            '<div class="metrics">'
            '<div class="metric"><span>%s</span><strong>%s</strong></div>'
            '<div class="metric"><span>%s</span><strong>%s</strong></div>'
            '<div class="metric"><span>%s</span><strong>%s</strong></div></div>'
            % (
                _esc(t["target_short"]),
                _esc(target if target is not None else t["unrecorded"]),
                _esc(t["measured_short"]),
                _esc(measured if measured is not None else t["unrecorded"]),
                _esc(t["result"]),
                _badge(result, result_label) if isinstance(result, str) else _esc(result_label),
            )
        )
        comparison = _comparison_sentence(observation, lang, t)
        if comparison:
            block.append('<p class="comparison">%s</p>' % _esc(comparison))
        rows = []
        if observation.get("decision") is not None:
            decision = _enum("decision_", observation.get("decision"), t)
            if observation.get("decision_evidence") is not None:
                decision += " — " + _scalar(observation.get("decision_evidence"), t)
            rows.append((_esc(t["decision"]), _esc(decision)))
        if observation.get("evidence") is not None:
            rows.append((_esc(t["evidence"]), _esc(_scalar(observation.get("evidence"), t))))
        if observation.get("measured_at") is not None:
            rows.append((_esc(t["measured_at"]), _esc(_scalar(observation.get("measured_at"), t))))
        if rows:
            block.append(_html_kv(rows))
        details = []
        if observation.get("decision_reason") is not None:
            details.append(
                "%s: %s" % (t["decision_reason"], _scalar(observation.get("decision_reason"), t))
            )
        if observation.get("stop_condition_met") is not None:
            details.append(
                "%s: %s"
                % (
                    t["stop_condition_met"],
                    _scalar(observation.get("stop_condition_met"), t),
                )
            )
        if details:
            block.append(
                '<details><summary>%s</summary><div class="details-body">%s</div></details>'
                % (
                    _esc(t["details"]),
                    "".join("<p>%s</p>" % _esc(row) for row in details),
                )
            )
        block.append("</div>")
        out.extend(block)
    out.append("</div></section>")
    return "".join(out)


def _html_event(record, event, index, lang, t, anchors, core_refs, skip_repeat=False):
    if not isinstance(event, dict):
        return '<li class="event">%s</li>' % _esc(_value_summary(event, t, 120))
    filled = _flow_parts(event, core_refs)
    head = ['<span class="num">%02d</span>' % index]
    if filled["stage"] is not None:
        head.append(
            '<span class="stage">%s</span>' % _esc(_enum("stage_", filled["stage"], t))
        )
    if filled["status"] is not None:
        head.append(_badge(filled["status"], _enum("status_", filled["status"], t)))
    if filled["owner"] is not None:
        head.append('<span class="owner">%s</span>' % _esc(_scalar(filled["owner"], t)))
    if event.get("id") is not None:
        head.append('<span class="eid">#%s</span>' % _esc(_scalar(event.get("id"), t)))
    out = ['<li class="event">', '<div class="event-head">%s</div>' % " ".join(head)]
    decision = filled["decision"]
    if decision is not None and not skip_repeat:
        out.append('<p class="event-decision">%s</p>' % _esc(_scalar(decision, t)))
    links = []
    if filled["inputs"]:
        links.append(
            "%s: %s"
            % (
                _esc(t["inputs"]),
                ", ".join(
                    _html_pointer(record, pointer, anchors, lang, t)
                    for pointer in filled["inputs"]
                ),
            )
        )
    if filled["outputs"]:
        links.append(
            "%s: %s"
            % (
                _esc(t["outputs"]),
                ", ".join(
                    _html_pointer(record, pointer, anchors, lang, t)
                    for pointer in filled["outputs"]
                ),
            )
        )
    if links:
        out.append('<p class="links">%s</p>' % " → ".join(links))
    details = []
    if filled["skills"]:
        details.append(
            "%s: %s"
            % (t["skills"], ", ".join(_scalar(item, t) for item in filled["skills"]))
        )
    if filled["acceptance_ids"]:
        details.append(
            "%s: %s"
            % (
                t["acceptance_ids"],
                ", ".join(_scalar(item, t) for item in filled["acceptance_ids"]),
            )
        )
    if filled["evidence"]:
        details.append("%s: %s" % (t["evidence"], ", ".join(filled["evidence"])))
    if not skip_repeat:
        next_obj = filled["next"]
        if isinstance(next_obj, dict):
            bits = []
            if next_obj.get("stage") is not None:
                bits.append(_enum("stage_", next_obj.get("stage"), t))
            if next_obj.get("owner") is not None:
                bits.append(_scalar(next_obj.get("owner"), t))
            line = " / ".join(bits)
            if next_obj.get("action") is not None:
                action = _scalar(next_obj.get("action"), t)
                line = "%s: %s" % (line, action) if line else action
            if line:
                details.append("%s: %s" % (t["next_handoff"], line))
        elif filled["next_raw"] is not None:
            details.append(
                "%s: %s"
                % (t["next_handoff"], _value_summary(filled["next_raw"], t, 120))
            )
    if details:
        out.append(
            '<details><summary>%s</summary><div class="details-body">%s</div></details>'
            % (
                _esc(t["details"]),
                "".join("<p>%s</p>" % _esc(row) for row in details),
            )
        )
    out.append("</li>")
    return "".join(out)


def _html_flow_section(record, lang, t, anchors, core_refs):
    handoffs = record.get("handoffs")
    if not (isinstance(handoffs, list) and handoffs):
        return None
    return (
        '<section id="flow"><h2>%s</h2><ol class="flow">%s</ol></section>'
        % (
            _esc(t["flow_heading"]),
            "".join(
                _html_event(
                    record,
                    event,
                    index,
                    lang,
                    t,
                    anchors,
                    core_refs,
                    skip_repeat=(
                        index == len(handoffs) and isinstance(event, dict)
                    ),
                )
                for index, event in enumerate(handoffs, 1)
            ),
        )
    )


def _html_extras_section(extras, lang, t):
    if not extras:
        return None
    lang_index = 0 if lang == "ja" else 1
    blocks = []
    for key, value, anchor in extras:
        label = KEY_LABELS.get(key)
        if label:
            summary = _esc(label[lang_index])
        else:
            summary = "<code>%s</code>" % _esc(key)
        blocks.append(
            '<details class="data" id="%s"><summary>%s</summary>%s</details>'
            % (_esc(anchor), summary, _html_value(value, t))
        )
    return '<section id="facts-data"><h2>%s</h2>%s</section>' % (
        _esc(t["data_heading"]),
        "".join(blocks),
    )


def _render_html(record, lang):
    t = TEXTS[lang]
    anchors, extras = _build_anchors(record)
    core_refs = _core_evidence(record)
    title_tag, header = _html_header(record, t)
    parts = [
        "<!DOCTYPE html>",
        '<html lang="%s">' % _esc(lang),
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        title_tag,
        "<style>%s</style>" % HTML_STYLE,
        "</head>",
        "<body>",
        "<main>",
        header,
    ]
    summary = _html_summary(record, lang, t, _latest(record))
    if summary:
        parts.append(summary)
    for section in (
        _html_checks_section(record, t),
        _html_review_section(record, lang, t),
        _html_release_section(record, lang, t),
        _html_flow_section(record, lang, t, anchors, core_refs),
        _html_extras_section(extras, lang, t),
    ):
        if section:
            parts.append(section)
    parts.extend(
        [
            '<footer class="note">%s</footer>' % _esc(t["footer"]),
            "</main>",
            "</body>",
            "</html>",
        ]
    )
    return "\n".join(parts)


def _md_check_line(check, lang, t):
    head = (
        _md_code(_scalar(check.get("id"), t))
        if check.get("id") is not None
        else _md_escape(t["unrecorded"])
    )
    status = (
        _md_escape(_enum("check_", check.get("status"), t))
        if check.get("status") is not None
        else ""
    )
    meta = [
        _md_escape(_scalar(check.get(key), t))
        for key in ("version", "requirements_version", "target")
        if check.get(key) is not None
    ]
    text = status
    if meta:
        text += _md_escape(_paren(lang, " / ".join(meta)))
    if check.get("evidence") is not None:
        evidence = _md_escape(_scalar(check.get("evidence"), t))
        text = ("%s — %s" % (text, evidence)) if text else evidence
    return "%s: %s" % (head, text) if text else head


def _md_event(record, event, index, lang, t, core_refs, skip_repeat=False):
    filled = _flow_parts(event, core_refs)
    head = []
    if filled["stage"] is not None:
        head.append(
            "%s（%s）"
            % (
                _md_escape(_enum("stage_", filled["stage"], t)),
                _md_code(_scalar(filled["stage"], t)),
            )
        )
    if filled["status"] is not None:
        head.append(_md_escape(_enum("status_", filled["status"], t)))
    owner = (
        " — " + _md_escape(_scalar(filled["owner"], t))
        if filled["owner"] is not None
        else ""
    )
    decision = (
        " — " + _md_escape(_clip(filled["decision"], 60))
        if filled["decision"] is not None and not skip_repeat
        else ""
    )
    separator = "・" if lang == "ja" else " / "
    lines = ["%d. **%s**%s%s" % (index, separator.join(head) if head else "…", owner, decision)]
    io = []
    if filled["inputs"]:
        io.append(
            "%s: %s"
            % (
                _md_escape(t["inputs"]),
                ", ".join(
                    _md_pointer(record, pointer, lang, t)
                    for pointer in filled["inputs"]
                ),
            )
        )
    if filled["outputs"]:
        io.append(
            "%s: %s"
            % (
                _md_escape(t["outputs"]),
                ", ".join(
                    _md_pointer(record, pointer, lang, t)
                    for pointer in filled["outputs"]
                ),
            )
        )
    if io:
        lines.append("    - " + " → ".join(io))
    meta = []
    if filled["skills"]:
        meta.append(
            "%s: %s"
            % (
                _md_escape(t["skills"]),
                ", ".join(_md_escape(_scalar(item, t)) for item in filled["skills"]),
            )
        )
    if not skip_repeat:
        next_obj = filled["next"]
        if isinstance(next_obj, dict):
            bits = []
            if next_obj.get("stage") is not None:
                bits.append(_md_escape(_enum("stage_", next_obj.get("stage"), t)))
            if next_obj.get("owner") is not None:
                bits.append(_md_escape(_scalar(next_obj.get("owner"), t)))
            if bits:
                meta.append("%s: %s" % (_md_escape(t["next"]), " / ".join(bits)))
        elif filled["next_raw"] is not None:
            meta.append(
                "%s: %s"
                % (
                    _md_escape(t["next"]),
                    _md_escape(_value_summary(filled["next_raw"], t, 80)),
                )
            )
    if meta:
        lines.append("    - " + " ／ ".join(meta))
    if filled["evidence"]:
        lines.append(
            "    - %s: %s"
            % (
                _md_escape(t["evidence"]),
                ", ".join(_md_escape(ref) for ref in filled["evidence"]),
            )
        )
    return lines


def _render_markdown(record, lang):
    t = TEXTS[lang]
    core_refs = _core_evidence(record)
    latest = _latest(record)
    lines = []
    feature = _get(record, "feature")
    lines.append(
        "# %s" % _md_escape(_scalar(feature, t) if feature is not MISSING else t["record"])
    )
    lines.append("")
    meta = []
    record_id = _get(record, "id")
    if record_id is not MISSING:
        meta.append("**%s:** %s" % (_md_escape(t["record_id"]), _md_escape(_scalar(record_id, t))))
    for key, label in (
        ("version", t["version"]),
        ("requirements_version", t["requirements_version"]),
        ("target", t["target"]),
    ):
        value = _get(record, key)
        if value is not MISSING:
            meta.append("**%s:** %s" % (_md_escape(label), _md_escape(_scalar(value, t))))
    if meta:
        lines.append(" / ".join(meta))
    goal = _get(record, "goal")
    if goal is not MISSING:
        lines.append("**%s:** %s" % (_md_escape(t["goal"]), _md_escape(_scalar(goal, t))))
    lines.append("")

    summary = []
    if latest is not None:
        current = []
        stage = _get(latest, "stage")
        status = _get(latest, "status")
        if stage is not MISSING:
            current.append(
                "%s（%s）"
                % (_md_escape(_enum("stage_", stage, t)), _md_code(_scalar(stage, t)))
            )
        if status is not MISSING:
            current.append(_md_escape(_enum("status_", status, t)))
        separator = "・" if lang == "ja" else " / "
        line = separator.join(current) if current else _md_escape(t["unrecorded"])
        owner = _get(latest, "owner")
        if owner is not MISSING:
            line += " — " + _md_escape(_scalar(owner, t))
        summary.append("- **%s:** %s" % (_md_escape(t["current"]), line))
        decision = _get(latest, "decision")
        if decision is not MISSING:
            summary.append(
                "- **%s:** %s"
                % (_md_escape(t["decision"]), _md_escape(_scalar(decision, t, 220)))
            )
        next_obj = _get(latest, "next")
        if isinstance(next_obj, dict):
            bits = []
            if next_obj.get("stage") is not None:
                bits.append(_md_escape(_enum("stage_", next_obj.get("stage"), t)))
            if next_obj.get("owner") is not None:
                bits.append(_md_escape(_scalar(next_obj.get("owner"), t)))
            head = " — ".join(bits)
            if next_obj.get("action") is not None:
                action = _md_escape(_scalar(next_obj.get("action"), t))
                head = "%s: %s" % (head, action) if head else action
            if head:
                summary.append("- **%s:** %s" % (_md_escape(t["next"]), head))
    result = _get(record, "result")
    if result is not MISSING:
        if isinstance(result, dict) and len(result) == 1:
            only_key, only = next(iter(result.items()))
            if only_key == "change" and not isinstance(only, (dict, list, tuple)):
                result_text = _md_escape(
                    _scalar(only, t) if only is not None else t["unrecorded"]
                )
            else:
                result_text = _md_escape(_value_summary(result, t, 200))
        else:
            result_text = _md_escape(_value_summary(result, t, 200))
        summary.append("- **%s:** %s" % (_md_escape(t["result"]), result_text))
    review_line = _review_summary(record, lang, t, include_evidence=True)
    if review_line is not None:
        review = record.get("review")
        label = (
            t["review_exempt"]
            if isinstance(review, dict) and review.get("exempt") is not None
            else t["review_approval"]
        )
        summary.append("- **%s:** %s" % (_md_escape(label), _md_escape(review_line)))
    for key, label, include in (
        ("readiness", t["release_authority"], _authority_summary),
        ("release", t["release"], _release_summary),
    ):
        line = include(record, lang, t, include_evidence=True)
        if line is not None:
            summary.append("- **%s:** %s" % (_md_escape(label), _md_escape(line)))
    observation_line = _observation_summary(record, lang, t, include_evidence=True)
    if observation_line is not None:
        summary.append(
            "- **%s:** %s" % (_md_escape(t["measurement"]), _md_escape(observation_line))
        )
    if summary:
        lines.append("## %s" % _md_escape(t["current_heading"]))
        lines.extend(summary)
        lines.append("")

    acceptance = record.get("acceptance")
    if isinstance(acceptance, list) and acceptance:
        lines.append("## %s" % _md_escape(t["acceptance"]))
        for item in acceptance:
            if isinstance(item, dict):
                item_id = item.get("id")
                prefix = (
                    _md_code(_scalar(item_id, t)) + ": " if item_id is not None else ""
                )
                lines.append(
                    "- %s%s" % (prefix, _md_escape(_scalar(item.get("criterion"), t)))
                )
            else:
                lines.append("- %s" % _md_escape(_value_summary(item, t, 120)))
        lines.append("")

    if _has_checks(record):
        check_lines = []
        rendered_ids = set()
        checks = record.get("checks")
        if isinstance(checks, list) and checks:
            for item in checks:
                if isinstance(item, dict):
                    check_lines.append("- " + _md_check_line(item, lang, t))
                    if item.get("id") is not None:
                        rendered_ids.add(_scalar(item.get("id"), t))
                else:
                    check_lines.append("- " + _md_escape(_value_summary(item, t, 100)))
        required = record.get("required_checks")
        if isinstance(required, list):
            for item in required:
                if not (isinstance(item, dict) and item.get("id") is not None):
                    continue
                key = _scalar(item.get("id"), t)
                if key in rendered_ids:
                    continue
                rendered_ids.add(key)
                check_lines.append(
                    "- %s: %s"
                    % (_md_code(key), _md_escape(t["unrecorded"]))
                )
        issues = record.get("open_major_issues")
        if isinstance(issues, list) and issues:
            check_lines.append(
                "- **%s:** %s"
                % (
                    _md_escape(t["open_issues"]),
                    "; ".join(_md_escape(_value_summary(item, t, 120)) for item in issues),
                )
            )
        if check_lines:
            lines.append("## %s" % _md_escape(t["checks"]))
            lines.extend(check_lines)
            lines.append("")

    handoffs = record.get("handoffs")
    if isinstance(handoffs, list) and handoffs:
        lines.append("## %s" % _md_escape(t["flow_heading"]))
        for index, event in enumerate(handoffs, 1):
            if isinstance(event, dict):
                lines.extend(
                    _md_event(
                        record,
                        event,
                        index,
                        lang,
                        t,
                        core_refs,
                        skip_repeat=(index == len(handoffs)),
                    )
                )
            else:
                lines.append(
                    "%d. %s" % (index, _md_escape(_value_summary(event, t, 100)))
                )
    return "\n".join(lines).rstrip() + "\n"


def render(record, fmt, lang):
    """Render a validated delivery record as HTML or Markdown text."""
    if fmt not in ("html", "markdown"):
        raise ValueError("fmt must be 'html' or 'markdown'")
    if lang not in ("ja", "en"):
        raise ValueError("lang must be 'ja' or 'en'")
    if not isinstance(record, dict):
        record = {}
    if fmt == "html":
        return _render_html(record, lang)
    return _render_markdown(record, lang)
