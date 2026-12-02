"""中国真人首集项目记录。只核产物和审阅记录，不启动平台或生成任务。"""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
import uuid
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from live_action_text import SEGMENT_MAX_SECONDS, check_segment_duration, segment_duration_error
from source_attachments import submission_files
import asset_scope


LEGACY_SCHEMA = "china-live-action-pilot/1"
SCHEMA = "china-live-action-pilot/2"
STATE = "真人首集项目状态.json"
LEGACY_BACKUP = "真人首集项目状态.v1.json"
SKILL = Path(__file__).resolve().parent.parent
GOALS = ("text", "sample", "draft", "final")
DEFAULT_SECONDS = 60
DEFAULT_RANGE_SECONDS = (60, 90)
DEFAULT_SOURCE_RESOLUTION = "480P"
MISSING_PLAYBACK = re.compile(
    r"(?:未|没(?:有)?|无法)(?:能|实际|完整|全片)?"
    r"(?:看听|观看|看完|看过|看全|看画面|看视频|看片|实看|实播|播放|听完|听过|听全|听原声|听声音|听音频|实听"
    r"|[看听](?=$|[\s、，,。；;]))"
    r"|(?:待|缺)(?:实际|完整|全片)?(?:看听|实播|实听)"
    r"|(?:仅|只)(?:用|做了?|进行了?|有|读出|读取|读了?|核了?|看了?)?\s*"
    r"(?:ffprobe|技术检查|技术探测|探测|抽帧|截图|转写|ASR|媒体元数据|音轨元数据|元数据|后台回读|时间线)",
    re.IGNORECASE,
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def file_ref(value):
    path = Path(value).resolve(strict=True)
    require(path.is_file() and path.stat().st_size > 0, f"需要可读的非空文件：{path}")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return {"path": str(path), "sha256": digest.hexdigest()}


def refs(paths):
    return [file_ref(p) for p in dict.fromkeys(str(Path(p).resolve()) for p in paths)]


def resolution(value):
    normalized = value.strip().upper()
    require(re.fullmatch(r"[1-9][0-9]{2,3}P", normalized), "原片画质请用平台实际支持的规格，如 480P。")
    return normalized


def hd_receipt(ref, segment, media):
    data = read_evidence(ref)
    require(isinstance(data, dict) and data.get("segment") == segment and data.get("status") == "completed",
            f"{segment} 段须有对应段号的已完成平台高清回执。")
    origin, result = data.get("selected_source"), data.get("hd_result")
    require(all(isinstance(v, str) and v.strip() for v in (origin, result)) and origin.strip() != result.strip(),
            "请核采用原结果与对应的高清结果身份。")
    require(data.get("sha256") == media["sha256"], "该平台高清回执与本次下载文件不符。")
    return {"segment": segment, "selected_source": origin, "hd_result": result, "sha256": media["sha256"]}


def ffprobe_path():
    override = os.environ.get("FFPROBE")
    if override:
        require(Path(override).is_file(), "FFPROBE 须指向可用的 ffprobe 可执行文件。")
        return override
    probe = shutil.which("ffprobe")
    if probe:
        return probe
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    for candidate in (Path("D:/ai/chatgpt/短剧/05_短剧自动化/ffmpeg/ffprobe.exe"),
                      home / "skills/jy-sound-workflow/runtime/ffmpeg/bin/ffprobe.exe"):
        if candidate.is_file():
            return str(candidate)
    raise ValueError("未找到 ffprobe。可将环境变量 FFPROBE 设为本机可执行文件的完整路径。")


def probe_video(path, *args):
    run = subprocess.run(
        [ffprobe_path(), "-v", "error", "-select_streams", "v:0", *args,
         "-of", "json", str(path)], capture_output=True, timeout=120,
        encoding="utf-8", errors="replace",
    )
    require(run.returncode == 0, f"不能读取视频流：{path}")
    return json.loads(run.stdout)


def video_stream(path):
    fields = "stream=width,height,duration_ts,time_base,duration:stream_disposition=attached_pic"
    streams = probe_video(path, "-show_entries", fields).get("streams", [])
    require(streams, f"实片缺少视频流：{path}")
    stream = streams[0]
    width, height = stream.get("width", 0), stream.get("height", 0)
    require(width > 0 and height > 0 and not stream.get("disposition", {}).get("attached_pic"),
            f"需要有实际画面的首视频流：{path}")
    if stream.get("duration_ts") not in (None, "N/A") and stream.get("time_base"):
        duration = int(stream["duration_ts"]) * Fraction(stream["time_base"])
    elif stream.get("duration") not in (None, "N/A"):
        duration = Fraction(stream["duration"])
    else:
        packets = probe_video(path, "-show_packets", "-show_entries",
                              "packet=pts_time,duration_time").get("packets", [])
        timed = sorted((Fraction(p["pts_time"]), Fraction(p.get("duration_time") or "0"))
                       for p in packets if p.get("pts_time") not in (None, "N/A")
                       and p.get("duration_time") != "N/A")
        require(timed and timed[-1][1] > 0, f"缺少可确认最后一帧结束的首视频流时码：{path}")
        duration = max(t + length for t, length in timed) - timed[0][0]
    require(duration > 0, f"首视频流时长无效：{path}")
    return {"width": width, "height": height, "duration_us": round(duration * 1_000_000)}


@contextmanager
def project_lock(root):
    # OS-level lock is released even if the process is killed. Keep the lock inode stable.
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".china-pilot.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            if lock.seek(0, os.SEEK_END) == 0:
                lock.write(b"0")
                lock.flush()
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise ValueError("另一个写入正在进行，请按当前版本重试。") from exc
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def project_binding(root, workspace):
    workspace = workspace.resolve(strict=True)
    root = root.resolve(strict=True)
    require(root.is_relative_to(workspace), "--workspace-root 必须包含 --project 状态目录。")
    return {"root": str(workspace), "state_at": root.relative_to(workspace).as_posix()}


def portable_path(value):
    # A previous Windows workspace can be bound on POSIX, and vice versa.
    windows = PureWindowsPath(value)
    return windows if windows.is_absolute() else PurePosixPath(value)


def local_parts(value):
    require(isinstance(value, str) and value and not PureWindowsPath(value).drive
            and not PureWindowsPath(value).root and "\\" not in value,
            "项目相对引用须为相对路径。")
    parts = PurePosixPath(value).parts
    require(".." not in parts, "项目相对引用不能离开工作目录。")
    return parts


def map_refs(node, transform):
    """Transform typed file references only. Notes, hashes and historic records are evidence."""
    if isinstance(node, list):
        return [map_refs(v, transform) for v in node]
    if isinstance(node, dict):
        mapped = {k: map_refs(v, transform) for k, v in node.items()}
        if "sha256" in mapped and ("path" in mapped or "project_path" in mapped):
            transform(mapped)
        return mapped
    return node


def relative_items(items, previous):
    def encode(ref):
        path = portable_path(ref["path"])
        if path.is_relative_to(previous):
            ref["project_path"] = path.relative_to(previous).as_posix()
            del ref["path"]
    return map_refs(items, encode)


def save(root, state):
    workspace = portable_path(state["workspace"]["root"])
    stored = {**state, "items": relative_items(state["items"], workspace)}
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=root,
                                     prefix=".pilot-", delete=False) as out:
        tmp = Path(out.name)
        try:
            json.dump(stored, out, ensure_ascii=False, indent=2, allow_nan=False)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            out.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, root / STATE)
    finally:
        tmp.unlink(missing_ok=True)


def backup_legacy(root, original):
    backup = root / LEGACY_BACKUP
    # Publish a complete independent copy, without replacing an earlier backup.
    with tempfile.TemporaryDirectory(dir=root, prefix=".pilot-backup-") as directory:
        pending = Path(directory) / "v1"
        with pending.open("xb") as stream:
            stream.write(original)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            if os.name == "nt":
                pending.rename(backup)  # On Windows rename never overwrites.
            else:
                os.link(pending, backup)
        except FileExistsError:
            require(not backup.is_symlink() and backup.is_file() and backup.read_bytes() == original,
                    f"同名旧版备份与当前原件不符，请先另存核对：{backup}")


def read(root):
    return resolve_state(root, (root / STATE).read_bytes())


def resolve_state(root, original, *, legacy_from=None, workspace=None):
    root = root.resolve()
    state = json.loads(original.decode("utf-8-sig"))
    if legacy_from is not None:
        require(state.get("schema") == LEGACY_SCHEMA, "bind-root 只用于尚无目录绑定的第一版状态。")
        previous = portable_path(legacy_from)
        require(previous.is_absolute() and ".." not in previous.parts, "--from 须为原工作根的完整绝对路径。")
        state["workspace"] = project_binding(root, workspace or root)
        state["workspace"]["root"] = str(previous)
        state["items"] = relative_items(state["items"], previous)
        state["schema"] = SCHEMA
    require(state.get("schema") != LEGACY_SCHEMA,
            "旧状态未登记原工作根。请先用 bind-root --project 当前状态目录 --from 原工作根；"
            "状态放在工作根的子目录时另给 --workspace-root 当前工作根。")
    require(state.get("schema") == SCHEMA, "当前文件不是受支持的独立首集项目状态。")
    binding = state["workspace"]
    subdir = local_parts(binding["state_at"])
    require(len(subdir) < len(root.parts), "状态目录在当前工作根下的层级不符。")
    here = root.parents[len(subdir) - 1] if subdir else root
    require(here.joinpath(*subdir) == root, "请保留状态目录在工作根下的相对位置。")

    def expand(ref):
        if "project_path" in ref:
            require("path" not in ref, "文件不能同时指定绝对和项目相对路径。")
            path = here.joinpath(*local_parts(ref.pop("project_path")))
            require(path.resolve().is_relative_to(here), f"项目引用通过链接离开工作目录：{path}")
            ref["path"] = str(path)
    state["items"] = map_refs(state["items"], expand)
    if portable_path(binding["root"]) != portable_path(str(here)):
        # A signed native or review receipt may itself contain absolute paths. Never
        # rewrite it (or its digest) to transfer an approval to the copied materials.
        for record in state["items"].values():
            path_bound = {"scope", "silence", "frozen_script"} & record.get("audit_inputs", {}).keys()
            if (path_bound or record.get("receipt") or record.get("native_draft_receipt")
                    or any(vote.get("evidence") for vote in record["reviews"].values())):
                record["rebind_receipts"] = True
        state["history"].append({"previous_workspace": binding["root"], "workspace": str(here)})
        binding["root"] = str(here)
    return state


