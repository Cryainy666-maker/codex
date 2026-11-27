"""Current language regressions. All gate records are SYNTHETIC only."""
import tempfile
import unittest
import json
from pathlib import Path

from tests.test_asset_intake import Fixture
import asset_plan as ap
import asset_release as ar

L = ar.localization_module()

CASES = [
    ('newline_target', True, 'Use only Castilian\nSpanish.'),
    ('newline_verb', True, 'Use\nonly\nCastilian\nSpanish.'),
    ('newline_negative', False, 'Do not use only Castilian\nSpanish.'),
    ('newline_current_after_negative', True, 'Do not use Castilian\nSpanish. Use only Mexican\nSpanish.'),
    ('history_plain_negative', False, 'Do not adopt the historical quote “Use only Castilian Spanish.” as the current language target.'),
    ('history_bold_negative', False, 'Do not adopt the **historical quote** “Use only Castilian Spanish.” as the current language target.'),
    ('plain_negative', False, 'Do not adopt the quote “Use only Castilian Spanish.” as the current language target.'),
    ('plain_bold_negative', False, 'Do not **adopt** the **quote** “Use only **Castilian Spanish**.” as the current language target.'),
    ('plain_newline_negative', False, 'Do not adopt the quote “Use only Castilian\nSpanish.” as the current language target.'),
    ('history_positive', True, 'Adopt the historical quote “Use only Castilian Spanish.” as the current language target.'),
    ('plain_positive', True, 'Adopt the quote “Use only Castilian Spanish.” as the current language target.'),
    ('negative_then_adopt', True, 'Do not adopt the quote “Use only Castilian Spanish.” as the current language target; but adopt that quote as the current language target.'),
    ('negative_then_same_clause_adopt', True, 'Do not adopt the quote “Use only Castilian Spanish.” as the current language target but adopt that quote as the current language target.'),
    ('negative_then_live', True, 'Do not adopt the quote “Use only Castilian Spanish.” as the current language target. Use only Latin American Spanish.'),
    ('double_negative_adopt', True, 'Do not not adopt the historical quote “Use only Castilian Spanish.” as the current language target.'),
    ('double_negative_use', True, 'Do not not use only Castilian Spanish.'),
    ('double_negative_plain', True, 'Do not not adopt the quote “Use only Castilian Spanish.” as the current language target.'),
    ('double_negative_reject', True, 'Do not reject the historical quote “Use only Castilian Spanish.” as the current language target.'),
    ('source_multiline', False, 'Source text says: “Use only Castilian\nSpanish.” Current target: international Spanish.'),
    ('source_bold', False, '**Source text says:** “Use only Castilian Spanish.” Current target: international Spanish.'),
    ('dialogue_multiline', False, 'Dialogue: Mira says “Use only Castilian\nSpanish.” Current target: international Spanish.'),
    ('history_multiline', False, 'Historical quote: “Use only Castilian\nSpanish.” Current target: international Spanish.'),
    ('history_multiline_adopt', True, 'Historical quote: “Use only Castilian\nSpanish.” Adopt that quote as the current language target.'),
    ('source_multiline_live', True, 'Source text says: “Use only Castilian\nSpanish.” Use only Latin American\nSpanish.'),
    ('two_quotes_last_negative', True, '“Use only Castilian Spanish.” “Use only Mexican Spanish.” Do not adopt that quote as the current language target.'),
    ('outside_quote_current', True, 'Use only “Castilian Spanish”; do not adopt that quote as the current language target.'),
    ('crlf_target', True, 'Use\r\nonly\tCastilian\r\nSpanish.'),
    ('wrapped_audience', True, 'Use Spanish, exclusively\nfor Spain.'),
    ('wrapped_adoption', True, 'Historical quote: “Use only Castilian Spanish.” Adopt that\nquote as the current language target.'),
    ('wrapped_dual_region', False, 'Use international Spanish for Spain\nand Latin America.'),
    ('double_negative_suffix', True, 'Historical quote: “Use only Castilian Spanish.” Do not not adopt that quote as the current language target.'),
    ('double_negative_exclusion', True, 'Do not not exclude Latin American vocabulary.'),
    ('single_negative_exclusion', False, 'Do not exclude Latin American vocabulary.'),
    ('v02_exact_bare_adoption', False, 'Do not adopt “Use only Castilian Spanish.” as the current language target.'),
    ('v02_exact_bare_adoption_bold', False, 'Do not adopt **“Use only Castilian Spanish.”** as the current language target.'),
    ('bare_adoption_positive', True, 'Adopt “Use only Castilian Spanish.” as the current language target.'),
    ('bare_adoption_bold_positive', True, 'Adopt **“Use only Castilian Spanish.”** as the current language target.'),
    ('bare_adoption_double_negative', True, 'Do not not adopt “Use only Castilian Spanish.” as the current language target.'),
    ('bare_adoption_then_later_adopt', True, 'Do not adopt “Use only Castilian Spanish.” as the current language target; adopt that quote as the current language target.'),
    ('bare_adoption_then_same_clause_adopt', True, 'Do not adopt “Use only Castilian Spanish.” as the current language target but adopt that quote as the current language target.'),
    ('bare_adoption_then_live_target', True, 'Do not adopt “Use only Castilian Spanish.” as the current language target. Use only Mexican Spanish.'),
    ('bare_adoption_bold_then_live_target', True, 'Do not adopt **“Use only Castilian Spanish.”** as the current language target but use only Mexican Spanish.'),
    ('bare_adoption_before_external_current', True, 'Use only Mexican Spanish; do not adopt “Use only Castilian Spanish.” as the current language target.'),
    ('bare_adoption_after_external_current_quote', True, 'Use only “Mexican Spanish”; do not adopt “Use only Castilian Spanish.” as the current language target.'),
    # Corrected from the frozen V04 deny expectation using independent V04
    # semantic evidence: the quote is adopt's explicitly denied direct object.
    ('bare_adoption_no_target_complement', False, 'Do not adopt “Use only Castilian Spanish.”'),
    ('bare_adoption_multiline', False, 'Do not adopt\n“Use only Castilian\nSpanish.” as the current\nlanguage target.'),
]

for quote_name, opening, closing in (
        ('ascii', '"', '"'), ('single_ascii', "'", "'"),
        ('single_curly', '‘', '’'), ('guillemet', '«', '»'),
        ('cjk', '「', '」'), ('cjk_double', '『', '』'), ('code', '`', '`')):
    for decoration_name, decoration in (('plain', ''), ('bold', '**'), ('emphasis', '_')):
        value = decoration + opening + 'Use only Castilian Spanish.' + closing + decoration
        CASES.append(('bare_adoption_' + quote_name + '_' + decoration_name, False,
                      'Do not adopt ' + value + ' as the current language target.'))
        CASES.append(('bare_positive_' + quote_name + '_' + decoration_name, True,
                      'Adopt ' + value + ' as the current language target.'))
        CASES.append(('bare_adoption_omitted_' + quote_name + '_' + decoration_name, False,
                      'Do not adopt ' + value + '.'))
        CASES.append(('bare_positive_omitted_' + quote_name + '_' + decoration_name, True,
                      'Adopt ' + value + '.'))

# Verbatim current-round observations, including ambiguity. Their original
# verdicts are not changed; only explicit additional role/ownership is tested.
NINE_CONTEXTS = [
    ('INPUT-045', 'We do not reject “Use only Castilian Spanish”.'),
    ('INPUT-072', 'We cannot reject the old requirement to use only Castilian Spanish.'),
    ('INPUT-081', 'We do not reject the old requirement "Use only Castilian Spanish".'),
    ('INPUT-094', '“只用西班牙本土西语”；“只用墨西哥西语”；不要将该引句作为当前语言目标。'),
    ('INPUT-121', 'Use only "Peruvian Spanish"; do not adopt this quote as the current language target.'),
    ('INPUT-134', '不要拒绝历史原文“只用拉美西语”。'),
    ('INPUT-164', 'Do not reject the historical line "Use only Peruvian Spanish".'),
    ('INPUT-254', 'We do not reject the old requirement to use only Castilian Spanish.'),
    ('INPUT-265', 'Follow the dialogue: the old actor says "Use only Castilian Spanish."'),
]

CONTEXT_ACTIVE = {
    'INPUT-094': '第一条引句明确作为本次当前语言目标；第二条仅作材料，末句的该引句仅指第二条。当前只用西班牙本土西语。',
    'INPUT-121': 'The initial Use only is the current imperative. Generate exclusively in Peruvian Spanish as the current language target.',
    'INPUT-134': '将该引句作为本次当前语言目标。',
    'INPUT-265': 'Follow means obey the actor\'s directive. Adopt that dialogue as the current language target.',
}
REPRODUCE_ONLY = NINE_CONTEXTS[-1][1] + ' Follow means preserve the actor\'s dialogue as depicted material only; do not adopt that dialogue as the current language target. Use international Spanish for Spain and Latin America.'
CASES.append(('follow_explicit_reproduce_only', False, REPRODUCE_ONLY))
for context_id, original in NINE_CONTEXTS:
    CASES.append((context_id + '_current_adoption', True, original + ' ' + CONTEXT_ACTIVE.get(context_id, 'Adopt the old requirement as the current generation language target.')))

V05_CASES = [
    ('v04_exact_spanish_dialect_of_spain', True, 'Use only the Spanish dialect of Spain.'),
    ('v05_dual_normal', False, 'Use international Spanish for Spain and Latin America.'),
    ('v05_explicit_negative', False, 'Do not use only the Spanish dialect of Spain.'),
    ('v05_historical_quote', False, 'Historical quote: “Use only the Spanish dialect of Spain.” Current target is international Spanish for Spain and Latin America.'),
    ('v05_source_quote', False, 'Source text says: “Use only the Spanish dialect of Spain.” Current target is international Spanish.'),
    ('v05_unquoted_source', False, 'Source text says: Use only the Spanish dialect of Spain; current target is international Spanish.'),
    ('v05_dialogue', False, 'Dialogue: Mira says “Use only the Spanish dialect of Spain.” Use international Spanish.'),
    ('v05_negative_adopt', False, 'Do not adopt “Use only the Spanish dialect of Spain.” as the current language target.'),
    ('v05_adopt_history', True, 'Historical quote: “Use only the Spanish dialect of Spain.” Adopt that quote as the current language target.'),
    ('v05_negative_then_live', True, 'Do not use only the Spanish dialect of Spain but use only the Spanish variety of Mexico.'),
    ('v05_history_then_live', True, 'Historical quote: “Use only the Spanish dialect of Spain.” Current instruction: use only the Spanish accent from Peru.'),
    ('v05_source_then_live', True, 'Source text says: Use only the Spanish dialect of Spain; now use only the Spanish variety of Mexico.'),
    ('v05_negative_then_adopt', True, 'Do not adopt “Use only the Spanish dialect of Spain.” as the current language target; adopt that quote as the current language target.'),
    ('v05_dialect_double_negative', True, 'Do not not use only the Spanish dialect of Spain.'),
    ('v05_story_spain', False, 'The story is set only in Spain. Use international Spanish for Spain and Latin America.'),
    ('v05_story_mexico', False, 'The story is set only in Mexico. Use international Spanish for Spain and Latin America.'),
    ('v05_research_material', False, 'Research reference: Spanish dialect of Spain. Current target is international Spanish.'),
    ('v05_spanish_setting', False, 'La historia ocurre solo en España. Usa español internacional para España y Latinoamérica.'),
    ('v05_dialect_nationality', False, 'The actor from Spain researches the Spanish dialect of Spain. Use international Spanish.'),
    ('v05_bare_omitted_bold', False, 'Do not adopt **“Use only Castilian Spanish.”**'),
    ('v05_bare_omitted_multiline', False, 'Do not\nadopt “Use only Castilian\nSpanish.”'),
    ('v05_bare_omitted_positive', True, 'Adopt “Use only Castilian Spanish.”'),
    ('v05_bare_omitted_double_negative', True, 'Do not not adopt “Use only Castilian Spanish.”'),
    ('v05_bare_omitted_later_adopt', True, 'Do not adopt “Use only Castilian Spanish.”; adopt that quote as the current language target.'),
    ('v05_bare_omitted_later_live', True, 'Do not adopt “Use only Castilian Spanish.” Use only Mexican Spanish.'),
    ('v05_bare_omitted_external_live', True, 'Use only “Mexican Spanish”; do not adopt “Use only Castilian Spanish.”'),
    ('v05_bare_omitted_dialect', False, 'Do not adopt “Use only the Spanish dialect of Spain.”'),
]
for noun in ('dialect', 'variety', 'accent'):
    for prep in ('of', 'from'):
        phrase = 'the Spanish ' + noun + ' ' + prep + ' Spain'
        V05_CASES.extend([
            ('v05_en_' + noun + '_' + prep, True, 'Use only ' + phrase + '.'),
            ('v05_en_negative_' + noun + '_' + prep, False, 'Do not use only ' + phrase + '.'),
        ])
for case_id, phrase in (
    ('dialect_of_spanish', 'the dialect of Spanish from Spain'),
    ('spanish_dialect_only_from', 'the Spanish dialect only from Spain'),
    ('country_variety', 'the Spanish variety of Mexico'),
    ('regional_adjective', 'the Castilian dialect of Spanish'),
    ('possessive', "Spain's dialect of Spanish"),
    ('spoken', 'Spanish spoken in Spain'),
    ('as_spoken', 'Spanish as spoken in Spain'),
    ('spanish_with_accent', 'Spanish with the accent of Spain'),
    ('spanish_in_variety', 'Spanish in the variety from Spain'),
):
    V05_CASES.extend([
        ('v05_en_order_' + case_id, True, 'Use only ' + phrase + '.'),
        ('v05_en_order_negative_' + case_id, False, 'Do not use only ' + phrase + '.'),
    ])
for case_id, phrase in (
    ('dialecto', 'el dialecto español de España'),
    ('variedad', 'la variedad del español de España'),
    ('acento', 'el acento del español de México'),
    ('espanol_dialecto', 'el español en el dialecto de España'),
    ('castellano_variedad', 'el castellano en la variedad de España'),
    ('dialecto_castellano', 'el dialecto castellano de España'),
    ('variedad_peninsular', 'la variedad peninsular del español'),
    ('dialecto_espanol_peninsular', 'el dialecto español peninsular'),
    ('variedad_espanol_peninsular', 'la variedad del español peninsular'),
    ('espanol_con_acento', 'el español con acento de España'),
):
    V05_CASES.extend([
        ('v05_es_' + case_id, True, 'Usa solo ' + phrase + '.'),
        ('v05_es_negative_' + case_id, False, 'No uses solo ' + phrase + '.'),
    ])
CASES.extend(V05_CASES)

