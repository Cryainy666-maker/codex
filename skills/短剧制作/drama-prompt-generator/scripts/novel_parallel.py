"""Novel provenance and guarded assembly; no semantic conversion or approval."""
import copy
import os
from pathlib import Path

NOVEL = 'prompt-novel-source/1'
MERGE = 'prompt-multi-task-merge/1'

def nonempty(value):
    return isinstance(value, str) and bool(value.strip())

def novel_validate(api, novel, script, mapping):
    novel, script, mapping = map(lambda p: Path(p).resolve(), (novel, script, mapping))
    data = api.load(mapping)
    if data.get('protocol') != NOVEL or data.get('novel_sha256') != api.digest(novel) or data.get('script_sha256') != api.digest(script):
        raise ValueError('NOVEL_SOURCE_HASH_OR_PROTOCOL_INVALID')
    if not all(nonempty(data.get(k)) for k in ('scope', 'version', 'basis')):
        raise ValueError('NOVEL_SCOPE_VERSION_BASIS_REQUIRED')
    raw=api.load(script)
    if not isinstance(raw,dict): raise ValueError('NOVEL_INTERNAL_SCRIPT_OBJECT_REQUIRED')
    episodes=raw.get('episodes')
    if not isinstance(episodes,list) or not episodes: raise ValueError('NOVEL_INTERNAL_SCRIPT_REQUIRED')
    pointers={'/episodes/%d/scenes/%d/beats/%d'%(ei,si,bi) for ei,e in enumerate(episodes) for si,s in enumerate(e['scenes']) for bi,_ in enumerate(s['beats'])}
    rows=data.get('entries')
    if not isinstance(rows,list) or not rows: raise ValueError('NOVEL_MAP_ENTRIES_REQUIRED')
    covered=set()
    for row in rows:
        if not isinstance(row,dict) or row.get('decision') not in ('retain','compress','merge','delete','expression') or not all(nonempty(row.get(k)) for k in ('reason','downstream_impact')):
            raise ValueError('NOVEL_MAP_DECISION_REQUIRED')
        anchors=row.get('source_locations'); dest=row.get('beat_pointers')
        if not isinstance(anchors,list) or any(not nonempty(a) for a in anchors) or not isinstance(dest,list) or any(not isinstance(x,str) or x not in pointers for x in dest) or len(dest)!=len(set(dest)):
            raise ValueError('NOVEL_MAP_LOCATION_INVALID')
        if row['decision']=='expression':
            if anchors or not dest: raise ValueError('NOVEL_EXPRESSION_MUST_NOT_CLAIM_SOURCE')
        elif not anchors or (row['decision']=='delete' and dest) or (row['decision']!='delete' and not dest):
            raise ValueError('NOVEL_MAP_SOURCE_OR_TARGET_REQUIRED')
        covered.update(dest)
    if covered!=pointers: raise ValueError('NOVEL_MAP_BEAT_COVERAGE_MISSING')
    return data

def validate_project(api, project, root):
    spec=project.get('novel_source')
    if spec is None: return
    if not isinstance(spec,dict) or spec.get('protocol')!=NOVEL: raise ValueError('NOVEL_BINDING_INVALID')
    refs=project.get('sources',{})
    for key in ('novel','novel_map','script'):
        ref=refs.get(key)
        if not isinstance(ref,dict) or not ref.get('path') or not ref.get('sha256'): raise ValueError('NOVEL_SOURCE_REF_REQUIRED')
        path=api.resolve(ref,root)
        if not path.is_file() or api.digest(path)!=ref['sha256']: raise ValueError('NOVEL_SOURCE_CHANGED:'+key)
    novel_validate(api,api.resolve(refs['novel'],root),api.resolve(refs['script'],root),api.resolve(refs['novel_map'],root))

