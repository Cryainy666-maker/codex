"""Three-condition release: key acceptance, stage checks and zero blockers."""
import copy
import importlib.util
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location('consensus_fixture', Path(__file__).with_name('test_adaptation_workflow.py'))
fixture_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fixture_module)
w = fixture_module.w


class ConsensusReleaseTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture_module.WorkflowTests()
        self.fixture.setUp()

    def tearDown(self):
        self.fixture.tearDown()

    def sample(self, count=5):
        points = [{'id': f'P{i}', 'stage': 'design', 'function_id': 'opening',
                   'question': 'Current acceptance condition is satisfied.', 'blocking': False}
                  for i in range(count)]
        records = [{'point_id': p['id'], 'a': 'agree', 'b': 'agree',
                    'reason': 'Both inspected the current event and its consequence.',
                    'resolution': 'Keep the adopted wording; both options preserve all requirements.',
                    'blocking_resolved': True} for p in points]
        return points, records

    def codes(self, points, records):
        c = w.Check(self.fixture.p, self.fixture.path, 'design')
        c.point_records(records, points, 'probe')
        return {e['code'] for e in c.errors}

    def test_all_critical_acceptance_agreed_passes(self):
        points, records = self.sample()
        self.assertEqual(self.codes(points, records), set())

    def test_four_keys_agreed_one_frozen_preference_disagreed_passes(self):
        points, records = self.sample()
        points[-1]['kind'] = 'preference'
        records[-1]['b'] = 'disagree'
        self.assertEqual(self.codes(points, records), set())

    def test_preference_pending_can_remain_without_forcing_full_agreement(self):
        points, records = self.sample(2)
        points[-1]['kind'] = 'preference'
        records[-1]['b'] = 'pending'
        self.assertEqual(self.codes(points, records), set())

    def test_nine_agreed_one_default_key_pending_is_rejected(self):
        points, records = self.sample(10)
        records[-1]['b'] = 'pending'
        self.assertIn('CONSENSUS_KEY_UNRESOLVED', self.codes(points, records))

    def test_nonblocking_does_not_mean_preference(self):
        points, records = self.sample()
        records[-1]['b'] = 'disagree'
        self.assertIn('CONSENSUS_KEY_UNRESOLVED', self.codes(points, records))

    def test_both_rejecting_acceptance_is_not_a_pass(self):
        points, records = self.sample()
        records[0].update(a='disagree', b='disagree', reason='Both found the source condition still missing.')
        self.assertIn('CONSENSUS_KEY_UNRESOLVED', self.codes(points, records))

    def test_discussion_cannot_reclassify_a_frozen_key_as_preference(self):
        points, records = self.sample()
        records[-1].update(kind='preference', b='pending')
        self.assertIn('CONSENSUS_KEY_UNRESOLVED', self.codes(points, records))

    def test_preference_difference_needs_concrete_handling(self):
        points, records = self.sample()
        points[-1]['kind'] = 'preference'
        records[-1]['b'] = 'disagree'
        for value in (None, '', 'TODO'):
            with self.subTest(value=value):
                records[-1]['resolution'] = value
                self.assertIn('EMPTY_OR_PLACEHOLDER', self.codes(points, records))

    def test_invalid_kind_and_blocking_preference_rejected(self):
        points, records = self.sample()
        for kind, blocking in [('other', False), (None, False), (True, False), ('preference', True)]:
            with self.subTest(kind=kind, blocking=blocking):
                points[0].update(kind=kind, blocking=blocking)
                self.assertIn('CONSENSUS_POINT_KIND', self.codes(points, records))
                self.fixture.p['substantive_points'] = copy.deepcopy(points)
                self.assertIn('CONSENSUS_POINT_KIND', self.fixture.errors('analysis'))

    def test_unresolved_blocker_is_rejected_despite_agreement(self):
        points, records = self.sample()
        points[0]['blocking'] = True
        records[0]['blocking_resolved'] = False
        self.assertIn('CONSENSUS_BLOCKER', self.codes(points, records))

    def test_function_cannot_hide_all_acceptance_as_preferences(self):
        points, records = self.sample()
        for point in points:
            point['kind'] = 'preference'
        self.assertIn('CONSENSUS_KEY_MISSING', self.codes(points, records))

    def test_consensus_registration_does_not_override_stage_failure(self):
        f = self.fixture
        f.p['design']['opening']['decision'] = ''
        f.create_review(kind='independent_consensus', stage='design')
        self.assertEqual(f.review_errors(f.p['reviews'][-1]), set())
        result = w.check(f.p, f.path, 'design', include_reviews=False)
        self.assertEqual(result['status'], 'FAIL')
        self.assertFalse(result['current_design_release'])

    def test_policy_binds_only_consensus_and_final_check(self):
        f = self.fixture
        for kind in ('independent_consensus', 'final_check'):
            self.assertEqual(w.projection(f.p, f.path, 'design', kind).get('consensus_policy'),
                             'critical-stage-blockers-v1')
        for kind in ('process_before', 'process_after'):
            self.assertNotIn('consensus_policy', w.projection(f.p, f.path, 'design', kind))

    def test_pre_policy_record_stales_without_editing_frozen_initials(self):
        f = self.fixture
        original_projection = w.projection

        def earlier_projection(*args, **kwargs):
            result = original_projection(*args, **kwargs)
            result.pop('consensus_policy', None)
            return result

        try:
            w.projection = earlier_projection
            records = [f.create_review(kind=k, stage='design', rid='Policy'+str(i))
                       for i, k in enumerate(('process_before', 'process_after', 'independent_consensus', 'final_check'))]
        finally:
            w.projection = original_projection
        frozen_files = {p: p.read_bytes() for p in (f.root/'reviews').glob('*.json')}
        for record in records:
            expected_stale = record['kind'] in ('independent_consensus', 'final_check')
            self.assertEqual('REVIEW_STALE' in f.review_errors(record), expected_stale)
        for path, data in frozen_files.items():
            self.assertEqual(path.read_bytes(), data)

    def test_changing_frozen_kind_invalidates_consensus_but_not_process_after(self):
        f = self.fixture
        regular = f.create_review(kind='process_after', stage='design', rid='Regular')
        consensus = f.create_review(kind='independent_consensus', stage='design', rid='Consensus')
        frozen = (f.root/'reviews/Consensus-snapshot.json').read_bytes()
        f.p['substantive_points'][3]['kind'] = 'preference'
        self.assertIn('REVIEW_STALE', f.review_errors(consensus))
        self.assertEqual(f.review_errors(regular), set())
        self.assertEqual((f.root/'reviews/Consensus-snapshot.json').read_bytes(), frozen)


if __name__ == '__main__':
    unittest.main()
