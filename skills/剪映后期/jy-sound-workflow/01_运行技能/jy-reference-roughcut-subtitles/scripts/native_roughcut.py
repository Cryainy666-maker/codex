"""Source-bound 1x edits of existing native tracks; verified draft copies only."""
from copy import deepcopy
from fractions import Fraction
import hashlib
import json
import math
import ntpath
from pathlib import Path
import runpy
from uuid import NAMESPACE_URL, UUID, uuid5, uuid4

PACKAGE = Path(__file__).resolve().parents[3]
SCRIPT = Path(__file__).resolve()
SEGMENT_FIELDS = frozenset('''id material_id source_timerange target_timerange render_timerange
clip uniform_scale hdr_settings responsive_layout extra_material_refs speed reverse volume
last_nonzero_volume track_attribute track_render_index render_index visible source common_keyframes keyframe_refs
is_tone_modify enable_adjust enable_color_correct_adjust enable_color_curves enable_color_match_adjust
enable_color_wheels enable_lut enable_smart_color_adjust enable_hsl enable_adjust_mask'''.split())
REFERENCE_FIELDS = {
    'speeds': {'id', 'type', 'speed', 'curve_speed', 'mode'},
    'canvases': {'id', 'type', 'color', 'blur'},
    'placeholder_infos': {'id', 'type', 'meta_type'},
    'sound_channel_mappings': {'id', 'type', 'audio_channel_mapping', 'is_config_open'},
    'material_colors': {'id'}, 'vocal_separations': {'id', 'type'},
    'material_animations': {'id', 'type', 'animations'},
    'audio_fades': {'id', 'type', 'fade_in_duration', 'fade_out_duration'},
    'beats': {'id', 'type', 'ai_beats'},
}


def need(ok, code):
    if not ok:
        raise ValueError(code)


def integer(value):
    return type(value) is int and value >= 0


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def content_hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def active(value):
    if isinstance(value, dict):
        return any(active(v) for v in value.values())
    if isinstance(value, list):
        return any(active(v) for v in value)
    return bool(value)


def time_range(segment, key):
    row = segment.get(key)
    need(isinstance(row, dict) and set(row) <= {'start', 'duration'}, 'NATIVE_TIMERANGE_INVALID')
    a, n = row.get('start', 0), row.get('duration')
    need(integer(a) and integer(n) and n > 0, 'NATIVE_TIMERANGE_INVALID')
    return a, a+n


def material_index(document):
    materials = document.get('materials')
    need(isinstance(materials, dict), 'NATIVE_MATERIALS_REQUIRED')
    result = {}
    for category, rows in materials.items():
        need(isinstance(rows, list), 'NATIVE_MATERIAL_COLLECTION_UNSUPPORTED')
        for row in rows:
            need(isinstance(row, dict), 'NATIVE_MATERIAL_INVALID')
            if row.get('id'):
                need(isinstance(row['id'], str), 'NATIVE_MATERIAL_ID_INVALID')
                # Native 11.7 serializes shared material objects once per split
                # segment. Equal rows in the same collection have one meaning.
                need(row['id'] not in result or result[row['id']] == (category, row), 'DUPLICATE_NATIVE_MATERIAL_ID')
                result[row['id']] = (category, row)
    return result


