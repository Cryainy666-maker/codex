"""Source-grounded sound decision coverage; never makes creative or media judgments."""
import copy
import hashlib
import re
from pathlib import Path
import shot_design

PROTOCOL = 'plot-sound-decisions/1'
DECISIONS = {'add', 'natural_only', 'continue', 'stop', 'omit_emphasis'}


def _scope(project):
    config = project.get('config', {})
    if 'sound_decision_contract' not in config:
        return None
    cfg = config['sound_decision_contract']
    if not isinstance(cfg, dict) or set(cfg) != {'protocol', 'scope'} or cfg.get('protocol') != PROTOCOL:
        raise ValueError('SOUND_CONTRACT_INVALID')
    scope = cfg.get('scope')
    if not isinstance(scope, dict):
        raise ValueError('SOUND_SCOPE_INVALID')
    if scope == {'type': 'task'}:
        return copy.deepcopy(scope)
    ids = scope.get('segment_ids')
    if set(scope) != {'type', 'segment_ids'} or scope.get('type') != 'segments' or not isinstance(ids, list) or not ids or any(not isinstance(x, str) or not x.strip() for x in ids) or len(ids) != len(set(ids)):
        raise ValueError('SOUND_SCOPE_INVALID')
    return copy.deepcopy(scope)


def enabled(project):
    return _scope(project) is not None


def _selected(project, batch):
    scope = _scope(project)
    if scope is None:
        return None, []
    segments = batch.get('segments', [])
    if not isinstance(segments, list) or any(not isinstance(s, dict) or not isinstance(s.get('id'), str) for s in segments):
        raise ValueError('SOUND_SEGMENTS_INVALID')
    ids = [s['id'] for s in segments]
    if len(set(ids)) != len(ids):
        raise ValueError('SOUND_SEGMENTS_INVALID')
    episodes = {str(e).zfill(2) for e in project.get('target_episodes', [])}
    if episodes:
        segments = [s for s in segments if str(s.get('episode')).zfill(2) in episodes]
    scoped_ids = {s['id'] for s in segments}
    if scope['type'] == 'segments':
        if any(x not in scoped_ids for x in scope['segment_ids']):
            raise ValueError('SOUND_SCOPE_UNKNOWN_SEGMENT')
        segments = [s for s in segments if s['id'] in scope['segment_ids']]
    return scope, segments


def _vocals(shot):
    design = shot.get('shot_design')
    rows = design.get('vocal', []) if isinstance(design, dict) else []
    if not isinstance(rows, list) or any(not isinstance(r, dict) or
            not all(isinstance(r.get(k), str) for k in ('source', 'source_id', 'when', 'sound')) for r in rows):
        raise ValueError('SOUND_VOCAL_RECORD_INVALID')
    return rows


def _used(segment, ten):
    result = []
    for shot in segment.get('shots', []):
        result.extend(shot.get('action_ids', []))
        result.extend(shot.get('source_context_ids', []))
        result.extend(sp.get('unit_id') for sp in shot.get('speech', []) if isinstance(sp, dict))
        if ten:
            result.extend(row['source_id'] for row in _vocals(shot))
    return set(result)


def source_context(project, batch, unit_ids=None):
    scope, segments = _selected(project, batch)
    if scope is None:
        return None
    units = batch.get('story_units', [])
    if not isinstance(units, list) or any(not isinstance(u, dict) or not u.get('id') for u in units):
        raise ValueError('SOUND_SOURCE_UNITS_INVALID')
    ids = [u['id'] for u in units]
    if len(ids) != len(set(ids)):
        raise ValueError('SOUND_SOURCE_UNITS_INVALID')
    episodes = {str(e).zfill(2) for e in project.get('target_episodes', [])}
    task_ids = {u['id'] for u in units if not episodes or str(u.get('episode')).zfill(2) in episodes}
    wanted = task_ids if scope['type'] == 'task' else set().union(*(_used(s, shot_design.enabled(project)) for s in segments))
    if unit_ids is not None:
        if not isinstance(unit_ids, (list, tuple, set)) or any(not isinstance(x, str) for x in unit_ids):
            raise ValueError('SOUND_SOURCE_UNIT_IDS_INVALID')
        wanted &= set(unit_ids)
    if not wanted <= set(ids):
        raise ValueError('SOUND_SOURCE_UNIT_UNKNOWN')
    chosen = [copy.deepcopy(u) for u in units if u['id'] in wanted]
    scenes = []
    for unit in chosen:
        key = (unit.get('episode'), unit.get('scene_id'))
        scene = next((s for s in scenes if (s['episode'], s['scene_id']) == key), None)
        if scene is None:
            scene = {'episode': key[0], 'scene_id': key[1], 'unit_ids': []}
            scenes.append(scene)
        scene['unit_ids'].append(unit['id'])
    ref = copy.deepcopy(project.get('sources', {}).get('decision'))
    decision = {'reference': ref, 'status': 'reference_only'}
    if project.get('_path'):
        if not isinstance(ref, dict) or not isinstance(ref.get('path'), str):
            raise ValueError('SOUND_SOURCE_FILE_STALE:decision')
        path = (Path(project['_path']).resolve().parent / ref['path']).resolve()
        try:
            content = path.read_bytes()
            actual = hashlib.sha256(content).hexdigest()
            if actual.lower() != str(ref.get('sha256', '')).lower():
                raise ValueError('SOUND_SOURCE_FILE_STALE:decision')
            decision = {'reference': ref, 'status': 'verified', 'text': content.decode('utf-8-sig')}
        except (OSError, UnicodeError) as exc:
            raise ValueError('SOUND_DECISION_TEXT_UNAVAILABLE') from exc
    return {'scope': scope, 'scenes': scenes, 'units': chosen, 'decision': decision}


