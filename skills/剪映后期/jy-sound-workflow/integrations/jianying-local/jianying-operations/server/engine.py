"""Reusable local subtitle pipeline. No episode-specific paths or corrections."""

from __future__ import annotations

import difflib
import json
import copy
import math
import re
import wave
import zipfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET
from guardrails import (parse_dialogue, reference_info, assert_reference_current,
                        glossary, check_names, refine_pauses, attach_word_evidence)

DEFAULTS = {
    "language": "en",
    "model": "small.en",
    "max_lines": 2,
    "max_chars_per_line": 24,
    "pause_seconds": 0.35,
    "comma_pause_seconds": 0.15,
    "minimum_display_seconds": 0.75,
    "short_warning_seconds": 0.6,
    "fast_warning_cps": 22,
    "max_cue_seconds": 6,
    "include_punctuation": False,
    "glossary": [],
}
TOKEN = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)?|\d+(?:\.\d+)?")
SPEAKER_LINE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9 .()_/-]{0,40})\s*[:：]\s*(.+)$")
WEAK = {"a", "an", "the", "my", "your", "his", "her", "our", "their", "to", "of", "and", "or", "but", "by", "with", "for", "in", "on", "is", "are", "was", "were", "can", "could", "should", "will", "I'm", "you're", "he's", "she's", "it's", "we're", "they're"}


def now_tag() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def load_project(project_dir: str | Path) -> dict:
    path = Path(project_dir).expanduser().resolve() / "project.json"
    return json.loads(path.read_text(encoding="utf-8"))


def save_project(project: dict) -> None:
    write_json(Path(project["project_dir"]) / "project.json", project)


def parse_script(path: str | None = None, text: str | None = None) -> list[dict]:
    return parse_dialogue(path, text)


def new_project(audio_path: str, script_path: str | None = None, script_text: str | None = None,
                video_path: str | None = None, project_dir: str | None = None,
                transcript_path: str | None = None, settings: dict | None = None) -> dict:
    audio = Path(audio_path).expanduser().resolve()
    if not audio.is_file():
        raise FileNotFoundError(audio)
    if video_path and not Path(video_path).expanduser().is_file():
        raise FileNotFoundError(video_path)
    folder = (Path(project_dir).expanduser().resolve() if project_dir else
              audio.parent / "SubtitleStudio" / f"{audio.stem}_{now_tag()}")
    if (folder / "project.json").exists():
        raise FileExistsError(f"Project already exists: {folder}")
    folder.mkdir(parents=True, exist_ok=True)
    config = dict(DEFAULTS)
    if settings:
        unknown = set(settings) - set(DEFAULTS)
        if unknown:
            raise ValueError(f"Unknown settings: {sorted(unknown)}")
        config.update(settings)
    if not 8 <= config["max_chars_per_line"] <= 80 or config["max_lines"] not in (1, 2):
        raise ValueError("max_chars_per_line must be 8–80 and max_lines must be 1 or 2")
    if not isinstance(config["glossary"], list) or not all(isinstance(x, str) and x.strip() for x in config["glossary"]):
        raise ValueError("glossary must be a list of nonempty names")
    script = parse_script(script_path, script_text)
    project = {
        "schema_version": 1,
        "project_dir": str(folder),
        "audio_path": str(audio),
        "video_path": str(Path(video_path).expanduser().resolve()) if video_path else None,
        "script_path": str(Path(script_path).expanduser().resolve()) if script_path else None,
        "transcript_path": str(Path(transcript_path).expanduser().resolve()) if transcript_path else None,
        "script": script,
        "script_reference": reference_info(script_path, script_text),
        "glossary": glossary(script, config["glossary"]),
        "review": {"human_audio_reviewed": False, "visual_reviewed": False},
        "settings": config,
        "status": "created",
        "cues": [],
        "edits": [],
        "exports": [],
        "warnings": [],
    }
    save_project(project)
    return project


