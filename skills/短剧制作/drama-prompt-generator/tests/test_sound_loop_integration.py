"""Integration tests only: all reviewers and stories are SYNTHETIC, no real media approval."""
import copy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from test_workflow import Fixture, w
from synthetic_sound_decisions import STORIES
import sound_decisions as sd

TRIALS = Path(tempfile.gettempdir())

class SoundIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='sound-', dir=TRIALS)
        self.f = Fixture(Path(self.tmp.name) / 'fixture')
        self.f.p['config']['sound_decision_contract'] = {'protocol': sd.PROTOCOL, 'scope': {'type': 'task'}}
        self.f.save(); self.f.read()
    def tearDown(self): self.tmp.cleanup()
    def file_check(self, ref, base, where, *args, **kwargs):
        if not isinstance(ref, dict) or not ref.get('path'): return None
        p = w.resolve(ref, base)
        return p if p.is_file() and w.digest(p) == ref.get('sha256') else None
    def validate(self, data):
        errors=[]
        result=sd.validate(w,self.f.pp,data,lambda code,where='':errors.append(code),self.file_check)
        return result,set(errors)
    def make_data(self):
        f=self.f; data=sd.template(w,f.pp); data['status']='pass'
        data['author']['reviewer']='SYNTHETIC author'
        for row in data['author']['coverage']:
            row.update(decision='natural_only', reason='SYNTHETIC: existing room and paper sounds serve this scene without an added emphasis.')
        data['decision_sha256']=sd.decision_subject(data)
        for key in ('author_initial','source_initial','discussion'):
            p=Path(self.tmp.name)/('SYNTHETIC-'+key+'.txt'); p.write_text('SYNTHETIC program fixture, no actual independent or media review.', encoding='utf-8')
            data['review'][key]=w.ref(p,f.pp.parent)
        data['review'].update(status='pass', reviewer='SYNTHETIC reviewer',source_sha256=data['source_sha256'], decision_sha256=data['decision_sha256'],observation='SYNTHETIC: compared the source units with each listed sound decision for program testing.')
        self.findings(data)
        return data
    def findings(self,data):
        for group,rows in sd.subjects(w,self.f.pp,data).items():
            data['review'][group]=[dict(row,status='pass',observation='SYNTHETIC: compared this source and its recorded sound decision.') for row in rows]
    def rehash(self,d):
        d['decision_sha256']=sd.decision_subject(d); d['review']['decision_sha256']=d['decision_sha256']; self.findings(d)
    def ledger(self,data):
        report=w.continuity_template(self.f.pp); report['status']='pending'; report['reviewer']='SYNTHETIC root pending'
        report['quality']['sound_decisions']=data
        path=Path(self.tmp.name)/'SYNTHETIC-ledger.json'; w.write(path,report); return path
    def bind(self,data,yes=True):
        path=self.ledger(data); return path,w.review_bind(self.f.pp,path,write_changes=yes)
    def containers(self): return [p.read_bytes() for p in (self.f.pp,self.f.rp,self.f.bp)]
    def node(self,**changes):
        ctx=sd.context(w,self.f.pp); target=ctx['targets'][0]
        d={'id':'n1','source_unit_ids':[ctx['source']['units'][0]['id']],'kind':'SYNTHETIC paper', 'purpose_tags':['library-independent-purpose'], 'decision':'add','reason':'SYNTHETIC paper motion motivates a brief close sound.', 'placements':[{'target':target['target'],'field':'sfx','expected_text':'纸张摩擦声'}]}
        d.update(changes); return d
    def test_init_default_and_legacy_no_flag(self):
        f=self.f
        out=Path(self.tmp.name)/'fresh'
        w.init_task(out,f.pid,f.script,f.name_file,f.handoff,f.evidence,code_scheme='legacy/1', language='es', speech_output=w.GENERATED_SPEECH)
        fresh=w.load(out/'project.json')
        self.assertEqual(fresh['config']['sound_decision_contract'],{'protocol':sd.PROTOCOL,'scope':{'type':'task'}})
        f.read(); f.p['config'].pop('sound_decision_contract'); f.save()
        self.assertIsNone(sd.context(w,f.pp)); self.assertNotIn('sound_decision_contract',w.load(f.pp)['config'])
        self.assertNotIn('sound_decisions',w.load(f.bp))
    def test_pending_bind_preview_yes_and_independent_check(self):
        data=self.make_data(); self.assertEqual(self.validate(data)[0]['program'],'pass')
        ledger=self.ledger(data); before=self.containers(); before_data=[w.load(p) for p in (self.f.pp,self.f.rp,self.f.bp)]; result=w.review_bind(self.f.pp,ledger)
        self.assertFalse(result['written']); self.assertEqual(before,self.containers())
        result=w.review_bind(self.f.pp,ledger,write_changes=True); self.assertTrue(result['written'])
        after=self.containers(); self.assertEqual(before[1],after[1]); self.assertNotEqual(before[2],after[2])
        after_data=[w.load(p) for p in (self.f.pp,self.f.rp,self.f.bp)]
        after_data[0]['batch']=before_data[0]['batch']; after_data[2]['reviews'].pop('continuity')
        self.assertEqual(before_data,after_data)
        for stage in ('draft','delivery','pre_generate'):
            result=w.check(self.f.pp,stage)
            self.assertEqual(result['readiness']['sound_decisions']['program'],'pass',stage)
            self.assertEqual(result['readiness']['sound_decisions']['media'],'not_verified',stage)
    def test_negative_decisions_and_evidence(self):
        base=self.make_data()
        cases=[]
        d=copy.deepcopy(base); d['author']['coverage']=[]; self.rehash(d); cases.append((d,'SOUND_SCENE_COVERAGE_MISMATCH'))
        d=copy.deepcopy(base); d['author']['nodes']=[self.node(placements=[])]; self.rehash(d); cases.append((d,'SOUND_ADD_NOT_PLACED'))
        d=copy.deepcopy(base); d['author']['nodes']=[self.node(source_unit_ids=['bad'])]; self.rehash(d); cases.append((d,'SOUND_NODE_SOURCE_INVALID'))
        d=copy.deepcopy(base); n=self.node(); n['placements'][0]['target']='shot:missing/shot99'; d['author']['nodes']=[n]; self.rehash(d); cases.append((d,'SOUND_PLACEMENT_INVALID'))
        d=copy.deepcopy(base); d['author']['nodes']=[self.node(event={'id':'chain','phase':'continue'})]; self.rehash(d); cases.append((d,'SOUND_EVENT_NOT_ACTIVE'))
        for status in ('pending','fail'):
            d=copy.deepcopy(base); d['review']['status']=status; cases.append((d,'SOUND_REVIEW_STALE_OR_PENDING'))
        d=copy.deepcopy(base); d['review']['issues']=[{'id':'i','status':'pending'}]; cases.append((d,'SOUND_REVIEW_ISSUES_UNRESOLVED'))
        d=copy.deepcopy(base); d['review']['author_initial']['sha256']='0'*64; cases.append((d,'SOUND_REVIEW_EVIDENCE_INVALID'))
        d=copy.deepcopy(base); d['author']['coverage'][0]['reason']='Changed without rehash'; cases.append((d,'SOUND_DECISION_HASH_STALE'))
        for d,code in cases:
            with self.subTest(code=code): self.assertIn(code,self.validate(d)[1])
    def test_natural_silence_free_tags_and_cross_scope(self):
        f=self.f; f.p['config']['sound_decision_contract']['scope']={'type':'segments','segment_ids':['EP01_B']}; f.save(); f.read()
        ctx=sd.context(w,f.pp); target=ctx['targets'][0]; anchor=ctx['incoming_targets'][0]
        d=self.make_data(); n=self.node(decision='continue',source_unit_ids=target['action_ids'],placements=[{'target':target['target'],'field':'sfx','expected_text':'纸张摩擦声'}],purpose_tags=['new-purpose-not-in-a-library'],event={'id':'bridge','phase':'continue','incoming':{'target':anchor['target'],'field':'sfx','expected_text':'纸张摩擦声','basis':'SYNTHETIC earlier paper motion continues across the scope boundary.'},'outgoing':'following scope'})
        d['author']['nodes']=[n]; self.rehash(d); self.assertEqual(self.validate(d)[1],set())
        n['event']['incoming']='previous scope'; self.rehash(d); self.assertIn('SOUND_EVENT_INCOMING_INVALID',self.validate(d)[1])
        n.update(decision='omit_emphasis',placements=[]); n.pop('event'); self.rehash(d); self.assertEqual(self.validate(d)[1],set())
    def test_source_only_and_canonical_render_unchanged(self):
        f=self.f; src=sd.source_context(f.p,f.b); self.assertNotIn('sfx',str(src)); self.assertNotIn('纸张摩擦声',str(src))
        f.p['_path']=str(f.pp); seg=f.b['segments'][0]; before=(copy.deepcopy(w.segment_sound_context(f.p,f.b,seg)),w.render_segment(f.p,f.r,f.b,seg),copy.deepcopy(f.r.get('voice_routes')))
        self.bind(self.make_data()); f.read(); f.p['_path']=str(f.pp); seg=f.b['segments'][0]
        after=(w.segment_sound_context(f.p,f.b,seg),w.render_segment(f.p,f.r,f.b,seg),f.r.get('voice_routes'))
        self.assertEqual(before,after)
    def test_stale_source_sfx_and_ledger(self):
        d=self.make_data(); path,_=self.bind(d); f=self.f
        f.read(); f.b['segments'][0]['shots'][0]['sfx']='另一纸声'; f.save()
        self.assertIn('SOUND_CONTEXT_STALE',self.validate(d)[1])
        f.read(); f.b['segments'][0]['shots'][0]['sfx']='纸张摩擦声'; f.save()
        f.script.write_text(f.script.read_text(encoding='utf-8')+' ',encoding='utf-8')
        self.assertIn('SOUND_CONTEXT_INVALID',self.validate(d)[1])
        path.write_text(path.read_text(encoding='utf-8')+' ',encoding='utf-8')
        errors=[]; result=sd.validate_bound(w,f.pp,f.b,lambda c,x='':errors.append(c),self.file_check)
        self.assertEqual(result['program'],'fail'); self.assertIn('SOUND_LEDGER_INVALID',errors)
    def test_root_pass_invalid_and_stale_refused(self):
        d=self.make_data(); ledger=self.ledger(d); report=w.load(ledger); report['status']='pass'; report['quality']['sound_decisions']['review']['status']='fail'; w.write(ledger,report)
        before=self.containers(); res=w.review_bind(self.f.pp,ledger,write_changes=True)
        self.assertFalse(res['written']); self.assertEqual(before,self.containers()); self.assertIn('SOUND_REVIEW_STALE_OR_PENDING',{e['code'] for e in res['errors']})
        report['status']='pending'; report['quality']['sound_decisions']['input_sha256']='0'*64; w.write(ledger,report)
        res=w.review_bind(self.f.pp,ledger,write_changes=True); self.assertFalse(res['written']); self.assertEqual(before,self.containers())
    def test_concurrent_ledger_and_source_changes_refused(self):
        d=self.make_data(); ledger=self.ledger(d); before=self.containers(); original=w.batch_runtime.save_containers
        for which in ('ledger','source'):
            def mutate(*args,**kwargs):
                p=ledger if which=='ledger' else self.f.script
                p.write_text(p.read_text(encoding='utf-8')+' ',encoding='utf-8')
                return original(*args,**kwargs)
            with patch.object(w.batch_runtime,'save_containers',side_effect=mutate):
                with self.assertRaises((ValueError,OSError)): w.review_bind(self.f.pp,ledger,write_changes=True)
            self.assertEqual(before,self.containers())
            if which=='ledger': w.write(ledger,w.load(ledger))
    def test_three_distinct_synthetic_episodes(self):
        f=self.f; raw=[]
        for ep,scene,beats,sounds in STORIES:
            raw.append({'episode':int(ep),'scenes':[{'id':scene,'heading_es':'INT. '+scene+' — NOCHE','beats':[{'type':('dialogue' if ep=='01' and i==2 else 'action'),'speaker':('ines' if ep=='01' and i==2 else ''),'es':text} for i,text in enumerate(beats)]}]})
        w.write(f.script,raw); f.p['sources']['script']=w.ref(f.script,f.pp.parent)
        f.p['target_episodes']=['01','02','03']; units=w.normalize_script(raw,f.names,language=w.production_language(f.p)); f.b['story_units']=units
        base=copy.deepcopy(f.b['segments'][0]); f.b['segments']=[]
        for ep,scene,beats,sounds in STORIES:
            seg=copy.deepcopy(base); seg.update(id='EP'+ep+'_A',episode=ep,label='A'); seg['shots']=[]
            selected=[u for u in units if str(u['episode']).zfill(2)==ep]
            for u,sound in zip(selected,sounds):
                sh=copy.deepcopy(base['shots'][0]); sh.update(action_ids=[u['id']] if u['type']=='action' else [],source_context_ids=[],speech=[] if u['type']=='action' else [{'unit_id':u['id'],'start':0,'end':len(u['text']),'window_start':0,'window_end':2,'voice_id':next(v['id'] for v in f.r['voice_routes'] if v['entity_id']=='ines'),'performance':'SYNTHETIC 惊喜快速对白'}],sfx=sound,picture='SYNTHETIC '+u['text']); seg['shots'].append(sh)
            f.b['segments'].append(seg)
        f.save(); f.read(); data=self.make_data(); ctx=sd.context(w,f.pp)
        self.assertEqual(len(ctx['source']['scenes']),3); self.assertEqual(len(ctx['source']['units']),12)
        self.assertEqual(len({row['scene_id'] for row in ctx['source']['scenes']}),3)
        nodes=[]
        for i,target in enumerate(ctx['targets']):
            sound=target['sfx']; decision='omit_emphasis' if sound=='无声留白' else 'add'
            node={'id':'SYNTHETIC-%02d'%i,'source_unit_ids':target['action_ids'] or [target['speech'][0]['unit_id']],'kind':'SYNTHETIC scenario','purpose_tags':['scene-specific',STORIES[i//4][1]],'decision':decision,'reason':'SYNTHETIC source action and sound placement assessed for fixture only.', 'placements':[] if decision!='add' else [{'target':target['target'],'field':'sfx','expected_text':sound}]}
            if i==10: node['event']={'id':'cross-episode-bridge','phase':'start','outgoing':'episode 04'}
            if i==11: node['decision']='continue'; node['event']={'id':'cross-episode-bridge','phase':'continue','from':'SYNTHETIC-10','outgoing':'episode 04'}
            nodes.append(node)
        data['author']['nodes']=nodes; self.rehash(data)
        result,errors=self.validate(data); self.assertEqual(errors,set()); self.assertEqual(result['media'],'not_verified')
        path,res=self.bind(data); self.assertTrue(res['written']); checked=w.check(f.pp,'draft')
        self.assertEqual(checked['readiness']['sound_decisions']['program'],'pass')
        self.assertTrue(checked['errors'], 'Synthetic source must not erase unrelated production checks')

    def test_valid_root_pass_is_checked_in_memory_before_write(self):
        self.f.reviews(); self.f.read()
        report_path=self.f.pp.parent / 'work' / 'SYNTHETIC-continuity.json'
        report=w.load(report_path); report['quality']['sound_decisions']=self.make_data(); w.write(report_path,report)
        before=self.containers(); preview=w.review_bind(self.f.pp,report_path)
        self.assertEqual(preview['status'],'REVIEW_BIND_PREVIEW_NOT_WRITTEN',preview.get('errors'))
        self.assertEqual(before,self.containers())
        result=w.review_bind(self.f.pp,report_path,write_changes=True)
        self.assertTrue(result['written'],result.get('errors'))

    def test_finding_coverage_and_local_refresh(self):
        d=self.make_data(); d['author']['nodes']=[self.node()]; self.rehash(d)
        missing=copy.deepcopy(d); missing['review']['scene_findings']=[]
        self.assertTrue(any(x.startswith('SOUND_FINDINGS_') for x in self.validate(missing)[1]))
        missing=copy.deepcopy(d); missing['review']['node_findings']=[]
        self.assertTrue(any(x.startswith('SOUND_FINDINGS_') for x in self.validate(missing)[1]))
        d['review']['node_findings'][0]['status']='fail'
        f=self.f; f.read(); f.b['segments'][1]['shots'][1]['sfx']='SYNTHETIC unrelated end sound'; f.save()
        updated=sd.template(w,f.pp,d)
        self.assertEqual(updated['review']['status'],'pending')
        self.assertEqual(updated['review']['node_findings'][0]['status'],'fail')
        self.assertTrue(updated['refresh']['retained'])
        no_digest=copy.deepcopy(d); no_digest['review']['node_findings'][0].pop('subject_sha256')
        updated=sd.template(w,f.pp,no_digest)
        self.assertEqual(updated['review']['node_findings'][0]['status'],'pending')
        self.assertTrue(updated['refresh']['recheck'])
    def test_voice_video_output_unchanged_by_metadata(self):
        from test_voice_video import sample
        import voice_video
        p,n,route,r,b=sample(); before=voice_video.render(route,p,r,n)
        p['config']['sound_decision_contract']={'protocol':sd.PROTOCOL,'scope':{'type':'task'}}
        p['quality']={'sound_decisions':self.make_data()}
        self.assertEqual(before,voice_video.render(route,p,r,n))

    def test_event_placement_scene_and_source_guards(self):
        base=self.make_data()
        for decision in ('continue','stop'):
            for event,places in ((None,[]),({'id':'e','phase':'start'},[]),({'id':'e','phase':'start'},self.node()['placements'])):
                d=copy.deepcopy(base); n=self.node(decision=decision,placements=places)
                if event: n['event']=event
                d['author']['nodes']=[n]; self.rehash(d)
                self.assertIn('SOUND_DECISION_EVENT_REQUIRED',self.validate(d)[1])
        d=copy.deepcopy(base); d['author']['coverage'][0]['decision']='add'; d['author']['nodes']=[self.node(decision='omit_emphasis',placements=[])]; self.rehash(d)
        self.assertIn('SOUND_SCENE_NODE_REQUIRED',self.validate(d)[1])
        d=copy.deepcopy(base); n=self.node(); n['source_unit_ids']=[sd.context(w,self.f.pp)['source']['units'][2]['id']]; d['author']['nodes']=[n]; self.rehash(d)
        self.assertIn('SOUND_PLACEMENT_SOURCE_UNRELATED',self.validate(d)[1])
    def test_stop_with_silence_and_actual_anchor(self):
        f=self.f; f.read(); f.b['segments'][1]['shots'][0]['sfx']='无'; f.p['config']['sound_decision_contract']['scope']={'type':'segments','segment_ids':['EP01_B']}; f.save(); f.read()
        ctx=sd.context(w,f.pp); t=ctx['targets'][0]; a=ctx['incoming_targets'][0]; d=self.make_data()
        n=self.node(decision='stop',source_unit_ids=t['action_ids'],placements=[{'target':t['target'],'field':'sfx','expected_text':'无'}],event={'id':'e','phase':'end','incoming':{'target':a['target'],'field':'sfx','expected_text':'纸张摩擦声','basis':'SYNTHETIC earlier sound ends at this shot.'}})
        d['author']['nodes']=[n]; self.rehash(d); self.assertEqual(self.validate(d)[1],set())
    def test_shot_sound_ranges_and_graphic_guard(self):
        f=self.f; f.read(); seg=f.b['segments'][0]
        for sound in ('镜01：房间声；镜01—02：无声','镜01：房间声','镜00—02：房间声'):
            seg['sound']=sound; f.save(); self.assertIn('SOUND_CONTEXT_INVALID',self.validate({})[1])
        seg['sound']='镜01：房间声；镜02：无声'; seg['shots'][1]['environment']={'kind':'source_graphic'}; f.save()
        ctx=sd.context(w,f.pp); self.assertEqual(ctx['targets'][0]['soundscape'],'房间声'); self.assertEqual(ctx['targets'][1]['soundscape'],'无声')
        seg['sound']='镜01—02：房间声'; f.save(); self.assertIn('SOUND_CONTEXT_INVALID',self.validate({})[1])
    def test_resource_metadata_changes_stale(self):
        for field,value in (('state_id','changed'),('version','changed'),('selection','pending'),('file',None)):
            with self.subTest(field=field):
                f=self.f; f.read(); d=self.make_data(); old=copy.deepcopy(f.r['items'][0]); f.r['items'][0][field]=value; f.save()
                self.assertTrue({'SOUND_CONTEXT_STALE','SOUND_CONTEXT_INVALID'} & self.validate(d)[1]); f.read(); f.r['items'][0]=old; f.save()
    def test_pending_image_and_scoped_metadata(self):
        f=self.f; f.read(); image=f.r['items'].pop(0); image['file']=None; image['selection']='pending'; f.r.setdefault('pending_images',[]).append(image); f.save()
        d=self.make_data(); self.assertEqual(self.validate(d)[1],set())
        for field,value in (('file',{'path':'missing','sha256':'0'*64}),('state_id','different'),('version','different'),('selection','different')):
            f.read(); old=copy.deepcopy(f.r['pending_images'][0]); f.r['pending_images'][0][field]=value; f.save()
            self.assertTrue({'SOUND_CONTEXT_STALE','SOUND_CONTEXT_INVALID'} & self.validate(d)[1],field)
            f.read(); f.r['pending_images'][0]=old; f.save()
    def test_unchanged_range_retains_local_finding(self):
        f=self.f; f.read(); f.b['segments'][1]['sound']='镜01：房间声；镜02：远处风声'; f.save()
        d=self.make_data(); d['author']['nodes']=[self.node()]; self.rehash(d)
        f.read(); f.b['segments'][1]['sound']='镜01：房间声；镜02：远处雨声'; f.save()
        updated=sd.template(w,f.pp,d)
        self.assertEqual(updated['review']['node_findings'][0]['status'],'pass')
        self.assertIn('node_findings:n1',updated['refresh']['retained'])
        self.assertEqual(updated['review']['status'],'pending')
    def test_review_only_concurrent_change_is_not_overwritten(self):
        path=self.ledger(self.make_data()); f=self.f; original=w.snapshot; called=[False]
        def concurrent(p):
            result=original(p)
            if not called[0]:
                called[0]=True; f.read(); f.b['reviews']['SYNTHETIC_concurrent']={'note':'must survive'}; f.save()
            return result
        with patch.object(w,'snapshot',side_effect=concurrent):
            with self.assertRaises(ValueError): w.review_bind(f.pp,path,write_changes=True)
        self.assertIn('SYNTHETIC_concurrent',w.load(f.bp)['reviews'])
    def test_readiness_plan_and_legacy(self):
        f=self.f
        self.assertEqual(w.check(f.pp,'plan')['readiness']['sound_decisions'],{'program':'not_checked','model':'pending','media':'not_verified'})
        f.read(); f.p['config'].pop('sound_decision_contract'); f.save()
        self.assertEqual(w.check(f.pp,'draft')['readiness']['sound_decisions'],{'program':'not_enabled','model':'not_enabled','media':'not_verified'})

if __name__=='__main__': unittest.main()










