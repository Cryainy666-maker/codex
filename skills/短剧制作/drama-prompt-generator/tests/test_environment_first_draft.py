"""Real photo-environment failure pattern and legal environment controls."""
import copy
import unittest

import test_generation_window as window_fixture
from test_source_graphic import graphic_inputs
import first_draft as draft


class FormalEnvironmentPreparation(unittest.TestCase):
    def setUp(self):
        self.f = window_fixture.PrepareWindowTests()
        self.f.setUp()
        self.f.raws = self.f.raws[:1]

    def test_invalid_environment_rejected_before_window_commit(self):
        changes = [
            {'kind': 'photo', 'resource_id': 'phone', 'label': '照片内场景', 'basis': '真实照片'},
            {'kind': 'embedded', 'resource_id': 'phone', 'label': '照片内场景', 'basis': '真实照片'},
            {'kind': 'embedded', 'resource_id': 'room', 'label': '照片内场景', 'basis': '真实照片'},
            {'kind': 'scene', 'resource_id': 'missing', 'basis': '真实场景'},
            {'kind': 'scene', 'resource_id': 'room'},
            {'kind': 'scene', 'resource_id': 'room', 'basis': '真实场景', 'extra': 'unknown'},
        ]
        for env in changes:
            with self.subTest(environment=env):
                self.f.scene['environment'] = env
                before = self.f.objects()
                with self.assertRaisesRegex(ValueError, 'DRAFT_ENVIRONMENT'):
                    self.f.prepare()
                self.assertEqual(before, self.f.objects())

    def test_explicit_photo_and_screen_are_accepted_when_declared(self):
        phone = next(row for row in self.f.r['items'] if row['id'] == 'phone')
        for kind, label in [('photo', '照片内场景'), ('screen', '屏幕内场景')]:
            with self.subTest(kind=kind):
                phone['embedded_environment'] = {'kind': kind, 'basis': '本图片内的画面'}
                self.f.scene['environment'] = {'kind': 'embedded', 'resource_id': 'phone',
                                               'label': label, 'basis': '源场对应图片内容'}
                self.assertTrue(self.f.prepare()['views'])

    def test_ordinary_candidate_scene_remains_allowed_for_text(self):
        self.f.r['items'][0]['selection'] = 'candidate'
        self.assertTrue(self.f.prepare()['views'])

    def test_formal_source_graphic_uses_its_own_source_contract(self):
        p, r, b, names, plan = graphic_inputs()
        scene = plan['scenes'][0]
        event = scene['events'][0]
        raw = copy.deepcopy(event['shots'][0])
        view = draft.prepare_shot(raw, {}, names, {}, scene,
            units={u['id']: u for u in b['story_units']}, event=event, project=p, batch=b, resources=r)
        self.assertEqual(view['resource_ids'], [])

    def test_legacy_low_level_path_does_not_claim_new_environment_guard(self):
        self.f.scene['environment']['kind'] = 'photo'
        items, errors = draft.planning_items(self.f.r)
        self.assertEqual(errors, [])
        view = draft.prepare_shot(self.f.raws[0], self.f.current, self.f.n, items, self.f.scene,
                                  units={u['id']: u for u in self.f.b['story_units']})
        self.assertTrue(view)


if __name__ == '__main__':
    unittest.main()
