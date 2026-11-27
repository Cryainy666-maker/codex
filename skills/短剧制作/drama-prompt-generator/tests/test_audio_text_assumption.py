"""Synthetic text/media separation; no listening or creative acceptance."""
import builtins
import copy
import contextlib
import io
import os
import unittest
from pathlib import Path
from unittest import mock
import test_r11_audio_stages as baseline
import workflow_contract as wc
import batch_runtime as runtime

w, fx = baseline.w, baseline.fx


class TextAudioAssumption(unittest.TestCase):
    def setUp(self):
        baseline.AudioStages.setUp(self)

    def without_sample(self, state='pending'):
        baseline.AudioStages.without_sample(self, state)

    def test_text_check_never_looks_for_candidate_audio(self):
        self.without_sample()
        with mock.patch.object(w, 'existing_voice_files', side_effect=AssertionError('audio presence queried')):
            for stage in ('draft', 'delivery'):
                report = w.check(self.f.pp, stage)
                diagnostics = report['errors'] + report['warnings']
                self.assertFalse(any(row['code'].startswith(('PERSONAL_VOICE_', 'EXISTING_AUDIO_')) for row in diagnostics), diagnostics)

    def test_registered_audio_bytes_and_duration_are_not_text_checks(self):
        import wave
        self.audio.write_bytes(b'not a WAV and not the declared bytes')
        with mock.patch.object(wave, 'open', side_effect=AssertionError('text probed audio')):
            report = w.check(self.f.pp, 'draft')
        codes = {row['code'] for row in report['errors'] + report['warnings']}
        self.assertNotIn('ACTIVE_RESOURCE_DECLARED_HASH_WRONG', codes)
        self.assertNotIn('FILE_CHANGED', codes)
        self.assertFalse(any(code.startswith('AUDIO_') for code in codes), codes)
        self.assertIn('ACTIVE_RESOURCE_DECLARED_HASH_WRONG', self.f.errors('pre_generate'))

    def test_text_semantic_review_ignores_disk_audio_bytes_and_presence(self):
        for selected in (False, True):
            with self.subTest(selected=selected):
                self.route.update(state='available' if selected else 'pending', code='Audio1005',
                                  resource_id=self.item['id'] if selected else None)
                self.f.save()
                before = [w.snapshot(self.f.pp), w.snapshot(self.f.pp, 'EP01_B')]
                self.audio.write_bytes(b'changed actual audio')
                self.assertEqual([w.snapshot(self.f.pp), w.snapshot(self.f.pp, 'EP01_B')], before)
                self.audio.unlink()
                self.assertEqual([w.snapshot(self.f.pp), w.snapshot(self.f.pp, 'EP01_B')], before)
                self.f.wav(self.audio, 1.5)

    def test_unbound_audio_is_a_text_reference_not_a_missing_file(self):
        self.without_sample()
        self.f.p['_path'] = str(self.f.pp)
        with mock.patch.object(w, 'existing_voice_files', side_effect=AssertionError('mapping looked for audio')):
            row = next(r for r in w.segment_rows(self.f.p, self.f.r, self.f.b, self.f.b['segments'][1]) if r['kind'] == 'audio')
            files = w.compile_export(self.f.pp)
        self.assertEqual(row['code'], 'Audio1005')
        self.assertIsNone(row['file']); self.assertIsNone(row['resource_id'])
        body = files['00_提示词.html']['text']
        self.assertIn('Audio1005 = Inés', body)
        self.assertNotIn('Audio1005 = 待补', body)
        self.assertNotIn('素材待生成或待核；以下为文字提示词', body)
        self.assertFalse(any('/音频/' in name for name in files))
        self.assertFalse(next(r for r in fx.segment_record(w, self.f.pp, 'EP01_B')['mapping'] if r['kind'] == 'audio')['generation_ready'])
        self.assertIn('PERSONAL_VOICE_REQUIRED_FOR_GENERATION', self.f.errors('pre_generate'))

    def test_explicit_file_packaging_still_rejects_changed_bytes(self):
        self.audio.write_bytes(b'changed bytes')
        with self.assertRaisesRegex(ValueError, 'Delivery source changed: Audio1005'):
            w.compile_export(self.f.pp, package_registered_audio=True)

    def audio_io_forbidden(self):
        from contextlib import ExitStack
        stack = ExitStack()
        self.addCleanup(stack.close)
        is_file, digest, resolve = Path.is_file, w.digest, Path.resolve
        target = self.audio.absolute()
        stat, scandir, listdir, open_file, builtin_open = os.stat, os.scandir, os.listdir, io.open, builtins.open
        def same(path, expected=target):
            return isinstance(path, (str, bytes, os.PathLike)) and os.path.normcase(
                os.path.abspath(os.fsdecode(path))) == os.path.normcase(str(expected))
        def resolve_guard(path, *args, **kwargs):
            if same(path): raise AssertionError('text resolved registered Audio')
            return resolve(path, *args, **kwargs)
        def stat_guard(path, *args, **kwargs):
            if same(path): raise AssertionError('text statted registered Audio')
            return stat(path, *args, **kwargs)
        def open_guard(path, *args, **kwargs):
            if same(path): raise AssertionError('text opened registered Audio')
            return open_file(path, *args, **kwargs)
        def builtin_guard(path, *args, **kwargs):
            if same(path): raise AssertionError('text opened registered Audio')
            return builtin_open(path, *args, **kwargs)
        def scan_guard(path, *args, **kwargs):
            if same(path, target.parent): raise AssertionError('text enumerated Audio folder')
            return scandir(path, *args, **kwargs)
        def list_guard(path='.', *args, **kwargs):
            if same(path, target.parent): raise AssertionError('text enumerated Audio folder')
            return listdir(path, *args, **kwargs)
        def file_guard(path):
            if path.absolute() == target:
                raise AssertionError('text queried registered Audio existence')
            return is_file(path)
        def digest_guard(path):
            if Path(path).absolute() == target:
                raise AssertionError('text queried registered Audio bytes')
            return digest(path)
        stack.enter_context(mock.patch.object(Path, 'is_file', file_guard))
        stack.enter_context(mock.patch.object(w, 'digest', digest_guard))
        stack.enter_context(mock.patch.object(Path, 'resolve', resolve_guard))
        stack.enter_context(mock.patch.object(os, 'stat', stat_guard))
        stack.enter_context(mock.patch.object(io, 'open', open_guard))
        stack.enter_context(mock.patch.object(builtins, 'open', builtin_guard))
        stack.enter_context(mock.patch.object(os, 'scandir', scan_guard))
        stack.enter_context(mock.patch.object(os, 'listdir', list_guard))
        return stack

    def test_asset_intake_and_source_fact_comparison_never_resolve_audio(self):
        before = self.f.handoff.read_bytes()
        with self.audio_io_forbidden():
            items, upstream = w.receive_assets(self.f.handoff, self.f.pp.parent, self.f.pid)
            self.assertEqual(w.upstream_fact_errors(self.f.p, self.f.r, items, upstream, self.f.pp.parent), [])
        self.assertEqual(self.f.handoff.read_bytes(), before)
        self.assertEqual(next(r for r in items if r['kind']=='audio')['file']['sha256'], self.item['file']['sha256'])

    def test_actual_context_cli_intake_does_not_probe_registered_audio(self):
        report = self.root/'compose-context.json'
        output = io.StringIO()
        with self.audio_io_forbidden(), contextlib.redirect_stdout(output):
            code = w.main(['compose-context', '--project', str(self.f.pp), '--report', str(report)])
        self.assertEqual(code, 0, output.getvalue())
        self.assertTrue(report.is_file())

    def test_typed_audio_without_extension_rebases_without_media_io(self):
        self.audio = self.audio.with_name('SYNTHETIC-audio-without-extension')
        item = copy.deepcopy(self.item)
        item['file']['path'] = str(self.audio)
        original = copy.deepcopy(item)
        with self.audio_io_forbidden():
            rebased = w.rebase_refs(item, self.f.sources, self.f.pp.parent)
        expected = Path(os.path.relpath(self.audio, self.f.pp.parent)).as_posix()
        self.assertEqual(rebased['file']['path'], expected)
        self.assertEqual(item, original)

    def test_lexical_audio_equivalence_preserves_target_hash_and_owner_facts(self):
        with self.audio_io_forbidden():
            expected, upstream = w.receive_assets(self.f.handoff, self.f.pp.parent, self.f.pid)
            local = copy.deepcopy(self.f.r)
            audio = next(r for r in local['items'] if r['kind']=='audio')
            audio['file']['path'] = str(self.audio.parent/'unused'/ '..'/self.audio.name)
            self.assertEqual(w.upstream_fact_errors(self.f.p, local, expected, upstream, self.f.pp.parent), [])
            for field, value in (('path', str(self.audio.with_name('different.wav'))), ('sha256', '0'*64)):
                changed = copy.deepcopy(local)
                next(r for r in changed['items'] if r['kind']=='audio')['file'][field] = value
                self.assertIn(('UPSTREAM_FACT_REWRITTEN', self.item['id']),
                    w.upstream_fact_errors(self.f.p, changed, expected, upstream, self.f.pp.parent))
            audio['entity_id'] = 'different-person'
            self.assertIn(('UPSTREAM_FACT_REWRITTEN', self.item['id']),
                w.upstream_fact_errors(self.f.p, local, expected, upstream, self.f.pp.parent))

    def test_non_audio_file_and_audio_review_evidence_keep_canonical_alias_semantics(self):
        # Synthetic alias resolution; independent Windows junction checks cover the native filesystem.
        proof = self.f.evidence
        alias = self.f.sources/'SYNTHETIC-alias'/'proof.json'
        item = copy.deepcopy(self.item)
        item['reviews']['technical']['evidence'] = {'path':str(alias),'sha256':'proof-hash'}
        image = {'kind':'character','file':{'path':str(alias),'sha256':'image-hash'}}
        original = Path.resolve
        def resolve_alias(path, *args, **kwargs):
            return original(proof if path == alias else path, *args, **kwargs)
        with mock.patch.object(Path, 'resolve', resolve_alias), self.audio_io_forbidden():
            audio_result, image_result = w.rebase_refs([item,image],self.f.sources,self.f.pp.parent)
        expected = Path(os.path.relpath(proof,self.f.pp.parent)).as_posix()
        self.assertEqual(audio_result['reviews']['technical']['evidence']['path'],expected)
        self.assertEqual(image_result['file']['path'],expected)

    def test_registered_reference_entire_text_pipeline_keeps_registration_without_audio_io(self):
        self.f.reviews()  # Synthetic ledger shape only, never content acceptance.
        before = {p: p.read_bytes() for p in (self.f.pp, self.f.rp, self.f.bp)}
        self.audio.write_bytes(b'disk bytes are deliberately unavailable for text review')
        out, state = self.root/'outputs'/'registered-reference', self.root/'text-state.json'
        with self.audio_io_forbidden():
            files = w.compile_export(self.f.pp)
            self.assertFalse(any('/音频/' in name for name in files))
            self.assertIn('Audio1005 = Inés', files['00_提示词.html']['text'])
            self.assertEqual(w.build(self.f.pp, out)['status'], 'DRAFT_EXPORT_WRITTEN')
            self.assertEqual(w.resume_build(self.f.pp, out)['status'], 'DRAFT_EXPORT_REUSED')
            self.assertEqual(w.verify_export(self.f.pp, out)['errors'], [])
            self.assertEqual(w.record_delivery(self.f.pp, state, out)['status'], 'TEXT_DELIVERY_RECORDED_NOT_MEDIA')
            self.assertEqual(w.batch_status(self.f.pp, state)['package_status'], 'current')
        self.assertTrue(all(p.read_bytes() == data for p, data in before.items()))
        self.assertFalse(w.load(state)['package_registered_audio'])

    def test_explicit_packaging_and_omitted_resume_keep_same_mode(self):
        out = self.root/'outputs'/'explicit-audio'
        self.assertEqual(w.build(self.f.pp, out, package_registered_audio=True)['status'], 'DRAFT_EXPORT_WRITTEN')
        work = runtime.export_work_root(self.f.pp, out)
        self.assertTrue(w.load(work/'manifest.json')['package_registered_audio'])
        self.assertTrue(any('/音频/' in name for name in w.compile_export(self.f.pp, package_registered_audio=True)))
        self.assertEqual(w.resume_build(self.f.pp, out)['status'], 'DRAFT_EXPORT_REUSED')
        with self.audio_io_forbidden():
            with self.assertRaisesRegex(ValueError, 'BUILD_RESUME_AUDIO_PACKAGING_MODE_CHANGED'):
                w.resume_build(self.f.pp, out, package_registered_audio=False)
        self.audio.write_bytes(b'changed explicit media bytes')
        self.assertTrue(w.verify_export(self.f.pp, out)['errors'])

    def test_text_interruption_resumes_without_audio_io_or_mode_switch(self):
        out = self.root/'outputs'/'interrupted-reference'
        original = runtime.shutil.copyfile
        interrupted = False
        def stop_first_copy(source, target):
            nonlocal interrupted
            result = original(source, target)
            if not interrupted:
                interrupted = True
                raise OSError('synthetic interruption after actual copy')
            return result
        with self.audio_io_forbidden():
            with mock.patch.object(runtime.shutil, 'copyfile', stop_first_copy):
                with self.assertRaisesRegex(OSError, 'synthetic interruption'):
                    w.build(self.f.pp, out)
            self.assertTrue(interrupted)
            self.assertEqual(w.resume_build(self.f.pp, out)['status'], 'DRAFT_EXPORT_WRITTEN')
            self.assertEqual(w.verify_export(self.f.pp, out)['errors'], [])
            with self.assertRaisesRegex(ValueError, 'BUILD_RESUME_AUDIO_PACKAGING_MODE_CHANGED'):
                w.resume_build(self.f.pp, out, package_registered_audio=True)

    def test_record_mode_mismatch_and_missing_new_mode_reject_before_audio_io(self):
        out = self.root/'outputs'/'mode-protection'
        self.assertEqual(w.build(self.f.pp, out)['status'], 'DRAFT_EXPORT_WRITTEN')
        work = runtime.export_work_root(self.f.pp, out)
        manifest, journal = w.load(work/'manifest.json'), w.load(work/'journal.json')
        manifest['package_registered_audio'] = True
        w.write(work/'manifest.json', manifest)
        with self.audio_io_forbidden():
            self.assertTrue(w.verify_export(self.f.pp, out)['errors'])
        manifest['package_registered_audio'] = False
        w.write(work/'manifest.json', manifest)
        journal['identity'].pop('package_registered_audio')
        w.write(work/'journal.json', journal)
        with self.audio_io_forbidden():
            self.assertTrue(w.verify_export(self.f.pp, out)['errors'])
            with self.assertRaisesRegex(ValueError, 'AUDIO_PACKAGING_MODE_MUST_BE_BOOLEAN'):
                w.resume_build(self.f.pp, out)

    def test_bad_packaging_type_does_not_silently_enable_audio_io(self):
        with self.audio_io_forbidden():
            for value in ('false', 0, 1, None):
                with self.subTest(value=value):
                    with self.assertRaisesRegex(ValueError, 'AUDIO_PACKAGING_MODE_MUST_BE_BOOLEAN'):
                        w.compile_export(self.f.pp, package_registered_audio=value)

    def test_missing_registered_file_is_only_an_explicit_packaging_failure(self):
        self.audio.unlink()
        with self.audio_io_forbidden():
            files = w.compile_export(self.f.pp)
            self.assertIn('Audio1005 = Inés', files['00_提示词.html']['text'])
        with self.assertRaisesRegex(ValueError, 'Delivery source missing: Audio1005'):
            w.compile_export(self.f.pp, package_registered_audio=True)

    def test_historical_packaging_records_need_both_legacy_sides(self):
        manifest = {'protocol': w.PROTOCOL, 'status': 'DRAFT_EXPORT_NOT_RELEASE'}
        journal = {'protocol': 'prompt-build-journal/2', 'identity': {}}
        self.assertTrue(fx.recorded_audio_mode(w, manifest, journal))
        for m, j in ((dict(manifest, package_registered_audio=False), journal),
                     (manifest, {'protocol': 'prompt-build-journal/3', 'identity': {}}),
                     (manifest, {'protocol': 'unknown', 'identity': {}})):
            with self.subTest(manifest=m, journal=j):
                with self.assertRaisesRegex(ValueError, 'EXPORT_AUDIO_PACKAGING_MODE_MISMATCH'):
                    fx.recorded_audio_mode(w, m, j)

    def test_old_layout_default_keeps_existing_media_packaging(self):
        self.f.p['workflow_contract_version'] = '1.6.5-a'
        self.f.save()
        files = w.compile_export(self.f.pp)
        self.assertTrue(any(item['kind'] == 'media' and Path(item['source']).absolute() == self.audio.absolute()
                            for item in files.values()))

    def test_recorded_mode_conflict_marks_status_stale_without_audio_io(self):
        self.f.reviews()
        out, state = self.root/'outputs'/'status-mode', self.root/'status-record.json'
        self.assertEqual(w.build(self.f.pp, out)['status'], 'DRAFT_EXPORT_WRITTEN')
        self.assertEqual(w.record_delivery(self.f.pp, state, out)['status'], 'TEXT_DELIVERY_RECORDED_NOT_MEDIA')
        value = w.load(state)
        value['package_registered_audio'] = True
        w.write(state, value)
        with self.audio_io_forbidden():
            report = w.batch_status(self.f.pp, state)
        self.assertEqual(report['package_status'], 'stale')
        self.assertTrue(any(row['path'] == '<audio-packaging-mode>' for row in report['shared_outputs']))
        value.pop('package_registered_audio')
        w.write(state, value)
        with self.audio_io_forbidden():
            self.assertEqual(w.batch_status(self.f.pp, state)['package_status'], 'stale')

    def test_multiple_known_codes_allocate_only_one_stable_text_reference(self):
        other = copy.deepcopy(self.item)
        other.update(id='other', code='Audio1999', selection='candidate')
        self.f.r['items'].append(other)
        self.route.update(state='unclassified', code=None, resource_id=None)
        row = next(r for r in wc.voice_routes_template(self.f.r, self.f.b, self.f.names)['voice_routes'] if r['id'] == self.route['id'])
        self.assertEqual(row['state'], 'pending')
        self.assertRegex(row['code'], r'^Audio\d+$')
        self.assertNotIn(row['code'], ('Audio1005', 'Audio1999'))
        self.assertIsNone(row['resource_id'])
        self.route.update(row)
        again = next(r for r in wc.voice_routes_template(self.f.r, self.f.b, self.f.names)['voice_routes'] if r['id'] == self.route['id'])
        self.assertEqual((again['code'], again['resource_id']), (row['code'], None))


if __name__ == '__main__':
    unittest.main()
