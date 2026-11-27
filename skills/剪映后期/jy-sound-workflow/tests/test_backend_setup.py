"""Setup's optional isolated-codec branch; no installed app or draft is accessed."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
SETUP = HERE / "setup_portable.py"
TOOLS = HERE
if not SETUP.is_file():
    SETUP = HERE.parent / "setup_portable.py"
    TOOLS = HERE.parent / "tools"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


setup = load("backend_setup_under_test", SETUP)
recovery = load("backend_recovery_under_test", TOOLS / "recover_codec.py")


class BackendSetupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=HERE, prefix="setup_验证 ")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root, self.editor, self.codec, self.media = [self.base / name for name in ("bundle", "editor", "codec", "media")]
        for directory in (self.root, self.editor, self.codec, self.media):
            directory.mkdir()
        (self.root / setup.HELPER).parent.mkdir(parents=True)
        (self.root / setup.HELPER).write_bytes(b"# fake helper, never executed\n")
        (self.root / "tools").mkdir()
        (self.root / "tools" / "draft_copy_check.py").write_bytes(b"# fixture; version function mocked\n")
        (self.root / "tools" / "recover_codec.py").write_bytes(b"# fixture; loader mocked\n")
        (self.root / "tools" / "codec_116_manifest.json").write_bytes(b"{}")
        self.seal()
        (self.editor / "JianyingPro.exe").write_bytes(b"actual-editor-identity")
        (self.editor / "videoeditor.dll").write_bytes(b"actual-editor-dll")
        (self.media / "ffmpeg.exe").write_bytes(b"ffmpeg")
        (self.media / "ffprobe.exe").write_bytes(b"ffprobe")
        names = ["videoeditor.dll"] + [f"fixture_{index}.dll" for index in range(38)]
        self.manifest = {"version": "11.6.0.14552", "files": {}}
        for name in names:
            raw = name.encode("ascii")
            (self.codec / name).write_bytes(raw)
            self.manifest["files"][name] = {"size": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
        self.fake_recovery = SimpleNamespace(load_manifest=Mock(return_value=self.manifest),
                                             checked_path=recovery.checked_path,
                                             verify_runtime=recovery.verify_runtime)
        self.version = Mock(return_value="11.7.0.14639")
        self.checker = SimpleNamespace(version_of_exe=self.version)
        self.output = self.base / "new-config"

    def seal(self):
        files = {path.relative_to(self.root).as_posix(): setup.sha256(path)
                 for path in self.root.rglob("*") if path.is_file() and path.name != setup.MANIFEST}
        (self.root / setup.MANIFEST).write_text(json.dumps({"files_sha256": files}), encoding="utf-8")

    def loader(self, root, relative, files):
        return {"tools/recover_codec.py": self.fake_recovery,
                "tools/draft_copy_check.py": self.checker}[relative]

    def configure(self, codec=True, media_check=None):
        with patch.object(setup.sys, "platform", "win32"), \
                patch.object(setup, "check_media_tool", media_check or Mock()), \
                patch.object(setup, "load_bundle_tool", self.loader):
            return setup.create_configuration(self.root, Path(sys.executable), self.editor,
                                              self.media / "ffmpeg.exe", self.media / "ffprobe.exe",
                                              self.output, self.codec if codec else None)

    def test_optional_codec_records_distinct_real_editor_and_old_codec(self):
        result = self.configure()
        data = json.loads(result.read_text(encoding="utf-8"))
        self.assertEqual(data["native_codec"]["install_dir"], str(self.codec.resolve()))
        self.assertEqual(data["native_codec"]["version"], "11.6.0.14552")
        self.assertEqual(len(data["native_codec"]["files_sha256"]), 39)
        self.assertEqual(data["editor"], {"path": str((self.editor / "JianyingPro.exe").resolve()),
                                          "version": "11.7.0.14639",
                                          "sha256": setup.sha256(self.editor / "JianyingPro.exe")})
        self.version.assert_called_once_with((self.editor / "JianyingPro.exe").resolve())
        self.assertEqual(data["native_layout_profile"], "jianying_11_7_current4")
        self.assertEqual(data["setup_status"]["native_copy_roundtrip"], "NOT_RUN")
        self.assertEqual(data["setup_status"]["native_editor_open"], "NOT_RUN")
        self.assertFalse(data["setup_status"]["jianying_version_verified"])

    def test_legacy_six_positional_arguments_preserve_configuration(self):
        with patch.object(setup.sys, "platform", "win32"), patch.object(setup, "check_media_tool"), \
                patch.object(setup, "load_bundle_tool") as load_tool:
            result = setup.create_configuration(self.root, Path(sys.executable), self.editor,
                                                self.media / "ffmpeg.exe", self.media / "ffprobe.exe", self.output)
        data = json.loads(result.read_text(encoding="utf-8"))
        self.assertEqual(data["native_codec"]["install_dir"], str(self.editor.resolve()))
        self.assertNotIn("editor", data)
        self.assertNotIn("native_layout_profile", data)
        load_tool.assert_not_called()

    def test_wrong_dependency_refuses_configuration(self):
        (self.codec / "fixture_5.dll").write_bytes(b"modified")
        with self.assertRaises(setup.SetupError):
            self.configure()
        self.assertFalse(self.output.exists())

    def test_missing_dependency_refuses_configuration(self):
        (self.codec / "fixture_5.dll").unlink()
        with self.assertRaises(setup.SetupError):
            self.configure()
        self.assertFalse(self.output.exists())

    def test_extra_dependency_refuses_configuration(self):
        (self.codec / "extra.dll").write_bytes(b"extra")
        with self.assertRaises(setup.SetupError):
            self.configure()
        self.assertFalse(self.output.exists())

    def test_unknown_exe_version_refuses_configuration(self):
        self.version.return_value = None
        with self.assertRaises(setup.SetupError):
            self.configure()
        self.assertFalse(self.output.exists())

    def test_other_editor_version_refuses_current4_layout(self):
        self.version.return_value = "11.6.0.14552"
        with self.assertRaises(setup.SetupError):
            self.configure()
        self.assertFalse(self.output.exists())

    def test_changed_dependency_during_setup_refuses_configuration(self):
        def media_check(*args):
            (self.codec / "fixture_5.dll").write_bytes(b"changed while checking")
        with self.assertRaises(setup.SetupError):
            self.configure(media_check=media_check)
        self.assertFalse(self.output.exists())

    def test_configuration_cannot_be_written_inside_codec(self):
        self.output = self.codec / "new-config"
        with self.assertRaises(setup.SetupError):
            self.configure()
        self.assertFalse(self.output.exists())

    def test_tool_hash_is_checked_before_import(self):
        path = self.root / "tools" / "draft_copy_check.py"
        path.write_text("raise RuntimeError('must never run')", encoding="utf-8")
        files = json.loads((self.root / setup.MANIFEST).read_text())["files_sha256"]
        with self.assertRaises(setup.SetupError):
            setup.load_bundle_tool(self.root, "tools/draft_copy_check.py", files)


if __name__ == "__main__":
    unittest.main()
