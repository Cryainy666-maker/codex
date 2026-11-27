"""N01-N07 paired regression; every media/review/call is SYNTHETIC."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.test_asset_intake import Fixture
import asset_flow as af
import asset_plan as ap
import asset_release as ar
import flow_core as core
from media_check import target_spec

ROOT=Path(__file__).resolve().parents[1]
L=ar.localization_module()

class ClosureTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='SYNTHETIC-closure-')
        self.root=Path(self.tmp.name);self.f=Fixture(self.root/'task');self.f.media()
    def tearDown(self):self.tmp.cleanup()
    def valid(self,r):self.assertEqual(r.get('errors'),[],r.get('errors'))
    def blocked(self,r,code=None):
        self.assertTrue(r.get('errors'),r)
        if code:self.assertIn(code,{e['code'] for e in r['errors']})
    def deliver(self):return ap.check(self.f.pp,'deliver')
    def joint(self):
        f=self.f;f.p['settings'].pop('workflow_focus',None);f.b['segments_frozen']=True
        f.b['segments']=[dict(id='SEG',episode='01',source_ids=['script'],resource_ids=[])]
        f.b['tasks'].append(dict(id='PROMPT',kind='prompt',stage='prompt_inputs',source_ids=['script'],resource_ids=[],depends_on=[],outputs=[],episode='01',segment_id='SEG'))
        f.save()
    def generated(self,rid='REQ1'):
        f=self.f;next(x for x in f.r['requirements'] if x['id']==rid)['disposition']='generate';f.seal();r=ap.check(f.pp,'pre_generate',[rid]);self.valid(r)
        name=rid+'_precall.json';p=f.root/name;p.write_text(json.dumps(r,ensure_ascii=False),encoding='utf-8')
        req=next(x for x in f.r['requirements'] if x['id']==rid);item=next(x for x in f.r['items'] if x['id'] in req['resource_ids'])
        plan=req['plan'];inputs=ar.planned_inputs(plan,f.r)
        rows=[dict(id=k,file=v,purpose='SYNTHETIC actual input') for k,v in inputs.items()]
        item['provenance']=dict(schema_version=1,operation=plan['operation'],precall_receipt=f.ref(name),resource_inputs=rows,
            calls=[dict(trace_id='SYNTHETIC',tool=plan['tool'],prompt=plan['prompt'],actual_inputs=rows,requirement_id=rid,step_id='main',plan_sha256=r['prepared_requirements'][rid]['plan_sha256'],native_call_id=None,native_call_id_reason='SYNTHETIC only; no service')])
        f.save();return r
    def cli(self,*args):
        r=subprocess.run([sys.executable,'-B',str(ROOT/'scripts/asset_flow.py'),*args,'--project',str(self.f.pp)],capture_output=True,text=True,encoding='utf-8')
        return r,json.loads(r.stdout)
    def test_N01_joint_indexed_import_positive(self):
        self.joint();self.valid(self.deliver())
    def test_N01_joint_generated_receipt_positive(self):
        self.joint();self.generated();self.valid(self.deliver())
    def test_N01_joint_missing_receipt_negative(self):
        self.joint();self.generated();self.f.r['items'][0]['provenance'].pop('precall_receipt');self.f.save()
        self.blocked(self.deliver(),'ASSET_PRECALL_LINK_REQUIRED')
    def test_N01_joint_missing_intake_negative(self):
        self.joint();self.f.r.pop('requirements');self.f.r.pop('asset_intake');self.f.save();self.blocked(self.deliver())
    def test_N01_joint_fingerprint_tracks_requirement(self):
        self.joint();a=core.task_fingerprint(self.f.pp,'TASK1');self.f.r['requirements'][0]['reason']='SYNTHETIC changed requirement';self.f.save()
        self.assertNotEqual(a,core.task_fingerprint(self.f.pp,'TASK1'))
    def extra(self):
        f=self.f;x=copy.deepcopy(f.r['items'][0]);f.png('extra.png',3)
        x.update(id='EXTRA',entity_id='EXTRA_ENTITY',code='SYNTHETIC_EXTRA',file=f.ref('extra.png'))
        for r in x['reviews'].values():r['subject_sha256']=x['file']['sha256']
        f.r['items'].append(x);f.b['tasks'][0]['resource_ids'].append('EXTRA');return x
    def test_N02_unowned_import_negative(self):
        self.extra();self.f.save();self.blocked(self.deliver(),'ASSET_TASK_RESOURCE_UNOWNED')
    def test_N02_unowned_generated_corrupt_negative(self):
        x=self.extra();(self.f.root/'extra.png').write_bytes(b'SYNTHETIC corrupt PNG');x['file']=self.f.ref('extra.png')
        for r in x['reviews'].values():r['subject_sha256']=x['file']['sha256']
        x['provenance']=dict(schema_version=1,operation='generate',calls=[]);self.f.save()
        self.blocked(self.deliver(),'ASSET_GENERATED_RESOURCE_UNOWNED')
    def test_N02_explicit_import_input_positive(self):
        x=self.extra();self.f.r['requirements'][0]['plan']['inputs']=[dict(resource_id=x['id'],purpose='SYNTHETIC actual planned input')]
        self.f.seal();self.generated();self.valid(self.deliver())
    def test_N02_corrupt_explicit_input_negative(self):
        x=self.extra();self.f.r['requirements'][0]['plan']['inputs']=[dict(resource_id=x['id'],purpose='SYNTHETIC input')]
        (self.f.root/'extra.png').write_bytes(b'SYNTHETIC invalid input');x['file']=self.f.ref('extra.png')
        for r in x['reviews'].values():r['subject_sha256']=x['file']['sha256']
        self.f.seal();self.blocked(self.deliver(),'ASSET_MEDIA_TECHNICAL')
    def test_N02_unused_history_positive(self):
        x=self.extra();self.f.b['tasks'][0]['resource_ids'].remove('EXTRA');x['selection']='rejected';self.f.save();self.valid(self.deliver())
    def test_N02_hidden_generated_input_negative(self):
        x=self.extra();self.f.b['tasks'][0]['resource_ids'].remove('EXTRA');x['provenance']=dict(schema_version=1,operation='generate',calls=[])
        self.f.r['requirements'][0]['disposition']='generate';self.f.r['requirements'][0]['plan']['inputs']=[dict(resource_id=x['id'],purpose='SYNTHETIC hidden actual input')];self.f.seal()
        self.blocked(ap.check(self.f.pp,'pre_generate',['REQ1']),'ASSET_GENERATED_RESOURCE_UNOWNED')
        self.blocked(self.deliver(),'ASSET_GENERATED_RESOURCE_UNOWNED')
    def test_N02_generated_input_actual_dependency_positive(self):
        self.generated('REQ2');self.f.r['requirements'][0]['plan']['inputs']=[dict(resource_id='MEDIA2',purpose='SYNTHETIC generated actual input')]
        self.f.b['tasks'][0]['depends_on']=['TASK2'];self.f.save();self.generated()
        self.valid(self.deliver());self.valid(af.check_assets(self.f.pp,'production',task_id='TASK1'))
    def test_N02_missing_generated_input_dependency_negative(self):
        self.generated('REQ2');self.f.r['requirements'][0]['plan']['inputs']=[dict(resource_id='MEDIA2',purpose='SYNTHETIC generated actual input')]
        self.f.b['tasks'][0]['depends_on']=['TASK2'];self.f.save();self.generated()
        self.f.b['tasks'][0]['depends_on']=[];self.f.save()
        self.blocked(ap.check(self.f.pp,'pre_generate',['REQ1']),'ASSET_INPUT_DEPENDENCY_REQUIRED')
        self.blocked(af.check_assets(self.f.pp,'production',task_id='TASK1'),'ASSET_GENERATED_RESOURCE_UNOWNED')
    def test_N03_local_check_positive_full_pending_negative(self):
        self.f.r['requirements'][1]['disposition']='pending';self.f.save()
        self.valid(af.check_assets(self.f.pp,'production',task_id='TASK1'));self.blocked(self.deliver())
    def test_N03_selected_export_pending_negative(self):
        self.f.r['requirements'][1]['disposition']='pending';self.f.save();out=self.root/'handoff.json'
        p,r=self.cli('export-handoff','--mode','production','--task-id','TASK1','--out',str(out))
        self.assertNotEqual(p.returncode,0);self.blocked(r);self.assertFalse(out.exists())
    def test_N03_selected_export_full_valid_positive(self):
        out=self.root/'handoff.json';p,r=self.cli('export-handoff','--mode','production','--task-id','TASK1','--out',str(out))
        self.assertEqual(p.returncode,0,p.stdout);self.valid(r)
        handoff=json.loads(out.read_text(encoding='utf-8'));manifest=json.loads((ROOT/'bundle-manifest.json').read_text(encoding='utf-8'))
        self.assertEqual(len(handoff['resources']['requirements']),2)
        self.assertEqual(handoff['producer'],{'skill':manifest['package_name'],'version':manifest['version'],'interface':'drama-flow/1'})
        self.assertEqual(handoff['report']['adapter_sha256'],core.sha256_file(ROOT/'scripts/asset_flow.py'))
    def test_historical_08_exact_producers_and_mixed_or_missing_rejected(self):
        from guards import verify_historical_producer
        catalog=json.loads((ROOT/'references/historical-producers-unified.json').read_text(encoding='utf-8'))
        groups={p['producer_version']:p['roles'] for p in catalog['producers']}
        manifests={'formal-novel-direct.8':'a94beb0508213c723ee61886bcda29ebf75f577c3a1fb7f6a50af3f7441e2163',
                   'portable-1.1.9':'90c0beaa11449645aa2d990f56419a8ed2d5e1bce1189f762449a0e3f56cfb55'}
        for version,expected in manifests.items():
            roles=groups[version];self.assertEqual((len(roles),roles['bundle-manifest.json']),(39,expected))
            rows=[{'path':'SYNTHETIC/old/'+role,'sha256':sha} for role,sha in roles.items()]
            self.assertEqual(verify_historical_producer(rows,unified=True),version)
            for mutation in ('missing','mixed','unknown','duplicate'):
                changed=copy.deepcopy(rows)
                if mutation=='missing':changed.pop()
                elif mutation=='duplicate':changed[-1]=copy.deepcopy(changed[0])
                elif mutation=='unknown':changed[0]['sha256']='0'*64
                else:
                    role=next(k for k in roles if k!='bundle-manifest.json' and groups['formal-novel-direct.7'][k]!=roles[k])
                    next(row for row in changed if row['path'].endswith('/'+role))['sha256']=groups['formal-novel-direct.7'][role]
                with self.subTest(version=version,mutation=mutation),self.assertRaises(ValueError):verify_historical_producer(changed,unified=True)
    def test_N03_core_export_asset_guard_negative(self):
        self.generated();self.f.r['items'][0]['provenance'].pop('precall_receipt');self.f.save();out=self.root/'core.json'
        self.blocked(core.export_handoff(self.f.pp,out,'production'),'ASSET_PRECALL_LINK_REQUIRED');self.assertFalse(out.exists())
    def test_N04_matching_targets_positive(self):
        self.f.r['requirements'][0]['plan'].update(target_specification='16x9 PNG; 32:18',target_spec=dict(width=16,height=9,aspect_ratio=[16,9],format='PNG'))
        self.f.seal();self.valid(self.deliver());self.f.r['requirements'][0]['disposition']='generate';self.f.seal();self.valid(ap.check(self.f.pp,'pre_generate',['REQ1']))
    def test_N04_pixel_conflict_negative(self):
        self.f.r['requirements'][0]['plan'].update(target_specification='3200x1800 PNG; 16:9',target_spec=dict(width=16,height=9))
        self.f.seal();self.blocked(self.deliver(),'ASSET_MEDIA_TECHNICAL');self.blocked(ap.check(self.f.pp,'pre_generate',['REQ1']),'ASSET_PLAN_CONTRACT')
    def test_N04_ratio_conflict_negative(self):
        with self.assertRaises(ValueError):target_spec(dict(target_specification='4:3',target_spec=dict(aspect_ratio=[16,9])))
    def test_N04_repeated_text_conflict_negative(self):
        with self.assertRaises(ValueError):target_spec(dict(target_specification='160x90 / 320x180'))
    def test_N04_format_conflict_negative(self):
        with self.assertRaises(ValueError):target_spec(dict(target_specification='PNG',target_spec=dict(format='JPEG')))
    def test_N04_text_only_positive(self):
        self.assertEqual(target_spec(dict(target_specification='160×90 PNG; 32:18'))['aspect_ratio'],[16,9])
    def test_N05_general_without_localization_positive(self):
        self.generated();self.valid(self.deliver())
    def test_N05_current_localized_generation_positive(self):
        self.f.p['settings']['design_profile']='neutral-spanish';self.generated();self.valid(self.deliver())
    def test_N05_profile_downgrade_negative(self):
        self.f.p['settings']['design_profile']='neutral-spanish';r=self.generated();old=r['prepared_requirements']['REQ1']['plan_sha256']
        self.f.p['settings']['design_profile']='general';self.f.p['settings'].pop('localization_profile');self.f.save()
        new=ap.plan_fingerprint(self.f.p,self.f.r,self.f.r['requirements'][0],self.f.pp,self.f.rp)
        self.assertNotEqual(old,new);self.blocked(self.deliver(),'ASSET_PRECALL_LINK_REQUIRED')
    def test_N05_optional_text_config_change_does_not_stale_assets(self):
        self.f.p['settings']['design_profile']='neutral-spanish';self.generated();lp=self.f.root/'localization.json'
        data=json.loads(lp.read_text(encoding='utf-8'));data['setting']['period']='SYNTHETIC changed';lp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8')
        self.f.p['settings']['localization_profile']=self.f.ref('localization.json');self.f.save();self.valid(self.deliver())
    def test_N05_review_bookkeeping_no_false_stale_positive(self):
        self.f.p['settings']['design_profile']='neutral-spanish';self.generated();lp=self.f.root/'localization.json'
        data=json.loads(lp.read_text(encoding='utf-8'));data['semantic_review']['entries'].append(dict(status='pending',subject_sha256='unrelated SYNTHETIC'))
        lp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8');self.f.p['settings']['localization_profile']=self.f.ref('localization.json');self.f.save();self.valid(self.deliver())
    def test_N06_explicit_regional_only_negative(self):
        for text in ['Use only Castilian Spanish.','Write exclusively in European Spanish.','Generate the voice only in Latin American Spanish. Exclude Spanish from Spain.','生成语言只用拉美西语，不面向西班牙读者。','Idioma de generación: solo español latinoamericano.','Usa solamente el español de España.']:
            with self.subTest(text=text):self.assertTrue(L.document_findings(text)[0],text)
    def test_N06_asset_has_no_text_gate(self):
        self.f.r['requirements'][0]['disposition']='generate'
        self.f.p['settings']['design_profile']='neutral-spanish';self.f.r['requirements'][0]['plan']['prompt']='Use only Castilian Spanish.';self.f.seal()
        self.valid(ap.check(self.f.pp,'pre_generate',['REQ1']))
    def test_N06_neutral_and_labels_positive(self):
        for text in ['Generate a neutral Spanish voice for Spain and Latin America.','Idioma: español internacional para España y Latinoamérica.','资料标签：西班牙本土西语；故事地点马德里。','The setting is Madrid, Spain.']:
            with self.subTest(text=text):self.assertEqual(L.document_findings(text)[0],[],text)
    def test_N07_negated_quoted_and_markup_positive(self):
        for text in ['语言：不要使用“西班牙本土西语”。','语言：禁止采用「西班牙本土西语」。','语言：不要使用**西班牙本土西语**。','声音：不要只采用西班牙本土西语，采用国际化西语。','Do not only use Castilian Spanish. Use neutral Spanish.','No uses solamente el español de España.']:
            with self.subTest(text=text):self.assertEqual(L.document_findings(text)[0],[],text)
    def test_N07_historical_quote_positive(self):
        for text in ['历史引述：“Generate Spain-only voice.”；当前采用国际化西语。','旧提示词曾经写道“声音：西班牙本土西语”；本次采用国际化西语。','The previous target was "Use only Castilian Spanish."; now use neutral Spanish.']:
            with self.subTest(text=text):self.assertEqual(L.document_findings(text)[0],[],text)
    def test_N07_active_quote_negative(self):
        for text in ['Use only "Castilian Spanish".','语言：只用“拉美西语”。','旧口径：“声音：西班牙本土西语”；当前只用拉美西语。']:
            with self.subTest(text=text):self.assertTrue(L.document_findings(text)[0],text)
    def test_N07_main_gate_positive(self):
        self.f.p['settings']['design_profile']='neutral-spanish';self.f.r['requirements'][0]['disposition']='generate';self.f.r['requirements'][0]['plan']['prompt']='语言：不要使用“西班牙本土西语”，当前采用国际化西语。';self.f.seal()
        self.valid(ap.check(self.f.pp,'pre_generate',['REQ1']))
    def test_N07_direct_scanner_keeps_history_cases_without_asset_gate(self):
        self.f.r['requirements'][0]['disposition']='generate'
        for text in ['历史引述：“Use only Castilian Spanish” 当前要求：Use only Latin American Spanish','旧目标：Use only Castilian Spanish 当前要求：Use only Latin American Spanish','历史引述：“Use only Castilian Spanish” Use only Latin American Spanish']:
            with self.subTest(text=text):self.assertTrue(L.document_findings(text)[0],text)
        self.f.p['settings']['design_profile']='neutral-spanish';self.f.r['requirements'][0]['plan']['prompt']='历史引述：“Use only Castilian Spanish” 当前要求：Use only Latin American Spanish';self.f.seal()
        self.valid(ap.check(self.f.pp,'pre_generate',['REQ1']))
    def test_N07_chinese_negation_decoration_positive(self):
        for text in ['不要**只用西班牙本土口音**。','不要“只用西班牙本土口音”。','不要 只用 西班牙本土口音。']:
            with self.subTest(text=text):self.assertEqual(L.document_findings(text)[0],[],text)
        self.f.p['settings']['design_profile']='neutral-spanish';self.f.r['requirements'][0]['disposition']='generate';self.f.r['requirements'][0]['plan']['prompt']='不要**只用西班牙本土口音**。';self.f.seal()
        self.valid(ap.check(self.f.pp,'pre_generate',['REQ1']))
    def test_N06_region_alone_negative(self):
        for text in ['Use Spanish for Spain alone.','Use Spanish for Latin America alone.']:
            with self.subTest(text=text):self.assertTrue(L.document_findings(text)[0],text)
    def test_N06_audience_pair_positive(self):
        self.assertEqual(L.document_findings('Use Spanish for Spain and Latin America.')[0],[])
    def test_N06_audience_only_variants_negative(self):
        for text in ['只面向西班牙读者生成西语。','Usa español solo para España.','Generate Spanish exclusively for Latin American readers.']:
            with self.subTest(text=text):self.assertTrue(L.document_findings(text)[0],text)
    def test_N07_more_negated_exclusives_positive(self):
        for text in ['No uses exclusivamente español de España.','No usar únicamente español latinoamericano.','Do not generate solely Latin American Spanish.']:
            with self.subTest(text=text):self.assertEqual(L.document_findings(text)[0],[],text)
    def test_N07_material_comparison_positive(self):
        self.assertEqual(L.document_findings('Compare Castilian Spanish and Latin American Spanish only as historical language references.')[0],[])
    def test_N04_explicit_pixel_words_negative(self):
        for text in ['320px × 180px PNG 16:9','320 by 180 pixels, PNG, aspect ratio 16 to 9','宽320像素，高180像素，PNG，16:9']:
            with self.subTest(text=text):
                with self.assertRaises(ValueError):target_spec(dict(target_specification=text,target_spec=dict(width=160,height=90)))
    def test_N04_explicit_pixel_words_positive(self):
        for text in ['160px × 90px PNG 16:9','160 by 90 pixels, PNG, aspect ratio 16 to 9','宽160像素，高90像素，PNG，16:9']:
            with self.subTest(text=text):self.assertEqual(target_spec(dict(target_specification=text))['width'],160)
    def test_F02_operation_downgrade_negative(self):
        self.generated()
        for operation in ('import','plan','review'):
            with self.subTest(operation=operation):
                self.f.r['items'][0]['provenance']=dict(schema_version=1,operation=operation,source_index=self.f.ref('index.txt'));self.f.save()
                self.blocked(self.deliver(),'ASSET_OPERATION_INTENT_MISMATCH')
    def test_F02_truthful_reuse_import_positive(self):
        self.assertEqual(self.f.r['requirements'][0]['disposition'],'reuse');self.valid(self.deliver())
    def professional(self):
        r=af.check_assets(self.f.pp,'production',task_id='TASK1');self.valid(r)
        path=self.root/'professional.json';path.write_text(json.dumps(r,ensure_ascii=False),encoding='utf-8')
        return core.file_ref(path)
    def test_F05_state_must_not_replace_inputs_negative(self):
        self.f.p['records']={};self.f.r['records']={};self.f.b['records']={};self.f.save();ref=self.professional()
        for path in (self.f.pp,self.f.rp,self.f.bp):
            with self.subTest(path=path):
                before=path.read_bytes()
                with self.assertRaises(ValueError):core.record_result(self.f.pp,path,'TASK1',ref)
                self.assertEqual(path.read_bytes(),before)
    def test_F05_existing_nonledger_negative(self):
        ref=self.professional();path=self.root/'ordinary.json';path.write_text('{}',encoding='utf-8')
        with self.assertRaises(ValueError):core.record_result(self.f.pp,path,'TASK1',ref)
        self.assertEqual(path.read_text(encoding='utf-8'),'{}')
    def test_F05_state_input_hardlink_alias_negative(self):
        ref=self.professional();alias=self.root/'input_alias.json';os.link(self.f.pp,alias);before=self.f.pp.read_bytes()
        with self.assertRaises(ValueError):core.record_result(self.f.pp,alias,'TASK1',ref)
        self.assertEqual(self.f.pp.read_bytes(),before)
    def test_F05_state_ledger_create_update_positive(self):
        ref=self.professional();path=self.root/'state.json'
        for _ in range(2):self.assertEqual(core.record_result(self.f.pp,path,'TASK1',ref)['tasks']['TASK1']['status'],'current')
        self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['state_kind'],'drama-flow-state')
    def test_N06_scanner_still_rejects_audience_while_assets_are_independent(self):
        text='La audiencia objetivo es exclusivamente latinoamericana.'
        self.assertTrue(L.document_findings(text)[0]);self.f.p['settings']['design_profile']='neutral-spanish'
        self.f.r['requirements'][0]['disposition']='generate';self.f.r['requirements'][0]['plan']['prompt']=text;self.f.seal()
        self.valid(ap.check(self.f.pp,'pre_generate',['REQ1']))
    def test_N07_rejected_quotation_positive_and_active_tail_negative(self):
        text='We reject “Use only Castilian Spanish”. Use international Spanish.'
        self.assertEqual(L.document_findings(text)[0],[])
        self.assertTrue(L.document_findings('We reject “Use only Castilian Spanish”. Use only Latin American Spanish.')[0])
        self.assertTrue(L.document_findings('We do not reject “Use only Castilian Spanish”.')[0])
        self.f.p['settings']['design_profile']='neutral-spanish';self.f.r['requirements'][0]['disposition']='generate';self.f.r['requirements'][0]['plan']['prompt']=text;self.f.seal()
        self.valid(ap.check(self.f.pp,'pre_generate',['REQ1']))

if __name__=='__main__':unittest.main()
