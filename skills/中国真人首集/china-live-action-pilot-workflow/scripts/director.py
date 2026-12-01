"""Resolve the pinned director dependency without installing or modifying it."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


LOCK = Path(__file__).resolve().parents[1] / "references" / "director-lock.json"
LOCAL_ROOT = Path("D:/ai/chatgpt/CodexData/tools/manju-laoli-5b7befe9")
ROOT_ENV = "CHINA_LIVE_ACTION_DIRECTOR_ROOT"


def tree_fingerprint(root):
    """Hash Git release content, tolerating Windows text checkout line endings."""
    files = []
    for directory, subdirs, names in os.walk(root):
        here = Path(directory)
        if here == root and ".git" in subdirs:
            subdirs.remove(".git")
        subdirs[:] = [name for name in subdirs if name != "__pycache__"]
        for name in names:
            if name.endswith((".pyc", ".pyo")) or (here == root and name == ".git"):
                continue
            files.append((here / name).relative_to(root).as_posix())

    digest = hashlib.sha256()
    for name in sorted(files):
        path = root / name
        data = path.read_bytes()
        if path.suffix.lower() not in {".jpg", ".png"}:
            data = data.replace(b"\r\n", b"\n")
        digest.update(name.encode("utf-8") + b"\0")
        digest.update(hashlib.sha256(data).hexdigest().encode("ascii") + b"\n")
    return len(files), digest.hexdigest()


def doctor(root, run_self_test=False):
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    root = root.expanduser().resolve()
    report = {"status": "missing", "version": lock["version"],
              "pinned_commit": lock["commit"], "root": str(root)}
    if not root.is_dir():
        report["hint"] = "请按 references/director.md 安装固定提交，或通过 --root 指定独立目录。"
        return report
    count, digest = tree_fingerprint(root)
    report.update(file_count=count, tree_sha256=digest)
    if (count, digest) != (lock["file_count"], lock["tree_sha256"]):
        report.update(status="version_mismatch", hint="校验目录内容与固定发布不一致。")
        return report
    entries = {key: str(root / relative) for key, relative in lock["entries"].items()}
    if not all(Path(entry).is_file() for entry in entries.values()):
        report.update(status="entry_missing")
        return report
    report.update(status="ready", entries=entries)
    if run_self_test:
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", entries["stage_check"], "--self-test"],
            cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=30, check=False,
        )
        report["stage_wiring"] = (result.stdout + result.stderr).strip()
        if result.returncode:
            report["status"] = "stage_wiring_failed"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("doctor",))
    parser.add_argument("--root", type=Path, help=f"覆盖 {ROOT_ENV} 以及本机默认位置")
    parser.add_argument("--self-test", action="store_true", help="检查上游阶段脚本接线")
    args = parser.parse_args()
    try:
        report = doctor(args.root or Path(os.environ.get(ROOT_ENV) or LOCAL_ROOT), args.self_test)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        report = {"status": "error", "reason": str(error)}
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0 if report["status"] == "ready" else 1


if __name__ == "__main__":
    sys.exit(main())
