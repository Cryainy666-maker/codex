#!/usr/bin/env python3
"""Regression tests for Jumeng prompt headings and source fingerprint guards."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from extract_jumeng_prompts import (
    ExtractionError,
    extract_blocks,
    prepare_batch,
    verify_manifest,
)


def prompt_body(label: str) -> list[str]:
    return [
        "素材映射：",
        f"人物：{label}",
        "画质稳定性和禁止项：",
        "人物稳定，无文字。",
    ]


class ExtractJumengPromptsTests(unittest.TestCase):
    def test_old_heading_format_remains_supported(self) -> None:
        paragraphs = ["段落EP18-01", *prompt_body("旧格式")]
        blocks = extract_blocks(paragraphs)
        self.assertEqual([block.id for block in blocks], ["EP18-01"])

    def test_bracket_independent_paragraph_format_is_supported(self) -> None:
        paragraphs: list[str] = []
        for number in range(1, 5):
            paragraphs.extend(
                [
                    f"【EP18 独立段落{number:02d} 00:00.000-00:10.000 时长10.000秒】",
                    *prompt_body(f"新版{number}"),
                ]
            )
        blocks = extract_blocks(paragraphs)
        self.assertEqual(
            [block.id for block in blocks],
            ["EP18-01", "EP18-02", "EP18-03", "EP18-04"],
        )

    def test_timed_segment_heading_format_is_supported(self) -> None:
        paragraphs = [
            "EP13 段落1｜00:00.00–00:21.42｜21.42秒",
            *prompt_body("时间段格式"),
            "EP13 段落02|00:21.42–00:42.50|21.08秒",
            *prompt_body("半角竖线格式"),
        ]
        blocks = extract_blocks(paragraphs)
        self.assertEqual([block.id for block in blocks], ["EP13-01", "EP13-02"])

    def test_manifest_guard_detects_origin_change(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir_text:
            temp_dir = Path(temp_dir_text)
            origin = temp_dir / "origin.txt"
            snapshot = temp_dir / "snapshot.txt"
            content = "\n".join(["段落EP18-01", *prompt_body("人物")])
            origin.write_text(content, encoding="utf-8")
            snapshot.write_text(content, encoding="utf-8")
            blocks = extract_blocks(content.splitlines())
            manifest_path = prepare_batch(
                snapshot, blocks, temp_dir / "batch", None, origin
            )

            matched, result = verify_manifest(origin, manifest_path)
            self.assertTrue(matched)
            self.assertEqual(result["status"], "match")

            origin.write_text(content + "\n已更新", encoding="utf-8")
            matched, result = verify_manifest(origin, manifest_path)
            self.assertFalse(matched)
            self.assertEqual(result["status"], "mismatch")
            self.assertIn("sha256", result["changed_fields"])

    def test_old_manifest_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir_text:
            temp_dir = Path(temp_dir_text)
            source = temp_dir / "source.txt"
            manifest = temp_dir / "manifest.json"
            source.write_text("data", encoding="utf-8")
            manifest.write_text(json.dumps({"source": str(source)}), encoding="utf-8")
            with self.assertRaisesRegex(ExtractionError, "旧版不安全清单"):
                verify_manifest(source, manifest)


if __name__ == "__main__":
    unittest.main()
