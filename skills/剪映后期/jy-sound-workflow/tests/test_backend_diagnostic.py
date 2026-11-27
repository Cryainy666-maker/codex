"""Diagnostic codec routing and rejection; only small synthetic draft copies."""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
TOOLS = HERE if (HERE / "draft_copy_check.py").is_file() else HERE.parent / "tools"


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, TOOLS / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


diagnostic = load("backend_diagnostic_under_test", "draft_copy_check.py")
recovery = load("diagnostic_recovery_under_test", "recover_codec.py")


class BackendDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=HERE, prefix="诊断副本测试 ")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.install, self.codec, self.draft = [self.base / name for name in ("editor", "codec", "draft")]
        for folder in (self.install, self.codec, self.draft):
            folder.mkdir()
        (self.install / "JianyingPro.exe").write_bytes(b"editor-11.7")
        (self.install / "videoeditor.dll").write_bytes(b"new-editor-dll-not-used")
        self.helper = self.base / "helper.py"
        self.helper.write_bytes(b"# fake helper; never executed")
        self.source = self.draft / "draft_content.json"
        self.source.write_bytes(b"\x01encrypted-test-fixture")
        self.original = self.source.read_bytes()
        self.document = {"tracks": [{"type": "audio", "segments": [{"volume": 1.0}]}]}
        self.output = self.base / "new-result"
        self.manifest = {"version": "11.6.0.14552", "files": {}}
        for name in ["videoeditor.dll"] + [f"dependency{index}.dll" for index in range(38)]:
            raw = name.encode()
            (self.codec / name).write_bytes(raw)
            self.manifest["files"][name] = {"size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
        self.recovery = SimpleNamespace(load_manifest=lambda: self.manifest,
                                        checked_path=recovery.checked_path,
                                        verify_runtime=recovery.verify_runtime)
        self.calls = []

    def fake_run_codec(self, helper, install, mode, source, output, timeout):
        self.calls.append((install, mode))
        if source == self.output / "draft.copy":
            output.write_text(json.dumps(self.document), encoding="utf-8")
        else:
            output.write_bytes(source.read_bytes())

    def check(self, codec=True, runner=None):
        with patch.object(diagnostic.sys, "platform", "win32"), \
                patch.object(diagnostic, "version_of_exe", return_value="11.7.0.14639"), \
                patch.object(diagnostic, "recovery_module", return_value=self.recovery), \
                patch.object(diagnostic, "run_codec", runner or self.fake_run_codec):
            return diagnostic.diagnose(self.install, self.source, self.output, self.helper,
                                       codec_dir=self.codec if codec else None)

    def test_all_codec_calls_route_to_independent_runtime(self):
        report = self.check()
        self.assertEqual(report["status"], "PASS_DIAGNOSTIC_ONLY", report)
        self.assertEqual(len(self.calls), 3)
        self.assertTrue(all(location == self.codec.resolve() for location, mode in self.calls))
        self.assertEqual(report["evidence"]["editor"]["version"], "11.7.0.14639")
        self.assertEqual(report["evidence"]["codec"]["version"], "11.6.0.14552")
        self.assertEqual(len(report["evidence"]["codec"]["files_sha256"]), 39)
        self.assertTrue(report["checks"]["codec_closure_unchanged"])
        self.assertEqual(report["jianying_reopen"], "NOT_TESTED")
        self.assertEqual(report["compatibility_11_7"], "NOT_VERIFIED")
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertNotIn(str(self.base), json.dumps(report))

    def test_no_new_parameter_preserves_installed_codec_route(self):
        report = self.check(codec=False)
        self.assertEqual(report["status"], "PASS_DIAGNOSTIC_ONLY", report)
        self.assertTrue(all(location == self.install.resolve() for location, mode in self.calls))
        self.assertEqual(report["evidence"]["codec"]["source"], "installed_editor")

    def test_native_missing_default_volume_is_added_only_to_candidate(self):
        del self.document['tracks'][0]['segments'][0]['volume']
        report = self.check()
        self.assertEqual(report['status'], 'PASS_DIAGNOSTIC_ONLY', report)
        self.assertTrue(report['checks']['other_content_unchanged'])
        candidate = json.loads((self.output / 'draft.modified').read_text(encoding='utf-8'))
        self.assertEqual(candidate['tracks'][0]['segments'][0]['volume'], 0.8)
        self.assertNotIn('volume', self.document['tracks'][0]['segments'][0])
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_missing_volume_marker_distinguishes_default_from_explicit_values(self):
        document = {'tracks': [{'type': 'audio', 'segments': [{}]}]}
        self.assertIs(diagnostic.select_audio(document)[2], diagnostic.MISSING_VOLUME)
        document['tracks'][0]['segments'][0]['volume'] = 1.0
        self.assertEqual(diagnostic.select_audio(document)[2], 1.0)

    def test_invalid_explicit_volumes_are_rejected_instead_of_defaulted(self):
        for value in (None, True, False, '1', [], {}, float('nan'), float('inf'), float('-inf')):
            with self.subTest(value=repr(value)):
                document = {'tracks': [{'type': 'audio', 'segments': [{'volume': value}]}]}
                with self.assertRaises(diagnostic.CheckFailure) as caught:
                    diagnostic.select_audio(document)
                self.assertEqual(caught.exception.code, 'NO_AUDIO_VOLUME_SEGMENT')

    def test_wrong_hash_fails_before_draft_copy_or_codec_execution(self):
        path = self.codec / "dependency5.dll"
        path.write_bytes(b"x" * path.stat().st_size)
        report = self.check()
        self.assertEqual(report["error"], "CODEC_RUNTIME_INVALID")
        self.assertEqual(self.calls, [])
        self.assertFalse(self.output.exists())
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_missing_dependency_fails_before_codec_execution(self):
        (self.codec / "dependency5.dll").unlink()
        report = self.check()
        self.assertEqual(report["error"], "CODEC_RUNTIME_INVALID")
        self.assertEqual(self.calls, [])
        self.assertFalse(self.output.exists())

    def test_changed_dependency_after_execution_removes_candidate(self):
        def runner(*args):
            self.fake_run_codec(*args)
            (self.codec / "dependency5.dll").write_bytes(b"changed-during-test")
        report = self.check(runner=runner)
        self.assertEqual(report["status"], "FAILED")
        self.assertEqual(report["error"], "CODEC_RUNTIME_CHANGED_DURING_TEST")
        self.assertFalse(report["checks"]["codec_closure_unchanged"])
        self.assertFalse((self.output / "draft.modified").exists())
        self.assertEqual(self.source.read_bytes(), self.original)

    def test_output_inside_codec_runtime_refused(self):
        self.output = self.codec / "new-result"
        report = self.check()
        self.assertEqual(report["error"], "INPUT_OUTPUT_OVERLAP")
        self.assertFalse(self.output.exists())

    def test_cli_passes_codec_dir_to_diagnose(self):
        argv = ["draft_copy_check.py", "--install-dir", str(self.install), "--draft-file", str(self.source),
                "--output-dir", str(self.output), "--helper", str(self.helper), "--codec-dir", str(self.codec)]
        with patch.object(sys, "argv", argv), patch.object(diagnostic, "diagnose", return_value={"status": "PASS_DIAGNOSTIC_ONLY"}) as run, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(diagnostic.main(), 0)
        self.assertEqual(run.call_args.kwargs["codec_dir"], str(self.codec))


if __name__ == "__main__":
    unittest.main()
