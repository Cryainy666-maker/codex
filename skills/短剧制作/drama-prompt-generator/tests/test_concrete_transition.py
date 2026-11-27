"""Authored edit relations stay precise; old placeholders and continuation remain explicit."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import workflow_contract as contract


class ConcreteTransition(unittest.TestCase):
    def test_concrete_cut_wording_is_not_prefixed_or_rewritten(self):
        for value in ('由毯边的小车叠化到傍晚沙发，省略其间时间。',
                      'L-cut：切到文件证据，当前同句现场声继续至句末。',
                      '硬切至听者侧脸，保留右手持杯。',
                      '切换至本镜设计取景；已到次日上午，包扎仍在'):
            with self.subTest(value=value):
                self.assertEqual(contract.edit_transition('cut', value), value)

    def test_concrete_opening_has_no_duplicate_prefix(self):
        value = '开篇建立男孩与摇篮的距离。'
        self.assertEqual(contract.edit_transition('opening', value), value)

    def test_opening_fallback_remains_but_cut_placeholder_stays_unplanned(self):
        for relation, value in (('opening', '开篇取景'), ('cut', '转场待设计')):
            self.assertEqual(contract.edit_transition(relation, '切换至本镜设计取景'), value)
            self.assertEqual(contract.edit_transition(relation, value), value)

    def test_continuation_still_keeps_state_and_nonreplay_instruction_once(self):
        prefix = '延续前镜，承接动作与状态，不重演已完成动作'
        self.assertEqual(contract.edit_transition('continue', '保持手腕接触'), prefix + '；保持手腕接触')
        self.assertEqual(contract.edit_transition('continue', prefix), prefix)
        self.assertEqual(contract.edit_transition('continue', '切换至本镜设计取景'), prefix)

    def test_already_prefixed_continuation_preserves_original_details_and_separator(self):
        prefix = '延续前镜，承接动作与状态，不重演已完成动作'
        for separator in ('；', ';'):
            value = prefix + separator + '保持右手与杯柄接触，目光仍朝门口。'
            with self.subTest(separator=separator):
                self.assertEqual(contract.edit_transition('continue', value), value)

    def test_continuation_wrapper_is_idempotent(self):
        value = contract.edit_transition('continue', '保持手腕接触')
        self.assertEqual(contract.edit_transition('continue', value), value)

    def test_existing_repeated_author_text_is_not_recursively_cleaned(self):
        prefix = '延续前镜，承接动作与状态，不重演已完成动作'
        value = prefix + '；' + prefix + '；保持手腕接触'
        self.assertEqual(contract.edit_transition('continue', value), value)

    def test_similar_or_nonleading_prefix_text_is_not_mistaken_for_the_boundary(self):
        prefix = '延续前镜，承接动作与状态，不重演已完成动作'
        for value in (prefix + '的瞬间仍保持接触', '保持手腕接触；' + prefix + '；继续等待'):
            with self.subTest(value=value):
                self.assertEqual(contract.edit_transition('continue', value), prefix + '；' + value)
        for relation in ('opening', 'cut'):
            value = prefix + '；保留作者原文'
            self.assertEqual(contract.edit_transition(relation, value), value)


if __name__ == '__main__':
    unittest.main()
