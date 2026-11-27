"""Only current sound-package code is loaded; every project/native file is memory-only."""
from copy import deepcopy
import io
import json
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

BASE = Path(__file__).resolve().parents[1]
SCOPED = runpy.run_path(str(BASE / 'tests/test_scoped_regressions.py'), run_name='handoff_memory_fixtures')
CONTRACT_SOURCE = (BASE / 'scripts/picture_contract.py').read_text(encoding='utf-8-sig')
API = runpy.run_path(str(BASE / 'scripts/picture_contract.py'), run_name='picture_contract_tests')


class PictureHandoffTests(SCOPED['ScopedCase']):
    def setUp(self):
        super().setUp()
        self.fs.put(BASE / 'scripts/picture_contract.py', CONTRACT_SOURCE)
        self.root = self.home / 'native'
        self.native = self.root / 'Timelines/t/content.json'
        self.fs.put(self.native, 'native baseline; memory only')
        self.paths = {key: self.home / (key + '.json') for key in
                      ('mapping', 'saved_picture', 'inventory', 'roughcut_plan', 'handoff', 'scene', 'context', 'plan', 'policy')}
        self.inv = {'schema_version': 1, 'sources': {'A': {'duration_us': 8000000}}}
        self.rplan = {'schema_version': 1, 'target_timeline_name': 'Episode 1', 'pending_questions': [], 'segments': [
            {'id': 's1', 'source_id': 'A', 'source_in_us': 0, 'source_out_us': 2000000, 'speed': 1},
            {'id': 's2', 'source_id': 'A', 'source_in_us': 4000000, 'source_out_us': 8000000, 'speed': 1}]}
        self.mapping = {'schema_version': 1, 'status': 'STRUCTURE_PASS', 'for_write': True,
                        'target_timeline_name': 'Episode 1', 'duration_us': 6000000, 'pending_questions': [],
                        'segments': [dict(self.rplan['segments'][0], target_start_us=0, target_end_us=2000000),
                                     dict(self.rplan['segments'][1], target_start_us=2000000, target_end_us=6000000)]}
        identity = {'project_id': 'p', 'episode': 1, 'timeline_id': 't', 'timeline_name': 'Episode 1',
                    'picture_version': 'cut-v1', 'duration_us': 6000000, 'fps': '25/1', 'draft_root': str(self.root)}
        self.saved = dict(identity, kind='saved_picture_snapshot', status='SAVED_READBACK',
                          review_method='synthetic projection; not actual native decoding',
                          native_files=[self.fs.reference(self.native)], segments=deepcopy(self.mapping['segments']))
        self.handoff = dict(identity, schema_version=1, kind='roughcut_sound_handoff', timebase='locked_edit')
        self.plan = {'project': {'id': 'p', 'draft_root': str(self.root)}, 'requirements_path': str(self.paths['policy']),
                     'episodes': [{'episode': 1, 'timeline_id': 't', 'timeline_files': ['Timelines/t/content.json'],
                                   'sounds': [{'start_s': 3.0, 'end_s': 3.5}]}]}
        start = ['episodes', 0, 'sounds', 0, 'start_s']
        end = ['episodes', 0, 'sounds', 0, 'end_s']
        self.row = {'episode': 1, 'timeline_id': 't', 'method': 'memory scene review',
                    'picture_version': 'cut-v1', 'timebase': 'locked_edit', 'plan_timing_paths': [start, end],
                    'sound_points': [
                        {'id': 'in', 'basis': 'source', 'source_id': 'A', 'segment_id': 's2', 'source_us': 5000000,
                         'target_us': 3000000, 'edge': 'start', 'plan_path': start},
                        {'id': 'out', 'basis': 'source', 'source_id': 'A', 'segment_id': 's2', 'source_us': 5500000,
                         'target_us': 3500000, 'edge': 'end', 'plan_path': end}]}
        self.user = self.home / 'user.txt'
        self.fs.put(self.user, 'Synthetic isolated authorization only')
        self.context = {'kind': 'sound_workflow_context', 'project_id': 'p', 'scope_episodes': [1],
                        'authorized_actions': ['prepare', 'commit'], 'user_request': self.fs.reference(self.user)}
        self.env = {'sources': [], 'engine': SimpleNamespace(prepare=Mock(return_value={'binding': 'b'})),
                    'manifest': {'version': '1.3.0'}, 'storage': SimpleNamespace(save=self.fs.put)}
        self.publish()

    def publish(self):
        self.fs.put(self.paths['inventory'], self.inv)
        self.fs.put(self.paths['roughcut_plan'], self.rplan)
        self.mapping['inventory_sha256'] = self.fs.sha(self.paths['inventory'])
        self.mapping['plan_sha256'] = self.fs.sha(self.paths['roughcut_plan'])
        self.fs.put(self.paths['mapping'], self.mapping)
        self.fs.put(self.paths['saved_picture'], self.saved)
        for key in ('mapping', 'saved_picture', 'inventory', 'roughcut_plan'):
            self.handoff[key] = self.fs.reference(self.paths[key])
        self.fs.put(self.paths['handoff'], self.handoff)
        self.row['picture_handoff'] = self.fs.reference(self.paths['handoff'])
        self.row['sources'] = [self.fs.reference(self.paths['mapping'])]
        self.row['sound_plan_object_sha256'] = API['object_sha'](self.plan)
        # Candidate-before-sound prerequisite; synthetic evidence stays in memory.
        package_path = self.home/'bgm-package.json'
        selection_path = self.home/'bgm-selection.json'
        handoff_path = self.home/'bgm-handoff.json'
        track = {'title': 'Memory track', 'artist': 'Memory artist', 'source_library': 'Artlist',
                 'duration_s': 180, 'visible_tags': ['calm'], 'license_status': 'CHECK_PER_PROJECT',
                 'actual_listening_status': 'NOT_LISTENED'}
        source_path = self.home/'bgm-source.txt'
        self.fs.put(source_path, 'Synthetic research source; memory only')
        tracks=[dict(track, track_id='memory:'+name, title='Memory '+name)
                for name in ['one','two']+[str(i) for i in range(2,10)]]
        for i,item in enumerate(tracks):
            item['source_library']='Artlist'
            item['url']='https://artlist.io/royalty-free-music/song/memory/'+str(1000+i)
        self.fs.put(package_path, {'schema_version': 1, 'project': 'memory project',
            'sources': [self.fs.reference(source_path)],
            'tracks': tracks,
            'pools': [{'pool_id': 'calm', 'name': 'Memory calm', 'target': 10, 'shortfall': 0,
                       'basis': 'memory fixture only',
                       'members': [{'track_id': t['track_id']} for t in tracks]}],
            'emotion_cues': [{'episode_id': 'EP01', 'segment_id': 'EP01_A', 'event': 'memory event',
                'perspective': 'memory perspective', 'music_judgment': 'memory function',
                'default_pool_id': 'calm', 'region_ids': ['EP01_R01'],
                'evidence_path': 'D:/memory/evidence.txt', 'evidence_method': 'memory fixture only',
                'timebase': 'planned'}],
            'music_regions': [{'region_id': 'EP01_R01', 'episode_id': 'EP01', 'kind': 'music',
                'timebase': 'planned', 'pool_id': 'calm', 'primary_track_id': 'memory:one',
                'backup_track_id': 'memory:two', 'start_s': 0.0, 'end_s': 5.0,
                'covered_segment_ids': ['EP01_A'], 'audition_status': 'NOT_LISTENED'}],
            'limitations': ['memory fixture: no audition, no real picture review']})
        self.fs.put(selection_path, {'kind': 'bgm_selection', 'project_id': 'p',
            'mode': 'assistant_authorized', 'evidence': self.fs.reference(self.user),
            'episodes': [{'episode': 1, 'track_ids': ['memory:one']}]})
        self.fs.put(handoff_path, {'kind': 'sound_bgm_handoff', 'stage': 'sound_finecut',
            'project_id': 'p', 'scope_episodes': [1], 'candidate_project_name': 'memory project',
            'sound_plan_object_sha256': API['object_sha'](self.plan),
            'candidate_package': self.fs.reference(package_path), 'selection': self.fs.reference(selection_path),
            'episode_bindings': [{'episode': 1, 'candidate_episode_id': 'EP01'}]})
        self.context['bgm_handoff'] = self.fs.reference(handoff_path)
        self.flush_scene()
        self.fs.put(self.paths['plan'], self.plan)
        self.fs.put(self.paths['policy'], {'rule_sources': []})

    def flush_scene(self):
        self.fs.put(self.paths['scene'], {'kind': 'scene_sound_review', 'project_id': 'p', 'episodes': [self.row]})
        self.context['scene_review'] = self.fs.reference(self.paths['scene'])
        self.fs.put(self.paths['context'], self.context)

    def check(self, **kwargs):
        return self.w.context_inputs(self.paths['context'], self.plan, self.env, 'prepare', **kwargs)

    def reject(self, code):
        before = dict(self.fs.files)
        with self.assertRaisesRegex(self.w.WorkflowError, code):
            self.check()
        self.assertEqual(self.fs.files, before)
        self.env['engine'].prepare.assert_not_called()

    def test_correct_source_five_seconds_maps_to_edited_three(self):
        _, inputs = self.check()
        for key in ('handoff', 'mapping', 'saved_picture', 'inventory', 'roughcut_plan'):
            self.assertEqual(inputs[str(self.paths[key])], self.fs.sha(self.paths[key]))
        self.assertNotIn(str(self.native), inputs)

    def test_missing_handoff_cannot_use_arbitrary_scene_source(self):
        self.row.pop('picture_handoff'); self.flush_scene()
        self.reject('PICTURE_FILE_REFERENCE_REQUIRED')

    def test_invalid_handoff_sha_is_rejected(self):
        for value in (None, '', 42, 'a'*63, 'z'*64):
            with self.subTest(value=value):
                self.row['picture_handoff']['sha256'] = value; self.flush_scene()
                self.reject('EXPECTED_SHA256_INVALID')

    def test_wrong_handoff_hash_is_rejected(self):
        self.row['picture_handoff']['sha256'] = '0'*64; self.flush_scene()
        self.reject('REFERENCED_INPUT_CHANGED')

    def test_timeline_name_mismatch_rejected(self):
        self.mapping['target_timeline_name'] = 'another episode'; self.publish()
        self.reject('PICTURE_TIMELINE_NAME_MISMATCH')

    def test_wrong_project_episode_or_timeline_guid_rejected(self):
        for field, value in [('project_id', 'q'), ('episode', 2), ('timeline_id', 'other')]:
            with self.subTest(field=field):
                old_h, old_s = self.handoff[field], self.saved[field]
                self.handoff[field] = self.saved[field] = value; self.publish()
                self.reject('PICTURE_PLAN_TARGET_MISMATCH')
                self.handoff[field], self.saved[field] = old_h, old_s

    def test_saved_and_handoff_version_must_match(self):
        self.saved['picture_version'] = 'cut-v2'; self.publish()
        self.reject('PICTURE_IDENTITY_MISMATCH:picture_version')

    def test_sound_review_version_must_match(self):
        self.row['picture_version'] = 'cut-old'; self.flush_scene()
        self.reject('SOUND_PICTURE_VERSION_MISMATCH')

    def test_native_baseline_external_edit_is_rejected(self):
        self.fs.put(self.native, 'external edit')
        self.reject('PICTURE_SAVED_VERSION_CHANGED')

    def test_committed_postwrite_readback_does_not_compare_old_native_hash(self):
        self.fs.put(self.native, 'sound legitimately added after COMMITTED')
        self.check(check_native_baseline=False)

    def test_duration_and_frame_rate_mismatch_rejected(self):
        for key, value, code in [('duration_us', 7000000, 'PICTURE_DURATION_MISMATCH'),
                                 ('fps', '30', 'PICTURE_FPS_MISMATCH')]:
            with self.subTest(key=key):
                old = self.handoff[key]; self.handoff[key] = value; self.publish(); self.reject(code)
                self.handoff[key] = old

    def test_invalid_frame_rate_rejected(self):
        for value in (None, True, 25, '0', '-25', 'NaN', '1/0'):
            with self.subTest(value=value):
                self.handoff['fps'] = self.saved['fps'] = value; self.publish()
                self.reject('PICTURE_FPS_INVALID')

    def test_native_mirror_set_must_match_plan(self):
        self.plan['episodes'][0]['timeline_files'].append('missing.json'); self.publish()
        self.reject('PICTURE_NATIVE_MIRROR_SET_MISMATCH')

    def test_saved_readback_required_not_only_edl_candidate(self):
        self.saved['status'] = 'CANDIDATE'; self.publish()
        self.reject('PICTURE_SAVED_READBACK_REQUIRED')

    def test_actual_saved_segments_must_match_edl(self):
        self.saved['segments'][1]['source_in_us'] += 1000000
        self.saved['segments'][1]['source_out_us'] += 1000000; self.publish()
        self.reject('PICTURE_SAVED_MAPPING_MISMATCH')

    def test_roughcut_plan_version_must_match_mapping_reference(self):
        self.publish()
        self.mapping['plan_sha256'] = '0'*64
        self.fs.put(self.paths['mapping'], self.mapping)
        self.handoff['mapping'] = self.fs.reference(self.paths['mapping'])
        self.fs.put(self.paths['handoff'], self.handoff)
        self.row['picture_handoff'] = self.fs.reference(self.paths['handoff'])
        self.row['sources'] = [self.fs.reference(self.paths['mapping'])]; self.flush_scene()
        self.reject('PICTURE_MAPPING_INPUT_VERSION_MISMATCH')

    def test_rough_plan_changed_without_equivalent_mapping_rejected(self):
        self.rplan['segments'][1]['source_in_us'] += 1000000; self.publish()
        self.reject('PICTURE_PLAN_MAPPING_MISMATCH')

    def test_retime_is_not_silently_mapped_at_one_x(self):
        self.mapping['segments'][1]['speed'] = 2; self.publish()
        self.reject('PICTURE_RETIME_UNSUPPORTED')

    def test_mapping_gap_overlap_and_bad_integer_rejected(self):
        for value in (2000001, 1999999, True, 2.0):
            with self.subTest(value=value):
                self.mapping['segments'][1]['target_start_us'] = value; self.publish()
                self.reject('PICTURE_SEGMENT_MAPPING_INVALID')

    def test_removed_source_point_rejected(self):
        self.row['sound_points'][0]['source_us'] = 3000000; self.flush_scene()
        self.reject('SOUND_SOURCE_POINT_REMOVED_OR_OUTSIDE')

    def test_wrong_target_translation_rejected(self):
        self.plan['episodes'][0]['sounds'][0]['start_s'] = 5.0
        self.row['sound_points'][0]['target_us'] = 5000000; self.publish()
        self.reject('SOUND_SOURCE_TARGET_MAPPING_MISMATCH')

    def test_seconds_microseconds_conversion_and_illegal_values(self):
        for value in (3000000, '3', True, None, -1, float('nan'), float('inf'), 3.0000001):
            with self.subTest(value=value):
                self.plan['episodes'][0]['sounds'][0]['start_s'] = value
                # NaN/Infinity must be rejected before canonical plan hashing too.
                if type(value) is float and value != value or value == float('inf'):
                    with self.assertRaises(ValueError): API['object_sha'](self.plan)
                    continue
                self.publish(); self.reject('SOUND_TARGET_SECONDS_MISMATCH|SOUND_SECONDS_INVALID')

    def test_plan_object_version_is_bound(self):
        self.plan['episodes'][0]['sounds'][0]['end_s'] = 4
        self.reject('SOUND_PLAN_VERSION_MISMATCH')

    def test_planned_timebase_cannot_be_used_as_locked_edit(self):
        self.row['timebase'] = 'planned'; self.flush_scene(); self.reject('SOUND_TIMEBASE_NOT_LOCKED')

    def test_point_cannot_reference_another_episode(self):
        self.plan['episodes'].append(deepcopy(self.plan['episodes'][0]))
        self.row['sound_points'][0]['plan_path'][1] = 1
        # Test direct point contract since duplicate episode also fails scope.
        self.row['sound_plan_object_sha256'] = API['object_sha'](self.plan)
        with self.assertRaisesRegex(ValueError, 'SOUND_POINT_SCOPE_OR_DUPLICATE'):
            API['validate_points'](self.plan, 0, self.row, self.handoff, self.mapping['segments'])

    def test_declared_timing_coverage_cannot_omit_point(self):
        self.row['plan_timing_paths'] = self.row['plan_timing_paths'][:1]; self.flush_scene()
        self.reject('SOUND_TIMING_COVERAGE_MISMATCH')

    def test_locked_edit_point_needs_reason(self):
        self.row['sound_points'][0]['basis'] = 'locked_edit'; self.flush_scene()
        self.reject('SOUND_POINT_BASIS_INVALID')
        self.row['sound_points'][0]['reason'] = 'actual reviewed edited-frame entry'; self.flush_scene()
        self.check()

    def test_handoff_change_during_snapshot_read_rejected(self):
        path = self.paths['handoff']
        def mutate(p):
            if p == path:
                self.fs.after_read = None
                self.fs.put(path, dict(self.handoff, picture_version='changed during read'))
        self.fs.after_read = mutate
        # External mutation is intentionally preserved; it is not a tool write.
        with self.assertRaisesRegex(self.w.WorkflowError, 'REFERENCED_INPUT_CHANGED'):
            self.check()

    def test_prepare_bad_handoff_never_calls_compiler(self):
        self.w.environment = Mock(return_value=self.env)
        self.row.pop('picture_handoff'); self.flush_scene()
        with self.assertRaises(self.w.WorkflowError):
            self.w.prepare(self.paths['plan'], self.home/'runtime.json', self.home/'run', self.paths['context'])
        self.env['engine'].prepare.assert_not_called()

    def test_prepare_native_change_during_compiler_blocks_state_freeze(self):
        self.w.environment = Mock(return_value=self.env)
        self.env['engine'].prepare.side_effect = lambda *args: (self.fs.put(self.native, 'external changed'), {'binding': 'b'})[1]
        with self.assertRaisesRegex(self.w.WorkflowError, 'PICTURE_SAVED_VERSION_CHANGED'):
            self.w.prepare(self.paths['plan'], self.home/'runtime.json', self.home/'run', self.paths['context'])
        self.assertNotIn(str(self.home/'run/workflow_state.json'), self.fs.files)

    def test_retry_prepare_after_committed_skips_only_the_prewrite_baseline(self):
        self.w.environment = Mock(return_value=self.env)
        self.fs.put(BASE/'manifest.json', {'kind': 'memory manifest'})
        runtime = self.home/'runtime.json'; self.fs.put(runtime, {'memory': True})
        self.fs.put(self.native, 'our own committed sound rewrite')
        committed = self.home/'committed-run'
        self.fs.put(committed/'transaction/transaction.json', {'status': 'COMMITTED'})
        result = self.w.prepare(self.paths['plan'], runtime, committed, self.paths['context'])
        self.assertEqual(result['binding'], 'b')
        staged = self.home/'staged-run'
        self.fs.put(staged/'transaction/transaction.json', {'status': 'STAGED'})
        with self.assertRaisesRegex(self.w.WorkflowError, 'PICTURE_SAVED_VERSION_CHANGED'):
            self.w.prepare(self.paths['plan'], runtime, staged, self.paths['context'])

    def test_prepare_success_freezes_handoff_inputs(self):
        self.w.environment = Mock(return_value=self.env)
        self.fs.put(BASE/'manifest.json', {'kind': 'memory manifest'})
        runtime = self.home/'runtime.json'; self.fs.put(runtime, {'memory': True})
        result = self.w.prepare(self.paths['plan'], runtime, self.home/'run', self.paths['context'])
        state = self.fs.load(self.home/'run/workflow_state.json')
        self.assertEqual(result['binding'], 'b')
        self.assertEqual(state['inputs'][str(self.paths['handoff'])], self.fs.sha(self.paths['handoff']))

    def frozen_fixture(self, status):
        self.w.environment = Mock(return_value=self.env)
        self.fs.put(BASE/'manifest.json', {'kind': 'memory manifest'})
        runtime = self.home/'runtime.json'; self.fs.put(runtime, {'memory': True})
        _, inputs = self.check()
        run = self.home/'frozen-run'
        state = {'kind': 'fixed_sound_workflow_run', 'schema_version': 1, 'binding': 'b',
                 'skill_sha256': self.w.freeze_id(self.env), 'plan': self.fs.reference(self.paths['plan']),
                 'runtime': self.fs.reference(runtime), 'context': self.fs.reference(self.paths['context']), 'inputs': inputs}
        self.fs.put(run/'workflow_state.json', state)
        prepared = {'binding': 'b'}
        tx = {'status': status}
        self.env['engine'].verify_prepared = Mock(return_value=(prepared, tx))
        return run

    def test_actual_frozen_committed_route_allows_sound_native_byte_change(self):
        run = self.frozen_fixture('COMMITTED')
        self.fs.put(self.native, 'legitimate committed sound update')
        self.w.frozen(run, 'commit')

    def test_actual_frozen_staged_route_rejects_external_native_change(self):
        run = self.frozen_fixture('STAGED')
        self.fs.put(self.native, 'external edit before commit')
        with self.assertRaisesRegex(self.w.WorkflowError, 'PICTURE_SAVED_VERSION_CHANGED'):
            self.w.frozen(run, 'commit')

    def test_end_boundary_maps_to_final_duration(self):
        self.plan['episodes'][0]['sounds'][0]['end_s'] = 6
        self.row['sound_points'][1].update(source_us=8000000, target_us=6000000)
        self.publish(); self.check()

    def test_repeated_source_occurrence_requires_correct_segment(self):
        third = dict(self.rplan['segments'][1], id='s3')
        self.rplan['segments'].append(third)
        self.mapping['segments'].append(dict(third, target_start_us=6000000, target_end_us=10000000))
        self.saved['segments'] = deepcopy(self.mapping['segments'])
        for doc in (self.mapping, self.saved, self.handoff): doc['duration_us'] = 10000000
        self.plan['episodes'][0]['sounds'][0].update(start_s=7, end_s=7.5)
        for point in self.row['sound_points']:
            point.update(segment_id='s3', target_us=point['target_us']+4000000)
        self.publish(); self.check()
        self.row['sound_points'][0]['segment_id'] = 's2'; self.flush_scene()
        self.reject('SOUND_SOURCE_TARGET_MAPPING_MISMATCH')

    def test_native_baseline_root_must_match_plan_root(self):
        other = self.home/'other-root'; self.fs.put(other/'sentinel', 'memory')
        self.handoff['draft_root'] = self.saved['draft_root'] = str(other)
        self.publish(); self.reject('PICTURE_DRAFT_ROOT_MISMATCH')

    def test_duration_field_maps_between_two_verified_points(self):
        self.plan['episodes'][0]['sounds'][0]['end_s'] = 0.5
        self.row['sound_points'][1].update(value_kind='duration', from_point_id='in')
        self.publish(); self.check()
        self.plan['episodes'][0]['sounds'][0]['end_s'] = 3.5
        self.publish(); self.reject('SOUND_TARGET_SECONDS_MISMATCH')

    def test_duration_cannot_reference_missing_start(self):
        self.row['sound_points'][1].update(value_kind='duration', from_point_id='missing')
        self.flush_scene(); self.reject('SOUND_DURATION_START_POINT_INVALID')

    def test_context_change_after_snapshot_read_rejected(self):
        path = self.paths['context']
        def mutate(p):
            if p == path:
                self.fs.after_read = None
                self.fs.put(path, dict(self.context, unrelated_change='new context bytes'))
        self.fs.after_read = mutate
        with self.assertRaisesRegex(self.w.WorkflowError, 'REFERENCED_INPUT_CHANGED'):
            self.check()

    def test_scene_change_after_snapshot_read_rejected(self):
        path = self.paths['scene']
        def mutate(p):
            if p == path:
                self.fs.after_read = None
                self.fs.put(path, {'kind': 'external change'})
        self.fs.after_read = mutate
        with self.assertRaisesRegex(self.w.WorkflowError, 'REFERENCED_INPUT_CHANGED'):
            self.check()

    def publish_native_rounding(self):
        for value in (self.mapping,self.saved,self.rplan,self.handoff):
            value['mapping_mode']=API['ROUNDING_MODE']
        self.handoff['schema_version']=2
        self.inv['sources']['A']['native_material_id']='material-A'
        rows=self.mapping['segments']
        rows[0]['target_end_us']-=1
        rows[1]['target_start_us']-=1;rows[1]['target_end_us']-=1
        for i,row in enumerate(rows):
            row.update(native_segment_id='native-'+str(i),native_rounding_delta_us=-1 if i==0 else 0)
        self.saved['segments']=deepcopy(rows);self.rplan['segments']=deepcopy(rows)
        for value in (self.mapping,self.saved,self.handoff):value['duration_us']=5999999
        self.saved['native_readback_source']=deepcopy(self.saved['native_files'][0])
        native=dict(id='t',fps=25,duration=5999999,materials={'speeds':[]},tracks=[dict(type='video',segments=[
            dict(id=row['native_segment_id'],material_id='material-A',
                 source_timerange=dict(start=row['source_in_us'],duration=row['source_out_us']-row['source_in_us']),
                 target_timerange=dict(start=row['target_start_us'],duration=row['target_end_us']-row['target_start_us']))
            for row in rows])])
        path=self.home/'native-readback.json';self.fs.put(path,native)
        self.handoff['native_readback']=self.fs.reference(path)
        self.plan['episodes'][0]['sounds'][0].update(start_s=2.999999,end_s=3.499999)
        for point in self.row['sound_points']:point['target_us']-=1
        self.publish()
        return path

    def test_v2_readback_is_frozen_with_other_picture_inputs(self):
        path=self.publish_native_rounding()
        _, result=self.check()
        self.assertEqual(result[str(path)],self.fs.sha(path))

    def test_v2_changed_readback_blocks_before_mock_compiler(self):
        path=self.publish_native_rounding()
        self.fs.put(path,{'kind':'tampered native projection'})
        self.reject('REFERENCED_INPUT_CHANGED')


