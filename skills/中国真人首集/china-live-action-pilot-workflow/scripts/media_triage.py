"""Check a source-backed media repair plan without editing or submitting media."""

import argparse
import hashlib
import json
from pathlib import Path

from live_action_text import decimal, union_seconds, wordless_pacing


def need(condition, message):
    if not condition:
        raise ValueError(message)


def notes(row, *keys):
    need(isinstance(row, dict) and all(isinstance(row.get(k), str) and row[k].strip() for k in keys),
         "缺少可复核字段：" + "、".join(keys))


def number(row, key):
    need(type(row.get(key)) in (str, int, float), f"{key} 须给实际数字。")
    return decimal(row[key], key)


def span(row, left, right, limit):
    start, end = number(row, left), number(row, right)
    need(0 <= start < end <= limit, f"{left}、{right} 超出有效时轴或区间为空。")
    return start, end


def items(plan, key):
    rows = plan.get(key)
    need(isinstance(rows, list) and rows and all(isinstance(r, dict) for r in rows),
         f"{key} 须给非空证据列表。")
    return rows


def planned_cut(plan):
    duration = number(plan, "duration")
    need(duration > 0, "模拟须使用整集正片预计时长。")
    sources = {}
    for source in items(plan, "sources"):
        notes(source, "id", "task", "ref", "basis")
        length = number(source, "duration")
        need(length > 0 and source["id"] not in sources, "来源须有唯一 ID 和真实可用时长。")
        sources[source["id"]] = length
    cursor = 0
    for clip in items(plan, "clips"):
        notes(clip, "source", "connection")
        need(clip["source"] in sources, "画面使用的源片尚未登记。")
        start, end = span(clip, "source_in", "source_out", sources[clip["source"]])
        need(number(clip, "timeline_in") == cursor, "按正片顺序列剪后画面，禁止空档或倒序叠放。")
        cursor += end - start
    need(cursor == duration, "剪后画面区间须覆盖全片，用实际剪后片长作分母。")
    notes(plan, "sound_join", "continuity")
    heard, thoughts = [], []
    for voice in items(plan, "voices"):
        notes(voice, "source", "track", "speaker", "line", "kind")
        need(voice["source"] in sources, "声轨须来自已核的源片或已采用的实际音轨。")
        need(voice["kind"] in ("dialogue", "monologue"), "有效声窗只登记可懂对白和已采用独白。")
        src = span(voice, "source_in", "source_out", sources[voice["source"]])
        mapped = span(voice, "start", "end", duration)
        need(src[1] - src[0] == mapped[1] - mapped[0], "声窗须映射真实源片时段，不得拉长填空。")
        (heard if voice["kind"] == "dialogue" else thoughts).append(mapped)
    retained = items(plan, "retain")
    for beat in retained:
        notes(beat, "kind", "required", "proof")
        need(beat["kind"] in ("dialogue", "information", "reaction", "action"),
             "保留项须定位对白、信息、反应或实际动作。")
        span(beat, "start", "end", duration)
    if plan["defect"] in ("wrong_side", "wrong_hand"):
        notes(plan, "original_side", "edited_side", "action_retained")
        need(any(beat["kind"] == "action" for beat in retained),
             "错侧别/错手剪救须定位保留下来的必要动作或实际替代。")
    if "in_frame_text" in plan:
        text = plan["in_frame_text"]
        notes(text, "original_text", "approved_source", "rights", "tracking", "perspective", "occlusion", "readability")
        span(text, "start", "end", duration)
        need(text.get("rights_checked") is True, "画面内补字须核合法可用来源。")
        need(text.get("replaces_missing_action_or_audio") is False,
             "画面内补字不能冒充缺失的动作、结果或必听的原声。")
    monologue = union_seconds(thoughts)
    need(5 * monologue <= duration, "模拟成片独白超过整集20%。")
    return {"basis": "planned_cut", "duration_seconds": float(duration),
            "monologue_ratio": float(monologue / duration),
            "wordless": wordless_pacing(heard + thoughts, duration, "模拟成片（含首尾、跨镜、段、场）")}


def confirmed_wordless(plan):
    notes(plan, "source_task", "viewed", "heard", "script_range", "prompt_range",
          "minimal_range", "previous_script_stamp")
    for key in ("paper_gap", "actual_gap"):
        gap = plan.get(key)
        notes(gap, "scope", "ref", "mapping")
        need(gap["scope"] in ("internal", "boundary", "head", "tail"), "明确区分段内、跨段、片头及片尾证据。")
        duration = number(gap, "duration")
        start, end = span(gap, "start", "end", duration)
        if gap["scope"] == "boundary":
            notes(gap, "left_source", "right_source")
        elif gap["scope"] == "head":
            need(start == 0, "片头空档从实际首帧开始。")
        elif gap["scope"] == "tail":
            need(end == duration, "片尾空档到实际末帧结束。")
        if key == "actual_gap":
            need(end - start > 2, "实际连续无词须超过 2.000 秒才进强制分支。")
    need(plan.get("actual_gap")["scope"] == plan.get("paper_gap")["scope"],
         "纸面和原片空档须对应同一段内、段界或首尾。")


