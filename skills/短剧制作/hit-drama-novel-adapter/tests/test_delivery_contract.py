"""Synthetic regression cases for real file safety, delivery and version boundaries."""
import base64
import contextlib
import copy
import io
import json
import subprocess
import shutil
import sys
import unittest
import zipfile
from xml.sax.saxutils import escape

import test_adaptation_workflow as base

w = base.w
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII=')


class DeliveryRegressionTests(unittest.TestCase):
    def setUp(self):
        self.f = base.WorkflowTests()
        self.f.setUp()
        self.p, self.path, self.root = self.f.p, self.f.path, self.f.root

    def tearDown(self):
        self.f.tearDown()

    def errors(self, stage='delivery'):
        return {e['code'] for e in w.check(self.p, self.path, stage, include_reviews=False)['errors']}

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = w.main(list(args))
        return code, json.loads(out.getvalue() or err.getvalue())

    def finalize(self):
        for stage in ('analysis', 'design', 'draft'):
            for kind in ('process_before', 'process_after', 'independent_consensus'):
                self.f.create_review(stage=stage, kind=kind, rid='SYNTHETIC-'+stage+'-'+kind)
        return self.f.create_review(stage='delivery', kind='final_check', rid='SYNTHETIC-final')

    def write_docx(self, path, bilingual):
        paras = ['第01集' if bilingual else 'EPISODIO 01']
        body = '<w:p><w:r><w:t>'+paras[0]+'</w:t></w:r></w:p>'
        texts = ['伊内斯打开门。', '伊内斯·巴尔德斯-Inés Valdés（VO）：Volví por mis cosas.中文：我回来拿自己的东西。'] if bilingual else ['Inés abre la puerta.', 'Inés Valdés (VO): Volví por mis cosas.']
        for i, text in enumerate(texts, 1):
            key = 'EP01_EP01_S01_B%03d' % i
            body += '<w:p><w:bookmarkStart w:id="%d" w:name="%s"/><w:r><w:t>%s</w:t></w:r><w:bookmarkEnd w:id="%d"/></w:p>' % (i,key,escape(text),i)
        xml = '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'+body+'</w:body></w:document>'
        target = self.root/path
        target.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(target, 'w') as z:
            z.writestr('[Content_Types].xml', '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
            z.writestr('_rels/.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
            z.writestr('word/document.xml', xml)

    def word_pair(self):
        self.f.write('work/script.json', [{'episode':1,'scenes':[{'id':'EP01-S01','beats':[
            {'type':'action','es':'Inés abre la puerta.','zh':'伊内斯打开门。'},
            {'type':'vo','speaker':'ines','es':'Volví por mis cosas.','zh':'我回来拿自己的东西。'}]}]}])
        self.f.write('work/cast.json', {'characters':[{'id':'ines','es':'Inés Valdés','zh':'伊内斯·巴尔德斯'}]})
        docs = []
        for path, bilingual, kind, rid in [('outputs/es.docx',False,'production_version','ES'),('outputs/bi.docx',True,'review_version','BI')]:
            self.write_docx(path,bilingual)
            sha = w.file_hash(self.root/path)
            self.p['outputs'].append(self.f.row(rid,stage='delivery',kind=kind,path=path,sha256=sha,description='Synthetic current Word output.',adaptation_ids=['A1','A2']))
            image = self.root/('work/'+rid+'.png')
            image.write_bytes(PNG)
            docs.append({'path':path,'sha256':sha,'reopen':{'passed':True,'editable':True,'findings':'SYNTHETIC RECORD ONLY; no actual native Word session is claimed.'},
                         'render':{'passed':True,'page_count':1,'findings':'SYNTHETIC page record; not a real render acceptance.',
                                   'pages':[{'page':1,'path':'work/'+rid+'.png','sha256':w.file_hash(image)}]}})
        report = w.word_pair_module().check(self.root,'work/script.json','work/cast.json','outputs/es.docx','outputs/bi.docx')
        self.assertEqual(report['status'],'STRUCTURE_PASS',report)
        self.f.write('work/pair-report.json', report)
        self.f.write('reviews/documents.json', {'project_id':self.p['project_id'],'reviewer':'SYNTHETIC reviewer','findings':'Synthetic delivery bookkeeping exercise only.','documents':docs})
        self.p['delivery_contract']={'format':'word_pair','word_pair':{'script':'work/script.json','cast':'work/cast.json','spanish':'outputs/es.docx','bilingual':'outputs/bi.docx','report':'work/pair-report.json','report_sha256':w.file_hash(self.root/'work/pair-report.json')},
                                     'document_review':{'path':'reviews/documents.json','sha256':w.file_hash(self.root/'reviews/documents.json')}}
        self.f.save()

    def test_default_word_contract_rejects_lone_markdown(self):
        self.p['delivery_contract']=copy.deepcopy(w.template('unused','Synthetic')['delivery_contract'])
        self.assertIn('DELIVERY_WORD_PAIR', self.errors())

    def test_missing_contract_cannot_be_a_silent_exception(self):
        self.p.pop('delivery_contract')
        self.assertIn('DELIVERY_CONTRACT_REQUIRED',self.errors())

    def test_binary_and_disguised_control_text_cannot_be_manuscripts(self):
        for relative in ('outputs/garbage.bin','outputs/garbage.txt'):
            with self.subTest(path=relative):
                p=self.root/relative;p.write_bytes(b'\x00\xff\x00\xff')
                self.p['outputs'][0].update(path=relative,sha256=w.file_hash(p),kind='production_version')
                self.assertTrue({'MANUSCRIPT_FORMAT','MANUSCRIPT_TEXT','TEXT_READ'} & self.errors('draft'))

    def test_invalid_docx_does_not_count_as_manuscript(self):
        p=self.root/'outputs/bad.docx';p.write_bytes(b'not a word file')
        self.p['outputs'][0].update(path='outputs/bad.docx',sha256=w.file_hash(p))
        self.assertIn('TEXT_READ',self.errors('draft'))

    def test_docx_without_package_main_relationship_is_rejected(self):
        self.write_docx('outputs/bad.docx',False)
        path=self.root/'outputs/bad.docx'
        with zipfile.ZipFile(path) as package:
            parts={name:package.read(name) for name in package.namelist() if name!='_rels/.rels'}
        with zipfile.ZipFile(path,'w') as package:
            for name,data in parts.items():package.writestr(name,data)
        self.p['outputs'][0].update(path='outputs/bad.docx',sha256=w.file_hash(path))
        self.assertIn('TEXT_READ',self.errors('draft'))

    def test_custom_format_needs_real_window_and_reason(self):
        self.assertFalse(self.errors())
        self.p['delivery_contract']['exception']['source']['start_line']=1
        self.p['delivery_contract']['exception']['source']['end_line']=1
        self.assertIn('INTERVIEW_ANSWER',self.errors())

    def test_custom_format_no_reply_cannot_adopt_recommendation(self):
        exception=self.p['delivery_contract']['exception']
        exception['recommendation']=exception.pop('answer_text')
        self.assertIn('INTERVIEW_ANSWER',self.errors())

    def test_custom_source_change_stales_final_without_polluting_draft(self):
        final=self.finalize()
        before=w.fingerprint(self.p,self.path,'draft')
        self.f.write('inputs/format-decision.txt','A different synthetic format decision.\n')
        self.assertEqual(before,w.fingerprint(self.p,self.path,'draft'))
        self.assertIn('REVIEW_STALE',self.f.review_errors(final))

    def test_valid_current_word_pair_records_can_be_delivered(self):
        self.word_pair()
        self.assertFalse(self.errors())
        self.finalize()
        self.assertEqual(w.check(self.p,self.path,'delivery')['status'],'RECORDS_CURRENT')

    def test_word_delivery_cli_and_relocated_project_stay_current(self):
        self.word_pair();self.finalize();self.f.save()
        relocated=self.root/'relocated'
        # Copy a frozen project once; no absolute references enter its JSON or reports.
        relocated.mkdir()
        for source in list(self.root.iterdir()):
            if source==relocated:continue
            target=relocated/source.name
            if source.is_dir():shutil.copytree(source,target)
            else:shutil.copy2(source,target)
        command=[sys.executable,'-B',str(base.SCRIPT),'check',str(relocated/'project.json'),'--stage','delivery']
        result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(result.stdout)['status'],'RECORDS_CURRENT')
        before=(relocated/'project.json').read_bytes()
        result=subprocess.run([sys.executable,'-B',str(base.SCRIPT),'status',str(relocated/'project.json')],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(before,(relocated/'project.json').read_bytes())
        self.assertTrue(all(r['current'] for r in json.loads(result.stdout)['reviews']))

    def test_packaged_template_matches_initializer(self):
        saved=w.read_json(base.SCRIPT.parents[1]/'references/project-template.json')
        self.assertEqual(saved,w.template(saved['project_id'],saved['title']))

    def test_word_report_must_match_current_readonly_check(self):
        self.word_pair()
        report=w.read_json(self.root/'work/pair-report.json');report['documents'][0]['sha256']='0'*64
        self.f.write('work/pair-report.json',report)
        self.p['delivery_contract']['word_pair']['report_sha256']=w.file_hash(self.root/'work/pair-report.json')
        self.assertIn('DELIVERY_REPORT_STALE',self.errors())

    def test_word_manifest_needs_both_current_full_versions(self):
        self.word_pair()
        self.p['outputs'][-1]['adaptation_ids']=['A1']
        self.assertIn('DELIVERY_WORD_MANIFEST',self.errors())

    def test_missing_reopen_or_render_evidence_blocks_delivery(self):
        self.word_pair()
        self.p['delivery_contract']['document_review']={}
        self.assertIn('FILE_INVALID',self.errors())

    def test_reopen_false_and_missing_render_pages_are_rejected(self):
        self.word_pair()
        body=w.read_json(self.root/'reviews/documents.json')
        body['documents'][0]['reopen']['editable']=False
        body['documents'][1]['render']['pages']=[]
        self.f.write('reviews/documents.json',body)
        self.p['delivery_contract']['document_review']['sha256']=w.file_hash(self.root/'reviews/documents.json')
        self.assertTrue({'DELIVERY_REOPEN','DELIVERY_RENDER'}.issubset(self.errors()))

    def test_delivery_artifact_changes_stale_final_only(self):
        self.word_pair();final=self.finalize()
        before={stage:w.fingerprint(self.p,self.path,stage) for stage in ('analysis','design','draft')}
        for relative in ('work/script.json','work/cast.json','work/pair-report.json','reviews/documents.json','work/ES.png'):
            with self.subTest(path=relative):
                path=self.root/relative;old=path.read_bytes();path.write_bytes(old+b' ')
                self.assertIn('REVIEW_STALE',self.f.review_errors(final))
                self.assertEqual(before,{stage:w.fingerprint(self.p,self.path,stage) for stage in before})
                path.write_bytes(old)
        self.assertFalse(self.f.review_errors(final))

    def test_native_documents_change_cannot_reuse_review_records(self):
        self.word_pair()
        target=self.root/'outputs/es.docx';target.write_bytes(target.read_bytes()+b'changed')
        self.assertIn('FILE_DRIFT',self.errors())

    def test_render_artifact_bytes_and_declared_order_are_checked(self):
        self.word_pair()
        body=w.read_json(self.root/'reviews/documents.json')
        body['documents'][0]['render']['pages'][0]['page']=2
        self.f.write('reviews/documents.json',body)
        self.p['delivery_contract']['document_review']['sha256']=w.file_hash(self.root/'reviews/documents.json')
        self.assertIn('DELIVERY_RENDER_PAGES',self.errors())

    def test_boolean_page_index_is_not_a_real_page_number(self):
        self.word_pair()
        body=w.read_json(self.root/'reviews/documents.json')
        body['documents'][0]['render']['pages'][0]['page']=True
        self.f.write('reviews/documents.json',body)
        self.p['delivery_contract']['document_review']['sha256']=w.file_hash(self.root/'reviews/documents.json')
        self.assertIn('DELIVERY_RENDER_PAGES',self.errors())

    def test_invalid_source_id_does_not_mutate_or_create_backup(self):
        before=self.path.read_bytes();backups=set(self.root.glob('project.json.backup-*'))
        code,data=self.cli('register-source',str(self.path),'--id','bad source id','--role','support','--path','inputs/novel.txt')
        self.assertEqual(code,2);self.assertEqual(data['status'],'ERROR')
        self.assertEqual(before,self.path.read_bytes());self.assertEqual(backups,set(self.root.glob('project.json.backup-*')))

    def test_invalid_review_id_does_not_mutate_or_create_backup(self):
        self.f.write('reviews/bad-snapshot.json',w.make_snapshot(self.p,self.path,'analysis','process_after',[]))
        self.f.write('reviews/bad-review.json',{'id':'bad review id','project_id':self.p['project_id'],'stage':'analysis','kind':'process_after','reviewer':'SYNTHETIC','verdict':'pass','findings':'Synthetic identity check.','snapshot_file':'reviews/bad-snapshot.json'})
        before=self.path.read_bytes();backups=set(self.root.glob('project.json.backup-*'))
        code,_=self.cli('record-review',str(self.path),'--file','reviews/bad-review.json')
        self.assertEqual(code,2);self.assertEqual(before,self.path.read_bytes());self.assertEqual(backups,set(self.root.glob('project.json.backup-*')))

    def test_valid_source_registration_remains_usable(self):
        code,_=self.cli('register-source',str(self.path),'--id','valid-support','--role','support','--path','inputs/novel.txt')
        self.assertEqual(code,0)
        self.assertFalse(w.check(w.read_project(self.path),self.path,'plan')['errors'])

    def test_top_level_array_cli_returns_input_error_json(self):
        self.f.write('array.json',[])
        result=subprocess.run([sys.executable,'-B',str(base.SCRIPT),'check',str(self.root/'array.json'),'--stage','plan'],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(result.returncode,2)
        self.assertEqual(json.loads(result.stderr)['status'],'ERROR')
        self.assertNotIn('Traceback',result.stderr)

    def test_before_snapshot_requires_roles_and_real_files(self):
        self.p['scope']['required_source_roles']['analysis']=[]
        with self.assertRaisesRegex(ValueError,'Configure'):
            w.make_snapshot(self.p,self.path,'analysis','process_before',[])
        self.p['scope']['required_source_roles']['analysis']=['hit_video']
        with self.assertRaisesRegex(ValueError,'registered source'):
            w.make_snapshot(self.p,self.path,'analysis','process_before',[])

    def test_failed_before_snapshot_creates_no_output(self):
        self.p['scope']['required_source_roles']['analysis']=[];self.f.save()
        code,_=self.cli('snapshot',str(self.path),'--stage','analysis','--kind','process_before','--out','reviews/not-created.json')
        self.assertEqual(code,2);self.assertFalse((self.root/'reviews/not-created.json').exists())

    def test_analysis_roles_are_bound_but_unrelated_source_is_not(self):
        before=w.fingerprint(self.p,self.path,'analysis','process_before')
        self.f.write('inputs/unrelated.txt','Unrelated supporting material.')
        self.p['sources'].append(self.f.row('U',role='support',path='inputs/unrelated.txt',sha256=w.file_hash(self.root/'inputs/unrelated.txt'),coverage={'status':'registered','description':'Not used in this analysis.','units':[]}))
        self.assertEqual(before,w.fingerprint(self.p,self.path,'analysis','process_before'))
        self.p['scope']['required_source_roles']['analysis']=['hit_script']
        self.assertNotEqual(before,w.fingerprint(self.p,self.path,'analysis','process_before'))


if __name__=='__main__':
    unittest.main()
