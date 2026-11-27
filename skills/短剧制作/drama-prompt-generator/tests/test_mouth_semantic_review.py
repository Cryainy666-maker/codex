"""Semantic conflicts stay review work; an unaccepted hard parser was withdrawn."""
import unittest
from test_first_draft import inputs
import first_draft as draft
import text_contract


class MouthSemanticReview(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.raw = self.plan['scenes'][0]['events'][0]['shots'][0]

    def compose(self):
        self.plan['input_sha256'] = draft.input_subject(self.p, self.r, self.b, self.n)
        return draft.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_natural_vo_mouth_still_gets_neutral_source_review_and_no_semantic_approval(self):
        for mode in ('vo', 'os'):
            self.b['story_units'][0]['type'] = mode
            for picture in ('Image1004刚张开嘴。', 'Image1004张开嘴；imageA没有抬手。',
                            'Image1004张开嘴；背景相册平放在桌上。',
                            'Image1004张开嘴，左手没有移动。'):
                with self.subTest(mode=mode, picture=picture):
                    self.raw['picture'] = picture
                    result = self.compose()
                    warnings = text_contract.findings(self.p, self.r, result, self.n)
                    self.assertIn('NARRATION_NATURAL_MOUTH_SOURCE_REVIEW', [f['code'] for f in warnings])
                    self.assertNotIn('NARRATION_VISIBLE_MOUTH_ACTION_NEEDS_REVIEW', [f['code'] for f in warnings])
                    self.assertEqual(result['reviews'], {})
                    self.assertFalse(result.get('quality_verified_by_tool'))

    def test_intent_occlusion_static_and_other_actor_prose_does_not_trigger_a_hard_semantic_verdict(self):
        self.b['story_units'][0]['type'] = 'vo'
        for picture in ('Image1004正要张嘴，却忍住并保持闭唇。',
                        'Image1004张嘴之前站在门内，本镜仍闭唇。',
                        'Image1004嘴部被手掌遮住时张嘴；随后闭唇并露出口部。',
                        'Image1004嘴部被手掌遮住。imageA站在门侧。Image1004张嘴。',
                        'imageA捂住Image1004嘴部。Image1004张嘴。',
                        'Image1004张嘴的素描挂在墙上，真人站门边双唇合拢。',
                        '墙上的素描中，Image1004张嘴。',
                        'Image1004闭唇从鼻中发出短笑。',
                        'Image1004看着纸条原文：“Image1004张嘴”。'):
            with self.subTest(picture=picture):
                self.raw['picture'] = picture
                result = self.compose()
                self.assertEqual(result['reviews'], {})
                # No assertion that every sentence is legal or warning-free.

    def test_framing_landmark_condition_and_photo_are_not_hard_live_mouth_assertions(self):
        self.raw['visibility']['mouth_visible_ids'] = []
        for framing in ('Image1004口部下方的衣领与右手同框',
                        'Image1004嘴部以外的脸部可见', 'Image1004嘴部无法入画',
                        'Image1004口部可见时才取景', '纸上素描人物嘴部可见',
                        '相册照片中父亲嘴部可见，现实母子只露手'):
            with self.subTest(framing=framing):
                self.raw['photography']['composition'] = [framing]
                self.assertEqual(self.compose()['reviews'], {})

    def test_explicit_wrong_empty_declaration_can_pass_structure_but_not_content_review(self):
        self.raw['visibility']['mouth_visible_ids'] = []
        self.raw['photography']['composition'] = ['哥哥嘴部与母亲抬手都可见']
        result = self.compose()
        self.assertEqual(result['segments'][0]['shots'][0]['visibility']['mouth_visible_ids'], [])
        self.assertEqual(result['reviews'], {})
        self.assertFalse(result.get('quality_verified_by_tool'))
        # This known semantic defect remains a content-review failure, not a
        # legitimate framing example or proof of stable first-draft generation.


if __name__ == '__main__':
    unittest.main()
