"""Current references must match actual segment definitions after asset changes."""
import unittest
import test_first_draft_cli as cli

pw, d = cli.pw, cli.d


class EffectiveReferenceScopeTests(unittest.TestCase):
    setUp = cli.FirstDraftCliTests.setUp
    save_plan = cli.FirstDraftCliTests.save_plan
    command = cli.FirstDraftCliTests.command
    containers = cli.FirstDraftCliTests.containers

    def bind_real_guest(self):
        self.r['items'].append({'id': 'guest-image', 'entity_id': 'b', 'kind': 'character',
            'code': 'Image1028', 'name': 'Beto', 'state_id': 'current', 'version': 'synthetic',
            'selection': 'candidate', 'file': None, 'usage': []})
        for event in self.plan['scenes'][0]['events']:
            event['shots'][0]['context_resource_ids'] = ['guest-image']

    def save_inputs(self):
        for filename, obj in [('resources.json', self.r), ('names.json', self.n)]:
            pw.write(self.root / filename, obj)
        self.p['resources'] = pw.ref(self.root / 'resources.json', self.root)
        self.p['sources']['names'] = pw.ref(self.root / 'names.json', self.root)
        cli.synthetic_inventory(self.p,self.b,self.b['coarse_segments'])
        cli.synthetic_codes(self.p,self.r,self.root)
        pw.write(self.root/'resources.json',self.r)
        self.p['resources']=pw.ref(self.root/'resources.json',self.root)
        pw.write(self.root/'batch.json',self.b)
        self.p['batch']=pw.ref(self.root/'batch.json',self.root)
        pw.write(self.root / 'project.json', self.p)
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        self.save_plan()

    def assert_refused(self):
        self.save_inputs()
        before = self.containers()
        code, result = self.command()
        self.assertEqual(code, 1, result)
        self.assertIn('DRAFT_UNBOUND_', str(result))
        self.assertFalse((self.root / 'candidate.json').exists())
        self.assertEqual(before, self.containers())

    def test_old_alias_in_opening_state_rejected_after_real_image_binding(self):
        self.bind_real_guest()
        scene = self.plan['scenes'][0]
        raw = scene['events'][0]['shots'][0]
        raw['resource_ids'].append('phone')
        scene['initial_state']['phone'] = {'space': 'Prop3008在Image1004左手中。',
                                           'state': 'Prop3008背壳朝imageA所在方向，屏幕熄灭。'}
        view = d.prepare_shot(raw, scene['initial_state'], self.n,
            {item['id']: item for item in self.r['items']}, scene,
            units={unit['id']: unit for unit in self.b['story_units']})
        self.assertIn('imageA', view['visual_preview']['continuation.state'])
        self.assertTrue(all('imageA' not in value for field, value in view['visual_preview'].items()
                            if field != 'continuation.state'))
        self.assert_refused()

    def test_unprojected_offscreen_old_alias_stays_internal_without_false_reject(self):
        self.bind_real_guest()
        original = self.plan['scenes'][0]['initial_state']['b'].copy()
        self.save_inputs()
        code, result = self.command()
        self.assertEqual(code, 0, result)
        batch = pw.load(self.root / 'candidate.json')
        first = batch['segments'][0]
        self.p['_path'] = str(self.root / 'project.json')
        body = pw.render_segment(self.p, self.r, batch, first)
        self.assertEqual(first['shots'][0]['state_facts']['start']['b'], original)
        self.assertNotIn('imageA', body)
        self.assertIn('Beto=Image1028', body)
        self.assertNotIn('b', first['shots'][0]['visible_ids'])

    def test_old_alias_in_picture_rejected_after_real_image_binding(self):
        self.bind_real_guest()
        self.plan['scenes'][0]['initial_state']['b']['space'] = 'Beto站在门外。'
        self.plan['scenes'][0]['events'][0]['shots'][0]['picture'] += 'imageA在门外等待。'
        self.assert_refused()

    def test_old_alias_in_camera_rejected_after_real_image_binding(self):
        self.bind_real_guest()
        self.plan['scenes'][0]['initial_state']['b']['space'] = 'Beto站在门外。'
        self.plan['scenes'][0]['events'][0]['shots'][0]['photography']['camera_pos'] += '；背对imageA所在走廊。'
        self.assert_refused()

    def test_unused_temporary_code_is_not_a_header_definition(self):
        self.n['other'] = {'name': 'Other', 'direct_description': 'imageB 其他地点的人'}
        self.plan['scenes'][0]['soundscape'] += 'imageB在远方活动。'
        self.assert_refused()

    def test_unused_formal_image_is_not_a_header_definition(self):
        self.r['items'].append({'id': 'unused-guest', 'entity_id': 'b', 'kind': 'character',
            'code': 'Image1999', 'name': 'Beto', 'state_id': 'unused', 'version': 'synthetic',
            'selection': 'candidate', 'file': None, 'usage': []})
        self.plan['scenes'][0]['soundscape'] += 'Image1999在远方活动。'
        self.assert_refused()

    def test_real_name_and_current_image_are_legal_without_visibility_inflation(self):
        self.bind_real_guest()
        self.plan['scenes'][0]['initial_state']['b']['space'] = 'Beto站在门外。'
        self.plan['scenes'][0]['events'][0]['shots'][0]['picture'] += 'Image1028留在门外，不入画。'
        self.save_inputs()
        code, result = self.command()
        self.assertEqual(code, 0, result)
        batch = pw.load(self.root / 'candidate.json')
        self.p['_path'] = str(self.root / 'project.json')
        rendered = pw.render_segment(self.p, self.r, batch, batch['segments'][0])
        self.assertIn('Beto=Image1028', rendered)
        self.assertNotIn('imageA', rendered)
        self.assertTrue(all('b' not in sh['visible_ids'] for seg in batch['segments'] for sh in seg['shots']))

    def test_protected_source_literal_does_not_become_asset_reference(self):
        self.bind_real_guest()
        self.plan['scenes'][0]['initial_state']['b']['space'] = 'Beto站在门外。'
        self.plan['scenes'][0]['soundscape'] += '信纸原文：“imageA”。'
        self.save_inputs()
        code, result = self.command()
        self.assertEqual(code, 0, result)


if __name__ == '__main__':
    unittest.main()
