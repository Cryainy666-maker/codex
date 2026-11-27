"""Source-bound silent graphic controls; no generated-media or browser evidence."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs
import column_contract as columns
import first_draft as draft
import prompt_workflow as api
from production_contract import physical_frame_signature


def graphic_inputs():
    p, r, b, n, plan = inputs()
    p['production_language'] = 'en'
    from synthetic_intake import make as synthetic_intake
    root = Path(p['_path']).parent
    intake = synthetic_intake(api.resolve(p['sources']['script'], root), p['project_id'], 'en')
    p['workflow_intake'] = {'path': str(intake), 'sha256': api.digest(intake)}
    p['config'].update(frame='9:16', fixed_opening='真人实拍；9:16。')
    n = {}
    r = {'items': [], 'voice_routes': []}
    b = {'story_units': [
        {'id': 'g1', 'episode': '01', 'type': 'action', 'speaker': '',
         'production_language': 'en', 'text': 'The title appears on black: A Different Contract'},
        {'id': 'g2', 'episode': '01', 'type': 'action', 'speaker': '',
         'production_language': 'en', 'text': 'Gold lettering holds for two seconds, then fades to black.'}],
        'segments': [], 'reviews': {}}
    photo = {'relation': 'opening', 'composition': ['金字居中，四周纯黑'],
             'body': 'fixed', 'optics': 'none', 'time_mode': 'normal'}
    shot = {'duration': 3, 'action_seconds': 3, 'purpose': '保留源片名显字、两秒保持和淡出',
            'picture': '金字半秒浮现，保持两秒，再半秒淡出。', 'end_state': '全幅恢复纯黑，金字已消失。',
            'size': '全屏图文', 'sfx': '无', 'photography': photo, 'visible_ids': [],
            'visibility': {'partial_ids': [], 'offscreen_ids': [], 'mouth_visible_ids': []},
            'resource_ids': [], 'context_resource_ids': [], 'changes': {}, 'speech': [],
            'action_ids': ['g1', 'g2'],
            'source_literal_spans': [{'unit_id': 'g1', 'start': b['story_units'][0]['text'].index('A Different Contract'),
                                      'end': len(b['story_units'][0]['text']), 'label': '片名'}]}
    scene = {'id': 'graphic', 'episode': '01', 'source_ids': ['g1', 'g2'],
             'basis': '当前源仅为无声平面片名显隐。',
             'environment': {'kind': 'source_graphic', 'source_ids': ['g1', 'g2'],
                             'basis': '两条当前源动作均是本片名画面。'},
             'description': '纯黑平面背景，金色片名字形。', 'soundscape': '',
             'initial_state': {}, 'empty_space': '全幅纯黑，片名尚未出现。',
             'events': [{'unit_ids': ['g1', 'g2'], 'shots': [shot]}]}
    plan = {'project_id': p['project_id'], 'construction_contract': draft.CONSTRUCTION_CONTRACT,
            'input_sha256': draft.input_subject(p, r, b, n),
            'scenes': [scene]}
    return p, r, b, n, plan


class SourceGraphicTests(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = graphic_inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]

    def compose(self):
        self.plan['input_sha256'] = draft.input_subject(self.p, self.r, self.b, self.n)
        return draft.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_prepare_compose_no_fake_asset_or_physical_camera(self):
        view = draft.prepare_shot(self.raw, {}, self.n, {}, self.scene,
                                  units={u['id']: u for u in self.b['story_units']})
        result = self.compose()
        segment, shot = result['segments'][0], result['segments'][0]['shots'][0]
        self.assertEqual(view['resource_ids'], [])
        self.assertEqual(shot['resource_ids'], [])
        self.assertEqual(shot['state_facts']['start'], {})
        self.assertEqual(shot['continuity']['end_state'], self.raw['end_state'])
        self.assertEqual(segment['continuation']['state'], self.scene['empty_space'])
        self.assertEqual(shot['source_literal_spans'], self.raw['source_literal_spans'])
        self.assertNotIn('Scene', segment['global_scene'])
        self.assertNotIn('camera_height_m', shot['photography'])

    def test_normal_scene_still_composes_and_missing_environment_rejects(self):
        p, r, b, n, plan = inputs()
        self.assertTrue(draft.compose(p, r, b, n, plan)['segments'])
        self.scene['environment'] = {}
        with self.assertRaisesRegex(ValueError, 'DRAFT_ENVIRONMENT'):
            self.compose()

    def test_graphic_does_not_borrow_asset_or_actor_or_voice(self):
        for field, value in [('resource_ids', ['room']), ('context_resource_ids', ['room']),
                             ('visible_ids', ['person']), ('speech', [{'unit_id': 'g1'}])]:
            with self.subTest(field=field):
                raw = copy.deepcopy(self.raw)
                raw[field] = value
                self.scene['events'][0]['shots'] = [raw]
                with self.assertRaises(ValueError):
                    self.compose()

    def test_offscreen_actor_and_physical_parameters_reject(self):
        self.raw['visibility']['offscreen_ids'] = ['a']
        self.n['a'] = {'name': 'Ana'}
        with self.assertRaises(ValueError):
            self.compose()
        self.raw['visibility']['offscreen_ids'] = []
        self.raw['photography']['camera_height_m'] = 1.5
        with self.assertRaises(ValueError):
            self.compose()

    def test_actual_current_action_and_exact_literal_span_required(self):
        for mutation in ('unknown', 'other_episode', 'voice', 'bad_span', 'no_literal'):
            with self.subTest(mutation=mutation):
                p, r, b, n, plan = graphic_inputs()
                scene = plan['scenes'][0]
                raw = scene['events'][0]['shots'][0]
                if mutation == 'unknown': scene['environment']['source_ids'] = ['missing']
                elif mutation == 'other_episode': b['story_units'][0]['episode'] = '02'
                elif mutation == 'voice': b['story_units'][0]['type'] = 'vo'
                elif mutation == 'bad_span': raw['source_literal_spans'][0]['end'] += 1
                else: raw.pop('source_literal_spans')
                plan['input_sha256'] = draft.input_subject(p, r, b, n)
                with self.assertRaises(ValueError):
                    draft.compose(p, r, b, n, plan)

    def test_source_graphic_requires_explicit_open_and_final_frames(self):
        for field in ('empty_space', 'end_state'):
            with self.subTest(field=field):
                p, r, b, n, plan = graphic_inputs()
                if field == 'empty_space': plan['scenes'][0].pop(field)
                else: plan['scenes'][0]['events'][0]['shots'][0].pop(field)
                with self.assertRaises(ValueError):
                    draft.compose(p, r, b, n, plan)

    def test_normal_duration_and_unit_limit_do_not_disappear(self):
        self.raw['duration'] = .8
        self.raw['action_seconds'] = .8
        self.assertTrue(self.compose()['segments'])
        for duration in (3.1,):
            with self.subTest(duration=duration):
                self.raw['duration'] = duration
                self.raw['action_seconds'] = duration
                with self.assertRaisesRegex(ValueError, 'DURATION'):
                    self.compose()

    def test_two_phases_continue_without_repeating_literal_or_fake_cut(self):
        first = self.raw
        first.update(duration=1.5, action_seconds=1.5, action_ids=['g1'],
                     picture='半秒显字，金字保持一秒。', end_state='金字在黑底中央稳定可见。')
        second = copy.deepcopy(first)
        second.update(action_ids=['g2'], source_literal_spans=[], picture='金字继续保持一秒，半秒淡出。',
                      end_state='全幅恢复纯黑，金字已消失。')
        second['photography']['relation'] = 'continue'
        self.scene['events'][0]['shots'] = [first, second]
        result = self.compose()
        self.assertEqual(len(result['segments'][0]['shots']), 2)
        shots = result['segments'][0]['shots']
        self.assertEqual(shots[0]['space'], self.scene['empty_space'])
        self.assertEqual(shots[1]['space'], first['end_state'])
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC-graphic-phase-') as folder:
            root = Path(folder)
            api.write(root/'names.json', self.n)
            project = copy.deepcopy(self.p)
            project['_path'] = str(root/'project.json')
            project['sources']['names'] = api.ref(root/'names.json', root)
            body = api.render_segment(project, self.r, result, result['segments'][0])
        self.assertEqual(body.count('场景与站位：源内平面图文｜' + self.scene['empty_space']), 1)
        second['photography']['relation'] = 'cut'
        with self.assertRaisesRegex(ValueError, 'NO_PHYSICAL_CUT'):
            self.compose()

    def test_three_graphic_phases_keep_actual_frame_across_events_and_segment(self):
        self.p['config'].update(segment_max=1.8, camera_policy={'max_seconds': 4.2})
        first = self.raw
        first.update(duration=.9, action_seconds=.9, action_ids=['g1'],
                     picture='金字0.6秒浮现后保持0.3秒。', end_state='金字已完全显现。')
        hold = copy.deepcopy(first)
        hold.update(action_ids=['g2'], source_literal_spans=[], picture='金字继续保持0.9秒。',
                    end_state='金字继续稳定可见，尚未淡出。')
        hold['photography']['relation'] = 'continue'
        fade = copy.deepcopy(hold)
        fade.update(picture='金字保持余下0.3秒后用0.6秒淡出。', end_state='纯黑画幅。')
        self.scene['events'] = [{'unit_ids': ['g1'], 'shots': [first]},
                                {'unit_ids': ['g2'], 'shots': [hold]},
                                {'unit_ids': ['g2'], 'shots': [fade]}]
        result = self.compose()
        shots = [sh for seg in result['segments'] for sh in seg['shots']]
        self.assertEqual(len(result['segments']), 2)
        self.assertEqual([sh['space'] for sh in shots],
                         [self.scene['empty_space'], first['end_state'], hold['end_state']])
        units = {u['id']: u for u in self.b['story_units']}
        view = draft.prepare_shot(fade, {}, self.n, {}, self.scene, units=units,
                                  previous_graphic_frame=hold['end_state'])
        self.assertEqual(view['space'], shots[2]['space'])
        self.p['config']['camera_policy']['max_seconds'] = 2.4
        with self.assertRaisesRegex(ValueError, 'CONTINUOUS_CAMERA_UNIT_TOO_LONG'):
            self.compose()

    def test_graphic_frame_resets_at_new_source_scene(self):
        second = copy.deepcopy(self.scene)
        second.update(id='new-source-graphic', episode='02', source_ids=['g3', 'g4'],
                      empty_space='白色画幅，尚未显字。', description='纯白平面背景。')
        second['environment']['source_ids'] = ['g3', 'g4']
        second['events'][0]['unit_ids'] = ['g3', 'g4']
        second['events'][0]['shots'][0]['action_ids'] = ['g3', 'g4']
        second['events'][0]['shots'][0]['source_literal_spans'][0]['unit_id'] = 'g3'
        self.b['story_units'] += [dict(u, id=uid, episode='02')
                                 for u, uid in zip(self.b['story_units'][:], ['g3', 'g4'])]
        self.p['target_episodes'].append('02')
        self.plan['scenes'].append(second)
        result = self.compose()
        self.assertEqual(result['segments'][1]['shots'][0]['space'], second['empty_space'])
        self.assertNotEqual(result['segments'][1]['shots'][0]['space'], self.raw['end_state'])

    def test_graphic_open_and_final_frames_reject_bare_conclusions_early(self):
        for field in ('empty_space', 'end_state'):
            for value in ('pass', ' P.A.S.S! ', '正常', '', ' ', None, [], 4):
                with self.subTest(field=field, value=value):
                    p, r, b, n, plan = graphic_inputs()
                    scene = plan['scenes'][0]
                    target = scene if field == 'empty_space' else scene['events'][0]['shots'][0]
                    target[field] = value
                    with self.assertRaisesRegex(ValueError, 'GRAPHIC_.*FRAME'):
                        draft.compose(p, r, b, n, plan)
                    with self.assertRaisesRegex(ValueError, 'GRAPHIC_.*FRAME'):
                        draft.prepare_shot(scene['events'][0]['shots'][0], {}, n, {}, scene,
                                           units={u['id']: u for u in b['story_units']})

    def test_short_graphic_frames_and_source_word_pass_are_legal(self):
        self.b['story_units'][0]['text'] = 'The title appears on black: PASS'
        span = self.raw['source_literal_spans'][0]
        span.update(start=self.b['story_units'][0]['text'].index('PASS'),
                    end=len(self.b['story_units'][0]['text']))
        for frame in ('纯黑画幅', '无字黑底'):
            with self.subTest(frame=frame):
                self.scene['empty_space'] = self.raw['end_state'] = frame
                result = self.compose()
                self.assertIn('原文：“PASS”', result['segments'][0]['shots'][0]['picture'])
                self.assertFalse(any(x['code'].startswith('COLUMN_GRAPHIC_')
                                     for x in columns.findings(self.p, self.r, result)))

    def test_final_graphic_open_frame_cannot_be_a_bare_review_label(self):
        for field in ('space', 'continuation.state'):
            with self.subTest(field=field):
                result = self.compose()
                segment = result['segments'][0]
                if field == 'space': segment['shots'][0]['space'] = 'pass'
                else: segment['continuation']['state'] = ' P.A.S.S! '
                codes = {r['code'] for r in columns.findings(self.p, self.r, result)}
                self.assertIn('COLUMN_GRAPHIC_OPEN_FRAME_REQUIRED', codes)

    def test_preparation_uses_only_an_explicit_informative_previous_graphic_frame(self):
        units = {u['id']: u for u in self.b['story_units']}
        for frame in ('pass', ' P.A.S.S! ', '', [], 2):
            with self.subTest(frame=frame):
                with self.assertRaisesRegex(ValueError, 'GRAPHIC_PREVIOUS_FRAME_REQUIRED'):
                    draft.prepare_shot(self.raw, {}, self.n, {}, self.scene, units=units,
                                       previous_graphic_frame=frame)
        view = draft.prepare_shot(self.raw, {}, self.n, {}, self.scene, units=units,
                                  previous_graphic_frame='金字已显现')
        self.assertEqual(view['space'], '金字已显现')
        self.assertEqual(view['state_facts'], {'start': {}, 'end': {}})

    def test_source_id_changes_alone_are_not_a_new_frame(self):
        shot = self.compose()['segments'][0]['shots'][0]
        same = copy.deepcopy(shot)
        same['environment']['source_ids'] = ['another-anchor']
        self.assertEqual(physical_frame_signature(shot), physical_frame_signature(same))
        same['photography']['composition'] = ['金字偏下，留出更大上方黑底']
        self.assertNotEqual(physical_frame_signature(shot), physical_frame_signature(same))

    def test_final_columns_source_validation_and_design_invalidation(self):
        result = self.compose()
        shot = result['segments'][0]['shots'][0]
        shot['photography']['design_review'] = {'status': 'reviewed', 'reviewer': 'SYNTHETIC',
            'reason': 'Synthetic contract control only', 'subject_sha256': columns.design_subject(shot, {},
                sound_context=api.segment_sound_context(self.p, result, result['segments'][0]))}
        self.assertEqual(columns.findings(self.p, self.r, result), [])
        shot['environment']['source_ids'] = ['unknown']
        codes = {r['code'] for r in columns.findings(self.p, self.r, result)}
        self.assertIn('COLUMN_GRAPHIC_SOURCE_INVALID', codes)
        self.assertIn('COLUMN_DESIGN_REVIEW_REQUIRED_OR_STALE', codes)

    def test_final_graphic_cannot_hide_entity_state_or_unanchored_words(self):
        for mutation in ('state', 'literal', 'source_type', 'cross_episode'):
            with self.subTest(mutation=mutation):
                result = self.compose()
                shot = result['segments'][0]['shots'][0]
                if mutation == 'state': shot['state_facts']['end'] = {'a': {'hands': '拿着纸'}}
                elif mutation == 'literal': shot['source_literal_spans'] = []
                elif mutation == 'source_type': result['story_units'][0]['type'] = 'vo'
                else: result['segments'][0]['episode'] = '02'
                codes = {r['code'] for r in columns.findings(self.p, self.r, result)}
                self.assertTrue(any(code.startswith('COLUMN_GRAPHIC_') for code in codes))

    def test_literal_and_final_frame_changes_only_invalidate_related_review_target(self):
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC-graphic-dependency-') as folder:
            root = Path(folder)
            second = copy.deepcopy(self.scene)
            second.update(id='other-graphic', episode='02', source_ids=['g3', 'g4'])
            second['environment']['source_ids'] = ['g3', 'g4']
            second['events'][0]['unit_ids'] = ['g3', 'g4']
            raw = second['events'][0]['shots'][0]
            raw['action_ids'] = ['g3', 'g4']
            raw['source_literal_spans'][0]['unit_id'] = 'g3'
            for old, new in zip(self.b['story_units'][:], ['g3', 'g4']):
                self.b['story_units'].append(dict(old, id=new, episode='02'))
            self.plan['scenes'].append(second)
            self.p['target_episodes'].append('02')
            result = self.compose()
            api.write(root/'names.json', self.n)
            api.write(root/'resources.json', self.r)
            self.p['sources']['names'] = api.ref(root/'names.json', root)
            self.p['resources'] = api.ref(root/'resources.json', root)
            def targets():
                api.write(root/'batch.json', result)
                self.p['batch'] = api.ref(root/'batch.json', root)
                api.write(root/'project.json', self.p)
                return {row['target']: row['subject_sha256'] for row in api.continuity_targets(root/'project.json')}
            original = targets()
            original_batch = copy.deepcopy(result)
            design = columns.design_subject(result['segments'][0]['shots'][0], {})
            self.scene['empty_space'] = '黑底开镜，尚未显字，画幅边缘也无亮光。'
            result = self.compose()
            opening = targets()
            self.assertNotEqual(design, columns.design_subject(result['segments'][0]['shots'][0], {}))
            self.assertNotEqual(original['shot:EP01_A/shot01'], opening['shot:EP01_A/shot01'])
            self.assertEqual(original['shot:EP02_A/shot01'], opening['shot:EP02_A/shot01'])
            result = original_batch
            result['segments'][0]['shots'][0]['source_literal_spans'][0]['label'] = '源片名'
            changed = targets()
            self.assertNotEqual(original['shot:EP01_A/shot01'], changed['shot:EP01_A/shot01'])
            self.assertEqual(original['shot:EP02_A/shot01'], changed['shot:EP02_A/shot01'])
            result['segments'][0]['shots'][0]['continuity']['end_state'] = '纯黑画面，片名已淡出。'
            final = targets()
            self.assertNotEqual(changed['shot:EP01_A/shot01'], final['shot:EP01_A/shot01'])
            self.assertEqual(changed['shot:EP02_A/shot01'], final['shot:EP02_A/shot01'])

    def test_actual_render_and_single_html_no_false_missing_or_audio(self):
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC-source-graphic-') as folder:
            root = Path(folder)
            api.write(root/'names.json', self.n)
            api.write(root/'resources.json', self.r)
            self.p['_path'] = str(root/'project.json')
            self.p['sources']['names'] = api.ref(root/'names.json', root)
            result = self.compose()
            api.write(root/'batch.json', result)
            self.p['resources'] = api.ref(root/'resources.json', root)
            self.p['batch'] = api.ref(root/'batch.json', root)
            api.write(root/'project.json', {k: v for k, v in self.p.items() if k != '_path'})
            body = api.render_segment(self.p, self.r, result, result['segments'][0])
            self.assertIn('A Different Contract', body)
            self.assertIn('9:16', body)
            self.assertNotIn('真人实拍', body)
            self.assertNotIn('待设计', body)
            self.assertNotIn('mm', body)
            self.assertNotIn('机位高', body)
            self.assertIn('场景与站位：源内平面图文', body)
            self.assertIn('镜末状态：全幅恢复纯黑', body)
            files = api.compile_export(root/'project.json')
            self.assertEqual(list(files), ['00_提示词.html'])
            html = files['00_提示词.html']['text']
            self.assertNotIn('待补（无文件）', html)
            self.assertNotIn('Audio1001', html)
            self.assertIn('A Different Contract', html)

