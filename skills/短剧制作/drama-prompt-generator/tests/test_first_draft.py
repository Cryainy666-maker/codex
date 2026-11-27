"""Synthetic construction controls, not human review or media evidence."""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import first_draft as d
import prompt_workflow as pw
from synthetic_intake import make as synthetic_intake

_SYNTHETIC_DIRS = []


def inputs():
    temp = tempfile.TemporaryDirectory(prefix='prompt-unit-')
    _SYNTHETIC_DIRS.append(temp)
    root = Path(temp.name)
    source = root / 'source.json'
    source.write_text('SYNTHETIC source; unit tests only.', encoding='utf-8')
    intake = synthetic_intake(source, 'synthetic-new-play', 'es')
    project = {'project_id': 'synthetic-new-play', 'workflow_contract_version': '1.6.7-a',
               'target_episodes': ['01'], '_path': str(root / 'project.json'),
               'workflow_intake': {'path': str(intake), 'sha256': pw.digest(intake)},
               'sources': {'script': {'path': str(source), 'sha256': pw.digest(source)}},
               'config': {'language': 'Español internacional', 'shot_min': 1.2, 'shot_max': 3, 'segment_max': 30}}
    names = {'a': {'name': 'Ana'}, 'b': {'name': 'Beto', 'direct_description': 'imageA 门外临时访客'}}
    resources = {'items': [
        {'id': 'room', 'code': 'Scene2007', 'name': '本剧房内', 'kind': 'scene', 'entity_id': 'room'},
        {'id': 'actor', 'code': 'Image1004', 'name': '安娜', 'kind': 'character', 'entity_id': 'a'},
        {'id': 'phone', 'code': 'Prop3008', 'name': '手机', 'kind': 'prop', 'entity_id': 'phone'}],
        'voice_routes': [{'id': 'v', 'entity_id': 'a', 'modes': ['dialogue', 'vo', 'os', 'offscreen'],
                          'state': 'pending', 'description': '本人自然中音'}]}
    batch = {'story_units': [
        {'id': 'u1', 'episode': '01', 'type': 'dialogue', 'speaker': 'a', 'text': 'Sí. Estoy aquí.'},
        {'id': 'u2', 'episode': '01', 'type': 'action', 'speaker': '', 'text': 'La pantalla dice: Confirmo, Ana.'}],
        'segments': [], 'reviews': {}}
    photo = {'body': 'fixed', 'optics': 'none', 'time_mode': 'normal', 'relation': 'opening',
             'camera_pos': '房内门侧', 'camera_angle': '平视', 'camera_height_m': 1.3,
             'camera_distance_m': 3, 'lens_mm': 50, 'aperture': 4, 'dof': '中景深',
             'composition': ['Image1004半身与敞门同框']}
    shot = {'duration': 2.4, 'purpose': '回应门外访客后关门', 'picture': 'Image1004说话后关门。', 'sfx': '门合上声',
            'transition': '开篇：Image1004在敞门内侧回应门外访客。',
            'size': '中景', 'visible_ids': ['a'], 'visibility': {'partial_ids': [], 'offscreen_ids': ['b'], 'mouth_visible_ids': ['a']},
            'resource_ids': ['actor'], 'photography': photo,
            'speech': [{'unit_id': 'u1', 'start': 0, 'end': 14, 'window_start': .1, 'window_end': 2.1,
                        'voice_id': 'v', 'performance': '自然短答，随后平静说明'}],
            'changes': {'a': {'space': 'Image1004站在已关门的内侧。', 'hands': 'Image1004右掌抵住关闭的门板。'}},
            'action_phases': [{'id': 'door_close', 'phase': 'completed'}], 'action_seconds': 2.2}
    shot['speech'][0]['end'] = len(batch['story_units'][0]['text'])
    second = copy.deepcopy(shot)
    second.update(purpose='查看原消息', picture='Image1004左手举手机查看。', sfx='无', speech=[], changes={}, action_phases=[],
                  action_ids=['u2'], source_literal_spans=[{'unit_id': 'u2', 'start': 18, 'end': len(batch['story_units'][1]['text']), 'label': '屏幕原字'}])
    second['size'] = '特写'
    second['transition'] = '门合上后切到Image1004左手的手机屏幕，右掌仍抵住门板。'
    second['photography'].update(relation='cut', body='dolly_in', camera_pos='手机斜上方', camera_angle='俯视', camera_height_m=1.2,
                                camera_distance_m=1.1, lens_mm=85, composition=['Image1004左手和Prop3008屏幕，脸画外'])
    second['resource_ids'] = ['actor', 'phone']; second['visibility']['partial_ids'] = ['a']; second['visibility']['mouth_visible_ids'] = []
    plan = {'project_id': project['project_id'], 'construction_contract': d.CONSTRUCTION_CONTRACT,
            'input_sha256': d.input_subject(project, resources, batch, names),
            'scenes': [{'id': 's1', 'episode': '01', 'source_ids': ['u1', 'u2'], 'basis': '当前原场次在门内发生。',
                        'environment': {'kind': 'scene', 'resource_id': 'room', 'basis': '源场对应'},
                        'description': '木门旁有窗；白天自然光。', 'soundscape': '门内近声清楚，门外声音保留距离。',
                        'initial_state': {'a': {'space': 'Image1004站在敞门内侧。', 'hands': 'Image1004右掌扶门、左手持手机。'},
                                          'b': {'space': 'imageA站在门外。'}},
                        'events': [{'unit_ids': ['u1'], 'shots': [shot]}, {'unit_ids': ['u2'], 'shots': [second]}]}]}
    return project, resources, batch, names, plan


