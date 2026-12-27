"""Exercise the structured handoff checks, aligned examples, and view CLI."""

import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'product-delivery'
SCRIPT = SKILL / 'scripts' / 'delivery.py'
ASSETS = SKILL / 'assets'
HANDOFF_STAGES = ('plan', 'design', 'implement', 'verify', 'release', 'observe')


def run_cli(*args):
    completed = subprocess.run(
        [sys.executable, str(SCRIPT)] + [str(arg) for arg in args],
        capture_output=True,
        text=True,
    )
    return completed.returncode, completed.stdout, completed.stderr


def run_json(*args):
    code, stdout, stderr = run_cli(*args)
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        raise AssertionError(
            'stdout is not JSON: %r (stderr %r)' % (stdout, stderr)
        )
    return code, payload


def load_asset(name):
    return json.loads((ASSETS / name).read_text(encoding='utf-8'))


def shape(value):
    if isinstance(value, dict):
        return {key: shape(value[key]) for key in sorted(value)}
    if isinstance(value, list):
        return [shape(item) for item in value]
    return type(value).__name__


def minimal():
    return copy.deepcopy(load_asset('handoff.minimal.json'))


def first_event(record, stage):
    matches = [item for item in record['handoffs'] if item['stage'] == stage]
    if not matches:
        raise AssertionError('no handoff event for stage %r' % stage)
    return matches[0]


