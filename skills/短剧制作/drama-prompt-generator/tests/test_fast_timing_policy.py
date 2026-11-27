import hashlib, tempfile, unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from workflow_contract import timing_context, shot_duration_allowed
from production_contract import camera_unit_cap, planned_speech_chain_timing
from test_remake_source_timing import SourceTiming
from test_remake_routing import rc, w

class FastTiming(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.root=Path(self.tmp.name)
  evidence=self.root/'evidence.txt'; evidence.write_text('reading detail',encoding='utf-8')
  self.project={'project_id':'p','config':{'timing_profile':'fast-narration/1','shot_min':.6,'shot_max':1.5,
      'camera_policy':{'max_seconds':1.5,'exceptions':[{'project_id':'p','unit_id':'u','targets':['S/shot01'],
      'recognition_basis':'Read the date on the moving label','reason':'Necessary recognition','max_seconds':1.5,
      'source':{'path':str(evidence),'sha256':hashlib.sha256(evidence.read_bytes()).hexdigest()}}]}}}
  self.shot={'duration':1.2,'photography':{'unit_id':'u'}}
 def allowed(self,d):
  self.shot['duration']=d
  return shot_duration_allowed(self.shot,{},.6,self.project['config']['shot_max'],project=self.project,root=self.root)
 def test_bounds_scoped_evidence_and_hard_limits(self):
  for x in (.2,.6,1,1.2,1.3,1.5): self.assertTrue(self.allowed(x),x)
  for x in (0,-1,1.5001,float('nan'),float('inf')): self.assertFalse(self.allowed(x),x)
  row=self.project['config']['camera_policy']['exceptions'][0]
  for key,val in [('project_id','other'),('recognition_basis',''),('source',None)]:
   old=row[key];row[key]=val;self.assertFalse(self.allowed(1.3));row[key]=old
  self.project['config']['shot_max']=1.25;self.assertFalse(self.allowed(1.3))
  self.assertEqual(camera_unit_cap(self.project,self.project['config']['camera_policy'],{'unit_id':'u','targets':['S/shot01']},1.25,self.root,lambda *a:None,lambda *a:None),1.25)
  self.assertEqual(camera_unit_cap(self.project,self.project['config']['camera_policy'],{'unit_id':'u','targets':['wrong']},1.5,self.root,lambda *a:None,lambda *a:None),1.2)
 def test_dialogue_only_shot_caps_cover_ordinary_and_verified_source(self):
  config = self.project['config']
  config.update(speech_output='dialogue-only/1', camera_policy={}, shot_max=3)
  for profile in ('legacy', 'fast-narration/1'):
   with self.subTest(profile=profile):
    config['timing_profile'] = profile
    self.assertEqual(timing_context(self.project)['ordinary_max'], 1.5)
    self.assertTrue(self.allowed(1.5))
    self.assertFalse(self.allowed(1.5001))
  self.assertFalse(shot_duration_allowed(self.shot, {}, .6, 3, project=self.project, source_verified=True))
  config['shot_max'] = 1.4
  self.assertTrue(self.allowed(1.4))
  self.assertFalse(self.allowed(1.41))
  config['shot_hard_max'] = 1.3
  self.assertTrue(self.allowed(1.3))
  self.assertFalse(self.allowed(1.31))

 def test_voice_sample_ignores_narrow_project_limits(self):
  from test_voice_video import sample, w
  p,n,route,resources,batch=sample()
  p['config'].update(timing_profile='fast-narration/1',shot_min=.6,shot_max=.7,shot_hard_max=.7,camera_policy={'max_seconds':.7})
  errors=[]
  w.validate_voices(resources,batch,n,'draft',lambda *e:errors.append(e),lambda *e:None,project=p)
  self.assertNotIn('VOICE_VIDEO_SHOT_DURATION',{e[0] for e in errors})
  self.assertNotIn('VOICE_VIDEO_CAMERA_UNIT_TOO_LONG',{e[0] for e in errors})
 def test_profiles(self):
  self.assertEqual(timing_context({})['profile'],'legacy')
  with self.assertRaises(ValueError):timing_context({'config':{'timing_profile':'fast-narration/3'}})
  self.assertTrue(shot_duration_allowed({'duration':2},{},1.2,3))
 def test_full_speech_across_cuts(self):
  batch={'story_units':[{'id':'s','text':'one two three four','speaker':'a','type':'vo'}], 'segments':[{'id':'S','shots':[]}]}
  text=batch['story_units'][0]['text']; spans=[(0,4),(4,8),(8,14),(14,len(text))]
  for a,b in spans:batch['segments'][0]['shots'].append({'duration':.2,'speech':[{'unit_id':'s','start':a,'end':b,'window_start':0,'window_end':.2,'voice_id':'v'}]})
  chain=planned_speech_chain_timing(batch)['chains'][0]
  self.assertEqual(chain['spoken'],text);self.assertEqual(chain['window_seconds'],.8)
  self.assertEqual(chain['timing']['attention']['code'],'SPEECH_RATE_SUSPICIOUS')
  batch['segments'][0]['shots'][1]['speech'][0].pop('window_end')
  self.assertTrue(any(c['status']=='unknown' and c['timing'] is None for c in planned_speech_chain_timing(batch)['chains']))

class RealSource(SourceTiming):
 def test_verified_source_timing_and_stale(self):
  f=self.f; result=rc.verified_source_timing(f.p,f.b,f.pp.parent)
  self.assertIn('EP01_A/shot01',result['targets']); self.assertTrue(result['unit_caps'])
  f.b['segments'][0]['shots'][0]['duration']-=.1
  self.assertNotIn('EP01_A/shot01',rc.verified_source_timing(f.p,f.b,f.pp.parent)['targets'])


class ActualPrepare(unittest.TestCase):
 def test_prepare_enforces_profile_without_rewriting_speech(self):
  import copy
  from test_prepare_duration import PrepareDuration
  fixture=PrepareDuration();fixture.setUp()
  fixture.p['config'].update(timing_profile='fast-narration/1',shot_min=.6,shot_max=1.5)
  fixture.raw['duration']=1.3
  before=copy.deepcopy(fixture.raw.get('speech'))
  with self.assertRaisesRegex(ValueError,'DRAFT_DURATION_OUTSIDE_LIMITS'): fixture.prepare(project=fixture.p)
  self.assertEqual(fixture.raw.get('speech'),before)

 def test_dialogue_only_accepts_first_preparation_at_one_point_five(self):
  import copy
  from test_prepare_duration import PrepareDuration
  fixture = PrepareDuration()
  fixture.setUp()
  fixture.p['config'].update(speech_output='dialogue-only/1', timing_profile='fast-narration/1',
                             shot_min=.6, shot_max=1.5)
  fixture.raw.update(duration=1.5, action_seconds=1.3)
  fixture.raw['speech'][0]['window_end'] = 1.4
  before = copy.deepcopy(fixture.raw)
  self.assertEqual(fixture.prepare(project=fixture.p)['duration'], 1.5)
  self.assertEqual(fixture.raw, before)
  fixture.raw['duration'] = 1.5001
  with self.assertRaisesRegex(ValueError, 'DRAFT_DURATION_OUTSIDE_LIMITS'):
   fixture.prepare(project=fixture.p)

def test_new_source_profile(self):
 f=self.f;f.p['config'].update(timing_profile='fast-narration/1',shot_min=.6,shot_max=1.5)
 f.save();codes=f.errors()
 self.assertNotIn('REMAKE_TRANSFER_TIMING_NOT_VERIFIED',codes)
 self.assertTrue(rc.verified_source_timing(f.p,f.b,f.pp.parent)['unit_caps'])
RealSource.test_new_source_profile=test_new_source_profile


class SourceHardLimitsAndExtension(SourceTiming):
 def test_narrow_shot_and_camera_limits_are_independent(self):
  f=self.f;f.p['config'].update(timing_profile='fast-narration/1',shot_min=.6,shot_max=.8)
  f.save(); findings=w.check(f.pp,'draft')['errors']
  self.assertTrue(any(e['code']=='SHOT_DURATION_INVALID' and e['where']=='EP01_A/shot01' for e in findings))
  f.p['config']['shot_max']=6;f.p['config']['camera_policy']['max_seconds']=.8;f.save()
  findings=w.check(f.pp,'draft')['errors']
  self.assertFalse(any(e['code']=='SHOT_DURATION_INVALID' and e['where']=='EP01_A/shot01' for e in findings))
  self.assertTrue(any(e['code']=='CONTINUOUS_CAMERA_UNIT_TOO_LONG' for e in findings))
 def test_dialogue_only_rejects_verified_long_source_without_resizing(self):
  f = self.f
  f.p['config'].update(speech_output='dialogue-only/1', timing_profile='fast-narration/1',
                       shot_min=.6, shot_max=1.5)
  f.save()
  self.assertTrue(rc.verified_source_timing(f.p, f.b, f.pp.parent)['unit_caps'])
  findings = w.check(f.pp, 'draft')['errors']
  self.assertTrue(any(e['code'] == 'SHOT_DURATION_INVALID' and e['where'] == 'EP01_A/shot01' for e in findings))
  self.assertTrue(any(e['code'] == 'CONTINUOUS_CAMERA_UNIT_TOO_LONG' for e in findings))
  self.assertNotIn('REMAKE_SOURCE_SHOT_SHORTENED', {e['code'] for e in findings})
  self.assertEqual(w.read_task(f.pp)[-1]['segments'][0]['shots'][0]['duration'], 2.5)

 def test_new_profile_exact_speech_extension_and_invalid_cases(self):
  f=self.f;f.p['config'].update(timing_profile='fast-narration/1',shot_min=.6,shot_max=1.5)
  shot=f.b['segments'][0]['shots'][1];shot['duration']+=.1
  data=w.load(f.source_map);target=data['entries'][0]['shots'][1]
  target['timing_adjustment']={'reason':'natural speech extension', 'speech_ranges':[{k:sp[k] for k in ('unit_id','start','end')} for sp in shot['speech']]}
  w.write(f.source_map,data);f.p,f.b=rc.bind(f.p,f.b,f.pp.parent,f.source_map)
  self.assertIn('EP01_A/shot02',rc.verified_source_timing(f.p,f.b,f.pp.parent)['targets'])
  self.assertTrue(rc.verified_source_timing(f.p,f.b,f.pp.parent)['unit_caps'])
  for change in ('missing','wrong_range','shortened'):
   import copy
   p=copy.deepcopy(f.p); b=copy.deepcopy(f.b); current=copy.deepcopy(data)
   if change=='missing': current['entries'][0]['shots'][1].pop('timing_adjustment')
   elif change=='wrong_range': current['entries'][0]['shots'][1]['timing_adjustment']['speech_ranges'][0]['end']-=1
   else: b['segments'][0]['shots'][1]['duration']-=.3
   w.write(f.source_map,current);p,b=rc.bind(p,b,f.pp.parent,f.source_map)
   self.assertNotIn('EP01_A/shot02',rc.verified_source_timing(p,b,f.pp.parent)['targets'],change)
  w.write(f.source_map,data)

class ContinuousTimingV2(unittest.TestCase):
 def test_both_modes_prepare_limits_and_purpose(self):
  from test_prepare_duration import PrepareDuration
  for mode in ('dialogue-only/1', 'generated/1'):
   fixture = PrepareDuration()
   fixture.setUp()
   fixture.p['production_language'] = 'es'
   cfg = fixture.p['config']
   cfg.update(speech_output=mode, timing_profile='fast-narration/2', shot_min=.5, shot_max=2)
   fixture.raw.update(action_seconds=.3)
   fixture.raw['speech'][0]['window_end'] = .35
   for purpose, duration, valid in [('回应后关上门', 2, True), ('看清屏上签名', 2.01, False),
                                    ('纯反应：目光一紧', .5, True), ('纯反应：目光一紧', 1, True),
                                    ('纯反应：目光一紧', 1.01, False)]:
    with self.subTest(mode=mode, purpose=purpose, duration=duration):
     fixture.raw.update(purpose=purpose, duration=duration)
     if valid:
      self.assertEqual(fixture.prepare(project=fixture.p)['duration'], duration)
     else:
      with self.assertRaisesRegex(ValueError, 'DRAFT_DURATION_OUTSIDE_LIMITS'):
       fixture.prepare(project=fixture.p)
   fixture.raw.update(purpose='看清屏上签名', duration=1.4)
   cfg.update(camera_policy={'max_seconds':1.3})
   with self.assertRaisesRegex(ValueError, 'DRAFT_CONTINUOUS_CAMERA_UNIT_TOO_LONG'):
    fixture.prepare(project=fixture.p)

 def test_prepare_propagates_pure_reaction_through_real_accepted_prefix(self):
  import first_draft as draft
  from test_prepare_duration import PrepareDuration
  for mode in ('dialogue-only/1', 'generated/1'):
   fixture = PrepareDuration()
   fixture.setUp()
   fixture.p.update(production_language='es')
   fixture.p['config'].update(speech_output=mode, timing_profile='fast-narration/2', shot_min=.5, shot_max=2)
   fixture.raw.update(purpose='纯反应：她望向门口', duration=.55, action_seconds=.3)
   fixture.raw['speech'][0]['window_end'] = .35
   accepted = draft.accepted_prefix_from_plan(fixture.plan, 0, 0, include_camera=True)
   fixture.raw['photography']['relation'] = 'continue'
   with self.assertRaisesRegex(ValueError, 'DRAFT_CONTINUOUS_CAMERA_UNIT_TOO_LONG'):
    fixture.prepare(project=fixture.p, accepted_prefix=accepted)

 def test_real_cross_segment_limits_on_draft_and_delivery(self):
  from test_production_contract import ProductionTests
  from first_draft import _require_camera_unit_caps
  for mode in ('dialogue-only/1', 'generated/1'):
   fixture = ProductionTests()
   fixture.setUp()
   self.addCleanup(fixture.tearDown)
   f = fixture.f
   f.p['production_language'] = 'es'
   f.p['config'].update(speech_output=mode, timing_profile='fast-narration/2', shot_min=.5, shot_max=2)
   for pure, seconds, maximum in ((True, .5, 2), (True, .55, 2), (False, 1, 2),
                                  (False, 1.01, 2), (False, .71, 1.4)):
    fixture.chain(count=2, seconds=seconds)
    f.p['config']['shot_max'] = maximum
    for seg in f.b['segments'][:2]:
     seg['shots'][0]['purpose'] = '纯反应：她望向门口' if pure else '跟住扶门的手'
    for seg in f.b['segments'][2:]:
     seg['shots'][0]['duration'] = .7
    f.save()
    over = seconds * 2 > (1 if pure else maximum)
    with self.subTest(mode=mode, pure=pure, seconds=seconds, maximum=maximum):
     for stage in ('draft', 'delivery'):
      errors = w.check(f.pp, stage)['errors']
      self.assertEqual(any(row['code'] == 'CONTINUOUS_CAMERA_UNIT_TOO_LONG' for row in errors), over, errors)
     if over:
      with self.assertRaisesRegex(ValueError, 'DRAFT_CONTINUOUS_CAMERA_UNIT_TOO_LONG'):
       _require_camera_unit_caps(f.p, f.b, f.pp.parent)
     else:
      _require_camera_unit_caps(f.p, f.b, f.pp.parent)

 def test_verified_transfer_and_voice_sample_keep_own_rules(self):
  from test_voice_video import sample
  fixture = SourceTiming()
  fixture.setUp()
  self.addCleanup(fixture.doCleanups)
  f = fixture.f
  f.p['config'].update(timing_profile='fast-narration/2', shot_max=2)
  f.save()
  errors = w.check(f.pp, 'draft')['errors']
  self.assertFalse(any(e['where'] in ('EP01_A/shot01','EP01_A/shot02') and e['code'] in
                       ('CONTINUOUS_CAMERA_UNIT_TOO_LONG','SHOT_DURATION_INVALID','REMAKE_TRANSFER_TIMING_NOT_VERIFIED')
                       for e in errors), errors)
  f.p['config']['speech_output'] = 'dialogue-only/1'
  f.save()
  self.assertIn('SHOT_DURATION_INVALID', f.errors())
  p,n,route,resources,batch=sample()
  p['config'].update(timing_profile='fast-narration/2',shot_min=.5,shot_max=.7,shot_hard_max=.7,camera_policy={'max_seconds':.7})
  errors=[]
  w.validate_voices(resources,batch,n,'draft',lambda *e:errors.append(e),lambda *e:None,project=p)
  self.assertFalse({e[0] for e in errors} & {'VOICE_VIDEO_SHOT_DURATION','VOICE_VIDEO_CAMERA_UNIT_TOO_LONG'})

class MalformedSpeech(unittest.TestCase):
 def test_malformed_inputs_return_unknown(self):
  for batch in (None, {}, {'story_units':None,'segments':[]}, {'story_units':[],'segments':[None]},
      {'story_units':[],'segments':[{'id':'S','shots':[None,{'duration':1,'speech':None}]}]},
      {'story_units':[],'segments':[{'id':'S','shots':[{'duration':1,'speech':None}]}]},
      {'story_units':[],'segments':[{'id':'S','shots':[{'duration':1,'speech':[None]}]}]}):
   with self.subTest(batch=batch): self.assertEqual(planned_speech_chain_timing(batch)['status'],'unknown')
 def test_no_window_stays_unknown(self):
  b={'story_units':[{'id':'x','text':'Hello there','speaker':'a','type':'vo'}], 'segments':[{'id':'S','shots':[{'duration':1,'speech':[{'unit_id':'x','start':0,'end':11,'voice_id':'v'}]}]}]}
  self.assertEqual(planned_speech_chain_timing(b)['chains'][0]['status'],'unknown')

if __name__=='__main__':unittest.main()