def check_segment(segment, kind, materials):
    need(isinstance(segment, dict) and set(segment) <= SEGMENT_FIELDS, 'UNSUPPORTED_NATIVE_SEGMENT_FIELDS')
    need(isinstance(segment.get('id'), str) and segment['id'], 'NATIVE_SEGMENT_ID_REQUIRED')
    need(segment.get('material_id') in materials, 'NATIVE_MATERIAL_REFERENCE_MISSING')
    category, primary = materials[segment['material_id']]
    need(category == {'video': 'videos', 'audio': 'audios', 'text': 'texts'}[kind], 'NATIVE_PRIMARY_MATERIAL_KIND_MISMATCH')
    need(segment.get('source', 'segmentsourcenormal') == 'segmentsourcenormal', 'COMPOUND_OR_NONNORMAL_SOURCE_UNSUPPORTED')
    need(finite(segment.get('speed', 1)) and segment.get('speed', 1) == 1
         and segment.get('reverse', False) is False, 'RETIME_OR_REVERSE_UNSUPPORTED')
    for key in ('common_keyframes', 'keyframe_refs'):
        need(key not in segment or isinstance(segment[key], list) and not segment[key], 'NATIVE_KEYFRAMES_UNSUPPORTED')
    need(isinstance(segment.get('render_timerange', {}), dict)
         and not active(segment.get('render_timerange', {})), 'NATIVE_RENDER_TIMERANGE_UNSUPPORTED')
    for key in ('volume', 'last_nonzero_volume'):
        need(key not in segment or finite(segment[key]) and segment[key] >= 0, 'NATIVE_GAIN_INVALID')
    ta, tb = time_range(segment, 'target_timerange')
    if kind != 'text':
        sa, sb = time_range(segment, 'source_timerange')
        need(abs((sb-sa)-(tb-ta)) <= 1, 'NATIVE_SOURCE_TARGET_NOT_1X')
        need(integer(primary.get('duration')) and sb <= primary['duration']+1, 'NATIVE_SOURCE_EXCEEDS_MATERIAL')
    refs = segment.get('extra_material_refs', [])
    need(isinstance(refs, list) and all(isinstance(r, str) for r in refs)
         and len(refs) == len(set(refs)), 'NATIVE_AUXILIARY_REFERENCE_INVALID')
    for ref in refs:
        need(ref in materials, 'NATIVE_AUXILIARY_REFERENCE_MISSING')
        category, row = materials[ref]
        need(category in REFERENCE_FIELDS and set(row) <= REFERENCE_FIELDS[category], 'NATIVE_AUXILIARY_EFFECT_UNSUPPORTED')
        if category == 'speeds':
            need(finite(row.get('speed', 1)) and row.get('speed', 1) == 1
                 and not active(row.get('curve_speed')) and not row.get('mode', 0), 'NATIVE_SPEED_MATERIAL_UNSUPPORTED')
        elif category == 'material_animations':
            need(not row.get('animations'), 'NATIVE_ANIMATION_UNSUPPORTED')
        elif category == 'audio_fades':
            need(not row.get('fade_in_duration') and not row.get('fade_out_duration'), 'NATIVE_AUDIO_FADE_UNSUPPORTED')
        elif category == 'placeholder_infos':
            need(row.get('meta_type', 'none') == 'none', 'NATIVE_PLACEHOLDER_UNSUPPORTED')
        elif category == 'beats':
            need(not active(row.get('ai_beats')), 'NATIVE_ACTIVE_BEATS_UNSUPPORTED')
    return primary


