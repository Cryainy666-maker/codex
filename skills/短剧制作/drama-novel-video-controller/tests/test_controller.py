import importlib.util
import copy
import contextlib
import json
import os
import subprocess
import shutil
import shlex
import struct
import sys
import wave
import zlib
from pathlib import Path
import tempfile
import unittest
from unittest import mock

SCRIPT=Path(__file__).resolve().parents[1]/'scripts'/'controller.py'
spec=importlib.util.spec_from_file_location('controller',SCRIPT); c=importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
c.ACTIVE_CONFIG=c.load_config(Path.cwd())

def synthetic_intake(root, project_id, source, goals=None, source_kind='novel', actions=None, paywall=None):
    goals=goals or ['final']; actions=actions or ['analyze','localize','script','asset_plan','image','prompt','voice','binding','video','hd','post','finalize']
    record={'protocol':'workflow-intake/1','project_id':project_id,'source_kind':source_kind,
            'sources':[dict(source,role='primary')], 'scope':{'description':'SYNTHETIC TEST ONLY'},'goals':goals,
            'localization':{'mode':'not_applicable','production_language':'es','decision':source,'accent':'synthetic','target_readers':['synthetic'],'setting':{'country':'fictional','period':'synthetic'}},
            'paywall':paywall or {'status':'not_applicable','basis':'user','decision':source},
            'authorization':{'actions':actions,'evidence':source}}
    path=root/'downloads'/'synthetic-intake.json'; path.write_text(json.dumps(record),encoding='utf8')
    return {'path':str(path),'sha256':c.digest(path)}