def _sound_policy(api):
    result = {}
    for name in ('sound-effects.md', 'sound-decisions.md'):
        rule = Path(api.PACKAGE) / 'references' / name
        result[name] = api.digest(rule) if rule.is_file() else None
    return result


def _shot_soundscapes(segment):
    value = segment.get('sound')
    shots = segment.get('shots', [])
    if not isinstance(value, str): raise ValueError('SOUNDSCAPE_TEXT_REQUIRED')
    pattern = r'(?:^|；)\s*镜\s*(\d+)\s*(?:[—–\-~至到]\s*(?:镜\s*)?(\d+)\s*)?[：:]'
    markers = list(re.finditer(pattern, value))
    looks = list(re.finditer(r'(?:^|；)\s*镜\s*\d', value))
    if not markers:
        if looks: raise ValueError('SOUND_RANGE_INVALID')
        result = [value] * len(shots)
    else:
        if markers[0].start() != 0 or len(looks) != len(markers): raise ValueError('SOUND_RANGE_INVALID')
        result = [None] * len(shots)
        for i, match in enumerate(markers):
            start, end = int(match.group(1)), int(match.group(2) or match.group(1))
            text = value[match.end():markers[i+1].start() if i+1 < len(markers) else len(value)].strip()
            if start < 1 or end < start or end > len(shots) or not text: raise ValueError('SOUND_RANGE_INVALID')
            for n in range(start-1, end):
                if result[n] is not None: raise ValueError('SOUND_RANGE_OVERLAP')
                result[n] = text
        if any(text is None for text in result): raise ValueError('SOUND_RANGE_INCOMPLETE')
    for shot, text in zip(shots, result):
        if isinstance(shot.get('environment'), dict) and shot['environment'].get('kind') == 'source_graphic':
            if text.strip() not in ('', '无', '无声', '自然声音按本镜画面与音效执行', '自然声音按本镜画面与音效执行。'):
                raise ValueError('SOUND_GRAPHIC_SOUNDSCAPE_CONFLICT')
    return [('无声' if isinstance(shot.get('environment'), dict) and shot['environment'].get('kind') == 'source_graphic' else text)
            for shot, text in zip(shots, result)]


