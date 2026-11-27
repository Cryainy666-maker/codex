import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import first_draft as d

class ReviewPageTests(unittest.TestCase):
 def test_page_roundtrip_and_independent_slice(self):
  long='完整源句和动作'*40
  views=[{'state_facts':{'start':{'p':{'pose':'站立'}},'end':{}},'projection_basis':{'actual_start':{'p':{'pose':'站立'}}},'source':long,'accepted_prefix':[{'source':long}],'short':'短','unique':str(i)} for i in range(3)]
  pending={'views':views}; before=copy.deepcopy(pending)
  for a,b in [(0,3),(1,3),(2,3)]:
   page=d.review_window_page(pending,a,b)
   self.assertEqual(d.expand_review_view(page)['views'],views[a:b]);self.assertEqual(pending,before)
   self.assertEqual(page['views'][0]['source'],long)
  self.assertEqual(d.review_window_page(pending,0,3)['views'][1]['short'],'短')
 def test_legacy_reference_and_invalid_refs(self):
  v={'state_facts':{'start':{'a':1}},'projection_basis':{'actual_start':{'a':1}}}
  self.assertEqual(d.expand_review_view(d.review_view(v)),v)
  for ref in ('#/views/0/missing','#/views/0/x','#/views/-1/x'):
   page={'range':[0,1],'total':1,'views':[{'x':{'$ref':ref}}]}
   with self.assertRaises(ValueError): d.expand_review_view(page)
  page={'range':[0,1],'total':1,'views':[{'x':{'$ref':'https://example.invalid/value'}}]}
  self.assertEqual(d.expand_review_view(page),page)
 def test_bad_page(self):
  for a,b in ((0,0),(-1,1),(0,2),(False,1)):
   with self.assertRaises(ValueError):d.review_window_page({'views':[{}]},a,b)
