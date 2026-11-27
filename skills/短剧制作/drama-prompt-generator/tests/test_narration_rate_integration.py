"""Real writer/final-check integration; numeric success never signs media approval."""
import copy
import re
import tempfile
import unittest
from pathlib import Path
from test_workflow import Fixture, w
import test_prepare_speech_prefix as prefix_case
from production_contract import narration_rate_target, planned_narration_joins
import first_draft as d


class NarrationRateIntegration(unittest.TestCase):
    def test_prepare_and_final_math_match_with_real_accepted_window(self):
        for piece_seconds, wanted in ((.3, 'clear'), (.299, 'needs_modify')):
            p, r, b, names, plan, scene, first, second = prefix_case.PrepareSpeechPrefix().words()
            p['production_language'] = 'es'
            p['config'].update(timing_profile='fast-narration/1', shot_max=1.5)
            b['story_units'][0]['type'] = 'vo'
            for raw in (first, second):
                raw['duration'] = piece_seconds
                raw['speech'][0]['window_end'] = piece_seconds
                raw['picture'] = 'Image1004保持当前姿态，嘴部不按旁白对口型。'
            pending = d.prepare_window([first, second], copy.deepcopy(scene['initial_state']), names, scene,
                project=p, root=Path(p['_path']).parent, resources=r, batch=b,
                event={'unit_ids': ['u1'], 'shots': []}, previous_camera=None, previous_graphic_frame=None,
                accepted_prefix=[], construction_contract=plan['construction_contract'])
            actual = pending['views'][1]['narration_rate_target']['sentences'][0]
            final = narration_rate_target(p, dict(b, segments=[{'id': 'S', 'episode': '01', 'shots': [first, second]}]))['sentences'][0]
            self.assertEqual(actual['status'], wanted)
            self.assertEqual(actual['seconds'], final['seconds'])
            self.assertEqual(actual['seconds_per_word'], final['seconds_per_word'])

    def test_actual_draft_requires_modification_or_plan_without_audio(self):
        with tempfile.TemporaryDirectory(prefix='vo-rate-integration-') as tmp:
            f = Fixture(Path(tmp) / 'fixture')
            f.p['config'].update(timing_profile='fast-narration/1', shot_min=.6, shot_max=1.5)
            original = copy.deepcopy(f.b['segments'][0]['shots'][0])
            sp = original['speech'][0]
            unit = next(u for u in f.b['story_units'] if u['id'] == sp['unit_id'])
            self.assertEqual(unit['type'], 'vo')
            cut = list(re.finditer(r'\S+\s*', unit['text']))[2].start()
            for seconds, required in ((1.5, False), (1.49, True)):
                rows = []
                for a, end in ((0, cut), (cut, len(unit['text']))):
                    row = copy.deepcopy(original); row['duration'] = seconds / 2
                    row['speech'] = [dict(sp, start=a, end=end, window_start=0, window_end=seconds / 2)]
                    rows.append(row)
                f.b['segments'][0]['shots'] = rows; f.save()
                result = w.check(f.pp, 'draft')
                self.assertEqual(any(e['code'] == 'NARRATION_RATE_TARGET_OUT_OF_RANGE' for e in result['errors']), required)
                self.assertIn('planned_narration_rate', result)
            f.b['segments'][0]['shots'][0]['speech'][0].pop('window_end'); f.save()
            self.assertIn('NARRATION_RATE_PLAN_REQUIRED', {e['code'] for e in w.check(f.pp, 'draft')['errors']})


