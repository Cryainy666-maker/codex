import json
import shutil
import tempfile
import unittest
from pathlib import Path
from test_pilot import repair_fixture_args
from unittest.mock import patch

from test_pilot import pilot


class ProjectRelocationTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.book = self.base / "原书"
        self.book.mkdir()
        self.source = self.book / "台本.md"
        self.source.write_text("第一场", encoding="utf8")
        self.state_dir = self.book / "状态"
        self.parser = pilot.cli()

    def call(self, root, op, *args):
        return pilot.run(self.parser.parse_args(
            [op, "--project", str(root), *repair_fixture_args(root, op, args, self.base)]))

    def init(self, *extra):
        return self.call(self.state_dir, "init", "--workspace-root", self.book,
                         "--title", "例", "--entry", "script", "--goal", "text",
                         "--source", self.source, *extra)

    def test_copy_uses_its_own_file_and_keeps_external_refs(self):
        external = self.base / "公用附件.md"
        external.write_text("附件", encoding="utf8")
        original = self.init("--source", external)
        copy = shutil.copytree(self.book, self.base / "交给剪辑")
        duplicate = copy / "状态"
        disk = duplicate / pilot.STATE
        before = disk.read_bytes()
        stored = json.loads(before)["items"]["source"]["files"]
        self.assertEqual(stored[0]["project_path"], "台本.md")
        self.assertEqual(stored[1]["path"], str(external))
        self.source.unlink()
        status = self.call(duplicate, "status")
        self.assertEqual(status["workspace_root"], str(copy))
        self.assertEqual(status["external_sources"], [str(external)])
        source = status["items"]["source"]
        self.assertEqual(source["state"], "approved")
        self.assertEqual(source["stamp"], original["items"]["source"]["stamp"])
        self.assertEqual(source["file"], str(copy / "台本.md"))
        self.source.write_text("第一场", encoding="utf8")
        (copy / "台本.md").write_text("第二场", encoding="utf8")
        stale = self.call(duplicate, "status")["items"]["source"]
        self.assertEqual(stale["state"], "stale")
        self.assertEqual(stale["changed_files"], [str(copy / "台本.md")])
        self.assertEqual(self.call(self.state_dir, "status")["items"]["source"]["state"], "approved")
        self.assertEqual(disk.read_bytes(), before)
        external.unlink()
        self.assertIn(str(external), self.call(duplicate, "status")["items"]["source"]["changed_files"])

    def test_default_state_workspace_survives_rename_and_write(self):
        self.call(self.book, "init", "--title", "例", "--entry", "script", "--goal", "text",
                  "--source", self.source)
        moved = self.book.rename(self.base / "新书名")
        self.call(moved, "quality", "--source-resolution", "720P")
        state = self.call(moved, "status")
        self.assertEqual(state["items"]["source"]["state"], "approved")
        self.assertEqual(state["items"]["source"]["file"], str(moved / self.source.name))
        archived = json.loads((moved / pilot.STATE).read_bytes())
        self.assertEqual(archived["items"]["source"]["files"][0]["project_path"], "台本.md")
        self.assertEqual(archived["history"][0]["previous_workspace"], str(self.book))

    def legacy_state(self):
        self.init()
        state = pilot.read(self.state_dir)
        state["schema"] = pilot.LEGACY_SCHEMA
        del state["workspace"]
        old = self.state_dir / pilot.STATE
        raw = (json.dumps(state, ensure_ascii=False, indent=2) + "\n").replace("\n", "\r\n")
        old.write_bytes(raw.encode("utf-8-sig"))
        return old

    def test_legacy_copy_needs_explicit_original_workspace(self):
        old = self.legacy_state()
        copy = shutil.copytree(self.book, self.base / "新版")
        root = copy / "状态"
        (copy / "台本.md").write_text("副本已改", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "bind-root"):
            self.call(root, "status")
        self.assertEqual((root / pilot.STATE).read_bytes(), old.read_bytes())
        status = self.call(root, "bind-root", "--from", self.book, "--workspace-root", copy)
        self.assertEqual(status["items"]["source"]["state"], "stale")
        self.assertEqual(self.call(root, "status"), status)
        self.assertEqual(json.loads(old.read_bytes())["schema"], pilot.LEGACY_SCHEMA)
        self.assertEqual((root / pilot.LEGACY_BACKUP).read_bytes(), old.read_bytes())

    def test_conflicting_legacy_backup_and_failed_validation_preserve_original(self):
        active = self.legacy_state()
        original = active.read_bytes()
        backup = self.state_dir / pilot.LEGACY_BACKUP
        with self.assertRaisesRegex(ValueError, "绝对路径"):
            self.call(self.state_dir, "bind-root", "--from", "relative")
        self.assertFalse(backup.exists())
        backup.write_bytes(b"different prior backup")
        with self.assertRaisesRegex(ValueError, "同名旧版备份"):
            self.call(self.state_dir, "bind-root", "--from", self.book, "--workspace-root", self.book)
        self.assertEqual(active.read_bytes(), original)
        self.assertEqual(backup.read_bytes(), b"different prior backup")

    def test_failed_publication_can_retry_using_byte_identical_legacy_backup(self):
        active = self.legacy_state()
        original = active.read_bytes()
        backup = self.state_dir / pilot.LEGACY_BACKUP
        params = ("bind-root", "--from", self.book, "--workspace-root", self.book)
        with patch.object(pilot.os, "replace", side_effect=OSError("publish failed")):
            with self.assertRaisesRegex(OSError, "publish failed"):
                self.call(self.state_dir, *params)
        self.assertEqual(active.read_bytes(), original)
        self.assertEqual(backup.read_bytes(), original)
        prior_mtime = backup.stat().st_mtime_ns
        status = self.call(self.state_dir, *params)
        self.assertEqual(status["items"]["source"]["state"], "approved")
        self.assertEqual(json.loads(active.read_bytes())["schema"], pilot.SCHEMA)
        self.assertEqual(backup.read_bytes(), original)
        self.assertEqual(backup.stat().st_mtime_ns, prior_mtime)

    def test_embedded_receipt_keeps_evidence_and_requires_resubmission(self):
        self.init()
        material = self.book / "人物表.txt"
        material.write_text("人物及服装", encoding="utf8")
        record = self.call(self.state_dir, "submit", "--item", "assets", "--file", material, "--author", "美术")
        evidence = self.book / "原核对.json"
        payload = json.dumps({"source": str(self.source)}).encode()
        evidence.write_bytes(payload)
        self.call(self.state_dir, "review", "--item", "assets", "--role", "continuity", "--reviewer", "场记",
                  "--stamp", record["stamp"], "--note", "第1场｜红衣｜红衣配灰靴｜保留", "--evidence", evidence)
        copy = shutil.copytree(self.book, self.base / "接收")
        root = copy / "状态"
        stale = self.call(root, "status")["items"]["assets"]
        self.assertEqual(stale["state"], "stale")
        self.assertEqual((copy / evidence.name).read_bytes(), payload)
        params = ("--item", "assets", "--file", copy / material.name, "--author", "美术")
        with self.assertRaisesRegex(ValueError, "replace"):
            self.call(root, "submit", *params)
        fresh = self.call(root, "submit", *params, "--replace", record["stamp"])
        self.assertNotEqual(fresh["stamp"], record["stamp"])
        self.assertEqual(fresh["state"], "awaiting_review")
        self.assertEqual(self.call(self.state_dir, "status")["items"]["assets"]["state"], "approved")

    def test_rejects_state_reference_escaping_the_workspace(self):
        self.init()
        path = self.state_dir / pilot.STATE
        payload = json.loads(path.read_bytes())
        payload["items"]["source"]["files"][0]["project_path"] = "../外部文件"
        path.write_text(json.dumps(payload), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "相对引用"):
            self.call(self.state_dir, "status")
