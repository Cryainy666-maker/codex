import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from production_contract import narration_rate_target, narration_rate_policy, source_boundary_status

TEXT='One two three four five six seven eight nine ten.'
def project(lang='en-US',profile='fast-narration/1'):
 return {'production_language':lang,'config':{'timing_profile':profile}}
def batch(text=TEXT,mode='vo',duration=3.5,start=.2,end=3.2):
 unit={'id':'v','episode':1,'type':mode,'speaker':'n','text':text}
 speech={'unit_id':'v','start':0,'end':len(text),'voice_id':'a','window_start':start,'window_end':end}
 return {'story_units':[unit], 'segments':[{'id':'E','episode':1,'shots':[{'duration':duration,'speech':[speech]}]}]}
class NarrationRateTarget(unittest.TestCase):
 def row(self,b=None,p=None,**kwargs):return narration_rate_target(p or project(),b or batch(),**kwargs)['sentences'][0]
 def test_boundaries_inclusive(self):
  for seconds,expect in ((3.0,'clear'),(3.3,'clear'),(2.99,'needs_modify'),(3.31,'needs_modify')):
   with self.subTest(seconds=seconds):
    r=self.row(batch(duration=4,start=.2,end=.2+seconds));self.assertEqual(r['status'],expect);self.assertEqual(r['word_count'],10)
 def test_cross_shot_full_sentence_and_silence(self):
  b=batch();shot=b['segments'][0]['shots'][0];sp=shot['speech'][0];cut=TEXT.index(' six')
  a=dict(sp,end=cut,window_start=.4,window_end=1.8)
  c=dict(sp,start=cut,window_start=.1,window_end=1.5)
  b['segments'][0]['shots']=[{'duration':2,'speech':[a]},{'duration':2,'speech':[c]}]
  row=self.row(b);self.assertEqual(row['status'],'clear');self.assertAlmostEqual(row['seconds'],3.1)
  self.assertEqual(row['word_count'],10);self.assertEqual(row['targets'],['E/shot01','E/shot02'])
 def test_missing_window_and_prefix(self):
  b=batch();b['segments'][0]['shots'][0]['speech'][0].pop('window_end')
  self.assertEqual(self.row(b)['status'],'needs_plan')
  b=batch();b['segments'][0]['shots'][0]['speech'][0]['end']=5
  self.assertEqual(self.row(b,complete_scope=False)['status'],'pending')
  self.assertEqual(self.row(b,complete_scope=True)['status'],'needs_plan')
 def test_multi_sentence_no_invented_times(self):
  b=batch('One two three. Four five six.',end=2)
  out=narration_rate_target(project(),b)
  self.assertEqual(len(out['sentences']),2)
  self.assertTrue(all(x['status']=='needs_plan' and x['seconds'] is None for x in out['sentences']))
 def test_independent_sentences(self):
  txt='One two three. Four five six.';b=batch(txt,end=1);sh=b['segments'][0]['shots'][0];sp=sh['speech'][0];cut=txt.index('.')+1
  sh['speech']=[dict(sp,end=cut,window_start=0,window_end=.9),dict(sp,start=cut,window_start=1.2,window_end=2.1)]
  out=narration_rate_target(project('es-MX'),b)
  self.assertEqual([x['status'] for x in out['sentences']],['clear','clear'])
 def test_only_requested_scope(self):
  for p,b in ((project('zh-CN'),batch()),(project('fr'),batch()),(project(profile=None),batch()),(project(),batch(mode='dialogue')),(project(),batch(mode='offscreen')),(project(),batch(mode='os'))):
   self.assertEqual(narration_rate_target(p,b)['status'],'not_applicable')
 def test_word_tokens_and_identity(self):
  txt="Don't re-enter one two three four five six seven eight.";b=batch(txt,end=3)
  self.assertEqual(self.row(b)['word_count'],10)
  shot=b['segments'][0]['shots'][0];sp=shot['speech'][0];cut=txt.index(' three')
  shot['speech']=[dict(sp,end=cut,window_start=0,window_end=1.5),dict(sp,start=cut,voice_id='other',window_start=1.5,window_end=3)]
  self.assertIn('VOICE_IDENTITY_INCONSISTENT',self.row(b)['issue_codes'])
 def test_source_rate_conflict_is_reported_not_modified(self):
  b=batch(end=3.19);b['segments'][0]['shots'][0]['remake_binding']={'execution_mode':'source_transfer'};original=copy.deepcopy(b)
  self.assertIn('SOURCE_TRANSFER_DECLARED_RATE_CONFLICT',self.row(b)['issue_codes']);self.assertEqual(b,original)
 def test_abbreviations_decimals_and_sentence_boundaries(self):
  for text in ('Dr. Smith sees one two three four five six seven.',
               'Sr. Lopez mira uno dos tres cuatro cinco seis siete.',
               'U.S. teams count 3.5 stars and three more bright tonight.'):
   with self.subTest(text=text):
    row=self.row(batch(text,start=0,end=3));self.assertEqual(row['word_count'],10);self.assertEqual(row['status'],'clear')
  self.assertEqual(source_boundary_status('Dr. Smith walks.',3),'needs_human_sentence_review')
  self.assertEqual(source_boundary_status('Sr. Lopez llega.',3),'needs_human_sentence_review')
  self.assertEqual(source_boundary_status('U.S. team arrives.',4),'needs_human_sentence_review')
  self.assertEqual(source_boundary_status('One. Two.',4),'complete_sentence_candidate')
 def test_multisentence_quoted_whitespace_and_punctuation(self):
  txt='"One two three."  "Four five six."';b=batch(txt,end=1)
  sh=b['segments'][0]['shots'][0];sp=sh['speech'][0];cut=txt.index('  ')+2
  sh['speech']=[dict(sp,end=cut,window_start=0,window_end=.9),dict(sp,start=cut,window_start=1.2,window_end=2.1)]
  out=narration_rate_target(project(),b)
  self.assertEqual([x['status'] for x in out['sentences']],['clear','clear'])
  self.assertEqual([x['word_count'] for x in out['sentences']],[3,3])
 def test_abbreviation_decimal_in_distinct_planned_sentences(self):
  txt='Dr. Lee paid 3.50 today. Sr. Diaz said that it was fine.';b=batch(txt,duration=4,start=0,end=1.5)
  sh=b['segments'][0]['shots'][0];sp=sh['speech'][0];cut=txt.index('today.')+len('today.')
  sh['speech']=[dict(sp,end=cut,window_start=0,window_end=1.5),dict(sp,start=cut,window_start=1.6,window_end=3.7)]
  rows=narration_rate_target(project(),b)['sentences']
  self.assertEqual([r['word_count'] for r in rows],[5,7]);self.assertEqual([r['status'] for r in rows],['clear','clear'])
 def test_punctuation_tokens_not_words_and_interior_gap_not_hidden(self):
  txt='One two , three.';b=batch(txt,start=0,end=.9)
  self.assertEqual(self.row(b)['word_count'],3);self.assertEqual(self.row(b)['status'],'clear')
  sh=b['segments'][0]['shots'][0];sp=sh['speech'][0];split=txt.index(',')
  sh['speech']=[dict(sp,end=split,window_start=0,window_end=.3),dict(sp,start=split+1,window_start=.3,window_end=.9)]
  self.assertIn('SOURCE_COVERAGE_NOT_CONTIGUOUS',self.row(b)['issue_codes'])
 def test_potential_sentence_boundary_requires_plan(self):
  for txt,seconds in (('One two three etc. Four five six seven.',2.4),('We live in the U.S. He works here.',2.4),('One two three.Four five six.',1.5)):
   with self.subTest(txt=txt):
    row=self.row(batch(txt,start=0,end=seconds));self.assertEqual(row['status'],'needs_plan')
    self.assertIn('SENTENCE_BOUNDARY_UNCERTAIN',row['issue_codes'])
  self.assertEqual(self.row(batch('Dr. Lee paid 3.50 today.',start=0,end=1.5))['status'],'clear')
 def test_unspaced_terminals_and_quoted_abbreviation_boundaries_need_plan(self):
  for txt,seconds in (('One two three!Four five six.',1.5),('One two three?Four five six.',1.5),
      ('One two three!four five six.',1.5),('We live in the U.S. “He works here.”',2.4),
      ("One two three etc. 'Four five six seven.'",2.4),('We live in the U.S. 2026 starts here.',2.4)):
   with self.subTest(txt=txt):
    row=self.row(batch(txt,start=0,end=seconds))
    self.assertEqual(row['status'],'needs_plan')
    self.assertIn('SENTENCE_BOUNDARY_UNCERTAIN',row['issue_codes'])
 def test_closing_wrapper_cannot_hide_a_second_sentence(self):
  for txt in ('One two!} Four five six.', 'One two!】 Four five six.'):
   self.assertEqual(self.row(batch(txt,start=0,end=1.5))['status'],'needs_plan')
 def test_invalid_written_prefix_requires_plan(self):
  for field in ('window_end','voice_id'):
   b=batch();sp=b['segments'][0]['shots'][0]['speech'][0];sp['end']=5;sp.pop(field)
   row=self.row(b,complete_scope=False)
   self.assertEqual(row['status'],'needs_plan');self.assertIn('PREFIX_INCOMPLETE',row['issue_codes'])
  b=batch();b['segments'][0]['shots'][0]['speech'][0]['end']=5
  self.assertEqual(self.row(b,complete_scope=False)['status'],'pending')
 def test_zero_word_vo_requires_plan(self):
  out=narration_rate_target(project(),batch('...',start=0,end=.3))
  self.assertEqual(out['status'],'needs_plan');self.assertIn('SOURCE_WORD_COUNT_ZERO:v',out['issues'])
 def test_ellipsis_stays_unresolved(self):
  row=self.row(batch('One two... three four five six seven eight nine ten.',end=3))
  self.assertEqual(row['status'],'needs_plan');self.assertIn('SENTENCE_BOUNDARY_UNCERTAIN',row['issue_codes'])
 def test_policy_and_target_episode_scope(self):
  p=project('en-US');p['target_episodes']=[1]
  self.assertEqual(narration_rate_policy(p),{'protocol':'narration-rate-target/1','language':'en-US','type':'vo','min_seconds_per_word':.30,'max_seconds_per_word':.33})
  b=batch();b['story_units'].append(dict(b['story_units'][0],id='other',episode=2))
  self.assertEqual([x['unit_id'] for x in narration_rate_target(p,b)['sentences']],['v'])
  b['segments'][0]['shots'][0]['speech']=[]
  self.assertEqual(narration_rate_target(p,b,complete_scope=False)['status'],'pending')
  self.assertEqual(narration_rate_target(p,b,complete_scope=True)['status'],'needs_plan')
 def test_invalid_input_needs_plan(self):
  self.assertEqual(narration_rate_target(project(),None)['status'],'needs_plan')
  b=batch();b['segments'][0]['shots'][0]['speech']=None
  self.assertEqual(narration_rate_target(project(),b)['status'],'needs_plan')

if __name__=='__main__':unittest.main()
