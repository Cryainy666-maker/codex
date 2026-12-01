"""Current package only: real validators/prepare/readback, synthetic in-memory I/O.

Native codecs, media probing, and unrelated render evidence use test doubles.
Separate cases execute the real vendor checker; no real draft/media is accessed.
"""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch, Mock
import fnmatch
import json
import runpy
import sys
import unittest

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'runtime/jy-batch-sound/v1'))
from jybatch import engine, native, rhythm
from jybatch.vendor import audio_schema_factory, check_sound_workflow as sound
SCOPED=runpy.run_path(str(BASE/'tests/test_scoped_regressions.py'),run_name='bgm_scope_memory')
UNIFIED=runpy.run_path(str(BASE/'tests/test_unified_entry.py'),run_name='bgm_scope_unified')


def episode():
    return {'episode':1,'timeline_id':'t','timeline_name':'1','fps':60,'duration_s':20,
      'picture_cuts':[{'id':'cut'+str(i),'frame':60*i} for i in range(1,4)],
      'picture_cut_review':'synthetic cut review','emotion_segments':[{'id':'e','emotion':'counterattack',
      'start_s':0,'end_s':5,'picture':'synthetic counterattack','reason':'synthetic reason'}],
      'emotion_review':'synthetic emotion review','sound_tasks':[],
      'cues':[{'id':'a','role':'BGM','kind':'BGM','start_s':0,'end_s':10,'source_in_s':0,
      'source_out_s':10,'recording_sha256':'a'*64,'base_gain_db':-10,'source_kind':'music'},
      {'id':'b','role':'BGM','kind':'BGM','start_s':10,'end_s':20,'source_in_s':0,
      'source_out_s':10,'recording_sha256':'b'*64,'base_gain_db':-10,'source_kind':'music'}]}


