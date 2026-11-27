"""Synthetic warning and state projection checks; no media review."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs, d, pw
import text_contract as tc
import voice_video
import test_mouth_shared89 as mouth_fixtures

CODE = 'NARRATION_MOUTH_DISPOSITION_NEEDS_REVIEW'


class MouthSubjects(unittest.TestCase):
    def setUp(self):
        self.actors = {'Image1004': 'a', 'imageA': 'b'}
        self.shot = {'visible_ids': ['a', 'b'], 'visibility': {'mouth_visible_ids': ['a', 'b'], 'partial_ids': [], 'offscreen_ids': []}}

    def missing(self, picture):
        return [row['detail'].split('：')[0] for row in tc.narration_mouth_findings(picture, self.shot, self.actors) if row['code'] == CODE]

    def test_subjects_and_uncertain_ownership(self):
        self.assertEqual(self.missing('Image1004闭口，imageA看向门。'), ['b'])
        self.assertEqual(self.missing('Image1004闭口；imageA闭唇。'), [])
        self.assertEqual(self.missing('两人都闭嘴。'), [])
        self.assertEqual(self.missing('她闭嘴。'), ['a', 'b'])
        self.assertEqual(self.missing('Image1004看着imageA闭口。'), ['a', 'b'])
        self.assertEqual(self.missing('Image1004不闭嘴；imageA的袋口朝上。'), ['a', 'b'])
        self.assertEqual(self.missing('Image1004闭口；画外imageA闭口。'), ['b'])

    def test_partial_and_natural(self):
        self.shot['visibility']['partial_ids'] = ['a', 'b']
        self.shot['visibility']['mouth_visible_ids'] = ['a']
        self.assertEqual(self.missing('Image1004抬手。'), ['a'])
        self.assertEqual(self.missing('Image1004张口受惊。'), [])
        findings = tc.narration_mouth_findings('Image1004张口受惊。', self.shot, self.actors)
        self.assertIn('NARRATION_NATURAL_MOUTH_SOURCE_REVIEW', {f['code'] for f in findings})
        self.shot['visibility']['mouth_visible_ids'] = []
        self.assertEqual(self.missing('Image1004抬手。'), [])

    def test_three_entrypoints_warn_without_blocking(self):
        support = mouth_fixtures.SharedMouthEntrypoints()
        view, rows, _ = support.normal('Image1004看向门。')
        self.assertIn(CODE, {r['code'] for r in view['sound_context']['mouth_findings']})
        self.assertIn(CODE, {r['code'] for r in rows})
        p, n, route, r = support.voice('imageA看向门。')
        self.assertIn(CODE, {row[0] for row in voice_video.findings(route, p, r, n)})
        self.assertIn(CODE, voice_video.REVIEW_WARNINGS)
        self.assertIn(CODE, {row[0] for row in voice_video.review_view(route, p, r, n)['findings']})
        self.assertTrue(pw.voice_prompt(route, p, r, n))

    def test_natural_mouth_actions_remain_review_candidates_without_forced_closure(self):
        self.shot['visibility']['mouth_visible_ids'] = ['a']
        original = copy.deepcopy(self.shot)
        for action in ('咀嚼', '吃东西', '微笑', '接吻', '亲吻', '欲言又止'):
            with self.subTest(action=action):
                self.assertEqual(self.missing('Image1004' + action + '。'), [])
                self.assertEqual(self.shot, original)

    def test_unknown_source_is_not_inferred(self):
        p, r, b, n, plan = inputs()
        raw = plan['scenes'][0]['events'][0]['shots'][0]
        raw['speech'][0]['unit_id'] = 'unknown'
        raw['picture'] = 'Image1004看向门。'
        scene = plan['scenes'][0]
        items, _ = d.planning_items(r)
        view = d.prepare_shot(raw, scene['initial_state'], n, items, scene,
            units={u['id']: u for u in b['story_units']}, project=p, resources=r)
        self.assertIsNone(view['sound_context']['mouth_findings'])

    def test_missing_historical_mouth_declaration_does_not_invent_visible_mouths(self):
        self.shot['visibility'].pop('mouth_visible_ids')
        self.assertEqual(self.missing('Image1004保持静坐，imageA看向门。'), [])

    def test_two_person_phrase_cannot_cover_three_visible_people(self):
        self.actors['imageB'] = 'c'
        self.shot['visible_ids'].append('c')
        self.shot['visibility']['mouth_visible_ids'].append('c')
        self.assertEqual(set(self.missing('两人都闭嘴。')), {'a', 'b', 'c'})
        self.assertEqual(set(self.missing('两个人都闭嘴。')), {'a', 'b', 'c'})
        self.assertEqual(self.missing('所有人都闭嘴。'), [])
        self.assertEqual(self.missing('全员闭口。'), [])

    def test_two_person_phrase_can_cover_one_declared_mouth_without_adding_faces(self):
        self.shot['visibility']['mouth_visible_ids'] = ['a']
        self.assertEqual(self.missing('两人都闭嘴。'), [])
        self.shot['visible_ids'].append('prop')
        self.assertEqual(self.missing('两人都闭嘴。'), [])


class StateProjection(unittest.TestCase):
    def test_component_label_only_for_bare_unknown_hand(self):
        names = {'a': {'name': 'Ana'}}
        items = {'actor': {'id': 'actor', 'entity_id': 'a', 'code': 'Image1004'}}
        state = {'a': {'space': '画外未见。', 'hands': '画外未见。'}}
        before = copy.deepcopy(state)
        self.assertEqual(d._state_text(state, ['a'], ('space',), names, items), 'Ana：画外未见。')
        self.assertEqual(d._state_text(state, ['a'], ('hands',), names, items), 'Ana手部：画外未见。')
        self.assertIn('Ana手部：画外未见。', d._state_text(state, ['a'], ('space', 'hands'), names, items))
        self.assertEqual(state, before)
        state['a']['hands'] = 'Image1004右手持手机。'
        self.assertEqual(d._state_text(state, ['a'], ('hands',), names, items), 'Image1004右手持手机。')

    def test_preview_incoming_and_render_keep_unknown_hand_scoped(self):
        p, r, b, n, plan = inputs()
        scene = plan['scenes'][0]; raw = scene['events'][0]['shots'][0]
        scene['initial_state']['a']['hands'] = '画外未见。'
        raw['changes']['a'].pop('hands')
        items, _ = d.planning_items(r)
        view = d.prepare_shot(raw, scene['initial_state'], n, items, scene,
            units={u['id']: u for u in b['story_units']}, project=p, resources=r)
        self.assertIn('手部：画外未见。', str(view['visual_preview']))
        self.assertEqual(view['state_facts']['start']['a']['hands'], '画外未见。')
        explicit = copy.deepcopy(raw); explicit['end_state'] = 'Image1004站在门内。'
        explicit_view = d.prepare_shot(explicit, scene['initial_state'], n, items, scene,
            units={u['id']: u for u in b['story_units']}, project=p, resources=r)
        self.assertEqual(explicit_view['end_state'], explicit['end_state'])
        plan['input_sha256'] = d.input_subject(p, r, b, n)
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder)/'names.json').write_text(json.dumps(n, ensure_ascii=False), encoding='utf-8')
            p['_path'] = str(Path(folder)/'project.json'); p['sources']['names'] = {'path': 'names.json'}
            p['config']['fixed_opening'] = '现代写实；9:16。'
            plan['input_sha256'] = d.input_subject(p, r, b, n)
            built = d.compose(p, r, b, n, plan)
            shot = built['segments'][0]['shots'][0]
            self.assertIn('手部：画外未见。', d._opening_state(shot, n, items))
            self.assertIn('手部：画外未见。', pw.render_segment(p, r, built, built['segments'][0]))

if __name__ == '__main__':
    unittest.main()
