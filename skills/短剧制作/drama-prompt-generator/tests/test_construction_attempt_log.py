"""Execute the shipped recipe against the real CLI, preserving refusal bytes."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import test_first_draft_cli as cli


class ConstructionAttemptLogTests(unittest.TestCase):
    setUp = cli.FirstDraftCliTests.setUp
    save_plan = cli.FirstDraftCliTests.save_plan
    containers = cli.FirstDraftCliTests.containers

    def execute(self, directory='attempt_001', *, context=False):
        text = (Path(__file__).resolve().parents[1] / 'assets/write-plan.md').read_text('utf-8')
        code = next(b.split('```', 1)[0] for b in text.split('```python\n')[1:]
                    if b.startswith('# compose-attempt: preserve actual CLI return\n'))
        scope = {'attempt_directory': self.root / directory,
                 'project_path': self.root / 'project.json',
                 'plan_path': None if context else self.root / 'plan.json',
                 'candidate_path': self.root / 'candidate.json'}
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            exec(compile(code, 'assets/write-plan.md:attempt', 'exec'), scope)
        return self.root / directory

    def assert_log(self, directory, exit_code, report):
        receipt = json.loads((directory / 'attempt.json').read_text('utf-8'))
        self.assertEqual(receipt['exit_code'], exit_code)
        self.assertEqual(receipt['native_report_exists'], report)
        self.assertFalse(receipt['quality_verified_by_tool'])
        for stream in ('stdout', 'stderr'):
            self.assertEqual(hashlib.sha256((directory / (stream + '.txt')).read_bytes()).hexdigest(),
                             receipt[stream + '_sha256'])
        return receipt

    def test_real_cli_refusal_keeps_bytes_without_inventing_report_or_candidate(self):
        self.plan['scenes'][0]['events'][0]['shots'][0]['picture'] = 'Image1004看向Image1999。'
        self.save_plan(); before = self.containers()
        with self.assertRaisesRegex(RuntimeError, '构造未成功'):
            self.execute()
        directory = self.root / 'attempt_001'
        self.assert_log(directory, 1, False)
        returned = json.loads((directory / 'stdout.txt').read_bytes())
        self.assertEqual(returned['status'], 'BLOCKED')
        self.assertIn('DRAFT_UNBOUND_CODE:Image1999', str(returned))
        self.assertFalse((directory / 'report.json').exists())
        self.assertFalse((self.root / 'candidate.json').exists())
        self.assertEqual(self.containers(), before)

    def test_real_success_and_context_are_records_not_quality_passes(self):
        before = self.containers()
        context = self.execute('context_001', context=True)
        self.assert_log(context, 0, True)
        directory = self.execute()
        self.assert_log(directory, 0, True)
        returned = json.loads((directory / 'stdout.txt').read_bytes())
        self.assertFalse(returned['quality_verified_by_tool'])
        self.assertTrue((self.root / 'candidate.json').is_file())
        self.assertEqual(self.containers(), before)

    def test_existing_attempt_is_never_overwritten_or_executed_again(self):
        directory = self.execute('context_001', context=True)
        before = {p.relative_to(directory).as_posix(): p.read_bytes() for p in directory.rglob('*') if p.is_file()}
        with patch('subprocess.run') as run:
            with self.assertRaises(FileExistsError):
                self.execute('context_001', context=True)
            run.assert_not_called()
        self.assertEqual({p.relative_to(directory).as_posix(): p.read_bytes() for p in directory.rglob('*') if p.is_file()}, before)


if __name__ == '__main__':
    unittest.main()
