"""Synthetic native full-compose VO lead regression; install alongside test_first_draft.py."""
import copy,sys,unittest
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'scripts'))
import first_draft as d
from test_first_draft import inputs

def make(lead):
    p, r, b, n, plan = inputs()
    p['production_language'] = 'es'
    p['config'].update(timing_profile='fast-narration/1', shot_max=1.5)
    b['construction_contract'] = plan['construction_contract'] = d.CURRENT_CONSTRUCTION_CONTRACT
    voice, action = copy.deepcopy(b['story_units'])
    voice.update(type='vo', text='Todo parecía normal.')
    b['story_units'] = [action, voice]
    scene = plan['scenes'][0]
    vo = copy.deepcopy(scene['events'][0]['shots'][0])
    body = copy.deepcopy(scene['events'][1]['shots'][0])
    vo.update(duration=1.2, picture='Image1004站在门内，若有所思，嘴唇自然合拢，不替旁白对口型。',
              sfx='无', changes={}, action_phases=[])
    vo.pop('action_seconds', None)
    vo['speech'][0].update(end=len(voice['text']), window_start=0.1, window_end=1.06,
                           performance='回想当时的平静，轻声自然叙述。')
    body.update(duration=1.2, action_seconds=0.5)
    shots = [vo, body] if lead else [body, vo]
    shots[0]['photography']['relation'] = 'opening'
    shots[1]['photography']['relation'] = 'cut'
    scene['source_ids'] = ['u2', 'u1']
    scene['events'] = [{'unit_ids': ['u2', 'u1'], 'shots': shots}]
    plan['input_sha256'] = d.input_subject(p, r, b, n, construction_contract=plan['construction_contract'])
    return p, r, b, n, plan

def fingerprint(args):
 p,r,b,n,plan=args;plan['input_sha256']=d.input_subject(p,r,b,n,construction_contract=plan['construction_contract'])
 return args

def complete(args):
 p,r,b,n,plan=args
 if plan['construction_contract']!=d.CURRENT_CONSTRUCTION_CONTRACT:return d.compose(*args)
 result=d.compose(*args,preview=True);plan['packing_sha256']=d.packing_subject(plan,result['segments'])
 plan['continuations']={s['id']:{'use':False,'reason':'当前镜头重新建立室内人物与门的空间关系。'} for s in result['segments']}
 return d.compose(*args)

def same_scene(lead=True):
 args=make(lead)
 for unit in args[2]['story_units']:unit['scene_id']='s1'
 return fingerprint(args)

def multi(specs,order):
 args=make(True);p,r,b,n,plan=args;scene=plan['scenes'][0]
 voice=copy.deepcopy(b['story_units'][1]);action=copy.deepcopy(b['story_units'][0]);vshot=copy.deepcopy(scene['events'][0]['shots'][0]);ashot=copy.deepcopy(scene['events'][0]['shots'][1])
 units=[];shots={}
 for ident,kind,scene_id in specs:
  u=copy.deepcopy(action if kind=='action' else voice);u.update(id=ident,type=kind,scene_id=scene_id)
  s=copy.deepcopy(ashot if kind=='action' else vshot)
  if kind=='action':
   s['action_ids']=[ident];s.pop('source_literal_spans',None)
  else:
   s['speech'][0]['unit_id']=ident
   s['picture']='Image1004安静看向门口，轻声表达。' if kind=='dialogue' else 'Image1004安静看向门口，嘴唇轻合。'
   s['visibility']['mouth_visible_ids']=['a'] if kind=='dialogue' else []
  units.append(u);shots[ident]=s
 styles=[('fixed','房内门侧','Image1004半身与敞门同框',None),('dolly_in','门把斜上方','Image1004手与门把同框',''),('truck','房内窗边','Image1004与窗沿同框','沿窗沿横移'),('dolly_out','室内床侧','Image1004全身与门口同框',None),('tilt','室内桌侧','Image1004肩手与桌沿','从手部仰向肩线')]
 for i,ident in enumerate(order):
  body,pos,composition,direction=styles[i];s=shots[ident];s['size']='中景' if i%2==0 else '特写';ph=s['photography'];ph.update(body=body,camera_pos=pos,composition=[composition],relation='opening' if i==0 else 'cut')
  if direction:ph['direction']=direction
  else:ph.pop('direction',None)
  if body!='fixed':ph.update(camera_angle='平视',camera_height_m=1.2,camera_distance_m=1.5,lens_mm=50)
 b['story_units']=units;ids=[x['id'] for x in units];scene['source_ids']=ids;scene['events']=[{'unit_ids':ids,'shots':[shots[i] for i in order]}]
 return fingerprint(args)

