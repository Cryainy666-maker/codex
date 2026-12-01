"""Carry one declared cause and its result through the existing workflow."""

import hashlib
import json
import unittest

import test_pilot as fixtures


class KeyActionTest(unittest.TestCase):
    def setUp(self):
        self.project = fixtures.PilotTest()
        self.project.setUp()
        self.addCleanup(self.project.doCleanups)

    def receipt(self, data):
        text = json.dumps(data, ensure_ascii=False)
        name = hashlib.sha256(text.encode("utf-8")).hexdigest() + ".json"
        return self.project.file(name, text)

    def test_script_shots_episode_and_sample_require_both_action_and_result(self):
        p = self.project
        p.source.write_text("第一章 灯亮了\n甲拉下开关，门厅灯亮了。\n钥匙放在A1处。", encoding="utf-8")
        p.init("novel", "sample", p.source, "--route", "episode", "--why", "门厅的光照出钥匙。",
               "--segments", "A", "--target-seconds", "2")
        p.call("timing", "--plan", "A=2")
        script = p.file("台本.md", "全剧估演：2秒\n1-1 日 内 门厅\n人物：甲\n"
                        "▲ 甲拉下开关，门厅灯亮了。\n心声分析：无｜抬手开灯。\n甲：钥匙放在A1处。")
        scope = {"source": str(p.source), "basis": "first_chapter", "bounds": [1, 3],
                 "basis_evidence": "完整第一章", "beats": [
                     {"scene": "1-1", "event": "甲拉开关，门厅见亮。", "lines": [2, 2], "script_lines": [4],
                      "key_action": {"action_line": 4, "result_line": 4}},
                     {"scene": "1-1", "event": "他说钥匙的位置。", "lines": [3, 3], "script_lines": [6]}],
                 "dialogue": [{"script_line": 6, "speaker": "甲", "lines": [3, 3], "column": 1,
                               "source_text": "钥匙放在A1处。"}]}
        script_stamp = p.submit("script", "--scope", self.receipt(scope), path=script)["stamp"]
        brief = p.call("brief", "--item", "script", "--role", "story")["message"]
        self.assertIn("剧本动作第4行、结果第4行", brief)
        story = {"stamp": script_stamp, "opening": "谁去开灯", "ending": "钥匙有下落",
                 "scenes": [{"scene": "1-1", "seconds": 2, "observation": "动作先于点亮。"}]}
        with self.assertRaisesRegex(ValueError, "关键动作"):
            p.vote("script", "story", script_stamp, "--evidence", self.receipt(story))
        story["key_actions"] = [{"beat": 1, "action_quote": "甲拉下开关", "result_quote": "门厅灯亮了",
                                 "observation": "演员手和开关入画，随后背景门厅由暗变亮。",
                                 "decision": "readable"}]
        p.vote("script", "story", script_stamp, "--evidence", self.receipt(story))
        p.accept("direction")
        p.accept("assets")

        shots = p.file("镜稿.txt", fixtures.workflow_segment("A", 2, one_cue=True,
                                                            picture="甲拉下开关，门厅灯亮了。"))
        stamp = p.submit("shots:A", path=shots)["stamp"]
        part = fixtures.fixture_prompt_receipt(fixtures.pilot.read(p.project), "shots:A", "continuity")
        with self.assertRaisesRegex(ValueError, "key_actions"):
            p.vote("shots:A", "continuity", stamp, "--evidence", self.receipt(part))
        part["key_actions"] = [
            {"beat": 1, "side": "action", "shot": 1, "quote": "甲拉下开关",
             "observation": "画框可辨手和开关接触并拉下。", "decision": "readable"}]
        p.vote("shots:A", "continuity", stamp, "--evidence", self.receipt(part))
        text_stamp = p.submit("text")["stamp"]
        with self.assertRaisesRegex(ValueError, "缺能看清的动作或结果"):
            p.vote("text", "continuity", text_stamp)
        part["key_actions"].append({"beat": 1, "side": "result", "shot": 1, "quote": "门厅灯亮了",
                                    "observation": "门厅从暗转亮留在同框。", "decision": "readable"})
        p.vote("shots:A", "continuity", stamp, "--evidence", self.receipt(part))
        p.accept("text", "--replace", text_stamp)

        sample_stamp = p.submit("sample:A", path=p.clip())["stamp"]
        brief = p.call("brief", "--item", "sample:A", "--role", "continuity")["message"]
        self.assertIn("本段已签的逐镜证据", brief)
        with self.assertRaisesRegex(ValueError, "原片须附关键动作"):
            p.vote("sample:A", "continuity", sample_stamp)
        observed = {"item": "sample:A", "stamp": sample_stamp, "key_actions": [
            {"beat": 1, "side": "action", "seconds": 0.2, "observation": "模拟回执，手落在开关上。",
             "decision": "missing"},
            {"beat": 1, "side": "result", "seconds": 0.8, "observation": "模拟回执，灯亮了。",
             "decision": "visible"}]}
        with self.assertRaisesRegex(ValueError, "未兑现"):
            p.vote("sample:A", "continuity", sample_stamp, "--evidence", self.receipt(observed))
        observed["key_actions"][0]["decision"] = "visible"
        p.vote("sample:A", "continuity", sample_stamp, "--evidence", self.receipt(observed))
        self.assertTrue(p.call("status")["goal_complete"])
