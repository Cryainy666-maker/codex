"""Independent repartition counterexamples; no source edit, review or media approval."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs, d, pw
from test_workflow167 import fixed_fixture
import column_contract as columns
import segment_reflow as reflow


class SegmentReflow84(unittest.TestCase):
    def make(self, durations, ends):
        self.p, self.r, source, self.n, plan = inputs()
        base = d.compose(self.p, self.r, source, self.n, plan)
        template = base['segments'][0]['shots'][0]
        self.r['project_id'] = self.p['project_id']
        self.b = dict(project_id=self.p['project_id'], story_units=[], segments=[], reviews={},
                      appearances={'status': 'reviewed', 'coverage': 'full_adopted_script', 'entities': []})
        begin = 0; previous = None
        for number, end in enumerate(ends):
            sid = 'EP01_' + chr(65 + number); shots = []
            for index in range(begin, end):
                uid = 'action-%02d' % index
                self.b['story_units'].append(dict(id=uid, episode='01', type='action', speaker='', text='Source action %02d.' % index))
                shot = copy.deepcopy(template)
                shot.update(duration=durations[index], purpose='Source shot %02d' % index,
                            speech=[], action_ids=[uid], action_phases=[], action_seconds=0)
                shot['visibility']['offscreen_ids'] = []
                shot['photography']['relation'] = 'opening' if index == 0 else 'cut'
                shot['photography'].pop('design_review', None)
                shot['continuity']['from'] = previous
                shot['continuity']['mode'] = 'opening' if index == 0 else 'continue'
                previous = sid + '/shot%02d' % (index - begin + 1)
                shots.append(shot)
            self.b['segments'].append(dict(id=sid, episode='01', label=chr(65 + number), shots=shots,
                constraints='Existing source constraints', global_scene='Source room', sound='',
                continuation={'use': False, 'reason': 'Existing decision', 'state': 'Existing opening'}))
            begin = end
        self.assertEqual(begin, len(durations))
        self.b['appearances']['entities'] = [{'entity_id': 'a', 'segments': [s['id'] for s in self.b['segments']]}]
        return self.flat(self.b)

    @staticmethod
    def flat(batch):
        return [shot for seg in batch['segments'] for shot in seg['shots']]

    def propose(self):
        return reflow.propose(self.p, self.r, self.b, self.n)

    def speech(self, index, uid, text, *, speaker='a', start=0, end=None):
        unit = next((u for u in self.b['story_units'] if u['id'] == uid), None)
        if unit is None:
            unit = dict(id=uid, episode='01', type='dialogue', speaker=speaker, text=text)
            self.b['story_units'].append(unit)
        shot = self.flat(self.b)[index]
        shot['speech'] = [dict(unit_id=uid, voice_id='v' if speaker == 'a' else 'v-b', start=start,
                              end=len(text) if end is None else end, performance='Clear original delivery',
                              window_start=0, window_end=min(1, shot['duration']))]
        return shot

    def test_twenty_plus_ten_merges_to_thirty_before_balancing(self):
        self.make([2] * 15, [10, 15])
        result = self.propose()
        self.assertTrue(result['changed'])
        self.assertEqual(result['durations'], [30])
        self.assertEqual(result['after_segments'], 1)
        self.assertNotEqual(result['durations'], [15, 15])

    def test_short_segment_objective_precedes_original_cut_preference(self):
        self.make([2] * 21, [14, 16, 21])
        result = self.propose()
        self.assertEqual(result['after_segments'], 2)
        self.assertTrue(all(10 < seconds <= 30 for seconds in result['durations']))

    def test_equal_quality_retains_existing_cut_and_reviews(self):
        self.make([2] * 20, [10, 20])
        self.b['reviews'] = {'root': {'status': 'reviewed', 'evidence': 'original'}}
        self.b['sentence_boundary_reviews'] = {'EP01_B': {'status': 'reviewed', 'subject_sha256': 'original'}}
        before = copy.deepcopy(self.b)
        result = self.propose()
        self.assertFalse(result['changed'])
        self.assertEqual(result['candidate'], before)
        self.assertEqual(result['durations'], [20, 20])

    def test_indivisible_complete_speech_unit_over_limit_blocks(self):
        self.make([3] * 11, [5, 11])
        text = 'A' * 11 + '.'
        for index in range(11):
            self.speech(index, 'long-sentence', text, start=index, end=index + 1 if index < 10 else len(text))
        with self.assertRaisesRegex(ValueError, 'INDIVISIBLE|EXCEEDS|SENTENCE'):
            self.propose()

    def test_different_source_unfinished_speech_across_silence_is_not_a_new_cut(self):
        self.make([3] * 11, [5, 11])
        self.speech(0, 'first-fragment', 'When I said')
        self.speech(10, 'later-fragment', 'you should wait.')
        with self.assertRaisesRegex(ValueError, 'INDIVISIBLE|EXCEEDS|SENTENCE'):
            self.propose()

    def test_complete_short_answer_across_silence_does_not_force_all_into_one_atom(self):
        self.make([3] * 11, [5, 11])
        self.speech(0, 'answer', 'Yes.')
        self.speech(10, 'next-answer', 'Wait.')
        result = self.propose()
        self.assertEqual(result['after_segments'], 2)
        self.assertTrue(all(0 < seconds <= 30 for seconds in result['durations']))

    def test_repeated_action_source_is_one_atom_not_two_independent_copies(self):
        shots = self.make([3] * 11, [5, 11])
        shots[-1]['action_ids'].append(shots[0]['action_ids'][0])
        with self.assertRaisesRegex(ValueError, 'INDIVISIBLE|EXCEEDS'):
            self.propose()

    def test_actual_continue_chain_is_kept_and_never_relabelled_as_cut(self):
        shots = self.make([1] * 6, [2, 4, 6]); self.p['config']['segment_max'] = 4
        for index in (1, 2, 4, 5): shots[index]['photography']['relation'] = 'continue'
        # This person was already recurring across the original segments.
        before_photos = [copy.deepcopy(s['photography']) for s in shots]
        result = self.propose(); segments = result['candidate']['segments']
        self.assertEqual(result['durations'], [3, 3])
        self.assertEqual([s['photography'] for s in self.flat(result['candidate'])], before_photos)
        self.assertTrue(all(s['shots'][0]['photography']['relation'] != 'continue' for s in segments))

    def test_all_source_missing_or_all_shots_unanchored_blocks_without_invention(self):
        for empty_units in (False, True):
            with self.subTest(empty_units=empty_units):
                shots = self.make([2] * 15, [10, 15])
                for shot in shots: shot['action_ids'] = []
                if empty_units: self.b['story_units'] = []
                before = copy.deepcopy(self.b)
                with self.assertRaisesRegex(ValueError, 'SOURCE'):
                    self.propose()
                self.assertEqual(self.b, before)

    def test_silent_reaction_without_own_source_reference_inside_anchored_chain_is_legal(self):
        shots = self.make([2] * 15, [10, 15])
        for shot in shots[1:-1]: shot['action_ids'] = []
        result = self.propose()
        self.assertEqual(result['durations'], [30])
        self.assertEqual(len(self.flat(result['candidate'])), 15)

    def test_explicit_static_source_context_can_anchor_an_otherwise_silent_chain(self):
        for kind in ('static-context', 'source-graphic'):
            with self.subTest(kind=kind):
                shots = self.make([2] * 15, [10, 15])
                source_id = shots[0]['action_ids'][0]
                for shot in shots: shot['action_ids'] = []
                if kind == 'static-context': shots[0]['source_context_ids'] = [source_id]
                else:
                    shots[0]['environment'] = {'kind': 'source_graphic', 'source_ids': [source_id]}
                    shots[0]['visible_ids'] = []; shots[0]['resource_ids'] = []
                    shots[0]['space'] = 'Existing source graphic opening'
                result = self.propose()
                self.assertEqual(result['durations'], [30])
                field = (self.flat(result['candidate'])[0]['source_context_ids'] if kind == 'static-context'
                         else self.flat(result['candidate'])[0]['environment']['source_ids'])
                self.assertEqual(field, [source_id])

    def test_unknown_static_source_context_is_not_ignored(self):
        for kind in ('static-context', 'source-graphic'):
            with self.subTest(kind=kind):
                shots = self.make([2] * 15, [10, 15])
                if kind == 'static-context': shots[0]['source_context_ids'] = ['other-source']
                else: shots[0]['environment'] = {'kind': 'source_graphic', 'source_ids': ['other-source']}
                with self.assertRaisesRegex(ValueError, 'SOURCE'):
                    self.propose()

    def test_episode_boundary_is_retained_even_when_combined_seconds_fit(self):
        self.make([2] * 10, [5, 10])
        self.b['segments'][1].update(id='EP02_A', episode='02', label='A')
        opening = self.b['segments'][1]['shots'][0]
        opening['continuity'].update(mode='opening', **{'from': None})
        opening['photography']['relation'] = 'opening'
        for unit in self.b['story_units'][5:]: unit['episode'] = '02'
        self.b['appearances']['entities'][0]['segments'] = ['EP01_A', 'EP02_A']
        self.p['target_episodes'] = ['01', '02']
        result = self.propose()
        self.assertEqual(result['after_segments'], 2)
        self.assertEqual([s['episode'] for s in result['candidate']['segments']], ['01', '02'])
        self.assertEqual(result['durations'], [10, 10])

    def test_unknown_or_wrong_episode_source_blocks(self):
        for problem in ('unknown', 'wrong-episode'):
            with self.subTest(problem=problem):
                shots = self.make([2] * 15, [10, 15])
                if problem == 'unknown': shots[0]['action_ids'] = ['foreign-source']
                else: self.b['story_units'][0]['episode'] = '99'
                with self.assertRaisesRegex(ValueError, 'SOURCE'):
                    self.propose()

    def test_other_drama_container_cannot_be_repacked_as_this_project(self):
        for container in ('resources', 'batch'):
            with self.subTest(container=container):
                self.make([2] * 15, [10, 15])
                (self.r if container == 'resources' else self.b)['project_id'] = 'other-drama'
                with self.assertRaisesRegex(ValueError, 'PROJECT|IDENTITY'):
                    self.propose()

    def test_invalid_limit_and_duration_do_not_silently_change_seconds(self):
        for key in ('limit', 'duration'):
            for bad in (False, 0, -1, float('nan'), float('inf')):
                with self.subTest(key=key, bad=bad):
                    shots = self.make([2] * 15, [10, 15])
                    if key == 'limit': self.p['config']['segment_max'] = bad
                    else: shots[0]['duration'] = bad
                    with self.assertRaisesRegex(ValueError, 'INVALID'):
                        self.propose()

    def test_legacy_opening_without_declared_original_state_is_not_invented(self):
        shots = self.make([2] * 15, [10, 15])
        shots[0].pop('state_facts')
        self.b['segments'][0]['continuation'].pop('state')
        before = copy.deepcopy(self.b)
        with self.assertRaisesRegex(ValueError, 'OPENING_STATE'):
            self.propose()
        self.assertEqual(self.b, before)

    def test_empty_existing_segment_is_rejected_as_invalid_input(self):
        self.make([2] * 15, [10, 15])
        self.b['segments'][0]['shots'] = []
        with self.assertRaisesRegex(ValueError, 'SEGMENTS_INVALID'):
            self.propose()

    def test_single_segment_person_visible_offscreen_or_speaking_does_not_gain_asset_needs(self):
        for route in ('visible', 'offscreen', 'speaking'):
            with self.subTest(route=route):
                shots = self.make([2] * 24, [8, 16, 24])
                for index in (8, 15):
                    if route == 'visible': shots[index]['visible_ids'].append('b')
                    elif route == 'offscreen': shots[index]['visibility']['offscreen_ids'].append('b')
                    else: self.speech(index, 'oneoff-%02d' % index, 'Yes.', speaker='b')
                self.b['appearances']['entities'].append({'entity_id': 'b', 'segments': ['EP01_B']})
                result = self.propose()
                from workflow_contract import actual_appearances
                self.assertEqual(len(actual_appearances(result['candidate'])['b']), 1)
                self.assertEqual(result['after_segments'], 3)

    def test_changed_boundaries_revoke_old_adopted_tail_and_batch_signatures(self):
        self.make([2] * 15, [10, 15])
        self.b['segments'][1]['continuation'].update(use=True, status='adopted', provenance={'project_id': self.p['project_id']},
            frame={'path': 'old.png', 'sha256': 'old'}, video={'path': 'old.mp4'}, adoption_evidence={'path': 'old-proof.json'})
        self.b['reviews'] = {'root': {'status': 'reviewed'}}
        self.b['sentence_boundary_reviews'] = {'EP01_B': {'status': 'reviewed', 'subject_sha256': 'old'}}
        before = copy.deepcopy(self.b); result = self.propose(); candidate = result['candidate']
        self.assertTrue(result['changed']); self.assertEqual(self.b, before)
        self.assertEqual(candidate.get('reviews', {}), {})
        self.assertEqual(candidate.get('sentence_boundary_reviews', {}), {})
        self.assertNotEqual(candidate.get('appearances', {}).get('status'), 'reviewed')
        for seg in candidate['segments']:
            continuation = seg['continuation']
            self.assertFalse(continuation['use'])
            self.assertNotEqual(continuation.get('status'), 'adopted')
            for key in ('frame', 'video', 'adoption_evidence', 'provenance'):
                self.assertNotIn(key, continuation)

    def test_only_design_reviews_whose_signed_inputs_changed_are_invalidated(self):
        shots = self.make([2] * 15, [10, 15]); items = {r['id']: r for r in self.r['items']}
        for shot in shots:
            shot['photography']['design_review'] = dict(status='reviewed', reviewer='Synthetic original reviewer',
                reason='Original design inputs only', subject_sha256=columns.design_subject(shot, items))
        result = self.propose(); after = self.flat(result['candidate']); changed = 0; unchanged = 0
        for old, new in zip(shots, after):
            if columns.design_subject(old, items) != columns.design_subject(new, items):
                changed += 1
                self.assertNotEqual(new['photography'].get('design_review', {}).get('status'), 'reviewed')
            else:
                unchanged += 1
                self.assertEqual(new['photography']['design_review'], old['photography']['design_review'])
        self.assertGreater(changed, 0); self.assertGreater(unchanged, 0)

    def test_candidate_is_deterministic_input_immutable_and_shot_payloads_preserved(self):
        self.make([2] * 21, [7, 14, 21])
        before = copy.deepcopy((self.p, self.r, self.b, self.n))
        first = self.propose(); second = self.propose()
        self.assertEqual(first, second)
        self.assertEqual((self.p, self.r, self.b, self.n), before)
        self.assertEqual(first['status'], 'SEGMENT_PLAN_NOT_REVIEWED')
        self.assertFalse(first['quality_verified_by_tool'])
        old = self.flat(self.b); new = self.flat(first['candidate'])
        self.assertEqual(len(old), len(new))
        for original, proposed in zip(old, new):
            # Only source addresses and review currency may change with the partition.
            a, b = copy.deepcopy(original), copy.deepcopy(proposed)
            a['continuity'].pop('from', None); b['continuity'].pop('from', None)
            a['photography'].pop('design_review', None); b['photography'].pop('design_review', None)
            self.assertEqual(a, b)
        self.assertEqual(sum(s['duration'] for s in old), sum(s['duration'] for s in new))
        self.assertEqual(len(first['shot_mapping']), len(old))
        self.assertEqual(len(set(first['shot_mapping'].values())), len(old))

    def test_cli_preview_leaves_task_bytes_untouched_and_writes_only_fresh_report(self):
        with tempfile.TemporaryDirectory(prefix='SYNTHETIC-reflow-') as folder:
            root = Path(folder); fixture = fixed_fixture(root / 'task')
            paths = [fixture.pp, fixture.rp, fixture.bp, fixture.script, fixture.name_file]
            before = {str(path): path.read_bytes() for path in paths}
            report = root / 'segment-plan.json'
            command = [sys.executable, '-B', '-X', 'utf8', str(pw.PACKAGE / 'scripts' / 'prompt_workflow.py'),
                       'segment-plan', '--project', str(fixture.pp), '--report', str(report)]
            result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            body = json.loads(report.read_text(encoding='utf-8'))
            self.assertEqual(body['status'], 'SEGMENT_PLAN_NOT_REVIEWED')
            self.assertEqual(body['project_id'], fixture.pid)
            self.assertEqual({str(path): path.read_bytes() for path in paths}, before)
            self.assertFalse(body['quality_verified_by_tool'])
            self.assertTrue(body['changed'])
            self.assertEqual(body['candidate']['segments'][0]['continuation']['state'],
                             fixture.b['segments'][0]['continuation']['state'])
            self.assertFalse(any('state_facts' in shot for shot in self.flat(body['candidate'])))
            original_report = report.read_bytes()
            again = subprocess.run(command, capture_output=True, text=True, encoding='utf-8')
            self.assertNotEqual(again.returncode, 0)
            self.assertEqual(report.read_bytes(), original_report)
            self.assertEqual({str(path): path.read_bytes() for path in paths}, before)


if __name__ == '__main__': unittest.main()
