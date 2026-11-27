import contextlib
import copy
import json
import unittest
from unittest import mock

import test_controller as base

c = base.c


class BindingCorrectionTest(unittest.TestCase):
    def setUp(self):
        self.fixture = base.TestController()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.s = self.fixture.s
        self.ref = self.fixture.ref
        self.counter = 0
        self.s['settings']['platform_project_id'] = 'synthetic'
        self.rows = [
            {'id': 'E1', 'kind': 'prompt', 'scope': ['01'], 'required': True, 'dependencies': ['I1'], 'seconds': 2, 'expected_file': self.ref, 'rendered_file': self.ref},
            {'id': 'E2', 'kind': 'prompt', 'scope': ['02'], 'required': True, 'dependencies': [], 'seconds': 2, 'expected_file': self.ref, 'rendered_file': self.ref},
            {'id': 'I1', 'kind': 'image', 'code': 'C1', 'entity': 'person'},
        ]
        self.inv = {'entries': self.rows, 'episodes': ['01', '02']}
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(mock.patch.object(c, 'ready', return_value=self.inv))
        self.stack.enter_context(mock.patch.object(c, 'validate_inventory', return_value=self.inv))
        self.stack.enter_context(mock.patch.object(c, 'check_review', return_value={'file': self.ref}))
        self.old = self.make_binding('480p')
        self.s['bindings']['E1'] = copy.deepcopy(self.old)
        self.s['claims']['worker'] = {'resources': ['budget']}

    def put(self, value):
        self.counter += 1
        path = self.fixture.root / ('binding-test-%s.json' % self.counter)
        path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf8')
        return {'path': str(path), 'sha256': c.digest(path)}

    def unit(self, quality='720p', sid='E1'):
        references = [{'id': 'I1', 'code': 'C1', 'entity': 'person', 'native_id': 'native-image', 'file_sha256': self.ref['sha256'], 'readback': True, 'evidence': self.ref}] if sid == 'E1' else []
        return {'id': sid, 'series_id': 'series', 'storyboard_id': 'card', 'readback': True, 'evidence': self.ref, 'references': references, 'model': '九梦2.5 Pro', 'quality': quality, 'seconds': 2, 'quoted_cost': '1', 'settings_evidence': self.ref, 'saved_prompt': self.ref, 'prompt_projection_sha256': self.ref['sha256']}

    def make_binding(self, quality='720p', *, units=None, project='fixture', platform='synthetic', valid_review=True):
        units = units or [self.unit(quality)]
        receipt = self.put({'project_id': project, 'platform_project_id': platform, 'segments': units})
        subject = receipt['sha256']
        person = {'observation': 'synthetic', 'version': subject, 'at': '2026-01-01T11:00:00Z', 'evidence': self.ref}
        review = self.put({'project_id': 'fixture', 'subject_sha256': subject if valid_review else '0' * 64, 'scope': [u['id'] for u in units], 'evidence_kind': 'native_node', 'observation': 'synthetic', 'evidence': self.ref, 'author': 'a', 'author_review': dict(person, reviewer='a'), 'main_review': dict(person, reviewer='b'), 'partner_review': dict(person, reviewer='c'), 'discussion_at': '2026-01-01T12:00:00Z', 'discussion': 'synthetic', 'open_issues': []})
        return {'receipt': receipt, 'review': review}

    def correction(self, binding):
        return dict(binding, previous_binding_sha256=c.semantic_hash(self.old))

    def assert_blocked_unchanged(self, binding, reason):
        before = copy.deepcopy(self.s)
        with self.assertRaisesRegex(ValueError, reason):
            c.execute(self.s, 'binding', self.correction(binding))
        self.assertEqual(self.s, before)

    def test_correct_and_reserve_current_quality_preserving_history(self):
        self.s['reservations']['old'] = {'kind': 'video', 'logical_id': 'E1', 'status': 'failed', 'charged': '4', 'amount': '4', 'design_sha256': c.authoritative_design(self.s, self.rows[0], 'video', {})}
        previous_reservations = copy.deepcopy(self.s['reservations'])
        new = self.make_binding()
        self.assertEqual(c.validate_binding(self.s, self.old, 'E1')['segments'][0]['quality'], '480p')
        result = c.execute(self.s, 'binding', self.correction(new))
        self.assertEqual(result['binding'], 'NATIVE_READBACK_CORRECTED')
        self.assertEqual(self.s['bindings']['E1'], new)
        self.assertEqual(self.s['binding_history'][0], {'segment': 'E1', 'binding': self.old, 'replacement': new})
        self.assertEqual(self.s['reservations'], previous_reservations)
        self.assertEqual(c.validate_binding(self.s, new, 'E1')['segments'][0]['quality'], '720p')
        self.assertEqual(c.validate_binding(self.s, self.s['binding_history'][0]['binding'], 'E1')['segments'][0]['quality'], '480p')
        unbound = copy.deepcopy(self.s); del unbound['bindings']['E1']
        with self.assertRaisesRegex(ValueError, 'NATIVE_GENERATION_SETTINGS_MISMATCH'): c.execute(unbound, 'binding', self.old)
        quote = {'project_id': 'fixture', 'platform_project_id': 'synthetic', 'logical_id': 'E1', 'kind': 'video', 'amount': '1', 'reviewer': 'synthetic', 'observation': 'synthetic', 'observed_at': '2026-01-01T12:00:00Z', 'evidence': self.ref, 'model': '九梦2.5 Pro', 'quality': '720p', 'seconds': 2}
        request = {'kind': 'video', 'logical_id': 'E1', 'owner': 'worker', 'amount': '1', 'authorization': self.ref, 'design_sha256': c.authoritative_design(self.s, self.rows[0], 'video', {}), 'quote_evidence': self.put(quote)}
        with self.assertRaisesRegex(ValueError, 'RESERVATION_QUOTE_MISMATCH'):
            c.execute(self.s, 'reserve', dict(request, quote_evidence=self.put(dict(quote, quality='480p'))))
        self.assertEqual(c.execute(self.s, 'reserve', request)['status'], 'reserved')
        self.assertEqual(self.s['reservations']['old'], previous_reservations['old'])

    def test_same_model_alias_preserves_both_original_receipts(self):
        self.old = self.make_binding(units=[dict(self.unit('480p'), model='9梦2.5pro')])
        self.s['bindings']['E1'] = copy.deepcopy(self.old)
        self.assert_blocked_unchanged(self.make_binding(units=[dict(self.unit(), model='different')]), 'GENERATION_SETTINGS_MISMATCH')
        new = self.make_binding()
        c.execute(self.s, 'binding', self.correction(new))
        old_receipt = c.validate_binding(self.s, self.s['binding_history'][0]['binding'], 'E1')
        new_receipt = c.validate_binding(self.s, self.s['bindings']['E1'], 'E1')
        self.assertEqual(old_receipt['segments'][0]['model'], '9梦2.5pro')
        self.assertEqual(new_receipt['segments'][0]['model'], '九梦2.5 Pro')

    def test_multicard_history_and_existing_generated_media_are_preserved(self):
        old = self.make_binding(units=[self.unit('480p'), self.unit('480p', 'E2')])
        self.old = old
        self.s['bindings'] = {'E1': copy.deepcopy(old), 'E2': copy.deepcopy(old)}
        self.s['reservations']['done'] = {'kind': 'video', 'logical_id': 'E1', 'status': 'succeeded', 'quality_status': 'adopted', 'amount': '3', 'charged': '3'}
        self.s['reservations']['other-pending'] = {'kind': 'video', 'logical_id': 'E2', 'status': 'reserved', 'amount': '2', 'charged': None}
        self.s['raw']['E1'] = {'video': {'reservation_id': 'done', 'file': self.ref}}
        before_reservations = copy.deepcopy(self.s['reservations'])
        before_raw = copy.deepcopy(self.s['raw'])
        c.execute(self.s, 'binding', self.correction(self.make_binding()))
        self.assertEqual(self.s['bindings']['E2'], old)
        self.assertEqual(self.s['reservations'], before_reservations)
        self.assertEqual(self.s['raw'], before_raw)
        self.assertEqual(c.validate_binding(self.s, old, 'E1')['segments'][0]['quality'], '480p')
        self.assertEqual(c.validate_binding(self.s, old, 'E2')['segments'][1]['quality'], '480p')

    def test_cannot_change_target_script_reference_or_review(self):
        for key, value, reason in [('series_id', 'other', 'IDENTITY_CHANGED'), ('storyboard_id', 'other', 'IDENTITY_CHANGED'), ('prompt_projection_sha256', '0' * 64, 'PROMPT_READBACK_MISMATCH')]:
            with self.subTest(key=key):
                unit = self.unit(); unit[key] = value
                self.assert_blocked_unchanged(self.make_binding(units=[unit]), reason)
        unit = self.unit(); unit['references'][0]['native_id'] = 'other'
        self.assert_blocked_unchanged(self.make_binding(units=[unit]), 'IDENTITY_CHANGED')
        self.assert_blocked_unchanged(self.make_binding(project='other'), 'PLATFORM_BINDING_TARGET_MISMATCH')
        self.assert_blocked_unchanged(self.make_binding(platform='other'), 'PLATFORM_BINDING_TARGET_MISMATCH')
        self.assert_blocked_unchanged(self.make_binding(valid_review=False), 'NATIVE_INDEPENDENT_REVIEW_REQUIRED')
        self.assert_blocked_unchanged(self.make_binding(units=[self.unit(), self.unit('480p', 'E2')]), 'SINGLE_SEGMENT_REQUIRED')
        self.assert_blocked_unchanged(self.make_binding(units=[self.unit('480p', 'E2')]), 'PREVIOUS_MISMATCH')

    def test_stale_fingerprint_and_unresolved_tasks_cannot_change_state(self):
        new = self.make_binding()
        stale = dict(new, previous_binding_sha256='0' * 64)
        before = copy.deepcopy(self.s)
        with self.assertRaisesRegex(ValueError, 'PREVIOUS_MISMATCH'): c.execute(self.s, 'binding', stale)
        self.assertEqual(self.s, before)
        for status, quality_status in [('reserved', None), ('succeeded', 'pending')]:
            self.s['reservations']['inflight'] = {'kind': 'video', 'logical_id': 'E1', 'status': status, 'quality_status': quality_status, 'amount': '2', 'charged': None}
            self.assert_blocked_unchanged(new, 'UNRESOLVED_TASK')
        del self.s['reservations']['inflight']
        c.execute(self.s, 'binding', self.correction(new))
        before = copy.deepcopy(self.s)
        with self.assertRaisesRegex(ValueError, 'PREVIOUS_MISMATCH'): c.execute(self.s, 'binding', self.correction(new))
        self.assertEqual(self.s, before)


if __name__ == '__main__':
    unittest.main()
