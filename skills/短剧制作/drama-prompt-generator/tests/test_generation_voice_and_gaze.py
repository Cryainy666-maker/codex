"""Generation-entry counterexamples; no semantic, audio, or first-draft pass."""
import copy
import unittest
from unittest import mock

from test_first_draft import inputs, d
from test_voice_video import current_design, sample


class GenerationVoiceVideo(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        _, _, route, _, _ = sample()
        route['design'] = current_design(route['design'])
        self.r['voice_routes'] = [route]
        self.p['config']['frame'] = '9:16'
        self.b['coarse_segments'] = [{'id': 'EP01_A', 'episode': '01', 'people': ['a', 'b']},
                                     {'id': 'EP01_B', 'episode': '01', 'people': ['a']}]
        self.b['appearances'] = d.appearance_template(self.p, self.b)
        self.b['appearances'].update(status='reviewed', reviewer='SYNTHETIC source inventory',
            coverage='full_adopted_script', basis='SYNTHETIC complete current source inventory')
        for row in self.b['appearances']['entities']:
            row['basis'] = 'SYNTHETIC exact current coarse appearances'
        self.assertEqual(d.appearance_classification_readiness(self.p, self.b, self.n), [])
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)

    def prepare(self, **extra):
        items, problems = d.planning_items(self.r)
        self.assertEqual(problems, [])
        return d.prepare_shot(self.raw, self.scene['initial_state'], self.n, items,
            self.scene, units={u['id']: u for u in self.b['story_units']},
            event={'unit_ids': ['u1'], 'shots': []}, project=self.p,
            resources=self.r, batch=self.b, **extra)

    def test_bad_existing_sample_rejects_in_prepare_and_compose_without_writes(self):
        self.r['voice_routes'][0]['design']['video']['variants'][0]['shots'][0]['photography']['relation'] = 'cut'
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        before = copy.deepcopy((self.p, self.r, self.b, self.n, self.plan))
        for operation in (self.prepare, lambda: d.compose(self.p, self.r, self.b, self.n, self.plan)):
            with self.subTest(operation=operation), self.assertRaisesRegex(ValueError, 'DRAFT_VOICE_VIDEO_INVALID.*VOICE_VIDEO_CAMERA_RELATION'):
                operation()
            self.assertEqual((self.p, self.r, self.b, self.n, self.plan), before)

    def test_legal_present_sample_does_not_probe_any_audio_file(self):
        from synthetic_intake import forbid_audio_io
        with forbid_audio_io():
            self.prepare()
            self.assertTrue(d.compose(self.p, self.r, self.b, self.n, self.plan)['segments'])

    def test_unused_bad_route_does_not_block_actual_speaker(self):
        unused = copy.deepcopy(self.r['voice_routes'][0])
        unused.update(id='unused', entity_id='b')
        unused['design']['video']['variants'][0]['shots'][0]['photography']['relation'] = 'cut'
        self.r['voice_routes'].append(unused)
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        self.prepare()
        self.assertTrue(d.compose(self.p, self.r, self.b, self.n, self.plan)['segments'])

    def test_missing_legacy_and_description_only_designs_keep_existing_boundary(self):
        route = self.r['voice_routes'][0]
        for design in (None, {'mode': 'description_only'},
                       {'mode': 'sample_prompt', 'sample_video': 'historical text'}):
            with self.subTest(design=design):
                route['design'] = design
                self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
                self.prepare()
                self.assertTrue(d.compose(self.p, self.r, self.b, self.n, self.plan)['segments'])

    def test_legacy_contract_and_old_low_level_call_do_not_add_sample_gate(self):
        route = self.r['voice_routes'][0]
        route['design']['video']['variants'][0]['shots'][0]['photography']['relation'] = 'cut'
        self.p['workflow_contract_version'] = '1.6.5-a'
        self.prepare()
        self.assertEqual(d._speech_voice_route(self.raw['speech'][0], self.b['story_units'][0], {'v': route}, {}), route)

    def test_unknown_classification_and_legacy_priority_keep_existing_gate_scope(self):
        route = self.r['voice_routes'][0]
        route['design']['video']['variants'][0]['shots'][0]['photography']['relation'] = 'cut'
        self.b['appearances']['status'] = 'pending'
        self.prepare()
        self.b['appearances']['status'] = 'reviewed'
        for key in ('sample_video', 'narration_sample'):
            route['design'][key] = 'historical input kept for the existing legacy path'
            self.prepare()
            route['design'].pop(key)

    def test_existing_static_identity_warning_does_not_become_hard_rejection(self):
        self.n['d'] = {'name': 'Doctor'}
        self.r['voice_routes'][0]['design']['video']['variants'][0]['environment'] = "Doctor's office，柔和顶灯"
        self.prepare()

    def test_classified_single_person_description_needs_no_sample(self):
        self.b['coarse_segments'] = self.b['coarse_segments'][:1]
        self.b['appearances'] = d.appearance_template(self.p, self.b)
        self.b['appearances'].update(status='reviewed', reviewer='SYNTHETIC source inventory',
            coverage='full_adopted_script', basis='SYNTHETIC one segment for this speaker')
        for row in self.b['appearances']['entities']:
            row['basis'] = 'SYNTHETIC current whole-source appearances'
        route = self.r['voice_routes'][0]
        route.update(state='described', code=None, resource_id=None,
                     design={'mode': 'description_only', 'description': route['description']})
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        self.prepare()
        self.assertTrue(d.compose(self.p, self.r, self.b, self.n, self.plan)['segments'])


