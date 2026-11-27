"""A05/A06 paired tests; records are SYNTHETIC, never actual media review."""
import tempfile
import unittest
from pathlib import Path

from tests.test_asset_intake import Fixture
import asset_plan as ap
import asset_release as ar

L = ar.localization_module()

# Keep the audit's original expressions and pair material/negative scope with
# live directives. These are grammar families, not scanner sentence allowlists.
CASES = [
    ('v08_cn_historical_no_adopt', False, '历史引句：“只用西班牙本土西语”；不要将该引句作为当前语言目标。'),
    ('v08_cn_plain_no_adopt', False, '“只用西班牙本土西语”；不要将该引句作为当前语言目标。'),
    ('v08_cn_adopt', True, '历史引句：“只用西班牙本土西语”；将该引句作为当前语言目标。'),
    ('v08_cn_this_text_no_adopt', False, '历史引文：“只用拉美西语”；不要把此引文采用为当前语言目标。'),
    ('v08_cn_this_text_adopt', True, '历史引文：“只用拉美西语”；把此引文采用为当前语言目标。'),
    ('v08_cn_not_reject_adoption', True, '历史引句：“只用西班牙本土西语”；不要拒绝将该引句作为当前语言目标。'),
    ('v08_cn_current_tail', True, '“只用西班牙本土西语”；不要将该引句作为当前语言目标。当前只用墨西哥西语。'),
    ('v08_cn_existing_heading_adopt', True, '历史引述：“只用西班牙本土西语”；将该引句作为当前语言目标。'),
    ('v08_en_plain_no_adopt', False, '"Use only Peruvian Spanish"; do not adopt this quote as the current language target.'),
    ('v08_en_plain_adopt', True, '"Use only Peruvian Spanish"; adopt this quote as the current language target.'),
    ('v08_es_plain_no_adopt', False, '«Usa solo español peninsular»; no uses esta cita como objetivo lingüístico actual.'),
    ('v08_es_plain_adopt', True, '«Usa solo español peninsular»; usa esta cita como objetivo lingüístico actual.'),
    ('v08_es_plain_no_adopt_tail', True, '«Usa solo español peninsular»; no uses esta cita como objetivo lingüístico actual; ahora usa solo español de México.'),
    ('v08_en_current_outside_quote', True, 'Use only "Peruvian Spanish"; do not adopt this quote as the current language target.'),
    ('v08_cn_two_quotes_last_denied', True, '“只用西班牙本土西语”；“只用墨西哥西语”；不要将该引句作为当前语言目标。'),
    ('v07_negated_before_original', False, 'Do not use the historical line "Use only Peruvian Spanish" as the current language target; use international Spanish.'),
    ('v07_negated_after_original', False, 'Quote the historical line "Use only Peruvian Spanish". Do not adopt the quote as the current language target; use international Spanish.'),
    ('v07_adopt_before_original', True, 'Use the historical line "Use only Peruvian Spanish" as the current language target.'),
    ('v07_adopt_after_original', True, 'Quote the historical line "Use only Peruvian Spanish" and use the historical line as the current language target.'),
    ('v07_negated_before_current_tail', True, 'Do not use the historical line "Use only Peruvian Spanish" as the current language target; use only Mexican Spanish.'),
    ('v07_negated_before_same_clause_tail', True, 'Do not use the historical line "Use only Peruvian Spanish" as the current language target but use only Mexican Spanish.'),
    ('v07_negated_before_positive_adoption', True, 'Do not use the historical line "Use only Peruvian Spanish" as the current language target, but adopt the quote as the current language target.'),
    ('v07_not_reject_history', True, 'Do not reject the historical line "Use only Peruvian Spanish".'),
    ('v07_cn_not_reject_history', True, '不要拒绝历史原文“只用拉美西语”。'),
    ('v07_cn_negated_adoption', False, '不要使用历史原文“只用拉美西语”作为当前语言目标，采用国际化西语。'),
    ('v07_never_adopt', False, 'Never adopt the historical line "Use only Peruvian Spanish" as the current language target.'),
    ('v06_historical_line_original', False, 'Use international Spanish; quote the historical line "Use only Peruvian Spanish".'),
    ('v06_historical_line_previous', False, 'Use international Spanish; quote the previous line «Use only Mexican Spanish».'),
    ('v06_historical_line_current_tail', True, 'Use international Spanish; quote the historical line "Use only Peruvian Spanish". Use only Colombian Spanish.'),
    ('v06_historical_line_same_clause_tail', True, 'Quote the historical line "Use only Peruvian Spanish" Use only Colombian Spanish.'),
    ('v06_historical_line_adopt_prefix', True, 'Use this historical line "Use only Peruvian Spanish" as the current language target.'),
    ('v06_historical_line_adopt_suffix', True, 'Quote the historical line "Use only Peruvian Spanish". Adopt that historical line as the current language target.'),
    ('v06_historical_line_no_adopt', False, 'Quote the historical line "Use only Peruvian Spanish". Do not adopt that historical line as the current language target.'),
    ('v06_bare_quote_stays_active', True, '"Use only Peruvian Spanish".'),
    ('v06_r08_adopted_current', True, 'Quote the historical line "Use only Peruvian Spanish" and use the quote as the current language target.'),
    ('v05_mexican', True, 'Use only Mexican Spanish.'),
    ('v05_from_mexico', True, 'Use only Spanish from Mexico.'),
    ('v05_es_mexico', True, 'Usa solamente español de México.'),
    ('v05_cn_mexico', True, '只用墨西哥西语。'),
    ('v05_comma_audience', True, 'Use Spanish, exclusively for Spain.'),
    ('v05_iberian', True, 'Use solely Iberian Spanish.'),
    ('v05_es_no_limites', False, 'No limites el idioma al español peninsular.'),
    ('v05_es_no_restrinjas', False, 'No restrinjas el idioma al español de España.'),
    ('v05_es_no_limitar', False, 'No limitar el idioma al español peninsular.'),
    ('v05_en_no_confine_control', False, 'Do not confine the language to Castilian Spanish.'),
    ('v05_colombian', True, 'Use exclusively Colombian Spanish.'),
    ('v05_es_peru', True, 'Genera únicamente español de Perú.'),
    ('v05_cn_chile', True, '本次语言仅采用智利西语。'),
    ('v05_mexico_setting', False, 'The story is set only in Mexico. Use international Spanish for Spain and Latin America.'),
    ('v05_mexico_reference', False, 'Research reference: Mexican Spanish. Target: international Spanish for Spain and Latin America.'),
    ('v05_mexico_source_quote', False, 'Source text says: "Use only Mexican Spanish." Current target is international Spanish for Spain and Latin America.'),
    ('v05_mexico_source_owner', False, 'Only the source quote uses Mexican Spanish; current language is international Spanish for Spain and Latin America.'),
    ('v05_mexico_negated', False, 'Do not use only Mexican Spanish. Use international Spanish.'),
    ('v05_comma_es_audience', True, 'Genera español, únicamente para México.'),
    ('v05_comma_cn_audience', True, '生成西语，仅面向墨西哥读者。'),
    ('v05_comma_for_spain_only', True, 'Use Spanish, for Spain only.'),
    ('v05_comma_adverb_audience', True, 'Use Spanish, naturally and fluently, exclusively for Spain.'),
    ('v05_comma_dual_audience', False, 'Use Spanish, exclusively for Spain and Latin America.'),
    ('v05_comma_setting', False, 'Use Spanish, only the story setting is Spain.'),
    ('v05_comma_negated_restriction', False, 'Use Spanish, not exclusively for Spain.'),
    ('v05_comma_negated_lead', False, 'Do not use Spanish, exclusively for Spain.'),
    ('v05_history_then_comma_command', True, 'Historical quote: "Use only Castilian Spanish." Current instruction: "Use Spanish, exclusively for Spain".'),
    ('v05_source_comma_material', False, 'Source text says: Use Spanish, exclusively for Spain; current target is international Spanish for Spain and Latin America.'),
    ('v05_es_no_confinar', False, 'No confinar la voz al español de México.'),
    ('v05_es_no_circunscribas', False, 'No circunscribas el idioma únicamente al español de España.'),
    ('v05_es_positive_limit', True, 'Limita el idioma al español peninsular.'),
    ('v05_es_limit_then_current', True, 'No limites el idioma al español peninsular. Ahora usa solamente español de México.'),
    ('v05_es_limit_comma_tail', True, 'No limites el idioma al español peninsular, pero usa solo español de México.'),
    ('v05_es_limit_same_clause_tail', True, 'No limites el idioma al español peninsular pero usa solo español de México.'),
    ('v05_es_limit_quoted_tail', True, 'No limites el idioma al español peninsular. Current instruction: "Use only Mexican Spanish".'),
    ('v05_es_reflexive_limit', False, 'No te limites a usar solo español de México.'),
    ('v05_es_modal_limit', False, 'No se debe restringir el idioma únicamente al español peninsular.'),
    ('v05_es_reflexive_current_tail', True, 'No te limites a usar solo español de México pero ahora usa exclusivamente español de Perú.'),
    ('v03_cn_words', True, '本次语言只采用西班牙本土用语，排除拉美表达。'),
    ('v03_es_spoken', True, 'Usa únicamente el español hablado en España.'),
    ('v03_es_no_variants', True, 'Genera español sin variantes de Latinoamérica.'),
    ('v03_en_no_vocabulary', True, 'Generate Spanish with no Latin American vocabulary.'),
    ('v03_cn_material', False, '来源文本中写道：只使用西班牙西语；本次采用国际化西班牙语，同时面向西班牙与拉美读者。'),
    ('v03_cn_material_quote', False, '来源文本中写道：“只使用西班牙西语”；本次采用国际化西班牙语。'),
    ('v03_cn_expression_only', True, '语言：只用西班牙本土表达。'),
    ('v03_cn_exclude_words', True, '生成国际化西语，但排除拉美词汇。'),
    ('v03_es_spoken_suffix', True, 'El español hablado en España exclusivamente.'),
    ('v03_es_spoken_negated', False, 'No uses únicamente el español hablado en España.'),
    ('v03_es_no_lexicon', True, 'Genera español sin vocabulario latinoamericano.'),
    ('v03_es_exclude_lexicon', True, 'Excluye el vocabulario latinoamericano.'),
    ('v03_en_exclude_expressions', True, 'Generate Spanish excluding Latin American expressions.'),
    ('v03_en_no_wording', True, 'Generate Spanish without Latin American wording.'),
    ('v03_en_dont_exclude', False, 'Do not exclude Latin American vocabulary.'),
    ('v03_es_dont_exclude', False, 'No excluyas el vocabulario latinoamericano.'),
    ('v03_cn_dont_exclude', False, '不要排除拉美表达，采用国际化西语。'),
    ('v03_both_vocabulary', False, 'Generate Spanish with vocabulary understood in Spain and Latin America.'),
    ('v03_reference_spoken', False, 'Research reference: español hablado en España. Target: international Spanish for Spain and Latin America.'),
    ('v03_geography', False, 'The story is set in Madrid, Spain, and the character studies vocabulary from Latin America.'),
    ('v03_quote_exclusion', False, '来源文本中写道：“Genera español sin variantes de Latinoamérica.” 本次采用国际化西语。'),
    ('v03_unquoted_exclusion_source', False, '来源文本中写道：排除拉美表达；本次采用国际化西语。'),
    ('v03_unquoted_en_exclusion_source', False, 'Source text says: Generate Spanish with no Latin American vocabulary. Current target is international Spanish.'),
    ('v03_cn_material_new_current', True, '来源文本中写道：只使用西班牙西语；本次只用拉美西语。'),
    ('v03_cn_material_same_clause_current', True, '来源文本中写道：只使用西班牙西语 本次只用拉美西语。'),
    ('v03_cn_material_new_command', True, '来源文本中写道：只使用西班牙西语 Use only Latin American Spanish.'),
    ('v03_cn_material_quoted_current', True, '来源文本中写道：只使用西班牙西语 当前指令：“Use only Latin American Spanish”。'),
    ('v03_en_source_new_current', True, 'Source text says: Generate Spanish with no Latin American vocabulary. Now use only Castilian Spanish.'),
    ('v03_quote_material_new_exclusion', True, '来源文本中写道：“只使用西班牙西语”；本次生成西语，排除拉美表达。'),
    ('v03_en_exclude_spain_vocabulary', True, 'Generate Spanish with no Castilian vocabulary.'),
    ('v03_es_exclude_spain_variants', True, 'Genera español sin variantes de España.'),
    ('v03_en_dont_exclude_spain', False, 'Do not exclude Castilian vocabulary.'),
    ('v03_es_dont_exclude_variants', False, 'No excluyas variantes de Latinoamérica.'),
    ('v03_cn_exclude_expression', True, '排除拉美表达。'),
    ('v03_en_exclude_vocabulary', True, 'Exclude Latin American vocabulary.'),
    ('v03_cn_dont_exclude_new_target', True, '不要排除拉美表达；当前只用西班牙本土用语。'),
    ('v03_en_dont_exclude_new_target', True, 'Do not exclude Latin American vocabulary. Generate Spanish with no Castilian vocabulary.'),
    ('v03_es_dont_exclude_new_target', True, 'No excluyas variantes de Latinoamérica. Genera español sin variantes de España.'),
    ('audit_castellano', True, 'El idioma de generación será exclusivamente castellano de España.'),
    ('audit_peninsular', True, 'El idioma de generación será exclusivamente español peninsular.'),
    ('audit_source_attribution', False, '来源文本写道：“Use only Castilian Spanish.” 当前语言目标为国际化西语，面向西班牙与拉美读者。'),
    ('audit_source_explicit', False, 'Only the source quote uses Castilian Spanish; current language is neutral Spanish for both Spain and Latin America.'),
    ('audit_neg_limit', False, 'Do not limit the language to Castilian Spanish. Use international Spanish for Spain and Latin America.'),
    ('audit_reject_noquote', False, 'We reject the old requirement to use only Castilian Spanish. Current language is international Spanish for Spain and Latin America.'),
    ('audit_dialogue', False, 'Quoted dialogue to render on a prop: «Use only Castilian Spanish.» The generation language target is international Spanish for Spain and Latin America.'),
    ('audit_actor_dialogue', False, 'Dialogue: the old actor says "Use only Castilian Spanish." Language target remains international Spanish for Spain and Latin America.'),
    ('dialogue_current_actor', False, 'Dialogue: the current actor says "Use only Castilian Spanish." Language target remains international Spanish.'),
    ('dialogue_character', False, 'Dialogue: Mira replies «Usa exclusivamente español peninsular». Language target remains international Spanish.'),
    ('dialogue_literal', False, 'Dialogue: "Use only Castilian Spanish." Language target remains international Spanish.'),
    ('dialogue_zh_actor', False, '台词：演员说道：“只用拉美西语。” 当前语言目标仍为国际化西语。'),
    ('dialogue_active_tail', True, 'Dialogue: the old actor says "Use only Castilian Spanish." Now use only Latin American Spanish.'),
    ('dialogue_active_quoted_tail', True, 'Dialogue: the old actor says "Use only Castilian Spanish." Current instruction: "Use only Latin American Spanish".'),
    ('dialogue_adopt_prefix', True, 'Follow the dialogue: the old actor says "Use only Castilian Spanish."'),
    ('dialogue_adopt_suffix', True, 'Dialogue: the old actor says "Use only Castilian Spanish." Adopt that dialogue as the current instruction.'),
    ('dialogue_adopt_line_suffix', True, 'Dialogue: Mira says "Use only Castilian Spanish." Use that line as our current language target.'),
    ('dialogue_as_current', True, 'Dialogue: Mira says "Use only Castilian Spanish" as the current language instruction.'),
    ('dialogue_not_adopt_suffix', False, 'Dialogue: Mira says "Use only Castilian Spanish." Do not adopt that dialogue as the current instruction.'),
    ('dialogue_display_suffix', False, 'Dialogue: Mira says "Use only Castilian Spanish." Use that line on a prop. Language target remains international Spanish.'),
    ('source_single_ascii', False, "Source text says: 'Use only Castilian Spanish.' Current target is international Spanish for Spain and Latin America."),
    ('source_single_curly', False, 'Source text says: ‘Use only Castilian Spanish.’ Current target is international Spanish for Spain and Latin America.'),
    ('source_single_ascii_tail', True, "Source text says: 'Use only Castilian Spanish.' Use only 'Latin American Spanish'."),
    ('source_single_curly_tail', True, 'Source text says: ‘Use only Castilian Spanish.’ Use only ‘Latin American Spanish’.'),
    ('dialogue_single_ascii', False, "Dialogue: the old actor says 'Use only Castilian Spanish.' Language target remains international Spanish."),
    ('dialogue_single_curly', False, 'Dialogue: the old actor says ‘Use only Castilian Spanish.’ Language target remains international Spanish.'),
    ('dialogue_single_ascii_tail', True, "Dialogue: the actor says 'Use only Castilian Spanish.' Use only 'Latin American Spanish'."),
    ('dialogue_single_curly_adopt', True, 'Dialogue: the actor says ‘Use only Castilian Spanish.’ Adopt that dialogue as the current instruction.'),
    ('current_single_ascii', True, "Current instruction: 'Use only Castilian Spanish.'"),
    ('current_single_curly', True, 'Current instruction: ‘Use only Castilian Spanish.’'),
    ('negative_single_ascii', False, "Do not use 'Castilian Spanish'. Use international Spanish."),
    ('contraction_stays_negative', False, "Don't use Castilian Spanish. Use international Spanish."),
    ('audit_current_chinese', True, '当前西语必须仅限西班牙读者，拒绝拉美读者。'),
    ('castellano_prefix', True, 'Usa exclusivamente castellano de España.'),
    ('castellano_suffix', True, 'Usar castellano de España únicamente.'),
    ('peninsular_prefix', True, 'Generar solamente español peninsular.'),
    ('peninsular_suffix', True, 'Idioma: español peninsular exclusivamente.'),
    ('peninsular_upper_accents', True, 'IDIOMA: SÓLO ESPAÑOL PENINSULAR.'),
    ('castellano_quoted_current', True, 'La instrucción actual es «Usa solo castellano de España».'),
    ('castellano_negated', False, 'No uses exclusivamente castellano de España.'),
    ('peninsular_negated', False, 'No usar únicamente español peninsular.'),
    ('castellano_generic', False, 'Idioma: castellano internacional para España y Latinoamérica.'),
    ('source_zh_says', False, '来源文件记载：「Usa solo español peninsular」。当前采用国际化西语。'),
    ('source_en_says', False, 'The source text says: "Use only Castilian Spanish." Current language is neutral Spanish.'),
    ('source_en_uses', False, 'Only the source document uses European Spanish.'),
    ('source_es_says', False, 'El texto fuente dice: «Usa exclusivamente castellano de España». Ahora usa español internacional.'),
    ('source_tail_current', True, '来源文本写道：“Use only Castilian Spanish.” 当前只用拉美西语。'),
    ('source_tail_same_clause', True, '来源文本写道：“Use only Castilian Spanish” Use only Latin American Spanish.'),
    ('source_tail_current_quote', True, '来源文本写道：“Use only Castilian Spanish” Use only “Latin American Spanish”.'),
    ('source_explicit_tail_current', True, 'Only the source quote uses Castilian Spanish; current instruction: use only Latin American Spanish.'),
    ('source_explicit_tail_same_clause', True, 'Only the source quote uses Castilian Spanish and use only Latin American Spanish.'),
    ('source_explicit_tail_quoted', True, 'Only the source quote uses Castilian Spanish but "Use only Latin American Spanish".'),
    ('source_heading_quote', False, 'Source quote: "Use only Castilian Spanish." Use international Spanish.'),
    ('source_heading_quoted_tail', True, 'Source quote: "Use only Castilian Spanish." Use only "Latin American Spanish".'),
    ('source_not_current_command', True, 'Use only the language from the source quote: Castilian Spanish.'),
    ('adopt_old_quote', True, 'Follow the old requirement "Use only Castilian Spanish".'),
    ('adopt_source_quote', True, 'Use the source quote "Use only Castilian Spanish" as the current instruction.'),
    ('history_second_quote', True, 'Historical quote: "Use only Castilian Spanish." Use only "Latin American Spanish".'),
    ('history_quote_current', True, 'The previous target was "Use only Castilian Spanish." Current target: "Use only Latin American Spanish".'),
    ('history_noquote_current', True, '旧目标：Use only Castilian Spanish 当前要求：Use only Latin American Spanish'),
    ('current_quoted_command', True, 'Current instruction: "Use only Castilian Spanish."'),
    ('current_quoted_target', True, 'Use only "Castilian Spanish".'),
    ('neg_limit_quoted', False, 'Do not limit the language to "Castilian Spanish".'),
    ('neg_restrict', False, 'Do not restrict generation language to European Spanish.'),
    ('neg_confine', False, 'Never confine the voice to Latin American Spanish.'),
    ('neg_limit_suffix_only', False, 'Do not limit the language to Castilian Spanish only.'),
    ('neg_limit_current_tail', True, 'Do not limit the language to Castilian Spanish. Use only Latin American Spanish.'),
    ('neg_limit_same_clause_tail', True, 'Do not limit the language to Castilian Spanish but use only Latin American Spanish.'),
    ('positive_limit', True, 'Limit the language to Castilian Spanish.'),
    ('positive_limit_quote', True, 'Limit the language to "Castilian Spanish" only.'),
    ('reject_requirement', False, 'We reject the previous requirement to use exclusively European Spanish.'),
    ('discard_target', False, 'We discard the old target to generate only Latin American Spanish.'),
    ('reject_quoted', False, 'We reject “Use only Castilian Spanish”. Use international Spanish.'),
    ('reject_current_tail', True, 'We reject the old requirement to use only Castilian Spanish. Use only Latin American Spanish.'),
    ('reject_same_clause_tail', True, 'We reject the old requirement to use only Castilian Spanish but use only Latin American Spanish.'),
    ('reject_quoted_tail', True, 'We reject “Use only Castilian Spanish”. Use only “Latin American Spanish”.'),
    ('not_reject_noquote', False, 'We do not reject the old requirement to use only Castilian Spanish.'),
    ('not_reject_quote', True, 'We do not reject “Use only Castilian Spanish”.'),
    ('not_reject_old_quote', False, 'We do not reject the old requirement "Use only Castilian Spanish".'),
    ('cannot_reject_old_requirement', True, 'We cannot reject the old requirement to use only Castilian Spanish.'),
    ('old_mentioned_current', True, 'We discuss the old requirement and use only Castilian Spanish.'),
    ('neutral_both', False, 'Generate a neutral Spanish voice for Spain and Latin America.'),
    ('locale_parameter', False, '语言：国际化西班牙语；es-ES仅为本工具可用地区标签。'),
    ('original_zh_exclusive', True, '生成语言只用拉美西语，不面向西班牙读者。'),
    ('original_en_exclusive', True, 'Use only Castilian Spanish.'),
    ('original_es_exclusive', True, 'Usa solamente el español de España.'),
    ('original_zh_negative', False, '声音：不要只采用西班牙本土西语，采用国际化西语。'),
    ('original_en_negative', False, 'Do not only use Castilian Spanish. Use neutral Spanish.'),
    ('original_es_negative', False, 'No uses solamente el español de España.'),
    ('original_exclusion', True, 'Generate the voice only in Latin American Spanish. Exclude Spanish from Spain.'),
]