def build_document(before, inventory, plan):
    """Pure projection; prepare checks file identities and the declared speech."""
    need(isinstance(before, dict) and isinstance(inventory, dict) and isinstance(plan, dict), 'ROUGHCUT_INPUT_INVALID')
    need(plan.get('schema_version') == inventory.get('schema_version') == 1, 'ROUGHCUT_SCHEMA_INVALID')
    need(not plan.get('pending_questions'), 'PENDING_USER_DECISION')
    rate = Fraction(str(plan.get('fps')))
    need(rate > 0 and finite(before.get('fps')) and Fraction(str(before['fps'])) == rate, 'ROUGHCUT_NATIVE_FPS_MISMATCH')
    need(isinstance(before.get('keyframes', {}), dict) and not active(before.get('keyframes', {})), 'GLOBAL_KEYFRAMES_UNSUPPORTED')
    tracks = before.get('tracks')
    need(isinstance(tracks, list) and all(isinstance(t, dict) for t in tracks), 'NATIVE_TRACKS_REQUIRED')
    track_ids = [t.get('id') for t in tracks]
    need(all(isinstance(i, str) and i for i in track_ids) and len(set(track_ids)) == len(track_ids),
         'UNIQUE_NATIVE_TRACK_ID_REQUIRED')
    videos = [t for t in tracks if t.get('type') == 'video']
    need(len(videos) == 1, 'SINGLE_MAIN_VIDEO_TRACK_REQUIRED')
    materials, all_ids = material_index(before), set()
    for track in tracks:
        need(track.get('type') in ('video', 'audio', 'text') and isinstance(track.get('segments'), list), 'UNSUPPORTED_NATIVE_TRACK')
        for segment in track['segments']:
            check_segment(segment, track['type'], materials)
            need(segment['id'] not in all_ids, 'DUPLICATE_NATIVE_SEGMENT_ID')
            all_ids.add(segment['id'])
    native = {s['id']: s for s in videos[0]['segments']}
    sources, rows = inventory.get('sources'), plan.get('segments')
    need(isinstance(sources, dict) and isinstance(rows, list) and rows, 'SOURCE_BOUND_SEGMENTS_REQUIRED')
    mapped, segments, row_ids, cursor = [], [], set(), 0
    seed = content_hash({'before': before, 'plan': plan})
    def new_id(role, sid, rowid):
        value = str(uuid5(NAMESPACE_URL, '/'.join(('roughcut117', seed, role, sid, rowid)))).upper()
        need(value not in all_ids, 'GENERATED_SEGMENT_ID_COLLISION')
        all_ids.add(value)
        return value
    def frame(value):
        need(integer(value), 'INTEGER_SOURCE_MICROSECONDS_REQUIRED')
        n = round(Fraction(value, 1000000)*rate)
        need(abs(value-round(Fraction(n*1000000, 1)/rate)) <= 1, 'VIDEO_CUT_OFF_FRAME_GRID')
        return n
    for row in rows:
        rid, sid, template_id = row.get('id'), row.get('source_id'), row.get('native_segment_id')
        need(isinstance(rid, str) and rid and rid not in row_ids, 'UNIQUE_EDL_SEGMENT_ID_REQUIRED')
        row_ids.add(rid)
        need(sid in sources and template_id in native, 'EXPLICIT_NATIVE_TEMPLATE_REQUIRED')
        need(finite(row.get('speed', 1)) and row.get('speed', 1) == 1, 'RETIME_UNSUPPORTED')
        need(isinstance(row.get('reason'), str) and row['reason'].strip(), 'EDIT_REASON_REQUIRED')
        source, template = sources[sid], native[template_id]
        material = materials[template['material_id']][1]
        need(ntpath.normcase(ntpath.normpath(material.get('path', ''))) ==
             ntpath.normcase(ntpath.normpath(source.get('path', ''))), 'EDL_SOURCE_NATIVE_MATERIAL_MISMATCH')
        a, b = row.get('source_in_us'), row.get('source_out_us')
        fa, fb = frame(a), frame(b)
        sa, sb = time_range(template, 'source_timerange')
        ta, tb = time_range(template, 'target_timerange')
        need(sa <= a < b <= sb and b <= source['duration_us'] and fb > fa, 'EDL_SOURCE_OUTSIDE_NATIVE_TEMPLATE')
        start = round(Fraction(cursor*1000000, 1)/rate)
        cursor += fb-fa
        end = round(Fraction(cursor*1000000, 1)/rate)
        need(abs((end-start)-(b-a)) <= 1, 'NATIVE_FRAME_ROUNDING_EXCEEDS_ONE_US')
        segment = deepcopy(template)
        segment.update(id=new_id('video', template_id, rid), source_timerange={'start': a, 'duration': b-a},
                       target_timerange={'start': start, 'duration': end-start})
        segments.append(segment)
        mapped.append(dict(row, native_segment_id=segment['id'], template_segment_id=template_id,
                           old_target_start_us=ta+a-sa, old_target_end_us=min(tb, ta+b-sa),
                           target_start_us=start, target_end_us=end, native_rounding_delta_us=end-start-(b-a)))
    candidate = deepcopy(before)
    for track in candidate['tracks']:
        if track['id'] == videos[0]['id']:
            track['segments'] = segments
            continue
        rebuilt = []
        for original in track['segments']:
            ta, tb = time_range(original, 'target_timerange')
            for row in mapped:
                lo, hi = max(ta, row['old_target_start_us']), min(tb, row['old_target_end_us'])
                if hi <= lo:
                    continue
                if track['type'] == 'text':
                    need(lo == ta and hi == tb, 'TEXT_PARTIALLY_CUT_REQUIRES_WORD_ANCHORS')
                start = row['target_start_us']+lo-row['old_target_start_us']
                end = min(row['target_end_us'], start+hi-lo)
                need(end > start, 'EMPTY_REMAPPED_SEGMENT')
                segment = deepcopy(original)
                segment.update(id=new_id(track['type'], original['id'], row['id']),
                               target_timerange={'start': start, 'duration': end-start})
                if track['type'] == 'audio':
                    sa, sb = time_range(original, 'source_timerange')
                    segment['source_timerange'] = {'start': sa+lo-ta, 'duration': hi-lo}
                    need(sa+hi-ta <= sb+1, 'AUDIO_SOURCE_MAPPING_EXCEEDS_ORIGINAL')
                rebuilt.append(segment)
        track['segments'] = sorted(rebuilt, key=lambda s: s['target_timerange']['start'])
    candidate['duration'] = round(Fraction(cursor*1000000, 1)/rate)
    return candidate, {'schema_version': 1, 'status': 'STRUCTURE_PASS', 'segments': mapped,
                       'duration_us': candidate['duration'], 'fps': str(rate),
                       'target_timeline_name': plan['target_timeline_name'], 'picture_version': plan['picture_version']}


