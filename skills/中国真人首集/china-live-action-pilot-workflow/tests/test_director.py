import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "director.py"
SPEC = importlib.util.spec_from_file_location("pilot_director", SCRIPT)
director = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(director)


class DirectorLockTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        work = Path(directory.name)
        self.source = work / "director"
        self.source.mkdir()
        self.entry = self.source / "SKILL.md"
        self.entry.write_bytes(b"# director\n")
        self.image = self.source / "scene.png"
        self.image.write_bytes(b"\x89PNG\r\n")
        count, digest = director.tree_fingerprint(self.source)
        lock = {"version": "test", "commit": "test", "file_count": count,
                "tree_sha256": digest, "entries": {"director": "SKILL.md"}}
        lock_path = work / "lock.json"
        lock_path.write_text(json.dumps(lock), encoding="utf-8")
        lock_patch = patch.object(director, "LOCK", lock_path)
        lock_patch.start()
        self.addCleanup(lock_patch.stop)

    def test_windows_text_checkout_matches_and_reports_entry(self):
        self.entry.write_bytes(b"# director\r\n")
        report = director.doctor(self.source)
        self.assertEqual(report["status"], "ready")
        self.assertEqual(Path(report["entries"]["director"]), self.entry)

    def test_changed_binary_refuses_the_release(self):
        self.image.write_bytes(b"\x89PNG\n")
        self.assertEqual(director.doctor(self.source)["status"], "version_mismatch")

    def test_extra_runtime_file_refuses_the_release(self):
        (self.source / "injected.py").touch()
        self.assertEqual(director.doctor(self.source)["status"], "version_mismatch")

    def test_missing_root_is_reported(self):
        self.assertEqual(director.doctor(self.source / "absent")["status"], "missing")


if __name__ == "__main__":
    unittest.main()
