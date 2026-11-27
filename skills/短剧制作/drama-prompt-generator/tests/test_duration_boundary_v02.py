import unittest,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from workflow_contract import shot_duration_allowed,action_budget_error
class DurationBoundaryTests(unittest.TestCase):
 def test_normal_short_and_limits(self):
  for value in (.1,.7,.93,1.2,3):
   self.assertTrue(shot_duration_allowed({'duration':value,'visible_ids':['p'],'action_ids':['a']},{},1.2,3))
  for value in (3.00000001,0,-1,float('nan'),float('inf'),True):
   self.assertFalse(shot_duration_allowed({'duration':value},{},1.2,3,epsilon=1e-7))
  self.assertTrue(shot_duration_allowed({'duration':.7},{},3,1.2))
  self.assertFalse(shot_duration_allowed({'duration':1.3},{},3,1.2))
 def test_action_budget_still_applies(self):
  shot={'duration':.7,'action_seconds':.8,'action_ids':['a'],'action_phases':[]}
  self.assertEqual(action_budget_error(shot),'ACTION_TIME_OVERFLOW_NO_CLAMP')
