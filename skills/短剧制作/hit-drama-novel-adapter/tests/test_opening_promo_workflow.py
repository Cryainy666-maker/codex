"""Optional typed promotional outputs; synthetic fixtures are not media acceptance."""
import copy
import json
import os
import unittest
import zipfile
import test_opening_skit_workflow as skit_base

w = skit_base.w

class OpeningPromoWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.f = skit_base.OpeningSkitWorkflowTests()
        self.f.setUp()
        self.p, self.path, self.root = self.f.p, self.f.path, self.f.root

    def tearDown(self):
        self.f.tearDown()

    def errors(self, stage='delivery', reviews=False):
        return {e['code'] for e in w.check(self.p,self.path,stage,include_reviews=reviews)['errors']}

    def ref(self, name):
        return self.f.ref(name)

    def promo(self):
        self.f.f.f.write('work/promo.json',w.read_json(self.root/'work/script.json'))
        self.f.f.f.write('work/promo-cast.json',w.read_json(self.root/'work/cast.json'))
        self.f.f.write_docx('outputs/promo.docx',True)
        target=self.root/'outputs/promo.docx'
        with zipfile.ZipFile(target) as z: contents={n:z.read(n) for n in z.namelist()}
        contents['word/document.xml']=contents['word/document.xml'].replace('第01集'.encode(),'主线宣传钩子'.encode())
        with zipfile.ZipFile(target,'w') as z:
            for n,b in contents.items():z.writestr(n,b)
        report=w.word_pair_module().check_bilingual_only(self.root,'work/promo.json','work/promo-cast.json','outputs/promo.docx',content_kind='main-story-promo')
        self.assertEqual(report['status'],'STRUCTURE_PASS',report)
        self.f.f.f.write('work/promo-report.json',report)
        receipt=w.read_json(self.root/'reviews/documents.json')
        receipt['documents']=receipt['documents'][:1]
        receipt['documents'][0].update(path='outputs/promo.docx',sha256=w.file_hash(target))
        self.f.f.f.write('reviews/promo-document.json',receipt)
        self.p['opening_promo']={'required':True,'concept':'Explicitly requested SYNTHETIC preview, not a canonical new event.',
            **{k:self.ref(v) for k,v in {'script':'work/promo.json','cast':'work/promo-cast.json','main_cast':'work/cast.json','main_script':'work/script.json','bilingual':'outputs/promo.docx','report':'work/promo-report.json','document_review':'reviews/promo-document.json'}.items()}}
        return self.p['opening_promo']

    def test_default_template_omits_optional_promo_and_keeps_required_skit(self):
        new=w.template('new','New complete project')
        self.assertNotIn('opening_promo',new)
        self.assertTrue(new['opening_skit']['required'])

    def test_absent_and_disabled_promo_add_no_completion_requirements(self):
        self.assertFalse(self.errors())
        self.p['opening_promo']={'required':False,'script':{'path':'not-created.json','sha256':'bad'}}
        self.assertFalse(self.errors())
        before=w.fingerprint(self.p,self.path,'delivery')
        self.p['opening_promo']['script']['path']='other-missing.json'
        self.assertEqual(before,w.fingerprint(self.p,self.path,'delivery'))

    def test_explicit_promo_requires_concept_and_files_in_their_phases(self):
        self.p['opening_promo']={'required':True,'concept':''}
        self.assertIn('EMPTY_OR_PLACEHOLDER',self.errors('design'))
        self.p['opening_promo']['concept']='Requested preview'
        self.assertFalse(self.errors('design'))
        self.assertIn('FILE_INVALID',self.errors('draft'))

    def test_default_three_and_requested_four_documents_share_master_cast(self):
        self.f.skit()
        self.assertEqual(len(list((self.root/'outputs').glob('*.docx'))),3)
        before=[(self.root/p).read_bytes() for p in ['outputs/es.docx','outputs/bi.docx','outputs/skit.docx','work/pair-report.json','work/skit-report.json']]
        self.promo()
        self.assertFalse(self.errors())
        self.assertEqual(len(list((self.root/'outputs').glob('*.docx'))),4)
        self.assertEqual(before,[(self.root/p).read_bytes() for p in ['outputs/es.docx','outputs/bi.docx','outputs/skit.docx','work/pair-report.json','work/skit-report.json']])

    def test_reports_cannot_be_exchanged_between_types(self):
        self.f.skit();node=self.promo()
        node['report']=self.ref('work/skit-report.json')
        self.assertIn('OPENING_PROMO_COLLISION',self.errors())
        self.assertIn('OPENING_PROMO_REPORT_STALE',self.errors())
        self.f.f.f.write('work/copied-report.json',w.read_json(self.root/'work/skit-report.json'))
        node['report']=self.ref('work/copied-report.json')
        self.assertIn('OPENING_PROMO_REPORT_STALE',self.errors())

    def test_each_owned_file_cannot_reuse_a_skit_file(self):
        self.f.skit();node=self.promo();saved=copy.deepcopy(node)
        for key in ['script','cast','bilingual','report','document_review']:
            with self.subTest(key=key):
                node.clear();node.update(copy.deepcopy(saved))
                node[key]=copy.deepcopy(self.p['opening_skit'][key])
                self.assertIn('OPENING_PROMO_COLLISION',self.errors())

    def test_main_documents_cannot_be_reused(self):
        node=self.promo()
        node['bilingual']=self.ref('outputs/bi.docx')
        self.assertIn('OPENING_PROMO_COLLISION',self.errors())

    def test_hardlink_alias_does_not_bypass_collision(self):
        self.f.skit();node=self.promo()
        try:os.link(self.root/'outputs/skit.docx',self.root/'outputs/alias.docx')
        except OSError as exc:self.skipTest(str(exc))
        node['bilingual']=self.ref('outputs/alias.docx')
        self.assertIn('OPENING_PROMO_COLLISION',self.errors())

    def test_source_must_be_the_current_main_script(self):
        node=self.promo()
        self.f.f.f.write('work/other-main.json',w.read_json(self.root/'work/script.json'))
        node['main_script']=self.ref('work/other-main.json')
        self.assertIn('OPENING_PROMO_SOURCE',self.errors('draft'))

    def test_main_byte_drift_invalidates_promo_not_skit_check(self):
        self.f.skit();self.promo();self.f.f.finalize()
        self.assertEqual(w.check(self.p,self.path,'delivery')['status'],'RECORDS_CURRENT')
        before=w.fingerprint(self.p,self.path,'draft')
        skit=self.p['opening_skit']
        with (self.root/'work/script.json').open('a',encoding='utf-8') as f:f.write('\n')
        self.assertIn('FILE_DRIFT',self.errors())
        self.assertNotEqual(before,w.fingerprint(self.p,self.path,'draft'))
        self.assertIn('REVIEW_STALE',self.errors(reviews=True))
        self.assertEqual(w.word_pair_module().check_bilingual_only(self.root,skit['script']['path'],skit['cast']['path'],skit['bilingual']['path']),w.read_json(self.root/'work/skit-report.json'))

    def test_promo_and_qa_drift_change_only_applicable_fingerprints(self):
        self.f.skit();node=self.promo()
        analysis=w.fingerprint(self.p,self.path,'analysis')
        draft=w.fingerprint(self.p,self.path,'draft')
        delivery=w.fingerprint(self.p,self.path,'delivery')
        with (self.root/'outputs/promo.docx').open('ab') as f:f.write(b'\n')
        self.assertEqual(analysis,w.fingerprint(self.p,self.path,'analysis'))
        self.assertEqual(draft,w.fingerprint(self.p,self.path,'draft'))
        self.assertNotEqual(delivery,w.fingerprint(self.p,self.path,'delivery'))
        self.assertIn('FILE_DRIFT',self.errors())
        node['bilingual']=self.ref('outputs/promo.docx')
        self.assertIn('OPENING_PROMO_REPORT_STALE',self.errors())

    def test_main_cast_subset_is_strict(self):
        node=self.promo()
        cast=w.read_json(self.root/'work/promo-cast.json')
        cast['characters'][0]['es']='Other identity'
        self.f.f.f.write('work/promo-cast.json',cast);node['cast']=self.ref('work/promo-cast.json')
        self.assertIn('OPENING_PROMO_CAST',self.errors('draft'))

    def test_new_complete_versions_keep_skit_requirement(self):
        for version in ['1.1.25','1.1.26']:
            p=w.template('new','New complete project');p['created_with_skill_version']=version
            p['scope']['full_event_inventory']=True;p.pop('opening_skit')
            self.assertIn('OPENING_SKIT_REQUIRED',{e['code'] for e in w.check(p,self.path,'plan',include_reviews=False)['errors']})

    def test_malformed_promo_node_is_not_silently_ignored(self):
        for node in [None,[],{'required':'true'}]:
            self.p['opening_promo']=node
            self.assertIn('SCHEMA_TYPE',self.errors())

    def test_outside_project_path_in_other_node_is_rejected_without_crashing(self):
        self.f.skit();self.promo()
        self.p['opening_promo']['script']['path']='../outside.json'
        self.assertIn('FILE_INVALID',self.errors('draft'))

    def test_saved_report_rehash_does_not_adopt_wrong_results(self):
        node=self.promo();report=w.read_json(self.root/'work/promo-report.json')
        report['counts']['speech_beats']=999
        self.f.f.f.write('work/promo-report.json',report);node['report']=self.ref('work/promo-report.json')
        self.assertIn('OPENING_PROMO_REPORT_STALE',self.errors())

if __name__=='__main__':unittest.main()
