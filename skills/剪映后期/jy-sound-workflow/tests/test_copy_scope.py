"""Synthetic-only checks; never enumerate or open a real Jianying draft."""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
MODULE_SOURCE, HELPER_SOURCE = HERE / "copy_scope.py", HERE / "verify_gui_copy.py"
if not (MODULE_SOURCE.is_file() and HELPER_SOURCE.is_file()):
    for package_root in HERE.parents:
        candidate = package_root / "runtime" / "jy-batch-sound" / "v1" / "jybatch" / "copy_scope.py"
        helper = package_root / "tools" / "verify_gui_copy.py"
        if candidate.is_file() and helper.is_file():
            MODULE_SOURCE, HELPER_SOURCE = candidate, helper
            break
    else:
        raise RuntimeError("copy_scope.py and the fixed verification helper are required")


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CopyScopeTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="合成副本 空格_", dir=HERE)
        self.base = Path(self.temporary.name)
        self.package = self.base / "package"
        module_dir = self.package / "runtime" / "jy-batch-sound" / "v1" / "jybatch"
        module_dir.mkdir(parents=True)
        (self.package / "tools").mkdir()
        shutil.copyfile(MODULE_SOURCE, module_dir / "copy_scope.py")
        self.helper_path = self.package / "tools" / "verify_gui_copy.py"
        shutil.copyfile(HELPER_SOURCE, self.helper_path)
        (module_dir / "storage.py").write_text("class BatchError(RuntimeError):\n    pass\n", encoding="utf-8")
        self.module_prefix = "copy_scope_fixture_" + self.base.name.rsplit("_", 1)[-1]
        package_module = types.ModuleType(self.module_prefix)
        package_module.__path__ = [str(module_dir)]
        sys.modules[self.module_prefix] = package_module
        spec = importlib.util.spec_from_file_location(self.module_prefix + ".copy_scope", module_dir / "copy_scope.py")
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.helper, _, _ = self.module._load_helper()
        self.source, self.target = self.base / "drafts" / "source", self.base / "drafts" / "copy"
        (self.source / "Timelines" / "timeline-1").mkdir(parents=True)
        (self.source / "draft_content.json").write_bytes(b"synthetic-encrypted-placeholder")
        (self.source / "draft_meta_info.json").write_bytes(b"synthetic-meta-placeholder")
        (self.source / "Timelines" / "timeline-1" / "draft_content.json").write_bytes(b"synthetic-encrypted-placeholder")
        write_json(self.source / "Timelines" / "project.json", {
            "id": "synthetic-project", "main_timeline_id": "timeline-1", "timelines": [{"id": "timeline-1"}]})
        shutil.copytree(self.source, self.target)
        self.evidence = self.base / "evidence"
        self.evidence.mkdir()
        current = self.helper.inspect(self.source, self.target)
        self.before_path = self.evidence / "before.json"
        before = {"schema": 1, "stage": "SOURCE_BEFORE_COPY", **{
            key: current[key] for key in self.module._BASELINE_KEYS}}
        self.before_sha = write_json(self.before_path, before)
        self.report_path = self.evidence / "copy-report.json"
        self.report = {"schema": 1, "stage": "COPY_CHECK", **current,
                       "source_before_report": str(self.before_path), "source_before_sha256": self.before_sha}
        report_sha = write_json(self.report_path, self.report)
        self.lineage_path = self.evidence / "lineage.json"
        self.lineage = {"kind": "native_copy_confirmation", "method": "jianying_home_copy",
                        "source_root": str(self.source), "target_root": str(self.target),
                        "source": "Synthetic fixture; no real user draft involved.",
                        "user_quote": "Synthetic test quote: I confirm the native copy."}
        lineage_sha = write_json(self.lineage_path, self.lineage)
        self.plan = {"project": {"id": "synthetic-project"}}
        self.runtime = {"copy_scope": {"kind": "native_registered_copy_v1", "lineage_confirmed": True,
                                      "copy_report": {"path": str(self.report_path), "sha256": report_sha},
                                      "lineage_evidence": {"path": str(self.lineage_path), "sha256": lineage_sha}}}

    def tearDown(self):
        for name in list(sys.modules):
            if name == self.module_prefix or name.startswith(self.module_prefix + "."):
                del sys.modules[name]
        self.temporary.cleanup()

    def run_check(self, **kwargs):
        return self.module.require_copy_scope(kwargs.get("plan", self.plan),
                                              kwargs.get("runtime", self.runtime),
                                              kwargs.get("root", self.target))

    def reject(self, **kwargs):
        with self.assertRaises(self.module.BatchError):
            self.run_check(**kwargs)

    def update_report(self):
        self.runtime["copy_scope"]["copy_report"]["sha256"] = write_json(self.report_path, self.report)

    def update_lineage(self):
        self.runtime["copy_scope"]["lineage_evidence"]["sha256"] = write_json(self.lineage_path, self.lineage)

    def test_valid_scope_returns_four_frozen_references_and_source_guard(self):
        source_before, _ = self.helper.scan(self.source, True)
        copy_before, _ = self.helper.scan(self.target, True)
        result = self.run_check()
        self.assertEqual(result["copy_root"], str(self.target))
        self.assertEqual(result["protected_source"]["files_sha256"], source_before)
        self.assertEqual(len(result["inputs"]), 4)
        self.assertEqual(result["inputs"][str(self.helper_path)], self.module.HELPER_SHA256)
        self.assertEqual(self.helper.scan(self.source, True)[0], source_before)
        self.assertEqual(self.helper.scan(self.target, True)[0], copy_before)

    def test_copy_content_updates_allowed_without_claiming_reopen(self):
        (self.target / "draft_content.json").write_bytes(b"synthetic-updated-copy-only")
        result = self.run_check()
        self.assertNotIn("reopened", result)
        self.assertEqual(result["protected_source"]["files_sha256"], self.report["source_files_sha256"])

    def test_copy_file_addition_allowed(self):
        (self.target / "new-synthetic-attachment.json").write_text("{}", encoding="utf-8")
        self.run_check()

    def test_missing_null_and_wrong_scope_types(self):
        for value in (None, [], "copy", 1, False):
            with self.subTest(value=value):
                self.reject(runtime={"copy_scope": value})
        self.reject(runtime={})

    def test_plan_and_runtime_must_be_objects(self):
        for value in (None, [], "", 1):
            with self.subTest(value=value):
                self.reject(plan=value)
                self.reject(runtime=value)

    def test_scope_kind_and_confirmation_are_strict(self):
        for key, values in (("kind", [None, "native_registered_copy_v2", 1]),
                            ("lineage_confirmed", [None, False, 1, "true"])):
            for value in values:
                runtime = copy.deepcopy(self.runtime)
                runtime["copy_scope"][key] = value
                with self.subTest(key=key, value=value):
                    self.reject(runtime=runtime)

    def test_references_must_be_objects(self):
        for key in ("copy_report", "lineage_evidence"):
            for value in (None, [], "", 1):
                runtime = copy.deepcopy(self.runtime)
                runtime["copy_scope"][key] = value
                with self.subTest(key=key, value=value):
                    self.reject(runtime=runtime)

    def test_report_sha_null_missing_wrong_type_bad_hash_and_correct_hash(self):
        for key in ("copy_report", "lineage_evidence"):
            for value in (None, 1, [], "", "not-a-hash", "0" * 64):
                runtime = copy.deepcopy(self.runtime)
                runtime["copy_scope"][key]["sha256"] = value
                with self.subTest(key=key, value=value):
                    self.reject(runtime=runtime)
            runtime = copy.deepcopy(self.runtime)
            del runtime["copy_scope"][key]["sha256"]
            self.reject(runtime=runtime)
        self.run_check()

    def test_reference_paths_invalid(self):
        for key in ("copy_report", "lineage_evidence"):
            for value in (None, 1, [], "", "relative.json"):
                runtime = copy.deepcopy(self.runtime)
                runtime["copy_scope"][key]["path"] = value
                with self.subTest(key=key, value=value):
                    self.reject(runtime=runtime)

    def test_root_must_be_exact_copy_not_source_parent_child_or_sibling(self):
        sibling = self.target.parent / "other"
        sibling.mkdir()
        for root in (self.source, self.target.parent, self.target / "Timelines", sibling,
                     self.target / "draft_content.json", None, "copy"):
            with self.subTest(root=root):
                self.reject(root=root)

    def test_report_content_changed_without_hash_update(self):
        self.report_path.write_bytes(self.report_path.read_bytes() + b" ")
        self.reject()

    def test_report_schema_and_stage_strict(self):
        original = copy.deepcopy(self.report)
        for key, value in (("schema", True), ("schema", None), ("schema", "1"), ("stage", "SOURCE_BEFORE_COPY")):
            self.report = copy.deepcopy(original)
            self.report[key] = value
            self.update_report()
            with self.subTest(key=key, value=value):
                self.reject()

    def test_source_before_hash_required_and_bound(self):
        original = copy.deepcopy(self.report)
        for value in (None, 1, [], "", "0" * 64):
            self.report = copy.deepcopy(original)
            self.report["source_before_sha256"] = value
            self.update_report()
            with self.subTest(value=value):
                self.reject()

    def test_source_before_wrong_stage_even_with_correct_hash(self):
        before = json.loads(self.before_path.read_text(encoding="utf-8"))
        before["stage"] = "COPY_CHECK"
        self.report["source_before_sha256"] = write_json(self.before_path, before)
        self.update_report()
        self.reject()

    def test_copy_report_required_fields_missing_null_wrong_type(self):
        original = copy.deepcopy(self.report)
        for key in ("source", "copy", "source_root_id", "copy_root_id", "source_files_sha256",
                    "project_identity", "source_before_report", "source_before_sha256"):
            for value in (None, 1):
                self.report = copy.deepcopy(original)
                self.report[key] = value
                self.update_report()
                with self.subTest(key=key, value=value):
                    self.reject()
            self.report = copy.deepcopy(original)
            del self.report[key]
            self.update_report()
            with self.subTest(key=key, missing=True):
                self.reject()

    def test_baselines_cannot_disagree_even_with_correct_hashes(self):
        before = json.loads(self.before_path.read_text(encoding="utf-8"))
        before["source_files_sha256"]["draft_content.json"] = "0" * 64
        self.report["source_before_sha256"] = write_json(self.before_path, before)
        self.update_report()
        self.reject()

    def test_source_content_change_rejected(self):
        (self.source / "draft_content.json").write_bytes(b"synthetic-source-change")
        self.reject()

    def test_source_file_addition_rejected(self):
        (self.source / "unexpected.txt").write_text("change", encoding="utf-8")
        self.reject()

    def test_source_file_deletion_rejected(self):
        (self.source / "draft_meta_info.json").unlink()
        self.reject()

    def test_source_directory_replacement_rejected(self):
        saved = self.source.with_name("source-saved")
        self.source.rename(saved)
        shutil.copytree(saved, self.source)
        self.reject()

    def test_copy_directory_replacement_rejected(self):
        saved = self.target.with_name("copy-saved")
        self.target.rename(saved)
        shutil.copytree(saved, self.target)
        self.reject()

    def test_root_id_null_wrong_type_and_bool_rejected(self):
        original = copy.deepcopy(self.report)
        for key in ("source_root_id", "copy_root_id"):
            for value in (None, [], "identity", [1, True], [True, 1], [1, 0]):
                self.report = copy.deepcopy(original)
                self.report[key] = value
                self.update_report()
                with self.subTest(key=key, value=value):
                    self.reject()

    def test_plan_project_id_required_and_exact(self):
        for plan in ({}, {"project": None}, {"project": []}, {"project": {}},
                     {"project": {"id": None}}, {"project": {"id": 1}},
                     {"project": {"id": ""}}, {"project": {"id": "another-project"}}):
            with self.subTest(plan=plan):
                self.reject(plan=plan)

    def test_copy_project_identity_change_rejected(self):
        project_path = self.target / "Timelines" / "project.json"
        project = json.loads(project_path.read_text(encoding="utf-8"))
        project["id"] = "changed-project"
        write_json(project_path, project)
        self.reject()

    def test_lineage_same_ids_do_not_replace_confirmation(self):
        runtime = copy.deepcopy(self.runtime)
        del runtime["copy_scope"]["lineage_confirmed"]
        self.reject(runtime=runtime)
        del runtime["copy_scope"]["lineage_evidence"]
        self.reject(runtime=runtime)

    def test_lineage_kind_method_and_human_evidence_required(self):
        original = copy.deepcopy(self.lineage)
        for key, value in (("kind", "ids_match"), ("method", "filesystem_copy"),
                           ("source", None), ("source", " "), ("source", {}),
                           ("user_quote", None), ("user_quote", ""), ("user_quote", 1)):
            self.lineage = copy.deepcopy(original)
            self.lineage[key] = value
            self.update_lineage()
            with self.subTest(key=key, value=value):
                self.reject()

    def test_lineage_roots_must_match(self):
        self.lineage["source_root"] = str(self.target)
        self.update_lineage()
        self.reject()

    def test_missing_lineage_fields_rejected(self):
        original = copy.deepcopy(self.lineage)
        for key in original:
            self.lineage = copy.deepcopy(original)
            del self.lineage[key]
            self.update_lineage()
            with self.subTest(key=key):
                self.reject()

    def test_lineage_report_must_be_separate_frozen_evidence(self):
        self.report.update({**self.lineage, "source": str(self.source)})
        self.update_report()
        self.runtime["copy_scope"]["lineage_evidence"] = dict(self.runtime["copy_scope"]["copy_report"])
        with self.assertRaisesRegex(self.module.BatchError, "COPY_SCOPE_EVIDENCE_PATHS_NOT_DISTINCT"):
            self.run_check()

    def test_hardlinked_copy_file_rejected(self):
        target = self.target / "draft_content.json"
        target.unlink()
        os.link(self.source / "draft_content.json", target)
        self.reject()

    def test_symlink_root_alias_rejected(self):
        alias = self.base / "alias-copy"
        try:
            alias.symlink_to(self.target, target_is_directory=True)
        except OSError as exc:
            self.skipTest("OS does not allow synthetic symlink: " + str(exc))
        self.reject(root=alias)

    def test_helper_changed_rejected_before_execution(self):
        self.helper_path.write_bytes(self.helper_path.read_bytes() + b"\nraise RuntimeError('must not execute')\n")
        self.reject()

    def test_duplicate_json_key_rejected_with_matching_hash(self):
        data = self.report_path.read_bytes()
        data = b'{"schema":1,' + data[1:]
        self.report_path.write_bytes(data)
        self.runtime["copy_scope"]["copy_report"]["sha256"] = hashlib.sha256(data).hexdigest()
        self.reject()

    def test_report_changed_during_inspection_rejected(self):
        helper, helper_path, helper_id = self.module._load_helper()
        inspect = helper.inspect
        def mutate_after_inspect(source, target):
            result = inspect(source, target)
            self.lineage_path.write_bytes(self.lineage_path.read_bytes() + b" ")
            return result
        helper.inspect = mutate_after_inspect
        with patch.object(self.module, "_load_helper", return_value=(helper, helper_path, helper_id)):
            self.reject()


if __name__ == "__main__":
    unittest.main(verbosity=2)
