"""Exercise the optional routing assistant with local fixtures."""

from datetime import date
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'model-routing/scripts'))
import assist
import route_eval


def config():
    return {
        'roles': {'review': 'Find defects.', 'build': 'Write code.'},
        'assist': {'enabled': True, 'threshold': 0.9, 'delegate_when': ['Review', 'Big project']},
        'effort_adjust': [{'when': 'Hard', 'delta': 1}, {'when': 'Easy', 'delta': -1}],
        'signals': {'test': ['429', 'rate limit']},
    }


def shadow_config():
    cfg = config()
    cfg['assist'].update(enabled=False, mode='shadow')
    return cfg


def answers(role='review', confidence=0.9):
    return {'answers': {
        'role': {'choice': role, 'confidence': confidence},
        'effort_0': {'noul': 0.1, 'confidence': 0.9}, 'effort_1': {'noul': 1, 'confidence': 1},
        'delegate_0': {'noul': 0.65, 'confidence': 0.65}, 'delegate_1': {'noul': 1, 'confidence': 1},
    }}


class Assist(unittest.TestCase):
    @patch.object(assist, 'ask')
    def test_one_request_in_config_order(self, ask):
        ask.return_value = answers()
        result = assist.suggest(config(), 'task')
        ask.assert_called_once()
        payload = ask.call_args.args[0]
        self.assertEqual(payload['input'], 'task')
        self.assertNotIn('signals', json.dumps(payload))
        questions = payload['questions']
        self.assertEqual(len(questions), 5)
        self.assertIn('review, build', questions['role']['instructions'])
        self.assertEqual(questions['role']['criteria']['review'], 'Find defects.')
        self.assertIn('other', questions['role']['criteria'])
        self.assertEqual(questions['effort_1'], {'type': 'noul', 'instructions': 'Easy'})
        self.assertEqual(questions['delegate_0'], {'type': 'noul', 'instructions': 'Review'})
        self.assertEqual(result, {'decided_by': 'decision', 'role': 'review', 'p': 0.9,
                                  'effort_delta': -1, 'delegate': True})

    @patch.object(assist, 'ask')
    def test_first_effort_match_and_uncertain_conditions(self, ask):
        ask.return_value = answers()
        values = ask.return_value['answers']
        values['effort_0'] = {'noul': 1, 'confidence': 1}
        self.assertEqual(assist.suggest(config(), 'task')['effort_delta'], 1)
        values['effort_0'] = {'noul': 0.6, 'confidence': 0.6}
        values['delegate_1'] = {'noul': 0, 'confidence': 1}
        result = assist.suggest(config(), 'task')
        self.assertIsNone(result['effort_delta'])
        self.assertIsNone(result['delegate'])
        for key in ('effort_0', 'effort_1', 'delegate_0'):
            values[key] = {'noul': 0, 'confidence': 1}
        result = assist.suggest(config(), 'task')
        self.assertEqual(result['effort_delta'], 0)
        self.assertFalse(result['delegate'])

    @patch.object(assist, 'ask')
    def test_disabled_missing_or_uncertain_answers_use_agent(self, ask):
        self.assertEqual(assist.suggest({'assist': {'enabled': False}}, 'task')['decided_by'], 'agent')
        ask.assert_not_called()
        for result in [answers('other'), answers('wrong'), answers(confidence=0.899),
                       {'status': 'unavailable', 'reason': 'missing_key'}]:
            ask.return_value = result
            self.assertEqual(assist.suggest(config(), 'task')['decided_by'], 'agent')

    @patch.object(assist, 'ask')
    def test_only_unmatched_failures_reach_decision(self, ask):
        self.assertEqual(assist.suggest(config(), 'Rate Limit!', 'test')['reason'], 'signal')
        self.assertEqual(assist.suggest(config(), '429', 'test')['reason'], 'signal')
        self.assertEqual(assist.suggest(config(), 'error', 'unknown')['decided_by'], 'agent')
        ask.assert_not_called()
        ask.return_value = {'answers': {'failure': {'choice': 'auth', 'confidence': 0.95}}}
        self.assertEqual(assist.suggest(config(), 'Please log in', 'test')['failure'], 'auth')
        self.assertEqual(set(ask.call_args.args[0]['questions']['failure']['criteria']),
                         {'auth', 'quota', 'rate', 'other'})
        ask.return_value['answers']['failure']['confidence'] = 0.6
        self.assertEqual(assist.suggest(config(), 'error', 'test')['decided_by'], 'agent')


class ShadowCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.log = self.directory / 'private/shadow.jsonl'
        patcher = patch.dict(os.environ, MODEL_ROUTING_SHADOW=str(self.log))
        patcher.start()
        self.addCleanup(patcher.stop)

    def rows(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()]


