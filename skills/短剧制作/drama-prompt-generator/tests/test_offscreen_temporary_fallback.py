"""SYNTHETIC classification controls; absence of real media is not a text block."""
import copy
import unittest
from test_first_draft import inputs, d
from test_firstdraft_readiness_recovery import confirm
import workflow_contract as wc



class OffscreenFallback(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        confirm(self.p, self.b, two=True)
        self.n['b']['direct_description'] = 'imageV 仅旧家庭照中的访客，穿历史青绿外套'
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]

    def prepare(self):
        items, _ = d.planning_items(self.r)
        return d.prepare_shot(self.raw, self.scene['initial_state'], self.n, items, self.scene,
            units={u['id']: u for u in self.b['story_units']}, project=self.p, batch=self.b, resources=self.r,
            event=dict(self.scene['events'][0], shots=[]))

    def test_recurring_offscreen_definition_is_exposed_without_automatic_scope_verdict(self):
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        before = copy.deepcopy((self.p, self.r, self.b, self.n, self.plan))
        view = self.prepare()
        binding = next(row for row in view['bindings'] if row.get('code') == 'imageV')
        self.assertIn('历史青绿外套', binding['purpose'])
        self.assertLess(list(view).index('bindings'), list(view).index('visual_preview'))
        d.compose(self.p, self.r, self.b, self.n, self.plan)
        self.assertEqual((self.p, self.r, self.b, self.n, self.plan), before)

    def test_single_segment_text_person_remains_legal_without_image(self):
        self.b['coarse_segments'][1]['people'] = ['a']
        self.b['appearances'] = wc.appearance_template(self.p, self.b)
        self.b['appearances'].update(status='reviewed', coverage='full_adopted_script', reviewer='SYNTHETIC',
                                     basis='SYNTHETIC b is single; a remains recurring')
        for row in self.b['appearances']['entities']:
            row['basis'] = 'SYNTHETIC actual declared scope'
        view = self.prepare()
        self.assertTrue(any(row.get('code') == 'imageV' for row in view['bindings']))

    def test_pure_voice_or_unreferenced_offscreen_without_fallback_needs_no_image(self):
        self.n['b'].pop('direct_description')
        self.prepare()
        self.n['b']['direct_description'] = 'imageV 历史文字'
        self.raw['visibility']['offscreen_ids'] = []
        self.prepare()

    def test_explicit_current_pending_context_image_is_legal_without_file_or_audio(self):
        self.r['pending_images'] = [dict(id='b_current', entity_id='b', code='Image1111', kind='character', file=None)]
        self.raw['context_resource_ids'] = ['b_current']
        view = self.prepare()
        self.assertFalse(any(row.get('code') == 'imageV' for row in view['bindings']))
        self.assertIsNone(next(row for row in view['bindings'] if row.get('code') == 'Image1111')['file'])

    def test_other_person_or_unbound_future_image_does_not_choose_state(self):
        self.r['pending_images'] = [dict(id='b_future', entity_id='b', code='Image1111', kind='character', file=None)]
        self.assertTrue(any(row.get('code') == 'imageV' for row in self.prepare()['bindings']))
        self.r['pending_images'].append(dict(id='a_context', entity_id='a', code='Image1112', kind='character', file=None))
        self.raw['context_resource_ids'] = ['a_context']
        view = self.prepare()
        self.assertTrue(any(row.get('code') == 'imageV' for row in view['bindings']))
        self.assertFalse(any(row.get('code') == 'Image1111' for row in view['bindings']))

    def test_unclassified_or_legacy_low_level_scope_is_unchanged(self):
        self.b['appearances']['status'] = 'pending'
        self.prepare()
        items, _ = d.planning_items(self.r)
        d.prepare_shot(self.raw, self.scene['initial_state'], self.n, items, self.scene)

    def test_classified_malformed_visibility_keeps_existing_structural_error(self):
        self.raw['visible_ids'] = None
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        with self.assertRaisesRegex(ValueError, 'DRAFT_EXPLICIT_VISIBILITY_REQUIRED'):
            d.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_scene_only_image_cannot_wash_actual_shot_temporary_fallback(self):
        self.r['pending_images'] = [dict(id='b_current', entity_id='b', code='Image1111', kind='character', file=None)]
        self.scene['context_resource_ids'] = ['b_current']
        self.scene['initial_state']['a']['gaze'] = '看向门外Beto'
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        view = self.prepare()
        self.assertTrue(any(row.get('code') == 'imageV' for row in view['bindings']))
        self.assertFalse(any(row.get('code') == 'Image1111' for row in view['bindings']))
        d.compose(self.p, self.r, self.b, self.n, self.plan)


if __name__ == '__main__':
    unittest.main()
