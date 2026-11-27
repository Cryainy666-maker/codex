"""Generation counterexamples and lawful controls; synthetic, not media evidence."""
import copy
import unittest
from test_first_draft import inputs
import first_draft as d
import prompt_workflow as pw


class ForwardStateTests(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.a = self.scene['events'][0]['shots'][0]
        self.bshot = self.scene['events'][1]['shots'][0]

    def compose(self):
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        return d.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_unneeded_opening_people_stay_internal(self):
        self.n['guard'] = {'name': 'Guardias', 'direct_description': 'imageB 门外守卫'}
        self.scene['initial_state']['guard'] = {'space': 'imageB在远端岗亭。'}
        result = self.compose()
        first = result['segments'][0]
        self.assertNotIn('imageB', first['continuation']['state'])
        self.assertIn('guard', first['shots'][0]['state_facts']['start'])
        self.assertNotIn('imageA', first['continuation']['state'])
        self.assertEqual(first['shots'][0]['state_facts']['start']['b'], self.scene['initial_state']['b'])
        self.assertEqual(first['shots'][0]['visibility']['offscreen_ids'], ['b'])
        self.assertEqual(first['shots'][0]['visible_ids'], ['a'])

    def test_nested_undeclared_person_not_silently_deleted(self):
        self.n['guard'] = {'name': 'Guardias', 'direct_description': 'imageB 门外守卫'}
        self.scene['initial_state']['guard'] = {'space': 'imageB站在侧门外。'}
        self.scene['initial_state']['a']['hands'] = 'Image1004接住画外imageB递来的手机。'
        with self.assertRaisesRegex(ValueError, 'UNBOUND_CODE'): self.compose()
        for shot in (self.a, self.bshot):
            shot['visibility']['offscreen_ids'].append('guard')
        result = self.compose()
        self.assertIn('imageB', result['segments'][0]['continuation']['state'])
        self.assertEqual(result['segments'][0]['shots'][0]['visible_ids'], ['a'])

    def test_gaze_changes_flow_to_end_and_next_start_without_clearing_clothing(self):
        self.scene['initial_state']['a'].update(gaze='Image1004看门外。', state='Image1004穿深色外套。')
        self.a['picture'] = 'Image1004关门后把视线移到手机屏幕。'
        self.a['changes']['a']['gaze'] = 'Image1004看Prop3008屏幕。'
        self.a['resource_ids'].append('phone')
        result = self.compose(); a, b = result['segments'][0]['shots']
        self.assertIn('看门外', a['picture'])
        self.assertIn('看Prop3008屏幕', a['continuity']['end_state'])
        self.assertIn('看Prop3008屏幕', b['picture'])
        self.assertNotIn('看门外', b['picture'])
        self.assertIn('深色外套', b['picture'])
        self.assertIn('右掌抵住', b['picture'])
        self.assertNotIn('看Prop3008', b['space'])

    def test_clear_gaze_only_and_omission_inherits(self):
        self.scene['initial_state']['a'].update(gaze='Image1004看门外。', state='Image1004穿深色外套。')
        b = self.compose()['segments'][0]['shots'][1]
        self.assertIn('看门外', b['picture'])
        self.a['changes']['a']['gaze'] = None
        a, b = self.compose()['segments'][0]['shots']
        self.assertNotIn('gaze', a['state_facts']['end']['a'])
        self.assertNotIn('看门外', a['continuity']['end_state'])
        self.assertNotIn('看门外', b['picture'])
        self.assertIn('深色外套', b['picture']); self.assertIn('右掌抵住', b['picture'])

    def test_no_gaze_keyword_inference_or_auto_expiration(self):
        self.scene['initial_state']['a']['gaze'] = 'Image1004看门外。'
        for picture in ('Image1004没有看手机。', 'Image1004准备看手机。', '屏幕原文：“look at the phone”。'):
            with self.subTest(picture=picture):
                self.a['picture'] = picture
                self.assertEqual(self.compose()['segments'][0]['shots'][1]['state_facts']['start']['a']['gaze'], 'Image1004看门外。')

    def test_clear_is_not_available_for_space_hands_or_clothing(self):
        for field in ('space', 'hands', 'state'):
            with self.subTest(field=field):
                original = copy.deepcopy(self.a['changes'])
                self.a['changes']['a'][field] = None
                with self.assertRaisesRegex(ValueError, 'STATE_TEXT_REQUIRED'): self.compose()
                self.a['changes'] = original
        self.a['changes']['a']['gaze'] = ''
        with self.assertRaisesRegex(ValueError, 'STATE_TEXT_REQUIRED'): self.compose()

    def test_unseen_character_image_requires_context_but_does_not_add_visibility(self):
        self.r['items'].append({'id': 'visitor', 'code': 'Image1015', 'entity_id': 'b', 'kind': 'character', 'name': '访客'})
        self.a['resource_ids'].append('visitor')
        with self.assertRaisesRegex(ValueError, 'NONVISIBLE_ACTOR_RESOURCE'): self.compose()
        self.a['resource_ids'].remove('visitor'); self.a['context_resource_ids'] = ['visitor']
        self.assertEqual(self.compose()['segments'][0]['shots'][0]['visible_ids'], ['a'])

    def test_generation_and_check_share_adjacent_policy(self):
        normal = self.compose()['segments'][0]['shots']
        self.assertIs(d.adjacent_camera_errors, pw.adjacent_camera_errors)
        self.assertEqual(d.adjacent_camera_errors(*normal), [])
        self.bshot['size'] = self.a['size']
        with self.assertRaisesRegex(ValueError, 'ADJACENT_SAME_SHOT_SIZE'): self.compose()
        self.bshot['size'] = '特写'; self.bshot['photography']['body'] = 'fixed'
        same_motion = self.compose()['segments'][0]['shots']
        self.assertEqual(d.adjacent_camera_errors(*same_motion), [])

    def test_composition_cannot_reintroduce_departed_person(self):
        self.a['photography']['composition'] = ['imageA肩缘入画', 'Image1004半身']
        before = copy.deepcopy((self.b, self.plan))
        with self.assertRaisesRegex(ValueError, 'FRAMED_PERSON_NOT_VISIBLE'): self.compose()
        self.assertEqual((self.b, self.plan), before)
        self.a['photography']['composition'] = ['imageA肩缘不入画', 'Image1004半身']
        self.assertEqual(self.compose()['segments'][0]['shots'][0]['visible_ids'], ['a'])

    def test_genuine_partial_shoulder_is_accepted_without_new_asset(self):
        self.a['visible_ids'].append('b')
        self.a['visibility']['offscreen_ids'] = []
        self.a['visibility']['partial_ids'] = ['b']
        self.a['photography']['composition'] = ['imageA肩缘入画', 'Image1004半身']
        self.assertEqual(self.compose()['segments'][0]['shots'][0]['visible_ids'], ['a', 'b'])

    def test_context_exposes_current_limits_without_carrying_another_project(self):
        self.p['config']['segment_max'] = 17
        result = d.context(self.p, self.r, self.b, self.n)
        self.assertEqual(result['construction']['limits']['segment_max'], 17)
        result['construction']['limits']['segment_max'] = 28
        self.assertEqual(self.p['config']['segment_max'], 17)
        self.assertNotIn('上校', str(result))


if __name__ == '__main__':
    unittest.main()
