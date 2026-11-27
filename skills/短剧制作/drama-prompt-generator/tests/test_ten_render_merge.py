"""Public ten-column output, legacy nine-column wording, and the checked audio routes."""
import copy
import unittest
from pathlib import Path

import test_dialogue_output as fixtures
import fixed_export
import first_draft
import prompt_workflow as workflow


class TenRenderMerge(unittest.TestCase):
    def setUp(self):
        self.source = fixtures.DialogueOutputTests()
        self.trial = self.source.task()
        self.addCleanup(self.source.doCleanups)

    def project_and_shot(self, mode):
        t = self.trial
        assets = t.root / 'ten-assets.json'
        workflow.write(assets, {'protocol':'prompt-assets/1', 'project_id':t.p['project_id'], 'items':[]})
        folder = t.root / mode.split('/')[0]
        receipt = workflow.init_task(folder, t.p['project_id'], t.root/'source.json', t.root/'names.json',
            assets, t.root/'synthetic_intake_evidence.txt', language='es', speech_output=mode,
            intake_path=t.root/'synthetic_intake.json')
        initialized = workflow.load(Path(receipt['project']))
        self.assertEqual(initialized['config']['shot_design_contract'], 'ten-column/1')
        t.p['config'].update(shot_design_contract=initialized['config']['shot_design_contract'], speech_output=mode)
        t.p['distinct_shot_contract'] = initialized['distinct_shot_contract']
        shot = copy.deepcopy(t.plan['scenes'][0]['events'][0]['shots'][0])
        vo = t.b['story_units'][2]
        shot.update(duration=1.2, purpose='看门内人物的表情', picture='Image1004抬眼看门内。',
            space='Image1004站在门内。', framing='Image1004与门侧同框', camera='固定看门内',
            angle_key='door', motion='fixed', sfx='无', action_ids=[], changes={},
            environment={'kind':'scene', 'resource_id':'room', 'basis':'台本房间'},
            continuity={'mode':'opening', 'end_state':'Image1004仍站在门内。'},
            speech=[self.source.speech(vo, 'v', 0, 1.12)],
            shot_design={'composition':'centered','view':{'kind':'third_person'},'angle':'eye_level',
                'framing':'Image1004半身与敞门同框','focus':'Image1004眼睛清晰',
                'transition':{'kind':'opening','instruction':'门内人物正脸入画。'},'vocal':[], 'effects':[]})
        shot.pop('action_seconds', None)
        shot.pop('action_phases', None)
        shot['transition'] = workflow.shot_design.transition_text(shot)
        seg = {'id':'EP01_A','episode':'01','label':'A','global_scene':'房内有木门。',
            'sound':'门缝风声持续。','constraints':'','boundary_reason':'本场起点',
            'continuation':{'use':False,'reason':'新场开门见人物。','state':'Image1004站在门内。'},'shots':[shot]}
        t.b['construction_contract'] = first_draft.CURRENT_CONSTRUCTION_CONTRACT
        t.b['segments'] = [seg]
        t.store()
        return t, seg, shot, vo['text']

    def test_render_and_copy_under_both_narration_routes(self):
        for mode in (workflow.DIALOGUE_ONLY, workflow.GENERATED_SPEECH):
            with self.subTest(mode=mode):
                t, seg, _, voice = self.project_and_shot(mode)
                text = workflow.render_segment(t.p, t.r, t.b, seg)
                block = text.split('分镜01 ', 1)[1].splitlines()[1:11]
                self.assertEqual(tuple(line.split('：',1)[0] for line in block), workflow.TEN_COLUMNS)
                self.assertIn('人声与动物声：无', block)
                self.assertEqual(voice in text, mode == workflow.GENERATED_SPEECH)
                self.assertEqual('旁白：无' in block, mode == workflow.DIALOGUE_ONLY)
                page = workflow.compile_export(t.root/'project.json')['00_提示词.html']['text']
                parser = fixed_export._HTML()
                parser.feed(page)
                self.assertEqual(parser.pre['prompt-EP01_A'], text)
                old = copy.deepcopy(t.p)
                del old['config']['shot_design_contract']
                self.assertNotIn('人声与动物声：', workflow.render_segment(old,t.r,t.b,seg))
                self.assertEqual(workflow.project_check_version(old), 148)
                self.assertEqual(workflow.project_check_version(t.p), 157)
                for current in (dict(t.p, narration_cue_contract='sentence-onset/2'),
                                dict(t.p, config=dict(t.p['config'], timing_profile='fast-narration/2'))):
                    self.assertEqual(workflow.project_check_version(current), workflow.CHECK_VERSION)
                    self.assertEqual(workflow.project_check_version(current), 158)
                self.assertNotEqual(workflow.presentation_subject(old,t.r,t.b), workflow.presentation_subject(t.p,t.r,t.b))

    def test_missing_design_and_stale_projection_block_compiled_output(self):
        t, seg, shot, _ = self.project_and_shot(workflow.DIALOGUE_ONLY)
        shot['sfx'] = '另填的声音'
        with self.assertRaisesRegex(ValueError,'SHOT_DESIGN_PROJECTION_STALE'):
            workflow.render_segment(t.p,t.r,t.b,seg)
        del shot['shot_design']
        with self.assertRaisesRegex(ValueError,'SHOT_DESIGN_REQUIRED'):
            workflow.render_segment(t.p,t.r,t.b,seg)

    def test_compiler_rejects_an_event_restarted_in_another_segment(self):
        t, seg, shot, _ = self.project_and_shot(workflow.DIALOGUE_ONLY)
        event = {'slot':'scene', 'sound':'门轴轻响', 'when':'开门时', 'phase':'point', 'event':'door'}
        shot['shot_design']['effects'] = [event]
        shot['sfx'] = workflow.shot_design.sfx_text(shot)
        following = copy.deepcopy(seg)
        following.update(id='EP01_B', label='B')
        t.b['segments'].append(following)
        t.store()
        with self.assertRaises(workflow.VisualReferenceError) as raised:
            workflow.compile_export(t.root/'project.json')
        self.assertEqual((raised.exception.code, raised.exception.where),
                         ('SHOT_SOUND_EVENT_RESTARTED', 'EP01_B/shot01'))