def projection(document):
    """Check saved sources/timing/control/text despite omitted native defaults."""
    materials, rows = material_index(document), []
    for track in document['tracks']:
        segments = []
        for segment in track['segments']:
            primary = check_segment(segment, track['type'], materials)
            # Compare every accepted static control. Only observed native defaults
            # are normalized; an active rotation/opacity/HDR/crop must never vanish.
            row = {k: deepcopy(v) for k, v in segment.items()
                   if k not in ('source_timerange', 'target_timerange', 'track_render_index',
                                'common_keyframes', 'keyframe_refs', 'render_timerange')}
            for key, default in (('speed', 1), ('reverse', False), ('volume', 1),
                                 ('last_nonzero_volume', 1), ('clip', {}), ('uniform_scale', {}),
                                 ('hdr_settings', {}), ('responsive_layout', {}),
                                 ('source', 'segmentsourcenormal'), ('extra_material_refs', [])):
                row.setdefault(key, deepcopy(default))
            row['target'] = time_range(segment, 'target_timerange')
            row['material'] = deepcopy(primary)
            row['auxiliary'] = []
            for ref in segment.get('extra_material_refs', []):
                category, auxiliary = deepcopy(materials[ref])
                if category == 'sound_channel_mappings' and auxiliary.get('type', '') in ('', 'none'):
                    auxiliary['type'] = 'none'
                row['auxiliary'].append((category, auxiliary))
            if track['type'] != 'text':
                row['source'] = time_range(segment, 'source_timerange')
            else:
                content = primary.get('content')
                row['material']['content'] = json.loads(content) if isinstance(content, str) else content
            segments.append(row)
        row = {k: deepcopy(v) for k, v in track.items() if k != 'segments'}
        row['segments'] = segments
        rows.append(row)
    return {'id': document['id'], 'duration': document['duration'], 'fps': document['fps'], 'tracks': rows}


def environment(runtime_path=None):
    entry = runpy.run_path(str(PACKAGE/'scripts/sound_workflow.py'), run_name='roughcut_package_guard')
    return entry['environment'](current_rules=False, runtime_path=runtime_path)


def inputs(plan_path, runtime_path, inventory_path, request_path, action):
    env = environment(runtime_path)
    storage = env['storage']
    plan, runtime, inventory, request = (storage.load(p) for p in (plan_path, runtime_path, inventory_path, request_path))
    project = plan['project']
    proof = env['engine'].require_copy_scope(plan, runtime, project['draft_root'])
    root = Path(project['draft_root']).resolve(strict=True)
    need(request.get('kind') == 'roughcut_copy_request' and request.get('project_id') == project['id']
         and request.get('timeline_id') == project['timeline_id'] and request.get('draft_root') == str(root)
         and action in request.get('authorized_actions', []) and request.get('editor_state') in ('saved_home', 'closed')
         and all(isinstance(request.get(k), str) and request[k].strip() for k in ('source', 'user_quote')),
         'ROUGHCUT_SCOPE_OR_SAVED_STATE_UNCONFIRMED')
    need(plan.get('target_timeline_name') == project['timeline_name'], 'ROUGHCUT_TIMELINE_NAME_MISMATCH')
    env['engine'].check_episode_identity(root, {'timeline_id': project['timeline_id'], 'timeline_name': project['timeline_name'],
                                               'episode': project['timeline_name']})
    references = {str(Path(p).resolve(strict=True)): storage.digest(p)
                  for p in (plan_path, runtime_path, inventory_path, request_path, SCRIPT, PACKAGE/'manifest.json')}
    references.update(proof['inputs'])
    references.update(env['codec'].component_inputs(runtime))
    references.update({str(Path(proof['protected_source']['root'])/rel): sha
                       for rel, sha in proof['protected_source']['files_sha256'].items()})
    return env, plan, runtime, inventory, request, root, proof, references