class ValidatorScopeTests(unittest.TestCase):
    def test_bgm_only_three_cuts_and_strong_emotion_need_no_new_effects(self):
        result=rhythm.inspect_episode(episode(),sound_edit_scope='bgm_only')
        self.assertEqual(result['errors'],[])
        self.assertFalse(result['new_effect_density_applicable'])

    def test_default_and_explicit_full_sound_still_require_cut_and_short(self):
        for kwargs in ({},{'sound_edit_scope':'full_sound'}):
            codes={x['code'] for x in rhythm.inspect_episode(episode(),**kwargs)['errors']}
            self.assertIn('THREE_CUT_GROUP_MISSING_TRANSITION',codes)
            self.assertIn('REQUIRED_EMOTION_FAST_SHORT_MISSING',codes)

    def test_only_bgm_does_not_hide_invalid_cut_or_emotion_data(self):
        for field,value,error in [('picture_cuts',[{'id':'bad','frame':-1}],'PICTURE_CUT_MANIFEST'),
                                 ('emotion_segments',[{'id':'bad'}],'EMOTION_SEGMENT_MANIFEST')]:
            ep=episode();ep[field]=value
            with self.assertRaisesRegex(engine.BatchError,error):
                rhythm.inspect_episode(ep,sound_edit_scope='bgm_only')

    def test_full_sound_two_transitions_still_require_density_short(self):
        ep=episode();ep['emotion_segments']=[]
        ep['cues'] += [{'id':'c1','role':'CUT','target_frame':60},{'id':'c3','role':'CUT','target_frame':180}]
        codes={x['code'] for x in rhythm.inspect_episode(ep)['errors']}
        self.assertIn('TWO_TRANSITIONS_MISSING_SHORT',codes)
        self.assertNotIn('TWO_TRANSITIONS_MISSING_SHORT',{x['code'] for x in rhythm.inspect_episode(ep,sound_edit_scope='bgm_only')['errors']})

    def inspect(self,scope=None,edit=lambda p:None,evidence=None):
        plan={'episodes':[episode()]}
        if scope is not None:plan['sound_edit_scope']=scope
        edit(plan)
        return sound.inspect(plan,evidence=evidence)

    def test_only_bgm_switch_does_not_require_sfx_full_sound_does(self):
        for scope in (None,'full_sound','bgm_only'):
            report=self.inspect(scope)
            codes={x['code'] for x in report['issues']}
            self.assertEqual('BGM_SWITCH_SFX_MISSING' in codes,scope!='bgm_only')
            self.assertIn('HANDOFFS_NOT_DESIGNED',codes)

    def test_bgm_only_keeps_identity_and_gain_checks(self):
        def edit(plan):
            cue=plan['episodes'][0]['cues'][1];cue.pop('recording_sha256');cue['base_gain_db']=5
        codes={x['code'] for x in self.inspect('bgm_only',edit)['issues']}
        self.assertIn('BGM_SWITCH_IDENTITY_UNVERIFIED',codes)
        self.assertIn('AUDIO_GAIN_OUT_OF_RANGE',codes)

    def test_bgm_only_keeps_cross_episode_length_check(self):
        def edit(plan):
            ep=plan['episodes'][0];ep['cues']=ep['cues'][:1];ep.pop('duration_s')
            nxt=deepcopy(ep);nxt['episode']=2;nxt['cues'][0].update(id='next',recording_sha256='b'*64)
            plan['episodes'].append(nxt)
        codes={x['code'] for x in self.inspect('bgm_only',edit)['issues']}
        self.assertIn('BGM_SWITCH_SFX_UNVERIFIED',codes)

    def test_bgm_only_invalid_declared_sfx_link_is_not_silently_ignored(self):
        report=self.inspect('bgm_only',evidence={'handoffs':[{'id':'a->b','sfx_cue_ids':None}]})
        self.assertIn('BGM_SWITCH_SFX_MISSING',{x['code'] for x in report['issues']})

    def test_checker_rejects_new_effect_cues_and_tasks_in_bgm_only(self):
        for edit,code in [(lambda p:p['episodes'][0]['cues'].append({'id':'s','kind':'SFX','role':'CUT'}),'BGM_ONLY_NON_BGM_CUE'),
                          (lambda p:p['episodes'][0]['sound_tasks'].append({'decision':'add','kind':'SHORT'}),'BGM_ONLY_NON_BGM_TASK')]:
            with self.assertRaisesRegex(ValueError,code):self.inspect('bgm_only',edit)

    def test_saved_trimmed_music_rejects_clip_relative_fade_keyframes(self):
        # Both fades converge at the same two timeline positions despite different source trims.
        specs = (
            ('a', 10_000_000, 0, 34_000_000, 0, 1_500_000),
            ('b', 24_000_000, 32_500_000, 26_000_000, 1_500_000, 0),
        )
        snapshot = {'tracks': [], 'materials': {'audios': []}}
        cues = []
        for cue_id, source, target, length, fade_in, fade_out in specs:
            bundle = audio_schema_factory.build_audio_bundle(
                source_path=fr'C:\fixture\{cue_id}.wav', full_duration_us=100_000_000,
                duration_us=length, target_start_us=target, source_offset_us=source,
                gain_db=-18, fade_in_us=fade_in, fade_out_us=fade_out, source_sha256=cue_id*64,
                recording_identity=cue_id, cue_id=cue_id, current_project='synthetic trim review',
            )
            segment = bundle['track']['segments'][0]
            self.assertEqual(segment.pop('volume'),1.0)  # Default field can be elided by native save.
            snapshot['tracks'].append(bundle['track'])
            snapshot['materials']['audios'].extend(bundle['materials']['audios'])
            cues.append({'id':cue_id,'kind':'BGM','role':'BGM','origin':'assistant','layer':'main_bed',
                        'start_s':target/1e6,'end_s':(target+length)/1e6,'base_gain_db':-18,
                        'kf_fade_in_s':fade_in/1e6,'kf_fade_out_s':fade_out/1e6,
                        'native_segment_id':segment['id'],'recording_sha256':cue_id*64})
        plan = {'episodes':[{'episode':1,'duration_s':58.5,'cues':cues}]}
        with TemporaryDirectory() as output:
            path = Path(output)/'EP1.json'

            def issues(document):
                path.write_text(json.dumps(document),encoding='utf-8')
                report = sound.inspect(plan,native_snapshots_dir=output)
                return [item for item in report['issues'] if item['code']=='BGM_KEYFRAMES_NOT_FADE_ONLY']

            self.assertEqual(issues(snapshot), [])
            for i,(cue_id,source,*_) in enumerate(specs):
                wrong = deepcopy(snapshot)
                for point in wrong['tracks'][i]['segments'][0]['common_keyframes'][0]['keyframe_list']:
                    point['time_offset'] -= source
                found = issues(wrong)
                self.assertEqual([item['cue_id'] for row in found for item in row['items']], [cue_id])

    def test_invalid_scope_fails_closed_in_each_checker(self):
        for value in [None,True,[],{},'','BGM','bgm-only']:
            with self.subTest(value=value):
                with self.assertRaisesRegex(engine.BatchError,'SOUND_EDIT_SCOPE_INVALID'):
                    engine.sound_scope_inputs({'sound_edit_scope':value})
                with self.assertRaisesRegex(engine.BatchError,'SOUND_EDIT_SCOPE_INVALID'):
                    rhythm.inspect_episode(episode(),sound_edit_scope=value)
                with self.assertRaisesRegex(ValueError,'SOUND_EDIT_SCOPE_INVALID'):
                    sound.inspect({'sound_edit_scope':value,'episodes':[]})