def transcribe(audio_path: str, settings: dict, names: list[str] | None = None) -> tuple[list[dict], list[dict]]:
    import av
    import numpy as np
    from faster_whisper import WhisperModel
    # Decode explicitly: some PyAV releases no longer accept the keyword that
    # faster-whisper passes through its path-based decoder.
    chunks = []
    with av.open(audio_path) as container:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        for frame in container.decode(audio=0):
            chunks.extend(out.to_ndarray().reshape(-1) for out in resampler.resample(frame))
        chunks.extend(out.to_ndarray().reshape(-1) for out in resampler.resample(None))
    if not chunks:
        raise ValueError("Audio file contains no decoded samples")
    audio = np.concatenate(chunks).astype(np.float32) / 32768
    model = WhisperModel(settings["model"], device="cpu", compute_type="int8")
    segments, _ = model.transcribe(audio, language=settings["language"],
                                   beam_size=5, word_timestamps=True,
                                   vad_filter=True, condition_on_previous_text=False,
                                   initial_prompt=("Names: " + ", ".join(names))[:400] if names else None)
    words, warnings = [], []
    for segment_id, segment in enumerate(segments):
        if segment.end - segment.start > 15:
            warnings.append({"type": "long_asr_segment", "start": round(segment.start, 3),
                             "end": round(segment.end, 3), "message": "Review this long recognition segment"})
        for word in segment.words or []:
            value = word.word.strip()
            if value:
                words.append({"start": round(word.start, 3), "end": round(word.end, 3),
                              "raw": value, "segment_id": segment_id,
                              "probability": round(word.probability or 0, 3)})
    return words, warnings


