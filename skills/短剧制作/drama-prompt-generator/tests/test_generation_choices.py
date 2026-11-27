"""Finite writing-entry controls, not automatic semantic or media acceptance."""
import copy
from pathlib import Path
import re
import unittest
from test_first_draft import inputs
import first_draft as draft
import text_contract

MOUTH_ATTENTION = {'NARRATION_VISIBLE_MOUTH_ACTION_NEEDS_REVIEW',
                   'NARRATION_NATURAL_MOUTH_SOURCE_REVIEW'}


class GenerationChoices(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]
        self.known = set(self.n) | {row['id'] for row in self.r['items']}

    def compose(self):
        self.plan['input_sha256'] = draft.input_subject(self.p, self.r, self.b, self.n)
        return draft.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_camera_helper_requires_real_choices_and_preserves_explicit_low_or_high_camera(self):
        original = copy.deepcopy(self.raw['photography'])
        for field in ('camera_angle', 'camera_height_m', 'camera_pos', 'composition'):
            with self.subTest(field=field):
                incomplete = copy.deepcopy(original)
                incomplete.pop(field)
                with self.assertRaisesRegex(ValueError, 'EXPLICIT_CAMERA'):
                    draft.prepare_photography(incomplete)
                self.assertNotIn(field, incomplete)
        for height, angle in ((.6, '儿童眼平'), (1.5, '高台上的儿童眼平'), (1.7, '斜俯')):
            explicit = dict(original, camera_height_m=height, camera_angle=angle)
            p, motion = draft.prepare_photography(explicit)
            self.assertEqual(p, explicit)
            self.assertEqual(motion, 'fixed')
            p['composition'].append('copy only')
            self.assertEqual(explicit['composition'], original['composition'])

    def test_direction_is_never_invented_and_existing_motion_rules_are_shared(self):
        camera = dict(self.raw['photography'], body='dolly_out')
        p, motion = draft.prepare_photography(camera)
        self.assertNotIn('direction', p)
        self.assertEqual(motion, 'dolly_out')
        camera['body'] = 'pan'
        with self.assertRaisesRegex(ValueError, 'DIRECTION_REQUIRED'):
            draft.prepare_photography(camera)
        camera['direction'] = '从门板向左摇至人物侧脸'
        p, motion = draft.prepare_photography(camera)
        self.assertEqual(p['direction'], camera['direction'])
        self.assertEqual(motion, 'pan')

    def test_state_projection_exposes_all_fields_without_guessing_or_mutation(self):
        current = {'a': {'space': '桌边朝向妹妹', 'hands': '右手压纸',
                         'state': '深色外套', 'gaze': '看妹妹'}}
        original = copy.deepcopy(current)
        inherited = draft.project_state(current, {}, self.known)
        self.assertEqual(inherited, {'start': current, 'end': current})
        changed = draft.project_state(current, {'a': {'gaze': '低看桌面'}}, self.known)
        self.assertEqual(changed['start']['a']['gaze'], '看妹妹')
        self.assertEqual(changed['end']['a'], dict(current['a'], gaze='低看桌面'))
        cleared = draft.project_state(current, {'a': {'gaze': None}}, self.known)
        self.assertNotIn('gaze', cleared['end']['a'])
        self.assertEqual(cleared['end']['a']['state'], '深色外套')
        self.assertEqual(current, original)
        changed['end']['a']['hands'] = 'copy only'
        self.assertEqual(current, original)
        for delta in ({'a': {'hands': None}}, {'a': {'gaze': ''}}, {'unknown': {'state': 'x'}}):
            with self.subTest(delta=delta):
                with self.assertRaises(ValueError):
                    draft.project_state(current, delta, self.known)
                self.assertEqual(current, original)

    def test_projection_shows_stale_object_location_instead_of_silently_repairing_it(self):
        current = {'phone': {'space': '床面展开末页', 'state': '展开'}}
        incomplete = draft.project_state(current, {'phone': {'state': '合上放入箱内'}}, self.known)
        self.assertEqual(incomplete['end']['phone']['space'], '床面展开末页')
        corrected = draft.project_state(current, {'phone': {'space': '箱内', 'state': '合上'}}, self.known)
        self.assertEqual(corrected['end']['phone'], {'space': '箱内', 'state': '合上'})
        # Seeing these fields still requires an author to judge the actual process.

    def test_compose_uses_shared_preparation_and_projection(self):
        result = self.compose()['segments'][0]['shots'][0]
        projected = draft.project_state(self.scene['initial_state'], self.raw['changes'], self.known)
        self.assertEqual(result['state_facts']['start'], projected['start'])
        self.assertEqual(result['state_facts']['end'], projected['end'])
        p, motion = draft.prepare_photography(self.raw['photography'])
        self.assertEqual(result['motion'], motion)
        self.assertEqual(result['photography']['camera_height_m'], p['camera_height_m'])

    def test_actual_writer_snippet_executes_shared_preparation_without_new_review_state(self):
        template = (Path(__file__).resolve().parents[1] / 'assets' / 'write-plan.md').read_text(encoding='utf-8')
        snippets = re.findall(r'```python\n(.*?)\n```', template, re.S)
        writing = next(s for s in snippets if 'from first_draft import prepare_shot' in s)
        before = copy.deepcopy(self.scene['initial_state'])
        scope = {'raw': copy.deepcopy(self.raw), 'row': copy.deepcopy(self.raw), 'current': copy.deepcopy(before), 'names': self.n,'previous_camera':None,
                 'items':{r['id']:r for r in self.r['items']},'scene':self.scene,
                 'units':{u['id']:u for u in self.b['story_units']},'batch':self.b,'event':{'unit_ids':['u1'],'shots':[]},
                 'project':self.p,'resources':self.r,'project_path':Path('current-project.json')}
        exec(compile(writing, 'actual write-plan snippet', 'exec'), scope)
        self.assertEqual(scope['current'], before)
        self.assertEqual(scope['view']['state_facts']['start'], before)
        scope['event'] = {'shots': []}
        commit = next(s for s in snippets if s.startswith('# writer-commit: next tool invocation'))
        exec(compile(commit, 'actual write-plan commit', 'exec'), scope)
        self.assertEqual(scope['current']['a']['hands'], self.raw['changes']['a']['hands'])
        self.assertEqual(scope['event']['shots'], [scope['raw']])
        self.assertNotIn('reviews', scope['raw'])

    def test_vo_open_mouth_variants_are_reviewed_but_not_automatic_semantic_errors(self):
        self.b['story_units'][0]['type'] = 'vo'
        for picture in ('Image1004刚张口，随后合上嘴。', 'Image1004张开嘴，又止住。'):
            with self.subTest(picture=picture):
                self.raw['picture'] = picture
                result = text_contract.findings(self.p, self.r, self.compose(), self.n)
                warnings = [x for x in result if x['code'] == 'NARRATION_NATURAL_MOUTH_SOURCE_REVIEW']
                self.assertEqual(len(warnings), 1)
                self.assertEqual(warnings[0]['level'], 'warning')

    def test_mouth_controls_do_not_force_a_face_or_invent_live_speech(self):
        self.b['story_units'][0]['type'] = 'vo'
        for picture in ('Image1004没有张口。', 'Image1004不再张口。', 'Image1004拉开张口袋。',
                        'Image1004拿起一张口罩。', 'Image1004看着屏幕原文：“他张口说话”。', '画外imageA张口。'):
            with self.subTest(picture=picture):
                self.raw['picture'] = picture
                result = text_contract.findings(self.p, self.r, self.compose(), self.n)
                self.assertNotIn('NARRATION_VISIBLE_MOUTH_ACTION_NEEDS_REVIEW', [x['code'] for x in result])
        self.raw['visibility']['mouth_visible_ids'] = []
        self.raw['picture'] = 'Image1004背向镜头，口部被遮挡，张开嘴后止住。'
        self.assertNotIn('NARRATION_VISIBLE_MOUTH_ACTION_NEEDS_REVIEW',
                         [x['code'] for x in text_contract.findings(self.p, self.r, self.compose(), self.n)])
        self.raw['picture'] = 'Image1004口部被遮挡，随后露出，张开嘴后止住。'
        self.assertIn('NARRATION_NATURAL_MOUTH_SOURCE_REVIEW',
                      [x['code'] for x in text_contract.findings(self.p, self.r, self.compose(), self.n)])
        for mode in ('dialogue', 'offscreen'):
            self.b['story_units'][0]['type'] = mode
            self.raw['picture'] = 'Image1004刚张口。'
            self.assertNotIn('NARRATION_VISIBLE_MOUTH_ACTION_NEEDS_REVIEW',
                             [x['code'] for x in text_contract.findings(self.p, self.r, self.compose(), self.n)])

    def test_silent_open_mouth_then_complete_original_vo_is_a_native_legal_plan(self):
        self.b['story_units'].insert(0, {'id': 'u0', 'episode': '01', 'type': 'action',
                                        'speaker': '', 'text': 'Ana abre y cierra la boca.'})
        self.b['story_units'][1]['type'] = 'vo'
        self.scene['source_ids'].insert(0, 'u0')
        silent = copy.deepcopy(self.raw)
        silent.update(size='中全景', purpose='看清有源张口又止住的动作', picture='Image1004张口后合上嘴。',
                      speech=[], action_ids=['u0'], changes={}, action_phases=[], action_seconds=1.8)
        self.scene['events'].insert(0, {'unit_ids': ['u0'], 'shots': [silent]})
        self.raw['picture'] = 'Image1004双唇闭合，收紧面部反应后关门。'
        self.raw['photography'].update(relation='cut', optics='rack_focus',
                                       focus_from='门边', focus_to='Image1004面部', camera_pos='房内正面中轴')
        result = self.compose()
        shots = result['segments'][0]['shots']
        self.assertEqual(shots[0]['action_ids'], ['u0'])
        self.assertEqual(shots[0]['speech'], [])
        sp = shots[1]['speech'][0]
        self.assertEqual(self.b['story_units'][1]['text'][sp['start']:sp['end']], 'Sí. Estoy aquí.')
        self.assertEqual(sp['voice_id'], 'v')
        self.assertNotIn('NARRATION_VISIBLE_MOUTH_ACTION_NEEDS_REVIEW',
                         [x['code'] for x in text_contract.findings(self.p, self.r, result, self.n)])

    def test_independent_occlusion_reveal_and_bag_orientation_counterexamples(self):
        self.b['story_units'][0]['type'] = 'vo'
        for picture, mouths, expected in (
                ('Image1004口部在画外，随后露出嘴部并张口。', ['a'], True),
                ('Image1004口部在画外；随后露出嘴部并张口。', ['a'], True),
                ('Image1004嘴部被口罩遮住，随后张口。', [], False),
                ('Image1004嘴部被口罩遮住，随后移开口罩并张口。', ['a'], True),
                ('Image1004把纸袋张口朝上放桌。', ['a'], False),
                ('Image1004拿稳纸袋，随后张口又止住。', ['a'], True)):
            with self.subTest(picture=picture):
                self.raw['picture'] = picture
                self.raw['visibility']['mouth_visible_ids'] = mouths
                found = [x['code'] for x in text_contract.findings(self.p, self.r, self.compose(), self.n)]
                self.assertEqual(bool(MOUTH_ATTENTION.intersection(found)), expected)

    def test_named_offscreen_subject_and_later_visible_mouth_are_not_decided_by_commas(self):
        self.b['story_units'][0]['type'] = 'vo'
        for picture, expected in (
                ('imageA在画外，低声耳语。', False),
                ('imageA口部在画外，低声耳语。', False),
                ('画外imageA低声耳语。', False),
                ('Image1004口部先在画外随后露出嘴部并张口。', True),
                ('Image1004口部在画外但随即露出嘴部张口。', True),
                ('imageA在画外，Image1004随后张口。', True),
                ('imageA原本在画外，随后露嘴并张口。', True),
                ('Image1004听着imageA说话，随后自己张口。', True),
                ('Image1004听着画外imageA说话，随后自己张口。', True),
                ('Image1004听着画外imageA耳语，随后自己低声耳语。', True),
                ('Image1004听着画外imageA耳语后自己低声耳语。', True),
                ('Image1004听着imageA在画外低声耳语，始终闭嘴。', False),
                ('Image1004听着imageA在画外低声耳语后自己低声耳语。', True),
                ('Image1004闭嘴静听画外imageA的耳语。', False)):
            with self.subTest(picture=picture):
                self.raw['picture'] = picture
                found = [x['code'] for x in text_contract.findings(self.p, self.r, self.compose(), self.n)]
                self.assertEqual(bool(MOUTH_ATTENTION.intersection(found)), expected)

    def test_hidden_mouth_uses_its_person_and_unrelated_visible_hand_does_not_reveal_it(self):
        self.b['story_units'][0]['type'] = 'vo'
        self.raw['visible_ids'].append('b')
        self.raw['visibility'].update(partial_ids=['b'], offscreen_ids=[], mouth_visible_ids=['a'])
        for picture in ('imageA嘴部被口罩遮住，随后张口。',
                        'imageA嘴部被口罩遮住，右手露出袖口，随后张口。'):
            with self.subTest(picture=picture):
                self.raw['picture'] = picture
                self.assertNotIn('NARRATION_VISIBLE_MOUTH_ACTION_NEEDS_REVIEW',
                                 [x['code'] for x in text_contract.findings(self.p, self.r, self.compose(), self.n)])

    def test_explicit_partial_arm_or_lapel_requires_its_actual_person_not_a_generic_guess(self):
        for part in ('手臂', '前臂', '衣襟'):
            with self.subTest(part=part):
                self.raw['photography']['composition'] = ['imageA' + part + '同框', 'Image1004半身']
                with self.assertRaisesRegex(ValueError, 'FRAMED_PERSON_NOT_VISIBLE'):
                    self.compose()
                self.raw['photography']['composition'][0] = 'imageA' + part + '不入画'
                self.compose()
        self.raw['photography']['composition'] = ['imageA手臂同框', 'Image1004半身']
        self.raw['visible_ids'].append('b')
        self.raw['visibility'].update(partial_ids=['b'], offscreen_ids=[])
        self.assertEqual(self.compose()['segments'][0]['shots'][0]['visible_ids'], ['a', 'b'])

    def test_work_note_after_real_action_rejects_before_candidate_but_source_literal_is_preserved(self):
        before = copy.deepcopy((self.p, self.r, self.b, self.n))
        self.raw['picture'] = 'Image1004站在门内；取物状态留给下集。'
        with self.assertRaisesRegex(ValueError, 'PHYSICAL_WORK_TEXT'):
            self.compose()
        self.assertEqual((self.p, self.r, self.b, self.n), before)
        self.raw['picture'] = 'Image1004站在门内；屏幕原文：“取物状态留给下集”。'
        self.assertIn('取物状态留给下集', self.compose()['segments'][0]['shots'][0]['picture'])


if __name__ == '__main__':
    unittest.main()
