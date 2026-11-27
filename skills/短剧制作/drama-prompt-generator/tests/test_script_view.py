"""Source-to-shot display controls; synthetic media do not establish actual sound sync."""
import copy
import json
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import fixed_export as export
import test_fixed_export167 as support


class ScriptView(unittest.TestCase):
    def setUp(self):
        self.f = support.FixedExport167()
        self.f.setUp()
        self.batch = self.f.batch
        self.text = 'Primera frase. Segunda frase. Sí.'
        self.first_end = len('Primera frase. ')
        self.second_end = len('Primera frase. Segunda frase. ')
        self.batch['story_units'] = [
            {'id': 'u1', 'episode': '3', 'speaker': 'person', 'type': 'vo', 'text': self.text},
            {'id': 'u2', 'episode': '3', 'speaker': 'other', 'type': 'dialogue', 'text': 'Sí.'},
            {'id': 'u3', 'episode': '12', 'speaker': 'person', 'type': 'vo', 'text': 'Falta <algo> & más.'}]
        names = self.f.api.load(self.f.names)
        names['other'] = {'name': 'Otra voz'}
        self.f.names.write_text(json.dumps(names), encoding='utf-8')
        a, b, c = self.batch['segments']
        template = copy.deepcopy(a['shots'][0])
        a['shots'] = [copy.deepcopy(template) for _ in range(3)]
        a['shots'][0]['speech'] = [self.speech('u1', 0, 8)]
        a['shots'][1]['speech'] = [self.speech('u1', 8, self.first_end)]
        a['shots'][2]['speech'] = [self.speech('u1', self.first_end, len(self.text))]
        for i, sh in enumerate(a['shots']):
            sh['picture'] = ['落笔', '收笔', '抬头'][i]
        b['shots'] = [copy.deepcopy(template), copy.deepcopy(template)]
        b['shots'][0].update(picture='回应', speech=[self.speech('u2', 0, 3)])
        b['shots'][1].update(picture='把笔放回桌面', speech=[])
        c['shots'][0]['speech'] = []

    def tearDown(self):
        self.f.tearDown()

    @staticmethod
    def speech(uid, a, b):
        return dict(unit_id=uid, start=a, end=b, window_start=0, window_end=2, voice_id='v')

    def rows(self):
        return export.script_rows(self.batch)

    def test_complete_sentences_and_actual_fragments_across_shots(self):
        rows = [r for r in self.rows() if r.get('unit_id') == 'u1']
        self.assertEqual([r['text'] for r in rows], ['Primera frase. ', 'Segunda frase. ', 'Sí.'])
        self.assertEqual(''.join(r['text'] for r in rows), self.text)
        self.assertEqual([r['shot'] for r in rows[0]['mappings']], [1, 2])
        self.assertEqual(''.join(r['fragment'] for r in rows[0]['mappings']), rows[0]['text'])
        self.assertFalse(any(r['pending'] for r in rows))

    def test_identical_short_answers_are_not_text_matched_or_merged(self):
        rows = [r for r in self.rows() if r['text'] == 'Sí.']
        self.assertEqual([r['speaker'] for r in rows], ['person', 'other'])
        self.assertEqual([r['mappings'][0]['segment'] for r in rows], ['EP03_A', 'EP03_B'])

    def test_unmapped_original_sentence_stays_visible_and_is_escaped(self):
        row = next(r for r in self.rows() if r.get('unit_id') == 'u3')
        self.assertIn('尚无对应镜头', row['pending'])
        body = export.compile_export(self.f.api, self.f.pp)['00_提示词.html']['text']
        self.assertIn('Falta &lt;algo&gt; &amp; más.', body)
        self.assertNotIn('<algo>', body)
        self.assertIn('尚无对应镜头', body)

    def test_overlaps_holes_and_reversed_order_do_not_disappear(self):
        shots = self.batch['segments'][0]['shots']
        shots[1]['speech'][0].update(start=0, end=4)
        row = next(r for r in self.rows() if r.get('unit_id') == 'u1')
        self.assertIn('原句有未对应片段', row['pending'])
        self.assertIn('同一原文片段被重复安排', row['pending'])
        shots[0]['speech'], shots[2]['speech'] = shots[2]['speech'], shots[0]['speech']
        self.assertTrue(any('原文与镜头顺序待核' in r['pending'] for r in self.rows()))

    def test_one_sentence_crossing_generation_segments_is_not_hidden(self):
        a, b, _ = self.batch['segments']
        b['shots'][0:0] = a['shots'][1:]
        a['shots'] = a['shots'][:1]
        row = next(r for r in self.rows() if r.get('unit_id') == 'u1')
        self.assertIn('对应多个生成段，句界待核', row['pending'])
        self.assertEqual([r['segment'] for r in row['mappings']], ['EP03_A', 'EP03_B'])

    def test_original_ellipsis_is_information_but_never_waives_cross_segment_split(self):
        text = 'Papá...'
        self.batch['story_units'][1]['text'] = text
        b, c = self.batch['segments'][1:]
        b['shots'][0]['speech'] = [self.speech('u2', 0, len(text))]
        row = next(r for r in self.rows() if r.get('unit_id') == 'u2')
        self.assertTrue(row['source_group'])
        self.assertFalse(row['pending'])
        body = export.compile_export(self.f.api, self.f.pp)['00_提示词.html']['text']
        self.assertIn('原文句组（保留原停顿）', body)
        b['shots'][0]['speech'][0]['end'] = 4
        c.update(id='EP03_C', episode='03', label='C')
        c['shots'][0]['speech'] = [self.speech('u2', 4, len(text))]
        row = next(r for r in self.rows() if r.get('unit_id') == 'u2')
        self.assertIn('对应多个生成段，句界待核', row['pending'])

    def test_silent_actions_and_bad_source_references_stay_distinct(self):
        self.batch['segments'][2]['shots'][0]['speech'] = [self.speech('unknown', 0, 2)]
        rows = self.rows()
        self.assertTrue(any(r['kind'] == 'silent' and r['picture'] == '把笔放回桌面' for r in rows))
        self.assertTrue(any(r['kind'] == 'unknown' and r['segment'] == 'EP12_A' for r in rows))
        self.assertFalse(any(r['kind'] == 'silent' and r['segment'] == 'EP12_A' for r in rows))

    def test_duplicate_ids_wrong_source_type_and_wrong_episode_stay_pending(self):
        self.batch['story_units'].append(copy.deepcopy(self.batch['story_units'][1]))
        self.assertTrue(any('原文引用不唯一' in r['pending'] for r in self.rows()))
        self.batch['story_units'].pop()
        self.batch['story_units'][1]['type'] = 'action'
        self.assertTrue(any(r['kind'] == 'unknown' and r['segment'] == 'EP03_B' for r in self.rows()))
        self.batch['story_units'][0]['episode'] = '99'
        self.assertTrue(any('原稿集数与对应镜头不一致' in r['pending'] for r in self.rows()))

    def test_single_html_links_and_copy_bodies_are_preserved(self):
        files = export.compile_export(self.f.api, self.f.pp)
        self.assertEqual([p for p in files if p.endswith('.html')], ['00_提示词.html'])
        body = files['00_提示词.html']['text']
        self.assertIn('href="#mini-script"', body)
        self.assertIn('第03集 A段·镜02', body)
        self.assertIn('Otra persona／旁白', body)
        self.assertIn('Otra voz／对白', body)
        out = self.f.write_export(files)
        self.assertEqual(export.verify_content(self.f.api, self.f.pp, out), [])
        for seg in self.batch['segments']:
            self.assertEqual(export.baseline_text(out, seg['id']), self.f.render(None, None, None, seg))

    def test_only_affected_record_changes_for_picture_or_voice_window(self):
        a, b, _ = self.batch['segments']
        old_a = export.segment_record(self.f.api, self.f.pp, a)
        old_b = export.segment_record(self.f.api, self.f.pp, b)
        b['shots'][0]['picture'] = '新的明确回应'
        self.assertEqual(old_a, export.segment_record(self.f.api, self.f.pp, a))
        self.assertNotEqual(old_b['subject_sha256'], export.segment_record(self.f.api, self.f.pp, b)['subject_sha256'])
        a['shots'][0]['speech'][0]['window_end'] = 1.5
        self.assertNotEqual(old_a['subject_sha256'], export.segment_record(self.f.api, self.f.pp, a)['subject_sha256'])

    def test_decimal_titles_chinese_and_ambiguous_groups_preserve_source(self):
        for text, expected in [('El Dr. Pérez pagó 3.14. Luego salió.', 2), ('你好。再见！', 2), ('Sí.', 1), ('¿Vienes? Sí.', 2)]:
            spans = export._sentence_spans(text)
            self.assertEqual(len(spans), expected)
            self.assertEqual(''.join(text[a:b] for a, b, _ in spans), text)
        text = 'No... espera. Después habló.'
        self.assertEqual(export._sentence_spans(text), [(0, len(text), True)])


if __name__ == '__main__':
    unittest.main()
