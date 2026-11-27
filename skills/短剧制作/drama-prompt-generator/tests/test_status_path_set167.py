"""Synthetic status/verify/resume agreement; no content or media acceptance."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from test_workflow167 import fixed_fixture, w


class StatusPathSet167(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='SYNTHETIC-status-path-')
        self.root = Path(self.tmp.name)
        self.f = fixed_fixture(self.root / 'fixture')
        self.out = self.root / 'outputs' / 'delivery'
        self.state = self.root / 'state.json'
        self.assertEqual(w.build(self.f.pp, self.out)['status'], 'DRAFT_EXPORT_WRITTEN')
        real = w.check
        # Isolate recorded artifact validity; this is not a real delivery approval.
        with mock.patch.object(w, 'check', side_effect=lambda p, stage='draft', *a, **k:
                               {'errors': []} if stage == 'delivery' else real(p, stage, *a, **k)):
            self.assertEqual(w.record_delivery(self.f.pp, self.state, self.out)['status'],
                             'TEXT_DELIVERY_RECORDED_NOT_MEDIA')

    def tearDown(self):
        self.tmp.cleanup()

    def status(self):
        return w.batch_status(self.f.pp, self.state)

    def test_expected_parents_are_current_and_resume_reuses(self):
        status = self.status()
        self.assertEqual(status['package_status'], 'current')
        self.assertEqual({r['status'] for r in status['segments']}, {'current'})
        self.assertEqual(w.verify_export(self.f.pp, self.out)['errors'], [])
        self.assertEqual(w.resume_build(self.f.pp, self.out)['status'], 'DRAFT_EXPORT_REUSED')

    def test_added_file_stales_package_without_invalidating_unchanged_segments(self):
        self.check_extra('extra.txt', False, 'EXPORT_PATH_SET_EXTRA_FILE')

    def test_added_empty_directory_stales_package_without_false_verify_pass(self):
        self.check_extra('empty-extra', True, 'EXPORT_PATH_SET_EXTRA_DIRECTORY')

    def check_extra(self, name, directory, code):
        before = self.state.read_bytes()
        path = self.out / name
        path.mkdir() if directory else path.write_text('SYNTHETIC unexpected', encoding='utf-8')
        status = self.status()
        self.assertEqual(status['package_status'], 'stale', status)
        self.assertEqual({r['status'] for r in status['segments']}, {'current'})
        package_row = next(r for r in status['shared_outputs'] if r['scope'] == 'package')
        self.assertIn(code + ':' + name, package_row['issues'])
        self.assertIn(code, {r['code'] for r in w.verify_export(self.f.pp, self.out)['errors']})
        with self.assertRaisesRegex(ValueError, 'BUILD_STAGE_UNTRACKED_FILE'):
            w.resume_build(self.f.pp, self.out)
        self.assertEqual(self.state.read_bytes(), before)
        path.rmdir() if directory else path.unlink()
        self.assertEqual(self.status()['package_status'], 'current')


if __name__ == '__main__':
    unittest.main()