def graph(state, revision=None):
    """Ordered upstream dependencies. Sample needs its own shots, not other episodes."""
    plan = {"source": []}
    footage = state["entry"] == "footage"
    source = "source"
    segments = state["segments"]
    goal = state["goal"]
    if not footage:
        if state["entry"] == "novel":
            plan["script"] = [source]
            source = "script"
        plan["direction"] = [source]
        plan["assets"] = [source]
        for segment in segments:
            key = "shots:" + segment
            record = state["items"].get(key)
            plan[key] = ["direction", "assets"] if (
                revision == key or not record or record.get("review_contract")
                or state["items"].get("assets", {}).get("recheck_unbound_shots")
            ) else ["direction"]
        plan["text"] = ["assets", *["shots:" + s for s in segments]]
    if goal in ("sample", "draft", "final") and (not footage or goal == "sample"):
        needed = [state["pilot_segment"]] if goal == "sample" else segments
        for segment in needed:
            plan["sample:" + segment] = ["source"] if footage else ["shots:" + segment, "assets"]
    if goal in ("draft", "final"):
        plan["roughcut"] = ["source"] if footage else ["text", *["sample:" + s for s in segments]]
    if goal == "final":
        plan["final"] = ["roughcut"]
    return plan


def source_files(state):
    if state["entry"] == "footage":
        return [r["path"] for r in state["items"]["source"]["files"]]
    return [state["items"]["sample:" + s]["files"][0]["path"] for s in state["segments"]]


def verify_final(state, record):
    from jianying import verify_receipt
    return verify_receipt(Path(record["receipt"]["path"]), Path(record["files"][0]["path"]),
                          state["project_id"], [Path(p) for p in source_files(state)])


def verify_native_draft(state, record):
    from jianying import verify_draft_receipt
    return verify_draft_receipt(Path(record["files"][0]["path"]), state["project_id"],
                                [Path(p) for p in source_files(state)])


def config(name):
    return json.loads((SKILL / "references" / name).read_text(encoding="utf-8-sig"))


def roles_for(item, roles=None):
    if item == "source":
        return []
    if roles is None:
        roles = config("reviewers.json")["roles"]
    stage, sep, _ = item.partition(":")
    label = stage + ":<segment>" if sep else stage
    assigned = [role for role, job in roles.items() if label in job["items"]]
    require(assigned, f"阶段 {label} 缺少审阅岗位。")
    if stage == "text":
        require({"story", "continuity"} <= set(assigned), "整集文字须配置故事与连续性两个独立岗位。")
    return assigned


def seconds(value):
    value = float(value)
    require(math.isfinite(value) and value > 0, "时长需要正的有限秒数。")
    return value


def requested_duration(args):
    if args.max_seconds is not None:
        return {"target_max_seconds": seconds(args.max_seconds), "target_basis": "project_maximum"}
    if args.range_seconds is not None:
        low, high = map(seconds, args.range_seconds)
        require(low < high, "时长区间的下限须小于上限。")
        return {"target_seconds": low, "target_range_seconds": [low, high], "target_basis": "project_range"}
    if args.target_seconds is not None:
        return {"target_seconds": seconds(args.target_seconds), "target_basis": "project_override"}
    return None


def check_duration(scope, actual, label):
    ceiling = scope.get("target_max_seconds")
    if ceiling is not None:
        require(actual <= ceiling, f"{label}{actual:g}秒，超过本项目上限{ceiling:g}秒。")
    bounds = scope.get("target_range_seconds")
    if bounds:
        low, high = bounds
        require(low <= actual <= high, f"{label}{actual:g}秒，超出本集{low:g}–{high:g}秒范围。")


def time_scope(state, item):
    timing = state.get("timing")
    if item == "source" or not timing:
        return None
    scope = {key: timing[key] for key in ("target_seconds", "target_range_seconds", "target_max_seconds")
             if key in timing}
    plan = timing["segment_plan_seconds"]
    if ":" in item:
        scope["planned_seconds"] = plan.get(item.partition(":")[2])
    elif item in ("text", "roughcut", "final"):
        scope["segment_plan_seconds"] = plan.copy()
    return scope


def timing_report(state, rows):
    data = state.get("timing", {})
    plan = data.get("segment_plan_seconds", {})
    complete = all(name in plan for name in state["segments"])
    def measured(key):
        row = rows.get(key, {})
        if row.get("state") in ("approved", "awaiting_review", "revision_requested") and row.get("video_streams"):
            return row["video_streams"][0]["duration_us"] / 1_000_000
        return None

    roughcut = measured("roughcut")
    rough_basis = "video_stream" if roughcut is not None else None
    draft = rows.get("roughcut", {})
    if draft.get("state") in ("approved", "awaiting_review", "revision_requested") and draft.get("draft_video_end_us"):
        roughcut = draft["draft_video_end_us"] / 1_000_000
        rough_basis = "draft_video_timeline"
    return {"target_seconds": data.get("target_seconds", None if "target_max_seconds" in data else DEFAULT_SECONDS),
            "target_basis": data.get("target_basis", "legacy_unrecorded_current_default"),
            "target_range_seconds": data.get("target_range_seconds"),
            **({"target_max_seconds": data["target_max_seconds"]} if "target_max_seconds" in data else {}),
            "segment_plan_seconds": plan,
            "planned_total_seconds": round(sum(plan.values()), 6) if complete else None,
            "segment_actual_seconds": {s: actual for s in state["segments"]
                                       if (actual := measured("sample:" + s)) is not None},
            "roughcut_actual_seconds": roughcut, "roughcut_duration_basis": rough_basis,
            "export_actual_seconds": measured("final")}


def timing_change(state, args):
    requested = requested_duration(args)
    require(requested or args.plan, "请给 --range-seconds、--max-seconds、--target-seconds 或 --plan。")
    old = state.get("timing", {})
    old_limits = {key: value for key, value in old.items() if key != "segment_plan_seconds"}
    limits = requested or old_limits or {"target_seconds": DEFAULT_SECONDS, "target_basis": "workflow_default"}
    limit_fields = ("target_seconds", "target_range_seconds", "target_max_seconds")
    same_limits = all(limits.get(key) == old_limits.get(key) for key in limit_fields)
    plan = old.get("segment_plan_seconds", {}).copy() if same_limits else {}
    seen = set()
    for field in args.plan or []:
        name, sep, value = field.partition("=")
        require(sep and name in state["segments"] and name not in seen, "每个估时参数使用一个有效且唯一的 段号=秒数。")
        seen.add(name)
        if state["entry"] != "footage":
            check_segment_duration(name, value)
        plan[name] = seconds(value)
    require(math.isfinite(sum(plan.values())), "分段估时合计无效。")
    return {**limits, "segment_plan_seconds": plan}


