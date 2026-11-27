"""Shared, read-only intake checks; receipts cannot certify reading or consent."""
from pathlib import Path
import argparse
import hashlib
import json
import re

PROTOCOL = 'workflow-intake/1'
VERSION = '1.0.7'
GOALS = {
    'localization': {'analyze', 'localize'},
    'script': {'analyze', 'localize', 'script'},
    'assets': {'analyze', 'localize', 'asset_plan', 'image'},
    'prompts': {'analyze', 'localize', 'prompt'},
    'voice_samples': {'analyze', 'voice'},
    'materials': {'analyze', 'localize', 'asset_plan', 'image', 'prompt', 'voice'},
    'binding': {'analyze', 'localize', 'asset_plan', 'image', 'prompt', 'voice', 'binding'},
    'video': {'analyze', 'localize', 'asset_plan', 'image', 'prompt', 'voice', 'binding', 'video'},
    'hd': {'analyze', 'localize', 'asset_plan', 'image', 'prompt', 'voice', 'binding', 'video', 'hd'},
    'final': {'analyze', 'localize', 'asset_plan', 'image', 'prompt', 'voice', 'binding', 'video', 'hd', 'post'},
    'post': {'analyze', 'post'},
}
CREATIVE = {'asset_plan', 'image', 'prompt'}


class IntakeRecord(dict):
    pass


def need(ok, error):
    if not ok:
        raise ValueError(error)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':')).encode('utf-8')).hexdigest()


def _base(record, base=None):
    return Path(getattr(record, 'base', None) or base or Path.cwd()).resolve()


def file_ref(value, base=None):
    need(isinstance(value, dict) and isinstance(value.get('path'), str)
         and value['path'].strip() and re.fullmatch('[a-fA-F0-9]{64}', str(value.get('sha256', ''))),
         'INTAKE_FILE_REFERENCE_REQUIRED')
    path = Path(value['path']).expanduser()
    if not path.is_absolute():
        path = Path(base or Path.cwd()) / path
    path = path.resolve()
    need(path.is_file() and path.stat().st_size > 0, 'INTAKE_FILE_MISSING:' + str(path))
    need(sha(path) == value['sha256'].lower(), 'INTAKE_FILE_CHANGED:' + str(path))
    return path


def load_intake(project, base=None, required=True):
    if isinstance(project, dict) and project.get('protocol') == PROTOCOL:
        if isinstance(project, IntakeRecord):
            return project
        record = IntakeRecord(project)
        record.base = Path(base or Path.cwd()).resolve()
        return record
    need(isinstance(project, dict), 'INTAKE_PROJECT_REQUIRED')
    reference = project.get('workflow_intake')
    if reference is None:
        sources = project.get('sources', {})
        reference = sources.get('workflow_intake') if isinstance(sources, dict) else None
    if reference is None and not required:
        return None
    need(reference is not None, 'INTAKE_RECORD_REQUIRED')
    path = file_ref(reference, base)
    value = json.loads(path.read_text(encoding='utf-8-sig'))
    need(isinstance(value, dict), 'INTAKE_RECORD_REQUIRED')
    record = IntakeRecord(value)
    record.base, record.path = path.parent, path
    return record


def _source_paths(record, base):
    result = []
    for item in record.get('sources', []):
        need(isinstance(item, dict) and item.get('role') in ('primary', 'reference', 'derived'),
             'INTAKE_SOURCE_ROLE_REQUIRED')
        if item.get('paywall_relevant') is False:
            need(item.get('role') != 'primary' and isinstance(item.get('purpose'), str)
                 and item['purpose'].strip(), 'PAYWALL_SOURCE_EXCLUSION_REASON_REQUIRED')
        result.append((file_ref(item, base), item))
    return result


