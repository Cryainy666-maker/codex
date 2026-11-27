"""SYNTHETIC controls for 1.6.1 writing rules: forbidden face words and internal speech-rate check. Not media acceptance."""
import copy
import tempfile
import unittest
from pathlib import Path

from test_workflow import Fixture, w
from production_contract import planned_speech_timing


class PerformanceRuleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='performance-rules-')
        self.root = Path(self.tmp.name)
        self.f = Fixture(self.root / 'fixture')

    def tearDown(self):
        self.tmp.cleanup()

    def report(self):
        self.f.save()
        return w.check(self.f.pp, 'draft')

    def test_forbidden_face_term_is_warned_not_blocking(self):
        shot = self.f.b['segments'][0]['shots'][0]
        shot['picture'] = shot['picture'].rstrip('。') + '，面色惨白。'
        report = self.report()
        warns = [x for x in report['warnings'] if x['code'] == 'FORBIDDEN_FACE_DESCRIPTION']
        self.assertEqual(len(warns), 1, report['warnings'][:10])
        self.assertIn('面色惨白', warns[0]['message'])
        self.assertNotIn('FORBIDDEN_FACE_DESCRIPTION', {x['code'] for x in report['errors']})

    def test_plain_description_has_no_face_warning(self):
        self.assertNotIn('FORBIDDEN_FACE_DESCRIPTION', {x['code'] for x in self.report()['warnings']})

    def test_speech_window_too_short_warns_speech_rate(self):
        shot = self.f.b['segments'][0]['shots'][0]
        speech = shot['speech'][0]
        speech['window_start'] = 0.0
        speech['window_end'] = 0.2
        report = self.report()
        self.assertIn('SPEECH_RATE_SUSPICIOUS', {x['code'] for x in report['warnings']})
        self.assertNotIn('SPEECH_RATE_SUSPICIOUS', {x['code'] for x in report['errors']})

    def test_speech_rate_is_not_rendered_in_prompt(self):
        self.f.save()
        self.f.p['_path'] = str(self.f.pp)
        text = w.render_segment(self.f.p, self.f.r, self.f.b, self.f.b['segments'][0])
        self.assertNotIn('语速自检', text)
        self.assertNotIn('词/秒', text)

    def test_check_keeps_window_order_float_tolerance_and_skips_invalid_window_rate(self):
        shot,speech=self._dialogue_speech()
        seed=copy.deepcopy(speech)
        unit=next(u for u in self.f.b['story_units'] if u['id']==seed['unit_id'])
        split=unit['text'].index(' ')+1
        cases=[('overlap',[(0,1),(.5,.9)],True),('reverse',[(1,2),(0,.5)],True),
            ('adjacent',[(0,1),(1,2)],False),('tail_tolerated',[(0,1),(1,2+.5e-7)],False),
            ('tail_rejected',[(0,1),(1,2+2e-7)],True),
            ('join_tolerated',[(0,1),(1-.5e-7,2)],False),
            ('join_rejected',[(0,1),(1-2e-7,2)],True),
            ('negative',[(-.5e-7,1),(1,2)],True),('zero',[(0,1),(1,1)],True)]
        for label,windows,invalid in cases:
            with self.subTest(label=label):
                shot['speech']=[dict(seed,start=a,end=b,window_start=wa,window_end=wb)
                    for (a,b),(wa,wb) in zip([(0,split),(split,len(unit['text']))],windows)]
                report=self.report()
                bad=[x for x in report['errors'] if x['code']=='SPEECH_WINDOW_INVALID']
                self.assertEqual(bool(bad),invalid,report['errors'])
                if label in ('overlap','reverse'):
                    where=bad[0]['where']
                    self.assertFalse([x for x in report['warnings']
                        if x['code']=='SPEECH_RATE_SUSPICIOUS' and x['where']==where])

    def test_shared_attention_preserves_old_word_han_and_single_word_rules(self):
        timing=planned_speech_timing('“One two three.”',.5)
        self.assertEqual((timing['count'],timing['rate'],timing['unit']),(3,6,'词/秒'))
        self.assertEqual(timing['attention'],{'code':'SPEECH_RATE_SUSPICIOUS',
            'message':'6.00 词/秒（0.50秒内 3 个单位）'})
        self.assertIsNone(planned_speech_timing('Sí.',1.5)['attention'])
        self.assertEqual(planned_speech_timing('你好吗。',1)['count'],3)
        self.assertIsNone(planned_speech_timing('你好吗。',1)['attention'])
        self.assertEqual(planned_speech_timing('Dos palabras.',5)['attention']['code'],'SPEECH_RATE_SUSPICIOUS')
        for span in (0,-1,float('inf'),float('nan'),True):
            with self.subTest(span=span):self.assertIsNone(planned_speech_timing('One two.',span))

    def _dialogue_speech(self):
        units = {u['id']: u for u in self.f.b['story_units']}
        for seg in self.f.b['segments']:
            for shot in seg['shots']:
                for sp in shot.get('speech', []):
                    if units[sp['unit_id']]['type'] in ('dialogue', 'offscreen'):
                        return shot, sp
        self.fail('fixture has no dialogue speech')

    def test_natural_expression_without_dictionary_words_is_not_misreported(self):
        shot, sp = self._dialogue_speech()
        sp['performance'] = '按现场关系自然发声'
        shot['picture'] = shot['picture'].replace('目光', '手').replace('皱眉', '抬手')
        report = self.report()
        codes = {x['code'] for x in report['warnings']}
        self.assertNotIn('DIALOGUE_EMOTION_MISSING', codes)
        self.assertNotIn('MICRO_EXPRESSION_MISSING', codes)

    def test_keywords_do_not_create_a_tool_quality_verdict(self):
        shot, sp = self._dialogue_speech()
        sp['performance'] = '紧张；嘴唇微启后开口，眼神避开对方'
        report = self.report()
        codes = {x['code'] for x in report['warnings']}
        self.assertNotIn('DIALOGUE_EMOTION_MISSING', codes)
        self.assertNotIn('MICRO_EXPRESSION_MISSING', codes)
        self.assertFalse(report['quality_verified_by_tool'])

    def test_forbidden_face_is_error_at_delivery(self):
        shot = self.f.b['segments'][0]['shots'][0]
        shot['picture'] = shot['picture'].rstrip('。') + '，面色惨白。'
        self.f.save()
        report = w.check(self.f.pp, 'delivery')
        self.assertIn('FORBIDDEN_FACE_DESCRIPTION', {x['code'] for x in report['errors']})


if __name__ == '__main__':
    unittest.main()
