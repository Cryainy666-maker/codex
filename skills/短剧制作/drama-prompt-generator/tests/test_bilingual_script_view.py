"""Adopted bilingual reading and canonical HTML, with synthetic media only."""
import copy
import json
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import fixed_export as fx
import test_script_view as support


class ReadingHTML(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.reading = False
        self.tables = 0
        self.turns = []
        self.lang = None
        self.paragraphs = []
        self.current = ''
        self.feed(text)

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if attrs.get('id') == 'mini-script':
            self.reading = True
        if attrs.get('id', '').startswith('episode-'):
            self.reading = False
        if not self.reading:
            return
        if tag == 'table':
            self.tables += 1
        if tag == 'article':
            self.turns.append(attrs)
        if tag == 'p' and attrs.get('lang'):
            self.lang, self.current = attrs['lang'], ''

    def handle_data(self, data):
        if self.lang:
            self.current += data

    def handle_endtag(self, tag):
        if tag == 'p' and self.lang:
            self.paragraphs.append((self.lang, self.current))
            self.lang = None


class BilingualScriptView(unittest.TestCase):
    def setUp(self):
        self.base = support.ScriptView()
        self.base.setUp()
        self.f, self.batch = self.base.f, self.base.batch
        self.names = self.f.api.load(self.f.names)
        self.names['person'].update(name_zh='伊内斯·巴尔德斯', name_es='Inés Valdés')
        self.names['other'].update(name_zh='临时女职员', name_es='La empleada')
        self.save_names()
        for n, unit in enumerate(self.batch['story_units']):
            unit.update(text_zh=['第一句和第二句，是的。', '是。', '缺少某物。'][n],
                episode_title_zh='告别', episode_title_es='La despedida',
                scene_id='office', scene_heading='INT. OFICINA - DÍA', scene_heading_zh='1-1 办公室 日 内',
                source_pointer='/%s/scenes/1/beats/%s' % (unit['episode'], n + 1))
        self.batch['story_units'][0].update(tone_zh='低声、克制', tone_es='En voz baja, contenida')
        for seg in self.batch['segments']:
            for n, shot in enumerate(seg['shots']):
                shot['action_ids'] = []
                for sp in shot.get('speech', []):
                    sp['performance'] = '独立声片%s-%s的原样表达' % (seg['id'], n)

    def save_names(self):
        self.f.names.write_text(json.dumps(self.names, ensure_ascii=False), encoding='utf-8')

    def tearDown(self):
        self.base.tearDown()

    def html(self):
        return fx.compile_export(self.f.api, self.f.pp)['00_提示词.html']['text']

    def reading(self):
        return fx.script_reading(self.batch, self.names)

    def test_matching_episode_prefix_is_displayed_once_without_changing_source(self):
        for unit in self.batch['story_units']:
            unit['episode_title_zh']='第'+unit['episode']+'集：告别'
        before=copy.deepcopy(self.batch['story_units'])
        body=self.html()
        for ep in {u['episode'] for u in before}:
            displayed=str(ep).zfill(2)
            self.assertIn('<h3>第'+displayed+'集：告别<br>',body)
            self.assertNotIn('第'+displayed+'集：第'+ep+'集：',body)
        self.assertEqual(self.batch['story_units'],before)

    def test_other_episode_number_in_title_is_not_silently_removed(self):
        for unit in self.batch['story_units']:
            unit['episode_title_zh']='第999集：告别'
        body=self.html()
        self.assertIn('集：第999集：告别<br>',body)

    def test_full_turn_unequal_punctuation_and_exact_sentence_detail(self):
        body = self.html()
        parsed = ReadingHTML(body)
        self.assertEqual(parsed.tables, 0)
        self.assertEqual(len(parsed.turns), 3)
        self.assertIn(('es', self.base.text), parsed.paragraphs)
        self.assertEqual(parsed.paragraphs.count(('zh', '第一句和第二句，是的。')), 1)
        self.assertEqual(body.count('第一句和第二句，是的。'), 1)
        self.assertIn('伊内斯·巴尔德斯 / Inés Valdés（旁白 / VO；低声、克制 / En voz baja, contenida）', body)
        self.assertIn('临时女职员 / La empleada（对白 / diálogo）', body)
        self.assertIn('独立声片EP03_A-0的原样表达', body)
        self.assertIn('独立声片EP03_A-1的原样表达', body)
        self.assertEqual(self.reading()[0]['sentences'], [r for r in fx.script_rows(self.batch) if r.get('unit_id') == 'u1'])

    def test_all_voice_types_and_letter_reader_are_actual_source_speaker(self):
        unit = self.batch['story_units'][1]
        for kind, label in [('dialogue', '对白 / diálogo'), ('offscreen', '画外对白 / diálogo fuera de campo'),
                            ('vo', '旁白 / VO'), ('os', '内心声 / OS')]:
            unit.update(type=kind, tone_zh='读信时颤声', tone_es='Temblor al leer')
            body = self.html()
            self.assertIn('临时女职员 / La empleada（%s；读信时颤声 / Temblor al leer）' % label, body)
            turn = next(r for r in self.reading() if r['unit_id'] == 'u2')
            self.assertEqual(turn['speaker'], 'other')
            self.assertEqual(turn['mappings'][0]['voice_id'], 'v')

    def test_sourced_name_fallback_and_no_invented_tone(self):
        self.names['other'].pop('name_es')
        self.save_names()
        row = self.reading()[1]
        self.assertEqual(row['name_es'], 'Otra voz')
        self.assertFalse(any('西语全名' in p or '语气' in p for p in row['pending']))
        self.assertIn('临时女职员 / Otra voz（对白 / diálogo）', self.html())

    def test_current_adopted_names_zh_fallback_and_explicit_name_priority(self):
        self.names['other'].pop('name_zh')
        self.names['other']['zh'] = '现行源临时称谓'
        self.save_names()
        self.assertIn('现行源临时称谓 / La empleada（对白 / diálogo）', self.html())
        row = self.reading()[1]
        self.assertFalse(any('中文全名' in p for p in row['pending']))
        before = fx.script_reading_subject(self.batch, self.names, 'EP03_B')
        self.names['other']['zh'] = '现行源更新称谓'
        self.assertNotEqual(before, fx.script_reading_subject(self.batch, self.names, 'EP03_B'))
        self.names['other']['name_zh'] = '显式采用中文名'
        self.save_names()
        self.assertIn('显式采用中文名 / La empleada（对白 / diálogo）', self.html())
        self.assertNotIn('现行源更新称谓 / La empleada', self.html())

    def test_scene_numbers_follow_episode_and_scene_order_without_duplicate(self):
        for unit in self.batch['story_units']:
            unit['scene_heading_zh'] = '办公室 日 内'
        self.batch['story_units'][1].update(scene_id='door', scene_heading_zh='门口 日 内')
        body = self.html()
        self.assertIn('<h4>3-1 办公室 日 内<br>', body)
        self.assertIn('<h4>3-2 门口 日 内<br>', body)
        self.assertIn('<h4>12-1 办公室 日 内<br>', body)
        self.batch['story_units'][0]['scene_heading_zh'] = '03-01 办公室 日 内'
        self.batch['story_units'][1]['scene_heading_zh'] = '3-2 门口 日 内'
        body = self.html()
        self.assertIn('<h4>03-01 办公室 日 内<br>', body)
        self.assertNotIn('3-1 03-01', body)
        self.assertNotIn('3-2 3-2', body)

    def test_numeric_adopted_source_scene_label_is_not_output_episode_ordinal(self):
        for unit in self.batch['story_units']:
            unit.update(scene_id='0-1',scene_heading_zh='原场办公室 日 内')
        body=self.html()
        self.assertIn('<h4>0-1 原场办公室 日 内<br>',body)
        self.assertNotIn('<h4>3-1 原场办公室',body)
        self.batch['story_units'][0]['scene_id']='01-02'
        self.assertIn('<h4>01-02 原场办公室 日 内<br>',self.html())

    def test_explicit_heading_keeps_source_number_and_opaque_id_uses_fallback(self):
        unit=self.batch['story_units'][0]
        unit.update(scene_id='opaque-office',scene_heading_zh='7-9 原场 <门> & 日 内')
        body=self.html()
        self.assertIn('<h4>7-9 原场 &lt;门&gt; &amp; 日 内<br>',body)
        self.assertNotIn('3-1 7-9',body)
        unit['scene_heading_zh']='原场 <门> & 日 内'
        self.assertIn('<h4>3-1 原场 &lt;门&gt; &amp; 日 内<br>',self.html())
        unit['scene_id']=''
        self.assertIn('<h4>3-1 原场 &lt;门&gt; &amp; 日 内<br>',self.html())

    def test_missing_bilingual_source_remains_vertical_specific_pending(self):
        for unit in self.batch['story_units']:
            for key in ('text_zh', 'scene_heading_zh', 'episode_title_zh', 'episode_title_es'):
                unit.pop(key)
        self.names['person'].pop('name_zh')
        self.batch['story_units'][0].pop('tone_es')
        self.save_names()
        body = self.html()
        self.assertEqual(ReadingHTML(body).tables, 0)
        for text in ('中文译文待核（采用源未提供）', '中文全名或称谓待核', '中文集名待核', '中文场景待核', '西语语气待核'):
            self.assertIn(text, body)
        self.assertIn(self.base.text, body)

    def test_actions_are_source_ordered_bilingual_and_anchored(self):
        action = dict(self.batch['story_units'][0], id='action1', type='action', text='Deja la carta.', text_zh='她放下信。')
        self.batch['story_units'].insert(1, action)
        self.batch['segments'][0]['shots'][2]['action_ids'] = ['action1']
        body = self.html()
        parsed = ReadingHTML(body)
        self.assertEqual([a['data-unit'] for a in parsed.turns], ['u1', 'action1', 'u2', 'u3'])
        self.assertIn(('es', '△ Deja la carta.'), parsed.paragraphs)
        self.assertIn(('zh', '△ 她放下信。'), parsed.paragraphs)
        row = self.reading()[1]
        self.assertEqual(row['mappings'][0]['shot'], 3)
        self.assertIn('来源锚：/3/scenes/1/beats/1', body)
        self.assertIn('无台词画面与待核引用（按提示词镜头顺序）', body)

    def test_duplicate_short_answers_and_quoted_accented_long_vo_do_not_zip(self):
        unit = self.batch['story_units'][0]
        unit['text'] = 'El Dr. Pérez dijo: «Sí. Sí.» ' + 'Una voz continúa. ' * 30
        unit['text_zh'] = '佩雷斯医生说：“是。”随后持续旁白。'
        shot = self.batch['segments'][0]['shots'][0]
        shot['speech'] = [dict(shot['speech'][0], start=0, end=len(unit['text']))]
        for other in self.batch['segments'][0]['shots'][1:]:
            other['speech'] = []
        body = self.html()
        self.assertIn(('es', unit['text']), ReadingHTML(body).paragraphs)
        self.assertEqual(body.count(unit['text_zh']), 1)
        self.assertEqual(next(r for r in self.reading() if r['unit_id'] == 'u2')['text'], 'Sí.')

    def test_unmapped_wrong_episode_and_cross_segment_findings_stay_visible(self):
        self.assertIn('尚无对应镜头', self.html())
        self.batch['story_units'][0]['episode'] = '99'
        self.assertIn('原稿集数与对应镜头不一致', self.html())
        self.batch['story_units'][0]['episode'] = '3'
        a, b = self.batch['segments'][:2]
        b['shots'].insert(0, a['shots'].pop(1))
        self.assertIn('对应多个生成段，句界待核', self.html())
        self.batch['story_units'][0].pop('source_pointer')
        self.assertIn('采用源锚待核（采用源未提供）', self.html())

    def test_local_translation_name_action_and_source_anchor_dependencies(self):
        a, b, c = self.batch['segments']
        def subjects():
            return [fx.script_reading_subject(self.batch, self.names, s['id']) for s in (a, b, c)]
        before = subjects()
        self.batch['story_units'][1]['text_zh'] = '好的。'
        after = subjects()
        self.assertEqual(before[0], after[0])
        self.assertNotEqual(before[1], after[1])
        self.assertEqual(before[2], after[2])
        before = after
        self.names['other']['name_zh'] = '临时接待员'
        after = subjects()
        self.assertEqual(before[0], after[0])
        self.assertNotEqual(before[1], after[1])
        before = after
        self.batch['story_units'][1]['source_pointer'] += '/changed'
        self.assertNotEqual(before[1], subjects()[1])
        self.assertEqual(before[0], subjects()[0])

    def test_single_html_exact_prompt_copy_and_canonical_verification(self):
        files = fx.compile_export(self.f.api, self.f.pp)
        self.assertEqual([p for p in files if p.endswith('.html')], ['00_提示词.html'])
        out = self.f.write_export(files)
        self.assertEqual(fx.verify_content(self.f.api, self.f.pp, out), [])
        for seg in self.batch['segments']:
            self.assertEqual(fx.baseline_text(out, seg['id']), self.f.render(None, None, None, seg))
        target = out / '00_提示词.html'
        target.write_text(target.read_text(encoding='utf-8').replace('第一句和第二句，是的。', '恶意改译'), encoding='utf-8')
        self.assertIn('EXPORT_CANONICAL_TEXT_MISMATCH', {r['code'] for r in fx.verify_content(self.f.api, self.f.pp, out)})

    def test_segment_records_include_local_action_translation_and_heading(self):
        action = dict(self.batch['story_units'][1], id='action1', type='action', text='Deja la carta.', text_zh='她放下信。')
        self.batch['story_units'].insert(2, action)
        self.batch['segments'][1]['shots'][1]['action_ids'] = ['action1']
        def records():
            return [fx.segment_record(self.f.api, self.f.pp, s)['subject_sha256'] for s in self.batch['segments']]
        before = records()
        action['text_zh'] = '她将信放在桌上。'
        after = records()
        self.assertEqual(before[0], after[0])
        self.assertNotEqual(before[1], after[1])
        self.assertEqual(before[2], after[2])
        subject = fx.script_reading_subject(self.batch, self.names, self.batch['segments'][1]['id'])
        self.assertIn(action['text_zh'], json.dumps(subject, ensure_ascii=False))
        before = after
        action['scene_heading_zh'] = '1-1 办公室 黄昏 内'
        after = records()
        self.assertEqual(before[0], after[0])
        self.assertNotEqual(before[1], after[1])

    def test_mapping_picture_and_each_performance_change_reading_dependency(self):
        segment = self.batch['segments'][0]
        before = fx.script_reading_subject(self.batch, self.names, segment['id'])
        segment['shots'][1]['speech'][0]['performance'] = '逐片更新的表达'
        after = fx.script_reading_subject(self.batch, self.names, segment['id'])
        self.assertNotEqual(before, after)
        self.assertIn('逐片更新的表达', self.html())
        before = after
        segment['shots'][1]['picture'] = '当前镜头的新画面'
        self.assertNotEqual(before, fx.script_reading_subject(self.batch, self.names, segment['id']))
        self.assertIn('当前镜头的新画面', self.html())

    def test_new_show_has_no_previous_names_text_or_episode_count(self):
        fresh = {'story_units': [dict(self.batch['story_units'][0], id='fresh', episode='7', speaker='new',
            text='Una historia nueva.', text_zh='一段全新的故事。')], 'segments': []}
        names = {'new': {'name_zh': '新人物', 'name': 'Nueva persona'}}
        rows = fx.script_rows(fresh)
        body = fx._script_html(rows, names, ['07'], fx.script_reading(fresh, names, rows=rows))
        self.assertIn('新人物 / Nueva persona', body)
        self.assertIn('一段全新的故事。', body)
        self.assertNotIn('伊内斯', body)
        self.assertNotIn('Inés', body)
        self.assertNotIn('第03集', body)
        self.assertNotIn('第12集', body)


if __name__ == '__main__':
    unittest.main()
