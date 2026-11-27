"""Exercise the GUI copy guard with synthetic folders only."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


TOOL = Path(__file__).resolve().parents[1] / "tools" / "verify_gui_copy.py"


class GuiCopyGuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=os.environ.get("PORTABLE_QA_ROOT"))
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.drafts = self.root / "草稿 根"
        self.source = self.drafts / "原稿"
        self.copy = self.drafts / "原稿-副本"
        self.source.mkdir(parents=True)
        (self.source / "draft_content.json").write_bytes(b"source")
        (self.source / "draft_meta_info.json").write_bytes(b"metadata")
        timeline = self.source / "Timelines" / "timeline-1"
        timeline.mkdir(parents=True)
        (timeline / "draft_content.json").write_bytes(b"timeline")
        (self.source / "Timelines" / "project.json").write_text(json.dumps({"id": "project-1", "main_timeline_id": "timeline-1", "timelines": [{"id": "timeline-1"}]}), encoding="utf-8")
        self.before = self.root / "before.json"
        code, result = self.run_tool("snapshot", "--source", self.source, "--report", self.before)
        self.assertEqual((code, result["status"]), (0, "SOURCE_BEFORE_COPY_RECORDED"))
        self.before_sha = result["report_sha256"]
        shutil.copytree(self.source, self.copy)
        self.report = self.root / "baseline.json"
        self.report_sha = ""

    def run_tool(self, *args):
        result = subprocess.run([sys.executable, "-X", "utf8", "-B", str(TOOL), *map(str, args)],
                                capture_output=True, text=True, encoding="utf-8", timeout=30)
        return result.returncode, json.loads(result.stdout)

    def check(self, report=None, copy=None):
        code, result = self.run_tool("check", "--baseline", self.before, "--baseline-sha256", self.before_sha,
                                     "--copy", copy or self.copy, "--report", report or self.report)
        if code == 0:
            self.report_sha = result["report_sha256"]
        return code, result

    def verify(self):
        return self.run_tool("verify", "--report", self.report, "--report-sha256", self.report_sha)

    def test_copy_can_change_while_source_stays_unchanged(self):
        code, result = self.check()
        self.assertEqual((code, result["status"]), (0, "FILES_ISOLATED_IDS_MATCH_LINEAGE_UNVERIFIED"))
        (self.copy / "draft_content.json").write_bytes(b"edited copy")
        (self.copy / "extra").write_bytes(b"new file")
        code, result = self.verify()
        self.assertEqual((code, result["status"]), (0, "SOURCE_UNCHANGED_FILES_ISOLATED_LINEAGE_UNVERIFIED"))

    def test_source_content_change_is_rejected(self):
        self.assertEqual(self.check()[0], 0)
        (self.source / "draft_content.json").write_bytes(b"changed")
        code, result = self.verify()
        self.assertNotEqual(code, 0)
        self.assertIn("SOURCE_OR_ROOT_CHANGED", result["error"])

    def test_source_change_during_copy_is_rejected(self):
        (self.source / "draft_content.json").write_bytes(b"changed during copy")
        code, result = self.check()
        self.assertNotEqual(code, 0)
        self.assertIn("SOURCE_CHANGED_SINCE_BEFORE_COPY", result["error"])
        self.assertFalse(self.report.exists())

    def test_added_and_removed_source_files_are_rejected(self):
        self.assertEqual(self.check()[0], 0)
        (self.source / "extra").write_bytes(b"added")
        self.assertNotEqual(self.verify()[0], 0)
        (self.source / "extra").unlink()
        (self.source / "draft_content.json").unlink()
        self.assertNotEqual(self.verify()[0], 0)

    def test_shared_hardlink_fails_without_creating_report(self):
        target = self.copy / "draft_content.json"
        target.unlink()
        try:
            os.link(self.source / "draft_content.json", target)
        except OSError as exc:
            self.skipTest(f"Hardlinks unavailable in the test filesystem: {exc}")
        code, result = self.check()
        self.assertNotEqual(code, 0)
        self.assertIn("HARDLINK_PRESENT", result["error"])
        self.assertFalse(self.report.exists())

    def test_same_and_nested_roots_are_rejected(self):
        self.assertNotEqual(self.check(copy=self.source)[0], 0)
        nested = self.source / "Timelines"
        self.assertNotEqual(self.check(copy=nested)[0], 0)
        self.assertFalse(self.report.exists())

    def test_unrelated_or_different_project_is_rejected(self):
        other = self.drafts / "unrelated"
        other.mkdir()
        (other / "random.txt").write_text("not a draft", encoding="utf-8")
        code, result = self.check(copy=other)
        self.assertNotEqual(code, 0)
        self.assertIn("DRAFT_STRUCTURE_MISSING", result["error"])
        project = self.copy / "Timelines" / "project.json"
        value = json.loads(project.read_text(encoding="utf-8"))
        value["id"] = "other-project"
        project.write_text(json.dumps(value), encoding="utf-8")
        code, result = self.check()
        self.assertNotEqual(code, 0)
        self.assertIn("COPY_IDENTITY_MISMATCH", result["error"])

    def test_same_ids_do_not_prove_copy_lineage(self):
        (self.copy / "draft_content.json").write_bytes(b"same IDs but other content")
        code, result = self.check()
        self.assertEqual(code, 0)
        self.assertEqual(result["status"], "FILES_ISOLATED_IDS_MATCH_LINEAGE_UNVERIFIED")

    def test_duplicate_keys_and_invalid_numbers_are_rejected(self):
        project = self.copy / "Timelines" / "project.json"
        invalid = (
            '{"id":"project-1","id":"project-1","main_timeline_id":"timeline-1","timelines":[{"id":"timeline-1"}]}',
            '{"id":"project-1","main_timeline_id":"timeline-1","timelines":[{"id":"timeline-1","id":"timeline-1"}]}',
            '{"id":"project-1","main_timeline_id":"timeline-1","timelines":[{"id":"timeline-1"}],"x":NaN}',
        )
        for text in invalid:
            project.write_text(text, encoding="utf-8")
            code, result = self.check()
            self.assertNotEqual(code, 0)
            self.assertIn("JSON_", result["error"])
        source_project = self.source / "Timelines" / "project.json"
        source_project.write_text(invalid[0], encoding="utf-8")
        code, result = self.run_tool("snapshot", "--source", self.source, "--report", self.root / "bad.json")
        self.assertNotEqual(code, 0)
        self.assertIn("JSON_DUPLICATE_KEY", result["error"])

    def test_blank_project_and_case_insensitive_timeline_duplicates_fail(self):
        project = self.copy / "Timelines" / "project.json"
        value = json.loads(project.read_text(encoding="utf-8"))
        value["id"] = "   "
        project.write_text(json.dumps(value), encoding="utf-8")
        self.assertNotEqual(self.check()[0], 0)
        value["id"] = "project-1"
        value["timelines"].append({"id": "TIMELINE-1"})
        project.write_text(json.dumps(value), encoding="utf-8")
        code, result = self.check()
        self.assertNotEqual(code, 0)
        self.assertIn("DRAFT_MAIN_TIMELINE_INVALID", result["error"])

    def test_report_inside_skill_package_is_rejected(self):
        forbidden = TOOL.parent / "gui_test_should_never_create.json"
        self.assertFalse(forbidden.exists())
        code, result = self.check(report=forbidden)
        self.assertNotEqual(code, 0)
        self.assertIn("REPORT_MUST_BE_OUTSIDE_DRAFT_ROOTS", result["error"])
        self.assertFalse(forbidden.exists())

    def test_report_inside_draft_root_and_existing_report_are_rejected(self):
        inside = self.drafts / "baseline.json"
        self.assertNotEqual(self.check(report=inside)[0], 0)
        self.assertFalse(inside.exists())
        self.assertEqual(self.check()[0], 0)
        previous = self.report.read_bytes()
        self.assertNotEqual(self.check()[0], 0)
        self.assertEqual(self.report.read_bytes(), previous)

    def test_missing_empty_invalid_or_wrong_sha_is_rejected(self):
        missing = subprocess.run([sys.executable, "-X", "utf8", "-B", str(TOOL), "check", "--baseline", str(self.before),
                                  "--copy", str(self.copy), "--report", str(self.report)], capture_output=True, timeout=30)
        self.assertNotEqual(missing.returncode, 0)
        for sha in ("", "null", "123", "0" * 64):
            code, result = self.run_tool("check", "--baseline", self.before, "--baseline-sha256", sha,
                                         "--copy", self.copy, "--report", self.report)
            self.assertNotEqual(code, 0)
            self.assertIn("REPORT_SHA256_", result["error"])
            self.assertFalse(self.report.exists())

    def test_baseline_or_check_report_tampering_is_rejected(self):
        original = self.before.read_bytes()
        self.before.write_bytes(original + b" ")
        code, result = self.check()
        self.assertNotEqual(code, 0)
        self.assertIn("REPORT_SHA256_MISMATCH", result["error"])
        self.before.write_bytes(original)
        self.assertEqual(self.check()[0], 0)
        self.report.write_bytes(self.report.read_bytes() + b" ")
        code, result = self.verify()
        self.assertNotEqual(code, 0)
        self.assertIn("REPORT_SHA256_MISMATCH", result["error"])

    def test_pre_copy_evidence_must_remain_available_after_check(self):
        self.assertEqual(self.check()[0], 0)
        original = self.before.read_bytes()
        self.before.write_bytes(original + b" ")
        code, result = self.verify()
        self.assertNotEqual(code, 0)
        self.assertIn("REPORT_SHA256_MISMATCH", result["error"])
        self.before.unlink()
        code, result = self.verify()
        self.assertNotEqual(code, 0)
        self.assertEqual(result["status"], "FAILED")

    def test_symlink_in_copy_is_rejected_when_supported(self):
        link = self.copy / "link"
        try:
            os.symlink(self.source / "draft_content.json", link)
        except OSError as exc:
            self.skipTest(f"Symlinks unavailable in the test filesystem: {exc}")
        code, result = self.check()
        self.assertNotEqual(code, 0)
        self.assertIn("REPARSE_OR_SYMLINK", result["error"])

    def test_document_keeps_copy_isolation_before_opening(self):
        guide = TOOL.parents[1] / "references" / "backend-117.md"
        text = guide.read_text(encoding="utf-8")
        before = text.index("SOURCE_BEFORE_COPY_RECORDED")
        keep_closed = text.index("此时暂不打开副本")
        isolation = text.index("FILES_ISOLATED_IDS_MATCH_LINEAGE_UNVERIFIED")
        open_after = text.index("完成副本范围和后台写入验证后才打开副本")
        self.assertLess(before, keep_closed)
        self.assertLess(keep_closed, isolation)
        self.assertLess(isolation, open_after)
        for term in ("原稿不在可写范围", "重新读取实际基线", "可编辑音量关键帧", "--baseline-sha256", "--report-sha256"):
            self.assertIn(term, text)


if __name__ == "__main__":
    unittest.main()
