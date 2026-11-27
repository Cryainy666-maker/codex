"""One-segment structural repair; source conservation is not content approval."""
import copy
import hashlib
import json
import math
from pathlib import Path

import batch_runtime
import column_patch

PROTOCOL = 'prompt-segment-patch/1'
AUTH_PROTOCOL = 'prompt-segment-replacement/1'


def hashed(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(',', ':')).encode()).hexdigest()


def source_identity(project):
    return {key: project.get('sources', {}).get(key)
            for key in ('script', 'names', 'decision', 'protection_baseline')}


def referenced_files(control, root):
    """Bind actual bytes of every authorization layer, including nested sources."""
    result, seen = [], set()
    def collect(value):
        if isinstance(value, dict):
            if isinstance(value.get('path'), str) and isinstance(value.get('sha256'), str):
                path = Path(value['path'])
                path = (path if path.is_absolute() else Path(root) / path).resolve()
                ident = (str(path), value['sha256'])
                if ident in seen:
                    return
                seen.add(ident)
                text_file = path.suffix.lower() in ('.json', '.txt', '.md')
                actual = hashlib.sha256(path.read_bytes()).hexdigest() if text_file and path.is_file() else None
                result.append((str(path), actual, value['sha256']))
            for child in value.values():
                collect(child)
        elif isinstance(value, list):
            for child in value:
                collect(child)
    def layer(value):
        if not isinstance(value, dict):
            return
        # Include inherited camera/structure evidence without reading media.
        collect(value)
        auth = value.get('segment_replacement')
        if not isinstance(auth, dict):
            return
        for role in ('before', 'patch'):
            ref = auth.get(role)
            if not isinstance(ref, dict) or not isinstance(ref.get('path'), str):
                continue
            path = Path(ref['path'])
            path = (path if path.is_absolute() else Path(root) / path).resolve()
            marker = ('expanded', str(path))
            if marker in seen or path.suffix.lower() != '.json' or not path.is_file():
                continue
            seen.add(marker)
            try:
                data = json.loads(path.read_text(encoding='utf-8-sig'))
            except (ValueError, OSError):
                continue
            if isinstance(data, dict):
                if role == 'before':
                    layer(data.get('change_control'))
                else:
                    collect(data.get('source'))
    if isinstance(control, dict) and 'segment_replacement' in control:
        layer(control)
    return result


def _spoken(segment, units):
    tokens, windows = [], {}
    for shot in segment['shots']:
        for speech in shot.get('speech', []):
            a, b = speech.get('start'), speech.get('end')
            wa, wb = speech.get('window_start'), speech.get('window_end')
            full = units.get(speech.get('unit_id'), {}).get('text')
            if (not isinstance(full, str) or type(a) is not int or type(b) is not int or not 0 <= a < b <= len(full)
                    or not all(type(n) in (int, float) and math.isfinite(n) for n in (wa, wb))
                    or not 0 <= wa < wb <= shot['duration'] + 1e-7):
                raise ValueError('SEGMENT_PATCH_SPEECH_INVALID')
            binding = {key: value for key, value in speech.items()
                       if key not in ('start', 'end', 'window_start', 'window_end', 'performance')}
            identity = hashed(binding)
            tokens.extend((identity, index) for index in range(a, b))
            windows[identity] = windows.get(identity, 0) + wb - wa
    return tokens, windows


def _actions(segment):
    result = []
    for shot in segment['shots']:
        ids = shot.get('action_ids', [])
        if not isinstance(ids, list) or any(not isinstance(uid, str) or not uid for uid in ids):
            raise ValueError('SEGMENT_PATCH_ACTIONS_INVALID')
        for uid in ids:
            if uid not in result:
                result.append(uid)
    return result


def _without_design_review(segment):
    value = copy.deepcopy(segment)
    for shot in value['shots']:
        if isinstance(shot.get('photography'), dict):
            shot['photography'].pop('design_review', None)
    return value


