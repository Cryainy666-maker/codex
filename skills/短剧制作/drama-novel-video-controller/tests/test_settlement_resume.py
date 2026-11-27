import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'controller.py'
spec = importlib.util.spec_from_file_location('settlement_controller', SCRIPT)
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


class SettlementResumeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        (self.root / 'work').mkdir()
        self.evidence = self.make_ref('receipt.txt', 'first receipt')
        self.other_evidence = self.make_ref('other.txt', 'another screenshot')
        self.state = {'project_id': 'fixture', 'project_root': str(self.root), 'controller_schema': 'novel-video/1', 'paused': False,
                      'finished': None, 'settings': {}, 'claims': {}, 'reservations': {},
                      'bindings': {}, 'raw': {}, 'modules': {}, 'sequence': 0}

    def make_ref(self, name, content):
        path = self.root / name
        path.write_text(content, encoding='utf8')
        return {'path': str(path), 'sha256': c.digest(path)}

    def reserve(self, name, kind='image'):
        self.state['reservations'][name] = {'kind': kind, 'logical_id': name, 'status': 'reserved',
                                             'amount': '10', 'charged': None}

    def data(self, name, task_id=123, evidence=None, status='succeeded', charged='10'):
        return {'reservation_id': name, 'task_id': task_id, 'task_evidence': evidence or self.evidence,
                'status': status, 'charged': charged}

    def test_replay_preserves_review_and_checks_result_amount_and_evidence(self):
        self.reserve('a')
        c.execute(self.state, 'resolve', self.data('a'))
        self.state['reservations']['a']['quality_status'] = 'adopted'
        before = copy.deepcopy(self.state)
        result = c.execute(self.state, 'resolve', self.data('a', task_id='123', charged='10.00'))
        self.assertTrue(result['replayed'])
        self.assertEqual(self.state, before)
        self.assertIs(type(self.state['reservations']['a']['task_id']), int)
        for override in ({'task_id': '124'}, {'charged': '9'}, {'status': 'failed'},
                         {'evidence': self.other_evidence}):
            with self.subTest(override=override), self.assertRaisesRegex(ValueError, 'SETTLEMENT_CONFLICT'):
                c.execute(self.state, 'resolve', self.data('a', **override))
        self.assertEqual(self.state, before)

    def test_other_reservation_same_task_conflicts_even_with_new_screenshot(self):
        self.reserve('a')
        self.reserve('b', kind='video')
        c.execute(self.state, 'resolve', self.data('a'))
        before = copy.deepcopy(self.state)
        for evidence in (self.evidence, self.other_evidence):
            with self.assertRaisesRegex(ValueError, 'TASK_ALREADY_SETTLED'):
                c.execute(self.state, 'resolve', self.data('b', task_id='123', evidence=evidence))
        self.assertEqual(self.state, before)
        c.execute(self.state, 'resolve', self.data('b', task_id='124'))
        self.assertEqual(self.state['reservations']['b']['task_id'], '124')

    def test_old_duplicate_entries_are_not_changed_by_replay(self):
        self.reserve('a')
        c.execute(self.state, 'resolve', self.data('a'))
        self.state['reservations']['b'] = copy.deepcopy(self.state['reservations']['a'])
        before = copy.deepcopy(self.state)
        self.assertTrue(c.execute(self.state, 'resolve', self.data('a'))['replayed'])
        self.assertEqual(self.state, before)

    def test_missing_historical_task_id_does_not_match_a_string(self):
        self.state['reservations']['old'] = {'status': 'failed', 'charged': '1'}
        self.reserve('new')
        c.execute(self.state, 'resolve', self.data('new', task_id='None'))
        self.assertEqual(self.state['reservations']['new']['task_id'], 'None')

    def test_platform_allows_evidenced_nonvideo_history_only(self):
        platform = {'platform_kind': 'dreama', 'platform_project_id': 'new-project'}
        self.reserve('a')
        c.execute(self.state, 'resolve', self.data('a', status='failed'))
        before = copy.deepcopy(self.state)
        self.assertEqual(c.execute(self.state, 'platform', platform)['platform_project_id'], 'new-project')
        self.assertEqual(self.state['reservations'], before['reservations'])
        with self.assertRaisesRegex(ValueError, 'PLATFORM_ALREADY_BOUND_OR_PROJECT_ACTIVE'):
            c.execute(self.state, 'platform', platform)
        for change in ('claim', 'open', 'video', 'hd', 'binding', 'raw', 'missing_evidence'):
            self.state = copy.deepcopy(before)
            if change == 'claim': self.state['claims']['agent'] = {'phase': 'creative'}
            if change == 'open': self.state['reservations']['a']['status'] = 'reserved'
            if change in ('video', 'hd'): self.state['reservations']['a']['kind'] = change
            if change in ('binding', 'raw'): self.state[change if change == 'raw' else 'bindings']['segment'] = {'prior': True}
            if change == 'missing_evidence': self.state['reservations']['a'].pop('task_evidence')
            expected = 'FILE_REFERENCE_REQUIRED' if change == 'missing_evidence' else 'PLATFORM_ALREADY_BOUND_OR_PROJECT_ACTIVE'
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, expected):
                c.execute(self.state, 'platform', platform)

    def test_platform_requires_traceable_task_id_in_historical_settlement(self):
        self.reserve('old')
        c.execute(self.state, 'resolve', self.data('old'))
        for bad_id in ('   ', None, False, True, [], 0):
            self.state['reservations']['old']['task_id'] = bad_id
            before = copy.deepcopy(self.state)
            with self.subTest(task_id=bad_id), self.assertRaisesRegex(ValueError, 'SETTLED_TASK_EVIDENCE_REQUIRED'):
                c.execute(self.state, 'platform', {'platform_kind': 'dreama', 'platform_project_id': 'new-project'})
            self.assertEqual(self.state, before)

    def test_cli_replay_does_not_write_another_event(self):
        self.reserve('a')
        state_path = self.root / 'work' / 'novel-video.json'
        data_path = self.root / 'request.json'
        state_path.write_text(json.dumps(self.state), encoding='utf8')
        data_path.write_text(json.dumps(self.data('a')), encoding='utf8')
        argv = ['resolve', '--root', str(self.root), '--data', str(data_path)]
        with redirect_stdout(StringIO()): self.assertEqual(c.main(argv), 0)
        first_state = state_path.read_bytes()
        records = self.root / 'work' / 'novel-video-records'
        first_events = sorted(p.name for p in records.iterdir())
        with redirect_stdout(StringIO()) as output: self.assertEqual(c.main(argv), 0)
        self.assertTrue(json.loads(output.getvalue())['replayed'])
        self.assertEqual(state_path.read_bytes(), first_state)
        self.assertEqual(sorted(p.name for p in records.iterdir()), first_events)
        self.assertEqual(len(first_events), 1)


if __name__ == '__main__':
    unittest.main()