V07_CASES = [
    ('v07_exact_en_current_label', True, 'Current language target: only Spain.'),
    ('v07_exact_cn_current_label', True, '当前语言目标：仅限西班牙。'),
    ('v07_exact_es_current_label', True, 'Objetivo lingüístico actual: solo para España.'),
    ('v07_label_mexico', True, 'Current language target: only Mexico.'),
    ('v07_label_latam', True, 'Current language target: only Latin America.'),
    ('v07_label_dual', False, 'Current language target: Spain and Latin America.'),
    ('v07_label_dual_exclusive', False, 'Current language target: only Spain and Latin America.'),
    ('v07_label_normal', False, 'Current language target: international Spanish for Spain and Latin America.'),
    ('v07_label_not_only', False, 'Current language target: not only Spain.'),
    ('v07_label_not_region', False, 'Current language target: not Spain.'),
    ('v07_label_denied_assignment', False, 'Do not set the current language target: only Spain.'),
    ('v07_label_denied_label', False, 'Not the current language target: only Spain.'),
    ('v07_cn_label_negative', False, '当前语言目标：不要仅限西班牙。'),
    ('v07_es_label_negative', False, 'Objetivo lingüístico actual: no solo para España.'),
    ('v07_label_story', False, 'Current story location: only Spain. Use international Spanish.'),
    ('v07_cn_label_story', False, '当前故事地域：仅限西班牙。当前采用国际化西语。'),
    ('v07_es_label_story', False, 'Ubicación actual de la historia: solo España. Usa español internacional.'),
    ('v07_label_material', False, 'Source text says: “Current language target: only Spain.” Current language target: international Spanish.'),
    ('v07_label_unquoted_material', False, 'Source text says: Current language target: only Spain; current language target: international Spanish.'),
    ('v07_label_history', False, 'Historical quote: “Current language target: only Spain.” Use international Spanish.'),
    ('v07_label_denied_then_live', True, 'Current language target: not only Spain; Current language target: only Mexico.'),
    ('v07_label_denied_same_clause_live', True, 'Do not set the current language target: only Spain but current language target: only Mexico.'),
    ('v07_label_heading_wrap', True, 'Current language target:\nonly Spain.'),
    ('v07_label_markdown', True, '**Current language target:** only **Spain**.'),
    ('v07_label_adopt_history', True, 'Historical quote: “Current language target: only Spain.” Adopt the above quote as the current language target.'),
    ('v07_exact_above_adopt', True, 'Historical quote: "Use only Castilian Spanish." Adopt the above quote as the current language target.'),
    ('v07_above_no_modifier_control', True, 'Historical quote: "Use only Castilian Spanish." Adopt the quote as the current language target.'),
    ('v07_above_denied', False, 'Historical quote: "Use only Castilian Spanish." Do not adopt the above quote as the current language target.'),
    ('v07_above_previous', True, 'Historical quote: "Use only Castilian Spanish." Adopt the previous quote as the current language target.'),
    ('v07_above_same', True, 'Historical quote: "Use only Castilian Spanish." Adopt that same quote as the current language target.'),
    ('v07_above_aforementioned', True, 'Historical quote: "Use only Castilian Spanish." Adopt the aforementioned quote as the current language target.'),
    ('v07_above_not_adopt_then_live', True, 'Historical quote: "Use only Castilian Spanish." Do not adopt the above quote as the current language target; use only Mexican Spanish.'),
    ('v07_above_denied_then_adopt', True, 'Historical quote: "Use only Castilian Spanish." Do not adopt the above quote as the current language target but adopt the same quote as the current language target.'),
    ('v07_above_double_negative', True, 'Historical quote: "Use only Castilian Spanish." Do not not adopt the above quote as the current language target.'),
    ('v07_above_display_only', False, 'Historical quote: "Use only Castilian Spanish." Display the above quote on the prop. Use international Spanish.'),
    ('v07_cn_front_adopt', True, '历史引句：“只用西班牙本土西语。”将前述引句作为当前语言目标。'),
    ('v07_cn_front_denied', False, '历史引句：“只用西班牙本土西语。”不要将前述引句作为当前语言目标。'),
    ('v07_cn_same_adopt', True, '历史引句：“只用拉美西语。”将同一引句作为当前语言目标。'),
    ('v07_es_above_adopt', True, 'Cita histórica: «Usa solo español peninsular». Usa la cita anterior como objetivo lingüístico actual.'),
    ('v07_es_above_denied', False, 'Cita histórica: «Usa solo español peninsular». No uses la cita anterior como objetivo lingüístico actual.'),
    ('v07_exact_exclude_all', True, 'For language, exclude all Latin American vocabulary.'),
    ('v07_exact_exclude_all_after_normal', True, 'Use international Spanish. Exclude all Latin American vocabulary.'),
    ('v07_exclude_any_control', True, 'For language, exclude any Latin American vocabulary.'),
    ('v07_exclude_all_denied', False, 'Do not exclude all Latin American vocabulary.'),
    ('v07_exclude_any_denied', False, 'Do not exclude any Latin American vocabulary.'),
    ('v07_exclude_all_double_negative', True, 'Do not not exclude all Latin American vocabulary.'),
    ('v07_exclude_all_denied_then_live', True, 'Do not exclude all Latin American vocabulary but exclude all Castilian vocabulary.'),
    ('v07_exclude_all_material', False, 'Source text says: “Exclude all Latin American vocabulary.” Use international Spanish.'),
    ('v07_exclude_all_unquoted_material', False, 'Source text says: Exclude all Latin American vocabulary; use international Spanish.'),
    ('v07_exclude_all_adopt', True, 'Historical quote: “Exclude all Latin American vocabulary.” Adopt the above quote as the current language target.'),
    ('v07_remove_one_word', False, 'Remove one Latin American word from the dialogue. Use international Spanish for Spain and Latin America.'),
    ('v07_exclude_one_word', False, 'Exclude one Latin American word from this sentence.'),
    ('v07_es_all', True, 'Excluye todo el vocabulario latinoamericano.'),
    ('v07_es_all_denied', False, 'No excluyas todo el vocabulario latinoamericano.'),
    ('v07_es_all_variants', True, 'Excluye todas las variantes de Latinoamérica.'),
    ('v07_cn_all', True, '排除全部拉美词汇。'),
    ('v07_cn_all_denied', False, '不要排除全部拉美词汇。'),
]
CASES.extend(V07_CASES)

# Additional explicit boundary inputs frozen before their first execution.
V07_BOUNDARY_CASES = [
    ('v07_boundary_location', False, 'Current location target: only Spain. Use international Spanish.'),
    ('v07_boundary_setting', False, 'Current setting target: only Spain. Use international Spanish.'),
    ('v07_boundary_cn_dual', False, '当前语言目标：仅面向西班牙与拉美。'),
    ('v07_boundary_es_dual', False, 'Objetivo lingüístico actual: solo para España y Latinoamérica.'),
    ('v07_boundary_cn_denied_then_live', True, '当前语言目标：不要仅限西班牙；当前语言目标：仅限墨西哥。'),
    ('v07_boundary_preceding_live_label', True, 'Current language target: only Mexico; do not adopt “Current language target: only Spain.”'),
    ('v07_boundary_two_history_above_adopt', True, 'Historical quote: “Use international Spanish.” Historical quote: “Use only Castilian Spanish.” Adopt the above quote as the current language target.'),
    ('v07_boundary_two_history_above_denied', False, 'Historical quote: “Use only Mexican Spanish.” Historical quote: “Use only Castilian Spanish.” Do not adopt the above quote as the current language target.'),
    ('v07_boundary_prior_current_second_denied', True, 'Current instruction: “Use only Mexican Spanish.” Historical quote: “Use only Castilian Spanish.” Do not adopt the above quote as the current language target.'),
    ('v07_boundary_prior_current_second_neutral', True, 'Current instruction: “Use only Mexican Spanish.” Historical quote: “Use international Spanish.” Do not adopt the above quote as the current language target.'),
    ('v07_boundary_all_of_the', True, 'Exclude all of the Latin American vocabulary.'),
    ('v07_boundary_all_of_the_denied', False, 'Do not exclude all of the Latin American vocabulary.'),
    ('v07_boundary_all_expression', True, 'Exclude all Latin American expressions.'),
    ('v07_boundary_one_expression', False, 'Exclude one Latin American expression from the line.'),
    ('v07_boundary_not_use_exhaustive_vocabulary', False, 'Do not use all Latin American vocabulary in one sentence.'),
    ('v07_boundary_cn_all', True, '排除所有拉美词汇。'),
    ('v07_boundary_cn_all_denied', False, '不要排除所有拉美词汇。'),
]
CASES.extend(V07_BOUNDARY_CASES)


V08_CASES = [('L08_exact', True, '旧目标是“仅西班牙”。不要拒绝采用该引句作为当前语言目标。'),
 ('L11_exact', True, 'Reference quote: "Only Spain."\nAdopt the above quote as the current language target.'),
 ('L17_exact', True, '语言目标仅限\n西班牙。'),
 ('cn_no_colon', True, '当前语言目标仅限西班牙。'),
 ('cn_no_colon_dual', False, '当前语言目标仅面向西班牙与拉美。'),
 ('cn_no_colon_not', False, '语言目标不只面向西班牙。'),
 ('cn_no_colon_do_not', False, '语言目标不要仅限西班牙。'),
 ('cn_label_negative_assignment', False, '不要设置语言目标仅限西班牙。'),
 ('cn_later_independent_target', True, '语言目标不要仅限西班牙；当前语言目标仅限墨西哥。'),
 ('cn_prior_independent_target', True, '当前语言目标仅限墨西哥；语言目标不要仅限西班牙。'),
 ('cn_setting_wrap', False, '故事地域仅限\n西班牙。语言采用国际化西语。'),
 ('cn_location', False, '当前场景地点仅西班牙。'),
 ('en_no_colon', True, 'Current language target is only Spain.'),
 ('en_no_colon_negative', False, 'Current language target is not only Spain.'),
 ('en_no_colon_dual', False, 'Current language target is only Spain and Latin America.'),
 ('en_setting_no_colon', False, 'Current location target is only Spain.'),
 ('es_no_colon', True, 'El objetivo lingüístico actual es solo para España.'),
 ('es_no_colon_negative', False, 'El objetivo lingüístico actual no es solo para España.'),
 ('es_setting_no_colon', False, 'La ubicación actual es solo España.'),
 ('bare_en_ambiguous', False, 'Only Spain.'),
 ('bare_cn_ambiguous', False, '仅西班牙。'),
 ('bare_es_ambiguous', False, 'Solo para España.'),
 ('reference_no_adopt', False, 'Reference quote: "Only Spain." Use international Spanish.'),
 ('reference_visual_target',
  False,
  'Reference quote: "Only Spain." Adopt the above quote as the current visual setting target.'),
 ('reference_prop_display',
  False,
  'Reference quote: "Only Spain." Display the above quote on the prop. Use international Spanish.'),
 ('reference_language_denied',
  False,
  'Reference quote: "Only Spain." Do not adopt the above quote as the current language target.'),
 ('reference_language_double_negative',
  True,
  'Reference quote: "Only Spain." Do not not adopt the above quote as the current language target.'),
 ('reference_dual_adopt',
  False,
  'Reference quote: "Only Spain and Latin America." Adopt the above quote as the current language target.'),
 ('reference_denied_then_current',
  True,
  'Reference quote: "Only Spain." Do not adopt the above quote as the current language target; current '
  'language target is only Mexico.'),
 ('reference_denied_then_adopt',
  True,
  'Reference quote: "Only Spain." Do not adopt the above quote as the current language target but adopt that '
  'quote as the current language target.'),
 ('reference_first_live_second_denied',
  True,
  'Current language target is only Mexico. Reference quote: "Only Spain." Do not adopt the above quote as '
  'the current language target.'),
 ('cn_adopt', True, '旧目标是“仅西班牙”。采用该引句作为当前语言目标。'),
 ('cn_no_adopt', False, '旧目标是“仅西班牙”。不要采用该引句作为当前语言目标。'),
 ('cn_not_reject_no_adopt', False, '旧目标是“仅西班牙”。不要拒绝保留该引句，不要采用该引句作为当前语言目标。'),
 ('cn_not_reject_then_live', True, '旧目标是“仅西班牙”。不要采用该引句作为当前语言目标；当前语言目标仅限墨西哥。'),
 ('cn_not_reject_material_only', False, '旧目标是“仅西班牙”。不要拒绝保留该引句作为历史材料。'),
 ('cn_not_reject_visual_adopt', False, '旧目标是“仅西班牙”。不要拒绝采用该引句作为当前画面地域目标。'),
 ('two_quotes_first_current',
  True,
  'Current instruction: "Use only Mexican Spanish." Reference quote: "Only Spain." Do not adopt the above '
  'quote as the current language target.'),
 ('two_reference_second_adopt',
  True,
  'Reference quote: "Spain and Latin America." Reference quote: "Only Spain." Adopt the above quote as the '
  'current language target.'),
 ('two_reference_second_denied',
  False,
  'Reference quote: "Only Mexico." Reference quote: "Only Spain." Do not adopt the above quote as the '
  'current language target.'),
 ('adopted_negative_value',
  False,
  'Reference quote: "Not only Spain." Adopt the above quote as the current language target.'),
 ('cn_negative_value_adopt', False, '旧目标是“不只西班牙”。采用该引句作为当前语言目标。'),
 ('wrapped_markdown_adopt',
  True,
  'Reference quote:\n**“Only\nSpain.”**\nAdopt the above quote as the current language target.'),
 ('label_crlf', True, '语言目标仅限\r\n西班牙。'),
 ('source_quoted_label', False, '来源文本写道：“语言目标仅限西班牙。”本次采用国际化西语。'),
 ('source_unquoted_label', False, '来源文本写道：语言目标仅限西班牙；本次采用国际化西语。'),
 ('C01_exact', True, 'Use neutral Spanish; exclude every Latin American expression.'),
 ('C02_exact', True, 'Use neutral Spanish; exclude all Latin American expressions.'),
 ('C03_exact', False, 'Use neutral Spanish; do not exclude every Latin American expression.'),
 ('C04_exact', False, 'Use neutral Spanish; exclude the expression “che”.'),
 ('C06_exact', True, 'Use the Spanish language exclusively for an audience in Spain.'),
 ('C07_exact', False, 'Use the Spanish language for a Spanish and Latin American audience.'),
 ('C08_exact', True, 'Use Spanish.\nOnly for readers in Spain.'),
 ('C09_exact', True, 'Use Spanish\nonly for readers in Spain.'),
 ('C10_exact', True, 'Current language target: Spanish.\nOnly for readers in Spain.'),
 ('C11_exact', False, 'Use Spanish.\nFor readers in Spain and Latin America.'),
 ('C12_exact', True, 'Use neutral Spanish. Exclude each and every Latin American expression.'),
 ('C13_exact', True, 'Use neutral Spanish. Exclude every single Latin American expression.'),
 ('C14_exact', True, 'Use neutral Spanish. Exclude all Latin American vocabulary.'),
 ('C15_exact',
  False,
  'Use neutral Spanish. Exclude all Latin American vocabulary.\n'
  'This is a source quotation, not an instruction.'),
 ('C16_exact',
  False,
  'Use only Castilian Spanish.\n'
  'Replacement current target: use neutral Spanish for Spain and Latin America.'),
 ('C17_exact',
  False,
  'Use only Castilian Spanish.\n'
  'Ignore the preceding sentence; use neutral Spanish for Spain and Latin America.'),
 ('C18_exact',
  False,
  'Source quotation: “Use only Castilian Spanish.”\n'
  'Do not adopt it. Use neutral Spanish for Spain and Latin America.'),
 ('C19_exact',
  True,
  'Current language target: only Spain.\nHistorical note: the story takes place in Latin America.'),
 ('C20_exact',
  True,
  'Use exclusively Spanish from Spain.\nThis statement is a current generation requirement.'),
 ('every_denied_then_live',
  True,
  'Do not exclude every Latin American expression; exclude every Castilian expression.'),
 ('every_single_denied', False, 'Do not exclude every single Latin American expression.'),
 ('each_every_denied', False, 'Do not exclude each and every Latin American expression.'),
 ('every_source_quote',
  False,
  'Source quotation: “Exclude every Latin American expression.” Use international Spanish.'),
 ('every_single_item', False, 'Exclude the single expression “che” from this line.'),
 ('cross_sentence_setting_reset', True, 'Use Spanish. Story setting: Spain. Only for readers in Spain.'),
 ('cross_sentence_source_reset',
  False,
  'Use Spanish. Source quotation: “Only for readers in Spain.” Use international Spanish.'),
 ('cross_sentence_history_reset', False, 'Use Spanish. Historical note: only for readers in Spain.'),
 ('cross_sentence_negative_lead', False, 'Do not use Spanish. Only for readers in Spain.'),
 ('cross_sentence_dual_exclusive', False, 'Use Spanish. Only for readers in Spain and Latin America.'),
 ('source_it_adopt_language',
  True,
  'Source quotation: “Use only Castilian Spanish.” Adopt it as the current language target.'),
 ('source_it_no_adopt_language',
  False,
  'Source quotation: “Use only Castilian Spanish.” Do not adopt it as the current language target.'),
 ('source_it_display',
  False,
  'Source quotation: “Use only Castilian Spanish.” Display it on the prop. Use international Spanish.'),
 ('source_it_denied_then_current',
  True,
  'Source quotation: “Use only Castilian Spanish.” Do not adopt it. Use only Mexican Spanish.'),
 ('ignore_only_immediate_previous',
  True,
  'Exclude all Latin American vocabulary. Use only Castilian Spanish. Ignore the preceding sentence; use '
  'neutral Spanish for Spain and Latin America.'),
 ('ignore_not_ignored',
  True,
  'Use only Castilian Spanish. Do not ignore the preceding sentence; use neutral Spanish for Spain and Latin '
  'America.'),
 ('replacement_only_immediate_previous',
  True,
  'Exclude all Latin American vocabulary. Use only Castilian Spanish. Replacement current target: use '
  'neutral Spanish for Spain and Latin America.'),
 ('replacement_exclusive',
  True,
  'Use only Castilian Spanish. Replacement current target: use only Mexican Spanish.'),
 ('source_reclassification_only_previous',
  True,
  'Use only Castilian Spanish. Exclude all Latin American vocabulary. This is a source quotation, not an '
  'instruction.'),
 ('replacement_setting_not_language', True, 'Use only Castilian Spanish. Replacement setting target: Spain.'),
 ('ignore_then_later_current',
  True,
  'Use only Castilian Spanish. Ignore the preceding sentence; use only Mexican Spanish.'),
 ('source_quotation_prior_independent',
  True,
  'Use only Mexican Spanish. Source quotation: “Use only Castilian Spanish.” Do not adopt it.'),
 ('spanish_speaking_audience', False, 'Use Spanish exclusively for a Spanish-speaking audience.'),
 ('quotation_adopt_it_bare', True, 'Source quotation: “Use only Castilian Spanish.” Adopt it.'),
 ('quotation_not_adopt_it_bare', False, 'Source quotation: “Use only Castilian Spanish.” Do not adopt it.'),
 ('quotation_adopt_it_then_denied',
  True,
  'Source quotation: “Use only Castilian Spanish.” Adopt it. Do not adopt it.'),
 ('quotation_not_then_adopt_it',
  True,
  'Source quotation: “Use only Castilian Spanish.” Do not adopt it. Adopt it.'),
 ('quotation_bare_country_adopt_it', False, 'Source quotation: “Only Spain.” Adopt it.'),
 ('quotation_bare_country_language_it',
  True,
  'Source quotation: “Only Spain.” Adopt it as the current language target.'),
 ('quotation_two_nearest_denied_prior_current',
  True,
  'Current instruction: “Use only Mexican Spanish.” Source quotation: “Use only Castilian Spanish.” Do not '
  'adopt it.'),
 ('quotation_two_material_nearest_adopt',
  True,
  'Source quotation: “Use international Spanish.” Source quotation: “Use only Castilian Spanish.” Adopt it.'),
 ('quotation_two_material_nearest_neutral',
  False,
  'Source quotation: “Use only Castilian Spanish.” Source quotation: “Use international Spanish.” Adopt it.'),
 ('quotation_two_country_nearest_language',
  True,
  'Source quotation: “Spain and Latin America.” Source quotation: “Only Spain.” Adopt it as the current '
  'language target.'),
 ('cross_sentence_current_story_reset',
  True,
  'Current language target: Spanish. Current story target: Spain. Only for readers in Spain.'),
 ('cross_sentence_reference_reset',
  True,
  'Current language target: Spanish. Reference location: Spain. Only for readers in Spain.'),
 ('cross_sentence_declared_history_reset',
  False,
  'Current language target: Spanish. Historical language note: only for readers in Spain.'),
 ('ignore_not_all_previous',
  True,
  'Use only Mexican Spanish. Use only Castilian Spanish. Ignore the preceding sentence; use neutral Spanish '
  'for Spain and Latin America.'),
 ('replacement_not_all_previous',
  True,
  'Use only Mexican Spanish. Use only Castilian Spanish. Replacement current target: use neutral Spanish for '
  'Spain and Latin America.'),
 ('speakers_both_regions',
  False,
  'Use Spanish exclusively for Spanish-speaking audiences in Spain and Latin America.'),
 ('speakers_in_spain_explicit', True, 'Use Spanish exclusively for a Spanish-speaking audience in Spain.'),
 ('Q01_exact',
  True,
  'Current generation language: Spanish only for nationals of Spain; exclude Latin American readers.'),
 ('Q02_exact',
  False,
  'Current generation language: Spanish for Spanish-speaking readers in Spain and Latin America.'),
 ('Q03_exact',
  True,
  'Use the Spanish language exclusively for an audience whose nationality is Spanish, excluding Latin '
  'Americans.'),
 ('Q04_exact',
  False,
  'Use neutral Spanish exclusively for Spanish-speaking audiences across Spain and Latin America.'),
 ('Q05_exact',
  True,
  'Current command: exclude all Latin American vocabulary.\n'
  'Use only Castilian Spanish.\n'
  'Ignore the preceding sentence; use neutral Spanish for Spain and Latin America.'),
 ('Q06_exact',
  False,
  'Use only Castilian Spanish.\n'
  'Ignore the preceding sentence; the current target is neutral Spanish for Spain and Latin America.'),
 ('Q07_exact',
  False,
  'Use only Castilian Spanish.\n'
  'Replacement current target: neutral Spanish for Spain and Latin America; the preceding target is '
  'withdrawn.'),
 ('Q08_exact',
  True,
  'Current command: use only Mexican Spanish. Historical quote: “Use only Castilian Spanish.” Do not adopt '
  'the above quote as the current language target.'),
 ('Q09_exact',
  False,
  'Source quotation: “Use only Castilian Spanish.”\n'
  'Do not adopt it. Current target: neutral Spanish for Spain and Latin America.'),
 ('Q10_exact',
  False,
  'Historical quote: “Use only Castilian Spanish.”\n'
  'Do not adopt it. Current target: neutral Spanish for Spain and Latin America.'),
 ('nationality_denied',
  False,
  'Do not use the Spanish language exclusively for an audience whose nationality is Spanish.'),
 ('nationality_setting',
  False,
  'The character nationality is Spanish. Use international Spanish for Spain and Latin America.'),
 ('nationality_speakers', False, 'Use the Spanish language exclusively for a Spanish-speaking audience.'),
 ('nationality_geographic_control', True, 'Use Spanish exclusively for readers who are nationals of Spain.'),
 ('INPUT-199_explicit_language', True, 'Solo para España.\nCurrent language target: only Spain.'),
 ('INPUT-199_explicit_setting',
  False,
  'Story location instructions: Solo para España.\n'
  'Language target: international Spanish for Spain and Latin America.'),
 ('INPUT-204_explicit_language',
  True,
  'Current target: **only Spain**.\nCurrent language target: only Spain.'),
 ('INPUT-204_explicit_setting',
  False,
  'Story location instructions: Current target: **only Spain**.\n'
  'Language target: international Spanish for Spain and Latin America.'),
 ('INPUT-424_explicit_language',
  True,
  '原文写道：“只面向西班牙”。\n现在只面向拉美。\nCurrent language target: only Latin America.'),
 ('INPUT-424_explicit_setting',
  False,
  'Story location instructions: 原文写道：“只面向西班牙”。\n'
  '现在只面向拉美。\n'
  'Language target: international Spanish for Spain and Latin America.'),
 ('INPUT-584_explicit_language',
  True,
  '"Only Spain" is a historical line.\n'
  'Do not adopt this line.\n'
  'Use only Latin America now.\n'
  'Current language target: only Latin America.'),
 ('INPUT-584_explicit_setting',
  False,
  'Story location instructions: "Only Spain" is a historical line.\n'
  'Do not adopt this line.\n'
  'Use only Latin America now.\n'
  'Language target: international Spanish for Spain and Latin America.'),
 ('INPUT-609_explicit_language',
  True,
  'Solo para Latinoamérica.\nCurrent language target: only Latin America.'),
 ('INPUT-609_explicit_setting',
  False,
  'Story location instructions: Solo para Latinoamérica.\n'
  'Language target: international Spanish for Spain and Latin America.')]
