"""Exercise the real PowerShell runner with one synthetic test, not the full suite."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class TestRunnerContext(unittest.TestCase):
    def run_case(self, fail):
        shell = shutil.which('pwsh') or shutil.which('powershell')
        if os.name != 'nt' or not shell:
            self.skipTest('Windows PowerShell runner')
        skills = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory(prefix='prompt-runner-context-') as folder:
            project = Path(folder) / 'project'
            setup = project / '.agents/skills/novel-video-workflow-setup'
            (setup / 'scripts').mkdir(parents=True)
            for name in ('skills_root.py', 'workflow.py', 'workflow_intake.py'):
                shutil.copyfile(skills / 'novel-video-workflow-setup/scripts' / name, setup / 'scripts' / name)
            (setup / 'SKILL.md').write_text('SYNTHETIC setup marker', encoding='utf-8')
            config = project / 'novel-video.config.json'
            config.write_text(json.dumps({'schema_version': 1, 'project_root': '.', 'skills_root': '.agents/skills',
                'temp_root': 'nested-temp', 'cache_root': 'cache', 'tools': {'python': sys.executable}}), encoding='utf-8')
            nested_temp = project / 'nested-temp'
            nested_temp.mkdir()
            prompt = project / 'runner-source/drama-prompt-generator'
            (prompt / 'scripts').mkdir(parents=True)
            (prompt / 'tests').mkdir()
            runner = prompt / 'scripts/run-tests.ps1'
            shutil.copyfile(skills / 'drama-prompt-generator/scripts/run-tests.ps1', runner)
            (prompt / 'tests/test_context.py').write_text('''import importlib.util, os, unittest
from pathlib import Path
class Context(unittest.TestCase):
    def test_context(self):
        root = Path(os.environ['NOVEL_VIDEO_SKILLS_ROOT'])
        config = Path(os.environ['NOVEL_VIDEO_CONFIG'])
        self.assertEqual(root, config.parent / '.agents/skills')
        self.assertEqual(os.environ['R3_SKILLS_ROOT'], str(root))
        spec = importlib.util.spec_from_file_location('runner_resolver', root / 'novel-video-workflow-setup/scripts/skills_root.py')
        resolver = importlib.util.module_from_spec(spec); spec.loader.exec_module(resolver)
        self.assertEqual(resolver.skills_root(__file__).resolve(), root.resolve())
        if os.environ['SYNTHETIC_RUNNER_FAIL'] == '1': self.fail('SYNTHETIC expected failure')
''', encoding='utf-8')
            restored = project / 'restored.json'
            quote = lambda value: "'" + str(value).replace("'", "''") + "'"
            command = """$before=@{}; $names=@('NOVEL_VIDEO_CONFIG','NOVEL_VIDEO_SKILLS_ROOT','R3_SKILLS_ROOT','NOVEL_VIDEO_FFMPEG','NOVEL_VIDEO_FFPROBE'); foreach($n in $names){$before[$n]=[Environment]::GetEnvironmentVariable($n)}
$location=(Get-Location).Path
& __RUNNER__ -ProjectRoot __PROJECT__
$code=$LASTEXITCODE
$changed=@(); foreach($n in $names){if($before[$n] -ne [Environment]::GetEnvironmentVariable($n)){$changed+=$n}}
[IO.File]::WriteAllText(__RESTORED__,(@{changed_environment=$changed;same_location=((Get-Location).Path -eq $location);code=$code} | ConvertTo-Json))
exit $code
""".replace('__RUNNER__', quote(runner)).replace('__PROJECT__', quote(project)).replace('__RESTORED__', quote(restored))
            env = dict(os.environ, NOVEL_VIDEO_CONFIG=str(config), NOVEL_VIDEO_SKILLS_ROOT=str(project / '.agents/skills'),
                       R3_SKILLS_ROOT='stale-root', TEMP=str(nested_temp), TMP=str(nested_temp),
                       SYNTHETIC_RUNNER_FAIL=str(int(fail)))
            completed = subprocess.run([shell, '-NoProfile', '-NonInteractive', '-Command', command],
                cwd=project, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
            self.assertEqual(completed.returncode, int(fail), completed.stdout + completed.stderr)
            self.assertEqual(json.loads(restored.read_text(encoding='utf-8-sig')),
                {'changed_environment': [], 'same_location': True, 'code': int(fail)})
            self.assertFalse(list(nested_temp.glob('drama-prompt-generator-tests-*')))

    def test_inherited_project_inside_temp_uses_consistent_test_context(self):
        self.run_case(False)

    def test_failed_test_restores_host_context(self):
        self.run_case(True)
