"""Synthetic r83 structure/display regressions, never a real-shot or listening test."""
import copy
import unittest
from unittest import mock

from test_voice_video import current_design, sample
from test_workflow import w
import test_generation_voice_and_gaze as generation_support
import voice_video


class VoiceEmotionR83(unittest.TestCase):
    def setUp(self):
        self.project, self.names, self.route, self.resources, self.batch = sample()
        self.route['design'] = current_design(self.route['design'])

    def findings(self):
        return voice_video.findings(self.route, self.project, self.resources, self.names)

    def prompt(self):
        return w.voice_prompt(self.route, self.project, self.resources, self.names)

    def test_missing_photography_does_not_hide_blank_performance(self):
        shot = self.route['design']['video']['variants'][0]['shots'][0]
        shot['photography'] = None
        shot['speech'][0]['performance'] = ' '
        codes = {row[0] for row in self.findings()}
        self.assertIn('COLUMN_PHOTOGRAPHY_REQUIRED', codes)
        self.assertIn('VOICE_VIDEO_SPEECH_REQUIRED', codes)
        with self.assertRaisesRegex(ValueError, 'VOICE_VIDEO_SPEECH_REQUIRED'):
            self.prompt()

    def test_missing_photography_does_not_erase_valid_spoken_sequence(self):
        self.route['design']['video']['variants'][0]['shots'][0]['photography'] = None
        codes = {row[0] for row in self.findings()}
        self.assertIn('COLUMN_PHOTOGRAPHY_REQUIRED', codes)
        self.assertNotIn('VOICE_VIDEO_LINES_ONCE_IN_ORDER', codes)

    def test_blank_missing_or_nontext_performance_rejects_check_and_render(self):
        speech = self.route['design']['video']['variants'][0]['shots'][0]['speech'][0]
        for value in ('', ' \t ', None, False, 4, [], {}):
            with self.subTest(value=value):
                speech['performance'] = value
                errors = []
                w.validate_voices(self.resources, self.batch, self.names, 'draft',
                    lambda *row: errors.append(row), lambda *row: None, project=self.project)
                self.assertIn('VOICE_VIDEO_SPEECH_REQUIRED', {row[0] for row in errors})
                with self.assertRaisesRegex(ValueError, 'VOICE_VIDEO_SPEECH_REQUIRED'):
                    self.prompt()
        speech.pop('performance')
        self.assertIn('VOICE_VIDEO_SPEECH_REQUIRED', {row[0] for row in self.findings()})
        with self.assertRaisesRegex(ValueError, 'VOICE_VIDEO_SPEECH_REQUIRED'):
            self.prompt()

    def test_direct_emotion_and_same_main_emotion_render_for_all_four_modes(self):
        variant = self.route['design']['video']['variants'][0]
        expressions = ['温柔招呼，语气清楚', '温柔提醒，语气清楚']
        for shot, expression in zip(variant['shots'], expressions):
            shot['speech'][0]['performance'] = expression
        before = copy.deepcopy(self.route)
        for mode in ('dialogue', 'offscreen', 'vo', 'os'):
            with self.subTest(mode=mode):
                variant['mode'] = mode
                self.route['modes'] = [mode]
                with mock.patch('pathlib.Path.is_file', side_effect=AssertionError('No Audio probe')), \
                     mock.patch('pathlib.Path.read_bytes', side_effect=AssertionError('No Audio read')):
                    prompt = self.prompt()
                    review = voice_video.review_view(self.route, self.project, self.resources, self.names)
                for line, expression in zip(self.route['design']['sample_lines'], expressions):
                    self.assertIn('（' + voice_video.MODES[mode] + '；' + expression + '）：“' + line + '”', prompt)
                self.assertNotIn('Audio1001', prompt)
                self.assertFalse(review['quality_verified_by_tool'])
                self.assertEqual(review['variants'][0]['prompt'], prompt)
        self.route['modes'] = before['modes']
        variant['mode'] = before['design']['video']['variants'][0]['mode']
        self.assertEqual(self.route, before)

    def test_short_strong_expression_and_long_legacy_text_are_not_rewritten(self):
        shots = self.route['design']['video']['variants'][0]['shots']
        expressions = ['愤怒质问，语气强硬', ' 悲痛中仍要把话说完；' + '末词落定后再接下一句。' * 45 + ' ']
        for shot, expression in zip(shots, expressions):
            shot['speech'][0]['performance'] = expression
        before = copy.deepcopy(self.route)
        prompt = self.prompt()
        for expression in expressions:
            self.assertIn('；' + expression + '）', prompt)
        self.assertEqual(self.route, before)

    def test_nonempty_text_does_not_claim_semantic_quality(self):
        speech = self.route['design']['video']['variants'][0]['shots'][0]['speech'][0]
        for expression in ('愤怒', '把最后一个字留给对方', '悲痛恳求，话语急切'):
            with self.subTest(expression=expression):
                speech['performance'] = expression
                review = voice_video.review_view(self.route, self.project, self.resources, self.names)
                self.assertFalse(review['quality_verified_by_tool'])
                self.assertIsNotNone(review['variants'][0]['prompt'])
                self.assertNotIn('VOICE_VIDEO_SPEECH_REQUIRED', {row[0] for row in review['findings']})

    def test_empty_sample_expression_rejects_shared_prepare_and_compose(self):
        fixture = generation_support.GenerationVoiceVideo()
        fixture.setUp()
        sample_speech = fixture.r['voice_routes'][0]['design']['video']['variants'][0]['shots'][0]['speech'][0]
        for mutation in ('blank', 'missing', 'nontext', 'blank_and_missing_photo'):
            with self.subTest(mutation=mutation):
                sample_speech['performance'] = None if mutation == 'nontext' else ' '
                if mutation == 'missing':
                    sample_speech.pop('performance')
                if mutation == 'blank_and_missing_photo':
                    fixture.r['voice_routes'][0]['design']['video']['variants'][0]['shots'][0]['photography'] = None
                fixture.plan['input_sha256'] = generation_support.d.input_subject(fixture.p, fixture.r, fixture.b, fixture.n)
                before = copy.deepcopy((fixture.p, fixture.r, fixture.b, fixture.n, fixture.plan))
                for operation in (fixture.prepare, lambda: generation_support.d.compose(
                        fixture.p, fixture.r, fixture.b, fixture.n, fixture.plan)):
                    with self.assertRaisesRegex(ValueError, 'DRAFT_VOICE_VIDEO_INVALID.*VOICE_VIDEO_SPEECH_REQUIRED'):
                        operation()
                    self.assertEqual((fixture.p, fixture.r, fixture.b, fixture.n, fixture.plan), before)


if __name__ == '__main__':
    unittest.main()
