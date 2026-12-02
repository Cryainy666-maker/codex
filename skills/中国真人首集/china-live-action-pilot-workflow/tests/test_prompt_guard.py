import hashlib
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import prompt_guard as pg


def sample_segment(segment="A", duration=5, *, voice="自然中文，中音清楚", dialogue="无",
                   monologue="无", picture="她放下钥匙。"):
    audio = "无" if dialogue == "无" and monologue == "无" else "甲｜" + voice
    return f"""第1集 {segment}段 {duration}秒
9:16竖屏，写实电影影像，真人实拍。
本段必要约束：钥匙留在桌边。
出场角色：甲，候在门边。
群像参考：无
场景：门诊走廊。
道具：一枚钥匙。
音频：{audio}
全局场景：门诊走廊，日光从门口进来。
延续画面：不使用尾帧。
声音：按镜头保留脚步和门响。

分镜01 0—{duration}秒
衔接：开篇。
转场：直接入画。
镜头：中景，平视。
运镜：固定。
场景与站位：甲在走廊靠门的位置。
画面：{picture}
人声与动物声：无
音效：场内鞋底轻响。
独白：{monologue}
对白：{dialogue}

{pg.SOURCE_TEXT_TAIL}
{pg.FOOTER}
"""


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "A.txt"
        self.scene = "C1 看一眼药盒上的药名，留在走廊，门内有脚步声。台词：无。"
        self.good = sample_segment(picture=self.scene)
        self.source.write_text(self.good, encoding="utf-8")

    def test_new_shot_clock_enforces_two_seconds_in_default_check_and_prepare(self):
        prefix = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "prompt_guard.py")]
        for duration, expected in (("2.00", 0), ("2.01", 2)):
            self.source.write_text(sample_segment(duration=duration, dialogue="本镜0—1秒，甲：“等一下。”"),
                                   encoding="utf-8")
            for options in ([], ["--shot-timing"]):
                result = subprocess.run(prefix + ["check", "--file", str(self.source), *options],
                                        capture_output=True, text=True, encoding="utf-8", check=False)
                self.assertEqual(result.returncode, expected, result.stderr)
                if expected:
                    self.assertIn("A段分镜01 为2.01秒，超过2秒", result.stderr)
                elif options:
                    report = json.loads(result.stdout)
                    self.assertEqual(report["shot_review_seconds"], 2)
                    self.assertEqual(report["max_shot_seconds"], 2)
            out = self.root / f"试稿-{duration}.txt"
            result = subprocess.run(prefix + ["prepare", "--file", str(self.source), "--out", str(out)],
                                    capture_output=True, text=True, encoding="utf-8", check=False)
            self.assertEqual(result.returncode, expected, result.stderr)
            self.assertEqual(out.is_file(), expected == 0)
            if expected:
                historical = subprocess.run(prefix + ["check", "--file", str(self.source),
                                                         "--legacy-shot-dialogue-read-only"],
                                            check=True, capture_output=True)
                self.assertFalse(json.loads(historical.stdout)["shot_dialogue_checked"])

    def test_explicit_hold_uses_the_current_shot_picture_and_keeps_sound_and_duration_checks(self):
        picture = "她松开门把，指尖落回身侧。"
        camera = "中景，平视，留镜至“指尖落回身侧”。"
        line = "本段0—1.5秒，甲：“别走。”"
        part = sample_segment(duration="3.25", picture=picture, dialogue=line).replace("中景，平视。", camera)
        shot = pg.analyze_segment(part, shot_dialogue=True)["shots"][0]
        self.assertEqual(shot["hold_cue"], "指尖落回身侧")
        self.source.write_text(part, encoding="utf-8")
        out = self.root / "采用单段.txt"
        pg.prepare(self.source, out)
        self.assertEqual(out.read_text(encoding="utf-8"), part)
        command = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "prompt_guard.py"),
                   "check", "--file", str(out), "--shot-timing"]
        report = json.loads(subprocess.run(command, check=True, capture_output=True).stdout)
        self.assertEqual(report["performance_holds"],
                         [{"segment": "A", "shot": 1, "start": 0, "end": 3.25, "cue": "指尖落回身侧"}])
        self.assertNotIn("max_shot_seconds", report)
        for bad in ("留镜至", "留镜至“”", "留镜至“　”", "留镜至“。”", "留镜至“松”", "留镜至“指尖收拢”",
                    "留镜至“指尖落回身侧”又留镜至“她松开门把”", "不留镜至“她松开门把”", "留镜至“动作”"):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "留镜"):
                pg.guard(part.replace(camera, "中景，" + bad).replace(picture, picture + "动作。"), shot_dialogue=True)
        for bad, message in ((part.replace("3.25", "30.001"), "超过单个生成段"),
                             (part.replace("0—1.5秒，甲", "4—5秒，甲"), "正时长"),
                             (part.replace("0—1.5秒，甲", "0—1.5秒，乙"), "真实角色"),
                             (part.replace(line, "无"), "缺可听见")):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                pg.guard(bad, shot_dialogue=True)

    def test_historical_read_only_check_keeps_free_form_camera_notes(self):
        part = sample_segment(duration=2, dialogue="本镜0—1秒，甲：“好。”").replace("中景，平视。", "中景，留镜至移开视线。")
        self.source.write_text(part, encoding="utf-8")
        archived = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "prompt_guard.py"), "check",
                    "--file", str(self.source), "--legacy-shot-dialogue-read-only"]
        for flags in ([], ["--shot-timing"]):
            report = json.loads(subprocess.run(archived + flags, check=True, capture_output=True).stdout)
            self.assertFalse(report["shot_dialogue_checked"])
            self.assertEqual(report["performance_holds"], [])
        with self.assertRaisesRegex(ValueError, "画面实引"):
            pg.prepare(self.source, self.root / "新稿.txt")

    def test_speech_rate_reports_whole_sentence_across_cuts_and_flags_short_windows(self):
        onset = "本段0—2.2秒，甲：“那位家长，往后退，走旁边大门。”"
        carry = "本段2—2.2秒，甲接完上一镜原句。"
        clip = sample_segment(duration=3, dialogue=onset)
        row = clip[clip.index("分镜01"):clip.index(pg.SOURCE_TEXT_TAIL)].strip()
        first = row.replace("0—3秒", "0—2秒", 1)
        second = row.replace("分镜01 0—3秒", "分镜02 2—3秒").replace(onset, carry)
        self.source.write_text(clip.replace(row, first + "\n\n" + second), encoding="utf-8")
        command = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "prompt_guard.py"),
                   "pace", "--file", str(self.source)]
        result = subprocess.run(command, check=True, capture_output=True, text=True, encoding="utf-8")
        report = json.loads(result.stdout)
        self.assertEqual(report["units_per_second"], 5.5)
        self.assertEqual(len(report["lines"]), 1)
        line = report["lines"][0]
        self.assertEqual((line["spoken_units"], line["minimum_seconds"], line["status"]),
                         (12, 2.19, "可容纳净台词"))
        short = sample_segment(duration=2, dialogue="本镜0—0.5秒，甲：“走旁边大门。”")
        numeric = sample_segment(duration=2, dialogue="本镜0—1.2秒，甲：“加2。”")
        symbol = numeric.replace("加2", "看扁值+二")
        checked = pg.speech_rate_report([pg.analyze_segment(part) for part in (short, numeric, symbol)])
        self.assertEqual([item["status"] for item in checked["lines"]], ["声窗偏短", "核实际念法", "核实际念法"])

    def test_two_second_shot_clock_does_not_truncate_a_cross_cut_sentence(self):
        onset = "本镜0.4秒起，（现场对白）甲：“这把钥匙你明早记得交给她。”本镜末仍在说，切镜后接。"
        carry = "本镜0—1.8秒，（画外现场对白）甲接完上一镜同一句原话。"
        clip = sample_segment(duration=4, dialogue=onset)
        row = clip[clip.index("分镜01"):clip.index(pg.SOURCE_TEXT_TAIL)].strip()
        first = row.replace("0—4秒", "0—2秒")
        second = row.replace("分镜01 0—4秒", "分镜02 2—4秒").replace(onset, carry)
        scene = clip.replace(row, first + "\n\n" + second)
        self.assertEqual(pg.check_shot_timing(scene), 2)
        dialogue = pg.analyze_segment(scene, shot_dialogue=True)["dialogue"]
        self.assertEqual(len(dialogue), 1)
        self.assertEqual(dialogue[0]["line"], "这把钥匙你明早记得交给她。")

    def test_continuous_take_closes_on_the_real_cut_in_one_or_two_cards(self):
        line = "本镜0—0.3秒，甲：“好。”"
        picture = "她伸手，五指收回，合同仍在对方手里。"
        method = "同一镜头不切镜，从她的手跟到合同。"
        cue = "留镜至“五指收回，合同仍在对方手里”。"
        first = sample_segment("A", 2.1, dialogue=line, picture=picture)
        last = sample_segment("B", 1.4, dialogue=line, picture=picture).replace(
            "直接入画。", method).replace("镜头：中景，平视。", "镜头：中景，平视。" + cue)
        head, first_shot, tail = first.split("\n\n", 2)
        last_shot = last.split("\n\n", 2)[1].replace("分镜01 0—1.4秒", "分镜02 2.1—3.5秒")
        draft = "\n\n".join((head.replace("2.1秒", "3.5秒"), first_shot, last_shot, tail))
        self.assertEqual(pg.check_shot_timing(draft), 2)
        self.assertEqual(pg.audit_episode([first, last], shot_dialogue=True)["performance_holds"][0]["segment"], "B")
        for source in (draft.replace(cue, ""), draft.replace(method, "承接上一句对白。"),
                       draft.replace(method, "连续摄影"), draft.replace(method, "同一镜头不切镜，但随后硬切到合同。")):
            with self.subTest(source=source), self.assertRaisesRegex(ValueError, "超过2秒"):
                pg.check_shot_timing(source)
        with self.assertRaisesRegex(ValueError, "超过2秒"):
            pg.check_shot_timing(draft, historical=True)
        with self.assertRaisesRegex(ValueError, "超过2秒"):
            pg.audit_episode([first], complete=False, shot_dialogue=True)
        with self.assertRaisesRegex(ValueError, "合计3.5秒"):
            pg.audit_episode([first, last.replace(cue, "")], shot_dialogue=True)

    def test_every_shot_needs_spoken_words_new_check_and_prepare_but_old_readback_remains(self):
        self.source.write_text(sample_segment(duration=1, monologue="甲（随片内心，不张口）：“钥匙在这儿。”"),
                               encoding="utf-8")
        command = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "prompt_guard.py"),
                   "check", "--file", str(self.source)]
        blocked = subprocess.run(command, check=False, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(blocked.returncode, 2)
        self.assertIn("A段分镜01 独白须写本镜", blocked.stderr)
        output = self.root / "被拦的代填稿.txt"
        with self.assertRaisesRegex(ValueError, "独白须写"):
            pg.prepare(self.source, output)
        with self.assertRaisesRegex(ValueError, "独白须写"):
            pg.analyze_segment(sample_segment(
                duration=1, dialogue='本段0—0.9秒，甲：“我知道。”',
                monologue='甲（随片心声，不张口）：“钥匙在这儿。”'),
                shot_dialogue=True)
        with self.assertRaisesRegex(ValueError, "缺可听见"):
            pg.analyze_segment(sample_segment(duration=1), shot_dialogue=True)
        self.assertFalse(output.exists())
        historical = subprocess.run(command + ["--legacy-shot-dialogue-read-only"],
                                    check=True, capture_output=True)
        self.assertFalse(json.loads(historical.stdout)["shot_dialogue_checked"])

    def test_timed_synced_monologue_can_cover_a_shot_and_cross_a_cut(self):
        onset = '本段0—1.5秒，甲（随片心声，不张口）：“钥匙在这儿。”'
        carry = '本段1—1.5秒，甲接完上一镜同一句原话。'
        clip = sample_segment(duration=2, monologue=onset)
        row = clip[clip.index("分镜01"):clip.index(pg.SOURCE_TEXT_TAIL)].strip()
        first = row.replace("分镜01 0—2秒", "分镜01 0—1秒")
        second = row.replace("分镜01 0—2秒", "分镜02 1—2秒").replace(onset, carry)
        scene = clip.replace(row, first + "\n\n" + second)
        report = pg.analyze_segment(scene, shot_dialogue=True)
        self.assertFalse(report["dialogue"])
        self.assertEqual(len(report["monologues"]), 1)
        self.source.write_text(scene, encoding="utf-8")
        self.assertTrue(pg.prepare(self.source, self.root / "有心声.txt"))
        with self.assertRaisesRegex(ValueError, "前一处独白已结束"):
            pg.analyze_segment(scene.replace(onset, onset.replace("0—1.5", "0—1")), shot_dialogue=True)
        with self.assertRaisesRegex(ValueError, "续声超出已标明"):
            pg.analyze_segment(scene.replace(carry, carry.replace("1—1.5", "1—1.7")), shot_dialogue=True)
        with self.assertRaisesRegex(ValueError, "须写明确的起止声窗"):
            pg.analyze_segment(scene.replace(onset, onset.replace("0—1.5秒，", "0秒起，")),
                               shot_dialogue=True)
        fake = sample_segment(duration=1, monologue='本段0—0.8秒，甲（拟声）：“嗯。”')
        with self.assertRaisesRegex(ValueError, "拟声和气声"):
            pg.analyze_segment(fake, shot_dialogue=True)
        punctuation = sample_segment(duration=1, monologue='本段0—0.8秒，甲（叹气）：“……”')
        with self.assertRaisesRegex(ValueError, "须有可发声的词"):
            pg.analyze_segment(punctuation, shot_dialogue=True)
        self.assertEqual(pg.audit_episode([scene], complete=False)["monologue_seconds"], 1.5)
        with self.assertRaisesRegex(ValueError, "超过20%"):
            pg.audit_episode([scene])

    def test_per_shot_continuation_retains_original_onset_end_for_the_next_cut(self):
        onset = '本段0.8—2.4秒，甲（随片心声，不张口）：“钥匙还在这儿。”'
        clip = sample_segment(duration=3, monologue=onset)
        row = clip[clip.index("分镜01"):clip.index(pg.SOURCE_TEXT_TAIL)].strip()
        first = row.replace("分镜01 0—3秒", "分镜01 0—1秒")
        second = row.replace("分镜01 0—3秒", "分镜02 1—2秒").replace(
            onset, '本段1—2秒，甲延续上一镜原句。')
        third = row.replace("分镜01 0—3秒", "分镜03 2—3秒").replace(
            onset, '本段2—2.4秒，甲接完上一镜原句。')
        scene = clip.replace(row, "\n\n".join((first, second, third)))
        self.assertEqual(len(pg.analyze_segment(scene, shot_dialogue=True)["monologues"]), 1)

    def test_reaction_shot_keeps_speaker_and_has_positive_subsecond_audio_overlap(self):
        onset = '本镜0.2秒起，（现场对白）甲：“你明早把钥匙交给她。”'
        carry = '本段1.5—2.8秒，（画外现场对白）甲接完上一镜同一句原话。'
        clip = sample_segment(duration=3, dialogue=onset)
        row = clip[clip.index("分镜01"):clip.index(pg.SOURCE_TEXT_TAIL)].strip()

        def reaction(end, line=carry):
            first = row.replace("0—3秒", "0—2秒")
            second = row.replace("分镜01 0—3秒", f"分镜02 2—{end}秒").replace(onset, line)
            second = second.replace("镜头：中景", "镜头：纯反应：乙中景")
            return clip.replace(row, first + "\n\n" + second).replace("A段 3秒", f"A段 {end}秒")

        valid = pg.analyze_segment(reaction(2.8), shot_dialogue=True)
        self.assertEqual(len(valid["dialogue"]), 1)
        self.assertEqual(len(valid["shots"]), 2)
        with self.assertRaisesRegex(ValueError, "A段分镜02 纯反应镜默认至多0.8秒"):
            pg.analyze_segment(reaction(2.81), shot_dialogue=True)
        with self.assertRaisesRegex(ValueError, "纯反应镜默认至多"):
            pg.check_shot_timing(reaction(2.81))
        held = reaction(3).replace("纯反应：乙中景", "纯反应：乙中景，留镜至“她放下钥匙”")
        self.assertEqual(pg.analyze_segment(held, shot_dialogue=True)["shots"][1]["hold_cue"], "她放下钥匙")
        command = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "prompt_guard.py"),
                   "check", "--shot-timing", "--file", str(self.source)]
        self.source.write_text(reaction(2.8), encoding="utf-8")
        subprocess.run(command, check=True, capture_output=True)
        self.source.write_text(reaction(2.81), encoding="utf-8")
        blocked = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(blocked.returncode, 2)
        self.assertIn("纯反应镜默认至多0.8秒", blocked.stderr)
        self.source.write_text(reaction(3), encoding="utf-8")
        historical = subprocess.run(command + ["--legacy-shot-dialogue-read-only"],
                                    check=True, capture_output=True)
        self.assertEqual(json.loads(historical.stdout)["shot_timing_checked"], 2)
        for line in (carry.replace("1.5—2.8", "1.5—2"), carry.replace("1.5—2.8", "2—2"),
                     carry.replace("1.5—2.8", "3—3.2"), carry.replace("本段1.5—2.8秒，", "")):
            with self.subTest(line=line), self.assertRaisesRegex(ValueError, "A段分镜02 对白"):
                pg.analyze_segment(reaction(2.8, line), shot_dialogue=True)
        with self.assertRaisesRegex(ValueError, "对白起声早于本镜"):
            pg.analyze_segment(reaction(2.8, onset.replace("本镜0.2秒起", "本段1.8秒起")), shot_dialogue=True)

    def test_episode_reconciles_spoken_line_across_segment_boundary(self):
        first = sample_segment("A", 1, dialogue='本段0—1.4秒，甲：“钥匙给我。”')
        carry = sample_segment("B", 1, dialogue='本段0—0.4秒，甲接完上段原句。')
        self.assertEqual(pg.audit_episode([first, carry], shot_dialogue=True)["segments"], ["A", "B"])
        self.assertEqual(pg.audit_episode([carry], complete=False, shot_dialogue=True)["status"], "pending_episode")
        for parts, reason in (
            ([carry], "上一段末镜同一声主"),
            ([first], "超出整集结尾"),
            ([first, sample_segment("B", 1, dialogue='本段0—0.4秒，甲：“好。”')], "尚未说完"),
            ([first, carry.replace("甲", "乙")], "上一段末镜同一声主"),
            ([first.replace("1.4秒", "0.7秒"), carry], "段末切镜前结束"),
            ([first, carry.replace("0—0.4", "0—0.6")], "超过原句声明的终点"),
            ([first, carry.replace("0—0.4", "0.1—0.4")], "从段首接上"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                pg.audit_episode(parts, shot_dialogue=True)

    def test_finished_words_cannot_be_reused_to_cover_a_reaction_shot(self):
        onset = '本镜0—0.5秒，（现场对白）甲：“慢点。”'
        carry = '本镜0—0.5秒，（画外现场对白）甲接完上一镜同一句原话。'
        clip = sample_segment(duration=2, dialogue=onset)
        row = clip[clip.index("分镜01"):clip.index(pg.SOURCE_TEXT_TAIL)].strip()
        first = row.replace("0—2秒", "0—1秒")
        second = row.replace("分镜01 0—2秒", "分镜02 1—1.8秒").replace(onset, carry)
        second = second.replace("镜头：中景", "镜头：纯反应：乙中景")
        scene = clip.replace(row, first + "\n\n" + second).replace("A段 2秒", "A段 1.8秒")
        self.source.write_text(scene, encoding="utf-8")
        command = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "prompt_guard.py"),
                   "check", "--shot-timing", "--file", str(self.source)]
        blocked = subprocess.run(command, check=False, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(blocked.returncode, 2)
        self.assertIn("A段分镜02 前一处对白已结束", blocked.stderr)
        for clock, expected in (("本段0—1秒", "前一处对白已结束"),
                                ("本段0—1.4秒", "续声超出已标明的原句终点")):
            with self.subTest(clock=clock), self.assertRaisesRegex(ValueError, expected):
                pg.analyze_segment(scene.replace(onset, onset.replace("本镜0—0.5秒", clock)), shot_dialogue=True)
        sound_bridge = scene.replace(onset, onset.replace("本镜0—0.5秒", "本段0—1.5秒"))
        self.assertEqual(len(pg.analyze_segment(sound_bridge, shot_dialogue=True)["dialogue"]), 1)

    def test_post_or_inner_voice_label_does_not_turn_it_into_spoken_dialogue(self):
        for label in ("随片内心，不张口", "后配", "拟声"):
            line = f"本镜0—0.5秒，甲（{label}）：“嗯。”"
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "只记角色实际说出口"):
                pg.analyze_segment(sample_segment(duration=1, dialogue=line), shot_dialogue=True)

    def test_expected_visual_assets_not_satisfied_by_header_or_dialogue(self):
        expected = {"A": {"01": {"画面": ["C1", "P1"]}}}
        part = sample_segment(picture="C1扯开P1，眼睛看向玉兰。", dialogue="本镜1秒起，甲：“大柱，吐出来！”")
        pg.check_shot_assets(part, expected)
        for bad in (part.replace("C1扯开P1", "大柱扯开P1").replace("道具：", "道具：C1，"),
                    part.replace("C1扯开P1", "C1扯开P10"), part.replace("C1扯开P1", "C1扯开虫")):
            with self.assertRaisesRegex(ValueError, "A段分镜01 画面"):
                pg.check_shot_assets(bad, expected)

    def test_empty_shot_list_cannot_hide_cast_in_segment_header(self):
        part = sample_segment(picture="树叶晃动。").replace("出场角色：甲", "出场角色：imageA")
        with self.assertRaisesRegex(ValueError, "未分配"):
            pg.check_shot_assets(part, {"A": {"01": {}}})
        pg.check_shot_assets(part, {"A": {"_仅段首": {"imageA": "角色只在门外说话，本镜只拍树叶。"}, "01": {}}})
        part = part.replace("imageA", "SceneA")
        pg.check_shot_assets(part, {"A": {"01": {}}})

    def test_shot_rejects_extra_cast_or_prop_even_when_used_elsewhere_in_segment(self):
        clip = sample_segment(duration=2, picture="C1看向门口。", dialogue="本镜0—1秒，甲：“C2。”")
        row = clip[clip.index("分镜01"):clip.index(pg.SOURCE_TEXT_TAIL)].strip()
        first = row.replace("0—2秒", "0—1秒", 1).replace("甲在走廊", "S1、C1在走廊")
        second = row.replace("分镜01 0—2秒", "分镜02 1—2秒").replace("C1看向门口", "C2收起P1")
        scene = clip.replace(row, first + "\n\n" + second)
        need = {"A": {"01": {"画面": ["C1"]}, "02": {"画面": ["C2", "P1"]}}}
        pg.check_shot_assets(scene, need)
        # Untyped scene images can be reused across cuts even if only one shot lists them.
        shared_scene = scene.replace("场景：门诊走廊。", "场景：imageA门诊走廊。", 1).replace(
            "S1、C1", "imageA、C1").replace("C2收起P1", "imageA中C2收起P1")
        pg.check_shot_assets(shared_scene, {"A": {**need["A"], "01": {"画面": ["C1"], "场景与站位": ["imageA"]}}})
        pg.check_shot_assets(scene.replace("\n", "\r").replace("场景：门诊走廊。", "  场景 : 无"), need)
        with self.assertRaisesRegex(ValueError, "段首缺栏"):
            pg.check_shot_assets(scene.replace("场景：门诊走廊。\n", "", 1), need)
        for code in ("C2", "P1"):
            with self.subTest(code=code), self.assertRaisesRegex(ValueError, "A段分镜01 场景与站位.*" + code):
                pg.check_shot_assets(scene.replace("S1、C1", f"S1、C1、{code}"), need)
        scene = scene.replace("C2", "Guest_B").replace("S1、C1", "RoomRef、VoiceB、C1")
        need["A"]["02"]["画面"] = ["Guest_B", "P1"]
        assets = {"C1": {"kind": "image", "asset_type": 1}, "Guest_B": {"kind": "image", "asset_type": 1},
                  "P1": {"kind": "image", "asset_type": 3}, "RoomRef": {"kind": "image", "asset_type": 2},
                  "VoiceB": {"kind": "audio"}}
        pg.check_shot_assets(scene, need, assets)
        with self.assertRaisesRegex(ValueError, "A段分镜01 画面.*Guest_B"):
            pg.check_shot_assets(scene.replace("C1看向门口", "C1看向Guest_B"), need, assets)

    def test_missing_partial_repeated_and_stage_copy_scope(self):
        self.assertEqual(pg.guard(self.good), self.good)
        for bad in (self.scene, self.scene + "\n不加字幕", self.good + pg.FOOTER,
                    self.good + "再加对白", pg.FOOTER):
            with self.assertRaises(ValueError):
                pg.guard(bad)
        book = self.root / "整集.md"
        book.write_text("# 说明\n" + pg.FOOTER + "\n```text\n" + self.scene
                        + "\n```\n```text\n" + self.good + "```\n", encoding="utf-8")
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "prompt_guard.py"),
                                 "check", "--file", str(book)], capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        book.write_text("~~~text\n" + self.good + "~~~\n~~~text\n~~~\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            pg.single(book)
        with self.assertRaises(ValueError):
            for copy in pg.blocks(book):
                pg.guard(copy)

    def test_installed_live_action_writer_uses_identical_line(self):
        skills = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex") / "skills/chinese-live-action-prompts"
        if not (skills / "SKILL.md").is_file():
            self.skipTest("跨技能检查需安装中国真人提示词技能。")
        self.assertIn("> " + pg.FOOTER, (skills / "SKILL.md").read_text(encoding="utf-8-sig").splitlines())
        self.assertGreaterEqual((skills / "references/scenes.md").read_text(encoding="utf-8-sig").splitlines().count(pg.FOOTER), 2)

    def test_prepare_new_file_without_altering_scene_or_dialogue(self):
        spoken = sample_segment(duration=2, picture=self.scene, dialogue="本镜0—1秒，甲：“等一下。”")
        body = spoken[:spoken.index(pg.SOURCE_TEXT_TAIL)].rstrip("\n")
        self.source.write_text(body, encoding="utf-8")
        out = self.root / "发给平台.txt"
        pg.prepare(self.source, out)
        self.assertEqual(out.read_text(encoding="utf-8"), body + "\n" + pg.SOURCE_TEXT_TAIL + "\n" + pg.FOOTER + "\n")
        self.assertEqual(self.source.read_text(encoding="utf-8"), body)
        second = self.root / "再导出.txt"
        pg.prepare(out, second)
        self.assertEqual(second.read_bytes(), out.read_bytes())
        with self.assertRaises(FileExistsError):
            pg.prepare(self.source, out)

    def test_ten_columns_order_shot_clock_and_tails(self):
        for malformed in (self.good.replace("独白：无", "旁白：无"),
                          self.good.replace("独白：无\n对白：无", "对白：无\n独白：无"),
                          self.good.replace("分镜01", "分镜02"),
                          self.good.replace("0—5秒", "1—5秒"), self.good.replace("0—5秒", "0—4秒"),
                          self.good.replace(pg.SOURCE_TEXT_TAIL, ""),
                          self.good.replace(pg.FOOTER, pg.FOOTER + " "),
                          self.good.replace(pg.SOURCE_TEXT_TAIL, pg.SOURCE_TEXT_TAIL + " "),
                          self.good.replace("人声与动物声：无", "人声与动物声：旁白向观众解释上集"),
                          self.good.replace("对白：无", "对白：无\n  额外栏目：无")):
            with self.subTest(malformed=malformed[:45]), self.assertRaises(ValueError):
                pg.guard(malformed)

    def test_text_voices_and_whole_episode_consistency(self):
        dialogue = "（画外现场对白）甲（语气：轻声）：“还等吗？”"
        a = sample_segment(dialogue=dialogue)
        b = sample_segment("B", dialogue="（现场对白）甲（语气：坚定）：“等。”")
        self.assertEqual(pg.audit_episode([a, b])["voices"], {"甲": "自然中文，中音清楚"})
        for wrong in (b.replace("自然中文，中音清楚", "自然中文，音色偏高"),
                      b.replace("甲（语气", "乙（语气"), b.replace("自然中文，中音清楚", "同上"),
                      b.replace("语气：坚定", "音色：尖细女声")):
            with self.assertRaises(ValueError):
                pg.audit_episode([a, wrong])
        silent = sample_segment().replace("音频：甲｜自然中文，中音清楚", "音频：无")
        self.assertEqual(pg.audit_episode([silent])["voices"], {})
        for wrong in (sample_segment(monologue="（门外对白）甲：“等。”"),
                      sample_segment(monologue="（有声自言自语）甲：“再等等。”"),
                      sample_segment(dialogue="甲（内心OS，不对口型）：“我没想好。”")):
            with self.assertRaises(ValueError):
                pg.guard(wrong)

    def test_necessary_silence_is_project_and_copy_scoped(self):
        source = sample_segment(duration=2, picture="她扶住栏杆，抬脚上一级。")
        approve = self.root / "采用.md"
        approve.write_text("仅本剧允许保留必要短默戏。", encoding="utf8")
        permit = {"schema": "china-pilot/necessary-silence/1", "project_id": "本剧",
                  "authorization": {"path": str(approve.resolve()),
                                    "sha256": hashlib.sha256(approve.read_bytes()).hexdigest(),
                                    "quote": "仅本剧允许保留必要短默戏。"},
                  "segments": {"A": {"sha256": hashlib.sha256(source.encode()).hexdigest(), "shots": [
                      {"shot": 1, "trigger": "看完照片", "picture": "她扶住栏杆",
                       "result": "抬脚上一级"}]}}}
        with self.assertRaisesRegex(ValueError, "缺可听见"):
            pg.guard(source, shot_dialogue=True)
        scope = pg.silence_scope(permit, "本剧")
        path = self.root / "必要默戏.json"
        path.write_text(json.dumps(permit, ensure_ascii=False), encoding="utf8")
        args = SimpleNamespace(silence=path)
        manifest = {"project_id": 10, "cards": [{"series_id": 20}]}
        with self.assertRaisesRegex(ValueError, "剧梦项目及剧集"):
            pg.read_silence(args, manifest)
        permit["platform"] = {"project_id": 10, "series_id": 20}
        path.write_text(json.dumps(permit, ensure_ascii=False), encoding="utf8")
        self.assertEqual(pg.read_silence(args, manifest), scope)
        with self.assertRaisesRegex(ValueError, "剧梦项目及剧集"):
            pg.read_silence(args, {**manifest, "cards": [{"series_id": 21}]})
        reviewed = pg.analyze_segment(source, shot_dialogue=True, silence=scope)
        self.assertEqual(reviewed["review_risks"][0]["id"], "默戏-01")
        self.assertEqual(reviewed["dialogue"], [])
        from prompt_review import shot_pass
        self.source.write_text(source, encoding="utf8")
        record = {"files": [{"path": str(self.source)}],
                  "sound_audit": {"review_risks": reviewed["review_risks"]}}
        review = {"header": "钥匙留在桌边。", "tail": pg.FOOTER, "shots": [
            {"shot": 1, "start": 0, "end": 2, "visible": "她扶住栏杆",
             "sound": "对白：无；独白：无", "cut": "看完照片才迈步"}],
            "risk_notes": {"默戏-01": "看过照片后，她扶住栏杆，抬脚上一级，能读出她决定继续走。"}}
        shot_pass(record, review)
        with self.assertRaisesRegex(ValueError, "risk_notes"):
            shot_pass(record, {**review, "risk_notes": {}})
        with self.assertRaisesRegex(ValueError, "本项目"):
            pg.silence_scope(permit, "另一剧")
        with self.assertRaisesRegex(ValueError, "当前复制块"):
            pg.guard(source.replace("栏杆", "窗框"), shot_dialogue=True, silence=scope)
        voiced = sample_segment(duration=2, picture="她扶住栏杆，抬脚上一级。",
                                dialogue="本镜0—1秒，甲：“走吧。”")
        scope["A"]["sha256"] = hashlib.sha256(voiced.encode()).hexdigest()
        with self.assertRaisesRegex(ValueError, "实际仍有原声"):
            pg.guard(voiced, shot_dialogue=True, silence=scope)
        approve.write_text("本剧采用现场原声。", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "原句或文件已变化"):
            pg.silence_scope(permit)

    def test_bound_voice_replaces_description_and_keeps_spoken_line(self):
        source = sample_segment(duration=2, voice="Audio1001",
                                dialogue="本镜0—1秒，甲（语气轻，句尾稍停）：“等一下。”")
        self.assertEqual(pg.guard(source), source)
        parsed = pg.analyze_segment(source)
        self.assertEqual(parsed["voices"], {"甲": "Audio1001"})
        self.assertIn("语气轻，句尾稍停", source)
        matches = list(pg.BOUND_VOICE.finditer(source))
        spec = {"kind": "audio", "recovery_url": "https://example.invalid/known.mp3"}
        pg.check_bound_voices(source, matches, {"Audio1001": spec})
        for assets in ({}, {"Audio1001": {"kind": "image"}}, {"Audio1001": {"kind": "audio"}}):
            with self.assertRaisesRegex(ValueError, "缺真实可回读映射"):
                pg.check_bound_voices(source, matches, assets)
        with self.assertRaisesRegex(ValueError, "缺真实可回读映射"):
            pg.check_bound_voices(source, [], {"Audio1001": spec})

    def test_new_voice_syntax_silent_cast_and_explicit_historical_read_only(self):
        spoken = sample_segment(dialogue="（现场对白）甲：“等。”")
        old = spoken.replace("甲｜自然中文，中音清楚", "甲=voiceA（自然中文，中音清楚）")
        for wrong in (old, spoken.replace("甲｜自然中文", "甲=自然中文"),
                      spoken.replace("甲｜自然中文", "甲|自然中文"),
                      spoken.replace("甲｜自然中文，中音清楚", "甲｜自然中文，中音清楚\n乙｜年轻女声"),
                      self.good.replace("音频：无", "音频：甲｜自然中文，中音清楚")):
            with self.assertRaises(ValueError):
                pg.guard(wrong)
        self.assertEqual(pg.guard(old, legacy_voices=True), old)
        self.source.write_text(old, encoding="utf-8")
        command = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "prompt_guard.py")]
        archived = subprocess.run(command + ["check", "--legacy-voices", "--file", str(self.source)],
                                  capture_output=True, check=True)
        self.assertTrue(json.loads(archived.stdout)["legacy_voices_read_only"])
        target = self.root / "新投喂.txt"
        with self.assertRaises(ValueError):
            pg.prepare(self.source, target)
        self.assertFalse(target.exists())
        self.assertNotEqual(subprocess.run(command + ["fill", "plan", "--legacy-voices",
                                      "--manifest", str(self.source)], capture_output=True).returncode, 0)

    def test_key_scene_continues_previous_voice_then_starts_another_line(self):
        first = "本镜0.5秒起，（现场对白）母亲（平常交代家事的口气）：“钥匙给我。”本镜末仍在说，切镜后接完。"
        carry = "本镜0—0.5秒，（画外现场对白）母亲接完上一镜的原句。"
        onset = "本镜0.8—2.5秒，（画外现场对白）母亲（接着交代缘由）：“你爸明早要用。”"
        clip = sample_segment(duration=3.5, dialogue=first).replace("音频：甲｜", "音频：母亲｜")
        row = clip[clip.index("分镜01"):clip.index(pg.SOURCE_TEXT_TAIL)].strip()
        shot1 = row.replace("0—3.5秒", "0—1秒")
        shot2 = row.replace("分镜01 0—3.5秒", "分镜02 1—3.5秒").replace(first, carry + onset)
        scene = clip.replace(row, shot1 + "\n\n" + shot2)
        self.assertEqual(pg.analyze_segment(scene)["voices"], {"母亲": "自然中文，中音清楚"})
        for wrong in (scene.replace(carry, carry.replace("原句。", "原句：“钥匙给我。”")),
                      scene.replace("音频：母亲｜", "音频：女儿｜自然清亮的女声。\n母亲｜")
                           .replace("母亲接完上一镜", "女儿接完上一镜"),
                      scene.replace(onset, onset.replace("母亲（接着", "无名角色（接着"))):
            with self.assertRaises(ValueError):
                pg.guard(wrong)

    def test_export_ledger_must_identify_exact_video(self):
        import shutil
        from pilot import ffprobe_path
        probe = Path(ffprobe_path())
        ffmpeg = shutil.which("ffmpeg") or str(probe.with_name("ffmpeg" + probe.suffix))
        if not Path(ffmpeg).is_file():
            self.skipTest("此集成检查需本机 FFmpeg")
        movie = self.root / "当前导出.mp4"
        subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=s=32x32:r=2:d=1",
                        "-c:v", "mpeg4", str(movie)], check=True, capture_output=True)
        ledger = self.root / "实测账本.json"
        self.source.write_text(sample_segment(duration=2, dialogue="本镜0—1秒，甲：“等一下。”"), encoding="utf-8")
        args = [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "prompt_guard.py"),
                "check", "--file", str(self.source), "--episode", "--export", str(movie), "--ledger", str(ledger)]
        data = {"basis": "measured", "intervals": []}
        for extra in ({}, {"export_sha256": "0" * 64}):
            ledger.write_text(json.dumps({**data, **extra}), encoding="utf-8")
            rejected = subprocess.run(args, capture_output=True)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn(b"export_sha256", rejected.stderr)
        ledger.write_text(json.dumps({**data, "export_sha256": hashlib.sha256(movie.read_bytes()).hexdigest()}), encoding="utf-8")
        checked = subprocess.run(args, check=True, capture_output=True)
        self.assertEqual(json.loads(checked.stdout)["duration_seconds"], 1)

    def test_monologue_union_boundary_partial_post_and_actual_export(self):
        a = sample_segment(duration=10, monologue="甲（内心，不对口型）：“我再等等。”")
        generated = {"segment": "A", "mode": "generated", "speaker": "甲", "line": "我再等等。", "start": 0, "end": 1.5}
        post = {"segment": "A", "mode": "post", "speaker": "乙", "voice": "声音低而柔和", "line": "我也在等。", "start": 1, "end": 2}
        ledger = {"basis": "plan", "intervals": [generated, post]}
        result = pg.audit_episode([a], ledger=ledger)
        self.assertEqual((result["monologue_seconds"], result["ratio"]), (2, .2))
        self.assertEqual(pg.audit_episode([a], complete=False)["status"], "pending_episode")
        self.assertIsNone(pg.audit_episode([a], complete=False)["monologue_seconds"])
        with self.assertRaisesRegex(ValueError, "20%"):
            pg.audit_episode([a], ledger={"basis": "plan", "intervals": [generated, {**post, "end": "2.0000001"}]})
        for bad in ({**generated, "line": "并无此句"}, {**post, "speaker": ""}, {**post, "end": 12},
                    {**post, "voice": None}, {**generated, "mode": "post"}):
            with self.assertRaises(ValueError):
                pg.audit_episode([a], ledger={"basis": "plan", "intervals": [bad]})
        with self.assertRaises(ValueError):
            pg.audit_episode([sample_segment(monologue="甲（后配）：“我再等等。”")])
        measured = {"basis": "measured", "intervals": [{**post, "end": 2.1}]}
        # After an edit, only heard material counts, against the real export length.
        self.assertEqual(pg.audit_episode([], ledger=measured, measured_duration_seconds=12)["monologue_seconds"], 1.1)
        self.assertEqual(pg.audit_episode([a], ledger=measured, measured_duration_seconds=12, planned_ledger=ledger)["monologue_seconds"], 1.1)
        with self.assertRaisesRegex(ValueError, "采用"):
            pg.audit_episode([a], ledger={"basis": "measured", "intervals": [{**post, "speaker": "甲"}]},
                             measured_duration_seconds=12, planned_ledger=ledger)
        with self.assertRaises(ValueError):
            pg.audit_episode([a], ledger=measured)
        with self.assertRaises(ValueError):
            pg.audit_episode([], ledger=measured, measured_duration_seconds=1)
        master = self.root / "后配.md"
        master.write_text("```text\n" + a + "```\n乙独白（后配）｜本段1—2秒，伸手之后｜我也在等。\n", encoding="utf-8")
        pg.verify_post_notes(master, ledger)
        with self.assertRaises(ValueError):
            pg.verify_post_notes(master, None)

    def test_valueless_prop_mention_keeps_original_text_and_native_identity(self):
        skills = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex") / "skills"
        if not (skills / "jumeng-storyboard-operator/scripts/batch_fill.py").is_file():
            self.skipTest("原生节点集成测试需要已安装的剧梦分镜技能。")
        batch = pg.operator(skills)
        props = {"fileType": 1, "materialId": 439406, "materialType": 3}
        regular = batch.mention(props)
        alias = regular.replace('data-node-type="inline-mention"', 'data-node-type-inline-mention')
        prefix, suffix = "看", "戴稳以后"
        expected = batch.inspect(prefix + regular + suffix)
        actual = batch.inspect(prefix + alias + suffix)
        self.assertEqual(actual.nodes, expected.nodes)
        self.assertEqual(actual.text, prefix + suffix)
        self.assertEqual(actual.nodes[0]["props"], props)
        literal = batch.inspect("文字 data-node-type-inline-mention 保留")
        self.assertEqual(literal.text, "文字 data-node-type-inline-mention 保留")
        self.assertEqual(literal.nodes, [])
        with self.assertRaisesRegex(batch.BatchError, "原生引用节点格式无效"):
            batch.inspect(alias.replace("data-node-type-inline-mention",
                                        'data-node-type-inline-mention data-node-type="inline-mention"'))

    def test_native_readback_uses_effective_prompt_and_original_nodes(self):
        skills = SCRIPTS.parents[2] / "短剧制作"
        if not (skills / "jumeng-storyboard-operator/scripts/batch_fill.py").is_file():
            skills = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex") / "skills"
        if not (skills / "jumeng-storyboard-operator/scripts/batch_fill.py").is_file():
            self.skipTest("原生节点集成测试需要已安装的剧梦分镜技能。")
        self.good = sample_segment(duration=3, picture=self.scene, dialogue="本镜0—1秒，甲：“等一下。”")
        self.good = self.good.replace("中景，平视。", "中景，平视，留镜至“看一眼药盒上的药名”。")
        self.source.write_text(self.good, encoding="utf-8")
        self.source = Path(pg.prepare(self.source, self.root / "采用A.txt"))
        batch = pg.operator(skills)
        target = {"series_id": 2, "series_name": "首集", "storyboard_id": 3, "name": "本段", "source_file": str(self.source)}
        props = {"fileType": 1, "materialId": 99, "materialType": 1}
        ref = {**props, "autoReferenceEntityName": "C1", "sourceMaterialId": 80, "sourceMaterialType": 1}
        assets = {"C1": {"props": props, "reference": ref}}
        manifest = {"schema_version": 1, "batch_id": "book-A", "project_id": 1, "project_name": "测试本",
                    "prompt_mode": "drama", "mapping_confirmed": True,
                    "assets": {"C1": {"kind": "image", "image_id": 99, "asset_type": 1, "asset_id": 80,
                                      "asset_name": "人物", "image_name": "角色正脸"}}, "cards": [target]}
        manifest_path = self.root / "采用清单.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        shot_assets = self.root / "逐镜用图.json"
        shot_assets.write_text(json.dumps({"A": {"01": {"画面": ["C1"]}}}), encoding="utf8")
        plan = subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "prompt_guard.py"),
                               "fill", "plan", "--manifest", str(manifest_path), "--skills-root", str(skills),
                               "--shot-assets", str(shot_assets), "--state-dir", str(self.root / "plan")],
                              capture_output=True, check=True)
        self.assertFalse(json.loads(plan.stdout)["network_used"])
        self.assertEqual(json.loads(plan.stdout)["performance_holds"][0]["cue"], "看一眼药盒上的药名")
        source, matches, _ = batch.prepared_source(target, manifest["assets"])
        html = batch.render(source, matches, assets)
        def fields(prompt, workspace=None, saved_ref=None):
            workspaces = {"omni": {"prompt": prompt if workspace is None else workspace,
                                   "referenceAssets": [ref if saved_ref is None else saved_ref]}}
            return {"videoPrompt": prompt, "extraJson": json.dumps({"workspaces": workspaces})}
        row = {"key": "2:3", "name": "本段", "status": "saved",
               "source_sha256": hashlib.sha256(self.good.encode()).hexdigest(),
               "after": {"fields": fields(html)}}
        report = {"schema_version": 1, "project_id": 1, "batch_id": "book-A", "cards": [row],
                  "resolved_assets": assets}
        checked = pg.verify_saved(batch, manifest, report, shot_dialogue=True)[0]
        self.assertEqual(checked["native_nodes"], 1)
        self.assertEqual(checked["performance_holds"], json.loads(plan.stdout)["performance_holds"])
        self.assertTrue(pg.verify_saved(batch, manifest, report, shot_assets=pg.json.loads(
            shot_assets.read_text(encoding="utf8")))[0]["expected_shot_assets_checked"])
        with patch.dict(manifest["assets"]["C1"], asset_id=81), self.assertRaisesRegex(ValueError, "父资产身份.*C1"):
            pg.verify_saved(batch, manifest, report)
        for bad_ref in ({**ref, "sourceMaterialId": 81}, {**ref, "materialId": 98}):
            row["after"]["fields"] = fields(html, saved_ref=bad_ref)
            with self.assertRaisesRegex(batch.BatchError, "C1 卡级资产元数据不符"):
                pg.verify_saved(batch, manifest, report)
            with patch.dict(assets["C1"], reference=bad_ref), self.assertRaisesRegex(ValueError, "父资产身份.*C1"):
                pg.verify_saved(batch, manifest, report)
        # Only the actual backend fields count, irrespective of notes or earlier snapshots.
        missing = html.replace(pg.FOOTER, "")
        for bad in (fields(missing), fields(html, missing), fields(html.replace("99", "98")),
                    fields(html.replace("C1", "C2").replace(pg.FOOTER, pg.FOOTER * 2))):
            row.update(after={"fields": bad}, note=pg.FOOTER)
            with self.assertRaises(ValueError):
                pg.verify_saved(batch, manifest, report)
        row.update(status="unchanged", before={"fields": fields(html)})
        self.assertEqual(pg.verify_saved(batch, manifest, report)[0]["card"], "2:3")
        row["before"]["fields"] = fields(missing)
        with self.assertRaises(ValueError):
            pg.verify_saved(batch, manifest, report)
        def change_before_write(_options):
            self.source.write_text(self.good.replace("看一眼", "瞧一眼"), encoding="utf-8")
            batch.prepared_source(target, manifest["assets"])

        args = SimpleNamespace(episode=False, ledger=None, phase="apply", manifest=manifest_path,
                               state_dir=None, cli=None, ffprobe=None, credentials_file=None, yes=True)
        with self.assertRaisesRegex(ValueError, "逐镜用图"):
            pg.fill(batch, manifest, args)
        args.shot_assets = shot_assets
        args.cli = self.root / "offline-test-cli"
        args.state_dir = self.root / "本地回读"
        args.pilot_project = self.root
        args.repair_card = []
        args.repair_approval = None
        card = {"id": 3, "seriesId": 2,
                "extraJson": json.dumps({"schemaVersion": 1, "workspaces": {}})}
        from pilot import file_ref
        state = {"project_id": "test-repair", "items": {"shots:A": {
            "stamp": "known-shots-version", "files": [file_ref(self.source)]}}}
        target["expected_before_sha256"] = batch.fingerprint(card)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf8")
        with patch.object(batch, "Backend", autospec=True) as backend_class, \
                patch("pilot.read", return_value=state), \
                patch("pilot.inspect", return_value={"shots:A": {"state": "approved"}}):

            backend = backend_class.return_value
            backend.card.side_effect = lambda *_: card.copy()
            backend.save_card.side_effect = card.update
            backend.image.return_value = {"props": props.copy(), "reference": ref.copy()}
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(pg.fill(batch, manifest, args), 0)
            backend.save_card.assert_called_once()
            saved = json.loads(output.getvalue())["saved_prompts_verified"][0]
            self.assertEqual(saved["performance_holds"], checked["performance_holds"])
            self.assertIn("看一眼药盒上的药名", card["videoPrompt"])
            with redirect_stdout(io.StringIO()):
                self.assertEqual(pg.fill(batch, manifest, args), 0)
            backend.save_card.assert_called_once()

            card["videoPrompt"] = "现有卡待返修"
            target["expected_before_sha256"] = batch.fingerprint(card)
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf8")
            before_repair = card.copy()
            with redirect_stdout(io.StringIO()):
                self.assertEqual(pg.fill(batch, manifest, args), 1)
            self.assertEqual(card, before_repair)
            backend.save_card.assert_called_once()

            approval = self.root / "获准卡.json"
            scope = {"project_id": "test-repair", "item": "shots:A", "stamp": "known-shots-version",
                     "action": "platform-write", "target": "1:2:3", "issue": "已存字段不符",
                     "scope": "只修卡 3 的复制稿", "platform_before_sha256": batch.fingerprint(card)}
            approval.write_text(json.dumps({"schema": "china-pilot/repair-approval/1", "decision": "approved",
                "user_message": {"ref": "synthetic-repair-approval", "quote": "批准仅修卡3复制稿。"},
                "scopes": [scope]}, ensure_ascii=False), encoding="utf8")
            args.repair_approval = approval
            with redirect_stdout(io.StringIO()) as output:
                self.assertEqual(pg.fill(batch, manifest, args), 0)
            self.assertEqual(backend.save_card.call_count, 2)
            self.assertIn("1:2:3", json.loads(output.getvalue())["repair_approvals"])

        with patch.object(batch, "main", side_effect=change_before_write):
            with self.assertRaisesRegex(ValueError, "改动"):
                pg.fill(batch, manifest, args)
        for draft, message in (
            (sample_segment(duration=2, picture=self.scene), "缺可听见的角色对白"),
            (sample_segment(duration=2.01, picture=self.scene, dialogue="本镜0—1秒，甲：“等一下。”"), "超过2秒"),
            (sample_segment(duration=30.01, picture=self.scene, dialogue="本镜0—1秒，甲：“等一下。”"), "超过单个生成段的 30 秒"),
        ):
            self.source.write_text(draft, encoding="utf-8")
            with patch.object(batch, "main") as submit:
                with self.assertRaisesRegex(ValueError, message):
                    pg.fill(batch, manifest, args)
                submit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