def validate_intake(record, base=None, expected_project_id=None, expected_source=None):
    need(isinstance(record, dict) and record.get('protocol') == PROTOCOL, 'INTAKE_PROTOCOL_REQUIRED')
    base = _base(record, base)
    pid = record.get('project_id')
    need(isinstance(pid, str) and pid.strip(), 'INTAKE_PROJECT_ID_REQUIRED')
    if expected_project_id is not None:
        need(pid == expected_project_id, 'INTAKE_PROJECT_ID_MISMATCH')
    need(record.get('source_kind') in ('novel', 'script', 'video', 'existing'), 'INTAKE_SOURCE_KIND_REQUIRED')
    goals = record.get('goals')
    need(isinstance(goals, list) and goals and all(isinstance(g, str) and g in GOALS for g in goals)
         and len(goals) == len(set(goals)), 'INTAKE_GOALS_REQUIRED')
    scope = record.get('scope')
    need(isinstance(scope, dict) and isinstance(scope.get('description'), str)
         and scope['description'].strip(), 'INTAKE_SCOPE_REQUIRED')
    for key in ('episodes', 'source_episodes', 'production_episodes'):
        if key in scope:
            eps = scope[key]
            need(isinstance(eps, list) and eps and all(isinstance(e, str) and e.strip() for e in eps)
                 and len(eps) == len(set(eps)), 'INTAKE_EPISODE_SCOPE_INVALID:' + key)
            if key == 'production_episodes':
                need(len(episode_scope(eps)) == len(eps), 'INTAKE_PRODUCTION_EPISODES_DUPLICATE')
    need(isinstance(record.get('sources'), list) and record['sources'], 'INTAKE_SOURCES_REQUIRED')
    paths = _source_paths(record, base)
    need(any(row.get('role') == 'primary' for _, row in paths), 'INTAKE_PRIMARY_SOURCE_REQUIRED')
    need(len(paths) == len({str(p).casefold() for p, _ in paths}), 'INTAKE_SOURCE_DUPLICATE')
    if expected_source is not None:
        supplied = expected_source if isinstance(expected_source, (list, tuple)) else [expected_source]
        for item in supplied:
            path = file_ref(item, base) if isinstance(item, dict) else Path(item)
            if not path.is_absolute():
                path = base / path
            path = path.resolve()
            need(any(path == p for p, _ in paths), 'INTAKE_SOURCE_MISMATCH:' + str(path))
    return record


def episode_scope(values):
    """Compare output episode labels without changing stored or source IDs."""
    need(isinstance(values, (list, tuple, set)) and all(isinstance(v, str) and v.strip() for v in values),
         'INTAKE_EPISODE_SCOPE_INVALID')
    return {str(int(v)).zfill(2) if re.fullmatch('[0-9]+', v) and int(v) > 0 else v for v in values}


def _episode_number(value):
    if isinstance(value, str) and re.fullmatch('[0-9]+', value.strip()):
        return int(value.strip())
    return None


def _same_episode(left, right):
    left_number, right_number = _episode_number(left), _episode_number(right)
    if left_number is not None and right_number is not None:
        return left_number == right_number
    return left == right


def _separate_episode_numbers(record):
    scope = record.get('scope', {})
    wall = record.get('paywall') or {}
    boundary = wall.get('source_boundary') or {}
    resplit = wall.get('mapping_required') is True or any(
        boundary.get(key) and not _same_episode(boundary[key], wall.get(key))
        for key in ('last_free_episode', 'first_paid_episode'))
    return record.get('source_kind') == 'video' or 'source_episodes' in scope or bool(resplit)


def production_episodes(record):
    """Return adopted output episodes; source numbers never imply a resplit."""
    scope = record.get('scope', {})
    if 'production_episodes' in scope:
        return scope['production_episodes']
    if _separate_episode_numbers(record):
        return None
    return scope.get('episodes')


def allowed_actions(record):
    actions = {'finalize'}
    goals = record.get('goals', [])
    goals = [g for g in goals if isinstance(g, str)] if isinstance(goals, list) else []
    config = record.get('localization')
    config = config if isinstance(config, dict) else {}
    for goal in goals:
        actions.update(GOALS.get(goal, set()))
    if ((config.get('mode') == 'adapt' or record.get('source_kind') == 'video')
            and set(goals) & {'localization', 'assets', 'prompts', 'materials', 'binding', 'video', 'hd', 'final'}):
        actions.add('script')
    if record.get('source_kind') == 'existing' and set(goals) <= {'post', 'final'}:
        actions = {'analyze', 'post', 'finalize'}
    return actions


