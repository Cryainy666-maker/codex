"""Bind existing source maps to adopted units/shots; never infer observed facts or review."""
import copy
import hashlib
import json
import math
from decimal import Decimal, DecimalException, ROUND_HALF_UP, ROUND_CEILING
from types import MappingProxyType
import re
from functools import lru_cache
from pathlib import Path

PROTOCOL = 'remake-routing/1'
MAP_PROTOCOL = 'remake-source-map/1'
MODES = {'source_transfer', 'redesign'}
OBSERVED_PHOTO = ('body','optics','time_mode','direction','optics_direction','focus_from','focus_to',
                  'camera_pos','camera_angle','composition','dof','viewpoint_key','subject_ids','path_id',
                  'camera_height_m','camera_distance_m','lens_mm','aperture','time_effect')


def transfer(shot):
    return shot.get('remake_binding', {}).get('execution_mode') == 'source_transfer'


def ref_path(ref, base):
    path = Path(ref['path'])
    return path.resolve() if path.is_absolute() else (Path(base)/path).resolve()


@lru_cache(maxsize=4096)
def _digest_cached(path_text, size, modified_ns, created_ns):
    return hashlib.sha256(Path(path_text).read_bytes()).hexdigest()


def digest(path):
    path = Path(path).resolve()
    stat = path.stat()
    return _digest_cached(str(path), stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)


def valid_ref(ref, base):
    if (not isinstance(ref,dict) or not ref.get('path') or
        not re.fullmatch(r'[a-fA-F0-9]{64}',str(ref.get('sha256','')))):
        raise ValueError('REMAKE_VALID_FILE_REFERENCE_REQUIRED')
    path=ref_path(ref,base)
    if not path.is_file() or digest(path)!=ref['sha256'].lower():
        raise ValueError('REMAKE_REFERENCE_MISSING_OR_CHANGED')
    return path


def finite(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)


def load_map(project, root):
    route = project.get('remake', {})
    if route.get('protocol') != PROTOCOL:
        raise ValueError('REMAKE_ROUTING_PROTOCOL_REQUIRED')
    ref = route.get('source_map')
    if not isinstance(ref, dict) or not ref.get('path') or not ref.get('sha256'):
        raise ValueError('REMAKE_SOURCE_MAP_REQUIRED')
    path = ref_path(ref, root)
    if digest(path) != ref['sha256']:
        raise ValueError('REMAKE_SOURCE_MAP_CHANGED')
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if data.get('protocol') != MAP_PROTOCOL or data.get('project_id') != project.get('project_id'):
        raise ValueError('REMAKE_MAP_PROJECT_OR_PROTOCOL')
    if not isinstance(data.get('entries'), list) or not data['entries']:
        raise ValueError('REMAKE_MAP_ENTRIES_REQUIRED')
    return path, data


def referenced_files(project, root):
    """Current bytes of this mapping and its immutable upstream mapping/evidence refs."""
    if not project.get('remake'):
        return []
    route=project['remake']; result=[]; seen=set()
    def visit(ref, base, recurse=False):
        if not isinstance(ref,dict) or not ref.get('path'):
            return
        path=ref_path(ref,base)
        key=str(path)
        actual=digest(path) if path.is_file() else None
        result.append((key,actual,ref.get('sha256')))
        if recurse and key not in seen and path.is_file():
            seen.add(key)
            try: walk(json.loads(path.read_text(encoding='utf-8-sig')),path.parent)
            except (ValueError,UnicodeError): pass
    def walk(obj,base):
        if isinstance(obj,dict):
            parent_maps = obj.get('parent_maps')
            if isinstance(parent_maps, list):
                for ref in parent_maps:
                    if isinstance(ref, dict):
                        visit(dict(ref, role=ref.get('role') or 'source_map'), base, True)
            if 'path' in obj and 'sha256' in obj:
                visit(obj,base,obj.get('role')=='source_map')
            else:
                for key,value in obj.items():
                    if key != 'parent_maps': walk(value,base)
        elif isinstance(obj,list):
            for value in obj: walk(value,base)
    visit(route.get('source_map'),root,True)
    return result


