"""Optimistic patches using the existing three-container redo transaction.

No approvals are inferred. Baselines and factual movement notes are evidence only.
"""
import copy
import hashlib
import json
from pathlib import Path
import batch_runtime
from prompt_presentation import distinct_shots

NAMES=('project.json','resources.json','batch.json')
SHOT_FIELDS={'environment','photography','space','picture','end_state','sfx','transition','visibility.mouth_visible_ids'}
SEGMENT_FIELDS={'sound'}
RESOURCE_FIELDS={'anchors','embedded_environment'}


def _value(obj, key):
    if key == 'end_state':
        return obj.get('continuity', {}).get('end_state') if isinstance(obj.get('continuity'), dict) else None
    if key == 'visibility.mouth_visible_ids':
        return obj.get('visibility', {}).get('mouth_visible_ids') if isinstance(obj.get('visibility'), dict) else None
    return obj.get(key)


def generation(api,p):
    return {name:api.digest(p.parent/name) for name in NAMES}


def check_changed_views(project, batch, changed):
    """Only reassess edges incident to the edited targets, including segment boundaries."""
    if not changed or not distinct_shots(project):
        return
    from production_contract import visible_cut_errors, visible_cut_detail
    previous = None
    for seg in batch['segments']:
        episode = str(seg['episode']).zfill(2)
        for index, shot in enumerate(seg['shots'], 1):
            key = seg['id'] + '/shot%02d' % index
            opening = shot.get('photography', {}).get('relation') == 'opening'
            if previous and (previous[0] == episode or not opening) and (key in changed or previous[1] in changed):
                codes = visible_cut_errors(previous[2], shot)
                if codes:
                    raise ValueError(f'{codes[0]}:{previous[1]} → {key} ' + visible_cut_detail(previous[2], shot))
            previous = episode, key, shot


def plan(api,path):
    p,project,rp,resources,bp,batch=api.read_task(path)
    api.require_prompt_intake(project,p.parent)
    targets=api.prompt_target_episodes(project)
    scoped=dict(batch, segments=[seg for seg in batch.get('segments',[]) if api.ep(seg.get('episode')) in targets])
    result=api.column_contract.propose(project,resources,scoped)
    result.update(project_id=project['project_id'],before=generation(api,p),
                  note='Suggestions only. Review new designs and fact movement; no semantic approval.')
    return result


