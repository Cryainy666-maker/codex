"""Synthetic boundary regressions; passing gates never establishes media/semantic quality."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_workflow import Fixture, w
import test_emotion_expression as expression_support


class PatchInputGuard167Tests(unittest.TestCase):
    # Reuse the existing expression patch shape without inheriting its test suite.
    save = expression_support.ExpressionTests.save
    renew_after_synthetic_source_edit = expression_support.ExpressionTests.renew_after_synthetic_source_edit
    selected_patch = expression_support.ExpressionTests.selected_patch
    apply = expression_support.ExpressionTests.apply
    containers = expression_support.ExpressionTests.containers

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='SYNTHETIC-input-guards-')
        self.addCleanup(self.tmp.cleanup)
        self.f = Fixture(Path(self.tmp.name) / 'fixture')
        self.patch_file = Path(self.tmp.name) / 'patch.json'

    def audio_path(self):
        speech = self.f.b['segments'][1]['shots'][0]['speech'][0]
        route = next(v for v in self.f.r['voice_routes'] if v['id'] == speech['voice_id'])
        audio = next(r for r in self.f.r['items'] if r['id'] == route['resource_id'])
        return w.resolve(audio['file'], self.f.pp.parent)

    def assert_external_conflict(self, patch, hook):
        before = self.containers()
        with hook, self.assertRaisesRegex(ValueError, 'TASK_EXTERNAL_INPUT_CHANGED:'):
            self.apply(patch)
        self.assertEqual(before, self.containers())
        self.assertFalse((self.f.pp.parent / '.task-transaction.json').exists())

    def test_normal_preview_apply_and_replay_preserve_contract(self):
        patch = self.selected_patch()
        before = self.containers()
        preview = self.apply(patch, False)
        self.assertEqual(preview['status'], 'ANNOTATION_PREVIEW_NOT_WRITTEN')
        self.assertEqual(preview['speech_updates'], 1)
        self.assertFalse(preview['quality_verified_by_tool'])
        self.assertEqual(before, self.containers())
        result = self.apply(patch)
        self.assertEqual(result['status'], 'ANNOTATION_APPLIED')
        self.assertEqual(result['speech_updates'], 1)
        self.assertFalse(result['quality_verified_by_tool'])
        committed = self.containers()
        self.assertEqual(self.apply(patch)['speech_updates'], 0)
        self.assertEqual(committed, self.containers())

    def test_script_and_names_changes_immediately_after_read_reject_without_write(self):
        loader = w._annotation_load
        for path in (self.f.script, self.f.name_file):
            with self.subTest(input=path.name):
                patch = self.selected_patch()
                original = path.read_bytes()
                seen = []

                def changed_after_read(target, inputs=None):
                    value = loader(target, inputs)
                    if Path(target) == path:
                        seen.append(path)
                        path.write_bytes(original + b'\n')
                    return value

                try:
                    self.assert_external_conflict(
                        patch, mock.patch.object(w, '_annotation_load', side_effect=changed_after_read))
                    self.assertEqual(seen, [path])
                finally:
                    path.write_bytes(original)

    def test_audio_change_after_target_calculation_does_not_block_text_commit(self):
        patch = self.selected_patch()
        target_hash = w.annotation_target_hash
        audio = self.audio_path()
        original = audio.read_bytes()
        seen = []

        def changed_after_hash(*args, **kwargs):
            value = target_hash(*args, **kwargs)
            if not seen:
                seen.append(audio)
                audio.write_bytes(original + b'SYNTHETIC changed after hash')
            return value

        with mock.patch.object(w, 'annotation_target_hash', side_effect=changed_after_hash):
            self.assertEqual(self.apply(patch)['speech_updates'], 1)
        self.assertEqual(seen, [audio])

    def test_commit_checks_source_and_names_before_recovery_or_writes(self):
        commit = w.batch_runtime.save_containers
        for path in (self.f.script, self.f.name_file):
            with self.subTest(input=path.name):
                patch = self.selected_patch()
                original = path.read_bytes()
                recovered = []

                def changed_before_lock(*args, **kwargs):
                    path.write_bytes(original + b'\n')
                    with mock.patch.object(w.batch_runtime, 'recover_task',
                                           side_effect=lambda *a, **k: recovered.append(True)):
                        return commit(*args, **kwargs)

                try:
                    self.assert_external_conflict(
                        patch, mock.patch.object(w.batch_runtime, 'save_containers',
                                                 side_effect=changed_before_lock))
                    self.assertEqual(recovered, [])
                finally:
                    path.write_bytes(original)

    def test_audio_existence_changes_at_commit_do_not_block_text_update(self):
        audio = self.audio_path()
        original = audio.read_bytes()
        commit = w.batch_runtime.save_containers
        for initially_present in (True, False):
            with self.subTest(initially_present=initially_present):
                if initially_present:
                    audio.write_bytes(original)
                else:
                    audio.unlink()
                patch = self.selected_patch(performance='合成存在状态变更不影响文字：' + str(initially_present))
                seen = []

                def change_existence(*args, **kwargs):
                    if initially_present:
                        audio.unlink()
                    else:
                        audio.write_bytes(original)
                    seen.append(True)
                    return commit(*args, **kwargs)

                with mock.patch.object(w.batch_runtime, 'save_containers', side_effect=change_existence):
                    self.assertEqual(self.apply(patch)['speech_updates'], 1)
                self.assertEqual(seen, [True])
                audio.write_bytes(original)

    def test_missing_audio_unchanged_allows_text_update_and_replay(self):
        audio = self.audio_path()
        audio.unlink()
        patch = self.selected_patch()
        result = self.apply(patch)
        self.assertEqual(result['status'], 'ANNOTATION_APPLIED')
        self.assertEqual(result['speech_updates'], 1)
        self.assertFalse(result['quality_verified_by_tool'])
        committed = self.containers()
        self.assertEqual(self.apply(patch)['speech_updates'], 0)
        self.assertEqual(committed, self.containers())
        self.assertFalse(audio.exists())

    def test_unrelated_source_edit_before_call_keeps_local_update_valid(self):
        patch = self.selected_patch()
        self.f.raw[0]['scenes'][0]['beats'][0]['es'] = 'Inés sostiene el recibo.'
        w.write(self.f.script, self.f.raw)
        self.renew_after_synthetic_source_edit()
        edited_source = self.f.script.read_bytes()
        result = self.apply(patch)
        self.assertEqual(result['status'], 'ANNOTATION_APPLIED')
        self.assertEqual(result['speech_updates'], 1)
        self.assertEqual(edited_source, self.f.script.read_bytes())

    def test_duplicate_json_members_reject_before_any_write(self):
        patch = self.selected_patch()
        segment = json.dumps(patch['segments']['EP01_B'], ensure_ascii=False)
        shot = json.dumps(patch['segments']['EP01_B']['shots']['1'], ensure_ascii=False)
        texts = {
            'segment': '{"segments":{"EP01_B":' + segment + ',"EP01_B":' + segment + '}}',
            'shot': '{"segments":{"EP01_B":{"shots":{"1":' + shot + ',"1":' + shot + '}}}}',
            'member': json.dumps(patch, ensure_ascii=False).replace(
                '"performance":', '"performance":"discarded duplicate","performance":', 1),
            'escaped_equivalent': '{"segments":{"EP01_B":' + segment + ',"EP01_\\u0042":' + segment + '}}',
        }
        before = self.containers()
        for kind, text in texts.items():
            with self.subTest(kind=kind):
                self.patch_file.write_text(text, encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'ANNOTATION_DUPLICATE_JSON_KEY:'):
                    w.apply_annotations(self.f.pp, self.patch_file, True)
                self.assertEqual(before, self.containers())

    def test_same_shot_key_in_different_segments_is_legal(self):
        patch = self.selected_patch()
        other = self.selected_patch(sid='EP01_A', performance='像把旧事慢慢说给自己听')
        patch['segments'].update(other['segments'])
        result = self.apply(patch)
        self.assertEqual(result['status'], 'ANNOTATION_APPLIED')
        self.assertEqual(result['speech_updates'], 2)

    def test_numeric_shot_alias_remains_rejected_atomically(self):
        patch = self.selected_patch()
        shots = patch['segments']['EP01_B']['shots']
        shots['01'] = copy.deepcopy(shots['1'])
        before = self.containers()
        result = self.apply(patch)
        self.assertEqual(result['status'], 'BLOCKED')
        self.assertIn('DUPLICATE_SHOT_TARGET',
                      {p for row in result['rejected'] for p in row['problems']})
        self.assertEqual(before, self.containers())

    def test_performance_face_terms_warn_in_draft_and_error_at_delivery(self):
        patch = self.selected_patch(performance='先停顿，面色惨白，再开口')
        self.assertEqual(self.apply(patch)['speech_updates'], 1)
        draft, delivery = w.check(self.f.pp, 'draft'), w.check(self.f.pp, 'delivery')
        warns = [r for r in draft['warnings'] if r['code'] == 'FORBIDDEN_FACE_DESCRIPTION']
        errors = [r for r in delivery['errors'] if r['code'] == 'FORBIDDEN_FACE_DESCRIPTION']
        self.assertTrue(any(r['where'].endswith(':performance') for r in warns), warns)
        self.assertTrue(any(r['where'].endswith(':performance') for r in errors), errors)
        self.assertNotIn('FORBIDDEN_FACE_DESCRIPTION', {r['code'] for r in draft['errors']})
        self.assertFalse(draft['quality_verified_by_tool'])
        self.assertFalse(delivery['quality_verified_by_tool'])

    def test_source_speech_with_face_words_is_preserved_without_false_face_finding(self):
        text = 'Ella dijo: 面色惨白.'
        self.f.raw[0]['scenes'][0]['beats'][3]['es'] = text
        w.write(self.f.script, self.f.raw)
        self.renew_after_synthetic_source_edit()
        speech = self.f.b['segments'][1]['shots'][0]['speech'][0]
        next(u for u in self.f.b['story_units'] if u['id'] == speech['unit_id'])['text'] = text
        speech['end'] = len(text)
        self.save()
        patch = self.selected_patch(performance='按现场关系自然发声')
        self.assertEqual(self.apply(patch)['speech_updates'], 1)
        for stage in ('draft', 'delivery'):
            report = w.check(self.f.pp, stage)
            self.assertNotIn('FORBIDDEN_FACE_DESCRIPTION',
                             {r['code'] for r in report['errors'] + report['warnings']})
        pp, project, rp, resources, bp, batch = w.read_task(self.f.pp)
        project['_path'] = str(pp)
        self.assertIn(text, w.render_segment(project, resources, batch, batch['segments'][1]))

    def test_natural_performance_needs_no_dictionary_keywords_or_auto_acceptance(self):
        self.assertEqual(self.apply(self.selected_patch(performance='按现场关系自然发声'))['speech_updates'], 1)
        report = w.check(self.f.pp, 'draft')
        self.assertFalse({'FORBIDDEN_FACE_DESCRIPTION', 'DIALOGUE_EMOTION_MISSING',
                          'MICRO_EXPRESSION_MISSING'} &
                         {r['code'] for r in report['warnings'] + report['errors']})
        self.assertFalse(report['quality_verified_by_tool'])
        self.assertFalse(report['semantic_verified_by_tool'])


if __name__ == '__main__':
    unittest.main(verbosity=2)

