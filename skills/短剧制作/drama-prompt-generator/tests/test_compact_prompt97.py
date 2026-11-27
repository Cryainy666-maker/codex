"""Compact text must preserve facts and source ownership; no media acceptance."""
import copy
import unittest

from test_first_draft import inputs
import test_source_text_tail as source_support
from test_voice_video import sample
import first_draft as draft
import prompt_workflow as pw
import voice_video
import workflow_contract as contract


class CompactPrompt97(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()
        self.scene=self.plan['scenes'][0]
        self.raw=self.scene['events'][0]['shots'][0]

    def prepare(self):
        return draft.prepare_shot(self.raw,self.scene['initial_state'],self.n,
            {r['id']:r for r in self.r['items']},self.scene,project=self.p)

    def test_author_end_state_is_used_in_prepare_and_compose_without_snapshot_prefix(self):
        self.raw['end_state']='Image1004右掌仍抵关闭的门板，左手持手机。'
        view=self.prepare()
        self.assertEqual(view['picture'],self.raw['picture'])
        self.assertEqual(view['end_state'],self.raw['end_state'])
        self.plan['input_sha256']=draft.input_subject(self.p,self.r,self.b,self.n)
        result=draft.compose(self.p,self.r,self.b,self.n,self.plan)
        self.assertEqual(result['segments'][0]['shots'][0]['continuity']['end_state'],self.raw['end_state'])
        result,body=source_support.SourceTextTailTests().render(self.p,self.r,self.b,self.n,self.plan)
        self.assertIn('衔接：上一镜末态：'+self.raw['end_state'],body.split('分镜02',1)[1])

    def test_hidden_unchanged_contact_gaze_and_injury_are_not_removed_from_facts_or_authored_text(self):
        self.scene['initial_state']['b'].update(hands='右手仍抓住Image1004左腕',gaze='Image1004左腕',state='右臂包扎')
        self.raw['end_state']='imageA仍在画外抓住Image1004左腕，目光朝左腕，右臂仍包扎。'
        before=copy.deepcopy(self.scene['initial_state'])
        view=self.prepare()
        self.assertEqual(view['state_facts']['end']['b'],before['b'])
        self.assertEqual(view['end_state'],self.raw['end_state'])
        self.assertEqual(self.scene['initial_state'],before)

    def test_no_end_state_historical_plan_keeps_previous_expansion(self):
        view=self.prepare()
        self.assertTrue(view['picture'].startswith('起态：'))
        self.assertIn('右掌',view['end_state'])

    def test_legacy_contract_keeps_previous_expansion_even_with_new_author_field(self):
        self.p['workflow_contract_version']='1.6.5-a'
        self.raw['end_state']='Image1004保持抵门。'
        view=self.prepare()
        self.assertTrue(view['picture'].startswith('起态：'))
        self.assertNotEqual(view['end_state'],self.raw['end_state'])

    def test_invalid_authored_end_rejected_without_mutating_inputs(self):
        for value in ('',None,'全部通过',42):
            with self.subTest(value=value):
                self.raw['end_state']=value
                before=copy.deepcopy((self.raw,self.scene['initial_state']))
                with self.assertRaisesRegex(ValueError,'DRAFT_END_STATE_REQUIRED'):self.prepare()
                self.assertEqual((self.raw,self.scene['initial_state']),before)

    def test_transition_dedup_only_removes_known_machine_placeholder(self):
        self.assertEqual(contract.edit_transition('cut','切换至本镜设计取景'),'转场待设计')
        self.assertEqual(contract.edit_transition('opening','切换至本镜设计取景'),'开篇取景')
        meaningful='切换至本镜设计取景；已到次日上午，包扎仍在'
        self.assertIn(meaningful,contract.edit_transition('cut',meaningful))
        self.assertIn('不重演',contract.edit_transition('continue','保持手腕接触'))

    def test_main_prompt_has_local_short_instruction_and_one_copied_segment_policy(self):
        self.b['story_units'][0]['type']='vo'
        self.raw['end_state']='Image1004已关门，左手仍持手机。'
        result,body=source_support.SourceTextTailTests().render(self.p,self.r,self.b,self.n,self.plan)
        header,shot=body.split('分镜01',1)
        self.assertIn(contract.SPEECH_RULES,header)
        self.assertEqual(body.count(contract.SPEECH_RULES),1)
        prefix = '旁白：（VO 画外旁白；' + contract.narration_mouth(self.p)[1:]
        self.assertIn(prefix + 'Audio1001（自然短答，随后平静说明）：“Sí. Estoy aquí.”', shot)
        self.assertEqual(shot.count('VO 画外旁白'), 1)
        self.assertNotIn('不张嘴',body)
        self.assertIn('“Sí. Estoy aquí.”',body)
        self.assertIn('自然短答，随后平静说明',body)

    def test_voice_video_uses_same_policy_preserving_lines_and_emotion(self):
        p,n,route,r,_=sample()
        p['workflow_contract_version']='1.6.7-a'
        before=copy.deepcopy(route)
        body=voice_video.render(route,p,r,n)
        self.assertIn(contract.SPEECH_RULES,body)
        self.assertIn('Hello, Tom & Ana.',body)
        self.assertIn('自然清楚',body)
        self.assertEqual(route,before)

    def test_shared_policy_does_not_introduce_absent_source_mode(self):
        for modes in ([],['vo'],['os']):
            self.assertNotIn('对白',contract.sound_rules(modes))
        self.assertIn('对白按对白栏连续发声',contract.sound_rules(['vo','offscreen']))
        self.assertIn('自然非语言动作与发声按本镜设计执行',contract.sound_rules(['dialogue']))

    def test_authored_offscreen_reference_requires_current_binding_before_compose(self):
        self.n['b'].pop('direct_description')
        self.r['items'].append({'id':'visitor','kind':'character','entity_id':'b','code':'Image1099'})
        self.raw['end_state']='Image1004仍抵门，看向画外Image1099。'
        before=copy.deepcopy((self.raw,self.scene['initial_state']))
        with self.assertRaisesRegex(ValueError,'DRAFT_VISUAL_CONTEXT_REQUIRED.*Image1099'):self.prepare()
        self.assertEqual((self.raw,self.scene['initial_state']),before)
        self.raw['context_resource_ids']=['visitor']
        view=self.prepare()
        self.assertIn('画外Image1099',view['visual_preview']['continuity.end_state'])
        self.assertNotIn('b',view['visible_ids'])

    def test_source_literal_code_is_not_a_visual_context_requirement(self):
        self.raw['end_state']='Image1004仍持手机，屏幕原文：“Image1099”。'
        self.assertIn('“Image1099”',self.prepare()['visual_preview']['continuity.end_state'])


if __name__=='__main__':unittest.main()
