"""SYNTHETIC reminders about retained facts, never automatic spatial verdicts."""
import copy
import unittest

from test_first_draft import inputs, d


class RetainedRelationAttention(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.current = self.scene['initial_state']
        self.current['a'] = {'space': '门槛原处站立，面向屋内',
                             'hands': '右手持手机，左手空着', 'gaze': 'Beto'}
        self.current['b'] = {'space': '窗边原处站立', 'hands': '双手空着', 'gaze': '门槛处Ana'}
        self.raw = copy.deepcopy(self.scene['events'][0]['shots'][0])
        self.raw.update(picture='Image1004向桌边走一步停稳，手中物品保持。',
                        changes={'a': {'space': '桌边站立，面向桌面', 'gaze': '桌面'}})
        self.items, _ = d.planning_items(self.r)

    def prepare(self, *, with_context=True):
        return d.prepare_shot(self.raw, self.current, self.n, self.items, self.scene,
            units={u['id']: u for u in self.b['story_units']} if with_context else None,
            project=self.p if with_context else None, resources=self.r)

    def retained(self, identity='a'):
        changes = self.prepare()['known_state_text_differences']
        return next(row for row in changes if row['entity_id'] == identity and row['field'] == 'space').get('retained_facts_to_recheck')

    def test_moving_person_shows_own_retained_hand_and_others_explicit_old_gaze(self):
        rows = self.retained()
        self.assertIsInstance(rows, list)
        fields = {(row['entity_id'], row['field']): row for row in rows}
        self.assertEqual(fields['a', 'hands']['value'], '右手持手机，左手空着')
        self.assertEqual(fields['b', 'gaze']['value'], '门槛处Ana')
        self.assertNotIn(('a', 'gaze'), fields)
        self.assertNotIn(('b', 'hands'), fields)

    def test_current_bound_image_code_and_valid_alias_both_locate_dependency(self):
        self.n['a']['aliases'] = ['安娜']
        for gaze in ('门槛处Image1004', '门槛处安娜'):
            with self.subTest(gaze=gaze):
                self.current['b']['gaze'] = gaze
                self.assertTrue(any(row['entity_id'] == 'b' and row['value'] == gaze for row in self.retained()))

    def test_current_bound_prop_code_also_locates_another_persons_retained_hand(self):
        self.current['phone'] = {'space': '右手中', 'state': '屏幕亮着'}
        self.current['a']['hands'] = '右手持Prop3008，左手空着'
        self.raw['resource_ids'].append('phone')
        self.raw['changes'] = {'phone': {'space': '桌面'}}
        self.raw['picture'] = 'Image1004把Prop3008放在桌面后松开。'
        rows = self.retained('phone')
        self.assertTrue(any(row['entity_id'] == 'a' and row['field'] == 'hands' for row in rows))

    def test_unrelated_text_and_protected_name_do_not_create_dependency(self):
        for gaze in ('窗外无关的空地', '门牌原文：“Ana”', '门槛处Anabel'):
            with self.subTest(gaze=gaze):
                self.current['b']['gaze'] = gaze
                rows = self.retained()
                self.assertFalse(any(row['entity_id'] == 'b' for row in rows))

    def test_changed_related_field_is_not_listed_as_retained(self):
        self.raw['changes']['b'] = {'gaze': '桌边Ana'}
        self.assertFalse(any(row['entity_id'] == 'b' for row in self.retained()))

    def test_unbound_variant_code_old_alias_and_pronoun_do_not_guess_dependency(self):
        self.r['items'].append(dict(self.r['items'][1], id='another_a', code='Image1099'))
        for gaze in ('门槛处Image1099', '门槛处OldAna', '门槛处的她'):
            with self.subTest(gaze=gaze):
                self.current['b']['gaze'] = gaze
                self.assertFalse(any(row['entity_id'] == 'b' for row in self.retained()))

    def test_same_name_ambiguity_is_marked_without_asserting_unique_identity(self):
        self.n['c'] = {'name': 'Ana', 'direct_description': '另一位同名成年访客'}
        rows = self.retained()
        row = next(row for row in rows if row['entity_id'] == 'b')
        self.assertEqual(row['reference'], 'ambiguous_current_name')

    def test_other_longer_current_name_does_not_refer_to_shorter_target(self):
        self.n['c'] = {'name': 'Ana María', 'direct_description': '另一位成年访客'}
        self.current['b']['gaze'] = '门槛处Ana María'
        self.assertFalse(any(row['entity_id'] == 'b' for row in self.retained()))

    def test_original_unicode_spelling_is_preserved_when_casefold_changes_length(self):
        self.n['a']['name'] = 'Mara Weiß'
        self.current['b']['gaze'] = '门槛处Mara Weiß'
        self.assertTrue(any(row['entity_id'] == 'b' for row in self.retained()))

    def test_hidden_unclosed_literal_does_not_turn_attention_into_new_rejection(self):
        self.current['b']['gaze'] = '门牌原文：“无关文字'
        self.assertFalse(any(row['entity_id'] == 'b' for row in self.retained()))

    def test_legal_held_object_and_continuing_gaze_are_not_changed_or_rejected(self):
        self.raw['changes']['a'].pop('gaze')
        before = copy.deepcopy((self.p, self.r, self.b, self.n, self.raw, self.current))
        view = self.prepare()
        self.assertEqual(view['state_facts']['end']['a']['hands'], self.current['a']['hands'])
        self.assertEqual(view['state_facts']['end']['a']['gaze'], self.current['a']['gaze'])
        self.assertEqual((self.p, self.r, self.b, self.n, self.raw, self.current), before)
        self.assertTrue(self.retained())
        self.assertNotIn('error', self.retained()[0])

    def test_static_space_clarification_is_only_a_recheck_cue(self):
        self.raw['changes']['a']['space'] = '门槛原处已站稳，身体仍朝屋内'
        self.raw['picture'] = 'Image1004保持原地站姿，没有移动。'
        self.assertTrue(self.retained())
        self.assertEqual(self.prepare()['state_facts']['end']['a']['space'], self.raw['changes']['a']['space'])

    def test_changed_hands_exposes_own_retained_old_object_state_in_gaze(self):
        self.current['a']['gaze'] = '看回床上合着的个人相册'
        self.raw['changes'] = {'a': {'hands': '左手压下封面，右手扶已打开上封面'}}
        self.raw['picture'] = 'Image1004掀开相册上封面后扶稳。'
        change = self.prepare()['known_state_text_differences'][0]
        self.assertTrue(any(row['entity_id'] == 'a' and row['field'] == 'gaze'
                            and row['value'] == self.current['a']['gaze']
                            for row in change.get('retained_facts_to_recheck', [])))

    def test_state_change_with_explicit_prop_reference_remains_only_a_reminder(self):
        self.current['phone'] = {'space': '桌上', 'state': '屏幕暗着'}
        self.current['a']['gaze'] = '看着桌上Prop3008'
        self.raw['resource_ids'].append('phone')
        self.raw['changes'] = {'phone': {'state': '屏幕亮起'}}
        self.raw['picture'] = '桌上Prop3008屏幕亮起，Image1004保持原姿。'
        before = copy.deepcopy((self.raw, self.current))
        change = self.prepare()['known_state_text_differences'][0]
        self.assertTrue(any(row['entity_id'] == 'a' and row['field'] == 'gaze'
                            for row in change.get('retained_facts_to_recheck', [])))
        self.assertEqual((self.raw, self.current), before)

    def test_gaze_change_exposes_own_retained_space_but_legacy_context_adds_no_relation_list(self):
        self.raw['changes'] = {'a': {'gaze': '桌面'}}
        change = self.prepare()['known_state_text_differences'][0]
        self.assertEqual(change['field'], 'gaze')
        self.assertTrue(any(row['entity_id'] == 'a' and row['field'] == 'space'
                            for row in change['retained_facts_to_recheck']))
        self.raw['changes'] = {'a': {'space': '桌边站立，面向桌面'}}
        for row in self.prepare(with_context=False)['known_state_text_differences']:
            self.assertNotIn('retained_facts_to_recheck', row)


if __name__ == '__main__':
    unittest.main()