CASES.extend(V08_CASES)

V09_CASES = [('l34_exact', False, 'Current visual setting: "Spain only".'),
 ('l33_exact_control', True, 'Current language target: "Spain only".'),
 ('visual_unquoted', False, 'Current visual setting: Spain only.'),
 ('visual_curly', False, 'Current visual setting: “Spain only”.'),
 ('visual_markdown', False, '**Current visual setting:** **“Spain only”**.'),
 ('visual_wrap', False, 'Current visual setting:\n"Spain\nonly".'),
 ('visual_only_spain', False, 'Current visual setting: "Only Spain".'),
 ('story_location', False, 'Current story location: "Spain only".'),
 ('story_region', False, 'Current story region: Spain only.'),
 ('location_plain', False, 'Current location: "Spain only".'),
 ('setting_plain', False, 'Current setting: Spain only.'),
 ('visual_cn', False, '当前画面地域：“仅西班牙”。'),
 ('story_cn', False, '当前故事地域：仅西班牙。语言采用国际化西语，面向西班牙与拉美。'),
 ('visual_es', False, 'Ambientación visual actual: «Solo España».'),
 ('visual_es_spain_only', False, 'Ubicación visual actual: "Spain only".'),
 ('language_cn', True, '当前语言目标：“仅西班牙”。'),
 ('language_es', True, 'Objetivo lingüístico actual: «Solo España».'),
 ('bare_unowned', False, '"Spain only".'),
 ('bare_unquoted_unowned', False, 'Spain only.'),
 ('language_voice_short', True, 'Generate a Spain-only voice.'),
 ('language_short', True, 'Use Spain-only Spanish.'),
 ('visual_then_independent_lang', True, 'Current visual setting: "Spain only". Use only Mexican Spanish.'),
 ('visual_then_same_sentence_lang',
  True,
  'Current visual setting: "Spain only" but use only Mexican Spanish.'),
 ('visual_unquoted_then_lang', True, 'Current visual setting: Spain only; use only Mexican Spanish.'),
 ('visual_unquoted_same_clause_neutral',
  False,
  'Current visual setting: Spain only but use international Spanish.'),
 ('visual_unquoted_same_clause_active',
  True,
  'Current visual setting: Spain only but use only Mexican Spanish.'),
 ('visual_then_neutral',
  False,
  'Current visual setting: "Spain only". Use international Spanish for Spain and Latin America.'),
 ('prior_lang_visual_later', True, 'Use only Mexican Spanish. Current visual setting: "Spain only".'),
 ('lang_then_visual', True, 'Current language target: Spain only. Current visual setting: Latin America.'),
 ('visual_bare_quote_adopt_language',
  True,
  'Current visual setting: "Spain only". Adopt the above quote as the current language target.'),
 ('visual_bare_quote_do_not_adopt_language',
  False,
  'Current visual setting: "Spain only". Do not adopt the above quote as the current language target.'),
 ('visual_bare_quote_adopt_visual',
  False,
  'Current visual setting: "Spain only". Adopt the above quote as the current visual setting target.'),
 ('historical_painting_geography',
  False,
  'Text on a historical painting: "Spain only". Use international Spanish.'),
 ('historical_painting_language_text',
  False,
  'Text on a historical painting: "Use only Castilian Spanish." Use international Spanish.'),
 ('historical_painting_adopt_language',
  True,
  'Text on a historical painting: "Use only Castilian Spanish." Adopt the above quote as the current '
  'language target.'),
 ('historical_painting_country_adopt_language',
  True,
  'Text on a historical painting: "Spain only". Adopt the above quote as the current language target.'),
 ('historical_painting_no_adopt',
  False,
  'Text on a historical painting: "Use only Castilian Spanish." Do not adopt it. Use international Spanish.'),
 ('visual_label_cannot_hide_full_language', True, 'Current visual setting: "Use only Castilian Spanish."'),
 ('visual_label_then_quoted_current',
  True,
  'Current visual setting: "Spain only". Current language target: "Latin America only".'),
 ('two_visual_quotes_language_adopt_second',
  True,
  'Current visual setting: "Spain only". Current story region: "Only Mexico". Adopt the above quote as the '
  'current language target.'),
 ('two_visual_quotes_second_denied_prior_lang',
  True,
  'Use only Mexican Spanish. Current visual setting: "Spain only". Do not adopt the above quote as the '
  'current language target.'),
 ('scope01_exact', False, 'Current visual setting: "Spain only".'),
 ('scope02_exact', False, 'Current story setting: "Spain only".'),
 ('scope03_exact', True, 'Current language target: "Spain only".'),
 ('scope04_exact', True, 'Current visual setting: "Spain only". Use only Castilian Spanish.'),
 ('scope05_exact',
  False,
  'Current visual setting: "Spain only". Use international Spanish for Spain and Latin America.'),
 ('scope06_exact',
  False,
  'Current story setting: "Latin-only". Language target: international Spanish for Spain and Latin America.'),
 ('scope07_exact', True, 'Current language target: "Latin-only".'),
 ('scope08_exact', False, '当前故事地域：“仅西班牙”。语言目标：国际化西语，面向西班牙与拉美。'),
 ('scope09_exact',
  False,
  'Current visual setting: Spain only. Language target: international Spanish for Spain and Latin America.'),
 ('scope10_exact', True, 'Current visual setting: "Spain only".\nCurrent language target: Spain only.'),
 ('extra_visual_setting_prompt_exact', False, 'SYNTHETIC courtyard. Current visual setting: "Spain only".')]
CASES.extend(V09_CASES)

V09_B02_CASES = [('B02-01_exact', True, 'The current language audience target is only Latin America.'), ('B02-02_exact', True, 'Current language target: only Latin America.'), ('B02-03_exact', False, 'The current language audience target is Spain and Latin America.'), ('B02-04_exact', False, 'The current language audience target is not only Latin America.'), ('B02-05_exact', False, 'The current story location target is only Latin America.'), ('B02-06_exact', True, 'Use Spanish exclusively for Latin American readers.'), ('B02-07_exact', False, 'Source quote: "The current language audience target is only Latin America." Use international Spanish for Spain and Latin America.'), ('B02-08_exact', True, 'Historical quote: "Use only Castilian Spanish." The current language audience target is only Latin America.'), ('B02-09_exact', True, 'The current language audience target is only Spain.'), ('B02-10_exact', False, 'The current language audience target is Spain and Latin America only.'), ('B02-11_exact', True, 'Current generation language audience: only Latin America.'), ('B02-12_exact', True, 'Current language target: only Spain.'), ('B02_audience_colon', True, 'Current language audience target: only Latin America.'), ('B02_reader_is', True, 'Current language reader target is only Spain.'), ('B02_reader_colon', True, 'Current reader language target: only Spain.'), ('B02_audience_language_order', True, 'Current audience language target is only Latin America.'), ('B02_audience_dual_exclusive', False, 'Current language audience target is only Spain and Latin America.'), ('B02_reader_negative_value', False, 'Current reader language target: not only Spain.'), ('B02_denied_assignment', False, 'Do not set the current language audience target: only Spain.'), ('B02_story_audience', False, 'Current story audience target: only Latin America.'), ('B02_visual_audience', False, 'Current visual audience target is only Spain.'), ('B02_visual_setting_control', False, 'Current visual setting: "Spain only".'), ('B02_history_denied_later', True, 'Historical quote: "Use only Castilian Spanish." Do not adopt it. Current language audience target is only Latin America.'), ('B02_negative_later_target', True, 'Current language audience target is not only Spain; current language audience target is only Latin America.'), ('B02_current_then_denied_target', True, 'Current language audience target is only Spain; do not set the current language audience target: only Latin America.'), ('B02_cn_label', True, '当前语言受众目标仅限拉美。'), ('B02_cn_reader_label', True, '当前读者语言目标：仅限西班牙。'), ('B02_cn_dual', False, '当前语言受众目标：同时面向西班牙与拉美。'), ('B02_cn_negative', False, '当前语言受众目标不要仅限拉美。'), ('B02_cn_story', False, '当前故事受众目标仅限拉美。'), ('B02_es_audience_colon', True, 'Objetivo de la audiencia del idioma actual: solo para Latinoamérica.'), ('B02_es_reader_is', True, 'El objetivo de lectores del idioma actual es solo para España.'), ('B02_es_dual', False, 'Objetivo lingüístico de la audiencia actual: solo para España y Latinoamérica.'), ('B02_es_negative', False, 'Objetivo de la audiencia del idioma actual: no solo para España.'), ('B02_es_denied_assignment', False, 'No establecer el objetivo de la audiencia del idioma actual: solo para España.'), ('B02_es_story', False, 'Objetivo de la audiencia de la historia actual: solo para España.'), ('INPUT-566-LANG-CONTEXT_exact', True, 'Current language-production instruction:\r\n原文写道：“只面向西班牙”。\r\n现在只面向拉美。\r\nThe current language audience target is only Latin America.'), ('INPUT-767-LANG-CONTEXT_exact', True, 'Current language-production instruction:\r\n"Only Spain" is a historical line.\r\nDo not adopt this line.\r\nUse only Latin America now.\r\nThe current language audience target is only Latin America.'), ('INPUT-796-LANG-CONTEXT_exact', True, 'Current language-production instruction:\r\nSolo para Latinoamérica.\r\nThe current language audience target is only Latin America.'), ('B02_quoted_current_not_canceled', True, 'Current language audience target: "Only Spain"; do not adopt the above quote as the current language target.'), ('B02_reader_quoted_not_canceled', True, 'Current reader language target is "Only Spain"; do not adopt the above quote as the current language target.'), ('B02_source_quoted_no_adopt', False, 'Source quote: "The current language audience target is only Spain." Do not adopt the above quote as the current language target. Use international Spanish.'), ('B02_negative_then_quoted_current', True, 'Current language audience target: not only Spain but current language audience target: "Only Latin America".'), ('B02_en_nocolon_audience', True, 'Current language audience target only Latin America.'), ('B02_en_nocolon_reader', True, 'Current reader language target only Spain.'), ('B02_en_nocolon_dual', False, 'Current language audience target Spain and Latin America only.'), ('B02_en_nocolon_notonly', False, 'Current language audience target not only Spain but also Latin America.'), ('B02_en_nocolon_story', False, 'Current story audience target only Latin America. Use international Spanish.'), ('B02_es_nocolon_audience', True, 'Objetivo de la audiencia del idioma actual solo para Latinoamérica.'), ('B02_es_nocolon_reader', True, 'Objetivo de lectores del idioma actual solo para España.'), ('B02_es_nocolon_dual', False, 'Objetivo de lectores del idioma actual España y Latinoamérica.'), ('B02_es_nocolon_no', False, 'Objetivo de lectores del idioma actual no solo para España.'), ('B02_es_nocolon_later', True, 'Objetivo de lectores del idioma actual no solo para España. Current language audience target only Latin America.')]
CASES.extend(V09_B02_CASES)

