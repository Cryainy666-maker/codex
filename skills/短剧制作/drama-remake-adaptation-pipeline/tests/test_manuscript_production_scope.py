"""Synthetic production episode filtering; no actual media or semantic approval."""
import copy
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from synthetic_preflight_fixture import video_preflight,write
spec=importlib.util.spec_from_file_location('unified_remake',Path(__file__).resolve().parents[1]/'scripts/unified_remake.py')
u=importlib.util.module_from_spec(spec);spec.loader.exec_module(u)

class ManuscriptProductionScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='SYNTHETIC-production-labels-');self.addCleanup(self.tmp.cleanup)
        fixture=video_preflight(Path(self.tmp.name)/'fixture');self.manuscript=fixture['manuscript']
        source=json.loads(self.manuscript.read_text(encoding='utf-8'));second=copy.deepcopy(source['episodes'][0]);second['episode']='2';source['episodes'].append(second);write(self.manuscript,source)
    def units(self,scope):return u.manuscript_unit_ids(self.manuscript,'fr',scope)
    def test_real_numeric_labels_filter_and_source_labels_remain_independent(self):
        expected={'EP01_S01_B001'}
        self.assertEqual(self.units({'production_episodes':['1']}),expected)
        self.assertEqual(self.units({'production_episodes':['01']}),expected)
        self.assertEqual(self.units({'episodes':['EP1']}),{'EP01_S01_B001','EP02_S01_B001'})
        self.assertEqual(self.units({'production_episodes':['1','02']}),{'EP01_S01_B001','EP02_S01_B001'})
    def test_invalid_empty_zero_and_non_ascii_labels_never_expand_scope(self):
        for labels in (['EP1'],[],['0'],[' 1'],['١'],[1],None,['']):
            with self.subTest(labels=labels),self.assertRaisesRegex(ValueError,'REMAKE_SCRIPT_SCOPE_EPISODES_INVALID'):
                self.units({'production_episodes':labels})
    def test_canonical_duplicates_and_missing_episode_are_rejected(self):
        for labels in (['01','1'],['1','001']):
            with self.subTest(labels=labels),self.assertRaisesRegex(ValueError,'REMAKE_SCRIPT_SCOPE_EPISODES_DUPLICATE'):
                self.units({'production_episodes':labels})
        with self.assertRaisesRegex(ValueError,'REMAKE_SCRIPT_SCOPE_EPISODES_MISSING'):
            self.units({'production_episodes':['3']})

if __name__=='__main__':unittest.main()
