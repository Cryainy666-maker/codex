"""Synthetic file/identity tests; never certify visual matching or media adoption."""
import copy
import tempfile
import json
import subprocess
import sys
import unittest
from pathlib import Path
from test_workflow import Fixture, png, w


class AssetReconnect(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.f = Fixture(Path(self.tmp.name) / 'case')
        self.file = Path(self.tmp.name) / 'actual.png'
        self.file.write_bytes(png((22, 44, 66)))
        self.pending = dict(id='planned-custom-id', kind='character', entity_id='new-person',
                            state_id='normal-dress', version='planned', code='Image1700',
                            name='Original label', file=None, selection='pending', usage=['EP01_A'])
        self.f.r['pending_images'] = [self.pending]
        self.f.save()

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, **kw):
        args = dict(project_path=self.f.pp, kind='character', entity_id='new-person',
                    state_id='normal-dress', name='Incoming filename label', file_path=self.file,
                    version='real-v1', write_changes=True)
        args.update(kw)
        return w.add_asset(**args)

    def disk(self):
        return {str(p): p.read_bytes() for p in (self.f.pp, self.f.rp, self.f.bp)}

    def test_reconnect_preserves_identity_code_label_and_requires_real_review(self):
        self.call(reviewer='Mapping reviewer', basis='Mapping only')
        self.f.read()
        self.assertEqual(self.f.r['pending_images'], [])
        row = next(x for x in self.f.r['items'] if x['id'] == self.pending['id'])
        self.assertEqual((row['code'], row['name']), ('Image1700', 'Original label'))
        self.assertEqual(row['selection'], 'candidate')
        self.assertEqual(row['reviews'], {})
        self.assertEqual(row['file']['sha256'], w.digest(self.file))

    def test_preview_and_bad_bind_do_not_write(self):
        before = self.disk()
        self.assertEqual(self.call(write_changes=False)['code'], 'Image1700')
        self.assertEqual(before, self.disk())
        with self.assertRaises(ValueError):
            self.call(binds=['UNKNOWN:1'])
        self.assertEqual(before, self.disk())

    def test_wrong_state_or_kind_cannot_escape_into_new_asset(self):
        for kw in ({'state_id':'other-dress'}, {'kind':'prop'}):
            before = self.disk()
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                self.call(**kw)
            self.assertEqual(before, self.disk())

    def test_ambiguous_pending_is_rejected(self):
        self.f.r['pending_images'].append(dict(self.pending, id='second', code='Image1701'))
        self.f.save()
        before = self.disk()
        with self.assertRaises(ValueError): self.call()
        self.assertEqual(before, self.disk())

    def test_repeat_is_idempotent_but_new_bytes_are_not(self):
        self.call()
        before = self.disk()
        self.call()
        self.assertEqual(before, self.disk())

    def test_repeat_same_outfit_while_another_outfit_is_still_pending(self):
        self.f.r['pending_images'].append(dict(self.pending, id='other-outfit', state_id='evening', code='Image1701'))
        self.f.save()
        self.call()
        before = self.disk()
        self.assertEqual(self.call()['code'], 'Image1700')
        self.assertEqual(before, self.disk())
        self.file.write_bytes(png((99, 88, 77)))
        with self.assertRaises(ValueError): self.call()
        self.assertEqual(before, self.disk())

    def test_new_code_cannot_steal_reserved_code(self):
        self.f.r['pending_images'][0]['code'] = 'Image1002'
        self.f.save()
        result = self.call(entity_id='totally-new', state_id='new-state')
        self.assertNotEqual(result['code'], 'Image1002')

    def test_fake_pending_file_refused_before_writing(self):
        self.f.r['pending_images'][0]['file'] = {'path':'fake.png','sha256':'0'*64}
        self.f.save()
        before = self.disk()
        with self.assertRaises(ValueError): self.call()
        self.assertEqual(before, self.disk())

    def test_repeat_uses_designed_overlay_without_rewriting_original_code(self):
        row = next(x for x in self.f.r['items'] if x['kind'] == 'character')
        source = w.resolve(row['file'], self.f.rp.parent)
        expected = row['code']
        row['code'] = None
        self.f.save()
        before = self.disk()
        result = self.call(entity_id=row['entity_id'], state_id=row['state_id'],
                           file_path=source, version=row['version'])
        self.assertEqual(result['code'], expected)
        self.assertEqual(before, self.disk())

    def test_uppercase_recorded_hash_is_the_same_file(self):
        self.call()
        self.f.read()
        row = next(x for x in self.f.r['items'] if x['id'] == self.pending['id'])
        row['file']['sha256'] = row['file']['sha256'].upper()
        self.f.save()
        before = self.disk()
        self.assertEqual(self.call()['code'], 'Image1700')
        self.assertEqual(before, self.disk())

    def test_existing_report_rejects_cli_before_asset_write(self):
        report = Path(self.tmp.name) / 'existing.json'
        report.write_text('{}', encoding='utf-8')
        before = self.disk()
        proc = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(w.PACKAGE/'scripts/prompt_workflow.py'),
            'asset-add', '--project', str(self.f.pp), '--kind', 'character', '--entity-id', 'new-person',
            '--state-id', 'normal-dress', '--name', 'label', '--file', str(self.file), '--version', 'real-v1',
            '--yes', '--report', str(report)], capture_output=True, encoding='utf-8')
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertEqual(json.loads(proc.stdout)['status'], 'BLOCKED')
        self.assertEqual(before, self.disk())


if __name__ == '__main__': unittest.main()
