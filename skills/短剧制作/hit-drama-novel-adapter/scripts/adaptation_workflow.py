#!/usr/bin/env python3
"""Portable, offline evidence/version bookkeeping. No creative or semantic scoring."""
import argparse
import copy
import datetime as dt
import hashlib
import importlib.util
import json
import re
import struct
import sys
import zipfile
import zlib
from pathlib import Path
from xml.etree import ElementTree as ET

STAGES = ("plan", "analysis", "design", "draft", "delivery")
ROLES = ("novel", "hit_script", "hit_video", "support")
KINDS = ("process_before", "process_after", "independent_consensus", "final_check")
CONSENSUS_POLICY = "critical-stage-blockers-v1"
TABLES = ("sources", "evidence", "original_events", "mechanisms", "novel_resources", "adaptations", "outputs", "reviews")
TEXT_SUFFIXES = (".txt", ".md", ".srt", ".vtt", ".docx")
TEXT_ENCODINGS = ("utf-8", "utf-8-sig", "utf-16", "utf-16-le", "utf-16-be", "gb18030")
RECORD_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")
DELIVERY_REVIEWS = tuple({"stage": s, "kind": k} for s in ("analysis", "design", "draft")
                         for k in ("process_before", "process_after", "independent_consensus")) + ({"stage": "delivery", "kind": "final_check"},)
PLACEHOLDER = re.compile(r"^(?:todo|tbd|pending|placeholder|待填|待补|占位|稍后补充|无|n/?a|\.\.\.|…)$", re.I)


