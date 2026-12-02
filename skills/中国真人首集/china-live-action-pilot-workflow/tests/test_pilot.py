from decimal import Decimal
import hashlib
import json
from math import ceil
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import pilot
from prompt_guard import FOOTER, single
from prompt_review import current_prompt_skill, review_sources
from test_prompt_guard import sample_segment


SILENT_SCRIPT = "全剧估演：60秒\n1-1 日 内 走廊\n人物：甲、乙\n▲ 甲把钥匙递给乙，乙接住。\n心声分析：无｜乙接稳才松开手。\n"
REVIEW = "第1镜｜甲应在左手持钥匙｜镜稿写明钥匙在甲左手｜通过"
MATCH = "以画面左上的钥匙孔圆边，对到同位置的挂锁铜环，两道圆边相似。"
HAND = "前镜手指向右转动钥匙，本镜沿同一方向接到手腕停住。"


def fixture_shots(segment, duration):
    duration = Decimal(str(duration))
    for index, start in enumerate(range(0, ceil(duration), 2), 1):
        end = min(start + 2, duration)
        yield index, start, end, f"钥匙放在{segment}{index}处。"


def fixture_script(segment, duration):
    return "".join(f"甲：{line}\n" for _, _, _, line in fixture_shots(segment, duration))


def workflow_segment(segment="main", duration=5, *, monologue="无", one_cue=False, **kwargs):
    voice = kwargs.pop("voice", "Audio1")
    clip = sample_segment(segment, duration, voice=voice, monologue=monologue, dialogue="占位", **kwargs)
    head, row, tail = clip.split("\n\n", 2)
    lines = head.splitlines()
    lines[1] = pilot.writing_template(current_prompt_skill(pilot.SKILL))["UNIFIED_OPENING"]
    head = "\n".join(lines)
    rows = []
    for index, start, end, line in fixture_shots(segment, duration):
        speech_end = min(1, end - start)
        shot = row.replace(f"分镜01 0—{duration}秒", f"分镜{index:02} {start}—{end}秒")
        shot = shot.replace("画面：", "画面：左上角的挂锁铜环映着光，手腕停住。")
        shot = shot.replace("\n人声与动物声：", "手指向右转动钥匙，最后露出左上角的钥匙孔圆边。\n人声与动物声：")
        if index > 1 or segment not in ("A", "main", "房内"):
            transition = HAND
            shot = shot.replace("衔接：开篇。", "衔接：接前镜钥匙的落点。")
            shot = shot.replace("转场：直接入画。", "转场：" + transition)
        speech = f"本镜0—{speech_end}秒，甲｜{voice}：“{line}”"
        if one_cue:
            speech = (f"本段0—{duration}秒，甲｜{voice}：“钥匙放在{segment}1处。”" if index == 1
                      else f"本段{start}—{end}秒，甲｜{voice} 延续上一镜原句。")
        shot = shot.replace("对白：占位", "对白：" + speech)
        if index > 1:
            shot = shot.replace(f"独白：{monologue}", "独白：无")
        rows.append(shot)
    return "\n\n".join([head, *rows, tail])


def fixture_edge(incoming):
    if incoming["transition"] == HAND:
        return {"kind": "action_match", "scene": "same", "basis": ["action"], "exit": "手指向右转动钥匙",
                "entry": "手腕停住", "method": HAND, "link": "手指向右转动钥匙，转完后手腕停住。"}
    return {"kind": "graphic_match", "basis": ["visual"], "exit": "钥匙孔圆边",
            "entry": "挂锁铜环", "method": MATCH,
            "match": "左上角的钥匙孔圆边切到同位置的挂锁铜环，以两个不同物件的圆形相接。"}


