"""Real source22 regression: coded missing-image notes must not enter prompt bodies."""
import copy
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs, d
from test_workflow import Fixture, w
import text_contract as tc


class CodedPendingImageNote(unittest.TestCase):
    def test_real_explicit_statuses_are_detected(self):
        samples = (
            'Image1027为待补十三岁旧裙破袖状态。',
            'Scene2029为待补夜间门口。',
            'Image1027为同日十三岁旧裙破袖待补形象。',
            'Image1004为待补的十三岁旧裙破袖状态。',
            'Image1004为尚待补齐的十三岁旧裙人物形象。',
            'Prop3025为待补手机。',
            'Scene2030为待补本址夜厨房。')
        for text in samples:
            with self.subTest(text=text):
                self.assertTrue(tc.internal_work_text(text))
                self.assertTrue(tc.image_work_note(text))

    def test_explicit_status_rejected_before_first_shot_is_committed(self):
        p, r, b, names, plan = inputs()
        scene = plan['scenes'][0]
        scene['constraints'] = 'Image1004为待补十三岁旧裙破袖状态。'
        raw = copy.deepcopy(scene['events'][0]['shots'][0])
        items, errors = d.planning_items(r)
        self.assertFalse(errors)
        with self.assertRaisesRegex(ValueError, 'DRAFT_INTERNAL_WORK_TEXT:constraints'):
            d.prepare_shot(raw, copy.deepcopy(scene['initial_state']), names, items, scene,
                           units={u['id']: u for u in b['story_units']}, project=p)

    def test_original_quoted_words_and_actual_physical_repair_are_preserved(self):
        for text in ('屏幕显示“Image1027为待补十三岁旧裙破袖状态”。',
                     'Image1004拿起待补的旧裙，低头缝上破袖。',
                     'Prop3008是待补修的手机壳。',
                     'Prop3008是待补漆的旧手机，机壳掉漆。',
                     'Scene2007是待补漏的旧房间，窗边摆着桶。',
                     'Image1004的袖口破损，保持原状。',
                     '她等待补偿后离开。'):
            with self.subTest(text=text):
                self.assertFalse(tc.internal_work_text(text))
                self.assertFalse(tc.image_work_note(text))

    def test_actual_repair_constraints_survive_preparation(self):
        for value in ('Prop3008是待补漆的旧手机，机壳掉漆。',
                      'Scene2007是待补漏的旧房间，窗边摆着桶。'):
            with self.subTest(value=value):
                p, r, b, names, plan = inputs()
                scene = plan['scenes'][0]
                scene['constraints'] = value
                raw = copy.deepcopy(scene['events'][0]['shots'][0])
                items, _ = d.planning_items(r)
                self.assertTrue(d.prepare_shot(raw, scene['initial_state'], names, items, scene,
                    units={u['id']: u for u in b['story_units']}, project=p))

    def test_ambiguous_coded_physical_place_requires_reading_without_hard_block(self):
        value = 'Scene2007为待补的夜间门口。'
        self.assertFalse(tc.image_work_note(value))
        self.assertTrue(tc.possible_image_work_note(value))
        p, r, b, names, plan = inputs()
        scene = plan['scenes'][0]
        scene['constraints'] = value
        items, _ = d.planning_items(r)
        view = d.prepare_shot(scene['events'][0]['shots'][0], scene['initial_state'], names, items,
                             scene, units={u['id']: u for u in b['story_units']}, project=p)
        self.assertTrue(view['asset_note_attention'])

    def test_native_check_flags_copied_constraint(self):
        with tempfile.TemporaryDirectory() as folder:
            f = Fixture(Path(folder) / 'case')
            f.p['workflow_contract_version'] = '1.6.7-a'
            f.b['segments'][0]['constraints'] = 'Scene2030为待补本址夜厨房。'
            w.save_task(f.pp, f.p, f.rp, f.r, f.bp, f.b)
            report = w.check(f.pp, 'draft')
            self.assertTrue(any(e['code'] == 'INTERNAL_WORK_TEXT_IN_PROMPT'
                                and 'constraints' in e['where'] for e in report['errors']))


if __name__ == '__main__':
    unittest.main()
