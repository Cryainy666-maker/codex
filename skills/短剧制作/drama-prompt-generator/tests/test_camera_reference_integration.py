"""Synthetic route/signature/output controls; no media or artistic approval."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_workflow import Fixture, w
import test_columns166 as column_fixture
import column_contract as columns


class ReferenceRoutes(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='camera-reference-')
        self.f = Fixture(Path(self.temp.name) / 'fixture')

    def tearDown(self):
        self.temp.cleanup()

    def test_original_required_set_is_explicit_and_optional_routes_stay_optional(self):
        expected = {'intake', 'generation', 'emotion', 'planning', 'continuity',
                    'format', 'camera', 'transitions', 'regressions', 'checks',
                    'delivery', 'production', 'warning_cases', 'batch', 'quality', 'remake'}
        for stage in ('delivery', 'pre_generate'):
            self.assertEqual(set(w.REQUIRED[stage]), expected)
        self.f.p['config'].update(language='en', spanish_project=False)
        for rid in ('spanish', 'camera_parameters', 'repairs'):
            self.f.b['readings'].pop(rid, None)
        for stage in w.REQUIRED:
            self.assertEqual(w.reading_errors(self.f.p, self.f.b, stage), [])

    def test_spanish_condition_and_original_required_receipts_still_enforced(self):
        self.f.b['readings'].pop('spanish')
        for stage in w.REQUIRED:
            self.assertIn('spanish', {row['where'] for row in w.reading_errors(self.f.p, self.f.b, stage)})
        self.f.b['readings']['camera']['sha256'] = '0' * 64
        self.assertIn('camera', {r['where'] for r in w.reading_errors(self.f.p, self.f.b, 'draft')})

    def test_remake_remains_conditional(self):
        self.f.b['readings'].pop('remake')
        self.assertNotIn('remake', {r['where'] for r in w.reading_errors(self.f.p, self.f.b, 'delivery')})
        self.f.p['remake'] = {'mode': 'redesign'}
        self.assertIn('remake', {r['where'] for r in w.reading_errors(self.f.p, self.f.b, 'delivery')})

    def test_optional_read_uses_existing_exact_source_and_does_not_sign_review(self):
        for rid in ('camera_parameters', 'repairs'):
            source = w.PACKAGE / w.ROUTES[rid]
            excerpt = next(line for line in source.read_text(encoding='utf-8').splitlines() if len(line) > 12)
            result = w.register_read(self.f.pp, rid, excerpt, 'SYNTHETIC exact source registration, no semantic approval')
            self.assertEqual(result['rule'], rid)
            self.f.read()
            self.assertEqual(self.f.b['readings'][rid]['sha256'], w.digest(source))
            with self.assertRaises(ValueError):
                w.register_read(self.f.pp, rid, 'SYNTHETIC NONEXISTENT SOURCE QUOTE', 'no approval')

    def test_optional_references_are_searchable(self):
        for term, filename in (('虫视', 'camera-parameters.md'), ('条件式短语', 'prompt-repairs.md')):
            hits = w.rules_search(term, limit=100)['hits']
            self.assertTrue(any(row['file'] == 'references/' + filename for row in hits))

    def test_optional_byte_change_invalidates_policy_without_changing_render_contract(self):
        before = w.policy_identity(self.f.p)
        digest = w.digest
        for rid in ('camera_parameters', 'repairs'):
            target = w.PACKAGE / w.ROUTES[rid]
            with patch.object(w, 'digest', side_effect=lambda path: '0' * 64 if Path(path) == target else digest(path)):
                after = w.policy_identity(self.f.p)
            self.assertNotEqual(before, after)
            changed = {a[0] for a, b in zip(before, after) if a != b}
            self.assertEqual(changed, {w.ROUTES[rid]})

    def test_actual_renderer_retains_transition_and_original_speech(self):
        self.f.read()
        self.f.p['_path'] = str(self.f.pp)
        seg = self.f.b['segments'][0]
        shot = seg['shots'][0]
        original = copy.deepcopy(shot['speech'])
        shot['transition'] = '硬切，承接已存在的纸面证据，转到原有观察对象'
        result = w.render_segment(self.f.p, self.f.r, self.f.b, seg)
        self.assertIn(shot['transition'], result)
        self.assertEqual(shot['speech'], original)


class ParameterOutput(unittest.TestCase):
    def setUp(self):
        fixture = column_fixture.Columns166Tests()
        fixture.setUp()
        self.shot = fixture.shot

    def test_parameter_combination_and_camera_note_reach_original_lens_output(self):
        self.shot['photography'].update(lens_mm=35, aperture=5.6,
            dof='前景证据与后景人物同时可辨', camera_note='柔和高光，自然肤质')
        result = columns.lens_text(self.shot)
        for value in ('35mm', 'f/5.6', '前景证据与后景人物同时可辨', '柔和高光，自然肤质'):
            self.assertIn(value, result)

    def test_unsupported_size_and_time_are_not_silently_enabled(self):
        for size in ('全景', '远景', '大远景', 'Two-shot', 'POV'):
            self.shot['size'] = size
            self.assertTrue(columns.camera_declaration_errors(self.shot))
        self.shot['size'] = '中近景'
        self.shot['photography']['time_mode'] = 'freeze_frame'
        self.assertIn('COLUMN_MOTION_UNKNOWN', columns._motion_errors(self.shot))


if __name__ == '__main__':
    unittest.main()
