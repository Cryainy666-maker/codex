"""Script, name and acoustic evidence shared by generation and subtitle review.

No project-specific names, timestamps, prompts or substitutions belong here.
"""
from __future__ import annotations
import difflib
import hashlib
import json
import re
import wave
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

TOKEN = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)?|\d+(?:\.\d+)?")
ROLE = re.compile(r"^([^:：]{1,50})[:：]\s*(.*)$")
CJK = re.compile(r"[\u4e00-\u9fff]")
COMMON = {"i", "a", "an", "the", "he", "she", "it", "we", "you", "they", "my", "your",
          "his", "her", "our", "their", "this", "that", "what", "when", "where", "who",
          "why", "how", "no", "yes", "may", "will", "can", "so", "but", "and", "if",
          "mafia", "mr", "mrs", "ms", "dr", "dad", "mom", "sir", "hello", "hey",
          "well", "fine", "right", "okay", "now", "just", "all", "then", "come",
          "good", "thanks", "thank", "sorry", "damn", "shit", "stop", "wait",
          "look", "listen", "exactly", "enough", "perfect", "easy", "whoa", "wow", "oh"}

def script_text(path=None, text=None):
    if not path:
        return text or ""
    p = Path(path).expanduser().resolve()
    if p.suffix.lower() == ".docx":
        with zipfile.ZipFile(p) as z:
            root = ET.fromstring(z.read("word/document.xml"))
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        return "\n".join("".join(t.text or "" for t in para.iter(ns + "t"))
                         for para in root.iter(ns + "p"))
    return p.read_text(encoding="utf-8-sig")

def parse_dialogue(path=None, text=None):
    if path and Path(path).suffix.lower() == ".json":
        data = json.loads(script_text(path))
        if not isinstance(data, list):
            raise ValueError("Script JSON must be a list of {speaker, text} objects")
        return [{"speaker": str(x.get("speaker", "")).strip(), "text": str(x["text"]).strip()}
                for x in data if isinstance(x, dict) and str(x.get("text", "")).strip()]
    text = script_text(path, text)
    bilingual = bool(CJK.search(text))
    lines, speaker = [], ""
    for raw in text.splitlines():
        raw = raw.strip().lstrip("#* ")
        if not raw or raw.startswith(("△", "▲", "【", "《", "EXT.", "INT.", "人物", "场景", "镜头")):
            continue
        if re.match(r"^(?:第\s*\d+\s*集|\d+\s*[-—]\s*\d+\s)", raw):
            speaker = ""
            continue
        match = ROLE.match(raw)
        if match:
            speaker = re.sub(r"[（(].*?[）)]", "", match[1]).strip()
            raw = match[2].strip()
        if CJK.search(raw) or not TOKEN.search(raw):
            continue
        if bilingual and not speaker:
            continue  # A bilingual title or action heading is not spoken dialogue.
        lines.append({"speaker": speaker, "text": raw})
    return lines

def reference_info(path=None, text=None):
    payload = Path(path).expanduser().read_bytes() if path else (text or "").encode("utf8")
    return {"path": str(Path(path).expanduser().resolve()) if path else None,
            "sha256": hashlib.sha256(payload).hexdigest(), "provided": bool(path or text)}

def assert_reference_current(project):
    ref = project.get("script_reference", {})
    if ref.get("path") and ref.get("sha256"):
        p = Path(ref["path"])
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != ref["sha256"]:
            raise ValueError("Script reference changed; use update_subtitle_reference with the current script before generation/export")

def glossary(script, extra=()):
    names = set()
    mentions = Counter()
    for line in script:
        role = re.sub(r"[（(].*?[）)]", "", line.get("speaker", ""))
        for name in re.findall(r"\b[A-Z][a-zA-Z]+\b", role):
            if name.lower() not in COMMON and name not in {"VO", "OS", "Narrator", "Speaker"}:
                names.add(name)
        # Family and location names can occur in dialogue without being speakers.
        names.update(re.findall(r"\b([A-Z][a-zA-Z]+)\s+(?:family|Gym|blood)\b", line["text"]))
        mentions.update(re.findall(r"(?<=[a-z,;:])\s+([A-Z][a-zA-Z]+)\b", line["text"]))
        mentions.update(re.findall(r"^([A-Z][a-zA-Z]+)[,!]\s", line["text"]))
    names.update(name for name,count in mentions.items() if count >= 2)
    for value in extra:
        names.update(x.group() for x in TOKEN.finditer(str(value)) if x.group().lower() not in COMMON)
    return sorted(name for name in names if name.lower() not in COMMON)

