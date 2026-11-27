"""Finite author/check agreement; no semantic, voice or media certification."""
import copy
import unittest

from test_first_draft import inputs
import test_first_draft_cli as cli
import first_draft as draft
import prompt_workflow as api


class ConstructionShapeTests(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()
        self.scene=self.plan['scenes'][0]
        self.raw=self.scene['events'][0]['shots'][0]

    def prepare(self,raw=None):
        return draft.prepare_shot(raw or self.raw,self.scene['initial_state'],self.n,
            {r['id']:r for r in self.r['items']},self.scene,
            units={u['id']:u for u in self.b['story_units']})

    def compose(self):
        self.plan['input_sha256']=draft.input_subject(self.p,self.r,self.b,self.n)
        return draft.compose(self.p,self.r,self.b,self.n,self.plan)

    def empty(self,purpose=None,seconds=2.4):
        self.b['story_units']=[dict(id='u1',episode='01',type='action',speaker='',text='Rain falls in the courtyard.')]
        self.scene.update(source_ids=['u1'],description='庭院木门、檐下雨帘，夜色中无人。',
            empty_space='无人庭院，木门关闭，雨水从檐下落向石地。')
        self.raw.update(picture='雨水落在庭院石地，木门保持关闭。',purpose='看见当前庭院雨势',
            transition='开篇：檐下雨帘与庭院石地入画。',
            duration=seconds,visible_ids=[],visibility=dict(partial_ids=[],offscreen_ids=[],mouth_visible_ids=[]),
            resource_ids=[],speech=[],changes={},action_ids=['u1'],action_phases=[],action_seconds=1.1)
        self.raw['photography']['composition']=['无人庭院石地和檐下雨帘']
        self.scene['events']=[dict(unit_ids=['u1'],shots=[self.raw])]
        if purpose is not None:self.raw['empty_purpose']=purpose
        return self.raw

    def test_current_allowed_sizes_are_exposed_and_each_remains_accepted(self):
        context=draft.context(self.p,self.r,self.b,self.n)
        self.assertEqual(context['construction']['shot_sizes'],api.SIZES)
        for size in api.SIZES:
            with self.subTest(size=size):
                self.raw['size']=size
                self.assertEqual(self.prepare()['photography']['relation'],'opening')

    def test_noncontract_size_rejects_in_prepare_and_compose_without_rewriting(self):
        self.raw['size']='全景';before=copy.deepcopy(self.raw)
        with self.assertRaisesRegex(ValueError,'DRAFT_CAMERA_DECLARATION'):self.prepare()
        with self.assertRaisesRegex(ValueError,'DRAFT_CAMERA_DECLARATION'):self.compose()
        self.assertEqual(self.raw,before)

    def test_actual_cli_size_refusal_writes_no_candidate_or_report(self):
        case=cli.FirstDraftCliTests(methodName='runTest');case.setUp();self.addCleanup(case.doCleanups)
        case.plan['scenes'][0]['events'][0]['shots'][0]['size']='全景';case.save_plan()
        before=case.containers()
        code,result=case.command('--report',str(case.root/'refusal.json'))
        self.assertEqual(code,1,result)
        self.assertIn('DRAFT_CAMERA_DECLARATION',str(result))
        self.assertFalse((case.root/'candidate.json').exists())
        self.assertFalse((case.root/'refusal.json').exists())
        self.assertEqual(case.containers(),before)

    def test_unclassified_or_overcap_empty_is_rejected_before_candidate(self):
        for purpose in (None,):
            with self.subTest(purpose=purpose):
                self.empty(purpose)
                self.raw['action_ids']=[]
                self.raw.pop('action_seconds')
                with self.assertRaisesRegex(ValueError,'DRAFT_EMPTY_SHOT'):self.prepare()
                with self.assertRaisesRegex(ValueError,'DRAFT_EMPTY_SHOT'):self.compose()

    def test_individually_valid_empty_frames_cannot_hide_a_consecutive_pair(self):
        first=self.empty('establishing',1.2)
        self.b['story_units'][0].update(type='vo',speaker='a',text='Llueve esta noche.')
        first.update(action_ids=[],speech=[dict(unit_id='u1',start=0,end=len('Llueve esta noche.'),
            window_start=0,window_end=1.2,voice_id='v',performance='低声陈述雨夜')])
        first.pop('action_seconds')
        second=copy.deepcopy(first)
        second.update(size='特写',empty_purpose='transition',action_ids=[],action_phases=[],speech=[],
                      transition='接前镜檐下落雨，切至雨滴落在湿石面的同次过程。')
        second['photography'].update(relation='cut',body='dolly_in',camera_pos='檐下斜朝落雨',
            camera_distance_m=1.2,lens_mm=85,composition=['檐下落雨与湿石面'])
        self.scene['events'][0]['shots'].append(second)
        self.prepare(first);self.prepare(second)
        with self.assertRaisesRegex(ValueError,'CONSECUTIVE_EMPTY_SHOTS'):self.compose()

    def test_real_empty_transition_vo_keeps_the_one_point_two_exception(self):
        self.empty('transition',1.1)
        self.b['story_units'][0].update(type='vo',speaker='a',text='Llueve esta noche.')
        self.raw.update(action_ids=[],speech=[dict(unit_id='u1',start=0,end=18,
            window_start=0,window_end=1.1,voice_id='v',performance='低声陈述雨夜')])
        self.raw['speech'][0]['end']=len(self.b['story_units'][0]['text'])
        self.raw.pop('action_seconds')
        self.assertEqual(self.prepare()['duration'],1.1)
        result=self.compose()
        self.assertEqual(result['segments'][0]['shots'][0]['duration'],1.1)
        self.assertEqual(result['segments'][0]['continuation']['state'],self.scene['empty_space'])

    def test_visible_back_with_offscreen_mouth_is_not_an_empty_frame(self):
        self.b['story_units'][0]['type']='vo'
        self.raw['visibility']['mouth_visible_ids']=[]
        self.raw['visibility']['partial_ids']=['a']
        self.raw.update(picture='Image1004背对机位，左手仍持手机。',changes={},action_phases=[])
        self.raw['photography']['composition']=['Image1004背影和持手机的左手，口部画外']
        self.prepare();self.assertTrue(self.compose()['segments'])


if __name__=='__main__':unittest.main()
