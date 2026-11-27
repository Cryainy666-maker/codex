"""C01-C20: TEST FIXTURE source oracles and current-record/export behavior only."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from test_workflow import Fixture,png,w
from production_contract import camera_meaning,frame_transform_subject,camera_review_subject


def alternate_fixture(root):
    """A different synthetic story, identities, assets, voices and current policy."""
    g=Fixture(root,fantasy=True,user_inventory=True)
    g.pid='orbital-accord-test'
    identities={'ines':'lia','narrator':'chronicler','voice_ines':'voice_lia','voice_narrator':'voice_chronicler',
       'Image1001':'Image6073','Scene2001':'Scene8044','Prop3001':'Prop9052','Audio1005':'Audio7088','HALL':'ORBITAL_GARDEN','evidence':'crystal'}
    def transform(obj):
        if isinstance(obj,dict):return {identities.get(k,k):transform(v) for k,v in obj.items()}
        if isinstance(obj,list):return [transform(v) for v in obj]
        if isinstance(obj,str):return identities.get(obj,obj.replace('Inés','Lía').replace('Narradora','Cronista'))
        return obj
    g.names={'lia':{'name':'Lía','voice':'明亮女中音，清楚轻快'},
      'chronicler':{'name':'Cronista','voice':'男声低音，舒缓清楚','role':'series_narrator'}}
    g.raw=[{'episode':1,'scenes':[{'id':'ORBITAL_GARDEN','heading_es':'INT. JARDÍN ORBITAL — AMANECER','beats':[
      {'type':'action','speaker':'','es':'Lía sostiene un cristal sellado.'},
      {'type':'vo','speaker':'chronicler','es':'El jardín no estaba vacío.'},
      {'type':'action','speaker':'','es':'Lía señala una grieta en el cristal.'},
      {'type':'dialogue','speaker':'lia','es':'Esa luz no es mía.'}]}]}]
    g.r=transform(g.r);g.b=transform(g.b)
    for obj in (g.p,g.r,g.b):obj['project_id']=g.pid
    w.write(g.script,g.raw);w.write(g.name_file,g.names)
    g.p['sources']['script']=w.ref(g.script,g.pp.parent);g.p['sources']['names']=w.ref(g.name_file,g.pp.parent)
    voice_file=g.sources/'lia_voice.wav';g.wav(voice_file,1.8)
    for item in g.r['items']:
        if item['kind']=='audio':item['file']=w.ref(voice_file,g.pp.parent);item['duration_seconds']=1.8
        item['name']=item['entity_id']
        if item.get('file'):
            for review in item['reviews'].values():review['subject_sha256']=w.digest(w.resolve(item['file'],g.pp.parent))
    w.write(g.handoff,{'protocol':'prompt-assets/1','items':w.rebase_refs(g.r['items'],g.pp.parent,g.sources)})
    g.p['sources']['assets']=w.ref(g.handoff,g.pp.parent)
    g.r['items'],g.r['upstream']=w.receive_assets(g.handoff,g.pp.parent,g.pid)
    g.b['story_units']=w.normalize_script(g.raw,g.names)
    for seg in g.b['segments']:
        seg['global_scene']='轨道花园黎明，观景门闭合，玻璃穹顶透入晨光'
        seg['continuation']['state']='晶体仍在右手，指尖保持裂纹下方' if seg is g.b['segments'][0] else w.STATE_MARKER
        for sh in seg['shots']:
            sh.update(framing='Lía手中晶体与脸部关系清楚',space='Lía仍在观景门内，晶体在右手',
                picture='Lía保持握住晶体，指尖停在裂纹下方',sfx='手指擦过晶体表面的自然摩擦声')
            sh['continuity']['end_state']='Lía仍在观景门内，右手持晶体，目光停在裂纹'
            for sp in sh['speech']:
                u=next(u for u in g.b['story_units'] if u['id']==sp['unit_id'])
                if sp['start']==0 and sp['end']<len(u['text']) and u['type']=='vo':sp['end']=10
                else:sp['end']=len(u['text'])
    for route in g.r['voice_routes']:
        route['description']=g.names[route['entity_id']]['voice']
        route['design']['description']=route['description']
        route['design']['sample_lines']=['Mira.','Estoy aquí.']
    g.p['config'].update(setting='Orbital garden at dawn; TEST FIXTURE',shot_max=4.2,
      timing_override={'scope':'all synthetic current shots','reason':'Different project current timing policy','source':w.ref(g.evidence,g.pp.parent)},
      camera_policy={'project_id':g.pid,'status':'reviewed','max_seconds':4.2,'reviewer':'SYNTHETIC current project author',
        'reason':'Orbital story current 4.2 second camera rule, no coronel inheritance','source':w.ref(g.evidence,g.pp.parent)})
    g.save();g.synthetic_auto_production=False
    return g


class ProductionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='prompt-130-')
        self.root=Path(self.tmp.name);self.f=Fixture(self.root/'fixture')
        self.f.synthetic_auto_production=False
    def tearDown(self):self.tmp.cleanup()
    def flat(self):return [(s,i,sh) for s in self.f.b['segments'] for i,sh in enumerate(s['shots'])]
    def save(self):self.f.save()
    def codes(self,stage='draft'):
        self.save();return self.f.errors(stage)
    def ledger(self):return w.load(w.resolve(self.f.p['sources']['observations'],self.f.pp.parent))
    def write_ledger(self,data):
        p=w.resolve(self.f.p['sources']['observations'],self.f.pp.parent)
        w.write(p,data);self.f.p['sources']['observations']=w.ref(p,self.f.pp.parent)
    def oracle(self,sh,**values):
        data=self.ledger();row=next(r for r in data['items'] if r['id']==sh['source_fact_id']);row.update(values)
        self.write_ledger(data)
    def triads(self):
        flat=self.flat()
        for n,(s,i,sh) in enumerate(flat):
            if n and i==0:
                prev=flat[n-1][2];nxt=flat[n+1][2] if n+1<len(flat) else None
                shared=set(prev.get('state_facts',{}).get('end',{}))&set(sh.get('state_facts',{}).get('start',{}))
                s['continuation']['handoff']={'status':'reviewed','reviewer':'SYNTHETIC external oracle',
                  'reason':'SYNTHETIC previous-end/current-start/next compared, not actual pixels',
                  'state_keys':sorted(shared),'no_shared_state_basis':'Synthetic design has no other shared typed state',
                  'subject_sha256':w.triad_subject(prev,sh,nxt,self.f.p['sources'].get('observations')),
                  'evidence':w.ref(self.f.evidence,self.f.pp.parent)}
                s['continuation']['edit_plan']={'entry_relation':sh['photography']['relation'],
                  'first_cut_target':next((w.shot_key(s,j) for j,q in enumerate(s['shots']) if q['photography']['relation']=='cut'),None),
                  'reason':'SYNTHETIC preserve the existing paper action and show the next adopted reaction'}
    def export(self,label='export'):
        self.save();p=self.root/label;r=w.build(self.f.pp,p)
        self.assertEqual(r['status'],'DRAFT_EXPORT_WRITTEN',r);self.assertEqual(w.verify_export(self.f.pp,p)['errors'],[])
        return p
    def state_pair(self,values):
        prev=self.f.b['segments'][0]['shots'][-1];cur=self.f.b['segments'][1]['shots'][0]
        prev.setdefault('state_facts',{})['end']=copy.deepcopy(values)
        cur.setdefault('state_facts',{})['start']=copy.deepcopy(values)
        self.oracle(prev,end=values);self.oracle(cur,start=values);self.triads()
        return prev,cur
    def chain(self,count=3,seconds=1.2):
        f=self.f;flat=[sh for s in f.b['segments'] for sh in s['shots']];prototype=copy.deepcopy(f.b['segments'][0])
        segments=[]
        for n,sh in enumerate(flat):
            s=copy.deepcopy(prototype);s.update(id='EP01_'+chr(65+n),label=chr(65+n),shots=[sh])
            s['continuation'].update(use=False,**{'from':None},reason='明确摄影与必要状态核对，文字测试',state='门内原持纸状态保留' if n==0 else w.STATE_MARKER)
            sh['continuity']['from']=None if n==0 else 'EP01_'+chr(64+n)+'/shot01'
            sh['continuity']['mode']='opening' if n==0 else 'continuous'
            if n<count:
                sh.update(size='中景',motion='fixed',camera='摄影机固定，不推进。',angle_key='same-declared-view',duration=seconds)
                for sp in sh['speech']:sp['window_end']=seconds
            # Camera-chain fixture: keep each source sentence inside one segment.
            if n==0 and sh.get('speech'):
                uid=sh['speech'][0]['unit_id'];sh['speech'][0]['end']=len(next(u['text'] for u in f.b['story_units'] if u['id']==uid))
            if n==1:sh['speech']=[]
            elif count==2:
                sh.update(motion='dolly_in' if n==2 else 'fixed',camera='摄影机缓慢前推。' if n==2 else '摄影机固定。')
            segments.append(s)
        f.b['segments']=segments;f.synthetic_auto_production=True;f.save();f.synthetic_auto_production=False
        for n,s in enumerate(segments[:count]):
            p=s['shots'][0]['photography'];p.update(unit_id='same-real-unit',relation='opening' if n==0 else 'continue',
                viewpoint_key='door-side',path_id='one-stable-path')
            if n:s['shots'][0]['transition']='继续当前取景，保持已完成的持纸状态'
        self.triads();self.save()
    def test_C01_source_background_visible_cannot_be_textually_offscreen(self):
        sh=self.flat()[0][2];f=self.f
        f.names['background']={'name':'Testigo','direct_description':'imageB 灰衣中年人'}
        w.write(f.name_file,f.names);f.p['sources']['names']=w.ref(f.name_file,f.pp.parent)
        self.oracle(sh,visible_ids=['ines','background']);self.triads()
        self.assertIn('SOURCE_VISIBLE_SET_CONFLICT',self.codes())
        sh['visible_ids'].append('background');self.triads();self.assertEqual(self.codes(),set())
    def test_C02_camera_side_and_facing_entity_are_separate(self):
        sh=self.flat()[0][2];expected={'ines':{'camera_side':'back','facing_entity':'narrator','depth':'foreground'}}
        sh['state_facts']={'people':copy.deepcopy(expected)};self.oracle(sh,people=expected);self.triads()
        self.assertEqual(self.codes(),set())
        sh['state_facts']['people']['ines'].update(camera_side='front',facing_entity='camera')
        self.assertIn('SOURCE_ORIENTATION_OR_POSITION_CONFLICT',self.codes())
    def test_C03_no_tail_keeps_necessary_state_and_is_legal(self):
        self.state_pair({'case.phase':'stopped','paper.holder':'ines'})
        self.f.b['segments'][1]['continuation'].update(use=False,**{'from':None},reason='手部特写切人物中近景，箱子停稳和持纸不变')
        self.assertEqual(self.codes(),set());self.export()
    def test_C04_reviewed_crop_is_legal_without_forcing_background_visible(self):
        sh=self.flat()[0][2];f=self.f
        f.names['background']={'name':'Testigo','direct_description':'imageB 灰衣中年人'}
        w.write(f.name_file,f.names);f.p['sources']['names']=w.ref(f.name_file,f.pp.parent)
        self.oracle(sh,visible_ids=['ines','background']);self.triads()
        sh['frame_transform']={'status':'reviewed','reviewer':'SYNTHETIC crop oracle','reason':'新特写确实裁去背景，背景仍留原位',
            'source_fact_id':sh['source_fact_id'],'visible_ids':['ines'],'evidence':w.ref(f.evidence,f.pp.parent)}
        sh['frame_transform']['subject_sha256']=frame_transform_subject(sh,next(r for r in self.ledger()['items'] if r['id']==sh['source_fact_id']))
        self.assertEqual(self.codes(),set())
    def test_C05_generic_tail_no_is_not_completed_triad_review(self):
        c=self.f.b['segments'][1]['continuation'];c.update(use=False,**{'from':None},reason='不使用，本段指定机位')
        c.pop('handoff');self.assertIn('BOUNDARY_TRIAD_REVIEW_REQUIRED_OR_STALE',self.codes())
        self.triads();self.assertEqual(self.codes(),set())
    def test_C06_completed_approach_does_not_restart(self):
        prev,cur=self.state_pair({'approach.phase':'completed'})
        self.assertEqual(self.codes(),set());cur['state_facts']['start']['approach.phase']='start';self.triads()
        self.assertIn('CONTINUOUS_ACTION_OR_PROP_STATE_JUMP',self.codes())
    def test_C07_card_handoff_and_later_look_are_not_advanced(self):
        prev,cur=self.state_pair({'card.holder':'receiver','look.phase':'not_yet'})
        for field,bad in [('card.holder','giver'),('look.phase','completed')]:
            with self.subTest(field=field):
                cur['state_facts']['start'][field]=bad;self.triads()
                self.assertIn('SOURCE_ACTION_STATE_CONFLICT',self.codes())
                cur['state_facts']['start'][field]={'card.holder':'receiver','look.phase':'not_yet'}[field]
    def test_C08_future_kneeling_cannot_be_backfilled_into_start(self):
        cur=self.f.b['segments'][1]['shots'][0];nxt=self.f.b['segments'][1]['shots'][1]
        cur['state_facts']={'start':{'posture':'standing'}};nxt['state_facts']={'start':{'posture':'kneeling'}}
        self.oracle(cur,start={'posture':'standing'});self.oracle(nxt,start={'posture':'kneeling'});self.triads()
        self.assertEqual(self.codes(),set());cur['state_facts']['start']['posture']='kneeling';self.triads()
        self.assertIn('SOURCE_ACTION_STATE_CONFLICT',self.codes())
    def test_C09_two_instances_can_share_reference_but_not_holder(self):
        sh=self.flat()[0][2];values={'phone_a.holder':'ines','phone_b.holder':'other'}
        self.f.names['other']={'name':'Sol','direct_description':'imageB 灰衣青年'}
        w.write(self.f.name_file,self.f.names);self.f.p['sources']['names']=w.ref(self.f.name_file,self.f.pp.parent)
        sh['state_facts']={'start':dict(values),'props':[{'instance_id':'phone_a','resource_id':'r3','holder':'ines','hand':'right'},
            {'instance_id':'phone_b','resource_id':'r3','holder':'other','hand':'left'}]}
        self.oracle(sh,start=values);self.triads();before=len(self.f.r['items'])
        self.assertEqual(self.codes(),set());self.assertEqual(len(self.f.r['items']),before)
        sh['state_facts']['start']['phone_b.holder']='ines'
        self.assertIn('SOURCE_ACTION_STATE_CONFLICT',self.codes())
    def test_C10_no_contact_does_not_jump_to_a_grip(self):
        prev,cur=self.state_pair({'hand.contact':'none','arm.phase':'suspended'})
        self.assertEqual(self.codes(),set());cur['state_facts']['start']['hand.contact']='grip';self.triads()
        self.assertIn('CONTINUOUS_ACTION_OR_PROP_STATE_JUMP',self.codes())
    def test_C11_three_segments_accumulate_whole_chain(self):
        self.chain();self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG',self.codes())
    def test_C12_same_camera_2_6_is_legal_under_current_3(self):
        self.chain(count=2,seconds=1.3);self.assertEqual(self.codes(),set())
        out=self.export();report=w.load(out/'03_源事实_连续摄影_变更保护.json')
        self.assertEqual(report['camera_units'][0]['seconds'],2.6)
    def test_C13_toggle_tail_label_or_unit_name_cannot_make_real_cut(self):
        self.chain();self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG',self.codes())
        sh=self.f.b['segments'][1]['shots'][0];sh['photography'].update(relation='cut',unit_id='just-new-label');self.triads()
        self.assertIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',self.codes())
    def revision(self):
        baseline=self.root/'SYNTHETIC-baseline.json'
        w.write(baseline,{'protocol':'prompt-protection-baseline/1','project_id':self.f.pid,'segments':copy.deepcopy(self.f.b['segments'])})
        self.f.p['sources']['protection_baseline']=w.ref(baseline,self.f.pp.parent)
        self.f.b['change_control']={'mode':'revision'}
        sh=self.flat()[0][2];sh['size']='中全景';sh['photography']['viewpoint_key']='new-real-wide-view'
        return baseline,sh
    def test_C14_current_authorization_and_sound_timing_protection(self):
        base,sh=self.revision();self.triads();self.assertIn('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED',self.codes())
        self.f.b['change_control']['camera_authorization']={'project_id':self.f.pid,'baseline_sha256':w.digest(base),
            'targets':['EP01_A/shot01'],'reason':'SYNTHETIC current scope authorizes real first view change',
            'source':w.ref(self.f.evidence,self.f.pp.parent)}
        self.assertEqual(self.codes(),set());out=self.export()
        self.assertEqual(w.load(out/'03_源事实_连续摄影_变更保护.json')['camera_changed_count'],1)
        sh['duration']=2.1;self.triads();self.assertIn('PROTECTED_SOUND_TIMING_OR_SOURCE_CHANGED',self.codes())
    def test_C15_no_generated_video_can_deliver_plan_not_generation(self):
        self.f.synthetic_auto_production=True;self.f.direct_tail();self.f.synthetic_auto_production=False;self.triads()
        self.assertEqual(self.codes(),set());out=self.export()
        text=(out/'第01集/B段/提示词.txt').read_text(encoding='utf-8')
        self.assertIn('计划',text);self.assertNotIn('已采纳视频末帧',text)
        self.f.reviews();self.assertIn('CONTINUATION_NOT_READY_FOR_GENERATION',self.codes('pre_generate'))
    def test_C16_source_reference_cannot_pose_as_generated_tail(self):
        self.f.synthetic_auto_production=True;self.f.direct_tail();self.f.synthetic_auto_production=False;self.triads()
        sh=self.f.b['segments'][0]['shots'][-1];image=self.f.r['items'][0]['file']
        self.oracle(sh,basis_type='source_frame',evidence_role='source_reference',evidence=w.rebase_refs(image,self.f.pp.parent,self.f.sources))
        c=self.f.b['segments'][1]['continuation'];c.update(status='adopted',frame=image,
            video=w.ref(self.f.evidence,self.f.pp.parent),adoption_evidence=w.ref(self.f.evidence,self.f.pp.parent),
            provenance={'project_id':self.f.pid,'role':'generated_adopted_tail','source_segment':'EP01_A'})
        self.triads();self.assertIn('SOURCE_REFERENCE_CANNOT_BE_GENERATED_TAIL',self.codes())
    def test_C17_camera_layers_subjects_negation_and_unknown_review(self):
        for text,body,optics in [('机身不动，焦点从手中名片转到下半脸。','fixed','rack_focus'),
            ('摄影机缓慢推近，保持固定门窗关系，人物不移动。','dolly_in','none'),
            ('固定机位，不推进。','fixed','none')]:
            with self.subTest(text=text):
                sh=self.flat()[1 if body=='dolly_in' else 0][2];sh.update(camera=text,motion='rack_focus' if optics=='rack_focus' else body)
                sh['photography'].update(body=body,optics=optics);self.triads();self.assertEqual(self.codes(),set())
        sh=self.flat()[0][2];sh['camera']='机身固定，同时摄影机缓慢前推。';self.triads()
        self.assertIn('CONFLICTING_CAMERA_BODY_MOTIONS',self.codes())
    def test_C18_current_claims_and_export_cannot_rehash_old_facts(self):
        self.f.b['public_claims']={'direct_tail_count':12,'all_photography_unchanged':True}
        self.assertIn('PUBLIC_CURRENT_FACT_CLAIM_WRONG',self.codes())
        self.f.b['public_claims']={'direct_tail_count':0,'no_direct_tail_count':2,'camera_changed_count':0,'all_photography_unchanged':True}
        out=self.export();q=out/'03_源事实_连续摄影_变更保护.json'
        d=w.load(q);d['direct_tail_plans']=12;w.write(q,d)
        m=w.load(out/'manifest.json');m['files']=[w.ref(w.resolve(r,out),out) for r in m['files']];w.write(out/'manifest.json',m)
        self.assertTrue(w.verify_export(self.f.pp,out)['errors'])
    def test_C19_sourced_ellipsis_allows_new_start_without_invented_action(self):
        prev,cur=self.state_pair({'call.phase':'in_progress'})
        cur['state_facts']['start']['call.phase']='ended';cur['continuity']['mode']='ellipsis'
        self.oracle(cur,start={'call.phase':'ended'});self.triads()
        self.assertIn('CONTINUOUS_ACTION_OR_PROP_STATE_JUMP',self.codes())
        cur['state_reset']={'project_id':self.f.pid,'kind':'ellipsis','reason':'SYNTHETIC source new shot already after call',
            'source':w.ref(self.f.evidence,self.f.pp.parent)}
        self.triads();self.assertEqual(self.codes(),set())
    def test_C20_other_project_limits_and_foreign_policy_rejected(self):
        self.chain();self.f.p['config']['camera_policy']['max_seconds']=4.2
        self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG',self.codes())
        self.f.p['config']['camera_policy']['max_seconds']=2.4
        self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG',self.codes())
        self.f.p['config']['camera_policy']['project_id']='foreign-coronel'
        self.assertIn('CURRENT_PROJECT_CAMERA_POLICY_REQUIRED',self.codes())
    def test_C20_full_other_story_has_new_names_codes_voice_and_config(self):
        g=alternate_fixture(self.root/'orbital')
        self.assertEqual(g.errors(),set())
        out=self.root/'orbital-export';self.assertEqual(w.build(g.pp,out)['status'],'DRAFT_EXPORT_WRITTEN')
        self.assertEqual(w.verify_export(g.pp,out)['errors'],[])
        text='\n'.join(p.read_text(encoding='utf-8') for p in out.rglob('*') if p.suffix in ('.txt','.json','.html'))
        for present in ('Lía','Image6073','Scene8044','Prop9052','Audio7088','Cronista'):self.assertIn(present,text)
        for absent in ('Gonzalo','Damián','上校','Inés','Image1001','Scene2001','Prop3001','Audio1005'):self.assertNotIn(absent,text)
        report=w.load(out/'03_源事实_连续摄影_变更保护.json')
        self.assertEqual({u['effective_limit'] for u in report['camera_units']},{3})
        old=self.f.p['config']['camera_policy'];g.p['config']['camera_policy']=old;g.save()
        self.assertIn('CURRENT_PROJECT_CAMERA_POLICY_REQUIRED',g.errors())
    def test_missing_source_is_explicit_pending_and_not_media_pass(self):
        self.f.p['sources'].pop('observations');self.triads();self.save()
        report=w.check(self.f.pp,'draft');self.assertEqual(report['errors'],[])
        self.assertIn('SOURCE_FRAME_OR_DESIGN_PENDING',{r['code'] for r in report['warnings']})
        out=self.export();self.assertFalse(w.load(out/'03_源事实_连续摄影_变更保护.json')['media_verified'])
        self.f.reviews();self.assertIn('SOURCE_FRAME_OR_DESIGN_PENDING',self.codes('pre_generate'))
    def test_changed_next_shot_or_source_bytes_invalidates_boundary(self):
        self.f.b['segments'][1]['shots'][1]['picture']+='；指尖保持原位'
        self.assertIn('BOUNDARY_TRIAD_REVIEW_REQUIRED_OR_STALE',self.codes())
        self.triads();self.assertEqual(self.codes(),set())
    def test_pending_production_template_cli_never_auto_observes_or_overwrites(self):
        self.save();out=self.root/'template.json';before=[w.digest(p) for p in (self.f.pp,self.f.rp,self.f.bp)]
        cmd=[sys.executable,'-X','utf8','-B',str(w.PACKAGE/'scripts/prompt_workflow.py'),'production-template','--project',str(self.f.pp),'--out',str(out)]
        first=subprocess.run(cmd,capture_output=True,text=True,encoding='utf-8');self.assertEqual(first.returncode,0,first.stdout+first.stderr)
        data=w.load(out);self.assertEqual(data['status'],'pending');self.assertTrue(all(x['visible_ids']==[] and x['status']=='pending' for x in data['observations']['items']))
        self.assertEqual(before,[w.digest(p) for p in (self.f.pp,self.f.rp,self.f.bp)])
        self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
    def test_unknown_body_is_reviewable_but_old_review_cannot_follow_new_text(self):
        sh=self.flat()[0][2];sh['camera']='摄影机沿现有观看关系柔和调整。';self.triads()
        self.assertEqual(self.codes(),set());self.f.reviews()
        self.assertIn('CAMERA_BODY_NEEDS_HUMAN_REVIEW',self.codes('delivery'))
        sh['photography']['unparsed_body_review']={'status':'reviewed','reviewer':'SYNTHETIC current wording reviewer',
            'reason':'Synthetic design means the body stays stable; wording does not assert another move',
            'subject_sha256':camera_review_subject(sh),'evidence':w.ref(self.f.evidence,self.f.pp.parent)}
        self.triads();self.save();self.f.reviews();self.assertEqual(self.codes('delivery'),set())
        sh['camera']='机身沿另一种观看关系柔和调整。';self.triads();self.save();self.f.reviews()
        self.assertIn('CAMERA_BODY_NEEDS_HUMAN_REVIEW',self.codes('delivery'))
    def test_current_timing_exception_is_whole_chain_and_project_scoped(self):
        self.chain();policy=self.f.p['config']['camera_policy']
        exception={'project_id':self.f.pid,'unit_id':'same-real-unit','targets':['EP01_A/shot01','EP01_B/shot01','EP01_C/shot01'],
            'max_seconds':4.0,'reason':'SYNTHETIC this current unit explicitly allowed up to four seconds','source':w.ref(self.f.evidence,self.f.pp.parent)}
        policy['exceptions']=[exception];self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG',self.codes())
        exception['targets'].pop();self.assertIn('CAMERA_EXCEPTION_SCOPE_INVALID',self.codes())
        exception['targets'].append('EP01_C/shot01');exception['project_id']='foreign'
        self.assertIn('CAMERA_EXCEPTION_SCOPE_INVALID',self.codes())
    def test_foreign_observation_ledger_cannot_be_adopted_for_this_story(self):
        data=self.ledger();data['project_id']='foreign';self.write_ledger(data);self.triads()
        self.assertIn('SOURCE_FACTS_WRONG_PROJECT_OR_PROTOCOL',self.codes())
    def test_camera_predicate_negation_and_actor_subject_do_not_become_body_motion(self):
        for text in ('机身固定，摄影机不推进。','人物缓慢推近桌边物件，机身固定。',
                     '机身固定，不变焦，不移焦，不使用慢动作。',
                     '机身固定，人物横移一步，摄影机保持原处。',
                     '摄影机固定，人物环绕桌子行走，机身不动。'):
            with self.subTest(text=text):
                meaning=camera_meaning(text)
                self.assertEqual(meaning,{'body':['fixed'],'optics':[],'time':[]})
                sh=self.flat()[0][2];sh['camera']=text;self.triads();self.assertEqual(self.codes(),set())
    def test_required_prior_state_cannot_disappear_from_both_plan_and_source_oracle(self):
        prev,cur=self.state_pair({'card.holder':'receiver'})
        self.assertEqual(self.codes(),set())
        cur['state_facts']['start']={};self.oracle(cur,start={});self.triads()
        self.f.b['segments'][1]['continuation']['handoff']['no_shared_state_basis']='无共享状态，通过。'
        self.assertIn('CONTINUITY_REQUIRED_START_STATE_MISSING',self.codes())
        cur['continuity']['mode']='scene_change'
        cur['state_reset']={'project_id':self.f.pid,'kind':'scene_change','reason':'SYNTHETIC source establishes a different scene and people',
            'source':w.ref(self.f.evidence,self.f.pp.parent)}
        self.triads();self.assertEqual(self.codes(),set())
    def test_wording_and_review_metadata_are_not_physical_camera_changes(self):
        sh=self.flat()[0][2]
        sh.update(motion='rack_focus',camera='机身不动，焦点从封口移到人物眼睛。')
        sh['photography'].update(body='fixed',optics='rack_focus');self.triads()
        base=self.root/'SYNTHETIC-wording-baseline.json'
        w.write(base,{'protocol':'prompt-protection-baseline/1','project_id':self.f.pid,'segments':copy.deepcopy(self.f.b['segments'])})
        self.f.p['sources']['protection_baseline']=w.ref(base,self.f.pp.parent);self.f.b['change_control']={'mode':'revision'}
        sh['camera']='机身固定，焦点切换，从封口移到人物眼睛。';self.triads()
        self.assertEqual(self.codes(),set());out=self.export('wording_export')
        report=w.load(out/'03_源事实_连续摄影_变更保护.json')
        self.assertEqual(report['camera_changed_count'],0);self.assertEqual(len(report['revision']['camera_wording_changes']),1)
        sh['camera']='机身不动，焦点从封口移到人物眼睛。';sh['photography']['reason']='SYNTHETIC clarify same stationary rack focus, no physical change';self.triads()
        self.assertEqual(self.codes(),set())
        sh['photography']['viewpoint_key']='different-actual-world-view';self.triads()
        self.assertIn('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED',self.codes())

    def add_visible_testigo(self,shots):
        f=self.f;f.names['background']={'name':'Testigo','direct_description':'imageB 灰衣中年人'}
        w.write(f.name_file,f.names);f.p['sources']['names']=w.ref(f.name_file,f.pp.parent)
        for sh in shots:
            sh['visible_ids']=['ines','background'];sh['photography']['subject_ids']=['ines','background']
            self.oracle(sh,visible_ids=['ines','background'])
        self.triads()

    def test_subject_order_does_not_create_revision_but_real_subject_change_does(self):
        sh=self.flat()[0][2];self.add_visible_testigo([sh]);self.assertEqual(self.codes(),set())
        base=self.root/'SYNTHETIC-subject-baseline.json'
        w.write(base,{'protocol':'prompt-protection-baseline/1','project_id':self.f.pid,'segments':copy.deepcopy(self.f.b['segments'])})
        self.f.p['sources']['protection_baseline']=w.ref(base,self.f.pp.parent);self.f.b['change_control']={'mode':'revision'}
        sh['photography']['subject_ids'].reverse();self.triads();self.assertEqual(self.codes(),set())
        out=self.export('subject_order_export')
        self.assertEqual(w.load(out/'03_源事实_连续摄影_变更保护.json')['camera_changed_count'],0)
        sh['photography']['subject_ids']=['ines'];self.triads()
        self.assertIn('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED',self.codes())
        self.f.b['change_control']['camera_authorization']={'project_id':self.f.pid,'baseline_sha256':w.digest(base),
            'targets':['EP01_A/shot01'],'reason':'SYNTHETIC genuine subject emphasis change with both still visible',
            'source':w.ref(self.f.evidence,self.f.pp.parent)}
        self.assertEqual(self.codes(),set())

    def test_subject_order_preserves_legal_continuation_and_cannot_reset_chain(self):
        self.chain(count=2,seconds=1.3);first=[sh for _,_,sh in self.flat()[:2]];self.add_visible_testigo(first)
        first[1]['photography']['subject_ids'].reverse();self.triads();self.assertEqual(self.codes(),set())
        out=self.export('subject_continue_export')
        self.assertEqual(w.load(out/'03_源事实_连续摄影_变更保护.json')['camera_units'][0]['seconds'],2.6)
        self.chain(count=3,seconds=1.2);first=[sh for _,_,sh in self.flat()[:3]];self.add_visible_testigo(first)
        for n,sh in enumerate(first[1:],1):
            sh['photography'].update(relation='cut',unit_id='false-cut-%s'%n)
            if n%2:sh['photography']['subject_ids'].reverse()
        self.triads();codes=self.codes()
        self.assertIn('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',codes)
        self.assertIn('CONTINUOUS_CAMERA_UNIT_TOO_LONG',codes)

    def test_offscreen_person_cannot_manufacture_photographic_subject(self):
        sh=self.flat()[0][2];self.add_visible_testigo([sh])
        sh['visible_ids']=['ines'];self.oracle(sh,visible_ids=['ines']);self.triads()
        self.assertIn('PHOTOGRAPHIC_SUBJECT_NOT_VISIBLE',self.codes())
        sh['photography']['subject_ids']=['ines'];self.triads();self.assertEqual(self.codes(),set())


class SpeechProtectionTests(unittest.TestCase):
    """JSON-only protection checks; no image/audio fixture is constructed."""
    def test_performance_edit_keeps_source_timing_voice_and_order_protected(self):
        import production_contract as pc
        with tempfile.TemporaryDirectory(prefix='prompt-speech-protection-') as temp:
            root=Path(temp)
            sh={'duration':2.0,'action_ids':['action_1'],'speech':[
                {'unit_id':'source_1','start':0,'end':4,'window_start':0.1,'window_end':0.8,'voice_id':'voice_1','performance':'original first expression'},
                {'unit_id':'source_2','start':0,'end':3,'window_start':0.9,'window_end':1.8,'voice_id':'voice_2','performance':'original second expression'}]}
            batch={'segments':[{'id':'EP01_A','shots':[sh]}],'change_control':{'mode':'revision'}}
            baseline=root/'baseline.json'
            w.write(baseline,{'protocol':'prompt-protection-baseline/1','project_id':'SYNTHETIC-json-only','segments':copy.deepcopy(batch['segments'])})
            project={'project_id':'SYNTHETIC-json-only','sources':{'protection_baseline':w.ref(baseline,root)}}
            original=copy.deepcopy(sh)
            def protection_codes():
                found=[]
                pc.revision_changes(project,batch,root,lambda *args:None,
                    lambda code,*args:found.append(code),{})
                return found
            sh['speech'][0]['performance']='revised restrained expression'
            self.assertNotIn('PROTECTED_SOUND_TIMING_OR_SOURCE_CHANGED',protection_codes())
            for field,value in [('unit_id','other_source'),('start',1),('end',5),
                                ('voice_id','another_voice'),('window_start',0.25),('window_end',99.0)]:
                with self.subTest(field=field):
                    sh.clear();sh.update(copy.deepcopy(original));sh['speech'][0][field]=value
                    self.assertIn('PROTECTED_SOUND_TIMING_OR_SOURCE_CHANGED',protection_codes())
            for value in [[],original['speech']+copy.deepcopy(original['speech']),list(reversed(original['speech'])),
                          None,{'performance':'wrong shape'},['wrong entry shape']]:
                with self.subTest(shape=value):
                    sh.clear();sh.update(copy.deepcopy(original));sh['speech']=value
                    self.assertIn('PROTECTED_SOUND_TIMING_OR_SOURCE_CHANGED',protection_codes())
            for field,value in [('duration',2.1),('action_ids',['another_action'])]:
                with self.subTest(field=field):
                    sh.clear();sh.update(copy.deepcopy(original));sh[field]=value
                    self.assertIn('PROTECTED_SOUND_TIMING_OR_SOURCE_CHANGED',protection_codes())


class StructuralRevisionTests(unittest.TestCase):
    """SYNTHETIC JSON-only exact source alignment; no media or automatic review."""
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='revision-alignment-')
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.pid='SYNTHETIC-r122-alignment'
        self.evidence=self.root/'authorization.txt';self.evidence.write_text('SYNTHETIC explicit silent preparation merge',encoding='utf-8')
        def shot(actions=(),speech=()):
            return {'duration':2.0,'size':'中景','action_ids':list(actions),'speech':list(speech),'sfx':'无',
                    'environment':{'kind':'scene','resource_id':'same_room'}}
        voice={'unit_id':'line1','start':0,'end':5,'voice_id':'voice1','window_start':.1,'window_end':1.9,'performance':'original'}
        self.old=[shot(speech=[voice,dict(voice,unit_id='line2')]),shot(['action1']),shot(['action2']),shot()]
        self.baseline=self.root/'original.json'
        w.write(self.baseline,{'protocol':'prompt-protection-baseline/1','project_id':self.pid,
                              'segments':[{'id':'EP01_A','episode':'01','shots':copy.deepcopy(self.old)}]})
        self.project={'project_id':self.pid,'sources':{'protection_baseline':w.ref(self.baseline,self.root)}}
        current=[copy.deepcopy(self.old[0]),copy.deepcopy(self.old[1]),copy.deepcopy(self.old[3])]
        current[1]['action_ids']=['action1','action2']
        self.authorization={'project_id':self.pid,'baseline_sha256':w.digest(self.baseline),
            'source':w.ref(self.evidence,self.root),'reason':'SYNTHETIC current permission for adjacent preparation merge',
            'shot_groups':[{'target':'EP01_A/shot01','sources':['EP01_A/shot01'],'anchor':'EP01_A/shot01'},
                           {'target':'EP01_A/shot02','sources':['EP01_A/shot02','EP01_A/shot03'],'anchor':'EP01_A/shot02'},
                           {'target':'EP01_A/shot03','sources':['EP01_A/shot04'],'anchor':'EP01_A/shot04'}]}
        self.batch={'segments':[{'id':'EP01_A','episode':'01','shots':current}],
                    'change_control':{'mode':'revision','structure_authorization':self.authorization}}

    def run_protection(self):
        import production_contract as pc
        errors=[]
        def file_check(ref,root,where):
            path=w.resolve(ref,root)
            if not path.is_file() or w.digest(path)!=ref['sha256']:errors.append('FILE_CHANGED')
            return path
        report=pc.revision_changes(self.project,self.batch,self.root,file_check,
                                  lambda code,*args:errors.append(code),{})
        return errors,report

    def test_authorized_merge_preserves_exact_source_and_current_duration(self):
        errors,report=self.run_protection()
        self.assertEqual(errors,[])
        self.assertTrue(report['protected_unchanged'])
        self.assertEqual(report['camera_changes'],[])
        self.batch['segments'][0]['shots'][0]['speech'][0]['performance']='revised actual expression'
        self.assertEqual(self.run_protection()[0],[])

    def test_absent_or_bad_authorization_keeps_strict_guard(self):
        control=self.batch['change_control'];original=copy.deepcopy(self.authorization)
        for change in [None,{},dict(original,project_id='another_project'),dict(original,baseline_sha256='0'*64),
                       dict(original,baseline_sha256=123),dict(original,reason=''),dict(original,source={'path':'missing','sha256':'0'*64})]:
            with self.subTest(change=change):
                if change is None:control.pop('structure_authorization',None)
                else:control['structure_authorization']=change
                errors,report=self.run_protection()
                self.assertTrue(errors)
                self.assertFalse(report['protected_unchanged'])
        control['structure_authorization']=original
        self.evidence.write_text('SYNTHETIC changed source bytes',encoding='utf-8')
        self.assertIn('REVISION_STRUCTURE_INVALID',self.run_protection()[0])

    def test_mapping_is_a_complete_ordered_partition(self):
        groups=copy.deepcopy(self.authorization['shot_groups'])
        cases=[None,{},[],groups[:-1],list(reversed(groups)),groups+[groups[0]],
               [dict(groups[0],target='unknown'),*groups[1:]],
               [groups[0],dict(groups[1],sources=['EP01_A/shot03','EP01_A/shot02']),groups[2]],
               [groups[0],dict(groups[1],sources=['EP01_A/shot02','EP01_A/shot02']),groups[2]],
               [groups[0],dict(groups[1],sources=['EP01_A/shot02']),groups[2]],
               [groups[0],dict(groups[1],anchor='EP01_A/shot04'),groups[2]],
               [groups[0],dict(groups[1],sources='EP01_A/shot02'),groups[2]]]
        for value in cases:
            with self.subTest(groups=value):
                self.authorization['shot_groups']=value
                self.assertIn('REVISION_STRUCTURE_INVALID',self.run_protection()[0])

    def test_duplicate_actual_targets_cannot_hide_in_dictionary_index(self):
        duplicate=copy.deepcopy(self.batch['segments'][0]);self.batch['segments'].append(duplicate)
        self.assertIn('REVISION_STRUCTURE_INVALID',self.run_protection()[0])

    def test_all_voice_fields_order_and_remaining_duration_stay_strict(self):
        shot=self.batch['segments'][0]['shots'][0];original=copy.deepcopy(shot)
        for field,value in [('unit_id','another_source'),('start',1),('end',6),('voice_id','another_owner'),
                            ('voice_ids',['other_owner']),('window_start',.2),('window_end',1.8),('type','dialogue')]:
            with self.subTest(field=field):
                shot.clear();shot.update(copy.deepcopy(original));shot['speech'][0][field]=value
                self.assertIn('PROTECTED_SOUND_TIMING_OR_SOURCE_CHANGED',self.run_protection()[0])
        for value in [[],list(reversed(original['speech'])),original['speech']+original['speech'],None]:
            with self.subTest(speech=value):
                shot.clear();shot.update(copy.deepcopy(original));shot['speech']=copy.deepcopy(value)
                self.assertIn('PROTECTED_SOUND_TIMING_OR_SOURCE_CHANGED',self.run_protection()[0])
        shot.clear();shot.update(copy.deepcopy(original));shot['duration']=2.1
        self.assertIn('PROTECTED_SOUND_TIMING_OR_SOURCE_CHANGED',self.run_protection()[0])

    def test_actions_cannot_drop_reorder_or_move_between_groups(self):
        current=self.batch['segments'][0]['shots']
        for value in [[],['action1'],['action2','action1'],['action1','action2','extra']]:
            with self.subTest(actions=value):
                current[1]['action_ids']=value
                self.assertIn('PROTECTED_SOUND_TIMING_OR_SOURCE_CHANGED',self.run_protection()[0])
        current[0]['action_ids']=['action1'];current[1]['action_ids']=['action2']
        self.assertEqual(set(current[0]['action_ids']+current[1]['action_ids']),{'action1','action2'})
        self.assertIn('PROTECTED_SOUND_TIMING_OR_SOURCE_CHANGED',self.run_protection()[0])

    def test_source_speech_effects_environment_and_reset_cannot_be_absorbed(self):
        original=w.load(self.baseline)
        cases=[('speech',copy.deepcopy(self.old[0]['speech'])),('sfx','原有自然接触声'),
               ('environment',{'kind':'scene','resource_id':'different_room'}),
               ('state_reset',{'kind':'scene_change'})]
        for field,value in cases:
            with self.subTest(field=field):
                baseline=copy.deepcopy(original);baseline['segments'][0]['shots'][2][field]=value
                w.write(self.baseline,baseline);self.project['sources']['protection_baseline']=w.ref(self.baseline,self.root)
                self.authorization['baseline_sha256']=w.digest(self.baseline)
                self.assertIn('REVISION_STRUCTURE_INVALID',self.run_protection()[0])

    def test_cross_episode_sources_are_rejected(self):
        baseline=w.load(self.baseline)
        baseline['segments'][0]['episode']='02'
        w.write(self.baseline,baseline);self.project['sources']['protection_baseline']=w.ref(self.baseline,self.root)
        self.authorization['baseline_sha256']=w.digest(self.baseline)
        self.assertIn('REVISION_STRUCTURE_INVALID',self.run_protection()[0])

    def test_first_source_reset_is_kept_only_when_it_is_the_anchor(self):
        baseline=w.load(self.baseline)
        reset={'kind':'scene_change'}
        baseline['segments'][0]['shots'][1]['state_reset']=reset
        w.write(self.baseline,baseline);self.project['sources']['protection_baseline']=w.ref(self.baseline,self.root)
        self.authorization['baseline_sha256']=w.digest(self.baseline)
        self.batch['segments'][0]['shots'][1]['state_reset']=copy.deepcopy(reset)
        self.assertEqual(self.run_protection()[0],[])
        self.authorization['shot_groups'][1]['anchor']='EP01_A/shot03'
        self.assertIn('REVISION_STRUCTURE_INVALID',self.run_protection()[0])

    def test_camera_still_needs_its_own_exact_current_authorization(self):
        current=self.batch['segments'][0]['shots'][1];current['size']='近景'
        errors,report=self.run_protection()
        self.assertIn('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED',errors)
        self.assertEqual([r['target'] for r in report['camera_changes']],['EP01_A/shot02'])
        self.batch['change_control']['camera_authorization']={'project_id':self.pid,
            'baseline_sha256':w.digest(self.baseline),'targets':['EP01_A/shot02'],
            'reason':'SYNTHETIC current camera authorization','source':w.ref(self.evidence,self.root)}
        self.assertEqual(self.run_protection()[0],[])


if __name__=='__main__':unittest.main()
