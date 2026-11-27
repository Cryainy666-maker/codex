import unittest,sys,copy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from workflow_contract import shot_duration_allowed
from production_contract import camera_unit_cap
class TimingSafetyTests(unittest.TestCase):
 def test_every_numeric_input_rejects_without_exception(self):
  for index in range(3):
   for bad in (10**500,float('nan'),float('inf'),True):
    vals=[.7,1.2,3]; vals[index]=bad
    self.assertFalse(shot_duration_allowed({'duration':vals[0]}, {}, vals[1], vals[2]))
  for duration in (.1,.7,.93,1.2,3):self.assertTrue(shot_duration_allowed({'duration':duration},{},1.2,3))
 def test_exception_keeps_scoped_replacement_and_file_check(self):
  project={'project_id':'p'};unit={'unit_id':'u','targets':['a','b']}; checks=[];errors=[]
  def file_check(source,root,where):
   checks.append((source,where))
   if not source:errors.append(('missing_source',where))
  def err(*x):errors.append(x)
  original={'project_id':'p','unit_id':'u','max_seconds':2.5,'targets':['a','b'],'reason':'reason','source':{'path':'evidence'}}
  for value,expected in ((2.5,2.5),(1.5,1.5),(5,3)):
   row=dict(original,max_seconds=value); checks.clear();errors.clear()
   self.assertEqual(camera_unit_cap(project,{'exceptions':[row]},unit,2,None,file_check,err),expected)
   self.assertEqual(len(checks),1);self.assertEqual(errors,[])
  self.assertEqual(camera_unit_cap(project,{},unit,2,None,file_check,err),2)
  for changes in ({'project_id':'other'},{'targets':['a']},{'source':None}):
   row=dict(original,**changes); checks.clear();errors.clear()
   camera_unit_cap(project,{'exceptions':[row]},unit,2,None,file_check,err)
   self.assertTrue(errors)
   self.assertEqual(bool(checks), 'source' in changes)
