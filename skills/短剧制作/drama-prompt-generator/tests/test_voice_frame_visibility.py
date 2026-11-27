"""Explicit framing conflicts are text errors, never listening evidence."""
import copy
import unittest

from test_voice_video import sample
from test_workflow import w
import voice_video


from workflow_contract import _voice_prompt as render_fixture_voice

class VoiceFrameVisibility(unittest.TestCase):
    def setUp(self):
        self.project, self.names, self.route, self.resources, self.batch = sample()
        self.route['modes'].append('offscreen')
        self.variant = self.route['design']['video']['variants'][0]
        self.variant['mode'] = 'offscreen'
        for shot in self.variant['shots']:
            shot['mouth_visible'] = False
            shot['photography']['composition'] = ['imageA肩背局部，嘴部在画外']

    def codes(self):
        return {row[0] for row in voice_video.findings(
            self.route, self.project, self.resources, self.names)}

    def test_actual_full_face_wording_rejected_by_check_and_emitter(self):
        self.variant['shots'][0]['photography']['composition'] = [
            'imageA面部和肩部完整可见，背景干净']
        self.assertIn('VOICE_VIDEO_MOUTH_FRAME_CONFLICT', self.codes())
        errors = []
        w.validate_voices(self.resources, self.batch, self.names, 'draft',
            lambda *row: errors.append(row), lambda *row: None, project=self.project)
        self.assertIn('VOICE_VIDEO_MOUTH_FRAME_CONFLICT', {row[0] for row in errors})
        with self.assertRaisesRegex(ValueError, 'VOICE_VIDEO_MOUTH_FRAME_CONFLICT'):
            render_fixture_voice(self.route, self.project, self.resources, self.names)

    def test_explicit_mouth_and_entire_face_claims(self):
        for value in ['imageA口部清晰可见', 'imageA嘴唇入画', 'imageA完整面部可见',
                      'imageA正脸全部入画', 'imageA entire face is clearly visible',
                      'imageA mouth is visible', 'imageA lips are in frame']:
            with self.subTest(value=value):
                self.variant['shots'][0]['photography']['composition'] = [value]
                self.assertIn('VOICE_VIDEO_MOUTH_FRAME_CONFLICT', self.codes())

    def test_authored_picture_cannot_undo_crop_with_a_false_flag(self):
        self.variant['shots'][0]['picture'] = 'imageA抬头，口部清晰可见'
        self.assertIn('VOICE_VIDEO_MOUTH_FRAME_CONFLICT', self.codes())

    def test_dialogue_false_flag_uses_same_geometry_boundary(self):
        self.variant['mode'] = 'dialogue'
        self.variant['shots'][0]['photography']['composition'] = ['imageA面部完整可见']
        self.assertIn('VOICE_VIDEO_MOUTH_FRAME_CONFLICT', self.codes())
        for shot in self.variant['shots']:
            shot['mouth_visible'] = True
        self.assertNotIn('VOICE_VIDEO_MOUTH_FRAME_CONFLICT', self.codes())

    def test_vo_os_can_show_the_whole_closed_face(self):
        for mode in ['vo', 'os']:
            with self.subTest(mode=mode):
                self.route['modes'] = [mode]
                self.variant['mode'] = mode
                self.variant['shots'][0]['photography']['composition'] = ['imageA面部和肩部完整可见']
                self.assertEqual(self.codes(), set())
                text = render_fixture_voice(self.route, self.project, self.resources, self.names)
                self.assertIn('不张嘴、不对口型', text)

    def test_partial_face_hands_back_and_negated_claims_are_legal(self):
        for value in ['imageA双手局部入画，口部在画外',
                      'imageA眼眉局部可见，鼻梁以下在画外',
                      'imageA肩背入画，嘴部不入画',
                      '不要求imageA面部和肩部完整可见，只取眉眼',
                      '无需让imageA面部完整可见',
                      '不是imageA整个面部可见，而是仅见眉眼',
                      "Do not show imageA's entire face visible; only the eyes are framed",
                      '墙上文字写着“imageA面部和肩部完整可见”；只取眉眼']:
            with self.subTest(value=value):
                self.variant['shots'][0]['photography']['composition'] = [value]
                self.assertNotIn('VOICE_VIDEO_MOUTH_FRAME_CONFLICT', self.codes())

    def test_bare_quotation_does_not_create_a_source_literal_exemption(self):
        self.variant['shots'][0]['photography']['composition'] = [
            '“imageA面部和肩部完整可见”为原字；只取眉眼']
        self.assertIn('VOICE_VIDEO_MOUTH_FRAME_CONFLICT', self.codes())

    def test_independent_negative_crop_instructions_remain_legal(self):
        for value in ['不应出现imageA口部可见的构图，仅取眉眼',
                      '不让imageA嘴部可见，仅取肩背',
                      '避免imageA嘴部可见，只取手部',
                      'Do not keep the mouth visible; frame the hands only.',
                      'No full face visible; only the eyes are in frame.',
                      'Keep the mouth outside frame, without lips visible.',
                      '全脸可见不是本镜要求，口部必须保持画外']:
            with self.subTest(value=value):
                self.variant['shots'][0]['photography']['composition'] = [value]
                self.assertNotIn('VOICE_VIDEO_MOUTH_FRAME_CONFLICT', self.codes())
                render_fixture_voice(self.route, self.project, self.resources, self.names)

    def test_explicit_common_mouth_insertions_are_still_conflicts(self):
        for value in ['imageA嘴巴清楚入画', 'imageA的嘴部在画面内清晰可见']:
            with self.subTest(value=value):
                self.variant['shots'][0]['photography']['composition'] = [value]
                self.assertIn('VOICE_VIDEO_MOUTH_FRAME_CONFLICT', self.codes())

    def test_negative_claim_does_not_exempt_a_later_positive_claim(self):
        for value in ['不让imageA全脸可见，但imageA嘴部可见',
                      '不要imageA全脸可见但imageA嘴巴清楚入画',
                      "No full face visible, but imageA's mouth is visible.",
                      '全脸可见不是本镜要求，但嘴部可见',
                      '不要求笑容，但imageA面部完整可见']:
            with self.subTest(value=value):
                self.variant['shots'][0]['photography']['composition'] = [value]
                self.assertIn('VOICE_VIDEO_MOUTH_FRAME_CONFLICT', self.codes())

    def test_positive_claim_is_not_hidden_by_another_clause(self):
        self.variant['shots'][0]['photography']['composition'] = [
            'imageA口部在画外；imageA面部和肩部完整可见']
        self.assertIn('VOICE_VIDEO_MOUTH_FRAME_CONFLICT', self.codes())

    def test_flag_true_still_uses_existing_error(self):
        self.variant['shots'][0]['mouth_visible'] = True
        self.assertIn('VOICE_VIDEO_MOUTH_VISIBILITY', self.codes())

    def test_no_mutation_or_sample_requirement_from_missing_audio(self):
        before = copy.deepcopy((self.project, self.names, self.route, self.resources, self.batch))
        self.assertEqual(self.codes(), set())
        render_fixture_voice(self.route, self.project, self.resources, self.names)
        self.assertEqual(before, (self.project, self.names, self.route, self.resources, self.batch))
        self.assertIsNone(self.route['resource_id'])
        self.assertEqual(self.route['state'], 'pending')


if __name__ == '__main__':
    unittest.main()
