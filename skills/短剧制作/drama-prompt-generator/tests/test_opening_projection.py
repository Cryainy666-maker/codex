"""Synthetic scope/copy controls, not independent creative or media acceptance."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_first_draft import inputs
from test_source_graphic import graphic_inputs
import first_draft as draft
import prompt_workflow as api


class OpeningProjectionTests(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]

    def prepare(self):
        return draft.prepare_shot(self.raw, self.scene['initial_state'], self.n,
            {item['id']: item for item in self.r['items']}, self.scene,
            units={unit['id']: unit for unit in self.b['story_units']})

    def compose(self):
        self.plan['input_sha256'] = draft.input_subject(self.p, self.r, self.b, self.n)
        return draft.compose(self.p, self.r, self.b, self.n, self.plan)

    def setup_render(self, root):
        (root / 'names.json').write_text(json.dumps(self.n, ensure_ascii=False), encoding='utf-8')
        self.p['_path'] = str(root / 'project.json')
        self.p['sources']['names'] = {'path': 'names.json'}
        self.p['config']['fixed_opening'] = '现代写实；9:16。'
        self.r['voice_routes'][0].update(code='Audio1001', resource_id=None)
        for item in self.r['items']:
            item.update(file=None, selection='candidate', state_id='source', version='synthetic', usage=[])

    def test_offscreen_state_does_not_add_an_unneeded_third_person(self):
        self.n['c'] = {'name': 'Carla'}
        self.scene['initial_state']['b']['hands'] = 'imageA抱着Carla。'
        original = copy.deepcopy(self.scene['initial_state'])
        view = self.prepare()
        self.assertNotIn('Carla', view['visual_preview']['continuation.state'])
        self.assertEqual(view['state_facts']['start'], original)
        with tempfile.TemporaryDirectory() as folder:
            self.setup_render(Path(folder))
            result = self.compose()
            first = result['segments'][0]
            self.assertNotIn('Carla', first['continuation']['state'])
            self.assertEqual(first['shots'][0]['state_facts']['start'], original)
            body = api.render_segment(self.p, self.r, result, first)
            self.assertNotIn('Carla', body)
            self.assertIn('imageA', body)

    def test_real_visible_and_picture_dependencies_still_reject_early(self):
        self.n['c'] = {'name': 'Carla'}
        for field in ('space', 'hands', 'picture'):
            with self.subTest(field=field):
                saved = copy.deepcopy((self.scene['initial_state'], self.raw))
                if field == 'picture':
                    self.raw[field] = 'Carla站在门边。'
                else:
                    self.scene['initial_state']['a'][field] = 'Ana扶着Carla。'
                before = copy.deepcopy((self.scene, self.r, self.n))
                with self.assertRaisesRegex(ValueError, 'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION'):
                    self.prepare()
                self.assertEqual((self.scene, self.r, self.n), before)
                self.scene['initial_state'], restored = saved
                self.raw.clear(); self.raw.update(restored)

    def phone_only(self):
        self.b['story_units'] = self.b['story_units'][1:]
        self.scene['source_ids'] = ['u2']
        self.scene['initial_state'] = {'phone': {'space': 'Prop3008平放桌角。', 'state': 'Prop3008屏幕熄灭。'}}
        self.raw.update(visible_ids=[], visibility={'partial_ids': [], 'offscreen_ids': [], 'mouth_visible_ids': []},
            transition='开篇：桌角的Prop3008屏幕尚未亮起。',
            resource_ids=['phone'], context_resource_ids=[], picture='Prop3008屏幕亮起。', speech=[],
            changes={'phone': {'state': 'Prop3008屏幕亮起。'}}, action_ids=['u2'], action_phases=[],
            empty_purpose='prop', duration=1.4, action_seconds=0.4)
        self.raw['photography']['composition'] = ['仅Prop3008与桌角，无人入画']
        self.scene['events'] = [{'unit_ids': ['u2'], 'shots': [self.raw]}]

    def test_nonperson_opening_keeps_the_only_explicit_prop_state(self):
        self.phone_only()
        view = self.prepare()
        self.assertNotIn('屏幕熄灭', view['space'])
        self.assertIn('屏幕熄灭', view['visual_preview']['continuation.state'])
        with tempfile.TemporaryDirectory() as folder:
            self.setup_render(Path(folder))
            result = self.compose()
            segment = result['segments'][0]
            self.assertIn('屏幕熄灭', segment['continuation']['state'])
            body = api.render_segment(self.p, self.r, result, segment)
            self.assertIn('屏幕熄灭', body)
            self.assertIn('屏幕亮起', body)

    def test_selected_prop_opening_dependency_is_not_erased_to_pass(self):
        self.phone_only()
        self.n['c'] = {'name': 'Carla'}
        self.scene['initial_state']['phone']['space'] = 'Prop3008放在Carla右手中。'
        with self.assertRaisesRegex(ValueError, 'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION'):
            self.prepare()

    def test_graphic_actual_first_frame_is_shared_without_new_shot_fields(self):
        p, r, b, n, plan = graphic_inputs()
        scene = plan['scenes'][0]
        raw = scene['events'][0]['shots'][0]
        view = draft.prepare_shot(raw, {}, n, {}, scene, units={u['id']: u for u in b['story_units']})
        result = draft.compose(p, r, b, n, plan)
        self.assertEqual(view['visual_preview']['continuation.state'], scene['empty_space'])
        self.assertEqual(result['segments'][0]['continuation']['state'], scene['empty_space'])
        self.assertNotIn('visual_preview', result['segments'][0]['shots'][0])

    def test_authored_opening_override_still_meets_the_final_visual_guard(self):
        self.n['c'] = {'name': 'Carla'}
        self.plan['continuations'] = {'EP01_A': {'state': 'Carla站在桌边。'}}
        with tempfile.TemporaryDirectory() as folder:
            self.setup_render(Path(folder))
            with self.assertRaisesRegex(ValueError, 'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION'):
                self.compose()
            self.plan.pop('continuations')
            result = self.compose()
            result['segments'][0]['continuation']['state'] = 'Carla站在桌边。'
            with self.assertRaisesRegex(ValueError, 'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION'):
                api.render_segment(self.p, self.r, result, result['segments'][0])

    def test_current_locator_covers_opening_no_tail_plan_and_adopted_older_source(self):
        with tempfile.TemporaryDirectory() as folder:
            self.setup_render(Path(folder))
            result = self.compose()
            first = result['segments'][0]
            second = copy.deepcopy(first)
            second.update(id='EP01_B', label='B')
            second['continuation'].update(state=api.STATE_MARKER, use=False)
            third = copy.deepcopy(second)
            third.update(id='EP01_C', label='C')
            third['continuation'].update(use=True, **{'from': 'EP01_A'})
            result['segments'].extend([second, third])
            locator = '开镜状态见首镜场景与站位、画面'
            for seg in result['segments']:
                with patch('fixed_export.adopted_ready', return_value=False):
                    body = api.render_segment(self.p, self.r, result, seg)
                self.assertIn(locator, body)
                self.assertNotIn('衔接记录开篇初态或实际前镜末态', body)
                self.assertNotIn('人物起态见首镜衔接', body)
            with patch('fixed_export.adopted_ready', return_value=True):
                adopted = api.render_segment(self.p, self.r, result, third)
            self.assertIn('使用第01集A段已采纳视频末帧；' + locator, adopted)
            legacy = copy.deepcopy(result)
            legacy.pop('construction_contract')
            self.assertIn('人物起态见首镜衔接', api.render_segment(self.p, self.r, legacy, legacy['segments'][0]))


if __name__ == '__main__':
    unittest.main()
