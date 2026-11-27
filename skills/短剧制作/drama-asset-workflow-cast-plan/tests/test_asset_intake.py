"""Synthetic stories and media test record behavior only, never actual image review/adoption."""
import copy
import importlib
import json
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import asset_plan as a
import flow_core as c
import asset_flow


class Fixture:
    def __init__(self,root,pid='hotel-family',kind='scene'):
        self.root=Path(root);self.pp=self.root/'project.json';self.rp=self.root/'resources.json';self.bp=self.root/'batch.json'
        self.root.mkdir(parents=True,exist_ok=True)
        story='A near-sighted healer rescues an injured beast; a broken collar identifies the same creature later.' if kind=='animal' else 'A hotel owner confronts a forged repair receipt in the reception room.'
        self.write('script.txt','SYNTHETIC story: '+story+' No real script or user approval. SYNTHETIC paywall marker: last free 01, first paid 02.\n')
        self.write('user.txt','SYNTHETIC USER/REVIEW FIXTURE ONLY\nQuestion: Keep the hotel reception warm and elegant?\nAnswer: Keep the warm and elegant look.\n')
        self.write('checks.txt','SYNTHETIC program-test evidence only. No image was reviewed as an actual scene or adopted by a real user.\n')
        self.r={'protocol':c.PROTOCOL,'project_id':pid,'revision':'1','test_fixture':True,'items':[],
            'asset_intake':{'schema_version':1,'scope_note':'Synthetic two-requirement opening only.','adopted_version':'fixture-v1','baseline_status':'adopted','source_ids':['script'],
                'inventory_status':'complete','inventory_reviewed_by':'Synthetic fixture author','inventory_evidence':self.ref('checks.txt'),'decisions_note':'Fictional baseline is defined for program testing; no real user is represented.','conflicts':[]},
            'requirements':[],'visual_decisions':[]}
        for i in (1,2):
            typ=kind if i==1 else 'prop'
            self.r['requirements'].append({'id':'REQ'+str(i),'entity_id':'ENTITY'+str(i),'state_id':'normal','kind':typ,'name':('Beast' if typ=='animal' else 'Reception') if i==1 else ('Collar' if kind=='animal' else 'Receipt'),
                'episodes':['01'],'source_ids':['script'],'source_locator':'fixture opening','purpose':'A fictional confrontation environment or evidence object.','reason':'Needed for the declared test event.',
                'disposition':'generate','resource_ids':[],
                'plan':{'operation':'generate','tool':'synthetic-no-call','design':('Original adult fantasy beast with stable fur markings.' if typ=='animal' else 'Original warm hotel reception.') if i==1 else ('Original broken collar.' if kind=='animal' else 'Original paper receipt, plain no brand.'),
                    'prompt':'Fictional test plan, no generation requested.','target_specification':'16:9; prototype specification, no actual output validation claimed.',
                    'layout':'scene_single' if typ=='scene' else 'single_row_four','inputs':[],'identity_lock_resource_ids':[], 'research_profile':'other','research_references':[]}})
        if kind=='scene':
            self.png('scene-study.png')
            self.r['requirements'][0]['plan']['research_references']=[{'id':'SCENE_STUDY','file':self.ref('scene-study.png'),'selected':True,
                'observed':True,'observation':'SYNTHETIC calibration pixels only, not regional research or visual approval.',
                'source_page':'synthetic://fixture','purpose':'Synthetic scene research record only','use':'Test structure','exclude':'Real-world conclusions','design_change':'Synthetic spatial description'}]
        if kind == 'scene':
            self.r['asset_intake']['scene_occurrences'] = [{'id':'SC1','entity_id':'ENTITY1','location_alias':'接待室','alias_scope':'SYNTHETIC hotel','source_id':'script','source_locator':'fixture opening','time_of_day':'day','time_basis':'inferred','time_evidence':'SYNTHETIC test design uses daytime; no real story judgment.'}]
            self.r['requirements'][0].update(time_of_day='day',scene_occurrence_ids=['SC1'])
        self.b={'protocol':c.PROTOCOL,'project_id':pid,'revision':'1','target_episodes':['01'],'segments_frozen':False,'segments':[],
            'tasks':[{'id':'TASK'+str(i),'kind':'asset','source_ids':['script'],'resource_ids':[],'requirement_ids':['REQ'+str(i)],'depends_on':[],'stage':'asset_inputs','outputs':[{'path':'resources.json'}]} for i in (1,2)]}
        self.p={'protocol':c.PROTOCOL,'project_id':pid,'task_kind':'original','decision':self.ref('user.txt'),'sources':[{'id':'script','kind':'document',**self.ref('script.txt')}],
            'source_priority':['script'],'target_episodes':['01'],'language':'es','setting':'Fictional Latin American city; synthetic only',
            'settings':{'workflow_focus':'assets','design_profile':'general','review_policy':{'mode':'best_available'},'capabilities':{k:{'status':'available','evidence':self.ref('checks.txt')} for k in ('generate','edit','view_images','save','pass_references')}},
            'permissions':['generate','edit'],'resources':{},'batch':{}}
        source = dict(self.ref('script.txt'), role='primary')
        scope = {'description':'SYNTHETIC asset regression only', 'episodes':['01']}
        evidence = self.ref('checks.txt')
        self.intake = {'protocol':'workflow-intake/1','project_id':pid,'source_kind':'script','sources':[source],
            'scope':scope,'goals':['assets'],
            'localization':{'mode':'preserve','production_language':'es','target_readers':['synthetic readers'],
                'setting':{'country':'fictional','period':'synthetic'},'decision':evidence},
            'paywall':{'status':'confirmed','basis':'source','scan':{'coverage':'complete','finding':'found',
                'scope':scope,'sources':[source],'evidence':evidence,'locations':['SYNTHETIC script marker']},
                'last_free_episode':'01','first_paid_episode':'02'},
            'authorization':{'actions':['asset_plan','image'],'evidence':evidence}}
        self.save_intake()
        self.seal()
    def save_intake(self):
        self.write('workflow-intake.json',json.dumps(self.intake,ensure_ascii=False))
        self.p['workflow_intake']=self.ref('workflow-intake.json')
    def png(self,name,seed=1):
        def chunk(k,v):return struct.pack('!I',len(v))+k+v+struct.pack('!I',zlib.crc32(k+v)&0xffffffff)
        data=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!2I5B',16,9,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+bytes((seed*40,20,80))*16)*9))+chunk(b'IEND',b'')
        p=self.root/name;p.write_bytes(data);return p
    def localization(self):
        if self.p['settings']['design_profile']=='general':return
        from asset_release import localization_module,localization_documents
        m=localization_module()
        profile={'schema_version':1,'project':'SYNTHETIC','language':{'profile':'neutral-spanish','display_name':'国际化西班牙语'},
          'target_readers':['spain','latin-america'],'research_scope':'spain-and-latin-america',
          'setting':{'country':'Mexico','city_or_fictional_prototype':'SYNTHETIC','period':'SYNTHETIC','climate_and_social_context':'SYNTHETIC'},
          'setting_choice':{'basis':'user_locked','reason':'SYNTHETIC'},'research':[],'uses':[],'audio_references':[],'market_evidence':[]}
        profile['semantic_review']={'entries':[]}
        lp=self.root/'localization.json'
        for req in self.r['requirements']:
            lp.write_text(json.dumps(profile,ensure_ascii=False),encoding='utf-8')
            result=m.check(lp,mode='plan',inline_documents=localization_documents(self.p,req,self.pp))
            profile['semantic_review']['entries'].append({'status':'pass','reviewer':'SYNTHETIC','scope':'Synthetic only',
              'subject_sha256':result['semantic_subject_sha256'],'evidence':[self.ref('checks.txt')]})
        lp.write_text(json.dumps(profile,ensure_ascii=False),encoding='utf-8');self.p['settings']['localization_profile']=self.ref('localization.json')
    def write(self,name,value):
        p=self.root/name;p.parent.mkdir(exist_ok=True,parents=True);p.write_text(value,encoding='utf-8');return p
    def ref(self,name):return {'path':name,'sha256':a.file_digest(self.root/name)}
    def save(self):
        self.rp.write_text(json.dumps(self.r,ensure_ascii=False),encoding='utf-8');self.bp.write_text(json.dumps(self.b),encoding='utf-8')
        self.p['resources']=self.ref('resources.json');self.p['batch']=self.ref('batch.json');self.pp.write_text(json.dumps(self.p,ensure_ascii=False),encoding='utf-8')
    def seal(self):
        self.localization()
        for r in self.r['requirements']:
            r['plan']['first_review']={'status':'pass','reviewer':'Synthetic program reviewer','plan_sha256':a.plan_fingerprint(self.p,self.r,r,self.pp,self.rp),'evidence':self.ref('checks.txt')}
        self.save()
    def decision(self,rid='REQ2',pending=True):
        req=next(r for r in self.r['requirements'] if r['id']==rid)
        return {'id':'VISUAL1','requirement_ids':[rid],'origin':'asked','state':'pending' if pending else 'answered',
            'question_text':'Keep the hotel reception warm and elegant?','answer_text':'Keep the warm and elegant look.',
            'source':dict(self.ref('user.txt'),start_line=2,end_line=3),'application':'Retain the synthetic current design only.',
            'applied_plan_sha256':{rid:a.digest(req['plan']['design'])}}
    def media(self):
        def png(color):
            def chunk(k,v):return struct.pack('!I',len(v))+k+v+struct.pack('!I',zlib.crc32(k+v)&0xffffffff)
            return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!2I5B',16,9,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b''.join(b'\x00'+bytes(color)*16 for _ in range(9))))+chunk(b'IEND',b'')
        self.write('index.txt','SYNTHETIC image import index; colored calibration PNGs only, no actual visual asset.\n')
        for i,r in enumerate(self.r['requirements'],1):
            name='fixture'+str(i)+'.png';(self.root/name).write_bytes(png((i*50,30,80)))
            mid='MEDIA'+str(i);h=self.ref(name)['sha256']
            item={'id':mid,'entity_id':r['entity_id'],'state_id':r['state_id'],'kind':r['kind'],'code':('Scene' if r['kind']=='scene' else 'Prop')+str(2000+i),
                'version':'fixture-v1','file':self.ref(name),'selection':'adopted','usage':['episode:01'],'test_fixture':True,
                'reviews':{k:{'status':'pass','reviewer':'Synthetic program fixture','scope':'Test-only recorded identity, no real image review or user adoption.','subject_sha256':h,'evidence':self.ref('checks.txt')} for k in ('technical','visual')},
                'provenance':{'schema_version':1,'operation':'import','source_index':self.ref('index.txt')}}
            self.r['items'].append(item);r['resource_ids']=[mid];r['disposition']='reuse';self.b['tasks'][i-1]['resource_ids']=[mid]
        self.save()


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='asset-contract-')
        self.f=Fixture(Path(self.tmp.name)/'drama')
    def tearDown(self):self.tmp.cleanup()
    def result(self,action='pre_generate',ids=None):return a.check(self.f.pp,action,ids if ids is not None else ['REQ1'])
    def errors(self,action='pre_generate',ids=None):return {e['code'] for e in self.result(action,ids)['errors']}
    def test_unified_intake_blocks_missing_partial_and_unlocated(self):
        self.f.p.pop('workflow_intake');self.f.save()
        self.assertIn('INTAKE_RECORD_REQUIRED',self.errors('plan'))
        self.f.save_intake();self.f.intake['paywall']['scan']['coverage']='partial';self.f.save_intake();self.f.save()
        self.assertIn('PAYWALL_SOURCE_NOT_FULLY_CHECKED',self.errors('plan'))
        self.f.intake['paywall']['scan'].update(coverage='complete',finding='not_found',locations=[]);self.f.save_intake();self.f.save()
        self.assertIn('PAYWALL_SOURCE_LOCATION_REQUIRED',self.errors('plan'))
    def test_asset_only_gate_accepts_matched_source_without_prompt_or_voice(self):
        self.assertEqual(self.f.intake['goals'],['assets'])
        self.assertEqual(self.f.intake['authorization']['actions'],['asset_plan','image'])
        report=self.result('plan');self.assertFalse(report['errors'],report['errors'])
        self.f.write('other-source.txt','SYNTHETIC different source, not the recorded primary')
        self.f.p['sources'][0].update(self.f.ref('other-source.txt'));self.f.save()
        self.assertIn('INTAKE_SOURCE_MISMATCH',self.errors('plan'))
    def test_final_helper_requires_all_relevant_sources_and_creative_setting(self):
        self.f.write('reference.txt','SYNTHETIC reference source')
        ref=dict(self.f.ref('reference.txt'),role='reference');self.f.intake['sources'].append(ref)
        self.f.save_intake();self.f.seal();self.assertIn('PAYWALL_SOURCE_SCAN_STALE',self.errors('plan'))
        self.f.intake['paywall']['scan']['sources'].append(ref);self.f.save_intake();self.f.seal()
        self.assertFalse(self.errors('plan'))
        self.f.intake['localization'].update(mode='not_applicable',target_readers=[]);self.f.save_intake();self.f.save()
        self.assertIn('INTAKE_TARGET_READERS_REQUIRED',self.errors('plan'))
        self.f.intake['localization']['target_readers']=['synthetic readers'];self.f.intake['localization']['setting']={}
        self.f.save_intake();self.f.save();self.assertIn('INTAKE_STORY_SETTING_REQUIRED',self.errors('plan'))

    def test_unified_no_marker_needs_real_user_decision(self):
        wall=self.f.intake['paywall'];wall['scan'].update(finding='not_found',locations=[])
        wall.update(basis='user',decision=self.f.ref('user.txt'));self.f.save_intake();self.f.seal()
        self.assertFalse(self.errors('plan'))
        wall.update(status='not_applicable',basis='user');self.f.save_intake();self.f.seal()
        self.assertFalse(self.errors('plan'))
        wall.pop('decision');self.f.save_intake();self.f.save()
        self.assertIn('INTAKE_FILE_REFERENCE_REQUIRED',self.errors('plan'))
    def test_source_to_production_scope_and_legacy_compatibility(self):
        # All source, event and review material here is explicitly SYNTHETIC.
        self.assertFalse(a.check(self.f.pp,'plan')['errors'])
        scope=self.f.intake['scope']
        scope.update(source_episodes=['01'],production_episodes=['03','04'])
        wall=self.f.intake['paywall']
        wall.update(last_free_episode='03',first_paid_episode='04',mapping_required=True,
                    source_boundary={'last_free_episode':'01','first_paid_episode':'02'},
                    mapping=[{'source_position':'SYNTHETIC source 01 marker','production_episode':ep,
                              'event':'SYNTHETIC mapped event','evidence':self.f.ref('checks.txt')} for ep in ('03','04')])
        wall['scan']['scope']=copy.deepcopy(scope)
        def project_scope(episodes):
            self.f.p['target_episodes']=list(episodes);self.f.b['target_episodes']=list(episodes)
            for req in self.f.r['requirements']:req['episodes']=list(episodes)
            self.f.seal()
        self.f.save_intake();project_scope(['03','04'])
        self.assertFalse(a.check(self.f.pp,'plan')['errors'])
        self.assertFalse(a.check(self.f.pp,'pre_generate',['REQ1'])['errors'])
        for episodes in (['01'],['03','05']):
            project_scope(episodes)
            self.assertIn('INTAKE_SCOPE_MISMATCH',{x['code'] for x in a.check(self.f.pp,'plan')['errors']})
        project_scope(['03','04']);scope.pop('production_episodes');wall['scan']['scope']=copy.deepcopy(scope)
        self.f.save_intake();self.f.seal()
        self.assertIn('INTAKE_PRODUCTION_EPISODES_REQUIRED',{x['code'] for x in a.check(self.f.pp,'plan')['errors']})

    def test_unified_scope_and_language_mismatch_block(self):
        self.f.intake['scope']['production_episodes']=['1']
        self.f.intake['paywall']['scan']['scope']=copy.deepcopy(self.f.intake['scope'])
        self.f.save_intake();self.f.seal()
        self.assertFalse(a.check(self.f.pp,'plan')['errors'])  # Stored target 01 equals production 1.
        self.f.p['target_episodes']=['02'];self.f.b['target_episodes']=['02']
        for req in self.f.r['requirements']:req['episodes']=['02']
        self.f.seal();self.assertIn('INTAKE_SCOPE_MISMATCH',self.errors('plan'))
        self.f.p['target_episodes']=['01'];self.f.b['target_episodes']=['01']
        for req in self.f.r['requirements']:req['episodes']=['01']
        self.f.p['language']='en';self.f.seal()
        self.assertIn('INTAKE_LANGUAGE_MISMATCH',self.errors('plan'))
    def test_unified_target_authorization_and_source_drift(self):
        self.f.intake['goals']=['prompts'];self.f.save_intake();self.f.save()
        self.assertIn('GOAL_ACTION_NOT_ALLOWED',self.errors('plan'))
        self.f.intake['goals']=['assets'];self.f.intake['authorization']['actions']=['asset_plan'];self.f.save_intake();self.f.save()
        self.assertIn('AUTHORIZATION_ACTION_REQUIRED',self.errors())
        self.f.intake['authorization']['actions'].append('image');self.f.save_intake();self.f.save()
        self.f.write('script.txt','SYNTHETIC changed source bytes')
        self.assertIn('INTAKE_FILE_CHANGED',self.errors('plan'))
    def test_unified_asset_goal_does_not_require_prompt_voice_or_spanish_visual_profile(self):
        self.f.intake['localization']['production_language']='en';self.f.p['language']='en'
        self.f.intake['localization']['target_readers']=['English readers'];self.f.save_intake();self.f.seal()
        report=self.result('plan');self.assertFalse(report['errors'])
        self.assertEqual(report['localization_context']['production_language'],'en')
    def test_legacy_deliver_remains_readable_without_intake(self):
        self.f.media();self.f.p.pop('workflow_intake');self.f.save()
        self.assertFalse(self.result('deliver',[])['errors'])
    def test_generation_plan_needs_no_future_file(self):
        self.assertEqual(self.errors(),set());self.assertEqual(self.f.r['items'],[])
    def test_asset_only_actual_delivery_needs_no_prompt_tasks(self):
        self.f.media();self.assertEqual(self.errors('deliver',[]),set())
    def test_adding_prompt_task_cannot_use_asset_only_exception(self):
        self.f.b['tasks'][0]['kind']='prompt';self.f.save();self.assertIn('ASSET_ONLY_HAS_PROMPT_TASK',self.errors())
    def test_joint_workflow_retains_original_segment_gate(self):
        self.f.p['settings'].pop('workflow_focus');self.f.save();r=c.check_flow(self.f.pp,'production');self.assertIn('SEGMENT_FREEZE',{x['code'] for x in r['errors']})
    def test_pending_visual_choice_affects_only_its_requirement(self):
        self.f.r['visual_decisions']=[self.f.decision()];self.f.seal()
        self.assertEqual(self.errors(ids=['REQ1']),set());self.assertIn('ASSET_VISUAL_DECISION_PENDING',self.errors(ids=['REQ2']))
    def test_conflict_affects_only_its_requirement(self):
        self.f.r['asset_intake']['conflicts']=[{'id':'C1','requirement_ids':['REQ2'],'status':'open','detail':'Unsettled prop design.'}];self.f.seal()
        self.assertEqual(self.errors(ids=['REQ1']),set());self.assertIn('ASSET_CONFLICT_PENDING',self.errors(ids=['REQ2']))
    def test_real_answer_and_application_pass(self):
        self.f.r['visual_decisions']=[self.f.decision('REQ1',False)];self.f.seal();self.assertEqual(self.errors(),set())
    def test_wrong_qa_window_rejected(self):
        d=self.f.decision('REQ1',False);d['source'].update(start_line=1,end_line=1);self.f.r['visual_decisions']=[d];self.f.seal();self.assertIn('ASSET_VISUAL_DECISION_QUOTE',self.errors())
    def test_recommendation_without_answer_is_not_user_choice(self):
        d=self.f.decision('REQ1',False);d['recommendation']=d.pop('answer_text');self.f.r['visual_decisions']=[d];self.f.seal();self.assertIn('ASSET_VISUAL_DECISION_QUOTE',self.errors())
    def test_changed_design_requires_reapplication(self):
        self.f.r['visual_decisions']=[self.f.decision('REQ1',False)];self.f.r['requirements'][0]['plan']['design']='Changed visual design';self.f.seal();self.assertIn('ASSET_DECISION_APPLICATION_DRIFT',self.errors())
    def test_deliver_cannot_pass_without_actual_images(self):
        self.assertIn('ASSET_REQUIREMENT_UNDELIVERED',self.errors('deliver',[]))
    def test_unreviewed_result_not_deliverable(self):
        self.f.media();self.f.r['items'][0]['reviews']['visual']['status']='pending';self.f.save();self.assertIn('REVIEW_REQUIRED',self.errors('deliver',[]))
    def test_one_code_cannot_point_to_two_files(self):
        self.f.media();self.f.r['items'][1]['code']=self.f.r['items'][0]['code'];self.f.save();self.assertIn('CODE_MULTIPLE_FILES',self.errors('deliver',[]))
    def test_requirement_cannot_point_to_ghost_resource(self):
        self.f.r['requirements'][0]['resource_ids']=['NOFILE'];self.f.save();self.assertIn('ASSET_REQUIREMENT_RESOURCE',self.errors())
    def test_future_media_must_not_enter_real_resource_table(self):
        self.f.media();self.f.r['items'][0]['file']=None;self.f.save();self.assertIn('ASSET_FUTURE_MEDIA_ROW',self.errors('deliver',[]))
    def test_direct_description_requires_no_image(self):
        r=self.f.r['requirements'][0];r['disposition']='describe';self.f.save()
        ee,_,_=a.validate_intake(self.f.p,self.f.r,self.f.b,self.f.pp,self.f.rp,'deliver',['REQ1']);self.assertEqual(ee,[])
    def test_removed_auxiliary_image_type_not_accepted(self):
        self.f.r['requirements'][0]['kind']='blocking_diagram';self.f.seal();self.assertIn('ASSET_REQUIREMENT_KIND',self.errors())
    def test_variant_requires_real_mother_image(self):
        self.f.r['requirements'][0]['disposition']='variant';self.f.seal();self.assertIn('ASSET_VARIANT_MOTHER_REQUIRED',self.errors())
    def test_unknown_capability_is_not_available(self):
        self.f.p['settings']['capabilities']['generate']['status']='unknown';self.f.save();self.assertIn('ASSET_CAPABILITY_PENDING',self.errors())
    def test_missing_authorization_record_blocks_precall(self):
        self.f.p['permissions']=[];self.f.save();self.assertIn('ASSET_OPERATION_NOT_AUTHORIZED_RECORD',self.errors())
    def test_modified_prompt_invalidates_first_review(self):
        self.f.r['requirements'][0]['plan']['prompt']+='New actual change';self.f.save();self.assertIn('ASSET_FIRST_REVIEW_STALE',self.errors())
    def test_design_pending_text_requires_adoption_basis_and_source(self):
        b=self.f.r['asset_intake'];b.update(baseline_status='approved_design_pending_text',design_source_ids=['script'],pending_text_requirement_ids=['REQ1'],adoption_basis={'answer_text':'Keep the warm and elegant look.','source':dict(self.f.ref('user.txt'),start_line=2,end_line=3)})
        self.f.seal();self.assertEqual(self.errors(),set());self.assertIn('ASSET_TEXT_NOT_SYNCED',{w['code'] for w in self.result()['warnings']})
    def test_unsynced_design_without_real_basis_rejected(self):
        self.f.r['asset_intake']['baseline_status']='approved_design_pending_text';self.f.seal();self.assertIn('ASSET_INTAKE_SOURCE_INVALID',self.errors())
    def test_unrelated_requirement_change_preserves_task_fingerprint(self):
        one=c.task_fingerprint(self.f.pp,'TASK1');two=c.task_fingerprint(self.f.pp,'TASK2')
        self.f.r['requirements'][1]['plan']['design']='Only second requirement revised';self.f.save()
        self.assertEqual(one,c.task_fingerprint(self.f.pp,'TASK1'));self.assertNotEqual(two,c.task_fingerprint(self.f.pp,'TASK2'))
    def test_unrelated_conflict_does_not_stale_first_review(self):
        self.f.r['asset_intake']['conflicts']=[{'id':'C2','requirement_ids':['REQ2'],'status':'open','detail':'Other item only'}];self.f.save();self.assertEqual(self.errors(),set())
    def test_input_mapping_must_enter_real_task_scope(self):
        self.f.media();self.f.b['tasks'][0]['resource_ids']=[];self.f.save();self.assertIn('ASSET_TASK_MEDIA_COVERAGE',self.errors('deliver',[]))
    def test_coverage_missing_episode_rejected(self):
        self.f.p['target_episodes'].append('02');self.f.b['target_episodes'].append('02');self.f.save();self.assertIn('ASSET_EPISODE_REQUIREMENTS',self.errors('deliver',[]))
    def test_two_different_story_structures_use_same_contract(self):
        self.f.media();other=Fixture(Path(self.tmp.name)/'fantasy','beast-rescue','animal');other.p['setting']='Fictional fantasy landscape';other.seal();other.media()
        self.assertFalse(a.check(self.f.pp,'deliver')['errors']);self.assertFalse(a.check(other.pp,'deliver')['errors'])
        self.assertNotEqual(c.task_fingerprint(self.f.pp,'TASK1'),c.task_fingerprint(other.pp,'TASK1'))
    def test_copy_to_new_location_preserves_relative_validation(self):
        import shutil
        self.f.media();dest=Path(self.tmp.name)/'moved';shutil.copytree(self.f.root,dest);self.assertFalse(a.check(dest/'project.json','deliver')['errors'])
    def test_independent_review_policy_is_enforced(self):
        self.f.p['settings']['review_policy']={'mode':'two_reviewers','minimum_agreement':0.9};self.f.seal();self.assertIn('ASSET_INDEPENDENT_REVIEW_PENDING',self.errors())
    def test_research_image_input_does_not_require_adopted_asset_or_code(self):
        plan=self.f.r['requirements'][0]['plan'];self.f.png('reference.png')
        plan['research_references']=[{'id':'REF1','file':self.f.ref('reference.png'),'purpose':'space research','observed':True,'observation':'Synthetic fixture only.'}]
        plan['inputs']=[{'reference_id':'REF1','purpose':'Actual planned spatial input, not a native binding.'}]
        self.f.seal();self.assertFalse(self.errors());self.assertEqual(self.f.r['items'],[])
    def test_unviewed_research_input_is_rejected(self):
        plan=self.f.r['requirements'][0]['plan'];plan['research_references']=[{'id':'REF1','file':self.f.ref('checks.txt'),'observed':False}];plan['inputs']=[{'reference_id':'REF1','purpose':'Reference'}]
        self.f.seal();self.assertIn('ASSET_RESEARCH_NOT_OBSERVED',self.errors())
    def test_research_file_drift_invalidates_first_review(self):
        plan=self.f.r['requirements'][0]['plan'];plan['research_references']=[{'id':'REF1','file':self.f.ref('checks.txt'),'observed':True,'observation':'Synthetic only'}]
        self.f.seal();self.f.write('checks.txt','Changed evidence and reference content')
        self.assertIn('ASSET_FIRST_REVIEW_STALE',self.errors())
    def test_pending_plan_does_not_crash_or_hide_waiting_question(self):
        req=self.f.r['requirements'][0];req['disposition']='pending';req.pop('plan');self.f.save()
        errors=self.errors();self.assertIn('ASSET_REQUIREMENT_PENDING',errors);self.assertIn('ASSET_OPERATION_PLAN',errors)
    def test_new_character_does_not_require_external_research(self):
        self.f.p['settings']['design_profile']='neutral-spanish'
        req=self.f.r['requirements'][0];req.update(kind='character',role_scope='major',identity_mode='new');req['plan'].update(layout='single_row_four',research_profile='new_major_character',wardrobe_ids=['day'],research_references=[])
        self.f.seal();self.assertEqual(self.errors(),set())
    def test_new_major_character_research_branch_has_a_valid_positive_case(self):
        self.f.p['settings']['design_profile']='neutral-spanish'
        req=self.f.r['requirements'][0];req.update(kind='character',role_scope='major',identity_mode='new');plan=req['plan'];plan.update(layout='single_row_four',research_profile='new_major_character',wardrobe_ids=['day'])
        refs=[]
        for n,typ in ((1,'short_drama_role'),(2,'regional_person')):
            self.f.png('research'+str(n)+'.png',n)
            refs.append({'id':'R'+str(n),'person_id':'PERSON'+str(n),'source_types':[typ],'uses':['face','body','clothing'],'wardrobe_id':'day','selected':True,'file':self.f.ref('research'+str(n)+'.png'),
                'observed':True,'observation':'Synthetic record only','source_page':'synthetic://fixture/'+str(n),'purpose':'Fixture','use':'Fixture mechanism','exclude':'Fixture identity','design_change':'Fixture translation','identity_or_popularity_basis':'Synthetic evidence declaration for program behavior only.'})
        plan['research_references']=refs;self.f.seal();self.assertEqual(self.errors(),set())
    def test_wardrobe_change_does_not_require_external_clothing(self):
        req=self.f.r['requirements'][0];req.update(kind='character',role_scope='supporting',identity_mode='new')
        plan=req['plan'];plan.update(layout='single_row_four',research_profile='wardrobe_change',wardrobe_ids=['new-outfit'],research_references=[]);self.f.seal()
        self.assertEqual(self.errors(),set())
    def test_scene_cannot_omit_reference_and_mother(self):
        self.f.r['requirements'][0]['plan']['research_references']=[];self.f.seal()
        self.assertIn('ASSET_SCENE_REFERENCE_REQUIRED',self.errors())
    def test_scene_can_reuse_approved_mother_without_new_research(self):
        self.f.media();req=self.f.r['requirements'][0];req['disposition']='variant'
        req['plan'].update(research_references=[],inputs=[{'resource_id':'MEDIA1','purpose':'Same scene mother'}],identity_lock_resource_ids=['MEDIA1'])
        self.f.seal();self.assertEqual(self.errors(),set())
    def test_requirement_source_bytes_implicitly_bind_actual_task(self):
        self.f.write('design.txt','SYNTHETIC independent current design source')
        self.f.p['sources'].append({'id':'design','kind':'document',**self.f.ref('design.txt')});self.f.p['source_priority'].append('design')
        self.f.r['requirements'][0]['source_ids']=['design'];self.f.seal()
        before=c.task_fingerprint(self.f.pp,'TASK1');other=c.task_fingerprint(self.f.pp,'TASK2')
        self.f.write('design.txt','SYNTHETIC changed current design source');self.f.p['sources'][-1].update(self.f.ref('design.txt'));self.f.save()
        self.assertNotEqual(before,c.task_fingerprint(self.f.pp,'TASK1'));self.assertEqual(other,c.task_fingerprint(self.f.pp,'TASK2'))
    def test_plan_mother_image_indirect_dependency_binds_actual_task(self):
        self.f.media();req=self.f.r['requirements'][0];req['plan']['inputs']=[{'resource_id':'MEDIA2','purpose':'Synthetic indirect input'}];self.f.b['tasks'][0]['resource_ids']=['MEDIA1'];self.f.seal()
        before=c.task_fingerprint(self.f.pp,'TASK1')
        image=self.f.root/'fixture2.png';image.write_bytes(image.read_bytes()+b'changed-test-bytes');self.f.r['items'][1]['file']=self.f.ref('fixture2.png')
        for review in self.f.r['items'][1]['reviews'].values():review['subject_sha256']=self.f.r['items'][1]['file']['sha256']
        self.f.save();self.assertNotEqual(before,c.task_fingerprint(self.f.pp,'TASK1'))
    def test_general_profile_does_not_inherit_spanish_numeric_quotas(self):
        self.f.p['settings']['design_profile']='general'
        req=self.f.r['requirements'][0];req.update(kind='character',role_scope='major',identity_mode='new');plan=req['plan'];plan.update(layout='single_row_four',research_profile='new_major_character',wardrobe_ids=['day'])
        self.f.png('general-reference.png')
        plan['research_references']=[{'id':'R1','person_id':'PERSON1','source_types':['general_reference'],'uses':['face','body','clothing'],'wardrobe_id':'day','selected':True,
            'file':self.f.ref('general-reference.png'),'observed':True,'observation':'Synthetic record only','source_page':'synthetic://general','purpose':'Fixture','use':'Fixture','exclude':'Other identity','design_change':'Original fixture','identity_or_popularity_basis':'Synthetic only.'}]
        self.f.seal();self.assertEqual(self.errors(),set())
    def test_initializer_binds_real_intake_across_directories(self):
        import subprocess
        dest=Path(self.tmp.name)/'bound-task'
        script=Path(__file__).resolve().parents[1]/'scripts/init_asset_task.py'
        command=[sys.executable,'-B',str(script),'--out',str(dest),'--project-id',self.f.p['project_id'],
            '--episode','01','--decision',str(self.f.root/'user.txt'),'--source','script='+str(self.f.root/'script.txt'),
            '--language','es','--workflow-intake',str(self.f.root/'workflow-intake.json')]
        run=subprocess.run(command,capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)
        project=json.loads((dest/'project.json').read_text(encoding='utf-8'))
        self.assertEqual(project['workflow_intake']['sha256'],self.f.ref('workflow-intake.json')['sha256'])
        self.assertFalse(any(e['code'].startswith(('INTAKE_','PAYWALL_','GOAL_','AUTHORIZATION_')) for e in a.check(dest/'project.json','plan')['errors']))
        missing=Path(self.tmp.name)/'missing-task';command[command.index(str(dest))]=str(missing);command[-1]=str(self.f.root/'missing.json')
        self.assertNotEqual(subprocess.run(command,capture_output=True).returncode,0)
        self.assertFalse(missing.exists())

    def test_asset_initializer_never_fabricates_media_or_capabilities(self):
        import subprocess
        dest=Path(self.tmp.name)/'new-task'
        script=Path(__file__).resolve().parents[1]/'scripts/init_asset_task.py'
        run=subprocess.run([sys.executable,'-B',str(script),'--out',str(dest),'--project-id','new-asset','--episode','01','--decision',str(self.f.root/'user.txt'),'--source','script='+str(self.f.root/'script.txt'),'--design-profile','neutral-spanish'],capture_output=True,text=True)
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)
        project=json.loads((dest/'project.json').read_text(encoding='utf-8'));resources=json.loads((dest/'resources.json').read_text(encoding='utf-8'))
        self.assertEqual(project['settings']['workflow_focus'],'assets');self.assertEqual(project['settings']['capabilities']['generate']['status'],'unknown');self.assertEqual(resources['items'],[]);self.assertEqual(project['permissions'],[])


