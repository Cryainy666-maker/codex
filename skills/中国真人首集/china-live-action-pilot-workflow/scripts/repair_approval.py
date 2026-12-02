"""Bind a user-approved repair to the exact project, original version and action."""

import hashlib
import json
from pathlib import Path


def project_stamp(state):
    baseline = {key: state.get(key) for key in (
        "route", "route_reason", "segments", "pilot_segment", "timing", "generation_resolution", "goal")}
    baseline["items"] = {key: row["stamp"] for key, row in state["items"].items()}
    return hashlib.sha256(json.dumps(baseline, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def repair_check(state, *, item, action, target, approval):
    record = state["items"].get(item)
    if item != "project" and not record:
        raise ValueError(f"返修对象尚未登记：{item}。先只读核对该项目及实际版本。")
    stamp = record["stamp"] if item != "project" else project_stamp(state)
    expected = dict(project_id=state["project_id"], item=item, stamp=stamp, action=action, target=target)
    message = (f"待用户批准：{item} 版本 {stamp}，{action} {target}。"
               "请先告知问题、拟修范围及是否重跑和预计点数，登记用户明确同意的原消息。")
    if approval is None:
        raise ValueError(message)
    raw = Path(approval).read_bytes()
    data = json.loads(raw.decode("utf-8-sig"))
    source = data.get("user_message", {}) if isinstance(data, dict) else {}
    if (not isinstance(source, dict)
            or not all(isinstance(source.get(key), str) and source[key].strip() for key in ("ref", "quote"))
            or data.get("schema") != "china-pilot/repair-approval/1" or data.get("decision") != "approved"):
        raise ValueError(message + " 批准记录缺用户原消息、明确同意或当前签审格式。")
    scopes = data.get("scopes")
    matches = [row for row in scopes if isinstance(row, dict)
               and all(row.get(key) == value for key, value in expected.items())] if isinstance(scopes, list) else []
    if len(matches) != 1 or not all(isinstance(matches[0].get(key), str) and matches[0][key].strip()
                                    for key in ("issue", "scope")):
        raise ValueError(message + " 批准记录的项目、版本、条目、动作或目标不匹配。")
    return {**matches[0], "user_message": source, "approval_sha256": hashlib.sha256(raw).hexdigest()}


def record_repair(state, args, *, item, action, target):
    return repair_check(state, item=item, action=action, target=target,
                        approval=getattr(args, "repair_approval", None))