class GenerationGazeProjection(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.current = self.scene['initial_state']
        self.current['a'].update(space='Image1004站在门内，头朝门口',
            state='深色外套未变', gaze='门口')
        self.raw = copy.deepcopy(self.scene['events'][0]['shots'][0])
        self.raw.update(picture='Image1004由门口转目到窗边，身体保持原地。',
            changes={'a': {'gaze': '窗边'}}, action_phases=[])
        self.raw.pop('action_seconds', None)

    def prepare(self, *, units=True):
        items, _ = d.planning_items(self.r)
        return d.prepare_shot(self.raw, self.current, self.n, items, self.scene,
            units={u['id']: u for u in self.b['story_units']} if units else None,
            project=self.p, resources=self.r)

    def test_gaze_delta_exposes_actual_before_after_and_own_retained_head_space(self):
        before = copy.deepcopy((self.current, self.raw))
        view = self.prepare()
        delta = next(row for row in view['known_state_text_differences'] if row['field'] == 'gaze')
        self.assertEqual((delta['before'], delta['after']), ('门口', '窗边'))
        kept = {(row['entity_id'], row['field']): row['value'] for row in delta['retained_facts_to_recheck']}
        self.assertEqual(kept['a', 'space'], 'Image1004站在门内，头朝门口')
        self.assertEqual(kept['a', 'state'], '深色外套未变')
        self.assertIsNone(view['action_budget_attention'])
        self.assertEqual((self.current, self.raw), before)

    def test_hand_change_exposes_own_stale_object_phase_without_guessing_prop_alias(self):
        self.current['a']['space'] = 'Image1004站在桌旁，面对展开的文件夹'
        self.current['a']['hands'] = '右手扶展开的封面'
        self.raw.update(changes={'a': {'hands': '合夹后已松手'}},
            picture='Image1004合上文件夹并松手。', action_seconds=1.8)
        delta = self.prepare()['known_state_text_differences'][0]
        self.assertTrue(any(row['entity_id'] == 'a' and row['field'] == 'space'
            and row['value'] == self.current['a']['space'] for row in delta['retained_facts_to_recheck']))

    def test_legal_eye_only_change_is_a_cue_without_forced_body_movement_or_budget(self):
        self.current['a']['space'] = 'Image1004站在窗旁，身体面向室内'
        view = self.prepare()
        self.assertEqual(view['state_facts']['end']['a']['space'], self.current['a']['space'])
        self.assertIsNone(view['action_budget_attention'])
        self.assertNotIn('error', view)

    def test_no_change_unknown_first_gaze_and_legacy_scope_do_not_invent_differences(self):
        self.raw['changes'] = {}
        self.assertEqual(self.prepare()['known_state_text_differences'], [])
        self.current['a'].pop('gaze')
        self.raw['changes'] = {'a': {'gaze': '窗边'}}
        self.assertEqual(self.prepare()['known_state_text_differences'], [])
        self.current['a']['gaze'] = '门口'
        self.assertEqual(self.prepare(units=False)['known_state_text_differences'], [])
        self.p['workflow_contract_version'] = '1.6.5-a'
        self.assertEqual(self.prepare()['known_state_text_differences'], [])

    def test_explicit_gaze_clear_shows_null_without_clearing_hands_or_state(self):
        self.raw['changes'] = {'a': {'gaze': None}}
        view = self.prepare()
        delta = view['known_state_text_differences'][0]
        self.assertEqual(delta['field'], 'gaze')
        self.assertIsNone(delta['after'])
        self.assertNotIn('gaze', view['state_facts']['end']['a'])
        self.assertEqual(view['state_facts']['end']['a']['hands'], self.current['a']['hands'])
        self.assertEqual(view['state_facts']['end']['a']['state'], self.current['a']['state'])
        self.assertIsNone(view['action_budget_attention'])


if __name__ == '__main__':
    unittest.main()
