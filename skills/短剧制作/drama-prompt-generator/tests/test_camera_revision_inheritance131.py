"""Regression checks for inherited camera grants and mechanical continuity repairs."""
import copy
import sys
import unittest

from test_camera_revision_handoff import CameraHandoff, pc, sp, w


class CameraInheritance(CameraHandoff):
    def unanchor_b(self):
        baseline = w.load(self.baseline)
        for batch in (baseline, self.f.b):
            shot = batch['segments'][1]['shots'][0]
            shot.pop('source_fact_id', None)
            shot['speech'] = []
            shot['action_ids'] = []
        w.write(self.baseline, baseline)
        self.f.p['sources']['protection_baseline'] = w.ref(self.baseline, self.f.pp.parent)
        self.save()

    def grant_before_replacement(self, targets=('EP01_B/shot01',), basis=None):
        self.authorization(targets[0], basis or self.f.p['sources']['protection_baseline'])
        self.f.b['change_control']['camera_authorization']['targets'] = list(targets)
        self.save()
        self.replace(lambda item: item['replacement']['shots'][0].update(picture='SYNTHETIC A edit'))

    def change_b(self):
        self.f.b['segments'][1]['shots'][0]['photography']['camera_distance_m'] = 4

    def auth_errors(self):
        return {row[0] for row in self.report()[0]}

    def test_inheritance_saved_original_grant_covers_later_b(self):
        self.grant_before_replacement()
        self.change_b()
        self.assertNotIn('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED', self.auth_errors())

    def test_inheritance_saved_grant_cannot_cover_changed_a(self):
        self.grant_before_replacement(('EP01_A/shot01', 'EP01_B/shot01'))
        self.change_b()
        self.f.b['segments'][0]['shots'][0]['photography']['camera_distance_m'] = 5
        self.assertIn('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED', self.auth_errors())

    def test_inheritance_wrong_basis_and_uncovered_target_rejected(self):
        self.grant_before_replacement()
        for case in ('basis', 'target'):
            with self.subTest(case=case):
                self.authorization('EP01_B/shot01', self.f.p['sources']['protection_baseline'])
                if case == 'basis': self.f.b['change_control']['camera_authorization']['baseline_sha256'] = '0' * 64
                else: self.f.b['change_control']['camera_authorization']['targets'] = ['EP01_A/shot01']
                self.change_b()
                self.assertIn('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED', self.auth_errors())

    def test_inheritance_unanchored_b_compatible_and_grant_works(self):
        self.unanchor_b()
        self.grant_before_replacement()
        context = pc.pending_template(self.f.p, self.f.b, root=self.f.pp.parent, names=self.f.names)['camera_revision_context']
        self.assertIn('EP01_B/shot01', context['original_compatible_targets'])
        self.change_b()
        self.assertNotIn('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED', self.auth_errors())

    def test_inheritance_unanchored_real_changes_are_not_compatible(self):
        self.unanchor_b()
        original = w.load(self.baseline)
        for field, value in (('photography', {'camera_distance_m': 99}),
                             ('source_context_ids', ['changed']), ('visible_ids', ['changed']),
                             ('resource_ids', ['changed']), ('state_facts', {'changed': True})):
            with self.subTest(field=field):
                effective = copy.deepcopy(original)
                effective['segments'][1]['shots'][0][field] = value
                compatible = sp._legacy_targets(pc, original, effective, set(), [])
                self.assertNotIn('EP01_B/shot01', compatible)

    def test_inheritance_unanchored_replaced_or_restructured_segment_blocked(self):
        self.unanchor_b()
        original = w.load(self.baseline)
        self.assertNotIn('EP01_B/shot01', sp._legacy_targets(pc, original, original, {'EP01_B'}, []))
        structure = {'shot_groups': [{'target': 'EP01_B/shot01', 'sources': ['EP01_B/shot02'], 'anchor': 'EP01_B/shot02'}]}
        self.assertNotIn('EP01_B/shot01', sp._legacy_targets(pc, original, original, sp._structure_segments(structure), []))

    def test_inheritance_insert_reports_only_replaced_segment_unknown(self):
        self.unanchor_b()
        self.replace(self.insert_silent)
        _, report = self.report()
        report = report['revision']
        for layer in (report['authorized_replacement_changes'], report):
            self.assertEqual([row['segment_id'] for row in layer['camera_change_segments']], ['EP01_A'])

    def test_inheritance_repair_requires_exact_target_and_endpoints(self):
        self.unanchor_b()
        before = copy.deepcopy(self.f.b)
        after, repairs = sp.derive(before, self.insert_silent(self.template()))
        a, b = before['segments'][1]['shots'][0], after['segments'][1]['shots'][0]
        self.assertTrue(sp._same_report_slot(pc, a, b, 'EP01_B/shot01', repairs))
        self.assertFalse(sp._same_report_slot(pc, a, b, 'EP01_B/shot02', repairs))
        for key in ('before', 'after'):
            bad = copy.deepcopy(repairs)
            bad[0][key] = 'EP01_A/shot99'
            self.assertFalse(sp._same_report_slot(pc, a, b, 'EP01_B/shot01', bad))
        self.assertFalse(sp._same_report_slot(pc, a, b))

    def test_inheritance_repair_does_not_hide_other_changes(self):
        self.unanchor_b()
        before = copy.deepcopy(self.f.b)
        after, repairs = sp.derive(before, self.insert_silent(self.template()))
        a, b = before['segments'][1]['shots'][0], copy.deepcopy(after['segments'][1]['shots'][0])
        b['state_facts'] = {'changed': True}
        self.assertFalse(sp._same_report_slot(pc, a, b, 'EP01_B/shot01', repairs))

    def test_inheritance_two_generation_insert_delete_restores_continuity(self):
        self.unanchor_b()
        self.replace(self.insert_silent)
        def delete(item):
            del item['replacement']['shots'][1]
            self.renumber(item['replacement'])
        self.replace(delete)
        errors, report = self.report()
        report = report['revision']
        self.assertNotIn('SEGMENT_REPLACEMENT_AUTHORIZATION_INVALID', {row[0] for row in errors})
        history = report['mechanical_repairs_history']
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]['after'], history[1]['before'])
        self.assertEqual(history[0]['before'], history[1]['after'])
        self.assertEqual([row['segment_id'] for row in report['camera_change_segments']], [])
        self.assertIn('EP01_B/shot01', report['original_compatible_targets'])

    def test_inheritance_broken_repair_chain_is_not_ignored(self):
        self.unanchor_b()
        before = copy.deepcopy(self.f.b)
        after, repairs = sp.derive(before, self.insert_silent(self.template()))
        a, b = before['segments'][1]['shots'][0], after['segments'][1]['shots'][0]
        broken = [dict(repairs[0], after='EP01_A/shot99'), dict(repairs[0], before='EP01_A/shot98')]
        self.assertFalse(sp._same_report_slot(pc, a, b, 'EP01_B/shot01', broken))

    def test_inheritance_two_insertions_use_complete_history(self):
        self.unanchor_b()
        self.replace(self.insert_silent)
        self.replace(self.insert_silent)
        report = self.report()[1]['revision']
        self.assertEqual(len(report['mechanical_repairs_history']), 2)
        self.assertEqual([row['segment_id'] for row in report['camera_change_segments']], ['EP01_A'])
        self.assertEqual([row['segment_id'] for row in report['authorized_replacement_changes']['camera_change_segments']], ['EP01_A'])
        self.assertIn('EP01_B/shot01', report['original_compatible_targets'])

    def test_inheritance_report_normalization_keeps_inputs_unchanged(self):
        self.unanchor_b()
        before = copy.deepcopy(self.f.b)
        after, repairs = sp.derive(before, self.insert_silent(self.template()))
        originals = copy.deepcopy((before, after, repairs))
        sp.camera_delta(pc, before, after, repairs=repairs)
        self.assertEqual((before, after, repairs), originals)


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(CameraInheritance(name) for name in loader.getTestCaseNames(CameraInheritance)
                              if name.startswith('test_inheritance_'))


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(load_tests(unittest.defaultTestLoader, None, None))
    sys.exit(not result.wasSuccessful())

