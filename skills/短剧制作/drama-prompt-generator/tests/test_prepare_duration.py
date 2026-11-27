"""Current-project early duration controls; synthetic tests are not content review."""
import contextlib
import copy
import io
import re
import unittest
from pathlib import Path

from test_first_draft import inputs
from test_source_graphic import graphic_inputs
import first_draft as d


class PrepareDuration(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]
        self.items = {r['id']: r for r in self.r['items']}
        self.units = {u['id']: u for u in self.b['story_units']}

    def prepare(self, **kwargs):
        return d.prepare_shot(self.raw, self.scene['initial_state'], self.n,
                              self.items, self.scene, units=self.units, **kwargs)

    def empty(self):
        self.raw.update(visible_ids=[], visibility={'partial_ids': [], 'offscreen_ids': [], 'mouth_visible_ids': []},
                        resource_ids=[], context_resource_ids=[], changes={}, speech=[], action_ids=[], action_phases=[],
                        picture='窗玻璃雨线掠过空墙。', sfx='无', empty_purpose='transition', duration=.8)
        self.raw.pop('action_seconds', None)
        self.raw['photography']['composition'] = ['窗玻璃雨线与空墙']
        self.scene['empty_space'] = '窗旁空墙前，无人物入镜'

    def test_long_shots_reject_before_view_without_mutation(self):
        for duration in (3.0001, 4.4, 9):
            with self.subTest(duration=duration):
                self.raw['duration'] = duration
                before = copy.deepcopy((self.raw, self.scene, self.p, self.b))
                with self.assertRaisesRegex(ValueError, 'DRAFT_DURATION_OUTSIDE_LIMITS'):
                    self.prepare(project=self.p)
                self.assertEqual((self.raw, self.scene, self.p, self.b), before)

    def test_invalid_and_below_minimum_duration_reject(self):
        for duration in (None, False, '2.4', 0, -1, float('nan'), float('inf')):
            with self.subTest(duration=duration):
                self.raw['duration'] = duration
                with self.assertRaisesRegex(ValueError, 'DRAFT_DURATION_OUTSIDE_LIMITS'):
                    self.prepare(project=self.p)

    def test_inclusive_limits_and_changed_project_not_hardcoded(self):
        self.raw['action_seconds'] = .8
        for duration in (1.2, 3):
            self.raw['duration'] = duration
            self.assertEqual(self.prepare(project=self.p)['duration'], duration)
        self.p['config']['shot_max'] = 4.2
        self.raw['duration'] = 3.6
        with self.assertRaisesRegex(ValueError, 'DRAFT_DURATION_OUTSIDE_LIMITS'):
            self.prepare(project=self.p)
        self.p['config']['shot_max'] = 2.4
        self.raw['duration'] = 2.5
        with self.assertRaisesRegex(ValueError, 'DRAFT_DURATION_OUTSIDE_LIMITS'):
            self.prepare(project=self.p)

    def test_project_missing_limits_does_not_fallback(self):
        for project in ({}, {'config': {}}, {'config': {'shot_min': 1.2, 'shot_max': False}},
                        {'config': {'shot_min': 1.2, 'shot_max': float('inf')}}):
            with self.subTest(project=project):
                with self.assertRaisesRegex(ValueError, 'DRAFT_LIMITS_REQUIRED'):
                    actual = copy.deepcopy(self.p); actual['config'] = project.get('config', {})
                    self.prepare(project=actual)

    def test_real_empty_transition_keeps_voice_over_and_os_exception(self):
        self.empty()
        for duration in (.1, 1.2):
            self.raw['duration'] = duration
            self.assertEqual(self.prepare(project=self.p)['duration'], duration)
        self.raw['duration'] = .8
        self.raw['speech'] = [{'unit_id': 'u1', 'start': 0, 'end': 3, 'window_start': 0, 'window_end': .8,
                               'voice_id': 'v', 'performance': '自然简短收句'}]
        for mode in ('vo', 'os'):
            self.units['u1']['type'] = mode
            self.assertEqual(self.prepare(project=self.p)['duration'], .8)
        from workflow_contract import shot_duration_allowed
        for mode in ('dialogue', 'offscreen', 'action', 'unknown'):
            self.units['u1']['type'] = mode
            self.assertTrue(shot_duration_allowed(self.raw, self.units, 1.2, 3))

    def test_source_action_and_graphic_do_not_inherit_empty_exception(self):
        self.empty()
        self.raw.update(action_ids=['u2'], action_seconds=.4)
        self.assertEqual(self.prepare(project=self.p)['duration'], .8)
        p, r, b, n, plan = graphic_inputs()
        scene = plan['scenes'][0]
        raw = scene['events'][0]['shots'][0]
        raw.update(duration=.8, action_seconds=.8)
        self.assertEqual(d.prepare_shot(raw, {}, n, {}, scene,
                         units={u['id']: u for u in b['story_units']}, project=p)['duration'], .8)
        raw.update(duration=3, action_seconds=3)
        self.assertEqual(d.prepare_shot(raw, {}, n, {}, scene,
                         units={u['id']: u for u in b['story_units']}, project=p)['duration'], 3)

    def test_legacy_no_project_does_not_claim_current_limit_check(self):
        self.raw['duration'] = 4.4
        self.assertEqual(self.prepare()['duration'], 4.4)
        with self.assertRaisesRegex(ValueError, 'DRAFT_DURATION_OUTSIDE_LIMITS'):
            d.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_actual_default_template_rejects_before_commit(self):
        template = (Path(__file__).resolve().parents[1] / 'assets/write-plan.md').read_text('utf-8')
        blocks = re.findall(r'```python\n(.*?)\n```', template, re.S)
        prepare = next(b for b in blocks if b.startswith('from first_draft import prepare_shot\n'))
        commit = next(b for b in blocks if b.startswith('# writer-commit: next tool invocation'))
        self.raw['duration'] = 9
        event = {'unit_ids': ['u1'], 'shots': []}
        scope = dict(raw=self.raw, row=self.raw, current=copy.deepcopy(self.scene['initial_state']),
                     names=self.n, items=self.items, scene=self.scene, units=self.units,
                     graphic_frame=None, previous_camera=None, event=event, batch=self.b,
                     project=self.p, project_path=Path('current-project.json'), resources=self.r)
        before = copy.deepcopy((scope['current'], event, scope['previous_camera']))
        with self.assertRaisesRegex(ValueError, 'DRAFT_DURATION_OUTSIDE_LIMITS'), contextlib.redirect_stdout(io.StringIO()):
            exec(prepare, scope)
        self.assertIsNone(scope['view'])
        with self.assertRaises(TypeError):
            exec(commit, scope)
        self.assertEqual((scope['current'], event, scope['previous_camera']), before)
