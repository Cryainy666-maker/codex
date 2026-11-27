from pathlib import Path
import argparse,importlib.util,json,subprocess,sys,tempfile,unittest

ROOT=Path(__file__).resolve().parent.parent
spec=importlib.util.spec_from_file_location('subtitle_under_test',ROOT/'scripts/subtitles.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class SubtitlesTest(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.profile=m.load_style(ROOT/'style.json')
 def layout(self,text):
  font,_,_=m.load_font(text,self.profile['font_size_px'])
  cues=m.make_cues([dict(id='u1',text=text)],m.make_wrapper(font,self.profile['max_line_width_px']),False,self.profile)
  self.assertEqual(m.identity(text),m.identity(''.join(c['text'] for c in cues)))
  for cue in cues:
   self.assertNotIn('\n',cue['text']);self.assertNotIn('\r',cue['text'])
   self.assertLessEqual(len(cue['layout_lines']),2)
   self.assertTrue(all(font.getlength(line)<=self.profile['max_line_width_px'] for line in cue['layout_lines']))
  return cues
 def test_spanish_accents_and_long_sentence(self):
  cues=self.layout('Nunca imaginé que volvería a verlo, pero aquella mañana todo cambió y no pude ocultar la verdad ante mi pequeña familia.')
  self.assertGreater(len(cues),1)
 def test_short_sentence_stays_one_line(self):self.assertEqual(self.layout('Hola, pequeña.')[0]['text'],'Hola, pequeña.')
 def test_latin_spaces_survive_removing_manual_layout_break(self):
  text='ask not what your country can do for you.'
  cues=self.layout(text)
  self.assertEqual(len(cues),1)
  self.assertEqual(cues[0]['text'],text)
  self.assertEqual(len(cues[0]['layout_lines']),2)
 def test_chinese_paragraph_does_not_gain_layout_spaces(self):
  text='我们需要保留完整原句，字幕交给编辑器自动折行。'
  cues=self.layout(text)
  self.assertEqual(''.join(c['text'] for c in cues),text)
  self.assertFalse(any(' ' in c['text'] for c in cues))
 def test_srt_body_is_one_paragraph_and_ass_keeps_layout(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);source=root/'words.json';out=root/'out'
   text='ask not what your country can do for you.'
   source.write_text(json.dumps(dict(duration=5,utterances=[dict(id='u1',text=text,anchors=[dict(text=text,start=.2,end=4.5)])])),'utf-8')
   proc=subprocess.run([sys.executable,str(ROOT/'scripts/subtitles.py'),'timed','--input',str(source),'--output',str(out)],capture_output=True,text=True,encoding='utf-8')
   self.assertEqual(proc.returncode,0,proc.stderr)
   blocks=(out/'captions.srt').read_text('utf-8-sig').strip().split('\n\n')
   self.assertEqual(len(blocks),1);self.assertEqual(blocks[0].splitlines()[2:],[text])
   self.assertIn('\\N',(out/'captions.ass').read_text('utf-8-sig'))
 def test_spanish_auxiliary_not_left_at_cue_end(self):
  cues=self.layout('Nunca imaginé que volvería a verlo. Habían pasado tantos años, pero todavía recordaba su voz.')
  self.assertFalse(any(c['text'].rstrip().endswith('Habían') for c in cues))
  self.assertTrue(any('Habían pasado' in c['text'].replace('\n',' ') for c in cues))
 def test_chinese_preserves_text_without_inserted_spaces(self):
  cues=self.layout('这是一段只有提示词而没有音频的字幕测试。我们需要保持完整原句，不能把运镜描述混进字幕，也不能凭空编造同步时间。')
  self.assertGreater(len(cues),1)
  self.assertFalse(any(' ' in c['text'] for c in cues))
 def test_atomic_word_too_wide_fails(self):
  with self.assertRaisesRegex(ValueError,'ANCHOR_REFINEMENT_REQUIRED'):self.layout('abcdefghijklmnopqrstuvwx'*8)
 def test_times_use_real_anchor_bounds(self):
  data=dict(duration=4,utterances=[dict(id='u1',text='Hola, pequeña.',anchors=[dict(text='Hola,',start=.5,end=.9),dict(text=' pequeña.',start=1.1,end=1.7)])])
  m.validate_timed(data);font,_,_=m.load_font('Hola, pequeña.',64)
  cues=m.make_cues(data['utterances'],m.make_wrapper(font,900),True,self.profile,4)
  self.assertEqual(cues[0]['speech_start'],.5);self.assertEqual(cues[0]['speech_end'],1.7)
  self.assertLessEqual(cues[0]['start'],.5);self.assertGreaterEqual(cues[0]['end'],1.7)
 def test_overlapping_timing_rejected(self):
  with self.assertRaisesRegex(ValueError,'overlap'):
   m.validate_timed(dict(duration=3,utterances=[dict(text='A B',anchors=[dict(text='A',start=0,end=2),dict(text=' B',start=1,end=3)])]))
 def test_long_real_pause_does_not_reveal_next_sentence_early(self):
  data=dict(duration=14,utterances=[dict(id='u1',text='Hola. Adiós.',anchors=[dict(text='Hola.',start=.2,end=.8),dict(text=' Adiós.',start=12,end=12.8)])])
  m.validate_timed(data);font,_,_=m.load_font('Hola. Adiós.',64)
  cues=m.make_cues(data['utterances'],m.make_wrapper(font,900),True,self.profile,14)
  self.assertEqual(len(cues),2)
  self.assertLess(cues[0]['end'],1);self.assertGreater(cues[1]['start'],11.9)
 def test_nan_duration_rejected(self):
  with self.assertRaises(ValueError):m.validate_timed(dict(duration=float('nan'),utterances=[]))
 def test_canonical_mismatch_rejected(self):
  with self.assertRaisesRegex(ValueError,'disagree'):
   m.validate_timed(dict(duration=3,utterances=[dict(text='A B',anchors=[dict(text='A C',start=0,end=2)])]))
 def test_break_after_is_respected(self):
  font,_,_=m.load_font('Hola mundo',64)
  picked=m.chunks([dict(text='Hola',break_after=True),dict(text=' mundo')],m.make_wrapper(font,900))
  self.assertEqual(len(picked),2)
 def test_ass_control_sequences_become_visible(self):
  self.assertEqual(m.ass_text('Texto {\\pos(1,2)}\nfin'),'Texto ｛＼pos(1,2)｝\\Nfin')
  self.layout('Texto {\\pos(1,2)} visible, con comas.')
 def test_no_audio_outputs_no_fake_time_files(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);source=root/'lines.json';out=root/'new'
   source.write_text(json.dumps(dict(utterances=[dict(text='Hola, pequeña.')])),'utf-8')
   proc=subprocess.run([sys.executable,str(ROOT/'scripts/subtitles.py'),'text','--input',str(source),'--output',str(out)],capture_output=True,text=True,encoding='utf-8')
   self.assertEqual(proc.returncode,0,proc.stderr)
   self.assertTrue((out/'captions.untimed.json').exists());self.assertFalse(list(out.glob('*.srt')));self.assertFalse(list(out.glob('*.ass')))
   doc=json.loads((out/'captions.untimed.json').read_text('utf-8'))
   self.assertTrue(all('start' not in c and 'end' not in c for c in doc['cues']))
 def test_existing_output_is_preserved(self):
  with tempfile.TemporaryDirectory() as temp:
   root=Path(temp);source=root/'lines.txt';source.write_text('Hola','utf-8');out=root/'old';out.mkdir();marker=out/'keep.txt';marker.write_text('keep','utf-8')
   with self.assertRaisesRegex(ValueError,'already exists'):
    m.run(argparse.Namespace(input=str(source),output=str(out),profile=str(ROOT/'style.json'),mode='text'))
   self.assertEqual(marker.read_text('utf-8'),'keep')
 def test_timed_ass_has_safe_wrap_and_two_line_events(self):
  with tempfile.TemporaryDirectory() as temp:
   path=Path(temp)/'captions.ass';m.write_ass(path,[dict(start=1,end=2,text='Uno, dos\ntres')],self.profile,'Noto Sans')
   text=path.read_text('utf-8-sig');self.assertIn('WrapStyle: 2',text);self.assertIn('Uno, dos\\Ntres',text)
 def test_font_missing_glyph_fails(self):
  with self.assertRaisesRegex(ValueError,'no glyph'):m.load_font('Hello \U0010ffff',64)

if __name__=='__main__':unittest.main(verbosity=2)
