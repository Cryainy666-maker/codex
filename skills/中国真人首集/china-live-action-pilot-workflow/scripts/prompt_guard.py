"""中国真人原片投喂稿的固定字幕约束。只在指定 fill apply 时委托专业工具写目标卡。"""

import argparse
from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import sys

from live_action_text import (BOUND_VOICE, COLS, COLUMN_FIELD, DIALOGUE_WINDOW, FOOTER, HEAD, HEADER_FIELD,
                              QUOTE, SEG, SHOT, SHOT_REVIEW_SECONDS, SOURCE_TEXT_TAIL, SPAN, VOICE_CLOCK,
                              analyze_segment, audit_episode, decimal, fields, silence_scope, speaker_for,
                              speech_events, speech_rate_report, voice_table)

FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def require(test, message):
    if not test:
        raise ValueError(message)


def guard(text, *, legacy_voices=False, shot_dialogue=False, silence=None, batch_timing=False):
    require(not any(FENCE.match(line) for line in text.splitlines()), "单段投喂正文里不能夹带 Markdown 代码围栏。")
    analyze_segment(text, legacy_voices=legacy_voices, shot_dialogue=shot_dialogue, silence=silence,
                    batch_timing=batch_timing)
    return text


def check_shot_timing(part, *, legacy_voices=False, historical=False):
    return len(analyze_segment(part, legacy_voices=legacy_voices, shot_timing=True,
                               historical_timing=historical)["shots"])


IMAGE_CODE = re.compile(r"(?<![A-Za-z0-9_-])(?:[CPS]\d+|(?i:image|scene|prop|character)(?:[A-Z]|\d)[A-Za-z0-9_-]*)(?![A-Za-z0-9_-])")


def contains_code(text, code):
    return re.search(r"(?<![A-Za-z0-9_-])" + re.escape(code) + r"(?![A-Za-z0-9_-])", text)


