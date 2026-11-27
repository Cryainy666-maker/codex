"""Work-note counterexamples and legal source/action controls."""
import copy
import unittest

from test_first_draft import inputs, d
from test_first_draft import pw
import text_contract as tc


class MissingAssetNotes(unittest.TestCase):
    def test_observed_notes_and_nearby_variants_are_caught(self):
        notes = [
            '待补长桌厅不冒充已验证石地效果',
            '旧址场景待补',
            '母亲清理食材围裙形态，准确服态仍待补',
            '角色造型尚待补',
            '场景还待补',
            '待补的婚纱图片',
            '待补全景图',
            '当前布景未生成',
            'Image1001的服态仍待补',
        ]
        for text in notes:
            with self.subTest(text=text):
                self.assertTrue(tc.internal_work_text(text))
                self.assertTrue(tc.image_work_note(text))

    def test_normal_action_and_source_literal_are_not_work_notes(self):
        legal = [
            '等待补偿后她走出房间。',
            '她把待补的衣服放在椅背上。',
            '他摊开待补写的报告。',
            '她坐在镜前等待补妆。',
            '修补待补的衣服后，她走出房间。',
            '待补充的场景布置写在手账里。',
            '屏幕显示“旧址场景待补”。',
            '屏幕显示“待补的长桌厅”。',
            '纸牌原文：“准确服态仍待补”。',
        ]
        for text in legal:
            with self.subTest(text=text):
                self.assertFalse(tc.internal_work_text(text))
                self.assertFalse(tc.image_work_note(text))
        self.assertTrue(tc.internal_work_text('纸牌原文：“旧址场景待补”；准确服态仍待补'))

    def test_preparation_rejects_actual_note_in_constraints_picture_or_inherited_state(self):
        for field in ('constraints', 'picture', 'state'):
            with self.subTest(field=field):
                p, r, b, names, plan = inputs()
                scene = plan['scenes'][0]
                raw = copy.deepcopy(scene['events'][0]['shots'][0])
                current = copy.deepcopy(scene['initial_state'])
                if field == 'constraints':
                    scene['constraints'] = '待补长桌厅不冒充已验证石地效果'
                elif field == 'picture':
                    raw['picture'] += '；旧址场景待补'
                else:
                    current['a']['state'] = '准确服态仍待补'
                items, errors = d.planning_items(r)
                self.assertEqual(errors, [])
                with self.assertRaisesRegex(ValueError, 'DRAFT_INTERNAL_WORK_TEXT'):
                    d.prepare_shot(raw, current, names, items, scene,
                                   units={u['id']: u for u in b['story_units']}, project=p)

    def test_direct_public_projection_cannot_bypass_note_guard(self):
        with self.assertRaisesRegex(ValueError, 'IMAGE_WORK_NOTE_IN_PROMPT'):
            pw.visual_text('旧址场景待补', {}, {'items': []}, {'id': 'x', 'shots': []}, field='constraints')


if __name__ == '__main__':
    unittest.main()
