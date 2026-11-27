"""F01-F15 positive/negative regression. Every media/review/call is SYNTHETIC."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

from tests.test_asset_intake import Fixture
import asset_plan as a
import asset_flow as adapter
import flow_core as c
from asset_release import localization_module
from run_tests import discovery_complete

ROOT=Path(__file__).resolve().parents[1]
L=localization_module()


def write(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='asset-release-')
        self.root=Path(self.tmp.name)
        self.f=Fixture(self.root/'task');self.f.media()

    def tearDown(self):self.tmp.cleanup()

    def check(self,action='deliver',ids=None):return a.check(self.f.pp,action,ids)
    def codes(self,result):return {x['code'] for x in result['errors']}
    def valid(self,result):self.assertEqual(result['errors'],[],json.dumps(result['errors'],ensure_ascii=False))

    def variant(self):
        f=self.f;req=f.r['requirements'][0]
        req.update(kind='character',role_scope='supporting',identity_mode='retained',disposition='variant')
        f.r['asset_intake']['scene_occurrences']=[]
        req.pop('time_of_day',None);req.pop('scene_occurrence_ids',None)
        req['plan'].update(layout='single_row_four',inputs=[{'resource_id':'MOTHER','purpose':'SYNTHETIC locked base'}],identity_lock_resource_ids=['MOTHER'])
        f.r['items'][0]['kind']='character'
        f.png('mother.png',3)
        mother=copy.deepcopy(f.r['items'][0]);mother.update(id='MOTHER',state_id='base',code='TEST_MOTHER',file=f.ref('mother.png'))
        for rev in mother['reviews'].values():rev['subject_sha256']=mother['file']['sha256']
        f.r['items'].append(mother);f.seal()

    def generated(self,variant=False):
        if variant:self.variant()
        f=self.f
        if f.r['requirements'][0]['disposition']=='reuse':f.r['requirements'][0]['disposition']='generate'
        f.seal()
        prepared=a.check(f.pp,'pre_generate',['REQ1']);self.valid(prepared)
        receipt=f.root/'precall.json';write(receipt,prepared)
        plan=f.r['requirements'][0]['plan']
        inputs=[]
        for x in plan['inputs']:
            item=next(i for i in f.r['items'] if i['id']==x['resource_id'])
            inputs.append({'id':item['id'],'file':item['file'],'purpose':'SYNTHETIC actual fixture input'})
        call={'trace_id':'SYNTHETIC_CALL','tool':plan['tool'],'prompt':plan['prompt'],'actual_inputs':inputs,
              'requirement_id':'REQ1','step_id':'main','plan_sha256':prepared['prepared_requirements']['REQ1']['plan_sha256'],
              'native_call_id':None,'native_call_id_reason':'No service call, synthetic regression only'}
        f.r['items'][0]['provenance']={'schema_version':1,'operation':'generate','precall_receipt':f.ref('precall.json'),'calls':[call],
                                      'resource_inputs':copy.deepcopy(inputs)}
        f.save();return call

    def profile(self,documents=()):
        profile={'schema_version':1,'project':'SYNTHETIC','language':{'profile':'neutral-spanish','display_name':'国际化西班牙语'},
                 'target_readers':['spain','latin-america'],'research_scope':'spain-and-latin-america',
                 'setting':{'country':'Mexico','city_or_fictional_prototype':'SYNTHETIC','period':'SYNTHETIC','climate_and_social_context':'SYNTHETIC'},
                 'setting_choice':{'basis':'user_locked','reason':'SYNTHETIC'},'research':[],'uses':[],'market_evidence':[],'audio_references':[]}
        path=self.root/'profile.json';write(path,profile)
        report=L.check(path,documents,mode='plan')
        profile['semantic_review']={'status':'pass','reviewer':'SYNTHETIC','scope':'Synthetic test only',
            'subject_sha256':report['semantic_subject_sha256'],'evidence':[c.file_ref(self.f.root/'checks.txt',path)]}
        write(path,profile);return path,profile

    def record(self,report):
        path=self.root/'professional.json';write(path,report)
        return c.record_result(self.f.pp,self.root/'state.json','TASK1',c.file_ref(path))

    def historical_generated(self, producer_file='historical-producer-1.0.1.json'):
        # Synthetic receipt only: emulate the known historical role set without executing old code.
        self.generated();f=self.f
        old=copy.deepcopy(f.p);old.pop('workflow_intake')
        req=f.r['requirements'][0];fp=a.plan_fingerprint(old,f.r,req,f.pp,f.rp)
        req['plan']['first_review']['plan_sha256']=fp
        path=f.root/'precall.json';receipt=json.loads(path.read_text(encoding='utf-8'))
        prepared=receipt['prepared_requirements']['REQ1']
        prepared.update(plan_sha256=fp,plan=copy.deepcopy(req['plan']),production_context=a.production_context(old,f.pp))
        roles=json.loads((ROOT/'references'/producer_file).read_text(encoding='utf-8'))['roles']
        receipt['tool_inputs']=[{'path':'SYNTHETIC/old-skill/'+role,'sha256':sha} for role,sha in roles.items()]
        call=f.r['items'][0]['provenance']['calls'][0];call['plan_sha256']=fp
        write(path,receipt);f.r['items'][0]['provenance']['precall_receipt']=f.ref('precall.json');f.save()
        return receipt

    def test_historical_producer_exact_fingerprint_and_current_checks(self):
        receipt=self.historical_generated();self.valid(self.check())
        f=self.f;path=f.root/'precall.json'
        for mutation in ('role','digest','missing','extra'):
            value=copy.deepcopy(receipt);rows=value['tool_inputs']
            if mutation=='role':rows[0]['path']+='-altered'
            elif mutation=='digest':rows[0]['sha256']='0'*64
            elif mutation=='missing':rows.pop()
            else:rows.append(copy.deepcopy(rows[0]))
            write(path,value);f.r['items'][0]['provenance']['precall_receipt']=f.ref('precall.json');f.save()
            with self.subTest(mutation=mutation):self.assertIn('ASSET_PRECALL_LINK_REQUIRED',self.codes(self.check()))
        write(path,receipt);f.r['items'][0]['provenance']['precall_receipt']=f.ref('precall.json')
        f.r['items'][0]['reviews']['visual']['status']='pending';f.save()
        self.assertIn('REVIEW_REQUIRED',self.codes(self.check()))

    def test_formal_2_producer_complete_set_passes_and_mixing_blocks(self):
        receipt=self.historical_generated('historical-producer-formal-2.json');self.valid(self.check())
        path=self.f.root/'precall.json'
        prior=json.loads((ROOT/'references/historical-producer-1.0.1.json').read_text(encoding='utf-8'))['roles']
        formal=json.loads((ROOT/'references/historical-producer-formal-2.json').read_text(encoding='utf-8'))['roles']
        changed=next(role for role in formal if formal[role]!=prior[role])
        row=next(x for x in receipt['tool_inputs'] if x['path'].endswith('/'+changed))
        row['sha256']=prior[changed];write(path,receipt)
        self.f.r['items'][0]['provenance']['precall_receipt']=self.f.ref('precall.json');self.f.save()
        self.assertIn('ASSET_PRECALL_LINK_REQUIRED',self.codes(self.check()))

    def unified_historical_receipt(self, producer=0):
        self.generated()
        path=self.f.root/'precall.json'
        receipt=json.loads(path.read_text(encoding='utf-8'))
        catalog=json.loads((ROOT/'references/historical-producers-unified.json').read_text(encoding='utf-8'))
        roles=catalog['producers'][producer]['roles']
        receipt['tool_inputs']=[{'path':'SYNTHETIC/old-skill/'+role,'sha256':sha} for role,sha in roles.items()]
        write(path,receipt)
        self.f.r['items'][0]['provenance']['precall_receipt']=self.f.ref('precall.json');self.f.save()
        return receipt

    def test_unified_historical_versions_preserve_intake_and_receipt(self):
        catalog=json.loads((ROOT/'references/historical-producers-unified.json').read_text(encoding='utf-8'))
        for index,producer in enumerate(catalog['producers']):
            with self.subTest(producer=producer['producer_version']):
                self.f=Fixture(self.root/('version-'+str(index)));self.f.media()
                receipt=self.unified_historical_receipt(index)
                before=(self.f.root/'precall.json').read_bytes()
                self.assertIn('workflow_intake',receipt['prepared_requirements']['REQ1']['production_context'])
                self.valid(self.check())
                self.assertEqual((self.f.root/'precall.json').read_bytes(),before)

    def test_unified_historical_unknown_incomplete_duplicate_or_mixed_blocks(self):
        receipt=self.unified_historical_receipt()
        catalog=json.loads((ROOT/'references/historical-producers-unified.json').read_text(encoding='utf-8'))
        first,second=(row['roles'] for row in catalog['producers'][:2])
        changed=next(role for role in first if first[role]!=second[role])
        for mutation in ('unknown','missing','extra','role','mixed'):
            value=copy.deepcopy(receipt);rows=value['tool_inputs']
            if mutation=='unknown':rows[0]['sha256']='0'*64
            elif mutation=='missing':rows.pop()
            elif mutation=='extra':rows.append(copy.deepcopy(rows[0]))
            elif mutation=='role':rows[0]['path']+='-unknown'
            else:next(row for row in rows if row['path'].endswith('/'+changed))['sha256']=second[changed]
            write(self.f.root/'precall.json',value)
            self.f.r['items'][0]['provenance']['precall_receipt']=self.f.ref('precall.json');self.f.save()
            with self.subTest(mutation=mutation):
                self.assertIn('ASSET_PRECALL_LINK_REQUIRED',self.codes(self.check()))

    def test_unified_historical_keeps_current_source_and_recorded_permission_checks(self):
        receipt=self.unified_historical_receipt()
        value=copy.deepcopy(receipt)
        value['prepared_requirements']['REQ1']['permissions']=[]
        write(self.f.root/'precall.json',value)
        self.f.r['items'][0]['provenance']['precall_receipt']=self.f.ref('precall.json');self.f.save()
        self.assertIn('ASSET_PRECALL_LINK_REQUIRED',self.codes(self.check()))
        write(self.f.root/'precall.json',receipt)
        self.f.r['items'][0]['provenance']['precall_receipt']=self.f.ref('precall.json')
        self.f.intake['authorization']['actions']=['asset_plan'];self.f.save_intake();self.f.save()
        self.assertIn('ASSET_PRECALL_LINK_REQUIRED',self.codes(self.check()))

    def test_unified_historical_new_role_is_required_and_mixing_blocks(self):
        catalog=json.loads((ROOT/'references/historical-producers-unified.json').read_text(encoding='utf-8'))
        receipt=self.unified_historical_receipt(len(catalog['producers'])-2)
        self.valid(self.check())
        for mutation in ('missing_new_role','mixed_old_digest'):
            value=copy.deepcopy(receipt)
            if mutation=='missing_new_role':
                value['tool_inputs']=[row for row in value['tool_inputs'] if not row['path'].endswith('/references/historical-producers-unified.json')]
            else:
                old=catalog['producers'][0]['roles']
                roles=catalog['producers'][-2]['roles']
                role=next(k for k in old if old[k]!=roles[k])
                next(row for row in value['tool_inputs'] if row['path'].endswith('/'+role))['sha256']=old[role]
            write(self.f.root/'precall.json',value)
            self.f.r['items'][0]['provenance']['precall_receipt']=self.f.ref('precall.json');self.f.save()
            with self.subTest(mutation=mutation):self.assertIn('ASSET_PRECALL_LINK_REQUIRED',self.codes(self.check()))

    def test_F01_positive_linked_generation_and_historical_permission(self):
        self.generated();self.f.p['permissions']=[];self.f.save()
        self.valid(self.check())

    def test_F01_negative_missing_receipt(self):
        self.generated();self.f.r['items'][0]['provenance'].pop('precall_receipt');self.f.save()
        self.assertIn('ASSET_PRECALL_LINK_REQUIRED',self.codes(self.check()))

    def test_F02_positive_locked_input_and_exact_prompt(self):
        self.generated(True);self.valid(self.check())

    def test_F02_negative_missing_actual_input_and_wrong_prompt(self):
        call=self.generated(True);call['prompt']='DIFFERENT SYNTHETIC PROMPT';call['actual_inputs']=[];self.f.save()
        self.assertIn('ASSET_PRECALL_LINK_REQUIRED',self.codes(self.check()))

    def test_F03_positive_real_same_entity_base(self):
        self.variant();self.valid(self.check('pre_generate',['REQ1']))

    def test_F03_negative_wrong_entity_failed_input_empty_edit(self):
        self.variant();f=self.f
        f.r['requirements'][0]['plan'].update(inputs=[{'resource_id':'MEDIA2','purpose':'Wrong entity fixture'}],identity_lock_resource_ids=['MEDIA2']);f.seal()
        self.assertIn('ASSET_IDENTITY_LOCK_ENTITY',self.codes(self.check('pre_generate',['REQ1'])))
        f.r['requirements'][0]['plan'].update(inputs=[{'resource_id':'MOTHER','purpose':'SYNTHETIC'}],identity_lock_resource_ids=['MOTHER'])
        f.r['items'][-1]['reviews']['technical']['status']='fail';f.seal()
        self.assertIn('ASSET_PLAN_INPUT_UNREVIEWED',self.codes(self.check('pre_generate',['REQ1'])))
        f.r['requirements'][1]['plan']['operation']='edit';f.seal()
        self.assertIn('ASSET_EDIT_BASE_REQUIRED',self.codes(self.check('pre_generate',['REQ2'])))

    def test_F04_positive_integrated_current_localization(self):
        self.f.p['settings']['design_profile']='neutral-spanish';self.f.r['requirements'][0]['disposition']='generate';self.f.seal()
        self.valid(self.check('pre_generate',['REQ1']));self.f.r['requirements'][0]['disposition']='reuse';self.f.save();self.valid(self.check())

    def test_F04_asset_localization_hook_has_no_text_profile_gate(self):
        from asset_release import validate_localization
        self.f.p['settings']['design_profile']='neutral-spanish'
        self.f.p['settings'].pop('localization_profile',None)
        self.assertEqual(validate_localization(self.f.p,self.f.r,self.f.pp,self.f.rp,{'REQ1'}),([],[],[]))
        self.f.p['settings']['localization_profile']={'path':'missing-profile.json','sha256':'0'*64}
        self.assertEqual(validate_localization(self.f.p,self.f.r,self.f.pp,self.f.rp,{'REQ1'}),([],[],[]))

    def test_F05_positive_new_external_report(self):
        path,_=self.profile();out=self.root/'new-report.json'
        r=subprocess.run([sys.executable,'-B',str(ROOT/'references/localization/scripts/check_localization.py'),'--profile',str(path),'--mode','production','--report',str(out)],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(r.returncode,0,r.stdout+r.stderr);self.assertEqual(json.loads(out.read_text(encoding='utf-8'))['status'],'PASS')

    def test_F05_negative_existing_input_and_disposable_package(self):
        path,_=self.profile();before=c.sha256_file(path)
        r=subprocess.run([sys.executable,'-B',str(ROOT/'references/localization/scripts/check_localization.py'),'--profile',str(path),'--mode','production','--report',str(path)],capture_output=True,text=True,encoding='utf-8')
        self.assertNotEqual(r.returncode,0);self.assertEqual(before,c.sha256_file(path))
        copied=self.root/'disposable-skill';shutil.copytree(ROOT,copied);entry=copied/'SKILL.md';before=c.sha256_file(entry)
        r=subprocess.run([sys.executable,'-B',str(copied/'references/localization/scripts/check_localization.py'),'--profile',str(path),'--mode','production','--report',str(entry)],capture_output=True,text=True,encoding='utf-8')
        self.assertNotEqual(r.returncode,0);self.assertEqual(before,c.sha256_file(entry))

    def test_F06_positive_expected_professional_tool_contract(self):
        report=adapter.check_assets(self.f.pp,'production',task_id='TASK1');self.valid(report)
        self.assertEqual(self.record(report)['tasks']['TASK1']['status'],'current')

    def test_F06_negative_arbitrary_tool_file(self):
        report=adapter.check_assets(self.f.pp,'production',task_id='TASK1');self.valid(report)
        report['tool_inputs']=[c.file_ref(self.f.root/'checks.txt')]
        with self.assertRaisesRegex(ValueError,'identity set'):self.record(report)

    def test_F06_full_tool_names_cannot_hide_adapter_failure(self):
        self.generated();self.f.r['items'][0]['provenance'].pop('precall_receipt');self.f.save()
        report=adapter.check_assets(self.f.pp,'production',task_id='TASK1')
        self.assertIn('ASSET_PRECALL_LINK_REQUIRED',self.codes(report))
        report.update(status='STRUCTURE_PASS',errors=[],verified_task_ids=['TASK1'],outputs=[c.file_ref(self.f.rp)])
        with self.assertRaisesRegex(ValueError,'Current professional adapter'):self.record(report)

    def test_F07_specification_cannot_override_requirement(self):
        self.f.r['requirements'][0]['plan']['target_spec']={'width':160,'height':90}
        self.f.r['items'][0]['target_spec']={'width':16,'height':9}
        self.f.save();self.assertIn('ASSET_MEDIA_TECHNICAL',self.codes(self.check()))

    @unittest.skipUnless(sys.platform=='win32','Native Windows decoder test')
    def test_F07_native_jpeg_decode(self):
        from media_check import inspect_image
        info=inspect_image(ROOT/'tests/fixtures/synthetic.jpg')
        self.assertTrue(info['decoded']);self.assertGreater(info['width'],0);self.assertEqual(info['format'],'JPEG')

    def test_F02_changed_operation_rejected(self):
        self.generated();self.f.r['items'][0]['provenance']['operation']='edit';self.f.save()
        self.assertIn('ASSET_PRECALL_LINK_REQUIRED',self.codes(self.check()))

    def test_F07_positive_decoded_png_and_docx(self):
        self.valid(self.check())
        path=self.f.root/'source.docx'
        from tests.test_hardening_24 import docx
        docx(path)
        self.f.p['sources'][0].update(self.f.ref('source.docx'));self.f.save();self.valid(self.check())

    def test_F07_negative_corrupt_pixels_dimension_and_docx(self):
        f=self.f;path=f.root/'fixture1.png';original=path.read_bytes();path.write_bytes(b'not a png')
        item=f.r['items'][0];item['file']=f.ref('fixture1.png')
        for rev in item['reviews'].values():rev['subject_sha256']=item['file']['sha256']
        f.save();self.assertIn('ASSET_MEDIA_TECHNICAL',self.codes(self.check()))
        path.write_bytes(original);item['file']=f.ref('fixture1.png')
        for rev in item['reviews'].values():rev['subject_sha256']=item['file']['sha256']
        f.r['requirements'][0]['plan']['target_spec']={'width':160,'height':90};f.save()
        self.assertIn('ASSET_MEDIA_TECHNICAL',self.codes(self.check()))
        bad=f.root/'bad.docx';bad.write_bytes(b'SYNTHETIC not a ZIP');f.p['sources'][0].update(f.ref('bad.docx'));f.save()
        self.assertIn('SOURCE_DOCUMENT_INVALID',self.codes(self.check()))

    def test_F08_positive_bound_semantic_record(self):
        path,_=self.profile();self.valid(L.check(path,mode='production'))

    def test_F08_negative_pending_and_changed_subject(self):
        path,profile=self.profile();profile['semantic_review']={'status':'pending','evidence':[]};write(path,profile)
        self.assertIn('SEMANTIC_REVIEW_REQUIRED',self.codes(L.check(path,mode='production')))
        path,profile=self.profile();profile['setting']['period']='CHANGED';write(path,profile)
        self.assertIn('SEMANTIC_REVIEW_REQUIRED',self.codes(L.check(path,mode='production')))

    def review_policy(self,reviewers):
        self.f.r['requirements'][0]['disposition']='generate'
        self.f.p['settings']['review_policy']={'mode':'two_reviewers','minimum_agreement':0.9};self.f.seal()
        plan=self.f.r['requirements'][0]['plan'];plan['discussion']={'status':'pass','reviewers':reviewers,'plan_sha256':plan['first_review']['plan_sha256'],'agreed_ratio':0.95,'evidence':self.f.ref('checks.txt')};self.f.save()

    def test_F09_positive_two_nonempty_reviewers(self):
        self.review_policy(['SYNTHETIC A','SYNTHETIC B']);self.valid(self.check('pre_generate',['REQ1']))

    def test_F09_negative_blank_duplicate_policy_and_evidence(self):
        self.review_policy(['',' ']);self.assertIn('ASSET_INDEPENDENT_REVIEW_PENDING',self.codes(self.check('pre_generate',['REQ1'])))
        self.f.p['settings']['review_policy']={'mode':'two_reviewer'};self.f.seal();self.assertIn('ASSET_REVIEW_POLICY_INVALID',self.codes(self.check()))
        self.f.p['settings']['review_policy']={'mode':'best_available'}
        item=self.f.r['items'][0];item['reviews']['visual']['reviewer']='  ';(self.f.root/'empty.txt').write_bytes(b'');item['reviews']['visual']['evidence']=self.f.ref('empty.txt');self.f.save()
        self.assertIn('REVIEW_EVIDENCE_INVALID',self.codes(self.check()))

    def research(self,duplicate=False):
        f=self.f;f.p['settings']['design_profile']='neutral-spanish';req=f.r['requirements'][0];req.update(kind='character',role_scope='major',identity_mode='new',disposition='generate')
        f.r['items'][0]['kind']='character';plan=req['plan'];plan.update(layout='single_row_four',research_profile='new_major_character',wardrobe_ids=['day'])
        for n,typ in [(1,'short_drama_role'),(2,'regional_person')]:
            f.png('ref'+str(n)+'.png',n)
            plan['research_references'].append({'id':'R'+str(n),'file':f.ref('ref1.png' if duplicate else 'ref'+str(n)+'.png'),'selected':True,'observed':True,
                'observation':'SYNTHETIC','source_page':'synthetic://fixture','purpose':'SYNTHETIC','use':'SYNTHETIC','exclude':'SYNTHETIC','design_change':'SYNTHETIC',
                'person_id':'SYNTHETIC'+str(n),'source_types':[typ],'uses':['face','body','clothing'],'wardrobe_id':'day','identity_or_popularity_basis':'SYNTHETIC'})
        f.seal()

    def test_F10_positive_distinct_images_one_image_many_uses(self):
        self.research();self.valid(self.check('pre_generate',['REQ1']))

    def test_F10_reused_reference_bytes_do_not_create_a_numeric_quota(self):
        self.research(True);self.valid(self.check('pre_generate',['REQ1']))

    def test_F11_positive_independent_task_continues(self):
        self.f.r['requirements'][1]['disposition']='pending';self.f.save()
        self.valid(adapter.check_assets(self.f.pp,'production',task_id='TASK1'))

    def test_F11_negative_selected_real_dependency_pending(self):
        self.f.r['requirements'][0]['disposition']='pending';self.f.b['tasks'][1]['depends_on']=['TASK1'];self.f.save()
        self.assertIn('ASSET_REQUIREMENT_PENDING',self.codes(adapter.check_assets(self.f.pp,'production',task_id='TASK2')))

    def test_F12_positive_neutral_and_source_quote(self):
        for text,role in [('Generate the voice in neutral Spanish for Spain and Latin America.','prompt'),('Generate Spain-only voice.','source'),('Idioma: español internacional para España y Latinoamérica.','prompt')]:
            self.assertEqual(L.document_findings(text,role)[0],[])

    def test_F12_negative_explicit_English_and_Spanish_exclusion(self):
        for text in ['Generate the voice in Castilian Spanish with a Spain-only accent. Do not use Latin American accents.',
                     'Idioma de generación: español de España exclusivamente, sin acento latinoamericano.',
                     'Generate a voice in Castilian Spanish exclusively.',
                     'Use Spanish from Spain only for the voice.']:
            self.assertTrue(L.document_findings(text)[0],text)

    def test_F13_positive_exact_integer_schema(self):self.valid(self.check())

    def test_F13_negative_boolean_schema(self):
        self.f.r['asset_intake']['schema_version']=True;self.f.save();self.assertIn('ASSET_INTAKE_SCHEMA',self.codes(self.check()))

    def test_F14_positive_root_discovery_contains_all_suites(self):
        suite=unittest.TestLoader().discover(str(ROOT),top_level_dir=str(ROOT))
        self.assertGreaterEqual(suite.countTestCases(),100)

    def test_F14_negative_empty_or_incomplete_suite_cannot_pass(self):
        self.assertFalse(discovery_complete(0,''));self.assertFalse(discovery_complete(150,'tests.test_asset_intake'))

    def test_F15_positive_negated_old_targets_are_allowed(self):
        for neg in ['不要','不得使用','不使用','不再采用','禁止采用','不要模仿']:
            self.assertEqual(L.document_findings('声音：国际化西班牙语，'+neg+'西班牙本土西语。')[0],[],neg)

    def test_F15_negative_real_old_target_still_blocked(self):
        self.assertTrue(L.document_findings('声音：西班牙本土西语，不带拉美口音。')[0])


if __name__=='__main__':unittest.main()