class NativeComposeTests(unittest.TestCase):
 def test_source_order_no_lead_full_compose(self):
  result=complete(same_scene(False));self.assertEqual(sum(len(s['shots']) for s in result['segments']),2)
 def test_valid_vo_first_same_source_scene_full_compose(self):
  result=complete(same_scene());self.assertEqual(sum(len(s['shots']) for s in result['segments']),2)
 def test_numeric_and_string_episode_represent_same_selected_episode(self):
  args=same_scene();args[2]['story_units'][0]['episode']=1;fingerprint(args)
  result=complete(args);self.assertEqual(sum(len(s['shots']) for s in result['segments']),2)
 def test_original_fixture_without_scene_metadata_remains_strict(self):
  with self.assertRaisesRegex(ValueError,'DRAFT_ACTUAL_SOURCE_ONSET_ORDER_OR_COVERAGE'):complete(make(True))
 def test_missing_or_blank_scene_metadata_remains_strict(self):
  for value in (None,'','   '):
   args=same_scene();args[2]['story_units'][0]['scene_id']=value;fingerprint(args)
   with self.subTest(value=value),self.assertRaisesRegex(ValueError,'DRAFT_ACTUAL_SOURCE_ONSET_ORDER_OR_COVERAGE'):complete(args)
 def test_missing_episode_metadata_is_rejected(self):
  args=same_scene();args[2]['story_units'][0]['episode']='';fingerprint(args)
  with self.assertRaisesRegex(ValueError,'DRAFT_SCENE_SOURCE_BASIS_REQUIRED'):complete(args)
 def test_legacy_profile_remains_strict(self):
  args=same_scene();args[0]['config']['timing_profile']='legacy';fingerprint(args)
  with self.assertRaisesRegex(ValueError,'DRAFT_ACTUAL_SOURCE_ONSET_ORDER_OR_COVERAGE'):complete(args)
 def test_legacy_contract_remains_strict(self):
  args=same_scene();args[2]['construction_contract']=args[4]['construction_contract']=d.CONSTRUCTION_CONTRACT;fingerprint(args)
  with self.assertRaisesRegex(ValueError,'DRAFT_ACTUAL_SOURCE_ONSET_ORDER_OR_COVERAGE'):complete(args)
 def test_cross_scene_vo_lead_rejected(self):
  args=same_scene();args[2]['story_units'][1]['scene_id']='s2';fingerprint(args)
  with self.assertRaisesRegex(ValueError,'DRAFT_ACTUAL_SOURCE_ONSET_ORDER_OR_COVERAGE'):complete(args)
 def test_cross_episode_vo_lead_rejected(self):
  args=same_scene();p,r,b,n,plan=args;p['target_episodes']=['01','02'];b['story_units'][1].update(episode='02',scene_id='s2')
  scene=plan['scenes'][0];voice,action=scene['events'][0]['shots'];first=copy.deepcopy(scene);second=copy.deepcopy(scene)
  first.update(id='source_episode_02',episode='02',source_ids=['u1'],events=[{'unit_ids':['u1'],'shots':[voice]}])
  second.update(id='source_episode_01',episode='01',source_ids=['u2'],events=[{'unit_ids':['u2'],'shots':[action]}],reset=False)
  plan['scenes']=[first,second];fingerprint(args)
  with self.assertRaisesRegex(ValueError,'DRAFT_ACTUAL_SOURCE_ONSET_ORDER_OR_COVERAGE'):complete(args)
 def test_two_source_blocks_with_internal_vo_leads(self):
  args=multi([('a1','action','A'),('v1','vo','A'),('a2','action','B'),('v2','vo','B')],['v1','a1','v2','a2'])
  result=complete(args);self.assertEqual(sum(len(s['shots']) for s in result['segments']),4)
 def test_scene_backtracking_not_deduplicated(self):
  args=multi([('a1','action','A'),('v1','vo','A'),('a2','action','B'),('v2','vo','B')],['v1','v2','a1','a2'])
  with self.assertRaisesRegex(ValueError,'DRAFT_ACTUAL_SOURCE_ONSET_ORDER_OR_COVERAGE'):complete(args)
 def test_repeated_previous_scene_reference_is_backtracking(self):
  args=multi([('a1','action','A'),('v1','vo','A'),('a2','action','B'),('v2','vo','B')],['v1','a1','v2','a2'])
  shots=args[4]['scenes'][0]['events'][0]['shots'];last=copy.deepcopy(shots[1]);last['size']='中景'
  last['photography'].update(body='tilt',camera_pos='室内桌侧',composition=['Image1004肩手与桌沿'],direction='从手部仰向肩线',relation='cut');shots.append(last)
  with self.assertRaisesRegex(ValueError,'DRAFT_ACTUAL_SOURCE_ONSET_ORDER_OR_COVERAGE'):complete(args)
 def test_action_order_remains_strict(self):
  args=multi([('a1','action','s1'),('a2','action','s1'),('v1','vo','s1')],['v1','a2','a1'])
  with self.assertRaisesRegex(ValueError,'DRAFT_ACTUAL_SOURCE_ONSET_ORDER_OR_COVERAGE'):complete(args)
 def test_dialogue_and_os_order_remains_strict(self):
  for kind in ('dialogue','os','offscreen'):
   args=multi([('d1',kind,'s1'),('d2',kind,'s1')],['d2','d1'])
   with self.subTest(kind=kind),self.assertRaisesRegex(ValueError,'DRAFT_ACTUAL_SOURCE_ONSET_ORDER_OR_COVERAGE'):complete(args)
 def test_incomplete_onset_coverage_rejected(self):
  args=multi([('a1','action','s1'),('v1','vo','s1')],['v1'])
  with self.assertRaisesRegex(ValueError,'DRAFT_ACTUAL_SOURCE_ONSET_ORDER_OR_COVERAGE'):complete(args)
 def test_voice_order_still_rejected_after_relaxation(self):
  args=multi([('a1','action','s1'),('v1','vo','s1'),('v2','vo','s1')],['v2','a1','v1'])
  with self.assertRaisesRegex(ValueError,'DRAFT_SOURCE_VOICE_ORDER_OR_COVERAGE'):complete(args)
 def test_missing_voice_tail_still_rejected_after_relaxation(self):
  args=same_scene();args[4]['scenes'][0]['events'][0]['shots'][0]['speech'][0]['end']-=1
  with self.assertRaisesRegex(ValueError,'DRAFT_SOURCE_VOICE_INCOMPLETE'):complete(args)
 def test_voice_cursor_overlap_still_rejected_after_relaxation(self):
  args=same_scene();sp=args[4]['scenes'][0]['events'][0]['shots'][0]['speech'][0];sp['start']=1
  with self.assertRaisesRegex(ValueError,'DRAFT_SPEECH_GAP_REPEAT_OR_ORDER'):complete(args)

if __name__=='__main__':unittest.main(verbosity=2)