def derive(batch, patch):
    """Deterministic candidate, including only the next predecessor-number update."""
    if patch.get('protocol') != PROTOCOL or patch.get('project_id') != batch.get('project_id'):
        raise ValueError('SEGMENT_PATCH_WRONG_PROJECT_OR_PROTOCOL')
    segments = batch.get('segments', [])
    selected = [i for i, seg in enumerate(segments) if seg.get('id') == patch.get('segment_id')]
    if len(selected) != 1:
        raise ValueError('SEGMENT_PATCH_TARGET_INVALID')
    index = selected[0]
    old, new = segments[index], copy.deepcopy(patch.get('replacement'))
    if patch.get('before_segment_sha256') != hashed(old):
        raise ValueError('SEGMENT_PATCH_SUBJECT_STALE')
    if (not isinstance(new, dict) or new.get('id') != old['id']
            or new.get('episode') != old.get('episode') or new.get('label') != old.get('label')
            or not isinstance(new.get('shots'), list) or not new['shots']):
        raise ValueError('SEGMENT_PATCH_SCOPE_INVALID')
    if any(not isinstance(sh, dict) or type(sh.get('duration')) not in (int, float)
           or not math.isfinite(sh['duration']) or sh['duration'] <= 0 for sh in new['shots']):
        raise ValueError('SEGMENT_PATCH_SHOTS_INVALID')
    if any(not isinstance(sh.get('state_facts', {}).get(phase), dict)
           for seg in (old, new) for sh, phase in ((seg['shots'][0], 'start'), (seg['shots'][-1], 'end'))):
        raise ValueError('SEGMENT_PATCH_BOUNDARY_STATE_REQUIRED')
    if (new['shots'][0].get('state_facts', {}).get('start') != old['shots'][0].get('state_facts', {}).get('start')
            or new['shots'][-1].get('state_facts', {}).get('end') != old['shots'][-1].get('state_facts', {}).get('end')
            or new['shots'][-1].get('continuity', {}).get('end_state') != old['shots'][-1].get('continuity', {}).get('end_state')):
        raise ValueError('SEGMENT_PATCH_BOUNDARY_STATE_CHANGED')
    units = {unit['id']: unit for unit in batch.get('story_units', [])}
    before_tokens, before_windows = _spoken(old, units)
    after_tokens, after_windows = _spoken(new, units)
    if before_tokens != after_tokens:
        raise ValueError('SEGMENT_PATCH_SOURCE_SPEECH_CHANGED')
    if any(after_windows.get(key, 0) + 1e-7 < seconds for key, seconds in before_windows.items()):
        raise ValueError('SEGMENT_PATCH_SOURCE_WINDOW_REDUCED')
    if _actions(old) != _actions(new):
        raise ValueError('SEGMENT_PATCH_SOURCE_ACTIONS_CHANGED')
    # Only a real author may change header values; never decode range prose.
    from segment_reflow import _header_values
    _header_values(old)
    _header_values(new)
    previous = old['shots'][0].get('continuity', {}).get('from')
    for i, shot in enumerate(new['shots'], 1):
        continuity = shot.get('continuity')
        if not isinstance(continuity, dict) or continuity.get('from') != previous:
            raise ValueError('SEGMENT_PATCH_PREDECESSOR_INVALID')
        previous = new['id'] + '/shot%02d' % i
        if isinstance(shot.get('photography'), dict):
            shot['photography']['design_review'] = {'status': 'pending'}
    # Review metadata is excluded from the native per-shot header signature.
    candidate = copy.deepcopy(batch)
    candidate['segments'][index] = new
    repairs = []
    if index + 1 < len(segments):
        following = candidate['segments'][index + 1]['shots'][0]
        old_key = old['id'] + '/shot%02d' % len(old['shots'])
        new_key = new['id'] + '/shot%02d' % len(new['shots'])
        if old_key != new_key and following.get('continuity', {}).get('from') == old_key:
            _header_values(segments[index + 1])
            following['continuity']['from'] = new_key
            # This is the sole mechanical exception outside the requested segment.
            if 'header_context' in candidate['segments'][index + 1]:
                from first_draft import _header_shots_subject
                candidate['segments'][index + 1]['header_context']['shots_sha256'] = _header_shots_subject(candidate['segments'][index + 1]['shots'])
            repairs.append({'target': segments[index + 1]['id'] + '/shot01', 'field': 'continuity.from', 'before': old_key, 'after': new_key})
    # Native subject checks invalidate affected records; preserve old failures/history.
    return candidate, repairs


