"""Synthetic media and reviews, real native prompt and controller production gates."""
import copy
import importlib.util
import os
import shutil
import subprocess
import sys
import unittest
from unittest import mock
from pathlib import Path

from test_native_delivery_consumers import NativeDelivery, SKILLS, w
import column_contract as cc


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


class NativeProduction(NativeDelivery):
    def prepare_real_production(self, conditioned=False):
        f=self.f
        # Change synthetic fixture data to the controller's current compact-code contract.
        old={'Image1001':'C1','Scene2001':'S1','Prop3001':'P1'}
        def convert(value):
            if isinstance(value,dict):return {k:convert(v) for k,v in value.items()}
            if isinstance(value,list):return [convert(v) for v in value]
            if isinstance(value,str):
                for a,b in old.items():value=value.replace(a,b)
            return value
        f.p=convert(f.p);f.r=convert(f.r);f.b=convert(f.b)
        f.p['visual_code_scheme']='compact/1'
        requirements=[];asset_items=[]
        for i,(rid,short) in enumerate((('r1','Inés'),('r2','场景'),('r3','证据')),1):
            item=next(x for x in f.r['items'] if x['id']==rid);code=item['code'];path=f.sources/(code+'_'+short+'_v01.png')
            shutil.copyfile(w.resolve(item['file'],f.rp.parent),path)
            item.update(file=w.ref(path,f.rp.parent),version='v01',short_name=short,asset_resource_id='ASSET'+str(i),asset_code='INTERNAL'+str(i))
            q={'id':'REQ'+str(i),'kind':item['kind'],'entity_id':item['entity_id'],'state_id':item['state_id'],
               'source_locator':'SYNTHETIC source','producer':'user','role_tier':'other','disposition':'reuse',
               'prompt_resource_id':rid,'formal_prompt_code':code,'short_name':short,'planned_version':'v01',
               'planned_extension':'.png','episodes':['01'],'resource_ids':['ASSET'+str(i)]}
            if item['kind']=='character':q['adopted_character_name']='Inés'
            requirements.append(q)
            asset_items.append({'id':'ASSET'+str(i),'entity_id':item['entity_id'],'state_id':item['state_id'],
                                'selection':'adopted','code':'INTERNAL'+str(i),'version':'v01','file':w.ref(path,self.root)})
        f.b['coarse_segments']=[{'id':x['id'],'episode':'01','people':['ines','narrator'] if x['label']=='A' else ['ines']} for x in f.b['segments']]
        def tool(name):
            value=os.environ.get('NOVEL_VIDEO_'+name.upper()) or shutil.which(name)
            config=os.environ.get('NOVEL_VIDEO_CONFIG')
            if not value and config:
                config_path=Path(config).resolve();configured=w.load(config_path).get('tools',{}).get(name)
                if configured:value=str((config_path.parent/configured).resolve())
            self.assertTrue(value and Path(value).is_file(),name+' required for real synthetic-media test')
            return Path(value).resolve()
        ffmpeg=tool('ffmpeg');ffprobe=tool('ffprobe')
        for i,route in enumerate(f.r['voice_routes']):
            audio=f.sources/('synthetic-voice-'+str(i)+'.mp3')
            subprocess.run([str(ffmpeg),'-v','error','-f','lavfi','-i','sine=frequency='+str(440+i*110)+':duration=0.4','-codec:a','libmp3lame',str(audio)],check=True)
            rid='media_'+route['id']; route.update(state='available',resource_id=rid)
            f.r['items']=[x for x in f.r['items'] if x.get('id')!=rid]
            provenance={'mode':'audio_only','origin':'import','reason':'SYNTHETIC fixture','evidence':w.ref(f.evidence,f.rp.parent)}
            if conditioned and route['id']=='voice_ines':
                from test_voice_video import current_design, sample
                route['design'] = current_design(sample()[2]['design'])
                route['design'].update(description=route['description'], sample_lines=['Hola.', 'Escucha.'])
                for shot in route['design']['video']['variants'][0]['shots']:
                    shot['photography']['subject_ids'] = ['ines']
                character=next(item for item in f.r['items'] if item['id']=='r1')
                provenance={'mode':'image_conditioned','reason':'SYNTHETIC fixture',
                            'source_image':{'prompt_resource_id':'r1','sha256':character['file']['sha256']},
                            'task_id':'SYNTHETIC-voice-1','voice_prompt_sha256':w.digest(f.evidence),
                            'evidence':w.ref(f.evidence,f.rp.parent)}
            f.r['items'].append({'id':rid,'kind':'audio','entity_id':route['entity_id'],'state_id':'normal',
                'code':route['code'],'name':route['entity_id'],'version':'v01','file':w.ref(audio,f.rp.parent),
                'selection':'adopted','usage':['episode:01'],'test_fixture':True,'reviews':{},
                'provenance':provenance})
        f.r['items']=[x for x in f.r['items'] if x.get('id')!='voice_file']
        intake_path=w.resolve(f.p['workflow_intake'],f.pp.parent);intake=w.load(intake_path)
        intake['goals']=['final'];intake['authorization']['actions']=['analyze','asset_plan','image','prompt','voice','binding','video','hd','post','finalize']
        intake['localization']['accent']='synthetic';w.write(intake_path,intake);f.p['workflow_intake']=w.ref(intake_path,f.pp.parent)
        handoff=w.load(f.handoff);handoff['resources']['items']=w.rebase_refs(copy.deepcopy(f.r['items']),f.rp.parent,f.handoff.parent);w.write(f.handoff,handoff)
        f.p['sources']['assets']=w.ref(f.handoff,f.pp.parent)
        received,upstream=w.receive_assets(f.handoff,f.pp.parent,f.pid);f.r['items']=received;f.r['upstream']=upstream
        f.synthetic_auto_contracts=True;f.save()
        # Fit the explicit filenames into the existing reviewed code bindings.
        for binding in f.r['code_design']['bindings']:
            q=next(x for x in requirements if x['prompt_resource_id']==binding['resource_id'])
            binding.update(version='v01',planned_filename=q['formal_prompt_code']+'_'+q['short_name']+'_v01.png')
        for seg in f.b['segments']:
            for shot in seg['shots']:
                shot['photography']['design_review']={'status':'reviewed','reviewer':'SYNTHETIC',
                    'reason':'SYNTHETIC fixture design only','subject_sha256':cc.design_subject(shot,{r['id']:r for r in f.r['items']})}
        a,b=f.b['segments'];b['continuation']['handoff']['subject_sha256']=w.triad_subject(a['shots'][-1],b['shots'][0],b['shots'][1],f.p['sources']['observations'])
        f.synthetic_auto_contracts=False;f.save();f.reviews()
        report=w.check(f.pp,'delivery')
        self.assertEqual(report['errors'],[],report['errors'])
        out=self.root/'native-output';delivery_state=self.root/'native-state.json'
        self.assertEqual(w.build(f.pp,out)['status'],'DRAFT_EXPORT_WRITTEN')
        result=w.record_delivery(f.pp,delivery_state,out)
        self.assertEqual(result['status'],'TEXT_DELIVERY_RECORDED_NOT_MEDIA',result)
        c=load('native_controller_production',SKILLS/'drama-novel-video-controller/scripts/controller.py')
        def ref(path):
            path=Path(path).resolve();return {'path':str(path),'sha256':w.digest(path)}
        def put(name,value):
            path=self.root/name;w.write(path,value);return ref(path)
        project_root=self.root/'controller';project_root.mkdir();(project_root/'work').mkdir();(project_root/'downloads').mkdir()
        s=c.initialize(project_root,{'project_id':f.pid,'source':ref(f.script),'workflow_intake':ref(intake_path),
              'settings':{'platform_kind':'synthetic','platform_project_id':'synthetic','approved_budget':'100',
                          'authorization':ref(f.evidence),'aspect_ratio':'9:16','language':'es'}})
        old_root=os.environ.get('NOVEL_VIDEO_SKILLS_ROOT');os.environ['NOVEL_VIDEO_SKILLS_ROOT']=str(SKILLS)
        self.addCleanup(lambda: os.environ.pop('NOVEL_VIDEO_SKILLS_ROOT',None) if old_root is None else os.environ.__setitem__('NOVEL_VIDEO_SKILLS_ROOT',old_root))
        for name,skill,producer,contract in (
            ('asset','drama-asset-workflow','scripts/asset_flow.py','SKILL.md'),
            ('prompt','drama-prompt-generator','scripts/prompt_workflow.py','SKILL.md')):
            root=SKILLS/skill;manifest=w.load(root/'bundle-manifest.json')
            c.execute(s,'module',{'name':name,'producer_version':manifest['version'],'contract_major':1,
                'semantic_fingerprint':'a'*64,'producer_file':ref(root/producer),'contract_file':ref(root/contract),
                'execution_manifest':ref(root/'bundle-manifest.json')})
        ar={'protocol':'drama-flow/1','project_id':f.pid,'asset_intake':{'inventory_status':'complete',
            'inventory_reviewed_by':'SYNTHETIC','inventory_evidence':ref(f.evidence)},'requirements':requirements,'items':asset_items}
        asset_resources=put('synthetic-asset-resources.json',ar)
        asset_project=put('synthetic-asset-project.json',{'protocol':'drama-flow/1','project_id':f.pid,
            'workflow_intake':ref(intake_path),'target_episodes':['01'],'sources':[ref(f.script)],
            'settings':{'image_code_schema':'compact/1'},'resources':asset_resources})
        c.execute(s,'freeze',{'asset_project':asset_project,'prompt_project':ref(f.pp),'review_evidence':ref(f.evidence)})
        voice_reservation=None
        if conditioned:
            planning={row['id']:row for row in c.validate_inventory(s)['entries']};row=planning['REQ1']
            image_path=w.resolve(next(item for item in f.r['items'] if item['id']=='r1')['file'],f.rp.parent)
            data={k:row[k] for k in ('id','code','kind','entity','state','owner','scope','dependencies')}
            data.update(producer='SYNTHETIC',producer_version='1',interface_version='fixture/1',author='author',
                        evidence_kind='media',file=ref(image_path),stage_evidence=ref(f.evidence),version='v01',ffprobe=ref(ffprobe))
            c.execute(s,'artifact',data)
            part={'observation':'SYNTHETIC','version':data['file']['sha256'],'at':'2026-01-01T11:00:00Z','evidence':ref(f.evidence)}
            c.execute(s,'review',{'id':'REQ1','subject_sha256':data['file']['sha256'],'scope':row['scope'],'evidence':ref(f.evidence),
                'author_review':dict(part,reviewer='author'),'main_review':dict(part,reviewer='main'),
                'partner_review':dict(part,reviewer='partner'),'discussion_at':'2026-01-01T12:00:00Z','discussion':'SYNTHETIC','open_issues':[]})
            execution={'model':'SYNTHETIC','reasoning_effort':'SYNTHETIC','spawn_call_id':'SYNTHETIC','spawn_evidence':ref(f.evidence)}
            c.execute(s,'claim',{'owner':'voice-worker','phase':'creative','team':'asset','resources':['budget'],
                                 'actual_runtime_slots':9,'execution':execution})
            voice=planning['voice_ines'];voice_prompt=ref(f.evidence)
            voice_design=c.authoritative_design(s,voice,'voice',{'source_image_id':'REQ1','voice_prompt':voice_prompt})
            voice_cost={'owner':'voice-worker','kind':'voice','logical_id':'voice_ines','source_image_id':'REQ1',
                        'voice_prompt':voice_prompt,'design_sha256':voice_design,'amount':'1','authorization':ref(f.evidence)}
            voice_reservation=c.execute(s,'reserve',voice_cost)
            c.execute(s,'resolve',{'reservation_id':voice_reservation['reservation_id'],'status':'succeeded','charged':'1',
                                   'task_id':'SYNTHETIC-voice-1','task_evidence':ref(f.evidence)})
            c.execute(s,'release',{'owner':'voice-worker'})
        html=out/'00_提示词.html'
        render=c.execute(s,'project-render',{'prompt_project':ref(f.pp),'prompt_export':ref(html),
            'prompt_state':ref(delivery_state),'renderer_file':ref(SKILLS/'drama-prompt-generator/scripts/fixed_export.py')})
        projections=c.execute(s,'project-segments',{'prompt_project':ref(f.pp)})['segment_files']
        asset_pin=s['modules']['asset'];prompt_pin=s['modules']['prompt']
        asset_handoff=put('synthetic-asset-handoff.json',{'protocol':'drama-flow/1','project_id':f.pid,'mode':'production',
            'producer':{'skill':'drama-asset-workflow','interface':'drama-flow/1','profile':None,'version':asset_pin['producer_version']},
            'report':{'status':'STRUCTURE_PASS','errors':[],'adapter_sha256':asset_pin['producer_file']['sha256'],
                      'checked_inputs':[asset_project,asset_resources,asset_pin['execution_manifest']]},'resources':ar})
        prompt_report=put('synthetic-prompt-report.json',report)
        review=put('synthetic-production-review.json',{'project_id':f.pid,'prompt_project_sha256':w.digest(f.pp),
            'prompt_subject_sha256':report['subject_sha256'],'prompt_export_sha256':w.digest(html),'scope':['01'],
            'reviewer':'SYNTHETIC','observation':'synthetic only','open_issues':[],'evidence':ref(f.evidence)})
        inputs={'render_id':render['render_id'],'asset_project':asset_project,'asset_handoff':asset_handoff,
                'prompt_project':ref(f.pp),'prompt_report':prompt_report,'prompt_export':ref(html),
                'segment_files':projections,'review_evidence':review,'ffprobe':ref(ffprobe),'ffmpeg':ref(ffmpeg)}
        bound=c.execute(s,'bind-production',inputs)
        self.assertEqual(bound['status'],'PRODUCTION_INVENTORY_BOUND_NOT_REVIEWED')
        with self.assertRaisesRegex(ValueError,'ALL_DRAMA_PREREQUISITES_MISSING'):c.ready(s)
        def register_rows(state,rows):
            for row in rows:
                data={k:row[k] for k in ('id','code','kind','entity','state','owner','scope','dependencies')}
                data.update(producer='SYNTHETIC',producer_version='1',interface_version='fixture/1',author='author',
                    evidence_kind='text' if row['kind']=='prompt' else 'media',file=row['expected_file'],stage_evidence=ref(f.evidence),
                    ffprobe=ref(ffprobe),ffmpeg=ref(ffmpeg))
                if row['kind']=='image':data['version']=row['planned_version']
                if conditioned and row['id']=='voice_ines':data['reservation_id']=voice_reservation['reservation_id']
                c.execute(state,'artifact',data)
                person={'observation':'SYNTHETIC','version':data['file']['sha256'],'at':'2026-01-01T11:00:00Z','evidence':ref(f.evidence)}
                c.execute(state,'review',{'id':row['id'],'subject_sha256':data['file']['sha256'],'scope':row['scope'],
                    'evidence':ref(f.evidence),'author_review':dict(person,reviewer='author'),
                    'main_review':dict(person,reviewer='main'),'partner_review':dict(person,reviewer='partner'),
                    'discussion_at':'2026-01-01T12:00:00Z','discussion':'SYNTHETIC','open_issues':[]})
        register_rows(s,[row for row in c.validate_inventory(s)['entries'] if row['id'] not in s['artifacts']])
        self.assertTrue(c.ready(s)['coverage_complete'])
        with mock.patch.object(c,'probe_media',side_effect=AssertionError('unchanged image uses media cache')), \
             mock.patch.object(c,'verify_voice_media',side_effect=AssertionError('unchanged voice uses media cache')):
            self.assertTrue(c.ready(s)['coverage_complete'])
        invalid=copy.deepcopy(s['production']);bad_report=copy.deepcopy(report);bad_report['execution']['manifest_sha256']='f'*64
        invalid['prompt_report']=put('synthetic-bad-execution-report.json',bad_report)
        with self.assertRaisesRegex(ValueError,'PROMPT_EXECUTION_PIN_MISMATCH'):c.production_inventory(s,invalid)
        image_path=Path(next(row for row in c.validate_inventory(s)['entries'] if row['id']=='REQ1')['expected_file']['path'])
        image_bytes=image_path.read_bytes()
        try:
            image_path.write_bytes(image_bytes+b'SYNTHETIC changed')
            with self.assertRaisesRegex(ValueError,'FILE_MISSING_OR_CHANGED|PROMPT_DELIVERY_VERIFY_FAILED'):c.ready(s)
        finally:image_path.write_bytes(image_bytes)
        broken=copy.deepcopy(w.load(f.rp));voice_item=next(item for item in broken['items'] if item['id']=='media_voice_ines');voice_item.pop('provenance')
        bad_resources=f.rp.parent/'SYNTHETIC-missing-voice-provenance.json';w.write(bad_resources,broken)
        voice=next(row for row in c.validate_inventory(s)['entries'] if row['id']=='voice_ines')
        trial=copy.deepcopy(s);trial['production']=None
        with self.assertRaisesRegex(ValueError,'VOICE_ACTUAL_PROVENANCE_REQUIRED'):
            c.voice_source_from_item(trial,voice,{'file':voice['expected_file'],'audio_resources':ref(bad_resources)})
        trial=copy.deepcopy(s);trial['reservations']['other']={'kind':'voice','logical_id':'voice_ines','status':'succeeded','task_id':'other'}
        with self.assertRaisesRegex(ValueError,'VOICE_ACTUAL_TASK_HISTORY_MISMATCH'):
            c.match_voice_history(trial,'voice_ines',{'task_id':'different'},'REQ1','f'*64)
        voice_only=copy.deepcopy(s);voice_only['freeze']['mode']='voice-only'
        self.assertEqual(set(c.verify_voice_samples(voice_only)['voices']),{'voice_ines','voice_narrator'})
        revised_intake=c.read(voice_only['workflow_intake']['path']);revised_intake['localization']['accent']='SYNTHETIC revised accent'
        revised_intake['paywall']={'status':'pending'};new_intake=put('synthetic-voice-accent-intake.json',revised_intake)
        decision=put('synthetic-voice-accent-decision.json',{'project_id':f.pid,
            'previous_intake_sha256':voice_only['workflow_intake']['sha256'],'intake_sha256':new_intake['sha256'],
            'authorized_by':'SYNTHETIC','user_decision':'SYNTHETIC','evidence':ref(f.evidence)})
        c.execute(voice_only,'update-intake',{'workflow_intake':new_intake,'decision':decision})
        with self.assertRaisesRegex(ValueError,'PAYWALL_NOT_CONFIRMED'):
            c.execute(voice_only,'claim',{'phase':'creative','team':'prompt'})
        with self.assertRaisesRegex(ValueError,'VOICE_ACCENT_REVIEW_REQUIRED'):c.verify_voice_samples(voice_only)
        for voice_id in ('voice_ines','voice_narrator'):
            binding=c.voice_accent(voice_only);artifact=voice_only['artifacts'][voice_id]
            subject=c.semantic_hash({'project_id':f.pid,'id':voice_id,'file_sha256':artifact['file']['sha256'],
                                     'scope':artifact['scope'],'accent':binding})
            base={'observation':'SYNTHETIC','version':subject,'at':'2026-01-01T11:00:00Z','evidence':ref(f.evidence)}
            proof=put('synthetic-accent-review-'+voice_id+'.json',{'project_id':f.pid,'id':voice_id,
                'scope':artifact['scope'],'subject_sha256':subject,'evidence_kind':'actual_view_listen',
                'observation':'SYNTHETIC','open_issues':[],'evidence':ref(f.evidence),'author':'author',
                'author_review':dict(base,reviewer='author'),'main_review':dict(base,reviewer='main'),
                'partner_review':dict(base,reviewer='partner'),'discussion_at':'2026-01-01T12:00:00Z','discussion':'SYNTHETIC'})
            c.execute(voice_only,'voice-accent-bind',{'id':voice_id,'review':proof})
        self.assertEqual(set(c.verify_voice_samples(voice_only)['voices']),{'voice_ines','voice_narrator'})
        voice_only['reviews'].pop('voice_ines')
        with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'):c.verify_voice_samples(voice_only)
        return locals()

    def test_image_conditioned_voice_impact(self):
        values=self.prepare_real_production(conditioned=True);c,s=values['c'],values['s']
        ref,put,f=values['ref'],values['put'],values['f']
        voice=next(row for row in c.validate_inventory(s)['entries'] if row['id']=='voice_ines')
        original_design=c.authoritative_design(s,voice,'voice',{'source_image_id':'REQ1','voice_prompt':ref(f.evidence)})
        variant,image,_,_,_=self.make_revised_image_delivery(values)
        ar=copy.deepcopy(values['ar']);next(row for row in ar['requirements'] if row['id']=='REQ1').update(planned_version='v02',resource_ids=['ASSET-V02'])
        item=next(row for row in ar['items'] if row['id']=='ASSET1');item.update(id='ASSET-V02',code='INTERNAL-V02',version='v02',file=ref(image))
        asset=w.load(values['asset_project']['path']);asset['resources']=put('conditioned-repair-assets.json',ar)
        asset_ref=put('conditioned-repair-project.json',asset)
        changed=c.execute(s,'impact',{'targets':['voice_ines','REQ1'],'apply':True,'change_evidence':ref(f.evidence)})
        self.assertIn('voice_ines',changed['affected']);self.assertIn('EP01_A',changed['affected'])
        stage={'targets':['voice_ines','REQ1'],'asset_project':asset_ref,'prompt_project':ref(variant.pp)}
        preview=c.execute(s,'repair-stage-preview',stage)
        self.assertEqual(preview['targets'],['REQ1','voice_ines'])
        subject=preview['subject_sha256'];base={'observation':'SYNTHETIC','version':subject,'at':'2026-01-01T11:00:00Z','evidence':ref(f.evidence)}
        review=put('conditioned-repair-review.json',{'project_id':f.pid,'subject_sha256':subject,
            'targets':preview['targets'],'affected':preview['affected'],'observation':'SYNTHETIC','evidence':ref(f.evidence),'author':'author',
            'author_review':dict(base,reviewer='author'),'main_review':dict(base,reviewer='main'),'partner_review':dict(base,reviewer='partner'),
            'discussion_at':'2026-01-01T12:00:00Z','discussion':'SYNTHETIC','open_issues':[]})
        self.assertEqual(c.execute(s,'repair-stage',dict(stage,review=review))['status'],'REPAIR_STAGE_OPEN_NOT_READY')
        staged={row['id']:row for row in c.validate_inventory(s)['entries']}
        values['register_rows'](s,[dict(staged['REQ1'],expected_file=ref(image))])
        revised_design=c.authoritative_design(s,staged['voice_ines'],'voice',{'source_image_id':'REQ1','voice_prompt':ref(f.evidence)})
        self.assertNotEqual(original_design,revised_design)
        previous=s['reservations'][values['voice_reservation']['reservation_id']]
        self.assertEqual(previous['quality_status'],'superseded')
        self.assertEqual(previous['charged'],'1')
        c.execute(s,'claim',{'owner':'voice-worker','phase':'creative','team':'asset','resources':['budget'],
                             'actual_runtime_slots':9,'execution':values['execution']})
        cost=dict(values['voice_cost'],design_sha256=revised_design)
        with self.assertRaisesRegex(ValueError,'RETRY_OR_DESIGN_CHANGE_REQUIRES_USER_DECISION'):
            c.execute(s,'reserve',cost)
        decision=put('conditioned-voice-retry-decision.json',{'project_id':f.pid,'logical_id':'voice_ines','kind':'voice',
            'design_sha256':revised_design,'additional_attempts':1,'authorized_by':'SYNTHETIC','user_decision':'SYNTHETIC','evidence':ref(f.evidence)})
        c.execute(s,'authorize-retry',{'decision':decision})
        retry=c.execute(s,'reserve',dict(cost,decision_sha256=decision['sha256']))
        self.assertEqual(retry['attempt'],2)
        with self.assertRaisesRegex(ValueError,'UNRESOLVED_SUBMISSION'):
            c.execute(s,'reserve',dict(cost,decision_sha256=decision['sha256']))
        c.execute(s,'resolve',{'reservation_id':retry['reservation_id'],'status':'succeeded','charged':'1',
                               'task_id':'SYNTHETIC-voice-2','task_evidence':ref(f.evidence)})
        c.execute(s,'release',{'owner':'voice-worker'})

    def test_real_production_inventory_and_ready(self):
        values=self.prepare_real_production()
        c,s,delivery_state=values['c'],values['s'],values['delivery_state']
        changed=w.load(delivery_state);changed['history'].append({'synthetic':'after readiness'});w.write(delivery_state,changed)
        with self.assertRaisesRegex(ValueError,'FILE_MISSING_OR_CHANGED'):
            c.ready(s)

    def make_revised_image_delivery(self, values):
        f=values['f']; variant=copy.copy(f)
        target=f.root/'task-revision';shutil.copytree(f.pp.parent,target)
        variant.pp=target/'project.json';variant.read()
        previous=next(x for x in variant.r['items'] if x['id']=='r1')
        image=f.sources/'C1_Inés_v02.png';image.write_bytes(w.resolve(previous['file'],variant.rp.parent).read_bytes()+b'SYNTHETIC-v02')
        handoff_path=f.sources/'synthetic-assets-v02.json';handoff=w.load(f.handoff)
        source_item=next(x for x in handoff['resources']['items'] if x['id']=='r1')
        source_item.update(file=w.ref(image,handoff_path.parent),version='v02',asset_resource_id='ASSET-V02',asset_code='INTERNAL-V02')
        for review in source_item.get('reviews',{}).values():
            if isinstance(review,dict) and 'subject_sha256' in review:review['subject_sha256']=w.digest(image)
        w.write(handoff_path,handoff);variant.handoff=handoff_path
        variant.p['sources']['assets']=w.ref(handoff_path,variant.pp.parent)
        variant.r['items'],variant.r['upstream']=w.receive_assets(handoff_path,variant.pp.parent,f.pid)
        variant.synthetic_auto_contracts=True;variant.save()
        for seg in variant.b['segments']:
            for shot in seg['shots']:
                shot['photography']['design_review']={'status':'reviewed','reviewer':'SYNTHETIC',
                    'reason':'SYNTHETIC revised fixture','subject_sha256':cc.design_subject(shot,{r['id']:r for r in variant.r['items']})}
        a,b=variant.b['segments'];b['continuation']['handoff']['subject_sha256']=w.triad_subject(a['shots'][-1],b['shots'][0],b['shots'][1],variant.p['sources']['observations'])
        variant.synthetic_auto_contracts=False;variant.save();variant.reviews()
        report=w.check(variant.pp,'delivery');self.assertEqual(report['errors'],[],report['errors'])
        out=self.root/'native-output-v02';state=self.root/'native-state-v02.json'
        self.assertEqual(w.build(variant.pp,out)['status'],'DRAFT_EXPORT_WRITTEN')
        result=w.record_delivery(variant.pp,state,out);self.assertEqual(result['status'],'TEXT_DELIVERY_RECORDED_NOT_MEDIA',result)
        return variant,image,out,state,report

    def test_revised_project_has_own_real_record(self):
        values=self.prepare_real_production()
        variant,image,out,state,report=self.make_revised_image_delivery(values)
        self.assertEqual(w.verify_delivery(variant.pp,state,out)['status'],'NATIVE_DELIVERY_CURRENT')
        self.assertEqual(w.verify_delivery(values['f'].pp,state,out)['status'],'BLOCKED')

    def prepare_rebound(self):
        values=self.prepare_real_production(); c,s,f=values['c'],values['s'],values['f']
        variant,image,out,delivery_state,report=self.make_revised_image_delivery(values)
        ref,put=values['ref'],values['put']
        inventory=c.validate_inventory(s); by_id={row['id']:row for row in inventory['entries']};segment=by_id['EP01_A']
        identity=ref(f.evidence);execution={'model':'SYNTHETIC','reasoning_effort':'SYNTHETIC','spawn_call_id':'SYNTHETIC','spawn_evidence':identity}
        c.execute(s,'claim',{'owner':'synthetic-worker','phase':'creative','team':'asset','resources':['budget'],
                             'actual_runtime_slots':9,'execution':execution})
        design=c.authoritative_design(s,segment,'video',{})
        cost={'owner':'synthetic-worker','kind':'video','logical_id':'EP01_A','design_sha256':design,'amount':'1','authorization':identity}
        with self.assertRaisesRegex(ValueError,'NATIVE_BINDING_REQUIRED'):c.execute(s,'reserve',cost)
        refs=[{'id':key,'code':by_id[key]['code'],'entity':by_id[key]['entity'],'native_id':'synthetic-'+key,
               'file_sha256':s['artifacts'][key]['file']['sha256'],'readback':True,'evidence':identity} for key in segment['dependencies']]
        unit={'id':'EP01_A','series_id':'synthetic','storyboard_id':'synthetic','readback':True,'evidence':identity,
              'references':refs,'model':'九梦2.5 Pro','quality':'720p','seconds':segment['seconds'],'quoted_cost':'1',
              'settings_evidence':identity,'saved_prompt':segment['rendered_file'],
              'prompt_projection_sha256':segment['expected_file']['sha256']}
        receipt=put('synthetic-native-binding.json',{'project_id':f.pid,'platform_project_id':'synthetic','segments':[unit]})
        def triplet(subject):
            base={'observation':'SYNTHETIC','version':subject,'at':'2026-01-01T11:00:00Z','evidence':identity}
            return {'author':'author','author_review':dict(base,reviewer='author'),'main_review':dict(base,reviewer='main'),
                    'partner_review':dict(base,reviewer='partner'),'discussion_at':'2026-01-01T12:00:00Z',
                    'discussion':'SYNTHETIC','open_issues':[]}
        binding_review=put('synthetic-native-review.json',{'project_id':f.pid,'subject_sha256':receipt['sha256'],
            'scope':['EP01_A'],'evidence_kind':'native_node','observation':'SYNTHETIC','evidence':identity,**triplet(receipt['sha256'])})
        wrong_unit=copy.deepcopy(unit);wrong_unit['quality']='480p'
        bad_receipt=put('synthetic-native-wrong-quality.json',{'project_id':f.pid,'platform_project_id':'synthetic','segments':[wrong_unit]})
        with self.assertRaisesRegex(ValueError,'NATIVE_GENERATION_SETTINGS_MISMATCH'):
            c.execute(s,'binding',{'receipt':bad_receipt,'review':binding_review})
        c.execute(s,'binding',{'receipt':receipt,'review':binding_review})
        quote=put('synthetic-quote.json',{'project_id':f.pid,'platform_project_id':'synthetic','logical_id':'EP01_A',
            'kind':'video','amount':'1','reviewer':'SYNTHETIC','observation':'SYNTHETIC','observed_at':'2026-01-01T12:00:00Z',
            'evidence':identity,'model':'九梦2.5 Pro','quality':'720p','seconds':segment['seconds']})
        reservation=c.execute(s,'reserve',dict(cost,quote_evidence=quote))
        c.execute(s,'resolve',{'reservation_id':reservation['reservation_id'],'status':'succeeded','charged':'1',
                               'task_id':'synthetic-video-task','task_evidence':identity})
        video=self.root/'synthetic-clip.mp4'
        subprocess.run([str(values['ffmpeg']),'-v','error','-f','lavfi','-i','color=size=32x32:duration=0.4',
                        '-f','lavfi','-i','sine=frequency=440:duration=0.4','-c:v','mpeg4','-c:a','aac','-shortest',str(video)],check=True)
        video_ref=ref(video);raw_qa=put('synthetic-video-review.json',{'project_id':f.pid,'logical_id':'EP01_A','kind':'video',
            'task_id':'synthetic-video-task','file_sha256':video_ref['sha256'],'adopted':True,'evidence_kind':'actual_view_listen',
            'observation':'SYNTHETIC','evidence':identity,**triplet(video_ref['sha256'])})
        c.execute(s,'raw',{'logical_id':'EP01_A','kind':'video','reservation_id':reservation['reservation_id'],
                           'file':video_ref,'native_evidence':identity,'qa':raw_qa})
        c.execute(s,'release',{'owner':'synthetic-worker'})
        with self.assertRaisesRegex(ValueError,'FINAL_OUTPUT_SCOPE_INCOMPLETE'):
            c.execute(s,'finalize',{'scope':['01'],'outputs':{}})
        s['sfx']['01']={'mixed_video':identity,'receipt':identity,'review_evidence':identity}
        with self.assertRaisesRegex(ValueError,'MP4_SRT_ASS_REQUIRED'):
            c.execute(s,'finalize',{'scope':['01'],'outputs':{'01':{'mp4':identity}}})
        ar=copy.deepcopy(values['ar'])
        req=next(row for row in ar['requirements'] if row['id']=='REQ1')
        req.update(planned_version='v02',resource_ids=['ASSET-V02'])
        item=next(row for row in ar['items'] if row['id']=='ASSET1')
        item.update(id='ASSET-V02',code='INTERNAL-V02',version='v02',file=ref(image))
        resources=put('synthetic-asset-resources-v02.json',ar)
        asset=w.load(values['asset_project']['path']);asset['resources']=resources
        asset_project=put('synthetic-asset-project-v02.json',asset)
        impact=c.execute(s,'impact',{'targets':['REQ1'],'apply':True,'change_evidence':ref(f.evidence)})
        self.assertIn('EP01_A',impact['affected']);self.assertIn('REQ1',impact['affected'])
        self.assertFalse(s['bindings']);self.assertNotIn('EP01_A',s['raw']);self.assertNotIn('01',s['sfx'])
        self.assertEqual(s['reservations'][reservation['reservation_id']]['quality_status'],'superseded')
        self.assertEqual(s['reservations'][reservation['reservation_id']]['status'],'succeeded')
        stage={'targets':['REQ1'],'asset_project':asset_project,'prompt_project':ref(variant.pp)}
        preview=c.execute(s,'repair-stage-preview',stage)
        subject=preview['subject_sha256'];base={'observation':'SYNTHETIC','version':subject,
             'at':'2026-01-01T11:00:00Z','evidence':ref(f.evidence)}
        review=put('synthetic-repair-review.json',{'project_id':f.pid,'subject_sha256':subject,
            'targets':preview['targets'],'affected':preview['affected'],'observation':'SYNTHETIC','evidence':ref(f.evidence),
            'author':'author','author_review':dict(base,reviewer='author'),'main_review':dict(base,reviewer='main'),
            'partner_review':dict(base,reviewer='partner'),'discussion_at':'2026-01-01T12:00:00Z',
            'discussion':'SYNTHETIC','open_issues':[]})
        c.execute(s,'repair-stage',dict(stage,review=review))
        with self.assertRaisesRegex(ValueError,'PENDING_LOCAL_REPAIR_REBIND_REQUIRED'):c.ready(s)
        html=out/'00_提示词.html'
        render=c.execute(s,'project-render',{'prompt_project':ref(variant.pp),'prompt_export':ref(html),
            'prompt_state':ref(delivery_state),'renderer_file':ref(SKILLS/'drama-prompt-generator/scripts/fixed_export.py')})
        projections=c.execute(s,'project-segments',{'prompt_project':ref(variant.pp)})['segment_files']
        asset_pin=s['modules']['asset']
        handoff=put('synthetic-asset-handoff-v02.json',{'protocol':'drama-flow/1','project_id':f.pid,'mode':'production',
            'producer':{'skill':'drama-asset-workflow','interface':'drama-flow/1','profile':None,'version':asset_pin['producer_version']},
            'report':{'status':'STRUCTURE_PASS','errors':[],'adapter_sha256':asset_pin['producer_file']['sha256'],
                      'checked_inputs':[asset_project,resources,asset_pin['execution_manifest']]},'resources':ar})
        prompt_report=put('synthetic-prompt-report-v02.json',report)
        qa=put('synthetic-production-review-v02.json',{'project_id':f.pid,'prompt_project_sha256':w.digest(variant.pp),
            'prompt_subject_sha256':report['subject_sha256'],'prompt_export_sha256':w.digest(html),'scope':['01'],
            'reviewer':'SYNTHETIC','observation':'synthetic only','open_issues':[],'evidence':ref(f.evidence)})
        data={'render_id':render['render_id'],'asset_project':asset_project,'asset_handoff':handoff,
              'prompt_project':ref(variant.pp),'prompt_report':prompt_report,'prompt_export':ref(html),
              'segment_files':projections,'review_evidence':qa,'ffprobe':ref(values['ffprobe']),'ffmpeg':ref(values['ffmpeg'])}
        wrong_resources=copy.deepcopy(variant.r)
        next(row for row in wrong_resources['voice_routes'] if row['id']=='voice_ines')['design']['description']='SYNTHETIC changed voice design'
        wrong_path=variant.pp.parent/'SYNTHETIC-wrong-stage-resources.json';w.write(wrong_path,wrong_resources)
        wrong_project=copy.deepcopy(variant.p);wrong_project['resources']=w.ref(wrong_path,variant.pp.parent)
        wrong_project_path=variant.pp.parent/'SYNTHETIC-wrong-stage-project.json';w.write(wrong_project_path,wrong_project)
        with self.assertRaisesRegex(ValueError,'REPAIR_STAGED_PLAN_MISMATCH:voice_ines'):
            c.execute(s,'rebind-production',dict(data,prompt_project=ref(wrong_project_path)))
        result=c.execute(s,'rebind-production',data)
        self.assertEqual(result['status'],'LOCAL_REPAIR_REBOUND_REVIEW_REQUIRED')
        with self.assertRaisesRegex(ValueError,'ALL_DRAMA_PREREQUISITES_MISSING'):c.ready(s)
        updated=c.validate_inventory(s)['entries'];row=next(row for row in updated if row['id']=='REQ1')
        self.assertEqual((row['code'],row['planned_version'],row['asset_item_code']),('C1','v02','INTERNAL-V02'))
        values['register_rows'](s,[row for row in updated if row['id'] in impact['affected']])
        self.assertTrue(c.ready(s)['coverage_complete'])
        new_segment=next(row for row in c.validate_inventory(s)['entries'] if row['id']=='EP01_A')
        revised_design=c.authoritative_design(s,new_segment,'video',{})
        self.assertNotEqual(revised_design,design)
        rows={row['id']:row for row in c.validate_inventory(s)['entries']}
        revised_unit=copy.deepcopy(unit)
        revised_unit.update(saved_prompt=new_segment['rendered_file'],prompt_projection_sha256=new_segment['expected_file']['sha256'],
            seconds=new_segment['seconds'],references=[{'id':key,'code':rows[key]['code'],'entity':rows[key]['entity'],
                'native_id':'synthetic-new-'+key,'file_sha256':s['artifacts'][key]['file']['sha256'],
                'readback':True,'evidence':identity} for key in new_segment['dependencies']])
        revised_receipt=put('synthetic-native-binding-v02.json',{'project_id':f.pid,'platform_project_id':'synthetic','segments':[revised_unit]})
        revised_review=put('synthetic-native-review-v02.json',{'project_id':f.pid,'subject_sha256':revised_receipt['sha256'],
            'scope':['EP01_A'],'evidence_kind':'native_node','observation':'SYNTHETIC','evidence':identity,**triplet(revised_receipt['sha256'])})
        c.execute(s,'binding',{'receipt':revised_receipt,'review':revised_review})
        c.execute(s,'claim',{'owner':'synthetic-worker','phase':'creative','team':'asset','resources':['budget'],
                             'actual_runtime_slots':9,'execution':execution})
        new_cost=dict(cost,design_sha256=revised_design,quote_evidence=quote)
        with self.assertRaisesRegex(ValueError,'RETRY_OR_DESIGN_CHANGE_REQUIRES_USER_DECISION'):c.execute(s,'reserve',new_cost)
        decision=put('synthetic-video-retry-decision.json',{'project_id':f.pid,'logical_id':'EP01_A','kind':'video',
            'design_sha256':revised_design,'additional_attempts':1,'authorized_by':'SYNTHETIC','user_decision':'SYNTHETIC','evidence':identity})
        c.execute(s,'authorize-retry',{'decision':decision})
        retry=c.execute(s,'reserve',dict(new_cost,decision_sha256=decision['sha256']));self.assertEqual(retry['attempt'],2)
        with self.assertRaisesRegex(ValueError,'UNRESOLVED_SUBMISSION'):c.execute(s,'reserve',dict(new_cost,decision_sha256=decision['sha256']))
        c.execute(s,'release',{'owner':'synthetic-worker'})
        return locals()

    def test_rebind_real_revised_project(self):
        self.prepare_rebound()

    def prepare_extended(self):
        values=self.prepare_rebound();c,s,f=values['c'],values['s'],values['f']
        previous=values['variant'];ref,put=values['ref'],values['put']
        variant=copy.copy(previous);target=f.root/'task-extension';shutil.copytree(previous.pp.parent,target)
        variant.pp=target/'project.json';variant.read()
        original=next(item for item in variant.r['items'] if item['id']=='r3')
        image=f.sources/'P2_新道具_v01.png';image.write_bytes(w.resolve(original['file'],variant.rp.parent).read_bytes()+b'SYNTHETIC-extension')
        new=copy.deepcopy(original);new.update(id='r4',entity_id='synthetic-new-prop',code='P2',name='新道具',
            short_name='新道具',version='v01',file=w.ref(image,variant.rp.parent),asset_resource_id='ASSET-NEW',asset_code='INTERNAL-NEW')
        for review in new.get('reviews',{}).values():
            if isinstance(review,dict) and 'subject_sha256' in review:review['subject_sha256']=w.digest(image)
        handoff_path=f.sources/'synthetic-assets-extension.json';handoff=w.load(previous.handoff)
        handoff['resources']['items'].append(w.rebase_refs(new,variant.rp.parent,handoff_path.parent))
        w.write(handoff_path,handoff);variant.handoff=handoff_path
        variant.p['sources']['assets']=w.ref(handoff_path,variant.pp.parent)
        variant.r['items'],variant.r['upstream']=w.receive_assets(handoff_path,variant.pp.parent,f.pid)
        variant.b['segments'][0]['shots'][0]['resource_ids'].append('r4')
        variant.synthetic_auto_contracts=True;variant.save()
        shot=variant.b['segments'][0]['shots'][0]
        shot['photography']['design_review']={'status':'reviewed','reviewer':'SYNTHETIC',
            'reason':'SYNTHETIC extension fixture','subject_sha256':cc.design_subject(shot,{r['id']:r for r in variant.r['items']})}
        a,b=variant.b['segments'];b['continuation']['handoff']['subject_sha256']=w.triad_subject(a['shots'][-1],b['shots'][0],b['shots'][1],variant.p['sources']['observations'])
        variant.synthetic_auto_contracts=False;variant.save();variant.reviews()
        report=w.check(variant.pp,'delivery');self.assertEqual(report['errors'],[],report['errors'])
        out=self.root/'native-output-extension';delivery_state=self.root/'native-state-extension.json'
        self.assertEqual(w.build(variant.pp,out)['status'],'DRAFT_EXPORT_WRITTEN')
        result=w.record_delivery(variant.pp,delivery_state,out);self.assertEqual(result['status'],'TEXT_DELIVERY_RECORDED_NOT_MEDIA',result)
        ar=copy.deepcopy(values['ar'])
        ar['requirements'].append({'id':'REQ4','kind':'prop','entity_id':'synthetic-new-prop','state_id':'normal',
            'source_locator':'SYNTHETIC extension','producer':'user','role_tier':'other','disposition':'reuse',
            'prompt_resource_id':'r4','formal_prompt_code':'P2','short_name':'新道具','planned_version':'v01',
            'planned_extension':'.png','episodes':['01'],'resource_ids':['ASSET-NEW']})
        ar['items'].append({'id':'ASSET-NEW','entity_id':'synthetic-new-prop','state_id':'normal',
            'selection':'adopted','code':'INTERNAL-NEW','version':'v01','file':ref(image)})
        resources=put('synthetic-asset-resources-extension.json',ar)
        asset=w.load(values['asset_project']['path']);asset['resources']=resources
        asset_project=put('synthetic-asset-project-extension.json',asset)
        planned_ar=copy.deepcopy(ar);planned_ar['requirements'][-1]['resource_ids']=[]
        planned_ar['items']=[item for item in planned_ar['items'] if item['id']!='ASSET-NEW']
        planned_asset=copy.deepcopy(asset);planned_asset['resources']=put('synthetic-planned-assets.json',planned_ar)
        planned_asset_ref=put('synthetic-planned-asset-project.json',planned_asset)
        planned_resources=copy.deepcopy(variant.r)
        planned_resources['items']=[item for item in planned_resources['items'] if item['id']!='r4']
        planned_resources['pending_images'].append({'id':'r4','kind':'prop','entity_id':'synthetic-new-prop',
            'state_id':'normal','code':'P2','version':'v01','selection':'pending','file':None})
        planned_pp=copy.deepcopy(variant.p);planned_resources_path=variant.pp.parent/'synthetic-planned-resources.json'
        w.write(planned_resources_path,planned_resources);planned_pp['resources']=w.ref(planned_resources_path,variant.pp.parent)
        planned_prompt_path=variant.pp.parent/'synthetic-planned-project.json';w.write(planned_prompt_path,planned_pp)
        planned_prompt_ref=ref(planned_prompt_path)
        preview=c.execute(s,'extend-preview',{'asset_project':planned_asset_ref,'prompt_project':planned_prompt_ref})
        self.assertEqual(preview['added_ids'],['REQ4']);subject=preview['subject_sha256']
        initial={'observation':'SYNTHETIC','version':subject,'at':'2026-01-01T11:00:00Z','evidence':ref(f.evidence)}
        review=put('synthetic-extension-review.json',{'project_id':f.pid,'subject_sha256':subject,'added_ids':['REQ4'],
            'observation':'SYNTHETIC','evidence':ref(f.evidence),'author':'author',
            'author_review':dict(initial,reviewer='author'),'main_review':dict(initial,reviewer='main'),
            'partner_review':dict(initial,reviewer='partner'),'discussion_at':'2026-01-01T12:00:00Z',
            'discussion':'SYNTHETIC','open_issues':[]})
        c.execute(s,'extend-plan',{'asset_project':planned_asset_ref,'prompt_project':planned_prompt_ref,'review':review})
        with self.assertRaisesRegex(ValueError,'INVENTORY_EXTENSION_PENDING'):c.ready(s)
        html=out/'00_提示词.html'
        render=c.execute(s,'project-render',{'prompt_project':ref(variant.pp),'prompt_export':ref(html),
            'prompt_state':ref(delivery_state),'renderer_file':ref(SKILLS/'drama-prompt-generator/scripts/fixed_export.py')})
        projections=c.execute(s,'project-segments',{'prompt_project':ref(variant.pp)})['segment_files']
        asset_pin=s['modules']['asset']
        handoff=put('synthetic-asset-handoff-extension.json',{'protocol':'drama-flow/1','project_id':f.pid,'mode':'production',
            'producer':{'skill':'drama-asset-workflow','interface':'drama-flow/1','profile':None,'version':asset_pin['producer_version']},
            'report':{'status':'STRUCTURE_PASS','errors':[],'adapter_sha256':asset_pin['producer_file']['sha256'],
                      'checked_inputs':[asset_project,resources,asset_pin['execution_manifest']]},'resources':ar})
        prompt_report=put('synthetic-prompt-report-extension.json',report)
        qa=put('synthetic-production-review-extension.json',{'project_id':f.pid,'prompt_project_sha256':w.digest(variant.pp),
            'prompt_subject_sha256':report['subject_sha256'],'prompt_export_sha256':w.digest(html),'scope':['01'],
            'reviewer':'SYNTHETIC','observation':'synthetic only','open_issues':[],'evidence':ref(f.evidence)})
        result=c.execute(s,'extend-bind',{'render_id':render['render_id'],'asset_project':asset_project,'asset_handoff':handoff,
            'prompt_project':ref(variant.pp),'prompt_report':prompt_report,'prompt_export':ref(html),'segment_files':projections,
            'review_evidence':qa,'ffprobe':ref(values['values']['ffprobe']),'ffmpeg':ref(values['values']['ffmpeg'])})
        self.assertEqual(result['added_ids'],['REQ4']);self.assertIn('EP01_A',result['affected'])
        self.assertIn('REQ4',{row['id'] for row in c.validate_inventory(s)['entries']})
        bad_ar=copy.deepcopy(ar);bad_ar['requirements']=[row for row in bad_ar['requirements'] if row['id']!='REQ1']
        bad_ar['items']=[row for row in bad_ar['items'] if row['id']!='ASSET-V02']
        bad_ap=copy.deepcopy(asset);bad_ap['resources']=put('synthetic-extension-invalid-assets.json',bad_ar)
        bad_asset=put('synthetic-extension-invalid-asset-project.json',bad_ap)
        bad_resources=copy.deepcopy(variant.r);bad_resources['items']=[row for row in bad_resources['items'] if row['id']!='r1']
        bad_resources['code_design']['bindings']=[row for row in bad_resources['code_design']['bindings'] if row['resource_id']!='r1']
        bad_resources_path=variant.pp.parent/'SYNTHETIC-invalid-extension-resources.json';w.write(bad_resources_path,bad_resources)
        bad_pp=copy.deepcopy(variant.p);bad_pp['resources']=w.ref(bad_resources_path,variant.pp.parent)
        bad_prompt_path=variant.pp.parent/'SYNTHETIC-invalid-extension-project.json';w.write(bad_prompt_path,bad_pp)
        with self.assertRaisesRegex(ValueError,'APPEND_ONLY_SCOPE_EXTENSION_REQUIRED'):
            c.execute(s,'extend-preview',{'asset_project':bad_asset,'prompt_project':ref(bad_prompt_path)})
        impact=c.execute(s,'impact',{'targets':['REQ4']})
        self.assertIn('EP01_A',impact['affected']);self.assertNotIn('voice_ines',impact['affected'])
        return locals()

    def test_extend_with_independently_recorded_project(self):
        self.prepare_extended()


if __name__=='__main__':unittest.main()
