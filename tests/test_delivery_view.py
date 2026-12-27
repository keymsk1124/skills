"""Exercise the concise HTML and Markdown view renderer."""

import copy
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "product-delivery" / "scripts"
ASSETS = ROOT / "product-delivery" / "assets"
CLI = SCRIPTS / "delivery.py"

sys.path.insert(0, str(SCRIPTS))
import delivery_view  # noqa: E402


def load_asset(name):
    return json.loads((ASSETS / name).read_text(encoding="utf-8"))


def render(record, fmt="markdown", lang="ja"):
    return delivery_view.render(record, fmt, lang)


def minimal_in_memory(**overrides):
    record = {
        "schema_version": 1,
        "id": "T1",
        "feature": "Label",
        "goal": "Fix typo",
        "result": {"change": "Title fixed"},
        "handoffs": [
            {
                "id": "h1",
                "stage": "implement",
                "owner": "Editor",
                "status": "done",
                "inputs": ["/goal"],
                "outputs": ["/result"],
            }
        ],
    }
    record.update(overrides)
    return record


def outcome_record(observation, lang_extra=None):
    record = {
        "schema_version": 1,
        "id": "OBS",
        "feature": "Outcome probe",
        "goal": "Check the measure.",
        "observation": observation,
        "handoffs": [
            {
                "id": "h1",
                "stage": "observe",
                "owner": "Analyst",
                "status": "done",
                "inputs": [],
                "outputs": ["/observation"],
            }
        ],
    }
    if lang_extra:
        record.update(lang_extra)
    return record


def html_ids(document):
    return re.findall(r'id="([^"]+)"', document)


def html_section(document, section_id):
    start = document.index('<section id="%s"' % section_id)
    match = re.search(r"</section>", document[start:])
    return document[start : start + match.end()] if match else document[start:]


