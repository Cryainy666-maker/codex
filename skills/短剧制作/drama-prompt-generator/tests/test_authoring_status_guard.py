"""Authoring-status guard through actual candidate paths; synthetic fixtures only."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import column_patch as cp
import first_draft as d
import text_contract as tc
from test_vo_source_onset168 import complete, fingerprint, same_scene
from test_workflow167 import fixed_fixture, w


NOTE = '本镜为草稿，暂未审阅。'


def prepare(args):
    p, r, b, names, plan = args
    scene = plan['scenes'][0]
    event = scene['events'][0]
    return d.prepare_window(
        [event['shots'][0]], copy.deepcopy(scene['initial_state']), names, scene,
        project=p, root=Path(p['_path']).parent, resources=r, batch=b,
        event={'unit_ids': event['unit_ids'], 'shots': []}, previous_camera=None,
        previous_graphic_frame=None, accepted_prefix=[], construction_contract=plan['construction_contract'])


def render(args, result):
    p, r, _, names, _ = args
    root = Path(p['_path']).parent
    names_path = root / 'names.json'
    w.write(names_path, names)
    p['sources']['names'] = w.ref(names_path, root)
    p['config']['fixed_opening'] = '现代写实；9:16。'
    return w.render_segment(p, r, result, result['segments'][0])


class AuthoringStatusGuard(unittest.TestCase):
    def test_actual_prepare_and_compose_reject_note(self):
        normal = same_scene()
        prepare(normal)
        self.assertTrue(complete(normal)['segments'])
        args = same_scene()
        args[4]['scenes'][0]['events'][0]['shots'][0]['picture'] += '；' + NOTE
        fingerprint(args)
        with self.assertRaisesRegex(ValueError, 'DRAFT_INTERNAL_WORK_TEXT:picture'):
            prepare(args)
        with self.assertRaisesRegex(ValueError, 'DRAFT_INTERNAL_WORK_TEXT:picture'):
            complete(args)

    def test_full_identical_sentence_as_source_dialogue_is_kept(self):
        args = same_scene()
        p, r, b, names, plan = args
        scene = plan['scenes'][0]
        event = scene['events'][0]
        raw = event['shots'][0]
        unit = b['story_units'][1]
        unit.update(type='dialogue', text=NOTE)
        b['story_units'].reverse()
        scene['source_ids'] = ['u1', 'u2']
        event['unit_ids'] = ['u1', 'u2']
        raw['speech'][0]['end'] = len(NOTE)
        raw['picture'] = 'Image1004看向门口，自然说出完整原句。'
        raw['visibility']['mouth_visible_ids'] = ['a']
        fingerprint(args)
        prepare(args)
        result = complete(args)
        self.assertIn(NOTE, render(args, result))

    def test_full_identical_sentence_as_source_literal_is_kept(self):
        args = same_scene()
        _, _, b, _, plan = args
        action = b['story_units'][0]
        action['text'] = 'La pantalla muestra una hoja con ' + NOTE
        shot = plan['scenes'][0]['events'][0]['shots'][1]
        shot['picture'] = 'Image1004左手举手机，查看屏幕中的纸页。'
        span = shot['source_literal_spans'][0]
        span.update(start=action['text'].index(NOTE), end=len(action['text']))
        fingerprint(args)
        prepare(args)
        result = complete(args)
        self.assertIn(NOTE, render(args, result))

    def test_nearby_narrative_prose_kept(self):
        for text in ('Image1004翻看小说草稿。', 'Image1004查看画稿。',
                     'Image1004翻开尚未审阅的文件。'):
            with self.subTest(text=text):
                self.assertFalse(tc.internal_work_text(text))
                args = same_scene()
                args[4]['scenes'][0]['events'][0]['shots'][0]['picture'] += '；' + text
                fingerprint(args)
                prepare(args)
                result = complete(args)
                self.assertIn(text, result['segments'][0]['shots'][0]['picture'])

    def test_column_apply_can_stage_but_draft_and_build_reject(self):
        with tempfile.TemporaryDirectory(prefix='authoring-status-') as tmp:
            root = Path(tmp)
            f = fixed_fixture(root / 'task')
            old = copy.deepcopy(f.b['segments'][0]['shots'][0])
            patch = {'protocol': 'prompt-column-patch/1', 'project_id': f.pid,
                     'before': cp.generation(w, f.pp),
                     'shots': [{'target': 'EP01_A/shot01',
                                'before_sha256': w.object_hash(old),
                                'set': {'picture': old['picture'] + '；' + NOTE},
                                'fact_mapping': '原画面保留，末尾追加合成工作状态作为测试。'}]}
            patch_path, backup = root / 'patch.json', root / 'backup.json'
            w.write(patch_path, patch)
            self.assertEqual(cp.apply(w, f.pp, patch_path)['status'], 'COLUMN_PATCH_PREVIEW_NOT_WRITTEN')
            self.assertEqual(cp.apply(w, f.pp, patch_path, backup, True)['status'], 'COLUMN_PATCH_APPLIED_NOT_REVIEWED')
            report = w.check(f.pp, 'draft')
            codes = {row['code'] for row in report['errors']}
            self.assertIn('INTERNAL_WORK_TEXT_IN_PROMPT', codes)
            out = root / 'export'
            build = w.build(f.pp, out)
            self.assertIn('INTERNAL_WORK_TEXT_IN_PROMPT', {row['code'] for row in build['errors']})
            self.assertFalse(out.exists())

    def test_unadopted_writer_file_does_not_enter_compile_or_build(self):
        with tempfile.TemporaryDirectory(prefix='unadopted-writer-') as tmp:
            root = Path(tmp)
            f = fixed_fixture(root / 'task')
            before = w.compile_export(f.pp)
            marker = 'UNADOPTED_WRITER_MARKER_8675309'
            writer = f.pp.parent / 'work' / 'writer_unadopted.json'
            writer.parent.mkdir(exist_ok=True)
            writer.write_text(json.dumps({'pending': {'raw': {'picture': marker}}}), encoding='utf-8')
            self.assertEqual(before, w.compile_export(f.pp))
            out = root / 'export'
            self.assertEqual(w.build(f.pp, out)['status'], 'DRAFT_EXPORT_WRITTEN')
            self.assertNotIn(marker, (out / '00_提示词.html').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()

