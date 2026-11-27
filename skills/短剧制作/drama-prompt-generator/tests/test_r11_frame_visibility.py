"""Finite frame declarations, not semantic composition or prop-state acceptance."""
import copy
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import text_contract as tc


class FrameVisibilityTests(unittest.TestCase):
    def setUp(self):
        self.resources = {'items': [
            {'id': 'a', 'code': 'Image1001', 'kind': 'character', 'entity_id': 'a'},
            {'id': 'b', 'code': 'Image1002', 'kind': 'character', 'entity_id': 'b'}]}
        self.names = {'a': {'name': '安娜', 'name_es': 'Ana'},
                      'b': {'name': '贝拉', 'name_es': 'Bella', 'aliases': ['贝女士']},
                      'guest': {'name': '访客', 'direct_description': 'imageA 临时访客'}}
        self.shot = {'visible_ids': ['a'], 'visibility': {'partial_ids': [],
            'offscreen_ids': ['b'], 'mouth_visible_ids': []}, 'picture': '安娜站在门内。',
            'photography': {'composition': ['Image1001面部清晰可见']}, 'framing': ''}

    def findings(self, composition):
        shot = copy.deepcopy(self.shot)
        shot['photography']['composition'] = composition if isinstance(composition, list) else [composition]
        return tc.frame_visibility_findings(self.resources, shot, self.names, 'EP01_A/shot01')

    def test_explicit_departed_shoulder_hand_and_existing_face_are_rejected(self):
        for text in ('Image1002肩缘', 'Image1002右肩入画', 'Image1002肩部占据前景',
                     'Image1002左手清晰可见', 'Image1002手部入画', 'Image1002面部清楚',
                     'Image1002肩缘与Image1001面部同框', '前景为Image1002肩缘'):
            with self.subTest(text=text):
                result = self.findings(text)
                self.assertTrue(any(f['code'] == 'FRAMED_PERSON_NOT_VISIBLE' and f['level'] == 'error'
                                    for f in result), result)

    def test_names_aliases_and_declared_temporary_code_share_the_same_gate(self):
        for text in ('Bella肩缘入画', '贝女士右手入画', 'imageA肩缘入画'):
            with self.subTest(text=text):
                self.assertIn('FRAMED_PERSON_NOT_VISIBLE', {f['code'] for f in self.findings(text)})

    def test_visible_partial_shoulder_or_hand_is_legal(self):
        self.shot['visible_ids'].append('b')
        self.shot['visibility'] = {'partial_ids': ['b'], 'offscreen_ids': [], 'mouth_visible_ids': []}
        self.assertEqual(self.findings('Image1002肩缘与Image1001面部同框'), [])
        self.assertEqual(self.findings('Image1002右手入画'), [])

    def test_negative_offscreen_future_and_literal_mentions_do_not_assert_visibility(self):
        controls = ['不要Image1002肩缘入画', '不要让Image1002肩缘入画',
            '不让Image1002肩缘入画', 'Image1002肩缘不入画', 'Image1002肩缘不可见',
            '画外Image1002肩缘', '画外的Image1002肩缘', 'Image1002肩缘在画外',
            '准备让Image1002肩缘入画', '等Image1002肩缘入画再开始',
            '在Image1002肩缘入画前保持空镜', '不要让两人同框', '等两人同框再开拍',
            '不是两人同框，只取Image1001面部', '并非两人同框，只取Image1001面部',
            '并不是两人同框，只取Image1001面部',
            '屏幕原文：“Image1002肩缘入画”', '纸面写着“两人同框”']
        for text in controls:
            with self.subTest(text=text): self.assertEqual(self.findings(text), [])
        self.assertIn('TWO_PERSON_FRAME_REQUIRES_TWO_VISIBLE', {f['code'] for f in
            self.findings('不是两人关系镜；本镜两人同框')})

    def test_looking_past_person_does_not_declare_their_body_visible(self):
        for text in ('越过Image1002看Image1001', '越过Image1002肩缘看Image1001',
                     '机位在Image1002肩后，取Image1001面部',
                     '越过Image1002肩缘，Image1001面部清晰可见'):
            with self.subTest(text=text): self.assertEqual(self.findings(text), [])
        self.assertIn('FRAMED_PERSON_NOT_VISIBLE', {f['code'] for f in
            self.findings('越过Image1002看Image1001；Image1002肩缘明确入画')})

    def test_formal_code_prefix_does_not_match_another_code(self):
        self.assertEqual(self.findings('Image10020肩缘入画'), [])

    def test_framing_warning_and_two_person_error_keep_existing_levels(self):
        self.shot['framing'] = 'Image1002右手入画'
        result = self.findings('Image1001面部清晰可见')
        self.assertTrue(any(f['code'] == 'FRAMED_PERSON_NOT_VISIBLE' and f['level'] == 'warning' for f in result))
        self.shot['framing'] = ''
        self.assertIn('TWO_PERSON_FRAME_REQUIRES_TWO_VISIBLE', {f['code'] for f in self.findings('两人同框')})

    def test_batch_path_uses_the_same_single_shot_findings(self):
        project = {'workflow_contract_version': '1.6.7-a'}
        self.shot['photography']['composition'] = ['Image1002肩缘']
        direct = tc.frame_visibility_findings(self.resources, self.shot, self.names, 'EP01_A/shot01')
        batch = {'segments': [{'id': 'EP01_A', 'episode': '01', 'shots': [self.shot]}]}
        found = tc.findings(project, self.resources, batch, self.names)
        self.assertEqual([f for f in found if f['code'] == 'FRAMED_PERSON_NOT_VISIBLE'], direct)


if __name__ == '__main__': unittest.main()
