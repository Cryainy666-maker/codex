"""Declared-camera regressions; synthetic source controls do not verify pixels."""
import copy
import unittest

import test_blind_camera_validation as controls
import production_contract as pc
frozen_r8_frame = controls.frozen_r8_frame


class R11CameraBoundaryTests(unittest.TestCase):
    setUp = controls.BlindCameraValidationTests.setUp
    tearDown = controls.BlindCameraValidationTests.tearDown
    reset = controls.BlindCameraValidationTests.reset

    def check(self, frames, segments=None):
        return controls.BlindCameraValidationTests.check(self, frames or [segments[0]['shots'][0]], segments)

    def episode_pair(self, *, relation='opening', kind='new_episode'):
        a, b = frozen_r8_frame(10), frozen_r8_frame(11)
        a['photography']['relation'] = 'opening'
        a['continuity']['mode'] = 'opening'
        b['photography']['relation'] = relation
        self.reset(b, kind)
        if relation == 'opening':
            b['continuity']['mode'] = 'opening'
        return [
            {'id': 'EP24_Z', 'episode': '24', 'shots': [a], 'continuation': {'use': False}},
            {'id': 'EP25_A', 'episode': '25', 'shots': [b], 'continuation': {'use': False}},
        ]

    def test_current_sourced_independent_opening_starts_its_own_unit(self):
        segments = self.episode_pair()
        errors, result = self.check([], segments=segments)
        for code in ('SEGMENT_TITLE_NOT_A_CAMERA_CUT', 'CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',
                     'CONTINUOUS_CAMERA_UNIT_TOO_LONG', 'BOUNDARY_EDIT_PLAN_REQUIRED'):
            self.assertNotIn(code, errors)
        self.assertEqual([u['seconds'] for u in result['camera_units']], [1.56, 1.56])

    def test_independent_opening_cannot_reuse_an_existing_unit_identity(self):
        segments = self.episode_pair()
        segments[1]['shots'][0]['photography']['unit_id'] = segments[0]['shots'][0]['photography']['unit_id']
        errors, _ = self.check([], segments=segments)
        self.assertIn('CAMERA_UNIT_REUSED_AFTER_CUT', errors)

    def test_unsourced_stale_foreign_or_same_episode_opening_does_not_reset(self):
        for invalid in ('missing', 'stale', 'foreign', 'same_episode', 'not_first', 'wrong_mode'):
            with self.subTest(invalid=invalid):
                segments = self.episode_pair()
                b = segments[1]['shots'][0]
                if invalid == 'missing': b['state_reset'].pop('source')
                elif invalid == 'stale': b['state_reset']['source']['sha256'] = '0' * 64
                elif invalid == 'foreign': b['state_reset']['project_id'] = 'other'
                elif invalid == 'same_episode': segments[0]['episode'] = '25'
                elif invalid == 'wrong_mode': b['continuity']['mode'] = 'continuous'
                else:
                    segments = [dict(segments[0], shots=[segments[0]['shots'][0], b])]
                errors, result = self.check([], segments=segments)
                self.assertIn('SEGMENT_TITLE_NOT_A_CAMERA_CUT', errors)
                self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG', errors)
                self.assertEqual(result['camera_units'][0]['seconds'], 3.12)

    def test_real_cross_episode_continue_keeps_camera_limit_and_edit_plan(self):
        for keep_reset in (False, True):
            with self.subTest(keep_reset=keep_reset):
                segments = self.episode_pair(relation='continue')
                a, b = segments[0]['shots'][0], segments[1]['shots'][0]
                if not keep_reset: b.pop('state_reset')
                b['continuity']['mode'] = 'continuous'
                b['photography'].update(unit_id=a['photography']['unit_id'],
                                        viewpoint_key=a['photography']['viewpoint_key'])
                b['transition'] = '继续前镜取景'
                errors, result = self.check([], segments=segments)
                self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG', errors)
                self.assertIn('BOUNDARY_EDIT_PLAN_REQUIRED', errors)
                self.assertNotIn('CAMERA_UNIT_CONTINUATION_INCOMPATIBLE', errors)
                self.assertEqual(result['camera_units'][0]['seconds'], 3.12)

    def test_actual_v_ep13_subject_drop_cannot_manufacture_cut(self):
        """V EP13_A02/A03 formerly split 4.6s solely on the subject declaration."""
        a, b = frozen_r8_frame(10), frozen_r8_frame(11)
        for sh, duration in ((a, 2), (b, 2.6)):
            sh['duration'] = duration
            sh['size'] = '中近景'
            sh['environment']['resource_id'] = 'D_S22'
            sh['photography'].update(camera_pos='门外男方肩侧朝房内', camera_angle='平视',
                camera_height_m=1.45, camera_distance_m=1.9, lens_mm=65.0, aperture=2.8,
                dof='浅景深', composition=['Image1019面部及门边', '男方肩缘'],
                viewpoint_key='门外男方肩侧朝房内|Image1019面部及门边|男方肩缘',
                path_id='门外男方肩侧朝房内')
        self.names['tomas'] = {'name': 'Tomás'}
        a['photography']['subject_ids'] = ['ines', 'tomas']
        a['visible_ids'] = ['ines', 'tomas']
        errors, result = self.check([a, b])
        self.assertEqual(pc.physical_frame_signature(a), pc.physical_frame_signature(b))
        self.assertIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE', errors)
        self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG', errors)
        self.assertEqual(result['camera_units'][0]['seconds'], 4.6)

    def test_fixed_continue_can_show_person_entering_or_leaving(self):
        for entering in (False, True):
            with self.subTest(entering=entering):
                a, b = frozen_r8_frame(10), frozen_r8_frame(11)
                for sh in (a, b): sh['duration'] = 1.3
                changed = b if entering else a
                changed['visible_ids'] = ['ines', 'other']
                changed['photography']['subject_ids'] = ['ines', 'other']
                b['photography'].update(relation='continue', unit_id=a['photography']['unit_id'],
                                        viewpoint_key=a['photography']['viewpoint_key'])
                b['transition'] = '继续前镜取景'
                self.assertEqual(pc.continuation_errors(a, b), [])
                errors, result = self.check([a, b])
                self.assertEqual(errors, set())
                self.assertEqual(result['camera_units'][0]['seconds'], 2.6)
                b['photography']['camera_pos'] = '真正换到门外'
                self.assertIn('STATIC_CAMERA_CONTINUATION_CHANGED_FRAME', pc.continuation_errors(a, b))

    def test_direct_tail_continuation_does_not_treat_subject_inventory_as_camera(self):
        segments = self.episode_pair(relation='continue')
        segments[0]['episode'] = '25'
        a, b = segments[0]['shots'][0], segments[1]['shots'][0]
        b.pop('state_reset')
        b['continuity']['mode'] = 'continuous'
        a['visible_ids'] = ['ines', 'other']
        a['photography']['subject_ids'] = ['ines', 'other']
        b['photography'].update(unit_id=a['photography']['unit_id'],
                                viewpoint_key=a['photography']['viewpoint_key'])
        b['transition'] = '继续前镜取景'
        segments[1]['continuation'] = {'use': True, 'from': segments[0]['id']}
        errors, _ = self.check([], segments=segments)
        self.assertNotIn('DIRECT_TAIL_START_FRAME_INCOMPATIBLE', errors)
        self.assertNotIn('STATIC_CAMERA_CONTINUATION_CHANGED_FRAME', errors)

    def test_adjacent_helper_preserves_size_angle_and_continue_exemption(self):
        a = {'size': '中景', 'motion': 'fixed', 'angle_key': 'front'}
        b = copy.deepcopy(a)
        self.assertEqual(pc.adjacent_camera_errors(a, b), [
            'ADJACENT_SAME_SHOT_SIZE', 'ADJACENT_SAME_ANGLE_COMPOSITION'])
        self.assertEqual(pc.adjacent_camera_errors(a, dict(b, size='近景', angle_key='side')), [])
        b['photography'] = {'relation': 'continue'}
        self.assertEqual(pc.adjacent_camera_errors(a, b), [])
        self.assertEqual(pc.adjacent_camera_errors(None, b), [])
        b.update(size='近景', motion='pan', angle_key='side')
        b['photography']['relation'] = 'cut'
        self.assertEqual(pc.adjacent_camera_errors(a, b), [])


if __name__ == '__main__': unittest.main()
