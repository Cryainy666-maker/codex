"""Explicit user image-directory intake; never inspects real audio."""
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import first_draft as draft
import prompt_workflow as workflow
from test_first_draft import inputs


class ImageInputRoots(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='prompt-image-input-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.images = self.root / 'provided-images'
        self.images.mkdir()
        self.one = self.images / 'one'
        self.two = self.images / 'two'
        self.one.mkdir()
        self.two.mkdir()
        self.first = self.one / 'same.png'
        self.second = self.two / 'same.PNG'
        self.first.write_bytes(b'synthetic-first-image')
        self.second.write_bytes(b'synthetic-second-image')
        self.audio = self.images / 'NEVER_TOUCH.wav'
        self.audio.write_bytes(b'not a real audio file')
        self.task = self.root / 'task'
        self.task.mkdir()
        self.asset = self.root / 'source.json'

    def context(self, handoff=None):
        if handoff is None:
            handoff = {'protocol': 'prompt-assets/1', 'project_id': 'synthetic-new-play', 'items': [],
                       'image_inputs': [{'kind': 'directory', 'path': str(self.images)}]}
        _, upstream = workflow.receive_assets(self.asset, self.task, 'synthetic-new-play', raw=handoff)
        p, r, b, n, plan = inputs()
        p['_path'] = str(self.task / 'project.json')
        r['upstream'] = upstream
        if self.first.exists():
            r['items'][1]['file'] = {'path': str(self.first),
                                      'sha256': hashlib.sha256(self.first.read_bytes()).hexdigest()}
        return p, r, b, n, plan, draft.context(p, r, b, n)

    def test_supplied_directory_is_scanned_without_manual_candidate_rows(self):
        p, r, b, n, _, result = self.context()
        scopes = result['intake']['image_input_scope']
        self.assertEqual(scopes[0]['state'], 'complete')
        self.assertEqual(scopes[0]['image_count'], 2)
        rows = [x for x in result['intake']['image_inventory'] if x.get('origin') == 'unassigned']
        self.assertEqual(len(rows), 1)  # The first path was already registered.
        self.assertEqual((self.task / rows[0]['file']['path']).resolve(), self.second.resolve())
        self.assertIsNone(rows[0]['entity_id'])
        self.assertIsNone(rows[0]['code'])
        self.assertEqual(rows[0]['file_state'], 'present')
        self.assertEqual(rows[0]['project_identity'], 'declared_match')
        self.assertEqual(len(result['resources']), 3)

    def test_add_remove_rename_change_invalidate_writer_input(self):
        p, r, b, n, plan, first = self.context()
        plan['input_sha256'] = first['input_sha256']
        added = self.images / 'later.png'
        added.write_bytes(b'new candidate')
        after_add = draft.context(p, r, b, n)
        self.assertNotEqual(after_add['input_sha256'], first['input_sha256'])
        with self.assertRaisesRegex(ValueError, 'DRAFT_INPUT_CHANGED'):
            draft.compose(p, r, b, n, plan)
        self.second.write_bytes(b'synthetic-SECOND-image')
        after_change = draft.context(p, r, b, n)
        self.assertNotEqual(after_change['input_sha256'], after_add['input_sha256'])
        added.rename(self.images / 'renamed.png')
        after_rename = draft.context(p, r, b, n)
        self.assertNotEqual(after_rename['input_sha256'], after_change['input_sha256'])
        self.images.rename(self.root / 'not-the-declared-root')
        missing = draft.context(p, r, b, n)
        self.assertEqual(missing['intake']['image_input_scope'][0]['state'], 'missing')
        self.assertNotEqual(missing['input_sha256'], after_rename['input_sha256'])

    def test_context_does_not_pair_old_inventory_with_new_input_fingerprint(self):
        original = draft.image_input_snapshot
        calls = []
        def change_after_first_scan(*args, **kwargs):
            result = original(*args, **kwargs)
            calls.append(result)
            if len(calls) == 1:
                self.second.write_bytes(b'changed-during-context')
            return result
        with mock.patch.object(draft, 'image_input_snapshot', side_effect=change_after_first_scan):
            with self.assertRaisesRegex(ValueError, 'DRAFT_INPUT_CHANGED_DURING_CONTEXT'):
                self.context()
        self.assertGreaterEqual(len(calls), 2)

    def test_supported_python_does_not_need_hashlib_file_digest(self):
        with mock.patch.object(hashlib, 'file_digest', None, create=True):
            _, _, _, _, _, view = self.context()
        self.assertEqual(view['intake']['image_input_scope'][0]['image_count'], 2)

    def test_change_during_compose_is_rejected_after_actual_construction(self):
        p, r, b, n, plan, view = self.context()
        # This fixture replays /1; a fresh /2 context hash cannot silently migrate it.
        plan['input_sha256'] = draft.input_subject(p, r, b, n,
            construction_contract=plan['construction_contract'])
        original = draft.text_contract.findings
        def change_after_review(*args, **kwargs):
            result = original(*args, **kwargs)
            self.second.write_bytes(b'changed-during-compose')
            return result
        with mock.patch.object(draft.text_contract, 'findings', side_effect=change_after_review):
            with self.assertRaisesRegex(ValueError, 'DRAFT_INPUT_CHANGED_DURING_COMPOSE'):
                draft.compose(p, r, b, n, plan)

    def test_empty_directory_is_not_an_unavailable_directory(self):
        self.first.unlink()
        self.second.unlink()
        _, _, _, _, _, result = self.context()
        self.assertEqual(result['intake']['image_input_scope'][0]['state'], 'complete')
        self.assertEqual(result['intake']['image_input_scope'][0]['image_count'], 0)

    def test_unsupported_or_unidentified_file_is_not_silently_treated_as_no_image(self):
        unsupported = self.images / 'possible-image.jp2'
        unsupported.write_bytes(b'synthetic-unsupported-format')
        _, _, _, _, _, first = self.context()
        scope = first['intake']['image_input_scope'][0]
        self.assertEqual(scope['state'], 'partial')
        self.assertIn('possible-image.jp2', str(scope['uninspected_files']))
        unsupported.rename(self.images / 'different.unknown')
        _, _, _, _, _, second = self.context()
        self.assertNotEqual(first['input_sha256'], second['input_sha256'])
        (self.images / 'different.unknown').unlink()
        (self.images / 'notes.md').write_text('Synthetic non-image note.', encoding='utf8')
        _, _, _, _, _, third = self.context()
        self.assertEqual(third['intake']['image_input_scope'][0]['state'], 'complete')

    def test_no_audio_file_is_opened_or_hashed(self):
        old_open = Path.open
        def opened(path, *args, **kwargs):
            if path.suffix.lower() == '.wav':
                raise AssertionError('audio file read')
            return old_open(path, *args, **kwargs)
        with mock.patch.object(Path, 'open', opened):
            _, _, _, _, _, view = self.context()
        self.assertEqual(view['intake']['image_input_scope'][0]['image_count'], 2)
        self.assertNotIn('NEVER_TOUCH.wav', str(view['intake']['image_inventory']))

    def test_media_suffix_on_a_directory_does_not_hide_its_images(self):
        folder = self.images / 'folder.wav'
        folder.mkdir()
        (folder / 'candidate.jpg').write_bytes(b'synthetic-third-image')
        _, _, _, _, _, view = self.context()
        self.assertEqual(view['intake']['image_input_scope'][0]['state'], 'complete')
        self.assertEqual(view['intake']['image_input_scope'][0]['image_count'], 3)
        self.assertIn('candidate.jpg', str(view['intake']['image_inventory']))

    @unittest.skipUnless(sys.platform == 'win32', 'Windows junction control')
    def test_windows_junction_is_not_followed_outside_declared_directory(self):
        outside = self.root / 'outside'
        outside.mkdir()
        (outside / 'outside.png').write_bytes(b'synthetic-not-authorized-root')
        link = self.images / 'junction'
        proc = subprocess.run(['cmd.exe', '/d', '/c', 'mklink', '/J', str(link), str(outside)],
                              capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if proc.returncode:
            self.skipTest('Windows junction creation unavailable in this test environment')
        try:
            _, _, _, _, _, view = self.context()
            self.assertEqual(view['intake']['image_input_scope'][0]['state'], 'partial')
            self.assertNotIn('outside.png', str(view['intake']['image_inventory']))
        finally:
            os.rmdir(link)

    def test_invalid_root_declarations_are_rejected_before_probing_audio(self):
        for bad in (None, {}, [{'kind': 'directory', 'path': str(self.audio)}],
                    [{'kind': 'audio', 'path': str(self.images)}],
                    [{'kind': 'directory', 'path': '', 'entity_id': 'a'}]):
            with self.subTest(value=bad):
                raw = {'protocol': 'prompt-assets/1', 'items': [], 'image_inputs': bad}
                with self.assertRaises(ValueError):
                    workflow.receive_assets(self.asset, self.task, 'synthetic-new-play', raw=raw)

    def test_existing_drama_flow_supports_directory_input(self):
        raw = {'protocol': 'drama-flow/1', 'project_id': 'synthetic-new-play', 'mode': 'trial',
               'resources': {'items': [], 'image_inputs': [{'kind': 'directory', 'path': str(self.images)}]}}
        _, _, _, _, _, result = self.context(raw)
        self.assertEqual(result['intake']['image_input_scope'][0]['image_count'], 2)
        self.assertEqual(len([x for x in result['intake']['image_inventory'] if x.get('origin') == 'unassigned']), 1)


if __name__ == '__main__':
    unittest.main()
