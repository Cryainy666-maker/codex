"""SYNTHETIC ONLY: asset-only consumer integration.

Run only after the R3 candidate is frozen and explicitly dispatched by the owner.
Uses real candidate controller/adapter/planner with temporary synthetic records;
no network, actual images, external business state, or monkeypatching.
"""
import importlib.util
import json
import os
import copy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import test_controller as existing

SKILLS = Path(os.environ.get('R3_SKILLS_ROOT') or Path(__file__).resolve().parents[2]).resolve()
os.environ['NOVEL_VIDEO_SKILLS_ROOT'] = str(SKILLS)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


c = load('r3_controller', SKILLS / 'drama-novel-video-controller/scripts/controller.py')
video_fixture = load('r3_video_fixture', SKILLS / 'drama-remake-adaptation-pipeline/tests/synthetic_preflight_fixture.py')
asset_fixture = load('r3_asset_fixture', SKILLS / 'drama-asset-workflow/tests/test_asset_intake.py')


class AssetOnlyConsumer(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='SYNTHETIC-r3-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'downloads').mkdir()
        (self.root / 'work').mkdir()
        self.video = video_fixture.video_preflight(self.root / 'downloads' / 'video', action='asset_plan')
        self.ref = video_fixture.ref
        self.pid = self.video['pid']

    def build(self, *, asset_name='drama-asset-workflow', novel=False,
              owner='system', disposition='generate', source='manuscript'):
        v = self.video
        f = asset_fixture.Fixture(self.root / 'downloads' / 'asset', self.pid, kind='character')
        source_path = v['manuscript'] if source == 'manuscript' else v['video']
        f.p.update(task_kind='remake', language='fr', target_episodes=['1'],
                   workflow_intake=self.ref(v['intake']))
        f.p['sources'] = [{'id':'script', 'kind':'document', **self.ref(source_path)}]
        f.p['source_priority'] = ['script']
        f.p['settings']['image_code_schema'] = 'compact/1'
        if novel:
            f.p['settings']['novel_direct_profile'] = '1'
        f.r['asset_intake']['scene_occurrences'] = []
        f.b['target_episodes'] = ['1']
        for req in f.r['requirements']:
            req['episodes'] = ['1']
        hero, prop = f.r['requirements']
        hero.update(role_tier='lead', producer=owner, disposition=disposition,
                    prompt_resource_id='PROMPT1', formal_prompt_code='C1',
                    adopted_character_name='Camila', short_name='Camila常服',
                    planned_version='v01', planned_extension='.png')
        prop.update(producer='system', prompt_resource_id='PROMPT2', formal_prompt_code='P1',
                    short_name='收据', planned_version='v01', planned_extension='.png')
        f.seal()
        state = c.initialize(self.root, {'project_id':self.pid, 'source':self.ref(v['video']),
                                       'workflow_intake':self.ref(v['intake']), 'settings':{}})
        c.execute(state, 'source-preflight', {'project':self.ref(v['project']),
                  'adoption':self.ref(v['adoption']), 'action':'asset_plan'})
        asset_root = SKILLS / asset_name
        manifest = asset_root / 'bundle-manifest.json'
        meta = c.read(manifest)
        c.execute(state, 'module', {'name':'asset', 'producer_version':meta['version'],
                  'contract_major':1, 'semantic_fingerprint':'a'*64,
                  'producer_file':self.ref(asset_root / 'scripts/asset_flow.py'),
                  'contract_file':self.ref(asset_root / 'scripts/asset_plan.py'),
                  'execution_manifest':self.ref(manifest)})
        scope = ['1']
        subject = c.semantic_hash({'project_sha256':c.digest(f.pp),
                                   'resources_sha256':c.digest(f.rp), 'scope':scope})
        ev = self.ref(f.root / 'checks.txt')
        initial = {'version':subject, 'at':'2026-01-01T11:00:00Z',
                   'observation':'SYNTHETIC ONLY', 'evidence':ev}
        review = {'project_id':self.pid, 'scope':scope, 'subject_sha256':subject,
                  'observation':'SYNTHETIC ONLY', 'open_issues':[], 'evidence':ev,
                  'author':'synthetic-a', 'author_review':dict(initial,reviewer='synthetic-a'),
                  'main_review':dict(initial,reviewer='synthetic-b'),
                  'partner_review':dict(initial,reviewer='synthetic-c'),
                  'discussion_at':'2026-01-01T12:00:00Z', 'discussion':'SYNTHETIC ONLY'}
        review_path = f.root / 'SYNTHETIC-controller-review.json'
        review_path.write_text(json.dumps(review),encoding='utf8')
        return state, f, self.ref(review_path)

    def freeze(self, state, f, review):
        return c.execute(state, 'freeze', {'mode':'asset-only', 'asset_project':self.ref(f.pp),
                                           'review_evidence':review})

    def test_remake_main_system_hero_freezes(self):
        state, f, review = self.build()
        out = self.freeze(state, f, review)
        hero = next(row for row in out['image_targets'] if row['requirement_id']=='REQ1')
        self.assertEqual((hero['owner'], hero['code']), ('system','C1'))

    def test_remake_cast_plan_records_deferred_user_hero(self):
        state, f, review = self.build(asset_name='drama-asset-workflow-cast-plan',
                                      owner='user', disposition='pending')
        out = self.freeze(state, f, review)
        hero = next(row for row in out['image_targets'] if row['requirement_id']=='REQ1')
        self.assertEqual((hero['owner'], hero['code']), ('user','C1'))
        self.assertEqual(f.r['items'], [])

    def test_cast_plan_generic_image_authorization_cannot_unlock_system_hero(self):
        state, f, review = self.build(asset_name='drama-asset-workflow-cast-plan',owner='system')
        with self.assertRaisesRegex(ValueError,'IMAGE_OWNER_MISMATCH'):
            self.freeze(state, f, review)

    def test_explicit_novel_profile_keeps_user_hero(self):
        state, f, review = self.build(novel=True, owner='user')
        out = self.freeze(state, f, review)
        hero = next(row for row in out['image_targets'] if row['requirement_id']=='REQ1')
        self.assertEqual(hero['owner'], 'user')

    def test_primary_video_only_cannot_replace_adopted_manuscript(self):
        state, f, review = self.build(novel=True, owner='user', source='video')
        with self.assertRaisesRegex(ValueError, 'REMAKE_ADOPTED_SCRIPT_MISMATCH'):
            self.freeze(state, f, review)

    def test_explicit_novel_profile_rejects_system_hero(self):
        state, f, review = self.build(novel=True, owner='system')
        with self.assertRaisesRegex(ValueError, 'ASSET_PLAN_CHECK_FAILED|IMAGE_OWNER_MISMATCH'):
            self.freeze(state, f, review)


class ProductionHandoffConsumer(unittest.TestCase):
    """The image files, reviews and prompt report are SYNTHETIC test fixtures."""
    def setUp(self):
        self.base = existing.TestController('test_production_gate_with_bound_synthetic_media_and_three_reviews')
        self.base.setUp()
        self.addCleanup(self.base.tearDown)
        self.c = existing.c
        self.root = self.base.root

    def ref(self, path):
        return {'path':str(Path(path).resolve()), 'sha256':self.c.digest(path)}

    def put(self, name, value):
        path=self.root/name
        path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf8')
        return self.ref(path)

    def prepare(self, novel=False, asset_name='drama-asset-workflow'):
        # The asset handoff remains a real CLI export; the prompt side is a
        # genuine independently recorded fixed-template delivery for that source.
        prompt_tests = SKILLS / 'drama-prompt-generator' / 'tests'
        sys.path.insert(0, str(prompt_tests))
        from test_native_delivery_consumers import NativeDelivery, w
        import column_contract as cc
        native=NativeDelivery()
        native.setUp(); self.addCleanup(native.tearDown)
        nf=native.f; c,t=self.c,self.base
        w.write(nf.name_file,nf.names);nf.p['sources']['names']=w.ref(nf.name_file,nf.pp.parent)
        nf.b['story_units']=w.normalize_script(nf.raw,nf.names)
        intake_path=w.resolve(nf.p['workflow_intake'],nf.pp.parent)
        intake=w.load(intake_path);intake['goals']=['prompts']
        intake['authorization']['actions']=['analyze','asset_plan','image','prompt']
        w.write(intake_path,intake);nf.p['workflow_intake']=w.ref(intake_path,nf.pp.parent)
        f=asset_fixture.Fixture(self.root/'synthetic-asset',pid=nf.pid)
        f.p['sources']=[{'id':'script','kind':'document',**self.ref(nf.script)}]
        f.p['workflow_intake']=self.ref(intake_path)
        f.p['settings'].pop('workflow_focus',None);f.p['settings']['image_code_schema']='compact/1'
        f.b['segments_frozen']=True
        f.b['segments']=[dict(id='SEG',episode='01',source_ids=['script'],resource_ids=[])]
        f.b['tasks'].append(dict(id='PROMPT',kind='prompt',stage='prompt_inputs',source_ids=['script'],resource_ids=[],depends_on=[],outputs=[],episode='01',segment_id='SEG'))
        for q,entity in zip(f.r['requirements'],('HALL','evidence')):q['entity_id']=entity
        f.r['asset_intake']['scene_occurrences'][0]['entity_id']='HALL'
        character=asset_fixture.Fixture(self.root/'synthetic-character-template',pid=nf.pid,kind='character')
        req=copy.deepcopy(character.r['requirements'][0]);req.update(id='REQ3',entity_id='ines',name='Inés')
        f.r['requirements'].append(req)
        task=copy.deepcopy(character.b['tasks'][0]);task.update(id='TASK3',requirement_ids=['REQ3']);f.b['tasks'].insert(2,task)
        f.media()
        for i,(q,item) in enumerate(zip(f.r['requirements'],f.r['items']),1):
            code,short,rid=(('S1','场景','r2'),('P1','道具','r3'),('C1','Inés','r1'))[i-1];filename=code+'_'+short+'_v01.png'
            (f.root/item['file']['path']).rename(f.root/filename);item['file']=f.ref(filename);item['version']='v01'
            q.update(producer='system',role_tier='other',formal_prompt_code=code,prompt_resource_id=rid,short_name=short,planned_version='v01',planned_extension='.png')
            if i==3:q['adopted_character_name']='Inés'
            if novel:item['novel_direct_review']={'status':'pass','observed':True,'observation':'SYNTHETIC only','author':'synthetic-a','independent_reviewer':'synthetic-b','file_sha256':item['file']['sha256'],'evidence':f.ref('checks.txt')}
        if novel:f.p['settings']['novel_direct_profile']='1'
        f.seal();handoff=f.root/'handoff.json';skill=SKILLS/asset_name
        run=subprocess.run([sys.executable,'-B',str(skill/'scripts/asset_flow.py'),'export-handoff','--project',str(f.pp),'--mode','production','--out',str(handoff)],capture_output=True,text=True,encoding='utf8',env=dict(os.environ,PYTHONUTF8='1',PYTHONIOENCODING='utf-8'))
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)
        self.assertEqual(json.loads(handoff.read_text(encoding='utf8'))['report']['status'],'STRUCTURE_PASS')
        nf.p['sources']['assets']=w.ref(handoff,nf.pp.parent)
        nf.p['sources']['asset_plan']=self.ref(f.pp)
        nf.p['visual_code_scheme']='compact/1'
        nf.r['items'],nf.r['upstream']=w.receive_assets(handoff,nf.pp.parent,nf.pid)
        nf.r['code_design']={}
        # Two real local MP3s satisfy the controller's voice provenance checks.
        ffmpeg=t.require_tool('ffmpeg');ffprobe=t.require_tool('ffprobe')
        for i,route in enumerate(nf.r['voice_routes']):
            audio=nf.sources/('synthetic-voice-'+str(i)+'.mp3')
            subprocess.run([str(ffmpeg),'-v','error','-f','lavfi','-i','sine=frequency='+str(440+i*110)+':duration=0.4','-codec:a','libmp3lame',str(audio)],check=True)
            rid='media_'+route['id'];route.update(state='available',resource_id=rid)
            nf.r['items'].append({'id':rid,'kind':'audio','entity_id':route['entity_id'],'state_id':'normal','code':route['code'],'name':route['entity_id'],'version':'v01','file':w.ref(audio,nf.rp.parent),'selection':'adopted','usage':['episode:01'],'test_fixture':True,'reviews':{},'provenance':{'mode':'audio_only','origin':'import','reason':'SYNTHETIC','evidence':w.ref(nf.evidence,nf.rp.parent)}})
        nf.b['coarse_segments']=[{'id':x['id'],'episode':'01','people':['ines','narrator'] if x['label']=='A' else ['ines']} for x in nf.b['segments']]
        nf.synthetic_auto_contracts=True;nf.save()
        for binding in nf.r['code_design']['bindings']:
            q=next(q for q in f.r['requirements'] if q['prompt_resource_id']==binding['resource_id'])
            binding.update(version='v01',planned_filename=q['formal_prompt_code']+'_'+q['short_name']+'_v01.png')
        for seg in nf.b['segments']:
            for shot in seg['shots']:
                shot['photography']['design_review']={'status':'reviewed','reviewer':'SYNTHETIC','reason':'SYNTHETIC fixture only','subject_sha256':cc.design_subject(shot,{r['id']:r for r in nf.r['items']})}
        a,b=nf.b['segments'];b['continuation']['handoff']['subject_sha256']=w.triad_subject(a['shots'][-1],b['shots'][0],b['shots'][1],nf.p['sources']['observations'])
        nf.synthetic_auto_contracts=False;nf.save();nf.reviews()
        report=w.check(nf.pp,'delivery');self.assertEqual(report['errors'],[],report['errors'])
        html=native.record();report=w.check(nf.pp,'delivery')
        newroot=self.root/'controller-project';newroot.mkdir();(newroot/'work').mkdir();(newroot/'downloads').mkdir()
        state=c.initialize(newroot,{'project_id':nf.pid,'source':self.ref(nf.script),'workflow_intake':self.ref(intake_path),'settings':{'language':'es'}})
        for name,root in (('asset',skill),('prompt',SKILLS/'drama-prompt-generator')):
            manifest=root/'bundle-manifest.json';meta=c.read(manifest);t.formal[asset_name if name=='asset' else 'drama-prompt-generator']=root
            producer='scripts/asset_flow.py' if name=='asset' else 'scripts/prompt_workflow.py'
            c.execute(state,'module',{'name':name,'producer_version':meta['version'],'contract_major':1,'semantic_fingerprint':'a'*64,'producer_file':self.ref(root/producer),'contract_file':self.ref(root/'SKILL.md'),'execution_manifest':self.ref(manifest)})
        asset=self.ref(f.pp);project=self.ref(nf.pp)
        state['freeze']={'mode':'professional','asset_project':asset,'prompt_project':project,'review_evidence':t.ref}
        render=c.execute(state,'project-render',{'prompt_project':project,'prompt_export':self.ref(html),'prompt_state':self.ref(native.state),'renderer_file':self.ref(SKILLS/'drama-prompt-generator/scripts/fixed_export.py')})
        projections=c.execute(state,'project-segments',{'prompt_project':project})['segment_files']
        report_ref=self.put('prompt-report.json',report)
        review=self.put('prompt-review.json',{'project_id':nf.pid,'prompt_project_sha256':project['sha256'],'prompt_subject_sha256':report['subject_sha256'],'prompt_export_sha256':c.digest(html),'scope':['01'],'reviewer':'SYNTHETIC','observation':'SYNTHETIC only','open_issues':[],'evidence':t.ref})
        data={'render_id':render['render_id'],'asset_project':asset,'asset_handoff':self.ref(handoff),'prompt_project':project,'prompt_report':report_ref,'prompt_export':self.ref(html),'segment_files':projections,'review_evidence':review,'ffprobe':self.ref(ffprobe),'ffmpeg':self.ref(ffmpeg)}
        return state,data,handoff

    def test_same_source_cli_production_and_identity_rejections(self):
        c=self.c; state,data,handoff=self.prepare()
        self.assertEqual(c.execute(state,'bind-production',data)['status'],'PRODUCTION_INVENTORY_BOUND_NOT_REVIEWED')
        original=c.read(handoff)
        def wrong_manifest(h):
            target=Path(state['production']['adopted_module_pins']['asset']['execution_manifest']['path']).resolve()
            next(row for row in h['report']['checked_inputs'] if Path(row['path']).resolve()==target)['sha256']='0'*64
        cases=[('missing',lambda h:h.pop('producer'),'PRODUCTION_ASSET_HANDOFF_REQUIRED'),
               ('wrong-skill',lambda h:h['producer'].update(skill='drama-asset-workflow-cast-plan'),'ASSET_PRODUCER_IDENTITY_MISMATCH'),
               ('wrong-profile',lambda h:h['producer'].update(profile='novel-direct/1'),'ASSET_PRODUCER_PROFILE_MISMATCH'),
               ('wrong-version',lambda h:h['producer'].update(version='SYNTHETIC-wrong'),'PRODUCER_VERSION_MISMATCH'),
               ('wrong-adapter',lambda h:h['report'].update(adapter_sha256='0'*64),'ASSET_PROFESSIONAL_GATE_REQUIRED'),
               ('missing-inputs',lambda h:h['report'].update(checked_inputs=[]),'ASSET_REPORT_INPUTS_MISMATCH'),
               ('wrong-manifest',wrong_manifest,'ASSET_REPORT_INPUTS_MISMATCH'),
               ('changed-resources',lambda h:h['resources']['items'][0].update(selection='candidate'),'ASSET_HANDOFF_CONTENT_MISMATCH'),
               ('trial',lambda h:h.update(mode='trial'),'PRODUCTION_ASSET_HANDOFF_REQUIRED')]
        for name,mutate,expected in cases:
            with self.subTest(name=name):
                modified=copy.deepcopy(original); mutate(modified)
                path=handoff.with_name('bad-'+name+'.json'); path.write_text(json.dumps(modified,ensure_ascii=False),encoding='utf8')
                candidate=copy.deepcopy(state['production']); candidate['asset_handoff']=self.ref(path)
                with self.assertRaisesRegex(ValueError,expected): c.production_inventory(state,candidate)

    def test_selected_novel_profile_requires_matching_cli_producer_profile(self):
        c=self.c; state,data,handoff=self.prepare(novel=True)
        self.assertEqual(c.read(handoff)['producer']['profile'],'novel-direct/1')
        self.assertEqual(c.execute(state,'bind-production',data)['status'],'PRODUCTION_INVENTORY_BOUND_NOT_REVIEWED')
        modified=c.read(handoff); modified['producer'].pop('profile')
        path=handoff.with_name('bad-missing-profile.json');path.write_text(json.dumps(modified,ensure_ascii=False),encoding='utf8')
        candidate=copy.deepcopy(state['production']);candidate['asset_handoff']=self.ref(path)
        with self.assertRaisesRegex(ValueError,'ASSET_PRODUCER_PROFILE_MISMATCH'):c.production_inventory(state,candidate)

    def test_cast_plan_other_assets_bind_with_cast_producer(self):
        c=self.c; state,data,handoff=self.prepare(asset_name='drama-asset-workflow-cast-plan')
        self.assertEqual(c.read(handoff)['producer']['skill'],'drama-asset-workflow-cast-plan')
        self.assertEqual(c.execute(state,'bind-production',data)['status'],'PRODUCTION_INVENTORY_BOUND_NOT_REVIEWED')


