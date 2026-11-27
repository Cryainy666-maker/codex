"""Explicit chosen references in the real authoring template, without alias guesses."""
import copy
import re
import unittest
from pathlib import Path

import first_draft as draft
from test_first_draft import inputs


class ExplicitPropReferenceTemplate(unittest.TestCase):
    def setUp(self):
        self.project, self.resources, self.batch, self.names, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][1]['shots'][0]
        self.items = {r['id']: r for r in self.resources['items']}
        self.items['phone']['name'] = 'P_recorded_long_asset_name_candidate_v03'

    def template(self):
        text = (Path(__file__).resolve().parents[1] / 'assets' / 'write-plan.md').read_text(encoding='utf-8')
        match = re.search(r'```python\n(# explicit-prop-reference\n.*?)\n```', text, re.S)
        self.assertIsNotNone(match, 'actual executable reference-choice template is missing')
        return match.group(1)

    def construct(self):
        scope = {'items': self.items, 'prop_resource_id': 'phone', 'actor_visual': 'Image1004'}
        exec(compile(self.template(), 'actual explicit prop reference template', 'exec'), scope)
        self.raw['picture'] = scope['picture']
        self.raw['photography']['composition'] = scope['composition']
        return scope

    def prepare(self):
        return draft.prepare_shot(self.raw, self.scene['initial_state'], self.names,
            self.items, self.scene, units={u['id']: u for u in self.batch['story_units']})

    def test_original_short_form_is_not_automatically_guessed_or_rejected(self):
        self.raw['picture'] = 'Image1004右手按住文件夹边角。'
        self.raw['photography']['composition'] = ['Image1004右手与文件夹同框']
        self.raw['source_literal_spans'] = []
        before = copy.deepcopy((self.items, self.names, self.batch))
        view = self.prepare()
        self.assertIn('文件夹', view['visual_preview']['picture'])
        self.assertNotIn('Prop3008', view['visual_preview']['picture'])
        self.assertEqual((self.items, self.names, self.batch), before)
        # This is the preserved limitation, not a claim of code-only wording acceptance.

    def test_chosen_code_enters_real_prepared_picture_and_composition(self):
        source_before = copy.deepcopy(self.batch['story_units'])
        self.construct()
        view = self.prepare()
        self.assertIn('Prop3008边角', view['visual_preview']['picture'])
        self.assertIn('Prop3008', view['visual_preview']['lens/framing'])
        self.assertIn('边角', view['visual_preview']['picture'])
        self.assertEqual(self.batch['story_units'], source_before)

    def test_another_current_code_is_used_without_previous_project_or_filename_inference(self):
        self.items['phone']['code'] = 'Prop6482'
        self.construct()
        view = self.prepare()
        self.assertIn('Prop6482', view['visual_preview']['picture'])
        self.assertNotIn('Prop3008', view['visual_preview']['picture'])
        self.assertNotIn(self.items['phone']['name'], view['visual_preview']['picture'])

    def test_source_literal_and_unrelated_environment_are_not_globally_replaced(self):
        original = copy.deepcopy((self.batch['story_units'], self.scene['description'], self.raw['speech']))
        self.construct()
        view = self.prepare()
        self.assertIn('Confirmo, Ana.', view['visual_preview']['picture'])
        self.assertEqual((self.batch['story_units'], self.scene['description'], self.raw['speech']), original)


if __name__ == '__main__':
    unittest.main()