def novel_init(api, args):
    speech_output = getattr(args, 'speech_output', None)
    if speech_output is None:
        return api.speech_output_question(args.out)
    root = Path(args.out).resolve()
    subject = {'project_id': args.project_id, 'production_language': args.production_language,
               'workflow_intake': api.ref(args.workflow_intake, root)}
    import workflow_intake
    record = workflow_intake.load_intake(subject, root)
    if record.get('localization', {}).get('mode') == 'adapt':
        raise ValueError('INTAKE_NOVEL_ADAPT_REQUIRES_ADOPTED_SCRIPT_INIT')
    names = api.load(args.names)
    units = api.normalize_script(api.load(args.script), names, language=args.production_language)
    subject['target_episodes'] = ([api.ep(value) for value in args.episode] if args.episode
                                  else list(dict.fromkeys(unit['episode'] for unit in units)))
    api.require_prompt_intake(subject, root, Path(args.novel).resolve())
    novel_validate(api,args.novel,args.script,args.source_map)
    result=api.init_task(args.out,args.project_id,args.script,args.names,args.assets,args.decision,args.episode,language=args.production_language,code_scheme=args.visual_code_scheme,intake_path=args.workflow_intake,
                         speech_output=speech_output)
    p,project,rp,resources,bp,batch=api.read_task(result['project'])
    project['sources']['novel']=api.ref(args.novel,p.parent)
    project['sources']['novel_map']=api.ref(args.source_map,p.parent)
    project['novel_source']={'protocol':NOVEL,'semantic_review':'pending'}
    api.save_task(p,project,rp,resources,bp,batch)
    result.update(project_id=args.project_id, project_sha256=api.digest(p), source_map_protocol=NOVEL, semantic_review='pending', automatic_conversion=False)
    return result


def bind_asset_plan(api, project_path, asset_project, out, yes=False):
    p, project, rp, resources, bp, batch = api.read_task(project_path)
    api.require_prompt_intake(project, p.parent)
    captured = {name: api.digest(p.parent / name) for name in ('project.json', 'resources.json', 'batch.json')}
    if api.digest(rp) != project['resources']['sha256'] or api.digest(bp) != project['batch']['sha256']:
        raise ValueError('CONTROLLER_PLAN_CONTAINER_STALE')
    validate_project(api, project, p.parent)
    api.asset_rebind.validate_binding(api, project, resources, p.parent)
    old = project.get('sources', {}).get('asset_plan')
    if old:
        api.controller_image_requirements(dict(project, _path=str(p)), resources)
    asset_path = Path(asset_project).resolve()
    if not asset_path.is_file():
        raise ValueError('CONTROLLER_ASSET_PLAN_REQUIRED')
    new = {'path': str(asset_path), 'sha256': api.digest(asset_path)}
    candidate = copy.deepcopy(project)
    candidate.setdefault('sources', {})['asset_plan'] = new
    required = api.controller_image_requirements(dict(candidate, _path=str(p)), resources)
    plan = api.load(asset_path)
    asset_resources = api.resolve(plan['resources'], asset_path.parent)
    script = api.resolve(project['sources']['script'], p.parent)
    if not script.is_file() or api.digest(script) != project['sources']['script']['sha256']:
        raise ValueError('CONTROLLER_ASSET_PLAN_SCRIPT_CHANGED')
    guarded = {str(asset_path): new['sha256'], str(asset_resources): plan['resources']['sha256'],
               str(script): project['sources']['script']['sha256']}
    if old:
        old_path = api.resolve(old, p.parent)
        old_project = api.load(old_path)
        old_resources = api.resolve(old_project['resources'], old_path.parent)
        guarded.update({str(old_path): old['sha256'], str(old_resources): old_project['resources']['sha256']})
    report = {'status': 'CONTROLLER_ASSET_PLAN_PREVIEW', 'project_id': project['project_id'],
              'previous_asset_plan': old, 'asset_plan': new, 'resource_ids': sorted(required),
              'review_required': True, 'quality_verified_by_tool': False}
    dest = api.outside(out)
    api.write(dest, report, fresh=True)
    if yes:
        api.batch_runtime.save_containers(api, p, candidate, rp, resources, bp, batch,
                                          expected_files=captured, expected_inputs=guarded)
        report['status'] = 'CONTROLLER_ASSET_PLAN_BOUND_REVIEW_REQUIRED'
        report['project_sha256'] = api.digest(p)
        api.batch_runtime.atomic_text(dest, api.batch_runtime.json_text(report))
    return report

