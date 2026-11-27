import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import flow_core
import novel_direct


class GroupAssetInterfaceTests(unittest.TestCase):
    def test_group_is_a_real_asset_kind_with_single_image_layout(self):
        self.assertIn('group', flow_core.KINDS)
        self.assertEqual(novel_direct.planned_filename({
            'kind': 'group', 'formal_prompt_code': 'G1', 'short_name': '拳场观众群像',
            'planned_version': 'v01', 'planned_extension': '.png'
        }), 'G1_拳场观众群像_v01.png')

