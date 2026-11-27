"""In-memory preparation and adjacency controls; no project or media execution."""
import copy
import unittest
from pathlib import Path
from unittest.mock import patch

from test_first_draft import inputs
import first_draft as draft
from production_contract import adjacent_camera_errors


class CrossEpisode134(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.p['target_episodes'] = ['01', '02']
        self.b['construction_contract'] = self.plan['construction_contract'] = draft.CURRENT_CONSTRUCTION_CONTRACT
        first_scene = self.plan['scenes'][0]
        self.raw = copy.deepcopy(first_scene['events'][1]['shots'][0])
        first_scene['events'] = first_scene['events'][:1]
        first_scene['source_ids'] = ['u1']
        self.b['story_units'][1]['episode'] = '02'
        self.items = {r['id']: r for r in self.r['items']}
        self.units = {u['id']: u for u in self.b['story_units']}
        first = draft.prepare_shot(first_scene['events'][0]['shots'][0], first_scene['initial_state'],
            self.n, self.items, first_scene, units=self.units, previous_camera=None,
            project=self.p, construction_contract=draft.CURRENT_CONSTRUCTION_CONTRACT)
        self.current = first['state_facts']['end']
        self.previous = first['camera_context']
        self.scene = copy.deepcopy(first_scene)
        self.scene.update(id='continued02', episode='02', reset=False, source_ids=['u2'],
                          initial_state=copy.deepcopy(self.current))
        self.event = {'unit_ids': ['u2'], 'shots': []}
        self.scene['events'] = [self.event]
        self.plan['scenes'].append(self.scene)
        self.prefix = draft.accepted_prefix_from_plan(self.plan, 1, 0)

    def options(self):
        return dict(units=self.units, previous_camera=self.previous, event=self.event,
                    project=self.p, batch=self.b, accepted_prefix=self.prefix,
                    construction_contract=draft.CURRENT_CONSTRUCTION_CONTRACT)

    def prepare(self, **changes):
        options = self.options()
        options.update(changes)
        return draft.prepare_shot(self.raw, self.current, self.n, self.items, self.scene, **options)

    def test_real_cross_episode_cut_preserves_original_previous_and_inputs(self):
        before = copy.deepcopy((self.raw, self.current, self.previous, self.prefix, self.b, self.scene))
        view = self.prepare()
        self.assertEqual(view['previous_camera']['episode'], '01')
        self.assertEqual(view['camera_context']['episode'], '02')
        self.assertEqual(view['state_facts']['start'], self.current)
        self.assertEqual((self.raw, self.current, self.previous, self.prefix, self.b, self.scene), before)

    def test_legacy_contract_cannot_use_cross_episode_previous(self):
        with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_EPISODE_CONTEXT_STALE'):
            self.prepare(construction_contract=draft.CONSTRUCTION_CONTRACT)

    def test_missing_contract_does_not_assume_new_contract_from_project_version(self):
        legacy_batch = copy.deepcopy(self.b)
        legacy_batch.pop('construction_contract')
        with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_EPISODE_CONTEXT_STALE'):
            self.prepare(batch=legacy_batch, construction_contract=None)

    def test_declared_batch_contract_is_used_when_argument_omitted(self):
        self.assertEqual(self.prepare(construction_contract=None)['camera_context']['episode'], '02')

    def test_fake_episode_and_missing_or_bad_prefix_remain_rejected(self):
        fake = copy.deepcopy(self.previous)
        fake['episode'] = '99'
        with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_EPISODE_CONTEXT_STALE'):
            self.prepare(previous_camera=fake)
        for prefix in (None, [], [None], [{}], [{'source_ids': None}], [{'source_ids': []}],
                       [{'source_ids': ['unknown']}], [{'source_ids': ['u2']}], [{'source_ids': [None]}]):
            with self.subTest(prefix=prefix), self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_EPISODE_CONTEXT_STALE'):
                self.prepare(accepted_prefix=prefix)

    def test_previous_must_be_immediate_source_episode_not_numeric_guess(self):
        self.scene['episode'] = self.units['u2']['episode'] = '03'
        self.p['target_episodes'] = ['01', '03']
        middle = {'id': 'middle', 'episode': '02', 'type': 'action', 'text': 'SYNTHETIC source between episodes'}
        units = {'u1': self.units['u1'], 'middle': middle, 'u2': self.units['u2']}
        with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_EPISODE_CONTEXT_STALE'):
            self.prepare(units=units)
        # Source numbering may skip a number; the actual adopted order is decisive.
        self.assertEqual(self.prepare()['camera_context']['episode'], '03')

    def test_noncanonical_previous_still_rejected(self):
        changed = copy.deepcopy(self.previous)
        changed['angle_key'] = 'not the actual camera projection'
        with self.assertRaisesRegex(ValueError, 'DRAFT_PREVIOUS_CAMERA_CONTEXT_INVALID'):
            self.prepare(previous_camera=changed)

    def test_clearing_previous_cannot_fake_a_cross_episode_cut(self):
        with self.assertRaisesRegex(ValueError, 'DRAFT_OPENING_RELATION_WRONG'):
            self.prepare(previous_camera=None)

    def test_true_independent_opening_remains_available(self):
        self.raw['photography']['relation'] = 'opening'
        self.assertIsNone(self.prepare(previous_camera=None)['previous_camera'])

    def test_compatible_cross_episode_continue_and_incompatible_control(self):
        self.raw['size'] = self.previous['size']
        self.raw['photography'] = copy.deepcopy(self.previous['photography'])
        self.raw['photography']['relation'] = 'continue'
        self.assertEqual(self.prepare()['motion'], self.previous['motion'])
        self.raw['photography']['camera_distance_m'] += 1
        with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_CONTINUATION'):
            self.prepare()

    def test_previous_scoped_wide_uses_its_own_episode(self):
        previous = copy.deepcopy(self.previous)
        previous['size'] = '全景'
        observed = []
        def permission(project, shot, episode, root, **kwargs):
            observed.append((shot['size'], episode, kwargs.get('context')))
            return shot is previous and episode == '01' and kwargs.get('context') is True
        with patch.object(draft, 'scoped_wide_member', permission):
            self.assertEqual(self.prepare(previous_camera=previous)['camera_context']['episode'], '02')
        self.assertIn(('全景', '01', True), observed)

    def test_window_uses_same_cross_episode_rule_and_binds_contract(self):
        kwargs = dict(project=self.p, root=Path('synthetic-only-root').resolve(), resources=self.r,
            batch=self.b, event=self.event, previous_camera=self.previous, previous_graphic_frame=None,
            accepted_prefix=self.prefix, construction_contract=draft.CURRENT_CONSTRUCTION_CONTRACT)
        before = copy.deepcopy((self.raw, self.current, self.previous, self.prefix, self.event))
        pending = draft.prepare_window([self.raw], self.current, self.n, self.scene, **kwargs)
        self.assertEqual(pending['subject_sha256'], draft.window_subject([self.raw], self.current, self.n, self.scene, **kwargs))
        self.assertEqual(pending['next']['previous_camera']['episode'], '02')
        self.assertNotEqual(pending['subject_sha256'], draft.window_subject([self.raw], self.current,
            self.n, self.scene, **dict(kwargs, construction_contract=draft.CONSTRUCTION_CONTRACT)))
        self.assertEqual((self.raw, self.current, self.previous, self.prefix, self.event), before)

    def test_adjacency_resets_only_for_explicit_different_episodes(self):
        prior = dict(self.previous, size='中景', angle_key='door left')
        shot = {'size': '中景', 'angle_key': 'door right', 'motion': 'fixed',
                'photography': {'relation': 'cut'}}
        self.assertEqual(adjacent_camera_errors(prior, shot, episode='02', previous_episode='01'), [])
        self.assertEqual(adjacent_camera_errors(prior, shot, episode='02', previous_episode='02'), ['ADJACENT_SAME_SHOT_SIZE'])
        self.assertEqual(adjacent_camera_errors(prior, shot), ['ADJACENT_SAME_SHOT_SIZE'])


if __name__ == '__main__':
    unittest.main()