def apply(api,path,patch_path,backup=None,write_changes=False):
    p,project,rp,resources,bp,batch=api.read_task(path)
    api.require_prompt_intake(project,p.parent)
    if not api.column_contract.enabled(project):raise ValueError('COLUMN_CONTRACT_NOT_ADOPTED')
    raw=Path(patch_path).read_bytes()
    patch=json.loads(raw.decode('utf-8-sig'))
    if patch.get('protocol')!='prompt-column-patch/1' or patch.get('project_id')!=project['project_id']:
        raise ValueError('COLUMN_PATCH_WRONG_PROJECT_OR_PROTOCOL')
    if set(patch.get('before',{}))!=set(NAMES):raise ValueError('COLUMN_PATCH_GENERATION_REQUIRED')
    original={n:(p.parent/n).read_bytes().decode('utf-8') for n in NAMES}
    current=generation(api,p)
    segments={s['id']:s for s in batch['segments']}
    shots={api.shot_key(s,i):sh for s in batch['segments'] for i,sh in enumerate(s['shots'])}
    shot_segments={api.shot_key(s,i):s for s in batch['segments'] for i,sh in enumerate(s['shots'])}
    items={r['id']:r for r in resources['items']}
    # Validate every affected original segment before applying any part of the patch.
    from segment_reflow import _header_values, derive_header, _header_range_marker
    header_values={}
    for kind, rows, objects, key in [('segment',patch.get('segments',[]),segments,'id'),
                                     ('shot',patch.get('shots',[]),shots,'target')]:
        if not isinstance(rows,list):raise ValueError('COLUMN_PATCH_ROWS_INVALID')
        for row in rows:
            if not isinstance(row,dict):raise ValueError('COLUMN_PATCH_ROW_INVALID')
            ident=row.get(key);obj=objects.get(ident);fields=row.get('set')
            if obj is None or not isinstance(fields,dict) or not fields:continue
            if all(_value(obj,k)==v for k,v in fields.items()):continue
            owner=obj if kind=='segment' else shot_segments[ident]
            sid=owner['id']
            if sid not in header_values:
                header_values[sid]=(copy.deepcopy(_header_values(owner)), 'header_context' in owner)
    for row in patch.get('segments',[]):
        if not isinstance(row,dict):continue
        fields=row.get('set');sid=row.get('id');owner=segments.get(sid)
        if (owner is not None and isinstance(fields,dict) and 'sound' in fields
                and fields['sound']!=owner.get('sound') and sid in header_values):
            values,_=header_values[sid]
            if len({v['sound'] for v in values}) != 1 or _header_range_marker(fields['sound']):
                raise ValueError('COLUMN_PATCH_SOUND_PER_SHOT_REQUIRED:'+str(sid))
            for value in values:value['sound']=fields['sound']
    changes=[];seen=set();changed_views=set()
    shot_fields = SHOT_FIELDS | {'visible_cut_review'} if distinct_shots(project) else SHOT_FIELDS
    # Segment hashes include their shots, so check segment targets before editing shots.
    for kind,rows,objects,allowed,key in [('segment',patch.get('segments',[]),segments,SEGMENT_FIELDS,'id'),
                                         ('shot',patch.get('shots',[]),shots,shot_fields,'target'),
                                         ('resource',patch.get('resources',[]),items,RESOURCE_FIELDS,'id')]:
        if not isinstance(rows,list):raise ValueError('COLUMN_PATCH_ROWS_INVALID')
        for row in rows:
            if not isinstance(row,dict):raise ValueError('COLUMN_PATCH_ROW_INVALID')
            ident=row.get(key);obj=objects.get(ident);fields=row.get('set')
            if (kind,ident) in seen:raise ValueError('COLUMN_PATCH_DUPLICATE_TARGET')
            seen.add((kind,ident))
            if obj is None or not isinstance(fields,dict) or not fields or set(fields)-allowed:
                raise ValueError('COLUMN_PATCH_FIELD_OR_TARGET_INVALID')
            if kind in ('segment','shot'):
                owner = obj if kind == 'segment' else shot_segments[ident]
                api.require_prompt_episode(project, owner.get('episode'))
            if not isinstance(row.get('before_sha256'),str):raise ValueError('COLUMN_PATCH_SUBJECT_REQUIRED')
            equal=all(_value(obj,k)==v for k,v in fields.items())
            if kind == 'resource' and not equal:
                targets=api.prompt_target_episodes(project)
                if any(api.ep(seg.get('episode')) not in targets and
                       (ident in api.segment_resource_ids(seg) or any(
                           isinstance(sh.get('environment'), dict) and sh['environment'].get('resource_id') == ident
                           for sh in seg.get('shots', []))) for seg in batch['segments']):
                    raise ValueError('INTAKE_SHARED_RESOURCE_OUTSIDE_TARGET:' + str(ident))
            if not equal and api.object_hash(obj)!=row['before_sha256']:raise ValueError('COLUMN_PATCH_SUBJECT_STALE:'+str(ident))
            for k,v in fields.items():
                if k in ('space','picture','end_state','sfx','sound','transition') and (not isinstance(v,str) or not v.strip() or api.INTERNAL.search(v)):
                    raise ValueError('COLUMN_PATCH_TEXT_INVALID')
                if k=='end_state' and not isinstance(obj.get('continuity'),dict):
                    raise ValueError('COLUMN_PATCH_CONTINUITY_REQUIRED')
                if k in ('environment','photography','embedded_environment') and not isinstance(v,dict):
                    raise ValueError('COLUMN_PATCH_OBJECT_INVALID')
                if k=='visibility.mouth_visible_ids' and (not isinstance(obj.get('visibility'),dict)
                        or not isinstance(v,list) or any(not isinstance(x,str) for x in v)
                        or len(v)!=len(set(v)) or set(v)-set(obj.get('visible_ids',[]))):
                    raise ValueError('COLUMN_PATCH_MOUTH_VISIBILITY_INVALID')
                if k=='anchors' and (not isinstance(v,list) or any(not ((isinstance(a,str) and a.strip()) or
                       (isinstance(a,dict) and isinstance(a.get('text'),str) and a['text'].strip() and isinstance(a.get('basis'),str) and a['basis'].strip())) for a in v)):
                    raise ValueError('COLUMN_PATCH_ANCHORS_INVALID')
            if not equal:
                if kind=='shot' and set(fields)&{'space','picture','end_state','visibility.mouth_visible_ids'} and not row.get('fact_mapping'):
                    raise ValueError('COLUMN_PATCH_FACT_MAPPING_REQUIRED')
                old_photo,new_photo=obj.get('photography'),fields.get('photography')
                angle=obj.get('angle_key')
                mirror=(kind=='shot' and isinstance(old_photo,dict) and isinstance(new_photo,dict)
                        and old_photo!=new_photo and isinstance(angle,str) and angle.strip()
                        and angle==old_photo.get('viewpoint_key')
                        and isinstance(new_photo.get('viewpoint_key'),str) and new_photo['viewpoint_key'].strip())
                motion_mirror=(kind=='shot' and isinstance(old_photo,dict) and isinstance(new_photo,dict)
                        and obj.get('motion')==old_photo.get('body') and old_photo.get('body') in api.column_contract.BODY
                        and old_photo.get('body')!=new_photo.get('body')
                        and old_photo.get('optics')==new_photo.get('optics')=='none'
                        and old_photo.get('time_mode')==new_photo.get('time_mode')=='normal'
                        and not api.column_contract._motion_errors(dict(obj,photography=new_photo,motion=new_photo.get('body'))))
                derived_camera=(kind=='shot' and isinstance(old_photo,dict) and isinstance(new_photo,dict)
                        and old_photo!=new_photo and not api.remake_contract.transfer(obj)
                        and not api.column_contract._motion_errors(obj)
                        and obj.get('camera')==api.column_contract.motion_text(obj))
                old_composition=old_photo.get('composition') if isinstance(old_photo,dict) else None
                new_composition=new_photo.get('composition') if isinstance(new_photo,dict) else None
                framing_mirror=(kind=='shot' and not api.remake_contract.transfer(obj)
                        and isinstance(old_composition,list) and old_composition
                        and isinstance(new_composition,list) and new_composition
                        and all(isinstance(x,str) and x.strip() for x in old_composition+new_composition)
                        and obj.get('framing')=='；'.join(old_composition))
                changes.append(kind+':'+str(ident))
                if kind == 'shot' and set(fields) & {'environment','photography','picture','end_state','transition','visible_cut_review'}:
                    changed_views.add(ident)
                for field,value in fields.items():
                    if field=='end_state':obj['continuity']['end_state']=value
                    elif field=='visibility.mouth_visible_ids':obj['visibility']['mouth_visible_ids']=copy.deepcopy(value)
                    else:obj[field]=copy.deepcopy(value)
                if mirror:obj['angle_key']=new_photo['viewpoint_key']
                if motion_mirror:obj['motion']=new_photo['body']
                if derived_camera and not api.column_contract._motion_errors(obj):
                    obj['camera']=api.column_contract.motion_text(obj)
                if framing_mirror:obj['framing']='；'.join(new_composition)
    if not changes:return {'status':'COLUMN_PATCH_ALREADY_CURRENT','changes':[], 'quality_verified_by_tool':False}
    if current!=patch['before']:raise ValueError('COLUMN_PATCH_GENERATION_STALE')
    check_changed_views(project, batch, changed_views)
    for sid,(values,had_header) in header_values.items():
        if had_header:derive_header(segments[sid], values)
    # A changed design with a stale approval remains blocked by the normal check.
    findings=api.column_contract.findings(project,resources,batch,require_adopted=False,root=p.parent)
    if not write_changes:return {'status':'COLUMN_PATCH_PREVIEW_NOT_WRITTEN','changes':changes,'findings':findings,'quality_verified_by_tool':False}
    if not backup:raise ValueError('COLUMN_PATCH_BACKUP_REQUIRED')
    out=api.outside(backup)
    if out.exists():raise ValueError('COLUMN_PATCH_BACKUP_ALREADY_EXISTS')
    # Predict exact committed bytes so restore can reject later edits.
    api.segment_review.record_patch(api,project,json.loads(original['batch.json']),batch,patch_path,p.parent)
    next_project=copy.deepcopy(project)
    texts={'resources.json':batch_runtime.json_text(resources),'batch.json':batch_runtime.json_text(batch)}
    for name,key in [('resources.json','resources'),('batch.json','batch')]:
        next_project[key]={'path':name,'sha256':hashlib.sha256(texts[name].encode()).hexdigest()}
    texts['project.json']=batch_runtime.json_text(next_project)
    record={'protocol':'prompt-column-restore/1','project_id':project['project_id'],
            'task':str(p),'files':[{'name':n,'before':original[n],
               'before_sha256':current[n],'after_sha256':hashlib.sha256(texts[n].encode()).hexdigest()} for n in NAMES],
            'changes':changes,'patch':api.ref(patch_path,out.parent),
            'note':'External ledgers were not modified; old judgments remain historical, current checks decide staleness.'}
    api.write(out,record,fresh=True)
    batch_runtime.save_containers(api,p,project,rp,resources,bp,batch,expected_files=current,
                                  expected_inputs={**api.prompt_intake_dependency(project,p.parent),Path(patch_path).resolve():hashlib.sha256(raw).hexdigest()})
    return {'status':'COLUMN_PATCH_APPLIED_NOT_REVIEWED','changes':changes,'backup':str(out),'findings':findings,'quality_verified_by_tool':False,
            **api.segment_review.affected_queue(api,p,project,batch,
                set(header_values) | {seg['id'] for seg in batch['segments'] for shot in seg['shots']
                      if any('resource:'+rid in changes for rid in api.shot_context_ids(shot))})}


