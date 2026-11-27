"""Portable bundle relocation and fail-closed checks; no draft or media touched."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def seal(root):
    path = root / 'manifest.json'
    manifest = json.loads(path.read_text(encoding='utf-8-sig'))
    manifest['files_sha256'] = {
        p.relative_to(root).as_posix(): digest(p) for p in root.rglob('*')
        if p.is_file() and p != path and '__pycache__' not in p.parts and p.suffix != '.pyc'
        and p.relative_to(root).parts[:3] != ('runtime', 'jy-batch-sound', 'state')
    }
    save(path, manifest)


class PortabilityTests(unittest.TestCase):
    def setUp(self):
        location = os.environ.get('PORTABLE_QA_ROOT')
        self.tmp = tempfile.TemporaryDirectory(dir=location)
        self.addCleanup(self.tmp.cleanup)
        self.bundle = Path(self.tmp.name) / '移动后的 文件夹' / 'jy-sound-workflow'
        shutil.copytree(BASE, self.bundle, ignore=shutil.ignore_patterns('_qa', '__pycache__', '*.pyc'))

    def doctor(self):
        return subprocess.run([sys.executable, '-X', 'utf8', '-B',
                               str(self.bundle / 'scripts/sound_workflow.py'), 'doctor'],
                              cwd=self.bundle, text=True, encoding='utf-8',
                              capture_output=True, timeout=30)

    def alter_config(self, edit):
        path = self.bundle / 'references/compatibility.json'
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        edit(data)
        save(path, data)
        seal(self.bundle)

    def assert_blocked(self, expected):
        result = self.doctor()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(expected, result.stdout + result.stderr)

    def test_relocated_folder_doctor_does_not_claim_runtime(self):
        result = self.doctor()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data['status'], 'PACKAGE_READY_RUNTIME_NOT_CHECKED')
        self.assertFalse(data['runtime_checked'])
        self.assertEqual({x['id'] for x in data['compatible_rules']}, {'R05', 'R09', 'R21', 'R44'})
        self.assertTrue(all(str(self.bundle) in x['path'] for x in data['compatible_rules']))

    def test_relative_escape_is_blocked_even_after_reseal(self):
        self.alter_config(lambda x: x['compiler_manifest'].update(path='../outside.json'))
        self.assert_blocked('BUNDLE_PATH_ESCAPE')

    def test_share_capabilities_match_doctor_and_keep_originals_protected(self):
        result=self.doctor()
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        doctor=json.loads(result.stdout)
        share=json.loads((self.bundle/'分享清单.json').read_text(encoding='utf-8-sig'))
        self.assertIs(share['roughcut_draft_write_enabled'], True)
        self.assertEqual(share['roughcut_draft_write_enabled'],doctor['roughcut_write_enabled'])
        self.assertEqual(share['required_write_scope'],'native_registered_copy_v1')
        self.assertEqual(share['required_write_scope'],doctor['required_write_scope'])
        self.assertIs(share['original_draft_write_enabled'],False)
        self.assertEqual(share['original_draft_write_enabled'],doctor['original_draft_write_enabled'])
        self.assertFalse(share['sfx_library_included'])

    def test_windows_absolute_path_is_blocked_even_after_reseal(self):
        self.alter_config(lambda x: x['catalog'].update(path='C:\\Windows\\win.ini'))
        self.assert_blocked('BUNDLE_PATH_ESCAPE')

    def test_missing_reference_hash_is_blocked(self):
        self.alter_config(lambda x: x['catalog'].pop('sha256'))
        self.assert_blocked('BUNDLE_SHA_INVALID')

    def test_changed_rule_is_blocked(self):
        p = self.bundle / 'rules/R44_声音流程遗漏检查.md'
        p.write_text(p.read_text(encoding='utf-8') + '\nchange', encoding='utf-8')
        seal(self.bundle)
        self.assert_blocked('BUNDLE_REFERENCE_CHANGED')

    def test_changed_catalog_is_blocked(self):
        p = self.bundle / 'rules/catalog.json'
        p.write_text(p.read_text(encoding='utf-8') + ' ', encoding='utf-8')
        seal(self.bundle)
        self.assert_blocked('BUNDLE_REFERENCE_CHANGED')

    def test_changed_compiler_code_is_blocked(self):
        p = self.bundle / 'runtime/jy-batch-sound/v1/jybatch/codec.py'
        p.write_text(p.read_text(encoding='utf-8') + '\n# altered\n', encoding='utf-8')
        seal(self.bundle)
        self.assert_blocked('COMPILER_FILE_CHANGED')

    def test_catalog_escape_is_blocked_even_with_renewed_catalog_hash(self):
        path = self.bundle / 'rules/catalog.json'
        catalog = json.loads(path.read_text(encoding='utf-8-sig'))
        catalog['entries'][0]['path'] = '../outside.md'
        save(path, catalog)
        self.alter_config(lambda x: x['catalog'].update(sha256=digest(path)))
        self.assert_blocked('BUNDLE_PATH_ESCAPE')


if __name__ == '__main__':
    unittest.main(verbosity=2)
