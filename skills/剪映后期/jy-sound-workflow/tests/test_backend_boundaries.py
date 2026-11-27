"""Synthetic path/layout checks; execute the deployed core functions unchanged."""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

import test_copy_scope as scope_fixture


HERE = Path(__file__).resolve().parent
ENGINE_SOURCE = None
for candidate in [*(parent / "runtime/jy-batch-sound/v1/jybatch/engine.py" for parent in HERE.parents),
                  HERE.parent / "backend_117_share/jy-sound-workflow/runtime/jy-batch-sound/v1/jybatch/engine.py"]:
    if candidate.is_file():
        ENGINE_SOURCE = candidate
        break
if ENGINE_SOURCE is None:
    raise RuntimeError("Current share package engine.py is required")


def import_file(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class BackendBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.fixture = scope_fixture.CopyScopeTests(methodName="runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.base, self.source, self.target = self.fixture.base, self.fixture.source, self.fixture.target
        self.error = self.fixture.module.BatchError
        prefix = self.fixture.module_prefix
        storage = import_file(prefix + ".storage", ENGINE_SOURCE.with_name("storage.py"))
        codec = import_file(prefix + ".codec", ENGINE_SOURCE.with_name("codec.py"))
        names = {"checked_work_directory", "required_mirrors", "checked_inputs", "required_text", "sound_scope_inputs"}
        tree = ast.parse(ENGINE_SOURCE.read_text(encoding="utf-8-sig"))
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
        self.assertEqual({node.name for node in functions}, names)
        self.namespace = {"Path": Path, "BatchError": self.error,
                          "reparse": storage.reparse, "inside": storage.inside,
                          "load": storage.load, "digest": storage.digest,
                          "codec": codec, "require_copy_scope": self.fixture.module.require_copy_scope}
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(ENGINE_SOURCE), "exec"), self.namespace)
        self.proof = self.fixture.run_check()
        self.work = self.base / "separate-work" / "new-run"
        self.profile = {"native_layout_profile": "jianying_11_7_current4"}
        self.current = ["draft_content.json", "template-2.tmp",
                        "Timelines/timeline-1/draft_content.json", "Timelines/timeline-1/template-2.tmp"]
        for relative in self.current:
            (self.target / relative).write_text(json.dumps({"id": "timeline-1", "fixture": "synthetic only"}),
                                                encoding="utf-8")

    def check_work(self, path):
        return self.namespace["checked_work_directory"](path, self.target, self.proof)

    def mirrors(self):
        return self.namespace["required_mirrors"](self.target, "timeline-1", self.profile, self.work)

    def junction(self, target, name):
        alias = self.base / name
        if os.name == "nt":
            result = subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(alias), str(target)],
                                    capture_output=True, check=False,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
            def remove_junction():
                try:
                    alias.rmdir()
                except FileNotFoundError:
                    pass
            self.addCleanup(remove_junction)
        else:
            alias.symlink_to(target, target_is_directory=True)
            self.addCleanup(lambda: alias.unlink() if alias.is_symlink() else None)
        return alias

    def test_work_rejects_source_and_copy_equal_parent_and_child_without_creation(self):
        before = self.fixture.helper.scan(self.source, True)[0]
        for draft in (self.source, self.target):
            for path in (draft, draft.parent, draft / "must-not-create" / "run"):
                with self.subTest(path=str(path)), self.assertRaisesRegex(
                        self.error, "RUN_MUST_BE_SEPARATE_FROM_SOURCE_AND_COPY"):
                    self.check_work(path)
                self.assertFalse((draft / "must-not-create").exists())
        self.assertEqual(self.fixture.helper.scan(self.source, True)[0], before)

    def test_valid_work_returns_new_path_without_creating_it(self):
        self.assertEqual(self.check_work(self.work), self.work)
        self.assertFalse(self.work.exists())
        self.assertFalse(self.work.parent.exists())

    def test_valid_existing_work_does_not_change_files(self):
        self.work.mkdir(parents=True)
        record = self.work / "retained.txt"
        record.write_bytes(b"synthetic retained work file")
        before = hashlib.sha256(record.read_bytes()).hexdigest()
        self.assertEqual(self.check_work(self.work), self.work)
        self.assertEqual(hashlib.sha256(record.read_bytes()).hexdigest(), before)

    def test_work_rejects_junction_to_original_and_copy_before_creation(self):
        for index, draft in enumerate((self.source, self.target)):
            alias = self.junction(draft, "draft-alias-" + str(index))
            with self.subTest(draft=str(draft)), self.assertRaisesRegex(
                    self.error, "WORK_DIRECTORY_REPARSE_REJECTED"):
                self.check_work(alias / "must-not-create" / "run")
            self.assertFalse((draft / "must-not-create").exists())

    def test_work_rejects_junction_to_external_work_too(self):
        external = self.base / "ordinary-external"
        external.mkdir()
        alias = self.junction(external, "external-work-alias")
        with self.assertRaisesRegex(self.error, "WORK_DIRECTORY_REPARSE_REJECTED"):
            self.check_work(alias / "must-not-create")
        self.assertFalse((external / "must-not-create").exists())

    def test_work_rejects_dangling_junction_ancestor(self):
        external = self.base / "external-target-not-created"
        alias = self.junction(external, "dangling-work-alias")
        with self.assertRaisesRegex(self.error, "WORK_DIRECTORY_REPARSE_REJECTED"):
            self.check_work(alias / "must-not-create")
        self.assertFalse(external.exists())

    def test_current4_exact_set_and_backup_files_untouched(self):
        backups = {}
        for relative in ("draft_content.json.bak", "Timelines/timeline-1/draft_content.json.bak",
                         "Timelines/timeline-1/template.tmp"):
            path = self.target / relative
            path.write_bytes(b"synthetic historic backup; not a current timeline")
            backups[path] = path.read_bytes()
        self.assertEqual(self.mirrors(), set(self.current))
        self.assertTrue(all(path.read_bytes() == before for path, before in backups.items()))
        self.assertFalse(self.work.exists())

    def test_each_missing_current_mirror_rejected_even_with_backup_present(self):
        for relative in self.current:
            path = self.target / relative
            content = path.read_bytes()
            path.unlink()
            backup = path.with_name(path.name + ".bak")
            backup.write_bytes(content)
            try:
                with self.subTest(relative=relative), self.assertRaisesRegex(
                        self.error, "UNVERIFIED_11_7_MIRROR_LAYOUT"):
                    self.mirrors()
            finally:
                path.write_bytes(content)

    def test_current4_rejects_unverified_draft_info_layout(self):
        for relative in ("draft_info.json", "Timelines/timeline-1/draft_info.json"):
            path = self.target / relative
            path.write_text("{}", encoding="utf-8")
            try:
                with self.subTest(relative=relative), self.assertRaisesRegex(
                        self.error, "UNVERIFIED_11_7_MIRROR_LAYOUT"):
                    self.mirrors()
            finally:
                path.unlink()

    def test_nonactive_timeline_does_not_claim_root_mirrors(self):
        for relative in ("draft_content.json", "template-2.tmp"):
            (self.target / relative).write_text('{"id":"other-active-timeline"}', encoding="utf-8")
        self.assertEqual(self.mirrors(), {"Timelines/timeline-1/draft_content.json",
                                        "Timelines/timeline-1/template-2.tmp"})

    def test_checked_inputs_rejects_raw_copy_junction_before_codec_access(self):
        alias = self.junction(self.target, "copy-root-alias")
        plan = {**self.fixture.plan, "schema_version": 1, "mode": "trial",
                "project": {**self.fixture.plan["project"], "name": "synthetic-test", "draft_root": str(alias)}}
        plan_path, runtime_path = self.base / "plan.json", self.base / "runtime.json"
        scope_fixture.write_json(plan_path, plan)
        scope_fixture.write_json(runtime_path, self.fixture.runtime)
        codec = self.namespace["codec"]
        codec.component_inputs = Mock(side_effect=AssertionError("codec must not be accessed before rejecting alias"))
        with self.assertRaisesRegex(self.error, "COPY_SCOPE_PATH_ALIAS"):
            self.namespace["checked_inputs"](plan_path, runtime_path)
        codec.component_inputs.assert_not_called()

    def test_checked_inputs_rejects_original_before_codec_access(self):
        plan = {**self.fixture.plan, "schema_version": 1, "mode": "trial",
                "project": {**self.fixture.plan["project"], "name": "synthetic-test", "draft_root": str(self.source)}}
        plan_path, runtime_path = self.base / "plan.json", self.base / "runtime.json"
        scope_fixture.write_json(plan_path, plan)
        scope_fixture.write_json(runtime_path, self.fixture.runtime)
        codec = self.namespace["codec"]
        codec.component_inputs = Mock(side_effect=AssertionError("original root must be rejected first"))
        with self.assertRaisesRegex(self.error, "COPY_SCOPE_TARGET_ROOT_MISMATCH"):
            self.namespace["checked_inputs"](plan_path, runtime_path)
        codec.component_inputs.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
