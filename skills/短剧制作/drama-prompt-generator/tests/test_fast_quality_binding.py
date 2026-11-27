"""Synthetic context invalidation; does not approve speech, camera semantics or media."""
import copy
import tempfile
import unittest
from pathlib import Path
from test_workflow import Fixture, w
import quality_contract as qc


class FastQualityBindingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='fast-quality-')
        self.addCleanup(self.tmp.cleanup)
        self.f = Fixture(Path(self.tmp.name) / 'fixture')
        self.f.p['config'].update(timing_profile='fast-narration/1', visual_rhythm_profile='tension/1', shot_min=.6, shot_max=1.5)
        self.f.save()

    def template(self, old=None):
        return qc.template(w, self.f.pp, w.continuity_targets(self.f.pp), old, reuse=old is not None)

    def test_strategy_and_narration_policy_bind_standard_not_only_version(self):
        q = self.template()
        self.assertEqual(q['standard']['timing']['profile'], 'fast-narration/1')
        self.assertIn('narration-leads-picture/1', q['standard']['narration_timing_policy'])
        self.assertEqual(q['standard']['visual_rhythm']['profile'], 'tension/1')
        self.assertIn('speech_chain_timing', q['segments'][0])
        self.assertIn('visual_rhythm', q['segments'][0])
        self.assertTrue(all(r['status'] == 'pending' for row in q['segments'] for r in row['visual_rhythm']['connections']))

    def test_timing_configuration_change_invalidates_prior_quality(self):
        old = self.template()
        self.f.p['config']['shot_max'] = 1.1
        self.f.save()
        q = self.template(old)
        self.assertNotEqual(old['standard'], q['standard'])
        self.assertTrue(q['refresh']['recheck'])

    def test_connection_review_is_not_inferred_from_transition_word(self):
        q = self.template()
        for seg in self.f.b['segments']:
            for shot in seg['shots']:
                shot['transition'] = 'L-cut；同句原声接续'
        self.f.save()
        q = self.template(q)
        self.assertTrue(all(r['basis'] == [] and r['status'] == 'pending'
            for row in q['segments'] for r in row['visual_rhythm']['connections']))

    def test_changed_speech_windows_invalidate_current_voice_timing_context(self):
        before = self.template()
        speech = self.f.b['segments'][0]['shots'][0]['speech'][0]
        speech['window_start'] += .1
        self.f.save()
        after = self.template(before)
        self.assertNotEqual(before['segments'][0]['subject_sha256'], after['segments'][0]['subject_sha256'])

    def test_legacy_remains_without_new_profile_fields(self):
        self.f.p['config'].pop('timing_profile')
        self.f.p['config'].pop('visual_rhythm_profile')
        self.f.save(); q = self.template()
        self.assertNotIn('timing', q['standard'])
        self.assertNotIn('visual_rhythm', q['segments'][0])
        self.assertNotIn('speech_chain_timing', q['segments'][0])


if __name__ == '__main__':
    unittest.main()
