import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from test_pilot import fixture_prompt_receipt, workflow_segment
from test_prompt_guard import sample_segment
from live_action_text import analyze_segment
from prompt_review import TRANSITION_REVIEW, current_prompt_skill, review_prompt, shot_pass


class PromptSkillSourceTest(unittest.TestCase):
    def test_dependency_lookup_version_relocation_and_template_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            suite, installed = root / "suite", root / "installed"
            live, common = "chinese-live-action-prompts", "drama-prompt-generator"
            for where, name in ((suite, live), (installed, common)):
                skill = where / name
                skill.mkdir(parents=True)
                body = f'---\nname: {name}\nmetadata:\n  version: "2.3.4"\n---\n'
                if name == live:
                    body += f"[模板](../{common}/assets/write-plan.md#按十栏填写)\n"
                (skill / "SKILL.md").write_text(body, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "assets/write-plan.md"):
                current_prompt_skill(suite / "pilot", installed)
            template = installed / common / "assets/write-plan.md"
            template.parent.mkdir()
            template.write_text("旧模板", encoding="utf-8")
            result = current_prompt_skill(suite / "pilot", installed)
            self.assertEqual(result["sha256"], hashlib.sha256((suite / live / "SKILL.md").read_bytes()).hexdigest())
            self.assertEqual(result["dependencies"][0]["version"], "2.3.4")
            self.assertEqual(result["dependencies"][1]["path"], str(template))
            shutil.copytree(installed / common, suite / common)
            relocated = current_prompt_skill(suite / "pilot", installed)
            self.assertEqual(relocated["fingerprint"], result["fingerprint"])
            (suite / common / "assets/write-plan.md").write_text("新模板", encoding="utf-8")
            updated = current_prompt_skill(suite / "pilot", installed)
            self.assertEqual(updated["sha256"], result["sha256"])
            self.assertNotEqual(updated["fingerprint"], result["fingerprint"])
            # A partial package must not silently borrow a different edition's template.
            (suite / common / "assets/write-plan.md").unlink()
            with self.assertRaisesRegex(ValueError, "assets/write-plan.md"):
                current_prompt_skill(suite / "pilot", installed)
            with self.assertRaisesRegex(ValueError, live):
                current_prompt_skill(root / "pilot", root / "empty")


class PromptReceiptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.state = {"segments": ["A", "B"], "items": {}}
        info = {"sha256": "f" * 64}
        self.state["items"]["text"] = {"stamp": "整本2", "prompt_skill": info}
        for name in self.state["segments"]:
            path = self.root / (name + ".txt")
            path.write_text(workflow_segment(name, 5, picture=f"{name}段：她把钥匙放回桌边。"), encoding="utf-8")
            self.state["items"]["shots:" + name] = {
                "stamp": name + "02", "prompt_skill": info, "files": [{"path": str(path)}]}

    def verify(self, data, item="shots:A", role="continuity"):
        path = self.root / "receipt.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        review_prompt(self.state, item, role, {"path": str(path)})

    def test_segment_identity_timing_order_and_source_anchors(self):
        item, role = "shots:A", "continuity"
        data = fixture_prompt_receipt(self.state, item, role)
        self.verify(data)
        for label, change in [
            ("item", lambda x: x.update(item="shots:B")), ("stamp", lambda x: x.update(stamp="A01")),
            ("role", lambda x: x.update(role="story")), ("技能", lambda x: x.update(prompt_skill_sha256="old")),
            ("段首", lambda x: x.update(header="本段必要约束：")), ("固定末行", lambda x: x.update(tail="没抄尾行")),
            ("漏镜", lambda x: x["shots"].pop(1)), ("重复", lambda x: x["shots"][1].update(shot=1)),
            ("起止", lambda x: x["shots"][1].update(start="2.01")),
            ("画面", lambda x: x["shots"][0].update(visible="B段")),
            ("声栏", lambda x: x["shots"][0].update(sound="钥匙放在A3处。")),
            ("独立结论", lambda x: x["shots"][0].update(cut="通过"))]:
            with self.subTest(label=label):
                data = fixture_prompt_receipt(self.state, item, role)
                change(data)
                with self.assertRaises(ValueError):
                    self.verify(data)

    def test_reaction_needs_actual_trigger_and_requested_risk_review(self):
        record = self.state["items"]["shots:A"]
        path = Path(record["files"][0]["path"])
        part = sample_segment("A", 0.7, picture="门响，她攥紧了钥匙。")
        path.write_text(part.replace("镜头：中景", "镜头：纯反应镜，近景"), encoding="utf-8")
        record["sound_audit"] = {"review_risks": [{"id": "反应-01", "shot": 1}]}
        data = fixture_prompt_receipt(self.state, "shots:A", "continuity")
        with self.assertRaisesRegex(ValueError, "触发"):
            self.verify(data)
        data["shots"][0]["trigger"] = "有人报出钥匙的名字"
        with self.assertRaisesRegex(ValueError, "触发"):
            self.verify(data)
        data["shots"][0]["trigger"] = "门响"
        with self.assertRaisesRegex(ValueError, "risk_notes"):
            self.verify(data)
        for filler in ("的", "这里已经仔细确认无误。"):
            data["risk_notes"] = {"反应-01": filler}
            with self.assertRaisesRegex(ValueError, "复核结论"):
                self.verify(data)
        data["risk_notes"] = {"反应-01": "触发是门响，看到手指在响声后收紧。"}
        self.verify(data)

    def test_extended_shot_cut_must_name_its_held_action_and_add_judgment(self):
        record = self.state["items"]["shots:A"]
        record["transition_review"] = TRANSITION_REVIEW
        path = Path(record["files"][0]["path"])
        for name, seconds in (("中景", 3), ("纯反应镜，近景", 1)):
            with self.subTest(name=name):
                cue = "她攥紧了钥匙"
                content = sample_segment("A", seconds, picture="门响，她攥紧了钥匙。").replace(
                    "镜头：中景，平视。", f"镜头：{name}，平视。留镜至“{cue}”。")
                path.write_text(content, encoding="utf-8")
                data = fixture_prompt_receipt(self.state, "shots:A", "continuity")
                row = data["shots"][0]
                row["trigger"] = "门响"
                for wrong in (cue, "等到门响再切，这样观众听得清。", "“钥匙”的位置足够清楚才切。"):
                    row["cut"] = wrong
                    with self.assertRaisesRegex(ValueError, "末镜切点判断"):
                        shot_pass(record, data)
                row["cut"] = f"留到“{cue}”再切，这时观众才看清她做了决定。"
                shot_pass(record, data)

    def test_contract_hold_needs_a_judgment_beyond_the_entire_quoted_action(self):
        record = self.state["items"]["shots:A"]
        record["transition_review"] = TRANSITION_REVIEW
        cue = "五指收回，合同仍在对方手里"
        content = sample_segment("A", 3, picture=f"她伸手。{cue}。").replace(
            "镜头：中景，平视。", f"镜头：中景，平视。留镜至“{cue}”。")
        Path(record["files"][0]["path"]).write_text(content, encoding="utf-8")
        data = fixture_prompt_receipt(self.state, "shots:A", "continuity")
        row = data["shots"][0]
        for copy in (cue, f"（“{cue}”）。", f"「{cue}」；{cue}！", f"{cue}。五指收回、合同仍在对方手里。"):
            with self.subTest(cut=copy), self.assertRaisesRegex(ValueError, "末镜切点判断"):
                row["cut"] = copy
                shot_pass(record, data)
        row["cut"] = f"等到“{cue}”才切，早切会让人误以为她已接过合同。"
        shot_pass(record, data)

    def test_tiny_spoken_overlap_can_be_explained_by_its_actual_duration(self):
        record = self.state["items"]["shots:A"]
        record["sound_audit"] = {"review_risks": [{"id": "短声窗-01", "shot": 1,
                                                    "detail": "本镜可核的台词交集共 0.02 秒。"}]}
        data = fixture_prompt_receipt(self.state, "shots:A", "continuity")
        data["risk_notes"] = {"短声窗-01": "0.02秒只留起声，沿用原声接下一镜。"}
        self.verify(data)
        data["risk_notes"]["短声窗-01"] = "0.91秒只留起声，沿用原声接下一镜。"
        with self.assertRaisesRegex(ValueError, "具体声窗"):
            self.verify(data)

    def test_duplicate_cut_needs_visible_or_audible_anchor(self):
        data = fixture_prompt_receipt(self.state, "shots:A", "continuity")
        for shot in data["shots"]:
            shot["cut"] = f"第{shot['shot']}镜：看清后再切。"
        with self.assertRaisesRegex(ValueError, "多镜复用"):
            self.verify(data)
        for shot in data["shots"]:
            shot["cut"] = "这里守住“钥匙”的位置，让观众看清她伸手。"
        self.verify(data)

    def test_proven_speaker_count_conflict_cannot_be_approved_with_a_note(self):
        record = self.state["items"]["shots:A"]
        path = Path(record["files"][0]["path"])
        original = path.read_text(encoding="utf-8")
        for header, blocked in (("三位发声人物均为成人。", True),
                                ("全剧三位发声人物均为成人。", False), ("最多三位发声人物。", False)):
            with self.subTest(header=header):
                body = original.replace("钥匙留在桌边。", "钥匙留在桌边。" + header)
                path.write_text(body, encoding="utf-8")
                record["sound_audit"] = analyze_segment(body, shot_dialogue=True)
                data = fixture_prompt_receipt(self.state, "shots:A", "continuity")
                if blocked:
                    data["risk_notes"] = {"段首声主": "我已经读到“钥匙”，只有甲说话，此项通过。"}
                    with self.assertRaisesRegex(ValueError, "先修正"):
                        self.verify(data)
                else:
                    self.verify(data)

    def test_soundless_shot_can_quote_frozen_empty_dialogue(self):
        path = Path(self.state["items"]["shots:A"]["files"][0]["path"])
        part = sample_segment("A", 1, picture="她捏起钥匙。").replace("音效：场内鞋底轻响。", "音效：无")
        path.write_text(part, encoding="utf-8")
        data = fixture_prompt_receipt(self.state, "shots:A", "continuity")
        data["shots"][0]["sound"] = "对白：无"
        self.verify(data)
        data["shots"][0]["sound"] = "听到钥匙响"
        with self.assertRaisesRegex(ValueError, "声栏"):
            self.verify(data)

    def test_episode_story_voice_and_actual_generation_boundaries(self):
        for role in ("story", "continuity"):
            data = fixture_prompt_receipt(self.state, "text", role)
            self.verify(data, "text", role)
            data["checks"].pop(0)
            with self.assertRaisesRegex(ValueError, "分别核"):
                self.verify(data, "text", role)
        data = fixture_prompt_receipt(self.state, "text", "story")
        data["checks"][0]["segment"] = "B"
        with self.assertRaisesRegex(ValueError, "首段"):
            self.verify(data, "text", "story")
        data = fixture_prompt_receipt(self.state, "text", "continuity")
        for label, change in [
            ("missing", lambda x: x["joins"].clear()), ("extra", lambda x: x["joins"].extend(x["joins"][:1])),
            ("side", lambda x: x["joins"][0].update(left_quote="B段")),
            ("why", lambda x: x["joins"][0].update(reason="")),
            ("sound", lambda x: x["checks"][1].update(quote="她把钥匙放回桌边。"))]:
            with self.subTest(label=label):
                data = fixture_prompt_receipt(self.state, "text", "continuity")
                change(data)
                with self.assertRaises(ValueError):
                    self.verify(data, "text", "continuity")
        self.state["segments"] = ["A"]
        data = fixture_prompt_receipt(self.state, "text", "continuity")
        self.assertEqual(data["joins"], [])
        self.verify(data, "text", "continuity")


if __name__ == "__main__":
    unittest.main()
