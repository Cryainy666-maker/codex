"""Offline synthetic checks; no actual production or media action."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import governance

HERE = Path(__file__).resolve().parent


class GovernanceTest(unittest.TestCase):
    def test_project_bound_reading_and_gate(self):
        with tempfile.TemporaryDirectory(prefix='governance-test-', dir=HERE) as tmp:
            root = Path(tmp).resolve()
            skills = root / '.agents' / 'skills'
            def ignore(directory, names):
                return {n for n in names if n == '__pycache__' or
                        (Path(directory).resolve() == HERE and n.startswith('governance-test-'))}
            shutil.copytree(HERE.parents[2], skills, ignore=ignore)
            self.write(root / 'novel-video.config.json', {'schema_version': 1, 'project_root': '.',
                       'skills_root': '.agents/skills', 'temp_root': 'work/temp', 'cache_root': 'work/cache'})
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
            env.pop('NOVEL_VIDEO_RULE_CATALOG', None)

            def run(script, *args, ok=True, cwd=root, override=None):
                p = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(HERE / script), *map(str, args)],
                                   cwd=cwd, env=override or env, capture_output=True, text=True, encoding='utf-8')
                self.assertEqual(0 if ok else 1, p.returncode, p.stdout + p.stderr)
                return json.loads(p.stdout)

            result = run('governance.py', 'init', '--project', root)
            catalog = Path(result['catalog'])
            self.assertEqual(str(root), json.loads(catalog.read_text(encoding='utf-8'))['scope_root'])
            self.assertEqual(result, run('governance.py', 'init', '--project', root))
            corpus = run('rule_reader.py', 'corpus-check', '--catalog', catalog)
            self.assertEqual('CORPUS_CURRENT', corpus['status'])
            self.assertEqual([], corpus['waivers_used'])
            self.assertEqual([], corpus['waivers_declared'])
            self.assertTrue(corpus['verified_references'])
            plan, receipt = root / 'plan.json', root / 'receipt.json'
            run('rule_reader.py', 'route-check')
            run('rule_reader.py', 'plan', '--stage', 'startup', '--report', plan)
            selected = json.loads(plan.read_text(encoding='utf-8'))['files']
            for row in selected:
                run('rule_reader.py', 'read', '--plan', plan, '--id', row['id'], '--receipt', receipt)
            run('rule_reader.py', 'check', '--plan', plan)
            override = dict(env, NOVEL_VIDEO_RULE_CATALOG=str(catalog))
            run('rule_reader.py', 'route-check', cwd=HERE, override=override)
            missing = dict(env, NOVEL_VIDEO_RULE_CATALOG=str(root / 'absent.json'))
            result = run('rule_reader.py', 'route-check', override=missing, ok=False)
            self.assertEqual('BLOCKED', result['status'])

            source = skills / governance.ENTRIES['SETUP_CORE'][0]
            source_input, output = root / 'input.txt', root / 'output.txt'
            source_input.write_text('input', encoding='utf-8')
            output.write_text('result', encoding='utf-8')
            contract, state, summary = root / 'contract.json', root / 'state.json', root / 'summary.json'
            self.write(contract, {'schema_version': 1, 'task_id': 'synthetic', 'scope': 'offline fixture',
                'authorized_actions': ['work', 'deliver'], 'paused_actions': [],
                'reading_plan': {'catalog': str(catalog), 'plan': str(plan)},
                'rules': [{'id': 'SETUP_CORE', 'path': str(source)}],
                'workflows': [{'id': 'W1', 'inputs': [str(source_input)], 'outputs': [str(output)]}],
                'requirements': [{'id': 'C1', 'source_rule': 'SETUP_CORE', 'source_quote': '正式码稳定，退役码不复用。',
                    'target': str(output), 'verification': 'inspect fixture', 'check_type': 'manual', 'workflows': ['W1']}]})
            no_plan = root / 'contract-no-plan.json'
            incomplete = json.loads(contract.read_text(encoding='utf-8'))
            del incomplete['reading_plan']
            self.write(no_plan, incomplete)
            import hashlib
            self.write(summary, {'schema_version': 1, 'applications': {'SETUP_CORE': 'Apply the fixture source.'},
                'read_receipt': {'path': str(receipt), 'sha256': hashlib.sha256(receipt.read_bytes()).hexdigest()}})
            absent = run('workflow_gate.py', 'prepare', '--contract', no_plan, '--state', root / 'missing-state.json',
                         '--summary', summary, override=missing, ok=False)
            self.assertIn('READING_CATALOG_MISSING', str(absent))
            common = ['--contract', contract, '--state', state]
            run('workflow_gate.py', 'init', *common)
            run('workflow_gate.py', 'prepare', *common, '--summary', summary)
            blocked = run('workflow_gate.py', 'check', *common, '--action', 'work', '--workflow', 'W1', ok=False)
            self.assertIn('CHECK_MISSING:W1:first', str(blocked))
            for phase in ('first', 'second', 'general'):
                evidence = root / (phase + '.json')
                row = {'phase': phase, 'workflow': None if phase == 'general' else 'W1',
                       'reviewer': 'synthetic tester', 'method': 'fixture inspection', 'attachments': [str(source)],
                       'items': [{'requirement': 'C1', 'status': 'PASS', 'observation': 'Fixture inspected.', 'evidence': str(source)}]}
                if phase == 'general':
                    row['workflow_coverage'] = ['W1']
                self.write(evidence, row)
                args = ['record', *common, '--phase', phase, '--evidence', evidence]
                if phase != 'general':
                    args += ['--workflow', 'W1']
                run('workflow_gate.py', *args)
                if phase == 'first':
                    run('workflow_gate.py', 'check', *common, '--action', 'work', '--workflow', 'W1')
            run('workflow_gate.py', 'check', *common, '--action', 'deliver')
            run('workflow_gate.py', 'issue', *common, '--issue-id', 'E1', '--description', 'fixture unresolved',
                '--workflow', 'W1', '--requirement', 'C1', '--target', output)
            blocked = run('workflow_gate.py', 'check', *common, '--action', 'deliver', ok=False)
            self.assertIn('OPEN', str(blocked))
            unknown = source.parent / 'unknown-extra.md'
            unknown.write_text('未登记引用', encoding='utf-8')
            source.write_text(source.read_text(encoding='utf-8') + '\n[未登记的包内引用](unknown-extra.md)\n', encoding='utf-8')
            blocked = run('rule_reader.py', 'corpus-check', '--catalog', catalog, ok=False)
            self.assertIn('REF_TARGET_NOT_REGISTERED', str(blocked))

    def test_linked_rule_paths_and_unowned_files_are_preserved(self):
        with tempfile.TemporaryDirectory(prefix='governance-test-', dir=HERE) as tmp:
            root = Path(tmp).resolve()
            def ignore(directory, names):
                return {n for n in names if n == '__pycache__' or
                        (Path(directory).resolve() == HERE and n.startswith('governance-test-'))}
            shutil.copytree(HERE.parents[2], root / '.agents' / 'skills', ignore=ignore)
            self.write(root / 'novel-video.config.json', {'schema_version': 1, 'project_root': '.',
                       'skills_root': '.agents/skills', 'temp_root': 'temp', 'cache_root': 'cache'})
            outside = root / 'outside'
            outside.mkdir()
            sentinel = outside / 'sentinel.txt'
            sentinel.write_text('unchanged', encoding='utf-8')
            if os.name == 'nt':
                for relative in ('.novel-video', '.novel-video/rules', '.novel-video/rules/当前规则清单.json',
                                 '.novel-video/rules/reference_registry.json'):
                    link = root / relative
                    link.parent.mkdir(parents=True, exist_ok=True)
                    proc = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(outside)],
                                          capture_output=True, encoding='utf-8', errors='replace')
                    self.assertEqual(0, proc.returncode, proc.stdout + proc.stderr)
                    try:
                        with self.assertRaises(ValueError):
                            governance.init(root)
                        self.assertEqual('unchanged', sentinel.read_text(encoding='utf-8'))
                    finally:
                        os.rmdir(link)
            rules = root / '.novel-video' / 'rules'
            rules.mkdir(parents=True, exist_ok=True)
            existing = rules / 'reference_registry.json'
            existing.write_text('user file', encoding='utf-8')
            with self.assertRaises(ValueError):
                governance.init(root)
            self.assertEqual('user file', existing.read_text(encoding='utf-8'))

    @staticmethod
    def write(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    unittest.main()