def template(api, path, segment_id):
    p, project, rp, resources, bp, batch = api.read_task(path)
    selected = [seg for seg in batch['segments'] if seg['id'] == segment_id]
    if len(selected) != 1:
        raise ValueError('SEGMENT_PATCH_TARGET_INVALID')
    index = batch['segments'].index(selected[0])
    return {'protocol': PROTOCOL, 'project_id': project['project_id'],
        'before': column_patch.generation(api, p), 'segment_id': segment_id,
        'before_segment_sha256': hashed(selected[0]), 'replacement': copy.deepcopy(selected[0]),
        'reason': '', 'source': None,
        'context': {'previous': copy.deepcopy(batch['segments'][index - 1]) if index else None,
                    'following': copy.deepcopy(batch['segments'][index + 1]) if index + 1 < len(batch['segments']) else None},
        'note': 'Author only this replacement from actual adopted source. No recovered plan or review approval.'}


def _check_replacement_views(project, candidate, segment_id):
    if column_patch.distinct_shots(project):
        changed = next(seg for seg in candidate['segments'] if seg['id'] == segment_id)
        column_patch.check_changed_views(project, candidate,
            {segment_id + '/shot%02d' % i for i in range(1, len(changed['shots']) + 1)})


def prepare(api, path, segment_id, patch_path, values_path):
    """Prepare a single unreviewed replacement from explicit per-shot header values."""
    p, project, rp, resources, bp, batch = api.read_task(path)
    api.require_prompt_intake(project, p.parent)
    selected = [seg for seg in batch.get('segments', []) if seg.get('id') == segment_id]
    if len(selected) != 1:
        raise ValueError('SEGMENT_PATCH_TARGET_INVALID')
    api.require_prompt_episode(project, selected[0].get('episode'))
    if not api.column_contract.enabled(project):
        raise ValueError('SEGMENT_PATCH_CURRENT_COLUMNS_REQUIRED')
    patch_bytes = Path(patch_path).read_bytes()
    values_bytes = Path(values_path).read_bytes()
    patch = json.loads(patch_bytes.decode('utf-8-sig'))
    values = json.loads(values_bytes.decode('utf-8-sig'))
    if (not isinstance(patch, dict) or patch.get('segment_id') != segment_id
            or patch.get('protocol') != PROTOCOL or patch.get('project_id') != project['project_id']):
        raise ValueError('SEGMENT_PATCH_SCOPE_INVALID')
    if not isinstance(patch.get('reason'), str) or not patch['reason'].strip():
        raise ValueError('SEGMENT_PATCH_REASON_REQUIRED')
    import production_contract as production
    if (Path(str(patch.get('source', {}).get('path', ''))).suffix.lower() not in ('.txt', '.md', '.json')
            or not production._current_reset_source(patch, p.parent)):
        raise ValueError('SEGMENT_PATCH_CURRENT_AUTHORIZATION_REQUIRED')
    current = column_patch.generation(api, p)
    if current != patch.get('before'):
        raise ValueError('SEGMENT_PATCH_GENERATION_STALE')
    if patch.get('before_segment_sha256') != hashed(selected[0]):
        raise ValueError('SEGMENT_PATCH_SUBJECT_STALE')
    from segment_reflow import _header_values, derive_header
    _header_values(selected[0])
    replacement = patch.get('replacement')
    if not isinstance(replacement, dict) or not isinstance(replacement.get('shots'), list):
        raise ValueError('SEGMENT_PATCH_SCOPE_INVALID')
    derive_header(replacement, values)
    candidate, repairs = derive(batch, patch)
    _check_replacement_views(project, candidate, segment_id)
    segment_episodes = {seg['id']: seg['episode'] for seg in batch['segments']}
    for repair in repairs:
        sid = repair['target'].split('/')[0]
        try:
            api.require_prompt_episode(project, segment_episodes[sid])
        except ValueError as exc:
            raise ValueError('INTAKE_MECHANICAL_REPAIR_OUTSIDE_TARGET:' + sid) from exc
    if (column_patch.generation(api, p) != current or Path(patch_path).read_bytes() != patch_bytes
            or Path(values_path).read_bytes() != values_bytes or not production._current_reset_source(patch, p.parent)):
        raise ValueError('SEGMENT_PATCH_INPUT_CHANGED_DURING_PREPARE')
    api.require_prompt_intake(project, p.parent)
    patch['status'] = 'SEGMENT_PATCH_PREPARED_NOT_REVIEWED'
    patch['quality_verified_by_tool'] = False
    return patch


