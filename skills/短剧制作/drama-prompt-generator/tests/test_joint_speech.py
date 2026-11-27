import copy,sys,unittest,json,tempfile

from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import fixed_export as export
import prompt_workflow as pw
import first_draft as draft
from test_first_draft import inputs
from test_workflow import Fixture

class JointSpeech(unittest.TestCase):
    def test_explicit_source_joint_is_one_unit_and_preserves_speakers(self):
        raw={'episodes':[{'episode':'01','scenes':[{'id':'s','beats':[{'type':'dialogue','speaker':None,'speakers':['a','b'],'es':'¡Papá!','zh':'爸爸！'}]}]}]}
        u=pw.normalize_script(raw,{'a':{'name':'Ana'},'b':{'name':'Beto'}})
        self.assertEqual(len(u),1)
        self.assertEqual(u[0]['speakers'],['a','b'])
        self.assertEqual(u[0]['text'],'¡Papá!')

    def test_joint_prepare_and_compose_both_route_ids(self):
        p,r,b,n,plan=inputs()
        b['story_units'][0]['speakers']=['a','b']
        r['voice_routes'].append({'id':'v2','entity_id':'b','modes':['dialogue'],'state':'pending','description':'本人自然音'})
        speech=plan['scenes'][0]['events'][0]['shots'][0]['speech'][0]
        speech.pop('voice_id');speech['voice_ids']=['v','v2']
        plan['input_sha256']=draft.input_subject(p,r,b,n)
        built=draft.compose(p,r,b,n,plan)
        self.assertEqual(built['segments'][0]['shots'][0]['speech'][0]['voice_ids'],['v','v2'])

    def test_wrong_or_missing_joint_voice_is_rejected(self):
        for ids in (['v'], ['v', 'v'], ['v2', 'v'], ['v', 'bogus']):
            p,r,b,n,plan=inputs()
            b['story_units'][0]['speakers']=['a','b']
            r['voice_routes'].append({'id':'v2','entity_id':'b','modes':['dialogue'],'state':'pending','description':'本人自然音'})
            sp=plan['scenes'][0]['events'][0]['shots'][0]['speech'][0];sp.pop('voice_id');sp['voice_ids']=ids
            plan['input_sha256']=draft.input_subject(p,r,b,n)
            with self.subTest(ids=ids), self.assertRaisesRegex(ValueError,'DRAFT_VOICE_ROUTE'):
                draft.compose(p,r,b,n,plan)

    def test_other_overlap_remains_rejected(self):
        for new_start in (.5, 0):
            p,r,b,n,plan=inputs();shot=plan['scenes'][0]['events'][0]['shots'][0]
            second=copy.deepcopy(shot['speech'][0]);second['window_start']=new_start
            second['unit_id']='u3'; b['story_units'].insert(1,dict(b['story_units'][0],id='u3'))
            plan['scenes'][0]['source_ids'].insert(1,'u3');plan['scenes'][0]['events'][0]['unit_ids'].append('u3');shot['speech'].append(second)
            plan['input_sha256']=draft.input_subject(p,r,b,n)
            with self.assertRaisesRegex(ValueError,'DRAFT_SPEECH_WINDOW'):
                draft.compose(p,r,b,n,plan)

    def test_render_one_source_with_two_real_voices_and_visible_mouth_only(self):
        p,r,b,n,plan=inputs(); b['story_units'][0]['speakers']=['a','b']
        r['voice_routes'][0].update(code='Audio1001',resource_id=None)
        r['voice_routes'].append({'id':'v2','entity_id':'b','modes':['dialogue'],'state':'pending',
                                  'description':'本人自然音','code':'Audio1002','resource_id':None})
        shot=plan['scenes'][0]['events'][0]['shots'][0];sp=shot['speech'][0]
        sp.pop('voice_id');sp['voice_ids']=['v','v2']
        for item in r['items']:item.update(file=None,selection='candidate',state_id='source',version='synthetic',usage=[])
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder)/'names.json').write_text(json.dumps(n,ensure_ascii=False),encoding='utf-8')
            p['_path']=str(Path(folder)/'project.json');p['sources']['names']={'path':'names.json'}
            p['config']['fixed_opening']='现代写实；9:16。';plan['input_sha256']=draft.input_subject(p,r,b,n)
            built=draft.compose(p,r,b,n,plan)
            rendered=pw.render_segment(p,r,built,built['segments'][0])
            self.assertEqual(rendered.count('Sí. Estoy aquí.'),1)
            self.assertIn('Ana Audio1001、Beto Audio1002 同时',rendered)
            self.assertIn('仅Image1004对口型',rendered)
            self.assertNotIn('仅Image1004、imageA对口型',rendered)
            rows=export.script_rows(built,names=n,project=p)
            mapping=next(row for row in rows if row.get('unit_id')=='u1')['mappings'][0]
            self.assertEqual(mapping['voice_ids'],['v','v2']);self.assertNotIn('voice_id',mapping)
            two_segments=copy.deepcopy(built)
            second=copy.deepcopy(two_segments['segments'][0]);second['id']='EP01_B'
            two_segments['segments'].append(second)
            context=pw.boundary_speech_context(two_segments)
            boundary=next(row for pair in context.values() for row in (pair.get('previous'),pair.get('following')) if row and row.get('unit_id')=='u1')
            self.assertEqual(boundary['voice_ids'],['v','v2']);self.assertNotIn('voice_id',boundary)
            self.assertEqual(''.join(row['text'] for row in rows if row.get('unit_id')=='u1'),'Sí. Estoy aquí.')
            self.assertTrue(all(row.get('speakers')==['a','b'] for row in rows if row.get('unit_id')=='u1'))
            reading=export.script_reading(built,n,rows=rows,project=p)
            turn=next(row for row in reading if row.get('unit_id')=='u1')
            self.assertEqual(turn['text'],'Sí. Estoy aquí.')
            self.assertIn('Ana',turn['name_es']);self.assertIn('Beto',turn['name_es'])
            html=export._script_html(rows,n,['01'],reading=reading,project=p)
            self.assertIn('Ana、Beto',html)
            self.assertIn('Sí. Estoy aquí.',html)
            shot['visible_ids']=['a','b']
            shot['visibility']={'partial_ids':[],'offscreen_ids':[],'mouth_visible_ids':['a','b']}
            both=draft.compose(p,r,b,n,plan)
            shown=pw.render_segment(p,r,both,both['segments'][0])
            self.assertIn('仅Image1004、imageA对口型',shown)
            shot['visibility']={'partial_ids':['b'],'offscreen_ids':[],'mouth_visible_ids':['a']}
            back=draft.compose(p,r,b,n,plan)
            shown=pw.render_segment(p,r,back,back['segments'][0])
            self.assertIn('仅Image1004对口型',shown)
            self.assertNotIn('仅Image1004、imageA对口型',shown)

    def test_real_check_accepts_joint_and_rejects_missing_or_wrong_route(self):
        with tempfile.TemporaryDirectory() as td:
            f=Fixture(td)
            f.names['pal']={'name':'Paz','voice':'清楚年轻女声','direct_description':'imageA 门外孩子'}
            pw.write(f.name_file,f.names);f.p['sources']['names']['sha256']=pw.digest(f.name_file)
            beat=f.raw[0]['scenes'][0]['beats'][3];beat['speaker']=None;beat['speakers']=['ines','pal']
            pw.write(f.script,f.raw);f.p['sources']['script']['sha256']=pw.digest(f.script)
            f.b['story_units']=pw.normalize_script(f.raw,f.names)
            f.r['voice_routes'].append({'id':'vpal','entity_id':'pal','modes':['dialogue'],'state':'described',
                                        'description':'清楚年轻女声','resource_id':None,'code':None})
            speech=f.b['segments'][1]['shots'][0]['speech'][0]
            own=speech.pop('voice_id');speech['voice_ids']=[own,'vpal']
            f.save();self.assertEqual(f.errors(),set())
            f.p['workflow_contract_version']='1.6.7-a';f.save()
            files=export.compile_export(pw,f.pp)
            self.assertIn('00_提示词.html',files)
            self.assertIn('Paz',files['00_提示词.html']['text'])
            record=export.segment_record(pw,f.pp,f.b['segments'][1])
            self.assertEqual(record['prompt'].count('Esa no es mi firma.'),1)
            self.assertEqual(record['mini_script'][0]['speakers'],['ines','pal'])
            f.p['workflow_contract_version']='1.6.5-a'
            for ids in ([own],['vpal',own]):
                speech['voice_ids']=ids;f.save()
                self.assertIn('SPEAKER_OR_MODE_AUDIO_MISMATCH',f.errors())

    def test_legacy_prefix_rejects_joint_even_when_one_or_both_faces_visible(self):
        for both in (False, True):
            p,r,b,n,plan=inputs();b['story_units'][0]['speakers']=['a','b']
            r['voice_routes'].append({'id':'v2','entity_id':'b','modes':['dialogue'],'state':'pending','description':'本人自然音'})
            sh=plan['scenes'][0]['events'][0]['shots'][0];sp=sh['speech'][0];sp.pop('voice_id');sp['voice_ids']=['v','v2']
            if both:
                sh['visible_ids']=['a','b'];sh['visibility']={'partial_ids':[],'offscreen_ids':[],'mouth_visible_ids':['a','b']}
            plan['input_sha256']=draft.input_subject(p,r,b,n);built=draft.compose(p,r,b,n,plan)
            units={u['id']:[u] for u in b['story_units']}
            problems,_=pw._annotate_conflicts(built['segments'][0],0,{'performance_prefix':'情绪高涨'},units,r,n,Path('.'),units)
            self.assertIn('PREFIX_REQUIRES_VISIBLE_DIALOGUE_FACE',problems)

    def test_joint_chinese_names_each_need_real_value(self):
        p,r,b,n,plan=inputs();b['story_units'][0]['speakers']=['a','b']
        r['voice_routes'].append({'id':'v2','entity_id':'b','modes':['dialogue'],'state':'pending','description':'本人自然音'})
        sp=plan['scenes'][0]['events'][0]['shots'][0]['speech'][0];sp.pop('voice_id');sp['voice_ids']=['v','v2']
        n['a']['name_zh']='安娜';n['b'].pop('name_zh',None)
        b['story_units'][0].update(text_zh='是的。我在这里。',episode_title_zh='当前集',episode_title_es='Actual',scene_heading='Cuarto',scene_heading_zh='房内',source_pointer='/01/scenes/0/beats/0')
        plan['input_sha256']=draft.input_subject(p,r,b,n);built=draft.compose(p,r,b,n,plan)
        def turn():
            rows=export.script_rows(built,names=n,project=p)
            return next(x for x in export.script_reading(built,n,rows=rows,project=p) if x['unit_id']=='u1')
        missing=turn();self.assertTrue(any('中文全名或称谓' in issue for issue in missing['pending']))
        n['b']['name_zh']='贝托';complete=turn()
        self.assertEqual(complete['name_zh'],'安娜、贝托')
        self.assertFalse(any('中文全名或称谓' in issue for issue in complete['pending']))
        self.assertEqual(complete['text'],'Sí. Estoy aquí.')

    def test_single_visible_prefix_and_name_still_work(self):
        p,r,b,n,plan=inputs();n['a']['name_zh']='安娜'
        b['story_units'][0].update(text_zh='是的。我在这里。',episode_title_zh='当前集',episode_title_es='Actual',scene_heading='Cuarto',scene_heading_zh='房内',source_pointer='/01/scenes/0/beats/0')
        plan['input_sha256']=draft.input_subject(p,r,b,n);built=draft.compose(p,r,b,n,plan)
        units={u['id']:[u] for u in b['story_units']}
        problems,_=pw._annotate_conflicts(built['segments'][0],0,{'performance_prefix':'轻声'},units,r,n,Path('.'),units)
        self.assertEqual(problems,[])
        rows=export.script_rows(built,names=n,project=p)
        turn=next(x for x in export.script_reading(built,n,rows=rows,project=p) if x['unit_id']=='u1')
        self.assertEqual(turn['name_zh'],'安娜')
        self.assertFalse(any('中文全名或称谓' in issue for issue in turn['pending']))

if __name__=='__main__':unittest.main()
