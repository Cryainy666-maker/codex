"""Controlled handoff replacement; structural checks do not certify media."""
import copy
from pathlib import Path
import image_naming
import novel_parallel

VISUAL={'character','animal','scene','prop','group'}

def normalize_export(raw):
    raw=copy.deepcopy(raw)
    if raw.get('protocol')!='drama-flow/1' or raw.get('project',{}).get('settings',{}).get('image_code_schema')!='compact/1':
        return raw
    if raw.get('project',{}).get('project_id') != raw.get('project_id'): raise ValueError('ASSET_HANDOFF_PROJECT_IDENTITY_MISMATCH')
    block=raw.get('resources',{}); items=block.get('items'); reqs=block.get('requirements')
    if not isinstance(items,list) or not isinstance(reqs,list): raise ValueError('ASSET_HANDOFF_REQUIREMENTS_REQUIRED')
    by_id={x.get('id'):x for x in items if isinstance(x,dict)}
    if len(by_id)!=len(items) or any(not isinstance(k,str) or not k.strip() for k in by_id): raise ValueError('ASSET_HANDOFF_ITEM_ID_INVALID')
    mapped={}; prompt_ids=set(); pending=[]; unselected=set()
    for req in reqs:
        if req.get('disposition')=='describe': continue
        if req.get('kind') not in VISUAL: continue
        ids=req.get('resource_ids'); pid=req.get('prompt_resource_id')
        if not isinstance(ids,list) or len(ids)!=len(set(ids)) or not isinstance(pid,str) or not pid.strip() or pid in prompt_ids:
            raise ValueError('ASSET_HANDOFF_EXPLICIT_ONE_TO_ONE_MAPPING_REQUIRED')
        expected=image_naming.planned_filename(req); prompt_ids.add(pid)
        candidates=[]
        for mid in ids:
            item=by_id.get(mid)
            if not item or mid in mapped or mid in unselected or any(item.get(k)!=req.get(k) for k in ('entity_id','state_id','kind')):
                raise ValueError('ASSET_HANDOFF_ENTITY_STATE_MISMATCH')
            if item.get('selection')=='adopted': candidates.append(mid)
            else: unselected.add(mid)
        if len(candidates)>1: raise ValueError('ASSET_HANDOFF_MULTIPLE_ADOPTED')
        if not candidates:
            pending.append({'id':pid,'entity_id':req['entity_id'],'state_id':req['state_id'],'kind':req['kind'],
                'code':req['formal_prompt_code'],'name':req['short_name'],'short_name':req['short_name'],
                'version':req['planned_version'],'planned_extension':req['planned_extension'],
                'proposed_filename':expected,'selection':'pending','file':None,
                'usage':['episode:'+str(e).zfill(2) for e in req.get('episodes',[])]})
            continue
        mid=candidates[0];item=by_id[mid];f=item.get('file') or {}
        if item.get('version')!=req.get('planned_version') or Path(f.get('path','')).name!=expected:
            raise ValueError('ASSET_HANDOFF_FILE_NAME_OR_VERSION_MISMATCH')
        mapped[mid]=req
    result=[]; retained=[]
    for item in items:
        if item.get('kind') in VISUAL:
            req=mapped.get(item.get('id'))
            if req is None:
                if item.get('id') in unselected or item.get('selection') in ('retained','rejected','hold','HOLD'):
                    retained.append(item); continue
                raise ValueError('ASSET_HANDOFF_UNMAPPED_VISUAL')
            item['asset_resource_id']=item['id'];item['id']=req['prompt_resource_id']
            item['asset_code']=item.get('code');item['code']=req['formal_prompt_code']
            item['name']=item['short_name']=req['short_name'];item['planned_extension']=req['planned_extension']
            item['proposed_filename']=image_naming.planned_filename(req)
        result.append(item)
    current_ids=[x.get('id') for x in result]+[x.get('id') for x in pending]
    if len(current_ids)!=len(set(current_ids)): raise ValueError('ASSET_HANDOFF_PROMPT_ID_COLLISION')
    block['items']=result
    block['prompt_retained_visuals']=retained
    block['prompt_pending_images']=pending
    return raw

def by_content(value):
    if isinstance(value,list): return [by_content(x) for x in value]
    if isinstance(value,dict):
        return {k:by_content(v) for k,v in value.items() if not (k=='path' and 'sha256' in value)}
    return value