class HandoffFaultTests(unittest.TestCase):
    def test_removing_context_handoff_call_is_detected_and_restored(self):
        source_globals = SCOPED['ScopedCase'].setUp.__globals__
        original = source_globals['SOURCE']
        anchor = ('inputs.update(picture_inputs(rows[0], ep, episode_index, plan,\n'
                  '                                     check_native_baseline=check_native_baseline))')
        self.assertEqual(original.count(anchor), 1)
        mutated = original.replace(anchor, 'inputs.update({})')
        compile(mutated, '<in-memory handoff bypass>', 'exec')
        targets = ['test_missing_handoff_cannot_use_arbitrary_scene_source', 'test_timeline_name_mismatch_rejected',
                   'test_sound_review_version_must_match', 'test_native_baseline_external_edit_is_rejected',
                   'test_wrong_target_translation_rejected']
        methods = ('resolve', 'read_bytes', 'read_text', 'open', 'exists', 'is_file', 'mkdir', 'rglob')
        before_paths = {name: getattr(Path, name) for name in methods}
        def run_selected():
            return unittest.TextTestRunner(stream=io.StringIO()).run(
                unittest.TestSuite(PictureHandoffTests(name) for name in targets))
        before = run_selected(); self.assertTrue(before.wasSuccessful())
        with patch.dict(source_globals, {'SOURCE': mutated}):
            broken = run_selected()
        self.assertEqual(len(broken.failures), len(targets))
        self.assertEqual(broken.errors, [])
        self.assertTrue(all('WorkflowError not raised' in detail for _, detail in broken.failures))
        self.assertIs(source_globals['SOURCE'], original)
        after = run_selected(); self.assertTrue(after.wasSuccessful())
        for name, value in before_paths.items(): self.assertIs(getattr(Path, name), value)
        self.fault_observation = {'fault': 'context_handoff_call_removed_in_memory', 'detected': True,
                                  'targets': targets, 'before_passed': before.testsRun,
                                  'injected_failures': len(broken.failures), 'injected_errors': 0,
                                  'after_restore_passed': after.testsRun,
                                  'source_override_restored': True, 'path_patches_restored': True,
                                  'on_disk_source_modified': False}


if __name__ == '__main__':
    unittest.main(verbosity=2)
