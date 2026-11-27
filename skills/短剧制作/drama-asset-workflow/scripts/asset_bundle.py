#!/usr/bin/env python3
"""Optional offline bundle checks and project setup; Python 3.10+, standard library."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

MANIFEST = "bundle-manifest.json"
CAPABILITIES = (
    "read_files", "view_images", "research", "generate", "edit",
    "pass_references", "save", "independent_review",
)
BOUNDARIES = [
    "Only package structure, bytes, declared local links and initialization are checked.",
    "AI host capabilities, image contents, generation, visual quality, independent review and user adoption are unverified.",
    "No network, installation, AI calls or account access is performed.",
]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def error(errors: list[dict], code: str, path: str = "", detail: str = "") -> None:
    errors.append({"code": code, "path": path, "detail": detail})


def local_path(value: object) -> str | None:
    """Return a canonical safe bundle-relative POSIX file name."""
    if not isinstance(value, str) or not value or "\\" in value or ":" in value:
        return None
    if any(ord(c) < 32 or c in '<>"|?*' for c in value) or value.startswith("/"):
        return None
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    if any(part.endswith((" ", ".")) for part in parts):
        return None
    # Windows device names are unsafe even on another operating system.
    if any(re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", part.split(".")[0], re.I)
           for part in parts):
        return None
    return PurePosixPath(value).as_posix()


def contained(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def is_link(path: Path) -> bool:
    attributes = getattr(path.lstat(), "st_file_attributes", 0)
    return path.is_symlink() or bool(attributes & 0x400)


def markdown_targets(body: str) -> list[str]:
    """Collect inline and reference-definition links; skip fenced code examples."""
    body = re.sub(r"(?ms)^\s*(```+|~~~+)[^\n]*\n.*?^\s*\1\s*$", "", body)
    found = []
    for match in re.finditer(r"!?\[[^\]\n]*\]\(\s*(<[^>\n]+>|[^\s)]+)(?:\s+[^\n)]*)?\)", body):
        found.append(match.group(1).strip("<>"))
    for match in re.finditer(r"(?m)^\s{0,3}\[[^\]\n]+\]:\s*(<[^>\n]+>|\S+)", body):
        found.append(match.group(1).strip("<>"))
    return found


def check_package(package_dir: str) -> dict:
    root = Path(package_dir).expanduser().resolve()
    errors: list[dict] = []
    facts = {"package_dir": str(root), "current_manifest_sha256": None,
             "files_declared": 0, "files_observed": 0, "files_verified": 0,
             "markdown_local_links_checked": 0}
    result = {"status": "FAILED", "operation": "check", "errors": errors,
              "facts": facts, "boundaries": BOUNDARIES.copy()}
    if not root.is_dir():
        error(errors, "PACKAGE_DIRECTORY_MISSING", detail="Expected an existing package directory.")
        return result
    try:
        manifest_file = root / MANIFEST
        if is_link(manifest_file):
            error(errors, "SYMLINK_NOT_ALLOWED", MANIFEST)
            return result
        raw = manifest_file.read_bytes()
        facts["current_manifest_sha256"] = digest(raw)
        manifest = json.loads(raw.decode("utf-8-sig"))
    except (OSError, ValueError, UnicodeError) as exc:
        error(errors, "MANIFEST_UNREADABLE", MANIFEST, str(exc))
        return result
    if not isinstance(manifest, dict):
        error(errors, "MANIFEST_SCHEMA_INVALID", MANIFEST, "Expected an object.")
        return result
    if type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 1:
        error(errors, "MANIFEST_SCHEMA_INVALID", MANIFEST, "schema_version must be integer 1.")
    for key in ("package_name", "version"):
        if not isinstance(manifest.get(key), str) or not manifest[key].strip():
            error(errors, "MANIFEST_SCHEMA_INVALID", MANIFEST, key + " must be a nonempty string.")
    rows = manifest.get("files")
    if not isinstance(rows, list) or not rows:
        error(errors, "MANIFEST_FILES_INVALID", MANIFEST, "files must be a nonempty array.")
        return result
    facts["files_declared"] = len(rows)
    declared: dict[str, dict] = {}
    case_names: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            error(errors, "MANIFEST_FILE_INVALID", detail="Each files item must be an object.")
            continue
        name = local_path(row.get("path"))
        if name is None or name == MANIFEST:
            error(errors, "UNSAFE_MANIFEST_PATH", str(row.get("path")))
            continue
        if name.casefold() in case_names:
            error(errors, "DUPLICATE_MANIFEST_PATH", name)
            continue
        case_names.add(name.casefold())
        declared[name] = row
        if not isinstance(row.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"]):
            error(errors, "MANIFEST_HASH_INVALID", name)
        if type(row.get("bytes")) is not int or row["bytes"] < 0:
            error(errors, "MANIFEST_SIZE_INVALID", name)
    for key in ("entrypoint", "skill_entrypoint"):
        name = local_path(manifest.get(key))
        if name is None or name not in declared:
            error(errors, "ENTRYPOINT_INVALID", str(manifest.get(key)), key)
    observed: set[str] = set()
    try:
        for current, dirs, files in os.walk(root, followlinks=False):
            for name in dirs[:]:
                child = Path(current) / name
                # A reparse junction can be a directory without is_symlink on old Python.
                if is_link(child) or not contained(child.resolve(), root):
                    error(errors, "SYMLINK_OR_ESCAPE_NOT_ALLOWED", child.relative_to(root).as_posix())
                    dirs.remove(name)
            for name in files:
                child = Path(current) / name
                rel = child.relative_to(root).as_posix()
                if is_link(child) or not contained(child.resolve(), root):
                    error(errors, "SYMLINK_OR_ESCAPE_NOT_ALLOWED", rel)
                    continue
                if rel != MANIFEST:
                    observed.add(rel)
    except OSError as exc:
        error(errors, "PACKAGE_ENUMERATION_FAILED", detail=str(exc))
    facts["files_observed"] = len(observed)
    for name in sorted(observed - declared.keys()):
        error(errors, "UNLISTED_FILE", name)
    for name in sorted(declared.keys() - observed):
        error(errors, "MISSING_FILE", name)
    for name in sorted(observed & declared.keys()):
        child = root / name
        try:
            data = child.read_bytes()
            row = declared[name]
            size_ok = type(row.get("bytes")) is int and len(data) == row["bytes"]
            hash_ok = digest(data) == row.get("sha256")
            if not size_ok:
                error(errors, "SIZE_MISMATCH", name, "Observed bytes: " + str(len(data)))
            if not hash_ok:
                error(errors, "HASH_MISMATCH", name)
            if size_ok and hash_ok:
                facts["files_verified"] += 1
            if child.suffix.lower() != ".md":
                continue
            body = data.decode("utf-8-sig")
            for target in markdown_targets(body):
                if target.startswith("#"):
                    continue
                try:
                    split = urlsplit(target)
                except ValueError as exc:
                    error(errors, "MARKDOWN_LINK_INVALID", name, str(exc))
                    continue
                if split.scheme in ("https", "http", "mailto"):
                    continue
                if split.scheme or split.netloc:
                    error(errors, "NONPORTABLE_MARKDOWN_LINK", name, target)
                    continue
                path = unquote(split.path)
                if not path:
                    continue
                if path.startswith(("/", "\\")) or "\\" in path or ":" in path:
                    error(errors, "UNSAFE_MARKDOWN_LINK", name, target)
                    continue
                resolved = (child.parent / path).resolve()
                facts["markdown_local_links_checked"] += 1
                if not contained(resolved, root):
                    error(errors, "MARKDOWN_LINK_ESCAPE", name, target)
                elif not resolved.exists():
                    error(errors, "MARKDOWN_LINK_MISSING", name, target)
                elif resolved.is_file() and resolved.relative_to(root).as_posix() not in declared:
                    error(errors, "MARKDOWN_LINK_UNLISTED", name, target)
        except (OSError, UnicodeError, ValueError) as exc:
            error(errors, "FILE_UNREADABLE", name, str(exc))
    result["status"] = "FAILED" if errors else "BUNDLE_FILES_PASS"
    return result


def read_template(root: Path) -> dict:
    template = json.loads((root / "templates/project-record.json").read_text(encoding="utf-8-sig"))
    if not isinstance(template, dict) or template.get("schema_version") != "1.1.0":
        raise ValueError("Expected record schema_version 1.1.0.")
    project = template.get("project")
    if not isinstance(project, dict):
        raise ValueError("Template project must be an object.")
    expected = {"mode": "plan", "profile": "general", "output_root": None,
                "source_files": [], "required_independent": False,
                "capabilities": {name: "unknown" for name in CAPABILITIES}}
    for key, value in expected.items():
        if project.get(key) != value:
            raise ValueError("Template project." + key + " must have the frozen initial value.")
    if template.get("assets") != [] or template.get("issues") != []:
        raise ValueError("Template assets and issues must be empty arrays.")
    if template.get("checks") != {"first": "pending", "second": "pending", "general": "pending"}:
        raise ValueError("Template checks must remain pending.")
    return template


def initialize(package_dir: str, project_dir: str, mode: str, profile: str) -> dict:
    checked = check_package(package_dir)
    result = {"status": "FAILED", "operation": "init", "errors": [],
              "facts": {"package_check": checked, "project_dir": None,
                        "record_path": None, "created_paths": []},
              "boundaries": BOUNDARIES.copy()}
    if checked["status"] != "BUNDLE_FILES_PASS":
        error(result["errors"], "PACKAGE_CHECK_FAILED", detail="Initialization did not write any project files.")
        return result
    root = Path(checked["facts"]["package_dir"])
    target = Path(project_dir).expanduser().resolve()
    result["facts"]["project_dir"] = str(target)
    if contained(target, root):
        error(result["errors"], "PROJECT_INSIDE_PACKAGE", detail="Choose a separate task directory.")
        return result
    if target.exists() or target.is_symlink():
        error(result["errors"], "PROJECT_ALREADY_EXISTS", detail="Existing directories and files are never overwritten.")
        return result
    parent = target.parent
    if not parent.exists():
        error(result["errors"], "PROJECT_PARENT_MISSING", str(parent),
              "Create the intended project parent directory first; initialization does not create missing ancestors.")
        return result
    if not parent.is_dir():
        error(result["errors"], "PROJECT_PARENT_NOT_DIRECTORY", str(parent),
              "Choose an existing directory as the project parent; initialization did not write any files.")
        return result
    try:
        record = read_template(root)
    except (OSError, ValueError, UnicodeError) as exc:
        error(result["errors"], "RECORD_TEMPLATE_INVALID", "templates/project-record.json", str(exc))
        return result
    record["project"]["mode"] = mode
    record["project"]["profile"] = profile
    record["project"]["output_root"] = str(target)
    localization = None
    if profile in ("neutral-spanish", "latam", "spain"):
        localization = json.loads((root / "references/localization/templates/project-profile.json").read_text(encoding="utf-8-sig"))
        if profile == "spain":
            localization["setting"]["country"] = "Spain"
        record["project"]["localization_profile"] = "work/本地化配置.json"
    created: list[Path] = []
    record_path = target / "work" / "任务记录.json"
    try:
        # Do not create missing ancestors: this also makes rollback exact and bounded.
        target.mkdir(exist_ok=False)
        created.append(target)
        for name in ("downloads", "work", "outputs"):
            directory = target / name
            directory.mkdir(exist_ok=False)
            created.append(directory)
        if localization is not None:
            local_path = target / "work" / "本地化配置.json"
            with local_path.open("x", encoding="utf-8", newline="\n") as stream:
                created.append(local_path)
                json.dump(localization, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
        with record_path.open("x", encoding="utf-8", newline="\n") as stream:
            created.append(record_path)
            json.dump(record, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    except (OSError, ValueError) as exc:
        error(result["errors"], "PROJECT_WRITE_FAILED", detail=str(exc))
        # Remove only exact objects created here. rmdir refuses nonempty directories.
        for path in reversed(created):
            try:
                if path.is_file():
                    path.unlink()
                else:
                    path.rmdir()
            except OSError as cleanup_exc:
                error(result["errors"], "ROLLBACK_INCOMPLETE", str(path), str(cleanup_exc))
        return result
    result["status"] = "PROJECT_INITIALIZED"
    result["facts"]["record_path"] = str(record_path)
    result["facts"]["created_paths"] = [str(path) for path in created]
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "init"):
        command = commands.add_parser(name)
        command.add_argument("--package-dir", required=True, help="Complete skill directory containing the manifest.")
        command.add_argument("--json", action="store_true", help="Emit structured JSON.")
        if name == "init":
            command.add_argument("--project-dir", required=True, help="New task directory; its parent must exist.")
            command.add_argument("--mode", choices=("plan", "prompts", "generate", "edit", "review"), default="plan")
            command.add_argument("--profile", choices=("neutral-spanish", "latam", "spain", "general"), default="general")
    args = parser.parse_args()
    try:
        if args.command == "check":
            result = check_package(args.package_dir)
        else:
            result = initialize(args.package_dir, args.project_dir, args.mode, args.profile)
    except (OSError, ValueError) as exc:
        result = {"status": "FAILED", "operation": args.command,
                  "errors": [{"code": "UNEXPECTED_FILESYSTEM_ERROR", "path": "", "detail": str(exc)}],
                  "facts": {}, "boundaries": BOUNDARIES.copy()}
    if args.json:
        print(json.dumps(result, ensure_ascii=True, indent=2))
    else:
        print(result["status"])
        for item in result["errors"]:
            print(item["code"] + ": " + item["path"] + " " + item["detail"])
        for boundary in result["boundaries"]:
            print(boundary)
    return 0 if result["status"] in ("BUNDLE_FILES_PASS", "PROJECT_INITIALIZED") else 1


if __name__ == "__main__":
    sys.exit(main())
