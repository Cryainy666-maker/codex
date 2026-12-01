"""Exercise the same headless preflight as the 11.7 GUI, using inert fixture bytes."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


BASE = Path(__file__).resolve().parents[1]
SHELL = shutil.which("powershell.exe") or shutil.which("pwsh")
RUNTIME = ("runtime/python/python.exe", "runtime/python/python3.dll",
           "runtime/python/Lib/os.py", "runtime/python/Lib/enum.py",
           "runtime/jy-native-codec/v1/draft_crypto.py")
TOOLS = ("tools/draft_copy_check.py", "tools/recover_codec.py", "tools/codec_116_manifest.json")


@unittest.skipUnless(SHELL, "PowerShell required")
class EntryPreflightTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "试用 包"
        self.hashes = {}
        for key in RUNTIME + TOOLS:
            path = self.root / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(key.encode())
            self.hashes[key] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.entry = self.root / "tools/run_117_check.ps1"
        shutil.copyfile(BASE / "tools/run_117_check.ps1", self.entry)

    def check(self, status):
        (self.root / "分享清单.json").write_text(
            json.dumps({"files_sha256": self.hashes}), encoding="utf-8")
        run = subprocess.run([SHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                              str(self.entry), "-Preflight"], capture_output=True, timeout=30)
        self.assertEqual(run.returncode, 0 if status == "ENTRY_READY" else 1, run.stderr)
        result = json.loads(run.stdout.decode("utf-8-sig"))
        self.assertEqual(result["status"], status, result)
        self.assertEqual(Path(result["package_root"]), self.root)
        return result

    def test_complete_and_missing_runtime(self):
        self.assertEqual(self.check("ENTRY_READY")["checked_files"], len(self.hashes))
        shutil.rmtree(self.root / "runtime")
        result = self.check("MISSING_RUNTIME")
        self.assertEqual(set(result["missing"]), set(RUNTIME))

    def test_partial_interpreter(self):
        missing = "runtime/python/Lib/enum.py"
        (self.root / missing).unlink()
        self.assertEqual(self.check("MISSING_RUNTIME")["missing"], [missing])

    def test_changed_and_missing_tools(self):
        (self.root / TOOLS[0]).write_bytes(b"changed")
        self.assertEqual(self.check("INTEGRITY_ERROR")["changed"], [TOOLS[0]])
        (self.root / TOOLS[0]).unlink()
        self.assertEqual(self.check("INCOMPLETE_PACKAGE")["missing"], [TOOLS[0]])

    def test_missing_hash(self):
        del self.hashes[RUNTIME[0]]
        self.check("PREFLIGHT_ERROR")

    def test_old_checkout_line_endings_remain_blocking(self):
        original = b"# test\ncontent\x80\n"
        for key in TOOLS:
            self.hashes[key] = hashlib.sha256(original).hexdigest()
            (self.root / key).write_bytes(original.replace(b"\n", b"\r\n"))
        result = self.check("CHECKOUT_LINE_ENDINGS")
        self.assertEqual(set(result["line_endings"]), set(TOOLS))
        self.assertEqual(result["changed"], [])
        (self.root / RUNTIME[0]).unlink()
        self.assertEqual(set(self.check("MISSING_RUNTIME")["line_endings"]), set(TOOLS))
        (self.root / TOOLS[0]).write_bytes(original.replace(b"\n", b"\r\n") + b"actual edit")
        self.assertEqual(self.check("INTEGRITY_ERROR")["changed"], [TOOLS[0]])

    def test_invalid_manifest_path(self):
        self.hashes["runtime/python/../../outside.txt"] = "0" * 64
        self.check("PREFLIGHT_ERROR")
