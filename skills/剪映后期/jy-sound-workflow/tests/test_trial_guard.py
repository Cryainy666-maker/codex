"""Original drafts stay blocked; only verified copy scopes reach the compiler."""
from contextlib import redirect_stdout
import io
import importlib
import os
import shutil
import tempfile
from contextlib import nullcontext
import json
from pathlib import Path
import runpy
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

BASE = Path(__file__).resolve().parents[1]
API = runpy.run_path(str(BASE / 'scripts/sound_workflow.py'), run_name='trial_guard_test')
MAIN = API['main']
G = MAIN.__globals__


def cli(script, *args):
    return subprocess.run([sys.executable, '-X', 'utf8', '-B', str(script), *args],
                          text=True, encoding='utf-8', capture_output=True, timeout=30)


class TrialGuardTests(unittest.TestCase):
    def test_wrapper_entry_functions_block_before_environment(self):
        with patch.dict(G, {'environment': Mock(side_effect=G['WorkflowError']('UNVERIFIED_ENVIRONMENT'))}):
            for function, args in [('prepare', ('x', 'x', 'x', 'x')), ('commit', ('x', 'x'))]:
                with self.subTest(function=function), self.assertRaisesRegex(G['WorkflowError'], 'UNVERIFIED_ENVIRONMENT'):
                    G[function](*args)

    def test_wrapper_cli_prepare_and_commit_block_even_with_fake_runtime(self):
        script = BASE / 'scripts/sound_workflow.py'
        args = [('prepare', '--plan', 'x', '--runtime', 'fake-approved.json', '--run', 'x', '--context', 'x'),
                ('commit', '--run', 'x', '--review', 'fake-approved.json')]
        for row in args:
            with self.subTest(command=row[0]):
                result = cli(script, *row)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('BLOCKED', result.stdout)

    def test_compiler_cli_also_blocks(self):
        script = BASE / 'runtime/jy-batch-sound/v1/jy_batch.py'
        for command in ('prepare', 'commit'):
            result = cli(script, command, '--plan', 'x', '--runtime', 'fake-approved.json', '--run', 'x')
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('BLOCKED', result.stdout)

    def test_compiler_entry_functions_also_block(self):
        sys.path.insert(0, str(BASE / 'runtime/jy-batch-sound/v1'))
        try:
            from jybatch import engine
            from jybatch import storage
            with tempfile.TemporaryDirectory(dir=os.environ.get('PORTABLE_QA_ROOT')) as temp:
                root = Path(temp) / 'synthetic_original'
                root.mkdir()
                original = root / 'untouched.bin'
                original.write_bytes(b'original')
                plan = Path(temp) / 'plan.json'
                runtime = Path(temp) / 'runtime.json'
                storage.save(plan, {'schema_version': 1, 'mode': 'trial',
                                   'project': {'id': 'p', 'name': 'synthetic', 'draft_root': str(root)}})
                storage.save(runtime, {'native_compatibility_verified': True, 'draft_write_enabled': True})
                for function in (engine.prepare, engine.commit_prepared):
                    with self.assertRaisesRegex(Exception, 'NATIVE_COPY_SCOPE_REQUIRED'):
                        function(plan, runtime, Path(temp) / 'new-run')
                self.assertEqual(original.read_bytes(), b'original')
                self.assertFalse((Path(temp) / 'new-run').exists())
        finally:
            sys.path.pop(0)

    def test_roughcut_transaction_commit_blocks(self):
        result = cli(BASE / '01_运行技能/jy-reference-roughcut-subtitles/scripts/transaction.py',
                     'commit', '--work', 'x')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('BLOCKED', result.stderr)

    def test_doctor_with_runtime_never_claims_native_compatibility(self):
        env = {'manifest': {'version': 'test'}, 'core': {'version': 'test'}, 'sources': []}
        output = io.StringIO()
        with patch.dict(G, {'environment': Mock(return_value=env)}), redirect_stdout(output):
            self.assertEqual(MAIN(['doctor', '--runtime', 'fake-approved.json']), 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result['status'], 'PORTABLE_RUNTIME_CHECKED_NATIVE_COMPATIBILITY_UNVERIFIED')
        self.assertFalse(result['native_compatibility_verified'])
        self.assertFalse(result['draft_write_enabled'])

    def test_recover_still_reaches_conditioned_rollback(self):
        rollback = Mock(return_value={'status': 'ROLLED_BACK'})
        storage = type('Storage', (), {'rollback': rollback})
        frozen = Mock(return_value=({'storage': storage}, Path('trial-run'), None, None, None))
        output = io.StringIO()
        with patch.dict(G, {'frozen': frozen}), redirect_stdout(output):
            self.assertEqual(MAIN(['recover', '--run', 'trial-run']), 0)
        frozen.assert_called_once_with('trial-run', 'recover', current_rules=False)
        rollback.assert_called_once_with(Path('trial-run') / 'transaction')
        self.assertEqual(json.loads(output.getvalue())['status'], 'ROLLED_BACK')


    def test_staged_transaction_is_blocked_and_actual_recover_restores_synthetic_target(self):
        location = os.environ.get('PORTABLE_QA_ROOT')
        with tempfile.TemporaryDirectory(dir=location) as temp:
            temp = Path(temp)
            bundle = temp / 'relocated' / 'jy-sound-workflow'
            shutil.copytree(BASE, bundle, ignore=shutil.ignore_patterns('_qa', '__pycache__', '*.pyc'))
            prior = {k: v for k, v in sys.modules.items() if k == 'jybatch' or k.startswith('jybatch.')}
            for name in prior:
                del sys.modules[name]
            sys.path.insert(0, str(bundle / 'runtime/jy-batch-sound/v1'))
            try:
                storage = importlib.import_module('jybatch.storage')
                api = runpy.run_path(str(bundle / 'scripts/sound_workflow.py'), run_name='synthetic_transaction')
                main = api['main']
                target_root = temp / 'synthetic_draft'
                target_root.mkdir()
                target = target_root / 'target.json'
                target.write_text('original', encoding='utf-8')
                candidate = temp / 'candidate.json'
                candidate.write_text('changed', encoding='utf-8')
                run = temp / 'run'
                run.mkdir()
                binding = 'synthetic-binding'
                storage.stage(target_root, {'target.json': candidate}, run / 'transaction', binding=binding)
                context = temp / 'context.json'
                storage.save(context, {'authorized_actions': ['recover']})
                storage.save(run / 'prepared.json', {})
                storage.save(run / 'workflow_state.json', {
                    'kind': 'fixed_sound_workflow_run', 'schema_version': 1,
                    'binding': binding, 'root': str(target_root.resolve()),
                    'context': {'path': str(context.resolve()), 'sha256': storage.digest(context)},
                })
                result = io.StringIO()
                with redirect_stdout(result):
                    self.assertEqual(main(['commit', '--run', str(run), '--review', 'fake-approved.json']), 1)
                self.assertIn('BLOCKED', result.getvalue())
                self.assertEqual(target.read_text(encoding='utf-8'), 'original')
                self.assertEqual(storage.load(run / 'transaction/transaction.json')['status'], 'STAGED')
                # Test-only creation of a previously committed synthetic transaction; never real media.
                with patch.object(storage, 'writer_lock', side_effect=lambda root: nullcontext()):
                    storage.commit(run / 'transaction', binding=binding)
                    self.assertEqual(target.read_text(encoding='utf-8'), 'changed')
                    result = io.StringIO()
                    with redirect_stdout(result):
                        self.assertEqual(main(['recover', '--run', str(run)]), 0, result.getvalue())
                saved = storage.load(run / 'transaction/transaction.json')
                self.assertEqual(saved['status'], 'ROLLED_BACK')
                self.assertTrue(saved['full_baseline_restored'])
                self.assertEqual(target.read_text(encoding='utf-8'), 'original')
            finally:
                sys.path.pop(0)
                for name in [k for k in sys.modules if k == 'jybatch' or k.startswith('jybatch.')]:
                    del sys.modules[name]
                sys.modules.update(prior)


if __name__ == '__main__':
    unittest.main(verbosity=2)
