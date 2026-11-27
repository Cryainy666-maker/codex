"""Candidate rhythm controls using declared shots; no inference about real footage."""
import copy
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import visual_rhythm as vr
from workflow_contract import generic_review_reason


PROJECT = {'config': {'shot_design_contract': 'ten-column/1', 'visual_rhythm_profile': 'tension/1'}}


def shot(body='truck', *, relation='cut', direction='right', optics='none', transition=None, **camera):
    if transition is None:
        transition = {'kind': 'gaze_match', 'basis': ['gaze'],
                      'instruction': '顺着人物转向门外的视线切入院落',
                      'exit': '人物越过门槛后转头看向院外', 'entry': '沿院落方向看见窗边来客'}
    return {'duration': .8,
            'photography': dict(body=body, optics=optics, relation=relation, direction=direction, **camera),
            'shot_design': {'transition': transition}}


def transition(shot):
    return shot['shot_design']['transition']


class TenColumnRhythmTests(unittest.TestCase):
    def derive(self, shots, *, protected=()):
        with patch.object(vr.remake_contract, 'verified_source_timing',
                          return_value={'targets': set(protected)}):
            diary = []
            batch = {'segments': [{'id': 'EP01_A', 'shots': shots}]}
            rows = vr.declared(PROJECT, batch, Path('.'), lambda *error: diary.append(error))
            return rows['EP01_A'], diary

    def adjacent(self, previous, next_shot, **scope):
        return vr.adjacent_motion_errors(previous, next_shot, project=PROJECT, **scope)

    def test_fixed_quarter_and_actual_optical_change(self):
        shots = [shot('fixed', relation='opening'), shot(), shot(), shot()]
        row, errors = self.derive(shots)
        self.assertEqual(row['static_ratio'], .25)
        self.assertEqual(errors, [])
        over, errors = self.derive(shots[:3])
        self.assertEqual(errors, [])
        self.assertEqual(over['fixed_review_targets'], [['EP01_A/shot01']])
        self.assertEqual(self.derive(shots + [shot()])[1], [])
        shots[0]['photography'].update(optics='zoom', optics_direction='in')
        self.assertEqual(self.derive(shots)[0]['fixed_camera_count'], 0)

    def test_one_unconnected_cut_in_four_vs_three_precise_and_localized(self):
        shots = [shot(relation='opening')] + [shot() for _ in range(4)]
        transition(shots[1]).update(kind='hard_cut', basis=['none'])
        row, errors = self.derive(shots)
        self.assertEqual((row['unconnected_count'], row['connection_count'], errors), (1, 4, []))
        self.assertEqual(self.derive(shots[:-1])[1],
                         [('UNCONNECTED_CUT_RATIO_EXCEEDED', 'EP01_A',
                           '1/3; cuts: EP01_A/shot01 → EP01_A/shot02')])

    def test_external_narration_enforces_fixed_ratio_and_allows_a_real_reveal(self):
        project = {'config': dict(PROJECT['config'], speech_output='dialogue-only/1')}
        first, second = shot('fixed', relation='opening'), shot('fixed')
        transition(second).update(kind='hard_cut', basis=['reveal'])
        issues = []
        row = vr.declared(project, {'segments':[{'id':'EP01_A','shots':[first,second]}]}, Path('.'),
                          lambda *error: issues.append(error), verified_targets=set())['EP01_A']
        self.assertEqual((row['static_ratio'], row['unconnected_count']), (1, 0))
        self.assertEqual(issues, [])
        self.assertEqual(row['fixed_review_targets'], [['EP01_A/shot01'], ['EP01_A/shot02']])
        self.assertEqual(self.adjacent(first, second), [])
        reviewed = vr.pending(row)
        reviewed['connections'][0].update(status='reviewed', observation='揭示')
        vr.validate(SimpleNamespace(generic_review_reason=generic_review_reason), reviewed, row, 'EP01_A',
                    lambda *error: issues.append(error))
        self.assertEqual(issues[-1], ('CONNECTION_REVIEW_REQUIRED', 'EP01_A/shot02'))

    def test_subclips_and_graphic_stays_are_not_votes_and_protection_is_verified(self):
        graphic = shot()
        graphic['environment'] = {'kind': 'source_graphic'}
        shots = [shot('fixed', relation='opening'), graphic, shot(), shot(relation='continue')]
        row, errors = self.derive(shots, protected=('EP01_A/shot01',))
        self.assertEqual((row['editable_camera_count'], row['connection_count'], errors), (1, 0, []))
        self.assertIsNone(row['unconnected_ratio'])
        shots[0]['remake_binding'] = {'execution_mode': 'source_transfer'}
        self.assertEqual(self.derive(shots)[0]['fixed_review_targets'], [['EP01_A/shot01']])
        row, errors = self.derive(shots[:2], protected=('EP01_A/shot01',))
        self.assertEqual((row['editable_camera_count'], row['static_ratio'], errors), (0, None, []))

    def test_visual_choice_has_valid_anchors_and_is_still_pending_review(self):
        prior, edit = shot(relation='opening'), shot()
        transition(edit).update(kind='foreground_wipe', basis=['visual'],
                                instruction='立柱遮满画面时切，后镜向右离开立柱',
                                exit='门侧立柱遮满画面', entry='向右离开立柱露出院落')
        row, errors = self.derive([prior, edit])
        self.assertEqual(errors, [])
        ledger = vr.pending(row)
        self.assertEqual((ledger['connections'][0]['basis'], ledger['connections'][0]['status']), (['visual'], 'pending'))
        ledger['connections'][0].update(status='reviewed', basis=['gaze'], observation='前后画幅均有立柱覆盖')
        console = []
        vr.validate(SimpleNamespace(generic_review_reason=generic_review_reason), ledger, row, 'EP01_A',
                    lambda *error: console.append(error))
        self.assertEqual(console, [('CONNECTION_DESIGN_NOT_REVIEWED', 'EP01_A/shot02')])
        for change in ({'exit': '遮挡'}, {'kind': 'hard_cut'}, {'basis': [{'visual': 'yes'}]}):
            broken = copy.deepcopy(edit)
            transition(broken).update(change)
            self.assertEqual(self.derive([prior, broken])[1][0][0], 'CONNECTION_DESIGN_REQUIRED')

    def test_real_cut_compares_motion_across_segments_inside_episode(self):
        scope = {'episode': 1, 'previous_episode': '01'}
        previous = shot('truck', direction='right')
        self.assertEqual(self.adjacent(previous, shot('truck', direction='left'), **scope),
                         ['ADJACENT_SAME_MAIN_MOTION'])
        self.assertEqual(self.adjacent(shot('dolly_in'), shot('dolly_out'), **scope),
                         ['ADJACENT_SAME_MAIN_MOTION'])
        self.assertEqual(self.adjacent(previous, shot('truck', relation='continue'), **scope), [])
        self.assertEqual(self.adjacent(previous, shot('truck'), episode=2, previous_episode=1), [])
        self.assertEqual(self.adjacent(shot('fixed'), shot('fixed', optics='zoom', optics_direction='in'), **scope), [])

    def test_source_label_alone_never_creates_adjacency_exemption(self):
        previous, after = shot('truck'), shot('truck')
        previous['remake_binding'] = {'execution_mode': 'source_transfer'}
        after['remake_binding'] = {'execution_mode': 'source_transfer'}
        self.assertEqual(self.adjacent(previous, after), ['ADJACENT_SAME_MAIN_MOTION'])
        self.assertEqual(self.adjacent(previous, after, verified_transfer_pair=True), [])
        self.assertEqual(self.adjacent(previous, after, verified_transfer_pair=False),
                         ['ADJACENT_SAME_MAIN_MOTION'])

    def test_all_four_pair_mechanisms_match_the_actual_direction(self):
        for kind, body, direction in (('whip_pan', 'whip_pan', 'left'), ('slide', 'truck', 'right'),
                                      ('spin', 'roll', 'clockwise'), ('zoom', 'dolly_in', 'in')):
            with self.subTest(kind=kind):
                first, second = shot(body, direction=direction), shot(body, direction=direction)
                transition(second).update(kind=kind, basis=['visual'],
                    pair={'direction': direction, 'exit': '近处门框沿该方向完全遮过取景',
                          'entry': '同方向离开遮挡后露出窗边人物'})
                self.assertEqual(self.adjacent(first, second), [])
                transition(second)['pair']['direction'] = 'wrong'
                self.assertEqual(self.adjacent(first, second), ['TRANSITION_MOTION_PAIR_INVALID'])

    def test_motion_pair_is_specific_to_one_cut_and_matches_physical_direction(self):
        before = shot('whip_pan', direction='向右快速甩')
        after = shot('whip_pan', direction='right')
        transition(after).update(kind='whip_pan', basis=['visual'],
                                 instruction='向右甩到模糊最重的位置切入下一镜，落在窗边',
                                 exit='人物左甩离取景后背景沿拍向形成运动模糊',
                                 entry='延续模糊沿原方向见到窗边')
        transition(after)['pair'] = {'direction': 'right', 'exit': '外廊正在向右甩离并模糊',
                                     'entry': '入镜沿同方向模糊并落在窗边来客'}
        self.assertEqual(self.adjacent(before, after), [])
        self.assertEqual(self.adjacent(after, shot('whip_pan')), ['ADJACENT_SAME_MAIN_MOTION'])
        before['photography']['direction'] = 'left'
        self.assertEqual(self.adjacent(before, after), ['TRANSITION_MOTION_PAIR_INVALID'])
        before['photography']['direction'] = 'right'
        transition(after)['pair'] = ['right']
        self.assertEqual(self.adjacent(before, after), ['TRANSITION_MOTION_PAIR_INVALID'])


if __name__ == '__main__':
    unittest.main()
