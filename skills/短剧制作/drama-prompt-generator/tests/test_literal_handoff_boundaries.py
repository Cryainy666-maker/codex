"""Independent literal regressions; synthetic task/media confer no acceptance."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reference_text
from test_workflow import Fixture, w


class LiteralBoundaries(unittest.TestCase):
    def resolve(self, text):
        def fail(code, value):
            raise ValueError(code + ': ' + value)
        return reference_text.resolve_parts(text, {'Lucía': {'Image1013'}}, ['Lucía'], fail)

    def test_single_quoted_display_without_padding_preserves_original(self):
        text = "Lucía在手机上输入'Confirmo. Lucía Romero Ruiz'。"
        self.assertEqual(self.resolve(text), "Image1013在手机上输入'Confirmo. Lucía Romero Ruiz'。")

    def test_padded_single_quote_and_internal_apostrophe_preserve_original(self):
        for text in ("Lucía在手机上输入 'Confirmo. Lucía Romero Ruiz'。",
                     "Lucía在手机上输入 'L'homme d'Inés connaît Lucía.'。"):
            with self.subTest(text=text):
                self.assertEqual(self.resolve(text), text.replace('Lucía', 'Image1013', 1))

    def test_unquoted_display_cannot_silently_rename_across_line_break(self):
        for text in ('Lucía回复消息：Confirmo. Lucía Romero Ruiz',
                     'Lucía回复消息：Confirmo.\nLucía Romero Ruiz'):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, 'VISUAL_LITERAL_BOUNDARY_REQUIRED'):
                self.resolve(text)

    def test_ordinary_quoted_actor_and_later_actor_are_not_exempt(self):
        self.assertEqual(self.resolve('手机显示“Lucía”。随后拍“Lucía”的面部。'),
                         '手机显示“Lucía”。随后拍“Image1013”的面部。')

    def test_nested_quote_and_internal_apostrophe_are_exact(self):
        text = 'Lucía输入“Dijo: «Lucía». L\'homme d\'Inés”。'
        self.assertEqual(self.resolve(text), text.replace('Lucía', 'Image1013', 1))

    def test_author_placeholder_cannot_pass_as_a_visual_reference(self):
        for token in ('@brooch', '@nico', '@welcome', '@brooch_box', '@ring_chain',
                      '-@brooch', '+@brooch', '@@brooch', '@_actor'):
            with self.subTest(token=token), self.assertRaisesRegex(ValueError, 'UNRESOLVED_VISUAL_PLACEHOLDER'):
                self.resolve('Lucía拿着' + token + '。')

    def test_explicit_formal_at_codes_are_not_unknown_placeholders(self):
        text = 'Lucía朝向@Image1001，右手持@Prop3001，背景为@Scene2001。'
        self.assertEqual(self.resolve(text), text.replace('Lucía', 'Image1013', 1))

    def test_screen_handles_and_email_literal_stay_exact(self):
        text = 'Lucía在手机上输入“@brooch_box y nombre@example.com”。'
        self.assertEqual(self.resolve(text), text.replace('Lucía', 'Image1013', 1))
        self.assertEqual(self.resolve('联系地址 nombre@example.com。'), '联系地址 nombre@example.com。')
        for address in ('nombre+tag@example.com', 'nombre-@example.com', 'uno.dos@example.es'):
            self.assertEqual(self.resolve('联系地址 ' + address), '联系地址 ' + address)

    def test_literal_handle_does_not_hide_later_author_placeholder(self):
        with self.assertRaisesRegex(ValueError, 'UNRESOLVED_VISUAL_PLACEHOLDER'):
            self.resolve('手机显示“@nico”；Lucía拿着@brooch。')

    def test_email_name_collision_is_literal_but_actor_outside_still_resolves(self):
        for address in ('Lucía@example.com', 'Lucía+tag@example.com', 'Luci\u0301a@example.com'):
            text = 'Lucía站在桌边；联系地址 ' + address + '；Lucía抬眼。'
            self.assertEqual(self.resolve(text), 'Image1013站在桌边；联系地址 ' + address + '；Image1013抬眼。')

    def test_brace_author_token_blocks_but_screen_literal_survives(self):
        for token in ('{v}','{ring_chain}','{_actor}'):
            with self.subTest(token=token), self.assertRaisesRegex(ValueError,'UNRESOLVED_VISUAL_PLACEHOLDER'):
                self.resolve('Lucía看向'+token)
        self.assertEqual(self.resolve('Lucía输入“{v}”。'),'Image1013输入“{v}”。')


class HandoffLiteralBoundaries(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='SYNTHETIC-literal-handoff-')
        self.f = Fixture(Path(self.tmp.name) / 'fixture')
        self.f.p['_path'] = str(self.f.pp)
        self.segment = self.f.b['segments'][0]

    def tearDown(self):
        self.tmp.cleanup()

    def incoming(self, end_state):
        self.segment['shots'][0]['continuity']['end_state'] = end_state
        return w.handoff_data(self.f.p, self.f.r, self.f.b, self.segment)['texts'][id(self.segment['shots'][1])]

    def test_literal_unknown_code_and_temporary_alias_are_not_references(self):
        for token in ('Image9999', 'imageA', 'Prop9999', 'Audio9999'):
            with self.subTest(token=token):
                state = 'Inés仍站在门内，屏幕显示“' + token + '”。'
                self.assertEqual(self.incoming(state), '上一镜末态：Image1001仍站在门内，屏幕显示“' + token + '”。')

    def test_nonliteral_unknown_code_still_blocks(self):
        for token in ('Image9999', 'imageA', 'Prop9999', '@Image9999', '@Prop9999'):
            with self.subTest(token=token), self.assertRaisesRegex(w.VisualReferenceError, 'HANDOFF_SOURCE_CODE_UNDEFINED'):
                self.incoming('Inés仍站在门内，' + token + '留在右侧。')

    def test_defined_historical_source_code_still_resolves(self):
        state = 'Image1001仍站在门内，Prop3001留在右手。'
        self.assertEqual(self.incoming(state), '上一镜末态：' + state)

    def test_abbreviated_bound_code_is_refused_in_handoff_render_and_check(self):
        for value in ('Image1001/2各站一侧。','Inés/2各站一侧。'):
            with self.subTest(value=value), self.assertRaisesRegex(w.VisualReferenceError,'VISUAL_REFERENCE_SHORTHAND_REQUIRES_COMPLETE_IDENTITY'):
                self.incoming(value)
        self.segment['shots'][0]['continuity']['end_state']='Inés留在门内。'
        self.segment['shots'][0]['picture']='Image1001/2各站一侧。'
        with self.assertRaisesRegex(w.VisualReferenceError,'VISUAL_REFERENCE_SHORTHAND_REQUIRES_COMPLETE_IDENTITY'):
            w.render_segment(self.f.p,self.f.r,self.f.b,self.segment)
        self.f.save()
        self.assertIn('VISUAL_REFERENCE_SHORTHAND_REQUIRES_COMPLETE_IDENTITY',self.f.errors())

    def test_earlier_literal_does_not_exempt_unknown_reference_after_it(self):
        with self.assertRaisesRegex(w.VisualReferenceError, 'HANDOFF_SOURCE_CODE_UNDEFINED'):
            self.incoming('Inés仍站在门内，屏幕显示“Image9999”；Prop9999留在右侧。')

    def test_actual_source_speech_apostrophes_remain_exact(self):
        source = "L'homme d'Inés dit: «Image9999 y @brooch»."
        first = self.segment['shots'][0]['speech'][0]
        unit = next(u for u in self.f.b['story_units'] if u['id'] == first['unit_id'])
        unit['text'] = source
        first.update(start=0, end=len(source))
        self.segment['shots'][1]['speech'] = []
        text = w.render_segment(self.f.p, self.f.r, self.f.b, self.segment)
        self.assertIn(source, text)
        self.assertEqual(unit['text'], source)

    def test_actual_opening_placeholder_is_rejected_before_copy_text(self):
        for token in ('@nico', '-@brooch', '+@brooch', '@@brooch'):
            self.segment['continuation']['state'] = 'Inés手里拿着' + token + '。'
            with self.subTest(token=token), self.assertRaisesRegex(w.VisualReferenceError, 'UNRESOLVED_VISUAL_PLACEHOLDER'):
                w.render_segment(self.f.p, self.f.r, self.f.b, self.segment)

    def test_previous_end_placeholder_is_rejected_before_next_handoff(self):
        for token in ('@brooch_box', '-@brooch', '+@brooch', '@@brooch'):
            with self.subTest(token=token), self.assertRaisesRegex(w.VisualReferenceError, 'UNRESOLVED_VISUAL_PLACEHOLDER'):
                self.incoming('Inés留在门外，' + token + '合在手里。')

    def test_email_code_and_name_are_not_rebound_in_actual_handoff(self):
        state = 'Inés留在门外，联系地址 Inés@example.com 和 Image9999@example.com。'
        self.assertEqual(self.incoming(state), '上一镜末态：Image1001留在门外，联系地址 Inés@example.com 和 Image9999@example.com。')

    def test_performance_placeholder_blocks_check_and_direct_preview(self):
        for token in ('{v}','@actor','@_actor'):
            self.segment['shots'][0]['speech'][0]['performance']='压低声音向'+token+'试探'
            self.f.save()
            self.assertIn('UNRESOLVED_VISUAL_PLACEHOLDER',self.f.errors())
            self.f.p['_path']=str(self.f.pp)
            with self.assertRaisesRegex(w.VisualReferenceError,'UNRESOLVED_VISUAL_PLACEHOLDER'):
                w.render_segment(self.f.p,self.f.r,self.f.b,self.segment)

    def test_actual_source_braces_remain_exact(self):
        first=self.segment['shots'][0]['speech'][0]
        unit=next(u for u in self.f.b['story_units'] if u['id']==first['unit_id'])
        unit['text']='Escribe {v} y @actor.'
        first.update(start=0,end=len(unit['text']))
        self.segment['shots'][1]['speech']=[]
        self.assertIn(unit['text'],w.render_segment(self.f.p,self.f.r,self.f.b,self.segment))


if __name__ == '__main__':
    unittest.main()
