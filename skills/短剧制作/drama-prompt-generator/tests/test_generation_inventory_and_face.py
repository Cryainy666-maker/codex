"""Finite generation-entry controls; no media or semantic acceptance."""
import copy
import unittest

from test_first_draft import inputs, d
import workflow_contract as wc


class GenerationInventory(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]
        self.raw['visible_ids'].append('b')
        self.raw['visibility']['offscreen_ids'] = []
        self.inventory(['a'])

    def inventory(self, people, second=('a',)):
        self.b['coarse_segments'] = [{'id': 'EP01_A', 'episode': '01', 'people': people},
            {'id': 'EP01_B', 'episode': '01', 'people': list(second)}]
        self.b['appearances'] = wc.appearance_template(self.p, self.b)
        self.b['appearances'].update(status='reviewed', reviewer='SYNTHETIC source reader',
            coverage='full_adopted_script', basis='SYNTHETIC current coarse inventory')
        for row in self.b['appearances']['entities']:
            row['basis'] = 'SYNTHETIC source-supported appearance'
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        self.assertEqual(wc.appearance_classification_readiness(self.p, self.b, self.n), [])

    def prepare(self, *, scoped=True):
        items, problems = d.planning_items(self.r)
        self.assertEqual(problems, [])
        kw = dict(project=self.p, batch=self.b, resources=self.r) if scoped else {}
        return d.prepare_shot(self.raw, self.scene['initial_state'], self.n, items,
            self.scene, units={u['id']: u for u in self.b['story_units']},
            event={'unit_ids': ['u1'], 'shots': []}, **kw)

    def test_trusted_inventory_missing_current_visible_person_rejects_both_entries(self):
        before = copy.deepcopy((self.p, self.r, self.b, self.n, self.plan))
        for operation in (self.prepare, lambda: d.compose(self.p, self.r, self.b, self.n, self.plan)):
            with self.subTest(operation=operation), self.assertRaisesRegex(ValueError, 'VISIBLE_PERSON_NOT_IN_CURRENT_INVENTORY:b'):
                operation()
            self.assertEqual((self.p, self.r, self.b, self.n, self.plan), before)

    def test_unused_or_offscreen_identity_and_unknown_classification_keep_boundary(self):
        self.raw['visible_ids'] = ['a']
        self.raw['visibility']['offscreen_ids'] = ['b']
        self.prepare()
        self.n['unused'] = {'name': 'Unused', 'direct_description': 'imageB 静默访客'}
        self.prepare()
        self.raw['visible_ids'].append('b')
        self.raw['visibility']['offscreen_ids'] = []
        self.b['appearances']['status'] = 'pending'
        self.prepare()
        self.prepare(scoped=False)

    def test_single_segment_description_remains_legal_but_actual_repartition_requires_binding(self):
        self.inventory(['a', 'b'])
        self.prepare()
        self.assertEqual(len(d.compose(self.p, self.r, self.b, self.n, self.plan)['segments']), 1)
        self.p['config']['segment_max'] = 3
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        with self.assertRaisesRegex(ValueError, 'RECURRING_VISIBLE_PERSON_REQUIRES_IMAGE_OR_PENDING_BINDING'):
            d.compose(self.p, self.r, self.b, self.n, self.plan)

    def test_pending_ledger_still_reports_actual_repeated_visible_binding_gap(self):
        self.inventory(['a', 'b'])
        result = d.compose(self.p, self.r, self.b, self.n, self.plan)
        first, second = copy.deepcopy(result['segments'][0]), copy.deepcopy(result['segments'][0])
        first['id'], second['id'] = 'EP01_A', 'EP01_B'
        result['segments'] = [first, second]
        errors = []
        wc.validate_appearances(self.p, self.r, result, self.n, 'draft',
            lambda *row: errors.append(row), lambda *row: None)
        self.assertTrue(any(row[0] == 'APPEARANCE_LEDGER_REQUIRED' for row in errors))
        gaps = [row for row in errors if row[0] == 'RECURRING_VISIBLE_PERSON_REQUIRES_IMAGE_OR_PENDING_BINDING']
        self.assertEqual({row[1] for row in gaps}, {'EP01_A/shot01', 'EP01_B/shot01'})

    def test_matching_pending_image_allows_recurring_text_without_media(self):
        self.inventory(['a', 'b'], second=('a', 'b'))
        self.r['pending_images'] = [{'id': 'visitor', 'code': 'Image1005',
            'kind': 'character', 'entity_id': 'b', 'file': None, 'selection': 'pending'}]
        self.raw['resource_ids'].append('visitor')
        self.scene['initial_state']['b']['space'] = 'Image1005站在门外。'
        self.p['config']['segment_max'] = 3
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        self.prepare()
        result = d.compose(self.p, self.r, self.b, self.n, self.plan)
        self.assertEqual(len(result['segments']), 2)
        self.assertEqual(wc.actual_repeated_visible_bindings(result,
            wc.effective_items(self.r) + self.r['pending_images']), [])

    def test_actual_only_offscreen_repeat_does_not_request_image(self):
        self.inventory(['a', 'b'])
        self.raw['visible_ids'] = ['a']
        self.raw['visibility']['offscreen_ids'] = ['b']
        self.p['config']['segment_max'] = 3
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        result = d.compose(self.p, self.r, self.b, self.n, self.plan)
        self.assertEqual(len(wc.actual_appearances(result)['b']), 2)
        self.assertEqual(wc.actual_repeated_visible_bindings(result, self.r['items']), [])

    def test_legacy_final_validation_keeps_previous_binding_boundary(self):
        self.inventory(['a', 'b'])
        result = d.compose(self.p, self.r, self.b, self.n, self.plan)
        result['segments'].append(dict(copy.deepcopy(result['segments'][0]), id='EP01_B'))
        self.p['workflow_contract_version'] = '1.6.5-a'
        errors = []
        wc.validate_appearances(self.p, self.r, result, self.n, 'draft',
            lambda *row: errors.append(row), lambda *row: None)
        self.assertTrue(any(row[0] == 'APPEARANCE_LEDGER_REQUIRED' for row in errors))
        self.assertFalse(any(row[0] == 'RECURRING_VISIBLE_PERSON_REQUIRES_IMAGE_OR_PENDING_BINDING' for row in errors))


