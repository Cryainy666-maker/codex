"""Preserve lexical boundaries while accepting normal document layout whitespace."""
import importlib.util
from pathlib import Path
import unittest
import unicodedata

spec = importlib.util.spec_from_file_location("boundary_fixture", Path(__file__).with_name("test_word_pair_content_extensions.py"))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)

class WordBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.WordPairContentExtensionTests()
        self.f.setUp()

    def tearDown(self):
        self.f.tearDown()

    def change(self, before, after, bilingual=False):
        rows = self.f.bi if bilingual else self.f.es
        changed = [(key, text.replace(before, after)) for key, text in rows]
        self.assertNotEqual(changed, rows)
        self.f.write_docx("bi.docx" if bilingual else "es.docx", changed)

    def test_valid_layout_whitespace_still_passes(self):
        for bilingual in (False, True):
            rows = self.f.bi if bilingual else self.f.es
            changed = [(key, text.replace("Inés Valdés", "Inés\u00a0\u00a0Valdés")
                        .replace("(VO)", " ( VO ) \n")
                        .replace("（VO）", " （ VO ） \n")
                        .replace("No voy a volver.", "No  voy\na\u00a0volver.")
                        .replace("Volví por mis cosas.", "Volví  por\nmis cosas.")
                        .replace("中文：", "\n 中文 ： \n")) for key, text in rows]
            self.f.write_docx("bi.docx" if bilingual else "es.docx", changed)
        self.assertEqual(self.f.check()["status"], "STRUCTURE_PASS", self.f.check())

    def test_spanish_body_joined_words_fail(self):
        self.change("No voy a volver.", "Novoyavolver.")
        self.assertEqual(self.f.check()["status"], "FAIL")

    def test_spanish_word_split_fails(self):
        self.change("Volví por", "Vol ví por")
        self.assertEqual(self.f.check()["status"], "FAIL")

    def test_full_name_joined_in_either_language_fails(self):
        for bilingual in (False, True):
            with self.subTest(bilingual=bilingual):
                self.f.write_pair()
                self.change("Inés Valdés", "InésValdés", bilingual)
                self.assertEqual(self.f.check()["status"], "FAIL")

    def test_title_frontmatter_role_direction_boundaries_are_checked(self):
        for before, after in [
            ("El regreso", "Elregreso"),
            ("Versión de trabajo", "Versióndetrabajo"),
            ("compras y suministros", "comprasysuministros"),
            ("sin imitar VO", "sinimitarVO"),
            ("La carta", "Lacarta"),
            ("EPISODIO 01", "EPISODIO01"),
            ("abre la carta", "abrelacarta")]:
            with self.subTest(before=before):
                self.f.write_pair()
                self.change(before, after)
                self.assertEqual(self.f.check()["status"], "FAIL")

    def test_nfc_and_chinese_layout_whitespace_remain_compatible(self):
        es = [(key, unicodedata.normalize("NFD", text)) for key, text in self.f.es]
        bi = [(key, text.replace("我不会回来。", "我 不 会 回 来 。")) for key, text in self.f.bi]
        self.f.write_docx("es.docx", es)
        self.f.write_docx("bi.docx", bi)
        self.assertEqual(self.f.check()["status"], "STRUCTURE_PASS", self.f.check())

if __name__ == "__main__":
    unittest.main()