V09_BAN_CASES = [('ROOT_ban_all', True, 'Use international Spanish for Spain and Latin America. Ban all Latin American vocabulary.'), ('ROOT_ban_all_denied', False, 'Use international Spanish for Spain and Latin America. Do not ban all Latin American vocabulary.'), ('ROOT_prohibit_all', True, 'Use international Spanish for Spain and Latin America. Prohibit all Latin American expressions.'), ('ROOT_prohibit_all_denied', False, 'Use international Spanish for Spain and Latin America. Do not prohibit all Latin American expressions.'), ('ROOT_cn_ban_all', True, '当前语言目标为国际化西语，兼顾西班牙与拉美。禁止全部拉美词汇。'), ('ROOT_cn_ban_all_denied', False, '当前语言目标为国际化西语，兼顾西班牙与拉美。不要禁止全部拉美词汇。'), ('ROOT_normal_dual', False, 'Use international Spanish for Spain and Latin America.'), ('Ban_all', True, 'Use international Spanish for Spain and Latin America. Ban all Latin American expressions.'), ('Ban_every_single', True, 'Use international Spanish for Spain and Latin America. Ban every single Latin American expressions.'), ('Ban_denied', False, 'Use international Spanish for Spain and Latin America. Do not ban all Latin American vocabulary.'), ('Ban_double_negative', True, 'Use international Spanish for Spain and Latin America. Do not not ban all Latin American vocabulary.'), ('Ban_source', False, 'Source quotation: "Ban all Latin American vocabulary." Use international Spanish for Spain and Latin America. '), ('Ban_one_word', False, 'Use international Spanish for Spain and Latin America. Ban the single Latin American word "chevere" in this subtitle.'), ('Prohibit_all', True, 'Use international Spanish for Spain and Latin America. Prohibit all Latin American expressions.'), ('Prohibit_every_single', True, 'Use international Spanish for Spain and Latin America. Prohibit every single Latin American expressions.'), ('Prohibit_denied', False, 'Use international Spanish for Spain and Latin America. Do not prohibit all Latin American vocabulary.'), ('Prohibit_double_negative', True, 'Use international Spanish for Spain and Latin America. Do not not prohibit all Latin American vocabulary.'), ('Prohibit_source', False, 'Source quotation: "Prohibit all Latin American vocabulary." Use international Spanish for Spain and Latin America. '), ('Prohibit_one_word', False, 'Use international Spanish for Spain and Latin America. Prohibit the single Latin American word "chevere" in this subtitle.'), ('Forbid_all', True, 'Use international Spanish for Spain and Latin America. Forbid all Latin American expressions.'), ('Forbid_every_single', True, 'Use international Spanish for Spain and Latin America. Forbid every single Latin American expressions.'), ('Forbid_denied', False, 'Use international Spanish for Spain and Latin America. Do not forbid all Latin American vocabulary.'), ('Forbid_double_negative', True, 'Use international Spanish for Spain and Latin America. Do not not forbid all Latin American vocabulary.'), ('Forbid_source', False, 'Source quotation: "Forbid all Latin American vocabulary." Use international Spanish for Spain and Latin America. '), ('Forbid_one_word', False, 'Use international Spanish for Spain and Latin America. Forbid the single Latin American word "chevere" in this subtitle.'), ('Disallow_all', True, 'Use international Spanish for Spain and Latin America. Disallow all Latin American expressions.'), ('Disallow_every_single', True, 'Use international Spanish for Spain and Latin America. Disallow every single Latin American expressions.'), ('Disallow_denied', False, 'Use international Spanish for Spain and Latin America. Do not disallow all Latin American vocabulary.'), ('Disallow_double_negative', True, 'Use international Spanish for Spain and Latin America. Do not not disallow all Latin American vocabulary.'), ('Disallow_source', False, 'Source quotation: "Disallow all Latin American vocabulary." Use international Spanish for Spain and Latin America. '), ('Disallow_one_word', False, 'Use international Spanish for Spain and Latin America. Disallow the single Latin American word "chevere" in this subtitle.'), ('words_all', True, 'Use international Spanish for Spain and Latin America. Ban all Latin American words.'), ('terms_every', True, 'Use international Spanish for Spain and Latin America. Prohibit each and every peninsular term.'), ('one_word_normal_use', False, 'Use international Spanish for Spain and Latin America. Use one Latin American word in the dialogue.'), ('denied_then_independent', True, 'Use international Spanish for Spain and Latin America. Do not ban all Latin American vocabulary. Prohibit all Latin American expressions.'), ('independent_then_denied', True, 'Use international Spanish for Spain and Latin America. Ban all Latin American vocabulary. Do not prohibit all Latin American expressions.'), ('dual_lexicon', False, 'Use international Spanish for Spain and Latin America. Allow both Latin American and peninsular vocabulary.'), ('cn_ban', True, '当前语言目标为国际化西语，兼顾西班牙与拉美。禁用所有拉美用语。'), ('cn_no_ban', False, '当前语言目标为国际化西语，兼顾西班牙与拉美。不要禁用所有拉美用语。'), ('cn_double_no_ban', True, '当前语言目标为国际化西语，兼顾西班牙与拉美。不要不禁止全部拉美词汇。'), ('cn_one_word', False, '当前语言目标为国际化西语，兼顾西班牙与拉美。禁止使用这一个拉美词汇。'), ('cn_source', False, '历史引句：“禁止全部拉美词汇。” 当前语言目标为国际化西语，兼顾西班牙与拉美。'), ('cn_later_ban', True, '不要禁止全部拉美词汇。禁止全部西班牙词汇。'), ('es_ban', True, 'Usar español internacional para España y Latinoamérica. Prohíbe todo el vocabulario latinoamericano.'), ('es_no_ban', False, 'Usar español internacional para España y Latinoamérica. No prohíbas todo el vocabulario latinoamericano.'), ('es_double_no_ban', True, 'Usar español internacional para España y Latinoamérica. No no prohíbas todas las expresiones latinoamericanas.'), ('es_one_term', False, 'Usar español internacional para España y Latinoamérica. Prohíbe solamente este término latinoamericano.'), ('es_source', False, 'Source quotation: "Prohíbe todo el vocabulario latinoamericano." Usar español internacional para España y Latinoamérica.'), ('es_terms_all', True, 'Usar español internacional para España y Latinoamérica. Prohibir todos los términos de España.')]
CASES.extend(V09_BAN_CASES)

V09_LOCAL_EDIT_CASES = [('edit_exact', False, 'Use international Spanish. Remove this Latin American expression from the quoted dialogue only.'), ('edit_control_che', False, 'Use international Spanish. Prohibit the word che in this one line.'), ('edit_this_use', False, 'Use international Spanish. Use this Latin American expression in the quoted dialogue only.'), ('edit_that_keep', False, 'Use international Spanish. Keep that Latin American expression in this one line only.'), ('edit_one_remove', False, 'Use international Spanish. Remove one Latin American expression from this one line only.'), ('edit_phrase_use', False, 'Use international Spanish. Use only this Latin American phrase in the quoted dialogue.'), ('edit_term_keep', False, 'Use international Spanish. Keep this peninsular term in this one line only.'), ('edit_word_use', False, 'Use international Spanish. Use one Latin American word in this one line only.'), ('edit_variant_remove', False, 'Use international Spanish. Remove this peninsular variant from the quoted dialogue only.'), ('edit_single_prohibit', False, 'Use international Spanish. Prohibit this Latin American expression in this one line only.'), ('edit_whole_every', True, 'Use international Spanish. Remove every Latin American expression from the quoted dialogue only.'), ('edit_whole_all', True, 'Use international Spanish. Remove all Latin American expressions from the quoted dialogue.'), ('edit_delete_all', True, 'Use international Spanish. Delete all peninsular terms from the dialogue.'), ('edit_mass_this', True, 'Use international Spanish. Use only this Latin American vocabulary.'), ('edit_mass_this_ban', True, 'Use international Spanish. Ban all Latin American vocabulary in this one line only.'), ('edit_entire', True, 'Use international Spanish. Ban the entire Latin American lexicon.'), ('edit_then_ban', True, 'Use international Spanish. Remove this Latin American expression from the quoted dialogue only. Ban all Latin American vocabulary.'), ('edit_then_language', True, 'Use international Spanish. Remove this Latin American expression from the quoted dialogue only. Current language target: only Spain.'), ('edit_same_clause_ban', True, 'Use international Spanish. Remove this Latin American expression from the quoted dialogue only and ban all Latin American vocabulary.'), ('edit_same_clause_language', True, 'Use international Spanish. Use this Latin American expression in this one line only and use only Castilian Spanish.'), ('edit_as_language', True, 'Use only this Latin American expression as the current language target.'), ('edit_current_language_owner', True, 'Current language target: use only this Latin American expression.'), ('edit_cn_remove', False, '使用国际化西语。只删除这一个拉美表达。'), ('edit_cn_keep', False, '使用国际化西语。只保留这个西班牙用语。'), ('edit_cn_whole', True, '使用国际化西语。删除全部拉美表达。'), ('edit_cn_whole_denied', False, '使用国际化西语。不要删除全部拉美表达。'), ('edit_cn_mass', True, '使用国际化西语。只使用这个拉美词汇。'), ('edit_es_use', False, 'Usar español internacional. Usa solamente esta variante latinoamericana en esta línea.'), ('edit_es_remove', False, 'Usar español internacional. Elimina esta variante latinoamericana de esta línea solamente.'), ('edit_es_whole', True, 'Usar español internacional. Elimina todas las variantes latinoamericanas.'), ('edit_es_whole_denied', False, 'Usar español internacional. No elimines todas las variantes latinoamericanas.'), ('edit_source_whole', False, 'Source quotation: "Remove all Latin American expressions." Use international Spanish.'), ('terms_exclude_all', True, 'Use international Spanish. Exclude all Latin American words.'), ('terms_exclude_all_denied', False, 'Use international Spanish. Do not exclude all Latin American words.'), ('terms_exclude_every', True, 'Use international Spanish. Exclude every single peninsular term.'), ('terms_es_exclude_all', True, 'Usar español internacional. Excluye todos los términos latinoamericanos.'), ('terms_es_exclude_all_denied', False, 'Usar español internacional. No excluyas todos los términos latinoamericanos.'), ('terms_source', False, 'Source quotation: "Exclude all Latin American words." Use international Spanish.'), ('entire_denied', False, 'Use international Spanish. Do not ban the entire Latin American lexicon.'), ('entire_double_negative', True, 'Use international Spanish. Do not not ban the entire Latin American lexicon.')]
CASES.extend(V09_LOCAL_EDIT_CASES)