class ProfessionalAndMapConsumer(unittest.TestCase):
    def setUp(self):
        self.base = existing.TestController('test_professional_planning_freeze_preserves_codes_without_images')
        self.base.setUp()
        self.addCleanup(self.base.tearDown)
        self.c = existing.c

    def prepare(self, kind='script', novel=False, owner='system'):
        t, c = self.base, self.c
        t.d['workflow_intake'] = existing.synthetic_intake(t.root,'fixture',t.ref,source_kind=kind)
        t.s['workflow_intake'] = t.d['workflow_intake']; t.s['freeze'] = None
        data=t.professional_fixture()
        ap=c.read(data['asset_project']['path']); ar=c.read(ap['resources']['path'])
        ar['requirements'][0]['producer']=owner
        Path(ap['resources']['path']).write_text(json.dumps(ar,ensure_ascii=False),encoding='utf8')
        ap['resources']['sha256']=c.digest(ap['resources']['path'])
        if not novel: ap['settings'].pop('novel_direct_profile',None)
        Path(data['asset_project']['path']).write_text(json.dumps(ap,ensure_ascii=False),encoding='utf8')
        data['asset_project']['sha256']=c.digest(data['asset_project']['path'])
        pp=c.read(data['prompt_project']['path']); pp['sources']['asset_plan']=data['asset_project']
        if kind!='novel':
            pp.pop('novel_source'); pp['sources'].pop('novel'); pp['sources'].pop('novel_map')
        Path(data['prompt_project']['path']).write_text(json.dumps(pp,ensure_ascii=False),encoding='utf8')
        data['prompt_project']['sha256']=c.digest(data['prompt_project']['path'])
        return data,ap,ar,pp

    def bind_asset(self,name):
        root=SKILLS/name; self.base.formal[name]=root
        manifest=root/'bundle-manifest.json'; meta=self.c.read(manifest)
        ref=lambda path:{'path':str(path),'sha256':self.c.digest(path)}
        self.c.execute(self.base.s,'module',{'name':'asset','producer_version':meta['version'],
            'contract_major':1,'semantic_fingerprint':'a'*64,'producer_file':ref(root/'scripts/asset_flow.py'),
            'contract_file':ref(root/'scripts/asset_plan.py'),'execution_manifest':ref(manifest)})

    def test_script_professional_freeze_and_map_accept_system_hero(self):
        data,ap,ar,pp=self.prepare()
        self.bind_asset('drama-asset-workflow')
        out=self.c.execute(self.base.s,'freeze',data)
        self.assertEqual(out['image_targets'][0]['owner'],'system')
        result=self.c.inspect_professional_map(self.base.s,{'asset_project':data['asset_project'],
                                                          'prompt_resources':pp['resources']})
        self.assertEqual((result['status'],len(result['links'])),('NEEDS_SPECIALIST_REVIEW',1))

    def test_non_novel_system_principal_requires_asset_module_pin(self):
        data,ap,ar,pp=self.prepare()
        with self.assertRaisesRegex(ValueError,'ASSET_MAIN_PROFILE_PIN_REQUIRED'):
            self.c.execute(self.base.s,'freeze',data)

    def test_cast_plan_pin_cannot_be_treated_as_main(self):
        data,ap,ar,pp=self.prepare()
        self.bind_asset('drama-asset-workflow-cast-plan')
        with self.assertRaisesRegex(ValueError,'IMAGE_OWNER_MISMATCH'):
            self.c.execute(self.base.s,'freeze',data)

    def test_non_novel_user_principal_needs_no_new_module_pin(self):
        data,ap,ar,pp=self.prepare(owner='user')
        self.assertEqual(self.c.execute(self.base.s,'freeze',data)['image_targets'][0]['owner'],'user')

    def test_true_novel_cannot_drop_profile(self):
        data,ap,ar,pp=self.prepare(kind='novel',novel=False,owner='user')
        with self.assertRaisesRegex(ValueError,'NOVEL_DIRECT_PROFILE_REQUIRED'):
            self.c.execute(self.base.s,'freeze',data)

    def test_true_novel_profile_keeps_user_hero_in_professional_freeze(self):
        data,ap,ar,pp=self.prepare(kind='novel',novel=True,owner='user')
        self.assertEqual(self.c.execute(self.base.s,'freeze',data)['image_targets'][0]['owner'],'user')

    def test_true_novel_profile_rejects_system_hero_in_map(self):
        data,ap,ar,pp=self.prepare(kind='novel',novel=True,owner='system')
        with self.assertRaisesRegex(ValueError,'USER_IMAGE_OWNER_REQUIRED'):
            self.c.inspect_professional_map(self.base.s,{'asset_project':data['asset_project'],
                                                       'prompt_resources':pp['resources']})

    def test_map_rejects_unknown_owner(self):
        data,ap,ar,pp=self.prepare(kind='script',owner='unknown')
        with self.assertRaisesRegex(ValueError,'REQUIREMENT_OWNER_REQUIRED'):
            self.c.inspect_professional_map(self.base.s,{'asset_project':data['asset_project'],
                                                       'prompt_resources':pp['resources']})


if __name__ == '__main__':
    unittest.main(verbosity=2)
