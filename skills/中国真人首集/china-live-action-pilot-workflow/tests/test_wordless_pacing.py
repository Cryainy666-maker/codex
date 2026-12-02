from decimal import Decimal as D
import hashlib
import unittest
from test_prompt_guard import sample_segment
from live_action_text import audit_episode, analyze_segment, wordless_pacing, SOURCE_TEXT_TAIL


def silent_receipt(segment, part, number):
    return {segment: {"sha256": hashlib.sha256(part.encode("utf8")).hexdigest(), "shots": [
        {"shot": i, "picture": "她放下钥匙。", "trigger": "回看门口", "result": "钥匙落桌"}
        for i in range(1, number + 1)]}}


class PacingTests(unittest.TestCase):
    def test_approved_short_silence_exact_boundary(self):
        self.assertEqual(wordless_pacing([], D("2"), "测试")["longest_seconds"], 2)
        with self.assertRaisesRegex(ValueError, "2.001秒"):
            wordless_pacing([], D("2.001"), "测试")

    def test_repeated_exempt_shots_cannot_pass(self):
        part = sample_segment(duration=4)
        row = part[part.index("分镜01"):part.index(SOURCE_TEXT_TAIL)].strip()
        part = part.replace(row, row.replace("0—4", "0—2") + "\n\n" +
                            row.replace("分镜01 0—4", "分镜02 2—4"))
        with self.assertRaisesRegex(ValueError, "超过2秒"):
            analyze_segment(part, shot_dialogue=True, silence=silent_receipt("A", part, 2))

    def test_segment_change_does_not_reset_clock(self):
        a, b = (sample_segment(segment=name, duration=2) for name in ["A", "B"])
        scope = {**silent_receipt("A", a, 1), **silent_receipt("B", b, 1)}
        for part in [a, b]:
            analyze_segment(part, shot_dialogue=True, silence=scope)
        with self.assertRaisesRegex(ValueError, "含跨段"):
            audit_episode([a,b], shot_dialogue=True, silence=scope)
        with self.assertRaisesRegex(ValueError, "含跨段"):
            audit_episode([a,b], shot_dialogue=True, silence=scope, complete=False, adjacent_wordless=True)

    def test_real_dialogue_and_realized_monologue_only(self):
        part = sample_segment(duration=2, dialogue='本镜0.4—1.25秒，甲：“请等等。”')
        out = audit_episode([part], shot_dialogue=True)["dialogue_pacing"]["raw_episode"]
        self.assertEqual(out["gaps"], [[0.0, 0.4],[1.25, 2.0]])
        ledger = {"basis": "measured", "intervals": [], "dialogue_intervals": [
            {"speaker":"甲","line":"请等等。","start":2.1,"end":4.1}]}
        with self.assertRaisesRegex(ValueError, "实际成片"):
            audit_episode([part], measured_duration_seconds=6, ledger=ledger)
        ledger["dialogue_intervals"][0]["start"] = 2
        self.assertEqual(audit_episode([part], measured_duration_seconds=6, ledger=ledger)
                         ["dialogue_pacing"]["measured_episode"]["longest_seconds"], 2)
