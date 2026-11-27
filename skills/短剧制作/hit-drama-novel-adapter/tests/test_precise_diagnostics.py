"""Persist observed failure modes with exact diagnostics and normal neighbors."""
import copy
import json
import unittest

import test_client_collaboration as fixtures

w = fixtures.w


class PreciseDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.ClientCollaborationTests()
        self.f.setUp()
        self.p, self.path = self.f.p, self.f.path
        self.p['created_with_skill_version'] = '1.1.31'

    def tearDown(self):
        self.f.tearDown()

    def diagnostics(self, stage='design', client_only=False):
        if client_only:
            check = w.Check(self.p, self.path, stage)
            check.client_decisions()
            errors = check.errors
        else:
            errors = w.check(self.p, self.path, stage, include_reviews=False)['errors']
        return [(e['code'], e['location']) for e in errors]

    def json_sample(self, value):
        if not any(d.get('kind') == 'sample' for d in self.p['character_interview']['decisions']):
            self.f.sample()
        output = self.p['outputs'][1]
        output['path'] = 'outputs/client-sample.json'
        path = self.f.f.root / output['path']
        path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
        output['sha256'] = w.file_hash(path)
        item = next(d for d in self.p['character_interview']['decisions'] if d.get('kind') == 'sample')
        item['targets'][0]['value_sha256'] = w.digest(output)

    def test_pending_adaptation_points_to_actual_array_index(self):
        self.assertEqual(self.diagnostics(), [])
        self.p['character_interview']['decisions'][3]['state'] = 'pending'
        self.assertEqual(self.diagnostics(), [('INTERVIEW_PENDING', 'character_interview.decisions[3]')])

    def test_pending_sample_points_to_actual_index_after_kind_filter(self):
        self.f.sample()
        self.assertEqual(self.diagnostics('draft', client_only=True), [])
        self.p['character_interview']['decisions'][4]['state'] = 'pending'
        self.assertEqual(self.diagnostics('draft', client_only=True), [('INTERVIEW_PENDING', 'character_interview.decisions[4]')])
        self.assertEqual(self.diagnostics(), [])

    def test_interleaved_character_uses_actual_index(self):
        decisions = self.p['character_interview']['decisions']
        character = decisions.pop(0)
        decisions.append(character)
        self.assertEqual(self.diagnostics(), [])
        character['state'] = 'pending'
        self.assertEqual(self.diagnostics(), [('INTERVIEW_PENDING', 'character_interview.decisions[3]')])

    def test_source_window_error_identifies_real_customer_record(self):
        self.assertEqual(self.diagnostics(), [])
        self.p['character_interview']['decisions'][2]['source']['end_line'] = 2
        self.assertEqual(self.diagnostics(), [('INTERVIEW_ANSWER', 'character_interview.decisions[2]')])

    def test_application_drift_has_no_unrelated_extra_errors(self):
        self.assertEqual(self.diagnostics(), [])
        self.p['design']['adaptation'] = 'Different fictional chosen direction.'
        self.assertEqual(self.diagnostics(), [('INTERVIEW_APPLICATION_DRIFT', 'character_interview.decisions[3]')])

    def test_json_scalar_metadata_placeholder_and_control_candidates_rejected(self):
        cases = [123, True, 'Readable scalar but not a story structure', {'version': 1},
                 {'title': 'Metadata only'}, {'text': 'TODO'}, {'events': ['待填']},
                 {'text': 'Broken\x00text'}, {'scenes': [{'id': 'Scene1'}]}]
        for value in cases:
            with self.subTest(value=value):
                self.json_sample(value)
                self.assertEqual(self.diagnostics('draft', client_only=True), [('CLIENT_APPLICATION', 'client-sample')])

    def test_json_readable_story_neighbors_remain_valid(self):
        cases = [[{'text': 'She refuses to surrender the inherited ring.'}],
                 {'events': ['She opens the box and the sister reaches for it.']},
                 {'text': '她守住门口，拒绝让人拿走戒指。'},
                 [{'episode': 1, 'scenes': [{'beats': [{'kind': 'action', 'es': 'Ella cierra la caja.'}]}]}]]
        for value in cases:
            with self.subTest(value=value):
                self.json_sample(value)
                self.assertEqual(self.diagnostics('draft', client_only=True), [])

    def test_current_and_previous_created_versions_keep_client_requirement(self):
        self.assertEqual(w.template('new', 'New')['created_with_skill_version'], '1.1.39')
        for version in ('1.1.30', '1.1.31', '1.1.32', '1.1.33', '1.1.34', '1.1.35', '1.1.36', '1.1.37', '1.1.38', '1.1.39'):
            with self.subTest(version=version):
                self.p['created_with_skill_version'] = version
                self.assertTrue(w.client_required(self.p))
        self.p['created_with_skill_version'] = '1.1.29'
        self.assertFalse(w.client_required(self.p))

    def test_future_invalid_candidate_does_not_pollute_design(self):
        before = w.fingerprint(self.p, self.path, 'design')
        self.json_sample({'version': 1})
        self.assertEqual(self.diagnostics(), [])
        self.assertEqual(before, w.fingerprint(self.p, self.path, 'design'))
        self.assertEqual(self.diagnostics('draft', client_only=True), [('CLIENT_APPLICATION', 'client-sample')])

    def test_bad_sample_cannot_reach_whole_three_word_delivery(self):
        import test_opening_skit_workflow as skit_fixtures
        full = skit_fixtures.OpeningSkitWorkflowTests()
        full.setUp()
        current = self.f, self.p, self.path
        try:
            full.skit()
            # Reuse the real current fixture builder, not a mocked validator.
            self.f = fixtures.ClientCollaborationTests()
            self.f.f, self.f.p, self.f.path = full.f.f, full.p, full.path
            self.p, self.path = full.p, full.path
            self.f.p['created_with_skill_version'] = '1.1.31'
            self.p['design'].update(copy.deepcopy({k: current[1]['design'][k] for k in ('source_basis', 'brief', 'adaptation')}))
            for kind in ('source_basis', 'brief', 'adaptation'):
                self.f.add(kind, '/design/' + kind)
            index = len(self.p['outputs'])
            path = full.root / 'work/sample.json'
            path.write_text(json.dumps([{'text': 'SYNTHETIC readable sample.'}]), encoding='utf-8')
            output = full.f.f.row('SAMPLE', stage='draft', kind='support', purpose='client_sample', path='work/sample.json', sha256=w.file_hash(path), description='Synthetic standalone sample', adaptation_ids=['A1'])
            self.p['outputs'].append(output)
            sample = self.f.add('sample', '/outputs/' + str(index))
            self.f.add('skit_direction', '/opening_skit/concept')
            adoption = self.f.add('manuscript', '/delivery_contract/word_pair/script')
            adoption['targets'][0]['file_sha256'] = w.file_hash(full.root / self.p['delivery_contract']['word_pair']['script'])
            self.f.add('skit_adoption', '/opening_skit/script')
            self.assertEqual(self.diagnostics('delivery'), [])
            path.write_text('123', encoding='utf-8')
            output['sha256'] = w.file_hash(path)
            sample['targets'][0]['value_sha256'] = w.digest(output)
            self.assertEqual(self.diagnostics('delivery'), [('CLIENT_APPLICATION', 'client-sample')])
        finally:
            self.f, self.p, self.path = current
            full.tearDown()


if __name__ == '__main__':
    unittest.main()
