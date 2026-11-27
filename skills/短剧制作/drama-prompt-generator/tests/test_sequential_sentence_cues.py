import copy
import html
import json
import re
import unittest

import test_a_presentation_v3 as v3
import test_first_draft as draft
import test_reviewed_direction as endings
from sentence_projection import project_segment
from production_contract import SentenceProjectionError


def adopt(project, mode='generated/1'):
    project['speech_presentation_contract'] = v3.presentation.A_STYLE_CONTRACT
    project['narration_cue_contract'] = v3.presentation.SEQUENTIAL_CUE_CONTRACT
    project['config'].update(presentation_version=3, speech_output=mode)


class SequentialCues(unittest.TestCase):
    def setUp(self):
        self.case = v3.PresentationV3Integration()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.f, self.seg, self.unit = self.case.f, self.case.seg, self.case.unit
        adopt(self.f.p)

    def two_sentences(self, kind='vo'):
        self.unit['text'] = 'La puerta se abrió.'
        second = dict(self.unit, id='another', text=self.unit['text'], type=kind, speaker='ines')
        self.f.b['story_units'].insert(self.f.b['story_units'].index(self.unit) + 1, second)
        other_route = next(v for v in self.f.r['voice_routes'] if v['entity_id'] == second['speaker'])
        other_route['modes'] = list(dict.fromkeys([*other_route['modes'], kind]))
        first = self.seg['shots'][0]['speech'][0]
        new = dict(first, unit_id=second['id'], voice_id=other_route['id'], performance='压低声音')
        self.seg['shots'][1]['speech'] = [dict(first, start=8, end=len(self.unit['text']), window_end=.8),
                                         dict(new, start=0, end=8, window_start=.8)]
        self.seg['shots'][2]['speech'] = [dict(new, start=8, end=len(second['text']))]

    def export(self):
        v3.w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        self.f.p['_path'] = str(self.f.pp)
        document = v3.fx.compile_export(v3.w, self.f.pp)['00_提示词.html']['text']
        block = re.search(r'<pre id="prompt-EP01_A" data-narration-binding="sentence-onset/2" '
                          r'data-narration-lines="([^"]*)">(.*?)</pre>', document, re.S)
        self.assertIsNotNone(block)
        return json.loads(html.unescape(block[1])), html.unescape(block[2]), document

    def test_vo_to_os_distinct_source_positions_per_voice_copy_and_windows(self):
        self.two_sentences('os')
        cues, copied, _ = self.export()
        self.assertEqual(copied, self.case.render())
        self.assertEqual(copied.count(self.unit['text']), 2)
        left, middle, right = [shot.split('旁白：')[1].split('\n对白：')[0]
                              for shot in self.case.shots(copied)]
        self.assertRegex(left, r'Audio\d+（压住疑惑，平稳讲述）')
        self.assertIn('VO 画外旁白／内心OS', middle)
        self.assertIn('本镜0—0.8秒，延续上一镜旁白，', middle)
        self.assertIn('在本镜自然收尾\n    本镜0.8—2秒，Audio1005（内心OS；压低声音）', middle)
        self.assertIn('延续上一镜内心独白，', right)
        self.assertNotRegex(right, 'Audio|“')
        first = cues[0][0]
        self.assertEqual(first[:3], ['start', self.unit['text'], 'vo'])
        self.assertEqual(cues, [[first], [['continue', 'vo', first[-1]],
            ['start', self.unit['text'], 'os', 'Audio1005']], [['continue', 'os', 'Audio1005']]])

    def test_fast_generated_narration_prints_complete_segment_windows_only_at_onset(self):
        self.two_sentences('os')
        self.f.p['config']['timing_profile'] = 'fast-narration/2'
        original_speech = copy.deepcopy([shot['speech'] for shot in self.seg['shots']])
        cues, copied, _ = self.export()
        left, middle, right = [shot.split('旁白：')[1].split('\n对白：')[0]
                               for shot in self.case.shots(copied)]
        self.assertIn('本段0—2.8秒，Audio1001', left)
        self.assertIn('在本镜自然收尾\n    本段2.8—6秒，Audio1005', middle)
        self.assertNotIn('本镜0', middle)
        self.assertNotIn('本段', right)
        self.assertEqual([entry[0] for row in cues for entry in row], ['start', 'continue', 'start', 'continue'])
        self.assertEqual([shot['speech'] for shot in self.seg['shots']], original_speech)
        adopt(self.f.p, 'dialogue-only/1')
        self.seg['sound'] = '房内风声持续。'
        self.assertNotIn('本段0—2.8秒', self.export()[1])

    def test_both_post_voices_are_reference_only(self):
        self.two_sentences('os')
        adopt(self.f.p, 'dialogue-only/1')
        self.seg['sound'] = '房内风声持续。'
        cues, copied, document = self.export()
        self.assertEqual(cues, [[], [], []])
        self.assertEqual(copied.count('旁白：无'), 3)
        self.assertNotIn(self.unit['text'], copied)
        self.assertIn(self.unit['text'], document)

    def test_two_identical_sentences_in_one_unit_each_have_an_onset(self):
        self.unit['text'] = 'No. No.'
        shot, = self.seg['shots'][:1]
        self.seg['shots'] = [shot]
        piece, = shot['speech']
        shot['speech'] = [dict(piece, end=3, window_end=.5), dict(piece, start=3, end=7, window_start=.5)]
        cues, copied, _ = self.export()
        self.assertEqual(cues, [[['start', 'No.', 'vo', 'Audio1001'], ['start', ' No.', 'vo', 'Audio1001']]])
        self.assertIn('本镜0—0.5秒，Audio1001', copied)
        self.assertIn('”\n    本镜0.5—2秒，Audio1001', copied)
        self.assertEqual(copied.count('No.'), 2)

    def test_source_interruption_kept_with_both_output_routes(self):
        case = endings.DialogueEnding()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.line.update(text='I was only trying to—', scene_id='door')
        case.seg['shots'][1]['speech'][0]['end'] = len(case.line['text'])
        units = case.task.b['story_units']
        origin = units.index(case.line) + 1
        adjacent = dict(episode=case.line['episode'], scene_id='door', speaker='respondent')
        units[origin:origin] = [dict(adjacent, id='reply', type='dialogue', text='Enough.'),
                                dict(adjacent, id='note', type='vo', text='I cut him off again.')]
        for mode in ('generated/1', 'dialogue-only/1'):
            adopt(case.task.p, mode)
            rows = [line for line in case.render().splitlines() if line.startswith('对白：')]
            self.assertIn('话音被打断，截住气尾', rows[-1])
            self.assertNotRegex(rows[-1], '自然收尾|Audio|“')

    def test_interleaved_sentence_spans_and_source_order_fail_without_mutating(self):
        self.two_sentences()
        left, middle, right = self.seg['shots']
        old_tail, new_head = middle['speech']
        new_tail, = right['speech']
        middle['speech'] = [dict(new_head, end=new_tail['end'], window_start=0)]
        right['speech'] = [old_tail]
        with self.assertRaises(SentenceProjectionError) as caught:
            project_segment(self.f.b, self.seg, project=self.f.p)
        self.assertEqual((caught.exception.code, caught.exception.where),
                         ('SPEECH_SENTENCE_WINDOWS_OVERLAP', 'EP01_A/shot02'))
        with self.assertRaisesRegex(ValueError, 'SPEECH_SENTENCE_WINDOWS_OVERLAP'):
            self.export()
        report = v3.w.check(self.f.pp, 'plan')
        self.assertIn(('SPEECH_SENTENCE_WINDOWS_OVERLAP', 'EP01_A/shot02'),
                      {(item['code'], item['where']) for item in report['errors']})
        left['speech'], middle['speech'] = middle['speech'], left['speech']
        with self.assertRaises(SentenceProjectionError) as caught:
            project_segment(self.f.b, self.seg, project=self.f.p)
        self.assertEqual(caught.exception.code, 'SPEECH_SENTENCE_SOURCE_ORDER')

    def test_dialogue_continuation_names_speaker_without_rebinding_voice(self):
        dialogue = next(u for u in self.f.b['story_units'] if u['type'] == 'dialogue')
        first = self.f.b['segments'][1]['shots'][0]['speech'].pop(0)
        for shot, (a, b) in zip(self.seg['shots'], [(0, 5), (5, 10), (10, len(dialogue['text']))]):
            shot['speech'] = [dict(first, start=a, end=b, window_start=0, window_end=2)]
        for mode in ('generated/1', 'dialogue-only/1'):
            adopt(self.f.p, mode)
            rows = [line for line in self.case.render().splitlines() if line.startswith('对白：')]
            self.assertIn('Inés Audio1005', rows[0])
            for row in rows[1:]:
                self.assertIn('Inés', row)
                self.assertIn('延续上一镜对白', row)
                self.assertNotRegex(row, 'Audio|“')

    def test_prepare_window_and_compose_accept_ordered_and_reject_overlap_or_merged(self):
        case = draft.FormalPrepareVoiceTests()
        case.setUp()
        adopt(case.p)
        case.b['story_units'][0]['type'] = 'vo'
        raw = case.plan['scenes'][0]['events'][0]['shots'][0]
        whole = raw['speech'][0]
        raw['speech'] = [dict(whole, end=3, window_end=.9), dict(whole, start=3, window_start=.9)]
        case.plan['input_sha256'] = draft.d.input_subject(case.p, case.r, case.b, case.n)
        for entry in (case.prepare, lambda: case.prepare(window=True),
                      lambda: draft.d.compose(case.p, case.r, case.b, case.n, case.plan)):
            with self.subTest(entry=entry):
                self.assertTrue(entry())
                saved = copy.deepcopy(raw['speech'])
                raw['speech'][1]['window_start'] = .8
                with self.assertRaisesRegex(ValueError, 'SPEECH_WINDOW_INVALID'):
                    entry()
                raw['speech'] = [whole]
                with self.assertRaisesRegex(ValueError, 'SPEECH_SEPARATE_SENTENCE_WINDOWS_REQUIRED'):
                    entry()
                raw['speech'] = saved
