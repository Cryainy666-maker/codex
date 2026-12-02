"""Check the source anchors in a review of the live-action prompts."""

import hashlib
import json
import os
import re
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

from live_action_text import (COLS, COLUMN_FIELD, PURE_REACTION, PURE_REACTION_MAX_SECONDS, SHOT,
                              SHOT_REVIEW_SECONDS, continuous_camera, fields, hold_cue)
from pilot import read_evidence, require, segment_plan_review
from prompt_guard import single
from scene_audit import key_actions_for

TRANSITION_REVIEW = "live-transitions/2"

def skill_entry(name, roots):
    for root in roots:
        path = (root / name / "SKILL.md").resolve()
        if path.is_file():
            raw = path.read_bytes()
            lines = raw.decode("utf-8-sig").splitlines()
            require(lines and lines[0].strip() == "---" and "---" in lines[1:],
                    f"{name}/SKILL.md 缺少技能元数据。")
            meta = "\n".join(lines[1:lines.index("---", 1)])
            version = re.search(r"""^\s+version:\s*["']?([\w.+-]+)["']?\s*$""", meta, re.M)
            require(re.search(r"^name:\s*" + re.escape(name) + r"\s*$", meta, re.M) and version,
                    f"{name}/SKILL.md 的名称或版本未登记。")
            return {"path": str(path), "ref": name + "/SKILL.md", "version": version[1],
                    "sha256": hashlib.sha256(raw).hexdigest()}, raw.decode("utf-8-sig")
    raise ValueError(f"请安装当前正式 {name} 技能，再交真人分镜审核。")


