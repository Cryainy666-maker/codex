"""Check physical isolation and an unchanged source; never edit either draft."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
from pathlib import Path


REPARSE = 0x400


class CheckError(Exception):
    pass


def strict_json(content: str) -> object:
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise CheckError("JSON_DUPLICATE_KEY")
            result[key] = value
        return result

    def invalid_number(_value):
        raise CheckError("JSON_INVALID_NUMBER")

    return json.loads(content, object_pairs_hook=pairs, parse_constant=invalid_number)


def identity(path: Path) -> tuple[int, int]:
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & REPARSE:
        raise CheckError(f"REPARSE_OR_SYMLINK: {path.name}")
    if not info.st_ino:
        raise CheckError(f"FILE_ID_UNAVAILABLE: {path.name}")
    return info.st_dev, info.st_ino


def roots(source: Path, copy: Path) -> tuple[Path, Path]:
    for path in (source, copy):
        if not path.is_dir():
            raise CheckError("DRAFT_DIRECTORY_MISSING")
        identity(path)
    source, copy = source.resolve(strict=True), copy.resolve(strict=True)
    if source == copy or source in copy.parents or copy in source.parents:
        raise CheckError("DRAFT_ROOTS_OVERLAP")
    if identity(source) == identity(copy):
        raise CheckError("DRAFT_ROOTS_SAME_IDENTITY")
    return source, copy


def draft_identity(root: Path) -> dict:
    """Reject non-drafts and compare declared project/timeline IDs; not lineage proof."""
    for relative in ("draft_content.json", "draft_meta_info.json", "Timelines/project.json"):
        path = root / relative
        if not path.is_file():
            raise CheckError(f"DRAFT_STRUCTURE_MISSING: {relative}")
        identity(path)
    data = strict_json((root / "Timelines/project.json").read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise CheckError("DRAFT_IDENTITY_INVALID")
    project_id, main_id, timelines = data.get("id"), data.get("main_timeline_id"), data.get("timelines")
    if not isinstance(project_id, str) or not project_id.strip() or not isinstance(main_id, str) or not isinstance(timelines, list):
        raise CheckError("DRAFT_IDENTITY_INVALID")
    ids = [item.get("id") if isinstance(item, dict) else None for item in timelines]
    if not ids or any(not isinstance(item, str) or re.fullmatch(r"[A-Za-z0-9_-]{1,128}", item) is None for item in ids):
        raise CheckError("DRAFT_TIMELINE_IDS_INVALID")
    if len(ids) != len({item.casefold() for item in ids}) or main_id not in ids:
        raise CheckError("DRAFT_MAIN_TIMELINE_INVALID")
    for timeline_id in ids:
        path = root / "Timelines" / timeline_id / "draft_content.json"
        if not path.is_file():
            raise CheckError("DRAFT_TIMELINE_FILE_MISSING")
        identity(path)
    return {"project_id": project_id, "main_timeline_id": main_id, "timeline_ids": sorted(ids)}


def scan(root: Path, include_hash: bool) -> tuple[dict[str, str], set[tuple[int, int]]]:
    hashes: dict[str, str] = {}
    ids: set[tuple[int, int]] = set()
    identity(root)
    def fail_walk(error: OSError) -> None:
        raise error

    for current, dirs, files in os.walk(root, followlinks=False, onerror=fail_walk):
        folder = Path(current)
        for name in dirs:
            entry = folder / name
            info = entry.lstat()
            identity(entry)
            if not stat.S_ISDIR(info.st_mode):
                raise CheckError("NON_DIRECTORY_ENTRY")
        for name in files:
            entry = folder / name
            before = entry.lstat()
            file_id = identity(entry)
            if not stat.S_ISREG(before.st_mode):
                raise CheckError("NON_REGULAR_FILE")
            if before.st_nlink != 1:
                raise CheckError(f"HARDLINK_PRESENT: {entry.name}")
            if file_id in ids:
                raise CheckError("DUPLICATE_FILE_ID")
            ids.add(file_id)
            if include_hash:
                with entry.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                after = entry.lstat()
                if identity(entry) != file_id or (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                    raise CheckError(f"FILE_CHANGED_WHILE_READING: {entry.name}")
                hashes[entry.relative_to(root).as_posix()] = digest
    if not ids:
        raise CheckError("EMPTY_DRAFT_DIRECTORY")
    return hashes, ids


def inspect(source: Path, copy: Path) -> dict:
    source, copy = roots(source, copy)
    hashes, source_ids = scan(source, True)
    _, copy_ids = scan(copy, False)
    if source_ids & copy_ids:
        raise CheckError("SOURCE_AND_COPY_SHARE_FILES")
    source_project, copy_project = draft_identity(source), draft_identity(copy)
    if source_project != copy_project:
        raise CheckError("COPY_IDENTITY_MISMATCH")
    return {"source": str(source), "copy": str(copy), "source_root_id": list(identity(source)),
            "copy_root_id": list(identity(copy)), "source_files_sha256": hashes,
            "project_identity": source_project, "copy_file_count": len(copy_ids)}


def read_report(path: Path, expected: str) -> tuple[dict, tuple[int, int]]:
    if not isinstance(expected, str) or re.fullmatch(r"[0-9a-f]{64}", expected) is None:
        raise CheckError("REPORT_SHA256_INVALID")
    info = path.lstat()
    file_id = identity(path)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise CheckError("REPORT_NOT_REGULAR_OR_HARDLINKED")
    content = path.read_bytes()
    after = path.lstat()
    if identity(path) != file_id or (info.st_size, info.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise CheckError("REPORT_CHANGED_WHILE_READING")
    if hashlib.sha256(content).hexdigest() != expected:
        raise CheckError("REPORT_SHA256_MISMATCH")
    value = strict_json(content.decode("utf-8-sig"))
    if not isinstance(value, dict):
        raise CheckError("INVALID_BASELINE")
    return value, file_id


def assert_report_unchanged(path: Path, expected: str, file_id: tuple[int, int]) -> None:
    _, after_id = read_report(path, expected)
    if after_id != file_id:
        raise CheckError("REPORT_IDENTITY_CHANGED")


def write_report(path: Path, protected_parents: tuple[Path, ...], value: dict) -> tuple[Path, str]:
    path = path.resolve()
    package_root = Path(__file__).resolve().parents[1]
    if not path.parent.is_dir() or package_root in path.parents or any(parent in path.parents for parent in protected_parents):
        raise CheckError("REPORT_MUST_BE_OUTSIDE_DRAFT_ROOTS")
    content = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    with path.open("xb") as stream:
        stream.write(content)
    sha = hashlib.sha256(content).hexdigest()
    read_report(path, sha)
    return path, sha


def main() -> int:
    parser = argparse.ArgumentParser(description="验证两个草稿目录的文件隔离并记录原稿基线，不修改草稿。")
    sub = parser.add_subparsers(dest="mode", required=True)
    snapshot = sub.add_parser("snapshot")
    snapshot.add_argument("--source", type=Path, required=True)
    snapshot.add_argument("--report", type=Path, required=True)
    check = sub.add_parser("check")
    check.add_argument("--baseline", type=Path, required=True)
    check.add_argument("--baseline-sha256", required=True)
    check.add_argument("--copy", type=Path, required=True)
    check.add_argument("--report", type=Path, required=True)
    verify = sub.add_parser("verify")
    verify.add_argument("--report", type=Path, required=True)
    verify.add_argument("--report-sha256", required=True)
    args = parser.parse_args()
    try:
        if args.mode == "snapshot":
            identity(args.source)
            source = args.source.resolve(strict=True)
            if not source.is_dir():
                raise CheckError("DRAFT_DIRECTORY_MISSING")
            hashes, _ = scan(source, True)
            project = draft_identity(source)
            before = {"schema": 1, "stage": "SOURCE_BEFORE_COPY", "source": str(source),
                      "source_root_id": list(identity(source)), "source_files_sha256": hashes,
                      "project_identity": project}
            report_path, report_sha = write_report(args.report, (source.parent,), before)
            result = {"status": "SOURCE_BEFORE_COPY_RECORDED", "source_file_count": len(hashes),
                      "report": str(report_path), "report_sha256": report_sha}
        elif args.mode == "check":
            before, baseline_id = read_report(args.baseline, args.baseline_sha256)
            if before.get("schema") != 1 or before.get("stage") != "SOURCE_BEFORE_COPY":
                raise CheckError("INVALID_PRE_COPY_BASELINE")
            current = inspect(Path(before["source"]), args.copy)
            for key in ("source", "source_root_id", "source_files_sha256", "project_identity"):
                if current[key] != before[key]:
                    raise CheckError(f"SOURCE_CHANGED_SINCE_BEFORE_COPY: {key}")
            source, copy = Path(current["source"]), Path(current["copy"])
            assert_report_unchanged(args.baseline, args.baseline_sha256, baseline_id)
            report_path, report_sha = write_report(
                args.report, (source.parent, copy.parent),
                {"schema": 1, "stage": "COPY_CHECK", **current,
                 "source_before_report": str(args.baseline.resolve(strict=True)),
                 "source_before_sha256": args.baseline_sha256},
            )
            result = {"status": "FILES_ISOLATED_IDS_MATCH_LINEAGE_UNVERIFIED", "source_file_count": len(current["source_files_sha256"]),
                      "copy_file_count": current["copy_file_count"], "report": str(report_path), "report_sha256": report_sha}
        else:
            data, report_id = read_report(args.report, args.report_sha256)
            if data.get("schema") != 1 or data.get("stage") != "COPY_CHECK":
                raise CheckError("INVALID_BASELINE")
            before_path = Path(data["source_before_report"])
            before_sha = data["source_before_sha256"]
            before, before_id = read_report(before_path, before_sha)
            if before.get("schema") != 1 or before.get("stage") != "SOURCE_BEFORE_COPY":
                raise CheckError("INVALID_PRE_COPY_BASELINE")
            for key in ("source", "source_root_id", "source_files_sha256", "project_identity"):
                if before.get(key) != data.get(key):
                    raise CheckError(f"BASELINES_DIFFER: {key}")
            current = inspect(Path(data["source"]), Path(data["copy"]))
            for key in ("source", "copy", "source_root_id", "copy_root_id", "source_files_sha256", "project_identity"):
                if current[key] != data[key]:
                    raise CheckError(f"SOURCE_OR_ROOT_CHANGED: {key}")
            assert_report_unchanged(args.report, args.report_sha256, report_id)
            assert_report_unchanged(before_path, before_sha, before_id)
            result = {"status": "SOURCE_UNCHANGED_FILES_ISOLATED_LINEAGE_UNVERIFIED", "source_file_count": len(current["source_files_sha256"]),
                      "copy_file_count": current["copy_file_count"]}
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (OSError, ValueError, KeyError, TypeError, CheckError) as exc:
        print(json.dumps({"status": "FAILED", "error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
