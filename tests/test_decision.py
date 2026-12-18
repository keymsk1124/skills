"""Offline checks for Decisions requests, accounting and logging."""

import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from unittest.mock import patch
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'decision-check/scripts'))
import decision_check as client


def response(tokens=120):
    return io.BytesIO(json.dumps({
        'answers': {'valid': {'type': 'noul', 'noul': 0.97, 'confidence': 0.97}},
        'usage': {'total_input_tokens': tokens},
        'extra': 'ignored',
    }).encode())


def failure(code):
    return HTTPError(client.URL, code, 'private-key', {}, io.BytesIO(b'private-input'))


class DecisionCheck(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state = Path(temp.name) / 'state.db'
        self.log = Path(temp.name) / 'calls.jsonl'
        self.env = self.enter_mock(patch.dict(os.environ, {
            'HOME': temp.name, 'GEMINI_API_KEY': 'private-key',
            'DECISION_CHECK_STATE': str(self.state), 'DECISION_CHECK_LOG': str(self.log),
            'DECISION_CHECK_IMAGE_TOKENS': '1500',
            'DECISION_CHECK_MAX_WAIT': '120',
        }))
        self.http = self.enter_mock(patch.object(client.request, 'urlopen'))
        self.keychain = self.enter_mock(patch.object(client.subprocess, 'run'))
        self.now = 1797580800.0  # Midnight Pacific in December.
        self.clock = self.enter_mock(patch.object(client, 'time'))
        self.clock.time.side_effect = lambda: self.now
        self.clock.monotonic.side_effect = lambda: self.now
        self.clock.sleep.side_effect = self.advance
        self.payload = {'purpose': 'test', 'input': 'private-input',
                        'questions': {'valid': {'type': 'noul', 'instructions': 'Is it valid?'}}}

    def enter_mock(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def advance(self, seconds):
        self.now += seconds

    def records(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def test_post_and_log(self):
        self.http.return_value = response()
        result = client.decide(self.payload)
        req = self.http.call_args.args[0]
        self.assertEqual(req.get_method(), 'POST')
        self.assertEqual(req.full_url, 'https://generativelanguage.googleapis.com/v1beta/decisions')
        self.assertEqual(req.get_header('X-goog-api-key'), 'private-key')
        self.assertEqual(json.loads(req.data), {'model': 'gemini-decision-2',
                                               'input': 'private-input',
                                               'questions': self.payload['questions']})
        self.keychain.assert_not_called()
        self.assertEqual(set(result), {'answers', 'usage'})
        record, = self.records()
        self.assertEqual(record['answers'], result['answers'])
        self.assertEqual(record['actual_tokens'], 120)
        self.assertGreater(record['estimated_tokens'], 0)
        self.assertEqual(record['purpose'], 'test')
        self.assertIn('timestamp', record)
        self.assertIn('elapsed_ms', record)
        for secret in (b'private-key', b'private-input'):
            self.assertNotIn(secret, self.log.read_bytes() + self.state.read_bytes())

    @patch('sys.platform', 'darwin')
    def test_keychain_and_no_key(self):
        del os.environ['GEMINI_API_KEY']
        self.keychain.return_value = subprocess.CompletedProcess([], 44, '')
        self.assertEqual(client.decide(self.payload), {'status': 'unavailable', 'reason': 'missing_key'})
        self.http.assert_not_called()
        self.assertFalse(self.state.exists())
        self.keychain.return_value = subprocess.CompletedProcess([], 0, 'private-key\n')
        self.http.return_value = response()
        client.decide(self.payload)
        self.assertEqual(self.keychain.call_args.args[0],
                         ['security', 'find-generic-password', '-s', 'gemini-decision-api', '-w'])
        self.assertEqual(self.http.call_args.args[0].get_header('X-goog-api-key'), 'private-key')
        self.assertNotIn('private-key', self.log.read_text())

    def test_too_large_counts_text_questions_and_images(self):
        self.payload['input'] = 'a' * 200000
        self.assertEqual(client.decide(self.payload)['reason'], 'split_required')
        self.payload['input'] = [{'type': 'image', 'data': 'a' * 200000}] * 27
        self.assertEqual(client.decide(self.payload)['reason'], 'split_required')
        self.payload['input'] = self.payload['input'][:1]
        self.payload['questions']['valid']['instructions'] = 'あ' * 40000
        self.assertEqual(client.decide(self.payload)['reason'], 'split_required')
        self.http.assert_not_called()
        self.assertFalse(self.state.exists())
        self.payload['questions']['valid']['instructions'] = 'Check the picture.'
        self.http.return_value = response()
        self.assertIn('answers', client.decide(self.payload))
        self.assertTrue(1500 <= self.records()[-1]['estimated_tokens'] < 2000)

    def test_invalid_question_keys(self):
        for name in ('', 'a' * 65, 'a.b', 'a\n', '項目'):
            self.payload['questions'] = {name: {'type': 'noul', 'instructions': 'Check.'}}
            self.assertEqual(client.decide(self.payload)['status'], 'unavailable')
        self.http.assert_not_called()

    def test_choice_and_fractional_score_keep_distributions_on_stdout_only(self):
        self.payload['questions'] = {
            'who': {'type': 'choice', 'instructions': 'Who?', 'criteria': {'team': 'A', 'other': 'B'}},
            'how': {'type': 'score', 'instructions': 'How much?', 'criteria': ['None', 'All']},
        }
        reply = {'answers': {
            'who': {'type': 'choice', 'choice': 'team', 'probabilities': {'team': 0.8, 'other': 0.2},
                    'confidence': 0.8},
            'how': {'type': 'score', 'score': 0.6, 'legend': {'0': 'None', '1': 'All'},
                    'confidence': 0.6},
        }, 'usage': {'total_input_tokens': 100}}
        self.http.return_value = io.BytesIO(json.dumps(reply).encode())
        self.assertEqual(client.decide(self.payload), reply)
        logged = self.records()[0]['answers']
        self.assertEqual(logged['how']['score'], 0.6)
        self.assertEqual(logged['who']['choice'], 'team')
        self.assertNotIn('legend', logged['how'])
        self.assertNotIn('probabilities', logged['who'])

    def test_response_key_and_invalid_probability_are_rejected(self):
        for value in ('private-key', 1.01, True):
            reply = json.loads(response().read())
            reply['answers']['valid']['noul'] = value
            self.http.return_value = io.BytesIO(json.dumps(reply).encode())
            self.assertEqual(client.decide(self.payload)['reason'], 'invalid_response')
        self.assertNotIn('private-key', self.log.read_text())

    def test_retry_counts_each_attempt_and_reconciles_actual_tokens(self):
        self.http.side_effect = [failure(429), failure(503), response(45000), response()]
        self.assertIn('answers', client.decide(self.payload))
        self.assertEqual(self.http.call_count, 3)
        self.assertEqual(len(self.records()), 1)
        self.assertEqual(self.clock.sleep.call_count, 2)
        self.assertIn('answers', client.decide(self.payload))
        self.assertEqual(sum(c.args[0] for c in self.clock.sleep.call_args_list[2:]), 60)
        with closing(sqlite3.connect(self.state)) as db, db:
            self.assertEqual(db.execute('SELECT count(*) FROM attempts').fetchone()[0], 4)

    @patch('sys.platform', 'darwin')
    def test_keychain_http_and_retries_share_one_budget(self):
        del os.environ['GEMINI_API_KEY']
        os.environ['DECISION_CHECK_MAX_WAIT'] = '4'

        def lookup(*args, timeout, **kwargs):
            self.assertEqual(timeout, 4)
            self.advance(1)
            return subprocess.CompletedProcess([], 0, 'private-key')

        def send(req, timeout):
            self.assertEqual(timeout, 3)
            self.advance(2.5)
            raise failure(429)

        self.keychain.side_effect = lookup
        self.http.side_effect = send
        self.assertEqual(client.decide(self.payload), {'status': 'unavailable', 'reason': 'busy'})
        self.http.assert_called_once()
        self.clock.sleep.assert_not_called()

    def test_budget_covers_retries_and_all_expiring_reservations(self):
        os.environ['DECISION_CHECK_MAX_WAIT'] = '2'
        self.http.side_effect = failure(503)
        self.assertEqual(client.decide(self.payload)['reason'], 'busy')
        self.assertEqual(self.http.call_count, 2)
        self.clock.sleep.assert_called_once_with(1)
        self.clock.sleep.reset_mock()
        self.advance(60)
        client.reserve(self.state, 10)
        self.advance(1)
        client.reserve(self.state, 44990)
        self.advance(58)
        os.environ['DECISION_CHECK_MAX_WAIT'] = '1.5'
        self.assertEqual(client.decide(self.payload)['reason'], 'busy')
        self.clock.sleep.assert_not_called()

    def test_retry_exhaustion_permanent_and_transport_errors_are_sanitized(self):
        for error, attempts in [(failure(502), 3), (failure(403), 1),
                                (URLError('private-key'), 1), (TimeoutError('private-key'), 1)]:
            self.http.reset_mock()
            self.http.side_effect = error
            result = client.decide(self.payload)
            self.assertEqual(self.http.call_count, attempts)
            self.assertEqual(result['status'], 'unavailable')
            self.assertNotIn('private-key', json.dumps(result) + self.log.read_text())
            self.assertNotIn('private-input', self.log.read_text())

    def test_daily_cap_and_midnight_preserve_rolling_minute(self):
        self.advance(-20)
        client.reserve(self.state, 40000)
        with closing(sqlite3.connect(self.state)) as db, db:
            db.executemany('INSERT INTO attempts(at,tokens) VALUES (?,?)', [(self.now - 100, 1)] * 9499)
        self.assertEqual(client.decide(self.payload)['reason'], 'daily_limit')
        self.http.assert_not_called()
        self.advance(20)
        client.reserve(self.state, 5001)
        self.clock.sleep.assert_called_once_with(40)

    def test_concurrent_reservations_at_exact_minute_limits(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            ids = list(pool.map(lambda _: client.reserve(self.state, 200), range(189)))
        self.assertEqual(len(set(ids)), 189)
        client.reserve(self.state, 7200)
        self.clock.sleep.assert_not_called()
        client.reserve(self.state, 1)
        self.clock.sleep.assert_called_once_with(60)
        for _ in range(189):
            client.reserve(self.state, 1)
        client.reserve(self.state, 1)
        self.assertEqual(self.clock.sleep.call_count, 2)

    def test_invalid_response_and_unreadable_state_fail_closed(self):
        self.http.return_value = io.BytesIO(b'{"answers": {}, "usage": {}}')
        self.assertEqual(client.decide(self.payload)['status'], 'unavailable')
        self.state.write_bytes(b'invalid')
        self.assertEqual(client.decide(self.payload)['status'], 'unavailable')
        self.assertEqual(self.http.call_count, 1)
