"""r96 lossless writer view and source-plan repair. Synthetic evidence only."""
import copy
import json
import unittest
from test_first_draft import inputs, d
from workflow_contract import segment_sound_context, planning_items


class DisplayContextTests(unittest.TestCase):
    def fixture(self):
        state = {'space': '门内右侧', 'hands': '持杯', 'gaze': '看门口'}
        facts = {'start': {'a/b~c': state}, 'end': {'a/b~c': dict(state, space='门内左侧')}}
        return {'state_facts': facts, 'projection_basis': {'actual_start': copy.deepcopy(facts['start']), 'actual_end': copy.deepcopy(facts['end'])},
                'spatial_execution_context': {'offscreen_states': copy.deepcopy(facts['start']), 'offscreen_end_states': copy.deepcopy(facts['end']),
                    'subject_body_states': copy.deepcopy(facts), 'gaze_targets': [{'phases': {'start': {'targets': [{'states': [{'entity_id': 'a/b~c', 'state': copy.deepcopy(state)}]}]}}}]},
                'unrelated': '保留源句和审核依据'}

    def test_roundtrip_exact_and_does_not_mutate_canonical(self):
        original = self.fixture(); before = copy.deepcopy(original)
        compact = d.review_view(original)
        self.assertEqual(original, before)
        self.assertEqual(d.expand_review_view(compact), original)
        self.assertLess(len(json.dumps(compact)), len(json.dumps(original)))
        self.assertIn('~1', compact['spatial_execution_context']['offscreen_states']['a/b~c']['$ref'])

    def test_disagreement_is_never_collapsed(self):
        view = self.fixture(); view['projection_basis']['actual_end']['a/b~c']['hands'] = '空手'
        view['spatial_execution_context']['offscreen_states']['a/b~c']['gaze'] = '看窗外'
        result = d.review_view(view)
        self.assertEqual(result['projection_basis']['actual_end'], view['projection_basis']['actual_end'])
        self.assertEqual(d.expand_review_view(result), view)

    def test_empty_and_external_refs_remain_literal(self):
        for value in ({}, {'other': {'$ref': 'https://example.invalid'}}):
            self.assertEqual(d.expand_review_view(d.review_view(value)), value)

    def test_missing_key_is_not_equal_to_a_real_none(self):
        view={'state_facts':{'start':{'known':None}},'spatial_execution_context':{
            'offscreen_states':{'unknown':None},'subject_body_states':{'start':{'unknown':None,'known':None}}}}
        result=d.review_view(view)
        self.assertEqual(result['spatial_execution_context']['offscreen_states'],{'unknown':None})
        self.assertEqual(d.expand_review_view(result),view)


