"""First-source failures and legal controls, not automatic semantic acceptance."""
import copy
import unittest

from test_static_source_budget import static_inputs
from test_first_draft import inputs
import first_draft as draft
import column_contract as columns
import text_contract


class FirstSourceGuardrails(unittest.TestCase):
    def prepare(self, picture):
        project, resources, batch, names, plan = static_inputs()
        scene = plan['scenes'][0]
        raw = scene['events'][0]['shots'][0]
        raw['picture'] = picture
        before = copy.deepcopy(raw)
        try:
            return draft.prepare_shot(raw, scene['initial_state'], names,
                {item['id']: item for item in resources['items']}, scene,
                units={unit['id']: unit for unit in batch['story_units']},
                event=dict(scene['events'][0], shots=[]), batch=batch,
                project=project, resources=resources)
        finally:
            self.assertEqual(raw, before)

    def motion(self, body, direction):
        return {'motion': body, 'photography': {'body': body, 'optics': 'none',
            'time_mode': 'normal', 'direction': direction}}

    def test_actual_overlay_instruction_is_a_physical_production_note(self):
        self.assertTrue(text_contract.physical_work_text(
            '动物维持侧卧；女主旁白覆盖这段安静的等待。'))

    def test_preparation_reuses_the_existing_physical_guard_before_adoption(self):
        with self.assertRaisesRegex(ValueError, 'DRAFT_PHYSICAL_WORK_TEXT'):
            self.prepare('Image1004站在门内；取物状态留给下集。')

    def test_actual_overlay_is_rejected_in_preparation_before_state_change(self):
        with self.assertRaisesRegex(ValueError, 'DRAFT_PHYSICAL_WORK_TEXT'):
            self.prepare('Image1004保持原手物姿态；女主旁白覆盖这段安静的等待。')

    def test_source_literal_and_natural_listening_are_not_production_notes(self):
        for picture in ('屏幕原文：“女主旁白覆盖这段安静的等待”。',
                        '她听见声音后抬头。', '动物发出自然痛哼。',
                        '她没有重复起身，仍站在门边。'):
            with self.subTest(picture=picture):
                self.assertFalse(text_contract.physical_work_text(picture))

    def test_valid_static_preparation_keeps_its_actual_picture(self):
        picture = 'Image1004保持原手物姿态，静默看着Prop3008屏幕。'
        self.assertTrue(self.prepare(picture)['picture'].endswith(picture))

    def test_explicit_vertical_turn_cannot_be_declared_pan(self):
        self.assertIn('COLUMN_MOTION_DIRECTION_AXIS_MISMATCH', columns._motion_errors(
            self.motion('pan', '从箱口上摇至女主脸部')))

    def test_explicit_horizontal_turn_cannot_be_declared_tilt(self):
        self.assertIn('COLUMN_MOTION_DIRECTION_AXIS_MISMATCH', columns._motion_errors(
            self.motion('tilt', '向左横摇至门口')))

    def test_formal_compose_keeps_both_shared_refusals(self):
        for problem in ('overlay', 'axis'):
            with self.subTest(problem=problem):
                project, resources, batch, names, plan = static_inputs()
                raw = plan['scenes'][0]['events'][0]['shots'][0]
                if problem == 'overlay':
                    raw['picture'] += '；女主旁白覆盖这段安静的等待。'
                    expected = 'DRAFT_PHYSICAL_WORK_TEXT'
                else:
                    raw['photography'].update(body='pan', direction='从箱口上摇至女主脸部')
                    expected = 'DRAFT_CAMERA_MOTION.*COLUMN_MOTION_DIRECTION_AXIS_MISMATCH'
                before = copy.deepcopy((project, resources, batch, names, plan))
                with self.assertRaisesRegex(ValueError, expected):
                    draft.compose(project, resources, batch, names, plan)
                self.assertEqual((project, resources, batch, names, plan), before)

    def test_final_text_check_does_not_accept_overlay_added_to_existing_batch(self):
        project, resources, batch, names, plan = static_inputs()
        result = draft.compose(project, resources, batch, names, plan)
        result['segments'][0]['shots'][0]['picture'] += '；女主旁白覆盖这段安静的等待。'
        self.assertIn('PHYSICAL_TEXT_IS_PRODUCTION_NOTE',
                      [row['code'] for row in text_contract.findings(project, resources, result, names)])

    def test_matching_axes_and_unspecified_target_paths_remain_legal(self):
        for body, direction in [('tilt', '从箱口上摇至女主脸部'),
                                ('pan', '向左横摇至门口'),
                                ('pan', '从人物面部摇向门口'),
                                ('pan', '上方有牌匾，向左横摇至门口'),
                                ('pan', '保持俯仰角不变，摇向门口'),
                                ('pan', '朝上摇篮所在方向摇向窗边')]:
            with self.subTest(body=body, direction=direction):
                self.assertEqual(columns._motion_errors(self.motion(body, direction)), [])

    def test_negated_or_quoted_vertical_words_do_not_change_horizontal_axis(self):
        for direction in ('不上摇，改为向左横摇',
                          '向右横摇，牌匾原文为“上摇至人物脸部”'):
            with self.subTest(direction=direction):
                self.assertEqual(columns._motion_errors(self.motion('pan', direction)), [])

    def test_independent_negation_failures_do_not_assert_a_positive_camera_axis(self):
        for direction in ('不需要上摇，摇向门口', '并非上摇，摇向门口',
                          '不要进行任何上摇，摇向门口', '不允许上摇，摇向门口',
                          '不要求上摇，摇向门口', '避免上摇，摇向门口',
                          '别上摇，摇向门口'):
            with self.subTest(direction=direction):
                self.assertEqual(columns._motion_errors(self.motion('pan', direction)), [])

    def test_new_affirmative_clause_keeps_its_axis_despite_previous_negation(self):
        for body, direction in [('pan', '人物不动，摄影机向上摇'),
                                ('pan', '人物不动；摄影机向上摇'),
                                ('tilt', '不要上摇，向左横摇至门口')]:
            with self.subTest(body=body, direction=direction):
                self.assertIn('COLUMN_MOTION_DIRECTION_AXIS_MISMATCH',
                              columns._motion_errors(self.motion(body, direction)))

    def test_actual_source_direction_is_paired_with_current_performance_without_rewriting_it(self):
        for language, key, direction in (
                ('Español internacional', 'tone_es', 'VOZ MENTAL, SOLO LO OYE ANA'),
                ('English', 'tone_en', 'MENTAL VOICE, ONLY ANA CAN HEAR')):
            with self.subTest(language=language):
                project, resources, batch, names, plan = inputs()
                project['config']['language'] = language
                project['production_language'] = key[-2:]
                if key == 'tone_en':
                    from synthetic_intake import rebind_changed
                    from pathlib import Path
                    rebind_changed(project, Path(project['_path']).parent)
                for source in batch['story_units']:
                    source['production_language'] = key[-2:]
                unit = batch['story_units'][0]
                unit.update(tone_zh='心声，仅安娜听见', **{key: direction})
                scene = plan['scenes'][0]
                raw = scene['events'][0]['shots'][0]
                before = copy.deepcopy((project, resources, batch, names, plan))
                view = draft.prepare_shot(raw, scene['initial_state'], names,
                    {item['id']: item for item in resources['items']}, scene,
                    units={row['id']: row for row in batch['story_units']},
                    event=dict(scene['events'][0], shots=[]), batch=batch,
                    project=project, resources=resources)
                paired = view['source_speech'][0]
                self.assertEqual(paired['source_direction'], {'tone_zh': unit['tone_zh'], key: direction})
                self.assertEqual(paired['performance'], raw['speech'][0]['performance'])
                self.assertEqual(paired['fragment'], unit['text'])
                self.assertEqual((project, resources, batch, names, plan), before)

    def test_spoken_words_are_not_inferred_as_a_source_hearing_restriction(self):
        project, resources, batch, names, plan = inputs()
        unit = batch['story_units'][0]
        unit['text'] = 'Solo Ana puede oírlo.'
        scene = plan['scenes'][0]
        raw = scene['events'][0]['shots'][0]
        raw['speech'][0]['end'] = len(unit['text'])
        view = draft.prepare_shot(raw, scene['initial_state'], names,
            {item['id']: item for item in resources['items']}, scene,
            units={row['id']: row for row in batch['story_units']},
            event=dict(scene['events'][0], shots=[]), batch=batch,
            project=project, resources=resources)
        self.assertEqual(view['source_speech'][0]['source_direction'], {})
        self.assertEqual(view['source_speech'][0]['performance'], raw['speech'][0]['performance'])


if __name__ == '__main__':
    unittest.main()