def apply(api, path, segment_id, patch_path, backup=None, write_changes=False):
    p, project, rp, resources, bp, batch = api.read_task(path)
    api.require_prompt_intake(project, p.parent)
    selected = [seg for seg in batch.get('segments', []) if seg.get('id') == segment_id]
    if len(selected) != 1:
        raise ValueError('SEGMENT_PATCH_TARGET_INVALID')
    api.require_prompt_episode(project, selected[0].get('episode'))
    patch_bytes = Path(patch_path).read_bytes()
    patch = json.loads(patch_bytes.decode('utf-8-sig'))
    patch_subject = hashlib.sha256(patch_bytes).hexdigest()
    if patch.get('segment_id') != segment_id:
        raise ValueError('SEGMENT_PATCH_SCOPE_INVALID')
    if not api.column_contract.enabled(project):
        raise ValueError('SEGMENT_PATCH_CURRENT_COLUMNS_REQUIRED')
    if not isinstance(patch.get('reason'), str) or not patch['reason'].strip():
        raise ValueError('SEGMENT_PATCH_REASON_REQUIRED')
    import production_contract as production
    if (Path(str(patch.get('source', {}).get('path', ''))).suffix.lower() not in ('.txt', '.md', '.json')
            or not production._current_reset_source(patch, p.parent)):
        raise ValueError('SEGMENT_PATCH_CURRENT_AUTHORIZATION_REQUIRED')
    current = column_patch.generation(api, p)
    existing = batch.get('change_control', {}).get('segment_replacement', {})
    if existing.get('patch') == api.ref(patch_path, p.parent):
        if (existing.get('source_identity') != source_identity(project)
                or not production._current_reset_source({'source': existing.get('before')}, p.parent)):
            raise ValueError('SEGMENT_PATCH_HISTORY_STALE')
        previous = api.load(api.resolve(existing['before'], p.parent))
        expected, repairs = derive(previous, patch)
        actual_segment = next(seg for seg in batch['segments'] if seg['id'] == segment_id)
        expected_segment = next(seg for seg in expected['segments'] if seg['id'] == segment_id)
        if _without_design_review(actual_segment) != _without_design_review(expected_segment):
            raise ValueError('SEGMENT_PATCH_LATER_EDIT_CONFLICT')
        for repair in repairs:
            sid = repair['target'].split('/')[0]
            if next(seg for seg in batch['segments'] if seg['id'] == sid)['shots'][0]['continuity']['from'] != repair['after']:
                raise ValueError('SEGMENT_PATCH_LATER_EDIT_CONFLICT')
        return {'status': 'SEGMENT_PATCH_ALREADY_CURRENT', 'quality_verified_by_tool': False}
    if current != patch.get('before'):
        raise ValueError('SEGMENT_PATCH_GENERATION_STALE')
    candidate, repairs = derive(batch, patch)
    _check_replacement_views(project, candidate, segment_id)
    segment_episodes = {seg['id']: seg['episode'] for seg in batch['segments']}
    for repair in repairs:
        sid = repair['target'].split('/')[0]
        try:
            api.require_prompt_episode(project, segment_episodes[sid])
        except ValueError as exc:
            raise ValueError('INTAKE_MECHANICAL_REPAIR_OUTSIDE_TARGET:' + sid) from exc
    findings = api.column_contract.findings(project, resources, candidate, require_adopted=False, root=p.parent)
    if not write_changes:
        return {'status': 'SEGMENT_PATCH_PREVIEW_NOT_WRITTEN', 'segment_id': segment_id,
            'mechanical_repairs': repairs, 'findings': findings, 'quality_verified_by_tool': False}
    if not backup:
        raise ValueError('SEGMENT_PATCH_BACKUP_REQUIRED')
    out = api.outside(backup)
    before_file = out.with_name(out.name + '.before-batch.json')
    if out.exists() or before_file.exists():
        raise ValueError('SEGMENT_PATCH_BACKUP_ALREADY_EXISTS')
    # Store exact previous bytes, not a reserialized or self-referencing after file.
    original = {name: (p.parent / name).read_bytes().decode('utf-8') for name in column_patch.NAMES}
    batch_runtime.atomic_text(before_file, original['batch.json'], fresh=True)
    control = copy.deepcopy(candidate.get('change_control', {}))
    control['mode'] = 'revision'
    patch_ref = api.ref(patch_path, p.parent)
    patch_ref['sha256'] = patch_subject
    control['segment_replacement'] = {'protocol': AUTH_PROTOCOL, 'project_id': project['project_id'],
        'task': str(p), 'source_identity': source_identity(project),
        'before': api.ref(before_file, p.parent), 'patch': patch_ref}
    candidate['change_control'] = control
    api.segment_review.record_patch(api,project,batch,candidate,patch_path,p.parent)
    next_project = copy.deepcopy(project)
    texts = {'resources.json': batch_runtime.json_text(resources), 'batch.json': batch_runtime.json_text(candidate)}
    for name, key in [('resources.json', 'resources'), ('batch.json', 'batch')]:
        next_project[key] = {'path': name, 'sha256': hashlib.sha256(texts[name].encode()).hexdigest()}
    texts['project.json'] = batch_runtime.json_text(next_project)
    record = {'protocol': 'prompt-column-restore/1', 'project_id': project['project_id'], 'task': str(p),
        'files': [{'name': name, 'before': original[name], 'before_sha256': current[name],
                   'after_sha256': hashlib.sha256(texts[name].encode()).hexdigest()} for name in column_patch.NAMES],
        'changes': ['segment:' + segment_id], 'mechanical_repairs': repairs, 'patch': api.ref(patch_path, out.parent),
        'note': 'Use column-restore. External review ledgers and failures remain; current subjects require actual review.'}
    api.write(out, record, fresh=True)
    batch_runtime.save_containers(api, p, project, rp, resources, bp, candidate, expected_files=current,
        expected_inputs={**api.prompt_intake_dependency(project, p.parent),
            Path(patch_path).resolve(): patch_subject,
            api.resolve(patch['source'], p.parent): patch['source']['sha256'],
            before_file: control['segment_replacement']['before']['sha256']})
    return {'status': 'SEGMENT_PATCH_APPLIED_NOT_REVIEWED', 'segment_id': segment_id,
        'backup': str(out), 'mechanical_repairs': repairs, 'findings': findings,
        'draft_check': api.check(p, 'draft'), 'quality_verified_by_tool': False,
        **api.segment_review.affected_queue(api,p,project,candidate,{segment_id})}


