"""Recover an exact codec from official archives; never run the installer.

This creates a new isolated runtime only. It does not authorize or perform draft writes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request

VERSION = "11.6.0.14552"
INSTALLER = {
    "url": "https://lf3-package.vlabstatic.com/obj/faceu-packages/Jianying_11_6_0_14552_jianyingpro_0_creatortool.exe",
    "filename": "Jianying_11_6_0_14552_official.exe",
    "size": 923476976,
    "sha256": "410441c0cb4150216127d6cda2e242d41a152f3e2e4a749227ea4af52215ca48",
}
EXTRACTOR = {
    "url": "https://github.com/ip7z/7zip/releases/download/26.05/7zr.exe",
    "filename": "7zr_26_05_official.exe",
    "size": 602624,
    "sha256": "9bf582b894dfa665f852d7e9112b02290a1c303c2d95a21fcdc41ffcb03143b7",
}
MANIFEST_SHA256 = "47242973d7eba69f4395815aa31e9760a6c4a6223c01097fdb0d96ffd305e0fb"
BLOCK_SIZE = 4 * 1024 * 1024


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def checked_path(value: str | Path, *, exists: bool | None = None) -> Path:
    path = Path(value).absolute()
    if ".." in path.parts or path.is_reserved():
        raise ValueError("Parent traversal/reserved paths are not allowed")
    if any(part.endswith((" ", ".")) or ":" in part for part in path.parts[1:]):
        raise ValueError("Ambiguous paths/alternate data streams are not allowed")
    # Inspect lexical ancestors before resolve(), which would hide a junction.
    for node in [*reversed(path.parents), path]:
        if os.path.lexists(node):
            info = node.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                raise ValueError(f"Links/reparse points are not allowed: {node}")
            if node != path and not stat.S_ISDIR(info.st_mode):
                raise ValueError(f"Non-directory ancestor: {node}")
    path = path.resolve()
    if exists is True and not path.exists():
        raise ValueError(f"Missing path: {path}")
    if exists is False and path.exists():
        raise ValueError(f"Refusing to overwrite an existing path: {path}")
    return path


def verified_file(path: str | Path, expected: dict) -> Path:
    path = checked_path(path, exists=True)
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError(f"Expected an independent regular file: {path}")
    if info.st_size != expected["size"] or sha256(path) != expected["sha256"]:
        raise ValueError(f"File identity mismatch: {path.name}")
    return path


def load_manifest() -> dict:
    path = Path(__file__).with_name("codec_116_manifest.json")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != MANIFEST_SHA256:
        raise ValueError("Codec manifest identity mismatch")
    manifest = json.loads(raw)
    if manifest.get("version") != VERSION or len(manifest.get("files", {})) != 39:
        raise ValueError("Invalid codec manifest")
    for name, entry in manifest["files"].items():
        if (Path(name).name != name or "/" in name or "\\" in name or ":" in name
                or not name.endswith(".dll") or type(entry.get("size")) is not int
                or entry["size"] <= 0 or len(entry.get("sha256", "")) != 64
                or any(c not in "0123456789abcdef" for c in entry["sha256"])):
            raise ValueError("Unsafe codec manifest entry")
    return manifest


def download_verified(spec: dict, cache: Path) -> Path:
    cache = checked_path(cache, exists=True)
    if not cache.is_dir():
        raise ValueError("Download cache must be an existing directory")
    final = checked_path(cache / spec["filename"])
    if final.exists():
        return verified_file(final, spec)
    partial = checked_path(final.with_suffix(final.suffix + ".part"))
    owner = checked_path(final.with_suffix(final.suffix + ".part.json"))
    identity = {key: spec[key] for key in ("url", "size", "sha256")}
    if partial.exists() or owner.exists():
        if not (partial.is_file() and owner.is_file()):
            raise ValueError("Incomplete download ownership record; refusing existing files")
        if partial.stat().st_nlink != 1 or owner.stat().st_nlink != 1:
            raise ValueError("Linked download state is not allowed")
        if json.loads(owner.read_text(encoding="utf-8")) != identity:
            raise ValueError("Download state belongs to different input")
    else:
        with owner.open("x", encoding="utf-8") as stream:
            json.dump(identity, stream, sort_keys=True)
        try:
            with partial.open("xb"):
                pass
        except BaseException:
            owner.unlink()
            raise
    offset = partial.stat().st_size
    if offset > spec["size"]:
        raise ValueError("Partial download exceeds expected size")
    last_progress = -1
    while offset < spec["size"]:
        end = min(offset + BLOCK_SIZE, spec["size"]) - 1
        for attempt in range(3):
            try:
                request = urllib.request.Request(spec["url"], headers={
                    "Range": f"bytes={offset}-{end}",
                    "Accept-Encoding": "identity", "User-Agent": "Jianying-Codec-Recovery/1",
                })
                with urllib.request.urlopen(request, timeout=60) as response:
                    full = response.status == 200 and offset == 0 and spec["size"] <= BLOCK_SIZE
                    expected_length = spec["size"] if full else end - offset + 1
                    if not full and (response.status != 206 or response.headers.get("Content-Range")
                                     != f"bytes {offset}-{end}/{spec['size']}"):
                        raise ValueError("Server returned a different download range")
                    data = response.read(expected_length + 1)
                    if len(data) != expected_length:
                        raise ValueError("Truncated or oversized download response")
                checked_path(partial, exists=True)
                if partial.stat().st_nlink != 1 or partial.stat().st_size != offset:
                    raise ValueError("Download state changed while fetching")
                with partial.open("ab") as stream:
                    stream.write(data)
                    stream.flush()
                    os.fsync(stream.fileno())
                offset += len(data)
                progress = offset * 100 // spec["size"]
                if progress // 5 != last_progress // 5:
                    print(f"Downloading {spec['filename']}: {progress}%", flush=True)
                    last_progress = progress
                break
            except (OSError, ValueError) as exc:
                if attempt == 2:
                    raise RuntimeError("Download interrupted; verified-prefix state retained for resume") from exc
                time.sleep(attempt + 1)
    verified_file(partial, spec)
    if final.exists():
        raise ValueError("Download destination appeared during download")
    partial.rename(final)
    owner.unlink()
    return final


def verify_runtime(output: Path, manifest: dict, *, allow_record: bool = True) -> dict:
    output = checked_path(output, exists=True)
    entries = list(output.iterdir())
    actual_paths = {item.name.casefold(): item for item in entries}
    if len(entries) != len(actual_paths):
        raise ValueError("Case-colliding recovered filenames")
    actual = set(actual_paths)
    allowed = set(manifest["files"])
    if actual != allowed and (not allow_record or actual != allowed | {"codec_recovery.json"}):
        raise ValueError(f"Recovered runtime file set mismatch: missing={sorted(allowed - actual)}, unexpected={sorted(actual - allowed)}")
    if "codec_recovery.json" in actual:
        record = checked_path(output / "codec_recovery.json", exists=True)
        if not record.is_file() or record.stat().st_nlink != 1:
            raise ValueError("Recovery record must be an independent regular file")
    return {name: {"size": spec["size"], "sha256": sha256(verified_file(actual_paths[name], spec))}
            for name, spec in manifest["files"].items()}


def checked_output(output: Path) -> Path:
    output = checked_path(output, exists=False)
    parent = checked_path(output.parent, exists=True)
    if not parent.is_dir() or output == Path(output.anchor):
        raise ValueError("Output must have an existing directory parent")
    folded = [part.casefold() for part in output.parts]
    if any(part in ("windows", "windowsapps", "program files", "program files (x86)") for part in folded):
        raise ValueError("Output must not be inside a system/application installation directory")
    if "jianyingpro" in folded and "apps" in folded:
        raise ValueError("Output must not be inside Jianying's installation directory")
    if "jianyingpro drafts" in folded or any(
            (ancestor / "draft_content.json").exists() or (ancestor / "draft_info.json").exists()
            for ancestor in output.parents):
        raise ValueError("Output must not be inside a draft or draft root")
    return output


def recover(output: Path, installer: Path, extractor: Path, manifest: dict) -> dict:
    output = checked_output(output)
    parent = output.parent
    installer = verified_file(installer, INSTALLER)
    extractor = verified_file(extractor, EXTRACTOR)
    if output in installer.parents or output in extractor.parents:
        raise ValueError("Output overlaps an input")
    staging = Path(tempfile.mkdtemp(prefix=f".{output.name}.recovery-", dir=parent))
    try:
        env = os.environ.copy()
        env.update({"TEMP": str(staging), "TMP": str(staging)})
        args = [str(extractor), "e", "-t7z", "-spd", "-bd", "-bb0", "-aos", f"-o{staging}",
                str(installer)] + [f"JYPacket\\{VERSION}\\{name}" for name in manifest["files"]]
        result = subprocess.run(args, cwd=staging, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=1800, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"Archive extraction failed: exit {result.returncode}")
        files = verify_runtime(staging, manifest, allow_record=False)
        verified_file(installer, INSTALLER)
        verified_file(extractor, EXTRACTOR)
        report = {"status": "RECOVERED_CODEC_ONLY", "codec_version": VERSION,
                  "installer_sha256": INSTALLER["sha256"], "extractor_sha256": EXTRACTOR["sha256"],
                  "installer_executed": False, "installed_app_modified": False,
                  "drafts_accessed": False, "machine_compatibility_tested": False, "files": files}
        (staging / "codec_recovery.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        checked_path(output, exists=False)
        staging.rename(output)
        return report
    finally:
        if staging.exists():
            # Only this freshly allocated, checked sibling directory is eligible for cleanup.
            checked_path(staging, exists=True)
            if staging.parent != parent or not staging.name.startswith(f".{output.name}.recovery-"):
                raise RuntimeError("Refusing unexpected cleanup target")
            shutil.rmtree(staging)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New isolated runtime directory; never an installed app or draft directory")
    parser.add_argument("--installer", type=Path, help="Already downloaded exact official 11.6 installer")
    parser.add_argument("--extractor", type=Path, help="Already downloaded exact official 7zr 26.05")
    parser.add_argument("--cache", type=Path, help="Existing download directory, required when an input is omitted")
    args = parser.parse_args(argv)
    checked_output(args.output)
    manifest = load_manifest()
    if (args.installer is None or args.extractor is None) and args.cache is None:
        parser.error("Provide both --installer and --extractor, or an existing --cache directory")
    installer = args.installer if args.installer else download_verified(INSTALLER, args.cache)
    extractor = args.extractor if args.extractor else download_verified(EXTRACTOR, args.cache)
    report = recover(args.output, installer, extractor, manifest)
    print(json.dumps({"status": report["status"], "file_count": len(report["files"]),
                      "output": str(args.output.absolute()), "machine_compatibility_tested": False}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Failed safely: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
