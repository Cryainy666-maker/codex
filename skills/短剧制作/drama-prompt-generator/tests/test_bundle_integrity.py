import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

PACKAGE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PACKAGE / "scripts"))
from bundle_check import check
from refresh_bundle_manifest import refresh, repair_checkout_eol


@unittest.skipUnless(shutil.which("git"), "release-manifest tests need Git")
class BundleIntegrityTest(unittest.TestCase):
    def test_repair_preflights_all_members_and_preserves_the_index_and_untracked_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            skill = repo / "skill"
            skill.mkdir()
            git = ["git", "-C", str(repo)]
            subprocess.run([*git, "init", "-q"], check=True)
            attrs = skill / ".gitattributes"
            attrs.write_bytes(b"* -text\n")
            source = skill / "source.py"
            source.write_bytes(b"print(1)\n")
            binary = skill / "binary.bin"
            binary.write_bytes(b"\x00\n")
            manifest = skill / "bundle-manifest.json"
            manifest.write_bytes(b'{"name":"example"}')
            subprocess.run([*git, "add", "--", "skill"], check=True)
            refresh(skill)
            subprocess.run([*git, "add", "--", "skill/bundle-manifest.json"], check=True)
            index_tree = subprocess.check_output([*git, "write-tree"])
            original_manifest = manifest.read_bytes()
            untracked = skill / "notes.txt"
            untracked.write_bytes(b"work in progress\r\n")

            attrs.write_bytes(b"* -text\r\n")
            source.write_bytes(b"print(2)\r\n")
            with self.assertRaisesRegex(ValueError, "Local content change"):
                repair_checkout_eol(skill)
            self.assertEqual(attrs.read_bytes(), b"* -text\r\n")
            self.assertEqual(source.read_bytes(), b"print(2)\r\n")
            source.write_bytes(b"print(1)\r\n")
            binary.write_bytes(b"\x00\r\n")
            with self.assertRaisesRegex(ValueError, "Local content change"):
                repair_checkout_eol(skill)
            self.assertEqual(attrs.read_bytes(), b"* -text\r\n")
            binary.write_bytes(b"\x00\n")
            self.assertEqual(repair_checkout_eol(skill), 2)
            self.assertEqual(repair_checkout_eol(skill), 0)
            self.assertEqual(attrs.read_bytes(), b"* -text\n")
            self.assertEqual(source.read_bytes(), b"print(1)\n")
            self.assertEqual(manifest.read_bytes(), original_manifest)
            self.assertEqual(untracked.read_bytes(), b"work in progress\r\n")
            self.assertEqual(subprocess.check_output([*git, "write-tree"]), index_tree)

    def test_staged_release_survives_checkout_and_standalone_copy(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            repository = base / "repository"
            skill = repository / "skills" / "分镜"
            skill.mkdir(parents=True)
            git = ["git", "-C", str(repository)]
            subprocess.run([*git, "init", "-q"], check=True)
            shutil.copyfile(PACKAGE / ".gitattributes", skill / ".gitattributes")
            (skill / "LF.txt").write_bytes(b"ok\n")
            (skill / "CRLF.txt").write_bytes(b"ok\r\n")
            (skill / "binary.bin").write_bytes(b"\0\r\n")
            manifest = skill / "bundle-manifest.json"
            manifest.write_text('{"name":"example","files":[]}', encoding="utf-8")
            subprocess.run([*git, "add", "--", "skills"], check=True)

            (skill / "LF.txt").write_bytes(b"no\n")
            refresh(skill)
            self.assertIn("BYTES_CHANGED:LF.txt", check(skill)["errors"])
            original_manifest = manifest.read_bytes()
            refresh(skill)
            self.assertEqual(manifest.read_bytes(), original_manifest)
            subprocess.run([*git, "add", "--", "skills/分镜/bundle-manifest.json"], check=True)
            subprocess.run([*git, "-c", "user.name=test", "-c", "user.email=test@example.test",
                            "-c", "commit.gpgSign=false", "commit", "-qm", "fixture"], check=True)

            for setting in ("true", "false"):
                checkout = base / setting
                subprocess.run(["git", "clone", "-q", "-c", f"core.autocrlf={setting}",
                                str(repository), str(checkout)], check=True)
                standalone = base / ("copy-" + setting)
                shutil.copytree(checkout / "skills" / "分镜", standalone)
                self.assertEqual(check(standalone)["errors"], [])
                cache = standalone / "__pycache__"
                cache.mkdir()
                (cache / "tool.cpython-312.pyc").touch()
                self.assertEqual(check(standalone)["errors"], [])
                (cache / "unexpected.py").touch()
                self.assertIn("PAYLOAD_COVERAGE_MISMATCH", check(standalone)["errors"])
                (standalone / "binary.bin").unlink()
                self.assertIn("MISSING:binary.bin", check(standalone)["errors"])
                data = json.loads(original_manifest)
                data["files"][0]["path"] = "../outside"
                (standalone / manifest.name).write_text(json.dumps(data), encoding="utf-8")
                self.assertIn("PATH_ESCAPE", check(standalone)["errors"])


if __name__ == "__main__":
    unittest.main()