class SourceScopeTests(SCOPED['ScopedCase']):
    def setUp(self):
        super().setUp();self.source=self.home/'request.txt';self.fs.put(self.source,'Synthetic user: BGM only, no effects')
        self.plan={'sound_edit_scope':'bgm_only','sound_edit_scope_source':self.fs.reference(self.source),
                   'assets':[],'episodes':[episode()]}

    def test_bgm_scope_source_is_frozen(self):
        self.assertEqual(engine.sound_scope_inputs(self.plan),{str(self.source):self.fs.sha(self.source)})
        self.fs.put(self.source,'changed')
        with self.assertRaisesRegex(engine.BatchError,'SOUND_EDIT_SCOPE_SOURCE_CHANGED'):engine.sound_scope_inputs(self.plan)

    def test_source_digest_is_from_the_exact_bytes_checked(self):
        expected=self.fs.sha(self.source)
        self.fs.after_read=lambda path:self.fs.put(path,'changed after source read') if path==self.source else None
        inputs=engine.sound_scope_inputs(self.plan)
        self.fs.after_read=None
        self.assertEqual(inputs[str(self.source)],expected)
        self.assertNotEqual(inputs[str(self.source)],self.fs.sha(self.source))

    def test_missing_null_bad_type_or_hash_cannot_authorize_bgm_only(self):
        for value in [None,{}, {'path':str(self.source),'sha256':None},
                      {'path':str(self.source),'sha256':True}, {'path':str(self.source),'sha256':'wrong'}]:
            self.plan['sound_edit_scope_source']=value
            with self.assertRaisesRegex(engine.BatchError,'SOUND_EDIT_SCOPE_SOURCE_REQUIRED'):engine.sound_scope_inputs(self.plan)
        self.plan['sound_edit_scope_source']={'path':str(self.source),'sha256':'f'*64}
        with self.assertRaisesRegex(engine.BatchError,'SOUND_EDIT_SCOPE_SOURCE_CHANGED'):engine.sound_scope_inputs(self.plan)

    def test_empty_instruction_cannot_authorize_bgm_scope(self):
        self.fs.put(self.source,' ');self.plan['sound_edit_scope_source']=self.fs.reference(self.source)
        with self.assertRaisesRegex(engine.BatchError,'SOUND_EDIT_SCOPE_SOURCE_EMPTY'):engine.sound_scope_inputs(self.plan)

    def test_out_of_scope_cues_tasks_assets_rejected_before_asset_reads(self):
        mutations=[('BGM_ONLY_NON_BGM_CUE',lambda p:p['episodes'][0]['cues'].append({'role':'CUT'})),
                   ('BGM_ONLY_NON_BGM_TASK',lambda p:p['episodes'][0]['sound_tasks'].append({'decision':'add'})),
                   ('BGM_ONLY_NON_MUSIC_ASSET',lambda p:p['assets'].append({'source_kind':'sfx','path':'never-read.wav'}))]
        for code,edit in mutations:
            p=deepcopy(self.plan);edit(p)
            with self.assertRaisesRegex(engine.BatchError,code):engine.sound_scope_inputs(p)

    def test_default_full_sound_is_not_inferred_from_asset_count(self):
        self.assertEqual(engine.sound_scope_inputs({'episodes':[episode()]}),{})
        self.assertEqual(engine.sound_scope_inputs({'sound_edit_scope':'full_sound','episodes':[episode()]}),{})

    def test_current_context_must_explicitly_match_bgm_only_and_user_source(self):
        case=UNIFIED['UnifiedEntryTests']();case.setUp()
        try:
            case.plan['sound_edit_scope']='bgm_only';case.plan['sound_edit_scope_source']=case.context['user_request']
            case.publish();case.reject('CONTEXT_SOUND_EDIT_SCOPE_MISMATCH')
            case.context['sound_edit_scope']='bgm_only'
            case.handoff['sound_plan_object_sha256']=UNIFIED['API']['object_sha'](case.plan)
            case.publish();case.check()
            case.plan['sound_edit_scope_source']={'path':'other','sha256':'a'*64};case.publish()
            case.reject('SOUND_EDIT_SCOPE_USER_REQUEST_MISMATCH')
        finally:case.doCleanups()


