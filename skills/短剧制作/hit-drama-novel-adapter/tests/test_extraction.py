"""Synthetic extraction records only; never a real review or user decision."""
import importlib.util,json,tempfile,unittest
from pathlib import Path
from synthetic_extraction_fixture import extraction_fixture,ref,write
spec=importlib.util.spec_from_file_location('unified_text',Path(__file__).resolve().parents[1]/'scripts/unified_text.py')
u=importlib.util.module_from_spec(spec);spec.loader.exec_module(u)

class ExtractionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='SYNTHETIC-extract-');self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.f=extraction_fixture(self.root)
    def load(self,p):return json.loads(p.read_text(encoding='utf-8'))
    def check(self):return u.validate_extraction(self.f['project'],self.f['handoff'],'prompt')
    def output_change(self,change):
        output=self.load(self.f['output']);change(output);write(self.f['output'],output)
        hand=self.load(self.f['handoff']);hand['output']=ref(self.f['output']);write(self.f['handoff'],hand)
        intake=self.load(self.f['intake']);intake['sources'][1]={**ref(self.f['output']),'role':'derived'};write(self.f['intake'],intake)
        project=self.load(self.f['project']);project['workflow_intake']=ref(self.f['intake']);write(self.f['project'],project)
    def test_french_txt_to_json_readonly(self):
        before={str(p):p.read_bytes() for p in self.root.rglob('*') if p.is_file()};result=self.check()
        self.assertEqual(result['output_sha256'],ref(self.f['output'])['sha256']);self.assertFalse(result['user_accepted'])
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.root.rglob('*') if p.is_file()})
    def test_docx_and_assets_only(self):
        f=extraction_fixture(self.root/'docx',action='asset_plan',source_format='docx')
        self.assertEqual(u.validate_extraction(f['project'],f['handoff'],'asset_plan')['status'],'PASS')
        intake=self.load(f['intake']);self.assertEqual(intake['goals'],['assets']);self.assertNotIn('script',intake['authorization']['actions'])
    def test_changed_text_rehashed_is_rejected(self):
        self.output_change(lambda d:d['episodes'][0]['scenes'][0]['beats'][0].update(text='Au revoir.'))
        with self.assertRaisesRegex(ValueError,'EXTRACT_TEXT_CHANGED_OR_TRANSLATED'):self.check()
    def test_changed_voice_or_speaker_is_rejected(self):
        self.output_change(lambda d:d['episodes'][0]['scenes'][0]['beats'][0].update(type='dialogue'))
        with self.assertRaisesRegex(ValueError,'EXTRACT_VOICE_OR_SPEAKER_CHANGED'):self.check()
    def test_unmapped_extra_beat_is_rejected(self):
        self.output_change(lambda d:d['episodes'][0]['scenes'][0]['beats'].append({'type':'vo','speaker':'Narrator','text':'Invented.'}))
        with self.assertRaisesRegex(ValueError,'EXTRACT_OUTPUT_CONTENT_OMITTED'):self.check()
    def test_no_authorization_or_language_mismatch(self):
        intake=self.load(self.f['intake']);intake['authorization']['actions']=[];write(self.f['intake'],intake)
        project=self.load(self.f['project']);project['workflow_intake']=ref(self.f['intake']);write(self.f['project'],project)
        with self.assertRaisesRegex(ValueError,'AUTHORIZATION_ACTION_REQUIRED'):self.check()
        self.f=extraction_fixture(self.root/'other');hand=self.load(self.f['handoff']);hand['source_language']='es';write(self.f['handoff'],hand)
        with self.assertRaisesRegex(ValueError,'HANDOFF_PROJECT_SCOPE_LANGUAGE_MISMATCH'):self.check()
    def test_primary_source_omitted_is_rejected(self):
        mapping=self.load(self.f['mapping']);mapping['sources']=[];write(self.f['mapping'],mapping)
        hand=self.load(self.f['handoff']);hand['mapping']=ref(self.f['mapping']);write(self.f['handoff'],hand)
        with self.assertRaisesRegex(ValueError,'SOURCE_COVERAGE_MISSING'):self.check()
    def test_review_cannot_be_same_person_or_reordered(self):
        hand=self.load(self.f['handoff']);p=Path(hand['reviews']['buddy']['path']);row=self.load(p);row['reviewer']='SYNTHETIC-main';write(p,row)
        hand['reviews']['buddy']=ref(p);write(self.f['handoff'],hand)
        with self.assertRaisesRegex(ValueError,'INDEPENDENT_REVIEWERS_REQUIRED'):self.check()
        self.f=extraction_fixture(self.root/'other');hand=self.load(self.f['handoff']);p=Path(hand['reviews']['discussion']['path']);row=self.load(p);row['created_at']='2025-01-01T00:00:00+00:00';write(p,row)
        hand['reviews']['discussion']=ref(p);write(self.f['handoff'],hand)
        with self.assertRaisesRegex(ValueError,'DISCUSSION_ORDER_INVALID'):self.check()
    def test_readonly_review_without_new_prompt_authorization(self):
        f=extraction_fixture(self.root/'readonly',readonly=True)
        self.assertEqual(u.validate_extraction(f['project'],f['handoff'],'analyze')['status'],'PASS')
        with self.assertRaisesRegex(ValueError,'AUTHORIZATION_ACTION_REQUIRED'):
            u.validate_extraction(f['project'],f['handoff'],'prompt')

    def test_historical_extraction_survives_permission_change_without_rewriting_review(self):
        before=self.f['handoff'].read_bytes();intake=self.load(self.f['intake']);intake['goals']=['video'];intake['authorization']['actions']=['video']
        extra=write(self.root/'other-derived.txt','SYNTHETIC');intake['sources'].append({**ref(extra),'role':'derived'})
        write(self.f['intake'],intake);project=self.load(self.f['project']);project['workflow_intake']=ref(self.f['intake']);write(self.f['project'],project)
        self.assertEqual(u.validate_extraction(self.f['project'],self.f['handoff'],'analyze')['status'],'PASS')
        self.assertEqual(before,self.f['handoff'].read_bytes())
        with self.assertRaises(ValueError):u.validate_extraction(self.f['project'],self.f['handoff'],'prompt')

    def test_extraction_history_ignores_later_paywall_and_accent(self):
        before=self.f['handoff'].read_bytes();intake=self.load(self.f['intake']);intake['goals']=['video'];intake['authorization']['actions']=['video'];intake['paywall']={'status':'pending'};intake['localization']['accent']='SYNTHETIC new accent';write(self.f['intake'],intake)
        project=self.load(self.f['project']);project['workflow_intake']=ref(self.f['intake']);write(self.f['project'],project)
        self.assertEqual(u.validate_extraction(self.f['project'],self.f['handoff'],'analyze')['status'],'PASS');self.assertEqual(before,self.f['handoff'].read_bytes())

    def test_preserve_cannot_be_used_for_creative_adaptation(self):
        intake=self.load(self.f['intake']);intake['localization']['mode']='adapt';write(self.f['intake'],intake)
        project=self.load(self.f['project']);project['workflow_intake']=ref(self.f['intake']);write(self.f['project'],project)
        with self.assertRaisesRegex(ValueError,'LOCALIZATION_MODE_CONFLICT'):self.check()

if __name__=='__main__':unittest.main()

