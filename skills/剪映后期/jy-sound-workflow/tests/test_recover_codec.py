from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import importlib.util

_HERE = Path(__file__).resolve().parent
_MODULE = _HERE / "recover_codec.py"
if not _MODULE.is_file():
    _MODULE = _HERE.parent / "tools" / "recover_codec.py"
_SPEC = importlib.util.spec_from_file_location("portable_codec_recovery_under_test", _MODULE)
recovery = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(recovery)


def spec(data: bytes, name: str) -> dict:
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "url": "https://official.example/" + name, "filename": name}


class FakeResponse:
    def __init__(self, data, status=206, content_range=None):
        self.data, self.status = data, status
        self.headers = {"Content-Range": content_range}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def read(self, size):
        return self.data[:size]


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="codec_恢复 ", dir=Path(__file__).parent)
        self.root = Path(self.temp.name)
        self.installer = self.root / "official.exe"
        self.extractor = self.root / "7zr.exe"
        self.installer.write_bytes(b"installer")
        self.extractor.write_bytes(b"extractor")
        self.data = b"known-codec"
        self.manifest = {"files": {"videoeditor.dll": spec(self.data, "videoeditor.dll")}}
        self.installer_spec = spec(b"installer", "official.exe")
        self.extractor_spec = spec(b"extractor", "7zr.exe")
        self.output = self.root / "new-runtime"
        self.stack = contextlib.ExitStack()
        self.stack.enter_context(patch.object(recovery, "INSTALLER", self.installer_spec))
        self.stack.enter_context(patch.object(recovery, "EXTRACTOR", self.extractor_spec))

    def tearDown(self):
        self.stack.close()
        self.temp.cleanup()

    def fake_extract(self, args, cwd, **kwargs):
        self.assertEqual(args[0], str(self.extractor.resolve()))
        self.assertNotEqual(args[0], str(self.installer))
        self.assertIn("JYPacket\\11.6.0.14552\\videoeditor.dll", args)
        self.assertIn("-spd", args)
        self.assertEqual(kwargs["env"]["TEMP"], str(cwd))
        (Path(cwd) / "videoeditor.dll").write_bytes(self.data)
        return subprocess.CompletedProcess(args, 0, b"", b"")

    def call_recover(self, runner=None):
        with patch.object(recovery.subprocess, "run", runner or self.fake_extract):
            return recovery.recover(self.output, self.installer, self.extractor, self.manifest)

    def assert_clean_failure(self, runner, error=(ValueError, RuntimeError)):
        before = {p.name: p.read_bytes() for p in (self.installer, self.extractor)}
        with self.assertRaises(error):
            self.call_recover(runner)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.root.glob(".new-runtime.recovery-*")), [])
        for name, raw in before.items():
            self.assertEqual((self.root / name).read_bytes(), raw)

    def test_success_isolated_adoption_and_evidence(self):
        report = self.call_recover()
        self.assertEqual((self.output / "videoeditor.dll").read_bytes(), self.data)
        self.assertFalse(report["installer_executed"])
        self.assertFalse(report["drafts_accessed"])
        self.assertFalse(report["machine_compatibility_tested"])
        self.assertEqual(recovery.verify_runtime(self.output, self.manifest), report["files"])
        self.assertEqual(list(self.root.glob(".new-runtime.recovery-*")), [])

    def test_official_filename_case_is_accepted(self):
        def run(args, cwd, **kwargs):
            (Path(cwd) / "VideoEditor.dll").write_bytes(self.data)
            return subprocess.CompletedProcess(args, 0)
        report = self.call_recover(run)
        self.assertEqual(set(report["files"]), {"videoeditor.dll"})

    def test_case_colliding_output_rejected(self):
        self.output.mkdir()
        collision = [self.output / "videoeditor.dll", self.output / "VideoEditor.dll"]
        with patch.object(Path, "iterdir", return_value=iter(collision)):
            with self.assertRaises(ValueError):
                recovery.verify_runtime(self.output, self.manifest)

    def test_existing_output_never_overwritten(self):
        self.output.mkdir()
        (self.output / "keep.txt").write_text("keep")
        with patch.object(recovery.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                recovery.recover(self.output, self.installer, self.extractor, self.manifest)
            run.assert_not_called()
        self.assertEqual((self.output / "keep.txt").read_text(), "keep")

    def test_wrong_installer_hash_rejected_before_execution(self):
        self.installer.write_bytes(b"installer!")
        with patch.object(recovery.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                recovery.recover(self.output, self.installer, self.extractor, self.manifest)
            run.assert_not_called()

    def test_wrong_extractor_hash_rejected_before_execution(self):
        self.extractor.write_bytes(b"malicious")
        with patch.object(recovery.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                recovery.recover(self.output, self.installer, self.extractor, self.manifest)
            run.assert_not_called()

    def test_nonzero_status_cleans_temporary_output(self):
        def run(*args, **kwargs):
            self.fake_extract(*args, **kwargs)
            return subprocess.CompletedProcess(args, 1)
        self.assert_clean_failure(run)

    def test_timeout_cleans_temporary_output(self):
        def run(*args, **kwargs):
            self.fake_extract(*args, **kwargs)
            raise subprocess.TimeoutExpired(args[0], 1800)
        self.assert_clean_failure(run, subprocess.TimeoutExpired)

    def test_missing_file_rejected(self):
        self.assert_clean_failure(lambda args, **kw: subprocess.CompletedProcess(args, 0))

    def test_wrong_size_rejected(self):
        def run(args, cwd, **kwargs):
            (Path(cwd) / "videoeditor.dll").write_bytes(b"x")
            return subprocess.CompletedProcess(args, 0)
        self.assert_clean_failure(run)

    def test_correct_size_wrong_hash_rejected(self):
        def run(args, cwd, **kwargs):
            (Path(cwd) / "videoeditor.dll").write_bytes(b"x" * len(self.data))
            return subprocess.CompletedProcess(args, 0)
        self.assert_clean_failure(run)

    def test_extra_file_rejected(self):
        def run(args, cwd, **kwargs):
            self.fake_extract(args, cwd, **kwargs)
            (Path(cwd) / "unrequested.dll").write_bytes(b"x")
            return subprocess.CompletedProcess(args, 0)
        self.assert_clean_failure(run)

    def test_preexisting_record_rejected_before_evidence_write(self):
        def run(args, cwd, **kwargs):
            self.fake_extract(args, cwd, **kwargs)
            (Path(cwd) / "codec_recovery.json").write_bytes(b"unexpected")
            return subprocess.CompletedProcess(args, 0)
        self.assert_clean_failure(run)

    def test_output_appearance_does_not_overwrite(self):
        def run(args, cwd, **kwargs):
            self.fake_extract(args, cwd, **kwargs)
            self.output.mkdir()
            (self.output / "keep").write_bytes(b"keep")
            return subprocess.CompletedProcess(args, 0)
        with self.assertRaises(ValueError):
            self.call_recover(run)
        self.assertEqual((self.output / "keep").read_bytes(), b"keep")
        self.assertEqual(list(self.root.glob(".new-runtime.recovery-*")), [])

    def test_input_mutation_rejected_after_extraction(self):
        def run(args, cwd, **kwargs):
            self.fake_extract(args, cwd, **kwargs)
            self.installer.write_bytes(b"changed")
            return subprocess.CompletedProcess(args, 0)
        with self.assertRaises(ValueError):
            self.call_recover(run)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.root.glob(".new-runtime.recovery-*")), [])

    def test_hardlinked_input_rejected(self):
        os.link(self.installer, self.root / "hardlink.exe")
        with self.assertRaises(ValueError):
            recovery.verified_file(self.installer, self.installer_spec)

    def test_hardlinked_output_rejected_without_touching_external_target(self):
        external = self.root / "external.dll"
        external.write_bytes(self.data)
        def run(args, cwd, **kwargs):
            os.link(external, Path(cwd) / "videoeditor.dll")
            return subprocess.CompletedProcess(args, 0)
        self.assert_clean_failure(run)
        self.assertEqual(external.read_bytes(), self.data)

    def test_reparse_attribute_rejected(self):
        real_lstat = Path.lstat
        def lstat(path, *args, **kwargs):
            actual = real_lstat(path, *args, **kwargs)
            if path == self.installer:
                class Info:
                    st_mode = actual.st_mode
                    st_file_attributes = 0x400
                return Info()
            return actual
        with patch.object(Path, "lstat", lstat):
            with self.assertRaises(ValueError):
                recovery.checked_path(self.installer)

    def test_traversal_path_rejected(self):
        with self.assertRaises(ValueError):
            recovery.checked_path(self.root / ".." / "escape")

    def test_alternate_stream_rejected(self):
        with self.assertRaises(ValueError):
            recovery.checked_path(self.root / "file:stream")

    def test_draft_directory_rejected(self):
        (self.root / "draft_content.json").write_bytes(b"draft")
        with patch.object(recovery.subprocess, "run") as run:
            with self.assertRaises(ValueError):
                recovery.recover(self.output, self.installer, self.extractor, self.manifest)
            run.assert_not_called()

    def test_missing_parent_rejected(self):
        with self.assertRaises(ValueError):
            recovery.recover(self.root / "missing" / "new", self.installer, self.extractor, self.manifest)

    def test_real_manifest_is_pinned_and_complete(self):
        manifest = recovery.load_manifest()
        self.assertEqual(len(manifest["files"]), 39)
        self.assertEqual(manifest["files"]["videoeditor.dll"]["sha256"],
                         "8cfcbb612ccd946df974428977b1902736c1de0ae561e20c26cbd4ea86099cb1")


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="codec_download_", dir=Path(__file__).parent)
        self.cache = Path(self.temp.name)
        self.raw = b"1234567890"
        self.spec = spec(self.raw, "official.exe")
        self.partial = self.cache / "official.exe.part"
        self.owner = self.cache / "official.exe.part.json"
        self.final = self.cache / "official.exe"

    def tearDown(self):
        self.temp.cleanup()

    def state(self, data):
        self.partial.write_bytes(data)
        self.owner.write_text(json.dumps({k: self.spec[k] for k in ("url", "size", "sha256")}), encoding="utf-8")

    def call(self, responder):
        with patch.object(recovery.urllib.request, "urlopen", responder), \
                patch.object(recovery.time, "sleep"), contextlib.redirect_stdout(io.StringIO()):
            return recovery.download_verified(self.spec, self.cache)

    def test_complete_existing_file_not_downloaded(self):
        self.final.write_bytes(self.raw)
        with patch.object(recovery.urllib.request, "urlopen") as network:
            self.assertEqual(recovery.download_verified(self.spec, self.cache), self.final)
            network.assert_not_called()

    def test_corrupt_existing_file_not_overwritten(self):
        self.final.write_bytes(b"wrong")
        with self.assertRaises(ValueError):
            recovery.download_verified(self.spec, self.cache)
        self.assertEqual(self.final.read_bytes(), b"wrong")

    def test_unowned_partial_refused(self):
        self.partial.write_bytes(b"123")
        with self.assertRaises(ValueError):
            recovery.download_verified(self.spec, self.cache)
        self.assertEqual(self.partial.read_bytes(), b"123")

    def test_owner_mismatch_refused(self):
        self.state(b"123")
        self.owner.write_text("{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            recovery.download_verified(self.spec, self.cache)

    def test_resume_only_missing_bytes(self):
        self.state(b"1234")
        def respond(request, **kwargs):
            self.assertEqual(request.headers["Range"], "bytes=4-9")
            return FakeResponse(b"567890", content_range="bytes 4-9/10")
        self.assertEqual(self.call(respond).read_bytes(), self.raw)
        self.assertFalse(self.partial.exists())
        self.assertFalse(self.owner.exists())

    def test_full_response_allowed_only_at_start(self):
        self.assertEqual(self.call(lambda *a, **kw: FakeResponse(self.raw, 200)).read_bytes(), self.raw)

    def test_full_response_on_resume_refused_and_prefix_preserved(self):
        self.state(b"1234")
        with self.assertRaises(RuntimeError):
            self.call(lambda *a, **kw: FakeResponse(self.raw, 200))
        self.assertEqual(self.partial.read_bytes(), b"1234")
        self.assertFalse(self.final.exists())

    def test_wrong_range_refused_and_prefix_preserved(self):
        self.state(b"1234")
        with self.assertRaises(RuntimeError):
            self.call(lambda *a, **kw: FakeResponse(b"567890", content_range="bytes 0-5/10"))
        self.assertEqual(self.partial.read_bytes(), b"1234")

    def test_truncated_response_preserves_resume_prefix(self):
        self.state(b"1234")
        with self.assertRaises(RuntimeError):
            self.call(lambda *a, **kw: FakeResponse(b"56", content_range="bytes 4-9/10"))
        self.assertEqual(self.partial.read_bytes(), b"1234")

    def test_correct_size_wrong_hash_never_adopted(self):
        with self.assertRaises(ValueError):
            self.call(lambda *a, **kw: FakeResponse(b"XXXXXXXXXX", content_range="bytes 0-9/10"))
        self.assertFalse(self.final.exists())

    def test_complete_partial_can_be_adopted_without_network(self):
        self.state(self.raw)
        with patch.object(recovery.urllib.request, "urlopen") as network:
            self.assertEqual(recovery.download_verified(self.spec, self.cache).read_bytes(), self.raw)
            network.assert_not_called()

    def test_unexpected_large_partial_refused(self):
        self.state(self.raw + b"x")
        with self.assertRaises(ValueError):
            recovery.download_verified(self.spec, self.cache)


if __name__ == "__main__":
    unittest.main()
