import json
from pathlib import Path
import unittest

import test_pilot
from test_pilot import pilot
from screenplay import adopted_thoughts, analyze_script

BODY = """第1集：家长会

1-1 家长会现场 内 日
人物：Lovyn、Sevian Corra、老师、门外老师
▲ 老师抓着记录本，犹豫片刻才抬眼。
老师（委婉）：Leo is very independent.
Sevian Corra（认真）：Are the other kids just not keeping up with him?
▲ Lovyn踩住他的脚。他低头把脚缩回。
门外老师OS（敲门）：等一下。
Lovyn（内心OS）（声音很低）：我说服不了他。
[音效：两声敲门]
[画面文字：家长会]
【剪辑：等他收脚后再转场】

（本集完）
"""


class StandardScreenplayTest(unittest.TestCase):
    def setUp(self):
        self.fixture = test_pilot.PilotTest()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def draft(self, body=BODY):
        p = self.fixture
        script = p.file("标准演员正文.md", body)
        notes = {"source_sha256": pilot.file_ref(script)["sha256"], "duration_seconds": 60,
                 "scenes": [{"scene": "1-1",
                             "analysis": ["Lovyn｜随片｜8-10秒｜我说服不了他。｜原著当下想法｜由这句决定结束争论"]}]}
        return script, notes

    def test_standard_document_round_trips_voice_and_production_rows(self):
        script, notes = self.draft()
        result = analyze_script(script, notes)
        self.assertEqual(result["format"], "production-scene/1")
        self.assertEqual(result["scene_locations"][0]["cast"], ["Lovyn", "Sevian Corra", "老师", "门外老师"])
        self.assertEqual([(x["speaker"], x["source_line"], x.get("spoken_mode")) for x in result["dialogue"]],
                         [("老师", 6, None), ("Sevian Corra", 7, None), ("门外老师", 9, "offscreen")])
        self.assertEqual(result["dialogue"][2]["performance"], ["敲门"])
        self.assertEqual([(x["speaker"], x["source_line"], x["line"]) for x in result["thoughts"]],
                         [("Lovyn", 10, "我说服不了他。")])
        self.assertEqual([x["kind"] for x in result["production_notes"]], ["音效", "画面文字", "制作备注"])
        self.assertEqual(adopted_thoughts([pilot.file_ref(script)], notes), result)

    def test_word_markup_and_boundaries_do_not_swallow_voice(self):
        for old, new, problem in [
            ("Sevian Corra（认真）", "不在表里的人（认真）", "1-1 第7行.*完整姓名"),
            ("Lovyn（内心OS）", "Lovyn（VO）", "1-1 第10行.*禁叙述旁白"),
            ("Lovyn（内心OS）（声音很低）", "Lovyn（OS）（内心OS）", "1-1 第10行.*只写一个"),
            ("门外老师OS（敲门）", "▲ 门外老师OS（敲门）", "1-1 第9行.*独立声源行"),
            ("门外老师OS（敲门）", "旁白", "1-1 第9行.*旁白禁用"),
            ("▲ 老师抓着记录本，犹豫片刻才抬眼。", "老师抓着记录本，犹豫片刻才抬眼。", "1-1 第5行.*▲"),
            ("（本集完）", "", "最后单独写一行"),
        ]:
            with self.subTest(new=new):
                script, notes = self.draft(BODY.replace(old, new))
                with self.assertRaisesRegex(ValueError, problem):
                    analyze_script(script, notes)

    def test_installed_complete_example_reads_without_extra_cast_copy(self):
        template = (Path(pilot.SKILL) / "templates/首集内部剧本.md").read_text(encoding="utf8")
        body = template.split(chr(96) * 3 + "text\n", 1)[1].split(chr(96) * 3, 1)[0]
        script = self.fixture.file("完整模板.md", body)
        notes = {"source_sha256": pilot.file_ref(script)["sha256"], "duration_seconds": 60,
                 "scenes": [{"scene": "1-1", "analysis": ["无｜目光跟着楼下的喊声转松。"]},
                            {"scene": "1-2", "analysis": [
                                "林夏｜随片｜49-51秒｜原来她早就知道。｜钥匙被扔到楼道｜这是她此刻改掉的判断"]}]}
        readback = analyze_script(script, notes)
        self.assertEqual(readback["scenes"], ["1-1", "1-2"])
        self.assertEqual(len(readback["dialogue"]), 5)

    def test_story_brief_and_review_require_source_voice_rows(self):
        p = self.fixture
        script, notes = self.draft()
        lines = analyze_script(script, notes)["dialogue"]
        novel_body = "老师发问。Sevian Corra回话。Lovyn踩住他的脚。门外有人敲门。"
        novel_body += " ".join(cue["line"] for cue in lines)
        novel = p.file("本章原著.txt", "第一章 家长会\n" + novel_body)
        p.init("novel", "text", novel, "--route", "episode", "--why", "据本章家长会完整口径排演")
        mapping = [{"script_line": cue["source_line"], "speaker": cue["speaker"], "lines": [2, 2],
                    "column": novel_body.index(cue["line"]) + 1, "source_text": cue["line"]} for cue in lines]
        scope = {"source": str(novel), "basis": "first_chapter", "bounds": [1, 2], "basis_evidence": "第一章止于敲门",
                 "beats": [{"event": "老师说完，Lovyn踩脚，门外敲门", "lines": [2, 2],
                            "scene": "1-1", "script_lines": [5, 6, 7, 8, 9, 11, 12]}], "dialogue": mapping}
        def save(name, data):
            return p.file(name, json.dumps(data, ensure_ascii=False))
        submitted = p.submit("script", "--scope", save("取材.json", scope),
                             "--scene-thoughts", save("导演.json", notes), path=script)
        stamp = submitted["stamp"]
        brief = p.call("brief", "--item", "script", "--role", "story")
        self.assertIn("voice_lines", brief["message"])
        self.assertIn("对手反应", brief["message"])
        scene = {"scene": "1-1", "seconds": 60, "observation": "第8行动脚，Sevian Corra收脚，显示提醒奏效。"}
        evidence = {"stamp": stamp, "opening": "老师先问孩子的处境", "ending": "门外声音打断谈话",
                    "scenes": [scene], "key_actions": []}
        file = save("故事岗审核.json", evidence)
        with self.assertRaisesRegex(ValueError, "voice_lines"):
            p.vote("script", "story", stamp, "--evidence", file)
        scene["voice_lines"] = [
            {"line": 6, "speaker": "老师", "kind": "dialogue"},
            {"line": 7, "speaker": "Sevian Corra", "kind": "dialogue"},
            {"line": 9, "speaker": "门外老师", "kind": "offscreen"},
            {"line": 10, "speaker": "Lovyn", "kind": "thought"},
        ]
        bad = [dict(row) for row in scene["voice_lines"]]
        bad[-1]["kind"] = "offscreen"
        with self.assertRaisesRegex(ValueError, "声音类型"):
            p.vote("script", "story", stamp, "--evidence",
                   save("错误声型.json", dict(evidence, scenes=[dict(scene, voice_lines=bad)])))
        p.vote("script", "story", stamp, "--evidence", save("故事岗审核.json", evidence))
        self.assertEqual(p.call("status")["items"]["script"]["state"], "approved")

    def test_original_sample_brief_uses_original_not_delivery_tasks(self):
        p = self.fixture
        p.adopt_fixture(main=5)
        p.init("script", "draft", p.source)
        for item in ("direction", "assets", "shots:main"):
            p.accept(item)
        p.submit("sample:main", "--pilot-original", path=p.clip())
        brief = p.call("brief", "--item", "sample:main", "--role", "continuity")["message"]
        self.assertIn("--seen-heard", brief)
        self.assertNotIn("打开本次高清主文件", brief)