def context(api, project_path):
    p, project, rp, resources, bp, batch = api.read_task(project_path)
    source_project = dict(project, _path=str(p))
    src = source_context(source_project, batch)
    if src is None:
        return None
    # Trust the adopted source, not a mutable copy of its index.
    names = api.load(api.resolve(project['sources']['names'], p.parent))
    original = api.normalize_script(api.load(api.resolve(project['sources']['script'], p.parent)), names,
                                    api.fixed_export.enabled(project), language=api.production_language(project))
    if original != batch.get('story_units'):
        raise ValueError('SOUND_ADOPTED_SOURCE_INDEX_CHANGED')
    scope, selected = _selected(project, batch)
    selected_ids = {s['id'] for s in selected}
    all_shots = []
    units_by_id = {u['id']: u for u in original}
    ten = shot_design.enabled(project)
    planned, problems = api.planning_items(resources)
    if problems: raise ValueError('SOUND_PLANNING_RESOURCES_INVALID:' + str(problems))
    for seg in batch.get('segments', []):
        api.segment_sound(project, batch, seg)
        soundscapes = _shot_soundscapes(seg)
        aliases = None
        for i, shot in enumerate(seg.get('shots', [])):
            all_shots.append({'target': 'shot:' + api.shot_key(seg, i), 'segment_id': seg['id'],
                              'episode': seg.get('episode'), 'soundscape': soundscapes[i], 'declared_soundscape': soundscapes[i],
                              'soundscape_scope': 'resolved_for_this_shot',
                              'sfx': shot.get('sfx'), 'picture': shot.get('picture'),
                              'action_ids': copy.deepcopy(shot.get('action_ids', [])),
                              'visible_ids': copy.deepcopy(shot.get('visible_ids', [])),
                              'resource_ids': copy.deepcopy(list(dict.fromkeys(shot.get('resource_ids', []) + shot.get('context_resource_ids', []) + seg.get('context_resource_ids', [])))),
                              'source_context_ids': copy.deepcopy(shot.get('source_context_ids', [])),
                              'speech': copy.deepcopy(shot.get('speech', [])),
                              'source_actions': [copy.deepcopy(units_by_id.get(uid)) for uid in shot.get('action_ids', [])],
                              'source_speech': [copy.deepcopy(units_by_id.get(sp.get('unit_id'))) for sp in shot.get('speech', [])],
                              'duration': shot.get('duration'),
                              'constraints': seg.get('constraints'), 'global_scene': seg.get('global_scene')})
            if ten:
                records = []
                for voice in _vocals(shot):
                    if aliases is None:
                        aliases = api.text_character_aliases(api.segment_rows(source_project, resources, batch, seg))
                    def label(identity):
                        return api.shot_identity_label(identity, shot, names, planned, aliases)
                    text = shot_design.vocal_text({'shot_design': {'vocal': [voice]}}, label)
                    public = api.visual_text(text, names, resources, seg, shot, field='vocal')
                    records.append({'design': copy.deepcopy(voice), 'text': public})
                all_shots[-1].update(vocal='；'.join(r['text'] for r in records) or '无', vocal_records=records)
    targets = []
    for i, row in enumerate(all_shots):
        if row['segment_id'] in selected_ids:
            item = copy.deepcopy(row)
            item['previous'] = copy.deepcopy(all_shots[i-1]) if i else None
            item['following'] = copy.deepcopy(all_shots[i+1]) if i+1 < len(all_shots) else None
            targets.append(item)
    incoming_targets = copy.deepcopy(all_shots)
    policy = _sound_policy(api)
    identity = api.batch_runtime.ledger_identity(api, p)
    source_files = {}
    for key in ('script', 'decision'):
        ref = project.get('sources', {}).get(key)
        path = api.resolve(ref, p.parent) if isinstance(ref, dict) and ref.get('path') else None
        source_files[key] = {'reference': ref, 'actual_sha256': api.digest(path) if path and path.is_file() else None}
        if not path or not path.is_file() or source_files[key]['actual_sha256'] != ref.get('sha256'):
            raise ValueError('SOUND_SOURCE_FILE_STALE:' + key)
    selected_units = {u['id'] for u in src['units']}
    entities = {u.get('speaker') for u in src['units'] if u.get('speaker')}
    for seg in selected:
        for shot in seg.get('shots', []):
            entities.update(shot.get('visible_ids', []))
    used_resources = {rid for seg in selected for rid in api.segment_resource_ids(seg)}
    items = []
    pending_rows = {r['id']: r for r in resources.get('pending_images', []) if isinstance(r, dict) and isinstance(r.get('id'), str)}
    for item in planned.values():
        if item.get('id') in used_resources and item.get('kind') != 'audio':
            entry = {k: copy.deepcopy(item.get(k)) for k in ('id', 'kind', 'entity_id', 'name', 'code', 'state_id', 'version', 'selection', 'file', 'anchors', 'description', 'usage', 'usage_note')}
            if item['id'] in pending_rows:
                entry['pending_registration'] = copy.deepcopy(pending_rows[item['id']])
            items.append(entry)
    src['names'] = {key: copy.deepcopy(names[key]) for key in sorted(entities) if key in names}
    src['resources'] = items
    source = {'source': src, 'language': project.get('config', {}).get('language')}
    current = {'project_id': identity['project_id'], 'task_identity': identity['task_identity'], 'scope': scope,
               'source': src, 'targets': targets, 'incoming_targets': incoming_targets, 'sound_policy': policy,
               'style': {k: copy.deepcopy(project.get('config', {}).get(k)) for k in ('language', 'setting', 'fixed_opening', 'sound_style', 'sound_constraints')},
               'construction_contract': batch.get('construction_contract')}
    current['source_sha256'] = api.object_hash(source)
    current['input_sha256'] = api.object_hash({k: v for k, v in current.items() if k != 'incoming_targets'})
    return current


def decision_subject(data):
    # A digest function that is independent of external APIs and review state.
    import hashlib
    import json
    obj = {k: data.get(k) for k in ('protocol', 'project_id', 'task_identity', 'scope', 'input_sha256', 'source_sha256', 'author')}
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')).hexdigest()


