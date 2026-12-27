"""Exercise test selection offline: Decision calls and HTTP are mocked."""

import io
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'test-selection/scripts'))
sys.path.insert(0, str(ROOT / 'decision-check/scripts'))
import decision_check
import select_tests


def tests():
    return [
        {'id': 'UI/Cart/testAdd', 'name': 'testAdd', 'group': 'Cart', 'file': 'UITests/Cart.swift',
         'description': 'Adds an item to the cart.'},
        {'id': 'UI/Cart/testCancel', 'name': 'testCancel', 'group': 'Cart', 'file': 'UITests/Cart.swift'},
        {'id': 'UI/Search/testCrop', 'name': 'testCrop', 'group': 'Search', 'file': 'UITests/Search.swift'},
        {'id': 'UI/Profile/testRows', 'name': 'testRows', 'group': 'Profile', 'file': 'UITests/Profile.swift'},
    ]


def request(**extra):
    base = {'diff': {'files': [{'path': 'app/Theme.swift', 'headings': ['struct Theme'],
                                'names': ['Theme', 'ink']}]},
            'tests': tests(), 'mapped': ['Cart', 'Search'], 'threshold': 0.4}
    base.update(extra)
    return base


def patch_ask(value):
    return patch.object(select_tests, 'ask', return_value=value)


def reply(request_payload, values):
    """Build a Decision reply for a request; `values` maps a test id's last path part to p."""
    answers = {}
    for key, question in request_payload['questions'].items():
        p = next((v for name, v in values.items() if name in question['instructions']), 0.1)
        answers[key] = {'type': 'noul', 'noul': p, 'confidence': max(p, 1 - p)}
    return {'answers': answers, 'usage': {'total_input_tokens': 100}}


