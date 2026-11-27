"""Synthetic repair regressions: real check/render, never source/media acceptance."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from test_workflow import Fixture, w


class ContentRepair167Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='content-repair-')
        self.root = Path(self.tmp.name)
        self.f = Fixture(self.root / 'fixture')

    def tearDown(self):
        self.tmp.cleanup()

    def render(self, seg=None):
        self.f.save()
        self.f.p['_path'] = str(self.f.pp)
        return w.render_segment(self.f.p, self.f.r, self.f.b, seg or self.f.b['segments'][0])

    def mixed(self):
        a, b = self.f.b['segments']
        shot = a['shots'][0]
        voice = copy.deepcopy(b['shots'][0]['speech'][0])
        shot['speech'][0]['window_end'] = 1
        voice.update(window_start=1, window_end=2)
        shot['speech'].append(voice)
        return a

    def test_direct_preview_rejects_sequential_vo_and_live_collision(self):
        a = self.mixed()
        with self.assertRaises(w.VisualReferenceError) as e:
            self.render(a)
        self.assertEqual(e.exception.code, 'NARRATION_DIALOGUE_COLLISION')
        self.assertIn('EP01_A/shot01', e.exception.where)

    def test_normal_check_reports_collision_not_crash_or_green(self):
        self.mixed()
        self.f.save()
        result = w.check(self.f.pp)
        self.assertIn('NARRATION_DIALOGUE_COLLISION', {r['code'] for r in result['errors']})
        self.assertFalse(result['semantic_verified_by_tool'])

    def test_separate_shots_preserve_vo_then_live_source(self):
        a, b = self.f.b['segments']
        text_a, text_b = self.render(a), self.render(b)
        self.assertIn(w.MOUTH, text_a)
        self.assertNotIn(w.MOUTH, text_b)
        self.assertEqual(self.f.errors(), set())

    def test_same_segment_voice_crossing_shots_is_legal(self):
        a = self.f.b['segments'][0]
        self.assertEqual(a['shots'][0]['speech'][0]['unit_id'], a['shots'][1]['speech'][0]['unit_id'])
        self.assertEqual(self.f.errors(), set())
        self.assertIn('旁白：', self.render(a))

    def test_last_shot_unbound_prop_is_caught_without_successor(self):
        last = self.f.b['segments'][-1]['shots'][-1]
        last['resource_ids'].remove('r3')
        last['continuity']['end_state'] = 'Image1001仍持Prop3001。'
        self.f.save()
        self.assertIn('UNDECLARED_OR_WRONG_ROLE_CODE', self.f.errors())

    def test_offscreen_prop_context_is_enough_without_new_visibility(self):
        last = self.f.b['segments'][-1]['shots'][-1]
        last['resource_ids'].remove('r3')
        last['continuity']['end_state'] = 'Image1001仍持Prop3001，纸在画外持续。'
        before = copy.deepcopy(last['visible_ids'])
        self.f.save()
        self.assertIn('UNDECLARED_OR_WRONG_ROLE_CODE', self.f.errors())
        last['context_resource_ids'] = ['r3']
        self.f.save()
        self.assertEqual(self.f.errors(), set())
        self.render(self.f.b['segments'][-1])
        self.assertEqual(last['visible_ids'], before)

    def test_visible_and_context_reference_roles_cannot_overlap(self):
        sh = self.f.b['segments'][0]['shots'][0]
        sh['context_resource_ids'] = ['r3']
        codes = {r['code'] for r in w.column_contract.findings(
            {'workflow_contract_version': '1.6.7-a'}, self.f.r, self.f.b)}
        self.assertIn('COLUMN_RESOURCE_ROLE_OVERLAP', codes)

    def test_action_timing_speech_and_purpose_changes_stale_design(self):
        sh = copy.deepcopy(self.f.b['segments'][0]['shots'][0])
        original = w.column_contract.design_subject(sh)
        cases = [('purpose', '落座后看证据'), ('duration', 2.4),
                 ('action_ids', ['new-source-action']),
                 ('speech', [dict(sh['speech'][0], window_end=1.8)])]
        for key, value in cases:
            with self.subTest(key=key):
                changed = copy.deepcopy(sh)
                changed[key] = value
                self.assertNotEqual(original, w.column_contract.design_subject(changed))

    def test_photo_reason_change_stales_design_but_review_note_does_not(self):
        sh = copy.deepcopy(self.f.b['segments'][0]['shots'][0])
        sh.setdefault('photography', {})['reason'] = '观察原手部动作'
        old = w.column_contract.design_subject(sh)
        sh['photography']['reason'] = '现在观察完整落座过程'
        self.assertNotEqual(old, w.column_contract.design_subject(sh))
        old = w.column_contract.design_subject(sh)
        sh['photography']['design_review'] = {'status': 'reviewed', 'reason': 'bookkeeping'}
        self.assertEqual(old, w.column_contract.design_subject(sh))

    def test_existing_ledger_contains_full_voice_and_action_context(self):
        self.f.save()
        target = next(t for t in w.continuity_targets(self.f.pp) if t['target']=='shot:EP01_A/shot01')
        fields = target['fields']
        for key in ('purpose', 'duration', 'photography', 'speech', 'source_actions'):
            self.assertIn('current.'+key, fields)
        speech = json.loads(fields['current.speech'])[0]
        u = next(u for u in self.f.b['story_units'] if u['id']==speech['unit_id'])
        self.assertEqual(speech['source_unit']['text'], u['text'])
        self.assertEqual(json.loads(fields['current.source_actions'])[0]['id'], self.f.b['segments'][0]['shots'][0]['action_ids'][0])

    def test_missing_actual_photography_or_voice_context_cannot_sign(self):
        self.f.reviews()
        q = w.resolve(self.f.b['reviews']['continuity']['evidence'], self.f.pp.parent)
        original = w.load(q)
        for domain, key in [('position', 'current.photography'), ('hands', 'current.photography'),
                            ('gaze', 'current.purpose'), ('continuity', 'current.speech'),
                            ('continuity', 'current.duration'), ('continuity', 'current.source_actions')]:
            with self.subTest(domain=domain, key=key):
                report = copy.deepcopy(original)
                row = next(r for r in report['items'] if r['target']=='shot:EP01_B/shot01')
                row['checks'][domain]['checked_text'].pop(key)
                w.write(q, report)
                self.f.b['reviews']['continuity']['evidence'] = w.ref(q, self.f.pp.parent)
                self.f.save()
                self.assertIn('CONTINUITY_CROSS_FIELD_EVIDENCE_REQUIRED', self.f.errors('delivery'))

    def test_pending_media_cannot_launder_known_text_defect(self):
        self.f.reviews()
        q = w.resolve(self.f.b['reviews']['continuity']['evidence'], self.f.pp.parent)
        report = w.load(q)
        row = report['quality']['segments'][0]
        row['issues'] = [{'status': 'pending', 'reason': '半落座直接已坐稳；缺视频不抹去文字缺口'}]
        w.write(q, report)
        self.f.b['reviews']['continuity']['evidence'] = w.ref(q, self.f.pp.parent)
        self.f.save()
        self.assertIn('QUALITY_ISSUES_UNRESOLVED', self.f.errors('delivery'))


if __name__ == '__main__':
    unittest.main()
