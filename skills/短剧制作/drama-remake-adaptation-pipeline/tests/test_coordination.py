"""Offline contracts and negative cases; fixtures are not native-media certification."""
import base64
import copy
from pathlib import Path
import unittest
from unittest.mock import patch

import test_pipeline as inherited

p = inherited.p
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9Zl1sAAAAASUVORK5CYII=')


class CoordinationTests(unittest.TestCase):
    setUp = inherited.PipelineTests.setUp
    put = inherited.PipelineTests.put
    manifest = inherited.PipelineTests.manifest
    submit = inherited.PipelineTests.submit
    accept = inherited.PipelineTests.accept

    def ref(self, path):
        return {'path': str(path.resolve()), 'sha256': p.sha(path)}

    def local(self, name, value):
        path = self.root / 'work' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(value, dict):
            p.save(path, value)
        elif isinstance(value, bytes):
            path.write_bytes(value)
        else:
            path.write_text(value, encoding='utf-8')
        return path

    def finish(self, pending_audio=False):
        nodes = [
            {'id': 'story', 'stage': 'script', 'depends_on': [], 'locator': 'EP01/story'},
            {'id': 'dress', 'stage': 'assets', 'depends_on': ['story'], 'locator': 'Image1001'},
            {'id': 'other-dress', 'stage': 'assets', 'depends_on': [], 'locator': 'Image1002'},
            {'id': 's1', 'stage': 'prompts', 'depends_on': ['dress'], 'locator': 'EP01/A/01', 'boundaries': ['s2']},
            {'id': 's2', 'stage': 'prompts', 'depends_on': [], 'locator': 'EP01/A/02'},
            {'id': 's3', 'stage': 'prompts', 'depends_on': ['dress'], 'locator': 'EP02/B/03'},
            {'id': 'voice', 'stage': 'binding', 'depends_on': [], 'locator': 'Audio1001'},
            {'id': 'bind', 'stage': 'binding', 'depends_on': ['s1', 'voice'], 'locator': 'EP01/A'},
            {'id': 'video', 'stage': 'generation', 'depends_on': ['bind'], 'locator': 'EP01/A'},
            {'id': 'cut', 'stage': 'roughcut', 'depends_on': ['video'], 'locator': 'EP01/subtitle-01'},
            {'id': 'music', 'stage': 'bgm', 'depends_on': ['story'], 'locator': 'EP01/music-region-01'},
            {'id': 'mix', 'stage': 'sound', 'depends_on': ['cut', 'music'], 'locator': 'EP01/mix'},
        ]
        self.map = self.local('professional-source-map.json', {'project_id': self.state['project_id'], 'entries': nodes})
        image = self.local('person.png', PNG)
        audio = self.local('voice.wav', b'RIFF' + b'\x00' * 4 + b'WAVEfmt ' + b'fixture audio')
        native = inherited.PipelineTests.native_fixture(self)
        source_map = p.read(native.source_map)
        self.source_targets = [shot['target'] for entry in source_map['entries'] for shot in entry.get('shots', [])]
        self.plan = self.local('professional-reference-plan.json', {'units': [
            {'id': 'EP01_A', 'source_targets': self.source_targets, 'references': {'Image1001': {'kind': 'image', 'file': self.ref(image)},
                                         'Audio1001': {'kind': 'audio', 'entity_id': 'heroine',
                                                       **({} if pending_audio else {'file': self.ref(audio)})}}}]})
        for stage in p.STAGES:
            path, manifest = self.manifest(stage)
            if stage in ('analysis', 'prompts'):
                extra = self.map if stage == 'analysis' else self.plan
                manifest['deliverables']['unit_map' if stage == 'analysis' else 'reference_plan'] = [str(extra)]
                contract = p.read(manifest['gate']['contract'])
                contract['workflows'][0]['outputs'].append(str(extra))
                p.save(manifest['gate']['contract'], contract)
                p.save(path, manifest)
            self.accept(stage, p.submit(self.state, self.root, stage, path))

    def repair_request(self, kind, targets):
        data = {'project_id': self.state['project_id'], 'kind': kind, 'targets': targets,
                'maps': [self.ref(self.map)], 'coverage_complete': True, 'reason': 'Fixture scoped change'}
        if kind == 'subtitle':
            data['preserved_projections'] = {
                key: {'before': self.ref(self.local(key + '-before.json', {'projection': key})),
                      'after': self.ref(self.local(key + '-after.json', {'projection': key}))}
                for key in ('picture', 'dialogue')}
        return self.local('repair-' + kind + '.json', data)

    def update_request(self):
        subjects = p.content_snapshot(self.state)
        deliveries = {key: row.get('delivery_id') for key, row in self.state['stages'].items()
                      if row.get('status') in ('accepted', 'awaiting_user_review')}
        old = p.pinned_tools(self.state)
        changes = [{'path': value, 'before': old[value], 'after': p.sha(value)} for value in p.tool_changes(self.state)]
        evidence = self.local('tool-recheck.log', 'Fixture: targeted rule checks were run outside production.')
        review = self.local('tool-review.json', {'status': 'PASS', 'reviewer': 'independent fixture',
                            'observation': 'Current frozen subjects checked with changed tool.',
                            'subjects': subjects, 'deliveries': deliveries, 'changes': changes,
                            'open_issues': [], 'evidence': self.ref(evidence)})
        return self.local('tool-update.json', {'project_id': self.state['project_id'], 'kind': 'check',
                          'subjects': subjects, 'deliveries': deliveries, 'changes': changes,
                          'review': self.ref(review)})

    def test_tool_change_retains_all_approvals_but_blocks_new_work(self):
        self.finish()
        before = copy.deepcopy(self.state['stages'])
        target = self.compat / 'scripts/remake_contract.py'
        target.write_text('fixed check', encoding='utf-8')
        self.assertEqual(p.stale(self.state), [])
        self.assertEqual(p.status(self.state)['next_action'], 'revalidate_tools')
        self.assertEqual(self.state['stages'], before)
        with self.assertRaisesRegex(ValueError, 'TOOL_VERSION_CHANGED'):
            p.handoff(self.state, self.root, self.root / 'missing.json')
        request = self.update_request()
        p.revalidate_tools(self.state, self.root, request)
        self.assertEqual(p.tool_changes(self.state), [])
        self.assertTrue(all(row['status'] == 'accepted' for row in self.state['stages'].values()))
        self.assertEqual([row['approval'] for row in self.state['stages'].values()],
                         [row['approval'] for row in before.values()])

    def test_update_cannot_launder_real_content_change(self):
        self.finish()
        (self.compat / 'scripts/remake_contract.py').write_text('new check', encoding='utf-8')
        request = self.update_request()
        output = Path(self.state['stages']['script']['deliverables']['spanish_docx'][0])
        output.write_bytes(output.read_bytes() + b'changed content')
        with self.assertRaisesRegex(ValueError, 'CONTENT_CHANGED'):
            p.revalidate_tools(self.state, self.root, request)

    def test_update_is_bound_to_delivery_and_evidence(self):
        self.finish()
        (self.compat / 'scripts/remake_contract.py').write_text('new check', encoding='utf-8')
        request = self.update_request()
        data = p.read(request)
        data['deliveries']['prompts'] = 'obsolete-delivery'
        p.save(request, data)
        with self.assertRaisesRegex(ValueError, 'DELIVERY_BINDING'):
            p.revalidate_tools(self.state, self.root, request)

    def test_shared_dress_finds_both_episodes_and_boundary_without_music_redo(self):
        self.finish()
        path = self.repair_request('asset', ['dress'])
        plan = p.impact(self.state, self.root, path)
        ids = {row['id'] for row in plan['affected']}
        self.assertTrue({'dress', 's1', 's3', 'bind', 'video', 'cut', 'mix'} <= ids)
        self.assertNotIn('other-dress', ids)
        self.assertNotIn('story', ids)
        self.assertNotIn('music', ids)
        self.assertEqual([row['id'] for row in plan['boundary_review']], ['s2'])
        before = copy.deepcopy(self.state['stages'])
        p.scoped_repair(self.state, self.root, path)
        self.assertEqual(self.state['stages']['analysis'], before['analysis'])
        self.assertEqual(self.state['stages']['script'], before['script'])
        self.assertEqual(self.state['stages']['bgm'], before['bgm'])
        self.assertEqual(set(self.state['stages']['prompts']['pending_units']), {'s1', 's3'})

    def test_real_voice_does_not_rewrite_story_or_images(self):
        self.finish()
        plan = p.impact(self.state, self.root, self.repair_request('audio', ['voice']))
        self.assertEqual({row['stage'] for row in plan['affected']}, set(p.OPERATIONS))
        self.assertFalse(plan['rebuild_required'])

    def test_unknown_or_unadopted_map_cannot_hide_consumers(self):
        self.finish()
        path = self.repair_request('asset', ['not-listed'])
        self.assertEqual(p.impact(self.state, self.root, path)['status'], 'NEEDS_SCOPE_REVIEW')
        with self.assertRaisesRegex(ValueError, 'SCOPE_NOT_READY'):
            p.scoped_repair(self.state, self.root, path)
        data = p.read(path)
        data['targets'] = ['dress']
        data['maps'] = [self.ref(self.local('invented-map.json', p.read(self.map)))]
        p.save(path, data)
        with self.assertRaisesRegex(ValueError, 'ADOPTED_PROFESSIONAL'):
            p.impact(self.state, self.root, path)

    def test_subtitle_only_reuses_picture_and_sound_content(self):
        self.finish()
        path = self.repair_request('subtitle', ['cut'])
        plan = p.impact(self.state, self.root, path)
        self.assertEqual({row['id'] for row in plan['affected']}, {'cut', 'mix'})
        self.assertEqual(plan['baseline_only'], ['mix'])
        data = p.read(path)
        after = self.local('picture-changed.json', {'projection': 'different picture'})
        data['preserved_projections']['picture']['after'] = self.ref(after)
        p.save(path, data)
        with self.assertRaisesRegex(ValueError, 'PICTURE_OR_DIALOGUE_CHANGED'):
            p.impact(self.state, self.root, path)

    def test_model_update_does_not_regenerate_adopted_video(self):
        self.finish()
        plan = p.impact(self.state, self.root, self.repair_request('model', ['video']))
        self.assertEqual(plan['affected'], [])

    def receipt(self, step):
        base = {'protocol': 'specialist-handoff/1', 'project_id': self.state['project_id'],
                'coverage': self.state['scope'], 'step': step, 'producer': p.ROUTES[step],
                'readback': True, 'open_issues': [], 'through': 'sound',
                'target': {'platform_project_id': 'fixture-platform-project'},
                'authorization': self.ref(self.local('authorization.txt', 'Fixture user authorized complete chain.'))}
        inputs = dict(self.state['stages']['prompts']['files'])
        previous = {'generation': 'binding', 'roughcut': 'generation', 'sound': 'roughcut'}.get(step)
        if previous:
            inputs.update(self.state['operations'][previous]['files'])
        if step == 'sound':
            inputs.update(self.state['stages']['bgm']['files'])
        base['inputs'] = inputs
        if step == 'binding':
            image = self.local('person.png', PNG)
            audio = self.local('voice.wav', b'RIFF' + b'\x00' * 4 + b'WAVEfmt ' + b'fixture audio')
            base.update(plan=self.ref(self.plan), units=[{'id': 'EP01_A', 'series_id': 'fixture-series',
                'storyboard_id': 'fixture-board', 'source_targets': self.source_targets, 'references': [
                    {'code': 'Image1001', 'kind': 'image', 'native_id': 'native-image', 'native_node_verified': True, 'file': self.ref(image)},
                    {'code': 'Audio1001', 'kind': 'audio', 'entity_id': 'heroine', 'native_id': 'native-audio', 'native_node_verified': True, 'file': self.ref(audio)}]}])
        elif step == 'generation':
            video = self.local('adopted-video.mp4', b'\x00\x00\x00\x18ftypisom' + b'fixture video')
            frame = self.local('last-frame.png', PNG)
            map_path, mapping = p.adopted_prompt_map(self.state, self.root)
            shots = {shot['target']: shot for entry in mapping['entries'] for shot in entry.get('shots', [])}
            checks = {name: {'status': 'pass', 'observation': 'SIMULATED structure only'}
                      for name in ('camera', 'action', 'contact', 'continuity')}
            comparison = {'protocol':'remake-generated-comparison/1', 'project_id':self.state['project_id'],
                'reviewer':'SIMULATED', 'source_map':self.ref(map_path), 'video':self.ref(video),
                'items':[{'target':target, 'source_shot_id':shots[target].get('source_shot_id'),
                          'output_span':{'start':i, 'end':i+1}, 'checks':copy.deepcopy(checks),
                          'evidence':[self.ref(frame)]} for i,target in enumerate(self.source_targets)]}
            base.update(settings={'model': 'fixture-model', 'resolution': '480p', 'duration': 'smart', 'require_hd': True},
                        units=[{'id': 'EP01_A', 'storyboard_id': 'fixture-board', 'native_video_id': 'native-video',
                                'adopted': True, 'downloaded': True, 'hd': True, 'file': self.ref(video), 'last_frame': self.ref(frame),
                                'source_comparison':comparison}])
        else:
            draft = self.root / 'work/native-draft.json'
            if not draft.exists():
                p.save(draft, {'picture': 'fixture-picture', 'sound': 'original'})
            base.update(timeline={'guid': 'fixture-guid', 'picture_version': 'picture-v1', 'fps': 60,
                                  'duration_us': 30000000, 'timebase': 'locked_edit'},
                        saved=True, native_readback=True, draft_files=[self.ref(draft)],
                        picture_handoff=self.ref(self.local(step + '-picture.json', {'picture': 'fixture-picture'})),
                        time_mapping=self.ref(self.local(step + '-mapping.json', {'timebase': 'locked_edit'})))
            if step == 'sound':
                base['music_selection_basis'] = self.ref(self.local('selection.json', {'selected': 'fixture-track'}))
        return self.save_receipt(base)

    def save_receipt(self, base):
        step = base['step']
        evidence = self.local(step + '-readback.json', {'status': 'PASS', 'reviewer': 'specialist fixture',
            'observation': 'Offline handoff contract fixture, no media effect certification.',
            'project_id': self.state['project_id'], 'step': step, 'target': base.get('target'), 'inputs': base['inputs'],
            'native_changes': base.get('native_changes', {}), 'picture_projection_preserved': True})
        base['evidence'] = self.ref(evidence)
        path = self.root / 'work' / (step + '-handoff.json')
        contract = self.local(step + '-contract.json', {'task_id': self.state['project_id'] + ':' + step,
            'workflows': [{'inputs': sorted(base['inputs']), 'outputs': [str(path)]}]})
        gate_state = self.local(step + '-gate.json', {'fixture': True})
        base['gate'] = {'contract': str(contract), 'state': str(gate_state)}
        p.save(path, base)
        return path

    def test_all_internal_handoffs_complete_without_sixth_user_gate(self):
        self.finish()
        for step in p.OPERATIONS:
            p.handoff(self.state, self.root, self.receipt(step))
        self.assertEqual(len(p.STAGES), 5)
        self.assertEqual(p.status(self.state)['status'], 'COMPLETE')
        self.assertEqual(p.status(self.state)['pending_operations'], [])
        self.assertTrue(all(not row['media_effect_verified_by_controller'] for row in self.state['operations'].values()))

    def test_plain_audio_code_and_wrong_media_cannot_count_as_bound(self):
        self.finish()
        path = self.receipt('binding')
        data = p.read(path)
        data['units'][0]['references'][1]['native_id'] = ''
        p.save(path, data)
        with self.assertRaisesRegex(ValueError, 'NATIVE_REFERENCE_NODE'):
            p.handoff(self.state, self.root, path)
        data['units'][0]['references'][1]['native_id'] = 'native-audio'
        data['units'][0]['references'][1]['file'] = data['units'][0]['references'][0]['file']
        p.save(path, data)
        with self.assertRaisesRegex(ValueError, 'REFERENCE_FILE_IDENTITY_MISMATCH'):
            p.handoff(self.state, self.root, path)

    def test_missing_one_reference_or_wrong_native_target_is_refused(self):
        self.finish()
        path = self.receipt('binding')
        original = p.read(path)
        bad = copy.deepcopy(original)
        bad['units'][0]['references'].pop()
        p.save(path, bad)
        with self.assertRaisesRegex(ValueError, 'EVERY_IMAGE_AND_AUDIO'):
            p.handoff(self.state, self.root, path)
        bad = copy.deepcopy(original)
        bad['target']['platform_project_id'] = 'other-project'
        p.save(path, bad)
        with self.assertRaisesRegex(ValueError, 'SPECIALIST_REVIEW'):
            p.handoff(self.state, self.root, path)

    def test_submitted_job_is_not_downloaded_adopted_hd_video(self):
        self.finish()
        p.handoff(self.state, self.root, self.receipt('binding'))
        path = self.receipt('generation')
        original = p.read(path)
        for field in ('adopted', 'downloaded', 'hd'):
            bad = copy.deepcopy(original)
            bad['units'][0][field] = False
            p.save(path, bad)
            with self.assertRaises(ValueError):
                p.handoff(self.state, self.root, path)

    def test_planned_time_and_unsaved_candidate_are_not_final_edit(self):
        self.finish()
        for step in ('binding', 'generation'):
            p.handoff(self.state, self.root, self.receipt(step))
        path = self.receipt('roughcut')
        data = p.read(path)
        data['timeline']['timebase'] = 'planned'
        p.save(path, data)
        with self.assertRaisesRegex(ValueError, 'LOCKED_EDIT'):
            p.handoff(self.state, self.root, path)
        data['timeline']['timebase'] = 'locked_edit'
        data['saved'] = False
        p.save(path, data)
        with self.assertRaisesRegex(ValueError, 'CANDIDATE_IS_NOT_SAVED'):
            p.handoff(self.state, self.root, path)

    def test_sound_commit_advances_only_real_native_baseline(self):
        self.finish()
        for step in ('binding', 'generation', 'roughcut'):
            p.handoff(self.state, self.root, self.receipt(step))
        path = self.receipt('sound')
        data = p.read(path)
        draft = self.root / 'work/native-draft.json'
        before = p.sha(draft)
        p.save(draft, {'picture': 'fixture-picture', 'sound': 'new mix'})
        data['draft_files'] = [self.ref(draft)]
        data['native_changes'] = {str(draft): {'before': before, 'after': p.sha(draft)}}
        path = self.save_receipt(data)
        p.handoff(self.state, self.root, path)
        self.assertEqual(p.stale(self.state), [])
        self.assertEqual(self.state['operations']['roughcut']['files'][str(draft)], p.sha(draft))

    def test_sound_does_not_launder_other_changed_input(self):
        self.finish()
        for step in ('binding', 'generation', 'roughcut'):
            p.handoff(self.state, self.root, self.receipt(step))
        path = self.receipt('sound')
        data = p.read(path)
        draft = self.root / 'work/native-draft.json'
        before = p.sha(draft)
        p.save(draft, {'picture': 'fixture-picture', 'sound': 'new mix'})
        data['draft_files'] = [self.ref(draft)]
        data['native_changes'] = {str(draft): {'before': before, 'after': p.sha(draft)}}
        path = self.save_receipt(data)
        video = self.root / 'work/adopted-video.mp4'
        video.write_bytes(video.read_bytes() + b'changed elsewhere')
        with self.assertRaisesRegex(ValueError, 'ONLY_OWNED_NATIVE'):
            p.handoff(self.state, self.root, path)

    def test_missing_voice_can_be_filled_without_rewriting_accepted_prompts(self):
        self.finish(pending_audio=True)
        before = copy.deepcopy(self.state['stages'])
        path = self.receipt('binding')
        data = p.read(path)
        with self.assertRaisesRegex(ValueError, 'REFERENCE_FILE_IDENTITY'):
            p.handoff(self.state, self.root, path)
        adoption = self.local('voice-adoption.json', {'project_id': self.state['project_id'],
            'references': {'Audio1001': {'file': data['units'][0]['references'][1]['file']}}})
        data['media_adoption'] = self.ref(adoption)
        path = self.save_receipt(data)
        proof_path = Path(p.read(path)['evidence']['path'])
        proof = p.read(proof_path)
        proof['media_adoption_sha256'] = p.sha(adoption)
        p.save(proof_path, proof)
        data = p.read(path)
        data['evidence'] = self.ref(proof_path)
        p.save(path, data)
        p.handoff(self.state, self.root, path)
        self.assertEqual(self.state['stages'], before)

    def test_real_external_native_draft_is_allowed_but_keeps_identity(self):
        self.finish()
        for step in ('binding', 'generation'):
            p.handoff(self.state, self.root, self.receipt(step))
        external = self.base / 'external-editor/content.json'
        p.save(external, {'native': 'fixture'})
        for step in ('roughcut', 'sound'):
            path = self.receipt(step)
            data = p.read(path)
            data['draft_files'] = [self.ref(external)]
            p.handoff(self.state, self.root, self.save_receipt(data))
        self.assertEqual(self.state['operations']['sound']['native_files'], [str(external)])

    def test_updates_scans_actual_project_pins_without_writing_or_reading_videos(self):
        self.finish()
        p.save(self.root / 'work' / p.STATE_NAME, self.state)
        other_root = self.base / 'other'
        other = p.init(other_root, self.videos, self.novel, self.script)
        p.save(other_root / 'work' / p.STATE_NAME, other)
        before = p.snapshot([self.root / 'work' / p.STATE_NAME, other_root / 'work' / p.STATE_NAME])
        (self.compat / 'scripts/remake_contract.py').write_text('new checker', encoding='utf-8')
        with patch.object(p, 'LEGACY_PACKAGES', ()), patch.object(p, 'selected_videos', side_effect=AssertionError('unexpected video scan')):
            rows = p.updates()['projects']
        by_id = {row['project_id']: row for row in rows}
        self.assertEqual(by_id[self.state['project_id']]['affected_steps'], ['prompts'])
        self.assertEqual(by_id[other['project_id']]['status'], 'PINNED')
        self.assertEqual(p.changed(before), [])

    def test_updates_reports_broken_project_instead_of_silently_skipping(self):
        broken = self.base / 'broken/work' / p.STATE_NAME
        p.save(broken, {'branch_id': 'wrong'})
        with patch.object(p, 'LEGACY_PACKAGES', ()):
            report = p.updates()
        self.assertEqual(report['status'], 'BLOCKED')
        self.assertEqual(report['projects'][0]['status'], 'BLOCKED')

    def test_handoff_retry_does_not_repeat_adoption_or_gate(self):
        self.finish()
        path = self.receipt('binding')
        p.handoff(self.state, self.root, path)
        before = copy.deepcopy(self.state)
        calls = self.gate_mock.call_count
        p.handoff(self.state, self.root, path)
        self.assertEqual(self.state, before)
        self.assertEqual(self.gate_mock.call_count, calls)


if __name__ == '__main__':
    unittest.main()