class DeliveryViewTest(unittest.TestCase):
    def assert_html_is_inert_and_self_contained(self, document):
        lower = document.lower()
        self.assertTrue(document.startswith("<!DOCTYPE html>"))
        self.assertNotIn("<script", lower)
        self.assertNotIn("<link", lower)
        self.assertNotIn("<img", lower)
        self.assertNotIn("<iframe", lower)
        self.assertIsNone(re.search(r"<[^>]*\s(?:src|onerror|onclick)\s*=", lower))
        self.assertIsNone(re.search(r'href="(?!#)', lower))
        self.assertIn('name="viewport"', document)
        css = document.split("<style>", 1)[1].split("</style>", 1)[0]
        self.assertNotIn("@import", css.lower())
        self.assertNotIn("url(", css.lower())
        self.assertIn("@media (prefers-color-scheme:dark)", css)
        self.assertIn("@media (max-width:720px)", css)
        lower_css = css.lower()
        for unit in ("100vh", "100dvh", "100svh", "100lvh", "100vw"):
            self.assertNotIn(unit, lower_css)
        for selector in ("html", "body"):
            pattern = re.compile(
                r"(?:^|[},])\s*" + selector + r"\s*\{([^}]*)\}"
            )
            blocks = pattern.findall(css)
            self.assertTrue(blocks, "expected CSS rule for %s" % selector)
            for block in blocks:
                self.assertIsNone(
                    re.search(r"(?:^|;|\s)(?:min-|max-)?height\s*:", block),
                    "%s must not set a height" % selector,
                )
        ids = html_ids(document)
        self.assertEqual(len(ids), len(set(ids)), "HTML ids must be unique")
        for target in re.findall(r'href="#([^"]+)"', document):
            self.assertIn(target, ids, "href target %s must exist" % target)

    def test_minimal_ja_markdown_is_one_screen_with_only_real_handoff(self):
        record = load_asset("handoff.minimal.ja.json")
        text = render(record, "markdown", "ja")
        lines = text.splitlines()
        self.assertLessEqual(len(lines), 15)
        self.assertLessEqual(len(text), 400)
        self.assertIn("ラベル", text)
        self.assertIn("誤字を直す", text)
        self.assertIn("実装", text)
        self.assertIn("完了", text)
        self.assertIn("編集担当", text)
        self.assertIn("タイトルを修正", text)
        self.assertEqual(text.count("タイトルを修正"), 1)
        self.assertIn("/goal", text)
        self.assertIn("/result", text)
        self.assertIn("目的", text)
        self.assertIn("結果", text)
        headings = [line for line in lines if line.startswith("## ")]
        self.assertEqual(headings, ["## 現在地と判断", "## 工程の流れ"])
        for absent in ("未記録", "承認", "公開", "効果測定", "検証", "schema_version"):
            self.assertNotIn(absent, text)

        english = render(load_asset("handoff.minimal.json"), "markdown", "en")
        self.assertIn("Title fixed", english)
        self.assertIn("Editor", english)
        self.assertIn("Done", english)
        self.assertNotIn("未記録", english)
        self.assertIsNone(re.search(r"[\u3000-\u30ff\u4e00-\u9fff]", english))

    def test_minimal_html_shows_result_and_links_without_empty_sections(self):
        record = load_asset("handoff.minimal.ja.json")
        document = render(record, "html", "ja")
        self.assertIn("タイトルを修正", document)
        self.assertEqual(document.count("タイトルを修正"), 1)
        self.assertIn('href="#fact-goal"', document)
        self.assertIn('href="#fact-result"', document)
        self.assertEqual(document.count('id="fact-goal"'), 1)
        self.assertEqual(document.count('id="fact-result"'), 1)
        self.assertEqual(document.count('class="event"'), 1)
        self.assertNotIn("<details", document)
        for missing_section in (
            "fact-acceptance",
            "fact-checks",
            "fact-review",
            "fact-authority",
            "fact-release",
            "fact-measurement",
            "fact-release-section",
            "facts-data",
        ):
            self.assertNotIn('id="%s"' % missing_section, document)
        for absent in ("未記録", "承認", "公開", "効果測定"):
            self.assertNotIn(absent, document)
        self.assert_html_is_inert_and_self_contained(document)

    def test_full_ja_markdown_is_concise_and_retains_key_facts(self):
        record = load_asset("handoff.example.ja.json")
        text = render(record, "markdown", "ja")
        self.assertLessEqual(len(text), 3000)
        self.assertLessEqual(len(text.splitlines()), 60)
        for expected in (
            "保存した検索条件を再訪時に復元する",
            "実装担当",
            "未完了",
            "契約テストを足し",
            "修正したビルドでAC1を確かめ直し",
            "検証担当",
            "AC1",
            "再訪した利用者が保存した検索条件を開くと",
            "unit-tests",
            "browser-flow",
            "合格",
            "ci/run-1042/unit",
            "ci/run-1042/browser-flow",
            "深度 H",
            "通過",
            "承認済み",
            "プロダクト責任者",
            "review/ticket-18",
            "approval/ticket-18-human",
            "リリース責任者",
            "change/CHG-7",
            "deploy/log-55",
            "smoke/run-55",
            "34%",
            "70%",
            "以上",
            "未達",
            "修正",
            "analytics/query-9",
            "review/2025-01-23",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)

        flow = text.split("## 工程の流れ", 1)[1]
        headings = re.findall(r"^\d+\. \*\*(.*?)\*\*", flow, re.M)
        self.assertEqual(len(headings), 7)
        for index, stage in enumerate(
            ("企画", "設計", "実装", "検証", "公開", "公開後の確認", "実装")
        ):
            self.assertIn(stage, headings[index])
        self.assertIn("未完了", headings[6])

        # Summary evidence is not repeated per handoff event; extras stay out.
        for evidence in (
            "ci/run-1042/unit",
            "ci/run-1042/browser-flow",
            "approval/ticket-18-human",
            "change/CHG-7",
            "deploy/log-55",
            "analytics/query-9",
            "review/2025-01-23",
            "support/notes-saved-search",
            "research/prototype-5-users",
            "design/saved-search-payload.md",
            "design/migration-and-permissions.md",
        ):
            with self.subTest(evidence=evidence):
                self.assertEqual(text.count(evidence), 1)
        # The one other mention is the decision text itself, not a repeated field.
        self.assertLessEqual(text.count("review/ticket-18"), 2)
        for raw_or_bulk in (
            "schema_version",
            "human_approval",
            "decision_evidence",
            "ブラウザのローカルストレージ",
            "復元失敗が2%超",
        ):
            self.assertNotIn(raw_or_bulk, text)

    def test_full_ja_html_groups_details_links_and_distinguishes_judgments(self):
        record = load_asset("handoff.example.ja.json")
        document = render(record, "html", "ja")
        self.assertLess(len(document), 40000)
        self.assertIn("<details", document)
        self.assertIn("<summary>", document)
        self.assertEqual(document.count('class="event"'), 7)
        self.assertEqual(document.count('id="fact-data-'), 8)
        for section_id in (
            "fact-checks",
            "fact-review",
            "fact-release-section",
            "flow",
            "facts-data",
        ):
            self.assertIn('id="%s"' % section_id, document)
        for anchor in (
            "fact-acceptance",
            "fact-checks",
            "fact-review",
            "fact-authority",
            "fact-release",
            "fact-measurement",
        ):
            self.assertIn('href="#%s"' % anchor, document)
        self.assertRegex(document, r'href="#fact-data-[0-9]+')
        self.assert_html_is_inert_and_self_contained(document)

        review = html_section(document, "fact-review")
        release = html_section(document, "fact-release-section")
        self.assertIn("プロダクト責任者", review)
        self.assertIn("review/ticket-18", review)
        self.assertIn("approval/ticket-18-human", review)
        self.assertNotIn("リリース責任者", review)
        self.assertNotIn("change/CHG-7", review)
        self.assertNotIn("approval/ticket-18-human", release)
        self.assertIn("リリース責任者", release)
        self.assertIn("change/CHG-7", release)
        self.assertIn("公開許可", release)
        self.assertIn("効果測定", release)
        self.assertIn("34%", release)
        self.assertIn("70%", release)
        self.assertIn("以上", release)
        self.assertIn("deploy/log-55", release)
        self.assertIn("smoke/run-55", release)
        self.assertIn("analytics/query-9", release)

        # Deep payloads are rendered once each, inside closed data details.
        for snippet in (
            record["problem"]["observation"],
            record["scope"]["mvp"],
            record["design"]["data"],
            record["risks"][0]["risk"],
            record["implementation"]["slices"][0]["change"],
            record["verification"]["commands"][0]["scope"],
            record["rollout"]["communication"],
            record["scope"]["options"][1]["reason"],
        ):
            with self.subTest(snippet=snippet[:20]):
                self.assertEqual(document.count(snippet), 1)

        for evidence in (
            "ci/run-1042/unit",
            "ci/run-1042/browser-flow",
            "approval/ticket-18-human",
            "change/CHG-7",
            "deploy/log-55",
            "analytics/query-9",
            "support/notes-saved-search",
            "design/saved-search-payload.md",
        ):
            with self.subTest(evidence=evidence):
                self.assertEqual(document.count(evidence), 1)

    def test_english_full_view_has_no_japanese_ui_text(self):
        record = load_asset("handoff.example.json")
        for fmt in ("html", "markdown"):
            with self.subTest(fmt=fmt):
                text = render(record, fmt, "en")
                self.assertIsNone(
                    re.search(r"[\u3000-\u30ff\u4e00-\u9fff]", text)
                )
                self.assertIn("Current status", text)
                self.assertIn("Not met", text)
                self.assertIn("at least 70%", text)
                self.assertIn("34%", text)
                self.assertIn("Product owner", text)
                self.assertIn("Release manager", text)

    def test_units_directions_comparison_and_abnormal_result(self):
        observation = {
            "version": "1.0.0",
            "target": "production",
            "metric": "Error rate",
            "direction": "at_most",
            "target_value": 2,
            "measured_value": 1.5,
            "unit": "s",
            "measured_at": "2025-02-01",
            "evidence": "metrics/1",
            "result": "met",
            "stop_condition_met": False,
            "decision": "continue",
            "decision_reason": "Within the limit.",
            "decision_evidence": "review/2",
        }
        record = outcome_record(observation)
        for fmt in ("html", "markdown"):
            with self.subTest(fmt=fmt):
                text = render(record, fmt, "ja")
                self.assertIn("2 s 以下", text)
                self.assertIn("≤ 2 s", text)
                self.assertIn("1.5 s", text)
                self.assertNotIn("2 s 以上", text)
                self.assertIn("達成", text)
                if fmt == "html":
                    self.assertIn("満たしています", text)
        english = render(record, "markdown", "en")
        self.assertIn("at most 2 s (≤ 2 s)", english)
        self.assertIn("1.5 s", english)
        self.assertIn(
            "Measured 1.5 s meets the target of at most 2 s (≤ 2 s).",
            render(record, "html", "en"),
        )

        no_unit = outcome_record(
            dict(
                observation,
                direction="at_least",
                target_value=10,
                measured_value=12,
                result="met",
                decision="continue",
            )
        )
        no_unit["observation"].pop("unit", None)
        for fmt in ("html", "markdown"):
            for lang in ("ja", "en"):
                with self.subTest(no_unit=fmt, lang=lang):
                    text = render(no_unit, fmt, lang)
                    if fmt == "html":
                        text = text.split("</style>", 1)[1]
                    self.assertIsNone(re.search(r"\d\s*%", text))
                    self.assertNotIn("100%", text)
        self.assertIn("10 以上（≥ 10）", render(no_unit, "markdown", "ja"))
        self.assertIn("at least 10 (≥ 10)", render(no_unit, "markdown", "en"))

        abnormal = outcome_record(
            dict(
                observation,
                metric="Error rate",
                direction="at_most",
                target_value=5,
                measured_value=1,
                unit="%",
                result="abnormal",
                stop_condition_met=True,
                decision="stop",
                decision_reason="Stop condition triggered.",
            )
        )
        for fmt in ("html", "markdown"):
            with self.subTest(abnormal=fmt):
                text = render(abnormal, fmt, "ja")
                self.assertIn("異常", text)
                self.assertIn("停止", text)
                self.assertNotIn("満たしています", text)

    def test_pointers_resolve_escaped_keys_and_missing_or_invalid_targets(self):
        record = {
            "schema_version": 1,
            "id": "PTR",
            "feature": "Pointer probe",
            "goal": "Resolve local facts.",
            "a/b": "slash key value",
            "a~b": "tilde key value",
            "arr": ["zero", "one"],
            "nested": {"m/n": {"~key": "deep value"}},
            "a`b": "tick key value",
            "handoffs": [
                {
                    "id": "h1",
                    "stage": "implement",
                    "owner": "Editor",
                    "status": "done",
                    "inputs": [],
                    "outputs": [
                        "/a~1b",
                        "/a~0b",
                        "/arr/1",
                        "/nested/m~1n/~0key",
                        "/a`b",
                        "",
                        "/missing",
                        "/arr/2",
                        "/list/01",
                        "/bad~2",
                        "/scalar/child",
                        "https://evil.example/share",
                        42,
                    ],
                }
            ],
        }
        markdown = render(record, "markdown", "ja")
        document = render(record, "html", "ja")
        for value in (
            "slash key value",
            "tilde key value",
            "deep value",
            "tick key value",
        ):
            with self.subTest(value=value):
                self.assertIn(value, markdown)
        self.assertIn("/a~1b", markdown)
        self.assertIn("/a~0b", markdown)
        self.assertIn("（ルート）", markdown)
        self.assertIn("``/a`b``", markdown)
        self.assertIn("参照先なし", markdown)
        self.assertIn("ローカル参照ではありません", markdown)
        self.assertIn("不正なポインタです", markdown)
        self.assertIn("不正な参照です", markdown)
        self.assertIn("https://evil.example/share", markdown)
        self.assertNotIn("](https://", markdown)
        self.assertIn("参照先なし", document)
        self.assertIn("ローカル参照ではありません", document)
        self.assertIn("不正なポインタです", document)
        self.assertIn("不正な参照です", document)
        self.assert_html_is_inert_and_self_contained(document)

        # Targets that are not local pointers stay inert and are not fetched.
        self.assertNotIn('href="https://evil.example/share"', document)

    def test_html_and_markdown_escape_untrusted_values(self):
        payload = (
            '# Injected heading\n- list item\n[click](https://evil.example/x)\n'
            '<script>alert("x")</script> "><img src=x onerror=alert(1)>\n'
            '| cell | pipe | `code` **bold** _em_ https://evil.example/path\n'
            "www.evil.example user@example.com & 'quote'"
        )
        record = minimal_in_memory(
            feature=payload,
            goal=payload,
            note=payload,
            handoffs=[
                {
                    "id": "h1",
                    "stage": "plan",
                    "owner": payload,
                    "status": "done",
                    "decision": payload,
                    "skills": [payload],
                    "inputs": ["/goal"],
                    "outputs": ["/note"],
                    "evidence": [payload],
                }
            ],
        )
        record.pop("result", None)
        document = render(record, "html", "en")
        markdown = render(record, "markdown", "en")
        self.assertIn("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;", document)
        self.assertIn("&#x27;quote&#x27;", document)
        self.assert_html_is_inert_and_self_contained(document)
        self.assertEqual(document.count("</title>"), 1)

        self.assertIn("\\<script\\>", markdown)
        self.assertNotIn("\n# Injected", markdown)
        self.assertNotIn("\n- list item", markdown)
        self.assertNotIn("](https://", markdown)
        self.assertNotIn("://", markdown)
        self.assertNotIn("www.evil", markdown)
        self.assertNotIn("user@example.com", markdown)
        self.assertNotIn("| cell | pipe |", markdown)
        self.assertNotIn("`code`", markdown)
        self.assertNotIn("**bold**", markdown)
        self.assertNotIn("_em_", markdown)
        self.assertIn("\\|", markdown)
        self.assertIn("user\\@example.com", markdown)
        self.assertIsNone(re.search(r"(?<!\\)<(?:script|img|iframe|link)\b", markdown))

    def test_review_exemption_and_absent_values_are_not_invented(self):
        exempt = minimal_in_memory(
            review={"exempt": {"category": "typo", "reason": "Only fixes a spelling mistake."}}
        )
        for fmt in ("html", "markdown"):
            with self.subTest(exempt=fmt):
                text = render(exempt, fmt, "ja")
                self.assertIn("Only fixes a spelling mistake.", text)
                self.assertIn("誤記", text)
                self.assertNotIn("承認済み", text)
                self.assertNotIn("未記録", text)

        plain = minimal_in_memory(
            review={
                "version": "1.0.0",
                "requirements_version": "req-1",
                "depth": "M",
                "independent": True,
                "conclusion": "pass",
                "evidence": "review/1",
                "reason": "No permission change.",
            }
        )
        text = render(plain, "markdown", "ja")
        self.assertIn("深度 M", text)
        self.assertIn("通過", text)
        self.assertNotIn("人間の承認", text)
        self.assertNotIn("未記録", text)

        bare = minimal_in_memory()
        bare.pop("result")
        bare_md = render(bare, "markdown", "ja")
        self.assertNotIn("結果", bare_md)
        self.assertNotIn("未記録", bare_md)
        self.assertEqual(
            [line for line in bare_md.splitlines() if line.startswith("## ")],
            ["## 現在地と判断", "## 工程の流れ"],
        )

    def test_deterministic_does_not_mutate_and_validates_format_language(self):
        record = load_asset("handoff.example.ja.json")
        snapshot = copy.deepcopy(record)
        for fmt in ("html", "markdown"):
            for lang in ("ja", "en"):
                first = delivery_view.render(record, fmt, lang)
                second = delivery_view.render(record, fmt, lang)
                self.assertEqual(first, second)
        self.assertEqual(record, snapshot)
        for fmt, lang in (("pdf", "ja"), ("html", "fr"), ("markdown", "JA"), ("", "en")):
            with self.subTest(fmt=fmt, lang=lang):
                with self.assertRaises(ValueError):
                    delivery_view.render(record, fmt, lang)
        legacy = load_asset("release.example.json")
        for fmt in ("html", "markdown"):
            text = delivery_view.render(legacy, fmt, "ja")
            self.assertIn("34%", text)
            self.assertIn("70%", text)
            self.assertIn("未達", text)
        empty = delivery_view.render({}, "markdown", "en")
        self.assertTrue(empty.strip())
        self.assertNotIn("承認", empty)

    def test_cli_view_uses_assets_and_produces_concise_views(self):
        cases = (
            ("handoff.minimal.ja.json", "markdown", "ja"),
            ("handoff.minimal.ja.json", "html", "ja"),
            ("handoff.example.ja.json", "markdown", "ja"),
            ("handoff.example.ja.json", "html", "ja"),
        )
        for name, fmt, lang in cases:
            with self.subTest(name=name, fmt=fmt):
                completed = subprocess.run(
                    [
                        sys.executable,
                        str(CLI),
                        "view",
                        str(ASSETS / name),
                        "--format",
                        fmt,
                        "--lang",
                        lang,
                    ],
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(completed.returncode, 0, completed.stderr)
                self.assertEqual(completed.stderr, "")
                expected = delivery_view.render(load_asset(name), fmt, lang)
                self.assertEqual(completed.stdout, expected)
                if name.startswith("handoff.minimal"):
                    if fmt == "markdown":
                        self.assertLessEqual(len(completed.stdout.splitlines()), 15)
                    self.assertIn("タイトルを修正", completed.stdout)
                elif fmt == "markdown":
                    self.assertLessEqual(len(completed.stdout), 3000)


if __name__ == "__main__":
    unittest.main()
