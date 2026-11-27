"""Preparation exposes inherited physical prerequisites; it never certifies semantics."""
import copy
import unittest
from unittest.mock import patch
from test_first_draft import inputs, d
import test_generation_window as window_fixture


class SpatialExecution99(unittest.TestCase):
    def test_shared_generator_keeps_known_static_state_clears_gaze_and_never_imports_future(self):
        with self.assertRaisesRegex(ValueError,'EXPLICIT_SCENE_ENTRY'):
            d.project_state({'a':{'space':'门内'}},{'cart':{'state':'轮刹锁定'}},{'a','cart','future'})
        first=d.project_state({'a':{'space':'门内'},'cart':{'state':'轮刹锁定'}},
            {'a':{'gaze':'门外车辆'}},{'a','cart','future'})
        cleared=d.project_state(first['end'],{'a':{'gaze':None}},{'a','cart','future'})
        continued=d.project_state(cleared['end'],{},{'a','cart','future'})
        self.assertEqual(continued['end']['cart']['state'],'轮刹锁定')
        self.assertNotIn('gaze',continued['end']['a'])
        self.assertNotIn('future',first['start'])
        self.assertNotIn('future',continued['end'])

    def fixture(self):
        facts={'start':{'a':{'space':'车左后门外','hands':'双手稳住b','gaze':'b'},
                        'b':{'space':'原地半俯卧，头后受a靴限制','state':'负伤'},
                        'cart':{'space':'b左后方','state':'腿架锁稳，脚轮未制动'}},
               'end':{}}
        facts['end']=copy.deepcopy(facts['start'])
        names={'a':{'name':'Ana'},'b':{'name':'Ben'}}
        items={'cart-resource':{'id':'cart-resource','entity_id':'cart','kind':'prop','code':'Prop3001'}}
        bindings=[dict(items['cart-resource'],reference_role='visible_reference')]
        return facts,names,items,bindings

    def context(self,picture='Ana移开靴，双手推Prop3001向前。',**kwargs):
        f,n,i,b=self.fixture()
        for key,val in kwargs.items():
            if key=='facts':f=val
            elif key=='names':n=val
            elif key=='bindings':b=val
        before=copy.deepcopy((f,n,i,b))
        result=d._spatial_execution_context(f,['a'],n,i,b,{'picture':picture,'changes':{}})
        self.assertEqual((f,n,i,b),before)
        return result

    def test_empty_changes_exposes_selected_prop_components_without_releasing_brake(self):
        result=self.context();rows=result['execution_states']
        self.assertEqual(rows['start']['cart']['state'],'腿架锁稳，脚轮未制动')
        self.assertEqual(rows['end']['cart'],rows['start']['cart'])
        self.assertIn('state',result['inherited_components']['cart'])
        self.assertEqual(result['execution_picture'],'Ana移开靴，双手推Prop3001向前。')
        self.assertFalse(result['quality_verified_by_tool'])
        self.assertNotIn('status',result)
        facts,*_=self.fixture();facts['start']['cart']['state']='腿架锁稳，四轮已经刹稳'
        facts['end']=copy.deepcopy(facts['start'])
        locked=self.context(facts=facts)
        self.assertEqual(locked['execution_states']['end']['cart']['state'],'腿架锁稳，四轮已经刹稳')
        self.assertFalse(locked['quality_verified_by_tool'])

    def test_offscreen_patient_retained_contact_is_paired_with_changed_actor(self):
        f,*_=self.fixture();f['end']['a']['space']='已经离开b身旁一步'
        result=self.context(facts=f)
        row=next(row for row in result['body_relations'] if row['entity_id']=='b' and row['field']=='space')
        self.assertFalse(row['owner_visible'])
        self.assertEqual(row['phases']['end']['targets'][0]['entity_ids'],['a'])
        self.assertIn('已经离开',row['phases']['end']['targets'][0]['states'][0]['state']['space'])
        self.assertIn('受a靴限制',row['phases']['end']['value'])

    def test_ambiguous_name_keeps_candidates_and_literal_does_not_invent_relation(self):
        f,n,*_=self.fixture();n['c']={'name':'Ana'};f['start']['c']={'space':'门外'};f['end']['c']={'space':'门外'}
        f['start']['b']['hands']='双手扶Ana';f['end']['b']['hands']='双手扶Ana'
        f['start']['b']['state']='牌上原文：“Ana”';f['end']['b']['state']='牌上原文：“Ana”'
        result=self.context(facts=f,names=n)
        row=next(x for x in result['body_relations'] if x['entity_id']=='b' and x['field']=='hands')
        self.assertEqual(row['phases']['start']['targets'][0]['entity_ids'],['a','c'])
        self.assertFalse(any(x['entity_id']=='b' and x['field']=='state' for x in result['body_relations']))

    def test_historical_prop_not_projected_as_current_operation(self):
        *_,bindings=self.fixture();bindings[0]['reference_role']='context_reference'
        result=self.context(bindings=bindings)
        self.assertNotIn('cart',result['execution_states']['start'])
        self.assertIn('cart',result['offscreen_states'])

    def test_legal_retained_gaze_and_contact_not_rewritten_or_blocked(self):
        result=self.context(picture='Ana转头但目光仍跟随Ben，保持双手支撑；反打后人物在画右。')
        self.assertEqual(result['execution_states']['end']['a']['gaze'],'b')
        self.assertEqual(result['execution_states']['end']['a']['hands'],'双手稳住b')
        self.assertEqual(result['execution_states']['end']['a']['space'],'车左后门外')
        self.assertFalse(result['quality_verified_by_tool'])

    def test_picture_new_target_and_unchanged_old_gaze_are_visible_together(self):
        result=self.context(picture='Ana眼睛转向门外车辆。')
        self.assertEqual(result['execution_picture'],'Ana眼睛转向门外车辆。')
        self.assertEqual(result['execution_states']['end']['a']['gaze'],'b')
        self.assertIn('gaze',result['inherited_components']['a'])
        self.assertFalse(result['quality_verified_by_tool'])

    def test_world_side_conflict_and_legal_screen_side_remain_distinct_evidence(self):
        f,n,i,b=self.fixture()
        shot={'picture':'车左后门打开。','framing':'门在画面右侧',
              'photography':{'camera_pos':'车右后门外','composition':['门在画面右侧']}}
        result=d._spatial_execution_context(f,['a'],n,i,b,shot)
        self.assertEqual(result['execution_states']['start']['a']['space'],'车左后门外')
        self.assertEqual(result['photography']['camera_pos'],'车右后门外')
        self.assertEqual(result['execution_framing'],'门在画面右侧')
        self.assertFalse(result['quality_verified_by_tool'])
        shot['photography']['camera_pos']='车左后门外反打'
        legal=d._spatial_execution_context(f,['a'],n,i,b,shot)
        self.assertEqual(legal['photography']['camera_pos'],'车左后门外反打')
        self.assertEqual(legal['execution_framing'],'门在画面右侧')

    def test_single_prepare_and_review_projection_preserve_exact_facts(self):
        p,r,b,n,plan=inputs();scene=plan['scenes'][0];raw=scene['events'][0]['shots'][0]
        items=d.planning_items(r)[0]
        view=d.prepare_shot(raw,scene['initial_state'],n,items,scene,
                            project=p,units={x['id']:x for x in b['story_units']})
        self.assertEqual(view['spatial_execution_context']['execution_picture'],view['picture'])
        reduced=d.review_view(view)
        self.assertEqual(d.expand_review_view(reduced),view)
        self.assertIn('$ref',reduced['spatial_execution_context']['execution_states']['start']['a'])

    def test_window_projection_uses_actual_accepted_predecessor(self):
        f=window_fixture.PrepareWindowTests();f.setUp();pending=f.prepare()
        one,two=pending['views']
        self.assertEqual(two['spatial_execution_context']['execution_states']['start']['a'],
                         one['state_facts']['end']['a'])
        self.assertEqual(d.expand_review_view(d.review_view(two)),two)

    def test_compose_uses_the_same_preparation_without_changing_end_facts(self):
        p,r,b,n,plan=inputs();real=d.prepare_shot;seen=[]
        def capture(*args,**kwargs):
            view=real(*args,**kwargs);seen.append(copy.deepcopy(view));return view
        with patch.object(d,'prepare_shot',side_effect=capture):
            result=d.compose(p,r,b,n,plan)
        self.assertTrue(seen)
        final=result['segments'][0]['shots'][-1]
        for phase in ('start','end'):
            self.assertEqual(final['state_facts'][phase],seen[-1]['state_facts'][phase])
        self.assertEqual(final['state_facts']['actions'],seen[-1]['action_phases'])
        self.assertIn('execution_states',seen[-1]['spatial_execution_context'])


if __name__=='__main__':unittest.main()
