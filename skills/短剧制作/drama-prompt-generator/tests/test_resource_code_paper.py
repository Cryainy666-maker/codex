"""Pure reference parsing only: no project, prompt build, fixtures or media."""
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reference_text as refs
import handoff_contract as handoff
from first_draft import _unbound_codes
import prompt_workflow as workflow


class PaperCodeBoundaries(unittest.TestCase):
    def test_paper_sizes_stay_prose(self):
        for series in ('A', 'C'):
            for size in range(1, 11):
                for suffix in ('纸', ' 纸', ' paper', ' papers', ' sheet', ' sheets',
                               ' Paper', ' SHEETS', ' paper在桌上'):
                    value = series + str(size) + suffix
                    with self.subTest(value=value):
                        self.assertEqual(refs.authored_resource_codes(value), [])
                        self.assertEqual(handoff.TOKEN.findall(value), [])
                        self.assertEqual(workflow.CODE.findall(value), [])

    def test_real_and_unknown_codes_beside_paper_are_not_hidden(self):
        value = 'C1拿A4纸，P1落在S1中，A4转身，C99盯着A99；Audio1001'
        self.assertEqual(refs.authored_resource_codes(value),
                         ['C1', 'P1', 'S1', 'A4', 'C99', 'A99', 'Audio1001'])
        self.assertEqual(_unbound_codes(value, {'C1', 'P1', 'S1', 'A4', 'Audio1001'}),
                         {'C99', 'A99'})

    def test_paper_exception_does_not_cover_other_numbers_or_words(self):
        for value, code in (('A11纸', 'A11'), ('A44纸', 'A44'), ('A99纸', 'A99'),
                            ('A100 paper', 'A100'), ('C99 sheets', 'C99'),
                            ('S1纸', 'S1'), ('P1纸', 'P1'), ('A4 paperless', 'A4'),
                            ('A4 sheetmetal', 'A4'), ('C4 paper_code', 'C4')):
            with self.subTest(value=value):
                self.assertEqual(refs.authored_resource_codes(value), [code])
                self.assertEqual(_unbound_codes(value, set()), {code})

    def test_explicit_at_codes_remain_references(self):
        for value, code in (('@A4纸', 'A4'), ('@A4 paper', 'A4'),
                            ('@C4 sheets', 'C4'), ('@C99', 'C99')):
            with self.subTest(value=value):
                self.assertEqual(refs.authored_resource_codes(value), [code])
                self.assertEqual(handoff.TOKEN.findall(value), [code])
                self.assertEqual(_unbound_codes(value, set()), {code})

    def test_bare_animal_code_still_requires_binding(self):
        for value in ('A4', 'A4转身', 'A4（动物）'):
            with self.subTest(value=value):
                self.assertEqual(_unbound_codes(value, set()), {'A4'})
                self.assertEqual(_unbound_codes(value, {'A4'}), set())
        self.assertEqual(_unbound_codes('A4纸，C99站定', set()), {'C99'})

    def test_legacy_audio_and_temporary_codes_keep_their_boundaries(self):
        value = 'Image1001拿A4纸，Scene2001、Prop3001、Audio1001；imageA站定'
        self.assertEqual(refs.authored_resource_codes(value),
                         ['Image1001', 'Scene2001', 'Prop3001', 'Audio1001', 'imageA'])
        self.assertEqual(_unbound_codes(value, {'Image1001', 'Scene2001', 'Prop3001', 'imageA'},
                                        visual_only=True), set())
        self.assertEqual(refs.authored_resource_codes('EP01 XC1 XA4纸 C1_code'), [])

    def test_global_character_scan_uses_the_same_reference_meaning(self):
        self.assertEqual(handoff.global_character_references('C4 paper和A4纸', {'C4', 'A4'}), [])
        self.assertEqual(handoff.global_character_references('C4握A4纸，imageA看向Image1001',
                         {'C4', 'A4', 'imageA', 'Image1001'}), ['C4', 'Image1001', 'imageA'])

    def test_registered_paper_prop_name_is_still_resolved(self):
        def fail(code, value):
            raise ValueError(code + ': ' + value)
        self.assertEqual(refs.resolve_parts('A4纸铺在桌上', {'A4纸': {'P1'}}, ['A4纸'], fail),
                         'P1铺在桌上')

    def test_literal_protection_and_source_bytes_are_unchanged(self):
        value = 'C1读到“A4 C99 @brooch”，A4纸在桌面，C99站定；A4@example.com'
        self.assertEqual(''.join(part for _, part in refs.literal_parts(value)), value)
        self.assertEqual(refs.authored_resource_codes(value), ['C1', 'C99'])
        with self.assertRaises(refs.LiteralBoundaryError):
            refs.authored_resource_codes('纸上印着“A4')

    def test_explicit_plural_actions_remain_codes(self):
        for value in ('C4 papers the wall', 'C4 sheets a bed', 'C4 papers over cracks',
                      'C4 papers his wall', 'C4 SHEETS THESE beds'):
            with self.subTest(value=value):
                self.assertEqual(refs.authored_resource_codes(value), ['C4'])
                self.assertEqual(handoff.TOKEN.findall(value), ['C4'])
                self.assertEqual(workflow.CODE.findall(value), ['C4'])
                self.assertEqual(_unbound_codes(value, set()), {'C4'})
                self.assertEqual(_unbound_codes(value, {'C4'}), set())
                self.assertEqual(handoff.global_character_references(value, {'C4'}), ['C4'])
        for value in ('C4 papers on the table', 'C4 sheets of paper'):
            with self.subTest(value=value):
                self.assertEqual(refs.authored_resource_codes(value), [])
                self.assertEqual(handoff.TOKEN.findall(value), [])

    def test_new_paper_nouns_and_bounded_forms(self):
        for value in ('A4打印纸放在桌上', 'A4 打印纸放在桌上', 'A4-sized paper on the table',
                      'C10-SIZED PAPER在桌上', 'A4纸在桌上'):
            with self.subTest(value=value):
                self.assertEqual(refs.authored_resource_codes(value), [])
                self.assertEqual(handoff.TOKEN.findall(value), [])
                self.assertEqual(workflow.CODE.findall(value), [])
                self.assertEqual(_unbound_codes(value, set()), set())
        for value, code in (('A99打印纸', 'A99'), ('C99-sized paper', 'C99'),
                            ('A4包装纸', 'A4'), ('A4-sized paperwork', 'A4'),
                            ('@A4打印纸', 'A4'), ('@A4-sized paper', 'A4')):
            with self.subTest(value=value):
                self.assertEqual(refs.authored_resource_codes(value), [code])
                self.assertEqual(handoff.TOKEN.findall(value), [code])
                self.assertEqual(_unbound_codes(value, set()), {code})

    def test_new_forms_keep_nearby_codes_and_literals_distinct(self):
        value = 'C4 papers the wall，A4打印纸和A4-sized paper在桌上；C99看向A99'
        self.assertEqual(refs.authored_resource_codes(value), ['C4', 'C99', 'A99'])
        self.assertEqual(_unbound_codes(value, {'C4'}), {'C99', 'A99'})
        self.assertEqual(handoff.global_character_references(value, {'C4', 'C99', 'A4'}),
                         ['C4', 'C99'])
        literal = 'C1读到“C4 papers the wall，A4打印纸”，C4 papers the wall；A4@example.com'
        self.assertEqual(refs.authored_resource_codes(literal), ['C1', 'C4'])
        self.assertEqual(''.join(part for _, part in refs.literal_parts(literal)), literal)

    def test_new_paper_prop_names_are_resolved(self):
        def fail(code, value):
            raise ValueError(code + ': ' + value)
        for name in ('A4打印纸', 'A4-sized paper'):
            with self.subTest(name=name):
                self.assertEqual(refs.resolve_parts(name + '铺在桌上', {name: {'P1'}},
                                                    [name], fail), 'P1铺在桌上')

    def test_c_series_print_actions_are_not_a_series_paper(self):
        for value in ('C4打印纸后起身', 'C4打印纸张后收回手',
                      'C4打印纸后起身，A4打印纸在桌上'):
            with self.subTest(value=value):
                self.assertEqual(refs.authored_resource_codes(value), ['C4'])
                self.assertEqual(handoff.TOKEN.findall(value), ['C4'])
                self.assertEqual(workflow.CODE.findall(value), ['C4'])
                self.assertEqual(_unbound_codes(value, set()), {'C4'})
                self.assertEqual(_unbound_codes(value, {'C4'}), set())
                self.assertEqual(handoff.global_character_references(value, {'C4', 'A4'}), ['C4'])
        for value in ('C4纸', 'C4 paper', 'C4 papers', 'C4 sheet', 'C4 sheets', 'A4打印纸'):
            with self.subTest(value=value):
                self.assertEqual(refs.authored_resource_codes(value), [])
                self.assertEqual(handoff.TOKEN.findall(value), [])
                self.assertEqual(workflow.CODE.findall(value), [])

    def test_paper_does_not_hide_later_placeholder(self):
        errors = []
        refs.check_placeholders('A4纸旁的@brooch', lambda *error: errors.append(error))
        self.assertEqual(errors, [('UNRESOLVED_VISUAL_PLACEHOLDER', '@brooch')])


if __name__ == '__main__':
    unittest.main()
