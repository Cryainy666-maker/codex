"""Synthetic regression cases for replacement camera reporting and grants."""
import copy
import sys
import unittest

from test_camera_revision_handoff import CameraHandoff, pc, sp, w



class CameraEdges130(CameraHandoff):
    def targets(self, targets, baseline=None):
        self.authorization(targets[0], baseline or self.f.p['sources']['protection_baseline'])
        self.f.b['change_control']['camera_authorization']['targets'] = targets

    def context(self):
        return pc.pending_template(self.f.p, self.f.b, root=self.f.pp.parent, names=self.f.names)['camera_revision_context']

    def test_edge_split_changed_source_slot_is_unknown_and_claims_rejected(self):
        def split(item):
            shots = item['replacement']['shots']
            shots[0]['speech'][0]['end'] = 9
            shots[1]['speech'][0]['start'] = 9
        self.replace(split)
        self.f.b['public_claims'] = {'camera_changed_count': 0, 'all_photography_unchanged': True}
        errors, report = self.report()
        self.assertIsNone(report['camera_changed_count'])
        self.assertIsNone(report['all_photography_unchanged'])
        self.assertEqual({r[1] for r in errors if r[0] == 'PUBLIC_CURRENT_FACT_CLAIM_WRONG'},
                         {'camera_changed_count', 'all_photography_unchanged'})

    def test_edge_picture_performance_and_unanchored_unchanged_are_zero(self):
        before = copy.deepcopy(self.f.b)
        after = copy.deepcopy(before)
        shot = after['segments'][0]['shots'][0]
        shot['picture'] += '；额外表演'
        shot['speech'][0]['performance'] = 'SYNTHETIC performance'
        self.assertEqual(sp.camera_delta(pc, before, after)['camera_changed_count'], 0)
        for data in (before, after):
            shot = data['segments'][0]['shots'][0]
            shot['speech'] = []
            shot['action_ids'] = []
            shot.pop('source_fact_id', None)
        self.assertEqual(sp.camera_delta(pc, before, copy.deepcopy(before))['camera_changed_count'], 0)
        self.assertEqual(sp.camera_delta(pc, before, after)['camera_changed_count'], 0)

    def test_edge_original_multi_target_grant_covers_only_actual_b_change(self):
        self.replace(lambda item: item['replacement']['shots'][0].update(picture='SYNTHETIC edit'))
        self.f.b['segments'][1]['shots'][0]['photography']['camera_distance_m'] = 4
        self.targets(['EP01_A/shot01', 'EP01_B/shot01'])
        self.assertNotIn('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED', {r[0] for r in self.report()[0]})

    def test_edge_original_multi_target_grant_rejects_changed_a(self):
        self.replace(lambda item: item['replacement']['shots'][0].update(picture='SYNTHETIC edit'))
        for seg in self.f.b['segments'][:2]:
            seg['shots'][0]['photography']['camera_distance_m'] = 4
        self.targets(['EP01_A/shot01', 'EP01_B/shot01'])
        self.assertIn('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED', {r[0] for r in self.report()[0]})

    def test_edge_original_grant_rejects_missing_b_and_wrong_baseline(self):
        self.replace(lambda item: item['replacement']['shots'][0].update(picture='SYNTHETIC edit'))
        self.f.b['segments'][1]['shots'][0]['photography']['camera_distance_m'] = 4
        for targets, baseline in [(['EP01_A/shot01'], self.f.p['sources']['protection_baseline']),
                                  (['EP01_B/shot01'], {'sha256': '0' * 64})]:
            with self.subTest(targets=targets, baseline=baseline):
                self.targets(targets, baseline)
                self.assertIn('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED', {r[0] for r in self.report()[0]})

    def test_edge_current_review_metadata_preserves_b_compatibility_and_grant(self):
        shot = self.f.b['segments'][1]['shots'][0]
        shot['photography']['unparsed_body_review'] = {
            'status': 'reviewed', 'reviewer': 'SYNTHETIC reviewer',
            'reason': 'SYNTHETIC current body review', 'subject_sha256': pc.camera_review_subject(shot),
            'evidence': w.ref(self.f.evidence, self.f.pp.parent)}
        self.save()
        self.replace(lambda item: item['replacement']['shots'][0].update(picture='SYNTHETIC edit'))
        self.assertIn('EP01_B/shot01', self.context()['original_compatible_targets'])
        self.f.b['segments'][1]['shots'][0]['photography']['camera_distance_m'] = 4
        self.targets(['EP01_B/shot01'])
        self.assertNotIn('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED', {r[0] for r in self.report()[0]})

    def test_edge_real_b_camera_change_before_replacement_is_incompatible(self):
        self.f.b['segments'][1]['shots'][0]['photography']['camera_distance_m'] = 4
        self.targets(['EP01_B/shot01'])
        self.save()
        self.replace(lambda item: item['replacement']['shots'][0].update(picture='SYNTHETIC edit'))
        self.assertNotIn('EP01_B/shot01', self.context()['original_compatible_targets'])

    def test_edge_unparsed_review_validity_is_not_waived(self):
        shot = self.f.b['segments'][1]['shots'][0]
        shot['camera'] = 'SYNTHETIC opaque camera description'
        baseline = w.load(self.baseline)
        baseline['segments'][1]['shots'][0]['camera'] = shot['camera']
        w.write(self.baseline, baseline)
        self.f.p['sources']['protection_baseline'] = w.ref(self.baseline, self.f.pp.parent)
        shot['photography']['unparsed_body_review'] = {
            'status': 'reviewed', 'reviewer': 'SYNTHETIC reviewer', 'reason': 'SYNTHETIC fixed body',
            'subject_sha256': pc.camera_review_subject(shot), 'evidence': w.ref(self.f.evidence, self.f.pp.parent)}
        self.save()
        self.replace(lambda item: item['replacement']['shots'][0].update(picture='SYNTHETIC edit'))
        self.assertIn('EP01_B/shot01', self.context()['original_compatible_targets'])
        # The unparsed-text review belongs to the legacy presentation validator.
        self.f.p['workflow_contract_version'] = '1.6.5-a'
        review = self.f.b['segments'][1]['shots'][0]['photography']['unparsed_body_review']
        def errors():
            result = []
            def check(ref, root, where):
                if not pc._current_reset_source({'source': ref}, root):
                    result.append(('FILE_CHANGED', where))
            pc.validate_contract(self.f.p, self.f.b, self.f.names, self.f.pp.parent, 'delivery',
                                 check, lambda *row: result.append(row), lambda *row: None)
            return result
        self.assertNotIn(('CAMERA_BODY_NEEDS_HUMAN_REVIEW', 'EP01_B/shot01'), errors())
        review['subject_sha256'] = '0' * 64
        self.assertIn(('CAMERA_BODY_NEEDS_HUMAN_REVIEW', 'EP01_B/shot01'), errors())
        review['subject_sha256'] = pc.camera_review_subject(self.f.b['segments'][1]['shots'][0])
        review['evidence']['sha256'] = '0' * 64
        self.assertIn(('FILE_CHANGED', 'EP01_B/shot01:camera_body_review'), errors())

    def test_edge_replacement_wording_and_metadata_reported_at_both_levels(self):
        def edit(item):
            shots = item['replacement']['shots']
            shots[0]['camera'] += '；SYNTHETIC wording'
            shots[1]['photography']['reason'] = 'SYNTHETIC metadata'
        self.replace(edit)
        revision = self.report()[1]['revision']
        for key in ('camera_wording_changes', 'review_or_label_metadata_changes'):
            with self.subTest(key=key):
                self.assertEqual([r['target'] for r in revision[key]],
                                 ['EP01_A/shot01' if key == 'camera_wording_changes' else 'EP01_A/shot02'])
                self.assertEqual([r['target'] for r in revision['authorized_replacement_changes'][key]],
                                 [r['target'] for r in revision[key]])

    def test_edge_post_baseline_wording_and_metadata_remain_separate(self):
        self.replace(lambda item: item['replacement']['shots'][0].update(picture='SYNTHETIC edit'))
        shots = self.f.b['segments'][1]['shots']
        shots[0]['camera'] = 'SYNTHETIC revised opaque camera wording'
        shots[1]['photography']['reason'] = 'SYNTHETIC metadata'
        revision = self.report()[1]['revision']
        self.assertEqual([r['target'] for r in revision['post_baseline_camera_wording_changes']], ['EP01_B/shot01'])
        self.assertEqual([r['target'] for r in revision['post_baseline_review_or_label_metadata_changes']], ['EP01_B/shot02'])
        self.assertEqual([r['target'] for r in revision['camera_wording_changes']], ['EP01_B/shot01'])
        self.assertIn('EP01_B/shot02', [r['target'] for r in revision['review_or_label_metadata_changes']])
        self.assertIn('EP01_A/shot01', [r['target'] for r in revision['review_or_label_metadata_changes']])
        self.assertIn('CURRENT_CAMERA_WORDING_REVIEW_REQUIRED', {r[0] for r in self.report()[0]})

    def test_edge_wording_survives_second_replacement_then_restores(self):
        original = self.f.b['segments'][0]['shots'][0]['camera']
        self.replace(lambda item: item['replacement']['shots'][0].update(camera=original + '；SYNTHETIC wording'))
        self.replace(lambda item: item['replacement']['shots'][0].update(picture='SYNTHETIC second edit'))
        self.assertEqual([r['target'] for r in self.report()[1]['revision']['camera_wording_changes']], ['EP01_A/shot01'])
        self.replace(lambda item: item['replacement']['shots'][0].update(camera=original))
        self.assertEqual(self.report()[1]['revision']['camera_wording_changes'], [])

    def test_edge_unmapped_structure_does_not_guess_wording_by_number(self):
        def edit(item):
            self.insert_silent(item)
            item['replacement']['shots'][1]['camera'] += '；SYNTHETIC wording'
        self.replace(edit)
        revision = self.report()[1]['revision']
        self.assertTrue(revision['camera_change_segments'])
        self.assertIn('camera', revision['camera_change_segments'][0]['changed_fields'])
        self.assertEqual(revision['camera_wording_changes'], [])
        self.assertEqual(revision['authorized_replacement_changes']['camera_wording_changes'], [])


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(CameraEdges130(name) for name in loader.getTestCaseNames(CameraEdges130)
                              if name.startswith('test_edge_'))


if __name__ == '__main__':
    sys.exit(not unittest.TextTestRunner(verbosity=2).run(load_tests(unittest.defaultTestLoader, None, None)).wasSuccessful())

