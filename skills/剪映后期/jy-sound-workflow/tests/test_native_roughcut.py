"""Independent synthetic roughcut tests; no real draft or media is opened."""
from copy import deepcopy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

PACKAGE = Path(os.environ.get('JY_ROUGHCUT_PACKAGE', Path(__file__).resolve().parents[1]))
MODULE = PACKAGE/'01_运行技能/jy-reference-roughcut-subtitles/scripts/native_roughcut.py'
spec=importlib.util.spec_from_file_location('native_roughcut_independent_tests', MODULE)
NATIVE=importlib.util.module_from_spec(spec); spec.loader.exec_module(NATIVE)

def span(a,n): return {'start':a,'duration':n}

def fixture(root):
    source=root/'synthetic.marker'; source.write_bytes(b'SYNTHETIC STRUCTURE ONLY\n')
    def video(sid,src,tgt):
        return dict(id=sid,material_id='mv',source_timerange=span(src,4000000),
                    target_timerange=span(tgt,4000000),speed=1,volume=0.7,
                    common_keyframes=[],extra_material_refs=[])
    def text(sid,mid,a,n):
        return dict(id=sid,material_id=mid,target_timerange=span(a,n),
                    common_keyframes=[],extra_material_refs=[])
    base=dict(id='timeline-T',duration=8000000,fps=25,canvas_config={'width':1920,'height':1080},
        materials=dict(videos=[dict(id='mv',type='video',path=str(source),duration=10000000)],
            audios=[dict(id='ma',type='audio',path=str(source),duration=10000000)],
            texts=[dict(id='tx'+x,content=json.dumps(dict(text=x,styles=[dict(range=[0,1])])) ) for x in 'ABC']),
        tracks=[dict(id='tv',type='video',segments=[video('v1',1000000,0),video('v2',6000000,4000000)]),
                dict(id='ta',type='audio',segments=[dict(id='a1',material_id='ma',source_timerange=span(3000000,5000000),
                    target_timerange=span(1000000,5000000),speed=1,volume=0.5,common_keyframes=[],extra_material_refs=[])]),
                dict(id='tt',type='text',segments=[text('t1','txA',1000000,800000),text('t2','txB',4200000,600000),text('t3','txC',5120000,680000)])])
    inventory=dict(schema_version=1,sources=dict(A=dict(path=str(source),sha256=hashlib.sha256(source.read_bytes()).hexdigest(),duration_us=10000000,native_material_id='mv')))
    plan=dict(schema_version=1,fps='25',picture_version='independent-v1',target_timeline_name='Test',pending_questions=[],
        segments=[dict(id='keep1',source_id='A',native_segment_id='v1',source_in_us=2000000,source_out_us=3000000,speed=1,reason='keep first'),
                  dict(id='keep2',source_id='A',native_segment_id='v2',source_in_us=7000000,source_out_us=9000000,speed=1,reason='keep second')])
    return base,inventory,plan

