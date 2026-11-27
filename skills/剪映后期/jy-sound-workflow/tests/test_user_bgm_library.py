"""Real temporary audio/catalog evidence; no editor, network, license, or music claims."""
from copy import deepcopy
import csv
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
import wave

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'runtime/jy-batch-sound/v1'))
from jybatch import user_library as library, engine, storage

spec=importlib.util.spec_from_file_location('local_bgm_front',BASE/'scripts/sound_workflow.py')
workflow=importlib.util.module_from_spec(spec);spec.loader.exec_module(workflow)


class UserBgmLibraryTests(unittest.TestCase):
    def setUp(self):
        work=Path('D:/ai/chatgpt/CodexData/temp') if Path('D:/ai/chatgpt/CodexData').is_dir() else None
        if work:work.mkdir(exist_ok=True)
        self.temp=tempfile.TemporaryDirectory(prefix='user-bgm-test-',dir=work)
        self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name);self.root=self.home/'audio';self.root.mkdir()
        a=self.root/'01 分类/01 紧张/1 - One.wav';a.parent.mkdir(parents=True)
        b=self.root/'01 分类/02 神秘/1 - One.wav';b.parent.mkdir(parents=True)
        c=self.root/'01 分类/01 紧张/2 - Two.wav'
        for path,value in [(a,1),(c,2)]:
            with wave.open(str(path),'wb') as out:
                out.setnchannels(1);out.setsampwidth(2);out.setframerate(8000)
                out.writeframes(bytes([value,0])*80000)
        b.write_bytes(a.read_bytes())
        with (self.root/'情绪分类索引.csv').open('w',encoding='utf-8-sig',newline='') as stream:
            fields=['文件名','曲目ID','曲名','艺人','来源','主情绪目录','全部情绪','时长秒']
            writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
            for ident,title,provider in [('1','One','曲多多'),('2','Two','Artlist.io')]:
                writer.writerow(dict(zip(fields,[ident+' - '+title+'.wav',ident,title,'Synthetic Artist',provider,
                                                  '01 分类/01 紧张','紧张、神秘','10'])))
        self.indexpath=self.home/'index.json'
        self.index=library.scan(self.root,self.indexpath,library_id='synthetic',name='Synthetic test')
        self.request=self.home/'request.txt';self.request.write_text('Synthetic user-library instruction; test only',encoding='utf-8')
        self.config=self.home/'binding.json';library.bind(self.indexpath,self.request,self.config)
        self.binding=library.ref(self.config)
        self.tracks=library.query(self.config,emotion='紧张')['tracks']

    def package(self):
        return {'limitations':['Synthetic metadata test; no actual audition or license.'],
                'requirements':{'source_policy':'user_library','user_library_binding':self.binding,
                                'platform_targets':{'user_library':10}},'tracks':deepcopy(self.tracks),
                'pools':[{'pool_id':'tension','target':10,'members':[t['track_id'] for t in self.tracks],
                          'platform_shortfalls':{'user_library':8},'platform_search_status':{'user_library':'queried'}}]}

    def qualification(self, **change):
        track=self.tracks[0]
        licensepath=self.home/'license.txt';licensepath.write_text('Synthetic current-project license evidence; test only',encoding='utf-8')
        record={'kind':'music_qualification','source_policy':'user_library','project_id':'synthetic',
                'recording_sha256':track['recording_sha256'],'status':'eligible','no_watermark':True,
                'platform':track['original_provider'],'source_version':'synthetic','license_reference':'test-only',
                'license_evidence':library.ref(licensepath),'user_library_binding':self.binding,
                'library_track_id':track['track_id'],'relative_path':track['relative_path']}
        record.update(change)
        path=self.home/'qualification.json';library.save(path,record)
        asset={'path':track['local_file'],'sha256':track['recording_sha256'],'qualification':library.ref(path)}
        inputs={};result=engine.qualification(asset,'synthetic',inputs)
        return result,inputs

    def test_scan_merges_real_duplicate_bytes_and_keeps_emotions(self):
        self.assertEqual(self.index['summary']['audio_files'],3)
        self.assertEqual(self.index['summary']['unique_recordings'],2)
        self.assertEqual(self.index['summary']['duplicate_file_entries'],1)
        row=next(t for t in self.index['tracks'] if t['title']=='One')
        self.assertEqual(len(row['relative_paths']),2);self.assertEqual(row['moods'],['神秘','紧张'])
        self.assertEqual(row['duration_s'],10)
        self.assertEqual(row['actual_listening_status'],'NOT_LISTENED')

    def test_query_reports_shortfall_and_excludes_across_pools(self):
        result=library.query(self.config,emotion='紧张',exclude=[self.tracks[0]['work_identity']])
        self.assertEqual(len(result['tracks']),1);self.assertEqual(result['shortfall'],9)
        self.assertEqual(library.query(self.config,emotion='不存在')['shortfall'],10)

    def test_local_candidates_and_all_real_inputs_freeze(self):
        package=self.package();summary=workflow.candidate_bgm_policy(package)
        self.assertEqual(summary[0]['platform_counts'],{'user_library':2})
        audit={};workflow.bind_candidate_sources(package,audit)
        for path in (self.config,self.indexpath,self.request,Path(self.tracks[0]['local_file'])):
            self.assertIn(str(path.resolve()),audit)
        workflow.check_audited_inputs(audit)
        self.request.write_text('changed',encoding='utf-8')
        with self.assertRaises(workflow.WorkflowError):workflow.check_audited_inputs(audit)

    def test_local_cannot_silently_use_legacy_artlist_route(self):
        package=self.package();package.pop('requirements')
        with self.assertRaisesRegex(workflow.WorkflowError,'BGM_OFFICIAL_PROVIDER_REQUIRED'):
            workflow.candidate_bgm_policy(package)

    def test_replaced_audio_and_catalog_fail(self):
        Path(self.tracks[0]['local_file']).write_bytes(b'replaced audio')
        with self.assertRaisesRegex(workflow.WorkflowError,'USER_LIBRARY_AUDIO_CHANGED'):
            workflow.candidate_bgm_policy(self.package())
        self.indexpath.write_text('{}',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'USER_LIBRARY_REFERENCE_CHANGED'):
            library.load_binding(self.binding)

    def test_outside_and_cross_library_track_fail(self):
        for change,code in [({'relative_path':'../outside.wav'},'USER_LIBRARY_TRACK_BINDING_MISMATCH'),
                            ({'track_id':'userlib:unknown'},'USER_LIBRARY_TRACK_NOT_INDEXED'),
                            ({'duration_s':999},'USER_LIBRARY_TRACK_DURATION_MISMATCH'),
                            ({'artist':'invented'},'USER_LIBRARY_TRACK_METADATA_MISMATCH')]:
            package=self.package();package['tracks'][0].update(change)
            with self.subTest(change=change),self.assertRaisesRegex(workflow.WorkflowError,code):
                workflow.candidate_bgm_policy(package)
        for path in ['../outside.wav','C:/outside.wav','a\\b.wav','/absolute.wav','a:stream.wav']:
            with self.subTest(path=path),self.assertRaisesRegex(ValueError,'USER_LIBRARY_PATH_UNSAFE'):
                library.audio_path(self.root,path)

    def test_missing_binding_and_lowered_quota_fail(self):
        package=self.package();package['requirements'].pop('user_library_binding')
        with self.assertRaisesRegex(workflow.WorkflowError,'USER_LIBRARY_REFERENCE_INVALID'):
            workflow.candidate_bgm_policy(package)
        package=self.package();package['requirements']['target_per_pool']=2
        with self.assertRaisesRegex(workflow.WorkflowError,'BGM_REQUIREMENTS_QUOTA_INVALID'):
            workflow.candidate_bgm_policy(package)

    def test_same_work_and_recording_cannot_fill_slots(self):
        package=self.package();package['tracks'][1]=deepcopy(package['tracks'][0])
        with self.assertRaisesRegex(workflow.WorkflowError,'BGM_GLOBAL_WORK_DUPLICATED'):
            workflow.candidate_bgm_policy(package)

    def test_project_qualification_and_license_evidence_pin(self):
        result,inputs=self.qualification();self.assertIsNone(result)
        for path in (self.config,self.indexpath,self.request,self.home/'license.txt',Path(self.tracks[0]['local_file'])):
            self.assertIn(str(path.resolve()),inputs)
        result,_=self.qualification(project_id='another');self.assertIsInstance(result,str)
        result,_=self.qualification(no_watermark=False);self.assertIsInstance(result,str)
        result,_=self.qualification(status='pending');self.assertIsInstance(result,str)
        result,_=self.qualification(license_evidence=None);self.assertIsInstance(result,str)

    def test_qualified_source_must_match_library(self):
        with self.assertRaisesRegex(engine.BatchError,'USER_LIBRARY_QUALIFICATION_PROVIDER_MISMATCH'):
            self.qualification(platform='invented')

    def test_complete_local_handoff_joins_existing_transaction_freeze(self):
        tracks=deepcopy(self.tracks);ids=[t['track_id'] for t in tracks]
        package=self.package()
        package.update(schema_version=1,project='Synthetic',sources=[dict(library.ref(self.request),kind='script')],
          tracks=tracks,
          emotion_cues=[{'episode_id':'EP01','segment_id':'S1','event':'synthetic event',
                         'perspective':'synthetic view','music_judgment':'sustained synthetic pressure',
                         'default_pool_id':'tension','region_ids':['R1'],'evidence_path':str(self.request),
                         'evidence_method':'synthetic text only','timebase':'planned'}],
          music_regions=[{'region_id':'R1','episode_id':'EP01','kind':'music','timebase':'planned',
                          'pool_id':'tension','primary_track_id':ids[0],'backup_track_id':ids[1],
                          'start_s':0,'end_s':10,'planned_start_s':0,'planned_end_s':10,
                          'covered_segment_ids':['S1'],'audition_status':'NOT_LISTENED'}])
        package['pools'][0].update(name='Synthetic tension',shortfall=8,basis='Only two synthetic test recordings')
        packagepath=self.home/'package.json';library.save(packagepath,package)
        plan={'project':{'id':'synthetic'},'assets':[{'id':'a','sha256':tracks[0]['recording_sha256']}],
              'episodes':[{'episode':1,'timeline_id':'synthetic','cues':[{'role':'BGM','asset_id':'a'}]}]}
        selection={'kind':'bgm_selection','project_id':'synthetic','mode':'assistant_authorized',
                   'evidence':library.ref(self.request),'episodes':[{'episode':1,'track_ids':[ids[0]]}]}
        selectionpath=self.home/'selection.json';library.save(selectionpath,selection)
        handoff={'kind':'sound_bgm_handoff','stage':'sound_finecut','project_id':'synthetic',
                 'scope_episodes':[1],'candidate_project_name':'Synthetic',
                 'sound_plan_object_sha256':workflow.picture_contract()['object_sha'](plan),
                 'episode_bindings':[{'episode':1,'candidate_episode_id':'EP01'}],
                 'candidate_package':library.ref(packagepath),'selection':library.ref(selectionpath)}
        handoffpath=self.home/'handoff.json';library.save(handoffpath,handoff)
        inputs=workflow.bgm_inputs({'bgm_handoff':library.ref(handoffpath)},plan)
        storage.check_external_inputs({'inputs':inputs})
        self.assertIn(str(self.indexpath.resolve()),inputs)
        self.assertIn(str(Path(self.tracks[0]['local_file']).resolve()),inputs)
        self.indexpath.write_text('{}',encoding='utf-8')
        with self.assertRaises(storage.BatchError):storage.check_external_inputs({'inputs':inputs})

    def test_local_plan_must_use_selected_recording_even_with_artlist_qualification(self):
        choices=[{'episode':1,'track_ids':[self.tracks[0]['track_id']]}]
        plan={'project':{'id':'synthetic'},'assets':[{'id':'a','sha256':'f'*64,
               'qualification':{'source_policy':'artlist'}}],
              'episodes':[{'episode':1,'cues':[{'role':'BGM','asset_id':'a'}]}]}
        with self.assertRaisesRegex(workflow.WorkflowError,'BGM_USER_LIBRARY_PLAN_RECORDING_NOT_SELECTED'):
            workflow.user_library_plan_inputs(self.package(),choices,plan,{})
        plan['assets'][0]['sha256']=self.tracks[1]['recording_sha256']
        with self.assertRaisesRegex(workflow.WorkflowError,'BGM_USER_LIBRARY_PLAN_RECORDING_NOT_SELECTED'):
            workflow.user_library_plan_inputs(self.package(),choices,plan,{})
        plan['assets'][0]['sha256']=self.tracks[0]['recording_sha256']
        workflow.user_library_plan_inputs(self.package(),choices,plan,{})

    def test_existing_gain_only_requires_real_matching_reuse_proof(self):
        choices=[{'episode':1,'track_ids':[self.tracks[0]['track_id']]}]
        cue={'role':'BGM','asset_id':'a','selection_action':'gain_only','selection_reuse_reason':'same approved function'}
        plan={'project':{'id':'synthetic'},'assets':[{'id':'a','sha256':'f'*64}],
              'episodes':[{'episode':1,'cues':[cue]}]}
        with self.assertRaisesRegex(workflow.WorkflowError,'BGM_EXISTING_SELECTION_REUSE_UNVERIFIED'):
            workflow.user_library_plan_inputs(self.package(),choices,plan,{})
        path=self.home/'reuse.json';library.save(path,{'kind':'existing_bgm_selection','project_id':'synthetic',
          'recording_sha256':'f'*64,'selected_by':'user','source_reference':'test only','story_function':'test only'})
        cue['selection_reference']=library.ref(path);audit={}
        workflow.user_library_plan_inputs(self.package(),choices,plan,audit)
        self.assertIn(str(path.resolve()),audit)

    def test_empty_license_bytes_are_not_eligible(self):
        path=self.home/'empty-license.bin';path.write_bytes(b'')
        with self.assertRaisesRegex(engine.BatchError,'USER_LIBRARY_LICENSE_EVIDENCE_EMPTY'):
            self.qualification(license_evidence=library.ref(path))

    def test_metadata_source_change_is_not_silently_reused(self):
        with (self.root/'情绪分类索引.csv').open('a',encoding='utf-8') as stream:stream.write('changed')
        with self.assertRaisesRegex(ValueError,'USER_LIBRARY_REFERENCE_CHANGED'):
            library.load_binding(self.binding)

    def test_private_config_and_index_cannot_enter_skill(self):
        with self.assertRaisesRegex(ValueError,'USER_LIBRARY_PRIVATE_CONFIG_INSIDE_SKILL'):
            library.bind(self.indexpath,self.request,BASE/'must-not-create.json')
        with self.assertRaisesRegex(ValueError,'USER_LIBRARY_PRIVATE_INDEX_INSIDE_SKILL'):
            library.scan(self.root,BASE/'must-not-create.json',library_id='x',name='test')
        self.assertFalse((BASE/'must-not-create.json').exists())


if __name__=='__main__':unittest.main(verbosity=2)
