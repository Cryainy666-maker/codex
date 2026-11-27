import copy
import sys
import tempfile
import unittest
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from test_workflow import Fixture, w
import sound_decisions as sd

TEMP = Path(tempfile.gettempdir())

class SoundTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=str(TEMP))
        self.f = Fixture(Path(self.tmp.name) / 'fixture')
        self.f.p['config']['sound_decision_contract'] = {'protocol': sd.PROTOCOL, 'scope': {'type': 'task'}}
        self.f.save()
        self.f.read()
        self.ctx = sd.context(w, self.f.pp)
        self.data = sd.template(w, self.f.pp)
        a = self.data['author']
        a['reviewer'] = 'author'
        for row in a['coverage']:
            row.update(decision='natural_only', reason='The source does not require a separate emphasized sound.')
        self.data.update(status='pass', pending=[])
        self.data['decision_sha256'] = sd.decision_subject(self.data)
        refs = []
        for name in ('author', 'reviewer', 'discussion'):
            path = self.f.pp.parent / (name + '.txt')
            path.write_text('Synthetic record ' + name, encoding='utf-8')
            refs.append(w.ref(path, self.f.pp.parent))
        self.data['review']['scene_findings'] = [dict(x, status='pass', observation='Synthetic source coverage inspected for this test.') for x in sd.subjects(w, self.f.pp, self.data)['scene_findings']]
        self.data['review'].update(status='pass', reviewer='reviewer', source_sha256=self.ctx['source_sha256'],
            decision_sha256=self.data['decision_sha256'], observation='Synthetic test record only, no media review.',
            author_initial=refs[0], source_initial=refs[1], discussion=refs[2])
    def tearDown(self): self.tmp.cleanup()
    def check(self):
        errors = []
        def err(code, where=''): errors.append(code)
        def files(ref, root, where):
            if not isinstance(ref, dict): return None
            path = w.resolve(ref, root)
            return path if path.is_file() else None
        result = sd.validate(w, self.f.pp, self.data, err, files)
        return result, errors
    def test_valid_natural_and_review_fail(self):
        result, errors = self.check()
        self.assertEqual(errors, [])
        self.assertEqual(result, {'program': 'pass', 'model': 'pass', 'media': 'not_verified'})
        self.data['review']['status'] = 'fail'
        self.assertIn('SOUND_REVIEW_STALE_OR_PENDING', self.check()[1])
        self.assertEqual(sd.template(w, self.f.pp, self.data)['review']['status'], 'fail')
    def test_scope_invalid_coverage_and_added_placement(self):
        bad = copy.deepcopy(self.f.p); bad['config']['sound_decision_contract']['scope'] = {'type': 'segments', 'segment_ids': ['missing']}
        with self.assertRaises(ValueError): sd.source_context(bad, self.f.b)
        self.data['author']['coverage'][0]['unit_ids'] = []
        self.assertIn('SOUND_SCENE_COVERAGE_MISMATCH', self.check()[1])
        node = {'id': 'n1', 'source_unit_ids': [self.ctx['source']['units'][0]['id']], 'kind': 'new-anything',
                'purpose_tags': ['free'], 'decision': 'add', 'reason': 'An audible paper movement marks the action.', 'placements': []}
        self.data['author']['nodes'] = [node]
        self.assertIn('SOUND_ADD_NOT_PLACED', self.check()[1])
        node['placements'] = [{'target': self.ctx['targets'][0]['target'], 'field': 'sfx', 'expected_text': '纸张摩擦声'}]
        self.assertNotIn('SOUND_PLACEMENT_NOT_RENDERED', self.check()[1])
        node['placements'][0]['expected_text'] = '不存在的声音'
        self.assertIn('SOUND_PLACEMENT_STALE', self.check()[1])
    def test_stale_and_event_order(self):
        unit = self.ctx['source']['units'][0]['id']; t = self.ctx['targets']
        def node(n, phase, target):
            return {'id': n, 'source_unit_ids': [unit], 'kind': 'any', 'purpose_tags': [], 'decision': 'continue',
                    'reason': 'The same event follows the action continuously.', 'placements': [{'target': target, 'field': 'sfx', 'expected_text': '纸张摩擦声'}],
                    'event': {'id': 'e', 'phase': phase}}
        self.data['author']['nodes'] = [node('a', 'end', t[1]['target']), node('b', 'continue', t[0]['target'])]
        errors = self.check()[1]
        self.assertIn('SOUND_EVENT_NOT_ACTIVE', errors)
        self.assertIn('SOUND_EVENT_ORDER_INVALID', errors)
        self.f.read(); self.f.b['segments'][0]['shots'][0]['sfx'] = '改变后的声音'; self.f.save()
        self.assertIn('SOUND_CONTEXT_STALE', self.check()[1])
        self.assertEqual(sd.template(w, self.f.pp, self.data)['status'], 'pending')
    def test_target_episodes_and_bad_shapes(self):
        p = copy.deepcopy(self.f.p)
        b = copy.deepcopy(self.f.b)
        extra = copy.deepcopy(b['story_units'][0]); extra.update(id='episode2-unit', episode='02', scene_id='OTHER')
        b['story_units'].append(extra); p['target_episodes'] = ['01']
        self.assertNotIn('episode2-unit', [u['id'] for u in sd.source_context(p, b)['units']])
        self.data['author']['coverage'][0]['decision'] = []
        self.data['author']['nodes'] = [{'id': 'bad', 'source_unit_ids': [{}], 'kind': 'x', 'purpose_tags': [],
            'decision': [], 'reason': 'Synthetic reason with enough detail.', 'placements': [{'target': [], 'field': 'sfx', 'expected_text': 'x'}]}]
        errors = self.check()[1]
        self.assertIn('SOUND_NODE_SOURCE_INVALID', errors)
        self.assertIn('SOUND_SCENE_DECISION_INVALID', errors)
    def test_local_fail_retained_and_changed_pending(self):
        units = self.ctx['source']['units']; targets = self.ctx['targets']
        def node(name, unit, target):
            return {'id': name, 'source_unit_ids': [unit], 'kind': 'open', 'purpose_tags': [],
                    'decision': 'add', 'reason': 'Synthetic sound design decision for the scene.',
                    'placements': [{'target': target, 'field': 'sfx', 'expected_text': '纸张摩擦声'}]}
        self.data['author']['nodes'] = [node('first', units[0]['id'], targets[0]['target']), node('last', units[-1]['id'], targets[-1]['target'])]
        self.data['decision_sha256'] = sd.decision_subject(self.data)
        rows = sd.subjects(w, self.f.pp, self.data)
        self.data['review']['node_findings'] = [dict(x, status='fail', observation='Synthetic concrete finding for the node.') for x in rows['node_findings']]
        self.data['review']['scene_findings'] = [dict(x, status='fail', observation='Synthetic concrete finding for the scene.') for x in rows['scene_findings']]
        self.f.read(); self.f.b['segments'][0]['shots'][0]['sfx'] = '变化音效'; self.f.save()
        refreshed = sd.template(w, self.f.pp, self.data)
        self.assertEqual(refreshed['review']['status'], 'pending')
        self.assertEqual([x['status'] for x in refreshed['review']['node_findings']], ['pending', 'fail'])
        self.assertIn('node_findings:last', refreshed['refresh']['retained'])
        self.assertIn('node_findings:first', refreshed['refresh']['recheck'])
    def test_camera_metadata_does_not_change_sound_hash(self):
        self.f.read(); self.f.p['config']['camera_policy'] = {'unrelated': 'change'}; self.f.save()
        self.assertEqual(self.ctx['input_sha256'], sd.context(w, self.f.pp)['input_sha256'])
    def test_decision_text_change_with_current_ref_invalidates_all(self):
        prior = sd.subjects(w, self.f.pp, self.data)
        self.assertEqual(self.ctx['source']['decision']['status'], 'verified')
        self.assertIn('SYNTHETIC', self.ctx['source']['decision']['text'])
        self.assertEqual(sd.source_context(self.f.p, self.f.b)['decision']['status'], 'reference_only')
        self.f.evidence.write_text('Synthetic changed: keep dialogue clear and remove sound bed.', encoding='utf-8')
        self.f.read(); self.f.p['sources']['decision'] = w.ref(self.f.evidence, self.f.pp.parent); self.f.save()
        updated = sd.context(w, self.f.pp)
        self.assertNotEqual(self.ctx['source_sha256'], updated['source_sha256'])
        self.assertNotEqual(self.ctx['input_sha256'], updated['input_sha256'])
        self.assertNotEqual(prior['scene_findings'][0]['subject_sha256'], sd.subjects(w, self.f.pp, self.data)['scene_findings'][0]['subject_sha256'])
        self.assertIn('SOUND_CONTEXT_STALE', self.check()[1])
        refreshed = sd.template(w, self.f.pp, self.data)
        self.assertEqual(refreshed['review']['status'], 'pending')
        self.assertEqual(refreshed['review']['scene_findings'][0]['status'], 'pending')
    def test_empty_findings_block(self):
        self.data['review']['scene_findings'] = []
        self.assertIn('SOUND_FINDINGS_COVERAGE_INVALID', self.check()[1])
    def _sign(self):
        self.data['author']['reviewer'] = 'author'
        self.data.update(status='pass', pending=[])
        self.data['decision_sha256'] = sd.decision_subject(self.data)
        subjects = sd.subjects(w, self.f.pp, self.data)
        self.data['review'].update(status='pass', reviewer='reviewer', source_sha256=self.ctx['source_sha256'],
            decision_sha256=self.data['decision_sha256'], observation='Concrete synthetic independent observation.',
            author_initial=w.ref(self.f.pp.parent / 'author.txt', self.f.pp.parent),
            source_initial=w.ref(self.f.pp.parent / 'reviewer.txt', self.f.pp.parent),
            discussion=w.ref(self.f.pp.parent / 'discussion.txt', self.f.pp.parent))
        for group in ('scene_findings', 'node_findings'):
            self.data['review'][group] = [dict(row, status='pass', observation='Concrete synthetic source and sound finding.') for row in subjects[group]]
    def test_sound_chain_requires_proper_decisions_and_grounded_placements(self):
        self.f.read(); self.f.b['segments'][1]['shots'][0]['sfx'] = '无'; self.f.save()
        self.ctx = sd.context(w, self.f.pp); self.data = sd.template(w, self.f.pp)
        self.data['author']['coverage'][0].update(decision='add', reason='The source paper action warrants an audible start.')
        uid = self.ctx['source']['units'][0]['id']; shots = self.ctx['targets']
        def n(nid, decision, ix, text, event=None):
            row = {'id': nid, 'source_unit_ids': [uid], 'kind': 'paper', 'purpose_tags': [], 'decision': decision,
                   'reason': 'This source action carries the same paper sound across the adjoining shots.',
                   'placements': [{'target': shots[ix]['target'], 'field': 'sfx', 'expected_text': text}]}
            if event is not None: row['event'] = event
            return row
        start = n('start', 'add', 0, '纸张摩擦声', {'id': 'e', 'phase': 'start'})
        continuation = n('cont', 'continue', 1, '纸张摩擦声')
        end = n('end', 'stop', 2, '无', {'id': 'e', 'phase': 'end', 'from': 'cont'})
        self.data['author']['nodes'] = [start, continuation, end]; self._sign()
        self.assertIn('SOUND_DECISION_EVENT_REQUIRED', self.check()[1])
        continuation['event'] = {'id': 'e', 'phase': 'continue', 'from': 'start'}
        self._sign(); self.assertEqual(self.check()[1], [])
        start['decision'] = 'omit_emphasis'; self._sign()
        self.assertIn('SOUND_SCENE_NODE_REQUIRED', self.check()[1])
        start['decision'] = 'add'; start['placements'][0]['target'] = shots[3]['target']; self._sign()
        self.assertIn('SOUND_PLACEMENT_SOURCE_UNRELATED', self.check()[1])

    def test_ten_column_vocal_placement_chain_and_review_dependencies(self):
        f = self.f
        def save():
            w.save_task(f.pp, f.p, f.rp, f.r, f.bp, f.b)
        f.p['config']['shot_design_contract'] = 'ten-column/1'
        segments = f.b['segments']
        source_id = segments[0]['shots'][0]['action_ids'][0]
        for seg, phase in zip(segments, ('start', 'end')):
            seg['shots'] = seg['shots'][:1]
            shot = seg['shots'][0]
            for speech in shot['speech']:
                speech['performance'] = '心里害怕，压低声音，句尾发颤。'
            shot['photography'] = dict(body='fixed', optics='none', time_mode='normal', relation='opening',
                camera_pos='门侧', camera_angle='平视', camera_height_m=1.4, camera_distance_m=2,
                lens_mm=50, aperture=4, dof='中景深', composition=['手指和纸面同框'])
            shot['shot_design'] = dict(composition='centered', view={'kind':'third_person'}, angle='eye_level',
                framing='握纸的手占据前景', focus='纸张和手指清晰可见', effects=[],
                vocal=[dict(source='ines', source_id=source_id, when='看到纸上的签名时',
                            sound='一声短促的惊叫', event='cry', phase=phase)])
            shot.update(sfx='无', transition=w.shot_design.transition_text(shot))
        save()
        self.ctx = sd.context(w, f.pp)
        self.data = sd.template(w, f.pp)
        self.data['author']['coverage'][0].update(decision='add', reason='The adopted scene calls for an audible reaction to the signature.')
        nodes = self.data['author']['nodes']
        for target, phase, decision in zip(self.ctx['targets'], ('start', 'end'), ('add', 'stop')):
            event = {'id':'cry', 'phase':phase}
            if phase == 'end':
                event['from'] = 'start'
            nodes.append(dict(id=phase, source_unit_ids=[source_id], kind='reaction', purpose_tags=[],
                decision=decision, reason='The same audible reaction dies away across the cut.', event=event,
                placements=[dict(target=target['target'], field='vocal', expected_text=target['vocal'])]))
        self._sign()
        self.assertEqual(self.check()[1], [])
        node = nodes[0]
        placement = node['placements'][0]
        placement['field'] = 'sfx'
        self.assertIn('SOUND_PLACEMENT_STALE', self.check()[1])
        placement['field'] = 'vocal'
        node['source_unit_ids'] = [segments[0]['shots'][0]['speech'][0]['unit_id']]
        self.assertIn('SOUND_PLACEMENT_SOURCE_UNRELATED', self.check()[1])
        node['source_unit_ids'] = [source_id]
        first = segments[0]['shots'][0]['shot_design']['vocal'][0]
        for key, change in (('event', 'another-event'), ('source', '旁侧另一个人'), ('sound', '断续的喘息')):
            with self.subTest(change=key):
                original = first[key]
                first[key] = change
                save()
                self.assertIn('SOUND_CONTEXT_STALE', self.check()[1])
                refreshed = sd.template(w, f.pp, self.data)
                self.assertEqual([finding['status'] for finding in refreshed['review']['node_findings']], ['pending', 'pending'])
                first[key] = original
        f.p['config']['sound_decision_contract']['scope'] = {'type':'segments', 'segment_ids':[segments[1]['id']]}
        save()
        self.ctx = sd.context(w, f.pp)
        self.data = sd.template(w, f.pp)
        for scene in self.data['author']['coverage']:
            scene.update(decision='natural_only', reason='Only the first reaction trails off into this shot.')
        end = nodes[-1]
        end['event'].pop('from')
        end['event']['incoming'] = dict(target=placement['target'], field='vocal',
            expected_text='一声短促的惊叫', basis='The reaction in the preceding shot continues across the cut.')
        self.data['author']['nodes'] = [end]
        self._sign()
        self.assertEqual(self.check()[1], [])
        first['source_id'] = segments[0]['shots'][0]['speech'][0]['unit_id']
        save()
        self.assertIn('SOUND_EVENT_INCOMING_INVALID', self.check()[1])
        del f.p['config']['shot_design_contract']
        save()
        self.assertIn('SOUND_PLACEMENT_INVALID', self.check()[1])
    def test_incoming_anchor_must_be_real_and_previous(self):
        self.f.read(); self.f.p['config']['sound_decision_contract']['scope'] = {'type': 'segments', 'segment_ids': ['EP01_B']}; self.f.save()
        self.ctx = sd.context(w, self.f.pp); self.data = sd.template(w, self.f.pp)
        self.data['author']['coverage'][0].update(decision='continue', reason='The paper sound continues across the prior scene cut.')
        target = self.ctx['targets'][0]; prev = target['previous']; uid = self.ctx['source']['units'][0]['id']
        event = {'id': 'e', 'phase': 'continue', 'incoming': 'invented'}
        node = {'id': 'n', 'source_unit_ids': [uid], 'kind': 'paper', 'purpose_tags': [], 'decision': 'continue',
                'reason': 'The preceding paper sound extends into this linked shot.', 'event': event,
                'placements': [{'target': target['target'], 'field': 'sfx', 'expected_text': '纸张摩擦声'}]}
        self.data['author']['nodes'] = [node]; self._sign()
        self.assertIn('SOUND_EVENT_INCOMING_INVALID', self.check()[1])
        event['incoming'] = {'target': prev['target'], 'field': 'sfx', 'expected_text': '纸张摩擦声',
                             'basis': 'The adjacent prior shot explicitly has the same continuous paper sound.'}
        self._sign(); self.assertEqual(self.check()[1], [])
        old_subject = sd.subjects(w, self.f.pp, self.data)['node_findings'][0]['subject_sha256']
        self.f.read(); self.f.b['segments'][0]['shots'][1]['sfx'] = '改变前镜声响'; self.f.save()
        self.assertNotEqual(old_subject, sd.subjects(w, self.f.pp, self.data)['node_findings'][0]['subject_sha256'])
        self.assertIn('SOUND_EVENT_INCOMING_INVALID', self.check()[1])
    def test_pending_and_registered_resource_identity_stales(self):
        self.f.read()
        self.f.r.setdefault('pending_images', []).append({'id': 'pending-prop', 'kind': 'prop', 'entity_id': 'door',
            'code': 'Prop3099', 'state_id': 'closed', 'version': 'v1', 'anchors': ['heavy metal surface']})
        self.f.b['segments'][0]['shots'][0]['resource_ids'].append('pending-prop'); self.f.save()
        ctx = sd.context(w, self.f.pp)
        pending = next(x for x in ctx['source']['resources'] if x['id'] == 'pending-prop')
        self.assertEqual(pending['selection'], 'pending'); self.assertIsNone(pending['file'])
        self.f.read(); self.f.r['pending_images'][0]['version'] = 'v2'; self.f.save()
        self.assertNotEqual(ctx['input_sha256'], sd.context(w, self.f.pp)['input_sha256'])
        self.f.read(); self.f.r['items'][0]['file']['sha256'] = 'a' * 64; self.f.save()
        self.assertNotEqual(ctx['source_sha256'], sd.context(w, self.f.pp)['source_sha256'])
    def test_remote_chain_and_real_anchor_across_unlogged_shot(self):
        uid = self.ctx['source']['units'][0]['id']; shots = self.ctx['targets']
        self.data['author']['coverage'][0].update(decision='add', reason='Paper sound starts with the original action.')
        def node(nid, target, decision, event):
            return {'id': nid, 'source_unit_ids': [uid], 'kind': 'paper', 'purpose_tags': [], 'decision': decision,
                    'reason': 'The original paper sound extends across the intervening shot as a bridge.', 'event': event,
                    'placements': [{'target': target, 'field': 'sfx', 'expected_text': '纸张摩擦声'}]}
        start = node('start', shots[0]['target'], 'add', {'id': 'e', 'phase': 'start'})
        continuation = node('continued', shots[2]['target'], 'continue', {'id': 'e', 'phase': 'continue', 'from': 'start'})
        self.data['author']['nodes'] = [start, continuation]; self._sign()
        self.assertEqual(self.check()[1], [])
        continuation['event']['from'] = 'missing'; self._sign()
        self.assertIn('SOUND_EVENT_REFERENCE_INVALID', self.check()[1])
        self.f.read(); self.f.p['config']['sound_decision_contract']['scope'] = {'type': 'segments', 'segment_ids': ['EP01_B']}; self.f.save()
        self.ctx = sd.context(w, self.f.pp); self.data = sd.template(w, self.f.pp)
        self.data['author']['coverage'][0].update(decision='continue', reason='Paper sound continues after the intervening shot.')
        incoming = {'target': shots[0]['target'], 'field': 'sfx', 'expected_text': '纸张摩擦声', 'basis': 'The first shot started this sound and the intervening shot does not end it.'}
        continuation = node('continued', self.ctx['targets'][0]['target'], 'continue', {'id': 'e', 'phase': 'continue', 'incoming': incoming})
        continuation['source_unit_ids'] = [self.ctx['source']['units'][0]['id']]
        self.data['author']['nodes'] = [continuation]; self._sign()
        self.assertEqual(self.check()[1], [])
        incoming['target'] = 'shot:invented/shot01'; self._sign()
        self.assertIn('SOUND_EVENT_INCOMING_INVALID', self.check()[1])
    def test_sound_policy_document_change_stales_subjects(self):
        from types import SimpleNamespace
        policy_root = Path(self.tmp.name) / 'rules'
        (policy_root / 'references').mkdir(parents=True)
        rule = policy_root / 'references' / 'sound-effects.md'
        rule.write_text('Version one', encoding='utf-8')
        api = SimpleNamespace(PACKAGE=policy_root, digest=w.digest)
        original_fn = sd._sound_policy
        try:
            sd._sound_policy = lambda ignored: original_fn(api)
            first = sd.context(w, self.f.pp)
            first_subject = sd.subjects(w, self.f.pp, self.data)['scene_findings'][0]['subject_sha256']
            rule.write_text('Version two', encoding='utf-8')
            second = sd.context(w, self.f.pp)
            self.assertNotEqual(first['input_sha256'], second['input_sha256'])
            self.assertNotEqual(first_subject, sd.subjects(w, self.f.pp, self.data)['scene_findings'][0]['subject_sha256'])
            self.assertIsNone(second['sound_policy']['sound-decisions.md'])
        finally: sd._sound_policy = original_fn
    def test_scoped_soundscape_and_silent_graphic(self):
        self.f.read()
        self.f.b['segments'][0]['sound'] = '镜01：房间底声；镜02：无声'
        self.f.b['segments'][0]['shots'][1].update(environment={'kind': 'source_graphic'}, speech=[], sfx='无')
        self.f.save()
        self.ctx = sd.context(w, self.f.pp); self.data = sd.template(w, self.f.pp)
        shots = self.ctx['targets']
        self.assertEqual(shots[0]['soundscape'], '房间底声')
        self.assertEqual(shots[1]['soundscape'], '无声')
        with self.assertRaises(ValueError): sd._shot_soundscapes({'sound': '镜01：房间底声；镜02：室外雨声', 'shots': [{}, {'environment': {'kind': 'source_graphic'}}]})
        node = {'id': 'n', 'source_unit_ids': [self.ctx['source']['units'][0]['id']], 'kind': 'ambience',
                'purpose_tags': [], 'decision': 'add', 'reason': 'The room ambience supports the source action.',
                'placements': [{'target': shots[1]['target'], 'field': 'soundscape', 'expected_text': '房间底声'}]}
        self.data['author']['nodes'] = [node]; self._sign()
        self.assertIn('SOUND_PLACEMENT_STALE', self.check()[1])
        node['placements'][0]['target'] = shots[0]['target']; self._sign()
        self.assertNotIn('SOUND_PLACEMENT_STALE', self.check()[1])
    def test_range_change_preserves_unrelated_node(self):
        self.f.read(); self.f.b['segments'][0]['sound'] = '镜01：房间底声；镜02：窗外风声'; self.f.save()
        self.ctx = sd.context(w, self.f.pp); self.data = sd.template(w, self.f.pp)
        self.data['author']['coverage'][0].update(decision='add', reason='The room sound supports the original paper action.')
        self.data['author']['nodes'] = [{'id': 'n', 'source_unit_ids': [self.ctx['source']['units'][0]['id']],
            'kind': 'ambience', 'purpose_tags': [], 'decision': 'add', 'reason': 'Room tone grounds the action in its setting.',
            'placements': [{'target': self.ctx['targets'][0]['target'], 'field': 'soundscape', 'expected_text': '房间底声'}]}]
        self._sign(); self.assertEqual(self.check()[1], [])
        self.f.read(); self.f.b['segments'][0]['sound'] = '镜01：房间底声；镜02：窗外雨声'; self.f.save()
        refreshed = sd.template(w, self.f.pp, self.data)
        self.assertEqual(refreshed['review']['status'], 'pending')
        self.assertEqual(refreshed['review']['node_findings'][0]['status'], 'pass')
        self.assertIn('node_findings:n', refreshed['refresh']['retained'])
    def test_sound_range_ambiguous_rejected(self):
        for text in ('镜01：A；镜01—02：B', '镜01：A', '前置；镜02：B', '镜01：A；镜02—99：B'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                sd._shot_soundscapes({'sound': text, 'shots': [{}, {}]})
        self.assertEqual(sd._shot_soundscapes({'sound': '统一环境声', 'shots': [{}, {}]}), ['统一环境声', '统一环境声'])
    def test_refresh_detects_remote_anchor_but_ignores_unrelated_prefix(self):
        self.f.read()
        self.f.b['segments'][0]['shots'].append(copy.deepcopy(self.f.b['segments'][0]['shots'][1]))
        self.f.p['config']['sound_decision_contract']['scope'] = {'type': 'segments', 'segment_ids': ['EP01_B']}
        self.f.save()
        self.ctx = sd.context(w, self.f.pp); self.data = sd.template(w, self.f.pp)
        self.data['author']['coverage'][0].update(decision='continue', reason='The source sound bridges into this range.')
        anchor = self.ctx['incoming_targets'][0]; target = self.ctx['targets'][0]
        self.data['author']['nodes'] = [{'id': 'bridge', 'source_unit_ids': [self.ctx['source']['units'][0]['id']],
            'kind': 'paper', 'purpose_tags': [], 'decision': 'continue',
            'reason': 'The earlier sound continues over the intervening shots.',
            'placements': [{'target': target['target'], 'field': 'sfx', 'expected_text': '纸张摩擦声'}],
            'event': {'id': 'e', 'phase': 'continue', 'incoming': {'target': anchor['target'], 'field': 'sfx',
                'expected_text': '纸张摩擦声', 'basis': 'The earlier audible paper sound is explicitly carried across these shots.'}}}]
        self._sign(); self.assertEqual(self.check()[1], [])
        old_input = self.ctx['input_sha256']
        self.f.read(); self.f.b['segments'][0]['shots'][1]['sfx'] = '无关的声音变化'; self.f.save()
        self.assertEqual(old_input, sd.context(w, self.f.pp)['input_sha256'])
        self.assertEqual(sd.template(w, self.f.pp, self.data)['review']['status'], 'pass')
        self.f.read(); self.f.b['segments'][0]['shots'][0]['sfx'] = '原声已经改变'; self.f.save()
        self.assertEqual(old_input, sd.context(w, self.f.pp)['input_sha256'])
        refreshed = sd.template(w, self.f.pp, self.data)
        self.assertEqual(refreshed['review']['status'], 'pending')
        self.assertEqual(refreshed['review']['node_findings'][0]['status'], 'pending')
        self.assertIn('node_findings:bridge', refreshed['refresh']['recheck'])
    def test_model_readiness_preserves_current_failures(self):
        baseline = copy.deepcopy(self.data)
        cases = ('pass', 'root_fail', 'local_fail', 'node_fail', 'missing', 'stale_pass', 'stale_root_fail', 'stale_local_fail', 'stale_node_fail')
        for case in cases:
            with self.subTest(case=case):
                self.data = copy.deepcopy(baseline)
                if case in ('node_fail', 'stale_node_fail'):
                    self.data['author']['nodes'] = [{'id': 'n', 'source_unit_ids': [self.ctx['source']['units'][0]['id']],
                        'kind': 'paper', 'purpose_tags': [], 'decision': 'add',
                        'reason': 'The paper movement is a meaningful source action.',
                        'placements': [{'target': self.ctx['targets'][0]['target'], 'field': 'sfx', 'expected_text': '纸张摩擦声'}]}]
                    self._sign()
                    self.data['review']['node_findings'][0]['status'] = 'fail'
                    if case == 'stale_node_fail': self.data['review']['node_findings'][0]['subject_sha256'] = '0' * 64
                if case == 'root_fail': self.data['review']['status'] = 'fail'
                if case == 'local_fail': self.data['review']['scene_findings'][0]['status'] = 'fail'
                if case == 'missing': self.data['review']['status'] = 'pending'
                if case in ('stale_pass', 'stale_root_fail'):
                    self.data['input_sha256'] = '0' * 64
                    if case == 'stale_root_fail': self.data['review']['status'] = 'fail'
                if case == 'stale_local_fail':
                    self.data['review']['scene_findings'][0].update(status='fail', subject_sha256='0' * 64)
                result, errors = self.check()
                expected = 'pass' if case == 'pass' else 'fail' if case in ('root_fail', 'local_fail', 'node_fail') else 'pending'
                self.assertEqual(result['model'], expected)
                self.assertEqual(result['program'], 'pass' if case == 'pass' else 'fail')
                self.assertEqual(result['media'], 'not_verified')
    def test_disabled_and_bad_flag(self):
        p = copy.deepcopy(self.f.p); del p['config']['sound_decision_contract']
        self.assertFalse(sd.enabled(p)); self.assertIsNone(sd.source_context(p, self.f.b))
        p['config']['sound_decision_contract'] = {'protocol': 'invalid', 'scope': {'type': 'task'}}
        with self.assertRaises(ValueError): sd.enabled(p)

if __name__ == '__main__': unittest.main()
