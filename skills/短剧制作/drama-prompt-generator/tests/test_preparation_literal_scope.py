"""Early literal-code definitions; no geometry, voice or semantic certification."""
import copy
import unittest

from test_first_draft import inputs
import first_draft as draft


class PreparationLiteralScopeTests(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.event = self.scene['events'][0]
        self.raw = self.event['shots'][0]
        self.current = self.scene['initial_state']
        self.items = {r['id']: r for r in self.r['items']}
        self.units = {u['id']: u for u in self.b['story_units']}

    def prepare(self, *, formal=True):
        kwargs = {'event': self.event, 'previous_camera': None} if formal else {}
        return draft.prepare_shot(self.raw, self.current, self.n, self.items, self.scene,
                                  units=self.units, **kwargs)

    def test_inherited_unbound_gaze_rejects_before_any_state_advance(self):
        self.current['a']['gaze'] = '看向软垫上的Image1999'
        before = copy.deepcopy((self.raw, self.current))
        with self.assertRaisesRegex(ValueError, 'DRAFT_UNBOUND_CODE:Image1999'):
            self.prepare()
        self.assertEqual((self.raw, self.current), before)

    def test_bare_code_families_and_camera_sfx_are_checked(self):
        original = copy.deepcopy(self.raw)
        for field, value in (
            ('picture', 'Image1004看向Image1999。'),
            ('picture', 'Image1004走向Scene2999。'),
            ('picture', 'Image1004触碰Prop3999。'),
            ('sfx', 'imageZ的衣料轻响'),
            ('camera_pos', 'Image1999身后同轴一侧')):
            with self.subTest(field=field, value=value):
                self.raw.clear(); self.raw.update(copy.deepcopy(original))
                if field == 'camera_pos': self.raw['photography'][field] = value
                else: self.raw[field] = value
                with self.assertRaisesRegex(ValueError, 'DRAFT_UNBOUND_CODE'):
                    self.prepare()

    def test_defined_context_accepts_same_gaze_without_adding_visible_actor(self):
        self.items['other'] = dict(id='other', kind='character', entity_id='b', code='Image1999')
        self.raw['context_resource_ids'] = ['other']
        self.current['a']['gaze'] = '看向Image1999'
        result = self.prepare()
        self.assertEqual(result['visible_ids'], ['a'])
        self.assertIn('Image1999', result['visual_preview']['picture'])
        self.assertEqual(result['context_resource_ids'], ['other'])

    def test_temporary_definition_remains_legal(self):
        self.raw['picture'] = 'Image1004看向门外的imageA。'
        result = self.prepare()
        self.assertTrue(any(r.get('code') == 'imageA' for r in result['bindings']))
        self.assertEqual(result['visibility']['offscreen_ids'], ['b'])

    def test_original_literal_and_email_are_preserved(self):
        for value in ('Image1004 reads: “Image1999”',
                      'Image1004查看发给Image1999@example.com的信。'):
            with self.subTest(value=value):
                self.raw['picture'] = value
                self.assertIn(value, self.prepare()['visual_preview']['picture'])

    def test_named_identity_keeps_existing_early_error(self):
        self.raw['visibility']['offscreen_ids'] = []
        self.current['a']['gaze'] = '看向Beto'
        with self.assertRaisesRegex(ValueError, 'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION'):
            self.prepare()

    def test_segment_headers_and_audio_without_routes_are_not_guessed(self):
        self.scene['constraints'] = 'Image1999另有后镜用途。'
        self.scene['description'] = '墙边有Prop3008，后镜才取手机。'
        self.raw['picture'] = 'Image1004听见Audio1001，保持原位。'
        result = self.prepare()
        self.assertEqual(result['constraints'], self.scene['constraints'])
        self.assertIn('Prop3008', result['visual_preview']['global_scene'])
        self.assertIn('Audio1001', result['visual_preview']['picture'])

    def test_legacy_omitted_event_keeps_late_compose_contract(self):
        self.raw['picture'] = 'Image1004看向Image1999。'
        self.assertIn('Image1999', self.prepare(formal=False)['visual_preview']['picture'])
        with self.assertRaisesRegex(ValueError, 'DRAFT_UNBOUND_CODE:Image1999'):
            draft.compose(self.p, self.r, self.b, self.n, self.plan)


if __name__ == '__main__':
    unittest.main()
