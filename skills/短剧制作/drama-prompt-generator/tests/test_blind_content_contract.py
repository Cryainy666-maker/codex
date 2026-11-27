"""Independent semantic counterexamples; synthetic text has no media acceptance."""
import copy
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import text_contract


class BlindContentContract(unittest.TestCase):
    def setUp(self):
        self.project = {'workflow_contract_version': '1.6.7-a', 'project_id': 'synthetic-content-only'}
        self.names = {'ines': {'name': 'Inés Valdés', 'name_zh': '伊内斯·巴尔德斯'},
                      'lucia': {'name': 'Lucía Pérez', 'name_zh': '露西亚·佩雷斯'}}
        self.resources = {'items': [
            {'id': 'r1', 'entity_id': 'ines', 'kind': 'character', 'code': 'Image1001', 'selection': 'adopted'},
            {'id': 'r2', 'entity_id': 'lucia', 'kind': 'character', 'code': 'Image1002', 'selection': 'adopted'},
            {'id': 'scene', 'entity_id': 'room', 'kind': 'scene', 'code': 'Scene2001', 'selection': 'adopted'}],
            'voice_routes': [{'id': 'voice1', 'entity_id': 'ines', 'modes': ['vo', 'dialogue']},
                             {'id': 'voice2', 'entity_id': 'lucia', 'modes': ['offscreen', 'dialogue']}]}
        self.unit = {'id': 'u1', 'episode': '01', 'type': 'vo', 'speaker': 'ines', 'text': 'No iba a volver.'}
        self.shot = {'duration': 2, 'size': '中景', 'motion': 'fixed',
            'purpose': '具体人物静坐时的表情反应', 'framing': 'Image1001单人居中，脸部清楚',
            'picture': 'Image1001保持静坐，右手平放桌面，目光停在门把手上。',
            'space': 'Image1001坐在桌边朝向门口', 'visible_ids': ['ines'],
            'visibility': {'partial_ids': [], 'offscreen_ids': ['lucia']},
            'resource_ids': ['r1', 'scene'], 'context_resource_ids': ['r2'],
            'environment': {'kind': 'scene', 'resource_id': 'scene', 'basis': 'Synthetic binding only'},
            'photography': {'relation': 'cut', 'body': 'fixed', 'composition': ['单人居中']},
            'continuity': {'end_state': 'Image1001仍坐在桌边，右手平放桌面，目光停在门把手上。'},
            'action_ids': [], 'speech': [{'unit_id': 'u1', 'start': 0, 'end': len(self.unit['text']),
                'window_start': 0, 'window_end': 2, 'voice_id': 'voice1', 'performance': '平稳陈述，句尾收低'}]}
        self.batch = {'project_id': self.project['project_id'], 'story_units': [self.unit],
            'segments': [{'id': 'EP01_A', 'episode': '01', 'label': 'A', 'shots': [self.shot]}]}

    def findings(self):
        before = copy.deepcopy((self.project, self.resources, self.batch, self.names))
        result = text_contract.findings(self.project, self.resources, self.batch, self.names)
        self.assertIsInstance(result, list)
        self.assertEqual(before, (self.project, self.resources, self.batch, self.names), 'read-only findings must not rewrite content')
        for row in result:
            self.assertTrue({'code', 'where', 'detail', 'level'} <= set(row))
            self.assertTrue(row['code'])
            self.assertTrue(row['detail'])
            self.assertIn(row['level'], ('error', 'warning'))
            self.assertIn('EP01_A', row['where'])
        return result

    def assert_diagnostic(self, *, warning_only=False):
        result = self.findings()
        self.assertTrue(result, 'Known contradiction must stay visible for correction or manual review')
        if warning_only:
            self.assertTrue(all(row['level'] == 'warning' for row in result), 'Ambiguous mouth movement needs manual review, not an asserted hard semantic verdict')

    def test_concrete_static_person_is_legal(self):
        self.assertEqual(self.findings(), [])

    def test_composition_face_clear_but_bound_person_is_offscreen(self):
        self.shot['photography']['composition'] = ['Image1002面部清楚，Image1001位于前景']
        self.assert_diagnostic()

    def test_framing_face_clear_but_bound_person_is_offscreen(self):
        self.shot['framing'] = 'Image1002面部清楚，眼神停在信纸上'
        self.assert_diagnostic()

    def test_valid_face_clear_person_is_actually_visible(self):
        self.shot['photography']['composition'] = ['Image1001面部清楚，单人居中']
        self.assertEqual(self.findings(), [])

    def test_two_people_picture_requires_two_visible_identities(self):
        for wording in ('两人关系镜，Image1001坐在桌边，另一人留在对侧。',
                        '两人侧面关系，Image1001保持静坐，另一人站在桌对面。'):
            with self.subTest(wording=wording):
                self.shot['picture'] = wording
                self.assert_diagnostic()

    def test_two_people_relation_with_both_visible_is_legal(self):
        self.shot.update(picture='两人侧面关系，Image1001坐在桌边，Image1002站在桌对面。',
                         visible_ids=['ines', 'lucia'], resource_ids=['r1', 'r2', 'scene'], context_resource_ids=[])
        self.shot['visibility']['offscreen_ids'] = []
        self.assertEqual(self.findings(), [])

    def test_hidden_cut_after_action_inside_one_shot_is_diagnosed(self):
        for wording in ('Image1001把信平放桌上；切到另一对象，Image1002低头看信。',
                        'Image1001先抬眼看门，随后切到Image1002的面部反应。'):
            with self.subTest(wording=wording):
                self.shot['picture'] = wording
                self.assert_diagnostic()

    def test_declared_shot_opening_cut_is_legal(self):
        self.shot['picture'] = '切到Image1001的面部，目光仍停在门把手上，右手保持平放桌面。'
        self.assertEqual(self.findings(), [])

    def test_cut_word_in_negative_physical_instruction_is_not_hidden_edit(self):
        self.shot['picture'] = 'Image1001坐在桌边，右手保持平放，不切到其他人物，目光仍停在门上。'
        self.assertEqual(self.findings(), [])

    def test_production_placeholders_in_picture_or_end_state_are_diagnosed(self):
        for wording in ('没有把原句写成开口', '不把这句话演成回忆', '两句之间自然收放'):
            for field in ('picture', 'end_state'):
                with self.subTest(wording=wording, field=field):
                    old = copy.deepcopy(self.shot)
                    if field == 'picture':
                        self.shot['picture'] = wording
                    else:
                        self.shot['continuity']['end_state'] = wording
                    self.assert_diagnostic()
                    self.shot.clear()
                    self.shot.update(old)

    def test_concrete_negative_constraint_and_actual_end_state_are_legal(self):
        self.shot['picture'] = 'Image1001保持静坐，不抬手，不改变坐姿，右手仍平放桌面，目光停在门把手上。'
        self.shot['continuity']['end_state'] = 'Image1001仍坐在原椅上，双唇紧闭，右手未离开桌面。'
        self.assertEqual(self.findings(), [])

    def test_visible_current_vo_speaker_whispers_needs_conflict_diagnostic(self):
        self.shot['picture'] = 'Image1001保持静坐，压低声音耳语，嘴唇随原句开合。'
        self.assert_diagnostic()

    def test_ambiguous_mouth_motion_under_vo_requires_warning_and_manual_review(self):
        self.shot['picture'] = 'Image1001保持静坐，嘴唇轻轻翕动，右手仍平放桌面。'
        self.assert_diagnostic(warning_only=True)

    def test_closed_lip_smile_under_vo_is_legal(self):
        self.shot['picture'] = 'Image1001保持静坐，双唇紧闭地微笑，右手仍平放桌面。'
        self.assertEqual(self.findings(), [])

    def test_legal_offscreen_live_speech_is_not_vo_open_mouth_conflict(self):
        self.unit.update(type='offscreen', speaker='lucia')
        self.shot['speech'][0]['voice_id'] = 'voice2'
        self.shot['picture'] = 'Image1001保持静坐，双唇紧闭，听着画外Image1002的现场耳语，右手仍平放桌面。'
        self.assertEqual(self.findings(), [])

    def test_visible_dialogue_with_actual_lip_motion_is_legal(self):
        self.unit['type'] = 'dialogue'
        self.shot['picture'] = 'Image1001保持静坐，嘴唇随原句开合，压低声音说出对白，右手仍平放桌面。'
        self.assertEqual(self.findings(), [])


if __name__ == '__main__':
    unittest.main()