def _localization(record, base, action):
    if action in ('analyze', 'finalize'):
        return
    config = record.get('localization')
    need(isinstance(config, dict), 'INTAKE_LOCALIZATION_REQUIRED')
    need(config.get('mode') in ('preserve', 'relocate', 'adapt', 'not_applicable'),
         'INTAKE_LOCALIZATION_DECISION_REQUIRED')
    language = config.get('production_language')
    need(isinstance(language, str) and re.fullmatch('[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*', language),
         'INTAKE_PRODUCTION_LANGUAGE_REQUIRED')
    file_ref(config.get('decision'), base)
    if config['mode'] != 'not_applicable' or action in CREATIVE:
        need(isinstance(config.get('target_readers'), list) and config['target_readers']
             and all(isinstance(x, str) and x.strip() for x in config['target_readers']),
             'INTAKE_TARGET_READERS_REQUIRED')
        setting = config.get('setting')
        need(isinstance(setting, dict) and setting.get('country') and setting.get('period'),
             'INTAKE_STORY_SETTING_REQUIRED')
    if action == 'voice':
        need(isinstance(config.get('accent'), str) and config['accent'].strip(), 'INTAKE_ACCENT_REQUIRED')


def _paywall(record, base):
    paywall = record.get('paywall', {})
    need(isinstance(paywall, dict), 'PAYWALL_NOT_CONFIRMED')
    if paywall.get('status') == 'not_applicable':
        need(paywall.get('basis') == 'user', 'PAYWALL_EXPLICIT_NO_BOUNDARY_DECISION_REQUIRED')
        file_ref(paywall.get('decision'), base)
        return
    need(paywall.get('status') == 'confirmed', 'PAYWALL_NOT_CONFIRMED')
    scan = paywall.get('scan', {})
    need(isinstance(scan, dict) and scan.get('coverage') == 'complete', 'PAYWALL_SOURCE_NOT_FULLY_CHECKED')
    need(scan.get('finding') in ('found', 'not_found', 'ambiguous'), 'PAYWALL_SCAN_FINDING_REQUIRED')
    file_ref(scan.get('evidence'), base)
    primary = {str(p).casefold(): row['sha256'].lower() for p, row in _source_paths(record, base)
               if row.get('role') != 'derived' and row.get('paywall_relevant') is not False}
    checked = scan.get('sources', [])
    need(isinstance(checked, list) and checked, 'PAYWALL_SCANNED_SOURCES_REQUIRED')
    checked = {str(file_ref(row, base)).casefold(): row['sha256'].lower() for row in checked}
    need(all(checked.get(p) == digest for p, digest in primary.items()), 'PAYWALL_SOURCE_SCAN_STALE')
    need(scan.get('scope') == record.get('scope'), 'PAYWALL_SCOPE_SCAN_STALE')
    if paywall.get('basis') == 'source':
        need(scan['finding'] == 'found' and isinstance(scan.get('locations'), list)
             and scan['locations'] and all(isinstance(x, str) and x.strip() for x in scan['locations']),
             'PAYWALL_SOURCE_LOCATION_REQUIRED')
    else:
        need(paywall.get('basis') == 'user', 'PAYWALL_BASIS_REQUIRED')
        file_ref(paywall.get('decision'), base)
    for key in ('last_free_episode', 'first_paid_episode'):
        need(isinstance(paywall.get(key), str) and paywall[key].strip(), 'PAYWALL_BOUNDARIES_REQUIRED')
    last, first = (paywall[k] for k in ('last_free_episode', 'first_paid_episode'))
    last_number, first_number = _episode_number(last), _episode_number(first)
    need(not _same_episode(last, first), 'PAYWALL_BOUNDARIES_CONFLICT')
    if last_number is not None and first_number is not None and first_number != last_number + 1:
        distribution = paywall.get('distribution')
        need(isinstance(distribution, dict) and distribution.get('kind') == 'special'
             and isinstance(distribution.get('description'), str) and distribution['description'].strip(),
             'PAYWALL_SPECIAL_DISTRIBUTION_REQUIRED')
        file_ref(distribution.get('evidence'), base)
    source = paywall.get('source_boundary', {})
    changed = paywall.get('mapping_required') is True or (
        isinstance(source, dict) and any(source.get(k) and not _same_episode(source[k], paywall.get(k))
                                       for k in ('last_free_episode', 'first_paid_episode')))
    if changed:
        mapping = paywall.get('mapping')
        need(isinstance(mapping, list) and mapping, 'PAYWALL_PRODUCTION_MAPPING_REQUIRED')
        for row in mapping:
            need(isinstance(row, dict) and row.get('source_position') and row.get('production_episode')
                 and row.get('event'), 'PAYWALL_PRODUCTION_MAPPING_INVALID')
            file_ref(row.get('evidence'), base)
        need(any(_same_episode(row['production_episode'], paywall[k])
                 for row in mapping for k in ('last_free_episode', 'first_paid_episode')),
             'PAYWALL_PRODUCTION_MAPPING_MISMATCH')


