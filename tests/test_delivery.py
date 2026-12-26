"""Exercise the optional offline delivery checker through its CLI."""

import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'product-delivery'
SCRIPT = SKILL / 'scripts' / 'delivery.py'
ASSETS = SKILL / 'assets'


def run_cli(*args):
    completed = subprocess.run(
        [sys.executable, str(SCRIPT)] + [str(arg) for arg in args],
        capture_output=True,
        text=True,
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        raise AssertionError(
            'stdout is not JSON: %r (stderr %r)' % (completed.stdout, completed.stderr)
        )
    return completed.returncode, payload


def load_release(name='release.example.json'):
    return json.loads((ASSETS / name).read_text(encoding='utf-8'))


def shape(value):
    if isinstance(value, dict):
        return {key: shape(value[key]) for key in sorted(value)}
    if isinstance(value, list):
        return [shape(item) for item in value]
    return type(value).__name__


def trial(index=1, **overrides):
    row = {
        'trial_id': 'trial-%d' % index,
        'task': 'saved-search-restore',
        'condition': 'baseline',
        'evaluation_set': 'saved-search-acceptance-v1',
        'model': 'example-model-a',
        'procedure_version': 'v1',
        'passed': True,
        'tokens': 1000,
        'elapsed_seconds': 60,
        'cost': {'amount': 0.1, 'currency': 'USD'},
    }
    row.update(overrides)
    return row


class DeliveryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.counter = 0

    def write_json(self, data):
        self.counter += 1
        path = self.tmp / ('record-%d.json' % self.counter)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        return path

    def write_jsonl(self, rows):
        self.counter += 1
        path = self.tmp / ('runs-%d.jsonl' % self.counter)
        path.write_text(
            ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows),
            encoding='utf-8',
        )
        return path

    def check(self, record, stage='ready'):
        return run_cli('check', self.write_json(record), '--stage', stage)

    def assert_problem(self, payload, expected_field):
        fields = [problem['field'] for problem in payload['problems']]
        self.assertIn(expected_field, fields, 'problems were %r' % fields)

    def test_examples_pass_every_stage_in_both_languages(self):
        for name in ('release.example.json', 'release.example.ja.json'):
            for stage in ('ready', 'released', 'observed'):
                with self.subTest(name=name, stage=stage):
                    code, payload = run_cli(
                        'check', ASSETS / name, '--stage', stage
                    )
                    self.assertEqual(code, 0, payload)
                    self.assertTrue(payload['ok'])
                    self.assertEqual(payload['stage'], stage)
                    self.assertEqual(payload['version'], '1.4.0')
                    self.assertEqual(payload['problems'], [])
                    if stage == 'observed':
                        self.assertEqual(payload['result'], 'not_met')
                        self.assertFalse(payload['goal_met'])
                        self.assertEqual(payload['decision'], 'fix')

    def test_example_records_required_scope_and_review_rationale(self):
        for name in ('release.example.json', 'release.example.ja.json'):
            with self.subTest(name=name):
                record = load_release(name)
                self.assertEqual(record['version'], '1.4.0')
                self.assertEqual(record['requirements_version'], 'req-1.4')
                self.assertEqual(record['acceptance'][0]['id'], 'AC1')
                self.assertEqual(record['review']['depth'], 'M')
                self.assertTrue(record['review']['reason'].strip())
                self.assertEqual(record['review']['version'], '1.4.0')
                self.assertEqual(record['review']['requirements_version'], 'req-1.4')
                expected_targets = (
                    {'unit-tests': 'CI', 'browser-flow': 'staging web'}
                    if name == 'release.example.json'
                    else {'unit-tests': 'CI', 'browser-flow': 'ステージングWebアプリ'}
                )
                self.assertEqual(
                    {check['id']: check['target'] for check in record['checks']},
                    expected_targets,
                )
                for check in record['checks']:
                    self.assertEqual(check['version'], '1.4.0')
                    self.assertEqual(check['requirements_version'], 'req-1.4')
                    self.assertNotEqual(check['target'], record['target'])
                    self.assertEqual(check['reuse']['version'], record['version'])
                    self.assertEqual(
                        check['reuse']['requirements_version'],
                        record['requirements_version'],
                    )
                    self.assertEqual(check['reuse']['target'], record['target'])
                    self.assertTrue(check['reuse']['reason'].strip())
                authority = record['readiness']['authority']
                self.assertIsInstance(authority, dict)
                self.assertEqual(authority['version'], '1.4.0')
                self.assertEqual(authority['requirements_version'], 'req-1.4')
                self.assertEqual(authority['target'], record['target'])
                self.assertTrue(authority['approved_by'].strip())
                self.assertTrue(authority['evidence'].strip())
                self.assertEqual(
                    record['release']['smoke']['target'], record['release']['target']
                )
                self.assertFalse(record['observation']['stop_condition_met'])
                self.assertEqual(record['observation']['result'], 'not_met')
                self.assertEqual(record['observation']['measured_value'], 34)
                self.assertEqual(record['observation']['target_value'], 70)

    def test_english_and_japanese_assets_share_keys_and_enums(self):
        english = load_release()
        japanese = load_release('release.example.ja.json')
        self.assertEqual(shape(english), shape(japanese))
        for key in (
            'version',
            'requirements_version',
            'target',
        ):
            self.assertTrue(english[key])
            self.assertTrue(japanese[key])
        self.assertEqual(english['acceptance'][0]['id'], 'AC1')
        self.assertEqual(japanese['acceptance'][0]['id'], 'AC1')
        self.assertEqual(
            [item['id'] for item in english['required_checks']],
            [item['id'] for item in japanese['required_checks']],
        )
        for key in ('depth', 'conclusion'):
            self.assertEqual(english['review'][key], japanese['review'][key])
        for key in ('status',):
            self.assertEqual(english['checks'][0][key], japanese['checks'][0][key])
            self.assertEqual(
                english['release']['smoke'][key],
                japanese['release']['smoke'][key],
            )
        for key in ('direction', 'result', 'decision'):
            self.assertEqual(english['observation'][key], japanese['observation'][key])
        self.assertEqual(
            english['observation']['stop_condition_met'],
            japanese['observation']['stop_condition_met'],
        )
        self.assertEqual(
            english['observation']['target_value'],
            japanese['observation']['target_value'],
        )
        self.assertEqual(
            english['observation']['measured_value'],
            japanese['observation']['measured_value'],
        )

        english_runs = [
            json.loads(line)
            for line in (ASSETS / 'runs.example.jsonl').read_text(encoding='utf-8').splitlines()
        ]
        japanese_runs = [
            json.loads(line)
            for line in (ASSETS / 'runs.example.ja.jsonl').read_text(encoding='utf-8').splitlines()
        ]
        self.assertEqual(len(english_runs), 6)
        self.assertEqual(len(japanese_runs), 6)
        self.assertEqual(shape(english_runs[0]), shape(japanese_runs[0]))
        self.assertEqual(
            [row['trial_id'] for row in english_runs],
            [row['trial_id'] for row in japanese_runs],
        )

    def test_check_failures_hold_back_ready(self):
        cases = []
        record = load_release()
        record['checks'][0]['status'] = 'failed'
        cases.append(('failed check', record, 'checks[0].status'))
        record = load_release()
        record['checks'][0]['version'] = '1.3.9'
        del record['checks'][0]['reuse']
        cases.append(('stale check version', record, 'checks[0].version'))
        record = load_release()
        record['checks'][0]['requirements_version'] = 'req-1.3'
        del record['checks'][0]['reuse']
        cases.append(
            ('stale check requirements version', record, 'checks[0].requirements_version')
        )
        record = load_release()
        del record['checks'][0]['requirements_version']
        cases.append(
            ('missing check requirements version', record, 'checks[0].requirements_version')
        )
        record = load_release()
        record['checks'][0]['target'] = 'staging'
        del record['checks'][0]['reuse']
        cases.append(('check target mismatch', record, 'checks[0].target'))
        record = load_release()
        del record['checks'][0]['target']
        cases.append(('missing check target', record, 'checks[0].target'))
        record = load_release()
        record['checks'][0]['evidence'] = '  '
        cases.append(('blank check evidence', record, 'checks[0].evidence'))
        record = load_release()
        record['checks'].pop()
        cases.append(('missing required check', record, 'checks'))
        record = load_release()
        record['checks'].append(
            {
                'id': 'extra-check',
                'version': '1.4.0',
                'status': 'passed',
                'evidence': 'ci/extra',
            }
        )
        cases.append(('unknown check result', record, 'checks'))
        record = load_release()
        record['required_checks'][0]['acceptance'] = ['AC2']
        cases.append(('unknown acceptance reference', record, 'required_checks[0].acceptance[0]'))
        record = load_release()
        record['acceptance'].append({'id': 'AC2', 'criterion': 'Another criterion.'})
        cases.append(('uncovered acceptance', record, 'required_checks'))
        record = load_release()
        record['acceptance'].append(dict(record['acceptance'][0]))
        cases.append(('duplicate acceptance id', record, 'acceptance[1].id'))
        record = load_release()
        record['goal'] = ''
        cases.append(('blank goal', record, 'goal'))
        record = load_release()
        record['requirements_version'] = '  '
        cases.append(('blank requirements version', record, 'requirements_version'))
        record = load_release()
        record['requirements_version'] = 'req-2.0'
        cases.append(('stale requirements version', record, 'checks[0].requirements_version'))
        record = load_release()
        record['version'] = '1.5.0'
        cases.append(('stale record version', record, 'checks[0].version'))
        record = load_release()
        record['review']['requirements_version'] = 'req-1.3'
        cases.append(('stale review requirements version', record, 'review.requirements_version'))
        record = load_release()
        del record['review']['requirements_version']
        cases.append(
            ('missing review requirements version', record, 'review.requirements_version')
        )
        record = load_release()
        record['review']['version'] = '1.3.9'
        cases.append(('stale review version', record, 'review.version'))
        record = load_release()
        record['review']['reason'] = ' '
        cases.append(('blank review reason', record, 'review.reason'))
        record = load_release()
        del record['review']['reason']
        cases.append(('missing review reason', record, 'review.reason'))
        for label, data, field in cases:
            with self.subTest(case=label):
                code, payload = self.check(data)
                self.assertEqual(code, 1, payload)
                self.assertFalse(payload['ok'])
                self.assertEqual(payload['error'], 'insufficient_conditions')
                self.assert_problem(payload, field)

    def test_reuse_links_unaffected_evidence_with_reason(self):
        record = load_release()
        record['checks'][0]['version'] = '1.3.9'
        record['checks'][0]['requirements_version'] = 'req-1.3'
        record['checks'][0]['target'] = 'staging'
        record['checks'][0]['reuse'] = {
            'version': '1.4.0',
            'requirements_version': 'req-1.4',
            'target': 'production web',
            'reason': 'Only help text changed; the tested code path is unchanged.',
        }
        code, payload = self.check(record)
        self.assertEqual(code, 0, payload)

        record['checks'][0]['reuse']['reason'] = ' '
        code, payload = self.check(record)
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'checks[0].reuse.reason')

        record['checks'][0]['reuse']['reason'] = 'Only help text changed.'
        record['checks'][0]['reuse']['target'] = 'staging'
        code, payload = self.check(record)
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'checks[0].reuse.target')

        record['checks'][0]['reuse']['target'] = 'production web'
        record['checks'][0]['reuse']['version'] = '1.3.9'
        code, payload = self.check(record)
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'checks[0].reuse.version')

        record = load_release()
        record['checks'][0]['reuse'] = {
            'version': '1.3.9',
            'requirements_version': 'req-1.3',
            'target': 'staging',
            'reason': 'Conflicting reuse link.',
        }
        code, payload = self.check(record)
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'checks[0].reuse.version')

    def test_review_depths_approval_and_limited_exemption(self):
        record = load_release()
        record['review']['independent'] = False
        code, payload = self.check(record)
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'review.independent')

        record = load_release()
        record['review']['conclusion'] = 'changes_requested'
        code, payload = self.check(record)
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'review.conclusion')

        record = load_release()
        record['review']['evidence'] = ''
        code, payload = self.check(record)
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'review.evidence')

        record = load_release()
        record['review']['depth'] = 'H'
        code, payload = self.check(record)
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'review.human_approval')

        record['review']['human_approval'] = {
            'version': '1.4.0',
            'requirements_version': 'req-1.4',
            'approved': True,
            'approver': 'Product owner',
            'evidence': 'approval/record-1',
        }
        code, payload = self.check(record)
        self.assertEqual(code, 0, payload)

        record['review']['human_approval']['approved'] = False
        code, payload = self.check(record)
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'review.human_approval.approved')

        record['review']['human_approval']['approved'] = True
        record['review']['human_approval']['version'] = '1.3.9'
        code, payload = self.check(record)
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'review.human_approval.version')

        record['review']['human_approval']['version'] = '1.4.0'
        record['review']['human_approval']['requirements_version'] = 'req-1.3'
        code, payload = self.check(record)
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'review.human_approval.requirements_version')

        record['review']['human_approval']['requirements_version'] = 'req-1.4'
        del record['review']['human_approval']['requirements_version']
        code, payload = self.check(record)
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'review.human_approval.requirements_version')

        record['review']['human_approval']['requirements_version'] = 'req-1.4'
        record['review']['human_approval']['version'] = '1.3.9'
        record['review']['human_approval']['requirements_version'] = 'req-1.3'
        record['review']['human_approval']['reuse'] = {
            'version': '1.4.0',
            'requirements_version': 'req-1.4',
            'reason': 'The approval covers the unchanged release scope.',
        }
        code, payload = self.check(record)
        self.assertEqual(code, 1, payload)
        self.assert_problem(payload, 'review.human_approval.version')
        self.assert_problem(payload, 'review.human_approval.requirements_version')

        record['review']['human_approval']['version'] = '1.4.0'
        record['review']['human_approval']['requirements_version'] = 'req-1.4'
        code, payload = self.check(record)
        self.assertEqual(code, 0, payload)

        record = load_release()
        record['review'] = {
            'version': '1.4.0',
            'requirements_version': 'req-1.4',
            'exempt': {
                'category': 'typo',
                'reason': 'Fixes a spelling error in a label without changing its meaning.',
            },
        }
        code, payload = self.check(record)
        self.assertEqual(code, 0, payload)

        record['review']['version'] = '1.3.9'
        record['review']['requirements_version'] = 'req-1.3'
        record['review']['reuse'] = {
            'version': '1.4.0',
            'requirements_version': 'req-1.4',
            'reason': 'The typo fix is unchanged across the version label.',
        }
        code, payload = self.check(record)
        self.assertEqual(code, 1, payload)
        self.assert_problem(payload, 'review.version')
        self.assert_problem(payload, 'review.requirements_version')

        record['review']['version'] = '1.4.0'
        record['review']['requirements_version'] = 'req-1.4'
        code, payload = self.check(record)
        self.assertEqual(code, 0, payload)

        for category in ('format', 'link'):
            record['review']['exempt'] = {
                'category': category,
                'reason': 'A limited non-behavioral edit.',
            }
            code, payload = self.check(record)
            self.assertEqual(code, 0, payload)

        record['review']['exempt']['reason'] = ' '
        code, payload = self.check(record)
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'review.exempt.reason')

        for category in ('comment', 'feature'):
            record['review']['exempt'] = {
                'category': category,
                'reason': 'A feature change.',
            }
            code, payload = self.check(record)
            self.assertEqual(code, 2, payload)
            self.assertEqual(payload['error'], 'invalid_input')
            self.assert_problem(payload, 'review.exempt.category')

        record = load_release()
        record['review']['exempt'] = {
            'category': 'typo',
            'reason': 'Fixes a spelling error without changing meaning.',
        }
        code, payload = self.check(record)
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'review')

        record = load_release()
        record['review']['exempt'] = {
            'category': 'typo',
            'reason': 'Fixes a spelling error without changing meaning.',
        }
        record['review']['conclusion'] = 'blocked'
        code, payload = self.check(record)
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'review')

        record = load_release()
        record['review']['version'] = '1.3.9'
        record['review']['requirements_version'] = 'req-1.3'
        record['review']['reuse'] = {
            'version': '1.4.0',
            'requirements_version': 'req-1.4',
            'reason': 'The reviewed change is unchanged; only the version label moved.',
        }
        code, payload = self.check(record)
        self.assertEqual(code, 1, payload)
        self.assert_problem(payload, 'review.version')
        self.assert_problem(payload, 'review.requirements_version')

        record['review']['version'] = '1.4.0'
        record['review']['requirements_version'] = 'req-1.4'
        code, payload = self.check(record)
        self.assertEqual(code, 0, payload)

        record['review']['reuse']['reason'] = ' '
        code, payload = self.check(record)
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'review.reuse.reason')

        record['review']['reuse']['reason'] = 'The reviewed change is unchanged.'
        record['review']['reuse']['version'] = '1.3.9'
        code, payload = self.check(record)
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'review.reuse.version')

    def test_open_major_issues_and_readiness_block_ready(self):
        cases = []
        record = load_release()
        del record['open_major_issues']
        cases.append(('missing issue declaration', record, 'open_major_issues'))
        record = load_release()
        record['open_major_issues'] = ['BUG-3: result order differs after restore']
        cases.append(('open major issue', record, 'open_major_issues'))
        record = load_release()
        record['readiness']['environment'] = 'staging'
        cases.append(('environment mismatch', record, 'readiness.environment'))
        record = load_release()
        record['readiness']['environment_ready'] = False
        cases.append(('environment not ready', record, 'readiness.environment_ready'))
        record = load_release()
        record['readiness']['stop'] = ''
        cases.append(('missing stop plan', record, 'readiness.stop'))
        record = load_release()
        del record['readiness']['authority']
        cases.append(('missing release authority', record, 'readiness.authority'))
        record = load_release()
        record['readiness']['authority'] = 'Release manager'
        cases.append(('plain string authority', record, 'readiness.authority'))
        record = load_release()
        record['readiness']['authority']['version'] = '1.3.9'
        cases.append(('authority version mismatch', record, 'readiness.authority.version'))
        record = load_release()
        record['readiness']['authority']['requirements_version'] = 'req-1.3'
        cases.append(
            (
                'authority requirements mismatch',
                record,
                'readiness.authority.requirements_version',
            )
        )
        record = load_release()
        record['readiness']['authority']['target'] = 'staging'
        cases.append(('authority target mismatch', record, 'readiness.authority.target'))
        record = load_release()
        record['readiness']['authority']['approved_by'] = ''
        cases.append(('blank authority approver', record, 'readiness.authority.approved_by'))
        record = load_release()
        del record['readiness']['authority']['evidence']
        cases.append(('missing authority evidence', record, 'readiness.authority.evidence'))
        record = load_release()
        del record['readiness']
        cases.append(('missing readiness', record, 'readiness'))
        for label, data, field in cases:
            with self.subTest(case=label):
                code, payload = self.check(data)
                self.assertEqual(code, 1, payload)
                self.assert_problem(payload, field)

    def test_released_requires_same_version_environment_and_smoke_pass(self):
        cases = []
        record = load_release()
        del record['release']
        cases.append(('missing release', record, 'release'))
        record = load_release()
        record['release']['version'] = '1.3.9'
        cases.append(('old release version', record, 'release.version'))
        record = load_release()
        record['release']['target'] = 'staging'
        cases.append(('wrong release target', record, 'release.target'))
        record = load_release()
        record['release']['evidence'] = ' '
        cases.append(('blank release evidence', record, 'release.evidence'))
        record = load_release()
        record['release']['smoke']['status'] = 'failed'
        cases.append(('failed smoke', record, 'release.smoke.status'))
        record = load_release()
        record['release']['smoke']['status'] = 'not_run'
        cases.append(('unrun smoke', record, 'release.smoke.status'))
        record = load_release()
        record['release']['smoke']['version'] = '1.3.9'
        cases.append(('old smoke version', record, 'release.smoke.version'))
        record = load_release()
        record['release']['smoke']['target'] = 'staging'
        cases.append(('smoke target mismatch', record, 'release.smoke.target'))
        record = load_release()
        del record['release']['smoke']['target']
        cases.append(('missing smoke target', record, 'release.smoke.target'))
        record = load_release()
        record['release']['smoke']['evidence'] = ''
        cases.append(('blank smoke evidence', record, 'release.smoke.evidence'))
        for label, data, field in cases:
            with self.subTest(case=label):
                code, payload = self.check(data, 'released')
                self.assertEqual(code, 1, payload)
                self.assert_problem(payload, field)

    def test_observed_reports_honest_outcomes_and_rejects_false_met(self):
        record = load_release()
        record['observation']['result'] = 'met'
        code, payload = self.check(record, 'observed')
        self.assertEqual(code, 1, payload)
        self.assert_problem(payload, 'observation.result')

        record = load_release()
        record['observation']['measured_value'] = 81
        record['observation']['result'] = 'not_met'
        code, payload = self.check(record, 'observed')
        self.assertEqual(code, 1, payload)
        self.assert_problem(payload, 'observation.result')

        record = load_release()
        record['observation']['measured_value'] = 80
        record['observation']['result'] = 'met'
        code, payload = self.check(record, 'observed')
        self.assertEqual(code, 0, payload)
        self.assertTrue(payload['goal_met'])
        self.assertEqual(payload['result'], 'met')

        record = load_release()
        record['observation']['measured_value'] = 80
        record['observation']['result'] = 'abnormal'
        record['observation']['stop_condition_met'] = True
        record['observation']['decision'] = 'stop'
        code, payload = self.check(record, 'observed')
        self.assertEqual(code, 0, payload)
        self.assertFalse(payload['goal_met'])
        self.assertEqual(payload['result'], 'abnormal')
        self.assertEqual(payload['decision'], 'stop')

        record = load_release()
        record['observation']['measured_value'] = 80
        record['observation']['result'] = 'abnormal'
        record['observation']['stop_condition_met'] = True
        record['observation']['decision'] = 'continue'
        code, payload = self.check(record, 'observed')
        self.assertEqual(code, 1, payload)
        self.assert_problem(payload, 'observation.decision')

        record = load_release()
        record['observation']['result'] = 'abnormal'
        record['observation']['stop_condition_met'] = False
        record['observation']['decision'] = 'stop'
        code, payload = self.check(record, 'observed')
        self.assertEqual(code, 1, payload)
        self.assert_problem(payload, 'observation.stop_condition_met')

        record = load_release()
        record['observation']['result'] = 'abnormal'
        record['observation']['decision'] = 'stop'
        del record['observation']['stop_condition_met']
        code, payload = self.check(record, 'observed')
        self.assertEqual(code, 1, payload)
        self.assert_problem(payload, 'observation.stop_condition_met')

        record = load_release()
        record['observation']['measured_value'] = 80
        record['observation']['result'] = 'met'
        record['observation']['stop_condition_met'] = True
        code, payload = self.check(record, 'observed')
        self.assertEqual(code, 1, payload)
        self.assert_problem(payload, 'observation.stop_condition_met')

        record = load_release()
        record['observation']['direction'] = 'at_most'
        record['observation']['target_value'] = 10
        record['observation']['result'] = 'met'
        code, payload = self.check(record, 'observed')
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'observation.result')

        record = load_release()
        record['observation']['direction'] = 'at_most'
        record['observation']['target_value'] = 10
        record['observation']['measured_value'] = 5
        record['observation']['result'] = 'not_met'
        code, payload = self.check(record, 'observed')
        self.assertEqual(code, 1)
        self.assert_problem(payload, 'observation.result')

        cases = []
        record = load_release()
        del record['observation']
        cases.append(('missing observation', record, 'observation'))
        record = load_release()
        del record['observation']['stop_condition_met']
        cases.append(('missing stop condition flag', record, 'observation.stop_condition_met'))
        record = load_release()
        record['observation']['version'] = '1.3.9'
        cases.append(('old observation version', record, 'observation.version'))
        record = load_release()
        record['observation']['target'] = 'staging'
        cases.append(('wrong observation target', record, 'observation.target'))
        record = load_release()
        record['observation']['decision_reason'] = ''
        cases.append(('blank decision reason', record, 'observation.decision_reason'))
        record = load_release()
        del record['observation']['decision_evidence']
        cases.append(('missing decision evidence', record, 'observation.decision_evidence'))
        record = load_release()
        del record['observation']['evidence']
        cases.append(('missing measurement evidence', record, 'observation.evidence'))
        for label, data, field in cases:
            with self.subTest(case=label):
                code, payload = self.check(data, 'observed')
                self.assertEqual(code, 1, payload)
                self.assert_problem(payload, field)

    def test_invalid_input_returns_exit_two_json(self):
        record = load_release()
        record['checks'][0]['status'] = 'green'
        code, payload = self.check(record)
        self.assertEqual(code, 2, payload)
        self.assertEqual(payload['error'], 'invalid_input')
        self.assert_problem(payload, 'checks[0].status')

        record = load_release()
        record['open_major_issues'] = 'none'
        code, payload = self.check(record)
        self.assertEqual(code, 2)
        self.assert_problem(payload, 'open_major_issues')

        broken = self.tmp / 'broken.json'
        broken.write_text('{', encoding='utf-8')
        code, payload = run_cli('check', broken, '--stage', 'ready')
        self.assertEqual(code, 2)
        self.assert_problem(payload, 'file')

        constant = self.tmp / 'constant.json'
        constant.write_text(
            (ASSETS / 'release.example.json')
            .read_text(encoding='utf-8')
            .replace('"target_value": 70', '"target_value": NaN'),
            encoding='utf-8',
        )
        code, payload = run_cli('check', constant, '--stage', 'observed')
        self.assertEqual(code, 2)
        self.assert_problem(payload, 'file')

        list_record = self.tmp / 'list.json'
        list_record.write_text('[]', encoding='utf-8')
        code, payload = run_cli('check', list_record, '--stage', 'ready')
        self.assertEqual(code, 2)
        self.assert_problem(payload, 'record')

        code, payload = run_cli('check', self.tmp / 'missing.json', '--stage', 'ready')
        self.assertEqual(code, 2)
        self.assert_problem(payload, 'file')

        example = ASSETS / 'release.example.json'
        for args in (
            ('check', example, '--stage', 'done'),
            ('check', example),
            ('check', example, '--stage'),
            ('check', example, '--stage', 'ready', 'extra'),
            ('unknown', example),
            (),
        ):
            with self.subTest(args=args):
                code, payload = run_cli(*args)
                self.assertEqual(code, 2)
                self.assertEqual(payload['error'], 'invalid_input')
                self.assert_problem(payload, 'arguments')

        code, payload = run_cli('--help')
        self.assertEqual(code, 0)
        self.assertTrue(payload['ok'])
        self.assertIn('check', payload['usage'])

    def test_summarize_examples_and_failure_inclusive_cost(self):
        for name in ('runs.example.jsonl', 'runs.example.ja.jsonl'):
            with self.subTest(name=name):
                code, payload = run_cli('summarize', ASSETS / name)
                self.assertEqual(code, 0, payload)
                self.assertTrue(payload['ok'])
                self.assertEqual(payload['trial_count'], 6)
                self.assertEqual(payload['group_count'], 2)
                self.assertNotIn('totals', payload)
                baseline, candidate = payload['groups']
                self.assertEqual(
                    (baseline['condition'], candidate['condition']),
                    ('baseline', 'product-delivery'),
                )
                self.assertEqual(
                    (baseline['trials'], baseline['passed'], baseline['failed']),
                    (3, 2, 1),
                )
                self.assertAlmostEqual(baseline['pass_rate'], 0.666667)
                self.assertEqual(
                    [item['passed'] for item in baseline['trial_results']],
                    [True, True, False],
                )
                self.assertEqual(baseline['totals']['tokens'], 40500)
                self.assertEqual(baseline['totals']['elapsed_seconds'], 1680)
                self.assertAlmostEqual(baseline['totals']['cost'], 0.81)
                self.assertTrue(baseline['totals']['cost_complete'])
                self.assertEqual(baseline['totals']['missing_cost_trials'], [])
                self.assertAlmostEqual(baseline['cost_per_passed']['tokens'], 20250)
                self.assertAlmostEqual(baseline['cost_per_passed']['elapsed_seconds'], 840)
                self.assertAlmostEqual(baseline['cost_per_passed']['cost'], 0.405)
                self.assertIsNone(baseline['cost_per_passed']['reason'])
                self.assertEqual(baseline['spread']['tokens'], {'min': 12000, 'max': 15000})
                self.assertEqual(
                    baseline['spread']['elapsed_seconds'], {'min': 480, 'max': 690}
                )
                self.assertTrue(baseline['small_sample'])
                self.assertIn('3 trials', baseline['caveat'])

                self.assertEqual(
                    (candidate['trials'], candidate['passed'], candidate['failed']),
                    (3, 3, 0),
                )
                self.assertEqual(candidate['pass_rate'], 1.0)
                self.assertEqual(candidate['totals']['tokens'], 31500)
                self.assertEqual(candidate['totals']['elapsed_seconds'], 1230)
                self.assertAlmostEqual(candidate['totals']['cost'], 0.63)
                self.assertAlmostEqual(candidate['cost_per_passed']['tokens'], 10500)
                self.assertAlmostEqual(candidate['cost_per_passed']['elapsed_seconds'], 410)
                self.assertAlmostEqual(candidate['cost_per_passed']['cost'], 0.21)
                self.assertTrue(candidate['small_sample'])

    def test_zero_passes_and_missing_cost_are_null_not_zero(self):
        rows = [
            trial(1, passed=False),
            trial(2, passed=False),
        ]
        code, payload = run_cli('summarize', self.write_jsonl(rows))
        self.assertEqual(code, 0, payload)
        group = payload['groups'][0]
        self.assertEqual((group['trials'], group['passed'], group['failed']), (2, 0, 2))
        self.assertEqual(group['pass_rate'], 0.0)
        self.assertIsNone(group['cost_per_passed']['tokens'])
        self.assertIsNone(group['cost_per_passed']['elapsed_seconds'])
        self.assertIsNone(group['cost_per_passed']['cost'])
        self.assertEqual(group['cost_per_passed']['reason'], 'no_passed_trials')
        self.assertGreater(group['totals']['tokens'], 0)
        self.assertGreater(group['totals']['cost'], 0)

        partial = [trial(1), trial(2), trial(3)]
        del partial[2]['cost']
        code, payload = run_cli('summarize', self.write_jsonl(partial))
        self.assertEqual(code, 0, payload)
        group = payload['groups'][0]
        self.assertIsNone(group['totals']['cost'])
        self.assertFalse(group['totals']['cost_complete'])
        self.assertEqual(group['totals']['missing_cost_trials'], ['trial-3'])
        self.assertIsNone(group['cost_per_passed']['cost'])
        self.assertEqual(group['cost_per_passed']['reason'], 'cost_incomplete')
        self.assertAlmostEqual(group['cost_per_passed']['tokens'], 1000)
        self.assertAlmostEqual(group['cost_per_passed']['elapsed_seconds'], 60)

        untracked = [trial(1, cost=None), trial(2, cost=None)]
        code, payload = run_cli('summarize', self.write_jsonl(untracked))
        self.assertEqual(code, 0, payload)
        group = payload['groups'][0]
        self.assertIsNone(group['totals']['cost'])
        self.assertIsNone(group['totals']['cost_currency'])
        self.assertFalse(group['totals']['cost_complete'])
        self.assertEqual(
            group['totals']['missing_cost_trials'], ['trial-1', 'trial-2']
        )
        self.assertIsNone(group['cost_per_passed']['cost'])
        self.assertEqual(group['cost_per_passed']['reason'], 'cost_missing')

    def test_summarize_separates_groups_and_rejects_duplicates_and_bad_input(self):
        rows = [
            trial(1, condition='baseline'),
            trial(2, condition='baseline'),
            trial(3, condition='candidate', procedure_version='v2'),
        ]
        code, payload = run_cli('summarize', self.write_jsonl(rows))
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload['group_count'], 2)
        self.assertEqual(
            [(group['condition'], group['trials']) for group in payload['groups']],
            [('baseline', 2), ('candidate', 1)],
        )
        self.assertNotIn('totals', payload)

        different_set = [
            trial(1),
            trial(2, evaluation_set='saved-search-acceptance-v2'),
        ]
        code, payload = run_cli('summarize', self.write_jsonl(different_set))
        self.assertEqual(code, 0, payload)
        self.assertEqual(payload['group_count'], 2)

        duplicate = [trial(1), trial(1, passed=False)]
        code, payload = run_cli('summarize', self.write_jsonl(duplicate))
        self.assertEqual(code, 2, payload)
        self.assertEqual(payload['error'], 'invalid_input')
        self.assertTrue(any('duplicate trial_id' in p['message'] for p in payload['problems']))

        mixed_currencies = [
            trial(1),
            trial(2, cost={'amount': 0.2, 'currency': 'EUR'}),
        ]
        code, payload = run_cli('summarize', self.write_jsonl(mixed_currencies))
        self.assertEqual(code, 2, payload)
        self.assertTrue(any('mix currencies' in p['message'] for p in payload['problems']))

        missing_tokens = trial(1)
        del missing_tokens['tokens']
        code, payload = run_cli('summarize', self.write_jsonl([missing_tokens]))
        self.assertEqual(code, 2)
        self.assert_problem(payload, 'line 1.tokens')

        code, payload = run_cli('summarize', self.write_jsonl([trial(1, task='  ')]))
        self.assertEqual(code, 2)
        self.assert_problem(payload, 'line 1.task')

        code, payload = run_cli('summarize', self.write_jsonl([trial(1, passed='yes')]))
        self.assertEqual(code, 2)
        self.assert_problem(payload, 'line 1.passed')

        code, payload = run_cli('summarize', self.write_jsonl([trial(1, tokens=-1)]))
        self.assertEqual(code, 2)
        self.assert_problem(payload, 'line 1.tokens')

        code, payload = run_cli(
            'summarize', self.write_jsonl([trial(1, cost={'amount': 0.1})])
        )
        self.assertEqual(code, 2)
        self.assert_problem(payload, 'line 1.cost.currency')

        broken = self.tmp / 'broken.jsonl'
        broken.write_text(json.dumps(trial(1)) + '\n{\n', encoding='utf-8')
        code, payload = run_cli('summarize', broken)
        self.assertEqual(code, 2)
        self.assert_problem(payload, 'line 2')

        empty = self.tmp / 'empty.jsonl'
        empty.write_text('  \n\n', encoding='utf-8')
        code, payload = run_cli('summarize', empty)
        self.assertEqual(code, 1)
        self.assertEqual(payload['error'], 'insufficient_data')
        self.assert_problem(payload, 'file')

        code, payload = run_cli('summarize', self.tmp / 'missing.jsonl')
        self.assertEqual(code, 2)
        self.assert_problem(payload, 'file')

    def test_small_sample_caveat_stops_at_five_trials(self):
        code, payload = run_cli(
            'summarize', self.write_jsonl([trial(index) for index in range(1, 5)])
        )
        self.assertEqual(code, 0, payload)
        self.assertTrue(payload['groups'][0]['small_sample'])
        self.assertIn('4 trials', payload['groups'][0]['caveat'])

        code, payload = run_cli(
            'summarize', self.write_jsonl([trial(index) for index in range(1, 6)])
        )
        self.assertEqual(code, 0, payload)
        group = payload['groups'][0]
        self.assertFalse(group['small_sample'])
        self.assertIsNone(group['caveat'])
        self.assertEqual(group['trials'], 5)
        self.assertEqual(group['pass_rate'], 1.0)


if __name__ == '__main__':
    unittest.main()
