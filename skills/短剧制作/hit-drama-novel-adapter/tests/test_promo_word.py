"""Promo headings/scopes reuse the strict, actual-OOXML single-document fixture."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    'promo_word_fixture', Path(__file__).with_name('test_bilingual_skit.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)
pair = fixture.pair


class PromoWordTests(unittest.TestCase):
    tearDown = fixture.BilingualSkitTests.tearDown
    save_sources = fixture.BilingualSkitTests.save_sources
    paragraph = fixture.BilingualSkitTests.paragraph
    write_docx = fixture.BilingualSkitTests.write_docx
    change_row = fixture.BilingualSkitTests.change_row
    fail = fixture.BilingualSkitTests.fail

    def setUp(self):
        fixture.BilingualSkitTests.setUp(self)
        self.rows[0] = ('EP01_TITLE', '主线宣传钩子')
        self.write_docx()

    def check(self):
        return pair.check_bilingual_only(self.root, 'skit.json', 'cast.json', 'skit.docx',
                                         content_kind='main-story-promo')

    def cli(self, extra=(), single=True):
        return fixture.BilingualSkitTests.cli(
            self, ('--content-kind', 'main-story-promo') + tuple(extra), single)

    def test_both_kinds_have_distinct_heading_and_scope_but_same_bookmarks(self):
        for kind, heading in (('independent-opening-skit', '独立小剧场'),
                              ('main-story-promo', '主线宣传钩子')):
            with self.subTest(kind=kind):
                self.change_row('EP01_TITLE', heading)
                result = pair.check_bilingual_only(
                    self.root, 'skit.json', 'cast.json', 'skit.docx', content_kind=kind)
                self.assertEqual(result['status'], 'STRUCTURE_PASS', result)
                self.assertEqual(result['scope'], kind)
                self.assertEqual(result['validation_scope'], pair.SCOPE)
                self.assertEqual(result['documents'][0]['bookmarked_beats'], 4)
                self.assertEqual(pair.read_docx(self.root / 'skit.docx')[2],
                                 ['EP01_main_B%03d' % i for i in range(1, 5)])

    def test_old_default_report_remains_field_for_field_compatible(self):
        self.change_row('EP01_TITLE', '独立小剧场')
        result = pair.check_bilingual_only(self.root, 'skit.json', 'cast.json', 'skit.docx')
        sha = lambda name: hashlib.sha256((self.root / name).read_bytes()).hexdigest()
        expected = {
            'status': 'STRUCTURE_PASS', 'errors': [],
            'inputs': {'script': {'path': 'skit.json', 'sha256': sha('skit.json')},
                       'cast': {'path': 'cast.json', 'sha256': sha('cast.json')}},
            'documents': [{'path': 'skit.docx', 'sha256': sha('skit.docx'), 'paragraphs': 5,
                           'bookmarked_beats': 4, 'bilingual': True, 'editable_ooxml': True}],
            'counts': {'episodes': 1, 'scenes': 1, 'source_beats': 4, 'speech_beats': 3,
                       'characters': 1},
            'episodes': 1, 'source_beats': 4, 'speech_beats': 3,
            'scope': 'independent-opening-skit', 'validation_scope': pair.SCOPE}
        self.assertEqual(result, expected)
        self.assertEqual(result, pair.check_bilingual_only(
            self.root, 'skit.json', 'cast.json', 'skit.docx',
            content_kind='independent-opening-skit'))
        code, output, _ = fixture.BilingualSkitTests.cli(self)
        self.assertEqual(code, 0, output)
        self.assertEqual(json.loads(output), expected)

    def test_promo_title_and_document_title_are_source_bound(self):
        self.script[0].update(title_es='La sopa', title_zh='那碗汤')
        self.cast.update(title_es='Un momento con Inés', title_zh='伊内斯的小插曲')
        self.save_sources()
        rows = [('DOC_TITLE', '伊内斯的小插曲')] + [
            (key, '主线宣传钩子：那碗汤' if key == 'EP01_TITLE' else text)
            for key, text in self.rows]
        self.write_docx(rows)
        self.assertEqual(self.check()['status'], 'STRUCTURE_PASS')
        for heading in ('主线宣传钩子', '主线宣传钩子：别的标题', '独立小剧场：那碗汤'):
            with self.subTest(heading=heading):
                self.write_docx([(key, heading if key == 'EP01_TITLE' else text)
                                 for key, text in rows])
                self.fail('EPISODE_TITLE')
        self.write_docx(rows[1:])
        self.fail('DOCUMENT_TITLE')

    def test_plain_promo_heading_works_and_regular_or_skit_headings_fail(self):
        self.write_docx([(None if key == 'EP01_TITLE' else key, text)
                         for key, text in self.rows])
        self.assertEqual(self.check()['status'], 'STRUCTURE_PASS')
        for heading in ('第01集', 'EPISODIO 01', '独立小剧场', '主线宣传钩子：未声明标题'):
            with self.subTest(heading=heading):
                self.change_row('EP01_TITLE', heading)
                self.fail('EPISODE_TITLE')

    def test_unknown_or_wrong_type_kind_fails_without_skit_fallback(self):
        self.change_row('EP01_TITLE', '独立小剧场')
        for kind in ('main-story-prom', '', 'MAIN-STORY-PROMO', None, True, 1, [], {}, b'main-story-promo'):
            with self.subTest(kind=kind):
                result = pair.check_bilingual_only(
                    self.root, 'skit.json', 'cast.json', 'skit.docx', content_kind=kind)
                self.assertEqual(result['status'], 'FAIL', result)
                self.assertTrue(any('CONTENT_KIND:' in e for e in result['errors']), result)
                self.assertEqual(result['documents'], [])
                self.assertNotEqual(result['scope'], 'independent-opening-skit')

    def test_kind_is_keyword_only(self):
        with self.assertRaises(TypeError):
            pair.check_bilingual_only(self.root, 'skit.json', 'cast.json', 'skit.docx',
                                     'main-story-promo')

    def test_promo_still_requires_single_internal_episode_one(self):
        original = copy.deepcopy(self.script)
        for number in (0, -1, 2, True, '1'):
            with self.subTest(number=number):
                self.script = copy.deepcopy(original)
                self.script[0]['episode'] = number
                self.save_sources()
                self.fail('MAIN_STORY_PROMO_SINGLE_EPISODE_1' if number == 2 else 'EPISODE_ID')
        self.script = original + [dict(original[0], episode=2)]
        self.save_sources()
        self.fail('MAIN_STORY_PROMO_SINGLE_EPISODE_1')

    def test_promo_missing_translation_wrong_speaker_and_wrong_voice_fail(self):
        cases = [
            ('EP01_main_B001', '伊内斯藏起一把刀。', 'CONTENT'),
            ('EP01_main_B002', '伊内斯-Inés（VO）[低语（不模仿OS）：微笑。]：Tengo un plan.', 'TRANSLATION'),
            ('EP01_main_B002', '露西亚-Lucía（VO）[低语（不模仿OS）：微笑。]：Tengo un plan.中文：我有个计划。', 'SPEAKER_LABEL'),
            ('EP01_main_B002', '伊内斯-Inés（OS）[低语（不模仿OS）：微笑。]：Tengo un plan.中文：我有个计划。', 'VOICE_KIND'),
            ('EP01_main_B003', '伊内斯-Inés（VO）：¿Quién quiere sopa?中文：谁想喝汤？', 'VOICE_KIND'),
            ('EP01_main_B004', '伊内斯-Inés：¡Espera!中文：等一下！', 'VOICE_KIND')]
        for key, text, error in cases:
            with self.subTest(key=key, error=error):
                self.change_row(key, text)
                self.fail(error)

    def test_promo_directions_remain_source_bound(self):
        fixture.BilingualSkitTests.test_explicit_direction_cannot_be_omitted_changed_or_extra(self)

    def test_promo_omitted_or_reordered_beats_fail(self):
        fixture.BilingualSkitTests.test_beat_coverage_and_sequence_are_strict(self)

    def test_promo_unknown_or_unmapped_body_fails(self):
        fixture.BilingualSkitTests.test_text_outside_source_and_unknown_bookmarks_fail(self)

    def test_promo_front_matter_roles_and_scene_titles_keep_shared_checks(self):
        fixture.BilingualSkitTests.test_front_matter_roles_and_scene_heading_keep_shared_rules(self)

    def test_promo_cli_reports_one_document_and_remains_read_only(self):
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        result = self.check()
        self.assertEqual(result['status'], 'STRUCTURE_PASS', result)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.iterdir()})
        code, output, _ = self.cli(('--report', 'reports/promo.json'))
        self.assertEqual(code, 0, output)
        self.assertEqual(json.loads(output), result)
        self.assertEqual(json.loads((self.root / 'reports/promo.json').read_text(encoding='utf-8')),
                         result)
        self.assertEqual({p.name for p in self.root.glob('*.docx')}, {'skit.docx'})

    def test_cli_pair_rejects_explicit_kind_including_default(self):
        for kind in ('independent-opening-skit', 'main-story-promo'):
            with self.subTest(kind=kind):
                code, output, error = fixture.BilingualSkitTests.cli(
                    self, ('--spanish', 'missing.docx', '--content-kind', kind), single=False)
                self.assertEqual(code, 2, output)
                self.assertIn('--content-kind requires --bilingual-only', error)

    def test_cli_invalid_kind_and_spanish_conflict_fail(self):
        code, output, error = fixture.BilingualSkitTests.cli(
            self, ('--content-kind', 'main-story-prom'))
        self.assertEqual(code, 2, output)
        self.assertIn('invalid choice', error)
        code, output, error = self.cli(('--spanish', 'missing.docx'))
        self.assertEqual(code, 2, output)
        self.assertIn('--spanish cannot be used with --bilingual-only', error)

    def test_promo_report_protects_inputs_hardlink_alias_and_existing_report(self):
        fixture.BilingualSkitTests.test_single_report_cannot_overwrite_inputs_existing_or_alias(self)


if __name__ == '__main__':
    unittest.main()