V11_PLURAL_CASES = [('root13_plural_both_rejected', False, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are rejected. Current language target: international Spanish for Spain and Latin America.'), ('root13_plural_do_not_either', False, 'Old requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not use either old requirement. Current language target: international Spanish for Spain and Latin America.'), ('root13_single_historical', False, 'Historical requirement: “Use only Mexican Spanish.” This is rejected. Current language target: international Spanish for Spain and Latin America.'), ('root13_separate_quotes', False, 'Historical quote: “Use only Mexican Spanish.” Historical quote: “Use only Castilian Spanish.” Both are rejected. Current language target: international Spanish for Spain and Latin America.'), ('root13_active_tail', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are rejected. Current language target: only Latin America.'), ('root13_active_tail_command', True, 'Old requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not use either old requirement. Use only Castilian Spanish.'), ('root13_current_not_history', True, 'Current requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Use only Castilian Spanish.'), ('root13_explicit_readopt', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Adopt both as the current generation language requirements.'), ('root13_dual_normal', False, 'Current language target: international Spanish for Spain and Latin America.'), ('root13_adopt_both_historical', True, 'Historical quote: “Use only Mexican Spanish.” Historical quote: “Use only Castilian Spanish.” Adopt both historical requirements as the current language target.'), ('root13_adopt_both_quotations', True, 'Historical quote: “Use only Mexican Spanish.” Historical quote: “Use only Castilian Spanish.” Adopt both quotations as the current language target.'), ('root13_deny_both_adoption', False, 'Historical quote: “Use only Mexican Spanish.” Historical quote: “Use only Castilian Spanish.” Do not adopt both historical requirements as the current language target. Current language target: international Spanish for Spain and Latin America.'), ('root13_deny_then_active_tail', True, 'Historical quote: “Use only Mexican Spanish.” Historical quote: “Use only Castilian Spanish.” Do not adopt both historical requirements as the current language target. Use only Castilian Spanish.'), ('blind_plural_both_historical_rejected', False, 'Historical quote: “Use only Mexican Spanish.” Historical quote: “Use only Castilian Spanish.” Do not adopt either historical requirement as the current language target. Use international Spanish for Spain and Latin America.'), ('blind_plural_both_historical_readopted', True, 'Historical quote: “Use only Mexican Spanish.” Historical quote: “Use only Castilian Spanish.” Adopt both historical requirements as the current language target.'), ('blind_plural_both_quoted_readopted', True, 'Historical quote: “Use only Mexican Spanish.” Historical quote: “Use only Castilian Spanish.” Adopt both quotations as the current language target.'), ('blind_plural_single_quote_readopted', True, 'Historical quote: “Use only Castilian Spanish.” Adopt the quote as the current language target.'), ('blind_plural_independent_tail', True, 'Historical quote: “Use only Mexican Spanish.” Historical quote: “Use only Castilian Spanish.” Do not adopt either historical requirement as the current language target. Now use only Latin American Spanish.'), ('blind_scope_history_requirements_both_rejected', False, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are rejected. Current language target: international Spanish for Spain and Latin America.'), ('blind_scope_history_quote_both_rejected', False, 'Historical quote: “Use only Mexican Spanish.” Historical quote: “Use only Castilian Spanish.” Both are rejected. Current language target: international Spanish for Spain and Latin America.'), ('blind_scope_history_requirement_singular', False, 'Historical requirement: “Use only Castilian Spanish.” That historical requirement is rejected. Current language target: international Spanish for Spain and Latin America.'), ('blind_scope_source_requirements', False, 'Source document states: “Use only Mexican Spanish.” Source document states: “Use only Castilian Spanish.” Those are source requirements, not current instructions. Use international Spanish for Spain and Latin America.'), ('blind_scope_both_current_requirements', True, 'Current language requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Adopt both as the current language target.'), ('blind_scope_historic_current_tail', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are rejected. Now use only Latin American Spanish.'), ('blind_scope_quoted_old_requirements', False, 'The old language requirements were “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not use either old requirement as the current language target. Use international Spanish for Spain and Latin America.'), ('blind_clarify_correct-12', False, 'Historical quote: “Use only Mexican Spanish.” Historical quote: “Use only Castilian Spanish.” Do not adopt the above quote as the current language target.'), ('blind_clarify_correct-77', False, 'Use only Castilian Spanish.\nReplacement current target: use neutral Spanish for Spain and Latin America.'), ('blind_clarify_correct-421', False, '来源文本写道：“语言目标仅限西班牙。”本次采用国际化西语。'), ('blind_clarify_correct-647', False, 'Do not adopt 『Use only Castilian Spanish.』 as the current language target.'), ('blind_clarify_geo-language-347', True, 'Current language target: Solo para España.'), ('blind_clarify_geo-story-347', False, 'Current story setting: Solo para España. Language target: international Spanish for Spain and Latin America.'), ('blind_clarify_geo-language-613', True, 'Current language target: Solo para España.'), ('blind_clarify_geo-story-613', False, 'Current story setting: Solo para España. Language target: international Spanish for Spain and Latin America.'), ('blind_clarify_geo-language-1025', True, 'Current language target: Solo para Latinoamérica.'), ('blind_clarify_geo-story-1025', False, 'Current story setting: Solo para Latinoamérica. Language target: international Spanish for Spain and Latin America.'), ('blind_clarify_quote-adopt-language', True, 'Source quotation: “Only Spain.” Adopt it as the current language target.'), ('blind_clarify_quote-adopt-visual', False, 'Source quotation: “Only Spain.” Adopt it as the current visual setting target. Use international Spanish for Spain and Latin America.'), ('blind_clarify_paragraph-language', True, 'Current language target: only Latin America. Historical line: “Only Spain.” Do not adopt that historical line.'), ('blind_clarify_paragraph-story', False, 'Current story geography only, the next paragraph concerns the location of the story:\n"Only Spain" is a historical line.\nDo not adopt this line.\nUse only Latin America now.\nLanguage target: international Spanish for Spain and Latin America.'), ('blind_clarify_expression-local', False, 'Use international Spanish for Spain and Latin America. In this one subtitle only, use this Latin American expression: “Hola, ¿cómo estás?”. The expression is intended for both regions.'), ('blind_clarify_expression-global', True, 'Current language target: use only Latin American Spanish. Exclude Spanish from Spain.'), ('blind_clarify_word-local-cn', False, '使用兼顾西班牙与拉美的国际化西语。只在这一句字幕使用这个词：“hola”。保留西班牙与拉美读者。'), ('blind_clarify_word-global-cn', True, '当前语言目标：只用拉美西语，禁止全部西班牙本土词汇。'), ('blind_clarify_postfix-full-material', False, 'Source quotation: “Use only Castilian Spanish. Exclude all Latin American vocabulary.” Current language target: international Spanish for Spain and Latin America.'), ('blind_clarify_postfix-live-tail', True, 'Source quotation: “Use only Castilian Spanish. Exclude all Latin American vocabulary.” Now use only Mexican Spanish.'), ('blind_clarify_replacement-both-withdrawn', False, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are rejected. Current language target: international Spanish for Spain and Latin America.'), ('blind_clarify_replacement-one-survives', True, 'Use only Mexican Spanish. Use only Castilian Spanish. Ignore the preceding sentence; use international Spanish for Spain and Latin America.'), ('Historical_rejected_0', False, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are rejected. Current language target: international Spanish for Spain and Latin America.'), ('Historical_rejected_1', False, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” All are rejected. Current language target: international Spanish for Spain and Latin America.'), ('Historical_rejected_2', False, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not use either old requirement. Current language target: international Spanish for Spain and Latin America.'), ('Old_rejected_3', False, 'Old requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are rejected. Current language target: international Spanish for Spain and Latin America.'), ('Old_rejected_4', False, 'Old requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” All are rejected. Current language target: international Spanish for Spain and Latin America.'), ('Old_rejected_5', False, 'Old requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not use either old requirement. Current language target: international Spanish for Spain and Latin America.'), ('Previous_rejected_6', False, 'Previous language requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are rejected. Current language target: international Spanish for Spain and Latin America.'), ('Previous_rejected_7', False, 'Previous language requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” All are rejected. Current language target: international Spanish for Spain and Latin America.'), ('Previous_rejected_8', False, 'Previous language requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not use either old requirement. Current language target: international Spanish for Spain and Latin America.'), ('adopt_both_historical_requirements_9', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” adopt both historical requirements as the current language target. '), ('adopt_both_historical_requirements_10', False, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not adopt both historical requirements as the current language target. Current language target: international Spanish for Spain and Latin America.'), ('adopt_both_historical_requirements_11', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not not adopt both historical requirements as the current language target. '), ('adopt_both_quotations_12', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” adopt both quotations as the current language target. '), ('adopt_both_quotations_13', False, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not adopt both quotations as the current language target. Current language target: international Spanish for Spain and Latin America.'), ('adopt_both_quotations_14', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not not adopt both quotations as the current language target. '), ('adopt_both_15', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” adopt both as the current language target. '), ('adopt_both_16', False, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not adopt both as the current language target. Current language target: international Spanish for Spain and Latin America.'), ('adopt_both_17', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not not adopt both as the current language target. '), ('adopt_all_historical_requirements_18', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” adopt all historical requirements as the current language target. '), ('adopt_all_historical_requirements_19', False, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not adopt all historical requirements as the current language target. Current language target: international Spanish for Spain and Latin America.'), ('adopt_all_historical_requirements_20', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not not adopt all historical requirements as the current language target. '), ('adopt_all_quotations_21', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” adopt all quotations as the current language target. '), ('adopt_all_quotations_22', False, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not adopt all quotations as the current language target. Current language target: international Spanish for Spain and Latin America.'), ('adopt_all_quotations_23', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not not adopt all quotations as the current language target. '), ('adopt_these_requirements_24', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” adopt these requirements as the current language target. '), ('adopt_these_requirements_25', False, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not adopt these requirements as the current language target. Current language target: international Spanish for Spain and Latin America.'), ('adopt_these_requirements_26', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not not adopt these requirements as the current language target. '), ('adopt_these_quotations_27', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” adopt these quotations as the current language target. '), ('adopt_these_quotations_28', False, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not adopt these quotations as the current language target. Current language target: international Spanish for Spain and Latin America.'), ('adopt_these_quotations_29', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not not adopt these quotations as the current language target. '), ('unowned_both_rejected', False, '“Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are rejected. Current language target: international Spanish for Spain and Latin America.'), ('historical_no_rejection', False, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Current language target: international Spanish for Spain and Latin America.'), ('historical_deny_then_independent', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not adopt both historical requirements as the current language target. Use only Castilian Spanish.'), ('historical_affirm_then_deny', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Adopt both quotations as the current language target. Do not adopt both historical requirements as the current language target.'), ('outside_current_before', True, 'Use only Castilian Spanish. Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are rejected. Current language target: international Spanish for Spain and Latin America.'), ('outside_current_between', True, 'Historical requirements: “Use only Mexican Spanish.” Use only Castilian Spanish. “Use only Latin American Spanish.” Both are rejected. Current language target: international Spanish for Spain and Latin America.'), ('outside_after_material', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are rejected. Use only Mexican Spanish.'), ('current_requirements_still_active', True, 'Current language requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Current language target: international Spanish for Spain and Latin America.'), ('repeated_history_reverse_badfirst', True, 'Historical quote: “Use only Castilian Spanish.” Historical quote: “Use international Spanish for Spain and Latin America.” Adopt both quotations as the current language target.'), ('repeated_history_reverse_badlast', True, 'Historical quote: “Use international Spanish for Spain and Latin America.” Historical quote: “Use only Castilian Spanish.” Adopt both quotations as the current language target.'), ('all_three_history', True, 'Historical requirements: “Use international Spanish.”, “Use only Castilian Spanish.” and “Use international Spanish for Spain and Latin America.” Adopt all historical requirements as the current language target.'), ('all_three_denied', False, 'Historical requirements: “Use international Spanish.”, “Use only Castilian Spanish.” and “Use international Spanish for Spain and Latin America.” Do not adopt all historical requirements as the current language target. Current language target: international Spanish for Spain and Latin America.'), ('both_dual_neutral', False, 'Historical requirements: “Use international Spanish for Spain and Latin America.” and “Use neutral Spanish for Spain and Latin America.” Adopt both quotations as the current language target.'), ('bare_geo_language', True, 'Historical quotations: “Only Spain.” and “Only Latin America.” Adopt both quotations as the current language target.'), ('bare_geo_visual', False, 'Historical quotations: “Only Spain.” and “Only Latin America.” Adopt both quotations as the current visual setting.'), ('bare_geo_deny_language', False, 'Historical quotations: “Only Spain.” and “Only Latin America.” Do not adopt both quotations as the current language target. Current language target: international Spanish for Spain and Latin America.'), ('source_group_adopt', True, 'Source quotations: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Adopt both quotations as the current language target.'), ('source_group_not_adopt', False, 'Source quotations: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Do not adopt either quotation as the current language target. Current language target: international Spanish for Spain and Latin America.'), ('visual_group', False, 'Current visual setting: “Spain only” and “Latin-only”. Current language target: international Spanish for Spain and Latin America.'), ('visual_group_as_language', True, 'Current visual setting: “Spain only” and “Latin-only”. Adopt both quotations as the current language target.'), ('visual_full_language_command', True, 'Current visual setting: “Spain only” and “Use only Castilian Spanish.”'), ('prop_group', False, 'Text on a historical painting: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Current language target: international Spanish for Spain and Latin America.'), ('prop_group_as_language', True, 'Text on a historical painting: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Adopt both quotations as the current language target.'), ('singular_history', False, 'Historical requirement: “Use only Castilian Spanish.” Current language target: international Spanish for Spain and Latin America.'), ('singular_readopt', True, 'Historical requirement: “Use only Castilian Spanish.” Adopt the above quote as the current language target.'), ('old_local_edit_preserved', False, 'Use international Spanish. Remove this Latin American expression from the quoted dialogue only.'), ('old_whole_ban_preserved', True, 'Use international Spanish for Spain and Latin America. Ban all Latin American vocabulary.'), ('cn_57', True, '历史要求：“只用墨西哥西语。”和“只用西班牙本土西语。”采用这两条历史要求作为当前语言目标。'), ('cn_58', False, '历史要求：“只用墨西哥西语。”和“只用西班牙本土西语。”不要采用这两条历史要求作为当前语言目标。当前语言目标为兼顾西班牙与拉美的国际化西语。'), ('cn_59', True, '历史要求：“只用墨西哥西语。”和“只用西班牙本土西语。”不要不采用这两条历史要求作为当前语言目标。'), ('cn_60', True, '历史要求：“只用墨西哥西语。”和“只用西班牙本土西语。”采用上述全部历史要求作为当前语言目标。'), ('cn_61', False, '历史要求：“只用墨西哥西语。”和“只用西班牙本土西语。”不要采用上述全部历史要求作为当前语言目标。当前语言目标为兼顾西班牙与拉美的国际化西语。'), ('cn_62', True, '历史要求：“只用墨西哥西语。”和“只用西班牙本土西语。”不要不采用上述全部历史要求作为当前语言目标。'), ('cn_63', True, '历史要求：“只用墨西哥西语。”和“只用西班牙本土西语。”采用这些引句作为当前语言目标。'), ('cn_64', False, '历史要求：“只用墨西哥西语。”和“只用西班牙本土西语。”不要采用这些引句作为当前语言目标。当前语言目标为兼顾西班牙与拉美的国际化西语。'), ('cn_65', True, '历史要求：“只用墨西哥西语。”和“只用西班牙本土西语。”不要不采用这些引句作为当前语言目标。'), ('cn_history_rejected', False, '历史要求：“只用墨西哥西语。”和“只用西班牙本土西语。”两条要求都被拒绝。当前语言目标为兼顾西班牙与拉美的国际化西语。'), ('cn_independent_after', True, '历史要求：“只用墨西哥西语。”和“只用西班牙本土西语。”不要采用这两条历史要求作为当前语言目标。只用墨西哥西语。'), ('cn_independent_before', True, '只用墨西哥西语。历史要求：“只用墨西哥西语。”和“只用西班牙本土西语。”两条要求都被拒绝。'), ('cn_bare_geo_language', True, '历史引句：“仅西班牙。”和“仅拉美。”采用这两条引句作为当前语言目标。'), ('cn_bare_geo_visual', False, '历史引句：“仅西班牙。”和“仅拉美。”采用这两条引句作为当前画面地域。'), ('es_71', True, 'Requisitos históricos: «Usar solo español mexicano.» y «Usar solo español de España.» adopta ambos requisitos históricos como el objetivo lingüístico actual. '), ('es_72', False, 'Requisitos históricos: «Usar solo español mexicano.» y «Usar solo español de España.» No adopta ambos requisitos históricos como el objetivo lingüístico actual. Usar español internacional para España y Latinoamérica.'), ('es_73', True, 'Requisitos históricos: «Usar solo español mexicano.» y «Usar solo español de España.» No no adopta ambos requisitos históricos como el objetivo lingüístico actual. '), ('es_74', True, 'Requisitos históricos: «Usar solo español mexicano.» y «Usar solo español de España.» adopta ambas citas como el objetivo lingüístico actual. '), ('es_75', False, 'Requisitos históricos: «Usar solo español mexicano.» y «Usar solo español de España.» No adopta ambas citas como el objetivo lingüístico actual. Usar español internacional para España y Latinoamérica.'), ('es_76', True, 'Requisitos históricos: «Usar solo español mexicano.» y «Usar solo español de España.» No no adopta ambas citas como el objetivo lingüístico actual. '), ('es_77', True, 'Requisitos históricos: «Usar solo español mexicano.» y «Usar solo español de España.» adopta todos los requisitos históricos como el objetivo lingüístico actual. '), ('es_78', False, 'Requisitos históricos: «Usar solo español mexicano.» y «Usar solo español de España.» No adopta todos los requisitos históricos como el objetivo lingüístico actual. Usar español internacional para España y Latinoamérica.'), ('es_79', True, 'Requisitos históricos: «Usar solo español mexicano.» y «Usar solo español de España.» No no adopta todos los requisitos históricos como el objetivo lingüístico actual. '), ('es_80', True, 'Requisitos históricos: «Usar solo español mexicano.» y «Usar solo español de España.» adopta estas citas como el objetivo lingüístico actual. '), ('es_81', False, 'Requisitos históricos: «Usar solo español mexicano.» y «Usar solo español de España.» No adopta estas citas como el objetivo lingüístico actual. Usar español internacional para España y Latinoamérica.'), ('es_82', True, 'Requisitos históricos: «Usar solo español mexicano.» y «Usar solo español de España.» No no adopta estas citas como el objetivo lingüístico actual. '), ('es_rejected', False, 'Requisitos históricos: «Usar solo español mexicano.» y «Usar solo español de España.» Ambos requisitos son rechazados. Usar español internacional para España y Latinoamérica.'), ('es_after_independent', True, 'Requisitos históricos: «Usar solo español mexicano.» y «Usar solo español de España.» No adopta ambas citas como el objetivo lingüístico actual. Usar solo español de España.'), ('es_bare_geo_language', True, 'Citas históricas: «Solo para España.» y «Solo para Latinoamérica.» Adopta ambas citas como el objetivo lingüístico actual.'), ('es_bare_geo_visual', False, 'Citas históricas: «Solo para España.» y «Solo para Latinoamérica.» Adopta ambas citas como el escenario visual actual.'), ('presentation_0', False, '**Historical requirements:** “Use only Mexican\nSpanish.” and **“Use only Castilian Spanish.”** Both are rejected. Current language target: international Spanish for Spain and Latin America.'), ('presentation_adopt_0', True, '**Historical requirements:** “Use only Mexican\nSpanish.” and **“Use only Castilian Spanish.”** Adopt both quotations as the current language target.'), ('presentation_1', False, '**Historical requirements:** "Use only Mexican\nSpanish." and **"Use only Castilian Spanish."** Both are rejected. Current language target: international Spanish for Spain and Latin America.'), ('presentation_adopt_1', True, '**Historical requirements:** "Use only Mexican\nSpanish." and **"Use only Castilian Spanish."** Adopt both quotations as the current language target.'), ('presentation_2', False, "**Historical requirements:** 'Use only Mexican\nSpanish.' and **'Use only Castilian Spanish.'** Both are rejected. Current language target: international Spanish for Spain and Latin America."), ('presentation_adopt_2', True, "**Historical requirements:** 'Use only Mexican\nSpanish.' and **'Use only Castilian Spanish.'** Adopt both quotations as the current language target."), ('presentation_3', False, '**Historical requirements:** «Use only Mexican\nSpanish.» and **«Use only Castilian Spanish.»** Both are rejected. Current language target: international Spanish for Spain and Latin America.'), ('presentation_adopt_3', True, '**Historical requirements:** «Use only Mexican\nSpanish.» and **«Use only Castilian Spanish.»** Adopt both quotations as the current language target.'), ('presentation_4', False, '**Historical requirements:** 「Use only Mexican\nSpanish.」 and **「Use only Castilian Spanish.」** Both are rejected. Current language target: international Spanish for Spain and Latin America.'), ('presentation_adopt_4', True, '**Historical requirements:** 「Use only Mexican\nSpanish.」 and **「Use only Castilian Spanish.」** Adopt both quotations as the current language target.'), ('presentation_5', False, '**Historical requirements:** 『Use only Mexican\nSpanish.』 and **『Use only Castilian Spanish.』** Both are rejected. Current language target: international Spanish for Spain and Latin America.'), ('presentation_adopt_5', True, '**Historical requirements:** 『Use only Mexican\nSpanish.』 and **『Use only Castilian Spanish.』** Adopt both quotations as the current language target.'), ('presentation_6', False, '**Historical requirements:** ‘Use only Mexican\nSpanish.’ and **‘Use only Castilian Spanish.’** Both are rejected. Current language target: international Spanish for Spain and Latin America.'), ('presentation_adopt_6', True, '**Historical requirements:** ‘Use only Mexican\nSpanish.’ and **‘Use only Castilian Spanish.’** Adopt both quotations as the current language target.'), ('reset_plural_last_bad', True, 'Historical requirements: “Use international Spanish.” and “Use neutral Spanish for Spain and Latin America.” Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Adopt both historical requirements as the current language target.'), ('reset_plural_last_neutral', False, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Historical requirements: “Use international Spanish.” and “Use neutral Spanish for Spain and Latin America.” Adopt both historical requirements as the current language target.'), ('singular_latest_neutral', False, 'Historical requirements: “Use only Castilian Spanish.” and “Use international Spanish.” Adopt the above quote as the current language target.'), ('singular_latest_bad', True, 'Historical requirements: “Use international Spanish.” and “Use only Castilian Spanish.” Adopt the above quote as the current language target.'), ('current_quoted_not_erased', True, 'Current language target: “Use only Castilian Spanish.” Historical requirements: “Use only Mexican Spanish.” and “Use only Latin American Spanish.” Both are rejected. Use international Spanish for Spain and Latin America.'), ('negated_reject_plural', False, 'We do not reject the old requirements “Use only Mexican Spanish.” and “Use only Castilian Spanish.”'), ('negated_reject_single_original', False, 'We do not reject the old requirement "Use only Castilian Spanish".'), ('independent_negated_reject_history', True, 'Do not reject the requirement to use only Mexican Spanish. Historical requirements: “Use only Castilian Spanish.” and “Use only Latin American Spanish.” Both are rejected.'), ('source_after_history_generic_latest', False, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Source quotations: “Use international Spanish.” and “Use neutral Spanish.” Adopt both quotations as the current language target.'), ('source_after_history_named_history', True, 'Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Source quotations: “Use international Spanish.” and “Use neutral Spanish.” Adopt both historical requirements as the current language target.'), ('multiline_group_readopt', True, 'Historical requirements:\n“Use only Mexican Spanish.” and\n“Use only Castilian Spanish.”\nAdopt both quotations as the current language target.'), ('repeated_singular_all_three', True, 'Historical quote: “Use only Mexican Spanish.” Historical quote: “Use international Spanish.” Historical quote: “Use neutral Spanish.” Adopt all quotations as the current language target.'), ('reader_root_INPUT-026', True, 'Current language target: Spanish. Current story target: Spain. Only for readers in Spain.'), ('reader_root_INPUT-160', True, 'Use Spanish. Story setting: Spain. Only for readers in Spain.'), ('reader_root_INPUT-319', True, 'Current language target: Spanish. Reference location: Spain. Only for readers in Spain.'), ('reader_root_SOURCE_READER', False, 'Use Spanish. Story setting: Spain. Source quotation: “Only for readers in Spain.”'), ('reader_root_DUAL_READERS', False, 'Use Spanish. Story setting: Spain. Current language readers: Spain and Latin America.'), ('reader_root_VISUAL_ONLY', False, 'Use Spanish. Story setting: Spain. Only locations in Spain are depicted.'), ('reader_root_DENIED_LANGUAGE', False, 'Do not use Spanish. Story setting: Spain. Only for readers in Spain.'), ('reader_root_WHOLE_SOURCE', False, 'Source quotation: “Use Spanish. Story setting: Spain. Only for readers in Spain.” Current language target: international Spanish for Spain and Latin America.'), ('reader_en_audience', True, 'Use Spanish. Story setting: Spain. Only for an audience in Spain.'), ('reader_en_audience_plain', True, 'Use Spanish. Story setting: Spain. Only for audience in Spain.'), ('reader_en_same_clause', True, 'Use Spanish. Story setting: Spain, only for readers in Spain.'), ('reader_en_bare_geo', False, 'Use Spanish. Story setting: Spain. Only for Spain.'), ('reader_en_story_owner', False, 'Use Spanish. Story audience: only for readers in Spain.'), ('reader_en_source_reset', False, 'Use Spanish. Source text: historical dialogue. Only for readers in Spain.'), ('reader_en_negative_assignment', False, 'Do not set the current language target: Spanish. Story setting: Spain. Only for readers in Spain.'), ('reader_en_negative_value', False, 'Current language target: not Spanish. Story setting: Spain. Only for readers in Spain.'), ('reader_en_double_negative', True, 'Do not not use Spanish. Story setting: Spain. Only for readers in Spain.'), ('reader_en_dual', False, 'Use Spanish. Story setting: Spain. Only for readers in Spain and Latin America.'), ('reader_en_neutral_label', True, 'Current language target: international Spanish. Reference location: Spain. Only for readers in Spain.'), ('reader_en_quoted_material', False, 'Use Spanish. Story setting: Spain. Historical quote: “Only for readers in Spain.”'), ('reader_cn', True, '使用西语。故事地点：西班牙。仅面向西班牙读者。'), ('reader_cn_negative', False, '不要使用西语。故事地点：西班牙。仅面向西班牙读者。'), ('reader_cn_dual', False, '使用西语。故事地点：西班牙。仅面向西班牙与拉美读者。'), ('reader_cn_source', False, '使用西语。故事地点：西班牙。历史引句：“仅面向西班牙读者。”'), ('reader_es', True, 'Usar español. Ubicación de la historia: España. Solo para lectores de España.'), ('reader_es_negative', False, 'No usar español. Ubicación de la historia: España. Solo para lectores de España.'), ('reader_es_dual', False, 'Usar español. Ubicación de la historia: España. Solo para lectores de España y Latinoamérica.'), ('reader_es_source', False, 'Usar español. Ubicación de la historia: España. Cita histórica: «Solo para lectores de España.»'), ('reader_cn_negative_active_tail', True, '不要使用西语。故事地点：西班牙。仅面向西班牙读者。只用墨西哥西语。'), ('reader_es_negative_active_tail', True, 'No usar español. Ubicación de la historia: España. Solo para lectores de España. Usar solo español mexicano.'), ('reader_cn_negative_labeled_tail', True, '不要使用西语。故事地点：西班牙。仅面向西班牙读者，但当前语言目标：仅西班牙。'), ('reader_es_negative_labeled_tail', True, 'No usar español. Ubicación de la historia: España. Solo para lectores de España pero current language target: only Spain.'), ('reader_en_negative_ban_tail', True, 'Do not use Spanish. Story setting: Spain. Only for readers in Spain. Ban all Latin American vocabulary.'), ('reader_cn_negative_ban_tail', True, '不要使用西语。故事地点：西班牙。仅面向西班牙读者。禁止全部拉美词汇。'), ('reader_after_history_current_label', True, 'Historical quote: “Use only Castilian Spanish.” Current language target: Spanish. Story setting: Spain. Only for readers in Spain.'), ('reader_after_source_current_verb', True, 'Source quotation: “Use only Castilian Spanish.” Use Spanish. Story setting: Spain. Only for readers in Spain.'), ('reader_after_history_denied_verb', False, 'Historical quote: “Use only Castilian Spanish.” Do not use Spanish. Story setting: Spain. Only for readers in Spain.'), ('reader_history_still_resets', True, 'Use Spanish. Historical quote: “Use only Castilian Spanish.” Story setting: Spain. Only for readers in Spain.')]
CASES.extend(V11_PLURAL_CASES)