def guard_refs(api,value,root,guarded):
    if isinstance(value,list):
        for item in value: guard_refs(api,item,root,guarded)
    elif isinstance(value,dict):
        if 'path' in value and 'sha256' in value:
            q=api.resolve(value,root)
            if not q.is_file() or api.digest(q)!=value['sha256']: raise ValueError('ASSET_REBIND_REFERENCED_FILE_CHANGED:'+str(q))
            guarded[str(q)]=value['sha256']
        else:
            for item in value.values(): guard_refs(api,item,root,guarded)

def rebind(api,project_path,handoff,mapping,out,yes=False):
    p,project,rp,resources,bp,batch=api.read_task(project_path)
    captured={q:api.digest(p.parent/q) for q in ('project.json','resources.json','batch.json')}
    if any(api.load(p.parent/name)!=obj for name,obj in (('project.json',project),('resources.json',resources),('batch.json',batch))): raise ValueError('ASSET_REBIND_INPUT_CHANGED')
    if api.digest(rp)!=project['resources']['sha256'] or api.digest(bp)!=project['batch']['sha256']: raise ValueError('ASSET_REBIND_CONTAINER_STALE')
    if project.get('visual_code_scheme')!='compact/1': raise ValueError('ASSET_REBIND_COMPACT_REQUIRED')
    source_path=api.resolve(project['sources']['assets'],p.parent)
    if project.get('asset_binding') or api.load(source_path).get('protocol')=='prompt-assets/1':
        return bind_local_pending(api,p,project,rp,resources,bp,batch,handoff,mapping,out,yes)
    map_path=Path(mapping).resolve(); map_sha=api.digest(map_path); map_data=api.load(map_path)
    if map_data.get('protocol')!='prompt-asset-rebind-map/1' or map_data.get('project_id')!=project['project_id'] or not isinstance(map_data.get('mappings'),list): raise ValueError('ASSET_REBIND_MAPPING_INVALID')
    entries=map_data['mappings']; ids=[x.get('prompt_resource_id') for x in entries if isinstance(x,dict)]
    if not ids or len(ids)!=len(entries) or len(ids)!=len(set(ids)) or any(not isinstance(x,str) or not x.strip() for x in ids) or any(not isinstance(row.get('new_asset_resource_id'),str) or not row['new_asset_resource_id'].strip() or (row.get('old_asset_resource_id') is not None and (not isinstance(row['old_asset_resource_id'],str) or not row['old_asset_resource_id'].strip())) for row in entries): raise ValueError('ASSET_REBIND_SCOPE_REQUIRED')
    old_path=api.resolve(project['sources']['assets'],p.parent);old_sha=project['sources']['assets']['sha256'];new_path=Path(handoff).resolve()
    if not old_path.is_file() or api.digest(old_path)!=project['sources']['assets']['sha256']: raise ValueError('ASSET_REBIND_OLD_HANDOFF_STALE')
    if not new_path.is_file() or new_path==old_path: raise ValueError('ASSET_REBIND_NEW_HANDOFF_REQUIRED')
    guarded={str(old_path):old_sha,str(map_path):map_sha}
    for role in ('script','names'):
        ref=project.get('sources',{}).get(role,{})
        if not isinstance(ref,dict) or not ref.get('path') or not ref.get('sha256'): raise ValueError('ASSET_REBIND_SOURCE_REQUIRED:'+role)
        q=api.resolve(ref,p.parent)
        if not q.is_file() or api.digest(q)!=ref['sha256']: raise ValueError('ASSET_REBIND_SOURCE_CHANGED:'+role)
        guarded[str(q)]=ref['sha256']
    new_sha=api.digest(new_path); raw=api.load(new_path)
    if raw.get('protocol')!='drama-flow/1' or raw.get('mode')!='production' or raw.get('project_id')!=project['project_id'] or raw.get('report',{}).get('status')!='STRUCTURE_PASS' or raw.get('report',{}).get('errors'):
        raise ValueError('ASSET_REBIND_REVIEWED_EXPORT_REQUIRED')
    guarded[str(new_path)]=new_sha
    declared=[x for x in raw.get('project',{}).get('sources',[]) if x.get('id')=='script']
    if len(declared)!=1 or declared[0].get('sha256')!=project.get('sources',{}).get('script',{}).get('sha256'): raise ValueError('ASSET_REBIND_SCRIPT_MISMATCH')
    old_items,old_upstream=api.receive_assets(old_path,p.parent,project['project_id'])
    new_items,new_upstream=api.receive_assets(new_path,p.parent,project['project_id'])
    problems=api.upstream_fact_errors(project,resources,old_items,old_upstream,p.parent)
    if problems: raise ValueError('ASSET_REBIND_OLD_FACTS_CHANGED:'+str(problems))
    pending_old={x.get('id'):x for x in old_upstream.get('planned_pending_images',[])}
    pending_new={x.get('id'):x for x in new_upstream.get('planned_pending_images',[])}
    old={x.get('id'):x for x in old_items};new={x.get('id'):x for x in new_items}
    if set(old)&set(pending_old) or set(new)&set(pending_new): raise ValueError('ASSET_REBIND_RESOURCE_SET_CHANGED')
    old.update(pending_old);new.update(pending_new)
    guard_refs(api,new_items,p.parent,guarded); guard_refs(api,new_upstream.get('requirements',[]),p.parent,guarded)
    if len(old)!=len(old_items)+len(pending_old) or len(new)!=len(new_items)+len(pending_new) or set(old)!=set(new) or not set(ids)<=set(old): raise ValueError('ASSET_REBIND_RESOURCE_SET_CHANGED')
    for rid in old:
        if rid not in ids:
            if by_content(old[rid])!=by_content(new[rid]): raise ValueError('ASSET_REBIND_OUT_OF_SCOPE_CHANGED:'+str(rid))
            continue
        a,z=old[rid],new[rid]
        declaration=next(x for x in entries if x['prompt_resource_id']==rid)
        if declaration.get('old_asset_resource_id')!=a.get('asset_resource_id') or declaration.get('new_asset_resource_id')!=z.get('asset_resource_id'): raise ValueError('ASSET_REBIND_MAPPING_CONFLICT:'+str(rid))
        if a.get('kind') not in VISUAL or any(a.get(k)!=z.get(k) for k in ('id','entity_id','state_id','kind','code')): raise ValueError('ASSET_REBIND_IDENTITY_OR_CODE_CHANGED:'+str(rid))
        if rid in pending_old:
            current=[x for x in resources.get('pending_images',[]) if x.get('id')==rid]
            if len(current)!=1 or by_content(current[0])!=by_content(a) or any(x.get('id')==rid for x in resources.get('items',[])):
                raise ValueError('ASSET_REBIND_PENDING_CHANGED:'+str(rid))
        if z.get('selection')!='adopted' or not isinstance(z.get('file'),dict): raise ValueError('ASSET_REBIND_CURRENT_FILE_REQUIRED')
        reqs=[q for q in raw.get('resources',{}).get('requirements',[]) if q.get('prompt_resource_id')==rid]
        if len(reqs)!=1: raise ValueError('ASSET_REBIND_REQUIREMENT_MAPPING_INVALID')
        inspection=[x for x in raw['report'].get('technical_inspections',[]) if x.get('requirement_id')==reqs[0].get('id') and x.get('resource_id')==z.get('asset_resource_id') and x.get('subject_sha256')==(z.get('file') or {}).get('sha256') and x.get('decoded') is True]
        if len(inspection)!=1: raise ValueError('ASSET_REBIND_TECHNICAL_INSPECTION_REQUIRED')
        formats={'.png':'PNG','.jpg':'JPEG','.jpeg':'JPEG','.gif':'GIF','.bmp':'BMP','.tif':'TIFF','.tiff':'TIFF','.webp':'WEBP'}
        if inspection[0].get('format')!=formats.get(Path(z['file']['path']).suffix.lower()): raise ValueError('ASSET_REBIND_FORMAT_MISMATCH')
        for key in ('technical','visual'):
            review=z.get('reviews',{}).get(key,{})
            if review.get('status')!='pass' or review.get('subject_sha256')!=(z.get('file') or {}).get('sha256') or not review.get('reviewer') or not isinstance(review.get('evidence'),dict):
                raise ValueError('ASSET_REBIND_ASSET_REVIEW_REQUIRED')
            ev=api.resolve(review['evidence'],p.parent)
            if not ev.is_file() or api.digest(ev)!=review['evidence'].get('sha256'): raise ValueError('ASSET_REBIND_ASSET_REVIEW_STALE')
            guarded[str(ev)]=review['evidence']['sha256']

        file=api.resolve(z['file'],p.parent)
        if not file.is_file() or api.digest(file)!=z['file'].get('sha256'): raise ValueError('ASSET_REBIND_FILE_CHANGED')
        guarded[str(file)]=z['file']['sha256']
        oldv,newv=a.get('version'),z.get('version')
        import re
        if not isinstance(oldv,str) or not isinstance(newv,str) or not re.fullmatch(r'v[0-9]{2,}',oldv) or not re.fullmatch(r'v[0-9]{2,}',newv) or (int(newv[1:])<int(oldv[1:]) if rid in pending_old else int(newv[1:])<=int(oldv[1:])): raise ValueError('ASSET_REBIND_VERSION_NOT_NEWER')
    # Only selected requirement records may change; their identity, stable prompt ID and formal code may not.
    old_reqs={x.get('id'):x for x in old_upstream.get('requirements',[])};new_reqs={x.get('id'):x for x in new_upstream.get('requirements',[])}
    if set(old_reqs)!=set(new_reqs): raise ValueError('ASSET_REBIND_REQUIREMENT_SET_CHANGED')
    for rid,req in old_reqs.items():
        other=new_reqs[rid]; target=req.get('prompt_resource_id') in ids
        if not target and by_content(req)!=by_content(other): raise ValueError('ASSET_REBIND_REQUIREMENT_OUT_OF_SCOPE:'+str(rid))
        if target and any(req.get(k)!=other.get(k) for k in ('id','entity_id','state_id','kind','prompt_resource_id','formal_prompt_code','episodes','source_ids','source_locator','short_name','producer','disposition','purpose','reason')):
            raise ValueError('ASSET_REBIND_REQUIREMENT_IDENTITY_CHANGED:'+str(rid))
    for key in set(old_upstream)|set(new_upstream):
        if key not in ('requirements','source_report','retained_visuals','planned_pending_images') and by_content(old_upstream.get(key))!=by_content(new_upstream.get(key)): raise ValueError('ASSET_REBIND_UPSTREAM_SCOPE_CHANGED:'+key)
    if {k:by_content(v) for k,v in pending_old.items() if k not in ids}!={k:by_content(v) for k,v in pending_new.items() if k not in ids}: raise ValueError('ASSET_REBIND_PENDING_SCOPE_CHANGED')
    old_hist={x.get('id'):x for x in old_upstream.get('retained_visuals',[])}
    new_hist={x.get('id'):x for x in new_upstream.get('retained_visuals',[])}
    old_raw=api.load(old_path); old_raw_items={x.get('id'):x for x in old_raw.get('resources',{}).get('items',[])}
    allowed={old[rid].get('asset_resource_id') for rid in ids}-{None}
    if set(new_hist)-set(old_hist)-allowed or set(old_hist)-set(new_hist): raise ValueError('ASSET_REBIND_HISTORY_SCOPE_CHANGED')
    for key,row in new_hist.items():
        before=old_hist.get(key)
        if before is None:
            before=old_raw_items.get(key)
            if not before: raise ValueError('ASSET_REBIND_HISTORY_MISSING')
            before=api.rebase_refs(before,old_path.parent,p.parent);before['selection']='retained'
        if by_content(before)!=by_content(row): raise ValueError('ASSET_REBIND_HISTORY_CHANGED:'+str(key))
    guard_refs(api,list(new_hist.values()),p.parent,guarded)
    updated=copy.deepcopy(resources);updated['items']=[copy.deepcopy(new[x['id']]) if x.get('id') in ids else x for x in resources['items']]
    updated['items'].extend(copy.deepcopy(new[rid]) for rid in ids if rid in pending_old)
    updated['pending_images']=[x for x in updated.get('pending_images',[]) if x.get('id') not in ids]
    updated['upstream']=new_upstream
    project=copy.deepcopy(project);project['sources']['assets']=api.ref(new_path,p.parent)
    updated['code_design']=api.code_template(project,updated,p.parent)
    report={'protocol':'prompt-asset-rebind/1','status':'ASSET_REBIND_PREVIEW_NOT_REVIEWED','project_id':project['project_id'],'changed':[
        {'prompt_resource_id':rid,'old_asset_resource_id':old[rid].get('asset_resource_id'),'new_asset_resource_id':new[rid].get('asset_resource_id'),'code':old[rid]['code'],'old_version':old[rid]['version'],'new_version':new[rid]['version']} for rid in ids],
        'old_handoff':api.ref(old_path,p.parent),'new_handoff':api.ref(new_path,p.parent),'quality_verified_by_tool':False}
    if any(not Path(q).is_file() or api.digest(q)!=sha for q,sha in guarded.items()): raise ValueError('ASSET_REBIND_INPUT_CHANGED')
    dest=api.outside(out);api.write(dest,report,fresh=True)
    if yes:
        deps=guarded
        api.batch_runtime.save_containers(api,p,project,rp,updated,bp,batch,expected_files=captured,expected_inputs=deps)
        report['status']='ASSET_REBOUND_REVIEW_REQUIRED';report['project_sha256']=api.digest(p)
        api.batch_runtime.atomic_text(dest,api.batch_runtime.json_text(report))
    return report

