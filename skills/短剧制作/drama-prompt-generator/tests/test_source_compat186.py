"""Current source proofs and strict opposite cases; synthetic software records only."""
import copy
import json
import unittest

import test_remake_source_timing as source_fixture
import production_contract as camera
from test_workflow167 import fixed_fixture, w

rc = source_fixture.rc


class SourceCentisecondCompatibility(unittest.TestCase):
    def target(self, end=2.233333):
        return {'source_position': {'start': 0, 'end': end}}

    def test_exact_half_up_and_true_changes(self):
        for end, duration, error in (
                (2.233333, 2.23, None), (2.236, 2.24, None), (2.235, 2.24, None),
                (2.235, 2.23, 'REMAKE_SOURCE_SHOT_SHORTENED'),
                (2.233333, 2.22, 'REMAKE_SOURCE_SHOT_SHORTENED'),
                (2.233333, 2.24, 'REMAKE_SPANISH_TIMING_BASIS_REQUIRED')):
            with self.subTest(end=end, duration=duration):
                self.assertEqual(rc.source_duration_error(self.target(end), {'duration': duration}), error)

    def test_explicit_ceil_checked_before_general_projection(self):
        target = self.target()
        target['timing_adjustment'] = {'kind': 'source_time_ceil_centisecond',
            'source_start': 0, 'source_end': 2.233333, 'reason': 'SYNTHETIC exact source ceiling',
            'production_duration': 2.24}
        self.assertIsNone(rc.source_duration_error(target, {'duration': 2.24}))
        for key, value in (('source_start', .1), ('source_end', 2.23), ('reason', ' '),
                           ('production_duration', 2.25), ('production_duration', None)):
            wrong = copy.deepcopy(target); wrong['timing_adjustment'][key] = value
            with self.subTest(key=key, value=value):
                self.assertEqual(rc.source_duration_error(wrong, {'duration': 2.24}),
                                 'REMAKE_SOURCE_TIME_PROJECTION_INVALID')
        target = self.target(2.236)
        target['timing_adjustment'] = {'kind': 'source_time_ceil_centisecond',
            'source_start': 0, 'source_end': 2.236, 'reason': '', 'production_duration': 2.24}
        self.assertEqual(rc.source_duration_error(target, {'duration': 2.24}),
                         'REMAKE_SOURCE_TIME_PROJECTION_INVALID')

    def test_bad_numeric_projection_is_structured(self):
        for duration in (0, -1, True, None, float('nan'), float('inf')):
            with self.subTest(duration=duration):
                self.assertEqual(rc.source_duration_error(self.target(), {'duration': duration}),
                                 'REMAKE_SOURCE_SHOT_SHORTENED')
        self.assertEqual(rc.source_duration_error(self.target(1e30), {'duration': 1e30}),
                         'REMAKE_SOURCE_TIME_PROJECTION_INVALID')

    def test_true_extension_still_binds_exact_speech_ranges(self):
        speech = [{'unit_id': 'line', 'start': 0, 'end': 5}]
        target = self.target()
        target['timing_adjustment'] = {'reason': 'SYNTHETIC full phrase needs the window', 'speech_ranges': speech}
        self.assertIsNone(rc.source_duration_error(target, {'duration': 3, 'speech': speech}))
        self.assertEqual(rc.source_duration_error(target, {'duration': 3, 'speech': [dict(speech[0], end=4)]}),
                         'REMAKE_SPANISH_TIMING_BASIS_REQUIRED')


