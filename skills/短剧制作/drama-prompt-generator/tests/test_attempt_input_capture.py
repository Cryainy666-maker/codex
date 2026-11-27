"""Actual template execution; synthetic inputs do not establish creative quality."""
import contextlib
import io
import json
import re
import subprocess
import unittest
from pathlib import Path
from unittest import mock
import test_first_draft_cli as cli

pw=cli.pw


class AttemptCapture(unittest.TestCase):
    def setUp(self):
        self.f=cli.FirstDraftCliTests('test_actual_cli_initializes_renderer_path_and_preserves_sources')
        self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.root=self.f.root
        text=(Path(__file__).parents[1]/'assets/write-plan.md').read_text('utf-8')
        self.block=next(b for b in re.findall(r'```python\n(.*?)\n```',text,re.S) if '# compose-attempt:' in b)
        self.attempt=self.root/'attempt_01'
        self.candidate=self.root/'candidate.json'

    def execute(self, plan=False):
        scope=dict(attempt_directory=self.attempt,project_path=self.root/'project.json',
                   plan_path=self.root/'plan.json' if plan else None,candidate_path=self.candidate)
        with contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            exec(compile(self.block,'actual compose-attempt template','exec'),scope)
        return scope

    def record(self):
        return pw.load(self.attempt/'attempt.json')

    def saved(self,row):
        return (self.attempt/row['snapshot']).read_bytes()

    def test_success_freezes_all_container_source_roles_and_actual_candidate(self):
        extra=self.root/'extra'/'names.json';extra.parent.mkdir();extra.write_bytes(b'SYNTHETIC additional source')
        self.f.p['sources']['extra']=pw.ref(extra,self.root)
        pw.write(self.root/'project.json',self.f.p)
        self.f.plan['input_sha256']=cli.d.input_subject(self.f.p,self.f.r,self.f.b,self.f.n);self.f.save_plan()
        self.execute(plan=True)
        record=self.record();capture=record['input_capture']
        self.assertTrue(capture['complete']);self.assertTrue(capture['unchanged_after'])
        self.assertEqual({r['role'] for r in capture['files']},{'project','resources','batch','source:script','source:names','source:extra','plan'})
        self.assertEqual(len({r['snapshot'] for r in capture['files']}),7)
        for row in capture['files']:self.assertEqual(self.saved(row),Path(row['path']).read_bytes())
        archived=(self.attempt/record['candidate']['snapshot']).read_bytes()
        self.assertEqual(archived,self.candidate.read_bytes())
        self.candidate.write_bytes(b'later overwrote candidate')
        self.assertEqual((self.attempt/record['candidate']['snapshot']).read_bytes(),archived)
        self.assertFalse(record['quality_verified_by_tool'])

    def test_same_path_multiple_roles_keep_both_roles_without_duplicate_payload(self):
        self.f.p['sources']['same_names']=self.f.p['sources']['names']
        pw.write(self.root/'project.json',self.f.p)
        self.execute()
        files=self.record()['input_capture']['files']
        rows=[r for r in files if r['role'] in ('source:names','source:same_names')]
        self.assertEqual(len(rows),2);self.assertEqual(rows[0]['snapshot'],rows[1]['snapshot'])

    def test_malformed_project_is_archived_and_native_refusal_kept(self):
        data=b'{broken json';(self.root/'project.json').write_bytes(data)
        with self.assertRaises(RuntimeError):self.execute()
        record=self.record();self.assertNotEqual(record['exit_code'],0)
        capture=record['input_capture'];self.assertFalse(capture['complete'])
        row=next(r for r in capture['files'] if r['role']=='project')
        self.assertEqual(self.saved(row),data)
        self.assertTrue((self.attempt/'stderr.txt').read_bytes() or (self.attempt/'stdout.txt').read_bytes())

    def test_missing_source_does_not_hide_actual_cli_exit(self):
        (self.root/'names.json').unlink()
        with self.assertRaises(RuntimeError):self.execute()
        record=self.record();self.assertNotEqual(record['exit_code'],0)
        self.assertFalse(record['input_capture']['complete'])
        self.assertTrue(any(r['role']=='source:names' for r in record['input_capture']['errors']))

    def test_rejected_plan_keeps_actual_plan_bytes_and_native_result(self):
        self.f.plan['input_sha256']='0'*64;self.f.save_plan()
        with self.assertRaises(RuntimeError):self.execute(plan=True)
        record=self.record();self.assertNotEqual(record['exit_code'],0)
        row=next(r for r in record['input_capture']['files'] if r['role']=='plan')
        self.assertEqual(self.saved(row),(self.root/'plan.json').read_bytes())
        self.assertTrue(record['input_capture']['complete'])
        self.assertTrue(record['input_capture']['unchanged_after'])

    def test_change_after_native_success_is_not_relabelled_native_failure_or_complete_capture(self):
        native=subprocess.run
        def change(*args,**kwargs):
            result=native(*args,**kwargs)
            self.assertEqual(result.returncode,0)
            path=self.root/'names.json';path.write_bytes(path.read_bytes()+b' ')
            return result
        with mock.patch.object(subprocess,'run',side_effect=change),self.assertRaises(RuntimeError):self.execute(plan=True)
        record=self.record();self.assertEqual(record['exit_code'],0)
        self.assertFalse(record['input_capture']['unchanged_after'])
        self.assertTrue((self.attempt/record['candidate']['snapshot']).is_file())

    def test_launch_failure_has_null_native_exit_and_real_error(self):
        with mock.patch.object(subprocess,'run',side_effect=OSError('synthetic launch refused')),self.assertRaises(RuntimeError):self.execute()
        record=self.record();self.assertIsNone(record['exit_code'])
        self.assertIn('synthetic launch refused',record['launch_error'])
        self.assertEqual((self.attempt/'stderr.txt').read_bytes(),b'')

    def test_existing_attempt_is_never_overwritten_or_launched(self):
        self.attempt.mkdir();sentinel=self.attempt/'sentinel';sentinel.write_bytes(b'keep')
        with mock.patch.object(subprocess,'run') as run,self.assertRaises(FileExistsError):self.execute()
        run.assert_not_called();self.assertEqual(sentinel.read_bytes(),b'keep')

    def test_invalid_sources_shape_does_not_prevent_native_attempt(self):
        self.f.p['sources']=['not a source map'];pw.write(self.root/'project.json',self.f.p)
        with self.assertRaises(RuntimeError):self.execute()
        record=self.record();self.assertNotEqual(record['exit_code'],0)
        self.assertFalse(record['input_capture']['complete'])
        self.assertTrue(any(r['role']=='sources' for r in record['input_capture']['errors']))

    def test_input_capture_does_not_follow_audio_file_references(self):
        from attempt_evidence import capture_inputs,verify_inputs
        forbidden=self.root/'unread-audio.wav'
        self.f.r['items'].append(dict(kind='audio',id='unselected',entity_id='a',code='Audio9999',
            file={'path':str(forbidden),'sha256':'0'*64},selection='candidate'))
        pw.write(self.root/'resources.json',self.f.r)
        self.attempt.mkdir()
        original=Path.read_bytes
        def spy(path):
            if path==forbidden:raise AssertionError('Input capture followed audio media')
            return original(path)
        with mock.patch.object(Path,'read_bytes',spy):
            record=capture_inputs(pw,self.root/'project.json',None,self.attempt)
            self.assertTrue(verify_inputs(record,self.attempt))
        self.assertNotIn(str(forbidden),{row['path'] for row in record['files']})

    def test_first_html_archive_keeps_actual_bytes_and_refuses_overwrite(self):
        from attempt_evidence import archive_file
        html=self.root/'outputs'/'00_提示词.html';html.parent.mkdir();html.write_bytes(b'<html>first actual bytes</html>')
        archive=self.root/'first-export'/'00_提示词.html'
        row=archive_file(html,archive)
        self.assertEqual(archive.read_bytes(),html.read_bytes())
        html.write_bytes(b'<html>later version</html>')
        with self.assertRaises(FileExistsError):archive_file(html,archive)
        self.assertEqual(archive.read_bytes(),b'<html>first actual bytes</html>')
        self.assertEqual(row['bytes'],len(archive.read_bytes()))


if __name__=='__main__':unittest.main()
