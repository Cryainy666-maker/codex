#!/usr/bin/env python3
"""Extract opaque Jumeng storyboard prompt blocks from DOCX, TXT, or MD files."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable
from xml.etree import ElementTree as ET


W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
HEADING_RE = re.compile(
    r"^\s*(?:段落|独立生成镜)\s*(EP\d{1,3}-\d{1,3}[A-Z]?)\b",
    re.IGNORECASE,
)
BRACKET_HEADING_RE = re.compile(
    r"^\s*【\s*(EP\d{1,3})\s*独立段落\s*0*(\d{1,3})([A-Z]?)\b[^】]*】\s*$",
    re.IGNORECASE,
)
TIMED_SEGMENT_HEADING_RE = re.compile(
    r"^\s*(EP\d{1,3})\s*段落\s*0*(\d{1,3})([A-Z]?)\s*[｜|]",
    re.IGNORECASE,
)
START_RE = re.compile(r"^\s*素材映射[：:]?\s*$")
END_RE = re.compile(r"^\s*画质稳定性和禁止项[：:]?\s*(.*)$")
AUDIO_ASSET_RE = re.compile(r"【音频】\s*([^；;。\n]+?\.(?:mp3|wav|m4a|aac|flac|ogg))", re.IGNORECASE)
VOICE_LINE_RE = re.compile(r"^\s*声音[：:]\s*(.*?)\s*$", re.MULTILINE)


class ExtractionError(RuntimeError):
    """Raised when prompt block boundaries are ambiguous or invalid."""


@dataclass(frozen=True)
class PromptBlock:
    id: str
    episode: str
    ordinal: int
    char_count: int
    sha256: str
    voice_labels: tuple[str, ...]
    audio_assets: tuple[str, ...]
    start_paragraph: int
    end_paragraph: int
    text: str

    def metadata(self) -> dict[str, object]:
        data = asdict(self)
        del data["text"]
        return data


def _docx_paragraph_text(paragraph: ET.Element) -> str:
    parts: list[str] = []
    for node in paragraph.iter():
        if node.tag == f"{{{W_NS}}}t":
            parts.append(node.text or "")
        elif node.tag == f"{{{W_NS}}}tab":
            parts.append("\t")
        elif node.tag in {f"{{{W_NS}}}br", f"{{{W_NS}}}cr"}:
            parts.append("\n")
    return "".join(parts)


def read_paragraphs(source: Path) -> list[str]:
    suffix = source.suffix.lower()
    if suffix == ".docx":
        try:
            with zipfile.ZipFile(source) as archive:
                document_xml = archive.read("word/document.xml")
        except (zipfile.BadZipFile, KeyError) as exc:
            raise ExtractionError(f"无法读取 DOCX 主文档：{exc}") from exc
        root = ET.fromstring(document_xml)
        return [_docx_paragraph_text(p) for p in root.iter(f"{{{W_NS}}}p")]
    if suffix in {".txt", ".md"}:
        return source.read_text(encoding="utf-8-sig").splitlines()
    raise ExtractionError(f"不支持的文件类型：{source.suffix or '(无扩展名)'}")


def _heading_id(paragraph: str) -> str | None:
    match = HEADING_RE.match(paragraph)
    if match:
        return match.group(1).upper()
    match = BRACKET_HEADING_RE.match(paragraph)
    if match:
        episode, number, suffix = match.groups()
        return f"{episode.upper()}-{int(number):02d}{suffix.upper()}"
    match = TIMED_SEGMENT_HEADING_RE.match(paragraph)
    if match:
        episode, number, suffix = match.groups()
        return f"{episode.upper()}-{int(number):02d}{suffix.upper()}"
    return None


def _next_nonempty(paragraphs: list[str], start: int, stop: int) -> int | None:
    for index in range(start, stop):
        if paragraphs[index].strip():
            return index
    return None


def _extract_voice_labels(prompt_text: str) -> tuple[str, ...]:
    mapping_section = prompt_text.split("全局基础锁定", 1)[0]
    match = VOICE_LINE_RE.search(mapping_section)
    if not match:
        return ()
    labels: list[str] = []
    for entry in re.split(r"[；;]", match.group(1)):
        label = AUDIO_ASSET_RE.sub("", entry).strip(" \t。；;")
        if label:
            labels.append(label)
    return tuple(dict.fromkeys(labels))


def extract_blocks(
    paragraphs: list[str], voice_map: dict[str, str] | None = None
) -> list[PromptBlock]:
    voice_map = voice_map or {}
    headings: list[tuple[int, str]] = []
    for index, paragraph in enumerate(paragraphs):
        block_id = _heading_id(paragraph)
        if block_id:
            headings.append((index, block_id))

    if not headings:
        raise ExtractionError(
            "未找到形如“段落EP05-01”、“独立生成镜 EP05-01”或"
            "“【EP05 独立段落01 …】”、“EP05 段落1｜…”的分镜标题。"
        )

    seen_ids: set[str] = set()
    episode_counts: dict[str, int] = {}
    blocks: list[PromptBlock] = []

    for heading_position, (heading_index, block_id) in enumerate(headings):
        if block_id in seen_ids:
            raise ExtractionError(f"分镜 ID 重复：{block_id}")
        seen_ids.add(block_id)

        stop = headings[heading_position + 1][0] if heading_position + 1 < len(headings) else len(paragraphs)
        start_candidates = [
            i for i in range(heading_index + 1, stop) if START_RE.match(paragraphs[i])
        ]
        if len(start_candidates) != 1:
            raise ExtractionError(
                f"{block_id} 应有且仅有一个独立“素材映射”段落（冒号可选），实际为 {len(start_candidates)} 个。"
            )
        start_index = start_candidates[0]

        end_candidates = [
            i for i in range(start_index + 1, stop) if END_RE.match(paragraphs[i])
        ]
        if len(end_candidates) != 1:
            raise ExtractionError(
                f"{block_id} 应有且仅有一个“画质稳定性和禁止项：”段落，实际为 {len(end_candidates)} 个。"
            )
        end_marker_index = end_candidates[0]
        end_match = END_RE.match(paragraphs[end_marker_index])
        assert end_match is not None

        if end_match.group(1).strip():
            end_index = end_marker_index
        else:
            next_content = _next_nonempty(paragraphs, end_marker_index + 1, stop)
            if next_content is None:
                raise ExtractionError(f"{block_id} 的禁止项标题后缺少内容。")
            end_index = next_content

        prompt_text = "\n".join(paragraphs[start_index : end_index + 1]).rstrip("\n") + "\n"
        voice_labels = _extract_voice_labels(prompt_text)
        explicit_audio = [match.strip() for match in AUDIO_ASSET_RE.findall(prompt_text)]
        mapped_audio = [voice_map[label] for label in voice_labels if label in voice_map]
        audio_assets = tuple(dict.fromkeys([*explicit_audio, *mapped_audio]))
        episode = block_id.split("-", 1)[0]
        episode_counts[episode] = episode_counts.get(episode, 0) + 1
        payload = prompt_text.rstrip("\n")
        blocks.append(
            PromptBlock(
                id=block_id,
                episode=episode,
                ordinal=episode_counts[episode],
                char_count=len(payload),
                sha256=hashlib.sha256(payload.encode("utf-8")).hexdigest(),
                voice_labels=voice_labels,
                audio_assets=audio_assets,
                start_paragraph=start_index + 1,
                end_paragraph=end_index + 1,
                text=prompt_text,
            )
        )

    return blocks


def filter_blocks(blocks: Iterable[PromptBlock], episode: str | None) -> list[PromptBlock]:
    selected = list(blocks)
    if episode:
        normalized = episode.upper()
        selected = [block for block in selected if block.episode == normalized]
        if not selected:
            raise ExtractionError(f"未找到源集数组：{normalized}")
    return selected


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="从 DOCX、TXT 或 Markdown 中确定性提取剧梦完整分镜提示词。"
    )
    parser.add_argument("source", type=Path, help="源 DOCX、TXT 或 Markdown 文件")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--list", action="store_true", help="列出提示词清单")
    mode.add_argument("--id", dest="block_id", help="把指定分镜提示词原文写到 stdout")
    mode.add_argument(
        "--prepare-dir",
        type=Path,
        help="一次性导出所选提示词和 manifest.json 到空目录",
    )
    mode.add_argument(
        "--verify-manifest",
        type=Path,
        help="在任何网页改动前核验原始源文件与批次 manifest 指纹",
    )
    parser.add_argument("--episode", help="仅选择一个源集数组，例如 EP05")
    parser.add_argument("--json", action="store_true", help="以 JSON 输出清单，仅与 --list 配合")
    parser.add_argument("--voice-map", type=Path, help="声音标签到音频文件名的 JSON 精确映射")
    parser.add_argument(
        "--audio-dir",
        type=Path,
        help="批次准备时校验映射音频文件的目录，仅与 --prepare-dir 配合",
    )
    parser.add_argument(
        "--origin-source",
        type=Path,
        help="使用工作副本解析时指定用户原始文件，仅与 --prepare-dir 配合",
    )
    return parser


def read_voice_map(path: Path | None) -> dict[str, str]:
    if path is None:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ExtractionError(f"无法读取声音映射：{exc}") from exc
    if not isinstance(data, dict) or not all(
        isinstance(key, str) and key.strip() and isinstance(value, str) and value.strip()
        for key, value in data.items()
    ):
        raise ExtractionError("声音映射必须是非空字符串键值组成的 JSON 对象。")
    return {key.strip(): value.strip() for key, value in data.items()}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_fingerprint(path: Path) -> dict[str, object]:
    resolved = path.resolve()
    if not resolved.is_file():
        raise ExtractionError(f"源文件不存在：{resolved}")
    stat = resolved.stat()
    return {
        "path": str(resolved),
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
        "sha256": _sha256_file(resolved),
    }


def verify_manifest(source: Path, manifest_path: Path) -> tuple[bool, dict[str, object]]:
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ExtractionError(f"无法读取批次清单：{exc}") from exc
    if not isinstance(manifest, dict):
        raise ExtractionError("批次清单必须是 JSON 对象。")

    expected = manifest.get("origin_fingerprint")
    if not isinstance(expected, dict):
        raise ExtractionError(
            "批次清单没有原始源文件指纹，属于旧版不安全清单；必须从当前原文件重新准备批次。"
        )
    required_fields = ("path", "size", "mtime_ns", "sha256")
    if any(field not in expected for field in required_fields):
        raise ExtractionError("批次清单的原始源文件指纹不完整；必须重新准备批次。")

    current = file_fingerprint(source)
    changed_fields = [
        field for field in required_fields if current[field] != expected[field]
    ]
    result: dict[str, object] = {
        "status": "match" if not changed_fields else "mismatch",
        "match": not changed_fields,
        "changed_fields": changed_fields,
        "expected": expected,
        "current": current,
        "manifest": str(manifest_path.resolve()),
        "action": (
            "continue"
            if not changed_fields
            else "stop_before_web_mutation_and_reprepare_from_current_origin"
        ),
    }
    return not changed_fields, result


def prepare_batch(
    source: Path,
    blocks: list[PromptBlock],
    output_dir: Path,
    audio_dir: Path | None,
    origin_source: Path | None = None,
) -> Path:
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ExtractionError(f"批次输出目录必须为空：{output_dir}")

    required_audio = tuple(
        dict.fromkeys(asset for block in blocks for asset in block.audio_assets)
    )
    episode_audio_union: dict[str, list[str]] = {}
    for block in blocks:
        episode_assets = episode_audio_union.setdefault(block.episode, [])
        for asset in block.audio_assets:
            if asset not in episode_assets:
                episode_assets.append(asset)
    audio_files: dict[str, dict[str, object]] = {}
    missing_audio: list[str] = []
    if audio_dir is not None:
        if not audio_dir.is_dir():
            raise ExtractionError(f"音频目录不存在：{audio_dir}")
        for filename in required_audio:
            audio_path = audio_dir / filename
            if not audio_path.is_file():
                missing_audio.append(filename)
                continue
            audio_files[filename] = {
                "path": str(audio_path.resolve()),
                "size": audio_path.stat().st_size,
                "sha256": _sha256_file(audio_path),
            }
        if missing_audio:
            raise ExtractionError("缺少映射音频文件：" + "、".join(missing_audio))

    source_fingerprint = file_fingerprint(source)
    authoritative_source = origin_source if origin_source is not None else source
    origin_fingerprint = file_fingerprint(authoritative_source)
    if source_fingerprint["sha256"] != origin_fingerprint["sha256"]:
        raise ExtractionError(
            "工作副本与当前原始源文件内容不一致；禁止准备旧批次，请重新复制当前原文件。"
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    prompt_entries: list[dict[str, object]] = []
    for block in blocks:
        prompt_file = output_dir / f"{block.id}.txt"
        prompt_file.write_text(block.text, encoding="utf-8", newline="")
        written_payload = prompt_file.read_text(encoding="utf-8").rstrip("\n")
        written_hash = hashlib.sha256(written_payload.encode("utf-8")).hexdigest()
        if written_hash != block.sha256:
            raise ExtractionError(f"批次提示词写入校验失败：{block.id}")
        entry = block.metadata()
        entry["prompt_file"] = str(prompt_file.resolve())
        prompt_entries.append(entry)

    manifest = {
        "source": str(source.resolve()),
        "source_fingerprint": source_fingerprint,
        "origin_source": str(authoritative_source.resolve()),
        "origin_fingerprint": origin_fingerprint,
        "prompt_count": len(prompt_entries),
        "prompts": prompt_entries,
        "audio_dir": str(audio_dir.resolve()) if audio_dir is not None else None,
        "required_audio": list(required_audio),
        "episode_audio_union": episode_audio_union,
        "audio_files": audio_files,
        "missing_audio": missing_audio,
    }
    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="",
    )
    return manifest_path


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if args.json and not args.list:
        parser.error("--json 只能与 --list 一起使用")
    if args.audio_dir is not None and args.prepare_dir is None:
        parser.error("--audio-dir 只能与 --prepare-dir 一起使用")
    if args.origin_source is not None and args.prepare_dir is None:
        parser.error("--origin-source 只能与 --prepare-dir 一起使用")
    if args.verify_manifest is not None and any(
        value is not None for value in (args.episode, args.voice_map, args.audio_dir, args.origin_source)
    ):
        parser.error("--verify-manifest 不与 --episode、--voice-map、--audio-dir 或 --origin-source 同用")
    if not args.source.is_file():
        parser.error(f"文件不存在：{args.source}")

    try:
        if args.verify_manifest is not None:
            matched, result = verify_manifest(args.source, args.verify_manifest)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if matched else 3

        blocks = extract_blocks(read_paragraphs(args.source), read_voice_map(args.voice_map))
        blocks = filter_blocks(blocks, args.episode)
        if args.prepare_dir is not None:
            manifest_path = prepare_batch(
                args.source,
                blocks,
                args.prepare_dir,
                args.audio_dir,
                args.origin_source,
            )
            print(str(manifest_path.resolve()))
            return 0
        if args.list:
            metadata = [block.metadata() for block in blocks]
            if args.json:
                print(json.dumps(metadata, ensure_ascii=False, indent=2))
            else:
                for item in metadata:
                    print(
                        f"{item['id']}\tepisode={item['episode']}\tordinal={item['ordinal']}"
                        f"\tchars={item['char_count']}\tsha256={item['sha256']}"
                        f"\tvoices={','.join(item['voice_labels']) or '-'}"
                        f"\taudio={','.join(item['audio_assets']) or '-'}"
                        f"\tparagraphs={item['start_paragraph']}-{item['end_paragraph']}"
                    )
            return 0

        requested_id = args.block_id.upper()
        matches = [block for block in blocks if block.id == requested_id]
        if not matches:
            raise ExtractionError(f"未找到分镜 ID：{requested_id}")
        sys.stdout.write(matches[0].text)
        return 0
    except (ExtractionError, OSError, ET.ParseError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
