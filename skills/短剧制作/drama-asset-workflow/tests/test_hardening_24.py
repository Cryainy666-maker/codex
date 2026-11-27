"""A01-A04/A07 regression; all documents, media and declarations are SYNTHETIC."""
import copy
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
import zipfile
import zlib

from tests.test_asset_intake import Fixture
import asset_plan as ap
import asset_flow as af
import flow_core as core
from media_check import target_spec, validate_document, inspect_image

ROOT=Path(__file__).resolve().parents[1]
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'

def docx(path, document=None, *, namespace=W, target='word/document.xml', content=True, relationship=True):
    if document is None:
        document=f'<w:document xmlns:w="{namespace}"><w:body><w:p><w:r><w:t>SYNTHETIC source text.</w:t></w:r></w:p></w:body></w:document>'
    types='<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/'+target+'" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
    rels='<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="'+target+'"/></Relationships>'
    with zipfile.ZipFile(path,'w') as z:
        if content:z.writestr('[Content_Types].xml',types)
        if relationship:z.writestr('_rels/.rels',rels)
        z.writestr(target,document)
    return path

class Hardening24(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='SYNTHETIC-hardening24-')
        self.root=Path(self.tmp.name)
        self.f=Fixture(self.root/'task');self.f.media()
    def tearDown(self):self.tmp.cleanup()
    def valid(self,r):self.assertEqual(r.get('errors'),[],r.get('errors'))
    def spec(self,text,structured=None):
        return target_spec(dict(target_specification=text,target_spec=structured or dict(width=320,height=180,format='PNG')))
    def test_A01_equivalent_complete_and_named_axes(self):
        for text in ('320x180 PNG','320px × 180px PNG','320 by 180 pixels PNG','宽320像素/高180像素 PNG',
                     'width=320px; height=180px PNG','高180像素，宽320像素 PNG',
                     '320x180 PNG; width 320 pixels; height 180 pixels'):
            with self.subTest(text=text):
                r=self.spec(text);self.assertEqual((r['width'],r['height']),(320,180))
    def test_A01_partial_width_conflict(self):
        with self.assertRaises(ValueError):self.spec('320x180 PNG; width 640 pixels')
    def test_A01_partial_height_conflict(self):
        with self.assertRaises(ValueError):self.spec('320x180 PNG; height 360 pixels')
    def test_A01_suffix_axes_legal_and_conflicting(self):
        self.assertEqual(self.spec('320px width, 180px height; PNG')['width'],320)
        with self.assertRaises(ValueError):self.spec('640px width, 360px height; PNG')
    def test_A01_axis_orientation_does_not_cross_bind_adjacent_values(self):
        for text in ('width 320px height 180px PNG','320px width 180px height PNG','宽320像素 高180像素 PNG'):
            with self.subTest(text=text):self.assertEqual(self.spec(text)['height'],180)
        for text in ('width 320px height 360px PNG','320px width 360px height PNG','宽320像素 高360像素 PNG'):
            with self.subTest(text=text),self.assertRaises(ValueError):self.spec(text)
    def test_A01_spanish_pixels_legal_and_conflicting(self):
        self.assertEqual(self.spec('Resolución final: 320 por 180 píxeles; PNG')['width'],320)
        with self.assertRaises(ValueError):self.spec('Resolución final: 640 por 360 píxeles; PNG')
        self.assertEqual(self.spec('ancho 320 píxeles, alto 180 píxeles; PNG')['height'],180)
    def test_A01_attached_unparsed_unit_cannot_be_ignored(self):
        with self.assertRaises(ValueError):self.spec('320x180 PNG; 640px wide')
    def test_N02_full_delivery_rechecks_dependency_after_child_receipt(self):
        from tests.test_closure import ClosureTests
        ClosureTests.generated(self,'REQ2')
        self.f.r['requirements'][0]['plan']['inputs']=[dict(resource_id='MEDIA2',purpose='SYNTHETIC generated input')]
        self.f.b['tasks'][0]['depends_on']=['TASK2'];self.f.save()
        ClosureTests.generated(self,'REQ1')
        self.valid(ap.check(self.f.pp,'deliver'));self.valid(af.check_assets(self.f.pp,'production'))
        self.f.b['tasks'][0]['depends_on']=[];self.f.save()
        for result in (ap.check(self.f.pp,'deliver'),af.check_assets(self.f.pp,'production')):
            self.assertIn('ASSET_INPUT_DEPENDENCY_REQUIRED',{e['code'] for e in result['errors']})
        out=self.root/'forbidden.json'
        self.assertTrue(core.export_handoff(self.f.pp,out,'production')['errors']);self.assertFalse(out.exists())
    def test_A01_named_duplicate_conflict(self):
        for text in ('宽320像素/高180像素; 宽640像素','width=320,height=180,width=640',
                     '320x180 PNG; width 640px; height 360px'):
            with self.subTest(text=text),self.assertRaises(ValueError):self.spec(text)
    def test_A01_single_axis_checked_against_structured_target(self):
        self.assertEqual(self.spec('PNG; width 320 pixels')['width'],320)
        with self.assertRaises(ValueError):self.spec('PNG; width 640 pixels')
        with self.assertRaises(ValueError):target_spec(dict(target_specification='PNG width 320 pixels'))
    def test_A01_unparsed_pixel_tail_cannot_hide_behind_valid_pair(self):
        for text in ('320x180 PNG; width 640.5 pixels','320x180 PNG; height: many pixels',
                     '320x180 PNG; 640 pixels wide','320x180 PNG; 宽约640像素',
                     '320x180 PNG; width 6e2','-320x180 PNG','3.2e2x180 PNG',
                     '320.5x180 PNG','PNG aspect ratio -16:9'):
            with self.subTest(text=text),self.assertRaises(ValueError):self.spec(text)
    def test_A01_main_gate_conflict_negative_and_slash_positive(self):
        req=self.f.r['requirements'][0];req['disposition']='generate'
        req['plan'].update(target_specification='16x9 PNG; width 32 pixels',target_spec=dict(width=16,height=9,format='PNG'))
        self.f.seal();self.assertTrue(ap.check(self.f.pp,'pre_generate',['REQ1'])['errors'])
        req['plan']['target_specification']='宽16像素/高9像素 PNG';self.f.seal()
        self.valid(ap.check(self.f.pp,'pre_generate',['REQ1']))
    def localized_record(self,audio=False):
        f=self.f;f.p['settings']['design_profile']='neutral-spanish';f.seal()
        evidence=f.write('semantic-only.txt','SYNTHETIC independent semantic evidence v1')
        lp=f.root/'localization.json';profile=json.loads(lp.read_text(encoding='utf-8'))
        for entry in profile['semantic_review']['entries']:entry['evidence']=[f.ref(evidence.name)]
        if audio:
            from asset_release import localization_module,localization_documents
            with wave.open(str(f.root/'synthetic.wav'),'wb') as w:
                w.setnchannels(1);w.setsampwidth(2);w.setframerate(8000);w.writeframes(b'\0\0'*16)
            profile['audio_references']=[dict(code='SYNTHETIC_AUDIO',file='synthetic.wav',sha256=f.ref('synthetic.wav')['sha256'])]
            profile['semantic_review']={'entries':[]}
            for req in f.r['requirements']:
                lp.write_text(json.dumps(profile,ensure_ascii=False),encoding='utf-8')
                result=localization_module().check(lp,mode='plan',inline_documents=localization_documents(f.p,req,f.pp))
                profile['semantic_review']['entries'].append(dict(status='pass',reviewer='SYNTHETIC',scope='SYNTHETIC only',
                    subject_sha256=result['semantic_subject_sha256'],evidence=[f.ref(evidence.name)]))
        lp.write_text(json.dumps(profile,ensure_ascii=False),encoding='utf-8')
        f.p['settings']['localization_profile']=f.ref(lp.name);f.save()
        report=af.check_assets(f.pp,'production',task_id='TASK1');self.valid(report)
        rp=self.root/'professional.json';rp.write_text(json.dumps(report,ensure_ascii=False),encoding='utf-8')
        state=self.root/'state.json'
        self.assertEqual(core.record_result(f.pp,state,'TASK1',core.file_ref(rp))['tasks']['TASK1']['status'],'current')
        return evidence,state,rp
    def test_optional_text_audio_is_not_an_asset_input(self):
        _,state,rp=self.localized_record(audio=True)
        report=json.loads(rp.read_text(encoding='utf-8'))
        self.assertNotIn((self.f.root/'synthetic.wav').resolve(),{Path(r['path']).resolve() for r in report['checked_inputs']})
        self.assertEqual(core.status(self.f.pp,state)['tasks']['TASK1']['status'],'current')
    def test_optional_text_audio_change_does_not_stale_images(self):
        _,state,_=self.localized_record(audio=True)
        p=self.f.root/'synthetic.wav';p.write_bytes(p.read_bytes()+b'SYNTHETIC changed calibration bytes')
        self.assertEqual(core.status(self.f.pp,state)['tasks']['TASK1']['status'],'current')
        self.assertEqual(ap.check(self.f.pp,'deliver')['errors'],[])
    def test_actual_image_identity_cannot_be_omitted_from_record(self):
        _,_,rp=self.localized_record(audio=True);report=json.loads(rp.read_text(encoding='utf-8'))
        self.assertIn('fixture1.png',{Path(r['path']).name for r in report['checked_inputs']})
        report['checked_inputs']=[r for r in report['checked_inputs'] if Path(r['path']).name!='fixture1.png']
        altered=self.root/'image-omitted.json';altered.write_text(json.dumps(report,ensure_ascii=False),encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'result omits required current input identities'):
            core.record_result(self.f.pp,self.root/'image-omitted-state.json','TASK1',core.file_ref(altered))
    def input_only(self):
        self.f.r['requirements'][0]['plan']['inputs']=[dict(resource_id='MEDIA2',purpose='SYNTHETIC imported input')]
        self.f.seal()
    def test_local_imported_input_with_current_reviews_is_valid(self):
        self.input_only();self.valid(af.check_assets(self.f.pp,'production',task_id='TASK1'))
    def test_local_imported_input_subject_change_is_blocked(self):
        self.input_only();self.f.r['items'][1]['reviews']['visual']['subject_sha256']='0'*64;self.f.save()
        report=af.check_assets(self.f.pp,'production',task_id='TASK1')
        self.assertIn('REVIEW_IDENTITY',{e['code'] for e in report['errors']})
    def test_local_imported_input_pending_review_is_blocked(self):
        self.input_only();self.f.r['items'][1]['reviews']['visual']['status']='pending';self.f.save()
        self.assertIn('REVIEW_REQUIRED',{e['code'] for e in af.check_assets(self.f.pp,'production',task_id='TASK1')['errors']})
    def test_nested_requirement_row_is_structured_block_for_all_actions(self):
        self.f.r['requirements'].append(None);self.f.save()
        for action in ('plan','pre_generate','deliver'):
            with self.subTest(action=action):
                report=ap.check(self.f.pp,action)
                self.assertEqual(report['status'],'BLOCKED');self.assertTrue(report['errors'])
    def test_nested_policy_is_structured_block_for_all_actions(self):
        self.f.p['settings']['review_policy']=[];self.f.save()
        for action in ('plan','pre_generate','deliver'):
            with self.subTest(action=action):
                report=ap.check(self.f.pp,action)
                self.assertEqual(report['status'],'BLOCKED');self.assertTrue(report['errors'])
    def test_nested_invalid_cli_returns_json_refusal(self):
        self.f.r['requirements'].append(None);self.f.save()
        result=subprocess.run([sys.executable,'-B',str(ROOT/'scripts/asset_plan.py'),'check','--project',str(self.f.pp),'--action','pre_generate'],capture_output=True,text=True,encoding='utf-8')
        self.assertNotEqual(result.returncode,0);self.assertEqual(json.loads(result.stdout)['status'],'BLOCKED')
        self.assertNotIn('Traceback',result.stderr)
    def test_A02_unchanged_semantic_evidence_remains_current(self):
        _,state,_=self.localized_record()
        self.assertEqual(core.status(self.f.pp,state)['tasks']['TASK1']['status'],'current')
    def test_A02_optional_semantic_evidence_change_keeps_asset_current(self):
        evidence,state,rp=self.localized_record();evidence.write_text('SYNTHETIC evidence changed',encoding='utf-8')
        self.assertEqual(core.status(self.f.pp,state)['tasks']['TASK1']['status'],'current')
        p=subprocess.run([sys.executable,'-B',str(ROOT/'scripts/asset_flow.py'),'status','--project',str(self.f.pp),'--state',str(state)],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(json.loads(p.stdout)['tasks']['TASK1']['status'],'current')
        self.assertEqual(ap.check(self.f.pp,'deliver')['errors'],[])
        core.record_result(self.f.pp,state,'TASK1',core.file_ref(rp))
    def test_A02_missing_optional_semantic_evidence_does_not_stale_assets(self):
        evidence,state,_=self.localized_record();evidence.unlink()
        self.assertEqual(core.status(self.f.pp,state)['tasks']['TASK1']['status'],'current')
    def test_A02_report_cannot_omit_actual_professional_evidence(self):
        _,_,rp=self.localized_record()
        evidence=self.f.root/'checks.txt';report=json.loads(rp.read_text(encoding='utf-8'))
        before=len(report['checked_inputs'])
        report['checked_inputs']=[r for r in report['checked_inputs'] if Path(r['path']).resolve()!=evidence.resolve()]
        self.assertLess(len(report['checked_inputs']),before)
        altered=self.root/'omitted-evidence-report.json';altered.write_text(json.dumps(report,ensure_ascii=False),encoding='utf-8')
        state=self.root/'omitted-evidence-state.json'
        with self.assertRaisesRegex(ValueError,'result omits required current input identities'):
            core.record_result(self.f.pp,state,'TASK1',core.file_ref(altered))
        self.assertFalse(state.exists())
    def test_A03_explicit_tool_rule_contract_is_identity_bound(self):
        from guards import expected_tool_paths,tool_inputs
        paths=set(expected_tool_paths())
        for name in ('language.md','regions.md','markets.md','concepts.md','workflow.md','sources.json'):
            self.assertIn(ROOT/'references/localization/references'/name,paths)
        for name in ('character-scene-design.md','asset-standard.md','project-records.md','prompt-patterns.md','script-intake.md'):
            self.assertIn(ROOT/'references'/name,paths)
        self.assertIn(ROOT/'开始使用.md',paths)
        self.assertNotIn(ROOT/'references/cli-batch-reference.md',paths)
        self.assertEqual({Path(r['path']) for r in tool_inputs()},paths)
        self.assertTrue(all(p.is_file() for p in paths))
    def test_A03_language_rule_drift_stales_record_in_disposable_package(self):
        copied=self.root/'disposable-package';shutil.copytree(ROOT,copied)
        def cli(script,*args):
            p=subprocess.run([sys.executable,'-B',str(copied/'scripts'/script),*map(str,args)],capture_output=True,text=True,encoding='utf-8')
            self.assertEqual(p.returncode,0,p.stdout+p.stderr);return json.loads(p.stdout)
        rp=self.root/'professional.json';state=self.root/'state.json'
        r=cli('asset_flow.py','check','--project',self.f.pp,'--mode','production','--task-id','TASK1','--report',rp);self.valid(r)
        self.assertEqual(cli('flow_core.py','record','--project',self.f.pp,'--state',state,'--task','TASK1','--report',rp)['tasks']['TASK1']['status'],'current')
        rule=copied/'references/localization/references/language.md';rule.write_bytes(rule.read_bytes()+b'\nSYNTHETIC changed rule\n')
        self.assertEqual(cli('flow_core.py','status','--project',self.f.pp,'--state',state)['tasks']['TASK1']['status'],'stale')
    def test_A04_valid_transitional_docx(self):validate_document(docx(self.root/'source.docx'))
    def test_A04_valid_strict_word_namespace(self):validate_document(docx(self.root/'source.docx',namespace='http://purl.oclc.org/ooxml/wordprocessingml/main'))
    def test_A04_valid_alternate_main_part(self):validate_document(docx(self.root/'source.docx',target='word/main.xml'))
    def test_A04_arbitrary_nonword_root_negative(self):
        with self.assertRaises(ValueError):validate_document(docx(self.root/'source.docx','<SYNTHETIC_not_Word>arbitrary text</SYNTHETIC_not_Word>'))
    def test_A04_wrong_namespace_negative(self):
        with self.assertRaises(ValueError):validate_document(docx(self.root/'source.docx',namespace='urn:SYNTHETIC:not-word'))
    def test_A04_missing_body_negative(self):
        with self.assertRaises(ValueError):validate_document(docx(self.root/'source.docx',f'<w:document xmlns:w="{W}"><w:p><w:r><w:t>SYNTHETIC</w:t></w:r></w:p></w:document>'))
    def test_A04_body_metadata_is_not_text(self):
        with self.assertRaises(ValueError):validate_document(docx(self.root/'source.docx',f'<w:document xmlns:w="{W}"><w:body><metadata>SYNTHETIC</metadata></w:body></w:document>'))
    def test_A04_blank_real_text_negative(self):
        with self.assertRaises(ValueError):validate_document(docx(self.root/'source.docx',f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t> </w:t></w:r></w:p></w:body></w:document>'))
    def test_A04_missing_relationship_negative(self):
        with self.assertRaises(ValueError):validate_document(docx(self.root/'source.docx',relationship=False))
    def test_A04_missing_content_type_negative(self):
        with self.assertRaises(ValueError):validate_document(docx(self.root/'source.docx',content=False))
    def test_A04_source_gate_valid_then_nonword_negative(self):
        p=docx(self.f.root/'source.docx');self.f.p['sources'][0].update(self.f.ref(p.name));self.f.save();self.valid(ap.check(self.f.pp,'deliver'))
        docx(p,'<SYNTHETIC_not_Word>text</SYNTHETIC_not_Word>');self.f.p['sources'][0].update(self.f.ref(p.name));self.f.save()
        self.assertIn('SOURCE_DOCUMENT_INVALID',{e['code'] for e in ap.check(self.f.pp,'deliver')['errors']})
    def corrupt_zlib(self):
        p=self.f.root/'fixture1.png';data=p.read_bytes();pos=data.index(b'IDAT');length=struct.unpack('!I',data[pos-4:pos])[0]
        payload=b'XX'+data[pos+6:pos+4+length]
        chunk=b'IDAT'+payload;corrupt=data[:pos]+chunk+struct.pack('!I',zlib.crc32(chunk)&0xffffffff)+data[pos+8+length:]
        p.write_bytes(corrupt);item=self.f.r['items'][0];item['file']=self.f.ref(p.name)
        for review in item['reviews'].values():review['subject_sha256']=item['file']['sha256']
        self.f.save();return p
    def test_A07_valid_png_decodes(self):self.assertTrue(inspect_image(self.f.root/'fixture1.png')['decoded'])
    def test_A07_zlib_is_controlled_value_error(self):
        with self.assertRaisesRegex(ValueError,'compressed pixel stream'):inspect_image(self.corrupt_zlib())
    def test_A07_cli_returns_blocked_json_without_traceback(self):
        self.corrupt_zlib()
        p=subprocess.run([sys.executable,'-B',str(ROOT/'scripts/asset_plan.py'),'check','--project',str(self.f.pp),'--action','deliver'],capture_output=True,text=True,encoding='utf-8')
        self.assertNotEqual(p.returncode,0);r=json.loads(p.stdout);self.assertTrue(r['errors']);self.assertNotIn('Traceback',p.stderr)
    def chunk(self,kind,payload):
        return struct.pack('!I',len(payload))+kind+payload+struct.pack('!I',zlib.crc32(kind+payload)&0xffffffff)
    def test_png_chunk_name_and_reserved_bit(self):
        data=(self.f.root/'fixture1.png').read_bytes();p=self.root/'chunk.png'
        p.write_bytes(data[:33]+self.chunk(b'vpAg',b'SYNTHETIC')+data[33:]);self.assertTrue(inspect_image(p)['decoded'])
        for kind in (b't1Xt',b'tezt'):
            p.write_bytes(data[:33]+self.chunk(kind,b'SYNTHETIC')+data[33:])
            with self.subTest(kind=kind),self.assertRaises(ValueError):inspect_image(p)
    def test_png_palette_order_and_duplicate(self):
        data=(self.f.root/'fixture1.png').read_bytes();p=self.root/'palette.png';chunk=self.chunk(b'PLTE',b'\0\0\0')
        p.write_bytes(data[:33]+chunk+data[33:]);self.assertTrue(inspect_image(p)['decoded'])
        for altered in (data[:-12]+chunk+data[-12:],data[:33]+chunk+chunk+data[33:]):
            p.write_bytes(altered)
            with self.assertRaises(ValueError):inspect_image(p)
    def test_png_idat_must_be_consecutive(self):
        data=(self.f.root/'fixture1.png').read_bytes();length=struct.unpack('!I',data[33:37])[0];payload=data[41:41+length]
        left=self.chunk(b'IDAT',payload[:len(payload)//2]);right=self.chunk(b'IDAT',payload[len(payload)//2:]);p=self.root/'idat.png'
        p.write_bytes(data[:33]+left+right+data[-12:]);self.assertTrue(inspect_image(p)['decoded'])
        p.write_bytes(data[:33]+left+self.chunk(b'tEXt',b'SYNTHETIC\0calibration')+right+data[-12:])
        with self.assertRaises(ValueError):inspect_image(p)

if __name__=='__main__':unittest.main()