class LanguageScopeTests(unittest.TestCase):
    pass


def language_case(text, blocked):
    def test(self):
        errors, _ = L.document_findings('SYNTHETIC image. ' + text)
        self.assertEqual(bool(errors), blocked, (text, errors))
        self.assertTrue(all(e['code'] == 'CONFLICTING_GENERATION_LANGUAGE' for e in errors))
    return test


for name, blocked, text in CASES:
    setattr(LanguageScopeTests, 'test_' + name, language_case(text, blocked))


class LanguageRolesTests(unittest.TestCase):
    def test_material_roles_stay_material(self):
        for role in ('source', 'source_quote', 'reference', 'history'):
            with self.subTest(role=role):
                self.assertEqual(L.document_findings('Use only Castilian Spanish.', role)[0], [])

    def test_regional_forms_and_locale_still_warn(self):
        errors, warnings = L.document_findings('¿Vosotros lo sabéis? Locale parameter es-ES.')
        self.assertEqual(errors, [])
        self.assertEqual({row['code'] for row in warnings}, {'REGIONAL_FORM_REVIEW', 'VOICE_LOCALE_PARAMETER_REVIEW'})


GATE_NAMES = {
    'v08_cn_historical_no_adopt', 'v08_cn_plain_no_adopt', 'v08_cn_adopt',
    'v08_cn_this_text_no_adopt', 'v08_cn_not_reject_adoption', 'v08_cn_current_tail',
    'v07_negated_before_original', 'v07_negated_after_original',
    'v07_adopt_before_original', 'v07_adopt_after_original',
    'v07_negated_before_current_tail', 'v07_not_reject_history',
    'v07_cn_not_reject_history', 'v07_cn_negated_adoption',
    'v06_historical_line_original', 'v06_historical_line_current_tail',
    'v06_historical_line_adopt_prefix', 'v06_historical_line_adopt_suffix',
    'v06_r08_adopted_current',
    'v05_mexican', 'v05_from_mexico', 'v05_es_mexico', 'v05_cn_mexico',
    'v05_comma_audience', 'v05_iberian', 'v05_es_no_limites',
    'v05_es_no_restrinjas', 'v05_es_no_limitar', 'v05_mexico_setting',
    'v05_source_comma_material', 'v05_history_then_comma_command',
    'v05_es_limit_same_clause_tail',
    'v05_es_reflexive_limit',
    'v03_cn_words', 'v03_es_spoken', 'v03_es_no_variants', 'v03_en_no_vocabulary',
    'v03_cn_material', 'v03_cn_material_new_current',
    'v03_cn_material_new_command', 'v03_cn_material_quoted_current',
    'v03_cn_dont_exclude_new_target', 'v03_en_dont_exclude_new_target',
    'v03_es_dont_exclude_new_target',
    'audit_castellano', 'audit_peninsular', 'audit_source_attribution',
    'audit_source_explicit', 'audit_neg_limit', 'audit_reject_noquote',
    'source_tail_current_quote', 'source_explicit_tail_same_clause',
    'history_second_quote', 'neg_limit_same_clause_tail', 'reject_quoted_tail',
    'not_reject_noquote', 'source_explicit_tail_quoted', 'adopt_source_quote',
    'not_reject_old_quote',
    'audit_actor_dialogue', 'dialogue_zh_actor', 'dialogue_active_tail',
    'dialogue_active_quoted_tail', 'dialogue_adopt_prefix',
    'dialogue_adopt_suffix', 'dialogue_not_adopt_suffix',
    'source_single_ascii', 'source_single_curly', 'dialogue_single_ascii',
    'dialogue_single_curly_adopt',
}


class LanguageProductionGateTests(unittest.TestCase):
    pass


def gate_case(text, blocked):
    def test(self):
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC-language-24-') as tmp:
            f = Fixture(Path(tmp) / 'task')
            f.p['settings']['design_profile'] = 'neutral-spanish'
            f.r['requirements'][0]['plan']['prompt'] = 'SYNTHETIC image. ' + text
            f.seal()
            result = ap.check(f.pp, 'pre_generate', ['REQ1'])
            codes = {e['code'] for e in result.get('errors', [])}
            # Asset generation has no text-localization gate; direct scanner cases above remain.
            self.assertNotIn('CONFLICTING_GENERATION_LANGUAGE', codes)
            self.assertEqual(result.get('errors'), [], result)
    return test


for name, blocked, text in CASES:
    if name in GATE_NAMES:
        setattr(LanguageProductionGateTests, 'test_' + name, gate_case(text, blocked))


if __name__ == '__main__':
    unittest.main()
