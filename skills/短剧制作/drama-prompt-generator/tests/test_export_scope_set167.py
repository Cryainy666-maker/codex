"""Synthetic source scope, actual-path and external-input commit regressions."""
import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from test_workflow167 import fixed_fixture, w
import batch_runtime as rt
import fixed_export as fx


class ExportScopeSet167(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='SYNTHETIC-export-scope-')
        self.root = Path(self.tmp.name)
        self.f = fixed_fixture(self.root / 'fixture')
        self.out = self.root / 'outputs' / 'delivery'

    def tearDown(self):
        self.tmp.cleanup()

    def add_other_episode(self):
        self.f.raw.append({'episode': 2, 'scenes': [{'id': 'HALL2', 'heading_es': 'INT. HALL - NOCHE',
            'beats': [{'type': 'vo', 'speaker': 'narrator', 'es': 'Fuera del episodio seleccionado.'}]}]})
        w.write(self.f.script, self.f.raw)
        self.f.p['sources']['script'] = w.ref(self.f.script, self.f.pp.parent)
        self.f.b['story_units'] = w.normalize_script(w.load(self.f.script), self.f.names)
        self.f.save()

    def build(self):
        result = w.build(self.f.pp, self.out)
        self.assertEqual(result['status'], 'DRAFT_EXPORT_WRITTEN', result)
        return result

    def expected(self):
        return {name: w.digest(self.out / name) for name in w.compile_export(self.f.pp)}

    def test_complete_multi_episode_source_single_target_has_no_false_unmapped(self):
        self.add_other_episode()
        self.assertEqual(self.f.p['target_episodes'], ['01'])
        self.assertEqual(self.f.errors(), set())
        rows = fx.script_rows(self.f.b, self.f.p['target_episodes'])
        self.assertTrue(rows)
        self.assertFalse(any(row['pending'] for row in rows))
        self.assertFalse(any(row.get('episode') == '02' for row in rows))
        self.assertTrue(any(row.get('episode') == '02' for row in fx.script_rows(self.f.b)))
        self.build()
        self.assertEqual(w.verify_export(self.f.pp, self.out)['errors'], [])
        body = (self.out / '00_提示词.html').read_text(encoding='utf-8')
        self.assertNotIn('Fuera del episodio seleccionado.', body)
        self.assertNotIn('尚无对应镜头', body)
        for seg in self.f.b['segments']:
            record = fx.segment_record(w, self.f.pp, seg)
            self.assertTrue(record['mini_script'])
            self.assertTrue(all(row['episode'] == '01' for row in record['mini_script']))

    def test_unmapped_source_inside_selected_episode_is_preserved(self):
        self.add_other_episode()
        self.f.raw[0]['scenes'][0]['beats'].append({'type': 'vo', 'speaker': 'narrator',
            'es': 'Esta frase sigue pendiente.'})
        w.write(self.f.script, self.f.raw)
        self.f.p['sources']['script'] = w.ref(self.f.script, self.f.pp.parent)
        self.f.b['story_units'] = w.normalize_script(w.load(self.f.script), self.f.names)
        self.f.save()
        rows = fx.script_rows(self.f.b, ['01'])
        row = next(row for row in rows if row.get('text') == 'Esta frase sigue pendiente.')
        self.assertEqual(row['pending'], ['尚无对应镜头'])
        body = w.compile_export(self.f.pp)['00_提示词.html']['text']
        self.assertIn('Esta frase sigue pendiente.', body)
        self.assertIn('尚无对应镜头', body)
        self.assertNotIn('Fuera del episodio seleccionado.', body)

    def test_wrong_episode_source_mapped_to_target_keeps_existing_pending(self):
        self.add_other_episode()
        uid = self.f.b['segments'][0]['shots'][0]['speech'][0]['unit_id']
        next(unit for unit in self.f.b['story_units'] if unit['id'] == uid)['episode'] = '02'
        self.f.save()
        rows = [row for row in fx.script_rows(self.f.b, [1]) if row.get('unit_id') == uid]
        self.assertTrue(rows)
        self.assertTrue(all('原稿集数与对应镜头不一致' in row['pending'] for row in rows))
        record = fx.segment_record(w, self.f.pp, self.f.b['segments'][0])
        record_rows = [row for row in record['mini_script'] if row.get('unit_id') == uid]
        self.assertEqual(record_rows, rows)
        self.assertIn('原稿集数与对应镜头不一致', w.compile_export(self.f.pp)['00_提示词.html']['text'])

    def test_expected_media_parents_and_partial_missing_are_allowed(self):
        self.build()
        expected = self.expected()
        self.assertTrue(any('/图片/' in name for name in expected))
        self.assertEqual(fx.path_set_errors(self.out, expected), [])
        rt._fixed_file_set(w, self.out, expected)
        media_name = next(name for name in expected if '/图片/' in name)
        (self.out / media_name).unlink()
        self.assertEqual(fx.path_set_errors(self.out, expected, partial=True), [])
        rt._fixed_file_set(w, self.out, expected, partial=True)
        self.assertIn('EXPORT_PATH_SET_MISSING_FILE:' + media_name, fx.path_set_errors(self.out, expected))
        with self.assertRaisesRegex(ValueError, 'BUILD_OUTPUT_INCOMPLETE'):
            rt._fixed_file_set(w, self.out, expected)

    def test_extra_file_and_empty_directory_rejected_in_full_and_partial(self):
        self.build()
        expected = self.expected()
        for name, directory, code in [('manual.txt', False, 'EXTRA_FILE'), ('empty-manual', True, 'EXTRA_DIRECTORY')]:
            with self.subTest(name=name):
                path = self.out / name
                path.mkdir() if directory else path.write_text('SYNTHETIC extra', encoding='utf-8')
                for partial in (False, True):
                    self.assertIn('EXPORT_PATH_SET_' + code + ':' + name,
                                  fx.path_set_errors(self.out, expected, partial))
                    with self.assertRaisesRegex(ValueError, 'BUILD_STAGE_UNTRACKED_FILE'):
                        rt._fixed_file_set(w, self.out, expected, partial)
                findings = fx.verify_content(w, self.f.pp, self.out)
                self.assertIn('EXPORT_PATH_SET_' + code, {row['code'] for row in findings})
                self.assertTrue(w.verify_export(self.f.pp, self.out)['errors'])
                with self.assertRaisesRegex(ValueError, 'BUILD_STAGE_UNTRACKED_FILE'):
                    w.resume_build(self.f.pp, self.out)
                path.rmdir() if directory else path.unlink()

    def test_existing_byte_tamper_still_uses_original_build_error(self):
        self.build()
        expected = self.expected()
        (self.out / '00_提示词.html').write_text('SYNTHETIC altered', encoding='utf-8')
        self.assertEqual(fx.path_set_errors(self.out, expected), [])
        with self.assertRaisesRegex(ValueError, 'BUILD_STAGE_FILE_CHANGED:00_提示词.html'):
            rt._fixed_file_set(w, self.out, expected)
        self.assertIn('EXPORT_CANONICAL_TEXT_MISMATCH', {row['code'] for row in fx.verify_content(w, self.f.pp, self.out)})

    def test_path_set_accepts_legacy_path_interface_without_is_junction(self):
        self.build()
        expected = self.expected()
        class LegacyPath(type(Path())):
            def __getattribute__(self, name):
                if name == 'is_junction':
                    raise AttributeError(name)
                return super().__getattribute__(name)
        with mock.patch.object(fx, 'Path', LegacyPath):
            self.assertEqual(fx.path_set_errors(self.out, expected), [])

    def test_symbolic_links_are_rejected_even_when_expected(self):
        self.build()
        expected = self.expected()
        name = next(name for name in expected if '/图片/' in name)
        path = self.out / name
        saved = path.read_bytes()
        source = self.root / 'SYNTHETIC-link-target.png'
        source.write_bytes(saved)
        path.unlink()
        try:
            os.symlink(source, path)
        except OSError as exc:
            path.write_bytes(saved)
            self.skipTest('Creating symbolic links unavailable: ' + str(exc))
        try:
            self.assertIn('EXPORT_PATH_SET_SYMLINK:' + name, fx.path_set_errors(self.out, expected))
            self.assertTrue(fx.verify_content(w, self.f.pp, self.out))
            with self.assertRaisesRegex(ValueError, 'BUILD_STAGE_UNTRACKED_FILE'):
                rt._fixed_file_set(w, self.out, expected)
        finally:
            path.unlink()
            path.write_bytes(saved)

    def test_external_input_guard_checks_change_delete_and_appearance(self):
        existing = self.f.script
        missing = self.root / 'missing-input.json'
        expected = {str(existing.resolve()): w.digest(existing), str(missing.resolve()): None}
        original = existing.read_bytes()
        containers = {path: path.read_bytes() for path in (self.f.pp, self.f.rp, self.f.bp)}
        for change in ('change', 'delete', 'appearance'):
            with self.subTest(change=change):
                if change == 'change':
                    existing.write_bytes(original + b'\n')
                elif change == 'delete':
                    existing.unlink()
                else:
                    missing.write_text('SYNTHETIC appeared', encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'TASK_EXTERNAL_INPUT_CHANGED:'):
                    rt.save_containers(w, self.f.pp, copy.deepcopy(self.f.p), self.f.rp, self.f.r,
                                       self.f.bp, self.f.b, expected_inputs=expected)
                self.assertEqual({path: path.read_bytes() for path in containers}, containers)
                self.assertFalse((self.f.pp.parent / '.task-transaction.json').exists())
                existing.write_bytes(original)
                missing.unlink(missing_ok=True)
        rt.save_containers(w, self.f.pp, copy.deepcopy(self.f.p), self.f.rp, self.f.r,
                           self.f.bp, self.f.b, expected_inputs=expected)
        self.assertEqual(self.f.errors(), set())

    def test_external_guard_runs_before_pending_transaction_recovery(self):
        expected = {str(self.f.script.resolve()): w.digest(self.f.script)}
        before = {path: path.read_bytes() for path in (self.f.pp, self.f.rp, self.f.bp)}
        real_recover = rt.recover_task
        calls = []
        def interrupt_second(api, root):
            calls.append(root)
            if len(calls) == 2:
                raise OSError('SYNTHETIC interrupted before redo')
            return real_recover(api, root)
        project = copy.deepcopy(self.f.p)
        project['synthetic_pending_change'] = True
        with mock.patch.object(rt, 'recover_task', side_effect=interrupt_second):
            with self.assertRaisesRegex(OSError, 'interrupted before redo'):
                rt.save_containers(w, self.f.pp, project, self.f.rp, self.f.r, self.f.bp, self.f.b)
        journal = self.f.pp.parent / '.task-transaction.json'
        saved_journal = journal.read_bytes()
        self.f.script.write_bytes(self.f.script.read_bytes() + b'\n')
        with self.assertRaisesRegex(ValueError, 'TASK_EXTERNAL_INPUT_CHANGED:'):
            rt.save_containers(w, self.f.pp, copy.deepcopy(self.f.p), self.f.rp, self.f.r,
                               self.f.bp, self.f.b, expected_inputs=expected)
        self.assertEqual(journal.read_bytes(), saved_journal)
        self.assertEqual({path: path.read_bytes() for path in before}, before)


if __name__ == '__main__':
    unittest.main()