def validate_binding(api, project, resources, root):
    binding=project.get('asset_binding')
    if binding is None:
        if project.get('sources',{}).get('asset_binding'): raise ValueError('ASSET_BINDING_PROTOCOL_INVALID')
        source_ref=project.get('sources',{}).get('assets',{})
        if isinstance(source_ref,dict) and source_ref.get('path'):
            source=api.resolve(source_ref,root)
            if source.is_file() and api.load(source).get('protocol')=='prompt-assets/1' and any(x.get('asset_resource_id') for x in resources.get('items',[])):
                raise ValueError('ASSET_BINDING_PROTOCOL_REQUIRED')
        return
    if not isinstance(binding,dict) or binding.get('protocol')!='prompt-asset-binding/1': raise ValueError('ASSET_BINDING_PROTOCOL_INVALID')
    ids=binding.get('resource_ids')
    if not isinstance(ids,list) or not ids or len(ids)!=len(set(ids)) or any(not isinstance(i,str) or not i for i in ids): raise ValueError('ASSET_BINDING_SCOPE_INVALID')
    ref=project.get('sources',{}).get('asset_binding')
    if not isinstance(ref,dict) or not ref.get('path') or not ref.get('sha256'): raise ValueError('ASSET_BINDING_SOURCE_REQUIRED')
    path=api.resolve(ref,root)
    if not path.is_file() or api.digest(path)!=ref['sha256']: raise ValueError('ASSET_BINDING_SOURCE_CHANGED')
    raw=api.load(path)
    if raw.get('protocol')!='drama-flow/1' or raw.get('mode')!='production' or raw.get('project_id')!=project['project_id'] or raw.get('report',{}).get('status')!='STRUCTURE_PASS' or raw.get('report',{}).get('errors'):
        raise ValueError('ASSET_BINDING_EXPORT_INVALID')
    declared=[x for x in raw.get('project',{}).get('sources',[]) if x.get('id')=='script']
    if len(declared)!=1 or declared[0].get('sha256')!=project.get('sources',{}).get('script',{}).get('sha256'):
        raise ValueError('ASSET_BINDING_SCRIPT_MISMATCH')
    rows,_=api.receive_assets(path,root,project['project_id']); expected={x.get('id'):x for x in rows}
    actual={x.get('id'):x for x in resources.get('items',[])}
    if {i for i,x in actual.items() if x.get('asset_resource_id')} != set(ids): raise ValueError('ASSET_BINDING_SCOPE_INVALID')
    if any(i not in expected or i not in actual or by_content(expected[i])!=by_content(actual[i]) for i in ids):
        raise ValueError('ASSET_BINDING_FACT_CHANGED')
    for rid in ids:
        ref=actual[rid].get('file')
        if isinstance(ref,dict) and ref.get('path') and ref.get('sha256'):
            q=api.resolve(ref,root)
            if q.is_file() and api.digest(q)!=ref['sha256']: raise ValueError('ASSET_BINDING_FILE_CHANGED:'+rid)