class TestExistingGoalMigration(unittest.TestCase):
    """Synthetic controller wiring; specialist checks are mocked, not a real project acceptance."""
    def test_sequential_replacement_blocks_middle_and_reports_verified_execution(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            root=Path(tmp); f=lambda p:{'path':str(p),'sha256':c.digest(p)}
            def put(name,value):
                p=root/name; p.write_text(json.dumps(value),encoding='utf8'); return f(p)
            source=put('source.json',{'source':'synthetic'})
            resource=put('resources.json',{'requirements':[],'items':[]})
            handoff=put('handoff.json',{'handoff':'synthetic'})
            asset=put('asset.json',{'project_id':'p','target_episodes':['01'],'resources':resource})
            old=put('prompt-old.json',{'project_id':'p','target_episodes':['01']})
            new=put('prompt-new.json',{'project_id':'p','target_episodes':['01']})
            native_state=put('native-state.json',{'execution_identity':{'manifest_sha256':'b'*64}})
            export=put('export.json',{'export':'synthetic'})
            checker=root/'asset_plan.py'; checker.write_text('synthetic',encoding='utf8')
            manifest=root/'bundle-manifest.json'; manifest.write_text('{}',encoding='utf8')
            current={'contract_major':1,'producer_version':'new','execution_revision':2,'execution_manifest':f(manifest)}
            frozen={'producer_version':'old','execution_revision':1,'execution_manifest':{'path':'synthetic-old-manifest','sha256':'b'*64}}
            state={'project_id':'p','paused':False,'source':source,'modules':{'asset':current,'prompt':current},'reservations':{},'renders':{'r':{'project_sha256':new['sha256'],'prompt_project':new,'prompt_export':export,'prompt_state':native_state,'files':{}}}}
            record={'source_kind':'existing','goals':['assets','prompts']}
            asset_entry={'goal':'assets','project':asset,'scope':['01'],'outputs':[resource,handoff], 'asset_handoff':handoff,'existing_prompt_project':new}
            prompt_entry={'goal':'prompts','project':new,'scope':['01'],'outputs':[export],'render_id':'r'}
            def review(entry):
                fields={'goal':entry['goal'],'project_id':'p','source_sha256':source['sha256'],'project_sha256':entry['project']['sha256'],'scope':['01'],'outputs':entry['outputs']}
                if entry['goal']=='assets': fields['existing_prompt_project_sha256']=new['sha256']
                else: fields.update(prompt_state_sha256=native_state['sha256'],prompt_execution_manifest_sha256='b'*64)
                return put(entry['goal']+'-review.json',{'project_id':'p','goal':entry['goal'],'scope':['01'],'subject_sha256':c.semantic_hash(fields),'observation':'synthetic','open_issues':[],'evidence':source})
            asset_entry['review']=review(asset_entry); prompt_entry['review']=review(prompt_entry)
            state['goals']={'assets':{'existing_prompt_project':old},'prompts':{'project':old}}
            result=mock.Mock(returncode=0,stdout=json.dumps({'status':'ASSET_DELIVERY_RECORDS_CURRENT','errors':[],'checked_inputs':[resource]}),stderr='')
            patches={'intake':lambda *a,**k:record,'production_scope':lambda r:['01'],'match_specialist_intake':lambda *a,**k:None,'verify_current_execution_pin':lambda *a,**k:{'files':[{'path':'asset_plan.py','sha256':c.digest(checker)}]},'check_asset_sources':lambda *a,**k:None,'verify_existing_asset_link':lambda *a,**k:{'status':'synthetic'},'check_prompt_source':lambda *a,**k:Path(source['path']),'verify_native_render':lambda *a,**k:({'status':'NATIVE_DELIVERY_CURRENT'},frozen),'independent_reviews':lambda *a,**k:None,'creation_gate':lambda *a,**k:None}
            for name,fn in patches.items(): stack.enter_context(mock.patch.object(c,name,side_effect=fn))
            run=stack.enter_context(mock.patch.object(c.subprocess,'run',return_value=result))
            c.execute(state,'goal-record',asset_entry)
            middle=c.selected_goal_status(state); self.assertFalse(middle['complete']); self.assertTrue(any('EXISTING_HANDOFF_PROMPT_PROJECT_MISMATCH' in x for x in middle['blockers']))
            with self.assertRaisesRegex(ValueError,'SELECTED_GOALS_INCOMPLETE'): c.execute(state,'finalize',{})
            out=c.execute(state,'goal-record',prompt_entry)
            self.assertEqual(out['prompt_execution']['kind'],'frozen_existing'); self.assertFalse(out['prompt_execution']['matches_formal_pin'])
            status=c.selected_goal_status(state); self.assertTrue(status['complete']); self.assertEqual(status['details']['prompts']['prompt_execution']['execution_manifest'],frozen['execution_manifest'])
            final=c.execute(state,'finalize',{}); self.assertEqual(final['details'],status['details']); self.assertGreaterEqual(run.call_count,3)
            state['finished']=None; state['goals']['assets']['existing_prompt_project']=old
            self.assertFalse(c.selected_goal_status(state)['complete'])
            record['goals']=['prompts']
            with self.assertRaisesRegex(ValueError,'EXISTING_HANDOFF_PROMPT_PROJECT_MISMATCH'): c.execute(state,'goal-record',prompt_entry)
            record['goals']=['assets','prompts']; state['goals']={'assets':{'existing_prompt_project':old},'prompts':{'project':old}}
            c.verify_native_render.side_effect=lambda *a,**k:({'status':'NATIVE_DELIVERY_CURRENT'},current)
            out=c.execute(state,'goal-record',prompt_entry)
            self.assertEqual(out['prompt_execution']['kind'],'current_formal'); self.assertTrue(out['prompt_execution']['matches_formal_pin'])
            self.assertFalse(c.selected_goal_status(state)['complete'])
            bad=copy.deepcopy(asset_entry); bad['review']=source
            with self.assertRaisesRegex(ValueError,'GOAL_REVIEW_BINDING_REQUIRED'): c.execute(state,'goal-record',bad)
            self.assertEqual(state['goals']['assets']['existing_prompt_project'],old)
            c.execute(state,'goal-record',asset_entry); self.assertTrue(c.selected_goal_status(state)['complete'])

class TestUnifiedIntake(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        (self.root/'work').mkdir(); (self.root/'downloads').mkdir()
        source=self.root/'downloads'/'synthetic-source.txt'; source.write_text('SYNTHETIC SOURCE AND DECISION ONLY',encoding='utf8')
        self.source={'path':str(source),'sha256':c.digest(source)}
    def tearDown(self): self.tmp.cleanup()
    def state(self,goals,kind='script',paywall=None,settings=None):
        ir=synthetic_intake(self.root,'unified',self.source,goals=goals,source_kind=kind,paywall=paywall)
        return c.initialize(self.root,{'project_id':'unified','source':self.source,'workflow_intake':ir,'settings':settings or {}})
    def test_init_requires_intake_and_does_not_require_budget_or_sfx(self):
        with self.assertRaisesRegex(ValueError,'INTAKE_RECORD_REQUIRED'):
            c.initialize(self.root,{'project_id':'unified','source':self.source,'settings':{}})
        s=self.state(['prompts']); self.assertFalse(s['settings']['require_hd'])
        self.assertNotIn('approved_budget',s['settings']); self.assertNotIn('sfx_library',s['settings'])
        self.assertFalse(c.selected_goal_status(s)['complete'])
    def test_status_cli_separates_selected_goals_from_formal_readiness(self):
        s=self.state(['prompts']); c.save(self.root,s,'init',{})
        result=subprocess.run([sys.executable,'-B',str(SCRIPT),'status','--root',str(self.root)],capture_output=True,text=True,encoding='utf8',env=dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONUTF8='1'),check=True)
        status=json.loads(result.stdout); self.assertFalse(status['selected_goals']['complete']); self.assertFalse(status['formal_ready'])
        self.assertEqual(status['selected_goals']['goals']['prompts'],'blocked')
    def test_prefill_material_status_does_not_require_binding(self):
        s = self.state(['materials'])
        s['artifacts'] = {
            'A1': {'kind': 'image'},
            'A2': {'kind': 'image', 'invalidated': True},
        }
        c.save(self.root, s, 'init', {})
        command = [sys.executable, '-B', '-X', 'utf8', str(SCRIPT), 'status', '--root', str(self.root)]
        result = subprocess.run(command, capture_output=True, text=True, encoding='utf8', check=True)
        status = json.loads(result.stdout)
        selected = status['selected_goals']
        self.assertFalse(selected['binding_in_scope'])
        self.assertEqual(status['blockers'], ['materials:FROZEN_INVENTORY_REQUIRED'])
        self.assertEqual(selected['details']['materials']['registered_artifacts'],
                         {'image': 1, 'voice': 0, 'prompt': 0})
        self.assertFalse(status['formal_ready'])
        self.assertFalse(status['paused'])
        self.assertFalse(status['finished'])
        with self.assertRaisesRegex(ValueError, 'GOAL_ACTION_NOT_ALLOWED:binding'):
            c.intake(s, 'binding')

    def test_binding_status_keeps_platform_requirements(self):
        s = self.state(['binding'])
        c.save(self.root, s, 'init', {})
        command = [sys.executable, '-B', '-X', 'utf8', str(SCRIPT), 'status', '--root', str(self.root)]
        result = subprocess.run(command, capture_output=True, text=True, encoding='utf8', check=True)
        status = json.loads(result.stdout)
        self.assertTrue(status['selected_goals']['binding_in_scope'])
        self.assertIn('FROZEN_INVENTORY_REQUIRED', status['blockers'])
        self.assertFalse(status['formal_ready'])

    def test_prefill_asset_and_prompt_work_can_overlap(self):
        s = self.state(['materials'])
        path = Path(s['workflow_intake']['path'])
        record = c.read(path)
        record['scope']['production_episodes'] = ['01']
        path.write_text(json.dumps(record), encoding='utf8')
        s['workflow_intake']['sha256'] = c.digest(path)
        claim = {'phase': 'creative', 'actual_runtime_slots': 5, 'execution': {
            'model': 'synthetic', 'reasoning_effort': 'synthetic', 'spawn_call_id': 'synthetic',
            'spawn_evidence': self.source}}
        c.execute(s, 'claim', dict(claim, owner='asset-worker', team='asset', resources=['asset:R1']))
        c.execute(s, 'claim', dict(claim, owner='prompt-worker', team='prompt', episode='01'))
        self.assertEqual(set(s['claims']), {'asset-worker', 'prompt-worker'})
        self.assertEqual(s['owners'], {'01': 'prompt-worker'})
        with self.assertRaisesRegex(ValueError, 'EXCLUSIVE_RESOURCE_BUSY'):
            c.execute(s, 'claim', dict(claim, owner='duplicate-asset', team='asset', resources=['asset:R1']))

    def test_all_scope_consumers_reject_source_episode_as_production(self):
        s=self.state(['assets']); intake_path=Path(s['workflow_intake']['path']); record=c.read(intake_path)
        record['scope'].update(episodes=['01'],source_episodes=['01'],production_episodes=['03']); intake_path.write_text(json.dumps(record),encoding='utf8'); s['workflow_intake']['sha256']=c.digest(intake_path)
        resources=self.root/'downloads'/'synthetic-resources.json'; resources.write_text('{}',encoding='utf8')
        project=self.root/'downloads'/'synthetic-specialist.json'; project.write_text(json.dumps({'protocol':'drama-flow/1','project_id':'unified','workflow_intake':s['workflow_intake'],'target_episodes':['01'],'sources':[self.source],'resources':{'path':str(resources),'sha256':c.digest(resources)}}),encoding='utf8')
        project_ref={'path':str(project),'sha256':c.digest(project)}
        with self.assertRaisesRegex(ValueError,'ASSET_SCOPE_MISMATCH'): c.asset_only_inventory(s,{'asset_project':project_ref})
        with self.assertRaisesRegex(ValueError,'GOAL_SCOPE_MISMATCH'): c.verify_goal(s,'assets',{'project':project_ref,'scope':['01']})
        existing=self.state(['post'],'existing'); path=Path(existing['workflow_intake']['path']); record=c.read(path); record['scope'].update(episodes=['01'],source_episodes=['01'],production_episodes=['03']); path.write_text(json.dumps(record),encoding='utf8'); existing['workflow_intake']['sha256']=c.digest(path)
        with self.assertRaisesRegex(ValueError,'EXISTING_MEDIA_SCOPE_REQUIRED'): c.verify_existing_media(existing,{'scope':['01'],'episodes':{'01':self.source}})
    def test_hd_defaults_follow_selected_targets(self):
        s=self.state(['video']); self.assertFalse(s['settings']['require_hd'])
        s=self.state(['final']); self.assertTrue(s['settings']['require_hd'])
        s=self.state(['hd']); self.assertTrue(s['settings']['require_hd'])
    def test_budget_can_be_explicitly_added_after_zero_budget_init(self):
        s=self.state(['assets']); path=self.root/'downloads'/'synthetic-budget-decision.json'
        path.write_text(json.dumps({'project_id':'unified','previous_budget':'0','approved_budget':'12','authorized_by':'SYNTHETIC','user_decision':'SYNTHETIC TEST ONLY','evidence':self.source}),encoding='utf8')
        out=c.execute(s,'budget',{'decision':{'path':str(path),'sha256':c.digest(path)}})
        self.assertEqual(out['approved_budget'],'12')
    def test_pending_paywall_blocks_creative_claim_and_freeze(self):
        s=self.state(['prompts'],paywall={'status':'pending'})
        with self.assertRaisesRegex(ValueError,'PAYWALL_NOT_CONFIRMED'):
            c.execute(s,'claim',{'owner':'a','phase':'creative','team':'prompt'})
        with self.assertRaisesRegex(ValueError,'PAYWALL_NOT_CONFIRMED'):
            c.execute(s,'freeze',{})
    def test_single_target_blocks_unselected_creation_and_missing_authority(self):
        s=self.state(['prompts'])
        for kind in ('image','voice','video'):
            with self.assertRaisesRegex(ValueError,'GOAL_ACTION_NOT_ALLOWED'):
                c.execute(s,'reserve',{'kind':kind})
        s=self.state(['assets'])
        with self.assertRaisesRegex(ValueError,'GOAL_ACTION_NOT_ALLOWED'):
            c.execute(s,'claim',{'phase':'creative','team':'prompt'})
    def test_legacy_state_readable_but_new_creation_blocked(self):
        s=self.state(['prompts']); s.pop('workflow_intake')
        self.assertFalse(c.selected_goal_status(s)['complete'])
        with self.assertRaisesRegex(ValueError,'INTAKE_RECORD_REQUIRED'):
            c.execute(s,'claim',{'phase':'creative','team':'prompt'})
    def test_specialist_historical_intake_reuses_only_unchanged_source_and_scope(self):
        s=self.state(['prompts']); current=Path(s['workflow_intake']['path']); historical=self.root/'downloads'/'synthetic-historical-intake.json'; shutil.copyfile(current,historical)
        project=self.root/'downloads'/'specialist.json'; pp={'project_id':'unified','workflow_intake':{'path':str(historical),'sha256':c.digest(historical)}}
        derived=self.root/'downloads'/'synthetic-derived.txt'; derived.write_text('SYNTHETIC later output',encoding='utf8')
        revised=c.read(current); revised['goals']=['video']; revised['authorization']['actions']=['video']; revised['sources'].append({'path':str(derived),'sha256':c.digest(derived),'role':'derived'}); current.write_text(json.dumps(revised),encoding='utf8'); s['workflow_intake']['sha256']=c.digest(current)
        c.match_specialist_intake(s,project,pp)
        revised['scope']['description']='DIFFERENT SYNTHETIC SCOPE'; current.write_text(json.dumps(revised),encoding='utf8'); s['workflow_intake']['sha256']=c.digest(current)
        with self.assertRaisesRegex(ValueError,'SPECIALIST_INTAKE_SOURCE_SCOPE_OR_DECISION_CHANGED'): c.match_specialist_intake(s,project,pp)
    def test_historical_freeze_event_prevents_fresh_scope_exception(self):
        s=self.state(['script'])
        s['existing_media']={'test_fixture':'SYNTHETIC imported media'}
        self.assertTrue(c.production_already_started(s))
        s.pop('existing_media'); c.save(self.root,s,'freeze',{'test_fixture':'SYNTHETIC historical freeze event'})
        self.assertTrue(c.production_already_started(s))
    def test_declared_pass_or_output_file_alone_never_completes_goal(self):
        s=self.state(['prompts']); s['goals']={'prompts':{'status':'PASS','outputs':[self.source]}}
        self.assertFalse(c.selected_goal_status(s)['complete'])
        with self.assertRaises((ValueError,KeyError)): c.execute(s,'goal-record',{'goal':'prompts','status':'PASS','outputs':[self.source]})
    def test_text_goal_uses_real_professional_validator_and_stales(self):
        skill=c.skills_root()/'hit-drama-novel-adapter'; test=skill/'tests'/'test_unified_text.py'
        spec=importlib.util.spec_from_file_location('controller_text_fixture',test); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        fixture=module.UnifiedTextTests('test_french_localization_and_script'); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        source=fixture.ref(fixture.source); ir=fixture.ref(fixture.intake)
        s=c.initialize(self.root,{'project_id':'synthetic-project','source':source,'workflow_intake':ir,'settings':{}})
        f=lambda p:{'path':str(p),'sha256':c.digest(p)}
        with mock.patch.object(c,'formal_skill_path',side_effect=lambda name:skill if name=='hit-drama-novel-adapter' else c.skills_root()/name):
            pin={'name':'text','producer_version':'synthetic-current','contract_major':1,'semantic_fingerprint':'a'*64,'producer_file':f(skill/'scripts'/'unified_text.py'),'contract_file':f(skill/'SKILL.md')}
            c.execute(s,'module',pin); c.save(self.root,s,'module',{})
            c.execute(s,'goal-record',{'goal':'localization','handoff':fixture.ref(fixture.handoff)})
            self.assertTrue(c.selected_goal_status(s)['complete'])
            fixture.output.write_text('CHANGED SYNTHETIC',encoding='utf8')
            self.assertFalse(c.selected_goal_status(s)['complete'])
            fixture.output.write_text('SYNTHETIC narratrice française.\nSYNTHETIC action.',encoding='utf8'); fixture.build('script')
            other=self.root/'downloads'/'script-target'; (other/'work').mkdir(parents=True); (other/'downloads').mkdir()
            script_state=c.initialize(other,{'project_id':'synthetic-project','source':fixture.ref(fixture.source),'workflow_intake':fixture.ref(fixture.intake),'settings':{}})
            c.execute(script_state,'module',pin); c.save(other,script_state,'module',{})
            c.execute(script_state,'goal-record',{'goal':'script','handoff':fixture.ref(fixture.handoff)})
            self.assertTrue(c.selected_goal_status(script_state)['complete'])
            current=c.read(fixture.intake); current['goals']=['video']; current['authorization']['actions']=['video']; current['sources'].append(dict(fixture.ref(fixture.output),role='derived'))
            fixture.intake.write_text(json.dumps(current),encoding='utf8'); script_state['workflow_intake']=fixture.ref(fixture.intake); c.save(other,script_state,'current-video-intake',{})
            c.verify_derived_script(script_state,fixture.output,None,'prompt')
            with self.assertRaisesRegex(ValueError,'AUTHORIZATION_ACTION_REQUIRED:prompt'):
                c.execute(script_state,'claim',{'phase':'creative','team':'prompt'})
    def test_preserved_source_extraction_has_real_professional_binding(self):
        skill=c.skills_root()/'hit-drama-novel-adapter'; factory=skill/'tests'/'synthetic_extraction_fixture.py'
        spec=importlib.util.spec_from_file_location('controller_extraction_fixture',factory); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        fixture=module.extraction_fixture(self.root/'downloads'/'synthetic-extraction',action='prompt',source_format='docx'); f=module.ref
        s=c.initialize(self.root,{'project_id':'SYNTHETIC-extraction','source':f(fixture['source']),'workflow_intake':f(fixture['intake']),'settings':{}})
        with mock.patch.object(c,'formal_skill_path',side_effect=lambda name:skill if name=='hit-drama-novel-adapter' else c.skills_root()/name):
            c.execute(s,'module',{'name':'text','producer_version':'synthetic-current','contract_major':1,'semantic_fingerprint':'a'*64,'producer_file':f(skill/'scripts'/'unified_text.py'),'contract_file':f(skill/'SKILL.md')}); c.save(self.root,s,'module',{})
            project_path=fixture['project']; project=c.read(project_path); project['sources']={'script':f(fixture['output']),'extraction_handoff':f(fixture['handoff'])}
            self.assertEqual(c.check_prompt_source(s,project_path,project),fixture['output'])
            asset={'sources':[f(fixture['output'])],'extraction_handoff':f(fixture['handoff'])}; c.check_asset_sources(s,project_path,asset)
            other=fixture['output'].parent/'different.json'; other.write_text('{}',encoding='utf8')
            with self.assertRaisesRegex(ValueError,'EXTRACTION_OUTPUT_MISMATCH'):
                c.verify_extraction(s,f(fixture['handoff']),other,'analyze')
            readonly=module.extraction_fixture(self.root/'downloads'/'synthetic-readonly',action='prompt',readonly=True)
            other_root=self.root/'downloads'/'readonly-project'; (other_root/'work').mkdir(parents=True); (other_root/'downloads').mkdir()
            reused=c.initialize(other_root,{'project_id':'SYNTHETIC-extraction','source':f(readonly['source']),'workflow_intake':f(readonly['intake']),'settings':{}})
            c.execute(reused,'module',{'name':'text','producer_version':'synthetic-current','contract_major':1,'semantic_fingerprint':'a'*64,'producer_file':f(skill/'scripts'/'unified_text.py'),'contract_file':f(skill/'SKILL.md')}); c.save(other_root,reused,'module',{})
            c.verify_derived_script(reused,readonly['output'],f(readonly['handoff']),'prompt')
            with self.assertRaisesRegex(ValueError,'AUTHORIZATION_ACTION_REQUIRED:prompt'):
                c.execute(reused,'claim',{'phase':'creative','team':'prompt'})
    def test_adapted_internal_script_is_not_a_delivery_goal(self):
        skill=c.skills_root()/'hit-drama-novel-adapter'; tests=skill/'tests'; sys.path.insert(0,str(tests))
        spec=importlib.util.spec_from_file_location('controller_adapt_fixture',tests/'synthetic_adapt_prerequisite_fixture.py'); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        fixture=module.adapt_prerequisite_fixture(self.root/'downloads'/'synthetic-adapt'); f=lambda p:{'path':str(p),'sha256':c.digest(p)}
        s=c.initialize(self.root,{'project_id':'synthetic-project','source':f(fixture['source']),'workflow_intake':f(fixture['intake']),'settings':{}})
        with mock.patch.object(c,'formal_skill_path',side_effect=lambda name:skill if name=='hit-drama-novel-adapter' else c.skills_root()/name):
            c.execute(s,'module',{'name':'text','producer_version':'synthetic-current','contract_major':1,'semantic_fingerprint':'a'*64,'producer_file':f(skill/'scripts'/'unified_text.py'),'contract_file':f(skill/'SKILL.md')}); c.save(self.root,s,'module',{})
            result=c.execute(s,'source-adopt',{'handoff':f(fixture['handoff'])})
            self.assertEqual(result['purpose'],'prerequisite'); self.assertFalse(result['user_accepted']); self.assertNotIn('script',s['goals'])
            c.verify_derived_script(s,fixture['output'],None,'prompt')
            with self.assertRaisesRegex(ValueError,'GOAL_NOT_SELECTED'): c.execute(s,'goal-record',{'goal':'script','handoff':f(fixture['handoff'])})
            record=c.read(fixture['intake']); record['authorization']['actions'].remove('script'); fixture['intake'].write_text(json.dumps(record),encoding='utf8'); s['workflow_intake']=f(fixture['intake']); c.save(self.root,s,'changed-intake',{})
            with self.assertRaisesRegex(ValueError,'AUTHORIZATION_ACTION_REQUIRED:script'): c.execute(s,'source-adopt',{'handoff':f(fixture['handoff'])})
    def test_localization_prerequisite_modes_and_readonly_reuse(self):
        skill=c.skills_root()/'hit-drama-novel-adapter'; tests=skill/'tests'; sys.path.insert(0,str(tests))
        spec=importlib.util.spec_from_file_location('controller_localization_fixture',tests/'synthetic_localization_prerequisite_fixture.py'); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        f=lambda p:{'path':str(p),'sha256':c.digest(p)}
        with mock.patch.object(c,'formal_skill_path',side_effect=lambda name:skill if name=='hit-drama-novel-adapter' else c.skills_root()/name):
            for mode,readonly in [('preserve',False),('relocate',False),('preserve',True)]:
                with self.subTest(mode=mode,readonly=readonly):
                    folder=self.root/'downloads'/(mode+str(readonly)); fixture=module.localization_prerequisite_fixture(folder/'fixture',mode=mode,readonly=readonly)
                    project=folder/'controller'; (project/'work').mkdir(parents=True); (project/'downloads').mkdir()
                    s=c.initialize(project,{'project_id':'synthetic-project','source':f(fixture['source']),'workflow_intake':f(fixture['intake']),'settings':{}})
                    c.execute(s,'module',{'name':'text','producer_version':'synthetic-current','contract_major':1,'semantic_fingerprint':'a'*64,'producer_file':f(skill/'scripts'/'unified_text.py'),'contract_file':f(skill/'SKILL.md')}); c.save(project,s,'module',{})
                    if readonly:
                        c.verify_text_handoff(s,'localization',{'handoff':f(fixture['handoff'])},purpose='prerequisite',readonly=True)
                        with self.assertRaisesRegex(ValueError,'AUTHORIZATION_ACTION_REQUIRED:localize'): c.execute(s,'source-adopt',{'goal':'localization','handoff':f(fixture['handoff'])})
                    else:
                        result=c.execute(s,'source-adopt',{'goal':'localization','handoff':f(fixture['handoff'])})
                        self.assertFalse(result['user_accepted']); self.assertNotIn('localization',s['goals'])
                        c.verify_derived_script(s,fixture['output'],None,'prompt')
    def test_novel_adaptation_requires_reviewed_adopted_script(self):
        skill=c.skills_root()/'hit-drama-novel-adapter'; tests=skill/'tests'; sys.path.insert(0,str(tests))
        spec=importlib.util.spec_from_file_location('controller_novel_adapt_fixture',tests/'synthetic_adapt_prerequisite_fixture.py'); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        fixture=module.adapt_prerequisite_fixture(self.root/'downloads'/'synthetic-novel-adapt',prompt_ready=True,source_kind='novel'); f=lambda p:{'path':str(p),'sha256':c.digest(p)}
        s=c.initialize(self.root,{'project_id':'synthetic-project','source':f(fixture['source']),'workflow_intake':f(fixture['intake']),'settings':{}})
        project={'sources':{'script':f(fixture['output'])}}
        with mock.patch.object(c,'formal_skill_path',side_effect=lambda name:skill if name=='hit-drama-novel-adapter' else c.skills_root()/name):
            c.execute(s,'module',{'name':'text','producer_version':'synthetic-current','contract_major':1,'semantic_fingerprint':'a'*64,'producer_file':f(skill/'scripts'/'unified_text.py'),'contract_file':f(skill/'SKILL.md')}); c.save(self.root,s,'module',{})
            with self.assertRaisesRegex(ValueError,'PROMPT_ADAPTED_SCRIPT_REVIEW_REQUIRED'): c.check_prompt_source(s,fixture['project'],project)
            c.execute(s,'source-adopt',{'goal':'script','handoff':f(fixture['handoff'])})
            self.assertEqual(c.check_prompt_source(s,fixture['project'],project),fixture['output'])
            wrong=self.root/'downloads'/'wrong-novel.txt'; wrong.write_text('SYNTHETIC unrelated novel',encoding='utf8'); changed=copy.deepcopy(s); changed['source']=f(wrong)
            with self.assertRaisesRegex(ValueError,'INTAKE_SOURCE_MISMATCH'): c.check_prompt_source(changed,fixture['project'],project)
            record=c.read(fixture['intake']); record['authorization']['actions'].remove('script'); fixture['intake'].write_text(json.dumps(record),encoding='utf8'); s['workflow_intake']=f(fixture['intake']); c.save(self.root,s,'changed-intake',{})
            with self.assertRaisesRegex(ValueError,'AUTHORIZATION_ACTION_REQUIRED:script'): c.execute(s,'source-adopt',{'goal':'script','handoff':f(fixture['handoff'])})
    def test_asset_only_freeze_and_reserve_uses_real_asset_planner(self):
        skill=c.skills_root()/'drama-asset-workflow'; fixture_path=skill/'tests'/'test_asset_intake.py'
        spec=importlib.util.spec_from_file_location('controller_asset_fixture',fixture_path); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        fixture=module.Fixture(self.root/'downloads'/'asset','synthetic-asset-only')
        fixture.p['settings'].update(novel_direct_profile='1',image_code_schema='compact/1')
        fixture.r['asset_intake']['scene_occurrences']=[{'id':'O1','entity_id':'ENTITY1','location_alias':'客厅','alias_scope':'合成酒店','source_id':'script','source_locator':'SYNTHETIC opening','time_of_day':'day','time_basis':'explicit','time_evidence':'SYNTHETIC scene'}]
        fixture.r['requirements'][0].update(time_of_day='day',scene_occurrence_ids=['O1'],producer='system',prompt_resource_id='PROMPT1',formal_prompt_code='S1',short_name='客厅',planned_version='v01',planned_extension='.png')
        fixture.r['requirements'][1].update(producer='system',prompt_resource_id='PROMPT2',formal_prompt_code='P1',short_name='收据',planned_version='v01',planned_extension='.png'); fixture.seal()
        snapshot=self.root/'downloads'/'synthetic-asset-package'; shutil.copytree(skill,snapshot,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        manifest=snapshot/'bundle-manifest.json'; meta=c.read(manifest)
        for item in meta['files']: item['sha256']=c.digest(snapshot/item['path'])
        manifest.write_text(json.dumps(meta,ensure_ascii=False),encoding='utf8')
        f=lambda p:{'path':str(p),'sha256':c.digest(p)}
        source=f(fixture.root/'script.txt'); ir=f(fixture.root/'workflow-intake.json'); auth=f(fixture.root/'user.txt')
        s=c.initialize(self.root,{'project_id':'synthetic-asset-only','source':source,'workflow_intake':ir,'settings':{'approved_budget':'10','authorization':auth}})
        with mock.patch.object(c,'formal_skill_path',return_value=snapshot):
            c.execute(s,'module',{'name':'asset','producer_version':meta['version'],'contract_major':1,'semantic_fingerprint':'a'*64,'producer_file':f(snapshot/'scripts'/'asset_flow.py'),'contract_file':f(snapshot/'scripts'/'asset_plan.py'),'execution_manifest':f(manifest)})
            scope=['01']; subject=c.semantic_hash({'project_sha256':c.digest(fixture.pp),'resources_sha256':c.digest(fixture.rp),'scope':scope}); ev=f(fixture.root/'checks.txt')
            person={'version':subject,'at':'2026-01-01T11:00:00Z','observation':'SYNTHETIC','evidence':ev}
            review={'project_id':'synthetic-asset-only','scope':scope,'subject_sha256':subject,'observation':'SYNTHETIC','open_issues':[],'evidence':ev,'author':'a','author_review':dict(person,reviewer='a'),'main_review':dict(person,reviewer='b'),'partner_review':dict(person,reviewer='c'),'discussion_at':'2026-01-01T12:00:00Z','discussion':'SYNTHETIC'}
            rp=fixture.root/'controller-review.json'; rp.write_text(json.dumps(review),encoding='utf8')
            result=c.execute(s,'freeze',{'mode':'asset-only','asset_project':f(fixture.pp),'review_evidence':f(rp)})
            self.assertEqual(len(result['image_targets']),2)
            c.execute(s,'claim',{'owner':'worker','phase':'creative','team':'asset','resources':['budget'],'actual_runtime_slots':4,'execution':{'model':'synthetic','reasoning_effort':'synthetic','spawn_call_id':'synthetic','spawn_evidence':ev}})
            design=c.execute(s,'design-preview',{'kind':'image','logical_id':'REQ1'})['design_sha256']
            reservation=c.execute(s,'reserve',{'kind':'image','logical_id':'REQ1','owner':'worker','design_sha256':design,'amount':'1','authorization':auth})
            self.assertEqual(reservation['status'],'reserved')
            with self.assertRaisesRegex(ValueError,'UNRESOLVED_SUBMISSION_BLOCKS_RETRY'):
                c.execute(s,'reserve',{'kind':'image','logical_id':'REQ1','owner':'worker','design_sha256':design,'amount':'1','authorization':auth})
            (fixture.root/'script.txt').write_text('CHANGED SYNTHETIC SOURCE',encoding='utf8')
            with self.assertRaisesRegex(ValueError,'INTAKE_FILE_CHANGED'): c.execute(s,'design-preview',{'kind':'image','logical_id':'REQ1'})
    def test_video_preflight_freeze_and_claim_without_detailed_prompts(self):
        skills=c.skills_root(); factory=skills/'drama-remake-adaptation-pipeline'/'tests'/'synthetic_preflight_fixture.py'
        spec=importlib.util.spec_from_file_location('controller_video_fixture',factory); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        fixture=module.video_preflight(self.root/'downloads'/'synthetic-video',action='prompt'); f=module.ref
        s=c.initialize(self.root,{'project_id':fixture['pid'],'source':f(fixture['video']),'workflow_intake':f(fixture['intake']),'settings':{}})
        with mock.patch.object(c,'formal_skill_path',side_effect=lambda name:skills/name):
            request={'project':f(fixture['project']),'adoption':f(fixture['adoption']),'action':'prompt'}
            c.execute(s,'source-preflight',request)
            out=c.execute(s,'freeze',{'mode':'remake-preflight','review_evidence':f(fixture['adoption'])})
            self.assertTrue(out['planning_only']); self.assertEqual(out['required'],0)
            claim={'owner':'synthetic','phase':'creative','team':'prompt','episode':'1','resources':[],'actual_runtime_slots':4,'execution':{'model':'synthetic','reasoning_effort':'synthetic','spawn_call_id':'synthetic','spawn_evidence':f(fixture['auth'])}}
            c.execute(s,'claim',claim); c.execute(s,'release',{'owner':'synthetic'})
            bad=copy.deepcopy(fixture['record']); del bad['stages']['script']; badpath=fixture['adoption'].parent/'missing-script.json'; badpath.write_text(json.dumps(bad),encoding='utf8')
            with self.assertRaisesRegex(ValueError,'REMAKE_PREFLIGHT_BLOCKED'):
                c.execute(s,'source-preflight',dict(request,adoption=f(badpath)))
            original=fixture['script'].read_bytes(); fixture['script'].write_bytes(original+b' ')
            with self.assertRaisesRegex(ValueError,'REMAKE_PREFLIGHT_BLOCKED'): c.execute(s,'claim',claim)
    def test_video_source_episode_maps_to_distinct_production_episodes(self):
        skills=c.skills_root(); factory=skills/'drama-remake-adaptation-pipeline'/'tests'/'synthetic_preflight_fixture.py'
        spec=importlib.util.spec_from_file_location('controller_resplit_fixture',factory); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module); f=module.ref
        fixture=module.video_preflight(self.root/'downloads'/'synthetic-resplit',action='prompt')
        manuscript={'episodes':[{'episode':ep,'production_language':'fr','scenes':[{'beats':[{'type':'vo','speaker':'narrator','text':'SYNTHETIC production '+ep}]}]} for ep in ('03','04')]}
        module.write(fixture['manuscript'],manuscript)
        scope={'description':'SYNTHETIC source 01 remapped to production 03 and 04','episodes':['01'],'source_episodes':['01'],'production_episodes':['03','04']}
        record=c.read(fixture['intake']); record['sources'][1]=dict(f(fixture['manuscript']),role='derived'); record['scope']=scope
        record['paywall']={'status':'confirmed','basis':'user','decision':f(fixture['auth']),'last_free_episode':'03','first_paid_episode':'04','mapping_required':True,
            'mapping':[{'source_position':'source episode 01 opening','production_episode':'03','event':'SYNTHETIC opening','evidence':f(fixture['auth'])},{'source_position':'source episode 01 continuation','production_episode':'04','event':'SYNTHETIC continuation','evidence':f(fixture['auth'])}],
            'scan':{'coverage':'complete','finding':'found','sources':[f(fixture['video'])],'scope':scope,'locations':['SYNTHETIC source marker'],'evidence':f(fixture['auth'])}}
        module.write(fixture['intake'],record); project=c.read(fixture['project']); project['workflow_intake']=f(fixture['intake']); module.write(fixture['project'],project)
        script=c.read(fixture['script']); script['adopted_script']=f(fixture['manuscript']); script['entries'][0]['unit_ids']=['EP03_S01_B001','EP04_S01_B001']; module.write(fixture['script'],script)
        adoption,_=module.adoption(fixture['project'].parent/'resplit-reviews',fixture['pid'],fixture['analysis'],fixture['script'],fixture['manuscript'],[fixture['video'],fixture['manuscript']],fixture['auth'],scope,fixture['intake'])
        s=c.initialize(self.root,{'project_id':fixture['pid'],'source':f(fixture['video']),'workflow_intake':f(fixture['intake']),'settings':{}})
        with mock.patch.object(c,'formal_skill_path',side_effect=lambda name:skills/name):
            c.execute(s,'source-preflight',{'project':f(fixture['project']),'adoption':f(adoption),'action':'prompt'})
            result=c.execute(s,'freeze',{'mode':'remake-preflight','review_evidence':f(adoption)}); self.assertEqual(result['episodes'],['03','04'])
            execution={'model':'synthetic','reasoning_effort':'synthetic','spawn_call_id':'synthetic','spawn_evidence':f(fixture['auth'])}
            def claim(owner,episode): return c.execute(s,'claim',{'owner':owner,'phase':'creative','team':'prompt','episode':episode,'resources':[],'actual_runtime_slots':6,'execution':execution})
            claim('worker03','03'); claim('worker04','04')
            for invalid in ('01','05'):
                with self.assertRaisesRegex(ValueError,'UNKNOWN_EPISODE'): claim('worker-'+invalid,invalid)
    def test_video_missing_production_scope_is_readable_but_not_creative(self):
        skills=c.skills_root(); factory=skills/'drama-remake-adaptation-pipeline'/'tests'/'synthetic_preflight_fixture.py'
        spec=importlib.util.spec_from_file_location('controller_missing_production_fixture',factory); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module); f=module.ref
        fixture=module.video_preflight(self.root/'downloads'/'synthetic-missing-production',action='prompt')
        record=c.read(fixture['intake']); record['scope'].pop('production_episodes',None); record['paywall']['scan']['scope']=record['scope']; module.write(fixture['intake'],record)
        project=c.read(fixture['project']); project['workflow_intake']=f(fixture['intake']); module.write(fixture['project'],project)
        adoption,_=module.adoption(fixture['project'].parent/'missing-production-reviews',fixture['pid'],fixture['analysis'],fixture['script'],fixture['manuscript'],[fixture['video'],fixture['manuscript']],fixture['auth'],record['scope'],fixture['intake'])
        s=c.initialize(self.root,{'project_id':fixture['pid'],'source':f(fixture['video']),'workflow_intake':f(fixture['intake']),'settings':{}})
        with mock.patch.object(c,'formal_skill_path',side_effect=lambda name:skills/name):
            c.execute(s,'source-preflight',{'project':f(fixture['project']),'adoption':f(adoption),'action':'analyze'})
            with self.assertRaisesRegex(ValueError,'INTAKE_PRODUCTION_EPISODES_REQUIRED'):
                c.execute(s,'freeze',{'mode':'remake-preflight','review_evidence':f(adoption)})
            with self.assertRaisesRegex(ValueError,'INTAKE_PRODUCTION_EPISODES_REQUIRED'):
                c.execute(s,'claim',{'phase':'creative','team':'prompt'})
    def test_video_full_requires_native_speech_coverage(self):
        skills=c.skills_root(); tests=skills/'drama-remake-adaptation-pipeline'/'tests'; sys.path.insert(0,str(tests))
        factory=tests/'synthetic_full_remake_fixture.py'; spec=importlib.util.spec_from_file_location('controller_full_video_fixture',factory); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        fixture=module.full_video_fixture(self.root/'downloads'/'synthetic-full-video'); prompt=skills/'drama-prompt-generator'
        snapshot=self.root/'downloads'/'synthetic-prompt-package'; shutil.copytree(prompt,snapshot,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
        manifest=snapshot/'bundle-manifest.json'; meta=c.read(manifest)
        for item in meta['files']: item['sha256']=c.digest(snapshot/item['path'])
        manifest.write_text(json.dumps(meta,ensure_ascii=False),encoding='utf8')
        f=lambda p:{'path':str(p),'sha256':c.digest(p)}
        s=c.initialize(self.root,{'project_id':fixture['fixture'].pid,'source':f(fixture['video']),'workflow_intake':f(fixture['intake']),'settings':{}})
        with mock.patch.object(c,'formal_skill_path',side_effect=lambda name:snapshot if name=='drama-prompt-generator' else skills/name):
            c.execute(s,'source-preflight',{'project':f(fixture['project']),'adoption':f(fixture['adoption']),'action':'prompt'})
            c.execute(s,'module',{'name':'prompt','producer_version':meta['version'],'contract_major':1,'semantic_fingerprint':'a'*64,'producer_file':f(snapshot/'scripts'/'prompt_workflow.py'),'contract_file':f(snapshot/'scripts'/'remake_contract.py'),'execution_manifest':f(manifest)})
            project=fixture['project']; c.check_prompt_source(s,project,c.read(project),f(fixture['adoption']),full=True)
            rec=c.read(fixture['intake']); rec['goals']=['video']; rec['authorization']['actions']=['video']
            fixture['intake'].write_text(json.dumps(rec),encoding='utf8'); original=fixture['fixture']; original.p['workflow_intake']=f(fixture['intake']); module.refresh(original)
            s['workflow_intake']=f(fixture['intake'])
            c.execute(s,'source-preflight',{'project':f(project),'adoption':f(fixture['adoption']),'action':'analyze'})
            c.check_prompt_source(s,project,c.read(project),f(fixture['adoption']),full=True,preflight_action='analyze')
            with self.assertRaisesRegex(ValueError,'AUTHORIZATION_ACTION_REQUIRED:prompt'):
                c.execute(s,'claim',{'phase':'creative','team':'prompt'})
            original=fixture['fixture']; original.b['segments'][0]['shots'][1]['speech'][0]['start']+=1; original.save()
            with self.assertRaisesRegex(ValueError,'REMAKE_PROMPT_NATIVE_CHECK_FAILED|REMAKE_PROFESSIONAL_ADAPTER_BLOCKED'):
                c.check_prompt_source(s,project,c.read(project),f(fixture['adoption']),full=True,preflight_action='analyze')
    def test_video_assets_use_reviewed_script_without_script_goal(self):
        skills=c.skills_root(); factory=skills/'drama-remake-adaptation-pipeline'/'tests'/'synthetic_preflight_fixture.py'
        spec=importlib.util.spec_from_file_location('controller_asset_video_fixture',factory); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        fixture=module.video_preflight(self.root/'downloads'/'synthetic-video-asset',action='asset_plan'); f=module.ref
        s=c.initialize(self.root,{'project_id':fixture['pid'],'source':f(fixture['video']),'workflow_intake':f(fixture['intake']),'settings':{}})
        with mock.patch.object(c,'formal_skill_path',side_effect=lambda name:skills/name):
            c.execute(s,'source-preflight',{'project':f(fixture['project']),'adoption':f(fixture['adoption']),'action':'asset_plan'})
            c.check_asset_sources(s,fixture['project'],{'sources':[f(fixture['manuscript'])]})
            self.assertEqual(c.intake(s)['goals'],['assets'])
            c.execute(s,'claim',{'owner':'synthetic','phase':'creative','team':'asset','episode':'1','resources':[],'actual_runtime_slots':4,'execution':{'model':'synthetic','reasoning_effort':'synthetic','spawn_call_id':'synthetic','spawn_evidence':f(fixture['auth'])}})
    def test_video_preflight_rejects_rehashed_empty_script(self):
        skills=c.skills_root(); factory=skills/'drama-remake-adaptation-pipeline'/'tests'/'synthetic_preflight_fixture.py'
        spec=importlib.util.spec_from_file_location('controller_empty_video_fixture',factory); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module); f=module.ref
        fixture=module.video_preflight(self.root/'downloads'/'synthetic-empty-video',action='prompt')
        module.write(fixture['manuscript'],{'episodes':[]}); record=c.read(fixture['intake']); record['sources'][1]=dict(f(fixture['manuscript']),role='derived'); module.write(fixture['intake'],record)
        project=c.read(fixture['project']); project['workflow_intake']=f(fixture['intake']); module.write(fixture['project'],project)
        script=c.read(fixture['script']); script['adopted_script']=f(fixture['manuscript']); module.write(fixture['script'],script)
        adoption,_=module.adoption(fixture['project'].parent/'rehashed-reviews',fixture['pid'],fixture['analysis'],fixture['script'],fixture['manuscript'],[fixture['video'],fixture['manuscript']],fixture['auth'],fixture['scope'],fixture['intake'])
        s=c.initialize(self.root,{'project_id':fixture['pid'],'source':f(fixture['video']),'workflow_intake':f(fixture['intake']),'settings':{}})
        with mock.patch.object(c,'formal_skill_path',side_effect=lambda name:skills/name):
            with self.assertRaisesRegex(ValueError,'REMAKE_PREFLIGHT_BLOCKED:.*MANUSCRIPT_EMPTY'):
                c.execute(s,'source-preflight',{'project':f(fixture['project']),'adoption':f(adoption),'action':'prompt'})
    def test_video_first_script_and_localization_need_only_real_analysis_parent(self):
        skills=c.skills_root(); factory=skills/'drama-remake-adaptation-pipeline'/'tests'/'synthetic_preflight_fixture.py'
        spec=importlib.util.spec_from_file_location('controller_analysis_fixture',factory); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module); f=module.ref
        with mock.patch.object(c,'formal_skill_path',side_effect=lambda name:skills/name):
            for action in ('script','localize'):
                with self.subTest(action=action):
                    folder=self.root/'downloads'/('synthetic-analysis-'+action); fixture=module.video_analysis_fixture(folder/'fixture',action=action,production_episodes=None)
                    project=folder/'controller'; (project/'work').mkdir(parents=True); (project/'downloads').mkdir()
                    s=c.initialize(project,{'project_id':fixture['pid'],'source':f(fixture['video']),'workflow_intake':f(fixture['intake']),'settings':{}})
                    result=c.execute(s,'source-preflight',{'project':f(fixture['project']),'adoption':f(fixture['adoption']),'action':action})
                    self.assertEqual(result['stage'],'analysis'); self.assertFalse((folder/'fixture'/'script.json').exists())
                    c.execute(s,'claim',{'owner':'synthetic','phase':'creative','team':'spare','action':action,'resources':[],'actual_runtime_slots':4,'execution':{'model':'synthetic','reasoning_effort':'synthetic','spawn_call_id':'synthetic','spawn_evidence':f(fixture['auth'])}})
                    with self.assertRaisesRegex(ValueError,'GOAL_ACTION_NOT_ALLOWED|REMAKE_BOTH_PARENTS_REQUIRED'):
                        c.execute(s,'claim',{'phase':'creative','team':'prompt'})
                    c.execute(s,'release',{'owner':'synthetic'})
                    intake=c.read(fixture['intake']); intake['authorization']['actions']=[]; fixture['intake'].write_text(json.dumps(intake),encoding='utf8')
                    s['workflow_intake']=f(fixture['intake']); fp=c.read(fixture['project']); fp['workflow_intake']=f(fixture['intake']); fixture['project'].write_text(json.dumps(fp),encoding='utf8')
                    with self.assertRaisesRegex(ValueError,'AUTHORIZATION_ACTION_REQUIRED'):
                        c.execute(s,'source-preflight',{'project':f(fixture['project']),'adoption':f(fixture['adoption']),'action':action})
    def test_video_can_add_first_production_scope_only_before_work_starts(self):
        skills=c.skills_root(); factory=skills/'drama-remake-adaptation-pipeline'/'tests'/'synthetic_preflight_fixture.py'
        spec=importlib.util.spec_from_file_location('controller_scope_add_fixture',factory); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module); f=module.ref
        fixture=module.video_analysis_fixture(self.root/'downloads'/'synthetic-scope-add',action='script')
        original=c.read(fixture['intake']); original['scope'].pop('production_episodes',None); module.write(fixture['intake'],original)
        project=c.read(fixture['project']); project['workflow_intake']=f(fixture['intake']); module.write(fixture['project'],project)
        adoption,record=module.adoption(fixture['project'].parent/'analysis-without-production',fixture['pid'],fixture['analysis'],None,None,[fixture['video']],fixture['auth'],original['scope'],fixture['intake'])
        old_intake=self.root/'downloads'/'initial-scope-intake.json'; shutil.copyfile(fixture['intake'],old_intake)
        s=c.initialize(self.root,{'project_id':fixture['pid'],'source':f(fixture['video']),'workflow_intake':f(old_intake),'settings':{}})
        with mock.patch.object(c,'formal_skill_path',side_effect=lambda name:skills/name):
            c.execute(s,'source-preflight',{'project':f(fixture['project']),'adoption':f(adoption),'action':'script'})
            before=copy.deepcopy(s); revised=copy.deepcopy(original); revised['scope']['production_episodes']=['03','04']; target=module.write(self.root/'downloads'/'production-scope-intake.json',revised)
            decision=module.write(self.root/'downloads'/'production-scope-decision.json',{'project_id':fixture['pid'],'previous_intake_sha256':s['workflow_intake']['sha256'],'intake_sha256':f(target)['sha256'],'authorized_by':'SYNTHETIC','user_decision':'SYNTHETIC production scope','evidence':f(fixture['auth'])})
            change={'workflow_intake':f(target),'decision':f(decision)}
            bad=copy.deepcopy(revised); bad['scope']['description']='DIFFERENT SYNTHETIC SOURCE SCOPE'; badpath=module.write(self.root/'downloads'/'bad-scope-intake.json',bad)
            bad_decision=module.write(self.root/'downloads'/'bad-scope-decision.json',{'project_id':fixture['pid'],'previous_intake_sha256':s['workflow_intake']['sha256'],'intake_sha256':f(badpath)['sha256'],'authorized_by':'SYNTHETIC','user_decision':'SYNTHETIC','evidence':f(fixture['auth'])})
            with self.assertRaisesRegex(ValueError,'INTAKE_SOURCE_SCOPE_OR_LOCALIZATION_CHANGE_REQUIRES_IMPACT'): c.execute(copy.deepcopy(s),'update-intake',{'workflow_intake':f(badpath),'decision':f(bad_decision)})
            c.execute(s,'update-intake',change); self.assertEqual(c.production_scope(c.intake(s)),['03','04'])
            old_review=record['stages']['analysis']['reviews']['main']; self.assertEqual(c.digest(old_review['path']),old_review['sha256'])
            execution={'model':'synthetic','reasoning_effort':'synthetic','spawn_call_id':'synthetic','spawn_evidence':f(fixture['auth'])}
            c.execute(before,'claim',{'owner':'synthetic','phase':'creative','team':'spare','action':'script','resources':[],'actual_runtime_slots':4,'execution':execution}); c.save(self.root,before,'claim',{})
            c.execute(before,'release',{'owner':'synthetic'}); c.save(self.root,before,'release',{}); before.pop('ever_claimed')
            with self.assertRaisesRegex(ValueError,'PRODUCTION_SCOPE_ADDITION_REQUIRES_IMPACT'): c.execute(before,'update-intake',change)
            c.execute(s,'claim',{'owner':'next','phase':'creative','team':'spare','action':'script','episode':'03','resources':[],'actual_runtime_slots':4,'execution':execution})
    def test_video_analysis_to_script_to_prompt_preserves_old_review(self):
        skills=c.skills_root(); factory=skills/'drama-remake-adaptation-pipeline'/'tests'/'synthetic_preflight_fixture.py'
        spec=importlib.util.spec_from_file_location('controller_video_transition_fixture',factory); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module); f=module.ref
        fixture=module.video_analysis_fixture(self.root/'downloads'/'synthetic-video-transition',action='script',paywall_ready=True)
        immutable=self.root/'downloads'/'initial-intake.json'; shutil.copyfile(fixture['intake'],immutable)
        s=c.initialize(self.root,{'project_id':fixture['pid'],'source':f(fixture['video']),'workflow_intake':f(immutable),'settings':{}})
        with mock.patch.object(c,'formal_skill_path',side_effect=lambda name:skills/name):
            c.execute(s,'source-preflight',{'project':f(fixture['project']),'adoption':f(fixture['adoption']),'action':'script'})
            execution={'model':'synthetic','reasoning_effort':'synthetic','spawn_call_id':'synthetic','spawn_evidence':f(fixture['auth'])}
            c.execute(s,'claim',{'owner':'synthetic','phase':'creative','team':'spare','action':'script','episode':'1','resources':[],'actual_runtime_slots':4,'execution':execution}); c.execute(s,'release',{'owner':'synthetic'})
            old_review=fixture['record']['stages']['analysis']['reviews']['main']; next_stage=module.advance_analysis_to_script(fixture)
            decision=module.write(self.root/'downloads'/'transition-decision.json',{'project_id':fixture['pid'],'previous_intake_sha256':s['workflow_intake']['sha256'],'intake_sha256':f(next_stage['intake'])['sha256'],'authorized_by':'SYNTHETIC','user_decision':'SYNTHETIC staged continuation','evidence':f(fixture['auth'])})
            c.execute(s,'update-intake',{'workflow_intake':f(next_stage['intake']),'decision':f(decision)})
            c.execute(s,'source-preflight',{'project':f(next_stage['project']),'adoption':f(next_stage['full_adoption']),'action':'prompt'})
            c.execute(s,'freeze',{'mode':'remake-preflight','review_evidence':f(next_stage['full_adoption'])})
            c.execute(s,'claim',{'owner':'synthetic','phase':'creative','team':'prompt','episode':'1','resources':[],'actual_runtime_slots':4,'execution':execution})
            self.assertEqual(c.digest(old_review['path']),old_review['sha256']); self.assertEqual(len(s['intake_history']),1)
    def test_video_pending_paywall_can_be_confirmed_after_reviewed_script(self):
        skills=c.skills_root(); factory=skills/'drama-remake-adaptation-pipeline'/'tests'/'synthetic_preflight_fixture.py'
        spec=importlib.util.spec_from_file_location('controller_paywall_transition_fixture',factory); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module); f=module.ref
        fixture=module.video_analysis_fixture(self.root/'downloads'/'synthetic-pending-to-confirmed',action='script',paywall_ready=False)
        immutable=self.root/'downloads'/'pending-intake.json'; shutil.copyfile(fixture['intake'],immutable)
        s=c.initialize(self.root,{'project_id':fixture['pid'],'source':f(fixture['video']),'workflow_intake':f(immutable),'settings':{}})
        with mock.patch.object(c,'formal_skill_path',side_effect=lambda name:skills/name):
            c.execute(s,'source-preflight',{'project':f(fixture['project']),'adoption':f(fixture['adoption']),'action':'script'})
            next_stage=module.advance_analysis_to_script(fixture,confirm_paywall=False); old_adoption=f(next_stage['full_adoption'])
            current=c.read(next_stage['intake']); current['paywall']={'status':'confirmed','basis':'source','last_free_episode':'1','first_paid_episode':'2','scan':{'coverage':'complete','finding':'found','sources':[f(fixture['video'])],'scope':fixture['scope'],'locations':['SYNTHETIC location'],'evidence':f(fixture['auth'])}}
            module.write(next_stage['intake'],current); project=c.read(next_stage['project']); project['workflow_intake']=f(next_stage['intake']); module.write(next_stage['project'],project)
            decision=module.write(self.root/'downloads'/'paywall-transition-decision.json',{'project_id':fixture['pid'],'previous_intake_sha256':s['workflow_intake']['sha256'],'intake_sha256':f(next_stage['intake'])['sha256'],'authorized_by':'SYNTHETIC','user_decision':'SYNTHETIC card boundary','evidence':f(fixture['auth'])})
            result=c.execute(s,'update-intake',{'workflow_intake':f(next_stage['intake']),'decision':f(decision)}); self.assertTrue(result['paywall_changed'])
            c.execute(s,'source-preflight',{'project':f(next_stage['project']),'adoption':old_adoption,'action':'prompt'})
            self.assertEqual(c.digest(next_stage['full_adoption']),old_adoption['sha256'])
    def test_video_script_prerequisite_does_not_add_script_delivery_goal(self):
        skills=c.skills_root(); text_skill=skills/'hit-drama-novel-adapter'; text_tests=text_skill/'tests'; remake_tests=skills/'drama-remake-adaptation-pipeline'/'tests'; sys.path[:0]=[str(text_tests),str(remake_tests)]
        spec=importlib.util.spec_from_file_location('controller_video_script_fixture',text_tests/'synthetic_video_script_prerequisite_fixture.py'); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        refspec=importlib.util.spec_from_file_location('controller_analysis_builder',remake_tests/'synthetic_preflight_fixture.py'); builder=importlib.util.module_from_spec(refspec); refspec.loader.exec_module(builder)
        if not shutil.which('ffmpeg') or not shutil.which('ffprobe'): self.skipTest('FFmpeg tools required for synthetic video preflight')
        original_write=module.write
        def actual_synthetic_video(path,value):
            if Path(path).name=='SYNTHETIC-original.mp4':
                subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc=size=128x96:rate=10:duration=2',
                                '-c:v','libx264','-pix_fmt','yuv420p','-n',str(path)],check=True)
                return Path(path)
            return original_write(path,value)
        # Generate real synthetic video before the fixture freezes its input/review hashes.
        with mock.patch.object(module,'write',side_effect=actual_synthetic_video):
            fixture=module.video_script_prerequisite_fixture(self.root/'downloads'/'synthetic-video-script')
        f=builder.ref
        intake=c.read(fixture['intake']); scope=intake['scope']; pid=intake['project_id']; video=fixture['video']; base=video.parent
        analysis=builder.write(base/'SYNTHETIC-analysis.json',{'protocol':'remake-source-map/1','project_id':pid,'stage':'analysis','entries':[{'id':'original-1','execution_mode':'source_transfer','source_shots':[{'id':'shot-1','video':f(video),'start':0,'end':2}]}]})
        evidence_spec=importlib.util.spec_from_file_location('controller_source_evidence',skills/'drama-remake-adaptation-pipeline/scripts/source_evidence.py')
        evidence_module=importlib.util.module_from_spec(evidence_spec);evidence_spec.loader.exec_module(evidence_module)
        prepared=evidence_module.prepare(analysis,base/'SYNTHETIC-source-evidence-v01',skills/'ffmpeg-skill/scripts')
        mapping=c.read(analysis);mapping['source_evidence']=prepared['source_evidence'];builder.write(analysis,mapping)
        adoption,_=builder.adoption(base/'SYNTHETIC-analysis-stage',pid,analysis,None,None,[video,fixture['output']],base/'evidence.txt',scope,fixture['intake'])
        s=c.initialize(self.root,{'project_id':pid,'source':f(video),'workflow_intake':f(fixture['intake']),'settings':{}})
        with mock.patch.object(c,'formal_skill_path',side_effect=lambda name:skills/name):
            c.execute(s,'module',{'name':'text','producer_version':'synthetic-current','contract_major':1,'semantic_fingerprint':'a'*64,'producer_file':f(text_skill/'scripts'/'unified_text.py'),'contract_file':f(text_skill/'SKILL.md')}); c.save(self.root,s,'module',{})
            c.execute(s,'source-preflight',{'project':f(fixture['project']),'adoption':f(adoption),'action':'script'})
            c.execute(s,'claim',{'owner':'synthetic','phase':'creative','team':'spare','action':'script','resources':[],'actual_runtime_slots':4,'execution':{'model':'synthetic','reasoning_effort':'synthetic','spawn_call_id':'synthetic','spawn_evidence':f(base/'evidence.txt')}})
            c.execute(s,'release',{'owner':'synthetic'}); result=c.execute(s,'source-adopt',{'goal':'script','handoff':f(fixture['handoff'])})
            self.assertEqual(result['purpose'],'prerequisite'); self.assertEqual(c.intake(s)['goals'],['prompts']); self.assertNotIn('script',s['goals'])
            with self.assertRaisesRegex(ValueError,'REMAKE_BOTH_PARENTS_REQUIRED'): c.execute(s,'claim',{'phase':'creative','team':'prompt'})
    def test_existing_post_checks_real_streams_scope_and_stale_review(self):
        ff=os.environ.get('NOVEL_VIDEO_FFMPEG') or shutil.which('ffmpeg'); probe=os.environ.get('NOVEL_VIDEO_FFPROBE') or shutil.which('ffprobe')
        if not ff or not probe: self.skipTest('ffmpeg and ffprobe required')
        video=self.root/'downloads'/'synthetic.mp4'
        subprocess.run([str(ff),'-v','error','-f','lavfi','-i','color=c=black:s=64x64:r=10','-f','lavfi','-i','sine=frequency=440','-t','0.3','-c:v','mpeg4','-c:a','aac',str(video)],check=True)
        self.source={'path':str(video),'sha256':c.digest(video)}; s=self.state(['post'],'existing')
        proof=self.root/'downloads'/'review-evidence.txt'; proof.write_text('SYNTHETIC REVIEW ONLY',encoding='utf8'); ev={'path':str(proof),'sha256':c.digest(proof)}
        def put(name,obj):
            p=self.root/'downloads'/name; p.write_text(json.dumps(obj),encoding='utf8'); return {'path':str(p),'sha256':c.digest(p)}
        def review(subject,goal=None):
            person={'version':subject,'at':'2026-01-01T11:00:00Z','observation':'synthetic','evidence':ev}
            row={'project_id':'unified','scope':['01'],'subject_sha256':subject,'evidence_kind':'actual_view_listen','observation':'synthetic','open_issues':[],'evidence':ev,'author':'a','author_review':dict(person,reviewer='a'),'main_review':dict(person,reviewer='b'),'partner_review':dict(person,reviewer='c'),'discussion_at':'2026-01-01T12:00:00Z','discussion':'synthetic'}
            if goal: row['goal']=goal
            return put(('post-' if goal else 'source-')+'review.json',row)
        episodes={'01':self.source}; src_subject=c.semantic_hash({'project_id':'unified','scope':['01'],'episodes':episodes})
        d={'scope':['01'],'episodes':episodes,'ffprobe':{'path':str(probe),'sha256':c.digest(probe)},'review':review(src_subject)}
        c.execute(s,'import-media',d)
        outputs={'01':self.source}; subject=c.semantic_hash({'goal':'post','project_id':'unified','inputs':episodes,'scope':['01'],'outputs':outputs})
        c.execute(s,'goal-record',{'goal':'post','scope':['01'],'outputs':outputs,'review':review(subject,'post')})
        self.assertTrue(c.selected_goal_status(s)['complete'])
        original=video.read_bytes(); video.write_bytes(original+b'changed')
        self.assertFalse(c.selected_goal_status(s)['complete'])
        video.write_bytes(original)
        c.execute(s,'finalize',{}); self.assertTrue(s['finished'])
        with self.assertRaisesRegex(ValueError,'PROJECT_FINISHED_EXPLICIT_REVISION_REQUIRED'): c.execute(s,'goal-record',{'goal':'post'})
        new_intake=c.read(s['workflow_intake']['path']); new_intake['goals']=['final']; next_ref=put('synthetic-next-intake.json',new_intake)
        change=put('synthetic-next-decision.json',{'project_id':'unified','previous_intake_sha256':s['workflow_intake']['sha256'],'intake_sha256':next_ref['sha256'],'authorized_by':'SYNTHETIC','user_decision':'SYNTHETIC staged continuation','evidence':ev})
        c.execute(s,'update-intake',{'workflow_intake':next_ref,'decision':change}); self.assertIsNone(s['finished']); self.assertTrue(s['settings']['require_hd']); self.assertEqual(len(s['finished_history']),1)
        hd_decision=put('no-hd.json',{'project_id':'unified','source_sha256':self.source['sha256'],'require_hd':False,'authorized_by':'SYNTHETIC','user_decision':'SYNTHETIC TEST ONLY','evidence':ev})
        final=self.state(['final'],'existing',settings={'require_hd':False,'require_hd_decision':hd_decision})
        c.execute(final,'import-media',d)
        manifest=put('sfx-manifest.json',{'interface_version':'sfx-timeline/v1','final_video':str(video),'events':[{'id':'synthetic-event','existing_audio_check':{'status':'present','evidence':'SYNTHETIC'}}]})
        sq=c.read(review(self.source['sha256'],'post')['path']); sq.update(episode='01',mixed_video_sha256=self.source['sha256'],reviewer='a'); sr=put('sfx-review.json',sq)
        c.execute(final,'sfx',{'episode':'01','mode':'existing','manifest':manifest,'mixed_video':self.source,'review_evidence':sr,'ffmpeg':{'path':str(ff),'sha256':c.digest(ff)}})
        def doc(name,content):
            p=self.root/'downloads'/name; p.write_text(content,encoding='utf8'); return {'path':str(p),'sha256':c.digest(p)}
        srt=doc('synthetic.srt','1\n00:00:00,000 --> 00:00:00,300\nSYNTHETIC\n'); ass=doc('synthetic.ass','[Events]\nDialogue: SYNTHETIC\n')
        outputs={'01':{'mp4':self.source,'srt':srt,'ass':ass}}; subject=c.semantic_hash(outputs)
        qa=c.read(review(subject,'post')['path']); qa.update(reviewer='a',episode_checks={'01':{'subtitles_seen':True,'sfx_heard':True,'no_bgm':True,'observation':'SYNTHETIC','mp4_sha256':self.source['sha256'],'srt_sha256':srt['sha256'],'ass_sha256':ass['sha256']}})
        assembly=put('assembly.json',{'project_id':'unified','scope':['01'],'kind':'ffmpeg','timeline':{'timebase':'locked_edit','file':ev},'reviewer':'a','observation':'SYNTHETIC','open_issues':[],'raw_sha256':{'01':self.source['sha256']},'pre_sfx_sha256':{'01':self.source['sha256']},'manifest':ev,'execution_report':ev,'evidence':ev})
        final_data={'scope':['01'],'outputs':outputs,'qa':qa,'assembly_evidence':assembly,'sfx_evidence':ev}
        c.execute(final,'finalize',final_data)
        self.assertTrue(c.selected_goal_status(final)['complete']); video.write_bytes(original+b'changed')
        self.assertFalse(c.selected_goal_status(final)['complete']); video.write_bytes(original)
        multi=copy.deepcopy(final); multi['finished']=None
        intake=c.read(multi['workflow_intake']['path']); intake['goals']=['post','final']
        multi['workflow_intake']=put('multi-intake.json',intake)
        post_outputs={'01':self.source}
        post_subject=c.semantic_hash({'goal':'post','project_id':'unified','inputs':episodes,'scope':['01'],'outputs':post_outputs})
        post={'goal':'post','scope':['01'],'outputs':post_outputs,'review':review(post_subject,'post')}
        with self.assertRaisesRegex(ValueError,'SELECTED_GOALS_INCOMPLETE:post:'): c.execute(multi,'finalize',final_data)
        self.assertIsNone(multi['finished'])
        c.execute(multi,'goal-record',post)
        invalid=copy.deepcopy(final_data); invalid['outputs']['01']['srt']=ass
        with self.assertRaisesRegex(ValueError,'SELECTED_GOALS_INCOMPLETE:final:'): c.execute(multi,'finalize',invalid)
        self.assertIsNone(multi['finished'])
        c.execute(multi,'finalize',final_data)
        self.assertTrue(c.selected_goal_status(multi)['complete'])

        legacy=copy.deepcopy(multi); legacy['finished']=None; legacy['goals']={}
        c.save(self.root,legacy,'init',{'input':{'workflow_intake':dict(legacy['workflow_intake'],path='downloads/multi-intake.json')},'result':{'project_id':'unified'}})
        legacy['finished']=copy.deepcopy(final_data)
        c.save(self.root,legacy,'finalize',{'input':final_data,'result':{'status':'finished'}})
        self.assertEqual(c.selected_goal_status(legacy)['goals'],{'post':'blocked','final':'complete'})
        with self.assertRaisesRegex(ValueError,'PROJECT_FINISHED_EXPLICIT_REVISION_REQUIRED'): c.execute(legacy,'sfx',{})
        with self.assertRaisesRegex(ValueError,'PROJECT_FINISHED_EXPLICIT_REVISION_REQUIRED'): c.execute(legacy,'goal-record',{'goal':'assets'})
        altered=copy.deepcopy(legacy); altered['finished']['scope']=[]
        with self.assertRaisesRegex(ValueError,'LEGACY_FINAL_HISTORY_REQUIRED'): c.execute(altered,'goal-record',post)
        altered=copy.deepcopy(legacy); altered['workflow_intake']=put('different-intake.json',intake)
        with self.assertRaisesRegex(ValueError,'LEGACY_FINAL_INTAKE_MISMATCH'): c.execute(altered,'goal-record',post)
        bad=copy.deepcopy(post); bad['scope']=[]
        with self.assertRaisesRegex(ValueError,'GOAL_SCOPE_MISMATCH'): c.execute(legacy,'goal-record',bad)
        video.write_bytes(original+b'changed')
        with self.assertRaisesRegex(ValueError,'INTAKE_FILE_CHANGED|FILE_MISSING_OR_CHANGED'): c.execute(legacy,'goal-record',post)
        video.write_bytes(original)
        subtitle=Path(srt['path']); original_subtitle=subtitle.read_bytes(); subtitle.write_bytes(original_subtitle+b'changed')
        with self.assertRaisesRegex(ValueError,'FILE_MISSING_OR_CHANGED'): c.execute(legacy,'goal-record',post)
        subtitle.write_bytes(original_subtitle)
        first=sorted((self.root/'work'/'novel-video-records').glob('*.json'))[0]
        original_event=first.read_bytes(); event=c.read(first); event['action']='goal-record'; event['data']['input']['goal']='post'
        first.write_text(json.dumps(event),encoding='utf8')
        with self.assertRaisesRegex(ValueError,'LEGACY_GOAL_ALREADY_RECORDED'): c.execute(legacy,'goal-record',post)
        first.write_bytes(original_event)
        request=put('post-request.json',post)
        cmd=[sys.executable,'-B','-X','utf8',str(SCRIPT),'goal-record','--root',str(self.root),'--data',request['path']]
        result=subprocess.run(cmd,capture_output=True,text=True,encoding='utf8')
        self.assertEqual(result.returncode,0,result.stderr)
        persisted=c.read(self.root/'work'/'novel-video.json')
        self.assertEqual(persisted['legacy_goal_recoveries'][0]['goal'],'post')
        self.assertTrue(c.selected_goal_status(persisted)['complete'])
        with self.assertRaisesRegex(ValueError,'PROJECT_FINISHED_EXPLICIT_REVISION_REQUIRED'): c.execute(persisted,'goal-record',post)
        with self.assertRaisesRegex(ValueError,'PROJECT_FINISHED_EXPLICIT_REVISION_REQUIRED'): c.execute(persisted,'finalize',final_data)