def _physical_signature(api, shot):
    return {'photography': api.photo_signature(shot),
        'body': api.body_for(shot.get('motion')), 'optics': api.optics_for(shot.get('motion'))}


def _same_source_slot(api, old, new):
    """A missing observation ID alone cannot establish a shot's identity."""
    speech = api._protected_speech(old.get('speech', []))
    actions = old.get('action_ids', [])
    anchored = (isinstance(old.get('source_fact_id'), str) and bool(old['source_fact_id'])
                and old['source_fact_id'] == new.get('source_fact_id')) or bool(speech or actions)
    return (anchored and speech == api._protected_speech(new.get('speech', []))
        and all(old.get(key) == new.get(key) for key in
            ('action_ids', 'source_context_ids', 'visible_ids', 'visibility', 'resource_ids', 'context_resource_ids')))


def _same_report_slot(api, old, new, target=None, repairs=()):
    if _same_source_slot(api, old, new):
        return True
    # Unanchored shots require exact comparison after limited normalization.
    values = []
    for shot in (old, new):
        value = _without_design_review({'shots': [shot]})['shots'][0]
        value.get('photography', {}).pop('unparsed_body_review', None)
        value['speech'] = api._protected_speech(value.get('speech', []))
        value.pop('picture', None)
        values.append(value)
    left, right = values
    original_from = left.get('continuity', {}).get('from')
    expected_from = original_from
    if target is not None:
        for repair in repairs:
            if (repair.get('target') == target and repair.get('field') == 'continuity.from'
                    and repair.get('before') == expected_from):
                expected_from = repair['after']
        # Only the verified chain ending at the actual predecessor is normalized.
        if expected_from != original_from and right.get('continuity', {}).get('from') == expected_from:
            left['continuity']['from'] = expected_from
    return left == right


