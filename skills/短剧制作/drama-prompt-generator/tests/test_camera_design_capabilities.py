"""Synthetic text contract checks only; no media or platform execution."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs
import first_draft as d
import column_contract as c
import production_contract as pc
import remake_contract as rc
import prompt_workflow as pw
from test_blind_camera_validation import BlindCameraValidationTests, frozen_r8_frame
from workflow_contract import action_budget_error


class CameraDesignCapabilities(unittest.TestCase):
    def setUp(self):
        self.project, self.resources, self.batch, self.names, self.plan = inputs()
        self.raw = self.plan['scenes'][0]['events'][0]['shots'][0]

    def prepare(self):
        scene = self.plan['scenes'][0]
        return d.prepare_shot(self.raw, scene['initial_state'], self.names,
            {r['id']: r for r in self.resources['items']}, scene,
            units={u['id']: u for u in self.batch['story_units']},
            event=scene['events'][0], previous_camera=None, project=self.project)

    def test_wide_uses_explicit_new_task_contract(self):
        for size in c.WIDE_SIZES:
            self.raw['size'] = size
            with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_DECLARATION'):
                self.prepare()
            self.project['config']['wide_shot_contract'] = 'ordinary-wide/1'
            result = self.prepare()
            self.assertEqual(result['camera_context']['size'], size)
            self.assertIn(size, c.lens_text({'size': size, 'photography': self.raw['photography']}))
            self.project['config'].pop('wide_shot_contract')

    def test_three_effects_prepare_compile_and_sign(self):
        examples = [({'kind': 'freeze', 'frame_at': 1, 'hold_seconds': .2, 'sound': 'preserve_original'}, '定格0.2秒'),
                    ({'kind': 'step_printing', 'step_frames': 2, 'sound': 'preserve_original'}, '每2帧取一帧'),
                    ({'kind': 'speed', 'rate': 2, 'sound': 'preserve_original'}, '2x变速')]
        for effect, visible in examples:
            with self.subTest(effect=effect):
                original = copy.deepcopy(self.raw['speech'])
                base = copy.deepcopy(self.raw)
                self.raw['photography']['time_effect'] = effect
                result = self.prepare()
                self.assertEqual(result['speech'], original)
                self.assertEqual(result['photography']['time_effect'], effect)
                shot = dict(self.raw, motion='fixed')
                output = c.motion_text(shot)
                self.assertIn(visible, output)
                self.assertIn('原声按原时码连续', output)
                self.assertNotEqual(c.design_subject(base), c.design_subject(shot))
                self.assertNotEqual(pc.photo_signature(base), pc.photo_signature(shot))
                self.assertNotEqual(pc.camera_review_subject(base), pc.camera_review_subject(shot))
                self.assertIn('time_effect', rc.OBSERVED_PHOTO)
                self.raw = base

    def test_invalid_effects_are_rejected(self):
        for effect in ({'kind': [], 'sound': 'preserve_original'},
                       {'kind': 'speed', 'rate': 0, 'sound': 'preserve_original'},
                       {'kind': 'speed', 'rate': 2, 'sound': 'accelerate'},
                       {'kind': 'freeze', 'frame_at': 2.3, 'hold_seconds': .2, 'sound': 'preserve_original'},
                       {'kind': 'step_printing', 'step_frames': 1, 'sound': 'preserve_original'}):
            self.raw['photography']['time_effect'] = effect
            with self.subTest(effect=effect), self.assertRaises(ValueError):
                self.prepare()
        self.raw['photography']['time_effect'] = {'kind': 'speed', 'rate': 2, 'sound': 'preserve_original'}
        self.raw['photography']['time_mode'] = 'slow_motion'
        with self.assertRaises(ValueError): self.prepare()

    def test_compose_and_nine_column_render_preserve_speech(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'names.json').write_text(json.dumps(self.names, ensure_ascii=False), encoding='utf8')
            self.project['_path'] = str(Path(folder) / 'project.json')
            self.project['sources']['names'] = {'path': 'names.json'}
            self.project['config'].update(fixed_opening='现代写实；9:16。', wide_shot_contract='ordinary-wide/1')
            self.resources['voice_routes'][0].update(code='Audio1001', description='年轻女性，中声区', resource_id=None)
            for item in self.resources['items']:
                item.update(file=None, selection='candidate', state_id='source', version='synthetic', usage=[])
            self.raw['size'] = '远景'
            self.raw['photography']['time_effect'] = {'kind': 'speed', 'rate': 2, 'sound': 'preserve_original'}
            original_speech = copy.deepcopy(self.raw['speech'])
            self.plan['input_sha256'] = d.input_subject(self.project, self.resources, self.batch, self.names)
            output = d.compose(self.project, self.resources, self.batch, self.names, self.plan)
            shot = output['segments'][0]['shots'][0]
            self.assertEqual(shot['speech'], original_speech)
            rendered = pw.render_segment(self.project, self.resources, output, output['segments'][0])
            self.assertIn('镜头：远景', rendered)
            self.assertIn('画面按2x变速', rendered)
            self.assertIn('原声按原时码连续', rendered)
            self.assertIn('Sí. Estoy aquí.', rendered)

    def test_action_budget_accounts_for_speed_and_hold(self):
        shot = {'duration': 3, 'action_ids': ['a'], 'action_seconds': 2,
                'photography': {'time_effect': {'kind': 'speed', 'rate': .5, 'sound': 'preserve_original'}}}
        self.assertEqual(action_budget_error(shot), 'ACTION_TIME_OVERFLOW_NO_CLAMP')
        shot['photography']['time_effect']['rate'] = 2
        self.assertIsNone(action_budget_error(shot))
        shot['photography']['time_effect'] = {'kind': 'freeze', 'frame_at': 1, 'hold_seconds': 1.5, 'sound': 'preserve_original'}
        self.assertEqual(action_budget_error(shot), 'ACTION_TIME_OVERFLOW_NO_CLAMP')
        shot.pop('action_seconds')
        self.assertEqual(action_budget_error(shot), 'ACTION_SECONDS_REQUIRED_FOR_PLANNED_ACTION')

    def test_source_transfer_rejects_adding_effect_or_wide_size(self):
        from test_remake_compose import transfer_plan
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            transfer_plan(root, self.project, self.batch, self.plan)
            self.project['config']['wide_shot_contract'] = 'ordinary-wide/1'
            for field in ('effect', 'size'):
                raw = copy.deepcopy(self.raw)
                if field == 'effect':
                    raw['photography']['time_effect'] = {'kind': 'speed', 'rate': 2, 'sound': 'preserve_original'}
                else:
                    raw['size'] = '远景'
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'REMAKE_SOURCE_'):
                    rc.author_camera(self.project, raw, root)

    def test_voice_sample_rejects_unimplemented_effects(self):
        from test_voice_video import sample
        project, names, route, resources, batch = sample()
        route['design']['video']['variants'][0]['shots'][0]['photography']['time_effect'] = {
            'kind': 'speed', 'rate': 2, 'sound': 'preserve_original'}
        errors = []
        pw.validate_voices(resources, batch, names, 'draft', lambda *row: errors.append(row),
                           lambda *row: None, project=project)
        self.assertIn('VOICE_VIDEO_TIME_EFFECT_UNSUPPORTED', {row[0] for row in errors})

    def test_post_effect_changes_preserve_fixed_camera_continuation(self):
        original = {'size': '中景', 'photography': {'body': 'fixed', 'optics': 'none',
            'time_mode': 'normal', 'unit_id': 'same', 'viewpoint_key': 'same'}}
        for rate in (.5, 2):
            changed = copy.deepcopy(original)
            changed['photography']['time_effect'] = {'kind': 'speed', 'rate': rate, 'sound': 'preserve_original'}
            self.assertEqual(pc.continuation_errors(original, changed), [])
            self.assertEqual(pc.continuation_errors(changed, original), [])
            self.assertNotEqual(pc.photo_signature(original), pc.photo_signature(changed))


class CameraEffectChain(BlindCameraValidationTests):
    def test_effect_change_cannot_fake_cut_and_reset_chain(self):
        a, b = frozen_r8_frame(10), frozen_r8_frame(11)
        for sh in (a, b):
            sh['photography'].update(body='track', viewpoint_key='same', path_id='same')
        b['photography']['time_effect'] = {'kind': 'speed', 'rate': 2, 'sound': 'preserve_original'}
        errors, result = self.check([a, b])
        self.assertIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE', errors)
        self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG', errors)
        self.assertEqual(result['camera_units'][0]['seconds'], 3.12)


if __name__ == '__main__': unittest.main()
