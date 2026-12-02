from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest
import zipfile
from tag_tools import extract, read_json, review_digest, sha, validate


class TagChecks(unittest.TestCase):
    def setUp(self):
        temp_root=Path(r'C:/example/workspace/CodexData/temp'); temp_root.mkdir(parents=True,exist_ok=True)
        self.temp=TemporaryDirectory(dir=temp_root,prefix='drama-tags-test-')
        self.addCleanup(self.temp.cleanup)
        self.p=Path(self.temp.name)/'script.docx'
        with zipfile.ZipFile(self.p,'w') as z:
            z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>第01集：开始</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>丈夫没有</w:t></w:r><w:r><w:t>出轨。</w:t></w:r></w:p></w:tc></w:tr></w:tbl><w:p><w:r><w:t>第02集：结束</w:t></w:r></w:p></w:body></w:document>')
        self.catalog_path=Path(__file__).parents[1]/'references'/'xingtu-catalog.json'
        self.c=read_json(self.catalog_path); self.h=sha(self.catalog_path)
        def item(name,id): return {'name':name,'id':id,'reason':'婚姻主线','basis':'semantic','scope':'主线','evidence':[{'source':'script','paragraph':2,'quote':'丈夫没有出轨。'}]}
        drama={'key':'A','title':'测试剧','sources':[{'key':'script','path':str(self.p),'sha256':sha(self.p)}],
               'coverage':{'source':'script','expected_episodes':[1,2],'reviewed_episodes':[1,2]},
               'business':{g['name']:[] for g in self.c['business']},
               'algorithm':{'level1':item('女生短剧','2'),'level2':item('现代言情','6'),'level3':item('家庭伦理','526')},
               'fourth':{g['name']:[] for g in self.c['algorithm']['fourth']},'category':[],'pending':[],
               'semantic_review':{'reviewed':True,'reviewer':'test','notes':'仅测试结构，不证明语义','conflicts':[]}}
        drama['semantic_review']['candidate_sha256']=review_digest(drama)
        drama['semantic_review']['catalog_sha256']=self.h
        self.plan={'catalog_sha256':self.h,'dramas':[drama]}

    def run_plan(self,plan=None): return validate(plan or self.plan,self.c,self.h)
    def test_docx_table_runs_and_valid_plan(self):
        data=extract(self.p)
        self.assertEqual(data['paragraphs'][1]['text'],'丈夫没有出轨。')
        self.assertEqual(data['episode_numbers'],[1,2])
        self.assertEqual(self.run_plan()['structural_status'],'PASS')
    def test_wrong_parent_tertiary(self):
        self.plan['dramas'][0]['algorithm']['level3'].update(name='追妻火葬场',id='509')
        self.assertIn('UNKNOWN_OR_WRONG_ID_NAME:level3:509',self.run_plan()['dramas'][0]['errors'])
    def test_same_name_cross_group_id(self):
        item=deepcopy(self.plan['dramas'][0]['algorithm']['level3']);item.update(name='家庭主妇',id='217')
        self.plan['dramas'][0]['business']['人物设定']=[item]
        self.assertEqual(self.run_plan()['structural_status'],'FAIL')
    def test_fabricated_quote_and_location(self):
        pick=self.plan['dramas'][0]['algorithm']['level3']
        pick['evidence'][0]['quote']='丈夫确实出轨。'
        self.assertEqual(self.run_plan()['structural_status'],'FAIL')
        pick['evidence'][0]['paragraph']=999
        self.assertTrue(any('INVALID_EVIDENCE_LOCATION' in e for e in self.run_plan()['dramas'][0]['errors']))
    def test_source_and_catalog_drift(self):
        self.plan['dramas'][0]['sources'][0]['sha256']='old'
        self.assertEqual(self.run_plan()['structural_status'],'FAIL')
        self.plan['catalog_sha256']='old'
        self.assertIn('CATALOG_HASH_MISMATCH',self.run_plan()['errors'])
    def test_single_and_multiple_types(self):
        d=self.plan['dramas'][0]; d['algorithm']['level3']=[d['algorithm']['level3']]
        d['fourth']['风格']={}
        errors=self.run_plan()['dramas'][0]['errors']
        self.assertTrue(any('INVALID_SELECTION_OBJECT:level3' in e for e in errors))
        self.assertTrue(any('MULTISELECT_REQUIRES_LIST' in e for e in errors))
    def test_batch_isolation_and_duplicate_key(self):
        other=deepcopy(self.plan['dramas'][0]);other['key']='B'
        other['algorithm']['level3']['evidence'][0]['source']='another-drama-source'
        self.plan['dramas'].append(other)
        report=self.run_plan()
        self.assertEqual(report['dramas'][0]['structural_status'],'PASS')
        self.assertEqual(report['dramas'][1]['structural_status'],'FAIL')
        other['key']='A'
        self.assertIn('MISSING_OR_DUPLICATE_DRAMA_KEY',self.run_plan()['dramas'][1]['errors'])
    def test_pending_and_incomplete_reading(self):
        self.plan['dramas'][0]['pending']=['平台待释义']
        self.assertEqual(self.run_plan()['dramas'][0]['handoff_status'],'NEEDS_ATTENTION')
        self.plan['dramas'][0]['coverage']['reviewed_episodes']=[1]
        self.assertEqual(self.run_plan()['structural_status'],'FAIL')
    def test_semantics_are_not_automatically_claimed(self):
        self.plan['dramas'][0]['semantic_review']['reviewed']=False
        r=self.run_plan()['dramas'][0]
        self.assertEqual(r['structural_status'],'PASS')
        self.assertEqual(r['semantic_status'],'NEEDS_REVIEW')
        self.assertEqual(r['handoff_status'],'NEEDS_ATTENTION')
    def test_changed_selection_cannot_reuse_old_review(self):
        d=self.plan['dramas'][0]
        item=deepcopy(d['algorithm']['level3'])
        item.update(name='出轨',id='119',reason='无效推断但真实引文')
        d['fourth']['情节'].append(item)
        r=self.run_plan()['dramas'][0]
        self.assertEqual(r['structural_status'],'PASS')
        self.assertEqual(r['semantic_status'],'STALE_REVIEW')
        self.assertEqual(r['handoff_status'],'NEEDS_ATTENTION')


if __name__=='__main__': unittest.main(verbosity=2)
