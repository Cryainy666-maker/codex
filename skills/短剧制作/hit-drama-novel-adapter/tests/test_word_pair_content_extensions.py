"""Source-bound front matter, role text and performance-direction regressions.

The fixture writes actual OOXML packages. Expected document strings are authored
independently of the checker's format helpers, so dropping or misclassifying
production information cannot be hidden by using the implementation as an oracle.
"""
import contextlib
import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from xml.sax.saxutils import escape
import zipfile

spec = importlib.util.spec_from_file_location(
    'word_pair_content_extensions',
    Path(__file__).resolve().parents[1] / 'scripts/check_word_pair.py')
pair = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pair)


class WordPairContentExtensionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.script = [{'episode': 1, 'title_es': 'La carta', 'title_zh': '那封信',
                        'scenes': [{'id': 'main', 'title_es': 'INT. CASA — DÍA',
                                    'title_zh': '内景·住宅·白天', 'beats': [
            {'type': 'action', 'es': 'Inés abre la carta.', 'zh': '伊内斯拆开信。'},
            {'type': 'vo', 'speaker': 'ines', 'es': 'Volví por mis cosas.',
             'zh': '我回来拿自己的东西。',
             'delivery_es': 'Recuerda (sin imitar VO): mira la carta.',
             'delivery_zh': '回忆（不模仿VO）：看着信。'},
            {'type': 'dialogue', 'speaker': 'damian', 'es': 'Te escucho.',
             'zh': '我听着。', 'delivery_es': 'Menciona VO: (habla al niño).',
             'delivery_zh': '提到VO：（对孩子说）。'},
            {'type': 'os', 'speaker': 'ines', 'es': 'No voy a volver.',
             'zh': '我不会回来。'}]}]}]
        self.cast = {'title_es': 'El regreso', 'title_zh': '归来',
                     'front_matter': [
                         {'id': 'version', 'es': 'Versión de trabajo 04.', 'zh': '工作版04。'},
                         {'id': 'world', 'es': 'Una ciudad ficticia junto al mar.', 'zh': '一座虚构的海滨城市。'}],
                     'characters': [
                         {'id': 'ines', 'es': 'Inés Valdés', 'zh': '伊内斯·巴尔德斯',
                          'role_es': 'Responsable: compras y suministros.', 'role_zh': '负责人：采购与物资。'},
                         {'id': 'damian', 'es': 'Damián Serrano', 'zh': '达米安·塞拉诺',
                          'role_es': 'Padre de Nico.', 'role_zh': '尼科的父亲。'}]}
        self.es = [
            ('DOC_TITLE', 'El regreso'),
            ('META_version', 'Versión de trabajo 04.'),
            ('META_world', 'Una ciudad ficticia junto al mar.'),
            ('CAST_ines', 'Inés Valdés — Responsable: compras y suministros.'),
            ('CAST_damian', 'Damián Serrano — Padre de Nico.'),
            ('EP01_TITLE', 'EPISODIO 01: La carta'),
            ('EP01_main_TITLE', 'INT. CASA — DÍA'),
            ('EP01_main_B001', 'Inés abre la carta.'),
            ('EP01_main_B002', 'Inés Valdés (VO) [Recuerda (sin imitar VO): mira la carta.]: Volví por mis cosas.'),
            ('EP01_main_B003', 'Damián Serrano [Menciona VO: (habla al niño).]: Te escucho.'),
            ('EP01_main_B004', 'Inés Valdés (OS): No voy a volver.')]
        self.bi = [
            ('DOC_TITLE', '归来'),
            ('META_version', '工作版04。'),
            ('META_world', '一座虚构的海滨城市。'),
            ('CAST_ines', '伊内斯·巴尔德斯-Inés Valdés — 负责人：采购与物资。'),
            ('CAST_damian', '达米安·塞拉诺-Damián Serrano — 尼科的父亲。'),
            ('EP01_TITLE', '第01集：那封信'),
            ('EP01_main_TITLE', '内景·住宅·白天'),
            ('EP01_main_B001', '伊内斯拆开信。'),
            ('EP01_main_B002', '伊内斯·巴尔德斯-Inés Valdés（VO） [回忆（不模仿VO）：看着信。]：Volví por mis cosas.\n中文：我回来拿自己的东西。'),
            ('EP01_main_B003', '达米安·塞拉诺-Damián Serrano [提到VO：（对孩子说）。]：Te escucho.\n中文：我听着。'),
            ('EP01_main_B004', '伊内斯·巴尔德斯-Inés Valdés（OS）：No voy a volver.\n中文：我不会回来。')]
        self.save_sources()
        self.write_pair()

    def tearDown(self):
        self.temp.cleanup()

    def save_sources(self):
        for name, value in (('script.json', self.script), ('cast.json', self.cast)):
            (self.root / name).write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')

    def write_docx(self, name, rows, extra=''):
        body = ''.join('<w:p><w:bookmarkStart w:id="%d" w:name="%s"/>'
                       '<w:r><w:t xml:space="preserve">%s</w:t></w:r>'
                       '<w:bookmarkEnd w:id="%d"/></w:p>' % (i, key, escape(text), i)
                       if key else '<w:p><w:r><w:t>' + escape(text) + '</w:t></w:r></w:p>'
                       for i, (key, text) in enumerate(rows))
        xml = '<w:document xmlns:w="' + pair.NS['w'] + '"><w:body>' + body + extra + '</w:body></w:document>'
        types = '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
        rels = '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'
        with zipfile.ZipFile(self.root / name, 'w') as archive:
            archive.writestr('[Content_Types].xml', types)
            archive.writestr('_rels/.rels', rels)
            archive.writestr('word/document.xml', xml)

    def write_pair(self):
        self.write_docx('es.docx', self.es)
        self.write_docx('bi.docx', self.bi)

    def check(self):
        return pair.check(self.root, 'script.json', 'cast.json', 'es.docx', 'bi.docx')

    def fail(self, code):
        result = self.check()
        self.assertEqual(result['status'], 'FAIL', result)
        self.assertTrue(any(code in error for error in result['errors']), result)
        return result

    def test_valid_two_languages_roles_and_directions_with_voice_words_colons_parentheses(self):
        result = self.check()
        self.assertEqual(result['status'], 'STRUCTURE_PASS', result)
        self.assertEqual(result['source_beats'], 4)
        self.assertEqual(result['speech_beats'], 3)
        self.assertEqual(result['counts']['characters'], 2)

    def test_old_valid_sources_without_new_optional_fields_stay_valid(self):
        del self.cast['front_matter']
        for person in self.cast['characters']:
            del person['role_es'], person['role_zh']
        for beat in self.script[0]['scenes'][0]['beats']:
            beat.pop('delivery_es', None)
            beat.pop('delivery_zh', None)
        self.es = [row for row in self.es if not row[0].startswith(('META_', 'CAST_'))]
        self.bi = [row for row in self.bi if not row[0].startswith(('META_', 'CAST_'))]
        self.es = [(k, 'Inés Valdés (VO): Volví por mis cosas.' if k.endswith('B002') else
                       'Damián Serrano: Te escucho.' if k.endswith('B003') else t) for k, t in self.es]
        self.bi = [(k, '伊内斯·巴尔德斯-Inés Valdés（VO）：Volví por mis cosas.中文：我回来拿自己的东西。' if k.endswith('B002') else
                       '达米安·塞拉诺-Damián Serrano：Te escucho.中文：我听着。' if k.endswith('B003') else t) for k, t in self.bi]
        self.save_sources()
        self.write_pair()
        self.assertEqual(self.check()['status'], 'STRUCTURE_PASS')

    def test_each_front_entry_required_in_each_document(self):
        for name, rows in (('es.docx', self.es), ('bi.docx', self.bi)):
            for key in ('META_version', 'META_world'):
                with self.subTest(name=name, key=key):
                    self.write_pair()
                    self.write_docx(name, [row for row in rows if row[0] != key])
                    self.fail('FRONT_MATTER_CONTENT:' + name + ':' + key)

    def test_front_wrong_value_or_language_cannot_pass_by_bookmark(self):
        for name, rows, text in (('es.docx', self.es, 'Otra versión.'),
                                 ('bi.docx', self.bi, 'Versión de trabajo 04.')):
            with self.subTest(name=name):
                self.write_pair()
                self.write_docx(name, [(k, text if k == 'META_version' else t) for k, t in rows])
                self.fail('FRONT_MATTER_CONTENT:' + name)

    def test_front_correct_text_without_bookmark_stays_unmapped(self):
        self.write_docx('es.docx', [(None if k == 'META_version' else k, t) for k, t in self.es])
        result = self.fail('UNMAPPED_PARAGRAPH')
        self.assertTrue(any('FRONT_MATTER_CONTENT:' in e for e in result['errors']))

    def test_unknown_meta_and_unmapped_keyword_text_are_not_whitelisted(self):
        for row, code in ((('META_unknown', 'Versión de trabajo 04.'), 'UNSUPPORTED_BOOKMARK'),
                          ((None, 'Personajes: Damián dice algo nuevo.'), 'UNMAPPED_PARAGRAPH')):
            with self.subTest(row=row):
                self.write_docx('es.docx', self.es + [row])
                self.fail(code)

    def test_front_entries_cannot_be_reordered_or_put_after_cast_or_episode(self):
        rows = copy.deepcopy(self.es)
        swapped = rows[:]
        swapped[1], swapped[2] = swapped[2], swapped[1]
        after_cast = [row for row in rows if row[0] != 'META_world']
        after_cast.insert(4, rows[2])
        after_episode = [row for row in rows if row[0] != 'META_world']
        after_episode.insert(6, rows[2])
        for value, code in ((swapped, 'FRONT_MATTER_SOURCE_ORDER'),
                            (after_cast, 'FRONT_MATTER_ORDER'), (after_episode, 'FRONT_MATTER_ORDER')):
            with self.subTest(code=code, rows=value):
                self.write_docx('es.docx', value)
                self.fail(code)

    def test_front_duplicate_ids_and_wrong_shapes_are_invalid_sources(self):
        original = copy.deepcopy(self.cast)
        for value, code in ((None, 'FRONT_MATTER_ARRAY'), ({}, 'FRONT_MATTER_ARRAY'),
                            ([None], 'FRONT_MATTER_ID'),
                            ([{'id': '1bad', 'es': 'Hola', 'zh': '你好'}], 'FRONT_MATTER_ID'),
                            ([original['front_matter'][0]] * 2, 'DUPLICATE_FRONT_MATTER_ID'),
                            ([{'id': 'a' * 36, 'es': 'Hola', 'zh': '你好'}], 'FRONT_MATTER_BOOKMARK_TOO_LONG')):
            with self.subTest(value=value):
                self.cast = copy.deepcopy(original)
                self.cast['front_matter'] = value
                self.save_sources()
                self.fail(code)

    def test_front_both_languages_nonempty_and_real_strings(self):
        original = copy.deepcopy(self.cast)
        for language in ('es', 'zh'):
            for value in ('', ' \t\n', '\u200b', None, 3, []):
                with self.subTest(language=language, value=value):
                    self.cast = copy.deepcopy(original)
                    self.cast['front_matter'][0][language] = value
                    self.save_sources()
                    self.fail('FRONT_MATTER_LANGUAGE_FIELDS')
        self.cast = copy.deepcopy(original)
        del self.cast['front_matter'][0]['zh']
        self.save_sources()
        self.fail('FRONT_MATTER_LANGUAGE_FIELDS')

    def test_front_bookmark_length_40_is_supported_and_empty_array_is_optional(self):
        identity = 'a' * 35
        self.cast['front_matter'][0]['id'] = identity
        self.es = [('META_' + identity if k == 'META_version' else k, t) for k, t in self.es]
        self.bi = [('META_' + identity if k == 'META_version' else k, t) for k, t in self.bi]
        self.save_sources()
        self.write_pair()
        self.assertEqual(self.check()['status'], 'STRUCTURE_PASS')
        self.cast['front_matter'] = []
        self.es = [row for row in self.es if not row[0].startswith('META_')]
        self.bi = [row for row in self.bi if not row[0].startswith('META_')]
        self.save_sources()
        self.write_pair()
        self.assertEqual(self.check()['status'], 'STRUCTURE_PASS')

    def test_declared_roles_require_complete_cast_table_in_each_document(self):
        for name, rows in (('es.docx', self.es), ('bi.docx', self.bi)):
            for omitted in ({'CAST_ines'}, {'CAST_ines', 'CAST_damian'}):
                with self.subTest(name=name, omitted=omitted):
                    self.write_pair()
                    self.write_docx(name, [row for row in rows if row[0] not in omitted])
                    self.fail('CAST_COVERAGE:' + name)

    def test_role_omitted_wrong_value_or_wrong_language_fails(self):
        for name, rows, text in (('es.docx', self.es, 'Inés Valdés'),
                                 ('es.docx', self.es, 'Inés Valdés — Otra profesión.'),
                                 ('bi.docx', self.bi, '伊内斯·巴尔德斯-Inés Valdés — Responsable: compras y suministros.')):
            with self.subTest(name=name, text=text):
                self.write_pair()
                self.write_docx(name, [(k, text if k == 'CAST_ines' else t) for k, t in rows])
                self.fail('CAST_NAME:' + name + ':ines')

    def test_role_fields_are_optional_but_paired_nonempty(self):
        original = copy.deepcopy(self.cast)
        for language in ('es', 'zh'):
            for value in ('', '  ', None, False, [], '\u200d'):
                with self.subTest(language=language, value=value):
                    self.cast = copy.deepcopy(original)
                    self.cast['characters'][0]['role_' + language] = value
                    self.save_sources()
                    self.fail('ROLE_LANGUAGE_FIELDS')
            self.cast = copy.deepcopy(original)
            del self.cast['characters'][0]['role_' + language]
            self.save_sources()
            self.fail('ROLE_LANGUAGE_FIELDS')

    def test_mixed_optional_roles_still_require_every_character(self):
        del self.cast['characters'][1]['role_es'], self.cast['characters'][1]['role_zh']
        self.es = [(k, 'Damián Serrano' if k == 'CAST_damian' else t) for k, t in self.es]
        self.bi = [(k, '达米安·塞拉诺-Damián Serrano' if k == 'CAST_damian' else t) for k, t in self.bi]
        self.save_sources()
        self.write_pair()
        self.assertEqual(self.check()['status'], 'STRUCTURE_PASS')
        self.write_docx('es.docx', [row for row in self.es if row[0] != 'CAST_damian'])
        self.fail('CAST_COVERAGE')

    def test_every_declared_direction_must_be_preserved_in_each_language(self):
        for name, rows, old in (('es.docx', self.es, ' [Recuerda (sin imitar VO): mira la carta.]'),
                                ('bi.docx', self.bi, ' [回忆（不模仿VO）：看着信。]')):
            for replacement in ('', ' [Otra indicación.]'):
                with self.subTest(name=name, replacement=replacement):
                    self.write_pair()
                    self.write_docx(name, [(k, t.replace(old, replacement)) for k, t in rows])
                    self.fail('CONTENT:' + name + ':EP01_main_B002')

    def test_wrong_language_direction_and_unannounced_extra_direction_fail(self):
        self.write_docx('bi.docx', [(k, t.replace('[回忆（不模仿VO）：看着信。]',
                                                '[Recuerda (sin imitar VO): mira la carta.]')) for k, t in self.bi])
        self.fail('CONTENT:bi.docx:EP01_main_B002')
        self.write_pair()
        beat = self.script[0]['scenes'][0]['beats'][1]
        del beat['delivery_es'], beat['delivery_zh']
        self.save_sources()
        self.fail('CONTENT:es.docx:EP01_main_B002')

    def test_directions_cannot_masquerade_as_voice_kind(self):
        for old, new in (('(VO) [', '(OS) ['), ('(VO) [', '[')):
            with self.subTest(new=new):
                self.write_docx('es.docx', [(k, t.replace(old, new)) for k, t in self.es])
                self.fail('VOICE_KIND:es.docx:EP01_main_B002')
        self.write_docx('es.docx', [(k, t.replace('Damián Serrano [', 'Damián Serrano (VO) [')) for k, t in self.es])
        self.fail('VOICE_KIND:es.docx:EP01_main_B003')

    def test_source_direction_words_vo_and_os_are_not_voice_markers(self):
        beat = self.script[0]['scenes'][0]['beats'][2]
        beat.update(delivery_es='VO (OS): sigue hablando.', delivery_zh='VO（OS）：继续说。')
        self.es = [(k, t.replace('Menciona VO: (habla al niño).', 'VO (OS): sigue hablando.')) for k, t in self.es]
        self.bi = [(k, t.replace('提到VO：（对孩子说）。', 'VO（OS）：继续说。')) for k, t in self.bi]
        self.save_sources()
        self.write_pair()
        self.assertEqual(self.check()['status'], 'STRUCTURE_PASS')

    def test_legacy_round_parenthesis_direction_is_not_silently_accepted(self):
        self.write_docx('es.docx', [(k, t.replace('[Recuerda (sin imitar VO): mira la carta.]',
                                                '(Recuerda (sin imitar VO): mira la carta.)')) for k, t in self.es])
        self.fail('CONTENT:es.docx:EP01_main_B002')

    def test_direction_fields_are_paired_nonempty_strings(self):
        original = copy.deepcopy(self.script)
        for language in ('es', 'zh'):
            for value in ('', ' \n', None, True, [], '\ufeff'):
                with self.subTest(language=language, value=value):
                    self.script = copy.deepcopy(original)
                    self.script[0]['scenes'][0]['beats'][1]['delivery_' + language] = value
                    self.save_sources()
                    self.fail('DELIVERY_LANGUAGE_FIELDS')
            self.script = copy.deepcopy(original)
            del self.script[0]['scenes'][0]['beats'][1]['delivery_' + language]
            self.save_sources()
            self.fail('DELIVERY_LANGUAGE_FIELDS')

    def test_action_cannot_hide_directions_in_ignored_optional_fields(self):
        self.script[0]['scenes'][0]['beats'][0].update(delivery_es='Mira la puerta.', delivery_zh='看门。')
        self.save_sources()
        self.fail('ACTION_DELIVERY')

    def test_extended_inputs_remain_read_only_and_report_safety_is_unchanged(self):
        files = ('script.json', 'cast.json', 'es.docx', 'bi.docx')
        before = {name: (self.root / name).read_bytes() for name in files}
        self.assertEqual(self.check()['status'], 'STRUCTURE_PASS')
        os.link(self.root / 'cast.json', self.root / 'alias.json')
        (self.root / 'existing.json').write_bytes(b'keep previous report')
        for report in ('cast.json', 'alias.json', 'existing.json', '../outside.json'):
            with self.subTest(report=report):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    status = pair.main(['--root', str(self.root), '--script', 'script.json', '--cast', 'cast.json',
                                        '--spanish', 'es.docx', '--bilingual', 'bi.docx', '--report', report])
                self.assertEqual(status, 2, output.getvalue())
                self.assertEqual(json.loads(output.getvalue())['status'], 'FAIL')
                for name in files:
                    self.assertEqual((self.root / name).read_bytes(), before[name])
                self.assertEqual((self.root / 'existing.json').read_bytes(), b'keep previous report')

    def test_metadata_extensions_do_not_admit_unknown_ooxml_containers(self):
        self.write_docx('es.docx', self.es, '<w:altChunk/>')
        self.fail('UNSUPPORTED_DOCX_CONTAINER')


if __name__ == '__main__':
    unittest.main()
