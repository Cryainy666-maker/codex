import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SKILLS = Path(__file__).resolve().parents[2]
NAMES = ('novel-video-workflow-setup', 'hit-drama-novel-adapter',
         'drama-remake-adaptation-pipeline', 'drama-prompt-generator')


@unittest.skipUnless(os.name == 'nt', 'Windows junction regression')
class SkillsRootTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=os.environ.get('NOVEL_VIDEO_TEST_TEMP'))
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.codex = self.base / 'codex'
        self.installed = self.codex / 'skills'
        self.installed.mkdir(parents=True)
        self.links = []
        self.addCleanup(self.remove_junctions)
        self.junctions(self.installed)
        self.physical = self.base / 'physical' / 'professional'
        self.physical.mkdir(parents=True)
        for skill, script in [('hit-drama-novel-adapter', 'unified_text.py'),
                              ('drama-remake-adaptation-pipeline', 'unified_remake.py')]:
            dest = self.physical / skill / 'scripts'
            dest.mkdir(parents=True)
            shutil.copy2(SKILLS / skill / 'scripts' / script, dest / script)
            shutil.copy2(SKILLS / skill / 'SKILL.md', dest.parent / 'SKILL.md')
            if skill == 'drama-remake-adaptation-pipeline':
                shutil.copy2(SKILLS / skill / 'scripts' / 'pipeline.py', dest / 'pipeline.py')

    def remove_junctions(self):
        for path in reversed(self.links):
            os.rmdir(path)

    def junctions(self, root):
        for name in NAMES:
            path = root / name
            env = dict(os.environ, TEST_JUNCTION=str(path), TEST_TARGET=str(SKILLS / name))
            subprocess.run(['powershell', '-NoProfile', '-Command',
                            'New-Item -ItemType Junction -Path $env:TEST_JUNCTION -Target $env:TEST_TARGET | Out-Null'],
                           env=env, check=True, capture_output=True)
            self.links.append(path)

    def load(self, root, skill, filename):
        path = root / skill / 'scripts' / filename
        spec = importlib.util.spec_from_file_location('root_test_' + filename[:-3], path)
        obj = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(obj)
        return obj

    def environment(self, **values):
        return patch.dict(os.environ, {'CODEX_HOME': str(self.codex), **values}, clear=True)

    def project(self):
        project = self.base / 'project'
        root = project / '.agents' / 'skills'
        root.mkdir(parents=True)
        self.junctions(root)
        config = project / 'novel-video.config.json'
        config.write_text(json.dumps({'schema_version': 1, 'project_root': '.',
                                      'skills_root': '.agents/skills', 'temp_root': 'temp',
                                      'cache_root': 'cache', 'tools': {}}), encoding='utf-8')
        return config, root

    def test_logical_junction_beats_other_codex_root(self):
        with self.environment(CODEX_HOME=str(self.base / 'wrong')):
            for skill, script in [('hit-drama-novel-adapter', 'unified_text.py'),
                                  ('drama-remake-adaptation-pipeline', 'unified_remake.py')]:
                obj = self.load(self.installed, skill, script)
                self.assertEqual(obj.skills_root(), self.installed)
            self.assertTrue(self.load(self.installed, NAMES[1], 'unified_text.py').helper().require_action)
            pipe = self.load(self.installed, NAMES[2], 'pipeline.py')
            self.assertEqual(pipe.PROMPT_ROOT, self.installed / NAMES[3])
            self.assertEqual(pipe.skill_root('localization'), self.installed / 'drama-asset-workflow/references/localization')

    def test_physical_source_uses_current_codex_root(self):
        with self.environment():
            text = self.load(self.physical, NAMES[1], 'unified_text.py')
            remake = self.load(self.physical, NAMES[2], 'unified_remake.py')
            self.assertEqual(text.skills_root(), self.installed)
            self.assertEqual(remake.skills_root(), self.installed)
            self.assertTrue(text.helper().require_action)
            self.assertTrue(remake.module('check_contract', remake.skills_root() / NAMES[3] / 'scripts/remake_contract.py').valid_ref)
            stale = self.physical / NAMES[3]
            stale.mkdir(exist_ok=True)
            pipe = self.load(self.physical, NAMES[2], 'pipeline.py')
            self.assertEqual(pipe.PROMPT_ROOT, self.installed / NAMES[3])
            self.assertNotEqual(pipe.skill_root(NAMES[3]), stale)

    def test_project_config_wins_over_codex(self):
        config, root = self.project()
        with self.environment(NOVEL_VIDEO_CONFIG=str(config), NOVEL_VIDEO_SKILLS_ROOT=str(root)):
            for skill, script in [(NAMES[1], 'unified_text.py'), (NAMES[2], 'unified_remake.py')]:
                self.assertEqual(self.load(self.physical, skill, script).skills_root(), root)
            pipe = self.load(self.physical, NAMES[2], 'pipeline.py')
            self.assertEqual(pipe.PROMPT_ROOT, root / NAMES[3])

    def test_real_junction_analysis_and_dual_parent_preflight(self):
        fixture = self.load(SKILLS, NAMES[2], '../tests/synthetic_preflight_fixture.py')
        with self.environment():
            for index, source in enumerate((self.installed, self.physical)):
                remake = self.load(source, NAMES[2], 'unified_remake.py')
                f = fixture.video_analysis_fixture(self.base / f'SYNTHETIC-video-{index}', 'script', paywall_ready=True)
                self.assertEqual(remake.validate_analysis_preflight(f['project'], f['adoption'], 'script')['status'], 'PASS')
                f = fixture.advance_analysis_to_script(f)
                self.assertEqual(remake.validate_preflight(f['project'], f['full_adoption'], 'prompt')['status'], 'PASS')

    def test_missing_prompt_dependency_does_not_use_other_root(self):
        root = self.base / 'incomplete' / 'skills'
        root.mkdir(parents=True)
        path = root / NAMES[0]
        env = dict(os.environ, TEST_JUNCTION=str(path), TEST_TARGET=str(SKILLS / NAMES[0]))
        subprocess.run(['powershell', '-NoProfile', '-Command',
                        'New-Item -ItemType Junction -Path $env:TEST_JUNCTION -Target $env:TEST_TARGET | Out-Null'],
                       env=env, check=True, capture_output=True)
        self.links.append(path)
        with self.environment(NOVEL_VIDEO_SKILLS_ROOT=str(root)):
            remake = self.load(self.installed, NAMES[2], 'unified_remake.py')
            with self.assertRaisesRegex(ValueError, 'DEPENDENCY_UNAVAILABLE'):
                remake.module('missing_contract', remake.skills_root() / NAMES[3] / 'scripts/remake_contract.py')

    def test_invalid_explicit_config_never_falls_back(self):
        config, _ = self.project()
        config.write_text('{}', encoding='utf-8')
        with self.environment(NOVEL_VIDEO_CONFIG=str(config)):
            with self.assertRaises(Exception):
                self.load(self.physical, NAMES[1], 'unified_text.py').skills_root()

    def test_conflicting_override_and_missing_root_are_blocked(self):
        config, root = self.project()
        with self.environment(NOVEL_VIDEO_CONFIG=str(config), NOVEL_VIDEO_SKILLS_ROOT=str(self.installed)):
            with self.assertRaisesRegex(ValueError, 'SKILLS_ROOT_CONFIG_MISMATCH'):
                self.load(self.physical, NAMES[2], 'unified_remake.py').skills_root()
            with self.assertRaisesRegex(ValueError, 'SKILLS_ROOT_CONFIG_MISMATCH'):
                self.load(self.physical, NAMES[2], 'pipeline.py')
        with self.environment(NOVEL_VIDEO_SKILLS_ROOT=str(self.base / 'missing')):
            with self.assertRaisesRegex(ValueError, 'SKILLS_ROOT_DEPENDENCY_UNAVAILABLE'):
                self.load(self.physical, NAMES[1], 'unified_text.py').helper()


if __name__ == '__main__':
    unittest.main()
