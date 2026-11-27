"""Explicit source-bound pair allowance; no image or user-identity certification."""
import copy
import contextlib
import hashlib
import io
import re
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs, pw as w
import first_draft as d
import production_contract as pc


class ScopedCameraAdjacency(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.p, self.r, self.b, self.n, self.plan = inputs()
        self.p['_path'] = str(self.root / 'project.json')
        def ref(name):
            p = self.root / name; p.write_text('SYNTHETIC ' + name, encoding='utf-8')
            return {'path': name, 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
        self.p['sources'].update(script=ref('script.txt'), names=ref('names.txt'))
        from synthetic_intake import make as synthetic_intake
        self.p['workflow_intake'] = w.ref(synthetic_intake(self.root/'script.txt', self.p['project_id'], 'es'), self.root)
        self.auth = ref('authorization.txt')
        self.scene = self.plan['scenes'][0]
        a, b = [e['shots'][0] for e in self.scene['events']]
        self.b['story_units'] = self.b['story_units'][:1]
        self.scene['source_ids'] = ['u1']
        self.scene['events'][1]['unit_ids'] = ['u1']
        a['speech'][0]['end'] = 4
        b.pop('action_ids'); b.pop('source_literal_spans')
        b['speech'] = [dict(a['speech'][0], start=4, end=len(self.b['story_units'][0]['text']))]
        b['size'] = a['size']
        self.raw = [a, b]
        self.p['config']['camera_policy'] = {'max_seconds': 3, 'adjacency_exceptions': []}

    def camera(self, raw):
        p, motion = d.prepare_photography(raw['photography'])
        return d.camera_context(dict(raw, photography=p, motion=motion,
                                    environment=self.scene['environment']), '01', adjacency=True)

    def authorize(self):
        a, b = map(self.camera, self.raw)
        row = {'project_id': self.p['project_id'], 'episode': '01',
               'script_sha256': self.p['sources']['script']['sha256'],
               'names_sha256': self.p['sources']['names']['sha256'],
               'source': self.auth, 'reason': 'Synthetic only this exact ordered pair',
               'pair_sha256': pc.adjacency_pair_subject(a, b, contexts=True)}
        self.p['config']['camera_policy']['adjacency_exceptions'] = [row]
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        return a, b, row

    def prepare(self, raw, current, previous, event):
        return d.prepare_shot(raw, current, self.n, {r['id']: r for r in self.r['items']},
                              self.scene, units={u['id']: u for u in self.b['story_units']},
                              event=event, previous_camera=previous, project=self.p, root=self.root)

    def test_real_prepare_and_compose_accept_only_current_pair(self):
        a, b, _ = self.authorize()
        first = self.prepare(self.raw[0], self.scene['initial_state'], None, self.scene['events'][0])
        self.assertEqual(first['camera_context'], a)
        second = self.prepare(self.raw[1], first['state_facts']['end'], a, self.scene['events'][1])
        self.assertEqual(second['camera_context'], b)
        result = d.compose(self.p, self.r, self.b, self.n, self.plan)
        rows = result['segments'][0]['shots']
        self.assertEqual(pc.adjacent_camera_errors(*rows, project=self.p, episode='01', root=self.root), [])
        self.assertEqual(pc.adjacency_exception_errors(self.p, result, self.root), [])

    def test_missing_changed_or_wrong_source_cannot_filter(self):
        a, b, row = self.authorize()
        for field in ('project_id', 'episode', 'script_sha256', 'names_sha256', 'pair_sha256'):
            with self.subTest(field=field):
                old = row[field]; row[field] = 'wrong'
                self.assertIn('ADJACENT_SAME_SHOT_SIZE', pc.adjacent_camera_errors(a, b, project=self.p, episode='01', root=self.root, contexts=True))
                row[field] = old
        for ref in (self.auth, self.p['sources']['script'], self.p['sources']['names']):
            path = self.root / ref['path']; original = path.read_bytes()
            for mode in ('missing', 'changed'):
                with self.subTest(source=ref, mode=mode):
                    if mode == 'missing': path.unlink()
                    else: path.write_bytes(b'changed')
                    self.assertIn('ADJACENT_SAME_SHOT_SIZE', pc.adjacent_camera_errors(a, b, project=self.p, episode='01', root=self.root, contexts=True))
                    path.write_bytes(original)

    def test_pair_binds_source_order_and_actual_physical_scope(self):
        a, b, _ = self.authorize()
        for field, value in (('duration', 2.5), ('visible_ids', ['b']), ('speech', [])):
            bad = copy.deepcopy(self.raw[1]); bad[field] = value
            self.assertNotEqual(pc.adjacency_pair_subject(a, self.camera(bad), contexts=True), pc.adjacency_pair_subject(a, b, contexts=True))
        self.assertNotEqual(pc.adjacency_pair_subject(b, a, contexts=True), pc.adjacency_pair_subject(a, b, contexts=True))
        for key, value in (('lens_mm', 65), ('camera_pos', '另一个实际位置'), ('composition', ['另一构图'])):
            bad = copy.deepcopy(b); bad['photography'][key] = value
            self.assertIn('ADJACENT_SAME_SHOT_SIZE', pc.adjacent_camera_errors(a, bad, project=self.p, episode='01', root=self.root, contexts=True))

    def test_duplicate_unused_or_invalid_policies_fail_final(self):
        a, b, row = self.authorize()
        result = d.compose(self.p, self.r, self.b, self.n, self.plan)
        self.p['config']['camera_policy']['adjacency_exceptions'].append(copy.deepcopy(row))
        self.assertTrue(pc.adjacency_exception_errors(self.p, result, self.root))
        self.p['config']['camera_policy']['adjacency_exceptions'].pop()
        self.assertTrue(pc.adjacency_exception_errors(self.p, {'segments': []}, self.root))
        duplicated = copy.deepcopy(result); duplicated['segments'] += copy.deepcopy(result['segments'])
        self.assertTrue(pc.adjacency_exception_errors(self.p, duplicated, self.root))
        self.p['config']['camera_policy']['adjacency_exceptions'] = {'not': 'list'}
        self.assertTrue(pc.adjacency_exception_errors(self.p, result, self.root))

    def test_same_motion_is_allowed_but_angle_and_numeric_rules_are_not_waived(self):
        a, b, row = self.authorize()
        same_motion_raw = copy.deepcopy(self.raw[1])
        same_motion_raw['photography']['body'] = self.raw[0]['photography']['body']
        bad = self.camera(same_motion_raw)
        row['pair_sha256'] = pc.adjacency_pair_subject(a, bad, contexts=True)
        self.assertEqual(pc.adjacent_camera_errors(a, bad, project=self.p, episode='01', root=self.root, contexts=True), [])
        bad = copy.deepcopy(b); bad['angle_key'] = a['angle_key']
        row['pair_sha256'] = pc.adjacency_pair_subject(a, bad, contexts=True)
        self.assertNotIn('ADJACENT_SAME_ANGLE_COMPOSITION', pc.adjacent_camera_errors(a, bad, project=self.p, episode='01', root=self.root, contexts=True))
        for field in d.columns.REQUIRED_FIELDS:
            bad['photography'][field] = copy.deepcopy(a['photography'][field])
        bad['angle_key'] = 'different-display-label'
        row['pair_sha256'] = pc.adjacency_pair_subject(a, bad, contexts=True)
        self.assertIn('ADJACENT_SAME_ANGLE_COMPOSITION', pc.adjacent_camera_errors(a, bad, project=self.p, episode='01', root=self.root, contexts=True))
        for value in (True, float('nan'), 0):
            bad = copy.deepcopy(b); bad['adjacency_scope']['duration'] = value
            self.assertIsNone(pc.adjacency_pair_subject(a, bad, contexts=True))

    def test_actual_shot_ignores_forged_shadow(self):
        a, b, _ = self.authorize()
        actual = dict(self.raw[1], **{k: b[k] for k in ('photography', 'motion', 'environment', 'angle_key')})
        actual['adjacency_scope'] = copy.deepcopy(b['adjacency_scope'])
        actual['speech'][0]['start'] += 1
        self.assertIn('ADJACENT_SAME_SHOT_SIZE', pc.adjacent_camera_errors(dict(self.raw[0], **{k:a[k] for k in ('photography','motion','environment','angle_key')}), actual, project=self.p, episode='01', root=self.root))
        del actual['speech']
        self.assertIn('ADJACENT_SAME_SHOT_SIZE', pc.adjacent_camera_errors(dict(self.raw[0], **{k:a[k] for k in ('photography','motion','environment','angle_key')}), actual, project=self.p, episode='01', root=self.root))

    def test_enabled_template_reads_current_project_and_projects_scope(self):
        a, b, _ = self.authorize()
        scope = dict(prepare_shot=d.prepare_shot, raw=self.raw[0], row=self.raw[0], current=self.scene['initial_state'],
                     names=self.n, items={r['id']:r for r in self.r['items']}, scene=self.scene,
                     units={u['id']:u for u in self.b['story_units']}, graphic_frame=None,
                     source_graphic=lambda scene: False, previous_camera=None,
                     batch=self.b, event=dict(self.scene['events'][0],shots=[]), project=self.p, resources=self.r, project_path=self.root/'project.json')
        import json
        scope['json'] = json
        blocks = re.findall(r'```python\n(.*?)\n```', (Path(__file__).resolve().parents[1]/'assets/write-plan.md').read_text('utf-8'), re.S)
        code = next(b for b in blocks if b.startswith('from first_draft import prepare_shot\n'))
        with contextlib.redirect_stdout(io.StringIO()): exec(code, scope)
        self.assertEqual(scope['view']['camera_context'], a)
        scope.update(raw=self.raw[1], row=self.raw[1], current=scope['view']['state_facts']['end'],
                     previous_camera=a, event=dict(self.scene['events'][1],shots=[]))
        with contextlib.redirect_stdout(io.StringIO()): exec(code, scope)
        self.assertEqual(scope['view']['camera_context'], b)

    def test_legacy_context_stays_unchanged_without_policy(self):
        del self.p['config']['camera_policy']
        p, motion = d.prepare_photography(self.raw[0]['photography'])
        old = d.camera_context(dict(self.raw[0], photography=p, motion=motion,
                                   environment=self.scene['environment']), '01')
        self.assertNotIn('adjacency_scope', old)

    def test_equivalent_number_representations_do_not_change_scope(self):
        a, b, row = self.authorize()
        a['adjacency_scope']['duration'] = 2
        a['adjacency_scope']['speech'][0]['window_end'] = 2
        row['pair_sha256'] = pc.adjacency_pair_subject(a, b, contexts=True)
        for container, key in ((a['adjacency_scope'], 'duration'),
                               (a['adjacency_scope']['speech'][0], 'window_end'),
                               (a['photography'], 'lens_mm')):
            with self.subTest(key=key):
                old = container[key]; container[key] = float(old)
                self.assertEqual(pc.adjacency_pair_subject(a, b, contexts=True), row['pair_sha256'])
                self.assertEqual(pc.adjacent_camera_errors(a, b, project=self.p, episode='01', root=self.root, contexts=True), [])
                container[key] = old
        a['adjacency_scope']['speech'][0]['start'] = 0.0
        self.assertIsNone(pc.adjacency_pair_subject(a, b, contexts=True))


if __name__ == '__main__': unittest.main()