class NativeSourceContinuation(unittest.TestCase):
    def setUp(self):
        self.case = source_fixture.SourceTiming('test_double_parent_contiguous_true_source_unit_beyond_three')
        self.case.setUp(); self.addCleanup(self.case.doCleanups)
        self.f = f = self.case.f
        self.first, self.second = f.b['segments'][0]['shots']
        self.second['photography']['viewpoint_key'] = 'SYNTHETIC second phase of the same source shot'
        path = w.resolve(f.p['sources']['observations'], f.pp.parent)
        obs = w.load(path)
        fact = next(row for row in obs['items'] if row['id'] == self.second['source_fact_id'])
        fact['source_camera']['photography']['viewpoint_key'] = self.second['photography']['viewpoint_key']
        w.write(path, obs); f.p['sources']['observations'] = w.ref(path, f.pp.parent)
        source_fixture.refresh(f)

    def proof(self):
        return rc.verified_source_timing(self.f.p, self.f.b, self.f.pp.parent)

    def test_native_actual_pair_and_public_report(self):
        timing = self.proof()
        self.assertIn('EP01_A/shot02', timing['targets'])
        context = timing['_continuations']
        self.assertEqual(camera.continuation_errors(self.first, self.second, source_context=context), [])
        self.assertIn('CAMERA_UNIT_CONTINUATION_INCOMPATIBLE',
                      camera.continuation_errors(self.first, self.second))
        report = w.check(self.f.pp, 'draft')
        self.assertNotIn('CAMERA_UNIT_CONTINUATION_INCOMPATIBLE', {x['code'] for x in report['errors']})
        serialized = json.dumps(report, ensure_ascii=False)
        self.assertNotIn('_continuations', serialized)
        self.assertNotIn(str(id(self.second)), serialized)

    def test_json_context_and_copied_object_do_not_get_source_exception(self):
        context = self.proof()['_continuations']
        for shot, supplied in ((self.second, dict(context)), (copy.deepcopy(self.second), context)):
            with self.subTest(copied=shot is not self.second):
                self.assertIn('CAMERA_UNIT_CONTINUATION_INCOMPATIBLE',
                              camera.continuation_errors(self.first, shot, source_context=supplied))

    def test_native_proof_cannot_waive_camera_conflicts(self):
        context = self.proof()['_continuations']
        for key, value in (('unit_id', 'different'), ('body', 'pan'), ('optics', 'zoom'),
                           ('path_id', 'different'), ('time_mode', 'slow_motion'), ('lens_mm', 85)):
            old = copy.deepcopy(self.second['photography'])
            self.second['photography'][key] = value
            with self.subTest(key=key):
                self.assertIn('CAMERA_UNIT_CONTINUATION_INCOMPATIBLE',
                              camera.continuation_errors(self.first, self.second, source_context=context))
            self.second['photography'] = old
        self.second['photography']['composition'] = ['SYNTHETIC changed fixed frame']
        self.assertIn('STATIC_CAMERA_CONTINUATION_CHANGED_FRAME',
                      camera.continuation_errors(self.first, self.second, source_context=context))

    def test_wrong_observed_span_never_emits_native_pair(self):
        path = w.resolve(self.f.p['sources']['observations'], self.f.pp.parent)
        obs = w.load(path)
        fact = next(row for row in obs['items'] if row['id'] == self.second['source_fact_id'])
        fact['source_span']['start'] += .1
        w.write(path, obs); self.f.p['sources']['observations'] = w.ref(path, self.f.pp.parent)
        self.f.save()
        timing = self.proof()
        self.assertNotIn('EP01_A/shot02', timing['targets'])
        self.assertIn('CAMERA_UNIT_CONTINUATION_INCOMPATIBLE', camera.continuation_errors(
            self.first, self.second, source_context=timing.get('_continuations')))

    def test_stale_source_file_never_emits_native_pair(self):
        original = self.f.evidence.read_bytes()
        self.f.evidence.write_bytes(original + b' changed source')
        self.addCleanup(self.f.evidence.write_bytes, original)
        timing = self.proof()
        self.assertEqual(timing['targets'], set())
        self.assertIn('CAMERA_UNIT_CONTINUATION_INCOMPATIBLE', camera.continuation_errors(
            self.first, self.second, source_context=timing.get('_continuations')))


class MalformedSourcePhotography(unittest.TestCase):
    def test_nonfast_source_none_photography_keeps_structured_error(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory(prefix='source-none-') as temporary:
            for position in (0, 1):
                for relation in ('cut', 'continue'):
                    with self.subTest(position=position, next_relation=relation):
                        f = fixed_fixture(Path(temporary) / ('fixture-%s-%s' % (position, relation)))
                        f.p['config'].pop('timing_profile', None)
                        flat = [shot for segment in f.b['segments'] for shot in segment['shots']]
                        flat[position]['photography'] = None
                        flat[position]['remake_binding'] = {'execution_mode': 'source_transfer'}
                        flat[position+1]['photography']['relation'] = relation
                        errors = []
                        camera.validate_contract(f.p, f.b, f.names, f.pp.parent, 'draft', lambda *a: None,
                            lambda code, *a: errors.append(code), lambda *a: None)
                        self.assertIn('PHOTOGRAPHIC_UNIT_REQUIRED', errors)


if __name__ == '__main__':
    unittest.main()
