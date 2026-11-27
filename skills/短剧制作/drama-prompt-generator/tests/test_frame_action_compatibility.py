"""Finite explicit framing/action contradictions, not general geometry approval."""
import copy
import unittest

from test_first_draft import inputs, d
import text_contract


class VisibleActionCompatibility(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]
        self.raw.update(picture='Image1004保持双臂抱物，抬脚抵住门下部，推开后脚落稳。',
                        changes={}, speech=[], action_phases=[], action_seconds=2.2)
        self.raw['photography']['composition'] = ['Image1004头至小腿，门扇下部在侧']
        self.raw['visibility']['mouth_visible_ids'] = []

    def findings(self):
        shot = dict(self.raw, state_facts={'start': self.scene['initial_state'], 'end': self.scene['initial_state']})
        return text_contract.frame_visibility_findings(self.r, shot, self.n)

    def codes(self):
        return [row['code'] for row in self.findings()]

    def test_calf_crop_and_foot_contact_requires_review_without_geometric_hard_guess(self):
        before = copy.deepcopy(self.raw)
        rows = [r for r in self.findings() if r['code'] == 'FOOT_CONTACT_CROP_NEEDS_REVIEW']
        self.assertTrue(rows)
        self.assertTrue(all(r['level'] == 'warning' for r in rows))
        self.assertEqual(self.raw, before)

    def test_prepare_uses_same_guard_before_state_is_accepted(self):
        self.raw['photography']['composition'] = ['Image1004头至小腿，右脚和脚门接触点全镜始终在画外']
        with self.assertRaisesRegex(ValueError, 'DRAFT_FRAME_VISIBILITY.*FOOT_ACTION_OUTSIDE_DECLARED_CROP'):
            d.prepare_shot(self.raw, self.scene['initial_state'], self.n, d.planning_items(self.r)[0],
                           self.scene, units={u['id']:u for u in self.b['story_units']},
                           project=self.p, resources=self.r)

    def test_legit_foot_insert_and_explicit_camera_reveal_preserved(self):
        for crop, body in [('Image1004右脚与门板下部的接触局部，头和躯干画外', 'fixed'),
                           ('先取Image1004头至小腿，随后下摇到右脚抵门的接触处', 'tilt'),
                           ('Image1004头至小腿，抬起的右脚进入画幅抵住门板', 'fixed')]:
            with self.subTest(crop=crop):
                self.raw['photography'].update(composition=[crop], body=body)
                self.assertNotIn('FOOT_ACTION_OUTSIDE_DECLARED_CROP', self.codes())

    def test_other_subject_negation_source_literal_and_existing_state_are_legal(self):
        for picture in ['imageA抬脚抵门，Image1004抱物站稳。',
                        'Image1004不抬脚抵门，只保持站姿。',
                        '牌面原文：“Image1004抬脚抵门”。',
                        '起态：Image1004右脚已抵住门下部。Image1004抱物停住。']:
            with self.subTest(picture=picture):
                self.raw['picture'] = picture
                self.assertNotIn('FOOT_ACTION_OUTSIDE_DECLARED_CROP', self.codes())
                self.assertNotIn('FOOT_CONTACT_CROP_NEEDS_REVIEW', self.codes())

    def test_no_head_frame_cannot_start_new_gaze_performance(self):
        self.raw['photography']['composition'] = ['只见Image1004指尖与白领局部，无头部']
        self.raw['picture'] = 'Image1004先把目光从镜头转低到衣领，右手沿领边轻抚。'
        self.assertIn('GAZE_ACTION_OUTSIDE_DECLARED_FRAME', self.codes())

    def test_eyes_visible_or_different_owner_not_falsely_rejected(self):
        self.raw['picture'] = 'Image1004先把目光从镜头转低到衣领。'
        self.raw['photography']['composition'] = ['Image1004眉眼局部，口部在画外']
        self.assertNotIn('GAZE_ACTION_OUTSIDE_DECLARED_FRAME', self.codes())
        self.raw['photography']['composition'] = ['只见imageA指尖与衣领局部，无头部；Image1004正脸在侧']
        self.assertNotIn('GAZE_ACTION_OUTSIDE_DECLARED_FRAME', self.codes())

    def test_persistent_offscreen_gaze_and_source_literals_not_new_performance(self):
        self.raw['photography']['composition'] = ['只见Image1004指尖与白领局部，无头部']
        for picture in ['Image1004右手沿领边轻抚。', 'Image1004没有把目光从镜头转低，只抚领。',
                        '牌面原文：“Image1004先把目光从镜头转低”。',
                        '起态：Image1004视线低看衣领。Image1004右手抚平领边。']:
            with self.subTest(picture=picture):
                self.raw['picture'] = picture
                self.assertNotIn('GAZE_ACTION_OUTSIDE_DECLARED_FRAME', self.codes())

    def test_explicit_later_eye_reveal_is_not_static_no_head_error(self):
        self.raw['photography']['composition'] = ['先只见Image1004指尖与白领局部，无头部；随后上摇到Image1004眉眼']
        self.raw['picture'] = 'Image1004在眉眼入画后把目光从镜头转低到衣领。'
        self.raw['photography']['body'] = 'tilt'
        self.assertNotIn('GAZE_ACTION_OUTSIDE_DECLARED_FRAME', self.codes())

    def test_explicit_invisible_foot_is_not_misread_as_a_positive_reveal(self):
        self.raw['photography']['composition'] = ['Image1004头至小腿，右脚全镜始终不可见']
        self.assertIn('FOOT_ACTION_OUTSIDE_DECLARED_CROP', self.codes())

    def test_future_actions_are_not_current_frame_performance(self):
        self.raw['photography']['composition'] = ['只见Image1004双手，无头部；右脚全镜始终在画外']
        for picture in ['Image1004打算抬眼，当前双手仍停在领边。',
                        'Image1004准备抬脚，当前仍站着。']:
            with self.subTest(picture=picture):
                self.raw['picture'] = picture
                self.assertNotIn('FOOT_ACTION_OUTSIDE_DECLARED_CROP', self.codes())
                self.assertNotIn('GAZE_ACTION_OUTSIDE_DECLARED_FRAME', self.codes())

    def test_actual_construction_context_requires_process_before_photography(self):
        view = d.context(self.p, self.r, self.b, self.n)
        self.assertTrue(view['construction']['camera'].startswith(d.VISIBLE_PROCESS_ORDER))
        self.assertIn('同一raw写picture与changes', view['construction']['camera'])
        self.assertIn('照片/屏幕先实看当前同一矩形', view['construction']['camera'])

    def test_comma_subject_switch_cannot_assign_other_person_gaze_to_hidden_owner(self):
        self.raw['visible_ids'] = ['a', 'b']
        self.raw['photography']['composition'] = ['只见Image1004指尖与衣领，无头部；imageA头肩在侧']
        self.raw['picture'] = 'Image1004扶稳衣领，imageA抬眼看向门。'
        self.assertNotIn('GAZE_ACTION_OUTSIDE_DECLARED_FRAME', self.codes())

    def test_negative_frame_assertions_are_not_positive_hidden_parts(self):
        for crop,picture in [
            ('Image1004双手与头部同框，并非无头部镜','Image1004抬眼看向门。'),
            ('Image1004头至小腿，右脚并非全程画外，抬起时进入画幅','Image1004抬脚抵门。'),
            ('Image1004头至小腿，右脚不再全程在画外','Image1004抬脚抵门。')]:
            with self.subTest(crop=crop):
                self.raw['photography']['composition'] = [crop]
                self.raw['picture'] = picture
                self.assertFalse(any(r['level']=='error' for r in self.findings()))

    def test_revealing_other_actor_or_negated_reveal_cannot_hide_current_error(self):
        self.raw['picture'] = 'Image1004把目光从门转向衣领。'
        self.raw['visible_ids'] = ['a','b']
        for crop in ['先只见Image1004双手，无头部；随后上摇到imageA眼睛，Image1004仍只有双手',
                     '只见Image1004双手，无头部；随后不会上摇到Image1004眼睛',
                     '只见Image1004双手，无头部，不露Image1004正脸']:
            with self.subTest(crop=crop):
                self.raw['photography']['composition'] = [crop]
                self.assertIn('GAZE_ACTION_OUTSIDE_DECLARED_FRAME', self.codes())

    def test_negation_at_gaze_verb_is_not_a_new_action(self):
        self.raw['photography']['composition'] = ['只见Image1004指尖与衣领，无头部']
        self.raw['picture'] = 'Image1004目光从镜头并未转低到衣领，右手保持原位。'
        self.assertNotIn('GAZE_ACTION_OUTSIDE_DECLARED_FRAME', self.codes())

    def test_comma_subject_switch_in_frame_does_not_hide_another_person_head(self):
        self.raw['visible_ids'] = ['a','b']
        self.raw['photography']['composition'] = ['Image1004双手在前景，imageA仅躯干，无头部']
        self.raw['picture'] = 'Image1004抬眼看门。'
        self.assertNotIn('GAZE_ACTION_OUTSIDE_DECLARED_FRAME', self.codes())

    def test_explicit_new_head_look_still_requires_a_visible_head(self):
        self.raw['photography']['composition'] = ['只见Image1004双手，无头部']
        for picture in ['Image1004转头看向门。','Image1004抬头看向门。']:
            with self.subTest(picture=picture):
                self.raw['picture'] = picture
                self.assertIn('GAZE_ACTION_OUTSIDE_DECLARED_FRAME', self.codes())

    def test_earlier_gaze_state_does_not_own_later_arm_direction(self):
        self.raw['photography']['composition'] = ['只见Image1004双手，无头部']
        self.raw['picture'] = 'Image1004目光保持原方向，手臂转向领口。'
        self.assertNotIn('GAZE_ACTION_OUTSIDE_DECLARED_FRAME', self.codes())


if __name__ == '__main__':
    unittest.main()
