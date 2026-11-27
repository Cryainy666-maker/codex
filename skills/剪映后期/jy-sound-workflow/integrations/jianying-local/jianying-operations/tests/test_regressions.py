import copy
import json
import math
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"server"))
import engine as e
import guardrails as g


class Subtitles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.audio = self.root/"audio.wav"
        import numpy as np
        data = np.zeros(40*16000, dtype=np.int16)
        for start,end in [(35.1,37.22),(38.,38.42)]:
            t=np.arange(round((end-start)*16000))/16000
            data[round(start*16000):round(start*16000)+len(t)]=(np.sin(2*np.pi*220*t)*6000).astype(np.int16)
        with wave.open(str(self.audio),"wb") as f:
            f.setnchannels(1);f.setsampwidth(2);f.setframerate(16000);f.writeframes(data.tobytes())

    def tearDown(self): self.tmp.cleanup()

    def project(self, script="Maya: I'd never forget that crescent scar.\nMiles: My brother."):
        return e.new_project(str(self.audio),script_text=script,project_dir=str(self.root/"project"))

    def example_words(self):
        texts=["I'd","never","forget","that","crescent","scar","my","brother"]
        times=[(35.1,35.25),(35.25,35.5),(35.5,35.9),(35.9,36.1),(36.1,36.7),(36.7,37.19),(37.19,38.09),(38.09,38.41)]
        return [{"raw":t,"start":s,"end":en,"probability":.3 if t=="scar" else .95} for t,(s,en) in zip(texts,times)]

    def generated(self):
        p=self.project()
        with patch.object(e,"transcribe",return_value=(self.example_words(),[])):
            e.generate(p["project_dir"])
        return e.load_project(p["project_dir"])

    def test_bilingual_roles_and_stage_directions(self):
        s="标题\nEight Gyms Title\n第9集\n9-1 拳馆 内 日\n人物：Maya、Miles\n△她回头。\nMaya（VO）：我不会忘记。\nI'd never forget that crescent scar.\nMiles：我的兄弟。\nMy brother!\n【字幕：三年后。】"
        self.assertEqual(g.parse_dialogue(text=s),[{"speaker":"Maya","text":"I'd never forget that crescent scar."},{"speaker":"Miles","text":"My brother!"}])

    def test_chinese_speaker_names_are_retained(self):
        s="裁判：比赛开始。\nFight!\nNoah：我来了。\nI'm here."
        self.assertEqual([x["speaker"] for x in g.parse_dialogue(text=s)],["裁判","Noah"])

    def test_raw_and_aligned_words_are_retained(self):
        p=self.generated();folder=Path(p["project_dir"])
        self.assertTrue((folder/"transcript.raw.json").exists())
        self.assertEqual(len(e.read_transcript(str(folder/"transcript.raw.json"))),8)
        self.assertEqual(len(json.loads((folder/"transcript.aligned.json").read_text())["words"]),8)

    def test_crescent_scar_and_my_brother_cannot_share_caption(self):
        p=self.generated()
        self.assertFalse(any('scar' in c['text'].lower() and 'brother' in c['text'].lower() for c in p['cues']))
        left=next(c for c in p['cues'] if 'scar' in c['text'])
        right=next(c for c in p['cues'] if 'brother' in c['text'])
        self.assertLessEqual(left['end'],37.3);self.assertGreaterEqual(right['start'],37.95)
        self.assertEqual(left['speakers'],['Maya']);self.assertEqual(right['speakers'],['Miles'])

    def test_short_next_speaker_not_merged(self):
        w=e._clean_words([{'raw':'fine','start':1,'end':1.4},{'raw':'Noah','start':1.42,'end':1.6}])
        w[0].update(script_line=0,speaker='Maya');w[1].update(script_line=1,speaker='Miles')
        self.assertEqual(len(e._make_chunks(w,e.DEFAULTS)),2)

    def test_unknown_name_word_does_not_hide_next_speaker(self):
        w=e._clean_words([{'raw':'the','start':1,'end':1.2},{'raw':'dawn','start':1.2,'end':1.4},
                          {'raw':'so','start':1.42,'end':1.6}])
        w[0].update(script_line=0,speaker='Rocco');w[2].update(script_line=1,speaker='Noah')
        chunks=e._make_chunks(w,e.DEFAULTS)
        self.assertEqual(len(chunks),2)
        self.assertFalse(any(len({x['speaker'] for x in c if x.get('speaker')})>1 for c in chunks))

    def test_glossary_does_not_treat_this_or_mafia_as_name(self):
        s=[{'speaker':'Noah','text':'This family is a Mafia family. Ask Ethan, then find Rosen.'},
           {'speaker':'Jack','text':'Call Ethan, then call Rosen.'}]
        names=g.glossary(s)
        self.assertNotIn('This',names);self.assertNotIn('Mafia',names)
        self.assertIn('Ethan',names);self.assertIn('Rosen',names)

    def test_repeated_vocative_name_before_exclamation_is_extracted(self):
        names=g.glossary([{'speaker':'Noah','text':'Rosen! Come here.'},
                          {'speaker':'Jack','text':'Rosen! Listen to me.'},
                          {'speaker':'Noah','text':'Good! Keep going.'},
                          {'speaker':'Jack','text':'Good! Keep going.'}])
        self.assertIn('Rosen',names);self.assertNotIn('Good',names)

    def test_acoustic_pause_is_protected_even_same_script_line(self):
        w=e._clean_words(self.example_words())
        for x in w:x.update(script_line=0,speaker='Maya')
        g.refine_pauses(w,self.audio,e.DEFAULTS)
        chunks=e._make_chunks(w,e.DEFAULTS)
        self.assertFalse(any('scar' in [x['text'] for x in c] and 'my' in [x['text'] for x in c] for c in chunks))

    def test_name_correction_requires_script_context(self):
        script=[{'speaker':'Noah','text':'The Vittorio family has a solid reputation.'}]
        names=g.glossary(script);words=e._clean_words([{'raw':t,'start':i,'end':i+.2} for i,t in enumerate('The Vitidio family has a solid reputation'.split())])
        audit=g.check_names(words,script,names)
        self.assertEqual(words[1]['text'],'Vittorio');self.assertTrue(audit[0]['automatic'])

    def test_common_word_may_is_not_rewritten_to_maya(self):
        script=[{'speaker':'Maya','text':'You may leave now.'}]
        w=e._clean_words([{'raw':t,'start':i,'end':i+.2} for i,t in enumerate('You may leave now'.split())])
        g.check_names(w,script,g.glossary(script));self.assertEqual(w[1]['text'],'may')

    def test_location_vocabulary_does_not_capitalize_ordinary_words(self):
        script=[{'speaker':'Noah','text':'We need a new gym.'}]
        w=e._clean_words([{'raw':t,'start':i,'end':i+.2} for i,t in enumerate('We need a new gym'.split())])
        g.check_names(w,script,['Noah','New','Gym'])
        self.assertEqual([x['text'] for x in w],['We','need','a','new','gym'])

    def test_name_case_uses_current_script_context(self):
        script=[{'speaker':'Maya','text':'I know Noah.'}]
        w=e._clean_words([{'raw':t,'start':i,'end':i+.2} for i,t in enumerate('I know noah'.split())])
        g.check_names(w,script,['Noah','Maya']);self.assertEqual(w[2]['text'],'Noah')

    def test_name_spelling_preserves_spoken_possessive(self):
        script=[{'speaker':'Jack','text':"I have Miles's records here."}]
        w=e._clean_words([{'raw':t,'start':i,'end':i+.2} for i,t in enumerate("I have Myles's records here".split())])
        g.check_names(w,script,['Jack','Miles']);self.assertEqual(w[2]['text'],"Miles's")

    def test_script_difference_does_not_remove_spoken_possessive(self):
        script=[{'speaker':'Jack','text':'I know Miles from school.'}]
        w=e._clean_words([{'raw':t,'start':i,'end':i+.2} for i,t in enumerate("I know Myles's from school".split())])
        g.check_names(w,script,['Jack','Miles']);self.assertEqual(w[2]['text'],"Myles's")
        self.assertIn('name_proposal',w[2])

    def test_wrong_blood_is_flagged_not_blindly_rewritten(self):
        script=[{'speaker':'Miles','text':"That's our Vaughn blood."}]
        w=e._clean_words([{'raw':t,'start':i,'end':i+.2} for i,t in enumerate("That's our wrong blood".split())])
        g.check_names(w,script,g.glossary(script))
        self.assertEqual(w[2]['text'],'wrong');self.assertIn('name_proposal',w[2])

    def test_script_file_change_blocks_stale_export(self):
        script=self.root/'script.txt';script.write_text('Noah: Hello.',encoding='utf8')
        p=e.new_project(str(self.audio),script_path=str(script),project_dir=str(self.root/'project'))
        p['cues']=[{'id':1,'start':1.,'end':2.,'text':'Hello','approved':False,'flags':[]}];e.save_project(p)
        script.write_text('Jack: Hello.',encoding='utf8')
        with self.assertRaisesRegex(ValueError,'reference changed'):e.export_srt(p['project_dir'])

    def test_update_reference_preserves_edited_text_and_times(self):
        p=self.project();p['cues']=[{'id':1,'start':1.,'end':2.,'text':'Manual line','approved':True,'flags':[]}];e.save_project(p)
        e.update_reference(p['project_dir'],script_text='Jack: A newer line.')
        c=e.load_project(p['project_dir'])['cues'][0]
        self.assertEqual((c['text'],c['start'],c['end'],c['approved']),('Manual line',1.,2.,True))

    def test_import_without_words_does_not_claim_audio_verified(self):
        p=self.project();s=self.root/'in.srt';s.write_text('1\n00:00:01,000 --> 00:00:03,000\nHello\n',encoding='utf8')
        e.import_srt(p['project_dir'],str(s));result=e.export_srt(p['project_dir'])
        self.assertFalse(result['human_audio_reviewed']);self.assertFalse(result['word_evidence_available'])
        self.assertEqual(result['review_status'],'pending_review')

    def test_srt_reimport_preserves_confidence_and_detects_crossing(self):
        p=self.generated();s=self.root/'cross.srt'
        s.write_text("1\n00:00:35,100 --> 00:00:38,500\nI'd never forget that\ncrescent scar my brother\n",encoding='utf8')
        q=e.import_srt(p['project_dir'],str(s),replace_existing=True)
        self.assertEqual(q['flag_counts'].get('speaker_cross'),1)
        self.assertEqual(q['flag_counts'].get('low_confidence'),1)
        with self.assertRaises(ValueError):e.export_srt(p['project_dir'])

    def test_manual_work_not_silently_regenerated(self):
        p=self.project();p['edits']=[{'reason':'user edit'}];e.save_project(p)
        with self.assertRaisesRegex(ValueError,'reviewed/edited'):e.generate(p['project_dir'])

    def test_split_preserves_words_style_independent_and_audits(self):
        p=self.project();s=self.root/'in.srt';s.write_text("1\n00:00:35,100 --> 00:00:38,500\nI'd never forget that\ncrescent scar my brother\n",encoding='utf8')
        e.import_srt(p['project_dir'],str(s));r=e.split_cue(p['project_dir'],1,6,38.,37.24)
        self.assertEqual(r['right']['text'],'my brother')
        self.assertEqual(r['left']['end'],37.24)
        self.assertEqual(e.load_project(p['project_dir'])['edits'][-1]['operation'],'split at verified speaker/pause boundary')

    def test_invalid_split_leaves_project_unchanged(self):
        p=self.generated();before=Path(p['project_dir'],'project.json').read_bytes()
        with self.assertRaises(ValueError):e.split_cue(p['project_dir'],p['cues'][0]['id'],1,99.)
        self.assertEqual(before,Path(p['project_dir'],'project.json').read_bytes())

    def test_merge_cannot_cross_speakers_or_pause(self):
        p=self.generated()
        with self.assertRaisesRegex(ValueError,'different speakers|breath pause'):e.merge_cues(p['project_dir'],p['cues'][0]['id'],p['cues'][1]['id'])

    def test_move_premature_thanks_across_silence_keeps_words(self):
        p=self.project();p['cues']=[{'id':1,'start':1.,'end':2.9,'text':'Technical knockout thanks','approved':False,'flags':[]},
                                  {'id':2,'start':8.,'end':10.,'text':'for the gift','approved':False,'flags':[]}];e.save_project(p)
        r=e.move_tail(p['project_dir'],1,1,source_end=2.4,target_start=7.9)
        self.assertEqual(r['source']['text'],'Technical knockout');self.assertEqual(r['target']['text'],'thanks for the gift')
        self.assertEqual(r['target']['start'],7.9)

    def test_threshold_float_tolerance(self):
        c={'id':1,'start':1317.44,'end':1318.04,'text':'Mr Vaughn','flags':[]}
        self.assertNotIn('short',e.quality_check([c],e.DEFAULTS)['flag_counts'])

    def test_invalid_word_time_rejected(self):
        with self.assertRaises(ValueError):e._clean_words([{'raw':'hello','start':float('nan'),'end':1.}])

    def test_wrap_avoids_dangling_my(self):
        lines=e._wrap([{'text':x} for x in 'I want you to meet my brother'.split()],24,2)
        self.assertFalse(lines[0].lower().endswith(' my'))

if __name__ == '__main__': unittest.main()
