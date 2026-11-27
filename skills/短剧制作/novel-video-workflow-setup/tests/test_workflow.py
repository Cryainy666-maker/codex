import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location('workflow_setup', Path(__file__).resolve().parents[1] / 'scripts/workflow.py')
w = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(w)


class InstallationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / '发行包 带空格'
        self.project = self.root / '接收方项目'
        self.source.mkdir()
        self.files = {
            'skills/example-skill/SKILL.md': '---\nname: example-skill\ndescription: fixture\n---\nFixture only.\n',
            'docs/start.md': 'Synthetic installation fixture, no platform.',
            'config.example.json': json.dumps({'schema_version': 1, 'project_root': '.',
                'skills_root': '.agents/skills', 'temp_root': '.novel-video/temp',
                'cache_root': '.novel-video/cache', 'tools': {}}),
        }
        self.release('1.0.0')

    def tearDown(self):
        self.temp.cleanup()

    def release(self, version):
        rows = []
        for rel, text in self.files.items():
            p = self.source / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding='utf-8')
            rows.append({'path': rel, 'sha256': w.digest(p), 'bytes': p.stat().st_size})
        w.write(self.source / 'release-manifest.json', {'schema_version': 1,
            'name': w.NAME, 'version': version, 'interface_major': 1,
            'skills': sorted(p.name for p in (self.source / 'skills').iterdir() if p.is_dir()), 'files': rows})

    def test_install_nondefault_path_keeps_user_entry_and_settings(self):
        self.project.mkdir()
        (self.project / 'AGENTS.md').write_text('User rule: keep this.\n', encoding='utf-8')
        result = w.install(self.source, self.project)
        self.assertEqual(result['status'], 'INSTALLED_RELOAD_REQUIRED')
        self.assertTrue((self.project / 'AGENTS.md').read_text(encoding='utf-8').startswith('User rule: keep this.'))
        self.assertEqual(w.verify_installed(self.project)[1], [])
        self.assertEqual(w.install(self.source, self.project)['status'], 'ALREADY_CURRENT')
        self.assertEqual(w.config(self.project)['temp_root'], str(self.project / '.novel-video/temp'))

    def test_existing_unowned_skill_is_not_overwritten(self):
        skill = self.project / '.agents/skills/example-skill'
        skill.mkdir(parents=True)
        (skill / 'SKILL.md').write_text('Personal skill', encoding='utf-8')
        with self.assertRaises(w.WorkflowError):
            w.install(self.source, self.project)
        self.assertEqual((skill / 'SKILL.md').read_text(encoding='utf-8'), 'Personal skill')

    def test_update_archives_owned_version_and_preserves_config(self):
        w.install(self.source, self.project)
        config_file = self.project / w.CONFIG
        cfg = w.read(config_file)
        cfg['sfx_library'] = 'my-sounds'
        w.write(config_file, cfg)
        self.files['skills/example-skill/SKILL.md'] += '\nNew behavior.'
        self.release('1.1.0')
        result = w.install(self.source, self.project, updating=True)
        archive = Path(result['archive'])
        self.assertTrue((archive / '.agents/skills/example-skill/SKILL.md').exists())
        self.assertTrue((archive / '归档映射.json').exists())
        self.assertEqual(w.read(config_file)['sfx_library'], 'my-sounds')
        self.assertEqual(w.verify_installed(self.project)[1], [])

    def test_modified_file_blocks_update_without_losing_changes(self):
        w.install(self.source, self.project)
        target = self.project / '.agents/skills/example-skill/SKILL.md'
        target.write_text('User edited this', encoding='utf-8')
        self.release('1.1.0')
        with self.assertRaisesRegex(w.WorkflowError, 'Protecting local changes'):
            w.install(self.source, self.project, updating=True)
        self.assertEqual(target.read_text(encoding='utf-8'), 'User edited this')

    def legacy_entry_install(self):
        legacy = w.BEGIN + '\nSYNTHETIC previous release entry.\n' + w.END
        self.release('1.0.1')
        self.project.mkdir()
        (self.project / 'AGENTS.md').write_text('Receiver rule before.\n', encoding='utf-8')
        with patch.object(w, 'BLOCK', legacy):
            w.install(self.source, self.project)
        state = w.read(w.state_path(self.project))
        del state['entry_block_sha256']
        # Minimal legacy-state fixture; full public release upgrades are validated separately.
        rel = '.agents/skills/novel-video-workflow-setup/scripts/workflow.py'
        script = self.project / rel
        script.parent.mkdir(parents=True)
        script.write_text('BLOCK = ' + repr(legacy) + '\n', encoding='utf-8')
        state['managed_files'][rel] = {'sha256': w.digest(script)}
        w.write(w.state_path(self.project), state)
        return legacy

    def test_legacy_entry_upgrades_when_new_release_changes_instructions(self):
        legacy = self.legacy_entry_install()
        self.assertNotEqual(legacy, w.BLOCK)
        self.assertEqual(w.verify_installed(self.project)[1], [])
        self.release('1.1.0')
        w.install(self.source, self.project, updating=True)
        text = (self.project / 'AGENTS.md').read_text(encoding='utf-8')
        self.assertTrue(text.startswith('Receiver rule before.'))
        self.assertIn(w.BLOCK, text)
        self.assertEqual(w.verify_installed(self.project)[1], [])
        self.assertIn('entry_block_sha256', w.read(w.state_path(self.project)))

    def test_legacy_entry_edit_still_blocks_update(self):
        self.legacy_entry_install()
        path = self.project / 'AGENTS.md'
        path.write_text(path.read_text(encoding='utf-8').replace('previous release', 'local user edited'), encoding='utf-8')
        before = path.read_bytes()
        self.release('1.1.0')
        with self.assertRaisesRegex(w.WorkflowError, 'Protecting local changes'):
            w.install(self.source, self.project, updating=True)
        self.assertEqual(path.read_bytes(), before)

    def test_legacy_expected_entry_requires_untampered_installed_source(self):
        self.legacy_entry_install()
        path = self.project / '.agents/skills/novel-video-workflow-setup/scripts/workflow.py'
        path.write_text('BLOCK = ' + repr(w.BLOCK), encoding='utf-8')
        self.assertIsNone(w.installed_entry_digest(self.project, w.read(w.state_path(self.project))))
        self.assertTrue(w.verify_installed(self.project)[1])

    def test_recorded_entry_digest_is_independent_of_new_program_block(self):
        w.install(self.source, self.project)
        with patch.object(w, 'BLOCK', w.BEGIN + '\nSYNTHETIC next version.\n' + w.END):
            self.assertEqual(w.verify_installed(self.project)[1], [])

    def test_entry_digest_protects_block_but_preserves_receiver_rules(self):
        w.install(self.source, self.project)
        path = self.project / 'AGENTS.md'
        path.write_text('Receiver prefix.\n' + path.read_text(encoding='utf-8') + '\nReceiver suffix.', encoding='utf-8')
        self.assertEqual(w.verify_installed(self.project)[1], [])
        path.write_text(path.read_text(encoding='utf-8').replace('1. 读取', '1. User changed'), encoding='utf-8')
        self.assertTrue(any('managed entry changed' in p for p in w.verify_installed(self.project)[1]))

    def test_failed_publish_rolls_back_original(self):
        w.install(self.source, self.project)
        before = w.digest(self.project / '.agents/skills/example-skill/SKILL.md')
        self.files['skills/example-skill/SKILL.md'] += '\nUpdated.'
        self.release('1.1.0')
        move = w.shutil.move
        def fail_once(src, dst):
            if 'staging' in str(src) and str(dst).endswith('example-skill'):
                raise OSError('Synthetic publish failure')
            return move(src, dst)
        with patch.object(w.shutil, 'move', side_effect=fail_once):
            with self.assertRaises(OSError):
                w.install(self.source, self.project, updating=True)
        self.assertEqual(w.digest(self.project / '.agents/skills/example-skill/SKILL.md'), before)
        self.assertEqual(w.verify_installed(self.project)[1], [])

    def test_traversal_duplicate_and_unlisted_files_are_rejected(self):
        manifest = w.read(self.source / 'release-manifest.json')
        manifest['files'][0]['path'] = '../escape'
        w.write(self.source / 'release-manifest.json', manifest)
        with self.assertRaises(w.WorkflowError):
            w.verify_distribution(self.source)
        self.release('1.0.0')
        (self.source / 'secret.env').write_text('not allowed', encoding='utf-8')
        with self.assertRaises(w.WorkflowError):
            w.verify_distribution(self.source)

    def test_unknown_result_guard_not_overridden_by_install(self):
        w.install(self.source, self.project)
        state = self.project / 'work/novel-video.json'
        state.write_text('{"reservation":"unknown"}', encoding='utf-8')
        self.release('1.1.0')
        w.install(self.source, self.project, updating=True)
        self.assertEqual(state.read_text(encoding='utf-8'), '{"reservation":"unknown"}')

    def test_lock_is_exclusive_and_never_stolen(self):
        self.project.mkdir()
        with w.install_lock(self.project):
            with self.assertRaises(w.WorkflowError):
                with w.install_lock(self.project):
                    self.fail('A second writer acquired the lock')

    def test_incompatible_update_is_blocked(self):
        w.install(self.source, self.project)
        self.release('2.0.0')
        manifest = w.read(self.source / 'release-manifest.json')
        manifest['interface_major'] = 2
        w.write(self.source / 'release-manifest.json', manifest)
        with self.assertRaisesRegex(w.WorkflowError, 'Incompatible'):
            w.install(self.source, self.project, updating=True)

    def test_downgrade_is_blocked(self):
        self.release('1.2.0')
        w.install(self.source, self.project)
        self.release('1.1.9')
        with self.assertRaisesRegex(w.WorkflowError, 'strictly newer'):
            w.install(self.source, self.project, updating=True)

    def test_reversed_instruction_markers_are_rejected(self):
        with self.assertRaisesRegex(w.WorkflowError, 'reversed'):
            w.merge_entry(w.END + '\n' + w.BEGIN)

    def test_active_project_override_is_merged_and_preserved(self):
        self.project.mkdir()
        override = self.project / 'AGENTS.override.md'
        override.write_text('My overriding instructions.\n', encoding='utf-8')
        w.install(self.source, self.project)
        self.assertTrue(override.read_text(encoding='utf-8').startswith('My overriding instructions.'))
        self.assertEqual(w.verify_installed(self.project)[1], [])
        self.assertFalse((self.project / 'AGENTS.md').exists())

    def test_unowned_distribution_is_preserved(self):
        existing = self.project / '.novel-video/distribution'
        existing.mkdir(parents=True)
        (existing / 'keep.txt').write_text('Keep this', encoding='utf-8')
        with self.assertRaisesRegex(w.WorkflowError, 'not owned'):
            w.install(self.source, self.project)
        self.assertEqual((existing / 'keep.txt').read_text(encoding='utf-8'), 'Keep this')

    def test_managed_junction_is_rejected_before_any_write(self):
        outside = self.root / 'outside'
        outside.mkdir()
        self.project.mkdir()
        link = self.project / '.novel-video'
        if os.name == 'nt':
            # Junctions need no symlink privilege on Windows.
            import subprocess
            result = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(outside)], capture_output=True)
            if result.returncode:
                self.skipTest('This machine cannot create a test junction')
        else:
            link.symlink_to(outside, target_is_directory=True)
        try:
            with self.assertRaises(w.WorkflowError):
                w.install(self.source, self.project)
            self.assertEqual(list(outside.iterdir()), [])
        finally:
            link.rmdir() if os.name == 'nt' else link.unlink()

    def test_only_managed_skills_can_run(self):
        w.install(self.source, self.project)
        other = self.project / '.agents/skills/unowned/scripts'
        other.mkdir(parents=True)
        (other / 'script.py').write_text('raise RuntimeError("must not run")', encoding='utf-8')
        with self.assertRaisesRegex(w.WorkflowError, 'not managed'):
            w.run_skill(self.project, 'unowned', ['scripts/script.py'])

    def test_missing_python_has_explicit_error(self):
        w.install(self.source, self.project)
        cfg = w.read(self.project / w.CONFIG)
        cfg['tools']['python'] = './does-not-exist/python'
        w.write(self.project / w.CONFIG, cfg)
        with self.assertRaisesRegex(w.WorkflowError, 'Python is unavailable'):
            w.self_test(self.project)

    def test_self_test_discovers_controller_directory_with_current_root(self):
        self.project.mkdir()
        skills = Path(__file__).resolve().parents[2]
        cfg = {'skills_root': str(skills), 'project_root': str(self.project), 'tools': {'python': sys.executable}}
        completed = subprocess.CompletedProcess([], 0, stdout='SYNTHETIC dispatch only', stderr='')
        with patch.object(w, 'config', return_value=cfg), patch.object(w, 'verify_installed', return_value=({'release_sha256': 'SYNTHETIC'}, [])), \
             patch.object(w, 'environment', return_value={'R3_SKILLS_ROOT': 'stale-root'}), patch.object(w.subprocess, 'run', return_value=completed) as run:
            report = w.self_test(self.project)
        calls = [call for call in run.call_args_list if str(skills / 'drama-novel-video-controller/tests') in call.args[0]]
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].args[0][-1], 'test*.py')
        self.assertEqual(calls[0].kwargs['env']['R3_SKILLS_ROOT'], str(skills))
        self.assertNotIn('asset-consumer', [row['name'] for row in report['checks']])
        self.assertIn('selected_integration_jobs', report['test_selection_scope'])

    def test_distribution_doc_links_follow_installed_skills(self):
        rel = 'docs/start.md'
        self.files[rel] = '[skill](../skills/example-skill/SKILL.md)'
        self.release('1.0.0')
        w.install(self.source, self.project)
        doc = self.project / '.novel-video/distribution/docs/start.md'
        text = doc.read_text(encoding='utf-8')
        href = text[text.index('(') + 1:text.index(')')]
        self.assertEqual((doc.parent / href).resolve(), self.project / '.agents/skills/example-skill/SKILL.md')
        self.assertEqual(w.verify_installed(self.project)[1], [])

    def test_interrupted_publication_blocks_another_writer(self):
        w.install(self.source, self.project)
        w.write(self.project / '.novel-video/install-transaction.json', {'status': 'publishing'})
        self.assertTrue(w.verify_installed(self.project)[1])
        with self.assertRaisesRegex(w.WorkflowError, 'interrupted'):
            w.install(self.source, self.project, updating=True)

    def test_governance_failure_rolls_back_installation(self):
        self.files['skills/novel-video-workflow-setup/SKILL.md'] = 'Synthetic setup fixture'
        self.files['skills/novel-video-workflow-setup/scripts/governance/governance.py'] = 'raise SystemExit(7)'
        self.release('1.0.0')
        with self.assertRaisesRegex(w.WorkflowError, 'governance initialization failed'):
            w.install(self.source, self.project)
        self.assertFalse(w.state_path(self.project).exists())
        self.assertFalse((self.project / '.agents/skills/example-skill').exists())
        self.assertFalse((self.project / '.novel-video/rules').exists())
        self.assertEqual(w.read(self.project / '.novel-video/install-transaction.json')['status'], 'rolled_back')


if __name__ == '__main__':
    unittest.main()
