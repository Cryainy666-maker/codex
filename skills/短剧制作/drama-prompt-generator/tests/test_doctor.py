import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / 'scripts'
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location('doctor', SCRIPTS / 'doctor.py')
doctor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(doctor)


class DoctorTest(unittest.TestCase):
    def test_version_parsing(self):
        self.assertEqual(doctor.version_tuple('3.12.15'), (3, 12, 15))
        self.assertEqual(doctor.version_tuple('3.9'), (3, 9, 0))
        self.assertEqual(doctor.version_tuple('3.9.0rc1'), (3, 9, 0))
        self.assertEqual(doctor.version_tuple('4'), (4, 0, 0))

    def test_status_threshold(self):
        self.assertEqual(doctor.status_for((3, 9, 0)), 'READY')
        self.assertEqual(doctor.status_for((3, 12, 15)), 'READY')
        self.assertEqual(doctor.status_for((4, 0, 0)), 'READY')
        self.assertEqual(doctor.status_for((3, 8, 18)), 'UNSUPPORTED')
        self.assertEqual(doctor.status_for((2, 7, 18)), 'UNSUPPORTED')

    def test_discover_contains_current_interpreter(self):
        found = doctor.discover()
        self.assertTrue(found)
        self.assertIn(os.path.normcase(os.path.abspath(sys.executable)),
                      [os.path.normcase(os.path.abspath(x)) for x in found])

    def test_cli_reports_ready_under_test_interpreter(self):
        out = subprocess.run([sys.executable, '-B', str(SCRIPTS / 'doctor.py')],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        report = json.loads(out.stdout)
        self.assertEqual(report['status'], 'READY')
        self.assertEqual(report['minimum'], '3.9')
        self.assertIn('version', report)
        self.assertTrue(report['candidates'])

    def test_doctor_does_not_write_pycache(self):
        before = set(p for p in (SCRIPTS / '__pycache__').glob('*')) if (SCRIPTS / '__pycache__').is_dir() else set()
        subprocess.run([sys.executable, '-B', str(SCRIPTS / 'doctor.py')],
                       capture_output=True, text=True)
        after = set(p for p in (SCRIPTS / '__pycache__').glob('*')) if (SCRIPTS / '__pycache__').is_dir() else set()
        self.assertEqual(before, after)


class LauncherUnicodeTest(unittest.TestCase):
    def launchers(self):
        if os.name == 'nt':
            return [('cmd', ['cmd.exe', '/d', '/c', str(SCRIPTS/'run.cmd')]),
                    ('powershell', ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass',
                                    '-File', str(SCRIPTS/'run.ps1')])]
        bash = shutil.which('bash')
        if not bash:
            self.skipTest('No bash available for supported POSIX launcher')
        return [('bash', [bash, str(SCRIPTS/'run.sh')])]

    def environment(self):
        environment = os.environ.copy()
        environment.pop('PYTHONIOENCODING', None)
        environment.update(PYTHONUTF8='0', PYTHONCOERCECLOCALE='0')
        return environment

    def test_supported_launcher_unicode_context_matches_report_without_cache(self):
        from test_workflow import Fixture, w
        before = {p: p.read_bytes() for p in (SCRIPTS/'__pycache__').glob('*') if p.is_file()}
        with tempfile.TemporaryDirectory(prefix='prompt launcher Íñigo 中文 ') as folder:
            fixture = Fixture(Path(folder)/'task with spaces')
            fixture.b['segments'] = []
            fixture.p['config']['setting'] = 'Íñigo, señor Žižek；中文🙂'
            w.save_task(fixture.pp, fixture.p, fixture.pp.parent/'resources.json', fixture.r,
                        fixture.pp.parent/'batch.json', fixture.b)
            for label, command in self.launchers():
                with self.subTest(launcher=label):
                    report = Path(folder)/(label+' 真实回执.json')
                    run = subprocess.run(command+['prompt_workflow.py', 'compose-context', '--project',
                        str(fixture.pp), '--report', str(report)], capture_output=True,
                        env=self.environment(), timeout=45)
                    self.assertEqual(run.returncode, 0, (run.stdout, run.stderr))
                    stdout = json.loads(run.stdout.decode('utf-8'))
                    self.assertEqual(stdout, json.loads(report.read_text(encoding='utf-8')))
                    self.assertIn('Íñigo, señor Žižek；中文🙂', json.dumps(stdout, ensure_ascii=False))
        after = {p: p.read_bytes() for p in (SCRIPTS/'__pycache__').glob('*') if p.is_file()}
        self.assertEqual(before, after)

    def test_supported_launcher_doctor_and_real_error_exit(self):
        with tempfile.TemporaryDirectory(prefix='prompt launcher error ') as folder:
            for label, command in self.launchers():
                with self.subTest(launcher=label):
                    ready = subprocess.run(command+['doctor'], capture_output=True,
                                           env=self.environment(), timeout=45)
                    self.assertEqual(ready.returncode, 0, ready.stderr)
                    self.assertEqual(json.loads(ready.stdout.decode('utf-8'))['status'], 'READY')
                    missing = Path(folder)/'Íñigo 不存在.json'
                    report = Path(folder)/(label+' no false report.json')
                    failed = subprocess.run(command+['prompt_workflow.py', 'compose-context', '--project',
                        str(missing), '--report', str(report)], capture_output=True,
                        env=self.environment(), timeout=45)
                    self.assertEqual(failed.returncode, 1, (failed.stdout, failed.stderr))
                    result = json.loads(failed.stdout.decode('utf-8'))
                    self.assertEqual(result['status'], 'BLOCKED')
                    self.assertIn('Íñigo 不存在.json', result['errors'][0]['message'])
                    self.assertFalse(report.exists())


if __name__ == '__main__':
    unittest.main()