def check_names(words, script, names):
    """Correct only strongly anchored proper-name spellings; log all other proposals."""
    canon = {x.lower(): x for x in names}
    def base(value): return re.sub(r"['’]s$", "", value)
    def suffix(value): return value[len(base(value)):]
    script_tokens = [m.group() for line in script for m in TOKEN.finditer(line["text"])]
    audio_tokens = [(m.group(), i) for i, w in enumerate(words) for m in TOKEN.finditer(w["text"])]
    ops = difflib.SequenceMatcher(None, [x[0].lower() for x in audio_tokens],
                                 [x.lower() for x in script_tokens], autojunk=False).get_opcodes()
    audit = []
    for n, (tag, a0, a1, s0, s1) in enumerate(ops):
        if tag == "equal" and a1-a0 >= 2:
            for offset in range(a1-a0):
                expected = script_tokens[s0+offset]
                if base(expected) in canon.values():
                    word_id = audio_tokens[a0+offset][1]
                    if len(list(TOKEN.finditer(words[word_id]["text"]))) == 1:
                        words[word_id]["text"] = expected
        if tag == "equal" or a1 == a0 or a1-a0 > 3 or s1-s0 > 3:
            continue
        targets = script_tokens[s0:s1]
        target_names = [x for x in targets if base(x) in canon.values()]
        extra_after_name = (tag == "delete" and a0 and audio_tokens[a0-1][0].lower() in canon
                            and any(x[0][:1].isupper() for x in audio_tokens[a0:a1]))
        if not target_names and not extra_after_name:
            continue
        left = ops[n-1][2]-ops[n-1][1] if n and ops[n-1][0] == "equal" else 0
        right = ops[n+1][2]-ops[n+1][1] if n+1<len(ops) and ops[n+1][0] == "equal" else 0
        if left+right < 2:
            continue
        ids = sorted({x[1] for x in audio_tokens[a0:a1]})
        observed = " ".join(x[0] for x in audio_tokens[a0:a1])
        expected = " ".join(targets)
        ratio = difflib.SequenceMatcher(None, observed.lower(), expected.lower()).ratio()
        safe = (len(ids) == 1 and a1-a0 == s1-s0 == 1 and len(target_names) == 1
                and observed[:1].isupper() and base(observed).lower() not in COMMON and base(observed).lower() not in canon
                and suffix(observed).lower() == suffix(expected).lower()
                and ratio >= .65 and left+right >= 3)
        record = {"word_ids": ids, "observed": observed, "script_candidate": expected,
                  "automatic": safe, "reason": "script name with surrounding matching dialogue"}
        if safe:
            words[ids[0]]["text"] = canon[base(target_names[0]).lower()] + suffix(observed)
            words[ids[0]]["name_correction"] = record
        else:
            for i in ids:
                words[i]["name_proposal"] = record
        audit.append(record)
    return audit

def refine_pauses(words, audio_path, settings):
    """Find silence that ASR has included inside the following word's timestamp."""
    import numpy as np
    try:
        with wave.open(str(audio_path), "rb") as f:
            if f.getsampwidth() != 2:
                return [{"type": "pause_audio_not_checked", "message": "Use 16-bit WAV for acoustic pause checks"}]
            rate, channels = f.getframerate(), f.getnchannels()
            a = np.frombuffer(f.readframes(f.getnframes()), dtype="<i2").astype(np.float32)
            a = a.reshape(-1, channels).mean(axis=1)/32768
    except (wave.Error, EOFError):
        return [{"type": "pause_audio_not_checked", "message": "Waveform pause checks require WAV; word timing checks still run"}]
    step = max(1, round(rate*.02))
    rms = np.sqrt(np.mean(a[:len(a)//step*step].reshape(-1, step)**2, axis=1))
    dt = step/rate
    for i in range(1, len(words)):
        left, right = words[i-1], words[i]
        role_change = bool(left.get("speaker") and right.get("speaker") and left["speaker"] != right["speaker"])
        span = right["end"]-right["start"]
        if not role_change and span < .65 and right["start"]-left["end"] < settings["pause_seconds"]:
            continue
        lo = max(0, int(max(left["start"], right["start"]-1.5)/dt))
        hi = min(len(rms), int(right["end"]/dt)+1)
        local = rms[lo:hi]
        if not len(local):
            continue
        threshold = max(.0035, min(.012, float(np.percentile(local, 90))*.12))
        quiet = local < threshold
        for j in range(1, len(quiet)-2):
            if quiet[j-1] and quiet[j+1]: quiet[j] = True
            elif quiet[j-1] and quiet[j+2]: quiet[j:j+2] = True
        runs, begin = [], None
        for j, value in enumerate(np.r_[quiet, False]):
            if value and begin is None: begin = j
            if not value and begin is not None:
                start, end = (lo+begin)*dt, (lo+j)*dt
                if (end-start >= settings["pause_seconds"]-1e-6 and start > left["start"]+.04
                        and end < right["end"]-.02 and start >= left["end"]-.3):
                    runs.append((start, end))
                begin = None
        if runs:
            start, end = max(runs, key=lambda x:x[1]-x[0])
            left.setdefault("raw_end", left["end"]); right.setdefault("raw_start", right["start"])
            left["end"] = max(left["start"]+.01, min(left["end"], start+.02))
            right["start"] = max(right["start"], end)
            right["pause_before"] = {"start": round(start, 3), "end": round(end, 3), "source": "waveform"}
    return []

def attach_word_evidence(cues, words):
    """Match existing caption text without rewriting it or discarding confidence."""
    for cue in cues:
        local = [w for w in words if cue["start"]-.2 <= w["start"] <= cue["end"]+.2]
        wanted = [x.group().lower() for x in TOKEN.finditer(cue["text"])]
        tokens = [(m.group().lower(), i) for i,w in enumerate(local) for m in TOKEN.finditer(w["text"])]
        ids = set()
        for block in difflib.SequenceMatcher(None, wanted, [x[0] for x in tokens], autojunk=False).get_matching_blocks():
            for j in range(block.size):ids.add(tokens[block.b+j][1])
        selected = [local[i] for i in sorted(ids)]
        coverage = len(ids)/max(1, len(wanted))
        cue["evidence_coverage"] = round(min(1., coverage), 3)
        cue["words"] = selected
        cue["speakers"] = sorted({w["speaker"] for w in selected if w.get("speaker")})
        cue["script_lines"] = sorted({w["script_line"] for w in selected if w.get("script_line") is not None})
        probabilities = [w["probability"] for w in selected if w.get("probability") is not None]
        if probabilities: cue["confidence"] = min(probabilities)
