"""Deterministic record guards, not signatures or proof of human/tool execution."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def concrete(value):
    return isinstance(value, str) and bool(value.strip())


def checked_evidence(ref, base):
    if not isinstance(ref, dict) or not concrete(ref.get('path')):
        raise ValueError('Nonempty local evidence path/sha256 required')
    path = Path(ref['path'])
    path = (path if path.is_absolute() else Path(base).parent / path).resolve()
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError('Evidence must be an existing nonempty file: ' + str(path))
    data=path.read_bytes()
    if not data.strip():
        raise ValueError('Evidence cannot contain whitespace only: '+str(path))
    if hashlib.sha256(data).hexdigest() != ref.get('sha256'):
        raise ValueError('Evidence bytes changed: ' + str(path))
    return path


def visual_skip_refs(item, project, resources, batch, base, actual):
    """Validate a waiver; character input use is identity reuse, never a visual pass."""
    visual = item.get('reviews', {}).get('visual', {})
    if (item.get('kind') not in ('character', 'prop') or
            visual.get('status') != 'not_applicable' or visual.get('skip_authorized') is not True or
            not isinstance(actual, str) or len(actual) != 64 or
            visual.get('subject_sha256') != actual or
            any(not concrete(visual.get(k)) for k in ('reviewer', 'scope', 'reason'))):
        raise ValueError('Explicit current-file character/prop waiver required')
    refs = [visual.get('evidence')]
    evidence = checked_evidence(refs[0], base)
    if visual['reason'] not in evidence.read_text(encoding='utf-8-sig'):
        raise ValueError('The actual skip request must occur in the evidence')
    rid = item['id']
    consumers = []
    for req in resources.get('requirements', []):
        plan = req.get('plan', {})
        if (rid in plan.get('identity_lock_resource_ids', []) or
                any(row.get('resource_id') == rid for row in plan.get('inputs', []))):
            consumers.append(req)
    req_ids = {req['id'] for req in consumers}
    if any(task.get('kind') != 'asset' and
           (rid in task.get('resource_ids', []) or req_ids.intersection(task.get('requirement_ids', [])))
           for task in batch.get('tasks', [])):
        raise ValueError('Visual waiver cannot authorize prompt/audio consumption')
    if consumers:
        if item['kind'] != 'character':
            raise ValueError('Only same-character identity inputs can reuse a waived base')
        for req in consumers:
            plan = req['plan']
            if (req.get('kind') != 'character' or req.get('entity_id') != item.get('entity_id') or
                    rid not in plan.get('identity_lock_resource_ids', []) or
                    not any(row.get('resource_id') == rid and concrete(row.get('purpose'))
                            for row in plan.get('inputs', []))):
                raise ValueError('Every consumer needs the same character identity lock and actual input purpose')
        technical = item.get('reviews', {}).get('technical', {})
        if (technical.get('status') != 'pass' or technical.get('subject_sha256') != actual or
                any(not concrete(technical.get(k)) for k in ('reviewer', 'scope')) or
                any(review.get('status') == 'fail' for review in item.get('reviews', {}).values())):
            raise ValueError('Character base requires current technical pass and no failed review')
        checked_evidence(technical.get('evidence'), base)
        refs.append(technical.get('evidence'))
        if item.get('selection') == 'candidate':
            if item.get('trial_allowed') is not True or 'trial_use' not in project.get('permissions', []):
                raise ValueError('Candidate base needs authorized current-batch trial use')
        elif item.get('selection') != 'adopted':
            raise ValueError('Rejected/held bases cannot be used')
    return refs


def expected_tool_paths(kind='asset_flow', stage='asset_inputs', unified=False):
    if kind not in ('asset_flow', 'asset_plan') or stage not in ('asset_inputs', 'pre_generate'):
        raise ValueError('No trusted stage adapter in this asset package: ' + str(kind) + '/' + str(stage))
    names = ['scripts/asset_flow.py', 'scripts/flow_core.py', 'scripts/asset_plan.py',
             'scripts/guards.py', 'scripts/media_check.py', 'scripts/asset_release.py', 'scripts/novel_direct.py', 'bundle-manifest.json', 'references/image-naming.md', 'references/novel-direct-assets.md', 'references/flow-protocol.json',
             'references/flow-protocol.md', 'references/asset-provenance.md',
             'references/script-intake.md', 'references/asset-standard.md',
             'references/localization/scripts/check_localization.py',
             'references/localization/SKILL.md', 'references/localization/references/concepts.md',
             'references/localization/references/workflow.md',
             'references/localization/references/language.md',
             'references/localization/references/regions.md',
             'references/localization/references/markets.md',
             'references/localization/references/sources.json',
             'references/character-scene-design.md', 'references/design-learning.md',
             'references/prompt-patterns.md', 'references/spanish-design.md',
             'references/latam-design.md', 'references/project-records.md',
             'SKILL.md', '开始使用.md', 'references/release-2.5.md', 'references/acceptance-scope.md',
             'references/vendor/mattpocock/grilling/SKILL.md',
             'references/vendor/mattpocock/grill-me/SKILL.md']
    if unified: names.extend(['scripts/workflow_intake.py', 'references/historical-producer-1.0.1.json', 'references/historical-producer-formal-2.json', 'references/historical-producers-unified.json'])
    return [ROOT / name for name in names]


def tool_inputs(kind='asset_flow', stage='asset_inputs', unified=False):
    return [{'path': str(p), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest()}
            for p in expected_tool_paths(kind, stage, unified)]


def verify_tool_inputs(rows, base, kind='asset_flow', stage='asset_inputs', unified=False):
    if not isinstance(rows, list):
        raise ValueError('Professional tool_inputs must be a list')
    actual = set()
    for row in rows:
        path = checked_evidence(row, base)
        actual.add((str(path).casefold(), row['sha256']))
    expected = {(str(p.resolve()).casefold(), hashlib.sha256(p.read_bytes()).hexdigest())
                for p in expected_tool_paths(kind, stage, unified)}
    if actual != expected or len(rows) != len(expected):
        raise ValueError('Professional tool/rule identity set differs from the trusted current adapter contract')


def verify_historical_producer(rows, unified=False):
    """Match one complete known producer role/digest set; never execute old code."""
    if not isinstance(rows, list):
        raise ValueError('Historical producer fingerprint is unavailable or incomplete')
    if unified:
        catalog = json.loads((ROOT / 'references/historical-producers-unified.json').read_text(encoding='utf-8'))
        if catalog.get('schema_version') != 1 or not isinstance(catalog.get('producers'), list) or not catalog['producers']:
            raise ValueError('Historical producer fingerprint is unavailable or incomplete')
        records = catalog['producers']
    else:
        records = [json.loads((ROOT / 'references' / filename).read_text(encoding='utf-8'))
                   for filename in ('historical-producer-1.0.1.json', 'historical-producer-formal-2.json')]
    known = []
    for data in records:
        roles = data.get('roles')
        if not isinstance(roles, dict) or not roles or not concrete(data.get('producer_version')):
            raise ValueError('Historical producer fingerprint is unavailable or incomplete')
        if not unified and data.get('schema_version') != 1:
            raise ValueError('Historical producer fingerprint is unavailable or incomplete')
        known.append((data['producer_version'], roles))
    if unified:
        for version, roles in known:
            if len(rows) != len(roles):
                continue
            seen = {}
            for row in rows:
                if not isinstance(row, dict) or not isinstance(row.get('path'), str):
                    break
                path = row['path'].replace('\\', '/').casefold()
                matches = [role for role in roles if path.endswith('/' + role.casefold())]
                role = max(matches, key=len) if matches else None
                if role is None or role in seen:
                    break
                seen[role] = row.get('sha256')
            else:
                if seen == roles:
                    return version
        raise ValueError('Historical producer role/digest set differs from known versions')
    if any(set(roles) != set(known[0][1]) for _, roles in known):
        raise ValueError('Historical producer role sets differ')
    if len(rows) != len(known[0][1]):
        raise ValueError('Historical producer fingerprint is unavailable or incomplete')
    seen = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('path'), str):
            raise ValueError('Historical producer role is invalid')
        path = row['path'].replace('\\', '/').casefold()
        matches = [role for role in known[0][1] if path.endswith('/' + role.casefold())]
        role = max(matches, key=len) if matches else None
        if role is None or role in seen:
            raise ValueError('Historical producer role differs from known versions')
        seen[role] = row.get('sha256')
    for version, roles in known:
        if seen == roles:
            return version
    raise ValueError('Historical producer role/digest set differs from known versions')


def dependency_scope(batch, task_ids):
    tasks = {t['id']: t for t in batch['tasks']}
    result = set(task_ids)
    if not result.issubset(tasks):
        raise ValueError('Unknown selected task')
    pending = list(result)
    while pending:
        for dep in tasks[pending.pop()]['depends_on']:
            if dep not in tasks:
                raise ValueError('Unknown dependency: ' + str(dep))
            if dep not in result:
                result.add(dep)
                pending.append(dep)
    return result
