"""V3 sentence presentation through real render/export; synthetic text only."""
import copy
import html
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import fixed_export as fx
import prompt_presentation as presentation
import prompt_workflow as w
import voice_video
from test_voice_video import current_design, sample
from test_workflow167 import fixed_fixture


class PresentationV3Integration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='a-v3-')
        self.f = fixed_fixture(Path(self.tmp.name) / 'fixture')
        self.f.p['_path'] = str(self.f.pp)
        self.f.p['config'].update(presentation_version=3, frame='9:16',
                                  fixed_opening=presentation.UNIFIED_OPENING)
        self.seg = self.f.b['segments'][0]
        first = self.seg['shots'][0]
        self.seg['shots'] = [copy.deepcopy(first) for _ in range(3)]
        self.unit = next(u for u in self.f.b['story_units'] if u['id'] == first['speech'][0]['unit_id'])
        self.unit['text'] = 'La puerta nunca se abrió.'
        for shot, (a, b) in zip(self.seg['shots'], [(0, 8), (8, 16), (16, len(self.unit['text']))]):
            shot['speech'][0].update(start=a, end=b, window_start=0, window_end=2,
                                     performance='压住疑惑，平稳讲述')

    def tearDown(self):
        self.tmp.cleanup()

    def render(self):
        return w.render_segment(self.f.p, self.f.r, self.f.b, self.seg)

    @staticmethod
    def shots(text):
        return re.split(r'\n(?=分镜\d+ )', text)[1:]

    def test_approved_A_cannot_fall_back_to_legacy_display(self):
        self.f.p['config']['presentation_version'] = 2
        self.assertEqual(presentation.version(self.f.p), 2)
        self.f.p['speech_presentation_contract'] = presentation.A_STYLE_CONTRACT
        with self.assertRaisesRegex(ValueError, 'A_STYLE_PRESENTATION_REQUIRED'):
            self.render()
        w.write(self.f.pp, self.f.p)
        report = w.check(self.f.pp, 'plan')
        self.assertEqual(report['status'], 'BLOCKED')
        self.assertIn(('A_STYLE_PRESENTATION_REQUIRED', 'config.presentation_version'),
                      {(item['code'], item['where']) for item in report['errors']})
        self.f.p['config']['presentation_version'] = 3
        self.assertEqual(self.render().count(self.unit['text']), 1)

    def test_vo_three_shots_whole_once_continues_without_mutation(self):
        before = copy.deepcopy(self.f.b)
        result = self.render()
        shots = self.shots(result)
        self.assertEqual(result.count(self.unit['text']), 1)
        self.assertIn('旁白：（VO 画外旁白；画内人物与动物不说台词、不按本镜旁白或内心声对口型）', shots[0])
        self.assertIn('压住疑惑，平稳讲述', shots[0])
        for shot in shots[1:]:
            line = next(line for line in shot.splitlines() if line.startswith('旁白：'))
            self.assertIn('延续上一镜', line)
            self.assertIn('压住疑惑，平稳讲述', line)
            self.assertNotEqual(line, '旁白：无')
            self.assertNotIn('“', line)
        self.assertEqual(self.f.b, before)

    def test_dialogue_speaker_listener_speaker_keeps_identity_and_mouth(self):
        dialogue = next(u for u in self.f.b['story_units'] if u['type'] == 'dialogue')
        source = dialogue['text']
        template = self.f.b['segments'][1]['shots'][0]['speech'][0]
        self.f.b['segments'][1]['shots'][0]['speech'] = []
        listener = copy.deepcopy(next(item for item in self.f.r['items'] if item['id'] == 'r1'))
        listener.update(id='r4', entity_id='narrator', code='Image1002')
        self.f.r['items'].append(listener)
        for i, (shot, (a, b)) in enumerate(zip(self.seg['shots'], [(0, 5), (5, 11), (11, len(source))])):
            shot['speech'] = [dict(template, start=a, end=b, window_start=0, window_end=2,
                                   performance='带着疑惑，清楚追问')]
            if i == 1:
                shot['visible_ids'] = ['narrator']
                shot['resource_ids'] = ['r4', 'r2', 'r3']
                for field in ('space', 'picture', 'framing'):
                    shot[field] = shot[field].replace('Inés', 'Narradora')
                shot['continuity']['end_state'] = shot['continuity']['end_state'].replace('Inés', 'Narradora')
        text = self.render()
        shots = self.shots(text)
        self.assertEqual(text.count(source), 1)
        for shot in shots:
            line = next(line for line in shot.splitlines() if line.startswith('对白：'))
            self.assertIn('Inés Audio1005', line)
        self.assertIn('现场对白', shots[0])
        self.assertIn('嘴唇自然开合，随当前对白同步', shots[0])
        self.assertIn('画外现场对白', shots[1])
        self.assertIn('画内可见嘴部不做台词口型', shots[1])
        self.assertNotIn('嘴唇自然开合，随当前对白同步', shots[1])
        self.assertIn('对口型', shots[2])
        self.assertNotIn('仅Image1001对口型', shots[1])
        for version in (1, 2):
            self.f.p['config']['presentation_version'] = version
            self.assertNotIn('嘴唇自然开合，随当前对白同步', self.render())

    def test_same_shot_ending_old_and_starting_new_uses_one_column_two_lines(self):
        self.unit['text'] = 'La puerta se abrió. Nadie entró.'
        split = len('La puerta se abrió.')
        template = self.seg['shots'][0]['speech'][0]
        self.seg['shots'][0]['speech'] = [dict(template, start=0, end=8, window_start=0, window_end=2)]
        self.seg['shots'][1]['speech'] = [
            dict(template, start=8, end=split, window_start=0, window_end=1),
            dict(template, start=split, end=split + 7, window_start=1, window_end=2)]
        self.seg['shots'][2]['speech'] = [dict(template, start=split + 7,
                                              end=len(self.unit['text']), window_start=0, window_end=2)]
        shots = self.shots(self.render())
        middle = shots[1].split('旁白：', 1)[1].split('\n对白：', 1)[0]
        self.assertIn('延续上一镜', middle)
        self.assertIn('“ Nadie entró.”', middle)
        self.assertEqual(len(middle.splitlines()), 2)
        self.assertNotIn('旁白：', middle)
        self.assertIn('延续上一镜最后起声的同一句', shots[2])
        self.assertNotIn('Nadie entró.', shots[2])

    def test_authored_performance_still_rejects_injected_newline(self):
        self.seg['shots'][0]['speech'][0]['performance'] += '\n额外标题：台词总表'
        with self.assertRaisesRegex(ValueError, 'PROMPT_TEMPLATE_'):
            self.render()

    def test_wrong_single_speaker_or_mode_cannot_emit_complete_sentence(self):
        vid = self.seg['shots'][0]['speech'][0]['voice_id']
        route = next(value for value in self.f.r['voice_routes'] if value['id'] == vid)
        original = copy.deepcopy(route)
        for field, value in (('entity_id', 'ines'), ('modes', ['dialogue'])):
            with self.subTest(field=field):
                route.clear()
                route.update(copy.deepcopy(original))
                route[field] = value
                with self.assertRaisesRegex(ValueError, 'SPEAKER_OR_MODE_AUDIO_MISMATCH'):
                    self.render()

    def test_later_performance_in_merged_sentence_still_rejects_placeholder(self):
        shot = self.seg['shots'][0]
        template = shot['speech'][0]
        shot['speech'] = [dict(template, start=0, end=8, window_start=0, window_end=1),
                          dict(template, start=8, end=16, window_start=1, window_end=2,
                               performance='@unknown_reference')]
        self.seg['shots'][1]['speech'] = []
        with self.assertRaisesRegex(ValueError, 'PLACEHOLDER|REFERENCE'):
            self.render()

    def test_two_os_fragments_in_same_shot_keep_old_narration_line(self):
        self.unit['type'] = 'os'
        shot = self.seg['shots'][0]
        template = shot['speech'][0]
        shot['speech'] = [dict(template, start=0, end=4, window_start=0, window_end=1),
                          dict(template, start=4, end=8, window_start=1, window_end=2)]
        current = next(line for line in self.render().splitlines() if line.startswith('旁白：'))
        self.f.p['config']['presentation_version'] = 2
        old = next(line for line in self.render().splitlines() if line.startswith('旁白：'))
        self.assertEqual(current, old)

    def test_os_keeps_actual_fragments(self):
        self.unit['type'] = 'os'
        text = self.render()
        for shot, (a, b) in zip(self.shots(text), [(0, 8), (8, 16), (16, len(self.unit['text']))]):
            self.assertIn(self.unit['text'][a:b], shot)
            self.assertNotIn('延续上一镜旁白', shot)

    def test_old_versions_keep_fragment_output(self):
        for version in (1, 2):
            with self.subTest(version=version):
                self.f.p['config']['presentation_version'] = version
                text = self.render()
                self.assertNotIn(self.unit['text'], text)
                for shot, (a, b) in zip(self.shots(text), [(0, 8), (8, 16), (16, len(self.unit['text']))]):
                    self.assertIn(self.unit['text'][a:b], shot)
                    self.assertNotIn('延续上一镜旁白', shot)

    def test_export_table_outside_copy_and_camera_parameters_preserved(self):
        w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        self.f.p['_path'] = str(self.f.pp)
        document = fx.compile_export(w, self.f.pp)['00_提示词.html']['text']
        article = re.search(r'<article id="segment-EP01_A">(.*?)</article>', document, re.S).group(1)
        pre = re.search(r'<pre id="prompt-EP01_A">(.*?)</pre>', article, re.S)
        self.assertIsNotNone(pre)
        self.assertEqual(html.unescape(pre.group(1)), self.render())
        above = html.unescape(article[:pre.start()])
        for value in ('参考台本（计划）', '计划声窗', '声型', '真实发声者', 'Audio', '完整原句', self.unit['text']):
            self.assertIn(value, above)
        self.assertNotIn('参考台本（计划）', html.unescape(pre.group(1)))
        for shot in self.shots(html.unescape(pre.group(1))):
            lens = next(line for line in shot.splitlines() if line.startswith('镜头：'))
            for value in ('1.5', '2', '平视', 'Image1001上身、右手纸张与门同框', '50mm', 'f/2.8', '中浅景深'):
                self.assertIn(value, lens)
        execution = re.search(r'<script type="application/json" id="episode-execution-\d+-data">(.*?)</script>', document, re.S)
        self.assertIsNotNone(execution)
        self.assertNotIn('参考台本（计划）', html.unescape(execution.group(1)))


