from pathlib import Path
from test_pilot import repair_fixture_args
import shutil
import tempfile
import unittest
from unittest.mock import patch

from test_pilot import pilot


class SourceAttachmentsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.book = Path(temp.name)
        self.project = self.book / "状态"
        self.main = self.material("采用台本.md")
        self.cast = self.material("人物.md")
        self.scene = self.material("场景.md")
        self.parser = pilot.cli()

    def material(self, name):
        path = self.book / name
        path.write_text(name, encoding="utf8")
        return path

    def call(self, operation, *args):
        return pilot.run(self.parser.parse_args(
            [operation, "--project", str(self.project), *repair_fixture_args(self.project, operation, args, self.book)]))

    def init(self, entry="script"):
        data = self.call("init", "--workspace-root", self.book, "--entry", entry,
                         "--title", "附件测试", "--goal", "sample" if entry == "footage" else "text",
                         "--source", self.main, "--source", self.cast, "--source", self.scene)
        return data["items"]["source"]["stamp"]

    def replace(self, primary, stamp, *args, author="编剧"):
        return self.call("submit", "--item", "source", "--file", primary, "--author", author,
                         "--replace", stamp, *args)["stamp"]

    def paths(self):
        return [Path(row["path"]) for row in pilot.read(self.project)["items"]["source"]["files"]]

    def test_replace_main_and_append_without_losing_or_reordering_old_attachments(self):
        before = self.init()
        main = self.material("台本二稿.md")
        extra = self.material("补充.md")
        after = self.replace(main, before, "--ref", self.scene, "--ref", extra)
        self.assertEqual(self.paths(), [main, self.cast, self.scene, extra])
        self.assertEqual(self.replace(main, before, "--ref", self.scene, "--ref", extra), after)
        self.cast.write_text("改了人物小传", encoding="utf8")
        self.assertEqual(self.call("status")["items"]["source"]["changed_files"], [str(self.cast)])

    def test_unmentioned_attachment_change_requires_explicit_adoption(self):
        stamp = self.init("novel")
        before = (self.project / pilot.STATE).read_bytes()
        self.main.write_text("正文二稿", encoding="utf8")
        self.scene.write_text("场景二稿", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "原附件已变化"):
            self.replace(self.main, stamp)
        self.assertEqual((self.project / pilot.STATE).read_bytes(), before)
        self.replace(self.main, stamp, "--ref", self.scene)
        self.assertEqual(self.call("status")["items"]["source"]["state"], "approved")

    def test_missing_attachment_can_be_removed_and_retry_is_idempotent(self):
        stamp = self.init()
        self.scene.unlink()
        with self.assertRaisesRegex(ValueError, "原附件缺失"):
            self.replace(self.main, stamp)
        with self.assertRaisesRegex(ValueError, "同一文件"):
            self.replace(self.main, stamp, "--ref", self.scene, "--remove-ref", self.scene)
        with self.assertRaisesRegex(ValueError, "未登记"):
            self.replace(self.main, stamp, "--remove-ref", self.book / "打错的名字.md")
        after = self.replace(self.main, stamp, "--remove-ref", self.scene)
        self.assertEqual(self.paths(), [self.main, self.cast])
        self.assertEqual(self.replace(self.main, stamp, "--remove-ref", self.scene), after)
        self.assertEqual(after, self.call("status")["items"]["source"]["stamp"])
        with tempfile.TemporaryDirectory() as handoff:
            copy = shutil.copytree(self.book, Path(handoff) / "接手项目")
            self.project = copy / self.project.name
            self.assertEqual(self.replace(copy / self.main.name, stamp, "--remove-ref",
                                          copy / self.scene.name), after)
            with self.assertRaisesRegex(ValueError, "当前 stamp"):
                self.replace(copy / self.main.name, stamp, "--remove-ref", copy / self.cast.name,
                             "--remove-ref", copy / self.scene.name)

    def test_footage_still_uses_explicit_clip_sequence(self):
        with patch.object(pilot, "video_stream", return_value={"duration_us": 1_000_000}):
            stamp = self.init("footage")
            with self.assertRaisesRegex(ValueError, "来源附件"):
                self.replace(self.scene, stamp, "--remove-ref", self.cast)
            self.replace(self.scene, stamp, "--ref", self.main)
        self.assertEqual(self.paths(), [self.scene, self.main])
