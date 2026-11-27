"""Synthetic duration boundary controls; no generated-media or semantic acceptance."""
import copy
import tempfile
import unittest
from pathlib import Path
from test_workflow import Fixture, w


class DurationConsistencyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='duration-consistency-')
        self.f = Fixture(Path(self.tmp.name) / 'fixture')
        self.shot = self.f.b['segments'][0]['shots'][0]

    def tearDown(self):
        self.tmp.cleanup()

    def codes(self):
        self.f.save()
        return self.f.errors()

    def empty_transition(self):
        first, second = self.f.b['segments'][0]['shots']
        second['action_ids'] = first['action_ids'] + second['action_ids']
        second['speech'][0]['start'] = 0
        first.update(visible_ids=[], resource_ids=['r2'], action_ids=[], speech=[],
                     empty_purpose='transition', purpose='Empty corridor transition',
                     framing='闭合木门与空走廊', space='Scene2001为无人走廊',
                     picture='走廊无人，木门闭合，冷色顶灯稳定', sfx='走廊自然风声')
        first['continuity']['end_state'] = '走廊保持无人，闭合木门未改变位置'
        return first

    def test_normal_configured_range_is_unchanged(self):
        for seconds in (1.2, 2, 3):
            with self.subTest(seconds=seconds):
                self.shot['duration'] = seconds
                for sp in self.shot['speech']:
                    sp['window_end'] = seconds
                self.assertNotIn('SHOT_DURATION_INVALID', self.codes())
        self.shot['duration'] = 1
        self.assertNotIn('SHOT_DURATION_INVALID', self.codes())

    def test_transition_includes_one_point_two_seconds(self):
        sh = self.empty_transition()
        for seconds in (1.2, 1.01, 1.0, 0.8, 0.1, 0.01):
            with self.subTest(seconds=seconds):
                sh['duration'] = seconds
                self.assertEqual(self.codes(), set())

    def test_collapsed_precision_is_blocked(self):
        self.empty_transition()['duration'] = 0.001
        self.f.save()
        errors = w.check(self.f.pp, 'draft')['errors']
        self.assertTrue(any(e['code'] == 'INPUT_UNREADABLE_OR_SCHEMA_INVALID' and
                            'TIME_PRECISION_COLLAPSES_INTERVAL' in e.get('message', '') for e in errors), errors)

    def test_transition_upper_bound_is_not_relaxed(self):
        sh = self.empty_transition()
        for seconds in (1.200001, 1.21, 2):
            with self.subTest(seconds=seconds):
                sh['duration'] = seconds
                self.assertNotIn('SHOT_DURATION_INVALID', self.codes())

    def test_zero_negative_nan_inf_and_non_numbers_never_pass(self):
        sh = self.empty_transition()
        for seconds in (0, -0.1, float('nan'), float('inf'), -float('inf'), True, None, '0.8'):
            with self.subTest(seconds=seconds):
                sh['duration'] = seconds
                self.assertIn('SHOT_DURATION_INVALID', self.codes())

    def test_visible_person_or_animal_cannot_use_exception(self):
        for kind in ('character', 'animal'):
            with self.subTest(kind=kind):
                sh = self.shot
                sh.update(duration=0.8, empty_purpose='transition', purpose='Empty transition')
                self.f.r['items'][0]['kind'] = kind
                self.assertNotIn('SHOT_DURATION_INVALID', self.codes())

    def test_transition_words_or_purpose_only_do_not_create_exception(self):
        sh = self.empty_transition()
        sh.update(duration=0.8, transition='过渡，直接切入空走廊', purpose='transition')
        sh.pop('empty_purpose')
        self.assertNotIn('SHOT_DURATION_INVALID', self.codes())
        sh['empty_purpose'] = 'emotion'
        self.assertNotIn('SHOT_DURATION_INVALID', self.codes())

    def test_hidden_adopted_action_cannot_be_relabelled_short_transition(self):
        sh = self.empty_transition()
        sh.update(duration=0.8, action_ids=[self.f.b['story_units'][0]['id']])
        self.assertNotIn('SHOT_DURATION_INVALID', self.codes())

    def test_dialogue_and_offscreen_are_not_a_vo_exception(self):
        sh = self.empty_transition()
        sh['duration'] = 0.8
        sp = copy.deepcopy(self.f.b['segments'][1]['shots'][0]['speech'][0])
        sp['window_end'] = 0.8
        sh['speech'] = [sp]
        self.assertNotIn('SHOT_DURATION_INVALID', self.codes())
        # Source type is inspected, not a speech mode/purpose label on this shot.
        unit = next(u for u in self.f.b['story_units'] if u['id'] == sp['unit_id'])
        unit['type'] = 'offscreen'
        self.assertNotIn('SHOT_DURATION_INVALID', self.codes())

    def test_vo_can_cover_short_unmanned_transition(self):
        sh = self.empty_transition()
        sh['duration'] = 0.8
        second = self.f.b['segments'][0]['shots'][1]
        sp = copy.deepcopy(second['speech'][0])
        sp.update(start=0, end=10, window_end=0.8)
        sh['speech'] = [sp]
        second['speech'][0]['start'] = 10
        self.assertEqual(self.codes(), set())

    def test_os_can_cover_short_unmanned_transition(self):
        self.f.raw[0]['scenes'][0]['beats'][1]['type'] = 'os'
        w.write(self.f.script, self.f.raw)
        self.f.p['sources']['script'] = w.ref(self.f.script, self.f.pp.parent)
        self.f.b['story_units'] = w.normalize_script(self.f.raw, self.f.names)
        route = next(r for r in self.f.r['voice_routes'] if r['entity_id'] == 'narrator')
        route['modes'] = ['os']
        self.test_vo_can_cover_short_unmanned_transition()

    def test_missing_visible_list_does_not_prove_an_empty_transition(self):
        sh = self.empty_transition()
        sh.update(duration=0.8)
        sh.pop('visible_ids')
        self.assertNotIn('SHOT_DURATION_INVALID', self.codes())

    def test_out_of_range_positive_time_still_counts_toward_segment_total(self):
        self.shot['duration'] = 29
        codes = self.codes()
        self.assertIn('SHOT_DURATION_INVALID', codes)
        self.assertIn('SEGMENT_DURATION_EXCEEDED', codes)

    def test_below_minimum_positive_time_is_not_zeroed_for_segment_sum(self):
        first = self.empty_transition()
        first.pop('empty_purpose')
        first['duration'] = 0.8
        # Ten legal ordinary 3s shots plus the legal 0.8s must exceed 30s.
        ordinary = self.f.b['segments'][0]['shots'][1]
        ordinary['duration'] = 3
        self.f.b['segments'][0]['shots'] = [first] + [copy.deepcopy(ordinary) for _ in range(10)]
        codes = self.codes()
        self.assertNotIn('SHOT_DURATION_INVALID', codes)
        self.assertIn('SEGMENT_DURATION_EXCEEDED', codes)

    def test_invalid_duration_cannot_make_speech_window_fake_pass(self):
        self.shot['duration'] = float('nan')
        codes = self.codes()
        self.assertIn('SHOT_DURATION_INVALID', codes)
        self.assertIn('SPEECH_WINDOW_INVALID', codes)


if __name__ == '__main__':
    unittest.main()
