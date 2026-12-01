from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import install


class SourceInstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name) / "制作项目"
        self.target = self.project / ".agents" / "skills"

    def test_install_retry_keeps_existing_skills_and_cached_bytecode(self):
        other = self.target / "other" / "SKILL.md"
        other.parent.mkdir(parents=True)
        other.write_bytes(b"keep")
        self.assertEqual(install.install(self.project), self.target)
        pilot = self.target / install.SOURCES[0].name
        cache = pilot / "scripts" / "__pycache__" / "pilot.cpython-311.pyc"
        cache.parent.mkdir()
        cache.write_bytes(b"cache")
        self.assertEqual(install.install(self.project), self.target)
        for source in install.SOURCES:
            self.assertTrue((self.target / source.name / "SKILL.md").is_file())
        self.assertEqual(other.read_bytes(), b"keep")
        self.assertEqual(cache.read_bytes(), b"cache")

    def test_conflict_in_last_skill_does_not_partially_install_earlier_skills(self):
        modified = self.target / install.SOURCES[-1].name / "SKILL.md"
        modified.parent.mkdir(parents=True)
        modified.write_bytes(b"local edits")
        with self.assertRaisesRegex(ValueError, "已有技能的内容不同"):
            install.install(self.project)
        self.assertEqual(modified.read_bytes(), b"local edits")
        self.assertEqual(list(self.target.iterdir()), [modified.parent])

    def test_broken_source_manifest_stops_before_publication(self):
        generic = Path(self.temp.name) / install.SOURCES[-1].name
        shutil.copytree(install.SOURCES[-1], generic)
        with (generic / "SKILL.md").open("ab") as stream:
            stream.write(b"broken")
        with patch.object(install, "SOURCES", (*install.SOURCES[:-1], generic)):
            with self.assertRaisesRegex(ValueError, "SKILL.md"):
                install.install(self.project)
        self.assertFalse(self.target.exists())

    def test_concurrent_fresh_install(self):
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(install.install, [self.project, self.project]))
        self.assertEqual(results, [self.target, self.target])
        self.assertEqual({p.name for p in self.target.iterdir()}, {p.name for p in install.SOURCES})

    def test_conflict_during_publication_rolls_back_our_directory_only(self):
        self.target.mkdir(parents=True)
        staged = Path(self.temp.name) / "staging"
        packages = {}
        for name in ("first", "second", "third"):
            skill = staged / name
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_bytes(b"source")
            packages[name] = install.inventory(skill)
        rename = Path.rename

        def publish_and_add_conflict(source, destination):
            renamed = rename(source, destination)
            if destination == self.target / "first":
                conflict = self.target / "second"
                conflict.mkdir()
                (conflict / "SKILL.md").write_bytes(b"someone else's edit")
            return renamed

        with patch.object(Path, "rename", publish_and_add_conflict):
            with self.assertRaises(FileExistsError):
                install.publish(staged, self.target, packages)
        self.assertEqual([p.name for p in self.target.iterdir()], ["second"])
        self.assertEqual((self.target / "second" / "SKILL.md").read_bytes(), b"someone else's edit")


if __name__ == "__main__":
    unittest.main()
