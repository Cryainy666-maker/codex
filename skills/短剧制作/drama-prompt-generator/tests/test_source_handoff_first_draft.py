"""Cross-episode opening, source reset and segmented constraints controls."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs, d
import test_generation_window as window_fixture
import text_contract as tc
import prompt_workflow as pw


class SourceHandoffFirstDraft(unittest.TestCase):
    def setUp(self):
        self.f = window_fixture.PrepareWindowTests()
        self.f.setUp()
        self.f.raws = self.f.raws[:1]

    def rebind_synthetic_source(self):
        with self.assertRaisesRegex(ValueError, 'INTAKE_SOURCE_MISMATCH|INTAKE_FILE_CHANGED'):
            pw.require_prompt_intake(self.f.p, self.f.root)
        from synthetic_intake import make as synthetic_intake
        import uuid
        record = synthetic_intake(self.f.root / 'source.json', self.f.p['project_id'], 'es', tag='-' + uuid.uuid4().hex)
        self.f.p['workflow_intake'] = pw.ref(record, self.f.root)

    def bind_real_source(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        raw = [
            {'episode': 1, 'scenes': [
                {'id': 'older', 'heading': 'Earlier', 'beats': [
                    {'type': 'action', 'speaker': '', 'text': 'Earlier action.'}]},
                {'id': 'before', 'heading': '庭院', 'beats': [
                    {'type': 'vo', 'speaker': 'a', 'text': 'Me agaché con el niño.'}]}]},
            {'episode': 2, 'scenes': [{'id': 'next', 'heading': '接上场', 'beats': [
                {k: u[k] for k in ('type', 'speaker', 'text')} for u in self.f.b['story_units']]}]}]
        normalized = pw.normalize_script(raw, self.f.n)
        current = normalized[-2:]
        mapping = dict(zip([u['id'] for u in self.f.b['story_units']], [u['id'] for u in current]))
        self.f.b['story_units'] = normalized
        self.f.scene.update(episode='02', source_ids=[u['id'] for u in current])
        self.f.event['unit_ids'] = [mapping.get(u, u) for u in self.f.event['unit_ids']]
        self.f.raws[0]['speech'][0]['unit_id'] = mapping[self.f.raws[0]['speech'][0]['unit_id']]
        self.f.p['target_episodes'] = ['02']
        self.f.root = root
        self.f.p['_path'] = str(root / 'project.json')
        pw.write(root / 'source.json', raw)
        pw.write(root / 'names.json', self.f.n)
        self.f.p['sources'] = {role: pw.ref(root / filename, root) for role, filename in
                               [('script', 'source.json'), ('names', 'names.json')]}
        self.rebind_synthetic_source()
        return root

    def test_new_episode_preview_shows_previous_source_and_current_state(self):
        self.bind_real_source()
        view = self.f.prepare()['views'][0]
        source = view['scene_context']['opening_source_context']
        self.assertEqual(source['previous_scene']['units'][0]['text'], 'Me agaché con el niño.')
        self.assertEqual(source['previous_scene']['episode'], '01')
        self.assertEqual(source['source_index_status'], 'verified_index')
        self.assertTrue(source['previous_source_verified'])
        self.assertEqual(view['state_facts']['start'], self.f.current)
        self.assertIn('不自动判', source['hint'])

    def test_missing_prior_scene_in_index_never_guesses_older_same_episode(self):
        self.bind_real_source()
        self.f.b['story_units'] = [u for u in self.f.b['story_units'] if u['scene_id'] != 'before']
        source = self.f.prepare()['views'][0]['scene_context']['opening_source_context']
        self.assertTrue(source['current_source_scene_identified'])
        self.assertEqual(source['source_index_status'], 'index_mismatch')
        self.assertIsNone(source['previous_scene'])
        self.assertFalse(source['previous_source_verified'])
        context = d.context(self.f.p, self.f.r, self.f.b, self.f.n)
        self.assertEqual(context['source_index_status'], 'index_mismatch')
        self.assertIsNone(context['source_scenes'][0]['previous_scene'])

    def test_changed_missing_and_restored_sources_invalidate_pending_opening(self):
        root = self.bind_real_source()
        pending = self.f.prepare()
        source_path = root / 'source.json'
        original = source_path.read_bytes()
        source_path.write_bytes(original + b' ')
        self.assertNotEqual(self.f.subject(), pending['subject_sha256'])
        with self.assertRaisesRegex(ValueError, 'INTAKE_FILE_CHANGED'):
            self.f.prepare()
        source_path.unlink()
        with self.assertRaisesRegex(ValueError, 'INTAKE_FILE_MISSING'):
            self.f.prepare()
        source_path.write_bytes(original)
        self.assertEqual(self.f.subject(), pending['subject_sha256'])
        self.assertTrue(self.f.prepare()['views'][0]['scene_context']['opening_source_context']['previous_source_verified'])

    def test_changed_names_file_cannot_reuse_previous_source_view(self):
        root = self.bind_real_source()
        pending = self.f.prepare()
        with (root / 'names.json').open('ab') as stream:
            stream.write(b' ')
        self.assertNotEqual(self.f.subject(), pending['subject_sha256'])
        source = self.f.prepare()['views'][0]['scene_context']['opening_source_context']
        self.assertEqual(source['source_index_status'], 'source_changed')
        self.assertIsNone(source['previous_scene'])

    def test_repeated_scene_ids_are_not_merged_into_one_source_scene(self):
        root = self.bind_real_source()
        path = root / 'source.json'
        raw = json.loads(path.read_text(encoding='utf8'))
        raw[0]['scenes'][1]['id'] = raw[0]['scenes'][0]['id']
        pw.write(path, raw)
        self.f.p['sources']['script'] = pw.ref(path, root)
        self.rebind_synthetic_source()
        self.f.b['story_units'] = pw.normalize_script(raw, self.f.n)
        source = self.f.prepare()['views'][0]['scene_context']['opening_source_context']
        self.assertTrue(source['previous_source_verified'])
        self.assertEqual([u['text'] for u in source['previous_scene']['units']],
                         ['Me agaché con el niño.'])

    def test_empty_last_scene_in_registered_source_keeps_prior_unknown(self):
        root = self.bind_real_source()
        path = root / 'source.json'
        raw = json.loads(path.read_text(encoding='utf8'))
        raw[0]['scenes'].append({'id': 'empty-last-scene', 'beats': []})
        pw.write(path, raw)
        self.f.p['sources']['script'] = pw.ref(path, root)
        self.rebind_synthetic_source()
        self.f.b['story_units'] = pw.normalize_script(raw, self.f.n)
        source = self.f.prepare()['views'][0]['scene_context']['opening_source_context']
        self.assertEqual(source['source_index_status'], 'verified_index')
        self.assertIsNone(source['previous_scene'])
        self.assertFalse(source['previous_source_verified'])

    def test_missing_source_scene_metadata_stays_unknown(self):
        for unit in self.f.b['story_units']:
            unit.pop('scene_id', None)
        view = self.f.prepare()['views'][0]
        source = view['scene_context']['opening_source_context']
        self.assertIsNone(source['previous_scene'])
        self.assertFalse(source['current_source_scene_identified'])

    def test_metadata_gap_prevents_inventing_previous_scene(self):
        self.f.p['target_episodes'] = ['02']
        self.f.scene['episode'] = '02'
        for unit in self.f.b['story_units']:
            unit.update(episode='02', scene_id='next')
        self.f.b['story_units'][:0] = [
            {'id': 'old', 'episode': '01', 'scene_id': 'earlier', 'type': 'action', 'text': 'A'},
            {'id': 'gap', 'episode': '01', 'type': 'action', 'text': 'Unknown scene'}]
        source = self.f.prepare()['views'][0]['scene_context']['opening_source_context']
        self.assertTrue(source['current_source_scene_identified'])
        self.assertIsNone(source['previous_scene'])

    def test_sparse_episodes_do_not_turn_prior_selected_episode_into_previous(self):
        self.f.p['target_episodes'] = ['12']
        self.f.scene['episode'] = '12'
        for unit in self.f.b['story_units']:
            unit.update(episode='12', scene_id='next')
        self.f.b['story_units'].insert(0, {'id': 'far', 'episode': '02', 'scene_id': 'earlier',
            'type': 'action', 'text': 'Unrelated earlier selected episode'})
        view = self.f.prepare()['views'][0]['scene_context']['opening_source_context']
        self.assertTrue(view['current_source_scene_identified'])
        self.assertIsNone(view['previous_scene'])
        self.assertFalse(view['previous_source_verified'])

    def test_reset_scene_first_shot_needs_explicit_transition_in_preparation(self):
        prior = self.f.prepare()['next']['previous_camera']
        self.f.camera = prior
        self.f.scene['reset'] = True
        self.f.scene['events'] = [self.f.event]
        self.f.raws[0]['photography'].update(relation='cut', body='dolly_in',
            camera_pos='房内窗边', camera_angle='窗侧平视', camera_distance_m=2,
            composition=['Image1004近景与窗边'])
        self.f.raws[0]['size'] = '近景'
        self.f.raws[0].pop('transition', None)
        with self.assertRaisesRegex(ValueError, 'DRAFT_SOURCE_RESET_TRANSITION_REQUIRED'):
            self.f.prepare()
        self.f.raws[0]['transition'] = '切换至本镜设计取景。'
        with self.assertRaisesRegex(ValueError, 'DRAFT_SOURCE_RESET_TRANSITION_REQUIRED'):
            self.f.prepare()
        for placeholder in ('。', '...', '切镜', '待定', '正常转场', '切到另一机位', '无', 'N/A',
                            '切换至本镜设计取景，', '切换至本镜设计取景？'):
            self.f.raws[0]['transition'] = placeholder
            with self.subTest(placeholder=placeholder):
                with self.assertRaisesRegex(ValueError, 'DRAFT_SOURCE_RESET_TRANSITION_REQUIRED'):
                    self.f.prepare()
        for valid in ('切到卧室门外走廊，母亲仍抱着孩子。', '数小时后，同一卧室书桌旁。',
                      '切到另一机位，转至卧室门口。'):
            self.f.raws[0]['transition'] = valid
            with self.subTest(valid=valid):
                self.assertTrue(self.f.prepare()['views'])

    def test_compose_does_not_substitute_generic_transition_for_reset(self):
        p, r, b, n, plan = inputs()
        scene = plan['scenes'][0]
        second = copy.deepcopy(scene)
        scene['source_ids'], scene['events'] = ['u1'], scene['events'][:1]
        second['id'], second['source_ids'], second['events'] = 's2', ['u2'], second['events'][1:]
        second['reset'] = True
        second['basis'] = '源文本由门侧切至室内查看屏幕。'
        second['initial_state'] = d.project_state(scene['initial_state'], scene['events'][0]['shots'][0]['changes'],
                                                   set(n) | {x['id'] for x in r['items']})['end']
        plan['scenes'].append(second)
        second['events'][0]['shots'][0].pop('transition', None)
        with self.assertRaisesRegex(ValueError, 'DRAFT_SOURCE_RESET_TRANSITION_REQUIRED'):
            d.compose(p, r, b, n, plan)
        second['events'][0]['shots'][0]['transition'] = '切到卧室书桌旁，查看屏幕原文。'
        result = d.compose(p, r, b, n, plan)
        self.assertEqual(result['segments'][0]['shots'][1]['transition'], '切到卧室书桌旁，查看屏幕原文。')

    def test_opening_scope_constraints_are_neutral_warning_only_for_later_segment(self):
        p, r, b, n, plan = inputs()
        result = d.compose(p, r, b, n, plan)
        seg = result['segments'][0]
        seg['constraints'] = '开场门尚未推开，母子仍在门外，先推门再进入。'
        self.assertFalse([x for x in tc.findings(p, r, result, n)
                          if x['code'] == 'SCENE_OPENING_CONSTRAINT_NEEDS_REVIEW'])
        seg['shots'][0]['continuity']['mode'] = 'continuous'
        seg['shots'][0]['continuity']['from'] = 'EP01_A/shot02'
        seg['shots'][0].pop('state_reset', None)
        rows = [x for x in tc.findings(p, r, result, n)
                if x['code'] == 'SCENE_OPENING_CONSTRAINT_NEEDS_REVIEW']
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['level'], 'warning')

    def test_scene_scope_preview_is_shown_only_on_first_committed_window_shot(self):
        second = copy.deepcopy(self.f.plan['scenes'][0]['events'][1]['shots'][0])
        self.f.raws.append(second)
        self.f.scene['events'] = [self.f.event]
        self.f.scene['constraints'] = '开场门尚未推开，母子仍在门外。'
        views = self.f.prepare()['views']
        self.assertIn('constraint_scope_attention', views[0]['scene_context'])
        self.assertNotIn('constraint_scope_attention', views[1]['scene_context'])


if __name__ == '__main__':
    unittest.main()
