"""Pure 1x saved-picture handoff contract. No file, editor or network access."""
from fractions import Fraction
import hashlib
import json


def need(ok, code):
    if not ok:
        raise ValueError(code)


def integer(value, positive=False):
    return type(value) is int and value >= (1 if positive else 0)


def object_sha(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()


def fps_value(value):
    need(isinstance(value, str), 'PICTURE_FPS_INVALID')
    try:
        rate = Fraction(value)
    except (ValueError, ZeroDivisionError):
        raise ValueError('PICTURE_FPS_INVALID')
    need(rate > 0, 'PICTURE_FPS_INVALID')
    return rate


def seconds_us(value):
    need(type(value) in (int, float), 'SOUND_SECONDS_INVALID')
    try:
        scaled = Fraction(str(value)) * 1000000
        need(scaled >= 0 and scaled.denominator == 1, 'SOUND_SECONDS_INVALID')
        return scaled.numerator
    except (ValueError, OverflowError, ZeroDivisionError):
        raise ValueError('SOUND_SECONDS_INVALID')


SEGMENT_KEYS = ('id', 'source_id', 'source_in_us', 'source_out_us', 'target_start_us', 'target_end_us')
ROUNDING_MODE = 'native_us_rounding_v1'
NATIVE_V3 = 'native_picture_v3'
V3_PARENT_FIELDS = frozenset((
    'id', 'material_id', 'source_timerange', 'target_timerange', 'extra_material_refs',
    'speed', 'speed_id', 'render_timerange', 'source', 'clip', 'uniform_scale',
    'hdr_settings', 'responsive_layout', 'enable_hsl', 'enable_adjust_mask'))


def root_key(value):
    need(isinstance(value, str) and value.strip(), 'PICTURE_FPS_ROOT_INVALID')
    return value.replace('\\', '/').rstrip('/').casefold()


def fps_evidence(evidence, reference, binding, project_id, draft_root, targets):
    """Validate pinned human provenance and the separately frozen picture scope."""
    need(isinstance(reference, dict) and set(reference) == {'path', 'sha256'}
         and isinstance(reference['path'], str) and reference['path'].strip()
         and isinstance(reference['sha256'], str) and len(reference['sha256']) == 64
         and all(c in '0123456789abcdef' for c in reference['sha256']), 'PICTURE_FPS_REFERENCE_INVALID')
    need(isinstance(evidence, dict) and evidence.get('kind') == 'user_reported_project_fps'
         and evidence.get('project_id') == project_id
         and root_key(evidence.get('draft_root')) == root_key(draft_root)
         and all(isinstance(evidence.get(k), str) and evidence[k].strip() for k in ('source', 'user_quote')),
         'PICTURE_FPS_EVIDENCE_INVALID')
    rate = fps_value(evidence.get('fps'))
    scope = evidence.get('scope')
    need(isinstance(scope, list) and scope and all(isinstance(r, dict) for r in scope),
         'PICTURE_FPS_SCOPE_INVALID')
    pairs = [(r.get('timeline_id'), r.get('timeline_name')) for r in scope]
    need(all(all(isinstance(s, str) and s.strip() for s in p) for p in pairs)
         and len({p[0] for p in pairs}) == len(pairs), 'PICTURE_FPS_SCOPE_INVALID')
    need(isinstance(binding, dict) and binding.get('fps_basis') == reference
         and binding.get('project_id') == project_id
         and root_key(binding.get('draft_root')) == root_key(draft_root), 'PICTURE_FPS_PICTURE_BINDING_INVALID')
    bound = binding.get('scope')
    need(isinstance(bound, list) and bound and all(isinstance(r, dict) for r in bound),
         'PICTURE_FPS_PICTURE_BINDING_INVALID')
    def identity(row):
        need(all(isinstance(row.get(k), str) and row[k].strip()
                 for k in ('timeline_id', 'timeline_name', 'picture_version'))
             and integer(row.get('episode'), True), 'PICTURE_FPS_PICTURE_BINDING_INVALID')
        return tuple(row[k] for k in ('timeline_id', 'timeline_name', 'episode', 'picture_version'))
    bound_ids = [identity(r) for r in bound]
    expected = [identity(r) for r in targets]
    need(len({r[0] for r in bound_ids}) == len(bound_ids)
         and len({r[0] for r in expected}) == len(expected)
         and set(bound_ids) == set(expected)
         and set(pairs) == {(r[0], r[1]) for r in bound_ids}, 'PICTURE_FPS_SCOPE_MISMATCH')
    return rate


def native_fps(native, rate):
    if 'fps' in native:
        value = native['fps']
        need(type(value) in (int, float), 'PICTURE_NATIVE_FPS_INVALID')
        try:
            need(Fraction(str(value)) == rate and value > 0, 'PICTURE_NATIVE_FPS_CONFLICT')
        except (ValueError, OverflowError, ZeroDivisionError):
            raise ValueError('PICTURE_NATIVE_FPS_INVALID')
    info = native.get('function_assistant_info', {})
    need(isinstance(info, dict) and ('fps' not in info or info['fps'] == {}),
         'PICTURE_NATIVE_AUXILIARY_FPS_UNSUPPORTED')


def frame_us(frame, rate):
    need(integer(frame), 'SOUND_FRAME_INVALID')
    return round(Fraction(frame * 1000000, 1) / rate)


def project_segments(rows, native_rounding=False, v3=False):
    need(isinstance(rows, list) and rows, 'PICTURE_SEGMENTS_REQUIRED')
    result, ids, cursor = [], set(), 0
    for row in rows:
        need(isinstance(row, dict) and all(k in row for k in SEGMENT_KEYS), 'PICTURE_SEGMENT_FIELDS_REQUIRED')
        need(isinstance(row['id'], str) and row['id'] and row['id'] not in ids, 'PICTURE_SEGMENT_ID_INVALID')
        ids.add(row['id'])
        need(isinstance(row['source_id'], str) and row['source_id'], 'PICTURE_SOURCE_ID_INVALID')
        a, b, c, d = (row[k] for k in SEGMENT_KEYS[2:])
        need(all(integer(v) for v in (a, b, c, d)) and a < b and c == cursor and d > c,
             'PICTURE_SEGMENT_MAPPING_INVALID')
        delta = d-c-(b-a)
        if native_rounding:
            need(type(row.get('native_rounding_delta_us')) is int
                 and row['native_rounding_delta_us'] == delta and abs(delta) <= 1
                 and isinstance(row.get('native_segment_id'), str) and row['native_segment_id'],
                 'PICTURE_NATIVE_ROUNDING_INVALID')
        else:
            need(delta == 0 and 'native_rounding_delta_us' not in row,
                 'PICTURE_SEGMENT_MAPPING_INVALID')
        speed = row.get('speed', 1)
        need(type(speed) in (int, float) and speed == 1, 'PICTURE_RETIME_UNSUPPORTED')
        projected = {k: row[k] for k in SEGMENT_KEYS}
        if native_rounding:
            projected.update(native_segment_id=row['native_segment_id'], native_rounding_delta_us=delta)
        if v3:
            need(row.get('source_kind') in ('media', 'opaque_compound')
                 and isinstance(row.get('native_segment_object_sha256'), str)
                 and len(row['native_segment_object_sha256']) == 64, 'PICTURE_NATIVE_SEGMENT_BINDING_REQUIRED')
            projected.update(source_kind=row['source_kind'], native_segment_object_sha256=row['native_segment_object_sha256'])
        result.append(projected)
        cursor = d
    return result, cursor


def native_projection(native, saved, inventory, v3=False):
    """Check the frozen adapter readback, without decoding or modifying native bytes."""
    need(isinstance(native, dict) and native.get('id') == saved['timeline_id'],
         'PICTURE_NATIVE_READBACK_REQUIRED')
    need(type(native.get('duration')) is int and native['duration'] == saved['duration_us'],
         'PICTURE_NATIVE_READBACK_IDENTITY_MISMATCH')
    if v3:
        native_fps(native, fps_value(saved['fps']))
    else:
        need(type(native.get('fps')) in (int, float)
             and Fraction(str(native['fps'])) == fps_value(saved['fps']), 'PICTURE_NATIVE_READBACK_IDENTITY_MISMATCH')
    source = saved.get('native_readback_source')
    need(isinstance(source, dict) and set(source) == {'path', 'sha256'}
         and source in saved.get('native_files', []), 'PICTURE_NATIVE_READBACK_SOURCE_UNBOUND')
    tracks = native.get('tracks')
    need(isinstance(tracks, list) and all(isinstance(t, dict) for t in tracks), 'PICTURE_NATIVE_TRACKS_INVALID')
    videos = [t for t in tracks if t.get('type') == 'video']
    need(len(videos) == 1 and isinstance(videos[0].get('segments'), list), 'PICTURE_NATIVE_SINGLE_VIDEO_REQUIRED')
    speeds = native.get('materials', {}).get('speeds', [])
    need(isinstance(speeds, list) and all(isinstance(s, dict) and isinstance(s.get('id'), str) for s in speeds),
         'PICTURE_NATIVE_SPEED_INVALID')
    speed_by_id = {s['id']: s for s in speeds}
    need(all(speed_by_id[s['id']] == s for s in speeds), 'PICTURE_NATIVE_SPEED_INVALID')
    by_id = {s['id']: s for s in saved['segments']}
    need(len(videos[0]['segments']) == len(by_id), 'PICTURE_NATIVE_PROJECTION_MISMATCH')
    if v3:
        drafts = native.get('materials', {}).get('drafts', [])
        need(isinstance(drafts, list) and all(isinstance(d, dict) and isinstance(d.get('id'), str) for d in drafts),
             'PICTURE_COMPOUND_DRAFTS_INVALID')
        draft_by_id = {d['id']: d for d in drafts}
        need(len(draft_by_id) == len(drafts), 'PICTURE_COMPOUND_DRAFTS_INVALID')
        used_drafts, parent_ids = set(), set()
    for row, actual in zip(saved['segments'], videos[0]['segments']):
        material = inventory['sources'][row['source_id']].get('native_material_id')
        need(isinstance(material, str) and material, 'PICTURE_NATIVE_MATERIAL_BINDING_REQUIRED')
        need(isinstance(actual, dict) and actual.get('id') == row['native_segment_id']
             and actual.get('material_id') == material,
             'PICTURE_NATIVE_PROJECTION_MISMATCH')
        if v3:
            # New parent controls need a protocol review; hashes alone do not prove 1x semantics.
            need(set(actual) <= V3_PARENT_FIELDS
                 and all(isinstance(actual[k], dict) for k in
                         ('clip', 'uniform_scale', 'hdr_settings', 'responsive_layout') if k in actual)
                 and all(type(actual[k]) is bool for k in ('enable_hsl', 'enable_adjust_mask') if k in actual)
                 and actual.get('render_timerange', {}) == {}
                 and actual.get('source', 'segmentsourcenormal') == 'segmentsourcenormal',
                 'PICTURE_COORDINATE_TRANSFORM_UNSUPPORTED')
            need(actual['id'] not in parent_ids and object_sha(actual) == row['native_segment_object_sha256'],
                 'PICTURE_NATIVE_PARENT_FINGERPRINT_MISMATCH')
            parent_ids.add(actual['id'])
        for name in ('speed',):
            rate = actual.get(name, 1)
            need(type(rate) in (int, float) and rate == 1, 'PICTURE_RETIME_UNSUPPORTED')
        refs = actual.get('extra_material_refs', [])
        need(isinstance(refs, list) and all(isinstance(r, str) for r in refs), 'PICTURE_NATIVE_SPEED_INVALID')
        if v3:
            source_row = inventory['sources'][row['source_id']]
            need(source_row.get('source_kind') == row['source_kind'], 'PICTURE_SOURCE_KIND_MISMATCH')
            linked = [r for r in refs if r in draft_by_id]
            if row['source_kind'] == 'media':
                need(not linked, 'PICTURE_COMPOUND_CANNOT_BE_MEDIA')
            else:
                binding = source_row.get('compound_binding')
                need(isinstance(binding, dict) and len(linked) == 1 and linked[0] not in used_drafts
                     and binding.get('draft_material_id') == linked[0], 'PICTURE_COMPOUND_REFERENCE_INVALID')
                used_drafts.add(linked[0])
                wrapper = draft_by_id[linked[0]]
                child = wrapper.get('draft')
                need(wrapper.get('type') == 'combination' and isinstance(wrapper.get('combination_id'), str)
                     and wrapper['combination_id'] and isinstance(child, dict)
                     and isinstance(child.get('id'), str) and child['id']
                     and child['id'] == binding.get('child_timeline_id')
                     and object_sha(wrapper) == binding.get('draft_material_object_sha256')
                     and type(child.get('duration')) is int and child['duration'] > 0
                     and child['duration'] == source_row['duration_us']
                     and row['source_out_us'] <= child['duration'], 'PICTURE_COMPOUND_BINDING_INVALID')
                need(not child.get('materials', {}).get('drafts'), 'PICTURE_NESTED_COMPOUND_UNSUPPORTED')
        if actual.get('speed_id'):
            need(isinstance(actual['speed_id'], str) and actual['speed_id'] in speed_by_id,
                 'PICTURE_NATIVE_SPEED_INVALID')
            refs = refs + [actual['speed_id']]
        for ref in refs:
            if ref in speed_by_id:
                speed = speed_by_id[ref]
                need(set(speed) <= {'id', 'type', 'speed'} and type(speed.get('speed', 1)) in (int, float)
                     and speed.get('speed', 1) == 1, 'PICTURE_RETIME_UNSUPPORTED')
        for key, start, end in (('source_timerange', 'source_in_us', 'source_out_us'),
                                ('target_timerange', 'target_start_us', 'target_end_us')):
            span = actual.get(key)
            if v3:
                need(isinstance(span, dict) and set(span) <= {'start', 'duration'},
                     'PICTURE_NATIVE_TIMERANGE_FIELDS_UNSUPPORTED')
            need(isinstance(span, dict) and integer(span.get('start', 0)) and integer(span.get('duration'), True)
                 and span.get('start', 0) == row[start] and span['duration'] == row[end]-row[start],
                 'PICTURE_NATIVE_PROJECTION_MISMATCH')
    if v3:
        need(used_drafts == set(draft_by_id), 'PICTURE_COMPOUND_ORPHAN_DRAFT')


def validate(handoff, mapping, saved, inventory, rough_plan, native_readback=None, fps_report=None):
    for value in (handoff, mapping, saved, inventory, rough_plan):
        need(isinstance(value, dict), 'PICTURE_OBJECT_REQUIRED')
    need(type(handoff.get('schema_version')) is int and handoff['schema_version'] in (1, 2, 3),
         'PICTURE_HANDOFF_SCHEMA_INVALID')
    v3 = handoff['schema_version'] == 3
    if not v3:
        need('fps_basis' not in handoff and 'fps_picture_binding' not in handoff
             and not any(isinstance(r, dict) and r.get('source_kind') == 'opaque_compound'
                         for r in mapping.get('segments', [])), 'PICTURE_V3_REQUIRES_SCHEMA3')
    rounding = handoff['schema_version'] in (2, 3)
    if rounding:
        need(all(v.get('mapping_mode') == (NATIVE_V3 if v3 else ROUNDING_MODE) for v in (handoff, mapping, saved, rough_plan))
             and isinstance(handoff.get('native_readback'), dict), 'PICTURE_NATIVE_ROUNDING_MODE_REQUIRED')
    else:
        need(all('mapping_mode' not in v for v in (handoff, mapping, saved, rough_plan)),
             'PICTURE_NATIVE_ROUNDING_REQUIRES_V2')
    need(handoff.get('kind') == 'roughcut_sound_handoff', 'PICTURE_HANDOFF_KIND_INVALID')
    need(saved.get('kind') == 'saved_picture_snapshot' and saved.get('status') == 'SAVED_READBACK',
         'PICTURE_SAVED_READBACK_REQUIRED')
    need(isinstance(saved.get('review_method'), str) and saved['review_method'].strip(),
         'PICTURE_READBACK_METHOD_REQUIRED')
    for key in ('project_id', 'timeline_id', 'timeline_name', 'picture_version', 'draft_root'):
        need(isinstance(handoff.get(key), str) and handoff[key].strip() and handoff[key] == saved.get(key),
             'PICTURE_IDENTITY_MISMATCH:' + key)
    need(integer(handoff.get('episode'), True) and handoff['episode'] == saved.get('episode')
         and type(saved.get('episode')) is int, 'PICTURE_EPISODE_MISMATCH')
    need(handoff.get('timebase') == 'locked_edit', 'PICTURE_TIMEBASE_INVALID')
    need(handoff['timeline_name'] == mapping.get('target_timeline_name') == rough_plan.get('target_timeline_name'),
         'PICTURE_TIMELINE_NAME_MISMATCH')
    need(mapping.get('status') == 'STRUCTURE_PASS' and mapping.get('for_write') is True
         and not mapping.get('pending_questions') and not rough_plan.get('pending_questions'),
         'PICTURE_MAPPING_NOT_READY')
    segments, duration = project_segments(mapping.get('segments'), rounding, v3)
    native_segments, native_duration = project_segments(saved.get('segments'), rounding, v3)
    need(segments == native_segments and duration == native_duration, 'PICTURE_SAVED_MAPPING_MISMATCH')
    need(all(integer(v, True) and v == duration for v in
             (mapping.get('duration_us'), saved.get('duration_us'), handoff.get('duration_us'))),
         'PICTURE_DURATION_MISMATCH')
    need(fps_value(handoff.get('fps')) == fps_value(saved.get('fps')), 'PICTURE_FPS_MISMATCH')
    if v3:
        binding = handoff.get('fps_picture_binding')
        need(isinstance(binding, dict) and isinstance(binding.get('scope'), list)
             and saved.get('fps_picture_binding') == binding, 'PICTURE_FPS_PICTURE_BINDING_INVALID')
        rate = fps_evidence(fps_report, handoff.get('fps_basis'), binding, handoff['project_id'],
                            handoff['draft_root'], binding['scope'])
        identity = {k: handoff[k] for k in ('timeline_id', 'timeline_name', 'episode', 'picture_version')}
        need(any(all(r.get(k) == v for k, v in identity.items()) for r in binding['scope'])
             and handoff.get('fps_origin') == saved.get('fps_origin') == 'USER_REPORTED'
             and fps_value(handoff['fps']) == rate, 'PICTURE_FPS_PICTURE_BINDING_INVALID')
    source_rows = inventory.get('sources')
    need(isinstance(source_rows, dict) and source_rows, 'PICTURE_INVENTORY_REQUIRED')
    planned, cursor = [], 0
    need(isinstance(rough_plan.get('segments'), list), 'PICTURE_PLAN_SEGMENTS_REQUIRED')
    for row in rough_plan['segments']:
        need(isinstance(row, dict) and all(k in row for k in ('id', 'source_id', 'source_in_us', 'source_out_us')),
             'PICTURE_PLAN_SEGMENT_INVALID')
        a, b = row['source_in_us'], row['source_out_us']
        need(integer(a) and integer(b) and b > a, 'PICTURE_PLAN_RANGE_INVALID')
        speed = row.get('speed', 1)
        need(type(speed) in (int, float) and speed == 1, 'PICTURE_RETIME_UNSUPPORTED')
        if rounding:
            need(all(k in row for k in ('target_start_us', 'target_end_us')), 'PICTURE_PLAN_NATIVE_TARGET_REQUIRED')
            planned.append(dict(row))
        else:
            planned.append(dict(row, target_start_us=cursor, target_end_us=cursor+b-a))
            cursor += b-a
    plan_segments, _ = project_segments(planned, rounding, v3)
    need(plan_segments == segments, 'PICTURE_PLAN_MAPPING_MISMATCH')
    for row in segments:
        source = source_rows.get(row['source_id'])
        need(isinstance(source, dict) and integer(source.get('duration_us'), True)
             and row['source_out_us'] <= source['duration_us'], 'PICTURE_SOURCE_RANGE_INVALID')
    need(isinstance(saved.get('native_files'), list) and saved['native_files'], 'PICTURE_NATIVE_FILES_REQUIRED')
    if rounding:
        native_projection(native_readback, saved, inventory, v3)
    return segments


def resolve_path(plan, path):
    need(isinstance(path, list) and len(path) >= 3 and path[0] == 'episodes'
         and type(path[1]) is int and path[1] >= 0, 'SOUND_PLAN_POINT_PATH_INVALID')
    value = plan
    for key in path:
        if isinstance(value, list):
            need(type(key) is int and 0 <= key < len(value), 'SOUND_PLAN_POINT_PATH_INVALID')
        else:
            need(isinstance(value, dict) and isinstance(key, str) and key in value,
                 'SOUND_PLAN_POINT_PATH_INVALID')
        value = value[key]
    return value


def timing_paths(plan, episode_index):
    """Enumerate target coordinates consumed by this compiler, not source/local time."""
    ep = plan['episodes'][episode_index]
    paths = []
    prefix = ['episodes', episode_index]
    def audit(row, allowed):
        need(isinstance(row, dict), 'SOUND_TIMING_OBJECT_INVALID')
        need(not any((k.endswith(('_s', '_us', '_frame')) or k == 'frame') and k not in allowed
                     for k in row), 'SOUND_UNSUPPORTED_TEMPORAL_FIELD')
    audit(ep, {'duration_s', 'duration_us'})
    for name, fields in (('cues', ('start_s', 'end_s', 'emphasis_s', 'target_frame')),
                         ('picture_cuts', ('frame',)), ('sound_tasks', ('target_s',)),
                         ('emotion_segments', ('start_s', 'end_s')), ('protected_ranges', ('start_s', 'end_s'))):
        rows = ep.get(name, [])
        need(isinstance(rows, list), 'SOUND_TIMING_OBJECT_INVALID')
        for index, row in enumerate(rows):
            allowed = set(fields)
            if name == 'cues':
                allowed.update(('source_in_s', 'source_out_s', 'kf_fade_in_s', 'kf_fade_out_s',
                                'emphasis_source_s', 'full_duration_s'))
            audit(row, allowed)
            paths.extend(prefix + [name, index, field] for field in fields if field in row)
            if name == 'cues':
                rhythm = row.get('rhythm')
                if rhythm is not None:
                    audit(rhythm, {'source_s', 'target_s'})
                    if 'target_s' in rhythm:
                        paths.append(prefix + [name, index, 'rhythm', 'target_s'])
                if 'effective_signal' in row:
                    audit(row['effective_signal'], {'start_s', 'end_s'})
                for link in row.get('anchor_links', []):
                    audit(link, {'offset_s'})
    return paths


def validate_points(plan, episode_index, scene_row, handoff, segments):
    need(scene_row.get('picture_version') == handoff['picture_version'], 'SOUND_PICTURE_VERSION_MISMATCH')
    need(scene_row.get('timebase') == 'locked_edit', 'SOUND_TIMEBASE_NOT_LOCKED')
    need(scene_row.get('sound_plan_object_sha256') == object_sha(plan), 'SOUND_PLAN_VERSION_MISMATCH')
    points = scene_row.get('sound_points')
    need(isinstance(points, list) and points, 'SOUND_MAPPING_POINTS_REQUIRED')
    seen, ids, targets = set(), set(), {}
    by_segment = {s['id']: s for s in segments}
    v3 = handoff.get('schema_version') == 3
    rate = fps_value(handoff['fps']) if v3 else None
    for point in points:
        need(isinstance(point, dict), 'SOUND_POINT_INVALID')
        pid = point.get('id')
        need(isinstance(pid, str) and pid and pid not in ids, 'SOUND_POINT_ID_INVALID')
        ids.add(pid)
        path = point.get('plan_path')
        value = resolve_path(plan, path)
        key = json.dumps(path)
        need(path[1] == episode_index and key not in seen, 'SOUND_POINT_SCOPE_OR_DUPLICATE')
        seen.add(key)
        target = point.get('target_us')
        need(integer(target) and target <= handoff['duration_us'], 'SOUND_TARGET_SECONDS_MISMATCH')
        mode = point.get('basis')
        if mode == 'source':
            seg = by_segment.get(point.get('segment_id'))
            need(seg is not None and point.get('source_id') == seg['source_id'], 'SOUND_SOURCE_SEGMENT_MISMATCH')
            need(not v3 or seg.get('source_kind') != 'opaque_compound', 'SOUND_OPAQUE_SOURCE_MAPPING_UNSUPPORTED')
            source = point.get('source_us')
            edge = point.get('edge')
            need(integer(source) and edge in ('start', 'end'), 'SOUND_SOURCE_POINT_INVALID')
            need(seg['source_in_us'] <= source < seg['source_out_us'] if edge == 'start'
                 else seg['source_in_us'] < source <= seg['source_out_us'], 'SOUND_SOURCE_POINT_REMOVED_OR_OUTSIDE')
            # A native rounded exit uses its real endpoint; interior points stay 1x.
            mapped = seg['target_end_us'] if source == seg['source_out_us'] else seg['target_start_us'] + source-seg['source_in_us']
            need(seg['target_start_us'] <= mapped < seg['target_end_us'] if edge == 'start'
                 else seg['target_start_us'] < mapped <= seg['target_end_us'], 'SOUND_SOURCE_POINT_UNREPRESENTABLE')
            need(target == mapped, 'SOUND_SOURCE_TARGET_MAPPING_MISMATCH')
        else:
            need(mode == 'locked_edit' and isinstance(point.get('reason'), str) and point['reason'].strip(),
                 'SOUND_POINT_BASIS_INVALID')
        value_kind = point.get('value_kind', 'absolute')
        frame_path = v3 and (len(path) == 5 and
                     ((path[2] == 'cues' and path[4] == 'target_frame')
                      or (path[2] == 'picture_cuts' and path[4] == 'frame')))
        if frame_path:
            need(value_kind == 'frame', 'SOUND_FRAME_VALUE_KIND_REQUIRED')
            need(frame_us(value, rate) == target, 'SOUND_TARGET_FRAME_MISMATCH')
            if path[2] == 'picture_cuts':
                need(Fraction(value * 1000000, 1) / rate < handoff['duration_us'], 'SOUND_FRAME_OUTSIDE_PICTURE')
            targets[pid] = target
            continue
        if value_kind == 'duration':
            need(not v3, 'SOUND_TARGET_DURATION_UNSUPPORTED')
            start_id = point.get('from_point_id')
            need(isinstance(start_id, str) and start_id in targets and targets[start_id] < target,
                 'SOUND_DURATION_START_POINT_INVALID')
            expected_value = target - targets[start_id]
        else:
            need(value_kind == 'absolute', 'SOUND_POINT_VALUE_KIND_INVALID')
            expected_value = target
        need(seconds_us(value) == expected_value, 'SOUND_TARGET_SECONDS_MISMATCH')
        targets[pid] = target
    # This explicit field list is a caller's audit of the compiler plan schema.
    # It must list every start/end/event-second path used by this episode.
    declared = scene_row.get('plan_timing_paths')
    need(isinstance(declared, list) and len(declared) == len(seen)
         and all(isinstance(p, list) for p in declared)
         and {json.dumps(p) for p in declared} == seen, 'SOUND_TIMING_COVERAGE_MISMATCH')
    if v3:
        need(seen == {json.dumps(p) for p in timing_paths(plan, episode_index)},
             'SOUND_COMPILER_TIMING_COVERAGE_MISMATCH')
        for key, expected in (('duration_us', handoff['duration_us']), ('duration_s', handoff['duration_us']/1000000)):
            if key in plan['episodes'][episode_index]:
                need(type(plan['episodes'][episode_index][key]) in (int, float)
                     and plan['episodes'][episode_index][key] == expected, 'SOUND_DURATION_MISMATCH')