class NativeRoughcutTests(unittest.TestCase):
    def setUp(self):
        testwork=Path(os.environ.get('JY_TEST_WORK', os.environ.get('PORTABLE_QA_ROOT', PACKAGE.parent/'jy-roughcut-test-work')))
        testwork.mkdir(parents=True,exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(prefix='roughcut_',dir=testwork)
        self.base,self.inventory,self.plan=fixture(Path(self.tmp.name))
    def tearDown(self): self.tmp.cleanup()
    def build(self): return NATIVE.build_document(self.base,self.inventory,self.plan)
    def reject(self,pattern=None):
        context=self.assertRaisesRegex(ValueError,pattern) if pattern else self.assertRaises(ValueError)
        with context:self.build()
    def test_nonzero_source_and_audio_caption_coordinate_projection(self):
        candidate,mapping=self.build()
        self.assertEqual(candidate['duration'],3000000)
        video,audio,text=candidate['tracks']
        self.assertEqual([s['source_timerange'] for s in video['segments']],[span(2000000,1000000),span(7000000,2000000)])
        self.assertEqual([s['target_timerange'] for s in video['segments']],[span(0,1000000),span(1000000,2000000)])
        self.assertEqual([s['source_timerange'] for s in audio['segments']],[span(3000000,1000000),span(7000000,1000000)])
        self.assertEqual([s['target_timerange'] for s in audio['segments']],[span(0,1000000),span(1000000,1000000)])
        self.assertEqual([(s['material_id'],s['target_timerange']) for s in text['segments']],[('txA',span(0,800000)),('txC',span(1120000,680000))])
        self.assertEqual([(r['template_segment_id'],r['old_target_start_us'],r['old_target_end_us']) for r in mapping['segments']],[('v1',1000000,2000000),('v2',5000000,7000000)])
    def test_inputs_materials_gain_and_other_top_fields_preserved(self):
        originals=deepcopy((self.base,self.inventory,self.plan)); candidate,_=self.build()
        self.assertEqual((self.base,self.inventory,self.plan),originals)
        self.assertEqual(candidate['materials'],self.base['materials'])
        self.assertEqual(candidate['canvas_config'],self.base['canvas_config'])
        self.assertEqual([s['volume'] for s in candidate['tracks'][0]['segments']],[0.7,0.7])
        self.assertEqual([s['volume'] for s in candidate['tracks'][1]['segments']],[0.5,0.5])
    def test_generated_ids_are_unique_and_bound_deterministically(self):
        candidate,mapping=self.build(); again,again_mapping=self.build()
        ids=[s['id'] for t in candidate['tracks'] for s in t['segments']]
        old={s['id'] for t in self.base['tracks'] for s in t['segments']}
        self.assertEqual(len(ids),len(set(ids))); self.assertFalse(old.intersection(ids))
        self.assertEqual(candidate,again); self.assertEqual(mapping,again_mapping)
        self.assertEqual([r['native_segment_id'] for r in mapping['segments']],[s['id'] for s in candidate['tracks'][0]['segments']])
    def test_reorder_follows_explicit_plan_with_matching_audio_and_text(self):
        self.plan['segments'].reverse(); candidate,_=self.build()
        self.assertEqual([s['source_timerange']['start'] for s in candidate['tracks'][0]['segments']],[7000000,2000000])
        self.assertEqual([s['source_timerange']['start'] for s in candidate['tracks'][1]['segments']],[7000000,3000000])
        self.assertEqual([s['target_timerange']['start'] for s in candidate['tracks'][1]['segments']],[0,2000000])
        self.assertEqual([s['material_id'] for s in candidate['tracks'][2]['segments']],['txC','txA'])
    def test_same_template_repeated_explicitly_has_independent_ids(self):
        self.plan['segments']=[self.plan['segments'][0],dict(self.plan['segments'][0],id='repeat')]
        candidate,_=self.build(); self.assertEqual(candidate['duration'],2000000)
        self.assertEqual(len(candidate['tracks'][1]['segments']),2)
        self.assertEqual(len({s['id'] for t in candidate['tracks'] for s in t['segments']}),6)
    def test_embedded_audio_does_not_add_an_audio_track(self):
        self.base['tracks']=self.base['tracks'][:1]
        candidate,_=self.build(); self.assertEqual(len(candidate['tracks']),1)
        self.assertEqual(candidate['tracks'][0]['segments'][0]['volume'],0.7)
    def test_partial_caption_refused(self):
        self.base['tracks'][2]['segments'][0]['target_timerange']=span(1500000,1000000)
        self.reject('TEXT_PARTIALLY_CUT')
    def test_missing_or_wrong_template_refused(self):
        for value in (None,'unknown','v2'):
            with self.subTest(value=value):
                self.plan['segments'][0]['native_segment_id']=value; self.reject()
    def test_off_frame_grid_refused(self):
        self.plan['segments'][0]['source_in_us']=2001000; self.reject('FRAME_GRID')
    def test_bool_or_noninteger_cut_refused(self):
        for value in (True,False,2.0,'2000000',None,-1):
            with self.subTest(value=value):
                self.plan['segments'][0]['source_in_us']=value; self.reject('INTEGER')
    def test_source_outside_template_refused(self):
        self.plan['segments'][0]['source_in_us']=0; self.reject('OUTSIDE_NATIVE')
    def test_path_mismatch_refused(self):
        self.inventory['sources']['A']['path']='D:/different.marker'; self.reject('MATERIAL_MISMATCH')
    def test_pending_questions_refused(self):
        self.plan['pending_questions']=['question']; self.reject('PENDING')
    def test_nonempty_keyframes_and_unknown_fields_refused(self):
        for field,value in [('common_keyframes',[{'id':'kf'}]),('keyframe_refs',['kf']),('new_unknown_control',1)]:
            with self.subTest(field=field):
                base=deepcopy(self.base); self.base['tracks'][0]['segments'][0][field]=value; self.reject();self.base=base
    def test_retime_reverse_global_keyframes_refused(self):
        for field,value in [('speed',2),('speed',True),('reverse',True)]:
            with self.subTest(field=field,value=value):
                base=deepcopy(self.base); self.base['tracks'][0]['segments'][0][field]=value; self.reject();self.base=base
        self.base['keyframes']={'video':[{'id':'x'}]};self.reject('GLOBAL_KEYFRAMES')
    def test_looped_independent_audio_refused(self):
        self.base['tracks'][1]['segments'][0]['source_timerange']['duration']=1000000;self.reject('NOT_1X')
    def test_unknown_track_refused(self):
        self.base['tracks'].append(dict(id='effect',type='effect',segments=[]));self.reject('UNSUPPORTED_NATIVE_TRACK')
    def test_unknown_auxiliary_animation_and_fade_refused(self):
        for category,row in [('material_animations',dict(id='aux',type='animation',animations=[{'id':'x'}])),('audio_fades',dict(id='aux',type='audio_fade',fade_in_duration=1000000))]:
            with self.subTest(category=category):
                base=deepcopy(self.base);self.base['materials'][category]=[row];self.base['tracks'][0]['segments'][0]['extra_material_refs']=['aux'];self.reject();self.base=base
    def test_duplicate_segment_ids_refused(self):
        self.base['tracks'][1]['segments'][0]['id']='v1';self.reject('DUPLICATE_NATIVE_SEGMENT')
    def test_duplicate_material_ids_refused(self):
        self.base['materials']['audios'][0]['id']='mv';self.reject('DUPLICATE_NATIVE_MATERIAL')
    def test_empty_rows_refused(self):
        self.plan['segments']=[];self.reject('SOURCE_BOUND')
    def test_duplicate_track_id_refused(self):
        self.base['tracks'][1]['id']='tv';self.reject()
    def test_static_rotation_is_checked_after_native_save(self):
        candidate,_=self.build();candidate['tracks'][0]['segments'][0]['clip']={'rotation':15.0}
        saved=deepcopy(candidate);saved['tracks'][0]['segments'][0]['clip']['rotation']=0
        self.assertTrue(NATIVE.projection(candidate)!=NATIVE.projection(saved),'rotation change must affect saved projection')
    def test_static_opacity_is_checked_after_native_save(self):
        candidate,_=self.build();candidate['tracks'][0]['segments'][0]['clip']={'alpha':0.25}
        saved=deepcopy(candidate);saved['tracks'][0]['segments'][0]['clip']['alpha']=1
        self.assertTrue(NATIVE.projection(candidate)!=NATIVE.projection(saved),'opacity change must affect saved projection')
    def test_uniform_scale_is_checked_after_native_save(self):
        candidate,_=self.build();candidate['tracks'][0]['segments'][0]['uniform_scale']={'on':True,'value':0.5}
        saved=deepcopy(candidate);saved['tracks'][0]['segments'][0]['uniform_scale']['value']=1
        self.assertTrue(NATIVE.projection(candidate)!=NATIVE.projection(saved),'uniform scale change must affect saved projection')
    def test_sixty_fps_retained_cuts_have_bounded_rounding_and_no_audio_escape(self):
        self.base['fps']=60;self.plan['fps']='60'
        self.base['tracks']=self.base['tracks'][:2]
        # 1/60-second grid values are deliberately not exact integer fractions.
        self.plan['segments']=[dict(id='one',source_id='A',native_segment_id='v1',source_in_us=1016667,source_out_us=1033333,reason='frame one'),dict(id='two',source_id='A',native_segment_id='v1',source_in_us=2016667,source_out_us=2066667,reason='later three frames')]
        candidate,mapping=self.build()
        self.assertEqual(candidate['duration'],66667)
        self.assertEqual([r['native_rounding_delta_us'] for r in mapping['segments']],[1,0])
        for track in candidate['tracks']:
            for segment in track['segments']:
                target=segment['target_timerange']
                self.assertLessEqual(target['start']+target['duration'],candidate['duration'])
                source=segment.get('source_timerange')
                if source:self.assertLessEqual(abs(source['duration']-target['duration']),1)
    def test_native_text_render_index_preserved_and_checked(self):
        self.base['tracks'][2]['segments'][0]['render_index']=14000
        candidate,_=self.build()
        self.assertEqual(candidate['tracks'][2]['segments'][0]['render_index'],14000)
        saved=deepcopy(candidate);saved['tracks'][2]['segments'][0]['render_index']=14001
        self.assertTrue(NATIVE.projection(candidate)!=NATIVE.projection(saved),'text render order must be checked')
    def test_zero_default_ai_beats_preserved(self):
        beat=dict(id='beat-default',type='beats',ai_beats={'beats':[],'offset':0,'enabled':False})
        self.base['materials']['beats']=[beat]
        self.base['tracks'][1]['segments'][0]['extra_material_refs']=['beat-default']
        candidate,_=self.build()
        self.assertEqual(candidate['materials']['beats'],[beat])
        self.assertEqual([s['extra_material_refs'] for s in candidate['tracks'][1]['segments']],[['beat-default'],['beat-default']])
    def test_active_ai_beats_refused(self):
        self.base['tracks'][1]['segments'][0]['extra_material_refs']=['beat-active']
        for active_value in ({'beats':[250000]}, {'enabled':True}, {'offset':1}, [0,1]):
            with self.subTest(value=active_value):
                self.base['materials']['beats']=[dict(id='beat-active',type='beats',ai_beats=active_value)]
                self.reject('ACTIVE_BEATS')
    def test_unknown_beats_temporal_field_refused(self):
        self.base['materials']['beats']=[dict(id='beat-default',type='beats',ai_beats={},unknown_beats_path='not-adapted')]
        self.base['tracks'][1]['segments'][0]['extra_material_refs']=['beat-default']
        self.reject('AUXILIARY_EFFECT')
    def test_identical_same_category_native_material_duplicates_accepted(self):
        candidate,_=self.build();saved=deepcopy(candidate)
        for category in ('videos','audios','texts'):
            saved['materials'][category].append(deepcopy(saved['materials'][category][0]))
        self.assertEqual(NATIVE.projection(candidate),NATIVE.projection(saved))
    def test_material_duplicate_different_value_or_category_refused(self):
        for cross_category in (False,True):
            with self.subTest(cross_category=cross_category):
                base=deepcopy(self.base)
                original=deepcopy(self.base['materials']['videos'][0])
                if cross_category:self.base['materials']['audios'].append(original)
                else:
                    original['duration']+=1;self.base['materials']['videos'].append(original)
                self.reject('DUPLICATE_NATIVE_MATERIAL');self.base=base
    def test_only_default_sound_channel_type_is_normalized(self):
        self.base['materials']['sound_channel_mappings']=[dict(id='channel',type='',audio_channel_mapping=0,is_config_open=False)]
        self.base['tracks'][1]['segments'][0]['extra_material_refs']=['channel']
        candidate,_=self.build();saved=deepcopy(candidate)
        saved['materials']['sound_channel_mappings'][0]['type']='none'
        self.assertEqual(NATIVE.projection(candidate),NATIVE.projection(saved))
        saved['materials']['sound_channel_mappings'][0]['type']='stereo_custom'
        self.assertTrue(NATIVE.projection(candidate)!=NATIVE.projection(saved),'active channel type must not be normalized away')

class RoughcutHandoffContractTests(unittest.TestCase):
    """Pure adapter-to-existing-contract checks; no GUI/save claim is created."""
    setUp=NativeRoughcutTests.setUp
    tearDown=NativeRoughcutTests.tearDown
    build=NativeRoughcutTests.build
    @classmethod
    def setUpClass(cls):
        spec=importlib.util.spec_from_file_location('native_roughcut_handoff_contract',MODULE.with_name('sound_handoff.py'))
        cls.contract=importlib.util.module_from_spec(spec);spec.loader.exec_module(cls.contract)
    def handoff_fixture(self):
        candidate,raw_mapping=self.build()
        mode='native_us_rounding_v1'
        adapted_plan=deepcopy(self.plan);adapted_plan['mapping_mode']=mode;adapted_plan['segments']=deepcopy(raw_mapping['segments'])
        mapping=dict(deepcopy(raw_mapping),mapping_mode=mode,for_write=True,pending_questions=[])
        native_file={'path':'/synthetic-copy/draft_content.json','sha256':'a'*64}
        saved=dict(project_id='p',episode=1,timeline_id=candidate['id'],timeline_name=self.plan['target_timeline_name'],picture_version=self.plan['picture_version'],duration_us=candidate['duration'],fps='25',draft_root='/synthetic-copy',kind='saved_picture_snapshot',status='SAVED_READBACK',review_method='synthetic contract test only; no actual editor evidence',mapping_mode=mode,native_files=[native_file],native_readback_source=deepcopy(native_file),segments=deepcopy(mapping['segments']))
        values={'inventory':deepcopy(self.inventory),'roughcut_plan':adapted_plan,'native_readback':candidate}
        references={k:{'path':'/synthetic-work/'+k+'.json','sha256':NATIVE.content_hash(v)} for k,v in values.items()}
        mapping.update(inventory_sha256=references['inventory']['sha256'],plan_sha256=references['roughcut_plan']['sha256'])
        references.update(mapping={'path':'/synthetic-work/mapping.json','sha256':NATIVE.content_hash(mapping)},saved_picture={'path':'/synthetic-work/saved.json','sha256':NATIVE.content_hash(saved)})
        return mapping,saved,values['inventory'],adapted_plan,references,candidate
    def test_adapted_native_mapping_passes_existing_v2_handoff_contract(self):
        values=self.handoff_fixture();before=deepcopy(values)
        result=self.contract.build(*values[:5],native_readback=values[5])
        self.assertEqual(result['schema_version'],2);self.assertEqual(result['duration_us'],3000000)
        self.assertEqual(result['picture_version'],'independent-v1');self.assertEqual(values,before)
    def test_raw_backend_mapping_cannot_masquerade_as_saved_handoff(self):
        values=list(self.handoff_fixture());_,values[0]=self.build()
        with self.assertRaises(ValueError):self.contract.build(*values[:5],native_readback=values[5])
    def test_old_template_plan_cannot_be_substituted_for_adapted_plan(self):
        values=list(self.handoff_fixture());values[3]=deepcopy(self.plan)
        with self.assertRaises(ValueError):self.contract.build(*values[:5],native_readback=values[5])
    def test_saved_handoff_refuses_mismatched_native_source_in(self):
        values=list(self.handoff_fixture());values[5]['tracks'][0]['segments'][0]['source_timerange']['start']+=40000
        with self.assertRaisesRegex(ValueError,'PROJECTION_MISMATCH'):self.contract.build(*values[:5],native_readback=values[5])
    def test_identical_repeated_speed_materials_pass_real_readback_contract(self):
        self.base['materials']['speeds']=[dict(id='speed',type='speed',speed=1)]
        for segment in self.base['tracks'][0]['segments']:segment['extra_material_refs']=['speed']
        values=list(self.handoff_fixture())
        values[5]['materials']['speeds'].append(deepcopy(values[5]['materials']['speeds'][0]))
        result=self.contract.build(*values[:5],native_readback=values[5])
        self.assertEqual(result['schema_version'],2)
    def test_conflicting_repeated_speed_materials_refused_by_contract(self):
        self.base['materials']['speeds']=[dict(id='speed',type='speed',speed=1)]
        for segment in self.base['tracks'][0]['segments']:segment['extra_material_refs']=['speed']
        values=list(self.handoff_fixture());values[5]['materials']['speeds'].append(dict(id='speed',type='speed',speed=2))
        with self.assertRaisesRegex(ValueError,'NATIVE_SPEED_INVALID'):self.contract.build(*values[:5],native_readback=values[5])

class RoughcutTransactionBindingTests(unittest.TestCase):
    """Actual storage/copy checks with plaintext synthetic docs and no vendor DLL."""
    def setUp(self):
        sys.path.insert(0,str(PACKAGE/'runtime/jy-batch-sound/v1'))
        from jybatch import storage,engine,codec,copy_scope
        self.storage,self.engine,self.codec=storage,engine,codec
        testwork=Path(os.environ.get('JY_TEST_WORK',os.environ.get('PORTABLE_QA_ROOT', PACKAGE.parent/'jy-roughcut-test-work')))
        testwork.mkdir(parents=True,exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(prefix='binding_',dir=testwork)
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        sys.path.insert(0,str(MODULE.parent))
        self.source,self.target=self.root/'drafts/source',self.root/'drafts/copy'
        (self.source/'Timelines/timeline-1').mkdir(parents=True)
        self.doc,inventory,validplan=fixture(self.root)
        self.doc['id']='timeline-1'
        for rel,value in [('draft_content.json',self.doc),('template-2.tmp',self.doc),('draft_meta_info.json',{'draft_id':'d','tm_duration':self.doc['duration']}),('Timelines/timeline-1/draft_content.json',self.doc),('Timelines/timeline-1/template-2.tmp',self.doc),('Timelines/timeline-2/draft_content.json',dict(self.doc,id='timeline-2')),('Timelines/project.json',{'id':'p','main_timeline_id':'timeline-1','timelines':[{'id':'timeline-1','name':'Test'},{'id':'timeline-2','name':'Other'}]})]:storage.save(self.source/rel,value)
        shutil.copytree(self.source,self.target)
        helper,_,_=copy_scope._load_helper(); current=helper.inspect(self.source,self.target)
        self.source_hashes=storage.scan(self.source)
        evidence=self.root/'evidence';evidence.mkdir()
        before=evidence/'before.json';storage.save(before,{'schema':1,'stage':'SOURCE_BEFORE_COPY',**{k:current[k] for k in copy_scope._BASELINE_KEYS}})
        report=evidence/'report.json';storage.save(report,{'schema':1,'stage':'COPY_CHECK',**current,'source_before_report':str(before),'source_before_sha256':storage.digest(before)})
        lineage=evidence/'lineage.json';storage.save(lineage,{'kind':'native_copy_confirmation','method':'jianying_home_copy','source_root':str(self.source),'target_root':str(self.target),'source':'synthetic test only','user_quote':'synthetic copy confirmation'})
        self.planfile,self.runtimefile,self.requestfile,self.invfile=[evidence/(n+'.json') for n in ('plan','runtime','request','inventory')]
        self.plan=dict(validplan,project={'id':'p','draft_root':str(self.target),'timeline_id':'timeline-1','timeline_name':'Test','episode':1,'metadata_identity':{'draft_id':'d'}},episode=1,speech_review={'status':'reviewed_no_speech','reason':'synthetic structure fixture; no speech claimed'})
        runtime={'native_layout_profile':'jianying_11_7_current4','copy_scope':{'kind':'native_registered_copy_v1','lineage_confirmed':True,'copy_report':{'path':str(report),'sha256':storage.digest(report)},'lineage_evidence':{'path':str(lineage),'sha256':storage.digest(lineage)}}}
        request={'kind':'roughcut_copy_request','project_id':'p','timeline_id':'timeline-1','draft_root':str(self.target),'authorized_actions':['prepare','commit','verify','recover'],'editor_state':'closed','source':'synthetic fixture','user_quote':'synthetic compatibility check only'}
        for path,value in [(self.planfile,self.plan),(self.runtimefile,runtime),(self.requestfile,request),(self.invfile,inventory)]:storage.save(path,value)
        self.env={'storage':storage,'engine':engine,'codec':codec}
        self.addCleanup(patch.stopall)
        patch.object(NATIVE,'environment',return_value=self.env).start()
        patch.object(codec,'component_inputs',return_value={}).start()
    def prepare(self):
        run=self.root/'reviewed-run'
        NATIVE.prepare(self.planfile,self.runtimefile,self.invfile,self.requestfile,run)
        return run
    def assert_source_unchanged(self):
        self.assertEqual(self.storage.scan(self.source),self.source_hashes)
    def test_inputs_supply_timeline_identity_without_eager_missing_episode(self):
        NATIVE.inputs(self.planfile,self.runtimefile,self.invfile,self.requestfile,'commit')
    def test_empty_mirror_list_and_arbitrary_mapping_cannot_be_committed(self):
        # Give the shared identity function an episode only to isolate this
        # binding regression from the independent missing-episode regression.
        check_identity=self.engine.check_episode_identity
        with patch.object(self.engine,'check_episode_identity',side_effect=lambda root,ep:check_identity(root,dict(ep,episode=1))):
            *_,references=NATIVE.inputs(self.planfile,self.runtimefile,self.invfile,self.requestfile,'commit')
            run=self.root/'separate-run';run.mkdir()
            self.storage.save(run/'candidate.json',self.doc)
            payload=self.root/'unrelated-candidate.json';self.storage.save(payload,{'not':'a native roughcut candidate'})
            self.storage.stage(self.target,{'unrelated.json':payload},run/'transaction',binding='arbitrary-binding',inputs=references)
            self.storage.save(run/'prepared.json',{'kind':'native_roughcut_copy_v1','binding':'arbitrary-binding','plan':str(self.planfile),'runtime':str(self.runtimefile),'inventory':str(self.invfile),'request':str(self.requestfile),'root':str(self.target),'timeline_files':[],'picture_version':'v1'})
            with self.assertRaises((ValueError,RuntimeError)):NATIVE.commit(run)
            self.assertFalse((self.target/'unrelated.json').exists())
            self.assertEqual(self.storage.scan(self.source),self.source_hashes)
    def test_actual_prepare_commit_readback_keeps_source_and_mapped_tracks(self):
        run=self.prepare(); result=NATIVE.commit(run)
        self.assertEqual(result['status'],'BACKGROUND_ROUGHCUT_COPY_READBACK_PASS')
        self.assertEqual(result['duration_us'],3000000)
        self.assertEqual(self.storage.load(self.target/'draft_content.json')['duration'],3000000)
        self.assertEqual(self.storage.load(self.target/'draft_meta_info.json')['tm_duration'],3000000)
        self.assert_source_unchanged()
    def test_plan_change_after_prepare_cannot_be_committed(self):
        run=self.prepare(); before=self.storage.scan(self.target)
        self.plan['segments'][0]['reason']='changed after review';self.storage.save(self.planfile,self.plan)
        with self.assertRaises((ValueError,RuntimeError)):NATIVE.commit(run)
        self.assertEqual(self.storage.scan(self.target),before);self.assert_source_unchanged()
    def test_candidate_change_after_prepare_cannot_be_committed(self):
        run=self.prepare();before=self.storage.scan(self.target)
        candidate=self.storage.load(run/'candidate.json');candidate['duration']+=40000;self.storage.save(run/'candidate.json',candidate)
        with self.assertRaises((ValueError,RuntimeError)):NATIVE.commit(run)
        self.assertEqual(self.storage.scan(self.target),before);self.assert_source_unchanged()
    def test_prepared_empty_mirrors_cannot_skip_native_verification(self):
        run=self.prepare();before=self.storage.scan(self.target)
        prepared=self.storage.load(run/'prepared.json');prepared['timeline_files']=[];self.storage.save(run/'prepared.json',prepared)
        with self.assertRaises((ValueError,RuntimeError)):NATIVE.commit(run)
        self.assertEqual(self.storage.scan(self.target),before);self.assert_source_unchanged()
    def test_additional_staged_file_cannot_expand_reviewed_scope(self):
        run=self.prepare();before=self.storage.scan(self.target)
        self.storage.save(run/'transaction/staged/unrelated.json',{'unexpected':True})
        tx=self.storage.load(run/'transaction/transaction.json');tx['files']['unrelated.json']=self.storage.digest(run/'transaction/staged/unrelated.json');self.storage.save(run/'transaction/transaction.json',tx)
        with self.assertRaises((ValueError,RuntimeError)):NATIVE.commit(run)
        self.assertEqual(self.storage.scan(self.target),before);self.assert_source_unchanged()
    def test_external_source_change_after_prepare_cannot_be_committed(self):
        run=self.prepare();before=self.storage.scan(self.target)
        (self.root/'synthetic.marker').write_bytes(b'changed external media marker')
        with self.assertRaises((ValueError,RuntimeError)):NATIVE.commit(run)
        self.assertEqual(self.storage.scan(self.target),before);self.assert_source_unchanged()
    def test_concurrent_target_change_is_preserved(self):
        run=self.prepare();concurrent=self.target/'unrelated-user-edit.json';concurrent.write_bytes(b'USER CHANGE')
        with self.assertRaises((ValueError,RuntimeError)):NATIVE.commit(run)
        self.assertEqual(concurrent.read_bytes(),b'USER CHANGE');self.assert_source_unchanged()
    def interrupted(self,run):
        class Crash(BaseException):pass
        prepared=self.storage.load(run/'prepared.json')
        def fault(phase,number,target):
            if phase=='after_replace':raise Crash()
        with self.assertRaises(Crash):self.storage.commit(run/'transaction',binding=prepared['binding'],fault=fault)
        tx=self.storage.load(run/'transaction/transaction.json')
        self.assertEqual(tx['status'],'COMMITTING')
        return tx
    def recover(self,run):
        spec=importlib.util.spec_from_file_location('roughcut_transaction_test',MODULE.with_name('transaction.py'))
        entry=importlib.util.module_from_spec(spec);spec.loader.exec_module(entry);entry.native=NATIVE
        with redirect_stdout(io.StringIO()):entry.main(['recover','--work',str(run)])
        return self.storage.load(run/'transaction/transaction.json')
    def test_crash_recovery_restores_only_the_test_copy(self):
        run=self.prepare();before=self.storage.scan(self.target);self.interrupted(run)
        tx=self.recover(run)
        self.assertEqual(tx['status'],'ROLLED_BACK');self.assertTrue(tx['full_baseline_restored'])
        self.assertEqual(self.storage.scan(self.target),before);self.assert_source_unchanged()
    def test_recovery_preserves_changed_owned_target(self):
        run=self.prepare();tx=self.interrupted(run)
        changed=self.target/tx['intent'];changed.write_bytes(b'CONCURRENT USER CHANGE')
        recovered=self.recover(run)
        self.assertEqual(recovered['status'],'ROLLBACK_CONFLICT')
        self.assertEqual(changed.read_bytes(),b'CONCURRENT USER CHANGE');self.assert_source_unchanged()
    def test_recovery_uses_frozen_plan_after_creative_input_changes(self):
        run=self.prepare();before=self.storage.scan(self.target);self.interrupted(run)
        self.plan['segments'][0]['reason']='new creative plan after interrupted commit';self.storage.save(self.planfile,self.plan)
        new_plan_sha=self.storage.digest(self.planfile)
        tx=self.recover(run)
        self.assertEqual(tx['status'],'ROLLED_BACK');self.assertEqual(self.storage.scan(self.target),before)
        self.assertEqual(self.storage.digest(self.planfile),new_plan_sha);self.assert_source_unchanged()
    def test_saved_projection_allows_target_history_without_claiming_gui_verified(self):
        run=self.prepare();NATIVE.commit(run)
        self.storage.save(self.target/'Timelines/timeline-1/draft_content.json.bak',self.doc)
        result=NATIVE.verify(run,native_saved=True)
        self.assertEqual(result['status'],'NATIVE_SAVED_PROJECTION_PASS')
        self.assertFalse(result['native_editor_open_verified_by_tool']);self.assert_source_unchanged()
    def test_saved_projection_refuses_wrong_metadata_duration(self):
        run=self.prepare();NATIVE.commit(run)
        metadata=self.storage.load(self.target/'draft_meta_info.json');metadata['tm_duration']+=40000;self.storage.save(self.target/'draft_meta_info.json',metadata)
        with self.assertRaisesRegex(ValueError,'METADATA'):NATIVE.verify(run,native_saved=True)
        self.assert_source_unchanged()
    def test_saved_projection_refuses_other_timeline_change(self):
        run=self.prepare();NATIVE.commit(run)
        other=self.target/'Timelines/timeline-2/draft_content.json';self.storage.save(other,dict(self.doc,id='timeline-2',duration=999999))
        with self.assertRaisesRegex(ValueError,'UNRELATED_TIMELINE'):NATIVE.verify(run,native_saved=True)
        self.assert_source_unchanged()
    def test_saved_projection_refuses_primary_material_change(self):
        run=self.prepare();NATIVE.commit(run)
        prepared=self.storage.load(run/'prepared.json')
        for relative in prepared['timeline_files']:
            document=self.storage.load(self.target/relative);document['materials']['videos'][0]['path']='D:/wrong-marker';self.storage.save(self.target/relative,document)
        with self.assertRaisesRegex(ValueError,'SOURCE_TARGET_OR_CONTROL'):NATIVE.verify(run,native_saved=True)
        self.assert_source_unchanged()
    def test_export_handoff_binds_saved_native_contract_and_preserves_original_inputs(self):
        run=self.prepare();NATIVE.commit(run)
        original_hashes={p:self.storage.digest(p) for p in (self.planfile,self.invfile,self.runtimefile,self.requestfile)}
        output=self.root/'new-handoff'
        result=NATIVE.export_handoff(run,1,output)
        self.assertEqual(result['status'],'HANDOFF_READY_NOT_MEDIA_APPROVAL')
        handoff=self.storage.load(result['output'])
        self.assertEqual(handoff['schema_version'],2);self.assertEqual(handoff['episode'],1)
        self.assertEqual(handoff['duration_us'],3000000)
        for key in ('mapping','saved_picture','inventory','roughcut_plan','native_readback'):
            self.assertEqual(self.storage.digest(handoff[key]['path']),handoff[key]['sha256'])
        saved=self.storage.load(handoff['saved_picture']['path'])
        for reference in saved['native_files']:
            self.assertEqual(self.storage.digest(reference['path']),reference['sha256'])
        mapping=self.storage.load(handoff['mapping']['path']);plan=self.storage.load(handoff['roughcut_plan']['path'])
        self.assertTrue(mapping['for_write']);self.assertEqual(mapping['plan_sha256'],handoff['roughcut_plan']['sha256'])
        self.assertEqual(plan['segments'],mapping['segments'])
        contract_spec=importlib.util.spec_from_file_location('export_contract_check',MODULE.with_name('sound_handoff.py'))
        contract=importlib.util.module_from_spec(contract_spec);contract_spec.loader.exec_module(contract)
        rebuilt=contract.build(mapping,saved,self.storage.load(handoff['inventory']['path']),plan,{k:handoff[k] for k in ('mapping','saved_picture','inventory','roughcut_plan','native_readback')},native_readback=self.storage.load(handoff['native_readback']['path']))
        self.assertEqual(rebuilt,handoff)
        self.assertEqual({p:self.storage.digest(p) for p in original_hashes},original_hashes)
        self.assert_source_unchanged()
    def test_export_requires_positive_integer_episode(self):
        run=self.prepare();NATIVE.commit(run)
        for value in (None,0,-1,True,'1',1.0):
            with self.subTest(value=value),self.assertRaisesRegex(ValueError,'EPISODE_REQUIRED'):
                NATIVE.export_handoff(run,value,self.root/'invalid-handoff')
        self.assertFalse((self.root/'invalid-handoff').exists());self.assert_source_unchanged()
    def test_export_cannot_write_into_either_draft_or_package(self):
        run=self.prepare();NATIVE.commit(run)
        for output in (self.target/'forbidden-handoff',self.source/'forbidden-handoff',PACKAGE/'must-not-create-independent-test-handoff'):
            with self.subTest(output=str(output)),self.assertRaises((ValueError,RuntimeError)):
                NATIVE.export_handoff(run,1,output)
            self.assertFalse(output.exists())
        self.assert_source_unchanged()
    def test_export_existing_output_preserved(self):
        run=self.prepare();NATIVE.commit(run)
        output=self.root/'existing-handoff';output.mkdir();(output/'user.txt').write_bytes(b'KEEP USER FILE')
        with self.assertRaisesRegex(ValueError,'NEW_EXTERNAL_HANDOFF'):NATIVE.export_handoff(run,1,output)
        self.assertEqual((output/'user.txt').read_bytes(),b'KEEP USER FILE');self.assert_source_unchanged()
    def test_export_requires_a_committed_saved_picture(self):
        run=self.prepare();output=self.root/'premature-handoff'
        with self.assertRaisesRegex(ValueError,'COMMITTED'):NATIVE.export_handoff(run,1,output)
        self.assertFalse(output.exists());self.assert_source_unchanged()
    def test_export_rejects_plan_change_after_saved_verification(self):
        run=self.prepare();NATIVE.commit(run);output=self.root/'racing-handoff'
        real_verify=NATIVE.verify
        def change_after_verify(*args,**kwargs):
            result=real_verify(*args,**kwargs)
            plan=self.storage.load(self.planfile);plan['picture_version']='changed-after-saved-verify';self.storage.save(self.planfile,plan)
            return result
        with patch.object(NATIVE,'verify',side_effect=change_after_verify):
            with self.assertRaises((ValueError,RuntimeError)):NATIVE.export_handoff(run,1,output)
        self.assertFalse((output/'handoff.json').exists())
        self.assertEqual(self.storage.load(self.planfile)['picture_version'],'changed-after-saved-verify')
        self.assert_source_unchanged()
    def reassigned_metadata(self):
        metadata=self.storage.load(self.target/'draft_meta_info.json')
        metadata.update(draft_id='C705755B-5FB3-4AC8-896B-4981E54991B3',draft_fold_path=str(self.target),draft_name=self.target.name)
        return metadata
    def test_native_saved_accepts_reassigned_metadata_only_for_confirmed_copy(self):
        run=self.prepare();NATIVE.commit(run)
        metadata=self.reassigned_metadata();self.storage.save(self.target/'draft_meta_info.json',metadata)
        result=NATIVE.verify(run,native_saved=True)
        self.assertEqual(result['status'],'NATIVE_SAVED_PROJECTION_PASS')
        self.assertEqual(self.storage.load(self.target/'draft_meta_info.json'),metadata)
        with self.assertRaises((ValueError,RuntimeError)):NATIVE.verify(run,native_saved=False)
        self.assert_source_unchanged()
    def test_reassigned_metadata_id_requires_nonzero_uuid_string(self):
        run=self.prepare();NATIVE.commit(run)
        for value in (None,True,42,[],{},'', 'not-a-uuid','00000000-0000-0000-0000-000000000000'):
            with self.subTest(value=value):
                metadata=self.reassigned_metadata();metadata['draft_id']=value;self.storage.save(self.target/'draft_meta_info.json',metadata)
                with self.assertRaises((ValueError,RuntimeError)):NATIVE.verify(run,native_saved=True)
        self.assert_source_unchanged()
    def test_reassigned_metadata_path_must_match_physical_copy_root(self):
        run=self.prepare();NATIVE.commit(run)
        for value in (str(self.source),str(self.target/'other'), 'relative/copy',None,42):
            with self.subTest(value=value):
                metadata=self.reassigned_metadata();metadata['draft_fold_path']=value;self.storage.save(self.target/'draft_meta_info.json',metadata)
                with self.assertRaises((ValueError,RuntimeError)):NATIVE.verify(run,native_saved=True)
        self.assert_source_unchanged()
    def test_reassigned_metadata_name_must_match_target_directory(self):
        run=self.prepare();NATIVE.commit(run)
        for value in ('',self.source.name,None,42):
            with self.subTest(value=value):
                metadata=self.reassigned_metadata();metadata['draft_name']=value;self.storage.save(self.target/'draft_meta_info.json',metadata)
                with self.assertRaises((ValueError,RuntimeError)):NATIVE.verify(run,native_saved=True)
        self.assert_source_unchanged()
    def test_reassigned_metadata_duration_remains_strict_integer_microseconds(self):
        run=self.prepare();NATIVE.commit(run)
        for value in (3000001,3000000.0,'3000000',True,None,-1):
            with self.subTest(value=value):
                metadata=self.reassigned_metadata();metadata['tm_duration']=value;self.storage.save(self.target/'draft_meta_info.json',metadata)
                with self.assertRaises((ValueError,RuntimeError)):NATIVE.verify(run,native_saved=True)
        self.assert_source_unchanged()
    def test_metadata_identity_change_before_commit_still_refused(self):
        run=self.prepare();metadata=self.reassigned_metadata();self.storage.save(self.target/'draft_meta_info.json',metadata)
        before=self.storage.scan(self.target)
        with self.assertRaises((ValueError,RuntimeError)):NATIVE.commit(run)
        self.assertEqual(self.storage.scan(self.target),before);self.assert_source_unchanged()

    def test_export_refreshes_saved_copy_metadata_identity_without_changing_source_plan(self):
        run=self.prepare();NATIVE.commit(run)
        original=self.planfile.read_bytes()
        metadata=self.reassigned_metadata();self.storage.save(self.target/'draft_meta_info.json',metadata)
        output=self.root/'handoff-current-copy-id'
        result=NATIVE.export_handoff(run,1,output)
        self.assertEqual(result['status'],'HANDOFF_READY_NOT_MEDIA_APPROVAL')
        adapted=self.storage.load(output/'plan.json')
        self.assertEqual(adapted['project']['metadata_identity']['draft_id'],metadata['draft_id'])
        self.assertEqual(self.planfile.read_bytes(),original)
        saved=self.storage.load(output/'saved_picture.json')
        self.assertIn({'path':str(self.target/'draft_meta_info.json'),'sha256':self.storage.digest(self.target/'draft_meta_info.json')},saved['native_files'])
        self.assert_source_unchanged()

if __name__=='__main__':unittest.main()