def update_timing(state, args):
    old = state.get("timing", {})
    new = timing_change(state, args)
    if old != new:
        history = {"changed": now(), "old_timing": old or None}
        prior_plan = old.get("segment_plan_seconds", {})
        replacing = any(new["segment_plan_seconds"].get(name) != value for name, value in prior_plan.items())
        changed_limits = old and any(new.get(key) != old.get(key) for key in
                                     ("target_seconds", "target_range_seconds", "target_max_seconds"))
        if replacing or (changed_limits and set(state["items"]) - {"source"}):
            from repair_approval import record_repair
            target = json.dumps(new, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            history["repair_approval"] = record_repair(state, args, item="project", action="timing", target=target)
        state["history"].append(history)
        state["timing"] = new


def changed_dependencies(state, deps, record, result):
    changed = []
    for dep in deps:
        same_stamp = record["upstream"].get(dep) == result[dep].get("stamp")
        stored_reviews = record.get("upstream_reviews", {})
        same_review = dep not in stored_reviews or (dep in state["items"]
                      and stored_reviews[dep] == review_digest(state["items"][dep]))
        current = same_stamp and same_review
        if (dep == "assets" and record.get("image_use") and dep in record["upstream"]
                and dep in stored_reviews and record.get("review_contract", 0) >= 3):
            inventory = asset_scope.inventory_for(state["items"].get(dep))
            current = asset_scope.scope_current(record["image_use"], inventory) and (not same_stamp or same_review)
        if not current:
            changed.append(dep)
    changed.extend(dep for dep in record["upstream"] if dep not in deps)
    return changed


def inspect(state):
    plan = graph(state)
    roles = config("reviewers.json")["roles"]
    result = {}
    checked = {}

    def current(ref):
        path = ref["path"]
        if not Path(path).is_absolute():
            return False
        if path not in checked:
            try:
                checked[path] = file_ref(path)["sha256"]
            except (ValueError, OSError):
                checked[path] = None
        return checked[path] == ref["sha256"]

    for key, deps in plan.items():
        record = state["items"].get(key)
        blocked = [d for d in deps if result[d]["state"] != "approved"]
        details = {"state": "pending", "blocked_by": blocked, "review_roles": roles_for(key, roles)}
        result[key] = details
        if record is None:
            continue
        details.update(stamp=record["stamp"], file=record["files"][0]["path"])
        if key.startswith("shots:") or key == "text":
            details["prompt_skill_review"] = record.get("prompt_skill") or "historical_receipt"
        media = [{"path": r["path"], **r["video"]} for r in record["files"] if "video" in r]
        if media:
            details["video_streams"] = media
        if record.get("draft_video_end_us"):
            details["draft_video_end_us"] = record["draft_video_end_us"]
        for field in ("adaptation_scope", "scene_audit", "sound_audit", "screenplay", "platform_hd", "pilot_original"):
            if field in record:
                details[field] = record[field]
        invalid = [r["path"] for r in record["files"] if not current(r)]
        invalid.extend(ref["path"] for ref in record.get("audit_inputs", {}).values() if not current(ref))
        if record.get("receipt") and not current(record["receipt"]):
            invalid.append(record["receipt"]["path"])
        mismatches = changed_dependencies(state, deps, record, result)
        if record.get("rebind_receipts"):
            mismatches.append("工作根已变化，请核对回执内的来源路径并按本版 stamp 重新提交")
        if record.get("time_scope") != time_scope(state, key):
            mismatches.append("timing")
        if invalid or mismatches:
            details.update(state="stale", changed_files=invalid, changed_inputs=mismatches)
            continue
        if key.startswith("shots:"):
            duration = ((record.get("sound_audit") or {}).get("duration_seconds")
                        or (record.get("time_scope") or {}).get("planned_seconds"))
            if duration is not None and duration > SEGMENT_MAX_SECONDS:
                details.update(state="revision_requested",
                               needs=[segment_duration_error(key.partition(":")[2], duration)])
                continue
        if (key.startswith("sample:") and state.get("require_hd_for_delivery") and state["entry"] != "footage"
                and state["goal"] in ("draft", "final") and not record.get("platform_hd")
                and not (record.get("pilot_original") and key == "sample:" + state["pilot_segment"])):
            details.update(state="revision_requested", needs=["补同段已完成的高清文件与回执"])
            continue
        if blocked:
            details.update(state="waiting_upstream")
            continue
        if key == "final" or record.get("native_draft_receipt"):
            try:
                if key == "final":
                    details["jianying"] = verify_final(state, record)
                else:
                    details["jianying"] = verify_native_draft(state, record)
                    details["draft_video_end_us"] = details["jianying"]["video_end_us"]
            except (ValueError, OSError, KeyError, ImportError, subprocess.SubprocessError) as exc:
                details.update(state="stale", receipt_error=str(exc))
                continue
        reviews = record.get("reviews", {})
        if any(vote.get("pacing") for vote in reviews.values()):
            details["pacing_reviews"] = {role: vote["pacing"]["judgment"] for role, vote in reviews.items()
                                        if vote.get("pacing")}
        missing = []
        for role in details["review_roles"]:
            vote = reviews.get(role)
            if (not vote or vote["decision"] == "pending" or vote.get("stamp", record["stamp"]) != record["stamp"]
                    or vote.get("upstream", record["upstream"]) != record["upstream"]
                    or (vote.get("evidence") and not current(vote["evidence"]))):
                missing.append(role)
        continuity = reviews.get("continuity", {})
        neighbor = continuity.get("camera_continues_in")
        if neighbor and "continuity" not in missing:
            from prompt_review import next_camera
            if next_camera(state, key.partition(":")[2]) != neighbor:
                missing.append("continuity")
        if "transition_stats" in continuity and "continuity" not in missing and continuity["decision"] == "pass":
            details["transition_stats"] = continuity["transition_stats"]
        returned_by = [role for role in details["review_roles"] if reviews.get(role, {}).get("decision") == "revise"]
        if returned_by:
            details.update(state="revision_requested", returned_by=returned_by, needs=missing)
        elif missing:
            details.update(state="awaiting_review", needs=missing)
        else:
            details["state"] = "approved"
    return result


def writing_template(skill):
    """Return the installed generic writer's exact text using its declared constants."""
    import ast
    from live_action_text import SOURCE_TEXT_TAIL
    base = Path(next(dep["path"] for dep in skill["dependencies"]
                     if dep["ref"] == "drama-prompt-generator/SKILL.md")).parent
    values = {}
    for filename, name in (("prompt_presentation.py", "UNIFIED_OPENING"),
                           ("prompt_workflow.py", "SOURCE_TEXT_TAIL")):
        path = base / "scripts" / filename
        for node in ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path)).body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
                if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    values[name] = node.value.value
                break
        require(name in values, f"当前通用提示词模板无法读取 {path} 的 {name}，请核正式版本。")
    require(values["SOURCE_TEXT_TAIL"] == SOURCE_TEXT_TAIL,
            "通用提示词的正式段尾已更新，须先同步真人校验器再开写新稿。")
    return values


def segment_plan_review(segments):
    count = len(segments)
    return {"count": count, "review_required": count >= 5}


def prompt_job(state, segment=None):
    """Hand the actual adopted materials to the professional prompt writer."""
    from prompt_review import current_prompt_skill
    require(state["entry"] != "footage", "已有实片从剪辑入口接续。")
    require(segment is None or segment in state["segments"], "段号未在本项目登记。")
    rows = inspect(state)
    script_key = "script" if state["entry"] == "novel" else "source"
    inputs = list(dict.fromkeys(("source", script_key, "direction", "assets")))
    pending = [key for key in inputs if rows[key]["state"] != "approved"]
    require(not pending, "写分镜前先核准同版材料：" + "、".join(pending))
    materials = {}
    for key in inputs:
        rec = state["items"][key]
        materials[key] = {"stamp": rec["stamp"], "files": rec["files"],
                          "audit_inputs": rec.get("audit_inputs", {})}
    skill = current_prompt_skill(SKILL)
    return {"title": state["title"], "goal": state["goal"], "segment": segment,
            "segments": state["segments"], "timing": timing_report(state, rows),
            "generation_duration_mode": "智能时长", "prompt_skill": skill,
            "segment_plan_review": segment_plan_review(state["segments"]),
            "writing_template": writing_template(skill),
            "adopted_script": materials[script_key]["files"][0], "materials": materials,
            "task": "打开返回的现行真人提示词技能及其引用的通用正片规范，按同版台本写分镜。"
                    "沿用已有导演和资产。从同版台本按段标必须听清的原句、声主、必须看清的动作和影响的后一拍。先按观众能看到和听到的证据排人物知情、决定、后果。必要默戏用本项目采用依据。按已审台本锁定说话语言和逐字原句，已有音色沿用。每秒5.5个发音单位只估净台词，试读留气口、重音、反应和句尾。"
                    "普通镜默认2秒，纯反应默认0.8秒。需多留一拍时，在镜头栏写留镜至“画面栏的动作实引”，"
                    "连续摄影按实拍一镜核总时长，在收镜处标明落点。同一句跨镜原声继续。"
                    "完整首集优先试3段，4段也可，能用更少就按戏收。要另开卡须有具体缘由。"
                    "达到5段就逐界查能否合并。"
                    f"每个生成段最多{SEGMENT_MAX_SECONDS}秒，合并后也须在上限内。"
                    "真人首集按整集相邻真实切点逐点写，含跨卡。同场用真实动作、视线、对白或声画承接直切；"
                    "地点明确改变或有明确跳时才考虑特殊转场，优先实体遮挡、相似物匹配、轮廓遮罩，能直接交代就直切。"
                    "用真人专项覆盖通用转场配额和占比字段。返修先告知用户并获明确批准，再改批准范围。"
                    "所有卡用默认智能时长，段内秒表只给排戏。交回同版参考台本和可复制十栏，按项目岗位送审。"}


def summary(state):
    result = inspect(state)
    end = state["goal"]
    if end == "sample":
        end = "sample:" + state["pilot_segment"]
    elif end == "draft":
        end = "roughcut"
    workspace = state["workspace"]["root"]
    external_sources = [r["path"] for r in state["items"]["source"]["files"]
                        if not portable_path(r["path"]).is_relative_to(portable_path(workspace))]
    from repair_approval import project_stamp
    return {"project_id": state["project_id"], "title": state["title"], "entry": state["entry"],
            "repair_project_stamp": project_stamp(state), "workspace_root": workspace, "external_sources": external_sources,
            **({"goal_complete_scope": "粗排草稿验收；精剪分轨按原生编辑证据另核"} if state["goal"] == "draft" else {}),
            "route": state["route"], "route_reason": state.get("route_reason"),
            "source_url": state["url"], "segments": state["segments"],
            "generation_resolution": None if state["entry"] == "footage" else state.get("generation_resolution", DEFAULT_SOURCE_RESOLUTION),
            "expected_tester": "储奕阳", "director_commit": state["director_commit"],
            "goal": state["goal"], "terminal": end,
            "goal_complete": result[end]["state"] == "approved", "timing": timing_report(state, result), "items": result}


def draft_video_end(data):
    tracks = data.get("tracks", []) if isinstance(data, dict) else []
    clips = [clip for track in tracks if isinstance(track, dict) and track.get("type") == "video"
             for clip in track.get("segments", [])]
    require(clips, "粗剪证据需要含实际视频轨道的剪映草稿快照或粗剪片。")
    ends = []
    for clip in clips:
        span = clip.get("target_timerange") if isinstance(clip, dict) else None
        if not isinstance(span, dict):
            return None
        start, duration = span.get("start"), span.get("duration")
        if type(start) is not int or start < 0 or type(duration) is not int or duration <= 0:
            return None
        ends.append(start + duration)
    return max(ends)