class RepairLoopTests(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()
        self.old=d.compose(self.p,self.r,self.b,self.n,self.plan)
        self.plan['input_sha256']=d.input_subject(self.p,self.r,self.old,self.n)

    def test_same_plan_same_body_without_adopting_review(self):
        original=copy.deepcopy(self.old)
        new=d.recompose(self.p,self.r,self.old,self.n,self.plan)
        self.assertEqual(new,self.old)
        self.assertEqual(original,self.old)
        self.assertFalse(new.get('reviews'))

    def test_edit_updates_downstream_state_and_does_not_sign(self):
        self.plan['scenes'][0]['events'][0]['shots'][0]['changes']['a']['space']='Image1004站在关门后的门内右侧。'
        new=d.recompose(self.p,self.r,self.old,self.n,self.plan)
        self.assertIn('门内右侧',new['segments'][0]['shots'][1]['space'])
        self.assertNotIn('门内右侧',self.old['segments'][0]['shots'][1]['space'])
        self.assertNotEqual(new['segments'],self.old['segments'])
        self.assertNotEqual(new['segments'][0]['shots'][1]['photography'].get('design_review',{}).get('status'),'reviewed')

    def test_only_exact_valid_design_review_reuses(self):
        items=planning_items(self.r)[0]
        segment=self.old['segments'][0]
        context=segment_sound_context(self.p,self.old,segment)
        for shot in segment['shots']:
            shot['photography']['design_review']={'status':'reviewed','reviewer':'SYNTHETIC','reason':'synthetic fixture only','subject_sha256':d.columns.design_subject(shot,items,sound_context=context)}
        new=d.recompose(self.p,self.r,self.old,self.n,self.plan)
        self.assertEqual(new['segments'][0]['shots'][1]['photography']['design_review']['status'],'reviewed')
        self.plan['scenes'][0]['events'][0]['shots'][0]['picture']='Image1004说话后右掌关门。'
        changed=d.recompose(self.p,self.r,self.old,self.n,self.plan)
        self.assertNotEqual(changed['segments'][0]['shots'][0]['photography'].get('design_review',{}).get('status'),'reviewed')
        self.assertEqual(changed['segments'][0]['shots'][1]['photography']['design_review']['status'],'reviewed')

    def test_stale_source_and_empty_batch_are_rejected(self):
        changed=copy.deepcopy(self.old);changed['story_units'][0]['text']='Otra frase.'
        with self.assertRaisesRegex(ValueError,'DRAFT_INPUT_CHANGED'):
            d.recompose(self.p,self.r,changed,self.n,self.plan)
        with self.assertRaisesRegex(ValueError,'EXISTING_BATCH'):
            d.recompose(self.p,self.r,self.b,self.n,self.plan)

    def test_repair_still_rejects_bad_camera_and_duplicate_source(self):
        shot=self.plan['scenes'][0]['events'][1]['shots'][0]
        shot['photography']['relation']='continue'
        with self.assertRaisesRegex(ValueError,'CAMERA_CONTINUATION'):
            d.recompose(self.p,self.r,self.old,self.n,self.plan)


class HeldGazeContextTests(unittest.TestCase):
    def prepare(self, start, end=None, picture='Image1004抬眼直看imageA。'):
        p,r,b,n,plan=inputs();scene=plan['scenes'][0];raw=copy.deepcopy(scene['events'][0]['shots'][0])
        scene['initial_state']['a']['gaze']=start
        raw['picture']=picture
        if end is not None:raw['changes']['a']['gaze']=end
        return d.prepare_shot(raw,scene['initial_state'],n,d.planning_items(r)[0],scene,
            units={u['id']:u for u in b['story_units']},project=p)

    def test_same_gaze_with_empty_gaze_delta_exposes_action_comparison(self):
        view=self.prepare('看向imageA')
        self.assertEqual(view['action_attention']['held_gaze']['entities'],[{'entity_id':'a','gaze':'看向imageA'}])
        self.assertEqual(view['action_attention']['held_gaze']['source_unit_ids'],['u1'])
        self.assertIn('抬眼',view['picture'])
        self.assertNotIn('quality_verified_by_tool',view['action_attention']['held_gaze'])

    def test_real_gaze_change_is_not_mislabelled_as_hold(self):
        self.assertNotIn('held_gaze',self.prepare('看向地面','看向imageA').get('action_attention',{}))

    def test_raise_head_while_holding_gaze_remains_legal_and_not_auto_rejected(self):
        view=self.prepare('持续看向imageA',picture='Image1004抬头，目光仍持续对着imageA。')
        self.assertIn('held_gaze',view['action_attention'])
        self.assertIn('抬头',view['picture'])


class NativeRepairEntryTests(unittest.TestCase):
    def test_real_entry_recomposes_current_task_without_overwrite(self):
        from test_first_draft_cli import FirstDraftCliTests, pw
        fixture=FirstDraftCliTests(methodName='test_actual_cli_initializes_renderer_path_and_preserves_sources')
        fixture.setUp();self.addCleanup(fixture.doCleanups)
        code,result=fixture.command()
        self.assertEqual(code,0,result)
        candidate=fixture.root/'candidate.json'
        adopted=json.loads(candidate.read_text(encoding='utf-8'))
        candidate.unlink()
        fixture.b=adopted
        from test_first_draft_cli import synthetic_inventory
        synthetic_inventory(fixture.p,adopted,adopted['coarse_segments'])
        pw.write(fixture.root/'batch.json',adopted)
        fixture.p['batch']=pw.ref(fixture.root/'batch.json',fixture.root)
        pw.write(fixture.root/'project.json',fixture.p)
        fixture.plan['input_sha256']=d.input_subject(fixture.p,fixture.r,adopted,fixture.n)
        fixture.plan['scenes'][0]['events'][0]['shots'][0]['changes']['a']['space']='Image1004站在关门后的门内右侧。'
        fixture.save_plan()
        before=fixture.containers()
        code,result=fixture.command()
        self.assertEqual(code,0,result)
        self.assertEqual(result['status'],'RECOMPOSE_CANDIDATE_NOT_REVIEWED')
        self.assertFalse(result['quality_verified_by_tool'])
        self.assertEqual(before,fixture.containers())
        new=json.loads(candidate.read_text(encoding='utf-8'))
        self.assertIn('门内右侧',new['segments'][0]['shots'][1]['space'])


if __name__=='__main__':unittest.main()
