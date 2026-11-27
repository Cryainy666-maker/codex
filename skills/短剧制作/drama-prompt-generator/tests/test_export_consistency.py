"""Adoption/identity display regressions; synthetic records, not media acceptance."""
import copy
import unittest
import test_fixed_export167 as fixtures
import fixed_export as fx


class ExportConsistency(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.FixedExport167()
        self.f.setUp()
        self.seg = self.f.batch['segments'][1]
        self.ref = {'path': self.f.image.name, 'sha256': self.f.digest(self.f.image)}
        review = {'status': 'pass', 'subject_sha256': self.ref['sha256'],
                  'reviewer': 'SYNTHETIC', 'scope': 'Record shape only', 'evidence': self.ref}
        self.f.resources['items'] = [{'id': 'r', 'kind': 'character', 'entity_id': 'person',
            'selection': 'adopted', 'reviews': {'technical': review, 'visual': review}}]

    def tearDown(self):
        self.f.tearDown()

    def record(self):
        return fx.segment_record(self.f.api, self.f.pp, self.seg)

    def adopt(self):
        self.seg['continuation'].update(use=True, status='adopted', frame=self.ref,
            video=self.ref, adoption_evidence=self.ref, **{'from': 'EP03_A'})
        self.seg['continuation']['provenance'] = {'project_id': self.f.project['project_id'],
            'role': 'generated_adopted_tail', 'source_segment': 'EP03_A'}

    def test_bytes_without_generated_tail_provenance_do_not_claim_adoption(self):
        self.adopt()
        self.seg['continuation'].pop('provenance')
        record = self.record()
        self.assertEqual(record['continuation']['status'], '待核')
        self.assertTrue(record['generation_pending'])
        self.assertIsNone(record['mapping'][-1]['file'])

    def test_source_and_project_qualifiers_are_required_but_valid_records_work(self):
        self.adopt()
        self.assertEqual(self.record()['continuation']['status'], '已采用')
        original = copy.deepcopy(self.seg['continuation'])
        mutations = [lambda c: c['provenance'].update(project_id='another-drama'),
            lambda c: c['provenance'].update(role='source_frame'),
            lambda c: c['provenance'].update(source_segment='EP12_A'),
            lambda c: c.update(**{'from': 'EP12_A'}),
            lambda c: c.update(**{'from': 'EP03_B'}),
            lambda c: c.update(**{'from': 'not-in-current-story'})]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                self.seg['continuation'] = copy.deepcopy(original)
                mutation(self.seg['continuation'])
                self.assertEqual(self.record()['continuation']['status'], '待核')

    def test_source_screenshot_cannot_be_generated_tail_even_with_provenance(self):
        self.adopt()
        ledger = self.f.root / 'observations.json'
        import json
        ledger.write_text(json.dumps({'items': [{'basis_type': 'source_frame',
            'evidence': self.ref}]}), encoding='utf-8')
        self.f.project['sources']['observations'] = {'path': ledger.name, 'sha256': self.f.digest(ledger)}
        self.assertEqual(self.record()['continuation']['status'], '待核')
        ledger.write_text(json.dumps({'items': [{'basis_type': 'adopted_design',
            'evidence': self.ref}]}), encoding='utf-8')
        self.f.project['sources']['observations']['sha256'] = self.f.digest(ledger)
        self.assertEqual(self.record()['continuation']['status'], '已采用')

    def test_pending_identity_warns_relevant_segment_despite_ready_media(self):
        self.assertFalse(self.record()['generation_pending'])
        self.f.resources['identity_conflicts'] = [{'entity_id': 'person', 'status': 'pending'}]
        self.assertTrue(self.record()['generation_pending'])
        body = fx.compile_export(self.f.api, self.f.pp)['00_提示词.html']['text']
        article = body.split('<article id="segment-EP03_B">')[1].split('</article>')[0]
        self.assertNotIn('素材待生成或待核', article)
        footer=body.split('<section id="missing-images"',1)[1]
        self.assertIn('第03集 B段：图片身份或状态对应需确认',footer)
        self.assertTrue(self.record()['generation_pending'])

    def test_identity_scoping_resolved_unrelated_and_historical_do_not_warn(self):
        self.seg['rows'].append({'code': 'OldImage', 'kind': 'character', 'resource_id': 'historical',
            'entity_id': 'historical-person', 'reference_role': 'handoff', 'file': None})
        for conflict in ({'entity_id': 'person', 'status': 'resolved'},
                         {'entity_id': 'unrelated', 'status': 'pending'},
                         {'entity_id': 'historical-person', 'status': 'pending'},
                         {'resource_id': 'unused-resource', 'status': 'pending'},
                         {'entity_id': 'person', 'status': 'pending', 'segments': ['EP03_A']}):
            with self.subTest(conflict=conflict):
                self.f.resources['identity_conflicts'] = [conflict]
                self.assertFalse(self.record()['generation_pending'])
        self.f.resources['identity_conflicts'] = [{'resource_id': 'r', 'status': 'pending'}]
        self.assertTrue(self.record()['generation_pending'])
        self.f.resources['identity_conflicts'] = [{'status': 'pending', 'segments': ['EP03_B']}]
        self.assertTrue(self.record()['generation_pending'])


if __name__ == '__main__':
    unittest.main()
