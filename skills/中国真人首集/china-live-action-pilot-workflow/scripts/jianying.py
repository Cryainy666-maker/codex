"""Read-only bridge between a Jianying project and the first-episode review."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import runpy
import shutil
import sqlite3
import struct
import subprocess
import tempfile
from datetime import datetime, timezone
from fractions import Fraction
from pilot import ffprobe_path, file_ref, probe_video, video_stream

SCHEMA = "china-pilot/jianying-receipt/1"


def require(test, message):
    if not test:
        raise ValueError(message)


def read_json(path):
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise ValueError(f"无法读取 JSON {path}: {exc}") from exc
    require(isinstance(value, dict), f"需要 JSON 对象 {path}")
    return value


def fingerprint(path):
    return file_ref(path)


def checked(ref):
    require(isinstance(ref, dict) and isinstance(ref.get("path"), str), "证据文件引用无效")
    actual = fingerprint(ref["path"])
    require(actual == ref, f"证据文件已变化 {actual['path']}")
    return Path(actual["path"])


def new_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def ffprobe(file):
    try:
        result = subprocess.run([ffprobe_path(), "-v", "error", "-show_streams",
                                 "-of", "json", str(file)], capture_output=True, check=True, timeout=120)
        return json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise ValueError(f"ffprobe 未能读取媒体 {file}") from exc


def media_duration(path):
    streams = ffprobe(path).get("streams", [])
    audio = [s for s in streams if s.get("codec_type") == "audio" and s.get("channels", 0) > 0]
    require(audio, "导出文件缺少真实音频流")
    try:
        audio_duration = float(audio[0]["duration"])
    except (TypeError, KeyError, ValueError) as exc:
        raise ValueError("请使用带有可核视频流和音频流时长的剪映导出 MP4/MOV") from exc
    require(math.isfinite(audio_duration) and audio_duration > 0, "音频流时长无效")
    return video_stream(path)["duration_us"]


def screenshot(path):
    path = Path(path)
    with path.open("rb") as stream:
        head = stream.read(32)
    require(head.startswith(b"\x89PNG\r\n\x1a\n") and head[12:16] == b"IHDR", "原生界面证据使用 PNG 截图")
    width, height = struct.unpack(">II", head[16:24])
    require(width >= 160 and height >= 80 and path.stat().st_size > 128, "截图缺少可读的剪映界面")
    result = subprocess.run([ffprobe_path(), "-v", "error", "-select_streams", "v:0", "-count_frames",
                             "-show_entries", "stream=codec_name,nb_read_frames", "-of", "json", str(path)],
                            capture_output=True, timeout=45)
    stream = json.loads(result.stdout or b"{}").get("streams", [])
    require(result.returncode == 0 and not result.stderr and stream and stream[0].get("codec_name") == "png"
            and stream[0].get("nb_read_frames") == "1", "原生截图不能完整解码")
    return fingerprint(path)


def label(value, name):
    require(isinstance(value, str) and value.strip() and value.strip().lower()
            not in {"0", "-1", "none", "n/a", "unknown", "待验", "待填", "待确认", "待补"}, f"缺少{name}")
    return value.strip()


def us(value, field):
    require(type(value) is int and value >= 0, f"{field} 需要非负整数微秒")
    return value


def span(segment, field):
    timerange = segment.get(field)
    require(isinstance(timerange, dict), f"缺少 {field}")
    start = us(timerange.get("start"), "开始")
    duration = us(timerange.get("duration"), "时长")
    require(duration > 0, "片段长度必须大于零")
    return start, start + duration


def native_graph(body, draft_dir, song_id, mode="catalog", local=None):
    materials = body.get("materials", {})
    videos = {x["id"]: x for x in materials.get("videos", [])}
    audios = {x["id"]: x for x in materials.get("audios", [])}
    texts = {x["id"] for x in materials.get("texts", [])}
    paths, music, subtitles = [], [], []
    duration = us(body.get("duration"), "时间线时长")
    for track in body.get("tracks", []):
        if track.get("visible") is False or track.get("mute") is True:
            continue
        for part in track.get("segments", []):
            if part.get("visible") is False:
                continue
            material_id = part.get("material_id")
            if track.get("type") == "video" and material_id in videos:
                raw = videos[material_id].get("path")
                if raw and videos[material_id].get("type") != "photo":
                    path = Path(raw.replace("##_draftpath_placeholder_##", str(draft_dir)))
                    paths.append(str((draft_dir / path).resolve()))
            elif track.get("type") == "text" and material_id in texts:
                subtitles.append(list(span(part, "target_timerange")))
            elif track.get("type") == "audio" and material_id in audios:
                item = audios[material_id]
                if part.get("volume", 1) <= 0:
                    continue
                catalog = item.get("type") == "music" and item.get("is_local_music") is not True
                ids = [str(item[key]) for key in ("music_id", "resource_id")
                       if item.get(key) not in (None, "", 0, "0", "-1") and str(item[key]) != str(item.get("id"))]
                used_id = song_id
                if mode == "none":
                    require(not catalog, "时间线上仍有可听的站内配乐")
                    continue
                if mode == "local":
                    path = item.get("path")
                    if catalog or not path:
                        continue
                    target = draft_dir / Path(path.replace("##_draftpath_placeholder_##", str(draft_dir)))
                    if not target.is_file() or fingerprint(target)["sha256"] != local["sha256"]:
                        continue
                elif not catalog:
                    continue
                else:
                    require(ids, "音轨上的站内歌曲缺少可复查的原生标识")
                    used_id = song_id if song_id in ids else ids[0]
                start, end = span(part, "target_timerange")
                source, source_end = span(part, "source_timerange")
                music.append(dict(id=used_id, title=label(item.get("name"), "曲名"),
                                  start_us=start, end_us=end, source_start_us=source,
                                  source_end_us=source_end))
    return dict(duration_us=duration, source_files=sorted(set(paths)),
                music=music, subtitles=sorted(subtitles))


def validate_graph(graph, song_id, mode="catalog"):
    duration = us(graph.get("duration_us"), "时间线时长")
    require(duration and isinstance(graph.get("music"), list), "缺少实际音乐片段表")
    require(bool(graph["music"]) == (mode != "none"), "实际配乐片段与选用方式不符")
    if mode != "none":
        require(any(item.get("id") == song_id for item in graph["music"]), "指定的配乐未出现在时间线")
    require(isinstance(graph.get("source_files"), list) and graph["source_files"], "时间线没有可定位的视频素材")
    for path in graph["source_files"]:
        require(isinstance(path, str) and Path(path).is_absolute(), "实际原片须填写绝对路径")
    for item in graph["music"]:
        label(item.get("id"), "实际音乐标识")
        if mode == "local":
            require(item.get("id") == song_id, "本地配乐音源不一致")
        label(item.get("title"), "站内曲名")
        require(us(item.get("start_us"), "音乐入点") < us(item.get("end_us"), "音乐出点") <= duration
                and us(item.get("source_start_us"), "歌曲截取开始") < us(item.get("source_end_us"), "歌曲截取结束"),
                "歌曲截取或时间线落点越界")
    require(isinstance(graph.get("subtitles"), list), "需要记录实际字幕时间范围；无字幕填写空数组")
    for pair in graph["subtitles"]:
        require(isinstance(pair, list) and len(pair) == 2 and us(pair[0], "字幕入点") < us(pair[1], "字幕出点") <= duration,
                "字幕时间越界")


def locate(root):
    root = Path(root).resolve()
    timeline = root / "Timelines/project.json"
    if timeline.is_file():
        project = read_json(timeline)
        active = label(project.get("main_timeline_id"), "主时间线 ID")
        require(Path(active).name == active and active not in (".", ".."), "时间线 ID 无效")
        file = root / "Timelines" / active / "draft_content.json"
        return file, label(project.get("id"), "剪映工程 ID"), active
    file = root / "draft_content.json"
    body = read_json(file)
    return file, label(body.get("id"), "剪映草稿 ID"), body["id"]


def capture(root, out, phase, project_id, song_id, evidence, observation=None, mode="catalog", local_music=None):
    """Read the isolated project without writing into its folder."""
    out, root = Path(out).resolve(), Path(root).resolve()
    require(phase in ("saved", "reopened"), "无效的采样阶段")
    require(not out.is_relative_to(root), "采样文件须保存在剪映草稿外")
    label(project_id, "首集项目号")
    require(mode in ("catalog", "local", "none"), "配乐方式无效")
    local = fingerprint(local_music) if mode == "local" else None
    if local:
        require(any(s.get("codec_type") == "audio" for s in ffprobe(local_music).get("streams", [])),
                "本地配乐素材缺少音频流")
    if mode == "catalog":
        song_id = label(song_id, "剪映站内歌曲标识")
    else:
        require(not song_id, "本地配乐或主动留白无需填写站内歌曲标识")
        song_id = local["sha256"] if local else "no-bgm"
    native_file, native_id, timeline_id = locate(root)
    evidence_ref = screenshot(evidence)
    out.parent.mkdir(parents=True, exist_ok=True)
    blob = out.with_name(out.name + ".native")
    require(not out.exists() and not blob.exists(), "采样输出已存在，请使用新文件名")
    own_blob = False
    try:
        with native_file.open("rb") as src, blob.open("xb") as dest:
            own_blob = True
            shutil.copyfileobj(src, dest)
        with blob.open("rb") as stream:
            clear = stream.read(64).lstrip(b"\xef\xbb\xbf \t\n\r").startswith(b"{")
        observation_ref = None
        if clear:
            graph = native_graph(read_json(blob), root, song_id, mode, local)
        else:
            require(observation is not None, "本版原生活动时间线不可直接读，需剪映界面人工核对表及截图")
            observation_ref = fingerprint(observation)
            graph = observed_graph(observation_ref, mode, local)
        validate_graph(graph, song_id, mode)
        sources = [fingerprint(p) for p in graph["source_files"]]
        snap = dict(schema=SCHEMA + "/snapshot", phase=phase, project_id=project_id,
                    captured_at=datetime.now(timezone.utc).isoformat(), native_id=native_id,
                    timeline_id=timeline_id, draft_dir=str(root), song_id=song_id, mode=mode, local=local,
                    native=fingerprint(blob), ui=evidence_ref, observation=observation_ref,
                    source_refs=sources)
        if observation_ref:
            snap["observation_screens"] = [screenshot(p) for p in read_json(observation)["screens"]]
        new_json(out, snap)
    except Exception:
        if own_blob and not out.exists() and blob.exists():
            blob.unlink()
        raise


def observed_graph(ref, mode, local):
    observation = read_json(checked(ref))
    label(observation.get("observer"), "界面核验人")
    if mode == "catalog":
        label(observation.get("catalog_card"), "剪映曲库卡片和歌曲标识的位置")
    elif mode == "local":
        require(fingerprint(observation.get("local_path")) == local, "界面的本地音乐与指定音源不符")
    label(observation.get("timeline_check"), "歌曲落点、素材和字幕的界面核对记录")
    require(observation.get("source") == {"catalog": "jianying_catalog_ui", "local": "local_audio_ui",
                                         "none": "no_bgm_ui"}[mode], "需要与配乐方式一致的界面观察记录")
    require(isinstance(observation.get("screens"), list) and observation["screens"], "请附原生曲库/时间线截图文件")
    for screen in observation["screens"]:
        screenshot(screen)
    graph = observation.get("timeline")
    require(isinstance(graph, dict), "缺少界面实查时间线")
    return graph


def replay_snapshot(ref, phase, project_id):
    snap = read_json(checked(ref))
    require(snap.get("schema") == SCHEMA + "/snapshot" and snap.get("phase") == phase
            and snap.get("project_id") == project_id, "采样阶段或项目身份不符")
    native = checked(snap["native"])
    screenshot(checked(snap["ui"]))
    song_id = label(snap.get("song_id"), "站内歌曲标识")
    mode, local = snap["mode"], snap["local"]
    require(mode in ("catalog", "local", "none"), "配乐方式无效")
    if mode == "local":
        checked(local)
        require(song_id == local["sha256"], "本地音源身份不符")
    if snap["observation"]:
        graph = observed_graph(snap["observation"], mode, local)
        observations = read_json(checked(snap["observation"]))
        require(snap.get("observation_screens") == [screenshot(p) for p in observations["screens"]],
                "曲库/时间线观察截图已变化")
    else:
        graph = native_graph(read_json(native), Path(snap["draft_dir"]), song_id, mode, local)
    validate_graph(graph, song_id, mode)
    require(snap["source_refs"] == [fingerprint(p) for p in graph["source_files"]], "所用原片变化")
    return snap, graph


def verify_payload(receipt, export_path, project_id, input_paths):
    require(receipt.get("schema") == SCHEMA and receipt.get("project_id") == project_id, "剪映回执项目身份不符")
    export = checked(receipt["export"])
    require(export == Path(export_path).resolve(), "本次导出文件与回执不符")
    duration = media_duration(export)
    before, first = replay_snapshot(receipt["saved"], "saved", project_id)
    after, last = replay_snapshot(receipt["reopened"], "reopened", project_id)
    require(all(before[k] == after[k] for k in ("draft_dir", "native_id", "timeline_id", "song_id", "mode", "local"))
            and before["captured_at"] < after["captured_at"] and first == last,
            "原生保存与重开的草稿、所用原片、歌曲、字幕或时间段不一致")
    require(before["ui"]["sha256"] != after["ui"]["sha256"], "保存与重开请各截不同的原生界面状态")
    require(abs(duration - last["duration_us"]) <= 100_000, "导出视频时长和原生时间线不一致")
    review = read_json(checked(receipt["review"]))
    require(screenshot(checked(receipt["export_ui"])) == screenshot(review["export_screen"]),
            "原生导出窗口证据变化")
    require(review.get("export_sha256") == receipt["export"]["sha256"], "看听记录对应了其他导出文件")
    require(review.get("native_id") == after["native_id"] and review.get("song_id") == after["song_id"],
            "看听记录的原生工程或歌曲标识不一致")
    for key in ("reviewer", "editor_version", "reopen_observation", "picture", "sound", "subtitles", "music_scope"):
        label(review.get(key), key)
    require(review.get("exported_in_jianying") is True and review.get("viewed_full") is True and review.get("heard_full") is True
            and review.get("native_reopened") is True and review.get("approved") is True,
            "须实播全片、实际听全片与核重开后填写本轮结论")
    require(review.get("from_us") == 0 and us(review.get("to_us"), "看听范围") == duration,
            "看听记录须覆盖导出视频流首尾")
    input_refs = [fingerprint(p) for p in input_paths]
    require(all(Path(ref["path"]) != export for ref in input_refs), "原生导出须落到独立输出文件")
    inputs = {ref["sha256"] for ref in input_refs}
    require(inputs == {x["sha256"] for x in after["source_refs"]},
            "草稿与本项目登记的实际采用视频清单不完全相符")
    return dict(project_id=project_id, source_files=last["source_files"], export_path=str(export),
                duration_us=duration, music=last["music"], music_mode=after["mode"], subtitles=last["subtitles"],
                source_readback="ui_attestation" if after["observation"] else "native_json")


def verify_receipt(receipt_path, export_path, project_id, input_paths):
    try:
        return verify_payload(read_json(receipt_path), export_path, project_id, input_paths)
    except (OSError, KeyError, IndexError, AttributeError, TypeError, struct.error) as exc:
        raise ValueError(f"剪映回执证据不完整: {exc}") from exc


BATCH_SCHEMA = "china-pilot/jianying-batch-preflight/1"


def editor_version(exe):
    exe = Path(exe).resolve(strict=True)
    require(exe.name.casefold() == "jianyingpro.exe", "当前剪映路径须指向 JianyingPro.exe")
    skill = Path(__file__).resolve().parents[2] / "jy-sound-workflow"
    if not skill.is_dir():
        skill = Path.home() / ".codex/skills/jy-sound-workflow"
    reader = skill / "tools/draft_copy_check.py"
    require(reader.is_file(), "本机缺少剪映正式技能的版本读取工具")
    return label(runpy.run_path(str(reader))["version_of_exe"](exe), "当前剪映文件版本")


def preflight_tracks(document, voice_id, music_id):
    tracks = {track["id"]: track for track in document.get("tracks", [])}
    video = next((track for track in tracks.values() if track.get("type") == "video"), {})
    picture = video.get("segments", [])
    materials = document.get("materials", {})
    videos = {row["id"]: row for row in materials.get("videos", [])}
    require(picture and all(clip.get("volume") == 0
                            or videos.get(clip["material_id"], {}).get("has_sound_separated") is True
                            for clip in picture),
            "分离原声后，主视频须回读原生分离标记或静音")
    require(voice_id != music_id and all(tracks.get(track, {}).get("type") == "audio"
                                       for track in (voice_id, music_id)),
            "原声和 BGM 分别使用两条原生音频轨")
    require(all(tracks[key].get("mute") is not True and not (int(tracks[key].get("attribute", 0)) & 3)
                for key in (voice_id, music_id)), "两条音轨须可见且可用")
    audios = {row["id"]: row for row in materials.get("audios", [])}
    fades = {row["id"]: row for row in materials.get("audio_fades", [])}
    voice = tracks[voice_id]["segments"]
    music = sorted(tracks[music_id]["segments"], key=lambda clip: clip["target_timerange"].get("start", 0))
    require(voice and any(clip.get("volume", 1) > 0 for clip in voice), "原声轨须保留可听原声")
    require(len(music) >= 2 and all(clip["material_id"] in audios for clip in [*voice, *music]),
            "BGM 轨须有可回读局部调整的片段，两轨须引用原生音频素材")
    require({clip["material_id"] for clip in voice}.isdisjoint(clip["material_id"] for clip in music),
            "原声和 BGM 须引用各自的素材")
    def source(clip):
        item = audios[clip["material_id"]]
        return item.get("music_id") or item.get("path") or item["id"]

    require({source(clip) for clip in voice}.isdisjoint(source(clip) for clip in music),
            "原声与 BGM 须来自不同音源")
    same_music_different_level = any(
        source(left) == source(right) and left.get("volume", 1) != right.get("volume", 1)
        and left["target_timerange"].get("start", 0) + left["target_timerange"]["duration"]
        == right["target_timerange"].get("start", 0)
        for left, right in zip(music, music[1:]))
    require(same_music_different_level, "须读回同一 BGM 的邻段有不同音量及实际编辑范围")
    require(any(max(fade.get("fade_in_duration", 0), fade.get("fade_out_duration", 0)) > 0
                for clip in music for ref in clip.get("extra_material_refs", [])
                if (fade := fades.get(ref))), "须读回 BGM 片段关联的实际淡化")
    return {"timeline_id": label(document.get("id"), "原生时间线 ID"),
            "video_track": video["id"], "picture": picture, "voice": voice, "bgm": music,
            "video_sources": {key: (row.get("path"), row.get("has_sound_separated"))
                              for key, row in videos.items()},
            "audio_sources": {key: (row.get("path"), row.get("music_id"), row.get("type"))
                              for key, row in audios.items()},
            "fade_materials": fades}


def verify_batch_preflight(path, exe):
    receipt = read_json(path)
    version = editor_version(exe)
    require(receipt.get("schema") == BATCH_SCHEMA and receipt.get("editor_version") == version,
            f"开批前须提供当前剪映 {version} 的原生分轨与保存重开回执")
    label(receipt.get("draft_name"), "隔离测试草稿名")
    label(receipt.get("observer"), "保存重开核验人")
    label(receipt.get("reopen_observation"), "保存重开的实际界面观察")
    voice_id, music_id = receipt["voice_track_id"], receipt["bgm_track_id"]
    saved, reopened = receipt["saved"], receipt["reopened"]
    saved_ui = screenshot(checked(saved["ui"]))
    reopened_ui = screenshot(checked(reopened["ui"]))
    require(saved_ui["sha256"] != reopened_ui["sha256"]
            and saved["captured_at"] < reopened["captured_at"],
            "请附先保存、后重开的两份原生界面取样")
    saved_native, reopened_native = checked(saved["native"]), checked(reopened["native"])
    require(saved_native != reopened_native, "保存和重开须分别读取原生快照")
    first = preflight_tracks(read_json(saved_native), voice_id, music_id)
    last = preflight_tracks(read_json(reopened_native), voice_id, music_id)
    require(first == last, "重开后的轨道、素材、淡化或局部音量与保存时不一致")
    return {"editor_version": version, "timeline_id": last["timeline_id"], "receipt": fingerprint(path)}


def draft_backend():
    skill = Path(__file__).resolve().parents[2] / "jy-sound-workflow"
    if not skill.is_dir():
        skill = Path.home() / ".codex/skills/jy-sound-workflow"
    ops = skill / "integrations/jianying-local/jianying-operations/skills/jianying-draft-editor/scripts/draft_ops.py"
    require(ops.is_file(), "本机缺少已安装的剪映后台读取工具")
    return runpy.run_path(str(ops))


def matching_template(primary, body):
    """This layout stores a current template next to the native timeline. Leave .bak alone."""
    twin = primary.with_name("template-2.tmp")
    if not twin.exists():
        return None
    data = twin.read_bytes()
    clear = data.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"{")
    if data != primary.read_bytes():
        if clear:
            other = read_json(twin)
        else:
            backend = draft_backend()
            try:
                other, _ = backend["decode_bytes"](data, backend["setting"]())
            except backend["DraftError"] as exc:
                raise ValueError(f"当前镜像无法回读：{exc}") from exc
        require(other == body, f"当前镜像有分歧：{twin}")
    return ("json" if clear else "native"), hashlib.sha256(data).hexdigest()


def prepare_draft(args):
    root, output = Path(args.draft).resolve(), Path(args.out).resolve()
    require(not output.exists() and not output.is_relative_to(root), "准备目录须在草稿外且为新路径")
    output.parent.mkdir(parents=True, exist_ok=True)
    backend = draft_backend()
    with tempfile.TemporaryDirectory(dir=output.parent) as stage:
        prepared = Path(stage) / "prepared"
        config = backend["setting"]()
        try:
            state = backend["read_project"](root, config, args.timeline_id, args.fps)
            original = state["doc"]
            source = root
            # Empty native 11.9 timelines omit zero duration and the empty tracks array.
            # Normalize a temporary planning copy only. The transaction backs up the original bytes.
            if "duration" not in original or "tracks" not in original:
                require(original.get("duration", 0) == 0 and original.get("tracks", []) == []
                        and original.get("materials") == {}, "当前空草稿布局无法确认")
                source = Path(stage) / "empty"
                source.mkdir()
                new_json(source / "draft_content.json", dict(original, duration=0, tracks=[]))
            request = argparse.Namespace(project=str(source), out=str(prepared), timeline_id=state["timeline_id"],
                                         fps=args.fps, plan=args.plan)
            manifest = backend["prepare_video"](request, config)
        except backend["DraftError"] as exc:
            raise ValueError(str(exc)) from exc
        if source != root:
            for key in ("project", "targets", "watches", "main_timeline_id"):
                manifest[key] = state[key]
            manifest["locked_at_prepare"] = state["locked"]
        for target in list(manifest["targets"]):
            primary = root / target["relative"]
            require(fingerprint(primary)["sha256"] == target["sha256"], "草稿在准备过程中更新")
            mirror = matching_template(primary, original)
            if mirror:
                twin = primary.with_name("template-2.tmp")
                relative = str(twin.relative_to(root))
                kind, digest = mirror
                manifest["targets"].append(dict(relative=relative, encoding=kind, sha256=digest))
                manifest["watches"][relative] = digest
        backend["save"](prepared / "manifest.json", manifest)
        prepared.rename(output)
    return dict(prepared=str(output), targets=[t["relative"] for t in manifest["targets"]])


def frame_duration_us(rate):
    try:
        fps = Fraction(str(rate))
    except (ValueError, ZeroDivisionError):
        return 0
    return math.ceil(1_000_000 / fps) if fps > 0 else 0


def draft_receipt(root, project_id, input_paths, track_id=None):
    """Read the saved timeline directly. No UI, native export or playback is implied."""
    root = Path(root).resolve(strict=True)
    mapping = root / "Timelines/project.json"
    file = root / "draft_content.json"
    timeline_id = None
    if mapping.is_file():
        file, _, timeline_id = locate(root)
    native = fingerprint(file)
    with file.open("rb") as stream:
        clear = stream.read(64).lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"{")
    if clear:
        body = read_json(file)
    else:
        # Reuse the installed editor's configured, validated local runtime.
        backend = draft_backend()
        try:
            state = backend["read_project"](root, backend["setting"](), timeline_id)
        except backend["DraftError"] as exc:
            raise ValueError(f"当前后台无法读取该原生草稿：{exc}") from exc
        body = state["doc"]
        timeline_id = state["timeline_id"]
    timeline_id = timeline_id or label(body.get("id"), "原生时间线 ID")
    require(body.get("id") == timeline_id, "目标时间线 ID 与保存数据不同")
    mirror_paths = [file]
    if not clear:
        mirror_paths = [root / item["relative"] for item in state["targets"]]
    elif file != root / "draft_content.json" and (root / "draft_content.json").is_file():
        primary = root / "draft_content.json"
        active_body = read_json(primary)
        if active_body.get("id") == timeline_id:
            require(active_body == body, "活动草稿和主时间线内容不同")
            mirror_paths.append(primary)
    mirrors = []
    for primary in mirror_paths:
        mirrors.append(fingerprint(primary))
        mirror = matching_template(primary, body)
        if mirror:
            mirrors.append(dict(path=str(primary.with_name("template-2.tmp")), sha256=mirror[1]))
    tracks = [t for t in body.get("tracks", []) if t.get("type") == "video"
              and (track_id is None or t.get("id") == track_id)]
    require(tracks and (track_id is None or len(tracks) == 1), "目标视频轨不存在或不唯一")
    track = tracks[0]
    require(track.get("visible") is not False and track.get("mute") is not True
            and not (int(track.get("attribute", 0)) & 3), "目标视频轨已隐藏或静音")
    segments = sorted(track.get("segments", []), key=lambda s: s["target_timerange"].get("start", 0))
    require(segments and input_paths, "目标视频轨或有序清单没有片段")
    expected = [Path(p).resolve(strict=True) for p in input_paths]
    materials = {m["id"]: m for m in body["materials"]["videos"]}
    timeline_frame = frame_duration_us(body.get("fps"))
    media = {}
    source_frames = {}
    last_end, cuts, source_order, source_end = 0, [], [], 0
    for part in segments:
        material = materials[part["material_id"]]
        raw = re.sub(r"##_draftpath_placeholder(?:_[^#]*)?_##", lambda _: str(root), material["path"])
        path = (root / raw).resolve(strict=True)
        source = part["source_timerange"]
        source_start = us(source.get("start", 0), "源入点")
        source_duration = us(source.get("duration"), "源时长")
        require(source_duration > 0, "原生素材片段为空")
        if source_order and source_order[-1] == path:
            require(source_start + 1 >= source_end, "同一素材的相邻剪口重复或源顺序异常：" + str(path))
        else:
            source_order.append(path)
        source_end = source_start + source_duration
        if path not in media:
            media[path] = fingerprint(path), video_stream(path)["duration_us"]
        source_ref, available_us = media[path]
        require(source_start < available_us, "剪口源入点超过视频有效画面：" + str(path))
        if source_end > available_us:
            # Jianying may round an EOF cut up to the timeline frame grid.
            if not timeline_frame and path not in source_frames:
                rates = probe_video(path, "-show_entries", "stream=r_frame_rate").get("streams", [])
                source_frames[path] = frame_duration_us(rates[0].get("r_frame_rate")) if rates else 0
            require(source_end - available_us <= (timeline_frame or source_frames[path]),
                    "剪口源出点超过视频末帧：" + str(path))
        target = part["target_timerange"]
        start = us(target.get("start", 0), "片段入点")
        length = us(target.get("duration"), "片段时长")
        require(start == last_end and length > 0, "主轨须从零点连续，存在空隙、重叠或空片段")
        require(part.get("visible") is not False and part.get("volume", 1) > 0, "片段被隐藏或原声被静音")
        last_end = start + length
        cuts.append(dict(source=source_ref, start_us=start, end_us=last_end,
                         source_range=source, volume=part.get("volume", 1)))
    require(source_order == expected, "目标视频轨使用的素材或顺序与采用清单不符")
    duration = us(body.get("duration"), "原生时间线时长")
    require(last_end <= duration, "视频轨超过所报原生时间线时长")
    require(fingerprint(file) == native and all(fingerprint(ref["path"]) == ref for ref in mirrors),
            "读取过程中工程已改变，请从新保存状态复核")
    if mapping.is_file():
        require(locate(root)[0] == file, "读取过程中主时间线已切换")
    return dict(schema="china-pilot/jianying-draft/1", project_id=label(project_id, "首集项目号"),
                draft=str(root), timeline_id=timeline_id, track_id=label(track.get("id"), "视频轨 ID"),
                native=native, mirrors=mirrors, segments=cuts, duration_us=duration, video_end_us=last_end)


def verify_draft_receipt(receipt, project_id, inputs):
    saved = read_json(receipt)
    result = draft_receipt(saved["draft"], project_id, inputs, saved["track_id"])
    require(result == saved, "草稿、轨道、原文件或回执已经变化，请重新核对")
    return result


def music_options(databases, query):
    """Read known resource indexes; cached titles do not establish live availability."""
    candidates, counts = {}, []
    for db_file in databases:
        path = Path(db_file).resolve(strict=True)
        db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)
        try:
            db.execute("PRAGMA query_only=ON")
            counts.append(dict(database=str(path), songs=db.execute("SELECT count(*) FROM music").fetchone()[0]))
            rows = db.execute("""SELECT id, title, author, duration, length(coalesce(preview_url,'')) > 0
                FROM music WHERE coalesce(trim(title),'') <> '' AND id IS NOT NULL
                AND (instr(lower(title),lower(?)) > 0 OR instr(lower(coalesce(author,'')),lower(?)) > 0)
                ORDER BY title,id LIMIT 30""", (query, query))
            for song_id, title, author, duration, preview in rows:
                candidates.setdefault(str(song_id), dict(id=str(song_id), title=title, author=author,
                    indexed_duration=duration, indexed_preview=bool(preview)))
        finally:
            db.close()
    return dict(source="local_music_index", live_catalog_verified=False, indexes=counts,
                candidates=sorted(candidates.values(), key=lambda x: (x["title"], x["id"]))[:30])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("capture")
    for flag in ("draft", "out", "phase", "project-id", "evidence"):
        p.add_argument("--" + flag, required=True)
    p.add_argument("--observation")
    p.add_argument("--song-id")
    p.add_argument("--local-music")
    p.add_argument("--music-mode", choices=("catalog", "local", "none"), default="catalog")
    for mode in ("build", "verify"):
        p = sub.add_parser(mode)
        for flag in ("receipt", "export", "project-id"):
            p.add_argument("--" + flag, required=True)
        p.add_argument("--input", action="append", required=True)
        if mode == "build":
            for flag in ("saved", "reopened", "review"):
                p.add_argument("--" + flag, required=True)
    p = sub.add_parser("probe-export")
    p.add_argument("--export", required=True)
    p = sub.add_parser("verify-draft", help="后台回读有序视频轨并保存可重验的草稿回执")
    for flag in ("draft", "project-id", "out"):
        p.add_argument("--" + flag, required=True)
    p.add_argument("--input", action="append", required=True)
    p.add_argument("--track-id", help="选择确定的视频轨；默认主视频轨")
    p = sub.add_parser("prepare-draft", help="复用后台剪辑操作准备候选，并在同一事务纳入对应当前镜像")
    for flag in ("draft", "plan", "out"):
        p.add_argument("--" + flag, required=True)
    p.add_argument("--timeline-id")
    p.add_argument("--fps")
    p = sub.add_parser("music-options", help="只读本机资源索引，返回最多三十个有名的缓存候选")
    p.add_argument("--database", action="append", required=True)
    p.add_argument("--query", default="")
    a = parser.parse_args()
    if a.command == "prepare-draft":
        print(json.dumps(prepare_draft(a), ensure_ascii=False, indent=2))
        return
    if a.command == "verify-draft":
        require(not Path(a.out).resolve().is_relative_to(Path(a.draft).resolve()), "回执请存放在草稿目录之外")
        new_json(a.out, draft_receipt(a.draft, a.project_id, a.input, a.track_id))
        print(json.dumps(verify_draft_receipt(a.out, a.project_id, a.input), ensure_ascii=False, indent=2))
        return
    if a.command == "music-options":
        print(json.dumps(music_options(a.database, a.query), ensure_ascii=False, indent=2))
        return
    if a.command == "capture":
        capture(a.draft, a.out, a.phase, a.project_id, a.song_id, a.evidence, a.observation, a.music_mode, a.local_music)
        return
    if a.command == "probe-export":
        print(json.dumps(dict(**fingerprint(a.export), duration_us=media_duration(a.export)), ensure_ascii=False))
        return
    if a.command == "build":
        receipt = dict(schema=SCHEMA, project_id=a.project_id, export=fingerprint(a.export),
                       saved=fingerprint(a.saved), reopened=fingerprint(a.reopened), review=fingerprint(a.review),
                       export_ui=screenshot(read_json(a.review)["export_screen"]))
        verify_payload(receipt, a.export, a.project_id, a.input)
        new_json(a.receipt, receipt)
    print(json.dumps(verify_receipt(a.receipt, a.export, a.project_id, a.input), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, AttributeError, struct.error, sqlite3.Error) as exc:
        raise SystemExit(str(exc))
