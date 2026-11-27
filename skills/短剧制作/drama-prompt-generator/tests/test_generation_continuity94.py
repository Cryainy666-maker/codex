"""R94 real construction and ledger controls, not semantic or media certification."""
import copy,os,sys,tempfile,unittest
from pathlib import Path
BASE=Path(os.environ.get('DRAMA_TEST_BASE',Path(__file__).resolve().parents[1]));sys.path[:0]=[str(BASE/'scripts'),str(BASE/'tests')]
import first_draft as d
import prompt_workflow as api
import handoff_contract as handoff
from test_first_draft import inputs

class Generation94(unittest.TestCase):
    def two_episodes(self):
        p,r,b,n,plan=inputs();p['target_episodes']=['01','02'];plan['construction_contract']=d.CURRENT_CONSTRUCTION_CONTRACT
        a=plan['scenes'][0];z=copy.deepcopy(a);a['events']=a['events'][:1];a['source_ids']=['u1']
        z.update(id='same-world-episode02',episode='02',source_ids=['u2'],reset=False)
        z['events']=z['events'][1:];z['initial_state']=d.project_state(a['initial_state'],a['events'][0]['shots'][0]['changes'],set(n)|{x['id'] for x in r['items']})['end']
        b['story_units'][1]['episode']='02';plan['scenes'].append(z)
        plan['input_sha256']=d.input_subject(p,r,b,n,construction_contract=plan['construction_contract'])
        return p,r,b,n,plan
    def test_same_scene_episode_cut_keeps_actual_state_and_link(self):
        p,r,b,n,plan=self.two_episodes();result=d.compose(p,r,b,n,plan,preview=True)
        a,z=result['segments'];self.assertEqual(z['shots'][0]['photography']['relation'],'cut')
        self.assertEqual(z['shots'][0]['continuity']['from'],a['id']+'/shot01')
        self.assertEqual(z['shots'][0]['state_facts']['start'],a['shots'][-1]['state_facts']['end'])
        self.assertNotIn('state_reset',z['shots'][0])
        self.assertEqual(z['continuation']['state'],handoff.STATE_MARKER)
    def test_episode_label_cannot_steal_a_new_initial_location(self):
        p,r,b,n,plan=self.two_episodes();plan['scenes'][1]['initial_state']['a']['space']='Invented distant point';plan['input_sha256']=d.input_subject(p,r,b,n,construction_contract=plan['construction_contract'])
        with self.assertRaisesRegex(ValueError,'SCENE_RESET_NEEDS_SOURCE_BASIS'):d.compose(p,r,b,n,plan,preview=True)
    def test_real_explicit_new_time_with_transition_is_legal(self):
        p,r,b,n,plan=self.two_episodes();z=plan['scenes'][1];z['reset']=True;z['initial_state']['a']['space']='Later at the source desk'
        z['events'][0]['shots'][0]['photography']['relation']='opening';z['events'][0]['shots'][0]['transition']='有源省时切至稍后桌前，原关门与人物状态不重新执行'
        result=d.compose(p,r,b,n,plan,preview=True);self.assertEqual(result['segments'][1]['shots'][0]['photography']['relation'],'opening')
    def test_explicit_reset_cannot_use_only_default_cut_caption(self):
        p,r,b,n,plan=self.two_episodes();z=plan['scenes'][1];z['reset']=True;z['events'][0]['shots'][0]['photography']['relation']='opening';z['events'][0]['shots'][0]['transition']='切换至本镜设计取景'
        with self.assertRaisesRegex(ValueError,'SOURCE_RESET_TRANSITION_REQUIRED'):d.compose(p,r,b,n,plan,preview=True)
    def test_legacy_1_keeps_independent_episode_initial_behavior(self):
        p,r,b,n,plan=self.two_episodes();plan['construction_contract']=d.CONSTRUCTION_CONTRACT;z=plan['scenes'][1];z['initial_state']['a']['space']='Legacy independent point';z['events'][0]['shots'][0]['photography']['relation']='opening';plan['input_sha256']=d.input_subject(p,r,b,n,construction_contract=plan['construction_contract'])
        result=d.compose(p,r,b,n,plan,preview=True);self.assertIsNone(result['segments'][1]['shots'][0]['continuity']['from'])
    def test_first_scene_still_opens_without_a_predecessor(self):
        p,r,b,n,plan=inputs();plan['construction_contract']=d.CURRENT_CONSTRUCTION_CONTRACT;plan['input_sha256']=d.input_subject(p,r,b,n,construction_contract=plan['construction_contract']);result=d.compose(p,r,b,n,plan,preview=True);self.assertIsNone(result['segments'][0]['shots'][0]['continuity']['from'])
    def test_history_and_accepted_prefix_survive_episode_in_new_contract(self):
        p,r,b,n,plan=self.two_episodes();history=d.action_history_from_plan(plan,1,0);self.assertIn('door_close',history)
        prefix=d.accepted_prefix_from_plan(plan,1,0);self.assertEqual(prefix[0]['scene_id'],plan['scenes'][0]['id'])
        plan['construction_contract']=d.CONSTRUCTION_CONTRACT
        self.assertNotIn('door_close',d.action_history_from_plan(plan,1,0))
        self.assertTrue(all(x['scene_id']==plan['scenes'][1]['id'] for x in d.accepted_prefix_from_plan(plan,1,0)))
    def test_cross_episode_cut_handoff_uses_actual_prior_not_older_tail(self):
        prev={'id':'EP01_A','episode':'01','shots':[{}]};first={'photography':{'relation':'cut'},'continuity':{'from':'EP01_A/shot01'}};z={'id':'EP02_A','episode':'02','shots':[first],'continuation':{'use':False}}
        self.assertEqual(handoff.predecessors({'segments':[prev,z]})[id(first)],(prev,prev['shots'][0]))
        first['photography']['relation']='opening';self.assertIsNone(handoff.predecessors({'segments':[prev,z]})[id(first)])
