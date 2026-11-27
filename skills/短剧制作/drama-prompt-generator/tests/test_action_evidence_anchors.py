"""Synthetic source bytes and observations; no actual footage or human review."""
import copy
import tempfile
import unittest
from pathlib import Path

from test_first_draft import inputs, d, pw
from test_remake_routing import routed_fixture, refresh, w


class ActionEvidenceAnchors(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='action-anchors-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.f = routed_fixture(self.root / 'project')
        self.shot = self.f.b['segments'][0]['shots'][0]
        self.obs_path = w.resolve(self.f.p['sources']['observations'], self.f.pp.parent)
        self.obs = w.load(self.obs_path)
        self.fact = next(row for row in self.obs['items'] if row['id'] == self.shot['source_fact_id'])
        self.source = self.root / 'source.bin'
        self.source.write_bytes(b'synthetic video')
        self.evidence = self.root / 'observation.txt'
        self.evidence.write_text('synthetic observed action', encoding='utf-8')
        # Use the real mapped source reference; fixture bytes are synthetic.
        mapping = w.load(self.f.source_map)
        pos = mapping['entries'][0]['shots'][0]['source_position']
        self.span = copy.deepcopy(pos)
        self.span['video'] = w.ref(w.resolve(pos['video'], self.f.source_map.parent), self.obs_path.parent)
        self.fact['source_span'] = copy.deepcopy(self.span)
        self.action = {'id': 'rise', 'stages': ['seated', 'standing'],
            'anchors': [{'stage': 'seated', 'source_span': copy.deepcopy(self.span),
                         'evidence': [w.ref(self.evidence, self.obs_path.parent)]}]}
        self.fact['action_paths'] = [self.action]
        self.shot.setdefault('state_facts', {})['action_paths'] = [
            {'id': 'rise', 'stages': ['seated', 'standing']}]

    def codes(self):
        w.write(self.obs_path, self.obs)
        self.f.p['sources']['observations'] = w.ref(self.obs_path, self.f.pp.parent)
        refresh(self.f)
        return {row['code'] for row in w.check(self.f.pp, 'draft')['errors']}

    def test_valid_and_legacy_and_existing_stage_protection(self):
        self.assertFalse({x for x in self.codes() if x.startswith('SOURCE_ACTION_')})
        self.shot['state_facts']['action_paths'][0]['stages'] = ['standing']
        self.assertIn('SOURCE_ACTION_PROCESS_MISSING_OR_CHANGED', self.codes())
        self.shot['state_facts']['action_paths'][0]['stages'] = ['seated', 'standing']
        del self.action['anchors']
        del self.fact['source_span']
        self.assertFalse({x for x in self.codes() if x.startswith('SOURCE_ACTION_')})

    def test_wrong_stage_interval_and_video(self):
        anchor = self.action['anchors'][0]
        for field, value, expected in [
                ('stage', 'rising', 'SOURCE_ACTION_ANCHOR_STAGE_INVALID'),
                ('start', -1, 'SOURCE_ACTION_ANCHOR_SPAN_INVALID'),
                ('end', True, 'SOURCE_ACTION_ANCHOR_SPAN_INVALID'),
                ('end', float('nan'), 'SOURCE_ACTION_ANCHOR_SPAN_INVALID'),
                ('end', self.span['end'] + 1, 'SOURCE_ACTION_ANCHOR_SPAN_CONFLICT')]:
            with self.subTest(field=field, value=value):
                original = copy.deepcopy(anchor)
                (anchor if field == 'stage' else anchor['source_span'])[field] = value
                self.assertIn(expected, self.codes())
                anchor.clear(); anchor.update(original)
        anchor['source_span']['video'] = w.ref(self.source, self.obs_path.parent)
        self.assertIn('SOURCE_ACTION_ANCHOR_SPAN_CONFLICT', self.codes())
        self.fact['source_span']['video'] = w.ref(self.source, self.obs_path.parent)
        self.assertIn('SOURCE_ACTION_ROUTE_SPAN_CONFLICT', self.codes())

    def test_bad_digest_and_changed_evidence(self):
        self.action['anchors'][0]['evidence'][0]['sha256'] = '0' * 64
        self.assertIn('FILE_CHANGED', self.codes())
        self.action['anchors'][0]['evidence'][0] = w.ref(self.evidence, self.obs_path.parent)
        self.assertNotIn('FILE_CHANGED', self.codes())
        segment_id = self.f.b['segments'][0]['id']
        before = w.snapshot(self.f.pp, segment_id=segment_id)
        self.evidence.write_text('changed actual bytes', encoding='utf-8')
        self.assertNotEqual(before, w.snapshot(self.f.pp, segment_id=segment_id))
        self.assertIn('FILE_CHANGED', self.codes())

    def test_changed_source_video_bytes_fail(self):
        self.assertNotIn('FILE_CHANGED', self.codes())
        video = w.resolve(self.span['video'], self.obs_path.parent)
        video.write_bytes(b'changed synthetic source video')
        self.assertIn('FILE_CHANGED', self.codes())


class AuthorEvidenceView(unittest.TestCase):
    def test_window_review_and_compose_body(self):
        with tempfile.TemporaryDirectory(prefix='action-view-') as tmp:
            root = Path(tmp)
            p, r, b, names, plan = inputs()
            scene = plan['scenes'][0]
            raw = scene['events'][0]['shots'][0]
            raw['source_fact_id'] = 'fact-1'
            video = root / 'real-source.bin'; video.write_bytes(b'synthetic video')
            evidence = root / 'frame.txt'; evidence.write_text('synthetic frame', encoding='utf-8')
            span = {'video': pw.ref(video, root), 'start': 0, 'end': 2}
            action = {'id': 'close', 'stages': ['open', 'closed'], 'anchors': [
                {'stage': 'open', 'source_span': copy.deepcopy(span), 'evidence': [pw.ref(evidence, root)]}]}
            obs = root / 'observations.json'
            pw.write(obs, {'protocol': 'prompt-source-facts/1', 'project_id': p['project_id'],
                           'items': [{'id': 'fact-1', 'basis_type': 'source_frame', 'status': 'reviewed',
                                      'source_span': span, 'evidence': pw.ref(evidence, root),
                                      'action_paths': [action]}]})
            p['sources']['observations'] = pw.ref(obs, root)
            event = {'unit_ids': ['u1'], 'shots': []}
            kwargs = dict(project=p, root=root, resources=r, batch=b, event=event,
                          previous_camera=None, previous_graphic_frame=None)
            pending = d.prepare_window([raw], scene['initial_state'], names, scene, **kwargs)
            view = d.expand_review_view(d.review_window_page(pending, 0, 1))['views'][0]
            context = view['source_action_evidence']
            self.assertEqual(context['action_paths'], [action])
            self.assertEqual(context['picture'], raw['picture'])
            self.assertTrue(all(item['current'] for item in context['evidence_files']))
            self.assertFalse(context['quality_verified_by_tool'])
            self.assertEqual(d.review_view(pending['views'][0])['source_action_evidence'], context)
            before = pending['subject_sha256']
            evidence.write_text('changed bytes', encoding='utf-8')
            self.assertNotEqual(before, d.window_subject([raw], scene['initial_state'], names, scene, **kwargs))
            plan['input_sha256'] = d.input_subject(p, r, b, names)
            result = d.compose(p, r, b, names, plan)
            output = str(result['segments'])
            self.assertNotIn('observation.txt', output)
            self.assertNotIn('source_action_evidence', output)
            self.assertIn(raw['picture'], output)