class Selection(unittest.TestCase):
    def run_with(self, values, **extra):
        calls = []

        def fake(client, payload, max_wait):
            calls.append((payload, max_wait))
            return reply(payload, values)

        with patch.object(select_tests, 'ask', fake):
            result = select_tests.select(request(**extra))
        self.calls = calls
        return result

    def ids(self, result, key='selected'):
        return [entry['id'] for entry in result[key]]

    def test_one_question_per_test_and_one_shared_input(self):
        result = self.run_with({'testAdd': 0.7, 'testCrop': 0.45})
        self.assertEqual(len(self.calls), 1)
        payload, max_wait = self.calls[0]
        self.assertEqual(max_wait, select_tests.DEFAULT_MAX_WAIT)
        self.assertEqual(len(payload['questions']), 4)
        self.assertTrue(all(q['type'] == 'noul' for q in payload['questions'].values()))
        self.assertIn('Adds an item to the cart.', payload['questions']['t0']['instructions'])
        self.assertIn('UI/Search/testCrop', payload['questions']['t2']['instructions'])
        self.assertIn('app/Theme.swift', payload['input'])
        self.assertIn('struct Theme', payload['input'])
        self.assertIn('Theme, ink', payload['input'])
        self.assertEqual(payload['purpose'], 'test-selection')
        self.assertEqual(result['source'], 'decision')
        self.assertEqual(self.ids(result), ['UI/Cart/testAdd', 'UI/Search/testCrop'])
        self.assertEqual(self.ids(result, 'skipped'), ['UI/Cart/testCancel', 'UI/Profile/testRows'])
        self.assertEqual(result['selected'][0], {'id': 'UI/Cart/testAdd', 'p': 0.7, 'confidence': 0.7,
                                                 'why': 'probability'})
        self.assertEqual(result['skipped'][0]['p'], 0.1)
        self.assertEqual(result['counts'], {'tests': 4, 'selected': 2, 'requests': 1})

    def test_threshold_is_inclusive_and_configurable(self):
        values = {'testAdd': 0.4, 'testCrop': 0.39}
        self.assertEqual(self.ids(self.run_with(values)), ['UI/Cart/testAdd'])
        self.assertEqual(self.ids(self.run_with(values, threshold=0.3)), ['UI/Cart/testAdd', 'UI/Search/testCrop'])

    def test_changed_test_file_selects_every_test_in_it(self):
        diff = {'files': [{'path': './UITests/Profile.swift'}, {'path': 'app/Theme.swift'}]}
        result = self.run_with({}, diff=diff)
        self.assertEqual(self.ids(result), ['UI/Profile/testRows'])
        self.assertEqual(result['selected'][0]['why'], 'changed_test_file')
        diff = {'files': [{'path': 'ios/UITests/Cart.swift'}]}
        result = self.run_with({}, diff=diff)
        self.assertEqual(self.ids(result), ['UI/Cart/testAdd', 'UI/Cart/testCancel'])

    def test_line_ranges_never_narrow_a_changed_test_file(self):
        ranged = tests()
        ranged[0]['lines'], ranged[1]['lines'] = [10, 20], [22, 30]
        for spans in ([[12, 12]], [[25, 26]], [[40, 41]], [[12, 12], [25, 26]], []):
            diff = {'files': [{'path': 'UITests/Cart.swift', 'lines': spans}]}
            result = self.run_with({}, diff=diff, tests=ranged)
            self.assertEqual(self.ids(result), ['UI/Cart/testAdd', 'UI/Cart/testCancel'], spans)
            self.assertEqual({e['why'] for e in result['selected']}, {'changed_test_file'})

    def test_a_change_mapped_to_every_group_keeps_the_top_tests_of_each_group(self):
        values = {'testAdd': 0.2, 'testCancel': 0.3, 'testCrop': 0.15, 'testRows': 0.05}
        result = self.run_with(values, mapped=['Cart', 'Search', 'Profile'], wide_floor=1)
        self.assertTrue(result['wide'])
        self.assertEqual(self.ids(result), ['UI/Cart/testCancel', 'UI/Search/testCrop', 'UI/Profile/testRows'])
        self.assertEqual({e['why'] for e in result['selected']}, {'wide_floor'})
        result = self.run_with(values, mapped=['*'], wide_floor=0)
        self.assertEqual(self.ids(result), [])
        result = self.run_with(values, mapped=['Cart', 'Search'])
        self.assertFalse(result['wide'])
        self.assertEqual(self.ids(result), [])
        result = self.run_with(values, mapped=None)
        self.assertFalse(result['wide'])

    def test_a_star_mapping_makes_a_change_wide_even_when_tests_have_no_group(self):
        loose = [{'id': f'T/test{i}'} for i in range(4)]
        values = {'test0': 0.05, 'test1': 0.2, 'test2': 0.1, 'test3': 0.15}
        result = self.run_with(values, tests=loose, mapped=['*'], wide_floor=2)
        self.assertTrue(result['wide'])
        self.assertEqual(self.ids(result), ['T/test1', 'T/test3'])
        self.assertEqual({e['why'] for e in result['selected']}, {'wide_floor'})
        self.assertFalse(self.run_with(values, tests=loose, mapped=['Cart'])['wide'])

    def test_tests_without_a_group_stay_out_of_the_floor_of_a_listed_mapping(self):
        mixed = tests() + [{'id': 'UI/Loose/testX'}]
        result = self.run_with({'testX': 0.2}, tests=mixed, mapped=['Cart', 'Search', 'Profile'], wide_floor=1)
        self.assertTrue(result['wide'])
        self.assertNotIn('UI/Loose/testX', self.ids(result))

    def test_defaults(self):
        req = select_tests.check({'diff': {'files': []}, 'tests': []})
        self.assertEqual((req['threshold'], req['wide_floor'], req['template']), (0.25, 2, '{id}'))
        self.assertEqual(req['purpose'], 'test-selection')

    def test_floor_never_replaces_a_stronger_reason(self):
        result = self.run_with({'testAdd': 0.9}, mapped=['*'], wide_floor=2)
        reasons = {e['id']: e['why'] for e in result['selected']}
        self.assertEqual(reasons['UI/Cart/testAdd'], 'probability')
        self.assertEqual(reasons['UI/Cart/testCancel'], 'wide_floor')

    def test_arguments_use_the_callers_template(self):
        result = self.run_with({'testAdd': 0.9, 'testCrop': 0.9}, arg_template='-only-testing:{id}')
        self.assertEqual(result['args'], ['-only-testing:UI/Cart/testAdd', '-only-testing:UI/Search/testCrop'])
        self.assertEqual(result['command'], '-only-testing:UI/Cart/testAdd -only-testing:UI/Search/testCrop')
        result = self.run_with({'testAdd': 0.9}, arg_template='{group}::{name} in {file}')
        self.assertEqual(result['args'], ['Cart::testAdd in UITests/Cart.swift'])
        self.assertEqual(result['command'], "'Cart::testAdd in UITests/Cart.swift'")
        self.assertEqual(self.run_with({'testAdd': 0.9})['args'], ['UI/Cart/testAdd'])

    def test_empty_diff_or_tests_need_no_request(self):
        with patch.object(select_tests, 'ask') as ask:
            for extra in ({'diff': {'files': []}}, {'tests': []}):
                result = select_tests.select(request(**extra))
                self.assertEqual((result['source'], result['selected'], result['args']), ('none', [], []))
        ask.assert_not_called()

    def test_unavailable_decision_returns_the_mapped_groups(self):
        for reason in ('missing_key', 'busy', 'daily_limit', 'http_503', 'split_required'):
            with patch.object(select_tests, 'ask',
                              return_value={'status': 'unavailable', 'reason': reason}):
                result = select_tests.select(request())
            self.assertEqual((result['source'], result['fallback_reason']), ('mapped', reason))
            self.assertEqual(self.ids(result), ['UI/Cart/testAdd', 'UI/Cart/testCancel', 'UI/Search/testCrop'])
            self.assertEqual({e['why'] for e in result['selected']}, {'mapped'})
            self.assertNotIn('p', result['selected'][0])

    def test_fallback_keeps_changed_test_files_and_the_all_marker(self):
        diff = {'files': [{'path': 'UITests/Profile.swift'}]}
        unavailable = {'status': 'unavailable', 'reason': 'busy'}
        with patch.object(select_tests, 'ask', return_value=unavailable):
            result = select_tests.select(request(diff=diff))
            self.assertEqual(self.ids(result), ['UI/Cart/testAdd', 'UI/Cart/testCancel', 'UI/Search/testCrop',
                                                'UI/Profile/testRows'])
            self.assertEqual(result['selected'][-1]['why'], 'changed_test_file')
            self.assertEqual(self.ids(select_tests.select(request(mapped=['*']))), self.ids(result))
            none = select_tests.select(request(mapped=[]))
            self.assertEqual(none['selected'], [])
            every = select_tests.select(request(mapped=None))
        self.assertEqual((every['source'], len(every['selected'])), ('all', 4))

    def test_fallback_selects_a_changed_test_file_whole_even_with_line_ranges(self):
        ranged = tests()
        ranged[0]['lines'] = [10, 20]
        diff = {'files': [{'path': 'UITests/Cart.swift', 'lines': [[12, 12]]}]}
        with patch.object(select_tests, 'ask', return_value={'status': 'unavailable', 'reason': 'busy'}):
            result = select_tests.select(request(diff=diff, tests=ranged, mapped=[]))
        self.assertEqual(self.ids(result), ['UI/Cart/testAdd', 'UI/Cart/testCancel'])

    @patch.dict(os.environ, {'DECISION_CHECK_IMAGE_TOKENS': 'many'})
    def test_an_unreadable_token_budget_falls_back_like_any_unavailable_service(self):
        result = select_tests.select(request())
        self.assertEqual((result['source'], result['fallback_reason']), ('mapped', 'invalid_image_budget'))
        self.assertEqual(self.ids(result), ['UI/Cart/testAdd', 'UI/Cart/testCancel', 'UI/Search/testCrop'])
        with patch.dict(os.environ, {'DECISION_CHECK_IMAGE_TOKENS': '0'}):
            self.assertEqual(select_tests.select(request())['fallback_reason'], 'invalid_image_budget')

    def test_missing_client_falls_back_before_any_request(self):
        with patch.object(select_tests, 'load_client', return_value=None):
            result = select_tests.select(request())
        self.assertEqual((result['source'], result['fallback_reason']), ('mapped', 'missing_client'))

    def test_a_failure_in_a_later_request_falls_back_for_the_whole_selection(self):
        replies = [None, {'status': 'unavailable', 'reason': 'busy'}]

        def fake(client, payload, max_wait):
            return replies.pop(0) or reply(payload, {'testAdd': 0.9})

        with patch.object(select_tests, 'MAX_QUESTIONS', 2), patch.object(select_tests, 'ask', fake):
            result = select_tests.select(request())
        self.assertEqual((result['source'], result['fallback_reason']), ('mapped', 'busy'))
        self.assertEqual(result['counts']['requests'], 1)
        self.assertEqual({e['why'] for e in result['selected']}, {'mapped'})


