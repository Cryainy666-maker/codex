"""SYNTHETIC source-stage controls; no content or actual-reading certification."""
import copy
import unittest
from pathlib import Path

from test_first_draft import inputs, d
import text_contract


CODE = 'LIVE_SPEECH_COMPLETION_PHASE_NEEDS_REVIEW'


class GenerationCompletionAttention(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = copy.deepcopy(self.scene['events'][0]['shots'][0])
        self.raw.update(purpose='听者保持当前回应阶段', picture='Image1004听完本句。',
                        changes={}, action_phases=[], action_seconds=0)
        self.raw.pop('action_seconds')
        self.unit = self.b['story_units'][0]
        self.unit['text'] = 'No la traté como a mi hija.'
        self.raw['speech'][0].update(start=0, end=len('No la traté como a'))
        self.event = {'unit_ids': ['u1'], 'shots': []}
        self.items, problems = d.planning_items(self.r)
        self.assertEqual(problems, [])

    def prepare(self, *, with_units=True):
        return d.prepare_shot(self.raw, self.scene['initial_state'], self.n,
            self.items, self.scene, units={u['id']: u for u in self.b['story_units']} if with_units else None,
            project=self.p, root=Path('synthetic-completion').resolve(), resources=self.r)

    def early(self):
        return self.prepare()['speech_completion_findings']

    def final(self, view=None):
        view = self.prepare() if view is None else view
        shot = dict(view, continuity={'end_state': view['end_state']},
                    size=self.raw['size'], framing='Image1004半身')
        batch = {'story_units': self.b['story_units'], 'segments': [
            {'id': 's1', 'episode': '01', 'shots': [shot]}]}
        return [row for row in text_contract.findings(self.p, self.r, batch, self.n) if row['code'] == CODE]

    def test_live_preparation_shows_same_existing_warning_before_any_commit(self):
        for mode in ('dialogue', 'offscreen'):
            with self.subTest(mode=mode):
                self.unit['type'] = mode
                view = self.prepare()
                self.assertEqual(len(view['speech_completion_findings']), 1)
                early = view['speech_completion_findings'][0]
                final = self.final(view)[0]
                self.assertEqual({k: early[k] for k in ('code', 'detail', 'level')},
                                 {k: final[k] for k in ('code', 'detail', 'level')})
                self.assertEqual(early['level'], 'warning')
                self.assertIn('No la traté como a', early['detail'])
                self.assertEqual(next(iter(view)), 'speech_completion_findings')

    def test_full_short_answer_and_completed_first_sentence_remain_legal(self):
        for source, end in (('Sí.', 3), ('No. Ya vuelvo.', 3)):
            with self.subTest(source=source):
                self.unit['text'] = source
                self.raw['speech'][0]['end'] = end
                self.assertEqual(self.early(), [])
                self.assertEqual(self.final(), [])

    def test_ongoing_future_negated_and_protected_literal_are_not_completed(self):
        for picture in ('Image1004闭口听着本句。', 'Image1004等他说完再答。',
                        'Image1004还没听完。', 'Image1004并未听完。',
                        'Image1004查看标牌原文：“听完本句”。'):
            with self.subTest(picture=picture):
                self.raw['picture'] = picture
                self.assertEqual(self.early(), [])
                self.assertEqual(self.final(), [])

    def test_explicit_previous_sentence_does_not_claim_current_completion(self):
        for picture in ('Image1004已听完上一句，正在听着本句。',
                        'Image1004听完前一句，仍闭口听本句。',
                        'Image1004说完上句，正在补充眼下的说明。'):
            with self.subTest(picture=picture):
                self.raw['picture'] = picture
                self.assertEqual(self.early(), [])
                self.assertEqual(self.final(), [])

    def test_previous_clause_does_not_hide_later_current_completion(self):
        self.raw['picture'] = 'Image1004已听完上一句，随后又听完本句。'
        self.assertEqual([row['code'] for row in self.early()], [CODE])
        self.assertEqual([row['code'] for row in self.final()], [CODE])

    def test_previous_sentence_with_aspect_particle_is_not_current_completion(self):
        for picture in ('Image1004已听完了上一句，正在听着本句。', 'Image1004说完了前一句，继续说明。'):
            with self.subTest(picture=picture):
                self.raw['picture'] = picture
                self.assertEqual(self.early(), [])
                self.assertEqual(self.final(), [])
        self.raw['picture'] = 'Image1004已听完了上一句，随后听完本句。'
        self.assertEqual([row['code'] for row in self.early()], [CODE])

    def test_explicit_incomplete_with_degree_modifier_remains_incomplete(self):
        for picture in ('Image1004还没有完全听完本句。', 'Image1004尚未全部说完。'):
            with self.subTest(picture=picture):
                self.raw['picture'] = picture
                self.assertEqual(self.early(), [])
                self.assertEqual(self.final(), [])

    def test_same_shot_contiguous_ordered_fragments_finish_sentence(self):
        first = self.raw['speech'][0]
        first.update(window_start=0, window_end=1)
        self.raw['speech'].append(dict(first, start=first['end'], end=len(self.unit['text']),
                                       window_start=1, window_end=2.4))
        self.assertEqual(self.early(), [])
        self.assertEqual(self.final(), [])

    def test_gap_overlap_reversal_and_other_voice_cannot_wash_unfinished_fragment(self):
        first = self.raw['speech'][0]
        first.update(window_start=0, window_end=1)
        for update in ({'start': first['end'] + 1}, {'window_start': .8}, {'voice_id': 'another'}, {'end': first['end'] - 1}):
            with self.subTest(update=update):
                later = dict(first, start=first['end'], end=len(self.unit['text']), window_start=1, window_end=2.4)
                later.update(update)
                rows = text_contract.speech_completion_findings(self.raw['picture'], '', [first, later],
                        {'u1': self.unit}, 'synthetic')
                self.assertTrue(rows)

    def test_fragment_window_beyond_real_shot_duration_cannot_silence_warning(self):
        first = self.raw['speech'][0]
        first.update(window_start=0, window_end=1)
        self.raw['speech'].append(dict(first, start=first['end'], end=len(self.unit['text']),
                                       window_start=1, window_end=999))
        self.assertEqual([row['code'] for row in self.early()], [CODE])
        self.assertEqual([row['code'] for row in self.final()], [CODE])

    def test_vo_and_os_remain_outside_live_completion_warning(self):
        for mode in ('vo', 'os'):
            with self.subTest(mode=mode):
                self.unit['type'] = mode
                self.assertEqual(self.early(), [])
                self.assertEqual(self.final(), [])

    def test_formal_window_exposes_warning_but_never_mutates_inputs_or_rejects_by_warning(self):
        before = copy.deepcopy((self.raw, self.scene, self.event, self.p, self.r, self.b, self.n))
        window = d.prepare_window([self.raw], self.scene['initial_state'], self.n, self.scene,
            project=self.p, root=Path('synthetic-completion').resolve(), resources=self.r,
            batch=self.b, event=self.event, previous_camera=None, previous_graphic_frame=None)
        self.assertEqual([r['code'] for r in window['views'][0]['speech_completion_findings']], [CODE])
        self.assertEqual((self.raw, self.scene, self.event, self.p, self.r, self.b, self.n), before)
        self.assertEqual(self.event['shots'], [])
        self.assertNotIn('semantic_verified', window)

    def test_missing_unit_context_preserves_legacy_scope(self):
        self.assertNotIn('speech_completion_findings', self.prepare(with_units=False))

    def test_old_column_contract_keeps_legacy_preparation_scope(self):
        self.p['workflow_contract_version'] = '1.5.0'
        self.assertNotIn('speech_completion_findings', self.prepare())
        self.assertEqual(self.final(), [])

    def test_unreadable_source_text_keeps_invalid_source_visible_without_new_crash(self):
        self.unit['text'] = None
        view = self.prepare()
        self.assertFalse(view['source_speech'][0]['source_valid'])
        self.assertEqual(view['speech_completion_findings'], [])


if __name__ == '__main__':
    unittest.main()
