"""Install the three pilot text-workflow skills from this checkout into a project."""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
SOURCES = (
    HERE / "china-live-action-pilot-workflow",
    HERE / "chinese-live-action-prompts",
    HERE.parent / "短剧制作" / "drama-prompt-generator",
)


def is_link(path):
    return path.is_symlink() or (
        path.exists()
        and getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def ignore_cache(folder, names):
    if Path(folder).name == "__pycache__":
        return [name for name in names if name.endswith(".pyc")]
    return []


def inventory(root):
    """Compare user edits by contents, including files added locally."""
    if is_link(root) or not root.is_dir():
        raise ValueError(f"技能目录不可用：{root}")
    files = {}
    for entry in root.rglob("*"):
        relative = entry.relative_to(root)
        if entry.parent.name == "__pycache__" and entry.suffix == ".pyc":
            continue
        if is_link(entry):
            raise ValueError(f"技能目录中存在链接：{entry}")
        if entry.is_file():
            with entry.open("rb") as stream:
                files[relative] = hashlib.file_digest(stream, "sha256").digest()
    return files


@contextmanager
def publish_lock(parent):
    # Keep the inode stable across independent installer processes. Closing unlocks it.
    path = parent / ".pilot-install.lock"
    if is_link(path):
        raise ValueError(f"安装锁指向链接：{path}")
    with path.open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def publish(staged, target, packages):
    if is_link(target):
        raise ValueError(f"项目技能目录指向链接：{target}")
    if not os.path.lexists(target):
        staged.rename(target)
        return
    pending = []
    for name, expected in packages.items():
        destination = target / name
        if os.path.lexists(destination):
            if inventory(destination) != expected:
                raise ValueError(f"已有技能的内容不同：{destination}。请先备份并移出旧版，再重试。")
        else:
            pending.append(name)

    published = []
    try:
        for name in pending:
            incoming, destination = staged / name, target / name
            identity = incoming.stat()
            if os.path.lexists(destination):
                raise FileExistsError(f"安装期间目标已出现：{destination}")
            incoming.rename(destination)
            published.append((destination, identity))
    except OSError:
        for destination, identity in reversed(published):
            # Never remove a directory replaced or edited by another writer.
            if (destination.is_dir() and not is_link(destination)
                    and os.path.samestat(destination.stat(), identity)
                    and inventory(destination) == packages[destination.name]):
                destination.rename(staged / destination.name)
        raise


def install(project):
    project = project.resolve()
    parent = project / ".agents"
    target = parent / "skills"
    if is_link(parent) or is_link(target):
        raise ValueError(f"项目技能目录指向链接，请指定实际项目目录：{target}")
    for source in SOURCES:
        if target.is_relative_to(source) or not (source / "SKILL.md").is_file():
            raise ValueError(f"请从完整仓库向单独的项目目录安装：{source}")
    parent.mkdir(parents=True, exist_ok=True)
    # Assemble on the same volume. Each rename publishes a complete directory.
    with tempfile.TemporaryDirectory(prefix=".pilot-install-", dir=parent) as stage:
        staged = Path(stage) / "skills"
        staged.mkdir()
        packages = {}
        for source in SOURCES:
            expected = inventory(source)
            dest = staged / source.name
            shutil.copytree(source, dest, ignore=ignore_cache)
            if inventory(dest) != expected:
                raise ValueError(f"复制后内容不一致，请重新运行：{source.name}")
            packages[source.name] = expected
        checked = staged / SOURCES[-1].name
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(checked / "scripts" / "bundle_check.py")],
            stdout=subprocess.PIPE, encoding="utf-8", check=False,
        )
        if result.returncode:
            try:
                details = ", ".join(json.loads(result.stdout)["errors"][:3])
            except (ValueError, KeyError, TypeError):
                details = result.stdout.strip()
            raise ValueError(f"通用分镜文件校验未通过：{details}。请核对 {SOURCES[-1]}。")
        with publish_lock(parent):
            publish(staged, target, packages)
    return target


def main():
    parser = argparse.ArgumentParser(description="从仓库安装真人首集文字工作流到项目")
    parser.add_argument("--project", type=Path, required=True, help="目标制作项目目录")
    args = parser.parse_args()
    if sys.version_info < (3, 11):
        parser.exit(1, "需要 Python 3.11 或更新版本。\n")
    try:
        target = install(args.project)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"安装未完成：{exc}\n")
    print(f"首集文字工作流的三个技能已就绪：{target}")


if __name__ == "__main__":
    main()
