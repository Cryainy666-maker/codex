"""Synthetic annotation metadata/physical-file separation; no actual audio review."""
import contextlib
import copy
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_workflow import Fixture, w
import test_emotion_expression as expression_support
import test_audio_text_assumption as audio_support


class AnnotationAudioTextBoundary(unittest.TestCase):
    save = expression_support.ExpressionTests.save
    renew_after_synthetic_source_edit = expression_support.ExpressionTests.renew_after_synthetic_source_edit
    selected_patch = expression_support.ExpressionTests.selected_patch
    apply = expression_support.ExpressionTests.apply
    containers = expression_support.ExpressionTests.containers
    audio_io_forbidden = audio_support.TextAudioAssumption.audio_io_forbidden

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='SYNTHETIC-annotation-audio-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.f = Fixture(self.root / 'fixture')
        self.patch_file = self.root / 'patch.json'
        route = next(r for r in self.f.r['voice_routes'] if r['entity_id'] == 'ines')
        item = next(r for r in self.f.r['items'] if r['id'] == route['resource_id'])
        self.audio = w.resolve(item['file'], self.f.pp.parent)

    def test_actual_targets_cli_preview_commit_and_replay_never_query_audio(self):
        for present in (True, False):
            with self.subTest(present=present):
                if present:
                    self.audio.write_bytes(b'SYNTHETIC non-media fixture marker')
                else:
                    self.audio.unlink()
                report = self.root / ('targets-' + str(present) + '.json')
                with self.audio_io_forbidden(), contextlib.redirect_stdout(io.StringIO()):
                    code = w.main(['annotate', '--project', str(self.f.pp), '--targets', '--report', str(report)])
                    patch = self.selected_patch(performance='合成文字表达：' + str(present))
                    before = self.containers()
                    self.assertEqual(self.apply(patch, False)['status'], 'ANNOTATION_PREVIEW_NOT_WRITTEN')
                    self.assertEqual(before, self.containers())
                    self.assertEqual(self.apply(patch)['speech_updates'], 1)
                    committed = self.containers()
                    self.assertEqual(self.apply(patch)['speech_updates'], 0)
                    self.assertEqual(committed, self.containers())
                self.assertEqual(code, 0)
                self.assertTrue(report.is_file())

    def test_audio_disk_changes_leave_same_registered_text_patch_current(self):
        patch = self.selected_patch()
        before = patch['segments']['EP01_B']['shots']['1']['speech_updates'][0]['target_sha256']
        for state in ('changed', 'missing', 'created'):
            with self.subTest(state=state):
                if state == 'missing':
                    self.audio.unlink()
                else:
                    self.audio.write_bytes(('SYNTHETIC ' + state).encode())
                with self.audio_io_forbidden():
                    now = self.selected_patch()['segments']['EP01_B']['shots']['1']['speech_updates'][0]['target_sha256']
                    self.assertEqual(now, before)
                    result = self.apply(patch)
                    self.assertEqual(result['status'], 'ANNOTATION_APPLIED')
                    self.assertEqual(result['speech_updates'], int(state == 'changed'))
                    self.assertFalse(result['quality_verified_by_tool'])

    def test_typed_audio_path_without_extension_is_not_resolved(self):
        route = next(r for r in self.f.r['voice_routes'] if r['entity_id'] == 'ines')
        item = next(r for r in self.f.r['items'] if r['id'] == route['resource_id'])
        self.audio = self.audio.with_name('SYNTHETIC-registered-audio-no-extension')
        item['file']['path'] = str(self.audio)
        self.save()
        with self.audio_io_forbidden():
            self.assertEqual(self.apply(self.selected_patch())['speech_updates'], 1)

    def test_audio_resolution_permission_failure_is_never_consulted(self):
        route = next(r for r in self.f.r['voice_routes'] if r['entity_id'] == 'ines')
        ref = next(r for r in self.f.r['items'] if r['id'] == route['resource_id'])['file']
        resolve = w.resolve
        def no_audio_permission(reference, base):
            if reference == ref:
                raise PermissionError('SYNTHETIC audio access denied')
            return resolve(reference, base)
        with mock.patch.object(w, 'resolve', side_effect=no_audio_permission):
            patch = self.selected_patch()
            self.assertEqual(self.apply(patch)['speech_updates'], 1)
            self.assertEqual(self.apply(patch)['speech_updates'], 0)

    def test_changed_registered_voice_and_audio_facts_reject_old_patch_atomically(self):
        patch = self.selected_patch()
        baseline = copy.deepcopy((self.f.p, self.f.r, self.f.b, self.f.names, self.f.raw))
        kinds = ('audio_code', 'route_id', 'resource_id', 'route_owner', 'route_modes',
                 'file_path', 'file_sha', 'source_text', 'source_mode', 'source_owner')
        for kind in kinds:
            with self.subTest(kind=kind):
                self.f.p, self.f.r, self.f.b, self.f.names, self.f.raw = copy.deepcopy(baseline)
                speech = self.f.b['segments'][1]['shots'][0]['speech'][0]
                unit = next(u for u in self.f.b['story_units'] if u['id'] == speech['unit_id'])
                route = next(r for r in self.f.r['voice_routes'] if r['id'] == speech['voice_id'])
                item = next(r for r in self.f.r['items'] if r['id'] == route['resource_id'])
                if kind == 'audio_code': route['code'] = item['code'] = 'Audio1999'
                elif kind == 'route_id': route['id'] = speech['voice_id'] = 'new_route'
                elif kind == 'resource_id': route['resource_id'] = item['id'] = 'new_audio'
                elif kind == 'route_owner': route['entity_id'] = 'narrator'
                elif kind == 'route_modes': route['modes'] = ['vo']
                elif kind == 'file_path': item['file']['path'] = 'other-registered.mp3'
                elif kind == 'file_sha': item['file']['sha256'] = 'f' * 64
                elif kind == 'source_text':
                    unit['text'] = self.f.raw[0]['scenes'][0]['beats'][3]['es'] = 'Esa no es mi marca.'
                elif kind == 'source_mode':
                    unit['type'] = self.f.raw[0]['scenes'][0]['beats'][3]['type'] = 'offscreen'
                    route['modes'] = ['offscreen']
                else:
                    unit['speaker'] = self.f.raw[0]['scenes'][0]['beats'][3]['speaker'] = 'narrator'
                    route['entity_id'] = 'narrator'
                w.write(self.f.script, self.f.raw)
                w.write(self.f.name_file, self.f.names)
                self.save()
                if kind.startswith('source_'):
                    self.renew_after_synthetic_source_edit()
                before = self.containers()
                with self.audio_io_forbidden():
                    result = self.apply(patch)
                self.assertEqual(result['status'], 'BLOCKED', (kind, result))
                self.assertEqual(before, self.containers())

    def test_registration_changes_during_commit_refuse_without_partial_write(self):
        patch = self.selected_patch()
        commit = w.batch_runtime.save_containers
        before = self.containers()
        external = []
        def registration_changed_before_lock(*args, **kwargs):
            resources = w.load(self.f.rp)
            item = next(r for r in resources['items'] if r['kind'] == 'audio')
            item['file']['sha256'] = 'e' * 64
            w.write(self.f.rp, resources)
            external.append(self.f.rp.read_bytes())
            return commit(*args, **kwargs)
        with self.audio_io_forbidden(), mock.patch.object(w.batch_runtime, 'save_containers', side_effect=registration_changed_before_lock):
            with self.assertRaisesRegex(ValueError, 'TASK_EDIT_CONFLICT:resources.json'):
                self.apply(patch)
        self.assertEqual(before[str(self.f.pp)], self.f.pp.read_bytes())
        self.assertEqual(before[str(self.f.bp)], self.f.bp.read_bytes())
        self.assertEqual(external[0], self.f.rp.read_bytes())
        self.assertFalse((self.f.pp.parent / '.task-transaction.json').exists())


if __name__ == '__main__':
    unittest.main()