class Shadow(ShadowCase):
    @patch.object(assist, 'ask')
    def test_decision_answers_are_recorded_and_the_role_stays_with_the_agent(self, ask):
        ask.return_value = answers()
        ask.return_value['answers']['role']['echo'] = 'private-echo'
        result = assist.suggest(shadow_config(), ' Review the parser diff.\n')
        self.assertEqual(set(result), {'decided_by', 'reason', 'assist', 'record'})
        self.assertEqual((result['decided_by'], result['reason'], result['assist']), ('agent', 'shadow', 'shadow'))
        ask.assert_called_once()
        self.assertEqual(ask.call_args.args[0],
                         assist.route_request(shadow_config(), ' Review the parser diff.\n', 'route-shadow'))
        (row,) = self.rows()
        self.assertEqual((row['kind'], row['id'], row['input']), ('suggest', result['record'], 'Review the parser diff.'))
        self.assertEqual(row['decision']['answers'], {
            'role': {'choice': 'review', 'confidence': 0.9},
            'effort_0': {'noul': 0.1, 'confidence': 0.9}, 'effort_1': {'noul': 1, 'confidence': 1},
            'delegate_0': {'noul': 0.65, 'confidence': 0.65}, 'delegate_1': {'noul': 1, 'confidence': 1}})
        self.assertNotIn('private-echo', self.log.read_text())
        self.assertEqual(self.log.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.log.parent.stat().st_mode & 0o777, 0o700)

    @patch.object(assist, 'ask')
    def test_record_completes_the_entry_and_rejects_unknown_input(self, ask):
        ask.return_value = answers()
        rid = assist.suggest(shadow_config(), 'task')['record']
        self.assertEqual(assist.record(shadow_config(), rid, 'build'), {'recorded': True})
        suggested, chosen = self.rows()
        self.assertEqual({k: chosen[k] for k in ('kind', 'id', 'role')},
                         {'kind': 'chosen', 'id': rid, 'role': 'build'})
        self.assertIn('time', chosen)
        for args in [(rid, 'other'), (rid, 'missing'), ('../x', 'build'), ('', 'build'), (rid.upper(), 'build'),
                     ('0' * 32, 'build'), (suggested['id'][:-1] + ('0' if rid[-1] != '0' else '1'), 'build')]:
            with self.subTest(args=args):
                self.assertEqual(assist.record(shadow_config(), *args),
                                 {'recorded': False, 'reason': 'invalid_request'})
        self.assertEqual(len(self.rows()), 2)

    @patch.object(assist, 'ask')
    def test_routing_continues_and_the_log_stays_whole_when_decision_fails(self, ask):
        outcomes = [({'status': 'unavailable', 'reason': 'missing_key'}, 'missing_key'),
                    ({'status': 'unavailable', 'reason': 'busy'}, 'busy'),
                    ({'answers': {}}, 'invalid_response'),
                    ({'answers': {'role': {'choice': 'review'}}}, 'invalid_response'),
                    (RuntimeError('private failure'), 'error')]
        for number, (outcome, reason) in enumerate(outcomes, 1):
            with self.subTest(reason=reason):
                ask.side_effect = outcome if isinstance(outcome, Exception) else [outcome]
                result = assist.suggest(shadow_config(), 'task')
                self.assertEqual((result['decided_by'], result['assist']), ('agent', 'shadow'))
                self.assertEqual(self.rows()[-1]['decision'], {'status': 'unavailable', 'reason': reason})
                self.assertEqual(assist.record(shadow_config(), result['record'], 'review'), {'recorded': True})
                self.assertEqual(len(self.rows()), 2 * number)
        self.assertNotIn('private failure', self.log.read_text())

    @patch.object(assist, 'ask')
    def test_an_unwritable_log_never_stops_routing(self, ask):
        ask.return_value = answers()
        self.log.parent.write_text('a file where the directory should be')
        self.assertEqual(assist.suggest(shadow_config(), 'task'),
                         {'decided_by': 'agent', 'reason': 'shadow_log_error', 'assist': 'shadow'})
        self.assertEqual(assist.record(shadow_config(), '0' * 32, 'review'),
                         {'recorded': False, 'reason': 'log_error'})
        self.log.parent.unlink()
        rid = assist.suggest(shadow_config(), 'task')['record']
        os.chmod(self.log, 0o400)
        self.assertEqual(assist.record(shadow_config(), rid, 'review'),
                         {'recorded': False, 'reason': 'log_error'})

    @patch.object(assist, 'ask')
    def test_a_torn_last_line_does_not_swallow_the_next_entry(self, ask):
        ask.return_value = answers()
        self.log.parent.mkdir()
        self.log.write_text('{"kind": "sugg')
        rid = assist.suggest(shadow_config(), 'task')['record']
        lines = self.log.read_text().splitlines()
        self.assertEqual(lines[0], '{"kind": "sugg')
        self.assertEqual(json.loads(lines[1])['id'], rid)

    @patch.object(assist, 'ask')
    def test_only_the_on_mode_sends_the_answer_to_the_agent(self, ask):
        ask.return_value = answers()
        for assist_config in [{'enabled': False}, {'enabled': False, 'mode': 'off'}]:
            cfg = config()
            cfg['assist'] = {**cfg['assist'], **assist_config}
            self.assertEqual(assist.suggest(cfg, 'task')['reason'], 'disabled')
        ask.assert_not_called()
        self.assertFalse(self.log.exists())
        for assist_config in [{}, {'mode': 'on'}]:
            cfg = config()
            cfg['assist'].update(assist_config)
            self.assertEqual(assist.suggest(cfg, 'task')['decided_by'], 'decision')
        self.assertFalse(self.log.exists())
        self.assertEqual(assist.suggest(shadow_config(), '  ')['reason'], 'empty_input')
        self.assertFalse(self.log.exists())
        ask.reset_mock()
        self.assertEqual(assist.suggest(shadow_config(), 'error', 'test')['reason'], 'disabled')
        ask.assert_not_called()

    @patch.object(assist, 'ask')
    def test_record_writes_only_in_shadow_mode(self, ask):
        ask.return_value = answers()
        rid = assist.suggest(shadow_config(), 'task')['record']
        before = self.log.read_text()
        for mode, enabled in [('off', False), ('on', True), (None, True), (None, False)]:
            cfg = config()
            cfg['assist'].update(enabled=enabled)
            if mode:
                cfg['assist']['mode'] = mode
            with self.subTest(mode=mode, enabled=enabled):
                self.assertEqual(assist.record(cfg, rid, 'review'), {'recorded': False, 'reason': 'disabled'})
        self.assertEqual(self.log.read_text(), before)
        self.assertEqual(assist.record(shadow_config(), rid, 'review'), {'recorded': True})

    def test_record_without_a_log_is_rejected_and_creates_nothing(self):
        self.assertEqual(assist.record(shadow_config(), '0' * 32, 'review'),
                         {'recorded': False, 'reason': 'invalid_request'})
        self.assertFalse(self.log.exists())