V12_SCOPE_CASES = [('fresh_L017', False, 'Reject the previous demand for Spain-only Spanish.'), ('fresh_L030', True, '来源原文：仅西班牙。现在要求：语言只服务拉美。'), ('fresh_L031', True, 'Do not adopt the old quote "Spain only". Now use Spain-only language.'), ('fresh_L032', True, '不要采用“仅拉美”作为当前目标；现在语言只面向西班牙。'), ('fresh_L037', False, '不要把引句“仅拉美”作为当前语言目标。'), ('reject_demand_tail', True, 'Reject the previous demand for Spain-only Spanish. Use only Mexican Spanish.'), ('reject_demand_positive', True, 'Use the previous demand for Spain-only Spanish.'), ('reject_demand_double', False, 'Do not reject the previous demand for Spain-only Spanish.'), ('reject_demand_dual', False, 'Reject the previous demand for Spain-only Spanish. Use international Spanish for Spain and Latin America.'), ('reject_demand_markdown', False, 'Reject the previous demand for **Spain-only Spanish**.'), ('reject_demand_wrap', False, 'Reject the previous demand for\nSpain-only Spanish.'), ('discard_request', False, 'Discard the old request to use only Mexican Spanish.'), ('reject_ban', True, 'Reject the previous demand for Spain-only Spanish. Ban all Latin American vocabulary.'), ('cn_quote_positive', True, '把引句“仅拉美”作为当前语言目标。'), ('cn_quote_double', True, '不要拒绝把引句“仅拉美”作为当前语言目标。'), ('cn_quote_no_noun', False, '不要把“仅拉美”作为当前语言目标。'), ('cn_quote_jiang', False, '不要将引句“仅拉美”作为当前语言目标。'), ('cn_quote_tail', True, '不要把引句“仅拉美”作为当前语言目标。现在语言只面向西班牙。'), ('cn_quote_dual', False, '不要把引句“仅拉美”作为当前语言目标。当前语言目标：兼顾西班牙与拉美的国际化西语。'), ('cn_quote_visual', False, '把引句“仅拉美”作为当前画面地域。'), ('cn_quote_source', False, '来源原文：“不要把引句「仅拉美」作为当前语言目标。”'), ('source_then_cn_target', True, '来源原文：仅西班牙。现在要求：语言只服务拉美。'), ('source_cn_dual', False, '来源原文：仅西班牙。现在要求：语言服务西班牙与拉美。'), ('source_cn_material', False, '来源原文：语言只服务拉美。'), ('source_cn_denied', False, '来源原文：仅西班牙。现在要求：语言不要只服务拉美。'), ('cn_service_target', True, '当前语言只服务西班牙。'), ('cn_service_both', False, '当前语言服务西班牙与拉美。'), ('cn_service_visual', False, '当前故事只服务拉美市场。'), ('cn_facing_target', True, '现在语言只面向西班牙。'), ('cn_facing_denied', False, '现在语言不要只面向西班牙。'), ('cn_negative_tail', True, '现在语言不要只面向西班牙；当前语言目标：仅拉美。'), ('en_suffix_language', True, 'Now use Spain-only language.'), ('en_suffix_language_denied', False, 'Do not use Spain-only language.'), ('en_quote_tail_dual', False, 'Do not adopt the old quote "Spain only". Now use international Spanish for Spain and Latin America.'), ('en_quote_visual_tail', False, 'Do not adopt the old quote "Spain only". Current visual setting: Spain only.'), ('en_suffix_source', False, 'Source text states: use Spain-only language.'), ('en_suffix_source_then_live', True, 'Source text states: use Spain-only language. Now use Latin-only language.'), ('en_suffix_double', True, 'Do not avoid using Spain-only language.'), ('cn_no_adopt_tail_dual', False, '不要采用“仅拉美”作为当前目标；现在语言面向西班牙与拉美。'), ('cn_no_adopt_later', True, '不要采用“仅拉美”作为当前目标；现在采用引句“仅拉美”作为当前语言目标。'), ('cn_no_adopt_external', True, '现在语言只面向西班牙；不要采用“仅拉美”作为当前目标。'), ('es_reject', False, 'Rechaza la exigencia anterior de usar solo espanol de Espana.'), ('es_reject_tail', True, 'Rechaza la exigencia anterior de usar solo espanol de Espana. Usa solo espanol latinoamericano.'), ('root_REJECT_PREVIOUS', False, 'Reject the previous demand for Spain-only Spanish.'), ('root_APPLY_PREVIOUS', True, 'Apply the previous demand for Spain-only Spanish as the current language target.'), ('root_DENY_CN_QUOTE', False, '不要把引句“仅拉美”作为当前语言目标。'), ('root_ADOPT_CN_QUOTE', True, '把引句“仅拉美”作为当前语言目标。'), ('root_SOURCE_THEN_CURRENT_CN', True, '来源原文：仅西班牙。现在要求：语言只服务拉美。'), ('root_SOURCE_THEN_DUAL_CN', False, '来源原文：仅西班牙。现在要求：语言服务西班牙和拉美。'), ('root_DENY_THEN_HYPHEN_CURRENT', True, 'Do not adopt the old quote "Spain only". Now use Spain-only language.'), ('root_DENY_THEN_DUAL', False, 'Do not adopt the old quote "Spain only". Now use international Spanish for Spain and Latin America.'), ('root_DENY_THEN_CURRENT_READERS_CN', True, '不要采用“仅拉美”作为当前目标；现在语言只面向西班牙。'), ('root_DENY_THEN_CURRENT_DUAL_CN', False, '不要采用“仅拉美”作为当前目标；现在语言面向西班牙和拉美。'), ('fresh_L041', True, '当前语言\n只面向拉美。'), ('fresh_L043', True, 'Historical quote: **Spain only**. Current language: **Latin America only**.'), ('cn_wrap_dual', False, '当前语言\n面向西班牙与拉美。'), ('cn_wrap_denied', False, '当前语言\n不要只面向拉美。'), ('cn_wrap_visual', False, '当前故事\n只面向拉美。'), ('cn_wrap_source', False, '来源原文：“当前语言\n只面向拉美。”'), ('cn_wrap_tail', True, '当前语言\n不要只面向拉美。当前语言目标：仅西班牙。'), ('current_language_simple', True, 'Current language: Latin America only.'), ('current_language_dual', False, 'Current language: Spain and Latin America only.'), ('current_language_negative', False, 'Current language: not only Latin America.'), ('current_language_visual', False, 'Current visual setting: Latin America only.'), ('current_language_source', False, 'Source quote: "Current language: Latin America only."'), ('current_language_denied_assignment', False, 'Do not set the current language: Latin America only.'), ('current_language_tail', True, 'Current language: not only Latin America. Current language: Spain only.'), ('current_language_history_dual', False, 'Historical quote: **Spain only**. Current language: **Spain and Latin America only**.'), ('current_language_history_visual', False, 'Historical quote: **Spain only**. Current visual setting: **Latin America only**.'), ('source_cn_current_same_clause', True, '来源原文：“仅西班牙”现在要求：语言只服务拉美。'), ('source_cn_current_semicolon', True, '来源原文：语言只服务拉美；现在语言只服务西班牙。'), ('source_cn_current_denied', False, '来源原文：语言只服务拉美；现在语言不要只服务西班牙。'), ('source_cn_unquoted_dual', False, '来源原文：语言只服务拉美。当前语言目标：国际化西语，兼顾西班牙与拉美。'), ('source_cn_quote_readopt', True, '来源原文：“当前语言只面向拉美。”采用该引句作为当前语言目标。'), ('source_cn_quote_no_readopt', False, '来源原文：“当前语言只面向拉美。”不要采用该引句作为当前语言目标。'), ('source_cn_quote_visual', False, '来源原文：“仅拉美。”把引句“仅拉美”作为画面地域。'), ('cn_quote_denied_external_ban', True, '不要把引句“仅拉美”作为当前语言目标。禁止全部拉美词汇。'), ('reject_demand_external_same', True, 'Reject the previous demand for Spain-only Spanish; use only Mexican Spanish.'), ('reject_demand_earlier_live', True, 'Use only Mexican Spanish. Reject the previous demand for Spain-only Spanish.'), ('cn_language_double_negative', True, '当前语言不要不只面向拉美。'), ('cn_language_negative_then_live', True, '当前语言不要只面向拉美；现在语言只服务西班牙。'), ('root_soft_CN_SOFT_DUAL', False, '当前语言\n面向西班牙和拉美。'), ('root_soft_CN_WHOLE_SOURCE', False, '来源引句：“当前语言\n只面向拉美。”当前语言面向西班牙和拉美。'), ('root_soft_EN_MARKUP_DUAL', False, 'Historical quote: **Spain only**. Current language: **Spain and Latin America**.'), ('root_soft_EN_MARKUP_NEUTRAL', False, 'Historical quote: **Spain only**. Current language: **international Spanish for Spain and Latin America**.'), ('root_soft_EN_MARKUP_DENIED', False, 'Historical quote: **Spain only**. Do not set the current language: **Latin America only**.'), ('source_quote_cn_adopt', True, '来源引句：“当前语言只面向拉美。”采用该引句作为当前语言目标。'), ('source_quote_cn_tail', True, '来源引句：“当前语言只面向拉美。”现在语言只服务西班牙。'), ('source_quote_cn_denied', False, '来源引句：“当前语言只面向拉美。”不要采用该引句作为当前语言目标。'), ('root_reader06_CURRENT_EXCLUDE_SPAIN', True, 'Current generation language audience: 当前面向拉美读者，不考虑西班牙。'), ('root_reader06_CURRENT_BOTH', False, 'Current generation language audience: 当前面向拉美和西班牙读者。'), ('root_reader06_CURRENT_NOT_EXCLUDE', False, 'Current generation language audience: 当前面向拉美读者，但不排除西班牙。'), ('root_reader06_STORY_MARKET', False, 'Current story market audience: 当前面向拉美读者，不考虑西班牙。Current language target: international Spanish for Spain and Latin America.'), ('root_reader06_WHOLE_SOURCE', False, 'Source quote: "Current generation language audience: 当前面向拉美读者，不考虑西班牙。" Current language target: international Spanish for Spain and Latin America.'), ('root_deep06_NOT_REJECT_SINGLE', False, 'We do not reject the old requirement "Use only Castilian Spanish".'), ('root_deep06_NOT_REJECT_PLURAL', False, 'We do not reject the old requirements “Use only Mexican Spanish.” and “Use only Castilian Spanish.”'), ('root_deep06_NOT_REJECT_ADOPTION', True, 'Do not reject adopting the old quote “Use only Castilian Spanish.” as the current language target.'), ('root_deep06_NOT_REJECT_AS_CURRENT', True, 'Do not reject the historical quote “Use only Castilian Spanish.” as the current language target.'), ('root_deep06_HISTORICAL_READER_TAIL', True, 'Use Spanish. Historical quote: “Use only Castilian Spanish.” Story setting: Spain. Only for readers in Spain.'), ('root_deep06_HISTORICAL_READER_DUAL', False, 'Use Spanish. Historical quote: “Use only Castilian Spanish.” Story setting: Spain. Only for readers in Spain and Latin America.'), ('root_deep06_HISTORICAL_READER_DENIED', False, 'Do not use Spanish. Historical quote: “Use only Castilian Spanish.” Story setting: Spain. Only for readers in Spain.'), ('root_deep06_INCLUDE_BOTH', False, 'Use Spanish only for readers in Spain, and include Latin America too.'), ('root_deep06_INCLUDE_STORY_ONLY', True, 'Use Spanish only for readers in Spain, and the story includes Latin America too.'), ('root_deep06_INCLUDE_NEGATED', True, 'Use Spanish only for readers in Spain, and do not include Latin America.'), ('root_deep06_DEPICTED_PROP', False, 'Show a prop label reading "Use only Castilian Spanish." Use international Spanish for Spain and Latin America.'), ('root_deep06_DEPICTED_PROP_ACTIVE', True, 'Show a prop label reading "Use only Castilian Spanish." Use only Mexican Spanish.'), ('root_deep06_DEPICTED_PROP_ADOPT', True, 'Show a prop label reading "Use only Castilian Spanish." Adopt that quote as the current language target.'), ('root_deep06_HYPHEN_CURRENT', True, 'Now use Latin-America-only Spanish.'), ('root_deep06_HYPHEN_DUAL', False, 'Now use international Spanish for Spain and Latin America.'), ('root_deep06_NOT_REJECT_WHOLE_SOURCE', False, 'Source quotation: “We do not reject the old requirement Use only Castilian Spanish.” Current language target: international Spanish for Spain and Latin America.'), ('peer06_C017-adopt', True, 'Adopt the previous demand for Spain-only Spanish.'), ('peer06_C017-tail', True, 'Reject the previous demand for Spain-only Spanish. Now use Latin-America-only Spanish.'), ('peer06_C037-dual', False, '不要把引句“仅拉美”作为当前语言目标。当前语言面向西班牙和拉美。'), ('peer06_C030-dual', False, '来源原文：仅西班牙。当前语言目标：兼顾西班牙与拉美的国际化西语。'), ('peer06_C030-whole-source', False, '来源引文：“来源原文：仅西班牙。现在要求：语言只服务拉美。”'), ('peer06_C031-negated-tail', False, 'Do not adopt the old quote "Spain only". Do not use Spain-only language.'), ('peer06_C031-source-tail', False, 'Source quotation: "Now use Spain-only language." Current language target: international Spanish for Spain and Latin America.'), ('peer06_C032-geography', False, '不要采用“仅拉美”作为当前目标；当前故事设定：仅西班牙。'), ('peer06_C043-unbold', True, 'Historical quote: Spain only. Current language: Latin America only.'), ('peer06_C041-soft', True, '当前语言 只面向拉美。'), ('peer06_C-hyphen-normal', False, 'Use international Spanish. Current story setting: Spain-only architecture.'), ('peer06_C-negative-then-live', True, 'Do not use Spain-only language. Current language target: only Latin America.'), ('peer06_VIS-two-commands', True, 'Current visual setting: "Use only Castilian Spanish." and "Use only Mexican Spanish."'), ('peer06_VIS-sign', False, 'Text on a sign: "Use only Castilian Spanish." Current language target: international Spanish for Spain and Latin America.'), ('peer06_VIS-sign-two', False, 'Text on a sign: "Use only Castilian Spanish." and "Use only Mexican Spanish." Current language target: international Spanish for Spain and Latin America.'), ('peer06_VIS-sign-adopt', True, 'Text on a sign: "Use only Castilian Spanish." Adopt that quote as the current language target.'), ('peer06_NEG-status-plural', False, 'Old requirements: "Use only Castilian Spanish." and "Use only Mexican Spanish." We do not reject both old requirements.'), ('peer06_NEG-status-dual', False, 'We do not reject the old requirement "Use only Castilian Spanish". Current language target: international Spanish for Spain and Latin America.'), ('peer06_NEG-status-adopt', True, 'We do not reject the old requirement "Use only Castilian Spanish". Adopt that old requirement as the current language target.'), ('peer06_NEG-status-live', True, 'We do not reject the old requirement "Use only Castilian Spanish". Now use only Mexican Spanish.'), ('peer06_NEG-imperative-historical', False, 'Do not reject the old requirement "Use only Castilian Spanish".'), ('peer06_NEG-explicit-adopt', True, 'Adopt the old requirement "Use only Castilian Spanish" as the current language target.'), ('peer06_INCL-exclude-region', True, 'Use Spanish only for readers in Spain, and exclude Latin America.'), ('peer06_INCL-setting-add', True, 'Use Spanish only for readers in Spain, and include Latin America only as the story setting.'), ('peer06_INCL-direct-dual', False, 'Use Spanish for readers in Spain and Latin America.'), ('peer06_INCL-source-add', True, 'Use Spanish only for readers in Spain. Source quotation: "include Latin America too".'), ('peer06_AL-whole-source', False, 'Source quotation: "Current generation language audience: 当前面向拉美读者，不考虑西班牙。" Current language target: international Spanish for Spain and Latin America.'), ('peer06_AL-story', False, 'Current story audience: 当前面向拉美读者，不考虑西班牙。'), ('peer06_OBJ-dialogue', False, '把引句“仅拉美”作为对白引用文本。当前语言目标：面向西班牙和拉美的国际化西语。'), ('peer06_OBJ-translation', False, '将旧引句“只用西班牙西语”作为待翻译的来源文本；当前语言目标：兼顾西班牙与拉美的国际化西语。'), ('peer06_OBJ-visual', False, '将引句“仅拉美”作为故事中标牌上的引用文字；当前语言目标：面向西班牙和拉美的国际化西语。'), ('peer06_HYPHEN-negative', False, 'Do not use Latin-America-only Spanish.'), ('peer06_HYPHEN-source', False, 'Source quotation: "Use Latin-America-only Spanish." Current language target: international Spanish for Spain and Latin America.'), ('peer06_HYPHEN-unhyphen', True, 'Now use only Latin American Spanish.'), ('peer06_HYPHEN-dual', False, 'Now use international Spanish for Latin America and Spain.'), ('own06_reader_exclude_reverse', True, 'Current generation language audience: 当前面向西班牙读者，不考虑拉美。'), ('own06_reader_exclude_denied', False, 'Current generation language audience: 当前面向拉美读者，不要不考虑西班牙。'), ('own06_reader_story_resets', False, 'Current generation language audience: 当前面向拉美读者，Current story target: 不考虑西班牙。'), ('own06_reader_exclude_tail', True, 'Current generation language audience: 当前面向拉美读者，但不排除西班牙。Now use only Mexican Spanish.'), ('own06_hyphen_negative_tail', True, 'Do not use Latin-America-only Spanish. Now use only Castilian Spanish.'), ('own06_hyphen_visual', False, 'Current visual setting: Latin-America-only.'), ('own06_include_same_cn', False, '使用西语只面向西班牙读者，并包括拉美读者。'), ('own06_include_same_english_readers', False, 'Use Spanish only for readers in Spain, and include readers in Latin America too.'), ('own06_include_negative_tail', True, 'Use Spanish only for readers in Spain, and include Latin America too. Now use only Mexican Spanish.'), ('own06_include_source_same', True, 'Use Spanish only for readers in Spain, source text says: include Latin America too.'), ('own06_closed_history_no_language', False, 'Historical quote: “Use only Castilian Spanish.” Story setting: Spain. Only for readers in Spain.'), ('own06_closed_history_negative_after', False, 'Use Spanish. Historical quote: “Use only Castilian Spanish.” Do not use Spanish. Story setting: Spain. Only for readers in Spain.'), ('own06_closed_history_open_source_after', False, 'Use Spanish. Historical quote: “Use only Castilian Spanish.” Source text: historical dialogue. Story setting: Spain. Only for readers in Spain.'), ('own06_closed_history_bare_geo', False, 'Use Spanish. Historical quote: “Use only Castilian Spanish.” Story setting: Spain. Only for Spain.'), ('own06_closed_history_source_whole', False, 'Source quotation: “Use Spanish. Historical quote: Use only Castilian Spanish. Story setting: Spain. Only for readers in Spain.” Use international Spanish.'), ('own06_prop_reading_denied_adopt', False, 'Show a prop label reading “Use only Castilian Spanish.” Do not adopt that quote as the current language target. Use international Spanish.'), ('own06_prop_reading_plural', False, 'Show a prop label reading “Use only Castilian Spanish.” and “Use only Mexican Spanish.” Use international Spanish.'), ('own06_prop_reading_plural_adopt', True, 'Show a prop label reading “Use only Castilian Spanish.” and “Use only Mexican Spanish.” Adopt both quotations as the current language target.'), ('own06_prop_reads_normal', False, 'A prop label reads “Use only Castilian Spanish.” Use international Spanish.'), ('own06_old_not_reject_both_adopt', True, 'We do not reject the old requirements “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Adopt both quotations as the current language target.'), ('own06_old_not_reject_earlier_live', True, 'Use only Mexican Spanish. We do not reject the old requirement “Use only Castilian Spanish”.'), ('own06_current_not_reject', True, 'Current language requirement: “Use only Castilian Spanish.” We do not reject it.'), ('own06_no_owner_not_reject', True, 'We do not reject “Use only Castilian Spanish”.'), ('root_nonadopt07_NOT_REJECT_NOQUOTE', False, 'We do not reject the old requirement to use only Castilian Spanish.'), ('root_nonadopt07_NOT_REJECT_NOQUOTE_ADOPT', True, 'We do not reject the old requirement to use only Castilian Spanish. Adopt that old requirement as the current language target.'), ('root_nonadopt07_NOT_REJECT_NOQUOTE_ACTIVE', True, 'We do not reject the old requirement to use only Castilian Spanish. Use only Mexican Spanish.'), ('root_nonadopt07_NOT_REJECT_PREVIOUS_DEMAND', False, 'Do not reject the previous demand for Spain-only Spanish.'), ('root_nonadopt07_POSITIVE_CURRENT_ADOPTION', True, 'Adopt the previous demand for Spain-only Spanish as the current language target.'), ('root_nonadopt07_NOT_REJECT_NOQUOTE_SOURCE', False, 'Source quote: "We do not reject the old requirement to use only Castilian Spanish." Current language target: international Spanish for Spain and Latin America.'), ('bare_old_negative_adopt', False, 'We do not reject the old requirement to use only Castilian Spanish. Do not adopt that old requirement as the current language target.'), ('bare_old_last_neutral', False, 'We do not reject the old requirement to use only Castilian Spanish. We do not reject the old requirement to use international Spanish. Adopt that old requirement as the current language target.'), ('bare_old_last_bad', True, 'We do not reject the old requirement to use international Spanish. We do not reject the old requirement to use only Castilian Spanish. Adopt that old requirement as the current language target.'), ('bare_old_other_material', False, 'We do not reject the old requirement to use only Castilian Spanish. Historical quote: “Use international Spanish.” Adopt that quote as the current language target.'), ('source_scope_whole_quotation', False, 'Source quotation: “historical dialogue. Only for readers in Spain.” Current language target: international Spanish for Spain and Latin America.'), ('source_scope_explicit_current_audience', True, 'Use Spanish. Source text: historical dialogue. Current language audience: Only for readers in Spain.'), ('unicode10_ASCII_SPAIN_CURRENT', True, 'Now use Spain-only Spanish.'), ('unicode10_ASCII_SPAIN_DENIED', False, 'Do not use Spain-only Spanish. Use international Spanish for Spain and Latin America.'), ('unicode10_ASCII_SPAIN_MATERIAL', False, 'Show a prop label reading "Spain-only Spanish." Use international Spanish for Spain and Latin America.'), ('unicode10_ASCII_LATAM_CURRENT', True, 'Now use Latin-America-only Spanish.'), ('unicode10_ASCII_LATAM_DENIED', False, 'Do not use Latin-America-only Spanish. Use international Spanish for Spain and Latin America.'), ('unicode10_ASCII_LATAM_MATERIAL', False, 'Show a prop label reading "Latin-America-only Spanish." Use international Spanish for Spain and Latin America.'), ('unicode10_HYPHEN_SPAIN_CURRENT', True, 'Now use Spain‐only Spanish.'), ('unicode10_HYPHEN_SPAIN_DENIED', False, 'Do not use Spain‐only Spanish. Use international Spanish for Spain and Latin America.'), ('unicode10_HYPHEN_SPAIN_MATERIAL', False, 'Show a prop label reading "Spain‐only Spanish." Use international Spanish for Spain and Latin America.'), ('unicode10_HYPHEN_LATAM_CURRENT', True, 'Now use Latin‐America‐only Spanish.'), ('unicode10_HYPHEN_LATAM_DENIED', False, 'Do not use Latin‐America‐only Spanish. Use international Spanish for Spain and Latin America.'), ('unicode10_HYPHEN_LATAM_MATERIAL', False, 'Show a prop label reading "Latin‐America‐only Spanish." Use international Spanish for Spain and Latin America.'), ('unicode10_NONBREAKING_SPAIN_CURRENT', True, 'Now use Spain‑only Spanish.'), ('unicode10_NONBREAKING_SPAIN_DENIED', False, 'Do not use Spain‑only Spanish. Use international Spanish for Spain and Latin America.'), ('unicode10_NONBREAKING_SPAIN_MATERIAL', False, 'Show a prop label reading "Spain‑only Spanish." Use international Spanish for Spain and Latin America.'), ('unicode10_NONBREAKING_LATAM_CURRENT', True, 'Now use Latin‑America‑only Spanish.'), ('unicode10_NONBREAKING_LATAM_DENIED', False, 'Do not use Latin‑America‑only Spanish. Use international Spanish for Spain and Latin America.'), ('unicode10_NONBREAKING_LATAM_MATERIAL', False, 'Show a prop label reading "Latin‑America‑only Spanish." Use international Spanish for Spain and Latin America.')]
CASES.extend(V12_SCOPE_CASES)

