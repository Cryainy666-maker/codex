"""Candidate environment text is usable; actual media adoption stays pending."""
import tempfile
import unittest
import copy
from pathlib import Path

from test_workflow167 import fixed_fixture, w, cc, fx
import column_patch


class EnvironmentTextStages(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='SYNTHETIC-environment-stage-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.f = fixed_fixture(self.root / 'task')
        raw = w.load(self.f.handoff)
        next(r for r in raw['resources']['items'] if r['id'] == 'r2')['selection'] = 'candidate'
        w.write(self.f.handoff, raw)
        self.f.p['sources']['assets'] = w.ref(self.f.handoff, self.f.pp.parent)
        self.f.r['items'], self.f.r['upstream'] = w.receive_assets(self.f.handoff, self.f.pp.parent, self.f.pid)
        for seg in self.f.b['segments']:
            for sh in seg['shots']:
                sh['photography']['design_review']['subject_sha256'] = cc.design_subject(sh, cc._items(self.f.r))
        a, b = self.f.b['segments']
        b['continuation']['handoff']['subject_sha256'] = w.triad_subject(
            a['shots'][-1], b['shots'][0], b['shots'][1], self.f.p['sources']['observations'])
        self.f.save()

    def test_candidate_environment_text_build_and_verify_without_adoption(self):
        self.assertEqual(w.check(self.f.pp, 'draft')['errors'], [])
        out = self.root / 'outputs' / 'text'
        result = w.build(self.f.pp, out)
        self.assertEqual(result['status'], 'DRAFT_EXPORT_WRITTEN', result)
        self.assertEqual(w.verify_export(self.f.pp, out)['errors'], [])
        record = fx.segment_record(w, self.f.pp, self.f.b['segments'][0]['id'])
        scene = next(r for r in record['mapping'] if r['code'] == 'Scene2001')
        self.assertFalse(scene['generation_ready'])
        self.assertEqual(next(r for r in w.load(self.f.rp)['items'] if r['id'] == 'r2')['selection'], 'candidate')

    def test_generation_and_direct_strict_column_checks_still_require_adoption(self):
        strict = {r['code'] for r in cc.findings(self.f.p, self.f.r, self.f.b)}
        self.assertIn('COLUMN_ENVIRONMENT_NOT_ADOPTED', strict)
        errors = w.check(self.f.pp, 'pre_generate')['errors']
        self.assertTrue(any(r['code'] == 'ASSET_NOT_ADOPTED' and r['where'] == 'r2' for r in errors), errors)

    def test_text_patch_preview_keeps_candidate_media_out_of_text_errors(self):
        sh = self.f.b['segments'][0]['shots'][0]
        photo = copy.deepcopy(sh['photography'])
        photo['camera_note'] = '仅调整文字摄影备注'
        path = self.root / 'patch.json'
        w.write(path, {'protocol': 'prompt-column-patch/1', 'project_id': self.f.pid,
            'before': column_patch.generation(w, self.f.pp), 'shots': [{
                'target': 'EP01_A/shot01', 'before_sha256': w.object_hash(sh),
                'set': {'photography': photo}}]})
        result = column_patch.apply(w, self.f.pp, path)
        codes = {r['code'] for r in result['findings']}
        self.assertNotIn('COLUMN_ENVIRONMENT_NOT_ADOPTED', codes)
        self.assertIn('COLUMN_DESIGN_REVIEW_REQUIRED_OR_STALE', codes)
        self.assertFalse(result['quality_verified_by_tool'])

    def test_missing_or_wrong_kind_environment_still_blocks_text_export(self):
        sh = self.f.b['segments'][0]['shots'][0]
        for rid, code in [('unknown', 'COLUMN_ENVIRONMENT_RESOURCE_UNKNOWN'), ('r3', 'COLUMN_ENVIRONMENT_KIND_MISMATCH')]:
            with self.subTest(resource=rid):
                sh['environment']['resource_id'] = rid
                self.f.save()
                self.assertIn(code, self.f.errors())
                out = self.root / 'outputs' / rid
                self.assertEqual(w.build(self.f.pp, out)['status'], 'BLOCKED')
                self.assertFalse((out / '00_提示词.html').exists())


if __name__ == '__main__':
    unittest.main()
