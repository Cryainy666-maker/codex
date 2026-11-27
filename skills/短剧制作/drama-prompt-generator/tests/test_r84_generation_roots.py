"""Actual early context and shared finite controls; never a semantic quality pass."""
import copy
import unittest
from pathlib import Path

from test_first_draft import inputs
from test_first_draft_cli import synthetic_inventory
import first_draft as d
import column_contract as columns
import text_contract
from production_contract import tail_source_errors
from test_r83_generation import PartitionPreviewControls


class TailSourceControls(unittest.TestCase):
    def test_nonuse_has_no_tail_source_but_previous_state_is_independent(self):
        self.assertEqual(tail_source_errors({'use':False,'from':'EP01_A'},['EP01_A']),['NONCONTINUATION_HAS_SOURCE'])
        self.assertEqual(tail_source_errors({'use':False,'from':None},['EP01_A']),[])
        self.assertEqual(tail_source_errors({'use':False},[]),[])

    def test_earlier_and_adjacent_planned_sources_legal_future_self_unknown_refused(self):
        for source in ['EP01_A','EP01_B']:
            self.assertEqual(tail_source_errors({'use':True,'from':source,'status':'planned'},['EP01_A','EP01_B']),[])
        for source in [None,'EP01_C','EP99_A']:
            self.assertIn('CONTINUATION_SOURCE_INVALID',tail_source_errors({'use':True,'from':source,'status':'planned'},['EP01_A','EP01_B']))
        self.assertEqual(tail_source_errors({'use':True,'from':'EP01_A','status':'verified'},['EP01_A']),['CONTINUATION_STATUS_INVALID'])

    def test_actual_compose_rejects_nonuse_source_before_creating_candidate(self):
        control=PartitionPreviewControls('test_decision_fill_is_not_a_partition_hash_cycle_and_render_stays_a9')
        control.setUp();self.addCleanup(control.doCleanups)
        code,preview=control.preview();self.assertEqual(code,0,preview)
        control.finish_decisions(preview)
        f=control.fixture;sid=preview['segments'][0]['id']
        f.plan['continuations'][sid]['from']='EP01_PREVIOUS';f.save_plan()
        before=f.containers()
        code,result=f.command();self.assertEqual(code,1,result)
        self.assertIn('NONCONTINUATION_HAS_SOURCE',str(result))
        self.assertEqual(f.containers(),before)
        self.assertFalse((f.root/'candidate.json').exists())


class CurrentStateControls(unittest.TestCase):
    def test_unknown_current_state_refused_before_projection_without_mutation(self):
        current={'prop_row_077': {'space':'证物袋置于检查桌'}}
        before=copy.deepcopy(current)
        with self.assertRaisesRegex(ValueError,'DRAFT_STATE_ID_OR_FIELDS:prop_row_077'):
            d.project_state(current,{}, {'K_matrix_077'})
        self.assertEqual(current,before)

    def test_invalid_current_fields_and_shapes_refused(self):
        for current in [None, [], {'unknown':{}}, {'a':{'unknown':'位置'}}, {'a':'站着'}]:
            with self.subTest(current=current), self.assertRaises(ValueError):
                d.project_state(current,{}, {'a'})

    def test_empty_and_partial_state_and_gaze_clear_remain_valid(self):
        self.assertEqual(d.project_state({}, {}, set()), {'start':{}, 'end':{}})
        current={'a':{'gaze':'b'},'prop':{'space':'桌上'}}
        projected=d.project_state(current,{'a':{'gaze':None}}, {'a','prop'})
        self.assertEqual(projected['end']['a'],{})
        self.assertEqual(d.project_state(projected['end'],{}, {'a','prop'})['end'],projected['end'])
        self.assertEqual(current['a']['gaze'],'b')
        self.assertEqual(d.project_state({'a':{'gaze':None}}, {}, {'a'})['end'], {'a':{'gaze':None}})


