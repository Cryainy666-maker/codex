"""Sound source context and dependency controls; no listening or semantic pass."""
import copy
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs, d
from test_workflow import Fixture, w
import text_contract


class SoundContext86Tests(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()
        self.scene=self.plan['scenes'][0]
        self.raw=copy.deepcopy(self.scene['events'][0]['shots'][0])
        self.units={u['id']:u for u in self.b['story_units']}
        self.items=d.planning_items(self.r)[0]

    def view(self,prefix=None):
        return d.prepare_shot(self.raw,self.scene['initial_state'],self.n,self.items,self.scene,
            units=self.units,project=self.p,accepted_prefix=prefix)

    def test_previous_sound_and_source_are_exposed_without_invented_verdict(self):
        previous={'scene_id':'s1','soundscape':'细雨持续','sfx':'门锁已落下一次短响',
                  'picture':'锁舌落下','action_ids':['u2'],'speech':[]}
        self.raw['sfx']='承接同一次锁舌短响的余尾，不重新起音'
        prefix=[previous];before=copy.deepcopy((prefix,self.raw))
        v=self.view(prefix)['sound_context']
        self.assertEqual(v['previous']['sfx'],previous['sfx'])
        self.assertEqual(v['previous']['source_actions'],[self.units['u2']])
        self.assertEqual(v['last_declared_event']['sfx'],previous['sfx'])
        self.assertEqual(v['history_scope'],'accepted_episode_prefix')
        self.assertEqual((prefix,self.raw),before)
        self.assertNotIn('verified',v);self.assertNotIn('semantic_pass',v)

    def test_same_word_tail_environment_again_and_drum_are_not_keyword_rejected(self):
        previous={'sfx':'单次短击','soundscape':'细雨','action_ids':[]}
        for value in ['承接同一次短击余尾，不重新起音','细雨持续，不重新起声','原动作再次敲门，响第二次短击',
                      '沿用既有鼓点，到接触点加重该拍后停止','线索显露时单次低沉短击，短尾收住']:
            with self.subTest(value=value):
                self.raw['sfx']=value
                v=self.view([previous])
                self.assertEqual(v['sound_context']['sfx'],value)
                self.assertEqual(v['sound_context']['previous']['sfx'],'单次短击')

    def test_unknown_scope_does_not_become_opening_or_full_history(self):
        c=self.view()['sound_context']
        self.assertEqual(c['history_scope'],'unknown');self.assertIsNone(c['previous'])

    def test_malformed_opted_in_history_rejects_before_reading_sound(self):
        for prefix in ('future plan', {}, ['future plan'], [None]):
            with self.subTest(prefix=prefix), self.assertRaisesRegex(ValueError, 'DRAFT_ACCEPTED_PREFIX_REQUIRED'):
                self.view(prefix)

    def test_breath_in_sfx_locates_source_without_invented_rejection_or_pass(self):
        for text in ('保持自然呼吸', '原场录音机播放呼吸声'):
            with self.subTest(text=text):
                self.raw['sfx']=text
                view=self.view()
                self.assertEqual(view['sound_context']['sfx'], text)
                self.assertIn('nonverbal_voice_attention',view['sound_context'])
                self.assertNotIn('errors',view['sound_context'])
        self.raw['sfx']='室内底声持续'
        self.assertNotIn('nonverbal_voice_attention',self.view()['sound_context'])

    def test_restored_plan_prefix_keeps_sound_across_event_and_scene(self):
        self.plan['scenes'][0]['events'][0]['shots'][0]['sfx']='一次门响'
        prefix=d.accepted_prefix_from_plan(self.plan,0,1)
        self.assertEqual(prefix[0]['sfx'],'一次门响')
        self.assertEqual(prefix[0]['soundscape'],self.scene['soundscape'])
        self.assertEqual(prefix[-1]['sfx'],'无')
        c=self.view(prefix)['sound_context']
        self.assertEqual(c['previous']['sfx'],'无')
        self.assertEqual(c['last_declared_event']['sfx'],'一次门响')
        changed=copy.deepcopy(prefix);changed[0]['sfx']='已撤掉一次门响'
        self.assertNotEqual(self.view(changed)['sound_context'],c)

    def test_window_provisional_prefix_carries_actual_sound_for_next_shot(self):
        raws=[copy.deepcopy(e['shots'][0]) for e in self.scene['events']]
        raws[0]['sfx']='关门接触时一次短响';raws[1]['sfx']='承接该次短响余尾'
        event={'unit_ids':list(self.scene['source_ids']),'shots':[]}
        result=d.prepare_window(raws,self.scene['initial_state'],self.n,self.scene,
            project=self.p,root=Path('synthetic-sound-window').resolve(),resources=self.r,batch=self.b,
            event=event,previous_camera=None,previous_graphic_frame=None,accepted_prefix=[])
        self.assertEqual(result['views'][1]['sound_context']['previous']['sfx'],raws[0]['sfx'])
        self.assertEqual(result['views'][1]['sound_context']['previous']['soundscape'],self.scene['soundscape'])
        self.assertEqual(event['shots'],[])


class SoundDependency86Tests(unittest.TestCase):
    def test_sfx_change_invalidates_own_and_real_next_boundary_but_not_distant_shot(self):
        with tempfile.TemporaryDirectory() as root:
            f=Fixture(Path(root)/'task')
            before={t['target']:t for t in w.continuity_targets(f.pp)}
            a,b=f.b['segments'];a['shots'][-1]['sfx']='接触完成时一次干脆短击';f.save()
            after={t['target']:t for t in w.continuity_targets(f.pp)}
            own='shot:'+w.shot_key(a,len(a['shots'])-1)
            nextkey='shot:'+w.shot_key(b,0)
            far='shot:'+w.shot_key(b,1)
            self.assertNotEqual(before[own]['subject_sha256'],after[own]['subject_sha256'])
            self.assertNotEqual(before[nextkey]['subject_sha256'],after[nextkey]['subject_sha256'])
            self.assertEqual(before[far]['subject_sha256'],after[far]['subject_sha256'])
            self.assertEqual(after[nextkey]['fields']['previous.sfx'],a['shots'][-1]['sfx'])


class WorkNote86Tests(unittest.TestCase):
    def test_actual_post_generation_and_tail_status_notes_are_not_copyable_plot(self):
        for text in ('生成后保持原状态，待实际画面核验', '无采用尾帧', '尚无已采用尾帧'):
            with self.subTest(text=text):
                self.assertTrue(text_contract.image_work_note(text))

    def test_normal_no_tail_plan_and_protected_original_words_are_retained(self):
        for text in ('不使用上一段尾帧；从新取景承接已完成动作',
                     'Prop3001显示“无采用尾帧”', 'Prop3001写着：“生成后待实际画面核验。”'):
            with self.subTest(text=text):
                self.assertFalse(text_contract.image_work_note(text))


if __name__=='__main__':unittest.main()
