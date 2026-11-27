"""Check the actual mixed-audio provenance report with synthetic media."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get("SFX_FFMPEG_BIN", "."))
FFMPEG = os.environ.get("SFX_FFMPEG") or shutil.which("ffmpeg") or str(BIN / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg"))
if not Path(FFMPEG).is_file():
    raise unittest.SkipTest("Configure actual FFmpeg for original-audio checks")
BIN = Path(FFMPEG).parent
SCRIPT = ROOT / "scripts" / "audio.py"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class AudioProvenanceTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.env = dict(os.environ, PATH=str(BIN) + os.pathsep + os.environ.get("PATH", ""))
        ffmpeg = FFMPEG
        self.source = self.dir / "source.mp4"
        self.replacement = self.dir / "replacement.wav"
        self.effect = self.dir / "effect.wav"
        self.run_ok([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=160x90:r=10:d=2",
                     "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-c:v", "libx264", "-c:a", "aac", "-shortest", str(self.source)])
        for path, frequency in ((self.replacement, 880), (self.effect, 1200)):
            self.run_ok([ffmpeg, "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={frequency}:duration=2",
                         "-c:a", "pcm_s16le", str(path)])

    def run_ok(self, args, **kwargs):
        result = subprocess.run(args, capture_output=True, text=True, env=self.env, **kwargs)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def report(self, *extra, mutate=False):
        args = [str(self.source), "--effects", str(self.effect), "--effects-volume", "0", "--on-silent", "fail",
                "-o", str(self.dir / "mixed.mp4"), "--json", *extra]
        if mutate:
            wrapper = """import sys
sys.path.insert(0, sys.argv[1])
import audio
source = sys.argv[2]
original = audio.run_keeping_subtitles
def change(*args):
    result = original(*args)
    with open(source, 'ab') as f:
        f.write(b'changed after mix')
    return result
audio.run_keeping_subtitles = change
sys.argv = ['audio.py'] + sys.argv[2:]
audio.main()
"""
            command = [sys.executable, "-c", wrapper, str(SCRIPT.parent), *args]
        else:
            command = [sys.executable, str(SCRIPT), *args]
        return json.loads(self.run_ok(command).stdout)

    def test_original_audio_and_replacement_are_distinct(self):
        for extra in ((), ("--replace", str(self.replacement))):
            with self.subTest(extra=extra):
                report = self.report(*extra)
                audio = report["audio"]
                expected_main = self.replacement if extra else self.source
                self.assertEqual(report["status"], "completed")
                self.assertTrue(report["verified"])
                self.assertEqual(audio["input_source"], str(self.source.resolve()))
                self.assertEqual(audio["main_source"], str(expected_main.resolve()))
                self.assertEqual(audio["main_stream"], 0)
                self.assertEqual(audio["main_filters"], [])
                self.assertEqual(audio["whole_mix_filters"], ["apad,atrim=0:2.000"])
                self.assertIn(shlex.join(audio["executed_argv"]), report["commands"])
                self.assertIn("0:s?", audio["executed_argv"])
                for prefix, path in (("input", self.source), ("main", expected_main), ("processor", SCRIPT)):
                    self.assertEqual(audio[prefix + "_sha256_before"], sha(path))
                    self.assertEqual(audio[prefix + "_sha256_after"], sha(path))
                self.assertEqual(audio["processor_source"], str(SCRIPT.resolve()))
                (self.dir / "mixed.mp4").unlink()

    def test_changed_source_is_visible_in_report(self):
        before = sha(self.source)
        audio = self.report(mutate=True)["audio"]
        self.assertEqual(audio["input_sha256_before"], before)
        self.assertEqual(audio["main_sha256_before"], before)
        self.assertEqual(audio["input_sha256_after"], sha(self.source))
        self.assertEqual(audio["main_sha256_after"], sha(self.source))
        self.assertNotEqual(audio["input_sha256_before"], audio["input_sha256_after"])

    def test_processing_and_dry_run_are_explicit(self):
        audio = self.report("--gain", "-3", "--fade-out", "1")["audio"]
        self.assertIn("volume=-3dB", audio["main_filters"])
        self.assertTrue(any(x.startswith("afade=") for x in audio["whole_mix_filters"]))
        (self.dir / "mixed.mp4").unlink()
        audio = self.report("--dry-run")["audio"]
        self.assertIsNone(audio["executed_argv"])
        for prefix in ("input", "main", "processor"):
            self.assertIsNone(audio[prefix + "_sha256_before"])
            self.assertIsNone(audio[prefix + "_sha256_after"])

    def test_subtitle_copy_fallback_reports_the_successful_command(self):
        subtitle = self.dir / "subtitle.ass"
        subtitle.write_text("""[Script Info]
ScriptType: v4.00+
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,20,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,1,0,2,10,10,10,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,Test
""", encoding="utf-8")
        source_with_ass = self.dir / "source.mkv"
        self.run_ok([FFMPEG, "-v", "error", "-i", str(self.source), "-i", str(subtitle),
                     "-map", "0", "-map", "1", "-c", "copy", str(source_with_ass)])
        self.source = source_with_ass
        report = self.report()
        self.assertTrue(report["dropped_non_av_streams"])
        argv = report["audio"]["executed_argv"]
        self.assertNotIn("0:s?", argv)
        self.assertEqual(shlex.join(argv), report["commands"][-1])
        self.assertGreaterEqual(len(report["commands"]), 2)

    def test_overwrite_does_not_claim_the_final_path_was_executed(self):
        self.report()
        self.assertIsNone(self.report("--overwrite")["audio"]["executed_argv"])


if __name__ == "__main__":
    unittest.main()
