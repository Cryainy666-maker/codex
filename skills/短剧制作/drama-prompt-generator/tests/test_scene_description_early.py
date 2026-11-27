"""Existing aggregate code rule reused before committing a formal event shot."""
import copy
import unittest
from pathlib import Path
from test_first_draft import inputs
import first_draft as draft


class SceneDescriptionEarlyTests(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]
        self.event = {'unit_ids': ['u1'], 'shots': []}
        self.items = {row['id']: row for row in self.r['items']}
        self.units = {unit['id']: unit for unit in self.b['story_units']}

    def prepare(self, formal=True):
        return draft.prepare_shot(self.raw, self.scene['initial_state'], self.n, self.items,
            self.scene, units=self.units, project=self.p,
            **({'event': self.event} if formal else {}))

    def test_manual_scene_code_is_rejected_without_mutating_writer(self):
        self.scene['description'] = 'Scene2007｜木门旁有窗；白天自然光。'
        before = copy.deepcopy((self.scene, self.event, self.raw))
        with self.assertRaisesRegex(ValueError, 'DRAFT_SCENE_DESCRIPTION_NO_MANUAL_CODES'):
            self.prepare()
        self.assertEqual((self.scene, self.event, self.raw), before)

    def test_other_manual_resource_codes_follow_same_existing_rule(self):
        for code in ('Image1004', 'Prop3008', 'Audio1001', 'imageA'):
            with self.subTest(code=code):
                self.scene['description'] = code + '｜木门旁有窗。'
                with self.assertRaisesRegex(ValueError, 'DRAFT_SCENE_DESCRIPTION_NO_MANUAL_CODES'):
                    self.prepare()

    def test_actual_source_literal_code_is_protected(self):
        self.scene['description'] = '壁面原文：“Scene2007”；白天自然光。'
        view = self.prepare()
        self.assertIn('原文：“Scene2007”', view['visual_preview']['global_scene'])

    def test_basis_code_remains_internal_and_normal_environment_is_derived_once(self):
        self.scene['basis'] = '采用Scene2007的当前源场关系。'
        view = self.prepare()
        self.assertEqual(view['visual_preview']['global_scene'].count('Scene2007'), 1)
        self.assertEqual(self.scene['basis'], '采用Scene2007的当前源场关系。')

    def test_legacy_omitted_event_keeps_preview_but_final_guard_still_rejects(self):
        self.scene['description'] = 'Scene2007｜木门旁有窗。'
        self.assertIn('Scene2007｜Scene2007', self.prepare(formal=False)['global_scene'])
        self.plan['input_sha256'] = draft.input_subject(self.p, self.r, self.b, self.n)
        with self.assertRaisesRegex(ValueError, 'DRAFT_SCENE_DESCRIPTION_NO_MANUAL_CODES'):
            draft.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_rejected_window_keeps_raw_prefix_and_state(self):
        self.scene['description'] = 'Scene2007｜木门旁有窗。'
        before = copy.deepcopy((self.raw, self.scene['initial_state'], self.event))
        with self.assertRaisesRegex(ValueError, 'DRAFT_SCENE_DESCRIPTION_NO_MANUAL_CODES'):
            draft.prepare_window([self.raw], self.scene['initial_state'], self.n, self.scene,
                project=self.p, root=Path.cwd(), resources=self.r, batch=self.b, event=self.event,
                previous_camera=None, previous_graphic_frame=None)
        self.assertEqual((self.raw, self.scene['initial_state'], self.event), before)


if __name__ == '__main__':
    unittest.main()
