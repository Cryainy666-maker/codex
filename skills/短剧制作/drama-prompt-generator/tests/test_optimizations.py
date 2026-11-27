"""SYNTHETIC controls for annotate / boundary append-only / task upgrade. Not media acceptance."""
import json
import tempfile
import unittest
from pathlib import Path

from test_workflow import Fixture, w
from production_contract import triad_bundle, append_only_extension


class OptimizationCommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='optimization-')
        self.root = Path(self.tmp.name)
        self.f = Fixture(self.root / 'fixture')
        self.seg = self.f.b['segments'][0]

    def tearDown(self):
        self.tmp.cleanup()

    def patch_file(self, payload):
        path = self.root / 'patch.json'
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
        return path

    def test_annotate_preview_does_not_write(self):
        before = json.dumps(self.f.b, sort_keys=True)
        patch = self.patch_file({'segments': {self.f.b['segments'][1]['id']: {'shots': {
            '1': {'performance_prefix': '紧张，嘴唇微启；', 'sfx_append': '（嗒）'}}}}})
        result = w.apply_annotations(self.f.pp, patch, write_changes=False)
        self.assertEqual(result['status'], 'ANNOTATION_PREVIEW_NOT_WRITTEN')
        self.assertGreaterEqual(result['performance_prefix'], 0)
        after = json.dumps(w.load(self.f.pp.parent / 'batch.json'), sort_keys=True)
        self.assertEqual(before, after)

    def test_annotate_apply_then_idempotent(self):
        patch = self.patch_file({'segments': {self.seg['id']: {'shots': {
            '1': {'sfx_append': '（嗒）', 'picture_append': '；特效：阴影加深'}}}}})
        first = w.apply_annotations(self.f.pp, patch, write_changes=True)
        self.assertEqual(first['status'], 'ANNOTATION_APPLIED')
        self.assertGreaterEqual(first['sfx_append'], 1)
        second = w.apply_annotations(self.f.pp, patch, write_changes=True)
        self.assertEqual(second['sfx_append'], 0)
        self.assertEqual(second['picture_append'], 0)
        batch = w.load(self.f.pp.parent / 'batch.json')
        shot = batch['segments'][0]['shots'][0]
        self.assertIn('（嗒）', shot['sfx'])
        self.assertIn('；特效：阴影加深', shot['picture'])

    def test_annotate_rejects_empty_prefix(self):
        patch = self.patch_file({'segments': {self.seg['id']: {'shots': {
            '1': {'performance_prefix': '   '}}}}})
        result = w.apply_annotations(self.f.pp, patch, write_changes=False)
        self.assertEqual(len(result['rejected']), 1)
        self.assertIn('PERFORMANCE_PREFIX_INVALID', result['rejected'][0]['problems'])

    def test_append_only_classifier(self):
        base = triad_bundle(None, {'picture': 'abc'}, None)
        self.assertTrue(append_only_extension(base, None, {'picture': 'abc；特效：阴影加深'}, None))
        self.assertFalse(append_only_extension(base, None, {'picture': 'abd'}, None))
        self.assertFalse(append_only_extension(base, None, {'picture': 'ab'}, None))
        self.assertFalse(append_only_extension(base, None, {'picture': 'abc', 'camera': 'x'}, None))

    def test_boundary_bind_preview_and_apply(self):
        backup = self.root / 'backup.json'
        backup.write_text(json.dumps(self.f.b, ensure_ascii=False), encoding='utf-8')
        preview = w.boundary_bind(self.f.pp, backup, write_changes=False)
        self.assertEqual(preview['status'], 'BOUNDARY_BASE_PREVIEW_NOT_WRITTEN')
        applied = w.boundary_bind(self.f.pp, backup, write_changes=True)
        self.assertEqual(applied['status'], 'BOUNDARY_BASE_BOUND')
        batch = w.load(self.f.pp.parent / 'batch.json')
        bases = [s for s in batch['segments'] if s.get('continuation', {}).get('handoff', {}).get('append_only_base')]
        self.assertTrue(bases)

    def test_upgrade_task_preview_and_apply(self):
        preview = w.upgrade_task(self.f.pp, '1.6.3-a', write_changes=False)
        self.assertEqual(preview['status'], 'TASK_UPGRADE_PREVIEW_NOT_WRITTEN')
        applied = w.upgrade_task(self.f.pp, '1.6.3-a', write_changes=True)
        self.assertEqual(applied['status'], 'TASK_UPGRADED')
        project = w.load(self.f.pp)
        self.assertEqual(project['workflow_contract_version'], '1.6.3-a')


if __name__ == '__main__':
    unittest.main()
