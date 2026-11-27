"""Local MCP tools and a loopback review UI for Subtitle Studio."""

from __future__ import annotations

import json
import secrets
import sys
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from mcp.server.fastmcp import FastMCP

from engine import (edit_cue, export_srt, generate, import_srt, load_project,
                    new_project, quality_check, save_project, split_cue,
                    merge_cues, move_tail, update_reference)

ROOT = Path(__file__).resolve().parent
PLUGIN_VERSION = json.loads((ROOT.parent / "plugin.json").read_text(encoding="utf8"))["version"]
APP = FastMCP("Subtitle Studio")
TOKEN = secrets.token_urlsafe(24)
ALLOWED: set[str] = set()
JOBS: dict[str, dict] = {}
HTTP: ThreadingHTTPServer | None = None


def _safe_project(path: str) -> str:
    resolved = str(Path(path).expanduser().resolve())
    if resolved not in ALLOWED:
        raise PermissionError("Open the project with the review_project tool first")
    return resolved


class Handler(BaseHTTPRequestHandler):
    def log_message(self, message, *args):
        print(message % args, file=sys.stderr)

    def _params(self):
        return parse_qs(urlparse(self.path).query)

    def _check(self):
        params = self._params()
        if params.get("token", [""])[0] != TOKEN:
            raise PermissionError("Invalid review token")
        return params

    def _json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _bytes(self, body, mime):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        try:
            params = self._check()
            path = urlparse(self.path).path
            if path in ("/", "/app.js", "/style.css"):
                name = {"/": "index.html", "/app.js": "app.js", "/style.css": "style.css"}[path]
                mime = {"index.html": "text/html", "app.js": "text/javascript", "style.css": "text/css"}[name]
                return self._bytes((ROOT / "ui" / name).read_bytes(), mime + "; charset=utf-8")
            project_dir = _safe_project(params.get("project", [""])[0])
            project = load_project(project_dir)
            if path == "/api/project":
                return self._json(project)
            if path == "/api/clip":
                start = max(0.0, float(params.get("start", [0])[0]))
                end = float(params.get("end", [start + 4])[0])
                if end <= start or end - start > 20:
                    raise ValueError("Audio clips must be 0–20 seconds")
                audio = Path(project["audio_path"])
                if audio.suffix.lower() != ".wav":
                    raise ValueError("Review clip playback currently supports WAV files")
                with wave.open(str(audio), "rb") as wav:
                    rate = wav.getframerate()
                    wav.setpos(min(wav.getnframes(), int(start * rate)))
                    frames = wav.readframes(min(int((end - start) * rate), wav.getnframes() - wav.tell()))
                    import io
                    buffer = io.BytesIO()
                    with wave.open(buffer, "wb") as out:
                        out.setparams((wav.getnchannels(), wav.getsampwidth(), rate, 0, "NONE", "not compressed"))
                        out.writeframes(frames)
                return self._bytes(buffer.getvalue(), "audio/wav")
            if path == "/api/peaks":
                import numpy as np
                start = max(0.0, float(params.get("start", [0])[0]))
                end = float(params.get("end", [start + 10])[0])
                if end <= start or end - start > 60:
                    raise ValueError("Waveform window must be 0–60 seconds")
                with wave.open(project["audio_path"], "rb") as wav:
                    if wav.getsampwidth() != 2:
                        raise ValueError("Waveform display requires 16-bit WAV")
                    rate = wav.getframerate()
                    wav.setpos(min(wav.getnframes(), int(start * rate)))
                    raw = wav.readframes(min(int((end - start) * rate), wav.getnframes() - wav.tell()))
                    values = np.frombuffer(raw, dtype=np.int16)
                    channels = wav.getnchannels()
                    values = values[:len(values) // channels * channels].reshape(-1, channels)
                    peaks = []
                    for part in np.array_split(values, min(400, max(1, len(values) // 800))):
                        peaks.append(round(float(np.max(np.abs(part.astype(np.int32)))) / 32768, 3) if len(part) else 0)
                return self._json({"peaks": peaks, "start": start, "end": end})
            if path == "/api/video":
                video = project.get("video_path")
                if not video:
                    raise ValueError("No video in this project")
                source = Path(video)
                size = source.stat().st_size
                range_header = self.headers.get("Range", "")
                if range_header.startswith("bytes="):
                    parts = range_header[6:].split("-", 1)
                    first = int(parts[0]) if parts[0] else 0
                    last = min(size - 1, int(parts[1]) if parts[1] else first + 1024 * 1024 - 1)
                else:
                    first, last = 0, min(size - 1, 1024 * 1024 - 1)
                if first > last or first >= size:
                    self.send_error(416)
                    return
                self.send_response(206)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
                self.send_header("Content-Length", str(last - first + 1))
                self.end_headers()
                with source.open("rb") as stream:
                    stream.seek(first)
                    self.wfile.write(stream.read(last - first + 1))
                return
            self.send_error(404)
        except Exception as exc:
            self._json({"error": str(exc)}, 400)

    def do_POST(self):
        try:
            params = self._check()
            project_dir = _safe_project(params.get("project", [""])[0])
            length = int(self.headers.get("Content-Length", "0"))
            if length > 1_000_000:
                raise ValueError("Request too large")
            data = json.loads(self.rfile.read(length) or b"{}")
            path = urlparse(self.path).path
            if path == "/api/cue":
                return self._json(edit_cue(project_dir, int(data["id"]), data.get("text"),
                                           data.get("start"), data.get("end"),
                                           data.get("approved"), data.get("reason", "review UI")))
            if path == "/api/export":
                return self._json(export_srt(project_dir))
            self.send_error(404)
        except Exception as exc:
            self._json({"error": str(exc)}, 400)


def _http_server() -> ThreadingHTTPServer:
    global HTTP
    if HTTP is None:
        HTTP = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=HTTP.serve_forever, daemon=True).start()
    return HTTP


@APP.tool()
def create_subtitle_project(audio_path: str, script_path: str | None = None,
                            script_text: str | None = None, video_path: str | None = None,
                            project_dir: str | None = None, transcript_path: str | None = None,
                            settings: dict | None = None) -> dict:
    """Create a local subtitle project. Script accepts TXT, DOCX, or JSON dialogue lines.
    transcript_path optionally reuses a word-timed JSON/JSONL transcript."""
    project = new_project(audio_path, script_path, script_text, video_path,
                          project_dir, transcript_path, settings)
    return {"project_dir": project["project_dir"], "script_lines": len(project["script"]),
            "settings": project["settings"]}


@APP.tool()
def start_subtitle_generation(project_dir: str, replace_existing: bool = False) -> dict:
    """Generate locally, retaining raw word timing. Set replace_existing only for an authorized regeneration of edits."""
    folder = str(Path(project_dir).expanduser().resolve())
    if folder in JOBS and JOBS[folder]["status"] == "running":
        return JOBS[folder]
    load_project(folder)
    JOBS[folder] = {"status": "running", "project_dir": folder}
    def work():
        try:
            JOBS[folder] = {"status": "ready", "project_dir": folder,
                            "quality": generate(folder, replace_existing)}
        except Exception as exc:
            JOBS[folder] = {"status": "error", "project_dir": folder, "error": str(exc)}
    threading.Thread(target=work, daemon=True).start()
    return JOBS[folder]


@APP.tool()
def get_subtitle_project(project_dir: str, flagged_only: bool = False,
                         offset: int = 0, limit: int = 100) -> dict:
    """Inspect generation status, subtitle cues, and quality flags."""
    project = load_project(project_dir)
    cues = project["cues"]
    if flagged_only:
        cues = [cue for cue in cues if cue["flags"]]
    return {"status": project["status"], "error": project.get("error"),
            "project_dir": project["project_dir"], "quality": project.get("quality"),
            "warnings": project.get("warnings", []), "total": len(cues),
            "script_reference": project.get("script_reference"),
            "glossary": project.get("glossary", []), "name_audit": project.get("name_audit", []),
            "review": project.get("review", {}), "plugin_version": PLUGIN_VERSION,
            "cues": cues[max(0, offset):max(0, offset) + min(max(limit, 1), 500)]}


@APP.tool()
def import_subtitle_srt(project_dir: str, srt_path: str, replace_existing: bool = False) -> dict:
    """Load an existing SRT into a project for review and versioned export."""
    return import_srt(project_dir, srt_path, replace_existing)


@APP.tool()
def update_subtitle_reference(project_dir: str, script_path: str | None = None,
                              script_text: str | None = None, names: list[str] | None = None) -> dict:
    """Use the current script and canonical names; preserve existing captions and audit the reference change."""
    return update_reference(project_dir, script_path, script_text, names)


@APP.tool()
def split_subtitle_cue(project_dir: str, cue_id: int, word_index: int, split_time: float,
                        left_end: float | None = None, reason: str = "verified speaker or breath boundary") -> dict:
    """Split before zero-based word_index, with measured times. Separate left_end keeps a breath gap. Audit both parts."""
    return split_cue(project_dir, cue_id, word_index, split_time, left_end, reason)


@APP.tool()
def merge_subtitle_cues(project_dir: str, first_id: int, second_id: int,
                         reason: str = "verified same-speaker continuation") -> dict:
    """Merge adjacent same-speaker captions without crossing a verified pause; preserve words and audit history."""
    return merge_cues(project_dir, first_id, second_id, reason)


@APP.tool()
def move_subtitle_tail(project_dir: str, cue_id: int, word_count: int,
                        source_end: float | None = None, target_start: float | None = None,
                        reason: str = "premature next-speaker prefix") -> dict:
    """Move trailing words to the following caption, such as Thanks before a long silence; supply verified new times."""
    return move_tail(project_dir, cue_id, word_count, source_end, target_start, reason)


@APP.tool()
def update_subtitle_cue(project_dir: str, cue_id: int, text: str | None = None,
                        start: float | None = None, end: float | None = None,
                        approved: bool | None = None, reason: str = "manual review") -> dict:
    """Edit one cue; preserve its previous value and reason in the project audit log."""
    return edit_cue(project_dir, cue_id, text, start, end, approved, reason)


@APP.tool()
def export_subtitle_srt(project_dir: str, destination: str | None = None) -> dict:
    """Export a unique UTF-8 SRT and a QC JSON report without overwriting prior versions."""
    return export_srt(project_dir, destination)


@APP.tool()
def review_subtitle_project(project_dir: str) -> dict:
    """Open a local review view with waveform, audio playback, portrait preview, and cue editing."""
    folder = str(Path(project_dir).expanduser().resolve())
    load_project(folder)
    ALLOWED.add(folder)
    server = _http_server()
    from urllib.parse import urlencode
    url = f"http://127.0.0.1:{server.server_port}/?{urlencode({'token': TOKEN, 'project': folder})}"
    return {"url": url, "project_dir": folder,
            "message": "Open the URL in a browser on this computer; it stays local."}


if __name__ == "__main__":
    APP.run(transport="stdio")
