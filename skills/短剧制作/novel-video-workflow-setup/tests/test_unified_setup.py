from pathlib import Path
import importlib.util
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch
import test_workflow_intake as intake_support

spec = importlib.util.spec_from_file_location('unified_setup_test_subject', Path(__file__).resolve().parents[1] / 'scripts/workflow.py')
w = importlib.util.module_from_spec(spec)
spec.loader.exec_module(w)


class UnifiedSetup(unittest.TestCase):
    def setUp(self):
        self.fixture = intake_support.IntakeChecks('runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.root, self.record = self.fixture.root, self.fixture.record
        self.intake_file = self.root / '.novel-video/preflight/intake.json'
        self.intake_file.parent.mkdir(parents=True)

    def bind(self):
        self.intake_file.write_text(json.dumps(self.record, ensure_ascii=False), encoding='utf-8')
        state = {'project_id': self.record['project_id'], 'project_root': str(self.root.resolve()),
                 'workflow_intake': self.fixture.ref(self.intake_file)}
        (self.root / 'work').mkdir(exist_ok=True)
        w.write(self.root / 'work/novel-video.json', state)

    def test_first_start_returns_missing_initial_questions(self):
        result = w.intake_status(self.root)
        self.assertEqual(result['status'], 'NEEDS_INPUT')
        self.assertEqual(len(result['questions']),1)
        self.assertEqual(result['questions'][0]['id'],'route')
        self.assertEqual([q['id'] for q in result['questions'][0]['options']],['novel','script','video','existing'])

    def test_current_record_is_reused_and_stale_record_blocks(self):
        self.bind()
        self.assertEqual(w.intake_status(self.root, action='prompt')['status'], 'READY')
        self.assertEqual(w.intake_status(self.root, action='prompt')['questions'], [])
        self.record['scope']['description'] = 'changed scope after binding'
        self.intake_file.write_text(json.dumps(self.record, ensure_ascii=False), encoding='utf-8')
        self.assertEqual(w.intake_status(self.root, action='prompt')['status'], 'BLOCKED')

    def test_explicit_record_check_does_not_create_project_state(self):
        evidence=self.intake_file.with_name('evidence.json')
        quote='按采用剧本做，视频只作参考。'
        evidence.write_text(json.dumps({'message':quote}),encoding='utf-8')
        video=self.root/'reference.mp4'
        video.write_bytes(b'SYNTHETIC reference attachment, never played')
        self.record['sources'].append(dict(self.fixture.ref(video),role='reference',paywall_relevant=False,purpose='visual reference'))
        self.record['source_kind']='script'
        self.intake_file.write_text(json.dumps(self.record, ensure_ascii=False), encoding='utf-8')
        self.assertEqual(w.intake_status(self.root,self.intake_file,'prompt')['status'],'NEEDS_INPUT')
        self.record['route_decision']={'choice':'script','user_decision':quote,
            'evidence':dict(self.fixture.ref(evidence),path=evidence.name)}
        self.intake_file.write_text(json.dumps(self.record, ensure_ascii=False), encoding='utf-8')
        result=w.intake_status(self.root,self.intake_file,'prompt')
        self.assertEqual((result['status'],result['route'],result['questions']),('READY','script',[]))
        self.assertFalse((self.root/'work/novel-video.json').exists())

    def test_empty_route_template_asks_the_route_with_other_fields_ready(self):
        self.record['route_decision']={'choice':None,'user_decision':None,'evidence':None}
        w.write(self.intake_file,self.record)
        report=w.intake_status(self.root,self.intake_file)
        self.assertEqual((report['status'],report['route']),('NEEDS_INPUT',None))
        self.assertEqual([item['id'] for item in report['questions'][0]['options']],['novel','script','video','existing'])

    def test_false_or_mismatched_route_evidence_blocks(self):
        self.record['route_decision']={'choice':'novel','user_decision':'这是证据里不存在的句子。',
                                      'evidence':self.fixture.ev}
        self.intake_file.write_text(json.dumps(self.record,ensure_ascii=False),encoding='utf-8')
        self.assertEqual(w.intake_status(self.root,self.intake_file)['blockers'],['ROUTE_DECISION_QUOTE_NOT_IN_EVIDENCE'])
        only_assistant=self.intake_file.with_name('unaccepted.json')
        w.write(only_assistant,{'messages':[{'role':'assistant','content':'按小说制作。'}]})
        self.record['route_decision'].update(user_decision='按小说制作。',evidence=self.fixture.ref(only_assistant))
        w.write(self.intake_file,self.record)
        self.assertEqual(w.intake_status(self.root,self.intake_file)['blockers'],['ROUTE_DECISION_QUOTE_NOT_IN_EVIDENCE'])
        self.record['route_decision']['choice']='video'
        self.intake_file.write_text(json.dumps(self.record,ensure_ascii=False),encoding='utf-8')
        self.assertEqual(w.intake_status(self.root,self.intake_file)['blockers'],['ROUTE_DECISION_SOURCE_KIND_MISMATCH'])

    def test_legacy_project_without_intake_still_needs_a_route(self):
        self.bind()
        state=self.root/'work/novel-video.json'
        prior=w.read(state)
        prior.pop('workflow_intake')
        w.write(state,prior)
        report=w.intake_status(self.root)
        self.assertIsNone(report['route'])
        self.assertEqual([q['id'] for q in report['questions']],['route'])
        self.assertEqual(report['blockers'],['EXISTING_PROJECT_INTAKE_RECORD_REQUIRED'])
        self.assertEqual(w.read(state),prior)

    def controller(self, project, command, data):
        skills=Path(__file__).resolve().parents[2]
        runner=skills/'drama-novel-video-controller/scripts/controller.py'
        data_path=self.root/'controller-command.json'
        w.write(data_path,data)
        env=dict(os.environ,NOVEL_VIDEO_SKILLS_ROOT=str(skills))
        env.pop('NOVEL_VIDEO_CONFIG',None)
        run=subprocess.run([sys.executable,'-B','-X','utf8',str(runner),command,'--root',str(project),
            '--data',str(data_path)],env=env,capture_output=True,text=True,encoding='utf-8',timeout=30)
        return run.returncode,json.loads(run.stdout or run.stderr)

    def test_controller_init_waits_for_route_then_uses_each_explicit_choice(self):
        for route,quote in (('novel','从这篇小说开始'),('script','按采用剧本制作'),
                            ('video','请使用原片重拍这部短剧'),('existing','给这个已完成的视频加字幕')):
            with self.subTest(route=route):
                project=self.root/route
                self.record.update(source_kind=route)
                self.record.pop('route_decision',None)
                self.record['goals']=['post'] if route=='existing' else ['prompts']
                source=self.fixture.source
                if route in ('video','existing'):
                    source=self.root/f'{route}.mp4'
                    source.write_text('SYNTHETIC media identity only',encoding='utf-8')
                self.record['sources']=[dict(self.fixture.ref(source),role='primary')]
                w.write(self.intake_file,self.record)
                payload={'project_id':'fixture','workflow_intake':self.fixture.ref(self.intake_file),
                         'source':self.fixture.ref(source)}
                status,report=self.controller(project,'init',payload)
                self.assertEqual((status,report['status'],report['questions'][0]['id']),(2,'NEEDS_INPUT','route'))
                self.assertFalse((project/'work/novel-video.json').exists())
                decision=self.intake_file.with_name('answer.txt')
                decision.write_text(quote,encoding='utf-8')
                self.record['route_decision']={'choice':route,'user_decision':quote,'evidence':self.fixture.ref(decision)}
                w.write(self.intake_file,self.record)
                payload['workflow_intake']=self.fixture.ref(self.intake_file)
                status,report=self.controller(project,'init',payload)
                self.assertEqual((status,report.get('route')),(0,route),report)
                self.assertEqual(w.intake_status(project)['route'],route)

    def test_legacy_bound_video_is_readable_but_starts_no_remake_until_confirmed(self):
        self.record.update(source_kind='video')
        self.bind()
        state_path=self.root/'work/novel-video.json'
        state=w.read(state_path)
        original_source=self.fixture.ref(self.fixture.source)
        state.update(controller_schema='novel-video/1',source=original_source,paused=False,sequence=1,
                     claims={},reservations={})
        w.write(state_path,state)
        self.assertEqual(self.controller(self.root,'status',{})[0],0)
        before=state_path.read_bytes()
        report=w.intake_status(self.root,action='prompt')
        self.assertEqual((report['status'],report['route']),('NEEDS_INPUT',None))
        status,report=self.controller(self.root,'source-preflight',{'action':'analyze'})
        self.assertEqual((status,report['status'],report['questions'][0]['id']),(2,'NEEDS_INPUT','route'))
        self.assertEqual(state_path.read_bytes(),before)
        # A prior completed remake preflight is evidence of the existing route.
        recorded_ref=self.fixture.ev
        historic=dict(state,remake_preflight={'project':recorded_ref,'adoption':recorded_ref,'adapter_sha256':'1'*64})
        w.write(state_path,historic)
        self.assertEqual(w.intake_status(self.root)['route'],'video')
        w.write(state_path,state)

        question=self.intake_file.with_name('route-answer.txt')
        quote='选原片复刻，我要重拍这部短剧。'
        question.write_text(quote,encoding='utf-8')
        self.record['route_decision']={'choice':'video','user_decision':quote,'evidence':self.fixture.ref(question)}
        candidate=self.intake_file.with_name('registered-choice.json')
        w.write(candidate,self.record)
        updated=self.fixture.ref(candidate)
        decision=self.intake_file.with_name('update-choice.json')
        w.write(decision,{'project_id':'fixture','previous_intake_sha256':state['workflow_intake']['sha256'],
                          'intake_sha256':updated['sha256'],'authorized_by':'SYNTHETIC',
                          'user_decision':quote,'evidence':self.fixture.ref(question)})
        state.update(settings={})
        w.write(state_path,state)
        self.assertEqual(w.intake_status(self.root,candidate)['route'],'video')
        status,report=self.controller(self.root,'update-intake',{'workflow_intake':updated,
                                                                'decision':self.fixture.ref(decision)})
        self.assertEqual(status,0,report)
        self.assertEqual(w.intake_status(self.root)['route'],'video')
        status,report=self.controller(self.root,'source-preflight',{'action':'analyze'})
        self.assertEqual((status,report['reason']),(2,'FILE_REFERENCE_REQUIRED'))

    def test_video_migration_requires_explicit_route_and_updates_preserve_choice(self):
        project=self.root/'migration'
        adopted=self.root/'existing-video.mp4'
        adopted.write_text('SYNTHETIC media identity only',encoding='utf-8')
        self.record.update(source_kind='video',sources=[dict(self.fixture.ref(adopted),role='primary')])
        quote='请沿已有项目从原片重拍'
        answer=self.intake_file.with_name('selection.txt')
        answer.write_text(quote,encoding='utf-8')
        proof=self.fixture.ref(answer)
        self.record['route_decision']={'choice':'video','user_decision':quote,'evidence':proof}
        w.write(self.intake_file,self.record)
        source=self.fixture.ref(adopted)
        initial=self.fixture.ref(self.intake_file)
        self.assertEqual(self.controller(project,'init',{'project_id':'fixture','source':source,'workflow_intake':initial})[0],0)
        state_path=project/'work/novel-video.json'
        state=w.read(state_path)
        state.pop('workflow_intake')
        w.write(state_path,state)
        self.record.pop('route_decision')
        candidate=self.intake_file.with_name('candidate.json')
        w.write(candidate,self.record)
        migration=self.intake_file.with_name('migration.json')
        choice={'project_id':'fixture','source_sha256':source['sha256'],'intake_sha256':self.fixture.ref(candidate)['sha256'],
                'authorized_by':'SYNTHETIC','user_decision':quote,'evidence':proof}
        w.write(migration,choice)
        def bind():
            return self.controller(project,'bind-intake',{'workflow_intake':self.fixture.ref(candidate),
                                                              'decision':self.fixture.ref(migration)})
        status,report=bind()
        self.assertEqual((status,report['reason']),(2,'ROUTE_DECISION_REQUIRED'))
        w.write(migration,dict(choice,choice='video'))
        status,report=bind()
        self.assertEqual(status,0,report)
        self.assertEqual(w.intake_status(project)['route'],'video')
        # An already bound route with its own decision cannot be stripped on update.
        state=w.read(state_path)
        w.write(state_path,dict(state,workflow_intake=initial))
        changed=self.intake_file.with_name('update.json')
        w.write(changed,self.record)
        status,report=self.controller(project,'update-intake',{'workflow_intake':self.fixture.ref(changed)})
        self.assertEqual((status,report['reason']),(2,'INTAKE_RECORDED_ROUTE_DECISION_CHANGED'))
        self.assertEqual(w.intake_status(project,changed)['blockers'],['INTAKE_RECORDED_ROUTE_DECISION_CHANGED'])

    def test_subtitle_recognition_uses_selected_base_language_and_cache(self):
        self.record.update(source_kind='existing', goals=['post'], paywall={'status': 'pending'})
        self.record['localization']['production_language'] = 'fr-CA'
        self.bind()
        args = w.subtitle_arguments(self.root, {'cache_root': str(self.root / 'cache')},
                                    ['audio', '--input', 'sound.mp3', '--output', 'new'])
        self.assertEqual(args[args.index('--language') + 1], 'fr')
        self.assertEqual(args[args.index('--cache-dir') + 1], str(self.root / 'cache/subtitles-models'))
        self.assertEqual(self.record['localization']['production_language'], 'fr-CA')

    def test_explicit_subtitle_language_conflict_blocks(self):
        self.record.update(source_kind='existing', goals=['post'])
        self.bind()
        with self.assertRaisesRegex(w.WorkflowError, 'SUBTITLE_LANGUAGE_CONFLICT'):
            w.subtitle_arguments(self.root, {'cache_root': str(self.root / 'cache')},
                                  ['audio', '--language=en', '--input', 'a.mp3', '--output', 'new'])

    def test_timed_subtitles_do_not_receive_audio_flags(self):
        self.record.update(source_kind='existing', goals=['post'])
        self.bind()
        args = ['timed', '--input', 'words.json', '--output', 'new']
        self.assertEqual(w.subtitle_arguments(self.root, {}, args), args)

    def test_text_production_doctor_does_not_require_media_tools(self):
        self.record['goals'] = ['prompts']
        self.record['authorization']['actions'] = ['prompt', 'finalize']
        self.bind()
        cfg = {'tools': {}, 'project_root': str(self.root), 'skills_root': str(self.root / 'skills'),
               'temp_root': str(self.root / 'temp'), 'cache_root': str(self.root / 'cache')}
        completed = type('Process', (), {'returncode': 0, 'stdout': 'Python 3.14.0\n', 'stderr': ''})()
        with patch.object(w, 'config', return_value=cfg), \
             patch.object(w, 'verify_installed', return_value=({'skills': [], 'version': 'fixture'}, [])), \
             patch.object(w, 'tool', side_effect=lambda config, name: 'synthetic-python' if name == 'python' else None), \
             patch.object(w.subprocess, 'run', return_value=completed):
            report = w.doctor(self.root, production=True)
        self.assertEqual(report['status'], 'PASS')
        self.assertEqual(report['required_missing_for_selected_goals'], [])
        self.assertIn('ffmpeg', report['missing_production_tools'])
        self.assertFalse(report['ready_for_production'])


if __name__ == '__main__':
    unittest.main()
