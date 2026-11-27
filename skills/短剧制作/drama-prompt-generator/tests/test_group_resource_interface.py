import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import asset_rebind
import fixed_export
import image_naming
import prompt_workflow
import reference_text
import text_contract
from workflow_contract import (compact_retired_codes, image_rows, next_visual_code,
                               planning_items, visual_kinds, visibility_checks)


class GroupResourceInterfaceTests(unittest.TestCase):
    def test_group_has_independent_visual_code_and_filename(self):
        project = {'visual_code_scheme': 'compact/1'}
        resources = {'items': [], 'pending_images': [], 'code_design': {}}
        self.assertEqual(visual_kinds(project)['group'], ('G', 1))
        self.assertEqual(next_visual_code(project, resources, 'group'), 'G1')
        self.assertEqual(image_naming.planned_filename({
            'kind': 'group', 'formal_prompt_code': 'G1', 'short_name': '拳场观众群像',
            'planned_version': 'v01', 'planned_extension': '.png'
        }), 'G1_拳场观众群像_v01.png')


    def test_group_pending_row_enters_visual_inventory_without_actor_identity(self):
        row = {
            'id': 'group_crowd_01', 'entity_id': 'crowd_boxing_arena',
            'state_id': 'arena_day', 'kind': 'group', 'code': 'G1',
            'version': 'v01', 'selection': 'pending', 'file': None,
            'usage': ['EP01_A'], 'reviews': {}
        }
        items, problems = planning_items({'items': [], 'pending_images': [row], 'code_design': {}})
        self.assertEqual(problems, [])
        self.assertEqual(items['group_crowd_01']['kind'], 'group')
        self.assertEqual([item['id'] for item in image_rows({
            'items': [items['group_crowd_01']], 'pending_images': []
        })], ['group_crowd_01'])
        self.assertIn('group', asset_rebind.VISUAL)
        self.assertEqual(prompt_workflow.KINDS['group'], '群像参考')
        self.assertEqual(fixed_export._component('G1'), 'G1')

    def test_group_code_is_resolved_in_text_and_retired_with_old_bindings(self):
        self.assertEqual(reference_text.authored_resource_codes('G1'), ['G1'])
        failures = []
        reference_text.check_placeholders('@G1', lambda *args: failures.append(args))
        self.assertEqual(failures, [])
        self.assertIsNotNone(text_contract.IMAGE_WORK.search('G1待补'))
        self.assertEqual(compact_retired_codes({
            'items': [], 'pending_images': [],
            'code_design': {'retired_codes': [], 'bindings': [
                {'resource_id': 'group_crowd_01', 'code': 'G1'}
            ]}
        }), ['G1'])

    def test_current_contract_missing_scheme_uses_compact_group_code(self):
        project = {'workflow_contract_version': '1.6.7-a', 'asset_scope_contract': 'consumer/1'}
        self.assertEqual(visual_kinds(project)['group'], ('G', 1))
        self.assertEqual(next_visual_code(project, {'items': [], 'pending_images': [], 'code_design': {}}, 'group'), 'G1')

    def test_group_identity_is_rejected_from_visible_and_offscreen_sets(self):
        names = {'crowd_boxing_arena': {'name': '拳场观众群像'}}
        shot = {'visible_ids': ['crowd_boxing_arena'],
                'visibility': {'partial_ids': [], 'offscreen_ids': [], 'mouth_visible_ids': []}}
        errors = []
        visibility_checks(shot, names, 'group-visible', lambda *args: errors.append(args),
                          group_ids={'crowd_boxing_arena'})
        self.assertIn('GROUP_ID_IN_VISIBLE_IDS', {row[0] for row in errors})

        shot['visible_ids'] = []
        shot['visibility']['offscreen_ids'] = ['crowd_boxing_arena']
        errors = []
        visibility_checks(shot, names, 'group-offscreen', lambda *args: errors.append(args),
                          group_ids={'crowd_boxing_arena'})
        self.assertIn('GROUP_ID_IN_OFFSCREEN_IDS', {row[0] for row in errors})

    def test_group_resource_stays_in_resource_ids_without_identity_slot(self):
        shot = {'visible_ids': [],
                'resource_ids': ['group_crowd_01'],
                'visibility': {'partial_ids': [], 'offscreen_ids': [], 'mouth_visible_ids': []}}
        errors = []
        visibility_checks(shot, {}, 'group-resource', lambda *args: errors.append(args),
                          group_ids={'crowd_boxing_arena'})
        self.assertEqual(errors, [])
