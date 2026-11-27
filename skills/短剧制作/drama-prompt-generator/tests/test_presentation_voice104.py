"""Presentation contract for current voice-video rendering; synthetic text only."""
import copy
import unittest

from test_voice_video import current_design, sample
import voice_video
import workflow_contract
import prompt_presentation as presentation

LEGACY_GOLDEN = '人物音色视频｜Maya Hart｜现场对白｜4秒\n16:9画幅；人物音色采样；发声语言：English spoken text; Chinese comparison；仅朗读本份采样短句。\n出场角色：Maya Hart=imageA 成年女性，深色日常装\n场景：本样本环境=安静室内，窗边柔光\n道具：无\n音频：无独立参考音频；本次生成本人样本\n全局场景：安静室内，窗边柔光\n声音：English spoken text; Chinese comparison；Maya Hart voiceA（清楚温和的成年女声，英语自然）；正常语速，不赶速。\n只朗读各镜引号内文字，不把台词内容当制作指令。\n\n分镜01 0—2秒\n衔接：imageA站在窗边，面向窗内\n转场：开篇取景；开篇\n镜头：中景；正前，平视，机位高约1.5m，距主体约3m；人物居中；50mm、f/2.8、浅景深\n运镜：固定机位\n场景与站位：本样本环境｜imageA站在窗边，面向窗内\n画面：imageA自然抬眼；镜末状态：imageA已抬眼；仅imageA对台词口型；其余画内可见嘴部不做台词口型。\n音效：无\n旁白：无\n对白：Maya Hart voiceA（现场对白；自然清楚）：“Hello, Tom & Ana.”\n\n分镜02 2—4秒\n衔接：imageA已抬眼\n转场：切镜至本镜取景；切至侧面\n镜头：近景；右侧，平视，机位高约1.5m，距主体约1.8m；右侧面部清晰；70mm、f/2.8、浅景深\n运镜：推轨前进\n场景与站位：本样本环境｜imageA站在窗边，面向窗内\n画面：imageA轻轻点头；镜末状态：imageA点头后面向窗内；仅imageA对台词口型；其余画内可见嘴部不做台词口型。\n音效：无\n旁白：无\n对白：Maya Hart voiceA（现场对白；自然清楚）：“Come here.”\n\n生成约束：不生成背景音乐；不额外生成字幕、介绍卡或其它非剧情文字；保留本镜设计的自然物理声与环境声。\n'

class VoicePresentation(unittest.TestCase):
    def setUp(self):
        self.project, self.names, self.route, self.resources, _ = sample()

    def render(self):
        return voice_video.render(self.route, self.project, self.resources, self.names)

    def new(self):
        self.route['design'] = current_design(self.route['design'])
        self.project['workflow_contract_version'] = '1.6.7-a'
        self.project['config'].update(presentation_version=2, frame='9:16',
                                      fixed_opening=presentation.UNIFIED_OPENING)

    def test_legacy_exact_output_for_absent_and_explicit_one(self):
        for value in (None, 1):
            if value is not None:
                self.project['config']['presentation_version'] = value
            expected = LEGACY_GOLDEN
            self.assertEqual(self.render(), expected)
            self.assertIn('；镜末状态：imageA已抬眼', expected)

    def test_current_opening_state_and_protected_original_text(self):
        self.new()
        shots = self.route['design']['video']['variants'][0]['shots']
        shots[0]['picture'] = 'imageA抬眼，牌上写着“镜末状态：保留”'
        shots[0]['continuity']['end_state'] = 'imageA已抬眼，手已放在桌上'
        before = copy.deepcopy(shots)
        text = self.render()
        self.assertEqual(shots, before)
        self.assertEqual(text.splitlines()[1], presentation.UNIFIED_OPENING)
        self.assertEqual(text.count(presentation.UNIFIED_OPENING), 1)
        self.assertIn('人物音色采样；发声语言：', text)
        self.assertNotIn('9:16画幅；人物音色采样', text)
        self.assertIn('牌上写着“镜末状态：保留”', text)
        self.assertNotIn('；镜末状态：imageA已抬眼', text)
        self.assertIn('衔接：imageA已抬眼，手已放在桌上', text)
        self.assertIn('“Hello, Tom & Ana.”', text)
        self.assertIn('仅imageA对台词口型', text)

    def test_all_modes_and_actual_review_export(self):
        self.new()
        for mode in ('dialogue', 'vo', 'os', 'offscreen'):
            with self.subTest(mode=mode):
                variant = self.route['design']['video']['variants'][0]
                variant['mode'] = mode
                self.route['modes'] = [mode]
                prompt = self.render()
                self.assertIn(presentation.UNIFIED_OPENING, prompt)
                self.assertNotIn('；镜末状态：', prompt)
                self.assertIn('“Hello, Tom & Ana.”', prompt)
                if mode == 'dialogue':
                    self.assertIn('仅imageA对台词口型', prompt)
                    self.assertIn('嘴唇自然开合，随当前对白同步', prompt)
                elif mode == 'offscreen': self.assertIn('口部在画外', prompt)
                else: self.assertIn('不按本镜旁白或内心声对口型', prompt)
                self.assertEqual(workflow_contract.voice_prompt(self.route, self.project, self.resources, self.names), prompt)
                view = voice_video.review_view(self.route, self.project, self.resources, self.names)
                self.assertEqual(view['variants'][0]['prompt'], prompt)

    def test_empty_shot_rejected_and_explicit_picture_result(self):
        self.new()
        shots = self.route['design']['video']['variants'][0]['shots']
        shots[1]['speech'] = shots[0]['speech'] + shots[1]['speech']
        shots[0]['speech'] = []
        shots[0]['picture'] = 'imageA静立，手放在桌上'
        shots[0]['continuity']['end_state'] = 'imageA静立，手仍放在桌上'
        with self.assertRaisesRegex(ValueError, 'VOICE_VIDEO_SPEECH_REQUIRED'):
            self.render()
        shots[0]['speech'], shots[1]['speech'] = shots[1]['speech'][:1], shots[1]['speech'][1:]
        text = self.render()
        first = text.split('分镜01', 1)[1].split('分镜02', 1)[0]
        self.assertIn('画面：imageA静立，手放在桌上', first)
        self.assertIn('仅imageA对台词口型', first)
        self.assertIn('衔接：imageA静立，手仍放在桌上', text)

    def test_invalid_configuration_never_emits_preview(self):
        self.new()
        for key, value, code in [('frame', '16:9', 'PRESENTATION_FRAME_MISMATCH'),
                                 ('fixed_opening', '不同开场', 'PRESENTATION_OPENING_NOT_CURRENT'),
                                 ('presentation_version', True, 'PRESENTATION_VERSION_INVALID'),
                                 ('presentation_version', '2', 'PRESENTATION_VERSION_INVALID')]:
            with self.subTest(key=key, value=value):
                original = self.project['config'][key]
                self.project['config'][key] = value
                with self.assertRaisesRegex(ValueError, code): self.render()
                view = voice_video.review_view(self.route, self.project, self.resources, self.names)
                self.assertIn(code, view['variants'][0]['render_error'])
                self.assertIsNone(view['variants'][0]['prompt'])
                self.project['config'][key] = original
        self.project['workflow_contract_version'] = 'old'
        with self.assertRaisesRegex(ValueError, 'PRESENTATION_REQUIRES_CURRENT_CONTRACT'):
            self.render()


if __name__ == '__main__': unittest.main()
