"""Contract tests; probe_video is mocked and does not validate real media."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import generation_review as review

WORK = Path(__file__).resolve().parents[5] / 'generation-review-tests'


class GenerationReviewTest(unittest.TestCase):
    def setUp(self):
        WORK.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=WORK)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.mock = patch.object(review, 'probe_video', return_value={'duration': 5.0})
        self.mock.start()
        self.addCleanup(self.mock.stop)
        self.video = self.make('video.mp4')
        self.frame = self.make('frame.png')
        self.decision = self.make('decision.txt')
        self.map = {'protocol': 'remake-source-map/1', 'project_id': 'p', 'entries': [
            {'id': 'e1', 'execution_mode': 'source_transfer', 'shots': [
                {'target': 'seg/shot01', 'source_shot_id': 's1'}]},
            {'id': 'e2', 'execution_mode': 'redesign', 'decision': self.ref(self.decision), 'shots': [
                {'target': 'seg/shot02', 'source_shot_id': None}]}]}
        self.map_path = self.root / 'map.json'
        self.save_map()
        checks = {name: {'status': 'pass', 'observation': '已对照动作细节'} for name in review.CHECKS}
        self.unit = {'file': self.ref(self.video), 'source_comparison': {
            'protocol': 'remake-generated-comparison/1', 'project_id': 'p', 'reviewer': 'editor',
            'source_map': self.ref(self.map_path), 'video': self.ref(self.video), 'items': [
                {'target': 'seg/shot01', 'source_shot_id': 's1', 'output_span': {'start': 0, 'end': 2},
                 'checks': copy.deepcopy(checks), 'evidence': [self.ref(self.frame)]},
                {'target': 'seg/shot02', 'source_shot_id': None, 'output_span': {'start': 2, 'end': 5},
                 'checks': copy.deepcopy(checks), 'evidence': [self.ref(self.frame)]}]}}
        self.cap_evidence = self.make('capability.txt')
        self.request_evidence = self.make('request.txt')
        self.plan = {'mode': 'required', 'purpose': 'motion', 'file': self.ref(self.video),
                     'capability': {'status': 'verified_supported', 'model_id': 'model-a',
                                    'evidence': self.ref(self.cap_evidence)}}
        self.actual = {'status': 'native_bound', 'file': self.ref(self.video), 'model_id': 'model-a',
                       'native_id': 'node-1', 'native_node_verified': True,
                       'request_evidence': self.ref(self.request_evidence)}

    def make(self, name):
        path = self.root / name
        path.write_bytes(name.encode())
        return path

    def ref(self, path):
        return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}

    def save_map(self):
        self.map_path.write_text(json.dumps(self.map), encoding='utf-8')

    def validate(self, required=True):
        return review.validate_comparison(self.unit, self.root, project_id='p', source_map=self.map,
            source_map_path=self.map_path, targets=['seg/shot01', 'seg/shot02'], video_path=self.video, required=required)

    def test_complete_and_legacy(self):
        result = self.validate()
        self.assertEqual(result['status'], 'PASS')
        self.assertFalse(result['content_review_performed'])
        self.assertIn(str(self.frame.resolve()), result['files'])
        del self.unit['source_comparison']
        self.assertEqual(self.validate(False)['status'], 'LEGACY_UNVERIFIED')
        with self.assertRaisesRegex(ValueError, 'REQUIRED'):
            self.validate()

    def test_wrong_or_missing_targets_and_wrong_shot(self):
        for change in ('wrong_target', 'missing', 'wrong_shot'):
            with self.subTest(change=change):
                original = copy.deepcopy(self.unit)
                items = self.unit['source_comparison']['items']
                if change == 'wrong_target': items[0]['target'] = 'seg/shot03'
                elif change == 'missing': items.pop()
                else: items[0]['source_shot_id'] = 'wrong'
                with self.assertRaises(ValueError): self.validate()
                self.unit = original

    def test_changed_map_and_evidence_bytes(self):
        self.map_path.write_text(self.map_path.read_text() + ' ', encoding='utf-8')
        with self.assertRaises(ValueError): self.validate()
        self.unit['source_comparison']['source_map'] = self.ref(self.map_path)
        self.validate()
        self.frame.write_bytes(b'changed')
        with self.assertRaises(ValueError): self.validate()

    def test_order_and_nonoverlap_with_optional_gap(self):
        items = self.unit['source_comparison']['items']
        items[1]['output_span']['start'] = 2.5
        self.assertEqual(self.validate()['status'], 'PASS')
        items.reverse()
        with self.assertRaisesRegex(ValueError, 'COVERAGE_INVALID'): self.validate()
        items.reverse()
        for span in ({'start': 1, 'end': 3}, {'start': 0, 'end': 2}):
            items[1]['output_span'] = span
            with self.assertRaisesRegex(ValueError, 'SPAN_INVALID'): self.validate()
        with self.assertRaisesRegex(ValueError, 'TARGETS_INVALID'):
            review.validate_comparison(self.unit, self.root, project_id='p', source_map=self.map,
                source_map_path=self.map_path, targets={'seg/shot01', 'seg/shot02'}, video_path=self.video)

    def test_load_from_other_directories_ignores_fake_global_module(self):
        script = Path(review.__file__).resolve()
        source = script.with_name('source_evidence.py')
        code = """import importlib.util, pathlib, sys, types
