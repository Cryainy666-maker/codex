import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import test_workflow as fixture
from test_workflow import Fixture, w


class AssetSelection132(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='asset132-')
        self.root = Path(self.tmp.name)
        with patch.object(fixture, 'png', side_effect=lambda color: b'inert-image-' + bytes(color)), \
             patch.object(Fixture, 'wav', side_effect=lambda path, seconds: path.write_bytes(b'inert-audio')):
            self.f = Fixture(self.root / 'case')
        self.file = self.root / 'inert.bin'
        self.file.write_bytes(b'asset bytes for behavior tests')

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, **kw):
        args = dict(project_path=self.f.pp, kind='character', entity_id='new-person',
                    state_id='new-state', name='New label', file_path=self.file,
                    version='v1', write_changes=True)
        args.update(kw)
        return w.add_asset(**args)

    def row(self, rid='new-state'):
        self.f.read()
        return next(x for x in self.f.r['items'] if x['id'] == rid)

    def disk(self):
        return tuple(p.read_bytes() for p in (self.f.pp, self.f.rp, self.f.bp))

    def codes(self, stage, key):
        return {x['code'] for x in w.check(self.f.pp, stage)[key]}

    def test_new_entities_default_candidate_for_all_visual_kinds(self):
        for kind in ('character', 'animal', 'scene', 'prop'):
            with self.subTest(kind=kind):
                self.call(kind=kind, entity_id='entity-' + kind, state_id='state-' + kind)
                row = self.row('state-' + kind)
                self.assertEqual(row['selection'], 'candidate')
                self.assertEqual(row['reviews'], {})

    def test_preview_does_not_write_any_container(self):
        before = self.disk()
        self.call(write_changes=False, binds=['EP01_A:1'], reviewer='mapper', basis='mapping')
        self.assertEqual(self.disk(), before)

    def test_cli_default_candidate(self):
        proc = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(w.PACKAGE / 'scripts/prompt_workflow.py'),
            'asset-add', '--project', str(self.f.pp), '--kind', 'scene', '--entity-id', 'new-place',
            '--state-id', 'new-state', '--name', 'New place', '--file', str(self.file),
            '--version', 'v1', '--yes'], capture_output=True, encoding='utf-8')
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(json.loads(proc.stdout)['status'], 'ASSET_ADDED')
        self.assertEqual(self.row()['selection'], 'candidate')

    def test_mapping_review_does_not_adopt_asset(self):
        self.call(reviewer='mapper', basis='mapping evidence')
        row = self.row()
        self.assertEqual(self.f.r['code_design']['status'], 'reviewed')
        self.assertEqual(row['selection'], 'candidate')
        self.assertEqual(row['reviews'], {})

    def test_explicit_adopted_requires_media_review_before_generation(self):
        self.call(selection='adopted', binds=['EP01_A:1'])
        row = self.row()
        self.assertEqual(row['selection'], 'adopted')
        self.assertEqual(row['reviews'], {})
        self.assertIn('ASSET_REVIEW_NOT_CURRENT', self.codes('pre_generate', 'errors'))

    def test_pending_reconnect_preserves_identity_and_is_candidate(self):
        self.f.r['pending_images'] = [dict(id='planned-id', kind='character', entity_id='new-person',
            state_id='new-state', version='planned', code='Image1700', name='Original label',
            file=None, selection='pending', usage=['EP01_A'])]
        self.f.save()
        self.call(reviewer='mapper', basis='mapping')
        row = self.row('planned-id')
        self.assertEqual((row['id'], row['code'], row['name'], row['selection']),
                         ('planned-id', 'Image1700', 'Original label', 'candidate'))
        self.assertEqual(row['reviews'], {})
        self.assertEqual(self.f.r['pending_images'], [])

    def test_existing_assets_reconnect_without_state_or_review_changes(self):
        for selection in ('candidate', 'adopted'):
            with self.subTest(selection=selection):
                state = 'state-' + selection
                self.call(state_id=state, entity_id='entity-' + selection, selection=selection)
                self.f.read()
                row = next(x for x in self.f.r['items'] if x['id'] == state)
                row['reviews'] = {'visual': {'status': 'pass', 'reviewer': 'example'}}
                w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
                before = self.disk()
                self.call(state_id=state, entity_id='entity-' + selection)
                self.assertEqual(self.disk(), before)
                self.assertEqual(self.row(state)['selection'], selection)
                self.assertEqual(self.row(state)['reviews'], {'visual': {'status': 'pass', 'reviewer': 'example'}})

    def test_candidate_is_available_in_draft_but_not_pre_generate(self):
        self.call(selection='candidate', binds=['EP01_A:1'])
        self.assertNotIn('ASSET_NOT_ADOPTED', self.codes('draft', 'errors'))
        self.assertIn('ASSET_NOT_ADOPTED', self.codes('pre_generate', 'errors'))


if __name__ == '__main__':
    unittest.main()
