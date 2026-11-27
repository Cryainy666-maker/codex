"""Synthetic routing/compiled-output controls; never actual footage or user adoption."""
import copy
import tempfile
import unittest
from pathlib import Path

from test_workflow167 import fixed_fixture, w, cc
import remake_contract as rc


def routed_fixture(root, modes=('source_transfer','source_transfer','redesign','redesign'),project_id=None):
    f=fixed_fixture(root, project_id=project_id)
    flat=[(s,i,sh) for s in f.b['segments'] for i,sh in enumerate(s['shots'])]
    obs_path=w.resolve(f.p['sources']['observations'],f.pp.parent)
    obs=w.load(obs_path); facts={row['id']:row for row in obs['items']}
    entries=[]
    parent_events=[]
    for n,((s,i,sh),mode) in enumerate(zip(flat,modes)):
        if mode=='source_transfer':
            sh.update(size='中景',motion='fixed',camera='摄影机固定，平视人物与手中纸张。',framing='人物和手中纸张同时清楚可见')
            sh['photography'].update(body='fixed',optics='none')
            for field in cc.NEW_PHOTO_FIELDS: sh['photography'].pop(field,None)
        fact=facts[sh['source_fact_id']]
        fact['basis_type']='source_frame' if mode=='source_transfer' else 'adopted_design'
        fact['evidence_role']='source_reference'
        fact['evidence']=w.ref(f.evidence,obs_path.parent)
        if mode=='source_transfer':
            fact['source_camera']={k:sh[k] for k in ('size','motion','angle_key','camera','framing')}
            fact['source_camera']['relation']=sh['photography']['relation']
            fact['source_camera']['photography']={k:copy.deepcopy(sh['photography'][k]) for k in rc.OBSERVED_PHOTO if k in sh['photography']}
        units=list(dict.fromkeys(sh['action_ids']+[sp['unit_id'] for sp in sh['speech']]))
        # A silent reaction shot still maps to the same source event's adopted action.
        if not units:
            units=[f.b['story_units'][2]['id']]
        target={'target':w.shot_key(s,i),'source_fact_id':sh['source_fact_id'],
                'source_shot_id':'src_%02d'%n,
                'source_position':{'video':w.ref(f.evidence,f.pp.parent),'start':n*2,'end':n*2+2}}
        entries.append({'id':'event_%02d'%n,'source_event_ids':['original_%02d'%n],
                        'execution_mode':mode,'unit_ids':units,'shots':[target],
                        'decision':w.ref(f.evidence,f.pp.parent),
                        'source_speech':[{'unit_id':u['id'],'source_utterance_id':'raw_'+u['id'],
                                          'speaker':u['speaker'],'type':u['type']}
                                         for u in f.b['story_units'] if u['id'] in units and u['type']!='action']})
        parent_events.append({'id':'original_%02d'%n,'execution_mode':mode,
                              'source_shots':[{'id':target['source_shot_id'],**target['source_position']}]})
    # Attach the final silent reaction to the preceding event rather than inventing an action.
    entries[-2]['shots'].extend(entries[-1]['shots']); entries.pop()
    entries[-1]['source_event_ids'].append(parent_events[-1]['id'])
    w.write(obs_path,obs); f.p['sources']['observations']=w.ref(obs_path,f.pp.parent)
    f.source_map=f.pp.parent/'source-map.prompts.v1.json'
    parent=f.pp.parent/'source-map.analysis.v1.json'
    w.write(parent,{'protocol':rc.MAP_PROTOCOL,'project_id':f.pid,'stage':'analysis','entries':parent_events})
    w.write(f.source_map,{'protocol':rc.MAP_PROTOCOL,'project_id':f.pid,'entries':entries,
                        'parent_maps':[{**w.ref(parent,f.pp.parent),'role':'source_map'}]})
    f.p,f.b=rc.bind(f.p,f.b,f.pp.parent,f.source_map)
    refresh(f)
    return f


