"""Windows inter-process tests of the packaged storage writer lock.

Only synthetic draft directories and transactions are created under the
test temporary directory. The packaged source is read only.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest

TEST_FILE = Path(__file__).resolve()
PACKAGE_ROOT = Path(os.environ.get("JY_LOCK_PACKAGE_ROOT", str(TEST_FILE.parents[1]))).resolve(strict=True)
SOURCE = PACKAGE_ROOT / "runtime" / "jy-batch-sound" / "v1" / "jybatch" / "storage.py"


def load_storage(path):
    scope = {"__name__": "storage_lock_test_copy", "__file__": str(path)}
    exec(compile(path.read_bytes(), str(path), "exec"), scope)
    return scope


def child_main(argv):
    kind, module_path, target = argv[:3]
    api = load_storage(Path(module_path))
    try:
        if kind == "hold":
            with api["writer_lock"](target):
                print("ACQUIRED", flush=True)
                sys.stdin.readline()
        elif kind == "probe":
            with api["writer_lock"](target):
                print("ACQUIRED", flush=True)
        elif kind == "commit_wait_after_replace":
            def fault(where, number, path):
                if where == "after_replace":
                    print("REPLACED", flush=True)
                    sys.stdin.readline()
            api["commit"](target, binding="test-binding", fault=fault)
        else:
            raise ValueError("unknown child action")
    except api["BatchError"] as exc:
        print("BLOCKED:" + str(exc), flush=True)
        return 3
    return 0


@unittest.skipUnless(os.name == "nt", "Windows mutex tests require Windows")
class WriterLockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="lock_test_", dir=os.environ.get("PORTABLE_QA_ROOT"))
        cls.addClassCleanup(cls.temp.cleanup)
        cls.base = Path(cls.temp.name)
        source_bytes = SOURCE.read_bytes()
        cls.module_paths = []
        for name in ("package-A", "package-B"):
            path = cls.base / name / "v1" / "jybatch" / "storage.py"
            path.parent.mkdir(parents=True)
            path.write_bytes(source_bytes)
            if path.read_bytes() != source_bytes:
                raise AssertionError("Source-copy bytes changed")
            cls.module_paths.append(path)
        cls.a, cls.b = map(load_storage, cls.module_paths)

    def setUp(self):
        self.temp_case = tempfile.TemporaryDirectory(prefix="case_", dir=self.base)
        self.addCleanup(self.temp_case.cleanup)
        self.case = Path(self.temp_case.name)
        self.root = self.case / "draft-target"
        self.root.mkdir()
        self.children = []
        self.addCleanup(self.stop_children)

    def stop_children(self):
        for child in self.children:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=10)
            for stream in (child.stdin, child.stdout, child.stderr):
                if stream is not None:
                    stream.close()

    def start(self, action, module, target, expected):
        child = subprocess.Popen(
            [sys.executable, "-X", "utf8", "-B", str(TEST_FILE), "--worker", action, str(module), str(target)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", bufsize=1,
        )
        self.children.append(child)
        output = queue.Queue()
        thread = threading.Thread(target=lambda: output.put(child.stdout.readline()), daemon=True)
        thread.start()
        try:
            line = output.get(timeout=20).strip()
        except queue.Empty:
            child.kill()
            child.wait(timeout=10)
            self.fail("child did not reach lock checkpoint")
        if line != expected:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=10)
            self.fail(f"Unexpected checkpoint: {line!r}; stderr={child.stderr.read()!r}")
        return child

    def probe(self, module, root):
        result = subprocess.run(
            [sys.executable, "-X", "utf8", "-B", str(TEST_FILE), "--worker", "probe", str(module), str(root)],
            capture_output=True, text=True, encoding="utf-8", timeout=20,
        )
        return result.returncode, result.stdout.strip(), result.stderr

    def test_distinct_package_copies_contend_for_same_target(self):
        self.start("hold", self.module_paths[0], self.root, "ACQUIRED")
        code, out, err = self.probe(self.module_paths[1], self.root)
        self.assertEqual(code, 3, err)
        self.assertEqual(out, "BLOCKED:ANOTHER_PROGRAM_WRITER")

    def test_different_targets_can_run_concurrently(self):
        other = self.case / "different-draft"
        other.mkdir()
        self.start("hold", self.module_paths[0], self.root, "ACQUIRED")
        code, out, err = self.probe(self.module_paths[1], other)
        self.assertEqual((code, out), (0, "ACQUIRED"), err)

    def test_directory_junction_alias_contends_with_same_target(self):
        alias = self.case / "target-alias"
        result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(alias), str(self.root)],
                                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.addCleanup(lambda: os.rmdir(alias) if os.path.lexists(alias) else None)
        original, linked = self.root.stat(), alias.stat()
        self.assertEqual((original.st_dev, original.st_ino), (linked.st_dev, linked.st_ino))
        self.start("hold", self.module_paths[0], self.root, "ACQUIRED")
        code, out, err = self.probe(self.module_paths[1], alias)
        self.assertEqual(code, 3, err)
        self.assertEqual(out, "BLOCKED:ANOTHER_PROGRAM_WRITER")

    def test_hard_crash_releases_mutex_and_conditional_rollback_restores(self):
        target = self.root / "target.json"
        target.write_bytes(b"original test data")
        candidate = self.case / "candidate.json"
        candidate.write_bytes(b"replacement test data")
        transaction = self.case / "transaction"
        self.a["stage"](self.root, {"target.json": candidate}, transaction, binding="test-binding")
        worker = self.start("commit_wait_after_replace", self.module_paths[0], transaction, "REPLACED")
        self.assertEqual(target.read_bytes(), b"replacement test data")
        worker.kill()
        worker.wait(timeout=10)
        interrupted = json.loads((transaction / "transaction.json").read_text(encoding="utf-8"))
        self.assertEqual(interrupted["status"], "COMMITTING")
        self.assertEqual(interrupted["intent"], "target.json")
        recovered = self.b["rollback"](transaction)
        self.assertEqual(recovered["status"], "ROLLED_BACK")
        self.assertTrue(recovered["full_baseline_restored"])
        self.assertEqual(target.read_bytes(), b"original test data")
        code, out, err = self.probe(self.module_paths[1], self.root)
        self.assertEqual((code, out), (0, "ACQUIRED"), err)

    def test_exception_releases_lock_for_other_package(self):
        with self.assertRaisesRegex(RuntimeError, "intentional"):
            with self.a["writer_lock"](self.root):
                raise RuntimeError("intentional")
        code, out, err = self.probe(self.module_paths[1], self.root)
        self.assertEqual((code, out), (0, "ACQUIRED"), err)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--worker":
        raise SystemExit(child_main(sys.argv[2:]))
    unittest.main(verbosity=2)
