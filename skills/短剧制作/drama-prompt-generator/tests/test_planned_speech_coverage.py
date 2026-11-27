"""Planned-window controls; the 06A projection is text evidence, not media."""
import tempfile
import unittest
from pathlib import Path

from test_workflow import Fixture, w
from production_contract import planned_speech_coverage, speech_gap_findings
import quality_contract as qc


def unit(uid, kind):
    return {'id': uid, 'type': kind, 'text': 'xy'}


def sp(uid, a=None, b=None):
    result = {'unit_id': uid, 'start': 0, 'end': 2}
    if a is not None: result.update(window_start=a, window_end=b)
    return result


def batch(shots, units, episode='01'):
    return {'story_units': units, 'segments': [{'id': 'EP01_A', 'episode': episode, 'shots': shots}]}


class CoverageTests(unittest.TestCase):
    def coverage(self, b): return planned_speech_coverage(b)['segments'][0]

    def test_frozen_06a_text_projection_no_invented_windows(self):
        # Shot boundaries and voice types from frozen execution TXT; windows inside shots unknown.
        durations = [1.8, 1.6, 2.4, 1.8, 1.8, 1.7, 2.5, 2.6, 2.0, 2.4, 2.9, 2.7, 2.7]
        units = [unit('d'+str(i), 'dialogue') for i in range(3)] + [unit('v'+str(i), 'vo') for i in range(4)]
        shots = [{'duration': d, 'speech': []} for d in durations]
        for i in range(6, 13): shots[i]['speech'] = [sp(units[i-6]['id'])]
        b = batch(shots, units)
        self.assertEqual(speech_gap_findings(b), [])
        row = self.coverage(b)
        self.assertEqual(row['language']['uncovered'], [{'start': 0.0, 'end': 11.1, 'position': 'start'}])
        self.assertEqual(row['vo']['uncovered'], [{'start': 0.0, 'end': 18.2, 'position': 'start'}])
        self.assertEqual(row['language']['unknown'], [[11.1, 28.9]])
        self.assertEqual(row['vo']['unknown'], [[18.2, 28.9]])
        self.assertEqual(row['language']['first_start_status'], 'unknown')

    def test_continuous_voice_across_cuts_and_segments(self):
        b = batch([{'duration': 2, 'speech': [sp('v', 0, 2)]}], [unit('v', 'vo')])
        b['segments'].append({'id':'EP01_B','episode':'01','shots':[{'duration':2,'speech':[sp('v',0,2)]}]})
        ep = planned_speech_coverage(b)['episodes'][0]
        self.assertEqual(ep['vo']['covered'], [[0.0, 4.0]])
        self.assertEqual(ep['vo']['uncovered'], [])

    def test_dialogue_is_not_vo_and_pause_is_not_an_error(self):
        b = batch([{'duration': 2, 'speech': [sp('d', 0, 1)]}, {'duration': 2, 'speech': []},
                   {'duration': 2, 'speech': [sp('v', 1, 2)]}], [unit('d', 'dialogue'), unit('v', 'vo')])
        row = self.coverage(b)
        self.assertEqual(row['language']['first_start'], 0)
        self.assertEqual(row['vo']['first_start'], 5)
        self.assertEqual(row['language']['uncovered'][0], {'start': 1, 'end': 5, 'position': 'middle'})
        self.assertEqual(row['vo']['uncovered'][0]['end'], 5)
        self.assertEqual(speech_gap_findings(b), [])

    def test_unknown_before_known_and_unknown_type(self):
        b = batch([{'duration':2,'speech':[sp('v')]}, {'duration':2,'speech':[sp('v',0,1)]}], [unit('v','vo')])
        row = self.coverage(b)['vo']
        self.assertEqual(row['first_known_start'], 2)
        self.assertIsNone(row['first_start'])
        self.assertEqual(row['first_start_status'], 'unknown')
        b['segments'][0]['shots'][0]['speech'] = [sp('missing',0,1)]
        self.assertEqual(self.coverage(b)['vo']['unknown'], [[0.0, 2.0]])

    def test_overlap_cut_actions_and_invalid_scope(self):
        b = batch([{'duration':2,'speech':[], 'action_ids':['person']},
                   {'duration':2,'speech':[], 'action_ids':['prop']},
                   {'duration':2,'speech':[sp('v',0,2), sp('d',1,2)]}], [unit('v','vo'),unit('d','dialogue')])
        row = self.coverage(b)
        self.assertEqual(row['language']['uncovered'][0]['end'], 4)
        self.assertEqual(row['language']['covered'], [[4.0, 6.0]])
        b['segments'][0]['shots'][0]['duration'] = None
        self.assertEqual(self.coverage(b)['status'], 'unknown')
        b['segments'][0]['episode'] = []
        self.assertEqual(planned_speech_coverage(b)['status'], 'unknown')

    def test_quality_binding_and_legacy_check_diagnostic(self):
        with tempfile.TemporaryDirectory(prefix='speech-coverage-') as tmp:
            f = Fixture(Path(tmp)/'fixture')
            self.assertEqual(f.p['config']['speech_coverage_contract'], qc.COVERAGE_PROTOCOL)
            f.save()
            targets = w.continuity_targets(f.pp)
            new = qc.template(w, f.pp, targets)
            self.assertIn('speech_coverage', new['segments'][0])
            before = new['segments'][0]['subject_sha256']
            tampered = {'quality': new}
            tampered['quality']['segments'][0]['speech_coverage']['vo']['covered'] = []
            errors = []
            qc.validate(w, f.pp, tampered, targets, lambda code, *args: errors.append(code), lambda *args: None)
            self.assertIn('QUALITY_SUBJECT_STALE', errors)
            f.b['segments'][0]['shots'][0]['speech'][0]['window_start'] += .1
            f.save()
            changed = qc.template(w, f.pp, w.continuity_targets(f.pp))
            self.assertNotEqual(before, changed['segments'][0]['subject_sha256'])
            f.p['config'].pop('speech_coverage_contract')
            f.save()
            old = qc.template(w, f.pp, w.continuity_targets(f.pp))
            self.assertNotIn('speech_coverage_contract', old['standard'])
            self.assertNotIn('speech_coverage', old['segments'][0])
            self.assertEqual(old['standard']['criteria'], qc.CRITERIA)
            self.assertIn('planned_speech_coverage', w.check(f.pp))

    def test_legacy_review_remains_valid_without_binding(self):
        with tempfile.TemporaryDirectory(prefix='speech-legacy-') as tmp:
            f = Fixture(Path(tmp)/'fixture')
            f.p['config'].pop('speech_coverage_contract')
            f.save()
            f.reviews()
            self.assertEqual(f.errors('delivery'), set())
            report = w.check(f.pp, 'delivery')
            self.assertEqual(report['planned_speech_coverage']['status'], 'planned_windows_only')


if __name__ == '__main__': unittest.main()
