"""Initial pending is a reasoned position; final blocking pending cannot pass."""
import importlib.util
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location('initial_state_fixture', Path(__file__).with_name('test_adaptation_workflow.py'))
fixture_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fixture_module)
w = fixture_module.w


class InitialJudgmentStateTests(unittest.TestCase):
    def setUp(self):
        self.fixture = fixture_module.WorkflowTests()
        self.fixture.setUp()
        self.number = 0

    def tearDown(self):
        self.fixture.tearDown()

    def prepare(self, judgment='pending', reason='The actual Word pair is not ready yet; inspect its current paragraphs before deciding.', final='agree'):
        f = self.fixture
        self.number += 1
        rid = 'InitialState' + str(self.number)
        points = w.stage_points(f.p, 'design')
        initials = []
        paths = []
        for reviewer, position in [('Reviewer A', judgment), ('Reviewer B', 'The visible setup precedes the reveal.')]:
            relative = 'reviews/' + rid + '-' + reviewer.replace(' ', '-') + '.json'
            f.write(relative, {'project_id': f.p['project_id'], 'reviewer': reviewer,
                              'judgments': [{'point_id': p['id'], 'judgment': position,
                                             'reason': reason if reviewer == 'Reviewer A' else 'The ring is explicitly introduced before the public proof scene.'} for p in points]})
            initials.append(reviewer + '=' + relative)
            paths.append(f.root / relative)
        snap = 'reviews/' + rid + '-freeze.json'
        f.write(snap, w.make_snapshot(f.p, f.path, 'design', 'independent_consensus', initials))
        discussion = 'reviews/' + rid + '-discussion.json'
        f.write(discussion, {'project_id': f.p['project_id'], 'points': [
            {'point_id': p['id'], 'a': final if p.get('blocking') else 'agree', 'b': 'agree',
             'reason': 'After reviewing both current paragraphs, the recognition setup now precedes the payoff.',
             'blocking_resolved': True, 'resolution': 'The current introductory paragraph shows recognition before the ceremony.'} for p in points]})
        relative = 'reviews/' + rid + '.json'
        f.write(relative, {'id': rid, 'project_id': f.p['project_id'], 'stage': 'design',
                           'kind': 'independent_consensus', 'reviewer': 'Review coordinator', 'verdict': 'pass',
                           'findings': 'The initial unresolved evidence was actually inspected before the final discussion.',
                           'snapshot_file': snap, 'discussion': {'path': discussion,
                            'reason': 'Both reviewers discussed the frozen points after writing independent initial judgments.',
                            'remaining_differences': 'No unresolved issue remains in the final current comparison.'}})
        frozen_paths = paths + [f.root / snap]
        return relative, {p: p.read_bytes() for p in frozen_paths}

    def assert_frozen_unchanged(self, frozen):
        for path, data in frozen.items():
            self.assertEqual(path.read_bytes(), data)

    def test_reasoned_pending_initial_final_agree_registers_without_editing_frozen_files(self):
        relative, frozen = self.prepare()
        w.register_review(self.fixture.p, self.fixture.path, relative)
        self.assertEqual(len(self.fixture.p['reviews']), 1)
        self.assertEqual(self.fixture.review_errors(self.fixture.p['reviews'][-1]), set())
        self.assert_frozen_unchanged(frozen)

    def test_pending_state_with_surrounding_whitespace_is_valid(self):
        relative, frozen = self.prepare(judgment=' pending ')
        w.register_review(self.fixture.p, self.fixture.path, relative)
        self.assert_frozen_unchanged(frozen)

    def test_pending_initial_missing_or_placeholder_reason_is_rejected_nonmutating(self):
        for reason in (None, '', '   ', 'TODO', 'pending'):
            with self.subTest(reason=reason):
                relative, frozen = self.prepare(reason=reason)
                before = self.fixture.path.read_bytes()
                with self.assertRaisesRegex(ValueError, 'EMPTY_OR_PLACEHOLDER'):
                    w.register_review(self.fixture.p, self.fixture.path, relative)
                self.assertEqual(self.fixture.path.read_bytes(), before)
                self.assertEqual(self.fixture.p['reviews'], [])
                self.assert_frozen_unchanged(frozen)

    def test_empty_or_placeholder_initial_judgment_still_rejected(self):
        for judgment in (None, '', '   ', 'TODO', 'TBD', 'placeholder', [], {}, True, 1):
            with self.subTest(judgment=judgment):
                relative, frozen = self.prepare(judgment=judgment)
                with self.assertRaisesRegex(ValueError, 'EMPTY_OR_PLACEHOLDER'):
                    w.register_review(self.fixture.p, self.fixture.path, relative)
                self.assertEqual(self.fixture.p['reviews'], [])
                self.assert_frozen_unchanged(frozen)

    def test_final_blocking_pending_still_rejected(self):
        relative, frozen = self.prepare(final='pending')
        before = self.fixture.path.read_bytes()
        with self.assertRaisesRegex(ValueError, 'CONSENSUS_BLOCKER'):
            w.register_review(self.fixture.p, self.fixture.path, relative)
        self.assertEqual(self.fixture.path.read_bytes(), before)
        self.assertEqual(self.fixture.p['reviews'], [])
        self.assert_frozen_unchanged(frozen)

    def test_existing_concrete_free_text_initial_is_compatible(self):
        relative, frozen = self.prepare(judgment='The current opening introduces the ring before its public recognition.')
        w.register_review(self.fixture.p, self.fixture.path, relative)
        self.assert_frozen_unchanged(frozen)

    def test_explicit_agree_disagree_initial_states_with_reasons_are_valid(self):
        for judgment in ('agree', 'disagree'):
            with self.subTest(judgment=judgment):
                relative, frozen = self.prepare(judgment=judgment)
                w.register_review(self.fixture.p, self.fixture.path, relative)
                self.assert_frozen_unchanged(frozen)


if __name__ == '__main__':
    unittest.main()
