"""Actual visible-mouth scope is preparation evidence, never an automatic closed-mouth design."""
import copy
import unittest
from test_first_draft import inputs
import first_draft as d


class ClarityMouth98(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()
        self.scene=self.plan['scenes'][0];self.raw=self.scene['events'][0]['shots'][0]
        self.b['story_units'][0]['type']='vo'
        self.raw['picture']='Image1004闭口把门合上，左手仍持手机。'
        self.units={u['id']:u for u in self.b['story_units']}
        self.items={r['id']:r for r in self.r['items']}

    def prepare(self,units=True,**kw):
        return d.prepare_shot(self.raw,self.scene['initial_state'],self.n,self.items,self.scene,
            project=self.p,units=self.units if units else None,**kw)

    def test_visible_first_person_vo_is_included_and_offscreen_speaker_is_not_invented(self):
        before=copy.deepcopy((self.raw,self.scene['initial_state']))
        view=self.prepare();scope=view['sound_context']['mouth_subjects']
        self.assertEqual([x['entity_id'] for x in scope['visible_mouths']],['a'])
        self.assertEqual([r['code'] for r in scope['visible_mouths'][0]['references']],['Image1004'])
        self.assertNotIn('b',[x['entity_id'] for x in scope['visible_mouths']])
        self.assertEqual(scope['mouth_outside_frame'],[])
        self.assertEqual((self.raw,self.scene['initial_state']),before)
        self.assertNotIn('closed',str(scope));self.assertNotIn('reviewed',str(scope))

    def test_known_vo_with_no_visible_mouth_does_not_add_face_or_closed_mouth(self):
        self.raw['visibility'].update(partial_ids=['a'],mouth_visible_ids=[])
        self.raw['photography']['composition']=['Image1004持手机的左手和门把，头脸画外']
        self.raw['picture']='Image1004左手持手机，右手把门合上。'
        view=self.prepare();scope=view['sound_context']['mouth_subjects']
        self.assertEqual(scope['visible_mouths'],[])
        self.assertEqual(scope['mouth_outside_frame'],['a'])
        self.assertEqual(view['visibility']['mouth_visible_ids'],[])
        self.assertNotIn('闭口',view['visual_preview']['picture'])

    def test_explicit_visibility_overrides_partial_fallback_without_geometry_claim(self):
        shot={'visible_ids':['a'],'visibility':{'partial_ids':['a'],'mouth_visible_ids':['a']}}
        refs=[{'entity_id':'a','kind':'character','code':'Image1004','id':'actor','reference_role':'visible_reference'}]
        self.assertEqual(d.narration_mouth_subjects(shot,refs)['visible_mouths'][0]['entity_id'],'a')
        shot['visibility'].pop('mouth_visible_ids')
        self.assertEqual(d.narration_mouth_subjects(shot,refs)['visible_mouths'],[])
        shot['visibility']['partial_ids']=[]
        self.assertEqual(d.narration_mouth_subjects(shot,refs)['visible_mouths'][0]['entity_id'],'a')

    def test_context_reference_is_not_substituted_and_multi_state_is_not_first_picked(self):
        shot={'visible_ids':['a'],'visibility':{'mouth_visible_ids':['a'],'offscreen_ids':['b']}}
        refs=[{'entity_id':'a','kind':'character','code':'Image1004','id':'actor','reference_role':'visible_reference'},
              {'entity_id':'a','kind':'character','code':'Image1098','id':'other-state','reference_role':'visible_reference'},
              {'entity_id':'a','kind':'character','code':'Image1097','id':'history','reference_role':'context_reference'},
              {'entity_id':'b','kind':'character','code':'Image1099','id':'visitor','reference_role':'context_reference'}]
        scope=d.narration_mouth_subjects(shot,refs)
        self.assertEqual([r['code'] for r in scope['visible_mouths'][0]['references']],['Image1004','Image1098'])
        self.assertEqual(len(scope['visible_mouths']),1)

    def test_temporary_visible_person_has_own_defined_code(self):
        shot={'visible_ids':['b'],'visibility':{'mouth_visible_ids':['b']}}
        refs=[{'entity_id':'b','kind':'character','code':'imageA','reference_role':'temporary_visible'}]
        self.assertEqual(d.narration_mouth_subjects(shot,refs)['visible_mouths'][0]['references'][0]['code'],'imageA')

    def test_source_natural_eating_is_preserved_not_rewritten_closed(self):
        self.scene['initial_state']['a']['hands']='右手持勺，左手搭桌沿'
        self.raw.update(picture='Image1004低头用勺吃饭。',changes={},action_phases=[])
        view=self.prepare()
        self.assertIn('用勺吃饭',view['visual_preview']['picture'])
        self.assertNotIn('闭口',view['visual_preview']['picture'])
        self.assertTrue(view['sound_context']['mouth_subjects']['visible_mouths'])
        self.assertEqual(view['speech'],self.raw['speech'])

    def test_unknown_source_is_unknown_and_live_or_silent_has_no_narration_subjects(self):
        self.assertIsNone(self.prepare(units=False)['sound_context']['mouth_subjects'])
        for mode in ('dialogue','offscreen'):
            self.units['u1']['type']=mode
            self.assertIsNone(self.prepare()['sound_context']['mouth_subjects'])
        self.raw['speech']=[]
        self.assertIsNone(self.prepare()['sound_context']['mouth_subjects'])

    def test_same_named_footsteps_keep_the_distinct_source_trigger_for_review(self):
        self.units['u2'].update(type='action',text='Ana camina un paso y se detiene.')
        self.raw.update(picture='Image1004在门内迈一步后停稳，闭口看向门外。',
                        action_ids=['u2'],action_phases=[],action_seconds=1.2,
                        changes={'a':{'space':'Image1004在距敞门一步处站稳，面向门外。'}})
        self.raw['sfx']='鞋底脚步声。'
        prior={'picture':'imageA先走到门外停住。','sfx':'鞋底脚步声。','speech':[]}
        view=self.prepare(event={'unit_ids':['u1','u2'],'shots':[prior]},accepted_prefix=[prior])
        self.assertEqual(view['sound_context']['sfx'],'鞋底脚步声。')
        self.assertEqual(view['sound_context']['previous']['picture'],prior['picture'])
        self.assertEqual(view['source_actions'][0]['source_unit']['text'],'Ana camina un paso y se detiene.')
        self.assertNotIn('quality_verified_by_tool',view)



if __name__=='__main__':unittest.main()