class ReceiptScopeTests(unittest.TestCase):
    def test_uncertified_role_values_do_not_enable_replacement(self):
        for value in [None,True,[],{},'', 'unknown','bgm']:
            with self.assertRaisesRegex(engine.BatchError,'BGM_ONLY_REPLACEMENT_ROLE_UNVERIFIED'):
                engine.bgm_only_preserved_records([{'role':value}])
        with self.assertRaisesRegex(engine.BatchError,'BGM_ONLY_REPLACEMENT_ROLE_UNVERIFIED'):
            engine.bgm_only_preserved_records([{'track':{'name':'BGM 1'}}])

    def record(self,cid,role,start):
        track={'id':'track-'+cid,'type':'audio','segments':[{'id':cid,'target_timerange':{'start':start,'duration':100}}]}
        return {'timeline_id':'t','cue_id':cid,'track':track,'track_sha256':engine.object_hash(track),
                'materials':{},'materials_sha256':engine.object_hash({}),'role':role}

    def test_packed_receipt_roles_come_from_actual_cues_not_supplied_record_role(self):
        base={'tracks':[],'materials':{}};records=[self.record('a','CUT',0),self.record('b','CUT',100)]
        candidate={'tracks':[r['track'] for r in records],'materials':{}}
        cues=[{'id':'a','role':'BGM'},{'id':'b','role':'BGM'}]
        _,packed=native.pack_compatible_tracks(base,candidate,records,cues,'t')
        self.assertEqual(len(packed),1);self.assertEqual(packed[0]['role'],'BGM');self.assertEqual(packed[0]['cue_ids'],['a','b'])

    def test_effect_objects_exactly_preserved_across_repeated_bgm_replacements(self):
        bgm=self.record('music','BGM',0);cut=self.record('cut','CUT',200);cut['cue_ids']=['cut']
        for _ in range(2):
            records=[bgm,cut];doc={'tracks':[deepcopy(r['track']) for r in records],'materials':{}}
            native.remove_owned(doc,records)
            kept=engine.bgm_only_preserved_records(records)
            self.assertEqual(kept,[cut])
            remaining=native.remove_owned(doc,[r for r in records if r not in kept])
            self.assertEqual(remaining['tracks'],[cut['track']])
            new=self.record('next'+bgm['cue_id'],'BGM',0)
            receipt=kept+[new]
            self.assertEqual(engine.bgm_only_preserved_records(receipt),[cut])
            bgm=new

    def test_existing_effect_edits_still_fail_native_authentication(self):
        r=self.record('cut','CUT',0);doc={'tracks':[deepcopy(r['track'])],'materials':{}}
        doc['tracks'][0]['segments'][0]['target_timerange']['duration']=101
        with self.assertRaisesRegex(engine.BatchError,'OWNED_TRACK_WAS_EDITED_OR_MISSING'):native.remove_owned(doc,[r])