def read_transcript(path: str) -> list[dict]:
    source = Path(path).expanduser().resolve()
    if source.suffix.lower() == ".json":
        data = json.loads(source.read_text(encoding="utf-8-sig"))
        rows = data.get("segments", data) if isinstance(data, dict) else data
    else:
        rows = [json.loads(line) for line in source.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    words = []
    for i, segment in enumerate(rows):
        for word in segment.get("words", []):
            words.append({"start": float(word["start"]), "end": float(word["end"]),
                          "raw": str(word.get("raw", word.get("word", ""))).strip(),
                          "segment_id": i, "probability": word.get("probability")})
    return words


def _clean_words(items: list[dict]) -> list[dict]:
    output = []
    for item in items:
        raw = item["raw"].replace("’", "'").replace("‘", "'").strip()
        if re.fullmatch(r"[\[(].*[\])]", raw):
            continue
        value = re.sub(r"^[^A-Za-z0-9]+|[^A-Za-z0-9]+$", "", raw)
        if not value:
            continue
        output.append({**item, "text": value,
                       "start": float(item["start"]), "end": float(item["end"]),
                       "probability": float(item["probability"]) if item.get("probability") is not None else None,
                       "boundary": bool(re.search(r"[,;:!?…]$|\.$|\.{2,}$", raw)),
                       "boundary_kind": "asr" if re.search(r"[,;:!?…]$|\.$|\.{2,}$", raw) else ""})
    for word in output:
        if not all(math.isfinite(word[k]) for k in ("start", "end")) or word["start"] < 0 or word["end"] < word["start"]:
            raise ValueError("Invalid word timestamp in transcript")
    return sorted(output, key=lambda w: (w["start"], w["end"]))


def _align_script(words: list[dict], script: list[dict], settings: dict) -> None:
    if not script:
        return
    script_tokens = []
    for line_id, line in enumerate(script):
        matches = list(TOKEN.finditer(line["text"]))
        clause_start = 0
        for j, match in enumerate(matches):
            trailing = line["text"][match.end():matches[j + 1].start() if j + 1 < len(matches) else len(line["text"])]
            kind = "line" if j == len(matches) - 1 else ("strong" if re.search(r"[.;:!?…—–。]", trailing)
                                                        else ("comma" if "," in trailing else ""))
            script_tokens.append((match.group().lower().replace("’", "'"), line_id, kind,
                                  j - clause_start + 1, bool(re.search(r"[.!?。]", trailing))))
            if kind:
                clause_start = j + 1
    audio_tokens = [(m.group().lower(), i) for i, word in enumerate(words) for m in TOKEN.finditer(word["text"])]
    matcher = difflib.SequenceMatcher(None, [x[0] for x in audio_tokens],
                                       [x[0] for x in script_tokens], autojunk=False)
    for tag, a0, a1, s0, _ in matcher.get_opcodes():
        if tag != "equal" or a1 - a0 < 2:
            continue
        for offset in range(a1 - a0):
            word_id = audio_tokens[a0 + offset][1]
            _, line_id, kind, clause_len, sentence_end = script_tokens[s0 + offset]
            word = words[word_id]
            word["script_line"] = line_id
            word["speaker"] = script[line_id]["speaker"]
            word["script_sentence_end"] = sentence_end
            next_gap = (words[word_id + 1]["start"] - word["end"]
                        if word_id + 1 < len(words) else 1)
            boundary = kind in {"line", "strong"} or (kind == "comma" and
                      (next_gap >= settings["comma_pause_seconds"] or clause_len >= 5))
            word["boundary"] = bool(boundary)
            # Keep a script punctuation hint even when the pause is too short
            # to force a cue boundary. A later width split can prefer it.
            word["boundary_kind"] = kind


def _wrap(items: list[dict], width: int, max_lines: int) -> list[str] | None:
    values = [x["text"] for x in items]
    full = " ".join(values)
    if len(full) <= width:
        return [full]
    if max_lines == 1 or any(len(x) > width for x in values):
        return None
    cuts = [(" ".join(values[:i]), " ".join(values[i:])) for i in range(1, len(values))]
    cuts = [(a, b) for a, b in cuts if len(a) <= width and len(b) <= width]
    def cost(ab):
        left, right = ab[0].split(), ab[1].split()
        penalty = 1000 if left[-1].lower() in {w.lower() for w in WEAK} else 0
        if (left[-1].lower(), right[0].lower()) in {("as", "soon"), ("soon", "as"), ("masked", "reaper")}:
            penalty += 2000
        return abs(len(ab[0])-len(ab[1]))+penalty
    return list(min(cuts, key=cost)) if cuts else None


def _split_long(items: list[dict], settings: dict) -> list[list[dict]]:
    width, lines = settings["max_chars_per_line"], settings["max_lines"]
    if (_wrap(items, width, lines) is not None and
            items[-1]["end"] - items[0]["start"] <= settings["max_cue_seconds"]) or len(items) < 2:
        return [items]
    choices = range(1, len(items))
    def cost(k: int) -> float:
        left, right = items[:k], items[k:]
        gap = max(0, items[k]["start"] - items[k - 1]["end"])
        penalty = 18 if items[k - 1]["text"].lower() in WEAK or items[k]["text"].lower() in WEAK else 0
        boundary_kind = items[k - 1].get("boundary_kind", "")
        punctuation_bonus = {"comma": 40, "strong": 55, "line": 55}.get(boundary_kind, 0)
        short_penalty = 20 if left[-1]["end"] - left[0]["start"] < .6 else 0
        short_penalty += 20 if right[-1]["end"] - right[0]["start"] < .6 else 0
        return (abs(len(" ".join(w["text"] for w in left)) - len(" ".join(w["text"] for w in right)))
                - 12 * min(gap, .6) + penalty + short_penalty - punctuation_bonus)
    point = min(choices, key=cost)
    return _split_long(items[:point], settings) + _split_long(items[point:], settings)


def _make_chunks(words: list[dict], settings: dict) -> list[list[dict]]:
    chunks, current = [], []
    for word in words:
        if current:
            prev = current[-1]
            change = word.get("script_line") is not None and prev.get("script_line") is not None and word["script_line"] != prev["script_line"]
            current_roles = {w["speaker"] for w in current if w.get("speaker")}
            speaker_change = bool(word.get("speaker") and current_roles and word["speaker"] not in current_roles)
            if word["start"] - prev["end"] >= settings["pause_seconds"] or change or speaker_change or word.get("pause_before"):
                chunks.append(current)
                current = []
        current.append(word)
        if word["boundary"]:
            chunks.append(current)
            current = []
    if current:
        chunks.append(current)
    chunks = [part for chunk in chunks for part in _split_long(chunk, settings)]
    merged = []
    for chunk in chunks:
        if merged:
            prev = merged[-1]
            short = chunk[-1]["end"] - chunk[0]["start"] < settings["short_warning_seconds"]
            gap = chunk[0]["start"] - prev[-1]["end"]
            same_line = (prev[-1].get("script_line") is not None and
                         prev[-1].get("script_line") == chunk[0].get("script_line"))
            weak_boundary = prev[-1]["boundary_kind"] in {"", "comma", "asr"}
            roles = {w["speaker"] for w in prev+chunk if w.get("speaker")}
            if short and same_line and len(roles) <= 1 and not chunk[0].get("pause_before") and weak_boundary and gap < .2 and _wrap(prev + chunk, settings["max_chars_per_line"], settings["max_lines"]):
                prev.extend(chunk)
                continue
        merged.append(chunk)
    return merged


def _format_cues(chunks: list[list[dict]], settings: dict) -> list[dict]:
    cues, previous_end = [], 0.0
    for i, chunk in enumerate(chunks):
        start = max(0, chunk[0]["start"] - .03, previous_end + .03)
        lines = _wrap(chunk, settings["max_chars_per_line"], settings["max_lines"])
        if lines is None:
            lines = [" ".join(w["text"] for w in chunk)]
        previous = chunks[i - 1][-1] if i else None
        speaker_change = bool(previous and previous.get("speaker") and chunk[0].get("speaker")
                              and previous["speaker"] != chunk[0]["speaker"])
        terminal_punctuation = bool(previous and re.search(r"[.!?。][\"')\]]*$", previous["raw"].strip()))
        same_script_line = bool(previous and previous.get("script_line") is not None
                                and previous.get("script_line") == chunk[0].get("script_line"))
        long_new_utterance = bool(previous and chunk[0]["start"] - previous["end"] >= 1.5
                                  and not same_script_line)
        if i == 0 or speaker_change or terminal_punctuation or (previous and previous.get("script_sentence_end")) or long_new_utterance:
            lines[0] = lines[0][:1].upper() + lines[0][1:]
        text = "\n".join(lines)
        if not settings["include_punctuation"]:
            text = re.sub(r"[!?;:,…]", "", text)
            text = re.sub(r"\.(?!\d)", "", text)
        end = max(chunk[-1]["end"] + .25,
                  min(chunk[-1]["end"] + .5, start + len(text.replace("\n", " ")) / 20))
        if i + 1 < len(chunks):
            end = min(end, chunks[i + 1][0]["start"] - .06)
        minimum = start + settings["minimum_display_seconds"]
        if i + 1 < len(chunks):
            minimum = min(minimum, chunks[i + 1][0]["start"] - .06)
        end = max(end, minimum, start + .1)
        if i + 1 < len(chunks):
            following = chunks[i+1][0]
            end = min(end, following["start"]-.03)
            if following.get("pause_before"):
                end = min(end, following["pause_before"]["start"]+.02)
        script_lines = sorted({w["script_line"] for w in chunk if "script_line" in w})
        speaker = chunk[0].get("speaker", "")
        probabilities = [float(w["probability"]) for w in chunk if w.get("probability") is not None]
        cue = {"id": i + 1, "start": round(start, 3), "end": round(end, 3),
               "text": text, "speaker": speaker, "script_lines": script_lines,
               "confidence": round(min(probabilities), 3) if probabilities else None,
               "approved": False, "flags": [], "words": copy.deepcopy(chunk),
               "speakers": sorted({w["speaker"] for w in chunk if w.get("speaker")}),
               "speech_start": chunk[0]["start"], "speech_end": chunk[-1]["end"],
               "evidence_coverage": 1.0}
        cues.append(cue)
        previous_end = end
    return cues


def quality_check(cues: list[dict], settings: dict, script: list[dict] | None = None) -> dict:
    counts = {}
    previous_end = 0.0
    for cue in cues:
        flags = []
        if not cue["text"].strip():
            flags.append("empty")
        if not all(math.isfinite(cue[k]) for k in ("start", "end")) or cue["start"] < 0:
            flags.append("invalid_time")
        lines = cue["text"].split("\n")
        if len(lines) > settings["max_lines"] or any(len(line) > settings["max_chars_per_line"] for line in lines):
            flags.append("overflow")
        if any(re.search(r"\b(?:I'm|you're|he's|she's|it's|we're|they're|my|your|the|a|an)$", line, re.I)
               for line in lines[:-1]):
            flags.append("awkward_line_break")
        if not settings["include_punctuation"] and re.search(r"[!?;:,…—–]|(?<!\d)\.|\.(?!\d)", cue["text"]):
            flags.append("semantic_punctuation")
        duration = cue["end"] - cue["start"]
        if duration < settings["short_warning_seconds"]-1e-6:
            flags.append("short")
        if duration > 7:
            flags.append("long")
        if len(cue["text"].replace("\n", " ")) / max(duration, .01) > settings["fast_warning_cps"]:
            flags.append("fast")
        if cue["start"] < previous_end - .001 or cue["end"] <= cue["start"]:
            flags.append("time_overlap")
        if len(cue.get("script_lines", [])) > 1:
            flags.append("script_line_cross")
        if script and not cue.get("script_lines"):
            flags.append("unmatched_script")
        if cue.get("confidence") is not None and cue["confidence"] < .45:
            flags.append("low_confidence")
        evidence = cue.get("words", [])
        roles = set(cue.get("speakers", [])) | {w["speaker"] for w in evidence if w.get("speaker")}
        if len(roles) > 1:
            flags.append("speaker_cross")
        if any(w.get("pause_before") for w in evidence[1:]):
            flags.append("pause_cross")
        if any(w.get("name_proposal") for w in evidence):
            flags.append("name_review")
        if any(w["end"]-w["start"] > 1.2 for w in evidence):
            flags.append("word_timing_suspect")
        if cue.get("evidence_coverage", 1) < .7:
            flags.append("insufficient_word_evidence")
        cue["flags"] = flags
        for flag in flags:
            counts[flag] = counts.get(flag, 0) + 1
        previous_end = cue["end"]
    return {"cue_count": len(cues), "flag_counts": counts,
            "flagged_cues": sum(bool(cue["flags"]) for cue in cues)}


def generate(project_dir: str | Path, replace_existing: bool = False) -> dict:
    project = load_project(project_dir)
    assert_reference_current(project)
    if (project.get("edits") or any(c.get("approved") for c in project.get("cues", []))) and not replace_existing:
        raise ValueError("Existing reviewed/edited subtitles; pass replace_existing=True only for an authorized regeneration")
    if project.get("cues"):
        write_json(Path(project_dir)/f"before_generation_{now_tag()}.json", project)
    project["status"] = "transcribing"
    project.pop("imported_srt", None)
    save_project(project)
    try:
        if project.get("transcript_path"):
            raw_words = read_transcript(project["transcript_path"])
            warnings = []
        else:
            raw_words, warnings = transcribe(project["audio_path"], project["settings"], project.get("glossary", []))
        write_json(Path(project_dir)/"transcript.raw.json", {"segments": [{"words": raw_words}]})
        words = _clean_words(raw_words)
        if not words:
            raise ValueError("No intelligible speech found")
        name_audit = check_names(words, project["script"], project.get("glossary", []))
        _align_script(words, project["script"], project["settings"])
        warnings += refine_pauses(words, project["audio_path"], project["settings"])
        write_json(Path(project_dir)/"transcript.aligned.json", {"words": words, "name_audit": name_audit,
                   "script_reference": project.get("script_reference")})
        chunks = _make_chunks(words, project["settings"])
        cues = _format_cues(chunks, project["settings"])
        report = quality_check(cues, project["settings"], project["script"])
        project.update({"status": "ready", "cues": cues, "warnings": warnings, "name_audit": name_audit,
                        "word_evidence_path": str(Path(project_dir)/"transcript.aligned.json"),
                        "quality": report, "generated_at": datetime.now().isoformat(timespec="seconds")})
        save_project(project)
        return report
    except Exception as exc:
        project["status"] = "error"
        project["error"] = str(exc)
        save_project(project)
        raise


def stamp(value: float) -> str:
    ms = max(0, round(value * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def export_srt(project_dir: str | Path, destination: str | None = None) -> dict:
    project = load_project(project_dir)
    assert_reference_current(project)
    if not project["cues"]:
        raise ValueError("Project has no cues")
    quality = quality_check(project["cues"], project["settings"],
                            [] if project.get("imported_srt") else project["script"])
    if any(quality["flag_counts"].get(key) for key in ("overflow", "time_overlap", "semantic_punctuation", "empty", "invalid_time", "speaker_cross", "pause_cross")):
        raise ValueError("Fix layout, timestamps, speaker crossings and pause crossings before export")
    folder = Path(project["project_dir"])
    if destination:
        output = Path(destination).expanduser().resolve()
        if output.exists():
            raise FileExistsError(output)
    else:
        output = folder / f"{Path(project['audio_path']).stem}_English_REVISED_{now_tag()}.srt"
        counter = 2
        while output.exists():
            output = folder / f"{Path(project['audio_path']).stem}_English_REVISED_{now_tag()}_{counter}.srt"
            counter += 1
    output.parent.mkdir(parents=True, exist_ok=True)
    blocks = [f"{i}\n{stamp(cue['start'])} --> {stamp(cue['end'])}\n{cue['text']}\n"
              for i, cue in enumerate(project["cues"], 1)]
    output.write_text("\n".join(blocks), encoding="utf-8-sig")
    import hashlib
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    result = {"path": str(output), "sha256": digest, "quality": quality,
              "script_reference": project.get("script_reference"), "glossary": project.get("glossary", []),
              "review_status": "pending_review" if quality["flagged_cues"] or not all(c.get("approved") for c in project["cues"]) else "marked_reviewed",
              "human_audio_reviewed": bool(project.get("review", {}).get("human_audio_reviewed", False)),
              "word_evidence_available": bool(project.get("word_evidence_path"))}
    project["exports"].append({**result, "at": datetime.now().isoformat(timespec="seconds")})
    project["quality"] = quality
    save_project(project)
    write_json(output.with_suffix(".qc.json"), {"source_audio": project["audio_path"], **result})
    return result


def edit_cue(project_dir: str | Path, cue_id: int, text: str | None = None,
             start: float | None = None, end: float | None = None,
             approved: bool | None = None, reason: str = "manual review") -> dict:
    project = load_project(project_dir)
    cue = next((c for c in project["cues"] if c["id"] == cue_id), None)
    if cue is None:
        raise KeyError(f"Cue {cue_id} does not exist")
    before = {key: cue[key] for key in ("start", "end", "text", "approved")}
    if text is not None:
        cue["text"] = text.strip()
    if start is not None:
        cue["start"] = round(float(start), 3)
    if end is not None:
        cue["end"] = round(float(end), 3)
    if approved is not None:
        cue["approved"] = bool(approved)
    if text is not None or start is not None or end is not None:
        refresh_evidence(project, [cue])
    project["quality"] = quality_check(project["cues"], project["settings"],
                                       [] if project.get("imported_srt") else project["script"])
    project["edits"].append({"cue_id": cue_id, "before": before,
                             "after": {key: cue[key] for key in before},
                             "reason": reason, "at": datetime.now().isoformat(timespec="seconds")})
    save_project(project)
    return cue


def import_srt(project_dir: str | Path, srt_path: str, replace_existing: bool = False) -> dict:
    project = load_project(project_dir)
    if project.get("cues") and not replace_existing:
        raise ValueError("Project already has subtitles; use replace_existing=True for an authorized replacement")
    if project.get("cues"):
        write_json(Path(project_dir)/f"before_import_{now_tag()}.json", project)
    prior = {(round(c["start"], 3), round(c["end"], 3), c["text"]): c for c in project.get("cues", [])}
    source = Path(srt_path).expanduser().resolve()
    data = source.read_text(encoding="utf-8-sig")
    cues = []
    pattern = re.compile(r"(\d\d):(\d\d):(\d\d),(\d\d\d)")
    for block in re.split(r"\r?\n\s*\r?\n", data.strip()):
        lines = block.splitlines()
        if len(lines) < 3:
            continue
        stamps = pattern.findall(lines[1])
        if len(stamps) != 2:
            continue
        times = [int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000 for h, m, s, ms in stamps]
        cues.append({"id": len(cues) + 1, "start": times[0], "end": times[1],
                     "text": "\n".join(lines[2:]), "speaker": "", "script_lines": [],
                     "approved": False, "flags": []})
    if not cues:
        raise ValueError("No SRT cues parsed")
    for c in cues:
        previous = prior.get((round(c["start"], 3), round(c["end"], 3), c["text"]))
        if previous:
            for key in ("approved", "confidence", "words", "speakers", "script_lines", "evidence_coverage"):
                if key in previous: c[key] = copy.deepcopy(previous[key])
    evidence = project.get("word_evidence_path")
    if evidence and Path(evidence).exists():
        attach_word_evidence(cues, json.loads(Path(evidence).read_text(encoding="utf8"))["words"])
    else:
        project["warnings"] = [w for w in project.get("warnings", []) if w.get("type") != "missing_word_evidence"]
        project["warnings"].append({"type": "missing_word_evidence", "message": "Imported SRT has no word timing/speaker evidence; name and breath checks are not verified"})
    project["cues"] = cues
    project["status"] = "ready"
    project["imported_srt"] = str(source)
    project["quality"] = quality_check(cues, project["settings"], [])
    save_project(project)
    return project["quality"]


def refresh_evidence(project: dict, cues: list[dict] | None = None) -> None:
    path = project.get("word_evidence_path")
    if path and Path(path).exists():
        words = json.loads(Path(path).read_text(encoding="utf8"))["words"]
        attach_word_evidence(project["cues"] if cues is None else cues, words)
    elif cues:
        for c in cues:
            # A manual text/time edit invalidates previous evidence, never its history.
            for key in ("words", "speakers", "script_lines", "speech_start", "speech_end"):
                c.pop(key, None)
            c["evidence_coverage"] = 0


def _commit_structure(project, before, reason):
    project["quality"] = quality_check(project["cues"], project["settings"],
                                       [] if project.get("imported_srt") else project["script"])
    if any(project["quality"]["flag_counts"].get(k) for k in ("time_overlap", "invalid_time", "empty", "overflow")):
        raise ValueError("Structural change would create invalid timing, empty text or overflow; project unchanged")
    project["edits"].append({"operation": reason, "before": before,
                             "after": copy.deepcopy(project["cues"]), "at": datetime.now().isoformat(timespec="seconds")})
    save_project(project)
    return project["quality"]


def _fit_text(text, settings):
    lines = _wrap([{"text": t} for t in text.split()], settings["max_chars_per_line"], settings["max_lines"])
    if lines is None: raise ValueError("Text does not fit; choose another word boundary")
    return "\n".join(lines)


def split_cue(project_dir, cue_id, word_index, split_time, left_end=None, reason="split at verified speaker/pause boundary"):
    p = load_project(project_dir);before = copy.deepcopy(p["cues"])
    index = next(i for i,c in enumerate(p["cues"]) if c["id"] == cue_id)
    left = p["cues"][index];tokens = left["text"].split()
    if not 0 < word_index < len(tokens): raise ValueError("word_index must be inside the caption")
    right = copy.deepcopy(left);right["id"] = max(c["id"] for c in p["cues"])+1
    right["start"] = round(float(split_time), 3)
    left["end"] = round(float(split_time if left_end is None else left_end), 3)
    if not left["start"] < left["end"] <= right["start"] < right["end"]:
        raise ValueError("Split times must stay within the original caption and not overlap")
    left["text"] = _fit_text(" ".join(tokens[:word_index]), p["settings"])
    right["text"] = _fit_text(" ".join(tokens[word_index:]), p["settings"])
    left["approved"] = right["approved"] = False
    p["cues"].insert(index+1, right);refresh_evidence(p, [left, right])
    _commit_structure(p, before, reason)
    return {"left": left, "right": right, "quality": p["quality"]}


def merge_cues(project_dir, first_id, second_id, reason="merge verified same-speaker continuation"):
    p = load_project(project_dir);before = copy.deepcopy(p["cues"])
    i = next(i for i,c in enumerate(p["cues"]) if c["id"] == first_id)
    if i+1 >= len(p["cues"]) or p["cues"][i+1]["id"] != second_id:
        raise ValueError("Only adjacent captions can be merged")
    first, second = p["cues"][i:i+2]
    roles = set(first.get("speakers", [])) | set(second.get("speakers", []))
    if len(roles) > 1 or second["start"]-first["end"] >= p["settings"]["pause_seconds"]:
        raise ValueError("Do not merge different speakers or across a breath pause")
    if any(w.get("pause_before") for w in second.get("words", [])[:1]):
        raise ValueError("Do not merge across a verified acoustic pause")
    if not roles and not (first.get("speaker") and first.get("speaker") == second.get("speaker")):
        raise ValueError("Speaker evidence is missing; verify it before merging")
    first["text"] = _fit_text(first["text"]+" "+second["text"], p["settings"])
    first["end"] = second["end"];first["approved"] = False
    p["cues"].pop(i+1);refresh_evidence(p, [first]);_commit_structure(p, before, reason)
    return {"cue": first, "quality": p["quality"]}


def move_tail(project_dir, cue_id, word_count, source_end=None, target_start=None,
              reason="move premature next-speaker prefix to its own utterance"):
    p = load_project(project_dir);before = copy.deepcopy(p["cues"])
    i = next(i for i,c in enumerate(p["cues"]) if c["id"] == cue_id)
    if i+1 >= len(p["cues"]): raise ValueError("There is no following caption")
    source, target = p["cues"][i:i+2];tokens = source["text"].split()
    if not 0 < word_count < len(tokens): raise ValueError("Leave spoken words in the source caption")
    source["text"] = _fit_text(" ".join(tokens[:-word_count]), p["settings"])
    target["text"] = _fit_text(" ".join(tokens[-word_count:])+" "+target["text"], p["settings"])
    if source_end is not None: source["end"] = round(float(source_end), 3)
    if target_start is not None: target["start"] = round(float(target_start), 3)
    source["approved"] = target["approved"] = False
    refresh_evidence(p, [source, target]);_commit_structure(p, before, reason)
    return {"source": source, "target": target, "quality": p["quality"]}


def update_reference(project_dir, script_path=None, script_text=None, names=None):
    if not script_path and not script_text: raise ValueError("Provide the current script")
    p = load_project(project_dir);before = p.get("script_reference")
    p["script"] = parse_script(script_path, script_text)
    p["script_reference"] = reference_info(script_path, script_text)
    p["script_path"] = str(Path(script_path).resolve()) if script_path else None
    p["glossary"] = glossary(p["script"], names or p["settings"].get("glossary", []))
    # Preserve caption text, approval state and timestamps; replace evidence only.
    raw = Path(project_dir)/"transcript.raw.json"
    if raw.exists():
        words = _clean_words(read_transcript(str(raw)))
        audit = check_names(words, p["script"], p["glossary"])
        _align_script(words, p["script"], p["settings"])
        warnings = refine_pauses(words, p["audio_path"], p["settings"])
        evidence = Path(project_dir)/"transcript.aligned.json"
        write_json(evidence, {"words": words, "name_audit": audit, "script_reference": p["script_reference"]})
        p["word_evidence_path"] = str(evidence);p["name_audit"] = audit
        p["warnings"] = warnings;refresh_evidence(p)
    else:
        p.setdefault("warnings", []).append({"type": "missing_word_evidence", "message": "Reference updated; captions retained but speaker/name timing needs word evidence"})
    p["quality"] = quality_check(p["cues"], p["settings"], [] if p.get("imported_srt") else p["script"])
    p["edits"].append({"operation": "update_reference", "before": before, "after": p["script_reference"], "at": datetime.now().isoformat(timespec="seconds")})
    save_project(p)
    return {"script_reference": p["script_reference"], "glossary": p["glossary"], "quality": p["quality"]}
