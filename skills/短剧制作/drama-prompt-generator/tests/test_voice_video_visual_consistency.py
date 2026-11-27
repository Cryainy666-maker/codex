"""Finite review hints and retained props, not automatic visual acceptance."""
import copy
import unittest

from test_first_draft import inputs
from test_voice_video import current_design, sample
import first_draft
import voice_video


class VoiceVideoVisualConsistency(unittest.TestCase):
    def setUp(self):
        self.project, self.names, self.route, self.resources, self.batch = sample()
        self.variant = self.route['design']['video']['variants'][0]
        self.shot = self.variant['shots'][0]

    def findings(self):
        return voice_video.findings(self.route, self.project, self.resources, self.names)

    def test_variant_props_compile_and_legacy_remains_unchanged(self):
        self.assertIn('道具：无', voice_video.render(self.route, self.project, self.resources, self.names))
        self.variant['props'] = 'imageA左手所持黑色手杖'
        text = voice_video.render(self.route, self.project, self.resources, self.names)
        self.assertIn('道具：imageA左手所持黑色手杖', text)
        self.assertNotIn('道具：无', text)
        for value in ('', None, {'wrong': 'type'}, 'imageA道具待补'):
            self.variant['props'] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                voice_video.render(self.route, self.project, self.resources, self.names)

    def test_props_reject_foreign_character_or_unbound_code(self):
        self.names['b'] = {'name': 'Tom'}
        for value in ('Tom拿着手杖', 'Image9999的手杖'):
            self.variant['props'] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                voice_video.render(self.route, self.project, self.resources, self.names)

    def test_props_motion_is_a_review_hint_while_held_state_is_legal(self):
        self.variant['props'] = 'imageA抬起手杖击打地面'
        warnings = self.findings()
        self.assertTrue(any(c == 'VOICE_VIDEO_PROPS_ACTION_REVIEW' and loc.endswith('.props') for c,loc,_ in warnings))
        self.assertIn('道具：imageA抬起手杖击打地面', voice_video.render(self.route, self.project, self.resources, self.names))
        self.variant['props'] = 'imageA左手扶持的手杖'
        self.assertNotIn('VOICE_VIDEO_PROPS_ACTION_REVIEW', {r[0] for r in self.findings()})

    def test_standing_hand_knee_and_self_source_are_warnings_with_location(self):
        self.shot['space'] = 'imageA在素色墙前自然站立。'
        self.shot['picture'] = 'imageA自然抬眼，闭唇保持，右手轻落膝面。'
        warnings = self.findings()
        self.assertTrue(any(c == 'VOICE_VIDEO_KNEE_POSTURE_REVIEW' and '.shots.0' in loc for c,loc,_ in warnings))
        self.assertIn('右手轻落膝面', voice_video.render(self.route, self.project, self.resources, self.names))
        self.route['modes'].append('offscreen')
        self.variant['mode'] = 'offscreen'
        self.shot['picture'] = 'imageA保持肩背朝向摄影机，轻轻转向声源但口部始终在画外。'
        warnings = self.findings()
        self.assertTrue(any(c == 'VOICE_VIDEO_SOUND_SOURCE_REVIEW' and '.shots.0' in loc for c,loc,_ in warnings))

    def test_bent_standing_seated_and_explicit_other_source_are_not_misreported(self):
        self.shot['space'] = 'imageA自然站立'
        self.shot['picture'] = 'imageA弯腰俯身，右手轻落膝面。'
        self.assertNotIn('VOICE_VIDEO_KNEE_POSTURE_REVIEW', {r[0] for r in self.findings()})
        self.shot['picture'] = 'imageA没有弯腰，右手轻落膝面。'
        self.assertIn('VOICE_VIDEO_KNEE_POSTURE_REVIEW', {r[0] for r in self.findings()})
        self.shot['picture'] = 'imageA不弯腰但屈膝，右手轻落膝面。'
        self.assertNotIn('VOICE_VIDEO_KNEE_POSTURE_REVIEW', {r[0] for r in self.findings()})
        self.shot['space'] = 'imageA坐在椅上'
        self.shot['picture'] = 'imageA右手轻落膝面。'
        self.assertNotIn('VOICE_VIDEO_KNEE_POSTURE_REVIEW', {r[0] for r in self.findings()})
        self.shot['picture'] = 'imageA转向声源。'
        self.shot['sfx'] = '门铃响起'
        self.assertNotIn('VOICE_VIDEO_SOUND_SOURCE_REVIEW', {r[0] for r in self.findings()})
        self.shot['sfx'] = '无门铃'
        self.assertIn('VOICE_VIDEO_SOUND_SOURCE_REVIEW', {r[0] for r in self.findings()})
        self.shot['sfx'] = '没有听到门铃声，门铃也没有响'
        self.assertIn('VOICE_VIDEO_SOUND_SOURCE_REVIEW', {r[0] for r in self.findings()})
        self.shot['sfx'] = '无门铃；敲门声响起'
        self.assertNotIn('VOICE_VIDEO_SOUND_SOURCE_REVIEW', {r[0] for r in self.findings()})

    def test_context_exposes_existing_video_and_actual_render_for_review(self):
        self.route['design'] = current_design(self.route['design'])
        p, r, b, n, _ = inputs()
        p['config'].update(self.project['config'])
        p['production_language'] = self.project['production_language']
        n['a'] = copy.deepcopy(self.names['a'])
        r['voice_routes'] = [copy.deepcopy(self.route)]
        view = first_draft.context(p, r, b, n)
        previews = view['intake']['voice_video_previews']
        self.assertEqual(previews[0]['route_id'], self.route['id'])
        self.assertEqual(previews[0]['variants'][0]['prompt'],
                         voice_video.render(self.route, p, r, n, variant=0))
        self.assertFalse(previews[0]['quality_verified_by_tool'])


if __name__ == '__main__':
    unittest.main()
