"""Wiring and local review dependency controls; no real review/media approval."""
import contextlib
import copy
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from test_first_draft import inputs
from test_workflow import Fixture, w
import first_draft as d
from handoff_contract import visual_reference_scope


class ActualWriterWiring(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()
        self.scene=self.plan['scenes'][0]
        self.raw=self.scene['events'][0]['shots'][0]
        template=(Path(__file__).resolve().parents[1]/'assets/write-plan.md').read_text(encoding='utf-8')
        self.snippet=next(s for s in re.findall(r'```python\n(.*?)\n```',template,re.S)
                          if 'from first_draft import prepare_shot' in s)

    def scope(self,row):
        return dict(raw=copy.deepcopy(self.raw),row=copy.deepcopy(row),
            current=copy.deepcopy(self.scene['initial_state']),names=self.n,previous_camera=None,
            items={x['id']:x for x in self.r['items']},scene=self.scene,
            units={x['id']:x for x in self.b['story_units']},batch=self.b, event={'unit_ids':['u1'],'shots':[]},
            project=self.p,project_path=Path('current-project.json'),resources=self.r)

    def execute(self,scope):
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(self.snippet,'unchanged real writer block','exec'),scope)

    def test_upstream_vo_choices_reach_raw_prepare_and_compose_through_actual_snippet(self):
        self.b['story_units'][0]['type']='vo'
        self.raw.pop('action_seconds');self.raw.pop('action_phases')
        choice=dict(self.raw,action_seconds=1.7,action_phases=[{'id':'door_close','phase':'completed'}])
        scope=self.scope(choice);before=copy.deepcopy(choice)
        self.execute(scope)
        self.assertEqual(scope['raw']['action_seconds'],1.7)
        self.assertEqual(scope['view']['action_phases'],choice['action_phases'])
        self.assertEqual(scope['view']['source_speech'][0]['source_unit']['type'],'vo')
        self.scene['events'][0]['shots'][0]=scope['raw']
        self.plan['input_sha256']=d.input_subject(self.p,self.r,self.b,self.n)
        final=d.compose(self.p,self.r,self.b,self.n,self.plan)['segments'][0]['shots'][0]
        self.assertEqual(final['action_seconds'],1.7)
        self.assertEqual(final['state_facts']['actions'],choice['action_phases'])
        self.assertEqual(choice,before)

    def test_static_row_does_not_create_budget_keys(self):
        self.raw.pop('action_seconds');self.raw.pop('action_phases')
        self.raw.update(changes={},picture='Image1004静立门内。')
        scope=self.scope(self.raw);self.execute(scope)
        self.assertNotIn('action_seconds',scope['raw'])
        self.assertNotIn('action_phases',scope['raw'])
        self.assertFalse(scope['view']['action_seconds_provided'])

    def test_explicit_upstream_none_overrides_old_raw_budget_and_rejects_before_advancing(self):
        row=dict(self.raw,action_seconds=None)
        scope=self.scope(row);before=copy.deepcopy(scope['current'])
        with self.assertRaisesRegex(ValueError,'ACTION_TIME_OVERFLOW'):
            self.execute(scope)
        self.assertIsNone(scope['raw']['action_seconds'])
        self.assertEqual(scope['current'],before)
        self.assertEqual(self.raw['action_seconds'],2.2)

    def commit(self,scope):
        template=(Path(__file__).resolve().parents[1]/'assets/write-plan.md').read_text(encoding='utf-8')
        snippet=next((s for s in re.findall(r'```python\n(.*?)\n```',template,re.S)
                      if '# writer-commit: next tool invocation' in s),None)
        self.assertIsNotNone(snippet,'The writer must return its view before a separate commit invocation.')
        exec(compile(snippet,'actual later writer invocation','exec'),scope)

    def test_preparation_returns_without_advancing_or_writing_the_shot(self):
        scope=self.scope(self.raw);before=copy.deepcopy(scope['current'])
        self.execute(scope)
        self.assertNotEqual(scope['view']['state_facts']['end'],before)
        self.assertEqual(scope['current'],before)
        self.assertEqual(scope['event']['shots'],[])

    def test_later_commit_writes_the_read_raw_and_its_state_once(self):
        scope=self.scope(self.raw);self.execute(scope)
        end=copy.deepcopy(scope['view']['state_facts']['end'])
        self.commit(scope)
        self.assertEqual(scope['current'],end)
        self.assertEqual(scope['event']['shots'],[scope['raw']])
        self.assertIsNot(scope['event']['shots'][0],scope['raw'])
        self.assertEqual(scope['current']['b'],self.scene['initial_state']['b'])

    def test_rejected_reprepare_cannot_commit_a_stale_previous_view(self):
        scope=self.scope(self.raw);self.execute(scope)
        before=copy.deepcopy(scope['current'])
        scope['row']['action_seconds']=None
        with self.assertRaisesRegex(ValueError,'ACTION_TIME_OVERFLOW'):
            self.execute(scope)
        self.assertIsNone(scope['view'])
        with self.assertRaises(TypeError):self.commit(scope)
        self.assertEqual(scope['current'],before)
        self.assertEqual(scope['event']['shots'],[])

    def test_static_commit_keeps_valid_hands_and_gaze_without_inventing_motion(self):
        self.raw.update(changes={},picture='Image1004仍在门内等候。',speech=[])
        self.raw.pop('action_seconds');self.raw.pop('action_phases')
        self.scene['initial_state']['a']['gaze']='看向门外访客'
        scope=self.scope(self.raw);before=copy.deepcopy(scope['current'])
        self.execute(scope);self.commit(scope)
        self.assertEqual(scope['current'],before)
        self.assertFalse(scope['view']['action_seconds_provided'])

    def test_graphic_frame_advances_only_in_the_later_invocation(self):
        from test_source_graphic import graphic_inputs
        project,resources,batch,names,plan=graphic_inputs()
        scene=plan['scenes'][0];raw=scene['events'][0]['shots'][0]
        scope=dict(raw=copy.deepcopy(raw),row=copy.deepcopy(raw),current={},names=names,previous_camera=None,
            items={x['id']:x for x in resources['items']},scene=scene,
            units={x['id']:x for x in batch['story_units']},batch=batch,graphic_frame=None,event={'unit_ids':list(scene['source_ids']),'shots':[]},
            project=project,project_path=Path('current-graphic-project.json'),resources=resources)
        self.execute(scope)
        self.assertIsNone(scope['graphic_frame'])
        self.assertEqual(scope['event']['shots'],[])
        self.commit(scope)
        self.assertEqual(scope['graphic_frame'],scope['view']['end_state'])
        self.assertEqual(scope['current'],{})
        self.assertEqual(len(scope['event']['shots']),1)


