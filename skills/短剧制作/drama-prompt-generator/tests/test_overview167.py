"""Actual single-page overview controls; synthetic records are not media proof."""
import html
import unittest
import test_fixed_export167 as fixtures
import fixed_export as fx


class Overview167Tests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.FixedExport167()
        self.f.setUp()

    def tearDown(self):
        self.f.tearDown()

    def export(self):
        files = fx.compile_export(self.f.api, self.f.pp)
        text = files['00_提示词.html']['text']
        table = text.split('<section id="segment-overview">', 1)[1].split('</section>', 1)[0]
        return files, text, table

    def test_current_dynamic_segments_share_one_page_and_exact_prompt_copies(self):
        files, text, table = self.export()
        self.assertEqual(table.count('<tr>'), 4)  # header plus three actual segments
        for seg in self.f.batch['segments']:
            self.assertIn('href="#segment-' + seg['id'] + '"', table)
            self.assertIn('第%s集 %s段' % (seg['episode'], seg['label']), table)
        self.assertNotIn('第01集', table)
        self.assertEqual(table.count('<td>2秒</td>'), 3)
        self.assertEqual(table.count('<td>不使用尾帧</td>'), 3)
        self.assertEqual(table.count('<td>不适用</td>'), 3)
        self.assertEqual([p for p in files if p.endswith('.html')], ['00_提示词.html'])
        out = self.f.write_export(files)
        self.assertEqual(fx.verify_content(self.f.api, self.f.pp, out), [])
        for seg in self.f.batch['segments']:
            self.assertEqual(fx.baseline_text(out, seg['id']), self.f.render(None, None, None, seg))

    def test_planned_and_invalid_adoption_never_become_generation_pass(self):
        seg = self.f.batch['segments'][1]
        seg['continuation'].update(use=True, status='planned', **{'from': 'EP03_A'})
        _, _, table = self.export()
        self.assertIn('<td>计划使用尾帧</td><td>第03集 A段</td><td>待生成</td>', table)
        seg['continuation']['status'] = 'adopted'
        _, text, table = self.export()
        self.assertNotIn('<td>已采用</td>', table)
        self.assertIn('<td>计划使用尾帧</td><td>第03集 A段</td><td>待核</td>', table)
        self.assertIn('<td>见页末图片汇总</td>', table)
        self.assertTrue(fx.segment_record(self.f.api,self.f.pp,seg)['generation_pending'])
        self.assertNotIn('<td>可生成</td>', table)
        self.assertIn('计划与素材记录不代表真实效果或生成前核验通过', text)

    def test_valid_adoption_matches_detail_without_certifying_other_assets(self):
        seg = self.f.batch['segments'][1]
        ref = {'path': self.f.image.name, 'sha256': self.f.digest(self.f.image)}
        seg['continuation'].update(use=True, status='adopted', frame=ref, video=ref,
            adoption_evidence=ref, provenance={'project_id': self.f.project['project_id'],
            'role': 'generated_adopted_tail', 'source_segment': 'EP03_A'}, **{'from': 'EP03_A'})
        _, text, table = self.export()
        self.assertIn('<td>计划使用尾帧</td><td>第03集 A段</td><td>已采用</td>', table)
        detail = text.split('<article id="segment-EP03_B">', 1)[1].split('</article>', 1)[0]
        self.assertIn('<dt>落实状态</dt><dd>已采用</dd>', detail)
        self.assertNotIn('素材待生成或待核', detail)
        self.assertTrue(fx.segment_record(self.f.api,self.f.pp,seg)['generation_pending'])
        self.assertNotIn('<td>可生成</td>', table)


if __name__ == '__main__':
    unittest.main()