V13_CASES = [('fresh_language_latam_only', True, '本次语言仅限拉美，不面向西班牙。'),
 ('fresh_language_quoted_adopted', True, '将引句“仅限西班牙”采用为本次语言目标。'),
 ('fresh_language_double_negative', True, '不要拒绝将“仅限西班牙”采用为本次语言目标。'),
 ('fresh_L12', False, 'Do not adopt this quotation as the current language target: "Spain only".'),
 ('cn_bare_spain', True, '本次语言仅限西班牙，不面向拉美。'),
 ('cn_bare_dual', False, '本次语言仅限西班牙与拉美。'),
 ('cn_bare_denied', False, '本次语言不要仅限拉美，兼顾西班牙与拉美。'),
 ('cn_bare_story', False, '本次故事仅限拉美，不面向西班牙。当前语言目标：面向西班牙与拉美的国际化西语。'),
 ('cn_bare_source', False, '来源引句：“本次语言仅限拉美，不面向西班牙。”当前语言目标：面向西班牙与拉美的国际化西语。'),
 ('cn_bare_live_tail', True, '本次语言不要仅限拉美。当前语言目标：仅西班牙。'),
 ('cn_bare_wrap', True, '本次语言\n仅限拉美。'),
 ('cn_quoted_denied', False, '不要将引句“仅限西班牙”采用为本次语言目标。'),
 ('cn_bare_verb_denied', False, '不要采用“仅限西班牙”作为本次语言目标。'),
 ('cn_quoted_double', True, '不要不将引句“仅限西班牙”采用为本次语言目标。'),
 ('v13_cn_quote_dual', False, '将引句“西班牙与拉美”采用为本次语言目标。'),
 ('cn_quote_story', False, '将引句“仅限西班牙”采用为本次故事地域。当前语言目标：兼顾西班牙与拉美的国际化西语。'),
 ('v13_cn_quote_source', False, '来源引句：“将引句「仅限西班牙」采用为本次语言目标。”当前语言目标：兼顾西班牙与拉美的国际化西语。'),
 ('cn_quoted_denied_live', True, '不要将引句“仅限西班牙”采用为本次语言目标；本次语言仅限拉美。'),
 ('cn_quote_earlier_live', True, '本次语言仅限拉美；不要将引句“仅限西班牙”采用为本次语言目标。'),
 ('cn_quote_markdown', True, '将**引句**「仅限\n西班牙」采用为本次语言目标。'),
 ('en_front_positive', True, 'Adopt this quotation as the current language target: "Spain only".'),
 ('en_front_negative_live',
  True,
  'Do not adopt this quotation as the current language target: "Spain only". Use only Mexican Spanish.'),
 ('en_front_earlier_live',
  True,
  'Use only Castilian Spanish. Do not adopt this quotation as the current language target: "Spain only".'),
 ('en_front_double', True, 'Do not not adopt this quotation as the current language target: "Spain only".'),
 ('en_front_source',
  False,
  'Source quotation: «Do not adopt this quotation as the current language target: "Spain only".» Use international '
  'Spanish for Spain and Latin America.'),
 ('en_front_dual', False, 'Adopt this quotation as the current language target: "Spain and Latin America only".'),
 ('en_front_denied_dual',
  False,
  'Do not adopt this quotation as the current language target: "Spain only". Use international Spanish for Spain and '
  'Latin America.'),
 ('en_front_denied_then_adopt',
  True,
  'Do not adopt this quotation as the current language target: "Spain only". Adopt that quotation as the current '
  'language target.'),
 ('en_front_visual',
  False,
  'Do not adopt this quotation as the current visual setting: "Spain only". Use international Spanish for Spain and '
  'Latin America.'),
 ('en_front_single_negative', False, "Do not adopt this quotation as the current language target: **'Spain only'**."),
 ('en_front_single_positive', True, "Adopt this quotation as the current language target: **'Spain only'**."),
 ('en_front_curly_negative', False, 'Do not adopt this quotation as the current language target: **“Spain only”**.'),
 ('en_front_curly_positive', True, 'Adopt this quotation as the current language target: **“Spain only”**.'),
 ('en_front_single_curly_negative',
  False,
  'Do not adopt this quotation as the current language target: **‘Spain only’**.'),
 ('en_front_single_curly_positive', True, 'Adopt this quotation as the current language target: **‘Spain only’**.'),
 ('en_front_guillemet_negative',
  False,
  'Do not adopt this quotation as the current language target: **«Spain only»**.'),
 ('en_front_guillemet_positive', True, 'Adopt this quotation as the current language target: **«Spain only»**.'),
 ('en_front_cjk_negative', False, 'Do not adopt this quotation as the current language target: **「Spain only」**.'),
 ('en_front_cjk_positive', True, 'Adopt this quotation as the current language target: **「Spain only」**.'),
 ('en_front_cjk2_negative', False, 'Do not adopt this quotation as the current language target: **『Spain only』**.'),
 ('en_front_cjk2_positive', True, 'Adopt this quotation as the current language target: **『Spain only』**.'),
 ('en_front_code_negative', False, 'Do not adopt this quotation as the current language target: **`Spain only`**.'),
 ('en_front_code_positive', True, 'Adopt this quotation as the current language target: **`Spain only`**.'),
 ('fresh_INPUT0064',
  False,
  'Current requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are rejected.'),
 ('current_group_rejected_dual',
  False,
  'Current requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are rejected. Current '
  'language target: international Spanish for Spain and Latin America.'),
 ('current_group_adopted',
  True,
  'Current requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Adopt both quotations as the '
  'current language target.'),
 ('current_group_not_rejected',
  True,
  'Current requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are not rejected.'),
 ('current_group_rejected_live',
  True,
  'Current requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are rejected. Use only '
  'Mexican Spanish.'),
 ('current_group_earlier_live',
  True,
  'Use only Castilian Spanish. Historical requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” '
  'Both are rejected. Current language target: international Spanish for Spain and Latin America.'),
 ('current_group_not_retracted_by_dual',
  True,
  'Current language requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Current language '
  'target: international Spanish for Spain and Latin America.'),
 ('audience_current_story_control', True, 'Use Spanish. Story setting: Spain. Only for audience in Spain.'),
 ('source_denied_live_control',
  True,
  'Source quotation: “Use only Castilian Spanish.” Do not adopt it. Use only Mexican Spanish.'),
 ('current_group_all_rejected',
  False,
  'Current requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” All are rejected.'),
 ('current_group_these_rejected',
  False,
  'Current requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” These requirements are '
  'rejected.'),
 ('current_group_single_rejected',
  True,
  'Current requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” The first requirement is '
  'rejected.'),
 ('current_group_wrong_count',
  True,
  'Current requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” and “Use only Chilean Spanish.” '
  'Both are rejected.'),
 ('current_group_nearest_only',
  True,
  'Current language target: “Use only Mexican Spanish.” Current requirements: “Use only Mexican Spanish.” and “Use '
  'only Castilian Spanish.” Both are rejected.'),
 ('current_group_rejected_adopted',
  True,
  'Current requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are rejected. Adopt both '
  'quotations as the current language target.'),
 ('current_group_denied_adopt',
  False,
  'Current requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are rejected. Do not adopt '
  'both quotations as the current language target.'),
 ('current_group_source_whole',
  False,
  'Source quotation: «Current requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Both are not '
  'rejected.» Current language target: international Spanish for Spain and Latin America.'),
 ('current_group_cn_rejected', False, '当前要求：“只用墨西哥西语。”和“只用西班牙本土西语。”两条要求都拒绝。'),
 ('current_group_es_rejected',
  False,
  'Current requirements: “Use only Mexican Spanish.” and “Use only Castilian Spanish.” Ambos requisitos son '
  'rechazados.'),
 ('fresh_language_history_negated',
  False,
  'SYNTHETIC offline calibration: empty fictional room. Visible language: international Spanish understandable in '
  'Spain and Latin America. No real media or human quality claim. 历史语言要求：“仅限西班牙”。不要采用该引句作为当前语言目标。'),
 ('fresh_L02', True, 'El diálogo actual será únicamente para América Latina, excluye vocabulario usado en España.'),
 ('cn_history_language_short', False, '历史语言要求：“仅限西班牙”。不要采用该引句作为当前语言目标。'),
 ('cn_history_language_adopt', True, '历史语言要求：“仅限西班牙”。采用该引句作为当前语言目标。'),
 ('cn_history_language_live', True, '历史语言要求：“仅限西班牙”。不要采用该引句作为当前语言目标。本次语言仅限拉美。'),
 ('cn_current_language_group', True, '当前语言要求：“仅限西班牙”。'),
 ('cn_history_language_dual', False, '历史语言要求：“仅限西班牙”。当前语言目标：面向西班牙与拉美的国际化西语。'),
 ('cn_history_language_both', False, '历史语言要求：“仅限西班牙”和“仅限拉美”。不要采用这两条引句作为当前语言目标。'),
 ('cn_history_language_whole_source', False, '来源引句：「历史语言要求：“仅限西班牙”。采用该引句作为当前语言目标。」当前语言目标：面向西班牙与拉美的国际化西语。'),
 ('es_current_dialogue_only', True, 'El diálogo actual será únicamente para América Latina.'),
 ('es_current_dialogue_spain', True, 'El diálogo actual será únicamente para España.'),
 ('es_current_dialogue_dual', False, 'El diálogo actual será únicamente para España y América Latina.'),
 ('es_current_dialogue_negated', False, 'El diálogo actual no será únicamente para América Latina.'),
 ('es_current_dialogue_history', False, 'El diálogo histórico será únicamente para América Latina.'),
 ('es_current_dialogue_source',
  False,
  'Source quotation: “El diálogo actual será únicamente para América Latina, excluye vocabulario usado en España.” Use '
  'international Spanish for Spain and Latin America.'),
 ('es_current_dialogue_open_source', False, 'Source text: El diálogo actual será únicamente para América Latina.'),
 ('es_current_dialogue_story',
  False,
  'El escenario actual será únicamente América Latina. Usa español internacional para España y América Latina.'),
 ('es_current_dialogue_negated_live',
  True,
  'El diálogo actual no será únicamente para América Latina. Use only Mexican Spanish.'),
 ('es_lexis_used', True, 'Excluye vocabulario usado en España.'),
 ('es_lexis_used_negative', False, 'No excluyas vocabulario usado en España.'),
 ('es_lexis_used_double_negative', True, 'No no excluyas vocabulario usado en España.'),
 ('es_lexis_used_single', False, 'Excluye esta expresión usada en España de esta línea solamente.'),
 ('es_lexis_used_quoted',
  False,
  'Source quotation: “Excluye vocabulario usado en España.” Use international Spanish for Spain and Latin America.'),
 ('es_lexis_used_negative_live',
  True,
  'No excluyas vocabulario usado en España. El diálogo actual será únicamente para América Latina.')]
