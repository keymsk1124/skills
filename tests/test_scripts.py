"""Regression tests for skill scripts."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
DRIFT = ROOT / 'fddd-review/scripts/check_drift.sh'
CLAIMS = ROOT / 'fddd-discover/scripts/check_claims.sh'
AUDIT = ROOT / 'fddd-review/scripts/audit.sh'
QUINT = ROOT / 'fddd-formal-verify/scripts/run_quint.sh'
MUTANT = ROOT / 'fddd-formal-verify/scripts/check_mutant.py'
IMPL_MUTANT = ROOT / 'fddd-implement-verify/scripts/check_impl_mutant.py'
SCAN_DELTA = ROOT / 'fresh-doc-audit/scripts/scan_delta.sh'


ROUTING = ROOT / 'model-routing'
DELIVERY_ASSETS = ROOT / 'product-delivery/assets'

sys.path.insert(0, str(ROUTING / 'scripts'))
sys.path.insert(0, str(ROOT / 'decision-check/scripts'))
sys.path.insert(0, str(ROOT / 'product-delivery/scripts'))
import assist
import decision_check
import delivery_view
import route_eval


class Installation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="skill home ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.agents = self.home / '.agents/skills'
        self.claude = self.home / '.claude/skills'

    def install(self, *args, code=0):
        result = subprocess.run([ROOT / 'install.sh', *args], cwd=self.home,
                                env=dict(os.environ, HOME=str(self.home)), capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stderr)

    def test_both_link_layers_survive_reinstall_and_uninstall_cleanly(self):
        self.install()
        self.install()
        for skill in ROOT.glob('*/SKILL.md'):
            for store in (self.agents, self.claude):
                link = store / skill.parent.name
                self.assertTrue(link.is_symlink())
                self.assertEqual(link.resolve(), skill.parent)
        self.install('--uninstall')
        for store in (self.agents, self.claude):
            self.assertEqual(list(store.iterdir()), [])

    def test_installed_checker_rejects_evidence_after_requirements_change(self):
        self.install()
        skill = self.claude / 'product-delivery'
        record = json.loads((skill / 'assets/release.example.json').read_text())
        record['requirements_version'] += '-revised'
        path = self.home / 'revised.json'
        path.write_text(json.dumps(record))
        check = subprocess.run([sys.executable, skill / 'scripts/delivery.py', 'check', path,
                                '--stage', 'ready'], cwd=self.home, text=True, capture_output=True)
        self.assertEqual(check.returncode, 1, check.stdout + check.stderr)
        self.assertFalse(json.loads(check.stdout)['ok'])

    def test_reuse_note_does_not_transfer_human_approval_to_a_new_candidate(self):
        self.install()
        skill = self.agents / 'product-delivery'
        record = json.loads((skill / 'assets/release.example.json').read_text())
        record['review'].update(depth='H', reason='Persistent data migration', human_approval={
            'version': '1.3.9', 'requirements_version': 'req-1.3', 'approved': True,
            'approver': 'Reviewer', 'evidence': 'review/older-candidate',
            'reuse': {'version': record['version'], 'requirements_version': record['requirements_version'],
                      'reason': 'The implementation looks similar.'},
        })
        path = self.home / 'new-candidate.json'
        path.write_text(json.dumps(record))
        check = subprocess.run([sys.executable, skill / 'scripts/delivery.py', 'check', path,
                                '--stage', 'ready'], cwd=self.home, text=True, capture_output=True)
        self.assertEqual(check.returncode, 1, check.stdout + check.stderr)
        self.assertIn('review.human_approval', json.dumps(json.loads(check.stdout)['problems']))

    def test_installed_cleanup_keeps_drafts_in_a_nested_worktree(self):
        self.check_worktree_containment('outer')

    def test_installed_cleanup_respects_volume_case_sensitivity(self):
        self.check_worktree_containment('OuTeR')

    def check_worktree_containment(self, inner_parent_name):
        self.install()
        env = dict(PATH=os.environ['PATH'], HOME=str(self.home), GIT_CONFIG_NOSYSTEM='1')
        repo = self.home / 'repo'
        outer = self.home / 'outer'
        inner_parent = self.home / inner_parent_name
        inner = inner_parent / '.worktrees/inner'
        subprocess.run(['git', 'init', '-q', '-b', 'main', repo], env=env, check=True)

        def git(*args):
            subprocess.run(['git', '-C', repo, *args], env=env, check=True, capture_output=True)

        (repo / '.gitignore').write_text('.worktrees/\n')
        git('add', '.gitignore')
        git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-qm', 'base')
        git('worktree', 'add', '-qb', 'outer', outer)
        git('worktree', 'add', '-qb', 'inner', inner)
        nested = outer.samefile(inner_parent)
        draft = inner / 'draft'
        draft.write_text('work in progress')
        script = self.claude / 'agent-workspace/scripts/cleanup.sh'
        result = subprocess.run([script, '--repo', repo, '--delete', '--worktree', outer],
                                env=env, cwd=self.home, capture_output=True, text=True)
        if nested:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            git('show-ref', '--verify', '--quiet', 'refs/heads/outer')
        else:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertFalse(outer.exists())
        self.assertEqual(draft.read_text(), 'work in progress')
        git('show-ref', '--verify', '--quiet', 'refs/heads/inner')

    def test_installed_cleanup_preserves_unselected_and_base_worktrees(self):
        self.install()
        env = dict(PATH=os.environ['PATH'], HOME=str(self.home), GIT_CONFIG_NOSYSTEM='1')
        repo = self.home / 'repo'
        subprocess.run(['git', 'init', '-q', '-b', 'main', repo], env=env, check=True)

        def git(*args):
            subprocess.run(['git', '-C', repo, *args], env=env, check=True, capture_output=True)

        git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
            'commit', '--allow-empty', '-qm', 'base')
        git('switch', '-qc', 'side')
        git('worktree', 'add', '-q', self.home / 'base', 'main')
        git('worktree', 'add', '-qb', 'parallel', self.home / 'parallel')
        script = self.agents / 'agent-workspace/scripts/cleanup.sh'
        result = subprocess.run([script, '--repo', repo, '--delete'], env=env,
                                cwd=self.home, capture_output=True, text=True)
        for path, branch in [('base', 'main'), ('parallel', 'parallel')]:
            self.assertTrue((self.home / path / '.git').is_file(), result.stdout + result.stderr)
            git('show-ref', '--verify', '--quiet', 'refs/heads/' + branch)

    def test_existing_local_skill_is_preserved_and_not_linked_into_another_harness(self):
        local = self.agents / 'model-routing'
        local.mkdir(parents=True)
        note = local / 'SKILL.md'
        note.write_text('local copy')
        foreign = self.claude / 'review-policy'
        foreign.parent.mkdir(parents=True)
        foreign.symlink_to(local)
        self.install(code=1)
        self.assertFalse((self.claude / local.name).is_symlink())
        self.install('--uninstall')
        self.assertEqual(note.read_text(), 'local copy')
        self.assertTrue(foreign.is_symlink())
        self.assertEqual(foreign.resolve(), local.resolve())


class DeliveryViewReviewRegressions(unittest.TestCase):
    def load(self, name):
        return json.loads((DELIVERY_ASSETS / name).read_text(encoding='utf-8'))

    def render_all(self, record):
        for fmt in ('markdown', 'html'):
            for lang in ('ja', 'en'):
                yield fmt, lang, delivery_view.render(record, fmt, lang)

    def summary_text(self, fmt, lang, text):
        if fmt == 'markdown':
            heading = '## 現在地と判断' if lang == 'ja' else '## Current status and judgment'
            body = text.split(heading, 1)[1]
            return body.split('\n## ', 1)[0]
        label = '現在地と判断' if lang == 'ja' else 'Current status and judgment'
        start = text.index('<section aria-label="%s">' % label)
        return text[start:text.index('</section>', start)]

    def html_section(self, document, section_id):
        start = document.index('<section id="%s"' % section_id)
        return document[start:document.index('</section>', start)]

    def test_review_human_and_authority_show_scope_and_mismatches(self):
        record = self.load('handoff.example.json')
        record['review']['version'] = '1.3.9'
        record['review']['requirements_version'] = 'req-old-1'
        record['review']['human_approval']['version'] = '1.2.8'
        record['review']['human_approval']['requirements_version'] = 'req-old-2'
        record['readiness']['authority'].update(
            version='1.3.7',
            requirements_version='req-old-3',
            target='staging web',
        )
        for fmt, lang, text in self.render_all(record):
            with self.subTest(fmt=fmt, lang=lang):
                summary = self.summary_text(fmt, lang, text)
                for actual in (
                    '1.3.9', 'req-old-1', '1.2.8', 'req-old-2',
                    '1.3.7', 'req-old-3', 'staging web',
                ):
                    self.assertIn(actual, summary)
                mismatch = '不一致' if lang == 'ja' else 'mismatch'
                self.assertGreaterEqual(summary.count(mismatch), 7)
                self.assertIn(record['version'], summary)
                self.assertIn(record['requirements_version'], summary)
                self.assertIn(record['target'], summary)

        example = self.load('handoff.example.json')
        example['review']['version'] = '1.3.9'
        example['review']['human_approval']['version'] = '1.3.9'
        example['readiness']['authority']['target'] = 'staging web'
        for lang in ('ja', 'en'):
            with self.subTest(detail_lang=lang):
                document = delivery_view.render(example, 'html', lang)
                review = self.html_section(document, 'fact-review')
                release = self.html_section(document, 'fact-release-section')
                mismatch = '不一致' if lang == 'ja' else 'mismatch'
                self.assertIn('1.3.9', review)
                self.assertIn(mismatch, review)
                self.assertIn('staging web', release)
                self.assertIn(mismatch, release)

    def test_review_and_authority_show_missing_scope_explicitly(self):
        record = {
            'schema_version': 1,
            'id': 'P1',
            'feature': 'Probe',
            'goal': 'Check missing scope.',
            'version': '1.0.0',
            'requirements_version': 'req-1',
            'target': 'production',
            'review': {
                'depth': 'M',
                'conclusion': 'pass',
                'independent': True,
                'evidence': 'review/1',
                'reason': 'Checked.',
                'human_approval': {
                    'approved': True,
                    'approver': 'Owner',
                    'evidence': 'approval/1',
                },
            },
            'readiness': {
                'authority': {
                    'approved_by': 'Release manager',
                    'evidence': 'change/1',
                }
            },
            'handoffs': [
                {
                    'id': 'h1',
                    'stage': 'verify',
                    'owner': 'Verifier',
                    'status': 'done',
                    'inputs': [],
                    'outputs': ['/review'],
                }
            ],
        }
        for fmt, lang, text in self.render_all(record):
            with self.subTest(fmt=fmt, lang=lang):
                summary = self.summary_text(fmt, lang, text)
                missing = '未記録' if lang == 'ja' else 'Not recorded'
                self.assertGreaterEqual(summary.count(missing), 7)

    def test_missing_authority_target_in_reproduction_is_shown(self):
        for name in ('handoff.example.json', 'handoff.example.ja.json'):
            record = self.load(name)
            record['handoffs'] = record['handoffs'][:4]
            record.pop('release', None)
            record.pop('observation', None)
            record.pop('target', None)
            record['readiness']['authority'].pop('target', None)
            for fmt, lang, text in self.render_all(record):
                with self.subTest(name=name, fmt=fmt, lang=lang):
                    summary = self.summary_text(fmt, lang, text)
                    missing = '未記録' if lang == 'ja' else 'Not recorded'
                    target_label = '公開先' if lang == 'ja' else 'Release target'
                    if fmt == 'markdown':
                        marker = (
                            '**公開許可:**' if lang == 'ja'
                            else '**Release authority:**'
                        )
                        line = next(
                            row for row in summary.splitlines() if marker in row
                        )
                        self.assertIn(target_label, line)
                        self.assertIn(missing, line)
                    else:
                        self.assertIn(target_label, summary)
                        self.assertIn(missing, summary)
                        detail = self.html_section(text, 'fact-release-section')
                        self.assertIn(target_label, detail)
                        self.assertIn(missing, detail)

    def test_decisions_with_absent_scope_show_missing_coverage(self):
        record = {
            'schema_version': 1,
            'id': 'D1',
            'feature': 'Probe',
            'goal': 'Check absent scope.',
            'review': {
                'depth': 'H',
                'independent': True,
                'conclusion': 'pass',
                'evidence': 'review/1',
                'reason': 'Checked.',
                'human_approval': {
                    'approved': True,
                    'approver': 'Owner',
                    'evidence': 'approval/1',
                },
            },
            'readiness': {
                'authority': {
                    'approved_by': 'Release manager',
                    'evidence': 'change/1',
                }
            },
            'handoffs': [
                {
                    'id': 'h1',
                    'stage': 'verify',
                    'owner': 'Verifier',
                    'status': 'done',
                    'inputs': [],
                    'outputs': ['/review'],
                }
            ],
        }
        for fmt, lang, text in self.render_all(record):
            with self.subTest(fmt=fmt, lang=lang):
                missing = '未記録' if lang == 'ja' else 'Not recorded'
                summary = self.summary_text(fmt, lang, text)
                self.assertGreaterEqual(summary.count(missing), 7)
                if fmt == 'html':
                    review = self.html_section(text, 'fact-review')
                    release = self.html_section(text, 'fact-release-section')
                    self.assertGreaterEqual(review.count(missing), 4)
                    self.assertGreaterEqual(release.count(missing), 3)

    def test_exemption_empty_entries_and_matching_scope_stay_compact(self):
        exempt = self.load('handoff.minimal.json')
        exempt.update(version='1.0.0', requirements_version='req-1')
        exempt['review'] = {
            'exempt': {
                'category': 'typo',
                'reason': 'Only fixes a spelling mistake.',
            }
        }
        for fmt, lang, text in self.render_all(exempt):
            with self.subTest(case='exempt', fmt=fmt, lang=lang):
                missing = '未記録' if lang == 'ja' else 'Not recorded'
                self.assertNotIn(missing, self.summary_text(fmt, lang, text))
                if fmt == 'html':
                    review = self.html_section(text, 'fact-review')
                    self.assertNotIn(missing, review)

        empty = self.load('handoff.minimal.json')
        empty.update(
            version='1.0.0',
            requirements_version='req-1',
            target='production',
            review={},
            readiness={'authority': {}},
        )
        minimal = self.load('handoff.minimal.json')
        for label, record in (('empty', empty), ('minimal', minimal)):
            for fmt, lang, text in self.render_all(record):
                with self.subTest(case=label, fmt=fmt, lang=lang):
                    missing = '未記録' if lang == 'ja' else 'Not recorded'
                    self.assertNotIn(missing, self.summary_text(fmt, lang, text))
                    if fmt == 'html':
                        for section_id in ('fact-review', 'fact-release-section'):
                            if ('<section id="%s"' % section_id) in text:
                                section = self.html_section(text, section_id)
                                self.assertNotIn(missing, section)

        matching = self.load('handoff.minimal.json')
        matching.update(
            version='1.0.0',
            requirements_version='req-1',
            target='production',
            review={
                'version': '1.0.0',
                'requirements_version': 'req-1',
                'depth': 'M',
                'conclusion': 'pass',
                'independent': True,
                'evidence': 'review/1',
                'reason': 'Checked.',
                'human_approval': {
                    'version': '1.0.0',
                    'requirements_version': 'req-1',
                    'approved': True,
                    'approver': 'Owner',
                    'evidence': 'approval/1',
                },
            },
            readiness={
                'authority': {
                    'version': '1.0.0',
                    'requirements_version': 'req-1',
                    'target': 'production',
                    'approved_by': 'Release manager',
                    'evidence': 'change/1',
                }
            },
        )
        for fmt, lang, text in self.render_all(matching):
            with self.subTest(case='matching', fmt=fmt, lang=lang):
                missing = '未記録' if lang == 'ja' else 'Not recorded'
                mismatch = '不一致' if lang == 'ja' else 'mismatch'
                summary = self.summary_text(fmt, lang, text)
                self.assertNotIn(missing, summary)
                self.assertNotIn(mismatch, summary)
                self.assertIn('1.0.0', summary)
                self.assertIn('req-1', summary)
                self.assertIn('production', summary)

    def test_missing_required_check_remains_visible_with_existing_results(self):
        cases = (
            ('handoff.example.json', 'en', '## Checks', 'Passed', 'Not recorded'),
            ('handoff.example.ja.json', 'ja', '## 検証', '合格', '未記録'),
        )
        for name, lang, heading, passed, missing in cases:
            record = self.load(name)
            record['checks'] = [
                item for item in record['checks'] if item.get('id') != 'browser-flow'
            ]
            with self.subTest(lang=lang, fmt='markdown'):
                text = delivery_view.render(record, 'markdown', lang)
                section = text.split(heading, 1)[1].split('\n## ', 1)[0]
                self.assertIn('unit-tests', section)
                self.assertIn(passed, section)
                self.assertIn('browser-flow', section)
                self.assertIn(missing, section)
            with self.subTest(lang=lang, fmt='html'):
                document = delivery_view.render(record, 'html', lang)
                section = self.html_section(document, 'fact-checks')
                self.assertIn('unit-tests', section)
                self.assertIn(passed, section)
                self.assertIn('browser-flow', section)
                self.assertIn(missing, section)

    def test_single_field_result_keeps_key_in_both_views(self):
        for fmt in ('markdown', 'html'):
            outputs = {}
            for key in ('failed', 'passed'):
                record = self.load('handoff.minimal.json')
                record['handoffs'][0]['stage'] = 'verify'
                record['result'] = {key: 1}
                text = delivery_view.render(record, fmt, 'en')
                self.assertIn(key, text)
                self.assertIn('1', text)
                outputs[key] = text
            with self.subTest(fmt=fmt):
                self.assertNotEqual(outputs['failed'], outputs['passed'])

    def test_record_id_pointer_links_to_existing_destination(self):
        record = self.load('handoff.minimal.json')
        record['handoffs'][0]['inputs'].append('/id')
        for lang in ('ja', 'en'):
            with self.subTest(lang=lang):
                document = delivery_view.render(record, 'html', lang)
                ids = set(re.findall(r'id="([^"]+)"', document))
                links = re.findall(
                    r'<a href="#([^"]+)" title="/id">', document
                )
                self.assertTrue(links)
                for target in links:
                    self.assertIn(target, ids)
                for target in re.findall(r'href="#([^"]+)"', document):
                    self.assertIn(target, ids)

    def test_view_body_wraps_long_references_everywhere(self):
        document = delivery_view.render(
            self.load('handoff.minimal.json'), 'html', 'en'
        )
        css = document.split('<style>', 1)[1].split('</style>', 1)[0]
        body = re.search(r'(?:^|[},])\s*body\s*\{([^}]*)\}', css)
        self.assertIsNotNone(body)
        self.assertIn('overflow-wrap:anywhere', body.group(1))

    def test_brief_reserves_target_for_release_environment(self):
        english = (
            ROOT / 'agent-workspace/references/brief-common.md'
        ).read_text(encoding='utf-8')
        japanese = (
            ROOT / 'agent-workspace/references/brief-common.ja.md'
        ).read_text(encoding='utf-8')
        for marker in ('`scope.base`', '`scope.commit`'):
            self.assertIn(marker, english)
            self.assertIn(marker, japanese)
        self.assertIn('`target` (release environment)', english)
        self.assertNotIn('`target` (base branch', english)
        self.assertIn('`target`（公開先の環境）', japanese)
        self.assertNotIn('`target`（取り込み先のブランチ', japanese)


class ModelRouting(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state = Path(temp.name) / 'state.json'
        self.config = Path(temp.name) / 'config.yml'
        self.env = dict(os.environ, HOME=temp.name, MODEL_ROUTING_STATE=str(self.state),
                        MODEL_ROUTING_CONFIG=str(self.config))

    def invoke(self, *args, code=0):
        result = subprocess.run(args, env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def state_command(self, *args, code=0):
        return self.invoke(sys.executable, ROUTING / 'scripts/state.py', *args, code=code)

    def test_auth_block_survives_quota_and_gc_until_clear(self):
        self.state_command('cap', 'a', '--kind', 'auth')
        self.state_command('cap', 'a', '--kind', 'quota', code=3)
        self.state_command('gc')
        result = self.state_command('check', 'a', code=3)
        self.assertEqual(json.loads(result.stdout)['status'], 'blocked')
        self.state_command('clear', 'a')
        self.assertTrue(json.loads(self.state_command('check', 'a').stdout)['available'])

    def test_cap_until_help_describes_utc_offset_and_auth_block(self):
        output = self.state_command('cap', '--help').stdout
        self.assertIn(
            'ISO timestamp with a UTC offset (UTC when omitted); default now + 5h for quota, '
            '+15m for rate; auth blocks until cleared',
            ' '.join(output.split()),
        )

    def test_gc_only_removes_expired_caps(self):
        self.state_command('cap', 'a', '--until', '2000-01-01T00:00:00Z')
        self.state_command('cap', 'b', '--kind', 'rate', '--minutes', '15')
        self.state_command('check', 'a')
        self.state_command('check', 'b', code=3)
        self.state_command('gc')
        self.assertEqual(list(json.loads(self.state.read_text())['accounts']), ['b'])

    def validate(self, *paths, code=0):
        return self.invoke('ruby', ROUTING / 'scripts/validate.rb', *paths, code=code)

    def test_nan_threshold_is_a_validation_error(self):
        example = (ROUTING / 'assets/model-routing.example.yml').read_text()
        self.config.write_text(example.replace('threshold: 0.90', 'threshold: .nan'))
        result = self.validate(code=1)
        self.assertIn('assist.threshold', result.stdout)
        self.assertEqual(result.stderr, '')

    def test_safe_yaml_supports_legacy_dates_timestamps_and_symbols(self):
        example = (ROUTING / 'assets/model-routing.example.yml').read_text()
        self.config.write_text(example + '\nmetadata:\n  - 2020-01-01\n  - 2020-01-01T00:00:00Z\n  - :test\n')
        self.validate()

    def test_full_minute_returns_to_agent_without_waiting(self):
        cfg = {'assist': {'enabled': True, 'delegate_when': ['Review'], 'threshold': 0.9},
               'roles': {'review': 'Review'}, 'effort_adjust': []}
        with patch.dict(os.environ, HOME=self.env['HOME'], GEMINI_API_KEY='test-only',
                        DECISION_CHECK_STATE=str(self.state), DECISION_CHECK_MAX_WAIT='120',
                        DECISION_CHECK_LOG=str(self.config.with_suffix('.jsonl'))), \
                patch.object(decision_check.time, 'sleep', side_effect=AssertionError('unexpected wait')), \
                patch.object(decision_check.request, 'urlopen') as http:
            decision_check.reserve(self.state, 45000)
            self.assertEqual(assist.suggest(cfg, 'task'), {'decided_by': 'agent', 'reason': 'busy'})
            http.assert_not_called()

    @patch.object(assist, 'ask')
    def test_dispatch_table_precedes_service(self, ask):
        cfg = {'assist': {'enabled': True, 'threshold': 0.9}, 'signals': {'account': []}}
        table = (ROUTING / 'references/dispatch.md').read_text().split('## Limit signals\n')[1]
        rows = [line.split('|')[2] for line in table.strip().split('\n\n')[0].splitlines()[2:]]
        signals = {s.strip(' `').casefold() for row in rows for s in row.split(',')}
        self.assertEqual(set(assist.DISPATCH_SIGNALS), {s for s in signals if not s.isdigit()})
        codes = {str(n) for n in range(100, 600) if assist.DISPATCH_STATUS.fullmatch(str(n))}
        self.assertEqual(codes, {s for s in signals if s.isdigit()})
        for message in signals | {'HTTP 403'}:
            self.assertEqual(assist.suggest(cfg, message.upper(), 'account')['reason'], 'dispatch')
        ask.assert_not_called()

    @patch.object(decision_check, 'api_key')
    def test_invalid_wait_has_a_specific_reason(self, key):
        for value in ('', 'n/a', '-1', 'nan', 'inf'):
            with self.subTest(value=value), patch.dict(os.environ, DECISION_CHECK_MAX_WAIT=value,
                                                      DECISION_CHECK_LOG=str(self.state)):
                self.assertEqual(decision_check.decide({}),
                                 {'status': 'unavailable', 'reason': 'invalid_max_wait'})
        key.assert_not_called()

    def test_extraction_keeps_agent_and_legacy_routes_from_any_date(self):
        self.config.write_text((ROUTING / 'assets/model-routing.example.yml').read_text())
        projects = self.state.parent / 'projects'
        projects.mkdir()
        text = ('route: role=review decided_by=decision p=0.92\n'
                '- `route: role=implementation decided_by=agent`\n'
                'Add a parser for the new format and check both formats in tests.')
        research = 'route: role=research\nCompare the tradeoffs of three storage formats for this project.'
        events = [{'type': 'user', 'message': {'content': 'request'}},
                  {'type': 'assistant', 'message': {'content': text}, 'timestamp': '2021-01-01T00:00:00Z'},
                  {'type': 'assistant', 'message': {'content': research}, 'timestamp': '2021-01-02T00:00:00Z'}]
        (projects / 'a.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in events))
        script = ROUTING / 'scripts/route_eval.py'
        result = self.invoke(sys.executable, script, 'extract', self.state, '--projects', projects)
        self.assertEqual(json.loads(result.stdout)['roles'], {'implementation': 1, 'research': 1})
        result = self.invoke(sys.executable, script, 'extract', self.state.with_suffix('.new'),
                             '--projects', projects, '--since', '2020-01-01')
        self.assertEqual(json.loads(result.stdout)['count'], 2)

    def examples(self, events):
        self.state.write_text(''.join(json.dumps({'type': t, 'message': {'content': c}}) + '\n'
                                      for t, c in events))
        return list(route_eval.pairs(self.state, ['review', 'build'], None))

    def test_extraction_uses_assistant_descriptions_and_skips_short_or_internal_text(self):
        task = 'Check the parser for off-by-one errors in the new input format.'
        events = [
            ('user', 'Private request ' * 10),
            ('assistant', 'route: role=review target=direct\n' + 'a' * 39),
            ('assistant', '[T3 Code: ' + 'private' * 20 + ']\nroute: role=review'),
            ('assistant', 'route: role=review\nDelegated task node:' + 'private' * 20),
            ('assistant', [{'type': 'thinking', 'thinking': 'private' * 20},
                           {'type': 'text', 'text': 'route: role=review target=direct\n' + task},
                           {'type': 'text', 'text': 'Second. Third. Fourth.'}]),
            ('assistant', 'route: role=review\n' + 'a' * 40),
        ]
        self.assertEqual(self.examples(events),
                         [{'role': 'review', 'input': task + ' Second. Third.'},
                          {'role': 'review', 'input': 'a' * 40}])

    def test_delegation_briefs_match_in_order_including_split_content_blocks(self):
        task = 'Inspect the parser and write tests that cover the empty input case.'
        for tool, field, title in [('mcp__t3-code__delegate_task', 'task', 'title'),
                                   ('mcp__t3-code__t3_thread_launch', 'message', 'title'),
                                   ('Agent', 'prompt', 'description')]:
            route = {'type': 'text', 'text': 'route: role=review decided_by=decision\nroute: role=build'}
            call = {'type': 'tool_use', 'name': tool,
                    'input': {title: 'Parser', field: '[T3 Code: metadata]\n' + task}}
            other = {'type': 'tool_use', 'name': tool, 'input': {field: 'private' * 20}}
            for blocks in ([[route, other, call]], [[route], [other], [call]], [[other], [call], [route]]):
                with self.subTest(tool=tool, blocks=blocks):
                    self.assertEqual(self.examples(('assistant', group) for group in blocks),
                                     [{'role': 'build', 'input': 'Parser ' + task}])

    def test_delegations_stay_with_their_task(self):
        task = 'Read the diff and look for regressions in date parsing.'
        call = [{'type': 'tool_use', 'name': 'Agent', 'input': {'prompt': 'private' * 10}}]
        events = [('assistant', 'route: role=review'), ('user', 'different request'),
                  ('assistant', call), ('assistant', 'route: role=review target=direct\n' + task)]
        self.assertEqual(self.examples(events), [{'role': 'review', 'input': task}])

    def test_delegations_cross_tool_results_and_fall_back_to_text_when_ambiguous(self):
        task = 'Review the changes to the parser for off-by-one errors.'
        body = 'Check the new parser for errors in line numbering.'
        call = {'type': 'tool_use', 'name': 'Agent', 'input': {'prompt': task}}
        result = {'type': 'tool_result', 'content': 'private' * 10}
        route = 'route: role=review target=director\n' + body
        events = [('assistant', [call]), ('user', [result]), ('assistant', route)]
        self.assertEqual(self.examples(events), [{'role': 'review', 'input': task}])
        self.assertEqual(self.examples([('assistant', [call])] + events), [{'role': 'review', 'input': body}])

    def test_extraction_strips_notification_headers_in_lists_and_quoted_routes(self):
        task = 'Review the changes to the parser for off-by-one errors.'
        body = ('- Delegated task node:' + 'private' * 10 + '\n'
                '> [T3 Code: confidential]\n> route: role=review\n'
                'route: role=build target=direct\n' + task)
        self.assertEqual(self.examples([('assistant', body)]), [{'role': 'build', 'input': task}])

    def test_extraction_blocks_git_ancestors_and_symlinks_in_other_checkouts(self):
        base = self.state.parent
        for index, marker in enumerate(('.git', '.Git', '.git')):
            tree = base / str(index)
            tree.mkdir()
            if index == 0:
                (tree / marker).mkdir()
            else:
                (tree / marker).write_text('gitdir: elsewhere')
            link = base / f'link-{index}'
            link.symlink_to(tree)
            for path in (tree, link):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    route_eval.extract(base, path / 'sub' / 'routes.jsonl', {}, None)
            self.assertFalse((tree / 'sub').exists())

    @patch.object(assist, 'ask')
    def test_explicit_evaluation_works_while_live_assistance_is_off(self, ask):
        self.state.write_text(json.dumps({'input': 'example', 'role': 'review'}))
        cfg = {'assist': {'enabled': False, 'delegate_when': ['Review']},
               'roles': {'review': 'Review'}, 'effort_adjust': []}
        ask.return_value = {'answers': {'role': {'choice': 'review', 'confidence': 0.93}}}
        self.assertEqual(assist.suggest(cfg, 'task')['reason'], 'disabled')
        self.assertEqual(route_eval.evaluate(cfg, self.state, 1)['agreement'], 1)
        ask.assert_called_once()

    @patch.object(assist, 'ask')
    def test_evaluation_excludes_other_from_both_instructions_and_choices(self, ask):
        self.state.write_text(json.dumps({'input': 'example', 'role': 'review'}))
        cfg = {'assist': {'enabled': False}, 'roles': {'review': 'Review', 'build': 'Code'},
               'effort_adjust': []}
        ask.return_value = {'answers': {'role': {'choice': 'review', 'confidence': 0.93}}}
        self.assertEqual(route_eval.evaluate(cfg, self.state, 1, include_other=False)['agreement'], 1)
        question = ask.call_args.args[0]['questions']['role']
        self.assertEqual(question['criteria'], cfg['roles'])
        self.assertNotIn('other', question['instructions'])
        self.assertIn('other', assist.route_request(cfg, 'example')['questions']['role']['criteria'])

    @patch.object(assist, 'ask')
    def test_evaluation_rejects_reserved_roles_and_invalid_choice_counts_before_sending(self, ask):
        for roles, label, include in [(['review', 'other'], 'review', True),
                                      (['review', 'other'], 'review', False),
                                      (['review', 'build'], 'other', True),
                                      (['review'], 'review', False)]:
            self.state.write_text(json.dumps({'input': 'example', 'role': label}))
            cfg = {'assist': {'enabled': False}, 'roles': dict.fromkeys(roles, 'Task'), 'effort_adjust': []}
            with self.subTest(roles=roles, label=label, include=include), self.assertRaises(ValueError):
                route_eval.evaluate(cfg, self.state, 1, include_other=include)
        ask.assert_not_called()

    def test_config_override_and_explicit_path_precedence(self):
        example = ROUTING / 'assets/model-routing.example.yml'
        self.config.write_text(example.read_text().replace('max_hops: 2', 'max_hops: 0'))
        self.validate()
        self.config.write_text(example.read_text().replace('max_hops: 2', 'max_hops: -1'))
        failure = self.validate(code=1)
        self.assertIn('defaults.max_hops', failure.stdout)
        self.assertIn('policies.standard.max_hops', failure.stdout)
        self.validate(example)
        self.validate(ROUTING / 'assets/model-routing.example.ja.yml')

    def test_role_vendor_filter_names_the_author(self):
        example = (ROUTING / 'assets/model-routing.example.yml').read_text()
        self.assertIn('vendor: different_from_author', example)
        self.config.write_text(example.replace('different_from_author', 'different_from_parent'))
        self.assertIn('roles[', self.validate(code=1).stdout)

    def test_optional_assist_config_and_projection(self):
        example = (ROUTING / 'assets/model-routing.example.yml').read_text().split('\nassist:')[0]
        self.config.write_text(example)
        self.validate()
        section = '\nassist:\n  enabled: true\n  threshold: 0.9\n  delegate_when: [Review]\n'
        for old, new, field in [('true', '"yes"', 'enabled'), ('0.9', '-0.1', 'threshold'),
                                ('0.9', '1.01', 'threshold'), ('0.9', 'true', 'threshold'),
                                ('[Review]', '[""]', 'delegate_when'),
                                ('[Review]', 'Review', 'delegate_when')]:
            self.config.write_text(example + section.replace(old, new))
            self.assertIn('assist.' + field, self.validate(code=1).stdout)
        self.config.write_text(example + section)
        projected = json.loads(self.validate('--assist-json').stdout)
        self.assertEqual(projected['assist']['delegate_when'], ['Review'])
        self.assertNotIn('agents', projected)
        self.assertIn('429', projected['signals']['openai-sub'])
        self.assertEqual(projected['effort_adjust'][0]['delta'], 1)

    def test_assist_mode_must_agree_with_enabled_and_is_projected_resolved(self):
        example = (ROUTING / 'assets/model-routing.example.yml').read_text()
        self.assertIn('  enabled: false\n  mode: off\n', example)
        cases = [('false', 'off', 'off'), ('false', '"off"', 'off'), ('false', 'shadow', 'shadow'),
                 ('true', 'on', 'on'), ('true', '"on"', 'on'),
                 ('false', None, 'off'), ('true', None, 'on')]
        for enabled, mode, resolved in cases:
            with self.subTest(enabled=enabled, mode=mode):
                text = f'  enabled: {enabled}\n' + (f'  mode: {mode}\n' if mode else '')
                self.config.write_text(example.replace('  enabled: false\n  mode: off\n', text))
                self.validate()
                self.assertEqual(json.loads(self.validate('--assist-json').stdout)['assist']['mode'], resolved)
        for enabled, mode, message in [('true', 'shadow', 'assist.enabled must be false'),
                                       ('false', 'on', 'assist.enabled must be true'),
                                       ('true', 'off', 'assist.enabled must be false'),
                                       ('false', 'review', 'assist.mode must be one of off, shadow, on'),
                                       ('false', '"yes"', 'assist.mode must be one of'),
                                       ('false', '[shadow]', 'assist.mode must be one of')]:
            with self.subTest(enabled=enabled, mode=mode):
                self.config.write_text(example.replace('  enabled: false\n  mode: off\n',
                                                       f'  enabled: {enabled}\n  mode: {mode}\n'))
                self.assertIn(message, self.validate(code=1).stdout)
        self.config.write_text(example.split('\nassist:')[0])
        self.assertEqual(json.loads(self.validate('--assist-json').stdout)['assist']['mode'], 'off')

    def test_shadow_run_records_the_description_apart_from_the_decision_log(self):
        example = (ROUTING / 'assets/model-routing.example.yml').read_text()
        self.config.write_text(example.replace('  mode: off\n', '  mode: shadow\n'))
        home = Path(self.env['HOME'])
        self.env.update(GEMINI_API_KEY='private-key', DECISION_CHECK_LOG=str(home / 'calls.jsonl'),
                        DECISION_CHECK_STATE=str(self.state))
        script = ROUTING / 'scripts/assist.py'
        program = """
