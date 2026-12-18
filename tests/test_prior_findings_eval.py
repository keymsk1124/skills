"""Exercise the prior-finding evaluation harness with a temporary repository and mocked answers."""

import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'review-policy/scripts'))
sys.path.insert(0, str(ROOT / 'decision-check/scripts'))
import check_prior_findings as pre
import eval_prior_findings as ev


def reply(*pairs):
    return {'answers': {f'q{i}': {'choice': c, 'confidence': p} for i, (c, p) in enumerate(pairs)},
            'usage': {'total_input_tokens': 5}}


class Evaluate(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.repo = self.dir / 'repo'
        self.repo.mkdir()
        self.git('init', '-q')
        (self.repo / 'a.py').write_text('x = 1\n')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'one')
        self.base = self.git('rev-parse', 'HEAD')
        (self.repo / 'a.py').write_text('x = 2\n')
        self.git('commit', '-q', '-am', 'two')
        self.head = self.git('rev-parse', 'HEAD')
        self.cases = self.dir / 'cases.jsonl'
        self.cases.write_text(json.dumps({
            'id': 'c1', 'repo': str(self.repo), 'base': self.base, 'head': self.head,
            'findings': [{'id': 'F1', 'summary': 'x is wrong', 'location': 'a.py:1'},
                         {'id': 'F2', 'summary': 'y is wrong', 'location': 'a.py'},
                         {'id': 'F3', 'summary': 'unscored', 'location': 'a.py'}],
            'expected': {'F1': 'resolved', 'F2': 'partial'}}) + '\n')
        self.cache = self.dir / 'cache.json'

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.repo), '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                               *args], check=True, capture_output=True, text=True).stdout.strip()

    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            ev.main([str(self.cases), '--cache', str(self.cache), *args])
        return json.loads(out.getvalue())

    @patch.object(pre, 'ask')
    def test_scores_agreement_and_reuses_the_cache_across_thresholds_and_runs(self, ask):
        ask.return_value = reply(('resolved', 0.95), ('unresolved', 0.7), ('resolved', 0.99))
        report = self.run_main('--thresholds', '0.6,0.9')
        self.assertEqual(ask.call_count, 1)
        self.assertEqual(report['requests'], {'sent': 1, 'from_cache': 1, 'blocked_by_limit': 0, 'would_send': 0})
        loose, strict = report['by_threshold']['0.6'], report['by_threshold']['0.9']
        self.assertEqual((loose['findings'], loose['determined'], loose['agreement']), (2, 2, 0.5))
        self.assertEqual(loose['send_back'], {'count': 1, 'recorded_unresolved': 0, 'recorded_partial': 1,
                                              'recorded_resolved': 0})
        self.assertEqual(loose['confusion'], {'resolved': {'resolved': 1, 'partial': 0, 'unresolved': 0},
                                              'partial': {'resolved': 0, 'partial': 0, 'unresolved': 1}})
        self.assertEqual((strict['determined'], strict['undetermined'], strict['agreement']),
                         (1, {'low_confidence': 1}, 1.0))
        self.assertEqual(strict['agreement_over_all_findings'], 0.5)
        self.assertEqual(strict['not_resolved_not_sent_back'], 1)
        self.assertNotIn('x is wrong', self.cache.read_text())
        self.run_main()
        self.assertEqual(ask.call_count, 1)

    @patch.object(pre, 'ask')
    def test_call_limit_and_dry_run_never_exceed_the_quota(self, ask):
        report = self.run_main('--max-calls', '0')
        ask.assert_not_called()
        self.assertEqual(report['requests']['blocked_by_limit'], 3)
        self.assertEqual(report['by_threshold']['0.9']['undetermined'], {'call_limit': 2})
        self.assertFalse(self.cache.exists())
        report = self.run_main('--dry-run')
        ask.assert_not_called()
        self.assertEqual(report['requests'], {'sent': 0, 'from_cache': 0, 'blocked_by_limit': 0, 'would_send': 1})
        self.assertFalse(self.cache.exists())

    @patch.object(pre, 'ask')
    def test_reverse_control_swaps_the_range_and_expects_unresolved(self, ask):
        ask.return_value = reply(('unresolved', 0.95), ('resolved', 0.95), ('unresolved', 0.95))
        report = self.run_main('--reverse', '--thresholds', '0.9')
        sent = ask.call_args.args[0]['input']
        self.assertIn(f'Diff {self.head}..{self.base}', sent)
        self.assertIn('-x = 2\n+x = 1', sent)
        self.assertEqual(report['mode'], 'reverse')
        only = report['by_threshold']['0.9']
        self.assertEqual((only['findings'], only['agreement']), (3, 0.667))
        self.assertEqual(only['send_back']['recorded_unresolved'], 2)

    @patch.object(pre, 'ask')
    def test_unreadable_range_is_scored_as_undetermined(self, ask):
        self.cases.write_text(self.cases.read_text().replace(self.head, 'f' * 40))
        report = self.run_main('--thresholds', '0.9')
        ask.assert_not_called()
        self.assertEqual(report['by_threshold']['0.9']['undetermined'], {'diff_error': 2})


if __name__ == '__main__':
    unittest.main()