def require_action(project, base, action, expected_source=None):
    record = load_intake(project, base)
    expected_id = project.get('project_id') if isinstance(project, dict) else None
    validate_intake(record, expected_project_id=expected_id, expected_source=expected_source)
    need(action in allowed_actions(record), 'GOAL_ACTION_NOT_ALLOWED:' + action)
    current_base = _base(record, base)
    if action != 'analyze':
        authorization = record.get('authorization', {})
        need(isinstance(authorization, dict) and isinstance(authorization.get('actions'), list)
             and action in authorization['actions'],
             'AUTHORIZATION_ACTION_REQUIRED:' + action)
        file_ref(authorization.get('evidence'), current_base)
    _localization(record, current_base, action)
    if action in CREATIVE:
        _paywall(record, current_base)
        if _separate_episode_numbers(record):
            need(production_episodes(record) is not None, 'INTAKE_PRODUCTION_EPISODES_REQUIRED')
    return record


def questions(record):
    result = []
    if not record.get('goals'):
        result.append({'id': 'goals', 'question': '这次需要执行到哪一步？'})
    if not record.get('sources') or not record.get('source_kind'):
        result.append({'id': 'sources', 'question': '目前有哪些小说、采用剧本、原片或已有制作成果？请提供本次采用材料及范围。'})
    config = record.get('localization')
    config = config if isinstance(config, dict) else {}
    needs_setting = bool(allowed_actions(record) & CREATIVE) or config.get('mode') not in (None, 'not_applicable')
    setting = config.get('setting', {})
    if (not config.get('production_language') or not config.get('mode') or not config.get('decision')
            or needs_setting and (not config.get('target_readers') or not isinstance(setting, dict)
                                  or not setting.get('country') or not setting.get('period'))):
        result.append({'id': 'localization', 'question': '面向哪些国家或地区、使用什么语言？本次保留原故事背景、迁入目标地区，还是进行创作改编？'})
    if allowed_actions(record) & CREATIVE:
        wall = record.get('paywall')
        wall = wall if isinstance(wall, dict) else {}
        scan = wall.get('scan')
        scan = scan if isinstance(scan, dict) else {}
        if wall.get('status') not in ('confirmed', 'not_applicable'):
            if scan.get('coverage') != 'complete':
                result.append({'id': 'source_scan', 'instruction': '先完整核采用来源及卡点标记；未查全不向用户声称没有，也不开始创作。'})
            elif scan.get('finding') == 'not_found':
                result.append({'id': 'paywall', 'question': '已核本次完整来源，未找到明确卡点。请说明卡点在哪一集，并明确最后免费集和首个付费集。'})
            elif scan.get('finding') == 'ambiguous':
                result.append({'id': 'paywall_meaning', 'question': '来源中的卡点集号已找到；它指最后免费集还是首个付费集？'})
            else:
                result.append({'id': 'paywall_record', 'instruction': '沿用已找到的卡点标记，核来源位置和制作集映射；不要重复问已明确的集号。'})
    return result


def check_intake(project, base=None, action=None, expected_source=None):
    blockers = []
    record = None
    try:
        record = load_intake(project, base)
        validate_intake(record, expected_project_id=project.get('project_id'), expected_source=expected_source)
        if action:
            require_action(project, base, action, expected_source)
    except (ValueError, OSError, TypeError, KeyError) as exc:
        blockers.append(str(exc))
    return {'status': 'BLOCKED' if blockers else 'READY', 'blockers': blockers,
            'goals': record.get('goals', []) if record else [],
            'allowed_actions': sorted(allowed_actions(record)) if record else [],
            'questions': questions(record) if record else [],
            'quality_verified_by_tool': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--record', required=True, type=Path)
    parser.add_argument('--action')
    args = parser.parse_args()
    record = IntakeRecord(json.loads(args.record.read_text(encoding='utf-8-sig')))
    record.base = args.record.resolve().parent
    result = check_intake(record, action=args.action)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(result['status'] == 'BLOCKED')


if __name__ == '__main__':
    raise SystemExit(main())
