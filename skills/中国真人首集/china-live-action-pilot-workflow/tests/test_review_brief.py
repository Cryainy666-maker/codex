import json
import os
from unittest.mock import patch
import tomllib
import unittest

import test_pilot as fixtures
from test_pilot import pilot
import jianying


class ReviewBriefTest(unittest.TestCase):
    def setUp(self):
        self.project = fixtures.PilotTest()
        self.project.setUp()
        self.addCleanup(self.project.doCleanups)

    def brief(self, item, role):
        return self.project.call("brief", "--item", item, "--role", role)

    def test_assets_brief_finds_voice_candidates_without_adopting_them(self):
        p = self.project
        p.adopt_fixture(main=5)
        p.init("script", "text")
        p.accept("direction")
        p.submit("assets")
        state_file = p.project / pilot.STATE
        before = state_file.read_bytes()
        index = p.file("候选音色索引.csv", "状态,音色名称\n待用户试听,测试音色\n")
        with patch.dict(os.environ, CHINA_LIVE_ACTION_VOICE_INDEX=str(index)):
            brief = self.brief("assets", "continuity")
            self.assertEqual(brief["voice_candidate_index"], {"path": str(index), "available": True})
            self.assertIn(str(index), brief["message"])
            self.assertIn("先集中给用户试听", brief["message"])
            self.assertIn("确认该角色后", brief["message"])
            self.assertNotIn("voice_candidate_index", self.brief("direction", "story"))
        missing = p.work / "缺少共享索引.csv"
        with patch.dict(os.environ, CHINA_LIVE_ACTION_VOICE_INDEX=str(missing)):
            brief = self.brief("assets", "continuity")
            self.assertEqual(brief["voice_candidate_index"], {"path": str(missing), "available": False})
            self.assertIn("已有确认音色照用，缺项按原流程补", brief["message"])
        self.assertEqual(state_file.read_bytes(), before)

    def test_story_brief_freezes_sources_is_read_only_and_rejects_drift(self):
        p = self.project
        with p.source.open("a", encoding="utf8") as out:
            out.write("\n" + fixtures.fixture_script("main", 5))
        p.init("novel", "text", p.source, "--route", "episode", "--why", "第一章当场遇阻")
        stamp = p.submit("script")["stamp"]
        before = (p.project / pilot.STATE).read_bytes()
        task = self.brief("script", "story")
        self.assertEqual(task["stamp"], stamp)
        self.assertIn(pilot.file_ref(p.source)["sha256"], task["message"])
        self.assertIn("取材.json", task["message"])
        self.assertIn("角色自己口气", task["message"])
        self.assertIn("scenes 按", task["message"])
        self.assertIn("后台未覆盖原文行 []", task["message"])
        self.assertNotIn("完整看听当前导出文件", task["message"])
        self.assertEqual((p.project / pilot.STATE).read_bytes(), before)
        with self.assertRaisesRegex(ValueError, "岗位"):
            self.brief("script", "edit")
        p.source.write_text("第一章原文换版", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "不能送审"):
            self.brief("script", "story")

    def test_second_text_reviewer_can_work_without_reading_first_opinion(self):
        p = self.project
        p.adopt_fixture(main=5)
        p.init("script", "text", p.source, "--target-seconds", "5")
        p.call("timing", "--plan", "main=5")
        for item in ("direction", "assets", "shots:main"):
            p.accept(item)
        stamp = p.submit("text")["stamp"]
        p.vote("text", "story", stamp, "--decision", "revise", "--note",
               "首句｜动作应交代递出物品｜故事岗独立发现开头缺线索｜重排首句反应")
        task = self.brief("text", "continuity")
        for name in ("source 版本", "direction 版本", "shots:main 版本", "assets 版本",
                     "按表演选切点", "本版各段分镜作者"):
            self.assertIn(name, task["message"])
        self.assertNotIn("故事岗独立发现开头缺线索", task["message"])
        self.assertIn("每个切点只核一次", task["message"])
        with self.assertRaisesRegex(ValueError, "不能送审"):
            self.brief("text", "story")
        revised = p.file("整稿修订.md", p.final_copy("在首句收尾处接收钥匙的手有了反应。"))
        p.submit("text", "--replace", stamp, path=revised)
        self.assertIn("故事岗独立发现开头缺线索", self.brief("text", "story")["message"])
        self.assertNotIn("故事岗独立发现开头缺线索", self.brief("text", "continuity")["message"])

    def test_frozen_script_estimate_stays_separate_from_later_shot_plan(self):
        p = self.project
        p.init("novel", "text", p.source, "--route", "episode", "--why", "第一章当场遇阻")
        script = p.file("首集台本.md", fixtures.SILENT_SCRIPT.replace("60秒", "72.5秒"))
        stamp = p.accept("script", path=script)
        p.call("timing", "--plan", "main=25.25")
        message = self.brief("script", "story")["message"]
        self.assertIn(f"冻结台本估演 72.5 秒，取自 {stamp}", message)
        self.assertIn("60–90 秒", message)
        self.assertNotIn("25.25", message)
        self.assertNotIn("首视频流实测", message)

    def test_only_maximum_reaches_story_review_and_bounds_trial_reading(self):
        p = self.project
        p.init("novel", "text", p.source, "--route", "episode", "--why", "第一章当场遇阻",
               "--max-seconds", "50")
        script = p.file("台本.md", fixtures.SILENT_SCRIPT.replace("60秒", "42秒"))
        stamp = p.accept("script", path=script)
        message = self.brief("script", "story")["message"]
        self.assertIn("只设上限 50 秒", message)
        self.assertIn("冻结台本估演 42 秒", message)
        self.assertNotIn("60–90 秒", message)
        after = p.call("timing", "--max-seconds", "41")
        self.assertEqual(after["items"]["script"]["state"], "stale")
        revised = p.submit("script", "--replace", stamp, path=script)["stamp"]
        with self.assertRaisesRegex(ValueError, "试读合计42秒，超过本项目上限41秒"):
            p.vote("script", "story", revised)

    def test_novel_direction_inherits_approved_scene_readthrough(self):
        p = self.project
        p.init("novel", "text", p.source, "--route", "episode", "--why", "首章当场遇阻")
        p.accept("script", path=p.file("台本.md", fixtures.SILENT_SCRIPT))
        evidence = pilot.read(p.project)["items"]["script"]["reviews"]["story"]["evidence"]
        p.submit("direction")
        message = self.brief("direction", "story")["message"]
        self.assertIn(evidence["path"], message)
        self.assertIn(evidence["sha256"], message)
        self.assertNotIn(evidence["sha256"], self.brief("script", "story")["message"])

    def test_native_receipt_and_footage_sample_ask_for_different_evidence(self):
        p = self.project
        clip = p.clip()
        p.init("footage", "sample", clip)
        p.submit("sample:main", path=clip)
        task = self.brief("sample:main", "continuity")["message"]
        self.assertIn("打开这次登记的小样及原声", task)
        self.assertNotIn("高清完成", task)
        p.project = p.work / "后台草稿"
        ready = p.init("footage", "draft", clip, "--target-seconds", "1")
        native = p.work / "原生工程"
        native.mkdir()
        body = {"id": "timeline", "duration": 1_000_000,
                "materials": {"videos": [{"id": "v", "path": str(clip)}]},
                "tracks": [{"id": "main", "type": "video", "segments": [
                    {"material_id": "v", "volume": 1,
                     "target_timerange": {"start": 0, "duration": 1_000_000},
                     "source_timerange": {"start": 0, "duration": 1_000_000}}]}]}
        (native / "draft_content.json").write_text(json.dumps(body), encoding="utf8")
        receipt = p.work / "后台原生回执.json"
        jianying.new_json(receipt, jianying.draft_receipt(native, ready["project_id"], [clip]))
        p.accept("roughcut", path=receipt)
        for goal in ("draft", "final"):
            if goal == "final":
                p.call("extend", "--goal", "final")
            task = self.brief("roughcut", "edit")["message"]
            self.assertIn("独立回读当前原生项目", task)
            self.assertIn(str(receipt), task)
            self.assertNotIn("按实际秒数完整看听粗剪", task)

    def test_host_templates_match_runtime_role_and_stage_task(self):
        stage_roles = {
            "source": [], "script": ["story"], "direction": ["story"], "assets": ["continuity"],
            "shots:A": ["continuity"], "text": ["story", "continuity"], "sample:A": ["continuity"],
            "roughcut": ["edit"], "final": ["edit"],
        }
        for stage, expected in stage_roles.items():
            with self.subTest(stage=stage):
                self.assertCountEqual(pilot.roles_for(stage), expected)
        roles = pilot.config("reviewers.json")["roles"]
        agents = pilot.SKILL / "templates" / ".codex" / "agents"
        for role, job in roles.items():
            with (agents / (job["agent_name"] + ".toml")).open("rb") as f:
                agent = tomllib.load(f)
            self.assertEqual(agent["name"], job["agent_name"])
            self.assertTrue(agent["description"])
            self.assertIn(role, agent["developer_instructions"])
            self.assertEqual(set(job["inputs"]), set(job["checks"]))
            self.assertTrue(set(job["items"]) <= set(job["checks"]))
