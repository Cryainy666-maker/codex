"""R93 tail decision tests: unknown is never negative; no media or quota pass."""
import copy,unittest
import first_draft as draft
import fixed_export
from production_contract import tail_source_errors, continuation_decision_context
import test_segment_reflow84 as fixtures

class TailDecision93(unittest.TestCase):
    def test_repartition_never_turns_unreviewed_into_no_tail(self):
        t=fixtures.SegmentReflow84();t.make([2]*15,[10,15]);before=copy.deepcopy(t.b)
        result=t.propose()
        self.assertTrue(result['changed']);self.assertEqual(t.b,before)
        self.assertTrue(all(s['continuation']['use'] is None for s in result['candidate']['segments']))
        self.assertTrue(all(r['decision'] is None for r in result['continuation_context']))
    def test_unchanged_partition_preserves_actual_explicit_decisions(self):
        t=fixtures.SegmentReflow84();t.make([2]*20,[10,20]);before=copy.deepcopy(t.b)
        result=t.propose();self.assertFalse(result['changed']);self.assertEqual(result['candidate'],before)
    def test_invalid_or_missing_decision_not_false(self):
        for c in ({},{'use':None},{'use':0},{'use':'false'}):
            self.assertIn('CONTINUATION_DECISION_REQUIRED',tail_source_errors(c,[]))
            with self.assertRaisesRegex(ValueError,'CONTINUATION_DECISION_REQUIRED'):
                fixed_export._continuation({'id':'a','continuation':c,'shots':[]},{'segments':[]},'')
    def test_all_explicit_false_is_legal_no_quota(self):
        for i in range(80):self.assertEqual(tail_source_errors({'use':False,'reason':'Current source starts elsewhere'},[]),[])
    def test_planned_missing_real_frame_is_valid_but_not_adopted(self):
        c={'use':True,'from':'a','status':'planned','reason':'Direct compatible initial frame'}
        self.assertEqual(tail_source_errors(c,['a']),[])
        self.assertIn('CONTINUATION_SOURCE_INVALID',tail_source_errors(c,[]))
        self.assertIn('CONTINUATION_STATUS_INVALID',tail_source_errors(dict(c,status='missing'),['a']))
    def test_real_previous_is_distinct_from_older_chosen_tail(self):
        def sh(d,rel,unit):return {'duration':d,'photography':{'relation':rel,'unit_id':unit},'state_facts':{'end':{'hands':'current'}}}
        rows=[{'id':'a','shots':[sh(1.5,'opening','u')]},{'id':'b','shots':[sh(1.2,'continue','u')]},
              {'id':'c','shots':[sh(1.2,'continue','u'),sh(1.8,'cut','v')], 'continuation':{'use':True,'from':'a','status':'planned'}}]
        result=continuation_decision_context(rows)[-1]
        self.assertEqual(result['actual_previous_segment'],'b');self.assertEqual(result['chosen_source_segment'],'a')
        self.assertEqual(result['previous_camera_seconds'],2.7)
        self.assertEqual(result['first_real_cut'],'c/shot02')
        self.assertEqual(result['decision']['use'],True)
        self.assertFalse(result['quality_verified_by_tool'])
    def test_selected_source_context_overlay_does_not_mutate_unjudged_pack(self):
        segments=[{'id':'a','shots':[{'duration':1.7,'photography':{'relation':'cut'}}]},
                  {'id':'b','shots':[{'duration':1.2,'photography':{'relation':'continue'}}], 'continuation':{'use':None}}]
        before=copy.deepcopy(segments)
        decisions={'b':{'use':True,'from':'a','status':'planned','reason':'Specific source'}}
        result=continuation_decision_context(segments,decisions)[-1]
        self.assertEqual(result['decision'],decisions['b']);self.assertEqual(result['chosen_source_segment'],'a')
        self.assertIsNotNone(result['chosen_source_tail']);self.assertEqual(segments,before)
    def test_actual_cli_keeps_selected_source_and_flags_stale_packing_without_writing(self):
        import test_first_draft_cli as cli
        f=cli.FirstDraftCliTests('test_actual_cli_initializes_renderer_path_and_preserves_sources');f.setUp()
        try:
            f.p['config']['segment_max']=3;cli.pw.write(f.root/'project.json',f.p)
            f.plan['construction_contract']=draft.CURRENT_CONSTRUCTION_CONTRACT
            f.plan['input_sha256']=draft.input_subject(f.p,f.r,f.b,f.n,construction_contract=draft.CURRENT_CONSTRUCTION_CONTRACT)
            f.save_plan();initial=draft.run(cli.pw,f.root/'project.json',f.root/'plan.json',preview=True)
            first,last=initial['segments'][0]['id'],initial['segments'][-1]['id']
            f.plan['packing_sha256']=initial['packing_sha256']
            f.plan['continuations']={last:{'use':True,'from':first,'status':'planned','reason':'Synthetic explicit source choice'}}
            f.save_plan();before=f.containers()
            result=draft.run(cli.pw,f.root/'project.json',f.root/'plan.json',preview=True);row=result['segments'][-1]
            self.assertEqual(result['packing_sha256'],initial['packing_sha256'])
            self.assertEqual(row['boundary_context']['chosen_source_segment'],first)
            self.assertEqual(row['boundary_context']['decision'],row['decision'])
            self.assertTrue(row['decision_matches_packing']);self.assertEqual(f.containers(),before)
            self.assertFalse((f.root/'candidate.json').exists())
            f.plan['packing_sha256']='stale';f.save_plan()
            stale=draft.run(cli.pw,f.root/'project.json',f.root/'plan.json',preview=True)['segments'][-1]
            self.assertFalse(stale['decision_matches_packing']);self.assertFalse(stale['boundary_context']['quality_verified_by_tool'])
        finally:f.temp.cleanup()
    def test_episode_reset_cannot_waive_direct_tail_state_conflict(self):
        from production_contract import direct_tail_state_errors
        previous={'state_facts':{'end':{'child':{'hands':'supports wounded arm','space':'near SUV'}}}}
        first={'state_reset':{'kind':'new_episode','reason':'New episode'},'state_facts':{'start':{'child':{'hands':'empty','space':'farther away'}}}}
        self.assertIn('DIRECT_TAIL_START_STATE_JUMP',direct_tail_state_errors(previous,first))
        first['state_facts']['start']=copy.deepcopy(previous['state_facts']['end'])
        self.assertEqual(direct_tail_state_errors(previous,first),[])
        first['state_facts']['start']={}
        self.assertIn('DIRECT_TAIL_REQUIRED_START_STATE_MISSING',direct_tail_state_errors(previous,first))
    def test_cross_episode_real_continue_keeps_actual_predecessor_not_tail_selector(self):
        import handoff_contract as handoff
        a={'id':'EP01_A','episode':'01','shots':[{'photography':{'relation':'cut'}}]}
        first={'photography':{'relation':'continue'},'continuity':{'from':'EP01_A/shot01'}}
        b={'id':'EP02_A','episode':'02','shots':[first], 'continuation':{'use':True,'from':'older_source'}}
        result=handoff.predecessors({'segments':[a,b]})
        self.assertEqual(result[id(first)],(a,a['shots'][0]))
        first['photography']['relation']='opening'
        self.assertIsNone(handoff.predecessors({'segments':[a,b]})[id(first)])
        first['photography']['relation']='continue';first['continuity']['from']='wrong/shot01'
        self.assertIsNone(handoff.predecessors({'segments':[a,b]})[id(first)])
    def test_preview_new_contract_defaults_to_unjudged_but_old_stays_false(self):
        from test_first_draft import inputs
        p,r,b,n,plan=inputs();plan['construction_contract']=draft.CURRENT_CONSTRUCTION_CONTRACT
        plan['input_sha256']=draft.input_subject(p,r,b,n,construction_contract=plan['construction_contract'])
        result=draft.compose(p,r,b,n,plan,preview=True)
        self.assertTrue(all(s['continuation']['use'] is None for s in result['segments']))
        plan['construction_contract']=draft.CONSTRUCTION_CONTRACT
        plan['input_sha256']=draft.input_subject(p,r,b,n,construction_contract=plan['construction_contract'])
        legacy=draft.compose(p,r,b,n,plan,preview=True)
        self.assertTrue(all(s['continuation']['use'] is False for s in legacy['segments']))
if __name__=='__main__':unittest.main()
