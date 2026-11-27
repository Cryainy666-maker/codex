"""Synthetic explicit English path and legacy controls; no semantic/media acceptance."""
import contextlib
import copy
import hashlib
import subprocess
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs, pw, d
import batch_runtime as rt
import fixed_export as fx
import reference_text
from synthetic_intake import make as synthetic_intake


from workflow_contract import _voice_prompt as render_fixture_voice

def source(language='en'):
    return [{'episode': 1, **({'production_language': 'en'} if language == 'en' else {}),
        'title_' + language: 'An Open Door' if language == 'en' else 'Una puerta abierta', 'title_zh': '敞开的门',
        'scenes': [{'id': 'room',
            ('title_en' if language == 'en' else 'heading_es'): 'INT. APARTMENT - DAY' if language == 'en' else 'INT. PISO - DÍA',
            'title_zh': '公寓·日·内', 'beats': [
                {'type': 'dialogue', 'speaker': 'a', language: 'Yes. I am here.' if language == 'en' else 'Sí. Estoy aquí.',
                 'zh': '是的。我就在这里。', 'delivery_' + language: 'Calm and direct.' if language == 'en' else 'Calmada y directa.',
                 'delivery_zh': '平静直接。'},
                {'type': 'action', language: 'The screen reads: Hello, Maya.' if language == 'en' else 'La pantalla dice: Hola, Maya.',
                 'zh': '屏幕显示：你好，玛雅。'}]}]}]


class EnglishProjectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='synthetic-en-project-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        _, self.assets, _, self.names, self.plan = inputs()
        self.names['a'].update(name='Maya', name_en='Maya Hart', name_es='Nombre anterior',
            name_zh='玛雅·哈特', voice='American English woman, medium register, clear and calm.')
        self.names['b']['name'] = 'Visitor'
        self.assets['items'][1]['name'] = 'Maya Hart'
        for item in self.assets['items']:
            item.update(file=None, selection='candidate', state_id='source', version='synthetic', usage=[])

    def command(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = pw.main(list(args))
        return code, json.loads(output.getvalue())

    def init(self, raw, language='en', name='task'):
        root = self.root / name
        incoming = self.root / (name + '_input')
        incoming.mkdir()
        for filename, value in [('source.json', raw), ('names.json', self.names),
                                ('assets.json', {'protocol': 'prompt-assets/1', 'items': self.assets['items']})]:
            pw.write(incoming / filename, value)
        (incoming / 'decision.txt').write_text('SYNTHETIC input only; no real adoption.', encoding='utf-8')
        args = ['init', '--speech-output', 'generated/1', '--out', str(root), '--project-id', 'synthetic-new-play',
                '--script', str(incoming / 'source.json'), '--names', str(incoming / 'names.json'),
                '--assets', str(incoming / 'assets.json'), '--decision', str(incoming / 'decision.txt'), '--visual-code-scheme', 'legacy/1']
        if language is not None:
            args += ['--production-language', language, '--workflow-intake', str(synthetic_intake(incoming / 'source.json', 'synthetic-new-play', language))]
        return root, self.command(*args)

    def prepare(self, language='en', *, recurring_sample=True):
        self.raw = source(language)
        # SYNTHETIC real later event: preserve both original shots in A, recur in B.
        if recurring_sample:
            self.raw[0]['scenes'][0]['beats'].append({'type':'action', language:
                'Maya remains at the closed door, listening.' if language=='en' else 'Maya sigue junto a la puerta cerrada, escuchando.',
                'zh':'玛雅仍在关门内侧静听。'})
        root, (code, receipt) = self.init(self.raw, language)
        self.assertEqual(code, 0, receipt)
        self.pp = root / 'project.json'
        _, self.p, self.rp, self.r, self.bp, self.b = pw.read_task(self.pp)
        # Historical adopted language fixture; new defaults are tested separately.
        self.p['config'].pop('timing_profile', None)
        self.p['config'].pop('visual_rhythm_profile', None)
        self.p['config'].update(shot_min=1.2, shot_max=3)
        self.assertEqual(self.p.pop('speech_presentation_contract'), 'a-style/1')
        self.p.pop('narration_cue_contract', None)
        self.p.pop('distinct_shot_contract', None)
        self.p['config'].pop('shot_design_contract', None)
        self.assertEqual(self.p['config']['presentation_version'], 3)
        self.p['config']['presentation_version'] = 1  # Language compatibility uses the historical opening/layout.
        self.p['config'].pop('continuation_display_version', None)  # Keep the historical tail-frame layout too.
        self.p['config'].update(language='American English' if language == 'en' else 'Español internacional',
            setting='United States' if language == 'en' else 'Spain', fixed_opening='现代写实；9:16。', segment_max=5)
        route = self.r['voice_routes'][0]
        route.update(state='described', resource_id=None, code=None,
            description=self.names['a']['voice'], design={'mode': 'sample_prompt',
                'description': self.names['a']['voice'], 'target_seconds': 4,
                'sample_lines': ['Hello.', 'I am here.', 'Listen.']})
        mapping = {'u1': self.b['story_units'][0]['id'], 'u2': self.b['story_units'][1]['id']}
        def remap(value):
            if isinstance(value, str): return mapping.get(value, value)
            if isinstance(value, list): return [remap(x) for x in value]
            if isinstance(value, dict): return {k: remap(v) for k, v in value.items()}
            return value
        self.plan = remap(self.plan)
        first, second = [e['shots'][0] for e in self.plan['scenes'][0]['events']]
        first['speech'][0].update(voice_id=route['id'], end=len(self.b['story_units'][0]['text']))
        second['source_literal_spans'] = [{'unit_id': self.b['story_units'][1]['id'],
            'start': self.b['story_units'][1]['text'].index('Hola' if language == 'es' else 'Hello'),
            'end': len(self.b['story_units'][1]['text']), 'label': '屏幕原字'}]
        self.plan['scenes'][0]['soundscape'] = '保留当前门内外距离与空间声，不盖发声。'
        if recurring_sample:
            third = copy.deepcopy(second)
            uid = self.b['story_units'][2]['id']
            third.update(duration=1.4, action_seconds=1.4, purpose='在真实后续源动作中静听',
                picture='Image1004仍在关门内侧静听，右掌留在门板，左手保留手机。',
                size='近景', action_ids=[uid], source_literal_spans=[], speech=[], changes={}, action_phases=[])
            third['visibility'].update(partial_ids=[],offscreen_ids=[],mouth_visible_ids=[])
            third['photography'].update(body='fixed',optics='none',relation='cut',camera_pos='窗侧朝关门内侧',
                camera_angle='侧面平视',camera_height_m=1.3,camera_distance_m=1.6,lens_mm=70,
                composition=['Image1004侧脸与持手机的左手，关门在背景'])
            self.plan['scenes'][0]['source_ids'].append(uid)
            self.plan['scenes'][0]['events'].append({'unit_ids':[uid],'shots':[third]})
        else:
            route['design']={'mode':'description_only','description':route['description']}
        from test_first_draft_cli import synthetic_inventory, synthetic_codes
        synthetic_inventory(self.p, self.b, [{'id': 'EP01_A', 'episode': '01', 'people': ['a', 'b']}] +
                            ([{'id': 'EP01_B', 'episode': '01', 'people': ['a']}] if recurring_sample else []))
        synthetic_codes(self.p,self.r,self.pp.parent)
        self.save()
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.names)
        self.plan_path = root / 'plan.json'
        pw.write(self.plan_path, self.plan)
        self.candidate_path = root / 'candidate.json'
        return self.p

    def save(self):
        pw.write(self.rp, self.r); pw.write(self.bp, self.b)
        self.p.update(resources=pw.ref(self.rp, self.pp.parent), batch=pw.ref(self.bp, self.pp.parent))
        pw.write(self.pp, self.p)

    def compose(self):
        code, receipt = self.command('compose', '--project', str(self.pp), '--plan', str(self.plan_path), '--out', str(self.candidate_path))
        self.assertEqual(code, 0, receipt)
        self.b = pw.load(self.candidate_path)
        self.save()
        self.p['_path'] = str(self.pp)
        return self.b

    def test_real_init_compose_renderer_single_html_english_and_copy(self):
        self.prepare(); self.assertEqual(self.p['production_language'], 'en')
        code, context = self.command('compose-context', '--project', str(self.pp))
        self.assertEqual(code, 0, context)
        self.assertEqual(context['production_language'], 'en')
        self.compose()
        units = self.b['story_units']
        self.assertEqual([u['text'] for u in units], [q['en'] for q in self.raw[0]['scenes'][0]['beats']])
        self.assertEqual(units[0]['episode_title_en'], 'An Open Door')
        self.assertEqual(units[0]['scene_heading'], 'INT. APARTMENT - DAY')
        self.assertEqual(units[0]['tone_en'], 'Calm and direct.')
        self.assertNotIn('episode_title_es', units[0]); self.assertNotIn('tone_es', units[0])
        files = fx.compile_export(pw, self.pp)
        self.assertEqual([n for n in files if n.endswith('.html')], ['00_提示词.html'])
        body = files['00_提示词.html']['text']
        for text in ('Episode 01: An Open Door', 'INT. APARTMENT - DAY', 'Calm and direct.',
                     '玛雅·哈特 / Maya Hart', 'dialogue', 'lang="en"', '是的。我就在这里。', '屏幕显示：你好，玛雅。',
                     '样片制作方案已封存') :
            self.assertIn(text, body)
        for text in ('Episodio', 'diálogo', 'lang="es"', '西语集名待核', 'Nombre anterior'):
            self.assertNotIn(text, body)
        out = self.pp.parent / 'html'
        out.mkdir()
        (out / '00_提示词.html').write_bytes(body.encode('utf-8'))
        self.assertEqual(fx.verify_content(pw, self.pp, out), [])
        rendered = pw.render_segment(self.p, self.r, self.b, self.b['segments'][0])
        self.assertEqual(fx.baseline_text(out, 'EP01_A'), rendered)
        self.assertIn('Yes. I am here.', rendered)
        self.assertIn('Hello, Maya.', rendered)  # Protected source literal is not rewritten to the full name.
        for heading in ('衔接：', '转场：', '镜头：', '运镜：', '场景与站位：', '画面：', '音效：', '旁白：', '对白：'):
            self.assertEqual(sum(line.startswith(heading) for line in rendered.splitlines()), 2, heading)

    def test_missing_conflicting_declarations_or_mixed_fields_refuse_before_init(self):
        for variant in ('missing', 'episode', 'scene', 'beat', 'script', 'es_beat', 'es_title', 'es_tone', 'text_conflict', 'empty'):
            with self.subTest(variant=variant):
                raw = source(); scene = raw[0]['scenes'][0]; beat = scene['beats'][0]
                if variant == 'missing': raw[0].pop('production_language')
                elif variant == 'episode': raw[0]['production_language'] = 'es'
                elif variant == 'scene': scene['production_language'] = 'es'
                elif variant == 'beat': beat['production_language'] = 'es'
                elif variant == 'script': raw = {'production_language': 'es', 'episodes': raw}
                elif variant == 'es_beat': beat['es'] = 'No.'
                elif variant == 'es_title': raw[0]['title_es'] = 'Otro'
                elif variant == 'es_tone': beat['delivery_es'] = 'Otra'
                elif variant == 'text_conflict': beat['text'] = 'A different sentence.'
                else: beat['en'] = ''
                root, (code, receipt) = self.init(raw, name=variant)
                self.assertEqual(code, 1, receipt); self.assertFalse(root.exists())
        with self.assertRaises(SystemExit):
            self.init(source(), None, 'no_selector')
        with self.assertRaisesRegex(ValueError, 'PRODUCTION_LANGUAGE'):
            pw.normalize_script(source(), self.names, language='bad!')

    def test_project_language_change_invalidates_old_plan(self):
        self.prepare()
        before = self.plan['input_sha256']
        self.p['production_language'] = 'es'
        self.assertNotEqual(before, d.input_subject(self.p, self.r, self.b, self.names))
        self.p['_path'] = str(self.pp)
        with self.assertRaisesRegex(ValueError, 'INTAKE_PRODUCTION_LANGUAGE_CONFLICT'):
            d.compose(self.p, self.r, self.b, self.names, self.plan)
        self.p.pop('_path')
        self.save()
        code, _ = self.command('compose', '--project', str(self.pp), '--plan', str(self.plan_path), '--out', str(self.candidate_path))
        self.assertEqual(code, 1); self.assertFalse(self.candidate_path.exists())

    def test_annotation_check_and_local_reading_bind_selected_language(self):
        self.prepare(); self.compose()
        adopted = pw._annotation_adopted_sources(self.p, self.names, self.pp.parent)
        self.assertEqual(adopted[self.b['story_units'][0]['id']][0]['text'], 'Yes. I am here.')
        report = pw.check(self.pp, 'draft')
        self.assertNotIn('INPUT_UNREADABLE_OR_SCHEMA_INVALID', {e['code'] for e in report['errors']})
        self.assertNotIn('ADOPTED_SCRIPT_INDEX_CHANGED', {e['code'] for e in report['errors']})
        before = rt.local_snapshot(pw, self.pp, 'EP01_A', scope='semantic')
        reading_before = fx.script_reading_subject(self.b, self.names, 'EP01_A', language='en')
        script_path = pw.resolve(self.p['sources']['script'], self.pp.parent)
        self.raw[0]['scenes'][0]['beats'][0]['delivery_en'] = 'Quiet and firm.'
        pw.write(script_path, self.raw)
        self.p['sources']['script'] = pw.ref(script_path, self.pp.parent)
        self.b['story_units'] = pw.normalize_script(self.raw, self.names, language='en')
        self.save()
        self.assertNotEqual(before, rt.local_snapshot(pw, self.pp, 'EP01_A', scope='semantic'))
        self.assertNotEqual(reading_before, fx.script_reading_subject(self.b, self.names, 'EP01_A', language='en'))

    def test_default_es_import_and_html_match_except_declared_notices_and_source_tail(self):
        self.prepare('es'); self.assertEqual(self.p['production_language'], 'es')
        # Exclude the old undefined offscreen alias defect from this language-only control.
        self.plan['scenes'][0]['initial_state'].pop('b')
        for event in self.plan['scenes'][0]['events']:
            event['shots'][0]['visibility']['offscreen_ids'] = []
        pw.write(self.plan_path, self.plan)
        self.compose()
        # Historical reading uses the unmarked batch contract. New construction
        # intentionally derives language at render time and has separate controls.
        self.b.pop('construction_contract')
        self.save()
        # Stored synthetic expected output is data, never an executable or rule fallback.
        snapshot = json.loads((Path(__file__).parent / 'fixtures' / 'r11_frozen_v5_es.json').read_text(encoding='utf-8'))
        self.assertEqual(snapshot['protocol'], 'drama-prompt-frozen-control/1')
        for key in ('script', 'names'):
            value = pw.load(pw.resolve(self.p['sources'][key], self.pp.parent))
            digest = hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                separators=(',', ':')).encode('utf-8')).hexdigest()
            self.assertEqual(digest, snapshot['inputs_sha256'][key])
        before = copy.deepcopy(snapshot['output'])
        self.assertEqual(hashlib.sha256(json.dumps(before, ensure_ascii=False, sort_keys=True,
            separators=(',', ':')).encode('utf-8')).hexdigest(), snapshot['output_sha256'])
        code = '''import json,sys
sys.path.insert(0,sys.argv[1])
import prompt_workflow as pw, fixed_export as fx
p,project,rp,resources,bp,batch=pw.read_task(sys.argv[2])
names=pw.load(pw.resolve(project['sources']['names'],p.parent))
raw=pw.load(pw.resolve(project['sources']['script'],p.parent))
print(json.dumps({'units':pw.normalize_script(raw,names),
 'html':fx.compile_export(pw,p)['00_提示词.html']['text']},ensure_ascii=False))
'''
        current = Path(__file__).resolve().parents[1] / 'scripts'
        def render(folder):
            return json.loads(subprocess.check_output([sys.executable, '-B', '-X', 'utf8', '-c', code,
                               str(folder), str(self.pp)]))
        after = render(current)
        voice_entry='<section id="voice-design"><h2>人物音色设计</h2>'
        current_voice_notice=('<p>现行音色视频样片默认6秒，两句连续表达；按自然语速需要调整。'
                              '缺音频不影响提示词文字与音色设计交付。实际样本生成后再核时长、音色与采用。</p>')
        self.assertEqual(before['html'].count(voice_entry),1)
        self.assertEqual(after['html'].count(voice_entry+current_voice_notice),1)
        before['html']=before['html'].replace(
            voice_entry,voice_entry+current_voice_notice).replace(
            '<p>素材待核，暂不可生成。</p>',
            '<p>素材待生成或待核；以下为文字提示词，实际媒体生成条件另核。</p>')
        # The archived sample section is replaced as a whole; never read or restore its contents.
        end_marker = '</section>'
        old_start = before['html'].index(voice_entry) + len(voice_entry + current_voice_notice)
        old_end = before['html'].index(end_marker, old_start)
        new_start = after['html'].index(voice_entry) + len(voice_entry + current_voice_notice)
        new_end = after['html'].index(end_marker, new_start)
        self.assertEqual(after['html'][new_start:new_end], '<h3>Maya · 样片制作方案已封存</h3>')
        before['html'] = before['html'][:old_start] + after['html'][new_start:new_end] + before['html'][old_end:]
        # Archived content is intentionally excluded; all remaining HTML stays exact.
        # This is the explicit new contract, not an old-contract byte control.
        # Normalize only the declared dialogue notice; all other HTML stays exact.
        old_notice='画内可见嘴部保持闭合、不对口型。'
        new_notice='画内可见嘴部不做台词口型。'
        notice_count=before['html'].count(old_notice)
        self.assertGreater(notice_count,0)
        self.assertEqual(after['html'].count(new_notice),notice_count)
        before['html']=before['html'].replace(old_notice,new_notice)
        # Approved shared sound rules moved to the segment header, not per-shot.
        old_route='全部原声源按对白栏连续发声；口部在画外的真实发言者不补口型、不因切镜停声。'
        self.assertEqual(before['html'].count(old_route), 1)
        before['html']=before['html'].replace(old_route, '')
        old_silent='画内人物与动物不说台词、不做台词口型；自然非语言动作与发声按本镜画面执行，不添加台词。'
        self.assertEqual(before['html'].count(old_silent), 2)
        before['html']=before['html'].replace(old_silent, '画内人物与动物不说台词、不做台词口型。')
        old_sound='声音：保留当前门内外距离与空间声，不盖发声。\n'
        common=('声音：保留当前门内外距离与空间声，不盖发声。；'
                '有依据的自然非语言动作与发声按本镜设计执行，不擅自新增发声；'
                '张口不自动添加发声，切镜不重启或截断原声。')
        dialogue=('现场对白按对白栏连续发声；口部在画外的真实发言者不补口型、不因切镜停声；非发言者不说台词。')
        self.assertEqual(before['html'].count(old_sound), 2)
        self.assertEqual(after['html'].count(common + dialogue + '\n'), 1)
        self.assertEqual(after['html'].count(common + '\n'), 1)
        before['html']=before['html'].replace(old_sound, common + dialogue + '\n', 1)
        before['html']=before['html'].replace(old_sound, common + '\n', 1)
        for old, new, count in (
            ('转场：开篇取景；切换至本镜设计取景\n', '转场：开篇：Image1004在敞门内侧回应门外访客。\n', 1),
            ('转场：切镜至本镜取景；切换至本镜设计取景\n', '转场：门合上后切到Image1004左手的手机屏幕，右掌仍抵住门板。\n', 2)):
            self.assertEqual(before['html'].count(old), count)
            self.assertEqual(after['html'].count(new), count)
            before['html']=before['html'].replace(old, new)
        # Preserve the whole old ES source and HTML except declared notices/tail.
        count = len(self.b['segments'])
        self.assertEqual(before['html'].count(pw.TAIL), count)
        self.assertEqual(after['html'].count(pw.SOURCE_TEXT_TAIL), count)
        self.assertNotIn(pw.TAIL, after['html'])
        before['html'] = before['html'].replace(pw.TAIL, pw.SOURCE_TEXT_TAIL)
        # Explicit Audio-reference mapping policy; source and all copied prompt text stay exact.
        self.assertEqual(before['html'].count('voiceA = 待补（无文件）'), 2)
        self.assertEqual(after['html'].count('voiceA = Maya'), 2)
        before['html']=before['html'].replace('voiceA = 待补（无文件）','voiceA = Maya')
        # Current fixed layout moves image notices/maps to one footer; legacy-layout tests stay exact.
        marker='<section id="missing-images">'
        self.assertEqual(after['html'].count(marker),1)
        planned={'Scene2007': 'Scene2007_本剧房内.png', 'Image1004': 'Image1004_Maya Hart.png', 'Prop3008': 'Prop3008_手机.png'}
        labels={'Scene2007': '本剧房内', 'Image1004': 'Maya Hart', 'Prop3008': '手机'}
        footer='<section id="missing-images"><h2>缺图与图片核对汇总</h2><pre>' + '\n'.join(
            code+' = '+filename+'（待补）；待补（无文件）；'+labels[code]+'；涉及：第01集 A段、第01集 B段'
            for code, filename in planned.items()) + '</pre></section>'
        self.assertEqual(after['html'].count(footer), 1)
        self.assertEqual(after['html'].count('<a href="#missing-images">缺图汇总</a> · '), 1)
        self.assertEqual(after['html'].count('<td>见页末图片汇总</td>'), 2)
        after['html']=after['html'].replace(footer, '', 1)
        after['html']=after['html'].replace('<a href="#missing-images">缺图汇总</a> · ','').replace('<td>见页末图片汇总</td>','<td>素材待核</td>')
        before['html']=before['html'].replace('<p>素材待生成或待核；以下为文字提示词，实际媒体生成条件另核。</p>','')
        for code, filename in planned.items():
            old=code+' = 待补（无文件）'
            new=code+' = '+filename+'（待补）'
            self.assertEqual(before['html'].count(old), 3)
            self.assertEqual(after['html'].count(new), 3)
            before['html']=before['html'].replace(old, new)
        # Verify the later episode-copy control and its data/script before the frozen comparison.
        button = ('<button type="button" aria-controls="episode-execution-0" '
                  'onclick="copyEpisode(\'episode-execution-0\',this)">复制本集执行内容</button>'
                  '<pre hidden tabindex="0" id="episode-execution-0"></pre>')
        self.assertEqual(after['html'].count(button), 1)
        after['html'] = after['html'].replace(button, '', 1)
        data_start = '<script type="application/json" id="episode-execution-0-data">'
        self.assertEqual(after['html'].count(data_start), 1)
        start = after['html'].index(data_start)
        end = after['html'].index('</script>', start) + len('</script>')
        execution = json.loads(after['html'][start + len(data_start):end-len('</script>')])
        assets = ['Scene2007｜本剧房内｜待补｜Scene2007_本剧房内.png',
                  'Image1004｜Maya Hart｜待补｜Image1004_Maya Hart.png',
                  'Prop3008｜手机｜待补｜Prop3008_手机.png']
        self.assertEqual(execution, {'episode': '01', 'planned': '0 秒（未排旁白）', 'segments': [
            {'id': 'EP01_A', 'label': 'A', 'planned': '0 秒（未排旁白）',
             'assets': assets + ['voiceA｜Maya｜音色引用']},
            {'id': 'EP01_B', 'label': 'B', 'planned': '0 秒（未排旁白）', 'assets': assets}]})
        parser = fx._HTML()
        parser.feed(after['html'])
        empty_group = '\n群像参考：\n无\n'
        for segment in self.b['segments']:
            prompt = parser.pre['prompt-' + segment['id']]
            self.assertEqual(prompt, pw.render_segment(self.p, self.r, self.b, segment))
            self.assertEqual(prompt.count(empty_group), 1)
            self.assertIn(empty_group + '场景：\n', prompt)
        after['html'] = after['html'][:start] + after['html'][end:]
        # r177 added the group section to every prompt. This fixture has no group assets.
        self.assertEqual(after['html'].count(empty_group), len(self.b['segments']))
        after['html'] = after['html'].replace(empty_group, '\n')
        script = '<script>' + fx.EPISODE_COPY_JS + '</script>'
        self.assertEqual(after['html'].count(script), 1)
        after['html'] = after['html'].replace(script, '', 1)
        self.assertEqual(before,after)
        legacy = pw.normalize_script(self.raw, self.names, False)
        self.assertNotIn('text_zh', legacy[0])

    def test_script_titles_only_deduplicate_same_language_and_episode(self):
        import html
        import re
        raw = source('es')
        raw[0]['episode'] = 11
        original = copy.deepcopy(raw)
        units = pw.normalize_script(raw, self.names, language='es')
        rows = fx.script_reading({'story_units': units, 'segments': []}, self.names, rows=[], language='es')
        for language, title, expected in (
            ('es', 'EPISODIO 11: Te devuelvo', 'Episodio 11: Te devuelvo'),
            ('es', 'episodio 011： Te devuelvo', 'Episodio 11: Te devuelvo'),
            ('es', 'Te devuelvo', 'Episodio 11: Te devuelvo'),
            ('es', 'EPISODIO 12: Te devuelvo', 'Episodio 11: EPISODIO 12: Te devuelvo'),
            ('es', 'Episode 11: Te devuelvo', 'Episodio 11: Episode 11: Te devuelvo'),
            ('es', 'EPISODIO 11:', 'Episodio 11: EPISODIO 11:'),
            ('es', 'EPISODIO 11 Te devuelvo', 'Episodio 11: EPISODIO 11 Te devuelvo'),
            ('en', 'EPISODE 11: An Open Door', 'Episode 11: An Open Door'),
            ('en', 'Episode 12: An Open Door', 'Episode 11: Episode 12: An Open Door'),
            ('en', 'Episodio 11: An Open Door', 'Episode 11: Episodio 11: An Open Door'),
            ('fr', 'Episode 11: La porte', '第 11: Episode 11: La porte'),
        ):
            with self.subTest(language=language, title=title):
                case = copy.deepcopy(rows)
                for row in case:
                    row['episode_title_' + language] = title
                    row['name_' + language] = row.get('name_es', '')
                    row['tone_' + language] = row.get('tone_es', '')
                before = copy.deepcopy(case)
                result = fx._reading_html(case, [], self.names, ['11'], language=language)
                heading = html.unescape(re.search(r'<h3>(.*?)</h3>', result).group(1))
                self.assertIn('<br>' + expected, heading)
                self.assertEqual(case, before)
        self.assertEqual(raw, original)

    def test_name_en_alias_and_canonical_name_compatibility(self):
        self.assertEqual(reference_text.identity_forms({'name': 'Maya', 'name_es': 'Anterior', 'name_en': 'Maya Hart'}),
                         ['Maya', 'Anterior', 'Maya Hart'])
        self.prepare(); self.compose()
        self.assertIn('Maya Hart', pw.render_segment(self.p, self.r, self.b, self.b['segments'][0]))

    def test_english_single_segment_voice_keeps_description_only_contract(self):
        self.prepare(); self.compose()
        self.b['appearances'] = {'coverage': 'full_adopted_script', 'entities': [
            {'entity_id': 'a', 'segments': ['EP01_A']}]}
        route = self.r['voice_routes'][0]
        route['design'] = {'mode': 'description_only'}
        errors = []
        pw.validate_voices(self.r, self.b, self.names, 'draft', lambda *e: errors.append(e), lambda *e: None)
        self.assertEqual(errors, [])
        self.assertEqual(render_fixture_voice(route), self.names['a']['voice'])
        self.assertIsNone(route['code']); self.assertIsNone(route['resource_id'])

    def test_english_tone_change_does_not_invalidate_unrelated_far_segment(self):
        from test_bilingual_dependencies import BilingualDependencies
        fixture = BilingualDependencies()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        f = fixture.f
        f.p['production_language'] = 'en'
        f.p['config']['language'] = 'American English'
        for episode in f.raw:
            episode['production_language'] = 'en'
            episode['title_en'] = 'Open Door ' + str(episode['episode'])
            episode.pop('title_es')
            for scene in episode['scenes']:
                scene.pop('heading_es')
                scene['title_en'] = 'INT. APARTMENT - NIGHT'
                for beat in scene['beats']:
                    beat.pop('es')
                    beat['en'] = 'She holds the paper.' if beat['type'] == 'action' else 'Yes. I am here.'
                    if 'delivery_es' in beat:
                        beat.pop('delivery_es'); beat['delivery_en'] = 'Calm and clear.'
        def sync():
            pw.write(f.script, f.raw)
            f.p['sources']['script'] = pw.ref(f.script, f.pp.parent)
            f.b['story_units'] = pw.normalize_script(f.raw, f.names, language='en')
            pw.save_task(f.pp, f.p, f.rp, f.r, f.bp, f.b)
        sync()
        before = fixture.local()
        f.raw[0]['scenes'][0]['beats'][1]['delivery_en'] = 'Quiet and firm.'
        sync()
        after = fixture.local()
        self.assertNotEqual(before['EP01_A'], after['EP01_A'])
        self.assertEqual(before['EP02_B'], after['EP02_B'])


if __name__ == '__main__': unittest.main()
