
"""Regression through the accepted source, author context, and real video compiler."""
import copy
import json
import re
import unittest
from unittest import mock

import test_first_draft_cli as cli
from test_first_draft import d, pw
import fixed_export
import workflow_contract as contract


class DialogueOutputTests(unittest.TestCase):
    def task(self):
        trial = cli.FirstDraftCliTests()
        trial.setUp()
        self.addCleanup(trial.doCleanups)
        beats = [
            {'type': 'vo', 'speaker': 'b', 'text': 'Solo voz externa.'},
            {'type': 'os', 'speaker': 'a', 'text': 'Mi pensamiento.'},
            {'type': 'vo', 'speaker': 'a', 'text': 'Esto fue antes.'},
            {'type': 'dialogue', 'speaker': 'a', 'text': 'Sí.'},
            {'type': 'offscreen', 'speaker': 'b', 'text': 'Aquí.'},
        ]
        raw = [{'episode': 1, 'scenes': [{'id': 'room', 'beats': beats}]}]
        trial.p['config'].update(speech_output=contract.DIALOGUE_ONLY, shot_max=1.5,
                                 timing_profile='fast-narration/1', presentation_version=3, frame='9:16',
                                 fixed_opening=pw.prompt_presentation.UNIFIED_OPENING)
        trial.p['production_language'] = 'es'
        trial.r['voice_routes'][0].update(description='中音清楚', code=None)
        trial.r['voice_routes'].append({'id': 'voice_b', 'entity_id': 'b', 'modes': ['offscreen', 'vo'],
            'state': 'described', 'code': None, 'resource_id': None, 'description': '中低音'})
        source = trial.root/'source.json'
        source.write_text(json.dumps(raw, ensure_ascii=False), encoding='utf8')
        trial.p['sources']['script'] = pw.ref(source, trial.root)
        from synthetic_intake import make as synthetic_intake
        trial.p['workflow_intake'] = pw.ref(synthetic_intake(source, trial.p['project_id'], 'es'), trial.root)
        trial.b['story_units'] = pw.normalize_script(raw, trial.n)
        cli.synthetic_inventory(trial.p, trial.b, [{'id': 'EP01_A', 'episode': '01', 'people': ['a', 'b']}])
        cli.synthetic_codes(trial.p, trial.r, trial.root)
        def store():
            for name, data in [('resources',trial.r), ('batch',trial.b)]:
                path = trial.root/(name+'.json')
                path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf8')
                trial.p[name] = pw.ref(path,trial.root)
            (trial.root/'project.json').write_text(json.dumps(trial.p, ensure_ascii=False), encoding='utf8')
        trial.store = store
        trial.store()
        return trial

    @staticmethod
    def speech(unit, voice, a, b):
        return {'unit_id': unit['id'], 'start': 0, 'end': len(unit['text']),
                'voice_id': voice, 'performance': '自然清楚', 'window_start': a, 'window_end': b}

    def test_init_waits_for_choice_then_saves_either_route(self):
        t = self.task()
        assets = t.root / 'assets.json'
        assets.write_text(json.dumps({'protocol': 'prompt-assets/1', 'project_id': t.p['project_id'],
                                     'items': []}), encoding='utf8')
        import contextlib
        import io
        for name, mode in [('next-new', contract.DIALOGUE_ONLY), ('with-vo', contract.GENERATED_SPEECH)]:
            out = t.root / name
            argv = ['init', '--out', str(out), '--project-id', t.p['project_id'],
                    '--script', str(t.root/'source.json'), '--names', str(t.root/'names.json'),
                    '--assets', str(assets), '--decision', str(t.root/'synthetic_intake_evidence.txt'),
                    '--production-language', 'es',
                    '--workflow-intake', str(t.root/'synthetic_intake.json')]
            pending = io.StringIO()
            with contextlib.redirect_stdout(pending):
                self.assertEqual(pw.main([*argv, '--preset', 'pending-choice']), 1)
            question = json.loads(pending.getvalue())
            self.assertEqual(question['status'], 'SPEECH_OUTPUT_CHOICE_REQUIRED')
            self.assertEqual(question['question'], '这部剧的旁白怎么做？')
            self.assertEqual([item['value'] for item in question['choices']],
                             [contract.DIALOGUE_ONLY, contract.GENERATED_SPEECH])
            self.assertEqual(question, pw.init_task(out, t.p['project_id'], None, None, None, None))
            self.assertFalse(out.exists())
            report = io.StringIO()
            with contextlib.redirect_stdout(report):
                code = pw.main([*argv, '--speech-output', mode])
            self.assertEqual(code, 0, report.getvalue())
            project = pw.load(out/'project.json')
            self.assertEqual(project['config']['speech_output'], mode)
            self.assertEqual(contract.dialogue_only(project), mode == contract.DIALOGUE_ONLY)
            self.assertEqual(project['narration_cue_contract'], pw.prompt_presentation.SEQUENTIAL_CUE_CONTRACT)
            self.assertTrue(pw.prompt_presentation.narration_onsets(project))
            self.assertEqual(project['distinct_shot_contract'], 'visible-cut/1')
            if mode == contract.GENERATED_SPEECH:
                del project['config']['speech_output']
                pw.write(out/'project.json', project)
            before = (out/'project.json').read_bytes()
            resumed = pw.read_task(out/'project.json')[1]
            self.assertEqual(contract.dialogue_only(resumed), mode == contract.DIALOGUE_ONLY)
            denied = io.StringIO()
            with contextlib.redirect_stdout(denied):
                self.assertEqual(pw.main(argv), 1)
            self.assertEqual(json.loads(denied.getvalue())['status'], 'BLOCKED')
            self.assertEqual((out/'project.json').read_bytes(), before)

    def test_pre_shot_handoff_and_cache_revalidates_actual_authorization(self):
        t = self.task()
        path = t.root/'project.json'
        view = d.run(pw,path)
        plan = view['post_narration']
        self.assertEqual(plan['script_sha256'],t.p['sources']['script']['sha256'])
        self.assertEqual([r['text'] for r in plan['sentences']], ['Solo voz externa.','Mi pensamiento.','Esto fue antes.'])
        self.assertEqual(plan['sentences'][0]['estimated_seconds'], .945)
        self.assertTrue(all('window_start' not in r for r in plan['sentences']))
        first = d.writer_inputs(pw,path)
        with mock.patch.object(d, 'run', side_effect=AssertionError('same sources normalized again')):
            self.assertEqual(d.writer_inputs(pw,path),first)
            (t.root/'synthetic_intake_evidence.txt').write_text('Changed authorization evidence.',encoding='utf8')
            with self.assertRaisesRegex(ValueError,'INTAKE_FILE_CHANGED'):
                d.writer_inputs(pw,path)

    def test_real_prepare_keeps_both_channels_and_rejects_overlapping_windows(self):
        t = self.task()
        b = t.b['story_units']
        scene = t.plan['scenes'][0]
        scene['source_ids'] = [unit['id'] for unit in b]
        raw = copy.deepcopy(scene['events'][0]['shots'][0])
        raw.update(duration=1.4, speech=[self.speech(b[2], 'v', 0, .95), self.speech(b[3], 'v', .97, 1.32)],
                   action_ids=[], action_phases=[], changes={})
        raw.pop('action_seconds', None)
        event={'unit_ids':scene['source_ids'],'shots':[]}
        items,_=contract.planning_items(t.r)
        def prepare():
            return d.prepare_shot(raw, scene['initial_state'],t.n,items,scene,
                                  units={u['id']:u for u in b}, event=event,previous_camera=None,
                                  batch=t.b,project=t.p,root=t.root,resources=t.r)
        view=prepare()
        self.assertEqual(view['sound_context']['effective_modes'],['dialogue'])
        self.assertIsNone(view['sound_context']['narration_mouth_instruction'])
        raw['speech'][1]['window_start']=.5
        with self.assertRaisesRegex(ValueError,'DRAFT_SPEECH_WINDOW'):
            prepare()
        raw['speech'][1]['window_start']=.97
        raw['speech'].reverse()
        with self.assertRaisesRegex(ValueError,'DRAFT_SPEECH_GAP_REPEAT_OR_ORDER'):
            prepare()

    def test_generation_uses_true_voice_kinds_and_existing_cut_and_voice_roles(self):
        t=self.task()
        b=t.b['story_units']; pose=t.plan['scenes'][0]['events'][0]['shots'][0]
        shot=copy.deepcopy(pose)
        shot.update(duration=1.4, picture='Image1004眼睛看向门内，随后应声。', space='Image1004站在门内。',
            framing='Image1004与门侧同框', camera='固定看门内', angle_key='door', motion='fixed',
            sfx='门缝风声', action_ids=[], environment={'kind':'scene','resource_id':'room','basis':'台本房间'},
            continuity={'mode':'opening','end_state':'Image1004仍站在门内。'},
            speech=[self.speech(b[2], 'v', 0, .95),self.speech(b[3], 'v', 1, 1.32)])
        shot.pop('action_seconds',None);shot.pop('action_phases',None)
        seg = {'id':'EP01_A','episode':'01','label':'A','global_scene':'房内有木门。',
               'sound':'门缝风声持续。','constraints':'','boundary_reason':'本场起点',
               'continuation':{'use':False,'reason':'新场开门见人物。','state':'Image1004站在门内。'},'shots':[shot]}
        t.b['construction_contract']=d.CURRENT_CONSTRUCTION_CONTRACT
        t.b['segments']=[seg]
        out=pw.render_segment(t.p,t.r,t.b,seg)
        self.assertIn('旁白：无',out)
        self.assertIn('Sí.',out)
        self.assertIn('门缝风声',out)
        self.assertNotIn('Esto fue antes.',out)
        self.assertNotIn('按本镜旁白',out)
        self.assertEqual(contract.generation_voice_ids(t.p,t.b,[seg]),['v'])
        t.store()
        table=fixed_export._speech_plan_table(t.p,t.r,t.b,seg,t.n)
        self.assertIn('Esto fue antes.',table);self.assertIn('（后配）',table)
        art=pw.compile_export(t.root/'project.json')['00_提示词.html']['text']
        html=fixed_export._HTML();html.feed(art)
        self.assertEqual(html.pre['prompt-EP01_A'],out)
        self.assertNotIn('计划旁白',fixed_export.DIALOGUE_EPISODE_COPY_JS)
        shot['speech']= [self.speech(b[0],'voice_b',0,.96)]
        pure=pw.render_segment(t.p,t.r,t.b,seg)
        self.assertIn('旁白：无',pure);self.assertIn('对白：无',pure)
        self.assertNotIn('Solo voz externa.',pure)
        self.assertNotIn('语言与声线仅用于实际发声声片',pure)
        self.assertEqual(contract.generation_voice_ids(t.p,t.b,[seg]),[])
        original=dict(t.p,config={k:v for k,v in t.p['config'].items() if k!='speech_output'})
        self.assertIn('Solo voz externa.',pw.render_segment(original,t.r,t.b,seg))
        self.assertEqual(pw.render_version(original),57)
        seg['sound'] = '远处海浪声持续。旁白继续读出“Solo voz externa.”'
        with self.assertRaisesRegex(ValueError, 'POST_NARRATION_GENERATION_DIRECTIVE'):
            pw.render_segment(t.p,t.r,t.b,seg)
        seg['sound'] = '风声持续。对讲机播放刚才的回复。'
        self.assertIn('风声持续',pw.render_segment(t.p,t.r,t.b,seg))
        canonical={'design':{'video':{'variants':[{'mode':'vo'},{'mode':'dialogue'},{'mode':'os'},{'mode':'offscreen'}]}}}
        self.assertEqual([x[0] for x in contract.voice_samples(canonical,t.p)],[1,3])
        self.assertEqual([x[0] for x in contract.voice_samples(canonical)],[0,1,2,3])


if __name__ == '__main__':
    unittest.main()

