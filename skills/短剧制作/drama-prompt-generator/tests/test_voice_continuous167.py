"""Synthetic text checks; actual timing and listening remain unverified."""
import copy
import unittest
from test_voice_video import sample, current_design
import voice_video as vv


class VoiceContinuous(unittest.TestCase):
    def setUp(self):
        self.p, self.n, self.r, self.resources, self.batch = sample()
        self.r['design'] = current_design(self.r['design'])
        self.r['design']['sample_lines'] = ['You betrayed me!', 'Tell me why!']
        shots = self.r['design']['video']['variants'][0]['shots']
        shots[0]['speech'][0]['performance'] = '愤怒控诉，咬紧字头'
        shots[1]['speech'][0]['performance'] = '急促追问，重读why'

    def codes(self):
        return {x[0] for x in vv.findings(self.r, self.p, self.resources, self.n)}

    def one_shot(self, duration):
        self.r['design']['target_seconds'] = duration
        shots = self.r['design']['video']['variants'][0]['shots']
        shots[0]['duration'] = duration
        shots[0]['speech'] += shots[1]['speech']
        del shots[1:]

    def test_one_shot_five_six_eight_seconds_and_render(self):
        for seconds in (5, 6, 8):
            with self.subTest(seconds=seconds):
                self.setUp(); self.one_shot(seconds)
                self.assertEqual(self.codes(), set())
                body = vv.render(self.r, self.p, self.resources, self.n)
                self.assertIn('两句清晰紧接', body)
                self.assertIn('愤怒控诉，咬紧字头', body)
                self.assertIn('急促追问，重读why', body)
                self.assertIn(body, vv.review_view(self.r, self.p, self.resources, self.n)['variants'][0]['prompt'])

    def test_old_ten_second_four_shot_silence_is_rejected(self):
        shots = self.r['design']['video']['variants'][0]['shots']
        shots.extend(copy.deepcopy(shots))
        for i, shot in enumerate(shots):
            shot['duration'] = 2.5
            shot['photography'].update(relation='opening' if i == 0 else 'cut', unit_id='u'+str(i))
            shot['transition'] = '开篇' if i == 0 else '切换取景'
            if i >= 2: shot['speech'] = []
        self.r['design']['target_seconds'] = 10
        self.assertIn('VOICE_VIDEO_SPEECH_REQUIRED', self.codes())
        with self.assertRaises(ValueError): vv.render(self.r, self.p, self.resources, self.n)

    def test_empty_duration_sequence_and_count_boundaries(self):
        shots = self.r['design']['video']['variants'][0]['shots']
        shots[0]['speech'] = []
        self.assertIn('VOICE_VIDEO_SPEECH_REQUIRED', self.codes())
        self.setUp(); shots = self.r['design']['video']['variants'][0]['shots']
        shots[1]['speech'][0]['line_index'] = 0
        self.assertIn('VOICE_VIDEO_LINES_ONCE_IN_ORDER', self.codes())
        self.setUp(); self.one_shot(6)
        self.r['design']['video']['variants'][0]['shots'][0]['duration'] = 7
        self.assertIn('VOICE_VIDEO_SHOT_DURATION', self.codes())
        self.assertIn('VOICE_VIDEO_DURATION_TOTAL', self.codes())
        self.setUp(); self.r['design']['sample_lines'].append('A third line.')
        self.assertIn('VOICE_DESIGN_TWO_LINES', self.codes())
        for n in (4, 10.1, 0, True, float('nan')):
            self.r['design']['target_seconds'] = n
            self.assertIn('VOICE_VIDEO_TARGET_5_TO_10S', self.codes())

    def test_media_limit_remains_ten(self):
        self.assertEqual(vv.sample_duration_limit({'sample_contract': vv.CONTRACT}), 10)


if __name__ == '__main__':
    unittest.main()
