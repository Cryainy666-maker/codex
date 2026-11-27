"""A true same-value shot hard limit must remain distinct from the fast default."""
import unittest
import test_fast_timing_policy as cases
from workflow_contract import shot_duration_allowed
import remake_contract as rc


class ExplicitOrdinaryHardLimit(unittest.TestCase):
    setUp = cases.FastTiming.setUp
    allowed = cases.FastTiming.allowed
    def test_optional_hard_only_tightens_never_grants_more_time(self):
        self.project['config']['shot_hard_max'] = 1.1
        self.assertFalse(self.allowed(1.2))
        self.project['config']['shot_hard_max'] = 8
        self.assertFalse(self.allowed(1.5001))
        for bad in (0, -1, True, float('nan'), float('inf')):
            self.project['config']['shot_hard_max'] = bad
            self.assertFalse(self.allowed(.6))


class ExplicitSourceHardLimit(unittest.TestCase):
    def test_real_verified_source_default_versus_explicit_same_value_hard(self):
        case = cases.RealSource()
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.addCleanup(case.tearDown)
        f = case.f
        f.p['config'].update(timing_profile='fast-narration/1', shot_min=.6, shot_max=1.5)
        verified = rc.verified_source_timing(f.p, f.b, f.pp.parent)['targets']
        self.assertIn('EP01_A/shot01', verified)
        shot = f.b['segments'][0]['shots'][0]
        self.assertGreater(shot['duration'], 1.5)
        self.assertTrue(shot_duration_allowed(shot, {}, .6, 1.5, project=f.p, root=f.pp.parent, source_verified=True))
        f.p['config']['shot_hard_max'] = 1.5
        self.assertFalse(shot_duration_allowed(shot, {}, .6, 1.5, project=f.p, root=f.pp.parent, source_verified=True))
        f.save()
        import prompt_workflow as w
        result = w.check(f.pp, stage='draft')
        self.assertTrue(any(e['code'] == 'SHOT_DURATION_INVALID' and e['where'] == 'EP01_A/shot01' for e in result['errors']))


if __name__ == '__main__':
    unittest.main()
