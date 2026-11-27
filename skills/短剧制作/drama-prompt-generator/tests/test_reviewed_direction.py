"""Authored fact conflicts, human-review signals, and actual ten-column dialogue output."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import shot_design
import visual_rhythm
from handoff_contract import VisualReferenceError
from production_contract import visible_cut_subject
import test_ten_render_merge as fixture


def shot():
    return {
        'picture': '人物进入镜头', 'visible_ids': ['a'], 'space': '人物在房内。',
        'photography': {'body': 'fixed', 'camera_pos': '人物近景', 'camera_angle': '平视'},
        'shot_design': {'view': {'kind': 'third_person'}, 'framing': '人物近景',
                        'focus': '眼睛', 'effects': []}, 'speech': []}


class CreativeChecks(unittest.TestCase):

    def test_exact_full_framing_and_angle_repetitions_are_review_only(self):
        item = shot()
        photo, design = item['photography'], item['shot_design']
        photo.update(camera_pos='客厅侧方， 低位仰拍 ', camera_angle='低位仰拍')
        design.update(angle='low_angle', framing='从 C1 弯背取到脚边地面。', focus='从C1弯背取到脚边地面')
        report = shot_design.creative_checks(item)
        codes = {code for code, _ in report['review']}
        self.assertTrue({'SHOT_FRAMING_FOCUS_COPY_REVIEW','SHOT_CAMERA_ANGLE_REPEAT_REVIEW'} <= codes)
        self.assertFalse(report['errors'])
        photo['camera_pos'] = '客厅侧方'
        design['focus'] = 'C1放下工具的手'
        self.assertFalse({code for code,_ in shot_design.creative_checks(item)['review']} & codes)
        design.update(framing='C1 and her hand in frame', focus='C1 and her hand in frame')
        self.assertIn('SHOT_FRAMING_FOCUS_COPY_REVIEW', {code for code,_ in shot_design.creative_checks(item)['review']})
        design.update(framing='C1', focus='C1')
        self.assertNotIn('SHOT_FRAMING_FOCUS_COPY_REVIEW', {code for code,_ in shot_design.creative_checks(item)['review']})

    def test_explicit_pov_and_wrong_view_direction(self):
        sh = shot()
        sh['photography']['camera_pos'] = 'C1视角中景'
        self.assertIn('SHOT_OBJECTIVE_POV_CONFLICT', self.codes(sh, 'errors'))
        sh['photography']['camera_pos'] = 'C1视角过肩近景'
        self.assertFalse(self.codes(sh, 'errors'))
        self.assertIn('SHOT_ADAPTED_POV_REVIEW', self.codes(sh, 'review'))
        sh['photography']['camera_pos'] = '高角度远景'
        sh['shot_design']['focus'] = '从楼道窗户俯看'
        self.assertIn('SHOT_FRAMING_ANGLE_CONFLICT', self.codes(sh, 'errors'))
        self.assertIn('SHOT_FOCUS_TARGET_REVIEW', self.codes(sh, 'review'))
        sh['photography'].update(camera_pos='楼上窗口', camera_angle='俯拍')
        sh['shot_design']['focus'] = '楼下停着的豪车'
        self.assertFalse(self.codes(sh, 'errors'))
        self.assertFalse(self.codes(sh, 'review'))

    @staticmethod
    def codes(sh, group, **context):
        return [code for code, _ in shot_design.creative_checks(sh, **context)[group]]

    def test_pan_changes_subject_vs_stable_tracking(self):
        sh = shot()
        sh['picture'] = '起先扣住手腕，镜头由手部上摇落在锁骨下月牙胎记。'
        sh['photography'].update(body='tilt', camera_note='起幅：手腕近景；落幅：手腕近景')
        self.assertIn('SHOT_DECLARED_MOVE_LANDING_MISSING', self.codes(sh, 'errors'))
        sh['photography']['camera_note'] = '起幅：手腕近景；落幅：锁骨下月牙胎记近景'
        self.assertFalse(self.codes(sh, 'errors'))
        self.assertFalse(self.codes(sh, 'review'))
        sh['picture'] = '摄影机随人物步行稳跟，门柱依次向后退。'
        sh['photography'].update(body='track', camera_note='起幅：人物中景；落幅：人物中景')
        self.assertFalse(self.codes(sh, 'errors'))
        self.assertIn('SHOT_MOVING_FRAME_COPIED_REVIEW', self.codes(sh, 'review'))

    def test_vocal_sfx_identity_and_source_ambiguity(self):
        sh = shot()
        names = {'emma': {'name': 'Emma Bennett', 'aliases': ['Emma']}}
        for sound, group, code in [
                ('Emma自然笑声', 'errors', 'SHOT_NAMED_VOCAL_IN_SFX'),
                ('急促呼吸', 'review', 'SHOT_VOCAL_SFX_SOURCE_REVIEW'),
                ('一口很轻的鼻息。', 'review', 'SHOT_VOCAL_SFX_SOURCE_REVIEW'),
                ('鼻息轻响。', 'review', 'SHOT_VOCAL_SFX_SOURCE_REVIEW'),
                ('小狗呜咽一声。', 'review', 'SHOT_VOCAL_SFX_SOURCE_REVIEW'),
                ('一声犬吠。', 'review', 'SHOT_VOCAL_SFX_SOURCE_REVIEW')]:
            sh['shot_design']['effects'] = [{'sound': sound}]
            self.assertIn(code, self.codes(sh, group, names=names))
        for sound in ('玻璃瓶摔碎，碎片落地。', 'Emma抬手时钥匙震响', '风声像鼻息',
                      '机器的呼吸声', 'Emma闭气未发声', 'Emma没有鼻息'):
            sh['shot_design']['effects'] = [{'sound': sound}]
            self.assertFalse(self.codes(sh, 'errors', names=names))
            self.assertFalse(self.codes(sh, 'review', names=names))

    def test_reveal_observation_explicitly_denies_new_information(self):
        self.assertTrue(visual_rhythm._missing_reveal('仍在擦同一块抹布，说不出新信息。'))
        self.assertFalse(visual_rhythm._missing_reveal('旧镜没有新信息，但收据翻面后首次露出签名。'))
        self.assertFalse(visual_rhythm._missing_reveal('并非没有新信息。'))

    def test_room_visibility_and_delivery_require_observation(self):
        sh = shot()
        sh['space'] = '厨房灶台前'
        sh['photography']['camera_pos'] = '侧面双人中近景'
        sh['environment'] = {'kind': 'scene', 'resource_id': 'room'}
        sh['picture'] = '孩子轻声问妈妈。'
        sh['speech'] = [{'unit_id': 'line', 'performance': '自然说完', 'start': 0, 'end': 3}]
        ctx = {'items': {'room': {'name': '客餐厅日'}},
               'known_units': {'line': {'type': 'dialogue', 'id': 'line', 'text': 'Hi.'}}}
        self.assertEqual(set(self.codes(sh, 'review', **ctx)), {
            'SHOT_LOCATION_ASSET_REVIEW', 'SHOT_VISIBLE_COUNT_REVIEW', 'SPEECH_QUIET_DELIVERY_REVIEW'})
        sh['space'] = '母亲站在客厅，目光投向厨房。'
        sh['photography']['camera_pos'] = '母亲面部特写'
        sh['speech'][0]['performance'] = '轻声问，问句尾音略上扬'
        self.assertFalse(self.codes(sh, 'review', **ctx))
        self.assertFalse(self.codes(sh, 'errors', **ctx))

    def test_continuity_uses_the_actual_room_in_each_frame(self):
        kitchen, serving, school = (shot() for _ in range(3))
        kitchen.update(environment={'kind': 'scene', 'resource_id': 'kitchen'},
                       space='婚后C23在厨房灶台前，C2在旁')
        serving.update(environment={'kind': 'described', 'label': '家中厨房与幼儿园门口'},
                       space='C23在厨房做早餐，C2在旁；随后省时切校门',
                       continuity={'mode': 'scene_change'})
        school.update(environment=copy.deepcopy(serving['environment']),
                      space='日间园门外，C12牵着背P9的C2走向入口。',
                      continuity={'mode': 'continuous'})
        items = {'kitchen': {'name': '女主家厨房日'}}
        for previous, current in ((kitchen, serving), (serving, school)):
            with self.subTest(current=current['space']):
                self.assertIn('SHOT_LOCATION_BOUNDARY_REVIEW', self.codes(
                    current, 'review', previous=previous, items=items))
                self.assertFalse(self.codes(current, 'errors', previous=previous, items=items))
        serving.update(environment=copy.deepcopy(kitchen['environment']), continuity={'mode': 'continuous'})
        school.update(environment={'kind': 'described', 'label': '园门外日'}, continuity={'mode': 'scene_change'})
        self.assertFalse(self.codes(serving, 'review', previous=kitchen, items=items))
        self.assertFalse(self.codes(school, 'review', previous=serving, items=items))
        # A second real kitchen can use a separately registered background.
        serving.update(environment={'kind': 'scene', 'resource_id': 'other'}, continuity={'mode': 'scene_change'})
        items['other'] = {'name': '第二户厨房日'}
        self.assertFalse(self.codes(serving, 'review', previous=kitchen, items=items))

    def test_hard_cut_carry_claim_requires_checking_its_two_ends(self):
        sh = shot()
        tr = {'kind': 'hard_cut', 'instruction': '第一句收住后换到看得见抱姿的一面，接孩子的新问',
              'exit': '第一句已说完，孩子仍然抱腿', 'entry': 'C2从脸到抱腿的双手', 'basis': ['none']}
        sh['shot_design']['transition'] = tr
        self.assertFalse(self.codes(sh, 'review', previous=shot()))
        tr['basis'] = ['action']
        self.assertIn('CUT_HARD_CARRY_FACT_REVIEW', self.codes(sh, 'review', previous=shot()))
        tr.update(kind='action_match', instruction='顺着C1拉开孩子的手切到两人离开碎玻璃',
                  exit='母亲扣住孩子手腕', entry='母亲拉着孩子退开')
        self.assertNotIn('CUT_HARD_CARRY_FACT_REVIEW', self.codes(sh, 'review', previous=shot()))

    def test_exact_default_is_not_an_acting_direction(self):
        sh = shot()
        sh['speech'] = [{'unit_id': 'line', 'performance': '自然清楚，保持本次动作中的语气和气口'}]
        self.assertIn('SHOT_PERFORMANCE_TEMPLATE', self.codes(sh, 'errors'))
        sh['speech'][0]['performance'] = '压低声音，贴近妈妈悄声问。'
        self.assertNotIn('SHOT_PERFORMANCE_TEMPLATE', self.codes(sh, 'errors'))

    def test_designed_sound_uses_a_library_option_and_natural_sound_stays_free(self):
        sh = shot()
        sh['photography']['relation'] = 'opening'
        effect = {'slot': 'scene', 'sound': '衣料擦过灶边', 'when': '她拿起锅柄时'}
        sh['shot_design'].update(composition='centered', angle='eye_level', vocal=[], effects=[effect])
        self.assertFalse(shot_design.errors(sh))
        effect.update(slot='accent', sound='一次很轻的木质点音')
        self.assertIn('SHOT_SFX_OPTION_REQUIRED', {code for code, _ in shot_design.errors(sh)})
        effect['kind'] = 'invented_glow'
        self.assertIn('SHOT_SFX_OPTION_UNKNOWN', {code for code, _ in shot_design.errors(sh)})
        effect['kind'] = 'accent'
        self.assertFalse(shot_design.errors(sh))


class DialogueEnding(unittest.TestCase):
    def setUp(self):
        case = fixture.TenRenderMerge()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.task, self.seg, first, _ = case.project_and_shot(fixture.workflow.DIALOGUE_ONLY)
        self.line = self.task.b['story_units'][3]
        self.line['text'] = 'I wanted to tell you—'
        first['speech'] = [case.source.speech(self.line, 'v', 0, 1)]
        second = copy.deepcopy(first)
        second['shot_design'].update(framing='特写门把手上的指尖', focus='手指关节')
        second['photography'].update(camera_pos='门边紧取指尖', composition=['指尖贴住门把手'])
        second['picture'] = 'Image1004的手按住门把手。'
        first['speech'][0]['end'] = 8
        second['speech'][0]['start'] = 8
        second['visible_cut_review'] = {
            'pair_sha256': visible_cut_subject(first, second), 'reviewer': 'synthetic pair fixture',
            'previous_end': '半身与敞门同框', 'current_open': '特写门把手上的指尖',
            'visible_change': '从半身全貌切到手指扣住门把手的接触点'}
        self.seg['shots'].append(second)

    def render(self, mode=None):
        for sh in self.seg['shots']:
            sp = sh['speech'][0]
            if mode is None:
                sp.pop('sentence_ending', None)
            else:
                sp['sentence_ending'] = mode
        return fixture.workflow.render_segment(self.task.p, self.task.r, self.task.b, self.seg)

    def test_last_shot_uses_authored_ending_and_preserves_utterance(self):
        for mode, expected in [('interrupted', '话音被打断'), ('trails_off', '说话者自行停住'),
                               ('complete', '在本镜自然收尾'), (None, '')]:
            with self.subTest(mode=mode):
                text = self.render(mode)
                dialogue = [line for line in text.splitlines() if line.startswith('对白：')]
                self.assertEqual(len(dialogue), 2)
                self.assertIn(self.line['text'], dialogue[0])
                if expected:
                    self.assertNotIn(expected, dialogue[0])
                    self.assertIn(expected, dialogue[-1])
                if mode != 'complete':
                    self.assertNotIn('在本镜自然收尾', text)

    def test_html_copy_matches_interrupted_delivery(self):
        expected = self.render('interrupted')
        self.task.store()
        document = fixture.workflow.compile_export(self.task.root / 'project.json')['00_提示词.html']['text']
        parser = fixture.fixed_export._HTML()
        parser.feed(document)
        self.assertEqual(parser.pre['prompt-EP01_A'], expected)
        self.assertIn('话音被打断，截住气尾', parser.pre['prompt-EP01_A'])
        self.assertNotIn('在本镜自然收尾', parser.pre['prompt-EP01_A'])

    def test_single_shot_explicit_self_stop(self):
        self.seg['shots'].pop()
        self.seg['shots'][0]['speech'][0]['end'] = len(self.line['text'])
        self.assertIn('说话者自行停住', self.render('trails_off'))

    def test_disagreeing_sentence_decisions_fail(self):
        first, second = self.seg['shots']
        first['speech'][0]['sentence_ending'] = 'complete'
        second['speech'][0]['sentence_ending'] = 'interrupted'
        with self.assertRaisesRegex(ValueError, 'SPEECH_ENDING_DECISION_CONFLICT'):
            fixture.workflow.render_segment(self.task.p, self.task.r, self.task.b, self.seg)

    def test_explicit_adopted_interruption_survives_split_speech(self):
        self.line.update(text='My marriage isn’t what you think—', scene_id='doorknock')
        first, second = self.seg['shots']
        second['speech'][0]['end'] = len(self.line['text'])
        story = self.task.b['story_units']
        origin = story.index(self.line)
        adjacent = {'episode': self.line.get('episode'), 'scene_id': 'doorknock', 'speaker': 'respondent'}
        reply = dict(adjacent, id='reply', type='dialogue', text='I don’t want to know.')
        note = dict(adjacent, id='note', type='vo', text='I cut him off again.', text_zh='我再次打断了他。')
        story[origin+1:origin+1] = [reply, note]
        published = self.render()
        dialogue = [line for line in published.splitlines() if line.startswith('对白：')]
        self.assertIn(self.line['text'], dialogue[0])
        self.assertNotIn('话音被打断', dialogue[0])
        self.assertIn('话音被打断，截住气尾', dialogue[-1])
        self.assertNotIn('在本镜自然收尾', published)
        for wrong in ('complete', 'trails_off'):
            with self.subTest(wrong=wrong):
                first['speech'][0]['sentence_ending'] = wrong
                with self.assertRaises(VisualReferenceError) as err:
                    fixture.workflow.render_segment(self.task.p, self.task.r, self.task.b, self.seg)
                self.assertEqual(err.exception.code, 'SPEECH_SOURCE_INTERRUPTION_CONFLICT')
                self.assertTrue(err.exception.where.endswith('/shot02'))
        note.update(text='I waited while she took a breath.', text_zh='我等她喘了口气。')
        self.assertIn('在本镜自然收尾', self.render('complete'))

