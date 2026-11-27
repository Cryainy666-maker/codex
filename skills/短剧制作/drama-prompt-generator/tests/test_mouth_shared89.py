"""Shared warning behavior, not automatic story or media acceptance."""
import copy
import unittest
from test_first_draft import inputs, d, pw
from test_voice_video import current_design, sample
import test_source_text_tail as source_support
import text_contract as tc
import voice_video
from workflow_contract import narration_mouth

RISK='NARRATION_VISIBLE_MOUTH_ACTION_NEEDS_REVIEW'
NATURAL='NARRATION_NATURAL_MOUTH_SOURCE_REVIEW'


class MouthLocalCases(unittest.TestCase):
    def setUp(self):
        self.actors={'Image1004':'a','imageA':'b','Ana':'a','Beto':'b'}
        self.shot={'visible_ids':['a'],'visibility':{'mouth_visible_ids':['a'],'offscreen_ids':['b']}}

    def attention(self,picture):
        return tc._mouth_needs_review(picture,self.shot,self.actors)

    def test_explicit_negation_and_progressive_scope(self):
        for value in ('不会张口','不曾张嘴','并非张口','别张嘴','未曾低声地嘀咕',
                      '没有在跟着旁白做口型','没有在照着本镜旁白原句做口型'):
            with self.subTest(value=value):
                self.assertEqual(self.attention('Image1004'+value+'。'),set())
        self.assertEqual(self.attention('Image1004张口受惊，没有在跟着旁白做口型。'),{'natural'})
        self.assertEqual(self.attention('Image1004张口受惊，未曾低声嘀咕。'),{'natural'})

    def test_positive_restart_after_negation_still_warns(self):
        for value in ('Image1004没有低声交谈，随后自己低声地嘀咕。',
                      'Image1004并非张口，随后双唇跟随旁白翕动。',
                      'Image1004别张嘴；Image1004张口骂回去。'):
            with self.subTest(value=value):self.assertIn('speech',self.attention(value))

    def test_clear_high_frequency_variants(self):
        for value in ('照着旁白原句做口型','低声地嘀咕','双唇跟随旁白翕动',
                      '按照本镜内心声做口形','张口说出旁白'):
            with self.subTest(value=value):self.assertEqual(self.attention('Image1004'+value+'。'),{'speech'})
        self.assertEqual(self.attention('Image1004惊讶得嘴巴微张。'),{'natural'})

    def test_listener_and_known_offscreen_source(self):
        for value in ('Image1004闭嘴静听画外imageA在低声交谈。',
                      'Image1004听见画外imageA正在低声地嘀咕。',
                      'Image1004听着imageA在画外的轻声耳语。'):
            with self.subTest(value=value):self.assertEqual(self.attention(value),set())
        self.assertEqual(self.attention('Image1004听见画外imageA正在低声地嘀咕，随后自己低声地嘀咕。'),{'speech'})
        self.assertEqual(self.attention('imageA在画外，随后露出嘴部低声地嘀咕。'),{'speech'})

    def test_representation_scope_does_not_swallow_later_real_person(self):
        for value in ('Image1004看着纸上的Image1004张口素描。',
                      '墙上的素描中，Image1004张嘴。'):
            with self.subTest(value=value):self.assertEqual(self.attention(value),set())
        self.assertEqual(self.attention('Image1004看着纸上的Image1004张口素描，随后自己嘴巴微张。'),{'natural'})
        self.assertEqual(self.attention('Image1004举起纸张，自己低声地嘀咕。'),{'speech'})
        self.assertEqual(self.attention('Image1004拿稳纸袋，随后张口说话。'),{'speech'})
        for picture,expected in (
                ('Image1004把画册平放在纸上，Image1004低声地嘀咕。',{'speech'}),
                ('Image1004站在纸上，Image1004张口受惊。',{'natural'}),
                ('Image1004站在海报上，Image1004张口受惊。',{'natural'}),
                ('Image1004把照片放在图画上，Image1004低声嘀咕。',{'speech'})):
            with self.subTest(picture=picture):
                self.assertEqual(self.attention(picture),expected)

    def test_literal_bag_and_hidden_subject_keep_boundaries(self):
        for value in ('Image1004看屏幕原文：“照着旁白原句做口型”。',
                      'Image1004把纸袋的张口朝上放稳。','画外imageA张嘴。'):
            with self.subTest(value=value):self.assertEqual(self.attention(value),set())
        self.shot['visibility']['mouth_visible_ids']=[]
        self.assertEqual(self.attention('Image1004嘴部被口罩遮住，随后低声地嘀咕。'),set())
        self.assertEqual(self.attention('Image1004嘴部被口罩遮住，随后移开口罩并低声地嘀咕。'),{'speech'})


