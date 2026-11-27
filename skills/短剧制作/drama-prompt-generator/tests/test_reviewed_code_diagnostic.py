"""SYNTHETIC malformed reviewed metadata: explicit error, no normalization."""
import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import workflow_contract as wc

class ReviewedCodeDiagnostic(unittest.TestCase):
    def make(self,visual):
        r={'items':[dict(id='scene',entity_id='room',kind='scene',code='Scene2001',file=None)] if visual else []}
        r['code_design']=wc.code_template({},r,Path('.'));r['code_design'].update(status='reviewed',reviewer='SYNTHETIC reviewer',basis='SYNTHETIC exact rows')
        return r
    def errors(self,r):
        e=[];wc.validate_codes({},r,Path('.'),lambda *x:e.append(x));return [x[0] for x in e]
    def test_reviewed_current_subject_non_list_refuses_with_existing_error(self):
        for visual in (True,False):
            for bad in (None,{},'bad',False,3):
                with self.subTest(visual=visual,bad=bad):
                    r=self.make(visual);r['code_design']['bindings']=bad;before=copy.deepcopy(r)
                    self.assertEqual(self.errors(r),['IMAGE_CODE_BINDINGS_CHANGED_OR_INCOMPLETE']);self.assertEqual(r,before)
    def test_valid_empty_list_applies_only_to_zero_current_objects(self):
        for visual in (True,False):
            r=self.make(visual);r['code_design']['bindings']=[]
            self.assertEqual(self.errors(r),['IMAGE_CODE_BINDINGS_CHANGED_OR_INCOMPLETE'] if visual else [])
    def test_original_metadata_and_subject_priority_remain(self):
        r=self.make(True);r['code_design'].update(status='pending',bindings=None)
        self.assertEqual(self.errors(r),['IMAGE_CODE_DESIGN_REQUIRED'])
        r['code_design'].update(status='reviewed',subject_sha256='0'*64)
        self.assertEqual(self.errors(r),['IMAGE_CODE_DESIGN_STALE','IMAGE_CODE_BINDINGS_CHANGED_OR_INCOMPLETE'])

    def test_reviewed_declared_mapping_does_not_claim_unviewed_media(self):
        r=self.make(True);r['items'][0]['selection']='candidate'
        r['code_design']=wc.code_template({},r,Path('.'))
        r['code_design'].update(status='reviewed',reviewer='SYNTHETIC declared-mapping reviewer',
            basis='Exact source-declared entity/state/file mapping; image not visually reviewed or adopted')
        before=copy.deepcopy(r)
        self.assertEqual(self.errors(r),[])
        self.assertEqual(r,before)
        self.assertIsNone(r['items'][0]['file'])
        self.assertEqual(r['items'][0]['selection'],'candidate')
        self.assertNotIn('reviews',r['items'][0])
    def test_unviewed_media_does_not_waive_mapping_review(self):
        for field,value in [('status','pending'),('reviewer',''),('basis','')]:
            with self.subTest(field=field):
                r=self.make(True);r['code_design'][field]=value
                self.assertIn('IMAGE_CODE_DESIGN_REQUIRED',self.errors(r))
    def test_wrong_declared_identity_still_refuses(self):
        r=self.make(True);r['code_design']['bindings'][0]['entity_id']='different-owner'
        self.assertIn('IMAGE_CODE_BINDINGS_CHANGED_OR_INCOMPLETE',self.errors(r))
    def test_text_mapping_does_not_release_candidate_media_generation(self):
        import tempfile
        from test_workflow import Fixture,w
        with tempfile.TemporaryDirectory(prefix='mapping-media-boundary-') as directory:
            f=Fixture(Path(directory)/'fixture')
            for item in f.r['items']:
                if item.get('kind')!='audio':item['selection']='candidate'
            f.save()
            report=w.check(f.pp,stage='pre_generate')
            self.assertIn('ASSET_NOT_ADOPTED',{row['code'] for row in report['errors']})

if __name__=='__main__':unittest.main()
