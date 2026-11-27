"""Real CLI regressions for Unicode output and isolated damaged evidence.

All manuscripts, Word packages and review records here are synthetic fixtures;
these tests do not claim native Word, language, creative or media acceptance.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

import test_delivery_contract as fixture


class TargetedCliRegressionTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.DeliveryRegressionTests()
        self.f.setUp()
        self.f.word_pair()
        self.root = self.f.root
        self.skill = Path(fixture.base.SCRIPT).parents[1]

    def tearDown(self):
        self.f.tearDown()

    def files(self):
        return {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob('*') if p.is_file()}

    def cli(self, script, args, codec='utf-8'):
        env = dict(os.environ, PYTHONIOENCODING=codec, PYTHONUTF8='0',
                   PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-B', str(self.skill / 'scripts' / script),
                                 *map(str, args)], capture_output=True, env=env)
        self.assertEqual(result.stderr, b'', result.stderr.decode('utf-8', 'replace'))
        return result.returncode, json.loads(result.stdout.decode('utf-8'))

    def pair_args(self, spanish, report):
        return ['--root', str(self.root), '--script', 'work/script.json',
                '--cast', 'work/cast.json', '--spanish', spanish,
                '--bilingual', 'outputs/bi.docx', '--report', report]

    def test_valid_unicode_pair_has_consistent_stdout_report_and_exit(self):
        relative = 'outputs/producción_😱.docx'
        shutil.copy2(self.root / 'outputs/es.docx', self.root / relative)
        for codec in ('ascii', 'gbk'):
            with self.subTest(codec=codec):
                report = 'work/unicode-' + codec + '.json'
                before = self.files()
                code, output = self.cli('check_word_pair.py', self.pair_args(relative, report), codec)
                self.assertEqual(code, 0, output)
                self.assertEqual(output['status'], 'STRUCTURE_PASS')
                self.assertEqual(output['documents'][0]['path'], relative)
                self.assertEqual(output, json.loads((self.root / report).read_text(encoding='utf-8')))
                after = self.files()
                self.assertEqual(set(after) - set(before), {report})
                self.assertTrue(all(after[k] == v for k, v in before.items()))

    def test_missing_unicode_input_preserves_real_failure_and_saved_report(self):
        for codec in ('ascii', 'gbk'):
            with self.subTest(codec=codec):
                report = 'work/missing-' + codec + '.json'
                code, output = self.cli('check_word_pair.py',
                                        self.pair_args('outputs/缺失_😱.docx', report), codec)
                self.assertEqual(code, 1, output)
                self.assertEqual(output['status'], 'FAIL')
                self.assertEqual(output, json.loads((self.root / report).read_text(encoding='utf-8')))
                self.assertTrue(any('INPUT_ERROR:' in e for e in output['errors']))
                self.assertFalse(any('codec' in e for e in output['errors']))

    def test_unicode_existing_report_rejection_is_readonly(self):
        report = 'work/已有_😱.json'
        (self.root / report).write_text('Preserve this report.', encoding='utf-8')
        before = self.files()
        for codec in ('ascii', 'gbk'):
            with self.subTest(codec=codec):
                code, output = self.cli('check_word_pair.py',
                                        self.pair_args('outputs/es.docx', report), codec)
                self.assertEqual(code, 2, output)
                self.assertIn('REPORT_ALREADY_EXISTS:' + report, output['errors'][0])
                self.assertEqual(self.files(), before)

    def test_corrupt_review_artifact_does_not_hide_other_statuses(self):
        self.f.finalize()
        record = next(r for r in self.f.p['reviews']
                      if r['stage'] == 'analysis' and r['kind'] == 'independent_consensus')
        body = json.loads((self.root / record['path']).read_text(encoding='utf-8'))
        frozen = json.loads((self.root / body['snapshot_file']).read_text(encoding='utf-8'))
        targets = {'review': record['path'], 'snapshot': body['snapshot_file'],
                   'initial': frozen['initial_judgments'][0]['path'],
                   'discussion': body['discussion']['path']}
        for kind, relative in targets.items():
            for damaged in ([], None):
                with self.subTest(kind=kind, damaged=damaged):
                    path = self.root / relative
                    original = path.read_bytes()
                    try:
                        path.write_text(json.dumps(damaged), encoding='utf-8')
                        before = self.files()
                        code, status = self.cli('adaptation_workflow.py', ['status', self.f.path])
                        self.assertEqual(code, 0, status)  # Reading status is not a release.
                        self.assertEqual(len(status['checks']), len(fixture.w.STAGES))
                        self.assertEqual(len(status['reviews']), 10)
                        target = next(r for r in status['reviews'] if r['id'] == record['id'])
                        self.assertFalse(target['current'])
                        self.assertIn('REVIEW_FILE', {e['code'] for e in target['errors']})
                        unaffected = next(r for r in status['reviews'] if r['id'] == 'SYNTHETIC-draft-process_after')
                        self.assertTrue(unaffected['current'], unaffected)
                        code, checked = self.cli('adaptation_workflow.py',
                                                 ['check', self.f.path, '--stage', 'delivery'])
                        self.assertEqual(code, 1, checked)
                        self.assertEqual(checked['status'], 'FAIL')
                        code, batch = self.cli('adaptation_workflow.py',
                                               ['batch', self.f.path, '--stage', 'delivery'])
                        self.assertEqual(code, 1, batch)
                        self.assertEqual(batch['status'], 'FAIL')
                        self.assertEqual(self.files(), before)
                    finally:
                        path.write_bytes(original)
        self.assertEqual(fixture.w.check(self.f.p, self.f.path, 'delivery')['status'], 'RECORDS_CURRENT')

    def test_nonobject_review_registration_is_isolated_in_status(self):
        self.f.finalize()
        self.f.p['reviews'].append(None)
        self.f.f.save()
        before = self.files()
        code, status = self.cli('adaptation_workflow.py', ['status', self.f.path])
        self.assertEqual(code, 0, status)
        self.assertEqual(len(status['reviews']), 11)
        self.assertFalse(status['reviews'][-1]['current'])
        self.assertIn('REVIEW_FILE', {e['code'] for e in status['reviews'][-1]['errors']})
        self.assertEqual(self.files(), before)


if __name__ == '__main__':
    unittest.main()
