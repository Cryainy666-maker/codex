"""Mixed-route regressions on revision 87; synthetic records are not media approval."""
import copy
import tempfile
import unittest
from pathlib import Path

from test_remake_routing import routed_fixture, refresh, w, cc
import production_contract as production


class LatestRemakeRouting(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='remake-latest-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.f = routed_fixture(self.root/'fixture')

    def test_unobserved_numeric_camera_values_cannot_be_invented(self):
        shot = self.f.b['segments'][0]['shots'][0]
        for field in cc.NUMERIC_FIELDS:
            with self.subTest(field=field):
                shot['photography'][field] = 50
                refresh(self.f)
                self.assertIn('REMAKE_SOURCE_PHOTOGRAPHY_CHANGED', self.f.errors())
                shot['photography'].pop(field)

    def test_null_unknown_numbers_and_proposal_do_not_invent_camera_values(self):
        shot = self.f.b['segments'][0]['shots'][0]
        shot['photography'].update({key: None for key in cc.NUMERIC_FIELDS})
        refresh(self.f)
        self.assertEqual(self.f.errors(), set())
        proposal = cc.propose(self.f.p, self.f.r, self.f.b)
        self.assertIsInstance(proposal, dict)
        self.assertNotIn('mm、f/', cc.lens_text(shot))

    def test_source_rejoin_does_not_force_new_motion(self):
        previous = copy.deepcopy(self.f.b['segments'][0]['shots'][-1])
        shot = copy.deepcopy(self.f.b['segments'][1]['shots'][0])
        shot['photography']['relation'] = 'cut'
        shot.update({key: previous[key] for key in ('size', 'motion', 'angle_key')})
        self.assertEqual(production.adjacent_camera_errors(previous, shot), [])
        previous['remake_binding']['execution_mode'] = 'redesign'
        self.assertEqual(set(production.adjacent_camera_errors(previous, shot)),
                         {'ADJACENT_SAME_SHOT_SIZE', 'ADJACENT_SAME_ANGLE_COMPOSITION'})

    def test_transfer_still_runs_new_visible_action_guard(self):
        shot = self.f.b['segments'][0]['shots'][0]
        shot['photography']['composition'] = ['只见Image1001双手，无头部']
        shot['picture'] = 'Image1001转头看向门。'
        # Update the independent synthetic observation to isolate the shared guard.
        obs_path = w.resolve(self.f.p['sources']['observations'], self.f.pp.parent)
        observations = w.load(obs_path)
        fact = next(row for row in observations['items'] if row['id'] == shot['source_fact_id'])
        fact['source_camera']['photography']['composition'] = shot['photography']['composition']
        w.write(obs_path, observations)
        self.f.p['sources']['observations'] = w.ref(obs_path, self.f.pp.parent)
        refresh(self.f)
        self.assertIn('GAZE_ACTION_OUTSIDE_DECLARED_FRAME', self.f.errors())

    def test_transfer_still_runs_full_action_coverage(self):
        shot = self.f.b['segments'][1]['shots'][0]
        shot['action_ids'] = []
        refresh(self.f)
        self.assertIn('ACTION_COVERAGE_MISSING', self.f.errors())

    def test_mapping_claim_never_excuses_unknown_visible_identity(self):
        shot = self.f.b['segments'][0]['shots'][0]
        shot['visible_ids'].append('unknown_person')
        refresh(self.f)
        self.assertTrue(self.f.errors())

    def test_missing_audio_is_text_design_but_generation_stays_blocked(self):
        route = self.f.r['voice_routes'][0]
        route.update(state='pending', resource_id=None)
        for row in self.f.r['items']:
            if row.get('kind') == 'audio' and row.get('file'):
                path = w.resolve(row['file'], self.f.rp.parent)
                path.unlink(missing_ok=True)
        refresh(self.f)
        self.assertEqual(self.f.errors(), set())
        self.assertIn('PERSONAL_VOICE_REQUIRED_FOR_GENERATION',
                      {row['code'] for row in w.check(self.f.pp, 'pre_generate')['errors']})


if __name__ == '__main__':
    unittest.main()