class PrefixControls(unittest.TestCase):
    def test_formal_history_cannot_silently_drop_real_prefix(self):
        p,r,b,n,plan=inputs();scene=plan['scenes'][0]
        raw=copy.deepcopy(scene['events'][0]['shots'][0]);event={'unit_ids':['u1'],'shots':[]}
        before=copy.deepcopy((raw,event))
        with self.assertRaisesRegex(ValueError,'DRAFT_ACCEPTED_PREFIX_REQUIRED'):
            d.prepare_window([raw],scene['initial_state'],n,scene,project=p,root=Path('.').resolve(),
                resources=r,batch=b,event=event,previous_camera=None,previous_graphic_frame=None,
                action_history={})
        self.assertEqual((raw,event),before)

    def test_implicit_expression_survives_event_scene_reset_and_restore(self):
        p,r,b,n,plan=inputs()
        scene=plan['scenes'][0]
        scene['events'][0]['shots'][0].update(picture='Image1004已收住笑，闭唇。', changes={}, action_phases=[])
        prefix=d.accepted_prefix_from_plan(plan,0,1)
        self.assertIn('已收住笑',prefix[0]['picture'])
        self.assertEqual(prefix[0]['source_ids'],['u1'])
        import json
        self.assertEqual(prefix,d.accepted_prefix_from_plan(json.loads(json.dumps(plan)),0,1))
        second=copy.deepcopy(scene);second.update(id='s2',reset=True,events=[{'unit_ids':['u2'],'shots':[]}])
        plan['scenes'].append(second)
        self.assertIn('已收住笑',d.accepted_prefix_from_plan(plan,1,0)[0]['picture'])
        second['episode']='02'
        self.assertEqual(d.accepted_prefix_from_plan(plan,1,0),[])

    def test_prefix_changes_invalidate_window_and_provisional_calls_do_not_mutate(self):
        p,r,b,n,plan=inputs();scene=plan['scenes'][0]
        synthetic_inventory(p,b,[{'id':'EP01_A','episode':'01','people':['a','b']}])
        r['voice_routes'][0].update(state='described',design={'mode':'description_only','description':'本人自然中音'})
        raw=copy.deepcopy(scene['events'][0]['shots'][0]);raw['action_phases']=[]
        event={'unit_ids':['u1'],'shots':[]}
        prefix=[{'picture':'先前收笑。','changes':{},'speech':[]}]
        kw=dict(project=p,root=Path('.').resolve(),resources=r,batch=b,event=event,
                previous_camera=None,previous_graphic_frame=None,action_history={},accepted_prefix=prefix)
        original=copy.deepcopy(prefix)
        one=d.window_subject([raw],scene['initial_state'],n,scene,**kw)
        pending=d.prepare_window([raw],scene['initial_state'],n,scene,**kw)
        self.assertEqual(prefix,original)
        self.assertEqual(pending['views'][0]['action_attention']['accepted_prefix'],original)
        prefix[0]['picture']='另一次源触发后重新发笑。'
        self.assertNotEqual(one,d.window_subject([raw],scene['initial_state'],n,scene,**kw))


class VoiceTailControls(unittest.TestCase):
    def findings(self,picture,kind='dialogue',end=2.7):
        unit={'id':'u','type':kind,'text':'Sí.','speaker':'a'}
        return text_contract.speech_completion_findings(picture,'',
            [{'unit_id':'u','start':0,'end':3,'window_start':0,'window_end':end}],{'u':unit},'test',
            duration=2.8,action_seconds=1.2)

    def test_complete_sentence_does_not_hide_only_point_one_seconds_for_after_actions(self):
        rows=self.findings('Image1004听完承诺，松开紧绷的唇线，再垂眼。')
        row=next(x for x in rows if x['code']=='POST_SPEECH_ACTION_WINDOW_NEEDS_REVIEW')
        self.assertEqual(row['remaining_seconds'],.1)
        self.assertEqual(row['action_seconds'],1.2)
        self.assertEqual(row['level'],'warning')

    def test_no_fixed_reaction_time_threshold_or_automatic_acceptance(self):
        rows=self.findings('Image1004听完回答，起身走向门。',end=.7)
        self.assertTrue(rows)
        self.assertEqual(rows[0]['remaining_seconds'],2.1)

    def test_simultaneous_previous_waiting_negative_literals_and_narration_are_not_after_action(self):
        for picture in ['Image1004边听边垂眼。','Image1004听完上一句，垂眼。',
                        'Image1004等他说完再起身，本镜仍坐着。','Image1004尚未听完，维持坐姿。']:
            with self.subTest(picture=picture):self.assertEqual(self.findings(picture),[])
        self.assertEqual(self.findings('Image1004听完回答，垂眼。','vo'),[])
        self.assertEqual(self.findings('Image1004听完回答，垂眼。','os'),[])


class AxisControls(unittest.TestCase):
    def errors(self,body,direction):
        return columns._motion_errors({'motion':body,'photography':{'body':body,'optics':'none',
            'time_mode':'normal','direction':direction}})

    def test_explicit_camera_diagonal_or_both_axes_rejected(self):
        for body,direction in [('tilt','原地向左上俯仰，从手跟到两掌接触处'),
                               ('pan','原地向右下摇镜，跟到脚边'),
                               ('tilt','先向上摇，再向左横摇'),
                               ('pan','向右横摇，同时向上俯仰')]:
            with self.subTest(body=body,direction=direction):
                self.assertIn('COLUMN_MOTION_DIRECTION_AXIS_MISMATCH',self.errors(body,direction))

    def test_camera_origin_target_subject_and_negation_do_not_imply_second_axis(self):
        for direction in ['从左侧机位向上俯仰，落在左上方手部',
                          '原地向上俯仰，手向左上移动但摄影机不横摇',
                          '不向左上俯仰，原地仅向上俯仰',
                          '原地向上俯仰，不向左横摇']:
            with self.subTest(direction=direction):self.assertEqual(self.errors('tilt',direction),[])


if __name__=='__main__':unittest.main()