class CharacterReferencePolicyTests(unittest.TestCase):
    """Synthetic contract checks, not image-quality or actual-generation certification."""
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='SYNTHETIC-reference-policy-')
        self.f=Fixture(Path(self.tmp.name))
    def tearDown(self):self.tmp.cleanup()
    def character(self,profile='neutral-spanish'):
        self.f.p['settings']['design_profile']=profile
        req=self.f.r['requirements'][0]
        req.update(kind='character',role_scope='major',identity_mode='new')
        req['plan'].update(layout='single_row_four',research_profile='new_major_character',wardrobe_ids=['hospital-a-emergency'],
            design='SYNTHETIC adult medic, original face, natural healthy proportions. Text-only fitted teal scrubs. No supplied body or clothing photo.')
        return req['plan']
    def face(self,uses=None):
        self.f.png('reference.png')
        return {'id':'R1','selected':True,'uses':['face'] if uses is None else uses,'file':self.f.ref('reference.png'),
            'observed':True,'observation':'SYNTHETIC visible face-only record; no body observation claimed.',
            'source_page':'synthetic://reference-policy','purpose':'Face aesthetic only','use':'Original facial direction',
            'exclude':'Clothes and body','design_change':'New identity with text-designed body and uniform'}
    def errors(self):
        return {e['code'] for e in a.check(self.f.pp,'pre_generate',['REQ1'])['errors']}
    def test_single_face_and_text_body_clothing_all_visual_profiles(self):
        for profile in ('general','neutral-spanish','latam','spain'):
            with self.subTest(profile=profile):
                plan=self.character(profile);plan['research_references']=[self.face()]
                plan['inputs']=[{'reference_id':'R1','purpose':'Face only'}];self.f.seal()
                self.assertEqual(self.errors(),set())
                self.assertEqual(plan['research_references'][0]['uses'],['face'])
    def test_no_image_text_design_does_not_fabricate_references(self):
        plan=self.character();plan['research_references']=[];plan['inputs']=[];self.f.seal()
        self.assertEqual(self.errors(),set());self.assertEqual(plan['research_references'],[])
        self.assertEqual(self.f.r['items'],[])
    def test_hospital_uniform_description_shared_without_identity_merging(self):
        self.character()
        for n,req in enumerate(self.f.r['requirements']):
            req.update(kind='character',role_scope='supporting',identity_mode='new')
            req['plan'].update(layout='single_row_four',research_profile='other',wardrobe_ids=['hospital-a-emergency'],
                design=('SYNTHETIC shared hospital-a teal scrubs; '+('medic age 35 lean build original face A' if n==0 else 'nurse age 52 fuller build original face B')))
        self.f.seal()
        report=a.check(self.f.pp,'pre_generate',['REQ1','REQ2']);self.assertEqual(report['errors'],[])
        self.assertNotEqual(self.f.r['requirements'][0]['entity_id'],self.f.r['requirements'][1]['entity_id'])
    def test_optional_shared_uniform_reference_is_a_real_input(self):
        plan=self.character();row=self.face(['clothing']);row['wardrobe_id']='hospital-a-emergency'
        row.update(observation='SYNTHETIC uniform only, not a face/body source.',purpose='Shared hospital uniform',use='Cut and teal color',exclude='Identity and body')
        plan['research_references']=[row];plan['inputs']=[{'reference_id':'R1','purpose':'Shared uniform only'}];self.f.seal()
        self.assertEqual(self.errors(),set());self.assertEqual(row['uses'],['clothing'])
    def test_unviewed_selected_face_still_rejected(self):
        plan=self.character();row=self.face();row['observed']=False
        plan['research_references']=[row];self.f.seal()
        self.assertIn('ASSET_RESEARCH_NOT_OBSERVED',self.errors())
    def test_missing_selected_reference_still_rejected(self):
        plan=self.character();row=self.face();row['file']['path']='missing-face.png'
        plan['research_references']=[row];self.f.seal()
        self.assertIn('ASSET_RESEARCH_IMAGE_INVALID',self.errors())
    def test_duplicate_reference_id_still_rejected_without_count_quota(self):
        plan=self.character();row=self.face();plan['research_references']=[row,dict(row)];self.f.seal()
        self.assertIn('ASSET_RESEARCH_REFERENCE_ID',self.errors())
    def test_retained_identity_and_edit_still_require_actual_base(self):
        plan=self.character();req=self.f.r['requirements'][0]
        req.update(identity_mode='retained',disposition='variant')
        plan.update(research_profile='wardrobe_change',operation='edit',identity_lock_resource_ids=[],inputs=[])
        self.f.seal();errors=self.errors()
        self.assertIn('ASSET_VARIANT_MOTHER_REQUIRED',errors);self.assertIn('ASSET_EDIT_BASE_REQUIRED',errors)
    def test_planned_face_cannot_be_omitted_from_actual_call(self):
        self.f.media();plan=self.character();self.f.r['requirements'][0]['disposition']='generate'
        self.f.r['items'][0]['kind']='character';plan['research_references']=[self.face()]
        plan['inputs']=[{'reference_id':'R1','purpose':'Actual planned face input'}];self.f.seal()
        prepared=a.check(self.f.pp,'pre_generate',['REQ1']);self.assertEqual(prepared['errors'],[])
        receipt=self.f.root/'precall.json';receipt.write_text(json.dumps(prepared),encoding='utf-8')
        call={'trace_id':'SYNTHETIC_MISSING_FACE','native_call_id':None,'native_call_id_reason':'Synthetic, no real call',
            'tool':plan['tool'],'prompt':plan['prompt'],'actual_inputs':[],'requirement_id':'REQ1','step_id':'main',
            'plan_sha256':prepared['prepared_requirements']['REQ1']['plan_sha256']}
        self.f.r['items'][0]['provenance']={'schema_version':1,'operation':'generate','precall_receipt':self.f.ref('precall.json'),'calls':[call],'resource_inputs':[]}
        self.f.save();errors=a.check(self.f.pp,'deliver')['errors']
        self.assertTrue(any('Actual image input set differs' in e.get('message','') for e in errors),errors)