def fixture_prompt_receipt(state, item, role):
    record = state["items"][item]
    receipt = {"item": item, "role": role, "stamp": record["stamp"],
               "prompt_skill_sha256": record["prompt_skill"]["sha256"]}
    if item == "text" and (identity := record.get("sound_audit", {}).get("copy_identity")):
        receipt["copy_identity"] = identity
    if item.startswith("shots:"):
        source = review_sources(record)
        receipt.update(header="钥匙留在桌边。", tail=source["tail"], shots=[])
        for shot in source["shots"]:
            row = {key: shot[key] for key in ("shot", "start", "end", "visible", "sound")}
            row["cut"] = f"看清“{shot['visible']}”的落点，再接本镜声栏“{shot['sound']}”。"
            if record.get("transition_review"):
                first_action = shot["visible"].partition("。")[0]
                row["photo"] = {"mode": "fixed", "quote": shot["move"], "frame": shot["camera"],
                                "purpose": f"保持本镜取景，看清“{first_action}”时手和钥匙的位置。"}
                if shot["shot"] > 1:
                    row["edge"] = fixture_edge(shot)
            receipt["shots"].append(row)
        return receipt

    segments = state["segments"]
    parts = {name: review_sources(state["items"]["shots:" + name])["shots"] for name in segments}
    first, last = segments[0], segments[-1]
    opening, ending = parts[first][0], parts[last][-1]
    if role == "story":
        turn = parts[first][len(parts[first]) // 2]
        checks = [("opening", first, opening, "visible", "先看钥匙落点。"),
                  ("turn", first, turn, "sound", "这拍由甲说出钥匙的位置。")]
    else:
        checks = [("continuity", first, opening, "staging", "甲在门旁，钥匙在画面内。"),
                  ("voice", first, opening, "sound", "开口的是甲，起声位置与正文相符。")]
        receipt["joins"] = [
            {"left": left, "right": right, "left_quote": parts[left][-1]["visible"],
             "right_quote": parts[right][0]["staging"], "reason": "下一段转到新的藏钥匙地点。",
             "handoff": "前一段交代钥匙，后一段先交代甲和门的位置。"}
            for left, right in zip(segments, segments[1:])]
        if record.get("transition_review"):
            for join in receipt["joins"]:
                join["edge"] = fixture_edge(parts[join["right"]][0])
    checks.append(("ending", last, ending, "visible", "最后一拍保留拿钥匙的手。"))
    receipt["checks"] = [
        {"kind": kind, "segment": segment, "shot": shot["shot"], "quote": shot[field],
         "observation": observation} for kind, segment, shot, field, observation in checks]
    return receipt


def repair_fixture_args(project, op, arguments, directory):
    from repair_approval import project_stamp
    args = list(map(str, arguments))
    if (op not in ("submit", "choose", "segments", "timing", "quality") or
            not (project / pilot.STATE).is_file() or "--repair-approval" in args):
        return args
    state = pilot.read(project)
    get = lambda name: args[args.index(name) + 1]
    item = "project"
    stamp = project_stamp(state)
    if op == "submit" and "--replace" in args:
        item = target = get("--item")
        stamp = get("--replace")
        action = "replace"
    elif op == "choose":
        item, action, target = "source", "choose", get("--route")
        stamp = state["items"][item]["stamp"]
    elif op == "segments" and "--merge" in args:
        action, target = "merge", "+".join(args[args.index("--merge") + 1:args.index("--merge") + 3])
    elif op == "quality" and "--source-resolution" in args:
        try:
            target = pilot.resolution(get("--source-resolution"))
        except ValueError:
            return args
        action = "quality"
    elif op == "timing":
        parsed = pilot.cli().parse_args([op, "--project", str(project), *args])
        try:
            change = pilot.timing_change(state, parsed)
        except ValueError:
            return args
        action = "timing"
        target = json.dumps(change, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    else:
        return args
    path = directory / "repair-fixture.json"
    path.write_text(json.dumps({"schema": "china-pilot/repair-approval/1", "decision": "approved",
                                "user_message": {"ref": "synthetic-test-message", "quote": "批准所列返修范围。"},
                                "scopes": [{"project_id": state["project_id"], "item": item,
                                            "stamp": stamp, "action": action, "target": target,
                                            "issue": "回归试例", "scope": "在测试工作区完成该条目"}]},
                               ensure_ascii=False), encoding="utf8")
    return args + ["--repair-approval", str(path)]


class PilotTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.project = self.work / "工作文件夹" / "专属流程"
        self.source = self.file("来源记录.md", "第一章：明月拿着钥匙，问父亲要回自家的房。")
        self.parser = pilot.cli()

    def file(self, name, content):
        path = self.work / name
        path.write_text(content, encoding="utf-8")
        return path

    def call(self, op, *arguments):
        args = [op, "--project", str(self.project), *repair_fixture_args(self.project, op, arguments, self.work)]
        return pilot.run(self.parser.parse_args(args))

    def init(self, entry="novel", goal="text", source=None, *extra):
        return self.call("init", "--entry", entry, "--goal", goal, "--title", "示例书",
                         "--source", source or self.source, *extra)

    def adopt_fixture(self, **segments):
        self.source.write_text(SILENT_SCRIPT + "".join(fixture_script(name, duration)
                               for name, duration in segments.items()), encoding="utf8")

    def final_copy(self, note=""):
        current = pilot.read(self.project)
        keys = [f"shots:{name}" for name in current["segments"]]
        if not all(key in current["items"] for key in keys):
            return None
        parts = [single(current["items"][key]["files"][0]["path"]).rstrip("\n") for key in keys]
        blocks = "\n\n".join(f"```text\n{part}\n```" for part in parts) + "\n"
        return f"{note}\n\n{blocks}" if note else blocks

    def submit(self, item, *extra, path=None):
        if path is None:
            filename = item.replace(":", "-") + ".md"
            path = self.work / filename
            if item == "text" and (whole := self.final_copy()) is not None:
                self.file(filename, whole)
            if not path.exists():
                text = "本轮成果 " + item
                if item == "script":
                    current = pilot.read(self.project)
                    plan = current["timing"]["segment_plan_seconds"]
                    text = SILENT_SCRIPT + "".join(fixture_script(name, plan.get(name, 5)) for name in current["segments"])
                if item.startswith("shots:"):
                    name = item.split(":")[1]
                    plan = pilot.read(self.project)["timing"]["segment_plan_seconds"]
                    text = workflow_segment(name, plan.get(name, 5))
                self.file(filename, text)
        if item == "script" and "--scope" not in extra:
            route = pilot.read(self.project)["route"]
            from screenplay import analyze_script
            try:
                screenplay = analyze_script(path)
            except ValueError:
                screenplay = {"actions": [], "dialogue": []}
            raw = pilot.novel_lines(self.source)
            scope = {"source": str(self.source), "basis": "synopsis" if route == "synopsis" else "first_chapter",
                     "bounds": [1, len(raw)], "basis_evidence": "首章原文首末行",
                     "beats": [{"event": "讨回自家房", "lines": [1, len(raw)], "scene": "1-1",
                                "script_lines": [r["source_line"] for r in screenplay["actions"] + screenplay["dialogue"]]}],
                     "dialogue": []}
            for cue in screenplay["dialogue"]:
                locator = next(i for i, row in enumerate(raw, 1) if cue["line"] in row)
                scope["dialogue"].append({"script_line": cue["source_line"], "speaker": cue["speaker"],
                                          "lines": [locator, locator], "column": raw[locator - 1].index(cue["line"]) + 1,
                                          "source_text": cue["line"]})
            extra += ("--scope", self.file("取材.json", json.dumps(scope, ensure_ascii=False)))
        if item == "direction" and pilot.read(self.project)["entry"] == "script" and "--scene-thoughts" not in extra:
            if self.source.read_text(encoding="utf8").startswith("第一章：明月"):
                notes = {"duration_seconds": 60, "scenes": [{"source": str(self.source), "lines": [1, 1],
                         "cast": ["明月"], "analysis": ["无｜甲递钥匙，观众从收手看出她已改主意。"], "dialogue": []}]}
                extra += ("--scene-thoughts", self.file("逐场心声.json", json.dumps(notes)))
        return self.call("submit", "--item", item, "--file", path, "--author", "本段执笔人", *extra)

    def vote(self, key, role, stamp, *extra):
        state = pilot.read(self.project)
        script = state["items"].get("script", {})
        record = state["items"].get(key, {})
        if (key.startswith("sample:") or key == "roughcut") and record.get("files", [{}])[0].get("video"):
            if "--decision" not in extra or extra[extra.index("--decision") + 1] == "pass":
                extra += ("--seen-heard",)
        if (record.get("prompt_skill") and record["stamp"] == stamp and "--evidence" not in extra
                and ("--decision" not in extra or extra[extra.index("--decision") + 1] == "pass")):
            receipt = fixture_prompt_receipt(state, key, role)
            extra += ("--evidence", self.file(f"审阅-{stamp}-{role}.json", json.dumps(receipt, ensure_ascii=False)))
        if (role == "story" and key == "script" and script.get("scene_audit")
                and "--evidence" not in extra and "--decision" not in extra):
            evidence = {"stamp": stamp, "opening": "开门接钥匙", "ending": "乙拿到钥匙", "key_actions": [],
                        "scenes": [{"scene": scene, "seconds": script["screenplay"]["duration_seconds"],
                                    "observation": "甲递钥匙，乙接住。"} for scene in script["screenplay"]["scenes"]]}
            extra += ("--evidence", self.file(f"审阅-{stamp}.json", json.dumps(evidence, ensure_ascii=False)))
        return self.call("review", "--item", key, "--role", role, "--stamp", stamp,
                         "--reviewer", role + "复核人", "--note", REVIEW,
                         *(("--pacing", "fits") if key in ("text", "final") else ()), *extra)

    def accept(self, key, *extra, path=None):
        submitted = self.submit(key, *extra, path=path)
        for role in pilot.roles_for(key):
            self.vote(key, role, submitted["stamp"])
        return submitted["stamp"]

    def clip(self):
        probe = Path(pilot.ffprobe_path())
        ffmpeg = shutil.which("ffmpeg") or str(probe.with_name("ffmpeg" + probe.suffix))
        if not Path(ffmpeg).is_file():
            self.skipTest("需要 FFmpeg 才能生成测试用影音")
        clip = self.work / "画面一秒声音三秒.mp4"
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                        "color=red:s=32x24:r=5:d=1", "-f", "lavfi", "-i",
                        "sine=frequency=200:duration=3", "-c:v", "mpeg4", "-c:a", "aac", str(clip)],
                       check=True, capture_output=True)
        return clip

    def test_text_two_roles_and_local_revision(self):
        with self.source.open("a", encoding="utf8") as out:
            out.write("\n" + fixture_script("A", 30) + fixture_script("B", 30))
        begun = self.init("novel", "text", self.source, "--route", "episode", "--why",
                          "第一章当场要回房产", "--segments", "A", "B")
        self.call("timing", "--plan", "A=30", "B=30")
        self.assertFalse(begun["goal_complete"])
        for key in ("script", "direction", "assets", "shots:A", "shots:B"):
            self.accept(key)
        assembled = self.submit("text")["stamp"]
        self.vote("text", "story", assembled)
        with self.assertRaisesRegex(ValueError, "不同的人"):
            self.vote("text", "continuity", assembled, "--reviewer", "story复核人")
        frozen = pilot.read(self.project)
        story = fixture_prompt_receipt(frozen, "text", "story")
        replay = self.file("错岗回执.json", json.dumps(story, ensure_ascii=False))
        state_file = self.project / pilot.STATE
        before = state_file.read_bytes()
        with self.assertRaisesRegex(ValueError, "岗位|role"):
            self.vote("text", "continuity", assembled, "--evidence", replay)
        self.assertEqual(before, state_file.read_bytes())
        partial = self.call("status")
        self.assertFalse(partial["goal_complete"])
        self.assertEqual(partial["items"]["text"]["needs"], ["continuity"])
        self.vote("text", "continuity", assembled)
        self.assertTrue(self.call("status")["goal_complete"])
        a = partial["items"]["shots:A"]["stamp"]
        b = partial["items"]["shots:B"]["stamp"]
        self.file("shots-A.md", workflow_segment("A", 30, picture="第1镜只修正拿钥匙的手。"))
        drift = self.call("status")
        self.assertEqual(drift["items"]["shots:A"]["state"], "stale")
        self.assertEqual(drift["items"]["shots:B"]["stamp"], b)
        self.assertEqual(drift["items"]["shots:B"]["state"], "approved")
        self.assertFalse(drift["goal_complete"])
        with self.assertRaisesRegex(ValueError, "replace"):
            self.submit("shots:A")
        version = self.accept("shots:A", "--replace", a)
        with self.assertRaisesRegex(ValueError, "版本"):
            self.vote("shots:A", "continuity", a)
        self.assertNotEqual(a, version)
        revised = self.call("status")
        self.assertEqual(revised["items"]["text"]["changed_inputs"], ["shots:A"])
        self.accept("text", "--replace", assembled)
        self.assertTrue(self.call("status")["goal_complete"])
        self.assertFalse(any(k.startswith("sample:") for k in revised["items"]))

    def test_review_and_status_report_transition_counts_with_a_performance_hold(self):
        self.adopt_fixture(main=4)
        self.init("script", "text", self.source, "--target-seconds", "4")
        self.call("timing", "--plan", "main=4")
        self.accept("direction")
        self.accept("assets")
        draft = workflow_segment("main", 4).replace("0—2秒", "0—3秒").replace("2—4秒", "3—4秒")
        draft = draft.replace("镜头：中景，平视。", "镜头：中景，平视，留镜至“手腕停住”。", 1)
        draft = draft.replace(MATCH, HAND)
        self.accept("shots:main", path=self.file("长镜稿.txt", draft))
        stamp = self.submit("text")["stamp"]
        self.vote("text", "story", stamp)
        reviewed = self.vote("text", "continuity", stamp)
        self.assertEqual(reviewed["state"], "approved")
        expected = {"cuts_reviewed": 1}
        self.assertEqual(reviewed["transition_stats"], expected)
        self.assertEqual(self.call("status")["items"]["text"]["transition_stats"], expected)

    def test_new_prompt_submission_requires_ordered_ten_columns_and_live_sound_lanes(self):
        self.adopt_fixture(main=2)
        self.init("script")
        self.accept("direction")
        self.accept("assets")
        good = workflow_segment("main", 2)
        cases = [
            ("漏转场", good.replace("转场：直接入画。\n", ""), "缺栏"),
            ("错栏序", good.replace("衔接：开篇。\n转场：直接入画。", "转场：直接入画。\n衔接：开篇。"), "次序"),
            ("用旁白代独白", good.replace("独白：无", "旁白：无"), "十个栏目|十栏"),
            ("额外第十一栏", good.replace("独白：无", "独白：无\n  旁白：讲述后来发生的事。"), "十栏以外"),
            ("叙述藏进声栏", good.replace("独白：无", "独白：叙述旁白为观众介绍她的来历。"), "叙述旁白"),
        ]
        state_file = self.project / pilot.STATE
        before = state_file.read_bytes()
        for label, text, expected in cases:
            with self.subTest(label=label):
                with self.assertRaisesRegex(ValueError, expected):
                    self.submit("shots:main", path=self.file("错误稿.txt", text))
                self.assertEqual(state_file.read_bytes(), before)
        self.assertEqual(self.submit("shots:main", path=self.file("十栏.txt", good))["state"], "awaiting_review")

    def test_five_or_more_generation_segments_need_a_merge_review(self):
        for count in (1, 3, 4, 5, 6, 7):
            with self.subTest(count=count):
                self.project = self.work / f"{count}段项目"
                self.source = self.file(f"{count}段剧本.md", "")
                segments = ["A", "B", "走廊", "门边", "台阶", "侧门", "回廊"][:count]
                self.adopt_fixture(**{name: 2 for name in segments})
                self.init("script", "text", self.source, "--segments", *segments, "--target-seconds", str(count * 2))
                self.call("timing", "--plan", *(name + "=2" for name in segments))
                self.accept("direction")
                self.accept("assets")
                source_bytes = self.source.read_bytes()
                plan = self.call("prompt-job", "--segment", "A")["segment_plan_review"]
                self.assertEqual(plan["count"], count)
                self.assertEqual(plan["review_required"], count >= 5)
                for name in segments:
                    self.accept("shots:" + name)
                stamp = self.submit("text")["stamp"]
                brief = self.call("brief", "--item", "text", "--role", "continuity")
                self.assertEqual("segment_review" in brief["message"], count >= 5)
                self.assertNotIn("segment_review", self.call("brief", "--item", "text", "--role", "story")["message"])
                self.vote("text", "story", stamp)
                frozen = pilot.read(self.project)
                data = fixture_prompt_receipt(frozen, "text", "continuity")
                self.assertNotIn("segment_review", data)
                self.assertEqual(len(data["joins"]), count - 1)
                if count >= 5:
                    state_file = self.project / pilot.STATE
                    before = state_file.read_bytes()
                    observed = "A末的钥匙孔圆边与B开头的挂锁铜环分别取景。两种锁件各自占据左上角，独立构图后才能精确对位。"
                    cases = (None, {"left": "A", "right": segments[2], "result": "keep_separate", "reason": observed},
                             {"left": "A", "right": "B", "result": "keep_separate", "reason": "两个部分都很好所以沿用。"},
                             {"left": "A", "right": "B", "reason": observed},
                             {"left": "A", "right": "B", "result": "merge",
                              "reason": "A的钥匙孔圆边能与B的挂锁铜环对位，两拍可合在同一张卡里。"})
                    for review in cases:
                        bad = dict(data)
                        if review:
                            bad["segment_review"] = review
                        evidence = self.file("合段复核.json", json.dumps(bad, ensure_ascii=False))
                        with self.assertRaises(ValueError):
                            self.vote("text", "continuity", stamp, "--evidence", evidence)
                        self.assertEqual(state_file.read_bytes(), before)
                    data["segment_review"] = {"left": "A", "right": "B", "result": "keep_separate",
                                              "reason": observed + " 手指向右转动钥匙后还要保留跨卡读回。"}
                evidence = self.file(f"{count}段终审.json", json.dumps(data, ensure_ascii=False))
                self.assertEqual(self.vote("text", "continuity", stamp, "--evidence", evidence)["state"], "approved")
                self.assertTrue(self.call("status")["goal_complete"])
                self.assertEqual(self.source.read_bytes(), source_bytes)

    def test_merge_returned_paper_segments_preserves_history_and_admits_new_cut(self):
        names = ["A", "B", "走廊", "门边", "台阶"]
        self.adopt_fixture(**{name: 2 for name in names})
        self.init("script", "text", self.source, "--segments", *names, "--pilot-segment", "B", "--target-seconds", "10")
        self.call("timing", "--plan", *(name + "=2" for name in names))
        self.accept("direction")
        self.accept("assets")
        for name in names:
            self.accept("shots:" + name)
        stamp = self.submit("text")["stamp"]
        self.vote("text", "story", stamp)
        self.vote("text", "continuity", stamp, "--decision", "revise", "--pacing", "revise",
                  "--note", "A段末到B段首｜两卡可合｜钥匙孔圆边对到挂锁铜环，可以放在同卡｜合并并重排声窗")
        old = pilot.read(self.project)
        state_file = self.project / pilot.STATE
        original = state_file.read_bytes()
        for pair in (("B", "A"), ("A", "走廊"), ("A", "A")):
            with self.subTest(pair=pair), self.assertRaisesRegex(ValueError, "相邻"):
                self.call("segments", "--merge", *pair)
            self.assertEqual(original, state_file.read_bytes())
        result = self.call("segments", "--merge", "A", "B")
        state = pilot.read(self.project)
        archived = state["history"][-1]
        self.assertEqual(archived["merged_segments"], ["A", "B"])
        self.assertEqual(archived["old_segments"], names)
        self.assertEqual(archived["old_pilot_segment"], "B")
        self.assertEqual(archived["old_timing"], old["timing"])
        self.assertEqual(archived["records"], {key: old["items"][key] for key in ("shots:A", "shots:B", "text")})
        self.assertEqual(state["pilot_segment"], "A")
        self.assertEqual(result["segments"], ["A", *names[2:]])
        self.assertEqual(result["timing"]["segment_plan_seconds"], {name: 2 for name in names[2:]})
        for key, record in state["items"].items():
            self.assertEqual(record, old["items"][key])
            self.assertEqual(result["items"][key]["state"], "approved")
        self.assertNotIn("shots:B", result["items"])
        self.assertEqual(result["items"]["shots:A"]["state"], "pending")
        self.assertEqual(result["items"]["text"]["blocked_by"], ["shots:A"])
        with self.assertRaises(ValueError):
            self.vote("shots:A", "continuity", old["items"]["shots:A"]["stamp"])
        self.call("timing", "--plan", "A=4")
        cut = workflow_segment("A", 4).replace("钥匙放在A2处。", "钥匙放在B1处。")
        renewed = self.accept("shots:A", path=self.file("合并的A段.txt", cut))
        self.assertNotEqual(renewed, archived["records"]["shots:A"]["stamp"])
        self.accept("text", path=self.file("合段后的整稿.md", self.final_copy("原五段合为四段，按新段序读完钥匙交接。")))
        self.assertTrue(self.call("status")["goal_complete"])
        self.assertIn(archived, pilot.read(self.project)["history"])

    def test_merge_refuses_change_once_a_sample_is_registered(self):
        self.adopt_fixture(A=2, B=2, 门边=2)
        self.init("script", "sample", self.source, "--segments", "A", "B", "门边")
        self.call("timing", "--plan", "A=2", "B=2", "门边=2")
        self.accept("direction")
        self.accept("assets")
        self.accept("shots:A")
        self.submit("sample:A", path=self.clip())
        path = self.project / pilot.STATE
        original = path.read_bytes()
        with self.assertRaisesRegex(ValueError, "实片"):
            self.call("segments", "--merge", "B", "门边")
        self.assertEqual(path.read_bytes(), original)

    def test_adopted_script_can_defer_segment_plan_and_skip_novel(self):
        self.adopt_fixture(房内=5, 门外=5)
        started = self.init("script")
        self.assertNotIn("script", started["items"])
        self.call("segments", "--segments", "房内", "门外")
        self.accept("direction")
        self.accept("assets")
        before = (self.project / pilot.STATE).read_bytes()
        handoff = self.call("prompt-job", "--segment", "房内")
        self.assertEqual(handoff["segment"], "房内")
        self.assertEqual(handoff["adopted_script"], pilot.file_ref(self.source))
        self.assertEqual(set(handoff["materials"]), {"source", "direction", "assets"})
        self.assertEqual((self.project / pilot.STATE).read_bytes(), before)
        self.accept("shots:房内")
        with self.assertRaisesRegex(ValueError, "段号"):
            self.call("segments", "--segments", "C")
        data = self.call("status")
        self.assertEqual(data["segments"], ["房内", "门外"])
        self.assertFalse(data["goal_complete"])

    def test_prompt_job_reads_reviewed_novel_script_and_current_templates(self):
        self.source.write_text("第一章：甲把钥匙递给乙，乙接住。\n" + fixture_script("A", 5), encoding="utf-8")
        self.init("novel", "text", self.source, "--route", "episode", "--why", "首章交还钥匙", "--segments", "A")
        self.call("timing", "--plan", "A=5")
        script_stamp = self.accept("script")
        self.accept("direction")
        assets = self.submit("assets")["stamp"]
        state_file = self.project / pilot.STATE
        before = state_file.read_bytes()
        with self.assertRaisesRegex(ValueError, "assets"):
            self.call("prompt-job", "--segment", "A")
        with self.assertRaisesRegex(ValueError, "段号"):
            self.call("prompt-job", "--segment", "B")
        self.assertEqual(state_file.read_bytes(), before)

        self.vote("assets", "continuity", assets)
        before = state_file.read_bytes()
        job = self.call("prompt-job")
        self.assertEqual(state_file.read_bytes(), before)
        self.assertEqual(job["generation_duration_mode"], "智能时长")
        self.assertEqual(job["timing"]["segment_plan_seconds"], {"A": 5})
        self.assertEqual(job["materials"]["script"]["stamp"], script_stamp)
        self.assertEqual(job["materials"]["source"]["files"], [pilot.file_ref(self.source)])
        self.assertEqual(job["adopted_script"], pilot.file_ref(self.work / "script.md"))
        self.assertEqual(job["materials"]["script"]["audit_inputs"]["scope"], pilot.file_ref(self.work / "取材.json"))
        skill = job["prompt_skill"]
        self.assertEqual(skill["sha256"], pilot.file_ref(skill["path"])["sha256"])
        deps = {ref["ref"]: ref for ref in skill["dependencies"]}
        self.assertIn("drama-prompt-generator/SKILL.md", deps)
        for filename in ("prompt_presentation.py", "prompt_workflow.py"):
            ref = deps["drama-prompt-generator/scripts/" + filename]
            self.assertEqual(ref["sha256"], pilot.file_ref(ref["path"])["sha256"])
        from live_action_text import SOURCE_TEXT_TAIL
        self.assertEqual(job["writing_template"]["SOURCE_TEXT_TAIL"], SOURCE_TEXT_TAIL)
        self.assertIn("9:16", job["writing_template"]["UNIFIED_OPENING"])

    def test_writing_template_picks_up_changed_generic_source_and_reports_tail_drift(self):
        from live_action_text import SOURCE_TEXT_TAIL
        scripts = self.work / "通用技能" / "scripts"
        scripts.mkdir(parents=True)
        dep = {"ref": "drama-prompt-generator/SKILL.md", "path": str(scripts.parent / "SKILL.md")}
        skill = {"dependencies": [dep]}
        opening = scripts / "prompt_presentation.py"
        tail = scripts / "prompt_workflow.py"
        tail.write_text(f"SOURCE_TEXT_TAIL = {SOURCE_TEXT_TAIL!r}", encoding="utf-8")
        for text in ("同源统一开场一", "更新后的统一开场二"):
            opening.write_text(f"UNIFIED_OPENING = {text!r}", encoding="utf-8")
            self.assertEqual(pilot.writing_template(skill),
                             {"UNIFIED_OPENING": text, "SOURCE_TEXT_TAIL": SOURCE_TEXT_TAIL})
        tail.write_text("SOURCE_TEXT_TAIL = '改版后约束'", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "段尾已更新"):
            pilot.writing_template(skill)

    def test_workflow_resolution_default_override_and_legacy_status(self):
        self.assertEqual(self.init("script")["generation_resolution"], "480P")
        self.assertEqual(self.call("quality", "--source-resolution", "720p")["generation_resolution"], "720P")
        with self.assertRaisesRegex(ValueError, "画质"):
            self.call("quality", "--source-resolution", "unknown")
        self.assertEqual(self.call("status")["generation_resolution"], "720P")
        legacy = pilot.read(self.project)
        legacy.pop("generation_resolution")
        legacy.pop("require_hd_for_delivery")
        pilot.save(self.project, legacy)
        self.assertEqual(self.call("status")["generation_resolution"], "480P")
        self.assertNotIn("generation_resolution", pilot.read(self.project))

    def test_generation_requires_current_high_risk_original_review(self):
        self.adopt_fixture(A=5, B=5, D=5)
        self.init("script", "draft", self.source, "--segments", "A", "B", "D",
                  "--pilot-segment", "B", "--max-seconds", "20")
        for key in ("direction", "assets", "shots:A", "shots:B", "shots:D"):
            self.accept(key)
        quote = {"observed_at": "当前读回时间", "evidence": "隔离用例的报价证据", "model": "模型A",
                 "duration_mode": "智能时长", "resolution": "480P", "runs": 1, "points": 411}

        def gate(segment, task_state="never_submitted", *extra):
            state = pilot.read(self.project)
            platform = self.file("同卡回读.json", json.dumps({
                "schema": "china-pilot/platform-generation/1", "pilot_project_id": state["project_id"],
                "segment": segment, "shots_stamp": state["items"]["shots:" + segment]["stamp"],
                "card": {"project_id": 1, "series_id": 2, "storyboard_id": 3},
                "observed_at": "test-readback", "task_state": task_state,
                "task_id": 17 if task_state != "never_submitted" else None, "quote": quote,
            }))
            return self.call("generation-check", "--segment", segment, "--standalone",
                             "--platform-readback", platform, *extra)
        self.assertEqual(gate("B")["status"], "ready")
        with self.assertRaisesRegex(ValueError, "待用户批准"):
            gate("B", "failed")
        with self.assertRaisesRegex(ValueError, "正在运行或结果不明"):
            gate("B", "running")
        state = pilot.read(self.project)
        media_plan = self.file("单卡原片处置.json", json.dumps(dict(
            schema="china-pilot/media-triage/1", project_id=state["project_id"], segment="B",
            adopted_version=state["items"]["shots:B"]["stamp"], defect="submit_failed",
            location="B卡", evidence="测试回执", disposition="no_media",
            source_task="17", task_status="failed", next_check="核回读及报价")))
        approved = self.file("单卡重试批准.json", json.dumps({
            "schema": "china-pilot/repair-approval/1", "decision": "approved",
            "user_message": {"ref": "synthetic-generation-message", "quote": "批准只重试任务17。"},
            "scopes": [{"project_id": state["project_id"], "item": "shots:B",
                        "stamp": state["items"]["shots:B"]["stamp"], "target": "17",
                        "action": "retry", "issue": "首笔失败", "scope": "只重试任务17一次",
                        "media_plan_sha256": hashlib.sha256(media_plan.read_bytes()).hexdigest(),
                        "max_points": 420, "generation_config": {
                            k: quote[k] for k in ("model", "duration_mode", "resolution", "runs")
                        }}]
        }))
        with self.assertRaisesRegex(ValueError, "批准"):
            gate("B", "failed", "--repair-action", "retry", "--repair-target", "1:2:3",
                 "--repair-approval", approved)
        checked = gate("B", "failed", "--repair-action", "retry", "--repair-target", "17",
                       "--repair-approval", approved, "--media-plan", media_plan)
        self.assertEqual((checked["status"], checked["prior_task"], checked["current_quote"]["points"]),
                         ("ready", "17", 411))
        quote["points"] = 421
        with self.assertRaisesRegex(ValueError, "超出用户批准"):
            gate("B", "failed", "--repair-action", "retry", "--repair-target", "17",
                 "--repair-approval", approved, "--media-plan", media_plan)
        quote["points"] = 412
        for segment in ("A", "D"):
            with self.assertRaisesRegex(ValueError, "高风险 B 段原片"):
                gate(segment)
        source = self.clip()
        with self.assertRaisesRegex(ValueError, "仅登记高风险"):
            self.submit("sample:A", "--pilot-original", path=source)
        stamp = self.submit("sample:B", "--pilot-original", path=source)["stamp"]
        with self.assertRaisesRegex(ValueError, "高风险 B 段原片"):
            gate("A")
        self.vote("sample:B", "continuity", stamp)
        self.assertEqual(gate("A")["status"], "ready")
        self.assertEqual(gate("D")["status"], "ready")
        with self.assertRaisesRegex(ValueError, "高清完成回执"):
            self.submit("sample:D", path=source)
        source.write_bytes(b"replaced")
        with self.assertRaisesRegex(ValueError, "高风险 B 段原片"):
            gate("D")

    def test_only_selected_enhanced_file_replaces_raw_sample_for_delivery(self):
        self.adopt_fixture(main=5)
        self.assertEqual(self.init("script", "sample", self.source, "--source-resolution", "1080P")["generation_resolution"], "1080P")
        for key in ("direction", "assets", "shots:main"):
            self.accept(key)
        sample = self.clip()
        stamp = self.accept("sample:main", path=sample)
        state = self.call("extend", "--goal", "draft")
        self.assertEqual(state["items"]["sample:main"]["state"], "revision_requested")
        # An independent local video stands in for the completed result in this offline test.
        enhanced = self.work / "高清结果.mp4"
        ffmpeg = shutil.which("ffmpeg") or str(Path(pilot.ffprobe_path()).with_name("ffmpeg" + Path(pilot.ffprobe_path()).suffix))
        subprocess.run([ffmpeg, "-v", "error", "-i", str(sample), "-vf", "scale=64:48",
                        "-c:v", "mpeg4", "-c:a", "copy", str(enhanced)], check=True)
        def put(receipt, media=enhanced):
            ref = self.file("平台高清回执.json", json.dumps(receipt))
            return self.submit("sample:main", "--replace", stamp, "--hd-receipt", ref, path=media)
        with self.assertRaisesRegex(ValueError, "高清完成回执"):
            self.submit("sample:main", "--replace", stamp, path=enhanced)
        good = {"status": "completed", "segment": "main", "selected_source": "source-7",
                "hd_result": "enhanced-2", "sha256": pilot.file_ref(enhanced)["sha256"]}
        for change in ({"status":"processing"}, {"segment":"B"}, {"hd_result":"source-7"}, {"sha256":"wrong"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                put(dict(good, **change))
        with self.assertRaisesRegex(ValueError, "不能重标"):
            put(dict(good, sha256=pilot.file_ref(sample)["sha256"]), sample)
        saved = put(good)
        self.assertEqual(saved["platform_hd"]["hd_result"], "enhanced-2")

    def test_route_reason_and_link_to_online_reading(self):
        with self.assertRaisesRegex(ValueError, "why"):
            self.init("novel", "text", self.source, "--route", "synopsis")
        url = "https://example.com/fiction"
        with self.source.open("a", encoding="utf8") as out:
            out.write("\n" + fixture_script("main", 5))
        self.init("novel", "text", self.source, "--url", url)
        with self.assertRaisesRegex(ValueError, "choose"):
            self.submit("script")
        self.call("choose", "--route", "synopsis", "--why", "开篇铺垫，第三章逼还钥匙。")
        version = self.accept("script")
        self.assertEqual(self.submit("script")["stamp"], version)
        changed = self.call("choose", "--route", "episode", "--why", "已核第一章有当面冲突。")
        self.assertEqual(changed["items"]["script"]["state"], "stale")
        self.assertEqual(changed["source_url"], url)
        self.assertIn("第一章", changed["route_reason"])
        self.assertEqual(changed["items"]["source"]["file"], str(self.source))
        with patch.dict(os.environ, {"CHINA_LIVE_ACTION_TESTER": "示例测试人"}):
            configured = self.call("status")
        self.assertEqual(configured["expected_tester"], "示例测试人")
        with patch.dict(os.environ, {"CHINA_LIVE_ACTION_TESTER": ""}):
            unconfigured = self.call("status")
        self.assertIsNone(unconfigured["expected_tester"])

    def test_script_requires_per_scene_performance_and_thought_decision(self):
        self.init("novel", "text", self.source, "--route", "episode", "--why", "演出交钥匙")
        script = self.file("排演.md", "取钥匙、递钥匙、取走。")
        with self.assertRaisesRegex(ValueError, "全剧估演"):
            self.submit("script", path=script)
        script.write_text(SILENT_SCRIPT.replace("心声分析", "遗漏"), encoding="utf8")
        with self.assertRaises(ValueError):
            self.submit("script", path=script)
        from screenplay import analyze_script, compare_to_shots
        line = "甲｜后配｜2-3.5秒｜她知道了。｜第一章末句｜乙尚未听见她的猜测。"
        body = SILENT_SCRIPT.replace("60秒", "10秒").replace("无｜乙接稳才松开手。", line)
        script.write_text(body, encoding="utf8")
        result = self.submit("script", path=script)["screenplay"]
        self.assertEqual(result["monologue_seconds"], 1.5)
        self.assertEqual(result["thoughts"][0]["mode"], "post")
        with self.assertRaisesRegex(ValueError, "采用|心声"):
            compare_to_shots(result, [sample_segment()], None)
        compare_to_shots(result, [sample_segment()], {"intervals": [
            {"mode": "post", "speaker": "甲", "line": "她知道了。"}]})
        script.write_text(body.replace("2-3.5秒", "2-5秒"), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "20%"):
            analyze_script(script)
        script.write_text(body.replace("后配", "对白"), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "心声"):
            analyze_script(script)

    def test_actor_markdown_script_preserves_scene_ids_source_lines_and_voice_types(self):
        novel = self.file("小说.txt", "第一章 取钥匙\n甲摊开手。乙在门外说：等一下。")
        self.init("novel", "text", novel, "--route", "episode", "--why", "按第一章演取钥匙")
        body = ("# EP001 取钥匙\n\n## EP001-SC007 内 · 门边 · 日\n\n"
                "<!-- 不进入表演正文\n甲（旧）：我先走。\n-->\n\n甲摊开手。\n\n"
                "[OS] 乙：等一下。\n\n[VO] 甲：她认出钥匙了。\n")
        script = self.file("演员正文.md", body)
        notes = {"source_sha256": pilot.file_ref(script)["sha256"], "duration_seconds": 60,
                 "scenes": [{"scene": "EP001-SC007", "cast": ["甲", "乙"],
                             "analysis": ["甲｜随片｜3-4秒｜她认出钥匙了。｜原著当时的判断｜决定留在门边。"]}]}
        def save(data):
            return self.file("导演交接.json", json.dumps(data, ensure_ascii=False))
        scope = {"source": str(novel), "basis": "first_chapter", "bounds": [1, 2],
                 "basis_evidence": "本章到第二行结束", "beats": [
                     {"event": "甲摊手，乙在门外说话", "lines": [2, 2], "scene": "EP001-SC007",
                      "script_lines": [9, 11]}],
                 "dialogue": [{"script_line": 11, "speaker": "乙", "lines": [2, 2],
                               "column": 12, "source_text": "等一下。"}]}
        scope_path = self.file("真人取材.json", json.dumps(scope, ensure_ascii=False))
        with self.assertRaisesRegex(ValueError, "同版导演交接"):
            self.submit("script", "--scope", scope_path, path=script)
        with self.assertRaisesRegex(ValueError, "source_sha256"):
            self.submit("script", "--scope", scope_path, "--scene-thoughts", save({**notes, "source_sha256": "旧"}), path=script)
        with self.assertRaisesRegex(ValueError, "演员本人当下心声"):
            missing = {**notes, "scenes": [{**notes["scenes"][0], "analysis": ["无｜动作演清。"]}]}
            self.submit("script", "--scope", scope_path, "--scene-thoughts", save(missing), path=script)
        state = self.submit("script", "--scope", scope_path, "--scene-thoughts", save(notes), path=script)
        result = state["screenplay"]
        self.assertEqual(result["scenes"], ["EP001-SC007"])
        self.assertEqual(result["actions"], [{"scene": "EP001-SC007", "source_line": 9}])
        self.assertEqual(result["scene_locations"][0]["lines"], [3, 13])
        self.assertEqual([(d["speaker"], d["line"], d["source_line"], d["spoken_mode"]) for d in result["dialogue"]],
                         [("乙", "等一下。", 11, "offscreen")])
        self.assertEqual([(d["speaker"], d["line"], d["source_line"]) for d in result["thoughts"]],
                         [("甲", "她认出钥匙了。", 13)])
        self.assertEqual(script.read_text(encoding="utf8"), body)
        from screenplay import adopted_thoughts
        references = [pilot.file_ref(novel), pilot.file_ref(script)]
        with self.assertRaisesRegex(ValueError, "须为首份已定剧本来源"):
            adopted_thoughts(references, notes)
        self.assertEqual(adopted_thoughts(references[::-1], notes), result)

    def test_adopted_script_catches_repeated_spoken_line(self):
        from screenplay import analyze_script, check_segment_lines, compare_to_shots
        from live_action_text import analyze_segment
        script = self.file("排演.md", SILENT_SCRIPT + "甲（急说）：吐出来！\n")
        result = analyze_script(script)
        line = "本镜1秒起，甲：“吐出来！”"
        part = sample_segment(dialogue=line)
        compare_to_shots(result, [part], None)
        check_segment_lines(result, analyze_segment(part))
        with self.assertRaisesRegex(ValueError, "A段分镜01"):
            check_segment_lines(result, analyze_segment(sample_segment(dialogue="本镜1秒起，甲：“另一句话。”")))
        with self.assertRaisesRegex(ValueError, "B段分镜01"):
            compare_to_shots(result, [part, sample_segment("B", dialogue=line)], None)

    def test_existing_screenplay_keeps_original_and_covers_each_scene(self):
        self.source.write_text("1-1 日 内 屋里\n甲隔门说——请留步。\n1-2 日 外 门口\n乙递钥匙。", encoding="utf8")
        original = self.source.read_bytes()
        self.init("script")
        self.call("timing", "--plan", "main=2")
        with self.assertRaisesRegex(ValueError, "scene-thoughts"):
            self.submit("direction")
        scene = {"source": str(self.source), "lines": [1, 2], "cast": ["甲"],
                 "analysis": ["无｜甲隔着门看乙的手。"],
                 "dialogue": [{"speaker": "甲", "text": "请留步。", "line_number": 2}]}
        def notes(rows):
            return self.file("附记.json", json.dumps({"duration_seconds":10,"scenes":rows}))
        with self.assertRaisesRegex(ValueError, "第3行"):
            self.submit("direction", "--scene-thoughts", notes([scene]))
        with self.assertRaisesRegex(ValueError, "跨越两个场头"):
            self.submit("direction", "--scene-thoughts", notes([dict(scene, lines=[1,4])]))
        last = dict(scene, lines=[3,4], cast=["乙"], dialogue=[],
                    analysis=["乙｜后配｜3-4秒｜她没换锁。｜第4行｜钥匙没配新齿。"])
        bad_line = dict(scene, dialogue=[{"speaker": "甲", "text": "留下来。", "line_number": 2}])
        with self.assertRaisesRegex(ValueError, "找不到按顺序出现的原句"):
            self.submit("direction", "--scene-thoughts", notes([bad_line, last]))
        approved = self.submit("direction", "--scene-thoughts", notes([scene,last]))
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual(approved["screenplay"]["monologue_seconds"], 1)
        self.assertEqual(approved["screenplay"]["dialogue"][0]["line"], "请留步。")
        self.vote("direction", "story", approved["stamp"])
        self.accept("assets")
        wrong = self.file("错声主.txt", sample_segment("main", duration=2, dialogue="本镜0—1秒，乙：“请留步。”")
                          .replace("音频：甲｜", "音频：乙｜"))
        with self.assertRaisesRegex(ValueError, "声主、顺序或次数"):
            self.submit("shots:main", path=wrong)
        part = workflow_segment("main", 2).replace("钥匙放在main1处。", "请留步。")
        self.accept("shots:main", path=self.file("台本.txt", part))
        with self.assertRaisesRegex(ValueError, "心声分析"):
            self.submit("text")
        self.assertEqual(self.source.read_bytes(), original)

    def test_existing_script_with_scene_analysis_needs_no_sidecar(self):
        self.source.write_text(SILENT_SCRIPT + "甲：等一下。", encoding="utf8")
        self.init("script")
        direction = self.submit("direction")
        self.assertEqual(direction["screenplay"]["monologue_seconds"], 0)
        self.assertEqual(direction["screenplay"]["dialogue"][0]["line"], "等一下。")

    def test_scene_notes_cannot_hide_known_speaker_by_omitting_cast(self):
        self.source.write_text(SILENT_SCRIPT + "甲：等一下。", encoding="utf8")
        self.init("script")
        scene = {"source": str(self.source), "lines": [2, 6], "cast": ["乙"],
                 "analysis": ["无｜乙握紧钥匙。"], "dialogue": []}
        notes = self.file("notes.json", json.dumps({"duration_seconds": 60, "scenes": [scene]}))
        with self.assertRaisesRegex(ValueError, "漏列可识别的对白"):
            self.submit("direction", "--scene-thoughts", notes)

    def test_frozen_master_import_checks_refs_and_takes_episode_one(self):
        narrative = "第1集 A段\n门厅\n甲伸手。\n【对白｜甲】给我。\n第2集 A段\n【旁白｜乙】若干天后。"
        self.source = self.file("总控台本.txt", narrative)
        master = self.file("master.json", json.dumps({"schema": "script-master/1", "snapshot": "current",
                                                    "episodes": [1, 2], "readable_text": narrative}))
        data = {"status": "SCRIPT_MASTER_FROZEN", "snapshot_id": "current", "episodes": ["1", "2"],
                "master": pilot.file_ref(master), "readable_script": pilot.file_ref(self.source)}
        receipt = self.file("receipt.json", json.dumps(data))
        character_notes = self.file("角色附件.md", "甲伸出的是右手。")
        self.init("script", "text", self.source, "--source", character_notes)
        scene = {"source": str(self.source), "lines": [1, 4], "cast": ["甲"], "analysis": ["无｜直接伸手。"]}
        notes = self.file("notes.json", json.dumps({"duration_seconds": 60, "scenes": [scene]}))
        receipt.write_text(json.dumps(dict(data, episodes=["2"])), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "集号"):
            self.submit("direction", "--scene-thoughts", notes, "--frozen-script", receipt)
        receipt.write_text(json.dumps(data), encoding="utf8")
        stamp = self.submit("direction", "--scene-thoughts", notes, "--frozen-script", receipt)
        self.assertEqual([cue["line"] for cue in stamp["screenplay"]["dialogue"]], ["给我。"])
        self.vote("direction", "story", stamp["stamp"])
        original = character_notes.read_bytes()
        character_notes.write_text("甲改用左手。", encoding="utf8")
        self.assertEqual(self.call("status")["items"]["source"]["state"], "stale")
        character_notes.write_bytes(original)
        master.write_text("{}", encoding="utf8")
        self.assertEqual(self.call("status")["items"]["direction"]["state"], "stale")
        with self.assertRaisesRegex(ValueError, "master 文件已变化"):
            self.submit("direction", "--scene-thoughts", notes, "--frozen-script", receipt)

    def test_review_needs_locator_expectation_observation_and_action(self):
        self.init("script")
        step = self.submit("assets")
        with self.assertRaisesRegex(ValueError, "四栏"):
            self.vote("assets", "continuity", step["stamp"], "--note", "无问题")
        result = self.vote("assets", "continuity", step["stamp"], "--decision", "pending",
                           "--note", "道具P1｜应能看清木柄｜仅有说明未见图｜待图到齐后审")
        self.assertEqual(result["state"], "awaiting_review")
        actual_image = "明月人物母图.webp｜定稿应保留原图衣领｜已打开母图核到同一衣领｜通过"
        self.assertEqual(self.vote("assets", "continuity", step["stamp"], "--note", actual_image)["state"], "approved")

    def test_two_reviews_can_arrive_after_one_returns_the_frozen_text(self):
        self.adopt_fixture(main=5)
        self.init("script", "text", self.source, "--target-seconds", "5")
        self.call("timing", "--plan", "main=5")
        for key in ("direction", "assets", "shots:main"):
            self.accept(key)
        stamp = self.submit("text", "--author", "汇总人")["stamp"]
        with self.assertRaisesRegex(ValueError, "段分镜作者"):
            self.vote("text", "story", stamp, "--reviewer", "本段执笔人")
        first = self.vote("text", "story", stamp, "--decision", "revise", "--pacing", "revise")
        self.assertEqual((first["state"], first["needs"]), ("revision_requested", ["continuity"]))
        second = self.vote("text", "continuity", stamp)
        self.assertEqual((second["state"], second["returned_by"], second["needs"]),
                         ("revision_requested", ["story"], []))
        self.assertFalse(self.call("status")["goal_complete"])
        for decision in ("pass", "pending"):
            with self.assertRaisesRegex(ValueError, "已退回"):
                self.vote("text", "story", stamp, "--decision", decision)
        updated = self.file("整集修订.md", self.final_copy("收尾位置复核：乙握住钥匙之后，按同版分镜执行。"))
        fresh = self.submit("text", "--replace", stamp, "--author", "汇总人", path=updated)
        self.assertEqual(fresh["needs"], ["story", "continuity"])
        with self.assertRaisesRegex(ValueError, "版本"):
            self.vote("text", "continuity", stamp)
        self.vote("text", "continuity", fresh["stamp"])
        self.assertEqual(self.vote("text", "story", fresh["stamp"])["state"], "approved")

    def test_identical_text_receipt_retry_keeps_current_roughcut(self):
        self.adopt_fixture(main=5)
        self.init("script", "final", self.source, "--target-seconds", "5")
        self.call("timing", "--plan", "main=5")
        for key in ("direction", "assets", "shots:main"):
            self.accept(key)
        stamp = self.accept("text")
        clip = self.clip()
        hd = self.file("高清回执.json", json.dumps({"segment": "main", "status": "completed",
                       "selected_source": "original", "hd_result": "enhanced", "sha256": pilot.file_ref(clip)["sha256"]}))
        self.accept("sample:main", "--hd-receipt", hd, path=clip)
        self.accept("roughcut", path=clip)
        saved = (self.project / pilot.STATE).read_bytes()
        self.vote("text", "continuity", stamp)
        self.assertEqual((self.project / pilot.STATE).read_bytes(), saved)
        self.assertEqual(self.call("status")["items"]["roughcut"]["state"], "approved")
        self.vote("text", "continuity", stamp, "--decision", "pending")
        self.assertNotEqual(self.call("status")["items"]["roughcut"]["state"], "approved")

    def test_draft_goal_requires_editable_draft_receipt(self):
        clip = self.clip()
        state = self.init("footage", "draft", clip)
        self.assertEqual(state["terminal"], "roughcut")
        with self.assertRaisesRegex(ValueError, "原生草稿回执"):
            self.submit("roughcut", path=clip)
        receipt = self.file("草稿回执.json", "{}")
        with self.assertRaises((ValueError, KeyError)):
            self.submit("roughcut", path=receipt)
        with patch("jianying.verify_draft_receipt", return_value={"duration_us": 1500000, "video_end_us": 1000000}) as readback:
            self.accept("roughcut", path=receipt)
            self.assertTrue(self.call("status")["goal_complete"])
            readback.assert_called_with(receipt, state["project_id"], [clip])
        self.assertFalse(self.call("status")["goal_complete"])

    def test_reviewer_independence_ref_files_and_rejection(self):
        self.init("script")
        report = self.file("独立意见.md", "第3镜钥匙需留在明月手中。")
        submitted = self.submit("assets")
        stamp = submitted["stamp"]
        with self.assertRaisesRegex(ValueError, "不同"):
            self.vote("assets", "continuity", stamp, "--reviewer", "本段执笔人")
        with self.assertRaisesRegex(ValueError, "角色"):
            self.vote("assets", "story", stamp)
        self.vote("assets", "continuity", stamp, "--evidence", report)
        report.unlink()
        self.assertEqual(self.call("status")["items"]["assets"]["state"], "awaiting_review")
        self.vote("assets", "continuity", stamp, "--decision", "revise")
        self.assertEqual(self.call("status")["items"]["assets"]["state"], "revision_requested")
        with self.assertRaisesRegex(ValueError, "作者"):
            self.submit("assets", "--replace", stamp, "--author", "别名")
        new_asset = self.file("资产改稿.md", "钥匙在明月右手。")
        self.accept("assets", "--replace", stamp, path=new_asset)
        self.assertEqual(self.call("status")["items"]["assets"]["state"], "approved")

    def test_extend_draft_keeps_track_review_and_separately_checks_final_playback(self):
        from test_jianying import JianyingGateTest, jy, write_json
        media = JianyingGateTest()
        media.setUp()
        self.addCleanup(media.doCleanups)
        media.project = self.init("footage", "draft", media.input, "--target-seconds", "1")["project_id"]
        media.graph["tracks"][0]["id"] = "main"
        media.graph["duration"] = 1_500_000
        write_json(media.file, media.graph)
        track_receipt = self.work / "原生轨道回执.json"
        write_json(track_receipt, jy.draft_receipt(media.draft, media.project, [media.input]))
        stamp = self.accept("roughcut", path=track_receipt)
        resumed = self.call("extend", "--goal", "final")
        self.assertEqual(resumed["items"]["roughcut"]["state"], "approved")
        self.assertEqual(resumed["timing"]["roughcut_actual_seconds"], 1)
        self.assertFalse(resumed["goal_complete"])
        media.graph["duration"] = 1_000_000
        write_json(media.file, media.graph)
        self.assertEqual(self.call("status")["items"]["roughcut"]["state"], "stale")
        write_json(track_receipt, jy.draft_receipt(media.draft, media.project, [media.input]))
        self.accept("roughcut", "--replace", stamp, path=track_receipt)
        ledger = self.file("实测零心声.json", json.dumps({"basis": "measured", "intervals": [],
                               "export_sha256": pilot.file_ref(media.export)["sha256"]}))
        receipt = self.work / "成片回执.json"
        payload, playback_log = media.prepare()
        playback = jy.read_json(playback_log)
        for heard in (False, True):
            write_json(playback_log, dict(playback, heard_full=heard))
            payload["review"] = jy.fingerprint(playback_log)
            write_json(receipt, payload)
            if not heard:
                with self.assertRaisesRegex(ValueError, "实际听"):
                    self.submit("final", "--receipt", receipt, "--ledger", ledger, path=media.export)
            else:
                staged = self.submit("final", "--receipt", receipt, "--ledger", ledger, path=media.export)
                self.assertEqual(staged["needs"], ["edit"])
                self.vote("final", "edit", staged["stamp"])
        self.assertTrue(self.call("status")["goal_complete"])

    def test_atomic_replace_and_repeat_init(self):
        initial = self.init("script")
        with self.assertRaisesRegex(ValueError, "已经存在"):
            self.init("script")
        with patch.object(os, "replace", side_effect=OSError("存盘失败")):
            with self.assertRaises(OSError):
                self.submit("assets")
        self.assertEqual(self.call("status"), initial)
        self.assertFalse(list(self.project.glob(".pilot-*")))
        command = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "pilot.py"),
                   "status", "--project", str(self.project)]
        result = subprocess.run(command, check=True, capture_output=True, encoding="utf-8")
        self.assertEqual(json.loads(result.stdout)["project_id"], initial["project_id"])

    def test_footage_sample_and_final_require_real_evidence(self):
        with self.assertRaisesRegex(ValueError, "已有实片"):
            self.init("footage", "text")
        with self.assertRaisesRegex(ValueError, "视频"):
            self.init("footage", "sample")
        clip = self.clip()
        started = self.init("footage", "sample", clip)
        with self.assertRaisesRegex(ValueError, "剪辑入口"):
            self.call("prompt-job")
        self.assertEqual(started["items"]["source"]["video_streams"][0]["duration_us"], 1_000_000)
        self.assertNotIn("text", started["items"])
        stamp = self.submit("sample:main", path=clip)["stamp"]
        self.assertFalse(self.call("status")["goal_complete"])
        self.vote("sample:main", "continuity", stamp)
        completed = self.call("status")
        self.assertTrue(completed["goal_complete"])
        self.assertEqual(completed["items"]["sample:main"]["video_streams"][0]["duration_us"], 1_000_000)
        self.call("extend", "--goal", "final")
        malformed = self.file("假草稿.json", "{}")
        with self.assertRaisesRegex(ValueError, "视频轨道"):
            self.submit("roughcut", path=malformed)
        self.accept("roughcut", path=clip)
        rough = self.call("status")["timing"]
        self.assertEqual(rough["roughcut_actual_seconds"], 1)
        self.assertEqual(rough["roughcut_duration_basis"], "video_stream")
        self.assertIsNone(rough["export_actual_seconds"])
        with self.assertRaisesRegex(ValueError, "回执"):
            self.submit("final", path=clip)
        with self.assertRaises((ValueError, KeyError)):
            self.submit("final", "--receipt", malformed, path=clip)
        self.assertFalse(self.call("status")["goal_complete"])
        empty = self.work / "空片.mp4"
        empty.touch()
        with self.assertRaisesRegex(ValueError, "非空"):
            self.submit("final", "--receipt", malformed, path=empty)

    def test_duration_from_video_packets_when_container_has_no_stream_duration(self):
        with patch.object(pilot, "probe_video", side_effect=[
            {"streams": [{"width": 16, "height": 16}]},
            {"packets": [{"pts_time": "2.2", "duration_time": "0.2"},
                         {"pts_time": "2.0", "duration_time": "0.2"}]},
        ]):
            self.assertEqual(pilot.video_stream("example")["duration_us"], 400_000)

    def test_final_state_validates_current_export_project_and_sources(self):
        clip = self.clip()
        started = self.init("footage", "final", clip, "--target-seconds", "1")
        self.accept("roughcut", path=clip)
        export = self.work / "导出.mp4"
        shutil.copyfile(clip, export)
        receipt = self.file("回执接口测试.json", "{}")
        expected = {"duration_us": 1_000_000, "music_mode": "none"}
        # Prove the controller binds and rechecks its evidence. Real receipt semantics
        # and rejection of malformed native screenshots are covered by test_jianying.
        with patch("jianying.verify_receipt", return_value=expected) as verifier:
            ledger = self.file("实测.json", json.dumps({"basis": "measured", "intervals": [],
                               "export_sha256": pilot.file_ref(export)["sha256"]}))
            stamp = self.submit("final", "--receipt", receipt, "--ledger", ledger, path=export)["stamp"]
            self.assertFalse(self.call("status")["goal_complete"])
            with self.assertRaisesRegex(ValueError, "pacing"):
                self.call("review", "--item", "final", "--stamp", stamp, "--role", "edit",
                          "--reviewer", "独立剪辑人", "--note", REVIEW)
            self.vote("final", "edit", stamp)
            done = self.call("status")
            self.assertTrue(done["goal_complete"])
            self.assertEqual(done["items"]["final"]["jianying"], expected)
            self.assertEqual(done["timing"]["export_actual_seconds"], 1)
            self.assertEqual(done["items"]["final"]["video_streams"][0]["duration_us"], 1_000_000)
            verifier.assert_called_with(receipt, export, started["project_id"], [clip])
            verifier.side_effect = ValueError("真实工程已变化")
            self.assertFalse(self.call("status")["goal_complete"])

    def test_maximum_final_uses_measured_video_duration(self):
        clip = self.clip()
        self.init("footage", "final", clip, "--max-seconds", "1.5")
        draft = self.accept("roughcut", path=clip)
        receipt = self.file("回执接口测试.json", "{}")
        ledger = self.file("实测.json", json.dumps({"basis": "measured", "intervals": [],
                           "export_sha256": pilot.file_ref(clip)["sha256"]}))
        with patch("jianying.verify_receipt", return_value={"duration_us": 1_000_000, "music_mode": "none"}):
            stamp = self.submit("final", "--receipt", receipt, "--ledger", ledger, path=clip)["stamp"]
            self.vote("final", "edit", stamp)
            self.assertTrue(self.call("status")["goal_complete"])
            self.call("timing", "--max-seconds", "0.9")
            self.accept("roughcut", "--replace", draft, path=clip)
            new = self.submit("final", "--receipt", receipt, "--ledger", ledger, "--replace", stamp, path=clip)["stamp"]
            with self.assertRaisesRegex(ValueError, "整集1秒，超过本项目上限0.9秒"):
                self.vote("final", "edit", new)

    def test_timing_target_estimates_and_affected_segments(self):
        self.adopt_fixture(A=30, B=2)
        result = self.init("script", "text", self.source, "--segments", "A", "B")
        self.assertEqual(result["timing"]["target_range_seconds"], [60, 90])
        self.assertIsNone(result["timing"]["planned_total_seconds"])
        self.call("timing", "--plan", "A=30")
        self.accept("assets")
        self.accept("direction")
        a = self.accept("shots:A")
        b_file = self.file("shots-B.md", workflow_segment("B", one_cue=True))
        b = self.accept("shots:B", path=b_file)
        whole = self.submit("text")["stamp"]
        with self.assertRaisesRegex(ValueError, "各段估时"):
            self.vote("text", "story", whole)
        now = self.call("timing", "--plan", "B=30")
        self.assertEqual(now["items"]["shots:A"]["state"], "approved")
        self.assertEqual(now["items"]["shots:B"]["changed_inputs"], ["timing"])
        self.assertEqual(now["timing"]["planned_total_seconds"], 60)
        self.assertIsNone(now["timing"]["export_actual_seconds"])
        self.file("shots-B.md", workflow_segment("B", 30, one_cue=True))
        self.accept("shots:B", "--replace", b)
        new = self.submit("text", "--replace", whole)["stamp"]
        with self.assertRaisesRegex(ValueError, "pacing"):
            self.call("review", "--item", "text", "--role", "story", "--stamp", new,
                      "--reviewer", "独立审稿人", "--note", REVIEW)
        self.vote("text", "story", new)
        self.vote("text", "continuity", new)
        self.assertTrue(self.call("status")["goal_complete"])
        altered = self.call("timing", "--target-seconds", "85")
        self.assertFalse(altered["goal_complete"])
        self.assertEqual(altered["timing"]["target_seconds"], 85)
        self.assertIsNone(altered["timing"]["target_range_seconds"])
        self.assertFalse(altered["timing"]["segment_plan_seconds"])
        self.assertEqual(altered["items"]["shots:A"]["stamp"], a)
        self.assertEqual(altered["items"]["source"]["state"], "approved")
        for invalid in ("0", "-2", "nan", "inf"):
            with self.assertRaises(ValueError):
                self.call("timing", "--target-seconds", invalid)
        with self.assertRaisesRegex(ValueError, "段号"):
            self.call("timing", "--plan", "G=12")
        self.assertEqual(self.call("status"), altered)

    def test_default_range_checks_full_text_at_both_edges(self):
        self.adopt_fixture(A=2, B=2, 走廊=2, 门边=2)
        self.init("script", "text", self.source, "--segments", "A", "B", "走廊", "门边")
        self.accept("assets")
        self.accept("direction")
        for duration in (59, 60, 73, 90, 91):
            with self.subTest(duration=duration):
                stamp = self.submit_budget_test_episode(duration)
                self.assertEqual(self.call("status")["timing"]["target_range_seconds"], [60, 90])
                if duration in (60, 73, 90):
                    self.vote("text", "story", stamp)
                else:
                    with self.assertRaisesRegex(ValueError, "60–90秒"):
                        self.vote("text", "story", stamp)
        fixed = self.call("timing", "--target-seconds", "60")["timing"]
        self.assertEqual(fixed["target_seconds"], 60)
        self.assertIsNone(fixed["target_range_seconds"])
        self.assertEqual(fixed["segment_plan_seconds"], {})

    def test_maximum_text_has_no_minimum_and_is_not_a_fixed_target(self):
        self.adopt_fixture(A=2, B=2, 走廊=2, 门边=2)
        started = self.init("script", "text", self.source, "--max-seconds", "90", "--segments", "A", "B", "走廊", "门边")
        self.assertIsNone(started["timing"]["target_seconds"])
        self.assertIsNone(started["timing"]["target_range_seconds"])
        self.assertEqual(started["timing"]["target_max_seconds"], 90)
        self.accept("assets")
        self.accept("direction")
        for duration in (42, 91):
            stamp = self.submit_budget_test_episode(duration)
            if duration == 42:
                self.vote("text", "story", stamp)
                self.vote("text", "continuity", stamp)
                self.assertTrue(self.call("status")["goal_complete"])
            else:
                with self.assertRaisesRegex(ValueError, "超过本项目上限90秒"):
                    self.vote("text", "story", stamp)
        restored = self.call("timing", "--range-seconds", "60", "90")["timing"]
        self.assertNotIn("target_max_seconds", restored)
        self.assertEqual(restored["target_range_seconds"], [60, 90])
        self.assertEqual(restored["segment_plan_seconds"], {})
        with self.assertRaisesRegex(ValueError, "下限须小于上限"):
            self.call("timing", "--range-seconds", "90", "60")

    def submit_budget_test_episode(self, duration):
        quarter = duration // 4
        lengths = {"A": quarter, "B": quarter, "走廊": quarter, "门边": duration - 3 * quarter}
        updated = self.call("timing", "--plan", *(f"{name}={length}" for name, length in lengths.items()))
        for name, length in lengths.items():
            item = "shots:" + name
            draft = self.file("shots-" + name + ".md", workflow_segment(name, length, one_cue=True))
            self.accept(item, *self.replacement(updated, item), path=draft)
        return self.submit("text", *self.replacement(updated, "text"))["stamp"]

    def test_single_generation_segment_cap_and_legacy_approval(self):
        self.adopt_fixture(A=2)
        self.init("script", "text", self.source, "--segments", "A", "--target-seconds", "30")
        self.call("timing", "--plan", "A=30.00")
        self.accept("direction")
        self.accept("assets")
        state_file = self.project / pilot.STATE
        before = state_file.read_bytes()
        for invalid in ("30.00000000000000001", "30.01", "32.65"):
            with self.assertRaisesRegex(ValueError, "A段 .*超过单个生成段的 30 秒"):
                self.call("timing", "--plan", "A=" + invalid)
            self.assertEqual(state_file.read_bytes(), before)
        oversized = self.file("shots-over-cap.md", workflow_segment("A", 32.65, one_cue=True))
        with self.assertRaisesRegex(ValueError, "A段 32.65 秒"):
            self.submit("shots:A", path=oversized)
        self.assertEqual(state_file.read_bytes(), before)

        self.accept("shots:A", path=self.file("shots-A.md", workflow_segment("A", 30, one_cue=True)))
        self.accept("text")
        self.assertTrue(self.call("status")["goal_complete"])

        # Simulate an older approval whose stored plan predates the hard cap.
        legacy = pilot.read(self.project)
        record = legacy["items"]["shots:A"]
        record["sound_audit"]["duration_seconds"] = 32.65
        pilot.save(self.project, legacy)
        before = state_file.read_bytes()
        result = self.call("status")
        self.assertEqual(result["items"]["shots:A"]["state"], "revision_requested")
        self.assertIn("A段 32.65 秒", result["items"]["shots:A"]["needs"][0])
        self.assertFalse(result["goal_complete"])
        self.assertEqual(state_file.read_bytes(), before)

    @staticmethod
    def replacement(status, item):
        stamp = status["items"][item].get("stamp")
        return ("--replace", stamp) if stamp else ()

    def test_legacy_read_does_not_invent_a_previous_target(self):
        self.init("script")
        self.accept("direction")
        old = pilot.read(self.project)
        del old["timing"]
        old["items"]["direction"].pop("time_scope")
        pilot.save(self.project, old)
        before = (self.project / pilot.STATE).read_bytes()
        status = self.call("status")
        self.assertEqual(status["timing"]["target_basis"], "legacy_unrecorded_current_default")
        self.assertIsNone(status["timing"]["planned_total_seconds"])
        self.assertEqual(status["items"]["direction"]["state"], "approved")
        self.assertEqual((self.project / pilot.STATE).read_bytes(), before)
        with self.assertRaisesRegex(ValueError, "旧档"):
            self.submit("assets")
        adopted = self.call("timing", "--target-seconds", "75")
        self.assertEqual(adopted["items"]["direction"]["state"], "stale")

    def test_roughcut_draft_reports_only_complete_video_timeline(self):
        clip = self.clip()
        self.init("footage", "final", clip)
        track = {"type": "video", "segments": [{"target_timerange": {"start": 500_000, "duration": 1_000_000}}]}
        audio = {"type": "audio", "segments": [{"target_timerange": {"start": 0, "duration": 4_000_000}}]}
        draft = self.file("粗剪.json", json.dumps({"tracks": [track, audio], "duration": 4_000_000}))
        result = self.submit("roughcut", path=draft)
        self.assertEqual(result["timing"]["roughcut_actual_seconds"], 1.5)
        self.assertEqual(result["timing"]["roughcut_duration_basis"], "draft_video_timeline")
        self.assertIsNone(result["timing"]["export_actual_seconds"])
        track["segments"].append({})
        self.file("粗剪.json", json.dumps({"tracks": [track, audio], "duration": 4_000_000}))
        changed = self.submit("roughcut", "--replace", result["stamp"], path=draft)
        self.assertIsNone(changed["timing"]["roughcut_actual_seconds"])

    def test_novel_source_audit_rejects_leaks_and_keeps_legacy_readable(self):
        self.source.write_text("第一章 门口\n甲进门。\n乙收回钥匙。\n乙问：“你去哪里？”\n甲离开。", encoding="utf8")
        self.init("novel", "text", self.source, "--route", "episode", "--why", "钥匙收回引出质问")
        body = ("全剧估演：60秒\n1-1 日 内 门口\n人物：甲、乙\n▲ 甲进门。\n▲ 乙收回钥匙。\n"
                "乙：你去哪里？\n▲ 甲离开。\n心声分析：无｜甲转身离开说明拒绝回答。\n")
        draft = self.file("严格转写.md", body)
        beats = [
            {"event": "进门", "lines": [2, 2], "scene": "1-1", "script_lines": [4]},
            {"event": "收回钥匙", "lines": [3, 3], "scene": "1-1", "script_lines": [5]},
            {"event": "质问后离去", "lines": [4, 5], "scene": "1-1", "script_lines": [6, 7]},
        ]
        cue = {"speaker": "乙", "script_line": 6, "lines": [4, 4], "column": 5, "source_text": "你去哪里？"}
        scope = {"source": str(self.source), "basis": "first_chapter", "basis_evidence": "完整第一章",
                 "bounds": [1, 5], "beats": beats, "dialogue": [cue]}

        def send(data, *args):
            return self.submit("script", "--scope", self.file("取材.json", json.dumps(data, ensure_ascii=False)),
                               *args, path=draft)

        draft.write_text(body.replace("乙：你", "甲：你"), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "声主"):
            send(scope)
        draft.write_text(body.replace("▲ 乙收回钥匙。", ""), encoding="utf8")
        missing = dict(scope, beats=[beats[0], beats[2]])
        dropped = send(missing)
        self.assertEqual(dropped["scene_audit"]["uncovered_source_lines"], [3])
        with self.assertRaisesRegex(ValueError, "第\\[3\\]行未对照"):
            self.vote("script", "story", dropped["stamp"])
        synopsis = self.call("choose", "--route", "synopsis", "--why", "取进门和质问线来演简介")
        selected = send(dict(missing, basis="synopsis"), "--replace", dropped["stamp"])
        self.assertEqual(selected["scene_audit"]["uncovered_source_lines"], [])
        self.vote("script", "story", selected["stamp"])
        self.assertEqual(synopsis["items"]["script"]["state"], "stale")

        self.call("choose", "--route", "episode", "--why", "锁首章完整转写")
        draft.write_text(body, encoding="utf8")
        pending = send(dict(scope, unresolved=[{"lines": [4, 4], "reason": "另有来源标声主待核"}]),
                       "--replace", selected["stamp"])
        with self.assertRaisesRegex(ValueError, "待核项"):
            self.vote("script", "story", pending["stamp"])
        good = send(scope, "--replace", pending["stamp"])
        self.vote("script", "story", good["stamp"])
        state = pilot.read(self.project)
        state["items"]["script"].pop("scene_audit")
        pilot.save(self.project, state)
        self.assertEqual(self.call("status")["items"]["script"]["state"], "approved")
        self.assertEqual(send(scope)["stamp"], good["stamp"])
        updated = send(scope, "--replace", good["stamp"])
        self.assertNotEqual(updated["stamp"], good["stamp"])
        self.assertEqual(send(scope)["stamp"], updated["stamp"])

    def test_synopsis_reordered_dialogue_must_locate_distinct_original_occurrences(self):
        original = "“等我。”过了一会，她又说：“等我。”"
        self.source.write_text("甲走进来。\n" + original + "\n“明天见。”", encoding="utf8")
        self.init("novel", "text", self.source, "--route", "synopsis", "--why", "先演告别再回忆两次等待")
        body = SILENT_SCRIPT.replace("甲把钥匙递给乙，乙接住。", "甲走进来。") + "甲：明天见。\n甲：等我。\n甲：等我。"
        draft = self.file("对白.md", body)
        cues = [
            {"script_line": 6, "speaker": "甲", "lines": [3, 3], "column": 2, "source_text": "明天见。"},
            {"script_line": 7, "speaker": "甲", "lines": [2, 2], "column": 2, "source_text": "等我。"},
            {"script_line": 8, "speaker": "甲", "lines": [2, 2], "column": 2, "source_text": "等我。"},
        ]
        scope = {"source": str(self.source), "basis": "synopsis", "basis_evidence": "原文1–3行演绎简介",
                 "bounds": [1, 3], "beats": [{"event": "走进、告别与回忆", "lines": [1, 3],
                 "scene": "1-1", "script_lines": [4, 6, 7, 8]}], "dialogue": cues}

        def send(*args):
            return self.submit("script", "--scope", self.file("取材.json", json.dumps(scope)), *args, path=draft)

        with self.assertRaisesRegex(ValueError, "原著位置重叠"):
            send()
        cues[-1].update(column=3, source_text="我。")
        draft.write_text(body.rsplit("甲：", 1)[0] + "甲：我。", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "原著位置重叠"):
            send()
        cues[-1]["change"] = "简介收尾重用上句尾字。"
        amended = send()
        del cues[-1]["change"]
        cues[-1].update(column=original.rindex("等我。") + 1, source_text="等我。")
        draft.write_text(body, encoding="utf8")
        distinct = send("--replace", amended["stamp"])
        self.assertEqual(distinct["state"], "awaiting_review")

    def test_novel_chapter_bounds_and_cross_chapter_authority(self):
        self.source.write_text("书名\n第一章 敲门\n她敲门。\n他递钥匙。\n\n第二章 饭碗\n她收碗。", encoding="utf8")
        self.init("novel", "text", self.source, "--route", "episode", "--why", "门口的选择。")
        scope = {"source": str(self.source), "basis": "first_chapter", "bounds": [2, 4],
                 "basis_evidence": "第2行标题到第4行还钥匙，第6行是下一章。",
                 "beats": [{"event": "敲门", "lines": [3, 3], "scene": "1-1", "script_lines": [4]},
                            {"event": "还钥匙", "lines": [4, 4], "scene": "1-1", "script_lines": [4]}],
                  "dialogue": []}
        script_file = self.file("采用稿.md", SILENT_SCRIPT)
        scope_path = self.work / "来源边界.json"
        def send(data, *extra):
            scope_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
            return self.submit("script", "--scope", scope_path, *extra, path=script_file)
        with self.assertRaisesRegex(ValueError, "完整第一章"):
            send(dict(scope, bounds=[3, 3]))
        with self.assertRaisesRegex(ValueError, "从开场到结尾"):
            send(dict(scope, beats=scope["beats"][:1]))
        outer = [{"event": "下一章收碗", "lines": [7, 7], "scene": "1-1", "script_lines": [4]}]
        cross = dict(scope, beats=scope["beats"] + outer)
        with self.assertRaisesRegex(ValueError, "超出本集"):
            send(cross)
        with self.assertRaisesRegex(ValueError, "明确授权"):
            send(dict(cross, authorized_ranges=[[7, 7]]))
        accepted = send(dict(cross, authorized_ranges=[[7, 7]], cross_chapter_authorization="用户指定保留下一章接碗。"))
        self.assertEqual(accepted["adaptation_scope"]["bounds"], [2, 4])
        scope_path.write_text("{}", encoding="utf8")
        self.assertEqual(self.call("status")["items"]["script"]["state"], "stale")
        self.call("choose", "--route", "synopsis", "--why", "用还钥匙与收碗两处演简介")
        summary = send(dict(cross, basis="synopsis", bounds=[2, 7]), "--replace", accepted["stamp"])
        self.assertEqual(summary["adaptation_scope"]["basis"], "synopsis")

    def test_specified_episode_takes_priority_over_chapters(self):
        self.source.write_text("第一集 门口\n第一章\n她敲门。\n第二章\n他开门。\n第二集\n走出门。", encoding="utf8")
        self.init("novel", "text", self.source, "--route", "episode", "--why", "原著有第一集。")
        scope = {"source": str(self.source), "basis": "first_chapter", "bounds": [2, 3],
                 "basis_evidence": "原著有分集",
                  "beats": [{"event": "敲门和开门", "lines": [2, 5], "scene": "1-1", "script_lines": [4]}],
                  "dialogue": []}
        path = self.file("分集证据.json", json.dumps(scope))
        script = self.file("已按模板转写.md", SILENT_SCRIPT)
        with self.assertRaisesRegex(ValueError, "分集边界"):
            self.submit("script", "--scope", path, path=script)
        path.write_text(json.dumps(dict(scope, basis="specified_episode", bounds=[1, 5])), encoding="utf8")
        self.assertEqual(self.submit("script", "--scope", path, path=script)["adaptation_scope"]["bounds"], [1, 5])

    def test_sample_cannot_reuse_a_hold_approval_after_the_following_card_changes(self):
        self.adopt_fixture(A=1, B=1)
        self.init("script", "sample", self.source, "--segments", "A", "B", "--pilot-segment", "A")
        self.call("timing", "--plan", "A=2.1", "B=1.4")
        self.accept("direction")
        self.accept("assets")
        a = workflow_segment("A", 1).replace("A段 1秒", "A段 2.1秒").replace("分镜01 0—1秒", "分镜01 0—2.1秒")
        method = "同一镜头不切镜，顺着她的手腕继续拍钥匙。"
        b = workflow_segment("B", 1).replace("B段 1秒", "B段 1.4秒").replace("分镜01 0—1秒", "分镜01 0—1.4秒")
        b = b.replace(HAND, method).replace("镜头：中景，平视。", "镜头：中景，平视。留镜至“钥匙孔圆边”。")
        stamp = self.submit("shots:A", path=self.file("A.txt", a))["stamp"]
        with self.assertRaisesRegex(ValueError, "超过2"):
            self.vote("shots:A", "continuity", stamp)
        right = self.file("B.txt", b)
        right_stamp = self.submit("shots:B", path=right)["stamp"]
        self.vote("shots:A", "continuity", stamp)
        self.assertEqual(self.call("status")["items"]["shots:A"]["state"], "approved")
        right.write_text(b.replace(method, HAND), encoding="utf-8")
        self.assertEqual(self.call("status")["items"]["shots:A"]["needs"], ["continuity"])
        self.submit("shots:B", "--replace", right_stamp, path=right)
        items = self.call("status")["items"]
        self.assertIn("shots:A", items["sample:A"]["blocked_by"])
        with self.assertRaisesRegex(ValueError, "超过2"):
            self.vote("shots:A", "continuity", stamp)

    def test_new_shots_depend_on_current_asset_reviews_and_reject_stale_master(self):
        self.adopt_fixture(A=5, B=5)
        self.init("script", "text", self.source, "--segments", "A", "B")
        self.call("timing", "--plan", "A=5", "B=5")
        self.accept("direction")
        with self.assertRaisesRegex(ValueError, "assets"):
            self.submit("shots:A")
        assets = self.accept("assets")
        a, b = self.accept("shots:A"), self.accept("shots:B")
        a_text = (self.work / "shots-A.md").read_text(encoding="utf8")
        b_text = (self.work / "shots-B.md").read_text(encoding="utf8")
        via = self.file("聚合.md", "```text\n" + b_text + "```\n```text\n" + a_text + "```")
        with self.assertRaisesRegex(ValueError, "已核准分段正文一致"):
            self.submit("text", path=via)
        via.write_text("```text\n" + a_text + "```\n```text\n" + b_text + "```", encoding="utf8")
        sound = self.submit("text", path=via)["sound_audit"]
        self.assertEqual([r["stamp"] for r in sound["segment_sources"]], [a, b])
        self.assertEqual(sound["monologue_seconds"], 0)
        self.vote("assets", "continuity", assets, "--note", "道具图1｜木柄钥匙｜重新核定钥匙是木柄。｜通过")
        self.assertEqual(self.call("status")["items"]["shots:A"]["changed_inputs"], ["assets"])
        self.assertFalse(self.call("status")["goal_complete"])

    def test_text_checks_voice_and_plan_from_actual_shot_files(self):
        line = "我还要进去吗？"
        self.source.write_text(SILENT_SCRIPT.replace("60秒", "10秒").replace("无｜乙接稳才松开手。",
                               f"甲｜随片｜0.1-2.1秒｜{line}｜第一场｜钥匙递出后仍在犹豫。")
                               + fixture_script("A", 5) + fixture_script("B", 5), encoding="utf8")
        self.init("script", "text", self.source, "--segments", "A", "B")
        self.call("timing", "--plan", "A=5", "B=5")
        self.accept("direction")
        self.accept("assets")
        spoken = workflow_segment("A", monologue="本段0.1—2.1秒，甲｜Audio1（随片内心，不张口）：“" + line + "”")
        head, first, second, remainder = spoken.split("\n\n", 3)
        second = second.replace("独白：无", "独白：本段2—2.1秒，甲｜Audio1 延续上一镜独白。")
        self.accept("shots:A", path=self.file("实际A.txt", "\n\n".join((head, first, second, remainder))))
        second = self.file("实际B.txt", workflow_segment("B", voice="Audio2"))
        b = self.accept("shots:B", path=second)
        with self.assertRaisesRegex(ValueError, "跨段不一致"):
            self.submit("text")
        second.write_text(workflow_segment("B"), encoding="utf8")
        self.accept("shots:B", "--replace", b, path=second)
        voice = {"segment": "A", "mode": "generated", "speaker": "甲", "line": line, "start": 0.1, "end": 2.11}
        ledger = self.file("计划.json", json.dumps({"basis": "plan", "intervals": [voice]}))
        with self.assertRaisesRegex(ValueError, "声窗表不一致"):
            self.submit("text", "--ledger", ledger)
        voice["end"] = 2.1
        ledger.write_text(json.dumps({"basis": "plan", "intervals": [voice]}), encoding="utf8")
        checked = self.submit("text", "--ledger", ledger)["sound_audit"]
        self.assertEqual((checked["duration_seconds"], checked["monologue_seconds"], checked["ratio"]), (10, 2, .2))
        ledger.unlink()
        self.assertEqual(self.call("status")["items"]["text"]["state"], "stale")

    def test_footage_only_final_binds_audio_windows_to_current_video(self):
        clip = self.clip()
        self.init("footage", "final", clip, "--target-seconds", "25")
        self.accept("roughcut", path=clip)
        receipt = self.file("实测回执.json", "{}")
        ledger = self.work / "全片实听.json"
        src_hash = pilot.file_ref(clip)["sha256"]
        def send(hash_value, end):
            voice = {"segment": "main", "mode": "post", "speaker": "女儿", "line": "真的？", "start": 0, "end": end}
            ledger.write_text(json.dumps({"basis": "measured", "intervals": [voice], "export_sha256": hash_value}), encoding="utf8")
            return self.submit("final", "--ledger", ledger, "--receipt", receipt, path=clip)
        with patch("jianying.verify_receipt", return_value={}):
            with self.assertRaisesRegex(ValueError, "ledger"):
                self.submit("final", "--receipt", receipt, path=clip)
            with self.assertRaisesRegex(ValueError, "export_sha256"):
                send("另一导出", .1)
            with self.assertRaisesRegex(ValueError, "20%"):
                send(src_hash, .201)
            report = send(src_hash, .2)["sound_audit"]
            self.assertEqual((report["basis"], report["duration_seconds"], report["ratio"]), ("measured", 1, .2))

    def test_new_shot_revisions_enforce_guard_and_leave_old_approval_untouched(self):
        self.adopt_fixture(main=5)
        self.init("script")
        self.accept("direction")
        self.accept("assets")
        no_guard = self.file("此前分镜.md", "第1镜：她听门后的说话声。")
        before = self.call("status")
        with self.assertRaises(ValueError):
            self.submit("shots:main", path=no_guard)
        self.assertEqual(self.call("status"), before)
        first = self.accept("shots:main")
        old = pilot.read(self.project)
        old["items"]["shots:main"]["files"] = [pilot.file_ref(no_guard)]
        old["items"]["shots:main"].pop("raw_prompt_rule")
        old["items"]["shots:main"].pop("prompt_skill")
        old["items"]["shots:main"].pop("transition_review", None)
        old["items"]["shots:main"].pop("review_contract")
        old["items"]["shots:main"]["upstream"].pop("assets")
        old["items"]["shots:main"].pop("upstream_reviews")
        old["items"]["shots:main"]["reviews"]["continuity"].pop("upstream")
        old["items"]["shots:main"]["reviews"]["continuity"]["evidence"] = None
        pilot.save(self.project, old)
        historical = (self.project / pilot.STATE).read_bytes()
        self.assertEqual(self.call("status")["items"]["shots:main"]["state"], "approved")
        self.assertEqual((self.project / pilot.STATE).read_bytes(), historical)
        changed = self.file("新分镜.txt", "第2镜：推门，门牌字保留。")
        with self.assertRaises(ValueError):
            self.submit("shots:main", "--replace", first, path=changed)
        self.assertEqual((self.project / pilot.STATE).read_bytes(), historical)
        for draft, message in (
            (sample_segment("main", duration=2, picture="门牌字保留。"), "缺可听见的角色对白"),
            (sample_segment("main", duration=2.01, dialogue="本镜0—1秒，甲：“别关门。”"), "超过2秒"),
        ):
            changed.write_text(draft, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, message):
                self.submit("shots:main", "--replace", first, path=changed)
            self.assertEqual((self.project / pilot.STATE).read_bytes(), historical)
        changed.write_text(workflow_segment("main", picture="推门，门牌字保留。"), encoding="utf-8")
        self.accept("shots:main", "--replace", first, path=changed)


if __name__ == "__main__":
    unittest.main()
