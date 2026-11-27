"""Verify the installed subtitle service -> exported SRT -> isolated draft handoff.

Uses synthetic audio and supplied word timestamps, not a speech-recognition or
listening test. All draft writes occur in a fresh copy of the supplied fixture.
"""
from pathlib import Path
import argparse
import asyncio
import hashlib
import importlib.util
import json
import math
import shutil
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import wave

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf8")


async def verify(root, fixture, work):
    assert not work.exists(), "Use a new work directory"
    assert not work.is_relative_to(fixture), "Work outside the original fixture"
    work.mkdir(parents=True)
    checks = []

    def check(name, condition):
        assert condition, name
        checks.append(name)
        print(name, flush=True)

    config = json.loads((root / "mcp.json").read_text(encoding="utf8"))
    server = config["mcpServers"]["jianying-subtitles"]
    params = StdioServerParameters(
        command=server["command"],
        args=[arg.replace("${PLUGIN_ROOT}", str(root)) for arg in server["args"]],
        cwd=server["cwd"].replace("${PLUGIN_ROOT}", str(root)),
    )
    audio = work / "synthetic.wav"
    rate = 16000
    with wave.open(str(audio), "wb") as output:
        output.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        output.writeframes(b"".join(struct.pack("<h", round(5000 * math.sin(2 * math.pi * 220 * i / rate))) for i in range(3 * rate)))
    transcript = work / "word-timestamps.json"
    save(transcript, {"segments": [{"words": [
        {"word": "Stay", "start": .5, "end": .85, "probability": .99},
        {"word": "right", "start": .85, "end": 1.25, "probability": .99},
        {"word": "here", "start": 1.25, "end": 1.8, "probability": .99},
    ]}]})
    project = work / "subtitle-project"
    with (work / "mcp-stderr.log").open("w", encoding="utf8") as log:
        async with stdio_client(params, errlog=log) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await asyncio.wait_for(session.initialize(), 30)
                listed = await session.list_tools()
                names = {tool.name for tool in listed.tools}
                expected = {"create_subtitle_project", "start_subtitle_generation", "get_subtitle_project", "import_subtitle_srt", "update_subtitle_reference", "split_subtitle_cue", "merge_subtitle_cues", "move_subtitle_tail", "update_subtitle_cue", "export_subtitle_srt", "review_subtitle_project"}
                check("mcp_initializes_and_discovers_all_11_tools", names == expected)
                save(work / "discovered-tools.json", sorted(names))

                async def call(name, arguments):
                    result = await asyncio.wait_for(session.call_tool(name, arguments), 30)
                    assert not result.isError, (name, result)
                    value = getattr(result, "structuredContent", None)
                    if value is not None:
                        return value
                    return json.loads(next(block.text for block in result.content if block.type == "text"))

                await call("create_subtitle_project", {"audio_path": str(audio), "script_text": "Noah: Stay right here.", "transcript_path": str(transcript), "project_dir": str(project)})
                await call("start_subtitle_generation", {"project_dir": str(project)})
                deadline = time.monotonic() + 45
                while True:
                    data = await call("get_subtitle_project", {"project_dir": str(project)})
                    if data["status"] in ("ready", "error"):
                        break
                    assert time.monotonic() < deadline, "Generation timeout"
                    await asyncio.sleep(.1)
                check("word_evidence_generation_completes_with_current_version", data["status"] == "ready" and data["plugin_version"] == json.loads((root / "plugin.json").read_text(encoding="utf8"))["version"])
                check("generated_caption_retains_text_and_evidence", data["total"] == 1 and data["cues"][0]["text"] == "Stay right here" and (project / "transcript.raw.json").is_file() and (project / "transcript.aligned.json").is_file())
                cue = data["cues"][0]
                await call("update_subtitle_cue", {"project_dir": str(project), "cue_id": cue["id"], "text": cue["text"], "reason": "Integration fixture; no human listening claimed"})
                view = await call("review_subtitle_project", {"project_dir": str(project)})
                url = view["url"]
                with urllib.request.urlopen(url, timeout=10) as response:
                    check("bundled_review_html_served", response.status == 200 and b"<html" in response.read().lower())
                for route, key in (("/app.js", "javascript"), ("/style.css", "css"), ("/api/peaks", "waveform"), ("/api/clip", "audio_clip")):
                    from urllib.parse import urlsplit, urlunsplit
                    parts = urlsplit(url)
                    target = urlunsplit((parts.scheme, parts.netloc, route, parts.query, ""))
                    with urllib.request.urlopen(target, timeout=10) as response:
                        check("bundled_review_" + key + "_served", response.status == 200 and bool(response.read()))
                try:
                    urllib.request.urlopen(url.split("?")[0], timeout=10)
                except urllib.error.HTTPError as error:
                    check("review_token_still_required", error.code == 400)
                else:
                    raise AssertionError("Missing review token accepted")
                exported = await call("export_subtitle_srt", {"project_dir": str(project)})
                second = await call("export_subtitle_srt", {"project_dir": str(project)})
                srt = Path(exported["path"])
                check("versioned_srt_and_qc_export_without_overwrite", srt.is_file() and srt.with_suffix(".qc.json").is_file() and exported["path"] != second["path"] and not exported["human_audio_reviewed"])

    script = root / "skills/jianying-draft-editor/scripts/draft_ops.py"
    spec = importlib.util.spec_from_file_location("integration_draft_ops", script)
    draft = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(draft)
    cfg = draft.setting()
    before = draft.read_project(fixture, cfg)
    original_hashes = {rel: draft.sha(fixture / rel) for rel in before["watches"]}
    copied = work / "draft-copy"
    shutil.copytree(fixture, copied, ignore=shutil.ignore_patterns(".locked", "*.staged"))
    baseline = draft.read_project(copied, cfg)
    baseline_hashes = {rel: draft.sha(copied / rel) for rel in baseline["watches"]}

    def command(*args):
        result = subprocess.run([sys.executable, "-X", "utf8", str(script), *map(str, args)], capture_output=True, encoding="utf8", timeout=180)
        value = json.loads(result.stdout)
        assert result.returncode == 0 and value["ok"], (args, value, result.stderr)
        return value["result"]

    staged = work / "draft-write"
    command("prepare-subtitles", "--project", copied, "--srt", srt, "--style", root / "skills/jianying-draft-editor/assets/subtitle-georgia.json", "--track-name", "插件联动验证字幕", "--out", staged)
    command("apply", "--prepared", staged)
    current = draft.read_project(copied, cfg)["doc"]
    track = draft.find_track(current, name="插件联动验证字幕", kind="text")
    check("exported_srt_written_to_native_draft", len(track["segments"]) == 1 and draft.native_text(current, track["segments"][0]) == "Stay right here")
    check("caption_time_and_style_applied", abs(draft.time_range(track["segments"][0])["start"] - 500000) <= 41667 and track["segments"][0]["clip"]["transform"]["y"] == -.42857142857142855)
    check("existing_video_audio_and_manual_tracks_preserved", current["tracks"][:len(baseline["doc"]["tracks"])] == baseline["doc"]["tracks"])
    command("verify", "--project", copied)
    command("restore", "--prepared", staged)
    check("backup_restore_returns_exact_initial_bytes", all(draft.sha(copied / rel) == value for rel, value in baseline_hashes.items()))
    check("original_test_project_unchanged", all(draft.sha(fixture / rel) == value for rel, value in original_hashes.items()))
    result = {"status": "passed", "test_count": len(checks), "checks": checks, "plugin_root": str(root), "exported_srt": str(srt), "scope": "Synthetic word-evidence pipeline, actual stdio MCP calls, HTTP resource checks, native draft write/readback/restore in a copy; no ASR inference, human listening or editor playback."}
    save(work / "integration-report.json", result)
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plugin-root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--fixture-project", required=True)
    parser.add_argument("--workdir", required=True)
    args = parser.parse_args()
    asyncio.run(verify(Path(args.plugin_root).resolve(), Path(args.fixture_project).resolve(), Path(args.workdir).resolve()))