def camera_delta(api, before, after, names=None, repairs=()):
    """Current net difference; uncertain structural alignment is never zero."""
    old = {seg['id']: seg for seg in before.get('segments', [])}
    new = {seg['id']: seg for seg in after.get('segments', [])}
    changed, unknown, wording, metadata = [], [], [], []
    fields = ('size', 'motion', 'camera', 'angle_key', 'photography', 'framing', 'environment')
    for sid in sorted(set(old) | set(new)):
        left, right = old.get(sid, {}).get('shots', []), new.get(sid, {}).get('shots', [])
        signatures_left = [_physical_signature(api, sh) for sh in left]
        signatures_right = [_physical_signature(api, sh) for sh in right]
        if len(left) != len(right) or not all(_same_report_slot(api, a, b,
                sid + '/shot%02d' % (index + 1), repairs) for index, (a, b) in enumerate(zip(left, right))):
            unknown.append({'segment_id': sid, 'before_shots': len(left), 'after_shots': len(right),
                'status': 'shot_mapping_not_established',
                'changed_fields': [field for field in fields
                    if [sh.get(field) for sh in left] != [sh.get(field) for sh in right]]})
            continue
        for index, (a, b) in enumerate(zip(left, right)):
            target = sid + '/shot%02d' % (index + 1)
            changed_fields = [field for field in fields if a.get(field) != b.get(field)]
            if signatures_left[index] != signatures_right[index]:
                changed.append({'target': target, 'fields': changed_fields})
            elif changed_fields:
                row = {'target': target, 'fields': changed_fields, 'physical_signature_unchanged': True}
                if a.get('camera') != b.get('camera') or a.get('framing') != b.get('framing'):
                    actors = [entry.get('name', '') for entry in (names or {}).values()]
                    meaning = api.camera_meaning(a.get('camera', ''), actors)
                    row['finite_phrase_equivalence'] = (meaning == api.camera_meaning(b.get('camera', ''), actors)
                        and bool(meaning['body']) and a.get('framing') == b.get('framing'))
                    wording.append(row)
                else:
                    metadata.append(row)
    count = None if unknown else len(changed)
    return {'camera_changes': changed, 'camera_change_segments': unknown, 'camera_changed_count': count,
        'camera_wording_changes': wording, 'review_or_label_metadata_changes': metadata,
        'all_photography_unchanged': False if changed else None if unknown else True}


def _structure_segments(authorization):
    """Absorption/renumbering invalidates original target permissions."""
    result = set()
    if not isinstance(authorization, dict):
        return result
    for group in authorization.get('shot_groups', []):
        if not isinstance(group, dict):
            continue
        target, sources = group.get('target'), group.get('sources', [])
        if sources != [target] or group.get('anchor') != target:
            for value in [target] + (sources if isinstance(sources, list) else []):
                if isinstance(value, str):
                    result.add(value.split('/')[0])
    return result


def _legacy_targets(api, original, effective, blocked_segments, repairs):
    old = {seg['id']: seg for seg in original.get('segments', [])}
    result = {}
    for seg in effective.get('segments', []):
        sid = seg['id']
        if sid in blocked_segments or sid not in old or len(seg['shots']) != len(old[sid]['shots']):
            continue
        for index, (a, b) in enumerate(zip(old[sid]['shots'], seg['shots']), 1):
            target = sid + '/shot%02d' % index
            expected_from = a.get('continuity', {}).get('from')
            for repair in repairs:
                if repair['target'] == target and expected_from == repair['before']:
                    expected_from = repair['after']
            if b.get('continuity', {}).get('from') != expected_from:
                continue
            left, right = _without_design_review({'shots': [a]})['shots'][0], _without_design_review({'shots': [b]})['shots'][0]
            for value in (left, right):
                value.get('photography', {}).pop('unparsed_body_review', None)
            left['speech'], right['speech'] = api._protected_speech(left.get('speech', [])), api._protected_speech(right.get('speech', []))
            left.get('continuity', {}).pop('from', None)
            right.get('continuity', {}).pop('from', None)
            if left == right:
                result[target] = a
    return result


