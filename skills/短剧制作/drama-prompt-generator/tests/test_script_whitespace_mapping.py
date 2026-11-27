"""Sentence detail links require actual source content, not separator overlap."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import fixed_export as fx


def fixture(text='No te fíes. Anoche se emborrachó.', split=11, across_segments=False):
    unit = {'id':'u1','episode':'01','type':'dialogue','speaker':'a','text':text}
    def shot(a,b,performance):
        return {'duration':2,'picture':performance,'speech':[{'unit_id':'u1','start':a,'end':b,
            'voice_id':'v1','performance':performance,'window_start':0,'window_end':2}]}
    first, second = shot(0,split,'告诫'), shot(split,len(text),'叙述昨夜糗事')
    segments = [{'id':'EP01_A','episode':'01','label':'A','shots':[first]}]
    if across_segments: segments.append({'id':'EP01_B','episode':'01','label':'B','shots':[second]})
    else: segments[0]['shots'].append(second)
    return {'story_units':[unit],'segments':segments}


class WhitespaceMappingTests(unittest.TestCase):
    def test_next_shot_separator_does_not_attach_expression_to_previous_sentence(self):
        batch = fixture(split=11)
        first, second = fx.script_rows(batch)
        self.assertEqual(first['text'], 'No te fíes. ')
        self.assertEqual([m['shot'] for m in first['mappings']], [1])
        self.assertEqual([m['performance'] for m in first['mappings']], ['告诫'])
        self.assertEqual([m['shot'] for m in second['mappings']], [2])
        self.assertEqual(second['mappings'][0]['fragment'], 'Anoche se emborrachó.')
        self.assertEqual(first['text']+second['text'], batch['story_units'][0]['text'])

    def test_legal_sentence_boundary_is_not_falsely_reported_as_cross_segment(self):
        batch = fixture(split=11, across_segments=True)
        first, second = fx.script_rows(batch)
        self.assertEqual([m['segment'] for m in first['mappings']], ['EP01_A'])
        self.assertEqual([m['segment'] for m in second['mappings']], ['EP01_B'])
        self.assertEqual(first['pending'], [])
        self.assertEqual(second['pending'], [])

    def test_one_shot_really_spanning_both_sentences_keeps_both_links(self):
        batch = fixture()
        shot = batch['segments'][0]['shots'][0]
        shot['speech'][0]['end'] = len(batch['story_units'][0]['text'])
        batch['segments'][0]['shots'] = [shot]
        rows = fx.script_rows(batch)
        self.assertEqual(len(rows), 2)
        self.assertTrue(all([m['shot'] for m in r['mappings']] == [1] for r in rows))
        self.assertTrue(all(not r['pending'] for r in rows))

    def test_unicode_separator_is_preserved_without_a_spurious_link(self):
        batch = fixture('好。\u3000我来了。', 2)
        first, second = fx.script_rows(batch)
        self.assertEqual(first['text'], '好。\u3000')
        self.assertEqual([m['shot'] for m in first['mappings']], [1])
        self.assertEqual(second['mappings'][0]['fragment'], '我来了。')

    def test_real_missing_or_repeated_nonspace_content_still_pending(self):
        batch = fixture(split=10)
        batch['segments'][0]['shots'][1]['speech'][0]['start'] = 13
        self.assertIn('原句有未对应片段', fx.script_rows(batch)[1]['pending'])
        batch = fixture(split=15)
        batch['segments'][0]['shots'][1]['speech'][0]['start'] = 12
        self.assertIn('同一原文片段被重复安排', fx.script_rows(batch)[1]['pending'])

    def test_nonspace_punctuation_and_fragment_whitespace_are_not_trimmed(self):
        first = fx.script_rows(fixture(split=10))[0]
        self.assertEqual(first['mappings'][1]['fragment'], '. ')
        batch = fixture('  Sí. ', 6)
        batch['segments'][0]['shots'] = batch['segments'][0]['shots'][:1]
        row = fx.script_rows(batch)[0]
        self.assertEqual(row['text'], '  Sí. ')
        self.assertEqual(row['mappings'][0]['fragment'], '  Sí. ')


if __name__ == '__main__': unittest.main()
