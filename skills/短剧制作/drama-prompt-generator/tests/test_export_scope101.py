import json
import unittest
import test_fixed_export167 as support
import fixed_export as export


class ExportScope(unittest.TestCase):
    setUp = support.FixedExport167.setUp
    tearDown = support.FixedExport167.tearDown
    digest = staticmethod(support.FixedExport167.digest)
    render = staticmethod(support.FixedExport167.render)
    write_export = support.FixedExport167.write_export

    def test_selected_episode_only_keeps_full_context(self):
        self.project['target_episodes'] = ['12']
        self.names.write_text(json.dumps({'person': {'name': 'Otra persona'}, 'other': {'name': '第三集专有'}}), encoding='utf-8')
        self.resources['voice_routes'].append(dict(id='v03', entity_id='other', state='described', description='ONLY03VOICE', design={'mode': 'description_only'}))
        for seg in self.batch['segments'][:2]: seg['shots'][0]['speech'][0]['voice_id'] = 'v03'
        self.batch['segments'][2]['continuation'].update(use=True, status='planned', **{'from': 'EP03_B'})
        seen = []
        def render(project, resources, batch, seg):
            seen.append([s['id'] for s in batch['segments']])
            return self.render(project, resources, batch, seg)
        self.api.render_segment = render
        files = export.compile_export(self.api, self.pp)
        html = files['00_提示词.html']['text']
        self.assertIn('id="episode-12"', html)
        self.assertNotIn('id="episode-03"', html)
        self.assertIn('第03集 B段', html)
        self.assertNotIn('ONLY03VOICE', html)
        self.assertNotIn('第三集专有', html)
        self.assertTrue(all(name == '00_提示词.html' or name.startswith('第12集/') for name in files))
        self.assertTrue(seen and all(ids == ['EP03_A', 'EP03_B', 'EP12_A'] for ids in seen))
        out = self.write_export(files)
        self.assertEqual(export.verify_content(self.api, self.pp, out), [])

    def test_invalid_targets_are_rejected_and_absent_preserves_all(self):
        for targets in ([], ['03', '3'], ['99'], None, '12'):
            with self.subTest(targets=targets):
                self.project['target_episodes'] = targets
                with self.assertRaisesRegex(ValueError, 'EXPORT_TARGET_EPISODES_INVALID'):
                    export.compile_export(self.api, self.pp)
        self.project.pop('target_episodes')
        html = export.compile_export(self.api, self.pp)['00_提示词.html']['text']
        self.assertIn('id="episode-03"', html)
        self.assertIn('id="episode-12"', html)
