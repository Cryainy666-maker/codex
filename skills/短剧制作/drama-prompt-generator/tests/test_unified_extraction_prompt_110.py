"""Synthetic professional extraction handoff: actual prompt gate and source binding."""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import sys
import unittest
from unittest import mock
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import prompt_workflow as pw

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT.parent / 'hit-drama-novel-adapter' / 'tests' / 'synthetic_extraction_fixture.py'

@unittest.skipUnless(FIXTURE.is_file(), 'unified extraction package unavailable')
class ExtractionPromptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='prompt-extraction-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        env = mock.patch.dict(os.environ, {'NOVEL_VIDEO_SKILLS_ROOT': str(ROOT.parent)})
        env.start(); self.addCleanup(env.stop)
        os.environ.pop('NOVEL_VIDEO_CONFIG', None)
        spec = importlib.util.spec_from_file_location('synthetic_extraction_fixture', FIXTURE)
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        self.fixture = module.extraction_fixture

    def command(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output): code = pw.main(list(map(str, args)))
        return code, json.loads(output.getvalue())

    def make_task(self, form='txt', handoff=True):
        src = self.fixture(self.root/form, source_format=form)
        names = self.root/form/'names.json'; assets = self.root/form/'assets.json'
        pw.write(names, {'Narrator': {'name':'Narrator','name_fr':'Narrateur','name_zh':'旁白','voice':'Voix calme'}})
        pw.write(assets, {'protocol':'prompt-assets/1','items':[]})
        task = self.root/('task-'+form)
        args = ['init', '--speech-output', 'generated/1','--out',task,'--project-id','SYNTHETIC-extraction','--script',src['output'],
                '--names',names,'--assets',assets,'--decision',src['evidence'],'--production-language','fr',
                '--workflow-intake',src['intake']]
        if handoff: args += ['--extraction-handoff',src['handoff']]
        code, receipt = self.command(*args); self.assertEqual(code, 0, receipt)
        pp, project, rp, resources, bp, batch = pw.read_task(task/'project.json')
        project['config']['language'] = 'Français'
        pw.save_task(pp, project, rp, resources, bp, batch)
        return src, pp

    def junction_root(self, directory):
        directory.mkdir(parents=True)
        for name in ('novel-video-workflow-setup', 'hit-drama-novel-adapter', 'drama-prompt-generator'):
            target = ROOT.parent / name
            result = subprocess.run(['cmd', '/c', 'mklink', '/J', str(directory / name), str(target)],
                                    capture_output=True)
            self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        return directory

    def test_junction_root_preserves_chinese_paths_and_rejects_duplicate(self):
        skills = self.junction_root(self.root/'中文项目'/'技能连接')
        for name in ('novel-video-workflow-setup', 'hit-drama-novel-adapter', 'drama-prompt-generator'):
            self.assertTrue((skills/name).is_dir())
            self.assertEqual((skills/name).resolve(), (ROOT.parent/name).resolve())
        result = subprocess.run(['cmd', '/c', 'mklink', '/J', str(skills/'drama-prompt-generator'),
                                 str(ROOT.parent/'drama-prompt-generator')], capture_output=True)
        self.assertNotEqual(result.returncode, 0, (result.stdout, result.stderr))
        self.assertIsInstance(result.stdout, bytes)
        self.assertIsInstance(result.stderr, bytes)

    def test_junction_diagnostics_keep_undecodable_bytes(self):
        success = subprocess.CompletedProcess([], 0, stdout=b'\xff', stderr=b'')
        with mock.patch('subprocess.run', return_value=success):
            self.junction_root(self.root/'synthetic-success')
        failure = subprocess.CompletedProcess([], 1, stdout=b'\xff', stderr=b'\xfe')
        with mock.patch('subprocess.run', return_value=failure):
            with self.assertRaises(AssertionError) as raised:
                self.junction_root(self.root/'synthetic-failure')
        self.assertIn(r'\xff', str(raised.exception))
        self.assertIn(r'\xfe', str(raised.exception))

    def test_configured_junction_resolves_real_handoff_and_bad_config_never_falls_back(self):
        import first_draft
        from runtime_config import handoff_dependencies
        src, pp = self.make_task('txt')
        project_root = self.root/'configured'
        skills = self.junction_root(project_root/'.agents'/'skills')
        config = project_root/'novel-video.config.json'
        pw.write(config, {'schema_version':1, 'project_root':str(project_root),
                          'skills_root':'.agents/skills', 'temp_root':'temp', 'cache_root':'cache'})
        os.environ['NOVEL_VIDEO_CONFIG'] = str(config)
        os.environ['NOVEL_VIDEO_SKILLS_ROOT'] = str(skills)
        deps = handoff_dependencies()
        self.assertEqual(deps['validator'], skills/'hit-drama-novel-adapter/scripts/unified_text.py')
        self.assertEqual(deps['resolver'], skills/'novel-video-workflow-setup/scripts/skills_root.py')
        code, result = self.command('compose-context','--project',pp)
        self.assertEqual(code,0,result)
        _, project, _, resources, _, batch = pw.read_task(pp)
        names = pw.load(pw.resolve(project['sources']['names'], pp.parent))
        before = first_draft.input_subject(project, resources, batch, names)
        self.assertTrue(before)
        os.environ['NOVEL_VIDEO_SKILLS_ROOT'] = str(ROOT.parent)
        code, result = self.command('compose-context','--project',pp)
        self.assertEqual(code,1); self.assertIn('SKILLS_ROOT_CONFIG_MISMATCH',str(result))
        os.environ['NOVEL_VIDEO_CONFIG'] = str(project_root/'missing'/'novel-video.config.json')
        code, result = self.command('compose-context','--project',pp)
        self.assertEqual(code,1); self.assertIn('CONFIG_FILE_NOT_FOUND',str(result))

    def test_logical_skills_junction_cli_keeps_alias_without_environment_override(self):
        src, pp = self.make_task('txt')
        skills = self.junction_root(self.root/'logical'/'skills')
        env = dict(os.environ)
        env.pop('NOVEL_VIDEO_CONFIG', None); env.pop('NOVEL_VIDEO_SKILLS_ROOT', None)
        env['CODEX_HOME'] = str(self.root/'unrelated-codex-home')
        script = skills/'drama-prompt-generator/scripts/prompt_workflow.py'
        result = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(script),
                                 'compose-context', '--project', str(pp)],
                                env=env, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)['production_language'], 'fr')

    def test_resolver_bytes_are_in_plan_and_transaction(self):
        import first_draft
        src, pp = self.make_task('txt')
        _, project, _, resources, _, batch = pw.read_task(pp)
        names = pw.load(pw.resolve(project['sources']['names'], pp.parent))
        initial = first_draft.input_subject(project, resources, batch, names)
        original_read = Path.read_bytes
        altered = [True]
        def changed(path):
            data = original_read(path)
            return data + b'\n# SYNTHETIC changed resolver' if altered[0] and path.name == 'skills_root.py' else data
        with mock.patch.object(Path, 'read_bytes', autospec=True, side_effect=changed):
            self.assertNotEqual(initial, first_draft.input_subject(project, resources, batch, names))
            altered[0] = False
            original_context = first_draft.context
            def change_after_context(*args, **kwargs):
                result = original_context(*args, **kwargs)
                altered[0] = True
                return result
            with mock.patch.object(first_draft, 'context', side_effect=change_after_context):
                with self.assertRaisesRegex(ValueError, 'DRAFT_INPUT_CHANGED_DURING_COMPOSE'):
                    first_draft.run(pw, pp)

    def test_root_change_during_compose_context_refuses_write(self):
        import first_draft
        src, pp = self.make_task('txt')
        alternate = self.junction_root(self.root/'alternate-skills')
        original = first_draft.context
        def switch(*args, **kwargs):
            result = original(*args, **kwargs)
            os.environ['NOVEL_VIDEO_SKILLS_ROOT'] = str(alternate)
            return result
        with mock.patch.object(first_draft, 'context', side_effect=switch):
            with self.assertRaisesRegex(ValueError, 'DRAFT_SKILLS_ROOT_CHANGED_DURING_COMPOSE'):
                first_draft.run(pw, pp)

    def test_actual_txt_and_docx_handoff_accepted_by_prompt_prepare(self):
        for form in ('txt','docx'):
            with self.subTest(form=form):
                src, project = self.make_task(form)
                code, result = self.command('compose-context','--project',project)
                self.assertEqual(code,0,result)
                self.assertEqual(result['production_language'],'fr')
                _, data, _, _, _, batch = pw.read_task(project)
                self.assertEqual(batch['story_units'][0]['text'],'Bonjour.')
                self.assertEqual(batch['story_units'][0]['type'],'vo')
                self.assertEqual(pw.resolve(data['sources']['script'], project.parent),src['output'].resolve())

    def test_actual_localization_and_adaptation_handoffs_match_json(self):
        sibling_tests = FIXTURE.parent
        sys.path.insert(0, str(sibling_tests))
        self.addCleanup(lambda: sys.path.remove(str(sibling_tests)))
        import synthetic_localization_prerequisite_fixture as loc
        import synthetic_adapt_prerequisite_fixture as adapt
        for mode in ('preserve', 'relocate', 'adapt'):
            with self.subTest(mode=mode):
                base = self.root / ('input-' + mode)
                src = (adapt.adapt_prerequisite_fixture(base, prompt_ready=True) if mode == 'adapt'
                       else loc.localization_prerequisite_fixture(base, mode=mode, prompt_ready=True))
                names = base/'names.json'; assets = base/'assets.json'
                pw.write(names, {'narrator': {'name':'Narrateur','name_zh':'旁白','voice':'Voix calme'}})
                pw.write(assets, {'protocol':'prompt-assets/1', 'items':[]})
                task = self.root / ('task-' + mode)
                option = '--adaptation-handoff' if mode == 'adapt' else '--localization-handoff'
                code, result = self.command('init', '--speech-output', 'generated/1','--out',task,'--project-id','synthetic-project',
                    '--script',src['output'],'--names',names,'--assets',assets,'--decision',src['source'],
                    '--production-language','fr','--workflow-intake',src['intake'],option,src['handoff'])
                self.assertEqual(code,0,result)
                pp, project, rp, resources, bp, batch = pw.read_task(task/'project.json')
                project['config']['language'] = 'Français'
                pw.save_task(pp,project,rp,resources,bp,batch)
                code, result = self.command('compose-context','--project',pp)
                self.assertEqual(code,0,result)
                self.assertEqual([u['type'] for u in batch['story_units']], ['vo','action'])
                self.assertEqual(batch['story_units'][0]['text'],'SYNTHETIC narration.')
                wrong = '--localization-handoff' if mode == 'adapt' else '--adaptation-handoff'
                code, result = self.command('intake-bind','--project',pp,'--workflow-intake',src['intake'],wrong,src['handoff'])
                self.assertEqual(code,0,result)
                code, result = self.command('compose-context','--project',pp)
                self.assertEqual(code,1); self.assertIn('INTAKE_TEXT_HANDOFF_REQUIRED_OR_CONFLICT',str(result))

    def test_novel_adapt_uses_adopted_script_not_lightweight_novel_init(self):
        sibling_tests = FIXTURE.parent
        sys.path.insert(0, str(sibling_tests))
        self.addCleanup(lambda: sys.path.remove(str(sibling_tests)))
        import synthetic_adapt_prerequisite_fixture as adapt
        base = self.root/'novel-adapt'
        src = adapt.adapt_prerequisite_fixture(base, prompt_ready=True, source_kind='novel')
        names = base/'names.json'; assets = base/'assets.json'
        pw.write(names, {'narrator': {'name':'Narrateur','name_zh':'旁白','voice':'Voix calme'}})
        pw.write(assets, {'protocol':'prompt-assets/1','items':[]})
        denied = self.root/'novel-direct-refused'
        code, result = self.command('novel-init', '--speech-output', 'generated/1','--out',denied,'--project-id','synthetic-project',
            '--novel',src['source'],'--script',src['output'],'--source-map',base/'not-used.json',
            '--names',names,'--assets',assets,'--decision',src['source'],'--production-language','fr',
            '--workflow-intake',src['intake'])
        self.assertEqual(code,1); self.assertIn('INTAKE_NOVEL_ADAPT_REQUIRES_ADOPTED_SCRIPT_INIT',str(result))
        self.assertFalse(denied.exists())
        task = self.root/'novel-adapt-script'
        code, result = self.command('init', '--speech-output', 'generated/1','--out',task,'--project-id','synthetic-project','--script',src['output'],
            '--names',names,'--assets',assets,'--decision',src['source'],'--production-language','fr',
            '--workflow-intake',src['intake'])
        self.assertEqual(code,0,result)
        pp, project, rp, resources, bp, batch = pw.read_task(task/'project.json')
        project['config']['language'] = 'Français'
        pw.save_task(pp,project,rp,resources,bp,batch)
        code, result = self.command('compose-context','--project',pp)
        self.assertEqual(code,1); self.assertIn('INTAKE_TEXT_HANDOFF_REQUIRED_OR_CONFLICT',str(result))
        code, result = self.command('intake-bind','--project',pp,'--workflow-intake',src['intake'],
                                    '--adaptation-handoff',src['handoff'])
        self.assertEqual(code,0,result)
        code, result = self.command('compose-context','--project',pp)
        self.assertEqual(code,0,result)
        self.assertEqual([u['type'] for u in batch['story_units']],['vo','action'])
        # Adopted script's historical snapshot already carries script authorization;
        # the later prompt-only request must not require a second script grant.
        current = pw.load(src['intake']); current['authorization']['actions'] = ['prompt']
        pw.write(src['intake'], current)
        code, result = self.command('intake-bind','--project',pp,'--workflow-intake',src['intake'],
                                    '--adaptation-handoff',src['handoff'])
        self.assertEqual(code,0,result)
        code, result = self.command('compose-context','--project',pp)
        self.assertEqual(code,0,result)
        src['source'].write_text('SYNTHETIC changed original', encoding='utf-8')
        code, result = self.command('compose-context','--project',pp)
        self.assertEqual(code,1); self.assertIn('INTAKE_FILE_CHANGED',str(result))

    def test_setup_helper_drift_blocks_and_changes_plan_identity(self):
        from unittest import mock
        import first_draft
        src, pp = self.make_task('txt')
        _, project, _, resources, _, batch = pw.read_task(pp)
        names = pw.load(pw.resolve(project['sources']['names'], pp.parent))
        before = first_draft.input_subject(project, resources, batch, names)
        original_read = Path.read_bytes
        def altered_bytes(path):
            data = original_read(path)
            return data + b'\n# SYNTHETIC drift' if path.name == 'workflow_intake.py' and 'novel-video-workflow-setup' in str(path) else data
        with mock.patch.object(Path, 'read_bytes', autospec=True, side_effect=altered_bytes):
            self.assertNotEqual(before, first_draft.input_subject(project, resources, batch, names))
            with self.assertRaisesRegex(ValueError, 'INTAKE_SHARED_HELPER_MISMATCH'):
                pw.require_prompt_intake(project, pp.parent)

    def test_author_plan_binds_current_text_validator_code(self):
        from unittest import mock
        import first_draft
        src, pp = self.make_task('txt')
        _, project, _, resources, _, batch = pw.read_task(pp)
        names = pw.load(pw.resolve(project['sources']['names'], pp.parent))
        before = first_draft.input_subject(project, resources, batch, names)
        original = Path.read_bytes
        def changed(path):
            data = original(path)
            return data + b'\n# SYNTHETIC changed validator' if path.name == 'unified_text.py' else data
        with mock.patch.object(Path, 'read_bytes', autospec=True, side_effect=changed):
            after = first_draft.input_subject(project, resources, batch, names)
        self.assertNotEqual(before, after)

    def test_missing_handoff_and_changed_review_block_creation(self):
        src, project = self.make_task('txt', handoff=False)
        code, result = self.command('compose-context','--project',project)
        self.assertEqual(code,1); self.assertIn('INTAKE_TEXT_HANDOFF_REQUIRED_OR_CONFLICT',str(result))
        code, result = self.command('intake-bind','--project',project,'--workflow-intake',src['intake'],
                                    '--extraction-handoff',src['handoff'])
        self.assertEqual(code,0,result)
        code, result = self.command('compose-context','--project',project)
        self.assertEqual(code,0,result)
        src['reviews']['author']['sha256'] = '0'*64
        handoff = pw.load(src['handoff']); handoff['reviews']['author'] = src['reviews']['author']; pw.write(src['handoff'],handoff)
        code, result = self.command('compose-context','--project',project)
        self.assertEqual(code,1); self.assertIn('INTAKE_FILE_CHANGED',str(result))

if __name__ == '__main__': unittest.main()