class VoiceSampleCompatibility(unittest.TestCase):
    def test_current_vo_prefix_preserves_lines_owner_and_other_modes(self):
        project, names, route, resources, _ = sample()
        route['design'] = current_design(route['design'])
        project['workflow_contract_version'] = '1.6.7-a'
        project['config'].update(presentation_version=3, frame='9:16', fixed_opening=presentation.UNIFIED_OPENING)
        route['design']['sample_lines'] = ['You betrayed me!', 'Tell me why!']
        variants = route['design']['video']['variants']
        variants[0]['mode'] = 'vo'
        shots = variants[0]['shots']
        shots[0]['speech'][0]['performance'] = '愤怒控诉，咬紧字头'
        shots[1]['speech'][0]['performance'] = '急促追问，重读 why'
        saved = copy.deepcopy(route)
        text = voice_video.render(route, project, resources, names)
        voice_lines = [line for line in text.splitlines() if line.startswith('旁白：')]
        prefix = '旁白：（VO 画外旁白；画内人物与动物不说台词、不按本镜旁白或内心声对口型）'
        self.assertEqual(voice_lines, [prefix + 'voiceA（愤怒控诉，咬紧字头）：“You betrayed me!”',
                                      prefix + 'voiceA（急促追问，重读 why）：“Tell me why!”'])
        self.assertIn('分镜02 3—6秒', text)
        self.assertIn('全片仅此人出镜与发声', text)
        self.assertIn('同一本人声线', text)
        self.assertEqual(voice_video.review_view(route, project, resources, names)['variants'][0]['prompt'], text)
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC-voice-preview-') as root:
            prepared = voice_video.prepare_route(route, project, resources, names, root=root)
        self.assertEqual(prepared['review_view']['variants'][0]['prompt'], text)
        self.assertEqual(w.voice_prompt(route, project, resources, names), text)
        self.assertEqual(route, saved)
        project['workflow_contract_version'] = '1.6.5-a'
        project['config']['presentation_version'] = 1
        older = voice_video.render(route, project, resources, names)
        self.assertIn('voiceA（VO；愤怒控诉，咬紧字头）：“You betrayed me!”', older)
        self.assertNotIn('VO 画外旁白；', older)
        project['workflow_contract_version'] = '1.6.7-a'
        project['config']['presentation_version'] = 3
        route['modes'].append('os')
        variants[0]['mode'] = 'os'
        os_text = voice_video.render(route, project, resources, names)
        self.assertIn('voiceA（内心OS；愤怒控诉，咬紧字头）：“You betrayed me!”', os_text)
        self.assertNotIn('VO 画外旁白；', os_text)
        variants[0]['mode'] = 'dialogue'
        dialogue = voice_video.render(route, project, resources, names)
        self.assertIn('对白：Maya Hart voiceA（现场对白；愤怒控诉，咬紧字头）：“You betrayed me!”', dialogue)
        self.assertNotIn('VO 画外旁白；', dialogue)
        route['modes'].append('offscreen')
        variants[0]['mode'] = 'offscreen'
        for shot in shots: shot['mouth_visible'] = False
        offscreen = voice_video.render(route, project, resources, names)
        self.assertIn('Maya Hart voiceA（画外现场对白；愤怒控诉，咬紧字头）：“You betrayed me!”', offscreen)
        self.assertNotIn('VO 画外旁白；', offscreen)

    def test_v2_v3_sample_identical(self):
        project, names, route, resources, _ = sample()
        route['design'] = current_design(route['design'])
        project['workflow_contract_version'] = '1.6.7-a'
        project['config'].update(presentation_version=2, frame='9:16', fixed_opening=presentation.UNIFIED_OPENING)
        old = voice_video.render(route, project, resources, names)
        project['config']['presentation_version'] = 3
        self.assertEqual(voice_video.render(route, project, resources, names), old)


if __name__ == '__main__':
    unittest.main()
