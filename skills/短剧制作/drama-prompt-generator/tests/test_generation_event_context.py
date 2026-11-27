"""Actual writer event scope before commit; legacy/final controls stay available."""
import contextlib
import copy
import io
import re
import unittest
from pathlib import Path

from test_first_draft import inputs
from test_source_graphic import graphic_inputs
import first_draft as d


class GenerationEventContext(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]
        self.units = {u['id']: u for u in self.b['story_units']}
        self.items = {r['id']: r for r in self.r['items']}

    def prepare(self, event, raw=None, scene=None, units=None):
        return d.prepare_shot(raw or self.raw, self.scene['initial_state'], self.n,
            self.items, scene or self.scene, units=self.units if units is None else units, event=event)

    def test_cross_event_action_rejected_before_writer_can_commit(self):
        self.raw['action_ids'] = ['u2']
        event = self.scene['events'][0]
        # This is the late-feedback counterexample: valid original action, wrong current event.
        self.assertTrue(d.prepare_shot(self.raw, self.scene['initial_state'], self.n,
            self.items, self.scene, units=self.units)['source_actions'])
        blocks = re.findall(r'```python\n(.*?)\n```',
            (Path(__file__).resolve().parents[1] / 'assets/write-plan.md').read_text('utf-8'), re.S)
        prepare = next(b for b in blocks if b.startswith('from first_draft import prepare_shot\n'))
        commit = next(b for b in blocks if b.startswith('# writer-commit: next tool invocation'))
        target = dict(unit_ids=event['unit_ids'], shots=[])
        scope = dict(raw=self.raw, row=self.raw, current=copy.deepcopy(self.scene['initial_state']),
            names=self.n, items=self.items, scene=self.scene, units=self.units,
            previous_camera=None, graphic_frame=None, batch=self.b, event=target,
            project=self.p, resources=self.r, project_path=Path('current-project.json'))
        before = copy.deepcopy((scope['current'], scope['previous_camera'], target))
        with self.assertRaisesRegex(ValueError, 'DRAFT_ACTION_SOURCE'), contextlib.redirect_stdout(io.StringIO()):
            exec(prepare, scope)
        self.assertIsNone(scope['view'])
        with self.assertRaises(TypeError): exec(commit, scope)
        self.assertEqual((scope['current'], scope['previous_camera'], target), before)
        with self.assertRaisesRegex(ValueError, 'DRAFT_ACTION_SOURCE'):
            d.compose(self.p, self.r, self.b, self.n, self.plan)
        del scope['event']
        with self.assertRaises(NameError), contextlib.redirect_stdout(io.StringIO()): exec(prepare, scope)
        self.assertIsNone(scope['view'])

    def test_unknown_or_wrong_role_action_cannot_use_global_unit_index(self):
        event = {'unit_ids': ['u1', 'u2'], 'shots': []}
        for uid in ('missing', 'u1'):
            with self.subTest(uid=uid):
                self.raw['action_ids'] = [uid]
                with self.assertRaisesRegex(ValueError, 'DRAFT_ACTION_SOURCE'): self.prepare(event)

    def test_speech_and_literal_must_belong_to_the_current_event(self):
        with self.assertRaisesRegex(ValueError, 'DRAFT_SPEECH_SOURCE_SPAN'):
            self.prepare({'unit_ids': ['u2']})
        raw = copy.deepcopy(self.scene['events'][1]['shots'][0]); raw['action_ids'] = []
        with self.assertRaisesRegex(ValueError, 'DRAFT_LITERAL_SOURCE_SPAN'):
            self.prepare({'unit_ids': ['u1']}, raw=raw)
        # Valid membership does not excuse malformed characters or a missing label.
        raw['source_literal_spans'][0]['end'] = 9999
        with self.assertRaisesRegex(ValueError, 'DRAFT_LITERAL_SOURCE_SPAN'):
            self.prepare({'unit_ids': ['u2']}, raw=raw)

    def test_event_and_scene_range_cannot_be_faked_or_cross_episode(self):
        for event in (None, {}, [], {'unit_ids': []}, {'unit_ids': ['u1', 'u1']},
                      {'unit_ids': ['missing']}, {'unit_ids': [True]}):
            with self.subTest(event=event):
                with self.assertRaisesRegex(ValueError, 'DRAFT_EVENT_SOURCE_IDS_REQUIRED'):
                    self.prepare(event)
        scene = dict(self.scene, source_ids=['u1'])
        with self.assertRaisesRegex(ValueError, 'DRAFT_EVENT_SOURCE_IDS_REQUIRED'):
            self.prepare({'unit_ids': ['u2']}, scene=scene)
        scene = dict(self.scene, episode='02')
        with self.assertRaisesRegex(ValueError, 'DRAFT_SCENE_SOURCE_BASIS_REQUIRED'):
            self.prepare({'unit_ids': ['u1']}, scene=scene)

    def test_legal_scope_keeps_full_view_identical_and_requires_source_context(self):
        legacy = d.prepare_shot(self.raw, self.scene['initial_state'], self.n,
            self.items, self.scene, units=self.units)
        current = self.prepare(self.scene['events'][0])
        # Only the new declared event-local sound history differs from the
        # legacy call with no event. All original view fields stay identical.
        current_sound = current.pop('sound_context'); legacy_sound = legacy.pop('sound_context')
        self.assertEqual(current, legacy)
        repeat = current_sound.pop('repeat_event_attention')
        self.assertEqual(repeat['previous']['picture'], self.scene['events'][0]['shots'][-1]['picture'])
        self.assertEqual(repeat['previous']['source_ids'], self.scene['events'][0]['unit_ids'])
        self.assertEqual(repeat['current']['picture'], self.raw['picture'])
        self.assertEqual(repeat['current']['source_ids'], self.scene['events'][0]['unit_ids'])
        self.assertIn('逐项', repeat['instruction'])
        for key in ('history_scope', 'previous', 'last_declared_event'):
            current_sound.pop(key); legacy_sound.pop(key)
        self.assertEqual(current_sound, legacy_sound)
        with self.assertRaisesRegex(ValueError, 'DRAFT_EVENT_SOURCE_CONTEXT_REQUIRED'):
            d.prepare_shot(self.raw, self.scene['initial_state'], self.n, self.items,
                self.scene, event=self.scene['events'][0])

    def test_same_action_can_continue_under_a_complete_vo_in_one_event(self):
        first = self.raw
        second = self.scene['events'][1]['shots'][0]
        self.units['u1'].update(type='action', speaker='')
        self.units['u2'].update(type='vo', speaker='a', text='Estoy aquí. Todo sigue su curso.')
        first.update(action_ids=['u1'], action_phases=[{'id': 'packing', 'phase': 'ongoing'}],
            speech=[dict(first['speech'][0], unit_id='u2', end=11, performance='平静回述')])
        second.update(action_ids=['u1'], action_phases=[{'id': 'packing', 'phase': 'completed'}],
            speech=[dict(first['speech'][0], start=11, end=len(self.units['u2']['text']))])
        second.pop('source_literal_spans', None)
        event = {'unit_ids': ['u1', 'u2'], 'shots': [first, second]}
        self.scene['events'] = [event]
        self.prepare(event)
        self.prepare(event, raw=second)
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        shots = d.compose(self.p, self.r, self.b, self.n, self.plan)['segments'][0]['shots']
        self.assertEqual([q['state_facts']['actions'][0]['phase'] for q in shots], ['ongoing', 'completed'])
        self.assertEqual(''.join(self.units['u2']['text'][sp['start']:sp['end']]
            for q in shots for sp in q['speech']), self.units['u2']['text'])

    def test_legacy_final_diagnostic_order_is_preserved(self):
        self.raw.update(duration=99, action_ids=['u2'])
        with self.assertRaisesRegex(ValueError, 'DRAFT_ACTION_SOURCE'):
            self.prepare(self.scene['events'][0])
        with self.assertRaisesRegex(ValueError, 'DRAFT_DURATION_OUTSIDE_LIMITS'):
            d.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_source_graphic_original_role_checks_still_apply(self):
        p, r, b, n, plan = graphic_inputs()
        scene = plan['scenes'][0]; event = scene['events'][0]
        view = d.prepare_shot(event['shots'][0], {}, n, {}, scene,
            units={u['id']: u for u in b['story_units']}, event=event)
        self.assertTrue(view['visual_preview'])


if __name__ == '__main__': unittest.main()
