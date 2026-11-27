"""Unassigned real-image inventory, without casting or real audio access."""
import copy
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import first_draft as draft
import prompt_workflow as workflow
import workflow_contract as contract
from test_first_draft import inputs


class UnassignedImageIntake(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='prompt-image-unassigned-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'source'
        self.source.mkdir()
        self.task = self.root / 'task'
        self.task.mkdir()
        self.image = self.source / 'person-unassigned.png'
        self.image.write_bytes(b'synthetic-image-one')
        self.asset_path = self.source / 'assets.json'
        self.sha = hashlib.sha256(self.image.read_bytes()).hexdigest()
        self.candidate = {'file': {'path': self.image.name, 'sha256': self.sha},
                          'group': 'supplied photographs', 'status': 'unassigned',
                          'selection': 'candidate'}

    def receive(self, raw, expected='synthetic-new-play'):
        return workflow.receive_assets(self.asset_path, self.task, expected, raw=raw)

    def context(self, raw):
        _, upstream = self.receive(raw)
        project, resources, batch, names, plan = inputs()
        project['_path'] = str(self.task / 'project.json')
        resources['upstream'] = upstream
        return project, resources, batch, names, plan, draft.context(project, resources, batch, names)

    def user_handoff(self):
        return {'protocol': 'prompt-assets/1', 'project_id': 'synthetic-new-play',
                'items': [], 'unassigned_images': [copy.deepcopy(self.candidate)]}

    def test_writer_can_find_candidate_without_cast_code_or_adoption(self):
        p, r, b, n, plan, view = self.context(self.user_handoff())
        candidates = [x for x in view['intake']['image_inventory'] if x.get('origin') == 'unassigned']
        self.assertEqual(len(candidates), 1)
        row = candidates[0]
        self.assertIsNone(row['entity_id'])
        self.assertIsNone(row['resource_id'])
        self.assertIsNone(row['code'])
        self.assertEqual(row['file_state'], 'present')
        self.assertEqual(row['actual_sha256'], self.sha)
        self.assertEqual((self.task / row['file']['path']).resolve(), self.image.resolve())
        self.assertEqual(row['project_identity'], 'declared_match')
        self.assertNotIn(self.image.name, str(view['resources']))
        self.assertFalse(any((x.get('file') or {}).get('sha256') == self.sha
                             for x in contract.planning_items(r)[0].values()))
        self.assertFalse(any((x.get('file') or {}).get('sha256') == self.sha
                             for x in contract.code_template(p, r, self.task)['bindings']))

    def test_unassigned_image_hash_does_not_need_newer_python_file_digest(self):
        with mock.patch.object(hashlib, 'file_digest', None, create=True):
            _, _, _, _, _, view = self.context(self.user_handoff())
        row = next(x for x in view['intake']['image_inventory'] if x.get('origin') == 'unassigned')
        self.assertEqual(row['actual_sha256'], self.sha)

    def test_legacy_handoff_shape_is_unchanged_and_unknown_identity_stays_unknown(self):
        items, old = self.receive({'protocol': 'prompt-assets/1', 'items': []})
        self.assertEqual(items, [])
        self.assertEqual(old, {'provider': 'user-inventory', 'native_binding_verified': False})
        raw = self.user_handoff()
        raw.pop('project_id')
        _, _, _, _, _, view = self.context(raw)
        row = next(x for x in view['intake']['image_inventory'] if x.get('origin') == 'unassigned')
        self.assertEqual(row['project_identity'], 'unknown')
        raw['project_id'] = 'other-play'
        with self.assertRaisesRegex(ValueError, 'Asset project mismatch'):
            self.receive(raw)

    def test_existing_drama_flow_can_expose_neutral_candidate(self):
        raw = {'protocol': 'drama-flow/1', 'project_id': 'synthetic-new-play',
               'mode': 'trial', 'resources': {'items': [], 'unassigned_images': [copy.deepcopy(self.candidate)]}}
        p, r, b, n, _, view = self.context(raw)
        found = [x for x in view['intake']['image_inventory'] if x.get('origin') == 'unassigned']
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]['actual_sha256'], self.sha)
        self.assertEqual(found[0]['project_identity'], 'declared_match')
        self.assertEqual(len(contract.planning_items(r)[0]), 3)

    def test_changed_or_missing_file_invalidates_old_writer_plan_but_not_text_context(self):
        p, r, b, n, plan, view = self.context(self.user_handoff())
        plan['input_sha256'] = view['input_sha256']
        self.image.write_bytes(b'synthetic-image-two')  # same length, different bytes
        after = draft.context(p, r, b, n)
        row = next(x for x in after['intake']['image_inventory'] if x.get('origin') == 'unassigned')
        self.assertEqual(row['file_state'], 'changed')
        self.assertNotEqual(after['input_sha256'], plan['input_sha256'])
        with self.assertRaisesRegex(ValueError, 'DRAFT_INPUT_CHANGED'):
            draft.compose(p, r, b, n, plan)
        self.image.unlink()
        missing = draft.context(p, r, b, n)
        row = next(x for x in missing['intake']['image_inventory'] if x.get('origin') == 'unassigned')
        self.assertEqual(row['file_state'], 'missing')
        self.assertNotEqual(after['input_sha256'], missing['input_sha256'])

    def test_wrong_type_and_attempted_identity_or_audio_in_candidates_are_rejected(self):
        bad_rows = [None, {}, 'string', [None], [{'file': None}],
                    [dict(self.candidate, entity_id='someone')],
                    [dict(self.candidate, code='Image1009')],
                    [dict(self.candidate, selection='adopted')],
                    [{'file': {'path': 'not-an-image.wav', 'sha256': self.sha}}]]
        for bad in bad_rows:
            with self.subTest(candidate=bad):
                raw = self.user_handoff()
                raw['unassigned_images'] = bad
                with self.assertRaises(ValueError):
                    self.receive(raw)

    def test_audio_reference_is_not_probed(self):
        p, r, b, n, _, _ = self.context(self.user_handoff())
        r['items'].append({'id': 'audio-poison', 'kind': 'audio', 'entity_id': 'a',
                           'file': {'path': str(self.root / 'NEVER_TOUCH.wav'), 'sha256': '0' * 64}})
        old_is_file, old_open = Path.is_file, Path.open
        def is_file(path):
            if path.name == 'NEVER_TOUCH.wav':
                raise AssertionError('unexpected audio stat')
            return old_is_file(path)
        def opened(path, *args, **kwargs):
            if path.name == 'NEVER_TOUCH.wav':
                raise AssertionError('unexpected audio read')
            return old_open(path, *args, **kwargs)
        with mock.patch.object(Path, 'is_file', is_file), mock.patch.object(Path, 'open', opened):
            view = draft.context(p, r, b, n)
        self.assertEqual(len([x for x in view['intake']['image_inventory'] if x.get('origin') == 'unassigned']), 1)

    def test_global_snapshot_tracks_candidate_bytes_without_treating_it_as_adopted(self):
        script, names, decision = (self.source / x for x in ('script.json', 'names.json', 'decision.txt'))
        workflow.write(script, [{'episode': 1, 'scenes': [{'id': 's', 'heading_es': 'Sala', 'beats': [
            {'type': 'action', 'speaker': '', 'es': 'Una puerta permanece cerrada.'}]}]}])
        workflow.write(names, {'a': {'name': 'Ana'}})
        workflow.write(self.asset_path, self.user_handoff())
        decision.write_text('Synthetic decision, not human adoption.', encoding='utf8')
        target = self.root / 'new-task'
        workflow.init_task(target, 'synthetic-new-play', script, names, self.asset_path, decision, language='es', speech_output=workflow.GENERATED_SPEECH)
        before = workflow.snapshot(target / 'project.json')
        self.image.write_bytes(b'synthetic-image-two')
        after = workflow.snapshot(target / 'project.json')
        self.assertNotEqual(before, after)
        rows = workflow.load(target / 'resources.json')
        self.assertEqual(rows['items'], [])
        self.assertEqual(len(rows['upstream']['unassigned_images']), 1)


if __name__ == '__main__':
    unittest.main()
