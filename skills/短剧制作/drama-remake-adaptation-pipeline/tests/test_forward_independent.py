"""Independent requirement-based offline tests; no platform/media-effect certification."""
import copy
from pathlib import Path
import unittest

import test_pipeline as inherited
p = inherited.p


class ForwardIndependentTests(unittest.TestCase):
    setUp = inherited.PipelineTests.setUp
    put = inherited.PipelineTests.put
    manifest = inherited.PipelineTests.manifest
    submit = inherited.PipelineTests.submit
    accept = inherited.PipelineTests.accept

    def local(self, name, value):
        path = self.root / 'native' / name
        p.save(path, value)
        return path

    def ref(self, path):
        return {'path': str(path), 'sha256': p.sha(path)}

    def complete(self):
        for stage in p.STAGES:
            self.accept(stage, self.submit(stage))

    def attach_content(self, stage, path):
        # Synthetic accepted professional payload, not a real content review.
        record = self.state['stages'][stage]
        for field in ('files', 'content_files'):
            record[field].update(p.snapshot([path]))

    def units(self):
        def node(key, stage, deps=(), boundaries=()):
            return {'id': key, 'stage': stage, 'locator': key,
                    'depends_on': list(deps), 'boundaries': list(boundaries)}
        return [node('gown', 'assets'), node('ep1-shot', 'prompts', ['gown'], ['ep1-neighbor']),
                node('ep2-shot', 'prompts', ['gown']), node('ep1-neighbor', 'prompts'),
                node('voice', 'binding'), node('ep1-bind', 'binding', ['ep1-shot', 'voice']),
                node('ep2-bind', 'binding', ['ep2-shot', 'voice']),
                node('ep1-video', 'generation', ['ep1-bind']), node('ep2-video', 'generation', ['ep2-bind']),
                node('captions', 'roughcut', ['ep1-video', 'ep2-video']), node('mix', 'sound', ['captions'])]

    def repair(self, kind='asset', targets=None):
        mapping = self.local('existing-professional-map.json', {'project_id': self.state['project_id'], 'entries': self.units()})
        self.attach_content('assets', mapping)
        request = {'project_id': self.state['project_id'], 'kind': kind, 'targets': targets or ['gown'],
                   'maps': [self.ref(mapping)], 'coverage_complete': True, 'reason': 'authorized local repair'}
        return self.local('repair.json', request), request, mapping

    def update_request(self):
        old = p.pinned_tools(self.state)
        changes = [{'path': path, 'before': old[path], 'after': p.sha(path)} for path in p.tool_changes(self.state)]
        subjects = p.content_snapshot(self.state)
        deliveries = {key: row.get('delivery_id') for key, row in self.state['stages'].items()
                      if row.get('status') in ('accepted', 'awaiting_user_review')}
        proof = self.local('tool-check.json', {'fixture': 'Offline compatibility evidence only'})
        review = self.local('tool-review.json', {'status': 'PASS', 'reviewer': 'independent',
            'observation': 'Offline targeted compatibility recheck', 'subjects': subjects, 'changes': changes,
            'deliveries': deliveries, 'open_issues': [], 'evidence': self.ref(proof)})
        return self.local('tool-update.json', {'project_id': self.state['project_id'], 'kind': 'check',
            'subjects': subjects, 'changes': changes, 'deliveries': deliveries, 'review': self.ref(review)})

    def test_tool_update_preserves_approved_work_then_revalidates(self):
        self.complete()
        prior = copy.deepcopy(self.state['stages'])
        tool = self.compat / 'scripts/remake_contract.py'
        tool.write_text('new checker fixture', encoding='utf-8')
        self.assertEqual(p.stale(self.state), [])
        self.assertEqual(p.status(self.state)['next_action'], 'revalidate_tools')
        p.revalidate_tools(self.state, self.root, self.update_request())
        self.assertEqual(p.tool_changes(self.state), [])
        for stage in p.STAGES:
            self.assertEqual(self.state['stages'][stage]['approval'], prior[stage]['approval'])
            self.assertEqual(self.state['stages'][stage]['delivery_id'], prior[stage]['delivery_id'])

    def test_tool_update_cannot_launder_changed_script(self):
        self.complete()
        (self.compat / 'scripts/remake_contract.py').write_text('updated', encoding='utf-8')
        request = self.update_request()
        Path(self.state['stages']['script']['deliverables']['spanish_docx'][0]).write_text('changed story', encoding='utf-8')
        with self.assertRaises(ValueError):
            p.revalidate_tools(self.state, self.root, request)

    def test_shared_gown_reaches_both_episodes_and_boundary_only(self):
        self.complete()
        path, _, _ = self.repair()
        plan = p.impact(self.state, self.root, path)
        self.assertEqual(plan['status'], 'READY')
        affected = {row['id'] for row in plan['affected']}
        self.assertTrue({'ep1-shot', 'ep2-shot', 'ep1-video', 'ep2-video'} <= affected)
        self.assertNotIn('ep1-neighbor', affected)
        self.assertIn('ep1-neighbor', {row['id'] for row in plan['boundary_review']})
        p.scoped_repair(self.state, self.root, path)
        self.assertEqual(self.state['stages']['analysis']['status'], 'accepted')
        self.assertEqual(self.state['stages']['script']['status'], 'accepted')
        self.assertEqual(self.state['stages']['bgm']['status'], 'accepted')

    def test_unknown_dependencies_do_not_claim_no_impact(self):
        self.complete()
        path, request, _ = self.repair()
        request['coverage_complete'] = False
        p.save(path, request)
        self.assertEqual(p.impact(self.state, self.root, path)['status'], 'NEEDS_SCOPE_REVIEW')
        with self.assertRaises(ValueError):
            p.scoped_repair(self.state, self.root, path)

    def test_audio_supplement_does_not_rewrite_prompts_or_assets(self):
        self.complete()
        path, _, _ = self.repair('audio', ['voice'])
        plan = p.impact(self.state, self.root, path)
        self.assertEqual({row['stage'] for row in plan['affected']}, {'binding', 'generation', 'roughcut', 'sound'})
        before = copy.deepcopy(self.state['stages'])
        p.scoped_repair(self.state, self.root, path)
        self.assertEqual(self.state['stages'], before)

    def test_subtitle_projection_protects_picture_and_dialogue(self):
        self.complete()
        path, request, _ = self.repair('subtitle', ['captions'])
        projection = self.local('saved-projection.json', {'picture': 'unchanged', 'dialogue': 'unchanged'})
        request['preserved_projections'] = {key: {'before': self.ref(projection), 'after': self.ref(projection)}
                                            for key in ('picture', 'dialogue')}
        p.save(path, request)
        plan = p.impact(self.state, self.root, path)
        self.assertEqual(plan['baseline_only'], ['mix'])
        changed = self.local('changed-picture.json', {'picture': 'changed duration'})
        request['preserved_projections']['picture']['after'] = self.ref(changed)
        p.save(path, request)
        with self.assertRaises(ValueError):
            p.impact(self.state, self.root, path)

    def prepare_chain(self):
        self.complete()
        image = Path(self.state['stages']['assets']['deliverables']['actual_assets'][0])
        audio = self.root / 'native' / 'own-voice.wav'
        audio.parent.mkdir(parents=True, exist_ok=True)
        audio.write_bytes(b'RIFF' + b'0000' + b'WAVE' + b'fixture audio, not heard')
        _, source_map = p.adopted_prompt_map(self.state, self.root)
        self.source_targets = [shot['target'] for entry in source_map['entries'] for shot in entry.get('shots', [])]
        self.plan = self.local('reference-plan.json', {'project_id': self.state['project_id'], 'units': [
            {'id': 'ep1-shot', 'source_targets': self.source_targets, 'references': {'I1': {'kind': 'image', 'file': self.ref(image)},
                                            'A1': {'kind': 'audio', 'file': self.ref(audio), 'entity_id': 'heroine'}}}]})
        self.attach_content('prompts', self.plan)
        self.image, self.audio = image, audio
        self.target = {'platform_project_id': 'real-platform-id-fixture'}
        self.timeline = {'guid': 'timeline-fixture', 'picture_version': 'v1', 'fps': 30,
                         'duration_us': 1000000, 'timebase': 'locked_edit'}
        self.authorization = self.put('native/authorization.txt', 'Authorized fixture scope; no real platform actions')

    def receipt(self, step, suffix=''):
        previous = {'generation': 'binding', 'roughcut': 'generation', 'sound': 'roughcut'}.get(step)
        inputs = dict(self.state['stages']['prompts']['files'])
        if previous:
            inputs.update(self.state['operations'][previous]['files'])
        if step == 'sound':
            inputs.update(self.state['stages']['bgm']['files'])
        data = {'protocol': 'specialist-handoff/1', 'step': step, 'project_id': self.state['project_id'],
                'coverage': self.state['scope'], 'through': 'sound', 'producer': p.ROUTES[step],
                'readback': True, 'open_issues': [], 'target': self.target,
                'authorization': self.ref(self.authorization), 'inputs': inputs}
        if step == 'binding':
            data.update(plan=self.ref(self.plan), units=[{'id': 'ep1-shot', 'series_id': 'series-1',
                'storyboard_id': 'storyboard-1', 'source_targets': self.source_targets, 'references': [
                    {'code': 'I1', 'kind': 'image', 'native_id': 'native-image-1', 'native_node_verified': True, 'file': self.ref(self.image)},
                    {'code': 'A1', 'kind': 'audio', 'native_id': 'native-audio-1', 'native_node_verified': True, 'file': self.ref(self.audio), 'entity_id': 'heroine'}]}])
        elif step == 'generation':
            video = self.root / 'native' / ('video' + suffix + '.mp4')
            video.write_bytes(b'0000ftypisom' + b'fixture synthetic video container only')
            frame = self.root / 'native' / ('comparison' + suffix + '.png')
            frame.write_bytes(self.image.read_bytes())
            map_path, mapping = p.adopted_prompt_map(self.state, self.root)
            shots = {shot['target']: shot for entry in mapping['entries'] for shot in entry.get('shots', [])}
            checks = {name: {'status': 'pass', 'observation': 'SIMULATED structure only'}
                      for name in ('camera', 'action', 'contact', 'continuity')}
            comparison = {'protocol': 'remake-generated-comparison/1', 'project_id': self.state['project_id'],
                'reviewer': 'SIMULATED', 'source_map': self.ref(map_path), 'video': self.ref(video),
                'items': [{'target': target, 'source_shot_id': shots[target].get('source_shot_id'),
                    'output_span': {'start': i, 'end': i + 1}, 'checks': copy.deepcopy(checks),
                    'evidence': [self.ref(frame)]} for i, target in enumerate(self.source_targets)]}
            data.update(settings={'require_hd': True}, units=[{'id': 'ep1-shot', 'storyboard_id': 'storyboard-1',
                'adopted': True, 'downloaded': True, 'native_video_id': 'video-1', 'hd': True,
                'file': self.ref(video), 'last_frame': self.ref(self.image), 'source_comparison': comparison}])
        else:
            draft = self.local('draft' + suffix + '.json', {'native': 'saved fixture'})
            data.update(timeline=self.timeline, saved=True, native_readback=True,
                draft_files=[self.ref(draft)], picture_handoff=self.ref(self.local('picture-handoff' + suffix + '.json', {'fixture': True})),
                time_mapping=self.ref(self.local('mapping' + suffix + '.json', {'fixture': True})))
            if step == 'sound':
                data['music_selection_basis'] = self.ref(self.local('selection.json', {'fixture': 'authorized selection'}))
        return data

    def save_receipt(self, data, suffix=''):
        step = data['step']
        evidence = self.local(step + '-evidence' + suffix + '.json', {'status': 'PASS', 'reviewer': 'professional-fixture',
            'observation': 'Offline contract check only', 'project_id': self.state['project_id'],
            'step': step, 'target': data['target'], 'inputs': data['inputs'],
            **{k: data[k] for k in ('native_changes',) if k in data}, 'picture_projection_preserved': True})
        data['evidence'] = self.ref(evidence)
        path = self.root / 'native' / (step + '-receipt' + suffix + '.json')
        contract = self.local(step + '-contract' + suffix + '.json', {'task_id': self.state['project_id'] + ':' + step,
            'workflows': [{'inputs': list(data['inputs']), 'outputs': [str(path)]}]})
        gate_state = self.local(step + '-gate' + suffix + '.json', {'fixture': True})
        data['gate'] = {'contract': str(contract), 'state': str(gate_state)}
        p.save(path, data)
        return path

    def run_step(self, step, suffix=''):
        data = self.receipt(step, suffix)
        p.handoff(self.state, self.root, self.save_receipt(data, suffix))
        return data

    def test_offline_chain_has_no_extra_user_gate(self):
        self.prepare_chain()
        for step in p.OPERATIONS:
            self.run_step(step)
        self.assertEqual(p.status(self.state)['status'], 'COMPLETE')
        self.assertEqual(len([h for h in self.state['history'] if h['event'] == 'accepted']), 5)
        self.assertFalse(self.state['operations']['sound']['media_effect_verified_by_controller'])

    def test_binding_rejects_different_file_for_same_adopted_code(self):
        self.prepare_chain()
        data = self.receipt('binding')
        other = self.root / 'native' / 'wrong-person.wav'
        other.write_bytes(b'RIFF0000WAVEwrong voice fixture')
        data['units'][0]['references'][1]['file'] = self.ref(other)
        data['units'][0]['references'][1]['entity_id'] = 'another-person'
        with self.assertRaises(ValueError):
            p.handoff(self.state, self.root, self.save_receipt(data))

    def test_generation_task_success_without_adoption_is_rejected(self):
        self.prepare_chain()
        self.run_step('binding')
        data = self.receipt('generation')
        data['units'][0]['adopted'] = False
        with self.assertRaises(ValueError):
            p.handoff(self.state, self.root, self.save_receipt(data))

    def test_replacing_binding_invalidates_existing_generated_consumers(self):
        self.prepare_chain()
        for step in p.OPERATIONS:
            self.run_step(step)
        # Same codes, new native targets: old adopted video cannot certify this new binding.
        data = self.receipt('binding')
        data['units'][0]['storyboard_id'] = 'replacement-storyboard'
        p.handoff(self.state, self.root, self.save_receipt(data, '-replacement'))
        self.assertNotEqual(self.state['operations']['generation']['status'], 'verified')

    def test_sound_cannot_redirect_to_another_draft(self):
        self.prepare_chain()
        for step in ('binding', 'generation', 'roughcut'):
            self.run_step(step)
        data = self.receipt('sound', '-other')
        data['target'] = {'platform_project_id': 'another-project'}
        with self.assertRaises(ValueError):
            p.handoff(self.state, self.root, self.save_receipt(data))

    def test_changed_adopted_map_cannot_silently_drop_second_episode(self):
        self.complete()
        path, request, mapping = self.repair()
        data = p.read(mapping)
        data['entries'] = [node for node in data['entries'] if node['id'] not in ('ep2-shot', 'ep2-bind', 'ep2-video')]
        for node in data['entries']:
            node['depends_on'] = [key for key in node['depends_on'] if not key.startswith('ep2-')]
        p.save(mapping, data)
        request['maps'] = [self.ref(mapping)]
        p.save(path, request)
        with self.assertRaises(ValueError):
            p.impact(self.state, self.root, path)

    def test_legal_sound_commit_can_advance_owned_native_bytes(self):
        self.prepare_chain()
        for step in ('binding', 'generation', 'roughcut'):
            self.run_step(step)
        prior = self.state['operations']['roughcut']
        draft = Path(prior['native_files'][0])
        old = prior['files'][str(draft)]
        data = self.receipt('sound', '-new-mix')
        p.save(draft, {'native': 'saved fixture', 'music': 'legitimate sound commit'})
        data['draft_files'] = [self.ref(draft)]
        data['native_changes'] = {str(draft): {'before': old, 'after': p.sha(draft)}}
        p.handoff(self.state, self.root, self.save_receipt(data, '-new-mix'))
        self.assertEqual(p.stale(self.state), [])
        self.assertEqual(self.state['operations']['roughcut']['files'][str(draft)], p.sha(draft))
        self.assertEqual(self.state['operations']['sound']['status'], 'verified')


if __name__ == '__main__':
    unittest.main()

