import json
import tempfile
import unittest
from pathlib import Path

from test_pilot import pilot
from test_prompt_guard import sample_segment
from prompt_review import (TRANSITION_REVIEW, current_prompt_skill, edge_review, review_sources,
                           transition_episode, transition_library, transition_segment)


PLACE = "厂房的雨篷换成长廊日光，直接切入。"
MATCH = "左上方的钥匙孔圆边接左上方的铜环，圆形对齐。"
HAND = "从递出的手腕接到另一只手接稳。"
HARD = "从门边切到钥匙，之间没有动作或声音承接。"
CONT = "同一镜头不切镜，保持拍摄递手到接稳的过程。"
PIC = "左上方钥匙孔圆边清楚，手腕递出钥匙。铜环在左上方，另一只手接稳。"


class TransitionReviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.skill = current_prompt_skill()
        self.state = {"segments": [], "items": {"text": {"prompt_skill": self.skill}}}

    def segment(self, name, methods, *, modes=None, picture=PIC, seconds=1, hold_at=None):
        path = self.root / (name + ".txt")
        record = {"prompt_skill": self.skill, "transition_review": TRANSITION_REVIEW, "stamp": name + "01"}
        modes = modes or ["fixed"] * len(methods)
        head, sample, tail = sample_segment(name, len(methods) * seconds, picture=PIC if isinstance(picture, (list, tuple)) else picture).split("\n\n", 2)
        shots, rows = [], []
        for i, (method, mode) in enumerate(zip(methods, modes)):
            camera = "镜头沿桌面推向手背。" if mode == "moving" else "固定。"
            shot = sample.splitlines()
            shot[0] = f"分镜{i+1:02} {i*seconds}—{(i+1)*seconds}秒"
            if i+1 == hold_at:
                camera_index = next(j for j, line in enumerate(shot) if line.startswith("镜头："))
                shot[camera_index] += "留镜至“另一只手接稳”。"
            if isinstance(picture, (list, tuple)):
                shot = [part.replace(PIC, picture[i]) for part in shot]
            shots.append("\n".join(shot).replace("转场：直接入画。", "转场：" + method)
                         .replace("运镜：固定。", "运镜：" + camera))
            row = {"shot": i+1, "cut": "“手腕递出钥匙”时要看清递手的方向。",
                   "photo": {"mode": mode, "quote": camera, "frame": "中景",
                                            "purpose": "用中景留住“另一只手接稳”的落点。"}}
            if i+1 == hold_at:
                row["cut"] = "等到“另一只手接稳”才切，观众才能确认钥匙到了谁手里。"
            if i:
                row["edge"] = self.edge(method)
            rows.append(row)
        path.write_text("\n\n".join([head, *shots, tail]), encoding="utf-8")
        record["files"] = [pilot.file_ref(path)]
        self.state["segments"].append(name)
        self.state["items"]["shots:" + name] = record
        receipt = {"item": "shots:" + name, "stamp": record["stamp"], "role": "continuity",
                   "prompt_skill_sha256": self.skill["sha256"], "shots": rows}
        self.sign(record, receipt)
        return record, receipt

    def sign(self, record, receipt):
        path = self.root / (receipt["item"].replace(":", "-") + ".json")
        path.write_text(json.dumps(receipt, ensure_ascii=False), encoding="utf-8")
        record["reviews"] = {"continuity": {"evidence": pilot.file_ref(path), "stamp": record["stamp"],
                                            "decision": "pass"}}

    def edge(self, method):
        if method == MATCH:
            return {"kind": "graphic_match", "scene": "time", "scene_exit": "当晚", "scene_entry": "次日清晨",
                    "basis": ["visual"], "method": method, "exit": "钥匙孔圆边",
                    "entry": "铜环", "match": "钥匙孔圆边与铜环在同一位置，两幅以圆形呼应。"}
        if method == PLACE:
            return {"kind": "hard_cut", "scene": "place", "scene_exit": "厂房的雨篷", "scene_entry": "长廊日光",
                    "basis": ["none"], "method": method, "exit": "厂房的雨篷", "entry": "长廊日光"}
        kind, basis = {HARD: ("hard_cut", ["none"]), CONT: ("continue", []),
                       HAND: ("action_match", ["action"])}[method]
        return {"kind": kind, "scene": "same", "basis": basis, "method": method,
                "exit": "手腕递出", "entry": "另一只手接稳",
                "link": "手腕递出后，另一只手接稳，是同一次交接。"}

    def test_same_scene_cut_break_is_local_regardless_of_denominator(self):
        for name, methods in (("A", [HAND, HARD]), ("B", [HAND, HARD, HAND, HAND, HAND])):
            rec, data = self.segment(name, methods)
            with self.assertRaisesRegex(ValueError, "分镜01→02.*待人工复核"):
                transition_segment(rec, data)
            data["shots"][1]["edge"]["decision"] = "broken"
            with self.assertRaisesRegex(ValueError, "分镜01→02.*确认同场断点"):
                transition_segment(rec, data)
        rec, data = self.segment("C", [HAND] * 4, modes=["fixed", "moving", "moving", "moving"])
        del data["shots"][0]["photo"]["purpose"]
        self.assertEqual(transition_segment(rec, data)["fixed"], 1)
        data["shots"][0]["photo"]["mode"] = "moving"
        with self.assertRaisesRegex(ValueError, "摄影运动"):
            transition_segment(rec, data)

    def test_real_episode_cut_and_cross_segment_scene(self):
        self.segment("A", [HAND, HAND], picture=PIC + "厂房的雨篷落水。")
        self.segment("B", [PLACE, HAND], picture=PIC + "长廊日光照进玻璃窗。")
        join = {"left": "A", "right": "B", "edge": self.edge(PLACE)}
        self.assertEqual(transition_episode(self.state, {"joins": [join]}), {"cuts_reviewed": 3})
        join["edge"]["scene_entry"] = "B卡"
        with self.assertRaisesRegex(ValueError, "A段分镜02→B段分镜01.*时空变化线索"):
            transition_episode(self.state, {"joins": [join]})
        join["edge"].update(scene="same", basis=["none"], decision="broken")
        with self.assertRaisesRegex(ValueError, "A段分镜02→B段分镜01.*确认同场断点"):
            transition_episode(self.state, {"joins": [join]})

    def test_clear_change_without_special_and_same_scene_with_special(self):
        rec, data = self.segment("A", [HAND, MATCH], picture=[PIC + "当晚。", PIC + "次日清晨。"])
        self.assertEqual(transition_segment(rec, data)["cuts_reviewed"], 1)
        data["shots"][1]["edge"]["scene"] = "same"
        with self.assertRaisesRegex(ValueError, "同场.*特殊转场"):
            transition_segment(rec, data)
        rec, data = self.segment("B", [HAND, PLACE], picture=[PIC + "厂房的雨篷。", PIC + "长廊日光。"])
        self.assertEqual(transition_segment(rec, data)["cuts_reviewed"], 1)

    def test_single_shot_true_continuation_and_stale_receipts(self):
        rec, data = self.segment("A", [HAND])
        self.assertFalse(transition_episode(self.state, {"joins": []})["cuts_reviewed"])
        self.segment("B", [CONT])
        self.assertFalse(transition_episode(self.state, {"joins": [
            {"left": "A", "right": "B", "edge": self.edge(CONT)}]})["cuts_reviewed"])
        vote = rec["reviews"]["continuity"]
        receipt = Path(vote["evidence"]["path"])
        receipt.write_text(receipt.read_text(encoding="utf-8") + " ", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "回执已变化"):
            transition_episode(self.state, {"joins": [{"left":"A","right":"B","edge": self.edge(CONT)}]})
        del rec["transition_review"]
        with self.assertRaisesRegex(ValueError, "旧审"):
            transition_episode(self.state, {"joins": [{"left":"A","right":"B","edge": self.edge(CONT)}]})

    def test_real_continuation_is_one_camera_unit_and_cannot_hide_long_take(self):
        first, data = self.segment("A", [HAND, CONT])
        self.assertEqual(transition_segment(first, data)["camera_units"], 1)
        self.segment("B", [CONT])
        with self.assertRaisesRegex(ValueError, "超过2"):
            transition_episode(self.state, {"joins":[{"left":"A", "right":"B", "edge": self.edge(CONT)}]})
        first, data = self.segment("C", [HAND, CONT], seconds=0.5)
        path = Path(first["files"][0]["path"])
        path.write_text(path.read_text(encoding="utf-8").replace("镜头：中景", "镜头：纯反应镜，中景"), encoding="utf-8")
        first["files"] = [pilot.file_ref(path)]
        with self.assertRaisesRegex(ValueError, "超过0.8"):
            transition_segment(first, data)

    def test_full_camera_unit_holds_once_at_its_actual_cut(self):
        self.segment("A", [HAND, CONT, CONT])
        last, receipt = self.segment("B", [CONT, CONT, HAND], hold_at=2)
        joins = [{"left": "A", "right": "B", "edge": self.edge(CONT)}]
        self.assertEqual(transition_episode(self.state, {"joins": joins})["cuts_reviewed"], 1)
        receipt["shots"][1]["cut"] = "只需看到手腕递出钥匙就可以切走。"
        self.sign(last, receipt)
        with self.assertRaisesRegex(ValueError, "末镜切点判断"):
            transition_episode(self.state, {"joins": joins})

    def test_overlong_first_card_binds_its_signed_exception_to_the_actual_successor(self):
        left, receipt = self.segment("A", [HAND], seconds=2.1)
        self.state["segments"].append("B")
        with self.assertRaisesRegex(ValueError, "超过2"):
            transition_segment(left, receipt, state=self.state)
        self.state["segments"].pop()
        right, ending = self.segment("B", [CONT], seconds=1.4, hold_at=1)
        proof = transition_segment(left, receipt, state=self.state)["continued_in"]
        self.assertEqual(proof, {"segment": "B", "sha256": right["files"][0]["sha256"]})
        joins = [{"left": "A", "right": "B", "edge": self.edge(CONT)}]
        self.assertFalse(transition_episode(self.state, {"joins": joins})["cuts_reviewed"])
        # A mistaken cut judgment closes A as a standalone shot again.
        right_path = Path(right["files"][0]["path"])
        right_path.write_text(right_path.read_text(encoding="utf-8").replace(CONT, HAND), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "超过2"):
            transition_segment(left, receipt, state=self.state)
        right["files"] = [pilot.file_ref(right_path)]
        with self.assertRaisesRegex(ValueError, "超过2"):
            transition_episode(self.state, {"joins": [{"left": "A", "right": "B", "edge": self.edge(HAND)}]})

    def test_overlong_unit_requires_each_cut_judgment_against_its_own_shot(self):
        record, data = self.segment("A", [HAND, CONT, CONT], hold_at=3)
        self.assertEqual(transition_segment(record, data)["camera_units"], 1)
        data["shots"][0]["cut"] = "应该给动作一些时间。"
        with self.assertRaisesRegex(ValueError, "分镜01的切点判断"):
            transition_segment(record, data)

    def test_cross_segment_unit_uses_the_full_shot_to_classify_a_reaction(self):
        self.segment("A", [HAND], seconds=0.5)
        last, data = self.segment("B", [CONT, CONT], seconds=0.5)
        path = Path(last["files"][0]["path"])
        path.write_text(path.read_text(encoding="utf-8").replace("镜头：中景", "镜头：纯反应镜，中景"), encoding="utf-8")
        last["files"] = [pilot.file_ref(path)]
        result = transition_episode(self.state, {"joins": [
            {"left": "A", "right": "B", "edge": self.edge(CONT)}]})
        self.assertFalse(result["cuts_reviewed"])

    def test_false_labels_and_sound_only_claims(self):
        rec, data = self.segment("A", [HAND, HAND])
        library = transition_library(rec)
        first, second = review_sources(rec)["shots"]
        def check(edge):
            return edge_review(library, first, second, edge, location="测试镜对")
        for kind, basis in (("invented_wipe", ["visual"]), ("graphic_match", ["visual"]),
                            ("continue", []), ("action_match", ["sound"])):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                check(dict(self.edge(HAND), kind=kind, basis=basis, match="两手有呼应。"))
        with self.assertRaisesRegex(ValueError, "切出"):
            check(dict(self.edge(HAND), kind="sound_bridge", basis=["sound"]))
        first["sound_lanes"] = ["独白：后配瑶瑶的心声", "音效：持续的环境底噪"]
        second["sound_lanes"] = list(first["sound_lanes"])
        for quote in ("瑶瑶的心声", "环境底噪"):
            with self.subTest(quote=quote), self.assertRaisesRegex(ValueError, "切出"):
                check(dict(self.edge(HAND), kind="l_cut", basis=["sound"], exit=quote, entry=quote))
        second["transition"] = "以前镜的门框遮挡接纸钱。"
        first["staging"], second["staging"] = "走廊", "纸店"
        change = {"scene": "place", "scene_exit": "走廊", "scene_entry": "纸店"}
        first["visible"], second["visible"] = "门框在画面右侧。", "纸钱已经展开。"
        with self.assertRaisesRegex(ValueError, "真实前幅"):
            check({**change, "kind": "foreground_wipe", "basis": ["visual"], "exit": "门框", "entry": "纸钱",
                   "match": "由门框移过去揭出纸钱。", "method": second["transition"]})
        first["visible"], second["visible"] = "门框向左遮满画幅。", "门框沿左边移开，露出纸钱。"
        self.assertTrue(check({**change, "kind": "foreground_wipe", "basis": ["visual"], "exit": "门框", "entry": "门框",
                                "match": "同一门框左移，前遮后揭。", "method": second["transition"]}))
        first["visible"] = "衣袖外沿向右掠过相框。"
        second["visible"], second["transition"] = "衣袖右侧露出相片。", "沿衣袖边缘右移，逐步揭出相片。"
        contour = {**change, "kind": "contour_mask_wipe", "basis": ["visual"], "exit": "衣袖外沿", "entry": "相片",
                   "match":"沿衣袖外沿向右移动，相片随轮廓显出来。", "method": second["transition"]}
        self.assertTrue(check(contour))
        library["future_type"] = {"label": "新转场", "priority":"常用", "basis":["visual"]}
        with self.assertRaisesRegex(ValueError, "更新真人"):
            check(dict(contour, kind="future_type"))

    def test_exemption_requires_current_source_location_and_evidence(self):
        rec, data = self.segment("A", [HAND, CONT], modes=["protected","protected"], seconds=1.5)
        scope = self.root / "采用原片范围.md"
        scope.write_text("A段分镜01 严格保留原片摄影。\nA段分镜02 严格保留原片摄影。", encoding="utf-8")
        rec["files"].append(pilot.file_ref(scope))
        for row in data["shots"]:
            row["photo"]["source"] = {"path": str(scope), "quote": f"A段分镜{row['shot']:02} 严格保留原片摄影。"}
        self.assertEqual(transition_segment(rec, data)["cuts_reviewed"], 0)
        self.sign(rec, data)
        self.assertFalse(transition_episode(self.state, {"joins": []})["cuts_reviewed"])
        data["shots"][1]["photo"]["source"] = data["shots"][0]["photo"]["source"]
        with self.assertRaisesRegex(ValueError, "分镜02"):
            transition_segment(rec, data)

    def test_five_segments_review_most_mergeable_adjacent_pair(self):
        for name in "ABCDE":
            picture = PIC + "C段铜环特写按采用方案独立成卡交付。" if name == "C" else PIC
            self.segment(name, [HAND], picture=picture)
        joins = [{"left": a, "right": b, "edge": self.edge(HAND)} for a,b in zip("ABCD","BCDE")]
        data = {"joins": joins}
        with self.assertRaisesRegex(ValueError, "达到5"):
            transition_episode(self.state, data)
        data["segment_review"] = {"left":"A", "right":"C", "reason":"可以合。"}
        with self.assertRaisesRegex(ValueError, "实际相邻"):
            transition_episode(self.state, data)
        data["segment_review"].update(left="B")
        with self.assertRaisesRegex(ValueError, "result"):
            transition_episode(self.state, data)
        data["segment_review"].update(result="merge", reason="两边的钥匙孔圆边和铜环可同卡。")
        with self.assertRaisesRegex(ValueError, "segments --merge B C"):
            transition_episode(self.state, data)
        data["segment_review"].update(result="keep_separate", reason="这两段都很好，沿用。")
        with self.assertRaisesRegex(ValueError, "合卡理由"):
            transition_episode(self.state, data)
        data["segment_review"]["reason"] = "B的钥匙孔圆边可以接到C的铜环，但C段铜环特写按采用方案独立成卡交付。"
        self.assertEqual(transition_episode(self.state, data)["cuts_reviewed"], 4)


if __name__ == "__main__":
    unittest.main()
