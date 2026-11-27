"""Known source types before commit; synthetic controls, not performance review."""
import contextlib
import copy
import io
import re
import unittest
from pathlib import Path

from test_first_draft import inputs
import first_draft as d


class PrepareSoundModes(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.second_photo = copy.deepcopy(self.scene['events'][1]['shots'][0]['photography'])
        self.b['story_units'][0].update(type='vo', text='Aquí.')
        self.b['story_units'][1].update(type='dialogue', speaker='a', text='Sí.')
        self.units = {u['id']: u for u in self.b['story_units']}
        self.raw = self.scene['events'][0]['shots'][0]
        self.raw.update(duration=2.4, purpose='旁白接简短回答', picture='Ana先闭口停一拍，随后简短回答。',
            sfx='无', changes={}, action_ids=[], action_phases=[], speech=[
                {'unit_id': 'u1', 'start': 0, 'end': 5, 'window_start': 0, 'window_end': 1,
                 'voice_id': 'v', 'performance': '事后轻声叙述'},
                {'unit_id': 'u2', 'start': 0, 'end': 3, 'window_start': 1.3, 'window_end': 2.1,
                 'voice_id': 'v', 'performance': '自然简短回答'},
            ])
        self.raw.pop('action_seconds', None)
        self.scene['events'] = [{'unit_ids': ['u1', 'u2'], 'shots': [self.raw]}]
        self.event = dict(self.scene['events'][0], shots=[])
        self.items = {i['id']: i for i in self.r['items']}

    def prepare(self, **kwargs):
        return d.prepare_shot(self.raw, self.scene['initial_state'], self.n, self.items,
            self.scene, units=self.units, project=self.p, **kwargs)

    def compose(self):
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        return d.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_each_known_cross_group_refused_without_advancing(self):
        for left in ('vo', 'os'):
            for right in ('dialogue', 'offscreen'):
                for pair in ((left, right), (right, left)):
                    with self.subTest(pair=pair):
                        self.units['u1']['type'], self.units['u2']['type'] = pair
                        before = copy.deepcopy((self.raw, self.scene, self.event))
                        with self.assertRaisesRegex(ValueError, '^DRAFT_SOUND_MODE_COLLISION$'):
                            self.prepare(event=self.event)
                        self.assertEqual((self.raw, self.scene, self.event), before)
                        with self.assertRaisesRegex(ValueError, '^DRAFT_SOUND_MODE_COLLISION$'):
                            self.compose()

    def test_same_group_types_and_silent_frames_remain_legal(self):
        for pair in (('vo', 'os'), ('vo', 'vo'), ('dialogue', 'dialogue'), ('dialogue', 'offscreen')):
            with self.subTest(pair=pair):
                self.units['u1']['type'], self.units['u2']['type'] = pair
                self.assertEqual(len(self.prepare(event=self.event)['source_speech']), 2)
                self.assertEqual(len(self.compose()['segments'][0]['shots']), 1)
        self.raw['speech'] = []
        self.assertEqual(self.prepare(event=self.event)['source_speech'], [])

    def test_formal_event_without_project_still_checks_known_modes(self):
        with self.assertRaisesRegex(ValueError, '^DRAFT_SOUND_MODE_COLLISION$'):
            d.prepare_shot(self.raw, self.scene['initial_state'], self.n, self.items,
                           self.scene, units=self.units, event=self.event)

    def test_legacy_without_event_keeps_limited_preview_compatibility(self):
        self.assertEqual([s['source_unit']['type'] for s in self.prepare()['source_speech']], ['vo', 'dialogue'])
        with self.assertRaisesRegex(ValueError, '^DRAFT_SOUND_MODE_COLLISION$'):
            self.compose()

    def test_missing_units_or_source_refuses_as_source_error(self):
        with self.assertRaisesRegex(ValueError, '^DRAFT_EVENT_SOURCE_CONTEXT_REQUIRED$'):
            d.prepare_shot(self.raw, self.scene['initial_state'], self.n, self.items,
                           self.scene, event=self.event, project=self.p)
        self.raw['speech'][1]['unit_id'] = 'unknown'
        with self.assertRaisesRegex(ValueError, '^DRAFT_SPEECH_SOURCE_SPAN$'):
            self.prepare(event=self.event)

    def test_compose_preserves_prior_route_and_window_errors(self):
        self.raw['speech'][1]['voice_id'] = 'unknown'
        with self.assertRaisesRegex(ValueError, '^DRAFT_VOICE_ROUTE$'):
            self.compose()
        self.raw['speech'][1]['voice_id'] = 'v'
        self.raw['speech'][1]['window_start'] = .5
        with self.assertRaisesRegex(ValueError, '^DRAFT_SPEECH_WINDOW$'):
            self.compose()

    def test_same_event_can_switch_sound_group_in_separate_shots(self):
        later = copy.deepcopy(self.raw)
        self.raw['speech'] = self.raw['speech'][:1]
        self.raw['picture'] = 'Ana闭口静立门内。'
        later.update(purpose='回答门外短问', picture='Ana向门外简短回答。', size='特写', photography=self.second_photo)
        later['speech'] = later['speech'][1:]
        later['photography']['composition'] = ['Ana面部与门框边缘']
        self.scene['events'][0]['shots'] = [self.raw, later]
        self.assertEqual(len(self.prepare(event=self.event)['source_speech']), 1)
        shots = self.compose()['segments'][0]['shots']
        self.assertEqual([[sp['unit_id'] for sp in shot['speech']] for shot in shots], [['u1'], ['u2']])

    def test_default_template_clears_stale_view_and_refuses_commit(self):
        template = (Path(__file__).resolve().parents[1] / 'assets/write-plan.md').read_text('utf-8')
        blocks = re.findall(r'```python\n(.*?)\n```', template, re.S)
        prepare = next(b for b in blocks if b.startswith('from first_draft import prepare_shot\n'))
        commit = next(b for b in blocks if b.startswith('# writer-commit: next tool invocation'))
        scope = dict(raw=self.raw, row=self.raw, current=copy.deepcopy(self.scene['initial_state']),
                     names=self.n, items=self.items, scene=self.scene, units=self.units,
                     graphic_frame=None, previous_camera=None, event=self.event, batch=self.b,
                     project=self.p, resources=self.r, project_path=Path('current-project.json'), view={'stale': True})
        before = copy.deepcopy((scope['current'], self.event, scope['previous_camera']))
        with self.assertRaisesRegex(ValueError, '^DRAFT_SOUND_MODE_COLLISION$'), contextlib.redirect_stdout(io.StringIO()):
            exec(prepare, scope)
        self.assertIsNone(scope['view'])
        with self.assertRaises(TypeError):
            exec(commit, scope)
        self.assertEqual((scope['current'], self.event, scope['previous_camera']), before)

    def test_current_duration_keeps_priority_before_mode_collision(self):
        self.raw['duration'] = 9
        with self.assertRaisesRegex(ValueError, '^DRAFT_DURATION_OUTSIDE_LIMITS$'):
            self.prepare(event=self.event)
