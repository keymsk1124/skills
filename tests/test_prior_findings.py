"""Exercise the prior-finding pre-check with local diffs and a mocked Decision client."""

import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'review-policy/scripts/check_prior_findings.py'
sys.path.insert(0, str(ROOT / 'review-policy/scripts'))
sys.path.insert(0, str(ROOT / 'decision-check/scripts'))
import check_prior_findings as pre
import decision_check


def hunk(start, old, new):
    return (f'@@ -{start},1 +{start},1 @@ context\n-{old}\n+{new}\n')


def file_diff(path, *hunks):
    return (f'diff --git a/{path} b/{path}\nindex 1111111..2222222 100644\n'
            f'--- a/{path}\n+++ b/{path}\n' + ''.join(hunks))


DIFF = (file_diff('lib/core.py', hunk(10, 'old ten', 'new ten'), hunk(200, 'old far', 'new far'))
        + file_diff('docs/guide.md', hunk(5, 'old doc', 'new doc')))


def findings():
    return [pre.Finding('F1', 'Core drops input.', 'lib/core.py:12', 'Keep the input.'),
            pre.Finding('F2', 'Guide is stale.', 'docs/guide.md', '')]


def answers(*choices):
    return {'status': 'ok', 'answers': {
        f'q{i}': {'choice': choice, 'confidence': confidence}
        for i, (choice, confidence) in enumerate(choices)}, 'usage': {'total_input_tokens': 10}}