def restore(api,path,backup,write_changes=False):
    p=Path(path).resolve();record=api.load(backup)
    if record.get('protocol')!='prompt-column-restore/1' or record.get('task')!=str(p):raise ValueError('COLUMN_RESTORE_WRONG_TASK')
    rows=record.get('files',[])
    if len(rows)!=3 or {r.get('name') for r in rows}!=set(NAMES):raise ValueError('COLUMN_RESTORE_INVALID')
    with batch_runtime.task_lock(p.parent):
        batch_runtime.recover_task(api,p.parent)
        current=generation(api,p)
        if all(current[r['name']]==r['before_sha256'] for r in rows):return {'status':'COLUMN_RESTORE_ALREADY_CURRENT'}
        for r in rows:
            if hashlib.sha256(r['before'].encode()).hexdigest()!=r['before_sha256']:raise ValueError('COLUMN_RESTORE_BASE_CORRUPT')
            if current[r['name']]!=r['after_sha256']:raise ValueError('COLUMN_RESTORE_LATER_EDIT_CONFLICT:'+r['name'])
        if not write_changes:return {'status':'COLUMN_RESTORE_PREVIEW_NOT_WRITTEN'}
        journal={'protocol':'prompt-task-transaction/1','project_id':record['project_id'],
                 'files':[{'name':r['name'],'old':r['after_sha256'],'new':r['before_sha256'],'text':r['before']} for r in rows]}
        batch_runtime.atomic_text(p.parent/'.task-transaction.json',batch_runtime.json_text(journal))
        batch_runtime.recover_task(api,p.parent)
    return {'status':'COLUMN_RESTORED_NOT_REVIEWED','quality_verified_by_tool':False}
