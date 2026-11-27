"""Actual compose-chain guard; cut and continue remain distinct from segment titles."""
import copy
import unittest
import test_fast_timing_policy as cases
import first_draft


class FastCameraChain(unittest.TestCase):
    setUp = cases.FastTiming.setUp

    def batch(self, first, second, *, cut=False):
        return {'segments': [
            {'id': 'S', 'shots': [{'duration': first, 'photography': {'unit_id': 'u'}}]},
            {'id': 'T', 'shots': [{'duration': second, 'photography': {'unit_id': 'v' if cut else 'u'}}]}]}

    def check(self, batch):
        first_draft._require_camera_unit_caps(self.project, batch, self.root)

    def test_cross_segment_continue_over_absolute_rejected(self):
        with self.assertRaisesRegex(ValueError, 'CONTINUOUS_CAMERA_UNIT_TOO_LONG'):
            self.check(self.batch(.8, .8))

    def test_recognition_chain_exact_scope_valid_and_stale_scope_rejected(self):
        row = self.project['config']['camera_policy']['exceptions'][0]
        row['targets'] = ['S/shot01', 'T/shot01']
        self.check(self.batch(.7, .7))
        row['targets'] = ['S/shot01']
        with self.assertRaisesRegex(ValueError, 'CONTINUOUS_CAMERA_UNIT_TOO_LONG'):
            self.check(self.batch(.7, .7))

    def test_two_real_short_units_do_not_sum_to_one_long_camera(self):
        self.check(self.batch(.8, .8, cut=True))

    def test_dialogue_only_stops_at_real_camera_limit_across_segments(self):
        config = self.project['config']
        config['speech_output'] = 'dialogue-only/1'
        config['camera_policy'] = {'max_seconds': 6, 'exceptions': []}
        self.check(self.batch(.7, .8))
        with self.assertRaisesRegex(ValueError, 'CONTINUOUS_CAMERA_UNIT_TOO_LONG'):
            self.check(self.batch(.8, .8))
        self.check(self.batch(.8, .8, cut=True))

        config['shot_max'] = .8
        self.check(self.batch(.7, .7))
        config['shot_hard_max'] = 1.2
        with self.assertRaisesRegex(ValueError, 'CONTINUOUS_CAMERA_UNIT_TOO_LONG'):
            self.check(self.batch(.7, .7))
        config['shot_hard_max'] = 1.5
        config['camera_policy']['max_seconds'] = 1.3
        with self.assertRaisesRegex(ValueError, 'CONTINUOUS_CAMERA_UNIT_TOO_LONG'):
            self.check(self.batch(.7, .7))


if __name__ == '__main__':
    unittest.main()
