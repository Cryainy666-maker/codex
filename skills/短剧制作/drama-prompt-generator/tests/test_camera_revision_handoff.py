"""Synthetic replacement handoff checks; placeholders only, never media or a real project."""
import copy
import sys
import unittest

import test_segment_replacement as existing
import production_contract as pc
import segment_patch as sp

w = existing.w


class CameraHandoff(existing.SegmentReplacement):
    def setUp(self):
        super().setUp()
        self.f.b['segments'][0]['shots'][0]['photography']['camera_distance_m'] = 3
        self.baseline = self.root / 'original-baseline.json'
        w.write(self.baseline, {'protocol': 'prompt-protection-baseline/1', 'project_id': self.f.pid,
                                'segments': copy.deepcopy(self.f.b['segments'])})
        self.f.p['sources']['protection_baseline'] = w.ref(self.baseline, self.f.pp.parent)
        self.f.b['change_control'] = {'mode': 'revision'}
        self.save()
        self.number = 0

    def save(self):
        w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        self.f.read()

    def replace(self, edit, segment='EP01_A'):
        self.number += 1
        item = sp.template(w, self.f.pp, segment)
        item.update(reason='SYNTHETIC authorized replacement', source=w.ref(self.auth, self.f.pp.parent))
        edit(item)
        path = self.root / ('patch-%s.json' % self.number)
        backup = self.root / ('backup-%s.json' % self.number)
        w.write(path, item)
        sp.apply(w, self.f.pp, segment, path, backup, True)
        self.f.read()
        return path

    def authorization(self, target, baseline):
        self.f.b['change_control']['camera_authorization'] = {
            'project_id': self.f.pid, 'baseline_sha256': baseline['sha256'], 'targets': [target],
            'reason': 'SYNTHETIC scoped camera edit', 'source': w.ref(self.auth, self.f.pp.parent)}

    def report(self):
        errors = []
        def check(ref, root, where):
            path = pc.path_of(ref, root)
            if not path.is_file() or w.digest(path) != ref['sha256']:
                errors.append(('FILE_CHANGED', where))
        result = pc.validate_contract(self.f.p, self.f.b, self.f.names, self.f.pp.parent, 'draft',
                                      check, lambda *args: errors.append(args), lambda *args: None)
        return errors, result

    @staticmethod
    def distance(item, value):
        item['replacement']['shots'][0]['photography']['camera_distance_m'] = value

    def test_handoff_physical_change_and_false_public_claims(self):
        self.replace(lambda item: self.distance(item, 4))
        self.f.b['public_claims'] = {'camera_changed_count': 0, 'all_photography_unchanged': True}
        errors, report = self.report()
        self.assertEqual(report['camera_changed_count'], 1)
        self.assertEqual({row[1] for row in errors if row[0] == 'PUBLIC_CURRENT_FACT_CLAIM_WRONG'},
                         {'camera_changed_count', 'all_photography_unchanged'})

    def test_handoff_picture_and_performance_are_not_camera_changes(self):
        def edit(item):
            shot = item['replacement']['shots'][0]
            shot['picture'] += '；补充表演。'
            shot['speech'][0]['performance'] = 'SYNTHETIC expression'
        self.replace(edit)
        _, report = self.report()
        self.assertEqual(report['camera_changed_count'], 0)

    def test_handoff_repeated_replacements_and_actual_restoration(self):
        self.replace(lambda item: self.distance(item, 4))
        self.replace(lambda item: item['replacement']['shots'][0].update(picture='SYNTHETIC revised picture'))
        self.assertEqual(self.report()[1]['camera_changed_count'], 1)
        self.replace(lambda item: self.distance(item, 3))
        self.assertEqual(self.report()[1]['camera_changed_count'], 0)

    def test_handoff_insert_has_unknown_count_and_rejects_zero_claim(self):
        self.replace(self.insert_silent)
        self.f.b['public_claims'] = {'camera_changed_count': 0, 'all_photography_unchanged': True}
        errors, report = self.report()
        self.assertIsNone(report['camera_changed_count'])
        self.assertIsNone(report['all_photography_unchanged'])
        self.assertEqual({row[1] for row in errors if row[0] == 'PUBLIC_CURRENT_FACT_CLAIM_WRONG'},
                         {'camera_changed_count', 'all_photography_unchanged'})

    def test_handoff_untouched_b_accepts_original_scoped_authorization(self):
        self.replace(lambda item: item['replacement']['shots'][0].update(picture='SYNTHETIC changed picture'))
        shot = self.f.b['segments'][1]['shots'][0]
        shot['photography']['camera_distance_m'] = 4
        self.authorization('EP01_B/shot01', self.f.p['sources']['protection_baseline'])
        errors, _ = self.report()
        self.assertNotIn('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED', {row[0] for row in errors})

    def test_handoff_changed_a_cannot_use_original_authorization_for_later_edit(self):
        self.replace(lambda item: self.distance(item, 4))
        self.f.b['segments'][0]['shots'][0]['photography']['camera_distance_m'] = 5
        self.authorization('EP01_A/shot01', self.f.p['sources']['protection_baseline'])
        errors, _ = self.report()
        self.assertIn('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED', {row[0] for row in errors})

    def test_handoff_shifted_target_cannot_use_original_authorization(self):
        self.replace(self.insert_silent)
        self.f.b['segments'][0]['shots'][1]['photography']['camera_distance_m'] = 4
        self.authorization('EP01_A/shot02', self.f.p['sources']['protection_baseline'])
        errors, _ = self.report()
        self.assertIn('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED', {row[0] for row in errors})

    def test_handoff_prior_merge_cannot_expand_original_authorization(self):
        baseline = w.load(self.baseline)
        old = baseline['segments'][0]['shots']
        silent = copy.deepcopy(old[0])
        silent.update(speech=[], action_ids=[], sfx='无')
        old.insert(1, silent)
        w.write(self.baseline, baseline)
        self.f.p['sources']['protection_baseline'] = w.ref(self.baseline, self.f.pp.parent)
        groups = [
            {'target': 'EP01_A/shot01', 'sources': ['EP01_A/shot01', 'EP01_A/shot02'], 'anchor': 'EP01_A/shot01'},
            {'target': 'EP01_A/shot02', 'sources': ['EP01_A/shot03'], 'anchor': 'EP01_A/shot03'},
        ]
        for segment in baseline['segments'][1:]:
            for i, _ in enumerate(segment['shots'], 1):
                target = '%s/shot%02d' % (segment['id'], i)
                groups.append({'target': target, 'sources': [target], 'anchor': target})
        self.f.b['change_control']['structure_authorization'] = {
            'project_id': self.f.pid, 'baseline_sha256': w.digest(self.baseline),
            'reason': 'SYNTHETIC authorized silent merge', 'source': w.ref(self.auth, self.f.pp.parent),
            'shot_groups': groups}
        self.save()
        errors, _ = self.report()
        self.assertNotIn('REVISION_STRUCTURE_INVALID', {row[0] for row in errors})
        self.replace(lambda item: item['replacement']['shots'][0].update(picture='SYNTHETIC B edit'), 'EP01_B')
        context = pc.pending_template(self.f.p, self.f.b, root=self.f.pp.parent, names=self.f.names)['camera_revision_context']
        self.assertNotIn('EP01_A/shot01', context['original_compatible_targets'])
        self.f.b['segments'][0]['shots'][0]['photography']['camera_distance_m'] = 4
        self.authorization('EP01_A/shot01', self.f.p['sources']['protection_baseline'])
        errors, _ = self.report()
        self.assertIn('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED', {row[0] for row in errors})

    def test_handoff_pending_template_exposes_effective_and_compatible_targets(self):
        patch = self.replace(lambda item: item['replacement']['shots'][0].update(picture='SYNTHETIC A edit'))
        template = pc.pending_template(self.f.p, self.f.b, root=self.f.pp.parent, names=self.f.names)
        context = template['camera_revision_context']
        self.assertEqual(context['effective_baseline']['sha256'], w.digest(patch))
        self.assertEqual(context['original_baseline']['sha256'], w.digest(self.baseline))
        self.assertIn('EP01_B/shot01', context['original_compatible_targets'])
        self.assertNotIn('EP01_A/shot01', context['original_compatible_targets'])
        self.assertEqual(set(context['targets']), {
            '%s/shot%02d' % (seg['id'], i) for seg in self.f.b['segments']
            for i, _ in enumerate(seg['shots'], 1)})
        self.assertNotIn('camera_revision_context', pc.pending_template(self.f.p, self.f.b))

    def test_handoff_pending_template_initial_baselines_are_none(self):
        project = copy.deepcopy(self.f.p)
        project['sources'].pop('protection_baseline')
        batch = copy.deepcopy(self.f.b)
        batch['change_control'] = {'mode': 'initial'}
        context = pc.pending_template(project, batch, root=self.f.pp.parent, names=self.f.names)['camera_revision_context']
        self.assertEqual(context['status'], 'pending')
        self.assertIsNone(context['effective_baseline'])
        self.assertIsNone(context['original_baseline'])

    def test_handoff_changed_a_accepts_effective_patch_authorization(self):
        patch = self.replace(lambda item: self.distance(item, 4))
        self.f.b['segments'][0]['shots'][0]['photography']['camera_distance_m'] = 5
        self.authorization('EP01_A/shot01', w.ref(patch, self.f.pp.parent))
        errors, _ = self.report()
        self.assertNotIn('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED', {row[0] for row in errors})

    def test_handoff_unready_baseline_keeps_template_pending(self):
        project = copy.deepcopy(self.f.p)
        project['sources'].pop('protection_baseline')
        context = pc.pending_template(project, self.f.b, root=self.f.pp.parent, names=self.f.names)['camera_revision_context']
        self.assertEqual(context['status'], 'pending')
        self.assertIsNone(context['effective_baseline'])
        self.assertEqual(context['original_compatible_targets'], [])
        self.assertTrue(context['issues'])
        self.assertTrue(context['targets'])

    def test_handoff_missing_camera_grant_still_exposes_resolved_basis(self):
        patch = self.replace(lambda item: self.distance(item, 4))
        self.f.b['segments'][0]['shots'][0]['photography']['camera_distance_m'] = 5
        context = pc.pending_template(self.f.p, self.f.b, root=self.f.pp.parent, names=self.f.names)['camera_revision_context']
        self.assertEqual(context['status'], 'pending')
        self.assertEqual(context['effective_baseline']['sha256'], w.digest(patch))
        self.assertTrue(context['issues'])


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(CameraHandoff(name) for name in loader.getTestCaseNames(CameraHandoff)
                              if name.startswith('test_handoff_'))


if __name__ == '__main__':
    result = unittest.TextTestRunner(verbosity=2).run(load_tests(unittest.defaultTestLoader, None, None))
    sys.exit(not result.wasSuccessful())
