"""Finite packing/history controls; these tests never certify creative or media quality."""
import copy
import json
import unittest
from pathlib import Path

from test_first_draft import inputs
import test_first_draft_cli as cli_fixtures
import first_draft as d


class PackingControls(unittest.TestCase):
    def events(self, durations, episode='01'):
        return [{'episode': episode, 'source_ids': ['a'], 'shots': [{'duration': t, 'speech': []}],
                 'seconds': t, 'global_scene': '源场', 'constraints': '', 'sound': ''} for t in durations]

    def seconds(self, groups):
        return [round(sum(e['seconds'] for e in group), 6) for group in groups]

    def test_merge_before_rebalance(self):
        self.assertEqual(self.seconds(d._pack_events_v2(self.events([2]*15), {}, 30)), [30])

    def test_32_seconds_has_no_avoidable_tiny_tail_and_keeps_actual_shots(self):
        events = self.events([3]*10+[2])
        result = d._pack_events_v2(events, {}, 30)
        self.assertEqual(self.seconds(result), [21, 11])
        self.assertEqual([s for g in result for e in g for s in e['shots']], [e['shots'][0] for e in events])
        self.assertEqual(result, d._pack_events_v2(events, {}, 30))

    def test_event_internal_sentence_boundaries_can_remove_short_tail(self):
        events = self.events([24, 10])
        events[0]['shots'] = [{'duration': 2, 'speech': []} for _ in range(12)]
        events[1]['shots'] = [{'duration': 2, 'speech': []} for _ in range(5)]
        self.assertEqual(self.seconds(d._pack_events(events, {}, 30)), [24, 10])
        self.assertEqual(self.seconds(d._pack_events_v2(events, {}, 30)), [22, 12])

    def test_natural_short_episode_different_episodes_and_equal_shots_remain_legal(self):
        self.assertEqual(self.seconds(d._pack_events_v2(self.events([3]*3), {}, 30)), [9])
        result = d._pack_events_v2(self.events([3]*3)+self.events([3]*3, '02'), {}, 30)
        self.assertEqual(self.seconds(result), [9, 9])

    def test_same_sentence_across_silent_shot_is_not_split(self):
        unit = {'id':'u', 'episode':'01', 'type':'vo', 'speaker':'a', 'text':'No me dejes sola.'}
        events = self.events([15, 1.2, 15])
        events[0]['shots'][0]['speech'] = [{'unit_id':'u','start':0,'end':6}]
        events[2]['shots'][0]['speech'] = [{'unit_id':'u','start':6,'end':len(unit['text'])}]
        with self.assertRaisesRegex(ValueError, 'SENTENCE_ATOM_EXCEEDS_SEGMENT'):
            d._pack_events_v2(events, {'u':unit}, 30)


