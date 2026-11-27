"""Unplanned edits and label-only moving cuts; synthetic text, never media approval."""
import copy
import unittest
from pathlib import Path

from test_first_draft import inputs, d
import production_contract as pc
from workflow_contract import edit_transition, specific_transition
import test_blind_camera_validation as blind
frozen_r8_frame = blind.frozen_r8_frame


class TransitionConnectionTests(unittest.TestCase):
    def test_missing_and_stock_connections_remain_unplanned(self):
        for value in (None, '', '硬切', ' 切换至本镜设计取景。 ',
                      '承接当前状态',
                      '切镜至本镜取景，承接当前状态',
                      '切镜至本镜取景，承接同一次动作与已到达的位置。',
                      '切至本镜不同取景，承接前一状态，不重演已完成的动作。'):
            with self.subTest(value=value):
                self.assertFalse(specific_transition(value))
                self.assertEqual(edit_transition('cut', value), '转场待设计')
        value = '接前镜望向敞门的视线，切见门外访客；同句原声连续。'
        self.assertTrue(specific_transition(value))
        self.assertEqual(edit_transition('cut', value), value)
        self.assertTrue(specific_transition('承接当前状态，C1右掌撑地，切看栏杆锁扣。'))
        self.assertEqual(edit_transition('opening', '开篇'), '开篇')
        self.assertIn('延续前镜', edit_transition('continue', '延续当前摄影'))

    def test_compose_requires_authored_connection_and_does_not_fill_it(self):
        for value in (None, '', '切换至本镜设计取景'):
            p, r, b, n, plan = inputs()
            raw = plan['scenes'][0]['events'][1]['shots'][0]
            if value is None:
                raw.pop('transition')
            else:
                raw['transition'] = value
            before = copy.deepcopy(plan)
            with self.assertRaisesRegex(ValueError, 'DRAFT_TRANSITION_CONNECTION_REQUIRED'):
                d.compose(p, r, b, n, plan)
            self.assertEqual(plan, before)
        p, r, b, n, plan = inputs()
        self.assertEqual(len(d.compose(p, r, b, n, plan)['segments'][0]['shots']), 2)

    def test_prepare_exposes_pending_without_claiming_a_connection(self):
        p, r, b, n, plan = inputs()
        scene = plan['scenes'][0]
        raw = copy.deepcopy(scene['events'][1]['shots'][0])
        raw.pop('transition')
        items, problems = d.planning_items(r)
        self.assertEqual(problems, [])
        view = d.prepare_shot(raw, scene['initial_state'], n, items, scene,
                              units={u['id']: u for u in b['story_units']}, project=p)
        self.assertEqual(view['transition_attention']['status'], 'pending')
        self.assertEqual(view['visual_preview']['transition'], '转场待设计')

    def test_current_routes_validate_the_actual_cut_in_the_first_window_and_compose(self):
        for mode in ('generated/1', 'dialogue-only/1'):
            with self.subTest(mode=mode):
                project, resources, batch, names, plan = inputs()
                project['config']['speech_output'] = mode
                project['distinct_shot_contract'] = 'visible-cut/1'
                plan['input_sha256'] = d.input_subject(project, resources, batch, names)
                scene = plan['scenes'][0]
                opening_event, cut_event = scene['events']
                opening, cut = opening_event['shots'][0], cut_event['shots'][0]
                opening.pop('transition')
                opening['photography']['composition'] = ['Image1004正脸对着敞门']
                cut['photography'].update(body='fixed', composition=['Image1004左手和Prop3008屏幕'])
                opening['speech'][0]['window_end'] = .6
                for shot in (opening, cut):
                    shot.update(duration=1.4, action_seconds=.6)
                common = dict(project=project, root=Path(project['_path']).parent,
                              resources=resources, batch=batch, previous_graphic_frame=None)
                start = d.prepare_window([opening], scene['initial_state'], names, scene,
                    event=dict(opening_event, shots=[]), previous_camera=None, **common)['next']

                def cut_window():
                    return d.prepare_window([cut], start['current'], names, scene,
                        event=dict(cut_event, shots=[]), previous_camera=start['previous_camera'], **common)

                authored = cut.pop('transition')
                for value in (None, '硬切'):
                    if value is not None:
                        cut['transition'] = value
                    with self.assertRaisesRegex(ValueError, 'DRAFT_TRANSITION_CONNECTION_REQUIRED; s1 本事件第1镜'):
                        cut_window()
                    with self.assertRaisesRegex(ValueError, 'DRAFT_TRANSITION_CONNECTION_REQUIRED'):
                        d.compose(project, resources, batch, names, plan)

                cut['transition'] = authored
                self.assertEqual(cut_window()['views'][0]['visual_preview']['transition'], authored)
                composed = d.compose(project, resources, batch, names, plan)
                self.assertEqual(composed['segments'][0]['shots'][1]['transition'], authored)


