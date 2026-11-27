"""Provisional event windows; no model reading, content or media certification."""
import contextlib
import copy
import io
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from test_first_draft import inputs
from test_source_graphic import graphic_inputs
import test_first_draft_cli as cli_fixtures
import test_generation_camera_context as camera_fixtures
import first_draft as d
import prompt_workflow as pw
from handoff_contract import VisualReferenceError


class PrepareWindowTests(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raws = [copy.deepcopy(e['shots'][0]) for e in self.scene['events']]
        self.event = {'unit_ids': list(self.scene['source_ids']), 'shots': []}
        self.current = copy.deepcopy(self.scene['initial_state'])
        self.camera = None
        self.frame = None
        self.root = Path('synthetic-window-root').resolve()

    def kwargs(self):
        return dict(project=self.p, root=self.root, resources=self.r, batch=self.b,
                    event=self.event, previous_camera=self.camera, previous_graphic_frame=self.frame)

    def prepare(self, raws=None):
        return d.prepare_window(self.raws if raws is None else raws, self.current,
                                self.n, self.scene, **self.kwargs())

    def subject(self):
        return d.window_subject(self.raws, self.current, self.n, self.scene, **self.kwargs())

    def objects(self):
        return copy.deepcopy((self.raws, self.current, self.n, self.scene, self.kwargs()))

    def accept_for_fixture(self, pending):
        # Synthetic writer assignment only; not an API, reading ACK or semantic pass.
        self.assertEqual(self.subject(), pending['subject_sha256'])
        self.event['shots'].extend(copy.deepcopy(pending['shots']))
        self.current = copy.deepcopy(pending['next']['current'])
        self.camera = copy.deepcopy(pending['next']['previous_camera'])
        self.frame = copy.deepcopy(pending['next']['graphic_frame'])

    def test_full_formal_sequence_equals_window_and_mutates_no_inputs(self):
        before = self.objects()
        pending = self.prepare()
        items, problems = d.planning_items(self.r)
        self.assertEqual(problems, [])
        current, camera, frame = copy.deepcopy((self.current, self.camera, self.frame))
        prefix = copy.deepcopy(self.event)
        views = []
        for raw in self.raws:
            view = d.prepare_shot(raw, current, self.n, items, self.scene,
                units={u['id']: u for u in self.b['story_units']}, previous_camera=camera,
                previous_graphic_frame=frame, event=prefix, batch=self.b,
                project=self.p, root=self.root, resources=self.r)
            views.append(view)
            current = copy.deepcopy(view['state_facts']['end'])
            camera = copy.deepcopy(view['camera_context'])
            prefix['shots'].append(copy.deepcopy(raw))
        self.assertEqual(pending['views'], views)
        self.assertEqual(pending['next'], dict(current=current, previous_camera=camera, graphic_frame=frame))
        self.assertEqual(self.objects(), before)
        pending['shots'][0]['picture'] = 'Changed returned copy'
        pending['next']['current']['a']['hands'] = 'Changed returned copy'
        self.assertEqual(self.objects(), before)
        self.assertNotEqual(pending['next']['current'], pending['views'][-1]['state_facts']['end'])

    def test_failed_later_shot_preserves_exception_detail_and_all_inputs(self):
        self.raws[1]['picture'] = 'Beto转身。'
        self.raws[1]['visibility']['offscreen_ids'] = []
        before = self.objects()
        with self.assertRaises(VisualReferenceError) as caught:
            self.prepare()
        self.assertEqual(caught.exception.code, 'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION')
        self.assertIn('preparation:picture', caught.exception.where)
        self.assertEqual(self.objects(), before)

    def test_prefix_and_all_actual_dependencies_invalidate_subject(self):
        original = self.subject()
        mutations = [
            lambda: self.raws[0].update(picture='另一个当前动作'),
            lambda: self.current['a'].update(gaze='门口'),
            lambda: self.event['shots'].append(copy.deepcopy(self.raws[0])),
            lambda: self.event.update(unit_ids=['u1']),
            lambda: self.scene.update(soundscape='另一个声场'),
            lambda: self.scene.update(description='另一个环境'),
            lambda: self.p['config'].update(shot_max=2.8),
            lambda: self.r['items'][0].update(selection='pending'),
            lambda: self.n['a'].update(name='Anita'),
            lambda: self.b['story_units'][0].update(text='Otra frase.'),
            lambda: setattr(self, 'camera', {'changed': True}),
            lambda: setattr(self, 'frame', '已显示的图文帧'),
            lambda: setattr(self, 'root', self.root/'different-root')]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                self.setUp(); current = self.subject()
                mutate(); self.assertNotEqual(self.subject(), current)

    def test_unrelated_future_event_is_not_a_window_dependency(self):
        before = self.subject()
        self.scene['events'].append({'unit_ids': ['u2'], 'shots': [{'future': 'not selected'}]})
        self.assertEqual(self.subject(), before)

    def test_partial_windows_equal_whole_without_advancing_on_prepare(self):
        whole = self.prepare()
        first = self.prepare(self.raws[:1])
        self.assertEqual(self.event['shots'], [])
        self.raws, remaining = self.raws[:1], self.raws[1:]
        self.accept_for_fixture(first)
        self.raws = remaining
        second = self.prepare()
        self.assertEqual(first['views'] + second['views'], whole['views'])
        self.assertEqual(second['next'], whole['next'])
        self.camera = None
        with self.assertRaisesRegex(ValueError, 'OPENING_RELATION'):
            self.prepare()

    def split_speech(self, gap=0):
        text = 'Hola mundo.'
        self.b['story_units'][0]['text'] = text
        first, second = self.raws
        first['speech'][0].update(start=0, end=5, window_start=0, window_end=2.4-gap)
        second['speech'] = [dict(first['speech'][0], start=5, end=len(text), window_start=0, window_end=2.4)]
        second['action_ids'] = []
        second.pop('source_literal_spans', None)
        self.event['unit_ids'] = ['u1']

    def test_internal_provisional_prefix_and_actual_previous_window_both_check_gap(self):
        self.split_speech()
        self.assertEqual(self.prepare()['views'][1]['speech_gap_findings'], [])
        self.split_speech(gap=.3)
        before = self.objects()
        with self.assertRaisesRegex(ValueError, 'IN_SENTENCE_GAP'):
            self.prepare()
        self.assertEqual(self.objects(), before)
        first = self.prepare(self.raws[:1])
        self.raws, remaining = self.raws[:1], self.raws[1:]
        self.accept_for_fixture(first)
        self.raws = remaining
        with self.assertRaisesRegex(ValueError, 'IN_SENTENCE_GAP'):
            self.prepare()

    def test_vo_partial_view_offscreen_relation_and_missing_audio_are_legal(self):
        self.b['story_units'][0]['type'] = 'vo'
        self.raws[0].update(picture='Image1004右手扶门，保持沉默。')
        self.raws[0]['visibility'].update(partial_ids=['a'], mouth_visible_ids=[])
        self.r['voice_routes'][0].update(code=None, resource_id=None, state='pending')
        view = self.prepare(self.raws[:1])['views'][0]
        self.assertEqual(view['visibility']['offscreen_ids'], ['b'])
        self.assertEqual(view['source_speech'][0]['source_unit']['type'], 'vo')
        self.assertIsNotNone(view['sound_context']['narration_mouth_instruction'])

    def test_trusted_recurring_image_guard_and_unknown_classification_keep_original_boundary(self):
        self.n['a']['direct_description']='imageB 门内本人文字外观'
        self.raws[0]['resource_ids']=[]
        self.raws[0]['context_resource_ids']=['actor']
        self.prepare(self.raws[:1])  # No trusted inventory: do not invent a classification.
        cli_fixtures.synthetic_inventory(self.p,self.b,[
            {'id':'EP01_A','episode':'01','people':['a','b']},
            {'id':'EP01_B','episode':'01','people':['a']}])
        before=self.objects()
        with self.assertRaisesRegex(ValueError,'RECURRING_VISIBLE_PERSON_REQUIRES_IMAGE'):
            self.prepare(self.raws[:1])
        self.assertEqual(self.objects(),before)
        self.raws[0]['resource_ids']=['actor'];self.raws[0]['context_resource_ids']=[]
        self.prepare(self.raws[:1])

    def test_used_single_route_retains_legacy_none_rejection(self):
        cli_fixtures.synthetic_inventory(self.p,self.b,[{'id':'EP01_A','episode':'01','people':['a','b']}])
        route=self.r['voice_routes'][0]
        route.update(state='described',code=None,resource_id=None,
                     design={'mode':'description_only','description':'本人自然中音'})
        self.prepare(self.raws[:1])
        route['design']['sample_video']=None
        with self.assertRaisesRegex(ValueError,'DRAFT_VOICE_CLASSIFICATION'):
            self.prepare(self.raws[:1])
        self.raws[0]['speech']=[]
        self.prepare(self.raws[:1])  # Unused route is not a generated sample request.

    def test_static_empty_delta_stays_legal_and_does_not_invent_changes(self):
        self.raws[0]['changes'] = {}
        pending = self.prepare(self.raws[:1])
        self.assertEqual(pending['views'][0]['state_changes'], {})
        self.assertEqual(pending['next']['current'], self.current)

    def test_graphic_frame_survives_window_and_event_boundaries(self):
        self.p, self.r, self.b, self.n, self.plan = graphic_inputs()
        self.scene = self.plan['scenes'][0]
        first = copy.deepcopy(self.scene['events'][0]['shots'][0])
        first.update(duration=1.5, action_seconds=1.5, end_state='金字片名已完整显现。')
        second = copy.deepcopy(first)
        second.update(end_state='片名字已消失，画幅恢复纯黑。', source_literal_spans=[])
        second['photography']['relation'] = 'continue'
        self.raws=[first, second]; self.current={}
        self.event={'unit_ids':['g1','g2'],'shots':[]}
        whole=self.prepare()
        self.assertEqual(whole['views'][1]['space'],first['end_state'])
        self.raws=[first]; pending=self.prepare();self.accept_for_fixture(pending)
        self.event={'unit_ids':['g1','g2'],'shots':[]};self.raws=[second]
        self.assertEqual(self.prepare()['views'][0]['space'],first['end_state'])
        self.frame=None
        self.assertEqual(self.prepare()['views'][0]['space'],self.scene['empty_space'])

    def test_bad_shapes_and_midflight_dependency_change_do_not_return_pending(self):
        for invalid in (None, [], {}, [None]):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError,'WINDOW_SHOTS_REQUIRED'):
                self.prepare(invalid) if invalid is not None else d.prepare_window(None,self.current,self.n,self.scene,**self.kwargs())
        original=d.prepare_shot
        def changed(*args,**kwargs):
            view=original(*args,**kwargs)
            self.scene['soundscape']='External concurrent edit'
            return view
        with patch.object(d,'prepare_shot',side_effect=changed), self.assertRaisesRegex(ValueError,'WINDOW_INPUT_CHANGED'):
            self.prepare(self.raws[:1])

    def test_window_prechecks_voice_but_cannot_replace_final_source_coverage(self):
        self.prepare(self.raws[:1])
        truncated=copy.deepcopy(self.plan)
        truncated['scenes'][0]['events']=truncated['scenes'][0]['events'][:1]
        with self.assertRaisesRegex(ValueError,'SOURCE_ONSET_ORDER_OR_COVERAGE'):
            d.compose(self.p,self.r,self.b,self.n,truncated)
        self.raws[0]['speech'][0]['voice_id']='unknown_route'
        with self.assertRaisesRegex(ValueError,'DRAFT_VOICE_ROUTE'):
            self.prepare(self.raws[:1])
        self.plan['scenes'][0]['events'][0]['shots'][0]=self.raws[0]
        with self.assertRaisesRegex(ValueError,'DRAFT_VOICE_ROUTE'):
            d.compose(self.p,self.r,self.b,self.n,self.plan)

    def test_window_success_cannot_waive_final_continuous_camera_cap(self):
        self.p['config']['camera_policy']={'max_seconds':3}
        first,second=self.raws
        second['photography']=copy.deepcopy(first['photography'])
        second['photography']['relation']='continue';second['size']=first['size']
        self.prepare()
        self.plan['scenes'][0]['events']=[{'unit_ids':self.event['unit_ids'],'shots':self.raws}]
        self.plan['input_sha256']=d.input_subject(self.p,self.r,self.b,self.n)
        with self.assertRaisesRegex(ValueError,'CONTINUOUS_CAMERA_UNIT_TOO_LONG'):
            d.compose(self.p,self.r,self.b,self.n,self.plan)


