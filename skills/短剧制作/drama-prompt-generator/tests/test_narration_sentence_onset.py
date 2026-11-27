"""Sentence-onset contract at the author, compiler, checker and export entry points."""
import copy
import html
import json
import re
import unittest

import test_a_presentation_v3 as v3
import test_first_draft as draft
from sentence_projection import project_segment


def adopt(project):
    project['config']['presentation_version'] = 3
    project['speech_presentation_contract'] = v3.presentation.A_STYLE_CONTRACT
    project['narration_cue_contract'] = v3.presentation.NARRATION_CUE_CONTRACT


class SentenceOnsetTests(unittest.TestCase):
    def setUp(self):
        self.case = v3.PresentationV3Integration()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.f, self.seg, self.unit = self.case.f, self.case.seg, self.case.unit
        adopt(self.f.p)

    def lines(self):
        return [line for line in self.case.render().splitlines() if line.startswith('旁白：')]

    def test_vo_once_and_html_handoff_preserve_full_ledger(self):
        self.unit['text'] = 'La puerta "Audio7777"\nnunca se abrió.'
        self.seg['shots'][-1]['speech'][0]['end'] = len(self.unit['text'])
        before = copy.deepcopy(self.f.b)
        text = self.case.render()
        rows = self.lines()
        self.assertEqual(len(rows), 3)
        self.assertRegex(rows[0], r'Audio\d+（压住疑惑，平稳讲述）')
        for line in rows[1:]:
            self.assertIn('延续上一镜旁白，压住疑惑，平稳讲述', line)
            self.assertNotRegex(line, r'Audio\d+|voice[A-Z]|“')
        self.assertIn('在本镜自然收尾', rows[-1])
        self.assertEqual(text.count(self.unit['text']), 1)
        ledger = project_segment(self.f.b, self.seg, project=self.f.p)['rows']
        self.assertEqual([row['text'] for row in ledger], [self.unit['text']])
        self.assertEqual(len(ledger[0]['mappings']), 3)
        self.assertEqual(self.f.b, before)
        v3.w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        self.f.p['_path'] = str(self.f.pp)
        document = v3.fx.compile_export(v3.w, self.f.pp)['00_提示词.html']['text']
        pre = re.search(r'<pre id="prompt-EP01_A" data-narration-binding="sentence-onset/1" data-narration-lines="([^"]*)">(.*?)</pre>', document, re.S)
        self.assertIsNotNone(pre)
        self.assertEqual(json.loads(html.unescape(pre.group(1))),
                         [['start', self.unit['text']], ['continue'], ['continue']])
        self.assertEqual(html.unescape(pre.group(2)), text)

    def test_carry_preserves_authored_end_punctuation(self):
        self.seg['shots'][1]['speech'][0]['performance'] = '条目之间略停。'
        self.assertIn('条目之间略停。保持同一声线', self.lines()[1])

    def test_os_once_keeps_interior_voice_and_plan_table(self):
        self.unit['type'] = 'os'
        route = next(v for v in self.f.r['voice_routes'] if v['id'] == self.seg['shots'][0]['speech'][0]['voice_id'])
        route['modes'] = list(set(route['modes']) | {'os'})
        rows = self.lines()
        self.assertRegex(rows[0], r'Audio\d+（内心OS；')
        for line in rows[1:]:
            self.assertIn('延续上一镜内心独白', line)
            self.assertNotIn('Audio', line)
        table = v3.fx._speech_plan_table(self.f.p, self.f.r, self.f.b, self.seg,
                                         self.f.names)
        self.assertEqual(table.count(self.unit['text']), 1)
        route['modes'] = ['vo']
        with self.assertRaisesRegex(ValueError, 'SPEAKER_OR_MODE_AUDIO_MISMATCH'):
            self.case.render()

    def test_render_check_and_export_block_carry_then_new_at_boundary(self):
        first = 'La puerta se abrió.'
        self.unit['text'] = first + ' Nadie entró.'
        template = self.seg['shots'][0]['speech'][0]
        split = len(first)
        self.seg['shots'][1]['speech'] = [
            dict(template, start=8, end=split, window_start=0, window_end=1.25),
            dict(template, start=split, end=split + 7, window_start=1.25, window_end=2)]
        self.seg['shots'][2]['speech'] = [dict(template, start=split + 7, end=len(self.unit['text']))]
        with self.assertRaisesRegex(ValueError, 'NARRATION_SENTENCE_CUT_REQUIRED') as ctx:
            self.case.render()
        self.assertIn('1.25', str(ctx.exception))
        v3.w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        self.f.p['_path'] = str(self.f.pp)
        report = v3.w.check(self.f.pp, 'plan')
        self.assertIn(('NARRATION_SENTENCE_CUT_REQUIRED', 'EP01_A/shot02'),
                      {(e['code'], e['where']) for e in report['errors']})
        with self.assertRaisesRegex(ValueError, 'NARRATION_SENTENCE_CUT_REQUIRED'):
            v3.fx.compile_export(v3.w, self.f.pp)
        self.seg['shots'][1]['speech'] = [dict(template, start=8, end=split)]
        self.seg['shots'][2]['speech'] = [dict(template, start=split, end=len(self.unit['text']))]
        self.assertEqual([bool(re.search(r'Audio\d+', s)) for s in self.lines()], [True, False, True])

    def test_single_merged_window_crossing_two_source_sentences_rejected(self):
        for source in ['Una puerta. Otra puerta.', '关门。开门。']:
            with self.subTest(source=source):
                self.unit['text'] = source
                self.seg['shots'][0]['speech'][0].update(start=0, end=len(source))
                with self.assertRaisesRegex(ValueError, 'NARRATION_SENTENCE_CUT_REQUIRED'):
                    self.case.render()

    def test_two_independent_units_with_same_audio_cannot_start_in_one_shot(self):
        template = self.seg['shots'][0]['speech'][0]
        second = dict(self.unit, id='second', text='Sigo.')
        self.f.b['story_units'].append(second)
        self.seg['shots'][0]['speech'] = [
            dict(template, window_end=0.7),
            dict(template, unit_id='second', start=0, end=len(second['text']), window_start=0.7)]
        with self.assertRaisesRegex(ValueError, 'NARRATION_SENTENCE_CUT_REQUIRED'):
            self.case.render()

    def test_merged_same_sentence_and_literal_audio_are_preserved(self):
        self.unit['text'] = 'El objeto se llama Audio7777.'
        piece = self.seg['shots'][0]['speech'][0]
        self.seg['shots'][0]['speech'] = [dict(piece, end=4, window_end=0.5),
                                           dict(piece, start=4, end=8, window_start=0.5)]
        self.seg['shots'][2]['speech'][0]['end'] = len(self.unit['text'])
        self.assertIn('“' + self.unit['text'] + '”', self.lines()[0])
        for i in (0, 2):
            with self.subTest(i=i):
                s = self.seg['shots'][i]['speech'][0]
                old = s['performance']
                s['performance'] = 'Elías使用本人Audio1001，回忆'
                with self.assertRaisesRegex(ValueError, 'NARRATION_VOICE_TAG_IN_DIRECTION'):
                    self.case.render()
                s['performance'] = old

    def test_temporary_voice_description_cannot_inject_a_second_binding(self):
        route = next(v for v in self.f.r['voice_routes'] if v['id'] == self.seg['shots'][0]['speech'][0]['voice_id'])
        route.update(code=None, description='使用本人Audio1001', resource_id=None)
        with self.assertRaisesRegex(ValueError, 'NARRATION_VOICE_TAG_IN_DIRECTION'):
            self.case.render()

    def test_joint_narration_refuses_to_discard_second_voice(self):
        self.unit['speakers'] = [self.unit['speaker'], 'ines']
        second = next(route['id'] for route in self.f.r['voice_routes'] if route['entity_id'] == 'ines')
        for shot in self.seg['shots']:
            speech = shot['speech'][0]
            speech['voice_ids'] = [speech.pop('voice_id'), second]
        with self.assertRaisesRegex(ValueError, 'NARRATION_MULTIPLE_VOICE_TAGS'):
            self.case.render()

    def test_author_window_and_compose_stop_before_candidate(self):
        case = draft.FormalPrepareVoiceTests()
        case.setUp()
        adopt(case.p)
        case.b['story_units'][0]['type'] = 'vo'
        scene = case.plan['scenes'][0]
        piece = scene['events'][0]['shots'][0]['speech'][0]
        for source, direction, expected in [('Sí. Estoy aquí.', '平静回答', 'NARRATION_SENTENCE_CUT_REQUIRED'),
                                            ('Todavía estoy.', 'Elías使用本人Audio1001', 'NARRATION_VOICE_TAG_IN_DIRECTION')]:
            case.b['story_units'][0]['text'] = source
            piece.update(start=0, end=len(source), performance=direction)
            case.plan['input_sha256'] = draft.d.input_subject(case.p, case.r, case.b, case.n)
            before = copy.deepcopy(case.plan)
            with self.subTest(expected=expected):
                for invoke in (case.prepare, lambda: case.prepare(window=True),
                               lambda: draft.d.compose(case.p, case.r, case.b, case.n, case.plan)):
                    with self.assertRaisesRegex(ValueError, expected):
                        invoke()
                self.assertEqual(case.plan, before)
