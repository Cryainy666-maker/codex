"""Explicit asset project boundaries; synthetic inputs, no media acceptance."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import first_draft
import prompt_workflow as w


class ExplicitAssetProjectIdentity(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='synthetic-project-id-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.asset = self.root / 'assets.json'

    def receive(self, value, expected='current'):
        return w.receive_assets(self.asset, self.root, expected, raw=value)

    def test_known_foreign_id_is_rejected_without_creating_task(self):
        handoff = {'protocol': 'prompt-assets/1', 'project_id': 'other', 'items': []}
        with self.assertRaisesRegex(ValueError, 'Asset project mismatch'):
            self.receive(handoff)
        script, names, decision = self.write_inputs(handoff)
        target = self.root / 'not-created'
        with self.assertRaisesRegex(ValueError, 'Asset project mismatch'):
            w.init_task(target, 'current', script, names, self.asset, decision, language='es', speech_output=w.GENERATED_SPEECH)
        self.assertFalse(target.exists())

    def test_same_id_and_unknown_legacy_id_keep_old_upstream_shape(self):
        for case, value in [('same', 'current'), ('null', None), ('empty', ''), ('blank', '  \t')]:
            with self.subTest(case=case):
                rows, upstream = self.receive({'protocol': 'prompt-assets/1', 'project_id': value, 'items': []})
                self.assertEqual(rows, [])
                self.assertEqual(upstream, {'provider': 'user-inventory', 'native_binding_verified': False})
        rows, upstream = self.receive({'protocol': 'prompt-assets/1', 'items': []})
        self.assertEqual(rows, [])
        self.assertEqual(upstream, {'provider': 'user-inventory', 'native_binding_verified': False})

    def test_non_string_ids_are_invalid_even_when_falsy(self):
        for value in (False, True, 0, 1, 0.0, [], ['current'], {}, {'id': 'current'}):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, 'project_id must be text'):
                    self.receive({'protocol': 'prompt-assets/1', 'project_id': value, 'items': []})

    def test_project_strings_compare_exactly_without_guessing(self):
        for value in ('Current', 'current ', ' current', 'CURRENT', 'current-2'):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, 'Asset project mismatch'):
                    self.receive({'protocol': 'prompt-assets/1', 'project_id': value, 'items': []})
        rows, _ = self.receive({'protocol': 'prompt-assets/1', 'project_id': 'other', 'items': []}, None)
        self.assertEqual(rows, [])  # no target identity to compare, not proof of belonging

    def test_existing_drama_flow_identity_requirement_is_unchanged(self):
        base = {'protocol': 'drama-flow/1', 'mode': 'trial', 'resources': {'items': []}}
        for value in ('other', '', None):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, 'Asset project mismatch'):
                    self.receive(dict(base, project_id=value))
        rows, upstream = self.receive(dict(base, project_id='current'))
        self.assertEqual(rows, [])
        self.assertEqual(upstream['project_id'], 'current')

    def test_captured_raw_is_checked_without_reopening_handoff(self):
        missing_path = self.root / 'does-not-exist.json'
        raw = {'protocol': 'prompt-assets/1', 'project_id': 'other', 'items': []}
        with self.assertRaisesRegex(ValueError, 'Asset project mismatch'):
            w.receive_assets(missing_path, self.root, 'current', raw=raw)

    def write_inputs(self, handoff):
        script = self.root / 'script.json'
        names = self.root / 'names.json'
        decision = self.root / 'decision.txt'
        w.write(script, [{'episode': 1, 'scenes': [{'id': 's', 'heading_es': 'Sala', 'beats': [
            {'type': 'action', 'speaker': '', 'es': 'Una puerta permanece cerrada.'}]}]}])
        w.write(names, {'ana': {'name': 'Ana'}})
        w.write(self.asset, handoff)
        decision.write_text('Synthetic source decision; not human adoption.', encoding='utf8')
        return script, names, decision

    def legacy_misbound_task(self):
        same = {'protocol': 'prompt-assets/1', 'project_id': 'current', 'items': []}
        script, names, decision = self.write_inputs(same)
        target = self.root / 'legacy-task'
        from synthetic_intake import make as synthetic_intake
        intake=synthetic_intake(script, 'current', 'es')
        w.init_task(target, 'current', script, names, self.asset, decision, language='es', intake_path=intake, speech_output=w.GENERATED_SPEECH)
        project_path = target / 'project.json'
        project = w.load(project_path)
        # Emulate an old task whose original accepted handoff declared another project:
        # keep project source hash current so this tests identity, not a stale file.
        w.write(self.asset, dict(same, project_id='other'))
        project['sources']['assets'] = w.ref(self.asset, target)
        w.write(project_path, project)
        return project_path

    def test_existing_misbound_task_is_blocked_in_context_check_and_resume(self):
        project = self.legacy_misbound_task()
        with self.assertRaisesRegex(ValueError, 'Asset project mismatch'):
            first_draft.run(w, project)
        report = w.check(project, stage='plan')
        self.assertEqual(report['status'], 'BLOCKED')
        self.assertTrue(any('Asset project mismatch' in str(row) for row in report['errors']))
        output = self.root / 'existing-output'
        output.mkdir()
        sentinel = output / 'keep.txt'
        sentinel.write_text('leave existing bytes alone', encoding='utf8')
        before = sentinel.read_bytes()
        resume = w.resume_build(project, output, package_registered_audio=False)
        self.assertEqual(resume['status'], 'BLOCKED')
        self.assertTrue(any('Asset project mismatch' in str(row) for row in resume['errors']))
        self.assertEqual(sentinel.read_bytes(), before)
        self.assertEqual([p.name for p in output.iterdir()], ['keep.txt'])

    def test_changed_source_is_not_silently_rebound(self):
        script, names, decision = self.write_inputs({'protocol': 'prompt-assets/1', 'items': []})
        target = self.root / 'stale-task'
        from synthetic_intake import make as synthetic_intake
        intake=synthetic_intake(script, 'current', 'es')
        w.init_task(target, 'current', script, names, self.asset, decision, language='es', intake_path=intake, speech_output=w.GENERATED_SPEECH)
        w.write(self.asset, {'protocol': 'prompt-assets/1', 'project_id': 'other', 'items': []})
        with self.assertRaisesRegex(ValueError, 'DRAFT_SOURCE_FILE_CHANGED:assets'):
            first_draft.run(w, target / 'project.json')
        report = w.check(target / 'project.json', stage='draft')
        self.assertEqual(report['status'], 'BLOCKED')


if __name__ == '__main__':
    unittest.main()
