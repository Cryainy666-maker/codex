"""Synthetic first-script preflight: no script parent or user acceptance."""
import importlib.util,json,tempfile,unittest
from pathlib import Path
from synthetic_preflight_fixture import video_analysis_fixture,advance_analysis_to_script,adoption,ref,write
spec=importlib.util.spec_from_file_location('remake',Path(__file__).resolve().parents[1]/'scripts/unified_remake.py')
u=importlib.util.module_from_spec(spec);spec.loader.exec_module(u)
class AnalysisTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory(prefix='SYNTHETIC-analysis-');self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.f=video_analysis_fixture(self.root)
    def check(self,action='script'):return u.validate_analysis_preflight(self.f['project'],self.f['adoption'],action)
    def test_script_and_localize_without_script_parent(self):
        before={str(p):p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.assertFalse(self.check()['script_parent_required']);self.assertFalse((self.root/'script.json').exists())
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.root.rglob('*') if p.is_file()})
        g=video_analysis_fixture(self.root/'localize','localize');self.assertEqual(u.validate_analysis_preflight(g['project'],g['adoption'],'localize')['status'],'PASS')
    def test_missing_authorization_and_stale_video(self):
        intake=json.loads(self.f['intake'].read_text(encoding='utf-8'));intake['authorization']['actions']=[];write(self.f['intake'],intake)
        project=json.loads(self.f['project'].read_text(encoding='utf-8'));project['workflow_intake']=ref(self.f['intake']);write(self.f['project'],project)
        with self.assertRaisesRegex(ValueError,'AUTHORIZATION_ACTION_REQUIRED'):self.check()
        self.f=video_analysis_fixture(self.root/'other');self.f['video'].write_text('changed',encoding='utf-8')
        with self.assertRaises(ValueError):self.check()
    def test_readonly_reuse_after_new_derived_and_authorization_change(self):
        intake=json.loads(self.f['intake'].read_text(encoding='utf-8'));derived=write(self.root/'new-script.json',{'synthetic':'derived'})
        intake['sources'].append({**ref(derived),'role':'derived'});intake['goals']=['video'];intake['authorization']['actions']=['video'];write(self.f['intake'],intake)
        project=json.loads(self.f['project'].read_text(encoding='utf-8'));project['workflow_intake']=ref(self.f['intake']);write(self.f['project'],project)
        self.assertEqual(self.check('analyze')['status'],'PASS')
        with self.assertRaises(ValueError):self.check('script')

    def test_real_order_analysis_then_script_without_resigning_analysis(self):
        f=video_analysis_fixture(self.root/'sequence','script',paywall_ready=True)
        self.assertEqual(u.validate_analysis_preflight(f['project'],f['adoption'],'script')['status'],'PASS')
        old=Path(f['adoption']).read_bytes();g=advance_analysis_to_script(f)
        self.assertEqual(u.validate_preflight(g['project'],g['full_adoption'],'prompt')['status'],'PASS')
        self.assertEqual(old,Path(f['adoption']).read_bytes())

    def test_analysis_pending_to_confirmed_and_accent_does_not_resign(self):
        f=video_analysis_fixture(self.root/'domain','script',paywall_ready=False)
        self.assertEqual(u.validate_analysis_preflight(f['project'],f['adoption'],'script')['status'],'PASS')
        before=Path(f['adoption']).read_bytes();g=advance_analysis_to_script(f,confirm_paywall=True)
        intake=json.loads(g['intake'].read_text(encoding='utf-8'));intake['localization']['accent']='SYNTHETIC new accent';write(g['intake'],intake)
        project=json.loads(g['project'].read_text(encoding='utf-8'));project['workflow_intake']=ref(g['intake']);write(g['project'],project)
        self.assertEqual(u.validate_preflight(g['project'],g['full_adoption'],'prompt')['status'],'PASS')
        self.assertEqual(before,Path(f['adoption']).read_bytes())

    def test_video_prompts_only_can_start_authorized_script(self):
        intake=json.loads(self.f['intake'].read_text(encoding='utf-8'));intake['goals']=['prompts'];intake['authorization']['actions']=['script'];write(self.f['intake'],intake)
        project=json.loads(self.f['project'].read_text(encoding='utf-8'));project['workflow_intake']=ref(self.f['intake']);write(self.f['project'],project)
        self.assertEqual(self.check('script')['status'],'PASS')
        intake['authorization']['actions']=[];write(self.f['intake'],intake);project['workflow_intake']=ref(self.f['intake']);write(self.f['project'],project)
        with self.assertRaisesRegex(ValueError,'AUTHORIZATION_ACTION_REQUIRED'):self.check('script')

    def test_script_and_analysis_before_paywall_decision_preserve_both_reviews(self):
        f=video_analysis_fixture(self.root/'both-pending','script');self.assertEqual(u.validate_analysis_preflight(f['project'],f['adoption'],'script')['status'],'PASS')
        g=advance_analysis_to_script(f);before=Path(g['full_adoption']).read_bytes()
        intake=json.loads(g['intake'].read_text(encoding='utf-8'));intake['paywall']={'status':'confirmed','basis':'source','last_free_episode':'1','first_paid_episode':'2',
          'scan':{'coverage':'complete','finding':'found','sources':[ref(g['video'])],'scope':g['scope'],'locations':['SYNTHETIC position'],'evidence':ref(g['auth'])}}
        write(g['intake'],intake);project=json.loads(g['project'].read_text(encoding='utf-8'));project['workflow_intake']=ref(g['intake']);write(g['project'],project)
        self.assertEqual(u.validate_preflight(g['project'],g['full_adoption'],'prompt')['status'],'PASS')
        self.assertEqual(before,Path(g['full_adoption']).read_bytes())

    def test_later_production_scope_keeps_source_analysis_but_invalidates_script(self):
        f=video_analysis_fixture(self.root/'future-production','script',production_episodes=None)
        self.assertEqual(u.validate_analysis_preflight(f['project'],f['adoption'],'script')['status'],'PASS')
        old_adoption=Path(f['adoption']).read_bytes();analysis_record=json.loads(old_adoption.decode('utf-8'))
        analysis_reviews={name:Path(value['path']).read_bytes() for name,value in analysis_record['stages']['analysis']['reviews'].items()}
        intake=json.loads(f['intake'].read_text(encoding='utf-8'));intake['scope']['production_episodes']=['03','04'];write(f['intake'],intake)
        project=json.loads(f['project'].read_text(encoding='utf-8'));project['workflow_intake']=ref(f['intake']);write(f['project'],project)
        self.assertEqual(u.validate_analysis_preflight(f['project'],f['adoption'],'analyze')['status'],'PASS')
        self.assertEqual(old_adoption,Path(f['adoption']).read_bytes())
        for name,value in analysis_record['stages']['analysis']['reviews'].items():self.assertEqual(analysis_reviews[name],Path(value['path']).read_bytes())
        # Source scope and original bytes remain binding despite the new output episodes.
        scope03=dict(intake['scope']);intake['scope']['episodes']=['2'];write(f['intake'],intake);project['workflow_intake']=ref(f['intake']);write(f['project'],project)
        with self.assertRaises(ValueError):u.validate_analysis_preflight(f['project'],f['adoption'],'analyze')
        intake['scope']=scope03;other=write(self.root/'SYNTHETIC-other-video.mp4','different source');intake['sources'][0]={**ref(other),'role':'primary'};write(f['intake'],intake);project['workflow_intake']=ref(f['intake']);write(f['project'],project)
        with self.assertRaises(ValueError):u.validate_analysis_preflight(f['project'],f['adoption'],'analyze')
        intake['sources'][0]={**ref(f['video']),'role':'primary'};intake['localization']['production_language']='es';write(f['intake'],intake)
        project['workflow_intake']=ref(f['intake']);write(f['project'],project)
        with self.assertRaises(ValueError):u.validate_analysis_preflight(f['project'],f['adoption'],'analyze')
        # Adopt a real scope-matched synthetic script while retaining the old analysis stage.
        intake['localization']['production_language']='fr'
        manuscript=write(self.root/'SYNTHETIC-produced-script.json',{'episodes':[{'episode':ep,'production_language':'fr','scenes':[{'beats':[{'type':'vo','speaker':'narrator','text':'SYNTHETIC '+ep}]}]} for ep in ('03','04')]})
        script=self.root/'SYNTHETIC-produced-map.json';shot=json.loads(f['analysis'].read_text(encoding='utf-8'))['entries'][0]['source_shots'][0]
        write(script,{'protocol':'remake-source-map/1','project_id':f['pid'],'stage':'script','adopted_script':ref(manuscript),
            'parent_maps':[{**ref(f['analysis']),'role':'source_map'}],
            'entries':[{'id':'script-event','execution_mode':'source_transfer','source_event_ids':['original-1'],
                        'source_shots':[shot],'unit_ids':['EP03_S01_B001','EP04_S01_B001']}]})
        intake['sources'].append({**ref(manuscript),'role':'derived'});intake['goals']=['assets'];intake['authorization']['actions']=['asset_plan']
        intake['paywall']={'status':'confirmed','basis':'source','last_free_episode':'03','first_paid_episode':'04',
            'scan':{'coverage':'complete','finding':'found','sources':[ref(f['video'])],'scope':scope03,
                    'locations':['SYNTHETIC source location'],'evidence':ref(f['auth'])}}
        write(f['intake'],intake);project['workflow_intake']=ref(f['intake']);write(f['project'],project)
        _,fresh=adoption(self.root/'synthetic-script-review',f['pid'],f['analysis'],script,manuscript,[f['video'],manuscript],f['auth'],scope03,f['intake'])
        fresh['stages']['analysis']=analysis_record['stages']['analysis'];full=write(self.root/'SYNTHETIC-full-adoption.json',fresh)
        self.assertEqual(u.validate_preflight(f['project'],full,'asset_plan')['status'],'PASS')
        intake['scope']['production_episodes']=['05'];intake['paywall']['scan']['scope']=intake['scope'];write(f['intake'],intake);project['workflow_intake']=ref(f['intake']);write(f['project'],project)
        with self.assertRaises(ValueError):u.validate_preflight(f['project'],full,'asset_plan')
        self.assertEqual(old_adoption,Path(f['adoption']).read_bytes())

    def test_no_asset_prompt_shortcut(self):
        with self.assertRaisesRegex(ValueError,'ANALYSIS_ACTION_INVALID'):self.check('prompt')
    def test_stale_scope(self):
        record=json.loads(self.f['adoption'].read_text(encoding='utf-8'));record['scope']={'description':'different'};write(self.f['adoption'],record)
        with self.assertRaisesRegex(ValueError,'SCOPE_OR_INTAKE_STALE'):self.check()
if __name__=='__main__':unittest.main()