def absolute_refs(value, root):
    if isinstance(value,list): return [absolute_refs(v,root) for v in value]
    if isinstance(value,dict):
        result={k:absolute_refs(v,root) for k,v in value.items()}
        if 'path' in value and ('sha256' in value or value.get('kind')=='directory'):
            result['path']=os.path.normcase(os.path.abspath(os.path.join(str(root),value['path'])))
        return result
    return value

def task(api,path):
    p,project,rp,resources,bp,batch=api.read_task(path)
    for ref,q in ((project['resources'],rp),(project['batch'],bp)):
        if api.digest(q)!=ref.get('sha256'): raise ValueError('MERGE_CONTAINER_CHANGED')
    for role,ref in project.get('sources',{}).items():
        q=api.resolve(ref,p.parent)
        if not q.is_file() or api.digest(q)!=ref.get('sha256'): raise ValueError('MERGE_SOURCE_CHANGED:'+role)
    validate_project(api,project,p.parent)
    api.controller_image_requirements(dict(project, _path=str(p)),resources)
    api.asset_rebind.validate_binding(api,project,resources,p.parent)
    return p,project,resources,batch

def boundary_subject(api, left, right):
    return api.object_hash({'left_segment':left,'right_segment':right})

def assemble(api, canonical, workers, review_path, output, yes=False):
    cp,project,resources,batch=task(api,canonical)
    api.require_prompt_intake(project,cp.parent)
    if batch.get('segments'): raise ValueError('MERGE_CANONICAL_MUST_BE_EMPTY')
    if not workers: raise ValueError('MERGE_WORKERS_REQUIRED')
    out=api.outside(output)
    if out.exists(): raise ValueError('MERGE_OUTPUT_MUST_BE_FRESH')
    files={str(cp):api.digest(cp),str(cp.parent/'resources.json'):api.digest(cp.parent/'resources.json'),str(cp.parent/'batch.json'):api.digest(cp.parent/'batch.json')}
    for ref in project.get('sources',{}).values():
        q=api.resolve(ref,cp.parent); files[str(q)]=api.digest(q)
    if project.get('sources', {}).get('asset_plan'):
        asset_path = api.resolve(project['sources']['asset_plan'], cp.parent)
        asset_project = api.load(asset_path)
        asset_resources = api.resolve(asset_project['resources'], asset_path.parent)
        files[str(asset_resources)] = asset_project['resources']['sha256']
    reference=absolute_refs(resources,cp.parent)
    if project.get('sources',{}).get('observations'): raise ValueError('MERGE_CANONICAL_OBSERVATIONS_MUST_BE_EMPTY')
    facts=[]; fact_ids=set(); fact_targets=set()
    common={k:absolute_refs(project.get(k),cp.parent) for k in ('project_id','protocol','workflow_contract_version','visual_code_scheme','asset_scope_contract','production_language','sources','config','adoption','permissions','novel_source','asset_binding','workflow_intake')}
    common['sources'].pop('observations',None)
    segments=[]; scopes=[]; contract=None; photo_owner={}; origins=[]
    for wp in workers:
        p,pr,res,b=task(api,wp)
        for q in (p,p.parent/'resources.json',p.parent/'batch.json'):
            if str(q) in files: raise ValueError('MERGE_DUPLICATE_TASK')
            files[str(q)]=api.digest(q)
        values={k:absolute_refs(pr.get(k),p.parent) for k in common}
        values['sources'].pop('observations',None)
        if values!=common or absolute_refs(res,p.parent)!=reference or b.get('story_units')!=batch.get('story_units'):
            raise ValueError('MERGE_COMMON_SOURCE_CONFIG_OR_RESOURCES_CONFLICT')
        scope=pr.get('target_episodes')
        if not isinstance(scope,list) or not scope or len(scope)!=len(set(scope)): raise ValueError('MERGE_SCOPE_INVALID')
        if set(scope) & set(scopes): raise ValueError('MERGE_EPISODE_COVERAGE_OR_OVERLAP')
        scopes.extend(scope)
        if not b.get('segments') or {s.get('episode') for s in b['segments']}!=set(scope): raise ValueError('MERGE_SCOPE_SEGMENTS_MISSING')
        c=b.get('construction_contract')
        if c not in api.CONSTRUCTION_CONTRACTS or (contract is not None and c!=contract): raise ValueError('MERGE_CONSTRUCTION_CONTRACT_CONFLICT')
        contract=c
        if b.get('construction_sources'):
            origins.extend(api.rebase_refs(b['construction_sources'],p.parent,cp.parent))
        elif isinstance(b.get('construction_source'),dict):
            origins.append({'episodes':scope,'source':api.rebase_refs(b['construction_source'],p.parent,cp.parent)})
        source_ref=pr.get('sources',{}).get('observations')
        if not source_ref: raise ValueError('MERGE_WORKER_OBSERVATIONS_REQUIRED')
        facts_path=api.resolve(source_ref,p.parent); source_facts=api.load(facts_path)
        if source_facts.get('protocol')!='prompt-source-facts/1' or source_facts.get('project_id')!=project['project_id'] or not isinstance(source_facts.get('items'),list): raise ValueError('MERGE_WORKER_OBSERVATIONS_INVALID')
        local_targets={api.shot_key(seg,i):shot.get('source_fact_id') for seg in b['segments'] for i,shot in enumerate(seg.get('shots',[]))}
        local_rows=source_facts['items']
        if len(local_rows)!=len(local_targets): raise ValueError('MERGE_WORKER_FACT_COVERAGE_INVALID')
        for fact in local_rows:
            if not isinstance(fact,dict) or not nonempty(fact.get('id')) or fact['id'] in fact_ids or fact.get('target') in fact_targets or local_targets.get(fact.get('target'))!=fact['id']:
                raise ValueError('MERGE_WORKER_FACT_ID_OR_TARGET_CONFLICT')
            if fact.get('status')!='reviewed' or fact.get('basis_type') not in ('source_frame','source_script','adopted_design') or not all(nonempty(fact.get(k)) for k in ('reviewer','basis')):
                raise ValueError('MERGE_WORKER_FACT_REVIEW_REQUIRED')
            evidence=fact.get('evidence')
            if not isinstance(evidence,dict) or not evidence.get('path') or not evidence.get('sha256'): raise ValueError('MERGE_WORKER_FACT_EVIDENCE_REQUIRED')
            q=api.resolve(evidence,facts_path.parent)
            if not q.is_file() or api.digest(q)!=evidence['sha256']: raise ValueError('MERGE_WORKER_FACT_EVIDENCE_CHANGED')
            files[str(q)]=api.digest(q)
            fact_ids.add(fact['id']); fact_targets.add(fact['target'])
            facts.append(api.rebase_refs(fact,facts_path.parent,cp.parent/'work'))
        files[str(facts_path)]=api.digest(facts_path)
        for segment in b['segments']:
            for shot in segment.get('shots',[]):
                uid=shot.get('photography',{}).get('unit_id')
                if not nonempty(uid): raise ValueError('MERGE_PHOTOGRAPHY_ID_REQUIRED')
                if uid in photo_owner and photo_owner[uid]!=p: raise ValueError('MERGE_PHOTOGRAPHY_ID_CONFLICT')
                photo_owner[uid]=p
            segments.append((scope.index(segment['episode']),p,api.rebase_refs(segment,p.parent,cp.parent)))
    targets=project.get('target_episodes',[])
    if len(scopes)!=len(set(scopes)) or set(scopes)!=set(targets) or len(targets)!=len(set(targets)): raise ValueError('MERGE_EPISODE_COVERAGE_OR_OVERLAP')
    order={e:i for i,e in enumerate(targets)}
    segments.sort(key=lambda x:order[x[2]['episode']])
    if len({s['id'] for _,_,s in segments})!=len(segments): raise ValueError('MERGE_SEGMENT_ID_DUPLICATE')
    units={u['id']:u for u in batch['story_units'] if u['episode'] in targets}
    if len(units)!=len([u for u in batch['story_units'] if u['episode'] in targets]): raise ValueError('MERGE_UNIT_ID_DUPLICATE')
    used={}; cursor={}
    for _,_,seg in segments:
        if not seg.get('shots'): raise ValueError('MERGE_EMPTY_SEGMENT')
        for shot in seg['shots']:
            for uid in shot.get('action_ids',[]):
                if uid not in units or units[uid]['episode']!=seg['episode'] or units[uid]['type']!='action': raise ValueError('MERGE_ACTION_COVERAGE_INVALID')
                used[uid]=True
            for speech in shot.get('speech',[]):
                uid=speech.get('unit_id'); start=speech.get('start'); end=speech.get('end')
                if uid not in units or units[uid]['episode']!=seg['episode'] or units[uid]['type']=='action' or type(start)!=int or type(end)!=int or start!=cursor.get(uid,0) or end<=start or end>len(units[uid]['text']): raise ValueError('MERGE_SPEECH_COVERAGE_INVALID')
                cursor[uid]=end
    if set(used)|set(cursor)!=set(units) or any(end!=len(units[uid]['text']) for uid,end in cursor.items()): raise ValueError('MERGE_SOURCE_COVERAGE_MISSING')
    review=api.load(review_path)
    if review.get('protocol')!='prompt-merge-boundary-review/1' or review.get('project_id')!=project['project_id'] or not isinstance(review.get('boundaries'),list): raise ValueError('MERGE_BOUNDARY_REVIEW_INVALID')
    expected=[]
    for a,b in zip(segments,segments[1:]):
        if a[1]!=b[1]: expected.append((a[2],b[2]))
    rows=review['boundaries']
    if len(rows)!=len(expected): raise ValueError('MERGE_BOUNDARY_COVERAGE_MISSING')
    for row,(left,right) in zip(rows,expected):
        if (row.get('left')!=left['id'] or row.get('right')!=right['id'] or row.get('subject_sha256')!=boundary_subject(api,left,right) or row.get('status')!='reviewed' or not all(nonempty(row.get(k)) for k in ('reviewer','observation','decision'))):
            raise ValueError('MERGE_BOUNDARY_REVIEW_STALE_OR_INCOMPLETE')
    files[str(Path(review_path).resolve())]=api.digest(Path(review_path))
    candidate=copy.deepcopy(batch); candidate['segments']=[s for _,_,s in segments]; candidate['construction_contract']=contract
    if origins: candidate['construction_sources']=origins
    candidate['reviews']={}; candidate['readings']={}; candidate['issues']=[]
    merged_facts={'protocol':'prompt-source-facts/1','project_id':project['project_id'],'items':facts}
    report={'observations':merged_facts,'protocol':MERGE,'status':'MERGE_STRUCTURE_ONLY_NOT_REVIEWED','canonical_project':str(cp),'project_id':project['project_id'],'target_episodes':targets,'input_files':files,'boundary_review':api.ref(review_path,cp.parent),'batch_sha256':api.object_hash(candidate),'batch':candidate,'quality_verified_by_tool':False,'media_verified':False}
    api.write(out,report,fresh=True)
    if yes:
        # Facts are immutable staged input; the task transaction commits their reference.
        fact_path=cp.parent/'work'/('merged-source-facts-'+api.object_hash(merged_facts)+'.json')
        if fact_path.exists():
            if api.load(fact_path)!=merged_facts: raise ValueError('MERGE_FACTS_COLLISION')
        else: api.write(fact_path,merged_facts,fresh=True)
        project['sources']['observations']=api.ref(fact_path,cp.parent)
        # The only committed writer uses existing journal and rejects stale captured inputs.
        api.batch_runtime.save_containers(api,cp,project,cp.parent/'resources.json',resources,cp.parent/'batch.json',candidate,
            expected_files={q:files[str(cp.parent/q)] for q in ('project.json','resources.json','batch.json')},expected_inputs=files)
        report['status']='MERGE_SAVED_NOT_REVIEWED'; report['canonical_batch_sha256']=api.digest(cp.parent/'batch.json')
        api.batch_runtime.atomic_text(out,api.batch_runtime.json_text(report))
    return {k:v for k,v in report.items() if k not in ('batch','observations')}