class Parse(unittest.TestCase):
    def test_files_hunks_renames_and_binary(self):
        text = (file_diff('a.py', hunk(1, 'x', 'y'), hunk(50, 'p', 'q'))
                + 'diff --git a/old.md b/new.md\nsimilarity index 90%\nrename from old.md\nrename to new.md\n'
                + 'diff --git a/pic.png b/pic.png\nBinary files a/pic.png and b/pic.png differ\n'
                + 'diff --git a/gone.txt b/gone.txt\ndeleted file mode 100644\n--- a/gone.txt\n+++ /dev/null\n'
                + '@@ -1 +0,0 @@\n-bye\n')
        files = pre.parse_diff(text)
        self.assertEqual([f.path for f in files], ['a.py', 'new.md', 'pic.png', 'gone.txt'])
        self.assertEqual(len(files[0].hunks), 2)
        self.assertEqual(files[0].counts(), (2, 2))
        self.assertEqual(files[1].old_path, 'old.md')
        self.assertTrue(files[2].binary)
        self.assertEqual(files[3].path, 'gone.txt')
        self.assertTrue(files[0].header.startswith('diff --git a/a.py'))

    def test_removed_line_that_looks_like_a_header_stays_in_its_hunk(self):
        text = file_diff('a.md', '@@ -1,2 +1,1 @@\n--- a/not-a-header\n keep\n')
        files = pre.parse_diff(text)
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].counts(), (0, 1))

    def test_locations_accept_lines_ranges_lists_and_prose(self):
        found = pre.locations(pre.Finding('1', 's', '`docs/a.md:518・570`, ./src/b.ts:10-20, c.py'))
        self.assertEqual(found, [('docs/a.md', [(518, 518), (570, 570)]), ('src/b.ts', [(10, 20)]), ('c.py', [])])
        self.assertEqual(pre.locations(pre.Finding('1', 's', '.github/w.yml:3')), [('.github/w.yml', [(3, 3)])])
        self.assertEqual(pre.locations(pre.Finding('1', 's', 'the core module')), [])
        self.assertEqual(pre.locations(pre.Finding('1', 's', '表をtask-flow.mdへ。note.md:3の行')),
                         [('task-flow.md', []), ('note.md', [(3, 3)])])

    def test_selection_keeps_hunks_near_the_line_and_matches_path_suffixes(self):
        files = pre.parse_diff(DIFF)
        near_ten = pre.select(files, pre.Finding('1', 's', 'core.py:12'))
        self.assertEqual(near_ten, {0: {0}})
        self.assertEqual(pre.select(files, pre.Finding('1', 's', '/repo/lib/core.py:205')), {0: {1}})
        self.assertEqual(pre.select(files, pre.Finding('1', 's', 'lib/core.py')), {0: {0, 1}})
        self.assertEqual(pre.select(files, pre.Finding('1', 's', 'lib/core.py:100')), {0: {0, 1}})
        self.assertEqual(pre.select(files, pre.Finding('1', 's', 'other.py:1')), {})

    def test_load_findings_validates_shape(self):
        loaded = pre.load_findings(json.dumps({'findings': [
            {'id': 1, 'summary': ' S ', 'location': ['a.py:1', 'b.py'], 'fix': 'F'}]}))
        self.assertEqual(loaded, [pre.Finding('1', 'S', 'a.py:1, b.py', 'F')])
        for bad in ('[]', '{}', '"x"', '[1]', '[{"summary": "s"}]', '[{"id": "a"}]',
                    '[{"id": "a", "summary": "s"}, {"id": "a", "summary": "t"}]',
                    '[{"id": "a", "summary": "s", "location": 3}]'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pre.load_findings(bad)


class Check(unittest.TestCase):
    @patch.object(pre, 'ask')
    def test_whole_diff_goes_in_one_request_with_a_choice_per_finding(self, ask):
        ask.return_value = answers(('resolved', 0.97), ('partial', 0.95))
        result = pre.check(findings(), DIFF, label='aaa..bbb')
        ask.assert_called_once()
        payload = ask.call_args.args[0]
        self.assertEqual(ask.call_args.kwargs, {'max_wait': pre.MAX_WAIT})
        self.assertEqual(payload['purpose'], 'prior-findings')
        self.assertIn('Diff aaa..bbb', payload['input'])
        self.assertIn('new far', payload['input'])
        self.assertIn('new doc', payload['input'])
        self.assertNotIn('narrowed', payload['input'])
        self.assertNotIn('omits', payload['questions']['q0']['instructions'])
        first = payload['questions']['q0']
        self.assertEqual(first['type'], 'choice')
        self.assertEqual(sorted(first['criteria']), ['cannot_tell', 'partial', 'resolved', 'unresolved'])
        for text in ('F1', 'Core drops input.', 'lib/core.py:12', 'Keep the input.'):
            self.assertIn(text, first['instructions'])
        self.assertNotIn('Suggested fix', payload['questions']['q1']['instructions'])
        self.assertEqual(result, {
            'status': 'ok', 'threshold': 0.9, 'requests': 1, 'send_back': [],
            'findings': [{'id': 'F1', 'verdict': 'resolved', 'confidence': 0.97},
                         {'id': 'F2', 'verdict': 'partial', 'confidence': 0.95}]})

    @patch.object(pre, 'ask')
    def test_verdicts_follow_threshold_and_cannot_tell(self, ask):
        three = findings() + [pre.Finding('F3', 'Third.', 'lib/core.py')]
        ask.return_value = answers(('unresolved', 0.95), ('resolved', 0.6), ('cannot_tell', 0.99))
        result = pre.check(three, DIFF)
        self.assertEqual(result['send_back'], ['F1'])
        self.assertEqual(result['findings'][0], {'id': 'F1', 'verdict': 'unresolved', 'confidence': 0.95})
        self.assertEqual(result['findings'][1], {'id': 'F2', 'verdict': 'undetermined',
                                                 'reason': 'low_confidence', 'choice': 'resolved',
                                                 'confidence': 0.6})
        self.assertEqual(result['findings'][2]['reason'], 'cannot_tell')
        ask.return_value = answers(('unresolved', 0.8), ('resolved', 0.8), ('partial', 0.8))
        result = pre.check(three, DIFF, threshold=0.75)
        self.assertEqual(result['send_back'], ['F1'])
        self.assertEqual(result['threshold'], 0.75)

    @patch.object(pre, 'ask')
    def test_large_diff_is_narrowed_and_findings_share_requests_within_the_limit(self, ask):
        extra = pre.Finding('F3', 'Third.', 'docs/guide.md:5')
        ask.side_effect = lambda payload, max_wait=None: answers(*[('resolved', 0.99)] * len(payload['questions']))
        with patch.object(pre, 'fits', side_effect=lambda p: not ('new ten' in p['input'] and 'new doc' in p['input'])):
            result = pre.check(findings() + [extra], DIFF, label='a..b')
        self.assertEqual(result['requests'], 2)
        first, second = (call.args[0] for call in ask.call_args_list)
        self.assertIn('narrowed to the findings', first['input'])
        self.assertIn('new ten', first['input'])
        self.assertNotIn('new far', first['input'])
        self.assertIn('Other changed files, not shown: docs/guide.md (+1 -1)', first['input'])
        self.assertEqual(len(first['questions']), 1)
        self.assertIn('Answer cannot_tell when the fix could lie in what is omitted', first['questions']['q0']['instructions'])
        self.assertEqual(len(second['questions']), 2)
        self.assertIn('new doc', second['input'])
        self.assertEqual([e['verdict'] for e in result['findings']], ['resolved'] * 3)

    @patch.object(pre, 'ask')
    def test_findings_that_cannot_be_shown_are_undetermined_when_narrowed(self, ask):
        ask.side_effect = lambda payload, max_wait=None: answers(('resolved', 0.99))
        crowd = [pre.Finding('A', 'Big.', 'lib/core.py'),
                 pre.Finding('B', 'No location.', 'the core module'),
                 pre.Finding('C', 'Elsewhere.', 'other/file.py:3'),
                 pre.Finding('D', 'Small.', 'docs/guide.md')]
        with patch.object(pre, 'fits', side_effect=lambda p: 'new ten' not in p['input'] and 'new far' not in p['input']):
            result = pre.check(crowd, DIFF)
        self.assertEqual({e['id']: e.get('reason', e['verdict']) for e in result['findings']},
                         {'A': 'diff_too_large', 'B': 'no_location', 'C': 'location_not_in_diff', 'D': 'resolved'})
        self.assertEqual(ask.call_count, 1)
        self.assertEqual(list(ask.call_args.args[0]['questions']), ['q0'])

    @patch.object(pre, 'ask')
    def test_decision_failure_stops_requests_and_returns_undetermined(self, ask):
        ask.return_value = {'status': 'unavailable', 'reason': 'missing_key'}
        with patch.object(pre, 'fits', side_effect=lambda p: len(p['questions']) == 1):
            result = pre.check(findings(), DIFF)
        self.assertEqual(ask.call_count, 1)
        self.assertEqual(result['status'], 'unavailable')
        self.assertEqual(result['reason'], 'missing_key')
        self.assertEqual(result['send_back'], [])
        self.assertEqual([(e['verdict'], e['reason']) for e in result['findings']],
                         [('undetermined', 'missing_key')] * 2)

    @patch.object(pre, 'ask')
    def test_split_required_marks_only_that_request_too_large(self, ask):
        ask.side_effect = [{'status': 'unavailable', 'reason': 'split_required'}, answers(('resolved', 0.99))]
        with patch.object(pre, 'fits', side_effect=lambda p: len(p['questions']) == 1):
            result = pre.check(findings(), DIFF)
        self.assertEqual(ask.call_count, 2)
        self.assertEqual(result['status'], 'ok')
        self.assertEqual([e.get('reason', e['verdict']) for e in result['findings']],
                         ['diff_too_large', 'resolved'])

    @patch.object(pre, 'ask')
    def test_empty_diff_and_missing_client_make_no_request(self, ask):
        for diff in ('', '\n'):
            result = pre.check(findings(), diff)
            self.assertEqual((result['status'], result['reason']), ('unavailable', 'empty_diff'))
        with patch.object(pre, 'client', return_value=None):
            result = pre.check(findings(), DIFF)
        self.assertEqual(result['reason'], 'missing_client')
        ask.assert_not_called()

    @patch.object(pre, 'ask')
    def test_secrets_binary_and_generated_files_are_never_sent(self, ask):
        ask.return_value = answers(('resolved', 0.99))
        secret = 'sk-' + 'a1B2c3D4e5F6g7H8i9J0'
        diff = (DIFF + file_diff('config/app.py', hunk(1, 'key = ""', f'key = "{secret}"'))
                + file_diff('deploy/.env', hunk(1, 'A=1', 'A=2'))
                + file_diff('pnpm-lock.yaml', hunk(1, 'x', 'y'))
                + 'diff --git a/pic.png b/pic.png\nBinary files a/pic.png and b/pic.png differ\n')
        crowd = [pre.Finding('F1', 'Core.', 'lib/core.py:12'), pre.Finding('S1', 'Key.', 'config/app.py:1'),
                 pre.Finding('S2', 'Env.', 'deploy/.env'), pre.Finding('S3', 'Image.', 'pic.png')]
        result = pre.check(crowd, diff)
        sent = json.dumps(ask.call_args.args[0])
        for hidden in (secret, 'A=2', '+y'):
            self.assertNotIn(hidden, sent)
        self.assertIn('config/app.py (sensitive, not shown)', sent)
        self.assertIn('deploy/.env (sensitive, not shown)', sent)
        self.assertIn('pnpm-lock.yaml (generated, not shown)', sent)
        self.assertIn('pic.png (binary, not shown)', sent)
        self.assertEqual(len(ask.call_args.args[0]['questions']), 1)
        self.assertIn('omits some changed files', ask.call_args.args[0]['questions']['q0']['instructions'])
        self.assertEqual([e.get('reason', e['verdict']) for e in result['findings']],
                         ['resolved', 'omitted_file', 'omitted_file', 'omitted_file'])


class Command(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.findings = self.dir / 'findings.json'
        self.findings.write_text(json.dumps([{'id': 'F1', 'summary': 'Core drops input.',
                                              'location': 'src/core.py:2', 'fix': 'Keep it.'}]))

    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = pre.main(list(args))
        return code, json.loads(out.getvalue())

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.dir), '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                               *args], check=True, capture_output=True, text=True).stdout.strip()

    @patch.object(pre, 'ask')
    def test_diff_comes_from_a_commit_range(self, ask):
        self.git('init', '-q')
        (self.dir / 'src').mkdir()
        (self.dir / 'src/core.py').write_text('a\nb = 1\nc\n')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'one')
        base = self.git('rev-parse', 'HEAD')
        (self.dir / 'src/core.py').write_text('a\nb = 2\nc\n')
        self.git('commit', '-q', '-am', 'two')
        head = self.git('rev-parse', 'HEAD')
        ask.return_value = answers(('unresolved', 0.96))
        code, result = self.run_main('--findings', str(self.findings), '--repo', str(self.dir),
                                     '--base', base, '--head', head)
        self.assertEqual((code, result['status'], result['send_back']), (0, 'ok', ['F1']))
        sent = ask.call_args.args[0]['input']
        self.assertIn(f'Diff {base}..{head}', sent)
        self.assertIn('-b = 1\n+b = 2', sent)
        self.assertEqual(ask.call_args.kwargs['max_wait'], 30)

    @patch.object(pre, 'ask')
    def test_diff_file_and_options(self, ask):
        diff = self.dir / 'change.diff'
        diff.write_text(file_diff('src/core.py', hunk(2, 'a', 'b')))
        ask.return_value = answers(('resolved', 0.7))
        code, result = self.run_main('--findings', str(self.findings), '--diff', str(diff),
                                     '--threshold', '0.6', '--max-wait', '5')
        self.assertEqual((code, result['findings'][0]['verdict']), (0, 'resolved'))
        self.assertEqual(ask.call_args.kwargs['max_wait'], 5)

    @patch.object(pre, 'ask')
    def test_bad_inputs_return_undetermined_without_requests(self, ask):
        bad = self.dir / 'bad.json'
        bad.write_text('{')
        code, result = self.run_main('--findings', str(bad), '--diff', str(self.dir / 'x.diff'))
        self.assertEqual((code, result['reason'], result['findings']), (1, 'invalid_findings', []))
        code, result = self.run_main('--findings', str(self.findings), '--diff', str(self.dir / 'missing.diff'))
        self.assertEqual((code, result['reason'], result['send_back']), (1, 'diff_error', []))
        self.assertEqual(result['findings'][0]['verdict'], 'undetermined')
        for revisions in (('--base', 'nope', '--head', 'nope'), ('--base=--output=x', '--head', 'HEAD')):
            code, result = self.run_main('--findings', str(self.findings), '--repo', str(self.dir), *revisions)
            self.assertEqual((code, result['reason']), (1, 'diff_error'))
        for args in (('--base', 'a'), ('--diff', 'x', '--threshold', '2'), ('--diff', 'x', '--max-wait', '-1')):
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                pre.main(['--findings', str(self.findings), *args])
        ask.assert_not_called()


