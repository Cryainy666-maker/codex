"""从 Git 暂存区重建分镜技能的逐文件字节清单。

在技能根目录暂存要分发的增删改，发行新版本时也暂存清单头部的版本号。
运行 python -B scripts/refresh_bundle_manifest.py，然后核对并暂存生成的清单。
从干净检出复制完整技能目录（含 .gitattributes）即可分发。
在接收端运行 python -B scripts/bundle_check.py 核对覆盖和 SHA-256。
已经应用并暂存新版补丁的旧 Git 工作区，可在停止编辑后用
python -B scripts/refresh_bundle_manifest.py --repair-checkout-eol 对齐历史检出换行。
"""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from bundle_check import tree_hash


def staged_files(root):
    # Read paths and blob IDs together so concurrent worktree edits cannot mix versions.
    index = subprocess.check_output(["git", "ls-files", "--stage", "-z", "--", "."], cwd=root)
    members = []
    for entry in index.split(b"\0"):
        if not entry:
            continue
        metadata, name = entry.split(b"\t", 1)
        mode, oid, stage = metadata.split()
        path = name.decode("utf-8")
        if stage != b"0" or mode not in (b"100644", b"100755"):
            raise ValueError(f"Expected a staged regular file: {path}")
        members.append((path, oid))
    if not any(path == "bundle-manifest.json" for path, _ in members) or len(members) < 2:
        raise ValueError("Stage the skill files and the existing bundle-manifest.json first.")
    response = subprocess.check_output(["git", "cat-file", "--batch"], cwd=root,
                                       input=b"".join(oid + b"\n" for _, oid in members))
    stream = io.BytesIO(response)
    files = {}
    for path, oid in members:
        object_id, kind, size = stream.readline().split()
        if object_id != oid or kind != b"blob":
            raise ValueError(f"Expected a Git blob: {path}")
        files[path] = stream.read(int(size))
        if stream.read(1) != b"\n":
            raise ValueError(f"Incomplete Git blob: {path}")
    return files


def manifest_rows(files):
    rows = [{"path": path, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            for path, data in files.items() if path != "bundle-manifest.json"]
    rows.sort(key=lambda row: row["path"])
    return rows


def refresh(root):
    files = staged_files(root)
    manifest = json.loads(files["bundle-manifest.json"].decode("utf-8-sig"))
    rows = manifest_rows(files)
    manifest["files"] = rows
    manifest["tree_sha256"] = tree_hash(rows)
    output = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").replace("\n", "\r\n")
    # Match the existing manifest's byte format on every platform.
    with tempfile.TemporaryDirectory(dir=root) as temporary:
        target = Path(temporary) / "bundle-manifest.json"
        target.write_bytes(output.encode("utf-8"))
        os.replace(target, root / "bundle-manifest.json")


def checkout_file(root, name):
    path = root / name
    # Do not follow relocated subdirectories, symlinks or Windows junctions.
    if not path.is_relative_to(root) or path.resolve(strict=True) != path or not path.is_file():
        raise ValueError(f"Expected an ordinary file in the skill checkout: {name}")
    return path


def repair_checkout_eol(root):
    root = root.absolute()
    files = staged_files(root)
    manifest_file = checkout_file(root, "bundle-manifest.json")
    if manifest_file.read_bytes() != files["bundle-manifest.json"]:
        raise ValueError("Working manifest differs from the staged release. Preserve edits and check the release first.")
    manifest = json.loads(files["bundle-manifest.json"].decode("utf-8-sig"))
    rows = manifest_rows(files)
    if manifest.get("files") != rows or manifest.get("tree_sha256") != tree_hash(rows):
        raise ValueError("Staged files differ from the staged release manifest.")

    # Preflight the entire set before repairing the first file.
    originals = {}
    for row in rows:
        name = row["path"]
        expected = files[name]
        actual = checkout_file(root, name).read_bytes()
        if actual == expected:
            continue
        if b"\0" in expected or actual.replace(b"\r\n", b"\n") != expected.replace(b"\r\n", b"\n"):
            raise ValueError(f"Local content change; no repair started: {name}")
        expected.decode("utf-8")  # Only this package's UTF-8 text files qualify.
        originals[name] = actual

    with tempfile.TemporaryDirectory(dir=root) as temporary:
        replacement = Path(temporary) / "replacement"
        for name, original in originals.items():
            path = checkout_file(root, name)
            replacement.write_bytes(files[name])
            shutil.copymode(path, replacement)
            if checkout_file(root, name).read_bytes() != original:
                raise ValueError(f"Changed during repair; stopped at: {name}")
            os.replace(replacement, path)
    return len(originals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repair-checkout-eol", action="store_true",
                        help="restore only verified line-ending differences in an existing Git checkout")
    root = Path(__file__).resolve().parents[1]
    try:
        if parser.parse_args().repair_checkout_eol:
            print(f"Repaired {repair_checkout_eol(root)} checkout file(s).")
        else:
            refresh(root)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
