"""Synthetic event-prefix controls; no listening or language-quality certification."""
import contextlib
import copy
import io
import re
import unittest
from pathlib import Path

from test_first_draft import inputs
import first_draft as d
from production_contract import speech_gap_findings


class GenerationSpeechPrefix(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.items = {r['id']: r for r in self.r['items']}
        self.first = copy.deepcopy(self.scene['events'][0]['shots'][0])
        self.raw = copy.deepcopy(self.first)
        self.raw['changes'] = {}
        self.event = {'unit_ids': ['u1'], 'shots': [self.first]}
        self.select('La infección ha afectado al sistema nervioso.', 24)

    def select(self, text, stop, gap=.3):
        self.b['story_units'][0]['text'] = text
        a, b = self.first['speech'][0], self.raw['speech'][0]
        a.update(start=0, end=stop, window_start=0, window_end=2.4-gap)
        b.update(start=stop, end=len(text), window_start=0, window_end=2.4)
        self.units = {u['id']: u for u in self.b['story_units']}

    def prepare(self, **kwargs):
        return d.prepare_shot(self.raw, self.scene['initial_state'], self.n, self.items,
            self.scene, units=self.units, event=self.event, batch=self.b, **kwargs)

    def full_probe(self):
        return dict(self.b, segments=[{'id': 'synthetic-prefix', 'shots': self.event['shots']+[self.raw]}])

    def test_legacy_exposes_actual_late_gap_but_keeps_its_old_view(self):
        view = d.prepare_shot(self.raw, self.scene['initial_state'], self.n, self.items,
            self.scene, units=self.units, event=self.event)
        self.assertNotIn('speech_gap_findings', view)
        self.assertEqual(speech_gap_findings(self.full_probe())[0]['level'], 'error')

    def test_known_tail_gaps_reject_without_mutating_current_or_prefix(self):
        for gap in (.1, .3, .6):
            with self.subTest(gap=gap):
                self.select(self.b['story_units'][0]['text'], 24, gap)
                before = copy.deepcopy((self.raw, self.event, self.b, self.scene['initial_state']))
                with self.assertRaisesRegex(ValueError, 'DRAFT_UNEXPLAINED_IN_SENTENCE_GAP'):
                    self.prepare()
                self.assertEqual((self.raw, self.event, self.b, self.scene['initial_state']), before)

    def test_silent_action_is_not_rejected_until_same_source_resumes(self):
        self.select(self.b['story_units'][0]['text'], 24, 0)
        silent = copy.deepcopy(self.raw); silent['speech'] = []
        resumed = self.raw
        self.raw = silent
        self.assertEqual(self.prepare()['speech_gap_findings'], [])
        for count in (1, 2):
            self.event['shots'] = [self.first] + [copy.deepcopy(silent) for _ in range(count)]
            self.raw = resumed
            with self.assertRaisesRegex(ValueError, 'DRAFT_UNEXPLAINED_IN_SENTENCE_GAP'):
                self.prepare()

    def test_continuous_windows_and_complete_short_sentence_are_legal(self):
        for text, stop, gap in [('La infección ha afectado al sistema nervioso.',24,0),
                                ('Sí. Estoy aquí.',3,.6)]:
            with self.subTest(text=text):
                self.select(text, stop, gap)
                self.assertEqual(self.prepare()['speech_gap_findings'], [])

    def test_real_pause_note_remains_warning_and_cannot_waive_midword(self):
        self.b['speech_pauses'] = {'u1': '叙述者听见门外脚步，短暂停住后接着说完。'}
        rows = self.prepare()['speech_gap_findings']
        self.assertEqual([r['level'] for r in rows], ['warning'])
        self.assertEqual(rows[0]['code'], 'PLANNED_SOURCE_PAUSE_REQUIRES_HUMAN_CHECK')
        self.select('Hola mundo.', 2)
        with self.assertRaisesRegex(ValueError, 'DRAFT_UNEXPLAINED_IN_SENTENCE_GAP'):
            self.prepare()

    def test_ambiguous_abbreviations_still_require_review(self):
        for text, stop in [('Dr. Varela está aquí.',3),('Mrs. Jones arrived.',4),('Wait... come here.',7)]:
            with self.subTest(text=text):
                self.select(text, stop)
                rows = self.prepare()['speech_gap_findings']
                self.assertEqual([(r['code'],r['level']) for r in rows],
                                 [('SPEECH_GAP_SENTENCE_REVIEW_REQUIRED','warning')])

    def test_new_event_has_no_fake_history_final_guard_still_reads_all_events(self):
        self.event['shots'] = []
        self.assertEqual(self.prepare()['speech_gap_findings'], [])
        whole = dict(self.b, segments=[{'id':'earlier','shots':[self.first]},
                                      {'id':'later','shots':[self.raw]}])
        self.assertEqual(speech_gap_findings(whole)[0]['level'], 'error')

    def test_prefix_shape_is_required_only_for_opted_in_path(self):
        for invalid in (None, {}, 'future plan', ['future plan'], [None]):
            self.event['shots'] = invalid
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, 'DRAFT_COMMITTED_SHOTS_REQUIRED'):
                self.prepare()

    def test_actual_template_rejects_before_next_call_commit_and_cannot_reuse_old_view(self):
        blocks = re.findall(r'```python\n(.*?)\n```',
            (Path(__file__).resolve().parents[1]/'assets/write-plan.md').read_text('utf-8'), re.S)
        prepare = next(b for b in blocks if b.startswith('from first_draft import prepare_shot\n'))
        commit = next(b for b in blocks if b.startswith('# writer-commit: next tool invocation'))
        scope = dict(raw=self.raw,row=self.raw,current=copy.deepcopy(self.scene['initial_state']),
            names=self.n,items=self.items,scene=self.scene,units=self.units,batch=self.b,
            previous_camera=None,graphic_frame=None,event=self.event,view={'old':'must clear'},
            project=self.p,resources=self.r,project_path=Path('current-project.json'))
        before = copy.deepcopy((scope['current'],scope['previous_camera'],self.event))
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError,'DRAFT_UNEXPLAINED_IN_SENTENCE_GAP'):
            exec(prepare, scope)
        self.assertIsNone(scope['view'])
        with self.assertRaises(TypeError): exec(commit, scope)
        self.assertEqual((scope['current'],scope['previous_camera'],self.event),before)


if __name__ == '__main__': unittest.main()