class Integration(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.env = {'HOME': temp.name, 'GEMINI_API_KEY': 'private-key',
                    'DECISION_CHECK_STATE': str(self.dir / 'state.db'),
                    'DECISION_CHECK_LOG': str(self.dir / 'calls.jsonl'), 'DECISION_CHECK_MAX_WAIT': '120'}

    def test_request_reaches_the_client_in_its_documented_shape(self):
        reply = io.BytesIO(json.dumps({
            'answers': {'q0': {'type': 'choice', 'choice': 'resolved', 'confidence': 0.97},
                        'q1': {'type': 'choice', 'choice': 'unresolved', 'confidence': 0.91}},
            'usage': {'total_input_tokens': 321}}).encode())
        with patch.dict(os.environ, self.env), \
                patch.object(decision_check.request, 'urlopen') as http:
            http.return_value = reply
            result = pre.check(findings(), DIFF, label='a..b')
        sent = json.loads(http.call_args.args[0].data)
        self.assertEqual(sent['model'], 'gemini-decision-2')
        self.assertEqual(sorted(sent['questions']), ['q0', 'q1'])
        self.assertEqual(sent['questions']['q0']['criteria'], pre.OPTIONS)
        self.assertEqual(result['send_back'], ['F2'])
        record = json.loads((self.dir / 'calls.jsonl').read_text().splitlines()[0])
        self.assertEqual(record['purpose'], 'prior-findings')
        self.assertNotIn('new far', json.dumps(record))

    def test_script_reports_unavailable_without_a_network_call(self):
        findings_file = self.dir / 'findings.json'
        findings_file.write_text(json.dumps([{'id': 'F1', 'summary': 'S', 'location': 'lib/core.py'}]))
        diff = self.dir / 'change.diff'
        diff.write_text(DIFF)
        env = {**os.environ, **self.env, 'DECISION_CHECK_MAX_WAIT': 'nan'}
        run = subprocess.run([sys.executable, str(SCRIPT), '--findings', str(findings_file), '--diff', str(diff)],
                             env=env, capture_output=True, text=True)
        self.assertEqual(run.returncode, 1, run.stderr)
        result = json.loads(run.stdout)
        self.assertEqual((result['status'], result['reason']), ('unavailable', 'invalid_max_wait'))
        self.assertEqual(result['findings'][0]['verdict'], 'undetermined')


if __name__ == '__main__':
    unittest.main()