class WindowTemplateTests(unittest.TestCase):
    def setUp(self):
        fixture=cli_fixtures.FirstDraftCliTests('runTest');fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.f=fixture
        text=(Path(__file__).resolve().parents[1]/'assets/write-plan.md').read_text('utf8')
        blocks=re.findall(r'```python\n(.*?)\n```',text,re.S)
        self.prepare=next(b for b in blocks if b.startswith('# window-prepare:'))
        self.read=next(b for b in blocks if b.startswith('# window-read:'))
        self.commit=next(b for b in blocks if b.startswith('# window-commit:'))
        self.save=next(b for b in blocks if b.startswith('# writer-save:'))
        self.restore=next(b for b in blocks if b.startswith('# writer-restore:'))
        scene=fixture.plan['scenes'][0]
        raws=[copy.deepcopy(e['shots'][0]) for e in scene['events']]
        event={'unit_ids':list(scene['source_ids']),'shots':[]}
        scene['events']=[event]
        self.scope=dict(window_raws=raws,current=copy.deepcopy(scene['initial_state']),names=fixture.n,
            scene=scene,project=fixture.p,project_path=fixture.root/'project.json',resources=fixture.r,
            batch=fixture.b,event=event,plan=fixture.plan,scene_index=0,event_index=0,
            writer_path=fixture.root/'writer.json',
            previous_camera=None,graphic_frame=None,page_start=0,page_stop=1)

    def execute(self,block):
        output=io.StringIO()
        with contextlib.redirect_stdout(output):exec(block,self.scope)
        return output.getvalue()

    def writer(self):
        return copy.deepcopy([self.scope[k] for k in ['current','event','previous_camera','graphic_frame','plan']])

    def restart_writer(self):
        self.execute(self.save)
        self.scope={key:self.scope[key] for key in ('writer_path','project_path')}
        self.execute(self.restore)
        self.scope.update(page_start=0,page_stop=len(self.scope['pending']['views']))

    def test_actual_snippets_page_full_views_then_only_commit_frozen_shots(self):
        before=self.writer();first=json.loads(self.execute(self.prepare))
        self.assertEqual(d.expand_review_view(first)['views'],self.scope['pending']['views'][:1]);self.assertEqual(before,self.writer())
        self.scope.update(page_start=1,page_stop=2)
        last=json.loads(self.execute(self.read));self.assertEqual(d.expand_review_view(last)['views'],self.scope['pending']['views'][1:])
        raw=copy.deepcopy(self.scope['pending']['shots']);end=copy.deepcopy(self.scope['pending']['next'])
        self.execute(self.commit)
        self.assertEqual(self.scope['event']['shots'],raw)
        self.assertEqual(self.scope['current'],end['current']);self.assertIsNone(self.scope['pending'])
        self.assertEqual(self.f.command(context=True)[0],0)

    def test_current_raw_prefix_and_state_change_refuse_without_writer_progress(self):
        mutations=[lambda:self.scope['window_raws'][0].update(picture='new selection after view'),
            lambda:self.scope['pending']['shots'][0].update(picture='edited stored raw'),
            lambda:self.scope['event']['shots'].append(copy.deepcopy(self.scope['window_raws'][0])),
            lambda:self.scope['current']['a'].update(gaze='new starting direction'),
            lambda:self.scope.update(previous_camera={'stale':'camera'}),
            lambda:self.scope.update(graphic_frame='other graphic start')]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                self.setUp();self.execute(self.prepare);mutate();before=self.writer()
                with self.assertRaisesRegex(ValueError,'WINDOW_INPUT_CHANGED'):self.execute(self.commit)
                self.assertEqual(self.writer(),before)

    def test_restored_pending_reads_actual_sources_and_cannot_rebind_changed_disk(self):
        self.execute(self.prepare)
        self.restart_writer()
        self.execute(self.read)
        before=self.writer()
        source=self.f.root/'source.json'
        source.write_text(source.read_text('utf8')+' ',encoding='utf8')
        with self.assertRaisesRegex(ValueError,'INTAKE_FILE_CHANGED'):self.execute(self.commit)
        self.assertEqual(self.writer(),before)
        self.assertIsNotNone(self.scope['pending'])

    def test_restored_modified_writer_prefix_is_not_the_prepared_version(self):
        self.execute(self.prepare)
        self.restart_writer()
        self.scope['event']['shots'].append(copy.deepcopy(self.scope['window_raws'][0]))
        before=self.writer()
        with self.assertRaisesRegex(ValueError,'WINDOW_INPUT_CHANGED'):self.execute(self.commit)
        self.assertEqual(self.writer(),before)

    def test_window_output_still_uses_actual_formal_cli_and_has_no_audio_requirement(self):
        self.execute(self.prepare);self.execute(self.commit)
        self.assertIs(self.scope['plan'],self.f.plan)
        self.assertIs(self.scope['event'],self.f.plan['scenes'][0]['events'][0])
        self.f.save_plan();before=self.f.containers()
        code,result=self.f.command('--report',str(self.f.root/'window-candidate-report.json'))
        self.assertEqual(code,0,result)
        self.assertFalse(result['quality_verified_by_tool']);self.assertFalse(result['media_verified'])
        self.assertEqual(self.f.containers(),before)
        candidate=pw.load(self.f.root/'candidate.json')
        self.assertEqual(candidate['appearances']['status'],'pending')
        self.assertEqual(sum(len(s['shots']) for s in candidate['segments']),2)

    def test_restored_unchanged_window_commits_and_invalid_page_does_not_count_as_read(self):
        self.execute(self.prepare)
        self.scope['pending']=json.loads(json.dumps(self.scope['pending'],ensure_ascii=False))
        self.scope.update(page_start=0,page_stop=99)
        with self.assertRaisesRegex(ValueError,'WINDOW_PAGE_RANGE'):self.execute(self.read)
        self.scope.update(page_start=0,page_stop=2);self.execute(self.read)
        self.execute(self.commit)
        self.assertEqual(len(self.scope['event']['shots']),2)

    def test_changed_preparation_contract_requires_fresh_views_without_partial_commit(self):
        with patch.object(d,'WINDOW_VIEW_CONTRACT','synthetic-before-scene-context'):
            self.execute(self.prepare)
        self.restart_writer()
        before=self.writer()
        pending=copy.deepcopy(self.scope['pending'])
        with self.assertRaisesRegex(ValueError,'WINDOW_INPUT_CHANGED'):
            self.execute(self.commit)
        self.assertEqual(self.writer(),before)
        self.assertEqual(self.scope['pending'],pending)
        # The original commit has reopened and verified the actual task before
        # refusing the old window. Rebind these real containers for re-preparation.
        self.scope.update({key:self.scope['fresh_'+key] for key in ('project','resources','batch','names')})
        self.execute(self.prepare)
        self.assertIn('scene_context',self.scope['pending']['views'][0])
        self.execute(self.commit)
        self.assertEqual(len(self.scope['event']['shots']),2)
        self.assertIsNone(self.scope['pending'])

    def test_prepare_error_clears_old_pending_and_cannot_commit_last_success(self):
        self.execute(self.prepare)
        self.scope['window_raws'][1]['photography']['relation']='opening';before=self.writer()
        with self.assertRaisesRegex(ValueError,'OPENING_RELATION'):self.execute(self.prepare)
        self.assertIsNone(self.scope['pending'])
        with self.assertRaisesRegex(ValueError,'WINDOW_PENDING_REQUIRED'):self.execute(self.commit)
        self.assertEqual(self.writer(),before)

    def test_complete_writer_json_restore_goes_directly_into_native_compose(self):
        before=self.f.containers()
        self.execute(self.prepare)
        self.restart_writer()
        stored=pw.load(self.scope['writer_path'])
        self.assertNotIn('event',stored);self.assertNotIn('scene',stored)
        self.assertIs(self.scope['scene'],self.scope['plan']['scenes'][0])
        self.assertIs(self.scope['event'],self.scope['plan']['scenes'][0]['events'][0])
        self.assertEqual(d.expand_review_view(json.loads(self.execute(self.read)))['views'],self.scope['pending']['views'])
        self.execute(self.commit)
        self.assertIsNone(self.scope['pending'])
        self.assertEqual(len(self.scope['plan']['scenes'][0]['events'][0]['shots']),2)
        pw.write(self.f.root/'plan.json',self.scope['plan'])
        command=[sys.executable,'-B','-X','utf8',pw.__file__,'compose',
            '--project',str(self.f.root/'project.json'),'--plan',str(self.f.root/'plan.json'),
            '--out',str(self.f.root/'restored_candidate.json'),'--report',str(self.f.root/'restored_report.json')]
        run=subprocess.run(command,capture_output=True)
        self.assertEqual(run.returncode,0,(run.stdout,run.stderr))
        report=pw.load(self.f.root/'restored_report.json')
        self.assertEqual(report['shots'],2);self.assertFalse(report['quality_verified_by_tool'])
        self.assertFalse(report['media_verified']);self.assertEqual(before,self.f.containers())

    def test_commit_uses_plan_target_even_after_legacy_detached_alias_restore(self):
        self.execute(self.prepare)
        keys=('plan','scene','event','current','window_raws','pending','previous_camera','graphic_frame')
        self.scope.update(json.loads(json.dumps({key:self.scope[key] for key in keys})))
        self.assertIsNot(self.scope['event'],self.scope['plan']['scenes'][0]['events'][0])
        self.execute(self.commit)
        self.assertIs(self.scope['event'],self.scope['plan']['scenes'][0]['events'][0])
        self.assertEqual(len(self.scope['plan']['scenes'][0]['events'][0]['shots']),2)

    def test_invalid_or_changed_locator_never_advances_real_plan(self):
        mutations=[lambda:self.scope.update(scene_index=-1),lambda:self.scope.update(scene_index=True),
            lambda:self.scope.update(scene_index=99),lambda:self.scope.update(event_index=-1),
            lambda:self.scope.update(event_index=False),
            lambda:self.scope['pending'].update(writer_target=[0,1])]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                self.setUp();self.execute(self.prepare);mutate();before=self.writer()
                pending=copy.deepcopy(self.scope['pending'])
                with self.assertRaisesRegex(ValueError,'WRITER_TARGET_'):self.execute(self.commit)
                self.assertEqual(self.writer(),before);self.assertEqual(self.scope['pending'],pending)

    def test_modified_next_is_not_adopted_as_a_successful_cached_result(self):
        mutations=[lambda:self.scope['pending']['next']['current']['a'].update(gaze='Changed cached gaze'),
            lambda:self.scope['pending']['next']['previous_camera'].update(path_id='Changed cached camera'),
            lambda:self.scope['pending']['next'].update(graphic_frame='Changed cached frame')]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                self.setUp();self.execute(self.prepare);mutate();before=self.writer()
                pending=copy.deepcopy(self.scope['pending'])
                with self.assertRaisesRegex(ValueError,'WINDOW_RESULT_CHANGED'):self.execute(self.commit)
                self.assertEqual(self.writer(),before);self.assertEqual(self.scope['pending'],pending)

    def test_bad_restored_locator_does_not_replace_current_writer(self):
        for key,value in [('scene_index',-1),('scene_index',True),('event_index',99),('event_index',False)]:
            with self.subTest(key=key,value=value):
                self.setUp();self.execute(self.prepare);self.execute(self.save)
                saved=pw.load(self.scope['writer_path']);saved[key]=value
                pw.write(self.scope['writer_path'],saved);before=self.writer()
                with self.assertRaisesRegex(ValueError,'WRITER_TARGET_INVALID'):self.execute(self.restore)
                self.assertEqual(self.writer(),before)

    def test_unrelated_future_event_does_not_invalidate_this_plan_target(self):
        self.execute(self.prepare)
        self.scope['plan']['scenes'][0]['events'].append({'unit_ids':[],'shots':[]})
        self.execute(self.commit)
        self.assertEqual(len(self.scope['plan']['scenes'][0]['events'][0]['shots']),2)
        self.assertEqual(self.scope['plan']['scenes'][0]['events'][1]['shots'],[])


