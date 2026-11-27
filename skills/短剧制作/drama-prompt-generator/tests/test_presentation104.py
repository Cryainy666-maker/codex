"""Explicit display adoption and real compiler controls; all fixtures SYNTHETIC."""
import copy
import tempfile
import unittest
from pathlib import Path

from test_workflow import Fixture, w
from test_source_graphic import graphic_inputs, draft
import prompt_presentation as display
import workflow_contract as wc
import fixed_export

APPROVED = ('9:16竖屏，写实电影影像，真人实拍质感。'
    '画面中可见的皮肤、衣料和场景实物保留自然可信的材质细节，光影符合场景时段与实际光源；'
    '表演贴合人物处境和当下情绪，动作具有可信的重心、接触与反馈。'
    '构图突出本镜要看清的主体，保持必要的形象、空间与动作连续性，剧情变化按逐镜内容呈现。')


def current_fixture(f):
    """An explicit complete new-contract fixture, not automatic content migration."""
    f.p['workflow_contract_version'] = '1.6.7-a'
    f.p['config'].update(presentation_version=2, frame='9:16', fixed_opening=APPROVED)
    proposal = w.column_contract.propose(f.p, f.r, f.b)
    shots = {w.shot_key(seg, i): shot for seg in f.b['segments'] for i, shot in enumerate(seg['shots'])}
    for row in proposal['entries']:
        shot = shots[row['target']]
        shot.update(copy.deepcopy(row['set']))
        shot['photography'].update(camera_pos='合成门内前侧', camera_angle='平视')
        shot['picture'] = 'Image1001右手持同一张Prop3001纸，指尖停在签名下方，目光看纸。'
    items = w.column_contract._items(f.r)
    for seg in f.b['segments']:
        sound = wc.segment_sound_context(f.p, f.b, seg)
        for shot in seg['shots']:
            shot['photography']['design_review'] = {'status': 'reviewed', 'reviewer': 'SYNTHETIC test oracle',
                'reason': 'Synthetic complete picture result and explicit camera; no real human or media claim',
                'subject_sha256': w.column_contract.design_subject(shot, items, sound_context=sound)}
    handoff = f.b['segments'][1]['continuation']['handoff']
    handoff['subject_sha256'] = w.triad_subject(f.b['segments'][0]['shots'][-1],
        f.b['segments'][1]['shots'][0], f.b['segments'][1]['shots'][1], f.p['sources']['observations'])
    w.save_task(f.pp, f.p, f.rp, f.r, f.bp, f.b)


