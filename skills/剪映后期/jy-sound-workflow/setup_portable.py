"""Generate a recipient-local runtime configuration without touching drafts."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import struct
import subprocess
import sys


HELPER = "runtime/jy-native-codec/v1/draft_crypto.py"
MANIFEST = "分享清单.json"


class SetupError(Exception):
    pass


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def existing_file(value: str | Path) -> Path:
    try:
        path = Path(value).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise SetupError(f"文件不存在或不可读取：{value}") from exc
    if not path.is_file():
        raise SetupError(f"不是文件：{path}")
    return path


def within(path: Path, directory: Path) -> bool:
    return path == directory or directory in path.parents


def verify_manifest_file(root: Path, path: Path, files: dict, actual_sha: str) -> None:
    if not within(path, root):
        raise SetupError("包内工具指向了包外，请重新解压分享包。")
    key = path.relative_to(root).as_posix()
    expected = files.get(key)
    if (not isinstance(expected, str) or len(expected) != 64
            or any(ch not in "0123456789abcdefABCDEF" for ch in expected)):
        raise SetupError(f"分享清单缺少有效的工具指纹：{key}")
    if actual_sha != expected.lower():
        raise SetupError(f"分享包内工具的指纹不符：{key}")


def check_media_tool(path: Path, name: str) -> None:
    try:
        result = subprocess.run([str(path), "-version"], stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding="utf-8", errors="replace",
                                timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SetupError(f"无法运行 {name}：{path}") from exc
    lines = result.stdout.strip().splitlines()
    if result.returncode != 0 or not lines or not lines[0].lower().startswith(name + " version"):
        raise SetupError(f"指定文件不是可运行的 {name}：{path}")


def load_bundle_tool(root: Path, relative: str, files: dict):
    path = existing_file(root / relative)
    verify_manifest_file(root, path, files, sha256(path))
    spec = importlib.util.spec_from_file_location("portable_" + path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def create_configuration(root: Path, python: Path, install_dir: Path, ffmpeg: Path,
                         ffprobe: Path, output_dir: Path, codec_dir: Path | None = None) -> Path:
    if sys.platform != "win32" or struct.calcsize("P") * 8 != 64 or sys.version_info < (3, 10):
        raise SetupError("请使用 Windows 64 位 Python 3.10 或更高版本运行。")
    root = Path(root).resolve(strict=True)
    python = existing_file(python)
    if python != existing_file(sys.executable):
        raise SetupError("--python 必须是当前运行本脚本的 Python；请用指定的 Python 重新运行。")
    try:
        install_dir = Path(install_dir).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise SetupError("剪映安装目录不存在。") from exc
    if not install_dir.is_dir():
        raise SetupError("剪映安装目录不是文件夹。")
    dll = existing_file(install_dir / "videoeditor.dll")
    ffmpeg = existing_file(ffmpeg)
    ffprobe = existing_file(ffprobe)
    if ffmpeg == ffprobe:
        raise SetupError("FFmpeg 和 FFprobe 必须分别指定不同的程序。")

    manifest = existing_file(root / MANIFEST)
    helper = existing_file(root / HELPER)
    if not within(manifest, root):
        raise SetupError("分享清单指向了包外。")
    if not within(helper, root):
        raise SetupError("包内工具指向了包外，请重新解压分享包。")
    try:
        manifest_bytes = manifest.read_bytes()
        manifest_sha = hashlib.sha256(manifest_bytes).hexdigest()
        files = json.loads(manifest_bytes.decode("utf-8-sig"))["files_sha256"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SetupError("分享清单无效。") from exc
    if not isinstance(files, dict):
        raise SetupError("分享清单的文件指纹无效。")

    editor = None
    codec_manifest = None
    codec_files = None
    codec_location = install_dir
    if codec_dir is not None:
        try:
            recovery = load_bundle_tool(root, "tools/recover_codec.py", files)
            manifest_path = existing_file(root / "tools/codec_116_manifest.json")
            verify_manifest_file(root, manifest_path, files, sha256(manifest_path))
            codec_manifest = recovery.load_manifest()
            codec_location = recovery.checked_path(codec_dir, exists=True)
            codec_files = recovery.verify_runtime(codec_location, codec_manifest)
            dll = existing_file(codec_location / "videoeditor.dll")
            checker = load_bundle_tool(root, "tools/draft_copy_check.py", files)
            exe = existing_file(install_dir / "JianyingPro.exe")
            version = checker.version_of_exe(exe)
            if not isinstance(version, str) or not version.startswith("11.7."):
                raise SetupError("独立读写组件当前只配置真实剪映 11.7；无法确认 EXE 版本或版本不符。")
            editor = {"path": str(exe), "version": version, "sha256": sha256(exe)}
        except (OSError, RuntimeError, ValueError, KeyError, TypeError) as exc:
            raise SetupError(f"独立读写组件或真实剪映身份校验失败：{exc}") from exc

    output_dir = Path(output_dir).expanduser()
    if not output_dir.is_absolute() or not output_dir.name:
        raise SetupError("配置目录须为完整路径，并且必须是尚不存在的新文件夹。")
    try:
        parent = output_dir.parent.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise SetupError("配置目录的上级文件夹不存在。") from exc
    if not parent.is_dir():
        raise SetupError("配置目录的上级路径不是文件夹。")
    output_dir = parent / output_dir.name
    if any(within(output_dir, location) for location in
           (root, install_dir, codec_location, python.parent, ffmpeg.parent, ffprobe.parent)):
        raise SetupError("配置目录须独立于分享包、剪映及工具安装目录。")
    for ancestor in (parent, *parent.parents):
        if any((ancestor / name).exists() for name in
               ("draft_info.json", "draft_content.json", "draft_meta_info.json", "Timelines")):
            raise SetupError("配置目录不能放在剪映草稿内。")
    if os.path.lexists(output_dir):
        raise SetupError("配置目录已存在；请选择新的独立文件夹，现有内容不会覆盖。")

    paths = {"python": python, "ffmpeg": ffmpeg, "ffprobe": ffprobe,
             "helper": helper, "dll": dll}
    identities = {name: sha256(path) for name, path in paths.items()}
    verify_manifest_file(root, helper, files, identities["helper"])
    for name in ("python", "ffmpeg", "ffprobe"):
        if within(paths[name], root):
            verify_manifest_file(root, paths[name], files, identities[name])
    check_media_tool(ffmpeg, "ffmpeg")
    check_media_tool(ffprobe, "ffprobe")
    if sha256(manifest) != manifest_sha or any(sha256(path) != identities[name]
                                               for name, path in paths.items()):
        raise SetupError("配置期间文件发生变化，请重新核查后再试。")
    if editor is not None:
        if sha256(Path(editor["path"])) != editor["sha256"]:
            raise SetupError("配置期间真实剪映 EXE 发生变化。")
        try:
            if recovery.verify_runtime(codec_location, codec_manifest) != codec_files:
                raise SetupError("配置期间独立读写组件发生变化。")
        except (OSError, ValueError) as exc:
            raise SetupError("配置期间独立读写组件发生变化。") from exc

    runtime = {
        "ffmpeg": {"path": str(ffmpeg), "sha256": identities["ffmpeg"]},
        "ffprobe": {"path": str(ffprobe), "sha256": identities["ffprobe"]},
        "native_codec": {"helper": str(helper), "helper_sha256": identities["helper"],
                         "install_dir": str(codec_location), "dll_sha256": identities["dll"]},
        "python": {"path": str(python), "sha256": identities["python"],
                   "version": ".".join(map(str, sys.version_info[:3])), "bits": 64},
        "setup_status": {"jianying_version_verified": False, "native_copy_roundtrip": "NOT_RUN",
                         "native_editor_open": "NOT_RUN", "media_listening": "NOT_RUN"},
    }
    if editor is not None:
        runtime["editor"] = editor
        runtime["native_layout_profile"] = "jianying_11_7_current4"
        runtime["native_codec"].update({"version": codec_manifest["version"],
                                        "files_sha256": {name: entry["sha256"] for name, entry in codec_files.items()}})
    try:
        output_dir.mkdir()
        result = output_dir / "runtime.json"
        with result.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(runtime, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    except OSError as exc:
        raise SetupError("无法在新配置目录写入 runtime.json，未覆盖任何现有文件。") from exc
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="仅生成独立的本机工具配置；不读取或修改剪映草稿。")
    parser.add_argument("--python", default=sys.executable, help="当前运行此脚本的 64 位 Python；省略使用当前解释器")
    parser.add_argument("--install-dir", required=True, help="本机剪映版本目录，须包含 videoeditor.dll")
    parser.add_argument("--codec-dir", help="可选：已校验的独立 11.6 原版读写组件目录；--install-dir 仍填真实剪映 11.7 目录")
    parser.add_argument("--ffmpeg", required=True, help="本机 FFmpeg 程序")
    parser.add_argument("--ffprobe", required=True, help="本机 FFprobe 程序")
    parser.add_argument("--output-dir", required=True, help="独立的新文件夹完整路径，必须尚不存在")
    args = parser.parse_args()
    try:
        result = create_configuration(Path(__file__).resolve().parent, Path(args.python),
                                      Path(args.install_dir), Path(args.ffmpeg), Path(args.ffprobe),
                                      Path(args.output_dir), Path(args.codec_dir) if args.codec_dir else None)
    except (SetupError, OSError) as exc:
        print(f"配置未完成：{exc}", file=sys.stderr)
        return 1
    print(f"已创建配置：{result}")
    print(f"后续执行请使用：{Path(args.python).resolve()}")
    print("剪映版本、草稿副本读写、剪映打开和听审均未验证。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