def current_prompt_skill(skill_root=None, installed_root=None):
    if skill_root is None:
        from pilot import SKILL
        skill_root = SKILL
    codex = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    roots = [Path(skill_root).parent, Path(installed_root or codex / "skills")]
    live, body = skill_entry("chinese-live-action-prompts", roots)
    generic, _ = skill_entry("drama-prompt-generator", roots)
    base = Path(generic["path"]).parent
    # Read the adapter's actual upstream links, including the two named constant sources.
    linked = re.findall(r"\]\(\.\./drama-prompt-generator/([\w./-]+)(?:#[^)]*)?\)", body)
    scripts = re.findall(r"`(?:drama-prompt-generator/)?(scripts/[\w.-]+\.py)`", body)
    dependencies = [generic]
    for relative in sorted((set(linked) | set(scripts)) - {"SKILL.md"}):
        path = (base / relative).resolve()
        require(path.is_relative_to(base) and path.is_file(),
                f"真人提示词所需的正式依赖 drama-prompt-generator/{relative} 缺失，请补齐该版技能。")
        dependencies.append({"ref": "drama-prompt-generator/" + relative, "path": str(path),
                             "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    live_root = Path(live["path"]).parent
    live_links = re.findall(r"\]\((references/[\w./-]+)(?:#[^)]*)?\)", body)
    for relative in sorted(set(live_links)):
        path = (live_root / relative).resolve()
        require(path.is_relative_to(live_root) and path.is_file(), "真人提示词的正式参考文件缺失：" + relative)
        dependencies.append({"ref": "chinese-live-action-prompts/" + relative, "path": str(path),
                             "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    manifest = "\n".join(row["ref"] + "\t" + row["sha256"] for row in [live, *dependencies])
    return {**live, "dependencies": dependencies, "fingerprint": hashlib.sha256(manifest.encode()).hexdigest()}


def review_sources(record):
    """Give the reviewer the frozen text, preserving the existing ten-column parser."""
    return review_source_text(single(record["files"][0]["path"]))


def review_source_text(body):
    lines = [line for line in body.splitlines() if line.strip()]
    starts = [(i, match) for i, line in enumerate(lines)
              if (match := SHOT.fullmatch(line.strip()))]
    require(starts and len(lines) > 2, "送审件缺真人分镜号、时码或段尾。")
    shots = []
    stops = [i for i, _ in starts[1:]] + [len(lines) - 2]
    for (start, match), stop in zip(starts, stops):
        cols = fields(lines[start + 1:stop], COLUMN_FIELD, COLS, "审阅第" + match[1] + "镜")
        spoken = [cols[key] for key in ("对白", "独白") if cols[key].strip("。") != "无"]
        ambience = [cols[key] for key in ("人声与动物声", "音效") if cols[key].strip("。") != "无"]
        lanes = [key + "：" + cols[key] for key in ("人声与动物声", "音效", "独白", "对白")]
        voice = "\n".join(spoken) or "\n".join(lanes[-2:])
        shots.append({"shot": int(match[1]), "start": float(match[2]), "end": float(match[3]),
                      "duration": Decimal(match[3]) - Decimal(match[2]),
                      "visible": cols["画面"], "voice": voice, "sound_lanes": lanes,
                      "sound": "\n".join(spoken or ambience) or voice,
                      "camera": cols["镜头"], "move": cols["运镜"], "transition": cols["转场"],
                      "join": cols["衔接"], "staging": cols["场景与站位"]})
    return {"header": "\n".join(lines[:starts[0][0]]), "tail": lines[-1].strip(), "shots": shots}


def meaningful(value):
    return (isinstance(value, str) and any(ch.isalnum() for ch in value)
            and value.strip().strip("。.!！“”「」『』") not in
            ("的", "了", "是", "对", "好", "有", "通过", "正常", "无", "同上", "一致", "符合要求", "已核", "已核实", "OK"))


def statement(value, label):
    require(meaningful(value), label + "须写实见或判断。")
    return value.strip()


def excerpt(value, originals, label):
    quote = statement(value, label)
    require(any(quote in source for source in originals), label + "须引用指定镜段的实际原文。")


def clock_matches(value, expected):
    try:
        return type(value) in (int, float, str) and Decimal(str(value)) == Decimal(str(expected))
    except InvalidOperation:
        return False


def object_rows(data, field):
    rows = data.get(field)
    require(isinstance(rows, list) and all(isinstance(row, dict) for row in rows),
            field + " 须给本次核对的对象列表。")
    return rows


def anchored_comment(note, sources):
    # Accept a quoted original, an original clause, or a reported sound window;
    # no guesses about intent and no minimum length on legitimate dialogue.
    note = re.sub(r"(?<=\d)\s+(?=秒)", "", note)
    quotes = re.findall(r'[“「『"]([^”」』"\n]+)[”」』"]', note)
    for source in sources:
        source = re.sub(r"(?<=\d)\s+(?=秒)", "", source)
        clauses = [part.strip() for part in re.split(r"[，。！？；、\n：:“”「」『』]", source)]
        times = re.findall(r"(?<![\d.])\d+(?:\.\d+)?\s*秒", source)
        for anchor in [*quotes, *clauses, *times]:
            if meaningful(anchor) and anchor in source and anchor in note:
                if re.fullmatch(r"\d+(?:\.\d+)?秒", anchor) and not re.search(r"(?<![\d.])" + re.escape(anchor), note):
                    continue
                if meaningful(note.replace(anchor, "").strip(" \t，。！？：；“”「」『』\"")):
                    return True
    return False


def shot_pass(record, data, *, signed_timing=False):
    source = review_sources(record)
    risks = record.get("sound_audit", {}).get("review_risks", [])
    for risk in risks:
        require(not risk.get("blocking"), risk["id"] + " 与送审正文存在可核的矛盾，须先修正并重新提交。")
    # Both the standard ending and the header evidence refer to the reviewed copy.
    header = source["header"]
    constraint = re.search(r"^\s*本段必要约束\s*[:：]\s*(.+)$", header, re.M)
    require(constraint, "段首缺本段必要约束。")
    header_quote = data.get("header")
    if isinstance(header_quote, str):
        header_quote = re.sub(r"^\s*本段必要约束\s*[:：]\s*", "", header_quote)
    excerpt(header_quote, [constraint[1]], "段首必要约束")
    excerpt(data.get("tail"), [source["tail"]], "固定末行")
    shots = source["shots"]
    silent = {r["shot"] for r in risks if r["id"].startswith("默戏-")}
    reports = object_rows(data, "shots")
    require([row.get("shot") for row in reports] == [shot["shot"] for shot in shots]
            and all(type(row["shot"]) is int for row in reports), "逐镜回执须依次覆盖实际镜号，不重不漏。")
    cuts = [statement(row.get("cut"), "切点判断") for row in reports]
    # A changed shot number alone does not give a repeated observation new content.
    cut_keys = [re.sub(r"(?:第\s*[\d一二两三四五六七八九十]+\s*镜|分镜\s*\d+)", "本镜", cut) for cut in cuts]
    judgments = Counter(cut_keys)
    for i, (row, shot) in enumerate(zip(reports, shots)):
        label = f"分镜{shot['shot']:02} "
        require(all(clock_matches(row.get(key), shot[key]) for key in ("start", "end")),
                label + "起止时码与送审稿不符。")
        excerpt(row.get("visible"), [shot["visible"]], label + "画面")
        if shot["shot"] in silent and row.get("sound") == "对白：无；独白：无":
            require(all(re.fullmatch(r"(?:对白|独白)：无。?", lane.strip()) for lane in shot["sound_lanes"][-2:]),
                    label + "默戏回执与实际声栏不同。")
        else:
            excerpt(row.get("sound"), [shot["sound"], *shot["sound_lanes"]], label + "声栏")
        cut = cuts[i]
        if judgments[cut_keys[i]] > 1:
            require(anchored_comment(cut, [shot["visible"], shot["sound"], shot["join"], *shot["sound_lanes"]]),
                    label + "多镜复用相同切点判断，须写明这镜实际接住的原词或动作。")
        if PURE_REACTION.match(shot["camera"]):
            candidates = [shot[key] for key in ("visible", "sound", "camera", "join")] + shot["sound_lanes"]
            if i:
                candidates += [shots[i - 1][key] for key in ("visible", "sound")] + shots[i - 1]["sound_lanes"]
            excerpt(row.get("trigger"), candidates, label + "反应触发依据")
    if record.get("transition_review") == TRANSITION_REVIEW and not signed_timing:
        for run in camera_review_runs(shots, reports):
            camera_span(run)
    notes = data.get("risk_notes", {})
    require(isinstance(notes, dict) and set(notes) == {r["id"] for r in risks},
            "risk_notes 须逐项对应本版派工单列出的风险编号。")
    for risk in risks:
        label = risk["id"] + " 复核结论"
        note = statement(notes[risk["id"]], label)
        if risk.get("shot"):
            number = risk["shot"]
            relevant = shots[max(0, number - 2):number]
            sources = [lane for shot in relevant for lane in
                       (shot["visible"], shot["join"], shot["camera"], shot["sound"], *shot["sound_lanes"])]
            # Duration of the intersection is calculated from the actual sound window.
            sources += re.findall(r"\d+(?:\.\d+)?\s*秒", risk.get("detail", ""))
            require(anchored_comment(note, sources), label + "须指出听到的原词、可见动作或具体声窗及判断。")


def text_pass(state, role, data):
    segments = state["segments"]
    parts = {name: review_sources(state["items"]["shots:" + name]) for name in segments}
    checks = object_rows(data, "checks")
    expected = ("opening", "turn", "ending") if role == "story" else ("continuity", "voice", "ending")
    keys = [c.get("kind") for c in checks]
    require(len(keys) == len(expected) and all(keys.count(kind) == 1 for kind in expected),
            role + " 整稿回执应分别核 " + "、".join(expected) + "。")
    for c in checks:
        kind, segment, number = c["kind"], c.get("segment"), c.get("shot")
        require(isinstance(segment, str) and segment in parts and type(number) is int
                and 1 <= number <= len(parts[segment]["shots"]), "整稿观察须给实际存在的段号和镜号。")
        require((kind != "opening" or segment == segments[0]) and
                (kind != "ending" or segment == segments[-1]), "开场和收尾须钉在实际首段、末段。")
        shot = parts[segment]["shots"][number - 1]
        if kind == "voice":
            header = parts[segment]["header"]
            audio = re.search(r"^音频\s*[:：](.*?)^全局场景\s*[:：]", header, re.M | re.S)
            originals = [shot["voice"], *shot["sound_lanes"][-2:], audio[1] if audio else ""]
        else:
            originals = [shot[k] for k in ("visible", "sound", "join", "camera", "staging")]
        excerpt(c.get("quote"), originals, kind + " 镜内引句")
        statement(c.get("observation"), kind + " 观察")
    if role != "continuity":
        return
    boundaries = list(zip(segments, segments[1:]))
    joins = object_rows(data, "joins")
    require([(row.get("left"), row.get("right")) for row in joins] == boundaries,
            "joins 须按顺序覆盖每个实际生成段界；单段给空数组。")
    for row, (left, right) in zip(joins, boundaries):
        for key, shot in (("left_quote", parts[left]["shots"][-1]), ("right_quote", parts[right]["shots"][0])):
            excerpt(row.get(key), [shot[k] for k in ("visible", "sound", "join", "staging")], left + "到" + right + " 接点")
        statement(row.get("reason"), left + "到" + right + " 分段缘由")
        statement(row.get("handoff"), left + "到" + right + " 两侧声画承接")


def transition_library(record):
    suffix = "drama-prompt-generator/references/shot-options.json"
    refs = record.get("prompt_skill", {}).get("dependencies", [])
    ref = next((r for r in refs if r.get("ref") == suffix), None)
    require(ref, "送审件缺正式转场库 shot-options.json 的冻结版本；按当前专业技能重新提交。")
    path = Path(ref["path"])
    require(path.is_file(), "冻结的专业转场库缺失，请安装该版专业技能。")
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == ref.get("sha256"), "冻结的专业转场库已变，请重交受影响稿件。")
    return json.loads(raw.decode("utf-8-sig"))["transition"]


def protected_photo(state, record, segment, number, mode, source):
    # Only frozen material explicitly assigning the source scope to this shot can exempt it.
    require(isinstance(source, dict), "免计摄影须引用本版已冻结的严格依原片或纯源图文依据。")
    refs = list(record["files"][1:])
    for item in ("source", "direction"):
        refs.extend((state or {}).get("items", {}).get(item, {}).get("files", []))
    ref = next((r for r in refs if r.get("path") == source.get("path")), None)
    require(ref and Path(ref["path"]).suffix.lower() in (".md", ".txt", ".json"),
            "免计依据须为本次登记的来源、导演方案或同段冻结附件。")
    raw = Path(ref["path"]).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == ref.get("sha256"), "免计来源已改动，请重新提交。")
    quote = source.get("quote")
    excerpt(quote, [raw.decode("utf-8-sig")], "免计依据")
    location = re.escape(segment) + r"\s*段?\s*(?:[/-]\s*)?(?:分镜|镜头|镜|shot)?\s*0*" + str(number) + r"(?!\d)"
    scope = r"(?:严格|保留|沿用|依照|原样|照原).{0,12}(?:原片|原镜|原摄影)|原片.{0,12}(?:不改|原样|保留)" if mode == "protected" else r"(?:纯源图文|纯原图文|原片图文|原图文卡)"
    require(re.search(location, quote, re.I) and re.search(scope, quote),
            f"免计须定位{segment}段分镜{number:02}并写清原片保护或纯源图文范围。")


def photo_review(record, segment, source, row, state):
    photo = row.get("photo")
    require(isinstance(photo, dict) and photo.get("mode") in ("fixed", "moving", "protected", "graphic"),
            "逐镜 photo 须按本镜实际摄影填写 mode。")
    excerpt(photo.get("quote"), [source["move"]], "运镜")
    mode = photo["mode"]
    if mode in ("protected", "graphic"):
        protected_photo(state, record, segment, row["shot"], mode, photo.get("source"))
    elif mode == "moving":
        fixed = re.match(r"\s*(?:全程)?(?:锁定|固定|静止)(?:机位|机身|镜头|摄影|不动)?", source["move"])
        if fixed:
            optics = re.sub(r"(?:无|不做|不|没有)(?:光学)?(?:变焦|移焦|拉焦|转焦)", "", source["move"])
            require(re.search(r"变焦|移焦|拉焦|转焦|焦点(?:由|自|从)|"
                              r"(?:随后|继而|后再|镜头|机身)(?:开始|缓缓|缓慢|缓|轻|快)?(?:推进|推近|拉远|横移|跟拍|摇向)", optics),
                    "固定机位中的人物动作不算摄影运动；有真实光学变化须写清镜头中的变化。")
    return mode


def generated_audio(shot):
    audible = []
    for lane in shot["sound_lanes"]:
        label, value = lane.split("：", 1)
        value = value.strip(" 。")
        if not value or value == "无":
            continue
        for line in re.split(r"[；;\n]", value):
            if re.search(r"后配|另配|仅供计划|不发声|没有声音|^闭口[。！]?$|房间底(?:声|噪)|"
                         r"环境底(?:声|噪)|底噪|^(?:持续|共有|相同)?(?:环境声|背景声|房间声)$", line):
                continue
            if label in ("音效", "人声与动物声") and re.search(r"配乐|背景音乐|BGM", line, re.I):
                continue
            if line.strip(" 。") not in ("无", "静音", "无声", "无对白"):
                audible.append(line)
    return audible


def edge_review(library, first, second, edge, *, location):
    try:
        return check_edge(library, first, second, edge)
    except ValueError as exc:
        raise ValueError(f"{location}：{exc}") from exc


def check_edge(library, first, second, edge):
    require(isinstance(edge, dict), "待人工复核：相邻镜缺 edge 或切点实证。")
    kind = edge.get("kind")
    require(isinstance(kind, str) and kind in library and kind != "opening",
            "接点须从冻结的 shot-options.json 选真实库 ID；开篇不能充镜间切点。")
    method = edge.get("method")
    excerpt(method, [second["transition"], second["join"]], "实际转场做法")
    if kind == "continue":
        require(continuous_camera(second["transition"], second["join"], method),
                "须按实稿证明同一真实连续摄影，台词、标签或动作延续不能覆盖真实切镜。")
        require(edge.get("scene", "same") == "same", "跨地点或跳时须按真实切点审核。")
        for key, shot in (("exit", first), ("entry", second)):
            excerpt(edge.get(key), [shot[k] for k in ("visible", "camera", "staging", "move")], key)
        return False
    require(not continuous_camera(second["transition"], second["join"], method),
            "正文写作真实连续摄影，请先核实是否真的切镜。")
    scene = edge.get("scene")
    require(scene in ("same", "place", "time", "place_time") and edge.get("decision") != "pending",
            "待人工复核：补可辨认的时空关系与具体承接证据。")
    basis = edge.get("basis")
    require(isinstance(basis, list) and all(isinstance(b, str) and b in
            ("action", "gaze", "sound", "reveal", "visual", "none") for b in basis)
            and len(set(basis)) == len(basis), "转场 basis 需逐项给实际承接依据。")
    special = "visual" in library[kind].get("basis", [])
    preferred = library[kind].get("priority") == "常用"
    permitted = ("hard_cut", "action_match", "object_handoff", "gaze_match", "l_cut", "j_cut", "sound_bridge")
    if scene == "same":
        authored_special = any(row.get("label") in method for row in library.values()
                               if "visual" in row.get("basis", []) and row.get("label"))
        require(kind in permitted and not authored_special,
                "同场须用有据直切；此处的特殊转场或跳切须退回该镜对。")
        if edge.get("decision") == "broken":
            raise ValueError("确认同场断点，退回这个镜对并说明缺失的承接。")
        require(basis and "none" not in basis, "待人工复核：同场缺可证明的承接。")
    else:
        incoming, outgoing = edge.get("scene_entry"), edge.get("scene_exit")
        require(meaningful(outgoing) and meaningful(incoming) and outgoing.strip() != incoming.strip(),
                "待人工复核：明确换地点或跳时须给前后不同的实际线索，卡号或术语不足。")
        for cue, shot in ((outgoing, first), (incoming, second)):
            excerpt(cue, [shot["visible"], shot["staging"], *generated_audio(shot)], "时空变化线索")
    require(basis and ("none" not in basis or (basis == ["none"] and kind == "hard_cut")),
            "无额外承接的明确换场可用 hard_cut / [none]。")
    require(("visual" in basis) == special, "接点依据与库内 visual 条件不符。")
    required = {"action_match": "action", "object_handoff": "action", "gaze_match": "gaze",
                "sound_bridge": "sound", "j_cut": "sound", "l_cut": "sound"}.get(kind)
    require(not required or required in basis, "库中此接法缺对应动作、视线或声音证据。")
    for key, shot in (("exit", first), ("entry", second)):
        originals = [shot[k] for k in ("visible", "camera", "staging", "move")]
        if not special and "sound" in basis:
            originals = (originals if basis != ["sound"] else []) + generated_audio(shot)
        excerpt(edge.get(key), originals, "前镜切出" if key == "exit" else "后镜接入")
    if scene == "same":
        link = statement(edge.get("link"), "同场切点承接判断（缺证据时待人工复核）")
        remaining = link.replace(edge["exit"], "").replace(edge["entry"], "")
        require(all(anchored_comment(link, [edge[key]]) for key in ("exit", "entry"))
                and meaningful(remaining) and any(char.isalnum() for char in remaining),
                "待人工复核：同场判断须说明前一事实如何触发或延续到后一镜。")
    elif special and not preferred:
        match = statement(edge.get("match"), "特殊转场的两侧条件")
        require(all(anchored_comment(match, [edge[key]]) for key in ("exit", "entry")),
                "特殊转场须写出两幅怎样接，条件不足就直切。")
    if preferred:
        # Two visual anchors + a matching technique in the authored transition. A library label,
        # a continuing utterance or repeating the same object alone cannot establish a match.
        labels = (kind, library[kind]["label"])
        authored = method
        for label in labels:
            authored = authored.replace(label, "")
        technique = {
            "graphic_match": r"圆|方|弧|线条|形状|形态|轮廓|色|构图|画幅|位置|图形|边缘|斜线|明暗|比例|纹路",
            "foreground_wipe": r"遮|挡|覆|盖住|掩|占满|掠过|贴满|扫过",
            "contour_mask_wipe": r"轮廓|边沿|外沿|边缘|边线|勾线|边界|侧缘",
        }
        require(kind in technique, f"正式库新增了常用转场 {kind}。请更新真人审阅适配再确认这项手法。")
        match = statement(edge.get("match"), "常用转场为何成立")
        require(re.search(technique[kind], authored)
                and anchored_comment(match, [edge["exit"]]) and anchored_comment(match, [edge["entry"]]),
                "常用转场须有前后两幅具体实引和正文中的实际手法；同物续动或只改标签不足。")
        frames = [" ".join(shot[k] for k in ("visible", "staging", "camera", "move")) for shot in (first, second)]
        if kind == "graphic_match":
            require(all(re.search(technique[kind], frame) for frame in frames)
                    or all(anchored_comment(authored, [edge[key]]) for key in ("exit", "entry")),
                    "相似物匹配须在真实两幅或转场原文中定位已有两物的形状、颜色或构图关系。")
        else:
            cover = (r"遮|挡|盖住|掩住|覆|占满|填满|封住|扫满|擦过|贴满" if kind == "foreground_wipe"
                     else technique["contour_mask_wipe"])
            require(re.search(cover, frames[0]) and re.search(r"露|揭|让开|移开|滑开|退开|掠开|打开|移出|从.+出来", frames[1]),
                    "遮挡或轮廓转场须在真实前幅有遮盖/移动边缘，后幅有相容的揭开。")
            if kind == "contour_mask_wipe":
                require(re.search(r"向|朝|顺|沿|往|自|从|左|右|上移|下移|斜掠", authored + match),
                        "轮廓遮罩须说清哪个移动边缘沿什么方向揭出已存在的后景。")
    return True


def camera_review_runs(shots, rows):
    runs = []
    for shot, row in zip(shots, rows):
        edge = row.get("edge") or {}
        if not runs or edge.get("kind") != "continue" or not continuous_camera(
                shot["transition"], shot["join"], edge.get("method")):
            runs.append([])
        runs[-1].append((shot, row))
    return runs


def next_camera(state, segment):
    """Only the registered, unchanged next draft can establish an outgoing continuation."""
    segments = state["segments"]
    index = segments.index(segment) + 1
    if index == len(segments):
        return False
    record = state["items"].get("shots:" + segments[index])
    if not record:
        return None
    ref = record["files"][0]
    path = Path(ref["path"])
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != ref.get("sha256"):
        return False
    try:
        first = review_sources(record)["shots"][0]
    except ValueError:
        return False
    if continuous_camera(first["transition"], first["join"]):
        return {"segment": segments[index], "sha256": ref["sha256"]}
    return False


def camera_span(run, *, open_start=False):
    seconds = sum(shot["duration"] for shot, row in run)
    pure = not open_start and all(PURE_REACTION.match(shot["camera"]) for shot, row in run)
    limit = PURE_REACTION_MAX_SECONDS if pure else SHOT_REVIEW_SECONDS
    if seconds <= limit:
        return
    last, row = run[-1]
    cue = hold_cue(last["camera"], last["visible"])
    require(cue, f"同一连续摄影合计{seconds}秒，超过{limit}秒。请在末镜写清留镜至哪个可见动作。")
    cut = statement(row.get("cut"), "末镜留镜切点判断")
    # Strip the entire cited action, including repetitions with different punctuation.
    cue_words = "".join(ch for ch in cue if ch.isalnum())
    cut_words = "".join(ch for ch in cut if ch.isalnum())
    require(cue in cut and meaningful(cut_words.replace(cue_words, "")),
            "末镜切点判断须引用留镜至的实际动作，并说明为何在该处切。")
    for shot, row in run[:-1]:
        cut = statement(row.get("cut"), "连续摄影的逐镜判断")
        require(anchored_comment(cut, [shot["visible"], shot["camera"], shot["join"], shot["sound"]]),
                f"连续摄影分镜{shot['shot']:02}的切点判断须结合本镜原文，说明为何继续留镜。")


def transition_segment(record, data, *, state=None):
    library = transition_library(record)
    segment = data["item"].partition(":")[2]
    principal = record["files"][0]
    require(Path(principal["path"]).is_file() and hashlib.sha256(Path(principal["path"]).read_bytes()).hexdigest() == principal.get("sha256"),
            f"{segment}段送审正文已改动，先重交受影响的镜稿。")
    source = review_sources(record)["shots"]
    rows = object_rows(data, "shots")
    require([r.get("shot") for r in rows] == [s["shot"] for s in source], "转场检查须按本版逐镜回执覆盖所有镜头。")
    modes = [photo_review(record, segment, shot, row, state) for shot, row in zip(source, rows)]
    require("edge" not in rows[0], "段首上一个真实段界由整稿 joins 审，不能在段内另算一次。")
    groups = [[0]]
    cuts_reviewed = 0
    for i in range(1, len(rows)):
        edge = rows[i].get("edge")
        left, right = source[i-1], source[i]
        cuts_reviewed += edge_review(library, left, right, edge,
                                     location=f"{segment}段分镜{left['shot']:02}→{right['shot']:02}")
        if edge["kind"] == "continue":
            groups[-1].append(i)
        else:
            groups.append([i])
    editable = [group for group in groups if any(modes[i] in ("fixed", "moving") for i in group)]
    fixed = [group for group in editable if all(modes[i] != "moving" for i in group)]
    segments = state["segments"] if state else []
    continued_in = None
    for group in groups:
        if group not in editable:
            for i in group:
                camera_span([(source[i], rows[i])])
            continue
        first = source[group[0]]
        crosses_first = group[0] == 0 and segment in segments[1:] and continuous_camera(
            first["transition"], first["join"])
        try:
            camera_span([(source[i], rows[i]) for i in group], open_start=crosses_first)
        except ValueError:
            if group[-1] == len(source) - 1 and segment in segments[:-1]:
                continued_in = next_camera(state, segment)
            if not continued_in:
                raise
    if len(fixed) * 4 > len(editable):
        for group in fixed:
            i = next(i for i in group if modes[i] == "fixed")
            photo = rows[i]["photo"]
            excerpt(photo.get("frame"), [source[i]["camera"]], f"{segment}分镜{i+1:02}固定摄影取景")
            purpose = statement(photo.get("purpose"), "固定摄影观看用途")
            require(anchored_comment(purpose, [source[i]["visible"], source[i]["camera"], source[i]["staging"]]),
                    "固定摄影超复核线时，逐个单元写清取景实际留住的动作、反应或证据。")
    return {"cuts_reviewed": cuts_reviewed, "camera_units": len(editable), "fixed": len(fixed),
            **({"continued_in": continued_in} if continued_in else {})}


def key_action_shots(state, segment, data, shots):
    expected = {row["beat"] for row in key_actions_for(state)}
    if not expected:
        return {}
    positions = {}
    for row in object_rows(data, "key_actions"):
        beat, side, number = row.get("beat"), row.get("side"), row.get("shot")
        require(type(beat) is int and beat in expected and side in ("action", "result"),
                f"{segment}段关键动作须引用已标取材条目，并注明 action 或 result。")
        label = f"{segment}段取材第{beat}条 {side}"
        require(type(number) is int and 1 <= number <= len(shots), label + "须给实际镜号。")
        excerpt(row.get("quote"), [shots[number - 1]["visible"]], label + "画面实引")
        statement(row.get("observation"), label + "实际能看见什么")
        require(row.get("decision") == "readable", label + "的动作或结果不可辨，须返修。")
        require((beat, side) not in positions, label + "同一证据须定位一次。")
        positions[(beat, side)] = (number, row["quote"])
    return positions


def review_sample_actions(state, item, evidence):
    if not key_actions_for(state):
        return
    segment = item.partition(":")[2]
    shots = state["items"]["shots:" + segment]
    reference = shots.get("reviews", {}).get("continuity", {}).get("evidence")
    require(reference, f"{segment}段缺已签的纸面逐镜关键动作回执。")
    signed = read_evidence(reference)
    expected = key_action_shots(state, segment, signed, review_sources(shots)["shots"])
    if not expected:
        return
    record = state["items"][item]
    require(evidence, f"{segment}段原片须附关键动作实际看听回执。")
    data = read_evidence(evidence)
    require(data.get("item") == item and data.get("stamp") == record["stamp"], "原片回执须绑定本段当前版本。")
    duration = record["files"][0]["video"]["duration_us"] / 1_000_000
    observed = {}
    for row in object_rows(data, "key_actions"):
        beat, side, second = row.get("beat"), row.get("side"), row.get("seconds")
        require(type(beat) is int and side in ("action", "result"), "原片关键动作须注明取材条目和核对哪一端。")
        key = beat, side
        require(key in expected and key not in observed, "原片回执须逐项对应本段纸面动作和结果。")
        require(type(second) in (int, float) and 0 <= second <= duration, "关键动作须给本文件内实际时码。")
        statement(row.get("observation"), "原片在该时点看到的动作或结果")
        require(row.get("decision") == "visible", "原片关键动作或结果未兑现，请登记返修和实际时码。")
        observed[key] = second
    require(observed.keys() == expected.keys(), "原片回执漏核本段关键动作或结果。")
    for beat, side in observed:
        if side == "action" and (beat, "result") in observed:
            require(observed[beat, side] <= observed[beat, "result"], "原片关键动作须先于结果。")


def transition_episode(state, data):
    segments = state["segments"]
    check = None
    if segment_plan_review(segments)["review_required"]:
        check = data.get("segment_review")
        require(isinstance(check, dict) and (check.get("left"), check.get("right")) in zip(segments, segments[1:]),
                "达到5个生成段，segment_review 须选最可合并的一对实际相邻段。")
        require(check.get("result") in ("keep_separate", "merge"),
                "segment_review.result 须明确填写 keep_separate 或 merge。")
        if check["result"] == "merge":
            raise ValueError(f"整稿须退回合段：segments --merge {check['left']} {check['right']}。"
                             "按合并后的实际镜号、时码和接点重交关联稿件。")
        statement(check.get("reason"), "合并成同一智能时长卡的可行性和理由")
    library = transition_library(state["items"]["text"])
    cuts_reviewed = 0
    action_positions = {}
    previous = None
    run = []
    joins = object_rows(data, "joins")
    require([(r.get("left"), r.get("right")) for r in joins] == list(zip(segments, segments[1:])),
            "整集转场须按实际相邻段界核对。")
    for i, segment in enumerate(segments):
        item = "shots:" + segment
        record = state["items"][item]
        require(record.get("transition_review") == TRANSITION_REVIEW, f"{segment}段沿用旧审。请保留旧票，"
                "用该段当前 stamp 重新提交原稿或修订稿，按新版补审后重交整稿。")
        require(record["prompt_skill"].get("fingerprint") == state["items"]["text"]["prompt_skill"].get("fingerprint"),
                f"{segment}段冻结的专业规范与整稿不同；复核变更后先重交该段再审整稿。")
        vote = record.get("reviews", {}).get("continuity", {})
        ref = vote.get("evidence")
        require(vote.get("decision") == "pass" and vote.get("stamp") == record.get("stamp") and ref,
                f"{segment}段缺已通过的同版独立转场回执。")
        require(Path(ref["path"]).is_file(), f"{segment}段已签回执文件缺失，请恢复原件或重新核审。")
        raw = Path(ref["path"]).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == ref.get("sha256"), f"{segment}段独立转场回执已变化，请重新核审。")
        signed = json.loads(raw.decode("utf-8-sig"))
        require(isinstance(signed, dict) and signed.get("item") == item and signed.get("role") == "continuity"
                and signed.get("stamp") == record["stamp"] and
                signed.get("prompt_skill_sha256") == record["prompt_skill"]["sha256"], f"{segment}段回执和送审版本不符。")
        stats = transition_segment(record, signed, state=state)
        cuts_reviewed += stats["cuts_reviewed"]
        shots = review_sources(record)["shots"]
        for key, (shot, quote) in key_action_shots(state, segment, signed, shots).items():
            require(key not in action_positions, f"取材第{key[0]}条关键动作同一端只定位一次。")
            action_positions[key] = (i, shot, quote)
        if previous:
            left = previous
            join = joins[i-1]
            edge = join.get("edge")
            cuts_reviewed += edge_review(library, left, shots[0], edge,
                                         location=f"{segments[i-1]}段分镜{left['shot']:02}→{segment}段分镜01")
            if check and (check["left"], check["right"]) == (join["left"], join["right"]):
                cues = [edge["exit"], edge["entry"], left["visible"], shots[0]["visible"],
                        left["sound"], shots[0]["sound"], edge["method"]]
                require(anchored_comment(check["reason"], cues), "合卡理由须钉住所选两段实际接点或具体声画。")
        for j, (shot, row) in enumerate(zip(shots, signed["shots"])):
            incoming = row.get("edge") if j else (joins[i-1]["edge"] if i else None)
            if not incoming or incoming["kind"] != "continue":
                if any(r["photo"]["mode"] in ("moving", "fixed") for _, r in run):
                    camera_span(run)
                run = []
            run.append((shot, row))
        previous = shots[-1]
    if any(r["photo"]["mode"] in ("moving", "fixed") for _, r in run):
        camera_span(run)
    for link in key_actions_for(state):
        beat = link["beat"]
        action, result = action_positions.get((beat, "action")), action_positions.get((beat, "result"))
        require(action and result, f"整集取材第{beat}条缺能看清的动作或结果，补核实际对应镜头。")
        require(action[:2] <= result[:2] and action != result,
                f"整集取材第{beat}条须分别定位动作和结果，并核对先后。")
    return {"cuts_reviewed": cuts_reviewed}



def review_delivery_cuts(parts, receipt, skill):
    library = transition_library({"prompt_skill": skill})
    ordered = [(segment, shot) for segment, body in parts
               for shot in review_source_text(body)["shots"]]
    rows = object_rows(receipt, "cuts")
    expected = [(left[0], left[1]["shot"], right[0], right[1]["shot"])
                for left, right in zip(ordered, ordered[1:])]
    actual = [(row.get("left_segment"), row.get("left_shot"), row.get("right_segment"), row.get("right_shot"))
              for row in rows]
    require(actual == expected, "交件连续性票须依实际镜序覆盖每一镜对，包含跨段，首镜无切入。")
    for row, (left, right) in zip(rows, zip(ordered, ordered[1:])):
        edge_review(library, left[1], right[1], row.get("edge"),
                    location=f"{left[0]}段分镜{left[1]['shot']:02}→{right[0]}段分镜{right[1]['shot']:02}")


def review_prompt(state, item, role, evidence):
    record = state["items"][item]
    require(evidence, "新版真人分镜或整稿通过须附本岗 JSON 审阅回执。")
    data = read_evidence(evidence)
    require(data.get("stamp") == record["stamp"] and data.get("item") == item and data.get("role") == role,
            "真人提示词回执的 item、role 或 stamp 与本稿不符。")
    require(data.get("prompt_skill_sha256") == record["prompt_skill"]["sha256"],
            "真人提示词回执的专业技能指纹与送审版本不符。")
    if item == "text" and (identity := record.get("sound_audit", {}).get("copy_identity")):
        from prompt_guard import final_copy_identity
        require(data.get("copy_identity") == identity == final_copy_identity(record["files"][0]["path"]),
                "整稿独立回执须核同一份最终交件及相同模板与检查器指纹。")
    if item.startswith("shots:") and role == "continuity":
        shot_pass(record, data, signed_timing=record.get("transition_review") == TRANSITION_REVIEW)
        if key_actions_for(state):
            key_action_shots(state, item.partition(":")[2], data, review_sources(record)["shots"])
        if record.get("transition_review") == TRANSITION_REVIEW:
            return transition_segment(record, data, state=state)
    else:
        require(item == "text" and role in ("story", "continuity"), "不适用于该产物或岗位。")
        text_pass(state, role, data)
        if record.get("transition_review") == TRANSITION_REVIEW and role == "continuity":
            return transition_episode(state, data)
