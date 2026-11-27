"""Missing images remain explicit plans; no fabricated media or adoption."""
import copy
import unittest

from test_first_draft import inputs, d, pw
import column_contract as columns


def pending_actor():
    p, r, b, n, plan = inputs()
    actor = r['items'].pop(1)
    r['pending_images'] = [dict(actor, file=None, selection='pending')]
    plan['input_sha256'] = d.input_subject(p, r, b, n)
    return p, r, b, n, plan


class PendingImageComposeTests(unittest.TestCase):
    def test_context_and_compose_keep_pending_identity_and_fact(self):
        p, r, b, n, plan = pending_actor()
        before = copy.deepcopy((p, r, b, n, plan))
        rows = {row['id']: row for row in d.context(p, r, b, n)['resources']}
        self.assertIn('actor', rows)
        self.assertEqual(rows['actor']['selection'], 'pending')
        self.assertIsNone(rows['actor']['file'])
        result = d.compose(p, r, b, n, plan)
        for sh in result['segments'][0]['shots']:
            self.assertIn('actor', sh['resource_ids'])
            items = columns._items(r)
            self.assertEqual(items['actor']['selection'], 'pending')
            subject = columns.design_subject(sh, items)
            changed = copy.deepcopy(r)
            changed['pending_images'][0]['code'] = 'Image1005'
            self.assertNotEqual(subject, columns.design_subject(sh, columns._items(changed)))
            self.assertNotIn('design_review', sh['photography'])
        self.assertEqual(before, (p, r, b, n, plan))

    def test_pending_scene_can_be_planned_without_claiming_adoption(self):
        p, r, b, n, plan = inputs()
        scene = r['items'].pop(0)
        r['pending_images'] = [dict(scene, file=None)]
        plan['input_sha256'] = d.input_subject(p, r, b, n)
        self.assertEqual(len(d.compose(p, r, b, n, plan)['segments']), 1)
        self.assertEqual(columns._items(r)['room']['selection'], 'pending')
        self.assertIsNone(columns._items(r)['room']['file'])

    def test_invalid_pending_rows_reject_without_sanitizing_or_partial_mutation(self):
        cases = [
            {'id': 'room'}, {'code': 'Scene2007'}, {'kind': 'audio'},
            {'file': {'path': 'invented.png', 'sha256': '0' * 64}},
            {'code': 'ImageA'}, {'id': ' '}, {'code': []},
        ]
        for change in cases:
            with self.subTest(change=change):
                p, r, b, n, plan = pending_actor()
                r['pending_images'][0].update(change)
                plan['input_sha256'] = d.input_subject(p, r, b, n)
                before = copy.deepcopy((p, r, b, n, plan))
                for call in (lambda: d.context(p, r, b, n), lambda: d.compose(p, r, b, n, plan)):
                    with self.assertRaisesRegex(ValueError, 'PENDING_IMAGE_'):
                        call()
                    self.assertEqual(before, (p, r, b, n, plan))

    def test_duplicate_pending_and_malformed_container_reject(self):
        for pending in (None, ['not a row'], [{'id': []}]):
            p, r, b, n, plan = inputs()
            r['pending_images'] = pending
            plan['input_sha256'] = d.input_subject(p, r, b, n)
            with self.assertRaisesRegex(ValueError, 'PENDING_IMAGE_'):
                d.compose(p, r, b, n, plan)
        p, r, b, n, plan = pending_actor()
        r['pending_images'].append(copy.deepcopy(r['pending_images'][0]))
        plan['input_sha256'] = d.input_subject(p, r, b, n)
        with self.assertRaisesRegex(ValueError, 'PENDING_IMAGE_'):
            d.compose(p, r, b, n, plan)

    def test_pending_does_not_legalize_unknown_or_wrong_owner_binding(self):
        p, r, b, n, plan = pending_actor()
        plan['scenes'][0]['events'][0]['shots'][0]['resource_ids'].append('unknown-image')
        with self.assertRaisesRegex(ValueError, 'DRAFT_RESOURCE_BINDING'):
            d.compose(p, r, b, n, plan)
        plan['scenes'][0]['events'][0]['shots'][0]['resource_ids'].remove('unknown-image')
        r['pending_images'][0]['entity_id'] = 'b'
        plan['input_sha256'] = d.input_subject(p, r, b, n)
        with self.assertRaisesRegex(ValueError, 'DRAFT_NONVISIBLE_ACTOR_RESOURCE'):
            d.compose(p, r, b, n, plan)


if __name__ == '__main__':
    unittest.main()
