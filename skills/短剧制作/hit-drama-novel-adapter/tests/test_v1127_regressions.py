"""Scoped file-isolation and disabled-node regressions; synthetic fixtures only."""
import copy
import os
import unittest

import test_opening_promo_workflow as fixtures

w = fixtures.w
OWNED = ('script', 'cast', 'bilingual', 'report', 'document_review')


class MinimalRepairTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.OpeningPromoWorkflowTests()
        self.f.setUp()
        self.p, self.path, self.root = self.f.p, self.f.path, self.f.root
        self.base = self.f.f.f.f

    def tearDown(self):
        self.f.tearDown()

    def shorts(self):
        self.f.f.skit()
        self.f.promo()

    def custom(self):
        self.p['delivery_contract'] = {'format': 'custom', 'exception': {
            'reason': 'Synthetic sourced custom-format regression, not a real production exception.',
            'answer_text': 'Deliver this synthetic text-only test as Markdown instead of two Word documents.',
            'source': {'path': 'inputs/format-decision.txt',
                       'sha256': w.file_hash(self.root/'inputs/format-decision.txt'),
                       'start_line': 2, 'end_line': 2}}}

    def output(self, relative, stage='draft'):
        row = copy.deepcopy(self.p['outputs'][0])
        row.update(id='ADDITIONAL-MAIN-'+str(len(self.p['outputs'])), path=relative, stage=stage,
                   kind='support', sha256=w.file_hash(self.root/relative))
        self.p['outputs'].append(row)
        return row

    def errors(self, stage='delivery', reviews=False):
        return self.f.errors(stage, reviews)

    def fp(self, stage='delivery'):
        return w.fingerprint(self.p, self.path, stage)

    def stale(self):
        return any('STALE' in c for c in self.errors(reviews=True))

    def test_custom_main_output_collision(self):
        self.shorts(); self.custom()
        self.assertFalse(self.errors())
        for node_key in ('opening_skit', 'opening_promo'):
            for key in OWNED:
                with self.subTest(node=node_key, key=key):
                    self.output(self.p[node_key][key]['path'])
                    try:
                        self.assertIn(node_key.upper()+'_COLLISION', self.errors())
                    finally:
                        self.p['outputs'].pop()

    def test_disabled_skit_exclusive_source_does_not_invalidate(self):
        self.f.f.skit()
        self.p['opening_skit']['required'] = False
        self.f.f.f.finalize()
        self.assertEqual(w.check(self.p,self.path,'delivery')['status'], 'RECORDS_CURRENT')
        before = self.fp()
        target = self.root/self.p['opening_skit']['script']['path']
        target.write_bytes(target.read_bytes()+b'\n')
        self.assertEqual(before, self.fp())
        self.assertFalse(self.stale())

    def test_custom_hardlink_main_aliases_are_blocked(self):
        self.shorts(); self.custom()
        for node_key in ('opening_skit', 'opening_promo'):
            for key in OWNED:
                with self.subTest(node=node_key,key=key):
                    alias = self.root/('work/main-alias-'+node_key+'-'+key)
                    os.link(self.root/self.p[node_key][key]['path'], alias)
                    self.output(alias.relative_to(self.root).as_posix())
                    try:
                        self.assertIn(node_key.upper()+'_COLLISION', self.errors())
                    finally:
                        self.p['outputs'].pop()

    def test_custom_separate_files_and_read_only_main_references_pass(self):
        self.shorts(); self.custom()
        self.output('work/cast.json')
        self.output('work/script.json')['id'] = 'CURRENT-MAIN-SCRIPT'
        self.assertFalse(self.errors())

    def test_draft_defers_main_delivery_output_alias(self):
        self.shorts(); self.custom()
        self.output('outputs/skit.docx', stage='delivery')
        self.assertFalse(self.errors('draft'))
        self.assertIn('OPENING_SKIT_COLLISION', self.errors())

    def test_draft_defers_invalid_future_main_output_path(self):
        self.shorts(); self.custom()
        self.output('outputs/skit.docx', stage='delivery')['path'] = '../future.docx'
        self.assertFalse(self.errors('draft'))
        self.assertIn('FILE_INVALID', self.errors())

    def test_draft_defers_word_pair_delivery_paths(self):
        self.shorts()
        for key in ('spanish', 'bilingual', 'report'):
            self.p['delivery_contract']['word_pair'][key] = '../future-'+key+'.docx'
        self.assertFalse(self.errors('draft'))
        self.assertTrue(self.errors() & {'FILE_INVALID', 'MALFORMED_PROJECT'})

    def test_draft_defers_other_short_delivery_paths(self):
        self.shorts()
        for node_key in ('opening_skit','opening_promo'):
            for key in ('bilingual','report','document_review'):
                self.p[node_key][key]['path'] = '../future-'+node_key+'-'+key
        self.assertFalse(self.errors('draft'))
        self.assertIn('FILE_INVALID', self.errors())

    def test_draft_still_blocks_current_main_source_collision(self):
        self.shorts(); self.custom()
        self.output('work/skit.json')
        self.assertIn('OPENING_SKIT_COLLISION', self.errors('draft'))

    def test_disabled_skit_metadata_and_all_owned_bytes_are_idle(self):
        self.f.f.skit()
        node = self.p['opening_skit']; node['required'] = False
        before = {s:self.fp(s) for s in ('design','draft','delivery')}
        for key in OWNED:
            target = self.root/node[key]['path']
            target.write_bytes(target.read_bytes()+b'\n')
        node['concept'] = 'An unused alternative was changed.'
        node['script']['path'] = 'not-created.json'
        self.assertEqual(before, {s:self.fp(s) for s in before})
        self.assertFalse(self.errors())

    def test_disabled_skit_exclusive_page_change_is_idle(self):
        self.f.f.skit()
        node = self.p['opening_skit']
        receipt = w.read_json(self.root/node['document_review']['path'])
        page = receipt['documents'][0]['render']['pages'][0]
        target = self.root/'work/skit-exclusive-page.png'
        target.write_bytes((self.root/page['path']).read_bytes())
        page.update(path='work/skit-exclusive-page.png',sha256=w.file_hash(target))
        self.base.write(node['document_review']['path'],receipt)
        node['document_review'] = self.f.ref(node['document_review']['path'])
        node['required'] = False
        before = self.fp()
        target.write_bytes(target.read_bytes()+b'changed')
        self.assertEqual(before,self.fp())
        self.assertFalse(self.errors())

    def test_disabled_missing_skit_files_are_not_required(self):
        self.f.f.skit()
        self.p['opening_skit']['required'] = False
        before = self.fp()
        for key in OWNED:
            (self.root/self.p['opening_skit'][key]['path']).unlink()
        self.assertEqual(before,self.fp())
        self.assertFalse(self.errors())

    def test_reenable_skit_invalidates_reviews_and_restores_files(self):
        self.f.f.skit()
        self.p['opening_skit']['required'] = False
        self.f.f.f.finalize()
        self.assertFalse(self.errors(reviews=True))
        before = self.fp()
        self.p['opening_skit']['required'] = True
        self.assertNotEqual(before,self.fp())
        self.assertTrue(self.stale())
        (self.root/'work/skit.json').unlink()
        self.assertIn('FILE_INVALID',self.errors('draft'))

    def test_disabled_skit_file_still_used_by_main_stays_dependency(self):
        self.f.f.skit(); self.custom()
        node = self.p['opening_skit']; node['required'] = False
        row = self.output(node['script']['path'])
        self.f.f.f.finalize()
        before = self.fp()
        target = self.root/row['path']; target.write_bytes(target.read_bytes()+b'\n')
        self.assertNotEqual(before,self.fp())
        self.assertTrue(self.stale())

    def test_disabled_skit_does_not_hide_main_cast_drift(self):
        self.f.f.skit(); self.p['opening_skit']['required'] = False
        self.f.f.f.finalize()
        before = self.fp()
        target=self.root/'work/cast.json'; target.write_bytes(target.read_bytes()+b'\n')
        self.assertNotEqual(before,self.fp())
        self.assertTrue(self.stale())

    def test_enabled_skit_source_and_page_still_invalidate(self):
        self.f.f.skit()
        self.f.f.f.finalize()
        before = self.fp()
        target=self.root/'work/skit.json'; target.write_bytes(target.read_bytes()+b'\n')
        self.assertNotEqual(before,self.fp())
        self.assertTrue(self.stale())
        before = self.fp()
        receipt=w.read_json(self.root/'reviews/skit-document.json')
        page=self.root/receipt['documents'][0]['render']['pages'][0]['path']
        page.write_bytes(page.read_bytes()+b'changed')
        self.assertNotEqual(before,self.fp())

    def test_v1127_new_full_project_keeps_skit_requirement(self):
        self.p['created_with_skill_version'] = '1.1.27'
        for node in (None, {'required':False}):
            with self.subTest(node=node):
                if node is None: self.p.pop('opening_skit',None)
                else: self.p['opening_skit']=node
                self.assertIn('OPENING_SKIT_REQUIRED',self.errors('analysis'))

    def test_new_template_uses_current_version(self):
        new=w.template('new','New project')
        self.assertEqual(new['created_with_skill_version'],'1.1.39')
        self.assertTrue(new['opening_skit']['required'])
        self.assertNotIn('opening_promo',new)

    def test_v1128_complete_project_cannot_disable_skit(self):
        self.p['created_with_skill_version']='1.1.28'
        for node in (None, {'required':False}):
            with self.subTest(node=node):
                if node is None:self.p.pop('opening_skit',None)
                else:self.p['opening_skit']=node
                self.assertIn('OPENING_SKIT_REQUIRED',self.errors('analysis'))

    def test_v1127_project_remains_readable_without_automatic_upgrade(self):
        self.shorts()
        self.p['created_with_skill_version']='1.1.27'
        before=copy.deepcopy(self.p)
        self.assertFalse(self.errors('draft'))
        self.assertEqual(self.p,before)

    def test_v1129_complete_project_keeps_required_skit(self):
        self.p['created_with_skill_version']='1.1.29'
        for node in (None, {'required':False}):
            with self.subTest(node=node):
                if node is None:self.p.pop('opening_skit',None)
                else:self.p['opening_skit']=node
                self.assertIn('OPENING_SKIT_REQUIRED',self.errors('analysis'))


if __name__ == '__main__':
    unittest.main()