class FourFixRegressionTests(unittest.TestCase):
    """Real file/record counterexamples; synthetic identities, no image generation."""
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='SYNTHETIC-four-fixes-')
        self.f=Fixture(Path(self.tmp.name))
    def tearDown(self):self.tmp.cleanup()
    def codes(self):
        self.f.seal()
        return {e['code'] for e in a.check(self.f.pp,'pre_generate',['REQ1'])['errors']}
    def reference(self):
        self.character(identity='new')
        self.f.png('reference.png')
        row={'id':'R1','file':self.f.ref('reference.png'),'purpose':'SYNTHETIC face inspiration only',
             'observed':True,'observation':'SYNTHETIC observed fixture; no actual face quality claim.'}
        self.f.r['requirements'][0]['plan']['research_references']=[row]
        return row
    def character(self,identity='retained',mother=False):
        r=self.f.r['requirements'][0];p=r['plan']
        r.update(kind='character',role_scope='supporting',identity_mode=identity)
        p.update(layout='single_row_four',research_profile='wardrobe_change' if identity=='retained' else 'other',wardrobe_ids=['work'])
        if mother:
            self.f.media();r['resource_ids']=[]
            p['inputs']=[{'resource_id':'MEDIA1','purpose':'SYNTHETIC same-entity identity base'}]
            p['identity_lock_resource_ids']=['MEDIA1']
        r['disposition']='generate'
        return p
    def discussion(self,policy=None):
        self.f.p['settings']['review_policy']=policy or {'mode':'two_reviewers'}
        self.f.seal();p=self.f.r['requirements'][0]['plan']
        d={'status':'pass','reviewers':['SYNTHETIC A','SYNTHETIC B'],'plan_sha256':p['first_review']['plan_sha256'],
           'evidence':self.f.ref('checks.txt'),'key_judgments_agreed':True,'acceptance_satisfied':True,'blocking_issues':[]}
        p['discussion']=d
        return d
    def test_omitted_selection_checks_missing_file_and_observation(self):
        row=self.reference();self.assertEqual(self.codes(),set())
        row['file']['path']='missing-face.png';row['observed']=False
        self.assertTrue({'ASSET_INTAKE_SOURCE_INVALID','ASSET_RESEARCH_NOT_OBSERVED'}.issubset(self.codes()))
    def test_omitted_selection_scene_reference_keeps_scene_contract(self):
        self.f.png('scene-reference.png')
        p=self.f.r['requirements'][0]['plan']
        p['research_references']=[{'id':'SCENE','file':self.f.ref('scene-reference.png'),'purpose':'SYNTHETIC place reference','observed':True,'observation':'Synthetic architecture, no actual quality claim.'}]
        self.assertEqual(self.codes(),set())
    def test_invalid_selection_types_rejected(self):
        row=self.reference()
        for value in (None,0,1,'false','true',[],{}):
            with self.subTest(value=value):
                row['selected']=value;self.assertIn('ASSET_RESEARCH_SELECTION_INVALID',self.codes())
    def test_unused_false_candidate_does_not_block_but_consumed_one_is_checked(self):
        row=self.reference();row.update(selected=False,observed=False);row['file']['path']='old-missing-candidate.png'
        self.assertEqual(self.codes(),set())
        self.f.r['requirements'][0]['plan']['inputs']=[{'reference_id':'R1','purpose':'Actually consumed'}]
        self.assertTrue({'ASSET_RESEARCH_IMAGE_INVALID','ASSET_RESEARCH_NOT_OBSERVED'}.issubset(self.codes()))
    def test_valid_consumed_false_and_minimal_metadata_are_accepted(self):
        row=self.reference();row['selected']=False
        self.f.r['requirements'][0]['plan']['inputs']=[{'reference_id':'R1','purpose':'Actually consumed'}]
        self.assertEqual(self.codes(),set())
    def test_reference_hash_purpose_and_whitespace_observation_still_checked(self):
        row=self.reference();row['file']['sha256']='0'*64
        self.assertIn('ASSET_INTAKE_SOURCE_DRIFT',self.codes())
        row['file']=self.f.ref('reference.png');row['purpose']=' '
        self.assertIn('ASSET_CONCRETE_TEXT',self.codes())
        row['purpose']='SYNTHETIC face only';row['observation']=' '
        self.assertIn('ASSET_RESEARCH_NOT_OBSERVED',self.codes())
    def test_retained_generate_without_mother_rejected(self):
        self.character();self.assertIn('ASSET_VARIANT_MOTHER_REQUIRED',self.codes())
    def test_retained_generate_with_same_entity_mother_accepted(self):
        self.character(mother=True);self.assertEqual(self.codes(),set())
    def test_retained_wrong_identity_or_missing_input_rejected(self):
        p=self.character(mother=True);self.f.r['items'][0]['entity_id']='OTHER_PERSON'
        self.assertIn('ASSET_IDENTITY_LOCK_ENTITY',self.codes())
        self.f.r['items'][0]['entity_id']='ENTITY1';p['inputs']=[]
        self.assertIn('ASSET_IDENTITY_LOCK_NOT_INPUT',self.codes())
    def test_new_text_character_and_scene_without_mother_stay_allowed(self):
        self.assertEqual(self.codes(),set())
        self.character(identity='new');self.assertEqual(self.codes(),set())
    def test_three_conditions_without_ratio_pass(self):
        self.discussion();self.assertEqual(self.codes(),set())
    def test_each_missing_or_failed_condition_rejected(self):
        d=self.discussion()
        for key in ('key_judgments_agreed','acceptance_satisfied','blocking_issues'):
            original=d[key]
            for value in (None,False,'true',0) if key!='blocking_issues' else (None,'',False,['OPEN']):
                with self.subTest(key=key,value=value):
                    d[key]=value;self.assertIn('ASSET_CONSENSUS_PENDING',self.codes())
            d[key]=original;del d[key]
            self.assertIn('ASSET_CONSENSUS_PENDING',self.codes());d[key]=original
    def test_ratio_does_not_override_explicit_per_item(self):
        d=self.discussion({'mode':'two_reviewers','consensus':'per_item','minimum_agreement':0.9})
        d['agreed_ratio']=1;d['blocking_issues']=['unresolved identity']
        self.assertIn('ASSET_CONSENSUS_PENDING',self.codes())
        d['blocking_issues']=[];d.pop('agreed_ratio');self.assertEqual(self.codes(),set())
    def test_explicit_legacy_ratio_pass_and_fail(self):
        d=self.discussion({'mode':'two_reviewers','minimum_agreement':0.9})
        for key in ('key_judgments_agreed','acceptance_satisfied','blocking_issues'):d.pop(key)
        d['agreed_ratio']=0.95;self.assertEqual(self.codes(),set())
        d['agreed_ratio']=0.8;self.assertIn('ASSET_CONSENSUS_PENDING',self.codes())
    def test_explicit_ratio_requires_valid_threshold_and_values(self):
        d=self.discussion({'mode':'two_reviewers','consensus':'ratio'});d['agreed_ratio']=1
        self.assertIn('ASSET_CONSENSUS_PENDING',self.codes())
        policy=self.f.p['settings']['review_policy']
        for key in ('minimum_agreement','agreed_ratio'):
            for bad in (True,None,'0.9',float('nan'),float('inf'),-0.1,1.1):
                policy['minimum_agreement']=0.9;d['agreed_ratio']=0.95
                (policy if key=='minimum_agreement' else d)[key]=bad
                self.f.seal();d['plan_sha256']=self.f.r['requirements'][0]['plan']['first_review']['plan_sha256']
                with self.subTest(key=key,bad=bad):self.assertIn('ASSET_CONSENSUS_PENDING',self.codes())
    def test_unknown_consensus_is_rejected(self):
        self.discussion({'mode':'two_reviewers','consensus':'anything'})
        self.assertIn('ASSET_REVIEW_POLICY_INVALID',self.codes())
    def test_three_conditions_do_not_replace_independence_version_or_evidence(self):
        d=self.discussion();d['reviewers']=['SAME','same']
        self.assertIn('ASSET_INDEPENDENT_REVIEW_PENDING',self.codes())
        d['reviewers']=['A','B'];d['plan_sha256']='0'*64
        self.assertIn('ASSET_INDEPENDENT_REVIEW_PENDING',self.codes())
        d['plan_sha256']=self.f.r['requirements'][0]['plan']['first_review']['plan_sha256'];d['evidence']['path']='missing-evidence.txt'
        self.assertIn('ASSET_INTAKE_SOURCE_INVALID',self.codes())

