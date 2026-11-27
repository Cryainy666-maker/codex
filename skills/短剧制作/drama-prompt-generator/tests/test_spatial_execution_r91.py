"""Finite preparation cues, never automatic geometry or content acceptance."""
import copy
import unittest
import first_draft as d
import text_contract as tc
from test_first_draft import inputs


class SpatialPreparation(unittest.TestCase):
    def prepare(self, p, r, b, n, scene, raw):
        return d.prepare_shot(raw, scene['initial_state'], n,
            {x['id']: x for x in r['items']}, scene,
            units={x['id']: x for x in b['story_units']}, project=p)

    def test_inherited_target_and_offscreen_barrier_survive_empty_changes(self):
        p,r,b,n,plan=inputs(); scene=plan['scenes'][0]
        raw=copy.deepcopy(scene['events'][0]['shots'][0]); raw['changes']={}
        scene['initial_state']['a']['gaze']='看向Beto'
        scene['initial_state']['b']['space']='门关上后站在门外'
        scene['initial_state']['room']={'state':'木门已关严'}
        before=copy.deepcopy((scene,raw))
        v=self.prepare(p,r,b,n,scene,raw)
        context=v['spatial_execution_context']
        self.assertEqual(context['offscreen_states']['room']['state'],'木门已关严')
        target=context['gaze_targets'][0]['phases']['start']['targets'][0]
        self.assertEqual(target['entity_ids'],['b'])
        self.assertFalse(target['states'][0]['in_frame'])
        self.assertEqual(target['states'][0]['state']['space'],'门关上后站在门外')
        self.assertFalse(context['quality_verified_by_tool'])
        self.assertEqual((scene,raw),before)

    def test_code_alias_ambiguity_direction_and_null_are_not_inferred(self):
        p,r,b,n,plan=inputs();scene=plan['scenes'][0]
        raw=copy.deepcopy(scene['events'][0]['shots'][0]);raw['changes']={}
        for gaze, expected in [('看Image1004',['a']),('看Beto',['b','c']),('看门口',[])]:
            n['c']={'name':'Beto'};scene['initial_state']['c']={'space':'另一人'}
            scene['initial_state']['a']['gaze']=gaze
            v=self.prepare(p,r,b,n,scene,raw)['spatial_execution_context']
            targets=v['gaze_targets'][0]['phases']['start']['targets']
            self.assertEqual(targets[0]['entity_ids'] if targets else [],expected)
        raw['changes']={'a':{'gaze':None}}
        v=self.prepare(p,r,b,n,scene,raw)['spatial_execution_context']
        self.assertIsNone(v['gaze_targets'][0]['phases']['end']['gaze'])
        self.assertEqual(v['gaze_targets'][0]['phases']['end']['targets'],[])

    def test_prop_frame_context_contains_current_camera_without_claiming_fit(self):
        p,r,b,n,plan=inputs();scene=plan['scenes'][0]
        raw=copy.deepcopy(scene['events'][1]['shots'][0])
        v=self.prepare(p,r,b,n,scene,raw)
        ctx=v['resource_identity_attention']
        self.assertEqual(ctx['photography']['composition'],raw['photography']['composition'])
        self.assertEqual(ctx['motion'],v['motion'])
        self.assertFalse(ctx['identity_verified_by_tool'])

    def test_current_temporary_code_uses_binding_without_new_asset(self):
        p,r,b,n,plan=inputs();scene=plan['scenes'][0]
        raw=copy.deepcopy(scene['events'][0]['shots'][0]);raw['changes']={}
        scene['initial_state']['a']['gaze']='imageA'
        scene['initial_state']['b']['space']='门关上后站在门外'
        before=copy.deepcopy((r,n,raw))
        v=self.prepare(p,r,b,n,scene,raw)
        targets=v['spatial_execution_context']['gaze_targets'][0]['phases']['start']['targets']
        self.assertEqual(targets[0]['entity_ids'],['b'])
        self.assertFalse(targets[0]['states'][0]['in_frame'])
        self.assertEqual((r,n,raw),before)

    def test_fixed_angle_follow_is_warning_in_prepare_and_final(self):
        p,r,b,n,plan=inputs();scene=plan['scenes'][0]
        raw=copy.deepcopy(scene['events'][0]['shots'][0])
        raw['photography']['camera_angle']='稍俯后随下蹲保持关系'
        v=self.prepare(p,r,b,n,scene,raw)
        code='FIXED_CAMERA_FOLLOW_DESCRIPTION_NEEDS_REVIEW'
        self.assertIn(code,[x['code'] for x in v['camera_findings']])
        final=tc.findings(p,r,dict(story_units=b['story_units'],segments=[dict(id='x',shots=[raw])]),n)
        self.assertIn(code,[x['code'] for x in final])
        self.assertTrue(all(x['level']=='warning' for x in v['camera_findings']))

    def test_legal_fixed_actor_motion_negation_and_literal_not_follow_camera(self):
        p,r,b,n,plan=inputs();raw=copy.deepcopy(plan['scenes'][0]['events'][0]['shots'][0])
        for angle in ['固定平视；Image1004跟随imageA走入画面', '固定平视，不跟随下蹲',
                      '固定画幅同时容纳站姿与蹲姿','原文：“随下蹲”']:
            raw['photography']['camera_angle']=angle
            self.assertEqual(tc.fixed_camera_follow_findings(raw,tc._actors(r,n)),[])
        raw['photography'].update(body='track',camera_angle='随下蹲保持关系')
        self.assertEqual(tc.fixed_camera_follow_findings(raw,tc._actors(r,n)),[])

    def test_contact_crop_warning_and_legal_offscreen_or_reveal_controls(self):
        p,r,b,n,plan=inputs();raw=copy.deepcopy(plan['scenes'][0]['events'][1]['shots'][0])
        raw['photography']['composition']=['Image1004大腿中部以上与Prop3008杖柄']
        raw['picture']='Image1004握稳Prop3008，杖尖停稳落地。'
        code='PROP_CONTACT_CROP_NEEDS_REVIEW'
        self.assertIn(code,[x['code'] for x in tc.frame_visibility_findings(r,raw,n)])
        pending=copy.deepcopy(r)
        pending['pending_images']=[pending['items'].pop()]
        self.assertIn(code,[x['code'] for x in tc.frame_visibility_findings(pending,raw,n)])
        for crop in ['Image1004大腿中部至头顶与右手杖柄入画',
                     'Image1004头顶到大腿中部与Prop3008杖柄']:
            raw['photography']['composition']=[crop]
            self.assertIn(code,[x['code'] for x in tc.frame_visibility_findings(r,raw,n)])
        for picture, crop in [('Image1004握稳Prop3008，杖尖保持在画外。',raw['photography']['composition']),
                              ('Image1004握稳Prop3008，杖尖停稳落地。',['下摇至Prop3008杖尖和地面接触点清楚可见'])]:
            raw['picture']=picture;raw['photography']['composition']=crop
            self.assertNotIn(code,[x['code'] for x in tc.frame_visibility_findings(r,raw,n)])


if __name__=='__main__': unittest.main()
