"""Package-level consistency checks: version, links/anchors, six-step baseline, referenced files."""

import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_MD = ROOT / "SKILL.md"
PUNCT = set("（）()《》【】「」『』、，。：；！？“”‘’—·…,.:;!?\"'`~￥$%^&*+=|{}<>[]\\/@")


def load_cli():
    spec = importlib.util.spec_from_file_location(
        "aw_package_consistency", ROOT / "scripts" / "adaptation_workflow.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def slug(text):
    out = []
    for ch in text.strip().lower():
        if ch in PUNCT:
            continue
        out.append("-" if ch in " \t" else ch)
    return "".join(out)


def heading_anchors(path):
    text = path.read_text(encoding="utf-8")
    return {slug(m.group(1)) for m in re.finditer(r"^#{1,6}\s+(.+?)\s*$", text, re.M)}


class PackageConsistencyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = SKILL_MD.read_text(encoding="utf-8")
        match = re.search(r'^\s+version:\s*"([^"]+)"', cls.text, re.M)
        cls.version = match.group(1) if match else ""
        cls.cli = load_cli()

    def test_frontmatter_version_matches_describe(self):
        self.assertTrue(self.version, "SKILL.md frontmatter 缺 version")
        self.assertEqual(self.version, self.cli.describe()["skill_version"])

    def test_local_links_and_anchors_resolve(self):
        broken = []
        for path in sorted(ROOT.rglob("*.md")):
            anchors = (None, set())
            for match in re.finditer(r"\[[^\]]*\]\(([^)\s]+)\)", path.read_text(encoding="utf-8")):
                target = match.group(1)
                if target.startswith(("http://", "https://", "mailto:")):
                    continue
                file_part, _, anchor = target.partition("#")
                target_path = (path.parent / file_part).resolve() if file_part else path.resolve()
                if not target_path.is_file():
                    broken.append((str(path.relative_to(ROOT)), target, "missing file"))
                    continue
                if anchor and target_path.suffix == ".md":
                    if anchors[0] != target_path:
                        anchors = (target_path, heading_anchors(target_path))
                    if anchor.lower() not in anchors[1]:
                        broken.append((str(path.relative_to(ROOT)), target, "missing anchor"))
        self.assertEqual(broken, [], "Markdown 存在断链或断锚")

    def test_six_steps_and_review_baseline(self):
        steps = [line for line in self.text.splitlines() if re.match(r"^\| \*\*\d\. ", line)]
        self.assertEqual(len(steps), 6, "SKILL.md 六步表应为 6 行")
        self.assertIn("基础共10份", self.text)
        baseline = self.cli.describe()["delivery_review_baseline"]
        self.assertEqual(len(baseline), 10, "交付基础审阅应为 10 份")
        pairs = [(item["stage"], item["kind"]) for item in baseline]
        for stage in ("analysis", "design", "draft"):
            for kind in ("process_before", "process_after", "independent_consensus"):
                self.assertIn((stage, kind), pairs)
        self.assertEqual([pair for pair in pairs if pair[1] == "final_check"], [("delivery", "final_check")])

    def test_required_reference_files_exist(self):
        for name in (
            "references/program-contract.md",
            "references/analysis-and-adaptation.md",
            "references/review-and-release.md",
            "references/character-interview.md",
            "references/narration-led-tuiwen.md",
            "references/paywall-and-payoff.md",
            "references/three-stage-handoff.md",
            "references/project-template.json",
            "scripts/adaptation_workflow.py",
            "scripts/check_word_pair.py",
        ):
            self.assertTrue((ROOT / name).is_file(), "缺少必需文件: " + name)


if __name__ == "__main__":
    unittest.main()