class NarrationJoinIntegration(unittest.TestCase):
    project = {'config': {'timing_profile': 'fast-narration/1'}}

    def joined_batch(self, gap=.70):
        units = [{'id': 'u1', 'type': 'vo', 'speaker': 'narrator', 'text': 'Miro aquí.'},
                 {'id': 'u2', 'type': 'vo', 'speaker': 'narrator', 'text': 'Veo mi nombre.'}]
        def segment(sid, unit, start, end, duration):
            return {'id': sid, 'episode': '01', 'shots': [{'duration': duration, 'speech': [{
                'unit_id': unit['id'], 'voice_id': 'voice_narrator', 'start': 0,
                'end': len(unit['text']), 'window_start': start, 'window_end': end}]}]}
        head = gap - .25 if gap >= .25 else 0
        return {'story_units': units, 'segments': [
            segment('A', units[0], 0, .64, .64 + min(gap,.25)),
            segment('B', units[1], head, head + .96, head + .96),
        ]}

    def candidates(self, batch, **kwargs):
        return planned_narration_joins(self.project, batch, **kwargs)['candidates']

    def test_across_segment_counts_both_edges_and_scopes_to_either_side(self):
        b = self.joined_batch()
        row, = self.candidates(b)
        self.assertEqual(row['gap_seconds'], .7)
        self.assertTrue(row['cross_segment'])
        self.assertEqual(row['previous']['target'], 'A/shot01')
        self.assertEqual(row['next']['target'], 'B/shot01')
        self.assertEqual(self.candidates(b, segment_id='A'), [row])
        self.assertEqual(self.candidates(b, segment_id='B'), [row])
        self.assertEqual(self.candidates(b, segment_id='C'), [])
        for gap in (.15, .30):
            self.assertEqual(self.candidates(self.joined_batch(gap)), [])
        self.assertEqual(planned_narration_joins({}, b)['status'], 'not_applicable')

    def test_silent_reaction_is_counted_without_deciding_whether_to_keep_it(self):
        b = self.joined_batch()
        b['segments'].insert(1, {'id': 'reaction', 'episode': '01',
                                'shots': [{'duration': .35, 'speech': []}]})
        b['speech_pauses'] = {'u1': '等观众看清关键签名并看见当事人收紧的表情。'}
        row, = self.candidates(b)
        self.assertEqual(row['gap_seconds'], 1.05)
        self.assertEqual(b['speech_pauses']['u1'], '等观众看清关键签名并看见当事人收紧的表情。')

    def test_intervening_speech_and_unknown_or_protected_windows_break_the_pair(self):
        for mode in ('dialogue', 'offscreen', 'os', 'unknown', 'overlap', 'source_transfer'):
            with self.subTest(mode=mode):
                b = self.joined_batch()
                sp = dict(b['segments'][0]['shots'][0]['speech'][0], unit_id='other',
                          window_start=0, window_end=.4)
                b['story_units'].append({'id':'other','speaker':'narrator','text':'Miro aquí.','type':mode})
                shot = {'duration':.5,'speech':[sp]}
                if mode == 'unknown':
                    sp.pop('window_end')
                elif mode == 'overlap':
                    b['story_units'][-1]['type'] = 'vo'
                    shot['speech'].append(dict(sp, window_start=.2, window_end=.45))
                elif mode == 'source_transfer':
                    shot = {'duration':.5,'speech':[], 'remake_binding': {'execution_mode':'source_transfer'}}
                b['segments'].insert(1, {'id':'between','episode':'01','shots':[shot]})
                self.assertEqual(self.candidates(b), [])
        for change in ('voice', 'speaker', 'episode', 'unit_episode', 'ambiguous'):
            with self.subTest(change=change):
                b = self.joined_batch()
                if change == 'voice':
                    b['segments'][1]['shots'][0]['speech'][0]['voice_id'] = 'another'
                elif change == 'speaker':
                    b['story_units'][1]['speaker'] = 'another'
                elif change == 'episode':
                    b['segments'][1]['episode'] = '02'
                elif change == 'unit_episode':
                    b['story_units'][1]['episode'] = '02'
                else:
                    b['story_units'][0]['text'] = 'Miro Sr.'
                    b['segments'][0]['shots'][0]['speech'][0]['end'] = len('Miro Sr.')
                self.assertEqual(self.candidates(b), [])

    def test_last_fragment_of_a_cross_cut_sentence_anchors_the_gap(self):
        b = self.joined_batch()
        a = b['segments'][0]['shots'][0]
        second = copy.deepcopy(a)
        a['speech'][0].update(end=5, window_end=.30)
        a['duration'] = .45
        second['speech'][0].update(start=5, window_end=.34)
        second['duration'] = .59
        b['segments'][0]['shots'].append(second)
        row, = self.candidates(b)
        self.assertEqual(row['gap_seconds'], .70)
        self.assertEqual(row['previous']['target'], 'A/shot02')

    def test_actual_author_preview_locates_complete_sentences_inside_one_source_unit(self):
        p, r, b, names, plan, scene, first, second = prefix_case.PrepareSpeechPrefix().words()
        p['production_language'] = 'es'
        p['config'].update(timing_profile='fast-narration/1', shot_max=1.5)
        full = 'Hola allí. Mira esto.'
        boundary = full.index('Mira')
        b['story_units'][0].update(type='vo', text=full)
        for raw, start, stop, wa, wb in ((first, 0, boundary, 0, .64),
                                          (second, boundary, len(full), .34, .98)):
            raw['duration'] = 1.0
            raw['speech'][0].update(start=start, end=stop, window_start=wa, window_end=wb)
            raw['picture'] = 'Image1004保持当前姿态，嘴部不按旁白对口型。'
        pending = d.prepare_window([first, second], copy.deepcopy(scene['initial_state']), names, scene,
            project=p, root=Path(p['_path']).parent, resources=r, batch=b,
            event={'unit_ids': ['u1'], 'shots': []}, previous_camera=None, previous_graphic_frame=None,
            accepted_prefix=[], construction_contract=plan['construction_contract'])
        self.assertEqual(pending['views'][0]['planned_narration_joins']['candidates'], [])
        view = pending['views'][1]
        row, = view['planned_narration_joins']['candidates']
        self.assertEqual(row['gap_seconds'], .7)
        self.assertFalse(row['cross_segment'])
        self.assertEqual(view['speech_gap_findings'], [])

    def test_actual_final_check_and_copy_text_have_distinct_roles(self):
        from synthetic_intake import rebind_changed
        from test_workflow167 import fixed_fixture
        import column_contract as columns
        with tempfile.TemporaryDirectory(prefix='vo-join-integration-') as tmp:
            f = fixed_fixture(Path(tmp)/'fixture')
            f.p['config'].update(timing_profile='fast-narration/1', shot_max=1.5)
            full = 'Miro aquí. Veo mi nombre.'
            f.raw[0]['scenes'][0]['beats'][1]['es'] = full
            w.write(f.script, f.raw)
            f.p['sources']['script'] = w.ref(f.script, f.pp.parent)
            rebind_changed(f.p, f.pp.parent)
            f.b['story_units'] = w.normalize_script(f.raw, f.names)
            boundary = full.index('Veo')
            first, second = f.b['segments'][0]['shots']
            first['duration'] = 1.2
            first['speech'][0].update(start=0, end=boundary, window_start=0, window_end=.64)
            second['duration'] = 1.2
            second['speech'][0].update(start=boundary, end=len(full), window_start=.14, window_end=1.10,
                                      performance='紧接上一句，重音落在名字')
            prior, following = f.b['segments']
            next_first, next_second = following['shots']
            next_first['duration'] = next_second['duration'] = 1.2
            next_first['speech'][0]['window_end'] = 1.2
            items = {row['id']: row for row in f.r['items']}
            for seg in f.b['segments']:
                for shot in seg['shots']:
                    shot['photography']['design_review']['subject_sha256'] = columns.design_subject(shot, items)
            following['continuation']['handoff']['subject_sha256'] = w.triad_subject(
                prior['shots'][-1], next_first, next_second, f.p['sources']['observations'])
            f.save()
            report = w.check(f.pp, 'draft')
            row, = report['planned_narration_joins']['candidates']
            self.assertEqual(row['gap_seconds'], .7)
            self.assertEqual(row['previous']['target'], 'EP01_A/shot01')
            self.assertEqual(row['next']['target'], 'EP01_A/shot02')
            self.assertEqual(report['errors'], [])
            compiled = w.render_segment(dict(f.p, _path=str(f.pp)), f.r, f.b, f.b['segments'][0])
            self.assertIn('紧接上一句，重音落在名字', compiled)
            self.assertIn('Miro aquí.', compiled)
            self.assertIn('Veo mi nombre.', compiled)
            self.assertNotIn('planned_narration_joins', compiled)


if __name__ == '__main__':
    unittest.main()