def prepare(plan_path, runtime_path, inventory_path, request_path, run):
    env, plan, runtime, inventory, request, root, proof, references = inputs(plan_path, runtime_path, inventory_path, request_path, 'prepare')
    storage, codec = env['storage'], env['codec']
    run = env['engine'].checked_work_directory(run, root, proof)
    need(run != PACKAGE and PACKAGE not in run.parents and run not in PACKAGE.parents, 'RUN_MUST_BE_OUTSIDE_PACKAGE')
    need(not run.exists(), 'NEW_ROUGHCUT_RUN_REQUIRED')
    edl = runpy.run_path(str(SCRIPT.with_name('edl.py')), run_name='roughcut_edl_validator')
    edl['validate'](inventory, plan, True)
    run.mkdir(parents=True)
    for key, path in (('plan', plan_path), ('runtime', runtime_path), ('inventory', inventory_path), ('request', request_path)):
        storage.save(run/'frozen_inputs'/f'{key}.json', storage.load(path))
    baseline = storage.scan(root)
    tid = plan['project']['timeline_id']
    paths = sorted(env['engine'].required_mirrors(root, tid, runtime, run))
    documents, encodings = [], []
    for i, relative in enumerate(paths):
        document, encoding = codec.read(storage.inside(root, relative), run/f'before_{i}.json', runtime)
        storage.save(run/f'before_{i}.json', document)
        need(document.get('id') == tid, 'ROUGHCUT_NATIVE_ID_MISMATCH')
        documents.append(document); encodings.append(encoding)
    need(all(d == documents[0] for d in documents), 'ROUGHCUT_CURRENT_MIRRORS_DIFFER')
    candidate, mapping = build_document(documents[0], inventory, plan)
    storage.save(run/'candidate.json', candidate)
    storage.save(run/'mapping.json', mapping)
    files = {}
    for i, relative in enumerate(paths):
        output = run/'candidates'/relative
        output.parent.mkdir(parents=True, exist_ok=True)
        codec.write(candidate, output, encodings[i], runtime)
        files[relative] = output
    metadata, encoding = codec.read(root/'draft_meta_info.json', run/'metadata.before.json', runtime)
    storage.save(run/'metadata.before.json', metadata)
    need(metadata.get('draft_id') == plan['project']['metadata_identity']['draft_id'], 'ROUGHCUT_METADATA_ID_MISMATCH')
    active_doc, _ = codec.read(root/'draft_content.json', run/'root_active.json', runtime)
    storage.save(run/'root_active.json', active_doc)
    if active_doc.get('id') == tid:
        need(integer(metadata.get('tm_duration')), 'ROUGHCUT_METADATA_DURATION_UNSUPPORTED')
        metadata['tm_duration'] = candidate['duration']
        output = run/'candidates/draft_meta_info.json'
        codec.write(metadata, output, encoding, runtime)
        files['draft_meta_info.json'] = output
    material_by_id = material_index(candidate)
    for track in candidate['tracks']:
        for segment in track['segments']:
            if track['type'] != 'text':
                material = material_by_id[segment['material_id']][1]
                path = Path(material['path']).resolve(strict=True)
                need(path.is_file(), 'ROUGHCUT_MEDIA_MISSING')
                references[str(path)] = storage.digest(path)
    references.update({str(Path(v['path']).resolve(strict=True)): v['sha256'] for v in inventory['sources'].values()})
    record = {'kind': 'native_roughcut_copy_v1', 'status': 'PREPARED_COPY_NOT_WRITTEN',
              'plan': str(Path(plan_path).resolve()), 'runtime': str(Path(runtime_path).resolve()),
              'inventory': str(Path(inventory_path).resolve()), 'request': str(Path(request_path).resolve()),
              'root': str(root), 'timeline_files': paths, 'duration_us': candidate['duration'],
              'picture_version': plan['picture_version'], 'native_open_verified': False, 'actual_listening_verified': False}
    storage.save(run/'prepared_scope.json', record)
    for path in [*run.rglob('*.json'), *SCRIPT.parent.glob('*.py')]:
        references[str(path.resolve())] = storage.digest(path)
    binding = storage.object_hash(references)
    env['engine'].require_copy_scope(plan, runtime, root)
    need(storage.scan(root) == baseline, 'ROUGHCUT_CHANGED_DURING_PREPARE')
    tx = storage.stage(root, files, run/'transaction', binding=binding, inputs=references)
    need(tx['before'] == baseline, 'ROUGHCUT_BASELINE_CHANGED_AT_STAGE')
    record['binding'] = binding
    storage.save(run/'prepared.json', record)
    return record


