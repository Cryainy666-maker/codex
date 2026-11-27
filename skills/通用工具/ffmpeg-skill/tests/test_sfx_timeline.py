"""End-to-end checks using real FFmpeg; set SFX_FFMPEG_BIN to its bin directory."""
import array
import hashlib
import importlib.util
import json
import os
import re
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get("SFX_FFMPEG_BIN", "."))
FFMPEG = os.environ.get("SFX_FFMPEG") or shutil.which("ffmpeg") or str(BIN / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg"))
FFPROBE = os.environ.get("SFX_FFPROBE") or shutil.which("ffprobe") or str(BIN / ("ffprobe.exe" if os.name == "nt" else "ffprobe"))
if not Path(FFMPEG).is_file() or not Path(FFPROBE).is_file():
    raise unittest.SkipTest("Configure actual FFmpeg and FFprobe for SFX media checks")
BIN = Path(FFMPEG).parent
PYTHON = sys.executable


def run(args, **kw):
    return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **kw)


class TimelineTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.env = dict(os.environ, PATH=str(BIN) + os.pathsep + os.environ.get("PATH", ""))
        for name, level in (("sfx;[x].wav", 0.1), ("second.wav", 0.2), ("silent.wav", 0)):
            p = run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", f"aevalsrc={level}:s=48000:d=1", "-c:a", "pcm_f32le", str(self.dir / name)])
            self.assertEqual(p.returncode, 0, p.stderr)
        video = self.dir / "source.mp4"
        p = run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=160x90:r=25:d=2", "-f", "lavfi", "-i", "aevalsrc=0.05:s=48000:d=2", "-c:v", "libx264", "-c:a", "aac", "-shortest", str(video)])
        self.assertEqual(p.returncode, 0, p.stderr)
        self.manifest = {"interface_version": "sfx-timeline/v1", "final_video": "source.mp4", "sample_rate": 48000, "channels": 1, "tail_policy": "truncate", "allow_overlap": True, "events": [
            {"id": "one", "source": "sfx;[x].wav", "at": 0.25, "source_start": 0.125, "source_duration": 0.5, "gain_db": 0, "existing_audio_check": {"status": "absent", "evidence": "node one checked"}},
            {"id": "two", "source": "second.wav", "at": 0.5, "gain_db": 0, "existing_audio_check": {"status": "absent", "evidence": "node two checked"}},
            {"id": "tail", "source": "second.wav", "at": 1.75, "gain_db": 0, "existing_audio_check": {"status": "absent", "evidence": "node tail checked"}},
            {"id": "present", "existing_audio_check": {"status": "present", "evidence": "already in source"}},
        ]}

    def tearDown(self):
        self.temp.cleanup()

    def timeline(self, outfile="out.wav"):
        path = self.dir / "timeline.json"
        path.write_text(json.dumps(self.manifest), encoding="utf-8")
        return run([PYTHON, str(ROOT / "scripts/_sfx_timeline.py"), str(path), "-o", str(self.dir / outfile), "--ffmpeg", FFMPEG, "--ffprobe", FFPROBE], env=self.env)

    def decode(self, path):
        p = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", "48000", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(p.returncode, 0, p.stderr)
        a = array.array("f")
        a.frombytes(p.stdout)
        if sys.byteorder != "little":
            a.byteswap()
        return a

    def test_real_timeline_and_original_audio_mix(self):
        p = self.timeline()
        self.assertEqual(p.returncode, 0, p.stderr)
        report = json.loads(p.stdout)
        self.assertEqual(report["producer"], "ffmpeg-skill/scripts/_sfx_timeline.py")
        self.assertEqual(report["producer_version"], "1.0.0")
        self.assertEqual(report["manifest_sha256"], hashlib.sha256((self.dir / "timeline.json").read_bytes()).hexdigest())
        self.assertEqual(report["final_video_sha256"], hashlib.sha256((self.dir / "source.mp4").read_bytes()).hexdigest())
        self.assertEqual(report["events"][0]["source_sha256"], hashlib.sha256((self.dir / "sfx;[x].wav").read_bytes()).hexdigest())
        self.assertEqual(report["duration_samples"], 96000)
        self.assertTrue(report["events"][2]["tail_truncated"])
        self.assertEqual(report["skipped_existing"][0]["id"], "present")
        a = self.decode(self.dir / "out.wav")
        self.assertEqual(len(a), 96000)
        for sample, expected in ((11999, 0), (12000, 0.1), (23999, 0.1), (24000, 0.3), (35999, 0.3), (36000, 0.2), (72000, 0), (84000, 0.2), (95999, 0.2)):
            self.assertAlmostEqual(a[sample], expected, places=5)
        video = self.dir / "source.mp4"
        p = run([PYTHON, str(ROOT / "scripts/audio.py"), str(video), "-o", str(self.dir / "mixed.mp4"), "--effects", str(self.dir / "out.wav"), "--effects-volume", "0", "--on-silent", "fail", "--json"], env=self.env)
        self.assertEqual(p.returncode, 0, p.stderr)
        mixed = self.decode(self.dir / "mixed.mp4")
        original = self.decode(video)
        for i, expected in ((4000, 0), (18000, 0.1), (30000, 0.3), (90000, 0.2)):
            self.assertAlmostEqual(mixed[i] - original[i], expected, delta=0.012)
        peak = run([FFMPEG, "-hide_banner", "-i", str(self.dir / "mixed.mp4"), "-af", "ebur128=peak=true", "-f", "null", "-"])
        self.assertEqual(peak.returncode, 0, peak.stderr)
        readings = re.findall(r"Peak:\s*(-?[0-9.]+) dBFS", peak.stderr)
        self.assertTrue(readings, peak.stderr)
        self.assertLess(float(readings[-1]), 0.0)
        print(f"\nFINAL_PROBE duration=2s streams=video+audio true_peak={readings[-1]} dBFS; source_reference={original[4000]:.5f}; added_levels=" + ",".join(f"{mixed[i]-original[i]:.5f}" for i in (4000, 18000, 30000, 90000)), flush=True)
        probe = run([FFPROBE, "-v", "error", "-show_entries", "stream=codec_type:format=duration", "-of", "json", str(self.dir / "mixed.mp4")])
        info = json.loads(probe.stdout)
        self.assertEqual({s["codec_type"] for s in info["streams"]}, {"audio", "video"})
        self.assertAlmostEqual(float(info["format"]["duration"]), 2.0, delta=0.05)

    def test_rejections_and_no_overwrite(self):
        for mutate in (
            lambda m: m.update(tail_policy="error"),
            lambda m: m.update(allow_overlap=False),
            lambda m: m.update(duration=1.9),
            lambda m: m["events"][0].update(at=-1),
            lambda m: m["events"][0].update(gain_db=float("nan")),
            lambda m: m["events"][0].update(source_duration=2),
            lambda m: m["events"][0].update(source="silent.wav"),
            lambda m: m["events"][0].update(existing_audio_check={"status": "unknown", "evidence": "unknown"}),
            lambda m: m["events"][0].update(gain_db=24),
        ):
            original = json.loads(json.dumps(self.manifest))
            mutate(self.manifest)
            p = self.timeline()
            self.assertNotEqual(p.returncode, 0, p.stdout)
            self.assertFalse((self.dir / "out.wav").exists())
            self.manifest = original
        sentinel = self.dir / "out.wav"
        sentinel.write_bytes(b"existing")
        self.assertNotEqual(self.timeline().returncode, 0)
        self.assertEqual(sentinel.read_bytes(), b"existing")
        source = self.dir / "second.wav"
        before = source.read_bytes()
        self.assertNotEqual(self.timeline("second.wav").returncode, 0)
        self.assertEqual(source.read_bytes(), before)

    def test_changed_inputs_are_refused_before_output(self):
        manifest = self.dir / "timeline.json"
        manifest.write_text(json.dumps(self.manifest), encoding="utf-8")
        spec = importlib.util.spec_from_file_location("sfx_candidate", ROOT / "scripts/_sfx_timeline.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        original_invoke = module.invoke
        args = ["_sfx_timeline.py", str(manifest), "-o", str(self.dir / "out.wav"), "--ffmpeg", FFMPEG, "--ffprobe", FFPROBE]
        for target in (self.dir / "sfx;[x].wav", manifest, self.dir / "source.mp4"):
            original = target.read_bytes()
            changed = [False]
            def change_after_decode(argv):
                result = original_invoke(argv)
                if not changed[0] and "-map" in argv:
                    target.write_bytes(original + b"changed")
                    changed[0] = True
                return result
            try:
                with self.subTest(target=target.name), mock.patch.object(module, "invoke", side_effect=change_after_decode), mock.patch.object(sys, "argv", args):
                    with self.assertRaisesRegex(ValueError, "input changed during rendering"):
                        module.main()
                    self.assertTrue(changed[0])
                    self.assertFalse((self.dir / "out.wav").exists())
            finally:
                target.write_bytes(original)


if __name__ == "__main__":
    unittest.main()