class ShadowEvaluation(ShadowCase):
    def write(self, *entries):
        self.log.parent.mkdir(exist_ok=True)
        self.log.write_text(''.join(line if isinstance(line, str) else json.dumps(line) + '\n'
                                    for line in entries))

    @staticmethod
    def suggested(rid, choice=None, p=0.95):
        decision = ({'status': 'unavailable', 'reason': 'busy'} if choice is None else
                    {'answers': {'role': {'choice': choice, 'confidence': p}}})
        return {'kind': 'suggest', 'id': rid, 'time': 't', 'input': 'private description', 'decision': decision}

    @staticmethod
    def chosen(rid, role):
        return {'kind': 'chosen', 'id': rid, 'time': 't', 'role': role}

    @patch.object(assist, 'ask', side_effect=AssertionError('the service must not be called'))
    def test_report_pairs_records_and_leaves_the_service_alone(self, ask):
        entries = []
        for number in range(20):
            entries += [self.suggested(f'ok{number}', 'review'), self.chosen(f'ok{number}', 'review')]
        entries += [self.suggested('wrong', 'build', 0.8), self.chosen('wrong', 'review'),
                    self.suggested('other', 'other', 1), self.chosen('other', 'build'),
                    self.suggested('twice', 'review', 0.9), self.chosen('twice', 'build'), self.chosen('twice', 'review'),
                    self.suggested('down'), self.chosen('down', 'review'),
                    self.suggested('pending', 'review'),
                    self.suggested('invalid', 'review'), self.chosen('invalid', 'other'),
                    self.suggested('pending-down'),
                    self.suggested('flipped', 'review'), self.chosen('flipped', 'review'), self.chosen('flipped', 'other'),
                    self.chosen('orphan', 'review'), self.chosen('ghost', 5),
                    '{"kind": "chosen", "id"\n', '[1]\n', '\n']
        self.write(*entries)
        report = route_eval.evaluate_shadow(self.log)
        self.assertEqual({k: report[k] for k in ('records', 'count', 'unavailable', 'unrecorded', 'orphans')},
                         {'records': 28, 'count': 23, 'unavailable': 2, 'unrecorded': 4, 'orphans': 2})
        self.assertEqual(report['agreement'], 21 / 23)
        self.assertEqual(report['confusion']['review'], {'review': 21, 'build': 1})
        self.assertEqual(report['confusion']['build'], {'other': 1})
        self.assertEqual(report['accepted_by_threshold']['0.90'], {'count': 21, 'agreement': 1.0})
        self.assertEqual(report['candidate'], 0.5)
        self.assertNotIn('private description', json.dumps(report))
        ask.assert_not_called()

    def test_an_empty_or_missing_log(self):
        self.write()
        report = route_eval.evaluate_shadow(self.log)
        self.assertEqual((report['records'], report['count'], report['agreement'], report['candidate']),
                         (0, 0, None, None))
        self.log.unlink()
        with self.assertRaises(OSError):
            route_eval.evaluate_shadow(self.log)

    def test_a_log_with_a_cut_multibyte_character_is_still_read(self):
        self.write(self.suggested('a', 'review'), self.chosen('a', 'review'))
        with self.log.open('ab') as stream:
            stream.write('{"input": "あ'.encode()[:-1])
        self.assertEqual(route_eval.evaluate_shadow(self.log)['count'], 1)


