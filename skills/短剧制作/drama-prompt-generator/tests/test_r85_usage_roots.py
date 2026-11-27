"""Direct controls for K08's finite fixes, not an overall quality verdict."""
import copy
import unittest
from pathlib import Path
import first_draft as d
import text_contract as tc
import prompt_workflow as pw
from handoff_contract import constraint_scope_context
from test_first_draft import inputs
from test_r83_generation import PartitionPreviewControls


class UsageRootControls(unittest.TestCase):
    def test_missing_or_null_reviews_mean_no_review_for_both_inputs(self):
        for protocol in ('prompt-assets/1','drama-flow/1'):
            rows=[{'id':'x','selection':'candidate','reviews':None},
                  {'id':'kept','reviews':{'visual':{'status':'pending'}}},
                  {'id':'missing'}, {'id':'bad','reviews':[]}, {'id':'bad_text','reviews':''}]
            raw={'protocol':protocol,'project_id':'p','mode':'trial'}
            raw.update({'items':rows} if protocol=='prompt-assets/1' else {'resources':{'items':rows}})
            original=copy.deepcopy(raw)
            received,upstream=pw.receive_assets(Path('inventory.json'),Path('.').resolve(),'p',raw=raw)
            self.assertEqual(received[0],{'id':'x','selection':'candidate','reviews':{}})
            self.assertEqual(received[1],rows[1])
            self.assertEqual(received[2],{'id':'missing','reviews':{}})
            self.assertEqual(received[3:],rows[3:])
            self.assertFalse(upstream['native_binding_verified'])
            self.assertEqual(raw,original)
            project={'project_id':'p','workflow_contract_version':'1.6.7-a'}
            self.assertEqual(pw.upstream_fact_errors(project,{'items':received,'upstream':upstream},received,upstream,Path('.').resolve()),[])

    def test_production_process_note_rejected_at_prepare(self):
        p,r,b,n,plan=inputs(); scene=plan['scenes'][0]
        raw=copy.deepcopy(scene['events'][0]['shots'][0])
        raw['picture']='进食过程已省时至最后一口。Image1004抬头。'
        original=copy.deepcopy(raw)
        with self.assertRaisesRegex(ValueError,'DRAFT_PHYSICAL_WORK_TEXT'):
            d.prepare_shot(raw,scene['initial_state'],n,{x['id']:x for x in r['items']},scene,
                           units={x['id']:x for x in b['story_units']},project=p)
        self.assertEqual(raw,original)

    def test_visible_final_bite_literal_and_transition_not_blanket_banned(self):
        for text in ['Image1004吞下最后一小口，抬离盆口。','Image1004省时地整理桌面。',
                     '原文：“进食过程已省时至最后一口。”']:
            with self.subTest(text=text): self.assertFalse(tc.physical_work_text(text))
        p,r,b,n,plan=inputs();scene=plan['scenes'][0]
        raw=copy.deepcopy(scene['events'][0]['shots'][0])
        raw['transition']='进食过程已省时至最后一口，切至吞咽。'
        d.prepare_shot(raw,scene['initial_state'],n,{x['id']:x for x in r['items']},scene,
                       units={x['id']:x for x in b['story_units']},project=p)

    def test_scoped_role_projection_never_infers_an_identity(self):
        names={key:{'name':key,'source_role_zh':'照护员','direct_description':'imageA 穿绿色工作服'} for key in ['care_old','care_here']}
        first={'shots':[{'visible_ids':['care_here'],'resource_ids':[],'context_resource_ids':[]}]}
        later={'shots':[{'visible_ids':[],'resource_ids':[],'context_resource_ids':[]}]}
        original=copy.deepcopy((names,first,later))
        a=constraint_scope_context('照护员保持本场文字形象。',names,{},first)
        b=constraint_scope_context('照护员保持本场文字形象。',names,{},later)
        self.assertEqual(a['role_mentions'][0]['possible_entity_ids'],['care_here','care_old'])
        self.assertEqual(a['role_mentions'][0]['currently_bound_candidates'],['care_here'])
        self.assertEqual(b['role_mentions'][0]['currently_bound_candidates'],[])
        self.assertFalse(b['role_mentions'][0]['identity_inferred'])
        self.assertFalse(b['quality_verified_by_tool'])
        self.assertEqual((names,first,later),original)

    def test_same_segment_later_shot_binding_and_literal_remain_legal(self):
        names={'care':{'name':'护士','source_role_zh':'照护员','direct_description':'imageA 穿绿色工作服'}}
        seg={'shots':[{'visible_ids':[]},{'visible_ids':['care']}]}
        row=constraint_scope_context('照护员穿绿色工作服。',names,{},seg)
        self.assertEqual(row['role_mentions'][0]['currently_bound_candidates'],['care'])
        self.assertEqual(constraint_scope_context('原文：“照护员”',names,{},seg)['role_mentions'],[])

    def test_moved_prop_shows_retained_position_without_changing_it(self):
        names={'actor':{'name':'甲'},'bowl':{'name':'食盆'}}
        view={'bindings':[{'kind':'prop','reference_role':'visible_reference','id':'bowl','entity_id':'bowl','code':'Prop1','accepted_forms':['食盆']}],
              'state_facts':{'start':{'bowl':{'space':'地面'},'actor':{'space':'食盆前','gaze':'看食盆'}},
                             'end':{'bowl':{'space':'腰间'},'actor':{'space':'食盆前','gaze':'看食盆'}}},
              'known_state_text_differences':[{'entity_id':'bowl','field':'space','before':'地面','after':'腰间'}]}
        before=copy.deepcopy(view['state_facts'])
        d._retained_relation_attention(view,names,'甲端起食盆。',{'bowl':{'entity_id':'bowl','kind':'prop'}})
        diff=view['known_state_text_differences'][0]
        self.assertIn('固定落点',diff['attention'])
        self.assertEqual(view['state_facts'],before)
        self.assertTrue(any(row['field']=='gaze' for row in diff['retained_facts_to_recheck']))

    def test_actual_preview_exposes_scope_without_changing_partition(self):
        control=PartitionPreviewControls('test_decision_fill_is_not_a_partition_hash_cycle_and_render_stays_a9')
        control.setUp();self.addCleanup(control.doCleanups)
        before=control.fixture.containers()
        code,result=control.preview();self.assertEqual(code,0,result)
        self.assertEqual(control.fixture.containers(),before)
        for seg in result['segments']:
            self.assertIn('constraints',seg['constraint_scope'])
            self.assertFalse(seg['constraint_scope']['quality_verified_by_tool'])

if __name__=='__main__':unittest.main()
