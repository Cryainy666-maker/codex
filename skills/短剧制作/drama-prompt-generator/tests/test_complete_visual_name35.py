"""Explicit complete primary names; default legacy boundaries remain conservative."""
import copy
import unittest
from test_first_draft import inputs
import first_draft as d
import reference_text as rt
from handoff_contract import resolve_visual_text


class CompleteVisualNames(unittest.TestCase):
    def setUp(self):
        self.names = {'short': {'name': '结算', 'visual_name_complete': True},
                      'long': {'name': '结算台'}}
        self.items = {
            'short': {'id': 'short', 'entity_id': 'short', 'kind': 'prop', 'code': 'Prop3004'},
            'long': {'id': 'long', 'entity_id': 'long', 'kind': 'prop', 'code': 'Prop3005'}}
        self.shot = {'resource_ids': ['short', 'long'], 'visible_ids': []}
        self.seg = {'id': 'EP01_A', 'shots': [self.shot]}

    def visual(self, value):
        return resolve_visual_text(value, self.names, self.items, self.seg, self.shot)

    def test_strict_optional_bool_and_primary_required_without_mutation(self):
        for value in (None, 0, 1, 'false', 'true', [], {}):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, 'MUST_BE_BOOLEAN'):
                    rt.visual_reference_forms({'name': '盒', 'visual_name_complete': value})
        for entry in ({'visual_name_complete': True}, {'name': '', 'visual_name_complete': True}):
            with self.assertRaisesRegex(ValueError, 'REQUIRES_PRIMARY_NAME'):
                rt.visual_reference_forms(entry)
        entry = {'name': '结算', 'aliases': ['收银']}
        before = copy.deepcopy(entry)
        self.assertEqual(rt.visual_reference_forms(entry)['complete_visual_forms'], [])
        self.assertEqual(entry, before)

    def test_default_short_form_does_not_consume_unknown_compound(self):
        self.names['short'].pop('visual_name_complete')
        self.shot['resource_ids'] = ['short']
        self.names.pop('long')
        self.assertEqual(self.visual('结算台面在旁；结算 = Prop3004。'), '结算台面在旁；Prop3004。')

    def test_complete_primary_does_not_upgrade_translations_or_aliases(self):
        self.names = {'short': {'name': 'Silver brooch box', 'name_zh': '银海鸟胸针小盒',
                               'zh': '小盒', 'aliases': ['胸针盒'], 'visual_name_complete': True}}
        self.shot['resource_ids'] = ['short']
        self.assertEqual(self.visual('Silver brooch box等她；银海鸟胸针小盒等她；小盒盖在旁；胸针盒架在旁。'),
                         'Prop3004等她；银海鸟胸针小盒等她；小盒盖在旁；胸针盒架在旁。')

    def test_complete_chinese_primary_reaches_prepare_and_actual_compose(self):
        p, r, b, names, plan = inputs()
        names['phone'] = {'name': '银海鸟胸针小盒', 'visual_name_complete': True}
        scene = plan['scenes'][0]
        raw = scene['events'][0]['shots'][0]
        raw['resource_ids'].append('phone')
        raw['picture'] = '银海鸟胸针小盒等她取用；Image1004看向门外。'
        before = copy.deepcopy(b['story_units'])
        view = d.prepare_shot(raw, scene['initial_state'], names, {x['id']: x for x in r['items']},
                              scene, units={x['id']: x for x in b['story_units']})
        self.assertIn('Prop3008等她取用', view['visual_preview']['picture'])
        plan['input_sha256'] = d.input_subject(p, r, b, names)
        result = d.compose(p, r, b, names, plan)
        final = result['segments'][0]['shots'][0]
        rendered = resolve_visual_text(final['picture'], names, {x['id']: x for x in r['items']},
                                       result['segments'][0], final)
        self.assertEqual(rendered, view['visual_preview']['picture'])
        self.assertEqual(b['story_units'], before)

    def test_known_longer_unbound_name_cannot_be_consumed_by_complete_short(self):
        self.shot['resource_ids'] = ['short']
        for value in ('结算台。', '结算台面在旁。'):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'WITHOUT_CURRENT_DEFINITION'):
                self.visual(value)

    def test_known_longer_conservative_form_needs_explicit_code_at_current_occurrence(self):
        for value in ('结算台面在旁。', '结算台；结算台面在旁。',
                      '结算台 = Prop3005；结算台面在旁。'):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'PREFIX_AMBIGUOUS'):
                self.visual(value)

    def test_legal_longer_identity_and_explicit_code_still_work(self):
        self.assertEqual(self.visual('结算台；Prop3005面向客人。'), 'Prop3005；Prop3005面向客人。')
        self.names['long']['visual_name_complete'] = True
        self.assertEqual(self.visual('结算台等她；结算。'), 'Prop3005等她；Prop3004。')

    def test_same_primary_two_current_codes_remains_ambiguous(self):
        self.names['long'].update(name='结算', visual_name_complete=True)
        with self.assertRaisesRegex(ValueError, 'AMBIGUOUS_REQUIRES_EXPLICIT_STATE_CODE'):
            self.visual('结算等她。')

    def test_source_literal_is_exact_and_not_interpreted_as_visual_identity(self):
        value = '屏幕原文：“结算台；结算台面”；结算。'
        self.assertEqual(self.visual(value), '屏幕原文：“结算台；结算台面”；Prop3004。')


if __name__ == '__main__':
    unittest.main()
