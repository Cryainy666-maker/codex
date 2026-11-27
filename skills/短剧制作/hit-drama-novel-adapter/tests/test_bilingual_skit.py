"""One actual DOCX, independent fixture strings, and strict shared body checks."""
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
    'bilingual_skit_pair', Path(__file__).resolve().parents[1] / 'scripts/check_word_pair.py')
pair = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pair)


class BilingualSkitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.script = [{'episode': 1, 'scenes': [{'id': 'main', 'beats': [
            {'type': 'action', 'es': 'Inés esconde una cuchara.', 'zh': '伊内斯藏起一把勺子。'},
            {'type': 'vo', 'speaker': 'ines', 'es': 'Tengo un plan.', 'zh': '我有个计划。',
             'delivery_es': 'Susurra (sin imitar OS): sonríe.', 'delivery_zh': '低语（不模仿OS）：微笑。'},
            {'type': 'dialogue', 'speaker': 'ines', 'es': '¿Quién quiere sopa?', 'zh': '谁想喝汤？'},
            {'type': 'os', 'speaker': 'ines', 'es': '¡Espera!', 'zh': '等一下！'}]}]}]
        self.cast = {'characters': [{'id': 'ines', 'es': 'Inés', 'zh': '伊内斯'}]}
        self.rows = [
            ('EP01_TITLE', '独立小剧场'),
            ('EP01_main_B001', '伊内斯藏起一把勺子。'),
            ('EP01_main_B002', '伊内斯-Inés（VO）[低语（不模仿OS）：微笑。]：Tengo un plan.中文：我有个计划。'),
            ('EP01_main_B003', '伊内斯-Inés：¿Quién quiere sopa?中文：谁想喝汤？'),
            ('EP01_main_B004', '伊内斯-Inés（OS）：¡Espera!中文：等一下！')]
        self.save_sources()
        self.write_docx()

    def tearDown(self):
        self.temp.cleanup()

    def save_sources(self):
        for name, value in (('skit.json', self.script), ('cast.json', self.cast)):
            (self.root / name).write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')

    def paragraph(self, key, text, identity):
        start = '<w:bookmarkStart w:id="%d" w:name="%s"/>' % (identity, key) if key else ''
        end = '<w:bookmarkEnd w:id="%d"/>' % identity if key else ''
        return '<w:p>' + start + '<w:r><w:t>' + escape(text) + '</w:t></w:r>' + end + '</w:p>'

    def write_docx(self, rows=None, extra='', body=None):
        if rows is None:
            rows = self.rows
        if body is None:
            body = ''.join(self.paragraph(key, text, i) for i, (key, text) in enumerate(rows))
        xml = '<w:document xmlns:w="' + pair.NS['w'] + '"><w:body>' + body + extra + '</w:body></w:document>'
        types = '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
        rels = '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'
        with zipfile.ZipFile(self.root / 'skit.docx', 'w') as archive:
            archive.writestr('[Content_Types].xml', types)
            archive.writestr('_rels/.rels', rels)
            archive.writestr('word/document.xml', xml)

    def check(self):
        return pair.check_bilingual_only(self.root, 'skit.json', 'cast.json', 'skit.docx')

    def fail(self, code):
        result = self.check()
        self.assertEqual(result['status'], 'FAIL', result)
        self.assertTrue(any(code in error for error in result['errors']), result)
        return result

    def change_row(self, key, text):
        self.write_docx([(name, text if name == key else old) for name, old in self.rows])

    def cli(self, extra=(), single=True):
        output, stderr = io.StringIO(), io.StringIO()
        argv = ['--root', str(self.root), '--script', 'skit.json', '--cast', 'cast.json',
                '--bilingual', 'skit.docx']
        if single:
            argv.append('--bilingual-only')
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(stderr):
            try:
                code = pair.main(argv + list(extra))
            except SystemExit as ex:
                code = ex.code
        return code, output.getvalue(), stderr.getvalue()

    def test_valid_single_document_with_all_voice_kinds_and_no_spanish_file(self):
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        result = self.check()
        self.assertEqual(result['status'], 'STRUCTURE_PASS', result)
        self.assertEqual(result['scope'], 'independent-opening-skit')
        self.assertEqual(result['validation_scope'], pair.SCOPE)
        self.assertEqual(result['counts'], {'episodes': 1, 'scenes': 1, 'source_beats': 4,
                                            'speech_beats': 3, 'characters': 1})
        self.assertEqual(len(result['documents']), 1)
        self.assertEqual(result['documents'][0]['path'], 'skit.docx')
        self.assertTrue(result['documents'][0]['bilingual'])
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.iterdir()})

    def test_pure_visual_empty_cast_has_no_invented_voice(self):
        self.script[0]['scenes'][0]['beats'] = self.script[0]['scenes'][0]['beats'][:1]
        self.cast['characters'] = []
        self.save_sources()
        self.write_docx(self.rows[:2])
        result = self.check()
        self.assertEqual(result['status'], 'STRUCTURE_PASS', result)
        self.assertEqual(result['speech_beats'], 0)
        self.assertEqual(result['counts']['characters'], 0)

    def test_visual_action_cannot_invent_speaker_or_delivery(self):
        original = copy.deepcopy(self.script)
        for field, value, error in (('speaker', 'ines', 'ACTION_SPEAKER'),
                                    ('delivery_zh', '笑。', 'ACTION_DELIVERY')):
            with self.subTest(field=field):
                self.script = copy.deepcopy(original)
                self.script[0]['scenes'][0]['beats'][0][field] = value
                self.save_sources()
                self.fail(error)

    def test_speech_with_empty_cast_cannot_pass(self):
        self.cast['characters'] = []
        self.save_sources()
        self.fail('SPEAKER_ID')

    def test_only_one_positive_internal_episode_1_is_allowed(self):
        original = copy.deepcopy(self.script)
        for number in (0, -1, 2, True, '1'):
            with self.subTest(number=number):
                self.script = copy.deepcopy(original)
                self.script[0]['episode'] = number
                self.save_sources()
                self.fail('INDEPENDENT_SKIT_SINGLE_EPISODE_1' if number == 2 else 'EPISODE_ID')
        self.script = original + [dict(original[0], episode=2)]
        self.save_sources()
        self.fail('INDEPENDENT_SKIT_SINGLE_EPISODE_1')

    def test_source_bound_episode_and_document_titles(self):
        self.script[0].update(title_es='La sopa', title_zh='那碗汤')
        self.cast.update(title_es='Un momento con Inés', title_zh='伊内斯的小插曲')
        self.save_sources()
        rows = [('DOC_TITLE', '伊内斯的小插曲')] + [
            (key, '独立小剧场：那碗汤' if key == 'EP01_TITLE' else text) for key, text in self.rows]
        self.write_docx(rows)
        self.assertEqual(self.check()['status'], 'STRUCTURE_PASS')
        self.write_docx(rows[1:])
        self.fail('DOCUMENT_TITLE')
        self.write_docx([('DOC_TITLE', 'Un momento con Inés')] + rows[1:])
        self.fail('DOCUMENT_TITLE')
        self.write_docx([(key, '独立小剧场：别的标题' if key == 'EP01_TITLE' else text)
                         for key, text in rows])
        self.fail('EPISODE_TITLE')

    def test_plain_exact_heading_supported_but_regular_episode_heading_rejected(self):
        self.write_docx([(None if key == 'EP01_TITLE' else key, text) for key, text in self.rows])
        self.assertEqual(self.check()['status'], 'STRUCTURE_PASS')
        for text in ('第01集', 'EPISODIO 01', 'EP00', '独立小剧场：未声明标题'):
            with self.subTest(text=text):
                self.change_row('EP01_TITLE', text)
                self.fail('EPISODE_TITLE')

    def test_unmapped_episode_zero_bookmarks_cannot_disguise_a_skit(self):
        self.write_docx([(key.replace('EP01', 'EP00'), text) for key, text in self.rows])
        result = self.fail('BEAT_ORDER_OR_COVERAGE')
        self.assertTrue(any('UNSUPPORTED_BOOKMARK' in error for error in result['errors']))

    def test_dialogue_translation_speaker_kind_and_action_remain_source_bound(self):
        cases = [
            ('EP01_main_B001', '伊内斯藏起一把刀。', 'CONTENT'),
            ('EP01_main_B002', '伊内斯-Inés（VO）[低语（不模仿OS）：微笑。]：Tengo un plan.', 'TRANSLATION'),
            ('EP01_main_B002', '露西亚-Lucía（VO）[低语（不模仿OS）：微笑。]：Tengo un plan.中文：我有个计划。', 'SPEAKER_LABEL'),
            ('EP01_main_B002', '伊内斯-Inés（OS）[低语（不模仿OS）：微笑。]：Tengo un plan.中文：我有个计划。', 'VOICE_KIND'),
            ('EP01_main_B003', '伊内斯-Inés（VO）：¿Quién quiere sopa?中文：谁想喝汤？', 'VOICE_KIND'),
            ('EP01_main_B004', '伊内斯-Inés（OS）：Otra cosa.中文：等一下！', 'CONTENT')]
        for key, text, code in cases:
            with self.subTest(key=key, code=code):
                self.change_row(key, text)
                self.fail(code)

    def test_explicit_direction_cannot_be_omitted_changed_or_extra(self):
        text = self.rows[2][1]
        for replacement in ('', '[大笑。]', '[Susurra (sin imitar OS): sonríe.]'):
            with self.subTest(replacement=replacement):
                self.change_row('EP01_main_B002', text.replace('[低语（不模仿OS）：微笑。]', replacement))
                self.fail('CONTENT')
        self.change_row('EP01_main_B003', self.rows[3][1].replace('：', '[大笑。]：', 1))
        self.fail('CONTENT')

    def test_beat_coverage_and_sequence_are_strict(self):
        reversed_rows = self.rows[:1] + self.rows[:0:-1]
        for rows in (self.rows[:-1], reversed_rows):
            with self.subTest(rows=rows):
                self.write_docx(rows)
                self.fail('BEAT_ORDER_OR_COVERAGE')

    def test_heading_cannot_follow_beats(self):
        self.write_docx(self.rows[1:] + self.rows[:1])
        self.fail('EPISODE_TITLE_ORDER')

    def test_text_outside_source_and_unknown_bookmarks_fail(self):
        for row, error in (((None, '这段并不在源文件里。'), 'UNMAPPED_PARAGRAPH'),
                            (('META_extra', '额外说明。'), 'UNSUPPORTED_BOOKMARK')):
            with self.subTest(row=row):
                self.write_docx(self.rows + [row])
                self.fail(error)

    def test_bookmark_must_enclose_whole_paragraph(self):
        body = ''.join(self.paragraph(key, text, i) for i, (key, text) in enumerate(self.rows))
        body = body.replace('<w:bookmarkEnd w:id="1"/>',
                            '<w:bookmarkEnd w:id="1"/><w:r><w:t>额外正文</w:t></w:r>')
        self.write_docx(body=body)
        self.fail('BOOKMARK_NOT_WHOLE_PARAGRAPH')

    def test_unsupported_body_and_hidden_text_fail(self):
        for extra, error in (('<w:altChunk/>', 'UNSUPPORTED_DOCX_CONTAINER'),
                              ('<w:p><w:r><w:rPr><w:vanish/></w:rPr><w:t>秘密</w:t></w:r></w:p>',
                               'UNSUPPORTED_DOCX_HIDDEN_OR_NUMBERED_TEXT')):
            with self.subTest(error=error):
                self.write_docx(extra=extra)
                self.fail(error)

    def test_front_matter_roles_and_scene_heading_keep_shared_rules(self):
        self.cast['front_matter'] = [{'id': 'scope', 'es': 'Un momento independiente.', 'zh': '一段独立小剧场。'}]
        self.cast['characters'][0].update(role_es='Cocinera.', role_zh='厨师。')
        self.script[0]['scenes'][0].update(title_es='INT. COCINA — DÍA', title_zh='内景·厨房·白天')
        self.save_sources()
        rows = [('META_scope', '一段独立小剧场。'), ('CAST_ines', '伊内斯-Inés — 厨师。'),
                self.rows[0], ('EP01_main_TITLE', '内景·厨房·白天')] + self.rows[1:]
        self.write_docx(rows)
        self.assertEqual(self.check()['status'], 'STRUCTURE_PASS')
        for key, error in (('META_scope', 'FRONT_MATTER_CONTENT'), ('CAST_ines', 'CAST_COVERAGE'),
                            ('EP01_main_TITLE', 'SCENE_TITLE')):
            with self.subTest(key=key):
                self.write_docx([row for row in rows if row[0] != key])
                self.fail(error)
        self.write_docx(rows[1:] + rows[:1])
        self.fail('FRONT_MATTER_ORDER')

    def test_cli_single_reports_exactly_one_document_without_generating_spanish(self):
        code, output, _ = self.cli(('--report', 'reports/skit-check.json'))
        self.assertEqual(code, 0, output)
        report = json.loads(output)
        self.assertEqual(report['scope'], 'independent-opening-skit')
        self.assertEqual(len(report['documents']), 1)
        self.assertEqual(report, json.loads((self.root / 'reports/skit-check.json').read_text(encoding='utf-8')))
        self.assertEqual({p.name for p in self.root.glob('*.docx')}, {'skit.docx'})

    def test_cli_pair_still_requires_spanish_and_single_rejects_spanish(self):
        code, _, error = self.cli(single=False)
        self.assertEqual(code, 2)
        self.assertIn('--spanish is required', error)
        code, _, error = self.cli(('--spanish', 'skit.docx'))
        self.assertEqual(code, 2)
        self.assertIn('--spanish cannot be used', error)

    def test_pair_cannot_pass_same_skit_as_both_documents(self):
        result = pair.check(self.root, 'skit.json', 'cast.json', 'skit.docx', 'skit.docx')
        self.assertEqual(result['status'], 'FAIL')
        self.assertEqual(result['scope'], pair.SCOPE)
        self.assertTrue(any('CHINESE_IN_SPANISH' in error for error in result['errors']))

    def test_single_report_cannot_overwrite_inputs_existing_or_alias(self):
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        os.link(self.root / 'skit.docx', self.root / 'alias.docx')
        (self.root / 'existing.json').write_text('keep', encoding='utf-8')
        for report in ('skit.json', 'cast.json', 'skit.docx', 'alias.docx', 'existing.json', '../outside.json'):
            with self.subTest(report=report):
                code, output, _ = self.cli(('--report', report))
                self.assertEqual(code, 2, output)
                self.assertEqual(json.loads(output)['status'], 'FAIL')
                for name, value in before.items():
                    self.assertEqual((self.root / name).read_bytes(), value)
                self.assertEqual((self.root / 'existing.json').read_text(encoding='utf-8'), 'keep')


if __name__ == '__main__':
    unittest.main()
