"""Regression cases use real OOXML ranges and malformed source structures."""
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from xml.sax.saxutils import escape
import zipfile

spec = importlib.util.spec_from_file_location('word_pair_regression_module', Path(__file__).resolve().parents[1] / 'scripts/check_word_pair.py')
pair = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pair)


class WordPairRegressionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.script = [{'episode': 1, 'scenes': [{'id': 'EP01-S01', 'beats': [
            {'type': 'action', 'es': 'Inés abre la puerta.', 'zh': '伊内斯打开门。'},
            {'type': 'vo', 'speaker': 'ines', 'es': 'Volví por mis cosas.', 'zh': '我回来拿自己的东西。'}]}]}]
        self.cast = {'characters': [{'id': 'ines', 'es': 'Inés Valdés', 'zh': '伊内斯·巴尔德斯'}]}
        self.es = ['Inés abre la puerta.', 'Inés Valdés (VO): Volví por mis cosas.']
        self.bi = ['伊内斯打开门。', '伊内斯·巴尔德斯-Inés Valdés（VO）：Volví por mis cosas.中文：我回来拿自己的东西。']
        self.keys = ['EP01_EP01_S01_B001', 'EP01_EP01_S01_B002']
        self.save_sources()
        self.write_pair()

    def tearDown(self):
        self.temp.cleanup()

    def save_sources(self):
        for name, value in (('script.json', self.script), ('cast.json', self.cast)):
            (self.root / name).write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')

    def paragraph(self, text, key=None, identity=0):
        start = '<w:bookmarkStart w:id="%d" w:name="%s"/>' % (identity, key) if key else ''
        end = '<w:bookmarkEnd w:id="%d"/>' % identity if key else ''
        return '<w:p>' + start + '<w:r><w:t>' + escape(text) + '</w:t></w:r>' + end + '</w:p>'

    def body(self, bilingual=False):
        values = self.bi if bilingual else self.es
        return self.paragraph('第01集' if bilingual else 'EPISODIO 01') + ''.join(
            self.paragraph(text, key, identity) for identity, (key, text) in enumerate(zip(self.keys, values)))

    def relationships(self, target='word/document.xml', mode=None, strict=False, extra=''):
        kind = ('http://purl.oclc.org/ooxml/officeDocument/relationships/officeDocument' if strict else
                'http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument')
        mode_attr = ' TargetMode="' + escape(mode) + '"' if mode is not None else ''
        return '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="' + kind + '" Target="' + escape(target) + '"' + mode_attr + '/>' + extra + '</Relationships>'

    def write_docx(self, name, body, extra_parts=None, rels=True):
        xml = '<w:document xmlns:w="' + pair.NS['w'] + '"><w:body>' + body + '</w:body></w:document>'
        types = '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
        with zipfile.ZipFile(self.root / name, 'w') as archive:
            archive.writestr('[Content_Types].xml', types)
            archive.writestr('word/document.xml', xml)
            if rels is not None:
                archive.writestr('_rels/.rels', self.relationships() if rels is True else rels)
            for part, content in (extra_parts or {}).items():
                archive.writestr(part, content)

    def write_pair(self):
        self.write_docx('es.docx', self.body())
        self.write_docx('bi.docx', self.body(True))

    def check(self):
        return pair.check(self.root, 'script.json', 'cast.json', 'es.docx', 'bi.docx')

    def assert_failure(self, code):
        result = self.check()
        self.assertEqual(result['status'], 'FAIL', result)
        self.assertTrue(any(code in error for error in result['errors']), result)
        return result

    def cli(self, report):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = pair.main(['--root', str(self.root), '--script', 'script.json', '--cast', 'cast.json',
                                '--spanish', 'es.docx', '--bilingual', 'bi.docx', '--report', report])
        return status, json.loads(output.getvalue())

    def test_report_rejects_each_input_and_preserves_bytes(self):
        for name in ('script.json', 'cast.json', 'es.docx', 'bi.docx'):
            with self.subTest(name=name):
                before = (self.root / name).read_bytes()
                status, result = self.cli(name)
                self.assertEqual(status, 2)
                self.assertIn('REPORT_OVERLAPS_INPUT', result['errors'][0])
                self.assertEqual((self.root / name).read_bytes(), before)

    def test_package_relationships_missing_is_not_a_docx(self):
        self.write_docx('es.docx', self.body(), rels=None)
        self.assert_failure('DOCX_PACKAGE_RELATIONSHIPS_MISSING_OR_DUPLICATE')

    def test_package_relationships_wrong_xml_root_is_rejected(self):
        self.write_docx('es.docx', self.body(), rels='<Relationships/>')
        self.assert_failure('DOCX_PACKAGE_RELATIONSHIPS_ROOT')

    def test_package_relationships_nested_relationship_is_rejected(self):
        rels = self.relationships().replace('/></Relationships>', '><Relationship Id="hidden"/></Relationship></Relationships>')
        self.write_docx('es.docx', self.body(), rels=rels)
        self.assert_failure('DOCX_PACKAGE_RELATIONSHIP_ELEMENT')

    def test_package_relationships_required_fields_are_validated(self):
        self.write_docx('es.docx', self.body(), rels=self.relationships().replace('Target="word/document.xml"', 'Target=""'))
        self.assert_failure('DOCX_PACKAGE_RELATIONSHIP_REQUIRED_FIELDS')

    def test_package_relationships_external_main_is_rejected(self):
        self.write_docx('es.docx', self.body(), rels=self.relationships(mode='External'))
        self.assert_failure('DOCX_OFFICE_DOCUMENT_RELATIONSHIP_EXTERNAL')

    def test_package_relationships_wrong_target_is_rejected(self):
        self.write_docx('es.docx', self.body(), rels=self.relationships(target='word/other.xml'))
        self.assert_failure('DOCX_OFFICE_DOCUMENT_RELATIONSHIP_TARGET')

    def test_package_relationships_duplicate_main_is_rejected(self):
        extra = '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        self.write_docx('es.docx', self.body(), rels=self.relationships(extra=extra))
        self.assert_failure('DOCX_OFFICE_DOCUMENT_RELATIONSHIP_COUNT')

    def test_package_relationships_duplicate_ids_is_rejected(self):
        extra = '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        self.write_docx('es.docx', self.body(), rels=self.relationships(extra=extra))
        self.assert_failure('DOCX_PACKAGE_RELATIONSHIP_ID')

    def test_package_relationships_uri_target_is_rejected(self):
        for target in ('https://example.org/word/document.xml', '//host/word/document.xml',
                       'file:///word/document.xml', 'word/document.xml?other=1', 'word/document.xml#part'):
            with self.subTest(target=target):
                self.write_docx('es.docx', self.body(), rels=self.relationships(target=target))
                self.assert_failure('DOCX_OFFICE_DOCUMENT_RELATIONSHIP_URI')

    def test_package_relationships_traversal_is_rejected(self):
        for target in ('../word/document.xml', '/../../word/document.xml', '%2e%2e/word/document.xml'):
            with self.subTest(target=target):
                self.write_docx('es.docx', self.body(), rels=self.relationships(target=target))
                self.assert_failure('DOCX_OFFICE_DOCUMENT_RELATIONSHIP_TRAVERSAL')

    def test_package_relationships_transition_and_strict_internal_targets(self):
        for strict in (False, True):
            for target in ('word/document.xml', './word/document.xml', '/word/document.xml', 'word/../word/document.xml'):
                with self.subTest(strict=strict, target=target):
                    self.write_docx('es.docx', self.body(), rels=self.relationships(target=target, mode='Internal', strict=strict))
                    result = self.check()
                    self.assertEqual(result['status'], 'STRUCTURE_PASS', result)
                    with zipfile.ZipFile(self.root / 'es.docx') as archive:
                        self.assertEqual(pair.validate_main_relationship(archive), 'word/document.xml')

    def test_report_rejects_normalized_same_path(self):
        before = (self.root / 'es.docx').read_bytes()
        status, result = self.cli('./es.docx')
        self.assertEqual(status, 2)
        self.assertIn('REPORT_OVERLAPS_INPUT', result['errors'][0])
        self.assertEqual((self.root / 'es.docx').read_bytes(), before)

    def test_report_rejects_hardlink_input_alias(self):
        os.link(self.root / 'es.docx', self.root / 'alias.json')
        before = (self.root / 'es.docx').read_bytes()
        status, result = self.cli('alias.json')
        self.assertEqual(status, 2)
        self.assertIn('REPORT_OVERLAPS_INPUT', result['errors'][0])
        self.assertEqual((self.root / 'es.docx').read_bytes(), before)

    def test_report_rejects_existing_unrelated_file(self):
        (self.root / 'report.json').write_bytes(b'previous report')
        status, result = self.cli('report.json')
        self.assertEqual(status, 2)
        self.assertIn('REPORT_ALREADY_EXISTS', result['errors'][0])
        self.assertEqual((self.root / 'report.json').read_bytes(), b'previous report')

    def test_report_exclusive_create_and_hashes_are_real(self):
        status, result = self.cli('reports/first.json')
        self.assertEqual(status, 0, result)
        self.assertEqual(result, json.loads((self.root / 'reports/first.json').read_text(encoding='utf-8')))
        for role, name in (('script', 'script.json'), ('cast', 'cast.json')):
            self.assertEqual(result['inputs'][role], {'path': name, 'sha256': hashlib.sha256((self.root / name).read_bytes()).hexdigest()})
        for document in result['documents']:
            self.assertEqual(document['sha256'], hashlib.sha256((self.root / document['path']).read_bytes()).hexdigest())
        self.assertEqual(result['counts'], {'episodes': 1, 'scenes': 1, 'source_beats': 2, 'speech_beats': 1, 'characters': 1})

    def test_bookmark_range_around_wrong_content_is_not_whole_paragraph(self):
        key = self.keys[0]
        paragraph = '<w:p><w:r><w:t>Inés abre la puerta.</w:t></w:r><w:bookmarkStart w:id="0" w:name="' + key + '"/><w:r><w:t>Wrong text</w:t></w:r><w:bookmarkEnd w:id="0"/></w:p>'
        self.write_docx('es.docx', self.paragraph('EPISODIO 01') + paragraph + self.paragraph(self.es[1], self.keys[1], 1))
        self.assert_failure('BOOKMARK_NOT_WHOLE_PARAGRAPH')

    def test_early_bookmark_end_does_not_claim_later_text(self):
        paragraph = '<w:p><w:bookmarkStart w:id="0" w:name="' + self.keys[0] + '"/><w:r><w:t>Inés</w:t></w:r><w:bookmarkEnd w:id="0"/><w:r><w:t> abre la puerta.</w:t></w:r></w:p>'
        self.write_docx('es.docx', self.paragraph('EPISODIO 01') + paragraph + self.paragraph(self.es[1], self.keys[1], 1))
        self.assert_failure('BOOKMARK_NOT_WHOLE_PARAGRAPH')

    def test_cross_paragraph_bookmark_rejected(self):
        body = self.paragraph('EPISODIO 01') + '<w:p><w:bookmarkStart w:id="0" w:name="' + self.keys[0] + '"/><w:r><w:t>Inés abre</w:t></w:r></w:p><w:p><w:r><w:t> la puerta.</w:t></w:r><w:bookmarkEnd w:id="0"/></w:p>'
        self.write_docx('es.docx', body)
        self.assert_failure('CROSS_PARAGRAPH_BOOKMARK')

    def test_unclosed_bookmark_is_rejected(self):
        self.write_docx('es.docx', self.body().replace('<w:bookmarkEnd w:id="0"/>', ''))
        self.assert_failure('UNMATCHED_BOOKMARK_START')

    def test_multiple_beats_in_one_paragraph_rejected(self):
        paragraph = '<w:p><w:bookmarkStart w:id="0" w:name="' + self.keys[0] + '"/><w:bookmarkStart w:id="1" w:name="' + self.keys[1] + '"/><w:r><w:t>' + self.es[0] + '</w:t></w:r><w:bookmarkEnd w:id="1"/><w:bookmarkEnd w:id="0"/></w:p>'
        self.write_docx('es.docx', self.paragraph('EPISODIO 01') + paragraph)
        self.assert_failure('MULTIPLE_CONTENT_BOOKMARKS')

    def test_valid_beats_in_table_are_checked_in_order(self):
        self.write_docx('es.docx', '<w:tbl><w:tr><w:tc>' + self.body() + '</w:tc></w:tr></w:tbl>')
        result = self.check()
        self.assertEqual(result['status'], 'STRUCTURE_PASS', result)
        paragraphs, bookmarks, order = pair.read_docx(self.root / 'es.docx')
        self.assertEqual(paragraphs[1:], self.es)
        self.assertEqual(order, self.keys)
        self.assertEqual(bookmarks[self.keys[0]], self.es[0])

    def test_chinese_in_table_cannot_be_ignored(self):
        self.write_docx('es.docx', self.body() + '<w:tbl><w:tr><w:tc>' + self.paragraph('不可遗漏') + '</w:tc></w:tr></w:tbl>')
        result = self.assert_failure('CHINESE_IN_SPANISH')
        self.assertTrue(any('UNMAPPED_PARAGRAPH' in error for error in result['errors']))

    def test_content_control_paragraphs_are_checked(self):
        self.write_docx('es.docx', '<w:sdt><w:sdtPr/><w:sdtContent>' + self.body() + '</w:sdtContent></w:sdt>')
        self.assertEqual(self.check()['status'], 'STRUCTURE_PASS')

    def test_extra_spanish_dialogue_outside_bookmarks_fails(self):
        self.write_docx('es.docx', self.body() + self.paragraph('Inés Valdés: Voy a vengarme.'))
        self.assert_failure('UNMAPPED_PARAGRAPH')

    def test_extra_text_inside_valid_beat_fails(self):
        self.es[1] += ' Voy a vengarme.'
        self.write_pair()
        self.assert_failure('CONTENT:es.docx')

    def test_fake_heading_keyword_does_not_whitelist_text(self):
        self.write_docx('es.docx', self.body() + self.paragraph('EPISODIO 01: Voy a vengarme.'))
        self.assert_failure('UNMAPPED_PARAGRAPH')

    def test_unknown_source_unbound_bookmark_fails(self):
        self.write_docx('es.docx', self.body() + self.paragraph('Otra escena.', 'EXTRA_NOTE', 9))
        self.assert_failure('UNSUPPORTED_BOOKMARK')

    def test_textbox_fails_explicitly(self):
        self.write_docx('es.docx', self.body() + '<w:p><w:r><w:pict><w:txbxContent>' + self.paragraph('Texto oculto') + '</w:txbxContent></w:pict></w:r></w:p>')
        self.assert_failure('UNSUPPORTED_DOCX_INLINE')

    def test_altchunk_fails_explicitly(self):
        self.write_docx('es.docx', self.body() + '<w:altChunk/>')
        self.assert_failure('UNSUPPORTED_DOCX_CONTAINER')

    def test_tracked_change_fails_explicitly(self):
        self.write_docx('es.docx', self.body() + '<w:p><w:ins><w:r><w:t>Texto extra</w:t></w:r></w:ins></w:p>')
        self.assert_failure('UNSUPPORTED_DOCX_INLINE')

    def test_header_text_fails_explicitly(self):
        header = '<w:hdr xmlns:w="' + pair.NS['w'] + '">' + self.paragraph('中文页眉') + '</w:hdr>'
        self.write_docx('es.docx', self.body(), {'word/header1.xml': header})
        self.assert_failure('UNSUPPORTED_DOCX_PART_TEXT')

    def test_header_drawing_text_fails_explicitly(self):
        header = '<w:hdr xmlns:w="' + pair.NS['w'] + '" xmlns:a="urn:drawing"><a:t>不能漏查</a:t></w:hdr>'
        self.write_docx('es.docx', self.body(), {'word/header1.xml': header})
        self.assert_failure('UNSUPPORTED_DOCX_PART_TEXT')

    def test_reused_bookmark_xml_id_is_invalid(self):
        body = self.paragraph('EPISODIO 01') + self.paragraph(self.es[0], self.keys[0], 0)
        body += self.paragraph(self.es[1], self.keys[1], 0)
        self.write_docx('es.docx', body)
        self.assert_failure('INVALID_OR_DUPLICATE_BOOKMARK')

    def test_dialogue_cannot_keep_voiceover_marker(self):
        self.script[0]['scenes'][0]['beats'][1]['type'] = 'dialogue'
        self.save_sources()
        self.assert_failure('VOICE_KIND')

    def test_voiceover_cannot_lose_marker(self):
        self.es[1] = self.es[1].replace('(VO)', '')
        self.write_pair()
        self.assert_failure('VOICE_KIND:es.docx')

    def test_os_cannot_keep_voiceover_marker(self):
        self.script[0]['scenes'][0]['beats'][1]['type'] = 'os'
        self.save_sources()
        self.assert_failure('VOICE_KIND')

    def test_valid_os_both_documents(self):
        self.script[0]['scenes'][0]['beats'][1]['type'] = 'os'
        self.es[1] = self.es[1].replace('(VO)', '(OS)')
        self.bi[1] = self.bi[1].replace('（VO）', '（OS）')
        self.save_sources()
        self.write_pair()
        self.assertEqual(self.check()['status'], 'STRUCTURE_PASS')

    def test_valid_dialogue_both_documents(self):
        self.script[0]['scenes'][0]['beats'][1]['type'] = 'dialogue'
        self.es[1] = self.es[1].replace('(VO)', '')
        self.bi[1] = self.bi[1].replace('（VO）', '')
        self.save_sources()
        self.write_pair()
        self.assertEqual(self.check()['status'], 'STRUCTURE_PASS')

    def test_zero_episodes_fails(self):
        self.script = []
        self.save_sources()
        self.assert_failure('SCRIPT_EPISODES_NONEMPTY_ARRAY')

    def test_zero_scenes_fails(self):
        self.script[0]['scenes'] = []
        self.save_sources()
        self.assert_failure('EPISODE_SCENES_NONEMPTY_ARRAY')

    def test_zero_beats_fails(self):
        self.script[0]['scenes'][0]['beats'] = []
        self.save_sources()
        self.assert_failure('SCENE_BEATS_NONEMPTY_ARRAY')

    def test_duplicate_cast_id_fails(self):
        self.cast['characters'].append({'id': 'ines', 'es': 'Otra Persona', 'zh': '另一个人'})
        self.save_sources()
        self.assert_failure('DUPLICATE_CAST_ID')

    def test_empty_cast_names_fail(self):
        for language in ('es', 'zh'):
            with self.subTest(language=language):
                original = self.cast['characters'][0][language]
                self.cast['characters'][0][language] = '  '
                self.save_sources()
                self.assert_failure('CAST_NONEMPTY_NAMES')
                self.cast['characters'][0][language] = original

    def test_action_only_allows_no_cast(self):
        self.script[0]['scenes'][0]['beats'] = self.script[0]['scenes'][0]['beats'][:1]
        self.cast['characters'] = []
        self.save_sources()
        self.write_docx('es.docx', self.paragraph('EPISODIO 01') + self.paragraph(self.es[0], self.keys[0]))
        self.write_docx('bi.docx', self.paragraph('第01集') + self.paragraph(self.bi[0], self.keys[0]))
        self.assertEqual(self.check()['status'], 'STRUCTURE_PASS')

    def test_boolean_episode_number_is_invalid(self):
        self.script[0]['episode'] = True
        self.save_sources()
        self.assert_failure('EPISODE_ID')

    def test_malformed_schema_shapes_produce_structured_errors(self):
        valid_script, valid_cast = copy.deepcopy(self.script), copy.deepcopy(self.cast)
        cases = [('script', {}), ('script', [None]), ('cast', []), ('cast', {'characters': [None]}),
                 ('cast', {'characters': [{'id': [], 'es': 'Inés', 'zh': '伊内斯'}]})]
        for which, value in cases:
            with self.subTest(which=which, value=value):
                self.script, self.cast = copy.deepcopy(valid_script), copy.deepcopy(valid_cast)
                if which == 'script':
                    self.script = value
                else:
                    self.cast = value
                self.save_sources()
                result = self.check()
                self.assertEqual(result['status'], 'FAIL')
                self.assertTrue(result['errors'][0].startswith('INPUT_ERROR:'))

    def test_real_source_bound_metadata_and_role_table(self):
        self.cast.update(title_es='El regreso', title_zh='归来')
        self.script[0].update(title_es='La puerta', title_zh='那扇门')
        self.script[0]['scenes'][0].update(title_es='INT. CASA - DÍA', title_zh='内景·住宅·白天')
        self.save_sources()
        for name, bilingual in (('es.docx', False), ('bi.docx', True)):
            texts = self.bi if bilingual else self.es
            title = '归来' if bilingual else 'El regreso'
            cast = '伊内斯·巴尔德斯-Inés Valdés' if bilingual else 'Inés Valdés'
            episode = '第01集：那扇门' if bilingual else 'EPISODIO 01: La puerta'
            scene = '内景·住宅·白天' if bilingual else 'INT. CASA - DÍA'
            body = self.paragraph(title, 'DOC_TITLE', 8) + '<w:tbl><w:tr><w:tc>' + self.paragraph(cast, 'CAST_ines', 7) + '</w:tc></w:tr></w:tbl>'
            body += self.paragraph(episode, 'EP01_TITLE', 6) + self.paragraph(scene, 'EP01_EP01_S01_TITLE', 5)
            body += ''.join(self.paragraph(text, key, identity) for identity, (key, text) in enumerate(zip(self.keys, texts)))
            self.write_docx(name, body)
        self.assertEqual(self.check()['status'], 'STRUCTURE_PASS', self.check())

    def test_role_table_exact_names_checked(self):
        body = self.paragraph('Another Name', 'CAST_ines', 5) + self.body()
        self.write_docx('es.docx', body)
        self.assert_failure('CAST_NAME:es.docx')

    def test_scene_title_must_be_declared_and_complete(self):
        self.write_docx('es.docx', self.paragraph('INT. CASA - DÍA', 'EP01_EP01_S01_TITLE', 5) + self.body())
        self.assert_failure('UNSUPPORTED_BOOKMARK')

    def test_declared_scene_title_cannot_be_omitted(self):
        self.script[0]['scenes'][0].update(title_es='INT. CASA - DÍA', title_zh='内景·住宅·白天')
        self.save_sources()
        self.assert_failure('SCENE_TITLE:')

    def test_duplicate_episode_title_does_not_smuggle_text(self):
        self.write_docx('es.docx', self.body() + self.paragraph('EPISODIO 01'))
        self.assert_failure('DUPLICATE_CONTENT')

    def test_episode_title_cannot_follow_its_beats(self):
        body = ''.join(self.paragraph(text, key, identity) for identity, (key, text) in enumerate(zip(self.keys, self.es)))
        self.write_docx('es.docx', body + self.paragraph('EPISODIO 01'))
        self.assert_failure('EPISODE_TITLE_ORDER')

    def test_second_scene_heading_cannot_precede_first_scene(self):
        second = {'id': 'EP01-S02', 'title_es': 'INT. SALA - NOCHE', 'title_zh': '内景·客厅·夜晚',
                  'beats': [{'type': 'action', 'es': 'La luz se apaga.', 'zh': '灯熄灭了。'}]}
        self.script[0]['scenes'].append(second)
        self.save_sources()
        for name, bilingual in (('es.docx', False), ('bi.docx', True)):
            wrong_heading = self.paragraph(second['title_zh'] if bilingual else second['title_es'], 'EP01_EP01_S02_TITLE', 8)
            body = self.paragraph('第01集' if bilingual else 'EPISODIO 01') + wrong_heading
            values = self.bi if bilingual else self.es
            body += ''.join(self.paragraph(text, key, i) for i, (key, text) in enumerate(zip(self.keys, values)))
            body += self.paragraph(second['beats'][0]['zh'] if bilingual else second['beats'][0]['es'], 'EP01_EP01_S02_B001', 9)
            self.write_docx(name, body)
        self.assert_failure('SCENE_TITLE_ORDER')

    def test_doc_title_cannot_be_undeclared(self):
        self.write_docx('es.docx', self.paragraph('Whatever', 'DOC_TITLE', 5) + self.body())
        self.assert_failure('UNDECLARED_DOCUMENT_TITLE')

    def test_json_invalid_utf8_is_structured(self):
        (self.root / 'script.json').write_bytes(b'\xff')
        result = self.check()
        self.assertEqual(result['status'], 'FAIL')
        self.assertTrue(result['errors'][0].startswith('INPUT_ERROR:'))


if __name__ == '__main__':
    unittest.main()