def meaningful(value):
    return isinstance(value, str) and bool(value.strip()) and not PLACEHOLDER.fullmatch(value.strip())


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def file_hash(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def read_project(path):
    value = read_json(path)
    if not isinstance(value, dict):
        raise ValueError("Project JSON must be an object")
    return value


def write_new(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")


def save_project(path, value):
    # Only explicit mutation commands call this; checks never repair bookkeeping.
    path = Path(path)
    validated = check(value, path, "plan")
    if validated["errors"]:
        raise ValueError("Refusing to save invalid project: " + json.dumps(validated["errors"], ensure_ascii=False))
    backup = path.with_name(path.name + ".backup-" + dt.datetime.now().strftime("%Y%m%d%H%M%S%f"))
    write_new(backup, read_json(path))
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def local_path(project_path, relative):
    if not isinstance(relative, str) or not relative or "\\" in relative or ":" in relative:
        raise ValueError("Use a project-relative portable path with forward slashes")
    p = Path(relative)
    if p.is_absolute() or ".." in p.parts:
        raise ValueError("Paths must stay within the project directory")
    root = Path(project_path).resolve().parent
    result = (root / p).resolve()
    try:
        result.relative_to(root)
    except ValueError:
        raise ValueError("Path escapes the project directory")
    return result



def _image_require(condition, message):
    if not condition:
        raise ValueError(message)


def _validate_png(data):
    """Check complete chunks, CRCs and bounded streaming scanline data."""
    _image_require(data.startswith(b"\x89PNG\r\n\x1a\n"), "Invalid PNG signature")
    position, header, palette, ended, idat_closed = 8, None, False, False, False
    idats = []
    while position < len(data):
        _image_require(position + 12 <= len(data), "Truncated PNG chunk")
        length = struct.unpack_from(">I", data, position)[0]
        kind = data[position + 4:position + 8]
        finish = position + 12 + length
        _image_require(length <= 0x7fffffff and finish <= len(data), "Truncated PNG payload")
        _image_require(len(kind) == 4 and all(65 <= c <= 90 or 97 <= c <= 122 for c in kind)
                       and not kind[2] & 32, "Invalid PNG chunk name")
        payload = data[position + 8:finish - 4]
        crc = struct.unpack_from(">I", data, finish - 4)[0]
        _image_require(zlib.crc32(kind + payload) & 0xffffffff == crc, "Invalid PNG CRC")
        if header is None:
            _image_require(kind == b"IHDR" and length == 13, "PNG must begin with IHDR")
            width, height, depth, color, compression, filtering, interlace = struct.unpack(">IIBBBBB", payload)
            allowed = {0: (1, 2, 4, 8, 16), 2: (8, 16), 3: (1, 2, 4, 8), 4: (8, 16), 6: (8, 16)}
            _image_require(0 < width <= 0x7fffffff and 0 < height <= 0x7fffffff
                           and depth in allowed.get(color, ()) and compression == 0
                           and filtering == 0 and interlace in (0, 1), "Invalid PNG header")
            header = (width, height, depth, color, interlace)
        elif kind == b"IHDR":
            raise ValueError("Duplicate PNG header")
        elif kind == b"PLTE":
            _image_require(not palette and not idats and color not in (0, 4)
                           and 0 < length <= 768 and length % 3 == 0
                           and (color != 3 or length // 3 <= 1 << depth), "Invalid PNG palette")
            palette = True
        elif kind == b"IDAT":
            _image_require(not idat_closed and (color != 3 or palette), "Invalid PNG IDAT order")
            idats.append(payload)
        elif kind == b"IEND":
            _image_require(length == 0 and idats and finish == len(data), "Invalid PNG ending")
            ended = True
            break
        else:
            _image_require(kind[0] & 32, "Unsupported PNG critical chunk")
        if idats and kind not in (b"IDAT", b"IEND"):
            idat_closed = True
        position = finish
    _image_require(ended and header is not None, "Incomplete PNG")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color]
    geometry = [(width, height)]
    if interlace:
        geometry = [(max(0, (width - x + dx - 1) // dx), max(0, (height - y + dy - 1) // dy))
                    for x, y, dx, dy in ((0,0,8,8), (4,0,8,8), (0,4,4,8), (2,0,4,4),
                                         (0,2,2,4), (1,0,2,2), (0,1,1,2))]
    passes = [(1 + (pw * channels * depth + 7) // 8, ph) for pw, ph in geometry if pw and ph]
    expected = sum(stride * rows for stride, rows in passes)
    total, pass_index, offset, row = 0, 0, 0, 0

    def consume(decoded):
        nonlocal total, pass_index, offset, row
        total += len(decoded)
        _image_require(total <= expected, "PNG has excess scanline data")
        at = 0
        while at < len(decoded):
            _image_require(pass_index < len(passes), "PNG has excess passes")
            stride, rows = passes[pass_index]
            if offset == 0:
                _image_require(decoded[at] <= 4, "Invalid PNG row filter")
            amount = min(stride - offset, len(decoded) - at)
            at += amount
            offset += amount
            if offset == stride:
                offset = 0
                row += 1
                if row == rows:
                    pass_index += 1
                    row = 0

    decoder = zlib.decompressobj()
    for payload in idats:
        pending = payload
        while pending:
            consume(decoder.decompress(pending, 65536))
            _image_require(not decoder.unused_data, "Trailing PNG compressed stream")
            pending = decoder.unconsumed_tail
    _image_require(decoder.eof and not decoder.unused_data and total == expected
                   and pass_index == len(passes) and offset == 0, "Incomplete PNG scanlines")


def _validate_jpeg(data):
    """Validate standalone marker/segment/table/frame/scan boundaries, not pixels."""
    _image_require(data.startswith(b"\xff\xd8"), "Invalid JPEG signature")
    position, frame, scans, entropy = 2, None, 0, False
    quantization, huffman = set(), set()
    covered, progression = set(), {}
    sof = {0xc0, 0xc1, 0xc2, 0xc3, 0xc5, 0xc6, 0xc7, 0xc9, 0xca, 0xcb, 0xcd, 0xce, 0xcf}
    while position < len(data):
        _image_require(data[position] == 0xff, "Invalid JPEG marker boundary")
        while position < len(data) and data[position] == 0xff:
            position += 1
        _image_require(position < len(data), "Truncated JPEG marker")
        marker = data[position]
        position += 1
        if marker == 0xd9:
            _image_require(frame is not None and frame[1] > 0 and scans and entropy
                           and covered == set(frame[2]) and position == len(data), "Incomplete JPEG image")
            return
        _image_require(marker not in {0x00, 0xd8} and not 0xd0 <= marker <= 0xd7, "Unexpected JPEG marker")
        if marker == 0x01:
            continue
        _image_require(position + 2 <= len(data), "Truncated JPEG segment")
        length = struct.unpack_from(">H", data, position)[0]
        _image_require(length >= 2 and position + length <= len(data), "Invalid JPEG segment length")
        payload = data[position + 2:position + length]
        position += length
        if marker in sof:
            _image_require(frame is None and len(payload) >= 6, "Invalid JPEG frame")
            precision, height, width, count = struct.unpack_from(">BHHB", payload)
            lossless = marker in {0xc3, 0xc7, 0xcb, 0xcf}
            _image_require(width > 0 and count > 0 and len(payload) == 6 + 3 * count
                           and (2 <= precision <= 16 if lossless else precision in (8, 12))
                           and (marker != 0xc0 or precision == 8), "Invalid JPEG dimensions/frame")
            components = {}
            for at in range(6, len(payload), 3):
                identity, sampling, table = payload[at:at + 3]
                _image_require(identity not in components and 1 <= sampling >> 4 <= 4
                               and 1 <= sampling & 15 <= 4 and table <= 3, "Invalid JPEG component")
                components[identity] = table
            frame = (marker, height, components)
        elif marker == 0xdb:
            at = 0
            _image_require(payload, "Empty JPEG quantization table")
            while at < len(payload):
                spec = payload[at]
                size = 64 * (1 + (spec >> 4))
                _image_require(spec >> 4 in (0, 1) and spec & 15 <= 3
                               and at + 1 + size <= len(payload), "Invalid JPEG quantization table")
                quantization.add(spec & 15)
                at += 1 + size
        elif marker == 0xc4:
            at = 0
            _image_require(payload, "Empty JPEG Huffman table")
            while at < len(payload):
                _image_require(at + 17 <= len(payload), "Truncated JPEG Huffman table")
                spec = payload[at]
                counts = payload[at + 1:at + 17]
                size = sum(counts)
                _image_require(spec >> 4 in (0, 1) and spec & 15 <= 3 and 0 < size <= 256
                               and at + 17 + size <= len(payload), "Invalid JPEG Huffman table")
                available = 1
                for count in counts:
                    available = available * 2 - count
                    _image_require(available >= 0, "Oversubscribed JPEG Huffman table")
                huffman.add((spec >> 4, spec & 15))
                at += 17 + size
        elif marker == 0xda:
            _image_require(frame is not None and payload, "JPEG scan has no frame")
            count = payload[0]
            _image_require(0 < count <= min(4, len(frame[2])) and len(payload) == 4 + 2 * count, "Invalid JPEG scan header")
            chosen = set()
            start, end, approximation = payload[-3:]
            high, low = approximation >> 4, approximation & 15
            lossless = frame[0] in {0xc3, 0xc7, 0xcb, 0xcf}
            progressive = frame[0] in {0xc2, 0xc6, 0xca, 0xce}
            _image_require((1 <= start <= 7 and end == 0 if lossless else 0 <= start <= end <= 63)
                           and high <= 13 and low <= 13, "Invalid JPEG scan range")
            # T.81 B.2.3 / G.1.1.1: scan headers must agree with the frame mode
            # and refinement must follow the previously transmitted bit position.
            if progressive:
                _image_require((end == 0 if start == 0 else count == 1)
                               and (high == 0 or high == low + 1), "Invalid JPEG progressive scan")
            elif not lossless:
                _image_require((start, end, approximation) == (0, 63, 0), "Invalid JPEG sequential scan")
            arithmetic = frame[0] in {0xc9, 0xca, 0xcb, 0xcd, 0xce, 0xcf}
            for at in range(1, 1 + 2 * count, 2):
                identity, tables = payload[at:at + 2]
                _image_require(identity in frame[2] and identity not in chosen
                               and tables >> 4 <= 3 and tables & 15 <= 3, "Invalid JPEG scan component")
                chosen.add(identity)
                if progressive:
                    _image_require(start == 0 or (identity, 0) in progression, "JPEG AC scan precedes DC")
                    for coefficient in range(start, end + 1):
                        previous = progression.get((identity, coefficient))
                        _image_require(previous is None if high == 0 else previous == high,
                                       "Missing or duplicate JPEG progressive predecessor")
                        progression[(identity, coefficient)] = low
                if not lossless:
                    _image_require(frame[2][identity] in quantization, "Missing JPEG quantization table")
                if not arithmetic:
                    if lossless or start == 0 and approximation >> 4 == 0:
                        _image_require((0, tables >> 4) in huffman, "Missing JPEG DC table")
                    if not lossless and end > 0:
                        _image_require((1, tables & 15) in huffman, "Missing JPEG AC table")
            if not progressive or start == 0 and high == 0:
                covered.update(chosen)
            scans += 1
            scan_entropy = False
            while position < len(data):
                if data[position] != 0xff:
                    entropy = True
                    scan_entropy = True
                    position += 1
                    continue
                boundary = position
                while position < len(data) and data[position] == 0xff:
                    position += 1
                _image_require(position < len(data), "Truncated JPEG scan")
                code = data[position]
                if code == 0x00 or 0xd0 <= code <= 0xd7 or code == 0x01:
                    entropy |= code == 0x00
                    scan_entropy |= code == 0x00
                    position += 1
                elif code == 0xdc:
                    _image_require(position + 5 <= len(data) and data[position + 1:position + 3] == b"\x00\x04",
                                   "Invalid JPEG DNL")
                    lines = struct.unpack_from(">H", data, position + 3)[0]
                    _image_require(lines > 0 and frame[1] == 0, "Invalid JPEG deferred height")
                    frame = (frame[0], lines, frame[2])
                    position += 5
                else:
                    _image_require(scan_entropy, "Empty JPEG scan")
                    position = boundary
                    break
            else:
                raise ValueError("JPEG scan has no ending")
    raise ValueError("JPEG has no ending")


def _render_image_valid(data, suffix):
    try:
        if suffix == ".png":
            _validate_png(data)
        elif suffix in (".jpg", ".jpeg"):
            _validate_jpeg(data)
        else:
            return False
        return True
    except (ValueError, IndexError, struct.error, zlib.error):
        return False


def text_body(path, encoding=None):
    if encoding is not None and (not isinstance(encoding, str) or encoding not in TEXT_ENCODINGS):
        raise ValueError("Unsupported text_encoding")
    if path.suffix.lower() == ".docx":
        if encoding is not None:
            raise ValueError("text_encoding applies only to plain text files, not DOCX")
        with zipfile.ZipFile(path) as z:
            root = ET.fromstring(z.read("word/document.xml"))
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        return "\n".join("".join(p.itertext()) if not p.findall(".//w:t", ns)
                         else "".join(t.text or "" for t in p.findall(".//w:t", ns))
                         for p in root.findall(".//w:p", ns))
    raw = path.read_bytes()
    if encoding is not None:
        if encoding == "utf-16" and not raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            raise ValueError("UTF-16 without BOM requires explicit utf-16-le or utf-16-be")
        return raw.decode(encoding)
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    # BOM-less GB18030 often happens to decode as unrelated UTF-16 characters.
    # UTF-8/legacy ambiguity requires a declared encoding, not per-quote guessing.
    for enc in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeError:
            pass
    raise ValueError("Cannot decode text; supply UTF-8 or DOCX")


def template(project_id, title):
    return {
        "schema_version": 1, "workflow_scope": "script", "project_id": project_id, "title": title,
        "created_with_skill_version": "1.1.39",
        "opening_skit": {"required": True, "concept": ""},
        "scope": {"mode": "planning", "description": "Initial planning; material coverage is not yet established.",
                  "required_source_roles": {s: [] for s in STAGES}, "event_ids": [],
                  "full_event_inventory": False, "required_reviews": [], "character_interview_required": True},
        "character_interview": {"status": "open", "scope_note": "", "decisions": []},
        "delivery_contract": {"format": "word_pair", "word_pair": {}, "document_review": {}},
        "sources": [], "evidence": [], "original_events": [], "mechanisms": [],
        "novel_resources": [], "adaptations": [], "design": {},
        "retention_assessment": {"method": "human_semantic", "target_percent": 80, "estimated_percent": None,
                                 "overall_judgment": "pending", "comparison_fingerprint": None,
                                 "rationale": "", "departures": ""},
        "record_guidance": {
            "adaptations": "decision=retain/adapt/replace/omit/add. add does not cover original events; empty novel_resource_ids requires a concrete novel_basis_note.",
            "mechanisms": "Default basis=reference. Explicit creative_hypothesis needs creation_note, conditions and failure_modes; event_ids/evidence_ids may be empty.",
            "character_interview": "Reuse sourced current-project decisions and explicit standing rules by kind: character, source_basis, brief, adaptation, paywall, sample, manuscript, skit_direction, skit_adoption. Historical preferences only inform recommendations, not project approval. Ask unresolved choices at their applicable stage; honor explicit scoped delegation without reasking settled choices.",
            "delivery_contract": "Default word_pair requires current structure/cast, both DOCX, a current pair-check report and sourced reopen/render records. custom needs a real scoped user format decision.",
            "substantive_points": "Freeze each function/plan acceptance point; default kind=critical requires both agree, optional kind=preference may retain a reasoned difference. Stage acceptance and zero blockers are required; no agreement percentage."},
        "substantive_points": [], "outputs": [], "reviews": []}


def rows(p, name):
    return p.get(name, []) if isinstance(p, dict) and isinstance(p.get(name, []), list) else []


def needed_sources(p, stage):
    n = STAGES.index(stage)
    if n == 0:
        return set()
    ids = set(e.get("source_id") for e in rows(p, "evidence"))
    required = set()
    rolemap = p.get("scope", {}).get("required_source_roles", {})
    for s in STAGES[1:n + 1]:
        required.update(rolemap.get(s, []))
    ids.update(s.get("id") for s in rows(p, "sources") if s.get("role") in required)
    return ids


def stage_points(p, stage):
    return [point for point in p.get("substantive_points", []) if point.get("stage") == stage]


def required_reviews(p, stage):
    required = list(DELIVERY_REVIEWS) if stage == "delivery" else []
    for req in p.get("scope", {}).get("required_reviews", []):
        if req not in required and req.get("stage") in STAGES and STAGES.index(req["stage"]) <= STAGES.index(stage):
            required.append(req)
    return required


def actual_file(project_path, relative):
    try:
        f = local_path(project_path, relative)
        return file_hash(f) if f.is_file() else "MISSING"
    except (OSError, ValueError):
        return "INVALID"


def pointer_value(project, pointer):
    """Small JSON pointer reader; applications may only bind actual design/event fields."""
    if not isinstance(pointer, str) or not (pointer.startswith(("/design/", "/adaptations/")) or re.fullmatch(r"/outputs/[0-9]+", pointer) or pointer in ("/opening_skit/concept", "/opening_skit/script", "/delivery_contract/word_pair/script")):
        raise ValueError("Application target must bind actual design, adaptation, sample output or skit content")
    value = project
    for token in pointer[1:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(value, list):
            if not token.isdigit():
                raise ValueError("List target requires an index")
            value = value[int(token)]
        elif isinstance(value, dict):
            value = value[token]
        else:
            raise ValueError("Application target is not addressable")
    return value


CLIENT_STAGES = {"source_basis": 2, "brief": 2, "adaptation": 2, "paywall": 2,
                 "sample": 3, "skit_direction": 3, "manuscript": 4, "skit_adoption": 4}


def client_required(p):
    return ((p.get("created_with_skill_version") in ("1.1.30", "1.1.31", "1.1.32", "1.1.33", "1.1.34", "1.1.35", "1.1.36", "1.1.37", "1.1.38", "1.1.39") and
             p.get("scope", {}).get("full_event_inventory") is True) or
            p.get("scope", {}).get("client_collaboration_required") is True)


def decision_kind(item):
    value = item.get("kind", "character") if isinstance(item, dict) else "character"
    return value if isinstance(value, str) else "invalid_kind"


def active_decisions(p, n, indexed=False):
    record = p.get("character_interview", {})
    decisions = record.get("decisions", []) if isinstance(record, dict) else []
    if not isinstance(decisions, list):
        return decisions
    skit = p.get("opening_skit", {})
    enabled = isinstance(skit, dict) and skit.get("required") is True
    items = [(i, item) for i, item in enumerate(decisions) if not isinstance(item, dict) or
            (CLIENT_STAGES.get(decision_kind(item), 2) <= n and
             (decision_kind(item) not in ("skit_direction", "skit_adoption") or enabled))]
    return items if indexed else [item for _, item in items]


def readable_candidate_text(value):
    return (meaningful(value) and not any(ord(c) < 32 and c not in "\t\r\n" for c in value)
            and any(c.isalpha() for c in value))


def candidate_json_body(value):
    """Recognize candidate prose, without requiring the full Word source schema."""
    if isinstance(value, list):
        return any(readable_candidate_text(item) if isinstance(item, str) else candidate_json_body(item) for item in value)
    if not isinstance(value, dict):
        return False
    if any(readable_candidate_text(value.get(key)) for key in ("text", "es", "zh", "action", "dialogue", "narration", "content")):
        return True
    return any(candidate_json_body(value.get(key)) for key in ("episodes", "scenes", "beats", "events", "content"))


def interview_projection(p, path, n=2):
    record = p.get("character_interview", {})
    if isinstance(record, dict):
        record = dict(record, **({"decisions": active_decisions(p, n)} if "decisions" in record else {}))
    decisions = record.get("decisions", []) if isinstance(record, dict) else []
    sources = [item.get("source", {}) for item in decisions if isinstance(item, dict)] if isinstance(decisions, list) else []
    # File-backed choices bind the actual candidate bytes, not only a claimed SHA.
    applications = []
    for item in decisions if isinstance(decisions, list) else []:
        if not isinstance(item, dict):
            continue
        for target in item.get("targets", []) if isinstance(item.get("targets"), list) else []:
            try:
                value = pointer_value(p, target.get("pointer"))
                if decision_kind(item) in ("sample", "manuscript", "skit_adoption"):
                    candidate = value.get("path") if isinstance(value, dict) else value
                    if isinstance(candidate, str):
                        applications.append({"pointer": target["pointer"], "path": candidate, "sha256": actual_file(path, candidate)})
            except (ValueError, KeyError, IndexError, TypeError, AttributeError):
                pass
    exemption = p.get("scope", {}).get("character_interview_exemption", {})
    if isinstance(exemption, dict):
        sources.append(exemption.get("source", {}))
    result = {"required": p.get("scope", {}).get("character_interview_required"), "record": record,
              "exemption": exemption,
              "actual_sources": [{"path": src.get("path"), "sha256": actual_file(path, src.get("path"))}
                                 for src in sources if isinstance(src, dict) and src.get("path")]}
    if client_required(p) or any(isinstance(d, dict) and decision_kind(d) in CLIENT_STAGES for d in (decisions if isinstance(decisions, list) else [])):
        result["client_required"] = client_required(p)
    if applications:
        result["actual_applications"] = applications
    return result


def delivery_projection(p, path):
    """Bind delivery-only records and the real bytes behind their file references."""
    contract = p.get("delivery_contract", {})
    paths = set()
    if isinstance(contract, dict):
        pair = contract.get("word_pair", {})
        if isinstance(pair, dict):
            paths.update(pair[k] for k in ("script", "cast", "spanish", "bilingual", "report")
                         if isinstance(pair.get(k), str))
        exception = contract.get("exception", {})
        source = exception.get("source", {}) if isinstance(exception, dict) else {}
        if isinstance(source, dict) and isinstance(source.get("path"), str):
            paths.add(source["path"])
        receipt = contract.get("document_review", {})
        if isinstance(receipt, dict) and isinstance(receipt.get("path"), str):
            paths.add(receipt["path"])
            try:
                body = read_json(local_path(path, receipt["path"]))
                for doc in body.get("documents", []):
                    if not isinstance(doc, dict):
                        continue
                    for page in doc.get("render", {}).get("pages", []):
                        if isinstance(page, dict) and isinstance(page.get("path"), str):
                            paths.add(page["path"])
            except (OSError, ValueError, TypeError, AttributeError):
                pass
    return {"contract": contract, "actual_files": [{"path": f, "sha256": actual_file(path, f)} for f in sorted(paths)]}


def word_pair_module():
    module_path = Path(__file__).with_name("check_word_pair.py")
    spec = importlib.util.spec_from_file_location("hit_drama_word_pair", module_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def skit_projection(p, path, stage_index, node_key="opening_skit"):
    """Bind only the skit's dependencies available at this phase."""
    node = p.get(node_key)
    if not isinstance(node, dict):
        return node
    if node.get("required") is not True:
        return {"required": node.get("required")}
    keys = ["required", "concept"]
    if stage_index >= 3:
        keys += ["script", "cast", "main_cast"]
        if node_key == "opening_promo":
            keys += ["main_script"]
    if stage_index >= 4:
        keys += ["bilingual", "report", "document_review"]
    result = {k: node.get(k) for k in keys}
    files = set()
    for k in keys:
        ref = node.get(k)
        if isinstance(ref, dict) and isinstance(ref.get("path"), str):
            files.add(ref["path"])
    if stage_index >= 4:
        ref = node.get("document_review")
        if isinstance(ref, dict) and isinstance(ref.get("path"), str):
            try:
                receipt = read_json(local_path(path, ref["path"]))
                for doc in receipt.get("documents", []):
                    for page in doc.get("render", {}).get("pages", []):
                        if isinstance(page, dict) and isinstance(page.get("path"), str):
                            files.add(page["path"])
            except (OSError, ValueError, TypeError, AttributeError):
                pass
    result["actual_files"] = [{"path": f, "sha256": actual_file(path, f)} for f in sorted(files)]
    return result


def comparison_fingerprint(p):
    return digest({"project_id": p.get("project_id"), "events": p.get("original_events"),
                   "scope_events": p.get("scope", {}).get("event_ids"),
                   "full_inventory": p.get("scope", {}).get("full_event_inventory"),
                   "adaptations": p.get("adaptations")})


def review_artifact_state(project_path, record):
    """Include the files behind an upstream review without recursing into reviews."""
    state = {"review": actual_file(project_path, record.get("path"))}
    try:
        body = read_json(local_path(project_path, record.get("path")))
        snap_relative = body.get("snapshot_file")
        state["snapshot"] = actual_file(project_path, snap_relative)
        frozen = read_json(local_path(project_path, snap_relative))
        state["initials"] = [{"path": item.get("path"), "actual_sha256": actual_file(project_path, item.get("path"))}
                            for item in frozen.get("initial_judgments", [])]
        if body.get("discussion", {}).get("path"):
            state["discussion"] = actual_file(project_path, body["discussion"]["path"])
    except (OSError, ValueError, TypeError, AttributeError):
        state["unreadable"] = True
    return state


def projection(p, project_path, stage, kind="process_after"):
    n = STAGES.index(stage)
    if kind == "process_before":
        n = max(0, n - 1)
    active_stage = STAGES[n]
    scoped = p.get("scope", {})
    # Deliberately exclude later-stage review requirements from earlier snapshots.
    scope = {k: scoped.get(k) for k in ("mode", "description", "event_ids", "full_event_inventory")}
    scope["required_source_roles"] = {s: scoped.get("required_source_roles", {}).get(s, []) for s in STAGES[:n + 1]}
    result = {"schema_version": p.get("schema_version"), "workflow_scope": p.get("workflow_scope"), "project_id": p.get("project_id"),
              "title": p.get("title"), "scope": scope}
    if n == 0 and kind == "process_before" and stage == "analysis":
        scope["required_source_roles"]["analysis"] = scoped.get("required_source_roles", {}).get("analysis", [])
        ids = needed_sources(p, "analysis")
        result["sources"] = [dict({k: s.get(k) for k in ("id", "project_id", "role", "path", "sha256")},
                                  **({"text_encoding": s["text_encoding"]} if "text_encoding" in s else {}),
                                  actual_sha256=actual_file(project_path, s.get("path")))
                             for s in rows(p, "sources") if s.get("id") in ids]
    if n >= 1:
        ids = needed_sources(p, active_stage)
        result["sources"] = [dict(s, actual_sha256=actual_file(project_path, s.get("path")))
                             for s in rows(p, "sources") if s.get("id") in ids]
        for k in ("evidence", "original_events", "mechanisms", "novel_resources"):
            result[k] = p.get(k)
    if n >= 2:
        for k in ("adaptations", "design", "retention_assessment"):
            result[k] = p.get(k)
        if "opening_skit" in p:
            result["opening_skit"] = skit_projection(p, project_path, n)
        if "opening_promo" in p:
            result["opening_promo"] = skit_projection(p, project_path, n, "opening_promo")
        adoption = p.get("retention_assessment", {}).get("user_adoption", {})
        if adoption.get("path"):
            result["adoption_actual_sha256"] = actual_file(project_path, adoption["path"])
    if n >= 2 and ("character_interview_required" in scoped or "character_interview" in p):
        result["character_interview"] = interview_projection(p, project_path, n)
    if n >= 3:
        result["outputs"] = [dict(o, actual_sha256=actual_file(project_path, o.get("path")))
                             for o in rows(p, "outputs") if STAGES.index(o.get("stage", "draft")) <= n]
    if n >= 4:
        result["delivery_contract"] = delivery_projection(p, project_path)
    # Final check binds required preceding reviews, never itself (avoids cycles).
    if kind == "final_check":
        requirements = required_reviews(p, stage)
        result["required_reviews"] = [r for r in requirements if r.get("kind") != "final_check" and r.get("stage") in STAGES and STAGES.index(r["stage"]) <= n]
        preceding = []
        for requirement in result["required_reviews"]:
            matching = [r for r in rows(p, "reviews") if r.get("stage") == requirement.get("stage") and r.get("kind") == requirement.get("kind")]
            if matching:
                r = matching[-1]
                preceding.append(dict(r, artifact_state=review_artifact_state(project_path, r),
                                      current_fingerprint=fingerprint(p, project_path, r["stage"], r["kind"])))
        result["preceding_reviews"] = preceding
    if kind in ("independent_consensus", "final_check"):
        result["consensus_policy"] = CONSENSUS_POLICY
    if kind == "independent_consensus":
        result["substantive_points"] = stage_points(p, stage)
    return result


def fingerprint(p, project_path, stage, kind="process_after"):
    return digest(projection(p, project_path, stage, kind))


class Check:
    def __init__(self, p, path, stage):
        self.p, self.path, self.stage = p, Path(path), stage
        self.errors, self.warnings = [], []
        self.interview_status = "unassessed"
        self.maps = {t: {r.get("id"): r for r in rows(p, t) if isinstance(r, dict)} for t in TABLES}

    def error(self, code, location, detail):
        self.errors.append({"code": code, "location": location, "detail": detail})

    def need(self, value, location):
        if not meaningful(value):
            self.error("EMPTY_OR_PLACEHOLDER", location, "A concrete non-placeholder statement is required")

    def ref(self, table, key, location):
        if key not in self.maps[table]:
            self.error("BROKEN_REFERENCE", location, "%s %r is absent in this project" % (table, key))
            return None
        return self.maps[table][key]

    def refs(self, table, values, location, required=True):
        if not isinstance(values, list) or (required and not values):
            self.error("MISSING_CHAIN", location, "A non-empty list of local references is required")
            return []
        return [x for x in (self.ref(table, v, location) for v in values) if x]

    def file(self, relative, expected, location, require_sha=True):
        try:
            f = local_path(self.path, relative)
            if not f.is_file():
                raise ValueError("File does not exist")
            if f.stat().st_size == 0:
                self.error("FILE_EMPTY", location, "Evidence/manuscript files must not be empty")
            actual = file_hash(f)
            if require_sha and expected != actual:
                self.error("FILE_DRIFT", location, "Recorded SHA-256 differs from actual file")
            return f
        except (OSError, ValueError) as exc:
            self.error("FILE_INVALID", location, str(exc))
            return None

    def schema(self):
        p = self.p
        if p.get("schema_version") != 1:
            self.error("SCHEMA_VERSION", "schema_version", "Only schema_version 1 is supported")
        if p.get("workflow_scope") != "script":
            self.error("ENUM", "workflow_scope", "This program governs the script segment only")
        if not isinstance(p.get("project_id"), str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", p.get("project_id", "")):
            self.error("PROJECT_ID", "project_id", "Use an explicit ASCII slug unique to this drama")
        self.need(p.get("title"), "title")
        scope = p.get("scope")
        if not isinstance(scope, dict):
            self.error("SCHEMA_TYPE", "scope", "Object required")
            return
        self.need(scope.get("description"), "scope.description")
        if scope.get("mode") not in ("planning", "text_only", "paired"):
            self.error("ENUM", "scope.mode", "Use planning, text_only or paired")
        if type(scope.get("full_event_inventory")) is not bool:
            self.error("SCHEMA_TYPE", "scope.full_event_inventory", "Boolean required")
        if "client_collaboration_required" in scope and type(scope["client_collaboration_required"]) is not bool:
            self.error("SCHEMA_TYPE", "scope.client_collaboration_required", "Boolean required when explicitly migrating client decisions")
        if not isinstance(scope.get("event_ids"), list):
            self.error("SCHEMA_TYPE", "scope.event_ids", "List required")
        rolemap = scope.get("required_source_roles", {})
        if not isinstance(rolemap, dict) or any(k not in STAGES or not isinstance(v, list) or any(r not in ROLES for r in v) for k, v in rolemap.items()):
            self.error("ENUM", "scope.required_source_roles", "Map stage to lists of source roles")
        requirements = scope.get("required_reviews", [])
        if not isinstance(requirements, list) or any(not isinstance(r, dict) or r.get("stage") not in STAGES or r.get("kind") not in KINDS for r in requirements):
            self.error("ENUM", "scope.required_reviews", "Each item needs valid stage and kind")
        if "delivery_contract" in p:
            contract = p["delivery_contract"]
            if not isinstance(contract, dict):
                self.error("SCHEMA_TYPE", "delivery_contract", "Object required")
            elif contract.get("format") not in ("word_pair", "custom"):
                self.error("ENUM", "delivery_contract.format", "Use word_pair or an explicitly sourced custom format")
        skit = p.get("opening_skit")
        if "opening_skit" in p and (not isinstance(skit, dict) or type(skit.get("required")) is not bool):
            self.error("SCHEMA_TYPE", "opening_skit", "Object with an explicit required boolean expected")
        if (p.get("created_with_skill_version") in ("1.1.25", "1.1.26", "1.1.27", "1.1.28", "1.1.29", "1.1.30", "1.1.31", "1.1.32", "1.1.33", "1.1.34", "1.1.35", "1.1.36", "1.1.37", "1.1.38", "1.1.39") and scope.get("full_event_inventory")
                and (not isinstance(skit, dict) or skit.get("required") is not True)):
            self.error("OPENING_SKIT_REQUIRED", "opening_skit", "New complete projects include an independent opening skit")
        promo = p.get("opening_promo")
        if "opening_promo" in p and (not isinstance(promo, dict) or type(promo.get("required")) is not bool):
            self.error("SCHEMA_TYPE", "opening_promo", "Object with an explicit required boolean expected")
        points = p.get("substantive_points", [])
        if not isinstance(points, list):
            self.error("SCHEMA_TYPE", "substantive_points", "List required")
        else:
            ids = set()
            for point in points:
                if not isinstance(point, dict) or not meaningful(point.get("id")) or point.get("id") in ids:
                    self.error("POINT_ID", "substantive_points", "Frozen review points need unique IDs")
                    continue
                ids.add(point["id"])
                if point.get("stage") not in STAGES:
                    self.error("ENUM", "substantive_points.stage", "Each substantive point belongs to an explicit stage")
                if not isinstance(point.get("function_id"), str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", point.get("function_id", "")):
                    self.error("FUNCTION_ID", "substantive_points.function_id", "Each point needs a stable non-empty function/plan ID")
                self.need(point.get("question"), "substantive_points.question")
                if point.get("kind", "critical") not in ("critical", "preference") or (point.get("kind") == "preference" and point.get("blocking") is True):
                    self.error("CONSENSUS_POINT_KIND", "substantive_points.kind", "Use critical (default) or a frozen nonblocking preference; a blocker cannot be a preference")
                if type(point.get("blocking")) is not bool:
                    self.error("SCHEMA_TYPE", "substantive_points.blocking", "Boolean required")
        all_ids = set()
        for table in TABLES:
            if not isinstance(p.get(table), list):
                self.error("SCHEMA_TYPE", table, "List required")
                continue
            for i, record in enumerate(p[table]):
                loc = "%s[%s]" % (table, i)
                if not isinstance(record, dict):
                    self.error("SCHEMA_TYPE", loc, "Object required")
                    continue
                key = record.get("id")
                if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", key):
                    self.error("RECORD_ID", loc, "Non-empty ASCII record ID required")
                elif key in all_ids:
                    self.error("DUPLICATE_ID", loc, "Record IDs must be unique across project tables")
                all_ids.add(key)
                if record.get("project_id") != p.get("project_id"):
                    self.error("CROSS_PROJECT", loc, "Record project_id must match this project")
                if table in ("sources", "outputs") and "text_encoding" in record:
                    encoding = record["text_encoding"]
                    relative = record.get("path")
                    if (not isinstance(encoding, str) or encoding not in TEXT_ENCODINGS or
                            not isinstance(relative, str) or Path(relative).suffix.lower() not in TEXT_SUFFIXES[:-1]):
                        self.error("TEXT_ENCODING", loc + ".text_encoding", "Use a supported encoding only for TXT/MD/SRT/VTT")

    def sources(self):
        active = needed_sources(self.p, self.stage)
        required = set()
        for stage in STAGES[1:STAGES.index(self.stage) + 1]:
            required.update(self.p["scope"].get("required_source_roles", {}).get(stage, []))
        available = {s.get("role") for s in rows(self.p, "sources")}
        for role in sorted(required - available):
            self.error("SOURCE_REQUIRED", "sources", "Current scope requires role " + role)
        for s in rows(self.p, "sources"):
            loc = "sources." + s["id"]
            if s.get("role") not in ROLES:
                self.error("ENUM", loc + ".role", "Unknown source role")
            if s["id"] not in active:
                continue
            self.file(s.get("path"), s.get("sha256"), loc)
            coverage = s.get("coverage", {})
            if coverage.get("status") not in ("registered", "partial", "complete"):
                self.error("ENUM", loc + ".coverage.status", "Use registered, partial or complete")
            self.need(coverage.get("description"), loc + ".coverage.description")
            if coverage.get("status") == "registered":
                self.error("COVERAGE_UNREAD", loc, "Registration alone does not establish reading or viewing")
            if self.p["scope"].get("full_event_inventory") and s.get("role") == "hit_script" and coverage.get("status") != "complete":
                self.error("INCOMPLETE_INVENTORY", loc, "Whole-story claim needs declared complete script coverage")
            units = coverage.get("units", [])
            unit_ids = set()
            if not isinstance(units, list):
                self.error("SCHEMA_TYPE", loc + ".coverage.units", "List required")
                continue
            if self.p["scope"].get("full_event_inventory") and s.get("role") == "hit_script" and not units:
                self.error("INCOMPLETE_INVENTORY", loc, "Declared whole-script inventory needs actual coverage units; script narration may not be silently dropped")
            for u in units:
                if not isinstance(u, dict):
                    self.error("SCHEMA_TYPE", loc + ".coverage.units", "Unit objects required")
                    continue
                if not meaningful(u.get("id")) or u.get("id") in unit_ids:
                    self.error("UNIT_ID", loc, "Declared coverage units need unique local IDs")
                unit_ids.add(u.get("id"))
                if u.get("kind") not in ("narration", "dialogue", "action", "mixed", "video"):
                    self.error("ENUM", loc + ".coverage.units.kind", "Unknown coverage unit kind")
                self.need(u.get("locator"), loc + ".coverage.units.locator")
                if s.get("role") == "hit_script":
                    self.refs("original_events", u.get("event_ids"), loc + ".coverage.units.event_ids")
                    for eid in u.get("event_ids", []):
                        event = self.maps["original_events"].get(eid, {})
                        relevant = [self.maps["evidence"].get(i, {}) for i in event.get("evidence_ids", [])]
                        if not any(e.get("source_id") == s["id"] and e.get("source_unit_id") == u.get("id") for e in relevant):
                            self.error("UNIT_EVENT_OMITTED", loc, "Declared unit %s lacks event evidence for %s" % (u.get("id"), eid))

    def analysis(self):
        p = self.p
        if p["scope"]["mode"] == "planning":
            self.error("PLANNING_ONLY", "scope.mode", "Planning scope cannot claim analysis or later completion")
        for table in ("evidence", "original_events", "mechanisms", "novel_resources"):
            if not rows(p, table):
                self.error("MISSING_CHAIN", table, "Analysis needs concrete records")
        for e in rows(p, "evidence"):
            loc = "evidence." + e["id"]
            s = self.ref("sources", e.get("source_id"), loc)
            self.need(e.get("locator"), loc + ".locator")
            self.need(e.get("finding"), loc + ".finding")
            if not s:
                continue
            f = self.file(s.get("path"), s.get("sha256"), loc)
            if e.get("kind") == "text":
                if s.get("role") == "hit_video":
                    self.error("EVIDENCE_KIND", loc, "A video cannot serve as verified text-body evidence")
                self.need(e.get("quote"), loc + ".quote")
                if f and f.suffix.lower() not in TEXT_SUFFIXES:
                    self.error("TEXT_FORMAT", loc, "Verifiable text evidence supports TXT/MD/SRT/VTT/DOCX")
                elif f and meaningful(e.get("quote")):
                    try:
                        if e["quote"] not in text_body(f, s.get("text_encoding")):
                            self.error("QUOTE_NOT_FOUND", loc, "Exact quote is absent from actual text body")
                    except (ValueError, OSError, zipfile.BadZipFile, ET.ParseError, KeyError) as exc:
                        self.error("TEXT_READ", loc, str(exc))
            elif e.get("kind") == "video_observation":
                if s.get("role") != "hit_video":
                    self.error("EVIDENCE_KIND", loc, "Video observations require hit_video source")
                obs = e.get("observation", {})
                for k in ("visual", "audio", "observed_by"):
                    self.need(obs.get(k), loc + ".observation." + k)
                if obs.get("basis") != "direct_view_listen":
                    self.error("VIDEO_NOT_OBSERVED", loc, "Declare direct_view_listen after actual viewing/listening")
            else:
                self.error("ENUM", loc + ".kind", "Use text or video_observation")
            if e.get("source_unit_id"):
                units = s.get("coverage", {}).get("units", [])
                if e["source_unit_id"] not in {u.get("id") for u in units if isinstance(u, dict)}:
                    self.error("BROKEN_UNIT_REFERENCE", loc, "source_unit_id is absent from coverage units")
        for event in rows(p, "original_events"):
            loc = "original_events." + event["id"]
            self.need(event.get("summary"), loc + ".summary")
            if event.get("content_type") not in ("narration", "dialogue", "action", "mixed"):
                self.error("ENUM", loc + ".content_type", "Declare narration/dialogue/action/mixed")
            ev = self.refs("evidence", event.get("evidence_ids"), loc)
            if ev and not any(self.maps["sources"].get(e.get("source_id"), {}).get("role") == "hit_script" for e in ev):
                self.error("EVENT_SCRIPT_EVIDENCE", loc, "Original event needs evidence from the hit script")
            if p["scope"].get("full_event_inventory") and not any(e.get("source_unit_id") for e in ev):
                self.error("INCOMPLETE_INVENTORY", loc, "Whole inventory events must link declared coverage units")
            self.refs("mechanisms", event.get("mechanism_ids"), loc)
        for m in rows(p, "mechanisms"):
            loc = "mechanisms." + m["id"]
            basis = m.get("basis", "reference")
            if basis not in ("reference", "creative_hypothesis"):
                self.error("ENUM", loc + ".basis", "Use reference or creative_hypothesis")
            self.need(m.get("attraction"), loc + ".attraction")
            for k in ("conditions", "failure_modes"):
                if not isinstance(m.get(k), list) or not m[k]:
                    self.error("MISSING_CHAIN", loc + "." + k, "Concrete non-empty list required")
                else:
                    for v in m[k]:
                        self.need(v, loc + "." + k)
            if basis == "creative_hypothesis":
                self.need(m.get("creation_note"), loc + ".creation_note")
            self.refs("evidence", m.get("evidence_ids"), loc, required=basis != "creative_hypothesis")
            linked_events = self.refs("original_events", m.get("event_ids"), loc, required=basis != "creative_hypothesis")
            for event in linked_events:
                if m["id"] not in event.get("mechanism_ids", []):
                    self.error("CHAIN_MISMATCH", loc, "Mechanism and event references must agree in both directions")
        for r in rows(p, "novel_resources"):
            loc = "novel_resources." + r["id"]
            self.need(r.get("resource"), loc + ".resource")
            self.need(r.get("limits"), loc + ".limits")
            ev = self.refs("evidence", r.get("evidence_ids"), loc)
            if ev and not any(self.maps["sources"].get(e.get("source_id"), {}).get("role") == "novel" for e in ev):
                self.error("NOVEL_EVIDENCE", loc, "Novel resources need actual novel text evidence")
        for event in rows(p, "original_events"):
            if not any(self.maps["mechanisms"].get(mid, {}).get("basis", "reference") == "reference" for mid in event.get("mechanism_ids", []) if mid in self.maps["mechanisms"]):
                self.error("EVENT_REFERENCE_MECHANISM", event["id"], "An original source event still needs a genuine reference mechanism; creative hypotheses cannot replace source research")
            for mid in event.get("mechanism_ids", []):
                m = self.maps["mechanisms"].get(mid, {})
                if m and event["id"] not in m.get("event_ids", []):
                    self.error("CHAIN_MISMATCH", event["id"], "Event and mechanism references must agree")
                if m and not set(event.get("evidence_ids", [])).intersection(m.get("evidence_ids", [])):
                    self.error("CHAIN_MISMATCH", event["id"], "An event and its mechanism need a shared concrete evidence link")

    def interview_source(self, item, loc, question=False):
        src = item.get("source", {})
        if not isinstance(src, dict):
            self.error("INTERVIEW_SOURCE", loc, "Source object required")
            return
        f = self.file(src.get("path"), src.get("sha256"), loc + ".source")
        if not f:
            return
        if f.suffix.lower() not in (".txt", ".md"):
            self.error("INTERVIEW_SOURCE", loc, "Use a UTF-8 plain text Q/A excerpt with stable line numbers")
            return
        try:
            lines = f.read_text(encoding="utf-8-sig").splitlines()
        except (OSError, UnicodeError):
            self.error("INTERVIEW_SOURCE", loc, "Unreadable UTF-8 excerpt")
            return
        start, end = src.get("start_line"), src.get("end_line")
        if type(start) is not int or type(end) is not int or not 1 <= start <= end <= len(lines):
            self.error("INTERVIEW_LOCATOR", loc, "Real 1-based inclusive line window required")
            return
        window = "\n".join(lines[start-1:end])
        answer = item.get("answer_text")
        if not meaningful(answer) or answer not in window:
            self.error("INTERVIEW_ANSWER", loc, "Direct answer/delegation must occur within the declared source window")
        if question:
            q = item.get("question_text")
            if not meaningful(q) or q not in window:
                self.error("INTERVIEW_QUESTION", loc, "Actual question must occur in the same declared Q/A window")

    def interview(self):
        scope = self.p.get("scope", {})
        if "character_interview_required" not in scope:
            self.interview_status = "legacy_unverified"
            self.warnings.append("Legacy read-only validation; no current character-design release. Migrate real decisions explicitly before new design/manuscript work.")
            return
        required = scope["character_interview_required"]
        if type(required) is not bool:
            self.error("INTERVIEW_REQUIRED_TYPE", "scope.character_interview_required", "Boolean required")
            self.interview_status = "blocked"
            return
        before = len(self.errors)
        if not required:
            exemption = scope.get("character_interview_exemption", {})
            if not isinstance(exemption, dict):
                exemption = {}
            self.need(exemption.get("reason"), "scope.character_interview_exemption.reason")
            self.interview_source(exemption, "scope.character_interview_exemption")
            self.interview_status = "blocked" if len(self.errors) > before else "not_applicable_recorded"
            return
        record = self.p.get("character_interview")
        if not isinstance(record, dict):
            self.error("INTERVIEW_REQUIRED", "character_interview", "Real user-decision record required before design adoption")
            self.interview_status = "blocked"
            return
        self.need(record.get("scope_note"), "character_interview.scope_note")
        if record.get("status") != "settled":
            self.error("INTERVIEW_OPEN", "character_interview.status", "Unresolved interview cannot release character design")
        decisions = record.get("decisions")
        if not isinstance(decisions, list) or not decisions:
            self.error("INTERVIEW_EMPTY", "character_interview.decisions", "Record at least the actual retained, chosen or delegated decision; never fabricate an answer")
            self.interview_status = "blocked"
            return
        characters = [(i, d) for i, d in enumerate(decisions) if not isinstance(d, dict) or decision_kind(d) == "character"]
        if not characters:
            self.error("INTERVIEW_EMPTY", "character_interview.decisions", "Real character decision required; other customer choices cannot replace it")
        self.decision_records(characters)
        self.interview_status = "blocked" if len(self.errors) > before else "records_current"

    def decision_records(self, decisions):
        seen = set()
        for i, item in decisions:
            loc = "character_interview.decisions[%d]" % i
            if not isinstance(item, dict):
                self.error("INTERVIEW_RECORD", loc, "Object required")
                continue
            key = item.get("id")
            if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", key) or key in seen:
                self.error("INTERVIEW_ID", loc, "Unique ASCII decision ID required")
            else:
                seen.add(key)
            self.need(item.get("topic"), loc + ".topic")
            origin, state = item.get("origin"), item.get("state")
            if origin not in ("asked", "provided", "delegated"):
                self.error("INTERVIEW_ORIGIN", loc, "Use asked/provided/delegated")
            if state == "pending":
                self.error("INTERVIEW_PENDING", loc, "Wait for the real answer; independent research may continue")
                continue
            if state != ("delegated" if origin == "delegated" else "answered"):
                self.error("INTERVIEW_STATE", loc, "Answered decisions and explicit scoped delegation are distinct")
            self.interview_source(item, loc, question=origin == "asked")
            self.need(item.get("application"), loc + ".application")
            targets = item.get("targets")
            if not isinstance(targets, list) or not targets:
                self.error("INTERVIEW_APPLICATION", loc, "Bind the decision to actual adopted design/adaptation fields")
                continue
            for target in targets:
                try:
                    if not isinstance(target, dict):
                        raise ValueError("Target object required")
                    if decision_kind(item) == "character" and not (isinstance(target.get("pointer"), str) and target["pointer"].startswith(("/design/", "/adaptations/"))):
                        raise ValueError("Character choices must still bind actual design or adaptation content")
                    value = pointer_value(self.p, target.get("pointer"))
                    if not value or (isinstance(value, str) and not meaningful(value)):
                        raise ValueError("Actual application cannot be empty")
                    if target.get("value_sha256") != digest(value):
                        self.error("INTERVIEW_APPLICATION_DRIFT", loc, "Application target changed; review and update the real decision application")
                except (ValueError, KeyError, IndexError, TypeError) as exc:
                    self.error("INTERVIEW_APPLICATION", loc, str(exc))

    def client_decisions(self):
        n = STAGES.index(self.stage)
        if n < 2:
            return
        indexed = active_decisions(self.p, n, indexed=True)
        indexed = indexed if isinstance(indexed, list) else []
        decisions = [item for _, item in indexed]
        ids = [d.get("id") for d in decisions if isinstance(d, dict)]
        if len(ids) != len(set(str(i) for i in ids)):
            self.error("INTERVIEW_ID", "character_interview.decisions", "IDs must be unique across active decision kinds")
        for item in decisions:
            if isinstance(item, dict) and decision_kind(item) not in ("character", *CLIENT_STAGES):
                self.error("CLIENT_KIND", "character_interview.decisions", "Unknown customer decision kind")
        clients = [d for d in decisions if isinstance(d, dict) and decision_kind(d) in CLIENT_STAGES]
        self.decision_records([(i, item) for i, item in indexed if isinstance(item, dict) and decision_kind(item) in CLIENT_STAGES])
        kinds = {d["kind"] for d in clients}
        if client_required(self.p):
            required = {"source_basis", "brief", "adaptation"}
            brief = self.p.get("design", {}).get("brief", {})
            if not isinstance(brief, dict) or type(brief.get("paid_target")) is not bool:
                self.error("CLIENT_PAID_TARGET", "design.brief.paid_target", "Record whether this project has a paid/commercial boundary target; unknown is not False")
            elif brief["paid_target"]:
                required.add("paywall")
            if n >= 3:
                required.add("sample")
                if self.p.get("opening_skit", {}).get("required") is True:
                    required.add("skit_direction")
            if n >= 4:
                required.add("manuscript")
                if self.p.get("opening_skit", {}).get("required") is True:
                    required.add("skit_adoption")
            for kind in sorted(required - kinds):
                self.error("CLIENT_DECISION_REQUIRED", "character_interview.decisions." + kind, "Real customer choice or scoped delegation required for " + kind)
        for item in clients:
            kind = item["kind"]
            pointers = [v.get("pointer") for v in item.get("targets", []) if isinstance(v, dict)] if isinstance(item.get("targets"), list) else []
            expected = {"source_basis": "/design/source_basis", "brief": "/design/brief", "adaptation": "/design/adaptation", "paywall": "/design/paywall",
                        "skit_direction": "/opening_skit/concept", "skit_adoption": "/opening_skit/script"}
            wanted = expected.get(kind)
            pair_source = kind == "manuscript" and self.p.get("delivery_contract", {}).get("format", "word_pair") == "word_pair"
            if pair_source:
                wanted = "/delivery_contract/word_pair/script"
            if (kind in ("sample", "manuscript") and not pair_source and not any(isinstance(x, str) and re.fullmatch(r"/outputs/[0-9]+", x) for x in pointers)) or (wanted and wanted not in pointers):
                self.error("CLIENT_APPLICATION", item.get("id"), "Bind the actual content for this customer decision kind")
            for pointer in pointers:
                if kind not in ("sample", "manuscript", "skit_adoption"):
                    continue
                if kind in ("sample", "manuscript") and not (isinstance(pointer, str) and (re.fullmatch(r"/outputs/[0-9]+", pointer) or (pair_source and pointer == wanted))):
                    continue
                if kind == "skit_adoption" and pointer != wanted:
                    continue
                try:
                    ref = pointer_value(self.p, pointer)
                    if pair_source and pointer == wanted:
                        target = next(v for v in item["targets"] if isinstance(v, dict) and v.get("pointer") == pointer)
                        ref = {"path": ref, "sha256": target.get("file_sha256")}
                    if not isinstance(ref, dict):
                        raise ValueError("Actual candidate file reference required")
                    f = self.file(ref.get("path"), ref.get("sha256"), item.get("id", kind))
                    if f and f.suffix.lower() not in (*TEXT_SUFFIXES, ".json"):
                        raise ValueError("Readable candidate text/structure file required")
                    if f and f.suffix.lower() == ".json" and not candidate_json_body(read_json(f)):
                        raise ValueError("Candidate JSON needs readable non-placeholder story text; metadata or scalar values are insufficient")
                    if f and f.suffix.lower() in TEXT_SUFFIXES:
                        body = text_body(f, ref.get("text_encoding"))
                        if not readable_candidate_text(body):
                            raise ValueError("Readable non-placeholder candidate text required")
                    if kind == "sample" and (ref.get("kind") != "support" or ref.get("stage") != "draft" or ref.get("purpose") != "client_sample"):
                        raise ValueError("Sample must bind its own draft/support output with purpose=client_sample")
                    if kind == "manuscript" and not (pair_source and pointer == wanted) and (ref.get("kind") == "support" or ref.get("stage") != "draft"):
                        raise ValueError("Adoption must bind a current main draft output")
                    if kind == "sample" and f:
                        for output in rows(self.p, "outputs"):
                            other = local_path(self.path, output.get("path"))
                            if output.get("kind") != "support" and other.exists() and f.samefile(other):
                                raise ValueError("Representative sample must be separate from the full manuscript")
                except (ValueError, KeyError, IndexError, TypeError, OSError, UnicodeError, zipfile.BadZipFile, ET.ParseError) as exc:
                    self.error("CLIENT_APPLICATION", item.get("id"), str(exc))
        if "paywall" in kinds:
            paywall = self.p.get("design", {}).get("paywall", {})
            if not isinstance(paywall, dict) or paywall.get("status") != "adopted":
                self.error("CLIENT_PAYWALL_PENDING", "design.paywall", "Unknown or ambiguous boundary stays candidate; do not claim adoption")
            else:
                self.boundary_pair(paywall, "design.paywall")
                reference = paywall.get("reference_paywall", {})
                if not isinstance(reference, dict) or reference.get("status") not in ("known", "unknown", "not_available"):
                    self.error("CLIENT_REFERENCE_BOUNDARY", "design.paywall.reference_paywall", "Separate original boundary status from adapted boundary")
                elif reference["status"] == "known":
                    self.boundary_pair(reference, "design.paywall.reference_paywall")
                else:
                    self.need(reference.get("note"), "design.paywall.reference_paywall.note")

    def boundary_pair(self, record, loc):
        free, paid = record.get("last_free_episode"), record.get("first_paid_episode")
        if type(free) is not int or type(paid) is not int or free < 0 or paid < 1:
            self.error("CLIENT_BOUNDARY", loc, "Explicit last-free and first-paid episode numbers required")
        elif record.get("boundary_kind", "continuous") == "continuous":
            if paid != free + 1:
                self.error("CLIENT_BOUNDARY", loc, "For a continuous boundary, first-paid follows last-free")
        elif record.get("boundary_kind") == "custom":
            self.need(record.get("boundary_note"), loc + ".boundary_note")
        else:
            self.error("CLIENT_BOUNDARY", loc, "Use continuous or explain a real custom release arrangement")

    def design(self):
        self.interview()
        p = self.p
        selected = set(self.maps["original_events"]) if p["scope"].get("full_event_inventory") else set(p["scope"].get("event_ids", []))
        if not selected:
            self.error("EMPTY_SCOPE", "scope.event_ids", "Declare actual event scope or full_event_inventory")
        for eid in selected:
            self.ref("original_events", eid, "scope.event_ids")
        mapped = set()
        for a in rows(p, "adaptations"):
            loc = "adaptations." + a["id"]
            is_add = a.get("decision") == "add"
            ev = self.refs("original_events", a.get("original_event_ids"), loc, required=not is_add)
            if not is_add:
                mapped.update(e["id"] for e in ev)
            self.refs("mechanisms", a.get("mechanism_ids"), loc)
            novel = self.refs("novel_resources", a.get("novel_resource_ids"), loc, required=False)
            if not novel:
                self.need(a.get("novel_basis_note"), loc + ".novel_basis_note")
            for k in ("new_event", "decision_reason", "conditions_in_new", "continuation", "later_payoff"):
                self.need(a.get(k), loc + "." + k)
            if a.get("decision") not in ("retain", "adapt", "replace", "omit", "add"):
                self.error("ENUM", loc + ".decision", "Use retain/adapt/replace/omit/add; additions never cover original events")
            # Additions may cite source events as context without pretending to be
            # their adaptations or reusing their mechanisms.
            if not is_add:
                for event in ev:
                    if not set(event.get("mechanism_ids", [])).intersection(a.get("mechanism_ids", [])):
                        self.error("CHAIN_MISMATCH", loc, "Adaptation must link a mechanism for each associated original event")
        if selected - mapped:
            self.error("EVENT_UNMAPPED", "adaptations", "Missing explicit mapping: " + ", ".join(sorted(selected - mapped)))
        design = p.get("design", {})
        for k in ("opening", "characters", "props", "locale", "downstream"):
            item = design.get(k, {}) if isinstance(design, dict) else {}
            self.need(item.get("decision"), "design." + k + ".decision")
            self.need(item.get("reason"), "design." + k + ".reason")
            self.refs("adaptations", item.get("adaptation_ids"), "design." + k)
        r = p.get("retention_assessment", {})
        if not isinstance(r, dict):
            self.error("SCHEMA_TYPE", "retention_assessment", "Object required")
            return
        if r.get("method") != "human_semantic":
            self.error("RETENTION_METHOD", "retention_assessment.method", "Only a human semantic judgment is acceptable; counts/similarity are not retention")
        if r.get("target_percent") != 80:
            self.error("RETENTION_TARGET", "retention_assessment.target_percent", "The adaptation target is approximately 80% of concrete story content")
        estimate = r.get("estimated_percent")
        if type(estimate) not in (int, float) or not 0 <= estimate <= 100:
            self.error("RETENTION_ESTIMATE", "retention_assessment.estimated_percent", "Record human estimate 0..100")
        for k in ("rationale", "departures"):
            self.need(r.get(k), "retention_assessment." + k)
        if r.get("comparison_fingerprint") != comparison_fingerprint(p):
            self.error("RETENTION_STALE", "retention_assessment", "Manual semantic assessment must bind the current original-to-new comparison")
        if r.get("count_based_score") is not None or r.get("text_similarity_threshold") is not None:
            self.error("RETENTION_PROXY", "retention_assessment", "Do not substitute event/word/dialogue/shot/time counts or text similarity for semantic retention")
        if r.get("overall_judgment") not in ("aligned", "departure", "pending"):
            self.error("ENUM", "retention_assessment.overall_judgment", "Use aligned, departure or pending")
        if r.get("overall_judgment") == "pending":
            self.error("RETENTION_PENDING", "retention_assessment", "Human overall semantic judgment is pending")
        if r.get("overall_judgment") == "departure" and STAGES.index(self.stage) >= 3:
            adoption = r.get("user_adoption", {})
            f = self.file(adoption.get("path"), adoption.get("sha256"), "retention_assessment.user_adoption")
            self.need(adoption.get("locator"), "retention_assessment.user_adoption.locator")
            self.need(adoption.get("quote"), "retention_assessment.user_adoption.quote")
            if f and (f.suffix.lower() not in TEXT_SUFFIXES or adoption.get("quote", "") not in text_body(f)):
                self.error("ADOPTION_QUOTE", "retention_assessment.user_adoption", "Record current user adoption basis in a real text file")

    def drafts(self):
        found = False
        covered = set()
        for o in rows(self.p, "outputs"):
            loc = "outputs." + o["id"]
            if o.get("stage") not in ("draft", "delivery") or o.get("kind") not in ("draft", "review_version", "production_version", "support"):
                self.error("ENUM", loc, "Output needs valid stage and kind")
                continue
            if STAGES.index(o["stage"]) > STAGES.index(self.stage):
                continue
            if o["kind"] != "support":
                found = True
                covered.update(o.get("adaptation_ids", []))
            f = self.file(o.get("path"), o.get("sha256"), loc)
            if f and o["kind"] != "support" and f.suffix.lower() not in TEXT_SUFFIXES:
                self.error("MANUSCRIPT_FORMAT", loc, "Manuscripts must be readable TXT/MD/SRT/VTT or valid DOCX, not arbitrary binary files")
            if f and f.suffix.lower() in TEXT_SUFFIXES:
                try:
                    if f.suffix.lower() == ".docx":
                        with zipfile.ZipFile(f) as package:
                            word_pair_module().validate_main_relationship(package)
                            types = ET.fromstring(package.read("[Content_Types].xml"))
                            doc = ET.fromstring(package.read("word/document.xml"))
                            ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
                            if doc.tag != "{" + ns + "}document" or doc.find("{" + ns + "}body") is None:
                                raise ValueError("Invalid Word document body")
                            if not any(t.get("PartName") == "/word/document.xml" and t.get("ContentType") == "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml" for t in types):
                                raise ValueError("Missing main Word document content type")
                    body = text_body(f, o.get("text_encoding"))
                    self.need(body, loc + ".body")
                    if o["kind"] != "support" and (any(ord(c) < 32 and c not in "\t\r\n" for c in body) or not any(c.isalpha() for c in body)):
                        self.error("MANUSCRIPT_TEXT", loc, "Readable non-empty manuscript text is required")
                except (OSError, ValueError, zipfile.BadZipFile, ET.ParseError, KeyError) as exc:
                    self.error("TEXT_READ", loc, str(exc))
            self.need(o.get("description"), loc + ".description")
            self.refs("adaptations", o.get("adaptation_ids"), loc)
        if not found:
            self.error("OUTPUT_REQUIRED", "outputs", "Actual current-scope manuscript file is required")
        selected = set(self.maps["original_events"]) if self.p["scope"].get("full_event_inventory") else set(self.p["scope"].get("event_ids", []))
        expected = {a["id"] for a in rows(self.p, "adaptations") if a.get("decision") == "add" or (selected.intersection(a.get("original_event_ids", [])) and a.get("decision") != "omit")}
        if expected - covered:
            self.error("DRAFT_MAPPING_OMITTED", "outputs", "Manuscript manifest omits adopted mappings: " + ", ".join(sorted(expected - covered)))

    def delivery(self):
        contract = self.p.get("delivery_contract")
        if not isinstance(contract, dict):
            self.error("DELIVERY_CONTRACT_REQUIRED", "delivery_contract", "Record the current required format; default delivery is two Word documents")
            return
        if contract.get("format") == "custom":
            exception = contract.get("exception", {})
            if not isinstance(exception, dict):
                exception = {}
            self.need(exception.get("reason"), "delivery_contract.exception.reason")
            self.interview_source(exception, "delivery_contract.exception")
            return
        if contract.get("format") != "word_pair":
            self.error("DELIVERY_FORMAT", "delivery_contract.format", "Use word_pair or a sourced user exception")
            return
        pair = contract.get("word_pair", {})
        if not isinstance(pair, dict) or any(not meaningful(pair.get(k)) for k in ("script", "cast", "spanish", "bilingual", "report", "report_sha256")):
            self.error("DELIVERY_WORD_PAIR", "delivery_contract.word_pair", "Record structure, cast, both DOCX paths, report path and report SHA-256")
            return
        pair_paths = {k: local_path(self.path, pair[k]) for k in ("script", "cast", "spanish", "bilingual", "report")}
        if len(set(pair_paths.values())) != len(pair_paths):
            self.error("DELIVERY_PATH_COLLISION", "delivery_contract.word_pair", "All pair inputs and report must be separate files")
            return
        for key in ("spanish", "bilingual"):
            if pair_paths[key].suffix.lower() != ".docx":
                self.error("DELIVERY_WORD_FORMAT", key, "Default production/review outputs must be DOCX")
        selected = set(self.maps["original_events"]) if self.p["scope"].get("full_event_inventory") else set(self.p["scope"].get("event_ids", []))
        expected = {a["id"] for a in rows(self.p, "adaptations") if a.get("decision") == "add" or (selected.intersection(a.get("original_event_ids", [])) and a.get("decision") != "omit")}
        for key, kind in (("spanish", "production_version"), ("bilingual", "review_version")):
            matching = [o for o in rows(self.p, "outputs") if o.get("kind") == kind and local_path(self.path, o.get("path")) == pair_paths[key]]
            if not matching or not any(expected.issubset(set(o.get("adaptation_ids", []))) for o in matching):
                self.error("DELIVERY_WORD_MANIFEST", key, "Each current Word output must be registered with its correct kind and the complete current adopted mapping")
        report = self.file(pair["report"], pair["report_sha256"], "delivery_contract.word_pair.report")
        try:
            current = word_pair_module().check(self.path.resolve().parent, pair["script"], pair["cast"], pair["spanish"], pair["bilingual"])
            if current.get("status") != "STRUCTURE_PASS":
                self.error("DELIVERY_WORD_CHECK", "delivery_contract.word_pair", json.dumps(current.get("errors"), ensure_ascii=False))
            if report and read_json(report) != current:
                self.error("DELIVERY_REPORT_STALE", "delivery_contract.word_pair.report", "Saved Word-check report does not match a fresh read-only check of the current files")
        except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, zipfile.BadZipFile, ET.ParseError) as exc:
            self.error("DELIVERY_WORD_CHECK", "delivery_contract.word_pair", str(exc))
        self.document_review(contract.get("document_review"), {pair["spanish"], pair["bilingual"]})

    def opening_skit(self):
        self._opening_document("opening_skit", "independent-opening-skit")

    def opening_promo(self):
        self._opening_document("opening_promo", "main-story-promo")

    def _opening_document(self, node_key, content_kind):
        node = self.p.get(node_key)
        if not isinstance(node, dict) or node.get("required") is not True:
            return
        prefix = "OPENING_PROMO" if node_key == "opening_promo" else "OPENING_SKIT"
        n = STAGES.index(self.stage)
        if n < 2:
            return
        self.need(node.get("concept"), node_key + ".concept")
        if n < 3:
            return
        refs, paths = {}, {}
        keys = ["script", "cast", "main_cast"]
        if node_key == "opening_promo":
            keys += ["main_script"]
        if n >= 4:
            keys += ["bilingual", "report", "document_review"]
        for key in keys:
            ref = node.get(key, {})
            if not isinstance(ref, dict):
                self.error("SCHEMA_TYPE", node_key + "." + key, "File reference required")
                continue
            refs[key] = ref
            f = self.file(ref.get("path"), ref.get("sha256"), node_key + "." + key)
            if f:
                paths[key] = f.resolve()
        if len(paths) != len(keys):
            return

        def same(a, b):
            return a == b or (a.is_file() and b.is_file() and a.samefile(b))

        def linked_path(relative, location):
            try:
                return local_path(self.path, relative).resolve()
            except (OSError, ValueError, TypeError) as exc:
                self.error("FILE_INVALID", location, str(exc))
                return None

        if any(same(a, b) for i, a in enumerate(paths.values()) for b in list(paths.values())[i + 1:]):
            self.error(prefix + "_COLLISION", node_key, "Use separate source, derived cast, master, document and evidence files")
            return
        for output in rows(self.p, "outputs"):
            if output.get("stage") not in STAGES or STAGES.index(output["stage"]) > n:
                continue
            if not isinstance(output.get("path"), str):
                continue
            main_path = linked_path(output["path"], "outputs." + output["id"])
            if main_path is not None and any(same(main_path, f) for k, f in paths.items() if k not in ("main_cast", "main_script")):
                self.error(prefix + "_COLLISION", node_key, "Do not reuse registered main-script files as short-form outputs")
        pair = self.p.get("delivery_contract", {}).get("word_pair", {})
        if isinstance(pair, dict):
            for key in (("script",) if n < 4 else ("script", "spanish", "bilingual", "report")):
                if isinstance(pair.get(key), str):
                    main_path = linked_path(pair[key], "delivery_contract.word_pair." + key)
                    if main_path is not None and any(same(main_path, f) for k, f in paths.items() if k != "main_script"):
                        self.error(prefix + "_COLLISION", node_key, "Do not reuse main-script files as short-form outputs")
            if isinstance(pair.get("cast"), str):
                master_path = linked_path(pair["cast"], "delivery_contract.word_pair.cast")
                if master_path is not None and not same(master_path, paths["main_cast"]):
                    self.error(prefix + "_CAST", node_key + ".main_cast", "Use the current main-script cast")
            if node_key == "opening_promo" and isinstance(pair.get("script"), str):
                adopted_path = linked_path(pair["script"], "delivery_contract.word_pair.script")
                if adopted_path is not None and not same(adopted_path, paths["main_script"]):
                    self.error(prefix + "_SOURCE", node_key + ".main_script", "Bind the current adopted main script")
        other_key = "opening_skit" if node_key == "opening_promo" else "opening_promo"
        other = self.p.get(other_key)
        if isinstance(other, dict) and other.get("required") is True:
            for k, ref in other.items():
                if k not in ("script", "cast", "main_cast", "main_script", "bilingual", "report", "document_review") or not isinstance(ref, dict) or not isinstance(ref.get("path"), str):
                    continue
                if n < 4 and k in ("bilingual", "report", "document_review"):
                    continue
                f = linked_path(ref["path"], other_key + "." + k)
                if f is not None and any(same(f, own) for own_key, own in paths.items() if not (k == own_key == "main_cast")):
                    self.error(prefix + "_COLLISION", node_key, "Only the read-only master cast may be shared between short-form nodes")
        try:
            module = word_pair_module()
            script, people, *_ = module._sources(self.path.resolve().parent, refs["script"]["path"], refs["cast"]["path"])
            if len(script) != 1 or script[0]["episode"] != 1:
                self.error(prefix + "_SCOPE", node_key + ".script", "One short-form script; internal episode index is 1")
            if node_key == "opening_promo":
                module._sources(self.path.resolve().parent, refs["main_script"]["path"], refs["main_cast"]["path"])
            master = read_json(paths["main_cast"])
            entries = master.get("characters")
            if not isinstance(entries, list) or any(not isinstance(e, dict) for e in entries):
                raise ValueError("Master cast must have characters")
            master_people = {e.get("id"): e for e in entries}
            if len(master_people) != len(entries):
                raise ValueError("Duplicate master-cast identity")
            for identity, person in people.items():
                if person != master_people.get(identity):
                    self.error(prefix + "_CAST", node_key + ".cast", "Each character must be an unchanged subset entry of the current master cast")
            if n >= 4:
                if paths["bilingual"].suffix.lower() != ".docx":
                    self.error(prefix + "_FORMAT", node_key + ".bilingual", "The short-form script is one bilingual DOCX")
                current = module.check_bilingual_only(self.path.resolve().parent, refs["script"]["path"],
                                                      refs["cast"]["path"], refs["bilingual"]["path"], content_kind=content_kind)
                if current.get("status") != "STRUCTURE_PASS":
                    self.error(prefix + "_CHECK", node_key, json.dumps(current.get("errors"), ensure_ascii=False))
                if read_json(paths["report"]) != current:
                    self.error(prefix + "_REPORT_STALE", node_key + ".report", "Report must match a fresh typed single-document check")
                self.document_review(refs["document_review"], {refs["bilingual"]["path"]}, node_key + ".document_review")
        except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, zipfile.BadZipFile, ET.ParseError) as exc:
            self.error(prefix + "_CHECK", node_key, str(exc))

    def document_review(self, receipt, expected, loc="delivery_contract.document_review"):
        if not isinstance(receipt, dict):
            receipt = {}
        f = self.file(receipt.get("path"), receipt.get("sha256"), loc)
        if not f:
            return
        try:
            body = read_json(f)
            if not isinstance(body, dict) or body.get("project_id") != self.p.get("project_id"):
                raise ValueError("Document review must name this project")
            self.need(body.get("reviewer"), loc + ".reviewer")
            self.need(body.get("findings"), loc + ".findings")
            documents = body.get("documents")
            if not isinstance(documents, list) or any(not isinstance(d, dict) for d in documents):
                raise ValueError("Document review must contain exactly the current expected Word records")
            paths = [d.get("path") for d in documents]
            if len(paths) != len(expected) or set(paths) != expected:
                raise ValueError("Reopen/render records must cover each current Word document exactly once")
            for doc in documents:
                self.file(doc["path"], doc.get("sha256"), loc + ".documents")
                reopen = doc.get("reopen", {})
                if reopen.get("passed") is not True or reopen.get("editable") is not True:
                    self.error("DELIVERY_REOPEN", loc, "Record actual reopening and editable-body verification")
                self.need(reopen.get("findings"), loc + ".reopen.findings")
                render = doc.get("render", {})
                count, pages = render.get("page_count"), render.get("pages")
                if render.get("passed") is not True or type(count) is not int or count < 1 or not isinstance(pages, list) or len(pages) != count:
                    self.error("DELIVERY_RENDER", loc, "Record actual page count and every reviewed rendered page")
                    continue
                self.need(render.get("findings"), loc + ".render.findings")
                if any(not isinstance(p, dict) or type(p.get("page")) is not int for p in pages) or [p.get("page") for p in pages] != list(range(1, count + 1)):
                    self.error("DELIVERY_RENDER_PAGES", loc, "Rendered pages must be recorded once each in declared page order")
                    continue
                actual_paths = []
                for page in pages:
                    image = self.file(page.get("path"), page.get("sha256"), loc + ".render.pages")
                    if image:
                        actual_paths.append(image)
                        data = image.read_bytes()
                        if not _render_image_valid(data, image.suffix.lower()):
                            self.error("DELIVERY_RENDER_IMAGE", loc, "Per-page render evidence must be a complete, structurally valid PNG or JPEG image")
                if len(set(actual_paths)) != len(actual_paths):
                    self.error("DELIVERY_RENDER_PAGES", loc, "Each declared page must have its own render artifact")
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            self.error("DELIVERY_DOCUMENT_REVIEW", loc, str(exc))

    def review(self, record):
        # Keep malformed evidence local to its review so status can still
        # diagnose the other records. No failed record becomes current.
        identity = record.get("id") if isinstance(record, dict) else None
        try:
            if not isinstance(record, dict):
                raise ValueError("Review registration must be an object")
            self._review(record)
        except (OSError, ValueError, TypeError, AttributeError, KeyError,
                IndexError, RecursionError) as exc:
            self.error("REVIEW_FILE", "reviews." + str(identity), str(exc))

    def _review(self, record):
        loc = "reviews." + str(record.get("id"))
        receipt = {k: v for k, v in record.items() if k != "registration_fingerprint"}
        if record.get("registration_fingerprint") != digest(receipt):
            self.error("REVIEW_REGISTRATION_CHANGED", loc, "Registered review metadata changed; register a new actual review rather than updating SHA fields")
        if record.get("stage") not in STAGES or record.get("kind") not in KINDS:
            self.error("ENUM", loc, "Unknown review stage/kind")
            return
        f = self.file(record.get("path"), record.get("sha256"), loc)
        if not f:
            return
        try:
            body = read_json(f)
        except (ValueError, OSError) as exc:
            self.error("REVIEW_FILE", loc, str(exc))
            return
        for k in ("id", "project_id", "stage", "kind"):
            if body.get(k) != record.get(k):
                self.error("REVIEW_RECORD_MISMATCH", loc, "Review file and registration differ on " + k)
        self.need(body.get("reviewer"), loc + ".reviewer")
        self.need(body.get("findings"), loc + ".findings")
        if body.get("verdict") not in ("pass", "revise", "blocked"):
            self.error("ENUM", loc + ".verdict", "Use pass/revise/blocked")
        if body.get("verdict") != "pass":
            self.error("REVIEW_NOT_PASS", loc, "Review does not record a pass")
        current = fingerprint(self.p, self.path, record["stage"], record["kind"])
        if record.get("fingerprint") != current:
            self.error("REVIEW_STALE", loc, "Relevant inputs/results changed; perform and register a new review")
        snap_path = body.get("snapshot_file")
        snap = self.file(snap_path, record.get("snapshot_sha256"), loc + ".snapshot")
        if not snap:
            return
        try:
            frozen = read_json(snap)
        except (ValueError, OSError) as exc:
            self.error("SNAPSHOT_FILE", loc, str(exc))
            return
        if any(frozen.get(k) != record.get(k) for k in ("project_id", "stage", "kind", "fingerprint")):
            self.error("SNAPSHOT_MISMATCH", loc, "Snapshot must bind this project, phase and current dependencies")
        if digest(frozen.get("dependencies")) != frozen.get("fingerprint"):
            self.error("SNAPSHOT_INTEGRITY", loc, "Snapshot dependency projection does not match its fingerprint")
        if record["kind"] == "independent_consensus":
            if frozen.get("substantive_points") != stage_points(self.p, record["stage"]):
                self.error("CONSENSUS_DENOMINATOR", loc, "Frozen substantive points differ from current points")
            initial = frozen.get("initial_judgments", [])
            if len(initial) != 2 or len({i.get("reviewer") for i in initial}) != 2 or len({i.get("path") for i in initial}) != 2:
                self.error("INDEPENDENT_INITIALS", loc, "Require two named reviewers and two distinct real initial-judgment files frozen before discussion")
            for i in initial:
                self.need(i.get("reviewer"), loc + ".initial.reviewer")
                initial_file = self.file(i.get("path"), i.get("sha256"), loc + ".initial")
                if initial_file:
                    try:
                        judgment = read_json(initial_file)
                        if judgment.get("project_id") != self.p.get("project_id") or judgment.get("reviewer") != i.get("reviewer"):
                            self.error("INITIAL_IDENTITY", loc, "Initial judgment project/reviewer must match the frozen record")
                        self.point_records(judgment.get("judgments"), frozen.get("substantive_points", []), loc + ".initial", initial=True)
                    except (ValueError, OSError) as exc:
                        self.error("INITIAL_FILE", loc, str(exc))
            discussion = body.get("discussion", {})
            discussion_file = self.file(discussion.get("path"), record.get("discussion_sha256"), loc + ".discussion")
            self.need(discussion.get("reason"), loc + ".discussion.reason")
            self.need(discussion.get("remaining_differences"), loc + ".discussion.remaining_differences")
            if discussion_file:
                try:
                    discussed = read_json(discussion_file)
                    if discussed.get("project_id") != self.p.get("project_id"):
                        self.error("CROSS_PROJECT", loc + ".discussion", "Discussion belongs to a different drama")
                    self.point_records(discussed.get("points"), frozen.get("substantive_points", []), loc + ".discussion")
                except (ValueError, OSError) as exc:
                    self.error("DISCUSSION_FILE", loc, str(exc))

    def point_records(self, records, points, loc, initial=False):
        if not points:
            self.error("CONSENSUS_DENOMINATOR", loc, "Freeze non-empty substantive point IDs/questions before discussion")
            return
        expected = {p.get("id") for p in points}
        if not isinstance(records, list) or any(not isinstance(r, dict) for r in records):
            self.error("CONSENSUS_POINTS", loc, "Point records must be a list of objects")
            return
        ids = [r.get("point_id") for r in records]
        if set(ids) != expected or len(ids) != len(set(ids)):
            self.error("CONSENSUS_DENOMINATOR", loc, "Every frozen point must appear exactly once; no additions or omissions")
        point_groups = {}
        critical = set()
        for point in points:
            function = point.get("function_id")
            if not meaningful(function):
                self.error("FUNCTION_ID", loc, "Frozen points must declare their function/plan group")
                return
            kind = point.get("kind", "critical")
            if kind not in ("critical", "preference") or (kind == "preference" and point.get("blocking") is True):
                self.error("CONSENSUS_POINT_KIND", loc, "Only a frozen nonblocking preference may retain a difference")
                return
            point_groups[point["id"]] = function
            if kind == "critical":
                critical.add(point["id"])
        if not initial:
            for function in sorted(set(point_groups.values()) - {point_groups[p] for p in critical}):
                self.error("CONSENSUS_KEY_MISSING", loc, "Function/plan %s must retain its actual key acceptance judgment; preferences alone cannot establish acceptance" % function)
        blockers = {p["id"] for p in points if p.get("blocking")}
        for r in records:
            self.need(r.get("reason"), loc + "." + str(r.get("point_id")) + ".reason")
            if initial:
                # A reasoned initial state is not the final consensus verdict.
                # Keep original pending judgments intact; reason is required above.
                judgment = r.get("judgment")
                if not (isinstance(judgment, str) and judgment.strip() in ("agree", "disagree", "pending")):
                    self.need(judgment, loc + ".judgment")
                continue
            if r.get("a") not in ("agree", "disagree", "pending") or r.get("b") not in ("agree", "disagree", "pending"):
                self.error("ENUM", loc, "Both reviewers must declare agree/disagree/pending for each point")
            agreed = r.get("a") == "agree" and r.get("b") == "agree"
            if r.get("point_id") in critical and not agreed:
                self.error("CONSENSUS_KEY_UNRESOLVED", loc + "." + str(r.get("point_id")), "Function/plan %s has an unresolved key acceptance judgment; both reviewers must find its condition satisfied" % point_groups[r["point_id"]])
            elif r.get("point_id") in point_groups and not agreed:
                self.need(r.get("resolution"), loc + "." + str(r.get("point_id")) + ".resolution")
            if r.get("point_id") in blockers:
                self.need(r.get("resolution"), loc + ".resolution")
                if r.get("blocking_resolved") is not True or r.get("a") != "agree" or r.get("b") != "agree":
                    self.error("CONSENSUS_BLOCKER", loc, "All blocking points must be resolved and agreed by both reviewers")

    def run(self, include_reviews=True):
        self.schema()
        if any(e["code"] in ("SCHEMA_TYPE", "SCHEMA_VERSION", "RECORD_ID", "PROJECT_ID", "DUPLICATE_ID", "CROSS_PROJECT", "ENUM") for e in self.errors):
            return self.result()
        if STAGES.index(self.stage) >= 1:
            self.sources()
            self.analysis()
        if STAGES.index(self.stage) >= 2:
            self.design()
            self.client_decisions()
        if STAGES.index(self.stage) >= 3:
            self.drafts()
        self.opening_skit()
        self.opening_promo()
        if self.stage == "delivery":
            self.delivery()
        if self.stage == "delivery" and self.p["scope"].get("mode") == "paired":
            required = set(self.p["scope"].get("required_source_roles", {}).get("delivery", []))
            if not {"novel", "hit_script", "hit_video"}.issubset(required):
                self.error("PAIRED_DEPENDENCY", "scope", "Paired delivery must explicitly require all three paired source roles")
            observed = {e.get("source_id") for e in rows(self.p, "evidence") if e.get("kind") == "video_observation"}
            if not any(s.get("role") == "hit_video" and s.get("id") in observed for s in rows(self.p, "sources")):
                self.error("VIDEO_NOT_OBSERVED", "evidence", "Paired delivery needs recorded actual visual/audio observations")
        if include_reviews:
            for req in required_reviews(self.p, self.stage):
                if STAGES.index(req["stage"]) > STAGES.index(self.stage):
                    continue
                matching = [r for r in rows(self.p, "reviews") if r.get("stage") == req["stage"] and r.get("kind") == req["kind"]]
                if not matching:
                    self.error("REVIEW_REQUIRED", "reviews", "Missing %s/%s review" % (req["stage"], req["kind"]))
                else:
                    self.review(matching[-1])
        self.warnings.append("Validation checks recorded evidence, versions and structure; it does not prove creative quality, full semantic coverage, actual viewing, independence of thought or commercial success.")
        return self.result()

    def result(self):
        scope = self.p.get("scope")
        mode = scope.get("mode") if isinstance(scope, dict) else None
        return {"project_id": self.p.get("project_id"), "stage": self.stage,
                "status": "FAIL" if self.errors else ("LEGACY_READONLY" if self.interview_status == "legacy_unverified" else ("PLANNING_PARTIAL" if self.stage == "plan" else ("RECORDS_CURRENT" if self.stage == "delivery" else "STRUCTURE_ONLY"))),
                "scope_mode": mode if isinstance(mode, str) and mode in ("planning", "text_only", "paired") else None,
                "errors": self.errors, "warnings": self.warnings,
                "validation_mode": "legacy_readonly" if self.interview_status == "legacy_unverified" else "current_contract",
                "interview_status": self.interview_status,
                "current_design_release": not self.errors and self.interview_status in ("records_current", "not_applicable_recorded") and STAGES.index(self.stage) >= 2,
                "comparison_fingerprint": comparison_fingerprint(self.p),
                "meaning": "Current declared scope only. No semantic or market-quality certification."}


def check(p, path, stage, include_reviews=True):
    if not isinstance(p, dict):
        return {"project_id": None, "stage": stage, "status": "FAIL", "errors": [{"code": "MALFORMED_PROJECT", "location": "project", "detail": "Project JSON must be an object"}], "warnings": []}
    identity = p.get("project_id")
    if not isinstance(identity, str) or not RECORD_ID.fullmatch(identity):
        return {"project_id": None, "stage": stage, "status": "FAIL",
                "errors": [{"code": "PROJECT_ID", "location": "project_id", "detail": "Use an explicit ASCII slug unique to this drama"}], "warnings": []}
    try:
        return Check(p, path, stage).run(include_reviews)
    except (TypeError, AttributeError, KeyError, ValueError, IndexError, RecursionError) as exc:
        return {"project_id": p.get("project_id"), "stage": stage, "status": "FAIL",
                "errors": [{"code": "MALFORMED_PROJECT", "location": "project", "detail": str(exc)}], "warnings": []}


def make_snapshot(p, path, stage, kind, initial):
    result = check(p, path, "plan")
    if result["errors"]:
        raise ValueError("Project schema must pass plan check before snapshot")
    if stage == "analysis" and kind == "process_before":
        roles = p["scope"].get("required_source_roles", {}).get("analysis", [])
        if not roles:
            raise ValueError("Configure scope.required_source_roles.analysis before freezing analysis-before")
        active = needed_sources(p, "analysis")
        selected = [s for s in rows(p, "sources") if s.get("id") in active]
        if set(roles) - {s.get("role") for s in selected}:
            raise ValueError("Every required analysis source role needs an actual registered source before freezing")
        inspector = Check(p, path, "plan")
        for s in selected:
            inspector.file(s.get("path"), s.get("sha256"), "sources." + s["id"])
        if inspector.errors:
            raise ValueError("Analysis-before requires current readable source files: " + json.dumps(inspector.errors, ensure_ascii=False))
    frozen = []
    for value in initial:
        reviewer, sep, relative = value.partition("=")
        if not sep or not meaningful(reviewer):
            raise ValueError("--initial uses REVIEWER=project/relative/file")
        f = local_path(path, relative)
        if not f.is_file() or not f.stat().st_size:
            raise ValueError("Initial judgment must be an existing non-empty file")
        frozen.append({"reviewer": reviewer, "path": relative, "sha256": file_hash(f)})
    return {"snapshot_version": 1, "project_id": p["project_id"], "stage": stage, "kind": kind,
            "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "fingerprint": fingerprint(p, path, stage, kind),
            "dependencies": projection(p, path, stage, kind), "initial_judgments": frozen,
            "substantive_points": copy.deepcopy(stage_points(p, stage))}


def register_review(p, path, relative):
    f = local_path(path, relative)
    body = read_json(f)
    if not isinstance(body, dict) or not isinstance(body.get("id"), str) or not RECORD_ID.fullmatch(body["id"]):
        raise ValueError("Review ID must be a non-empty ASCII record slug")
    if any(body.get("id") == r.get("id") for table in TABLES for r in rows(p, table)):
        raise ValueError("Existing record ID cannot be overwritten; use a new review ID")
    if body.get("project_id") != p.get("project_id") or body.get("stage") not in STAGES or body.get("kind") not in KINDS:
        raise ValueError("Review project_id/stage/kind is invalid")
    snap = local_path(path, body.get("snapshot_file"))
    frozen = read_json(snap)
    record = {k: body.get(k) for k in ("id", "project_id", "stage", "kind")}
    record.update(path=relative, sha256=file_hash(f), snapshot_sha256=file_hash(snap), fingerprint=frozen.get("fingerprint"))
    if body["kind"] == "independent_consensus":
        record["discussion_sha256"] = file_hash(local_path(path, body.get("discussion", {}).get("path")))
    record["registration_fingerprint"] = digest(record)
    inspector = Check(p, path, body["stage"])
    inspector.review(record)
    if inspector.errors:
        raise ValueError("Review rejected: " + json.dumps(inspector.errors, ensure_ascii=False))
    candidate = copy.deepcopy(p)
    candidate["reviews"].append(record)
    save_project(path, candidate)
    p["reviews"].append(record)
    return {"registered": record, "note": "Evidence registered only; run the applicable full stage check before release. Semantic correctness, preference classification and mental independence remain human judgments."}


def describe():
    return {"schema_version": 1, "skill_version": "1.1.39", "stages": STAGES, "source_roles": ROLES, "review_kinds": KINDS,
            "opening_skit": "New complete projects add one independently scripted, theme-related bilingual skit; absent legacy node remains absent. Main word_pair is unchanged.",
            "opening_promo": "Optional, explicitly requested main-story promotional preview; separate bilingual output bound to the adopted main script. Omitted by default.",
            "character_interview": "New projects require real, sourced user decisions before design; interview-check is scoped to those records; legacy read-only is not current design release.",
            "client_collaboration": "v1.1.30 new complete projects require sourced source/brief/direction, paid boundary when applicable, representative sample, main manuscript adoption and separate skit choices at their applicable stages. Existing/local records remain compatible.",
            "commands": ["interview-check", "init", "register-source", "check", "snapshot", "record-review", "status", "batch", "report", "describe"],
            "contract": "../references/program-contract.md", "template": "../references/project-template.json",
            "workflow_scope": "script", "downstream": "assets, then prompts; this CLI does not generate or bind either",
            "delivery_review_baseline": DELIVERY_REVIEWS,
            "adaptation_decisions": ["retain", "adapt", "replace", "omit", "add"],
            "mechanism_bases": ["reference", "creative_hypothesis"],
            "consensus_denominator": "Legacy key name: no percentage. Each function requires key acceptance agreed, applicable stage checks satisfied and zero unresolved blockers; frozen preferences may retain reasoned differences.",
            "delivery_contract": "Default word_pair: current structure/cast, both manifested DOCX, a fresh matching pair-check report, and current reopen/render records. custom requires a sourced user format decision.",
            "analysis_before": "Set analysis source roles and register real current files before snapshot. Later coverage does not replace this input freeze.",
            "text_encodings": TEXT_ENCODINGS,
            "text_decoding": "UTF-16 BOM first; otherwise UTF-8 then GB18030. Ambiguous or BOM-less UTF-16 text requires an explicit source/output text_encoding. Existing absent fields stay absent.",
            "guarantee": "Offline structural evidence/version checks only; no automated creative or commercial scoring."}


def main(argv=None):
    # Stable machine-readable output on Windows regardless of the active code page.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("project"); init.add_argument("--id", required=True); init.add_argument("--title", required=True)
    reg = sub.add_parser("register-source")
    reg.add_argument("project"); reg.add_argument("--id", required=True); reg.add_argument("--role", choices=ROLES, required=True); reg.add_argument("--path", required=True)
    reg.add_argument("--text-encoding", choices=TEXT_ENCODINGS)
    for command in ("check", "report"):
        c = sub.add_parser(command); c.add_argument("project"); c.add_argument("--stage", choices=STAGES, default="delivery")
    snap = sub.add_parser("snapshot")
    snap.add_argument("project"); snap.add_argument("--stage", choices=STAGES, required=True); snap.add_argument("--kind", choices=KINDS, default="process_after"); snap.add_argument("--out", required=True); snap.add_argument("--initial", action="append", default=[])
    rr = sub.add_parser("record-review"); rr.add_argument("project"); rr.add_argument("--file", required=True)
    status = sub.add_parser("status"); status.add_argument("project")
    interview = sub.add_parser("interview-check"); interview.add_argument("project")
    batch = sub.add_parser("batch"); batch.add_argument("projects", nargs="+"); batch.add_argument("--stage", choices=STAGES, default="delivery")
    sub.add_parser("describe")
    args = parser.parse_args(argv)
    try:
        if args.command == "describe":
            result = describe()
        elif args.command == "init":
            result = template(args.id, args.title)
            validated = check(result, args.project, "plan")
            if validated["errors"]:
                raise ValueError(json.dumps(validated["errors"], ensure_ascii=False))
            write_new(args.project, result)
            result = {"created": str(Path(args.project)), "status": "PLANNING_PARTIAL"}
        elif args.command == "batch":
            results = []
            seen = set()
            for item in args.projects:
                try:
                    p = read_project(item)
                    r = check(p, item, args.stage)
                    identity = p.get("project_id")
                    if isinstance(identity, str) and identity in seen:
                        r["errors"].append({"code": "BATCH_PROJECT_COLLISION", "location": item, "detail": "Separate dramas must have separate project IDs"})
                        r["status"] = "FAIL"
                    if isinstance(identity, str):
                        seen.add(identity)
                    r["project_file"] = str(item)
                except (OSError, ValueError, RecursionError) as exc:
                    r = {"project_file": str(item), "status": "FAIL", "errors": [{"code": "PROJECT_READ", "detail": str(exc)}]}
                results.append(r)
            stage_status = "PLANNING_PARTIAL" if args.stage == "plan" else ("RECORDS_CURRENT" if args.stage == "delivery" else "STRUCTURE_ONLY")
            result = {"status": "FAIL" if any(r["status"] == "FAIL" for r in results) else ("LEGACY_READONLY" if any(r["status"] == "LEGACY_READONLY" for r in results) else stage_status), "projects": results,
                      "meaning": "Every project stands alone; no averaging or cross-project borrowing."}
        else:
            p = read_project(args.project)
            if args.command == "register-source":
                if not RECORD_ID.fullmatch(args.id):
                    raise ValueError("Source ID must be a non-empty ASCII record slug")
                if any(args.id == r.get("id") for t in TABLES for r in rows(p, t)):
                    raise ValueError("Existing record ID cannot be overwritten")
                f = local_path(args.project, args.path)
                source = {"id": args.id, "project_id": p["project_id"], "role": args.role, "path": args.path, "sha256": file_hash(f),
                          "coverage": {"status": "registered", "description": "File registered only; reading/viewing is not yet established.", "units": []}}
                if args.text_encoding is not None:
                    source["text_encoding"] = args.text_encoding
                candidate = copy.deepcopy(p)
                candidate["sources"].append(source)
                save_project(args.project, candidate)
                result = {"registered": source}
            elif args.command == "record-review":
                result = register_review(p, args.project, args.file)
            elif args.command == "snapshot":
                result = make_snapshot(p, args.project, args.stage, args.kind, args.initial)
                out = local_path(args.project, args.out)
                write_new(out, result)
                result = {"created": args.out, "fingerprint": result["fingerprint"]}
            elif args.command == "interview-check":
                c = Check(p, args.project, "design")
                c.schema()
                if not c.errors:
                    c.interview()
                result = c.result()
                if result["status"] == "STRUCTURE_ONLY":
                    result["status"] = "INTERVIEW_RECORDS_CURRENT"
                result["interview_decisions_ready"] = not c.errors and c.interview_status in ("records_current", "not_applicable_recorded")
                result["current_design_release"] = False
                result["meaning"] = "Interview records only: no source-analysis, whole-design, manuscript, identity or semantic certification."
            elif args.command == "status":
                if not isinstance(p.get("project_id"), str) or not RECORD_ID.fullmatch(p["project_id"]):
                    raise ValueError("project_id must be a non-empty ASCII record slug")
                checks = [check(p, args.project, s) for s in STAGES]
                reviews = []
                for r in rows(p, "reviews"):
                    metadata = r if isinstance(r, dict) else {}
                    c = Check(p, args.project, metadata.get("stage", "plan")); c.review(r)
                    reviews.append({"id": metadata.get("id"), "current": not c.errors, "errors": c.errors})
                result = {"project_id": p.get("project_id"), "comparison_fingerprint": comparison_fingerprint(p), "checks": checks, "reviews": reviews}
            else:
                result = check(p, args.project, args.stage)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result.get("status") == "FAIL" else 0
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, RecursionError, zipfile.BadZipFile, ET.ParseError) as exc:
        print(json.dumps({"status": "ERROR", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
