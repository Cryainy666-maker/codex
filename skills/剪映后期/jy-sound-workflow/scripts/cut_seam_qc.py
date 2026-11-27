"""Read-only FFmpeg checks for a rendered preview and declared edit seams."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def run(command: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
    result = subprocess.run(command, capture_output=True, timeout=timeout)
    if result.returncode:
        detail = result.stderr.decode("utf-8", "replace")[-1500:]
        raise ValueError(detail or f"Command failed with exit code {result.returncode}")
    return result


def seam_seconds(path: Path) -> list[float]:
    value = read_json(path)
    if isinstance(value, dict):
        values = value.get("seams_us", value.get("seams", []))
    else:
        values = value
    if not isinstance(values, list):
        raise ValueError("Seam input must contain seams_us or an array")
    result = []
    for item in values:
        if isinstance(item, dict):
            item = item.get("target_us", item.get("start_us"))
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            raise ValueError("Seam values must be numeric microseconds")
        seconds = float(item) / 1_000_000 if isinstance(item, int) or abs(float(item)) >= 1000 else float(item)
        if seconds < 0:
            raise ValueError("Seam values cannot be negative")
        result.append(round(seconds, 6))
    return sorted(set(result))


def probe(video: Path, ffprobe: Path) -> dict:
    raw = run([str(ffprobe), "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)]).stdout
    data = json.loads(raw)
    stream_rows = data.get("streams", [])
    streams = {row.get("codec_type"): row for row in stream_rows}
    if len([row for row in stream_rows if row.get("codec_type") == "video"]) != 1 or len(
        [row for row in stream_rows if row.get("codec_type") == "audio"]
    ) != 1:
        raise ValueError("Preview must contain one video stream and one audio stream")
    rate = streams["video"].get("r_frame_rate", "")
    try:
        numerator, denominator = map(int, rate.split("/"))
        fps = numerator / denominator
    except (ValueError, ZeroDivisionError):
        raise ValueError("Preview has no usable video frame rate") from None
    return {"streams": streams, "fps": fps, "duration": float(data["format"]["duration"])}


def decode_check(video: Path, ffmpeg: Path) -> tuple[float | None, list[dict]]:
    result = run([
        str(ffmpeg), "-nostdin", "-hide_banner", "-v", "info", "-xerror", "-i", str(video),
        "-map", "0:v:0", "-map", "0:a:0", "-vf", "blackdetect=d=0.10:pix_th=0.10",
        "-af", "astats", "-f", "null", "-",
    ])
    log = result.stderr.decode("utf-8", "replace")
    peaks = [float(value) for value in re.findall(r"Peak level dB:\s*(-?[0-9.]+)", log)]
    black = [
        {"start": float(start), "end": float(end), "duration": float(duration)}
        for start, end, duration in re.findall(
            r"black_start:([0-9.]+) black_end:([0-9.]+) black_duration:([0-9.]+)", log
        )
    ]
    return (peaks[-1] if peaks else None), black


def sample_seams(video: Path, seams: list[float], duration: float, output: Path, ffmpeg: Path) -> list[str]:
    if output.exists():
        raise ValueError(f"Use a new frames directory: {output}")
    output.mkdir(parents=True)
    paths = []
    for index, point in enumerate(seams, 1):
        for label, offset in (("before", -0.15), ("at", 0), ("after", 0.15)):
            sample = point + offset
            if sample >= duration:
                continue
            target = output / f"seam_{index:03d}_{label}_{point:.3f}.jpg"
            run([
                str(ffmpeg), "-nostdin", "-v", "error", "-ss", f"{max(0, sample):.6f}",
                "-i", str(video), "-frames:v", "1", "-q:v", "2", str(target),
            ])
            if not target.is_file() or target.stat().st_size == 0:
                raise ValueError(f"No seam frame was decoded: {target}")
            paths.append(str(target.resolve()))
    return paths


def qc(args) -> dict:
    video = Path(args.preview).resolve(strict=True)
    seam_file = Path(args.seams).resolve(strict=True)
    report = Path(args.report).resolve()
    ffmpeg = Path(args.ffmpeg).resolve(strict=True)
    ffprobe = Path(args.ffprobe).resolve(strict=True)
    if report.exists():
        raise ValueError("QC report must be a new file")
    seams = seam_seconds(seam_file)
    details = probe(video, ffprobe)
    peak, black = decode_check(video, ffmpeg)
    expected_duration = None
    timeline_sha = None
    if args.timeline:
        timeline_path = Path(args.timeline).resolve(strict=True)
        timeline_sha = sha(timeline_path)
        timeline = read_json(timeline_path)
        expected_duration = float(timeline["duration"]) / 1_000_000
    frames = sample_seams(video, seams, details["duration"], Path(args.frames_dir).resolve(), ffmpeg) if args.frames_dir else []
    issues = []
    if peak is None:
        issues.append("NO_AUDIO_PEAK_MEASURED")
    if black:
        issues.append("BLACK_FRAME_CANDIDATE")
    if expected_duration is not None and abs(details["duration"] - expected_duration) > max(0.06, 2 / details["fps"]):
        issues.append("DURATION_DIFFERS_FROM_TIMELINE")
    result = {
        "schema_version": 1,
        "preview": str(video),
        "preview_sha256": sha(video),
        "seams_sha256": sha(seam_file),
        "dependencies": {"ffmpeg": sha(ffmpeg), "ffprobe": sha(ffprobe)},
        "timeline_sha256": timeline_sha,
        "seams_seconds": seams,
        "fps": details["fps"],
        "duration_seconds": details["duration"],
        "expected_duration_seconds": expected_duration,
        "peak_dbfs": peak,
        "black_intervals": black,
        "frames": frames,
        "issues": issues,
        "full_decode": True,
        "technical_status": "needs_review" if issues else "passed",
        "visual_review": "required for declared seams and reported candidates",
        "subjective_audio_listening": False,
    }
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", required=True)
    parser.add_argument("--seams", required=True)
    parser.add_argument("--report", required=True)
    parser.add_argument("--ffmpeg", required=True)
    parser.add_argument("--ffprobe", required=True)
    parser.add_argument("--frames-dir")
    parser.add_argument("--timeline")
    args = parser.parse_args()
    try:
        print(json.dumps(qc(args), ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"cut_seam_qc: {error}\n")


if __name__ == "__main__":
    main()