class GenerationFace(unittest.TestCase):
    def setUp(self):
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.scene = self.plan['scenes'][0]
        self.raw = self.scene['events'][0]['shots'][0]

    def prepare(self):
        items, _ = d.planning_items(self.r)
        return d.prepare_shot(self.raw, self.scene['initial_state'], self.n, items,
            self.scene, units={u['id']: u for u in self.b['story_units']},
            event={'unit_ids': ['u1'], 'shots': []}, project=self.p, batch=self.b, resources=self.r)

    def test_existing_forbidden_picture_and_performance_reject_prepare_and_compose(self):
        for field in ('picture', 'performance'):
            with self.subTest(field=field):
                self.setUp()
                if field == 'picture': self.raw['picture'] += 'Image1004眼神变冷。'
                else: self.raw['speech'][0]['performance'] = '眼神变冷，压住怒意'
                for operation in (self.prepare, lambda: d.compose(self.p, self.r, self.b, self.n, self.plan)):
                    with self.assertRaisesRegex(ValueError, 'FORBIDDEN_FACE_DESCRIPTION'):
                        operation()

    def test_specific_performance_and_source_literal_are_not_forbidden(self):
        self.raw['picture'] = 'Image1004眼睑略压，嘴唇闭合。屏幕原文：“眼神变冷”。'
        self.raw['speech'][0]['performance'] = '低声愤怒，但保持正常语速'
        self.prepare()
        self.assertTrue(d.compose(self.p, self.r, self.b, self.n, self.plan)['segments'])

    def test_original_speech_is_not_scanned_as_generated_face_text(self):
        self.b['story_units'][0]['text'] = '眼神变冷。'
        self.raw['speech'][0]['end'] = len(self.b['story_units'][0]['text'])
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        self.prepare()
        self.assertTrue(d.compose(self.p, self.r, self.b, self.n, self.plan)['segments'])

    def test_existing_field_scope_and_optional_prepare_compatibility(self):
        import text_contract as tc
        for field in ('sfx', 'purpose', None):
            self.assertIsNone(tc.forbidden_face_description('眼神变冷', field))
        for field in ('continuity.end_state', 'lens/framing', 'state_usage.actor', 'continuation.edit_plan.reason'):
            self.assertIsNotNone(tc.forbidden_face_description('眼神变冷', field))
            self.assertIsNone(tc.forbidden_face_description('屏幕原文：“眼神变冷”。', field))
        self.raw['picture'] += 'Image1004眼神变冷。'
        items, _ = d.planning_items(self.r)
        d.prepare_shot(self.raw, self.scene['initial_state'], self.n, items, self.scene)


if __name__ == '__main__':
    unittest.main()
