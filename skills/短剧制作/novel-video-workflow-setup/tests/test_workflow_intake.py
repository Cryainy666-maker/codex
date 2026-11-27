from pathlib import Path
import copy
import importlib.util
import json
import tempfile
import unittest

MODULE = Path(__file__).resolve().parents[1] / 'scripts/workflow_intake.py'
spec = importlib.util.spec_from_file_location('intake_test_subject', MODULE)
intake = importlib.util.module_from_spec(spec)
spec.loader.exec_module(intake)


class IntakeChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'novel.txt'
        self.source.write_text('SYNTHETIC FIXTURE ONLY\n第2集最后免费，第3集首付。', encoding='utf-8')
        evidence = self.root / 'fixture-evidence.txt'
        evidence.write_text('Synthetic test evidence; no real user acceptance or media review.', encoding='utf-8')
        self.ev = self.ref(evidence)
        scope = {'description': 'synthetic complete source', 'episodes': ['01', '02', '03']}
        self.record = {
            'protocol': intake.PROTOCOL, 'project_id': 'fixture', 'source_kind': 'novel',
            'sources': [dict(self.ref(self.source), role='primary')], 'scope': scope,
            'goals': ['prompts'],
            'localization': {'mode': 'preserve', 'production_language': 'fr',
                             'target_readers': ['france'], 'setting': {'country': 'source-preserved', 'period': 'source-preserved'},
                             'accent': 'project-selected French', 'decision': self.ev},
            'paywall': {'status': 'confirmed', 'basis': 'source',
                        'scan': {'coverage': 'complete', 'finding': 'found', 'sources': [self.ref(self.source)],
                                 'scope': copy.deepcopy(scope), 'evidence': self.ev, 'locations': ['novel.txt:2']},
                        'last_free_episode': '02', 'first_paid_episode': '03'},
            'authorization': {'actions': sorted(intake.GOALS['final'] | {'script', 'finalize'}), 'evidence': self.ev},
        }

    def ref(self, path):
        return {'path': str(path), 'sha256': intake.sha(path)}

    def call(self, action='prompt'):
        return intake.require_action(self.record, self.root, action, self.source)

    def test_confirmed_source_and_third_language(self):
        self.assertEqual(self.call()['localization']['production_language'], 'fr')
        self.assertFalse(any(q['id'].startswith('paywall') for q in intake.questions(self.record)))

    def test_asset_sources_list_reports_missing_intake(self):
        with self.assertRaisesRegex(ValueError, 'INTAKE_RECORD_REQUIRED'):
            intake.load_intake({'project_id': 'fixture', 'sources': []}, self.root)

    def test_incomplete_null_answers_return_blockers_and_questions(self):
        self.record.update(goals=None, localization=None, paywall=None)
        result = intake.check_intake(self.record, self.root)
        self.assertEqual(result['status'], 'BLOCKED')
        self.assertIn('INTAKE_GOALS_REQUIRED', result['blockers'])
        self.assertEqual([q['id'] for q in result['questions']], ['goals', 'localization'])

    def test_null_authorization_actions_fail_with_domain_error(self):
        self.record['authorization']['actions'] = None
        with self.assertRaisesRegex(ValueError, 'AUTHORIZATION_ACTION_REQUIRED'):
            self.call()

    def test_missing_boundary_blocks_creation_after_complete_scan(self):
        self.record['paywall']['status'] = 'pending'
        self.record['paywall']['scan']['finding'] = 'not_found'
        with self.assertRaisesRegex(ValueError, 'PAYWALL_NOT_CONFIRMED'):
            self.call()
        self.assertEqual(intake.questions(self.record)[0]['id'], 'paywall')

    def test_partial_scan_is_not_reported_as_not_found(self):
        self.record['paywall']['status'] = 'pending'
        self.record['paywall']['scan'].update(coverage='partial', finding='not_found')
        self.assertEqual(intake.questions(self.record)[0]['id'], 'source_scan')
        with self.assertRaisesRegex(ValueError, 'PAYWALL_NOT_CONFIRMED'):
            self.call()

    def test_ambiguous_marker_only_asks_meaning(self):
        self.record['paywall']['status'] = 'pending'
        self.record['paywall']['scan']['finding'] = 'ambiguous'
        self.assertEqual(intake.questions(self.record)[0]['id'], 'paywall_meaning')

    def test_source_claim_needs_actual_found_location(self):
        self.record['paywall']['scan']['finding'] = 'not_found'
        with self.assertRaisesRegex(ValueError, 'PAYWALL_SOURCE_LOCATION_REQUIRED'):
            self.call()

    def test_no_boundary_requires_explicit_decision(self):
        self.record['paywall'] = {'status': 'not_applicable', 'basis': 'user', 'decision': self.ev}
        self.call()
        del self.record['paywall']['decision']
        with self.assertRaises(ValueError):
            self.call()

    def test_user_answer_follows_full_scan(self):
        self.record['paywall'].update(basis='user', decision=self.ev)
        self.record['paywall']['scan']['finding'] = 'not_found'
        self.call()
        self.record['paywall']['scan']['coverage'] = 'partial'
        with self.assertRaisesRegex(ValueError, 'PAYWALL_SOURCE_NOT_FULLY_CHECKED'):
            self.call()

    def test_changed_source_blocks_old_record(self):
        self.source.write_text('Changed synthetic source', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'INTAKE_FILE_CHANGED'):
            self.call()

    def test_scope_change_requires_boundary_recheck(self):
        self.record['scope']['description'] = 'new production split'
        with self.assertRaisesRegex(ValueError, 'PAYWALL_SCOPE_SCAN_STALE'):
            self.call()

    def test_resplit_requires_event_mapping(self):
        self.record['paywall']['source_boundary'] = {'last_free_episode': '08'}
        with self.assertRaisesRegex(ValueError, 'PAYWALL_PRODUCTION_MAPPING_REQUIRED'):
            self.call()
        self.record['paywall']['mapping'] = [{'source_position': 'source EP08 ending', 'production_episode': '02',
                                              'event': 'the documented choice', 'evidence': self.ev}]
        self.record['scope']['production_episodes'] = ['01', '02', '03']
        self.record['paywall']['scan']['scope'] = copy.deepcopy(self.record['scope'])
        self.call()

    def test_source_numbers_do_not_become_production_numbers(self):
        self.record['source_kind'] = 'video'
        self.record['scope']['episodes'] = ['source-01']
        self.record['paywall']['scan']['scope'] = copy.deepcopy(self.record['scope'])
        self.assertIsNone(intake.production_episodes(self.record))
        self.call('analyze')
        with self.assertRaisesRegex(ValueError, 'INTAKE_PRODUCTION_EPISODES_REQUIRED'):
            self.call()
        self.record['scope']['production_episodes'] = ['01', '02', '03']
        self.record['paywall']['scan']['scope'] = copy.deepcopy(self.record['scope'])
        self.assertEqual(intake.production_episodes(self.call()), ['01', '02', '03'])

    def test_explicit_source_and_production_ranges(self):
        self.record['scope'].update(source_episodes=['source-01'], production_episodes=['01', '02', '03'])
        self.record['paywall']['scan']['scope'] = copy.deepcopy(self.record['scope'])
        self.assertEqual(intake.production_episodes(self.call()), ['01', '02', '03'])
        del self.record['scope']['production_episodes']
        self.record['paywall']['scan']['scope'] = copy.deepcopy(self.record['scope'])
        with self.assertRaisesRegex(ValueError, 'INTAKE_PRODUCTION_EPISODES_REQUIRED'):
            self.call()

    def test_numeric_output_episode_aliases_compare_without_mutating_sources(self):
        self.record['scope'].update(source_episodes=['1', '01'], production_episodes=['1', '03'])
        self.record['paywall']['scan']['scope'] = copy.deepcopy(self.record['scope'])
        self.call()
        self.assertEqual(intake.episode_scope(['1', '03']), {'01', '03'})
        self.assertEqual(self.record['scope']['source_episodes'], ['1', '01'])
        self.assertEqual(self.record['scope']['production_episodes'], ['1', '03'])

    def test_output_episode_alias_duplicates_are_rejected(self):
        self.record['scope']['production_episodes'] = ['1', '01']
        with self.assertRaisesRegex(ValueError, 'INTAKE_PRODUCTION_EPISODES_DUPLICATE'):
            intake.validate_intake(self.record, self.root)

    def test_source_labels_and_non_numeric_output_labels_remain_exact(self):
        self.assertEqual(intake.episode_scope(['source-01', 'EP1', '2', '03']), {'source-01', 'EP1', '02', '03'})

    def test_explicit_episode_lists_cannot_be_empty_duplicate_or_nontext(self):
        for key in ('episodes', 'source_episodes', 'production_episodes'):
            for bad in ([], ['01', '01'], [''], [1], None):
                with self.subTest(key=key, value=bad):
                    record = copy.deepcopy(self.record)
                    record['scope'][key] = bad
                    with self.assertRaisesRegex(ValueError, 'INTAKE_EPISODE_SCOPE_INVALID'):
                        intake.validate_intake(record, self.root)

    def test_nonconsecutive_episode_numbers_are_supported(self):
        self.record['paywall'].update(last_free_episode='A', first_paid_episode='C')
        self.call()

    def test_prompt_goal_does_not_allow_images_or_voice_samples(self):
        for action in ('image', 'voice'):
            with self.assertRaisesRegex(ValueError, 'GOAL_ACTION_NOT_ALLOWED'):
                self.call(action)

    def test_assets_do_not_allow_fine_prompts(self):
        self.record['goals'] = ['assets']
        self.call('asset_plan')
        with self.assertRaisesRegex(ValueError, 'GOAL_ACTION_NOT_ALLOWED'):
            self.call('prompt')

    def test_explicit_adaptation_allows_only_authorized_script_prerequisite(self):
        self.record['localization']['mode'] = 'adapt'
        self.call('script')
        self.assertEqual(self.record['goals'], ['prompts'])
        self.record['authorization']['actions'].remove('script')
        with self.assertRaisesRegex(ValueError, 'AUTHORIZATION_ACTION_REQUIRED'):
            self.call('script')

    def test_video_preservation_allows_authorized_script_parent_preparation(self):
        self.record['source_kind'] = 'video'
        self.call('script')
        self.assertEqual(self.record['goals'], ['prompts'])
        self.record['authorization']['actions'].remove('script')
        with self.assertRaisesRegex(ValueError, 'AUTHORIZATION_ACTION_REQUIRED'):
            self.call('script')
        self.record['source_kind'] = 'script'
        self.assertNotIn('script', intake.allowed_actions(self.record))

    def test_binding_stops_before_regular_video_generation(self):
        self.record['goals'] = ['binding']
        self.call('binding')
        with self.assertRaisesRegex(ValueError, 'GOAL_ACTION_NOT_ALLOWED'):
            self.call('video')

    def test_raw_video_does_not_implicitly_authorize_hd(self):
        self.record['goals'] = ['video']
        with self.assertRaisesRegex(ValueError, 'GOAL_ACTION_NOT_ALLOWED'):
            self.call('hd')

    def test_existing_footage_final_has_no_creative_dependency(self):
        self.record.update(source_kind='existing', goals=['final'], paywall={'status': 'pending'})
        self.call('post')
        with self.assertRaisesRegex(ValueError, 'GOAL_ACTION_NOT_ALLOWED'):
            self.call('image')

    def test_pure_localization_has_no_paywall_dependency(self):
        self.record.update(goals=['localization'], paywall={'status': 'pending'}, source_kind='script')
        self.call('localize')

    def test_explicit_language_and_decision_are_required(self):
        del self.record['localization']['production_language']
        with self.assertRaisesRegex(ValueError, 'INTAKE_PRODUCTION_LANGUAGE_REQUIRED'):
            self.call()

    def test_no_localization_does_not_remove_creative_context(self):
        self.record['localization']['mode'] = 'not_applicable'
        self.record['localization'].pop('target_readers')
        with self.assertRaisesRegex(ValueError, 'INTAKE_TARGET_READERS_REQUIRED'):
            self.call()
        self.assertEqual(intake.questions(self.record)[0]['id'], 'localization')

    def test_scope_identity_and_user_action_authorization(self):
        reference = self.root / 'intake.json'
        reference.write_text(json.dumps(self.record, ensure_ascii=False), encoding='utf-8')
        project = {'project_id': 'other', 'workflow_intake': self.ref(reference)}
        with self.assertRaisesRegex(ValueError, 'INTAKE_PROJECT_ID_MISMATCH'):
            intake.require_action(project, self.root, 'prompt')
        self.record['authorization']['actions'].remove('prompt')
        with self.assertRaisesRegex(ValueError, 'AUTHORIZATION_ACTION_REQUIRED'):
            self.call()

    def test_reference_text_must_be_checked_before_not_found(self):
        script = self.root / 'provided-script.txt'
        script.write_text('Synthetic reference script with a boundary marker.', encoding='utf-8')
        self.record['sources'].append(dict(self.ref(script), role='reference'))
        with self.assertRaisesRegex(ValueError, 'PAYWALL_SOURCE_SCAN_STALE'):
            self.call()
        self.record['paywall']['scan']['sources'].append(self.ref(script))
        self.call()

    def test_visual_only_reference_exclusion_is_explicit(self):
        image = self.root / 'visual-only.txt'
        image.write_text('Synthetic visual observation only, not narrative source.', encoding='utf-8')
        self.record['sources'].append(dict(self.ref(image), role='reference', paywall_relevant=False,
                                            purpose='visual style reference only'))
        self.call()
        self.record['sources'][-1].pop('purpose')
        with self.assertRaisesRegex(ValueError, 'PAYWALL_SOURCE_EXCLUSION_REASON_REQUIRED'):
            self.call()

    def test_derived_draft_does_not_require_fabricating_prior_reading(self):
        script = self.root / 'derived.txt'
        script.write_text('Synthetic current derived script.', encoding='utf-8')
        self.record['sources'].append(dict(self.ref(script), role='derived'))
        self.call()

    def test_relative_record_paths_resolve_at_record_not_caller(self):
        self.record['sources'][0]['path'] = self.source.name
        ref = self.root / 'intake.json'
        ref.write_text(json.dumps(self.record, ensure_ascii=False), encoding='utf-8')
        project = {'project_id': 'fixture', 'workflow_intake': self.ref(ref)}
        other = self.root / 'another-project-directory'
        other.mkdir()
        intake.require_action(project, other, 'prompt', self.source)


    def test_numeric_paywall_requires_next_production_episode(self):
        for last, first, error in [('8', '08', 'PAYWALL_BOUNDARIES_CONFLICT'),
                                   ('08', '07', 'PAYWALL_SPECIAL_DISTRIBUTION_REQUIRED'),
                                   ('08', '10', 'PAYWALL_SPECIAL_DISTRIBUTION_REQUIRED')]:
            with self.subTest(last=last, first=first):
                self.record['paywall'].update(last_free_episode=last, first_paid_episode=first)
                with self.assertRaisesRegex(ValueError, error): self.call()
        self.record['paywall'].update(last_free_episode='08', first_paid_episode='09')
        self.call()

    def test_special_distribution_requires_specific_explanation_and_valid_evidence(self):
        wall = self.record['paywall']
        wall.update(last_free_episode='08', first_paid_episode='10')
        for value in ({}, {'kind':'special'}, {'kind':'special', 'description':'  ', 'evidence':self.ev},
                      {'kind':'ordinary', 'description':'release order', 'evidence':self.ev}):
            wall['distribution'] = value
            with self.assertRaisesRegex(ValueError, 'PAYWALL_SPECIAL_DISTRIBUTION_REQUIRED'): self.call()
        wall['distribution'] = {'kind':'special', 'description':'Episode 09 is a free bonus outside the paid sequence', 'evidence':self.ev}
        self.call()
        wall['distribution']['evidence'] = {'path': self.ev['path'], 'sha256':'0'*64}
        with self.assertRaisesRegex(ValueError, 'INTAKE_FILE_CHANGED'): self.call()
        wall.update(last_free_episode='8', first_paid_episode='08')
        with self.assertRaisesRegex(ValueError, 'PAYWALL_BOUNDARIES_CONFLICT'): self.call()

    def test_production_boundary_and_source_resplit_are_separate(self):
        self.record['scope'].update(source_episodes=['08', '10'], production_episodes=['01', '02', '03'])
        wall=self.record['paywall']
        wall.update(last_free_episode='02', first_paid_episode='03',
                    source_boundary={'last_free_episode':'08', 'first_paid_episode':'10'},
                    mapping_required=True,
                    mapping=[{'source_position':'source episode 08 ending', 'production_episode':'02',
                              'event':'synthetic mapped event', 'evidence':self.ev}])
        wall['scan']['scope']=copy.deepcopy(self.record['scope'])
        self.call()
        wall['first_paid_episode']='04'
        with self.assertRaisesRegex(ValueError, 'PAYWALL_SPECIAL_DISTRIBUTION_REQUIRED'): self.call()

    def test_bad_historical_boundary_remains_readable_and_analyzable(self):
        self.record['paywall'].update(last_free_episode='08', first_paid_episode='10')
        intake.validate_intake(self.record, self.root)
        self.call('analyze')
        self.call('localize')
        with self.assertRaisesRegex(ValueError, 'PAYWALL_SPECIAL_DISTRIBUTION_REQUIRED'): self.call()


    def test_source_boundary_numeric_alias_does_not_fabricate_resplit(self):
        wall=self.record['paywall']
        wall.update(last_free_episode='08', first_paid_episode='09',
                    source_boundary={'last_free_episode':'8', 'first_paid_episode':'9'})
        self.call()
        self.assertEqual(intake.production_episodes(self.record), self.record['scope']['episodes'])
        self.assertEqual(wall['source_boundary'], {'last_free_episode':'8', 'first_paid_episode':'9'})

    def test_resplit_mapping_matches_numeric_production_alias(self):
        wall=self.record['paywall']
        wall.update(last_free_episode='02', first_paid_episode='03',
                    source_boundary={'last_free_episode':'08', 'first_paid_episode':'09'},
                    mapping=[{'source_position':'source episode 08 ending', 'production_episode':'2',
                              'event':'synthetic mapped event', 'evidence':self.ev}])
        self.record['scope']['production_episodes']=['01','02','03']
        wall['scan']['scope']=copy.deepcopy(self.record['scope'])
        self.call()
        self.assertEqual(wall['mapping'][0]['production_episode'], '2')
        wall['mapping'][0]['production_episode']='4'
        with self.assertRaisesRegex(ValueError, 'PAYWALL_PRODUCTION_MAPPING_MISMATCH'): self.call()

    def test_explicit_mapping_required_overrides_equal_numeric_alias(self):
        wall=self.record['paywall']
        wall.update(last_free_episode='08', first_paid_episode='09',
                    source_boundary={'last_free_episode':'8', 'first_paid_episode':'9'},
                    mapping_required=True)
        with self.assertRaisesRegex(ValueError, 'PAYWALL_PRODUCTION_MAPPING_REQUIRED'): self.call()
        wall['mapping']=[{'source_position':'event in source episode 8', 'production_episode':'8',
                          'event':'synthetic actual remapping', 'evidence':self.ev}]
        with self.assertRaisesRegex(ValueError, 'INTAKE_PRODUCTION_EPISODES_REQUIRED'): self.call()
        self.record['scope']['production_episodes']=['08','09']
        wall['scan']['scope']=copy.deepcopy(self.record['scope'])
        self.call()

    def test_non_numeric_episode_labels_remain_exact_for_resplit_and_mapping(self):
        wall=self.record['paywall']
        wall.update(last_free_episode='A', first_paid_episode='C',
                    source_boundary={'last_free_episode':'a', 'first_paid_episode':'C'})
        with self.assertRaisesRegex(ValueError, 'PAYWALL_PRODUCTION_MAPPING_REQUIRED'): self.call()
        self.record['scope']['production_episodes']=['A','C']
        wall['scan']['scope']=copy.deepcopy(self.record['scope'])
        wall['mapping']=[{'source_position':'source event','production_episode':'a','event':'synthetic event','evidence':self.ev}]
        with self.assertRaisesRegex(ValueError, 'PAYWALL_PRODUCTION_MAPPING_MISMATCH'): self.call()
        wall['mapping'][0]['production_episode']='A'
        self.call()
        wall.pop('source_boundary')
        wall.pop('mapping')
        wall.update(last_free_episode='A', first_paid_episode=' A')
        self.call()


    def test_numeric_boundary_with_outer_spaces_cannot_bypass_validation(self):
        wall=self.record['paywall']
        for last, first, error in [(' 08 ', '07', 'PAYWALL_SPECIAL_DISTRIBUTION_REQUIRED'),
                                   ('8', ' 08 ', 'PAYWALL_BOUNDARIES_CONFLICT')]:
            with self.subTest(last=last, first=first):
                wall.update(last_free_episode=last, first_paid_episode=first)
                with self.assertRaisesRegex(ValueError, error): self.call()
                self.assertEqual((wall['last_free_episode'], wall['first_paid_episode']), (last, first))
        wall.update(last_free_episode=' 08 ', first_paid_episode=' 09 ')
        self.call()
        self.assertEqual((wall['last_free_episode'], wall['first_paid_episode']), (' 08 ', ' 09 '))


if __name__ == '__main__':
    unittest.main()
