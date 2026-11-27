"""Timing presentation regressions; these do not establish audible delivery."""
import copy
import json
import re
import tempfile
import unittest
from pathlib import Path

from test_workflow import Fixture, w
from test_narration_rate_target import batch, project
import fixed_export
import prompt_presentation as presentation
from production_contract import narration_rate_target
from text_contract import speech_completion_findings


class TimePrecision(unittest.TestCase):
    def test_decimal_seconds_without_binary_tails_or_padding(self):
        for value, expected in [(4.2700000000000005, '4.27'), (1.005, '1.01'),
                                (1000.123456, '1000.12'), (10, '10'), (-.0001, '0')]:
            self.assertEqual(presentation.seconds_text(value), expected)
        for value in (float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                presentation.seconds_text(value)

    def test_copy_text_uses_shared_cumulative_boundaries(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Fixture(Path(directory)/'fixture')
            fixture.save()
            fixture.p['_path'] = str(fixture.pp)
            segment = fixture.b['segments'][0]
            for shot in segment['shots']:
                shot['duration'] = 1.3333
            original = copy.deepcopy(segment)
            text = w.render_segment(fixture.p, fixture.r, fixture.b, segment)
            bounds = re.findall(r'^分镜\d+ ([\d.]+)—([\d.]+)秒$', text, re.M)
            self.assertEqual(len(bounds), len(segment['shots']))
            self.assertTrue(all(re.fullmatch(r'\d+(?:\.\d{1,2})?', item)
                                for pair in bounds for item in pair))
            self.assertEqual([pair[1] for pair in bounds[:-1]], [pair[0] for pair in bounds[1:]])
            self.assertEqual(bounds[-1][1], presentation.seconds_text(sum(s['duration'] for s in segment['shots'])))
            self.assertEqual(segment, original)

    def test_episode_narration_labels_preserve_unknown(self):
        coverage = {'status':'planned_windows_only','vo':{'covered':[[.1111, 1.34567]],'unknown':[]}}
        self.assertEqual(fixed_export._planned_vo_label(coverage), '1.23 秒')
        self.assertEqual(fixed_export._planned_vo_label(coverage, incomplete=True), '未知（已知计划片段 1.23 秒）')
        self.assertEqual(fixed_export._planned_vo_label({'status':'unknown'}), '未知')

    def test_diagnostic_rounding_keeps_real_limit_failure_and_original(self):
        source = batch(duration=4, start=0, end=3.3001)
        before = copy.deepcopy(source)
        raw = narration_rate_target(project(), source)
        public = presentation.timing_report(raw)
        self.assertEqual(raw['status'], 'needs_modify')
        self.assertEqual(public['status'], raw['status'])
        self.assertEqual(public['sentences'][0]['seconds_per_word'], .33)
        self.assertIn('NARRATION_RATE_OUTSIDE_TARGET', public['sentences'][0]['issue_codes'])
        self.assertEqual(source, before)
        self.assertNotEqual(raw['sentences'][0]['seconds_per_word'], .33)

    def test_real_check_error_message_has_same_two_decimal_times(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Fixture(Path(directory)/'fixture')
            fixture.p['config'].update(timing_profile='fast-narration/1', shot_min=.6, shot_max=1.5)
            shot = fixture.b['segments'][0]['shots'][0]
            fixture.b['segments'] = [fixture.b['segments'][0]]
            fixture.b['segments'][0]['shots'] = [shot]
            shot['duration'] = 1.65005
            speech = shot['speech'][0]
            unit = next(item for item in fixture.b['story_units'] if item['id']==speech['unit_id'])
            speech.update(start=0, end=len(unit['text']), window_start=0, window_end=1.65005)
            fixture.save()
            result = w.check(fixture.pp, 'draft')
            error = next(item for item in result['errors'] if item['code']=='NARRATION_RATE_TARGET_OUT_OF_RANGE')
            sentence = json.loads(error['message'])
            self.assertEqual(sentence['status'], 'needs_modify')
            self.assertEqual(sentence['window_end'], 1.65)
            self.assertEqual(sentence['seconds_per_word'], .33)
            self.assertEqual(shot['duration'], 1.65005)

    def test_collapsed_shot_or_voice_window_requires_adjustment(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Fixture(Path(directory)/'fixture')
            fixture.save()
            fixture.p['_path'] = str(fixture.pp)
            segment = fixture.b['segments'][0]
            for shot in segment['shots']:
                shot['duration'] = .004
            with self.assertRaisesRegex(ValueError, 'TIME_PRECISION_COLLAPSES_INTERVAL'):
                w.render_segment(fixture.p, fixture.r, fixture.b, segment)

            for shot in segment['shots']:
                shot['duration'] = 1
            segment['shots'][0]['speech'][0].update(window_start=.1, window_end=.104)
            with self.assertRaisesRegex(ValueError, 'TIME_PRECISION_COLLAPSES_INTERVAL'):
                w.render_segment(fixture.p, fixture.r, fixture.b, segment)

    def test_offset_voice_window_cannot_collapse_in_absolute_report(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Fixture(Path(directory)/'fixture')
            fixture.save()
            fixture.p['_path'] = str(fixture.pp)
            segment = fixture.b['segments'][0]
            segment['shots'][0]['duration'] = 1.004
            segment['shots'][0]['speech'][0].update(window_start=.1, window_end=.2)
            segment['shots'][1]['speech'][0].update(window_start=.101, window_end=.106)
            with self.assertRaisesRegex(ValueError, 'TIME_PRECISION_COLLAPSES_INTERVAL'):
                w.render_segment(fixture.p, fixture.r, fixture.b, segment)

    def test_optional_action_budget_remains_unknown(self):
        unit = {'id':'u','type':'dialogue','speaker':'a','text':'Sí.'}
        speech = [{'unit_id':'u','start':0,'end':3,'window_start':0,'window_end':2.7}]
        rows = speech_completion_findings('听完承诺，垂眼', '', speech, {'u':unit}, 'S/shot01', duration=2.8)
        self.assertTrue(rows)
        self.assertEqual(rows[0]['code'], 'POST_SPEECH_ACTION_WINDOW_NEEDS_REVIEW')
        self.assertIsNone(rows[0]['action_seconds'])
        self.assertIn('未知', rows[0]['detail'])


if __name__ == '__main__':
    unittest.main()