class NameInterpretationDependencies(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='SYNTHETIC-name-scope-')
        self.f=Fixture(Path(self.tmp.name)/'fixture')
        self.f.p['workflow_contract_version']='1.6.7-a'
        base=copy.deepcopy(self.f.b['segments'][1])
        for letter in 'CDEF':
            seg=copy.deepcopy(base);seg.update(id='EP01_'+letter,label=letter)
            self.f.b['segments'].append(seg)
        self.f.names['test_box']={'name':'银海鸟胸针小盒'}
        self.f.r.setdefault('pending_images',[]).append({'id':'test_box_ref','entity_id':'test_box',
            'kind':'prop','code':'Prop3999','name':'试验小盒','file':None})
        target=self.f.b['segments'][4]
        target['shots'].append(copy.deepcopy(target['shots'][0]))
        target['shots'][1]['resource_ids'].append('test_box_ref')
        target['shots'][1]['picture']='银海鸟胸针小盒等她取用。'
        previous=None
        for seg in self.f.b['segments']:
            for i,shot in enumerate(seg['shots']):
                shot['continuity']['from']=previous;previous=w.shot_key(seg,i)
        self.save()

    def tearDown(self):self.tmp.cleanup()

    def save(self):
        w.write(self.f.name_file,self.f.names)
        self.f.p['sources']['names']=w.ref(self.f.name_file,self.f.pp.parent)
        self.f.save()

    def old(self):
        report=w.review_ledger(self.f.pp)
        report['items'][0]['checks']['codes'].update(status='fail',reason='SYNTHETIC retained failure marker')
        return report

    def test_name_flag_changes_shot_and_shared_header_dependencies_not_unrelated_fail(self):
        old=self.old()
        self.f.names['test_box']['visual_name_complete']=True;self.save()
        new=w.review_ledger(self.f.pp,old)
        for key in ('shot:EP01_E/shot01','shot:EP01_E/shot02'):
            self.assertIn(key,new['refresh']['recheck'])
            row=next(x for x in new['items'] if x['target']==key)
            self.assertEqual(row['checks']['codes']['status'],'pending')
        first=old['items'][0]['target']
        self.assertIn(first,new['refresh']['retained'])
        self.assertEqual(new['items'][0]['checks']['codes']['status'],'fail')
        pool=new['evidence_pool']['shot:EP01_E/shot01']
        scope=json.loads(pool['fields']['current.segment.visual_reference_scope'])
        self.assertIn('银海鸟胸针小盒',scope['complete_names'])

    def test_unrelated_name_and_dictionary_key_order_do_not_reset_targets(self):
        old=self.old()
        self.f.names['unused']={'name':'未在本任务使用的人','visual_name_complete':True}
        self.f.names={k:dict(reversed(list(v.items()))) for k,v in reversed(list(self.f.names.items()))}
        self.save();new=w.review_ledger(self.f.pp,old)
        self.assertEqual(new['refresh']['recheck'],[])
        self.assertEqual(new['items'][0]['checks']['codes']['status'],'fail')

    def test_cosmetic_renderer_wording_keeps_semantic_failure_and_targets(self):
        old=self.old();original=w.MOUTH
        try:
            w.MOUTH=original+' '
            new=w.review_ledger(self.f.pp,old)
        finally:w.MOUTH=original
        self.assertEqual(new['refresh']['recheck'],[])
        self.assertEqual(new['items'][0]['checks']['codes']['status'],'fail')

    def test_header_first_shot_priority_is_retained_even_with_same_resource_union(self):
        names={'left':{'name':'同名盒'},'right':{'name':'同名盒'}}
        items={k:dict(id=k,entity_id=k,kind='prop',code=code)
               for k,code in [('left','Prop3101'),('right','Prop3102')]}
        shots=[{'resource_ids':['left'],'visible_ids':[]},{'resource_ids':['right'],'visible_ids':[]}]
        a=visual_reference_scope(names,items,{'shots':shots})
        b=visual_reference_scope(names,items,{'shots':list(reversed(shots))})
        self.assertEqual({x['resource_id'] for x in a['resource_forms']},{x['resource_id'] for x in b['resource_forms']})
        self.assertEqual(a['aliases']['同名盒'],['Prop3101'])
        self.assertEqual(b['aliases']['同名盒'],['Prop3102'])
        self.assertNotEqual(a['header_initial'],b['header_initial'])


if __name__=='__main__':unittest.main()