def wordless_rewrite_ready(plan, state, rows, segment, current_fingerprint):
    script_key = "script" if state["entry"] == "novel" else "source"
    shots_key = "shots:" + segment
    old_stamps = {script_key: plan["previous_script_stamp"], shots_key: plan["adopted_version"]}
    for key, prior in old_stamps.items():
        current = state["items"].get(key)
        old = next((row["record"] for row in state["history"] if row.get("item") == key
                    and row.get("record", {}).get("stamp") == prior), None)
        need(current and old and current["stamp"] != prior and
             current["files"][0]["sha256"] != old["files"][0]["sha256"] and rows[key]["state"] == "approved",
             f"已确认空镜须重写 {key}，保留实际旧版并取得独立复审。")
    whole = state["items"].get("text", {})
    votes = whole.get("reviews", {})
    shot = state["items"][shots_key]
    segment_sources = whole.get("sound_audit", {}).get("segment_sources", [])
    need(rows.get("text", {}).get("state") == "approved"
         and whole.get("prompt_skill", {}).get("fingerprint") == current_fingerprint
         and any(row.get("segment") == segment and row.get("stamp") == shot["stamp"]
                 and row.get("sha256") == shot["files"][0]["sha256"] for row in segment_sources)
         and all(votes.get(role, {}).get("decision") == "pass" and votes[role].get("stamp") == whole["stamp"]
                 for role in ("story", "continuity")),
         "已确认空镜须有绑定新版段稿的整集故事岗、连续性岗独立通过票。")


def check_plan(plan):
    notes(plan, "project_id", "segment", "adopted_version", "defect", "location", "evidence", "disposition")
    need(plan.get("schema") == "china-pilot/media-triage/1", "不是当前原片处置回执。")
    status = plan["disposition"]
    if plan["defect"] == "confirmed_wordless" or status == "rebuild_wordless":
        need(plan["defect"] == "confirmed_wordless" and status == "rebuild_wordless",
             "已确认旧片空镜强制重写剧本与提示词并复审后重生，不能剪、补字或补声结案。")
        confirmed_wordless(plan)
        return {"disposition": status}
    if status == "edit":
        notes(plan, "source_task", "viewed", "heard")
        return {"disposition": status, **planned_cut(plan)}
    if status == "regenerate":
        notes(plan, "source_task", "viewed", "heard", "missing_essential", "alternatives_checked",
              "cannot_recover", "minimal_range", "locked_upstream")
    elif status in ("conditional", "needs_evidence"):
        notes(plan, "missing_evidence", "next_check")
    elif status == "no_media":
        notes(plan, "task_status", "next_check")
        need(plan["task_status"] in ("never_submitted", "failed"), "任务运行/未知时仍待查证。")
        if plan["task_status"] == "failed":
            notes(plan, "source_task")
    elif status == "upstream":
        notes(plan, "layer", "next_check")
        need(plan["layer"] in ("script", "prompt", "platform"), "上游来源须定位剧本、提示词或实际平台参数。")
    else:
        raise ValueError("原片处置分类无效。")
    return {"disposition": status}


def read_plan(path):
    need(path is not None, "缺少同版的原片处置回执 --media-plan。")
    raw = Path(path).read_bytes()
    plan = json.loads(raw.decode("utf-8-sig"))
    return plan, check_plan(plan), hashlib.sha256(raw).hexdigest()


def approved_plan(path, approval, project, segment, version, allowed):
    plan, result, digest = read_plan(path)
    needs_baseline = result["disposition"] == "rebuild_wordless"
    need((plan["project_id"], plan["segment"]) == (project, segment)
         and (needs_baseline or plan["adopted_version"] == version)
         and result["disposition"] in allowed and approval.get("media_plan_sha256") == digest,
         "处置回执、当前项目段/版、批准范围或批准的回执指纹不符。")
    return plan


def paid_quote(platform, approval, resolution):
    quote = platform.get("quote")
    need(isinstance(quote, dict), "缺当前单段真实报价和实际取证。")
    notes(quote, "observed_at", "evidence", "model", "duration_mode", "resolution")
    need(type(quote.get("points")) is int and quote["points"] >= 0 and
         type(quote.get("runs")) is int and quote["runs"] == 1,
         "需核当前单段单次真实报价，不能使用旧估点或空报价。")
    limit = approval.get("max_points")
    config = {k: quote[k] for k in ("model", "duration_mode", "resolution", "runs")}
    need((resolution is None or quote["resolution"] == resolution)
         and type(limit) is int and limit >= quote["points"] and approval.get("generation_config") == config,
         "当前报价或实际配置超出用户批准，暂缓该笔提交。")
    return quote


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", required=True, type=Path)
    args = parser.parse_args()
    try:
        _, result, digest = read_plan(args.file)
        print(json.dumps({**result, "media_plan_sha256": digest}, ensure_ascii=False, indent=2))
    except (ValueError, OSError) as error:
        parser.exit(2, str(error) + "\n")
