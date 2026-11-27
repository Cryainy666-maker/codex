"""Synthetic ratio, semantic-review and source-scope controls; no media acceptance."""
import copy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import visual_rhythm as vr
from workflow_contract import generic_review_reason


def shot(body='truck', optics='none', **photo):
    return {'duration': .8, 'picture': '人物前行', 'motion': body,
        'photography': dict(body=body, optics=optics, relation='cut', **photo)}


class RhythmTests(unittest.TestCase):
    def setUp(self):
        self.project = {'config': {'visual_rhythm_profile': vr.PROFILE}}
        self.batch = {'segments': [{'id': 'EP01_A', 'shots': [shot() for _ in range(4)]}]}
        self.source = patch.object(vr.remake_contract, 'verified_source_timing', return_value={'targets': set(), 'unit_caps': {}})
        self.mock_source = self.source.start()
        self.addCleanup(self.source.stop)

    def derive(self):
        errors = []
        rows = vr.declared(self.project, self.batch, Path('.'), lambda c, *args: errors.append(c))
        return rows.get('EP01_A'), errors

    def reviewed(self, declaration):
        row = vr.pending(declaration)
        for link in row['connections']:
            link.update(basis=['sound'], status='reviewed', observation='SYNTHETIC: source narration continues through the shown hand-to-response cut; no actual listening.')
        return row

    def validate(self, row, declaration, fields=None):
        errors = []
        api = SimpleNamespace(generic_review_reason=generic_review_reason)
        vr.validate(api, row, declaration, 'EP01_A', lambda c, *args: errors.append(c), shot_fields=fields)
        return errors

    def test_four_shots_one_static_is_exactly_quarter(self):
        self.batch['segments'][0]['shots'][0] = shot('fixed')
        row, errors = self.derive()
        self.assertEqual(errors, [])
        self.assertEqual(row['static_ratio'], .25)
        self.assertNotIn('fixed_review_targets', row)

    def test_preferred_kinds_require_concrete_declared_endpoints_and_one_library_option(self):
        project={'config':{'shot_design_contract':vr.DESIGN_PROFILE}}
        def cut(kind, exit, entry, instruction):
            current=shot()
            current['shot_design']={'transition':dict(kind=kind,exit=exit,entry=entry,
                                                     instruction=instruction,basis=['visual'])}
            return current
        cuts=[shot(),
              cut('foreground_wipe','红衣人的背面遮满画幅','红布边缘揭开站台','借红布遮满后切入站台'),
              cut('graphic_match','画面中央的圆环','圆表盘占据同一位置','在圆环边沿切到表盘'),
              cut('contour_mask_wipe','右移的肩背边缘','下一场露出站牌','沿肩背轮廓向右逐步揭出站牌'),
              cut('graphic_match','相似物匹配','相似物匹配','相似物匹配'),
              cut(['graphic_match','foreground_wipe'],'圆环边缘','表盘右缘','抬起手露出表盘'),
              cut('light_sweep','窗外车灯照过','窗上光斑渐暗','顺扫过玻璃的亮处切换')]
        batch={'segments':[dict(id='A',episode='01',shots=cuts)]}
        stats=vr.preferred_transition_counts(project,batch,set())['A']
        self.assertEqual((stats['eligible_count'],stats['preferred_count']),(6,3))
        self.assertEqual(set(stats['preferred_targets']),{'A/shot02','A/shot03','A/shot04'})
        self.assertEqual(vr.preferred_transition_counts(self.project,batch,set()),{})

    def test_episode_cut_scope_excludes_cross_episode_continuation_graphics_and_verified_transfer_pairs(self):
        cuts=[shot() for _ in range(7)]
        cuts[2]['photography']['relation']='continue'
        cuts[3]['environment']={'kind':'source_graphic'}
        segments=[dict(id='A',episode='01',shots=cuts[:2]),
                  dict(id='B',episode='01',shots=cuts[2:]),
                  dict(id='C',episode='02',shots=[shot()])]
        stats=vr.preferred_transition_counts({'config':{'shot_design_contract':vr.DESIGN_PROFILE}},
                                            dict(segments=segments),{'B/shot04','B/shot05'})
        self.assertEqual([stats[s]['eligible_count'] for s in ('A','B','C')],[1,1,0])

    def test_three_shots_one_static_requires_substantive_review(self):
        self.batch['segments'][0]['shots'] = [shot('fixed'), shot(), shot()]
        row, errors = self.derive()
        self.assertEqual(errors, [])
        self.assertEqual(row['fixed_review_targets'], [['EP01_A/shot01']])
        review = self.reviewed(row)
        self.assertIn('FIXED_CAMERA_PURPOSE_REVIEW_REQUIRED', self.validate(review, row))
        review['fixed_camera_review'][0].update(status='reviewed', observation='OK')
        self.assertIn('FIXED_CAMERA_PURPOSE_REVIEW_REQUIRED', self.validate(review, row))
        review['fixed_camera_review'][0]['observation'] = 'Hold both the fingertips and the desk edge while the key lifts and a gap appears.'
        self.assertIn('FIXED_CAMERA_EVIDENCE_MISMATCH', self.validate(review, row))
        fields = {'EP01_A/shot01': {'镜头': 'fingertips and desk edge', '画面': 'the key lifts'}}
        review['fixed_camera_review'][0]['evidence'][0].update(framing='desk edge', picture='the key lifts')
        self.assertEqual(self.validate(review, row, fields), [])
        review['fixed_camera_review'][0]['targets'] = ['EP01_A/shot02']
        self.assertIn('FIXED_CAMERA_REVIEW_COVERAGE_MISMATCH', self.validate(review, row))

    def test_fixed_purpose_rejects_long_boilerplate_and_normalized_duplicates(self):
        self.batch['segments'][0]['shots'] = [shot('fixed'), shot('fixed'), shot(), shot()]
        row, _ = self.derive()
        review = self.reviewed(row)
        fields = {targets[0]: {'镜头': '固定住钥匙和桌沿', '画面': '她提起钥匙'}
                  for targets in row['fixed_review_targets']}
        for item in review['fixed_camera_review']:
            item['evidence'][0].update(framing='钥匙和桌沿', picture='提起钥匙')
            item.update(status='reviewed', observation='摄影构图与动作都已经确认，符合稿件各项验收标准。')
        errors = self.validate(review, row, fields)
        self.assertIn('FIXED_CAMERA_PURPOSE_REVIEW_REQUIRED', errors)
        self.assertIn('FIXED_CAMERA_PURPOSE_REVIEW_DUPLICATE', errors)
        for index, item in enumerate(review['fixed_camera_review']):
            quote = ('提起钥匙', '她提起钥匙')[index]
            item['evidence'][0]['picture'] = quote
            item['observation'] += '「' + quote + '」。'
        self.assertIn('FIXED_CAMERA_PURPOSE_REVIEW_REQUIRED', self.validate(review, row, fields))
        for item, punctuation in zip(review['fixed_camera_review'], ('。', '！')):
            item['observation'] = '留住桌沿看清她提起钥匙' + punctuation
        self.assertEqual(self.validate(review, row, fields), ['FIXED_CAMERA_PURPOSE_REVIEW_DUPLICATE'])

    def test_dialogue_only_uses_same_fixed_review_line(self):
        self.project['config']['speech_output'] = 'dialogue-only/1'
        self.batch['segments'][0]['shots'] = [shot('fixed'), shot(), shot()]
        row, errors = self.derive()
        self.assertEqual(errors, [])
        self.assertEqual(row['fixed_camera_count'], 1)
        self.assertEqual(row['static_ratio'], 1 / 3)
        self.assertEqual(vr.context(self.project)['static_review_ratio'], .25)
        row = self.reviewed(row)
        row['connections'][0]['basis'] = ['none']
        self.assertIn('UNCONNECTED_CUT_RATIO_EXCEEDED', self.validate(row, row['declared']))

    def test_dialogue_only_allows_concrete_reveal_and_rejects_bare_label(self):
        expected, _ = self.derive()
        legacy = self.reviewed(expected)
        legacy['connections'][0]['basis'] = ['reveal']
        self.assertIn('CONNECTION_BASIS_REQUIRED', self.validate(legacy, expected))

        self.project['config']['speech_output'] = 'dialogue-only/1'
        expected, _ = self.derive()
        row = self.reviewed(expected)
        cut = row['connections'][0]
        cut.update(basis=['reveal'], observation='从她翻过收据接到纸背，首次看清原台本写明的签名擦痕。')
        self.assertEqual(self.validate(row, expected), [])
        cut['observation'] = '揭示新信息。'
        self.assertIn('CONNECTION_REVIEW_REQUIRED', self.validate(row, expected))

    def test_subject_movement_or_pov_label_does_not_count_as_camera_motion(self):
        self.batch['segments'][0]['shots'] = [shot('fixed', viewpoint_key='heroine POV')]
        self.assertEqual(self.derive()[0]['fixed_camera_count'], 1)

    def test_invalid_photography_keeps_diagnostic_path_without_exception(self):
        for bad in (None, [], 42):
            self.batch['segments'][0]['shots'] = [{'duration': .8, 'photography': bad}]
            row, errors = self.derive()
            self.assertEqual(row['fixed_camera_count'], 1)
            self.assertEqual(errors, [])
            self.assertEqual(row['fixed_review_targets'], [['EP01_A/shot01']])

    def test_continue_fragments_are_one_camera_not_four_votes(self):
        self.batch['segments'][0]['shots'][1]['photography']['relation'] = 'continue'
        row, _ = self.derive()
        self.assertEqual(row['editable_camera_count'], 3)
        self.assertEqual(row['connection_count'], 2)

    def test_real_optical_change_counts_not_tracking_same_focus(self):
        self.batch['segments'][0]['shots'] = [shot('fixed', 'rack_focus', focus_from='C1', focus_to='C2')]
        self.assertEqual(self.derive()[0]['fixed_camera_count'], 0)

        self.batch['segments'][0]['shots'][0]['photography']['focus_to'] = 'C1'
        self.assertEqual(self.derive()[0]['fixed_camera_count'], 1)
        self.batch['segments'][0]['shots'][0] = shot('fixed', 'zoom', optics_direction='in toward glove')
        self.assertEqual(self.derive()[0]['fixed_camera_count'], 0)

    def test_full_frame_freeze_does_not_turn_motion_label_into_dynamic_picture(self):
        self.batch['segments'][0]['shots'] = [shot('truck', time_effect={'kind': 'freeze', 'frame_at': 0, 'hold_seconds': .8})]
        self.assertEqual(self.derive()[0]['fixed_camera_count'], 1)

    def test_five_shots_four_links_one_unconnected_allowed(self):
        self.batch['segments'][0]['shots'].append(shot())
        expected, _ = self.derive(); row = self.reviewed(expected)
        row['connections'][0]['basis'] = ['none']
        self.assertEqual(self.validate(row, expected), [])

    def test_four_shots_three_links_one_unconnected_rejected(self):
        expected, _ = self.derive(); row = self.reviewed(expected)
        row['connections'][0]['basis'] = ['none']
        self.assertIn('UNCONNECTED_CUT_RATIO_EXCEEDED', self.validate(row, expected))

    def test_pending_template_and_just_named_l_cut_are_not_auto_pass(self):
        expected, _ = self.derive(); row = vr.pending(expected)
        self.assertIn('CONNECTION_REVIEW_REQUIRED', self.validate(row, expected))
        self.assertIn('CONNECTION_BASIS_REQUIRED', self.validate(row, expected))
        row = self.reviewed(expected); row['connections'][0]['observation'] = '通过'
        self.assertIn('CONNECTION_REVIEW_REQUIRED', self.validate(row, expected))

    def test_connection_exact_order_and_derived_context_cannot_be_forged(self):
        expected, _ = self.derive(); row = self.reviewed(expected)
        row['connections'].reverse()
        self.assertIn('CONNECTION_COVERAGE_OR_ORDER_MISMATCH', self.validate(row, expected))
        row = self.reviewed(expected); row['declared']['fixed_camera_count'] = -1
        self.assertIn('VISUAL_RHYTHM_CONTEXT_STALE', self.validate(row, expected))

    def test_false_source_label_does_not_remove_limits(self):
        self.batch['segments'][0]['shots'] = [shot('fixed')]
        self.batch['segments'][0]['shots'][0]['remake_binding'] = {'execution_mode': 'source_transfer'}
        self.assertEqual(self.derive()[0]['fixed_review_targets'], [['EP01_A/shot01']])

    def test_only_verified_source_scope_protected_not_diluting_redesign(self):
        self.batch['segments'][0]['shots'] = [shot('fixed') for _ in range(4)]
        self.mock_source.return_value['targets'] = {'EP01_A/shot01', 'EP01_A/shot02', 'EP01_A/shot03'}
        row, errors = self.derive()
        self.assertEqual(row['editable_camera_count'], 1)
        self.assertEqual(errors, [])
        self.assertEqual(row['fixed_review_targets'], [['EP01_A/shot04']])
        self.assertEqual(row['connection_count'], 1)

    def test_full_verified_source_preserves_original_style(self):
        self.batch['segments'][0]['shots'] = [shot('fixed')]
        self.mock_source.return_value['targets'] = {'EP01_A/shot01'}
        row, errors = self.derive()
        self.assertEqual(errors, [])
        self.assertEqual(row['editable_camera_count'], 0)

    def test_unknown_profile_rejected_and_legacy_not_migrated(self):
        self.project['config']['visual_rhythm_profile'] = 'tension/999'
        self.assertIn('VISUAL_RHYTHM_PROFILE_UNKNOWN', self.derive()[1])
        self.project['config'].pop('visual_rhythm_profile')
        self.assertEqual(vr.declared(self.project, self.batch, Path('.')), {})


if __name__ == '__main__':
    unittest.main()