class Presentation104Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='synthetic-presentation104-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.f = Fixture(self.root / 'fixture')

    def render(self, index=0):
        return w.render_segment(dict(self.f.p, _path=str(self.f.pp)), self.f.r, self.f.b, self.f.b['segments'][index])

    def test_native_init_defaults_to_exact_approved_opening(self):
        out = self.root / 'new-project'
        receipt = w.init_task(out, self.f.pid, self.f.script, self.f.name_file, self.f.handoff, self.f.evidence, language='es', code_scheme='legacy/1', speech_output=w.GENERATED_SPEECH)
        project = w.load(Path(receipt['project']))
        self.assertEqual(project['config']['presentation_version'], 3)
        self.assertEqual(project['config']['fixed_opening'], APPROVED)
        self.assertEqual(display.UNIFIED_OPENING, APPROVED)
        self.assertEqual(display.validate(project), 3)

    def test_absent_and_explicit_one_keep_old_header_and_suffix(self):
        first = self.render()
        self.assertIn('；镜末状态：', first)
        self.assertIn('真人实拍电影质感，9:16单画面。', first)
        self.f.p['config'].pop('presentation_version')
        self.assertEqual(self.render(), first)
        self.assertEqual(display.version(self.f.p), 1)

    def test_new_render_keeps_states_sources_sound_and_independent_segment(self):
        current_fixture(self.f)
        before = copy.deepcopy(self.f.b)
        for index, seg in enumerate(self.f.b['segments']):
            text = self.render(index)
            self.assertEqual(text.count(APPROVED), 1)
            self.assertNotIn('；镜末状态：', text)
            self.assertIn('场景与站位：Scene2001', text)
            self.assertIn('Image1001右手持同一张Prop3001纸', text)
            self.assertIn('有依据的自然非语言动作与发声', text)
            self.assertIn('不额外生成字幕', text)
            self.assertIn('衔接：', text)
        self.assertIn('旁白：', self.render(0))
        self.assertIn('Esa no es mi firma.', self.render(1))
        self.assertEqual(self.f.b, before)
        self.assertEqual(w.check(self.f.pp, 'draft')['errors'], [])

    def test_last_shot_result_and_actual_next_handoff_stay(self):
        current_fixture(self.f)
        last = self.f.b['segments'][0]['shots'][-1]
        last['picture'] = 'Image1001右手继续握稳Prop3001，左食指指认后停回签名下方。'
        last['continuity']['end_state'] = 'Image1001右手握稳Prop3001，左食指停在签名下方。'
        following = self.render(1)
        self.assertIn('衔接：上一镜末态：' + last['continuity']['end_state'], following)
        self.assertIn(last['picture'], self.render(0))
        self.assertNotIn('；镜末状态：', self.render(0))
        self.assertEqual(last['continuity']['end_state'], 'Image1001右手握稳Prop3001，左食指停在签名下方。')

    def test_display_change_and_picture_migration_invalidate_semantic_inputs(self):
        before = w.snapshot(self.f.pp, scope='semantic')
        current_fixture(self.f)
        after = w.snapshot(self.f.pp, scope='semantic')
        self.assertNotEqual(before, after)
        shot = self.f.b['segments'][0]['shots'][0]
        old_subject = shot['photography']['design_review']['subject_sha256']
        shot['picture'] += '左手指向纸上签名。'
        current = w.column_contract.design_subject(shot, w.column_contract._items(self.f.r),
            sound_context=wc.segment_sound_context(self.f.p, self.f.b, self.f.b['segments'][0]))
        self.assertNotEqual(old_subject, current)

    def test_invalid_marker_types_reject_without_falling_back(self):
        for value in (True, False, '2', 0, 4, None):
            with self.subTest(value=value):
                self.f.p['config']['presentation_version'] = value
                with self.assertRaisesRegex(ValueError, 'PRESENTATION_VERSION_INVALID'):
                    self.render()
        self.f.p['config']['presentation_version'] = 2
        with self.assertRaisesRegex(ValueError, 'PRESENTATION_REQUIRES_CURRENT_CONTRACT'):
            self.render()

    def test_new_frame_and_opening_mismatch_report_in_native_check(self):
        current_fixture(self.f)
        self.f.p['config']['frame'] = '16:9'
        w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        self.assertIn('PRESENTATION_FRAME_MISMATCH', {e['code'] for e in w.check(self.f.pp)['errors']})
        self.f.p['config'].update(frame='9:16', fixed_opening='旧开场。')
        w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        self.assertIn('PRESENTATION_OPENING_NOT_CURRENT', {e['code'] for e in w.check(self.f.pp)['errors']})

    def test_pure_graphic_uses_actual_frame_and_no_live_action_opening(self):
        p, r, b, names, plan = graphic_inputs()
        p['config'].update(presentation_version=2, frame='16:9')
        plan['input_sha256'] = draft.input_subject(p, r, b, names)
        result = draft.compose(p, r, b, names, plan)
        w.write(self.root / 'names.json', names)
        p['_path'] = str(self.root / 'project.json')
        p['sources']['names'] = w.ref(self.root / 'names.json', self.root)
        body = w.render_segment(p, r, result, result['segments'][0])
        self.assertIn('16:9画幅；平面图文', body)
        self.assertNotIn('真人实拍', body)
        self.assertNotIn('；镜末状态：', body)
        self.assertIn('A Different Contract', body)
        self.assertEqual(result['segments'][0]['shots'][0]['continuity']['end_state'], '全幅恢复纯黑，金字已消失。')

    def test_legacy_samples_block_only_when_used_in_new_display(self):
        route = {'id': 'v', 'entity_id': 'ines', 'state': 'described', 'description': '本人自然中音',
                 'design': {'mode': 'sample_prompt', 'description': '本人自然中音',
                            'sample_video': {'speech_type': 'dialogue'}}}
        resources = {'items': [], 'voice_routes': [route]}
        batch = {'segments': [{'id': name, 'shots': [{'visible_ids': ['ines'], 'speech': [{'voice_id': 'v'}]}]} for name in ('A', 'B')]}
        names = {'ines': {'name': 'Inés'}}
        project = {'workflow_contract_version': '1.6.7-a', 'config': {'presentation_version': 2}}
        for legacy in ('sample_video', 'narration_sample'):
            candidate = copy.deepcopy(resources)
            if legacy == 'narration_sample':
                candidate['voice_routes'][0]['design'].pop('sample_video')
                candidate['voice_routes'][0]['design']['narration_sample'] = {'sample_video': {'speech_type': 'vo'}}
            errors = []
            wc.validate_voices(candidate, batch, names, 'draft', lambda *e: errors.append(e), lambda *e: None, project=project)
            self.assertIn('VOICE_LEGACY_PRESENTATION_REQUIRES_MIGRATION', {e[0] for e in errors})
        errors = []
        wc.validate_voices(resources, {'segments': []}, names, 'draft', lambda *e: errors.append(e), lambda *e: None, project=project)
        self.assertEqual(errors, [])
        with self.assertRaisesRegex(ValueError, 'VOICE_SAMPLE_ARCHIVED_4S'):
            wc.voice_prompt(route, project, resources, names)


if __name__ == '__main__':
    unittest.main()
