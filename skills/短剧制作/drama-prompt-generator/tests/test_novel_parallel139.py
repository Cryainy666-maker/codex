"""Synthetic isolated task tests; never claim creative or media approval."""
import contextlib, copy, io, json, os, re, shutil, tempfile, unittest, wave
from pathlib import Path
import hashlib
import workflow_contract as wc
import column_contract as cc
from test_first_draft import inputs
from test_workflow import png
import prompt_workflow as w
import first_draft as d
import fixed_export as fx
import novel_parallel as n
from synthetic_intake import make as synthetic_intake
from workflow_contract import appearance_template, code_template

class NovelParallel(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name); self.addCleanup(self.tmp.cleanup)
        p,r,b,names,plan=inputs()
        p,r,b,names,plan=json.loads(json.dumps([p,r,b,names,plan],ensure_ascii=False).replace('Image1004','C1').replace('Scene2007','S1').replace('Prop3008','P1'))
        names['a']['name_zh']='安娜'; names['b']['name_zh']='贝托'
        self.prototype=(p,r,b,names,plan)
        script={'episodes':[]}
        for ep in (1,2):
            script['episodes'].append({'episode':ep,'title_es':'La puerta','title_zh':'门','scenes':[{'heading_es':'INT. HABITACIÓN','heading_zh':'内景 房间','beats':[{'type':'dialogue','speaker':'a','es':'Sí. Estoy aquí.','zh':'是的，我在这里。'},{'type':'action','es':'La pantalla dice: Confirmo, Ana.','zh':'屏幕显示：确认，安娜。'}]}]})
        self.script=self.root/'script.json'; w.write(self.script,script)
        self.novel=self.root/'novel.txt'; self.novel.write_text('Synthetic chapter one and chapter two.',encoding='utf8')
        self.names=self.root/'names.json'; w.write(self.names,names)
        self.decision=self.root/'decision.txt'; self.decision.write_text('synthetic only',encoding='utf8')
        items=[]
        if os.environ.get('SYNTHETIC_PROMPT_AUDIO')=='1':
            audio=self.root/'SYNTHETIC-voice.wav'
            with wave.open(str(audio),'wb') as sample:
                sample.setnchannels(1); sample.setsampwidth(2); sample.setframerate(8000); sample.writeframes(b'\0\0'*16000)
            evidence=w.ref(self.decision,self.root)
            items=[{'id':'synthetic-audio-a','entity_id':'a','state_id':'normal','kind':'audio','code':'Audio1001',
                'name':'Ana','version':'synthetic-v1','file':w.ref(audio,self.root),'selection':'adopted','usage':['episode:01','episode:02'],
                'duration_seconds':2,'test_fixture':True,'reviews':{k:{'status':'pass','reviewer':'SYNTHETIC',
                'scope':'Synthetic silent WAV bytes, not a real listening or voice acceptance','subject_sha256':w.digest(audio),'evidence':evidence}
                for k in ('technical','auditory')}}]
        self.assets=self.root/'assets.json'; w.write(self.assets,{'protocol':'prompt-assets/1','project_id':'synthetic-new-play','items':items})
        self.map=self.root/'map.json'; w.write(self.map,{'protocol':n.NOVEL,'novel_sha256':w.digest(self.novel),'script_sha256':w.digest(self.script),'scope':'episodes 1-2','version':'synthetic','basis':'test fixture','entries':[{'source_locations':['synthetic chapter'], 'beat_pointers':[f'/episodes/{i}/scenes/0/beats/{j}' for i in range(2) for j in range(2)],'decision':'retain','reason':'synthetic only','downstream_impact':'test only'}]})
        class Args: pass
        args=Args(); args.novel=self.novel; args.script=self.script; args.source_map=self.map; args.project_id='synthetic-new-play'; args.names=self.names; args.assets=self.assets; args.decision=self.decision; args.episode=None; args.production_language='es'; args.out=self.root/'canonical'
        intake = synthetic_intake(self.novel, args.project_id, 'es', kind='novel')
        output=io.StringIO()
        with contextlib.redirect_stdout(output):
            code=w.main(['novel-init', '--speech-output', 'generated/1','--novel',str(args.novel),'--script',str(args.script),'--source-map',str(args.source_map),'--project-id',args.project_id,'--names',str(args.names),'--assets',str(args.assets),'--decision',str(args.decision),'--out',str(args.out),'--production-language','es','--workflow-intake',str(intake)])
        assert code==0, output.getvalue()
        self.cp=args.out/'project.json'
        pp, project, rp, resources, bp, batch = w.read_task(self.cp)
        # Historical parallel plan: preserve adopted shots and original speech capacity.
        # This multi-sentence single-window fixture is v2; v3 strictness has separate tests.
        self.assertTrue(w.prompt_presentation.narration_onsets(project))
        project.pop('narration_cue_contract')
        self.assertEqual(project.pop('distinct_shot_contract'), 'visible-cut/1')
        self.assertEqual(project['config'].pop('shot_design_contract'), 'ten-column/1')
        project.pop('speech_presentation_contract', None)
        project['config']['presentation_version'] = 2
        project['config'].pop('timing_profile', None)
        project['config'].pop('visual_rhythm_profile', None)
        project['config'].update(shot_min=1.2, shot_max=3)
        w.save_task(pp, project, rp, resources, bp, batch)
    def test_novel_init_waits_for_choice_and_retries_same_target(self):
        from types import SimpleNamespace
        out = self.root/'new-novel'
        args = ['novel-init', '--novel',str(self.novel),'--script',str(self.script),
                '--source-map',str(self.map),'--project-id','synthetic-new-play','--names',str(self.names),
                '--assets',str(self.assets),'--decision',str(self.decision),'--out',str(out),
                '--production-language','es','--workflow-intake',str(self.root/'synthetic_intake.json')]
        question = io.StringIO()
        with contextlib.redirect_stdout(question):
            self.assertEqual(w.main(args), 1)
        report = json.loads(question.getvalue())
        self.assertEqual(report['status'], 'SPEECH_OUTPUT_CHOICE_REQUIRED')
        self.assertEqual(report, n.novel_init(w, SimpleNamespace(out=out)))
        self.assertFalse(out.exists())
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = w.main([*args, '--speech-output', wc.DIALOGUE_ONLY])
        self.assertEqual(code, 0, output.getvalue())
        self.assertEqual(w.load(out/'project.json')['config']['speech_output'], wc.DIALOGUE_ONLY)
        self.assertEqual(w.load(out/'project.json')['config']['shot_design_contract'], 'ten-column/1')
        self.assertEqual(w.load(self.cp)['config']['speech_output'], wc.GENERATED_SPEECH)

    def test_novel_init_gate_refuses_before_creating_task(self):
        source_intake = self.root/'synthetic_intake.json'
        baseline = w.load(source_intake)
        for issue in ('paywall','language','goal','authorization','source','adapt'):
            data = copy.deepcopy(baseline)
            if issue == 'paywall': data['paywall']['status'] = 'pending'
            elif issue == 'language': data['localization']['production_language'] = 'fr'
            elif issue == 'goal': data['goals'] = ['post']
            elif issue == 'authorization': data['authorization']['actions'] = []
            elif issue == 'adapt': data['localization']['mode'] = 'adapt'
            else: data['sources'][0]['sha256'] = '0' * 64
            path = self.root / ('bad-' + issue + '.json'); w.write(path, data)
            out = self.root / ('refused-' + issue)
            args = ['novel-init', '--speech-output', 'generated/1','--novel',str(self.novel),'--script',str(self.script),
              '--source-map',str(self.map),'--project-id','synthetic-new-play','--names',str(self.names),
              '--assets',str(self.assets),'--decision',str(self.decision),'--out',str(out),
              '--production-language','es','--workflow-intake',str(path)]
            output=io.StringIO()
            with contextlib.redirect_stdout(output): code=w.main(args)
            self.assertEqual(code, 1, output.getvalue()); self.assertFalse(out.exists())
            if issue == 'adapt': self.assertIn('INTAKE_NOVEL_ADAPT_REQUIRES_ADOPTED_SCRIPT_INIT', output.getvalue())

    def test_worker_and_merge_refuse_unconfirmed_card(self):
        pp, project, rp, resources, bp, batch = w.read_task(self.cp)
        intake = w.resolve(project['workflow_intake'], pp.parent)
        data = w.load(intake); data['paywall']['status'] = 'pending'; w.write(intake, data)
        project['workflow_intake'] = w.ref(intake, pp.parent); w.save_task(pp,project,rp,resources,bp,batch)
        worker = self.root/'denied-worker'; merged = self.root/'denied-merge.json'
        with self.assertRaisesRegex(ValueError, 'PAYWALL_'):
            n.worker_init(w, pp, worker, ['01'])
        self.assertFalse(worker.exists())
        with self.assertRaisesRegex(ValueError, 'PAYWALL_'):
            n.assemble(w, pp, [], self.root/'not-used.json', merged, yes=True)
        self.assertFalse(merged.exists())

    def test_novel_init_checks_output_scope_before_creating_directory(self):
        data = w.load(self.root/'synthetic_intake.json')
        scope = {'description':'SYNTHETIC repartition', 'source_episodes':['01'], 'production_episodes':['02']}
        data['scope'] = scope; data['paywall']['scan']['scope'] = scope
        data['paywall'].update(last_free_episode='02', first_paid_episode='03',
            source_boundary={'last_free_episode':'01', 'first_paid_episode':'02'},
            mapping=[{'source_position':'SYNTHETIC source 01', 'production_episode':'02',
                      'event':'SYNTHETIC adapted boundary', 'evidence':data['paywall']['scan']['evidence']}])
        intake = self.root/'repartition-intake.json'; w.write(intake,data)
        def call(episode, out):
            output=io.StringIO()
            with contextlib.redirect_stdout(output):
                code=w.main(['novel-init', '--speech-output', 'generated/1','--novel',str(self.novel),'--script',str(self.script),
                    '--source-map',str(self.map),'--project-id','synthetic-new-play','--names',str(self.names),
                    '--assets',str(self.assets),'--decision',str(self.decision),'--out',str(out),
                    '--episode',episode,'--production-language','es','--workflow-intake',str(intake)])
            return code, json.loads(output.getvalue())
        rejected=self.root/'repartition-source-episode'
        code, result = call('01',rejected)
        self.assertEqual(code,1); self.assertIn('INTAKE_TARGET_EPISODES_OUTSIDE_PRODUCTION',str(result))
        self.assertFalse(rejected.exists())
        accepted=self.root/'repartition-production-episode'
        code, result = call('2',accepted)
        self.assertEqual(code,0,result)
        self.assertEqual(w.read_task(accepted/'project.json')[1]['target_episodes'],['02'])

    def test_novel_drift_fails_check(self):
        self.novel.write_text('changed novel',encoding='utf8')
        report=w.check(self.cp,'plan')
        self.assertTrue(any('NOVEL_SOURCE_CHANGED' in str(x) for x in report['errors']),report)
    def test_map_missing_beat_is_rejected(self):
        data=w.load(self.map); data['entries'][0]['beat_pointers'].pop(); w.write(self.map,data)
        with self.assertRaisesRegex(ValueError,'NOVEL_MAP_BEAT_COVERAGE_MISSING'): n.novel_validate(w,self.novel,self.script,self.map)
    def test_compact_image_copy_keeps_code_and_actual_format(self):
        cp,p,rp,r,bp,b=w.read_task(self.cp)
        r['pending_images']=[dict(id='room',entity_id='room',state_id='night',kind='scene',code='S1',name='客厅夜景',version='v01',selection='pending',file=None,usage=[])]
        w.save_task(cp,p,rp,r,bp,b)
        original=self.root/'客户文件.jpg'; original.write_bytes(png((20,40,60)))
        preview=w.add_asset(self.cp,'scene','room','night','客厅夜景',original,'v01')
        self.assertFalse((cp.parent/preview['file']['path']).exists())
        added=w.add_asset(self.cp,'scene','room','night','客厅夜景',original,'v01',write_changes=True)
        self.assertEqual((added['code'],Path(added['file']['path']).name),('S1','S1_客厅夜景_v01.png'))
        self.assertTrue(original.exists()); self.assertEqual(original.read_bytes(),(cp.parent/added['file']['path']).read_bytes())
        other=self.root/'另一个文件.png'; other.write_bytes(png((40,60,80)))
        updated=w.add_asset(self.cp,'scene','room','night','客厅夜景',other,'v02',write_changes=True)
        self.assertEqual((updated['code'],Path(updated['file']['path']).name),('S1','S1_客厅夜景_v02.png'))
        _,_,_,r,_,_=w.read_task(self.cp); self.assertEqual(r['items'][0]['previous_versions'][0]['version'],'v01')
        invalid=self.root/'伪图片.png'; invalid.write_text('not an image',encoding='utf8')
        with self.assertRaises(ValueError): w.add_asset(self.cp,'scene','room','night','客厅夜景',invalid,'v03',write_changes=True)
    def test_compact_all_kinds_legacy_and_token_boundaries(self):
        from workflow_contract import visual_kinds
        import reference_text
        from image_naming import planned_filename
        self.assertEqual([w._visual_code(k,{'items':[]}, {'visual_code_scheme':'compact/1'}) for k in ('character','scene','prop','animal')],['C1','S1','P1','A1'])
        self.assertEqual(w._visual_code('character',{'items':[]},{}),'Image1001')
        self.assertEqual(reference_text.authored_resource_codes('C1握住P1，S1夜景，A1转身，Audio1001；EP01和XC1保持原样'),['C1','P1','S1','A1','Audio1001'])
        valid={'kind':'character','formal_prompt_code':'C1','short_name':'Inés夜装','adopted_character_name':'Inés','planned_version':'v01','planned_extension':'.png'}
        self.assertEqual(planned_filename(valid),'C1_Inés夜装_v01.png')
        with self.assertRaises(ValueError): planned_filename(dict(valid,short_name='伊内斯夜装'))
        with self.assertRaises(ValueError): planned_filename(dict(valid,short_name='InésNight'))
        self.assertEqual(planned_filename(dict(valid,short_name='Inés常服（冬）')),'C1_Inés常服（冬）_v01.png')
        scene=dict(valid,kind='scene',formal_prompt_code='S1',short_name='客厅（白天）')
        self.assertEqual(planned_filename(scene),'S1_客厅（白天）_v01.png')
        with self.assertRaises(ValueError): planned_filename(dict(scene,short_name='123'))
        with self.assertRaises(ValueError): visual_kinds({'visual_code_scheme':'unknown'})
    def test_english_adopted_name_used_for_image_filename(self):
        from workflow_contract import code_template
        names={'a':{'name':'安娜','name_en':'Ana'}}; file=self.root/'english-names.json'; w.write(file,names)
        project={'production_language':'en','visual_code_scheme':'compact/1','sources':{'names':w.ref(file,self.root)}}
        row={'id':'a-image','entity_id':'a','state_id':'source','kind':'character','code':'C1','name':'Ana常服','version':'v01','selection':'pending','file':None}
        bindings=code_template(project,{'items':[],'pending_images':[row]},self.root)['bindings']
        self.assertEqual(bindings[0]['planned_filename'],'C1_Ana常服_v01.png')
        row['name']='安娜常服'
        with self.assertRaises(ValueError): code_template(project,{'items':[],'pending_images':[row]},self.root)
    def test_compact_allocator_never_reuses_gaps_or_retired_codes(self):
        from workflow_contract import code_template, next_visual_code
        project={'visual_code_scheme':'compact/1','sources':{'names':w.ref(self.names,self.root)}}
        row=lambda rid,code,selection='adopted':{'id':rid,'entity_id':rid,'state_id':'source','kind':'scene','code':code,'name':'房间','version':'v01','selection':selection,'file':None,'usage':[]}
        resources={'items':[row('one','S1'),row('three','S3')],'pending_images':[],'code_design':{'bindings':[],'retired_codes':[]}}
        self.assertEqual(w._visual_code('scene',resources,project),'S4')
        self.assertEqual(next_visual_code(project,resources,'scene'),'S4')
        resources['pending_images']=[row('four','S4')];self.assertEqual(w._visual_code('scene',resources,project),'S5')
        resources['pending_images']=[row('duplicate','S1')]
        with self.assertRaisesRegex(ValueError,'invalid pending image'): w._visual_code('scene',resources,project)
        resources['pending_images']=[]
        resources['items'].append(row('old','S8','retained'));self.assertEqual(w._visual_code('scene',resources,project),'S9')
        resources['code_design']['retired_codes']=['S11'];self.assertEqual(w._visual_code('scene',resources,project),'S12')
        resources['code_design']['bindings']=[{'resource_id':'gone','code':'S15'}]
        resources['pending_images']=[row('new',None)]
        plan=code_template(project,resources,self.root)
        self.assertEqual(next(x['code'] for x in plan['bindings'] if x['resource_id']=='new'),'S16')
        self.assertEqual(plan['retired_codes'],['S11','S15'])
        resources['code_design']=plan;resources['pending_images']=[row('different','S15')]
        with self.assertRaisesRegex(ValueError,'RETIRED_CODE_REUSED'): code_template(project,resources,self.root)
        legacy={'items':[row('one','Scene2001'),row('three','Scene2003')],'pending_images':[]}
        self.assertEqual(w._visual_code('scene',legacy,{}),'Scene2002')
    def make_workers(self):
        # The actual constructor independently builds each worker from a separate plan.
        cp,p,rp,r,bp,b=w.read_task(self.cp)
        proto_p,proto_r,proto_b,names,proto_plan=self.prototype
        # Synthetic identities only, no image file or model generation.
        r['pending_images']=[dict(item,name={'actor':'Ana','room':'房间','phone':'手机'}[item['id']],state_id='source',version='v01',selection='pending',file=None,usage=[]) for item in proto_r['items']]
        if r['items']:
            route=next(v for v in r['voice_routes'] if v['entity_id']=='a')
            route.update(modes=['dialogue','vo','os','offscreen'],description='本人自然中音')
            r['voice_routes']=[route]
        else:
            r['voice_routes']=[dict(proto_r['voice_routes'][0],id='voice_a',code='Audio1001',resource_id=None)]
        p['config'].update(language='Español internacional',setting='test',shot_min=1.2,shot_max=3,segment_max=30)
        b['coarse_segments']=[{'id':'EP01_A','episode':'01','people':['a','b']},{'id':'EP02_A','episode':'02','people':['a','b']}]
        b['appearances']=appearance_template(p,b); b['appearances'].update(status='reviewed',coverage='full_adopted_script',reviewer='synthetic',basis='synthetic complete')
        for row in b['appearances']['entities']: row['basis']='synthetic source'
        r['code_design']=code_template(p,r,cp.parent); r['code_design'].update(status='reviewed',reviewer='synthetic',basis='synthetic code mapping')
        w.save_task(cp,p,rp,r,bp,b)
        workers=[]
        for ep in ('01','02'):
            worker=self.root/('worker'+ep)
            output=io.StringIO()
            with contextlib.redirect_stdout(output): code=w.main(['worker-init','--project',str(self.cp),'--out',str(worker),'--episode',ep])
            self.assertEqual(code,0,output.getvalue())
            wp,pr,rp,res,bp,batch=w.read_task(worker/'project.json')
            batch['appearances']=appearance_template(pr,batch); batch['appearances'].update(status='reviewed',coverage='full_adopted_script',reviewer='synthetic',basis='synthetic scoped independent review')
            for row in batch['appearances']['entities']: row['basis']='synthetic full source inventory'
            w.save_task(wp,pr,rp,res,bp,batch)
            template=copy.deepcopy(proto_plan); scene=template['scenes'][0]; scene['episode']=ep
            ids=[u['id'] for u in batch['story_units'] if u['episode']==ep]
            scene['source_ids']=ids
            for old,new in zip(('u1','u2'),ids):
                for event in scene['events']:
                    event['unit_ids']=[new if x==old else x for x in event['unit_ids']]
                    for shot in event['shots']:
                        if 'action_ids' in shot: shot['action_ids']=[new if x==old else x for x in shot['action_ids']]
                        for sp in shot.get('speech',[]):
                            if sp['unit_id']==old: sp.update(unit_id=new,voice_id='voice_a')
                        for span in shot.get('source_literal_spans',[]):
                            if span['unit_id']==old: span['unit_id']=new
            template['input_sha256']=d.input_subject(pr,res,batch,names,construction_contract=template['construction_contract'])
            plan_file=worker/'work'/'plan.json'; w.write(plan_file,template)
            candidate_file=worker/'work'/'candidate.json'
            d.run(w,wp,plan_file,candidate_file)
            candidate=w.load(candidate_file)
            facts=[]
            for seg in candidate['segments']:
                for i,shot in enumerate(seg['shots']):
                    key=w.shot_key(seg,i); shot['source_fact_id']='fact-'+key
                    facts.append({'id':'fact-'+key,'target':key,'status':'reviewed','reviewer':'synthetic only','basis':'synthetic plan','basis_type':'adopted_design','evidence':w.ref(self.decision,worker/'work')})
            f=worker/'work'/'facts.json'; w.write(f,{'protocol':'prompt-source-facts/1','project_id':pr['project_id'],'items':facts})
            pr['sources']['observations']=w.ref(f,wp.parent)
            w.save_task(wp,pr,rp,res,bp,candidate); workers.append(wp)
        return workers
    def boundary(self,workers):
        path=self.root/'boundary.json'; n.boundary_template(w,self.cp,workers,path)
        data=w.load(path)
        for row in data['boundaries']: row.update(status='reviewed',reviewer='synthetic fixture',observation='synthetic actual end and start',decision='test only')
        w.write(path,data); return path
    def test_real_two_composers_merge(self):
        workers=self.make_workers(); review=self.boundary(workers)
        result=n.assemble(w,self.cp,workers,review,self.root/'preview.json')
        self.assertEqual(result['status'],'MERGE_STRUCTURE_ONLY_NOT_REVIEWED')
        result=n.assemble(w,self.cp,workers,review,self.root/'committed.json',True)
        self.assertEqual(result['status'],'MERGE_SAVED_NOT_REVIEWED')
        _,p,_,r,_,b=w.read_task(self.cp)
        self.assertEqual([s['episode'] for s in b['segments']],['01','02'])
        ids=[{sh['photography']['unit_id'] for sh in seg['shots']} for seg in b['segments']]
        self.assertFalse(ids[0] & ids[1])
        self.assertEqual(len(w.load(w.resolve(p['sources']['observations'],self.cp.parent))['items']),4)
        compiled=w.compile_export(self.cp)
        self.assertEqual(list(compiled),['00_提示词.html'])
        self.assertIn('EP01_A',compiled['00_提示词.html']['text'])
        self.assertIn('EP02_A',compiled['00_提示词.html']['text'])
        html=compiled['00_提示词.html']['text']; self.assertIsNone(re.search(r'(?:Image|Scene|Prop)[0-9]+',html))
        self.assertIn('C1',html); self.assertIn('S1',html); self.assertIn('P1',html); self.assertIn('Audio1001',html)
        parser=fx._HTML(); parser.feed(html)
        self.assertTrue(parser.copy_ids)
        for copy_id in parser.copy_ids:
            text=parser.pre[copy_id]; self.assertIsNone(re.search(r'(?:Image|Scene|Prop)[0-9]+',text))
        self.assertTrue(w.check(self.cp,'delivery')['errors'])
    def test_missing_overlap_boundary_and_source_conflict(self):
        workers=self.make_workers(); review=self.boundary(workers)
        with self.assertRaisesRegex(ValueError,'COVERAGE_OR_OVERLAP'):
            n.assemble(w,self.cp,workers[:1],review,self.root/'missing.json')
        third=self.root/'worker-overlap'; shutil.copytree(workers[0].parent,third)
        with self.assertRaisesRegex(ValueError,'COVERAGE_OR_OVERLAP'):
            n.assemble(w,self.cp,workers+[third/'project.json'],review,self.root/'overlap.json')
        wp,p,rp,r,bp,b=w.read_task(workers[1]); other=self.root/'other-decision.txt'; other.write_text('different source',encoding='utf8'); p['sources']['decision']=w.ref(other,wp.parent); w.save_task(wp,p,rp,r,bp,b)
        with self.assertRaisesRegex(ValueError,'COMMON_SOURCE_CONFIG_OR_RESOURCES_CONFLICT'):
            n.assemble(w,self.cp,workers,review,self.root/'source-conflict.json')
        wp,p,rp,r,bp,b=w.read_task(workers[1]); p['sources']['decision']=w.ref(self.decision,wp.parent); w.save_task(wp,p,rp,r,bp,b)
        data=w.load(review); data['boundaries'][0]['subject_sha256']='0'*64; w.write(review,data)
        with self.assertRaisesRegex(ValueError,'BOUNDARY_REVIEW_STALE'): n.assemble(w,self.cp,workers,review,self.root/'stale.json')
        wp0,_,_,_,_,batch0=w.read_task(workers[0]); wp,p,rp,r,bp,b=w.read_task(workers[1]); previous=b['segments'][0]['shots'][0]['photography']['unit_id']; b['segments'][0]['shots'][0]['photography']['unit_id']=batch0['segments'][0]['shots'][0]['photography']['unit_id']; w.save_task(wp,p,rp,r,bp,b)
        with self.assertRaisesRegex(ValueError,'MERGE_PHOTOGRAPHY_ID_CONFLICT'): n.assemble(w,self.cp,workers,review,self.root/'photo-conflict.json')
        wp,p,rp,r,bp,b=w.read_task(workers[1]); b['segments'][0]['shots'][0]['photography']['unit_id']=previous; w.save_task(wp,p,rp,r,bp,b)
        wp,p,rp,r,bp,b=w.read_task(workers[1]); r['voice_routes'][0]['code']='Audio9999'; w.save_task(wp,p,rp,r,bp,b)
        with self.assertRaisesRegex(ValueError,'COMMON_SOURCE_CONFIG_OR_RESOURCES_CONFLICT'): n.assemble(w,self.cp,workers,review,self.root/'conflict.json')

