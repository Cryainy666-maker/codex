"""Real inputs remain authoritative; contextual cues never certify semantics."""
import copy
import unittest
from unittest.mock import patch

from test_first_draft import inputs, d
import test_generation_window as window_fixture


class PreviousCameraPreview(unittest.TestCase):
    def setUp(self):
        self.fixture = window_fixture.PrepareWindowTests()
        self.fixture.setUp()

    def test_two_shots_show_the_actual_prior_camera_without_mutating_it(self):
        before = self.fixture.objects()
        pending = self.fixture.prepare()
        first, second = pending['views']
        self.assertIsNone(first['previous_camera'])
        self.assertEqual(second['previous_camera'], first['camera_context'])
        second['previous_camera']['motion'] = 'edited in preview'
        self.assertNotEqual(second['previous_camera'], first['camera_context'])
        self.assertEqual(self.fixture.objects(), before)

    def test_prior_camera_is_preserved_across_windows(self):
        fixture = self.fixture
        raws = fixture.raws
        fixture.raws = raws[:1]
        pending = fixture.prepare()
        fixture.accept_for_fixture(pending)
        expected = copy.deepcopy(pending['next']['previous_camera'])
        fixture.raws = raws[1:]
        following = fixture.prepare()
        self.assertEqual(following['views'][0]['previous_camera'], expected)

    def test_legacy_missing_argument_does_not_fake_an_opening(self):
        f = self.fixture
        items, problems = d.planning_items(f.r)
        self.assertEqual(problems, [])
        units = {u['id']: u for u in f.b['story_units']}
        legacy = d.prepare_shot(f.raws[0], f.current, f.n, items, f.scene, units=units, project=f.p)
        explicit = d.prepare_shot(f.raws[0], f.current, f.n, items, f.scene, units=units,
                                  project=f.p, previous_camera=None)
        self.assertNotIn('previous_camera', legacy)
        self.assertIsNone(explicit['previous_camera'])
        self.assertEqual(d.WINDOW_VIEW_CONTRACT, 'scene-source-guardrails/60')

    def test_older_preview_contract_cannot_reuse_current_window(self):
        current = self.fixture.subject()
        for version in ('scene-source-guardrails/16','scene-source-guardrails/42','scene-source-guardrails/43','scene-source-guardrails/44','scene-source-guardrails/46','scene-source-guardrails/47','scene-source-guardrails/49','scene-source-guardrails/50','scene-source-guardrails/51','scene-source-guardrails/52','scene-source-guardrails/57'):
            with self.subTest(version=version), patch.object(d, 'WINDOW_VIEW_CONTRACT', version):
                older = self.fixture.subject()
            self.assertNotEqual(current, older)