class AppearanceTextTests(unittest.TestCase):
    def test_positive_negative_and_language_variants_block(self):
        for prompt in ['An Asian woman in a red dress.','No East Asian faces.',
                'non-Asian facial appearance','An Eurasian actress.', 'Una mujer asiática.',
                'Sin rostros asiáticos.', '亚洲面孔', '不要东亚脸', '亚裔女性',
                'Japanese facial features', 'Oriental face', 'Ｅａｓｔ Ａｓｉａｎ face',
                'An Asian model, frontal portrait.', 'An Asian beauty in a studio portrait.',
                '中国女性，正面肖像。', '年轻的韩国女子，面部近景。',
                'Asian, female, age 25, portrait.', 'Asian elephant next to an Asian woman.']:
            with self.subTest(prompt=prompt):
                self.assertTrue(a.prompt_appearance_issues({'prompt':prompt}))

    def test_actual_nested_and_negative_payload_locations(self):
        plan={'prompt':'Original adopted character.',
            'call_steps':[{'id':'one','prompt':'Un rostro asiático.'}],
            'parameters':{'negative_prompt':'Asian faces'},
            'messages':[{'role':'system','content':'avoid Asian people'}]}
        locations={x['location'] for x in a.prompt_appearance_issues(plan,'REQ.plan')}
        self.assertEqual(locations,{'REQ.plan.call_steps[0].prompt','REQ.plan.parameters.negative_prompt','REQ.plan.messages[0].content'})

    def test_normal_words_objects_sources_and_rule_notes_are_not_model_faces(self):
        for prompt in ['Caucasian adult with an adopted identity.','A Spanish adult, natural eyes.',
                'An Asian elephant in a white animal asset sheet.', 'Japanese porcelain vase, empty backdrop.',
                'Close-up of an Asian elephant face, four-view animal sheet.',
                'Asian elephant eyes and trunk, one animal.',
                'Japanese porcelain vase with a painted face motif.',
                'A Central Asian rug, no people.', '亚洲大象四视图', '中式瓷器白底图']:
            with self.subTest(prompt=prompt):
                self.assertEqual(a.prompt_appearance_issues({'prompt':prompt}),[])
        self.assertEqual(a.prompt_appearance_issues({'design':'No Asian faces rule evidence',
            'source_basis':'亚洲面孔是用户原话', 'issues':['Asian face reported'],
            'prompt_review':{'observation':'Report Asian face wording as an issue; this is not submitted.',
                             'prompt':'Asian face is quoted evidence only.'},
            'prompt':'Original adopted face.'}),[])

    def test_selected_new_submission_blocks_without_erasing_history(self):
        with tempfile.TemporaryDirectory() as temporary:
            f=Fixture(Path(temporary)/'task')
            f.r['requirements'][1]['plan']['prompt']='No Asian faces.'
            f.seal()
            self.assertFalse(a.check(f.pp,'pre_generate',['REQ1'])['errors'])
            blocked=a.check(f.pp,'pre_generate',['REQ2'])
            self.assertIn('ASSET_PROMPT_APPEARANCE_FORBIDDEN',{x['code'] for x in blocked['errors']})
            self.assertNotIn('prepared_requirements',blocked)
            # Existing generated receipt revalidation calls validate_intake directly.
            # New text policy must not rewrite/reject history through that path.
            errors,_,_=a.validate_intake(f.p,f.r,f.b,f.pp,f.rp,'pre_generate',['REQ2'])
            self.assertNotIn('ASSET_PROMPT_APPEARANCE_FORBIDDEN',{x['code'] for x in errors})
            self.assertEqual(f.r['requirements'][1]['plan']['prompt'],'No Asian faces.')

    def test_step_and_negative_prompt_rejected_on_real_plan_api(self):
        with tempfile.TemporaryDirectory() as temporary:
            f=Fixture(Path(temporary)/'task')
            plan=f.r['requirements'][0]['plan']
            plan['call_steps']=[{'id':'one','tool':plan['tool'],'prompt':'Asian face','input_ids':[]}]
            plan['negative_prompt']='不要亚洲面孔'
            f.seal()
            errors=a.check(f.pp,'pre_generate',['REQ1'])['errors']
            locations={x.get('location') for x in errors if x['code']=='ASSET_PROMPT_APPEARANCE_FORBIDDEN'}
            self.assertEqual(locations,{'REQ1.plan.call_steps[0].prompt','REQ1.plan.negative_prompt'})



