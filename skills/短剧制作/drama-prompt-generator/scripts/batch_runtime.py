"""Recoverable files, explicit local dependencies and compact review ledger.

Reuse validates current writing inputs; audio participates only as registered metadata.
No model, adoption or review is fabricated.
"""
import quality_contract
import fixed_export
import copy
from joint_speech import voice_ids
import hashlib
import json
import os
import shutil
import uuid
from pathlib import Path
from contextlib import contextmanager

def json_text(value):
    return json.dumps(value,ensure_ascii=False,indent=2)+'\n'

def atomic_text(path,text,fresh=False):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if fresh and path.exists():raise FileExistsError(str(path))
    tmp=path.with_name('.'+path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        with tmp.open('x',encoding='utf-8',newline='\n') as stream:
            stream.write(text);stream.flush();os.fsync(stream.fileno())
        if fresh and path.exists():raise FileExistsError(str(path))
        os.replace(tmp,path)
    finally:
        if tmp.exists():tmp.unlink()

@contextmanager
def task_lock(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    with (root/'.task.lock').open('a+b') as stream:
        stream.seek(0,2)
        if stream.tell()==0:stream.write(b'0');stream.flush()
        stream.seek(0)
        if os.name=='nt':
            import msvcrt
            try:msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as exc:raise ValueError('TASK_BUSY_SINGLE_WRITER') from exc
        else:
            import fcntl
            fcntl.flock(stream,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:yield
        finally:
            stream.seek(0)
            if os.name=='nt':msvcrt.locking(stream.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(stream,fcntl.LOCK_UN)

def recover_task(api,root):
    """Caller holds task lock. Preflight all generations before writing any file."""
    root=Path(root);journal=root/'.task-transaction.json'
    if not journal.exists():return
    record=api.load(journal)
    rows=record.get('files',[])
    if record.get('protocol')!='prompt-task-transaction/1' or {r.get('name') for r in rows}!={'resources.json','batch.json','project.json'} or len(rows)!=3:
        raise ValueError('TASK_RECOVERY_JOURNAL_INVALID')
    for row in rows:
        if not isinstance(row.get('text'),str) or hashlib.sha256(row['text'].encode('utf-8')).hexdigest()!=row.get('new'):
            raise ValueError('TASK_RECOVERY_JOURNAL_INVALID')
        data=json.loads(row['text'].lstrip('\ufeff'))
        if data.get('project_id')!=record.get('project_id'):raise ValueError('TASK_RECOVERY_PROJECT_MISMATCH')
        path=root/row['name'];actual=api.digest(path) if path.exists() else None
        if actual not in (row.get('old'),row['new']):raise ValueError('TASK_RECOVERY_CONFLICT:'+row['name'])
    for row in rows:
        path=root/row['name']
        if not path.exists() or api.digest(path)!=row['new']:atomic_text(path,row['text'])
    journal.unlink()

def save_containers(api,p,project,rp,resources,bp,batch,expected_files=None,expected_inputs=None):
    p=Path(p).resolve();root=p.parent
    if Path(rp).resolve()!=root/'resources.json' or Path(bp).resolve()!=root/'batch.json':raise ValueError('Task-local containers required')
    with task_lock(root):
        if expected_inputs is not None:
            for path,expected in expected_inputs.items():
                actual=api.digest(Path(path)) if Path(path).is_file() else None
                if actual!=expected:raise ValueError('TASK_EXTERNAL_INPUT_CHANGED:'+str(path))
        recover_task(api,root)
        if expected_files is not None:
            if set(expected_files)!={'project.json','resources.json','batch.json'}:
                raise ValueError('TASK_EXPECTED_GENERATION_INVALID')
            for name,expected in expected_files.items():
                if not (root/name).is_file() or api.digest(root/name)!=expected:
                    raise ValueError('TASK_EDIT_CONFLICT:'+name)
        texts={'resources.json':json_text(resources),'batch.json':json_text(batch)}
        project.pop('_path',None)
        project['resources']={'path':'resources.json','sha256':hashlib.sha256(texts['resources.json'].encode()).hexdigest()}
        project['batch']={'path':'batch.json','sha256':hashlib.sha256(texts['batch.json'].encode()).hexdigest()}
        texts['project.json']=json_text(project)
        rows=[{'name':name,'old':api.digest(root/name) if (root/name).exists() else None,
               'new':hashlib.sha256(text.encode()).hexdigest(),'text':text} for name,text in texts.items()]
        atomic_text(root/'.task-transaction.json',json_text({'protocol':'prompt-task-transaction/1','project_id':project['project_id'],'files':rows}))
        recover_task(api,root)

def dependency_segments(batch,sid):
    segments=batch.get('segments',[]);by_id={s['id']:s for s in segments}
    if sid not in by_id:raise ValueError('Unknown segment')
    index=segments.index(by_id[sid])
    wanted={s['id'] for s in segments[max(0,index-1):index+2]}
    # Only explicit graph edges expand recursively; neighbouring-neighbourhoods do not.
    while True:
        prior=set(wanted)
        units={sh.get('photography',{}).get('unit_id') for key in wanted for sh in by_id[key].get('shots',[])}-{None}
        wanted.update(s['id'] for s in segments if any(sh.get('photography',{}).get('unit_id') in units for sh in s.get('shots',[])))
        for key in list(wanted):
            c=by_id[key].get('continuation',{})
            if c.get('use') is True and c.get('from') in by_id:wanted.add(c['from'])
        if prior==wanted:break
    return [s for s in segments if s['id'] in wanted]

def local_snapshot(api,p,sid,scope=None):
    p,project,rp,resources,bp,batch=api.read_task(p)
    controller_requirements = api.controller_image_requirements(dict(project, _path=str(p)), resources)
    if scope is None:scope='semantic' if api.split_signatures(project) else 'legacy'
    if scope=='presentation':
        own=[s for s in batch.get('segments',[]) if s['id']==sid]
        if not own:raise ValueError('Unknown segment')
        project['_path']=str(p)
        return api.object_hash({'render_version':api.RENDER_VERSION,'phrasing':api.phrasing_ids(),
                                'rendered':[[s['id'],api.text_sha(api.render_segment(project,resources,batch,s))] for s in own]})
    segments=dependency_segments(batch,sid)
    ids={s['id'] for s in segments}
    used={r for s in segments for r in api.segment_resource_ids(s)}
    contexts=api.boundary_speech_context(batch)
    contexts={key:val for key,val in contexts.items() if key in ids}
    voices={vid for s in segments for sh in s.get('shots',[]) for sp in sh.get('speech',[]) for vid in voice_ids(sp)}
    voices.update(vid for ctx in contexts.values() for row in (ctx.get('previous'),ctx.get('following')) if row for vid in voice_ids(row) if vid)
    routes=[v for v in resources.get('voice_routes',[]) if v.get('id') in voices]
    used.update(v['resource_id'] for v in routes if v.get('resource_id'))
    all_names=api.load(api.resolve(project['sources']['names'],p.parent))
    items=[x for x in api.effective_items(resources)+resources.get('pending_images',[]) if x.get('id') in used]
    entities={x.get('entity_id') for x in items}|{r.get('entity_id') for r in routes}
    entities.update(i for s in segments for sh in s.get('shots',[]) for i in sh.get('visible_ids',[])+sh.get('visibility',{}).get('offscreen_ids',[]))
    files=[]
    def collect(obj,base):
        if isinstance(obj,dict):
            if 'path' in obj and 'sha256' in obj:
                if api.audio_reference_path(obj):
                    q=Path(os.path.abspath(Path(base)/obj['path']));files.append((str(q),'reference_only',obj['sha256']))
                else:
                    q=api.resolve(obj,base);files.append((str(q),api.digest(q) if q.is_file() else None,obj['sha256']))
            for val in obj.values():collect(val,base)
        elif isinstance(obj,list):
            for val in obj:collect(val,base)
    # Global check still validates whole source bytes; local reviews bind actual source subsets.
    sources={k:v for k,v in project.get('sources',{}).items() if k not in ('observations','names','script')}
    if project.get('asset_scope_contract')=='consumer/1':
        sources.pop('assets',None); sources.pop('asset_binding',None)
        sources.pop('asset_plan',None)
    collect(sources,p.parent)
    files.extend(api.remake_contract.referenced_files(project, p.parent))
    names=api.load(api.resolve(project['sources']['names'],p.parent))
    names={k:v for k,v in names.items() if k in entities}
    script_path=api.resolve(project['sources']['script'],p.parent)
    language=api.production_language(project)
    current_units=api.normalize_script(api.load(script_path),api.load(api.resolve(project['sources']['names'],p.parent)),fixed_export.enabled(project),language=language)
    unit_ids={uid for s in segments for sh in s.get('shots',[]) for uid in sh.get('action_ids',[])+sh.get('source_context_ids',[])}
    unit_ids.update(sp.get('unit_id') for s in segments for sh in s.get('shots',[]) for sp in sh.get('speech',[]))
    display_keys={'text_zh','episode_title_zh','episode_title_' + language,'scene_heading_zh','tone_zh','tone_' + language}
    source_scope={'path':str(script_path),'units':[{k:v for k,v in u.items() if k not in display_keys} for u in current_units if u['id'] in unit_ids]}
    # Match the real public projection's owner scope; only effective local output enters its hash.
    reading=fixed_export.script_reading_subject(dict(batch,story_units=current_units),all_names,sid,language=language,project=project) if fixed_export.enabled(project) else None
    observation=project.get('sources',{}).get('observations');oracle={}
    if observation and api.resolve(observation,p.parent).is_file():
        path=api.resolve(observation,p.parent);data=api.load(path)
        facts={sh.get('source_fact_id') for s in segments for sh in s.get('shots',[])}
        oracle={'protocol':data.get('protocol'),'project_id':data.get('project_id'),
                'items':[r for r in data.get('items',[]) if r.get('id') in facts]}
        collect(oracle,path.parent)
    collect([item for item in items if item.get('kind') != 'audio'],rp.parent);collect(routes,rp.parent)
    collect([sh for s in segments for sh in s.get('shots',[])],p.parent)
    collect([s.get('speech_sentence_reviews', []) for s in segments], p.parent)
    collect([s.get('continuation',{}).get('handoff',{}) for s in segments],p.parent)
    collect([s['continuation'] for s in segments if s.get('continuation',{}).get('use') is True and s['continuation'].get('status')=='adopted'],p.parent)
    collect(project.get('config'),p.parent);collect(project.get('quality_reference'),p.parent);collect(batch.get('change_control'),p.parent)
    files.extend(api.segment_patch.referenced_files(batch.get('change_control',{}),p.parent))
    rules=[]
    if scope in ('rules','legacy'):
        rules=[(q.relative_to(api.PACKAGE).as_posix(),api.digest(q)) for q in [Path(api.__file__),Path(__file__),api.PACKAGE/'scripts/workflow_contract.py',api.PACKAGE/'scripts/workflow_intake.py',api.PACKAGE/'scripts/production_contract.py',api.PACKAGE/'scripts/handoff_contract.py',api.PACKAGE/'scripts/quality_contract.py',api.PACKAGE/'scripts/column_contract.py',api.PACKAGE/'scripts/fixed_export.py',api.PACKAGE/'scripts/reference_text.py',api.PACKAGE/'scripts/text_contract.py',api.PACKAGE/'scripts/attempt_evidence.py',api.PACKAGE/'scripts/remake_contract.py',api.PACKAGE/'scripts/novel_parallel.py',api.PACKAGE/'scripts/image_naming.py',api.PACKAGE/'scripts/asset_rebind.py',api.PACKAGE/'SKILL.md',api.PACKAGE/'assets/write-plan.md']+[api.PACKAGE/r for r in api.ROUTES.values()]]
        rules.append(('scripts/segment_patch.py',api.digest(api.PACKAGE/'scripts/segment_patch.py')))
        rules.extend(api.design_rule_digests(project))
    body={'project':{k:v for k,v in project.items() if k not in ('resources','batch','sources','_path') and not (k=='asset_binding' and project.get('asset_scope_contract')=='consumer/1')},
          'sources':sources,'source_scope':source_scope,'script_reading':reading,'names':names,'oracle':oracle,'segments':segments,'routes':routes,'items':items,
          'appearance_rows':[r for r in batch.get('appearances',{}).get('entities',[]) if r.get('entity_id') in entities],
          'appearance_coverage':batch.get('appearances',{}).get('coverage'),
          'code_bindings':[r for r in resources.get('code_design',{}).get('bindings',[]) if r.get('resource_id') in used],
          'identity_conflicts':[c for c in resources.get('identity_conflicts',[]) if c.get('entity_id') in entities or not c.get('entity_id')],
          'change_control':batch.get('change_control'),'public_claims':batch.get('public_claims'),
          'sentence_reviews':{k:v for k,v in batch.get('sentence_boundary_reviews',{}).items() if k in ids},
          'speech_contexts':contexts,'readings':batch.get('readings'),'files':files,'rules':rules}
    if project.get('asset_scope_contract') == 'consumer/1' and project.get('sources', {}).get('asset_plan'):
        fields = ('id','prompt_resource_id','entity_id','state_id','kind','formal_prompt_code','producer',
                  'role_tier','disposition','episodes','source_locator','planned_version','short_name','planned_extension')
        body['controller_image_requirements'] = [
            {key: req.get(key) for key in fields} for rid, req in sorted(controller_requirements.items()) if rid in used]
        body['controller_unbound_visible'] = sorted(
            (seg['id'], index, identity)
            for seg in segments for index, shot in enumerate(seg.get('shots', []), 1)
            for identity in shot.get('visible_ids', [])
            if any(req.get('entity_id') == identity for req in controller_requirements.values())
            and not any(rid in shot.get('resource_ids', []) and req.get('entity_id') == identity
                        for rid, req in controller_requirements.items()))
    if 'construction_contract' in batch:
        body['construction_contract'] = batch['construction_contract']
        if batch['construction_contract'] in api.CONSTRUCTION_CONTRACTS:
            body['sound_contexts'] = {s['id']: api.segment_sound_context(project, batch, s) for s in segments}
            if not any(sh.get('speech') for s in segments for sh in s.get('shots', [])):
                body['project'] = copy.deepcopy(body['project'])
                body['project'].get('config', {}).pop('language', None)
    if scope=='legacy':
        return api.object_hash(body)
    if scope=='rules':
        return api.object_hash({'rules':rules,'readings':batch.get('readings'),
                                'check_version':api.project_check_version(project),'render_version':api.RENDER_VERSION})
    semantic={k:v for k,v in body.items() if k not in ('readings','rules')}
    return api.object_hash(semantic)

def export_work_root(project_path,out):
    """Bind external recovery records to one absolute delivery target."""
    dest=Path(out).resolve();project=Path(project_path).resolve()
    root=dest.parent.parent if dest.parent.name=='outputs' else project.parent
    suffix=hashlib.sha256(str(dest).encode('utf-8')).hexdigest()[:12]
    work=(root/'work'/'交付工作资料'/(dest.name+'_'+suffix)).resolve()
    if work==dest or dest in work.parents or work in dest.parents:
        raise ValueError('BUILD_WORK_OUTPUT_PATH_CONFLICT')
    if work.drive.lower()!=dest.drive.lower():raise ValueError('BUILD_STAGE_REQUIRES_SAME_VOLUME')
    return work

def recorded_audio_mode(api, project_path, out, *, work_root=None):
    root=Path(work_root).resolve() if work_root is not None else export_work_root(project_path,out)
    return fixed_export.recorded_audio_mode(api,api.load(root/'manifest.json'),api.load(root/'journal.json'))


def _fixed_build(api,project_path,out,resume=False,package_registered_audio=None):
    report=api.check(project_path,'draft')
    if report['errors']:return report
    dest=api.outside(out);work=export_work_root(project_path,dest)
    dest.parent.mkdir(parents=True,exist_ok=True)
    stage=work/'partial';folder=stage/'files';journal=work/'journal.json'
    if stage.resolve()!=stage or folder.resolve()!=folder:raise ValueError('BUILD_STAGE_PATH_ESCAPE')
    if dest.exists() and not resume:raise ValueError('New export directory required, refusing overwrite')
    with task_lock(work):
        state=None;recorded_mode=None
        if journal.exists():
            if not resume:raise ValueError('BUILD_INTERRUPTED_USE_RESUME_BUILD')
            state=api.load(journal)
            if (state.get('protocol') not in ('prompt-build-journal/2','prompt-build-journal/3')
                    or not isinstance(state.get('completed'),dict) or not isinstance(state.get('identity'),dict)):
                raise ValueError('BUILD_JOURNAL_INVALID')
            if state['protocol']=='prompt-build-journal/2':
                if 'package_registered_audio' in state['identity']:raise ValueError('BUILD_JOURNAL_INVALID')
                recorded_mode=True
            else:
                recorded_mode=fixed_export.audio_packaging_mode(state['identity'].get('package_registered_audio'))
            if (work/'manifest.json').exists():
                if recorded_audio_mode(api,project_path,out,work_root=work)!=recorded_mode:
                    raise ValueError('BUILD_AUDIO_PACKAGING_MODE_MISMATCH')
        mode=(recorded_mode if state is not None else False) if package_registered_audio is None else fixed_export.audio_packaging_mode(package_registered_audio)
        if state is not None and mode!=recorded_mode:raise ValueError('BUILD_RESUME_AUDIO_PACKAGING_MODE_CHANGED')
        files=api.compile_export(project_path,package_registered_audio=mode);subject=report['subject_sha256']
        render=api.presentation_snapshot(project_path)
        if api.snapshot(project_path)!=subject:raise ValueError('BUILD_INPUT_CHANGED')
        expected={name:hashlib.sha256(item['text'].encode()).hexdigest() if item['kind']=='text' else api.digest(item['source']) for name,item in files.items()}
        for name in expected:
            target=folder/name
            if Path(name).is_absolute() or target.resolve()==folder.resolve() or folder.resolve() not in target.resolve().parents:
                raise ValueError('BUILD_STAGE_PATH_ESCAPE')
        identity={'project':str(Path(project_path).resolve()),'output':str(dest),'subject':subject,'render':render,'expected':expected,'package_registered_audio':mode}
        if state is not None:
            old_identity=dict(state['identity'])
            if state['protocol']=='prompt-build-journal/2':old_identity['package_registered_audio']=True
            if old_identity!=identity:raise ValueError('BUILD_RESUME_INPUT_CHANGED_USE_NEW_OUTPUT')
            if any(name not in expected or sha!=expected[name] for name,sha in state['completed'].items()):raise ValueError('BUILD_JOURNAL_INVALID')
        else:
            if dest.exists():raise ValueError('BUILD_UNTRACKED_OUTPUT')
            if stage.exists() and any(stage.rglob('*')):raise ValueError('BUILD_UNTRACKED_STAGE')
            state={'protocol':'prompt-build-journal/3','identity':identity,'completed':{},'status':'writing'}
            atomic_text(journal,json_text(state))
        if dest.exists():
            # A rename can commit successfully before the journal update does.
            # Reuse requires current bytes and the same complete input identity.
            _fixed_file_set(api,dest,expected)
            verified=api.verify_export(project_path,dest,work_root=work)
            if verified['errors']:return verified
            if api.snapshot(project_path)!=subject or api.presentation_snapshot(project_path)!=render:raise ValueError('BUILD_INPUT_CHANGED')
            state['completed']=expected.copy();state['status']='committed';atomic_text(journal,json_text(state))
            return {'status':'DRAFT_EXPORT_REUSED','output':str(dest),'work':str(work),'quality_verified_by_tool':False,'production_released':False}
        if state.get('status')=='committed':raise ValueError('BUILD_COMMITTED_OUTPUT_MISSING')
        folder.mkdir(parents=True,exist_ok=True)
        actual={q.relative_to(folder).as_posix() for q in folder.rglob('*') if q.is_file()}
        for name in sorted(actual-set(expected)):
            orphan=folder/name
            owned=any(orphan.parent==folder/Path(key).parent and orphan.name.startswith('.'+Path(key).name+'.') and orphan.name.endswith('.tmp') and len(orphan.name[len(Path(key).name)+2:-4])==32 and all(c in '0123456789abcdef' for c in orphan.name[len(Path(key).name)+2:-4]) for key in expected)
            if not owned or orphan.is_symlink():raise ValueError('BUILD_STAGE_UNTRACKED_FILE')
            kept=work/'interrupted-files'/name;kept.parent.mkdir(parents=True,exist_ok=True)
            if kept.exists():raise ValueError('BUILD_ORPHAN_COLLISION')
            orphan.rename(kept);state.setdefault('interrupted_temps',[]).append({'path':name,'sha256':api.digest(kept)})
        if actual-set(expected):atomic_text(journal,json_text(state))
        for name in state['completed']:
            if not (folder/name).is_file():raise ValueError('BUILD_STAGE_FILE_CHANGED:'+name)
        _fixed_file_set(api,folder,expected,partial=True)
        reused=0;written=0
        for name,item in files.items():
            target=folder/name;target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists():reused+=1
            elif item['kind']=='text':atomic_text(target,item['text']);written+=1
            else:
                tmp=target.with_name('.'+target.name+'.'+uuid.uuid4().hex+'.tmp')
                try:
                    shutil.copyfile(item['source'],tmp)
                    with tmp.open('r+b') as stream:stream.flush();os.fsync(stream.fileno())
                    if api.digest(tmp)!=expected[name]:raise ValueError('BUILD_SOURCE_CHANGED:'+name)
                    os.replace(tmp,target);written+=1
                finally:
                    if tmp.exists():tmp.unlink()
            state['completed'][name]=expected[name];atomic_text(journal,json_text(state))
        if api.snapshot(project_path)!=subject or api.presentation_snapshot(project_path)!=render:raise ValueError('BUILD_INPUT_CHANGED')
        manifest={'protocol':api.PROTOCOL,'subject_sha256':subject,'render_sha256':render,'status':'DRAFT_EXPORT_NOT_RELEASE',
                  'files':[api.ref(folder/name,folder) for name in sorted(files)],'quality_verified_by_tool':False,'clipboard_tested':False,
                  'package_registered_audio':mode}
        if state['protocol']=='prompt-build-journal/2':manifest.pop('package_registered_audio')
        manifest_path=work/'manifest.json';manifest_text=json_text(manifest)
        if manifest_path.exists() and manifest_path.read_text(encoding='utf-8')!=manifest_text:
            raise ValueError('BUILD_MANIFEST_CHANGED')
        atomic_text(manifest_path,manifest_text)
        verified=api.verify_export(project_path,folder,work_root=work)
        if verified['errors']:return verified
        if api.snapshot(project_path)!=subject or api.presentation_snapshot(project_path)!=render:raise ValueError('BUILD_INPUT_CHANGED')
        folder.rename(dest)
        state['status']='committed';atomic_text(journal,json_text(state))
        return {'status':'DRAFT_EXPORT_WRITTEN','output':str(dest),'work':str(work),'subject_sha256':subject,'render_sha256':render,
                'warnings':report['warnings'],'quality_verified_by_tool':False,'production_released':False,'reused_files':reused,'written_files':written}

def _fixed_file_set(api,folder,expected,partial=False):
    folder=Path(folder)
    errors=fixed_export.path_set_errors(folder,expected,partial)
    if any(not error.startswith('EXPORT_PATH_SET_MISSING_FILE:') for error in errors):
        raise ValueError('BUILD_STAGE_UNTRACKED_FILE')
    for name,sha in expected.items():
        q=folder/name
        if q.is_file() and api.digest(q)!=sha:raise ValueError('BUILD_STAGE_FILE_CHANGED:'+name)
    if errors:raise ValueError('BUILD_OUTPUT_INCOMPLETE')

def recoverable_build(api,project_path,out,resume=False,package_registered_audio=None):
    if api.load(project_path).get('workflow_contract_version')=='1.6.7-a':
        return _fixed_build(api,project_path,out,resume,package_registered_audio)
    report=api.check(project_path,'draft')
    if report['errors']:return report
    dest=api.outside(out);dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists():
        if not resume:raise ValueError('New export directory required, refusing overwrite')
        verified=api.verify_export(project_path,dest)
        if verified['errors']:return verified
        return {'status':'DRAFT_EXPORT_REUSED','output':str(dest),'quality_verified_by_tool':False,'production_released':False}
    stage=dest.with_name('.'+dest.name+'.partial');folder=stage/'files';journal=stage/'journal.json'
    if stage.resolve().parent!=dest.parent.resolve() or folder.resolve().parent!=stage.resolve():raise ValueError('BUILD_STAGE_PATH_ESCAPE')
    with task_lock(stage):
        files=api.compile_export(project_path);subject=report['subject_sha256']
        project_version=api.load(project_path).get('workflow_contract_version','')
        split=str(project_version).startswith('1.6.')
        render=api.presentation_snapshot(project_path) if split else None
        if api.snapshot(project_path)!=subject:raise ValueError('BUILD_INPUT_CHANGED')
        expected={name:hashlib.sha256(item['text'].encode()).hexdigest() if item['kind']=='text' else api.digest(item['source']) for name,item in files.items()}
        identity={'project':str(Path(project_path).resolve()),'subject':subject,'expected':expected}
        if split:identity['render']=render
        if journal.exists():
            if not resume:raise ValueError('BUILD_INTERRUPTED_USE_RESUME_BUILD')
            state=api.load(journal)
            if state.get('protocol')!='prompt-build-journal/1' or not isinstance(state.get('completed'),dict):raise ValueError('BUILD_JOURNAL_INVALID')
            if state.get('identity')!=identity:raise ValueError('BUILD_RESUME_INPUT_CHANGED_USE_NEW_OUTPUT')
        else:
            if folder.exists() and any(folder.rglob('*')):raise ValueError('BUILD_UNTRACKED_STAGE')
            state={'protocol':'prompt-build-journal/1','identity':identity,'completed':{},'status':'writing'}
            atomic_text(journal,json_text(state))
        folder.mkdir(exist_ok=True)
        actual={q.relative_to(folder).as_posix() for q in folder.rglob('*') if q.is_file()}
        extra=actual-set(expected)-{'manifest.json'}
        # An abrupt exit can leave an owned atomic-copy temp. Retain it outside
        # the canonical file set; never treat arbitrary extra files as resumable.
        for name in sorted(extra):
            orphan=folder/name
            owned=any(orphan.parent==folder/Path(key).parent and orphan.name.startswith('.'+Path(key).name+'.') and orphan.name.endswith('.tmp') and len(orphan.name[len(Path(key).name)+2:-4])==32 and all(c in '0123456789abcdef' for c in orphan.name[len(Path(key).name)+2:-4]) for key in list(expected)+['manifest.json'])
            if not owned:raise ValueError('BUILD_STAGE_UNTRACKED_FILE')
            kept=stage/'interrupted-files'/name;kept.parent.mkdir(parents=True,exist_ok=True)
            if kept.exists():raise ValueError('BUILD_ORPHAN_COLLISION')
            orphan.rename(kept)
            state.setdefault('interrupted_temps',[]).append({'path':name,'sha256':api.digest(kept)})
        if extra:atomic_text(journal,json_text(state))
        reused=0;written=0
        for name,item in files.items():
            target=folder/name;target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists():
                if api.digest(target)!=expected[name]:raise ValueError('BUILD_STAGE_FILE_CHANGED:'+name)
                reused+=1
            elif item['kind']=='text':atomic_text(target,item['text']);written+=1
            else:
                tmp=target.with_name('.'+target.name+'.'+uuid.uuid4().hex+'.tmp')
                try:
                    shutil.copyfile(item['source'],tmp)
                    with tmp.open('r+b') as stream:stream.flush();os.fsync(stream.fileno())
                    if api.digest(tmp)!=expected[name]:raise ValueError('BUILD_SOURCE_CHANGED:'+name)
                    os.replace(tmp,target);written+=1
                finally:
                    if tmp.exists():tmp.unlink()
            state['completed'][name]=expected[name];atomic_text(journal,json_text(state))
        if api.snapshot(project_path)!=subject:raise ValueError('BUILD_INPUT_CHANGED')
        if split and api.presentation_snapshot(project_path)!=render:raise ValueError('BUILD_RENDER_INPUT_CHANGED')
        manifest={'protocol':api.PROTOCOL,'subject_sha256':subject,'status':'DRAFT_EXPORT_NOT_RELEASE',
                  'files':[api.ref(folder/name,folder) for name in sorted(files)],'quality_verified_by_tool':False,'clipboard_tested':False}
        if split:manifest['render_sha256']=render
        atomic_text(folder/'manifest.json',json_text(manifest))
        verified=api.verify_export(project_path,folder)
        if verified['errors']:return verified
        if api.snapshot(project_path)!=subject:raise ValueError('BUILD_INPUT_CHANGED')
        if split and api.presentation_snapshot(project_path)!=render:raise ValueError('BUILD_RENDER_INPUT_CHANGED')
        folder.rename(dest)
        state['status']='committed';atomic_text(journal,json_text(state))
        return {'status':'DRAFT_EXPORT_WRITTEN','output':str(dest),'subject_sha256':subject,
                'render_sha256':render,'warnings':report['warnings'],'quality_verified_by_tool':False,'reused_files':reused,'written_files':written}

def ledger_identity(api,project_path):
    p,project,*_=api.read_task(project_path)
    return {'project_id':project['project_id'],'task_identity':str(p.resolve()),
            'policy_fingerprint':api.object_hash(api.policy_identity(project))}

def ledger_pool_entry(target):
    return {'subject_sha256':target['subject_sha256'],'fields':target['fields'],'bindings':target['bindings'],
            'rendered_text':target['rendered_text'],'rendered_sha256':target.get('rendered_sha256')}

def ledger_pool_keys(api,project_path):
    """Split ledgers keep rendered wording as evidence but never compare it for retention."""
    p,project,*_=api.read_task(project_path)
    return ('subject_sha256','fields','bindings') if api.split_signatures(project) else ('subject_sha256','fields','bindings','rendered_text')

def pool_view(entry,keys):
    return {k:(entry or {}).get(k) for k in keys}

def ledger_template(api,project_path,previous=None):
    targets=api.continuity_targets(project_path);current=api.snapshot(project_path)
    identity=ledger_identity(api,project_path)
    same_identity=bool(previous) and all(previous.get(k)==v for k,v in identity.items())
    prior={r.get('target'):r for r in (previous or {}).get('items',[])}
    prior_pool=(previous or {}).get('evidence_pool',{})
    keys=ledger_pool_keys(api,project_path)
    pool={};rows=[];retained=[];changed=[]
    for target in targets:
        key=target['target'];pool[key]=ledger_pool_entry(target)
        old=prior.get(key)
        if (same_identity and previous.get('protocol')=='prompt-continuity-ledger/2' and old
                and old.get('subject_sha256')==target['subject_sha256']
                and pool_view(prior_pool.get(key),keys)==pool_view(pool[key],keys)):
            row=copy.deepcopy(old)
            short=row.get('short_shot_review')
            if isinstance(short,dict):
                evidence=short.get('evidence')
                path=api.resolve(evidence,Path(project_path).resolve().parent) if isinstance(evidence,dict) and evidence.get('path') else None
                if path is None or not path.is_file() or not api.sha_equal(api.digest(path),evidence.get('sha256')):
                    row.pop('short_shot_review',None)
            rows.append(row);retained.append(key)
        else:
            rows.append({'target':key,'subject_sha256':target['subject_sha256'],
                'checks':{d:{'status':'pending','reason':'','anchor_ref':key,'checked_fields':list(target['fields'])} for d in api.CONTINUITY_DOMAINS}})
            changed.append(key)
    return {'protocol':'prompt-continuity-ledger/2',**identity,'scope':'prompt_text_only','status':'pending','reviewer':'',
            'subject_sha256':current,'quality':quality_contract.template(api,project_path,targets,(previous or {}).get('quality'),same_identity),'evidence_pool':pool,'items':rows,'refresh':{'retained':retained,'recheck':changed},
            'note':'Generated anchors are not review. Only unchanged targets retain actual findings including fail. Changed targets pending; current root sign-off still required.'}

def short_shot_reviews(api,project_path,file_check):
    """Read explicit short-shot findings from the existing bound, current ledger."""
    p,project,rp,resources,bp,batch=api.read_task(project_path)
    record=batch.get('reviews',{}).get('continuity',{})
    evidence=record.get('evidence')
    if record.get('status') not in ('pending','pass') or not isinstance(evidence,dict):return {}
    path=file_check(evidence,p.parent,'short_shot_review_ledger')
    if path is None or not api.sha_equal(api.digest(path),evidence.get('sha256')):return {}
    try:
        report=api.load(path)
        current=api.snapshot(p)
        if (not isinstance(report,dict) or report.get('protocol')!='prompt-continuity-ledger/2'
                or report.get('scope')!='prompt_text_only'
                or not api.sha_equal(record.get('subject_sha256'),current)
                or not api.sha_equal(report.get('subject_sha256'),current)):return {}
        targets=api.continuity_targets(p)
        expanded=expand_ledger(api,report,targets,p)
        expected={t['target']:t for t in targets}
        rows=expanded.get('items',[])
        keys=[r.get('target') for r in rows]
        if len(keys)!=len(set(keys)) or set(keys)!=set(expected):return {}
        return {r['target'][5:]:r['short_shot_review'] for r in rows
                if r['target'].startswith('shot:') and 'short_shot_review' in r
                and api.sha_equal(r.get('subject_sha256'),expected[r['target']]['subject_sha256'])}
    except (ValueError,OSError,UnicodeError,KeyError,TypeError):
        return {}


def expand_ledger(api,report,targets,project_path):
    if any(report.get(k)!=v for k,v in ledger_identity(api,project_path).items()):raise ValueError('CONTINUITY_LEDGER_WRONG_TASK_OR_POLICY')
    keys=ledger_pool_keys(api,project_path)
    pool={t['target']:ledger_pool_entry(t) for t in targets}
    stored=report.get('evidence_pool')
    if not isinstance(stored,dict) or set(stored)!=set(pool):raise ValueError('CONTINUITY_LEDGER_POOL_STALE_OR_CHANGED')
    for key in pool:
        if pool_view(stored.get(key),keys)!=pool_view(pool[key],keys):raise ValueError('CONTINUITY_LEDGER_POOL_STALE_OR_CHANGED')
    result=copy.deepcopy(report);result['protocol']='prompt-continuity-review/1'
    for row in result.get('items',[]):
        entry=stored.get(row.get('target'))
        if entry is None:raise ValueError('CONTINUITY_LEDGER_TARGET_UNKNOWN')
        # Evidence keeps what the reviewer actually read; later wording drift is
        # reported by validate/render-diff instead of rewriting the evidence.
        row['bindings']=entry['bindings']
        row['rendered_text']=entry.get('rendered_text')
        if 'rendered_sha256' in entry:row['rendered_sha256']=entry['rendered_sha256']
        for finding in row.get('checks',{}).values():
            check_keys=finding.get('checked_fields')
            if finding.get('anchor_ref')!=row['target'] or not isinstance(check_keys,list) or len(check_keys)!=len(set(check_keys)) or any(k not in entry['fields'] for k in check_keys):
                raise ValueError('CONTINUITY_LEDGER_ANCHOR_INVALID')
            finding['checked_text']={key:entry['fields'][key] for key in check_keys}
    return result
