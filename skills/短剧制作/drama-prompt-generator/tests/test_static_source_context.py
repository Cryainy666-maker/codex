"""Synthetic source-attribution controls, never semantic or media approval."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs, d, pw
import column_contract as columns
import fixed_export as fx
from workflow_contract import source_context_errors
from test_workflow167 import fixed_fixture


def example():
    p,r,b,n,plan=inputs()
    p['config']['segment_max']=3
    event=plan['scenes'][0]['events'][1]
    static=copy.deepcopy(event['shots'][0])
    static.update(purpose='确认手机和持握状态仍在',picture='Image1004仍持Prop3008，屏幕停在同一信息。',
                  action_ids=[],speech=[],source_context_ids=['u2'],changes={},action_phases=[])
    static.pop('action_seconds',None)
    static.pop('source_literal_spans',None)
    static['size']='近景'
    static['photography'].update(body='fixed',camera_pos='人物肩后朝手机',camera_angle='肩高俯向屏幕',
        camera_height_m=1.4,camera_distance_m=1.5,composition=['Image1004肩部和Prop3008同框，口部画外'])
    event['shots'].append(static)
    plan['input_sha256']=d.input_subject(p,r,b,n)
    return p,r,b,n,plan


class StaticSourceContext(unittest.TestCase):
    def test_static_source_attribution_needs_no_invented_body_budget(self):
        p,r,b,n,plan=example()
        original=copy.deepcopy((p,r,b,n,plan))
        result=d.compose(p,r,b,n,plan)
        third=result['segments'][2]['shots'][0]
        self.assertEqual(third['source_context_ids'],['u2'])
        self.assertEqual(third['action_ids'],[])
        self.assertNotIn('action_seconds',third)
        scene=plan['scenes'][0]
        event=copy.deepcopy(scene['events'][1])
        event['shots']=event['shots'][:1]
        current=result['segments'][1]['shots'][0]['state_facts']['end']
        view=d.prepare_shot(scene['events'][1]['shots'][1],current,n,{i['id']:i for i in r['items']},scene,
            units={u['id']:u for u in b['story_units']},event=event,project=p)
        self.assertEqual(view['source_context'][0]['source_unit']['text'],b['story_units'][1]['text'])
        self.assertEqual(view['source_actions'],[])
        self.assertEqual((p,r,b,n,plan),original)

    def test_static_reference_never_replaces_original_action_coverage_or_budget(self):
        p,r,b,n,plan=example()
        plan['scenes'][0]['events'][1]['shots'][0]['action_ids']=[]
        with self.assertRaisesRegex(ValueError,'SOURCE_ONSET_ORDER_OR_COVERAGE|SOURCE_ACTION_COVERAGE'):
            d.compose(p,r,b,n,plan)
        p,r,b,n,plan=example()
        plan['scenes'][0]['events'][1]['shots'][0].pop('action_seconds')
        with self.assertRaisesRegex(ValueError,'ACTION_SECONDS_REQUIRED'):
            d.compose(p,r,b,n,plan)

    def test_invalid_source_context_is_rejected_before_compose(self):
        for value in (None,'u2',[None],['u2','u2'],['missing'],['u1']):
            with self.subTest(value=value):
                p,r,b,n,plan=example()
                plan['scenes'][0]['events'][1]['shots'][1]['source_context_ids']=value
                with self.assertRaisesRegex(ValueError,'SOURCE_CONTEXT'):
                    d.compose(p,r,b,n,plan)

    def test_wrong_episode_and_event_are_not_widened_by_static_attribution(self):
        p,r,b,n,plan=example()
        raw=plan['scenes'][0]['events'][1]['shots'][1]
        units={u['id']:u for u in b['story_units']}
        other=dict(units['u2'],id='other',episode='02')
        units['other']=other
        self.assertEqual(source_context_errors(dict(raw,source_context_ids=['other']),units,'01')[0][0],
                         'SOURCE_CONTEXT_EPISODE_WRONG')
        self.assertEqual(source_context_errors(raw,units,'01',allowed=['u1'])[0][0],
                         'SOURCE_CONTEXT_OUTSIDE_EVENT')

    def test_mini_script_includes_static_carrier_and_deduplicates_same_shot(self):
        p,r,b,n,plan=example()
        result=d.compose(p,r,b,n,plan)
        row=next(row for row in fx.script_reading(result,n,project=p) if row['unit_id']=='u2')
        self.assertEqual([(m['segment'],m['shot']) for m in row['mappings']],[('EP01_B',1),('EP01_C',1)])
        self.assertEqual(row['mappings'][1]['source_role'],'context')
        result['segments'][1]['shots'][0]['source_context_ids']=['u2']
        row=next(row for row in fx.script_reading(result,n,project=p) if row['unit_id']=='u2')
        self.assertEqual(len(row['mappings']),2)
        self.assertNotIn('source_role',row['mappings'][0])

    def test_local_reading_and_design_dependencies_include_static_source_only(self):
        p,r,b,n,plan=example()
        result=d.compose(p,r,b,n,plan)
        a=fx.script_reading_subject(result,n,'EP01_A',project=p)
        c=fx.script_reading_subject(result,n,'EP01_C',project=p)
        changed=copy.deepcopy(result)
        changed['story_units'][1]['text']+=' Texto cambiado.'
        self.assertEqual(a,fx.script_reading_subject(changed,n,'EP01_A',project=p))
        self.assertNotEqual(c,fx.script_reading_subject(changed,n,'EP01_C',project=p))
        shot=result['segments'][2]['shots'][0]
        before=columns.design_subject(shot)
        self.assertNotEqual(before,columns.design_subject(dict(shot,source_context_ids=[])))

    def test_scene_context_preserves_actual_sources_and_observations_without_inference(self):
        p,r,b,n,plan=inputs()
        scene=plan['scenes'][0]
        b['story_units'][0].update(scene_id='room',scene_heading='INT. ROOM - AFTERNOON',scene_heading_zh='房内 下午')
        observation={'floor':'浅石面与地毯；木材只在门上','light':'窗侧日光'}
        r['items'][0]['current_reference_observation']=copy.deepcopy(observation)
        raw=scene['events'][0]['shots'][0]
        view=d.prepare_shot(raw,scene['initial_state'],n,{i['id']:i for i in r['items']},scene,
            units={u['id']:u for u in b['story_units']},event=dict(scene['events'][0],shots=[]),project=p)
        self.assertEqual(list(view)[:2],['speech_completion_findings','scene_context'])
        self.assertEqual(view['scene_context']['reference']['current_reference_observation'],observation)
        self.assertEqual(view['scene_context']['basis'],scene['basis'])
        self.assertEqual(view['scene_context']['source_headings'][0]['scene_heading'],'INT. ROOM - AFTERNOON')
        del r['items'][0]['current_reference_observation']
        view=d.prepare_shot(raw,scene['initial_state'],n,{i['id']:i for i in r['items']},scene,
            units={u['id']:u for u in b['story_units']},event=dict(scene['events'][0],shots=[]),project=p)
        self.assertNotIn('current_reference_observation',view['scene_context']['reference'])

    def test_old_unannotated_output_and_prompt_bodies_are_unchanged(self):
        p,r,b,n,plan=example()
        baseline=copy.deepcopy(plan)
        del baseline['scenes'][0]['events'][1]['shots'][1]['source_context_ids']
        old=d.compose(p,r,b,n,baseline)
        new=d.compose(p,r,b,n,plan)
        with tempfile.TemporaryDirectory() as folder:
            names=Path(folder)/'names.json'
            names.write_text(json.dumps(n,ensure_ascii=False),encoding='utf-8')
            p.update(_path=str(Path(folder)/'project.json'))
            p['sources']['names']={'path':'names.json'}
            p['config']['fixed_opening']='现代写实；9:16。'
            r['voice_routes'][0].update(code='Audio1001',resource_id=None)
            for a,c in zip(old['segments'],new['segments']):
                self.assertEqual(pw.render_segment(p,r,old,a),pw.render_segment(p,r,new,c))
        self.assertNotIn('source_context_ids',old['segments'][2]['shots'][0])

    def test_final_check_rejects_malformed_or_wrong_source_without_claiming_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            f=fixed_fixture(Path(folder)/'fixture')
            f.synthetic_auto_contracts=False
            uid=f.b['story_units'][0]['id']
            for value,expected in ((None,'SOURCE_CONTEXT_IDS_INVALID'),([uid,uid],'SOURCE_CONTEXT_IDS_INVALID'),
                                   (['unknown'],'SOURCE_CONTEXT_SOURCE_WRONG'),
                                   ([f.b['story_units'][1]['id']],'SOURCE_CONTEXT_SOURCE_WRONG')):
                with self.subTest(value=value):
                    f.b['segments'][1]['shots'][0]['source_context_ids']=value
                    f.save()
                    report=pw.check(f.pp,'draft')
                    self.assertIn(expected,{e['code'] for e in report['errors']},report)
                    with self.assertRaisesRegex(ValueError,'SOURCE_CONTEXT'):
                        p=dict(f.p,_path=str(f.pp))
                        pw.render_segment(p,f.r,f.b,f.b['segments'][1])

    def test_static_only_local_source_change_invalidates_actual_local_fingerprint(self):
        with tempfile.TemporaryDirectory() as folder:
            f=fixed_fixture(Path(folder)/'fixture')
            f.synthetic_auto_contracts=False
            template=copy.deepcopy(f.b['segments'][1])
            for label in 'CDE':
                segment=copy.deepcopy(template)
                segment.update(id='EP01_'+label,label=label)
                for i,shot in enumerate(segment['shots']):
                    shot['photography']['unit_id']='SYNTHETIC-'+label+'-'+str(i)
                f.b['segments'].append(segment)
            f.b['segments'][4]['shots'][0]['source_context_ids']=[f.b['story_units'][0]['id']]
            f.save()
            before={sid:pw.snapshot(f.pp,sid) for sid in ('EP01_C','EP01_E')}
            p=dict(f.p,_path=str(f.pp))
            target=next(t for t in pw.continuity_targets(f.pp) if t['target']=='shot:EP01_E/shot01')
            self.assertIn('current.source_context',target['fields'])
            self.assertIn(f.b['story_units'][0]['text'],target['fields']['current.source_context'])
            f.raw[0]['scenes'][0]['beats'][0]['es']+=' Sin cambiar la firma.'
            pw.write(f.script,f.raw)
            f.p['sources']['script']=pw.ref(f.script,f.pp.parent)
            f.b['story_units']=pw.normalize_script(f.raw,f.names,True)
            f.save()
            self.assertEqual(before['EP01_C'],pw.snapshot(f.pp,'EP01_C'))
            self.assertNotEqual(before['EP01_E'],pw.snapshot(f.pp,'EP01_E'))

    def test_direct_mini_projection_never_silently_loses_invalid_static_reference(self):
        p,r,b,n,plan=example()
        original=d.compose(p,r,b,n,plan)
        for value in (None,['missing'],['u1'],['u2','u2'],[['u2']]):
            with self.subTest(value=value):
                result=copy.deepcopy(original)
                result['segments'][2]['shots'][0]['source_context_ids']=value
                with self.assertRaisesRegex(ValueError,'SOURCE_CONTEXT'):
                    fx.script_reading(result,n,project=p)
        result=copy.deepcopy(original)
        other=dict(result['story_units'][1],id='other',episode='02')
        result['story_units'].append(other)
        result['segments'][2]['shots'][0]['source_context_ids']=['other']
        with self.assertRaisesRegex(ValueError,'SOURCE_CONTEXT_EPISODE_WRONG'):
            fx.script_reading(result,n,project=p)

    def test_local_reading_keeps_other_segments_valid_context_universe_and_crosslinks(self):
        p,r,b,n,plan=example()
        result=d.compose(p,r,b,n,plan)
        other=dict(result['story_units'][1],id='other',text='Un objeto distinto.',text_zh='另一件物品。')
        result['story_units'].append(other)
        result['segments'][0]['shots'][0]['source_context_ids']=['other']
        full=fx.script_reading(result,n,project=p)
        scoped=fx.script_reading_subject(result,n,'EP01_C',project=p)
        self.assertEqual(scoped,[row for row in full if any(m['segment']=='EP01_C' for m in row['mappings'])])
        self.assertEqual({row['unit_id'] for row in scoped},{'u2'})
        self.assertEqual([m['segment'] for m in scoped[0]['mappings']],['EP01_B','EP01_C'])
        before=copy.deepcopy(scoped)
        other['text']='Otro cambio sin relación.'
        self.assertEqual(before,fx.script_reading_subject(result,n,'EP01_C',project=p))
        # New references are validated against the full source universe, even when
        # only one segment's valid reading rows are returned.
        result['segments'][0]['shots'][0]['source_context_ids']=['unknown']
        with self.assertRaisesRegex(ValueError,'SOURCE_CONTEXT'):
            fx.script_reading_subject(result,n,'EP01_C',project=p)


if __name__=='__main__':
    unittest.main()