def frozen(run, action):
    run = Path(run).resolve(strict=True)
    env = environment()
    prepared = env['storage'].load(run/'prepared.json')
    need(prepared.get('kind') == 'native_roughcut_copy_v1', 'REVIEWED_ROUGHCUT_PLAN_REQUIRED')
    storage = env['storage']
    tx = storage.load(run/'transaction/transaction.json')
    need(isinstance(tx.get('inputs'), dict) and tx.get('binding') == storage.object_hash(tx['inputs'])
         and prepared.get('binding') == tx['binding'], 'ROUGHCUT_TRANSACTION_BINDING_CHANGED')
    # Recovery uses frozen input copies so changing a creative input cannot make
    # a conditional rollback impossible. Root identity and copy proof still apply.
    originals = {prepared.get(k) for k in ('plan', 'runtime', 'inventory', 'request')}
    if action == 'recover':
        storage.check_external_inputs(dict(tx, inputs={p: h for p, h in tx['inputs'].items() if p not in originals}))
    else:
        storage.check_external_inputs(tx)
    scope_path = run/'prepared_scope.json'
    need(str(scope_path) in tx['inputs'] and storage.digest(scope_path) == tx['inputs'][str(scope_path)]
         and {k: v for k, v in prepared.items() if k != 'binding'} == storage.load(scope_path),
         'ROUGHCUT_PREPARED_SCOPE_CHANGED')
    paths = [run/'frozen_inputs'/f'{k}.json' if action == 'recover' else Path(prepared[k])
             for k in ('plan', 'runtime', 'inventory', 'request')]
    need(all(str(p.resolve()) in tx['inputs'] for p in paths), 'ROUGHCUT_FROZEN_INPUT_MISSING')
    env, plan, runtime, inventory, request, root, proof, references = inputs(*paths, action)
    env['engine'].checked_work_directory(run, root, proof)
    need(tx['root'] == str(root) and tx['binding'] == prepared['binding']
         and tx['root_identity'] == proof['copy_root_identity'], 'ROUGHCUT_TRANSACTION_IDENTITY_CHANGED')
    env['storage'].verify_backups_and_staging(tx, run/'transaction')
    need(all(tx['inputs'].get(p) == sha for p, sha in references.items()), 'ROUGHCUT_INPUT_SET_CHANGED')
    scratch = run/'validation'/uuid4().hex
    scratch.mkdir(parents=True)
    expected_paths = sorted(env['engine'].required_mirrors(root, plan['project']['timeline_id'], runtime, scratch))
    need(bool(expected_paths) and prepared['timeline_files'] == expected_paths, 'ROUGHCUT_MIRROR_SET_CHANGED')
    before = None
    for i, relative in enumerate(expected_paths):
        document, _ = env['codec'].read(storage.inside(run/'transaction', 'backup/'+relative), scratch/f'before_{i}.json', runtime)
        if before is None:
            before = document
        need(document == before, 'ROUGHCUT_BACKUP_MIRRORS_DIFFER')
    candidate, mapping = build_document(before, inventory, plan)
    need(candidate == storage.load(run/'candidate.json') and mapping == storage.load(run/'mapping.json')
         and prepared['duration_us'] == candidate['duration'] and prepared['picture_version'] == plan['picture_version'],
         'ROUGHCUT_REBUILT_CANDIDATE_MISMATCH')
    active_doc = storage.load(run/'root_active.json')
    # root_active.json is already a decoded snapshot, not a current draft read.
    active_target = active_doc.get('id') == plan['project']['timeline_id']
    expected_files = set(expected_paths) | ({'draft_meta_info.json'} if active_target else set())
    need(set(tx['files']) == expected_files, 'ROUGHCUT_TRANSACTION_TARGET_SET_CHANGED')
    for i, relative in enumerate(expected_paths):
        document, _ = env['codec'].read(storage.inside(run/'transaction', 'staged/'+relative), scratch/f'candidate_{i}.json', runtime)
        need(document == candidate, 'ROUGHCUT_STAGED_CANDIDATE_MISMATCH')
    if active_target:
        metadata = storage.load(run/'metadata.before.json')
        original, _ = env['codec'].read(run/'transaction/backup/draft_meta_info.json', scratch/'metadata.before.json', runtime)
        need(metadata == original and metadata.get('draft_id') == plan['project']['metadata_identity']['draft_id'],
             'ROUGHCUT_METADATA_BASELINE_CHANGED')
        metadata['tm_duration'] = candidate['duration']
        staged, _ = env['codec'].read(run/'transaction/staged/draft_meta_info.json', scratch/'metadata.staged.json', runtime)
        need(staged == metadata, 'ROUGHCUT_STAGED_METADATA_MISMATCH')
    return env, plan, runtime, root, run, prepared, tx


def recover(run):
    env, plan, runtime, root, run, prepared, tx = frozen(run, 'recover')
    return env['storage'].rollback(run/'transaction')


def saved_metadata_identity(metadata, project, root):
    """Native Copy receives a fresh metadata UUID on first editor save.

    Stable project/timeline and physical root identities are checked separately;
    this metadata UUID is an editor alias, never permission to change the target.
    """
    value = metadata.get('draft_id')
    if value == project['metadata_identity']['draft_id']:
        return True
    if not isinstance(value, str):
        return False
    try:
        canonical = str(UUID(value))
    except (ValueError, AttributeError):
        return False
    path = metadata.get('draft_fold_path')
    return (canonical.casefold() == value.casefold() and UUID(value).int != 0
            and isinstance(path, str) and ntpath.isabs(path)
            and ntpath.normcase(ntpath.normpath(path)) == ntpath.normcase(str(root))
            and metadata.get('draft_name') == root.name)


def commit(run):
    env, plan, runtime, root, run, prepared, tx = frozen(run, 'commit')
    def guard(phase, number, target):
        env['engine'].require_copy_scope(plan, runtime, root)
    result = env['storage'].commit(run/'transaction', binding=prepared['binding'], fault=guard)
    env['engine'].require_copy_scope(plan, runtime, root)
    return dict(verify(run), retry_noop=result.get('retry_noop', False))