class TestPortableConfig(unittest.TestCase):
    def test_remake_dependencies_follow_configured_root_across_junction(self):
        if os.name!='nt': self.skipTest('Windows junction layout')
        self.addCleanup(setattr, c, 'ACTIVE_CONFIG', copy.deepcopy(c.ACTIVE_CONFIG))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); project=root/'project.json'; project.write_text(json.dumps({'project_id':'synthetic'}),encoding='utf8')
            adoption=root/'adoption.json'; adoption.write_text('{}',encoding='utf8'); adoption_ref={'path':str(adoption),'sha256':c.digest(adoption)}
            for layout in ('portable','junction','maintenance'):
                with self.subTest(layout=layout):
                    skills=root/layout/'skills'; skills.mkdir(parents=True)
                    target=root/layout/'physical-remake' if layout=='junction' else skills/'drama-remake-adaptation-pipeline'
                    scripts=target/'scripts'; scripts.mkdir(parents=True)
                    # SIMULATED dependency files; this test exercises path resolution only.
                    for name in ('unified_remake.py','pipeline.py','source_evidence.py','generation_review.py'): (scripts/name).write_text('SYNTHETIC',encoding='utf8')
                    if layout=='junction':
                        subprocess.run(['cmd','/c','mklink','/J',str(skills/'drama-remake-adaptation-pipeline'),str(target)],check=True,capture_output=True)
                    prompt=skills/'drama-prompt-generator'/'scripts'; prompt.mkdir(parents=True); (prompt/'remake_contract.py').write_text('SYNTHETIC',encoding='utf8')
                    setup=skills/'novel-video-workflow-setup'/'scripts'; setup.mkdir(parents=True); shutil.copyfile(SCRIPT.parent/'workflow_intake.py',setup/'workflow_intake.py')
                    text_target=root/layout/'physical-text' if layout=='junction' else skills/'hit-drama-novel-adapter'
                    text_scripts=text_target/'scripts'; text_scripts.mkdir(parents=True); (text_scripts/'unified_text.py').write_text('SYNTHETIC',encoding='utf8'); (text_target/'SKILL.md').write_text('SYNTHETIC',encoding='utf8')
                    if layout=='junction':
                        subprocess.run(['cmd','/c','mklink','/J',str(skills/'hit-drama-novel-adapter'),str(text_target)],check=True,capture_output=True)
                    work=root/layout/'work'; work.mkdir(); state={'project_root':str(root/layout),'project_id':'synthetic','source':{},'workflow_intake':{},'modules':{'text':{'contract_major':1,'producer_file':{'path':str(text_scripts/'unified_text.py'),'sha256':c.digest(text_scripts/'unified_text.py')},'contract_file':{'path':str(text_target/'SKILL.md'),'sha256':c.digest(text_target/'SKILL.md')}}}}
                    (work/'novel-video.json').write_text(json.dumps(state),encoding='utf8')
                    completed=subprocess.CompletedProcess([],0,stdout=json.dumps({'status':'PASS','source_evidence':{'coverage_verified':True,'status':'SIMULATED'}}),stderr='')
                    with mock.patch.object(c,'ACTIVE_CONFIG',{}), mock.patch.dict(os.environ,{'NOVEL_VIDEO_SKILLS_ROOT':str(skills)}), mock.patch.object(c,'match_specialist_intake'), mock.patch.object(c.subprocess,'run',return_value=completed):
                        report=c.remake_preflight({'project_id':'synthetic'},project,adoption_ref,'analyze',require_pin=False,stage='analysis')
                        self.assertEqual(c.text_checker(state)[1],(text_scripts/'unified_text.py').resolve())
                    self.assertEqual(report['_contract_sha256'],c.digest(prompt/'remake_contract.py'))
    def managed_fixture(self, root):
        for directory in ('downloads','work','outputs','.novel-video/preflight','.agents/skills/drama-novel-video-controller/scripts'):
            (root/directory).mkdir(parents=True,exist_ok=True)
        source=root/'downloads/fixture.txt'; source.write_text('SYNTHETIC init only; no external calls',encoding='utf8')
        script=root/'.agents/skills/drama-novel-video-controller/scripts/controller.py'; shutil.copyfile(SCRIPT,script)
        (root/'novel-video.config.json').write_text(json.dumps({'skills_root':'.agents/skills','project_root':'.','temp_root':'.novel-video/temp','cache_root':'.novel-video/cache'}),encoding='utf8')
        (root/'AGENTS.md').write_text('<!-- novel-video-workflow:begin -->\nSynthetic fixture\n<!-- novel-video-workflow:end -->',encoding='utf8')
        (root/'.novel-video/preflight/read.json').write_text('{"fixture_only":true}',encoding='utf8')
        rel=script.relative_to(root).as_posix()
        (root/'.novel-video/install-state.json').write_text(json.dumps({'schema_version':1,'name':'novel-video-workflow','entry_file':'AGENTS.md','managed_files':{rel:{'sha256':c.digest(script)}},'governance_files':{}}),encoding='utf8')
        ref={'path':str(source),'sha256':c.digest(source)}
        return {'project_id':'synthetic-portable-init','source':ref,'workflow_intake':synthetic_intake(root,'synthetic-portable-init',ref),'settings':{'language':'es','aspect_ratio':'9:16','image_route':'builtin','sfx_library':'synthetic-only','approved_budget':'1','authorization':ref}}

    def test_managed_metadata_allows_new_project_but_keeps_work_guard(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ,{},clear=True):
            root=Path(tmp); data=self.managed_fixture(root)
            self.assertEqual(c.initialize(root,data)['project_id'],'synthetic-portable-init')
            (root/'work/old-project.json').write_text('{}',encoding='utf8')
            with self.assertRaisesRegex(ValueError,'NEW_PROJECT_WORK_MUST_BE_EMPTY'): c.initialize(root,data)

    def test_managed_metadata_rejects_changed_file_and_unknown_root(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ,{},clear=True):
            root=Path(tmp); data=self.managed_fixture(root)
            script=root/'.agents/skills/drama-novel-video-controller/scripts/controller.py'; script.write_text('changed',encoding='utf8')
            with self.assertRaisesRegex(ValueError,'PORTABLE_MANAGED_FILE_CHANGED'): c.initialize(root,data)
            (root/'unknown-old-project.txt').write_text('old',encoding='utf8')
            with self.assertRaisesRegex(ValueError,'NEW_PROJECT_ROOT_REQUIRED'): c.initialize(root,data)

    def test_incomplete_installation_cannot_initialize(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ,{},clear=True):
            root=Path(tmp); data=self.managed_fixture(root)
            (root/'.novel-video/install-transaction.json').write_text('{"status":"publishing"}',encoding='utf8')
            with self.assertRaisesRegex(ValueError,'PORTABLE_INSTALLATION_INCOMPLETE'): c.initialize(root,data)

    def test_discovery_relative_paths_override_and_missing_explicit(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ,{},clear=True):
            root=Path(tmp); project=root/'project'; nested=project/'work'; nested.mkdir(parents=True)
            config=project/'novel-video.config.json'; config.write_text(json.dumps({'skills_root':'.agents/skills','project_root':'.','temp_root':'temp','cache_root':'cache','tools':{'ffmpeg':'tools/ffmpeg','ffprobe':None},'sfx_library':'sfx','reference_library':None}),encoding='utf8')
            data=c.load_config(nested)
            self.assertEqual(data['skills_root'],str((project/'.agents/skills').resolve()))
            self.assertEqual(data['tools']['ffmpeg'],str((project/'tools/ffmpeg').resolve())); self.assertNotIn('ffprobe',data['tools']); self.assertNotIn('reference_library',data)
            with mock.patch.object(c,'ACTIVE_CONFIG',data):
                self.assertEqual(c.formal_skill_path('example'),(project/'.agents/skills/example').resolve())
                with mock.patch.dict(os.environ,{'NOVEL_VIDEO_SKILLS_ROOT':str(root/'override')}):
                    with self.assertRaisesRegex(ValueError,'SKILLS_ROOT_CONFIG_MISMATCH'): c.skills_root()
                with mock.patch.dict(os.environ,{'NOVEL_VIDEO_SKILLS_ROOT':data['skills_root']}):
                    self.assertEqual(c.skills_root(),Path(data['skills_root']))
            with mock.patch.dict(os.environ,{'NOVEL_VIDEO_CONFIG':str(root/'missing.json')}):
                with self.assertRaisesRegex(ValueError,'CONFIG_FILE_NOT_FOUND'): c.load_config(nested)
            other=root/'elsewhere.json'; other.write_text(json.dumps({'skills_root':'other','project_root':'.','temp_root':'temp','cache_root':'cache'}),encoding='utf8')
            with mock.patch.dict(os.environ,{'NOVEL_VIDEO_CONFIG':str(other)}): self.assertEqual(c.load_config(nested)['skills_root'],str((root/'other').resolve()))
            other.write_text(json.dumps({'skills_root':'other'}),encoding='utf8')
            with mock.patch.dict(os.environ,{'NOVEL_VIDEO_CONFIG':str(other)}):
                with self.assertRaisesRegex(ValueError,'CONFIG_PATH_REQUIRED:project_root'): c.load_config(nested)
    def test_skills_root_keeps_logical_install_and_standalone_codex_home(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ,{},clear=True), mock.patch.object(c,'ACTIVE_CONFIG',{}):
            root=Path(tmp)
            with mock.patch.object(c,'__file__',str(root/'project/.agents/skills/drama-novel-video-controller/scripts/controller.py')):
                self.assertEqual(c.skills_root(),(root/'project/.agents/skills').resolve())
            with mock.patch.object(c,'__file__',str(root/'standalone/controller/scripts/controller.py')), mock.patch.dict(os.environ,{'CODEX_HOME':str(root/'codex')}):
                self.assertEqual(c.skills_root(),(root/'codex/skills').resolve())
    def test_doctor_cli_discovers_project_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            project=Path(tmp); nested=project/'work'; nested.mkdir()
            (project/'novel-video.config.json').write_text(json.dumps({'skills_root':'.agents/skills','project_root':'.','temp_root':'temp','cache_root':'cache'}),encoding='utf8')
            env=dict(os.environ); env['PYTHONIOENCODING']='utf-8'; env.pop('NOVEL_VIDEO_CONFIG',None); env.pop('NOVEL_VIDEO_SKILLS_ROOT',None)
            result=subprocess.run([sys.executable,str(SCRIPT),'doctor','--root',str(nested)],capture_output=True,text=True,encoding='utf8',env=env,check=True)
            report=json.loads(result.stdout)
            self.assertEqual(report['skills_root'],str((project/'.agents/skills').resolve()))
            self.assertFalse(report['installed_here']); self.assertEqual(report['offline_interfaces'],'NOT_VERIFIED')
            self.assertEqual(report['offline_test_cwd'],str(nested))

    def test_candidate_cannot_replace_selected_active_manifest(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ,{},clear=True):
            root=Path(tmp); active=root/'active'; candidate=root/'candidate'
            for folder,version in ((active,'current'),(candidate,'old')):
                package=folder/'drama-prompt-generator'; package.mkdir(parents=True)
                for name in ('producer.py','contract.py'): (package/name).write_text(version+name,encoding='utf8')
                manifest={'name':'drama-prompt-generator','version':version,'revision':1,'files':[{'path':name,'sha256':c.digest(package/name)} for name in ('producer.py','contract.py')]}
                (package/'bundle-manifest.json').write_text(json.dumps(manifest),encoding='utf8')
            package=candidate/'drama-prompt-generator'
            file=lambda p:{'path':str(p),'sha256':c.digest(p)}
            pin={'producer_version':'old','execution_revision':1,'execution_manifest':file(package/'bundle-manifest.json'),'producer_file':file(package/'producer.py'),'contract_file':file(package/'contract.py')}
            with mock.patch.object(c,'ACTIVE_CONFIG',{'skills_root':str(active)}):
                with self.assertRaisesRegex(ValueError,'FORMAL_EXECUTION_PACKAGE_CHANGED'): c.verify_current_execution_pin('prompt',pin)
            with mock.patch.object(c,'ACTIVE_CONFIG',{'skills_root':str(candidate)}): c.verify_current_execution_pin('prompt',pin)

    def test_doctor_never_promotes_historical_evidence(self):
        result=c.doctor(); self.assertEqual(result['offline_interfaces'],'NOT_VERIFIED'); self.assertIn('HISTORICAL_EVIDENCE_NOT_MIGRATED',result['offline_evidence_issues'])

