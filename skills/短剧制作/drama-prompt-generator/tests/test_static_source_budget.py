"""Synthetic timing declarations, not static-content or media acceptance."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs, d, pw
from test_workflow167 import fixed_fixture
import column_contract as columns
import fixed_export as fx
from workflow_contract import action_budget_error
from test_source_graphic import graphic_inputs


def static_inputs():
    p,r,b,n,plan=inputs()
    scene=plan['scenes'][0]
    raw=scene['events'][1]['shots'][0]
    raw.update(purpose='保持原消息前的静态等待',picture='Image1004保持原手物姿态，静默看着Prop3008屏幕。',
               speech=[],changes={},action_phases=[],action_seconds=0,sfx='无')
    raw.pop('source_literal_spans')
    raw['photography']['relation']='opening'
    b['story_units']=b['story_units'][1:]
    b['story_units'][0]['text']='Ana mira la pantalla sin moverse.'
    scene['source_ids']=['u2']
    scene['events']=[{'unit_ids':['u2'],'shots':[raw]}]
    scene['initial_state']['a'].update(hands='Image1004左手持Prop3008。',gaze='Prop3008屏幕')
    plan['input_sha256']=d.input_subject(p,r,b,n)
    return p,r,b,n,plan


class StaticSourceBudget(unittest.TestCase):
    def prepare(self,p,r,b,n,plan):
        scene=plan['scenes'][0]
        return d.prepare_shot(scene['events'][0]['shots'][0],scene['initial_state'],n,
            {item['id']:item for item in r['items']},scene,
            units={unit['id']:unit for unit in b['story_units']},
            event=dict(scene['events'][0],shots=[]),batch=b,project=p,resources=r)

    def test_explicit_zero_preserves_full_static_source_coverage_and_normal_duration(self):
        p,r,b,n,plan=static_inputs()
        before=copy.deepcopy((p,r,b,n,plan))
        view=self.prepare(p,r,b,n,plan)
        result=d.compose(p,r,b,n,plan)
        shot=result['segments'][0]['shots'][0]
        self.assertEqual(shot['action_seconds'],0)
        self.assertEqual(shot['action_ids'],['u2'])
        self.assertEqual(shot['duration'],2.4)
        self.assertEqual(view['source_actions'][0]['source_unit']['text'],b['story_units'][0]['text'])
        self.assertIn('无镜内身体过程',view['action_budget_attention'])
        self.assertIn('0不证明语义通过',view['action_budget_attention'])
        self.assertEqual((p,r,b,n,plan),before)
        row=next(row for row in fx.script_reading(result,n,project=p) if row['unit_id']=='u2')
        self.assertEqual([(m['segment'],m['shot']) for m in row['mappings']],[('EP01_A',1)])

    def test_static_choice_is_not_inferred_and_missing_dynamic_budget_still_rejects(self):
        p,r,b,n,plan=static_inputs()
        raw=plan['scenes'][0]['events'][0]['shots'][0]
        raw.pop('action_seconds')
        for call in (lambda:self.prepare(p,r,b,n,plan),lambda:d.compose(p,r,b,n,plan)):
            with self.assertRaisesRegex(ValueError,'ACTION_SECONDS_REQUIRED'):
                call()
        raw['action_seconds']=0
        raw['action_phases']=[{'id':'reach','phase':'ongoing'}]
        for call in (lambda:self.prepare(p,r,b,n,plan),lambda:d.compose(p,r,b,n,plan)):
            with self.assertRaisesRegex(ValueError,'ACTION_TIME_OVERFLOW'):
                call()

    def test_zero_never_waives_real_shot_limits_or_completed_action_restart(self):
        p,r,b,n,plan=static_inputs()
        raw=plan['scenes'][0]['events'][0]['shots'][0]
        raw['duration']=3.1
        with self.assertRaisesRegex(ValueError,'DURATION_OUTSIDE_LIMITS'):
            self.prepare(p,r,b,n,plan)
        p,r,b,n,plan=inputs()
        first=plan['scenes'][0]['events'][0]['shots'][0]
        second=plan['scenes'][0]['events'][1]['shots'][0]
        second['action_phases']=[{'id':first['action_phases'][0]['id'],'phase':'ongoing'}]
        with self.assertRaisesRegex(ValueError,'COMPLETED_ACTION_RESTART'):
            d.compose(p,r,b,n,plan)

    def test_old_invalid_numbers_and_zero_without_source_stay_invalid(self):
        p,r,b,n,plan=static_inputs()
        raw=plan['scenes'][0]['events'][0]['shots'][0]
        for value in (None,False,True,-1,float('nan'),float('inf'),2.5):
            with self.subTest(value=value):
                raw['action_seconds']=value
                with self.assertRaisesRegex(ValueError,'ACTION_TIME_OVERFLOW'):
                    self.prepare(p,r,b,n,plan)
        raw['action_seconds']=0
        raw['action_ids']=[]
        with self.assertRaisesRegex(ValueError,'ACTION_TIME_OVERFLOW'):
            self.prepare(p,r,b,n,plan)
        self.assertIsNone(action_budget_error({'duration':2.4}))

    def test_static_text_clarification_keeps_existing_difference_attention(self):
        p,r,b,n,plan=static_inputs()
        raw=plan['scenes'][0]['events'][0]['shots'][0]
        raw['changes']={'a':{'hands':'Image1004用左掌托住Prop3008，仍在原处。'}}
        view=self.prepare(p,r,b,n,plan)
        self.assertEqual(len(view['known_state_text_differences']),1)
        self.assertIn('核原句、画面及起末态',view['action_budget_attention'])
        # A zero is an author claim; neither equal end states nor these words
        # certify that a real reach-and-return process is absent.
        raw['picture']='Image1004右手伸向门板，又收回原处。'
        view=self.prepare(p,r,b,n,plan)
        self.assertEqual(view['source_actions'][0]['source_unit']['text'],b['story_units'][0]['text'])
        self.assertIn('伸向',view['picture'])
        self.assertIn('0不证明语义通过',view['action_budget_attention'])

    def test_final_check_and_direct_render_reject_explicit_contradictory_budget(self):
        with tempfile.TemporaryDirectory() as folder:
            f=fixed_fixture(Path(folder)/'fixture')
            f.synthetic_auto_contracts=False
            shot=f.b['segments'][0]['shots'][0]
            shot['action_seconds']=0
            shot.setdefault('state_facts',{})['actions']=[{'id':'move','phase':'ongoing'}]
            f.save()
            report=pw.check(f.pp,'draft')
            self.assertIn('ACTION_TIME_OVERFLOW_NO_CLAMP',{e['code'] for e in report['errors']})
            with self.assertRaisesRegex(ValueError,'ACTION_TIME_OVERFLOW'):
                pw.render_segment(dict(f.p,_path=str(f.pp)),f.r,f.b,f.b['segments'][0])
            del shot['action_seconds']
            f.save()
            report=pw.check(f.pp,'draft')
            self.assertNotIn('ACTION_SECONDS_REQUIRED_FOR_PLANNED_ACTION',{e['code'] for e in report['errors']})

    def test_budget_change_retracts_design_without_changing_unannotated_subject(self):
        p,r,b,n,plan=static_inputs()
        shot=d.compose(p,r,b,n,plan)['segments'][0]['shots'][0]
        self.assertNotEqual(columns.design_subject(shot),columns.design_subject(dict(shot,action_seconds=1.2)))
        omitted=copy.deepcopy(shot)
        del omitted['action_seconds']
        self.assertNotEqual(columns.design_subject(shot),columns.design_subject(omitted))

    def test_budget_edit_invalidates_actual_related_local_review_only(self):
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
            last=f.b['segments'][4]['shots'][0]
            last['action_seconds']=1.2
            f.save()
            before={sid:pw.snapshot(f.pp,sid) for sid in ('EP01_A','EP01_E')}
            last['action_seconds']=1.1
            f.save()
            self.assertEqual(before['EP01_A'],pw.snapshot(f.pp,'EP01_A'))
            self.assertNotEqual(before['EP01_E'],pw.snapshot(f.pp,'EP01_E'))

    def test_explicit_static_graphic_hold_keeps_duration_and_cannot_claim_a_fade_phase(self):
        p,r,b,n,plan=graphic_inputs()
        b['story_units']=b['story_units'][1:]
        unit=b['story_units'][0]
        unit['text']='Gold title A Different Contract stays visible for two seconds.'
        scene=plan['scenes'][0]
        scene['source_ids']=['g2']
        scene['environment']['source_ids']=['g2']
        scene['empty_space']='金色原片名已完整可见，黑底保持静止。'
        scene['events'][0]['unit_ids']=['g2']
        raw=scene['events'][0]['shots'][0]
        raw.update(duration=2,action_seconds=0,action_ids=['g2'],action_phases=[],
                   purpose='保留源要求的静止展示',picture='原片名保持完整可见，不新增变化。',
                   end_state='原片名完整可见，黑底和金字保持原状。')
        start=unit['text'].index('A Different Contract')
        raw['source_literal_spans']=[{'unit_id':'g2','start':start,'end':start+len('A Different Contract'),'label':'片名'}]
        plan['input_sha256']=d.input_subject(p,r,b,n)
        result=d.compose(p,r,b,n,plan)
        self.assertEqual(result['segments'][0]['shots'][0]['action_seconds'],0)
        self.assertEqual(result['segments'][0]['shots'][0]['duration'],2)
        raw['action_phases']=[{'id':'fade','phase':'ongoing'}]
        with self.assertRaisesRegex(ValueError,'ACTION_TIME_OVERFLOW'):
            d.compose(p,r,b,n,plan)


if __name__=='__main__': unittest.main()
