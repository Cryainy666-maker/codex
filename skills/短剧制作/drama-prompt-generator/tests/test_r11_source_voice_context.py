"""Source-direction projection controls, not emotional or media acceptance."""
import copy
import unittest
from test_first_draft import inputs
import first_draft as draft


class SourceVoiceContextTests(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()

    def context(self):
        return draft.context(self.p,self.r,self.b,self.n)

    def test_actual_source_directions_keep_speaker_mode_and_full_original(self):
        unit=self.b['story_units'][0]
        unit.update(tone_es='A las otras mujeres,\ncon el volumen justo.',tone_zh='对身边女人说，音量恰好足够另一人听见。')
        for mode in ('vo','os','dialogue','offscreen'):
            with self.subTest(mode=mode):
                unit['type']=mode
                before=copy.deepcopy((self.p,self.r,self.b,self.n))
                actual=self.context()['source_voice_directions']
                self.assertEqual(actual,[{'unit_id':'u1','speaker':'a','type':mode,
                    'tone_es':unit['tone_es'],'tone_zh':unit['tone_zh']}])
                self.assertEqual((self.p,self.r,self.b,self.n),before)

    def test_absent_or_blank_source_directions_do_not_invent_emotion(self):
        self.assertEqual(self.context()['source_voice_directions'],[])
        self.b['story_units'][0].update(tone_es='',tone_zh='  ')
        self.assertEqual(self.context()['source_voice_directions'],[])
        self.b['story_units'][1]['tone_zh']='无声动作不能变声音指令'
        self.assertEqual(self.context()['source_voice_directions'],[])

    def test_projection_uses_current_episode_scope_and_source_change_binds_plan(self):
        self.b['story_units'][0]['tone_zh']='自然短答，句尾收住。'
        self.b['story_units'].append({'id':'other','episode':'02','type':'dialogue','speaker':'b',
            'text':'Otro episodio.','tone_zh':'另一集的说法'})
        self.assertEqual([r['unit_id'] for r in self.context()['source_voice_directions']],['u1'])
        old=draft.input_subject(self.p,self.r,self.b,self.n)
        self.plan['input_sha256']=old
        self.b['story_units'][0]['tone_zh']='改为直接追问。'
        with self.assertRaisesRegex(ValueError,'DRAFT_INPUT_CHANGED'):
            draft.compose(self.p,self.r,self.b,self.n,self.plan)
        self.p['target_episodes']=['02']
        self.assertEqual([r['unit_id'] for r in self.context()['source_voice_directions']],['other'])

    def test_english_uses_english_and_chinese_without_spanish_fallback(self):
        self.p['production_language']='en'
        self.b['story_units'][0].update(text='Yes. I am here.',production_language='en',
            tone_en='Low, direct, no extra pause.',tone_zh='低声直接答，不额外拖停。',tone_es='SYNTHETIC stale foreign field')
        rows=self.context()['source_voice_directions']
        self.assertEqual(rows,[{'unit_id':'u1','speaker':'a','type':'dialogue',
            'tone_en':'Low, direct, no extra pause.','tone_zh':'低声直接答，不额外拖停。'}])

    def test_intake_exposes_actual_routes_and_design_without_template_defaults(self):
        self.r['voice_routes'][0].update(description='  原有低声色  ',code='Audio1010',
            design={'mode':'sample_prompt','description':'  原有低声色  ','sample_lines':['Yes.','Listen.']})
        self.r['voice_routes'].append({'id':'not_used','entity_id':'b','state':'unclassified',
            'code':None,'description':'','design':None})
        self.b['appearances']={'status':'pending','coverage':'unresolved','entities':[]}
        before=copy.deepcopy((self.p,self.r,self.b,self.n))
        actual=self.context()['intake']['voice_routes']
        self.assertEqual(actual,self.r['voice_routes'])
        self.assertEqual((self.p,self.r,self.b,self.n),before)
        actual[0]['design']['sample_lines'].append('changed view only')
        self.assertEqual(self.r['voice_routes'][0]['design']['sample_lines'],['Yes.','Listen.'])
        self.assertIsNone(actual[1]['code'])
        self.assertIsNone(actual[1]['design'])

    def test_context_does_not_classify_or_block_missing_voice_design(self):
        self.r['voice_routes'][0].update(description='',code='Audio1010')
        self.r['voice_routes'][0].pop('design',None)
        actual=self.context()['intake']['voice_routes'][0]
        self.assertEqual(actual,self.r['voice_routes'][0])
        self.assertNotIn('design',actual)


if __name__=='__main__':
    unittest.main()