def write(path,value):
 path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf8');return {'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
class ExistingAssetConsumer(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.d=Path(self.tmp.name)
  script=write(self.d/'script.json',{'text':'SYNTHETIC'});self.script=script
  self.record={'protocol':'workflow-intake/1','project_id':'fixture','source_kind':'existing','sources':[dict(script,role='primary')], 'scope':{'description':'SYNTHETIC','production_episodes':['01']},'goals':['prompts','assets'],'authorization':{'actions':['prompt','asset_plan'],'evidence':script},'localization':{'mode':'preserve','production_language':'es','decision':script,'target_readers':['synthetic'],'setting':{'country':'synthetic','period':'synthetic'}},'paywall':{'status':'not_applicable','basis':'user','decision':script}}
  self.req={'id':'REQ1','prompt_resource_id':'P1','entity_id':'actor','state_id':'base','formal_prompt_code':'C1','kind':'character','role_tier':'lead','producer':'system','disposition':'reuse','episodes':['01'],'short_name':'Actor','planned_version':'v01','planned_extension':'.png'}
  self.resources={'items':[{'id':'P1','entity_id':'actor','state_id':'base','code':'C1','kind':'character','name':'Actor','short_name':'Actor','version':'v01','planned_extension':'.png'}]}
  self.plan={'protocol':'drama-flow/1','project_id':'fixture','settings':{'image_code_schema':'compact/1'},'sources':[dict(script,kind='document')], 'resources':write(self.d/'asset_resources.json',{'protocol':'drama-flow/1','project_id':'fixture','requirements':[self.req]})}
  self.project={'project_id':'fixture','_path':str(self.d/'project.json'),'visual_code_scheme':'compact/1','target_episodes':['01'],'sources':{'script':script}}
 def seal(self):
  self.project['workflow_intake']=write(self.d/'intake.json',self.record)
  self.project['sources']['asset_plan']=write(self.d/'asset_project.json',self.plan)
 def check(self):self.seal();return wc.controller_image_requirements(self.project,self.resources)
 def test_existing_same_source_and_scope_pass(self):self.assertEqual(self.check()['P1']['id'],'REQ1')
 def test_wrong_plan_project_rejected(self):
  self.plan['project_id']='different'
  with self.assertRaisesRegex(ValueError,'CONTROLLER_ASSET_PLAN_IDENTITY_INVALID'):self.check()
 def test_wrong_plan_source_rejected(self):
  self.plan['sources'][0]['sha256']='0'*64
  with self.assertRaisesRegex(ValueError,'CONTROLLER_ASSET_PLAN_SCRIPT_MISMATCH'):self.check()
 def test_stale_resources_rejected(self):
  self.plan['resources']['sha256']='0'*64
  with self.assertRaisesRegex(ValueError,'CONTROLLER_ASSET_PLAN_RESOURCES_CHANGED'):self.check()
 def test_wrong_scope_rejected(self):
  self.project['target_episodes']=['02']
  with self.assertRaisesRegex(ValueError,'CONTROLLER_ASSET_PLAN_SCOPE_MISMATCH'):self.check()
 def test_video_goal_does_not_use_existing_branch(self):
  self.record['goals']=['prompts','video']
  with self.assertRaisesRegex(ValueError,'CONTROLLER_ASSET_PLAN_REFERENCE_INVALID'):self.check()
 def test_no_asset_authorization_rejected(self):
  self.record['authorization']['actions']=['prompt']
  with self.assertRaisesRegex(ValueError,'AUTHORIZATION_ACTION_REQUIRED:asset_plan'):self.check()


class Compatibility158(unittest.TestCase):
    def test_described_environment_and_bound_scene(self):
        env={'kind':'described','label':'飞船走廊','basis':'当前源场景'}
        shot={'environment':env,'resource_ids':[],'context_resource_ids':[]}
        items={'scene-id':{'kind':'scene','code':'S1','selection':'adopted'}}
        self.assertEqual(cc._environment_errors(shot,items),[])
        self.assertEqual(cc.scene_text(shot,items),'飞船走廊')
        for value in ('S1 走廊','Scene2001 走廊'):
            bad=dict(shot,environment=dict(env,label=value))
            self.assertTrue(cc._environment_errors(bad,items))
        self.assertTrue(cc._environment_errors(dict(shot,environment=dict(env,resource_id='scene-id')),items))
        self.assertTrue(cc._environment_errors(dict(shot,environment=dict(env,label='scene-id走廊')),items))
        self.assertTrue(cc._environment_errors(dict(shot,resource_ids=['scene-id']),items))
        self.assertEqual(cc.scene_text(dict(shot,environment={'kind':'scene','resource_id':'scene-id','basis':'source'}),items),'S1')
        self.assertEqual(cc._environment_errors(dict(shot,resource_ids=['scene-id'],environment={'kind':'scene','resource_id':'scene-id','basis':'source'}),items),[])
    def test_preparation_described_and_scene_conflict(self):
        p,r,b,names,plan=inputs()
        scene=plan['scenes'][0]; raw=scene['events'][0]['shots'][0]
        scene['environment']={'kind':'described','label':'飞船走廊','basis':'源场对应'}
        items={x['id']:x for x in r['items']}
        units={x['id']:x for x in b['story_units']}
        view=d.prepare_shot(raw,scene['initial_state'],names,items,scene,project=p,units=units)
        self.assertTrue(view['global_scene'].startswith('飞船走廊｜'))
        self.assertNotIn('room',view['resource_ids'])
        raw['resource_ids'].append('room')
        with self.assertRaisesRegex(ValueError,'COLUMN_DESCRIBED_ENVIRONMENT_SCENE_BINDING'):
            d.prepare_shot(raw,scene['initial_state'],names,items,scene,project=p,units=units)
    def test_preparation_explicit_offscreen_mouth(self):
        p,r,b,names,plan=inputs()
        scene=plan['scenes'][0]; raw=scene['events'][0]['shots'][0]
        b['story_units'][0]['type']='dialogue'
        raw['speech'][0]['dialogue_origin']={'kind':'offscreen','basis':'回忆画面，当下画外'}
        view=d.prepare_shot(raw,scene['initial_state'],names,{x['id']:x for x in r['items']},scene,project=p,units={x['id']:x for x in b['story_units']})
        self.assertEqual(view['source_speech'][0]['dialogue_location'],'offscreen')
        self.assertEqual(view['sound_context']['source_modes'],['dialogue'])
        self.assertEqual(view['sound_context']['effective_modes'],['offscreen'])
        self.assertTrue(view['sound_context']['dialogue_mouth_subjects']['visible_mouths'])
        self.assertIsNone(view['sound_context']['mouth_subjects'])
    def test_dialogue_location_preserves_source_and_validates(self):
        unit={'type':'dialogue','speaker':'a','text':'Hola'}
        sp={'dialogue_origin':{'kind':'offscreen','basis':'回忆画面，当下画外'}}
        self.assertEqual(wc.dialogue_location(unit,sp,['a']),'offscreen')
        self.assertEqual(wc.dialogue_location(unit,{},['a']),'onscreen')
        self.assertEqual(wc.dialogue_location(unit,{},[]),'offscreen')
        self.assertEqual(unit['text'],'Hola')
        for value in ({'kind':'offscreen','basis':''},{'kind':'onscreen','basis':'x'},{}):
            with self.assertRaisesRegex(ValueError,'DIALOGUE_ORIGIN_INVALID'): wc.dialogue_location(unit,{'dialogue_origin':value},['a'])
        with self.assertRaisesRegex(ValueError,'DIALOGUE_ORIGIN_INVALID'): wc.dialogue_location({'type':'vo'},sp,['a'])

if __name__=='__main__': unittest.main()
