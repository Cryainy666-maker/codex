"""Conditional author information; never a new segment-name gate or content PASS."""
import copy
import unittest
from test_first_draft import inputs
import first_draft as draft


class PurposeExportPreviewTests(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]
        self.items = {row['id']: row for row in self.r['items']}
        self.n['doctor'] = {'name': 'Rafael', 'name_zh': '医生'}

    def prepare(self, raw=None, current=None):
        return draft.prepare_shot(raw or self.raw, current or self.scene['initial_state'],
            self.n, self.items, self.scene, units={u['id']: u for u in self.b['story_units']},
            project=self.p)

    def compose(self):
        self.plan['input_sha256'] = draft.input_subject(self.p, self.r, self.b, self.n)
        return draft.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_real_unresolved_title_is_exposed_without_mutation_or_early_rejection(self):
        self.raw['purpose'] = '决策者转向医生寻找最后的办法'
        before = copy.deepcopy((self.raw, self.scene['initial_state']))
        preview = self.prepare()['purpose_export_preview']
        self.assertEqual(preview['reference_attention']['name'], '医生')
        self.assertEqual(preview['reference_attention']['code'], 'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION')
        self.assertIsNone(preview['current_reference_text'])
        self.assertEqual(preview['opening_reason'], '开篇按源场起态取景；' + self.raw['purpose'])
        self.assertEqual((self.raw, self.scene['initial_state']), before)
        with self.assertRaisesRegex(ValueError, 'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION'):
            self.compose()

    def test_registered_current_name_resolves_without_claiming_semantic_pass(self):
        self.raw['purpose'] = '看清Ana关门后的回应'
        preview = self.prepare()['purpose_export_preview']
        self.assertEqual(preview['current_reference_text'], '看清Image1004关门后的回应')
        self.assertNotIn('reference_attention', preview)
        self.assertIn('不证明通过', preview['scope'])

    def test_nonfirst_internal_purpose_does_not_gain_a_hard_gate(self):
        first = self.prepare()
        later = self.scene['events'][1]['shots'][0]
        later['purpose'] = '内部对照医生，未成为最终段首'
        preview = self.prepare(later, first['state_facts']['end'])['purpose_export_preview']
        self.assertEqual(preview['reference_attention']['name'], '医生')
        result = self.compose()
        self.assertEqual(len(result['segments']), 1)
        self.assertNotIn('医生', result['segments'][0]['continuation']['reason'])

    def test_other_shot_in_final_segment_can_supply_legal_definition(self):
        self.raw['visibility']['offscreen_ids'] = []
        self.raw['purpose'] = '回应Beto的来访'
        preview = self.prepare()['purpose_export_preview']
        self.assertEqual(preview['reference_attention']['name'], 'Beto')
        self.assertEqual(len(self.compose()['segments']), 1)

    def test_explicit_continuation_override_remains_legal(self):
        self.raw['purpose'] = '内部对照医生'
        self.plan['continuations'] = {'EP01_A': {'reason': '开篇直接取当前门内回应'}}
        self.assertIn('reference_attention', self.prepare()['purpose_export_preview'])
        self.assertEqual(self.compose()['segments'][0]['continuation']['reason'], '开篇直接取当前门内回应')

    def test_source_literal_is_protected_and_existing_final_literal_guard_is_retained(self):
        self.raw['purpose'] = '屏幕原文：“医生”'
        preview = self.prepare()['purpose_export_preview']
        self.assertEqual(preview['current_reference_text'], self.raw['purpose'])
        first = self.prepare()
        later = self.scene['events'][1]['shots'][0]
        later['purpose'] = '屏幕原文：“医生'
        preview = self.prepare(later, first['state_facts']['end'])['purpose_export_preview']
        self.assertEqual(preview['reference_attention']['code'], 'VISUAL_LITERAL_BOUNDARY_REQUIRED')
        with self.assertRaisesRegex(ValueError, 'VISUAL_LITERAL_BOUNDARY_REQUIRED'):
            self.compose()

    def test_reason_projection_uses_same_actual_segment_builder(self):
        self.p['config']['segment_max'] = 3
        first = self.prepare()
        later = self.prepare(self.scene['events'][1]['shots'][0], first['state_facts']['end'])
        segments = self.compose()['segments']
        self.assertEqual(first['purpose_export_preview']['opening_reason'], segments[0]['continuation']['reason'])
        self.assertEqual(later['purpose_export_preview']['later_reason'], segments[1]['continuation']['reason'])
        self.assertEqual(later['purpose_export_preview']['edit_plan_reason'], segments[1]['continuation']['edit_plan']['reason'])


if __name__ == '__main__':
    unittest.main()