def revision(api, project, batch, root, file_check, err, names, seen):
    """Validate prior protection, derive one authorized baseline, then protect it."""
    auth = batch.get('change_control', {}).get('segment_replacement')
    def invalid(detail):
        err('SEGMENT_REPLACEMENT_AUTHORIZATION_INVALID', 'change_control.segment_replacement', detail)
        return {'mode': 'revision', 'camera_changes': [], 'protected_unchanged': False}
    if (batch.get('change_control', {}).get('mode') != 'revision'
            or not isinstance(auth, dict) or auth.get('protocol') != AUTH_PROTOCOL
            or auth.get('project_id') != project.get('project_id')
            or Path(str(auth.get('task', ''))).resolve() != Path(root).resolve() / 'project.json'
            or auth.get('source_identity') != source_identity(project)):
        return invalid('Current task, source and original baseline identity are required')
    values = []
    identities = []
    for key in ('before', 'patch'):
        ref = auth.get(key)
        if not api._current_reset_source({'source': ref}, root):
            return invalid('Missing or changed ' + key)
        ident = str(api.path_of(ref, root).resolve()) + ':' + ref['sha256'].lower()
        if ident in seen or ident in identities:
            return invalid('Cyclic replacement history')
        identities.append(ident)
        file_check(ref, root, 'segment_replacement:' + key)
        values.append(json.loads(api.path_of(ref, root).read_text(encoding='utf-8-sig')))
    before, patch = values
    if before.get('project_id') != project.get('project_id') or patch.get('before', {}).get('batch.json') != auth['before']['sha256']:
        return invalid('Original batch identity does not match the patch generation')
    if (Path(str(patch.get('source', {}).get('path', ''))).suffix.lower() not in ('.txt', '.md', '.json')
            or not api._current_reset_source(patch, root)):
        return invalid('Missing or changed actual authorization source')
    file_check(patch['source'], root, 'segment_replacement:authorization')
    problems = []
    def prior_error(*args):
        problems.append(args)
        err(*args)
    prior = api.revision_changes(project, before, root, file_check, prior_error, names, _seen=seen + tuple(identities))
    try:
        effective, repairs = derive(before, patch)
    except (ValueError, TypeError, KeyError) as exc:
        return invalid(str(exc))
    current = copy.deepcopy(batch)
    current['change_control'].pop('segment_replacement')
    # Inherited structure/wording records describe the previous numbering.
    for key in ('structure_authorization', 'wording_reviews'):
        if current['change_control'].get(key) == before.get('change_control', {}).get(key):
            current['change_control'].pop(key, None)
    comparison_ref = prior.get('comparison_baseline') or prior.get('baseline') or auth['before']
    if not api._current_reset_source({'source': comparison_ref}, root):
        return invalid('Missing or changed original comparison baseline')
    original = api.read_ref(comparison_ref, root, file_check, 'segment_replacement:comparison_baseline')
    if not isinstance(original, dict) or original.get('project_id') != project['project_id']:
        return invalid('Wrong original comparison baseline')
    replaced = set(prior.get('replaced_segments', [])) | {patch['segment_id']}
    restructured = (set(prior.get('restructured_segments', []))
        | _structure_segments(before.get('change_control', {}).get('structure_authorization'))
        | _structure_segments(current.get('change_control', {}).get('structure_authorization')))
    mechanical_history = prior.get('mechanical_repairs_history', []) + repairs
    compatible = _legacy_targets(api, original, effective, replaced | restructured, mechanical_history)
    original_ref = project.get('sources', {}).get('protection_baseline')
    legacy = None
    if original_ref and original_ref.get('sha256') == comparison_ref.get('sha256'):
        legacy = {'reference': original_ref, 'targets': compatible}
    result = api.revision_changes(project, current, root, file_check, err, names,
        _seen=seen + tuple(identities), _base=(auth['patch'], effective), _legacy_baseline=legacy)
    result['protected_unchanged'] = result['protected_unchanged'] and prior['protected_unchanged'] and not problems
    for field in ('camera_changes', 'camera_wording_changes', 'review_or_label_metadata_changes'):
        result['post_baseline_' + field] = copy.deepcopy(result.get(field, []))
    result['authorized_replacement_changes'] = camera_delta(api, before, effective, names, repairs)
    result.update(camera_delta(api, original, batch, names, mechanical_history))
    result.update(segment_replacement={'segment_id': patch['segment_id'], 'mechanical_repairs': repairs,
        'before': auth['before'], 'patch': auth['patch'], 'inherited_protection': prior},
        original_baseline=original_ref, comparison_baseline=comparison_ref,
        replaced_segments=sorted(replaced), restructured_segments=sorted(restructured),
        mechanical_repairs_history=mechanical_history,
        original_compatible_targets=sorted(compatible) if legacy else [])
    return result