class ContextualSoundAndProps(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = copy.deepcopy(self.scene['events'][0]['shots'][0])
        self.current = copy.deepcopy(self.scene['initial_state'])

    def prepare(self):
        items, problems = d.planning_items(self.r)
        self.assertEqual(problems, [])
        return d.prepare_shot(self.raw, self.current, self.n, items, self.scene,
                              units={u['id']: u for u in self.b['story_units']}, project=self.p)

    def test_explicit_human_laughter_in_sfx_is_a_nonblocking_cue(self):
        self.raw.update(sfx='孩子、母亲与父亲短促自然笑声，无词句。', speech=[],
                        picture='Image1004自然笑起来。')
        before = copy.deepcopy((self.raw, self.current))
        view = self.prepare()
        self.assertEqual(view['sound_context']['sfx'], self.raw['sfx'])
        self.assertIn('本项不判定错误', view['sound_context']['nonverbal_voice_attention'])
        self.assertEqual((self.raw, self.current), before)
        self.assertNotIn('error', view['sound_context'])

    def test_legal_recording_animal_and_negative_sound_get_only_a_neutral_check(self):
        # These may need no edit; the cue never decides ownership or classifies an error.
        examples = ['人物没有笑声。', '孩子听见电视里传来的笑声。',
                    '猫妈妈发出低沉笑声。', '孩子的笑声没有响起。',
                    '孩子看着电视笑出声。', '孩子没有说话却笑出声。']
        for value in examples:
            with self.subTest(sfx=value):
                self.raw['sfx'] = value
                before = copy.deepcopy((self.raw, self.current))
                view = self.prepare()
                cue = view['sound_context']['nonverbal_voice_attention']
                self.assertIn('本项不判定错误', cue)
                self.assertIn('播放、动物等按真实来源保留', cue)
                self.assertEqual(view['sound_context']['sfx'], value)
                self.assertEqual((self.raw, self.current), before)
                self.assertNotIn('error', view['sound_context'])

    def test_soundless_smile_physical_noise_and_protected_source_do_not_trigger(self):
        examples = ['窗外鸟鸣，孩子保持微笑。', '无',
                    '牌匾原文：“孩子的笑声”', '纸页摩擦，鞋底轻响。']
        for value in examples:
            with self.subTest(sfx=value):
                self.raw['sfx'] = value
                self.assertNotIn('nonverbal_voice_attention', self.prepare()['sound_context'])

    def test_authored_constraints_and_purpose_are_exposed_with_their_export_role(self):
        self.scene['constraints'] = '床边有原稿纸页，光从窗外照进。'
        self.raw['purpose'] = '从桌边切至原稿纸页的手部特写'
        view = self.prepare()
        self.assertEqual(view['purpose'], self.raw['purpose'])
        self.assertIn('原稿纸页', view['constraints'])
        self.assertIn('purpose默认会进入延续及切镜理由', view['scene_context']['export_role'])
        self.assertIn('不凭关键词判错', view['scene_context']['export_role'])

    def test_name_with_explicit_laugh_is_a_cue_and_speech_budget_is_not_a_verdict(self):
        self.raw['sfx'] = 'Ana轻轻笑出声。'
        view = self.prepare()
        self.assertIn('nonverbal_voice_attention', view['sound_context'])
        self.assertIn('不等于说得自然', view['sound_context']['speech_budget_attention'])
        self.assertNotIn('speech_verified', view['sound_context'])

    def two_props(self):
        box = dict(self.r['items'][-1], id='box', code='Prop3009', name='纸箱', entity_id='box')
        self.r['items'].append(box)
        self.current.update(phone={'space': '桌面', 'state': '屏幕暗着'},
                            box={'space': '门边', 'state': '空纸箱，箱口敞开'})
        self.raw.update(resource_ids=['actor', 'phone', 'box'],
                        picture='Image1004把Prop3008放进Prop3009。',
                        changes={'phone': {'space': '箱内'}})

    def test_two_shot_props_expose_an_unchanged_box_state_without_changing_it(self):
        self.two_props()
        before = copy.deepcopy((self.raw, self.current))
        view = self.prepare()
        difference = next(row for row in view['known_state_text_differences'] if row['entity_id'] == 'phone')
        box = next(row for row in difference['retained_facts_to_recheck'] if row['entity_id'] == 'box')
        self.assertEqual((box['field'], box['value'], box['reference']),
                         ('state', '空纸箱，箱口敞开', 'same_picture_prop'))
        self.assertIn('不自动判错', difference['attention'])
        self.assertEqual((self.raw, self.current), before)

    def test_unreferenced_or_updated_other_prop_is_not_listed_as_retained(self):
        self.two_props()
        self.raw['picture'] = 'Image1004拿起Prop3008。'
        self.current['a']['hands'] = '右手扶住Prop3009，左手拿手机'
        difference = self.prepare()['known_state_text_differences'][0]
        self.assertFalse(any(row['reference'] == 'same_picture_prop' for row in difference['retained_facts_to_recheck']))
        self.raw['picture'] = 'Image1004把Prop3008放进Prop3009。'
        self.raw['changes']['box'] = {'state': '纸箱里已有手机'}
        difference = next(row for row in self.prepare()['known_state_text_differences'] if row['entity_id'] == 'phone')
        self.assertFalse(any(row['reference'] == 'same_picture_prop' for row in difference['retained_facts_to_recheck']))

    def test_resource_id_distinct_from_its_entity_still_shows_current_other_prop(self):
        self.two_props()
        self.r['items'][-2]['id'] = 'phone-image'
        self.n['phone'] = {'name': '手机'}
        self.raw['resource_ids'] = ['actor', 'phone-image', 'box']
        difference = next(row for row in self.prepare()['known_state_text_differences'] if row['entity_id'] == 'phone')
        self.assertTrue(any(row['entity_id'] == 'box' and row['reference'] == 'same_picture_prop'
                            for row in difference['retained_facts_to_recheck']))

    def test_same_prop_pair_is_not_repeated_for_multiple_changed_fields(self):
        self.two_props()
        self.raw['changes']['phone']['state'] = '屏幕亮起'
        views = self.prepare()['known_state_text_differences']
        matches = [row for difference in views for row in difference['retained_facts_to_recheck']
                   if row['reference'] == 'same_picture_prop' and row['entity_id'] == 'box']
        self.assertEqual(len(matches), 1)

    def test_actor_movement_preserves_nonerror_retained_gaze_attention(self):
        self.current['a']['gaze'] = '看向桌另一侧的Beto'
        self.raw['changes'] = {'a': {'space': '绕到Beto面前'}}
        self.raw['picture'] = 'Image1004绕到Beto面前，手仍扶门。'
        view = self.prepare()
        difference = view['known_state_text_differences'][0]
        self.assertEqual(view['state_facts']['end']['a']['gaze'], self.current['a']['gaze'])
        self.assertIn('不自动判错', difference['attention'])


if __name__ == '__main__':
    unittest.main()
