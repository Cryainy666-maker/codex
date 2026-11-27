"""Generation evidence never signs new adopted design or media."""
import copy,json,tempfile,unittest
from pathlib import Path
from test_first_draft import d

class DependencyPreparation95(unittest.TestCase):
    def test_offscreen_owner_gaze_is_checked_against_current_target_without_showing_owner(self):
        names={'a':{'name':'Ana'},'b':{'name':'Beto'}}
        facts={'start':{'a':{'space':'car wheel, sitting'},'b':{'space':'driver door','gaze':'Ana跪地处'}},'end':{'a':{'space':'car wheel, sitting'},'b':{'space':'driver door','gaze':'Ana跪地处'}}}
        before=copy.deepcopy(facts);v=d._spatial_execution_context(facts,['a'],names,{},[])
        owner=next(x for x in v['gaze_targets'] if x['entity_id']=='b')
        self.assertFalse(owner['owner_visible']);self.assertEqual(owner['phases']['start']['targets'][0]['states'][0]['state']['space'],'car wheel, sitting')
        self.assertEqual(facts,before);self.assertNotIn('pass',v)
    def test_unregistered_short_name_not_guessed_and_legal_gaze_not_rejected(self):
        names={'a':{'name':'Ana Silva'},'b':{'name':'Beto'}}
        for gaze in ('Ana跪地处','Ana Silva坐地处'):
            facts={phase:{'a':{'space':'car wheel, sitting'},'b':{'gaze':gaze}} for phase in ('start','end')}
            v=d._spatial_execution_context(facts,['a'],names,{},[])
            row=next(x for x in v['gaze_targets'] if x['entity_id']=='b')
            self.assertEqual(row['phases']['start']['gaze'],gaze)
            if gaze.startswith('Ana跪'):self.assertEqual(row['phases']['start']['targets'],[])
            self.assertNotIn('errors',v)
    def test_unbound_vocal_audio_is_located_not_auto_fixed_or_adopted(self):
        value='本人Audio1001连续无词尖叫';before=value
        v=d._audio_reference_attention(value,[],[{'id':'voice_a','code':'Audio1001'}])
        self.assertEqual(v['unbound_audio_codes'],['Audio1001']);self.assertFalse(v['quality_verified_by_tool'])
        self.assertEqual(value,before);self.assertIsNotNone(d._nonverbal_sfx_attention(value))
    def test_physical_sound_and_legitimate_current_voice_code_not_falsely_flagged(self):
        self.assertIsNone(d._audio_reference_attention('风声、衣料声',[],[]))
        self.assertIsNone(d._audio_reference_attention('Audio1001', [{'voice_id':'voice_a'}],[{'id':'voice_a','code':'Audio1001'}]))

class AdoptedDesignAttention95(unittest.TestCase):
    def context(self,root,rows,batch):
        (root/'observations.json').write_text(json.dumps({'protocol':'prompt-source-facts/1','project_id':'p','items':rows}),'utf-8')
        p={'project_id':'p','_path':str(root/'project.json'),'sources':{'observations':{'path':'observations.json'}}}
        return d._adopted_design_attention(p,batch)
    def test_changed_design_pending_but_equal_and_source_frame_reviews_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);row={'id':'f','target':'EP01_A/shot01','basis_type':'adopted_design','status':'reviewed','visible_ids':['a'],'start':{'a':{'space':'old'}},'end':{'a':{'space':'old'}}}
            shot={'source_fact_id':'f','visible_ids':['a'],'state_facts':{'start':{'a':{'space':'new'}},'end':{'a':{'space':'new'}}}}
            b={'segments':[{'id':'EP01_A','shots':[shot]}]};before=copy.deepcopy(row)
            v=self.context(root,[row],b);self.assertEqual(v['status'],'pending_review');self.assertEqual(v['targets'][0]['target'],'EP01_A/shot01');self.assertEqual(row,before)
            shot['state_facts']={'start':row['start'],'end':row['end']};self.assertEqual(self.context(root,[row],b)['targets'],[])
            row['basis_type']='source_frame';shot['state_facts']={'start':{},'end':{}};self.assertEqual(self.context(root,[row],b)['targets'],[])
    def test_invalid_observation_shape_is_unknown_not_empty_pass(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for value in ([], {'protocol':'prompt-source-facts/1','project_id':'foreign','items':[]}, {'protocol':'prompt-source-facts/1','project_id':'p','items':None}):
                (root/'observations.json').write_text(json.dumps(value),'utf-8')
                p={'project_id':'p','_path':str(root/'project.json'),'sources':{'observations':{'path':'observations.json'}}}
                self.assertEqual(d._adopted_design_attention(p,{'segments':[]})['status'],'unknown')

    def test_foreign_batch_is_unknown_even_when_observation_matches_project(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            self.context(root,[],{'segments':[]})
            p={'project_id':'p','_path':str(root/'project.json'),'sources':{'observations':{'path':'observations.json'}}}
            self.assertEqual(d._adopted_design_attention(p,{'project_id':'foreign','segments':[]})['status'],'unknown')

    def test_unread_or_foreign_observation_is_unknown_not_empty_pass(self):
        p={'project_id':'p','_path':'missing/project.json','sources':{'observations':{'path':'not-readable.json'}}}
        self.assertEqual(d._adopted_design_attention(p,{'segments':[]})['status'],'unknown')

if __name__=='__main__':unittest.main()
