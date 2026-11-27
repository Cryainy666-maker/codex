"""Narrative pacing is not an audio beat; ambiguity remains visible for review."""
import tempfile
import unittest
from pathlib import Path

from test_workflow import Fixture, w


class BeatPlacementContext(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='beat-context-')
        self.addCleanup(self.tmp.cleanup)
        self.f = Fixture(Path(self.tmp.name) / 'fixture')

    def check(self):
        self.f.save()
        return w.check(self.f.pp, 'draft')

    def test_actual_narrative_pacing_phrase_is_not_hard_audio_error(self):
        continuation = self.f.b['segments'][1]['continuation']
        phrase = '从脸部退回持证据的坐姿，给整理所闻的节拍'
        continuation['reason'] = phrase
        continuation['edit_plan']['reason'] = phrase
        result = self.check()
        self.assertNotIn('BEAT_ONLY_IN_SFX', {x['code'] for x in result['errors']})
        self.assertIn('AMBIGUOUS_BEAT_NEEDS_REVIEW', {x['code'] for x in result['warnings']})

    def test_actual_audio_beat_in_non_sfx_still_errors(self):
        for value in ('126BPM鼓点持续铺设', '播放低沉节拍声', '鼓声节拍逐渐响起', '节拍逐渐响起',
                      '节拍在转场中响起', '节拍渐渐响起',
                      '只在音效栏安排鼓点；画面又加入节拍声',
                      '只在音效栏安排鼓点，但画面又加入鼓点',
                      '鼓点只在音效栏执行，转场加入120BPM鼓点。',
                      '鼓点只在音效栏执行并在转场加入120BPM鼓点。',
                      '不在画面中加入鼓点而在转场加入120BPM鼓点。',
                      '126BPM鼓点只在音效栏执行且画面也加入鼓点。',
                      '鼓点只在音效栏执行以及在转场加入120BPM鼓点。',
                      '不在画面加入鼓点然后在转场加入120BPM鼓点。',
                      '鼓点只在音效栏执行接着在转场播放鼓点。',
                      '鼓点，只在音效栏持续铺设。'):
            self.f.b['segments'][0]['sound'] = value
            with self.subTest(value=value):
                result = self.check()
                self.assertIn('BEAT_ONLY_IN_SFX', {x['code'] for x in result['errors']})

    def test_unclear_beat_is_a_review_cue_not_an_automatic_pass(self):
        for value in ('给人物反应留一个节拍', '这里有个节拍', '给人物停顿的节拍后他平静地发声',
                      '给人物停顿的节拍后门铃响起'):
            self.f.b['segments'][1]['continuation']['reason'] = value
            with self.subTest(value=value):
                result = self.check()
                self.assertNotIn('BEAT_ONLY_IN_SFX', {x['code'] for x in result['errors']})
                self.assertIn('AMBIGUOUS_BEAT_NEEDS_REVIEW', {x['code'] for x in result['warnings']})

    def test_explicit_bans_and_sfx_are_not_misplaced(self):
        self.f.b['segments'][0]['sound'] = '不安排鼓点、节拍和BPM。'
        self.f.b['segments'][0]['shots'][0]['sfx'] = '轻短鼓点与节拍声，仅在此处响起。'
        result = self.check()
        self.assertNotIn('BEAT_ONLY_IN_SFX', {x['code'] for x in result['errors']})
        self.assertNotIn('AMBIGUOUS_BEAT_NEEDS_REVIEW', {x['code'] for x in result['warnings']})

    def test_limited_effect_instruction_can_follow_beat_after_comma(self):
        self.f.b['segments'][0]['sound'] = '126BPM鼓点，只在音效栏执行。'
        result = self.check()
        self.assertNotIn('BEAT_ONLY_IN_SFX', {x['code'] for x in result['errors']})

    def test_negative_location_instructions_do_not_add_beat(self):
        for value in ('不在画面中加入鼓点', '禁止在转场里加入120BPM鼓点'):
            self.f.b['segments'][0]['sound'] = value
            with self.subTest(value=value):
                result = self.check()
                self.assertNotIn('BEAT_ONLY_IN_SFX', {x['code'] for x in result['errors']})


if __name__ == '__main__':
    unittest.main()