class Splitting(unittest.TestCase):
    def many(self, count):
        return [{'id': f'S/G/test{i:04d}', 'group': 'G', 'file': 'UITests/G.swift',
                 'description': 'word ' * 20} for i in range(count)]

    def run_with(self, tests_list):
        payloads = []

        def fake(client, payload, max_wait):
            payloads.append(payload)
            return reply(payload, {'test0003': 0.9})

        with patch.object(select_tests, 'ask', fake):
            result = select_tests.select(request(tests=tests_list, mapped=None))
        return result, payloads

    def test_the_question_count_per_request_is_capped(self):
        self.assertEqual(select_tests.MAX_QUESTIONS, 1000)
        with patch.object(select_tests, 'MAX_QUESTIONS', 10):
            result, payloads = self.run_with(self.many(25))
        self.assertEqual([len(p['questions']) for p in payloads], [6, 6, 6, 7])
        self.assertEqual(result['counts']['requests'], 4)
        self.assertEqual(result['counts']['tests'], 25)
        self.assertEqual(len(result['selected']) + len(result['skipped']), 25)
        self.assertEqual([e['id'] for e in result['selected']], ['S/G/test0003'])

    def test_requests_stay_within_the_clients_token_limit(self):
        tests_list = self.many(300)
        client = decision_check
        with patch.object(client, 'MAX_INPUT', 4000):
            result, payloads = self.run_with(tests_list)
            self.assertGreater(len(payloads), 1)
            for payload in payloads:
                body = {'model': client.MODEL, 'input': payload['input'], 'questions': payload['questions']}
                self.assertLessEqual(client.estimate(body), 4000)
            asked = [key for p in payloads for key in p['questions']]
        self.assertEqual(len(asked), 300)
        self.assertEqual(len(result['selected']) + len(result['skipped']), 300)
        self.assertEqual({p['input'] for p in payloads}, {payloads[0]['input']})

    def test_a_large_diff_loses_detail_before_the_questions_do(self):
        files = [{'path': f'src/file{i}.swift', 'headings': ['func heading' + 'x' * 100] * 12,
                  'names': [f'name{j}' for j in range(30)]} for i in range(400)]
        client = decision_check
        with patch.object(client, 'MAX_INPUT', 8000):
            text = select_tests.fit_diff(client, {'files': files}, 4000)
            self.assertLessEqual(client.estimate({'model': client.MODEL, 'input': text, 'questions': {}}), 4000)
        self.assertIn('Changed files (400', text)
        self.assertIn('src/file0.swift', text)

    def test_an_impossible_request_falls_back(self):
        with patch.object(decision_check, 'MAX_INPUT', 50):
            result = select_tests.select(request())
        self.assertEqual((result['source'], result['fallback_reason']), ('mapped', 'split_required'))


