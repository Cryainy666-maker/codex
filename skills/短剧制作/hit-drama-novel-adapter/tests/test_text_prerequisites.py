"""Synthetic prerequisites; no real users or human review."""
import importlib.util,json,tempfile,unittest
from pathlib import Path
from synthetic_localization_prerequisite_fixture import localization_prerequisite_fixture
from synthetic_adapt_prerequisite_fixture import adapt_prerequisite_fixture
from synthetic_extraction_fixture import ref,write
from synthetic_video_script_prerequisite_fixture import video_script_prerequisite_fixture
spec=importlib.util.spec_from_file_location('unified_text',Path(__file__).resolve().parents[1]/'scripts/unified_text.py')
u=importlib.util.module_from_spec(spec);spec.loader.exec_module(u)
class PrerequisiteTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory(prefix='SYNTHETIC-prereq-');self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
    def test_preserve_and_relocate_authorized(self):
        for mode in ('preserve','relocate'):
            f=localization_prerequisite_fixture(self.root/mode,mode=mode,prompt_ready=True)
            result=u.validate_text(f['project'],f['handoff'],'localization','prerequisite')
            self.assertEqual(result['output_sha256'],ref(f['output'])['sha256'])
            self.assertFalse(result['user_accepted'])
    def test_adapt_script_without_script_goal_and_missing_script_auth(self):
        f=adapt_prerequisite_fixture(self.root/'adapt',prompt_ready=True)
        self.assertEqual(u.validate_text(f['project'],f['handoff'],'script','prerequisite')['status'],'PASS')
        intake=json.loads(f['intake'].read_text(encoding='utf-8'));intake['authorization']['actions'].remove('script');write(f['intake'],intake)
        project=json.loads(f['project'].read_text(encoding='utf-8'));project['workflow_intake']=ref(f['intake']);write(f['project'],project)
        with self.assertRaisesRegex(ValueError,'AUTHORIZATION_ACTION_REQUIRED'):u.validate_text(f['project'],f['handoff'],'script','prerequisite')
    def test_readonly_does_not_reauthorize_writing(self):
        f=localization_prerequisite_fixture(self.root/'readonly',readonly=True)
        self.assertEqual(u.validate_text(f['project'],f['handoff'],'localization','prerequisite','analyze')['status'],'PASS')
        with self.assertRaises(ValueError):u.validate_text(f['project'],f['handoff'],'localization','prerequisite','execute')
    def test_historical_review_survives_permission_and_derived_change(self):
        f=localization_prerequisite_fixture(self.root/'historic');before=f['handoff'].read_bytes()
        intake=json.loads(f['intake'].read_text(encoding='utf-8'));intake['goals']=['video'];intake['authorization']['actions']=['video']
        extra=write(self.root/'other-derived.txt','SYNTHETIC');intake['sources'].append({**ref(extra),'role':'derived'});write(f['intake'],intake)
        project=json.loads(f['project'].read_text(encoding='utf-8'));project['workflow_intake']=ref(f['intake']);write(f['project'],project)
        self.assertEqual(u.validate_text(f['project'],f['handoff'],'localization','prerequisite','analyze')['status'],'PASS')
        self.assertEqual(before,f['handoff'].read_bytes())
        with self.assertRaises(ValueError):u.validate_text(f['project'],f['handoff'],'localization','prerequisite','execute')

    def test_faithful_text_ignores_new_paywall_and_accent(self):
        f=localization_prerequisite_fixture(self.root/'text-domain');before=f['handoff'].read_bytes()
        intake=json.loads(f['intake'].read_text(encoding='utf-8'));intake['paywall']={'status':'confirmed','basis':'source','last_free_episode':'1','first_paid_episode':'2','scan':{'coverage':'complete','finding':'found','sources':[ref(f['source'])],'scope':f['scope'],'locations':['SYNTHETIC'],'evidence':ref(self.root/'text-domain/evidence.txt')}}
        intake['localization']['accent']='SYNTHETIC new accent';write(f['intake'],intake)
        project=json.loads(f['project'].read_text(encoding='utf-8'));project['workflow_intake']=ref(f['intake']);write(f['project'],project)
        self.assertEqual(u.validate_text(f['project'],f['handoff'],'localization','prerequisite','analyze')['status'],'PASS');self.assertEqual(before,f['handoff'].read_bytes())

    def test_paywall_sensitive_adaptation_is_invalidated(self):
        f=adapt_prerequisite_fixture(self.root/'adapt-domain');intake=json.loads(f['intake'].read_text(encoding='utf-8'))
        intake['paywall']={'status':'confirmed','basis':'source','last_free_episode':'1','first_paid_episode':'2','scan':{'coverage':'complete','finding':'found','sources':[ref(f['source'])],'scope':f['scope'],'locations':['SYNTHETIC'],'evidence':ref(self.root/'adapt-domain/evidence.txt')}}
        write(f['intake'],intake);project=json.loads(f['project'].read_text(encoding='utf-8'));project['workflow_intake']=ref(f['intake']);write(f['project'],project)
        with self.assertRaisesRegex(ValueError,'HISTORICAL_INTAKE_CONTENT_CHANGED'):u.validate_text(f['project'],f['handoff'],'script','prerequisite','analyze')

    def test_preserve_cannot_upgrade_to_adaptation(self):
        f=localization_prerequisite_fixture(self.root/'preserve');handoff=json.loads(f['handoff'].read_text(encoding='utf-8'))
        handoff['mode']='adaptation';write(f['handoff'],handoff)
        with self.assertRaisesRegex(ValueError,'MODE_LOCALIZATION_CONFLICT'):u.validate_text(f['project'],f['handoff'],'localization','prerequisite')
    def test_video_preserve_script_prerequisite_requires_script_authorization(self):
        f=video_script_prerequisite_fixture(self.root/'video')
        self.assertEqual(u.validate_text(f['project'],f['handoff'],'script','prerequisite')['status'],'PASS')
        intake=json.loads(f['intake'].read_text(encoding='utf-8'));self.assertEqual(intake['goals'],['prompts'])
        intake['authorization']['actions'].remove('script');write(f['intake'],intake)
        project=json.loads(f['project'].read_text(encoding='utf-8'));project['workflow_intake']=ref(f['intake']);write(f['project'],project)
        with self.assertRaisesRegex(ValueError,'AUTHORIZATION_ACTION_REQUIRED'):u.validate_text(f['project'],f['handoff'],'script','prerequisite')

    def test_relocate_cannot_use_script_prerequisite(self):
        f=localization_prerequisite_fixture(self.root/'relocate',mode='relocate')
        with self.assertRaises(ValueError):u.validate_text(f['project'],f['handoff'],'script','prerequisite')
if __name__=='__main__':unittest.main()