class SharedMouthEntrypoints(unittest.TestCase):
    def normal(self,picture,mode='vo'):
        p,r,b,n,plan=inputs()
        b['story_units'][0]['type']=mode
        scene=plan['scenes'][0];event=scene['events'][0];raw=event['shots'][0]
        raw.update(picture=picture,changes={},action_phases=[],action_seconds=.5,sfx='无')
        items,errors=d.planning_items(r);self.assertFalse(errors)
        before=copy.deepcopy((raw,b['story_units'],r))
        view=d.prepare_shot(raw,scene['initial_state'],n,items,scene,
            units={u['id']:u for u in b['story_units']},project=p,resources=r,event=event,batch=b)
        self.assertEqual((raw,b['story_units'],r),before)
        plan['input_sha256']=d.input_subject(p,r,b,n)
        composed=d.compose(p,r,b,n,plan)
        rows=tc.findings(p,r,composed,n)
        self.assertEqual(composed['reviews'],{})
        return view,rows,(p,r,b,n,plan)

    def voice(self,picture,mode='vo',contract='1.6.7-a'):
        p,n,route,r,_=sample()
        route["design"] = current_design(route["design"])
        p['workflow_contract_version']=contract
        route['modes']=['dialogue','vo','os','offscreen']
        v=route['design']['video']['variants'][0];v['mode']=mode
        v['shots'][0].update(picture=picture,mouth_visible=True)
        return p,n,route,r

    def test_same_known_risk_is_visible_at_prepare_check_and_voice_review(self):
        for mode in ('vo','os'):
            with self.subTest(mode=mode):
                view,rows,_=self.normal('Image1004嘴唇随内心声开合。',mode)
                self.assertIn(RISK,{r['code'] for r in view['sound_context']['mouth_findings']})
                self.assertIn(RISK,{r['code'] for r in rows})
                p,n,route,r=self.voice('imageA嘴唇随内心声开合。',mode)
                findings=voice_video.findings(route,p,r,n)
                self.assertIn(RISK,{row[0] for row in findings})
                self.assertIn(RISK,voice_video.REVIEW_WARNINGS)
                review=voice_video.review_view(route,p,r,n)
                self.assertFalse(review['quality_verified_by_tool'])
                self.assertIn(RISK,{row[0] for row in review['findings']})
                body=pw.voice_prompt(route,p,r,n)
                self.assertIn('imageA嘴唇随内心声开合。',body)
                prefix = ('（VO 画外旁白；' + narration_mouth(p)[1:]) if mode == 'vo' else narration_mouth(p)
                self.assertEqual([line for line in body.splitlines() if line.startswith('旁白：')], [
                    '旁白：' + prefix + 'voiceA（' + ('' if mode == 'vo' else '内心OS；') + '自然清楚）：“Hello, Tom & Ana.”',
                    '旁白：' + prefix + 'voiceA（' + ('' if mode == 'vo' else '内心OS；') + '自然清楚）：“Come here.”'])
                self.assertNotIn(RISK,body)

    def test_natural_and_negated_risk_stay_nonblocking_and_preserve_speech(self):
        for picture in ('Image1004惊讶得嘴巴微张。',
                        'Image1004张口受惊，没有在照着旁白原句做口型。'):
            with self.subTest(picture=picture):
                view,rows,args=self.normal(picture)
                self.assertIn(NATURAL,{row['code'] for row in view['sound_context']['mouth_findings']})
                self.assertNotIn(RISK,{row['code'] for row in rows})
                composed,body=source_support.SourceTextTailTests().render(*args)
                self.assertIn('“Sí. Estoy aquí.”',body)
                self.assertEqual(composed['segments'][0]['shots'][0]['speech'],args[4]['scenes'][0]['events'][0]['shots'][0]['speech'])

    def test_voice_warning_is_not_an_error_or_review_signature(self):
        p,n,route,r=self.voice('imageA按本镜旁白原句对口型。')
        before=copy.deepcopy(route)
        body=pw.voice_prompt(route,p,r,n)
        self.assertEqual(route,before)
        self.assertEqual(body.count('“Hello, Tom & Ana.”'),1)
        self.assertEqual(body.count('“Come here.”'),1)
        self.assertTrue(all(row[0] in voice_video.REVIEW_WARNINGS for row in voice_video.findings(route,p,r,n)))
        self.assertFalse(voice_video.review_view(route,p,r,n)['quality_verified_by_tool'])

    def test_live_and_legacy_voice_not_given_current_narration_warnings(self):
        for mode,contract in (('dialogue','1.6.7-a'),('vo','1.6.5-a')):
            p,n,route,r=self.voice('imageA嘴唇随旁白开合。',mode,contract)
            self.assertFalse(tc.NARRATION_MOUTH_WARNINGS.intersection(row[0] for row in voice_video.findings(route,p,r,n)))

    def test_invalid_voice_visual_stays_an_error_not_a_warning_or_crash(self):
        p,n,route,r=self.voice('imageA服态仍待补，嘴唇随旁白开合。')
        findings=voice_video.findings(route,p,r,n)
        self.assertTrue(any(row[0] not in voice_video.REVIEW_WARNINGS for row in findings))
        with self.assertRaises(ValueError):pw.voice_prompt(route,p,r,n)


if __name__=='__main__':unittest.main()