def _subjects(api, ctx, data):
    author = data.get('author', {}) if isinstance(data, dict) else {}
    if not isinstance(author, dict): author = {}
    coverage = author.get('coverage', [])
    nodes = author.get('nodes', [])
    coverage = coverage if isinstance(coverage, list) else []
    nodes = nodes if isinstance(nodes, list) else []
    units = {u['id']: u for u in ctx['source']['units']}
    targets = {t['target']: t for t in ctx['targets']}
    incoming_targets = {t['target']: t for t in ctx['incoming_targets']}
    def local(unit_ids, target_ids, payload, related):
        unit_ids = {u for u in unit_ids if isinstance(u, str)}
        target_ids = {t for t in target_ids if isinstance(t, str)}
        selected = [t for t in targets.values() if t['target'] in target_ids or unit_ids.intersection(
            t['action_ids'] + t['source_context_ids'] + [sp.get('unit_id') for sp in t['speech'] if isinstance(sp, dict)])]
        selected = [{k: v for k, v in t.items() if k not in ('previous', 'following')} for t in selected]
        rid = {r for t in selected for r in t['resource_ids']}
        entities = {e for t in selected for e in t['visible_ids']}
        entities.update(units[u].get('speaker') for u in unit_ids if u in units)
        anchors = []
        for n in related + ([payload] if isinstance(payload, dict) else []):
            event = n.get('event') if isinstance(n, dict) else None
            incoming = event.get('incoming') if isinstance(event, dict) else None
            key = incoming.get('target') if isinstance(incoming, dict) else incoming
            if isinstance(key, str) and key in incoming_targets: anchors.append(incoming_targets[key])
        return api.object_hash({'payload': payload, 'related': related, 'incoming_anchors': anchors,
            'units': [units[u] for u in sorted(unit_ids) if u in units], 'targets': selected,
            'names': {e: ctx['source']['names'][e] for e in sorted(x for x in entities if isinstance(x, str)) if e in ctx['source']['names']},
            'resources': [r for r in ctx['source']['resources'] if r['id'] in rid],
            'decision': ctx['source']['decision'], 'style': ctx['style'], 'sound_policy': ctx['sound_policy'], 'construction_contract': ctx['construction_contract']})
    scenes = []
    for row in coverage:
        if not isinstance(row, dict): continue
        ids = row.get('unit_ids', []) if isinstance(row.get('unit_ids'), list) else []
        related = [n for n in nodes if isinstance(n, dict) and isinstance(n.get('source_unit_ids'), list)
                   and any(isinstance(u, str) and u in ids for u in n['source_unit_ids'])]
        tids = [p.get('target') for n in related for p in n.get('placements', []) if isinstance(p, dict)]
        scenes.append({'episode': row.get('episode'), 'scene_id': row.get('scene_id'),
                       'subject_sha256': local(ids, tids, row, related)})
    node_rows = []
    for node in nodes:
        if not isinstance(node, dict) or not isinstance(node.get('id'), str): continue
        event = node.get('event')
        eid = event.get('id') if isinstance(event, dict) else None
        related = [n for n in nodes if isinstance(n, dict) and eid and isinstance(n.get('event'), dict) and n['event'].get('id') == eid]
        ids = node.get('source_unit_ids', []) if isinstance(node.get('source_unit_ids'), list) else []
        places = node.get('placements', []) if isinstance(node.get('placements'), list) else []
        tids = [x.get('target') for x in places if isinstance(x, dict)]
        for n in related:
            if isinstance(n.get('source_unit_ids'), list): ids = ids + n['source_unit_ids']
            if isinstance(n.get('placements'), list): tids += [x.get('target') for x in n['placements'] if isinstance(x, dict)]
        node_rows.append({'node_id': node['id'], 'subject_sha256': local(ids, tids, node, related)})
    return {'scene_findings': scenes, 'node_findings': node_rows}


def subjects(api, project_path, data):
    ctx = context(api, project_path)
    return _subjects(api, ctx, data) if ctx is not None else None