class RequiredTests(unittest.TestCase):
    def ids(self, result, key='selected'):
        return [entry['id'] for entry in result[key]]

    def test_required_ids_are_selected_even_at_low_probability(self):
        calls = []

        def fake(client, payload, max_wait):
            calls.append(payload)
            return reply(payload, {'testAdd': 0.7})

        with patch.object(select_tests, 'ask', fake):
            result = select_tests.select(request(required_ids=['UI/Profile/testRows'], threshold=0.4))
        self.assertEqual(self.ids(result), ['UI/Cart/testAdd', 'UI/Profile/testRows'])
        self.assertEqual(result['selected'][1], {'id': 'UI/Profile/testRows', 'why': 'required'})
        self.assertEqual(self.ids(result, 'skipped'), ['UI/Cart/testCancel', 'UI/Search/testCrop'])
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(calls[0]['questions']), 3)
        self.assertTrue(all('UI/Profile/testRows' not in q['instructions']
                            for q in calls[0]['questions'].values()))

    def test_required_ids_survive_unavailable_decision_and_missing_client(self):
        unavailable = {'status': 'unavailable', 'reason': 'busy'}
        with patch.object(select_tests, 'ask', return_value=unavailable):
            result = select_tests.select(request(mapped=['Cart', 'Search'],
                                                  required_ids=['UI/Profile/testRows']))
        self.assertEqual((result['source'], result['fallback_reason']), ('mapped', 'busy'))
        self.assertEqual(self.ids(result), ['UI/Cart/testAdd', 'UI/Cart/testCancel',
                                            'UI/Search/testCrop', 'UI/Profile/testRows'])
        self.assertEqual(result['selected'][-1]['why'], 'required')
        self.assertEqual({e['why'] for e in result['selected'][:3]}, {'mapped'})
        with patch.object(select_tests, 'ask', return_value=unavailable):
            empty = select_tests.select(request(mapped=[], required_ids=['UI/Profile/testRows']))
        self.assertEqual((empty['source'], self.ids(empty)), ('mapped', ['UI/Profile/testRows']))
        with patch.object(select_tests, 'load_client', return_value=None):
            missing = select_tests.select(request(mapped=None, required_ids=['UI/Profile/testRows']))
        self.assertEqual((missing['source'], missing['fallback_reason']), ('all', 'missing_client'))
        self.assertEqual(len(missing['selected']), 4)
        self.assertEqual(missing['selected'][-1]['why'], 'required')

    def test_required_ids_are_selected_with_an_empty_diff_without_asking(self):
        with patch.object(select_tests, 'ask') as ask:
            result = select_tests.select(request(
                diff={'files': []},
                required_ids=['UI/Search/testCrop', 'UI/Cart/testAdd']))
        ask.assert_not_called()
        self.assertEqual(result['source'], 'none')
        self.assertEqual(self.ids(result), ['UI/Cart/testAdd', 'UI/Search/testCrop'])
        self.assertEqual({e['why'] for e in result['selected']}, {'required'})
        self.assertEqual(self.ids(result, 'skipped'), ['UI/Cart/testCancel', 'UI/Profile/testRows'])
        self.assertEqual(result['args'], ['UI/Cart/testAdd', 'UI/Search/testCrop'])
        self.assertEqual(result['counts'], {'tests': 4, 'selected': 2, 'requests': 0})

    def test_all_tests_required_skips_the_external_call(self):
        every = [t['id'] for t in tests()]
        with patch.object(select_tests, 'ask') as ask:
            result = select_tests.select(request(required_ids=every))
        ask.assert_not_called()
        self.assertEqual(result['source'], 'none')
        self.assertEqual(self.ids(result), every)
        self.assertEqual({e['why'] for e in result['selected']}, {'required'})
        self.assertEqual(result['counts'], {'tests': 4, 'selected': 4, 'requests': 0})
        self.assertEqual(result['args'], every)

    def test_required_ids_keep_input_order_and_are_not_duplicated(self):
        diff = {'files': [{'path': 'UITests/Cart.swift'}]}
        result = self.run_with(
            {'testAdd': 0.9, 'testCrop': 0.9},
            diff=diff,
            mapped=['Cart', 'Search'],
            required_ids=['UI/Cart/testCancel', 'UI/Search/testCrop', 'UI/Search/testCrop'],
            arg_template='-only-testing:{id}')
        self.assertEqual(self.ids(result), ['UI/Cart/testAdd', 'UI/Cart/testCancel', 'UI/Search/testCrop'])
        reasons = {e['id']: e['why'] for e in result['selected']}
        self.assertEqual(reasons, {
            'UI/Cart/testAdd': 'changed_test_file',
            'UI/Cart/testCancel': 'required',
            'UI/Search/testCrop': 'required',
        })
        self.assertEqual(result['args'], [
            '-only-testing:UI/Cart/testAdd',
            '-only-testing:UI/Cart/testCancel',
            '-only-testing:UI/Search/testCrop',
        ])
        self.assertEqual(len(result['selected']), len(set(self.ids(result))))
        self.assertTrue(all('p' not in entry and 'confidence' not in entry
                            for entry in result['selected']))

    def test_fixed_tests_are_not_sent_and_only_candidates_are_asked(self):
        many = [{'id': f'T{i:03d}', 'file': f'check{i:03d}.py', 'group': f'G{i % 10}'}
                for i in range(100)]
        required = [t['id'] for t in many[:80]]
        req = {'diff': {'files': [{'path': 'check081.py'}, {'path': 'app/routes.py'}]},
               'mapped': [], 'tests': many, 'required_ids': required}
        payloads = []

        def fake(client, payload, max_wait):
            payloads.append(payload)
            return reply(payload, {})

        with patch.object(select_tests, 'ask', fake):
            result = select_tests.select(req)
        self.assertEqual(sum(len(p['questions']) for p in payloads), 19)
        fixed = set(required) | {'T081'}
        asked = [q['instructions'] for p in payloads for q in p['questions'].values()]
        for tid in fixed:
            self.assertNotIn(tid, '\n'.join(asked))
        for test in many:
            if test['id'] not in fixed:
                self.assertIn(test['id'], '\n'.join(asked))
        self.assertEqual(self.ids(result), [t['id'] for t in many if t['id'] in fixed])
        for entry in result['selected']:
            self.assertNotIn('p', entry)
            self.assertNotIn('confidence', entry)
            expected = 'required' if entry['id'] in required else 'changed_test_file'
            self.assertEqual(entry['why'], expected)
        self.assertEqual(len(result['skipped']), 19)
        self.assertTrue(all(e['p'] == 0.1 and e['confidence'] == 0.9 for e in result['skipped']))
        self.assertEqual(result['counts'], {'tests': 100, 'selected': 81, 'requests': 1})

    def test_no_candidates_after_fixed_needs_no_external_call(self):
        diff = {'files': [{'path': 'UITests/Cart.swift'}]}
        with patch.object(select_tests, 'load_client') as load, \
                patch.object(select_tests, 'ask') as ask:
            result = select_tests.select(request(
                diff=diff, required_ids=['UI/Search/testCrop', 'UI/Profile/testRows']))
        load.assert_not_called()
        ask.assert_not_called()
        self.assertEqual(result['source'], 'none')
        self.assertEqual(self.ids(result), ['UI/Cart/testAdd', 'UI/Cart/testCancel',
                                            'UI/Search/testCrop', 'UI/Profile/testRows'])
        reasons = {e['id']: e['why'] for e in result['selected']}
        self.assertEqual(reasons, {
            'UI/Cart/testAdd': 'changed_test_file',
            'UI/Cart/testCancel': 'changed_test_file',
            'UI/Search/testCrop': 'required',
            'UI/Profile/testRows': 'required',
        })
        self.assertTrue(all('p' not in e and 'confidence' not in e for e in result['selected']))
        self.assertEqual(result['counts']['requests'], 0)

    def test_omitted_or_empty_required_ids_keep_sending_every_test(self):
        diff = {'files': [{'path': 'UITests/Cart.swift'}]}
        results = []
        for extra in ({}, {'required_ids': []}):
            payloads = []

            def fake(client, payload, max_wait):
                payloads.append(payload)
                return reply(payload, {'testAdd': 0.9})

            with patch.object(select_tests, 'ask', fake):
                results.append(select_tests.select(request(diff=diff, **extra)))
            questions = [q for p in payloads for q in p['questions'].values()]
            self.assertEqual(len(questions), 4)
            self.assertTrue(all(t['id'] in '\n'.join(q['instructions'] for q in questions)
                                for t in tests()))
        self.assertEqual(results[0], results[1])
        self.assertEqual(self.ids(results[0]), ['UI/Cart/testAdd', 'UI/Cart/testCancel'])
        self.assertTrue(all('p' in e and 'confidence' in e for e in results[0]['selected']))

    def test_wide_floor_is_already_met_by_fixed_tests(self):
        custom = [
            {'id': 'T/F1', 'file': 'UITests/G.swift', 'group': 'G'},
            {'id': 'T/F2', 'file': 'app/F.swift', 'group': 'G'},
            {'id': 'T/A', 'file': 'app/A.swift', 'group': 'G'},
            {'id': 'T/B', 'file': 'app/B.swift', 'group': 'G'},
            {'id': 'T/C', 'file': 'app/C.swift', 'group': 'G'},
        ]
        diff = {'files': [{'path': 'UITests/G.swift'}, {'path': 'app/F.swift'}]}
        result = self.run_with(
            {'T/A': 0.9, 'T/B': 0.05, 'T/C': 0.04},
            tests=custom, diff=diff, mapped=['G'], wide_floor=2,
            required_ids=['T/F2'], threshold=0.4)
        self.assertTrue(result['wide'])
        self.assertEqual(self.ids(result), ['T/F1', 'T/F2', 'T/A'])
        reasons = {e['id']: e['why'] for e in result['selected']}
        self.assertEqual(reasons, {
            'T/F1': 'changed_test_file',
            'T/F2': 'required',
            'T/A': 'probability',
        })
        self.assertTrue(all('p' not in e for e in result['selected'] if e['id'] in ('T/F1', 'T/F2')))
        self.assertEqual(self.ids(result, 'skipped'), ['T/B', 'T/C'])

    def test_wide_floor_fills_remaining_slots_from_top_candidates(self):
        custom = [
            {'id': 'T/F', 'file': 'app/F.swift', 'group': 'G'},
            {'id': 'T/A', 'file': 'app/A.swift', 'group': 'G'},
            {'id': 'T/B', 'file': 'app/B.swift', 'group': 'G'},
            {'id': 'T/C', 'file': 'app/C.swift', 'group': 'G'},
            {'id': 'T/D', 'file': 'app/D.swift', 'group': 'G'},
        ]
        result = self.run_with(
            {'T/A': 0.6, 'T/B': 0.5, 'T/C': 0.1, 'T/D': 0.05},
            tests=custom, mapped=['G'], wide_floor=3,
            required_ids=['T/F'], threshold=0.8)
        self.assertEqual(self.ids(result), ['T/F', 'T/A', 'T/B'])
        reasons = {e['id']: e['why'] for e in result['selected']}
        self.assertEqual(reasons, {'T/F': 'required', 'T/A': 'wide_floor', 'T/B': 'wide_floor'})
        self.assertEqual(self.ids(result, 'skipped'), ['T/C', 'T/D'])

    def test_wide_floor_uses_threshold_and_counts_only_the_missing_slots(self):
        custom = [
            {'id': 'T/F', 'file': 'app/F.swift', 'group': 'G'},
            {'id': 'T/A', 'file': 'app/A.swift', 'group': 'G'},
            {'id': 'T/B', 'file': 'app/B.swift', 'group': 'G'},
            {'id': 'T/C', 'file': 'app/C.swift', 'group': 'G'},
        ]
        result = self.run_with(
            {'T/A': 0.9, 'T/B': 0.1, 'T/C': 0.05},
            tests=custom, mapped=['G'], wide_floor=2,
            required_ids=['T/F'], threshold=0.4)
        self.assertEqual(self.ids(result), ['T/F', 'T/A'])
        reasons = {e['id']: e['why'] for e in result['selected']}
        self.assertEqual(reasons, {'T/F': 'required', 'T/A': 'probability'})
        self.assertEqual(self.ids(result, 'skipped'), ['T/B', 'T/C'])
        self.assertEqual(result['selected'][1]['p'], 0.9)

    def test_wide_floor_counts_a_changed_test_file_toward_the_group(self):
        custom = [
            {'id': 'T/F', 'file': 'UITests/G.swift', 'group': 'G'},
            {'id': 'T/Q', 'file': 'app/Q.swift', 'group': 'H'},
            {'id': 'T/A', 'file': 'app/A.swift', 'group': 'G'},
            {'id': 'T/B', 'file': 'app/B.swift', 'group': 'G'},
            {'id': 'T/H', 'file': 'app/H.swift', 'group': 'H'},
        ]
        result = self.run_with(
            {'T/A': 0.05, 'T/B': 0.04, 'T/H': 0.05},
            tests=custom, diff={'files': [{'path': 'UITests/G.swift'}]},
            mapped=['G', 'H'], wide_floor=2, required_ids=['T/Q'], threshold=0.4)
        self.assertEqual(self.ids(result), ['T/F', 'T/Q', 'T/A', 'T/H'])
        reasons = {e['id']: e['why'] for e in result['selected']}
        self.assertEqual(reasons, {
            'T/F': 'changed_test_file',
            'T/Q': 'required',
            'T/A': 'wide_floor',
            'T/H': 'wide_floor',
        })
        self.assertEqual(self.ids(result, 'skipped'), ['T/B'])

    def test_fallback_computes_changed_test_ids_once(self):
        many = [{'id': f'T{i:03d}', 'file': f'check{i:03d}.py', 'group': f'G{i % 10}'}
                for i in range(100)]
        req = {'diff': {'files': [{'path': 'check081.py'}, {'path': 'app/routes.py'}]},
               'mapped': [], 'tests': many, 'required_ids': [t['id'] for t in many[:80]]}
        with patch.object(select_tests, 'changed_test_ids',
                          wraps=select_tests.changed_test_ids) as count:
            with patch.object(select_tests, 'load_client', return_value=None):
                result = select_tests.select(req)
        self.assertEqual(count.call_count, 1)
        self.assertEqual((result['source'], result['fallback_reason']), ('mapped', 'missing_client'))
        self.assertEqual(len(result['selected']), 81)
        with patch.object(select_tests, 'changed_test_ids',
                          wraps=select_tests.changed_test_ids) as count:
            with patch.object(select_tests, 'ask',
                              return_value={'status': 'unavailable', 'reason': 'busy'}):
                result = select_tests.select(req)
        self.assertEqual(count.call_count, 1)
        self.assertEqual((result['source'], result['fallback_reason']), ('mapped', 'busy'))
        self.assertEqual(len(result['selected']), 81)
        self.assertEqual(result['counts']['requests'], 0)

    def test_required_ids_are_validation_errors_when_malformed_or_unknown(self):
        bad = [
            'UI/Cart/testAdd', 1, True, None, {}, [1], [None], [''], ['unknown'],
            ['UI/Cart/testAdd', 'UI/Cart/missing'], ['testAdd'], ['ui/cart/testadd'],
            [['UI/Cart/testAdd']], ['UI/Cart/testAdd '],
        ]
        for value in bad:
            with self.subTest(value=value), self.assertRaises(select_tests.Invalid):
                select_tests.check(request(required_ids=value))
        with patch.object(select_tests, 'ask') as ask:
            with self.assertRaises(select_tests.Invalid):
                select_tests.select(request(required_ids=['UI/Cart/missing']))
        ask.assert_not_called()

    def test_valid_required_ids_are_accepted_and_default_to_empty(self):
        req = select_tests.check(request(required_ids=['UI/Cart/testAdd', 'UI/Cart/testAdd']))
        self.assertEqual(req['required_ids'], ['UI/Cart/testAdd'])
        self.assertEqual(select_tests.check(request())['required_ids'], [])
        self.assertEqual(select_tests.check(request(required_ids=[]))['required_ids'], [])

    def run_with(self, values, **extra):
        calls = []

        def fake(client, payload, max_wait):
            calls.append(payload)
            return reply(payload, values)

        with patch.object(select_tests, 'ask', fake):
            return select_tests.select(request(**extra))


