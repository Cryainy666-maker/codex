import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import prompt_workflow as pw
from joint_speech import valid_binding

class JointSourceValidation(unittest.TestCase):
    names={'a':{'name':'Ana'},'b':{'name':'Beto'}}
    def raw(self,beat):
        return {'episodes':[{'episode':'01','scenes':[{'id':'s','beats':[beat]}]}]}
    def test_single_source_shape_is_unchanged(self):
        u=pw.normalize_script(self.raw({'type':'dialogue','speaker':'a','es':'Hola.'}),self.names)[0]
        self.assertEqual(u['speaker'],'a');self.assertNotIn('speakers',u)
        self.assertTrue(valid_binding(u,{'voice_id':'v'},{'v':{'entity_id':'a','modes':['dialogue']}}))
        self.assertFalse(valid_binding(u,{'voice_ids':['v']},{'v':{'entity_id':'a','modes':['dialogue']}}))
    def test_joint_source_invalid_shapes_remain_rejected(self):
        for kind,speaker,persons in [('vo',None,['a','b']),('dialogue',None,['a']),('dialogue',None,['a','a']),('dialogue',None,['a','missing']),('dialogue','b',['a','b']),('dialogue',None,'a,b'),('action',None,['a','b'])]:
            with self.subTest(kind=kind,speaker=speaker,persons=persons),self.assertRaisesRegex(ValueError,'SOURCE_JOINT_SPEAKERS_INVALID'):
                pw.normalize_script(self.raw({'type':kind,'speaker':speaker,'speakers':persons,'es':'Hola.'}),self.names)
    def test_joint_first_speaker_mirror_remains_compatible(self):
        u=pw.normalize_script(self.raw({'type':'dialogue','speaker':'a','speakers':['a','b'],'es':'Hola.'}),self.names)[0]
        self.assertEqual((u['speaker'],u['speakers']),('a',['a','b']))
    def test_unknown_single_source_still_rejected(self):
        for identity in (None,'missing'):
            with self.subTest(identity=identity),self.assertRaisesRegex(ValueError,'Unknown speaker'):
                pw.normalize_script(self.raw({'type':'dialogue','speaker':identity,'es':'Hola.'}),self.names)
    def test_mode_and_mixed_binding_still_rejected(self):
        u={'speaker':'a','speakers':['a','b'],'type':'dialogue'}
        routes={'v1':{'entity_id':'a','modes':['dialogue']},'v2':{'entity_id':'b','modes':['vo']}}
        self.assertFalse(valid_binding(u,{'voice_ids':['v1','v2']},routes))
        routes['v2']['modes']=['dialogue']
        self.assertFalse(valid_binding(u,{'voice_ids':['v1','v2'],'voice_id':'v1'},routes))
        self.assertFalse(valid_binding(u,{'voice_ids':['v1','v2'],'voice_id':None},routes))
        self.assertTrue(valid_binding(u,{'voice_ids':['v1','v2']},routes))
if __name__=='__main__':unittest.main()
