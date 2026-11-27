#!/usr/bin/env python3
"""Render a checked, sample-aligned sound-effects timeline to a new float WAV."""
import argparse
import array
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction

VERSION = "sfx-timeline/v1"
PRODUCER_VERSION = "1.0.0"


def number(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"{name} must be a finite number in {low}..{high}")
    return value


def samples(seconds, rate):
    return int((Decimal(str(seconds)) * rate).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def invoke(argv):
    result = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=1800)
    if result.returncode:
        raise ValueError("media tool failed: " + result.stderr.decode("utf-8", "replace")[-2000:])
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("timeline")
    parser.add_argument("-o", "--output", required=True)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    args = parser.parse_args()
    ffmpeg = shutil.which(args.ffmpeg)
    ffprobe = shutil.which(args.ffprobe)
    if not ffmpeg or not ffprobe:
        raise ValueError("ffmpeg and ffprobe must be available or supplied explicitly")
    manifest = Path(args.timeline).resolve(strict=True)
    out = Path(args.output).resolve()
    if out.suffix.lower() != ".wav" or out.exists() or out == manifest:
        raise ValueError("output must be a new .wav file distinct from the manifest")
    if not out.parent.is_dir():
        raise ValueError("output directory does not exist")
    manifest_sha256 = digest(manifest)
    manifest_bytes = manifest.read_bytes()
    if hashlib.sha256(manifest_bytes).hexdigest() != manifest_sha256:
        raise ValueError("manifest changed during reading")
    data = json.loads(manifest_bytes.decode("utf-8-sig"), parse_constant=lambda x: (_ for _ in ()).throw(ValueError(f"invalid JSON number {x}")))
    if not isinstance(data, dict) or data.get("interface_version") != VERSION:
        raise ValueError("unsupported interface_version")
    rate = data.get("sample_rate")
    channels = data.get("channels")
    if type(rate) is not int or not 8000 <= rate <= 192000 or type(channels) is not int or channels not in (1, 2):
        raise ValueError("sample_rate must be 8000..192000 and channels must be 1 or 2")
    final_video = data.get("final_video")
    if not isinstance(final_video, str) or not final_video.strip() or "\0" in final_video:
        raise ValueError("final_video must identify the final picture file")
    final_video = (manifest.parent / final_video).resolve(strict=True)
    if not final_video.is_file() or final_video == out or final_video == manifest:
        raise ValueError("final_video must be a real file distinct from output and manifest")
    events = data.get("events")
    if not isinstance(events, list) or not 1 <= len(events) <= 256:
        raise ValueError("events must contain 1..256 entries")
    frozen = {manifest: manifest_sha256, final_video: digest(final_video)}
    sources = {}
    names = set()
    for index, event in enumerate(events):
        if not isinstance(event, dict):
            raise ValueError("event must be an object")
        eid = event.get("id")
        if not isinstance(eid, str) or not eid.strip() or eid in names:
            raise ValueError("event ids must be nonempty and unique")
        names.add(eid)
        check = event.get("existing_audio_check")
        if not isinstance(check, dict) or check.get("status") not in ("absent", "present") or not isinstance(check.get("evidence"), str) or not check["evidence"].strip():
            raise ValueError(f"{eid}: existing_audio_check needs status absent/present and evidence")
        if check["status"] == "present":
            continue
        source_value = event.get("source")
        if not isinstance(source_value, str) or not source_value.strip() or "\0" in source_value:
            raise ValueError(f"{eid}: source must be a file path")
        source = (manifest.parent / source_value).resolve(strict=True)
        if not source.is_file() or source == out or os.path.samefile(source, manifest):
            raise ValueError(f"{eid}: source must be a real audio file distinct from output and manifest")
        sources[index] = source
        if source not in frozen:
            frozen[source] = digest(source)
    video_probe = json.loads(invoke([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration_ts,time_base", "-of", "json", str(final_video)]))
    video_streams = video_probe.get("streams", [])
    if len(video_streams) != 1 or video_streams[0].get("duration_ts") is None or not video_streams[0].get("time_base"):
        raise ValueError("final_video needs a measurable video-stream duration")
    video_duration = Fraction(int(video_streams[0]["duration_ts"])) * Fraction(video_streams[0]["time_base"])
    video_samples = (video_duration.numerator * rate * 2 + video_duration.denominator) // (2 * video_duration.denominator)
    if video_samples < 1 or video_samples > 14400 * rate:
        raise ValueError("final video duration must be within one sample to 4 hours")
    if "duration" in data:
        supplied = number(data["duration"], "duration", 1 / rate, 14400)
        if samples(supplied, rate) != video_samples:
            raise ValueError(f"duration does not match final video: {samples(supplied, rate)} vs {video_samples} samples")
    total = video_samples
    duration = total / rate
    if data.get("tail_policy") not in ("error", "truncate") or type(data.get("allow_overlap")) is not bool:
        raise ValueError("tail_policy must be error/truncate and allow_overlap must be boolean")
    active, skipped = [], []
    with tempfile.TemporaryDirectory(prefix="sfx-timeline-", dir=out.parent) as td:
        for index, event in enumerate(events):
            eid = event.get("id")
            check = event.get("existing_audio_check")
            if check["status"] == "present":
                skipped.append({"id": eid, "existing_audio_check": check})
                continue
            source = sources[index]
            start = samples(number(event.get("at"), f"{eid}.at", 0, duration), rate)
            src_start = samples(number(event.get("source_start", 0), f"{eid}.source_start", 0, 14400), rate)
            gain = number(event.get("gain_db", 0), f"{eid}.gain_db", -90, 24)
            if start >= total:
                raise ValueError(f"{eid}: at is outside the final duration")
            raw = Path(td) / f"{index}.f32"
            invoke([ffmpeg, "-nostdin", "-v", "error", "-i", str(source), "-map", "0:a:0", "-vn", "-ar", str(rate), "-ac", str(channels), "-f", "f32le", "-acodec", "pcm_f32le", "-y", str(raw)])
            size = raw.stat().st_size
            frame_bytes = channels * 4
            if size % frame_bytes:
                raise ValueError(f"{eid}: incomplete decoded sample")
            available = size // frame_bytes
            if src_start >= available:
                raise ValueError(f"{eid}: source_start is outside source")
            length = available - src_start
            if "source_duration" in event:
                length = samples(number(event["source_duration"], f"{eid}.source_duration", 1 / rate, 14400), rate)
                if not length or src_start + length > available:
                    raise ValueError(f"{eid}: source trim extends past decoded source")
            truncated = start + length > total
            if truncated and data["tail_policy"] == "error":
                raise ValueError(f"{eid}: event extends past final duration")
            length = min(length, total - start)
            active.append({"id": eid, "source": str(source), "source_sha256": frozen[source], "source_start_sample": src_start, "at_sample": start, "samples": length, "gain_db": gain, "tail_truncated": truncated, "existing_audio_check": check, "raw": raw, "peak": 0.0})
        if not active:
            raise ValueError("no new events remain after existing-audio checks")
        if not data["allow_overlap"]:
            ordered = sorted(active, key=lambda e: e["at_sample"])
            if any(a["at_sample"] + a["samples"] > b["at_sample"] for a, b in zip(ordered, ordered[1:])):
                raise ValueError("overlapping events are forbidden")
        merged = Path(td) / "mix.f32"
        handles = [open(e["raw"], "rb") for e in active]
        peak = 0.0
        try:
            with open(merged, "wb") as output:
                for pos in range(0, total, 4096):
                    count = min(4096, total - pos)
                    mix = [0.0] * (count * channels)
                    for e, handle in zip(active, handles):
                        left = max(pos, e["at_sample"])
                        right = min(pos + count, e["at_sample"] + e["samples"])
                        if right <= left:
                            continue
                        handle.seek((e["source_start_sample"] + left - e["at_sample"]) * channels * 4)
                        values = array.array("f")
                        values.frombytes(handle.read((right - left) * channels * 4))
                        if sys.byteorder != "little":
                            values.byteswap()
                        if len(values) != (right - left) * channels:
                            raise ValueError(f"{e['id']}: incomplete source read")
                        factor = 10 ** (e["gain_db"] / 20)
                        for j, value in enumerate(values):
                            if not math.isfinite(value):
                                raise ValueError(f"{e['id']}: non-finite audio sample")
                            e["peak"] = max(e["peak"], abs(value))
                            mix[(left - pos) * channels + j] += value * factor
                    peak = max(peak, max(map(abs, mix), default=0.0))
                    if peak > 1.0:
                        raise ValueError(f"sound-effects mix exceeds 0 dBFS (peak {peak:.6f}); reduce event gains")
                    floats = array.array("f", mix)
                    if sys.byteorder != "little":
                        floats.byteswap()
                    output.write(floats.tobytes())
        finally:
            for handle in handles:
                handle.close()
        for e in active:
            if e["peak"] <= 1e-8:
                raise ValueError(f"{e['id']}: selected source interval is silent")
        if peak <= 1e-8:
            raise ValueError("combined sound-effects track is silent")
        wav = Path(td) / "result.wav"
        invoke([ffmpeg, "-nostdin", "-v", "error", "-f", "f32le", "-ar", str(rate), "-ac", str(channels), "-i", str(merged), "-c:a", "pcm_f32le", "-y", str(wav)])
        probed = json.loads(invoke([ffprobe, "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_name,sample_rate,channels,duration_ts,time_base", "-of", "json", str(wav)]))
        stream = probed["streams"][0]
        if stream["codec_name"] != "pcm_f32le" or int(stream["sample_rate"]) != rate or stream["channels"] != channels or int(stream["duration_ts"]) != total or stream["time_base"] != f"1/{rate}":
            raise ValueError("output probe does not match the requested sample count or format")
        for path, original_hash in frozen.items():
            if digest(path) != original_hash:
                raise ValueError(f"input changed during rendering: {path}")
        dest = open(out, "xb")
        try:
            with dest, open(wav, "rb") as src:
                shutil.copyfileobj(src, dest)
        except Exception:
            out.unlink(missing_ok=True)
            raise
        for e in active:
            del e["raw"]
        print(json.dumps({"producer": "ffmpeg-skill/scripts/_sfx_timeline.py", "producer_version": PRODUCER_VERSION, "interface_version": VERSION, "manifest": str(manifest), "manifest_sha256": manifest_sha256, "final_video": str(final_video), "final_video_sha256": frozen[final_video], "output": str(out), "output_sha256": digest(out), "duration_samples": total, "duration_seconds": total / rate, "sample_rate": rate, "channels": channels, "peak_linear": peak, "events": active, "skipped_existing": skipped, "probe": stream}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, TypeError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
