"""Synthetic preservation and actual draft/prepare diagnostics; no listening claim."""
import copy
import re
import tempfile
import unittest
from pathlib import Path
from test_workflow import Fixture, w
import segment_patch


TEXT = 'Miré su hombro y supe que iba a golpearme, pero esta vez estaba preparada para devolverle el golpe.'


def segment(count, seconds):
    words = list(re.finditer(r'\S+\s*', TEXT))
    cuts = [words[i * len(words) // count].start() for i in range(count)] + [len(TEXT)]
    return {'id': 'S', 'episode': '01', 'label': 'A', 'shots': [
        {'duration': seconds / count, 'action_ids': [], 'state_facts': {'start': {}, 'end': {}},
         'continuity': {'end_state': '原有场景与结果保持', 'from': None if i == 0 else 'S/shot%02d' % i},
         'speech': [{'unit_id': 'v', 'voice_id': 'lucia', 'start': cuts[i], 'end': cuts[i+1],
                     'window_start': 0, 'window_end': seconds / count, 'performance': '坚定有力，语流清楚连续'}]}
        for i in range(count)]}


class NarrationLeadsPicture(unittest.TestCase):
    def test_six_seconds_can_change_shot_count_without_reducing_source_capacity(self):
        before, after = segment(6, 6), segment(8, 6)
        batch = {'project_id': 'SYNTHETIC', 'story_units': [{'id': 'v', 'type': 'vo', 'text': TEXT}], 'segments': [before]}
        patch = {'protocol': segment_patch.PROTOCOL, 'project_id': 'SYNTHETIC', 'segment_id': 'S',
            'before_segment_sha256': segment_patch.hashed(before), 'replacement': after}
        result = segment_patch.derive(batch, patch)
        candidate = result[0] if isinstance(result, tuple) else result
        self.assertIsNotNone(candidate)
        self.assertEqual(segment_patch._spoken(before, {'v': {'text': TEXT}}), segment_patch._spoken(after, {'v': {'text': TEXT}}))

    def test_three_seconds_picture_cannot_force_six_seconds_source_voice_to_accelerate(self):
        before, compressed = segment(6, 6), segment(8, 3)
        batch = {'project_id': 'SYNTHETIC', 'story_units': [{'id': 'v', 'type': 'vo', 'text': TEXT}], 'segments': [before]}
        patch = {'protocol': segment_patch.PROTOCOL, 'project_id': 'SYNTHETIC', 'segment_id': 'S',
            'before_segment_sha256': segment_patch.hashed(before), 'replacement': compressed}
        with self.assertRaisesRegex(ValueError, 'SEGMENT_PATCH_SOURCE_WINDOW_REDUCED'):
            segment_patch.derive(batch, patch)

    def test_actual_draft_reports_cross_cut_single_word_machine_gun_attention(self):
        with tempfile.TemporaryDirectory(prefix='narration-check-') as tmp:
            f = Fixture(Path(tmp) / 'fixture')
            original = copy.deepcopy(f.b['segments'][0]['shots'][0])
            speech = original['speech'][0]
            unit = next(u for u in f.b['story_units'] if u['id'] == speech['unit_id'])
            spans = list(re.finditer(r'\S+\s*', unit['text']))
            shots = []
            for i, span in enumerate(spans):
                shot = copy.deepcopy(original); shot['duration'] = .05
                shot['speech'] = [dict(speech, start=span.start(), end=span.end(), window_start=0, window_end=.05)]
                shots.append(shot)
            f.b['segments'][0]['shots'] = shots; f.save()
            result = w.check(f.pp, stage='draft')
            self.assertIn('planned_speech_chain_timing', result)
            self.assertTrue(any(r['code'] == 'SPEECH_RATE_SUSPICIOUS' and '跨镜完整声句' in r.get('message', '') for r in result['warnings']))
            # Other malformed-camera/source fixture diagnostics must not be washed into approval.
            self.assertEqual(result['status'], 'BLOCKED')


if __name__ == '__main__':
    unittest.main()