class ActionHistoryControls(unittest.TestCase):
    def test_completed_does_not_restart_but_static_confirmation_is_legal(self):
        history = {'door': {'id':'door','phase':'completed'}}
        before = copy.deepcopy(history)
        with self.assertRaisesRegex(ValueError, 'COMPLETED_ACTION_RESTART'):
            d.advance_action_history(history, [{'id':'door','phase':'start'}])
        self.assertEqual(history, before)
        self.assertEqual(d.advance_action_history(history, list(history.values())), history)
        self.assertEqual(d.advance_action_history(history, []), history)

    def test_ongoing_and_explicit_source_restart_are_not_keyword_banned(self):
        first = d.advance_action_history({}, [{'id':'walk','phase':'ongoing'}])
        self.assertEqual(d.advance_action_history(first, [{'id':'walk','phase':'ongoing'}]), first)
        restart = {'id':'walk','phase':'start','restart_basis':'原稿人物已经返回门口，再次走向桌边。'}
        done = {'walk':{'id':'walk','phase':'completed'}}
        self.assertEqual(d.advance_action_history(done, [restart])['walk'], restart)
        # A supplied reason or fresh ID is not a semantic verdict; source review remains required.

    def test_prefix_rebuild_survives_event_scene_reset_and_json_roundtrip(self):
        p,r,b,n,plan = inputs()
        scene = plan['scenes'][0]
        self.assertEqual(d.action_history_from_plan(plan,0,1)['door_close']['phase'], 'completed')
        second = copy.deepcopy(scene)
        second.update(id='later', reset=True, events=[{'unit_ids':['u2'],'shots':[]}])
        plan['scenes'].append(second)
        self.assertIn('door_close', d.action_history_from_plan(json.loads(json.dumps(plan)),1,0))
        second['episode']='02'
        self.assertEqual(d.action_history_from_plan(plan,1,0), {})

    def test_window_history_is_bound_and_no_input_is_advanced_on_refusal(self):
        p,r,b,n,plan = inputs();scene=plan['scenes'][0]
        cli_fixtures.synthetic_inventory(p,b,[{'id':'EP01_A','episode':'01','people':['a','b']}])
        r['voice_routes'][0].update(state='described',design={'mode':'description_only','description':'本人自然中音'})
        raw = copy.deepcopy(scene['events'][0]['shots'][0])
        raw['action_phases']=[{'id':'door_close','phase':'start'}]
        event={'unit_ids':['u1'],'shots':[]}
        history={'door_close':{'id':'door_close','phase':'completed'}}
        kw=dict(project=p,root=Path('.').resolve(),resources=r,batch=b,event=event,
                previous_camera=None,previous_graphic_frame=None,action_history=history,accepted_prefix=[])
        before=copy.deepcopy((raw,scene,event,history))
        with self.assertRaisesRegex(ValueError,'COMPLETED_ACTION_RESTART'):
            d.prepare_window([raw],scene['initial_state'],n,scene,**kw)
        self.assertEqual((raw,scene,event,history),before)
        one=d.window_subject([raw],scene['initial_state'],n,scene,**kw)
        kw['action_history']={}
        self.assertNotEqual(one,d.window_subject([raw],scene['initial_state'],n,scene,**kw))
        raw['action_phases']=[]
        event['shots']=[{'picture':'先前已收住笑，保持闭唇。','changes':{},'speech':[]}]
        pending=d.prepare_window([raw],scene['initial_state'],n,scene,**kw)
        self.assertEqual(pending['views'][0]['action_attention']['accepted_event_shots'][0]['picture'],
                         '先前已收住笑，保持闭唇。')

    def test_new_formal_window_rejects_missing_inventory_before_any_projection(self):
        p,r,b,n,plan=inputs();scene=plan['scenes'][0]
        raw=copy.deepcopy(scene['events'][0]['shots'][0]);event={'unit_ids':['u1'],'shots':[]}
        before=copy.deepcopy((raw,scene,event))
        with self.assertRaisesRegex(ValueError,'DRAFT_APPEARANCE_NOT_READY'):
            d.prepare_window([raw],scene['initial_state'],n,scene,project=p,root=Path('.').resolve(),
                resources=r,batch=b,event=event,previous_camera=None,previous_graphic_frame=None,action_history={},accepted_prefix=[])
        self.assertEqual((raw,scene,event),before)


class TaskCopyControls(unittest.TestCase):
    def setUp(self):
        self.fixture=cli_fixtures.FirstDraftCliTests('test_actual_cli_initializes_renderer_path_and_preserves_sources')
        self.fixture.setUp();self.addCleanup(self.fixture.temp.cleanup)
        f=self.fixture
        for name,obj in [('resources.json',f.r),('batch.json',f.b)]:
            obj.update(protocol=cli_fixtures.pw.PROTOCOL,project_id=f.p['project_id'])
            cli_fixtures.pw.write(f.root/name,obj)
        f.p['resources']=cli_fixtures.pw.ref(f.root/'resources.json',f.root)
        f.p['batch']=cli_fixtures.pw.ref(f.root/'batch.json',f.root)
        cli_fixtures.pw.write(f.root/'project.json',f.p)

    def copy_task(self):
        import re
        f=self.fixture;target=f.root/'clone'
        text=(Path(d.__file__).resolve().parents[1]/'assets/write-plan.md').read_text(encoding='utf-8')
        block=next(b for b in re.findall(r'```python\n(.*?)\n```',text,re.S) if '# task-copy: actual old root' in b)
        exec(block,{'source_project':f.root/'project.json','new_task':target})
        return target,cli_fixtures.pw.read_task(target/'project.json')

    def test_same_source_current_classification_reuses_only_path_binding(self):
        from workflow_contract import appearance_readiness
        f=self.fixture;before=f.containers();old=copy.deepcopy(f.b['appearances'])
        target,(_,p,_,r,_,b)=self.copy_task()
        self.assertEqual(appearance_readiness(p,r,b,f.n),[])
        for key in ('status','reviewer','basis','coverage','entities'):
            self.assertEqual(b['appearances'][key],old[key])
        self.assertNotEqual(old['subject_sha256'],b['appearances']['subject_sha256'])
        receipt=cli_fixtures.pw.load(target/'work/task_copy_reuse.json')
        self.assertTrue(receipt['classification_reused']);self.assertEqual(before,f.containers())

    def test_pending_is_not_upgraded_or_reused(self):
        f=self.fixture;f.b['appearances']['status']='pending'
        cli_fixtures.pw.write(f.root/'batch.json',f.b);f.p['batch']=cli_fixtures.pw.ref(f.root/'batch.json',f.root)
        cli_fixtures.pw.write(f.root/'project.json',f.p)
        target,(_,p,_,r,_,b)=self.copy_task()
        self.assertEqual(b['appearances']['status'],'pending')
        self.assertFalse(cli_fixtures.pw.load(target/'work/task_copy_reuse.json')['classification_reused'])

    def test_changed_actual_source_cannot_reuse_declared_old_sha(self):
        f=self.fixture;(f.root/'source.json').write_text('[]',encoding='utf-8')
        target,_=self.copy_task()
        self.assertFalse(cli_fixtures.pw.load(target/'work/task_copy_reuse.json')['classification_reused'])


