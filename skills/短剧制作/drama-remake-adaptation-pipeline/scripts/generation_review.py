"""Read-only generated-video comparison and temporal-reference checks."""
import importlib.util
import json
from pathlib import Path

_source_spec = importlib.util.spec_from_file_location('_remake_source_evidence', Path(__file__).resolve().with_name('source_evidence.py'))
_source = importlib.util.module_from_spec(_source_spec)
_source_spec.loader.exec_module(_source)
number, probe_video, valid_ref = _source.number, _source.probe_video, _source.valid_ref


VISUAL_SUFFIXES = {'.mp4', '.mov', '.mkv', '.webm', '.m4v', '.avi', '.png', '.jpg', '.jpeg', '.webp'}
VIDEO_SUFFIXES = {'.mp4', '.mov', '.mkv', '.webm', '.m4v', '.avi'}
CHECKS = ('camera', 'action', 'contact', 'continuity')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def same_ref(first, first_base, second, second_base):
    return valid_ref(first, first_base) == valid_ref(second, second_base)


def video_ref(value, base):
    path = valid_ref(value, base)
    require(path.suffix.lower() in VIDEO_SUFFIXES, 'TEMPORAL_OR_GENERATED_VIDEO_REQUIRED')
    return path


def validate_comparison(unit, unit_base, *, project_id, source_map, source_map_path, targets, video_path, required=False):
    comparison = unit.get('source_comparison')
    if comparison is None:
        require(not required, 'GENERATED_COMPARISON_REQUIRED')
        return {'status': 'LEGACY_UNVERIFIED', 'comparison_verified': False, 'files': []}
    require(isinstance(comparison, dict) and comparison.get('protocol') == 'remake-generated-comparison/1'
            and nonempty(project_id) and comparison.get('project_id') == project_id
            and nonempty(comparison.get('reviewer')), 'GENERATED_COMPARISON_HEADER_INVALID')
    map_path = Path(source_map_path).resolve()
    require(valid_ref(comparison.get('source_map'), unit_base) == map_path, 'GENERATED_COMPARISON_MAP_MISMATCH')
    try:
        current_map = json.loads(map_path.read_text(encoding='utf-8-sig'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError('GENERATED_COMPARISON_MAP_INVALID') from exc
    require(current_map == source_map and isinstance(source_map, dict)
            and source_map.get('protocol') == 'remake-source-map/1'
            and source_map.get('project_id') == project_id, 'GENERATED_COMPARISON_MAP_MISMATCH')
    generated = video_ref(unit.get('file'), unit_base)
    require(generated == Path(video_path).resolve()
            and same_ref(comparison.get('video'), unit_base, unit.get('file'), unit_base),
            'GENERATED_COMPARISON_VIDEO_MISMATCH')
    duration = probe_video(generated).get('duration')
    require(number(duration) and duration > 0, 'GENERATED_COMPARISON_DURATION_INVALID')
    require(isinstance(targets, (list, tuple)) and targets
            and all(nonempty(value) for value in targets) and len(set(targets)) == len(targets),
            'GENERATED_COMPARISON_TARGETS_INVALID')
    rows = {}
    entries = source_map.get('entries')
    require(isinstance(entries, list), 'GENERATED_COMPARISON_MAP_INVALID')
    for entry in entries:
        require(isinstance(entry, dict) and isinstance(entry.get('shots', []), list), 'GENERATED_COMPARISON_MAP_INVALID')
        for shot in entry.get('shots', []):
            require(isinstance(shot, dict) and nonempty(shot.get('target')), 'GENERATED_COMPARISON_MAP_INVALID')
            target = shot['target']
            require(target not in rows, 'GENERATED_COMPARISON_DUPLICATE_MAP_TARGET')
            rows[target] = (entry, shot)
    require(set(targets) <= rows.keys(), 'GENERATED_COMPARISON_TARGETS_INVALID')
    items = comparison.get('items')
    require(isinstance(items, list) and len(items) == len(targets)
            and all(isinstance(item, dict) and nonempty(item.get('target')) for item in items)
            and len({item['target'] for item in items}) == len(items)
            and [item['target'] for item in items] == list(targets), 'GENERATED_COMPARISON_COVERAGE_INVALID')
    files = {str(map_path), str(generated)}
    previous_end = 0
    for item in items:
        entry, shot = rows[item['target']]
        mode = entry.get('execution_mode')
        require(mode in ('source_transfer', 'redesign'), 'GENERATED_COMPARISON_MODE_INVALID')
        require(item.get('source_shot_id') == shot.get('source_shot_id')
                and (mode != 'source_transfer' or nonempty(shot.get('source_shot_id'))),
                'GENERATED_COMPARISON_SOURCE_SHOT_MISMATCH')
        span = item.get('output_span')
        require(isinstance(span, dict) and number(span.get('start')) and number(span.get('end'))
                and previous_end <= span['start'] < span['end'] <= duration, 'GENERATED_COMPARISON_SPAN_INVALID')
        previous_end = span['end']
        evidence = item.get('evidence')
        require(isinstance(evidence, list) and evidence, 'GENERATED_COMPARISON_EVIDENCE_REQUIRED')
        for ref in evidence:
            evidence_path = valid_ref(ref, unit_base)
            require(evidence_path.suffix.lower() in VISUAL_SUFFIXES, 'GENERATED_COMPARISON_VISUAL_EVIDENCE_REQUIRED')
            files.add(str(evidence_path))
        checks = item.get('checks')
        require(isinstance(checks, dict), 'GENERATED_COMPARISON_CHECKS_REQUIRED')
        for name in CHECKS:
            check = checks.get(name)
            require(isinstance(check, dict) and check.get('status') in ('pass', 'allowed_change')
                    and nonempty(check.get('observation')), 'GENERATED_COMPARISON_CHECK_INVALID:' + name)
            if check['status'] == 'allowed_change':
                require(mode == 'redesign', 'GENERATED_COMPARISON_CHANGE_NOT_AUTHORIZED')
                require(same_ref(check.get('decision'), unit_base, entry.get('decision'), map_path.parent),
                        'GENERATED_COMPARISON_DECISION_MISMATCH')
                files.add(str(valid_ref(entry['decision'], map_path.parent)))
    return {'status': 'PASS', 'comparison_verified': True, 'content_review_performed': False,
            'duration': duration, 'targets': len(items), 'files': sorted(files)}


def validate_temporal_reference(planned, actual, plan_base, receipt_base):
    if planned is None:
        require(actual is None, 'TEMPORAL_REFERENCE_UNPLANNED')
        return {'status': 'NOT_PLANNED', 'native_bound': False, 'files': []}
    require(isinstance(planned, dict) and planned.get('mode') in ('analysis_only', 'required')
            and planned.get('purpose') in ('motion', 'camera', 'performance'), 'TEMPORAL_REFERENCE_PLAN_INVALID')
    path = video_ref(planned.get('file'), plan_base)
    probe_video(path)
    files = {str(path)}
    if planned['mode'] == 'analysis_only':
        require(actual is None or (isinstance(actual, dict) and actual.get('status') == 'analysis_only'
                and not any(actual.get(key) for key in ('native_id', 'native_node_verified', 'request_evidence'))),
                'TEMPORAL_REFERENCE_ANALYSIS_ONLY')
        if actual is not None and 'file' in actual:
            require(same_ref(planned['file'], plan_base, actual['file'], receipt_base),
                    'TEMPORAL_REFERENCE_FILE_MISMATCH')
        return {'status': 'ANALYSIS_ONLY', 'native_bound': False, 'files': sorted(files)}
    capability = planned.get('capability')
    require(isinstance(capability, dict) and capability.get('status') == 'verified_supported'
            and nonempty(capability.get('model_id')), 'TEMPORAL_REFERENCE_CAPABILITY_UNVERIFIED')
    files.add(str(valid_ref(capability.get('evidence'), plan_base)))
    require(isinstance(actual, dict) and actual.get('status') == 'native_bound'
            and actual.get('model_id') == capability['model_id']
            and nonempty(actual.get('native_id')) and actual.get('native_node_verified') is True,
            'TEMPORAL_REFERENCE_NATIVE_BINDING_REQUIRED')
    require(same_ref(planned['file'], plan_base, actual.get('file'), receipt_base),
            'TEMPORAL_REFERENCE_FILE_MISMATCH')
    files.add(str(valid_ref(actual.get('request_evidence'), receipt_base)))
    return {'status': 'NATIVE_BOUND_DECLARED', 'native_bound': True, 'platform_verified_by_checker': False,
            'files': sorted(files)}


