import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from check_localization import check, document_findings


class LocalizationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="localization-fixture-")
        self.root = Path(self.tmp.name)
        self.profile = {
            "schema_version": 1, "project": "isolated_fixture",
            "language": {"profile": "neutral-spanish", "display_name": "中性西班牙语", "generation_locale": None},
            "target_readers": ["spain", "latin-america"], "research_scope": "spain-and-latin-america",
            "setting": {"country": "Mexico", "city_or_fictional_prototype": "Ciudad de México", "period": "当代", "climate_and_social_context": "都市职业家庭"},
            "setting_choice": {"basis": "user_locked", "reason": "隔离用例的用户明确设定", "market_evidence_ids": []},
            "research": [], "uses": [], "market_evidence": [], "audio_references": []}

    def tearDown(self):
        self.tmp.cleanup()

    def run_profile(self, mode="production"):
        p = self.root / "profile.json"
        p.write_text(json.dumps(self.profile, ensure_ascii=False), encoding="utf-8")
        plan = check(p, mode='plan')
        import copy
        actual = copy.deepcopy(self.profile)
        proof=self.root/'evidence.txt';proof.write_text('SYNTHETIC review fixture, no real semantic acceptance',encoding='utf-8')
        actual['semantic_review']={'status':'pass','reviewer':'SYNTHETIC','scope':'Synthetic configuration only',
          'subject_sha256':plan['semantic_subject_sha256'],'evidence':[{'path':proof.name,'sha256':hashlib.sha256(proof.read_bytes()).hexdigest()}]}
        p.write_text(json.dumps(actual,ensure_ascii=False),encoding='utf-8')
        return check(p, mode=mode)

    def codes(self, result):
        return {e['code'] for e in result['errors']}

    def test_neutral_with_mexico_setting(self):
        self.assertEqual(self.run_profile()['status'], 'PASS')

    def test_neutral_with_confirmed_spain_story_is_valid(self):
        self.profile['setting']['country'] = 'Spain'
        self.profile['setting']['city_or_fictional_prototype'] = 'Madrid'
        self.assertEqual(self.run_profile()['status'], 'PASS')

    def test_pending_setting_plan_allowed_production_blocks(self):
        self.profile['setting'] = {}
        self.assertEqual(self.run_profile('plan')['status'], 'PASS')
        self.assertIn('SETTING_UNRESOLVED', self.codes(self.run_profile()))

    def test_regional_generation_locale_requires_review(self):
        self.profile['language']['generation_locale'] = 'es-ES'
        self.assertEqual('PASS', self.run_profile()['status'])
        self.assertTrue(any(w['code']=='VOICE_LOCALE_PARAMETER_REVIEW' for w in self.run_profile()['warnings']))

    def test_old_generation_instruction_rejected(self):
        errors, _ = document_findings('声音：西班牙本土西语，不带拉美口音。\n分镜01（0至2秒）')
        self.assertTrue(errors)

    def test_negated_old_accent_not_misread(self):
        errors, _ = document_findings('声音：中性西班牙语，不使用西班牙本土口音。')
        self.assertFalse(errors)

    def test_explicit_rejection_of_old_target_is_not_positive_instruction(self):
        for negation in ('不再采用', '不要模仿', '禁止采用'):
            with self.subTest(negation=negation):
                self.assertFalse(document_findings('声音：中性西班牙语，' + negation + '西班牙本土西语。')[0])

    def test_shot_voice_instruction_cannot_escape_header_check(self):
        errors, _ = document_findings('声音：中性西班牙语。\n分镜01（0至2秒）\n画面：人物发声采用西班牙本土西语。')
        self.assertTrue(errors)

    def test_quoted_dialogue_is_not_a_generation_locale(self):
        self.assertFalse(document_findings('对白：甲：“El idioma es es-ES.”')[0])

    def test_malformed_nested_configuration_cannot_pass(self):
        for name in ('language', 'setting', 'setting_choice', 'research', 'market_evidence', 'uses', 'audio_references'):
            original = self.profile[name]
            self.profile[name] = None
            with self.subTest(field=name), self.assertRaises(ValueError):
                self.run_profile()
            self.profile[name] = original

    def test_place_nationality_and_source_quote_are_not_instructions(self):
        self.assertFalse(document_findings('场景：西班牙马德里。\n人物：来自西班牙的演员参考。')[0])
        self.assertFalse(document_findings('声音：西班牙本土西语。', 'source')[0])

    def test_regional_pronoun_requires_review_not_failure(self):
        errors, warnings = document_findings('对白：甲：“¿Vosotros lo sabéis?”')
        self.assertFalse(errors)
        self.assertEqual(warnings[0]['code'], 'REGIONAL_FORM_REVIEW')

    def test_brazil_requires_story_language_context(self):
        self.profile['setting']['country'] = 'Brazil'
        self.assertIn('BRAZIL_LANGUAGE_CONTEXT_REQUIRED', self.codes(self.run_profile()))
        self.profile['setting']['language_context'] = '本段为西语家庭跨国会面，其余当地语言另依剧情'
        self.assertEqual(self.run_profile()['status'], 'PASS')

    def test_brazil_reference_not_brazil_story(self):
        self.profile['research'] = [{'id': 'BR1', 'url': 'https://example.org/original', 'country': 'Brazil'}]
        self.assertEqual(self.run_profile()['status'], 'PASS')

    def test_downloads_cannot_prove_audience_ranking(self):
        self.profile['market_evidence'] = [{'id': 'M1', 'metric': 'downloads', 'claim_type': 'country_audience_ranking', 'comparable_country_data': False}]
        self.assertIn('UNSUPPORTED_AUDIENCE_RANKING', self.codes(self.run_profile()))

    def test_paid_acquisition_not_paying_people(self):
        self.profile['market_evidence'] = [{'id': 'M1', 'metric': 'paid_installs', 'interpreted_as': 'paying_users'}]
        self.assertIn('PAID_INSTALLS_NOT_PAYING_USERS', self.codes(self.run_profile()))

    def test_market_choice_needs_evidence_but_user_lock_does_not(self):
        self.profile['setting_choice'] = {'basis': 'market_evidence', 'reason': '暂拟', 'market_evidence_ids': ['M1']}
        self.assertIn('MARKET_SELECTION_UNSUPPORTED', self.codes(self.run_profile()))

    def test_search_excerpt_not_completed_design_dependency(self):
        self.profile['research'] = [{'id': 'R1', 'url': 'https://example.org/original', 'text_verification': 'search_excerpt_read', 'image_review_status': 'NOT_VIEWED'}]
        self.profile['uses'] = [{'source_id': 'R1', 'translation': '院落采光', 'requires_text': True, 'requires_image': True}]
        self.assertIn('DESIGN_DEPENDENCY_UNVERIFIED', self.codes(self.run_profile()))
        self.assertEqual(self.run_profile('plan')['status'], 'PASS')

    def test_duplicate_references_do_not_silently_overwrite(self):
        self.profile['research'] = [{'id': 'R1'}, {'id': 'R1'}]
        self.assertIn('RESEARCH_SOURCE_ID_INVALID', self.codes(self.run_profile()))

    def test_wrong_audio_bytes_fail_identity(self):
        f = self.root/'voice.wav'
        f.write_bytes(b'identity_fixture_only_not_audio')
        self.profile['audio_references'] = [{'code': 'Audio1001', 'file': f.name, 'sha256': '0'*64}]
        self.assertIn('AUDIO_FILE_IDENTITY_MISMATCH', self.codes(self.run_profile()))
        self.profile['audio_references'][0]['sha256'] = hashlib.sha256(f.read_bytes()).hexdigest()
        self.assertEqual(self.run_profile()['status'], 'PASS')

    def test_changed_pronunciation_requires_compatibility_review(self):
        self.profile['audio_references'] = [{'code': 'Audio1001', 'target_pronunciation_changed': True, 'compatibility_review': 'pending'}]
        self.assertIn('AUDIO_COMPATIBILITY_PENDING', self.codes(self.run_profile()))
        self.profile['audio_references'][0]['compatibility_review'] = 'verified'
        self.assertEqual(self.run_profile()['status'], 'PASS')

    def test_dual_target_readers_required_for_production(self):
        self.profile['target_readers'] = ['latin-america']
        self.assertIn('TARGET_READERS_INCOMPLETE', self.codes(self.run_profile()))
        self.assertEqual('PASS', self.run_profile('plan')['status'])

    def test_one_region_research_cannot_claim_current_joint_scope(self):
        self.profile['research_scope'] = 'latin-america'
        self.assertIn('RESEARCH_SCOPE_CONFLICT', self.codes(self.run_profile()))

    def test_international_display_name_is_valid(self):
        self.profile['language']['display_name'] = '国际化西班牙语'
        self.assertEqual('PASS', self.run_profile()['status'])

    def test_used_concept_needs_both_reader_notes_and_adoption(self):
        row = {'id':'C1','source_element':'合成概念','plot_function':'确认身份',
               'target_expression':'confirmar su identidad','strategy':'contextual_equivalent',
               'used_in_current_output':True,'status':'proposed','reader_notes':{'spain':'上下文明确'}}
        self.profile['concept_adaptations'] = [row]
        self.assertIn('CONCEPT_ADAPTATION_PENDING', self.codes(self.run_profile()))
        self.assertEqual('PASS', self.run_profile('plan')['status'])
        row.update(status='adopted', reader_notes={'spain':'上下文明确', 'latin_america':'上下文明确'})
        self.assertEqual('PASS', self.run_profile()['status'])

    def test_unused_concept_proposal_does_not_block_current_scope(self):
        self.profile['concept_adaptations'] = [{'id':'C1','status':'proposed','used_in_current_output':False}]
        self.assertEqual('PASS', self.run_profile()['status'])

    def test_duplicate_concept_ids_cannot_overwrite(self):
        self.profile['concept_adaptations'] = [{'id':'C1'},{'id':'C1'}]
        self.assertIn('CONCEPT_ID_INVALID', self.codes(self.run_profile()))

    def test_common_words_and_place_names_are_not_a_blacklist(self):
        errors, _ = document_findings('场景：西班牙。\n对白：甲：“El coche está aquí. Dame el teléfono.”')
        self.assertFalse(errors)

    def test_document_voice_locale_label_is_reviewed_not_auto_rejected(self):
        errors, warnings = document_findings('语言：国际化西班牙语；es-ES仅为本工具可用地区标签，实际发音和两地理解仍需审阅。')
        self.assertFalse(errors)
        self.assertTrue(any(w['code']=='VOICE_LOCALE_PARAMETER_REVIEW' for w in warnings))

    def test_different_service_locales_get_equal_review_treatment(self):
        for locale in ('es-ES','es-MX','es-419'):
            self.profile['language']['generation_locale'] = locale
            with self.subTest(locale=locale):
                result = self.run_profile()
                self.assertEqual('PASS', result['status'])
                self.assertTrue(any(w['code']=='VOICE_LOCALE_PARAMETER_REVIEW' for w in result['warnings']))


if __name__ == '__main__':
    unittest.main()