class GeometryPreparationEvidence(unittest.TestCase):
    def test_screen_sides_and_contact_facts_are_joined_without_semantic_auto_pass(self):
        p,r,b,n,plan=inputs();scene=plan['scenes'][0];raw=copy.deepcopy(scene['events'][0]['shots'][0]);current=copy.deepcopy(scene['initial_state'])
        current['a']['space']='Facing house, own left child remains on the same side'
        current['a']['hands']='Right hand keeps pressure on the same shoulder'
        items,errors=d.planning_items(r);self.assertEqual(errors,[])
        for picture in ('Image1004正面机位身体左在画面右，按压手袖部分入画。','Image1004正面机位身体左仍在画面左，按压手隐形。'):
            raw['picture']=picture
            v=d.prepare_shot(raw,current,n,items,scene,units={u['id']:u for u in b['story_units']},project=p)
            basis=v['projection_basis']
            self.assertEqual(basis['actual_start']['a'],current['a'])
            self.assertEqual(basis['visibility'],v['visibility'])
            self.assertIn(picture,basis['picture'])
            self.assertNotIn('passed',basis);self.assertNotIn('reviewed',basis)
            basis['actual_start']['a']['hands']='Changed only in view'
            self.assertNotEqual(basis['actual_start']['a']['hands'],current['a']['hands'])

