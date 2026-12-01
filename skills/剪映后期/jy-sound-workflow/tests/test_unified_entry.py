"""Current package only. Project, authorization, candidates and compiler are memory fixtures."""
from copy import deepcopy
import contextlib
import io
import json
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

BASE = Path(__file__).resolve().parents[1]
SCOPED = runpy.run_path(str(BASE/'tests/test_scoped_regressions.py'), run_name='unified_memory')
CONTRACT_SOURCE = (BASE/'scripts/picture_contract.py').read_text(encoding='utf-8-sig')
API = runpy.run_path(str(BASE/'scripts/picture_contract.py'), run_name='unified_contract')


class UnifiedEntryTests(SCOPED['ScopedCase']):
    def setUp(self):
        super().setUp()
        self.fs.put(BASE/'scripts/picture_contract.py', CONTRACT_SOURCE)
        self.paths = {k:self.home/(k+'.json') for k in ['handoff','package','selection','context','scene','plan','policy','runtime']}
        self.evidence=self.home/'user.txt';self.fs.put(self.evidence,'Synthetic user: BGM and effects, assistant may choose; not actual authorization')
        self.source_file=self.home/'script.txt';self.fs.put(self.source_file,'Synthetic research source; memory only')
        self.plan={'project':{'id':'p','draft_root':str(self.home/'native')},
                   'requirements_path':str(self.paths['policy']),
                   'episodes':[{'episode':1,'timeline_id':'t'}]}
        self.package=self.base_package()
        self.selection={'kind':'bgm_selection','project_id':'p','mode':'assistant_authorized',
            'evidence':self.fs.reference(self.evidence),'episodes':[{'episode':1,'track_ids':['lib:one']}]}
        self.handoff={'kind':'sound_bgm_handoff','stage':'sound_finecut','project_id':'p','scope_episodes':[1],
            'candidate_project_name':'Memory drama','sound_plan_object_sha256':API['object_sha'](self.plan),
            'episode_bindings':[{'episode':1,'candidate_episode_id':'EP01'}]}
        self.context={'kind':'sound_workflow_context','project_id':'p','scope_episodes':[1],
            'authorized_actions':['prepare','commit'],'user_request':self.fs.reference(self.evidence)}
        self.fs.put(self.paths['scene'],{'kind':'scene_sound_review','project_id':'p','episodes':[
            {'episode':1,'timeline_id':'t','method':'memory only','sources':[self.fs.reference(self.evidence)]}]})
        self.context['scene_review']=self.fs.reference(self.paths['scene'])
        self.fs.put(self.paths['policy'],{'rule_sources':[]});self.fs.put(self.paths['runtime'],{'memory':True})
        self.fs.put(BASE/'manifest.json',{'kind':'memory only'})
        self.fs.put(self.home/'native/placeholder','memory-only path, not a draft')
        self.env={'sources':[],'manifest':{'version':'1.5.0'},'storage':SimpleNamespace(save=self.fs.put),
                  'engine':SimpleNamespace(prepare=Mock(return_value={'binding':'b'}))}
        self.w.picture_inputs=Mock(return_value={}) # Existing 41 tests separately exercise actual picture contract.
        self.w.environment=Mock(return_value=self.env)
        self.publish()

    def base_package(self):
        """A complete memory candidate package; placeholders alone must be rejected."""
        track=lambda tid,title: {'track_id':tid,'title':title,'artist':'Memory Artist',
            'source_library':'Artlist','duration_s':180,'visible_tags':['calm'],
            'license_status':'CHECK_PER_PROJECT','actual_listening_status':'NOT_LISTENED'}
        cue=lambda segment,region: {'episode_id':'EP01','segment_id':segment,'event':'memory event '+segment,
            'perspective':'memory perspective','music_judgment':'memory music function',
            'default_pool_id':'calm','region_ids':[region],'evidence_path':'D:/memory/evidence.txt',
            'evidence_method':'memory fixture only','timebase':'planned'}
        region=lambda rid,segment,start,end: {'region_id':rid,'episode_id':'EP01','kind':'music',
            'timebase':'planned','pool_id':'calm','primary_track_id':'lib:one','backup_track_id':'lib:two',
            'start_s':start,'end_s':end,'planned_start_s':start,'planned_end_s':end,
            'covered_segment_ids':[segment],'audition_status':'NOT_LISTENED'}
        tracks=[track('lib:one','Memory One'),track('lib:two','Memory Two')]+[track('lib:'+str(i),'Memory '+str(i)) for i in range(2,10)]
        for i,item in enumerate(tracks):
            item['source_library']='Artlist'
            item['url']='https://artlist.io/royalty-free-music/song/memory/'+str(1000+i)
        return {'schema_version':1,'project':'Memory drama','version':'memory-only','timebase':'planned',
            'sources':[dict(self.fs.reference(self.source_file),kind='script')],
            'tracks':tracks,
            'pools':[{'pool_id':'calm','name':'Memory Calm','target':10,'shortfall':0,
                      'basis':'memory fixture only','members':[{'track_id':t['track_id']} for t in tracks]}],
            'emotion_cues':[cue('EP01_A','EP01_R01'),cue('EP01_B','EP01_R02')],
            'music_regions':[region('EP01_R01','EP01_A',0.0,10.0),region('EP01_R02','EP01_B',10.0,20.0)],
            'limitations':['memory fixture: no actual audition, no real picture review']}

    def publish(self):
        self.fs.put(self.paths['package'],self.package);self.fs.put(self.paths['selection'],self.selection)
        self.handoff['candidate_package']=self.fs.reference(self.paths['package'])
        self.handoff['selection']=self.fs.reference(self.paths['selection'])
        self.fs.put(self.paths['handoff'],self.handoff)
        self.context['bgm_handoff']=self.fs.reference(self.paths['handoff'])
        self.fs.put(self.paths['context'],self.context);self.fs.put(self.paths['plan'],self.plan)

    def check(self):return self.w.context_inputs(self.paths['context'],self.plan,self.env,'prepare')
    def reject(self,code):
        before=dict(self.fs.files)
        with self.assertRaisesRegex(self.w.WorkflowError,code):self.check()
        self.assertEqual(before,self.fs.files);self.env['engine'].prepare.assert_not_called()
    def preflight(self,*extra):
        out=io.StringIO()
        with contextlib.redirect_stdout(out):
            code=self.w.main(['preflight','--handoff',str(self.paths['handoff']),*map(str,extra)])
        return code,json.loads(out.getvalue())

    def test_no_choice_returns_question_without_io_or_environment(self):
        before=dict(self.fs.files);result=self.w.route()
        self.assertEqual(result['status'],'ASK_USER_STAGE');self.assertEqual(before,self.fs.files)
        self.w.environment.assert_not_called()

    def test_explicit_choices_need_no_repeated_question(self):
        for stage in ['roughcut', 'subtitles', 'full_finecut', 'bgm_candidates',
                      'sound_finecut', 'sfx_only', 'audio_gain_only']:
            r=self.w.route(stage);self.assertEqual(r['stage'],stage);self.assertIsNone(r['question']);self.assertFalse(r['writes_draft'])

    def test_unrecognized_stage_rejected(self):
        with self.assertRaisesRegex(self.w.WorkflowError,'USER_STAGE_INVALID'):self.w.route('do_everything')

    def test_route_cli_never_loads_environment(self):
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(self.w.main(['route']),0)
        self.w.environment.assert_not_called()

    def test_valid_package_selection_and_four_inputs_frozen(self):
        _,inputs=self.check()
        for p in [self.paths['handoff'],self.paths['package'],self.paths['selection'],self.evidence]:self.assertEqual(inputs[str(p)],self.fs.sha(p))

    def local_sfx_record(self):
        record=self.home/'local-sfx-review.json'
        self.fs.put(record,{'kind':'local_sfx_review','method':'synthetic memory fixture; not listened',
                            'files':[{'source_id':'memory-only','eligible_roles':['CUT','CLOSE'],
                                      'audition_status':'NOT_AUDITIONED'}]})
        scene=self.fs.load(self.paths['scene'])
        scene['episodes'][0]['sources'].append(self.fs.reference(record))
        self.fs.put(self.paths['scene'],scene)
        self.context['scene_review']=self.fs.reference(self.paths['scene'])
        self.publish()
        return record

    def test_local_sfx_review_record_enters_existing_input_freeze(self):
        record=self.local_sfx_record()
        self.w.prepare(self.paths['plan'],self.paths['runtime'],self.home/'run',self.paths['context'])
        state=self.fs.load(self.home/'run/workflow_state.json')
        self.assertEqual(state['inputs'][str(record)],self.fs.sha(record))

    def test_changed_local_sfx_review_record_rejected_before_compiler(self):
        record=self.local_sfx_record()
        self.fs.put(record,{'kind':'local_sfx_review','changed':True})
        self.reject('REFERENCED_INPUT_CHANGED')

    def test_local_sfx_review_changed_during_prepare_does_not_freeze_state(self):
        record=self.local_sfx_record()
        self.env['engine'].prepare.side_effect=lambda *a:(self.fs.put(record,{'changed':True}),{'binding':'b'})[1]
        with self.assertRaisesRegex(self.w.WorkflowError,'REFERENCED_INPUT_CHANGED'):
            self.w.prepare(self.paths['plan'],self.paths['runtime'],self.home/'run',self.paths['context'])
        self.assertNotIn(str(self.home/'run/workflow_state.json'),self.fs.files)

    def test_user_selected_mode_also_accepted(self):
        self.selection['mode']='user_selected';self.publish();self.check()

    def test_missing_package_prerequisite_cannot_prepare(self):
        self.context.pop('bgm_handoff');self.fs.put(self.paths['context'],self.context)
        with self.assertRaisesRegex(self.w.WorkflowError,'BGM_FILE_REFERENCE_REQUIRED'):
            self.w.prepare(self.paths['plan'],self.paths['runtime'],self.home/'run',self.paths['context'])
        self.env['engine'].prepare.assert_not_called()

    def test_wrong_target_project(self):
        self.handoff['project_id']='other';self.publish();self.reject('BGM_WRONG_PROJECT')

    def test_wrong_research_project(self):
        self.package['project']='other';self.publish();self.reject('BGM_CANDIDATE_PROJECT_MISMATCH')

    def test_missing_or_wrong_episode_scope(self):
        for scope in [[],[2],[True],[1,1],'1']:
            self.handoff['scope_episodes']=scope;self.publish();self.reject('BGM_EPISODE_SCOPE_MISMATCH')

    def test_wrong_stage_is_not_finecut(self):
        self.handoff['stage']='roughcut';self.publish();self.reject('BGM_HANDOFF_OR_STAGE_INVALID')

    def test_old_plan_hash_cannot_be_reused(self):
        self.handoff['sound_plan_object_sha256']='0'*64;self.publish();self.reject('BGM_SOUND_PLAN_CHANGED')

    def test_library_alone_is_not_project_package(self):
        self.package.pop('emotion_cues');self.publish();self.reject('BGM_CANDIDATE_PACKAGE_INCOMPLETE')

    def test_empty_package_regions(self):
        self.package['music_regions']=[];self.publish();self.reject('BGM_CANDIDATE_PACKAGE_INCOMPLETE')

    def test_missing_current_episode_cue_or_region(self):
        for key in ['emotion_cues','music_regions']:
            original=deepcopy(self.package[key]);self.package[key]=[{'episode_id':'EP02'}]
            self.publish();self.reject('BGM_CANDIDATE_EPISODE_MISSING');self.package[key]=original

    def test_duplicate_track_id(self):
        self.package['tracks'].append({'track_id':'lib:one'});self.publish();self.reject('BGM_CANDIDATE_TRACK_IDS_INVALID')

    def test_pool_reference_missing_track(self):
        self.package['pools'][0]['members'].append({'track_id':'unknown'});self.publish();self.reject('BGM_POOL_TRACK_MISSING_OR_DUPLICATED')

    def test_duplicate_episode_binding(self):
        self.handoff['episode_bindings']=[{'episode':1,'candidate_episode_id':'EP01'}]*2;self.publish();self.reject('BGM_EPISODE_BINDINGS_INVALID')

    def test_placeholder_analysis_and_timeline_cannot_pass(self):
        # Regression for the reported gap: entries carrying only episode_id used to pass.
        self.package['emotion_cues']=[{'episode_id':'EP01'}]
        self.package['music_regions']=[{'episode_id':'EP01'}]
        self.publish();self.reject('BGM_REGION_ID_INVALID')
        self.package=self.base_package()
        self.package['emotion_cues']=[{'episode_id':'EP01'}]
        self.publish();self.reject('BGM_CUE_ANALYSIS_INCOMPLETE')

    def test_incomplete_cue_rejected_before_mock_compiler(self):
        self.package['emotion_cues'][0]={'episode_id':'EP01','segment_id':'EP01_A'}
        self.publish()
        with self.assertRaisesRegex(self.w.WorkflowError,'BGM_CUE_ANALYSIS_INCOMPLETE'):
            self.w.prepare(self.paths['plan'],self.paths['runtime'],self.home/'run',self.paths['context'])
        self.env['engine'].prepare.assert_not_called()
        self.assertNotIn(str(self.home/'run/workflow_state.json'),self.fs.files)

    def test_reversed_zero_negative_partial_and_non_finite_timeline_rejected(self):
        for start,end in [(20.0,10.0),(10.0,10.0),(-1.0,10.0),(None,10.0),(0.0,None),
                          (True,10.0),('0',10.0),(float('nan'),10.0),(0.0,float('inf'))]:
            self.package=self.base_package()
            self.package['music_regions'][0].update(start_s=start,end_s=end,
                                                     planned_start_s=start,planned_end_s=end)
            self.publish();self.reject('BGM_REGION_TIMELINE_INVALID')

    def test_overlap_and_undeclared_gap_rejected(self):
        self.package['music_regions'][1].update(start_s=9.0,end_s=20.0,planned_start_s=9.0,planned_end_s=20.0)
        self.publish();self.reject('BGM_REGION_TIMELINE_OVERLAP:EP01_R02')
        self.package=self.base_package()
        self.package['music_regions'][1].update(start_s=11.0,end_s=21.0,planned_start_s=11.0,planned_end_s=21.0)
        self.publish();self.reject('BGM_REGION_TIMELINE_GAP:EP01_R02')
        self.package['music_regions'][1]['gap_reason']='declared pause in memory fixture'
        self.publish();self.check()

    def test_primary_or_backup_outside_pool_rejected(self):
        self.package['music_regions'][0].update(primary_track_id='lib:two',backup_track_id='lib:one')
        self.package['pools'][0].update(target=1,shortfall=0,members=[{'track_id':'lib:one'}])
        self.publish();self.reject('BGM_REGION_TRACK_OUTSIDE_POOL:EP01_R01')
        self.package=self.base_package()
        self.package['music_regions'][1]['backup_track_id']='lib:absent'
        self.publish();self.reject('BGM_REGION_TRACKS_INVALID:EP01_R02')

    def test_missing_backup_needs_a_declared_gap(self):
        self.package['music_regions'][0]['backup_track_id']=None
        self.publish();self.reject('BGM_REGION_TRACKS_INVALID:EP01_R01')
        self.package['music_regions'][0]['limitation']='no suitable backup after the memory search'
        self.publish();self.check()

    def test_track_too_short_for_region(self):
        for track in self.package['tracks']:track['duration_s']=5
        self.publish();self.reject('BGM_REGION_TRACK_TOO_SHORT:EP01_R01')

    def test_timebase_mixing_rejected(self):
        self.package['music_regions'][0]['start_s']=1.0
        self.publish();self.reject('BGM_REGION_TIMEBASE_MIXED:EP01_R01')

    def test_unknown_duration_is_checked_by_order_not_numeric(self):
        for region in self.package['music_regions']:
            region.update(start_s=None,end_s=None,planned_start_s=None,planned_end_s=None,
                          entry_trigger='memory entry',exit_trigger='memory exit')
        self.publish();self.check()
        self.package['music_regions'][1].pop('exit_trigger')
        self.publish();self.reject('BGM_REGION_UNKNOWN_TIMELINE_MISSING:EP01_R02')
        self.package=self.base_package()
        for region in self.package['music_regions']:
            region.update(start_s=None,end_s=None,planned_start_s=None,planned_end_s=None,
                          entry_trigger='memory entry',exit_trigger='memory exit')
        # The array is declared timeline order: a later region must not come first.
        self.package['music_regions']=[self.package['music_regions'][1],self.package['music_regions'][0]]
        self.publish();self.reject('BGM_REGION_SEGMENT_ORDER_INVALID:EP01_R01')

    def test_boundary_segment_may_be_shared_by_adjacent_regions(self):
        self.package['music_regions'][0]['covered_segment_ids']=['EP01_A','EP01_B']
        self.package['emotion_cues'][1]['region_ids']=['EP01_R01','EP01_R02']
        self.publish();self.check()
    def test_inactive_timebase_cannot_hide_invalid_values(self):
        self.package['music_regions'][0].update(source_start_s=20.0,source_end_s=10.0)
        self.publish();self.reject('BGM_REGION_TIMELINE_INVALID:EP01_R01')
        self.package=self.base_package()
        self.package['music_regions'][0].update(source_start_s=0.0,source_end_s=5.0)
        self.publish();self.check()

    def test_missing_timeline_keys_are_not_silently_unknown(self):
        region=self.package['music_regions'][0]
        region.pop('end_s');region.update(start_s=None,planned_start_s=None,planned_end_s=None,
                                         entry_trigger='memory entry',exit_trigger='memory exit')
        self.publish();self.reject('BGM_REGION_TIMELINE_INCOMPLETE:EP01_R01')
        self.package=self.base_package()
        for key in ('start_s','end_s','planned_start_s','planned_end_s'):
            self.package['music_regions'][0].pop(key)
        self.package['music_regions'][0].update(entry_trigger='memory entry',exit_trigger='memory exit')
        self.publish();self.reject('BGM_REGION_TIMELINE_MISSING:EP01_R01')

    def test_parts_partial_null_and_out_of_bounds_rejected(self):
        for bad in ([{'segment_id':'EP01_A','start_s':-50.0,'end_s':None}],
                    [{'segment_id':'EP01_A','start_s':0.0,'end_s':999.0}],
                    [{'segment_id':'EP01_A','start_s':None,'end_s':None}]):
            self.package=self.base_package()
            self.package['music_regions'][0]['parts']=bad
            self.publish();self.reject('BGM_REGION_PARTS_INVALID:EP01_R01')

    def test_requested_count_cannot_be_erased_by_lowering_target(self):
        self.package['requested_candidates_per_emotion']=12
        self.publish();self.reject('BGM_POOL_TARGET_MISMATCH_REQUESTED:calm')
        self.package['pools'][0]['target_basis']='customer reduced this pool only'
        self.publish();self.reject('BGM_POOL_TARGET_MISMATCH_REQUESTED:calm')

    def test_limitations_must_name_unverified_items(self):
        self.package['limitations']=[]
        self.publish();self.reject('BGM_CANDIDATE_LIMITATIONS_MISSING')

    def test_local_source_bytes_are_bound(self):
        self.check()
        self.fs.put(self.source_file,'changed research source bytes')
        self.reject('BGM_CANDIDATE_SOURCE_CHANGED')
        self.package=self.base_package()
        self.package['sources']=[{'path':str(self.home/'no-such-source.txt'),'sha256':'0'*64}]
        self.publish();self.reject('BGM_CANDIDATE_SOURCE_MISSING')
        self.package['sources']=[{'kind':'catalog','url':'https://example.invalid/memory'}]
        self.publish();self.check()

    def test_unhashable_ids_and_mode_are_domain_errors(self):
        self.package['music_regions'][0]['pool_id']=[]
        self.publish();self.reject('BGM_REGION_POOL_INVALID:EP01_R01')
        self.package=self.base_package()
        self.package['emotion_cues'][0]['default_pool_id']={}
        self.publish();self.reject('BGM_CUE_POOL_INVALID:EP01_A')
        self.package=self.base_package()
        self.selection['mode']=[]
        self.publish();self.reject('BGM_SELECTION_REQUIRED')

    def test_track_duration_string_is_parsed_for_region_length(self):
        for track in self.package['tracks']:
            track.pop('duration_s');track['duration']='0:05'
        self.publish();self.reject('BGM_REGION_TRACK_TOO_SHORT:EP01_R01')
        self.package=self.base_package()
        for track in self.package['tracks']:
            track.pop('duration_s');track['duration']='unknown duration'
        self.publish();self.reject('BGM_CANDIDATE_TRACK_DURATION_MISSING:lib:one')

    def test_track_metadata_completeness_enforced(self):
        for field,code in [('title','BGM_CANDIDATE_TRACK_METADATA_INCOMPLETE:lib:one'),
                           ('license_status','BGM_CANDIDATE_TRACK_USAGE_OR_AUDITION_MISSING:lib:one'),
                           ('duration_s','BGM_CANDIDATE_TRACK_DURATION_MISSING:lib:one')]:
            original=deepcopy(self.package['tracks'][0])
            self.package['tracks'][0].pop(field)
            self.publish();self.reject(code)
            self.package['tracks'][0]=original

    def test_sources_and_limitations_required(self):
        for key,code in [('sources','BGM_CANDIDATE_SOURCES_INVALID'),
                         ('limitations','BGM_CANDIDATE_LIMITATIONS_MISSING')]:
            original=self.package.pop(key)
            self.publish();self.reject(code)
            self.package[key]=original
        self.package['sources']=[{'kind':'script'}]
        self.publish();self.reject('BGM_CANDIDATE_SOURCE_WITHOUT_LOCATION')

    def test_pool_count_gap_must_be_declared(self):
        self.package['pools'][0]['members'].pop()
        self.package['tracks'].pop()
        self.publish();self.reject('BGM_POOL_SHORTFALL_MISMATCH:calm')
        self.package['pools'][0]['shortfall']=1
        self.package['pools'][0].pop('basis')
        self.publish();self.reject('BGM_POOL_SHORTFALL_UNDOCUMENTED:calm')
        self.package['pools'][0].update(shortfall_reason='memory official search shortage with reason',
            platform_shortfalls={'Artlist':1},
            platform_search_status={'Artlist':'blocked'})
        self.publish();self.check()

    def test_region_segment_coverage_mismatch(self):
        self.package['emotion_cues']=self.package['emotion_cues'][:1]
        self.publish();self.reject('BGM_REGION_SEGMENT_COVERAGE_MISMATCH:EP01')

    def test_parts_must_fill_the_region(self):
        self.package['music_regions'][0]['parts']=[{'segment_id':'EP01_A','start_s':0.0,'end_s':5.0}]
        self.publish();self.reject('BGM_REGION_PARTS_INVALID:EP01_R01')
        self.package['music_regions'][0]['parts']=[{'segment_id':'EP01_A','start_s':0.0,'end_s':10.0}]
        self.publish();self.check()

    def test_candidate_schema_version_must_be_supported(self):
        for value in (2,None,'1'):
            self.package=self.base_package();self.package['schema_version']=value
            self.publish();self.reject('BGM_CANDIDATE_SCHEMA_VERSION_UNSUPPORTED')

    def test_preflight_passes_read_only_without_environment(self):
        code,report=self.preflight('--plan',self.paths['plan'])
        self.assertEqual(code,0);self.assertEqual(report['status'],'CANDIDATE_PREFLIGHT_PASS')
        self.assertEqual(report['errors'],[]);self.assertTrue(report['plan_bound'])
        self.assertFalse(report['writes_draft']);self.assertFalse(report['compiler_called'])
        self.assertFalse(report['draft_read']);self.assertFalse(report['actual_listening_verified'])
        metrics=report['metrics']
        self.assertEqual((metrics['tracks'],metrics['emotion_cues'],metrics['sources']),(10,2,1))
        self.assertEqual(metrics['pools'][0]['members'],10);self.assertEqual(metrics['pools'][0]['shortfall'],0)
        self.assertEqual(metrics['music_regions']['by_episode_timebase']['EP01/planned'],
                         {'known':2,'unknown':0,'invalid':0})
        self.w.environment.assert_not_called()

    def test_preflight_blocks_incomplete_package_but_keeps_metrics(self):
        self.package['limitations']=[]
        self.publish();code,report=self.preflight('--plan',self.paths['plan'])
        self.assertEqual(code,1);self.assertEqual(report['status'],'CANDIDATE_PREFLIGHT_BLOCKED')
        self.assertEqual(report['errors'][0]['stage'],'candidate_package')
        self.assertIn('BGM_CANDIDATE_LIMITATIONS_MISSING',report['errors'][0]['error'])
        self.assertEqual(report['metrics']['emotion_cues'],2)
        self.w.environment.assert_not_called()

    def test_preflight_reports_known_and_unknown_durations_separately(self):
        for region in self.package['music_regions']:
            region.update(start_s=None,end_s=None,planned_start_s=None,planned_end_s=None,
                          entry_trigger='memory entry',exit_trigger='memory exit')
        self.publish();code,report=self.preflight('--plan',self.paths['plan'])
        self.assertEqual(code,0)
        self.assertEqual(report['metrics']['music_regions']['by_episode_timebase']['EP01/planned'],
                         {'known':0,'unknown':2,'invalid':0})

    def test_preflight_without_plan_is_explicitly_unbound(self):
        code,report=self.preflight()
        self.assertEqual(code,0);self.assertFalse(report['plan_bound'])
        self.assertEqual(report['status'],'CANDIDATE_PREFLIGHT_PASS')
        self.assertEqual(report['project_id'],'p')

    def test_preflight_reports_package_and_source_errors_together(self):
        self.package['schema_version']=2
        self.package['sources']=[{'path':str(self.home/'missing-source.txt'),'sha256':'0'*64}]
        self.publish();code,report=self.preflight('--plan',self.paths['plan'])
        self.assertEqual(code,1)
        self.assertEqual({item['stage'] for item in report['errors']},
                         {'candidate_package','candidate_sources'})

    def test_multiple_timebases_may_cover_the_same_segment(self):
        self.package['music_regions'].append(
            {'region_id':'EP01_R03','episode_id':'EP01','kind':'music','timebase':'source',
             'pool_id':'calm','primary_track_id':'lib:two','backup_track_id':'lib:one',
             'source_start_s':0.0,'source_end_s':10.0,'covered_segment_ids':['EP01_A'],
             'audition_status':'NOT_LISTENED'})
        self.package['emotion_cues'][0]['region_ids']=['EP01_R01','EP01_R03']
        self.publish();self.check()

    def test_independent_audit_mutations_stay_rejected(self):
        # Permanent regression for the independent audit findings B1-B11.
        cases=[
            ('B1 inactive-timebase reversed',lambda p:self.package['music_regions'][0].update(
                source_start_s=20.0,source_end_s=10.0),'BGM_REGION_TIMELINE_INVALID'),
            ('B2 partial parts',lambda p:self.package['music_regions'][0].update(
                parts=[{'segment_id':'EP01_A','start_s':-50.0,'end_s':None}]),'BGM_REGION_PARTS_INVALID'),
            ('B3 target laundering',lambda p:self.package.update(
                requested_candidates_per_emotion=12),'BGM_POOL_TARGET_MISMATCH_REQUESTED'),
            ('B4 empty limitations',lambda p:self.package.update(limitations=[]),
             'BGM_CANDIDATE_LIMITATIONS_MISSING'),
            ('B5 missing local source',lambda p:self.package.update(
                sources=[{'path':str(self.home/'missing.txt'),'sha256':'0'*64}]),
             'BGM_CANDIDATE_SOURCE_MISSING'),
            ('B6 string duration too short',lambda p:[(track.pop('duration_s'),track.update(duration='0:05'))
                for track in self.package['tracks']],'BGM_REGION_TRACK_TOO_SHORT'),
            ('B7 later segment listed first',lambda p:self.package.update(
                music_regions=[self.package['music_regions'][1],self.package['music_regions'][0]]),
             'BGM_REGION_SEGMENT_ORDER_INVALID'),
            ('B9 unhashable pool id',lambda p:self.package['music_regions'][0].update(pool_id=[]),
             'BGM_REGION_POOL_INVALID'),
            ('B10 missing end key',lambda p:self.package['music_regions'][0].pop('end_s'),
             'BGM_REGION_TIMELINE_INCOMPLETE'),
            ('B11 unsupported schema',lambda p:self.package.update(schema_version=2),
             'BGM_CANDIDATE_SCHEMA_VERSION_UNSUPPORTED'),
        ]
        for name,mutate,code in cases:
            with self.subTest(name):
                self.package=self.base_package();mutate(self.package)
                self.publish();self.reject(code)

    def test_missing_selection_mode(self):
        self.selection.pop('mode');self.publish();self.reject('BGM_SELECTION_REQUIRED')

    def test_default_policy_accepts_ten_artlist_tracks(self):
        self.publish();self.check()
        summary=self.w.candidate_bgm_policy(self.package)
        self.assertEqual(summary[0]['platform_counts'],{'Artlist':10})
        self.assertEqual(summary[0]['platform_shortfalls'],{'Artlist':0})

    def test_two_nonofficial_tracks_do_not_form_a_complete_pool(self):
        self.package['tracks']=self.package['tracks'][:2]
        self.package['pools'][0].update(target=2,members=[{'track_id':t['track_id']} for t in self.package['tracks']])
        for track in self.package['tracks']:track['source_library']='memory-library'
        self.publish();self.reject('BGM_OFFICIAL_PROVIDER_REQUIRED')

    def test_prohibited_and_conflicting_providers_are_rejected(self):
        for provider in ['KindleMusic Essential','Haifanwu','曲多多','Pixabay']:
            self.package=self.base_package();self.package['tracks'][0]['source_library']=provider
            self.package['tracks'][0]['platform']='Artlist'
            self.publish();self.reject('BGM_OFFICIAL_PROVIDER_REQUIRED')

    def test_target_basis_cannot_lower_default_or_explicit_request(self):
        for requested in [None,10]:
            self.package=self.base_package()
            self.package['tracks']=self.package['tracks'][:2]
            self.package['pools'][0].update(target=2,target_basis='unverified reduction',
                members=[{'track_id':t['track_id']} for t in self.package['tracks']])
            if requested is not None:self.package['requested_candidates_per_emotion']=requested
            self.publish();self.reject('BGM_POOL_TARGET_MISMATCH_REQUESTED')

    def test_explicit_artlist_ten_contract_is_accepted(self):
        self.package['requirements']={'target_per_pool':10,'platform_targets':{'Artlist':10}}
        self.publish();code,report=self.preflight()
        self.assertEqual(code,0);self.assertEqual(report['metrics']['pools'][0]['members'],10)
        self.w.prepare(self.paths['plan'],self.paths['runtime'],self.home/'run',self.paths['context'])
        self.env['engine'].prepare.assert_called_once()

    def test_explicit_contract_cannot_override_artlist_ten(self):
        for target, quotas in [(4,{'Artlist':4}), (12,{'Artlist':12}), (10,{'Artlist':5,'KindleMusic Essential':5}),
                              (10,{'Artlist':10,'KindleMusic Essential':0}), (True,{'Artlist':10}),
                              ('10',{'Artlist':10}), (None,{'Artlist':10}), (10,{'Artlist':'10'}),
                              (10,{'Artlist':True}), (10,None), (10,{})]:
            with self.subTest(target=target, quotas=quotas):
                self.package=self.base_package()
                self.package['requirements']={'target_per_pool':target,'platform_targets':quotas}
                self.publish();self.reject('BGM_REQUIREMENTS_QUOTA_INVALID')

    def test_requested_count_type_and_extra_candidates_are_rejected(self):
        for requested,code in [(10.0,'BGM_CANDIDATE_REQUESTED_COUNT_INVALID'),
                               ('10','BGM_CANDIDATE_REQUESTED_COUNT_INVALID'),
                               (True,'BGM_CANDIDATE_REQUESTED_COUNT_INVALID'),
                               (None,'BGM_REQUESTED_COUNT_CONTRACT_MISMATCH'),
                               (4,'BGM_POOL_TARGET_MISMATCH_REQUESTED'),
                               (12,'BGM_POOL_TARGET_MISMATCH_REQUESTED')]:
            self.package=self.base_package()
            self.package['requested_candidates_per_emotion']=requested
            self.publish();self.reject(code)
        self.package=self.base_package()
        extra=deepcopy(self.package['tracks'][0])
        extra.update(track_id='extra',title='Extra unique work',url='https://artlist.io/royalty-free-music/song/extra/9000')
        self.package['tracks'].append(extra)
        self.package['pools'][0]['members'].append({'track_id':'extra'})
        self.publish();self.reject('BGM_POOL_PLATFORM_QUOTA_EXCEEDED')

    def test_pool_quota_keeps_integer_artlist_ten_scope(self):
        for quota in [{'Artlist':10.0},{'Artlist':'10'},{'Artlist':True},None,
                      {'Artlist':5,'KindleMusic Essential':5}]:
            self.package=self.base_package()
            self.package['pools'][0]['platform_targets']=quota
            self.publish();self.reject('BGM_POOL_PLATFORM_TARGET_MISMATCH')

    def test_catalog_and_local_edits_route_without_candidate_or_library_io(self):
        before = dict(self.fs.files)
        for stage in ('bgm_candidates', 'sfx_only'):
            self.assertIn('不扫描本地库', self.w.route(stage)['options']['next'])
        for stage in ('sfx_only', 'audio_gain_only', 'roughcut', 'subtitles', 'full_finecut'):
            result = self.w.route(stage)
            self.assertFalse(result['candidate_before_sound_finecut'])
            self.assertFalse(result['writes_draft'])
        self.assertTrue(self.w.route('sound_finecut')['candidate_before_sound_finecut'])
        self.assertEqual(before, self.fs.files)
        self.w.environment.assert_not_called()

    def test_cross_pool_reuse_is_rejected(self):
        second=deepcopy(self.package['pools'][0]);second.update(pool_id='second',name='Second')
        self.package['pools'].append(second)
        self.publish();self.reject('BGM_GLOBAL_POOL_TRACK_REUSED')

    def test_same_work_with_other_track_ids_and_versions_is_rejected(self):
        self.package['tracks'][1].update(title=self.package['tracks'][0]['title']+' (Instrumental)')
        self.publish();self.reject('BGM_GLOBAL_WORK_DUPLICATED')
        self.package=self.base_package()
        for track in self.package['tracks'][:2]:track['work_identity']='same canonical work'
        self.publish();self.reject('BGM_GLOBAL_WORK_DUPLICATED')

    def test_iterated_explicit_version_suffixes_cannot_fill_candidate_slots(self):
        for suffix in [' - Instrumental - 30s',' (Full Length)',' - Radio Edit',' (FullMix)',
                       ' - Full Mix',' (Stripped)',' - NoBackingVocals',' (No Backing Vocals)',
                       ' - Full Length - Instrumental (30 Seconds)',' [Radio Edit] - Stripped']:
            with self.subTest(suffix):
                self.package=self.base_package()
                self.package['tracks'][0]['title']='Song'
                self.package['tracks'][1]['title']='Song'+suffix
                self.publish();self.reject('BGM_GLOBAL_WORK_DUPLICATED')

    def test_version_words_in_real_titles_are_not_removed(self):
        for title in ['Song Full Length','Song Radio Edit','Song - Full Length Journey',
                      'Song (Stripped Away)','The Instrumental','Full Length']:
            with self.subTest(title):
                self.package=self.base_package()
                self.package['tracks'][0]['title']='Song'
                self.package['tracks'][1]['title']=title
                self.publish();self.check()

    def test_explicit_versions_with_same_title_different_authors_are_accepted(self):
        self.package['tracks'][0].update(title='Pursuit',artist='Brianna Tam')
        self.package['tracks'][1].update(title='Pursuit - Full Mix - 30s',artist='Runar Blesvik')
        self.publish();self.check()

    def test_unselected_and_backup_unknown_durations_are_explicitly_pending(self):
        for index in [-1,1]:
            self.package=self.base_package()
            self.package['tracks'][index].update(duration_s=None,duration_status='Official page has no duration; pending audio probe')
            self.publish();self.check()

    def test_missing_unknown_duration_key_or_reason_is_rejected(self):
        for missing in ['duration_s','duration_status']:
            self.package=self.base_package()
            track=self.package['tracks'][-1]
            track.update(duration_s=None,duration_status='Pending official playback')
            track.pop(missing)
            self.publish();self.reject('BGM_CANDIDATE_TRACK_DURATION_MISSING')
        for reason in ['',None,True,[]]:
            self.package=self.base_package()
            self.package['tracks'][-1].update(duration_s=None,duration_status=reason)
            self.publish();self.reject('BGM_CANDIDATE_TRACK_DURATION_MISSING')

    def test_invalid_duration_s_cannot_fall_back_to_a_reason_or_display_string(self):
        for value in [True,False,'180',0,-1,float('nan'),float('inf'),[],{}]:
            self.package=self.base_package()
            self.package['tracks'][-1].update(duration_s=value,duration='3:00',duration_status='Pending')
            self.publish();self.reject('BGM_CANDIDATE_TRACK_DURATION_MISSING')

    def test_primary_unknown_duration_is_blocked_even_for_unknown_timeline(self):
        for unknown_timeline in [False,True]:
            self.package=self.base_package()
            self.package['tracks'][0].update(duration_s=None,duration_status='Official duration pending')
            if unknown_timeline:
                for region in self.package['music_regions']:
                    region.update(start_s=None,end_s=None,planned_start_s=None,planned_end_s=None,
                                  entry_trigger='entry',exit_trigger='exit')
            self.publish();self.reject('BGM_REGION_PRIMARY_TRACK_DURATION_MISSING')

    def test_same_title_by_different_authors_is_accepted(self):
        self.package['tracks'][0].update(title='Pursuit',artist='Brianna Tam',work_identity='brianna tam::pursuit')
        self.package['tracks'][1].update(title='Pursuit',artist='Runar Blesvik',work_identity='runar blesvik::pursuit')
        self.publish();self.check()

    def test_official_identity_cannot_be_duplicated_using_url_parameters(self):
        self.package['tracks'][1]['url']=self.package['tracks'][0]['url']+'?utm_source=synthetic'
        self.publish();self.reject('BGM_GLOBAL_WORK_DUPLICATED')

    def test_official_url_must_identify_a_single_track_and_match_provider(self):
        for url in ['https://www.haifanwu.com/music/1000',
                    'https://artlist.io/royalty-free-music',
                    'https://artlist.io/royalty-free-music/album/memory/1000',
                    'https://artlist.io.evil.invalid/royalty-free-music/song/memory/1000',
                    'https://www.kindlemusic.cn/essential/albums/MEMORY',
                    'javascript:alert(1)',
                    'https://artlist.io:invalid/royalty-free-music/song/memory/1000']:
            self.package=self.base_package();self.package['tracks'][0]['url']=url
            self.publish();self.reject('BGM_OFFICIAL_TRACK_URL_REQUIRED')

    def test_source_id_and_url_aliases_must_agree(self):
        self.package['tracks'][0]['source_id']='9999'
        self.publish();self.reject('BGM_TRACK_URL_IDENTITY_MISMATCH')
        self.package=self.base_package()
        self.package['tracks'][0]['web_url']=self.package['tracks'][1]['url']
        self.publish();self.reject('BGM_TRACK_URL_IDENTITY_MISMATCH')

    def test_old_five_plus_five_cannot_enter_new_prepare(self):
        for i,track in enumerate(self.package['tracks'][5:]):
            track.update(source_library='KindleMusic Essential',
                         url='https://www.kindlemusic.cn/essential/albums/MEMORY?trackId='+str(2000+i))
        self.publish()
        code,report=self.preflight()
        self.assertEqual(code,1)
        self.assertIn('BGM_OFFICIAL_PROVIDER_REQUIRED',str(report['errors']))
        with self.assertRaisesRegex(self.w.WorkflowError,'BGM_OFFICIAL_PROVIDER_REQUIRED'):
            self.w.prepare(self.paths['plan'],self.paths['runtime'],self.home/'run',self.paths['context'])
        self.env['engine'].prepare.assert_not_called()

    def test_reported_platform_gap_remains_explicit_in_preflight(self):
        self.package['tracks'].pop();pool=self.package['pools'][0];pool['members'].pop()
        pool.update(shortfall=1,shortfall_reason='official source blocked')
        self.publish();self.reject('BGM_POOL_PLATFORM_SHORTFALL_REQUIRED')
        pool['platform_shortfalls']={'Artlist':1}
        self.publish();self.reject('BGM_POOL_PLATFORM_SEARCH_STATUS_REQUIRED')
        pool['platform_search_status']={'Artlist':'blocked'}
        self.publish();code,report=self.preflight()
        self.assertEqual(code,0);self.assertEqual(report['metrics']['pools'][0]['shortfall'],1)

    def test_existing_research_platform_moods_and_string_members_are_accepted(self):
        for track in self.package['tracks']:
            track['platform']=track.pop('source_library');track['moods']=track.pop('visible_tags')
        self.package['pools'][0]['members']=[t['track_id'] for t in self.package['tracks']]
        self.publish();code,report=self.preflight()
        self.assertEqual(code,0);self.assertEqual(report['metrics']['pools'][0]['members'],10)

    def test_removing_current_policy_guard_is_detected(self):
        original=self.w.candidate_bgm_policy
        cases=[('provider',lambda:self.package['tracks'][0].update(source_library='Haifanwu'),
                'BGM_OFFICIAL_PROVIDER_REQUIRED'),
               ('quota',lambda:self.package['pools'][0].update(target=2),
                'BGM_POOL_TARGET_MISMATCH_REQUESTED'),
               ('work',lambda:self.package['tracks'][1].update(title=self.package['tracks'][0]['title']),
                'BGM_GLOBAL_WORK_DUPLICATED'),
               ('pools',lambda:self.package['pools'].append(dict(deepcopy(self.package['pools'][0]),pool_id='other')),
                'BGM_GLOBAL_POOL_TRACK_REUSED')]
        for name,mutate,code in cases:
            with self.subTest(name):
                self.package=self.base_package();mutate();self.publish();self.reject(code)
                try:
                    self.w.candidate_bgm_policy=lambda *a:[]
                    with self.assertRaises(AssertionError):self.reject(code)
                finally:self.w.candidate_bgm_policy=original
                self.reject(code)

    def test_recommendation_not_final_selection(self):
        self.selection['mode']='recommended';self.publish();self.reject('BGM_SELECTION_REQUIRED')

    def test_selection_wrong_project_or_episode(self):
        self.selection['project_id']='other';self.publish();self.reject('BGM_SELECTION_REQUIRED')
        self.selection['project_id']='p';self.selection['episodes'][0]['episode']=2;self.publish();self.reject('BGM_SELECTION_EPISODE_MISMATCH')

    def test_selection_evidence_required(self):
        self.selection.pop('evidence');self.publish();self.reject('BGM_SELECTION_EVIDENCE_REQUIRED')

    def test_blank_selection_evidence(self):
        blank=self.home/'blank.txt';self.fs.put(blank,' ');self.selection['evidence']=self.fs.reference(blank)
        self.publish();self.reject('BGM_SELECTION_EVIDENCE_EMPTY')

    def test_empty_outside_or_duplicate_selection(self):
        for chosen in [[],['unknown'],['lib:one','lib:one']]:
            self.selection['episodes'][0]['track_ids']=chosen;self.publish();self.reject('BGM_SELECTION_OUTSIDE_CANDIDATES')

    def test_strict_sha_for_all_json_links(self):
        for link in ['candidate_package','selection']:
            good=self.handoff[link]
            for bad in [None,{},True,123,'','z'*64]:
                self.handoff[link]=dict(good,sha256=bad);self.fs.put(self.paths['handoff'],self.handoff)
                self.context['bgm_handoff']=self.fs.reference(self.paths['handoff']);self.fs.put(self.paths['context'],self.context)
                self.reject('EXPECTED_SHA256_INVALID')
            self.handoff[link]=good

    def test_missing_handoff_sha_rejected(self):
        self.context['bgm_handoff'].pop('sha256');self.fs.put(self.paths['context'],self.context);self.reject('EXPECTED_SHA256_INVALID')

    def test_changed_package_bytes_rejected(self):
        self.fs.put(self.paths['package'],dict(self.package,changed=True));self.reject('REFERENCED_INPUT_CHANGED')

    def test_changed_evidence_bytes_rejected(self):
        other=self.home/'other-user.txt';self.fs.put(other,'evidence before')
        self.selection['evidence']=self.fs.reference(other);self.publish()
        self.fs.put(other,'evidence after');self.reject('REFERENCED_INPUT_CHANGED')

    def test_evidence_sha_null_missing_wrong_type_and_wrong_hash(self):
        good=deepcopy(self.selection['evidence'])
        for bad in [None,123,True,'bad','0'*64]:
            self.selection['evidence']=dict(good,sha256=bad);self.publish()
            self.reject('EXPECTED_SHA256_INVALID' if bad!='0'*64 else 'REFERENCED_INPUT_CHANGED')
        self.selection['evidence']={'path':good['path']};self.publish();self.reject('EXPECTED_SHA256_INVALID')

    def test_changed_package_during_prepare_does_not_freeze_state(self):
        self.env['engine'].prepare.side_effect=lambda *a:(self.fs.put(self.paths['package'],dict(self.package,changed=True)),{'binding':'b'})[1]
        with self.assertRaisesRegex(self.w.WorkflowError,'REFERENCED_INPUT_CHANGED'):
            self.w.prepare(self.paths['plan'],self.paths['runtime'],self.home/'run',self.paths['context'])
        self.assertNotIn(str(self.home/'run/workflow_state.json'),self.fs.files)

    def test_successful_prepare_freezes_candidate_inputs(self):
        self.w.prepare(self.paths['plan'],self.paths['runtime'],self.home/'run',self.paths['context'])
        state=self.fs.load(self.home/'run/workflow_state.json')
        self.assertIn(str(self.paths['package']),state['inputs']);self.assertIn(str(self.paths['selection']),state['inputs'])

    def test_bypass_fault_is_detected_and_original_restored(self):
        self.context.pop('bgm_handoff');self.fs.put(self.paths['context'],self.context)
        self.reject('BGM_FILE_REFERENCE_REQUIRED');original=self.w.bgm_inputs
        try:
            self.w.bgm_inputs=lambda *a:{}
            with self.assertRaises(AssertionError):self.reject('BGM_FILE_REFERENCE_REQUIRED')
        finally:self.w.bgm_inputs=original
        self.reject('BGM_FILE_REFERENCE_REQUIRED')


if __name__=='__main__':unittest.main(verbosity=2)