def camera_content_sha256(units, shot):
    """Fingerprint the adopted performance before changing only its photography."""
    action_ids = shot.get('action_ids', [])
    speech = shot.get('speech', [])
    ids = list(dict.fromkeys([*action_ids, *(sp['unit_id'] for sp in speech)]))
    content = {'units': [units[uid] for uid in ids], 'actions': action_ids,
               'speech': speech, 'duration': shot['duration'],
               'phases': shot.get('action_phases', shot.get('state_facts', {}).get('actions', [])),
               'action_seconds': shot.get('action_seconds'), 'sound_effects': shot.get('sfx')}
    return hashlib.sha256(json.dumps(content, ensure_ascii=False, sort_keys=True,
                          separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()


def _camera_decision(ref, directory, project_id, key, content=None):
    file = valid_ref(ref, directory)
    decision = json.loads(file.read_text(encoding='utf-8-sig'))
    if (not isinstance(decision, dict) or decision.get('project_id') != project_id
            or decision.get('scope') != 'camera_only' or not isinstance(decision.get('shots'), dict)):
        raise ValueError('REMAKE_CAMERA_ONLY_CONTENT_OR_SCOPE_CHANGED: ' + key)
    locked = decision['shots'].get(key)
    if not isinstance(locked, str) or not re.fullmatch('[0-9a-f]{64}', locked) or (content and content != locked):
        raise ValueError('REMAKE_CAMERA_ONLY_CONTENT_OR_SCOPE_CHANGED: ' + key)


def source_cut_plan(project, root, source_map=None, *, batch=None, segment_ids=None):
    """Read-only preflight for the mapped target numbers, before camera binding or authoring."""
    if project.get('distinct_shot_contract') != 'visible-cut/1':
        return {'status': 'SOURCE_CUT_POLICY_NOT_ADOPTED', 'pairs': []}
    if source_map is not None:
        path = Path(source_map).resolve()
        project = dict(project, remake={'protocol': PROTOCOL, 'source_map': {
            'path': str(path), 'sha256': digest(path)}})
    if not project.get('remake'):
        return {'status': 'NO_SOURCE_SPLITS', 'pairs': []}
    path, data = load_map(project, root)
    episodes = {str(ep).zfill(2) for ep in project.get('target_episodes') or []}
    if data.get('stage') in ('analysis', 'script'):
        if segment_ids:
            raise ValueError('REMAKE_PLAN_PARENT_HAS_NO_TARGET_SEGMENTS')
        from workflow_contract import timing_context
        timing = timing_context(project)
        limits = [timing['absolute_max'] or 3, timing['project_shot_max'],
                  timing['project_shot_hard_max'], timing['project_camera_max']]
        cap = min(limit for limit in limits if finite(limit) and limit > 0)
        candidates = []
        for entry in data['entries']:
            if entry.get('execution_mode') != 'source_transfer':
                continue
            if episodes and entry.get('episode') is not None and str(entry['episode']).zfill(2) not in episodes:
                continue
            for shot in entry.get('source_shots', []):
                if shot['end'] - shot['start'] > cap + 1e-7:
                    candidates.append({'event_id': entry['id'], 'source_shot_id': shot['id'],
                                       'source_start': shot['start'], 'source_end': shot['end']})
        return {'status': 'SOURCE_LENGTH_PLANNING', 'planning_cap': cap, 'long_sources': candidates, 'pairs': []}
    units = {u['id']: u for u in (batch or {}).get('story_units', [])}
    shots = {f"{seg['id']}/shot{i:02d}": shot for seg in (batch or {}).get('segments', [])
             for i, shot in enumerate(seg['shots'], 1)}
    pairs = []
    previous = None
    targets = [(entry.get('execution_mode'), target) for entry in data['entries'] for target in entry['shots']]
    known_segments = {target['target'].rsplit('/shot', 1)[0] for _, target in targets}
    selected = set(segment_ids) if segment_ids is not None else known_segments
    if not selected <= known_segments:
        raise ValueError('REMAKE_PLAN_UNKNOWN_SEGMENT')
    if episodes and (batch or {}).get('segments'):
        selected &= {s['id'] for s in batch['segments'] if str(s.get('episode')).zfill(2) in episodes}
    if shots and all(target.get('target') in shots for _, target in targets):
        order = {key: index for index, key in enumerate(shots)}
        targets.sort(key=lambda pair: order[pair[1]['target']])
    for mode, target in targets:
        if mode != 'source_transfer':
            previous = None
            continue
        pos = target['source_position']
        identity = (ref_path(pos['video'], path.parent), target['source_shot_id'])
        if target['target'].rsplit('/shot', 1)[0] not in selected:
            previous = (identity, target['target'])
            continue
        if 'camera_redesign' in target:
            key = target['target']
            content = camera_content_sha256(units, shots[key]) if key in shots else None
            _camera_decision(target['camera_redesign'], path.parent, project['project_id'], key, content)
        elif previous and previous[0] == identity:
            row = {'previous': previous[1], 'current': target['target'],
                   'source_shot_id': identity[1], 'source_start': pos['start'],
                   'source_end': pos['end']}
            if target['target'] in shots:
                row['content_sha256'] = camera_content_sha256(units, shots[target['target']])
            pairs.append(row)
        previous = (identity, target['target'])
    return {'status': 'SOURCE_SPLITS_REQUIRE_DESIGN' if pairs else 'NO_PENDING_SOURCE_SPLITS',
            'pairs': pairs}


def author_camera(project, shot, root):
    """Resolve a transfer author's existing binding against current map and observation bytes."""
    if not transfer(shot):
        return None
    if not isinstance(project, dict) or root is None:
        raise ValueError('REMAKE_AUTHOR_CURRENT_PROJECT_REQUIRED')
    path, data = load_map(project, root)
    for name, actual, expected in referenced_files(project, root):
        if actual is None or actual != expected:
            raise ValueError('REMAKE_REFERENCE_MISSING_OR_CHANGED')
    binding = shot['remake_binding']
    matches = [(entry, target) for entry in data['entries'] for target in entry.get('shots', [])
               if entry.get('id') == binding.get('event_id')
               and target.get('source_fact_id') == binding.get('source_fact_id')
               and target.get('source_shot_id') == binding.get('source_shot_id')]
    if not matches or any(binding != {
        'event_id': entry['id'], 'execution_mode': entry.get('execution_mode'),
        'source_fact_id': target.get('source_fact_id'), 'source_shot_id': target.get('source_shot_id'),
        'source_map_sha256': project['remake']['source_map']['sha256']} for entry, target in matches):
        raise ValueError('REMAKE_SHOT_BINDING_STALE')
    if shot.get('source_fact_id') != binding.get('source_fact_id'):
        raise ValueError('REMAKE_SOURCE_FACT_BINDING_CHANGED')
    observation = valid_ref(project.get('sources', {}).get('observations'), root)
    ledger = json.loads(observation.read_text(encoding='utf-8-sig'))
    rows = ledger.get('items', [])
    facts = [row for row in rows if row.get('id') == binding['source_fact_id']]
    if len(facts) != 1 or facts[0].get('status') != 'reviewed' or facts[0].get('basis_type') != 'source_frame':
        raise ValueError('REMAKE_OBSERVED_CAMERA_REQUIRED')
    camera = facts[0].get('source_camera', {})
    observed = camera.get('photography')
    if (not isinstance(observed, dict) or not all(k in observed for k in ('body', 'optics', 'time_mode', 'viewpoint_key', 'path_id'))
            or not all(camera.get(k) for k in ('size', 'motion', 'angle_key', 'camera', 'framing', 'relation'))):
        raise ValueError('REMAKE_OBSERVED_PHOTOGRAPHY_REQUIRED')
    if camera['motion'] == 'unknown' or any(observed[k] is None for k in ('body', 'optics', 'time_mode')):
        fact = facts[0]
        if (ledger.get('protocol') != 'prompt-source-facts/1' or ledger.get('project_id') != project.get('project_id')
                or not fact.get('reviewer') or not fact.get('basis') or fact.get('evidence_role') != 'source_reference'
                or len(matches) != 1 or fact.get('target') != matches[0][1].get('target')):
            raise ValueError('REMAKE_OBSERVED_CAMERA_REQUIRED')
        valid_ref(fact.get('evidence'), observation.parent)
    photo = shot.get('photography', {})
    if not isinstance(photo, dict) or any(k in photo and photo[k] != observed.get(k) for k in OBSERVED_PHOTO):
        raise ValueError('REMAKE_SOURCE_PHOTOGRAPHY_CHANGED')
    if photo.get('relation') != camera['relation']:
        raise ValueError('REMAKE_SOURCE_CUT_CHANGED')
    if shot.get('size') != camera['size'] or any(k in shot and shot[k] != camera[k]
            for k in ('motion', 'angle_key', 'camera', 'framing')):
        raise ValueError('REMAKE_SOURCE_CAMERA_CHANGED')
    return copy.deepcopy(camera)


def current_author_camera(project, shot, root=None):
    """Permit unknown camera values only against the current bound source."""
    try:
        if not transfer(shot) or not isinstance(project, dict):
            return False
        root = root or (Path(project['_path']).parent if project.get('_path') else None)
        return author_camera(project, shot, root) is not None
    except (ValueError, KeyError, TypeError, OSError, AttributeError):
        return False


def expected_bindings(project, batch, root):
    path,data=load_map(project,root)
    parents=data.get('parent_maps')
    if isinstance(parents, list):
        parents=[dict(ref, role=ref.get('role') or 'source_map') if isinstance(ref, dict) else ref
                 for ref in parents]
    if not isinstance(parents,list) or not parents:
        raise ValueError('REMAKE_ACCEPTED_PARENT_MAP_REQUIRED')
    parent_events={}; script_units={}; lineage={}; parent_dispositions=[]
    for ref in parents:
        parent_path=valid_ref(ref,path.parent)
        if ref.get('role')!='source_map' or parent_path==path:
            raise ValueError('REMAKE_PARENT_REFERENCE_INVALID')
        parent=json.loads(parent_path.read_text(encoding='utf-8-sig'))
        if parent.get('protocol')!=MAP_PROTOCOL or parent.get('project_id')!=project.get('project_id'):
            raise ValueError('REMAKE_PARENT_PROJECT_OR_PROTOCOL')
        if parent.get('stage') not in ('analysis','script'):
            raise ValueError('REMAKE_PARENT_STAGE_REQUIRED')
        parent_entries=parent.get('entries')
        if not isinstance(parent_entries,list) or not parent_entries:
            raise ValueError('REMAKE_PARENT_EVENTS_REQUIRED')
        layer_ids=set()
        for event in parent_entries:
            if not isinstance(event,dict) or not event.get('id'):
                raise ValueError('REMAKE_PARENT_EVENT_ID_REQUIRED')
            if event['id'] in layer_ids:
                raise ValueError('REMAKE_PARENT_EVENT_DUPLICATE')
            layer_ids.add(event['id'])
            event=copy.deepcopy(event)
            if parent.get('stage')=='script':
                adopted=event.get('unit_ids')
                if (not isinstance(adopted,list) or any(not isinstance(u,str) or not u for u in adopted)
                    or len(set(adopted))!=len(adopted)):
                    raise ValueError('REMAKE_PARENT_SCRIPT_UNITS_REQUIRED')
                if event['id'] in script_units and script_units[event['id']]!=set(adopted):
                    raise ValueError('REMAKE_PARENT_SCRIPT_UNIT_CONFLICT')
                script_units[event['id']]=set(adopted)
                origins=event.get('source_event_ids',[])
                if not isinstance(origins,list) or any(not isinstance(x,str) or not x for x in origins):
                    raise ValueError('REMAKE_PARENT_LINEAGE_INVALID')
                lineage[event['id']]=origins
            for source in event.get('source_shots',[]):
                if isinstance(source.get('video'),dict):
                    source['video']['path']=str(ref_path(source['video'],parent_path.parent))
            prior=parent_events.get(event['id'])
            if prior and (prior.get('execution_mode')!=event.get('execution_mode') or
                (prior.get('source_shots') and event.get('source_shots') and prior['source_shots']!=event['source_shots'])):
                raise ValueError('REMAKE_PARENT_FACT_CONFLICT')
            parent_events[event['id']]={**(prior or {}),**event}
        if parent.get('stage')=='script':
            parent_dispositions.append((parent.get('dispositions',[]),layer_ids,parent_path.parent))

    def dispositions(items, targets, base):
        if not isinstance(items,list):
            raise ValueError('REMAKE_DISPOSITIONS_INVALID')
        result={}
        for item in items:
            if not isinstance(item,dict):
                raise ValueError('REMAKE_DISPOSITION_REQUIRED')
            source=item.get('source_event_id'); kind=item.get('kind'); destinations=item.get('target_event_ids')
            if (source not in parent_events or source in result or kind not in ('deleted','merged','replaced')
                or not isinstance(item.get('reason'),str) or not item['reason'].strip()
                or not isinstance(destinations,list) or len(set(destinations))!=len(destinations)
                or any(x not in targets for x in destinations)
                or (kind=='deleted' and destinations) or (kind!='deleted' and not destinations)):
                raise ValueError('REMAKE_DISPOSITION_INVALID')
            valid_ref(item.get('decision'),base)
            result[source]=item
        return result

    inherited_dispositions={}
    for items,targets,base in parent_dispositions:
        for source,item in dispositions(items,targets,base).items():
            if source in inherited_dispositions and inherited_dispositions[source]!=item:
                raise ValueError('REMAKE_PARENT_DISPOSITION_CONFLICT')
            inherited_dispositions[source]=item

    def ancestors(keys):
        found=set(); active=set()
        def visit(key):
            if key not in parent_events:
                raise ValueError('REMAKE_PARENT_LINEAGE_UNKNOWN')
            if key in active:
                raise ValueError('REMAKE_PARENT_LINEAGE_CYCLE')
            if key in found:return
            active.add(key)
            for origin in lineage.get(key,[]):
                if origin!=key:visit(origin)
            active.remove(key);found.add(key)
        for key in keys:visit(key)
        return found

    rows={}; ids=set(); covered=set()
    used_parent=set(); consumed_script={key:set() for key in script_units}
    unit_rows={u['id']:u for u in batch.get('story_units',[])}
    units=set(unit_rows)
    actual={seg['id']+'/shot%02d'%(i+1):sh for seg in batch.get('segments',[]) for i,sh in enumerate(seg.get('shots',[]))}
    order={key:i for i,key in enumerate(actual)}
    for entry in data['entries']:
        if not isinstance(entry,dict) or not entry.get('id') or entry['id'] in ids:
            raise ValueError('REMAKE_EVENT_ID_DUPLICATE_OR_MISSING')
        ids.add(entry['id'])
        mode=entry.get('execution_mode')
        if mode not in MODES:
            raise ValueError('REMAKE_EXECUTION_MODE_REQUIRED')
        adopted=entry.get('unit_ids')
        if not isinstance(adopted,list) or not adopted or len(set(adopted))!=len(adopted) or not set(adopted)<=units:
            raise ValueError('REMAKE_ADOPTED_UNITS_INVALID')
        source_ids=entry.get('source_event_ids')
        if not isinstance(source_ids,list) or not all(isinstance(x,str) and x.strip() for x in source_ids):
            raise ValueError('REMAKE_SOURCE_EVENT_IDS_REQUIRED')
        if mode=='source_transfer' and not source_ids:
            raise ValueError('REMAKE_TRANSFER_SOURCE_REQUIRED')
        if mode=='redesign' and not isinstance(entry.get('decision'),dict):
            raise ValueError('REMAKE_ADOPTED_DESIGN_DECISION_REQUIRED')
        if mode=='redesign': valid_ref(entry['decision'],path.parent)
        if any(key not in parent_events for key in source_ids):
            raise ValueError('REMAKE_SOURCE_EVENT_NOT_IN_PARENT')
        used_parent.update(ancestors(source_ids))
        script_sources=set(source_ids)&set(script_units)
        if script_units:
            inherited=set().union(*(script_units[key] for key in script_sources)) if script_sources else set()
            if not set(adopted)<=inherited:
                raise ValueError('REMAKE_ADOPTED_SCRIPT_UNIT_CHANGED')
            for key in script_sources:
                consumed_script[key].update(set(adopted)&script_units[key])
        for source_id in source_ids:
            if parent_events[source_id].get('execution_mode')!=mode:
                raise ValueError('REMAKE_PARENT_EXECUTION_MODE_CHANGED')
        targets=entry.get('shots')
        if not isinstance(targets,list) or not targets:
            raise ValueError('REMAKE_SHOT_TARGETS_REQUIRED')
        consumed=set()
        last_by_video={}
        last_target=-1
        for target in targets:
            key=target.get('target') if isinstance(target,dict) else None
            if key not in actual or key in rows or not target.get('source_fact_id'):
                raise ValueError('REMAKE_TARGET_UNKNOWN_DUPLICATE_OR_NO_FACT')
            shot=actual[key]
            if order[key]<=last_target:
                raise ValueError('REMAKE_TARGET_ORDER_CHANGED')
            last_target=order[key]
            if shot.get('source_fact_id')!=target['source_fact_id']:
                raise ValueError('REMAKE_SOURCE_FACT_BINDING_CHANGED')
            used=set(shot.get('action_ids',[])) | {sp.get('unit_id') for sp in shot.get('speech',[])}
            consumed.update(used)
            if not used<=set(adopted):
                raise ValueError('REMAKE_SHOT_UNMAPPED_UNIT')
            if mode=='source_transfer':
                position=target.get('source_position',{})
                if (not target.get('source_shot_id') or not isinstance(position,dict)
                    or not finite(position.get('start')) or not finite(position.get('end'))
                    or position['start']<0 or position['end']<=position['start'] or not isinstance(position.get('video'),dict)):
                    raise ValueError('REMAKE_SOURCE_POSITION_REQUIRED')
                valid_ref(position['video'],path.parent)
                video=position['video'].get('path')
                if video in last_by_video and position['start']<last_by_video[video]:
                    raise ValueError('REMAKE_SOURCE_SHOT_ORDER_CHANGED')
                last_by_video[video]=position['start']
            effective_mode = mode
            if 'camera_redesign' in target:
                if project.get('distinct_shot_contract') != 'visible-cut/1' or mode != 'source_transfer':
                    raise ValueError('REMAKE_CAMERA_ONLY_POLICY_REQUIRED: ' + key)
                _camera_decision(target['camera_redesign'], path.parent, project['project_id'], key,
                                 camera_content_sha256(unit_rows, shot))
                if shot.get('photography', {}).get('relation') not in ('cut', 'opening'):
                    raise ValueError('REMAKE_CAMERA_ONLY_VISIBLE_CUT_REQUIRED: ' + key)
                effective_mode = 'redesign'
            rows[key]={'event_id':entry['id'],'execution_mode':effective_mode,'source_fact_id':target['source_fact_id'],
                       'source_shot_id':target.get('source_shot_id'), 'source_map_sha256':project['remake']['source_map']['sha256']}
        if consumed!=set(adopted):
            raise ValueError('REMAKE_EVENT_UNIT_COVERAGE_MISSING')
        if mode=='source_transfer':
            source_shots=[shot for source_id in source_ids for shot in parent_events[source_id].get('source_shots',[])]
            if not source_shots:
                raise ValueError('REMAKE_PARENT_SOURCE_SHOTS_REQUIRED')
            expected_ids=[shot['id'] for shot in source_shots]
            actual_ids=[target['source_shot_id'] for target in targets]
            collapsed=[value for i,value in enumerate(actual_ids) if not i or value!=actual_ids[i-1]]
            if collapsed!=expected_ids:
                raise ValueError('REMAKE_SOURCE_SHOT_COVERAGE_OR_ORDER_CHANGED')
            by_id={shot['id']:shot for shot in source_shots}
            for target in targets:
                position=target['source_position']; source=by_id[target['source_shot_id']]
                if (not finite(source.get('start')) or not finite(source.get('end'))
                    or position['start']<source['start'] or position['end']>source['end']
                    or ref_path(position['video'],path.parent)!=ref_path(source['video'],path.parent)
                    or position['video']['sha256']!=source['video']['sha256']):
                    raise ValueError('REMAKE_SOURCE_POSITION_NOT_IN_PARENT')
            for source in source_shots:
                pieces=[t['source_position'] for t in targets if t['source_shot_id']==source['id']]
                if pieces[0]['start']!=source['start'] or pieces[-1]['end']!=source['end']:
                    raise ValueError('REMAKE_SOURCE_SHOT_SLICE_COVERAGE_MISSING')
                if any(a['end']!=b['start'] for a,b in zip(pieces,pieces[1:])):
                    raise ValueError('REMAKE_SOURCE_SHOT_SLICE_GAP_OR_OVERLAP')
        covered.update(adopted)
    current_dispositions=dispositions(data.get('dispositions',[]),ids,path.parent)
    for source,item in current_dispositions.items():
        if source in used_parent or script_units.get(source):
            raise ValueError('REMAKE_ADOPTED_EVENT_DISPOSITION_CONFLICT')
        used_parent.update(ancestors([source]))
    # Accepted script decisions account for removed analysis events; prompts cannot delete adopted units.
    for source,item in inherited_dispositions.items():
        if item['kind']=='deleted' or set(item['target_event_ids'])<=used_parent:
            used_parent.update(ancestors([source]))
    if used_parent!=set(parent_events):
        raise ValueError('REMAKE_PARENT_EVENT_DESTINATION_MISSING')
    if any(consumed_script[key]!=value for key,value in script_units.items()):
        raise ValueError('REMAKE_ADOPTED_SCRIPT_UNIT_COVERAGE_MISSING')
    if covered!=units or set(rows)!=set(actual):
        raise ValueError('REMAKE_WHOLE_ADOPTED_COVERAGE_REQUIRED')
    seen={}; previous=None; last_end={}
    positions={t['target']:t for e in data['entries'] if e['execution_mode']=='source_transfer' for t in e['shots']}
    for key,shot in actual.items():
        if key not in positions:
            previous=None
            continue
        target=positions[key]; position=target['source_position']
        video=str(ref_path(position['video'],path.parent)); identity=(video,target['source_shot_id'])
        if video in last_end and position['start']<last_end[video]-1e-7:
            raise ValueError('REMAKE_GLOBAL_SOURCE_ORDER_OR_OVERLAP')
        if identity in seen:
            if (not previous or previous[0]!=identity or abs(position['start']-last_end[video])>1e-7):
                raise ValueError('REMAKE_DUPLICATED_SOURCE_SHOT')
            if project.get('distinct_shot_contract') == 'visible-cut/1':
                if not target.get('camera_redesign'):
                    raise ValueError(f"REMAKE_SOURCE_SPLIT_NEEDS_VISIBLE_CUT: {seen[identity]} → {key} ({identity[1]})")
            elif (shot.get('photography',{}).get('relation')!='continue'
                  or shot.get('photography',{}).get('unit_id')!=previous[1].get('photography',{}).get('unit_id')):
                raise ValueError('REMAKE_DUPLICATED_SOURCE_SHOT')
        seen[identity]=key; last_end[video]=position['end'];previous=(identity,shot)
    return rows,data


def bind(project,batch,root,source_map):
    """Produces current bindings only; existing judgments must be refreshed normally."""
    project=copy.deepcopy(project); batch=copy.deepcopy(batch)
    path=Path(source_map).resolve()
    project['remake']={'protocol':PROTOCOL,'source_map':{'path':str(path),'sha256':digest(path)}}
    rows,_=expected_bindings(project,batch,root)
    for seg in batch['segments']:
        for i,shot in enumerate(seg['shots']):
            shot['remake_binding']=rows[seg['id']+'/shot%02d'%(i+1)]
    return project,batch


def source_duration_error(target, shot):
    """Preserve raw cuts, exact centisecond projection, and evidenced speech extensions."""
    position = target['source_position']
    original = position['end'] - position['start']
    duration = shot.get('duration')
    if not finite(duration) or duration <= 0:
        return 'REMAKE_SOURCE_SHOT_SHORTENED'
    extension = target.get('timing_adjustment', {})
    centisecond = Decimal('0.01')
    try:
        raw = Decimal(str(position['end'])) - Decimal(str(position['start']))
        planned = Decimal(str(duration))
        rounded = raw.quantize(centisecond, rounding=ROUND_HALF_UP)
        ceiling = raw.quantize(centisecond, rounding=ROUND_CEILING)
    except DecimalException:
        return 'REMAKE_SOURCE_TIME_PROJECTION_INVALID'
    # An explicit projection must be valid even when it also matches HALF_UP.
    if isinstance(extension, dict) and extension.get('kind') == 'source_time_ceil_centisecond':
        if (finite(extension.get('source_start')) and finite(extension.get('source_end'))
                and extension['source_start'] == position['start'] and extension['source_end'] == position['end']
                and isinstance(extension.get('reason'), str) and extension['reason'].strip()
                and finite(extension.get('production_duration'))
                and Decimal(str(extension['production_duration'])) == planned
                and planned > raw and planned == ceiling):
            return None
        return 'REMAKE_SOURCE_TIME_PROJECTION_INVALID'
    if (planned == rounded
            and abs(planned - raw) <= centisecond / 2):
        return None
    if duration < original - 1e-7:
        return 'REMAKE_SOURCE_SHOT_SHORTENED'
    if duration > original + 1e-7:
        speech = shot.get('speech', [])
        if (not isinstance(extension, dict) or not extension.get('reason') or not isinstance(speech, list) or not speech
                or any(not isinstance(sp, dict) for sp in speech)
                or extension.get('speech_ranges') != [{k: sp.get(k) for k in ('unit_id', 'start', 'end')} for sp in speech]):
            return 'REMAKE_SPANISH_TIMING_BASIS_REQUIRED'
    return None


def validate(project,batch,root,file_check,err):
    if not project.get('remake'):
        if any(sh.get('remake_binding') for s in batch.get('segments',[]) for sh in s.get('shots',[])):
            err('REMAKE_PROJECT_ROUTING_REQUIRED')
        return
    try:
        bindings,data=expected_bindings(project,batch,root)
        for path,actual,expected in referenced_files(project,root):
            file_check({'path':path,'sha256':expected},root,'remake_map_dependency')
        observations_ref=project.get('sources',{}).get('observations')
        obs_path=ref_path(observations_ref,root)
        obs=json.loads(obs_path.read_text(encoding='utf-8-sig'))
        facts={row['id']:row for row in obs.get('items',[])}
        entries={row['id']:row for row in data['entries']}
        units={u['id']:u for u in batch.get('story_units',[])}
        for seg in batch.get('segments',[]):
            for i,shot in enumerate(seg.get('shots',[])):
                key=seg['id']+'/shot%02d'%(i+1)
                expected=bindings[key]
                if shot.get('remake_binding')!=expected:
                    err('REMAKE_SHOT_BINDING_STALE',key)
                fact=facts.get(expected['source_fact_id'],{})
                entry = entries[expected['event_id']]
                if expected['execution_mode']=='redesign':
                    if fact.get('basis_type')!='adopted_design':
                        err('REMAKE_DESIGN_FACT_BASIS_REQUIRED',key)
                    if entry['execution_mode'] == 'redesign':
                        continue
                origins={row['unit_id']:row for row in entry.get('source_speech',[])}
                for sp in shot.get('speech',[]):
                    origin=origins.get(sp['unit_id'],{})
                    adopted=units[sp['unit_id']]
                    if (not origin.get('source_utterance_id') or origin.get('speaker')!=adopted.get('speaker')
                        or origin.get('type')!=adopted.get('type')):
                        err('REMAKE_SOURCE_SPEAKER_OR_TYPE_CHANGED',key,sp['unit_id'])
                target=next(t for t in entry['shots'] if t['target']==key)
                duration_error = source_duration_error(target, shot)
                if duration_error: err(duration_error, key)
                if expected['execution_mode'] == 'redesign':
                    continue
                camera=fact.get('source_camera',{})
                if fact.get('basis_type')!='source_frame' or not camera or fact.get('status')!='reviewed':
                    err('REMAKE_OBSERVED_CAMERA_REQUIRED',key)
                    continue
                observed=camera.get('photography')
                photo=shot.get('photography',{})
                if not isinstance(observed,dict) or not all(k in observed for k in ('body','optics','time_mode')):
                    err('REMAKE_OBSERVED_PHOTOGRAPHY_REQUIRED',key)
                else:
                    for field in OBSERVED_PHOTO:
                        if observed.get(field)!=photo.get(field):
                            err('REMAKE_SOURCE_PHOTOGRAPHY_CHANGED',key,field)
                for field in ('size','motion','angle_key','camera','framing'):
                    if not camera.get(field) or camera[field]!=shot.get(field):
                        err('REMAKE_SOURCE_CAMERA_CHANGED',key,field)
                if camera.get('relation')!=shot.get('photography',{}).get('relation'):
                    err('REMAKE_SOURCE_CUT_CHANGED',key)
    except (ValueError,KeyError,TypeError,OSError) as exc:
        err('REMAKE_SOURCE_MAP_INVALID','remake',str(exc))


def verified_source_unit_caps(project, batch, root):
    """Only a currently checked, span-bound transfer unit may exceed the ordinary unit cap."""
    if not project.get('remake'):
        return {}
    try:
        policy = project.get('config', {}).get('camera_policy', {})
        if (policy.get('project_id') != project.get('project_id') or policy.get('status') != 'reviewed'
                or not policy.get('reviewer') or not policy.get('reason')
                or not finite(policy.get('max_seconds')) or policy['max_seconds'] <= 3):
            return {}
        valid_ref(policy.get('source'), root)
        path, data = load_map(project, root)
        parent_maps=[dict(ref, role=ref.get('role') or 'source_map') if isinstance(ref, dict) else ref
                     for ref in data.get('parent_maps', [])]
        stages = {json.loads(valid_ref(ref, path.parent).read_text(encoding='utf-8-sig')).get('stage')
                  for ref in parent_maps if ref.get('role') == 'source_map'}
        if not {'analysis', 'script'} <= stages:
            return {}
        problems = []
        def check_ref(ref, base, where):
            try:
                valid_ref(ref, base)
            except (ValueError, OSError, TypeError, KeyError):
                problems.append(where)
        validate(project, batch, root, check_ref, lambda *args: problems.append(args))
        if problems:
            return {}
        _, data = expected_bindings(project, batch, root)
        observation = valid_ref(project.get('sources', {}).get('observations'), root)
        fact_rows = json.loads(observation.read_text(encoding='utf-8-sig')).get('items', [])
        facts = {row['id']: row for row in fact_rows}
        if len(facts) != len(fact_rows):
            return {}
        positions = {target['target']: target for entry in data['entries']
                     if entry['execution_mode'] == 'source_transfer' for target in entry['shots']}
        groups = {}
        for segment in batch.get('segments', []):
            for i, shot in enumerate(segment.get('shots', []), 1):
                unit = shot.get('photography', {}).get('unit_id')
                key = segment['id'] + '/shot%02d' % i
                groups.setdefault(unit, []).append((key, shot))
        caps = {}
        for unit, shots in groups.items():
            if not unit or any(key not in positions or not transfer(shot) for key, shot in shots):
                continue
            identities, seconds = set(), 0.0
            for key, shot in shots:
                target = positions[key]
                pos = target['source_position']
                fact = facts[target['source_fact_id']]
                if (fact.get('target') != key or not fact.get('reviewer') or not fact.get('basis')
                        or not fact.get('evidence')):
                    break
                valid_ref(fact['evidence'], observation.parent)
                span = fact.get('source_span', {})
                if (not isinstance(span, dict) or not finite(span.get('start')) or not finite(span.get('end'))
                        or abs(span['start'] - pos['start']) > 1e-7 or abs(span['end'] - pos['end']) > 1e-7
                        or valid_ref(span.get('video'), observation.parent) != valid_ref(pos.get('video'), path.parent)):
                    break
                identities.add((str(ref_path(pos['video'], path.parent)), target['source_shot_id']))
                seconds += shot['duration']
            else:
                if len(identities) == 1 and seconds > 3:
                    caps[unit] = min(seconds, policy['max_seconds'])
        return caps
    except (ValueError, KeyError, TypeError, OSError, AttributeError, IndexError):
        return {}


def verified_source_timing(project, batch, root):
    """Full current transfer evidence, per target and whole camera unit; never a label exemption."""
    empty = {'targets': set(), 'unit_caps': {}}
    if not project.get('remake'): return empty
    try:
        path, data = load_map(project, root)
        parent_maps=[dict(ref, role=ref.get('role') or 'source_map') if isinstance(ref, dict) else ref
                     for ref in data.get('parent_maps', [])]
        stages = {json.loads(valid_ref(ref, path.parent).read_text(encoding='utf-8-sig')).get('stage')
                  for ref in parent_maps if ref.get('role') == 'source_map'}
        if not {'analysis', 'script'} <= stages: return empty
        problems = []
        def check_ref(ref, base, where):
            try: valid_ref(ref, base)
            except (ValueError, OSError, TypeError, KeyError): problems.append(where)
        validate(project, batch, root, check_ref, lambda *args: problems.append(args))
        if problems: return empty
        _, data = expected_bindings(project, batch, root)
        observation = valid_ref(project.get('sources', {}).get('observations'), root)
        ledger = json.loads(observation.read_text(encoding='utf-8-sig'))
        if ledger.get('protocol') != 'prompt-source-facts/1' or ledger.get('project_id') != project.get('project_id'): return empty
        rows = ledger.get('items', [])
        facts = {row['id']: row for row in rows}
        if len(facts) != len(rows): return empty
        positions = {target['target']: target for entry in data['entries'] if entry['execution_mode'] == 'source_transfer' for target in entry['shots']}
        targets, groups = set(), {}
        for segment in batch.get('segments', []):
            for i, shot in enumerate(segment.get('shots', []), 1):
                key = segment['id'] + '/shot%02d' % i
                unit = shot.get('photography', {}).get('unit_id')
                groups.setdefault(unit, []).append((key, shot))
                if key not in positions or not transfer(shot): continue
                target = positions[key]; pos = target['source_position']; fact = facts[target['source_fact_id']]
                if (fact.get('target') != key or fact.get('status') != 'reviewed' or fact.get('basis_type') != 'source_frame'
                        or not fact.get('reviewer') or not fact.get('basis') or not fact.get('evidence')): continue
                valid_ref(fact['evidence'], observation.parent)
                span = fact.get('source_span', {})
                if (not isinstance(span, dict) or not finite(span.get('start')) or not finite(span.get('end'))
                    or abs(span['start']-pos['start']) > 1e-7 or abs(span['end']-pos['end']) > 1e-7
                    or valid_ref(span.get('video'), observation.parent) != valid_ref(pos.get('video'), path.parent)
                    or source_duration_error(target, shot)): continue
                targets.add(key)
        caps = {}
        for unit, shots in groups.items():
            if not unit or any(key not in targets for key, _ in shots): continue
            identities = {(str(ref_path(positions[key]['source_position']['video'], path.parent)), positions[key]['source_shot_id']) for key, _ in shots}
            if len(identities) == 1: caps[unit] = sum(shot['duration'] for _, shot in shots)
        ordered = [(segment['id'] + '/shot%02d' % i, shot)
                   for segment in batch.get('segments', [])
                   for i, shot in enumerate(segment.get('shots', []), 1)]
        pairs = {}
        for (left_key, left), (right_key, right) in zip(ordered, ordered[1:]):
            if left_key not in targets or right_key not in targets:
                continue
            a, b = positions[left_key], positions[right_key]
            ap, bp = a['source_position'], b['source_position']
            if (right.get('photography', {}).get('relation') == 'continue'
                    and a['source_shot_id'] == b['source_shot_id']
                    and ref_path(ap['video'], path.parent) == ref_path(bp['video'], path.parent)
                    and abs(ap['end'] - bp['start']) <= 1e-7):
                pairs[id(right)] = (left, right, left_key, right_key,
                                    a['source_shot_id'], (ap['start'], ap['end'], bp['start'], bp['end']))
        # Process-local source proof: actual objects are never part of a public report or ledger.
        continuations = MappingProxyType({'project': project, 'batch': batch, 'root': Path(root).resolve(),
                                          'pairs': MappingProxyType(pairs)})
        return {'targets': targets, 'unit_caps': caps, '_continuations': continuations}
    except (ValueError, KeyError, TypeError, OSError, AttributeError, IndexError):
        return empty
