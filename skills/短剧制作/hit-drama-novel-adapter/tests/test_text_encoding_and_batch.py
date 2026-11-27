"""Real encoded files and batch CLI isolation, using synthetic sources only."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest

spec = importlib.util.spec_from_file_location("encoding_fixture", Path(__file__).with_name("test_adaptation_workflow.py"))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)
w = fixture.w

class TextEncodingAndBatchTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.WorkflowTests()
        self.f.setUp()

    def tearDown(self):
        self.f.tearDown()

    def source(self, text, codec, declared=None):
        f = self.f
        source = next(s for s in f.p["sources"] if s["role"] == "novel")
        path = f.root / source["path"]
        path.write_bytes(text.encode(codec))
        source["sha256"] = w.file_hash(path)
        source.pop("text_encoding", None)
        if declared is not None:
            source["text_encoding"] = declared
        next(e for e in f.p["evidence"] if e["source_id"] == source["id"])["quote"] = text
        return path

    def cli(self, *args):
        return subprocess.run([sys.executable, str(fixture.SCRIPT), *map(str, args)],
                              capture_output=True, text=True, encoding="utf-8")

    def test_gb18030_source_quotes_and_unicode_bom_controls(self):
        for text, codec in [("她没有离开", "gb18030"), ("她继承了戒指。", "gb18030"),
                            ("No volveré. 她没有离开。", "utf-8"),
                            ("她继承了戒指。", "utf-16"),
                            ("她继承了戒指。", "utf-8-sig")]:
            with self.subTest(codec=codec, text=text):
                path = self.source(text, codec)
                self.assertEqual(w.text_body(path), text)
                self.assertEqual(self.f.errors("analysis"), set())

    def test_ambiguous_gb18030_can_be_explicitly_selected(self):
        # These GB18030 bytes are also legal UTF-8: automatic guessing is not unique.
        text = "原小说"
        path = self.source(text, "gb18030", "gb18030")
        self.assertNotEqual(path.read_bytes().decode("utf-8"), text)
        self.assertEqual(w.text_body(path, "gb18030"), text)
        self.assertEqual(self.f.errors("analysis"), set())

    def test_explicit_bomless_utf16_endianness(self):
        for codec in ("utf-16-le", "utf-16-be"):
            with self.subTest(codec=codec):
                path = self.source("她说：No volveré.", codec, codec)
                self.assertEqual(w.text_body(path, codec), "她说：No volveré.")
                self.assertEqual(self.f.errors("analysis"), set())
        with self.assertRaises(ValueError):
            w.text_body(path, "utf-16")

    def test_explicit_output_encoding_and_invalid_metadata(self):
        output = self.f.p["outputs"][0]
        path = self.f.root / output["path"]
        path.write_bytes("原小说".encode("gb18030"))
        output.update(sha256=w.file_hash(path), text_encoding="gb18030")
        self.assertEqual(self.f.errors("draft"), set())
        self.assertEqual(w.text_body(path, output["text_encoding"]), "原小说")
        for value in (None, [], {}, True, "guess", ""):
            with self.subTest(value=value):
                candidate = copy.deepcopy(self.f.p)
                candidate["sources"][0]["text_encoding"] = value
                self.assertIn("TEXT_ENCODING", {e["code"] for e in w.check(candidate, self.f.path, "plan")["errors"]})

    def test_encoding_is_in_source_input_freeze_only_when_declared(self):
        before = w.projection(self.f.p, self.f.path, "analysis", "process_before")
        self.assertTrue(all("text_encoding" not in source for source in before["sources"]))
        changed = copy.deepcopy(self.f.p)
        changed["sources"][0]["text_encoding"] = "gb18030"
        after = w.projection(changed, self.f.path, "analysis", "process_before")
        self.assertNotEqual(w.digest(before), w.digest(after))
        source = next(s for s in after["sources"] if s["id"] == changed["sources"][0]["id"])
        self.assertEqual(source["text_encoding"], "gb18030")

    def test_cli_registration_records_encoding_and_rejects_nontext_nonmutating(self):
        project = self.f.root / "encoding-project.json"
        project.write_text(json.dumps(w.template("encoding-demo", "Synthetic encoding registration")), encoding="utf-8")
        self.f.write("inputs/legacy.txt", "A synthetic source.")
        r = self.cli("register-source", project, "--id", "N1", "--role", "novel",
                     "--path", "inputs/legacy.txt", "--text-encoding", "gb18030")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(w.read_json(project)["sources"][0]["text_encoding"], "gb18030")
        for suffix, role in (("docx", "novel"), ("mp4", "hit_video")):
            with self.subTest(suffix=suffix):
                target = self.f.root / ("inputs/nontext." + suffix)
                target.write_bytes(b"synthetic non-text file")
                before = project.read_bytes()
                backups = set(self.f.root.glob("encoding-project.json.backup-*"))
                r = self.cli("register-source", project, "--id", "bad-" + suffix, "--role", role,
                             "--path", target.relative_to(self.f.root).as_posix(),
                             "--text-encoding", "gb18030")
                self.assertEqual(r.returncode, 2, r.stdout)
                self.assertEqual(project.read_bytes(), before)
                self.assertEqual(set(self.f.root.glob("encoding-project.json.backup-*")), backups)

    def test_batch_bad_id_types_preserve_valid_neighbors_and_readonly_bytes(self):
        for identity in ([], {}, None, True, 7, "not a slug"):
            with self.subTest(identity=identity):
                projects = []
                for index in range(3):
                    p = w.template("valid-" + str(index), "Synthetic batch entry")
                    if index == 1:
                        p["project_id"] = identity
                    path = self.f.root / ("batch-" + str(index) + ".json")
                    path.write_text(json.dumps(p), encoding="utf-8")
                    projects.append(path)
                before = [p.read_bytes() for p in projects]
                r = self.cli("batch", *projects, "--stage", "plan")
                self.assertEqual(r.returncode, 1, r.stderr)
                result = json.loads(r.stdout)
                self.assertEqual(len(result["projects"]), 3)
                self.assertEqual([p["status"] for p in result["projects"]],
                                 ["PLANNING_PARTIAL", "FAIL", "PLANNING_PARTIAL"])
                self.assertEqual([p.read_bytes() for p in projects], before)

    def test_batch_duplicate_valid_id_still_fails_only_collision_item(self):
        projects = []
        for index in range(2):
            path = self.f.root / ("duplicate-" + str(index) + ".json")
            path.write_text(json.dumps(w.template("same-id", "Synthetic collision")), encoding="utf-8")
            projects.append(path)
        r = self.cli("batch", *projects, "--stage", "plan")
        self.assertEqual(r.returncode, 1, r.stderr)
        result = json.loads(r.stdout)
        self.assertEqual(len(result["projects"]), 2)
        self.assertIn("BATCH_PROJECT_COLLISION", {e["code"] for e in result["projects"][1]["errors"]})

if __name__ == "__main__":
    unittest.main()

