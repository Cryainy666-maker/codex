"""Synthetic client evidence only; these fixtures are not human approvals."""
import copy
import os
import unittest

import test_adaptation_workflow as base
w = base.w


class ClientCollaborationTests(unittest.TestCase):
    def setUp(self):
        self.f = base.WorkflowTests()
        self.f.setUp()
        self.p, self.path = self.f.p, self.f.path
        self.p['created_with_skill_version'] = '1.1.30'
        self.p['opening_skit'] = {'required': True, 'concept': 'The sisters compete over a ring box; a joke resolves the independent event.'}
        self.p['design']['brief'] = {'paid_target': False, 'experience': 'Tangible family conflict; preserve the wedding choices.', 'delivery': 'Separate main and skit files.'}
        self.p['design']['source_basis'] = 'Film takes priority when available; this synthetic test has only declared texts.'
        self.p['design']['adaptation'] = 'Preserve pre-boundary events and details; rewrite speech and strengthen later consequences.'
        for kind in ('source_basis', 'brief', 'adaptation'):
            self.add(kind, '/design/' + kind)

    def tearDown(self):
        self.f.tearDown()

    def add(self, kind, pointer, origin='provided', state=None):
        answer = 'SYNTHETIC TEST ONLY: choose or delegate ' + kind + ' for this declared scope.'
        source = self.f.write('inputs/client-' + kind + '.txt', 'SYNTHETIC; NO REAL USER ANSWER\nQuestion about ' + kind + '?\n' + answer + '\n')
        item = {'id': 'client-' + kind, 'kind': kind, 'topic': 'Actual synthetic ' + kind,
                'origin': origin, 'state': state or ('delegated' if origin == 'delegated' else 'answered'),
                'question_text': 'Question about ' + kind + '?', 'answer_text': answer,
                'source': {'path': source.relative_to(self.f.root).as_posix(), 'sha256': w.file_hash(source), 'start_line': 2, 'end_line': 3},
                'application': 'Apply this fictional scoped decision to the actual candidate.',
                'targets': [{'pointer': pointer, 'value_sha256': w.digest(w.pointer_value(self.p, pointer))}]}
        self.p['character_interview']['decisions'].append(item)
        return item

    def errors(self, stage='design'):
        c = w.Check(self.p, self.path, stage)
        c.client_decisions()
        return {e['code'] for e in c.errors}

    def sample(self):
        path = self.f.write('outputs/client-sample.md', 'SYNTHETIC independent wedding excerpt: she refuses the sister and presents the ring.')
        output = self.f.row('SAMPLE', stage='draft', kind='support', purpose='client_sample', path='outputs/client-sample.md', sha256=w.file_hash(path), description='Representative short sample, not the full manuscript.', adaptation_ids=['A1'])
        self.p['outputs'].append(output)
        self.add('sample', '/outputs/1')
        self.add('skit_direction', '/opening_skit/concept')
        return output

    def manuscript_and_skit(self):
        self.sample()
        self.add('manuscript', '/outputs/0')
        path = self.f.write('outputs/skit.json', {'title': 'Independent ring-box joke', 'events': ['They reach for the box; it contains a note.']})
        self.p['opening_skit']['script'] = {'path': 'outputs/skit.json', 'sha256': w.file_hash(path)}
        return self.add('skit_adoption', '/opening_skit/script')

    def paywall(self):
        self.p['design']['brief']['paid_target'] = True
        self.p['character_interview']['decisions'][2]['targets'][0]['value_sha256'] = w.digest(self.p['design']['brief'])
        self.p['design']['paywall'] = {'status': 'adopted', 'last_free_episode': 4, 'first_paid_episode': 5,
                                     'reference_paywall': {'status': 'known', 'last_free_episode': 6, 'first_paid_episode': 7}}
        return self.add('paywall', '/design/paywall')

    def test_new_complete_requires_customer_choices_beyond_character(self):
        self.p['character_interview']['decisions'] = self.p['character_interview']['decisions'][:1]
        self.assertIn('CLIENT_DECISION_REQUIRED', self.errors())
        self.assertFalse(self.f.errors('analysis'))

    def test_real_sourced_design_passes_whole_design_not_only_helper(self):
        self.assertFalse(self.f.errors())

    def test_pending_choice_blocks_its_stage_not_analysis(self):
        self.p['character_interview']['decisions'][-1]['state'] = 'pending'
        self.assertIn('INTERVIEW_PENDING', self.errors())
        self.assertFalse(self.f.errors('analysis'))

    def test_recommendation_not_an_answer(self):
        self.p['character_interview']['decisions'][-1]['origin'] = 'recommended'
        self.assertIn('INTERVIEW_ORIGIN', self.errors())

    def test_preselection_without_answer_is_rejected(self):
        self.p['character_interview']['decisions'][-1]['answer_text'] = ''
        self.assertIn('INTERVIEW_ANSWER', self.errors())

    def test_answer_must_occur_in_actual_window(self):
        self.p['character_interview']['decisions'][-1]['source']['end_line'] = 2
        self.assertIn('INTERVIEW_ANSWER', self.errors())

    def test_freeform_provided_and_scoped_delegation(self):
        for origin in ('provided', 'asked', 'delegated'):
            with self.subTest(origin=origin):
                item = self.p['character_interview']['decisions'][-1]
                item.update(origin=origin, state='delegated' if origin == 'delegated' else 'answered')
                self.assertFalse(self.errors())

    def test_wrong_kind_content_cannot_claim_adoption(self):
        item = self.p['character_interview']['decisions'][-1]
        item['targets'] = [{'pointer': '/design/characters/decision', 'value_sha256': w.digest(self.p['design']['characters']['decision'])}]
        self.assertIn('CLIENT_APPLICATION', self.errors())

    def test_approval_self_reference_rejected(self):
        with self.assertRaises(ValueError):
            w.pointer_value(self.p, '/character_interview/status')

    def test_future_pending_sample_does_not_reopen_design(self):
        before = w.fingerprint(self.p, self.path, 'design')
        self.sample()
        self.p['character_interview']['decisions'][-2]['state'] = 'pending'
        self.assertFalse(self.f.errors())
        self.assertEqual(before, w.fingerprint(self.p, self.path, 'design'))
        self.assertIn('INTERVIEW_PENDING', self.errors('draft'))

    def test_sample_requires_specific_separate_file(self):
        self.add('sample', '/outputs/0')
        self.add('skit_direction', '/opening_skit/concept')
        self.assertIn('CLIENT_APPLICATION', self.errors('draft'))

    def test_sample_hardlink_to_whole_manuscript_rejected(self):
        out = self.sample()
        original = self.f.root / out['path']
        original.unlink()
        os.link(self.f.root / 'outputs/draft.md', original)
        out['sha256'] = w.file_hash(original)
        self.p['character_interview']['decisions'][-2]['targets'][0]['value_sha256'] = w.digest(out)
        self.assertIn('CLIENT_APPLICATION', self.errors('draft'))

    def test_selected_sample_valid_at_draft(self):
        self.sample()
        self.assertFalse(self.errors('draft'))

    def test_binary_control_text_cannot_be_accepted_sample(self):
        out = self.sample()
        self.f.write(out['path'], 'Binary disguised candidate\x00\x01')
        out['sha256'] = w.file_hash(self.f.root / out['path'])
        self.p['character_interview']['decisions'][-2]['targets'][0]['value_sha256'] = w.digest(out)
        self.assertIn('CLIENT_APPLICATION', self.errors('draft'))

    def test_placeholder_cannot_be_accepted_sample(self):
        out = self.sample()
        self.f.write(out['path'], 'TODO')
        out['sha256'] = w.file_hash(self.f.root / out['path'])
        self.p['character_interview']['decisions'][-2]['targets'][0]['value_sha256'] = w.digest(out)
        self.assertIn('CLIENT_APPLICATION', self.errors('draft'))

    def test_future_full_skit_adoption_does_not_reopen_draft(self):
        self.sample()
        before = w.fingerprint(self.p, self.path, 'draft')
        self.p['character_interview']['decisions'].append({'id': 'future-skit', 'kind': 'skit_adoption', 'state': 'pending'})
        self.assertFalse(self.errors('draft'))
        self.assertEqual(before, w.fingerprint(self.p, self.path, 'draft'))
        self.assertIn('INTERVIEW_PENDING', self.errors('delivery'))

    def test_concept_is_not_full_skit_adoption(self):
        self.sample()
        self.add('manuscript', '/outputs/0')
        self.add('skit_adoption', '/opening_skit/concept')
        self.assertIn('CLIENT_APPLICATION', self.errors('delivery'))

    def test_full_skit_json_and_main_adoptions_pass(self):
        self.manuscript_and_skit()
        self.assertFalse(self.errors('delivery'))

    def test_main_adoption_cannot_bind_support_sample(self):
        self.sample()
        self.add('manuscript', '/outputs/1')
        self.assertIn('CLIENT_APPLICATION', self.errors('delivery'))

    def default_main(self):
        self.sample()
        self.f.write('work/main-source.json', [{'episode': 1, 'scenes': [{'text': 'SYNTHETIC current structured manuscript.'}]}])
        self.p['delivery_contract'] = {'format': 'word_pair', 'word_pair': {'script': 'work/main-source.json'}}
        item = self.add('manuscript', '/delivery_contract/word_pair/script')
        item['targets'][0]['file_sha256'] = w.file_hash(self.f.root / 'work/main-source.json')
        self.p['opening_skit']['script'] = {'path': 'work/skit.json', 'sha256': w.file_hash(self.f.write('work/skit.json', [{'text': 'SYNTHETIC independent skit'}]))}
        self.add('skit_adoption', '/opening_skit/script')
        return item

    def test_default_word_adoption_binds_actual_structure_source(self):
        self.default_main()
        self.assertFalse(self.errors('delivery'))

    def test_old_text_output_cannot_replace_current_word_source_adoption(self):
        self.default_main()
        item = self.p['character_interview']['decisions'][-2]
        item['targets'] = [{'pointer': '/outputs/0', 'value_sha256': w.digest(self.p['outputs'][0])}]
        self.assertIn('CLIENT_APPLICATION', self.errors('delivery'))

    def test_default_main_byte_change_invalidates_adoption(self):
        self.default_main()
        before = w.fingerprint(self.p, self.path, 'delivery')
        self.f.write('work/main-source.json', [{'text': 'Different story selected after the recorded adoption.'}])
        self.assertIn('FILE_DRIFT', self.errors('delivery'))
        self.assertNotEqual(before, w.fingerprint(self.p, self.path, 'delivery'))

    def test_default_main_requires_recorded_accepted_bytes(self):
        item = self.default_main()
        item['targets'][0].pop('file_sha256')
        self.assertTrue(self.errors('delivery'))

    def test_original_character_cannot_use_new_skit_pointer(self):
        item = self.p['character_interview']['decisions'][0]
        item['targets'] = [{'pointer': '/opening_skit/concept', 'value_sha256': w.digest(self.p['opening_skit']['concept'])}]
        self.assertIn('INTERVIEW_APPLICATION', self.f.errors())

    def test_changed_sample_bytes_invalidates_draft_not_design(self):
        self.sample()
        before = {stage: w.fingerprint(self.p, self.path, stage) for stage in ('design', 'draft')}
        self.f.write('outputs/client-sample.md', 'Different response; sample must be reviewed again.')
        self.assertEqual(before['design'], w.fingerprint(self.p, self.path, 'design'))
        self.assertNotEqual(before['draft'], w.fingerprint(self.p, self.path, 'draft'))
        self.assertIn('FILE_DRIFT', self.errors('draft'))

    def test_changed_adopted_skit_bytes_invalidates_delivery(self):
        self.manuscript_and_skit()
        before = w.fingerprint(self.p, self.path, 'delivery')
        self.f.write('outputs/skit.json', {'events': ['A different independent event']})
        self.assertNotEqual(before, w.fingerprint(self.p, self.path, 'delivery'))
        self.assertIn('FILE_DRIFT', self.errors('delivery'))

    def test_paid_project_requires_boundary_opinion(self):
        self.p['design']['brief']['paid_target'] = True
        self.assertIn('CLIENT_DECISION_REQUIRED', self.errors())

    def test_original_paid_seven_does_not_lock_adapted_seven(self):
        self.paywall()
        self.assertFalse(self.errors())
        self.assertEqual(self.p['design']['paywall']['first_paid_episode'], 5)

    def test_unknown_paid_target_is_not_false(self):
        self.p['design']['brief']['paid_target'] = None
        self.assertIn('CLIENT_PAID_TARGET', self.errors())

    def test_ambiguous_boundary_remains_candidate(self):
        self.paywall()
        self.p['design']['paywall']['status'] = 'pending'
        self.assertIn('CLIENT_PAYWALL_PENDING', self.errors())

    def test_free_paid_pair_must_be_explicit(self):
        self.paywall()
        del self.p['design']['paywall']['last_free_episode']
        self.assertIn('CLIENT_BOUNDARY', self.errors())

    def test_unknown_original_does_not_fabricate_number(self):
        self.paywall()
        self.p['design']['paywall']['reference_paywall'] = {'status': 'unknown', 'note': 'User has not yet supplied the original payment boundary.'}
        self.p['character_interview']['decisions'][-1]['targets'][0]['value_sha256'] = w.digest(self.p['design']['paywall'])
        self.assertFalse(self.errors())

    def test_custom_release_numbering_requires_explanation(self):
        self.paywall()
        p = self.p['design']['paywall']
        p.update(last_free_episode=4, first_paid_episode=9, boundary_kind='custom', boundary_note='Actual combined-release numbering: next release is labeled 9.')
        self.p['character_interview']['decisions'][-1]['targets'][0]['value_sha256'] = w.digest(p)
        self.assertFalse(self.errors())

    def test_unknown_kind_is_not_silently_ignored(self):
        self.p['character_interview']['decisions'][-1]['kind'] = 'auto_approved'
        self.assertIn('CLIENT_KIND', self.errors())

    def test_malformed_kind_reports_error_not_exception(self):
        self.p['character_interview']['decisions'][-1]['kind'] = []
        self.assertIn('CLIENT_KIND', self.errors())

    def test_missing_interview_object_does_not_crash(self):
        self.p['character_interview'] = None
        self.assertIn('CLIENT_DECISION_REQUIRED', self.errors())

    def test_duplicate_ids_across_kinds_rejected(self):
        self.p['character_interview']['decisions'][-1]['id'] = 'fixture-character'
        self.assertIn('INTERVIEW_ID', self.errors())

    def test_inactive_legacy_skit_decisions_not_dependencies(self):
        self.p['created_with_skill_version'] = '1.1.29'
        self.p['opening_skit']['required'] = False
        before = w.fingerprint(self.p, self.path, 'delivery')
        self.p['character_interview']['decisions'].append({'id': 'idle', 'kind': 'skit_adoption', 'state': 'pending'})
        self.assertFalse(self.errors('delivery'))
        self.assertEqual(before, w.fingerprint(self.p, self.path, 'delivery'))

    def test_legacy_local_no_new_questions_and_no_mutation(self):
        self.p['created_with_skill_version'] = '1.1.29'
        self.p['character_interview']['decisions'] = self.p['character_interview']['decisions'][:1]
        before = copy.deepcopy(self.p)
        self.assertFalse(self.errors('delivery'))
        self.assertEqual(before, self.p)

    def test_new_partial_scope_does_not_force_complete_interview(self):
        self.p['scope'].update(full_event_inventory=False, event_ids=['E1', 'E2'])
        self.p['character_interview']['decisions'] = self.p['character_interview']['decisions'][:1]
        self.assertFalse(self.errors('delivery'))

    def test_explicit_old_project_migration_requires_actual_choices(self):
        self.p['created_with_skill_version'] = '1.1.29'
        self.p['scope']['client_collaboration_required'] = True
        self.p['character_interview']['decisions'] = self.p['character_interview']['decisions'][:1]
        self.assertIn('CLIENT_DECISION_REQUIRED', self.errors())

    def test_explicit_migration_flag_rejects_non_boolean(self):
        self.p['scope']['client_collaboration_required'] = 'true'
        self.assertIn('SCHEMA_TYPE', self.f.errors('plan'))

    def test_inactive_future_duplicate_id_waits_until_actual_stage(self):
        self.p['character_interview']['decisions'].append({'id': 'fixture-character', 'kind': 'skit_adoption', 'state': 'pending'})
        self.assertFalse(self.errors())
        self.assertIn('INTERVIEW_ID', self.errors('delivery'))

    def test_false_switch_cannot_disable_new_full_requirements(self):
        self.p['scope']['client_collaboration_required'] = False
        self.p['character_interview']['decisions'] = self.p['character_interview']['decisions'][:1]
        self.assertIn('CLIENT_DECISION_REQUIRED', self.errors())

    def test_current_version_still_requires_skit(self):
        self.p['opening_skit']['required'] = False
        self.assertIn('OPENING_SKIT_REQUIRED', self.f.errors('analysis'))

    def test_new_complete_three_word_contract_and_full_reviews_remain_usable(self):
        import test_opening_skit_workflow as skit_tests
        full = skit_tests.OpeningSkitWorkflowTests()
        full.setUp()
        old = self.f, self.p, self.path
        try:
            full.skit()
            self.f, self.p, self.path = full.f.f, full.p, full.path
            self.p['created_with_skill_version'] = '1.1.30'
            self.p['design']['brief'] = {'paid_target': False, 'experience': 'Synthetic wedding proof story'}
            self.p['design']['source_basis'] = 'Synthetic text-only scope; no actual film review claimed.'
            self.p['design']['adaptation'] = 'Preserve known pre-boundary events, strengthen later response.'
            for kind in ('source_basis', 'brief', 'adaptation'):
                self.add(kind, '/design/' + kind)
            sample = self.f.write('work/client-sample.md', 'SYNTHETIC short candidate: she holds up the ring.')
            index = len(self.p['outputs'])
            self.p['outputs'].append(self.f.row('SAMPLE', stage='draft', kind='support', purpose='client_sample', path='work/client-sample.md', sha256=w.file_hash(sample), description='Synthetic client sample', adaptation_ids=['A1']))
            self.add('sample', '/outputs/' + str(index))
            self.add('skit_direction', '/opening_skit/concept')
            item = self.add('manuscript', '/delivery_contract/word_pair/script')
            item['targets'][0]['file_sha256'] = w.file_hash(full.root / self.p['delivery_contract']['word_pair']['script'])
            self.add('skit_adoption', '/opening_skit/script')
            self.assertFalse(full.errors(), w.check(self.p, self.path, "delivery", include_reviews=False))
            self.assertEqual(len(list((full.root / 'outputs').glob('*.docx'))), 3)
            final = full.f.finalize()
            result = w.check(self.p, self.path, 'delivery')
            self.assertEqual(result['status'], 'RECORDS_CURRENT', result)
            self.assertFalse(full.f.f.review_errors(final))
            self.p['character_interview']['decisions'][-1]['state'] = 'pending'
            self.assertEqual(w.check(self.p, self.path, 'delivery')['status'], 'FAIL')
        finally:
            self.f, self.p, self.path = old
            full.tearDown()


if __name__ == '__main__':
    unittest.main()
