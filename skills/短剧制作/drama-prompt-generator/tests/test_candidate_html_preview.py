"""Execute the documented text-only preview; no browser, media or release proof."""
import re
import unittest
from pathlib import Path
from unittest.mock import patch
import test_fixed_export167 as support
import fixed_export
import prompt_workflow as pw


class CandidateHtmlPreviewTests(unittest.TestCase):
    def setUp(self):
        self.fixture = support.FixedExport167('runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        text = (Path(__file__).resolve().parents[1] / 'assets/write-plan.md').read_text('utf-8')
        self.block = next(block for block in re.findall(r'```python\n(.*?)\n```', text, re.S)
                          if block.startswith('# candidate-html-preview:'))
        self.destination = self.fixture.root / 'work/new-preview'

    def test_actual_compiler_text_is_materialized_utf8_lf_without_claiming_media_pack(self):
        files = fixed_export.compile_export(self.fixture.api, self.fixture.pp)
        self.assertTrue(any(row['kind'] != 'text' for row in files.values()))
        scope = {'preview_dir': self.destination, 'project_path': self.fixture.pp}
        with patch.object(pw, 'compile_export', return_value=files) as compile_call:
            exec(self.block, scope)
        compile_call.assert_called_once_with(self.fixture.pp, package_registered_audio=False)
        actual = (self.destination / '00_提示词.html').read_bytes()
        self.assertEqual(actual, files['00_提示词.html']['text'].encode('utf-8'))
        self.assertNotIn(b'\r\n', actual)
        self.assertEqual([p.name for p in self.destination.iterdir()], ['00_提示词.html'])

    def test_existing_preview_directory_is_refused_before_compile(self):
        self.destination.mkdir(parents=True)
        original = self.destination / '00_提示词.html'
        original.write_bytes(b'preserved first attempt')
        with patch.object(pw, 'compile_export') as compile_call:
            with self.assertRaises(FileExistsError):
                exec(self.block, {'preview_dir': self.destination, 'project_path': self.fixture.pp})
        compile_call.assert_not_called()
        self.assertEqual(original.read_bytes(), b'preserved first attempt')

    def test_nontext_compiler_item_is_rejected_without_html_or_pass_record(self):
        with patch.object(pw, 'compile_export', return_value={'00_提示词.html': {'kind': 'copy'}}):
            with self.assertRaisesRegex(ValueError, 'CANDIDATE_HTML_TEXT_REQUIRED'):
                exec(self.block, {'preview_dir': self.destination, 'project_path': self.fixture.pp})
        self.assertEqual(list(self.destination.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