class Evaluation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.dataset = self.directory / 'private/routes.jsonl'

    def test_extract_pairs_only_assistant_text_and_configured_roles(self):
        def event(kind, content, timestamp='2026-12-14T12:00:00', **kwargs):
            return json.dumps({'type': kind, 'timestamp': timestamp,
                               'message': {'content': content}, **kwargs})

        history = self.directory / 'projects/a/subagents'
        history.mkdir(parents=True)
        (history / 'history.jsonl').write_text('\n'.join([
            event('assistant', 'route: role=build'),
            event('user', 'private request'),
            event('assistant', 'route: role=build\n' + 'old task ' * 10, '2026-12-13T12:00:00'),
            event('user', [{'type': 'tool_result', 'content': 'private tool result'}]),
            event('user', '<task-notification>tool finished</task-notification>'),
            event('user', 'metadata', isMeta=True),
            event('assistant', [{'type': 'thinking', 'thinking': 'route: role=review'},
                                {'type': 'text', 'text': 'Add a status field and test the new response format.\n'
                                 'route: role=build target=local\nroute: role=unknown'}]),
            'broken line',
            event('user', [{'type': 'text', 'text': 'brief' * 400}]),
            event('assistant', 'Review ' + 'x' * 1000 + '\n- `route: role=review target=direct`'),
        ]))
        args = (self.directory / 'projects', self.dataset, config()['roles'], date(2026, 12, 14))
        summary = route_eval.extract(*args)
        self.assertEqual(summary, {'count': 2, 'roles': {'build': 1, 'review': 1}})
        self.assertEqual(self.dataset.stat().st_mode & 0o777, 0o600)
        self.assertEqual([json.loads(line) for line in self.dataset.read_text().splitlines()],
                         [{'role': 'build', 'input': 'Add a status field and test the new response format.'},
                          {'role': 'review', 'input': 'Review ' + 'x' * 593}])
        with self.assertRaises(FileExistsError):
            route_eval.extract(*args)
        with self.assertRaises(ValueError):
            route_eval.extract(args[0], ROOT / 'private.jsonl', *args[2:])

    @patch.object(assist, 'ask')
    def test_sample_reuses_route_questions_and_reports_only_aggregates(self, ask):
        self.dataset.parent.mkdir()
        self.dataset.write_text(json.dumps({'input': 'private request', 'role': 'review'}) + '\n')
        ask.return_value = answers()
        summary = route_eval.evaluate(config(), self.dataset, 300)
        ask.assert_called_once_with(assist.route_request(config(), 'private request', 'route-eval'))
        self.assertNotIn('private request', json.dumps(summary))
        self.assertEqual(summary['agreement'], 1)
        self.assertIsNone(summary['candidate'])
        self.dataset.write_text(self.dataset.read_text() * 5)
        ask.reset_mock()
        self.assertEqual(route_eval.evaluate(config(), self.dataset, 2)['count'], 2)
        self.assertEqual(ask.call_count, 2)
        ask.reset_mock()
        ask.return_value = {'status': 'unavailable', 'reason': 'missing_key'}
        self.assertEqual(route_eval.evaluate(config(), self.dataset, 3)['completed'], 0)
        ask.assert_called_once()

    def test_confusion_and_threshold_exclude_abstentions_from_accepted_set(self):
        predictions = ([('review', 'review', 0.9)] * 19 + [('review', 'build', 0.92)]
                       + [('build', 'review', 0.70)] * 4 + [('build', 'other', 1)])
        report = route_eval.summarize(predictions)
        self.assertEqual(report['confusion']['build'], {'review': 4, 'other': 1})
        self.assertEqual(report['agreement'], 19 / 25)
        self.assertEqual(report['candidate'], 0.75)
        self.assertEqual(report['accepted_by_threshold']['0.90'], {'count': 20, 'agreement': 0.95})