class DirectAuthorRowTests(unittest.TestCase):
    """Actual direct-raw template and native boundaries, never semantic passes."""
    def setUp(self):
        self.single=camera_fixtures.GenerationCameraContext('runTest')
        self.single.setUp()
        self.scope=self.single.scope
        text=(Path(__file__).resolve().parents[1]/'assets/write-plan.md').read_text('utf-8')
        self.direct=next(block for block in re.findall(r'```python\n(.*?)\n```',text,re.S)
                         if block.startswith('# direct-author-row:'))

    def select(self):
        exec(self.direct,self.scope)

    def state(self):
        return copy.deepcopy([self.scope[key] for key in ('raw','current','event','previous_camera')])

    def test_default_aliases_current_raw_without_a_second_decision_record(self):
        self.scope['row']={'action_seconds':99,'purpose':'stale row'}
        self.select()
        self.assertIs(self.scope['row'],self.scope['raw'])
        self.single.run_prepare()
        self.assertEqual(self.scope['view']['state_changes'],self.scope['raw']['changes'])
        self.assertEqual(self.scope['event']['shots'],[])

    def test_omitted_real_choices_refuse_before_single_writer_progress(self):
        cases=[('camera_angle','DRAFT_EXPLICIT_CAMERA_REQUIRED'),
               ('composition','DRAFT_EXPLICIT_CAMERA_REQUIRED'),
               ('changes','DRAFT_EXPLICIT_STATE_DELTA_REQUIRED')]
        for key,code in cases:
            with self.subTest(key=key):
                self.setUp()
                target=self.scope['raw'] if key=='changes' else self.scope['raw']['photography']
                del target[key]
                self.select();before=self.state()
                with self.assertRaisesRegex(ValueError,code):self.single.run_prepare()
                self.assertIsNone(self.scope['view'])
                with self.assertRaises(TypeError):self.single.run_commit()
                self.assertEqual(self.state(),before)

    def test_none_is_preserved_and_rejected_instead_of_defaulting(self):
        for key in ('changes','composition','camera_angle'):
            with self.subTest(key=key):
                self.setUp()
                target=self.scope['raw'] if key=='changes' else self.scope['raw']['photography']
                target[key]=None
                self.select();before=self.state()
                with self.assertRaises(ValueError):self.single.run_prepare()
                self.assertIsNone(target[key]);self.assertIsNone(self.scope['view'])
                self.assertEqual(self.state(),before)

    def test_explicit_static_same_purpose_composition_and_level_angle_are_legal(self):
        raw=self.scope['raw']
        raw.update(purpose='Image1004上身、扶敞门的右手与持手机的左手同框',
            picture='Image1004原地保持右掌扶敞门、左手持手机，平静回应；手物与站位不变。',
            changes={},sfx='无',action_phases=[],action_seconds=.4)
        raw['photography'].update(composition=[raw['purpose']],camera_angle='平视')
        original_speech=copy.deepcopy(raw['speech'])
        self.select();self.single.run_prepare();self.single.run_commit()
        self.assertEqual(self.scope['view']['state_changes'],{})
        self.assertEqual(self.scope['view']['state_facts']['start'],self.scope['view']['state_facts']['end'])
        self.assertEqual(self.scope['event']['shots'][0]['speech'],original_speech)

    def test_explicit_wrong_gaze_is_exposed_but_not_claimed_automatically_repaired(self):
        self.scope['current']['a']['gaze']='门外'
        self.scope['raw']['picture']=self.scope['names']['a']['name']+'转头看向'+self.scope['names']['b']['name']+'。'
        self.scope['raw']['changes']={}
        self.select();self.single.run_prepare()
        # This deliberate content failure stays visible for real reading, not auto-signed.
        self.assertEqual(self.scope['view']['state_changes'],{})
        self.assertEqual(self.scope['view']['state_facts']['end']['a']['gaze'],'门外')
        self.assertIn('转头看向',self.scope['view']['visual_preview']['picture'])
        self.assertEqual(self.scope['event']['shots'],[])

    def test_window_uses_same_missing_choice_boundary_without_plan_progress(self):
        for key in ('camera_angle','composition','changes'):
            with self.subTest(key=key):
                fixture=WindowTemplateTests('runTest');fixture.setUp();self.addCleanup(fixture.doCleanups)
                raw=fixture.scope['window_raws'][0]
                del (raw if key=='changes' else raw['photography'])[key]
                before=fixture.writer()
                with self.assertRaisesRegex(ValueError,'DRAFT_EXPLICIT_'):fixture.execute(fixture.prepare)
                self.assertIsNone(fixture.scope['pending'])
                with self.assertRaisesRegex(ValueError,'WINDOW_PENDING_REQUIRED'):fixture.execute(fixture.commit)
                self.assertEqual(fixture.writer(),before)

    def test_source_graphic_direct_raw_does_not_need_a_physical_camera_angle(self):
        p,r,b,n,plan=graphic_inputs()
        scene=plan['scenes'][0];raw=copy.deepcopy(scene['events'][0]['shots'][0])
        scope={'raw':raw};exec(self.direct,scope)
        self.assertIs(scope['row'],raw)
        self.assertNotIn('camera_angle',raw['photography'])
        view=d.prepare_shot(raw,{},n,{},scene,units={u['id']:u for u in b['story_units']},
            previous_camera=None,event={'unit_ids':list(scene['source_ids']),'shots':[]},
            batch=b,project=p,resources=r,root=Path('synthetic-direct-graphic-root'))
        self.assertEqual(view['state_facts']['end'],{})
        self.assertEqual(view['end_state'],raw['end_state'])


if __name__=='__main__':
    unittest.main()