def template(api, project_path, previous=None):
    ctx = context(api, project_path)
    if ctx is None: return None
    out = {k: ctx[k] for k in ('project_id', 'task_identity', 'scope', 'input_sha256', 'source_sha256')}
    out.update(protocol=PROTOCOL, status='pending', pending=[],
               author={'reviewer': '', 'coverage': [{'scene_id': s['scene_id'], 'episode': s['episode'],
                        'unit_ids': s['unit_ids'], 'decision': '', 'reason': ''} for s in ctx['source']['scenes']], 'nodes': []},
               decision_sha256='', review={'status': 'pending', 'reviewer': '', 'source_sha256': '',
                   'decision_sha256': '', 'observation': '', 'author_initial': None, 'source_initial': None,
                   'discussion': None, 'issues': [], 'scene_findings': [], 'node_findings': []},
               refresh={'retained': [], 'recheck': []})
    compatible = isinstance(previous, dict) and all(previous.get(k) == out[k] for k in ('protocol', 'project_id', 'task_identity', 'scope'))
    signed = compatible and previous.get('decision_sha256') == decision_subject(previous)
    if signed and all(previous.get(k) == out[k] for k in ('input_sha256', 'source_sha256')):
        current_subjects = _subjects(api, ctx, previous)
        old_review = previous.get('review') if isinstance(previous.get('review'), dict) else {}
        unchanged = True
        for group, keys in (('scene_findings', ('episode', 'scene_id')), ('node_findings', ('node_id',))):
            findings = old_review.get(group)
            expected = current_subjects[group]
            if (not isinstance(findings, list) or len(findings) != len(expected)
                    or any(not isinstance(f, dict) or any(f.get(k) != x.get(k) for k in keys + ('subject_sha256',))
                           for f, x in zip(findings, expected))):
                unchanged = False
        if unchanged: return copy.deepcopy(previous)
    if signed and isinstance(previous.get('author'), dict):
        old = previous['author']
        prior = {(r.get('episode'), r.get('scene_id')): r for r in old.get('coverage', []) if isinstance(r, dict)}
        out['author']['coverage'] = [copy.deepcopy(prior.get((r['episode'], r['scene_id']), r)) if prior.get((r['episode'], r['scene_id']), {}).get('unit_ids') == r['unit_ids'] else r for r in out['author']['coverage']]
        out['author']['nodes'] = copy.deepcopy(old.get('nodes', [])) if isinstance(old.get('nodes'), list) else []
        out['author']['reviewer'] = old.get('reviewer', '')
        out['pending'] = ['Current inputs changed: reassess retained decisions and review.']
        current = _subjects(api, ctx, out)
        old_review = previous.get('review') if isinstance(previous.get('review'), dict) else {}
        for group, keys in (('scene_findings', ('episode', 'scene_id')), ('node_findings', ('node_id',))):
            old_rows = old_review.get(group, [])
            old_rows = old_rows if isinstance(old_rows, list) else []
            for subject in current[group]:
                match = next((r for r in old_rows if isinstance(r, dict) and all(r.get(k) == subject[k] for k in keys)), None)
                label = group + ':' + '/'.join(str(subject[k]) for k in keys)
                if match and match.get('subject_sha256') == subject['subject_sha256']:
                    out['review'][group].append(copy.deepcopy(match)); out['refresh']['retained'].append(label)
                else:
                    out['review'][group].append(dict(subject, status='pending')); out['refresh']['recheck'].append(label)
    return out


