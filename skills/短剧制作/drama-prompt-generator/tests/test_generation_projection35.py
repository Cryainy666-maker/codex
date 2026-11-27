"""Finite generation-entry regressions; never content, timing or media acceptance."""
import contextlib
import copy
import io
import re
import unittest
from pathlib import Path
from test_first_draft import inputs
import first_draft as d


class SharedGenerationProjection(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]

    def prepare(self, units=True):
        return d.prepare_shot(self.raw, self.scene['initial_state'], self.n,
            {r['id']: r for r in self.r['items']}, self.scene,
            units={u['id']: u for u in self.b['story_units']} if units else None)

    def compose(self):
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        return d.compose(self.p, self.r, self.b, self.n, self.plan)

    def static(self):
        self.raw.pop('action_seconds', None)
        self.raw['action_phases'] = []
        self.raw['changes'] = {}

    def test_current_source_speech_exact_and_ignores_raw_shadow(self):
        self.raw['source_speech'] = [{'fragment': 'forged'}]
        before = copy.deepcopy((self.raw, self.b, self.n))
        sp = self.prepare()['source_speech'][0]
        self.assertEqual(sp['source_unit'], self.b['story_units'][0])
        self.assertEqual(sp['fragment'], self.b['story_units'][0]['text'])
        for key in ('voice_id', 'performance', 'window_start', 'window_end'):
            self.assertEqual(sp[key], self.raw['speech'][0][key])
        self.assertTrue(sp['source_valid'])
        self.assertEqual((self.raw, self.b, self.n), before)

    def test_raw_preview_and_binding_shadows_never_become_authoritative(self):
        before = self.prepare()
        self.raw.update(global_scene='forged header', bindings=[{'accepted_forms': ['forged name']}],
                        visual_preview={'picture': 'forged preview'})
        after = self.prepare()
        for key in ('global_scene', 'bindings', 'visual_preview'):
            self.assertEqual(after[key], before[key])

    def test_source_graphic_global_preview_uses_no_fabricated_scene_code(self):
        from test_source_graphic import graphic_inputs
        p, r, b, names, plan = graphic_inputs()
        scene = plan['scenes'][0]
        view = d.prepare_shot(scene['events'][0]['shots'][0], {}, names, {}, scene,
                              units={x['id']: x for x in b['story_units']})
        self.assertEqual(view['visual_preview']['global_scene'], d.compose(p, r, b, names, plan)['segments'][0]['global_scene'])
        self.assertTrue(view['global_scene'].startswith('源内平面图文｜'))
        self.assertEqual(view['source_speech'], [])

    def test_four_voice_modes_and_current_fragment_are_not_summaries(self):
        for mode in ('vo', 'os', 'dialogue', 'offscreen'):
            with self.subTest(mode=mode):
                self.b['story_units'][0]['type'] = mode
                self.raw['speech'][0].update(start=4, end=9, performance='低声压怒，仍清楚')
                sp = self.prepare()['source_speech'][0]
                self.assertEqual(sp['fragment'], self.b['story_units'][0]['text'][4:9])
                self.assertEqual(sp['source_unit']['type'], mode)
                self.assertEqual(sp['performance'], '低声压怒，仍清楚')

    def test_missing_wrong_episode_action_or_bad_span_does_not_invent_fragment(self):
        for change in ('missing', 'episode', 'type', 'span'):
            with self.subTest(change=change):
                self.setUp()
                if change == 'missing': self.raw['speech'][0]['unit_id'] = 'unknown'
                if change == 'episode': self.b['story_units'][0]['episode'] = '02'
                if change == 'type': self.b['story_units'][0]['type'] = 'action'
                if change == 'span': self.raw['speech'][0]['end'] = 999
                sp = self.prepare()['source_speech'][0]
                self.assertIsNone(sp['fragment'])
                self.assertFalse(sp['source_valid'])
                self.assertIsNone(self.prepare()['speech_timing'][0]['timing'])
        self.assertIsNone(self.prepare(units=False)['source_speech'])

    def test_global_scene_preview_and_composed_header_share_current_description(self):
        self.scene['description'] = '床上展开的相册，旁边箱子装衣服。'
        view = self.prepare()
        self.assertEqual(view['global_scene'], 'Scene2007｜' + self.scene['description'])
        self.assertEqual(view['visual_preview']['global_scene'], self.compose()['segments'][0]['global_scene'])
        # Exposing stale dynamic text is not a claim that this header is semantically correct.
        self.assertIn('展开', view['global_scene'])

    def test_preview_binding_forms_match_context_and_temporary_definition(self):
        self.n['a'].update(name_zh='安娜', aliases=['Ana R.'])
        context = d.context(self.p, self.r, self.b, self.n)
        view = self.prepare()
        actual = next(x for x in context['resources'] if x['id'] == 'actor')
        bound = next(x for x in view['bindings'] if x.get('id') == 'actor')
        for key in ('accepted_forms', 'complete_visual_forms', 'explicit_aliases'):
            self.assertEqual(actual[key], bound[key])
        self.assertEqual(bound['accepted_forms'], ['Ana', '安娜', 'Ana R.'])
        temporary = next(x for x in view['bindings'] if x['reference_role'] == 'temporary_context')
        self.assertEqual(temporary['accepted_forms'], ['Beto'])
        self.assertIsNone(temporary['file'])

    def test_missing_declared_action_budget_rejects_in_prepare_and_compose(self):
        for declaration in ('action_phases', 'action_ids'):
            self.setUp()
            self.raw.pop('action_seconds')
            if declaration == 'action_ids':
                self.raw['action_phases'] = []
                self.raw['action_ids'] = ['u2']
            for call in (self.prepare, self.compose):
                with self.subTest(declaration=declaration, call=call.__name__):
                    with self.assertRaisesRegex(ValueError, 'ACTION_SECONDS_REQUIRED'):
                        call()

    def test_invalid_budget_rejects_early_without_default_or_partial_mutation(self):
        for value in (None, 0, -1, True, False, 3, float('nan'), float('inf')):
            self.raw['action_seconds'] = value
            before = copy.deepcopy(self.raw)
            with self.subTest(value=value):
                for call in (self.prepare, self.compose):
                    with self.assertRaisesRegex(ValueError, 'ACTION_TIME_OVERFLOW'):
                        call()
                self.assertIs(self.raw['action_seconds'], value)
                self.assertEqual(self.raw['changes'], before['changes'])

    def test_explicit_vo_budget_and_equal_duration_are_preserved_in_final_shot(self):
        self.b['story_units'][0]['type'] = 'vo'
        self.raw['action_seconds'] = self.raw['duration']
        result = self.compose()['segments'][0]['shots'][0]
        self.assertEqual(result['action_seconds'], self.raw['duration'])
        self.assertEqual(result['state_facts']['actions'], self.raw['action_phases'])
        self.assertTrue(self.prepare()['action_seconds_provided'])

    def test_static_unknown_observation_and_gaze_do_not_require_budget(self):
        self.static()
        for delta in ({}, {'a': {'hands': self.scene['initial_state']['a']['hands']}},
                      {'a': {'state': '特写首次看清袖口扣合'}}, {'a': {'gaze': '看向门外'}}):
            with self.subTest(delta=delta):
                self.raw['changes'] = delta
                view = self.prepare()
                self.assertEqual(view['known_state_text_differences'], [])
                self.assertIsNone(view['action_budget_attention'])
                self.assertFalse(view['action_seconds_provided'])
                self.assertNotIn('action_seconds', self.compose()['segments'][0]['shots'][0])

    def test_physical_synonym_is_attention_not_a_hard_action_claim(self):
        self.static()
        self.scene['initial_state']['a']['hands'] = '双手在腿上'
        self.raw['changes'] = {'a': {'hands': '左右手各放在膝上'}}
        view = self.prepare()
        self.assertEqual(view['known_state_text_differences'][0]['before'], '双手在腿上')
        self.assertIn('若物理不变', view['action_budget_attention'])
        self.assertNotIn('action_seconds', self.compose()['segments'][0]['shots'][0])

    def test_returning_action_without_delta_is_not_automatically_certified(self):
        self.static()
        self.raw['picture'] = 'Image1004右手从门板伸向桌面，随即收回原处。'
        view = self.prepare()
        self.assertEqual(view['known_state_text_differences'], [])
        self.assertIsNone(view['action_budget_attention'])
        self.assertFalse(view['action_seconds_provided'])
        # This must still be found by reading the real process in the existing action review.
        self.raw['action_phases'] = [{'id': 'reach_return', 'phase': 'completed'}]
        with self.assertRaisesRegex(ValueError, 'ACTION_SECONDS_REQUIRED'):
            self.prepare()

    def test_real_writer_helper_passes_only_explicit_budget_and_phases(self):
        template = (Path(__file__).resolve().parents[1] / 'assets/write-plan.md').read_text(encoding='utf-8')
        snippet = next(s for s in re.findall(r'```python\n(.*?)\n```', template, re.S)
                       if 'from first_draft import prepare_shot' in s)
        scope = dict(raw=copy.deepcopy(self.raw), row=copy.deepcopy(self.raw), current=copy.deepcopy(self.scene['initial_state']),
            names=self.n, items={x['id']: x for x in self.r['items']}, scene=self.scene, previous_camera=None,
            units={x['id']: x for x in self.b['story_units']}, batch=self.b, event={'unit_ids':['u1'],'shots':[]},
            project=self.p,resources=self.r,project_path=Path('current-project.json'))
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(snippet, 'actual writer snippet', 'exec'), scope)
        helper = scope['action_for_shot']
        self.assertEqual(helper(), {})
        self.assertEqual(helper(action_seconds=None), {'action_seconds': None})
        phases = [{'id': 'box_lift', 'phase': 'completed'}]
        value = helper(action_seconds=2.1, action_phases=phases)
        self.assertEqual(value, {'action_seconds': 2.1, 'action_phases': phases})
        value['action_phases'][0]['phase'] = 'start'
        self.assertEqual(phases[0]['phase'], 'completed')


if __name__ == '__main__':
    unittest.main()
