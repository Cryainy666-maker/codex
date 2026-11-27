"""The real writer rejects camera conflicts before commit; no semantic passes."""
import contextlib
import copy
import io
import re
import unittest
from pathlib import Path

from test_first_draft import inputs
from test_source_graphic import graphic_inputs
import first_draft as d


class GenerationCameraContext(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.first, self.second = [e['shots'][0] for e in self.scene['events']]
        blocks = re.findall(r'```python\n(.*?)\n```', (Path(__file__).resolve().parents[1] / 'assets/write-plan.md').read_text(encoding='utf-8'), re.S)
        self.prepare = next(b for b in blocks if b.startswith('from first_draft import prepare_shot\n'))
        self.commit = next(b for b in blocks if b.startswith('# writer-commit: next tool invocation'))
        self.scope = dict(raw=self.first, row=self.first, current=copy.deepcopy(self.scene['initial_state']),
            names=self.n, items={r['id']: r for r in self.r['items']}, scene=self.scene,
            units={u['id']: u for u in self.b['story_units']}, previous_camera=None,
            graphic_frame=None, batch=self.b, event={'unit_ids': list(self.scene['source_ids']), 'shots': []},
            project=self.p, resources=self.r, project_path=Path('current-project.json'))

    def run_prepare(self):
        with contextlib.redirect_stdout(io.StringIO()): exec(self.prepare, self.scope)

    def run_commit(self):
        exec(self.commit, self.scope)

    def first_commit(self):
        self.run_prepare()
        self.assertIsNone(self.scope['previous_camera'])
        self.run_commit()
        self.scope.update(raw=self.second, row=self.second)

    def test_actual_writer_rejects_each_adjacent_conflict_without_advancing(self):
        for kind in ('size', 'angle'):
            with self.subTest(kind=kind):
                self.setUp(); self.first_commit()
                if kind == 'size': self.second['size'] = self.first['size']
                if kind == 'angle':
                    for key in ('camera_pos', 'camera_angle', 'camera_height_m',
                                'camera_distance_m', 'lens_mm', 'aperture', 'dof', 'composition'):
                        self.second['photography'][key] = copy.deepcopy(self.first['photography'][key])
                before = copy.deepcopy((self.scope['current'], self.scope['previous_camera'], self.scope['event']))
                with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_VARIATION'): self.run_prepare()
                self.assertIsNone(self.scope['view'])
                with self.assertRaises(TypeError): self.run_commit()
                self.assertEqual((self.scope['current'], self.scope['previous_camera'], self.scope['event']), before)
                with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_VARIATION'):
                    d.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_matching_position_and_composition_keep_real_geometry_change(self):
        self.first_commit()
        for key in ('camera_pos', 'composition'):
            self.second['photography'][key] = copy.deepcopy(self.first['photography'][key])
        self.run_prepare(); self.run_commit()
        result = d.compose(self.p, self.r, self.b, self.n, self.plan)
        self.assertEqual(result['segments'][0]['shots'][-1]['photography']['lens_mm'], 85)
        self.assertEqual(self.scope['previous_camera'],
                         d.camera_context(result['segments'][0]['shots'][-1], '01'))

    def test_same_motion_real_cut_context_matches_final_and_only_commit_advances(self):
        self.first_commit(); old = copy.deepcopy(self.scope['previous_camera'])
        self.second['photography']['body'] = self.first['photography']['body']
        self.run_prepare()
        self.assertEqual(self.scope['previous_camera'], old)
        self.run_commit()
        result = d.compose(self.p, self.r, self.b, self.n, self.plan)
        final = result['segments'][0]['shots'][-1]
        self.assertEqual(self.scope['previous_camera'], d.camera_context(final, '01'))
        self.assertNotIn('unit_id', self.scope['previous_camera']['photography'])
        self.assertNotIn('state_facts', self.scope['previous_camera'])

    def test_template_missing_context_is_not_silently_legacy(self):
        del self.scope['previous_camera']
        with self.assertRaises(NameError): self.run_prepare()
        self.assertIsNone(self.scope['view'])
        self.assertEqual(self.scope['event']['shots'], [])

    def test_explicit_none_and_old_episode_cannot_fake_current_context(self):
        self.first_commit()
        self.scope['previous_camera'] = None
        with self.assertRaisesRegex(ValueError, 'OPENING_RELATION'): self.run_prepare()
        self.scope['previous_camera'] = copy.deepcopy(self.scope['next_camera'])
        self.scope['previous_camera']['episode'] = '99'
        with self.assertRaisesRegex(ValueError, 'EPISODE_CONTEXT_STALE'): self.run_prepare()

    def test_malformed_or_forged_context_is_rejected_not_ignored(self):
        self.first_commit(); old = copy.deepcopy(self.scope['previous_camera'])
        for bad in ([], {}, dict(old, angle_key='forged'), dict(old, photography={})):
            with self.subTest(bad=bad):
                self.scope['previous_camera'] = bad
                with self.assertRaises(ValueError): self.run_prepare()

    def test_same_episode_event_scene_and_reset_boundaries_keep_camera(self):
        self.first_commit()
        self.second['size'] = self.first['size']
        self.scope['scene'] = dict(self.scene, id='another_scene', reset=True)
        self.scope['event'] = {'unit_ids': list(self.scene['source_ids']), 'shots': []}
        with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_VARIATION'): self.run_prepare()

    def test_new_episode_explicit_opening_can_repeat_previous_size(self):
        self.first_commit()
        # Authorize this synthetic episode so the camera rule, not intake scope, is exercised.
        self.p['target_episodes'].append('02')
        self.second['size'] = self.first['size']
        self.second['photography']['relation'] = 'opening'
        self.scope['scene'] = dict(self.scene, episode='02')
        self.scope['units'] = {uid: dict(unit, episode='02') for uid, unit in self.scope['units'].items()}
        self.scope['previous_camera'] = None
        self.run_prepare(); self.run_commit()
        self.assertEqual(self.scope['previous_camera']['episode'], '02')

    def test_true_continue_compares_physical_choices_without_fake_final_unit(self):
        self.first_commit()
        self.second['size'] = self.first['size']
        self.second['photography'] = copy.deepcopy(self.first['photography'])
        self.second['photography']['relation'] = 'continue'
        self.run_prepare()
        self.assertNotIn('unit_id', self.scope['view']['camera_context']['photography'])
        self.second['photography']['lens_mm'] = 70
        with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_CONTINUATION'): self.run_prepare()

    def test_source_graphic_context_uses_real_environment(self):
        p, r, b, n, plan = graphic_inputs()
        scene = plan['scenes'][0]; raw = scene['events'][0]['shots'][0]
        first = d.prepare_shot(raw, {}, n, {x['id']: x for x in r['items']}, scene,
                              units={u['id']: u for u in b['story_units']}, previous_camera=None)
        camera = first['camera_context']
        self.assertEqual(camera['environment']['kind'], 'source_graphic')
        self.assertNotIn('camera_pos', camera['photography'])
        second = copy.deepcopy(raw); second['photography']['relation'] = 'cut'
        d.prepare_shot(second, {}, n, {x['id']: x for x in r['items']}, scene,
            units={u['id']: u for u in b['story_units']}, previous_graphic_frame=first['end_state'], previous_camera=camera)

    def test_legacy_single_shot_stays_available_but_final_compose_does_not_bypass(self):
        self.second['size'] = self.first['size']
        items = self.scope['items']; units = self.scope['units']
        a = d.prepare_shot(self.first, self.scene['initial_state'], self.n, items, self.scene, units=units)
        d.prepare_shot(self.second, a['state_facts']['end'], self.n, items, self.scene, units=units)
        with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_VARIATION'):
            d.compose(self.p, self.r, self.b, self.n, self.plan)


if __name__ == '__main__': unittest.main()
