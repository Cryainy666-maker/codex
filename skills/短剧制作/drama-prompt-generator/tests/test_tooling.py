"""SYNTHETIC controls for 1.6.4 tooling: version single source, rules search, media template, asset add."""
import json
import tempfile
import unittest
from pathlib import Path

from test_workflow import Fixture, w

PNG = (b'\x89PNG\r\n\x1a\n' + b'\x00\x00\x00\rIHDR' + b'\x00\x00\x00\x01\x00\x00\x00\x01'
       + b'\x08\x02\x00\x00\x00\x90wS\xde' + b'\x00\x00\x00\x00IEND\xaeB`\x82')


class ToolingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='tooling-')
        self.root = Path(self.tmp.name)
        self.f = Fixture(self.root / 'fixture')
        self.f.save()

    def tearDown(self):
        self.tmp.cleanup()

    def test_version_single_source(self):
        version_file = Path(w.__file__).resolve().parent / 'version.txt'
        self.assertTrue(version_file.is_file())
        self.assertEqual(w.VERSION, version_file.read_text(encoding='utf-8').strip())

    def test_bump_version_preview_does_not_write(self):
        before = w.VERSION
        result = w.bump_version('9.9.9-a', write_changes=False)
        self.assertEqual(result['status'], 'VERSION_BUMP_PREVIEW_NOT_WRITTEN')
        self.assertEqual(w.VERSION, before)
        with self.assertRaises(ValueError):
            w.bump_version('bad-version', write_changes=False)

    def test_rules_search_finds_rules(self):
        result = w.rules_search('空镜', limit=5)
        self.assertEqual(result['status'], 'RULES_SEARCH')
        self.assertTrue(result['hits'])
        for hit in result['hits']:
            self.assertTrue((Path(w.__file__).resolve().parent.parent / hit['file']).is_file())

    def test_media_review_template_is_pending(self):
        out = self.root / 'media.json'
        result = w.media_review_template(self.f.pp, out)
        self.assertEqual(result['status'], 'PENDING_MEDIA_REVIEW_TEMPLATE_ONLY')
        doc = json.loads(out.read_text(encoding='utf-8'))
        self.assertEqual(len(doc['items']), len(self.f.b['segments']))
        self.assertTrue(all(x['status'] == 'pending' and x['video'] == 'pending' for x in doc['items']))
        with self.assertRaises(FileExistsError):
            w.media_review_template(self.f.pp, out)

    def test_asset_add_preview_then_apply(self):
        png = self.root / 'new scene.png'
        png.write_bytes(PNG)
        preview = w.add_asset(self.f.pp, 'scene', 'place_new_room', 'D_NEW1', '新场景_测试',
                              png, 'test-v1', write_changes=False)
        self.assertEqual(preview['status'], 'ASSET_ADD_PREVIEW_NOT_WRITTEN')
        self.assertTrue(preview['code'].startswith('Scene'))
        resources = json.loads((self.f.pp.parent / 'resources.json').read_text(encoding='utf-8'))
        self.assertFalse(any(x.get('id') == 'D_NEW1' for x in resources['items']))
        applied = w.add_asset(self.f.pp, 'scene', 'place_new_room', 'D_NEW1', '新场景_测试',
                              png, 'test-v1', binds=['EP01_A:1'], reviewer='synthetic',
                              basis='synthetic fixture only, not human review', write_changes=True)
        self.assertEqual(applied['status'], 'ASSET_ADDED')
        resources = json.loads((self.f.pp.parent / 'resources.json').read_text(encoding='utf-8'))
        item = next(x for x in resources['items'] if x['id'] == 'D_NEW1')
        self.assertEqual(item['code'], applied['code'])
        self.assertEqual(resources['code_design']['status'], 'reviewed')
        batch = json.loads((self.f.pp.parent / 'batch.json').read_text(encoding='utf-8'))
        seg = next(x for x in batch['segments'] if x['id'] == 'EP01_A')
        self.assertIn('D_NEW1', seg['shots'][0]['resource_ids'])

    def test_preset_list_get_and_apply(self):
        listing = w.preset_list()
        self.assertGreaterEqual(listing['count'], 1)
        names = [x['name'] for x in listing['presets']]
        self.assertIn('seedance-9x16-es', names)
        preset = w.preset_get('seedance-9x16-es')
        self.assertEqual(preset['config']['frame'], '9:16')
        with self.assertRaises(ValueError):
            w.preset_get('no-such-preset')
        project = json.loads(self.f.pp.read_text(encoding='utf-8'))
        project['config']['frame'] = '16:9'
        self.f.pp.write_text(json.dumps(project, ensure_ascii=False), encoding='utf-8')
        preview = w.apply_preset(self.f.pp, 'seedance-9x16-es', write_changes=False)
        self.assertEqual(preview['status'], 'PRESET_PREVIEW_NOT_WRITTEN')
        self.assertEqual(json.loads(self.f.pp.read_text(encoding='utf-8'))['config']['frame'], '16:9')
        w.apply_preset(self.f.pp, 'seedance-9x16-es', write_changes=True)
        self.assertEqual(json.loads(self.f.pp.read_text(encoding='utf-8'))['config']['frame'], '9:16')

    def test_init_validates_preset_before_creating_the_project(self):
        folder = self.root / 'with-preset'
        inputs = (folder, self.f.pid, self.f.script, self.f.name_file, self.f.handoff, self.f.evidence)
        self.assertEqual(w.init_task(*inputs, language='es', preset='unknown')['status'],
                         'SPEECH_OUTPUT_CHOICE_REQUIRED')
        for name, error in [('unknown', 'unknown preset'), ('seedance-9x16-zh', 'PRESET_PRODUCTION_LANGUAGE_CONFLICT')]:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, error):
                w.init_task(*inputs, language='es', speech_output=w.DIALOGUE_ONLY, preset=name)
            self.assertFalse(folder.exists())
        # This fixture carries legacy visual codes. A bad code scheme must also leave the path reusable.
        with self.assertRaisesRegex(ValueError, 'compact image code'):
            w.init_task(*inputs, language='es', speech_output=w.DIALOGUE_ONLY, preset='seedance-9x16-es')
        self.assertFalse(folder.exists())
        result = w.init_task(*inputs, language='es', code_scheme='legacy/1', speech_output=w.DIALOGUE_ONLY, preset='seedance-9x16-es')
        project = w.load(folder / 'project.json')
        self.assertEqual(result['preset']['status'], 'PRESET_APPLIED')
        self.assertEqual(project['config']['speech_output'], w.DIALOGUE_ONLY)
        self.assertEqual(project['config']['language'], '国际化中性西班牙语')
        with self.assertRaisesRegex(ValueError, 'refusing overwrite'):
            w.init_task(*inputs, language='es', speech_output=w.GENERATED_SPEECH, preset='seedance-9x16-zh')

    def test_preset_uses_project_language_tag_and_keeps_stored_route(self):
        initial = w.load(self.f.pp)
        for language, prefix in [('es-MX', 'es'), ('zh-CN', 'zh')]:
            project = dict(initial, production_language=language)
            w.write(self.f.pp, project)
            before = self.f.pp.read_bytes()
            other = 'seedance-9x16-' + ('zh' if prefix == 'es' else 'es')
            for write in (False, True):
                with self.subTest(language=language, write=write), self.assertRaisesRegex(ValueError, 'PRESET_PRODUCTION_LANGUAGE_CONFLICT'):
                    w.apply_preset(self.f.pp, other, write_changes=write)
                self.assertEqual(self.f.pp.read_bytes(), before)
            result = w.apply_preset(self.f.pp, 'seedance-9x16-' + prefix, write_changes=True)
            self.assertEqual(result['status'], 'PRESET_APPLIED')
            applied = w.load(self.f.pp)
            self.assertEqual(applied['production_language'], language)
            self.assertEqual(applied['config'].get('speech_output'), initial['config'].get('speech_output'))

    def test_diagnose_groups_warnings(self):
        result = w.diagnose_check(self.f.pp, 'draft', top=5)
        self.assertEqual(result['status'], 'DIAGNOSED')
        self.assertGreater(result['warnings'], 0)
        self.assertTrue(result['groups'])
        self.assertTrue(all('code' in g and 'count' in g for g in result['groups']))


if __name__ == '__main__':
    unittest.main()