def verify(run, native_saved=False):
    env, plan, runtime, root, run, prepared, tx = frozen(run, 'verify')
    need(tx['status'] == 'COMMITTED', 'ROUGHCUT_VERIFY_REQUIRES_COMMITTED')
    if not native_saved:
        expected = dict(tx['before']); expected.update(tx['files'])
        need(env['storage'].scan(root) == expected, 'ROUGHCUT_SAVED_TREE_MISMATCH')
    scratch = run/('native_saved_readback' if native_saved else 'readback')
    if scratch.exists():
        scratch = scratch/uuid4().hex
    scratch.mkdir(parents=True)
    read_baseline = env['storage'].scan(root)
    expected = env['storage'].load(run/'candidate.json')
    expected_projection = projection(expected)
    for i, relative in enumerate(prepared['timeline_files']):
        actual, _ = env['codec'].read(root/relative, scratch/f'mirror_{i}.json', runtime)
        env['storage'].save(scratch/f'mirror_{i}.json', actual)
        need(projection(actual) == expected_projection, 'ROUGHCUT_NATIVE_SOURCE_TARGET_OR_CONTROL_MISMATCH')
        if not native_saved:
            need(actual == expected, 'ROUGHCUT_EXACT_NATIVE_READBACK_MISMATCH')
    if 'draft_meta_info.json' in tx['files']:
        metadata, _ = env['codec'].read(root/'draft_meta_info.json', scratch/'metadata.json', runtime)
        need(type(metadata.get('tm_duration')) is int and metadata['tm_duration'] == expected['duration']
             and (saved_metadata_identity(metadata, plan['project'], root) if native_saved else
                  metadata.get('draft_id') == plan['project']['metadata_identity']['draft_id']), 'ROUGHCUT_SAVED_METADATA_MISMATCH')
    if native_saved:
        # Saving the edited timeline may refresh its history/cache files, but
        # unrelated native timelines and the timeline registry stay protected.
        prefix = 'Timelines/'+plan['project']['timeline_id']+'/'
        for relative, sha in tx['before'].items():
            if relative.startswith('Timelines/') and not relative.startswith(prefix):
                need((root/relative).is_file() and env['storage'].digest(root/relative) == sha,
                     'ROUGHCUT_UNRELATED_TIMELINE_CHANGED')
    need(env['storage'].scan(root) == read_baseline, 'ROUGHCUT_CHANGED_DURING_READBACK')
    result = {'status': 'NATIVE_SAVED_PROJECTION_PASS' if native_saved else 'BACKGROUND_ROUGHCUT_COPY_READBACK_PASS',
              'duration_us': expected['duration'], 'video_segments': len(next(t for t in expected['tracks'] if t['type']=='video')['segments']),
              'native_editor_open_verified_by_tool': False, 'actual_listening_verified': False, 'picture_version': prepared['picture_version'],
              'readback_directory': str(scratch), 'binding': tx['binding'], 'readback_sha256': env['storage'].digest(scratch/'mirror_0.json'),
              'native_files': [{'path': str(root/p), 'sha256': read_baseline[p]} for p in prepared['timeline_files']]}
    env['storage'].save(scratch/'result.json', result)
    return result


