"""Independent-review counterexamples: factual plot must not become a hard block."""
import copy
import unittest

from test_first_draft import inputs, d, pw
import text_contract as tc


class AmbiguousImageWorkNotes(unittest.TestCase):
    def prepare(self, value):
        p, r, b, names, plan = inputs()
        scene = plan['scenes'][0]
        raw = copy.deepcopy(scene['events'][0]['shots'][0])
        raw['picture'] = value
        items, errors = d.planning_items(r)
        self.assertEqual(errors, [])
        return d.prepare_shot(raw, copy.deepcopy(scene['initial_state']), names, items, scene,
                              units={u['id']: u for u in b['story_units']}, project=p)

    def test_ordinary_plot_does_not_hard_block(self):
        legal = ['她拿起待补的服装。', '剧场演员发现角色缺失。',
                 '她把待补的衣服放在椅背上。', '她打开空箱，发现道具缺失。',
                 '两人等道具补齐后上台。', '她补齐服装上的珠片。',
                 '屏幕显示“旧址场景待补”。']
        for text in legal:
            with self.subTest(text=text):
                self.assertFalse(tc.internal_work_text(text))
                self.assertFalse(tc.image_work_note(text))
                self.assertTrue(self.prepare(text))
                self.assertTrue(pw.visual_text(text, {}, {'items': []}, {'id': 'x', 'shots': []}, field='picture'))

    def test_explicit_asset_status_is_rejected_in_both_paths(self):
        for text in ['场景素材还未准备好',
                     '待补长桌厅不冒充已验证石地效果', '准确服态仍待补']:
            with self.subTest(text=text):
                self.assertTrue(tc.internal_work_text(text))
                self.assertTrue(tc.image_work_note(text))
                with self.assertRaisesRegex(ValueError, 'DRAFT_INTERNAL_WORK_TEXT'):
                    self.prepare(text)
                with self.assertRaisesRegex(ValueError, 'IMAGE_WORK_NOTE_IN_PROMPT'):
                    pw.visual_text(text, {}, {'items': []}, {'id': 'x', 'shots': []}, field='picture')

    def test_ambiguous_prose_survives_with_nonblocking_attention(self):
        for text in ['待补长桌厅用于宴会。', '旧址场景尚需补齐。',
                     '她准备婚礼，发现服装还缺一套。']:
            with self.subTest(text=text):
                self.assertFalse(tc.image_work_note(text))
                self.assertTrue(tc.possible_image_work_note(text))
                view = self.prepare(text)
                self.assertIn('asset_note_attention', view)
                self.assertTrue(pw.visual_text(text, {}, {'items': []}, {'id': 'x', 'shots': []}, field='picture'))

    def test_quoted_literal_does_not_trigger_ambiguous_attention(self):
        self.assertFalse(tc.possible_image_work_note('屏幕显示“待补长桌厅用于宴会”。'))

    def test_final_check_keeps_ambiguous_signal_as_warning(self):
        p, r, b, names, plan = inputs()
        result = d.compose(p, r, b, names, plan)
        result['segments'][0]['shots'][0]['picture'] = '待补长桌厅用于宴会。'
        findings = [row for row in tc.findings(p, r, result, names)
                    if row['code'] == 'AMBIGUOUS_IMAGE_WORK_NEEDS_REVIEW']
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]['level'], 'warning')


if __name__ == '__main__':
    unittest.main()
