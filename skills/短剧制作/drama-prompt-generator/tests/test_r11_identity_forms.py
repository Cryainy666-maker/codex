"""Identity regressions through production rendering; no real media acceptance."""
import copy
import tempfile
import unittest
from pathlib import Path

from test_workflow import Fixture, w
import column_contract as columns
import reference_text


class RegisteredIdentityRendering(unittest.TestCase):
    def setUp(self):
        self.names = {'lucia': {'name': 'Lucía Romero Ruiz',
                               'name_zh': '露西亚·罗梅罗·鲁伊斯', 'zh': '露西亚',
                               'aliases': ['Lucía'], 'forbidden_aliases': ['露露']}}
        self.resources = {'items': [
            {'id': 'person', 'entity_id': 'lucia', 'kind': 'character', 'code': 'Image1001'}]}
        self.shot = {'visible_ids': ['lucia'], 'resource_ids': ['person'], 'size': '中近景',
                     'photography': {'camera_pos': '露西亚肩外朝桌边', 'camera_angle': '平视',
                                     'camera_height_m': 1.35, 'camera_distance_m': 1.8,
                                     'lens_mm': 65, 'aperture': 2.8, 'dof': '浅景深',
                                     'composition': ['露西亚·罗梅罗·鲁伊斯肩缘作前景']}}
        self.segment = {'id': 'EP01_A', 'shots': [self.shot]}

    def visual(self, text):
        return w.visual_text(text, self.names, self.resources, self.segment, self.shot)

    def test_registered_chinese_fields_reach_camera_and_composition(self):
        rendered = self.visual(columns.lens_text(self.shot))
        self.assertIn('Image1001肩外朝桌边', rendered)
        self.assertIn('Image1001肩缘作前景', rendered)
        self.assertNotIn('露西亚', rendered)

    def test_chinese_short_name_explicit_alias_and_longest_name(self):
        del self.names['lucia']['zh']
        self.names['lucia']['aliases'].append('露西亚')
        self.assertEqual(self.visual('露西亚·罗梅罗·鲁伊斯看向镜外；露西亚肩缘作前景。'),
                         'Image1001看向镜外；Image1001肩缘作前景。')

    def test_spanish_forms_remain_supported(self):
        self.names['lucia']['name_es'] = 'Lucía Romero'
        self.assertEqual(self.visual('Lucía Romero Ruiz；Lucía Romero；Lucía'),
                         'Image1001；Image1001；Image1001')

    def test_mayordomo_is_only_resolved_when_explicitly_registered(self):
        self.names['lucia'] = {'name': 'Mayordomo de la casa', 'zh': '宅邸管家'}
        self.assertEqual(self.visual('Mayordomo与管家'), 'Mayordomo与管家')
        self.names['lucia']['aliases'] = ['Mayordomo', '管家']
        self.assertEqual(self.visual('Mayordomo与管家'), 'Image1001与Image1001')

    def test_no_inferred_short_names_or_forbidden_alias_promotion(self):
        del self.names['lucia']['zh']
        self.assertEqual(self.visual('露西亚肩外；露露肩外'), '露西亚肩外；露露肩外')
        forms = reference_text.identity_forms(self.names['lucia'])
        self.assertNotIn('露露', forms)
        self.assertNotIn('露西亚', forms)

    def test_same_registered_name_with_two_current_codes_is_rejected(self):
        self.names['other'] = {'name': 'Other', 'zh': '露西亚'}
        self.resources['items'].append(
            {'id': 'other', 'entity_id': 'other', 'kind': 'character', 'code': 'Image1002'})
        self.shot['resource_ids'].append('other')
        self.shot['visible_ids'].append('other')
        with self.assertRaisesRegex(w.VisualReferenceError, 'VISUAL_NAME_AMBIGUOUS'):
            self.visual(columns.lens_text(self.shot))

    def test_registered_chinese_name_without_current_binding_is_rejected(self):
        self.shot['resource_ids'] = []
        self.shot['visible_ids'] = []
        with self.assertRaisesRegex(w.VisualReferenceError, 'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION'):
            self.visual('露西亚肩外朝桌边')

    def test_signature_literal_stays_exact_while_actor_is_resolved(self):
        value = '露西亚在手机上输入“Confirmo. Lucía Romero Ruiz / 露西亚·罗梅罗·鲁伊斯”。'
        self.assertEqual(self.visual(value),
                         'Image1001在手机上输入“Confirmo. Lucía Romero Ruiz / 露西亚·罗梅罗·鲁伊斯”。')

    def test_full_segment_resolves_camera_but_preserves_source_utterance(self):
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC-r11-identity-') as tmp:
            f = Fixture(Path(tmp) / 'fixture')
            f.names['ines'] = copy.deepcopy(self.names['lucia'])
            w.write(f.name_file, f.names)
            f.p['_path'] = str(f.pp)
            f.p['workflow_contract_version'] = '1.6.7-a'
            segment = f.b['segments'][1]
            shot = segment['shots'][0]
            shot['photography'].update(copy.deepcopy(self.shot['photography']))
            shot['environment'] = {'kind': 'scene', 'resource_id': 'r2'}
            speech = shot['speech'][0]
            unit = next(u for u in f.b['story_units'] if u['id'] == speech['unit_id'])
            source_text = 'Confirmo. Lucía Romero Ruiz. 露西亚·罗梅罗·鲁伊斯。'
            unit['text'] = source_text
            speech.update(start=0, end=len(source_text))
            before = copy.deepcopy(unit)
            rendered = w.render_segment(f.p, f.r, f.b, segment)
            camera = next(line for line in rendered.splitlines() if line.startswith('镜头：'))
            self.assertIn('Image1001肩外朝桌边', camera)
            self.assertIn('Image1001肩缘作前景', camera)
            dialogue = next(line for line in rendered.splitlines() if line.startswith('对白：'))
            self.assertIn('：“' + source_text + '”', dialogue)
            self.assertEqual(unit, before)


if __name__ == '__main__':
    unittest.main()
