"""Regression tests for the read-only Jianying gate. Fixtures are synthetic."""
from pathlib import Path
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import jianying as jy


def write_json(p, v):
    p.write_text(json.dumps(v, ensure_ascii=False), encoding="utf-8")


def png(file, color):
    def chunk(kind, value):
        return struct.pack(">I", len(value)) + kind + value + struct.pack(">I", zlib.crc32(kind + value))
    row = b"\0" + bytes(color) * 320
    file.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", 320, 180, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(row * 180)) + chunk(b"IEND", b""))


class JianyingGateTest(unittest.TestCase):
    def setUp(self):
        temp = Path("D:/ai/chatgpt/CodexData/temp")
        self.temp = tempfile.TemporaryDirectory(dir=temp if temp.is_dir() else None)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.draft = self.root / "isolated test"
        self.draft.mkdir()
        self.input = self.root / "input.mp4"
        self.export = self.root / "export.mp4"
        ffmpeg = shutil.which("ffmpeg") or str(Path(jy.ffprobe_path()).with_name("ffmpeg.exe" if os.name == "nt" else "ffmpeg"))
        subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=blue:s=64x64:r=25",
                        "-f", "lavfi", "-i", "sine=frequency=500", "-t", "1", "-c:v", "mpeg4",
                        "-c:a", "aac", str(self.input)], check=True)
        shutil.copyfile(self.input, self.export)
        self.song = "6720000123"
        self.project = "2" * 32
        self.ui = {}
        for phase, rgb in [("saved", (15, 25, 45)), ("reopened", (25, 50, 35)), ("export", (65, 55, 5))]:
            self.ui[phase] = self.root / (phase + ".png")
            png(self.ui[phase], rgb)
        timerange = dict(start=0, duration=1000000)
        seg = lambda ref: dict(material_id=ref, source_timerange=timerange, target_timerange=timerange)
        self.graph = dict(id="native-test-1", duration=1000000, materials=dict(
            videos=[dict(id="v", path=str(self.input), type="video")], texts=[dict(id="t")],
            audios=[dict(id="native-audio-uuid", type="music", name="回归测试音", music_id=self.song)]),
            tracks=[dict(type="video", segments=[seg("v")]), dict(type="text", segments=[seg("t")]),
                    dict(type="audio", segments=[seg("native-audio-uuid")])])
        self.file = self.draft / "draft_content.json"
        write_json(self.file, self.graph)

    def capture(self, phase, mode="catalog", local=None, observation=None):
        snap = self.root / (phase + ".json")
        jy.capture(self.draft, snap, phase, self.project, self.song if mode == "catalog" else None,
                   self.ui[phase], observation, mode, local)
        return jy.fingerprint(snap)

    def prepare(self, mode="catalog", local=None):
        saved = self.capture("saved", mode, local)
        reopened = self.capture("reopened", mode, local)
        review_path = self.root / "review.json"
        review = dict(reviewer="fixture reviewer", editor_version="fixture", native_id=self.graph["id"],
                      song_id=jy.read_json(saved["path"])["song_id"], export_sha256=jy.fingerprint(self.export)["sha256"],
                      export_screen=str(self.ui["export"]), from_us=0, to_us=1000000, approved=True,
                      native_reopened=True, viewed_full=True, heard_full=True, exported_in_jianying=True,
                      reopen_observation="synthetic reopen", picture="synthetic blue fixture", sound="synthetic tone",
                      subtitles="synthetic timeline", music_scope="private fixture")
        write_json(review_path, review)
        payload = dict(schema=jy.SCHEMA, project_id=self.project, export=jy.fingerprint(self.export),
                       saved=saved, reopened=reopened, review=jy.fingerprint(review_path),
                       export_ui=jy.screenshot(self.ui["export"]))
        return payload, review_path

    def verify(self, payload, inputs=None):
        path = self.root / "receipt.json"
        write_json(path, payload)
        return jy.verify_receipt(path, self.export, self.project, [self.input] if inputs is None else inputs)

    def test_catalog_and_source_coverage(self):
        payload, _ = self.prepare()
        result = self.verify(payload)
        self.assertEqual(result["music"][0]["id"], self.song)
        self.assertEqual(result["duration_us"], 1000000)
        self.assertEqual(result["source_files"], [str(self.input)])
        extra = self.root / "additional.mp4"
        extra.write_bytes(b"unrelated registered input")
        with self.assertRaisesRegex(ValueError, "清单"):
            self.verify(payload, [self.input, extra])

    def test_local_audio_cannot_pose_as_catalog(self):
        self.graph["materials"]["audios"][0]["type"] = "extract_music"
        write_json(self.file, self.graph)
        with self.assertRaisesRegex(ValueError, "配乐"):
            self.capture("saved")
        self.assertFalse((self.root / "saved.json.native").exists())

    def test_second_catalog_track_is_not_silently_omitted(self):
        second = dict(id="uuid-b", type="music", music_id="6823055678", name="second")
        self.graph["materials"]["audios"].append(second)
        self.graph["tracks"][-1]["segments"].append(
            dict(material_id=second["id"], source_timerange=dict(start=100000, duration=300000),
                 target_timerange=dict(start=600000, duration=300000)))
        write_json(self.file, self.graph)
        music = self.verify(self.prepare()[0])["music"]
        self.assertEqual([row["id"] for row in music], [self.song, second["music_id"]])

    def test_intentional_silence(self):
        self.graph["tracks"].pop()
        write_json(self.file, self.graph)
        result = self.verify(self.prepare("none")[0])
        self.assertEqual(result["music"], [])
        self.assertEqual(result["music_mode"], "none")

    def test_local_reference(self):
        source = self.input
        self.graph["materials"]["audios"][0].update(type="extract_music", path=str(source))
        write_json(self.file, self.graph)
        self.assertEqual(self.verify(self.prepare("local", source)[0])["music_mode"], "local")

    def test_same_screenshot_or_unheard_fails(self):
        payload, review_file = self.prepare()
        review = jy.read_json(review_file)
        review["heard_full"] = False
        write_json(review_file, review)
        payload["review"] = jy.fingerprint(review_file)
        with self.assertRaisesRegex(ValueError, "实际听"):
            self.verify(payload)
        shutil.copyfile(self.ui["saved"], self.ui["reopened"])
        with self.assertRaisesRegex(ValueError, "证据文件已变化"):
            self.verify(payload)

    def test_changed_song_timing_fails(self):
        saved = self.capture("saved")
        self.graph["tracks"][2]["segments"][0]["target_timerange"] = dict(start=100000, duration=900000)
        write_json(self.file, self.graph)
        reopened = self.capture("reopened")
        a = jy.replay_snapshot(saved, "saved", self.project)[1]
        b = jy.replay_snapshot(reopened, "reopened", self.project)[1]
        self.assertNotEqual(a["music"], b["music"])

    def test_opaque_ui_requires_real_assets_and_records(self):
        folder = self.draft / "Timelines"
        (folder / "active").mkdir(parents=True)
        write_json(folder / "project.json", dict(id="test-project", main_timeline_id="active"))
        (folder / "active/draft_content.json").write_bytes(b"opaque synthetic record")
        with self.assertRaisesRegex(ValueError, "界面人工核对"):
            self.capture("saved")
        graph = jy.native_graph(self.graph, self.draft, self.song)
        observation = self.root / "observation.json"
        write_json(observation, dict(observer="test", source="jianying_catalog_ui", catalog_card="card",
                                     timeline_check="fixture", screens=[str(self.ui["saved"])], timeline=graph))
        snap = self.capture("saved", observation=observation)
        self.assertEqual(jy.replay_snapshot(snap, "saved", self.project)[1]["music"][0]["id"], self.song)


