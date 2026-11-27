"""SYNTHETIC record controls; no media or human-approval claims."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_workflow import Fixture, w


class Runtime102Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.f = Fixture(self.root / 'fixture')
        self.out = self.root / 'out'
        self.state = self.root / 'state.json'

    def ready(self):
        self.f.reviews()
        w.build(self.f.pp, self.out)

    def test_header_reports_exact_field_without_label_folding(self):
        record = {'reviewer': 'Codex root'}
        report = {'protocol': 'prompt-continuity-review/1', 'scope': 'prompt_text_only',
                  'status': 'pass', 'reviewer': 'codex root', 'subject_sha256': 'a' * 64}
        errors = w.continuity_header_errors(report, record, 'a' * 64)
        self.assertEqual([row[1] for row in errors], ['header.reviewer'])
        self.assertIn('Codex root', errors[0][2])
        self.assertIn('codex root', errors[0][2])
        report['reviewer'] = 'Codex root'
        self.assertEqual(w.continuity_header_errors(report, record, 'a' * 64), [])
        for field in ('protocol', 'scope', 'status', 'subject_sha256'):
            broken = dict(report, **{field: 'wrong'})
            self.assertEqual(w.continuity_header_errors(broken, record, 'a' * 64)[0][1], 'header.' + field)

    def test_stale_delivery_route_stops_before_heavy_check_and_verify(self):
        self.f.b['readings']['batch']['sha256'] = '0' * 64
        w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        with patch.object(w, 'check') as check, patch.object(w, 'verify_export') as verify:
            result = w.record_delivery(self.f.pp, self.state, self.out)
        self.assertEqual(result['status'], 'BLOCKED')
        self.assertIn('batch', [row['where'] for row in result['errors']])
        check.assert_not_called(); verify.assert_not_called()
        self.assertFalse(self.state.exists())
        self.assertEqual(result['reports']['verify']['status'], 'NOT_RUN')
        ref = result['reports']['preflight']
        report = w.load(w.resolve(ref, self.f.pp.parent))
        self.assertEqual(report['errors'], result['errors'])

    def test_failed_delivery_preserves_actual_result_without_verify(self):
        failure = {'status': 'BLOCKED', 'errors': [{'code': 'SYNTHETIC_EXPECTED_FAILURE'}]}
        with patch.object(w, 'record_preflight', return_value={'status': 'RECORD_PREFLIGHT_CURRENT', 'errors': [], 'checked_inputs': []}), \
             patch.object(w, 'check', return_value=failure) as check, patch.object(w, 'verify_export') as verify:
            result = w.record_delivery(self.f.pp, self.state, self.out)
        check.assert_called_once_with(self.f.pp, 'delivery'); verify.assert_not_called()
        self.assertEqual(w.load(w.resolve(result['reports']['delivery'], self.f.pp.parent)), failure)
        self.assertFalse(self.state.exists())

    def test_success_runs_each_native_check_once_and_retains_real_reports(self):
        self.ready()
        with patch.object(w, 'check', wraps=w.check) as check, patch.object(w, 'verify_export', wraps=w.verify_export) as verify:
            result = w.record_delivery(self.f.pp, self.state, self.out)
        self.assertEqual(result['status'], 'TEXT_DELIVERY_RECORDED_NOT_MEDIA', result)
        self.assertEqual(sum(call.args[1:2] == ('delivery',) for call in check.call_args_list), 1)
        verify.assert_called_once_with(self.f.pp, self.out)
        for name in ('delivery', 'verify'):
            ref = result['reports'][name]
            path = w.resolve(ref, self.f.pp.parent)
            self.assertEqual(w.digest(path), ref['sha256'])
            self.assertEqual(w.load(path)['errors'], [])
            self.assertFalse(path.is_relative_to(self.out))
        self.assertEqual(w.load(self.state)['execution_identity'], result['execution'])
        self.assertEqual(w.load(self.state)['native_reports'], result['reports'])

    def test_report_collision_or_export_location_fails_before_state_mutation(self):
        report = self.root / 'report.json'
        report.write_text('preserve', encoding='utf-8')
        for target in (report, self.out / 'report.json', self.state, self.f.pp):
            with self.subTest(target=target), patch.object(w, 'check') as check, patch.object(w, 'verify_export') as verify:
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    code = w.main(['record', '--project', str(self.f.pp), '--state', str(self.state),
                                   '--out', str(self.out), '--report', str(target)])
                self.assertEqual(code, 1)
                check.assert_not_called(); verify.assert_not_called()
                self.assertFalse(self.state.exists())
        self.assertEqual(report.read_text('utf-8'), 'preserve')

    def test_input_or_output_changed_during_record_cannot_write_state(self):
        self.ready()
        original = w.shared_export_plan
        for kind in ('input', 'output', 'state'):
            with self.subTest(kind=kind):
                target = self.f.script if kind == 'input' else self.state if kind == 'state' else next(self.out.glob('*.html'))
                before = target.read_bytes() if target.exists() else None
                def changed(*args, **kwargs):
                    result = original(*args, **kwargs)
                    target.write_bytes(before + b' ' if before is not None else b'{"manual":true}')
                    return result
                try:
                    with patch.object(w, 'shared_export_plan', side_effect=changed):
                        result = w.record_delivery(self.f.pp, self.state, self.out)
                    self.assertEqual(result['status'], 'BLOCKED', result)
                    self.assertEqual(result['errors'][0]['code'], 'RECORD_INPUT_OUTPUT_OR_PACKAGE_CHANGED')
                    if kind == 'state': self.assertEqual(self.state.read_bytes(), b'{"manual":true}')
                    else: self.assertFalse(self.state.exists())
                finally:
                    if before is None: target.unlink()
                    else: target.write_bytes(before)

    def test_execution_change_before_commit_blocks_record(self):
        self.ready()
        observe = w.execution_identity
        calls = []
        def changed(verify_members=False):
            result = observe(verify_members)
            if verify_members:
                calls.append(True)
                if len(calls) > 1: result['manifest_sha256'] = '0' * 64
            return result
        with patch.object(w, 'execution_identity', side_effect=changed):
            result = w.record_delivery(self.f.pp, self.state, self.out)
        self.assertEqual(result['errors'][0]['code'], 'RECORD_INPUT_OUTPUT_OR_PACKAGE_CHANGED')
        self.assertFalse(self.state.exists())

    def test_post_verify_tampering_is_not_accepted_as_a_new_baseline(self):
        self.ready()
        native = w.verify_export
        def changed(*args, **kwargs):
            result = native(*args, **kwargs)
            self.assertEqual(result['errors'], [])
            target = next(self.out.glob('*.html'))
            target.write_bytes(target.read_bytes() + b'<!-- changed after native verify -->')
            return result
        with patch.object(w, 'verify_export', side_effect=changed) as verify:
            result = w.record_delivery(self.f.pp, self.state, self.out)
        verify.assert_called_once()
        self.assertEqual(result['status'], 'BLOCKED')
        self.assertEqual(result['errors'][0]['code'], 'RECORD_INPUT_OUTPUT_OR_PACKAGE_CHANGED')
        self.assertEqual(w.load(w.resolve(result['reports']['verify'], self.f.pp.parent))['errors'], [])
        self.assertFalse(self.state.exists())

    def test_complete_manifest_rejects_same_size_member_tampering(self):
        package = self.root / 'package'
        (package / 'scripts').mkdir(parents=True)
        member = package / 'scripts' / 'sample.py'
        member.write_bytes(b'declared')
        rows = [{'path': 'scripts/sample.py', 'bytes': 8, 'sha256': w.digest(member)}]
        w.write(package / 'bundle-manifest.json', {'candidate_revision': 102,
            'files': rows, 'tree_sha256': w.object_hash(rows)})
        with patch.object(w, 'PACKAGE', package):
            self.assertEqual(w.execution_identity(True)['invalid_members'], [])
            member.write_bytes(b'tampered')
            self.assertEqual(w.execution_identity(True)['invalid_members'], ['scripts/sample.py'])

    def test_manifest_integrity_and_execution_changes_do_not_replace_policy(self):
        identity = w.execution_identity(verify_members=True)
        self.assertEqual(identity['invalid_members'], [])
        policy = w.policy_identity(self.f.p)
        self.assertFalse(any('bundle-manifest' in row[0] for row in policy))
        self.assertEqual(identity['check_version'], w.CHECK_VERSION)


if __name__ == '__main__':
    unittest.main()
