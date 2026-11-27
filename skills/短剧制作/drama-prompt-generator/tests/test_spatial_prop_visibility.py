"""Visible prop bindings affect review visibility, never canonical facts."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import first_draft as draft


class PropVisibilityReview(unittest.TestCase):
    def fixture(self):
        facts = {'start': {
            'a': {'space': '沙发左侧', 'hands': '扶住Prop3001', 'gaze': 'Prop3001'},
            'book': {'space': 'Ana双手之间', 'state': '打开'},
            'b': {'space': '门外', 'hands': '没有接触Ana', 'gaze': 'Ana'},
        }, 'end': {}}
        facts['end'] = copy.deepcopy(facts['start'])
        names = {'a': {'name': 'Ana'}, 'b': {'name': 'Ben'}}
        items = {'book-resource': {'id': 'book-resource', 'entity_id': 'book',
                 'kind': 'prop', 'code': 'Prop3001'}}
        bindings = [dict(items['book-resource'], reference_role='visible_reference')]
        return facts, ['a'], names, items, bindings

    def context(self, role='visible_reference', bind=True):
        args = self.fixture()
        args[-1][0]['reference_role'] = role
        if not bind:
            args[-1].clear()
        before = copy.deepcopy(args)
        view = draft._spatial_execution_context(*args, {'picture': 'Ana看着Prop3001。'})
        self.assertEqual(args, before)
        self.assertFalse(view['quality_verified_by_tool'])
        self.assertEqual(set(view['subject_body_states']['start']), {'a'})
        return view

    def test_visible_prop_is_in_frame_for_gaze_and_body_and_not_offscreen(self):
        view = self.context()
        gaze = next(row for row in view['gaze_targets'] if row['entity_id'] == 'a')
        relation = next(row for row in view['body_relations']
                        if row['entity_id'] == 'a' and row['field'] == 'hands')
        prop_owner = next(row for row in view['body_relations'] if row['entity_id'] == 'book')
        for phase in ('start', 'end'):
            self.assertTrue(gaze['phases'][phase]['targets'][0]['states'][0]['in_frame'])
            self.assertTrue(relation['phases'][phase]['targets'][0]['states'][0]['in_frame'])
        self.assertTrue(prop_owner['owner_visible'])
        self.assertNotIn('book', view['offscreen_states'])
        self.assertNotIn('book', view['offscreen_end_states'])

    def test_context_prop_remains_offscreen(self):
        view = self.context(role='context_reference')
        gaze = next(row for row in view['gaze_targets'] if row['entity_id'] == 'a')
        self.assertFalse(gaze['phases']['start']['targets'][0]['states'][0]['in_frame'])
        self.assertIn('book', view['offscreen_states'])
        self.assertNotIn('book', view['execution_states']['start'])

    def test_mention_and_historical_item_do_not_infer_visibility(self):
        view = self.context(bind=False)
        self.assertIn('book', view['offscreen_states'])
        gaze = next(row for row in view['gaze_targets'] if row['entity_id'] == 'a')
        self.assertFalse(gaze['phases']['end']['targets'][0]['states'][0]['in_frame'])

    def test_offscreen_actor_and_inputs_remain_unchanged(self):
        view = self.context()
        actor = next(row for row in view['gaze_targets'] if row['entity_id'] == 'b')
        self.assertFalse(actor['owner_visible'])
        self.assertIn('b', view['offscreen_states'])
        self.assertIn('b', view['offscreen_end_states'])

    def test_nonprop_visible_reference_does_not_promote_offscreen_entity(self):
        for kind in ('character', 'animal', 'scene', 'audio'):
            with self.subTest(kind=kind):
                args = self.fixture()
                args[-1][0]['kind'] = kind
                view = draft._spatial_execution_context(*args)
                self.assertIn('book', view['offscreen_states'])

    def test_resource_id_fallback_and_missing_facts_do_not_invent_state(self):
        args = self.fixture()
        item = dict(args[3].pop('book-resource'), id='book', entity_id=None)
        args[3]['book'] = item
        args[4][:] = [dict(item, reference_role='visible_reference')]
        view = draft._spatial_execution_context(*args)
        self.assertNotIn('book', view['offscreen_states'])
        self.assertIn('book', view['execution_states']['start'])
        for phase in ('start', 'end'):
            args[0][phase].pop('book')
        before = copy.deepcopy(args)
        missing = draft._spatial_execution_context(*args)
        self.assertEqual(args, before)
        self.assertNotIn('book', missing['execution_states']['start'])


if __name__ == '__main__':
    unittest.main()
