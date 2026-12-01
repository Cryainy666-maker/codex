import json
import struct
import unittest
from unittest.mock import patch
import zlib

import test_pilot as fixtures
import asset_scope


def png(gray):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    header = struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(bytes([0, gray]))) + chunk(b"IEND", b"")


class AssetRevisionTest(unittest.TestCase):
    def setUp(self):
        p = self.project = fixtures.PilotTest()
        p.setUp()
        self.addCleanup(p.doCleanups)
        p.adopt_fixture(厅=20, 门=20, 院=20)
        p.init("script", "sample", p.source, "--segments", "厅", "门", "院", "--pilot-segment", "院")
        p.call("timing", "--plan", "厅=20", "门=20", "院=20")
        p.accept("direction")
        self.brief = p.file("资产清单.md", "厅与门内挂画，院内使用私有参考图。")
        self.shared = self.image("挂画_v01.png", 30)
        self.private = self.image("庭院.png", 40)
        self.assets = p.accept("assets", "--ref", self.shared, path=self.brief)
        for name, picture in (("厅", self.shared), ("门", self.shared), ("院", self.private)):
            p.accept("shots:" + name, "--ref", picture)
        p.accept("text")
        self.shot = self.items()["shots:院"]["stamp"]
        # Only dependency tracking is under test; decoding a real media file has its own suite.
        video = p.file("样片.mp4", "synthetic media fixture")
        with patch.object(fixtures.pilot, "video_stream", return_value={"duration_us": 20_000_000}):
            self.sample = p.accept("sample:院", path=video)
        self.assertTrue(p.call("status")["goal_complete"])

    def image(self, name, gray):
        path = self.project.work / name
        path.write_bytes(png(gray))
        return path

    def items(self):
        return self.project.call("status")["items"]

    def revise(self, *pictures):
        args = [arg for path in pictures for arg in ("--ref", path)]
        self.assets = self.project.submit("assets", "--replace", self.assets, "--author", "本版美术",
                                          *args, path=self.brief)["stamp"]
        self.assertEqual(self.items()["assets"]["state"], "awaiting_review")
        self.project.vote("assets", "continuity", self.assets, "--reviewer", "本版复核人",
                          "--note", "挂画_v02.png｜明暗层次清楚｜新版已看过画框和底色｜采用新版")

    def test_new_path_retires_old_image_and_keeps_unrelated_shot_and_sample(self):
        p = self.project
        new = self.image("挂画_v02.png", 60)
        self.revise(new)
        rows = self.items()
        for item in ("shots:厅", "shots:门", "text"):
            self.assertEqual(rows[item]["state"], "stale")
        for item, stamp in (("shots:院", self.shot), ("sample:院", self.sample)):
            self.assertEqual((rows[item]["state"], rows[item]["stamp"]), ("approved", stamp))
        self.assertEqual(p.submit("shots:院", "--ref", self.private, "--replace", self.shot)["stamp"], self.shot)
        self.assertTrue(p.call("status")["goal_complete"])
        self.assertTrue(self.shared.is_file())
        with self.assertRaisesRegex(ValueError, "退役"):
            p.submit("shots:门", "--ref", self.shared, "--replace", rows["shots:门"]["stamp"])
        p.accept("shots:门", "--ref", new, "--replace", rows["shots:门"]["stamp"])
        self.assertEqual(self.items()["shots:门"]["state"], "approved")

    def test_added_unused_image_keeps_approved_text_but_brief_or_same_stamp_vote_invalidates(self):
        new = self.image("暂未出镜.png", 70)
        self.revise(self.shared, new)
        self.assertEqual(self.items()["text"]["state"], "approved")
        self.project.vote("assets", "continuity", self.assets, "--note",
                          "挂画_v02.png｜需看清文字｜原有图案另有含义｜修改本次判断")
        self.assertEqual(self.items()["shots:院"]["state"], "stale")
        self.brief.write_text("整集基调和使用方式调整。", encoding="utf-8")
        self.revise(self.shared, new)
        self.assertEqual(self.items()["sample:院"]["state"], "stale")

    def test_shared_image_modified_in_place_requires_reapproval(self):
        self.shared.write_bytes(png(80))
        self.assertEqual(self.items()["assets"]["state"], "stale")
        self.assertNotEqual(self.items()["sample:院"]["state"], "approved")
        self.revise(self.shared)
        rows = self.items()
        self.assertEqual(rows["shots:厅"]["state"], "stale")
        self.assertEqual(rows["sample:院"]["state"], "approved")
        self.private.write_bytes(png(90))
        self.assertEqual(self.items()["shots:院"]["state"], "stale")

    def test_legacy_shots_explicit_resubmission_enrolls_after_new_review(self):
        p = self.project
        state = fixtures.pilot.read(p.project)
        state["items"]["shots:院"].pop("image_use")
        fixtures.pilot.save(p.project, state)
        self.assertEqual(self.items()["shots:院"]["state"], "approved")
        self.assertEqual(p.submit("shots:院", "--ref", self.private)["stamp"], self.shot)
        new = p.submit("shots:院", "--ref", self.private, "--replace", self.shot)
        self.assertNotEqual(new["stamp"], self.shot)
        self.assertEqual(new["state"], "awaiting_review")

    def test_amended_asset_vote_cannot_revive_old_segment_by_replaying_the_note(self):
        p = self.project
        p.vote("assets", "continuity", self.assets, "--note", "挂画_v01.png｜看见木质画框｜背光下画框偏黑｜复核")
        p.vote("assets", "continuity", self.assets)
        self.assertEqual(self.items()["assets"]["state"], "approved")
        self.assertEqual(self.items()["shots:院"]["state"], "stale")

    def test_historical_shot_with_no_asset_dependency_is_readable_until_assets_change(self):
        p = self.project
        state = fixtures.pilot.read(p.project)
        old = state["items"]["shots:院"]
        old.pop("image_use")
        old.pop("review_contract")
        old["upstream"].pop("assets")
        old.pop("upstream_reviews")
        old["reviews"]["continuity"].pop("upstream")
        fixtures.pilot.save(p.project, state)
        self.assertEqual(self.items()["shots:院"]["state"], "approved")
        self.revise(self.image("挂画_v02.png", 99))
        self.assertEqual(self.items()["shots:院"]["state"], "stale")

    def test_coded_use_requires_a_verified_image_for_each_code_and_keeps_aliases_conservative(self):
        p = self.project
        c = self.image("C1_人物.png", 100)
        s = self.image("S1_院子.png", 110)
        self.revise(c, s)
        state = fixtures.pilot.read(p.project)
        main = p.file("有图的分镜.md", fixtures.workflow_segment("院", 20, picture="C1 走出 S1。"))
        ref = fixtures.pilot.file_ref

        def scope(*paths, explicit=False):
            return asset_scope.consumer_scope(state, "shots:院", {"files": [ref(main), *map(ref, paths)]},
                                              {}, explicit)

        self.assertIsNone(scope(c, explicit=True))
        self.assertEqual(len(scope(c, s)["versions"]), 2)
        alias = self.image("另一份相同参考.png", 100)
        self.assertIsNone(scope(alias, s, explicit=True))
        main.write_text(fixtures.workflow_segment("院", 20, picture="A1 走出院门。"), encoding="utf-8")
        self.assertIsNone(scope(explicit=True))
        main.write_text(fixtures.workflow_segment("院", 20), encoding="utf-8")
        sheet = p.file("用图.json", json.dumps({"院": {"01": {"画面": ["Hero"]}, "_仅段首": {"PropQ": "段首图"}}}))
        candidate = {"files": [ref(main), ref(self.private)]}
        self.assertIsNone(asset_scope.consumer_scope(state, "shots:院", candidate, {"shot_assets": ref(sheet)}, True))