def bind_local_pending(api,p,project,rp,resources,bp,batch,handoff,mapping,out,yes):
    captured={q:api.digest(p.parent/q) for q in ('project.json','resources.json','batch.json')}
    if any(api.load(p.parent/name)!=obj for name,obj in (('project.json',project),('resources.json',resources),('batch.json',batch))): raise ValueError('ASSET_REBIND_INPUT_CHANGED')
    if api.digest(rp)!=project['resources']['sha256'] or api.digest(bp)!=project['batch']['sha256']: raise ValueError('ASSET_REBIND_CONTAINER_STALE')
    map_path=Path(mapping).resolve(); map_sha=api.digest(map_path); spec=api.load(map_path)
    entries=spec.get('mappings') if isinstance(spec,dict) else None
    if spec.get('protocol')!='prompt-asset-rebind-map/1' or spec.get('project_id')!=project['project_id'] or not isinstance(entries,list) or not entries: raise ValueError('ASSET_REBIND_MAPPING_INVALID')
    ids=[x.get('prompt_resource_id') for x in entries if isinstance(x,dict)]
    if len(ids)!=len(entries) or len(ids)!=len(set(ids)) or any(not isinstance(x,str) or not x for x in ids): raise ValueError('ASSET_REBIND_SCOPE_REQUIRED')
    guarded={str(map_path):map_sha}
    for role in ('script','names','assets'):
        ref=project.get('sources',{}).get(role,{})
        if not isinstance(ref,dict) or not ref.get('path') or not ref.get('sha256'): raise ValueError('ASSET_REBIND_SOURCE_REQUIRED:'+role)
        q=api.resolve(ref,p.parent)
        if not q.is_file() or api.digest(q)!=ref['sha256']: raise ValueError('ASSET_REBIND_SOURCE_CHANGED:'+role)
        guarded[str(q)]=ref['sha256']
    old_path=None; old_rows={}; prior=[]
    if project.get('asset_binding'):
        validate_binding(api,project,resources,p.parent)
        old_ref=project['sources']['asset_binding'];old_path=api.resolve(old_ref,p.parent);guarded[str(old_path)]=old_ref['sha256']
        rows,_=api.receive_assets(old_path,p.parent,project['project_id']);old_rows={x['id']:x for x in rows}
        prior=project['asset_binding']['resource_ids']
    new_path=Path(handoff).resolve()
    if not new_path.is_file() or (old_path and old_path==new_path): raise ValueError('ASSET_REBIND_NEW_HANDOFF_REQUIRED')
    new_sha=api.digest(new_path);raw=api.load(new_path);guarded[str(new_path)]=new_sha
    if raw.get('protocol')!='drama-flow/1' or raw.get('mode')!='production' or raw.get('project_id')!=project['project_id'] or raw.get('report',{}).get('status')!='STRUCTURE_PASS' or raw.get('report',{}).get('errors'):
        raise ValueError('ASSET_REBIND_REVIEWED_EXPORT_REQUIRED')
    declared=[x for x in raw.get('project',{}).get('sources',[]) if x.get('id')=='script']
    if len(declared)!=1 or declared[0].get('sha256')!=project['sources']['script']['sha256']: raise ValueError('ASSET_REBIND_SCRIPT_MISMATCH')
    rows,_=api.receive_assets(new_path,p.parent,project['project_id']);new={x['id']:x for x in rows}
    local={x['id']:x for x in resources.get('items',[])};pending={x['id']:x for x in resources.get('pending_images',[])}
    if len(local)!=len(resources.get('items',[])) or len(pending)!=len(resources.get('pending_images',[])) or set(local)&set(pending): raise ValueError('ASSET_REBIND_RESOURCE_SET_CHANGED')
    for rid in prior:
        if rid not in old_rows or rid not in new or (rid not in ids and by_content(old_rows[rid])!=by_content(new[rid])):
            raise ValueError('ASSET_REBIND_OUT_OF_SCOPE_CHANGED:'+str(rid))
    changes=[]
    import re
    for entry in entries:
        rid=entry['prompt_resource_id'];z=new.get(rid)
        if not z or z.get('kind') not in VISUAL: raise ValueError('ASSET_REBIND_RESOURCE_SET_CHANGED')
        if rid in prior:
            a=old_rows[rid]
            if rid not in local or by_content(local[rid])!=by_content(a): raise ValueError('ASSET_BINDING_FACT_CHANGED')
            oldid=a.get('asset_resource_id')
        else:
            a=pending.get(rid);oldid=None
            if not a or rid in local: raise ValueError('ASSET_REBIND_PENDING_REQUIRED:'+rid)
        if entry.get('old_asset_resource_id')!=oldid or entry.get('new_asset_resource_id')!=z.get('asset_resource_id'): raise ValueError('ASSET_REBIND_MAPPING_CONFLICT:'+rid)
        if any(a.get(k)!=z.get(k) for k in ('id','entity_id','state_id','kind','code')) or (a.get('short_name') or a.get('name'))!=z.get('short_name'):
            raise ValueError('ASSET_REBIND_IDENTITY_OR_CODE_CHANGED:'+rid)
        oldv,newv=a.get('version'),z.get('version')
        if not isinstance(oldv,str) or not isinstance(newv,str) or not re.fullmatch(r'v[0-9]{2,}',oldv) or not re.fullmatch(r'v[0-9]{2,}',newv) or (int(newv[1:])<=int(oldv[1:]) if rid in prior else int(newv[1:])<int(oldv[1:])):
            raise ValueError('ASSET_REBIND_VERSION_NOT_NEWER')
        reqs=[q for q in raw.get('resources',{}).get('requirements',[]) if q.get('prompt_resource_id')==rid]
        if len(reqs)!=1 or not isinstance(reqs[0].get('episodes'),list): raise ValueError('ASSET_REBIND_REQUIREMENT_SCOPE_REQUIRED')
        actual_episodes={seg.get('episode') for seg in batch.get('segments',[]) if rid in api.segment_resource_ids(seg)}
        declared_episodes={str(ep).zfill(2) for ep in reqs[0]['episodes']}
        if not actual_episodes<=declared_episodes: raise ValueError('ASSET_REBIND_REQUIREMENT_SCOPE_MISMATCH:'+rid)
        inspections=[x for x in raw['report'].get('technical_inspections',[]) if len(reqs)==1 and x.get('requirement_id')==reqs[0].get('id') and x.get('resource_id')==z.get('asset_resource_id') and x.get('subject_sha256')==(z.get('file') or {}).get('sha256') and x.get('decoded') is True]
        formats={'.png':'PNG','.jpg':'JPEG','.jpeg':'JPEG','.gif':'GIF','.bmp':'BMP','.tif':'TIFF','.tiff':'TIFF','.webp':'WEBP'}
        if z.get('selection')!='adopted' or len(inspections)!=1 or inspections[0].get('format')!=formats.get(Path((z.get('file') or {}).get('path','')).suffix.lower()): raise ValueError('ASSET_REBIND_TECHNICAL_INSPECTION_REQUIRED')
        for key in ('technical','visual'):
            review=z.get('reviews',{}).get(key,{})
            if review.get('status')!='pass' or review.get('subject_sha256')!=z['file']['sha256'] or not review.get('reviewer') or not isinstance(review.get('evidence'),dict): raise ValueError('ASSET_REBIND_ASSET_REVIEW_REQUIRED')
        guard_refs(api,z,p.parent,guarded)
        changes.append({'prompt_resource_id':rid,'old_asset_resource_id':oldid,'new_asset_resource_id':z['asset_resource_id'],'code':z['code'],'old_version':oldv,'new_version':newv})
    updated=copy.deepcopy(resources)
    updated['items']=[copy.deepcopy(new[x['id']]) if x.get('id') in ids else x for x in updated.get('items',[])]
    updated['items'].extend(copy.deepcopy(new[i]) for i in ids if i not in prior)
    updated['pending_images']=[x for x in updated.get('pending_images',[]) if x.get('id') not in ids]
    project=copy.deepcopy(project);project['sources']['asset_binding']=api.ref(new_path,p.parent)
    project['asset_binding']={'protocol':'prompt-asset-binding/1','resource_ids':sorted(set(prior)|set(ids))}
    updated['code_design']=api.code_template(project,updated,p.parent)
    report={'protocol':'prompt-asset-rebind/1','status':'ASSET_REBIND_PREVIEW_NOT_REVIEWED','project_id':project['project_id'],
        'changed':changes,'new_handoff':api.ref(new_path,p.parent),'original_inventory_preserved':True,'quality_verified_by_tool':False}
    if any(not Path(q).is_file() or api.digest(q)!=sha for q,sha in guarded.items()): raise ValueError('ASSET_REBIND_INPUT_CHANGED')
    dest=api.outside(out);api.write(dest,report,fresh=True)
    if yes:
        api.batch_runtime.save_containers(api,p,project,rp,updated,bp,batch,expected_files=captured,expected_inputs=guarded)
        report['status']='ASSET_REBOUND_REVIEW_REQUIRED';report['project_sha256']=api.digest(p)
        api.batch_runtime.atomic_text(dest,api.batch_runtime.json_text(report))
    return report
