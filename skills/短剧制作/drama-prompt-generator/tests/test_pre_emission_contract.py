"""Shared generation-path controls; no semantic, audio or first-draft acceptance."""
import copy
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs
import first_draft as draft
import workflow_contract as contract
import prompt_workflow as pw


class PreEmissionContract(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.raw = self.plan['scenes'][0]['events'][0]['shots'][0]

    def compose(self):
        self.plan['input_sha256'] = draft.input_subject(self.p, self.r, self.b, self.n)
        return draft.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_existing_explicit_undeclared_cut_error_is_rejected_before_emission(self):
        self.raw['picture'] = 'Image1004关门，然后镜头切至门边。'
        with self.assertRaisesRegex(ValueError, 'PICTURE_CONTAINS_UNDECLARED_CUT'):
            self.compose()

    def test_literal_and_negative_cut_mentions_remain_legal(self):
        for value in ('Image1004看着纸条原文：“然后镜头切至门边”。',
                      'Image1004关门，不切到门边。'):
            with self.subTest(value=value):
                self.raw['picture'] = value
                self.assertTrue(self.compose()['segments'])

    def test_state_usage_cannot_claim_a_context_only_resource(self):
        self.raw['context_resource_ids'] = ['phone']
        self.raw['state_usage'] = {'phone': '仅作关系参考，当前没有该手机实物入画'}
        with self.assertRaisesRegex(ValueError, 'STATE_USAGE_INVALID'):
            self.compose()

    def test_state_usage_shared_predicate_preserves_substantive_reason_rules(self):
        for value in ([], {'actor': 'PASS'}, {'actor': '　全部正常。'}, {'actor': None}):
            with self.subTest(value=value):
                self.assertFalse(contract.valid_state_usage(value, ['actor']))
                self.raw['state_usage'] = value
                with self.assertRaisesRegex(ValueError, 'STATE_USAGE_INVALID'):
                    self.compose()
        for value in ({}, {'actor': '采用本镜人物的当下衣着，手臂仍留在门内'}):
            with self.subTest(value=value):
                self.assertTrue(contract.valid_state_usage(value, ['actor']))
                self.raw['state_usage'] = value
                self.assertTrue(self.compose()['segments'])

    def test_same_entity_references_require_each_duty_before_emission(self):
        second=self.plan['scenes'][0]['events'][1]['shots'][0]
        self.r['items'].append({'id':'phone_open','code':'Prop3009','kind':'prop','entity_id':'phone'})
        second['resource_ids'].append('phone_open')
        second['state_usage']={'phone':'封面及边框参考，当前手机始终为同一实物'}
        self.assertEqual(contract.state_usage_groups(second['resource_ids'],
            {r['id']:r for r in self.r['items']}),[['phone','phone_open']])
        with self.assertRaisesRegex(ValueError,'MULTI_STATE_USAGE_REQUIRED:phone,phone_open:scene=s1:scene_shot=2'):
            self.compose()
        second['state_usage']['phone_open']='只提供点亮屏幕的原消息内容，不新增第二部手机'
        self.assertTrue(self.compose()['segments'])

    def test_context_reference_and_different_entity_do_not_require_extra_duties(self):
        second=self.plan['scenes'][0]['events'][1]['shots'][0]
        self.r['items'].append({'id':'phone_open','code':'Prop3009','kind':'prop','entity_id':'phone'})
        second['context_resource_ids']=['phone_open']
        self.assertTrue(self.compose()['segments'])
        second['context_resource_ids']=[];second['resource_ids'].append('phone_open')
        self.r['items'][-1]['entity_id']='different_phone'
        self.assertTrue(self.compose()['segments'])

    def test_context_shows_actual_intake_gaps_without_approving_or_inventing_them(self):
        before=copy.deepcopy((self.p,self.r,self.b,self.n))
        result=draft.context(self.p,self.r,self.b,self.n)
        self.assertIsNone(result['intake']['coarse_segments'])
        self.assertIsNone(result['intake']['appearances'])
        self.assertEqual(result['intake']['source_episodes_without_coarse_rows'],['01'])
        self.b['coarse_segments']=[{'id':'EP01_A','people':['a','b']}]
        self.b['appearances']={'status':'pending','coverage':'unresolved'}
        result=draft.context(self.p,self.r,self.b,self.n)
        self.assertEqual(result['intake']['source_episodes_without_coarse_rows'],[])
        self.assertEqual(result['intake']['appearances']['status'],'pending')
        self.b.pop('coarse_segments');self.b.pop('appearances')
        self.assertEqual((self.p,self.r,self.b,self.n),before)

    def test_context_preserves_embedded_reference_limits_as_unmodified_input(self):
        row=self.r['items'][-1]
        row['embedded_environment']={'kind':'photo','basis':'当前照片只见人物上身，不推测下缘外部位'}
        row['current_use_limit']='身份仍待核，不能用于实际生成'
        result=draft.context(self.p,self.r,self.b,self.n)
        copied=next(r for r in result['resources'] if r['id']==row['id'])
        self.assertEqual(copied['embedded_environment'],row['embedded_environment'])
        self.assertEqual(copied['current_use_limit'],row['current_use_limit'])
        copied['embedded_environment']['basis']='mutated view'
        self.assertNotEqual(copied['embedded_environment'],row['embedded_environment'])

    def test_context_keeps_actual_previous_source_scene_without_invented_carry(self):
        raw = [{'episode': 1, 'scenes': [{'id': 'oldscene', 'heading': 'Previous', 'beats': [
            {'type': 'action', 'speaker': '', 'text': 'Beto recoge el bolso.', 'zh': '贝托拿起包。'},
            {'type': 'dialogue', 'speaker': 'b', 'text': 'Espera.', 'zh': '等等。'}]}]},
            {'episode': 2, 'scenes': [{'id': 'current', 'heading': 'CONTINUACIÓN', 'beats': [
                {k: u[k] for k in ('type', 'speaker', 'text')} for u in self.b['story_units']]}]}]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.b['story_units'] = pw.normalize_script(raw, self.n)
            pw.write(root/'source.json', raw)
            pw.write(root/'names.json', self.n)
            self.p['sources'] = {role: pw.ref(root/name, root) for role, name in
                                 [('script', 'source.json'), ('names', 'names.json')]}
            self.p['_path'] = str(root/'project.json')
            self.p['target_episodes'] = ['02']
            before = copy.deepcopy((self.p, self.r, self.b, self.n))
            result = draft.context(self.p, self.r, self.b, self.n)
            row = result['source_scenes'][0]
            self.assertEqual(result['source_index_status'], 'verified_index')
            self.assertEqual(row['episode'], '02')
            self.assertEqual(row['scene_id'], 'current')
            self.assertEqual(row['units'], self.b['story_units'][2:])
            self.assertEqual(row['previous_scene']['units'], self.b['story_units'][:2])
            self.assertNotIn('initial_state', row)
            self.assertNotIn('reviews', row)
            row['previous_scene']['units'][0]['text'] = 'copy only'
            self.assertEqual((self.p, self.r, self.b, self.n), before)

    def test_missing_scene_metadata_and_missing_audio_do_not_block_text_construction(self):
        self.assertEqual(draft.context(self.p, self.r, self.b, self.n)['source_scenes'], [])
        self.assertIsNone(self.r['voice_routes'][0].get('resource_id'))
        self.assertTrue(self.compose()['segments'])


if __name__ == '__main__':
    unittest.main()
