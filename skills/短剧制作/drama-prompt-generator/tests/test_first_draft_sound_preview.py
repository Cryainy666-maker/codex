"""Synthetic preview controls; exposing instructions is not semantic acceptance."""
import copy
from pathlib import Path
import unittest

from test_first_draft import inputs, d, pw


class SoundPreviewTests(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]
        self.units = {u['id']: u for u in self.b['story_units']}
        self.items, problems = d.planning_items(self.r)
        self.assertFalse(problems)

    def prepare(self, *, units=True):
        return d.prepare_shot(self.raw, self.scene['initial_state'], self.n, self.items,
            self.scene, units=self.units if units else None, project=self.p)

    def test_actual_scene_sound_and_shot_sfx_are_visible_without_rewriting(self):
        self.scene['soundscape'] = '笔尖轻划纸面；远处空调低鸣。'
        self.raw['sfx'] = '笔尖停住，划纸声消失'
        before = copy.deepcopy((self.raw, self.scene['initial_state'], self.scene))
        view = self.prepare()
        self.assertIn('sound_context', view)
        self.assertEqual(view['sound_context']['soundscape'], self.scene['soundscape'])
        self.assertEqual(view['sound_context']['sfx'], self.raw['sfx'])
        self.assertEqual((self.raw, self.scene['initial_state'], self.scene), before)
        self.assertNotIn('content_verified', view)

    def test_vo_exposes_final_literal_guard_even_when_picture_needs_author_repair(self):
        self.units['u1']['type'] = 'vo'
        self.raw['picture'] = 'Image1004张开嘴准备说话，没有说出词。'
        performance = '压住慌张，声音压低，句间紧接'
        self.raw['speech'][0]['performance'] = performance
        view = self.prepare()
        writing = view['sound_context']['writing']
        self.assertIn('已确认主角的当时感受、画面新信息与前句', writing)
        self.assertIn('按实际声主写performance的情绪和读法', writing)
        self.assertIn('外部旁白保留原speaker/Audio/人称', writing)
        self.assertIn('只有音量、语速或气口时补清情绪', writing)
        self.assertEqual(view['speech'][0]['performance'], performance)
        self.assertEqual(view['sound_context']['narration_mouth_instruction'], pw.narration_mouth(self.p))
        self.assertNotIn('不张嘴', view['sound_context']['narration_mouth_instruction'])
        self.assertIn('不按本镜旁白或内心声对口型', view['sound_context']['narration_mouth_instruction'])
        self.assertIn('张开嘴', view['picture'])
        self.assertEqual(view['visibility']['mouth_visible_ids'], ['a'])
        self.assertEqual(view['source_speech'][0]['source_unit']['type'], 'vo')
        self.assertNotIn('compatible', view['sound_context'])

    def test_four_known_sound_modes_do_not_become_live_speech_or_new_mouth_rules(self):
        for mode in ('vo', 'os', 'dialogue', 'offscreen'):
            with self.subTest(mode=mode):
                self.units['u1']['type'] = mode
                view = self.prepare()
                self.assertEqual(view['sound_context']['source_modes'], [mode])
                self.assertEqual(view['sound_context']['narration_mouth_instruction'],
                                 pw.narration_mouth(self.p) if mode in ('vo', 'os') else None)
                self.assertEqual(view['speech'], self.raw['speech'])

    def test_silent_natural_action_has_no_narration_guard(self):
        self.raw.update(speech=[], picture='Image1004自然打了一个哈欠。')
        view = self.prepare()
        self.assertEqual(view['sound_context']['source_modes'], [])
        self.assertIsNone(view['sound_context']['narration_mouth_instruction'])
        self.assertIn('哈欠', view['picture'])

    def test_partial_or_offscreen_mouth_keeps_current_visibility_and_vo_guard(self):
        self.units['u1']['type'] = 'vo'
        self.raw['visibility'].update(partial_ids=['a'], mouth_visible_ids=[])
        self.raw['photography']['composition'] = ['Image1004左手和门把，头脸画外']
        view = self.prepare()
        self.assertEqual(view['sound_context']['narration_mouth_instruction'], pw.narration_mouth(self.p))
        self.assertEqual(view['visibility']['mouth_visible_ids'], [])
        self.assertEqual(view['visibility']['partial_ids'], ['a'])

    def test_refresh_uses_current_scene_and_raw_not_prior_preview(self):
        before = self.prepare()
        self.scene['soundscape'] = ''
        self.raw['sfx'] = '无'
        after = self.prepare()
        self.assertNotEqual(before['sound_context']['soundscape'], after['sound_context']['soundscape'])
        self.assertEqual(after['sound_context']['soundscape'], '')
        self.assertEqual(after['sound_context']['sfx'], '无')

    def test_unknown_or_legacy_missing_source_stays_unknown(self):
        self.units.pop('u1')
        unknown = self.prepare()
        self.assertEqual(unknown['sound_context']['source_modes'], [None])
        self.assertIsNone(unknown['sound_context']['narration_mouth_instruction'])
        legacy = self.prepare(units=False)
        self.assertIsNone(legacy['sound_context']['source_modes'])
        self.assertIsNone(legacy['sound_context']['narration_mouth_instruction'])

    def test_renamed_english_project_keeps_current_soundscape_and_source_mode(self):
        self.p.update(project_id='synthetic-new-english-play', production_language='en')
        from synthetic_intake import rebind_changed
        rebind_changed(self.p, Path(self.p['_path']).parent)
        self.p['config']['language'] = 'American English'
        self.n['a'].update(name='Claire', name_en='Claire')
        self.units['u1'].update(type='os', text='I can wait.')
        self.raw['speech'][0]['end'] = len(self.units['u1']['text'])
        self.scene['soundscape'] = 'Only distant traffic; the tap has stopped.'
        view = self.prepare()
        self.assertEqual(view['sound_context']['soundscape'], self.scene['soundscape'])
        self.assertEqual(view['sound_context']['source_modes'], ['os'])
        self.assertEqual(view['sound_context']['narration_mouth_instruction'], pw.narration_mouth(self.p))
        self.assertEqual(view['source_speech'][0]['fragment'], 'I can wait.')


if __name__ == '__main__':
    unittest.main()
