import json
from pathlib import Path
import tempfile
import unittest

from test_prompt_guard import sample_segment, pg
from pilot import writing_template
from prompt_review import current_prompt_skill
from screenplay import compare_to_shots


class FinalDeliveryVoiceTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.copy = self.root / "A.txt"
        self.opening = writing_template(current_prompt_skill())["UNIFIED_OPENING"]

    def draft(self, language="普通话，带自然川音", line="先别急，把这句话翻译给他听。"):
        onset = f"本段0—2.5秒 甲｜Audio1（演法：{language}）「{line}」"
        carry = "本段1.5—2.5秒 甲｜Audio1 接完上一镜原句。"
        part = sample_segment(duration=3, voice="Audio1", dialogue=onset)
        start = part.index("分镜01")
        end = part.index(pg.SOURCE_TEXT_TAIL)
        body = part[start:end].strip()
        first = body.replace("分镜01 0—3秒", "分镜01 0—1.5秒")
        second = body.replace("分镜01 0—3秒", "分镜02 1.5—3秒").replace(onset, carry)
        return (part[:start] + first + "\n\n" + second + "\n\n" + part[end:]).replace(
            "9:16竖屏，写实电影影像，真人实拍。", self.opening, 1
        )

    def check(self, copy, **options):
        self.copy.write_text(copy, encoding="utf8")
        return pg.final_copy_record(self.copy, **options)

    def test_original_mandarin_regional_accent_and_approved_dialect_keep_same_voice_and_one_onset(self):
        for language, line in (
            ("普通话，带自然川音", "先别急，把这句话翻译给他听。"),
            ("按已审四川话原句说", "你莫急，把这句话翻译给他听。"),
        ):
            with self.subTest(language=language):
                copy = self.draft(language, line)
                result = self.check(copy)
                self.assertEqual(result["delivery_status"], "format_checked")
                self.assertEqual((result["shots_checked"], result["voice_cues"], result["original_lines"]), (2, 2, 1))
                compare_to_shots({"dialogue": [{"speaker": "甲", "line": line, "scene": "1-1"}], "thoughts": []},
                                 [copy], None)

    def test_explicit_translation_and_misuse_are_rejected_in_direction_only(self):
        for note, error in (
            ("把本句翻译成英文再说", "临场翻译"),
            ("将正式已录对白轨作为音色参考", "当作音色参考"),
            ("用剧情混音当音色", "当作音色参考"),
        ):
            with self.subTest(note=note), self.assertRaisesRegex(ValueError, error):
                self.check(self.draft(note))
            trailing = self.draft().replace("翻译给他听。」", f"翻译给他听。」（演法：{note}）", 1)
            with self.subTest(trailing=note), self.assertRaisesRegex(ValueError, error):
                self.check(trailing)
        self.assertEqual(self.check(self.draft("普通话，采用已听单人音色，保持原句"))["delivery_status"], "format_checked")
        self.assertEqual(self.check(self.draft("不要把正式对白轨当作音色参考"))["delivery_status"], "format_checked")

    def test_extra_field_replayed_onset_and_bad_window_remain_blocked(self):
        copy = self.draft()
        for modified, error in (
            (copy.replace("出场角色：", "语言：普通话\n出场角色：", 1), "额外字段"),
            (copy.replace("接完上一镜原句。", "接完上一镜原句「先别急，把这句话翻译给他听。」"), "起声处写一次"),
            (copy.replace("本段1.5—2.5秒", "本段1.5—1.5秒"), "正时长"),
        ):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                self.check(modified)

    def test_adopted_script_blocks_rewriting_exact_words(self):
        script = {"dialogue": [{"speaker": "甲", "line": "你莫急，把这句话翻译给他听。", "scene": "1-1"}], "thoughts": []}
        with self.assertRaisesRegex(ValueError, "与剧本第1句"):
            compare_to_shots(script, [self.draft("按已审四川话原句说", "你别急，把这句话翻译给他听。")], None)

    def test_same_final_bytes_need_the_real_two_distinct_roles(self):
        copy = self.draft()
        identity = self.check(copy)["copy_identity"]
        receipts = []
        for role in ("story", "continuity"):
            evidence = self.root / (role + ".json")
            evidence.write_text(json.dumps({
                "schema": "china-pilot/copy-review/2", "role": role, "reviewer": "测试专用" + role,
                "decision": "pass", "copy_identity": identity,
                **({"cuts": [{"left_segment": "A", "left_shot": 1, "right_segment": "A", "right_shot": 2,
                              "edge": {"kind": "l_cut", "scene": "same", "basis": ["sound"],
                                       "exit": "把这句话翻译给他听", "entry": "接完上一镜原句",
                                       "method": "直接入画", "link": "把这句话翻译给他听，跨切后接完上一镜原句。"}}]}
                   if role == "continuity" else {}),
                "observations": [{"segment": "A", "shot": 2, "quote": "接完上一镜原句。",
                                  "observation": "试例中第二镜接完同一声主原句。"}],
            }, ensure_ascii=False), encoding="utf8")
            receipts.append(evidence)
        self.assertEqual(self.check(copy, reviews=receipts, author="测试作者")["delivery_status"], "approved")
        with self.assertRaisesRegex(ValueError, "须收齐"):
            self.check(copy, reviews=receipts[:1], author="测试作者")
        with self.assertRaisesRegex(ValueError, "指纹不符"):
            self.check(copy.replace("带自然川音", "带自然口音"), reviews=receipts, author="测试作者")


if __name__ == "__main__":
    unittest.main()
