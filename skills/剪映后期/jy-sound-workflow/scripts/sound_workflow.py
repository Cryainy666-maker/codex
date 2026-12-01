"""A fixed, fail-closed front door around the pinned jy-batch-sound compiler.

No editor UI. Evidence identities are checked, not the truth of human claims.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path, PureWindowsPath
import re
import sys
import unicodedata
from urllib.parse import urlsplit
from uuid import uuid4

BASE = Path(__file__).resolve().parents[1]
_EXPECTED_SHA_UNSET = object()


class WorkflowError(RuntimeError):
    pass


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def require(condition, message):
    if not condition:
        raise WorkflowError(message)


KNOWN_LAYOUT_PROFILES = {'jianying_11_7_current4'}


def adaptation_status(runtime):
    """Describe the current version gate without granting write compatibility."""
    if runtime is None:
        return {'status': 'NOT_RUN', 'write_gate': 'read_only_until_runtime_check'}
    profile = runtime.get('native_layout_profile')
    editor = runtime.get('editor_version')
    if not editor and isinstance(runtime.get('editor'), dict):
        editor = runtime['editor'].get('version')
    if profile not in KNOWN_LAYOUT_PROFILES:
        return {'status': 'UNVERIFIED_LAYOUT_PROFILE', 'write_gate': 'read_only',
                'editor_version': editor, 'native_layout_profile': profile}
    return {'status': 'PROFILE_REGISTERED_NATIVE_REOPEN_REQUIRED',
            'write_gate': 'native_probe_required', 'editor_version': editor,
            'native_layout_profile': profile}


def ref(path):
    p = Path(path).resolve(strict=True)
    return {'path': str(p), 'sha256': digest(p)}


def checked_ref(value):
    require(isinstance(value, dict) and value.get('path') and value.get('sha256'), 'REAL_FILE_REFERENCE_REQUIRED')
    p = Path(value['path']).resolve(strict=True)
    require(p.is_file() and digest(p) == value['sha256'], 'REFERENCED_INPUT_CHANGED:' + str(p))
    return p


def remember_audited_input(audit, reference):
    """Retain the first identity seen; never rebind a changed audit input."""
    previous = audit.get(reference['path'])
    require(previous is None or previous == reference,
            'ADOPTION_AUDIT_INPUT_CHANGED:' + reference['path'])
    audit[reference['path']] = deepcopy(reference)


def audited_json(path, audit, *, expected_sha=_EXPECTED_SHA_UNSET):
    """Parse and hash the same bytes, including receipt-linked transactions."""
    # Omission is valid for an unlinked snapshot. An explicitly supplied null,
    # empty/malformed string or non-string must never disable receipt binding.
    if expected_sha is not _EXPECTED_SHA_UNSET:
        require(isinstance(expected_sha, str) and len(expected_sha) == 64
                and all(c in '0123456789abcdefABCDEF' for c in expected_sha),
                'EXPECTED_SHA256_INVALID')
        expected_sha = expected_sha.lower()
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    reference = {'path': str(path), 'sha256': hashlib.sha256(raw).hexdigest()}
    require(expected_sha is _EXPECTED_SHA_UNSET or reference['sha256'] == expected_sha,
            'REFERENCED_INPUT_CHANGED:' + str(path))
    remember_audited_input(audit, reference)
    return json.loads(raw.decode('utf-8-sig'))


def check_audited_inputs(audit):
    for path in sorted(audit):
        checked_ref(audit[path])


def package_integrity():
    manifest_path = BASE / 'manifest.json'
    m = load(manifest_path)
    require(m.get('name') == 'jy-sound-workflow' and m.get('schema_version') == 1, 'SKILL_MANIFEST_INVALID')
    known = m.get('files_sha256', {})
    actual = {p.relative_to(BASE).as_posix() for p in BASE.rglob('*')
              if p.is_file() and '__pycache__' not in p.parts and p != manifest_path and p.suffix != '.pyc'
              and p.relative_to(BASE).parts[:3] != ('runtime', 'jy-batch-sound', 'state')}
    require(actual == set(known), 'SKILL_FILE_SET_CHANGED')
    for relative, expected in known.items():
        require(digest(BASE / relative) == expected, 'SKILL_FILE_CHANGED:' + relative)
    return m


BUNDLE_ROOT = BASE.resolve()


def bundle_file(value, root=BUNDLE_ROOT):
    require(isinstance(value, str) and value.strip(), 'BUNDLE_PATH_REQUIRED')
    relative = Path(value)
    windows = PureWindowsPath(value)
    require(not relative.is_absolute() and not windows.is_absolute() and not windows.drive
            and '..' not in relative.parts and '..' not in windows.parts, 'BUNDLE_PATH_ESCAPE')
    root = Path(root).resolve(strict=True)
    target = (root / relative).resolve(strict=True)
    require(root in target.parents and target.is_file(), 'BUNDLE_PATH_ESCAPE')
    return target


def bundle_ref(value):
    require(isinstance(value, dict), 'BUNDLE_REFERENCE_REQUIRED')
    expected = value.get('sha256')
    require(isinstance(expected, str) and len(expected) == 64
            and all(c in '0123456789abcdefABCDEF' for c in expected), 'BUNDLE_SHA_INVALID')
    path = bundle_file(value.get('path'))
    require(digest(path) == expected.lower(), 'BUNDLE_REFERENCE_CHANGED:' + str(path))
    return path


def environment(*, current_rules=True, runtime_path=None):
    manifest = package_integrity()
    config = load(BASE / 'references' / 'compatibility.json')
    core_ref = config['compiler_manifest']
    core_manifest_path = bundle_ref(core_ref)
    core = load(core_manifest_path)
    root = core_manifest_path.parent
    for name, expected in core['files_sha256'].items():
        require(digest(bundle_file(name, root)) == expected, 'COMPILER_FILE_CHANGED:' + name)
    require({p.relative_to(root).as_posix() for p in root.rglob('*.py') if '__pycache__' not in p.parts}
            == {p for p in core['files_sha256'] if p.endswith('.py')}, 'COMPILER_CODE_SET_CHANGED')
    sources = []
    if current_rules:
        cat = load(bundle_ref(config['catalog']))
        for rid, expected in config['compatible_rules'].items():
            rows = [r for r in cat['entries'] if r.get('id') == rid]
            require(len(rows) == 1 and rows[0].get('status') == 'active', 'CANONICAL_RULE_NOT_ACTIVE:' + rid)
            p = bundle_file(rows[0]['path'])
            require(p == bundle_ref(expected), 'CANONICAL_RULE_IDENTITY_CHANGED:' + rid)
            sources.append({'id': rid, **ref(p)})
    require(not any(k == 'jybatch' or k.startswith('jybatch.') for k in sys.modules)
            or Path(sys.modules['jybatch'].__file__).resolve().parent.parent == root,
            'ANOTHER_COMPILER_ALREADY_IMPORTED')
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from jybatch import engine, codec, native, storage, rhythm, assets
    if runtime_path is not None:
        runtime = load(runtime_path)
        for name in ('ffmpeg', 'ffprobe'):
            assets.executable(runtime, name)
        if runtime.get('native_codec'):
            c = runtime['native_codec']
            checked_ref({'path': c['helper'], 'sha256': c['helper_sha256']})
            checked_ref({'path': str(Path(c['install_dir']) / 'videoeditor.dll'), 'sha256': c['dll_sha256']})
    return dict(manifest=manifest, config=config, core=core, root=root, engine=engine,
                codec=codec, native=native, storage=storage, rhythm=rhythm, sources=sources)


def external_output(output, root):
    output, root = Path(output).resolve(), Path(root).resolve(strict=True)
    require(output != root and root not in output.parents, 'OUTPUT_MUST_STAY_OUTSIDE_DRAFT')
    return output


def picture_contract():
    path = BASE / 'scripts/picture_contract.py'
    namespace = {'__file__': str(path), '__name__': 'fixed_picture_contract'}
    exec(compile(path.read_text(encoding='utf-8-sig'), str(path), 'exec'), namespace)
    return namespace


def picture_inputs(row, ep, episode_index, plan, *, check_native_baseline=True):
    """Bind the saved cut and mapped plan points; never create/edit native files."""
    audit = {}
    def read_reference(value):
        require(isinstance(value, dict) and isinstance(value.get('path'), str)
                and value['path'].strip(), 'PICTURE_FILE_REFERENCE_REQUIRED')
        return audited_json(value['path'], audit, expected_sha=value.get('sha256'))
    handoff = read_reference(row.get('picture_handoff'))
    require(isinstance(handoff, dict), 'PICTURE_HANDOFF_OBJECT_REQUIRED')
    mapping = read_reference(handoff.get('mapping'))
    saved = read_reference(handoff.get('saved_picture'))
    inventory = read_reference(handoff.get('inventory'))
    rough_plan = read_reference(handoff.get('roughcut_plan'))
    native_readback = read_reference(handoff.get('native_readback')) if handoff.get('schema_version') in (2, 3) else None
    fps_report = read_reference(handoff.get('fps_basis')) if handoff.get('schema_version') == 3 else None
    require(all(isinstance(value, dict) for value in (mapping, saved, inventory, rough_plan)),
            'PICTURE_SOURCE_OBJECT_REQUIRED')
    require(mapping.get('inventory_sha256') == handoff['inventory']['sha256'].lower()
            and mapping.get('plan_sha256') == handoff['roughcut_plan']['sha256'].lower(),
            'PICTURE_MAPPING_INPUT_VERSION_MISMATCH')
    contract = picture_contract()
    try:
        if handoff.get('schema_version') == 3:
            require(plan.get('picture_protocol') == contract['NATIVE_V3']
                    and plan.get('fps_basis') == handoff.get('fps_basis')
                    and plan.get('fps_picture_binding') == handoff.get('fps_picture_binding'),
                    'PICTURE_PLAN_FPS_PROTOCOL_MISMATCH')
            rate = contract['fps_evidence'](fps_report, plan['fps_basis'], plan['fps_picture_binding'],
                plan['project']['id'], plan['project']['draft_root'], plan['episodes'])
            require(contract['fps_value'](str(ep.get('fps'))) == rate
                    and ep.get('timeline_name') == handoff['timeline_name']
                    and ep.get('picture_version') == handoff['picture_version'], 'PICTURE_PLAN_FPS_BINDING_MISMATCH')
        else:
            require('picture_protocol' not in plan and 'fps_basis' not in plan,
                    'PICTURE_PLAN_FPS_PROTOCOL_MISMATCH')
        segments = contract['validate'](handoff, mapping, saved, inventory, rough_plan, native_readback, fps_report)
        require(handoff['project_id'] == plan['project']['id']
                and handoff['episode'] == ep['episode'] and handoff['timeline_id'] == ep['timeline_id'],
                'PICTURE_PLAN_TARGET_MISMATCH')
        contract['validate_points'](plan, episode_index, row, handoff, segments)
    except (ValueError, KeyError, TypeError) as exc:
        raise WorkflowError('PICTURE_HANDOFF_INVALID:' + str(exc)) from exc
    root = Path(plan['project']['draft_root']).resolve(strict=True)
    require(Path(handoff['draft_root']).resolve(strict=True) == root, 'PICTURE_DRAFT_ROOT_MISMATCH')
    expected_mirrors = {str((root / name).resolve()) for name in ep['timeline_files']}
    require(expected_mirrors and len(expected_mirrors) == len(ep['timeline_files']), 'PICTURE_MIRROR_SET_INVALID')
    actual_mirrors = set()
    for value in saved['native_files']:
        require(isinstance(value, dict) and isinstance(value.get('path'), str), 'PICTURE_NATIVE_REFERENCE_INVALID')
        native = Path(value['path']).resolve(strict=True)
        require(root in native.parents and str(native) not in actual_mirrors, 'PICTURE_NATIVE_SCOPE_INVALID')
        expected = value.get('sha256')
        require(isinstance(expected, str) and len(expected) == 64
                and all(c in '0123456789abcdefABCDEF' for c in expected), 'PICTURE_NATIVE_SHA_INVALID')
        actual_mirrors.add(str(native))
        if check_native_baseline:
            require(digest(native) == expected.lower(), 'PICTURE_SAVED_VERSION_CHANGED')
    require(actual_mirrors == expected_mirrors, 'PICTURE_NATIVE_MIRROR_SET_MISMATCH')
    # Native files are transaction *targets*, not immutable input guards: sound
    # legitimately changes their bytes. The compiler's full-tree CAS protects
    # them after preparation; immutable handoff files remain guarded inputs.
    check_audited_inputs(audit)
    return {path: value['sha256'] for path, value in audit.items()}


ROUTES = {
    'roughcut': {'module': 'jy-reference-roughcut-subtitles',
                 'next': '粗剪、字幕与误对旁白口型评估，声音制作按本次授权接续。'},
    'subtitles': {'module': 'subtitle_workflow.py', 'next': '走 references/subtitle-117.md 的字幕入口。'},
    'full_finecut': {'module': 'jy-sound-workflow',
                     'next': '粗剪后做二次节奏复查及剪口质检，锁画后接本次已授权的声音操作。'},
    'bgm_candidates': {'module': 'jy-sound-workflow',
                       'next': '指定剪映站内库就直接在站内选，不扫描本地库。选用本地来源时才核本地索引。'
                               '未指定且项目无已定来源时用 Artlist。完整候选按情绪整理并排重。'},
    'sound_finecut': {'module': 'jy-sound-workflow',
                      'next': '涉及新选或更换 BGM 的声音制作按统一入口处理。音乐与音效各按指定来源选择。'
                              '现行批量编译仅支持 Artlist 和本地音源，站内原生引用另走已核验的入口。'},
    'sfx_only': {'module': 'jy-sound-workflow',
                 'next': '走 references/unified-entry.md 的局部声音入口。只按指定来源加音效。'
                         '指定剪映站内音效库就直接站内选，不扫描本地库，不重新选 BGM。'},
    'audio_gain_only': {'module': 'jy-sound-workflow',
                        'next': '走 references/unified-entry.md 的局部声音入口。定位已有片段，只改指定音量。'
                                '不查曲库，不重新选曲。'},
}


def route(stage=None):
    """Read-free intake: attachments and old task state never choose the job."""
    require(stage is None or stage in ROUTES, 'USER_STAGE_INVALID')
    return {'status': 'ASK_USER_STAGE' if stage is None else 'STAGE_SELECTED_NOT_WRITE_AUTHORIZATION',
            'question': '这次要粗剪、补字幕、做完整精剪，还是处理音乐或音效？' if stage is None else None,
            'stage': stage, 'options': deepcopy(ROUTES if stage is None else ROUTES[stage]),
            'candidate_before_sound_finecut': stage in {None, 'bgm_candidates', 'sound_finecut'},
            'writes_draft': False}


TIMEBASES = ('source', 'planned', 'estimated', 'locked_edit')
SUPPORTED_CANDIDATE_SCHEMAS = (1,)
_EPSILON = 1e-6


def present_text(value):
    return isinstance(value, str) and bool(value.strip())


def finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def track_duration_seconds(track):
    """Numeric duration from duration_s or a parseable m:ss / seconds string."""
    if 'duration_s' in track:
        value = track['duration_s']
        return value if finite_number(value) and value > 0 else None
    text = track.get('duration')
    if present_text(text):
        text = text.strip()
        pieces = text.split(':')
        if len(pieces) == 2 and all(piece.isdigit() for piece in pieces):
            return int(pieces[0]) * 60 + int(pieces[1])
        try:
            seconds = float(text)
        except ValueError:
            return None
        return seconds if math.isfinite(seconds) and seconds > 0 else None
    return None


def candidate_timeline(region, label):
    """Return checked numeric (start, end), or None for an explicit unknown duration.

    Every timebase pair actually present is checked, not only the active one, so a
    reversed value cannot be parked in an inactive timebase. A missing key never
    becomes null: both ends of a generic or timebase pair must be present, both null
    together or finite numbers together, and the active pair must agree with an
    unlabelled start_s/end_s instead of being mixed.
    """
    timebase = region.get('timebase')
    require(timebase in TIMEBASES, 'BGM_REGION_TIMEBASE_INVALID:' + label)
    for name in TIMEBASES:
        start_key, end_key = name + '_start_s', name + '_end_s'
        if start_key not in region and end_key not in region:
            continue
        require(start_key in region and end_key in region,
                'BGM_REGION_TIMELINE_INCOMPLETE:' + label)
        start, end = region[start_key], region[end_key]
        require((start is None) == (end is None), 'BGM_REGION_TIMELINE_INVALID:' + label)
        if start is not None:
            require(finite_number(start) and finite_number(end) and start >= 0 and end > start,
                    'BGM_REGION_TIMELINE_INVALID:' + label)
    generic_present = ('start_s' in region, 'end_s' in region)
    if any(generic_present):
        require(all(generic_present), 'BGM_REGION_TIMELINE_INCOMPLETE:' + label)
        require((region['start_s'] is None) == (region['end_s'] is None),
                'BGM_REGION_TIMELINE_INVALID:' + label)
        if region['start_s'] is not None:
            require(finite_number(region['start_s']) and finite_number(region['end_s'])
                    and region['start_s'] >= 0 and region['end_s'] > region['start_s'],
                    'BGM_REGION_TIMELINE_INVALID:' + label)
    active_start, active_end = timebase + '_start_s', timebase + '_end_s'
    active_present = active_start in region
    labelled = active_present
    if labelled:
        start, end = region[active_start], region[active_end]
    elif all(generic_present):
        start, end = region['start_s'], region['end_s']
    else:
        raise WorkflowError('BGM_REGION_TIMELINE_MISSING:' + label)
    if labelled and all(generic_present):
        if start is None or region['start_s'] is None:
            require(start is None and region['start_s'] is None,
                    'BGM_REGION_TIMEBASE_MIXED:' + label)
        else:
            require(start == region['start_s'] and end == region['end_s'],
                    'BGM_REGION_TIMEBASE_MIXED:' + label)
    if start is None and end is None:
        return None
    require(finite_number(start) and finite_number(end), 'BGM_REGION_TIMELINE_INVALID:' + label)
    require(start >= 0 and end > start, 'BGM_REGION_TIMELINE_INVALID:' + label)
    return start, end


def candidate_parts(region, label, covered):
    """Optional part list: paired edges, inside the region, contiguous when numeric.

    A known-duration region must carry fully numeric parts inside its own
    absolute time range; a partially-null or out-of-range part is a data error,
    not a legal unknown duration.
    """
    parts = region.get('parts')
    if parts is None:
        return
    require(isinstance(parts, list) and parts and all(isinstance(part, dict) for part in parts),
            'BGM_REGION_PARTS_INVALID:' + label)
    for part in parts:
        require(present_text(part.get('segment_id')) and part['segment_id'] in covered,
                'BGM_REGION_PARTS_INVALID:' + label)
        require('episode_id' not in part or part['episode_id'] == region['episode_id'],
                'BGM_REGION_PARTS_INVALID:' + label)
        require(part.get('kind') in (None, 'music', 'blank', 'silence'), 'BGM_REGION_PARTS_INVALID:' + label)
        require(('start_s' in part) == ('end_s' in part), 'BGM_REGION_PARTS_INVALID:' + label)
        if 'start_s' in part:
            start, end = part['start_s'], part['end_s']
            require((start is None) == (end is None), 'BGM_REGION_PARTS_INVALID:' + label)
            if start is not None:
                require(finite_number(start) and finite_number(end) and start >= 0 and end > start,
                        'BGM_REGION_PARTS_INVALID:' + label)
    span = candidate_timeline(region, label)
    if span is None:
        return
    starts = [part.get('start_s') for part in parts]
    ends = [part.get('end_s') for part in parts]
    require(all(finite_number(value) for value in starts + ends), 'BGM_REGION_PARTS_INVALID:' + label)
    require(all(span[0] <= start and end <= span[1] for start, end in zip(starts, ends)),
            'BGM_REGION_PARTS_INVALID:' + label)
    require(abs(starts[0] - span[0]) <= _EPSILON and abs(ends[-1] - span[1]) <= _EPSILON,
            'BGM_REGION_PARTS_INVALID:' + label)
    for previous, current in zip(ends, starts[1:]):
        require(abs(current - previous) <= _EPSILON, 'BGM_REGION_PARTS_INVALID:' + label)


def pool_track_ids(pool):
    return [member.get('track_id') if isinstance(member, dict) else member
            for member in pool.get('members', [])]


def user_library():
    # Import only the standalone catalog helper; preflight never loads the compiler.
    runtime = str(BASE / 'runtime/jy-batch-sound/v1')
    if runtime not in sys.path:
        sys.path.insert(0, runtime)
    from jybatch import user_library as library
    return library


def candidate_bgm_policy(package):
    """Check the current batch contract, not the truth of page or consent claims."""
    contract = package.get('requirements', {})
    require(isinstance(contract, dict), 'BGM_REQUIREMENTS_INVALID')
    source_policy = contract.get('source_policy', 'artlist')
    require(source_policy in ('artlist', 'user_library'), 'BGM_SOURCE_POLICY_INVALID')
    local = source_policy == 'user_library'
    platforms = {'user_library': 10} if local else {'Artlist': 10}
    local_index = None
    if local:
        try:
            _, local_index, _ = user_library().load_binding(contract.get('user_library_binding'))
        except (ValueError, OSError) as error:
            raise WorkflowError(str(error)) from error
    target = contract.get('target_per_pool', 10)
    quotas = contract.get('platform_targets', platforms)
    require(type(target) is int and target == 10 and isinstance(quotas, dict)
            and set(quotas) == set(platforms)
            and all(type(n) is int and n == 10 for n in quotas.values())
            and sum(quotas.values()) == target, 'BGM_REQUIREMENTS_QUOTA_INVALID')
    requested = package.get('requested_candidates_per_emotion', target)
    require(type(requested) is int and requested == target,
            'BGM_REQUESTED_COUNT_CONTRACT_MISMATCH')
    require(contract.get('global_work_duplicates_allowed', False) is False,
            'BGM_GLOBAL_DUPLICATES_FORBIDDEN')

    def normalized(value):
        return ' '.join(unicodedata.normalize('NFKC', value).casefold().split())

    providers, seen = {}, set()
    for track in package['tracks']:
        tid = track['track_id']
        declared = [track[key] for key in ('platform', 'provider', 'source_library')
                    if present_text(track.get(key))]
        require(declared and all(value in platforms for value in declared)
                and len(set(declared)) == 1, 'BGM_OFFICIAL_PROVIDER_REQUIRED:' + tid)
        provider = declared[0]
        if local:
            try:
                row = user_library().check_track(track, local_index)
            except (ValueError, OSError) as error:
                raise WorkflowError(str(error)) from error
            identity = row['work_identity']
        else:
            links = [track[key] for key in ('url', 'web_url', 'source_url')
                     if present_text(track.get(key))]
            require(links, 'BGM_OFFICIAL_TRACK_URL_REQUIRED:' + tid)
            identities = set()
            for link in links:
                try:
                    url = urlsplit(link)
                    valid = url.scheme == 'https' and not url.username and not url.password
                    match = re.fullmatch(r'/royalty-free-music/song/[^/]+/(\d+)/?', url.path)
                    valid = valid and url.hostname in ('artlist.io', 'www.artlist.io') and bool(match)
                    identity = match[1] if match else None
                    valid = valid and url.port in (None, 443)
                except ValueError:
                    valid = False
                require(valid, 'BGM_OFFICIAL_TRACK_URL_REQUIRED:' + tid)
                identities.add(identity)
            require(len(identities) == 1, 'BGM_TRACK_URL_IDENTITY_MISMATCH:' + tid)
            identity = next(iter(identities))
            require(all(str(track[key]) == identity for key in ('source_id', 'original_platform_id')
                        if track.get(key) is not None), 'BGM_TRACK_URL_IDENTITY_MISMATCH:' + tid)
        # Author is part of the key: unrelated works can share a title.
        title = normalized(track['title'])
        version = (r'(?:main|instrumental|vocal|stripped|no ?backing ?vocals|'
                   r'full ?length|full ?mix|radio ?edit|\d+\s*(?:sec(?:onds?)?|s))'
                   r'(?: (?:version|mix|edit))?')
        suffix = r'(?:\s*\(\s*' + version + r'\s*\)|\s*\[\s*' + version + r'\s*\]|\s+[-–—]\s*' + version + r')$'
        while True:
            base_title = re.sub(suffix, '', title).strip()
            if not base_title or base_title == title:
                break
            title = base_title
        keys = {('official', provider, identity), ('work', normalized(track['artist']), title)}
        for key in ('work_identity', 'recording_identity', 'recording_sha256', 'audio_sha256'):
            if present_text(track.get(key)):
                keys.add(('audio_sha256' if key == 'recording_sha256' else key, normalized(track[key])))
        require(not seen.intersection(keys), 'BGM_GLOBAL_WORK_DUPLICATED:' + tid)
        seen.update(keys)
        providers[tid] = provider
    used = set()
    summary = []
    for pool in package['pools']:
        pid = pool['pool_id']
        require(pool.get('target', pool.get('candidate_target', pool.get('requested_count'))) == target,
                'BGM_POOL_TARGET_MISMATCH_REQUESTED:' + pid)
        pool_quotas = pool.get('platform_targets', quotas)
        require(isinstance(pool_quotas, dict) and pool_quotas == quotas
                and all(type(n) is int for n in pool_quotas.values()),
                'BGM_POOL_PLATFORM_TARGET_MISMATCH:' + pid)
        ids = pool_track_ids(pool)
        require(not used.intersection(ids), 'BGM_GLOBAL_POOL_TRACK_REUSED:' + pid)
        used.update(ids)
        counts = {provider: sum(providers[tid] == provider for tid in ids) for provider in platforms}
        require(all(counts[p] <= quotas[p] for p in platforms), 'BGM_POOL_PLATFORM_QUOTA_EXCEEDED:' + pid)
        gaps = {p: quotas[p] - counts[p] for p in platforms}
        if any(gaps.values()):
            require(pool.get('platform_shortfalls') == gaps, 'BGM_POOL_PLATFORM_SHORTFALL_REQUIRED:' + pid)
            statuses = pool.get('platform_search_status', {})
            require(isinstance(statuses, dict) and all(statuses.get(p) in
                    ('queried', 'no_results', 'blocked', 'not_queried') for p in platforms if gaps[p]),
                    'BGM_POOL_PLATFORM_SEARCH_STATUS_REQUIRED:' + pid)
        summary.append({'pool_id': pid, 'platform_counts': counts, 'platform_shortfalls': gaps})
    require(used == set(providers), 'BGM_UNPOOLED_TRACKS')
    return summary


def candidate_package_check(package, bindings):
    """Reject a structurally incomplete candidate research package.

    Checks per-cue analysis/source links, per-region timeline and primary/backup
    pool relations, track metadata and pool shortfalls. Every present timebase
    pair and all numeric parts are checked; fully unknown intervals need explicit
    null pairs plus entry/exit triggers and are treated as unknown-duration
    (NOT_APPLICABLE_UNKNOWN_DURATION semantics), not as zero-length passes.
    Identity/structure only: not musical quality, actual listening, exact
    creative seconds or user consent truth.
    """
    require(type(package.get('schema_version')) is int
            and package['schema_version'] in SUPPORTED_CANDIDATE_SCHEMAS,
            'BGM_CANDIDATE_SCHEMA_VERSION_UNSUPPORTED')
    tracks, pools = package['tracks'], package['pools']
    ids = [track.get('track_id') for track in tracks]
    require(all(present_text(value) for value in ids) and len(set(ids)) == len(ids),
            'BGM_CANDIDATE_TRACK_IDS_INVALID')
    by_track = {track['track_id']: track for track in tracks}
    for track in tracks:
        label = track['track_id']
        require(present_text(track.get('title')) and present_text(track.get('artist'))
                and any(present_text(track.get(key)) for key in ('platform', 'source_library', 'provider', 'library_url'))
                and ((isinstance(track.get('visible_tags'), list)
                      and any(present_text(tag) for tag in track['visible_tags']))
                     or present_text(track.get('styles')) or present_text(track.get('moods'))
                     or (isinstance(track.get('moods'), list) and any(present_text(t) for t in track['moods']))),
                'BGM_CANDIDATE_TRACK_METADATA_INCOMPLETE:' + label)
        duration = track_duration_seconds(track)
        pending_duration = ('duration_s' in track and track['duration_s'] is None
                            and present_text(track.get('duration_status')))
        require(duration is not None or pending_duration,
                'BGM_CANDIDATE_TRACK_DURATION_MISSING:' + label)
        require(any(present_text(track.get(key)) for key in ('license_status', 'usage_status', 'usage_qualification'))
                and (present_text(track.get('actual_listening_status'))
                     or present_text(track.get('audition_status'))),
                'BGM_CANDIDATE_TRACK_USAGE_OR_AUDITION_MISSING:' + label)
    requested = package.get('requested_candidates_per_emotion')
    if requested is not None:
        require(type(requested) is int and requested > 0, 'BGM_CANDIDATE_REQUESTED_COUNT_INVALID')
    members, pooled = {}, set()
    for pool in pools:
        pid = pool.get('pool_id')
        require(present_text(pid) and pid not in members, 'BGM_POOL_ID_INVALID')
        require(present_text(pool.get('name')), 'BGM_POOL_METADATA_INCOMPLETE:' + pid)
        pool_members = pool.get('members')
        require(isinstance(pool_members, list) and pool_members
                and all(isinstance(member, (dict, str)) for member in pool_members), 'BGM_POOL_MEMBERS_INVALID')
        mids = pool_track_ids(pool)
        require(all(isinstance(value, str) and value in by_track for value in mids)
                and len(mids) == len(set(mids)), 'BGM_POOL_TRACK_MISSING_OR_DUPLICATED')
        target = next((pool[key] for key in ('target', 'candidate_target', 'requested_count') if key in pool), None)
        require(type(target) is int and target > 0, 'BGM_POOL_TARGET_INVALID:' + pid)
        require(requested is None or target == requested, 'BGM_POOL_TARGET_MISMATCH_REQUESTED:' + pid)
        shortfall = pool.get('shortfall')
        require(type(shortfall) is int and shortfall >= 0, 'BGM_POOL_SHORTFALL_INVALID:' + pid)
        missing = max(0, target - len(mids))
        require(shortfall == missing, 'BGM_POOL_SHORTFALL_MISMATCH:' + pid)
        require(not missing or any(present_text(pool.get(key))
                                   for key in ('basis', 'shortfall_reason', 'gap_reason')),
                'BGM_POOL_SHORTFALL_UNDOCUMENTED:' + pid)
        members[pid] = set(mids)
        pooled.update(mids)
    sources = package.get('sources')
    require(isinstance(sources, list) and sources and all(isinstance(source, dict) for source in sources),
            'BGM_CANDIDATE_SOURCES_INVALID')
    for source in sources:
        require(any(present_text(source.get(key)) for key in ('path', 'url', 'source', 'id')),
                'BGM_CANDIDATE_SOURCE_WITHOUT_LOCATION')
        if 'sha256' in source:
            require(isinstance(source['sha256'], str) and len(source['sha256']) == 64
                    and all(c in '0123456789abcdefABCDEF' for c in source['sha256']),
                    'BGM_CANDIDATE_SOURCE_SHA_INVALID')
    require(isinstance(package.get('limitations'), list) and package['limitations']
            and all(present_text(item) for item in package['limitations']),
            'BGM_CANDIDATE_LIMITATIONS_MISSING')
    by_region, episode_regions = {}, {}
    for region in package['music_regions']:
        rid = region.get('region_id')
        require(present_text(rid) and rid not in by_region, 'BGM_REGION_ID_INVALID')
        by_region[rid] = region
        episode = region.get('episode_id')
        require(present_text(episode), 'BGM_REGION_EPISODE_INVALID:' + rid)
        episode_regions.setdefault(episode, []).append(region)
        require(region.get('kind') in ('music', 'blank', 'silence'), 'BGM_REGION_KIND_INVALID:' + rid)
        pid = region.get('pool_id')
        require(present_text(pid) and pid in members, 'BGM_REGION_POOL_INVALID:' + rid)
        require(present_text(region.get('audition_status')) or present_text(region.get('listening_status')),
                'BGM_REGION_AUDITION_STATUS_MISSING:' + rid)
        covered = region.get('covered_segment_ids')
        require(isinstance(covered, list) and covered and all(present_text(segment) for segment in covered)
                and len(set(covered)) == len(covered), 'BGM_REGION_SEGMENT_COVERAGE_INVALID:' + rid)
        if region['kind'] == 'music':
            primary, backup = region.get('primary_track_id'), region.get('backup_track_id')
            require(present_text(primary) and primary in by_track, 'BGM_REGION_TRACKS_INVALID:' + rid)
            require(primary in members[pid], 'BGM_REGION_TRACK_OUTSIDE_POOL:' + rid)
            require(track_duration_seconds(by_track[primary]) is not None,
                    'BGM_REGION_PRIMARY_TRACK_DURATION_MISSING:' + rid)
            if backup is None:
                require(any(present_text(region.get(key))
                            for key in ('gap_reason', 'limitation', 'shortfall_reason')),
                        'BGM_REGION_TRACKS_INVALID:' + rid)
            else:
                require(present_text(backup) and backup in by_track and backup != primary,
                        'BGM_REGION_TRACKS_INVALID:' + rid)
                require(backup in members[pid], 'BGM_REGION_TRACK_OUTSIDE_POOL:' + rid)
        else:
            for role in ('primary_track_id', 'backup_track_id'):
                value = region.get(role)
                if value is not None:
                    require(present_text(value) and value in by_track and value in members[pid],
                            'BGM_REGION_TRACKS_INVALID:' + rid)
        candidate_parts(region, rid, covered)
    cue_segments = {}
    for cue in package['emotion_cues']:
        episode = cue.get('episode_id')
        require(present_text(episode), 'BGM_CUE_ANALYSIS_INCOMPLETE')
        segment = cue.get('segment_id')
        require(present_text(segment), 'BGM_CUE_ANALYSIS_INCOMPLETE')
        require(segment not in cue_segments.setdefault(episode, {}), 'BGM_CUE_SEGMENT_DUPLICATED:' + segment)
        cue_segments[episode][segment] = cue
        require(present_text(cue.get('event')) and present_text(cue.get('perspective'))
                and (present_text(cue.get('music_judgment')) or present_text(cue.get('music_function'))),
                'BGM_CUE_ANALYSIS_INCOMPLETE:' + segment)
        require(cue.get('timebase') in TIMEBASES, 'BGM_CUE_TIMEBASE_INVALID:' + segment)
        require(present_text(cue.get('evidence_path'))
                and (present_text(cue.get('evidence_method')) or present_text(cue.get('method'))),
                'BGM_CUE_EVIDENCE_MISSING:' + segment)
        cue_pool = cue.get('default_pool_id')
        require(present_text(cue_pool) and cue_pool in members, 'BGM_CUE_POOL_INVALID:' + segment)
        references = cue.get('region_ids')
        require(isinstance(references, list) and references
                and all(present_text(value) and value in by_region for value in references)
                and len(set(references)) == len(references), 'BGM_CUE_REGION_REFERENCE_INVALID:' + segment)
        require(all(by_region[rid]['episode_id'] == episode
                    and segment in by_region[rid]['covered_segment_ids'] for rid in references),
                'BGM_CUE_REGION_REFERENCE_INVALID:' + segment)
    require(all(b['candidate_episode_id'] in cue_segments
                and b['candidate_episode_id'] in episode_regions for b in bindings),
            'BGM_CANDIDATE_EPISODE_MISSING')
    for episode in set(cue_segments) | set(episode_regions):
        cued = set(cue_segments.get(episode, {}))
        covered = set()
        for region in episode_regions.get(episode, []):
            covered.update(region['covered_segment_ids'])
        require(covered == cued, 'BGM_REGION_SEGMENT_COVERAGE_MISMATCH:' + episode)
        for region in episode_regions.get(episode, []):
            for segment in region['covered_segment_ids']:
                require(region['region_id'] in cue_segments[episode][segment]['region_ids'],
                        'BGM_CUE_REGION_REFERENCE_INVALID:' + segment)
    spans, interval_groups = {}, {}
    for rid, region in by_region.items():
        span = candidate_timeline(region, rid)
        spans[rid] = span
        if span is None:
            require(present_text(region.get('entry_trigger')) and present_text(region.get('exit_trigger')),
                    'BGM_REGION_UNKNOWN_TIMELINE_MISSING:' + rid)
            continue
        interval_groups.setdefault((region['episode_id'], region['timebase']), []).append((span[0], span[1], rid))
        track = by_track.get(region.get('primary_track_id'))
        duration = track_duration_seconds(track) if track is not None else None
        if region['kind'] == 'music' and duration is not None:
            require(duration + _EPSILON >= span[1] - span[0],
                    'BGM_REGION_TRACK_TOO_SHORT:' + rid)
    # A group with any declared unknown duration does not assert numeric
    # continuity across the unknown part; segment order is checked below.
    unknown_groups = {(by_region[rid]['episode_id'], by_region[rid]['timebase'])
                      for rid in by_region if spans[rid] is None}
    for (episode, timebase), rows in interval_groups.items():
        rows.sort(key=lambda row: (row[0], row[1]))
        for index, (start, _, rid) in enumerate(rows[1:], 1):
            previous_end = rows[index - 1][1]
            require(start + _EPSILON >= previous_end, 'BGM_REGION_TIMELINE_OVERLAP:' + rid)
            require(start <= previous_end + _EPSILON or (episode, timebase) in unknown_groups
                    or present_text(by_region[rid].get('gap_reason')),
                    'BGM_REGION_TIMELINE_GAP:' + rid)
    # The package array is the declared timeline order: within one episode/timebase
    # each later region must not start at an earlier segment. A boundary segment
    # may legitimately be shared by two adjacent regions when the music changes
    # inside that segment, so only the first covered segment is compared.
    segment_groups = {}
    for rid, region in by_region.items():
        segment_groups.setdefault((region['episode_id'], region['timebase']), []).append(region)
    for (episode, timebase), entries in segment_groups.items():
        order = {segment: index for index, segment in enumerate(cue_segments.get(episode, {}))}
        previous = -1
        for entry in entries:
            first = min(order[segment] for segment in entry['covered_segment_ids'])
            require(first >= previous, 'BGM_REGION_SEGMENT_ORDER_INVALID:' + entry['region_id'])
            previous = first
    candidate_bgm_policy(package)
    return pooled


SELECTION_MODES = {'user_selected', 'assistant_authorized'}


def candidate_pooled_ids(package):
    result = set()
    pools = package.get('pools')
    for pool in pools if isinstance(pools, list) else []:
        if not isinstance(pool, dict):
            continue
        members = pool.get('members')
        for member in members if isinstance(members, list) else []:
            tid = member.get('track_id') if isinstance(member, dict) else member
            if present_text(tid):
                result.add(tid)
    return result


def bind_candidate_sources(package, audit):
    """Freeze local research sources; URL/ID-only records stay registration entries."""
    contract = package.get('requirements', {})
    if contract.get('source_policy') == 'user_library':
        try:
            _, index, pinned = user_library().load_binding(contract.get('user_library_binding'))
            for track in package['tracks']:
                user_library().check_track(track, index, pinned)
        except (ValueError, OSError) as error:
            raise WorkflowError(str(error)) from error
        for path, sha in pinned.items():
            remember_audited_input(audit, {'path': path, 'sha256': sha})
    sources = package.get('sources')
    for source in sources if isinstance(sources, list) else []:
        if not isinstance(source, dict) or not present_text(source.get('path')):
            continue
        expected_sha = source.get('sha256')
        require(isinstance(expected_sha, str) and len(expected_sha) == 64
                and all(c in '0123456789abcdefABCDEF' for c in expected_sha),
                'BGM_CANDIDATE_SOURCE_SHA_INVALID')
        try:
            path = Path(source['path']).resolve(strict=True)
        except OSError as error:
            raise WorkflowError('BGM_CANDIDATE_SOURCE_MISSING:' + str(source['path'])) from error
        require(path.is_file(), 'BGM_CANDIDATE_SOURCE_MISSING:' + str(path))
        actual_sha = digest(path)
        require(actual_sha == expected_sha.lower(), 'BGM_CANDIDATE_SOURCE_CHANGED:' + str(path))
        remember_audited_input(audit, {'path': str(path), 'sha256': actual_sha})


def checked_selection(selection, audit, *, project_id=None):
    """Validate the selection record and freeze its direct evidence bytes."""
    require(isinstance(selection, dict) and selection.get('kind') == 'bgm_selection'
            and isinstance(selection.get('mode'), str) and selection['mode'] in SELECTION_MODES
            and (project_id is None or selection.get('project_id') == project_id),
            'BGM_SELECTION_REQUIRED')
    evidence = selection.get('evidence')
    require(isinstance(evidence, dict) and isinstance(evidence.get('path'), str)
            and evidence['path'].strip(), 'BGM_SELECTION_EVIDENCE_REQUIRED')
    expected_sha = evidence.get('sha256')
    require(isinstance(expected_sha, str) and len(expected_sha) == 64
            and all(c in '0123456789abcdefABCDEF' for c in expected_sha), 'EXPECTED_SHA256_INVALID')
    try:
        path = Path(evidence['path']).resolve(strict=True)
    except OSError as error:
        raise WorkflowError('BGM_SELECTION_EVIDENCE_MISSING:' + str(evidence['path'])) from error
    raw = path.read_bytes(); actual_sha = hashlib.sha256(raw).hexdigest()
    require(actual_sha == expected_sha.lower(), 'REFERENCED_INPUT_CHANGED:' + str(path))
    require(raw.decode('utf-8-sig').strip(), 'BGM_SELECTION_EVIDENCE_EMPTY')
    remember_audited_input(audit, {'path': str(path), 'sha256': actual_sha})
    return selection.get('episodes')


def user_library_plan_inputs(package, choices, plan, audit):
    """Connect selected local recordings to new BGM cue assets, preserving proved reuse."""
    if package.get('requirements', {}).get('source_policy') != 'user_library':
        return
    tracks = {track['track_id']: track for track in package['tracks']}
    selected = {choice['episode']: {tracks[tid]['recording_sha256'] for tid in choice['track_ids']}
                for choice in choices}
    assets = {asset['id']: asset for asset in plan.get('assets', [])}
    for episode in plan['episodes']:
        for cue in episode.get('cues', []):
            if str(cue.get('role', cue.get('kind', ''))).upper() != 'BGM':
                continue
            asset = assets.get(cue.get('asset_id'), {})
            if cue.get('selection_action') in {'gain_only', 'fade_only', 'approved_continuation'}:
                reference = cue.get('selection_reference')
                require(isinstance(reference, dict) and present_text(reference.get('path')),
                        'BGM_EXISTING_SELECTION_REUSE_UNVERIFIED')
                old = audited_json(reference['path'], audit, expected_sha=reference.get('sha256'))
                require(old.get('kind') == 'existing_bgm_selection'
                        and old.get('project_id') == plan['project']['id']
                        and old.get('recording_sha256') == asset.get('sha256')
                        and old.get('selected_by') in {'user', 'assistant'}
                        and all(present_text(old.get(k)) for k in ('source_reference', 'story_function'))
                        and present_text(cue.get('selection_reuse_reason')),
                        'BGM_EXISTING_SELECTION_REUSE_UNVERIFIED')
                continue
            require(asset.get('sha256') in selected.get(episode['episode'], set()),
                    'BGM_USER_LIBRARY_PLAN_RECORDING_NOT_SELECTED')


def candidate_metrics(package):
    """Read-only summary for the preflight report; tolerate malformed research data."""
    def rows(value):
        return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []
    pools = []
    for pool in rows(package.get('pools')):
        members = pool.get('members')
        member_ids = [member.get('track_id') if isinstance(member, dict) else member
                      for member in members] if isinstance(members, list) else []
        member_ids = [tid for tid in member_ids if present_text(tid)]
        pools.append({'pool_id': pool.get('pool_id'), 'name': pool.get('name'),
                      'target': pool.get('target'), 'shortfall': pool.get('shortfall'),
                      'members': len(set(member_ids)),
                      'platform_shortfalls': deepcopy(pool.get('platform_shortfalls')),
                      'platform_search_status': deepcopy(pool.get('platform_search_status'))})
    groups = {}
    for region in rows(package.get('music_regions')):
        key = str(region.get('episode_id')) + '/' + str(region.get('timebase'))
        group = groups.setdefault(key, {'known': 0, 'unknown': 0, 'invalid': 0})
        try:
            span = candidate_timeline(region, str(region.get('region_id')))
        except WorkflowError:
            group['invalid'] += 1
        else:
            group['unknown' if span is None else 'known'] += 1
    tracks = rows(package.get('tracks'))
    cues = rows(package.get('emotion_cues'))
    regions = rows(package.get('music_regions'))
    return {'schema_version': package.get('schema_version'), 'project': package.get('project'),
            'tracks': len(tracks), 'pools': pools,
            'emotion_cues': len(cues),
            'music_regions': {'total': len(regions), 'by_episode_timebase': dict(sorted(groups.items()))},
            'sources': len(rows(package.get('sources'))),
            'limitations': len([item for item in package.get('limitations', [])
                                if present_text(item)]) if isinstance(package.get('limitations'), list) else 0}


def preflight(handoff_path, plan_path=None):
    """Read-only candidate preflight: no environment, compiler, draft or write.

    Reports pass/block plus known/unknown interval counts and pool shortfalls so an
    executor can fix a package before prepare. It does not authenticate musical
    quality, listening, authorization truth or project numeric audit.
    """
    audit = {}
    handoff_path = Path(handoff_path).resolve(strict=True)
    h = audited_json(handoff_path, audit)
    require(isinstance(h, dict) and h.get('kind') == 'sound_bgm_handoff'
            and h.get('stage') == 'sound_finecut', 'BGM_HANDOFF_OR_STAGE_INVALID')
    errors = []

    def stage(name, action):
        try:
            return action()
        except (WorkflowError, OSError, KeyError, TypeError) as error:
            errors.append({'stage': name, 'error': str(error)})
            return None

    def read_ref(value):
        require(isinstance(value, dict) and isinstance(value.get('path'), str)
                and value['path'].strip(), 'BGM_FILE_REFERENCE_REQUIRED')
        return audited_json(value['path'], audit, expected_sha=value.get('sha256'))

    package = stage('candidate_package_reference', lambda: read_ref(h.get('candidate_package'))) or {}
    plan = load(plan_path) if plan_path is not None else None
    expected = None
    if plan is not None:
        expected = {ep['episode'] for ep in plan['episodes']}
        stage('plan_binding', lambda: (
            require(h.get('project_id') == plan['project']['id'], 'BGM_WRONG_PROJECT'),
            require(isinstance(h.get('scope_episodes'), list)
                    and set(h['scope_episodes']) == expected, 'BGM_EPISODE_SCOPE_MISMATCH'),
            require(h.get('sound_plan_object_sha256') == picture_contract()['object_sha'](plan),
                    'BGM_SOUND_PLAN_CHANGED')))
    bindings = h.get('episode_bindings')

    def check_bindings():
        require(isinstance(bindings, list) and bindings
                and all(isinstance(b, dict) and type(b.get('episode')) is int
                        and present_text(b.get('candidate_episode_id')) for b in bindings),
                'BGM_EPISODE_BINDINGS_INVALID')
        require(len({b['candidate_episode_id'] for b in bindings}) == len(bindings),
                'BGM_EPISODE_BINDINGS_INVALID')
        if expected is not None:
            require({b['episode'] for b in bindings} == expected, 'BGM_EPISODE_BINDINGS_INVALID')
        return list(bindings)

    valid_bindings = stage('episode_bindings', check_bindings) or []
    pooled = candidate_pooled_ids(package)

    def check_package():
        require(all(isinstance(package.get(key), list) and package[key]
                    and all(isinstance(item, dict) for item in package[key])
                    for key in ('tracks', 'pools', 'emotion_cues', 'music_regions')),
                'BGM_CANDIDATE_PACKAGE_INCOMPLETE')
        return candidate_package_check(package, valid_bindings)

    checked = stage('candidate_package', check_package)
    if checked is not None:
        pooled = set(checked)
    stage('candidate_sources', lambda: bind_candidate_sources(package, audit))

    def check_selection():
        selection = read_ref(h.get('selection'))
        choices = checked_selection(selection, audit,
                                    project_id=plan['project']['id'] if plan is not None
                                    else h.get('project_id'))
        require(isinstance(choices, list) and choices
                and all(isinstance(choice, dict) and type(choice.get('episode')) is int
                        for choice in choices), 'BGM_SELECTION_EPISODE_MISMATCH')
        for choice in choices:
            chosen = choice.get('track_ids')
            require(isinstance(chosen, list) and chosen and len(set(chosen)) == len(chosen)
                    and all(present_text(track_id) and track_id in pooled for track_id in chosen),
                    'BGM_SELECTION_OUTSIDE_CANDIDATES')
        if expected is not None:
            require(len(choices) == len(expected)
                    and {choice['episode'] for choice in choices} == expected,
                    'BGM_SELECTION_EPISODE_MISMATCH')
        return choices

    selected_choices = stage('selection', check_selection)
    if plan is not None and selected_choices is not None:
        stage('user_library_plan', lambda: user_library_plan_inputs(package, selected_choices, plan, audit))
    check_audited_inputs(audit)
    package_ref = h.get('candidate_package')
    return {'status': 'CANDIDATE_PREFLIGHT_PASS' if not errors else 'CANDIDATE_PREFLIGHT_BLOCKED',
            'errors': errors, 'project_id': h.get('project_id'),
            'plan_bound': plan is not None,
            'candidate_package': deepcopy(package_ref) if isinstance(package_ref, dict) else None,
            'candidate_handoff': {'path': str(handoff_path), 'sha256': audit[str(handoff_path)]['sha256']},
            'episode_bindings': valid_bindings,
            'metrics': candidate_metrics(package),
            'writes_draft': False, 'compiler_called': False, 'draft_read': False,
            'actual_listening_verified': False, 'authorization_verified': False,
            'project_numeric_audit_verified': False}


def bgm_inputs(context, plan):
    """Require a real project candidate package before any sound preparation.

    All linked JSON is read/hash bound from identical bytes and joins the existing
    transaction input freeze. This validates identities, not human consent truth
    or that the selected recording sounds good against the picture.
    """
    audit = {}
    def read(value):
        require(isinstance(value, dict) and isinstance(value.get('path'), str)
                and value['path'].strip(), 'BGM_FILE_REFERENCE_REQUIRED')
        result = audited_json(value['path'], audit, expected_sha=value.get('sha256'))
        require(isinstance(result, dict), 'BGM_DOCUMENT_OBJECT_REQUIRED')
        return result
    h = read(context.get('bgm_handoff'))
    require(h.get('kind') == 'sound_bgm_handoff' and h.get('stage') == 'sound_finecut',
            'BGM_HANDOFF_OR_STAGE_INVALID')
    require(h.get('project_id') == plan['project']['id'], 'BGM_WRONG_PROJECT')
    expected = {ep['episode'] for ep in plan['episodes']}
    scope = h.get('scope_episodes')
    require(isinstance(scope, list) and scope and all(type(n) is int for n in scope)
            and len(scope) == len(set(scope)) and set(scope) == expected, 'BGM_EPISODE_SCOPE_MISMATCH')
    require(h.get('sound_plan_object_sha256') == picture_contract()['object_sha'](plan),
            'BGM_SOUND_PLAN_CHANGED')
    package = read(h.get('candidate_package'))
    require(isinstance(h.get('candidate_project_name'), str) and h['candidate_project_name'].strip()
            and package.get('project') == h['candidate_project_name'], 'BGM_CANDIDATE_PROJECT_MISMATCH')
    tracks, pools = package.get('tracks'), package.get('pools')
    cues, regions = package.get('emotion_cues'), package.get('music_regions')
    require(all(isinstance(x, list) and x and all(isinstance(i, dict) for i in x)
                for x in (tracks, pools, cues, regions)), 'BGM_CANDIDATE_PACKAGE_INCOMPLETE')
    bindings = h.get('episode_bindings')
    require(isinstance(bindings, list) and len(bindings) == len(expected)
            and all(isinstance(b, dict) and type(b.get('episode')) is int
                    and isinstance(b.get('candidate_episode_id'), str)
                    and b['candidate_episode_id'].strip() for b in bindings), 'BGM_EPISODE_BINDINGS_INVALID')
    require({b['episode'] for b in bindings} == expected
            and len({b['candidate_episode_id'] for b in bindings}) == len(bindings),
            'BGM_EPISODE_BINDINGS_INVALID')
    for b in bindings:
        require(any(c.get('episode_id') == b['candidate_episode_id'] for c in cues)
                and any(r.get('episode_id') == b['candidate_episode_id'] for r in regions),
                'BGM_CANDIDATE_EPISODE_MISSING')
    pooled = candidate_package_check(package, bindings)
    bind_candidate_sources(package, audit)
    selection = read(h.get('selection'))
    choices = checked_selection(selection, audit, project_id=plan['project']['id'])
    require(isinstance(choices, list) and len(choices) == len(expected)
            and all(isinstance(c, dict) and type(c.get('episode')) is int for c in choices)
            and {c['episode'] for c in choices} == expected, 'BGM_SELECTION_EPISODE_MISMATCH')
    for c in choices:
        chosen = c.get('track_ids')
        require(isinstance(chosen, list) and chosen and all(isinstance(i, str) and i in pooled for i in chosen)
                and len(set(chosen)) == len(chosen), 'BGM_SELECTION_OUTSIDE_CANDIDATES')
    user_library_plan_inputs(package, choices, plan, audit)
    check_audited_inputs(audit)
    return {path: value['sha256'] for path, value in audit.items()}


def context_inputs(context_path, plan, env, action, *, check_native_baseline=True):
    context_path = Path(context_path).resolve(strict=True)
    audit = {}
    context = audited_json(context_path, audit)
    require(isinstance(context, dict), 'WORKFLOW_CONTEXT_REQUIRED')
    require(context.get('kind') == 'sound_workflow_context', 'WORKFLOW_CONTEXT_REQUIRED')
    require(context.get('project_id') == plan['project']['id'], 'CONTEXT_WRONG_PROJECT')
    scope = context.get('scope_episodes', [])
    require(isinstance(scope, list) and all(isinstance(n, int) and not isinstance(n, bool) for n in scope), 'CONTEXT_SCOPE_INVALID')
    require({ep['episode'] for ep in plan['episodes']} <= set(scope), 'CONTEXT_EPISODE_SCOPE_MISMATCH')
    require(action in context.get('authorized_actions', []), 'ACTION_NOT_AUTHORIZED_BY_CONTEXT:' + action)
    sound_scope = plan.get('sound_edit_scope', 'full_sound')
    require(isinstance(sound_scope, str) and sound_scope in {'bgm_only', 'full_sound'}, 'SOUND_EDIT_SCOPE_INVALID')
    require(context.get('sound_edit_scope', 'full_sound') == sound_scope, 'CONTEXT_SOUND_EDIT_SCOPE_MISMATCH')
    if sound_scope == 'bgm_only':
        require(plan.get('sound_edit_scope_source') == context.get('user_request'), 'SOUND_EDIT_SCOPE_USER_REQUEST_MISMATCH')
    user = checked_ref(context.get('user_request'))
    require(user.read_text(encoding='utf-8-sig').strip(), 'USER_REQUEST_EMPTY')
    scene_reference = context.get('scene_review')
    require(isinstance(scene_reference, dict) and isinstance(scene_reference.get('path'), str),
            'REAL_FILE_REFERENCE_REQUIRED')
    scene_path = Path(scene_reference['path']).resolve(strict=True)
    scene = audited_json(scene_path, audit, expected_sha=scene_reference.get('sha256'))
    require(isinstance(scene, dict), 'SCENE_REVIEW_WRONG_IDENTITY')
    require(scene.get('kind') == 'scene_sound_review' and scene.get('project_id') == plan['project']['id'], 'SCENE_REVIEW_WRONG_IDENTITY')
    require(isinstance(scene.get('episodes'), list), 'SCENE_REVIEW_EPISODES_REQUIRED')
    inputs = {path: value['sha256'] for path, value in audit.items()}
    inputs[str(user)] = digest(user)
    for episode_index, ep in enumerate(plan['episodes']):
        rows = [x for x in scene['episodes'] if x.get('episode') == ep['episode'] and x.get('timeline_id') == ep['timeline_id']]
        require(len(rows) == 1 and isinstance(rows[0].get('method'), str) and rows[0]['method'].strip(), 'SCENE_REVIEW_SCOPE_OR_METHOD_MISSING')
        references = rows[0].get('sources')
        require(isinstance(references, list) and references, 'REAL_SCENE_REVIEW_SOURCES_REQUIRED')
        for item in references:
            p = checked_ref(item)
            inputs[str(p)] = digest(p)
        inputs.update(picture_inputs(rows[0], ep, episode_index, plan,
                                     check_native_baseline=check_native_baseline))
    # Also runs on the second prepare check and the pre-commit frozen-input path.
    inputs.update(bgm_inputs(context, plan))
    policy = load(plan['requirements_path'])
    references = policy.get('rule_sources', [])
    for source in env['sources']:
        require(any(Path(r['path']).resolve(strict=True) == Path(source['path']) and r.get('sha256') == source['sha256'] for r in references),
                'REQUIREMENTS_MISSING_COMPATIBLE_RULE:' + source['id'])
    if plan.get('replace_receipt'):
        receipt_path = checked_ref(plan['replace_receipt'])
        receipt = load(receipt_path)
        if receipt.get('kind') == env['engine'].short_revision.KIND or receipt.get('replacement_scope') == ['SHORT']:
            require(context.get('preserve_owned_roles') == plan.get('preserve_owned_roles') == receipt.get('preserve_owned_roles'),
                    'CONTEXT_PROTECTED_ROLE_SCOPE_MISMATCH')
            if receipt.get('kind') == env['engine'].short_revision.KIND:
                require(context.get('user_request') == receipt.get('user_request'), 'CURRENT_SHORT_REQUEST_BINDING_MISMATCH')
        if receipt.get('kind') == 'audited_adapter_adoption':
            certificate_path = env['engine'].registry() / (digest(receipt_path) + '.json')
            require(certificate_path.is_file(), 'ADAPTER_ADOPTION_NOT_REGISTERED')
            certificate = load(certificate_path)
            require(certificate.get('kind') == 'audited_adapter_adoption'
                    and certificate.get('historical_program_commit_claimed') is False
                    and certificate.get('evidence') == receipt.get('evidence')
                    and certificate.get('audited_inputs') == receipt.get('audited_inputs'), 'ADAPTER_ADOPTION_CERTIFICATE_TYPE_MISMATCH')
            expected_tracks = {}
            for item in receipt['owned_objects']:
                expected_tracks.setdefault(item['timeline_id'], []).append(item['track']['id'])
            require(certificate.get('owned_tracks') == expected_tracks, 'ADAPTER_ADOPTION_TRACK_SCOPE_MISMATCH')
    check_audited_inputs(audit)
    return context, inputs


def freeze_id(env):
    return digest(BASE / 'manifest.json')


def prepare(plan_path, runtime_path, run, context_path):
    env = environment(runtime_path=runtime_path)
    plan = load(plan_path)
    # A retry prepare on an already COMMITTED run may follow our own committed
    # native rewrite: picture_inputs re-hashes native mirrors only as a pre-write
    # baseline, so that guard is skipped exactly there, as frozen() already does.
    transaction = Path(run) / 'transaction' / 'transaction.json'
    check_native_baseline = True
    if transaction.is_file():
        try:
            check_native_baseline = load(transaction).get('status') != 'COMMITTED'
        except (OSError, ValueError):
            check_native_baseline = True
    context, inputs = context_inputs(context_path, plan, env, 'prepare',
                                     check_native_baseline=check_native_baseline)
    run = external_output(run, plan['project']['draft_root'])
    state_path = run / 'workflow_state.json'
    if state_path.exists():
        state = load(state_path)
        require(state.get('context') == ref(context_path) and state.get('skill_sha256') == freeze_id(env), 'WORKFLOW_CONTEXT_OR_SKILL_CHANGED_NEW_RUN_REQUIRED')
        require(state.get('inputs') == inputs, 'WORKFLOW_REVIEW_SOURCE_CHANGED_NEW_RUN_REQUIRED')
    prepared = env['engine'].prepare(plan_path, runtime_path, run)
    # Close the interval between saved-cut checking and compiler preparation.
    _, rechecked_inputs = context_inputs(context_path, plan, env, 'prepare',
                                         check_native_baseline=check_native_baseline)
    require(inputs == rechecked_inputs, 'PICTURE_INPUT_CHANGED_DURING_PREPARE')
    state = {'kind': 'fixed_sound_workflow_run', 'schema_version': 1,
             'skill_version': env['manifest']['version'], 'skill_sha256': freeze_id(env),
             'context': ref(context_path), 'inputs': inputs, 'binding': prepared['binding'],
             'plan': ref(plan_path), 'runtime': ref(runtime_path), 'root': str(Path(plan['project']['draft_root']).resolve()),
             'episodes': [ep['episode'] for ep in plan['episodes']], 'claims_human_review_verified': False}
    if not state_path.exists():
        env['storage'].save(state_path, state)
    else:
        require(load(state_path) == state, 'WORKFLOW_FROZEN_STATE_MISMATCH')
    return dict(prepared, workflow_entry='jy-sound-workflow', skill_version=env['manifest']['version'], evidence_truth_verified_by_program=False)


def frozen(run, action, *, current_rules=True):
    env = environment(current_rules=current_rules)
    run = Path(run).resolve(strict=True)
    state = load(run / 'workflow_state.json')
    require(state.get('kind') == 'fixed_sound_workflow_run', 'FROZEN_WORKFLOW_STATE_REQUIRED')
    if current_rules:
        require(state['skill_sha256'] == freeze_id(env), 'FROZEN_SKILL_CHANGED')
        prepared, tx = env['engine'].verify_prepared(run)
        require(prepared['binding'] == state['binding'], 'FROZEN_BINDING_CHANGED')
        checked_ref(state['plan']); checked_ref(state['runtime'])
        context, inputs = context_inputs(checked_ref(state['context']), load(state['plan']['path']), env, action,
                                         check_native_baseline=tx.get('status') != 'COMMITTED')
        require(inputs == state['inputs'], 'FROZEN_SCENE_REVIEW_CHANGED')
    else:
        # Recovery authenticates frozen ownership/backup, not today's creative policy.
        require(state.get('schema_version') == 1, 'RECOVERY_FROZEN_SCHEMA_UNSUPPORTED')
        tx = load(run / 'transaction' / 'transaction.json')
        require(tx.get('binding') == state['binding'] and tx.get('root') == state['root'], 'RECOVERY_TRANSACTION_IDENTITY_MISMATCH')
        context = load(checked_ref(state['context']))
        require(action in context.get('authorized_actions', []), 'RECOVERY_NOT_AUTHORIZED')
        prepared = load(run / 'prepared.json')
    return env, run, state, prepared, tx


def verify(run):
    env, run, state, prepared, tx = frozen(run, 'prepare')
    require(tx['status'] == 'COMMITTED', 'VERIFY_REQUIRES_ACTUAL_COMMITTED_TRANSACTION')
    storage, codec = env['storage'], env['codec']
    expected = dict(tx['before']); expected.update(tx['files'])
    require(storage.scan(tx['root']) == expected, 'SAVED_DRAFT_DIFFERS_FROM_EXACT_TRANSACTION')
    plan, runtime = load(prepared['plan']), load(prepared['runtime'])
    normalized = load(run / 'normalized_plan.json')
    scratch = run / 'actual_readback' / uuid4().hex
    scratch.mkdir(parents=True)
    rows = []
    for ep in normalized['episodes']:
        env['engine'].check_episode_identity(Path(tx['root']), ep)
        require(set(ep['timeline_files']) == env['engine'].required_mirrors(Path(tx['root']), ep['timeline_id'], runtime, scratch), 'SAVED_MIRROR_SET_CHANGED')
        candidate = load(run / 'snapshots' / f'EP{ep["episode"]}.json')
        for index, relative in enumerate(ep['timeline_files']):
            current, _ = codec.read(storage.inside(tx['root'], relative), scratch / f'EP{ep["episode"]}_mirror{index}.json', runtime)
            require(current == candidate, 'SAVED_NATIVE_MIRROR_DIFFERS:' + relative)
        storage.save(scratch / f'EP{ep["episode"]}.json', current)
        by_id = {s['id']: s for track in current['tracks'] for s in track.get('segments', [])}
        counts = {role: 0 for role in env['engine'].ROLES}
        for cue in ep['cues']:
            segment = by_id[cue['native_segment_id']]
            if cue.get('preserved_current') is True:
                continue  # Exact native candidate equality above protects these user-frozen objects.
            n = sum(len(k.get('keyframe_list', [])) for k in segment.get('common_keyframes', []) if 'volume' in str(k.get('property_type', '')).lower())
            counts[cue['role']] += n
            if cue['role'] != 'BGM':
                require(n == 0, 'SAVED_NON_BGM_VOLUME_KEYFRAMES')
            elif cue.get('kf_fade_in_s', 0) > 0 or cue.get('kf_fade_out_s', 0) > 0:
                require(n > 0, 'SAVED_BGM_FADE_KEYFRAMES_MISSING')
        rhythm = env['rhythm'].inspect_episode(ep, sound_edit_scope=plan.get('sound_edit_scope', 'full_sound'))
        require(not rhythm['errors'], 'SAVED_DENSITY_REQUIREMENTS_FAILED')
        rows.append({'episode': ep['episode'], 'timeline_id': ep['timeline_id'], 'native_mirrors_equal': True, 'volume_keyframe_points': counts, 'rhythm_check': rhythm})
    meta_rel = plan['project'].get('metadata_file', 'draft_meta_info.json')
    expected_meta, _ = codec.read(storage.inside(run / 'transaction' / 'staged', meta_rel), scratch / 'expected_metadata.json', runtime)
    actual_meta, _ = codec.read(storage.inside(tx['root'], meta_rel), scratch / 'actual_metadata.json', runtime)
    require(expected_meta == actual_meta, 'SAVED_METADATA_DIFFERS')
    from jybatch.vendor.check_sound_workflow import inspect
    inputs = {}
    evidence = env['engine'].evidence_input(plan, 'evidence', inputs, {})
    comparisons = env['engine'].evidence_input(plan, 'comparisons', inputs, [])
    feedback = env['engine'].evidence_input(plan, 'feedback', inputs, None)
    require(not evidence.get('plan_sha256') or evidence['plan_sha256'] == digest(prepared['plan']), 'SAVED_EVIDENCE_WRONG_PLAN_VERSION')
    # Match compiler preparation: inline evidence belongs to this frozen plan;
    # this is structural binding, never an invented comparison/listening claim.
    evidence['plan_sha256'] = digest(prepared['plan'])
    report = inspect(normalized, evidence=evidence, comparisons=comparisons, plan_hash=digest(prepared['plan']),
                     native_snapshots_dir=scratch, feedback=feedback, requirements=load(prepared['requirements']))
    hard = [i for i in report['issues'] if plan['mode'] == 'final' or i['code'] not in env['engine'].PENDING_MEDIA]
    storage.save(scratch / 'sound_check.json', report)
    require(not hard, 'SAVED_NATIVE_SOUND_CHECK_FAILED')
    # Recheck after decoding to detect concurrent saves during verification.
    require(storage.scan(tx['root']) == expected, 'SAVED_DRAFT_CHANGED_DURING_READBACK')
    result = {'status': 'SAVED_NATIVE_PASS_MEDIA_REVIEW_PENDING', 'binding': tx['binding'],
              'transaction': ref(run / 'transaction' / 'transaction.json'), 'actual_readback': str(scratch),
              'changed_files': len(tx['files']), 'whole_tree_matches_exact_mapping': True,
              'metadata_equal': True, 'episodes': rows, 'actual_listening_verified': False,
              'gui_editability_verified': False, 'user_acceptance_verified': False,
              'evidence_truth_verified_by_program': False}
    storage.save(run / 'workflow_readback.json', result)
    return result


def commit(run, review_path):
    env, run, state, prepared, tx = frozen(run, 'commit')
    review_path = Path(review_path).resolve(strict=True)
    # Parse and authenticate one byte snapshot. Rehashing later to construct the
    # guard could otherwise bind a newer rejection to an older accepted decision.
    review_bytes = review_path.read_bytes()
    review_hash = hashlib.sha256(review_bytes).hexdigest()
    review = json.loads(review_bytes.decode('utf-8-sig'))
    review_reference = {'path': str(review_path), 'sha256': review_hash}
    require(review.get('kind') == 'sound_candidate_review' and review.get('binding') == tx['binding'], 'CURRENT_CANDIDATE_REVIEW_REQUIRED')
    require(review.get('structural_result') == 'accepted', 'CANDIDATE_NOT_ACCEPTED_FOR_WRITE')
    require(review.get('editor_state') in {'saved_home', 'closed', 'isolated_test'}, 'TARGET_EDITOR_STATE_NOT_CONFIRMED')
    require(review.get('project_id') == load(prepared['plan'])['project']['id'], 'EDITOR_STATE_WRONG_PROJECT')
    state_source = checked_ref(review.get('editor_state_reference'))
    require(state_source.read_text(encoding='utf-8-sig').strip(), 'EDITOR_STATE_SOURCE_EMPTY')
    candidate_source = checked_ref(review.get('candidate_review_reference'))
    guard = dict(state['inputs'])
    for item in (review_reference, review['editor_state_reference'], review['candidate_review_reference'], ref(run / 'workflow_state.json'),
                 ref(BASE / 'manifest.json'), ref(BASE / 'references/compatibility.json')):
        path = checked_ref(item)
        guard[str(path)] = item['sha256']
    for relative, expected in env['manifest']['files_sha256'].items():
        guard[str((BASE / relative).resolve())] = expected
    previous_guard = tx.get('fixed_workflow_commit_guard')
    if previous_guard is None:
        require(tx['status'] == 'STAGED', 'COMMITTED_RUN_WITHOUT_FROZEN_REVIEW_GUARD')
        for path, expected in guard.items():
            require(path not in tx['inputs'] or tx['inputs'][path] == expected, 'COMMIT_GUARD_INPUT_CONFLICT')
            tx['inputs'][path] = expected
        tx['fixed_workflow_commit_guard'] = guard
        env['storage'].save(run / 'transaction' / 'transaction.json', tx)
    else:
        require(previous_guard == guard, 'COMMIT_REVIEW_BINDING_CHANGED_NEW_RUN_REQUIRED')
    # The compiler's transaction now checks these exact identities before/after
    # writing and safely rolls its own changes back on an in-flight drift.
    checked_ref(review_reference)
    result = env['engine'].commit_prepared(prepared['plan'], prepared['runtime'], run)
    require(digest(review_path) == review_hash, 'REVIEW_CHANGED_DURING_COMMIT')
    checked_ref(review['editor_state_reference']); checked_ref(review['candidate_review_reference'])
    env['storage'].save(run / 'workflow_commit_evidence.json', {'review': {'path': str(review_path), 'sha256': review_hash},
                            'editor_state_reference': deepcopy(review['editor_state_reference']),
                            'candidate_review_reference': deepcopy(review['candidate_review_reference']), 'compiler_result': result})
    actual = verify(run)
    return dict(actual, retry_noop=result.get('retry_noop', False))


def remap_root(value, old, new):
    if isinstance(value, dict):
        return {k: remap_root(v, old, new) for k, v in value.items()}
    if isinstance(value, list):
        return [remap_root(v, old, new) for v in value]
    if isinstance(value, str):
        for separator in ('/', '\\'):
            old_text = str(old).replace('\\', separator)
            if value == old_text:
                return str(new).replace('\\', separator)
            prefix = old_text + separator
            if value.startswith(prefix):
                return str(new).replace('\\', separator) + separator + value[len(prefix):]
    return value


def adapter_compilation(compiled_run, env):
    """Authenticate an old build without treating changed creative rules as current.

    Program, plan, runtime, requirements, generated objects and all non-rule inputs
    remain pinned. Only the original declared rule *source files* may have moved
    to a later policy version; their recorded identity and current drift are kept.
    """
    run = Path(compiled_run).resolve(strict=True)
    prepared = load(run / 'prepared.json')
    require(env['engine'].binding_for(prepared['plan'], prepared['runtime'], prepared['requirements']) == prepared['binding'],
            'ADOPTION_COMPILED_BINDING_CHANGED')
    tx = load(run / 'transaction' / 'transaction.json')
    require(tx.get('binding') == prepared['binding'], 'ADOPTION_COMPILED_TRANSACTION_BINDING_CHANGED')
    policy = load(prepared['requirements'])
    rules = {str(Path(r['path']).resolve()): r['sha256'] for r in policy['rule_sources']}
    drift = []
    for path, expected in tx['inputs'].items():
        p = Path(path)
        actual = digest(p) if p.is_file() else None
        if actual != expected:
            require(str(p.resolve()) in rules and rules[str(p.resolve())] == expected,
                    'ADOPTION_NON_RULE_COMPILATION_INPUT_CHANGED:' + str(p))
            drift.append({'path': str(p), 'compiled_sha256': expected, 'current_sha256': actual,
                          'applies_as_current_policy': False})
    env['storage'].verify_backups_and_staging(tx, run / 'transaction')
    return prepared, tx, drift


def baseline_sources(tx, directory, relatives):
    """Locate original native bytes by frozen SHA, never by a caller's mapping.

    Backup layout is owned by the compiler. Search its already-verified
    transaction directory by content identity instead of assuming a filename or
    falling back to the mutable live project. Missing bytes fail closed.
    """
    directory = Path(directory).resolve(strict=True)
    expected = {}
    for relative in relatives:
        value = tx['before'].get(relative)
        require(isinstance(value, str) and len(value) == 64,
                'ADOPTION_BASELINE_IDENTITY_MISSING:' + relative)
        expected[relative] = value
    wanted, found = set(expected.values()), {}
    for source in sorted(directory.rglob('*')):
        if not source.is_file():
            continue
        source = source.resolve(strict=True)
        require(directory in source.parents, 'ADOPTION_BACKUP_OUTSIDE_TRANSACTION')
        sha = digest(source)
        if sha in wanted:
            found[sha] = source
            wanted.remove(sha)
            if not wanted:
                break
    require(not wanted, 'ADOPTION_AUTHENTICATED_BASELINE_MISSING')
    return {relative: found[sha] for relative, sha in expected.items()}


def adoption_mapping_proof(compiled_run, compiled_tx, tx_directory, tx, ep, mapping,
                           old_root, root, runtime, output, env, *, audit, metadata_relative):
    """Prove the actual adapter is exactly the compiled output plus root remap."""
    storage, codec = env['storage'], env['codec']
    compiled_directory = Path(compiled_run) / 'transaction'
    mirrors = set(ep['timeline_files'])
    documents = mirrors | {metadata_relative}
    require(set(tx['files']) == set(compiled_tx['files']), 'ADOPTION_COMPILED_FILE_SET_MISMATCH')
    require(set(tx['before']) == set(compiled_tx['before']), 'ADOPTION_COMPILED_BASELINE_FILE_SET_MISMATCH')
    require(documents <= set(compiled_tx['files']), 'ADOPTION_COMPILED_DOCUMENT_MISSING')
    for relative in set(tx['before']) - documents:
        require(tx['before'][relative] == compiled_tx['before'][relative],
                'ADOPTION_UNRELATED_BASELINE_CHANGED:' + relative)
    for relative in set(tx['files']) - documents:
        require(tx['files'][relative] == compiled_tx['files'][relative],
                'ADOPTION_NON_NATIVE_COMPILED_OUTPUT_CHANGED:' + relative)
    original_sources = baseline_sources(compiled_tx, compiled_directory, documents)
    actual_sources = baseline_sources(tx, tx_directory, documents)

    def read_exact(path, sha, label):
        path = Path(path).resolve(strict=True)
        require(digest(path) == sha, 'ADOPTION_AUTHENTICATED_SOURCE_CHANGED:' + label)
        remember_audited_input(audit, {'path': str(path), 'sha256': sha})
        document, _ = codec.read(path, output / (label + '.json'), runtime)
        require(digest(path) == sha, 'ADOPTION_AUTHENTICATED_SOURCE_CHANGED:' + label)
        return remap_root(document, old_root, root)

    supplied_candidate = audited_json(mapping['candidate'], audit)
    supplied_baseline = audited_json(mapping['expected_base'], audit)
    supplied_metadata = audited_json(mapping['metadata'], audit)
    result = {}
    for index, relative in enumerate(sorted(documents)):
        candidate = read_exact(storage.inside(compiled_directory / 'staged', relative),
                               compiled_tx['files'][relative], f'compiled_candidate_{index}')
        baseline = read_exact(original_sources[relative], compiled_tx['before'][relative], f'compiled_baseline_{index}')
        actual_baseline = read_exact(actual_sources[relative], tx['before'][relative], f'adapter_baseline_{index}')
        require(actual_baseline == baseline, 'ADOPTION_ACTUAL_BASELINE_DIFFERS_FROM_COMPILER:' + relative)
        if relative == metadata_relative:
            require(supplied_metadata == candidate, 'ADOPTION_METADATA_NOT_COMPILED_ROOT_REMAP')
            result['metadata'] = candidate
        else:
            require(supplied_candidate == candidate, 'ADOPTION_CANDIDATE_NOT_COMPILED_ROOT_REMAP:' + relative)
            require(supplied_baseline == baseline, 'ADOPTION_BASELINE_NOT_COMPILED_ROOT_REMAP:' + relative)
            result.update(candidate=candidate, baseline=baseline)
    # Revalidate both authoritative transactions after all native decodes.
    storage.verify_backups_and_staging(compiled_tx, compiled_directory)
    storage.verify_backups_and_staging(tx, tx_directory)
    return result


def adopt_adapter(receipt_path, compiled_run, mapping_path, output, *, register=False):
    env = environment()
    storage, native, codec = env['storage'], env['native'], env['codec']
    audit = {}
    receipt_path = Path(receipt_path).resolve(strict=True)
    compiled_run = Path(compiled_run).resolve(strict=True)
    mapping_path = Path(mapping_path).resolve(strict=True)
    source = audited_json(receipt_path, audit)
    require(source.get('kind') == 'single_episode_task_adapter_receipt' and source.get('not_registered_as_old_program_commit') is True,
            'EXPLICIT_TASK_ADAPTER_RECEIPT_REQUIRED')
    root = Path(source['root']).resolve(strict=True)
    output = external_output(output, root)
    require(not output.exists(), 'ADOPTION_OUTPUT_MUST_BE_NEW')
    # Capture the exact compilation documents before authenticating them. The
    # compiler's returned objects must match these snapshots, and every captured
    # identity is rechecked before producing a ready result or registration.
    prepared_path = compiled_run / 'prepared.json'
    frozen_prepared = audited_json(prepared_path, audit)
    compiled_tx_path = compiled_run / 'transaction/transaction.json'
    frozen_compiled_tx = audited_json(compiled_tx_path, audit)
    plan = audited_json(frozen_prepared['plan'], audit)
    runtime = audited_json(frozen_prepared['runtime'], audit)
    audited_json(frozen_prepared['requirements'], audit)
    prepared, compiled_tx, policy_drift = adapter_compilation(compiled_run, env)
    require(prepared == frozen_prepared and compiled_tx == frozen_compiled_tx,
            'ADOPTION_AUDIT_INPUT_CHANGED:compilation')
    compiled_receipt_path = compiled_run / 'ownership_receipt.json'
    original_receipt = audited_json(compiled_receipt_path, audit)
    require(original_receipt['project_id'] == source['project_id'], 'ADOPTION_PROJECT_MISMATCH')
    transaction_reference = source.get('committed_transaction')
    require(isinstance(transaction_reference, dict)
            and isinstance(transaction_reference.get('path'), str) and transaction_reference['path'].strip(),
            'REAL_FILE_REFERENCE_REQUIRED')
    tx_path = Path(transaction_reference['path']).resolve(strict=True)
    # Missing SHA is deliberately passed as null to the required-hash branch;
    # it must be rejected instead of falling through to the omitted default.
    tx = audited_json(tx_path, audit, expected_sha=transaction_reference.get('sha256'))
    require(tx.get('status') == 'COMMITTED' and Path(tx['root']).resolve() == root, 'ADOPTION_REQUIRES_REAL_COMMITTED_ROOT')
    require(set(tx.get('written', [])) == set(tx['files']) and tx.get('intent') is None, 'ADOPTION_TRANSACTION_INCOMPLETE')
    mapping = audited_json(mapping_path, audit)
    require(mapping.get('binding') == tx.get('binding') and Path(mapping['actual_transaction']).resolve() == tx_path.parent, 'ADOPTION_MAPPING_TRANSACTION_MISMATCH')
    require(set(mapping['files']) == set(tx['files']), 'ADOPTION_MAPPING_FILE_SET_MISMATCH')
    storage.verify_backups_and_staging(tx, tx_path.parent)
    expected_tree = dict(tx['before']); expected_tree.update(tx['files'])
    require(storage.scan(root) == expected_tree and tx.get('after') == expected_tree, 'ADOPTION_CURRENT_TREE_CHANGED')
    for relative, path in mapping['files'].items():
        require(digest(path) == tx['files'][relative], 'ADOPTION_MAPPED_SOURCE_CHANGED')
        remember_audited_input(audit, {'path': str(Path(path).resolve(strict=True)), 'sha256': tx['files'][relative]})
    old_root = Path(original_receipt['root']).resolve(strict=True)
    owned = remap_root(original_receipt['owned_objects'], old_root, root)
    for item in owned:
        item['track_sha256'] = storage.object_hash(item['track'])
        item['materials_sha256'] = storage.object_hash(item['materials'])
    require(owned == source['owned_objects'], 'ADOPTION_OBJECTS_NOT_EXACT_COMPILER_OUTPUT_WITH_ROOT_REMAP')
    tids = {item['timeline_id'] for item in owned}
    require(tids == {source['timeline']}, 'ADOPTION_ONLY_EXPLICIT_SINGLE_TIMELINE_SUPPORTED')
    episodes = [ep for ep in plan['episodes'] if ep['timeline_id'] in tids]
    require(len(episodes) == 1, 'ADOPTION_COMPILED_TIMELINE_AMBIGUOUS')
    output.mkdir(parents=True)
    ep = episodes[0]
    env['engine'].check_episode_identity(root, ep)
    mirrors = env['engine'].required_mirrors(root, ep['timeline_id'], runtime, output)
    require(set(ep['timeline_files']) == mirrors, 'ADOPTION_NATIVE_MIRROR_SET_CHANGED')
    metadata_rel = plan['project'].get('metadata_file', 'draft_meta_info.json')
    proof = adoption_mapping_proof(compiled_run, compiled_tx, tx_path.parent, tx, ep, mapping,
                                   old_root, root, runtime, output, env,
                                   audit=audit, metadata_relative=metadata_rel)
    expected_candidate = proof['candidate']
    for index, relative in enumerate(sorted(mirrors)):
        require(relative in tx['files'], 'ADOPTION_MIRROR_OUTSIDE_TRANSACTION')
        live_path = storage.inside(root, relative).resolve(strict=True)
        remember_audited_input(audit, {'path': str(live_path), 'sha256': tx['files'][relative]})
        document, _ = codec.read(live_path, output / f'mirror{index}.json', runtime)
        require(document == expected_candidate, 'ADOPTION_LIVE_NATIVE_DIFFERS')
    require(metadata_rel in tx['files'], 'ADOPTION_METADATA_OUTSIDE_TRANSACTION')
    metadata_path = storage.inside(root, metadata_rel).resolve(strict=True)
    remember_audited_input(audit, {'path': str(metadata_path), 'sha256': tx['files'][metadata_rel]})
    metadata, _ = codec.read(metadata_path, output / 'metadata.json', runtime)
    require(metadata == proof['metadata'], 'ADOPTION_CURRENT_METADATA_DIFFERS')
    for key, expected in plan['project']['metadata_identity'].items():
        require(metadata.get(key) == expected, 'ADOPTION_LIVE_PROJECT_IDENTITY_MISMATCH')
    # Exact object and reference ownership; any edited or shared object blocks adoption.
    native.preservation_check(proof['baseline'], document, owned)
    for item in owned:
        for audio in item['materials'].get('audios', []):
            path = Path(audio['path']).resolve(strict=True)
            relative = path.relative_to(root).as_posix()
            require(relative in compiled_tx['files'] and relative in tx['files'], 'ADOPTION_AUDIO_OUTSIDE_COMPILER_RESOURCE_MAP')
            require(digest(path) == compiled_tx['files'][relative] == tx['files'][relative], 'ADOPTION_AUDIO_IDENTITY_CHANGED')
            remember_audited_input(audit, {'path': str(path), 'sha256': tx['files'][relative]})
    require(storage.scan(root) == expected_tree, 'ADOPTION_SOURCE_CHANGED_DURING_AUDIT')
    check_audited_inputs(audit)
    # Evidence uses the original snapshots. No late ref()/digest() may substitute
    # new bytes for the documents that actually supplied the audit decisions.
    evidence = {key: deepcopy(audit[str(path)]) for key, path in (
        ('adapter_receipt', receipt_path), ('compiled_receipt', compiled_receipt_path),
        ('compiled_prepared', prepared_path), ('committed_transaction', tx_path), ('mapping', mapping_path))}
    audited_inputs = [deepcopy(audit[path]) for path in sorted(audit)]
    adoption = {'kind': 'audited_adapter_adoption', 'schema_version': 1, 'project_id': source['project_id'],
                'root': str(root), 'binding': tx['binding'], 'owned_objects': owned, 'evidence': evidence,
                'audited_inputs': audited_inputs,
                'compiled_policy_drift': policy_drift,
                'historical_program_commit_claimed': False}
    storage.save(output / 'ownership_receipt.json', adoption)
    receipt_sha = digest(output / 'ownership_receipt.json')
    certificate = {'kind': 'audited_adapter_adoption', 'receipt_sha256': receipt_sha, 'binding': tx['binding'],
                   'root': str(root), 'project_id': source['project_id'], 'committed_after_sha256': storage.object_hash(expected_tree),
                   'owned_tracks': {tid: [r['track']['id'] for r in owned if r['timeline_id'] == tid] for tid in tids},
                   'evidence': evidence, 'audited_inputs': audited_inputs,
                   'compiled_policy_drift': policy_drift, 'historical_program_commit_claimed': False}
    storage.save(output / 'adoption_certificate.json', certificate)
    # Include changes while audit artifacts are saved, for both read-only audits
    # and registration. An incomplete output folder has no ready report.
    check_audited_inputs(audit)
    if register:
        # An explicit metadata-only adoption, never a draft write or a fabricated old commit.
        destination = env['engine'].registry() / (receipt_sha + '.json')
        require(not destination.exists() or load(destination) == certificate, 'ADOPTION_REGISTRY_COLLISION')
        check_audited_inputs(audit)
        storage.save(destination, certificate)
    result = {'status': 'REGISTERED_ADOPTION' if register else 'AUDIT_CANDIDATE_READY_NOT_REGISTERED',
              'ownership_receipt': ref(output / 'ownership_receipt.json'), 'adoption_certificate': ref(output / 'adoption_certificate.json'),
              'registry_written': register, 'production_draft_written': False, 'historical_program_commit_claimed': False,
              'actual_listening_verified': False, 'gui_editability_verified': False}
    storage.save(output / 'adoption_report.json', result)
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description='剪映声音固定入口：当前规则→候选→授权写入→真实回读；不操控界面')
    sub = p.add_subparsers(dest='command', required=True)
    intake = sub.add_parser('route')
    intake.add_argument('--stage', choices=ROUTES)
    pre = sub.add_parser('preflight')
    pre.add_argument('--handoff', required=True)
    pre.add_argument('--plan')
    doctor = sub.add_parser('doctor'); doctor.add_argument('--runtime')
    prep = sub.add_parser('prepare')
    for key in ('plan', 'runtime', 'run', 'context'):
        prep.add_argument('--' + key, required=True)
    for name in ('verify', 'status', 'recover'):
        sub.add_parser(name).add_argument('--run', required=True)
    cp = sub.add_parser('commit'); cp.add_argument('--run', required=True); cp.add_argument('--review', required=True)
    adopt = sub.add_parser('adopt-adapter')
    for key in ('receipt', 'compiled-run', 'mapping', 'out'):
        adopt.add_argument('--' + key, required=True)
    adopt.add_argument('--register', action='store_true', help='明确登记新类型采用证据；不写草稿，缺省仅审计候选')
    current = sub.add_parser('adopt-current-short')
    for key in ('compiled-run', 'request', 'runtime', 'out'):
        current.add_argument('--' + key, required=True)
    current.add_argument('--register', action='store_true')
    a = p.parse_args(argv)
    try:
        if a.command == 'route':
            result = route(a.stage)
        elif a.command == 'preflight':
            result = preflight(a.handoff, a.plan)
        elif a.command == 'doctor':
            env = environment(runtime_path=a.runtime)
            runtime = load(a.runtime) if a.runtime else None
            result = {'status': 'PORTABLE_RUNTIME_CHECKED_NATIVE_COMPATIBILITY_UNVERIFIED' if a.runtime else 'PACKAGE_READY_RUNTIME_NOT_CHECKED', 'skill_version': env['manifest']['version'],
                      'compiler_version': env['core']['version'], 'compatible_rules': env['sources'],
                      'runtime_checked': bool(a.runtime), 'native_compatibility_verified': False, 'draft_write_enabled': False,
                      'copy_background_write_supported': True, 'required_write_scope': 'native_registered_copy_v1',
                      'original_draft_write_enabled': False, 'roughcut_write_enabled': True, 'actual_listening_verified': False}
            result['adaptation'] = adaptation_status(runtime)
        elif a.command == 'prepare':
            result = prepare(a.plan, a.runtime, a.run, a.context)
        elif a.command == 'commit':
            result = commit(a.run, a.review)
        elif a.command == 'verify':
            result = verify(a.run)
        elif a.command == 'status':
            env = environment(current_rules=False)
            result = load(Path(a.run) / 'transaction' / 'transaction.json')
            result = {key: result.get(key) for key in ('status', 'root', 'binding', 'written', 'full_baseline_restored', 'remaining_differences')}
        elif a.command == 'recover':
            env, run, state, prepared, tx = frozen(a.run, 'recover', current_rules=False)
            result = env['storage'].rollback(run / 'transaction')
        elif a.command == 'adopt-current-short':
            env = environment(runtime_path=a.runtime)
            result = env['engine'].short_revision.adopt(a.compiled_run, a.request, a.runtime, a.out, register=a.register)
        else:
            result = adopt_adapter(a.receipt, a.compiled_run, a.mapping, a.out, register=a.register)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
        if result.get('status') == 'ROLLBACK_CONFLICT':
            return 2
        if result.get('status') == 'CANDIDATE_PREFLIGHT_BLOCKED':
            return 1
        return 0
    except Exception as error:
        # JSON diagnostics preserve the failure; an interrupted process remains recoverable.
        result = {'status': 'BLOCKED', 'error_type': type(error).__name__, 'error': str(error), 'media_quality_claimed': False}
        if getattr(a, 'run', None) and a.command in {'commit', 'verify'}:
            try:
                tx = load(Path(a.run) / 'transaction' / 'transaction.json')
                result['actual_transaction_status'] = tx['status']
                result['write_attempted'] = bool(tx.get('written') or tx.get('intent'))
                result['self_writes_rolled_back'] = bool(tx.get('self_writes_rolled_back'))
                result['target_draft_written'] = result['write_attempted'] and not result['self_writes_rolled_back']
                if tx['status'] == 'COMMITTED':
                    result['status'] = 'COMMITTED_VERIFICATION_BLOCKED'
            except (OSError, ValueError, KeyError):
                result['actual_transaction_status'] = 'UNKNOWN_CHECK_TRANSACTION'
        print(json.dumps(result, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
