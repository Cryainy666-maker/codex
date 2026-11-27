"""Candidate language controls: finite text/structure evidence, never media approval."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs, d, pw
import test_source_text_tail as source_support
from test_voice_video import sample
import text_contract
from workflow_contract import narration_mouth, LEGACY_NARRATION_MOUTH

NATURAL = 'NARRATION_NATURAL_MOUTH_SOURCE_REVIEW'
SPEECH = 'NARRATION_VISIBLE_MOUTH_ACTION_NEEDS_REVIEW'


from workflow_contract import _voice_prompt as render_fixture_voice

class PromptLanguage88(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]
        self.b['story_units'][0]['type'] = 'vo'
        self.raw.update(picture='Image1004受惊张口，随后合上嘴。', changes={},
                        action_phases=[], action_seconds=.5, sfx='无')

    def compose(self):
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        return d.compose(self.p, self.r, self.b, self.n, self.plan)

    def findings(self):
        return text_contract.findings(self.p, self.r, self.compose(), self.n)

    def prepare(self):
        items, errors = d.planning_items(self.r)
        self.assertFalse(errors)
        return d.prepare_shot(self.raw, self.scene['initial_state'], self.n, items,
            self.scene, units={u['id']: u for u in self.b['story_units']}, project=self.p)

    def test_vo_and_os_natural_mouth_do_not_shift_voice_hide_face_or_add_sound(self):
        for mode in ('vo', 'os'):
            with self.subTest(mode=mode):
                self.b['story_units'][0]['type'] = mode
                before = copy.deepcopy((self.raw, self.b['story_units'], self.r['voice_routes']))
                view = self.prepare()
                result, body = source_support.SourceTextTailTests().render(self.p, self.r, self.b, self.n, self.plan)
                self.assertEqual(view['sound_context']['narration_mouth_instruction'], narration_mouth(self.p))
                prefix = narration_mouth(self.p)
                if mode == 'vo':
                    prefix = '（VO 画外旁白；' + prefix[1:]
                self.assertIn('旁白：' + prefix, body)
                self.assertNotIn('不张嘴', body)
                self.assertEqual(result['segments'][0]['shots'][0]['speech'], self.raw['speech'])
                self.assertEqual(self.raw['visibility']['mouth_visible_ids'], ['a'])
                self.assertIn('受惊张口', body)
                self.assertIn('“Sí. Estoy aquí.”', body)
                self.assertEqual(self.raw, before[0])
                self.assertEqual(self.b['story_units'], before[1])
                self.assertNotIn('尖叫', body)

    def test_natural_attention_is_neutral_and_never_a_semantic_pass(self):
        for picture in ('Image1004自然张口受惊。', 'Image1004张嘴后没有说话。',
                        'Image1004刚张口，随后合上嘴。',
                        'Image1004张口受惊，没有低声嘀咕。',
                        'Image1004张口受惊，没有跟着旁白做口型。'):
            with self.subTest(picture=picture):
                self.raw['picture'] = picture
                rows = self.findings()
                self.assertIn(NATURAL, {row['code'] for row in rows})
                self.assertNotIn(SPEECH, {row['code'] for row in rows})
                self.assertTrue(all(row['level'] == 'warning' for row in rows if row['code'] == NATURAL))
                self.assertNotIn('semantic_pass', str(rows))

    def test_explicit_voice_or_lip_sync_and_verbal_reply_keep_risk_attention(self):
        for picture in ('Image1004张嘴说出旁白原句。', 'Image1004嘴唇随原句开合。',
                        'Image1004按旁白原句对口型。', 'Image1004嘴唇随旁白开合。', 'Image1004读出内心声。',
                        'Image1004压低声音耳语。', 'Image1004张口骂回去。',
                        'Image1004跟着旁白做口型。', 'Image1004自然张口，低声嘀咕。'):
            with self.subTest(picture=picture):
                self.raw['picture'] = picture
                self.assertIn(SPEECH, {row['code'] for row in self.findings()})

    def test_natural_opening_cannot_mask_later_speech_risk(self):
        self.raw['picture'] = 'Image1004自然张嘴受惊，随后合上嘴；Image1004嘴唇随原句开合。'
        codes = {row['code'] for row in self.findings()}
        self.assertTrue({SPEECH, NATURAL}.issubset(codes))

    def test_negative_literal_bag_and_offscreen_are_not_visible_mouth_events(self):
        for picture in ('Image1004没有张嘴。', 'Image1004不跟着旁白做口型。',
                        'Image1004没有低声嘀咕。', 'Image1004把纸袋张口朝上放桌。',
                        'Image1004没有张口骂回去。',
                        'Image1004看着屏幕原文：“她张口骂回去”。', '画外imageA张口。'):
            with self.subTest(picture=picture):
                self.raw['picture'] = picture
                self.assertFalse({SPEECH, NATURAL}.intersection(row['code'] for row in self.findings()))

    def test_fast_action_fits_normal_shot_without_changing_declared_speed(self):
        self.raw['duration'] = 1.2
        self.raw['speech'][0].update(window_start=0, window_end=1.2)
        prepared = self.prepare()
        self.assertEqual(prepared['action_seconds'], .5)
        self.assertEqual(prepared['duration'], 1.2)
        self.assertIn('受惊张口', prepared['picture'])
        self.assertNotIn('慢动作', prepared['picture'])

    def test_half_second_person_shot_preserves_budget_and_window(self):
        self.raw['duration'] = .5
        self.raw['speech'][0].update(window_start=0, window_end=.5)
        self.p['config']['segment_max'] = 30
        prepared = self.prepare()
        composed = self.compose()['segments'][0]['shots'][0]
        for shot in (prepared, composed):
            self.assertEqual(shot['duration'], .5)
            self.assertEqual(shot['action_seconds'], .5)
            self.assertEqual(shot['speech'][0]['window_start'], 0)
            self.assertEqual(shot['speech'][0]['window_end'], .5)

    def test_actual_preparation_includes_judgment_without_filling_or_changing_raw(self):
        before = copy.deepcopy(self.raw)
        view = self.prepare()
        self.assertIn('动作、声句和反应可同时进行', view['sound_context']['writing'])
        self.assertIn('同一摄影跨段按整链累计', view['sound_context']['writing'])
        self.assertEqual(self.raw, before)
        self.assertNotIn('content_verified', view)

    def test_legacy_preparation_and_render_retain_closed_mouth_literal(self):
        result = self.compose()
        self.p['workflow_contract_version'] = '1.6.5-a'
        view = self.prepare()
        self.assertEqual(view['sound_context']['narration_mouth_instruction'], LEGACY_NARRATION_MOUTH)
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC-r88-legacy-') as folder:
            root = Path(folder)
            (root / 'names.json').write_text(json.dumps(self.n), encoding='utf-8')
            self.p['_path'] = str(root / 'project.json')
            self.p['sources']['names'] = {'path': 'names.json'}
            self.p['config']['fixed_opening'] = '写实。'
            body = pw.render_segment(self.p, self.r, result, result['segments'][0])
        self.assertIn('旁白：' + LEGACY_NARRATION_MOUTH, body)
        self.assertNotIn(narration_mouth({'workflow_contract_version':'1.6.7-a'}), body)

    def test_ordinary_visible_dialogue_still_has_its_original_speaker_and_lipsync(self):
        self.b['story_units'][0]['type'] = 'dialogue'
        self.raw['picture'] = 'Image1004面向门外，自然回答。'
        _, body = source_support.SourceTextTailTests().render(self.p, self.r, self.b, self.n, self.plan)
        self.assertIn('仅Image1004对口型', body)
        self.assertIn('Ana Audio1001（现场对白；', body)
        self.assertIn('旁白：无', body)


class VoiceLanguage88(unittest.TestCase):
    def test_current_voice_video_policy_matches_normal_narration_and_keeps_words(self):
        p, names, route, resources, _ = sample()
        p['workflow_contract_version'] = '1.6.7-a'
        route['design']['video']['variants'][0]['mode'] = 'vo'
        route['design']['video']['variants'][0]['shots'][0]['picture'] = 'imageA自然张嘴后微笑。'
        before = copy.deepcopy(route)
        body = render_fixture_voice(route, p, resources, names)
        self.assertIn('旁白：' + narration_mouth(p), body)
        self.assertNotIn('VO 画外旁白', body)
        self.assertNotIn('不张嘴', body)
        self.assertEqual(body.count('“Hello, Tom & Ana.”'), 1)
        self.assertEqual(body.count('“Come here.”'), 1)
        self.assertEqual(route, before)


if __name__ == '__main__':
    unittest.main()
