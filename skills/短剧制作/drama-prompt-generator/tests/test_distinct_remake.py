"""Camera-only redesign keeps the accepted original event, performance and source intervals."""
import copy
import unittest

import test_remake_source_timing as timing
from test_remake_routing import rc, w


class DistinctRemakeTests(unittest.TestCase):
    def setUp(self):
        fixture = timing.SourceTiming('test_double_parent_contiguous_true_source_unit_beyond_three')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.f = fixture.f
        self.f.p['distinct_shot_contract'] = 'visible-cut/1'

    def test_preflight_before_bind_lists_real_pair_without_writing(self):
        f = self.f
        project = dict(f.p)
        project.pop('remake')
        unchanged = f.source_map.read_bytes()
        report = rc.source_cut_plan(project, f.pp.parent, f.source_map, batch=f.b)
        self.assertEqual(report['status'], 'SOURCE_SPLITS_REQUIRE_DESIGN')
        pair, = report['pairs']
        self.assertEqual((pair['previous'], pair['current']), ('EP01_A/shot01', 'EP01_A/shot02'))
        self.assertEqual(len(pair['content_sha256']), 64)
        with self.assertRaisesRegex(ValueError, 'REMAKE_SOURCE_SPLIT_NEEDS_VISIBLE_CUT.*shot02'):
            rc.bind(project, f.b, f.pp.parent, f.source_map)
        self.assertEqual(unchanged, f.source_map.read_bytes())

    def test_parent_length_preflight_and_local_scope(self):
        f = self.f
        parent = w.resolve(w.load(f.source_map)['parent_maps'][0], f.source_map.parent)
        report = rc.source_cut_plan(f.p, f.pp.parent, parent)
        self.assertIn('src_00', [row['source_shot_id'] for row in report['long_sources']])
        self.assertGreater(5.466666667, report['planning_cap'])
        empty = rc.source_cut_plan(f.p, f.pp.parent, batch=f.b, segment_ids=['EP01_B'])
        self.assertEqual(empty['pairs'], [])
        with self.assertRaisesRegex(ValueError, 'UNKNOWN_SEGMENT'):
            rc.source_cut_plan(f.p, f.pp.parent, segment_ids=['EP99_Z'])

    def test_preflight_does_not_accept_a_forged_decision(self):
        f = self.f
        data = w.load(f.source_map)
        data['entries'][0]['shots'][1]['camera_redesign'] = {'use': True}
        w.write(f.source_map, data)
        with self.assertRaisesRegex(ValueError, 'VALID_FILE_REFERENCE_REQUIRED'):
            rc.source_cut_plan(f.p, f.pp.parent, f.source_map)

    def redesign(self):
        f = self.f
        pair, = rc.source_cut_plan(f.p, f.pp.parent, batch=f.b)['pairs']
        decision = f.pp.parent / 'approved-camera-only.json'
        w.write(decision, {'scope':'camera_only', 'project_id':f.pid,
                           'shots':{pair['current']:pair['content_sha256']}})
        data = w.load(f.source_map)
        target = data['entries'][0]['shots'][1]
        target['camera_redesign'] = w.ref(decision, f.pp.parent)
        first, shot = f.b['segments'][0]['shots']
        shot['photography'].update(relation='cut', unit_id='new_reverse')
        obs = w.resolve(f.p['sources']['observations'], f.pp.parent)
        facts = w.load(obs)
        old = next(row for row in facts['items'] if row['id'] == shot['source_fact_id'])
        new = dict(old, id='adopted_reverse', basis_type='adopted_design')
        facts['items'].append(new)
        w.write(obs, facts)
        f.p['sources']['observations'] = w.ref(obs, f.pp.parent)
        target['source_fact_id'] = shot['source_fact_id'] = new['id']
        w.write(f.source_map, data)
        return data

    def test_only_target_camera_changes_and_parent_and_speech_checks_still_apply(self):
        f = self.f
        data = self.redesign()
        f.p, f.b = rc.bind(f.p, f.b, f.pp.parent, f.source_map)
        self.assertEqual(rc.source_cut_plan(f.p,f.pp.parent)['pairs'], [])
        self.assertEqual([row['remake_binding']['execution_mode'] for row in f.b['segments'][0]['shots']],
                         ['source_transfer', 'redesign'])
        def errors():
            found = []
            rc.validate(f.p, f.b, f.pp.parent, lambda *unused: None,
                        lambda code, *args: found.append(code))
            return found
        self.assertEqual(errors(), [])
        for field, value in [('duration', 1.5), ('action_ids', ['invented']),
                             ('speech', []), ('sfx','a new sound')]:
            if f.b['segments'][0]['shots'][1].get(field) == value:
                continue
            with self.subTest(field=field):
                changed = copy.deepcopy(f.b)
                changed['segments'][0]['shots'][1][field] = value
                with self.assertRaises(ValueError):
                    rc.bind(f.p, changed, f.pp.parent, f.source_map)
        data['entries'][0]['shots'][1]['source_position']['end'] -= 0.5
        w.write(f.source_map, data)
        with self.assertRaisesRegex(ValueError, 'COVERAGE_MISSING'):
            rc.bind(f.p, f.b, f.pp.parent, f.source_map)

    def test_new_camera_scope_never_applies_to_unmigrated_project(self):
        f = self.f
        self.redesign()
        f.p.pop('distinct_shot_contract')
        with self.assertRaisesRegex(ValueError, 'REMAKE_CAMERA_ONLY_POLICY_REQUIRED'):
            rc.bind(f.p, f.b, f.pp.parent, f.source_map)
