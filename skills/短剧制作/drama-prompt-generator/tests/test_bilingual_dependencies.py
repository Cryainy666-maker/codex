"""Independent synthetic source/index/local-dependency checks, not user/media PASS."""
import copy
import tempfile
import unittest
from pathlib import Path

from test_workflow import Fixture,w
import batch_runtime as rt
import fixed_export as fx


class BilingualDependencies(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='bilingual-dependencies-')
        self.root=Path(self.tmp.name)
        self.f=Fixture(self.root/'fixture')
        f=self.f
        f.synthetic_auto_contracts=False;f.synthetic_auto_production=False
        f.p['workflow_contract_version']='1.6.7-a'
        f.p['sources'].pop('observations',None)
        self.actors=['ines','sol','luz','mara']
        f.names={a:{'name':a.title()+' Álvarez','zh':a+'全名',
            'voice':'中音清晰，克制'} for a in self.actors}
        f.raw=[]
        for ep in (1,2):
            beats=[]
            for actor in self.actors[(ep-1)*2:ep*2]:
                beats.extend([{'type':'action','speaker':'','es':f.names[actor]['name']+' sostiene el papel.',
                    'zh':actor+'握住纸张。'},
                    {'type':'dialogue','speaker':actor,'es':'Sí. Estoy aquí.',
                     'zh':actor+'：是的，我就在这里。','delivery_zh':'平静而清楚','delivery_es':'Serena y clara'}])
            f.raw.append({'episode':ep,'title_zh':'第%s集中文名'%ep,'title_es':'Título %s'%ep,
                'scenes':[{'id':'HALL%s'%ep,'heading_es':'INT. SALA %s — NOCHE'%ep,
                    'title_zh':'第%s间房间，夜'%ep,'beats':beats}]})
        f.b['story_units']=w.normalize_script(f.raw,f.names)
        base_items={x['id']:copy.deepcopy(x) for x in f.r['items']}
        route=copy.deepcopy(next(r for r in f.r['voice_routes'] if r['entity_id']=='ines'))
        template=copy.deepcopy(f.b['segments'][0]);prototype=copy.deepcopy(template['shots'][0])
        f.r['items']=[];f.r['voice_routes']=[];segments=[]
        for n,actor in enumerate(self.actors):
            episode='%02d'%(n//2+1);label='AB'[n%2];sid='EP%s_%s'%(episode,label)
            refs=[]
            for old,rid,entity,code in [('r1','person_'+actor,actor,'Image500%s'%n),
                ('r2','scene_'+actor,'HALL%s'%(n//2+1),'Scene500%s'%n),
                ('r3','prop_'+actor,'paper_'+actor,'Prop500%s'%n),
                ('voice_file','audio_'+actor,actor,'Audio500%s'%n)]:
                item=copy.deepcopy(base_items[old]);item.update(id=rid,entity_id=entity,name=entity,code=code)
                f.r['items'].append(item)
                if old!='voice_file':refs.append(rid)
            voice=copy.deepcopy(route);voice.update(id='voice_'+actor,entity_id=actor,
                resource_id='audio_'+actor,code='Audio500%s'%n)
            f.r['voice_routes'].append(voice)
            action,speech=f.b['story_units'][n*2:n*2+2]
            sh=copy.deepcopy(prototype)
            sh.update(visible_ids=[actor],resource_ids=refs,action_ids=[action['id']],
                picture=f.names[actor]['name']+'保持握住纸张，目光停在纸上。',
                framing=f.names[actor]['name']+'与手中纸张',space=f.names[actor]['name']+'站在门内',
                visibility={'partial_ids':[],'offscreen_ids':[],'mouth_visible_ids':[actor]},
                speech=[{'unit_id':speech['id'],'start':0,'end':len(speech['text']),
                    'window_start':0,'window_end':2,'voice_id':'voice_'+actor,'performance':'本句平静说清'}])
            sh['continuity']={'from':None,'mode':'opening','end_state':f.names[actor]['name']+'仍站在门内，纸张未松。'}
            sh['photography'].update(unit_id=sid+'/shot01',viewpoint_key=sid,path_id=sid,subject_ids=[actor])
            sh.pop('source_fact_id',None)
            seg=copy.deepcopy(template);seg.update(id=sid,episode=episode,label=label,shots=[sh])
            seg['continuation'].update(use=False,**{'from':None},state='本场首态',reason='本场独立取景')
            seg['continuation'].pop('handoff',None)
            segments.append(seg)
        f.b['segments']=segments
        f.b['appearances']={'coverage':'unresolved','entities':[]}
        self.sync()

    def tearDown(self):self.tmp.cleanup()

    def sync(self):
        f=self.f
        w.write(f.script,f.raw);w.write(f.name_file,f.names)
        f.p['sources']['script']=w.ref(f.script,f.pp.parent)
        f.p['sources']['names']=w.ref(f.name_file,f.pp.parent)
        f.b['story_units']=w.normalize_script(f.raw,f.names,fx.enabled(f.p))
        w.save_task(f.pp,f.p,f.rp,f.r,f.bp,f.b)

    def local(self):
        return {s['id']:rt.local_snapshot(w,self.f.pp,s['id'],scope='semantic') for s in self.f.b['segments']}

    def reading(self):
        return {s['id']:w.object_hash(fx.script_reading_subject(self.f.b,self.f.names,s['id']))
                for s in self.f.b['segments']}

    def assert_first_only_reading_and_far_unchanged(self,before_reading,before_local):
        after_reading=self.reading();after_local=self.local()
        self.assertNotEqual(before_reading['EP01_A'],after_reading['EP01_A'])
        for sid in ('EP01_B','EP02_A','EP02_B'):
            self.assertEqual(before_reading[sid],after_reading[sid],sid)
        self.assertNotEqual(before_local['EP01_A'],after_local['EP01_A'])
        # Existing local semantics include immediate neighbours, even across episode boundaries.
        self.assertEqual(before_local['EP02_B'],after_local['EP02_B'])

    def test_normalize_preserves_bilingual_source_fields_and_source_identity(self):
        units=w.normalize_script(self.f.raw,self.f.names)
        old=w.normalize_script(self.f.raw,self.f.names,include_reading=False)
        for u,base in zip(units,old):
            self.assertEqual({k:u[k] for k in base},base)
            episode=int(u['episode']);beat=int(u['source_pointer'].rsplit('/',1)[-1])-1
            original=self.f.raw[episode-1]['scenes'][0]['beats'][beat]
            self.assertEqual(u['text'],original['es']);self.assertEqual(u['text_zh'],original['zh'])
            self.assertEqual(u['source_pointer'],'/%02d/scenes/1/beats/%s'%(episode,beat+1))
            self.assertEqual(u['episode_title_zh'],'第%s集中文名'%episode)
            self.assertEqual(u['episode_title_es'],'Título %s'%episode)
            self.assertEqual(u['scene_heading_zh'],'第%s间房间，夜'%episode)
            if u['type']=='dialogue':
                self.assertEqual(u['tone_zh'],original['delivery_zh'])
                self.assertEqual(u['tone_es'],original['delivery_es'])

    def test_one_chinese_turn_source_ref_and_index_only_change_its_reading(self):
        reading,local=self.reading(),self.local()
        identity=[(u['id'],u['text'],u['source_pointer']) for u in self.f.b['story_units']]
        before_ref=copy.deepcopy(self.f.p['sources']['script'])
        self.f.raw[0]['scenes'][0]['beats'][1]['zh']='是，我一直在这里。'
        self.sync()
        self.assertNotEqual(before_ref['sha256'],self.f.p['sources']['script']['sha256'])
        self.assertEqual(identity,[(u['id'],u['text'],u['source_pointer']) for u in self.f.b['story_units']])
        self.assert_first_only_reading_and_far_unchanged(reading,local)

    def test_names_zh_changes_real_speaker_reading_and_related_local_review(self):
        reading,local=self.reading(),self.local()
        self.f.names['ines']['zh']='伊内斯·阿尔瓦雷斯';self.sync()
        first=fx.script_reading_subject(self.f.b,self.f.names,'EP01_A')
        self.assertEqual(next(r for r in first if r['kind']=='turn')['name_zh'],'伊内斯·阿尔瓦雷斯')
        self.assert_first_only_reading_and_far_unchanged(reading,local)

    def test_action_translation_changes_its_actual_mapping_dependencies(self):
        reading,local=self.reading(),self.local()
        self.f.raw[0]['scenes'][0]['beats'][0]['zh']='伊内斯稳稳拿着那张纸。';self.sync()
        self.assert_first_only_reading_and_far_unchanged(reading,local)

    def test_scene_title_fallback_changes_all_and_only_scene_readers(self):
        reading,local=self.reading(),self.local()
        self.f.raw[0]['scenes'][0]['title_zh']='第一间房间，深夜';self.sync()
        changed={sid for sid,value in reading.items() if value!=self.reading()[sid]}
        self.assertEqual(changed,{'EP01_A','EP01_B'})
        self.assertNotEqual(local['EP01_A'],self.local()['EP01_A'])
        self.assertEqual(local['EP02_B'],self.local()['EP02_B'])

    def test_episode_titles_change_only_that_episode_reading(self):
        for key,value in [('title_zh','新的中文集名'),('title_es','Nuevo título español')]:
            with self.subTest(key=key):
                reading,local=self.reading(),self.local()
                self.f.raw[0][key]=value;self.sync()
                changed={sid for sid,h in reading.items() if h!=self.reading()[sid]}
                self.assertEqual(changed,{'EP01_A','EP01_B'})
                self.assertNotEqual(local['EP01_A'],self.local()['EP01_A'])
                self.assertEqual(local['EP02_B'],self.local()['EP02_B'])

    def test_performance_current_fragment_changes_actual_reading_and_review(self):
        reading,local=self.reading(),self.local()
        self.f.b['segments'][0]['shots'][0]['speech'][0]['performance']='先稳住，再轻声强调 aquí。'
        self.sync()
        turn=next(r for r in fx.script_reading_subject(self.f.b,self.f.names,'EP01_A') if r['kind']=='turn')
        self.assertEqual(turn['mappings'][0]['performance'],'先稳住，再轻声强调 aquí。')
        self.assert_first_only_reading_and_far_unchanged(reading,local)

    def test_old_contract_prompt_body_is_byte_identical_after_reading_changes(self):
        self.f.p['workflow_contract_version']='1.6.5-a';self.sync()
        def prompts():
            p=copy.deepcopy(self.f.p);p['_path']=str(self.f.pp)
            return {s['id']:w.render_segment(p,self.f.r,self.f.b,s) for s in self.f.b['segments']}
        before=prompts();source_identity=[(u['text'],u['source_pointer']) for u in self.f.b['story_units']]
        self.f.raw[0]['title_zh']='新标题';self.f.raw[0]['title_es']='Nuevo título'
        self.f.raw[0]['scenes'][0]['title_zh']='新场景'
        self.f.raw[0]['scenes'][0]['beats'][1]['zh']='新译文'
        self.f.names['ines']['zh']='新的中文全名';self.sync()
        self.assertEqual(before,prompts())
        self.assertEqual(source_identity,[(u['text'],u['source_pointer']) for u in self.f.b['story_units']])
        self.assertTrue(all('text_zh' not in u for u in self.f.b['story_units']))


if __name__=='__main__':unittest.main()