class TestController(unittest.TestCase):
    def require_tool(self, name):
        value=os.environ.get('NOVEL_VIDEO_'+name.upper()) or c.ACTIVE_CONFIG.get('tools',{}).get(name) or shutil.which(name)
        if not value or not Path(value).is_file(): self.skipTest(name+' not available: set NOVEL_VIDEO_'+name.upper()+' or tools.'+name+' in NOVEL_VIDEO_CONFIG')
        return Path(value).resolve()
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name); self.formal={}; self.formal_patch=mock.patch.object(c,'formal_skill_path',side_effect=lambda name:self.formal[name]); self.formal_patch.start(); (self.root/'downloads').mkdir(); (self.root/'work').mkdir(); self.f=self.root/'downloads'/'fixture.txt'; self.f.write_text('SYNTHETIC - no human review',encoding='utf8')
        self.ref={'path':str(self.f),'sha256':c.digest(self.f)}
        self.execution={'model':'gpt-6.1-terra','reasoning_effort':'xhigh','spawn_call_id':'SYNTHETIC','spawn_evidence':self.ref}
        self.d={'project_id':'fixture','source':self.ref,'workflow_intake':synthetic_intake(self.root,'fixture',self.ref),'settings':{'language':'es','aspect_ratio':'9:16','image_route':'builtin','sfx_library':'test','approved_budget':'100','authorization':self.ref}}
        self.s=c.initialize(self.root,self.d)
        rows=[{'id':'image1','code':'C1','kind':'image','entity':'person1','state':'base','owner':'user','role':'principal','prompt_resource_id':'image1','design_sha256':'a'*64,'source_locator':'line1','required':True,'scope':['01'],'dependencies':[],'boundaries':[]},
              {'id':'image2','code':'S1','kind':'image','entity':'scene1','state':'day','owner':'system','role':'other','design_sha256':'a'*64,'source_locator':'line2','required':True,'scope':['02'],'dependencies':[],'boundaries':[]},
              {'id':'prompt1','code':'EP01_A','kind':'prompt','entity':'ep1','state':'text','owner':'system','source_locator':'line3','required':True,'scope':['01'],'dependencies':['image1'],'boundaries':[]},
              {'id':'prompt2','code':'EP02_A','kind':'prompt','entity':'ep2','state':'text','owner':'system','source_locator':'line4','required':True,'scope':['02'],'dependencies':['image2'],'boundaries':[]}]
        self.inv=self.root/'fake-inventory.json'; self.inv.write_text(json.dumps({'project_id':'fixture','source_sha256':self.ref['sha256'],'coverage_complete':True,'episodes':['01','02'],'entries':rows}),encoding='utf8')
        self.invref={'path':str(self.inv),'sha256':c.digest(self.inv)}
        c.execute(self.s,'freeze',{'fixture_only':True,'file':self.invref,'review_evidence':self.ref})
    def tearDown(self): self.formal_patch.stop(); self.tmp.cleanup()
    def module_fixture(self,name,version):
        folder=self.root/('module-'+name+'-'+version); folder.mkdir(exist_ok=True)
        for n in ('producer.py','contract.py','helper.py'): (folder/n).write_text('SYNTHETIC '+name+' '+version+' '+n,encoding='utf8')
        f=lambda p:{'path':str(p),'sha256':c.digest(p)}
        entries=[{'path':n,'sha256':c.digest(folder/n)} for n in ('producer.py','contract.py','helper.py')]
        manifest=folder/'bundle-manifest.json'; manifest.write_text(json.dumps({'name':'drama-prompt-generator' if name=='prompt' else None,'package_name':'drama-asset-workflow' if name=='asset' else None,'version':version,'candidate_revision':1,'files':entries}),encoding='utf8'); self.formal['drama-prompt-generator' if name=='prompt' else 'drama-asset-workflow']=folder
        return {'name':name,'producer_version':version,'contract_major':1,'semantic_fingerprint':'a'*64,'producer_file':f(folder/'producer.py'),'contract_file':f(folder/'contract.py'),'execution_manifest':f(manifest)}
    def test_formal_package_current_and_copied_old_rejected(self):
        old=self.module_fixture('prompt','one'); c.execute(self.s,'module',old); old_pin=copy.deepcopy(self.s['modules']['prompt']); self.module_fixture('prompt','two')
        with self.assertRaisesRegex(ValueError,'FORMAL_EXECUTION_PACKAGE_CHANGED'): c.verify_current_execution_pin('prompt',old_pin)
        with self.assertRaisesRegex(ValueError,'FORMAL_EXECUTION_PACKAGE_CHANGED'): c.execute(self.s,'reserve',{'kind':'voice','logical_id':'V1'})
        self.s['reservations']['unknown']={'kind':'voice','logical_id':'V1','status':'reserved','amount':'1','charged':None};c.execute(self.s,'resolve',{'reservation_id':'unknown','status':'failed','charged':'1','task_id':'SYNTHETIC','task_evidence':self.ref});self.assertEqual(self.s['reservations']['unknown']['charged'],'1')
        c.execute(self.s,'pause',{});c.execute(self.s,'resume',{})
    def test_formal_manifest_change_between_checks_is_blocked(self):
        old=self.module_fixture('prompt','1');c.execute(self.s,'module',old);pin=self.s['modules']['prompt'];official=self.root/'official-copy';shutil.copytree(Path(old['execution_manifest']['path']).parent,official);self.formal['drama-prompt-generator']=official;target=official/'bundle-manifest.json';original=c.digest;hits=[]
        def shifting(path):
            if Path(path).resolve()==target.resolve():
                hits.append(1);return original(path) if len(hits)==1 else 'f'*64
            return original(path)
        with mock.patch.object(c,'digest',side_effect=shifting):
            with self.assertRaisesRegex(ValueError,'FILE_MISSING_OR_CHANGED'):c.verify_current_execution_pin('prompt',pin)
        self.assertEqual(len(hits),2)
    def test_formal_asset_main_and_cast_identities(self):
        main=self.module_fixture('asset','1'); c.execute(self.s,'module',main); c.verify_current_execution_pin('asset',self.s['modules']['asset'])
        manifest=Path(main['execution_manifest']['path']); data=c.read(manifest);data['package_name']='drama-asset-workflow-cast-plan';manifest.write_text(json.dumps(data),encoding='utf8'); cast=dict(main,execution_manifest={'path':str(manifest),'sha256':c.digest(manifest)});self.formal['drama-asset-workflow-cast-plan']=manifest.parent
        c.verify_current_execution_pin('asset',dict(cast,execution_revision=1))
    def test_sfx_main_audio_and_processor_binding(self):
        folder=self.root/'ffmpeg-skill';(folder/'scripts').mkdir(parents=True);processor=folder/'scripts'/'audio.py';processor.write_text('SYNTHETIC',encoding='utf8');self.formal['ffmpeg-skill']=folder
        sound={'input_source':str(self.f),'main_source':str(self.f),'main_stream':0,'main_filters':[],'whole_mix_filters':['apad,atrim=0:2.000'],'processor_source':str(processor)}
        for key in ('input_sha256_before','input_sha256_after','main_sha256_before','main_sha256_after'):sound[key]=self.ref['sha256']
        for key in ('processor_sha256_before','processor_sha256_after'):sound[key]=c.digest(processor)
        c.verify_mix_main(sound,self.f,self.ref['sha256'])
        for patch in ({'main_source':str(processor)},{'main_filters':['volume=0']},{'whole_mix_filters':['afade=t=out']},{'input_sha256_after':'bad'},{'processor_sha256_before':'bad'},{'processor_source':str(self.f)}):
            with self.assertRaises(ValueError):c.verify_mix_main(dict(sound,**patch),self.f,self.ref['sha256'])
        with self.assertRaises(ValueError):c.verify_mix_main({k:v for k,v in sound.items() if k!='main_source'},self.f,self.ref['sha256'])
        race=dict(sound,processor_sha256_before='a'*64,processor_sha256_after='b'*64)
        with mock.patch.object(c,'digest',side_effect=['a'*64,'b'*64]) as d:
            with self.assertRaisesRegex(ValueError,'PROCESSOR_MISMATCH'):c.verify_mix_main(race,self.f,self.ref['sha256'])
            self.assertEqual(d.call_count,1)
    def test_sfx_actual_graph_log_and_duration(self):
        graph='[0:a:0]anull[main];[1:a:0]volume=0dB,atrim=0:2.000[effects];[main][effects]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[mixfx];[mixfx]apad,atrim=0:2.000[out]'
        argv=['ffmpeg','-i',str(self.f),'-i',str(self.f),'-filter_complex',graph,'-map','[out]','-map','0:v:0',str(self.f)]; sound={'executed_argv':argv,'whole_mix_filters':['apad,atrim=0:2.000']}; report={'audio':sound,'commands':[shlex.join(argv)]}; receipt={'sample_rate':48000,'duration_samples':96000};result=mock.Mock(returncode=0,stdout=json.dumps({'streams':[{'duration_ts':2000,'time_base':'1/1000'}]}))
        with mock.patch.object(c.subprocess,'run',return_value=result):
            c.verify_mix_graph(report,self.f,self.f,self.f,receipt,self.ref)
            wrong=copy.deepcopy(report);wrong['commands']=['different']
            with self.assertRaisesRegex(ValueError,'ARGV_LOG_MISMATCH'):c.verify_mix_graph(wrong,self.f,self.f,self.f,receipt,self.ref)
            wrong=copy.deepcopy(report);wrong['audio']['executed_argv'][6]='[1:a:0]anull[out]';wrong['commands']=[shlex.join(wrong['audio']['executed_argv'])]
            with self.assertRaisesRegex(ValueError,'GRAPH_MISMATCH'):c.verify_mix_graph(wrong,self.f,self.f,self.f,receipt,self.ref)
            wrong=copy.deepcopy(report);wrong['audio']['executed_argv'][6]=graph.replace('2.000','1.000');wrong['audio']['whole_mix_filters']=['apad,atrim=0:1.000'];wrong['commands']=[shlex.join(wrong['audio']['executed_argv'])]
            with self.assertRaisesRegex(ValueError,'DURATION_MISMATCH'):c.verify_mix_graph(wrong,self.f,self.f,self.f,receipt,self.ref)
            wrong=copy.deepcopy(report);wrong['audio']['executed_argv'][8]='0:a:0';wrong['commands']=[shlex.join(wrong['audio']['executed_argv'])]
            with self.assertRaisesRegex(ValueError,'MAP_MISMATCH'):c.verify_mix_graph(wrong,self.f,self.f,self.f,receipt,self.ref)
    def test_duration_uses_verified_first_line(self):
        path=self.root/'rendered-duration.txt'
        for line,expected in [('第01集 A段 4秒',4),('第01集 A段 4.1秒',5),('第01集 A段 1e+01秒',10)]:
            path.write_text(line,encoding='utf8');self.assertEqual(c.prompt_seconds(path),expected)
        self.assertEqual(format(sum([2.0000002,2.0000002]),'.6g'),'4');self.assertEqual(c.prompt_seconds((path.write_text('第01集 A段 4秒',encoding='utf8') and path)),4)
        path.write_text('SYNTHETIC no duration',encoding='utf8')
        with self.assertRaisesRegex(ValueError,'PROMPT_RENDERED_DURATION_REQUIRED'):c.prompt_seconds(path)
    def test_formal_always_blocked_without_adapter(self):
        self.s['settings'].update(platform_kind='dreama',platform_project_id='fixture')
        with self.assertRaisesRegex(ValueError,'PRODUCTION_SPECIALIST_HANDOFF_REQUIRED'): c.ready(self.s)
    def test_freeze_requires_fixture_label(self):
        self.s['freeze']=None
        with self.assertRaisesRegex(ValueError,'FILE_REFERENCE_REQUIRED'): c.execute(self.s,'freeze',{'file':self.invref,'review_evidence':self.ref})
    def test_episode_and_resource_claims(self):
        def claim(owner,ep,resources=[]): return c.execute(self.s,'claim',{'owner':owner,'phase':'creative','team':'asset','episode':ep,'resources':resources,'actual_runtime_slots':9,'execution':self.execution})
        claim('a','01',['clipboard']);
        with self.assertRaisesRegex(ValueError,'EPISODE_OWNER_TRANSFER_REQUIRED|EPISODE_ALREADY_CLAIMED'): claim('b','01')
        with self.assertRaisesRegex(ValueError,'EXCLUSIVE_RESOURCE_BUSY'): claim('b','02',['clipboard'])
        claim('b','02'); c.execute(self.s,'release',{'owner':'a'})
        with self.assertRaisesRegex(ValueError,'EPISODE_OWNER_TRANSFER_REQUIRED'): claim('c','01')
        c.execute(self.s,'transfer',{'episode':'01','old_owner':'a','new_owner':'c','exit_evidence':self.ref}); claim('c','01')
    def test_focus_is_a_separate_exclusive_lease(self):
        for owner in ('a','b'): c.execute(self.s,'claim',{'owner':owner,'phase':'creative','team':'asset','resources':[],'actual_runtime_slots':9,'execution':self.execution})
        c.execute(self.s,'lease',{'owner':'a','resources':['account-clipboard-focus']})
        with self.assertRaisesRegex(ValueError,'EXCLUSIVE_RESOURCE_BUSY'): c.execute(self.s,'lease',{'owner':'b','resources':['account-clipboard-focus']})
        c.execute(self.s,'unlease',{'owner':'a','resources':['account-clipboard-focus']}); c.execute(self.s,'lease',{'owner':'b','resources':['account-clipboard-focus']})
    def test_execution_model_requires_spawn_evidence(self):
        with self.assertRaisesRegex(ValueError,'ACTUAL_AGENT_EXECUTION_RECORD_REQUIRED'):
            c.execute(self.s,'claim',{'owner':'x','phase':'creative','team':'asset','resources':[],'actual_runtime_slots':9})
    def test_doctor_reports_real_installed_surfaces(self):
        result = c.doctor()
        self.assertEqual(result['installed_here'], SCRIPT.parent.parent == c.skills_root()/'drama-novel-video-controller')
        self.assertEqual(set(result['installed_specialists']), {'asset', 'prompt', 'sfx', 'narration'})
        self.assertTrue(result['installed_specialists']['narration']['exists'])
        self.assertEqual(result['platform'], 'NOT_VERIFIED')
    def test_worker_capacity_and_subteams(self):
        for team,count in [('asset',3),('prompt',3),('spare',1)]:
            for n in range(count): c.execute(self.s,'claim',{'owner':team+str(n),'phase':'creative','team':team,'action':'prompt','resources':[],'actual_runtime_slots':9,'execution':self.execution})
        with self.assertRaisesRegex(ValueError,'RUNTIME_CAPACITY_EXCEEDED'): c.execute(self.s,'claim',{'owner':'extra','phase':'creative','team':'spare','action':'prompt','resources':[],'actual_runtime_slots':9,'execution':self.execution})
    def test_existing_work_directory_is_not_new_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'work').mkdir(); (root/'work'/'old-project.txt').write_text('old')
            with self.assertRaisesRegex(ValueError,'NEW_PROJECT_WORK_MUST_BE_EMPTY'): c.initialize(root,self.d)
    def test_pause_resume(self):
        c.execute(self.s,'pause',{})
        with self.assertRaisesRegex(ValueError,'PROJECT_PAUSED'): c.execute(self.s,'claim',{})
        c.execute(self.s,'resume',{}); self.assertFalse(self.s['paused'])
    def test_budget_unknown_retry_and_user_owner(self):
        c.execute(self.s,'claim',{'owner':'a','phase':'creative','team':'asset','resources':['budget'],'actual_runtime_slots':9,'execution':self.execution})
        d={'owner':'a','kind':'image','logical_id':'image2','design_sha256':'a'*64,'amount':'10','authorization':self.ref}
        bad=dict(d,logical_id='image1')
        with self.assertRaisesRegex(ValueError,'USER_OWNED_IMAGE_FORBIDDEN'): c.execute(self.s,'reserve',bad)
        for i in range(3):
            result=c.execute(self.s,'reserve',d)
            with self.assertRaisesRegex(ValueError,'UNRESOLVED_SUBMISSION'): c.execute(self.s,'reserve',d)
            c.execute(self.s,'resolve',{'reservation_id':result['reservation_id'],'status':'failed','charged':'10','task_id':str(i),'task_evidence':self.ref})
        with self.assertRaisesRegex(ValueError,'RETRY_OR_DESIGN_CHANGE_REQUIRES_USER_DECISION'): c.execute(self.s,'reserve',d)
        decision=self.root/'retry.json'; decision.write_text(json.dumps({'project_id':'fixture','logical_id':'image2','kind':'image','design_sha256':'a'*64,'additional_attempts':1,'authorized_by':'synthetic','user_decision':'fixture only','evidence':self.ref}),encoding='utf8'); decision_ref={'path':str(decision),'sha256':c.digest(decision)}
        c.execute(self.s,'authorize-retry',{'decision':decision_ref}); result=c.execute(self.s,'reserve',dict(d,decision_sha256=decision_ref['sha256']))
        c.execute(self.s,'resolve',{'reservation_id':result['reservation_id'],'status':'failed','charged':'2','task_id':'retry','task_evidence':self.ref})
        with self.assertRaisesRegex(ValueError,'RETRY_DECISION_EXHAUSTED'): c.execute(self.s,'reserve',dict(d,decision_sha256=decision_ref['sha256']))
    def test_impact_preserves_other_episode(self):
        for name in ('image1','image2','prompt1','prompt2'): self.s['artifacts'][name]={'file':self.ref}
        self.s['raw']['prompt2']={'video':{'reservation_id':'unaffected','file':self.ref,'qa':self.ref}};self.s['reservations']['unaffected']={'status':'succeeded','quality_status':'adopted'};self.s['bindings']['prompt2']={'receipt':self.ref,'review':self.ref}
        out=c.execute(self.s,'impact',{'targets':['image1'],'apply':True,'change_evidence':self.ref})
        self.assertEqual(out['affected'],['image1','prompt1']); self.assertNotIn('invalidated',self.s['artifacts']['prompt2']);self.assertIn('prompt2',self.s['raw']);self.assertIn('prompt2',self.s['bindings']);self.assertEqual(self.s['reservations']['unaffected']['quality_status'],'adopted')
    def test_success_rejected_quality_allows_retry_but_adopted_does_not(self):
        c.execute(self.s,'claim',{'owner':'a','phase':'creative','team':'asset','resources':['budget'],'actual_runtime_slots':9,'execution':self.execution})
        d={'owner':'a','kind':'image','logical_id':'image2','design_sha256':'a'*64,'amount':'5','authorization':self.ref}
        first=c.execute(self.s,'reserve',d); c.execute(self.s,'resolve',{'reservation_id':first['reservation_id'],'status':'succeeded','charged':'5','task_id':'first','task_evidence':self.ref})
        with self.assertRaisesRegex(ValueError,'SUCCESS_PENDING_QA_OR_ALREADY_ADOPTED'): c.execute(self.s,'reserve',d)
        subject=self.ref['sha256']; base={'observation':'synthetic','version':subject,'at':'2026-01-01T11:00:00Z','evidence':self.ref}
        qa={'project_id':'fixture','logical_id':'image2','kind':'image','task_id':'first','file_sha256':subject,'adopted':False,'evidence_kind':'actual_view_listen','observation':'synthetic only','evidence':self.ref,'author':'author','author_review':dict(base,reviewer='author'),'main_review':dict(base,reviewer='main'),'partner_review':dict(base,reviewer='partner'),'discussion_at':'2026-01-01T12:00:00Z','discussion':'synthetic','open_issues':[]}
        q=self.root/'reject.json';q.write_text(json.dumps(qa),encoding='utf8'); c.execute(self.s,'reject-quality',{'reservation_id':first['reservation_id'],'file':self.ref,'qa':{'path':str(q),'sha256':c.digest(q)},'native_evidence':self.ref})
        second=c.execute(self.s,'reserve',d); self.assertEqual(second['attempt'],2)
    def test_creative_teams_allow_four_plus_two(self):
        for team,count in [('asset',4),('prompt',2)]:
            for n in range(count): c.execute(self.s,'claim',{'owner':team+str(n),'phase':'creative','team':team,'resources':[],'actual_runtime_slots':9,'execution':self.execution})
        self.assertEqual(len(self.s['claims']),6)
        with self.assertRaisesRegex(ValueError,'CREATIVE_POOL_CAPACITY_EXCEEDED'): c.execute(self.s,'claim',{'owner':'extra-prompt','phase':'creative','team':'prompt','resources':[],'actual_runtime_slots':9,'execution':self.execution})
    def test_reviewed_image_and_voice_cannot_be_rejected_or_retried(self):
        inv=c.read(self.inv); inv['entries'].append({'id':'V1','code':'Audio1','kind':'voice','entity':'person1','state':'voice','owner':'system','source_locator':'line1','required':True,'scope':['01'],'dependencies':[],'eligible_image_ids':['image1'],'design_sha256':'b'*64,'boundaries':[]}); self.inv.write_text(json.dumps(inv),encoding='utf8'); self.s['freeze']['file']['sha256']=c.digest(self.inv)
        rows={r['id']:r for r in c.validate_inventory(self.s)['entries']}
        def reviewed(key):
            row=rows[key]; d={k:row[k] for k in ('id','code','kind','entity','state','owner','scope','dependencies')};
            if key=='V1': d.update(audio_resources=voice_resources,reservation_id=voice_reservation_id)
            if key=='image2': d.update(reservation_id=image_reservation_id)
            d.update(producer='synthetic',producer_version='1',interface_version='fixture/1',author='author',evidence_kind='media',file=self.ref,stage_evidence=self.ref);c.execute(self.s,'artifact',d)
            person={'observation':'SYNTHETIC','version':self.ref['sha256'],'at':'2026-01-01T11:00:00Z','evidence':self.ref}
            q={'id':key,'subject_sha256':self.ref['sha256'],'scope':row['scope'],'evidence':self.ref,'author_review':dict(person,reviewer='author'),'main_review':dict(person,reviewer='main'),'partner_review':dict(person,reviewer='partner'),'discussion_at':'2026-01-01T12:00:00Z','discussion':'SYNTHETIC','open_issues':[]};c.execute(self.s,'review',q)
        voice_file=self.root/'voice-resources.json';voice_file.write_text(json.dumps({'protocol':'prompt-generation/1','project_id':'fixture','voice_routes':[{'id':'V1','entity_id':'person1','code':'Audio1','state':'available','resource_id':'voice-item'}],'items':[{'id':'voice-item','kind':'audio','entity_id':'person1','code':'Audio1','selection':'adopted','file':self.ref,'provenance':{'mode':'image_conditioned','reason':'SYNTHETIC','task_id':'V1','voice_prompt_sha256':self.ref['sha256'],'source_image':{'prompt_resource_id':'image1','sha256':self.ref['sha256']},'evidence':self.ref}}]}),encoding='utf8');voice_resources={'path':str(voice_file),'sha256':c.digest(voice_file)};voice_reservation_id=None;image_reservation_id=None
        reviewed('image1'); c.execute(self.s,'claim',{'owner':'a','phase':'creative','team':'asset','resources':['budget'],'actual_runtime_slots':9,'execution':self.execution})
        for kind,key in [('image','image2'),('voice','V1')]:
            d={'owner':'a','kind':kind,'logical_id':key,'amount':'1','authorization':self.ref}
            if kind=='image': d['design_sha256']='a'*64
            else: d.update(source_image_id='image1',voice_prompt=self.ref,design_sha256=c.authoritative_design(self.s,rows[key],kind,{'source_image_id':'image1','voice_prompt':self.ref}))
            r=c.execute(self.s,'reserve',d)
            if kind=='image':
                rr=rows[key]; bd={k:rr[k] for k in ('id','code','kind','entity','state','owner','scope','dependencies')};bd.update(producer='synthetic',producer_version='1',interface_version='fixture/1',author='author',evidence_kind='media',file=self.ref,stage_evidence=self.ref,reservation_id=r['reservation_id'])
                with self.assertRaisesRegex(ValueError,'IMAGE_UNRESOLVED_TASK_BLOCKS_ARTIFACT'):c.execute(self.s,'artifact',bd)
            c.execute(self.s,'resolve',{'reservation_id':r['reservation_id'],'status':'succeeded','charged':'1','task_id':key,'task_evidence':self.ref})
            if kind=='voice': voice_reservation_id=r['reservation_id']
            if kind=='image':
                image_reservation_id=r['reservation_id']; rr=rows[key]; bd={k:rr[k] for k in ('id','code','kind','entity','state','owner','scope','dependencies')};bd.update(producer='synthetic',producer_version='1',interface_version='fixture/1',author='author',evidence_kind='media',file=self.ref,stage_evidence=self.ref)
                with self.assertRaisesRegex(ValueError,'IMAGE_CURRENT_RESERVATION_REQUIRED'):c.execute(self.s,'artifact',bd)
                with self.assertRaisesRegex(ValueError,'IMAGE_CURRENT_RESERVATION_REQUIRED'):c.execute(self.s,'artifact',dict(bd,reservation_id='unknown'))
            if kind=='voice':
                bad=c.read(voice_resources['path']);bad['items'][0]['provenance']['task_id']='wrong-task';badpath=self.root/'wrong-voice-task.json';badpath.write_text(json.dumps(bad),encoding='utf8');badref={'path':str(badpath),'sha256':c.digest(badpath)}
                rr=rows[key]; bd={k:rr[k] for k in ('id','code','kind','entity','state','owner','scope','dependencies')};bd.update(producer='synthetic',producer_version='1',interface_version='fixture/1',author='author',evidence_kind='media',file=self.ref,stage_evidence=self.ref,audio_resources=badref)
                with self.assertRaisesRegex(ValueError,'VOICE_ACTUAL_TASK_HISTORY_MISMATCH'):c.execute(self.s,'artifact',bd)
            reviewed(key)
            qa={'project_id':'fixture','logical_id':key,'kind':kind,'task_id':key,'file_sha256':self.ref['sha256'],'adopted':False,'evidence_kind':'actual_view_listen','observation':'SYNTHETIC','evidence':self.ref}
            q=self.root/(key+'-reject.json');q.write_text(json.dumps(qa),encoding='utf8')
            with self.assertRaisesRegex(ValueError,'ADOPTED_ASSET_REQUIRES_IMPACT'):c.execute(self.s,'reject-quality',{'reservation_id':r['reservation_id'],'file':self.ref,'qa':{'path':str(q),'sha256':c.digest(q)},'native_evidence':self.ref})
            with self.assertRaisesRegex(ValueError,'SUCCESS_PENDING_QA_OR_ALREADY_ADOPTED'):c.execute(self.s,'reserve',d)
            self.assertTrue(c.check_review(self.s,key))
        self.assertEqual(self.s['artifacts']['V1']['voice_source']['source_image_id'],'image1');self.assertEqual(self.s['reservations'][voice_reservation_id]['voice_prompt'],self.ref)
        probe=copy.deepcopy(self.s);c.execute(probe,'release',{'owner':'a'});c.execute(probe,'impact',{'targets':['image2'],'apply':True,'change_evidence':self.ref});self.assertEqual(probe['reservations'][image_reservation_id]['quality_status'],'superseded');self.assertEqual(probe['reservations'][image_reservation_id]['charged'],'1')
        voice_probe=copy.deepcopy(self.s);c.execute(voice_probe,'release',{'owner':'a'});c.execute(voice_probe,'impact',{'targets':['V1'],'apply':True,'change_evidence':self.ref})
        self.assertEqual(voice_probe['reservations'][voice_reservation_id]['quality_status'],'superseded')
        with self.assertRaisesRegex(ValueError,'SUCCESS_AWAITING_QA_REQUIRED'):
            c.execute(voice_probe,'reject-quality',{'reservation_id':voice_reservation_id})
        with self.assertRaisesRegex(ValueError,'VOICE_TASK_NOT_CURRENT'):
            c.match_voice_history(voice_probe,'V1',{'task_id':'V1','voice_prompt_sha256':self.ref['sha256']},'image1',self.ref['sha256'])
        self.s['artifacts']['V1'].pop('voice_source'); request={'id':'V1','audio_resources':voice_resources,'reservation_id':voice_reservation_id}; preview=c.execute(self.s,'voice-source-preview',request);subject=preview['subject_sha256'];person={'observation':'synthetic','version':subject,'at':'2026-01-01T11:00:00Z','evidence':self.ref}
        extra={'project_id':'fixture','subject_sha256':subject,'observation':'synthetic','evidence':self.ref,'author':'a','author_review':dict(person,reviewer='a'),'main_review':dict(person,reviewer='b'),'partner_review':dict(person,reviewer='c'),'discussion_at':'2026-01-01T12:00:00Z','discussion':'synthetic','open_issues':[]}; e=self.root/'voice-source-review.json';e.write_text(json.dumps(extra),encoding='utf8')
        c.execute(self.s,'attach-voice-source',dict(request,review={'path':str(e),'sha256':c.digest(e)}));self.assertEqual(self.s['artifacts']['V1']['voice_source']['source_image_id'],'image1');self.assertNotIn('V1',self.s['reviews'])
    def test_voice_prompt_change_requires_new_design_decision(self):
        inv=c.read(self.inv); inv['entries'].append({'id':'V1','code':'Audio1','kind':'voice','entity':'person1','state':'voice','owner':'system','source_locator':'line1','required':True,'scope':['01'],'dependencies':[],'eligible_image_ids':['image1'],'design_sha256':'b'*64,'boundaries':[]});self.inv.write_text(json.dumps(inv),encoding='utf8');self.s['freeze']['file']['sha256']=c.digest(self.inv)
        row=next(x for x in c.validate_inventory(self.s)['entries'] if x['id']=='V1'); prompt=self.root/'voice-new.txt';prompt.write_text('SYNTHETIC changed tone',encoding='utf8');second={'path':str(prompt),'sha256':c.digest(prompt)}
        c.execute(self.s,'claim',{'owner':'a','phase':'creative','team':'asset','resources':['budget'],'actual_runtime_slots':9,'execution':self.execution})
        with mock.patch.object(c,'check_review',return_value={'file':self.ref}):
            first_design=c.authoritative_design(self.s,row,'voice',{'source_image_id':'image1','voice_prompt':self.ref}); new_design=c.authoritative_design(self.s,row,'voice',{'source_image_id':'image1','voice_prompt':second});self.assertNotEqual(first_design,new_design)
            first={'owner':'a','kind':'voice','logical_id':'V1','source_image_id':'image1','voice_prompt':self.ref,'design_sha256':first_design,'amount':'1','authorization':self.ref};r=c.execute(self.s,'reserve',first);stored=self.s['reservations'][r['reservation_id']];self.assertEqual(stored['voice_prompt'],self.ref);self.assertEqual(stored['source_image_id'],'image1')
            c.execute(self.s,'resolve',{'reservation_id':r['reservation_id'],'status':'failed','charged':'1','task_id':'SYNTHETIC','task_evidence':self.ref})
            with self.assertRaisesRegex(ValueError,'RETRY_OR_DESIGN_CHANGE_REQUIRES_USER_DECISION'):c.execute(self.s,'reserve',dict(first,voice_prompt=second,design_sha256=new_design))
    def test_same_person_cannot_be_two_independent_reviewers(self):
        self.s['artifacts']['image1']={'file':self.ref,'scope':['01'],'author':'author'}
        person={'reviewer':'same','observation':'synthetic','version':self.ref['sha256'],'at':'2026-01-01T11:00:00Z','evidence':self.ref}
        d={'id':'image1','evidence':self.ref,'subject_sha256':self.ref['sha256'],'scope':['01'],'author_review':dict(person,reviewer='author'),'main_review':person,'partner_review':person,'discussion_at':'2026-01-01T12:00:00Z','discussion':'synthetic','open_issues':[]}
        with self.assertRaisesRegex(ValueError,'DISTINCT_REVIEWERS_REQUIRED'): c.execute(self.s,'review',d)
    def test_module_upgrade(self):
        old=self.module_fixture('prompt','1'); c.execute(self.s,'module',old); self.s['reviews']['unchanged']={'x':1}
        before=self.s['modules']['prompt'].copy(); fresh=self.module_fixture('prompt','2'); fresh['semantic_fingerprint']='b'*64
        after={k:copy.deepcopy(v) for k,v in fresh.items() if k!='name'}; after['execution_revision']=1
        evidence=self.root/'upgrade.json'; evidence.write_text(json.dumps({'before':before,'after':after,'subjects':{},'status':'pass','reviewer':'synthetic','observation':'synthetic adapter test only','open_issues':[],'test_output':self.ref}),encoding='utf8')
        c.execute(self.s,'module',dict(fresh,tested_before=before,test_evidence={'path':str(evidence),'sha256':c.digest(evidence)}))
        self.assertIn('unchanged',self.s['reviews'])
        with self.assertRaisesRegex(ValueError,'BREAKING_MAJOR'): c.execute(self.s,'module',dict(fresh,contract_major=2))
    def test_helper_change_is_detected_even_if_entrypoint_unchanged(self):
        pin=self.module_fixture('prompt','1'); c.execute(self.s,'module',pin); stored=self.s['modules']['prompt']; old_main=stored['producer_file']['sha256']; old_contract=stored['contract_file']['sha256']
        helper=Path(stored['execution_manifest']['path']).parent/'helper.py'; helper.write_text('changed helper only',encoding='utf8')
        self.assertEqual(c.digest(stored['producer_file']['path']),old_main); self.assertEqual(c.digest(stored['contract_file']['path']),old_contract)
        with self.assertRaisesRegex(ValueError,'EXECUTION_PACKAGE_FILE_CHANGED'): c.verify_execution_pin(stored)
    def test_helper_only_compatible_upgrade_preserves_old_reviews(self):
        old=self.module_fixture('prompt','1'); c.execute(self.s,'module',old); self.s['reviews']['kept']={'unchanged':True}; before=copy.deepcopy(self.s['modules']['prompt'])
        src=Path(old['execution_manifest']['path']).parent; dst=self.root/'helper-only-v2'; shutil.copytree(src,dst); (dst/'helper.py').write_text('new helper behavior',encoding='utf8')
        manifest=json.loads((dst/'bundle-manifest.json').read_text(encoding='utf8')); manifest['candidate_revision']=2
        for row in manifest['files']: row['sha256']=c.digest(dst/row['path'])
        (dst/'bundle-manifest.json').write_text(json.dumps(manifest),encoding='utf8'); f=lambda p:{'path':str(p),'sha256':c.digest(p)}
        fresh={'name':'prompt','producer_version':'1','contract_major':1,'semantic_fingerprint':'a'*64,'producer_file':f(dst/'producer.py'),'contract_file':f(dst/'contract.py'),'execution_manifest':f(dst/'bundle-manifest.json')}
        self.assertEqual(fresh['producer_file']['sha256'],before['producer_file']['sha256']); self.assertEqual(fresh['contract_file']['sha256'],before['contract_file']['sha256'])
        after={k:copy.deepcopy(v) for k,v in fresh.items() if k!='name'}; after['execution_revision']=2
        proof=self.root/'helper-compatibility.json';proof.write_text(json.dumps({'before':before,'after':after,'subjects':{},'status':'pass','reviewer':'synthetic','observation':'SYNTHETIC helper-only adapter test','open_issues':[],'test_output':self.ref}),encoding='utf8')
        self.formal['drama-prompt-generator']=dst
        c.execute(self.s,'module',dict(fresh,tested_before=before,test_evidence={'path':str(proof),'sha256':c.digest(proof)}));self.assertIn('kept',self.s['reviews'])
    def test_incomplete_review_blocked(self):
        self.s['artifacts']['image1']={'file':self.ref,'scope':['01'],'author':'a'}
        with self.assertRaisesRegex(ValueError,'THREE_ACTUAL_REVIEWS_REQUIRED'): c.execute(self.s,'review',{'id':'image1','evidence':self.ref,'subject_sha256':self.ref['sha256'],'scope':['01']})
    def professional_fixture(self):
        def file(name, value):
            path=self.root/name; path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf8')
            return {'path':str(path),'sha256':c.digest(path)}
        source_map=file('source-map.json',{'protocol':'prompt-novel-source/1','novel_sha256':self.ref['sha256'],'script_sha256':self.ref['sha256']})
        ar=file('asset-resources.json',{'protocol':'drama-flow/1','project_id':'fixture','asset_intake':{'inventory_status':'complete','inventory_reviewed_by':'synthetic','inventory_evidence':self.ref},'requirements':[{'id':'REQ1','entity_id':'person1','state_id':'base','source_locator':'line1','disposition':'generate','producer':'user','role_tier':'lead','prompt_resource_id':'P1','kind':'character','episodes':['01'],'resource_ids':[],'formal_prompt_code':'C1','short_name':'女主','adopted_character_name':'女主','planned_version':'v01','planned_extension':'.png'}],'items':[]})
        ar_data=c.read(ar['path']); ar_data['requirements'].append({'id':'DIRECT1','entity_id':'visitor','state_id':'source','kind':'character','role_tier':'other','disposition':'describe','source_locator':'line4','episodes':['01'],'resource_ids':[],'direct_description':'SYNTHETIC minor visitor'}); Path(ar['path']).write_text(json.dumps(ar_data,ensure_ascii=False),encoding='utf8'); ar['sha256']=c.digest(ar['path'])
        ap=file('asset-project.json',{'protocol':'drama-flow/1','project_id':'fixture','workflow_intake':self.d['workflow_intake'],'target_episodes':['01'],'sources':[self.ref],'settings':{'novel_direct_profile':'1','image_code_schema':'compact/1'},'resources':ar})
        pr=file('prompt-resources.json',{'protocol':'prompt-generation/1','project_id':'fixture','items':[],'pending_images':[{'id':'P1','kind':'character','entity_id':'person1','state_id':'base','code':'C1'}], 'code_design':{'status':'reviewed','reviewer':'synthetic','basis':'synthetic only','bindings':[{'resource_id':'P1','kind':'character','entity_id':'person1','state_id':'base','code':'C1','version':'v01','planned_filename':'C1_女主_v01.png'}]},'voice_routes':[{'id':'V1','entity_id':'person1','code':'Audio1001','state':'pending'}]})
        batch=file('batch.json',{'protocol':'prompt-generation/1','project_id':'fixture','coarse_segments':[{'id':'EP01_A','episode':'01','people':['person1']}], 'appearances':{'status':'reviewed','coverage':'full_adopted_script','reviewer':'synthetic','basis':'synthetic only'}})
        names=file('names.json',{'person1':{'name':'女主'}})
        pp=file('prompt-project.json',{'protocol':'prompt-generation/1','project_id':'fixture','workflow_intake':self.d['workflow_intake'],'target_episodes':['01'],'visual_code_scheme':'compact/1','novel_source':{'protocol':'prompt-novel-source/1'},'sources':{'novel':self.ref,'script':self.ref,'novel_map':source_map,'names':names,'asset_plan':ap},'resources':pr,'batch':batch})
        return {'asset_project':ap,'prompt_project':pp,'review_evidence':self.ref}
    def test_single_segment_requires_actual_asset_plan_source(self):
        self.s['freeze']=None; data=self.professional_fixture(); pp=c.read(data['prompt_project']['path']); pp['sources'].pop('asset_plan'); batch=c.read(pp['batch']['path']);batch['appearances']['entities']=[{'entity_id':'person1','segments':['EP01_A']}];batch['segments']=[{'id':'EP01_A','episode':'01','shots':[{'resource_ids':['P1']}]}];Path(pp['batch']['path']).write_text(json.dumps(batch),encoding='utf8');pp['batch']['sha256']=c.digest(pp['batch']['path']);Path(data['prompt_project']['path']).write_text(json.dumps(pp),encoding='utf8');data['prompt_project']['sha256']=c.digest(data['prompt_project']['path'])
        with self.assertRaisesRegex(ValueError,'PROMPT_ASSET_PLAN_REQUIRED_FOR_SINGLE_SEGMENT_IMAGE'):c.execute(self.s,'freeze',data)
        self.s['freeze']=None;wrong=self.root/'wrong-asset-project.json';wrong.write_text(json.dumps(c.read(data['asset_project']['path']))+' ',encoding='utf8');pp['sources']['asset_plan']={'path':str(wrong),'sha256':c.digest(wrong)};Path(data['prompt_project']['path']).write_text(json.dumps(pp),encoding='utf8');data['prompt_project']['sha256']=c.digest(data['prompt_project']['path'])
        with self.assertRaisesRegex(ValueError,'PROMPT_ASSET_PLAN_MISMATCH'):c.execute(self.s,'freeze',data)
        self.s['freeze']=None;pp['sources']['asset_plan']=data['asset_project'];Path(data['prompt_project']['path']).write_text(json.dumps(pp),encoding='utf8');data['prompt_project']['sha256']=c.digest(data['prompt_project']['path']);c.execute(self.s,'freeze',data)
    def test_single_segment_coarse_cannot_be_hidden_by_missing_or_wrong_ledger(self):
        self.s['freeze']=None;data=self.professional_fixture();p=Path(data['prompt_project']['path']);pp=c.read(p);pp['sources'].pop('asset_plan');p.write_text(json.dumps(pp),encoding='utf8');data['prompt_project']['sha256']=c.digest(p)
        with self.assertRaisesRegex(ValueError,'PROMPT_ASSET_PLAN_REQUIRED_FOR_SINGLE_SEGMENT_IMAGE'):c.execute(self.s,'freeze',data)
        self.s['freeze']=None;batchpath=Path(pp['batch']['path']);batch=c.read(batchpath);batch['appearances']['entities']=[{'entity_id':'person1','segments':['EP99_A']}];batchpath.write_text(json.dumps(batch),encoding='utf8');pp['batch']['sha256']=c.digest(batchpath);p.write_text(json.dumps(pp),encoding='utf8');data['prompt_project']['sha256']=c.digest(p)
        with self.assertRaisesRegex(ValueError,'PRINCIPAL_APPEARANCE_MISMATCH'):c.execute(self.s,'freeze',data)
        self.s['freeze']=None;batch['coarse_segments'][0]['people']=[];batchpath.write_text(json.dumps(batch),encoding='utf8');pp['batch']['sha256']=c.digest(batchpath);p.write_text(json.dumps(pp),encoding='utf8');data['prompt_project']['sha256']=c.digest(p)
        with self.assertRaisesRegex(ValueError,'PRINCIPAL_COARSE_APPEARANCE_REQUIRED'):c.execute(self.s,'freeze',data)
    def test_professional_planning_freeze_preserves_codes_without_images(self):
        self.s['freeze']=None; data=self.professional_fixture(); out=c.execute(self.s,'freeze',data)
        self.assertEqual(out['image_targets'][0]['filename'],'C1_女主_v01.png')
        self.assertEqual(out['image_targets'][0]['owner'],'user')
        self.assertEqual(len(c.validate_inventory(self.s)['entries']),3); self.assertIn('DIRECT1',c.validate_inventory(self.s)['described'])
        self.s['settings'].update(platform_kind='dreama',platform_project_id='fixture')
        with self.assertRaisesRegex(ValueError,'PRODUCTION_SPECIALIST_HANDOFF_REQUIRED'): c.ready(self.s)
    def dialogue_only_fixture(self):
        def put(name, value):
            path = self.root / name
            path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf8')
            return {'path': str(path), 'sha256': c.digest(path)}
        data = self.professional_fixture()
        asset = c.read(data['asset_project']['path'])
        project = c.read(data['prompt_project']['path'])
        batch = c.read(project['batch']['path'])
        resources = c.read(project['resources']['path'])
        asset['target_episodes'] = project['target_episodes'] = ['01', '02']
        project['config'] = {'speech_output': 'dialogue-only/1'}
        batch['coarse_segments'] += [
            {'id': 'EP01_B', 'episode': '01', 'people': ['person1']},
            {'id': 'EP01_C', 'episode': '01', 'people': ['person1']},
            {'id': 'EP02_A', 'episode': '02', 'people': ['person1']},
        ]
        batch['story_units'] = [
            {'id': 'joint', 'episode': '01', 'type': 'dialogue', 'speaker': 'person1', 'speakers': ['person1', 'second']},
            {'id': 'mixed-vo', 'episode': '01', 'type': 'vo', 'speaker': 'person1'},
            {'id': 'episode-2-vo', 'episode': '02', 'type': 'vo', 'speaker': 'person1'},
            {'id': 'offscreen', 'episode': '02', 'type': 'offscreen', 'speaker': 'remote'},
            {'id': 'os', 'episode': '02', 'type': 'os', 'speaker': 'narrator'},
            {'id': 'outside', 'episode': '03', 'type': 'dialogue', 'speaker': 'outside'},
            {'id': 'described', 'episode': '02', 'type': 'dialogue', 'speaker': 'brief'},
        ]
        batch['segments'] = [
            {'id': 'EP01_A', 'episode': '01', 'shots': [{'speech': [{'unit_id': 'joint', 'voice_ids': ['V1', 'V2']}]}]},
            {'id': 'EP01_B', 'episode': '01', 'shots': [{}]},
            {'id': 'EP01_C', 'episode': '01', 'shots': [{'speech': [{'unit_id': 'mixed-vo', 'voice_id': 'V1'}]}]},
            {'id': 'EP02_A', 'episode': '02', 'shots': [{'speech': [
                {'unit_id': 'offscreen', 'voice_id': 'V3'},
                {'unit_id': 'episode-2-vo', 'voice_id': 'V1'},
                {'unit_id': 'os', 'voice_id': 'narrator'},
                {'unit_id': 'described', 'voice_id': 'brief'},
            ]}]},
        ]
        resources['voice_routes'][0]['modes'] = ['dialogue', 'vo']
        resources['voice_routes'] += [
            {'id': 'V2', 'entity_id': 'second', 'code': 'Audio1002', 'state': 'pending', 'modes': ['dialogue']},
            {'id': 'V3', 'entity_id': 'remote', 'code': 'Audio1003', 'state': 'pending', 'modes': ['offscreen']},
            {'id': 'alternate', 'entity_id': 'person1', 'state': 'unclassified', 'modes': ['vo']},
            {'id': 'narrator', 'entity_id': 'narrator', 'state': 'unclassified', 'modes': ['os']},
            {'id': 'outside', 'entity_id': 'outside', 'state': 'unclassified', 'modes': ['dialogue']},
            {'id': 'brief', 'entity_id': 'brief', 'state': 'described', 'modes': ['dialogue']},
        ]
        data['asset_project'] = put('dialogue-asset.json', asset)
        project['sources']['asset_plan'] = data['asset_project']
        project['resources'] = put('dialogue-resources.json', resources)
        project['batch'] = put('dialogue-batch.json', batch)
        data['prompt_project'] = put('dialogue-project.json', project)
        return data, project, resources, put
    def test_dialogue_only_inventory_targets_actual_speakers_and_modes(self):
        data, _, _, _ = self.dialogue_only_fixture()
        rows = c.professional_inventory(self.s, data)['entries']
        self.assertEqual({row['id']: row['scope'] for row in rows if row['kind'] == 'voice'},
                         {'V1': ['01'], 'V2': ['01'], 'V3': ['02']})
    def test_inventory_rejects_an_unknown_speech_route(self):
        data, project, _, put = self.dialogue_only_fixture()
        project['config']['speech_output'] = 'unknown/1'
        data['prompt_project'] = put('invalid-route-project.json', project)
        with self.assertRaisesRegex(ValueError, 'SPEECH_OUTPUT_INVALID'):
            c.professional_inventory(self.s, data)
    def test_dialogue_only_repair_skips_same_voice_used_as_narrator(self):
        data, project, resources, put = self.dialogue_only_fixture()
        self.s['freeze'] = dict(data, mode='professional')
        self.s['artifacts']['EP01_A'] = {'file': self.ref}
        self.s['artifacts']['EP01_C'] = {'file': self.ref}
        resources['voice_routes'][0]['design'] = {'description': 'SYNTHETIC first design'}
        project['resources'] = put('repaired-dialogue-resources.json', resources)
        preview = c.plan_repair_preview(self.s, dict(data, targets=['V1'],
                                      prompt_project=put('repaired-dialogue-project.json', project)))
        self.assertEqual(preview['affected'], ['EP01_A', 'EP01_B', 'V1'])
    def test_professional_projects_must_match_declared_production_scope(self):
        path=Path(self.s['workflow_intake']['path']); record=c.read(path)
        record['scope'].update(episodes=['01'],production_episodes=['02']); path.write_text(json.dumps(record),encoding='utf8')
        current={'path':str(path),'sha256':c.digest(path)}; self.s['workflow_intake']=current; self.d['workflow_intake']=current; self.s['freeze']=None
        data=self.professional_fixture()
        with self.assertRaisesRegex(ValueError,'FULL_EPISODE_SCOPE_MISMATCH'): c.execute(self.s,'freeze',data)
    def test_equivalent_production_number_keeps_project_claim_key(self):
        path=Path(self.s['workflow_intake']['path']); record=c.read(path)
        record['scope']['production_episodes']=['1']; path.write_text(json.dumps(record),encoding='utf8')
        current={'path':str(path),'sha256':c.digest(path)}; self.s['workflow_intake']=current; self.d['workflow_intake']=current; self.s['freeze']=None
        data=self.professional_fixture(); result=c.execute(self.s,'freeze',data)
        self.assertTrue(result['planning_only']); self.assertEqual(c.validate_inventory(self.s)['episodes'],['01'])
        claim={'owner':'synthetic','phase':'creative','team':'prompt','episode':'01','resources':[],'actual_runtime_slots':4,'execution':self.execution}
        c.execute(self.s,'claim',claim); self.assertEqual(self.s['claims']['synthetic']['episode'],'01'); c.execute(self.s,'release',{'owner':'synthetic'})
        for invalid in ('1','02'):
            with self.subTest(episode=invalid), self.assertRaisesRegex(ValueError,'UNKNOWN_EPISODE'):
                c.execute(self.s,'claim',dict(claim,owner='other',episode=invalid))
    def test_script_source_requires_no_novel_and_checks_current_intake(self):
        self.d['workflow_intake']=synthetic_intake(self.root,'fixture',self.ref,source_kind='script')
        self.s['workflow_intake']=self.d['workflow_intake']; self.s['freeze']=None; data=self.professional_fixture()
        path=Path(data['prompt_project']['path']); project=c.read(path)
        project.pop('novel_source'); project['sources'].pop('novel'); project['sources'].pop('novel_map')
        path.write_text(json.dumps(project),encoding='utf8'); data['prompt_project']['sha256']=c.digest(path)
        self.assertTrue(c.execute(self.s,'freeze',data)['planning_only'])
        self.s['freeze']=None; self.f.write_text('CHANGED SYNTHETIC SOURCE',encoding='utf8')
        with self.assertRaisesRegex(ValueError,'INTAKE_FILE_CHANGED'): c.execute(self.s,'freeze',data)
    def test_voice_only_freeze_does_not_authorize_prompt_or_image_creation(self):
        self.d['workflow_intake']=synthetic_intake(self.root,'fixture',self.ref,goals=['voice_samples'])
        self.s['workflow_intake']=self.d['workflow_intake']; self.s['freeze']=None; data=self.professional_fixture(); data['mode']='voice-only'
        out=c.execute(self.s,'freeze',data); self.assertTrue(out['planning_only'])
        self.assertEqual({r['kind'] for r in c.validate_inventory(self.s)['entries']},{'image','voice'})
        with self.assertRaisesRegex(ValueError,'GOAL_ACTION_NOT_ALLOWED'): c.execute(self.s,'claim',{'phase':'creative','team':'prompt'})
        with self.assertRaisesRegex(ValueError,'GOAL_ACTION_NOT_ALLOWED'): c.execute(self.s,'reserve',{'kind':'image'})
    def test_staged_freeze_extends_without_replacing_existing_artifacts(self):
        self.d['workflow_intake']=synthetic_intake(self.root,'fixture',self.ref,goals=['voice_samples'])
        self.s['workflow_intake']=self.d['workflow_intake']; self.s['freeze']=None; data=self.professional_fixture()
        c.execute(self.s,'freeze',dict(data,mode='voice-only')); original=copy.deepcopy(self.s['freeze'])
        self.s['artifacts']['REQ1']={'test_fixture':'SYNTHETIC preserved record'}
        new=c.read(self.s['workflow_intake']['path']); new['goals']=['final']; p=self.root/'downloads'/'next-intake.json'; p.write_text(json.dumps(new),encoding='utf8'); r={'path':str(p),'sha256':c.digest(p)}
        dp=self.root/'downloads'/'next-decision.json'; dp.write_text(json.dumps({'project_id':'fixture','previous_intake_sha256':self.s['workflow_intake']['sha256'],'intake_sha256':r['sha256'],'authorized_by':'SYNTHETIC','user_decision':'SYNTHETIC staged continuation','evidence':self.ref}),encoding='utf8')
        c.execute(self.s,'update-intake',{'workflow_intake':r,'decision':{'path':str(dp),'sha256':c.digest(dp)}})
        def put(name,value):
            path=self.root/name; path.write_text(json.dumps(value,ensure_ascii=False),encoding='utf8'); return {'path':str(path),'sha256':c.digest(path)}
        asset=c.read(data['asset_project']['path']); resources=c.read(asset['resources']['path']); resources['requirements'][0]['formal_prompt_code']='C2'; asset['resources']=put('changed-stage-asset-resources.json',resources); changed_asset=put('changed-stage-asset-project.json',asset)
        prompt=c.read(data['prompt_project']['path']); prompt_resources=c.read(prompt['resources']['path']); prompt_resources['pending_images'][0]['code']='C2'; prompt_resources['code_design']['bindings'][0].update(code='C2',planned_filename='C2_女主_v01.png'); prompt['resources']=put('changed-stage-prompt-resources.json',prompt_resources); prompt['sources']['asset_plan']=changed_asset; changed_prompt=put('changed-stage-prompt-project.json',prompt)
        with self.assertRaisesRegex(ValueError,'FREEZE_TRANSITION_IDENTITY_MISMATCH'): c.execute(copy.deepcopy(self.s),'freeze',{'asset_project':changed_asset,'prompt_project':changed_prompt,'review_evidence':self.ref})
        c.execute(self.s,'freeze',data)
        self.assertEqual(self.s['freeze']['mode'],'professional'); self.assertEqual(self.s['freeze_history'],[original])
        self.assertEqual(self.s['artifacts']['REQ1']['test_fixture'],'SYNTHETIC preserved record')
    def test_voice_rejects_silence_and_fake_mp3(self):
        ff=self.require_tool('ffmpeg'); probe=self.require_tool('ffprobe')
        fref=lambda p:{'path':str(p),'sha256':c.digest(p)}
        silent=self.root/'silent.mp3'; subprocess.run([str(ff),'-v','error','-f','lavfi','-i','anullsrc=sample_rate=8000:channel_layout=mono','-t','0.4','-codec:a','libmp3lame',str(silent)],check=True)
        with self.assertRaisesRegex(ValueError,'VOICE_SILENT_OR_UNDETECTABLE'): c.verify_voice_media(fref(probe),fref(ff),silent)
        fake=self.root/'fake.mp3'; fake.write_text('not an mp3',encoding='utf8')
        with self.assertRaisesRegex(ValueError,'MEDIA_PROBE_FAILED'): c.verify_voice_media(fref(probe),fref(ff),fake)
    def test_actual_true_peak_above_zero_is_blocked(self):
        ff=self.require_tool('ffmpeg'); loud=self.root/'loud.wav'
        subprocess.run([str(ff),'-v','error','-f','lavfi','-i','sine=frequency=1000:duration=0.5','-af','volume=16','-c:a','pcm_f32le',str(loud)],check=True)
        with self.assertRaisesRegex(ValueError,'FINAL_TRUE_PEAK_ABOVE_ZERO_DBTP'): c.true_peak({'path':str(ff),'sha256':c.digest(ff)},loud)
    def test_english_uses_adopted_name_en(self):
        self.s['freeze']=None; data=self.professional_fixture(); ap=c.read(data['asset_project']['path']); ar=c.read(ap['resources']['path']); ar['requirements'][0].update(short_name='Ana',adopted_character_name='Ana')
        Path(ap['resources']['path']).write_text(json.dumps(ar,ensure_ascii=False),encoding='utf8'); ap['resources']['sha256']=c.digest(ap['resources']['path']); Path(data['asset_project']['path']).write_text(json.dumps(ap),encoding='utf8'); data['asset_project']['sha256']=c.digest(data['asset_project']['path'])
        pp=c.read(data['prompt_project']['path']);pp['sources']['asset_plan']=data['asset_project']; pp['production_language']='en'; names=Path(pp['sources']['names']['path']); names.write_text(json.dumps({'person1':{'name':'安娜','name_en':'Ana'}},ensure_ascii=False),encoding='utf8'); pp['sources']['names']['sha256']=c.digest(names)
        pr=c.read(pp['resources']['path']); pr['code_design']['bindings'][0]['planned_filename']='C1_Ana_v01.png'; Path(pp['resources']['path']).write_text(json.dumps(pr),encoding='utf8'); pp['resources']['sha256']=c.digest(pp['resources']['path']); Path(data['prompt_project']['path']).write_text(json.dumps(pp),encoding='utf8'); data['prompt_project']['sha256']=c.digest(data['prompt_project']['path'])
        out=c.execute(self.s,'freeze',data); self.assertEqual(out['image_targets'][0]['filename'],'C1_Ana_v01.png')
    def test_french_adopted_name_and_wrong_source_name_in_joint_freeze(self):
        self.s['freeze']=None; data=self.professional_fixture(); ap=c.read(data['asset_project']['path']); ar=c.read(ap['resources']['path']); ar['requirements'][0].update(short_name='Élise',adopted_character_name='Élise')
        Path(ap['resources']['path']).write_text(json.dumps(ar,ensure_ascii=False),encoding='utf8'); ap['resources']['sha256']=c.digest(ap['resources']['path']); Path(data['asset_project']['path']).write_text(json.dumps(ap),encoding='utf8'); data['asset_project']['sha256']=c.digest(data['asset_project']['path'])
        pp=c.read(data['prompt_project']['path']); pp['sources']['asset_plan']=data['asset_project']; pp['production_language']='fr'; names=Path(pp['sources']['names']['path'])
        pr=c.read(pp['resources']['path']); pr['code_design']['bindings'][0]['planned_filename']='C1_Élise_v01.png'; Path(pp['resources']['path']).write_text(json.dumps(pr,ensure_ascii=False),encoding='utf8'); pp['resources']['sha256']=c.digest(pp['resources']['path'])
        def bind_names(person):
            names.write_text(json.dumps({'person1':person},ensure_ascii=False),encoding='utf8'); pp['sources']['names']['sha256']=c.digest(names)
            Path(data['prompt_project']['path']).write_text(json.dumps(pp,ensure_ascii=False),encoding='utf8'); data['prompt_project']['sha256']=c.digest(data['prompt_project']['path'])
        for person in ({'name':'原名','name_fr':'Élise'},{'name_fr':'Élise'}):
            with self.subTest(person=person):
                bind_names(person); trial=copy.deepcopy(self.s)
                self.assertEqual(c.execute(trial,'freeze',data)['image_targets'][0]['filename'],'C1_Élise_v01.png')
        bind_names({'name':'Élise','name_fr':'Autre'})
        with self.assertRaisesRegex(ValueError,'ADOPTED_CHARACTER_NAME_MISMATCH'): c.execute(copy.deepcopy(self.s),'freeze',data)
    def test_incremental_native_binding_keeps_other_cards_independent(self):
        self.s['settings']['platform_project_id']='synthetic'; self.s['bindings']={}
        rows=[{'id':'E1','kind':'prompt','scope':['01'],'required':True,'dependencies':[],'seconds':2,'expected_file':self.ref,'rendered_file':self.ref},{'id':'E2','kind':'prompt','scope':['02'],'required':True,'dependencies':[],'seconds':2,'expected_file':self.ref,'rendered_file':self.ref}]; inv={'entries':rows,'episodes':['01','02']}
        def put(n,obj):
            p=self.root/n;p.write_text(json.dumps(obj,ensure_ascii=False),encoding='utf8');return {'path':str(p),'sha256':c.digest(p)}
        def make(sid, duration=2, quality=None):
            quality = quality or ('720p' if sid == 'E1' else '480p')
            tag = sid + '-' + quality + '-' + str(duration)
            u={'id':sid,'series_id':'s','storyboard_id':'b','readback':True,'evidence':self.ref,'references':[],'model':'九梦2.5 Pro','quality':quality,'seconds':duration,'quoted_cost':'1','settings_evidence':self.ref,'saved_prompt':self.ref,'prompt_projection_sha256':self.ref['sha256']}
            receipt=put('native-'+tag+'.json',{'project_id':'fixture','platform_project_id':'synthetic','segments':[u]}); subj=receipt['sha256']; person={'observation':'synthetic','version':subj,'at':'2026-01-01T11:00:00Z','evidence':self.ref}
            review=put('native-review-'+tag+'.json',{'project_id':'fixture','subject_sha256':subj,'scope':[sid],'evidence_kind':'native_node','observation':'synthetic','evidence':self.ref,'author':'a','author_review':dict(person,reviewer='a'),'main_review':dict(person,reviewer='b'),'partner_review':dict(person,reviewer='c'),'discussion_at':'2026-01-01T12:00:00Z','discussion':'synthetic','open_issues':[]});return {'receipt':receipt,'review':review}
        with mock.patch.object(c,'ready',return_value=inv), mock.patch.object(c,'validate_inventory',return_value=inv):
            for episode, quality in [('1','720p'), ('001','720p'), ('02','480p'), ('10','480p')]:
                with self.subTest(production_episode=episode):
                    rows[0]['scope']=[episode]
                    probe=copy.deepcopy(self.s)
                    self.assertEqual(c.execute(probe,'binding',make('E1',quality=quality))['segments'],['E1'])
            rows[0]['scope']=['01']
            for sid, quality in [('E1','480p'), ('E2','720p')]:
                with self.subTest(wrong_quality=sid), self.assertRaisesRegex(ValueError,'NATIVE_GENERATION_SETTINGS_MISMATCH'):
                    c.execute(self.s,'binding',make(sid,quality=quality))
            for scope in ([], ['01','02'], ['unknown'], ['0']):
                rows[0]['scope']=scope
                with self.subTest(unknown_scope=scope), self.assertRaisesRegex(ValueError,'PROMPT_PRODUCTION_EPISODE_REQUIRED'):
                    c.execute(self.s,'binding',make('E1'))
            rows[0]['scope']=['01']
            c.execute(self.s,'binding',make('E1')); self.assertEqual(set(self.s['bindings']),{'E1'})
            c.execute(self.s,'binding',make('E2', '智能时长')); self.assertEqual(set(self.s['bindings']),{'E1','E2'})
            self.s['claims']['worker'] = {'resources': ['budget']}
            quote = {'project_id': 'fixture', 'platform_project_id': 'synthetic', 'logical_id': 'E2',
                     'kind': 'video', 'amount': '1', 'reviewer': 'synthetic', 'observation': 'synthetic',
                     'observed_at': '2026-01-01T12:00:00Z', 'evidence': self.ref,
                     'model': '九梦2.5 Pro', 'quality': '480p', 'seconds': '智能时长'}
            reservation = {'kind': 'video', 'logical_id': 'E2', 'owner': 'worker', 'amount': '1',
                           'authorization': self.ref,
                           'design_sha256': c.authoritative_design(self.s, rows[1], 'video', {})}
            for incorrect_duration in (2, None, 'auto'):
                with self.subTest(incorrect_duration=incorrect_duration):
                    reservation['quote_evidence'] = put('quote.json', dict(quote, seconds=incorrect_duration))
                    with self.assertRaisesRegex(ValueError, 'RESERVATION_QUOTE_MISMATCH'):
                        c.execute(self.s, 'reserve', reservation)
            reservation['quote_evidence'] = put('quote-wrong-quality.json', dict(quote, quality='720p'))
            with self.assertRaisesRegex(ValueError, 'RESERVATION_QUOTE_MISMATCH'):
                c.execute(self.s, 'reserve', reservation)
            reservation['quote_evidence'] = put('quote.json', quote)
            self.assertEqual(c.execute(self.s, 'reserve', reservation)['status'], 'reserved')
            fixed_quote = put('fixed-quote.json', dict(quote, logical_id='E1', quality='720p', seconds=2.0))
            fixed_reservation = dict(reservation, logical_id='E1', quote_evidence=fixed_quote,
                                     design_sha256=c.authoritative_design(self.s, rows[0], 'video', {}))
            self.assertEqual(c.execute(self.s, 'reserve', fixed_reservation)['status'], 'reserved')
            legacy=make('E1',quality='480p')
            historical=copy.deepcopy(self.s); historical['bindings']['E1']=legacy
            self.assertEqual(c.validate_binding(historical,legacy,'E1')['segments'][0]['quality'],'480p')
            for quality in ('480p','720p'):
                request=dict(fixed_reservation,quote_evidence=put('legacy-quote-'+quality+'.json',dict(quote,logical_id='E1',quality=quality,seconds=2)))
                with self.subTest(legacy_new_quote=quality), self.assertRaisesRegex(ValueError,'RESERVATION_QUOTE_MISMATCH'):
                    c.execute(historical,'reserve',request)
    def test_mismatched_asset_script_is_rejected(self):
        self.s['freeze']=None; data=self.professional_fixture(); ap=c.read(data['asset_project']['path'])
        foreign=self.root/'foreign.txt'; foreign.write_text('another story',encoding='utf8'); ap['sources']=[{'path':str(foreign),'sha256':c.digest(foreign)}]
        Path(data['asset_project']['path']).write_text(json.dumps(ap),encoding='utf8'); data['asset_project']['sha256']=c.digest(data['asset_project']['path'])
        with self.assertRaisesRegex(ValueError,'ASSET_ADOPTED_SCRIPT_MISMATCH'): c.execute(self.s,'freeze',data)
    def test_all_direct_description_project_needs_no_image_code(self):
        self.s['freeze']=None; data=self.professional_fixture(); ap=c.read(data['asset_project']['path']); ar=c.read(ap['resources']['path']); ar['requirements']=[x for x in ar['requirements'] if x['id']=='DIRECT1']; Path(ap['resources']['path']).write_text(json.dumps(ar,ensure_ascii=False),encoding='utf8');ap['resources']['sha256']=c.digest(ap['resources']['path']);Path(data['asset_project']['path']).write_text(json.dumps(ap),encoding='utf8');data['asset_project']['sha256']=c.digest(data['asset_project']['path'])
        pp=c.read(data['prompt_project']['path']);pp['sources']['asset_plan']=data['asset_project'];pr=c.read(pp['resources']['path']);pr['pending_images']=[];pr['voice_routes']=[];pr['code_design']={'status':'pending','bindings':[]};Path(pp['resources']['path']).write_text(json.dumps(pr),encoding='utf8');pp['resources']['sha256']=c.digest(pp['resources']['path']);Path(data['prompt_project']['path']).write_text(json.dumps(pp),encoding='utf8');data['prompt_project']['sha256']=c.digest(data['prompt_project']['path'])
        out=c.execute(self.s,'freeze',data);self.assertEqual(out['image_targets'],[]);self.assertIn('DIRECT1',c.validate_inventory(self.s)['described'])
    def test_direct_description_cannot_disguise_principal_image(self):
        self.s['freeze']=None; data=self.professional_fixture(); ap=c.read(data['asset_project']['path']); ar=c.read(ap['resources']['path']); ar['requirements'][-1]['role_tier']='lead'
        Path(ap['resources']['path']).write_text(json.dumps(ar,ensure_ascii=False),encoding='utf8'); ap['resources']['sha256']=c.digest(ap['resources']['path']); Path(data['asset_project']['path']).write_text(json.dumps(ap),encoding='utf8'); data['asset_project']['sha256']=c.digest(data['asset_project']['path'])
        with self.assertRaisesRegex(ValueError,'INVALID_DIRECT_DESCRIPTION_REQUIREMENT'):c.execute(self.s,'freeze',data)
    def test_first_design_after_freeze_and_professional_budget_fingerprint(self):
        self.s['freeze']=None; data=self.professional_fixture(); ap=c.read(data['asset_project']['path']); ar=c.read(ap['resources']['path']); ar['requirements'][0].update(producer='system',role_tier='other',source_ids=['script']); ap['sources']=[dict(self.ref,id='script')]
        def put(n,obj):
            p=self.root/n;p.write_text(json.dumps(obj,ensure_ascii=False),encoding='utf8');return {'path':str(p),'sha256':c.digest(p)}
        ap['resources']=put('first-design-assets.json',ar); ap0=put('first-design-asset-project.json',ap);pp_init=c.read(data['prompt_project']['path']);pp_init['sources'].pop('asset_plan');data['prompt_project']=put('first-design-no-plan-prompt.json',pp_init);c.execute(self.s,'freeze',dict(data,asset_project=ap0))
        asset=c.skills_root()/'drama-asset-workflow';manifest=asset/'bundle-manifest.json'
        if not manifest.is_file(): self.skipTest('sibling drama-asset-workflow manifest unavailable')
        mf=c.read(manifest); f=lambda p:{'path':str(p),'sha256':c.digest(p)}
        self.formal['drama-asset-workflow']=asset; c.execute(self.s,'module',self.module_fixture('prompt','fixture'))
        c.execute(self.s,'module',{'name':'asset','producer_version':mf['version'],'contract_major':1,'semantic_fingerprint':'a'*64,'producer_file':f(asset/'scripts'/'asset_flow.py'),'contract_file':f(asset/'scripts'/'asset_plan.py'),'execution_manifest':f(manifest)})
        with self.assertRaisesRegex(ValueError,'PROFESSIONAL_IMAGE_DESIGN_REQUIRED'):c.execute(self.s,'design-preview',{'logical_id':'REQ1','kind':'image'})
        with self.assertRaisesRegex(ValueError,'PROFESSIONAL_VOICE_DESIGN_REQUIRED'):c.execute(self.s,'design-preview',{'logical_id':'V1','kind':'voice'})
        ar['requirements'][0]['plan']={'design':'SYNTHETIC blue','prompt':'SYNTHETIC blue','inputs':[]};ap['resources']=put('first-design-assets-v1.json',ar);ap1=put('first-design-project-v1.json',ap)
        pp=c.read(data['prompt_project']['path']);pr=c.read(pp['resources']['path']);pr['voice_routes'][0]['design']={'mode':'sample_prompt','description':'SYNTHETIC','target_seconds':10,'video':{'contract':'voice-video/2'}};pp['resources']=put('first-voice-design.json',pr);pp1=put('first-voice-project.json',pp)
        used=copy.deepcopy(self.s); used['reservations']['prior']={'logical_id':'REQ1'}
        with self.assertRaisesRegex(ValueError,'FIRST_DESIGN_REQUIRES_UNUSED_LOGICAL_ITEM'):c.execute(used,'plan-repair-preview',{'asset_project':ap1,'prompt_project':pp1,'targets':['REQ1','V1']})
        request={'asset_project':ap1,'prompt_project':pp1,'targets':['REQ1','V1']};preview=c.execute(self.s,'plan-repair-preview',request);subject=preview['subject_sha256'];person={'observation':'synthetic','version':subject,'at':'2026-01-01T11:00:00Z','evidence':self.ref}
        review={'project_id':'fixture','subject_sha256':subject,'targets':preview['targets'],'affected':preview['affected'],'observation':'synthetic','evidence':self.ref,'author':'a','author_review':dict(person,reviewer='a'),'main_review':dict(person,reviewer='b'),'partner_review':dict(person,reviewer='c'),'discussion_at':'2026-01-01T12:00:00Z','discussion':'synthetic','open_issues':[]};c.execute(self.s,'plan-repair',dict(request,review=put('first-design-review.json',review)))
        row=next(x for x in c.validate_inventory(self.s)['entries'] if x['id']=='REQ1');h1=c.authoritative_design(self.s,row,'image',{})
        bad_ar=copy.deepcopy(ar);bad_ar['requirements'][0]['planned_version']='v02';bad_ap=copy.deepcopy(ap);bad_ap['resources']=put('non-target-assets.json',bad_ar);bad_ap_ref=put('non-target-asset-project.json',bad_ap)
        bad_pr=copy.deepcopy(pr);bad_pr['pending_images'][0]['version']='v02';bad_pr['code_design']['bindings'][0].update(version='v02',planned_filename='C1_女主_v02.png');bad_pr['voice_routes'][0]['design']['description']='SYNTHETIC unrelated voice change';bad_pp=copy.deepcopy(pp);bad_pp['resources']=put('non-target-prompt-resources.json',bad_pr);bad_pp_ref=put('non-target-prompt-project.json',bad_pp)
        with self.assertRaisesRegex(ValueError,'PLANNING_REPAIR_UNRELATED_CHANGE:V1'):c.execute(self.s,'plan-repair-preview',{'asset_project':bad_ap_ref,'prompt_project':bad_pp_ref,'targets':['REQ1']})
        ar['requirements'][0]['plan']['first_review']={'comment':'SYNTHETIC review only'};ap['resources']=put('review-only-assets.json',ar);ap_review=put('review-only-project.json',ap);review_preview=c.execute(self.s,'plan-repair-preview',{'asset_project':ap_review,'prompt_project':pp1,'targets':['REQ1']});self.assertEqual(review_preview['affected'],[])
        ar['requirements'][0]['planned_version']='v02';ar['requirements'][0]['plan']['first_review']={'comment':'SYNTHETIC review metadata'};ar['requirements'][0]['plan']['discussion']={'comment':'SYNTHETIC discussion'};ap['resources']=put('fingerprint-metadata-assets.json',ar);ap_meta=put('fingerprint-metadata-project.json',ap);trial=copy.deepcopy(self.s);trial['freeze']['asset_project']=ap_meta
        self.assertEqual(h1,c.authoritative_design(trial,row,'image',{}))
        ar['requirements'][0]['plan']['prompt']='SYNTHETIC changed prompt';ap['resources']=put('fingerprint-changed-prompt-assets.json',ar);trial['freeze']['asset_project']=put('fingerprint-changed-prompt-project.json',ap);self.assertNotEqual(h1,c.authoritative_design(trial,row,'image',{}))
        ar['requirements'][0]['plan']['prompt']='SYNTHETIC blue'; mother=self.root/'mother.dat';mother.write_bytes(b'first');ar['items']=[{'id':'M','file':f(mother)}];ar['requirements'][0]['plan']['inputs']=[{'resource_id':'M'}];ap['resources']=put('fingerprint-mother-one-assets.json',ar);trial['freeze']['asset_project']=put('fingerprint-mother-one-project.json',ap);m1=c.authoritative_design(trial,row,'image',{})
        mother.write_bytes(b'second');ar['items'][0]['file']=f(mother);ap['resources']=put('fingerprint-mother-two-assets.json',ar);trial['freeze']['asset_project']=put('fingerprint-mother-two-project.json',ap);self.assertNotEqual(m1,c.authoritative_design(trial,row,'image',{}))
    def test_preproduction_v01_to_v02_repair_preserves_other_state(self):
        self.s['freeze']=None; data=self.professional_fixture();c.execute(self.s,'freeze',data)
        ap=c.read(data['asset_project']['path']); ar=c.read(ap['resources']['path']); pp=c.read(data['prompt_project']['path']); pr=c.read(pp['resources']['path'])
        ar['requirements'][0]['planned_version']='v02'; pr['pending_images'][0]['version']='v02';pr['code_design']['bindings'][0].update(version='v02',planned_filename='C1_女主_v02.png')
        def put(n,obj):
            p=self.root/n;p.write_text(json.dumps(obj,ensure_ascii=False),encoding='utf8');return {'path':str(p),'sha256':c.digest(p)}
        ap['resources']=put('repair-plan-assets.json',ar); ap2=put('repair-plan-asset-project.json',ap); pp['resources']=put('repair-plan-prompt.json',pr);pp['sources']['asset_plan']=ap2; pp2=put('repair-plan-prompt-project.json',pp)
        ffmpeg=self.require_tool('ffmpeg');ffprobe=self.require_tool('ffprobe');f=lambda p:{'path':str(p),'sha256':c.digest(p)}
        audio=self.root/'plan-voice.mp3';subprocess.run([str(ffmpeg),'-v','error','-f','lavfi','-i','sine=frequency=440:duration=0.4','-codec:a','libmp3lame',str(audio)],check=True)
        voice=put('plan-repair-voice-resources.json',{'protocol':'prompt-generation/1','project_id':'fixture','voice_routes':[{'id':'V1','entity_id':'person1','code':'Audio1001','state':'available','resource_id':'imported'}],'items':[{'id':'imported','kind':'audio','entity_id':'person1','code':'Audio1001','selection':'adopted','file':f(audio),'provenance':{'mode':'audio_only','origin':'import','reason':'SYNTHETIC imported test asset','evidence':self.ref}}]})
        def chunk(kind, data):return struct.pack('!I',len(data))+kind+data+struct.pack('!I',zlib.crc32(kind+data)&0xffffffff)
        rows={x['id']:x for x in c.validate_inventory(self.s)['entries']}; pre_image=self.root/'C1_女主_v01.png';pre_image.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!2I5B',2,2,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\x00'+b'\xff\x00\x00'*2)*2))+chunk(b'IEND',b''));pre_image_ref=f(pre_image)
        for key in ('REQ1','V1'):
            row=rows[key]; item={k:row[k] for k in ('id','code','kind','entity','state','owner','scope','dependencies')};item.update(producer='SYNTHETIC',producer_version='1',interface_version='fixture/1',author='author',evidence_kind='media',file=self.ref,stage_evidence=self.ref)
            if key=='V1':item.update(audio_resources=voice,file=f(audio),ffprobe=f(ffprobe),ffmpeg=f(ffmpeg))
            else:item.update(file=pre_image_ref,version='v01',ffprobe=f(ffprobe))
            c.execute(self.s,'artifact',item); person={'observation':'synthetic','version':item['file']['sha256'],'at':'2026-01-01T11:00:00Z','evidence':self.ref};c.execute(self.s,'review',{'id':key,'subject_sha256':item['file']['sha256'],'scope':row['scope'],'evidence':self.ref,'author_review':dict(person,reviewer='author'),'main_review':dict(person,reviewer='main'),'partner_review':dict(person,reviewer='partner'),'discussion_at':'2026-01-01T12:00:00Z','discussion':'synthetic','open_issues':[]})
        self.s['reservations']['prior']={'status':'failed','charged':'1','kind':'image','logical_id':'REQ1'}
        data={'asset_project':ap2,'prompt_project':pp2,'targets':['REQ1']};preview=c.execute(self.s,'plan-repair-preview',data);self.assertEqual(preview['affected'],['REQ1']); subject=preview['subject_sha256'];person={'observation':'synthetic','version':subject,'at':'2026-01-01T11:00:00Z','evidence':self.ref}
        review={'project_id':'fixture','subject_sha256':subject,'targets':['REQ1'],'affected':['REQ1'],'observation':'synthetic','evidence':self.ref,'author':'a','author_review':dict(person,reviewer='a'),'main_review':dict(person,reviewer='b'),'partner_review':dict(person,reviewer='c'),'discussion_at':'2026-01-01T12:00:00Z','discussion':'synthetic','open_issues':[]}
        result=c.execute(self.s,'plan-repair',dict(data,review=put('repair-review.json',review)));self.assertEqual(result['status'],'PLANNING_REPAIR_REBOUND_REVIEW_REQUIRED');self.assertTrue(self.s['artifacts']['REQ1']['invalidated']);self.assertIn('V1',self.s['reviews']);self.assertIn('prior',self.s['reservations'])
        row=next(x for x in c.validate_inventory(self.s)['entries'] if x['id']=='REQ1');self.assertEqual((row['code'],row['planned_version']),('C1','v02'))
    def test_planning_extension_before_any_production(self):
        self.s['freeze']=None; data=self.professional_fixture(); c.execute(self.s,'freeze',data)
        ap=c.read(data['asset_project']['path']); ar=c.read(ap['resources']['path']); pp=c.read(data['prompt_project']['path']); pr=c.read(pp['resources']['path'])
        ar['requirements'].append({'id':'REQ2','entity_id':'phone','state_id':'base','source_locator':'line2','disposition':'generate','producer':'system','role_tier':'other','prompt_resource_id':'P2','kind':'prop','episodes':['01'],'resource_ids':[],'formal_prompt_code':'P1','short_name':'手机','planned_version':'v01','planned_extension':'.png'})
        pr['pending_images'].append({'id':'P2','kind':'prop','entity_id':'phone','state_id':'base','code':'P1','version':'v01','selection':'pending','file':None}); pr['code_design']['bindings'].append({'resource_id':'P2','kind':'prop','entity_id':'phone','state_id':'base','code':'P1','version':'v01','planned_filename':'P1_手机_v01.png'})
        def put(n,obj):
            p=self.root/n;p.write_text(json.dumps(obj,ensure_ascii=False),encoding='utf8');return {'path':str(p),'sha256':c.digest(p)}
        ap['resources']=put('pre-extension-asset-resources.json',ar); ap2=put('pre-extension-asset-project.json',ap); pp['resources']=put('pre-extension-prompt-resources.json',pr);pp['sources']['asset_plan']=ap2; pp2=put('pre-extension-prompt-project.json',pp)
        preview=c.execute(self.s,'extend-preview',{'asset_project':ap2,'prompt_project':pp2}); subject=preview['subject_sha256']; person={'observation':'synthetic','version':subject,'at':'2026-01-01T11:00:00Z','evidence':self.ref}
        review={'project_id':'fixture','subject_sha256':subject,'added_ids':['REQ2'],'observation':'synthetic','evidence':self.ref,'author':'a','author_review':dict(person,reviewer='a'),'main_review':dict(person,reviewer='b'),'partner_review':dict(person,reviewer='c'),'discussion_at':'2026-01-01T12:00:00Z','discussion':'synthetic','open_issues':[]}
        prior={'file':self.ref,'unchanged':'yes'}; self.s['artifacts']['REQ1']=prior; self.s['reviews']['REQ1']={'unchanged':'yes'}
        c.execute(self.s,'extend-plan',{'asset_project':ap2,'prompt_project':pp2,'review':put('pre-extension-review.json',review)})
        self.assertIsNone(self.s['production']); self.assertIsNone(self.s['pending_extension']); self.assertEqual(self.s['artifacts']['REQ1'],prior); self.assertIn('REQ1',self.s['reviews']); self.assertIn('REQ2',{r['id'] for r in c.validate_inventory(self.s)['entries']})
    def test_character_adopted_name_must_match_prompt_names(self):
        self.s['freeze']=None; data=self.professional_fixture()
        ap=c.read(data['asset_project']['path']); ar=c.read(ap['resources']['path']); req=ar['requirements'][0]; req['short_name']='安娜'; req['adopted_character_name']='安娜'
        Path(ap['resources']['path']).write_text(json.dumps(ar,ensure_ascii=False),encoding='utf8'); ap['resources']['sha256']=c.digest(ap['resources']['path']); Path(data['asset_project']['path']).write_text(json.dumps(ap),encoding='utf8'); data['asset_project']['sha256']=c.digest(data['asset_project']['path'])
        pp=c.read(data['prompt_project']['path']); names=Path(pp['sources']['names']['path']); names.write_text(json.dumps({'person1':{'name':'Ana'}}),encoding='utf8'); pp['sources']['names']['sha256']=c.digest(names)
        pr=c.read(pp['resources']['path']); pr['code_design']['bindings'][0]['planned_filename']='C1_安娜_v01.png'; Path(pp['resources']['path']).write_text(json.dumps(pr,ensure_ascii=False),encoding='utf8'); pp['resources']['sha256']=c.digest(pp['resources']['path']); Path(data['prompt_project']['path']).write_text(json.dumps(pp),encoding='utf8'); data['prompt_project']['sha256']=c.digest(data['prompt_project']['path'])
        with self.assertRaisesRegex(ValueError,'ADOPTED_CHARACTER_NAME_MISMATCH'): c.execute(self.s,'freeze',data)
    def test_professional_code_mismatch_blocks_freeze(self):
        self.s['freeze']=None; data=self.professional_fixture()
        ap=c.read(data['asset_project']['path']); ar=c.read(ap['resources']['path']); ar['requirements'][0]['formal_prompt_code']='Image9999'
        Path(ap['resources']['path']).write_text(json.dumps(ar,ensure_ascii=False),encoding='utf8'); ap['resources']['sha256']=c.digest(ap['resources']['path'])
        Path(data['asset_project']['path']).write_text(json.dumps(ap),encoding='utf8'); data['asset_project']['sha256']=c.digest(data['asset_project']['path'])
        with self.assertRaisesRegex(ValueError,'FORMAL_PROMPT_CODE_MISMATCH'): c.execute(self.s,'freeze',data)
    def test_production_gate_with_bound_synthetic_media_and_three_reviews(self):
        # Each version is built and recorded by the real sibling specialist.
        # Its test modules run separately so their imports cannot affect later tests.
        prompt_tests = Path(__file__).resolve().parents[2] / 'drama-prompt-generator' / 'tests'
        result = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-m', 'unittest', '-v',
            'test_native_production_handoff.NativeProduction.test_extend_with_independently_recorded_project',
            'test_native_production_handoff.NativeProduction.test_image_conditioned_voice_impact'],
            cwd=prompt_tests, capture_output=True, text=True, encoding='utf8')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
    def test_state_save_and_lock(self):
        with c.locked(self.root):
            c.save(self.root,self.s,'fixture',{})
            with self.assertRaises(FileExistsError):
                with c.locked(self.root): pass
        self.assertEqual(c.read(self.root/'work'/'novel-video.json')['sequence'],1)
        self.assertEqual(len(list((self.root/'work'/'novel-video-records').iterdir())),1)

if __name__=='__main__': unittest.main()