class PrepareReadbackTests(SCOPED['ScopedCase']):
    def setUp(self):
        super().setUp()
        self.root=self.home/'target';self.run=self.home/'run'
        self.request=self.home/'request.txt';self.fs.put(self.request,'Synthetic BGM-only source')
        self.plan={'schema_version':1,'mode':'trial','sound_edit_scope':'bgm_only',
          'sound_edit_scope_source':self.fs.reference(self.request),'project':{'id':'p','draft_root':str(self.root),'metadata_identity':{'draft_id':'p'}},
          'assets':[],'episodes':[episode()]}
        ep=self.plan['episodes'][0];ep['timeline_files']=['timeline.json']
        for cue in ep['cues']:
            cue['asset_id']=cue['id'];cue['source_in_s']=0;cue['source_out_s']=10
            assetpath=self.home/(cue['id']+'.bin');self.fs.put(assetpath,b'synthetic-'+cue['id'].encode())
            self.plan['assets'].append({'id':cue['id'],'path':str(assetpath),'sha256':self.fs.sha(assetpath),'source_kind':'music','sample_rate':48000})
        self.planpath=self.home/'plan.json';self.runtimepath=self.home/'runtime.json';self.policy=self.home/'requirements.json'
        self.plan['requirements_path']=str(self.policy)
        self.fs.put(self.runtimepath,{});self.fs.put(self.policy,{'rule_sources':[]})
        self.fs.put(self.root/'draft_meta_info.json',{'draft_id':'p','draft_materials':[]})
        self.fs.put(self.root/'timeline.json',{'id':'t','fps':60,'duration':20000000,'tracks':[],'materials':{}})
        self.baseline=self.fs.scan(self.root)
        self.report_scopes=[]
        def checker(plan,**kw):
            self.report_scopes.append(plan.get('sound_edit_scope','full_sound'))
            return {'issues':[]}  # Native render/evidence fixture; real vendor branches tested above.
        def bundle(seed,**params):
            cid=seed.split('/')[-2]
            result={'provenance':{'cue_id':cid},'track':{'id':'old-track-'+cid,'type':'audio','segments':[{'id':cid,'target_timerange':{'start':0 if cid=='a' else 10000000,'duration':10000000},'common_keyframes':[]}]},'materials':{}}
            result['segment']=result['track']['segments'][0]
            return result
        def normalize(cue,asset,ep,runtime,destination):
            c=deepcopy(cue);c['recording_sha256']=asset['sha256'];return c,{},None
        def stage(root,mapping,folder,**kwargs):
            for rel,p in mapping.items():self.fs.put(folder/'staged'/rel,self.fs.read(p))
            tx={'status':'STAGED','root':str(root),'binding':'b','before':self.baseline,
                'files':{rel:self.fs.sha(p) for rel,p in mapping.items()},'inputs':kwargs['inputs']}
            self.fs.put(folder/'transaction.json',tx);return tx
        proof={'inputs':{},'protected_source':{'root':str(self.home/'original'),'files_sha256':{}}}
        changes={ 'checked_inputs':lambda *a:(deepcopy(self.plan),{},self.root,self.policy,{'rule_sources':[]}),
          'require_copy_scope':lambda *a:proof,'checked_work_directory':lambda p,*a:Path(p),
          'v3_fps_inputs':lambda *a:(None,{}),'binding_for':lambda *a:'b','bgm_selection_inputs':lambda *a:{},
          'save':self.fs.put,'scan':self.fs.scan,'inside':lambda root,rel:Path(root)/rel,
          'known_managed_tracks':lambda *a:set(),'check_episode_identity':lambda *a:None,
          'required_mirrors':lambda *a:{'timeline.json'},'probe':lambda *a:{'sample_rate':48000},
          'qualification':lambda *a:None,'normalize_cue':normalize,'inspect':checker,
          'audit_episode':lambda *a,**kw:{'errors':[],'warnings':[]},'stage':stage}
        self.patches=[]
        for name,value in changes.items():self.install_patch(engine,name,value)
        self.install_patch(engine.codec,'component_inputs',lambda *a:{})
        self.install_patch(engine.codec,'read',lambda p,*a:(self.fs.load(p),'memory'))
        self.install_patch(engine.codec,'write',lambda document,p,*a:self.fs.put(p,document))
        self.install_patch(engine.shutil,'copyfile',lambda a,b:self.fs.put(b,self.fs.read(a)))
        self.install_patch(engine.factory,'append_meta_import',lambda meta,bundle:(meta,bundle,None))
        self.install_patch(native,'deterministic_bundle',bundle)
        self.install_patch(sound,'inspect',checker)
        self.install_patch(Path,'is_dir',lambda p:self.fs.key(p) in self.fs.directories)
        self.install_patch(Path,'rglob',lambda p,pattern:iter(Path(k) for k in list(self.fs.files) if Path(p).absolute() in Path(k).parents and fnmatch.fnmatch(Path(k).name,pattern)))

    def install_patch(self,obj,name,value):
        p=patch.object(obj,name,value);p.start();self.addCleanup(p.stop)

    def prepare(self):
        self.fs.put(self.planpath,self.plan)
        return engine.prepare(self.planpath,self.runtimepath,self.run)

    def test_real_prepare_and_saved_readback_use_same_bgm_scope(self):
        prepared=self.prepare()
        self.assertEqual(prepared['episodes'][0]['rhythm_check']['status'],'PASS')
        self.assertEqual(self.fs.scan(self.root),self.baseline)
        tx=self.fs.load(self.run/'transaction/transaction.json')
        for rel in tx['files']:self.fs.put(self.root/rel,self.fs.read(self.run/'transaction/staged'/rel))
        tx['status']='COMMITTED'
        env={'engine':engine,'rhythm':rhythm,'codec':engine.codec,
             'storage':SimpleNamespace(scan=self.fs.scan,inside=lambda root,rel:Path(root)/rel,save=self.fs.put)}
        self.w.frozen=Mock(return_value=(env,self.run,{},prepared,tx))
        result=self.w.verify(self.run)
        self.assertFalse(result['episodes'][0]['rhythm_check']['new_effect_density_applicable'])
        self.assertEqual(self.report_scopes,['bgm_only','bgm_only'])
        receipt=self.fs.load(self.run/'ownership_receipt.json')
        self.assertTrue(all(r['role']=='BGM' for r in receipt['owned_objects']))
        self.assertIn(str(self.request),tx['inputs'])

    def seed_replacement(self,records):
        receiptpath=self.home/'previous-receipt.json'
        receipt={'project_id':'p','root':str(self.root),'binding':'previous','owned_objects':records}
        self.fs.put(receiptpath,receipt)
        self.plan['replace_receipt']=self.fs.reference(receiptpath)
        registry=self.home/'registry'
        self.install_patch(engine,'registry',lambda:registry)
        self.fs.put(registry/(self.fs.sha(receiptpath)+'.json'),
            {'receipt_sha256':self.fs.sha(receiptpath),'binding':'previous','root':str(self.root),'project_id':'p'})

    def test_real_prepare_preserves_effect_ownership_across_two_replacements(self):
        helper=ReceiptScopeTests()
        cut=helper.record('existing-effect','CUT',100)
        old=helper.record('old-music','BGM',0)
        for round_number in range(2):
            records=[cut,old] if round_number==0 else self.fs.load(self.run/'ownership_receipt.json')['owned_objects']
            self.fs.put(self.root/'timeline.json',{'id':'t','fps':60,'duration':20000000,
                'tracks':[deepcopy(r['track']) for r in records],'materials':{}})
            self.baseline=self.fs.scan(self.root)
            self.seed_replacement(records)
            self.run=self.home/('replace-run-'+str(round_number))
            self.prepare()
            receipt=self.fs.load(self.run/'ownership_receipt.json')
            self.assertEqual([r for r in receipt['owned_objects'] if r['role']!='BGM'],[cut])
            candidate=self.fs.load(self.run/'snapshots/EP1.json')
            self.assertIn(cut['track'],candidate['tracks'])
            native.remove_owned(candidate,[cut])  # Exact track/material authentication remains active.
            self.assertEqual(self.fs.scan(self.root),self.baseline)

    def test_real_prepare_rejects_unknown_replacement_role_before_staging(self):
        record=ReceiptScopeTests().record('legacy','CUT',0);record.pop('role')
        self.seed_replacement([record])
        with self.assertRaisesRegex(engine.BatchError,'BGM_ONLY_REPLACEMENT_ROLE_UNVERIFIED'):self.prepare()
        self.assertFalse((self.run/'transaction/transaction.json').is_file())
        self.assertEqual(self.fs.scan(self.root),self.baseline)

    def test_real_prepare_full_sound_still_blocks_without_required_effects(self):
        self.plan.pop('sound_edit_scope');self.plan.pop('sound_edit_scope_source')
        with self.assertRaisesRegex(engine.BatchError,'BATCH_PREFLIGHT_FAILED'):self.prepare()
        report=self.fs.load(self.run/'report.json')
        self.assertIn('THREE_CUT_GROUP_MISSING_TRANSITION',str(report))
        self.assertIn('REQUIRED_EMOTION_FAST_SHORT_MISSING',str(report))
        self.assertFalse((self.run/'transaction/transaction.json').is_file())
        self.assertEqual(self.fs.scan(self.root),self.baseline)