def worker_init(api, canonical, out, episodes):
    cp,project,resources,batch=task(api,canonical)
    api.require_prompt_intake(project,cp.parent)
    if batch.get('segments'): raise ValueError('WORKER_CANONICAL_MUST_BE_EMPTY')
    targets=[api.ep(x) for x in episodes]
    if not targets or len(targets)!=len(set(targets)) or not set(targets)<=set(project['target_episodes']): raise ValueError('WORKER_SCOPE_INVALID')
    root=api.outside(out)
    if root.exists(): raise ValueError('WORKER_FRESH_DIRECTORY_REQUIRED')
    project=api.rebase_refs(project,cp.parent,root); resources=api.rebase_refs(resources,cp.parent,root); batch=api.rebase_refs(batch,cp.parent,root)
    upstream=resources.get('upstream',{})
    if 'image_inputs' in upstream: upstream['image_inputs']=api.rebase_image_inputs(upstream['image_inputs'],cp.parent,root)
    root.mkdir(parents=True)
    for folder in ('downloads','work','outputs'): (root/folder).mkdir()
    project['target_episodes']=targets
    project['worker_namespace']='worker_'+'_'.join(targets)
    api.write(root/'resources.json',resources); api.write(root/'batch.json',batch)
    project['resources']=api.ref(root/'resources.json',root); project['batch']=api.ref(root/'batch.json',root)
    api.write(root/'project.json',project)
    return {'status':'WORKER_INITIALIZED_NOT_REVIEWED','project':str(root/'project.json'),'project_id':project['project_id'],'target_episodes':targets,'global_voice_routes':True,'project_sha256':api.digest(root/'project.json'),'resources_sha256':api.digest(root/'resources.json')}

def boundary_template(api, canonical, workers, out):
    cp,project,_,_=task(api,canonical); order={e:i for i,e in enumerate(project['target_episodes'])}
    segments=[]
    for worker in workers:
        p,pr,_,batch=task(api,worker)
        if pr.get('project_id')!=project['project_id']: raise ValueError('MERGE_PROJECT_MISMATCH')
        for s in batch.get('segments',[]):
            if s.get('episode') not in order: raise ValueError('MERGE_SCOPE_INVALID')
            segments.append((p,api.rebase_refs(s,p.parent,cp.parent)))
    segments.sort(key=lambda pair:order[pair[1]['episode']])
    rows=[{'left':a[1]['id'],'right':b[1]['id'],'subject_sha256':boundary_subject(api,a[1],b[1]),
           'status':'pending','reviewer':'','observation':'','decision':''} for a,b in zip(segments,segments[1:]) if a[0]!=b[0]]
    path=api.outside(out); api.write(path,{'protocol':'prompt-merge-boundary-review/1','project_id':project['project_id'],'boundaries':rows},fresh=True)
    return {'status':'BOUNDARY_TEMPLATE_PENDING','project_id':project['project_id'],'output':str(path),'sha256':api.digest(path),'count':len(rows)}