def input_url(url):
    if url is not None:
        parts = urlsplit(url)
        require(parts.scheme in ("http", "https") and parts.hostname, "线上来源需要 HTTP(S) 地址。")
    return url


def base_record(files, author, deps):
    return {"stamp": uuid.uuid4().hex, "author": author, "files": files, "upstream": deps,
            "submitted_at": now(), "reviews": {}}


def review_digest(record):
    votes = {role: {k: v for k, v in vote.items() if k != "reviewed_at"}
             for role, vote in record.get("reviews", {}).items()}
    return hashlib.sha256(json.dumps(votes, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def read_evidence(ref):
    data = json.loads(Path(ref["path"]).read_text(encoding="utf-8-sig"))
    require(isinstance(data, dict), "证据文件需要一个 JSON 对象。")
    return data


def frozen_script_evidence(receipt_ref, source_refs):
    receipt = read_evidence(receipt_ref)
    require(receipt.get("status") == "SCRIPT_MASTER_FROZEN",
            "请给总控 series-freeze 的原始通过回执。")
    evidence = {}
    for key in ("master", "readable_script"):
        declared = receipt.get(key)
        require(isinstance(declared, dict) and isinstance(declared.get("path"), str)
                and Path(declared["path"]).is_absolute(), f"冻结回执缺少有效的 {key} 引用。")
        actual = file_ref(declared["path"])
        require(actual["sha256"] == declared.get("sha256"), f"冻结回执的 {key} 文件已变化。")
        evidence[key] = actual
    readable = evidence["readable_script"]
    require(source_refs[:1] == [readable], "真人主稿须为此冻结回执引用的可读台本。")
    master = read_evidence(evidence["master"])
    episodes = receipt.get("episodes")
    require(isinstance(episodes, list) and all(re.fullmatch(r"\d+", str(i)) for i in episodes)
            and [int(i) for i in episodes] == master.get("episodes"),
            "总控回执的集号与冻结台本不一致。")
    require(master.get("schema") == "script-master/1" and master.get("snapshot")
            and master["snapshot"] == receipt.get("snapshot_id")
            and isinstance(master.get("episodes"), list) and 1 in master["episodes"]
            and Path(readable["path"]).read_text(encoding="utf-8-sig") == master.get("readable_text"),
            "总控台本缺第1集、冻结标识不符或正文与冻结稿不一致。")
    return Path(readable["path"]), evidence["master"]


def source_span(value, length):
    require(isinstance(value, list) and len(value) == 2 and all(type(i) is int for i in value)
            and 1 <= value[0] <= value[1] <= length, "原文行范围须是从 1 起算的有效 [起行, 止行]。")
    return tuple(value)


def novel_lines(source):
    path = Path(source)
    if path.suffix.lower() == ".docx":
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        try:
            with ZipFile(path) as book:
                document = ElementTree.fromstring(book.read("word/document.xml"))
        except (BadZipFile, KeyError, ElementTree.ParseError) as exc:
            raise ValueError("无法读取原著 Word 正文。请提供可读的原著或阅读记录。") from exc
        return ["".join(t.text or "" for t in p.iter(ns + "t")) for p in document.iter(ns + "p")]
    raw = path.read_bytes()
    codecs = ("utf-16",) if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else ("utf-8-sig", "gb18030")
    for codec in codecs:
        try:
            text = raw.decode(codec)
            if "\x00" not in text:
                return text.splitlines()
        except UnicodeDecodeError:
            continue
    raise ValueError("取材须可逐行核对。可在 source 中另登记原著文字摘录或阅读记录。")


def adaptation_scope(state, data, script):
    """Check numbered source evidence. An episode boundary outranks chapter numbering."""
    files = {str(Path(row["path"]).resolve()): row for row in state["items"]["source"]["files"]}
    require(isinstance(data.get("source"), str) and data["source"].strip(), "取材清单须给已登记的原文路径。")
    source = str(Path(data["source"]).resolve())
    require(source in files, "取材证据须指向本项目已登记的原著或阅读记录。")
    lines = novel_lines(source)
    basis = data.get("basis")
    require(basis in ("specified_episode", "first_chapter", "synopsis"), "请注明指定的第一集边界、完整第一章或真人简介。")
    require((state["route"] == "synopsis") == (basis == "synopsis"), "取材边界与项目选定拍法不同。")
    bounds = source_span(data.get("bounds"), len(lines))
    require(isinstance(data.get("basis_evidence"), str) and data["basis_evidence"].strip(),
            "需要记录第一集边界来自何处，或真人简介取用哪些章节。")
    if basis != "synopsis":
        headings = {"集": [], "章": []}
        for number, line in enumerate(lines, 1):
            hit = re.match(r"^\s*(?:#{1,6}\s*)?第\s*([零〇壹一二两三四五六七八九十百千万\d]+)\s*([集章])", line)
            if hit:
                headings[hit[2]].append((number, hit[1]))
        kind = "集" if headings["集"] else "章"
        require(kind != "集" or basis == "specified_episode", "原文已有分集边界，应优先采用指定的第一集。")
        instruction = data.get("episode_instruction")
        if instruction is not None:
            require(basis == "specified_episode" and isinstance(instruction, str) and instruction.strip(),
                    "指定首集的范围须附已有分集说明或用户原话。")
        if basis == "specified_episode" and kind != "集":
            require(instruction, "无分集标题时，指定第一集必须给出已有分集说明或用户原话 episode_instruction。")
        if not instruction and headings[kind]:
            first = [i for i, (_, label) in enumerate(headings[kind])
                     if label in ("一", "壹") or (label.isdecimal() and int(label) == 1)]
            require(len(first) == 1, "原文第一集/章标题缺失或重复；请登记去目录且保留原始章界的阅读记录。")
            index = first[0]
            lo = headings[kind][index][0]
            hi = headings[kind][index+1][0] - 1 if index + 1 < len(headings[kind]) else len(lines)
            while hi > lo and not lines[hi-1].strip():
                hi -= 1
            require(bounds == (lo, hi), f"本集应从原文第 {lo} 行读到第 {hi} 行，覆盖完整第一{kind}。")
        elif basis == "first_chapter":
            actual = [i for i, line in enumerate(lines, 1) if line.strip()]
            require(actual and data.get("full_chapter_excerpt") is True
                    and bounds == (actual[0], actual[-1]), "无章标题时须登记完整首章摘录及来源，并覆盖正文首末行。")
    beats = data.get("beats")
    require(isinstance(beats, list) and beats, "至少记录一处剧情事件及对应原文行范围。")
    authorized = data.get("authorized_ranges", [])
    require(isinstance(authorized, list), "获准跨章范围须为行范围列表。")
    authorized = [source_span(span, len(lines)) for span in authorized]
    if authorized:
        require(isinstance(data.get("cross_chapter_authorization"), str)
                and data["cross_chapter_authorization"].strip(), "跨章取材须记录用户明确授权及获准行范围。")
    spans = []
    for beat in beats:
        require(isinstance(beat, dict) and isinstance(beat.get("event"), str) and beat["event"].strip(),
                "每个取材点须写出具体事件。")
        start, end = source_span(beat.get("lines"), len(lines))
        spans.append((start, end))
        require(any(low <= start <= end <= high for low, high in [bounds, *authorized]),
                "事件超出本集边界；请提供明确的跨章授权，或改走真人演绎简介。")
    if basis != "synopsis":
        opening, ending = bounds
        if any(n == opening for rows in headings.values() for n, _ in rows):
            opening = next((n for n in range(opening + 1, ending + 1) if lines[n-1].strip()), opening)
        require(all(any(a <= anchor <= b for a, b in spans) for anchor in (opening, ending)),
                "取材清单须给原著本集从开场到结尾的实际证据。")
    from scene_audit import filled, source_audit
    scope = {"basis": basis, "source": files[source], "bounds": list(bounds), "beats": beats,
             "basis_evidence": data["basis_evidence"], "authorized_ranges": authorized}
    if "adaptation_authorization" in data:
        require(filled(data["adaptation_authorization"]), "获准改编须注明实际授权。")
        scope["adaptation_authorization"] = data["adaptation_authorization"]
    return scope, source_audit(scope, data, lines, script)


def check_segments(segments, pilot):
    require(len(segments) == len(set(segments)) and all(re.fullmatch(r"[\w.-]+", s) for s in segments),
            "段名须唯一，只能用文字、数字、下划线、点或横线。")
    require(pilot in segments, "试生成段不在已声明的段清单内。")


def merge_segments(state, pair, requested_pilot):
    left, right = pair
    segments = state["segments"]
    items = state["items"]
    require((left, right) in zip(segments, segments[1:]), "请按原顺序指定实际相邻的两个生成段。")
    require(state["entry"] != "footage" and not any(
        key.startswith("sample:") or key in ("roughcut", "final") for key in items
    ), "只能合并仍在纸面阶段的项目。已登记实片或草稿须保留段号和交接关系。")
    remaining = [name for name in segments if name != right]
    old_pilot = state["pilot_segment"]
    pilot = requested_pilot or (left if old_pilot == right else old_pilot)
    check_segments(remaining, pilot)
    timing = state.get("timing")
    archived = {key: items.pop(key) for key in ("shots:" + left, "shots:" + right, "text") if key in items}
    state["history"].append({"changed": now(), "merged_segments": [left, right], "old_segments": segments,
                             "old_pilot_segment": old_pilot, "old_timing": timing, "records": archived})
    state.update(segments=remaining, pilot_segment=pilot)
    if timing:
        plans = {name: value for name, value in timing["segment_plan_seconds"].items() if name not in pair}
        state["timing"] = {**timing, "segment_plan_seconds": plans}


def start(args):
    require(bool(args.title.strip()), "书名不能为空。")
    require(args.entry != "footage" or args.goal != "text", "已有实片可进样片审阅或成片剪辑。")
    require(args.entry != "footage" or args.url is None, "已有实片从本地真实视频开始。")
    require(args.entry != "footage" or args.route is None, "已有实片直接看片，无需选择原文拍法。")
    reason = (args.why or "").strip()
    require(bool(args.route) == bool(reason), "选择剧情或演绎简介时，同时用 --why 记录原文依据。")
    segments = args.segments
    pilot = args.pilot_segment or segments[0]
    check_segments(segments, pilot)
    files = refs(args.source)
    if args.entry == "footage":
        for row in files:
            row["video"] = video_stream(row["path"])
    timing = requested_duration(args) or {
        "target_seconds": DEFAULT_SECONDS,
        "target_basis": "workflow_default_range",
        "target_range_seconds": list(DEFAULT_RANGE_SECONDS),
    }
    timing["segment_plan_seconds"] = {}
    require(not args.source_resolution or args.entry != "footage", "已有实片直接采用源文件。")
    return {"schema": SCHEMA, "workspace": project_binding(args.project, args.workspace_root or args.project),
            "project_id": uuid.uuid4().hex, "title": args.title, "timing": timing,
            "require_hd_for_delivery": True,
            "generation_resolution": None if args.entry == "footage" else resolution(args.source_resolution or DEFAULT_SOURCE_RESOLUTION),
            "entry": args.entry, "goal": args.goal, "url": input_url(args.url),
            "route": args.route, "route_reason": reason, "segments": segments, "pilot_segment": pilot,
            "director_commit": config("director-lock.json")["commit"], "created": now(),
            "items": {"source": base_record(files, "input", {})}, "history": []}


def audited_sound(state, key, candidate, evidence):
    from prompt_guard import IMAGE_CODE, analyze_segment, audit_episode, blocks, single, silence_scope
    segments = state["segments"]
    script = state["items"].get("script" if state["entry"] == "novel" else "direction", {}).get("screenplay")
    if state["entry"] == "script" and key != "final":
        require(script and script["dialogue"] is not None,
                "旧导演交接没有可核对白，继续交新分镜前请用同一采用剧本补逐场对白并重新送审导演稿。")
    if key.startswith("shots:"):
        part = single(candidate["files"][0]["path"])
        scope = silence_scope(read_evidence(evidence["silence"]), state["project_id"]) if "silence" in evidence else {}
        name = key.partition(":")[2]
        require(not scope or name in scope, "默戏记录未覆盖本次提交段。")
        from live_action_text import check_camera_timing, segment_wordless
        from prompt_review import next_camera
        report = analyze_segment(part, shot_dialogue=True, silence=scope, batch_timing=True)
        require(report["segment"] == name, "分镜正文段号与当前提交的段号不同。")
        # A draft may precede the next card. Signing it requires the actual next shot.
        check_camera_timing([report], open_end=next_camera(state, name) is not False,
                            open_start=name != segments[0], signed_review=True)
        from screenplay import check_segment_lines
        check_segment_lines(script, report)
        if "shot_assets" in evidence or IMAGE_CODE.search(part):
            require("shot_assets" in evidence, name + "段已有素材代号，须用 --shot-assets 核镜内用图。")
            from prompt_guard import check_shot_assets
            check_shot_assets(part, read_evidence(evidence["shot_assets"]))
        estimate = state["timing"]["segment_plan_seconds"].get(name)
        require(estimate is None or math.isclose(estimate, report["duration_seconds"], abs_tol=0.000001),
                "分镜正文时长与本段登记的估时不同。")
        return {"status": "pending_episode", "segment": name, "duration_seconds": report["duration_seconds"],
                "review_risks": report["review_risks"], "dialogue_pacing": segment_wordless(report),
                **({"silence_scope": scope[name]} if name in scope else {})}
    parts = []
    sources = []
    silence = {}
    note_paths = {r["path"] for r in candidate["files"]}
    if key == "text" or (state["entry"] != "footage" and state["items"].get("text", {}).get("sound_audit")):
        for name in segments:
            shots = state["items"]["shots:" + name]
            src = shots["files"][0]
            if scope := shots.get("sound_audit", {}).get("silence_scope"):
                silence[name] = scope
            parts.append(single(src["path"]))
            sources.append({"segment": name, "stamp": shots["stamp"], **src})
            note_paths.update(r["path"] for r in shots["files"])
    if key == "final":
        require("ledger" in evidence, "成片须用 --ledger 登记本版导出逐段实听的心声区间，无心声填空列表。")
        ledger = read_evidence(evidence["ledger"])
        video = candidate["files"][0]
        require(ledger.get("basis") == "measured" and ledger.get("export_sha256") == video["sha256"],
                "实测账本须标 measured 并绑定本次导出文件的 export_sha256。")
        require(isinstance(ledger.get("intervals"), list), "实测账本须列 intervals，实听零心声可填 []。")
        text_item = state["items"].get("text", {})
        if text_item.get("sound_audit", {}).get("dialogue_pacing"):
            require("dialogue_intervals" in ledger, "新流程成片须按实听登记 dialogue_intervals。")
        plan_ref = text_item.get("audit_inputs", {}).get("ledger")
        return audit_episode(parts, segments=segments if parts else None, ledger=ledger,
                             measured_duration_seconds=video["video"]["duration_us"] / 1_000_000,
                             planned_ledger=read_evidence(plan_ref) if plan_ref else None)
    master = Path(candidate["files"][0]["path"])
    copies = [copy.rstrip("\n") for copy in blocks(master)]
    require(copies == [part.rstrip("\n") for part in parts],
            "整稿须提交实际最终交件。每个复制块和顺序须与已核准分段正文一致。")
    ledger = read_evidence(evidence["ledger"]) if "ledger" in evidence else None
    require(ledger is None or ledger.get("basis") == "plan", "文字审核只使用 plan 计划账本。")
    from prompt_guard import final_copy_record, verify_post_notes
    for path in note_paths:
        verify_post_notes(path, ledger)
    report = final_copy_record(master, ledger=ledger, silence=silence, segments=segments,
                               signed_review=True)
    require(report["copy_identity"]["sha256"] == candidate["files"][0]["sha256"]
            and report["copy_identity"]["template_fingerprint"] == candidate["prompt_skill"]["fingerprint"],
            "最终交件或实际提示词模板在登记时改变，请回读后重审。")
    from screenplay import compare_to_shots
    compare_to_shots(script, parts, ledger)
    report["segment_sources"] = sources
    report["review_file_kind"] = "matching_copy"
    return report


def submit(state, args):
    plan = graph(state)
    key = args.item
    require(key in plan, f"这个阶段不在本项目当前路线内：{key}")
    explicit_images = getattr(args, "image_refs_complete", False)
    require(not explicit_images or key.startswith("shots:"), "--image-refs-complete 只用于分段分镜。")
    if state["entry"] == "novel" and key == "script":
        require(state["route"], "写稿前先用 choose 记录剧情首集或真人演绎简介。")
    require(args.author.strip(), "需要本次产物作者。")
    require(key == "final" or not args.receipt, "只有 final 接收剪映成片回执。")
    require(key == "script" or not args.scope, "--scope 只用于小说改编剧本。")
    require(key in ("text", "final") or not args.ledger, "--ledger 用于整集文字或实际导出。")
    silence_path = getattr(args, "silence", None)
    require(key.startswith("shots:") or not (args.shot_assets or silence_path),
            "--shot-assets 和 --silence 只用于分段分镜。")
    adopted_direction = key == "direction" and state["entry"] == "script"
    require(key == "script" or adopted_direction or not args.scene_thoughts,
            "--scene-thoughts 只用于演员正文剧本或已定剧本的导演交接。")
    require(adopted_direction or not args.frozen_script, "--frozen-script 仅用于已定剧本的导演交接。")
    result = inspect(state)
    require(all(result[d]["state"] == "approved" for d in plan[key]),
            "请先核准上游：" + ", ".join(result[key]["blocked_by"]))
    upstream = {d: result[d]["stamp"] for d in plan[key]}
    files = submission_files(state, args, refs)
    receipt = file_ref(args.receipt) if args.receipt else None
    evidence = {name: file_ref(path) for name, path in (("scope", args.scope), ("ledger", args.ledger),
                                                        ("shot_assets", args.shot_assets),
                                                        ("scene_thoughts", args.scene_thoughts),
                                                        ("frozen_script", args.frozen_script)) if path}
    if silence_path:
        evidence["silence"] = file_ref(silence_path)
        from live_action_text import silence_scope
        receipt_data = read_evidence(evidence["silence"])
        silence_scope(receipt_data, state["project_id"])
        authorization = receipt_data["authorization"]
        evidence["silence_authorization"] = file_ref(authorization["path"])
        require(evidence["silence_authorization"]["sha256"] == authorization["sha256"], "默戏采用记录已变化。")
    frozen_source = None
    if args.frozen_script:
        frozen_source, evidence["frozen_master"] = frozen_script_evidence(
            evidence["frozen_script"], state["items"]["source"]["files"])
    new_video = state["entry"] != "footage"
    delivery = new_video and state["goal"] in ("draft", "final")
    require(not args.hd_receipt or (new_video and key.startswith("sample:")),
            "--hd-receipt 仅登记本工作流新生成段的平台高清结果。")
    if args.hd_receipt:
        evidence["hd_receipt"] = file_ref(args.hd_receipt)
    pilot_original = getattr(args, "pilot_original", False)
    require(not pilot_original or (new_video and key == "sample:" + state["pilot_segment"]
                                   and "hd_receipt" not in evidence),
            "--pilot-original 仅登记高风险试段的本版原片。")
    if delivery and key.startswith("sample:") and not pilot_original:
        require("hd_receipt" in evidence, "交剪段先核平台高清完成回执；高风险原片试段使用 --pilot-original。")
    if delivery and key in ("roughcut", "final"):
        missing = [seg for seg in state["segments"] if not state["items"].get("sample:" + seg, {}).get("platform_hd")]
        require(not missing, "先登记采用段的平台高清文件：" + "、".join(missing))
    draft_us = None
    native_draft = False
    if key == "source" and state["entry"] == "footage":
        for row in files:
            row["video"] = video_stream(row["path"])
    elif key == "roughcut" and (state["goal"] == "draft" or Path(args.file).suffix.lower() == ".json"):
        require(Path(args.file).suffix.lower() == ".json", "可编辑草稿终点须提交原生草稿回执 JSON。")
        draft = read_evidence(files[0])
        native_draft = state["goal"] == "draft" or draft.get("schema") == "china-pilot/jianying-draft/1"
        draft_us = verify_native_draft(state, {"files": files})["video_end_us"] if native_draft else draft_video_end(draft)
    elif key.startswith("sample:") or key in ("roughcut", "final"):
        files[0]["video"] = video_stream(args.file)
    candidate = base_record(files, args.author.strip(), upstream)
    if pilot_original:
        candidate["pilot_original"] = True
    if "hd_receipt" in evidence:
        prior_segment = state["items"].get(key)
        if prior_segment and not prior_segment.get("platform_hd") and state.get("require_hd_for_delivery"):
            require(prior_segment["files"][0]["sha256"] != files[0]["sha256"], "已登记的原片小样不能重标为高清文件。")
        candidate["platform_hd"] = hd_receipt(evidence["hd_receipt"], key.partition(":")[2], files[0])
    if native_draft:
        candidate["native_draft_receipt"] = True
    if draft_us is not None:
        candidate["draft_video_end_us"] = draft_us
    candidate["time_scope"] = time_scope(state, key)
    if key.startswith("shots:") or key == "text":
        from prompt_review import TRANSITION_REVIEW, current_prompt_skill
        candidate["prompt_skill"] = current_prompt_skill(SKILL)
        candidate["transition_review"] = TRANSITION_REVIEW
    if key == "final":
        require(receipt, "成片必须附上真实剪映验收回执。")
        candidate["receipt"] = receipt
        verify_final(state, candidate)
    if "assets" in graph(state, revision=key)[key]:
        scope = asset_scope.consumer_scope(state, key, candidate, evidence, explicit_images)
        if scope is not None:
            candidate["image_use"] = scope
    old = state["items"].get(key)
    if old:
        identical = (old["files"] == files and not changed_dependencies(state, plan[key], old, result)
                     and old.get("receipt") == receipt
                     and old.get("time_scope") == candidate["time_scope"]
                     and old.get("audit_inputs", {}) == evidence
                     and (not args.replace or old.get("image_use") == candidate.get("image_use")))
        if identical and not old.get("rebind_receipts"):
            require(old["author"] == candidate["author"], "同一产物已登记；不能只换作者取得新版本。")
            rechecking_script = key == "script" and "key_actions" not in old.get("scene_audit", {})
            rechecking_prompt = candidate.get("prompt_skill") is not None and (
                old.get("prompt_skill", {}).get("fingerprint") != candidate["prompt_skill"]["fingerprint"]
                or old.get("transition_review") != candidate["transition_review"])
            if not (args.replace and (rechecking_script or rechecking_prompt)):
                return old["stamp"]
        require(args.replace == old["stamp"], "替换旧结果须用 --replace 传当前 stamp。")
        unchanged = old["files"] == files and old.get("audit_inputs", {}) == evidence and old.get("receipt") == receipt
        first_hd = old.get("pilot_original") and candidate.get("platform_hd") and not old.get("platform_hd")
        if getattr(args, "repair_approval", None) or not (unchanged or first_hd):
            from repair_approval import record_repair
            candidate["repair_approval"] = record_repair(state, args, item=key, action="replace", target=key)
        elif unchanged and old.get("repair_approval"):
            candidate["repair_approval"] = old["repair_approval"]
        state["history"].append({"item": key, "superseded": now(), "record": old})
    else:
        require(args.replace is None, "不存在指定的待替换结果。")
    deps = graph(state, revision=key)[key]
    require(all(result[d]["state"] == "approved" for d in deps), "请先核准上游：" +
            ", ".join(d for d in deps if result[d]["state"] != "approved"))
    candidate["upstream"] = {dep: result[dep]["stamp"] for dep in deps}
    candidate["upstream_reviews"] = {dep: review_digest(state["items"][dep]) for dep in deps}
    candidate["review_contract"] = 3
    candidate["audit_inputs"] = evidence
    if key == "assets":
        candidate["image_inventory"] = asset_scope.new_inventory(candidate, old, file_ref)
        if old:
            candidate["recheck_unbound_shots"] = True
    if key == "script":
        require("scope" in evidence, "小说剧本须附 --scope，记录原著边界及事件的原文行证据。")
        from screenplay import analyze_script
        notes = read_evidence(evidence["scene_thoughts"]) if "scene_thoughts" in evidence else None
        candidate["screenplay"] = analyze_script(args.file, notes)
        scope, audit = adaptation_scope(state, read_evidence(evidence["scope"]), candidate["screenplay"])
        candidate["adaptation_scope"] = scope
        candidate["scene_audit"] = audit
    elif adopted_direction:
        from screenplay import adopted_thoughts
        notes = read_evidence(evidence["scene_thoughts"]) if "scene_thoughts" in evidence else None
        sources = state["items"]["source"]["files"]
        candidate["screenplay"] = adopted_thoughts(sources[:1] if frozen_source else sources, notes, frozen_source)
    if key.startswith("shots:") or key in ("text", "final"):
        candidate["sound_audit"] = audited_sound(state, key, candidate, evidence)
        if key != "final":
            candidate["raw_prompt_rule"] = "shot-and-sound/4"
    state["items"][key] = candidate
    return candidate["stamp"]


def review(state, args):
    rows = inspect(state)
    row = rows.get(args.item, {})
    rec = state["items"].get(args.item, {})
    votes = rec.get("reviews", {})
    # Both independent reviews may already be in flight when one requests changes.
    require(row.get("state") in ("awaiting_review", "approved") or row.get("returned_by"),
            "上游、文件或当前版本尚不能审阅。")
    require(rec["stamp"] == args.stamp, "送审版本已变化，请从 status 获取新版本。")
    require(args.role in row["review_roles"], "该角色不审这个阶段。")
    old = votes.get(args.role)
    if old and old["decision"] == "revise":
        require(args.decision == "revise", "该岗位已退回本版，修订并提交新版本后方可重审。")
    reviewer = args.reviewer.strip()
    require(reviewer and reviewer.casefold() != rec["author"].casefold(), "作者与独立审阅者必须不同。")
    if args.item == "text":
        for segment in state["segments"]:
            author = state["items"]["shots:" + segment]["author"]
            require(reviewer.casefold() != author.casefold(), f"整集审阅者不能是本版 {segment} 段分镜作者。")
        require(all(other == args.role or vote["reviewer"].casefold() != reviewer.casefold()
                    for other, vote in rec["reviews"].items()), "本版整集文字的两个岗位须由不同的人独立复核。")
    note = args.note.strip()
    require(note, "请记录实际章节、镜号或时间码的观察。")
    observed = []
    if rec.get("review_contract", 0) >= 3:
        for observation in note.splitlines():
            cells = [value.strip() for value in re.split(r"[｜|]", observation)]
            require(len(cells) == 4 and all(cells), "每条审查意见用 位置｜预期｜实见｜处理 四栏。")
            require(re.search(r"\d|[一二三四五六七八九十首末尾][章节场段镜帧句]|[A-Za-z]段|首句|开场|"
                              r"\.(?:png|jpe?g|webp|avif|bmp|gif|mov|mp4|mkv|wav|mp3|m4a|json|md|txt|docx)(?=\W|$)",
                              cells[0], re.I), "审阅位置须可回找原行、场号、镜号、图名、卡号或时码。")
            require(all(value.rstrip("。") not in ("通过", "同上", "一致", "无误", "无", "正常", "符合要求", "OK")
                        for value in cells[1:3]), "请写下预期事实与实际观察，不能只给结论。")
            observed.extend(cells[2:])
    evidence = file_ref(args.evidence) if args.evidence else None
    if args.decision == "pass" and args.role == "story" and args.item == "script" and "scene_audit" in rec:
        from scene_audit import review_audit
        review_audit(rec, evidence)
    vote = {"reviewer": reviewer, "decision": args.decision, "observation": note,
            "stamp": rec["stamp"], "upstream": rec["upstream"].copy(),
            "reviewed_at": now(), "evidence": evidence}
    if state.get("timing") and args.item in ("text", "final"):
        report = timing_report(state, rows)
        if args.decision == "pass":
            require(args.pacing == "fits", "整集通过需用 --pacing fits 登记实际时长与节奏判断。")
            duration_field = "planned_total_seconds" if args.item == "text" else "export_actual_seconds"
            actual = report[duration_field]
            require(actual is not None, "整集文字须先登记齐各段估时；成片须核导出首视频流时长。")
            check_duration(report, actual, "整集")
        vote["pacing"] = {"judgment": args.pacing, **report}
    if old:
        same_receipt = all(old.get(key) == vote.get(key) for key in
                           ("reviewer", "decision", "observation", "stamp", "upstream", "evidence"))
        changed_camera = old.get("camera_continues_in") and args.role in row.get("needs", [])
        if same_receipt and not changed_camera and (old.get("pacing") or {}).get("judgment") == vote.get("pacing", {}).get("judgment"):
            # Retrying a frozen receipt must not import measurements from later stages.
            return rec["stamp"]
    live_roughcut = args.item == "roughcut" and state["goal"] != "draft" and not rec.get("native_draft_receipt")
    if args.decision == "pass" and (args.item.startswith("sample:") or live_roughcut or args.item == "final"):
        require(not any(MISSING_PLAYBACK.search(value) for value in observed or [note]),
                "意见记录了本版未实际看听或只做了技术检查，缺看听的实片请登记 pending。")
        if args.item != "final":
            require(row.get("video_streams"), "实片审阅通过须有本版视频；只有时间线时请登记 pending。")
            require(getattr(args, "seen_heard", False),
                    "实片审阅通过须实际看听本版视频与原声，再用 --seen-heard 登记。")
            if args.item.startswith("sample:") and state["entry"] != "footage":
                from prompt_review import review_sample_actions
                review_sample_actions(state, args.item, evidence)
            vote["seen_heard"] = True
    if args.decision == "pass" and (args.item.startswith("shots:") or args.item == "text"):
        if rec.get("prompt_skill"):
            from prompt_review import current_prompt_skill, review_prompt
            require(rec["prompt_skill"].get("fingerprint") == current_prompt_skill(SKILL)["fingerprint"],
                    "真人提示词技能已换版。先对照新版复核稿件，用当前 stamp 重新提交再审。")
            stats = review_prompt(state, args.item, args.role, evidence)
            if args.item.startswith("shots:") and stats and stats.get("continued_in"):
                vote["camera_continues_in"] = stats["continued_in"]
            if args.item == "text" and stats is not None:
                vote["transition_stats"] = stats
        else:
            require(old and row["state"] == "approved" and old["decision"] == "pass"
                    and old["reviewer"] == reviewer and old["observation"] == args.note.strip()
                    and old.get("evidence") == evidence,
                    "旧分镜或整稿可按已批准记录续读，新签回执请用当前 stamp 重新提交并走实际提示词复核。")
    if old:
        state["history"].append({"item": args.item, "stamp": rec["stamp"], "role": args.role,
                                 "previous_vote": old})
    rec["reviews"][args.role] = vote
    if args.item == "assets":
        asset_scope.record_vote(rec, old)
    return rec["stamp"]


def generation_check(state, args):
    segment = args.segment
    trial = state["pilot_segment"]
    require(state["entry"] != "footage" and state["goal"] in ("sample", "draft", "final")
            and segment in state["segments"] and (state["goal"] != "sample" or segment == trial),
            "此段不在本项目当前原片生成范围。")
    rows = inspect(state)
    platform = json.loads(args.platform_readback.read_text(encoding="utf-8-sig"))
    require(isinstance(platform, dict), "生成前任务回读须为 JSON 对象。")
    card = platform.get("card")
    ids = ("project_id", "series_id", "storyboard_id")
    evidence_stamp = rows["shots:" + segment].get("stamp")
    require(platform.get("schema") == "china-pilot/platform-generation/1"
            and platform.get("pilot_project_id") == state["project_id"]
            and platform.get("segment") == segment and platform.get("shots_stamp") == evidence_stamp
            and isinstance(card, dict) and all(type(card.get(name)) is int and card[name] > 0 for name in ids)
            and isinstance(platform.get("observed_at"), str) and platform["observed_at"].strip(),
            "生成前读回须绑定实际项目、集、卡、同版分镜和观察时点。")
    task_state = platform.get("task_state")
    require(task_state in ("never_submitted", "failed", "completed"),
            "已有任务正在运行或结果不明，保持只读对账。")
    card_id = ":".join(str(card[name]) for name in ids)
    task_id = str(platform.get("task_id") or "")
    require(task_state == "never_submitted" or task_id, "既有平台任务须记录实际任务号。")
    action = getattr(args, "repair_action", None)
    plan = None
    if action or task_state != "never_submitted" or "sample:" + segment in state["items"]:
        from repair_approval import record_repair
        target = getattr(args, "repair_target", None)
        require(action and target and target in (card_id, task_id),
                "待用户批准：返回当前用户已批准的同卡或任务号与指定重跑动作。")
        require(task_state != "never_submitted" or "sample:" + segment not in state["items"],
                "本地已有原片但本卡未提交，先查源任务及卡片对应，保留原记录。")
        repair_item = "sample:" + segment if "sample:" + segment in state["items"] else "shots:" + segment
        approved_repair = record_repair(state, args, item=repair_item, action=action, target=target)
        from media_triage import approved_plan, paid_quote
        quote = paid_quote(platform, approved_repair,
                           None if action == "repair-hd" else state.get("generation_resolution", DEFAULT_SOURCE_RESOLUTION))
        if action in ("regenerate", "retry"):
            allowed = ("regenerate", "upstream", "rebuild_wordless") if action == "regenerate" else ("no_media",)
            plan = approved_plan(args.media_plan, approved_repair, state["project_id"], segment, evidence_stamp, allowed)
            require(action != "regenerate" or (task_state == "completed" and plan.get("source_task") == task_id),
                    "重生须核本次已看听定案的原任务。")
            require(action != "retry" or (task_state == plan.get("task_status") == "failed" and plan.get("source_task") == task_id),
                    "失败重试须核原失败任务，不能代替已完成原片的重生审批。")
            if plan["disposition"] == "upstream":
                require(plan["layer"] == "platform" and plan.get("resolved") is True,
                        "先核上游文字或平台修正，纯参数重跑须有已核修正。")
    else:
        approved_repair = quote = None
    for key in ("assets", "shots:" + segment):
        require(rows[key]["state"] == "approved", f"原片提交前须审过本版 {key}。")
    from prompt_review import TRANSITION_REVIEW, current_prompt_skill
    current = current_prompt_skill(SKILL)["fingerprint"]
    shots = state["items"]["shots:" + segment]
    if plan and plan["disposition"] == "rebuild_wordless":
        from media_triage import wordless_rewrite_ready
        wordless_rewrite_ready(plan, state, rows, segment, current)
    require(shots.get("transition_review") == TRANSITION_REVIEW
            and shots.get("prompt_skill", {}).get("fingerprint") == current,
            "当前纸面审阅仍用旧版。只读保留历史证据，先复核本版切点与受影响范围。")
    from prompt_guard import audit_episode, single
    # A historic approval is not a waiver for today's stricter preflight.
    # Include immediately adjacent approved cards when available; no invented
    # bridge across missing drafts and no mutation of old approval records.
    sequence = state["segments"]
    left = right = sequence.index(segment)
    while left > 0 and rows["shots:" + sequence[left - 1]]["state"] == "approved":
        left -= 1
    while right + 1 < len(sequence) and rows["shots:" + sequence[right + 1]]["state"] == "approved":
        right += 1
    names = sequence[left:right + 1]
    records = [state["items"]["shots:" + name] for name in names]
    parts = [single(row["files"][0]["path"]) for row in records]
    scopes = {name: row["sound_audit"]["silence_scope"] for name, row in zip(names, records)
              if row.get("sound_audit", {}).get("silence_scope")}
    # Not the whole episode: still check consecutive raw pacing and allow a
    # partial batch to retain its existing pending-episode semantics.
    pacing = audit_episode(parts, complete=False, shot_dialogue=True, silence=scopes,
                           adjacent_wordless=True)["dialogue_pacing"]
    if segment != trial:
        key = "sample:" + trial
        original_trial = inspect({**state, "goal": "sample"})[key]
        vote = state["items"].get(key, {}).get("reviews", {}).get("continuity", {})
        require(original_trial["state"] == "approved" and vote.get("seen_heard") is True,
                f"高风险 {trial} 段原片须实际看听并经连续性岗签过，才能提交 {segment} 段。")
    if args.batch_preflight:
        from jianying import verify_batch_preflight
        require(args.editor_exe, "批次提交须传当前剪映实际使用的可执行文件。")
        batch = verify_batch_preflight(args.batch_preflight, args.editor_exe)
    else:
        require(not args.editor_exe, "--editor-exe 仅用于批次分轨核验。")
        batch = None
    return {"status": "ready", "project_id": state["project_id"], "segment": segment,
            "pilot_segment": trial, "shots_stamp": rows["shots:" + segment]["stamp"],
            "batch_preflight": batch, "dialogue_pacing": pacing,
            "platform_card": card_id, "prior_task": task_id or None,
            **({"repair_approval": approved_repair, "current_quote": quote} if approved_repair else {})}


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="op", required=True)
    commands = {name: subs.add_parser(name) for name in
                ("init", "bind-root", "status", "prompt-job", "brief", "submit", "review", "choose", "segments", "timing", "quality", "extend",
                 "generation-check", "repair-check")}
    for cmd in commands.values():
        cmd.add_argument("--project", type=Path, required=True, help="本书独立状态所在的工作目录")
    for op in ("submit", "choose", "segments", "timing", "quality", "extend", "generation-check", "repair-check"):
        commands[op].add_argument("--repair-approval", type=Path, help="用户明确批准的原消息及对应版本、目标和动作 JSON")
    repair = commands["repair-check"]
    for field in ("item", "action", "target"):
        repair.add_argument("--" + field, required=True)
    repair.add_argument("--media-plan", type=Path)
    repair.add_argument("--segment", help="获准剪救的具体段号")
    for op in ("init", "bind-root"):
        commands[op].add_argument("--workspace-root", type=Path, help="随书复制的工作根，默认使用状态目录")
    commands["bind-root"].add_argument("--from", dest="legacy_from", required=True, help="第一版状态的原工作根绝对路径")
    commands["prompt-job"].add_argument("--segment", help="局部返修或仅执笔已登记的该段")
    generation = commands["generation-check"]
    generation.add_argument("--segment", required=True)
    mode = generation.add_mutually_exclusive_group(required=True)
    mode.add_argument("--standalone", action="store_true", help="获准的单剧或单段生成，不属于批次")
    mode.add_argument("--batch-preflight", type=Path, help="本批当前剪映原生分轨和重开回执")
    generation.add_argument("--platform-readback", required=True, type=Path, help="同版同卡实际任务回读凭据")
    generation.add_argument("--editor-exe", type=Path, help="本批当前实际使用的 JianyingPro.exe")
    generation.add_argument("--repair-action", choices=("regenerate", "retry", "repair-hd"))
    generation.add_argument("--repair-target", help="本次获准操作的卡号或任务号")
    generation.add_argument("--media-plan", type=Path, help="获准的重生或失败重试处置回执")
    init = commands["init"]
    init.add_argument("--title", required=True)
    init.add_argument("--entry", choices=["novel", "script", "footage"], required=True)
    init.add_argument("--goal", choices=GOALS, required=True)
    init.add_argument("--source", action="append", required=True, help="本地原文、阅读记录、剧本或实片")
    init.add_argument("--url", help="线上可读原文的来源")
    init.add_argument("--route", choices=["episode", "synopsis"])
    init.add_argument("--why", help="选择剧情或真人演绎简介的原文依据")
    init.add_argument("--segments", nargs="+", default=["main"])
    init.add_argument("--pilot-segment")
    init.add_argument("--source-resolution", help="用户指定的本项目生成画质，默认 480P")
    commands["quality"].add_argument("--source-resolution", required=True, help="本项目后续生成画质")
    timing = commands["timing"]
    for command in (init, timing):
        duration = command.add_mutually_exclusive_group()
        duration.add_argument("--target-seconds", help="用户给出的单一时长目标")
        duration.add_argument("--range-seconds", nargs=2, metavar=("下限", "上限"), help="用户给出的时长区间，含两端")
        duration.add_argument("--max-seconds", help="用户只给出的时长上限，无最低时长")
    timing.add_argument("--plan", nargs="+", metavar="段号=秒数")
    choose = commands["choose"]
    choose.add_argument("--route", choices=["episode", "synopsis"], required=True)
    choose.add_argument("--why", required=True)
    segments = commands["segments"]
    segment_change = segments.add_mutually_exclusive_group(required=True)
    segment_change.add_argument("--segments", nargs="+")
    segment_change.add_argument("--merge", nargs=2, metavar=("LEFT", "RIGHT"),
                                help="将仍在纸面阶段的相邻两段并入左段，保留旧记录，重新提交分镜及整稿")
    segments.add_argument("--pilot-segment")
    extend = commands["extend"]
    extend.add_argument("--goal", choices=GOALS, required=True)
    extend.add_argument("--pilot-segment")
    put = commands["submit"]
    put.add_argument("--item", required=True)
    put.add_argument("--file", required=True)
    put.add_argument("--ref", action="append", default=[])
    put.add_argument("--remove-ref", action="append", default=[], help="换文字来源时明确移除已登记附件，可重复")
    put.add_argument("--image-refs-complete", action="store_true", help="已逐项核全此段图片引用，并用 --ref 附实际采用图片")
    put.add_argument("--author", required=True)
    put.add_argument("--replace")
    put.add_argument("--receipt")
    put.add_argument("--hd-receipt", help="本段已完成的平台高清结果及下载文件校验 JSON")
    put.add_argument("--pilot-original", action="store_true", help="登记高风险试段原片，交剪另换高清")
    put.add_argument("--scope", help="小说新剧本的原著边界、原文行号与取材证据 JSON")
    put.add_argument("--ledger", help="整集文字的计划心声账本，或导出成片的全片实测心声账本 JSON")
    put.add_argument("--silence", help="本项目本版必要默戏的采用依据和逐镜证据 JSON")
    put.add_argument("--shot-assets", help="本段已用图片在各镜视觉栏目里的应引用清单 JSON")
    put.add_argument("--scene-thoughts", help="演员正文或已定剧本的逐场心声、实际试读和交接 JSON")
    put.add_argument("--frozen-script", help="接入总控已冻结台本时，登记原始 series-freeze 回执 JSON")
    rev = commands["review"]
    for name in ("item", "role", "reviewer", "stamp", "note"):
        rev.add_argument("--" + name, required=True)
    rev.add_argument("--decision", choices=["pass", "revise", "pending"], default="pass")
    rev.add_argument("--evidence")
    rev.add_argument("--seen-heard", action="store_true", help="确认本人已实际看听本版小样或粗剪，有声听原声，无声核实声轨")
    rev.add_argument("--pacing", choices=["fits", "revise"], help="整集时长与节奏的实际审阅意见")
    brief = commands["brief"]
    brief.add_argument("--item", required=True)
    brief.add_argument("--role", required=True)
    return parser


def run(args):
    root = args.project.resolve()
    if args.op == "status":
        return summary(read(root))
    if args.op == "prompt-job":
        return prompt_job(read(root), args.segment)
    if args.op == "generation-check":
        return generation_check(read(root), args)
    if args.op == "repair-check":
        from repair_approval import record_repair
        state = read(root)
        receipt = record_repair(state, args, item=args.item, action=args.action, target=args.target)
        if args.action == "edit-media":
            from media_triage import approved_plan
            require(args.segment in state["segments"], "剪救须指定获准的实际段号。")
            approved_plan(args.media_plan, receipt, state["project_id"], args.segment, receipt["stamp"], ("edit",))
        return {"authorized": True, "repair_approval": receipt}
    if args.op == "brief":
        from review_brief import build_brief
        return build_brief(read(root), args.item, args.role)
    with project_lock(root):
        if args.op == "init":
            require(not (root / STATE).exists(), "项目已经存在，请用 status 续做。")
            state = start(args)
            answer = summary(state)
        elif args.op == "bind-root":
            original = (root / STATE).read_bytes()
            state = resolve_state(root, original, legacy_from=args.legacy_from, workspace=args.workspace_root)
            answer = summary(state)
            backup_legacy(root, original)
        else:
            state = read(root)
            if args.op in ("submit", "review"):
                require(state.get("timing"), "旧档未记录时长。按本次目标用 timing 登记后，再提交或审核新版。")
                stamp = submit(state, args) if args.op == "submit" else review(state, args)
                rows = inspect(state)
                answer = {"project_id": state["project_id"], "item": args.item, "stamp": stamp,
                          "timing": timing_report(state, rows), **rows[args.item]}
            elif args.op == "choose":
                require(state["entry"] != "footage" and args.why.strip(), "拍法适用于原文／剧本，需实际选择依据。")
                if state["route"] != args.route or state.get("route_reason") != args.why.strip():
                    source = state["items"]["source"]
                    history = {"old_route": state["route"], "changed": now(), "source_stamp": source["stamp"]}
                    if state["route"] or set(state["items"]) - {"source"}:
                        from repair_approval import record_repair
                        history["repair_approval"] = record_repair(
                            state, args, item="source", action="choose", target=args.route)
                    state["history"].append(history)
                    source["stamp"] = uuid.uuid4().hex
                state["route"] = args.route
                state["route_reason"] = args.why.strip()
                answer = summary(state)
            elif args.op == "segments":
                if args.merge:
                    from repair_approval import record_repair
                    approval = record_repair(state, args, item="project", action="merge", target="+".join(args.merge))
                    merge_segments(state, args.merge, args.pilot_segment)
                    state["history"][-1]["repair_approval"] = approval
                else:
                    require(not any(key.startswith(("shots:", "sample:")) or key in ("roughcut", "final")
                                    for key in state["items"]), "已有分段产物，须保留其段号和交接关系。")
                    pilot = args.pilot_segment or args.segments[0]
                    check_segments(args.segments, pilot)
                    state.update(segments=args.segments, pilot_segment=pilot)
                    if state.get("timing"):
                        old = state["timing"]["segment_plan_seconds"]
                        state["timing"]["segment_plan_seconds"] = {s: old[s] for s in args.segments if s in old}
                answer = summary(state)
            elif args.op == "quality":
                require(state["entry"] != "footage", "已有实片直接采用源文件。")
                value = resolution(args.source_resolution)
                if value != state.get("generation_resolution", DEFAULT_SOURCE_RESOLUTION):
                    history = {"changed": now(), "previous_generation_resolution": state.get("generation_resolution")}
                    if set(state["items"]) - {"source"}:
                        from repair_approval import record_repair
                        history["repair_approval"] = record_repair(
                            state, args, item="project", action="quality", target=value)
                    state["history"].append(history)
                    state["generation_resolution"] = value
                answer = summary(state)
            elif args.op == "timing":
                update_timing(state, args)
                answer = summary(state)
            else:
                require(GOALS.index(args.goal) >= GOALS.index(state["goal"]),
                        "extend 只用于已获授权的终点扩展。")
                if args.pilot_segment and args.pilot_segment != state["pilot_segment"] and any(
                        key.startswith("sample:") for key in state["items"]):
                    from repair_approval import record_repair
                    approval = record_repair(state, args, item="project", action="change-trial",
                                             target=args.pilot_segment)
                    state["history"].append({"changed": now(), "repair_approval": approval})
                if args.pilot_segment:
                    require(args.pilot_segment in state["segments"], "试跑段不在项目中。")
                    state["pilot_segment"] = args.pilot_segment
                if state["goal"] != args.goal and args.goal in ("draft", "final"):
                    state["require_hd_for_delivery"] = True
                state["goal"] = args.goal
                answer = summary(state)
        save(root, state)
        return answer


if __name__ == "__main__":
    try:
        print(json.dumps(run(cli().parse_args()), ensure_ascii=False, indent=2))
    except (ValueError, OSError, KeyError, ImportError, subprocess.SubprocessError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(2)
