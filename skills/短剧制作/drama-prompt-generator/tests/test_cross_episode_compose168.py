import copy
import sys
import unittest
from pathlib import Path

runtime = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(runtime / "scripts"))
sys.path.insert(0, str(runtime / "tests"))
import first_draft as draft
from test_first_draft import inputs

class CrossEpisodeCompose168(unittest.TestCase):
 def scenario(self,*,contract=None,relation='cut',same_episode=False,reset=True):
  p,r,b,n,plan=inputs();contract=contract or draft.CURRENT_CONSTRUCTION_CONTRACT
  p['target_episodes']=['01'] if same_episode else ['01','02'];b['story_units'][1]['episode']='01' if same_episode else '02';b['construction_contract']=plan['construction_contract']=contract
  first=plan['scenes'][0];second=copy.deepcopy(first);first['events']=first['events'][:1];first['source_ids']=['u1']
  second.update(id='second',episode='01' if same_episode else '02',reset=reset,source_ids=['u2'],basis='源文本明确切至室内桌前查阅屏幕。');second['events']=second['events'][1:]
  second['initial_state']=draft.project_state(first['initial_state'],first['events'][0]['shots'][0]['changes'],set(n)|{x['id'] for x in r['items']})['end']
  raw=second['events'][0]['shots'][0];raw['photography']['relation']=relation;raw['transition']='切到室内桌前，人物拿着手机查看屏幕。';plan['scenes'].append(second);plan['input_sha256']=draft.input_subject(p,r,b,n,construction_contract=contract)
  return p,r,b,n,plan
 def complete(self,args):
  p,r,b,n,plan=args;result=draft.compose(p,r,b,n,plan,preview=True);plan['packing_sha256']=draft.packing_subject(plan,result['segments']);plan['continuations']={x['id']:{'use':False,'reason':'源画在新场景使用当前镜头，自行建立人物与空间。'} for x in result['segments']};return draft.compose(p,r,b,n,plan)
 def test_cross_episode_cut_preview_and_final(self):
  args=self.scenario();result=self.complete(args);self.assertEqual([x['episode'] for x in result['segments']],['01','02']);self.assertEqual(result['segments'][1]['shots'][0]['photography']['relation'],'cut')
 def test_true_independent_source_opening_preserved(self):
  args=self.scenario(relation='opening');result=self.complete(args);self.assertEqual(result['segments'][1]['shots'][0]['photography']['relation'],'opening')
 def test_legacy_episode_opening_preserved(self):
  args=self.scenario(contract=draft.CONSTRUCTION_CONTRACT,relation='opening');result=draft.compose(*args);self.assertEqual(result['segments'][1]['shots'][0]['photography']['relation'],'opening')
 def test_continued_across_episode_without_false_reset(self):
  args=self.scenario(reset=False);result=self.complete(args);shot=result['segments'][1]['shots'][0]
  self.assertEqual(shot['photography']['relation'],'cut');self.assertNotIn('state_reset',shot);self.assertEqual(shot['continuity']['from'],'EP01_A/shot01')
 def test_same_episode_opening_cannot_be_smuggled_by_reset(self):
  args=self.scenario(relation='opening',same_episode=True,reset=True)
  with self.assertRaisesRegex(ValueError,'DRAFT_SOURCE_RESET_REQUIRES_CUT'):draft.compose(*args,preview=True)
 def test_independent_opening_requires_specific_transition(self):
  args=self.scenario(relation='opening');args[4]['scenes'][1]['events'][0]['shots'][0]['transition']='切镜'
  with self.assertRaisesRegex(ValueError,'DRAFT_SOURCE_RESET_TRANSITION_REQUIRED'):draft.compose(*args,preview=True)
 def test_action_history_not_cleared_across_new_episode(self):
  args=self.scenario();args[4]['scenes'][1]['events'][0]['shots'][0]['action_phases']=[{'id':'door_close','phase':'start'}]
  with self.assertRaisesRegex(ValueError,'DRAFT_COMPLETED_ACTION_RESTART'):draft.compose(*args,preview=True)
 def test_same_episode_fake_opening_rejected(self):
  args=self.scenario(relation='opening',same_episode=True,reset=False)
  with self.assertRaisesRegex(ValueError,'DRAFT_OPENING_RELATION_WRONG|DRAFT_SCENE_RESET_NEEDS_SOURCE_BASIS'):draft.compose(*args,preview=True)
if __name__=='__main__':unittest.main(verbosity=2)

