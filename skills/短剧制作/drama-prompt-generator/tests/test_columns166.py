"""Synthetic column contract regressions; no real image, voice or video acceptance."""
import copy
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import column_contract as c


class Columns166Tests(unittest.TestCase):
    def setUp(self):
        self.project = {'workflow_contract_version': '1.6.6-a'}
        self.resources = {'items': [
            {'id': 'hall', 'kind': 'scene', 'selection': 'adopted', 'code': 'Scene2001',
             'file': {'path': 'SYNTHETIC.png', 'sha256': '1' * 64},
             'anchors': [{'text': 'closed door', 'basis': 'Synthetic declared source'}]},
            {'id': 'album', 'kind': 'prop', 'selection': 'adopted', 'code': 'Prop3077',
             'file': {'path': 'SYNTHETIC-photo.png', 'sha256': '2' * 64},
             'embedded_environment': {'kind': 'photo', 'basis': 'Synthetic source declares family photograph'}},
            {'id': 'paper', 'kind': 'prop', 'selection': 'adopted', 'code': 'Prop3001',
             'file': {'path': 'SYNTHETIC-paper.png', 'sha256': '3' * 64}}]}
        self.shot = {'size': '中近景', 'motion': 'fixed', 'camera': '旧摄影原文',
                     'angle_key': 'left', 'framing': '旧画面包含甲抬起手的动作',
                     'visible_ids': ['person'], 'visibility': {'partial_ids': [], 'offscreen_ids': []},
                     'resource_ids': ['hall', 'paper'], 'space': 'Image1001坐在桌边，面向门。',
                     'picture': 'Image1001右手持Prop3001，目光停在纸面。',
                     'continuity': {'end_state': 'Image1001仍坐在桌边，右手持纸。'},
                     'environment': {'kind': 'scene', 'resource_id': 'hall', 'basis': 'Synthetic adopted scene'},
                     'photography': {'unit_id': 'u1', 'relation': 'opening', 'viewpoint_key': 'left',
                                     'subject_ids': ['person'], 'path_id': 'fixed-left', 'body': 'fixed',
                                     'optics': 'none', 'time_mode': 'normal', 'reason': 'Synthetic design',
                                     'camera_pos': '桌边左侧', 'camera_angle': '平视', 'camera_height_m': 1.5,
                                     'camera_distance_m': 2.2, 'lens_mm': 50, 'aperture': 2.8,
                                     'dof': '中浅景深', 'composition': ['过肩构图', 'Image1001肩部作前景']}}
        self.batch = {'segments': [{'id': 'EP01_A', 'shots': [self.shot]}]}
        self.sign()

    def items(self):
        return {r['id']: r for r in self.resources['items']}

    def sign(self):
        self.shot['photography']['design_review'] = {
            'status': 'reviewed', 'reviewer': 'SYNTHETIC test reviewer',
            'reason': 'Synthetic contract record only, not actual visual judgment',
            'subject_sha256': c.design_subject(self.shot, self.items())}

    def codes(self):
        return {r['code'] for r in c.findings(self.project, self.resources, self.batch)}

    def test_complete_explicit_design(self):
        self.assertEqual(self.codes(), set())
        self.assertEqual(c.scene_text(self.shot, self.items()), 'Scene2001')

    def test_only_supported_contracts_enabled(self):
        self.assertTrue(c.enabled({'workflow_contract_version':'1.6.7-a'}))
        self.shot['photography'] = None
        self.shot['environment'] = None
        for version in (None, '1.5.1-a', '1.6.5-a', '1.6.6', '1.6.8-a'):
            with self.subTest(version=version):
                p = {'workflow_contract_version': version}
                self.assertFalse(c.enabled(p))
                self.assertEqual(c.findings(p, self.resources, self.batch), [])

    def test_focus_endpoint_cannot_smuggle_speed_fps_or_seconds(self):
        self.shot['motion']='rack_focus'
        self.shot['photography'].update(body='fixed',optics='rack_focus',focus_from='Image1001面部',focus_to='Prop3001签名')
        for field in ('focus_from','focus_to'):
            for bad in ('24fps面部','慢速移焦','3秒至纸页'):
                with self.subTest(field=field,value=bad):
                    old=self.shot['photography'][field];self.shot['photography'][field]=bad;self.sign()
                    self.assertIn('COLUMN_MOTION_SPEED_OR_DURATION_FORBIDDEN',self.codes())
                    self.shot['photography'][field]=old

    def test_lens_compiles_concrete_adopted_values(self):
        result = c.lens_text(self.shot)
        for text in ('中近景', '桌边左侧', '平视', '1.5m', '2.2m', '50mm', 'f/2.8', '中浅景深', 'Image1001肩部作前景'):
            self.assertIn(text, result)

    def test_old_framing_is_preserved_as_input_not_blindly_rendered(self):
        self.assertNotIn('甲抬起手', c.lens_text(self.shot))
        plan = c.propose(self.project, self.resources, self.batch)
        self.assertEqual(plan['entries'][0]['provenance']['old_framing'], self.shot['framing'])

    def test_composition_code_and_combination_are_legal(self):
        self.shot['photography']['composition'] = ['Image1001肩部前景', 'imageA面部清晰', '三分构图']
        self.sign()
        self.assertEqual(self.codes(), set())
        self.assertIn('imageA面部清晰', c.lens_text(self.shot))

    def test_no_forced_composition_enum(self):
        self.shot['photography']['composition'] = '双层门框中的偏心构图'
        self.sign()
        self.assertEqual(self.codes(), set())

    def test_duplicate_composition_rejected(self):
        self.shot['photography']['composition'] = ['过肩', ' 过肩 ']
        self.sign()
        self.assertIn('COLUMN_COMPOSITION_DUPLICATE', self.codes())

    def test_bad_composition_list_rejected(self):
        for value in ([], [''], ['过肩', False], 4, None):
            with self.subTest(value=value):
                self.shot['photography']['composition'] = value
                self.sign()
                self.assertIn('COLUMN_COMPOSITION_INVALID', self.codes())

    def test_missing_physical_fields_rejected(self):
        for field in c.REQUIRED_FIELDS:
            with self.subTest(field=field):
                saved = self.shot['photography'].pop(field)
                self.sign()
                self.assertIn('COLUMN_CAMERA_FIELDS_REQUIRED', self.codes())
                self.shot['photography'][field] = saved

    def test_unknown_photography_fields_are_not_silently_ignored(self):
        self.shot['photography']['lens_mm_typo'] = 85
        self.sign()
        self.assertIn('COLUMN_PHOTOGRAPHY_UNKNOWN_FIELD', self.codes())

    def test_numeric_values_reject_nan_infinity_booleans_and_nonpositive(self):
        for field in c.NUMERIC_FIELDS:
            for value in (math.nan, math.inf, -math.inf, True, False, 0, -1, '50', None):
                with self.subTest(field=field, value=value):
                    saved = self.shot['photography'][field]
                    self.shot['photography'][field] = value
                    self.sign()
                    self.assertIn('COLUMN_CAMERA_NUMBER_INVALID', self.codes())
                    self.shot['photography'][field] = saved

    def test_valid_parameters_not_forced_to_lookup_table(self):
        self.shot['photography'].update(lens_mm=58, aperture=3.2, camera_distance_m=1.73)
        self.sign()
        self.assertEqual(self.codes(), set())

    def test_pending_candidate_cannot_pass(self):
        self.shot['photography']['design_review']['status'] = 'pending'
        self.assertIn('COLUMN_DESIGN_REVIEW_REQUIRED_OR_STALE', self.codes())

    def test_missing_reviewer_or_reason_cannot_pass(self):
        for field in ('reviewer', 'reason'):
            with self.subTest(field=field):
                self.sign()
                self.shot['photography']['design_review'][field] = ''
                self.assertIn('COLUMN_DESIGN_REVIEW_REQUIRED_OR_STALE', self.codes())

    def test_review_not_part_of_own_subject(self):
        subject = c.design_subject(self.shot, self.items())
        self.shot['photography']['design_review']['subject_sha256'] = 'fake'
        self.shot['photography']['design_review']['reason'] += ' changed bookkeeping'
        self.assertEqual(subject, c.design_subject(self.shot, self.items()))

    def test_every_new_physical_change_stales_review(self):
        for field, value in (('camera_pos', '门内右侧'), ('camera_angle', '俯视'),
                             ('camera_height_m', 1.7), ('camera_distance_m', 3.1), ('lens_mm', 85),
                             ('aperture', 4), ('dof', '深景深'), ('composition', '居中构图'),
                             ('camera_note', '局部肩部前景'), ('direction', '向右'),
                             ('optics_direction', 'in'), ('focus_from', '纸'), ('focus_to', '手')):
            with self.subTest(field=field):
                prior = copy.deepcopy(self.shot)
                self.sign()
                self.shot['photography'][field] = value
                self.assertIn('COLUMN_DESIGN_REVIEW_REQUIRED_OR_STALE', self.codes())
                self.shot.clear()
                self.shot.update(prior)

    def test_cross_field_changes_stale_review(self):
        for field, value in (('space', 'Image1001已在门外'), ('picture', 'Image1001右手空着'),
                             ('continuity', {'end_state': '已离开'}), ('visible_ids', []),
                             ('size', '特写'), ('visibility', {'offscreen_ids': ['person']})):
            with self.subTest(field=field):
                old = copy.deepcopy(self.shot[field])
                self.sign()
                self.shot[field] = value
                self.assertIn('COLUMN_DESIGN_REVIEW_REQUIRED_OR_STALE', self.codes())
                self.shot[field] = old

    def test_resource_file_state_and_anchors_changes_stale_review(self):
        row = self.resources['items'][0]
        for field, value in (('file', {'path': 'other.png', 'sha256': '4' * 64}),
                             ('selection', 'rejected'), ('anchors', ['a different door']),
                             ('kind', 'prop'), ('code', 'Scene2020')):
            with self.subTest(field=field):
                old = copy.deepcopy(row[field])
                self.sign()
                row[field] = value
                self.assertIn('COLUMN_DESIGN_REVIEW_REQUIRED_OR_STALE', self.codes())
                row[field] = old

    def test_static_pose_listener_and_empty_shot_are_not_lexically_rejected(self):
        for text, ids in (('Image1001起身后已经站稳，面向门。', ['person']),
                          ('Image1001坐着听，身体未移动。', ['person']), ('空走廊，无人物。', [])):
            with self.subTest(text=text):
                self.shot.update(space=text, picture=text, visible_ids=ids)
                self.sign()
                self.assertEqual(self.codes(), set())

    def test_photo_environment_legal_without_extra_scene_asset(self):
        self.shot['resource_ids'] = ['album']
        self.shot['environment'] = {'kind': 'embedded', 'resource_id': 'album', 'label': '照片内场景',
                                    'basis': 'Synthetic source photograph supplies background; pixels not verified'}
        self.sign()
        self.assertEqual(self.codes(), set())
        self.assertEqual(c.scene_text(self.shot, self.items()), 'Prop3077照片内场景')

    def test_screen_environment_legal_with_explicit_source(self):
        self.resources['items'][1]['embedded_environment'] = {'kind': 'screen', 'basis': 'Synthetic source monitor'}
        self.shot['resource_ids'] = ['album']
        self.shot['environment'] = {'kind': 'embedded', 'resource_id': 'album', 'label': '屏幕内场景', 'basis': 'Synthetic footage source'}
        self.sign()
        self.assertEqual(self.codes(), set())
        self.assertEqual(c.scene_text(self.shot, self.items()), 'Prop3077屏幕内场景')

    def test_regular_prop_cannot_pose_as_embedded_environment(self):
        self.shot['environment'] = {'kind': 'embedded', 'resource_id': 'paper', 'label': '照片内场景', 'basis': 'Unsupported claim'}
        self.sign()
        self.assertIn('COLUMN_EMBEDDED_SOURCE_REQUIRED', self.codes())

    def test_embedded_requires_basis_and_matching_type(self):
        self.shot['resource_ids'] = ['album']
        self.shot['environment'] = {'kind': 'embedded', 'resource_id': 'album', 'label': '屏幕内场景', 'basis': 'Claim'}
        self.sign()
        self.assertIn('COLUMN_EMBEDDED_SOURCE_REQUIRED', self.codes())
        self.shot['environment']['label'] = '照片内场景'
        self.resources['items'][1]['embedded_environment']['basis'] = ''
        self.sign()
        self.assertIn('COLUMN_EMBEDDED_SOURCE_REQUIRED', self.codes())

    def test_environment_not_bound_rejected(self):
        self.shot['resource_ids'] = ['paper']
        self.sign()
        self.assertIn('COLUMN_ENVIRONMENT_NOT_BOUND', self.codes())

    def test_malformed_or_duplicate_bindings_return_findings(self):
        for value in ('hall', ['hall', 'hall'], ['hall', {'invalid': 'type'}], [True]):
            with self.subTest(value=value):
                self.shot['resource_ids'] = value
                self.sign()
                self.assertIn('COLUMN_BOUND_RESOURCES_INVALID', self.codes())

    def test_environment_unknown_resource_rejected(self):
        self.shot['environment']['resource_id'] = 'does-not-exist'
        self.sign()
        self.assertIn('COLUMN_ENVIRONMENT_RESOURCE_UNKNOWN', self.codes())

    def test_environment_requires_adopted_resource(self):
        self.resources['items'][0]['selection'] = 'hold'
        self.sign()
        self.assertIn('COLUMN_ENVIRONMENT_NOT_ADOPTED', self.codes())

    def test_environment_requires_explicit_basis(self):
        self.shot['environment']['basis'] = ''
        self.sign()
        self.assertIn('COLUMN_ENVIRONMENT_INVALID', self.codes())

    def test_environment_kind_and_unknown_keys_rejected(self):
        self.shot['environment'].update(kind='scene', resource_id='paper', guessed=True)
        self.sign()
        self.assertIn('COLUMN_ENVIRONMENT_KIND_MISMATCH', self.codes())
        self.assertIn('COLUMN_ENVIRONMENT_UNKNOWN_FIELD', self.codes())

    def test_duplicate_resource_identity_rejected(self):
        self.resources['items'].append(copy.deepcopy(self.resources['items'][0]))
        self.assertIn('COLUMN_RESOURCE_ID_DUPLICATE', self.codes())

    def test_fixed_motion_has_one_term(self):
        self.assertEqual(c.motion_text(self.shot), '固定机位')

    def test_optics_and_time_layers_not_lost(self):
        self.shot['motion'] = 'dolly_in'
        self.shot['photography'].update(body='dolly_in', optics='rack_focus', time_mode='slow_motion',
                                        focus_from='Prop3001纸面', focus_to='Image1001面部')
        self.sign()
        self.assertEqual(self.codes(), set())
        text = c.motion_text(self.shot)
        for token in ('推轨前进', '焦点切换', '慢动作', 'Prop3001纸面至Image1001面部'):
            self.assertIn(token, text)

    def test_zoom_requires_direction_and_renders_actual_optical_operation(self):
        self.shot['motion'] = 'zoom'
        self.shot['photography'].update(optics='zoom')
        self.sign()
        self.assertIn('COLUMN_OPTICS_DIRECTION_REQUIRED', self.codes())
        for direction, text in (('in', '变焦推近'), ('out', '变焦拉远')):
            self.shot['photography']['optics_direction'] = direction
            self.sign()
            self.assertEqual(self.codes(), set())
            self.assertEqual(c.motion_text(self.shot), text)

    def test_unknown_motion_layers_rejected(self):
        for field, unknown in (('motion', 'teleport'), ('body', 'teleport'), ('optics', 'unknown'), ('time_mode', 'random')):
            with self.subTest(field=field):
                target = self.shot if field == 'motion' else self.shot['photography']
                old = target[field]
                target[field] = unknown
                self.sign()
                self.assertIn('COLUMN_MOTION_UNKNOWN', self.codes())
                self.assertIn('待核', c.motion_text(self.shot))
                target[field] = old

    def test_malformed_motion_types_return_findings_instead_of_crashing(self):
        for field in ('motion', 'body', 'optics', 'time_mode'):
            for value in ([], {}, None, True):
                with self.subTest(field=field, value=value):
                    target = self.shot if field == 'motion' else self.shot['photography']
                    old = target[field]
                    target[field] = value
                    self.sign()
                    self.assertIn('COLUMN_MOTION_UNKNOWN', self.codes())
                    target[field] = old

    def test_dolly_zoom_preserves_one_main_operation_and_time_mode(self):
        self.shot['motion'] = 'dolly_zoom'
        self.shot['photography'].update(body='dolly_in', optics='dolly_zoom', time_mode='speed_ramp')
        self.sign()
        self.assertEqual(self.codes(), set())
        self.assertEqual(c.motion_text(self.shot), '滑动变焦：机位向前推轨，同步缩短焦距，主体大小基本保持，背景透视改变（慢变速）')
        self.shot['photography']['body'] = 'dolly_out'
        self.sign()
        self.assertEqual(self.codes(), set())
        self.assertEqual(c.motion_text(self.shot), '滑动变焦：机位向后退轨，同步增大焦距，主体大小基本保持，背景透视改变（慢变速）')
        for body in ('fixed', 'pan'):
            self.shot['photography']['body'] = body
            self.sign()
            self.assertIn('COLUMN_MOTION_LAYER_MISMATCH', self.codes())

    def test_rack_focus_partial_endpoint_rejected(self):
        self.shot['motion'] = 'rack_focus'
        self.shot['photography'].update(optics='rack_focus', focus_from='Prop3001')
        self.sign()
        self.assertIn('COLUMN_FOCUS_ENDPOINTS_REQUIRED', self.codes())

    def test_motion_direction_cannot_smuggle_speed_seconds_or_fps(self):
        self.shot['motion'] = 'pan'
        self.shot['photography']['body'] = 'pan'
        for direction in ('缓慢向右', '向右2秒', '向右60fps'):
            with self.subTest(direction=direction):
                self.shot['photography']['direction'] = direction
                self.sign()
                self.assertIn('COLUMN_MOTION_SPEED_OR_DURATION_FORBIDDEN', self.codes())

    def test_declared_motion_mismatch_rejected(self):
        self.shot['photography']['body'] = 'dolly_in'
        self.sign()
        self.assertIn('COLUMN_MOTION_LAYER_MISMATCH', self.codes())

    def test_direction_dependent_motion_requires_direction(self):
        self.shot['motion'] = 'pan'
        self.shot['photography']['body'] = 'pan'
        self.sign()
        self.assertIn('COLUMN_MOTION_DIRECTION_REQUIRED', self.codes())
        self.shot['photography']['direction'] = '向右至门框'
        self.sign()
        self.assertEqual(self.codes(), set())
        self.assertEqual(c.motion_text(self.shot), '摇镜（向右至门框）')

    def test_propose_does_not_mutate_and_is_not_adoption(self):
        before = copy.deepcopy((self.project, self.resources, self.batch))
        plan = c.propose(self.project, self.resources, self.batch)
        self.assertEqual((self.project, self.resources, self.batch), before)
        entry = plan['entries'][0]
        self.assertFalse(plan['semantic_verified_by_tool'])
        self.assertTrue(entry['requires_human_review'])
        self.assertEqual(entry['before_sha256'], c.shot_subject(self.shot))
        self.shot.update(entry['set'])
        self.assertIn('COLUMN_DESIGN_REVIEW_REQUIRED_OR_STALE', self.codes())

    def test_candidate_values_are_suggestions_not_auto_accepted(self):
        for key in c.REQUIRED_FIELDS:
            self.shot['photography'].pop(key, None)
        entry = c.propose(self.project, self.resources, self.batch)['entries'][0]
        self.assertEqual(entry['set']['photography']['lens_mm'], 50)
        self.assertTrue(any('camera_pos' in gap for gap in entry['gaps']))
        self.shot.update(entry['set'])
        self.assertIn('COLUMN_DESIGN_REVIEW_REQUIRED_OR_STALE', self.codes())
        self.assertIn('COLUMN_CAMERA_FIELDS_REQUIRED', self.codes())

    def test_conflicting_environment_binding_is_a_gap_not_first_match(self):
        self.shot.pop('environment')
        other = copy.deepcopy(self.resources['items'][0])
        other.update(id='yard', code='Scene2002')
        self.resources['items'].append(other)
        self.shot['resource_ids'].append('yard')
        entry = c.propose(self.project, self.resources, self.batch)['entries'][0]
        self.assertNotIn('environment', entry['set'])
        self.assertIn('environment: conflicting_scene_bindings', entry['gaps'])

    def test_unique_environment_candidate_retains_source_provenance(self):
        self.shot.pop('environment')
        entry = c.propose(self.project, self.resources, self.batch)['entries'][0]
        self.assertEqual(entry['set']['environment']['resource_id'], 'hall')
        self.assertEqual(entry['provenance']['environment'], 'unique_existing_shot_binding')
        self.assertEqual(entry['set']['photography']['design_review']['status'], 'pending')

    def test_no_story_specific_names_or_resources_leak_into_new_story(self):
        other = {'workflow_contract_version': '1.6.6-a', 'project_id': 'unrelated-story'}
        empty = {'items': []}
        batch = {'segments': [{'id': 'UNRELATED_B', 'shots': [{'size': '近景', 'photography': {}}]}]}
        text = str(c.propose(other, empty, batch))
        for forbidden in ('Inés', '上校', 'Don归来', 'Prop3077', 'Scene2001'):
            self.assertNotIn(forbidden, text)
        self.assertIn('missing_scene_binding', text)


if __name__ == '__main__':
    unittest.main()
