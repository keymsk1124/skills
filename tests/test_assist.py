"""Exercise the optional routing assistant with local fixtures."""

from datetime import date
import json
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