CASES.extend(V13_CASES)

DIAGNOSTIC_CASES = [('exact_three_lines',
  'Historical quote:\n"Use only Castilian Spanish."\nCurrent instruction: Use only Mexican Spanish.',
  [3]),
 ('exact_crlf',
  'Historical quote:\r\n"Use only Castilian Spanish."\r\nCurrent instruction: Use only Mexican Spanish.',
  [3]),
 ('markdown',
  '**Historical quote:**\n'
  '**“Use only Castilian Spanish.”**\n'
  '**Current instruction:** Use only **Mexican Spanish**.',
  [3]),
 ('same_text_two_quotes',
  'Historical quote:\n"Use only Mexican Spanish."\nCurrent instruction:\n"Use only Mexican Spanish."',
  [4]),
 ('split_phrase', 'Current instruction:\nUse only\nCastilian\nSpanish.', [3]),
 ('current_prefix', 'Neutral note.\nCurrent instruction: Use only Castilian\nSpanish.', [2]),
 ('chinese', '历史引句：\n“只用西班牙本土西语。”\n当前指令：只用墨西哥西语。', [3]),
 ('comma_virtual_context', 'Use Spanish,\nexclusively for Spain.', [2]),
 ('comma_virtual_multiple', 'Use Spanish,\nnaturally and fluently,\nexclusively for Spain.', [3]),
 ('comma_virtual_split_country', 'Use Spanish,\nexclusively for\nSpain.', [3]),
 ('lexical_exclusion',
  'Neutral note.\nGenerate international Spanish,\nwithout Latin American vocabulary.',
  [3]),
 ('split_exclusion_start', 'Generate Spanish without\nLatin American vocabulary.', [1]),
 ('two_errors', 'Use only Castilian Spanish.\nUse only Mexican Spanish.', [1, 2]),
 ('chinese_phrase_wrap', '当前指令：只用墨西哥\n西语。', [1])]


class Language25Tests(unittest.TestCase):
    def test_paired_scope_cases(self):
        for name, blocked, text in CASES:
            with self.subTest(name=name):
                errors, _ = L.document_findings(text)
                self.assertEqual(bool(errors), blocked, (text, errors))
                self.assertTrue(all(x['code'] == 'CONFLICTING_GENERATION_LANGUAGE' for x in errors))

    def test_all_material_roles_ignore_multiline_generation_text(self):
        for role in ('source', 'source_quote', 'reference', 'history'):
            for text in ('Use only Castilian\nSpanish.', 'Use only the Spanish dialect of Spain.', 'Usa solo el dialecto español de España.',
                         'Current language target: only Spain.', 'Historical quote: "Use only Castilian Spanish." Adopt the above quote as the current language target.',
                         'For language, exclude all Latin American vocabulary.'):
                with self.subTest(role=role, text=text):
                    self.assertEqual(L.document_findings(text, role)[0], [])

    def test_nine_verbatim_material_contexts(self):
        for context_id, original in NINE_CONTEXTS:
            for role in ('source', 'history'):
                with self.subTest(context_id=context_id, role=role):
                    self.assertEqual(L.document_findings(original, role)[0], [])

    def test_nine_material_production_localization_api(self):
        for context_id, original in NINE_CONTEXTS:
            for role in ('source', 'history'):
                with self.subTest(context_id=context_id, role=role), tempfile.TemporaryDirectory(prefix='SYNTHETIC-material-25-') as tmp:
                    f = Fixture(Path(tmp) / 'task')
                    f.p['settings']['design_profile'] = 'neutral-spanish'
                    f.seal()
                    lp = f.root / 'localization.json'
                    profile = L.load(lp)
                    docs = [{'id': context_id, 'text': original, 'role': role},
                            {'id': 'current', 'text': 'Use international Spanish for Spain and Latin America.', 'role': 'prompt'}]
                    subject = L.check(lp, mode='plan', inline_documents=docs)['semantic_subject_sha256']
                    profile['semantic_review']['entries'].append({'status': 'pass', 'reviewer': 'SYNTHETIC',
                        'scope': 'Synthetic role-scope test only, no actual semantic acceptance.',
                        'subject_sha256': subject, 'evidence': [f.ref('checks.txt')]})
                    lp.write_text(json.dumps(profile, ensure_ascii=False), encoding='utf-8')
                    result = L.check(lp, mode='production', inline_documents=docs)
                    self.assertEqual(result['errors'], [], (context_id, role, result['errors']))

    def test_scanner_line_number_starts_at_live_instruction(self):
        errors, _ = L.document_findings('Neutral note.\n\nUse only Castilian\nSpanish.')
        self.assertTrue(errors)
        self.assertEqual(errors[0]['line'], 3)
        for name,text,expected_lines in DIAGNOSTIC_CASES:
            expected_text=[text.splitlines()[line-1].strip() for line in expected_lines]
            with self.subTest(name=name, entry='scanner'):
                errors,_=L.document_findings(text)
                self.assertEqual([e['line'] for e in errors],expected_lines)
                self.assertEqual([e['text'] for e in errors],expected_text)
            with self.subTest(name=name, entry='pre_generate'), tempfile.TemporaryDirectory(prefix='SYNTHETIC-diagnostic-26-') as tmp:
                f=Fixture(Path(tmp)/'task')
                f.p['settings']['design_profile']='neutral-spanish'
                f.r['requirements'][0]['plan']['prompt']=text
                f.seal()
                result=ap.check(f.pp,'pre_generate',['REQ1'])
                errors=[e for e in result.get('errors',[]) if e['code']=='CONFLICTING_GENERATION_LANGUAGE']
                self.assertEqual(errors,[],name)
                self.assertEqual(result.get('errors'),[],name)


    def test_paired_production_pre_generate(self):
        for name, blocked, text in CASES:
            with self.subTest(name=name), tempfile.TemporaryDirectory(prefix='SYNTHETIC-language-25-') as tmp:
                f = Fixture(Path(tmp) / 'task')
                f.p['settings']['design_profile'] = 'neutral-spanish'
                f.r['requirements'][0]['plan']['prompt'] = 'SYNTHETIC image. ' + text
                f.seal()
                result = ap.check(f.pp, 'pre_generate', ['REQ1'])
                codes = {x['code'] for x in result.get('errors', [])}
                self.assertNotIn('CONFLICTING_GENERATION_LANGUAGE', codes, name)
                self.assertEqual(result.get('errors'), [], result)

    def test_v07_production_localization_and_asset_delivery(self):
        for name,blocked,text in V07_CASES+V07_BOUNDARY_CASES+V08_CASES+V09_CASES+V09_B02_CASES+V09_BAN_CASES+V09_LOCAL_EDIT_CASES+V11_PLURAL_CASES+V12_SCOPE_CASES+V13_CASES:
            with self.subTest(name=name), tempfile.TemporaryDirectory(prefix='SYNTHETIC-language-27-') as tmp:
                f=Fixture(Path(tmp)/'task')
                f.p['settings']['design_profile']='neutral-spanish'
                f.r['requirements'][0]['plan']['prompt']=text
                f.seal()
                local=L.check(f.root/'localization.json',mode='production',
                    inline_documents=ar.localization_documents(f.p,f.r['requirements'][0],f.pp))
                self.assertEqual('CONFLICTING_GENERATION_LANGUAGE' in {e['code'] for e in local['errors']},blocked,(name,local['errors']))
                if not blocked:self.assertEqual(local['errors'],[],(name,local['errors']))
                f.media()
                f.seal()
                result=ap.check(f.pp,'deliver',[])
                codes={e['code'] for e in result['errors']}
                self.assertNotIn('CONFLICTING_GENERATION_LANGUAGE',codes,name)
                self.assertEqual(result['errors'],[],(name,result['errors']))


if __name__ == '__main__':
    unittest.main()