class CandidateProtocolTests(unittest.TestCase):
    def test_current_protocol_has_fixed_target_and_official_source_fields(self):
        line=next(x for x in (BASE/'references/unified-entry.md').read_text(encoding='utf-8').splitlines()
                  if x.startswith('- 曲目须登记`track_id`'))
        self.assertIn('target`固定整数10',line)
        self.assertIn('`library_url`不能替代来源声明或单曲链接',line)
        self.assertIn('不允许用`target_basis`或`count_override_reason`降低目标',line)
        self.assertNotIn('差异须由',line)

    def test_fixed_ten_and_provider_rules_match_current_protocol(self):
        case=UNIFIED['UnifiedEntryTests']();case.setUp()
        try:
            case.publish();case.check()
            case.package['tracks'].pop();pool=case.package['pools'][0];pool['members'].pop()
            pool.update(target=9,shortfall=0,target_basis='explanation',count_override_reason='explanation')
            case.package['requested_candidates_per_emotion']=9;case.publish();case.reject('BGM_REQUESTED_COUNT_CONTRACT_MISMATCH')
            case.package=case.base_package();case.package['tracks'][0].pop('source_library')
            case.package['tracks'][0]['library_url']='https://artlist.io';case.publish();case.reject('BGM_OFFICIAL_PROVIDER_REQUIRED')
            case.package=case.base_package();case.package['tracks'].pop();pool=case.package['pools'][0];pool['members'].pop()
            pool.update(shortfall=1,shortfall_reason='official search missing one',platform_shortfalls={'Artlist':1},platform_search_status={'Artlist':'queried'})
            case.publish();code,report=case.preflight();self.assertEqual(code,0);self.assertEqual(report['metrics']['pools'][0]['shortfall'],1)
        finally:case.doCleanups()


if __name__=='__main__':unittest.main(verbosity=2)