def check_shot_assets(source, expectations, assets=None):
    """Compare the independent shot list with the visual columns, never the dialogue."""
    record = analyze_segment(source)
    segment = record["segment"]
    need_rows = expectations.get(segment) if isinstance(expectations, dict) else None
    require(isinstance(need_rows, dict), f"{segment}段缺逐镜用图清单。")
    required_shots = {f'{shot["number"]:02}' for shot in record["shots"]}
    head_only = need_rows.get("_仅段首", {})
    require(isinstance(head_only, dict) and all(isinstance(v, str) and v.strip() for v in head_only.values()),
            f"{segment}段仅段首使用的角色或道具图须按码说明依据。")
    require(set(need_rows) - {"_仅段首"} == required_shots, f"{segment}段镜号须与稿件逐镜相符，包括无引用的空镜。")
    if assets is None:
        in_segment = {c for c in IMAGE_CODE.findall(source)
                      if not c.startswith("S") and not c.lower().startswith("scene")}
        # A generic image alias can denote the global scene in an untyped local draft.
        scene_header = re.search(r"(?ms)^\s*场景\s*[:：](.*?)^\s*道具\s*[:：]", "\n".join(source.splitlines()))
        scene_text = scene_header[1] if scene_header else ""
        scene_aliases = {c for c in IMAGE_CODE.findall(scene_text) if c.lower().startswith("image")}
        shot_codes = in_segment - scene_aliases
    else:
        in_segment = {c for c, a in assets.items() if a.get("kind") == "image" and a.get("asset_type") in (1, 3)
                      and contains_code(source, c)}
        shot_codes = in_segment
    names = {}
    for code in in_segment:
        name = (assets or {}).get(code, {}).get("asset_name")
        if name:
            names.setdefault(name, []).append(code)
    used = set()
    for shot in record["shots"]:
        number = f'{shot["number"]:02}'
        lanes = need_rows[number]
        require(isinstance(lanes, dict) and set(lanes) <= set(shot["visual"]),
                f"{segment}段分镜{number}只核视觉栏，不能用声主或对白里的姓名充作引用。")
        assigned = set()
        for lane, codes in lanes.items():
            require(isinstance(codes, list) and all(isinstance(code, str) and
                    re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", code) for code in codes),
                    f"{segment}段分镜{number} {lane}的图片码须为列表。")
            for code in codes:
                location = f"{segment}段分镜{number} {lane}"
                if assets is not None:
                    require(assets.get(code, {}).get("kind") == "image", f"{location} 缺真实图片映射 {code}。")
                require(contains_code(shot["visual"][lane], code), f"{location} 应使用 {code}，请核裸名、动作主体和道具。")
                assigned.add(code)
        used.update(assigned)
        for code in sorted(shot_codes - assigned):
            for lane, value in shot["visual"].items():
                require(not contains_code(value, code), f"{segment}段分镜{number} {lane}出现本镜未安排的图片码 {code}。")
        for name, codes in names.items():
            for lane, value in shot["visual"].items():
                if name in value:
                    require(any(contains_code(value, c) for c in codes),
                            f"{segment}段分镜{number} {lane}中「{name}」缺本镜对应的图片引用。")
    require(set(head_only) <= in_segment and not (set(head_only) & used), f"{segment}段仅段首依据与实际用图冲突。")
    missing = in_segment - used - set(head_only)
    require(not missing, f"{segment}段角色或道具未分配到镜内，确仅段首用图须注明依据：" + "、".join(sorted(missing)))


def blocks(path):
    path = Path(path)
    require(path.suffix.lower() in (".txt", ".md"), "请提供当前采用的单段纯文本，或含 text 复制块的 Markdown。")
    text = path.read_text(encoding="utf-8-sig")
    require("\x00" not in text and text.strip(), "复制段文件为空或不是纯文本。")
    if path.suffix.lower() == ".txt" or not any(FENCE.match(line) for line in text.splitlines()):
        return [text]
    found, current, fence = [], None, ""
    for line in text.splitlines(keepends=True):
        marker = FENCE.match(line.rstrip("\n"))
        if current is not None:
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                found.append("".join(current))
                current = None
            else:
                current.append(line)
        elif marker:
            require(marker[2].strip().lower() in ("", "text", "txt", "plaintext"), "原片复制稿含非纯文本代码块。")
            current, fence = [], marker[1]
    require(current is None and found, "请核对 Markdown 复制块的起止标记。")
    return found


def single(path):
    parts = blocks(path)
    require(len(parts) == 1, "每个 shots 段或平台卡只接一块完整原片提示词。")
    return parts[0]


# Strict format for the actual artifact presented to the user. Historic analysis
# and native platform readback continue to use the existing parser.
DELIVERY_CODE = re.compile(r"(?:Audio|V)[0-9]+")
DELIVERY_CLOCK = r"\d+(?:\.\d{1,2})?"
DELIVERY_HEADING = re.compile(rf"第1集 \S+段 {DELIVERY_CLOCK}秒")
DELIVERY_SHOT = re.compile(rf"分镜\d{{2,}} {DELIVERY_CLOCK}—{DELIVERY_CLOCK}秒")
EXTRA_FIELD = re.compile(r"^(?:[\w]+(?:[ \t·/／-][\w]+)*|[【\[].+?[】\]])\s*[:：]")
VOICE_ORIGINS = r"画外现场对白|现场对白|画外对白|门外对白|电话对白|电话来声|有声自言自语|内心OS|内心独白|内心声"
VOICE_ORIGIN = re.compile(rf"^(?:[（(](?:{VOICE_ORIGINS})[）)]|(?:{VOICE_ORIGINS})[，,：:])\s*", re.I)
STATUS_NOTE = re.compile(r"[（(【\[]\s*(?:本地[，,、 ]+)?(?:待绑定|未绑定|待选|待试听|待采用|音频代号待绑定|候选状态)(?=[，,、 \t）)】\]])")
CORRECT_COLUMNS = ("出场角色", "群像参考", "场景", "道具", "音频")


def final_copy_layout(part, opening):
    lines = [line for line in part.splitlines() if line.strip()]
    require(len(lines) > 3 and DELIVERY_HEADING.fullmatch(lines[0]),
            "正式段首用「第1集 A段 29.8秒」，保留本段实际总时长。")
    segment = SEG.fullmatch(lines[0])[1]
    require(lines[1] == opening and lines[-2:] == [SOURCE_TEXT_TAIL, FOOTER],
            segment + "段统一开场及两条段尾须逐字取正式模板。")
    starts = [(i, match) for i, line in enumerate(lines) if (match := SHOT.fullmatch(line.strip()))]
    require(starts and all(DELIVERY_SHOT.fullmatch(lines[i]) for i, _ in starts),
            segment + "段镜标题须沿正式分镜号与起止秒格式，秒数最多两位小数。")
    header_lines = lines[2:starts[0][0]]
    current = None
    for line in header_lines:
        match = HEADER_FIELD.fullmatch(line)
        if match:
            current = match[1]
        else:
            require(current in CORRECT_COLUMNS and not EXTRA_FIELD.match(line.strip()),
                    segment + "段首有额外字段或说明：" + line.strip())
    head = fields(header_lines, HEADER_FIELD, HEAD, segment + "段首")
    require(not any(STATUS_NOTE.search(QUOTE.sub("", value)) for value in head.values()),
            segment + "段首含内部音频状态。将采用、试听、绑定记录留在复制块外。")
    voices = voice_table(head["音频"], False)
    require(all(DELIVERY_CODE.fullmatch(code) for code in voices.values()),
            segment + "段首音频只写「角色｜项目音频代号」，已有项目代号沿用，状态留在交接。")
    stops = [i for i, _ in starts[1:]] + [len(lines) - 2]
    shots, cues, onsets = {}, 0, 0
    for (i, match), stop in zip(starts, stops, strict=True):
        number = int(match[1])
        location = f"{segment}段分镜{number:02}"
        for line in lines[i + 1:stop]:
            if not COLUMN_FIELD.fullmatch(line.strip()):
                require(not EXTRA_FIELD.match(line.strip()), location + "有额外字段：" + line.strip())
        columns = fields(lines[i + 1:stop], COLUMN_FIELD, COLS, location)
        shots[number] = "\n".join(lines[i:stop])
        for lane in ("对白", "独白"):
            for event in speech_events(columns[lane]):
                if event.rstrip("。") == "无":
                    continue
                attribution = QUOTE.split(event, maxsplit=1)[0]
                clock = DIALOGUE_WINDOW.match(attribution)
                require(clock and not re.search(r"\.\d{3,}", clock[0]),
                        location + lane + "须用正式起声或续声时窗，最多两位小数。")
                role = speaker_for(event, voices)
                cue = VOICE_CLOCK.sub("", attribution, count=1)
                cue = VOICE_ORIGIN.sub("", cue, count=1)
                reference = role + "｜" + voices[role]
                require(re.match(re.escape(reference) + r"(?=$|[\s（(，,：:。])", cue) and
                        not STATUS_NOTE.search(attribution),
                        location + lane + "须按段首写「" + reference + "」，不附状态或额外前缀。")
                cues += 1
                onsets += bool(QUOTE.search(event))
    return {"segment": segment, "shots": shots, "voice_cues": cues, "lines": onsets}


def final_copy_identity(path, *, skill=None, parts=None, raw=None):
    from prompt_review import current_prompt_skill
    path = Path(path).resolve()
    raw = path.read_bytes() if raw is None else raw
    parts = blocks(path) if parts is None else parts
    require(path.read_bytes() == raw, "检查时最终交件已改变，请重新读取。")
    skill = skill or current_prompt_skill()
    gate = hashlib.sha256()
    for name in ("prompt_guard.py", "live_action_text.py", "prompt_review.py"):
        gate.update(Path(__file__).with_name(name).read_bytes())
    return {"path": str(path), "sha256": hashlib.sha256(raw).hexdigest(),
            "template_fingerprint": skill["fingerprint"], "validator_sha256": gate.hexdigest(),
            "block_sha256": [hashlib.sha256(part.encode("utf-8")).hexdigest() for part in parts]}


def final_copy_record(path, *, ledger=None, silence=None, segments=None, reviews=(), author=None,
                      signed_review=False):
    from pilot import writing_template
    from prompt_review import current_prompt_skill, review_delivery_cuts
    path = Path(path).resolve()
    raw = path.read_bytes()
    parts = blocks(path)
    skill = current_prompt_skill()
    opening = writing_template(skill)["UNIFIED_OPENING"]
    layouts = [final_copy_layout(part, opening) for part in parts]
    identity = final_copy_identity(path, skill=skill, parts=parts, raw=raw)
    report = audit_episode(parts, segments=segments, ledger=ledger, shot_dialogue=True, silence=silence,
                           signed_review=signed_review)
    checked = {"copy_identity": identity, "skill_version": skill["version"],
               "shots_checked": sum(len(row["shots"]) for row in layouts),
               "voice_cues": sum(row["voice_cues"] for row in layouts),
               "original_lines": sum(row["lines"] for row in layouts)}
    if not reviews:
        return {**report, **checked, "delivery_status": "format_checked"}
    require(isinstance(author, str) and author.strip(), "正式交付须提供实际编写人及独立回执。")
    by_segment = {row["segment"]: row["shots"] for row in layouts}
    reviewers, roles = {author.strip().casefold()}, {}
    for review_path in reviews:
        receipt = json.loads(Path(review_path).read_text(encoding="utf-8-sig"))
        role, reviewer = receipt.get("role"), receipt.get("reviewer")
        require(receipt.get("schema") == "china-pilot/copy-review/2"
                and receipt.get("decision") == "pass" and receipt.get("copy_identity") == identity,
                "独立通过票与最终附件、复制块、模板或检查器指纹不符。")
        require(role in ("story", "continuity") and role not in roles and isinstance(reviewer, str)
                and reviewer.strip() and reviewer.strip().casefold() not in reviewers,
                "故事及连续性须由两名与作者不同的独立审阅者分别签回执。")
        covered = set()
        for row in receipt.get("observations", []):
            segment, shot, quote, observation = (row.get(key) for key in ("segment", "shot", "quote", "observation"))
            actual = by_segment.get(segment, {}).get(shot, "")
            require(isinstance(quote, str) and quote.strip() and quote in actual and isinstance(observation, str)
                    and len(observation.strip()) >= 6, "独立回执须引用最终正文中的实际镜头并记录具体观察。")
            covered.add(segment)
        require(covered == set(by_segment), "独立回执须覆盖最终交件的每个复制段。")
        if role == "continuity":
            review_delivery_cuts([(row["segment"], part) for row, part in zip(layouts, parts)], receipt, skill)
        reviewers.add(reviewer.strip().casefold())
        roles[role] = reviewer
    require(set(roles) == {"story", "continuity"}, "须收齐故事、连续性两岗对同一最终正文的回执。")
    return {**report, **checked, "delivery_status": "approved", "reviewers": roles}


def verify_post_notes(path, ledger):
    """Cross-check explicit out-of-block post-voice rows against the plan ledger."""
    path = Path(path)
    if path.suffix.lower() != ".md":
        return
    segment = None
    fence = ""
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        marker = FENCE.match(raw)
        if marker:
            if not fence:
                fence = marker[1]
            elif marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
            continue
        if fence:
            head = SEG.fullmatch(raw.strip())
            if head:
                segment = head[1]
            continue
        note = re.fullmatch(r"(?:[-*]\s+)?([^｜|]+?)独白[（(]后配[）)]\s*[｜|]([^｜|]+)[｜|](.+)",
                            raw.strip().strip("`"))
        if not note:
            continue
        speaker, placement, line = (s.strip() for s in note.groups())
        interval = re.search(SPAN, placement)
        line = line.strip("“”「」")
        require(segment and speaker and interval and line, "块外后配行缺声主、原句或可核段内时间窗。")
        expected = (segment, speaker, line, decimal(interval[1], "后配起点"), decimal(interval[2], "后配终点"))
        rows = (ledger or {}).get("intervals", [])
        require(any(r.get("mode") == "post" and
                    (r.get("segment"), r.get("speaker"), r.get("line"), decimal(r.get("start"), "起点"),
                     decimal(r.get("end"), "终点")) == expected for r in rows),
                f"{segment}段{speaker}的块外后配原句或落点未登记在计划声窗表。")


def prepare(path, destination, silence=None):
    source = single(path)
    if SOURCE_TEXT_TAIL not in source:
        without_footer = source.rstrip("\n").removesuffix(FOOTER).rstrip("\n")
        source = without_footer + "\n" + SOURCE_TEXT_TAIL + ("\n" + FOOTER + "\n" if FOOTER in source else "\n")
    if FOOTER not in source:
        source = source.rstrip("\n") + "\n" + FOOTER + "\n"
    guard(source, shot_dialogue=True, silence=silence)
    with Path(destination).open("x", encoding="utf-8", newline="\n") as output:
        output.write(source)
    return str(Path(destination).resolve())


def operator(skills_root):
    script = skills_root / "jumeng-storyboard-operator/scripts/batch_fill.py"
    require(script.is_file(), "请在已装剧梦分镜技能的机器执行平台交接，或指定 --skills-root。")
    spec = importlib.util.spec_from_file_location("pilot_jumeng_batch", script)
    module = importlib.util.module_from_spec(spec)
    old_path = sys.path.copy()
    try:
        sys.path.insert(0, str(script.parent))
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = old_path

    class PilotMentions(module.Mentions):
        def handle_starttag(self, tag, attrs):
            if tag == "span":
                # Dreama's prop assembler can spell a native mention as a valueless attribute.
                attrs = [("data-node-type", "inline-mention")
                         if attr == ("data-node-type-inline-mention", None) else attr
                         for attr in attrs]
            super().handle_starttag(tag, attrs)

    module.Mentions = PilotMentions
    return module


def check_bound_voices(source, matches, assets):
    matched = {match.group() for match in matches}
    for role, voice in analyze_segment(source)["voices"].items():
        if BOUND_VOICE.fullmatch(voice):
            asset = assets.get(voice, {})
            require(voice in matched and asset.get("kind") == "audio" and asset.get("recovery_url"),
                    f"{role}的原生音色缺真实可回读映射：{voice}")


def verify_saved(batch, manifest, report, *, ledger=None, complete=False, shot_assets=None, shot_dialogue=False, silence=None):
    require(report.get("schema_version") == 1 and report.get("project_id") == manifest["project_id"]
            and report.get("batch_id") == manifest["batch_id"], "剧梦回读与本批次、目标项目不符。")
    rows = {row["key"]: row for row in report["cards"]}
    require(len(rows) == len(report["cards"]), "剧梦回读含重复卡号。")
    checked, parts = [], []
    for target in manifest["cards"]:
        key = f"{target['series_id']}:{target['storyboard_id']}"
        row = rows.get(key, {})
        require(row.get("name") == target["name"] and row.get("status") in ("saved", "unchanged"),
                "缺少目标卡成功保存或原样回读的证据：" + key)
        source, matches, cues = batch.prepared_source(target, manifest["assets"], readback=True)
        guard(source, shot_dialogue=shot_dialogue, silence=silence, batch_timing=True)
        check_bound_voices(source, matches, manifest["assets"])
        if shot_assets is not None:
            check_shot_assets(source, shot_assets, manifest["assets"])
        parts.append(source)
        digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
        require(row.get("source_sha256") == digest, "本段采用正文已经改变：" + key)
        snapshot = row["after" if row["status"] == "saved" else "before"]["fields"]
        prompt = snapshot["videoPrompt"]
        workspace = json.loads(snapshot["extraJson"])["workspaces"]["omni"]
        require(isinstance(prompt, str) and prompt == workspace["prompt"], "已保存视频正文与实际工作区提示词不一致：" + key)
        actual = report["resolved_assets"]
        for code in dict.fromkeys(match.group() for match in matches):
            spec = manifest["assets"][code]
            props = actual[code]["props"]
            if spec["kind"] == "image":
                require(props.get("fileType") == 1 and props.get("materialId") == spec["image_id"]
                        and props.get("materialType") == spec["asset_type"], "回读原生图片身份与采用清单不符：" + code)
                # batch.audit below verifies this entire reference against the saved card.
                ref = actual[code]["reference"]
                require(ref.get("fileType") == 1 and ref.get("materialId") == spec["image_id"]
                        and ref.get("materialType") == spec["asset_type"]
                        and ref.get("sourceMaterialId") == spec["asset_id"]
                        and ref.get("sourceMaterialType") == spec["asset_type"],
                        "回读卡级图片或父资产身份与采用清单不符：" + code)
            elif spec.get("recovery_url"):
                require(props.get("fileType") == 3 and props.get("url") == spec["recovery_url"],
                        "回读原生声音身份与已确认映射不符：" + code)
        require(prompt == batch.render(source, matches, actual), "平台有效提示词没有完整保留采用正文、固定末行及原生节点：" + key)
        audit = batch.audit(source, matches, prompt, actual, workspace["referenceAssets"], cues)
        # Native reference nodes replace text codes. The exact source and its
        # audited native rendering above retain the complete authoring contract.
        checked.append({"card": key, "source_sha256": digest, "native_nodes": len(audit["nodes"]),
                        "expected_shot_assets_checked": shot_assets is not None})
    require(checked, "批次缺少需要验证的目标卡。")
    episode = audit_episode(parts, ledger=ledger, complete=complete, shot_dialogue=shot_dialogue, silence=silence)
    for result, segment in zip(checked, episode["segments"]):
        result["performance_holds"] = [hold for hold in episode["performance_holds"] if hold["segment"] == segment]
    return checked


def fill(batch, manifest, args):
    original = batch.prepared_source
    frozen = {}
    shot_assets = load_shot_assets(args) if args else None
    silence = read_silence(args, manifest)
    require(shot_assets is not None or not any(a.get("kind") == "image" for a in manifest["assets"].values()),
            "真人图片代填须附 --shot-assets 逐镜用图清单。")

    def guarded(target, *params, **kwargs):
        result = original(target, *params, **kwargs)
        guard(result[0], shot_dialogue=True, silence=silence, batch_timing=True)
        check_bound_voices(result[0], result[1], manifest["assets"])
        if shot_assets is not None:
            check_shot_assets(result[0], shot_assets, manifest["assets"])
        key = (target["series_id"], target["storyboard_id"])
        require(frozen.setdefault(key, result[0]) == result[0], "通过整批检查后采用正文发生改动，请按本次材料重核。")
        return result

    parts = [guarded(target, manifest["assets"])[0] for target in manifest["cards"]]
    ledger = read_ledger(args) if args else None
    complete = bool(args and args.episode)
    episode = audit_episode(parts, ledger=ledger, complete=complete, shot_dialogue=True, silence=silence)
    original_backend = batch.Backend if args.phase == "apply" else None
    approved_cards = {}
    if original_backend:
        from pilot import inspect, read
        from repair_approval import repair_check

        pilot_project = getattr(args, "pilot_project", None)
        require(pilot_project, "剧梦填报须指定 --pilot-project，先核准项目、段号、正式稿及既有卡的返修批准。")
        context = None
        original_extra, original_audio = batch.extra_for, batch.resolve_audio

        class ApprovalBackend:
            def __init__(self, *args):
                self.backend = original_backend(*args)

            def __getattr__(self, name):
                return getattr(self.backend, name)

            def card(self, project, target):
                nonlocal context
                current = self.backend.card(project, target)
                context = project, target, current
                return current

        def check_mutation():
            try:
                project, target, current = context
                source = frozen[(target["series_id"], target["storyboard_id"])]
                segment = SEG.fullmatch(source.splitlines()[0].strip())[1]
                item = "shots:" + segment
                state = read(pilot_project.resolve())
                record = state["items"].get(item)
                require(record and inspect(state)[item]["state"] == "approved",
                        "待核本项目当前正式分镜审查。")
                ref = record["files"][0]
                path = Path(ref["path"])
                require(hashlib.sha256(path.read_bytes()).hexdigest() == ref.get("sha256") and single(path) == source,
                        "实际分镜与已登记版本、指纹或本次代填正文不符，请只读复核。")
                card_id = f"{project}:{target['series_id']}:{target['storyboard_id']}"
                extra = json.loads(current.get("extraJson") or "{}")
                workspace = extra.get("workspaces", {}).get("omni", {})
                existing = current.get("videoPrompt") or workspace.get("prompt") or workspace.get("referenceAssets")
                if (existing or record.get("repair_approval") or "sample:" + segment in state["items"]
                        or card_id in getattr(args, "repair_card", ())):
                    approved = repair_check(state, item=item, action="platform-write", target=card_id,
                                            approval=getattr(args, "repair_approval", None))
                    require(approved.get("platform_before_sha256") == batch.fingerprint(current),
                            "实际剧梦卡版本与用户批准的写前版本不同，请只读重新核对。")
                    approved_cards[card_id] = approved
            except (ValueError, OSError, KeyError, TypeError, AttributeError) as error:
                raise batch.BatchError(str(error)) from error

        def checked_extra(raw, prompt, references):
            proposed = original_extra(raw, prompt, references)
            current = context[2]
            if not batch.matches_payload(current, {"videoPrompt": prompt, "extraJson": proposed}):
                check_mutation()
            return proposed

        def checked_audio(code, spec, state, backend, ffprobe, apply):
            if apply and not (state.data["assets"].get(code, {}).get("url") or spec.get("recovery_url")):
                check_mutation()
            return original_audio(code, spec, state, backend, ffprobe, apply)

        batch.Backend, batch.extra_for, batch.resolve_audio = ApprovalBackend, checked_extra, checked_audio
    batch.prepared_source = guarded
    try:
        options = [args.phase, "--manifest", str(args.manifest)]
        for name in ("state_dir", "cli", "ffprobe", "credentials_file"):
            value = getattr(args, name)
            if value:
                options.extend(["--" + name.replace("_", "-"), str(value)])
        if args.yes:
            options.append("--yes")
        summary = io.StringIO()
        with redirect_stdout(summary):
            status = batch.main(options)
        if status:
            print(summary.getvalue(), end="")
            return status
        if args.phase == "plan":
            result = json.loads(summary.getvalue())
            result["performance_holds"] = episode["performance_holds"]
            print(json.dumps(result, ensure_ascii=False))
            return 0
        directory = args.state_dir or args.manifest.resolve().parent / "剧梦批处理" / manifest["batch_id"]
        checked = verify_saved(batch, manifest, batch.read_json(directory / "report.json"), ledger=ledger,
                               complete=complete, shot_assets=shot_assets, shot_dialogue=True, silence=silence)
        result = json.loads(summary.getvalue())
        result["saved_prompts_verified"] = checked
        if approved_cards:
            result["repair_approvals"] = approved_cards
        print(json.dumps(result, ensure_ascii=False))
        return 0
    finally:
        batch.prepared_source = original
        if original_backend:
            batch.Backend, batch.extra_for, batch.resolve_audio = original_backend, original_extra, original_audio


def read_silence(args, manifest=None):
    path = getattr(args, "silence", None)
    if not path:
        return {}
    receipt = json.loads(path.read_text(encoding="utf-8-sig"))
    scope = silence_scope(receipt)
    if manifest is not None:
        platform = receipt.get("platform")
        require(isinstance(platform, dict) and type(platform.get("project_id")) is int
                and type(platform.get("series_id")) is int
                and manifest["project_id"] == platform["project_id"]
                and all(card["series_id"] == platform["series_id"] for card in manifest["cards"]),
                "默戏依据缺本批剧梦项目及剧集对应，或身份不符。")
    return scope


def read_ledger(args):
    return json.loads(args.ledger.read_text(encoding="utf-8-sig")) if args.ledger else None


def load_shot_assets(args):
    path = getattr(args, "shot_assets", None)
    if path is None:
        return None
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    require(isinstance(data, dict), "逐镜素材文件须按段号、两位镜号、视觉栏目列出需要的图片码。")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("line")
    delivery = sub.add_parser("delivery", help="检查最终交件中的每一份复制正文，并按双岗回执放行")
    delivery.add_argument("--file", required=True, type=Path)
    delivery.add_argument("--ledger", type=Path)
    delivery.add_argument("--silence", type=Path)
    delivery.add_argument("--review", action="append", type=Path, default=[])
    delivery.add_argument("--author")
    pace = sub.add_parser("pace", help="按5.5发音单位/秒复核整句计划声窗")
    pace.add_argument("--file", required=True, type=Path)
    check = sub.add_parser("check")
    check.add_argument("--file", required=True, type=Path)
    check.add_argument("--legacy-voices", action="store_true", help="只读核旧稿的文字音色占位格式")
    check.add_argument("--legacy-shot-dialogue-read-only", action="store_true", help="只读回查采用旧逐镜对白规则的历史稿")
    check.add_argument("--shot-timing", action="store_true", help="核新真人稿的单镜时码及超出常规时长的留镜落点")
    check.add_argument("--export", type=Path, help="实测账表对应的首集导出文件")
    check.add_argument("--planned-ledger", type=Path, help="有后配心声时提供采用稿原计划供实测回指")
    prep = sub.add_parser("prepare")
    prep.add_argument("--file", required=True, type=Path)
    prep.add_argument("--out", required=True, type=Path)
    saved = sub.add_parser("saved")
    saved.add_argument("--report", required=True, type=Path)
    saved.add_argument("--legacy-assets-read-only", action="store_true", help="旧报告没有应引用清单，只核历史保存状态。")
    execute = sub.add_parser("fill")
    execute.add_argument("phase", choices=("plan", "check", "apply"))
    for name in ("state-dir", "cli", "ffprobe", "credentials-file"):
        execute.add_argument("--" + name, type=Path)
    execute.add_argument("--yes", action="store_true")
    execute.add_argument("--pilot-project", type=Path, help="返修对应的真人首集项目状态目录")
    execute.add_argument("--repair-card", action="append", default=[], help="返修卡的实际项目ID:剧集ID:卡ID，可重复")
    execute.add_argument("--repair-approval", type=Path, help="同版同卡用户明确批准记录")
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    for cmd in (saved, execute):
        cmd.add_argument("--manifest", required=True, type=Path)
        cmd.add_argument("--skills-root", type=Path, default=home / "skills")
    for cmd in (check, saved, execute):
        cmd.add_argument("--shot-assets", type=Path, help="导演和资产岗冻结的逐段逐镜视觉用图清单 JSON")
        cmd.add_argument("--ledger", type=Path, help="复制块外的独白声窗 JSON")
        cmd.add_argument("--episode", action="store_true", help="本批为完整首集，核整集独白占比")
    for cmd in (check, prep, saved, execute):
        cmd.add_argument("--silence", type=Path, help="已采用的本版必要默戏范围 JSON")
    args = parser.parse_args()
    if args.command == "line":
        print(FOOTER)
    elif args.command == "delivery":
        print(json.dumps(final_copy_record(args.file, ledger=read_ledger(args), silence=read_silence(args),
                                           reviews=args.review, author=args.author), ensure_ascii=False))
    elif args.command == "prepare":
        print(prepare(args.file, args.out, read_silence(args)))
    elif args.command == "pace":
        records = [analyze_segment(part) for part in blocks(args.file)]
        print(json.dumps(speech_rate_report(records), ensure_ascii=False))
    elif args.command == "check":
        parts = blocks(args.file)
        shot_assets = load_shot_assets(args)
        silence = read_silence(args)
        checked_shots = 0
        legacy_shot_dialogue = args.legacy_voices or args.legacy_shot_dialogue_read_only
        for part in parts:
            if args.shot_timing:
                if legacy_shot_dialogue:
                    checked_shots += check_shot_timing(part, legacy_voices=args.legacy_voices, historical=True)
                else:
                    checked_shots += len(analyze_segment(part)["shots"])
            if shot_assets is not None:
                check_shot_assets(part, shot_assets)
        ledger = read_ledger(args)
        measured = None
        if args.export:
            from pilot import file_ref, video_stream
            require(isinstance(ledger, dict) and ledger.get("export_sha256") == file_ref(args.export)["sha256"],
                    "实测独白账本 export_sha256 必须对应本次导出的实际文件。")
            measured = video_stream(args.export)["duration_us"] / 1_000_000
        if args.episode and not args.export:
            verify_post_notes(args.file, ledger)
        planned = json.loads(args.planned_ledger.read_text(encoding="utf-8-sig")) if args.planned_ledger else None
        episode = audit_episode(parts, ledger=ledger, complete=args.episode, measured_duration_seconds=measured,
                                planned_ledger=planned, legacy_voices=args.legacy_voices,
                                shot_dialogue=not legacy_shot_dialogue, silence=silence)
        timing = {}
        if args.shot_timing:
            timing = {"shot_timing_checked": checked_shots, "shot_review_seconds": float(SHOT_REVIEW_SECONDS)}
            if not episode["performance_holds"]:
                timing["max_shot_seconds"] = float(SHOT_REVIEW_SECONDS)
        print(json.dumps({"verified_copy_blocks": len(parts), "legacy_voices_read_only": args.legacy_voices,
                          "shot_dialogue_checked": not legacy_shot_dialogue,
                          **timing, **episode}, ensure_ascii=False))
    else:
        batch = operator(args.skills_root)
        try:
            manifest = batch.load_manifest(args.manifest)
            if args.command == "fill":
                return fill(batch, manifest, args)
            archived = args.legacy_assets_read_only
            require(not (archived and args.shot_assets), "旧报告只读与当前逐镜用图复核分别执行。")
            require(archived or args.shot_assets or not any(a.get("kind") == "image" for a in manifest["assets"].values()),
                    "本版有图保存稿回读须附 --shot-assets；仅核旧报告用 --legacy-assets-read-only。")
            result = verify_saved(batch, manifest, batch.read_json(args.report), ledger=read_ledger(args),
                                  complete=args.episode, shot_assets=load_shot_assets(args), shot_dialogue=not archived,
                                  silence=read_silence(args, manifest))
            print(json.dumps({"historical_saved_prompts" if archived else "saved_prompts_verified": result}, ensure_ascii=False))
        except batch.BatchError as exc:
            raise ValueError(str(exc)) from exc
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, ImportError, OSError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(2)
