"""Real emitter controls for explicit offscreen temporary identity scope."""
import copy
import unittest
import test_first_draft_cli as cli
pw, d = cli.pw, cli.d


class OffscreenTemporaryTests(unittest.TestCase):
    setUp = cli.FirstDraftCliTests.setUp
    save_plan = cli.FirstDraftCliTests.save_plan
    command = cli.FirstDraftCliTests.command

    def build(self):
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        self.save_plan()
        code, result = self.command()
        self.assertEqual(code, 0, result)
        batch = pw.load(self.root / 'candidate.json')
        self.p['_path'] = str(self.root / 'project.json')
        output = [pw.render_segment(self.p, self.r, batch, s) for s in batch['segments']]
        return batch, output

    def test_code_only_offscreen_person_has_real_header_definition(self):
        batch, output = self.build()
        self.assertIn('画外关系参考（不新增出镜）：Beto=imageA 门外临时访客', output[0])
        self.assertEqual(batch['segments'][0]['shots'][0]['visible_ids'], ['a'])
        rows = pw.segment_rows(self.p, self.r, batch, batch['segments'][0])
        row = next(r for r in rows if r['entity_id'] == 'b')
        self.assertEqual(row['reference_role'], 'context')
        self.assertIsNone(row['file']); self.assertIsNone(row['resource_id'])
        self.assertEqual(row['status'], '文字描述，无独立文件')

    def test_registered_offscreen_name_resolves_without_making_person_visible(self):
        self.plan['scenes'][0]['initial_state']['b']['space'] = 'Beto站在门外。'
        self.plan['scenes'][0]['events'][0]['shots'][0]['picture'] += 'Beto在门外等待，不入画。'
        batch, output = self.build()
        self.assertIn('imageA在门外等待，不入画', output[0])
        self.assertIn('Beto=imageA 门外临时访客', output[0])
        self.assertTrue(all('b' not in sh['visible_ids'] for s in batch['segments'] for sh in s['shots']))

    def test_offscreen_departure_state_reaches_next_shot(self):
        first = self.plan['scenes'][0]['events'][0]['shots'][0]
        first['changes']['b'] = {'space': 'imageA已离开门外，位于走廊另一端。'}
        batch, output = self.build()
        self.assertIn('上一镜末态：', output[0])
        self.assertIn('imageA已离开门外', output[0])
        self.assertEqual(batch['segments'][0]['shots'][1]['visibility']['offscreen_ids'], ['b'])

    def test_cross_segment_historical_scope_remaps_without_new_appearance(self):
        self.p['config']['segment_max'] = 3
        pw.write(self.root / 'project.json', self.p)
        first, second = [e['shots'][0] for e in self.plan['scenes'][0]['events']]
        first['changes']['b'] = {'space': 'imageA离开门外。'}
        second['visibility']['offscreen_ids'] = []
        batch, output = self.build()
        self.assertEqual(len(output), 2)
        self.assertIn('上镜承接参考（不表示本镜出镜）：Beto=imageA', output[1])
        self.assertNotIn('b', batch['coarse_segments'][1]['people'])
        self.assertEqual(batch['segments'][1]['shots'][0]['visibility']['offscreen_ids'], [])

    def test_real_context_image_uses_existing_code_not_temporary_alias(self):
        self.r['items'].append({'id': 'guest-image', 'entity_id': 'b', 'kind': 'character',
            'code': 'Image1028', 'name': 'Beto', 'state_id': 'current', 'version': 'synthetic',
            'selection': 'candidate', 'file': None, 'usage': []})
        for event in self.plan['scenes'][0]['events']:
            event['shots'][0]['context_resource_ids'] = ['guest-image']
        self.plan['scenes'][0]['initial_state']['b']['space'] = 'Beto站在门外。'
        pw.write(self.root / 'resources.json', self.r)
        cli.synthetic_codes(self.p,self.r,self.root)
        pw.write(self.root / 'resources.json', self.r)
        self.p['resources'] = pw.ref(self.root / 'resources.json', self.root)
        pw.write(self.root / 'project.json', self.p)
        batch, output = self.build()
        self.assertIn('Beto=Image1028', output[0])
        self.assertNotIn('imageA', output[0])

    def test_undeclared_reference_still_fails_and_input_is_not_changed(self):
        for event in self.plan['scenes'][0]['events']:
            event['shots'][0]['visibility']['offscreen_ids'] = []
        self.plan['scenes'][0]['events'][0]['shots'][0]['picture'] += 'Beto靠着门外。'
        before = copy.deepcopy(self.b)
        self.save_plan()
        code, result = self.command()
        self.assertEqual(code, 1, result)
        self.assertFalse((self.root / 'candidate.json').exists())
        self.assertEqual(self.b, before)

    def test_two_explicit_offscreen_people_cannot_share_one_local_code(self):
        self.n['other'] = {'name': 'Other', 'direct_description': 'imageA 另一临时人物'}
        self.plan['scenes'][0]['initial_state']['other'] = {'space': 'imageA站在远端门外。'}
        self.plan['scenes'][0]['events'][0]['shots'][0]['visibility']['offscreen_ids'].append('other')
        pw.write(self.root / 'names.json', self.n)
        self.p['sources']['names'] = pw.ref(self.root / 'names.json', self.root)
        cli.synthetic_inventory(self.p,self.b,[{'id':'EP01_A','episode':'01','people':['a','b','other']}])
        cli.synthetic_codes(self.p,self.r,self.root)
        pw.write(self.root/'resources.json',self.r)
        self.p['resources']=pw.ref(self.root/'resources.json',self.root)
        pw.write(self.root/'batch.json',self.b)
        self.p['batch']=pw.ref(self.root/'batch.json',self.root)
        pw.write(self.root / 'project.json', self.p)
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        self.save_plan()
        code, result = self.command()
        self.assertEqual(code, 1, result)
        self.assertIn('TEMP_IDENTITY_ALIAS_AMBIGUOUS', str(result))
        self.assertFalse((self.root / 'candidate.json').exists())


if __name__ == '__main__':
    unittest.main()