import io, json, runpy, sys
from unittest.mock import patch
def reply(req, timeout):
    answers = {}
    for name, question in json.loads(req.data)['questions'].items():
        kind = question['type']
        answers[name] = {'type': kind, kind: 'review' if kind == 'choice' else 0.2, 'confidence': 0.95}
    return io.BytesIO(json.dumps({'answers': answers, 'usage': {'total_input_tokens': 99}}).encode())
sys.argv = [sys.argv[1], 'route']
with patch('urllib.request.urlopen', reply), patch('sys.stdin', io.StringIO('private-description\\n')):
    runpy.run_path(sys.argv[0], run_name='__main__')
"""
        route = json.loads(self.invoke(sys.executable, '-c', program, script).stdout)
        self.assertEqual({k: v for k, v in route.items() if k != 'record'},
                         {'decided_by': 'agent', 'reason': 'shadow', 'assist': 'shadow'})
        log = home / '.agents/model-routing/shadow.jsonl'
        self.assertEqual(log.stat().st_mode & 0o777, 0o600)
        self.assertEqual(log.parent.stat().st_mode & 0o777, 0o700)
        self.assertNotIn('private-description', (home / 'calls.jsonl').read_text())
        self.assertIn('"route-shadow"', (home / 'calls.jsonl').read_text())
        result = self.invoke(sys.executable, script, 'record', route['record'], 'implementation')
        self.assertEqual(json.loads(result.stdout), {'recorded': True})
        failed = self.invoke(sys.executable, script, 'record', route['record'], 'not-a-role')
        self.assertEqual(json.loads(failed.stdout), {'recorded': False, 'reason': 'invalid_request'})
        suggested, chosen = [json.loads(line) for line in log.read_text().splitlines()]
        self.assertEqual(suggested['input'], 'private-description')
        self.assertEqual(suggested['decision']['answers']['role'], {'choice': 'review', 'confidence': 0.95})
        self.assertEqual((chosen['id'], chosen['role']), (route['record'], 'implementation'))
        report = self.invoke(sys.executable, ROUTING / 'scripts/route_eval.py', 'evaluate', '--shadow')
        self.assertEqual({k: json.loads(report.stdout)[k] for k in ('records', 'count', 'agreement')},
                         {'records': 1, 'count': 1, 'agreement': 0})
        self.assertNotIn('private-description', report.stdout)

    def test_shadow_evaluation_cli_arguments(self):
        script = ROUTING / 'scripts/route_eval.py'
        log = self.state.parent / 'shadow.jsonl'
        log.write_text(json.dumps({'kind': 'suggest', 'id': 'a', 'decision': {'status': 'unavailable'}}) + '\n')
        report = json.loads(self.invoke(sys.executable, script, 'evaluate', '--shadow', log).stdout)
        self.assertEqual((report['records'], report['unavailable'], report['unrecorded']), (1, 1, 1))
        for args in (['evaluate'], ['evaluate', '--shadow', log, '--limit', '5'], ['evaluate', '--shadow', '--no-other'],
                     ['evaluate', '--shadow', self.state.parent / 'missing.jsonl']):
            with self.subTest(args=args):
                self.assertEqual(self.invoke(sys.executable, script, *args, code=2).stdout, '')
        self.config.write_text((ROUTING / 'assets/model-routing.example.yml').read_text())
        sample = self.state.parent / 'sample.jsonl'
        sample.write_text(json.dumps({'input': 'example', 'role': 'review'}) + '\n')
        self.assertEqual(self.invoke(sys.executable, script, 'evaluate', sample, '--limit', '0', code=2).stdout, '')

    def test_decision_cli_split_required_from_stdin_or_file(self):
        script = ROOT / 'decision-check/scripts/decision_check.py'
        payload = json.dumps({'input': 'x' * 200000, 'purpose': 'check', 'questions': {
            'test': {'type': 'noul', 'instructions': 'Check.'}}})
        self.config.write_text(payload)
        for args in ([], [self.config]):
            result = subprocess.run([sys.executable, script, *args], input=payload if not args else '',
                                    env=dict(self.env, GEMINI_API_KEY='private-key',
                                             DECISION_CHECK_LOG=str(self.config.with_suffix('.jsonl'))),
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stderr, '')
            self.assertEqual(json.loads(result.stdout), {'status': 'unavailable', 'reason': 'split_required'})

    def test_assist_question_limit_includes_role_without_effort_rules(self):
        example = (ROUTING / 'assets/model-routing.example.yml').read_text().split('\nallocation:')[0]
        self.config.write_text(example + '\nassist:\n  enabled: true\n  threshold: 0.9\n  delegate_when:\n'
                               + '    - Review\n' * 1000)
        self.assertIn('999', self.validate(code=1).stdout)

    def test_disabled_assist_still_validates_role_ids_and_question_limits(self):
        example = (ROUTING / 'assets/model-routing.example.yml').read_text()
        extra = ('  - id: role-{}\n    when: Task\n    use: astra-high\n    policy: standard\n')
        self.config.write_text(example.replace('  - id: review\n', '  - id: other\n')
                               .replace('roles:\n', 'roles:\n' + ''.join(extra.format(i) for i in range(255)))
                               + '    - Review\n' * 1000)
        errors = self.validate(code=1).stdout
        for expected in ('reserves the role id other', '254 roles', '999 effort'):
            self.assertIn(expected, errors)

    def test_installed_skills_share_the_client_and_ignore_unexpected_response_text(self):
        self.invoke(ROOT / 'install.sh')
        home = Path(self.env['HOME'])
        for directory in ('.agents', '.claude'):
            link = home / directory / 'skills/decision-check'
            self.assertTrue(link.is_symlink())
            self.assertEqual(link.resolve(), ROOT / 'decision-check')
        example = (ROUTING / 'assets/model-routing.example.yml').read_text()
        self.config.write_text(example.replace('enabled: false\n  mode: off', 'enabled: true\n  mode: on'))
        self.env.update(GEMINI_API_KEY='private-key', DECISION_CHECK_LOG=str(home / 'calls.jsonl'),
                        DECISION_CHECK_STATE=str(self.state))
        program = """