class PartitionPreviewControls(unittest.TestCase):
    def setUp(self):
        self.fixture=cli_fixtures.FirstDraftCliTests('test_actual_cli_initializes_renderer_path_and_preserves_sources')
        self.fixture.setUp();self.addCleanup(self.fixture.temp.cleanup)
        f=self.fixture
        f.plan['construction_contract']=d.CURRENT_CONSTRUCTION_CONTRACT
        f.plan['input_sha256']=d.input_subject(f.p,f.r,f.b,f.n,construction_contract=d.CURRENT_CONSTRUCTION_CONTRACT)
        f.save_plan()

    def preview(self):
        f=self.fixture
        return f.command('--plan',str(f.root/'plan.json'),context=True)

    def finish_decisions(self, preview):
        f=self.fixture
        f.plan['packing_sha256']=preview['packing_sha256']
        f.plan['continuations']={s['id']:{'use':False,'reason':'本段改用门内取景，保留已关门和左手持手机的实际末态。'}
                                 for s in preview['segments']}
        f.save_plan()

    def test_actual_cli_preview_is_read_only_and_formal_requires_decisions(self):
        f=self.fixture;before=f.containers()
        code,preview=self.preview();self.assertEqual(code,0,preview)
        self.assertEqual(preview['status'],'PACKING_PREVIEW_NOT_REVIEWED')
        self.assertEqual(f.containers(),before)
        self.assertFalse((f.root/'candidate.json').exists())
        f.plan['packing_sha256']=preview['packing_sha256'];f.save_plan()
        code,report=f.command();self.assertEqual(code,1,report)
        self.assertIn('CONTINUATION_DECISIONS_REQUIRED',str(report))
        self.assertFalse((f.root/'candidate.json').exists())

    def test_decision_fill_is_not_a_partition_hash_cycle_and_render_stays_a9(self):
        f=self.fixture
        code,preview=self.preview();self.assertEqual(code,0,preview)
        self.finish_decisions(preview)
        code,again=self.preview();self.assertEqual(code,0,again)
        self.assertEqual(preview['packing_sha256'],again['packing_sha256'])
        code,result=f.command();self.assertEqual(code,0,result)
        self.assertFalse(result['quality_verified_by_tool'])
        body=json.loads((f.root/'candidate.json').read_text(encoding='utf-8'))
        self.assertEqual([s['id'] for s in body['segments']],[s['id'] for s in preview['segments']])

    def test_changed_shot_rejects_stale_decisions_and_preview_can_ignore_old_ids(self):
        f=self.fixture;code,preview=self.preview();self.assertEqual(code,0,preview)
        self.finish_decisions(preview)
        f.plan['scenes'][0]['events'][0]['shots'][0]['duration']=2.5;f.save_plan()
        code,result=f.command();self.assertEqual(code,1,result)
        self.assertIn('PACKING_PREVIEW_CHANGED',str(result))
        f.plan['continuations']['EP01_OLD']={'use':False,'reason':'失效旧段'};f.save_plan()
        code,new=self.preview();self.assertEqual(code,0,new)
        self.assertNotEqual(preview['packing_sha256'],new['packing_sha256'])


if __name__=='__main__':
    unittest.main()