def export_handoff(run, episode, output):
    """Create a v2 handoff from actual saved mirrors; never infer GUI approval."""
    need(type(episode) is int and episode > 0, 'ROUGHCUT_HANDOFF_EPISODE_REQUIRED')
    result = verify(run, native_saved=True)
    run = Path(run).resolve(strict=True)
    env = environment()
    storage = env['storage']
    prepared = storage.load(run/'prepared.json')
    tx = storage.load(run/'transaction/transaction.json')
    need(tx['binding'] == result['binding'] == prepared['binding'] == storage.object_hash(tx['inputs'])
         and {k: v for k, v in prepared.items() if k != 'binding'} == storage.load(run/'prepared_scope.json'),
         'ROUGHCUT_HANDOFF_BINDING_CHANGED')
    plan = storage.load(prepared['plan'])
    inventory = storage.load(prepared['inventory'])
    runtime = storage.load(prepared['runtime'])
    root = Path(prepared['root'])
    proof = env['engine'].require_copy_scope(plan, runtime, root)
    output = env['engine'].checked_work_directory(output, root, proof)
    need(output != PACKAGE and PACKAGE not in output.parents and output not in PACKAGE.parents
         and not output.exists(), 'NEW_EXTERNAL_HANDOFF_DIRECTORY_REQUIRED')
    actual = storage.load(Path(result['readback_directory'])/'mirror_0.json')
    metadata_path = root/'draft_meta_info.json'
    metadata_sha = storage.digest(metadata_path)
    metadata_scratch = run/'handoff_metadata'/uuid4().hex
    metadata_scratch.mkdir(parents=True)
    metadata, _ = env['codec'].read(metadata_path, metadata_scratch/'metadata.json', runtime)
    need(storage.digest(metadata_path) == metadata_sha and type(metadata.get('tm_duration')) is int
         and metadata['tm_duration'] == actual['duration'] and saved_metadata_identity(metadata, plan['project'], root),
         'ROUGHCUT_HANDOFF_METADATA_CHANGED')
    identity_keys = plan['project']['metadata_identity'].keys()
    need(all(key in metadata for key in identity_keys), 'ROUGHCUT_HANDOFF_METADATA_FIELDS_MISSING')
    plan['project']['metadata_identity'] = {key: deepcopy(metadata[key]) for key in identity_keys}
    videos = next(t for t in actual['tracks'] if t['type'] == 'video')['segments']
    native_materials = material_index(actual)
    mapped = deepcopy(storage.load(run/'mapping.json')['segments'])
    for row, segment in zip(mapped, videos):
        need(row['native_segment_id'] == segment['id'], 'ROUGHCUT_HANDOFF_NATIVE_ID_MISMATCH')
        row['source_in_us'], row['source_out_us'] = time_range(segment, 'source_timerange')
        row['target_start_us'], row['target_end_us'] = time_range(segment, 'target_timerange')
        row['native_rounding_delta_us'] = row['target_end_us']-row['target_start_us']-(row['source_out_us']-row['source_in_us'])
        source = inventory['sources'][row['source_id']]
        need(ntpath.normcase(ntpath.normpath(source['path'])) ==
             ntpath.normcase(ntpath.normpath(native_materials[segment['material_id']][1]['path'])), 'ROUGHCUT_HANDOFF_SOURCE_MISMATCH')
        previous = source.setdefault('native_material_id', segment['material_id'])
        need(previous == segment['material_id'], 'ROUGHCUT_HANDOFF_AMBIGUOUS_SOURCE_MATERIAL')
    mode = 'native_us_rounding_v1'
    plan.update(mapping_mode=mode, segments=deepcopy(mapped))
    mapping = {'schema_version': 1, 'status': 'STRUCTURE_PASS', 'mapping_mode': mode, 'for_write': True,
               'pending_questions': [], 'target_timeline_name': plan['target_timeline_name'],
               'segments': mapped, 'duration_us': actual['duration']}
    files = deepcopy(result['native_files'])
    files.append({'path': str(metadata_path), 'sha256': metadata_sha})
    saved = {'kind': 'saved_picture_snapshot', 'status': 'SAVED_READBACK', 'mapping_mode': mode,
             'project_id': plan['project']['id'], 'episode': episode, 'timeline_id': actual['id'],
             'timeline_name': plan['target_timeline_name'], 'picture_version': plan['picture_version'],
             'duration_us': actual['duration'], 'fps': str(Fraction(str(actual['fps']))), 'draft_root': str(root),
             'segments': mapped, 'native_files': files, 'native_readback_source': files[0],
             'review_method': 'All current mirrors decoded after save and checked against frozen source-bound roughcut; GUI and hearing remain separately evidenced.'}
    output.mkdir(parents=True)
    for name, value in (('plan', plan), ('inventory', inventory), ('native_readback', actual)):
        storage.save(output/(name+'.json'), value)
    mapping.update(plan_sha256=storage.digest(output/'plan.json'), inventory_sha256=storage.digest(output/'inventory.json'))
    storage.save(output/'mapping.json', mapping)
    storage.save(output/'saved_picture.json', saved)
    refs = {k: {'path': str(output/(name+'.json')), 'sha256': storage.digest(output/(name+'.json'))}
            for k, name in (('mapping', 'mapping'), ('saved_picture', 'saved_picture'), ('inventory', 'inventory'),
                            ('roughcut_plan', 'plan'), ('native_readback', 'native_readback'))}
    api = runpy.run_path(str(SCRIPT.with_name('sound_handoff.py')), run_name='roughcut_handoff_export')
    handoff = api['build'](mapping, saved, inventory, plan, refs, native_readback=actual)
    for row in files:
        need(storage.digest(row['path']) == row['sha256'], 'ROUGHCUT_CHANGED_DURING_HANDOFF')
    storage.check_external_inputs(tx)
    need(storage.digest(Path(result['readback_directory'])/'mirror_0.json') == result['readback_sha256'],
         'ROUGHCUT_HANDOFF_READBACK_CHANGED')
    env['engine'].require_copy_scope(plan, runtime, root)
    storage.save(output/'handoff.json', handoff)
    return {'status': 'HANDOFF_READY_NOT_MEDIA_APPROVAL', 'output': str(output/'handoff.json'),
            'picture_version': plan['picture_version'], 'duration_us': actual['duration'], 'episode': episode}
