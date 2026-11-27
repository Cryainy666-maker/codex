"""Synthetic prompt-stage boundaries; no real media acceptance."""
import copy
import tempfile
import unittest
from pathlib import Path
from test_workflow import Fixture, w
import test_blind_content_contract


class StageControls(unittest.TestCase):
    def test_missing_bilingual_source_is_visible_draft_and_blocks_delivery(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Fixture(Path(tmp)/'fixture')
            f.p['workflow_contract_version'] = '1.6.7-a'
            f.b['story_units'] = w.normalize_script(f.raw, f.names)
            f.save()
            self.assertIn('BILINGUAL_READING_PENDING', {r['code'] for r in w.check(f.pp, 'draft')['warnings']})
            self.assertIn('BILINGUAL_READING_PENDING', {r['code'] for r in w.check(f.pp, 'delivery')['errors']})

    def case(self):
        case = test_blind_content_contract.BlindContentContract()
        case.setUp()
        return case

    def test_production_code_spliced_into_place_is_not_silently_accepted(self):
        case = self.case()
        case.shot['picture'] = 'Image1001走到Prop3004台。'
        self.assertIn('CODE_COMPOUND_NEEDS_REVIEW', {r['code'] for r in case.findings()})
        case.shot['picture'] = 'Image1001把Prop3004平放桌面。'
        self.assertNotIn('CODE_COMPOUND_NEEDS_REVIEW', {r['code'] for r in case.findings()})

    def test_live_completion_before_source_fragment_finishes_requires_review(self):
        case = self.case()
        case.unit.update(type='dialogue', text='No quería decirte eso.')
        case.shot['speech'][0]['end'] = 10
        case.shot['picture'] = 'Image1001已经拒绝，右手保持在桌面。'
        self.assertIn('LIVE_SPEECH_COMPLETION_PHASE_NEEDS_REVIEW', {r['code'] for r in case.findings()})
        case.shot['speech'][0]['end'] = len(case.unit['text'])
        self.assertNotIn('LIVE_SPEECH_COMPLETION_PHASE_NEEDS_REVIEW', {r['code'] for r in case.findings()})

    def test_complete_sentence_before_another_sentence_is_legal(self):
        case = self.case()
        case.unit.update(type='dialogue', text='No. Ya vuelvo.')
        case.shot['speech'][0]['end'] = 3
        case.shot['picture'] = 'Image1001说完第一句，右手仍平放桌面。'
        self.assertNotIn('LIVE_SPEECH_COMPLETION_PHASE_NEEDS_REVIEW', {r['code'] for r in case.findings()})

    def test_listener_cannot_hear_finish_before_current_live_fragment_finishes(self):
        case=self.case();case.unit.update(type='offscreen',text='No la traté como a mi hija.')
        case.shot['speech'][0]['end']=len('No la traté como a')
        case.shot['picture']='Image1001听完，抱箱的手没有松。'
        self.assertIn('LIVE_SPEECH_COMPLETION_PHASE_NEEDS_REVIEW',{r['code'] for r in case.findings()})

    def test_fixed_camera_following_description_requires_review(self):
        case=self.case();case.shot['photography']['camera_pos']='路灯侧随行'
        self.assertIn('FIXED_CAMERA_FOLLOW_DESCRIPTION_NEEDS_REVIEW',{r['code'] for r in case.findings()})
        case.shot['photography']['body']='track'
        self.assertNotIn('FIXED_CAMERA_FOLLOW_DESCRIPTION_NEEDS_REVIEW',{r['code'] for r in case.findings()})

    def test_actor_walk_and_camera_not_following_are_legal(self):
        case=self.case();case.shot['picture']='Image1001跟随Image1002走过固定机位。'
        case.shot['photography']['camera_pos']='路灯旁固定机位，不跟随'
        self.assertNotIn('FIXED_CAMERA_FOLLOW_DESCRIPTION_NEEDS_REVIEW',{r['code'] for r in case.findings()})

    def test_explicit_hand_only_crop_does_not_show_a_mouth(self):
        case=self.case();case.shot['picture']='只看门内Image1001的右手，指尖渐渐停稳。'
        case.shot['visibility']['mouth_visible_ids']=['ines']
        self.assertIn('HAND_ONLY_MOUTH_VISIBILITY_NEEDS_REVIEW',{r['code'] for r in case.findings()})
        case.shot['visibility'].update(partial_ids=['ines'],mouth_visible_ids=[])
        self.assertNotIn('HAND_ONLY_MOUTH_VISIBILITY_NEEDS_REVIEW',{r['code'] for r in case.findings()})

    def test_actor_following_in_camera_description_is_not_camera_tracking(self):
        case=self.case()
        for text in ('固定机位看Image1001跟随Image1002经过门口','无需继续跟随'):
            case.shot['photography']['camera_pos']=text
            self.assertNotIn('FIXED_CAMERA_FOLLOW_DESCRIPTION_NEEDS_REVIEW',{r['code'] for r in case.findings()})

    def test_negated_hand_crop_keeps_legal_visible_face(self):
        case=self.case();case.shot['visibility']['mouth_visible_ids']=['ines']
        for text in ('不只看Image1001的右手，也看他的脸','不要只拍Image1001双手，同时保留脸部'):
            case.shot['picture']=text
            self.assertNotIn('HAND_ONLY_MOUTH_VISIBILITY_NEEDS_REVIEW',{r['code'] for r in case.findings()})

    def test_negated_or_future_completion_is_not_completed(self):
        case=self.case();case.unit.update(type='dialogue',text='No la traté como a mi hija.')
        case.shot['speech'][0]['end']=10
        for text in ('Image1001还没听完','Image1001并未听完','Image1001等他说完再答'):
            case.shot['picture']=text
            self.assertNotIn('LIVE_SPEECH_COMPLETION_PHASE_NEEDS_REVIEW',{r['code'] for r in case.findings()})

    def test_closing_quote_without_sentence_end_does_not_certify_completion(self):
        case=self.case();case.unit.update(type='dialogue',text='Dijo «Paula» pero no la llamó.')
        case.shot['speech'][0]['end']=len('Dijo «Paula»')
        case.shot['picture']='Image1001听完这句话。'
        self.assertIn('LIVE_SPEECH_COMPLETION_PHASE_NEEDS_REVIEW',{r['code'] for r in case.findings()})
        case.unit['text']='Dijo «Paula». Pero no la llamó.'
        case.shot['speech'][0]['end']=len('Dijo «Paula».')
        self.assertNotIn('LIVE_SPEECH_COMPLETION_PHASE_NEEDS_REVIEW',{r['code'] for r in case.findings()})

    def test_offscreen_environment_murmur_under_vo_is_not_visible_lip_motion(self):
        case = self.case()
        case.shot['picture'] = 'Image1001双唇紧闭，听见画外走廊有人低声交谈。'
        self.assertEqual(case.findings(), [])

    def changed_space(self, picture, end, *, mode='continuous', episode='01'):
        case = self.case()
        previous = copy.deepcopy(case.shot)
        previous.update(picture=picture, continuity={'end_state': end})
        case.shot['continuity']['mode'] = mode
        case.batch['segments'] = [
            {'id': 'EP01_A', 'episode': '01', 'shots': [previous]},
            {'id': 'EP01_A_next', 'episode': episode, 'shots': [case.shot]}]
        return [r for r in case.findings() if r['code'] == 'REUSED_SPACE_AFTER_CHANGE_NEEDS_REVIEW']

    def test_actual_blind_exit_process_and_end_cannot_hide_unchanged_space(self):
        rows = self.changed_space('两人随Image1202走出诊疗廊，Image1012在轮椅中等到门口不再见她们身影。',
                                  'Image1003与Image1201已离开办公室；Image1012仍在轮椅。')
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['level'], 'warning')
        self.assertIn('前镜末态', rows[0]['detail'])

    def test_result_only_state_change_also_requires_review(self):
        self.assertTrue(self.changed_space('Image1001完成这一动作。', 'Image1001已站起，面朝门。'))

    def test_negative_or_planned_change_does_not_raise_reused_space_warning(self):
        for word in ('没有离开', '尚未起身', '并未站起', '不再转身', '准备离开', '没有再次放下',
                     '没走出', '没能离开', '未能起身', '不必离开', '不能站起', '只是想离开', '仍站稳'):
            with self.subTest(word=word):
                self.assertEqual(self.changed_space('Image1001' + word + '。', 'Image1001仍坐在原位。'), [])

    def test_quoted_message_does_not_count_as_body_movement(self):
        self.assertEqual(self.changed_space('手机显示消息：“站起，然后离开。”', 'Image1001仍坐原位。'), [])

    def test_source_reset_or_actual_new_episode_not_stale_same_scene_space(self):
        for mode, episode in (('ellipsis', '01'), ('scene_change', '01'), ('continuous', '02')):
            with self.subTest(mode=mode, episode=episode):
                self.assertEqual(self.changed_space('Image1001起身离开。', 'Image1001已走出房间。',
                                                   mode=mode, episode=episode), [])


if __name__ == '__main__':
    unittest.main()
