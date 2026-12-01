"""Draft-only receipts do not need GUI evidence. Validate ordered original audio clips."""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import jianying as jy


class DraftAndMusic(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.stream = self.enterContext(patch.object(jy, "video_stream", return_value={"duration_us": 1_000_000}))
        self.paths = []
        videos, clips = [], []
        for index in range(2):
            path = self.root / f"v{index}.mp4"
            path.write_bytes(f"fixture-{index}".encode())
            self.paths.append(path)
            mat = str(index)
            videos.append(dict(id=mat, path=str(path)))
            clips.append(dict(material_id=mat, volume=1, target_timerange=dict(start=index*1000, duration=1000),
                              source_timerange=dict(start=0, duration=1000)))
        self.body = dict(id="timeline", fps=60, duration=2000, materials=dict(videos=videos),
                         tracks=[dict(id="video_main", type="video", segments=clips)])
        self.save()

    def save(self):
        (self.root / "draft_content.json").write_text(json.dumps(self.body), encoding="utf8")

    def test_receipt_requires_current_native_and_ordered_sources(self):
        receipt = self.root / "receipt.json"
        data = jy.draft_receipt(self.root, "项目", self.paths)
        jy.new_json(receipt, data)
        verified = jy.verify_draft_receipt(receipt, "项目", self.paths)
        self.assertEqual(verified["video_end_us"], 2000)
        with self.assertRaisesRegex(ValueError, "顺序"):
            jy.verify_draft_receipt(receipt, "项目", self.paths[::-1])
        self.paths[0].write_bytes(b"other edit")
        with self.assertRaisesRegex(ValueError, "已经变化"):
            jy.verify_draft_receipt(receipt, "项目", self.paths)

    def test_duplicate_or_muted_clip_is_not_ready(self):
        clips = self.body["tracks"][0]["segments"]
        clips.append(clips[0])
        self.save()
        with self.assertRaisesRegex(ValueError, "重复"):
            jy.draft_receipt(self.root, "项目", self.paths)
        clips.pop()
        clips[1]["volume"] = 0
        self.save()
        with self.assertRaisesRegex(ValueError, "静音"):
            jy.draft_receipt(self.root, "项目", self.paths)

    def test_preserves_manual_splits_and_checks_current_twin(self):
        clips = self.body["tracks"][0]["segments"]
        clips[1]["target_timerange"]["duration"] = 500
        clips[1]["source_timerange"]["duration"] = 500
        clips.append(dict(material_id="1", volume=1, target_timerange=dict(start=1500, duration=500),
                          source_timerange=dict(start=700, duration=500)))
        self.save()
        mirror = self.root / "template-2.tmp"
        mirror.write_bytes((self.root / "draft_content.json").read_bytes())
        data = jy.draft_receipt(self.root, "项目", self.paths)
        self.assertEqual(len(data["segments"]), 3)
        self.assertEqual(self.stream.call_count, len(self.paths))
        self.assertEqual(len(data["mirrors"]), 2)
        mirror.write_text('{"id":"other"}', encoding="utf8")
        with self.assertRaisesRegex(ValueError, "镜像有分歧"):
            jy.draft_receipt(self.root, "项目", self.paths)

    def test_source_end_uses_available_video_and_keeps_frame_rounded_tail(self):
        clip = self.body["tracks"][0]["segments"][0]
        for start, length, error in ((1_000_000, 1, "源入点"), (995_000, 24_000, "源出点")):
            with self.subTest(start=start):
                clip["source_timerange"] = dict(start=start, duration=length)
                self.save()
                with self.assertRaisesRegex(ValueError, error):
                    jy.draft_receipt(self.root, "项目", self.paths)
        clip["source_timerange"] = dict(start=999_999, duration=8000)
        self.save()
        self.assertEqual(jy.draft_receipt(self.root, "项目", self.paths)["video_end_us"], 2000)
        del self.body["fps"]
        self.save()
        with patch.object(jy, "probe_video", return_value={"streams": [{"r_frame_rate": "60000/1001"}]}):
            self.assertEqual(jy.draft_receipt(self.root, "项目", self.paths)["video_end_us"], 2000)
        with patch.object(jy, "probe_video", return_value={"streams": [{"r_frame_rate": "0/0"}]}):
            with self.assertRaisesRegex(ValueError, "源出点"):
                jy.draft_receipt(self.root, "项目", self.paths)

    def test_index_does_not_claim_live_catalog_or_expose_preview_urls(self):
        file = self.root / "music.db"
        connection = sqlite3.connect(file)
        with connection:
            connection.execute("create table music(id,title,author,duration,preview_url)")
            connection.execute("insert into music values('test-id','测试曲','作曲者',32000,'fixture-url')")
        connection.close()
        data = jy.music_options([file, file], "测试")
        self.assertEqual([row["id"] for row in data["candidates"]], ["test-id"])
        self.assertTrue(data["candidates"][0]["indexed_preview"])
        self.assertFalse(data["live_catalog_verified"])
        self.assertNotIn("fixture-url", str(data))
        self.assertEqual(jy.music_options([file], "缺项")["candidates"], [])


if __name__ == "__main__":
    unittest.main()