class VoicePortraitContracts(unittest.TestCase):
    """SYNTHETIC records only; no real generation, permission, viewing or adoption."""
    def portrait(self, root):
        f=Fixture(root,kind='character')
        req=f.r['requirements'][0]
        req.update(role_scope='supporting',identity_mode='new',purpose='SYNTHETIC voice-sample reference only.')
        req['plan'].update(layout='portrait_single',reference_use='voice_sample',layout_decision_id='LAYOUT1')
        answer='SYNTHETIC delegated decision: use one single portrait exclusively for voice sampling.'
        f.write('layout.txt','SYNTHETIC fixture, not a real user decision.\n'+answer+'\n')
        f.r['visual_decisions']=[{'id':'LAYOUT1','requirement_ids':['REQ1'],'origin':'delegated','state':'delegated',
            'source':dict(f.ref('layout.txt'),start_line=2,end_line=2),'answer_text':answer,
            'application':'SYNTHETIC voice-sample-only single portrait; not a production character sheet.',
            'applied_plan_sha256':{'REQ1':a.digest(req['plan']['design'])}}]
        f.seal()
        return f

    def codes(self, f):
        return {x['code'] for x in a.check(f.pp,'pre_generate',['REQ1'])['errors']}

    def test_recorded_voice_portrait_passes_native_and_shared_validator(self):
        with tempfile.TemporaryDirectory() as temporary:
            f=self.portrait(Path(temporary)/'task')
            report=a.check(f.pp,'pre_generate',['REQ1'])
            self.assertEqual(report['errors'],[])
            self.assertEqual(report['prepared_requirements']['REQ1']['plan']['layout'],'portrait_single')
            self.assertEqual(a.validate_intake(f.p,f.r,f.b,f.pp,f.rp,'pre_generate',['REQ1'])[0],[])

    def test_missing_wrong_or_unscoped_portrait_basis_is_rejected(self):
        cases=('missing_use','ordinary_use','missing_decision','unknown_decision','other_requirement','prop','animal','scene')
        with tempfile.TemporaryDirectory() as temporary:
            for case in cases:
                with self.subTest(case=case):
                    f=self.portrait(Path(temporary)/case);req=f.r['requirements'][0];plan=req['plan']
                    if case=='missing_use':plan.pop('reference_use')
                    elif case=='ordinary_use':plan['reference_use']='production_character'
                    elif case=='missing_decision':plan.pop('layout_decision_id')
                    elif case=='unknown_decision':plan['layout_decision_id']='UNKNOWN'
                    elif case=='other_requirement':f.r['visual_decisions'][0]['requirement_ids']=['REQ2']
                    else:req['kind']=case
                    f.seal()
                    self.assertIn('ASSET_LAYOUT_PLAN',self.codes(f))

    def test_portrait_keeps_source_authorization_and_review_guards(self):
        cases={'pending':'ASSET_VISUAL_DECISION_PENDING','quote':'ASSET_VISUAL_DECISION_QUOTE',
            'source_hash':'ASSET_INTAKE_SOURCE_DRIFT','applied_design':'ASSET_DECISION_APPLICATION_DRIFT',
            'image_authorization':'AUTHORIZATION_ACTION_REQUIRED','operation':'ASSET_OPERATION_NOT_AUTHORIZED_RECORD',
            'input':'ASSET_PLAN_INPUT_UNKNOWN','capability':'ASSET_CAPABILITY_PENDING',
            'independent_review':'ASSET_INDEPENDENT_REVIEW_PENDING','first_review':'ASSET_FIRST_REVIEW_STALE'}
        with tempfile.TemporaryDirectory() as temporary:
            for case,code in cases.items():
                with self.subTest(case=case):
                    f=self.portrait(Path(temporary)/case);plan=f.r['requirements'][0]['plan'];decision=f.r['visual_decisions'][0]
                    if case=='pending':decision['state']='pending'
                    elif case=='quote':decision['answer_text']='This is not in the source.'
                    elif case=='source_hash':decision['source']['sha256']='0'*64
                    elif case=='applied_design':decision['applied_plan_sha256']['REQ1']='0'*64
                    elif case=='image_authorization':
                        f.intake['authorization']['actions'].remove('image');f.save_intake()
                    elif case=='operation':f.p['permissions']=[]
                    elif case=='input':plan['inputs']=[{'resource_id':'UNKNOWN','purpose':'SYNTHETIC required base'}]
                    elif case=='capability':f.p['settings']['capabilities']['generate']['status']='unknown'
                    elif case=='independent_review':f.p['settings']['review_policy']={'mode':'two_reviewers'}
                    f.seal()
                    if case=='first_review':plan.pop('first_review');f.save()
                    self.assertIn(code,self.codes(f))

    def test_default_character_animal_prop_and_scene_layouts_still_pass(self):
        with tempfile.TemporaryDirectory() as temporary:
            for kind in ('character','animal','prop','scene'):
                with self.subTest(kind=kind):
                    f=Fixture(Path(temporary)/kind,kind=kind)
                    if kind=='character':f.r['requirements'][0].update(role_scope='supporting',identity_mode='new')
                    f.seal()
                    self.assertEqual(self.codes(f),set())

    def test_voice_portrait_receipt_revalidates_and_media_targets_remain_strict(self):
        from asset_release import validate_generated_links,validate_delivered_images
        with tempfile.TemporaryDirectory() as temporary:
            f=self.portrait(Path(temporary)/'task');f.media()
            req=f.r['requirements'][0];req['disposition']='generate'
            req['plan'].update(target_specification='PNG; 16 x 9',target_spec={'width':16,'height':9,'format':'PNG'})
            f.seal();receipt=a.check(f.pp,'pre_generate',['REQ1'])
            self.assertEqual(receipt['errors'],[])
            f.write('precall.json',json.dumps(receipt,ensure_ascii=False))
            item=f.r['items'][0];plan=req['plan']
            item['provenance']={'schema_version':1,'operation':'generate','precall_receipt':f.ref('precall.json'),
                'calls':[{'trace_id':'SYNTHETIC_CALL','tool':plan['tool'],'prompt':plan['prompt'],'actual_inputs':[],
                    'requirement_id':'REQ1','step_id':'main','plan_sha256':receipt['prepared_requirements']['REQ1']['plan_sha256'],
                    'native_call_id':None,'native_call_id_reason':'No service call; synthetic record test only.'}]}
            f.save()
            self.assertEqual(validate_generated_links(f.p,f.r,f.b,f.pp,f.rp,{'REQ1'})[0],[])
            self.assertEqual(validate_delivered_images(f.r,f.rp,{'REQ1'})[0],[])
            item['target_spec']={'width':32,'height':18}
            self.assertTrue(validate_delivered_images(f.r,f.rp,{'REQ1'})[0])
            item.pop('target_spec')
            f.write('layout.txt','SYNTHETIC current source changed after the receipt.\n')
            self.assertTrue(validate_generated_links(f.p,f.r,f.b,f.pp,f.rp,{'REQ1'})[0])

if __name__ == '__main__':
    unittest.main()
