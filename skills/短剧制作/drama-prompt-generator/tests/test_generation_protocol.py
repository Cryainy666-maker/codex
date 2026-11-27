"""Real finite guards and staged calls; no claim of model understanding or media QA."""
import contextlib
import copy
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import first_draft as d
import text_contract as tc
import voice_video as vv
import attempt_evidence as ae
import test_first_draft_cli as cli
from test_voice_video import current_design, sample


class GenerationTextProtocol(unittest.TestCase):
    def test_exact_scope_note_blocked_and_nearby_legitimate_text_preserved(self):
        for value in ('紧前真实场不在本fixture，不使用任何前段尾帧。',
                      '当前fixture没有上一场。','outside this test fixture'):
            with self.subTest(value=value):self.assertTrue(tc.internal_work_text(value,field='continuation.reason'))
        for value in ('首镜接住上一段站位，再切近面部。','灯具包装写着fixture。',
                      '屏幕原文：“紧前真实场不在本fixture”。','台词原文：“outside this test fixture”。'):
            with self.subTest(value=value):self.assertFalse(tc.internal_work_text(value,field='continuation.reason'))

    def test_front_camera_and_background_target_is_soft_not_fake_geometry_verdict(self):
        shot={'photography':{'camera_pos':'台阶下方偏右','camera_angle':'略俯向跌坐者的右前侧',
                            'composition':['人物与庄园亮窗占左上方背景']},
              'picture':'Image1016呆望庄园亮灯的窗。'}
        hints=tc.gaze_camera_findings(shot)
        self.assertEqual([x['level'] for x in hints],['warning'])
        for angle in ('台阶下方侧前方','人物的侧背面','并非人物的右前方'):
            shot['photography']['camera_angle']=angle
            with self.subTest(angle=angle):self.assertEqual(tc.gaze_camera_findings(shot),[])
        shot['photography']['camera_angle']='人物的右前方'
        shot['picture']='Image1016转头看向身后的窗。'
        self.assertFalse(any(x['level']=='error' for x in tc.gaze_camera_findings(shot)))
        shot['photography']['composition']='远处窗在画外，不进入背景'
        self.assertEqual(tc.gaze_camera_findings(shot),[])

    def test_spatial_view_contains_same_camera_and_subject_gaze_states(self):
        facts={'start':{'a':{'space':'背向窗坐着','gaze':'看向身后窗'}},
               'end':{'a':{'space':'背向窗坐着','gaze':'看向身后窗'}}}
        shot={'photography':{'camera_angle':'人物前侧','composition':['人物与身后窗']}}
        view=d._spatial_execution_context(facts,['a'],{'a':{'name':'Ana'}},{},[],shot)
        self.assertEqual(view['photography'],shot['photography'])
        self.assertEqual(view['subject_body_states']['start']['a'],facts['start']['a'])
        self.assertFalse(view['quality_verified_by_tool'])


