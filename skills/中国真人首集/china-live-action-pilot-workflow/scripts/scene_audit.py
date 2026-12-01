"""Connect novel evidence to the screenplay and its independent reviews."""

from itertools import accumulate
from math import isclose
import re


def filled(value):
    return isinstance(value, str) and bool(value.strip())


def objects(value, label):
    from pilot import require
    require(isinstance(value, list) and all(isinstance(row, dict) for row in value), label + "须为对象列表。")
    return value


def source_audit(scope, data, lines, script):
    from pilot import require, source_span

    strict = scope["basis"] != "synopsis"
    ranges = [scope["bounds"], *scope["authorized_ranges"]]
    locations = script["dialogue"] + script["actions"]
    rows = {row["source_line"]: row for row in locations}
    mapped = set()
    covered = set()
    for number, beat in enumerate(scope["beats"], 1):
        label = f"取材第{number}条"
        scene, targets = beat.get("scene"), beat.get("script_lines")
        require(scene in script["scenes"], label + "须对应实际剧本场号。")
        require(isinstance(targets, list) and targets and all(
            type(line) is int and line in rows and rows[line]["scene"] == scene for line in targets
        ), label + f"须对应{scene}场内实际动作或对白行。")
        mapped.update(targets)
        covered.update(range(beat["lines"][0], beat["lines"][1] + 1))
    key_actions = []
    action_lines = {row["source_line"] for row in script["actions"]}
    for number, beat in enumerate(scope["beats"], 1):
        link = beat.get("key_action")
        if link is None:
            continue
        label = f"取材第{number}条关键动作"
        require(isinstance(link, dict), label + "须给动作行和结果行。")
        action_line, result_line = link.get("action_line"), link.get("result_line")
        require(type(action_line) is int and action_line in action_lines and action_line in beat["script_lines"],
                label + "的 action_line 须属于本条对应的可拍动作。")
        require(type(result_line) is int and result_line >= action_line and result_line in mapped
                and rows[result_line]["scene"] == beat["scene"],
                label + "的 result_line 须回指同场本动作之后的实际结果依据。")
        key_actions.append({"beat": number, "scene": beat["scene"], "source_lines": beat["lines"],
                            "action_line": action_line, "result_line": result_line})
    missing = sorted(set(rows) - mapped)
    require(not missing, f"剧本第{missing}行的动作或对白没有取材回指。")

    for context in objects(data.get("context", []), "背景文字覆盖"):
        start, end = source_span(context.get("lines"), len(lines))
        require(any(lo <= start <= end <= hi for lo, hi in ranges) and filled(context.get("reason")),
                "背景文字须注明范围内原文行及本稿如何交代，或为何可以省略。")
        covered.update(range(start, end + 1))

    unresolved = objects(data.get("unresolved", []), "待核项")
    for issue in unresolved:
        start, end = source_span(issue.get("lines"), len(lines))
        require(any(lo <= start <= end <= hi for lo, hi in ranges) and filled(issue.get("reason")),
                "待核项须给取材范围内的具体原文位置和原因。")

    dialogue = objects(data.get("dialogue"), "逐句原文回指")
    require(len(dialogue) == len(script["dialogue"]), "逐句原文回指数量与剧本对白不符。")
    line_offsets = list(accumulate(map(len, lines), initial=0))
    strict_order = strict and not scope.get("adaptation_authorization")
    previous_end = 0
    cited_positions = set()
    for cue, row in zip(script["dialogue"], dialogue):
        label = f'{cue["scene"]}场剧本第{cue["source_line"]}行「{cue["line"]}」'
        require(type(row.get("script_line")) is int and row["script_line"] == cue["source_line"], label + "缺本行的原文回指，或对白顺序不同。")
        require(row.get("speaker") == cue["speaker"], label + f'声主与取材登记的「{row.get("speaker")}」不符。')
        start, end = source_span(row.get("lines"), len(lines))
        require(any(lo <= start <= end <= hi for lo, hi in ranges), label + "的原话来源超出取材范围。")
        require(any(beat["scene"] == cue["scene"] and cue["source_line"] in beat["script_lines"]
                    and beat["lines"][0] <= start <= end <= beat["lines"][1] for beat in scope["beats"]),
                label + "的原话位置不在对应场的取材条目内。")
        original, column = row.get("source_text"), row.get("column")
        require(filled(original) and type(column) is int and 1 <= column <= len(lines[start - 1]),
                label + "须给原著起始列和原文短引。")
        excerpt = "".join(lines[start - 1:end])
        require(excerpt[column - 1:].startswith(original) and
                (start == end or column - 1 + len(original) > len("".join(lines[start - 1:end - 1]))),
                label + f"的原文短引在原著第{start}行第{column}列对不上。")
        if original != cue["line"] or row.get("change"):
            require(filled(row.get("change")) and
                    (not strict or filled(scope.get("adaptation_authorization"))),
                    label + "与原话不同或有改写，须给改动理由和适用授权。")
        position = line_offsets[start - 1] + column - 1
        stop = position + len(original)
        if strict_order:
            require(position >= previous_end, label + f"对应的原著第{start}行重复回指或顺序错位。")
            previous_end = stop
        else:
            span = range(position, stop)
            require(cited_positions.isdisjoint(span) or filled(row.get("change")),
                    label + f"与前句的原著位置重叠。请回指本次出现处；有意重用时须注明本句改动。")
            cited_positions.update(span)
    start, end = scope["bounds"]
    uncovered = [number for number in range(start, end + 1) if strict and number not in covered and
                 lines[number - 1].strip() and not re.match(
                     r"^\s*(?:#{1,6}\s*)?第\s*[零〇壹一二两三四五六七八九十百千万\d]+\s*[集章]",
                     lines[number - 1])]
    return {"uncovered_source_lines": uncovered, "unresolved": unresolved, "key_actions": key_actions}


