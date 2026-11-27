"""Synthetic handoff refresh; never real visual or user approval."""
import copy, unittest
from unittest.mock import patch
from pathlib import Path
from test_novel_parallel139 import NovelParallel
from test_workflow import png
import prompt_workflow as w
import asset_rebind as ar

class Rebind(unittest.TestCase):
    def setUp(self):
        NovelParallel.setUp(self)
        self.room1=self.root/'S1_客厅_v01.png';self.room1.write_bytes(png((20,40,60)))
        self.room2=self.root/'S1_客厅_v02.png';self.room2.write_bytes(png((30,60,90)))
        self.phone=self.root/'P1_手机_v01.png';self.phone.write_bytes(png((80,60,20)))
        self.old=self.root/'old-handoff.json';self.new=self.root/'new-handoff.json'
        self.make_handoff(self.old,'v01',self.room1,'MEDIA1')
        self.make_handoff(self.new,'v02',self.room2,'MEDIA2')
        self.task=self.root/'external-task';w.init_task(self.task,'synthetic-new-play',self.script,self.names,self.old,self.decision, language='es', speech_output=w.GENERATED_SPEECH)
        self.pp=self.task/'project.json'
        self.mapping=self.root/'mapping.json';w.write(self.mapping,{'protocol':'prompt-asset-rebind-map/1','project_id':'synthetic-new-play','mappings':[{'prompt_resource_id':'room','old_asset_resource_id':'MEDIA1','new_asset_resource_id':'MEDIA2'}]})
    def make_handoff(self,path,version,image,media_id):
        sha=w.digest(image); evidence=w.ref(self.decision,self.root)
        review={k:{'status':'pass','reviewer':'SYNTHETIC','subject_sha256':sha,'evidence':evidence,'scope':'Synthetic bytes only'} for k in ('technical','visual')}
        item={'id':media_id,'entity_id':'room','state_id':'source','kind':'scene','code':'INTERNAL1','name':'room','version':version,
              'file':w.ref(image,self.root),'selection':'adopted','usage':['episode:01'],'reviews':review}
        req={'id':'REQ1','entity_id':'room','state_id':'source','kind':'scene','disposition':'reuse','resource_ids':[media_id],
             'prompt_resource_id':'room','formal_prompt_code':'S1','short_name':'客厅','planned_version':version,'planned_extension':'.png',
             'episodes':['01','02'],'source_ids':['script'],'source_locator':'synthetic','producer':'system','purpose':'fixture','reason':'fixture'}
        report={'status':'STRUCTURE_PASS','errors':[],'technical_inspections':[{'resource_id':media_id,'requirement_id':'REQ1','format':'PNG','decoded':True,'subject_sha256':sha}]}
        ps=w.digest(self.phone)
        other={'id':'PHONE','entity_id':'phone','state_id':'source','kind':'prop','code':'INTERNAL2','name':'phone','version':'v01',
             'file':w.ref(self.phone,self.root),'selection':'adopted','usage':['episode:01'],'reviews':{k:dict(v,subject_sha256=ps) for k,v in review.items()}}
        other_req={'id':'REQ2','entity_id':'phone','state_id':'source','kind':'prop','disposition':'reuse','resource_ids':['PHONE'],
             'prompt_resource_id':'phone','formal_prompt_code':'P1','short_name':'手机','planned_version':'v01','planned_extension':'.png',
             'episodes':['01'],'source_ids':['script'],'source_locator':'synthetic','producer':'system','purpose':'fixture','reason':'fixture'}
        report['technical_inspections'].append({'resource_id':'PHONE','requirement_id':'REQ2','format':'PNG','decoded':True,'subject_sha256':ps})
        raw={'protocol':'drama-flow/1','project_id':'synthetic-new-play','mode':'production',
             'project':{'project_id':'synthetic-new-play','settings':{'image_code_schema':'compact/1'},'sources':[{'id':'script','sha256':w.digest(self.script)}]},
             'resources':{'items':[item,other],'requirements':[req,other_req]},'report':report}
        w.write(path,raw)
    def test_scoped_rebind_keeps_internal_ids_and_detects_stale_review(self):
        before=w.digest(self.old); result=ar.rebind(w,self.pp,self.new,self.mapping,self.root/'preview.json')
        self.assertEqual(result['changed'][0]['code'],'S1'); self.assertEqual(w.digest(self.old),before)
        result=ar.rebind(w,self.pp,self.new,self.mapping,self.root/'commit.json',True)
        self.assertEqual(result['status'],'ASSET_REBOUND_REVIEW_REQUIRED')
        _,p,_,r,_,_=w.read_task(self.pp);self.assertEqual(r['items'][0]['id'],'room');self.assertEqual(r['items'][0]['asset_resource_id'],'MEDIA2')
        self.assertEqual(r['items'][0]['code'],'S1');self.assertEqual(r['items'][0]['version'],'v02');self.assertEqual(r['code_design']['status'],'pending')
        expected,upstream=w.receive_assets(self.new,self.pp.parent,'synthetic-new-play')
        self.assertEqual(w.upstream_fact_errors(p,r,expected,upstream,self.pp.parent),[])
        self.assertEqual(w.digest(self.old),before)
    def test_missing_asset_handoff_initializes_pending_and_rebinds_same_code(self):
        missing=w.load(self.old); missing['resources']['items']=[x for x in missing['resources']['items'] if x['id']!='MEDIA1']
        missing['resources']['requirements'][0]['resource_ids']=[]; missing['report']['status']='BLOCKED'
        missing_path=self.root/'missing-handoff.json'; w.write(missing_path,missing)
        task=self.root/'missing-task'; w.init_task(task,'synthetic-new-play',self.script,self.names,missing_path,self.decision, language='es', speech_output=w.GENERATED_SPEECH)
        pp,p,rp,r,bp,b=w.read_task(task/'project.json')
        self.assertEqual([(x['id'],x['code'],x['file']) for x in r['pending_images']],[('room','S1',None)])
        self.assertEqual(r['pending_images'][0]['proposed_filename'],'S1_客厅_v01.png')
        mapping=self.root/'pending-map.json';w.write(mapping,{'protocol':'prompt-asset-rebind-map/1','project_id':'synthetic-new-play','mappings':[{'prompt_resource_id':'room','old_asset_resource_id':None,'new_asset_resource_id':'MEDIA1'}]})
        ar.rebind(w,pp,self.old,mapping,self.root/'pending-result.json',True)
        _,_,_,updated,_,_=w.read_task(pp); self.assertEqual(updated['pending_images'],[])
        row=next(x for x in updated['items'] if x['id']=='room'); self.assertEqual((row['code'],row['version'],row['asset_resource_id']),('S1','v01','MEDIA1'))
    def test_local_pending_from_empty_inventory_can_bind_real_handoff(self):
        # Existing writing task began with user inventory; its locally planned pending is not upstream data.
        inventory=self.root/'local-inventory.json'
        phone={'id':'phone','entity_id':'phone','state_id':'source','kind':'prop','code':'P1','name':'手机','version':'v01',
            'file':w.ref(self.phone,self.root),'selection':'adopted','usage':['episode:01'],'reviews':{}}
        w.write(inventory,{'protocol':'prompt-assets/1','project_id':'synthetic-new-play','items':[phone]})
        task=self.root/'local-pending-task';w.init_task(task,'synthetic-new-play',self.script,self.names,inventory,self.decision, language='es', speech_output=w.GENERATED_SPEECH)
        pp,p,rp,r,bp,b=w.read_task(task/'project.json')
        r['pending_images']=[{'id':'room','entity_id':'room','state_id':'source','kind':'scene','code':'S1','name':'客厅','short_name':'客厅','version':'v01','planned_extension':'.png','proposed_filename':'S1_客厅_v01.png','selection':'pending','file':None,'usage':['episode:01','episode:02']}]
        w.save_task(pp,p,rp,r,bp,b); before=w.digest(bp); phone_before=copy.deepcopy(r['items'][0])
        mapping=self.root/'local-map.json';w.write(mapping,{'protocol':'prompt-asset-rebind-map/1','project_id':'synthetic-new-play','mappings':[{'prompt_resource_id':'room','old_asset_resource_id':None,'new_asset_resource_id':'MEDIA1'}]})
        ar.rebind(w,pp,self.old,mapping,self.root/'local-result.json',True)
        _,p,_,r,_,_=w.read_task(pp); self.assertEqual(w.digest(bp),before)
        self.assertEqual(r['pending_images'],[]); row=next(x for x in r['items'] if x['id']=='room')
        self.assertEqual((row['code'],row['asset_resource_id'],row['asset_code']),('S1','MEDIA1','INTERNAL1'))
        self.assertEqual(w.resolve(p['sources']['assets'],pp.parent),inventory)
        self.assertEqual(next(x for x in r['items'] if x['id']=='phone'),phone_before)
        self.assertEqual(w.resolve(p['sources']['asset_binding'],pp.parent),self.old)
        mapping2=self.root/'local-map-v02.json';w.write(mapping2,{'protocol':'prompt-asset-rebind-map/1','project_id':'synthetic-new-play','mappings':[{'prompt_resource_id':'room','old_asset_resource_id':'MEDIA1','new_asset_resource_id':'MEDIA2'}]})
        ar.rebind(w,pp,self.new,mapping2,self.root/'local-result-v02.json',True)
        _,p,_,r,_,_=w.read_task(pp);self.assertEqual(w.digest(bp),before)
        self.assertEqual(next(x for x in r['items'] if x['id']=='phone'),phone_before)
        row=next(x for x in r['items'] if x['id']=='room');self.assertEqual((row['code'],row['version'],row['asset_resource_id']),('S1','v02','MEDIA2'))
        self.assertEqual(w.resolve(p['sources']['assets'],pp.parent),inventory)
        self.assertEqual(w.resolve(p['sources']['asset_binding'],pp.parent),self.new)
        ar.validate_binding(w,p,r,pp.parent)
        p.pop('asset_binding');p['sources'].pop('asset_binding');w.save_task(pp,p,pp.parent/'resources.json',r,pp.parent/'batch.json',w.load(pp.parent/'batch.json'))
        report=w.check(pp,'plan')
        self.assertTrue(any('ASSET_BINDING_PROTOCOL_REQUIRED' in str(x) for x in report['errors']),report)


    def test_unaffected_bound_file_can_remain_at_previous_equal_bytes_path(self):
        task=self.root/'two-local';w.init_task(task,'synthetic-new-play',self.script,self.names,self.assets,self.decision, language='es', speech_output=w.GENERATED_SPEECH)
        pp,p,rp,r,bp,b=w.read_task(task/'project.json')
        def pending(rid,kind,code,name,episodes):
            return {'id':rid,'entity_id':rid,'state_id':'source','kind':kind,'code':code,'name':name,'short_name':name,'version':'v01','planned_extension':'.png','proposed_filename':f'{code}_{name}_v01.png','selection':'pending','file':None,'usage':['episode:'+e for e in episodes]}
        r['pending_images']=[pending('room','scene','S1','客厅',['01','02']),pending('phone','prop','P1','手机',['01'])]
        w.save_task(pp,p,rp,r,bp,b)
        m=self.root/'two-map.json';w.write(m,{'protocol':'prompt-asset-rebind-map/1','project_id':'synthetic-new-play','mappings':[{'prompt_resource_id':'room','old_asset_resource_id':None,'new_asset_resource_id':'MEDIA1'},{'prompt_resource_id':'phone','old_asset_resource_id':None,'new_asset_resource_id':'PHONE'}]})
        ar.rebind(w,pp,self.old,m,self.root/'two-first.json',True)
        before=next(x for x in w.read_task(pp)[3]['items'] if x['id']=='phone')
        moved=self.root/'new-export';moved.mkdir();new_phone=moved/self.phone.name;new_phone.write_bytes(self.phone.read_bytes())
        data=w.load(self.new); next(x for x in data['resources']['items'] if x['id']=='PHONE')['file']=w.ref(new_phone,self.root)
        new_handoff=self.root/'new-relocated.json';w.write(new_handoff,data)
        m2=self.root/'two-map-v02.json';w.write(m2,{'protocol':'prompt-asset-rebind-map/1','project_id':'synthetic-new-play','mappings':[{'prompt_resource_id':'room','old_asset_resource_id':'MEDIA1','new_asset_resource_id':'MEDIA2'}]})
        ar.rebind(w,pp,new_handoff,m2,self.root/'two-second.json',True)
        _,p,_,r,_,_=w.read_task(pp);self.assertEqual(next(x for x in r['items'] if x['id']=='phone'),before)
        ar.validate_binding(w,p,r,pp.parent)
        self.phone.write_bytes(b'damaged')
        with self.assertRaisesRegex(ValueError,'ASSET_BINDING_FILE_CHANGED'): ar.validate_binding(w,p,r,pp.parent)
    def test_local_pending_binding_changes_only_actual_consumers(self):
        task=self.root/'local-four';w.init_task(task,'synthetic-new-play',self.script,self.names,self.assets,self.decision, language='es', speech_output=w.GENERATED_SPEECH)
        pp,p,rp,r,bp,b=w.read_task(task/'project.json')
        r['pending_images']=[{'id':'room','entity_id':'room','state_id':'source','kind':'scene','code':'S1','name':'客厅','short_name':'客厅','version':'v01','planned_extension':'.png','proposed_filename':'S1_客厅_v01.png','selection':'pending','file':None,'usage':['episode:01','episode:02']}]
        b['segments']=[{'id':'EP01_'+label,'episode':'01','label':label,'shots':[{'resource_ids':['room'] if i==0 else [],'context_resource_ids':[],'speech':[],'action_ids':[]}]} for i,label in enumerate('ABCD')]
        w.save_task(pp,p,rp,r,bp,b);before=[w.snapshot(pp,'EP01_'+x) for x in 'ABCD']
        mapping=self.root/'local-four-map.json';w.write(mapping,{'protocol':'prompt-asset-rebind-map/1','project_id':'synthetic-new-play','mappings':[{'prompt_resource_id':'room','old_asset_resource_id':None,'new_asset_resource_id':'MEDIA1'}]})
        ar.rebind(w,pp,self.old,mapping,self.root/'local-four-report.json',True)
        after=[w.snapshot(pp,'EP01_'+x) for x in 'ABCD']
        self.assertNotEqual(before[0],after[0]);self.assertNotEqual(before[1],after[1]);self.assertEqual(before[3],after[3])
        pp,p,rp,r,bp,b=w.read_task(pp);r['items'][0]['entity_id']='someone-else';w.save_task(pp,p,rp,r,bp,b)
        pp,p,rp,r,bp,b=w.read_task(pp)
        with self.assertRaisesRegex(ValueError,'ASSET_BINDING_FACT_CHANGED'): ar.validate_binding(w,p,r,pp.parent)
    def test_local_snapshots_only_change_consumers_and_neighbours(self):
        pp,p,rp,r,bp,b=w.read_task(self.pp)
        b['segments']=[{'id':'EP01_'+label,'episode':'01','label':label,'shots':[{'resource_ids':['room'] if i==0 else [],'context_resource_ids':[],'speech':[],'action_ids':[]}]} for i,label in enumerate('ABCD')]
        w.save_task(pp,p,rp,r,bp,b)
        before=[w.snapshot(self.pp,'EP01_'+x) for x in 'ABCD']
        ar.rebind(w,self.pp,self.new,self.mapping,self.root/'commit.json',True)
        after=[w.snapshot(self.pp,'EP01_'+x) for x in 'ABCD']
        self.assertNotEqual(before[0],after[0]);self.assertNotEqual(before[1],after[1])
        self.assertEqual(before[3],after[3])
    def test_rebind_transaction_rejects_race_without_container_changes(self):
        before=[w.digest(self.task/x) for x in ('project.json','resources.json','batch.json')]
        original=w.batch_runtime.save_containers
        def mutate(*args,**kwargs):
            self.new.write_text(self.new.read_text(encoding='utf8')+' ',encoding='utf8')
            return original(*args,**kwargs)
        with patch.object(w.batch_runtime,'save_containers',side_effect=mutate):
            with self.assertRaisesRegex(ValueError,'TASK_EXTERNAL_INPUT_CHANGED'): ar.rebind(w,self.pp,self.new,self.mapping,self.root/'race.json',True)
        self.assertEqual(before,[w.digest(self.task/x) for x in ('project.json','resources.json','batch.json')])
    def test_mapping_identity_and_scope_fail_without_task_changes(self):
        before=[w.digest(self.task/x) for x in ('project.json','resources.json','batch.json')]
        altered=w.load(self.new); altered['resources']['items'][1]['usage']=['episode:02']; w.write(self.new,altered)
        with self.assertRaisesRegex(ValueError,'OUT_OF_SCOPE_CHANGED'): ar.rebind(w,self.pp,self.new,self.mapping,self.root/'scope.json',True)
        self.make_handoff(self.new,'v02',self.room2,'MEDIA2')
        wrong=w.load(self.mapping);wrong['mappings'][0]['new_asset_resource_id']='BAD';w.write(self.mapping,wrong)
        with self.assertRaisesRegex(ValueError,'MAPPING_CONFLICT'): ar.rebind(w,self.pp,self.new,self.mapping,self.root/'bad.json',True)
        good=w.load(self.mapping);good['mappings'][0]['new_asset_resource_id']='MEDIA2';w.write(self.mapping,good)
        altered=w.load(self.new);altered['resources']['items'][0]['entity_id']='someone-else';w.write(self.new,altered)
        with self.assertRaisesRegex(ValueError,'ENTITY_STATE_MISMATCH'): ar.rebind(w,self.pp,self.new,self.mapping,self.root/'bad2.json',True)
        self.assertEqual(before,[w.digest(self.task/x) for x in ('project.json','resources.json','batch.json')])

if __name__=='__main__': unittest.main()