class VoiceRouteStaging(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.p,self.names,self.route,self.resources,_=sample()
        self.route['design'] = current_design(self.route['design'])
        self.p['project_id']='isolated-new-play'
        self.base=copy.deepcopy(self.resources)
        self.candidate=copy.deepcopy(self.route)
        self.candidate['design']['video']['variants'][0]['shots'][0]['speech'][0]['performance']='认真确认，声音清楚'

    def prepare(self):return vv.prepare_route(self.candidate,self.p,self.resources,self.names,root=self.root)
    def commit(self,pending):return vv.commit_route(pending,self.p,self.resources,self.names,root=self.root)

    def test_prepare_no_mutation_json_roundtrip_commit_and_idempotence(self):
        pending=self.prepare();self.assertEqual(self.resources,self.base)
        self.assertIn('对白：',pending['review_view']['variants'][0]['prompt'])
        pending=json.loads(json.dumps(pending,ensure_ascii=False))
        result=self.commit(pending)
        self.assertEqual(self.resources,self.base);self.assertEqual(result['voice_routes'][0],self.candidate)
        self.assertEqual(result['voice_routes'][0]['state'],'pending')
        self.assertFalse(pending['quality_verified_by_tool'])
        self.resources=result;self.assertEqual(self.commit(pending),result)

    def test_changed_candidate_project_language_names_and_base_reject_without_mutation(self):
        for target in ('candidate','project','language','names','base'):
            self.setUp();pending=self.prepare()
            if target=='candidate':pending['route']['description']='another voice'
            if target=='project':self.p['project_id']='another-play'
            if target=='language':self.p['production_language']='es'
            if target=='names':self.names['a']['name']='Another person'
            if target=='base':self.resources['voice_routes'][0]['description']='changed after prepare'
            before=copy.deepcopy(self.resources)
            with self.subTest(target=target),self.assertRaises((ValueError,KeyError)):
                self.commit(pending)
            self.assertEqual(self.resources,before)

    def test_actual_source_change_on_disk_rejected(self):
        source=self.root/'source.json';source.write_text('{}','utf-8')
        self.p['sources']={'script':{'path':'source.json','sha256':hashlib.sha256(source.read_bytes()).hexdigest()}}
        pending=self.prepare();source.write_text('{"changed":true}','utf-8')
        with self.assertRaisesRegex(ValueError,'SOURCE_CHANGED'):self.commit(pending)
        self.assertEqual(self.resources,self.base)

    def test_json_roundtrip_keeps_soft_warning_preview_usable(self):
        shot=self.candidate['design']['video']['variants'][0]['shots'][0]
        shot.update(space='imageA自然站立',picture='imageA右手轻落膝面。')
        pending=self.prepare();self.assertTrue(pending['review_view']['findings'])
        pending=json.loads(json.dumps(pending,ensure_ascii=False))
        self.assertEqual(self.commit(pending)['voice_routes'][0],self.candidate)

    def test_missing_audio_and_images_allowed_but_identity_adoption_and_scope_leaks_rejected(self):
        self.assertIsNotNone(self.prepare())
        for field,value in [('entity_id','someone-else'),('code','Audio9999'),('state','adopted')]:
            candidate=copy.deepcopy(self.candidate);candidate[field]=value
            with self.subTest(field=field),self.assertRaisesRegex(ValueError,'IDENTITY_CHANGED'):
                vv.prepare_route(candidate,self.p,self.resources,self.names,root=self.root)
        self.candidate['design']['video']['variants'][0]['shots'][0]['picture']='本fixture未附原图。'
        with self.assertRaises(ValueError):self.prepare()


class DefaultAttemptEntry(unittest.TestCase):
    setUp=cli.FirstDraftCliTests.setUp
    save_plan=cli.FirstDraftCliTests.save_plan

    def attempt(self,name,**kwargs):
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            return ae.run_attempt(cli.pw,self.root/'project.json',self.root/name,**kwargs)

    def test_first_context_captures_original_sources_before_call_and_preserves_output(self):
        self.attempt('initial')
        record=cli.pw.load(self.root/'initial/attempt.json')
        self.assertEqual(record['exit_code'],0);self.assertTrue(record['input_capture']['unchanged_after'])
        self.assertIn('source:script',{x['role'] for x in record['input_capture']['files']})
        self.assertIn('source:names',{x['role'] for x in record['input_capture']['files']})
        self.assertIn('compose-context',record['command']);self.assertFalse(record['quality_verified_by_tool'])
        with patch('subprocess.run') as run,self.assertRaises(FileExistsError):self.attempt('initial')
        run.assert_not_called()

    def test_plan_preview_is_context_and_never_writes_candidate(self):
        self.attempt('preview',plan_path=self.root/'plan.json',candidate_path=self.root/'never.json',context=True)
        record=cli.pw.load(self.root/'preview/attempt.json')
        self.assertIn('compose-context',record['command']);self.assertIn('--plan',record['command'])
        self.assertIsNone(record['candidate']);self.assertFalse((self.root/'never.json').exists())

    def test_native_refusal_and_launch_failure_keep_actual_exit_not_invented_report(self):
        self.plan['scenes'][0]['events'][0]['shots'][0]['picture']='Image9999开门。';self.save_plan()
        with self.assertRaisesRegex(RuntimeError,'构造未成功'):
            self.attempt('refusal',plan_path=self.root/'plan.json',candidate_path=self.root/'candidate.json')
        record=cli.pw.load(self.root/'refusal/attempt.json')
        self.assertEqual(record['exit_code'],1);self.assertFalse(record['native_report_exists'])
        with patch('subprocess.run',side_effect=OSError('synthetic launch refusal')):
            with self.assertRaises(RuntimeError):self.attempt('launch')
        record=cli.pw.load(self.root/'launch/attempt.json')
        self.assertIsNone(record['exit_code']);self.assertIn('OSError',record['launch_error'])


if __name__=='__main__':unittest.main()
