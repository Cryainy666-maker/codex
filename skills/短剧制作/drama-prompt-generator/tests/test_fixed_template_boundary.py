"""Synthetic template rejection and source-preservation controls; no media review."""
import copy
import tempfile
import unittest
from pathlib import Path

from test_workflow167 import fixed_fixture
import prompt_workflow as w
import text_contract as tc


class FixedTemplateBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='fixed-template-')
        self.root = Path(self.tmp.name)
        self.f = fixed_fixture(self.root / 'fixture')
        self.f.p['_path'] = str(self.f.pp)

    def tearDown(self):
        self.tmp.cleanup()

    def render(self):
        return w.render_segment(self.f.p, self.f.r, self.f.b, self.f.b['segments'][0])

    def test_unrelated_source_words_do_not_turn_sound_into_speech_catalog(self):
        project = {'workflow_contract_version': '1.6.7-a'}
        for source, sound in (('无', '无'), ('风吹过窗。', '风吹过窗。')):
            with self.subTest(source=source):
                segment = {'id': 'seg1', 'sound': sound, 'shots': [
                    {'speech': [{'unit_id': 'u1', 'start': 0, 'end': len(source)}]}]}
                batch = {'story_units': [{'id': 'u1', 'type': 'vo', 'text': source}],
                         'segments': [segment]}
                self.assertNotIn('PROMPT_TEMPLATE_SPEECH_IN_HEADER',
                                 {f['code'] for f in tc.template_findings(project, {}, batch)})

    def test_source_word_as_prefix_of_longer_description_is_not_full_sentence(self):
        project = {'workflow_contract_version': '1.6.7-a'}
        segment = {'id': 'seg1', 'sound': '旁白为无声环境', 'shots': [
            {'speech': [{'unit_id': 'u1', 'start': 0, 'end': 1}]}]}
        batch = {'story_units': [{'id': 'u1', 'type': 'vo', 'text': '无'}], 'segments': [segment]}
        self.assertNotIn('PROMPT_TEMPLATE_SPEECH_IN_HEADER',
                         {f['code'] for f in tc.template_findings(project, {}, batch)})

    def test_active_source_none_and_sound_none_render_together(self):
        seg = self.f.b['segments'][0]
        uid = seg['shots'][0]['speech'][0]['unit_id']
        unit = next(row for row in self.f.b['story_units'] if row['id'] == uid)
        unit['text'] = '无'
        seg['shots'][0]['speech'][0].update(start=0, end=1)
        seg['shots'][1]['speech'] = []
        seg['sound'] = '无'
        output = self.render()
        self.assertIn('声音：无', output)
        self.assertIn('“无”', output)

    def test_other_segment_speech_does_not_restrict_current_sound(self):
        project = {'workflow_contract_version': '1.6.7-a'}
        segment = {'id': 'seg1', 'sound': '声音内容为“远方有人说话。”', 'shots': []}
        batch = {'story_units': [{'id': 'u1', 'type': 'vo', 'text': '远方有人说话。'}],
                 'segments': [segment]}
        self.assertNotIn('PROMPT_TEMPLATE_SPEECH_IN_HEADER',
                         {f['code'] for f in tc.template_findings(project, {}, batch)})

    def test_header_cannot_inject_additional_lines_or_headings(self):
        seg = self.f.b['segments'][0]
        for field in ('label', 'constraints', 'global_scene', 'sound'):
            original = seg[field]
            for separator in ('\n', '\r\n', '\x00', '\x0b', '\x1f', '\x7f', '\u0085', '\u2028', '\u2029'):
                with self.subTest(field=field, separator=repr(separator)):
                    seg[field] = original + separator + '额外标题：全段台词'
                    try:
                        with self.assertRaisesRegex(ValueError, 'PROMPT_TEMPLATE_'):
                            self.render()
                    finally:
                        seg[field] = original

    def test_shot_and_performance_cannot_inject_a_tenth_column(self):
        shot = self.f.b['segments'][0]['shots'][0]
        for field in ('space', 'picture', 'sfx', 'framing', 'camera', 'transition'):
            original = shot[field]
            with self.subTest(field=field):
                shot[field] = original + '\n第十栏：额外创作'
                try:
                    with self.assertRaisesRegex(ValueError, 'PROMPT_TEMPLATE_'):
                        self.render()
                finally:
                    shot[field] = original
        speech = shot['speech'][0]
        original = speech['performance']
        speech['performance'] = original + '\n旁白总表：看段首'
        with self.assertRaisesRegex(ValueError, 'PROMPT_TEMPLATE_'):
            self.render()

    def test_actual_source_ids_cannot_replace_spoken_words_or_enter_the_header(self):
        seg = self.f.b['segments'][0]
        speech = seg['shots'][0]['speech'][0]
        uid = speech['unit_id']
        for field in ('constraints', 'sound'):
            original = seg[field]
            with self.subTest(field=field):
                seg[field] = '各镜按' + uid + '连续播放，不再写原句。'
                try:
                    with self.assertRaisesRegex(ValueError, 'PROMPT_TEMPLATE_INTERNAL_REFERENCE'):
                        self.render()
                finally:
                    seg[field] = original
        speech['performance'] = '承接' + uid + '，详见段首。'
        with self.assertRaisesRegex(ValueError, 'PROMPT_TEMPLATE_INTERNAL_REFERENCE'):
            self.render()

    def test_single_line_speech_catalog_is_not_a_soundscape(self):
        for text in ('全段台词总表：第一句，第二句。',
                     '本段完整旁白：先说第一句，再说第二句。',
                     '台词索引：按编号引用。'):
            with self.subTest(text=text):
                self.f.b['segments'][0]['sound'] = text
                with self.assertRaisesRegex(ValueError, 'PROMPT_TEMPLATE_SPEECH_CATALOG'):
                    self.render()

    def test_shared_content_check_reports_the_same_template_problem(self):
        seg = self.f.b['segments'][0]
        seg['sound'] += '\n台词总表：新增自由格式'
        before = copy.deepcopy((self.f.p, self.f.r, self.f.b))
        findings = tc.findings(self.f.p, self.f.r, self.f.b, self.f.names)
        self.assertIn('PROMPT_TEMPLATE_STRUCTURE_IN_FIELD', {row['code'] for row in findings})
        self.assertEqual((self.f.p, self.f.r, self.f.b), before)

    def test_quoted_source_dialogue_cannot_become_a_header_speech_warehouse(self):
        seg = self.f.b['segments'][0]
        uid = seg['shots'][0]['speech'][0]['unit_id']
        source = next(unit['text'] for unit in self.f.b['story_units'] if unit['id'] == uid)
        for field in ('sound', 'constraints'):
            original = seg[field]
            for text in ('旁白说：“' + source + '”', '旁白为' + source):
                with self.subTest(field=field, text=text):
                    seg[field] = text
                    try:
                        with self.assertRaisesRegex(ValueError, 'PROMPT_TEMPLATE_SPEECH_IN_HEADER'):
                            self.render()
                    finally:
                        seg[field] = original

    def test_confirmed_visible_source_literal_and_public_codes_remain_verbatim(self):
        seg = self.f.b['segments'][0]
        seg['shots'][0]['picture'] += '；屏幕原文：“台词总表：u1\nC1 S1 P1 A1 Audio1005”。'
        text = self.render()
        self.assertIn('台词总表：u1\nC1 S1 P1 A1 Audio1005', text)
        project = {'workflow_contract_version': '1.6.7-a'}
        codes = ('C1', 'S1', 'P1', 'A1', 'Audio1005')
        batch = {'story_units': [{'id': c, 'type': 'action', 'text': '动作'} for c in codes],
                 'segments': [{'id': 'seg1', 'shots': [{'picture': ' '.join(codes)}]}]}
        self.assertNotIn('PROMPT_TEMPLATE_INTERNAL_REFERENCE',
                         {f['code'] for f in tc.template_findings(project, {}, batch)})

    def test_original_spoken_line_break_is_preserved(self):
        seg = self.f.b['segments'][0]
        uid = seg['shots'][0]['speech'][0]['unit_id']
        unit = next(unit for unit in self.f.b['story_units'] if unit['id'] == uid)
        unit['text'] = 'La puerta\nno se abrió.'
        first, second = (shot['speech'][0] for shot in seg['shots'])
        first.update(start=0, end=10)
        second.update(start=10, end=len(unit['text']))
        text = self.render()
        self.assertIn(unit['text'][:10], text)
        self.assertIn(unit['text'][10:], text)

    def test_unquoted_complete_source_sentence_cannot_move_to_the_header(self):
        seg = self.f.b['segments'][0]
        uid = seg['shots'][0]['speech'][0]['unit_id']
        source = next(unit['text'] for unit in self.f.b['story_units'] if unit['id'] == uid)
        for field in ('constraints', 'sound'):
            original = seg[field]
            with self.subTest(field=field):
                seg[field] = '旁白：' + source + ' 然后继续。'
                try:
                    with self.assertRaisesRegex(ValueError, 'PROMPT_TEMPLATE_SPEECH_IN_HEADER'):
                        self.render()
                finally:
                    seg[field] = original

    def test_short_word_shared_with_a_sound_instruction_is_not_a_speech_table(self):
        seg = self.f.b['segments'][0]
        uid = seg['shots'][0]['speech'][0]['unit_id']
        unit = next(unit for unit in self.f.b['story_units'] if unit['id'] == uid)
        unit['text'] = 'No'
        seg['shots'][0]['speech'][0].update(start=0, end=2)
        seg['shots'][1]['speech'] = []
        seg['sound'] = 'No music; natural room tone.'
        self.assertIn('No music; natural room tone.', self.render())

    def test_complete_sentence_remains_in_shot_voice_columns_in_order(self):
        seg = self.f.b['segments'][0]
        units = {row['id']: row for row in self.f.b['story_units']}
        fragments = [units[sp['unit_id']]['text'][sp['start']:sp['end']]
                     for shot in seg['shots'] for sp in shot['speech']]
        source = units[seg['shots'][0]['speech'][0]['unit_id']]['text']
        before = copy.deepcopy((self.f.p, self.f.r, self.f.b))
        text = self.render()
        header, body = text.split('\n分镜01 ', 1)
        self.assertEqual(''.join(fragments), source)
        self.assertNotIn(source, header)
        self.assertIn(fragments[0], body)
        self.assertIn(fragments[1], body)
        self.assertLess(body.index(fragments[0]), body.index(fragments[1]))
        self.assertNotIn(seg['shots'][0]['speech'][0]['unit_id'], text)
        self.assertEqual((self.f.p, self.f.r, self.f.b), before)

    def test_source_speech_and_visible_source_words_are_not_keyword_deleted(self):
        seg = self.f.b['segments'][0]
        units = {row['id']: row for row in self.f.b['story_units']}
        speech = seg['shots'][0]['speech'][0]
        original = 'El código N1: sigue visible.'
        units[speech['unit_id']]['text'] = original
        first, second = (shot['speech'][0] for shot in seg['shots'])
        first.update(start=0, end=10)
        second.update(start=10, end=len(original))
        seg['shots'][0]['picture'] += '；纸面显示“台词总表：N1”。'
        text = self.render()
        self.assertIn(original[:10], text)
        self.assertIn(original[10:], text)
        self.assertIn('纸面显示“台词总表：N1”', text)

    def test_registered_image_and_audio_codes_remain_valid(self):
        text = self.render()
        self.assertIn('Image1001', text)
        self.assertIn('Scene2001', text)
        self.assertIn('Audio1005', w.render_segment(self.f.p, self.f.r, self.f.b,
                                                 self.f.b['segments'][1]))

    def test_hand_edited_html_still_fails_the_existing_canonical_export_check(self):
        out = self.root / 'outputs' / 'text'
        w.build(self.f.pp, out)
        html = out / '00_提示词.html'
        text = html.read_text(encoding='utf-8')
        html.write_text(text.replace('本段必要约束：', '额外标题：新增台词总表\n本段必要约束：'),
                        encoding='utf-8')
        errors = w.verify_export(self.f.pp, out)['errors']
        self.assertIn('EXPORT_CANONICAL_TEXT_MISMATCH', {row['code'] for row in errors})


if __name__ == '__main__':
    unittest.main()