import io, json, runpy, sys
from unittest.mock import patch
def reply(req, timeout):
    answers = {}
    for name, question in json.loads(req.data)['questions'].items():
        kind = question['type']
        answers[name] = {'type': kind, kind: 'review' if kind == 'choice' else 0,
                         'confidence': 1, 'echo': 'private-input'}
    return io.BytesIO(json.dumps({'answers': answers, 'usage': {'total_input_tokens': 99}}).encode())
sys.argv = [sys.argv[1], 'route']
with patch('urllib.request.urlopen', reply), patch('sys.stdin', io.StringIO('private-input')):
    runpy.run_path(sys.argv[0], run_name='__main__')
"""
        result = self.invoke(sys.executable, '-c', program, home / '.claude/skills/model-routing/scripts/assist.py')
        self.assertEqual(json.loads(result.stdout)['role'], 'review')
        self.assertNotIn('private-input', (home / 'calls.jsonl').read_text())


def entry(cid, spec='model.qnt::inv_a', result='PASS', evidence=None, **extra):
    fields = {
        'id': cid,
        'spec': spec,
        'mode': 'verify',
        'max_steps': 8,
        'result': result,
        'assumptions': '入力は検証済みの境界を通る。',
        'scenarios': '通常の操作列。',
        'conformance_scope': 'decide と evolve の受理・拒否を照合する。',
        'mutant_evidence': evidence or f'evidence/{cid}-mutant.json',
    }
    fields.update(extra)
    lines = [f'  - id: {fields.pop("id")}']
    for key, value in fields.items():
        if value is None:
            continue
        lines.append(f'    {key}: {value}')
    return '\n'.join(lines) + '\n'


def coverage(entries, protected=('claims.yml',), witnesses=''):
    return (
        'claims_file: claims.yml\n'
        'protected_paths:\n'
        + ''.join(f'  - {path}\n' for path in protected)
        + 'claims:\n'
        + ''.join(entries)
        + witnesses
    )


class CoverageGate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'claims.yml').write_text(json.dumps({'claims': [
            {'id': 'CLM-001', 'category': 'formal-check'},
            {'id': 'CLM-002', 'category': 'formal-check'},
            {'id': 'CLM-003', 'category': 'test-enforced'},
        ]}))
        (self.root / 'evidence').mkdir()
        for cid in ('CLM-001', 'CLM-002'):
            (self.root / f'evidence/{cid}-mutant.json').write_text('{"mutant_killed": true}\n')
        self.coverage = self.root / 'coverage.yml'
        self.coverage.write_text(coverage([
            entry('CLM-001'),
            entry('CLM-001', spec='model.qnt::inv_b'),
            entry('CLM-002'),
        ]))
        self.assertEqual(self.check('--sync')[0], 0)

    def check(self, *args):
        proc = subprocess.run([DRIFT, *args, self.coverage], cwd=self.root, capture_output=True, text=True)
        return proc.returncode, json.loads(proc.stdout)

    def rewrite(self, old, new):
        text = self.coverage.read_text()
        self.assertIn(old, text)
        self.coverage.write_text(text.replace(old, new))

    def test_multiple_invariants_for_one_claim_are_valid(self):
        self.assertEqual(self.check()[1]['status'], 'CLEAN')

    def test_missing_formal_claim_blocks_check_and_sync(self):
        self.rewrite(entry('CLM-002'), '')
        text = self.coverage.read_text()
        self.coverage.write_text(text)
        for args in [(), ('--sync',)]:
            rc, result = self.check(*args)
            self.assertEqual(rc, 2)
            self.assertEqual(result['missing_ids'], ['CLM-002'])

    def test_nonformal_id_is_rejected(self):
        self.rewrite('CLM-002', 'CLM-003')
        rc, result = self.check()
        self.assertEqual(rc, 2)
        self.assertEqual(result['unknown_ids'], ['CLM-003'])

    def test_claims_source_is_required(self):
        self.rewrite('claims_file: claims.yml\n', '')
        self.assertEqual(self.check()[0], 2)

    def test_nonpassing_result_is_incomplete(self):
        self.rewrite(entry('CLM-001', spec='model.qnt::inv_b'), entry('CLM-001', spec='model.qnt::inv_b', result='INDETERMINATE'))
        rc, result = self.check()
        self.assertEqual(rc, 3)
        self.assertEqual(result['status'], 'INCOMPLETE')
        self.assertIn('non-passing-result', [p['kind'] for p in result['problems']])

    def test_missing_mutant_evidence_is_incomplete(self):
        (self.root / 'evidence/CLM-002-mutant.json').unlink()
        rc, result = self.check()
        self.assertEqual(rc, 3)
        self.assertIn('unreadable-mutant-evidence', [p['kind'] for p in result['problems']])

    def test_mutant_evidence_must_report_a_kill(self):
        (self.root / 'evidence/CLM-002-mutant.json').write_text('{"mutant_killed": false}\n')
        rc, result = self.check()
        self.assertEqual(rc, 3)
        self.assertIn('mutant-not-killed', [p['kind'] for p in result['problems']])

    def test_evidence_must_be_a_json_object(self):
        (self.root / 'evidence/CLM-002-mutant.json').write_text('[{"mutant_killed": true}]\n')
        rc, result = self.check()
        self.assertEqual(rc, 3)
        self.assertIn('unreadable-mutant-evidence', [p['kind'] for p in result['problems']])

    def test_stale_evidence_blocks_check_and_sync(self):
        (self.root / 'model.qnt').write_text('v1\n')
        (self.root / 'evidence/CLM-002-mutant.json').write_text(json.dumps({
            'mutant_killed': True, 'spec': 'model.qnt', 'invariant': 'inv_a',
            'spec_sha256': '0' * 64}))
        for args in [(), ('--sync',)]:
            rc, result = self.check(*args)
            self.assertEqual(rc, 3)
            self.assertIn('stale-mutant-evidence', [p['kind'] for p in result['problems']])
        import hashlib
        (self.root / 'evidence/CLM-002-mutant.json').write_text(json.dumps({
            'mutant_killed': True, 'spec': 'model.qnt', 'invariant': 'inv_other',
            'spec_sha256': hashlib.sha256(b'v1\n').hexdigest()}))
        rc, result = self.check()
        self.assertEqual(rc, 3)
        self.assertIn('invariant', result['problems'][0]['reason'])

    def test_pass_simulation_needs_human_approval(self):
        self.rewrite(entry('CLM-002'), entry('CLM-002', result='PASS_SIMULATION'))
        rc, result = self.check()
        self.assertEqual(rc, 3)
        self.assertIn('missing-decision_ref', [p['kind'] for p in result['problems']])
        self.rewrite(entry('CLM-002', result='PASS_SIMULATION'),
                     entry('CLM-002', result='PASS_SIMULATION', decision_ref='dec-1'))
        self.assertEqual(self.check()[1]['status'], 'CLEAN')

    def test_required_record_fields_are_checked(self):
        self.rewrite('    assumptions: 入力は検証済みの境界を通る。\n', '')
        rc, result = self.check()
        self.assertEqual(rc, 3)
        self.assertIn('missing-assumptions', [p['kind'] for p in result['problems']])

    def test_paths_resolve_from_git_toplevel_in_a_subdirectory(self):
        repo = self.root / 'repo'
        (repo / 'specs/order/evidence').mkdir(parents=True)
        (repo / 'docs/domain/order').mkdir(parents=True)
        (repo / 'specs/order/model.qnt').write_text('module order {}\n')
        (repo / 'docs/domain/order/claims.yml').write_text(json.dumps({'context': 'order', 'claims': [
            {'id': 'CLM-001', 'category': 'formal-check'}]}))
        (repo / 'specs/order/evidence/CLM-001-mutant.json').write_text('{"mutant_killed": true}\n')
        cov = repo / 'specs/order/coverage.yml'
        cov.write_text(
            'claims_file: docs/domain/order/claims.yml\n'
            'protected_paths:\n  - specs/order/model.qnt\nclaims:\n'
            + entry('CLM-001', spec='specs/order/model.qnt::inv_a',
                    evidence='specs/order/evidence/CLM-001-mutant.json')
        )
        subprocess.run(['git', 'init', '-q'], cwd=repo, check=True)
        sync = subprocess.run([DRIFT, '--sync', 'coverage.yml'], cwd=cov.parent, capture_output=True, text=True)
        self.assertEqual(sync.returncode, 0, sync.stdout + sync.stderr)
        check = subprocess.run([DRIFT, 'coverage.yml'], cwd=cov.parent, capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        self.assertEqual(json.loads(check.stdout)['status'], 'CLEAN')

    def test_witness_must_show_a_reachable_counterexample(self):
        witness = self.root / 'evidence/wit_a.witness.json'
        witness.write_text('{"status": "FAIL", "violation": true}\n')
        marker = entry('CLM-002')
        witnesses = (
            'witnesses:\n'
            '  - claim: CLM-002\n'
            '    spec: model.qnt::wit_a\n'
            '    mode: verify\n'
            '    max_steps: 8\n'
            '    scenario: 目標状態に到達できる。\n'
            '    evidence: evidence/wit_a.witness.json\n'
        )
        text = self.coverage.read_text().replace(marker, marker + witnesses)
        self.coverage.write_text(text)
        self.assertEqual(self.check()[1]['status'], 'CLEAN')
        witness.write_text('{"status": "PASS", "violation": false}\n')
        rc, result = self.check()
        self.assertEqual(rc, 3)
        self.assertIn('witness-not-reachable', [p['kind'] for p in result['problems']])


class ClaimsGate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.claims = self.root / 'docs/domain/order/claims.yml'
        self.claims.parent.mkdir(parents=True)
        self.claims.write_text(json.dumps({'context': 'order', 'claims': [
            {'id': 'CLM-001', 'statement': '不変条件', 'category': 'formal-check',
             'enforcement': 'specs/order/model.qnt', 'status': 'verified'},
            {'id': 'CLM-002', 'statement': '型の性質', 'category': 'type-enforced',
             'enforcement': 'src/order.rs', 'status': 'verified'},
        ]}))
        self.coverage = self.root / 'specs/order/coverage.yml'
        self.coverage.parent.mkdir(parents=True)

    def check(self, *args):
        proc = subprocess.run([CLAIMS, *args, self.claims], cwd=self.root, capture_output=True, text=True)
        return proc.returncode, json.loads(proc.stdout)

    def test_verified_formal_claim_needs_passing_coverage(self):
        rc, result = self.check()
        self.assertEqual(rc, 1)
        self.assertEqual(result['gate'], 'PENDING')
        self.assertTrue(any('CLM-001' in item for item in result['pending']))

        self.coverage.write_text('claims_file: docs/domain/order/claims.yml\nclaims:\n'
                                 '  - id: CLM-001\n    result: PASS\n')
        rc, result = self.check()
        self.assertEqual(rc, 0, result)
        self.assertEqual(result['gate'], 'PASS')

    def test_nonpassing_coverage_result_keeps_the_gate_pending(self):
        self.coverage.write_text('claims_file: docs/domain/order/claims.yml\nclaims:\n'
                                 '  - id: CLM-001\n    result: INDETERMINATE\n')
        rc, result = self.check()
        self.assertEqual(rc, 1)
        self.assertTrue(any('CLM-001' in item and 'INDETERMINATE' in item for item in result['pending']))

    def test_explicit_coverage_path_is_used(self):
        alternate = self.root / 'other.yml'
        alternate.write_text('claims:\n  - id: CLM-001\n    result: PASS\n')
        rc, result = self.check('--coverage', str(alternate))
        self.assertEqual(rc, 0, result)

    def test_blocking_undecided_still_keeps_the_gate_pending(self):
        self.coverage.write_text('claims:\n  - id: CLM-001\n    result: PASS\n')
        data = json.loads(self.claims.read_text())
        data['claims'].append({'id': 'CLM-003', 'statement': '未決定', 'category': 'undecided',
                               'blocking': True, 'decision_ref': 'dec-1', 'status': 'blocked'})
        self.claims.write_text(json.dumps(data))
        rc, result = self.check()
        self.assertEqual(rc, 1)
        self.assertTrue(any('blocking undecided' in item for item in result['pending']))

    def test_missing_explicit_coverage_file_is_invalid(self):
        proc = subprocess.run([CLAIMS, '--coverage', str(self.root / 'absent.yml'), self.claims],
                              cwd=self.root, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)


class Audit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'core/tests').mkdir(parents=True)
        (self.root / 'core/lib.rs').write_text('match value {\n    _ => (),\n}\n')
        (self.root / 'core/tests/lib.rs').write_text('match value {\n    _ => (),\n}\n')
        (self.root / 'app').mkdir()
        (self.root / 'app/main.rs').write_text('match value {\n    _ => (),\n}\n')

    def run_audit(self, *args):
        proc = subprocess.run([AUDIT, *args], cwd=self.root, capture_output=True, text=True)
        return proc.returncode, proc.stdout

    def test_admit_is_reported_only_in_proof_files(self):
        (self.root / 'app/main.rs').write_text('fn main() { admit(); }\n')
        (self.root / 'proof').mkdir()
        (self.root / 'proof/model.lean').write_text('theorem t : True := by admit\n')
        rc, out = self.run_audit('app', 'proof')
        self.assertEqual(rc, 0)
        self.assertIn('CE-PROOF', out)
        self.assertIn('proof/model.lean', out)
        self.assertNotIn('app/main.rs', out.split('CE-PROOF')[1])

    def test_wildcard_arms_are_limited_to_the_core_and_exclude_tests(self):
        rc, out = self.run_audit('--core', 'core', 'core', 'app')
        self.assertEqual(rc, 0)
        a8 = out.split('== A8:')[1]
        self.assertIn('core/lib.rs', a8)
        self.assertNotIn('core/tests/lib.rs', a8)
        self.assertNotIn('app/main.rs', a8)

    def test_single_file_target_keeps_the_filename(self):
        (self.root / 'proof').mkdir()
        (self.root / 'proof/model.lean').write_text('theorem t : True := by admit\n')
        rc, out = self.run_audit('--core', 'core/lib.rs', 'proof/model.lean')
        self.assertEqual(rc, 0)
        self.assertIn('core/lib.rs:2:', out.split('== A8:')[1])
        self.assertIn('proof/model.lean:1:', out.split('CE-PROOF')[1])

    def test_dense_file_rule_is_not_numeric(self):
        rc, out = self.run_audit('core')
        self.assertEqual(rc, 0)
        self.assertNotIn('A17', out)

    def test_diff_lists_changed_verification_files(self):
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        subprocess.run(['git', 'add', '-A'], cwd=self.root, check=True)
        subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'init'],
                       cwd=self.root, check=True)
        (self.root / 'scripts').mkdir()
        (self.root / 'scripts/gate.sh').write_text('#!/bin/sh\nexit 0\n')
        cov = self.root / 'coverage.yml'
        cov.write_text('claims: []\n')
        (self.root / 'app/main.rs').unlink()
        rc, out = self.run_audit('--diff', 'HEAD', '.')
        self.assertEqual(rc, 0, out)
        section = out.split('VERIFY-FILES')[1]
        self.assertIn('scripts/gate.sh', section)
        self.assertIn('coverage.yml', section)

    def test_diff_lists_committed_verification_files(self):
        git = ['git', '-c', 'user.name=t', '-c', 'user.email=t@t']
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        subprocess.run(['git', 'add', '-A'], cwd=self.root, check=True)
        subprocess.run([*git, 'commit', '-qm', 'init'], cwd=self.root, check=True)
        (self.root / 'claims.yml').write_text('claims: []\n')
        subprocess.run(['git', 'add', '-A'], cwd=self.root, check=True)
        subprocess.run([*git, 'commit', '-qm', 'relax'], cwd=self.root, check=True)
        rc, out = self.run_audit('--diff', 'HEAD~1', '.')
        self.assertEqual(rc, 0, out)
        self.assertIn('claims.yml', out.split('VERIFY-FILES')[1])

    def test_unknown_diff_base_is_an_error(self):
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)
        rc, _ = self.run_audit('--diff', 'no-such-ref', '.')
        self.assertEqual(rc, 2)


class QuintRunner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.spec = self.root / 'model.qnt'
        self.spec.write_text('module model {}\n')

    def run_quint(self, *args, path=None):
        env = {**os.environ}
        if path is not None:
            env['PATH'] = path
        return subprocess.run([shutil.which('bash'), QUINT, *args], cwd=self.root, capture_output=True, text=True, env=env)

    def test_invalid_mode_exits_indeterminate(self):
        proc = self.run_quint('--mode', 'nope', str(self.spec), 'inv_a')
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout)['status'], 'INDETERMINATE')

    def test_missing_spec_exits_indeterminate(self):
        proc = self.run_quint(str(self.root / 'absent.qnt'), 'inv_a')
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(json.loads(proc.stdout)['status'], 'INDETERMINATE')

    def test_missing_quint_is_indeterminate_without_running_the_model(self):
        bin_dir = self.root / 'bin'
        bin_dir.mkdir()
        (bin_dir / 'python3').symlink_to(sys.executable)
        proc = self.run_quint(str(self.spec), 'inv_a', path=str(bin_dir))
        self.assertEqual(proc.returncode, 2)
        result = json.loads(proc.stdout)
        self.assertEqual(result['status'], 'INDETERMINATE')
        self.assertIn('not installed', result['reason'])


class Mutant(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.spec = self.root / 'model.qnt'
        self.spec.write_text('module model {\n  val guard = true\n}\n')
        self.runner = self.root / 'runner.py'
        self.runner.write_text(
            'import json, sys\n'
            'text = open(sys.argv[1]).read()\n'
            'if "guard = false" in text:\n'
            '    print(json.dumps({"status": "FAIL", "violation": True}))\n'
            '    sys.exit(1)\n'
            'print(json.dumps({"status": "PASS"}))\n'
        )

    def check(self, *extra):
        cmd = [sys.executable, MUTANT, '--file', str(self.spec), '--old', 'guard = true',
               '--new', 'guard = false', *extra, '--', sys.executable, str(self.runner), '{spec}']
        proc = subprocess.run(cmd, cwd=self.root, capture_output=True, text=True)
        return proc.returncode, json.loads(proc.stdout)

    def test_baseline_mutation_and_cleanup_run_as_one_step(self):
        rc, result = self.check()
        self.assertEqual(rc, 0, result)
        self.assertTrue(result['mutant_killed'])
        self.assertEqual(result['baseline_status'], 'PASS')
        self.assertEqual(list(self.root.glob('*_mutant_*.qnt')), [])

    def test_surviving_mutant_is_reported(self):
        self.runner.write_text('import json\nprint(json.dumps({"status": "PASS"}))\n')
        rc, result = self.check()
        self.assertEqual(rc, 1)
        self.assertFalse(result['mutant_killed'])
        self.assertIn('survived', result['reason'])

    def test_failing_original_is_not_a_kill(self):
        self.runner.write_text('import json\nprint(json.dumps({"status": "FAIL", "violation": True}))\n')
        rc, result = self.check()
        self.assertEqual(rc, 1)
        self.assertIn('did not pass', result['reason'])

    def test_kill_record_carries_the_spec_hash(self):
        import hashlib
        rc, result = self.check()
        self.assertEqual(rc, 0, result)
        self.assertEqual(result['spec_sha256'], hashlib.sha256(self.spec.read_bytes()).hexdigest())

    def test_edits_without_file_are_invalid(self):
        cmd = [sys.executable, MUTANT, '--old', 'guard = true', '--new', 'guard = false',
               '--', sys.executable, str(self.runner), str(self.spec)]
        proc = subprocess.run(cmd, cwd=self.root, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)

    def test_sigterm_removes_the_temporary_mutant(self):
        self.runner.write_text(
            'import json, sys, time\n'
            'if "mutant" in sys.argv[1]:\n'
            '    time.sleep(30)\n'
            'print(json.dumps({"status": "PASS"}))\n'
        )
        cmd = [sys.executable, MUTANT, '--file', str(self.spec), '--old', 'guard = true',
               '--new', 'guard = false', '--', sys.executable, str(self.runner), '{spec}']
        proc = subprocess.Popen(cmd, cwd=self.root, stdout=subprocess.DEVNULL)
        import time
        deadline = time.time() + 10
        while not list(self.root.glob('*_mutant_*.qnt')) and time.time() < deadline:
            time.sleep(0.05)
        self.assertTrue(list(self.root.glob('*_mutant_*.qnt')))
        proc.terminate()
        proc.wait(timeout=10)
        self.assertEqual(list(self.root.glob('*_mutant_*.qnt')), [])

    def test_unknown_edit_is_invalid(self):
        cmd = [sys.executable, MUTANT, '--file', str(self.spec), '--old', 'absent',
               '--new', 'x', '--', sys.executable, str(self.runner), '{spec}']
        proc = subprocess.run(cmd, cwd=self.root, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)

    def test_unchanged_mutation_is_invalid(self):
        cmd = [sys.executable, MUTANT, '--file', str(self.spec), '--old', 'guard = true',
               '--new', 'guard = true', '--', sys.executable, str(self.runner), '{spec}']
        proc = subprocess.run(cmd, cwd=self.root, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 2)

    def test_single_run_mode_works(self):
        mutant = self.root / 'model_mutant.qnt'
        mutant.write_text('val guard = false\n')
        proc = subprocess.run([sys.executable, MUTANT, '--', sys.executable, str(self.runner), str(mutant)],
                              cwd=self.root, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertTrue(json.loads(proc.stdout)['mutant_killed'])


class ImplMutant(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        (self.repo / 'store.py').write_text('def accepts(expected, actual):\n    return expected == actual  # guard\n')
        (self.repo / 'check.py').write_text(
            'import store\nassert store.accepts(2, 2)\nassert not store.accepts(1, 2), "stale_writer_rejected"\n')
        git = ['git', '-c', 'user.name=t', '-c', 'user.email=t@t']
        subprocess.run(['git', 'init', '-q'], cwd=self.repo, check=True)
        subprocess.run([*git, 'add', '-A'], cwd=self.repo, check=True)
        subprocess.run([*git, 'commit', '-qm', 'init'], cwd=self.repo, check=True)

    def mutate(self, old, new, expect='stale_writer_rejected'):
        before = subprocess.run(['git', 'status', '--porcelain'], cwd=self.repo, capture_output=True).stdout
        proc = subprocess.run([sys.executable, IMPL_MUTANT, '--file', 'store.py', '--old', old, '--new', new,
                               '--expect', expect, '--', sys.executable, 'check.py'],
                              cwd=self.repo, capture_output=True, text=True)
        after = subprocess.run(['git', 'status', '--porcelain'], cwd=self.repo, capture_output=True).stdout
        self.assertEqual(before, after)
        return proc.returncode, json.loads(proc.stdout)

    def test_removed_guard_is_killed_without_touching_worktree(self):
        rc, result = self.mutate('expected == actual', 'True')
        self.assertEqual(rc, 0, result)
        self.assertTrue(result['killed'] and result['worktree_unchanged'])
        self.assertIn('== actual', (self.repo / 'store.py').read_text())

    def test_surviving_mutation_is_reported(self):
        rc, result = self.mutate('# guard', '# changed')
        self.assertEqual(rc, 1)
        self.assertIn('still passes', result['reason'])

    def test_unrelated_failure_does_not_count(self):
        rc, result = self.mutate('expected == actual', 'expected ==')
        self.assertEqual(rc, 1)
        self.assertFalse(result['expected_output_seen'])

    def test_uncommitted_changes_are_included(self):
        (self.repo / 'store.py').write_text('def accepts(expected, actual):\n    return actual == expected\n')
        rc, result = self.mutate('actual == expected', 'True')
        self.assertEqual(rc, 0, result)

    def test_failing_baseline_is_rejected(self):
        (self.repo / 'check.py').write_text('raise SystemExit(1)\n')
        rc, result = self.mutate('expected == actual', 'True')
        self.assertEqual(rc, 1)
        self.assertIn('unmodified copy', result['reason'])

    def test_copies_get_fresh_mtimes_for_build_caches(self):
        os.utime(self.repo / 'store.py', (946684800, 946684800))
        (self.repo / 'check.py').write_text(
            'import os, store\nassert os.path.getmtime("store.py") > 1500000000, "stale_mtime"\n'
            'assert not store.accepts(1, 2), "stale_writer_rejected"\n')
        rc, result = self.mutate('expected == actual', 'True')
        self.assertEqual(rc, 0, result)

    def test_ambiguous_target_is_invalid(self):
        rc, result = self.mutate('actual', 'x')
        self.assertEqual(rc, 2)


class ScanDelta(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'README.md').write_text('# Tool\n\nThe flag was previously required.\n')
        (self.root / 'CHANGELOG.md').write_text('- 旧仕様の欄を廃止\n')
        (self.root / 'notes.txt').write_text('previously\n')

    def scan(self, *args):
        return subprocess.run([SCAN_DELTA, *args], cwd=self.root, capture_output=True, text=True)

    def test_markdown_candidates_are_listed_and_changelog_is_skipped(self):
        result = self.scan('.')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('README.md:3:', result.stdout)
        self.assertNotIn('CHANGELOG.md', result.stdout)
        self.assertNotIn('notes.txt', result.stdout)
        self.assertIn('1 candidate(s) found.', result.stdout)

    def test_all_includes_the_changelog(self):
        result = self.scan('--all', '.')
        self.assertIn('CHANGELOG.md:1:', result.stdout)

    def test_exclude_skips_matching_files(self):
        result = self.scan('--exclude', 'README.md', '.')
        self.assertIn('0 candidate(s) found.', result.stdout)

    def test_missing_path_is_an_error(self):
        self.assertEqual(self.scan('absent').returncode, 2)

    def test_english_delta_cues_are_detected(self):
        guide = self.root / 'guide.md'
        guide.write_text(
            '\n'.join([
                'The flag was removed.',
                'This option was formerly required.',
                'Use X instead of Y.',
                'The field is not used anymore.',
                'There is no more fallback.',
                'Old keys were renamed.',
                'The hook has been dropped.',
                'Old options have been removed.',
            ]) + '\n'
        )
        result = self.scan('guide.md')
        self.assertEqual(result.returncode, 0, result.stderr)
        for line_no in range(1, 9):
            self.assertIn(f'guide.md:{line_no}:', result.stdout)
        self.assertIn('8 candidate(s) found.', result.stdout)


if __name__ == '__main__':
    unittest.main()