fake = types.ModuleType('source_evidence')
fake.probe_video = lambda *args: 'wrong'
fake.number = fake.valid_ref = fake.probe_video
sys.modules['source_evidence'] = fake
spec = importlib.util.spec_from_file_location('loaded_review', sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
assert pathlib.Path(module.probe_video.__code__.co_filename).resolve() == pathlib.Path(sys.argv[2]).resolve()
assert sys.modules['source_evidence'] is fake
"""
        for name in ('first', 'second'):
            cwd = self.root / name
            cwd.mkdir()
            (cwd / 'source_evidence.py').write_text("raise RuntimeError('wrong module')", encoding='utf-8')
            result = subprocess.run([sys.executable, '-I', '-B', '-c', code, str(script), str(source)],
                                    cwd=cwd, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
    def test_video_map_and_current_receipt_are_bound(self):
        self.unit['source_comparison']['video'] = self.ref(self.make('substitute.mp4'))
        with self.assertRaisesRegex(ValueError, 'VIDEO_MISMATCH'): self.validate()
        self.unit['source_comparison']['video'] = self.ref(self.video)
        changed = copy.deepcopy(self.map)
        changed['entries'][0]['shots'][0]['source_shot_id'] = 'different'
        self.map_path.write_text(json.dumps(changed), encoding='utf-8')
        self.unit['source_comparison']['source_map'] = self.ref(self.map_path)
        with self.assertRaisesRegex(ValueError, 'MAP_MISMATCH'): self.validate()
    def test_invalid_spans_and_unfinished_checks(self):
        for span in ({'start': 0, 'end': 5.001}, {'start': True, 'end': 2}, {'start': 2, 'end': 2}):
            self.unit['source_comparison']['items'][0]['output_span'] = span
            with self.assertRaisesRegex(ValueError, 'SPAN_INVALID'): self.validate()
        self.unit['source_comparison']['items'][0]['output_span'] = {'start': 0, 'end': 2}
        for status in ('pending', 'fail'):
            self.unit['source_comparison']['items'][0]['checks']['action']['status'] = status
            with self.assertRaisesRegex(ValueError, 'CHECK_INVALID'): self.validate()

    def test_allowed_change_requires_current_redesign_decision(self):
        items = self.unit['source_comparison']['items']
        change = {'status': 'allowed_change', 'observation': '依据当前设计调整', 'decision': self.ref(self.decision)}
        items[0]['checks']['action'] = change
        with self.assertRaisesRegex(ValueError, 'CHANGE_NOT_AUTHORIZED'): self.validate()
        items[0]['checks']['action'] = {'status': 'pass', 'observation': '对照一致'}
        items[1]['checks']['action'] = change
        self.assertIn(str(self.decision.resolve()), self.validate()['files'])
        items[1]['checks']['action']['decision'] = self.ref(self.make('other.txt'))
        with self.assertRaisesRegex(ValueError, 'DECISION_MISMATCH'): self.validate()

    def test_temporal_required_and_unverified_capability(self):
        result = review.validate_temporal_reference(self.plan, self.actual, self.root, self.root)
        self.assertEqual(result['status'], 'NATIVE_BOUND_DECLARED')
        self.assertFalse(result['platform_verified_by_checker'])
        self.assertIn(str(self.request_evidence.resolve()), result['files'])
        for status in ('unknown', 'unsupported', 'pending'):
            self.plan['capability']['status'] = status
            with self.assertRaisesRegex(ValueError, 'CAPABILITY_UNVERIFIED'):
                review.validate_temporal_reference(self.plan, self.actual, self.root, self.root)

    def test_temporal_false_or_missing_native_and_mismatched_file(self):
        for field, value in [('native_id', ''), ('native_node_verified', False), ('model_id', 'other'),
                             ('request_evidence', None), ('file', self.ref(self.make('other.mp4')))]:
            with self.subTest(field=field):
                actual = dict(self.actual, **{field: value})
                with self.assertRaises(ValueError):
                    review.validate_temporal_reference(self.plan, actual, self.root, self.root)

    def test_temporal_analysis_is_not_binding(self):
        self.plan['mode'] = 'analysis_only'
        self.assertEqual(review.validate_temporal_reference(self.plan, None, self.root, self.root)['status'], 'ANALYSIS_ONLY')
        with self.assertRaisesRegex(ValueError, 'ANALYSIS_ONLY'):
            review.validate_temporal_reference(self.plan, self.actual, self.root, self.root)
        review.validate_temporal_reference(self.plan, {'status': 'analysis_only', 'file': self.ref(self.video)}, self.root, self.root)
        with self.assertRaisesRegex(ValueError, 'FILE_MISMATCH'):
            review.validate_temporal_reference(self.plan, {'status': 'analysis_only', 'file': self.ref(self.make('different.mp4'))}, self.root, self.root)
        with self.assertRaisesRegex(ValueError, 'ANALYSIS_ONLY'):
            review.validate_temporal_reference(self.plan, {'status': 'analysis_only', 'native_id': 'node'}, self.root, self.root)
        self.assertEqual(review.validate_temporal_reference(None, None, self.root, self.root)['status'], 'NOT_PLANNED')
        with self.assertRaisesRegex(ValueError, 'UNPLANNED'):
            review.validate_temporal_reference(None, self.actual, self.root, self.root)


if __name__ == '__main__':
    unittest.main()