def refresh(f):
    items={r['id']:r for r in f.r['items']}
    for seg in f.b['segments']:
        for sh in seg['shots']:
            sh['photography']['design_review']={'status':'reviewed','reviewer':'SYNTHETIC test author',
                'reason':'Specific synthetic route/column subject check, no real media approval',
                'subject_sha256':cc.design_subject(sh,items)}
    a,b=f.b['segments']
    b['continuation']['handoff']['subject_sha256']=w.triad_subject(a['shots'][-1],b['shots'][0],b['shots'][1],f.p['sources']['observations'])
    f.save()


def attach_script_map(f):
    data=w.load(f.source_map)
    analysis=w.resolve(data['parent_maps'][0],f.source_map.parent)
    originals={row['id']:row for row in w.load(analysis)['entries']}
    script=[]
    for entry in data['entries']:
        sid='script_'+entry['id']
        script.append({'id':sid,'execution_mode':entry['execution_mode'],
                       'source_event_ids':list(entry['source_event_ids']),'unit_ids':list(entry['unit_ids']),
                       'source_shots':[copy.deepcopy(shot) for key in entry['source_event_ids']
                                       for shot in originals[key].get('source_shots',[])]})
        entry['source_event_ids']=[sid]
    f.script_map=f.pp.parent/'source-map.script.v1.json'
    w.write(f.script_map,{'protocol':rc.MAP_PROTOCOL,'project_id':f.pid,'stage':'script','entries':script,
                         'parent_maps':[copy.deepcopy(data['parent_maps'][0])]})
    data['parent_maps'].append({**w.ref(f.script_map,f.source_map.parent),'role':'source_map'})
    w.write(f.source_map,data)
    f.p,f.b=rc.bind(f.p,f.b,f.pp.parent,f.source_map)
    refresh(f)


class RemakeRoutingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='remake-routing-')
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.f=routed_fixture(self.root/'fixture')

    def codes(self): return self.f.errors()

    def write_map_without_reapproval(self,data):
        w.write(self.f.source_map,data)
        self.f.p['remake']['source_map']=w.ref(self.f.source_map,self.f.pp.parent)
        self.f.save()

    def test_fixed_reverse_cuts_and_unknown_optics_are_allowed(self):
        self.assertEqual(self.codes(),set())
        self.f.p['_path']=str(self.f.pp)
        text=w.render_segment(self.f.p,self.f.r,self.f.b,self.f.b['segments'][0])
        self.assertNotIn('【待设计】',text)
        self.assertNotIn('mm、f/',text)
        self.assertIn('摄影机固定',text)

    def test_actual_source_cut_cannot_be_faked_as_continue(self):
        sh=self.f.b['segments'][0]['shots'][1]
        sh['photography']['relation']='continue'
        self.f.save()
        self.assertIn('REMAKE_SOURCE_CUT_CHANGED',self.codes())

    def test_added_motion_and_changed_source_framing_are_detected(self):
        sh=self.f.b['segments'][0]['shots'][0]
        sh['motion']='dolly_in'; self.f.save()
        self.assertIn('REMAKE_SOURCE_CAMERA_CHANGED',self.codes())
        sh['motion']='fixed'; sh['framing']='额外俯拍改变了原片构图';self.f.save()
        self.assertIn('REMAKE_SOURCE_CAMERA_CHANGED',self.codes())

    def test_redesign_still_requires_optical_design_and_style(self):
        sh=self.f.b['segments'][1]['shots'][1]
        sh['motion']='fixed';sh['photography']['body']='fixed'
        sh['photography'].pop('lens_mm'); self.f.save()
        codes=self.codes()
        self.assertIn('COLUMN_CAMERA_FIELDS_REQUIRED',codes)

    def test_removing_mapping_or_forging_mode_does_not_bypass(self):
        self.f.b['segments'][1]['shots'][1]['remake_binding']['execution_mode']='source_transfer'
        self.f.save();self.assertIn('REMAKE_SHOT_BINDING_STALE',self.codes())
        self.f.p.pop('remake');self.f.save()
        self.assertIn('REMAKE_PROJECT_ROUTING_REQUIRED',self.codes())

    def test_mapping_raw_bytes_and_nested_evidence_invalidate_fingerprints(self):
        before=w.snapshot(self.f.pp); local=w.snapshot(self.f.pp,'EP01_A')
        self.f.source_map.write_text(self.f.source_map.read_text(encoding='utf-8')+'\n',encoding='utf-8')
        self.assertNotEqual(before,w.snapshot(self.f.pp))
        self.assertNotEqual(local,w.snapshot(self.f.pp,'EP01_A'))
        self.assertIn('REMAKE_SOURCE_MAP_INVALID',self.codes())

    def test_whole_unit_and_shot_coverage_not_just_episode_names(self):
        data=w.load(self.f.source_map);data['entries'][0]['unit_ids'].pop()
        w.write(self.f.source_map,data)
        self.f.p['remake']['source_map']=w.ref(self.f.source_map,self.f.pp.parent)
        self.f.save();self.assertIn('REMAKE_SOURCE_MAP_INVALID',self.codes())

    def test_original_speaker_and_voice_type_are_not_changed(self):
        data=w.load(self.f.source_map)
        data['entries'][0]['source_speech'][0]['type']='dialogue'
        w.write(self.f.source_map,data)
        self.f.p,self.f.b=rc.bind(self.f.p,self.f.b,self.f.pp.parent,self.f.source_map)
        refresh(self.f)
        self.assertIn('REMAKE_SOURCE_SPEAKER_OR_TYPE_CHANGED',self.codes())

    def test_spanish_extension_has_current_speech_basis_and_keeps_limits(self):
        sh=self.f.b['segments'][0]['shots'][0];sh['duration']=2.5
        self.f.save();self.assertIn('REMAKE_SPANISH_TIMING_BASIS_REQUIRED',self.codes())
        data=w.load(self.f.source_map)
        data['entries'][0]['shots'][0]['timing_adjustment']={'reason':'Synthetic longer Spanish delivery',
            'speech_ranges':[{k:sp[k] for k in ('unit_id','start','end')} for sp in sh['speech']]}
        w.write(self.f.source_map,data)
        self.f.p,self.f.b=rc.bind(self.f.p,self.f.b,self.f.pp.parent,self.f.source_map)
        refresh(self.f)
        self.assertNotIn('REMAKE_SPANISH_TIMING_BASIS_REQUIRED',self.codes())
        sh=self.f.b['segments'][0]['shots'][0];sh['duration']=9;self.f.save()
        self.assertIn('SHOT_DURATION_INVALID',self.codes())

    def test_latest_html_copy_media_and_sentence_script_are_native_verified(self):
        out=self.root/'export'
        result=w.build(self.f.pp,out)
        self.assertEqual(result['status'],'DRAFT_EXPORT_WRITTEN',result)
        self.assertEqual(w.verify_export(self.f.pp,out)['errors'],[])
        self.assertEqual(list(out.rglob('*.html')),[out/'00_提示词.html'])
        html=(out/'00_提示词.html').read_text(encoding='utf-8')
        self.assertIn('小剧本',html)
        self.assertNotIn('source_transfer',html)
        self.assertNotIn(str(self.f.source_map),html)
        self.assertTrue(list(out.rglob('*.png')))
        q=out/'00_提示词.html'
        q.write_text(html.replace('La puerta','La mentira'),encoding='utf-8')
        self.assertTrue(w.verify_export(self.f.pp,out)['errors'])

    def test_shared_sentence_action_and_appearance_checks_remain_active(self):
        self.f.b['segments'][0]['shots'][1]['speech'][0]['start']+=1
        self.f.save();self.assertIn('SPEECH_OMITTED_DUPLICATED_OR_REORDERED',self.codes())

    def test_nonfinite_positions_and_incomplete_video_refs_rejected(self):
        baseline=w.load(self.f.source_map)
        for value in (float('nan'),float('inf'),True):
            data=copy.deepcopy(baseline);data['entries'][0]['shots'][0]['source_position']['end']=value
            self.write_map_without_reapproval(data)
            self.assertIn('REMAKE_SOURCE_MAP_INVALID',self.codes())
        data=copy.deepcopy(baseline)
        del data['entries'][0]['shots'][0]['source_position']['video']['sha256']
        self.write_map_without_reapproval(data)
        self.assertIn('REMAKE_SOURCE_MAP_INVALID',self.codes())

    def test_cross_event_reverse_duplicate_and_partial_source_shots_rejected(self):
        baseline=w.load(self.f.source_map)
        for mode in ('reverse','duplicate','partial'):
            data=copy.deepcopy(baseline)
            first=data['entries'][0]['shots'][0];second=data['entries'][1]['shots'][0]
            if mode=='reverse':
                second['source_position'].update(start=0,end=1)
            elif mode=='duplicate':
                second.update(source_shot_id=first['source_shot_id'],source_position=copy.deepcopy(first['source_position']))
            else:first['source_position']['end']=1
            self.write_map_without_reapproval(data)
            self.assertIn('REMAKE_SOURCE_MAP_INVALID',self.codes())

    def test_parent_event_and_mode_must_be_inherited(self):
        baseline=w.load(self.f.source_map)
        for field,value in (('source_event_ids',['not_in_parent']),('execution_mode','redesign')):
            data=copy.deepcopy(baseline);data['entries'][0][field]=value
            self.write_map_without_reapproval(data)
            self.assertIn('REMAKE_SOURCE_MAP_INVALID',self.codes())
        data=copy.deepcopy(baseline);data['parent_maps']=[]
        self.write_map_without_reapproval(data)
        self.assertIn('REMAKE_SOURCE_MAP_INVALID',self.codes())

    def test_empty_adopted_decision_is_not_a_real_file_reference(self):
        data=w.load(self.f.source_map);data['entries'][-1]['decision']={}
        self.write_map_without_reapproval(data)
        self.assertIn('REMAKE_SOURCE_MAP_INVALID',self.codes())

    def test_unobserved_slow_motion_focus_and_direction_rejected(self):
        shot=self.f.b['segments'][0]['shots'][0]
        for field,value in (('time_mode','slow_motion'),('optics','rack_focus'),('focus_from','人物脸部'),('direction','反向')):
            before=copy.deepcopy(shot['photography'])
            shot['photography'][field]=value;refresh(self.f)
            self.assertIn('REMAKE_SOURCE_PHOTOGRAPHY_CHANGED',self.codes())
            shot=self.f.b['segments'][0]['shots'][0];shot['photography']=before

    def test_one_source_shot_can_span_true_contiguous_continue_pieces(self):
        f=self.f; a=f.b['segments'][0];first,second=a['shots']
        for shot in (first, second):
            shot['duration'] = 1.5
            for speech in shot['speech']:
                speech['window_end'] = min(speech['window_end'], 1.5)
        second['angle_key']=first['angle_key']
        second['photography'].update({k:copy.deepcopy(first['photography'][k]) for k in ('unit_id','viewpoint_key','path_id')})
        second['photography']['relation']='continue'
        second['transition']='保持当前取景，延续同一动作阶段'
        f.p['config']['camera_policy']['max_seconds']=4.0
        obs_path=w.resolve(f.p['sources']['observations'],f.pp.parent);obs=w.load(obs_path)
        fact=next(x for x in obs['items'] if x['id']==second['source_fact_id'])
        fact['source_camera']={k:second[k] for k in ('size','motion','angle_key','camera','framing')}
        fact['source_camera'].update(relation='continue',photography={k:copy.deepcopy(second['photography'][k]) for k in rc.OBSERVED_PHOTO if k in second['photography']})
        w.write(obs_path,obs);f.p['sources']['observations']=w.ref(obs_path,f.pp.parent)
        data=w.load(f.source_map)
        data['entries'][0]['shots'].extend(data['entries'][1]['shots'])
        data['entries'][0]['shots'][1]['source_shot_id']=data['entries'][0]['shots'][0]['source_shot_id']
        data['entries'][0]['shots'][0]['source_position'].update(start=0,end=1.5)
        data['entries'][0]['shots'][1]['source_position'].update(start=1.5,end=3)
        data['entries'].pop(1)
        parent=w.resolve(data['parent_maps'][0],f.source_map.parent);up=w.load(parent)
        up['entries'][0]['source_shots'][0]['end']=3;up['entries'].pop(1)
        w.write(parent,up);data['parent_maps'][0]={**w.ref(parent,f.source_map.parent),'role':'source_map'}
        w.write(f.source_map,data);f.p,f.b=rc.bind(f.p,f.b,f.pp.parent,f.source_map)
        refresh(f)
        self.assertEqual(self.codes(),set())

    def test_every_parent_event_needs_a_real_destination(self):
        data=w.load(self.f.source_map)
        parent=w.resolve(data['parent_maps'][0],self.f.source_map.parent);up=w.load(parent)
        up['entries'].append({'id':'original_omitted','execution_mode':'source_transfer','source_shots':[]})
        w.write(parent,up);data['parent_maps'][0]={**w.ref(parent,self.f.source_map.parent),'role':'source_map'}
        self.write_map_without_reapproval(data)
        self.assertIn('REMAKE_SOURCE_MAP_INVALID',self.codes())

    def test_parent_stage_cannot_be_missing_or_unknown(self):
        data=w.load(self.f.source_map)
        parent=w.resolve(data['parent_maps'][0],self.f.source_map.parent);baseline=w.load(parent)
        for stage in (None,'unknown','prompts'):
            with self.subTest(stage=stage):
                up=copy.deepcopy(baseline)
                if stage is None:up.pop('stage')
                else:up['stage']=stage
                w.write(parent,up);data['parent_maps'][0]={**w.ref(parent,self.f.source_map.parent),'role':'source_map'}
                self.write_map_without_reapproval(data)
                self.assertIn('REMAKE_SOURCE_MAP_INVALID',self.codes())

    def test_script_parent_new_event_ids_keep_transitive_source_and_units(self):
        attach_script_map(self.f)
        self.assertEqual(self.codes(),set())

    def test_accepted_script_unit_cannot_be_remapped_or_deleted(self):
        attach_script_map(self.f)
        data=w.load(self.f.source_map);script=w.load(self.f.script_map)
        script['entries'][0]['unit_ids']=['different_accepted_unit']
        w.write(self.f.script_map,script)
        data['parent_maps'][1]={**w.ref(self.f.script_map,self.f.source_map.parent),'role':'source_map'}
        self.write_map_without_reapproval(data)
        self.assertIn('REMAKE_SOURCE_MAP_INVALID',self.codes())

    def test_accepted_script_disposition_preserves_legal_deletion_merge_and_replacement(self):
        f=self.f;attach_script_map(f)
        original=w.load(f.source_map);analysis=w.resolve(original['parent_maps'][0],f.source_map.parent)
        up=w.load(analysis);up['entries'].append({'id':'original_removed','execution_mode':'redesign','source_shots':[]})
        w.write(analysis,up)
        script=w.load(f.script_map)
        script['parent_maps'][0]={**w.ref(analysis,f.pp.parent),'role':'source_map'}
        for kind in ('deleted','merged','replaced'):
            with self.subTest(kind=kind):
                script['dispositions']=[{'source_event_id':'original_removed','kind':kind,
                    'reason':'Adopted synthetic removal of a nonessential repetition',
                    'target_event_ids':[] if kind=='deleted' else [script['entries'][-1]['id']],
                    'decision':w.ref(f.evidence,f.pp.parent)}]
                w.write(f.script_map,script);data=copy.deepcopy(original)
                data['parent_maps'][0]={**w.ref(analysis,f.pp.parent),'role':'source_map'}
                data['parent_maps'][1]={**w.ref(f.script_map,f.pp.parent),'role':'source_map'}
                w.write(f.source_map,data);f.p,f.b=rc.bind(f.p,f.b,f.pp.parent,f.source_map);refresh(f)
                self.assertEqual(self.codes(),set())
        for change in ({'reason':''},{'target_event_ids':['unknown']},{'decision':{}},
                       {'source_event_id':'unknown'}):
            with self.subTest(change=change):
                invalid=copy.deepcopy(script);invalid['dispositions'][0].update(change)
                w.write(f.script_map,invalid);data['parent_maps'][1]={**w.ref(f.script_map,f.pp.parent),'role':'source_map'}
                self.write_map_without_reapproval(data)
                self.assertIn('REMAKE_SOURCE_MAP_INVALID',self.codes())


if __name__=='__main__': unittest.main()