class Validation(unittest.TestCase):
    def test_invalid_requests_are_reported(self):
        bad = [
            [], {'diff': {}, 'tests': []}, request(diff={'files': [{'path': ''}]}),
            request(tests=[{'id': 'a'}, {'id': 'a'}]), request(tests=[{'name': 'x'}]),
            request(mapped='Cart'), request(arg_template='{missing}'), request(arg_template='{}'),
            request(threshold=1.5), request(threshold='high'), request(threshold=True),
            request(wide_floor=1.5), request(wide_floor=-1), request(max_wait=-1), request(purpose=' '),
            request(diff={'files': [{'path': 'a', 'lines': [1, 2]}]}),
            request(diff={'files': [{'path': 'a', 'lines': [[3, 2]]}]}),
            request(tests=[{'id': 'a', 'group': ['x']}]), request(tests=[{'id': 'a', 'name': ['x']}]),
            request(tests=[{'id': 'a', 'file': 3}]), request(tests=[{'id': 'a', 'description': {}}]),
            request(diff={'files': [{'path': 'a', 'headings': 'h'}]}),
            request(diff={'files': [{'path': 'a', 'names': [1]}]}),
            request(diff={'files': [{'path': 'a', 'status': ['added']}]}),
            request(arg_template='{name:>10}'), request(arg_template='{id!r}'),
            request(arg_template='{id:{name}}'), request(arg_template='{name.__class__}'),
            request(arg_template='{name[0]}'), request(arg_template='{name:>999999999999}'),
            request(wide_floor=float('inf')), request(wide_floor=float('nan')),
            request(threshold=float('nan')), request(threshold=float('inf')),
            request(max_wait=float('inf')), request(max_wait=float('nan')),
        ]
        for item in bad:
            with self.subTest(item=str(item)[:60]), self.assertRaises(select_tests.Invalid):
                select_tests.check(item)

    def test_valid_optional_fields_are_accepted(self):
        good = request(
            tests=[{'id': 'a', 'group': None, 'lines': [3, 4], 'description': 'text'}],
            diff={'files': [{'path': 'a', 'headings': ['h'], 'names': ['n'], 'status': 'added',
                             'lines': [[1, 2]]}]},
            arg_template='{group}-{name}-{file}-{id}-{{literal}}', wide_floor=2.0)
        self.assertEqual(select_tests.check(good)['wide_floor'], 2)