def key_actions_for(state):
    return state["items"].get("script", {}).get("scene_audit", {}).get("key_actions", [])


def review_key_actions(rec, data):
    from pilot import novel_lines, require
    from prompt_review import excerpt, statement

    checks = objects(data.get("key_actions"), "关键动作审阅")
    expected = rec["scene_audit"]["key_actions"]
    require([row.get("beat") for row in checks] == [row["beat"] for row in expected],
            "关键动作审阅须按取材条目覆盖每个已标动作及其结果。")
    lines = novel_lines(rec["files"][0]["path"]) if expected else []
    for row, link in zip(checks, expected):
        label = f"第{link['beat']}条关键动作"
        excerpt(row.get("action_quote"), [lines[link["action_line"] - 1]], label + "剧本动作原句")
        excerpt(row.get("result_quote"), [lines[link["result_line"] - 1]], label + "剧本结果原句")
        require(row["action_quote"].strip() != row["result_quote"].strip(), label + "须分开指出实际动作与结果。")
        statement(row.get("observation"), label + "两端如何演清")
        require(row.get("decision") == "readable", label + "仍缺可辨动作或结果，须先返修。")


def review_audit(rec, evidence):
    from pilot import check_duration, read_evidence, require, seconds

    audit = rec["scene_audit"]
    require(evidence, "剧本须附本版逐场审核回执 JSON。")
    data = read_evidence(evidence)
    require(data.get("stamp") == rec["stamp"], "审核回执须使用本次送审版本。")
    require(not audit["uncovered_source_lines"], f'原著第{audit["uncovered_source_lines"]}行未对照。')
    require(not audit["unresolved"], f'原著仍有待核项：{audit["unresolved"]}')
    scenes = objects(data.get("scenes"), "逐场审阅")
    expected = rec["screenplay"]["scenes"]
    require([row.get("scene") for row in scenes] == expected, f"逐场审阅须按序覆盖剧本实际场号：{expected}。")
    require(all(filled(row.get("observation")) for row in scenes), "逐场审阅须记录原文、动作或心声的实见。")
    script = rec["screenplay"]
    if script.get("format") == "production-scene/1":
        for row in scenes:
            scene = row["scene"]
            voices = [
                {"line": cue["source_line"], "speaker": cue["speaker"],
                 "kind": cue.get("spoken_mode", "dialogue")}
                for cue in script["dialogue"] if cue["scene"] == scene]
            voices.extend({"line": cue["source_line"], "speaker": cue["speaker"], "kind": "thought"}
                          for cue in script["thoughts"] if cue["scene"] == scene)
            require(row.get("voice_lines") == sorted(voices, key=lambda cue: cue["line"]),
                    scene + " 的 voice_lines 须按正文原行复核全部声主和声音类型。")
    require(filled(data.get("opening")) and filled(data.get("ending")), "请交开场追问和末拍的场内依据。")
    require(all(type(row.get("seconds")) in (int, float) for row in scenes), "每场试读须填写实际估演秒数。")
    duration = sum(seconds(row["seconds"]) for row in scenes)
    require(isclose(duration, rec["screenplay"]["duration_seconds"], abs_tol=0.000001),
            "逐场试读合计与剧本首页估演不同。")
    check_duration(rec["time_scope"], duration, "试读合计")
    if "key_actions" in audit:
        review_key_actions(rec, data)
