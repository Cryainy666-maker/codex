"""Synthetic legacy-layout truthfulness; fixture bytes do not prove real video adoption."""
import tempfile
import unittest
from pathlib import Path
from test_workflow import Fixture, png, w


class LegacyAdoptionConsistencyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='legacy-adoption-')
        self.f = Fixture(Path(self.tmp.name) / 'fixture')
        self.f.synthetic_auto_production = False
        self.seg = self.f.b['segments'][1]
        self.c = self.seg['continuation']
        self.c.update(use=True, status='adopted', **{'from': 'EP01_A'})
        frame = self.f.sources / 'synthetic-tail.png'
        frame.write_bytes(png((4, 5, 6)))
        video = self.f.sources / 'synthetic-tail.mp4'
        video.write_bytes(b'SYNTHETIC media-presence fixture, not actual video')
        self.c.update(frame=w.ref(frame, self.f.pp.parent), video=w.ref(video, self.f.pp.parent),
                      adoption_evidence=w.ref(self.f.evidence, self.f.pp.parent))

    def tearDown(self):
        self.tmp.cleanup()

    def render(self, contract):
        self.f.p['workflow_contract_version'] = contract
        self.f.save()
        self.f.p['_path'] = str(self.f.pp)
        text = w.render_segment(self.f.p, self.f.r, self.f.b, self.seg)
        row = next(r for r in w.segment_rows(self.f.p, self.f.r, self.f.b, self.seg)
                   if r['kind'] == 'continuation')
        return text, row

    def test_legacy_layouts_do_not_trust_adopted_label_without_provenance(self):
        for contract in ('1.6.5-a', '1.6.6-a'):
            with self.subTest(contract=contract):
                text, row = self.render(contract)
                self.assertNotIn('已采纳视频末帧', text)
                self.assertIn('当前仅为文字计划', text)
                self.assertIn('待核', row['status'])
                self.assertNotIn('实物与依据已登记', row['status'])

    def test_legacy_layouts_can_display_current_well_scoped_adoption(self):
        self.c['provenance'] = {'project_id': self.f.pid, 'role': 'generated_adopted_tail',
                                'source_segment': 'EP01_A'}
        for contract in ('1.6.5-a', '1.6.6-a'):
            with self.subTest(contract=contract):
                text, row = self.render(contract)
                self.assertIn('第01集A段已采纳视频末帧', text)
                self.assertIn('实物与依据已登记', row['status'])

    def test_missing_tail_source_renders_pending_and_check_still_rejects(self):
        self.c['from'] = 'EP01_Z'
        for contract in ('1.6.5-a', '1.6.6-a'):
            with self.subTest(contract=contract):
                text, row = self.render(contract)
                self.assertIn('来源待核的视频末帧', text)
                self.assertNotIn('已采纳视频末帧', text)
                self.assertIn('待核', row['status'])
                self.assertIn('CONTINUATION_SOURCE_INVALID', self.f.errors())


if __name__ == '__main__':
    unittest.main()
