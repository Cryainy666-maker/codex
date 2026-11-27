"""Existing action-phase schema before commit; history remains composer-owned."""
import copy
import unittest

from test_first_draft import inputs, d


class PhasePreparation(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]

    def prepare(self, context='formal'):
        items, _ = d.planning_items(self.r)
        kwargs = {}
        if context in ('formal', 'project_only', 'legacy'):
            project = copy.deepcopy(self.p)
            if context == 'legacy': project['workflow_contract_version'] = '1.6.5-a'
            kwargs['project'] = project
            if context in ('formal', 'legacy'):
                kwargs.update(batch=self.b, resources=self.r)
        if context in ('formal', 'legacy'):
            kwargs.update(event={'unit_ids': ['u1'], 'shots': []})
        return d.prepare_shot(self.raw, self.scene['initial_state'], self.n, items,
            self.scene, units={u['id']: u for u in self.b['story_units']}, **kwargs)

    def test_bad_budget_duplicate_and_unknown_phase_reject_before_view(self):
        for phases, expected in [([{'action': '关门', 'seconds': 2.2}], 'ACTION_PHASE_FACT_INVALID'),
                ([{'id': 'close', 'phase': 'start'}, {'id': 'close', 'phase': 'completed'}], 'ACTION_PHASE_DUPLICATE'),
                ([{'id': 'close', 'phase': 'done'}], 'ACTION_PHASE_FACT_INVALID')]:
            with self.subTest(phases=phases):
                self.raw['action_phases'] = phases
                before = copy.deepcopy((self.raw, self.scene['initial_state']))
                with self.assertRaisesRegex(ValueError, expected): self.prepare()
                self.assertEqual((self.raw, self.scene['initial_state']), before)

    def test_three_legal_phases_empty_and_omitted_keep_prepare_compose(self):
        for phase in ('start', 'ongoing', 'completed', 'empty', 'omitted'):
            with self.subTest(phase=phase):
                self.setUp()
                if phase == 'omitted': self.raw.pop('action_phases')
                else: self.raw['action_phases'] = [] if phase == 'empty' else [{'id': 'close', 'phase': phase}]
                self.prepare()
                self.assertTrue(d.compose(self.p, self.r, self.b, self.n, self.plan)['segments'])

    def test_old_low_level_and_project_only_keep_optional_boundary(self):
        self.raw['action_phases'] = [{'action': '关门', 'seconds': 2.2}]
        for context in ('low_level', 'project_only', 'legacy'):
            with self.subTest(context=context):
                self.assertEqual(self.prepare(context)['action_phases'], self.raw['action_phases'])

    def test_static_no_phase_does_not_request_budget(self):
        for omitted in (True, False):
            self.setUp()
            self.raw['changes'] = {}
            self.raw.pop('action_seconds')
            if omitted: self.raw.pop('action_phases')
            else: self.raw['action_phases'] = []
            self.prepare()

    def test_same_shot_check_does_not_replace_cross_shot_history(self):
        second = self.scene['events'][1]['shots'][0]
        second['action_phases'] = [{'id': 'door_close', 'phase': 'start'}]
        with self.assertRaisesRegex(ValueError, 'DRAFT_COMPLETED_ACTION_RESTART'):
            d.compose(self.p, self.r, self.b, self.n, self.plan)
        second['action_phases'][0]['restart_basis'] = 'SYNTHETIC door reopened before new closing attempt'
        self.assertTrue(d.compose(self.p, self.r, self.b, self.n, self.plan)['segments'])


if __name__ == '__main__': unittest.main()