class DecisionClient(unittest.TestCase):
    """Run the real client against a mocked HTTP layer."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = {'HOME': temp.name, 'GEMINI_API_KEY': 'private-key', 'DECISION_CHECK_MAX_WAIT': '5',
               'DECISION_CHECK_STATE': str(Path(temp.name) / 'state.db'),
               'DECISION_CHECK_LOG': str(Path(temp.name) / 'calls.jsonl')}
        patcher = patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.log = Path(temp.name) / 'calls.jsonl'

    def serve(self, values):
        sent = []

        def urlopen(req, timeout):
            body = json.loads(req.data)
            sent.append(body)
            return io.BytesIO(json.dumps(reply(body, values)).encode())

        return sent, patch.object(decision_check.request, 'urlopen', urlopen)

    def test_end_to_end_selection_with_one_http_request(self):
        sent, http = self.serve({'testCrop': 0.8})
        with http:
            result = select_tests.select(request())
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]['model'], decision_check.MODEL)
        self.assertEqual(len(sent[0]['questions']), 4)
        self.assertEqual(result['source'], 'decision')
        self.assertEqual([e['id'] for e in result['selected']], ['UI/Search/testCrop'])
        self.assertEqual(len(self.log.read_text().splitlines()), 1)
        self.assertEqual(json.loads(self.log.read_text())['purpose'], 'test-selection')

    @patch('sys.platform', 'linux')
    def test_missing_key_returns_the_mapped_groups_without_any_request(self):
        del os.environ['GEMINI_API_KEY']
        sent, http = self.serve({})
        with http:
            result = select_tests.select(request())
        self.assertEqual(sent, [])
        self.assertEqual((result['source'], result['fallback_reason']), ('mapped', 'missing_key'))
        self.assertEqual(len(result['selected']), 3)


class DiffSummary(unittest.TestCase):
    PATCH = '''diff --git a/app/Theme.swift b/app/Theme.swift
index 1..2 100644
--- a/app/Theme.swift
+++ b/app/Theme.swift
@@ -10,2 +10,3 @@ struct Theme {
-  static let ink = Color.black
+  static let ink = Color("Ink")
+  func shade(for scheme: Scheme) -> Color {
@@ -40 +41 @@ struct Theme {
-  func old() {}
+  func renamed() {}

diff --git a/app/New.swift b/app/New.swift
new file mode 100644
--- /dev/null
+++ b/app/New.swift
@@ -0,0 +1,2 @@
+final class Widget {}
+protocol Drawable {}
diff --git a/app/Gone.swift b/app/Gone.swift
deleted file mode 100644
--- a/app/Gone.swift
+++ /dev/null
@@ -1 +0,0 @@
-enum Mode { case a }
diff --git a/old/Name.swift b/new/Name.swift
similarity index 90%
rename from old/Name.swift
rename to new/Name.swift
'''

    def test_files_headings_names_lines_and_status(self):
        files = {f['path']: f for f in select_tests.summarize_diff(self.PATCH)['files']}
        self.assertEqual(list(files), ['app/Theme.swift', 'app/New.swift', 'app/Gone.swift', 'new/Name.swift'])
        theme = files['app/Theme.swift']
        self.assertEqual(theme['status'], 'modified')
        self.assertEqual(theme['headings'], ['struct Theme {'])
        self.assertEqual(theme['names'], ['shade', 'old', 'renamed'])
        self.assertEqual(theme['lines'], [[10, 12], [41, 41]])
        self.assertEqual(files['app/New.swift']['status'], 'added')
        self.assertEqual(files['app/New.swift']['names'], ['Widget', 'Drawable'])
        self.assertEqual(files['app/New.swift']['lines'], [[1, 2]])
        self.assertEqual(files['app/Gone.swift']['status'], 'deleted')
        self.assertEqual(files['app/Gone.swift']['names'], ['Mode'])
        self.assertEqual(files['new/Name.swift'], {'path': 'new/Name.swift', 'status': 'renamed'})

    def test_a_deletion_only_hunk_adds_no_changed_lines(self):
        patch = ('diff --git a/a.swift b/a.swift\n--- a/a.swift\n+++ b/a.swift\n'
                 '@@ -13 +12,0 @@ struct A {\n-  func gone() {}\n'
                 '@@ -30,2 +28,0 @@\n-x\n-y\n'
                 '@@ -40 +38,2 @@\n+a\n+b\n')
        self.assertEqual(select_tests.summarize_diff(patch)['files'][0]['lines'], [[38, 39]])
        only = select_tests.summarize_diff(patch.rsplit('@@ -40', 1)[0])['files'][0]
        self.assertEqual(only, {'path': 'a.swift', 'status': 'modified', 'headings': ['struct A {'],
                                'names': ['gone']})

    def test_quoted_and_spaced_paths_are_read_back(self):
        patch = '\n'.join([
            'diff --git "a/UITests/\\346\\227\\245\\346\\234\\254.swift" "b/UITests/\\346\\227\\245\\346\\234\\254.swift"',
            '@@ -1 +1 @@', '+let a = 1',
            'diff --git a/My Tests/Cart UI.swift b/My Tests/Cart UI.swift',
            '@@ -1 +1 @@', '+let b = 1',
            'diff --git "a/q\\"uote\\\\back\\ttab.swift" "b/q\\"uote\\\\back\\ttab.swift"',
            '@@ -1 +1 @@', '+let c = 1',
            'diff --git a/old.swift "b/\\346\\227\\245.swift"',
            'similarity index 90%', 'rename from old.swift', 'rename to "\\346\\227\\245.swift"',
            'diff --git a/x b/y.swift b/x b/y.swift',
            '@@ -1 +1 @@', '+let d = 1',
            'diff --git a/old dir/a.swift b/new dir/a.swift',
            'rename from old dir/a.swift', 'rename to new dir/a.swift',
            ''])
        files = select_tests.summarize_diff(patch)['files']
        self.assertEqual([f['path'] for f in files], [
            'UITests/日本.swift', 'My Tests/Cart UI.swift', 'q"uote\\back\ttab.swift', '日.swift',
            'x b/y.swift', 'new dir/a.swift'])
        self.assertEqual(files[3]['status'], 'renamed')
        self.assertEqual(files[5]['status'], 'renamed')

    def test_an_asymmetric_rename_is_not_mistaken_for_a_same_path_header(self):
        patch = '\n'.join([
            'diff --git a/old.swift b/xold.swift ',
            'rename from old.swift', 'rename to xold.swift ',
            'diff --git a/old.swift b/xxold.swift b',
            'rename from old.swift', 'rename to xxold.swift b',
            ''])
        paths = [f['path'] for f in select_tests.summarize_diff(patch)['files']]
        self.assertEqual(paths, ['xold.swift ', 'xxold.swift b'])

    def test_a_summarized_unicode_path_selects_its_test_file(self):
        patch = 'diff --git "a/UITests/\\346\\227\\245.swift" "b/UITests/\\346\\227\\245.swift"\n@@ -1 +1 @@\n+x\n'
        loose = [{'id': 'UI/日/testA', 'file': 'UITests/日.swift'}, {'id': 'UI/Other/testB', 'file': 'UITests/B.swift'}]
        unavailable = {'status': 'unavailable', 'reason': 'busy'}
        with patch_ask(unavailable):
            result = select_tests.select(request(diff=select_tests.summarize_diff(patch), tests=loose, mapped=[]))
        self.assertEqual([e['id'] for e in result['selected']], ['UI/日/testA'])

    def test_summary_feeds_the_request_unchanged(self):
        diff = select_tests.summarize_diff(self.PATCH)
        self.assertEqual(select_tests.check(request(diff=diff))['diff'], diff)

    def test_text_outside_a_file_and_blank_input_are_ignored(self):
        self.assertEqual(select_tests.summarize_diff('commit abc\n\nfix\n'), {'files': []})
        self.assertEqual(select_tests.summarize_diff(''), {'files': []})

    def test_rendered_input_lists_every_level_of_detail(self):
        diff = select_tests.summarize_diff(self.PATCH)
        text = select_tests.render_diff(diff, 0)
        for part in ('Changed files (4)', '- app/New.swift (added)', '- app/Gone.swift (deleted)',
                     'hunks: struct Theme', 'names: shade, old, renamed'):
            self.assertIn(part, text)
        self.assertNotIn('[10, 12]', text)
        self.assertNotIn('names:', select_tests.render_diff(diff, 1))
        self.assertIn('hunks:', select_tests.render_diff(diff, 1))
        self.assertNotIn('hunks:', select_tests.render_diff(diff, 2))
        self.assertIn('first 2 shown', select_tests.render_diff(diff, 3))
        self.assertIn('first 1 shown', select_tests.render_diff(diff, 4))


class CommandLine(unittest.TestCase):
    def run_main(self, argv, text):
        out = io.StringIO()
        with patch('sys.stdout', out):
            code = select_tests.main(argv, io.StringIO(text))
        return code, json.loads(out.getvalue())

    def test_select_reads_stdin_and_prints_one_json_object(self):
        unavailable = {'status': 'unavailable', 'reason': 'busy'}
        with patch.object(select_tests, 'ask', return_value=unavailable):
            code, output = self.run_main([], json.dumps(request()))
        self.assertEqual(code, 0)
        self.assertEqual(output['source'], 'mapped')

    def test_invalid_input_exits_with_two(self):
        for text in ('not json', '[]', json.dumps(request(tests='x'))):
            code, output = self.run_main([], text)
            self.assertEqual((code, output['status']), (2, 'invalid_request'))

    def test_unknown_or_invalid_required_ids_exit_with_two(self):
        for value in (['UI/Cart/missing'], 'UI/Cart/testAdd', [1], None):
            code, output = self.run_main([], json.dumps(request(required_ids=value)))
            self.assertEqual((code, output['status']), (2, 'invalid_request'), value)

    def test_overflowing_numbers_exit_with_two(self):
        for field in ('wide_floor', 'threshold', 'max_wait'):
            text = json.dumps(request()).replace('}', f', "{field}": 1e400}}')
            code, output = self.run_main([], text)
            self.assertEqual((code, output['status']), (2, 'invalid_request'), field)

    def test_arbitrary_field_values_never_end_in_a_traceback(self):
        rng = random.Random(7)
        junk = [None, True, 0, -1, 2.5, float('inf'), float('nan'), 10 ** 30, '', 'x', '{id!r}', '{:>99}',
                [], [1, 'a'], [[1]], [None], {}, {'files': 3}, {'files': [None]}, {'a': [None]}]

        def paths(node, prefix=()):
            found = [prefix]
            items = node.items() if isinstance(node, dict) else enumerate(node) if isinstance(node, list) else ()
            for key, child in items:
                found.extend(paths(child, prefix + (key,)))
            return found

        base = request()
        base['diff']['files'][0]['lines'] = [[1, 2]]
        base['tests'][0]['lines'] = [1, 2]
        outcomes = set()
        with patch.object(select_tests, 'ask', lambda client, payload, wait: reply(payload, {'testAdd': 0.9})):
            for _ in range(600):
                mutated = json.loads(json.dumps(base))
                target = rng.choice([p for p in paths(mutated) if p])
                parent = mutated
                for step in target[:-1]:
                    parent = parent[step]
                if rng.random() < 0.2 and isinstance(parent, dict):
                    del parent[target[-1]]
                else:
                    parent[target[-1]] = rng.choice(junk)
                code, output = self.run_main([], json.dumps(mutated))
                self.assertIn(code, (0, 2), mutated)
                self.assertTrue('source' in output or output.get('status') == 'invalid_request', mutated)
                outcomes.add(code)
        self.assertEqual(outcomes, {0, 2})

    def test_summarize_diff_prints_the_diff_object(self):
        code, output = self.run_main(['--summarize-diff'], DiffSummary.PATCH)
        self.assertEqual(code, 0)
        self.assertEqual(output['files'][1]['names'], ['Widget', 'Drawable'])

    def test_file_argument(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'request.json'
            path.write_text(json.dumps(request(tests=[])), encoding='utf-8')
            code, output = self.run_main([str(path)], '')
        self.assertEqual((code, output['source']), (0, 'none'))
        code, output = self.run_main(['/nonexistent/request.json'], '')
        self.assertEqual(code, 2)


if __name__ == '__main__':
    unittest.main()
