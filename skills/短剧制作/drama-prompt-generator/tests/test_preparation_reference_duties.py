"""Actual prepare/compose boundaries; no automatic creative or media approval."""
import copy
import unittest

import first_draft as draft
from test_first_draft import inputs


class PreparationReferenceDuties(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]
        self.items = {r['id']: r for r in self.r['items']}
        self.units = {u['id']: u for u in self.b['story_units']}

    def prepare(self, formal=True):
        kwargs = {'event': self.scene['events'][0]} if formal else {}
        return draft.prepare_shot(self.raw, self.scene['initial_state'], self.n,
                                  self.items, self.scene, units=self.units, **kwargs)

    def compose(self):
        self.plan['input_sha256'] = draft.input_subject(self.p, self.r, self.b, self.n)
        return draft.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_actual_final_constraint_defaults_are_shown_without_changing_empty_semantics(self):
        default = '参考素材只承担其当前身份、服态、环境或实物职责。'
        for value, expected in [(None, default), ('', '无'), ('无', '无'), ('只参考门框与桌面布局。', '只参考门框与桌面布局。')]:
            with self.subTest(value=value):
                self.scene.pop('constraints', None)
                if value is not None:
                    self.scene['constraints'] = value
                self.assertEqual(self.prepare()['constraints'], expected)
                self.assertEqual(self.compose()['segments'][0]['constraints'], expected)
        self.scene['constraints'] = None
        self.assertEqual(self.prepare()['constraints'], '无')

    def test_segment_scope_constraints_do_not_become_single_shot_visual_rejections(self):
        self.scene['constraints'] = 'Beto留在走廊，门内仅采用当前桌面。'
        self.assertNotIn('b', self.raw['visible_ids'])
        self.assertEqual(self.prepare()['constraints'], self.scene['constraints'])
        self.assertNotIn('constraints', self.prepare()['visual_preview'])

    def test_current_binding_exposes_actual_single_reference_duty_and_upstream_limits(self):
        self.items['actor'].update(selection='candidate', file=None,
            current_use_limit='袖态未采用，只可供身份讨论',
            embedded_environment={'basis': '原上游记录，不推断新的场景'})
        self.raw['state_usage'] = {'actor': '只供身份；袖态按本句剧情中的宽松长袖，不继承卷袖。'}
        view = self.prepare()
        row = next(r for r in view['bindings'] if r['id'] == 'actor')
        self.assertEqual(row['usage_note'], self.raw['state_usage']['actor'])
        self.assertEqual(row['current_use_limit'], self.items['actor']['current_use_limit'])
        self.assertEqual(row['embedded_environment'], self.items['actor']['embedded_environment'])
        self.assertEqual(row['selection'], 'candidate')
        self.assertIsNone(row['file'])
        row['embedded_environment']['basis'] = 'mutated display'
        self.assertNotEqual(row['embedded_environment'], self.items['actor']['embedded_environment'])
        self.assertEqual(self.compose()['segments'][0]['shots'][0]['state_usage'], self.raw['state_usage'])

    def test_formal_prepare_rejects_actual_wrong_or_generic_duty_without_weakening_old_order(self):
        for notes in ([], None, {'actor': 'PASS'}, {'phone': '只供当前手机外壳'}):
            with self.subTest(notes=notes):
                self.raw['state_usage'] = notes
                before = copy.deepcopy((self.raw, self.scene['initial_state']))
                with self.assertRaisesRegex(ValueError, 'STATE_USAGE_INVALID'):
                    self.prepare()
                self.assertTrue(self.prepare(formal=False)['bindings'])
                self.assertEqual((self.raw, self.scene['initial_state']), before)
                with self.assertRaisesRegex(ValueError, 'STATE_USAGE_INVALID'):
                    self.compose()

    def test_formal_multi_reference_duty_is_early_but_single_missing_note_stays_legal(self):
        self.assertTrue(self.prepare()['bindings'])
        second = dict(self.items['actor'], id='actor_other', code='Image1010')
        self.items[second['id']] = second
        self.raw['resource_ids'].append(second['id'])
        self.raw['state_usage'] = {'actor': '采用当前人物脸部身份'}
        with self.assertRaisesRegex(ValueError, 'MULTI_STATE_USAGE_REQUIRED:actor,actor_other'):
            self.prepare()
        self.raw['state_usage']['actor_other'] = '仅采用同一人物本场披肩，不增加第二个人'
        self.assertEqual({r['id'] for r in self.prepare()['bindings']
                          if r['kind'] == 'character' and r['reference_role'] == 'visible_reference'},
                         {'actor', 'actor_other'})

    def test_declared_action_budget_still_needs_process_judgment_and_static_remains_legal(self):
        view = self.prepare()
        self.assertTrue(view['action_seconds_provided'])
        self.assertIn('声明', view['action_budget_attention'])
        self.assertIn('不等于', view['action_budget_attention'])
        self.raw.update(action_ids=[], action_phases=[], changes={})
        self.raw.pop('action_seconds')
        self.assertIsNone(self.prepare()['action_budget_attention'])
        self.raw['action_seconds'] = self.raw['duration']
        self.assertIn('声明', self.prepare()['action_budget_attention'])

    def test_full_world_retains_other_actor_without_inventing_a_follow_or_clearing_gaze(self):
        self.scene['initial_state']['b'].update(space='原桌边，在Alicia旁站立', gaze='看向门口')
        self.raw['changes']['a']['space'] = '门内原桌边前方，站立'
        view = self.prepare()
        self.assertEqual(view['state_facts']['end']['b'], self.scene['initial_state']['b'])
        self.assertNotIn('b', view['state_changes'])


if __name__ == '__main__':
    unittest.main()
