"""Actual resource labels must not inherit an unrelated generic inventory name."""
import copy
import tempfile
import unittest
from pathlib import Path
from test_workflow import Fixture,w


class ResourceDisplayNames(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='SYNTHETIC-resource-names-')
        self.f=Fixture(Path(self.tmp.name)/'fixture')
        self.f.p['_path']=str(self.f.pp)
        self.f.names['evidence']={'name':'护理欠费'}
        self.f.names['HALL']={'name':'通用场景'}
        w.write(self.f.name_file,self.f.names)
        self.f.p['workflow_contract_version']='1.6.7-a'
        next(r for r in self.f.r['items'] if r['id']=='r3')['name']='债务通知'
        next(r for r in self.f.r['items'] if r['id']=='r2')['name']='医院走廊'

    def tearDown(self):self.tmp.cleanup()

    def rows(self):return w.segment_rows(self.f.p,self.f.r,self.f.b,self.f.b['segments'][0])

    def test_distinct_prop_files_keep_distinct_current_labels(self):
        original=next(r for r in self.f.r['items'] if r['id']=='r3')
        for n,label in enumerate(('预约单','护理账单','入职消息'),4):
            row=copy.deepcopy(original);row.update(id='r'+str(n),code='Prop300'+str(n),name=label)
            row['file']['path']='distinct-'+str(n)+'.png'
            self.f.r['items'].append(row)
            self.f.b['segments'][0]['shots'][0]['resource_ids'].append(row['id'])
        rows={r['code']:r for r in self.rows()}
        self.assertEqual([rows[c]['name'] for c in ('Prop3001','Prop3004','Prop3005','Prop3006')],['债务通知','预约单','护理账单','入职消息'])
        self.assertEqual(len({rows[c]['file']['path'] for c in ('Prop3001','Prop3004','Prop3005','Prop3006')}),4)

    def test_scene_current_name_and_character_audio_identity(self):
        rows={r['code']:r for r in self.rows()}
        self.assertEqual(rows['Scene2001']['name'],'医院走廊')
        self.assertEqual(rows['Image1001']['name'],'Inés')

    def test_legacy_keeps_previous_display(self):
        self.f.p['workflow_contract_version']='1.6.5-a'
        rows={r['code']:r for r in self.rows()}
        self.assertEqual(rows['Prop3001']['name'],'护理欠费')
        self.assertEqual(rows['Scene2001']['name'],'通用场景')

    def test_historical_prop_definition_uses_its_actual_label(self):
        for sh in self.f.b['segments'][1]['shots']:
            sh['resource_ids'].remove('r3')
        self.f.b['segments'][0]['shots'][-1]['continuity']['end_state']='Image1001站在门口，Prop3001在右手。'
        rows=w.handoff_data(self.f.p,self.f.r,self.f.b,self.f.b['segments'][1])['rows']
        self.assertEqual(next(r for r in rows if r['code']=='Prop3001')['name'],'债务通知')


if __name__=='__main__':unittest.main()
