"""Cross-contract synthetic checks; no real footage viewing or creative approval."""
import copy
import unittest

import test_remake_source_timing as source_fixture
from test_remake_routing import w, rc
from test_remake_routing import refresh
from test_first_draft import inputs, d
import quality_contract as qc


class ActionFastSourceIntegration(unittest.TestCase):
    def setUp(self):
        timing = source_fixture.SourceTiming()
        timing.setUp()
        self.addCleanup(timing.doCleanups)
        self.f = timing.f
        self.f.p['config'].update(timing_profile='fast-narration/1', visual_rhythm_profile='tension/1',
                                  shot_min=.6, shot_max=1.5)
        self.shot = self.f.b['segments'][0]['shots'][0]
        self.obs_path = w.resolve(self.f.p['sources']['observations'], self.f.pp.parent)
        self.obs = w.load(self.obs_path)
        self.fact = next(row for row in self.obs['items'] if row['id'] == self.shot['source_fact_id'])
        mapping = w.load(self.f.source_map)
        self.span = copy.deepcopy(mapping['entries'][0]['shots'][0]['source_position'])
        self.span['video'] = w.ref(w.resolve(self.span['video'], self.f.source_map.parent), self.obs_path.parent)
        self.fact['source_span'] = copy.deepcopy(self.span)
        self.evidence = self.f.root / 'synthetic-action-evidence.txt'
        self.evidence.write_text('SYNTHETIC action anchor evidence', encoding='utf-8')
        self.action = {'id': 'rise', 'stages': ['seated', 'standing'], 'anchors': [
            {'stage': 'seated', 'source_span': copy.deepcopy(self.span),
             'evidence': [w.ref(self.evidence, self.obs_path.parent)]}]}
        self.fact['action_paths'] = [self.action]
        self.shot.setdefault('state_facts', {})['action_paths'] = [{'id': 'rise', 'stages': ['seated', 'standing']}]
        self.save()

    def save(self):
        w.write(self.obs_path, self.obs)
        self.f.p['sources']['observations'] = w.ref(self.obs_path, self.f.pp.parent)
        refresh(self.f)

    def window(self):
        # Prepare the current mapped source shot with native author inputs; all context is synthetic.
        _, _, _, _, plan = inputs()
        scene = plan['scenes'][0]
        raw = copy.deepcopy(self.shot)
        raw.update(changes={}, action_phases=[], action_seconds=1.0,
                   visibility={'partial_ids': [], 'offscreen_ids': [], 'mouth_visible_ids': []})
        scene.update(source_ids=[u['id'] for u in self.f.b['story_units']], environment=raw['environment'],
                     initial_state={'ines': {'space': '房内门边', 'hands': '右手持纸'}})
        ids = list(dict.fromkeys(raw.get('action_ids', []) + [s['unit_id'] for s in raw['speech']]))
        event = {'unit_ids': ids, 'shots': []}
        args = dict(project=self.f.p, root=self.f.pp.parent, resources=self.f.r, batch=self.f.b,
                    event=event, previous_camera=None, previous_graphic_frame=None)
        return d.prepare_window([raw], scene['initial_state'], self.f.names, scene, **args), raw, scene, args

    def test_strict_source_fast_profiles_preserve_continuation_and_author_evidence(self):
        first, second = self.f.b['segments'][0]['shots']
        mapping = w.load(self.f.source_map)
        self.assertEqual(mapping['entries'][0]['execution_mode'], 'source_transfer')
        parent_stages = {w.load(w.resolve(row, self.f.source_map.parent))['stage'] for row in mapping['parent_maps']}
        self.assertEqual(parent_stages, {'analysis', 'script'})
        self.assertEqual((first['duration'], second['duration']), (2.5, 2.966666667))
        self.assertEqual((first['motion'], second['motion']), ('fixed', 'fixed'))
        self.assertEqual(first['photography']['unit_id'], second['photography']['unit_id'])
        self.assertEqual(second['photography']['relation'], 'continue')
        verified = rc.verified_source_timing(self.f.p, self.f.b, self.f.pp.parent)
        self.assertTrue({'EP01_A/shot01', 'EP01_A/shot02'} <= set(verified['targets']))
        self.assertAlmostEqual(verified['unit_caps'][first['photography']['unit_id']], 5.466666667)
        errors = w.check(self.f.pp, 'pre_generate')['errors']
        self.assertNotIn('REMAKE_SOURCE_MAP_INVALID', {row['code'] for row in errors})
        self.assertFalse([row for row in errors if row['code'].startswith('SOURCE_ACTION_')])
        relevant = {'SHOT_DURATION_INVALID', 'CONTINUOUS_CAMERA_UNIT_TOO_LONG',
                    'REMAKE_TRANSFER_TIMING_NOT_VERIFIED', 'SOURCE_ACTION_ANCHOR_SPAN_CONFLICT',
                    'SOURCE_ACTION_ROUTE_SPAN_CONFLICT'}
        self.assertFalse([row for row in errors if row['code'] in relevant
                          and row['where'] in ('EP01_A/shot01', 'EP01_A/shot02')])
        pending, raw, _, _ = self.window()
        self.assertEqual(pending['shots'][0]['duration'], first['duration'])
        self.assertEqual(pending['shots'][0]['photography'], raw['photography'])
        view = d.expand_review_view(d.review_window_page(pending, 0, 1))['views'][0]
        source = view['source_action_evidence']
        self.assertEqual(source['action_paths'], [self.action])
        self.assertEqual(source['picture'], raw['picture'])
        self.assertTrue(all(item['current'] for item in source['evidence_files']))
        self.assertFalse(source['quality_verified_by_tool'])

    def test_wrong_anchor_ownership_or_interval_blocks_pregeneration(self):
        baseline = copy.deepcopy(self.action['anchors'][0])
        for change, expected in [('stage', 'SOURCE_ACTION_ANCHOR_STAGE_INVALID'),
                                 ('range', 'SOURCE_ACTION_ANCHOR_SPAN_CONFLICT'),
                                 ('video', 'SOURCE_ACTION_ANCHOR_SPAN_CONFLICT'),
                                 ('route', 'SOURCE_ACTION_ROUTE_SPAN_CONFLICT')]:
            anchor = self.action['anchors'][0]
            anchor.clear(); anchor.update(copy.deepcopy(baseline))
            self.fact['source_span'] = copy.deepcopy(self.span)
            if change == 'stage': anchor['stage'] = 'unrelated-stage'
            elif change == 'range': anchor['source_span']['end'] += .1
            elif change == 'video': anchor['source_span']['video'] = w.ref(self.evidence, self.obs_path.parent)
            else:
                self.fact['source_span'].update(start=2.5, end=5.466666667)
                anchor['source_span'] = copy.deepcopy(self.fact['source_span'])
            self.save()
            report = w.check(self.f.pp, 'pre_generate')
            with self.subTest(change=change):
                self.assertEqual(report['status'], 'BLOCKED')
                self.assertIn(expected, {row['code'] for row in report['errors']})

    def test_changed_anchor_evidence_invalidates_window_and_quality_subject(self):
        pending, raw, scene, args = self.window()
        targets = w.continuity_targets(self.f.pp)
        old = qc.template(w, self.f.pp, targets)
        self.assertEqual(old['standard']['timing']['profile'], 'fast-narration/1')
        self.assertEqual(old['standard']['visual_rhythm']['profile'], 'tension/1')
        self.evidence.write_text('changed synthetic anchor bytes', encoding='utf-8')
        current_subject = d.window_subject([raw], scene['initial_state'], self.f.names, scene, **args)
        self.assertNotEqual(pending['subject_sha256'], current_subject)
        updated = qc.template(w, self.f.pp, w.continuity_targets(self.f.pp), old, reuse=True)
        self.assertNotEqual(old['segments'][0]['subject_sha256'], updated['segments'][0]['subject_sha256'])
        self.assertIn('segment:' + self.f.b['segments'][0]['id'], updated['refresh']['recheck'])
        self.assertIn('FILE_CHANGED', {row['code'] for row in w.check(self.f.pp, 'pre_generate')['errors']})


if __name__ == '__main__':
    unittest.main()