class ForwardDraftTests(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()

    def compose(self):
        return d.compose(self.p, self.r, self.b, self.n, self.plan)

    def shot(self, index=0):
        return self.plan['scenes'][0]['events'][index]['shots'][0]

    def test_continue_cannot_change_frame_or_exceed_current_chain_cap(self):
        self.shot(1)['photography']['relation'] = 'continue'
        with self.assertRaisesRegex(ValueError, 'CAMERA_CONTINUATION'): self.compose()
        self.shot(1)['photography'] = copy.deepcopy(self.shot()['photography'])
        self.shot(1)['photography']['relation'] = 'continue'
        self.shot(1)['size'] = self.shot()['size']
        self.p['config'].update(segment_max=3, camera_policy={'max_seconds': 3})
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        with self.assertRaisesRegex(ValueError, 'CONTINUOUS_CAMERA_UNIT_TOO_LONG'): self.compose()
        self.p['config']['camera_policy']['max_seconds'] = 4.8
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        with self.assertRaisesRegex(ValueError, 'CONTINUOUS_CAMERA_UNIT_TOO_LONG'): self.compose()

    def test_planned_action_requires_explicit_budget(self):
        self.shot(1).pop('action_seconds')
        with self.assertRaisesRegex(ValueError, 'ACTION_SECONDS_REQUIRED'): self.compose()

    def test_declared_event_order_cannot_hide_reversed_actual_shots(self):
        a, b = self.shot(), self.shot(1)
        a['photography']['relation'] = 'cut'; b['photography']['relation'] = 'opening'
        self.plan['scenes'][0]['events'] = [{'unit_ids': ['u1', 'u2'], 'shots': [b, a]}]
        with self.assertRaisesRegex(ValueError, 'ACTUAL_SOURCE_ONSET_ORDER'): self.compose()

    def test_source_action_can_continue_after_first_onset_with_later_voice(self):
        self.b['story_units'].reverse()
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        a, b = self.shot(), self.shot(1)
        a['photography']['relation'] = 'cut'; b['photography']['relation'] = 'opening'
        a['action_ids'] = ['u2']
        self.plan['scenes'][0]['events'] = [{'unit_ids': ['u2', 'u1'], 'shots': [b, a]}]
        self.assertEqual(len(self.compose()['segments'][0]['shots']), 2)

    def test_unbound_codes_in_picture_and_headers_reject(self):
        for field in ('picture', 'performance', 'soundscape', 'description'):
            with self.subTest(field=field):
                p, r, b, n, plan = inputs()
                scene = plan['scenes'][0]
                if field == 'picture': scene['events'][1]['shots'][0][field] = 'Image9999举起Prop3999。'
                elif field == 'performance': scene['events'][0]['shots'][0]['speech'][0][field] = 'Audio9999平静说出'
                else: scene[field] = 'Scene2999环境'
                with self.assertRaisesRegex(ValueError, 'CODE'): d.compose(p, r, b, n, plan)

    def test_camera_exception_needs_current_file_and_preserves_legitimate_allowance(self):
        self.shot(1)['photography'] = copy.deepcopy(self.shot()['photography'])
        self.shot(1)['photography']['relation'] = 'continue'
        self.shot(1)['size'] = self.shot()['size']
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'synthetic_exception.txt'
            source.write_text('SYNTHETIC explicit scope only; no actual user exception.', encoding='utf-8')
            self.p['config']['camera_policy'] = {'max_seconds': 3, 'exceptions': [{
                'project_id': self.p['project_id'], 'unit_id': 'draft_0001', 'max_seconds': 4.8,
                'targets': ['EP01_A/shot01', 'EP01_A/shot02'], 'reason': 'Synthetic allowed exception',
                'source': {'path': str(source), 'sha256': hashlib.sha256(source.read_bytes()).hexdigest()}}]}
            self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
            with self.assertRaisesRegex(ValueError, 'CONTINUOUS_CAMERA_UNIT_TOO_LONG'): self.compose()
            source.write_text('changed', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'SOURCE_MISSING_OR_CHANGED'): self.compose()

    def test_source_literal_survives_actual_renderer(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'names.json').write_text(json.dumps(self.n, ensure_ascii=False), encoding='utf-8')
            self.p['_path'] = str(Path(folder) / 'project.json')
            self.p['sources']['names'] = {'path': 'names.json'}
            self.p['config']['fixed_opening'] = '现代写实；9:16。'
            self.r['voice_routes'][0].update(code='Audio1001', description='年轻女性，中声区', resource_id=None)
            for item in self.r['items']:
                item.update(file=None, selection='candidate', state_id='source', version='synthetic', usage=[])
            self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
            result = self.compose()
            rendered = pw.render_segment(self.p, self.r, result, result['segments'][0])
            self.assertIn('Confirmo, Ana.', rendered)
            self.assertNotIn('Confirmo, Image1004.', rendered)
            self.assertIn('场景与站位：', rendered)

    def test_vo_transition_below_minimum_is_legal_without_visible_actor(self):
        self.b['story_units'][0]['type'] = 'vo'
        sh = self.shot()
        sh.update(visible_ids=[], visibility={'partial_ids': [], 'offscreen_ids': ['a', 'b'], 'mouth_visible_ids': []},
                  duration=1.1, empty_purpose='transition', action_phases=[], action_seconds=.8, changes={})
        sh['resource_ids'] = []; sh['context_resource_ids'] = ['actor']
        sh['photography']['composition'] = ['房内木门与窗光，无人入画']
        sh['speech'][0].update(window_start=.1, window_end=1.0)
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        self.assertEqual(self.compose()['segments'][0]['shots'][0]['duration'], 1.1)

    def test_state_is_applied_before_next_shot_and_hands_stay_out_of_space(self):
        result = self.compose(); a, b = result['segments'][0]['shots']
        self.assertIn('敞门', a['space']); self.assertIn('已关门', b['space'])
        self.assertNotIn('右掌', b['space']); self.assertIn('右掌抵住关闭', b['picture'])
        self.assertNotIn('关门。', result['segments'][0]['continuation']['state'])

    def test_explicit_visible_person_is_not_removed_by_missing_code_in_picture(self):
        self.shot()['picture'] = '母亲关门后站住。'
        self.assertEqual(self.compose()['segments'][0]['shots'][0]['visible_ids'], ['a'])

    def test_low_camera_and_direction_are_explicit_not_human_defaults(self):
        self.shot()['photography'].update(camera_height_m=.18, camera_angle='低位斜仰')
        self.assertEqual(self.compose()['segments'][0]['shots'][0]['photography']['camera_height_m'], .18)
        del self.shot()['photography']['camera_height_m']
        with self.assertRaisesRegex(ValueError, 'EXPLICIT_CAMERA'): self.compose()

    def test_pan_missing_direction_rejected_before_candidate(self):
        self.shot()['photography']['body'] = 'pan'
        with self.assertRaisesRegex(ValueError, 'DIRECTION_REQUIRED'): self.compose()
        self.shot()['photography']['direction'] = '从门板向左摇至Image1004侧脸'
        self.assertIn('向左', self.compose()['segments'][0]['shots'][0]['camera'])

    def test_no_duration_clamp_or_word_count_timing(self):
        self.shot()['action_seconds'] = 4.2
        with self.assertRaisesRegex(ValueError, 'ACTION_TIME_OVERFLOW'): self.compose()
        self.shot()['action_seconds'] = 1.7; self.shot()['duration'] = 3
        self.assertEqual(self.compose()['segments'][0]['shots'][0]['duration'], 3)

    def test_explicit_empty_delta_and_source_literal_are_supported(self):
        result = self.compose(); sh = result['segments'][0]['shots'][1]
        text = self.b['story_units'][1]['text'][18:]
        self.assertIn(text, sh['picture']); self.assertEqual(sh['state_facts']['start'], sh['state_facts']['end'])
        del self.shot(1)['changes']
        with self.assertRaisesRegex(ValueError, 'EXPLICIT_STATE_DELTA'): self.compose()

    def test_stale_scene_state_requires_source_reset(self):
        scene2 = copy.deepcopy(self.plan['scenes'][0]); scene2['id'] = 's2'
        self.plan['scenes'][0]['events'] = self.plan['scenes'][0]['events'][:1]
        scene2['events'] = scene2['events'][1:]; self.plan['scenes'].append(scene2)
        with self.assertRaisesRegex(ValueError, 'RESET_NEEDS_SOURCE'): self.compose()
        scene2['reset'] = True; scene2['basis'] = '原源明确回到关门前的有源回忆。'
        scene2['events'][0]['shots'][0]['transition'] = '切回关门前的回忆，门仍敞开。'
        self.assertIn('敞门', self.compose()['segments'][0]['shots'][1]['space'])

    def test_completed_action_does_not_restart_after_intervening_shots(self):
        event = self.plan['scenes'][0]['events'][1]
        silent = copy.deepcopy(self.shot(1)); silent['action_ids'] = []; silent['source_literal_spans'] = []
        silent['photography']['camera_distance_m'] = 1.5
        silent['photography']['body'] = 'fixed'; silent['size'] = '近景'
        silent['photography']['camera_pos'] = '关闭门框侧方'
        silent['photography']['composition'] = ['Image1004右掌与闭合门沿']
        silent['action_phases'] = [{'id': 'door_close', 'phase': 'start'}]
        event['shots'].append(silent)
        with self.assertRaisesRegex(ValueError, 'COMPLETED_ACTION_RESTART'): self.compose()
        silent['action_phases'][0]['restart_basis'] = '原源另一次关门，不作为同一次动作。'
        self.assertEqual(len(self.compose()['segments'][0]['shots']), 3)

    def test_source_voice_span_order_not_even_word_split(self):
        sh = self.shot(); second = copy.deepcopy(sh)
        sh['speech'][0]['end'] = 4; second['speech'][0]['start'] = 4
        second['photography'].update(relation='cut', body='fixed', optics='rack_focus',
                                    focus_from='门板', focus_to='Image1004侧脸', camera_pos='门内另一侧')
        second['size'] = '近景'
        second['changes'] = {}; second['action_phases'] = []
        self.plan['scenes'][0]['events'][0]['shots'].append(second)
        self.assertEqual(len(self.compose()['segments'][0]['shots']), 3)
        second['speech'][0]['start'] = 5
        with self.assertRaisesRegex(ValueError, 'GAP_REPEAT_OR_ORDER'): self.compose()

    def test_full_sentence_split_accepted_but_tail_words_rejected(self):
        self.p['config']['segment_max'] = 3
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        sh = self.shot(); second = copy.deepcopy(sh)
        sh['speech'][0]['end'] = 4; second['speech'][0]['start'] = 4
        second['photography'].update(relation='cut', optics='rack_focus', focus_from='门板',
                                    focus_to='Image1004侧脸', camera_pos='门内另一侧')
        second['size'] = '近景'
        second['changes'] = {}; second['action_phases'] = []
        self.plan['scenes'][0]['events'].insert(1, {'unit_ids': ['u1'], 'shots': [second]})
        self.assertEqual(len(self.compose()['segments']), 3)
        sh['speech'][0]['end'] = 7; second['speech'][0]['start'] = 7
        with self.assertRaisesRegex(ValueError, 'SENTENCE_ATOM_EXCEEDS_SEGMENT'): self.compose()

    def test_voice_identity_and_modes_are_not_inferred_from_face(self):
        self.r['voice_routes'][0]['entity_id'] = 'b'
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        with self.assertRaisesRegex(ValueError, 'VOICE_ROUTE'): self.compose()

    def test_same_shot_overlap_reverse_and_containment_reject_before_writing(self):
        for windows in ([(0,1),(.5,.9)],[(1,2),(0,.5)],[(0,2),(.5,1)]):
            with self.subTest(windows=windows):
                p,r,b,n,plan=inputs();shot=plan['scenes'][0]['events'][0]['shots'][0]
                seed=copy.deepcopy(shot['speech'][0]);length=len(b['story_units'][0]['text'])
                shot['speech']=[dict(seed,start=a,end=z,window_start=wa,window_end=wb)
                    for (a,z),(wa,wb) in zip([(0,4),(4,length)],windows)]
                original=copy.deepcopy((p,r,b,n,plan))
                with self.assertRaisesRegex(ValueError,'DRAFT_SPEECH_WINDOW'):d.compose(p,r,b,n,plan)
                self.assertEqual((p,r,b,n,plan),original)

    def test_window_sequence_is_shared_by_people_and_resets_at_each_actual_shot(self):
        self.b['story_units'].insert(1,{'id':'other','episode':'01','type':'offscreen','speaker':'b','text':'Estoy aquí.'})
        self.r['voice_routes'].append({'id':'v_b','entity_id':'b','modes':['offscreen'],'description':'临时访客本人自然中声'})
        scene=self.plan['scenes'][0];scene['source_ids'].insert(1,'other')
        event=scene['events'][0];event['unit_ids'].append('other')
        seed=copy.deepcopy(self.shot()['speech'][0])
        first=dict(seed,start=0,end=len(self.b['story_units'][0]['text']),window_start=0,window_end=1.2)
        other=dict(seed,unit_id='other',start=0,end=11,voice_id='v_b',window_start=1.2,window_end=2.4)
        self.shot()['speech']=[first,other]
        self.b['story_units'].append({'id':'after_action','episode':'01','type':'dialogue','speaker':'a','text':'Sí.'})
        scene['source_ids'].append('after_action');scene['events'][1]['unit_ids'].append('after_action')
        self.shot(1)['speech']=[dict(seed,unit_id='after_action',start=0,end=3,window_start=0,window_end=1)]
        self.plan['input_sha256']=d.input_subject(self.p,self.r,self.b,self.n)
        result=self.compose()
        self.assertEqual([x['voice_id'] for x in result['segments'][0]['shots'][0]['speech']],['v','v_b'])
        other['window_start']=.5
        with self.assertRaisesRegex(ValueError,'DRAFT_SPEECH_WINDOW'):self.compose()

    def test_voice_diagnostic_precedes_overlapping_window_error(self):
        for defect,code in [('route','DRAFT_VOICE_ROUTE'),('owner','DRAFT_VOICE_CODE_WRONG_OWNER'),
                            ('description','DRAFT_VOICE_DESCRIPTION_REQUIRED')]:
            with self.subTest(defect=defect):
                p,r,b,n,plan=inputs();shot=plan['scenes'][0]['events'][0]['shots'][0]
                seed=copy.deepcopy(shot['speech'][0]);length=len(b['story_units'][0]['text'])
                bad=dict(r['voice_routes'][0],id='bad')
                r['voice_routes'].append(bad)
                if defect=='route':bad['entity_id']='b'
                elif defect=='owner':
                    bad['code']='Audio1009'
                    r['items'].append({'id':'bad_audio','entity_id':'b','kind':'audio','code':'Audio1009'})
                else:bad['description']=' '
                shot['speech']=[dict(seed,start=0,end=4,window_start=0,window_end=1),
                    dict(seed,start=4,end=length,window_start=.5,window_end=.9,voice_id='bad')]
                plan['input_sha256']=d.input_subject(p,r,b,n)
                with self.assertRaisesRegex(ValueError,code):d.compose(p,r,b,n,plan)

    def test_offscreen_dialogue_and_vo_and_os_remain_valid_individually(self):
        for mode in ('offscreen', 'vo', 'os'):
            with self.subTest(mode=mode):
                p, r, b, n, plan = inputs(); b['story_units'][0]['type'] = mode
                plan['input_sha256'] = d.input_subject(p, r, b, n)
                self.assertEqual(d.compose(p, r, b, n, plan)['segments'][0]['shots'][0]['speech'][0]['voice_id'], 'v')

    def test_wrong_project_or_changed_inputs_refuse_without_mutating(self):
        before = copy.deepcopy((self.p, self.r, self.b, self.n, self.plan))
        self.plan['project_id'] = 'other-play'
        with self.assertRaisesRegex(ValueError, 'INPUT_CHANGED'): self.compose()
        self.assertEqual((self.p, self.r, self.b, self.n), before[:4])
        self.plan = before[4]; self.r['items'][0]['code'] = 'Scene2999'
        with self.assertRaisesRegex(ValueError, 'INPUT_CHANGED'): self.compose()

    def test_same_camera_with_renamed_label_not_a_cut(self):
        self.shot(1)['photography'] = copy.deepcopy(self.shot()['photography'])
        self.shot(1)['photography'].update(relation='cut', viewpoint_key='a different label')
        self.shot(1)['size'] = self.shot()['size']
        with self.assertRaisesRegex(ValueError, 'NO_PHYSICAL_CUT'): self.compose()

    def test_scene_code_is_derived_from_resource_not_written_description(self):
        self.assertTrue(self.compose()['segments'][0]['global_scene'].startswith('Scene2007｜'))
        self.plan['scenes'][0]['description'] = 'Scene2007不是当前图'
        with self.assertRaisesRegex(ValueError, 'NO_MANUAL_CODES'): self.compose()

    def test_normal_short_reply_not_rejected_and_pending_not_approved(self):
        self.b['story_units'][0]['text'] = 'Sí.'; self.shot()['speech'][0]['end'] = 3
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        result = self.compose()
        self.assertEqual(result['reviews'], {}); self.assertEqual(result['appearances']['status'], 'pending')
        self.assertEqual(self.r['voice_routes'][0]['state'], 'pending')

    def test_existing_draft_is_not_silently_replaced(self):
        self.b['segments'] = [{'id': 'old'}]
        with self.assertRaisesRegex(ValueError, 'REQUIRES_EMPTY_BATCH'): self.compose()

    def test_action_event_order_is_not_hidden_by_complete_id_set(self):
        self.plan['scenes'][0]['events'].reverse()
        self.shot()['photography']['relation'] = 'opening'
        self.shot(1)['photography']['relation'] = 'cut'
        with self.assertRaisesRegex(ValueError, 'ACTUAL_SOURCE_ONSET_ORDER'): self.compose()

    def test_duplicate_visible_or_unknown_person_rejected(self):
        self.shot()['visible_ids'] = ['a', 'a']
        with self.assertRaisesRegex(ValueError, 'VISIBLE_IDENTITY_INVALID'): self.compose()

    def test_second_opening_and_unused_tail_target_are_not_silent(self):
        self.shot(1)['photography']['relation'] = 'opening'
        with self.assertRaisesRegex(ValueError, 'OPENING_RELATION_WRONG'): self.compose()
        self.shot(1)['photography']['relation'] = 'cut'
        self.plan['continuations'] = {'EP99_Z': {'use': True}}
        with self.assertRaisesRegex(ValueError, 'UNKNOWN_CONTINUATION'): self.compose()

    def test_repeated_call_is_deterministic_and_inputs_unchanged(self):
        before = copy.deepcopy((self.p, self.r, self.b, self.n, self.plan))
        self.assertEqual(self.compose(), self.compose())
        self.assertEqual((self.p, self.r, self.b, self.n, self.plan), before)


class FormalPrepareVoiceTests(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()

    def prepare(self, *, formal=True, window=False):
        scene = self.plan['scenes'][0]
        raw = scene['events'][0]['shots'][0]
        event = dict(scene['events'][0], shots=[])
        if window:
            return d.prepare_window([raw], scene['initial_state'], self.n, scene,
                project=self.p, root=Path.cwd(), resources=self.r, batch=self.b,
                event=event, previous_camera=None, previous_graphic_frame=None)
        items, problems = d.planning_items(self.r)
        self.assertFalse(problems)
        kwargs = dict(units={u['id']: u for u in self.b['story_units']},
                      project=self.p, previous_camera=None)
        if formal:
            kwargs.update(event=event, resources=self.r)
        return d.prepare_shot(raw, scene['initial_state'], self.n, items, scene, **kwargs)

    def test_missing_unknown_and_wrong_identity_or_mode_reject_at_formal_prepare(self):
        for defect in ('missing', 'unknown', 'identity', 'mode'):
            with self.subTest(defect=defect):
                self.setUp()
                speech = self.plan['scenes'][0]['events'][0]['shots'][0]['speech'][0]
                if defect == 'missing': speech.pop('voice_id')
                elif defect == 'unknown': speech['voice_id'] = 'other-project-voice'
                elif defect == 'identity': self.r['voice_routes'][0]['entity_id'] = 'b'
                else: self.r['voice_routes'][0]['modes'] = ['os']
                before = copy.deepcopy((self.p, self.r, self.b, self.n, self.plan))
                with self.assertRaisesRegex(ValueError, 'DRAFT_VOICE_ROUTE'):
                    self.prepare()
                self.assertEqual((self.p, self.r, self.b, self.n, self.plan), before)

    def test_wrong_audio_owner_and_missing_description_reject_before_adoption(self):
        for defect, expected in (('owner', 'DRAFT_VOICE_CODE_WRONG_OWNER'),
                                 ('description', 'DRAFT_VOICE_DESCRIPTION_REQUIRED')):
            with self.subTest(defect=defect):
                self.setUp()
                route = self.r['voice_routes'][0]
                if defect == 'owner':
                    route['code'] = 'Audio1009'
                    self.r['items'].append({'id': 'wrong_audio', 'kind': 'audio',
                                           'entity_id': 'b', 'code': 'Audio1009'})
                else: route['description'] = ' '
                with self.assertRaisesRegex(ValueError, expected):
                    self.prepare()

    def test_actual_window_refuses_missing_voice_without_changing_writer_inputs(self):
        self.plan['scenes'][0]['events'][0]['shots'][0]['speech'][0].pop('voice_id')
        before = copy.deepcopy((self.p, self.r, self.b, self.n, self.plan))
        with self.assertRaisesRegex(ValueError, 'DRAFT_VOICE_ROUTE'):
            self.prepare(window=True)
        self.assertEqual((self.p, self.r, self.b, self.n, self.plan), before)

    def test_four_modes_and_audio_reference_do_not_probe_files(self):
        for mode in ('dialogue', 'offscreen', 'vo', 'os'):
            with self.subTest(mode=mode):
                self.setUp()
                self.b['story_units'][0]['type'] = mode
                self.r['voice_routes'][0].update(code='Audio1001', resource_id=None)
                self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
                is_file = Path.is_file
                def without_media_probe(path):
                    if path.suffix.lower() in ('.wav', '.mp3', '.m4a', '.aac', '.flac', '.ogg'):
                        raise AssertionError('no media probing')
                    return is_file(path)
                with mock.patch.object(Path, 'is_file', autospec=True, side_effect=without_media_probe):
                    self.assertEqual(self.prepare()['speech'][0]['voice_id'], 'v')
                    self.assertEqual(d.compose(self.p, self.r, self.b, self.n, self.plan)
                                     ['segments'][0]['shots'][0]['speech'][0]['voice_id'], 'v')

    def test_unused_bad_routes_and_silent_shot_do_not_gain_voice_requirements(self):
        self.r['voice_routes'].append({'id': 'unused', 'entity_id': 'foreign', 'modes': [], 'description': ''})
        self.prepare()
        self.r['voice_routes'] = []
        self.plan['scenes'][0]['events'][0]['shots'][0]['speech'] = []
        self.assertEqual(self.prepare()['speech'], [])

    def test_old_low_level_preview_without_resources_keeps_its_scope(self):
        self.plan['scenes'][0]['events'][0]['shots'][0]['speech'][0].pop('voice_id')
        self.assertNotIn('voice_id', self.prepare(formal=False)['speech'][0])

    def test_source_and_duration_diagnostics_still_precede_voice_binding(self):
        raw = self.plan['scenes'][0]['events'][0]['shots'][0]
        raw['speech'][0].pop('voice_id')
        raw['speech'][0]['unit_id'] = 'unknown-source'
        with self.assertRaisesRegex(ValueError, 'DRAFT_SPEECH_SOURCE_SPAN'):
            self.prepare()
        raw['speech'][0]['unit_id'] = 'u1'
        raw['duration'] = 99
        with self.assertRaisesRegex(ValueError, 'DRAFT_DURATION_OUTSIDE_LIMITS'):
            self.prepare()

    def test_single_segment_voice_description_remains_legal(self):
        self.b['coarse_segments'] = [{'id': 'one', 'episode': '01', 'people': ['a', 'b'],
                                      'basis': '本合成场次的两人仅在这个粗段出现'}]
        self.b['appearances'] = d.appearance_template(self.p, self.b)
        self.b['appearances'].update(status='reviewed', reviewer='synthetic fixture',
            coverage='full_adopted_script', basis='合成输入全范围只有本场次一段，两人的盘点与之相符')
        for row in self.b['appearances']['entities']:
            row['basis'] = '合成当前唯一粗段明确包含此人物，未请求独立个人文件'
        self.r['voice_routes'][0].update(state='described', design={'mode': 'description_only'})
        self.assertEqual(d.appearance_classification_readiness(self.p, self.b, self.n), [])
        self.assertEqual(self.prepare(window=True)['views'][0]['speech'][0]['voice_id'], 'v')

    def test_ready_single_segment_classification_still_refuses_personal_sample_requests(self):
        self.test_single_segment_voice_description_remains_legal()
        baseline = copy.deepcopy(self.r['voice_routes'][0])
        for defect, expected in (('pending', 'SINGLE_SEGMENT_VOICE_DESCRIPTION_ONLY'),
                                 ('sample', 'SINGLE_SEGMENT_VOICE_MUST_NOT_REQUEST_SAMPLE')):
            with self.subTest(defect=defect):
                self.r['voice_routes'][0] = copy.deepcopy(baseline)
                if defect == 'pending': self.r['voice_routes'][0]['state'] = 'pending'
                else: self.r['voice_routes'][0]['design']['sample_lines'] = ['Sí.', 'Estoy aquí.']
                self.assertEqual(d.appearance_classification_readiness(self.p, self.b, self.n), [])
                before = copy.deepcopy((self.r, self.b, self.plan))
                with self.assertRaisesRegex(ValueError, expected):
                    self.prepare(window=True)
                self.assertEqual((self.r, self.b, self.plan), before)


class SpeechLiteralLocatorTests(unittest.TestCase):
    def unit(self, spoken='Sí. Estoy aquí.', mode='dialogue'):
        return {'id': 'literal-current-source', 'type': mode, 'text': spoken}

    def test_observed_sentence_selection_derives_end_without_manual_counts(self):
        unit = self.unit('La infección ha afectado al sistema nervioso. No responde al tratamiento. La eutanasia es la opción más compasiva.')
        before = copy.deepcopy(unit)
        fragments = ['La infección ha afectado al sistema nervioso. ',
                     'No responde al tratamiento. ', 'La eutanasia es la opción más compasiva.']
        cursor, spans = 0, []
        for fragment in fragments:
            span = d.prepare_speech_span(unit, fragment, start=cursor)
            spans.append((span['start'], span['end']))
            cursor = span['end']
        self.assertEqual(spans, [(0, 46), (46, 74), (74, 114)])
        self.assertEqual(unit, before)

    def test_wrong_cursor_cannot_search_ahead_to_intended_sentence(self):
        unit = self.unit('La infección ha afectado al sistema nervioso. No responde al tratamiento. La eutanasia es la opción más compasiva.')
        with self.assertRaisesRegex(ValueError, 'DRAFT_SPEECH_LITERAL_MISMATCH'):
            d.prepare_speech_span(unit, 'No responde al tratamiento. ', start=44)

    def test_complete_short_answer_and_all_four_modes(self):
        for mode in ('dialogue', 'vo', 'os', 'offscreen'):
            with self.subTest(mode=mode):
                self.assertEqual(d.prepare_speech_span(self.unit(mode=mode), 'Sí.', start=0),
                                 {'unit_id': 'literal-current-source', 'start': 0, 'end': 3})

    def test_repeated_words_use_explicit_source_position(self):
        unit = self.unit('No. No.')
        self.assertEqual(d.prepare_speech_span(unit, 'No. ', start=0)['end'], 4)
        self.assertEqual(d.prepare_speech_span(unit, 'No.', start=4)['end'], 7)
        with self.assertRaisesRegex(ValueError, 'DRAFT_SPEECH_LITERAL_MISMATCH'):
            d.prepare_speech_span(unit, 'No.', start=3)

    def test_source_codepoints_and_punctuation_are_preserved(self):
        unit = self.unit('Si\u0301. “L’été”.')
        self.assertEqual(d.prepare_speech_span(unit, 'Si\u0301. ', start=0)['end'], 5)
        self.assertEqual(d.prepare_speech_span(unit, '“L’été”.', start=5)['end'], 13)
        with self.assertRaisesRegex(ValueError, 'DRAFT_SPEECH_LITERAL_MISMATCH'):
            d.prepare_speech_span(unit, 'Sí. ', start=0)

    def test_wrong_spelling_and_space_are_not_repaired(self):
        unit = self.unit()
        for fragment in ('Si.', 'sí.', ' Sí.', 'Sí.  Estoy aquí.', 'Missing'):
            with self.subTest(fragment=fragment), self.assertRaisesRegex(ValueError, 'DRAFT_SPEECH_LITERAL_MISMATCH'):
                d.prepare_speech_span(unit, fragment, start=0)

    def test_start_is_explicit_and_not_coerced(self):
        with self.assertRaises(TypeError):
            d.prepare_speech_span(self.unit(), 'Sí.')
        for start in (None, False, True, 0.0, '0', -1, 99):
            with self.subTest(start=start), self.assertRaisesRegex(ValueError, 'DRAFT_SPEECH_LITERAL_START'):
                d.prepare_speech_span(self.unit(), 'Sí.', start=start)

    def test_empty_or_nontext_fragment_does_not_create_speech(self):
        for fragment in ('', '  ', None, 3):
            with self.subTest(fragment=fragment), self.assertRaisesRegex(ValueError, 'DRAFT_SPEECH_LITERAL_REQUIRED'):
                d.prepare_speech_span(self.unit(), fragment, start=0)

    def test_only_current_speech_unit_with_id_and_text_is_accepted(self):
        for unit in (None, [], {}, self.unit(mode='action'),
                     {'id': '', 'type': 'dialogue', 'text': 'Sí.'},
                     {'id': 'u', 'type': 'vo', 'text': 3}):
            with self.subTest(unit=unit), self.assertRaisesRegex(ValueError, 'DRAFT_SPEECH_LITERAL_SOURCE'):
                d.prepare_speech_span(unit, 'Sí.', start=0)

    def test_intentional_contiguous_word_internal_selection_is_not_banned(self):
        unit = self.unit('tratamiento.')
        first = d.prepare_speech_span(unit, 'tratamient', start=0)
        last = d.prepare_speech_span(unit, 'o.', start=first['end'])
        self.assertEqual((first['end'], last['end']), (10, 12))
        self.assertEqual(set(first), {'unit_id', 'start', 'end'})

    def test_existing_numeric_raw_and_output_remain_identical(self):
        p, r, b, n, plan = inputs()
        old = d.compose(p, r, b, n, plan)
        replacement = d.prepare_speech_span(b['story_units'][0], b['story_units'][0]['text'], start=0)
        plan['scenes'][0]['events'][0]['shots'][0]['speech'][0].update(replacement)
        self.assertEqual(d.compose(p, r, b, n, plan), old)

    def test_actual_authoring_template_executes_the_shared_locator(self):
        guide = (Path(__file__).resolve().parents[1] / 'assets' / 'write-plan.md').read_text(encoding='utf-8')
        code = guide.split('# speech-literal: exact current source selection, no timing or cut defaults', 1)[1].split('```', 1)[0]
        unit = self.unit()
        namespace = dict(units={unit['id']: unit}, unit_id=unit['id'], source_fragment='Sí.',
                         source_start=0, voice_id='current-person-dialogue',
                         window_start=.1, window_end=1.4, performance='自然短答')
        exec(code, namespace)
        self.assertEqual(namespace['speech_row'], dict(unit_id=unit['id'], start=0, end=3,
                         voice_id='current-person-dialogue', window_start=.1, window_end=1.4,
                         performance='自然短答'))

    def test_literal_rows_reach_actual_window_preparation(self):
        p, r, b, n, plan = inputs()
        scene = plan['scenes'][0]
        unit = b['story_units'][0]
        unit['text'] = 'La infección ha afectado al sistema nervioso. No responde al tratamiento. La eutanasia es la opción más compasiva.'
        phrases = ['La infección ha afectado al sistema nervioso. ',
                   'No responde al tratamiento. ', 'La eutanasia es la opción más compasiva.']
        raws, cursor = [], 0
        for i, (phrase, duration, size) in enumerate(zip(phrases, (3, 1.9, 2.8), ('中景', '近景', '特写'))):
            raw = copy.deepcopy(scene['events'][0]['shots'][0])
            span = d.prepare_speech_span(unit, phrase, start=cursor)
            cursor = span['end']
            raw.update(duration=duration, size=size, purpose='按当前源片说明',
                       picture='Image1004在门内平静说明。', sfx='无', changes={}, action_phases=[])
            raw.pop('action_seconds', None)
            raw['speech'] = [dict(span, window_start=0, window_end=duration,
                                  voice_id='v', performance='平静说明当前原句')]
            raw['photography'].update(relation='opening' if i == 0 else 'cut',
                body=('fixed', 'dolly_in', 'fixed')[i],
                camera_pos=('门内侧', '窗边', '门框近侧')[i], camera_distance_m=(3, 2, 1)[i],
                composition=[('Image1004半身与门', 'Image1004胸口以上与窗边', 'Image1004面部与门框边缘')[i]])
            raws.append(raw)
        event = {'unit_ids': ['u1'], 'shots': []}
        result = d.prepare_window(raws, scene['initial_state'], n, scene,
            project=p, root=Path('.'), resources=r, batch=b, event=event,
            previous_camera=None, previous_graphic_frame=None)
        self.assertEqual([view['source_speech'][0]['fragment'] for view in result['views']], phrases)
        self.assertEqual(event['shots'], [])


if __name__ == '__main__':
    unittest.main()