class HandoffTest(unittest.TestCase):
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

    def check_handoff(self, record):
        return run_json('check', self.write_json(record), '--stage', 'handoff')

    def assert_problem(self, payload, expected_field):
        fields = [problem['field'] for problem in payload['problems']]
        self.assertIn(expected_field, fields, 'problems were %r' % fields)

    def test_minimal_examples_pass_handoff_stage_in_both_languages(self):
        english = load_asset('handoff.minimal.json')
        japanese = load_asset('handoff.minimal.ja.json')
        self.assertEqual(shape(english), shape(japanese))
        self.assertEqual(english['schema_version'], 1)
        self.assertEqual(japanese['schema_version'], 1)
        for record in (english, japanese):
            self.assertEqual(len(record['handoffs']), 1)
            event = record['handoffs'][0]
            self.assertEqual(event['stage'], 'implement')
            self.assertEqual(event['status'], 'done')
            self.assertIn('/goal', event['inputs'])
            self.assertIn('/result', event['outputs'])
        for name in ('handoff.minimal.json', 'handoff.minimal.ja.json'):
            with self.subTest(name=name):
                code, payload = run_json(
                    'check', ASSETS / name, '--stage', 'handoff'
                )
                self.assertEqual(code, 0, payload)
                self.assertTrue(payload['ok'])
                self.assertEqual(payload['stage'], 'handoff')
                self.assertEqual(payload['id'], 'T1')
                self.assertEqual(payload['handoff_count'], 1)
                self.assertEqual(payload['problems'], [])

    def test_full_examples_pass_every_stage_and_capture_the_walkthrough(self):
        for name in ('handoff.example.json', 'handoff.example.ja.json'):
            for stage in ('handoff', 'ready', 'released', 'observed'):
                with self.subTest(name=name, stage=stage):
                    code, payload = run_json(
                        'check', ASSETS / name, '--stage', stage
                    )
                    self.assertEqual(code, 0, payload)
                    self.assertTrue(payload['ok'])
                    self.assertEqual(payload['stage'], stage)
                    self.assertEqual(payload['problems'], [])
                    if stage == 'observed':
                        self.assertEqual(payload['result'], 'not_met')
                        self.assertFalse(payload['goal_met'])
                        self.assertEqual(payload['decision'], 'fix')
                        self.assertFalse(payload['stop_condition_met'])
        for name in ('handoff.example.json', 'handoff.example.ja.json'):
            with self.subTest(name=name):
                record = load_asset(name)
                self.assertEqual(record['schema_version'], 1)
                self.assertTrue(record['id'].strip())
                self.assertEqual(record['version'], '1.4.0')
                self.assertEqual(record['requirements_version'], 'req-1.4')
                self.assertEqual(record['acceptance'][0]['id'], 'AC1')
                review = record['review']
                self.assertEqual(review['depth'], 'H')
                self.assertTrue(review['independent'])
                self.assertEqual(review['conclusion'], 'pass')
                self.assertEqual(review['evidence'], 'review/ticket-18')
                approval = review['human_approval']
                self.assertTrue(approval['approved'])
                self.assertTrue(approval['approver'].strip())
                self.assertTrue(approval['evidence'].strip())
                authority = record['readiness']['authority']
                self.assertTrue(authority['approved_by'].strip())
                self.assertEqual(authority['evidence'], 'change/CHG-7')
                self.assertNotEqual(approval['approver'], authority['approved_by'])
                self.assertNotEqual(approval['evidence'], authority['evidence'])
                self.assertNotEqual(review['evidence'], authority['evidence'])
                observation = record['observation']
                self.assertEqual(observation['direction'], 'at_least')
                self.assertEqual(observation['target_value'], 70)
                self.assertEqual(observation['measured_value'], 34)
                self.assertEqual(observation['result'], 'not_met')
                self.assertEqual(observation['decision'], 'fix')
                self.assertEqual(observation['measured_at'], '2025-01-22')
                self.assertEqual(observation['evidence'], 'analytics/query-9')
                self.assertEqual(
                    observation['decision_evidence'], 'review/2025-01-23'
                )
                self.assertTrue(observation['decision_reason'].strip())

                handoffs = record['handoffs']
                self.assertGreaterEqual(len(handoffs), 6)
                ids = [item['id'] for item in handoffs]
                self.assertEqual(len(ids), len(set(ids)))
                stages = [item['stage'] for item in handoffs]
                self.assertEqual(set(stages), set(HANDOFF_STAGES))
                first_positions = [stages.index(stage) for stage in HANDOFF_STAGES]
                self.assertEqual(first_positions, sorted(first_positions))
                produced = set()
                for position, event in enumerate(handoffs):
                    self.assertIn(event['status'], ('done', 'pending', 'blocked'))
                    self.assertTrue(event['owner'].strip())
                    self.assertTrue(event['decision'].strip())
                    self.assertTrue(event['skills'])
                    self.assertIn('product-delivery', event['skills'])
                    for skill in event['skills']:
                        self.assertTrue(
                            (ROOT / skill / 'SKILL.md').is_file(),
                            'unknown skill %r' % skill,
                        )
                    self.assertIn('AC1', event['acceptance_ids'])
                    self.assertTrue(event['evidence'])
                    for reference in event['evidence']:
                        self.assertTrue(reference.strip())
                    self.assertIsInstance(event['inputs'], list)
                    self.assertIsInstance(event['outputs'], list)
                    for pointer in event['inputs'] + event['outputs']:
                        self.assertTrue(pointer.startswith('/'), pointer)
                    if event['status'] == 'done':
                        self.assertTrue(event['outputs'])
                    if position > 0:
                        self.assertTrue(
                            set(event['inputs']) <= produced,
                            'inputs %r were not produced by earlier events'
                            % event['inputs'],
                        )
                    produced.update(event['outputs'])
                    if 'next' in event:
                        self.assertTrue(event['next']['owner'].strip())
                        self.assertTrue(event['next']['action'].strip())
                        self.assertIn(event['next'].get('stage', event['stage']), HANDOFF_STAGES)

                all_pointers = set()
                for event in handoffs:
                    all_pointers.update(event['inputs'])
                    all_pointers.update(event['outputs'])
                self.assertIn('/required_checks', all_pointers)
                self.assertIn('/checks', all_pointers)
                self.assertIn('/required_checks', first_event(record, 'design')['outputs'])
                implement_done = [
                    item for item in handoffs
                    if item['stage'] == 'implement' and item['status'] == 'done'
                ]
                self.assertTrue(
                    any('/checks' in item['outputs'] for item in implement_done)
                )
                verify_event = first_event(record, 'verify')
                self.assertIn('/required_checks', verify_event['inputs'])
                self.assertIn('/checks', verify_event['inputs'])
                release_event = first_event(record, 'release')
                self.assertIn('/checks', release_event['inputs'])

                observe_index = stages.index('observe')
                observe_event = handoffs[observe_index]
                self.assertIn('/observation', observe_event['outputs'])
                self.assertEqual(observe_event['next']['stage'], 'implement')
                self.assertTrue(observe_event['next']['action'].strip())
                self.assertIn('analytics/query-9', observe_event['evidence'])
                self.assertIn('review/2025-01-23', observe_event['evidence'])
                pending_fix = handoffs[-1]
                self.assertEqual(pending_fix['stage'], 'implement')
                self.assertEqual(pending_fix['status'], 'pending')
                self.assertIn('/observation', pending_fix['inputs'])
                self.assertIn('analytics/query-9', pending_fix['evidence'])
                self.assertTrue(pending_fix['next']['owner'].strip())
                self.assertTrue(pending_fix['next']['action'].strip())
                self.assertGreater(handoffs.index(pending_fix), observe_index)

    def test_walkthrough_matches_existing_examples_and_release_records(self):
        pairs = (
            ('handoff.example.json', 'release.example.json', False),
            ('handoff.example.ja.json', 'release.example.ja.json', True),
        )
        for name, release_name, japanese in pairs:
            with self.subTest(name=name):
                record = load_asset(name)
                release_record = load_asset(release_name)
                self.assertEqual(record['feature'], release_record['feature'])
                self.assertEqual(record['goal'], release_record['goal'])
                self.assertEqual(record['acceptance'], release_record['acceptance'])
                self.assertEqual(record['version'], release_record['version'])
                self.assertEqual(
                    record['requirements_version'],
                    release_record['requirements_version'],
                )
                self.assertEqual(record['target'], release_record['target'])
                for key in (
                    'metric',
                    'direction',
                    'target_value',
                    'measured_value',
                    'unit',
                    'measured_at',
                    'evidence',
                    'result',
                    'stop_condition_met',
                    'decision',
                    'decision_evidence',
                ):
                    self.assertEqual(
                        record['observation'][key],
                        release_record['observation'][key],
                        key,
                    )
                self.assertEqual(
                    [item['id'] for item in record['required_checks']],
                    [item['id'] for item in release_record['required_checks']],
                )
                self.assertEqual(
                    [item['id'] for item in record['checks']],
                    [item['id'] for item in release_record['checks']],
                )
                self.assertEqual(record['review']['depth'], 'H')
                self.assertEqual(release_record['review']['depth'], 'M')
                self.assertEqual(
                    record['release']['smoke']['evidence'], 'smoke/run-55'
                )

                raw = json.dumps(record, ensure_ascii=False)
                for token in (
                    'saved_search_restore',
                    'CHG-7',
                    'review/ticket-18',
                    'ci/run-1042/unit',
                    'ci/run-1042/browser-flow',
                    'smoke/run-55',
                    'analytics/query-9',
                    'review/2025-01-23',
                    'deploy/log-55',
                    'approval/ticket-18-human',
                ):
                    self.assertIn(token, raw)
                for token in ('saved_search_shared', 'CHG-31', 'run-2041'):
                    self.assertNotIn(token, raw)

                non_goals = ' '.join(record['scope']['non_goals']).lower()
                design_text = json.dumps(record['design'], ensure_ascii=False).lower()
                risk_text = json.dumps(record['risks'], ensure_ascii=False).lower()
                recovery = record['readiness']['recovery']
                stop = record['readiness']['stop']
                if japanese:
                    for token in ('共有', 'アカウント間', 'スナップショット'):
                        self.assertIn(token, non_goals)
                    for token in ('埋め戻し', '正規化', '所有者だけ'):
                        self.assertIn(token, design_text)
                    self.assertIn('埋め戻し', risk_text)
                    self.assertIn('所有者', risk_text)
                else:
                    for token in (
                        'sharing saved searches',
                        'cross-account sync',
                        'saved result snapshots',
                    ):
                        self.assertIn(token, non_goals)
                    for token in ('backfill', 'normalized filter', 'owner'):
                        self.assertIn(token, design_text)
                    self.assertIn('backfill', risk_text)
                    self.assertIn('owner', risk_text)
                self.assertIn('saved_search_restore', recovery)
                self.assertIn('1.3.2', recovery)
                self.assertIn('saved_search_restore', stop)
                self.assertIn('CHG-7', json.dumps(
                    record['readiness']['authority'], ensure_ascii=False
                ))

                risks = record['risks']
                self.assertGreaterEqual(len(risks), 2)
                for risk in risks:
                    self.assertTrue(risk['id'].strip())
                    self.assertTrue(risk['risk'].strip())
                    self.assertTrue(risk['owner'].strip())
                    self.assertTrue(risk['mitigation'].strip())

                check_ids = [item['id'] for item in record['checks']]
                referenced = []
                commands = record['verification']['commands']
                self.assertTrue(commands)
                for command in commands:
                    self.assertTrue(command['command'].strip())
                    self.assertTrue(command['scope'].strip())
                    self.assertTrue(command['check_ids'])
                    self.assertNotIn('status', command)
                    self.assertNotIn('evidence', command)
                    for check_id in command['check_ids']:
                        self.assertIn(check_id, check_ids)
                    referenced.extend(command['check_ids'])
                self.assertEqual(set(referenced), set(check_ids))
                self.assertEqual(record['verification']['unresolved_risks'], [])

                rollout = record['rollout']
                self.assertEqual(len(rollout['stages']), 3)
                exposures = ' '.join(
                    stage['exposure'] for stage in rollout['stages']
                )
                for amount in ('5%', '50%', '100%'):
                    self.assertIn(amount, exposures)
                for stage in rollout['stages']:
                    self.assertTrue(stage['duration'].strip())
                    self.assertTrue(stage['entry_criteria'].strip())
                    self.assertTrue(stage['decision_owner'].strip())
                thresholds = ' '.join(rollout['stop_thresholds'])
                self.assertIn('2%', thresholds)
                self.assertIn('0.5%', thresholds)
                self.assertTrue(rollout['communication'].strip())
                self.assertTrue(rollout['monitoring'].strip())

                verify_event = first_event(record, 'verify')
                self.assertIn('review/ticket-18', verify_event['evidence'])
                self.assertIn('approval/ticket-18-human', verify_event['evidence'])
                release_event = first_event(record, 'release')
                for token in ('change/CHG-7', 'deploy/log-55', 'smoke/run-55'):
                    self.assertIn(token, release_event['evidence'])
                self.assertTrue(release_event['decision'].strip())
                self.assertTrue(first_event(record, 'plan')['evidence'])
                self.assertTrue(first_event(record, 'design')['evidence'])

    def test_full_examples_share_structure_and_enums(self):
        english = load_asset('handoff.example.json')
        japanese = load_asset('handoff.example.ja.json')
        self.assertEqual(shape(english), shape(japanese))
        for key in (
            'schema_version',
            'id',
            'version',
            'requirements_version',
        ):
            self.assertEqual(english[key], japanese[key])
        self.assertEqual(
            [item['id'] for item in english['acceptance']],
            [item['id'] for item in japanese['acceptance']],
        )
        self.assertEqual(
            [item['id'] for item in english['required_checks']],
            [item['id'] for item in japanese['required_checks']],
        )
        for left, right in zip(english['checks'], japanese['checks']):
            for key in ('id', 'status', 'target', 'evidence', 'version'):
                self.assertEqual(left[key], right[key])
        for key in ('depth', 'independent', 'conclusion', 'evidence'):
            self.assertEqual(english['review'][key], japanese['review'][key])
        self.assertEqual(
            english['review']['human_approval']['approved'],
            japanese['review']['human_approval']['approved'],
        )
        self.assertEqual(
            english['review']['human_approval']['evidence'],
            japanese['review']['human_approval']['evidence'],
        )
        for key in (
            'direction',
            'target_value',
            'measured_value',
            'result',
            'stop_condition_met',
            'decision',
            'evidence',
            'decision_evidence',
            'measured_at',
        ):
            self.assertEqual(english['observation'][key], japanese['observation'][key])
        self.assertEqual(
            [cmd['check_ids'] for cmd in english['verification']['commands']],
            [cmd['check_ids'] for cmd in japanese['verification']['commands']],
        )
        self.assertEqual(
            [item['id'] for item in english['handoffs']],
            [item['id'] for item in japanese['handoffs']],
        )
        self.assertEqual(
            [item['stage'] for item in english['handoffs']],
            [item['stage'] for item in japanese['handoffs']],
        )
        self.assertEqual(
            [item['status'] for item in english['handoffs']],
            [item['status'] for item in japanese['handoffs']],
        )
        for left, right in zip(english['handoffs'], japanese['handoffs']):
            self.assertEqual(left['skills'], right['skills'])
            self.assertEqual(left['inputs'], right['inputs'])
            self.assertEqual(left['outputs'], right['outputs'])
            self.assertEqual(left['acceptance_ids'], right['acceptance_ids'])
            self.assertEqual(left['evidence'], right['evidence'])
            self.assertEqual(left['next']['stage'], right['next']['stage'])

    def test_single_stage_pending_blocked_and_revisit_handoffs(self):
        record = minimal()
        record['handoffs'].append(
            {
                'id': 'h2',
                'stage': 'verify',
                'owner': 'Reviewer',
                'status': 'pending',
                'inputs': [],
                'outputs': [],
            }
        )
        record['handoffs'].append(
            {
                'id': 'h3',
                'stage': 'release',
                'owner': 'Release manager',
                'status': 'blocked',
                'inputs': ['/result'],
                'outputs': [],
                'next': {'owner': 'Editor', 'action': 'Fix the blocking issue.'},
            }
        )
        code, payload = self.check_handoff(record)
        self.assertEqual(code, 0, payload)

        revisit = minimal()
        revisit['handoffs'].append(
            {
                'id': 'h2-revisit',
                'stage': 'implement',
                'owner': 'Editor',
                'status': 'pending',
                'inputs': ['/result'],
                'outputs': [],
            }
        )
        code, payload = self.check_handoff(revisit)
        self.assertEqual(code, 0, payload)

        record = minimal()
        record['handoffs'][0]['outputs'] = []
        code, payload = self.check_handoff(record)
        self.assertEqual(code, 1, payload)
        self.assert_problem(payload, 'handoffs[0].outputs')

        record = minimal()
        record['handoffs'].append(copy.deepcopy(record['handoffs'][0]))
        code, payload = self.check_handoff(record)
        self.assertEqual(code, 1, payload)
        self.assert_problem(payload, 'handoffs[1].id')
        self.assertTrue(
            any('duplicate handoff id' in item['message'] for item in payload['problems'])
        )

        record = minimal()
        del record['handoffs'][0]['inputs']
        code, payload = self.check_handoff(record)
        self.assertEqual(code, 1, payload)
        self.assert_problem(payload, 'handoffs[0].inputs')

        record = minimal()
        record['handoffs'][0]['outputs'] = '/result'
        code, payload = self.check_handoff(record)
        self.assertEqual(code, 2, payload)
        self.assertEqual(payload['error'], 'invalid_input')
        self.assert_problem(payload, 'handoffs[0].outputs')

    def test_local_json_pointers_resolve_and_reject_broken_or_remote(self):
        record = minimal()
        record['a/b'] = {'c~d': {'items': ['first', 'second']}}
        record['handoffs'][0]['inputs'] = ['/goal', '/a~1b/c~0d/items/1']
        record['handoffs'][0]['outputs'] = ['/result/change', '/a~1b/c~0d']
        code, payload = self.check_handoff(record)
        self.assertEqual(code, 0, payload)

        cases = []
        record = minimal()
        record['handoffs'][0]['outputs'] = ['/result/missing']
        cases.append(('missing target', record, 1, 'handoffs[0].outputs[0]'))
        record = minimal()
        record['handoffs'][0]['outputs'] = ['/goal/child']
        cases.append(('wrong type traversal', record, 1, 'handoffs[0].outputs[0]'))
        record = minimal()
        record['empty_fact'] = None
        record['handoffs'][0]['outputs'] = ['/empty_fact']
        cases.append(('null target', record, 1, 'handoffs[0].outputs[0]'))
        record = minimal()
        record['acceptance'] = [{'id': 'AC1', 'criterion': 'Criterion.'}]
        record['handoffs'][0]['outputs'] = ['/acceptance/9']
        cases.append(('array out of range', record, 1, 'handoffs[0].outputs[0]'))
        record = minimal()
        record['acceptance'] = [{'id': 'AC1', 'criterion': 'Criterion.'}]
        record['handoffs'][0]['outputs'] = ['/acceptance/00']
        cases.append(('leading zero index', record, 1, 'handoffs[0].outputs[0]'))
        record = minimal()
        record['handoffs'][0]['outputs'] = ['/goal~2x']
        cases.append(('invalid escape', record, 2, 'handoffs[0].outputs[0]'))
        record = minimal()
        record['handoffs'][0]['outputs'] = ['/goal~']
        cases.append(('trailing escape', record, 2, 'handoffs[0].outputs[0]'))
        record = minimal()
        record['handoffs'][0]['inputs'] = ['https://example.com/goal']
        cases.append(('remote URL', record, 2, 'handoffs[0].inputs[0]'))
        record = minimal()
        record['handoffs'][0]['inputs'] = ['#/goal']
        cases.append(('fragment pointer', record, 2, 'handoffs[0].inputs[0]'))
        record = minimal()
        record['handoffs'][0]['inputs'] = ['goal']
        cases.append(('relative pointer', record, 2, 'handoffs[0].inputs[0]'))
        record = minimal()
        record['handoffs'][0]['inputs'] = ['']
        cases.append(('empty pointer', record, 2, 'handoffs[0].inputs[0]'))
        record = minimal()
        record['handoffs'][0]['inputs'] = [5]
        cases.append(('non-string pointer', record, 2, 'handoffs[0].inputs[0]'))
        for label, data, expected_code, field in cases:
            with self.subTest(case=label):
                code, payload = self.check_handoff(data)
                self.assertEqual(code, expected_code, payload)
                self.assert_problem(payload, field)

    def test_required_identity_handoffs_enum_and_types(self):
        cases = []
        record = minimal()
        del record['schema_version']
        cases.append(('missing schema version', record, 1, 'schema_version'))
        record = minimal()
        record['schema_version'] = '1'
        cases.append(('string schema version', record, 2, 'schema_version'))
        record = minimal()
        record['schema_version'] = True
        cases.append(('bool schema version', record, 2, 'schema_version'))
        record = minimal()
        record['schema_version'] = 2
        cases.append(('unknown schema version', record, 2, 'schema_version'))
        record = minimal()
        del record['id']
        cases.append(('missing id', record, 1, 'id'))
        record = minimal()
        record['id'] = ' '
        cases.append(('blank id', record, 1, 'id'))
        record = minimal()
        record['id'] = 7
        cases.append(('non-string id', record, 2, 'id'))
        record = minimal()
        record['feature'] = ''
        cases.append(('blank feature', record, 1, 'feature'))
        record = minimal()
        record['goal'] = ''
        cases.append(('blank goal', record, 1, 'goal'))
        record = minimal()
        del record['handoffs']
        cases.append(('missing handoffs', record, 1, 'handoffs'))
        record = minimal()
        record['handoffs'] = []
        cases.append(('empty handoffs', record, 1, 'handoffs'))
        record = minimal()
        record['handoffs'] = {}
        cases.append(('object handoffs', record, 2, 'handoffs'))
        record = minimal()
        record['handoffs'] = ['h1']
        cases.append(('scalar handoff', record, 2, 'handoffs[0]'))
        record = minimal()
        del record['handoffs'][0]['id']
        cases.append(('missing handoff id', record, 1, 'handoffs[0].id'))
        record = minimal()
        record['handoffs'][0]['owner'] = ' '
        cases.append(('blank owner', record, 1, 'handoffs[0].owner'))
        record = minimal()
        record['handoffs'][0]['owner'] = 3
        cases.append(('non-string owner', record, 2, 'handoffs[0].owner'))
        record = minimal()
        del record['handoffs'][0]['stage']
        cases.append(('missing stage', record, 1, 'handoffs[0].stage'))
        record = minimal()
        record['handoffs'][0]['stage'] = 'deploy'
        cases.append(('unknown stage', record, 2, 'handoffs[0].stage'))
        record = minimal()
        del record['handoffs'][0]['status']
        cases.append(('missing status', record, 1, 'handoffs[0].status'))
        record = minimal()
        record['handoffs'][0]['status'] = 'finished'
        cases.append(('unknown status', record, 2, 'handoffs[0].status'))
        record = minimal()
        record['handoffs'][0]['status'] = 1
        cases.append(('non-string status', record, 2, 'handoffs[0].status'))
        record = minimal()
        record['handoffs'][0]['skills'] = 'product-delivery'
        cases.append(('non-list skills', record, 2, 'handoffs[0].skills'))
        for label, data, expected_code, field in cases:
            with self.subTest(case=label):
                code, payload = self.check_handoff(data)
                self.assertEqual(code, expected_code, payload)
                self.assert_problem(payload, field)
                if expected_code == 2:
                    self.assertEqual(payload['error'], 'invalid_input')

    def test_optional_fields_and_acceptance_ids(self):
        record = minimal()
        record['acceptance'] = [
            {'id': 'AC1', 'criterion': 'The title is fixed.'},
            {'id': 'AC2', 'criterion': 'No unrelated label changes.'},
        ]
        record['handoffs'][0].update(
            {
                'acceptance_ids': ['AC1', 'AC2'],
                'decision': 'Fix the title only.',
                'skills': ['product-delivery'],
                'evidence': ['pr/7'],
                'next': {'owner': 'Reviewer', 'action': 'Check the result.'},
            }
        )
        code, payload = self.check_handoff(record)
        self.assertEqual(code, 0, payload)

        record['handoffs'][0]['next']['stage'] = 'verify'
        record['handoffs'][0]['skills'] = []
        record['handoffs'][0]['evidence'] = []
        code, payload = self.check_handoff(record)
        self.assertEqual(code, 0, payload)

        cases = []
        record = minimal()
        record['acceptance'] = [{'id': 'AC1', 'criterion': 'The title is fixed.'}]
        record['handoffs'][0]['acceptance_ids'] = ['AC2']
        cases.append(('unknown acceptance id', record, 1, 'handoffs[0].acceptance_ids[0]'))
        record = minimal()
        record['acceptance'] = [{'id': 'AC1', 'criterion': 'The title is fixed.'}]
        record['handoffs'][0]['acceptance_ids'] = ['AC1', 'AC1']
        cases.append(('duplicate acceptance id', record, 1, 'handoffs[0].acceptance_ids[1]'))
        record = minimal()
        record['handoffs'][0]['acceptance_ids'] = ['AC1']
        cases.append(('acceptance ids without acceptance', record, 1, 'handoffs[0].acceptance_ids[0]'))
        record = minimal()
        record['handoffs'][0]['acceptance_ids'] = 'AC1'
        cases.append(('non-list acceptance ids', record, 2, 'handoffs[0].acceptance_ids'))
        record = minimal()
        record['handoffs'][0]['acceptance_ids'] = [1]
        cases.append(('non-string acceptance id', record, 2, 'handoffs[0].acceptance_ids[0]'))
        record = minimal()
        record['handoffs'][0]['decision'] = 3
        cases.append(('non-string decision', record, 2, 'handoffs[0].decision'))
        record = minimal()
        record['handoffs'][0]['decision'] = ' '
        cases.append(('blank decision', record, 1, 'handoffs[0].decision'))
        record = minimal()
        record['handoffs'][0]['skills'] = ['']
        cases.append(('blank skill', record, 2, 'handoffs[0].skills[0]'))
        record = minimal()
        record['handoffs'][0]['evidence'] = [1]
        cases.append(('non-string evidence', record, 2, 'handoffs[0].evidence[0]'))
        record = minimal()
        record['handoffs'][0]['next'] = 'Reviewer'
        cases.append(('non-object next', record, 2, 'handoffs[0].next'))
        record = minimal()
        record['handoffs'][0]['next'] = {'owner': 'Reviewer'}
        cases.append(('next missing action', record, 1, 'handoffs[0].next.action'))
        record = minimal()
        record['handoffs'][0]['next'] = {'owner': ' ', 'action': 'Check.'}
        cases.append(('blank next owner', record, 1, 'handoffs[0].next.owner'))
        record = minimal()
        record['handoffs'][0]['next'] = {
            'owner': 'Reviewer',
            'action': 'Check.',
            'stage': 'deploy',
        }
        cases.append(('unknown next stage', record, 2, 'handoffs[0].next.stage'))
        record = minimal()
        record['acceptance'] = ['AC1']
        cases.append(('malformed acceptance entry', record, 2, 'acceptance[0]'))
        record = minimal()
        record['acceptance'] = [{'id': 'AC1'}]
        cases.append(('acceptance missing criterion', record, 1, 'acceptance[0].criterion'))
        record = minimal()
        record['acceptance'] = [
            {'id': 'AC1', 'criterion': 'One.'},
            {'id': 'AC1', 'criterion': 'Two.'},
        ]
        cases.append(('duplicate acceptance id', record, 1, 'acceptance[1].id'))
        for label, data, expected_code, field in cases:
            with self.subTest(case=label):
                code, payload = self.check_handoff(data)
                self.assertEqual(code, expected_code, payload)
                if expected_code == 1:
                    self.assertEqual(payload['error'], 'insufficient_conditions')
                else:
                    self.assertEqual(payload['error'], 'invalid_input')
                self.assert_problem(payload, field)

    def test_new_format_release_stages_validate_handoffs_and_keep_legacy(self):
        for name in ('release.example.json', 'release.example.ja.json'):
            for stage in ('ready', 'released', 'observed'):
                with self.subTest(name=name, stage=stage):
                    code, payload = run_json(
                        'check', ASSETS / name, '--stage', stage
                    )
                    self.assertEqual(code, 0, payload)
            with self.subTest(name=name, stage='handoff'):
                code, payload = run_json(
                    'check', ASSETS / name, '--stage', 'handoff'
                )
                self.assertEqual(code, 1, payload)
                for field in ('schema_version', 'id', 'handoffs'):
                    self.assert_problem(payload, field)

        broken = load_asset('handoff.example.json')
        broken['handoffs'][0]['inputs'][0] = '/missing/goal'
        for stage in ('ready', 'released', 'observed'):
            with self.subTest(broken_pointer_stage=stage):
                code, payload = run_json(
                    'check', self.write_json(broken), '--stage', stage
                )
                self.assertEqual(code, 1, payload)
                self.assert_problem(payload, 'handoffs[0].inputs[0]')

        record = load_asset('handoff.example.json')
        record['handoffs'][0]['stage'] = 'deploy'
        code, payload = run_json(
            'check', self.write_json(record), '--stage', 'ready'
        )
        self.assertEqual(code, 2, payload)
        self.assertEqual(payload['error'], 'invalid_input')
        self.assert_problem(payload, 'handoffs[0].stage')

        record = load_asset('handoff.example.json')
        record['schema_version'] = 2
        code, payload = run_json(
            'check', self.write_json(record), '--stage', 'released'
        )
        self.assertEqual(code, 2, payload)
        self.assert_problem(payload, 'schema_version')

        record = load_asset('release.example.json')
        record['schema_version'] = 1
        record['id'] = 'legacy-upgraded'
        record['handoffs'] = [
            {
                'id': 'h1',
                'stage': 'release',
                'owner': 'Release manager',
                'status': 'done',
                'inputs': [],
                'outputs': ['/release'],
            }
        ]
        code, payload = run_json(
            'check', self.write_json(record), '--stage', 'ready'
        )
        self.assertEqual(code, 0, payload)

        record = load_asset('handoff.minimal.json')
        for stage in ('ready', 'released', 'observed'):
            with self.subTest(minimal_stage=stage):
                code, payload = run_json(
                    'check', self.write_json(record), '--stage', stage
                )
                self.assertEqual(code, 1, payload)
                for field in ('version', 'requirements_version', 'target'):
                    self.assert_problem(payload, field)

        record = load_asset('handoff.example.json')
        del record['readiness']['authority']
        code, payload = run_json(
            'check', self.write_json(record), '--stage', 'ready'
        )
        self.assertEqual(code, 1, payload)
        self.assert_problem(payload, 'readiness.authority')

    def test_help_and_argument_errors_keep_existing_json_channel(self):
        code, payload = run_json('--help')
        self.assertEqual(code, 0)
        self.assertTrue(payload['ok'])
        self.assertIn('check', payload['usage'])
        self.assertIn('view', payload['usage'])
        self.assertIn('handoff', payload['usage'])
        for args in (
            ('check', ASSETS / 'handoff.minimal.json'),
            ('check', ASSETS / 'handoff.minimal.json', '--stage', 'deploy'),
            ('check', ASSETS / 'handoff.minimal.json', '--stage'),
        ):
            with self.subTest(args=args):
                code, payload = run_json(*args)
                self.assertEqual(code, 2)
                self.assertEqual(payload['error'], 'invalid_input')
                self.assert_problem(payload, 'arguments')

    def test_view_validation_errors_go_to_stderr_without_stdout(self):
        record = minimal()
        record['handoffs'][0]['outputs'] = ['/missing']
        path = self.write_json(record)
        for args in (
            ('view', path),
            ('view', path, '--format', 'html', '--lang', 'ja'),
        ):
            with self.subTest(args=args):
                code, stdout, stderr = run_cli(*args)
                self.assertEqual(code, 1)
                self.assertEqual(stdout, '')
                payload = json.loads(stderr)
                self.assertEqual(payload['error'], 'insufficient_conditions')
                self.assertEqual(payload['stage'], 'handoff')
                self.assert_problem(payload, 'handoffs[0].outputs[0]')

        bad = self.tmp / 'bad.json'
        bad.write_text('{', encoding='utf-8')
        code, stdout, stderr = run_cli('view', bad)
        self.assertEqual(code, 2)
        self.assertEqual(stdout, '')
        self.assertEqual(json.loads(stderr)['error'], 'invalid_input')

        code, stdout, stderr = run_cli('view', ASSETS / 'release.example.json')
        self.assertEqual(code, 1)
        self.assertEqual(stdout, '')
        payload = json.loads(stderr)
        self.assertEqual(payload['stage'], 'handoff')
        for field in ('schema_version', 'id', 'handoffs'):
            self.assert_problem(payload, field)

        for args in (
            ('view', self.tmp / 'missing.json'),
            ('view', ASSETS / 'handoff.minimal.json', '--format', 'pdf'),
            ('view', ASSETS / 'handoff.minimal.json', '--lang', 'fr'),
            ('view',),
            ('view', ASSETS / 'handoff.minimal.json', '--format'),
            ('view', ASSETS / 'handoff.minimal.json', '--unknown'),
            ('view', ASSETS / 'handoff.minimal.json', 'extra'),
        ):
            with self.subTest(args=args):
                code, stdout, stderr = run_cli(*args)
                self.assertEqual(code, 2)
                self.assertEqual(stdout, '')
                payload = json.loads(stderr)
                self.assertEqual(payload['error'], 'invalid_input')
                self.assert_problem(
                    payload,
                    'file' if 'missing.json' in str(args) else 'arguments',
                )

    def test_view_missing_renderer_error_with_temp_cli_copy(self):
        scripts = self.tmp / 'missing-renderer-scripts'
        scripts.mkdir()
        cli = scripts / 'delivery.py'
        shutil.copyfile(SCRIPT, cli)
        completed = subprocess.run(
            [
                sys.executable,
                str(cli),
                'view',
                str(ASSETS / 'handoff.minimal.json'),
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(completed.stdout, '')
        payload = json.loads(completed.stderr)
        self.assertEqual(payload['error'], 'render_unavailable')
        self.assert_problem(payload, 'view')

    def test_view_cli_wiring_with_temporary_renderer(self):
        scripts = self.tmp / 'scripts'
        scripts.mkdir()
        cli = scripts / 'delivery.py'
        shutil.copyfile(SCRIPT, cli)
        renderer = scripts / 'delivery_view.py'
        renderer.write_text(
            "def render(record, fmt, lang):\n"
            "    return 'RENDER|%s|%s|%s\\n' % (fmt, lang, record['id'])\n",
            encoding='utf-8',
        )
        source = ASSETS / 'handoff.minimal.json'
        before = source.read_bytes()

        def run_temp_cli(*args):
            completed = subprocess.run(
                [sys.executable, str(cli)] + [str(arg) for arg in args],
                capture_output=True,
                text=True,
            )
            return completed.returncode, completed.stdout, completed.stderr

        code, stdout, stderr = run_temp_cli('view', source)
        self.assertEqual((code, stdout, stderr), (0, 'RENDER|markdown|en|T1\n', ''))
        for fmt in ('html', 'markdown'):
            for lang in ('ja', 'en'):
                with self.subTest(fmt=fmt, lang=lang):
                    code, stdout, stderr = run_temp_cli(
                        'view', source, '--format', fmt, '--lang', lang
                    )
                    self.assertEqual(
                        (code, stdout, stderr),
                        (0, 'RENDER|%s|%s|T1\n' % (fmt, lang), ''),
                    )
        code, stdout, stderr = run_temp_cli(
            'view', source, '--format=html', '--lang=ja'
        )
        self.assertEqual((code, stdout, stderr), (0, 'RENDER|html|ja|T1\n', ''))

        broken = self.write_json({'schema_version': 1})
        code, stdout, stderr = run_temp_cli('view', broken)
        self.assertEqual(code, 1)
        self.assertEqual(stdout, '')
        self.assertEqual(json.loads(stderr)['stage'], 'handoff')

        renderer.write_text(
            "def render(record, fmt, lang):\n"
            "    raise RuntimeError('boom')\n",
            encoding='utf-8',
        )
        code, stdout, stderr = run_temp_cli('view', source)
        self.assertEqual(code, 2)
        self.assertEqual(stdout, '')
        self.assertEqual(json.loads(stderr)['error'], 'render_failed')

        renderer.write_text(
            "def render(record, fmt, lang):\n"
            "    return 42\n",
            encoding='utf-8',
        )
        code, stdout, stderr = run_temp_cli('view', source)
        self.assertEqual(code, 2)
        self.assertEqual(stdout, '')
        self.assertEqual(json.loads(stderr)['error'], 'render_failed')

        self.assertEqual(source.read_bytes(), before)
        self.assertEqual(
            sorted(
                item.name
                for item in scripts.iterdir()
                if item.name != '__pycache__'
            ),
            ['delivery.py', 'delivery_view.py'],
        )

    def test_view_cli_integration(self):
        source = ASSETS / 'handoff.minimal.json'
        before_bytes = source.read_bytes()
        before_mtime = source.stat().st_mtime_ns
        for fmt in ('markdown', 'html'):
            for lang in ('ja', 'en'):
                with self.subTest(fmt=fmt, lang=lang):
                    code, stdout, stderr = run_cli(
                        'view', source, '--format', fmt, '--lang', lang
                    )
                    self.assertEqual(code, 0, stderr)
                    self.assertEqual(stderr, '')
                    self.assertTrue(stdout.strip())
        code, default_out, default_err = run_cli('view', source)
        code_explicit, explicit_out, explicit_err = run_cli(
            'view', source, '--format', 'markdown', '--lang', 'en'
        )
        self.assertEqual((code, code_explicit), (0, 0), (default_err, explicit_err))
        self.assertEqual(default_out, explicit_out)

        for name in ('handoff.example.json', 'handoff.example.ja.json'):
            for fmt in ('markdown', 'html'):
                with self.subTest(name=name, fmt=fmt):
                    path = ASSETS / name
                    before = path.read_bytes()
                    code, stdout, stderr = run_cli(
                        'view', path, '--format', fmt, '--lang', 'en'
                    )
                    self.assertEqual(code, 0, stderr)
                    self.assertTrue(stdout.strip())
                    self.assertEqual(path.read_bytes(), before)

        record = load_asset('handoff.example.json')
        record['observation']['result'] = 'met'
        path = self.write_json(record)
        code, stdout, stderr = run_cli('view', path, '--format', 'markdown')
        self.assertEqual(code, 0, stderr)
        self.assertTrue(stdout.strip())

        self.assertEqual(source.read_bytes(), before_bytes)
        self.assertEqual(source.stat().st_mtime_ns, before_mtime)
        self.assertEqual(
            sorted(item.name for item in self.tmp.iterdir()),
            ['record-1.json'],
        )


if __name__ == '__main__':
    unittest.main()
