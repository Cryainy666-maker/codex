"""Finite author cues from actual first-draft failures, never semantic approval."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs, d, pw
import test_generation_retained_relations as relation_fixture
from test_source_graphic import graphic_inputs
import text_contract


class PoseBreathCropNotes(unittest.TestCase):
    def setUp(self):
        self.f = relation_fixture.RetainedRelationAttention()
        self.f.setUp()

    def pose_rows(self, view=None):
        return [row for delta in (view or self.f.prepare())['known_state_text_differences']
                for row in delta['retained_facts_to_recheck']
                if row['reference'] == 'pose_qualified_direction_unresolved_owner']

    def test_generic_counterpart_pose_surfaces_once_without_resolving_its_owner(self):
        f = self.f
        f.current['b']['space'] = '双膝跪在台阶下，身体朝向蹲着的母子'
        f.raw['changes']['b'] = {'hands': '右手放在自己膝上，左手空着'}
        before = copy.deepcopy((f.raw, f.current))
        view = f.prepare()
        rows = self.pose_rows(view)
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]['entity_id'], rows[0]['field'], rows[0]['value']),
                         ('b', 'space', f.current['b']['space']))
        self.assertIn('指向未确定', view['known_state_text_differences'][0]['attention'])
        self.assertEqual((f.raw, f.current), before)
        self.assertEqual(view['state_facts']['end']['b']['space'], f.current['b']['space'])

    def test_two_person_space_changes_do_not_repeat_same_unresolved_pose(self):
        f = self.f
        f.n['c'] = {'name': 'Celia', 'direct_description': 'imageC 本段访客'}
        f.current['c'] = {'space': '站在门旁，身体朝向坐着的孩子'}
        f.raw['changes']['b'] = {'space': '已到窗前站稳'}
        self.assertEqual(len(self.pose_rows()), 1)

    def test_legal_unrelated_seated_child_still_only_gets_a_neutral_cue(self):
        self.f.current['b']['space'] = '身体仍朝向坐着的孩子'
        view = self.f.prepare()
        self.assertEqual(len(self.pose_rows(view)), 1)
        self.assertNotIn('error', self.pose_rows(view)[0])
        self.assertEqual(view['state_facts']['end']['b']['space'], self.f.current['b']['space'])

    def test_plain_direction_protected_pose_and_changed_pose_are_not_added(self):
        for value in ('身体面对哥哥', '身体朝向门口', '门牌原文：“身体朝向蹲着的母子”'):
            with self.subTest(value=value):
                self.f.current['b']['space'] = value
                self.assertEqual(self.pose_rows(), [])
        self.f.current['b']['space'] = '身体朝向蹲着的母子'
        self.f.raw['changes']['b'] = {'space': '身体朝向已经站着的母子'}
        self.assertEqual(self.pose_rows(), [])

    def test_gaze_only_static_and_prop_space_changes_do_not_add_pose_cue(self):
        f = self.f
        f.current['b']['space'] = '身体朝向蹲着的母子'
        for changes in ({}, {'a': {'gaze': '窗外'}}, {'phone': {'space': '桌面'}}):
            with self.subTest(changes=changes):
                f.current['phone'] = {'space': '手里'}
                f.raw['resource_ids'] = ['actor', 'phone']
                f.raw['changes'] = changes
                self.assertEqual(self.pose_rows(), [])

    def test_named_prop_is_not_a_person_owner_or_changed_person(self):
        f = self.f
        f.n['phone'] = {'name': '手机'}
        f.current['phone'] = {'space': '正面朝向站着的访客'}
        f.raw['resource_ids'] = ['actor', 'phone']
        self.assertFalse(any(row['entity_id'] == 'phone' for row in self.pose_rows()))
        f.current['b']['space'] = '身体朝向蹲着的母子'
        f.raw['changes'] = {'phone': {'space': '桌面'}}
        self.assertEqual(self.pose_rows(), [])

    def test_explicit_breathing_in_sfx_is_a_nonblocking_source_check(self):
        for value in ('吸气声', '轻鼻息', '呼气声', '喘息', '收音机播放吸气声',
                      '幼猫喘息', '发动机吸气声', '没有吸气声'):
            with self.subTest(value=value):
                self.f.raw['sfx'] = value
                before = copy.deepcopy((self.f.raw, self.f.current))
                sound = self.f.prepare()['sound_context']
                self.assertIn('本项不判定错误', sound['nonverbal_voice_attention'])
                self.assertEqual(sound['sfx'], value)
                self.assertEqual((self.f.raw, self.f.current), before)

    def test_protected_breath_and_nonvocal_physical_sound_stay_unchanged(self):
        for value in ('纸页摩擦声', '无', '牌匾原文：“吸气声与轻鼻息”'):
            with self.subTest(value=value):
                self.f.raw['sfx'] = value
                self.assertNotIn('nonverbal_voice_attention', self.f.prepare()['sound_context'])

    def test_head_knee_crop_whole_body_dof_is_an_alignment_cue(self):
        self.f.raw['photography'].update(composition=['Image1004头至膝、床沿与箱子'],
                                         dof='Image1004全身与箱子清楚')
        before = copy.deepcopy(self.f.raw)
        view = self.f.prepare()
        self.assertIn('头至膝', view['action_budget_attention'])
        self.assertIn('景深', view['action_budget_attention'])
        self.assertIn('不判', view['action_budget_attention'])
        self.assertEqual(self.f.raw, before)

    def test_explicit_expanding_crop_or_no_whole_body_dof_has_no_new_cue(self):
        for crop, dof in [('Image1004头至膝，随后拉远到全身', '全身清楚'),
                          ('Image1004头至膝', '脸与箱子清楚'),
                          ('屏幕原文：“头至膝”', '全身清楚'),
                          ('Image1004头至膝', '不要求全身，仅脸清楚')]:
            with self.subTest(crop=crop, dof=dof):
                self.f.raw['photography'].update(composition=[crop], dof=dof)
                self.assertNotIn('头至膝', self.f.prepare()['action_budget_attention'] or '')

    def test_other_subject_whole_body_may_legally_get_only_neutral_cue(self):
        self.f.raw['photography'].update(composition=['Image1004头至膝，远处孩子完整'],
                                         dof='孩子全身清楚，Image1004脸清楚')
        cue = self.f.prepare()['action_budget_attention']
        self.assertIn('不同主体', cue)
        self.assertIn('不判', cue)

    def test_source_graphic_needs_no_physical_dof_or_crop_cue(self):
        p, r, b, n, plan = graphic_inputs()
        scene = plan['scenes'][0]
        raw = scene['events'][0]['shots'][0]
        before = copy.deepcopy((p, r, b, n, plan))
        self.assertNotIn('dof', raw['photography'])
        view = d.prepare_shot(raw, {}, n, {}, scene, units={u['id']: u for u in b['story_units']},
                              project=p, resources=r, batch=b, event=scene['events'][0])
        self.assertNotIn('dof', view['photography'])
        self.assertNotIn('头至膝', view.get('action_budget_attention') or '')
        self.assertEqual((p, r, b, n, plan), before)

    def test_inference_note_is_soft_in_prepare_and_check_but_never_added_to_render(self):
        p, r, b, n, plan = inputs()
        scene = plan['scenes'][0]
        raw = scene['events'][0]['shots'][0]
        raw['picture'] = 'Image1004双手在照片下裁界外，不凭肩坐推断扶腿。'
        view = d.prepare_shot(raw, scene['initial_state'], n, d.planning_items(r)[0], scene,
                              units={u['id']: u for u in b['story_units']}, project=p, resources=r)
        self.assertTrue(any('制作推理' in row['hint'] for row in view['asset_note_attention']))
        result = d.compose(p, r, b, n, plan)
        rows = [row for row in text_contract.findings(p, r, result, n)
                if row['code'] == 'AMBIGUOUS_PHYSICAL_WORK_NEEDS_REVIEW']
        self.assertTrue(rows)
        self.assertTrue(all(row['level'] == 'warning' for row in rows))
        self.assertFalse(text_contract.physical_work_text(raw['picture']))
        with tempfile.TemporaryDirectory(prefix='note-render-') as folder:
            root = Path(folder)
            (root / 'names.json').write_text(json.dumps(n, ensure_ascii=False), encoding='utf-8')
            p['_path'] = str(root / 'project.json')
            p['sources']['names'] = {'path': 'names.json'}
            p['config']['fixed_opening'] = '写实画面。'
            output = pw.render_segment(p, r, result, result['segments'][0])
        self.assertIn('不凭肩坐推断扶腿', output)
        self.assertNotIn('AMBIGUOUS_PHYSICAL_WORK', output)
        self.assertNotIn('制作推理', output)

    def test_elliptical_character_reasoning_is_never_a_hard_production_note(self):
        examples = ['他拿起放大镜，不凭直觉推断真相。',
                    '她看着文件，不能根据传闻推断谁是凶手。']
        for value in examples:
            with self.subTest(value=value):
                self.assertFalse(text_contract.physical_work_text(value))
                self.assertTrue(text_contract.possible_physical_work_note(value))

    def test_literal_physical_crop_and_explicit_character_subject_do_not_get_note(self):
        for value in ('双手在照片下裁界外。', '不要求膝部入画。',
                      '他不凭直觉推断真相。', '纸面原文：“不凭肩坐推断扶腿”。'):
            with self.subTest(value=value):
                self.assertIsNone(text_contract.possible_physical_work_note(value))

    def test_legacy_check_does_not_gain_new_note_findings(self):
        p, r, b, n, plan = inputs()
        result = d.compose(p, r, b, n, plan)
        result['segments'][0]['shots'][0]['picture'] += '，不凭肩坐推断扶腿。'
        p['workflow_contract_version'] = '1.6.5-a'
        self.assertEqual(text_contract.findings(p, r, result, n), [])


if __name__ == '__main__':
    unittest.main()