class MovingCutTests(unittest.TestCase):
    setUp = blind.BlindCameraValidationTests.setUp
    tearDown = blind.BlindCameraValidationTests.tearDown
    check = blind.BlindCameraValidationTests.check
    def moving_pair(self):
        a, b = frozen_r8_frame(10), frozen_r8_frame(11)
        for shot in (a, b):
            shot['size'] = '近景'
            shot['photography'].update(body='dolly_in', direction='由门框前推至持纸的手',
                composition=['Image1038右手与纸张，门框在后景'])
            shot['transition'] = '从门框旁持纸的手切入纸张细节，手位保持。'
        b.update(size='特写', angle_key='new-display-label')
        a['angle_key'] = 'old-display-label'
        b['photography'].update(viewpoint_key='new-view-label', path_id='new-path-label')
        return a, b

    def test_moving_same_frame_is_not_a_cut_despite_new_labels(self):
        a, b = self.moving_pair()
        self.assertEqual(pc.physical_frame_signature(a), pc.physical_frame_signature(b))
        self.assertIn('ADJACENT_SAME_ANGLE_COMPOSITION', pc.adjacent_camera_errors(a, b))
        errors, report = self.check([a, b])
        self.assertIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE', errors)
        self.assertEqual(len(report['camera_units']), 1)
        self.assertEqual(report['camera_units'][0]['seconds'], 3.12)

    def test_real_distance_lens_view_or_path_change_remains_possible(self):
        for field, value in (('camera_distance_m', 1.2), ('lens_mm', 85),
                             ('camera_pos', '门内反侧')):
            with self.subTest(field=field):
                a, b = self.moving_pair()
                b['photography'][field] = value
                self.assertNotEqual(pc.physical_frame_signature(a), pc.physical_frame_signature(b))
                self.assertNotIn('ADJACENT_SAME_ANGLE_COMPOSITION', pc.adjacent_camera_errors(a, b))
                errors, _ = self.check([a, b])
                self.assertNotIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE', errors)

    def test_real_path_change_does_not_claim_a_new_observing_frame(self):
        for changes in ({'direction':'沿门框向右横移'},
                        {'body':'truck','direction':'沿门框向右横移'}):
            with self.subTest(changes=changes):
                a,b=self.moving_pair()
                b['photography'].update(changes)
                self.assertNotEqual(pc.physical_frame_signature(a),pc.physical_frame_signature(b))
                self.assertEqual(pc.framing_signature(a),pc.framing_signature(b))
                self.assertIn('ADJACENT_SAME_ANGLE_COMPOSITION',pc.adjacent_camera_errors(a,b))
                errors,_=self.check([a,b])
                self.assertNotIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',errors)

    def test_complete_real_change_is_not_overruled_by_a_stale_display_label(self):
        a, b = self.moving_pair()
        b['angle_key'] = a['angle_key']
        b['photography']['camera_distance_m'] = 1.2
        self.assertNotIn('ADJACENT_SAME_ANGLE_COMPOSITION', pc.adjacent_camera_errors(a, b))

    def test_unknown_fields_are_not_evidence_of_same_frame(self):
        a, b = self.moving_pair()
        for shot in (a, b):
            shot['photography']['camera_distance_m'] = None
        self.assertIsNone(pc.physical_frame_signature(a))
        self.assertIsNone(pc.physical_frame_signature(b))
        self.assertNotIn('ADJACENT_SAME_ANGLE_COMPOSITION', pc.adjacent_camera_errors(a, b))
        for field in ('body','optics','time_mode'):
            for value in (None,[],{},True):
                unknown=copy.deepcopy(a)
                unknown['photography'][field]=value
                self.assertIsNone(pc.physical_frame_signature(unknown))

    def test_time_presentation_alone_does_not_create_a_new_frame(self):
        a, b = self.moving_pair()
        b['photography']['time_mode'] = 'slow_motion'
        b['photography']['time_effect'] = {'kind':'freeze', 'hold_seconds':.2}
        self.assertEqual(pc.physical_frame_signature(a), pc.physical_frame_signature(b))
        errors, _ = self.check([a, b])
        self.assertIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE', errors)

    def test_continue_and_strict_source_keep_existing_adjacency_scope(self):
        a, b = self.moving_pair()
        b['photography']['relation'] = 'continue'
        self.assertEqual(pc.adjacent_camera_errors(a, b), [])
        b['photography']['relation'] = 'cut'
        b['remake_binding'] = {'execution_mode': 'source_transfer'}
        self.assertEqual(pc.adjacent_camera_errors(a, b), [])

    def test_all_formal_stages_reject_placeholder_for_ordinary_cut(self):
        a, b = self.moving_pair()
        b['photography']['camera_distance_m'] = 1.2
        b['transition'] = '切换至本镜设计取景'
        for stage in ('draft', 'delivery', 'pre_generate'):
            errors = []
            pc.validate_contract(self.project, {'segments':[{'id':'EP25_F','episode':'25',
                'shots':[a, b], 'continuation':{'use':False}}], 'story_units':[],
                'change_control':{'mode':'initial'}}, self.names, self.root, stage,
                lambda *args:None, lambda *args:errors.append(args[0]), lambda *args:None)
            self.assertIn('TRANSITION_CONNECTION_REQUIRED', errors)

    def test_missing_photography_stays_a_structured_error(self):
        a,_=self.moving_pair()
        a['photography']=None
        errors=[]
        pc.validate_contract(self.project,{'segments':[{'id':'EP25_F','episode':'25','shots':[a],
            'continuation':{'use':False}}],'story_units':[],'change_control':{'mode':'initial'}},
            self.names,self.root,'draft',lambda *args:None,
            lambda *args:errors.append(args[0]),lambda *args:None)
        self.assertIn('PHOTOGRAPHIC_UNIT_REQUIRED',errors)


if __name__ == '__main__':
    unittest.main()