def validate(api, project_path, data, err, file_check):
    result = {'program': 'pass', 'model': 'pending', 'media': 'not_verified'}
    error_count = 0
    def bad(code, where=''):
        nonlocal error_count
        error_count += 1
        result['program'] = 'fail'
        err(code, where)
    try:
        ctx = context(api, project_path)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        bad('SOUND_CONTEXT_INVALID', str(exc))
        return result
    if ctx is None:
        return {'program': 'not_enabled', 'model': 'not_enabled', 'media': 'not_verified'}
    if not isinstance(data, dict):
        bad('SOUND_DECISIONS_REQUIRED')
        return result
    for key in ('project_id', 'task_identity', 'scope', 'input_sha256', 'source_sha256'):
        if data.get(key) != ctx[key]: bad('SOUND_CONTEXT_STALE', key)
    if data.get('protocol') != PROTOCOL: bad('SOUND_PROTOCOL_INVALID')
    if data.get('status') != 'pass' or data.get('pending') != []: bad('SOUND_DECISIONS_PENDING')
    author = data.get('author')
    if not isinstance(author, dict):
        bad('SOUND_AUTHOR_REQUIRED')
        return result
    if not isinstance(author.get('reviewer'), str) or not author['reviewer'].strip(): bad('SOUND_AUTHOR_REQUIRED')
    rows = author.get('coverage')
    wanted = ctx['source']['scenes']
    if not isinstance(rows, list) or len(rows) != len(wanted):
        bad('SOUND_SCENE_COVERAGE_MISMATCH'); rows = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict) or i >= len(wanted): bad('SOUND_SCENE_COVERAGE_MISMATCH'); continue
        if any(row.get(k) != wanted[i][k] for k in ('episode', 'scene_id', 'unit_ids')): bad('SOUND_SCENE_COVERAGE_MISMATCH', str(i))
        if not isinstance(row.get('decision'), str) or row.get('decision') not in DECISIONS or api.generic_review_reason(row.get('reason')): bad('SOUND_SCENE_DECISION_INVALID', str(i))
    targets = {t['target']: t for t in ctx['targets']}
    known_units = {u['id'] for u in ctx['source']['units']}
    nodes = author.get('nodes')
    if not isinstance(nodes, list): bad('SOUND_NODES_INVALID'); nodes = []
    seen, event_states, valid_nodes = {}, {}, set()
    order = {key: i for i, key in enumerate(targets)}
    history_order = {t['target']: i for i, t in enumerate(ctx['incoming_targets'])}
    p, project, rp, resources, bp, batch = api.read_task(project_path)
    project['_path'] = str(p)
    placement_fields = ('sfx', 'soundscape', 'picture', 'vocal') if shot_design.enabled(project) else ('sfx', 'soundscape', 'picture')
    names = api.load(api.resolve(project['sources']['names'], p.parent))
    render_cache = {}
    for node in nodes:
        if not isinstance(node, dict): bad('SOUND_NODE_INVALID'); continue
        nid = node.get('id')
        if not isinstance(nid, str) or not nid.strip() or nid in seen: bad('SOUND_NODE_ID_INVALID', str(nid)); continue
        seen[nid] = node
        errors_before = error_count
        units = node.get('source_unit_ids')
        if not isinstance(units, list) or not units or any(not isinstance(u, str) or u not in known_units for u in units): bad('SOUND_NODE_SOURCE_INVALID', nid)
        if not isinstance(node.get('kind'), str) or not node['kind'].strip() or not isinstance(node.get('purpose_tags'), list) or any(not isinstance(x, str) or not x.strip() for x in node['purpose_tags']): bad('SOUND_NODE_KIND_INVALID', nid)
        decision = node.get('decision')
        if not isinstance(decision, str) or decision not in DECISIONS or api.generic_review_reason(node.get('reason')): bad('SOUND_NODE_DECISION_INVALID', nid)
        places = node.get('placements')
        if not isinstance(places, list): bad('SOUND_PLACEMENTS_INVALID', nid); places = []
        if decision == 'add' and not places: bad('SOUND_ADD_NOT_PLACED', nid)
        event = node.get('event')
        if decision in ('continue', 'stop') and (not isinstance(event, dict) or event.get('phase') != ('continue' if decision == 'continue' else 'end') or not places):
            bad('SOUND_DECISION_EVENT_REQUIRED', nid)
        if decision == 'add' and event is not None and (not isinstance(event, dict) or event.get('phase') not in ('start', 'retrigger')):
            bad('SOUND_DECISION_EVENT_PHASE_INVALID', nid)
        positions = []
        source_ids = {u for u in units if isinstance(u, str)} if isinstance(units, list) else set()
        for place in places:
            if not isinstance(place, dict): bad('SOUND_PLACEMENT_INVALID', nid); continue
            target, field, text = place.get('target'), place.get('field'), place.get('expected_text')
            row = targets.get(target) if isinstance(target, str) else None
            if row is None or field not in placement_fields or not isinstance(text, str) or not text.strip() or (text.strip() in ('无', '无声') and decision != 'stop'):
                bad('SOUND_PLACEMENT_INVALID', nid); continue
            positions.append(order[target])
            if not isinstance(row.get(field), str) or text not in row[field]: bad('SOUND_PLACEMENT_STALE', nid); continue
            used = set(row.get('action_ids', []) + row.get('source_context_ids', []) + [sp.get('unit_id') for sp in row.get('speech', []) if isinstance(sp, dict)])
            if field == 'vocal' and row['vocal_records'] and not any(
                    text in r['text'] and r['design']['source_id'] in source_ids for r in row['vocal_records']):
                bad('SOUND_PLACEMENT_SOURCE_UNRELATED', nid)
            if not used.intersection(source_ids):
                event_ref = event.get('from') if isinstance(event, dict) else None
                predecessor = seen.get(event_ref) if isinstance(event_ref, str) else None
                prior_places = predecessor.get('placements', []) if isinstance(predecessor, dict) else []
                linked = (isinstance(event, dict) and event.get('phase') in ('continue', 'end')
                          and isinstance(predecessor, dict) and isinstance(predecessor.get('source_unit_ids'), list)
                          and bool(source_ids.intersection(u for u in predecessor['source_unit_ids'] if isinstance(u, str)))
                          and any(isinstance(q, dict) and isinstance(q.get('target'), str) and q['target'] in history_order and history_order[q['target']] < history_order[target] for q in prior_places))
                incoming = event.get('incoming') if isinstance(event, dict) else None
                anchor = incoming.get('target') if isinstance(incoming, dict) else incoming
                linked = linked or (isinstance(event, dict) and event.get('phase') in ('continue', 'end')
                                     and isinstance(anchor, str) and anchor in history_order and history_order[anchor] < history_order[target])
                if not linked: bad('SOUND_PLACEMENT_SOURCE_UNRELATED', nid)
            sid = row['segment_id']
            if sid not in render_cache:
                try:
                    segment = next(s for s in batch['segments'] if s['id'] == sid)
                    render_cache[sid] = api.render_segment(project, resources, batch, segment)
                except (ValueError, KeyError, TypeError, OSError, StopIteration): render_cache[sid] = ''
            rendered = render_cache[sid]
            shot_number = target.rsplit('/shot', 1)[-1]
            header, marker = '声音：', '分镜' + shot_number + ' '
            if field == 'soundscape':
                line = next((x for x in rendered.splitlines() if x.startswith(header)), '')
            else:
                lines = rendered.splitlines()
                start = next((i for i, x in enumerate(lines) if x.startswith(marker)), len(lines))
                end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith('分镜')), len(lines))
                prefix = {'sfx': '音效：', 'picture': '画面：', 'vocal': '人声与动物声：'}[field]
                line = next((x for x in lines[start:end] if x.startswith(prefix)), '')
            expected = text
            if field in ('sfx', 'picture'):
                segment = next(s for s in batch['segments'] if s['id'] == sid)
                shot = segment['shots'][int(shot_number)-1]
                try: expected = api.visual_text(text, names, resources, segment, shot, field=field)
                except (ValueError, KeyError, TypeError): expected = None
            if not expected or expected not in line: bad('SOUND_PLACEMENT_NOT_RENDERED', nid)
        if event is not None:
            if not isinstance(event, dict) or not isinstance(event.get('id'), str) or not event['id'].strip() or event.get('phase') not in ('start', 'continue', 'end', 'retrigger'):
                bad('SOUND_EVENT_INVALID', nid); continue
            eid, phase = event['id'], event['phase']
            prior = event_states.get(eid)
            ref = event.get('from')
            if ref and (not isinstance(ref, str) or ref not in seen or ref == nid or not isinstance(seen[ref].get('event'), dict) or seen[ref]['event'].get('id') != eid): bad('SOUND_EVENT_REFERENCE_INVALID', nid)
            incoming = event.get('incoming')
            incoming_valid = False
            if incoming is not None:
                anchors = {a['target']: a for a in ctx['incoming_targets']}
                if isinstance(incoming, str):
                    anchor = anchors.get(incoming)
                    actual = anchor.get('soundscape') if anchor else None
                    incoming_valid = (isinstance(actual, str) and actual.strip() not in ('', '无', '无声') and isinstance(anchor.get('declared_soundscape'), str) and anchor['declared_soundscape'].strip() not in ('', '无', '无声'))
                elif isinstance(incoming, dict):
                    anchor = anchors.get(incoming.get('target')) if isinstance(incoming.get('target'), str) else None
                    field, value = incoming.get('field'), incoming.get('expected_text')
                    actual = anchor.get(field) if anchor and field in ('sfx', 'soundscape', 'vocal') else None
                    incoming_valid = (isinstance(value, str) and value.strip() not in ('', '无', '无声')
                                      and isinstance(actual, str) and value in actual
                                      and not api.generic_review_reason(incoming.get('basis'))
                                      and (field != 'soundscape' or isinstance(anchor.get('declared_soundscape'), str) and anchor['declared_soundscape'].strip() not in ('', '无', '无声')))
                    if incoming_valid and field == 'vocal':
                        incoming_valid = any(value in r['text'] and r['design']['source_id'] in source_ids
                                             for r in anchor['vocal_records'])
                else: anchor = None
                if incoming_valid:
                    incoming_valid = bool(positions) and all(history_order[anchor['target']] < history_order[q['target']]
                        for q in places if isinstance(q, dict) and isinstance(q.get('target'), str) and q['target'] in targets)
                if not incoming_valid: bad('SOUND_EVENT_INCOMING_INVALID', nid)
            outgoing = event.get('outgoing')
            if outgoing is not None and (not isinstance(outgoing, str) or not outgoing.strip()): bad('SOUND_EVENT_OUTGOING_INVALID', nid)
            if phase in ('continue', 'end') and ((prior is None and not incoming_valid) or (prior and prior['phase'] == 'end')): bad('SOUND_EVENT_NOT_ACTIVE', nid)
            if phase == 'retrigger' and prior is None and not incoming_valid: bad('SOUND_EVENT_NOT_ACTIVE', nid)
            if prior and phase in ('continue', 'end', 'retrigger') and ref != prior['node']: bad('SOUND_EVENT_REFERENCE_INVALID', nid)
            if prior and positions and prior['position'] is not None and min(positions) <= prior['position']: bad('SOUND_EVENT_ORDER_INVALID', nid)
            if prior and phase == 'start' and prior['phase'] != 'end': bad('SOUND_EVENT_ALREADY_ACTIVE', nid)
            if prior and ref and ref != prior['node']: bad('SOUND_EVENT_REFERENCE_INVALID', nid)
            event_states[eid] = {'phase': phase, 'node': nid, 'position': max(positions) if positions else (prior or {}).get('position')}
        if error_count == errors_before and positions: valid_nodes.add(nid)
    for row in rows:
        if isinstance(row, dict) and row.get('decision') in ('add', 'continue', 'stop'):
            if not any(isinstance(node, dict) and node.get('id') in valid_nodes and node.get('decision') == row.get('decision') and isinstance(node.get('source_unit_ids'), list) and any(isinstance(uid, str) and uid in row.get('unit_ids', []) for uid in node['source_unit_ids']) for node in nodes):
                bad('SOUND_SCENE_NODE_REQUIRED', str(row.get('scene_id')))
    if data.get('decision_sha256') != decision_subject(data): bad('SOUND_DECISION_HASH_STALE')
    review = data.get('review')
    if not isinstance(review, dict): bad('SOUND_REVIEW_REQUIRED'); return result
    if review.get('status') != 'pass' or review.get('source_sha256') != ctx['source_sha256'] or review.get('decision_sha256') != data.get('decision_sha256'): bad('SOUND_REVIEW_STALE_OR_PENDING')
    if not isinstance(review.get('reviewer'), str) or not review['reviewer'].strip() or review['reviewer'].strip() == str(author.get('reviewer', '')).strip() or api.generic_review_reason(review.get('observation')): bad('SOUND_REVIEW_INDEPENDENCE_OR_OBSERVATION_INVALID')
    issues = review.get('issues')
    if not isinstance(issues, list) or any(not isinstance(x, dict) or not x.get('id') or x.get('status') != 'resolved' or api.generic_review_reason(x.get('resolution')) for x in issues): bad('SOUND_REVIEW_ISSUES_UNRESOLVED')
    subjects_now = _subjects(api, ctx, data)
    for group, keys in (('scene_findings', ('episode', 'scene_id')), ('node_findings', ('node_id',))):
        findings = review.get(group, [])
        if not isinstance(findings, list) or len(findings) != len(subjects_now[group]):
            bad('SOUND_FINDINGS_COVERAGE_INVALID', group); continue
        for finding, expected in zip(findings, subjects_now[group]):
            if (not isinstance(finding, dict) or any(expected.get(k) != finding.get(k) for k in keys)
                    or finding.get('subject_sha256') != expected['subject_sha256'] or finding.get('status') != 'pass'
                    or api.generic_review_reason(finding.get('observation'))):
                bad('SOUND_FINDINGS_UNRESOLVED', group)
    refs = []
    for key in ('author_initial', 'source_initial', 'discussion'):
        ref = review.get(key)
        try:
            path = file_check(ref, p.parent, 'sound_decisions.review.' + key)
        except (ValueError, TypeError, OSError):
            path = None
        if path is None or not isinstance(ref, dict) or not path.is_file() or api.digest(path).lower() != str(ref.get('sha256', '')).lower(): bad('SOUND_REVIEW_EVIDENCE_INVALID', key)
        refs.append(str(path.resolve()) if path is not None else None)
    if len(refs) >= 2 and refs[0] == refs[1]: bad('SOUND_REVIEW_RECORDS_NOT_DISTINCT')
    same_task = all(data.get(k) == ctx[k] for k in ('project_id', 'task_identity', 'scope')) and data.get('protocol') == PROTOCOL
    current_root = (same_task and all(data.get(k) == ctx[k] for k in ('input_sha256', 'source_sha256'))
                    and data.get('decision_sha256') == decision_subject(data)
                    and review.get('source_sha256') == ctx['source_sha256']
                    and review.get('decision_sha256') == data.get('decision_sha256'))
    local_fail = False
    if same_task:
        for group, keys in (('scene_findings', ('episode', 'scene_id')), ('node_findings', ('node_id',))):
            findings = review.get(group, [])
            if not isinstance(findings, list): continue
            if any(isinstance(f, dict) and f.get('status') == 'fail' and any(
                    all(f.get(k) == row.get(k) for k in keys + ('subject_sha256',))
                    for row in subjects_now[group]) for f in findings):
                local_fail = True
    if current_root and review.get('status') == 'fail' or local_fail:
        result['model'] = 'fail'
    else:
        result['model'] = 'pass' if result['program'] == 'pass' else 'pending'
    return result


def validate_bound(api, project_path, batch, err, file_check):
    try:
        p, project, *_ = api.read_task(project_path)
        if not enabled(project): return {'program': 'not_enabled', 'model': 'not_enabled', 'media': 'not_verified'}
        ref = batch.get('reviews', {}).get('continuity', {}).get('evidence')
        path = file_check(ref, p.parent, 'sound_decisions.ledger')
        if path is None or not isinstance(ref, dict) or not path.is_file() or api.digest(path).lower() != str(ref.get('sha256', '')).lower(): raise ValueError('SOUND_LEDGER_REFERENCE_INVALID')
        ledger = api.load(path)
        data = ledger.get('quality', {}).get('sound_decisions')
    except (ValueError, KeyError, TypeError, OSError, AttributeError) as exc:
        err('SOUND_LEDGER_INVALID', str(exc))
        return {'program': 'fail', 'model': 'pending', 'media': 'not_verified'}
    return validate(api, project_path, data, err, file_check)