if __name__ == "__main__":
    unittest.main()


class BatchPreflightTest(unittest.TestCase):
    def test_current_editor_tracks_and_reopen_proof(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        import jianying
        with TemporaryDirectory() as directory:
            work = Path(directory)
            def file(name, content):
                path = work / name
                path.write_text(content, encoding="utf8")
                return path
            def sample(name, time, document):
                return {"captured_at": time, "native": jianying.fingerprint(file(name + ".json", json.dumps(document))),
                        "ui": jianying.fingerprint(file(name + ".png", name))}
            def clip(source, start=0, volume=1, refs=()):
                return {"material_id": source, "target_timerange": {"start": start, "duration": 1000},
                        "volume": volume, "extra_material_refs": list(refs)}
            doc = {"id": "timeline", "tracks": [
                {"id": "V", "type": "video", "segments": [clip("video", volume=0)]},
                {"id": "O", "type": "audio", "segments": [clip("voice")]},
                {"id": "B", "type": "audio", "segments": [clip("song", volume=.2, refs=("fade",)),
                                                         clip("song", start=1000, volume=.4)]}],
                   "materials": {"audios": [{"id": "voice"}, {"id": "song"}],
                                 "audio_fades": [{"id": "fade", "fade_in_duration": 250}]}}
            data = {"schema": jianying.BATCH_SCHEMA, "editor_version": "11.9.2.14929", "draft_name": "隔离稿",
                    "observer": "剪辑检查人", "reopen_observation": "同一时间线重开，两轨仍可分别编辑",
                    "voice_track_id": "O", "bgm_track_id": "B",
                    "saved": sample("saved", "2026-12-01T11:00:00Z", doc),
                    "reopened": sample("reopened", "2026-12-01T11:01:00Z", doc)}
            def run():
                return jianying.verify_batch_preflight(file("receipt.json", json.dumps(data)), "unused")
            with patch("jianying.screenshot", side_effect=jianying.fingerprint), patch(
                    "jianying.editor_version", return_value="11.9.2.14929"):
                self.assertEqual(run()["timeline_id"], "timeline")
                data["editor_version"] = "11.9.0.14893"
                with self.assertRaisesRegex(ValueError, "当前剪映"):
                    run()
                data["editor_version"] = "11.9.2.14929"
                doc["tracks"][2]["segments"][1]["volume"] = .2
                data["reopened"] = sample("reopened", "2026-12-01T11:01:00Z", doc)
                with self.assertRaisesRegex(ValueError, "不同音量"):
                    run()
                file("saved.json", "{}")
                with self.assertRaisesRegex(ValueError, "证据文件已变化"):
                    run()
