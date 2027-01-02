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


DELIVERY_ASSETS = ROOT / 'product-delivery/assets'

sys.path.insert(0, str(ROOT / 'decision-check/scripts'))
sys.path.insert(0, str(ROOT / 'product-delivery/scripts'))
import decision_check
import delivery_view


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
        local = self.agents / 'fresh-doc-audit'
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