class ActualDependencyInvalidation(unittest.TestCase):
    def test_cross_episode_and_older_tail_invalidate_only_actual_dependencies(self):
        import tempfile
        from pathlib import Path
        from test_workflow import Fixture,w
        import batch_runtime as rt
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)/'task'
            f=Fixture(root);f.p['workflow_contract_version']='1.6.7-a';f.p['target_episodes']=['01','02','03'];f.synthetic_auto_production=False
            base=copy.deepcopy(f.b['segments'][1]); ids=['EP01_A','EP02_A','EP02_B','EP02_C','EP03_A','EP03_B']
            segs=[copy.deepcopy(f.b['segments'][0])]+[copy.deepcopy(base) for _ in ids[1:]]
            previous=None
            for j,(seg,sid) in enumerate(zip(segs,ids)):
             seg.update(id=sid,episode=sid[2:4],label=sid[-1]);seg['continuation'].update(state='全剧首镜持证据' if j==0 else w.STATE_MARKER,use=False,**{'from':None})
             for i,sh in enumerate(seg['shots']):
              if j>=2:sh['speech']=[];sh['action_ids']=[]
              sh['environment']={'kind':'scene','resource_id':'r2','basis':'SYNTHETIC same physical room'}
              sh['photography']={'relation':'opening' if previous is None else 'cut','unit_id':f'u{j}_{i}','viewpoint_key':f'p{j}_{i}','body':sh['motion'],'optics':'none','time_mode':'normal','camera_pos':'门内侧','camera_angle':'斜前','camera_height_m':1.2,'camera_distance_m':2,'lens_mm':50,'aperture':4,'dof':'脸与持纸清楚','composition':['Image1001胸部以上，右手持Prop3001'],'subject_ids':['ines']}
              sh['continuity']['from']=previous;sh['continuity']['mode']='opening' if previous is None else 'continuous';previous=sid+'/shot%02d'%(i+1)
            f.b['segments']=segs;f.save()
            rows=w.continuity_targets(f.pp);keys={x['target'] for x in rows}
            assert 'boundary:EP01_A/shot02->EP02_A/shot01' in keys
            assert 'previous.end_state' in next(x for x in rows if x['target']=='boundary:EP01_A/shot02->EP02_A/shot01')['fields']
            rows0={x['target']:x['subject_sha256'] for x in rows};snap0={sid:rt.local_snapshot(w,f.pp,sid,scope='semantic') for sid in ids}
            f.b['segments'][0]['shots'][-1]['continuity']['end_state']+=' SYNTHETIC changed physical support state.';f.save()
            rows1={x['target']:x['subject_sha256'] for x in w.continuity_targets(f.pp)};snap1={sid:rt.local_snapshot(w,f.pp,sid,scope='semantic') for sid in ids}
            assert rows0['boundary:EP01_A/shot02->EP02_A/shot01']!=rows1['boundary:EP01_A/shot02->EP02_A/shot01']
            assert snap0['EP02_A']!=snap1['EP02_A'];assert snap0['EP03_B']==snap1['EP03_B']
            assert rows0['shot:EP03_B/shot02']==rows1['shot:EP03_B/shot02']
            # Selected older source creates a true graph dependency, independent of immediate story predecessor.
            f.b['segments'][-1]['continuation'].update(use=True,**{'from':'EP01_A'},status='planned',reason='SYNTHETIC select older physical frame; current predecessor remains independent')
            f.save();snap2=rt.local_snapshot(w,f.pp,'EP03_B',scope='semantic');tailkeys={x['target'] for x in w.continuity_targets(f.pp)}
            assert 'tailframe:EP01_A/shot02->EP03_B/shot01' in tailkeys
            f.b['segments'][0]['shots'][-1]['continuity']['end_state']+=' SYNTHETIC older source changed again.';f.save();assert snap2!=rt.local_snapshot(w,f.pp,'EP03_B',scope='semantic')

class ResetPreparationGuard(unittest.TestCase):
    def test_true_reset_after_prefix_cannot_hide_behind_cleared_camera(self):
        from test_generation_window import PrepareWindowTests
        fx=PrepareWindowTests();fx.setUp();raw=copy.deepcopy(fx.raws[0]);scene=copy.deepcopy(fx.scene);scene['reset']=True
        event=scene['events'][0];event['shots']=[]
        items,errors=d.planning_items(fx.r);self.assertEqual(errors,[])
        units={u['id']:u for u in fx.b['story_units']}
        raw['transition']='切换至本镜设计取景'
        with self.assertRaisesRegex(ValueError,'SOURCE_RESET_TRANSITION_REQUIRED'):
            d.prepare_shot(raw,fx.current,fx.n,items,scene,units=units,event=event,project=fx.p,previous_camera=None,accepted_prefix=[{'scene_id':'actual-prior'}])
        raw['transition']='有源省时切至次日屋内，承接治疗后状态'
        v=d.prepare_shot(raw,fx.current,fx.n,items,scene,units=units,event=event,project=fx.p,previous_camera=None,accepted_prefix=[{'scene_id':'actual-prior'}])
        self.assertEqual(v['state_facts']['start'],fx.current)
        raw['transition']='切换至本镜设计取景'
        # Genuine opening with no actual prefix must remain legal.
        d.prepare_shot(raw,fx.current,fx.n,items,scene,units=units,event=event,project=fx.p,previous_camera=None,accepted_prefix=[])

if __name__=='__main__':unittest.main()
