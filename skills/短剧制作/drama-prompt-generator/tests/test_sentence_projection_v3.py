import copy
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from sentence_projection import project_segment
from production_contract import SentenceProjectionError, narration_rate_target, planned_short_word_windows
from prompt_presentation import A_STYLE_CONTRACT


def make(text='Hello, dear friend.', kind='dialogue'):
    unit = {'id': 'u', 'text': text, 'type': kind, 'speaker': 'a'}
    speech = {'unit_id': 'u', 'start': 0, 'end': len(text), 'voice_id': 'v', 'window_start': 0, 'window_end': 1, 'performance': 'neutral'}
    return {'story_units': [unit], 'segments': [{'id': 's', 'shots': [{'duration': 2, 'speech': [speech]}]}]}


class Projection(unittest.TestCase):
    def test_cross_three_shots_with_view_change(self):
        b = make(); seg = b['segments'][0]; p = seg['shots'][0]['speech'][0]
        seg['shots'] = [{'duration': 2, 'visible_ids': visible, 'speech': [dict(p, start=a, end=z, performance=perf)]}
                        for visible, a, z, perf in [(['a'], 0, 5, 'soft'), (['b'], 5, 11, 'urgent'), (['a'], 11, len(b['story_units'][0]['text']), 'quiet')]]
        original = copy.deepcopy(b); out = project_segment(b, seg)
        self.assertEqual([x[0]['text'] for x in out['by_shot']], ['Hello, dear friend.', None, None])
        self.assertEqual([x[0]['performance'] for x in out['by_shot']], [['soft'], ['urgent'], ['quiet']])
        self.assertEqual(b, original)

    def test_same_shot_sentence_sequence_and_multiple_performance(self):
        b = make('One. Two.'); sh = b['segments'][0]['shots'][0]; p = sh['speech'][0]
        sh['speech'] = [dict(p, end=2, window_end=.3, performance='one'), dict(p, start=2, end=4, window_start=.3, window_end=.6, performance='two'), dict(p, start=4, window_start=.7, window_end=1.2)]
        out = project_segment(b, b['segments'][0]); self.assertEqual([e['text'] for e in out['by_shot'][0]], ['One.', ' Two.'])
        self.assertEqual(out['by_shot'][0][0]['performance'], ['one', 'two'])

    def test_incomplete_duplicate_reordered_and_punctuation(self):
        for spans in [[(0, 5)], [(0, 5), (4, 19)], [(5, 19), (0, 5)], [(0, 18)], [(1, 19)]]:
            b = make('"Hello, dear friend."'); sh = b['segments'][0]['shots'][0]; p = sh['speech'][0]
            sh['speech'] = [dict(p, start=a, end=z, window_start=i*.5, window_end=(i+1)*.5) for i, (a, z) in enumerate(spans)]
            with self.subTest(spans=spans), self.assertRaises(ValueError): project_segment(b, b['segments'][0])

    def test_invalid_and_cross_sentence_windows(self):
        for mode in ('missing', 'overlap', 'identity', 'multisentence', 'ambiguous'):
            b = make('One. Two.' if mode == 'multisentence' else ('One... Two.' if mode == 'ambiguous' else 'Hello there.'))
            sh = b['segments'][0]['shots'][0]; p = sh['speech'][0]
            if mode == 'missing': p.pop('window_end')
            if mode in ('overlap', 'identity'):
                sh['speech'] = [dict(p, end=5, window_end=.7), dict(p, start=5, window_start=.5 if mode == 'overlap' else .8, window_end=1.2, voice_id='z' if mode == 'identity' else 'v')]
            with self.subTest(mode=mode), self.assertRaises(ValueError): project_segment(b, b['segments'][0])

    def test_split_between_segments_rejected_and_unrelated_ignored(self):
        b = make(); seg = b['segments'][0]; p = seg['shots'][0]['speech'][0]; p['end'] = 5
        b['segments'].append({'id': 'other', 'shots': [{'duration': 2, 'speech': [dict(p, start=5, end=19)]}]})
        with self.assertRaises(ValueError): project_segment(b, seg)
        p['end'] = len(b['story_units'][0]['text']); b['segments'][1]['shots'][0]['speech'] = []
        self.assertEqual(len(project_segment(b, seg)['rows']), 1)

    def test_sentence_space_on_previous_piece(self):
        b = make('Hola. Adiós.'); seg = b['segments'][0]; p = seg['shots'][0]['speech'][0]
        seg['shots'] = [{'duration': 2, 'speech': [dict(p, end=6)]},
                        {'duration': 2, 'speech': [dict(p, start=6)]}]
        result = project_segment(b, seg)
        self.assertEqual([row['text'] for row in result['rows']], ['Hola.', ' Adiós.'])
        self.assertEqual([[event['text'] for event in shot] for shot in result['by_shot']], [['Hola.'], [' Adiós.']])
        self.assertEqual(result['rows'][1]['first_shot'], 1)
        seg['shots'][0]['speech'][0]['end'] = 5
        with self.assertRaises(ValueError): project_segment(b, seg)
        seg['shots'][0]['speech'][0]['end'] = 6
        seg['shots'][1]['speech'][0]['start'] = 5
        with self.assertRaises(ValueError): project_segment(b, seg)

    def test_missing_whitespace_and_invalid_performance_or_kind(self):
        b = make('Hello world.'); sh = b['segments'][0]['shots'][0]; p = sh['speech'][0]
        sh['speech'] = [dict(p, end=5, window_end=.5), dict(p, start=6, window_start=.5)]
        with self.assertRaises(ValueError): project_segment(b, b['segments'][0])
        for value in ('', None, 42):
            b = make(); b['segments'][0]['shots'][0]['speech'][0]['performance'] = value
            with self.subTest(value=value), self.assertRaises(ValueError): project_segment(b, b['segments'][0])
        b = make(kind='unknown')
        with self.assertRaises(ValueError): project_segment(b, b['segments'][0])

    def test_unselected_uncertain_sentence_does_not_block(self):
        b = make('Clear sentence. One... Two.')
        sh = b['segments'][0]['shots'][0]
        sh['speech'][0]['end'] = len('Clear sentence.')
        self.assertEqual(project_segment(b, b['segments'][0])['rows'][0]['text'], 'Clear sentence.')

    def test_os_and_silent_pause(self):
        b = make('abc', 'os'); original = copy.deepcopy(b)
        out = project_segment(b, b['segments'][0]); self.assertEqual(out['rows'], []); self.assertEqual(out['by_shot'][0][0]['text'], 'abc'); self.assertEqual(b, original)
        b = make(); seg = b['segments'][0]; p = seg['shots'][0]['speech'][0]
        seg['shots'] = [{'duration': 2, 'speech': [dict(p, end=5)]}, {'duration': 1, 'speech': []}, {'duration': 2, 'speech': [dict(p, start=5)]}]
        seg['shots'][0]['speech'][0]['performance'] = 'before'
        seg['shots'][2]['speech'][0]['performance'] = 'after'
        events = project_segment(b, seg)['by_shot']
        self.assertEqual([x[0]['text'] for x in events], ['Hello, dear friend.', None, None])
        self.assertEqual(events[1][0]['performance'], ['before'])
        self.assertIsNone(events[1][0]['voice_window_start'])

    def test_confirm_ellipsis_at_the_real_slice_without_changing_windows(self):
        with tempfile.TemporaryDirectory() as root:
            evidence = Path(root) / 'evidence.txt'
            evidence.write_bytes(b'separate start or intentional continuation')
            project = {'_path': str(Path(root) / 'project.json'), 'speech_presentation_contract': A_STYLE_CONTRACT}
            for left in ('Una toalla…', 'Una toalla… ', 'Una toalla...', 'Una toalla... '):
                with self.subTest(left=left):
                    full = left + ('' if left.endswith(' ') else ' ') + 'Ahora sigue.'
                    cutoff = len(left)
                    batch = make(full, 'vo')
                    seg = batch['segments'][0]
                    speech = seg['shots'][0]['speech'][0]
                    seg['shots'] = [{'duration': 2, 'speech': [dict(speech, end=cutoff)]},
                                    {'duration': 2, 'speech': [dict(speech, start=cutoff)]}]
                    with self.assertRaisesRegex(SentenceProjectionError, '另起完整声句') as raised:
                        project_segment(batch, seg, project=project)
                    self.assertEqual(raised.exception.where, 's/shot02')
                    review = {'unit_id': 'u', 'offset': cutoff, 'decision': 'split',
                              'source_sha256': hashlib.sha256(full.encode()).hexdigest(),
                              'reviewer': 'A', 'reason': 'confirmed voice onset',
                              'evidence': {'path': evidence.name, 'sha256': hashlib.sha256(evidence.read_bytes()).hexdigest()}}
                    seg['speech_sentence_reviews'] = [review]
                    before = copy.deepcopy(seg['shots'])
                    result = project_segment(batch, seg, project=project)
                    self.assertEqual([event[0]['text'] for event in result['by_shot']], [full[:cutoff], full[cutoff:]])
                    self.assertEqual(seg['shots'], before)
                    review['decision'] = 'continue'
                    result = project_segment(batch, seg, project=project)
                    self.assertEqual([event[0]['text'] for event in result['by_shot']], [full, None])
                    review['source_sha256'] = '0' * 64
                    with self.assertRaises(SentenceProjectionError) as raised:
                        project_segment(batch, seg, project=project)
                    self.assertEqual(raised.exception.code, 'A_STYLE_SENTENCE_REVIEW_STALE')
                    review['source_sha256'] = hashlib.sha256(full.encode()).hexdigest()
                    review['evidence']['sha256'] = '0' * 64
                    with self.assertRaises(SentenceProjectionError) as raised:
                        project_segment(batch, seg, project=project)
                    self.assertEqual(raised.exception.code, 'A_STYLE_SENTENCE_REVIEW_STALE')

    def test_rate_uses_the_same_reviewed_sentence_as_copy(self):
        with tempfile.TemporaryDirectory() as root:
            evidence = Path(root) / 'evidence.txt'
            evidence.write_bytes(b'reviewed as two utterances')
            project = {'_path': str(Path(root) / 'project.json'), 'speech_presentation_contract': A_STYLE_CONTRACT,
                       'production_language': 'en-US', 'config': {'presentation_version': 3, 'timing_profile': 'fast-narration/1'}}
            full = 'One two three… Four five six.'
            batch = make(full, 'vo')
            seg = batch['segments'][0]
            speech = seg['shots'][0]['speech'][0]
            seg['shots'] = [{'duration': .7, 'speech': [dict(speech, end=14, window_end=.6)]},
                            {'duration': 1.2, 'speech': [dict(speech, start=14, window_start=.1, window_end=1.16)]}]
            self.assertEqual(narration_rate_target(project, batch)['status'], 'clear')
            seg['speech_sentence_reviews'] = [{'unit_id': 'u', 'offset': 14, 'decision': 'split',
                'source_sha256': hashlib.sha256(full.encode()).hexdigest(), 'reviewer': 'A', 'reason': 'resolved from voice onset',
                'evidence': {'path': evidence.name, 'sha256': hashlib.sha256(evidence.read_bytes()).hexdigest()}}]
            report = narration_rate_target(project, batch)
            self.assertEqual(report['status'], 'needs_modify')
            self.assertEqual([row['source_range'] for row in report['sentences']], [[0, 14], [14, len(full)]])
            self.assertEqual([row['status'] for row in report['sentences']], ['needs_modify', 'needs_modify'])

    def test_short_word_clue_keeps_precise_windows_and_local_scope(self):
        batch = make('acercó.', 'vo')
        speech = batch['segments'][0]['shots'][0]['speech'][0]
        speech.update(window_start=.12, window_end=.20)
        project = {'production_language': 'es'}
        clue, = planned_short_word_windows(project, batch)
        self.assertEqual((clue['target'], clue['text'], clue['seconds'], clue['status']),
                         ('s/shot01', 'acercó.', .08, 'review_only'))
        self.assertEqual(clue['shot_window'], [.12, .20])
        self.assertEqual(planned_short_word_windows(project, batch, segment_id='other'), [])
        speech['window_end'] = .34
        self.assertEqual(planned_short_word_windows(project, batch), [])

    def test_rate_boundaries_unchanged(self):
        for duration in (3.0, 3.3):
            b = make('One two three four five six seven eight nine ten.', 'vo'); b['segments'][0]['shots'][0]['duration'] = 4
            b['segments'][0]['shots'][0]['speech'][0]['window_end'] = duration
            p = {'production_language': 'en-US', 'config': {'timing_profile': 'fast-narration/1'}}
            self.assertEqual(narration_rate_target(p, b)['status'], 'clear')

if __name__ == '__main__': unittest.main()
