#!/usr/bin/env python3
"""Bind the bundled governance tools to the installed project's real rules."""
import argparse
import hashlib
import json
from pathlib import Path
import re


STAGES = {
    'startup': [],
    'update': ['SETUP_UPDATE'],
    'controller': ['CONTROLLER'],
    'prompt': ['PROMPT'],
    'asset': ['ASSET'],
    'cast-plan': ['ASSET', 'CAST_PLAN'],
    'platform': ['EGO', 'DREAMA', 'JUMENG'],
    'edit': ['FFMPEG', 'SUBTITLE'],
}
ENTRIES = {
    'SETUP': ('novel-video-workflow-setup/SKILL.md', '工作流入口'),
    'SETUP_CORE': ('novel-video-workflow-setup/references/core.md', '跨模块核心规则'),
    'SETUP_CHECKS': ('novel-video-workflow-setup/references/checks.md', '检查和证据要求'),
    'SETUP_UPDATE': ('novel-video-workflow-setup/references/update.md', '更新与恢复'),
    'CONTROLLER': ('drama-novel-video-controller/SKILL.md', '项目总控'),
    'PROMPT': ('drama-prompt-generator/SKILL.md', '提示词专业入口'),
    'ASSET': ('drama-asset-workflow/SKILL.md', '资产专业入口'),
    'CAST_PLAN': ('drama-asset-workflow-cast-plan/SKILL.md', '人物方案入口'),
    'EGO': ('ego-browser/SKILL.md', '浏览器操作入口'),
    'DREAMA': ('dreama/SKILL.md', '剧梦接口入口'),
    'JUMENG': ('jumeng-storyboard-operator/SKILL.md', '剧梦分镜操作入口'),
    'FFMPEG': ('ffmpeg-skill/SKILL.md', '剪辑入口'),
    'SUBTITLE': ('fixed-two-line-subtitles/SKILL.md', '字幕入口'),
}


def init(project):
    project = Path(project).expanduser().resolve()
    config = json.loads((project / 'novel-video.config.json').read_text(encoding='utf-8-sig'))
    if config.get('schema_version') != 1:
        raise ValueError('Unsupported configuration schema')
    paths = {}
    for key in ('project_root', 'skills_root', 'temp_root', 'cache_root'):
        value = config.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError('Missing configured path: ' + key)
        p = Path(value).expanduser()
        paths[key] = (p if p.is_absolute() else project / p).resolve()
    if paths['project_root'] != project or paths['skills_root'] != project / '.agents' / 'skills':
        raise ValueError('Configured project_root or skills_root differs from installed project')
    def checked(relative):
        target = project / relative
        if not target.resolve().is_relative_to(project):
            raise ValueError('Path escapes project: ' + str(target))
        current = project
        for part in Path(relative).parts:
            if part in ('..', '.'):
                raise ValueError('Unsafe relative path: ' + str(relative))
            current = current / part
            if current.is_symlink() or (hasattr(current, 'is_junction') and current.is_junction()):
                raise ValueError('Linked project path is not accepted: ' + str(current))
        return target

    skills = paths['skills_root']
    manifest = json.loads(Path(__file__).with_name('catalog_manifest.json').read_text(encoding='utf-8-sig'))
    if manifest.get('schema_version') != 1:
        raise ValueError('Unsupported bundled governance manifest')
    mirror_owners = {'drama-asset-workflow', 'drama-asset-workflow-cast-plan', 'spain-tuiwen-adapter'}
    mirror_rows = [row for row in manifest['methods'] + manifest['objects']
                   if row['path'].split('/')[0] in mirror_owners
                   and '/references/localization/' in row['path']]
    if any('logical_origin' in row or 'mirror_entry' in row for row in mirror_rows):
        if any(not all(isinstance(row.get(k), str) and row[k].strip()
                       for k in ('logical_origin', 'mirror_entry', 'purpose')) for row in mirror_rows):
            raise ValueError('Every localization mirror row needs reviewed identity and purpose')
        canonical = [row for row in manifest['methods'] if row in mirror_rows and row.get('canonical_route') is True]
        if (len(canonical) != 1 or not canonical[0]['path'].endswith('/references/localization/SKILL.md')
                or any(row.get('canonical_route') is True for row in manifest['objects'])):
            raise ValueError('Exactly one canonical localization entry is required')
    def mirror_metadata(row):
        if 'logical_origin' not in row and 'mirror_entry' not in row:
            return {}
        owner, origin = row.get('mirror_entry'), row.get('logical_origin')
        if (not isinstance(owner, str) or not owner or not isinstance(origin, str)
                or not row['path'].startswith(owner + '/references/localization/')):
            raise ValueError('Invalid mirror identity: ' + row['id'])
        entry_path = checked(Path('.agents/skills') / owner / 'references/localization/SKILL.md')
        text = entry_path.read_text(encoding='utf-8-sig')
        front = re.match(r'\A---\s*\n(.*?)\n---', text, re.S)
        name = re.search(r'^name:\s*neutral-spanish-localization\s*$', front.group(1), re.M) if front else None
        version = re.search(r'^  version:\s*["\']?([^"\'\s]+)', front.group(1), re.M) if front else None
        if not name or not version or origin != 'neutral-spanish-localization@' + version.group(1):
            raise ValueError('Mirror identity differs from its actual entry: ' + row['id'])
        return {'logical_origin': origin, 'mirror_entry': owner}

    entries, stages = [], dict(STAGES)
    canonical_localization = []
    for row in manifest['methods']:
        path = checked(Path('.agents/skills') / row['path'])
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row['sha256']:
            raise ValueError('Bundled method missing or changed: ' + str(path))
        id_ = row['id']
        purpose = row.get('purpose', ENTRIES[id_][1] if id_ in ENTRIES else '仅在实际分支适用时读取的专业方法')
        if not isinstance(purpose, str) or not purpose.strip():
            raise ValueError('Invalid method purpose: ' + id_)
        entry = {'id': id_, 'path': str(path), 'status': 'active', 'purpose': purpose,
                 'metadata_carrier': 'catalog', 'version_note': '本包冻结字节 SHA256：' + row['sha256']}
        entry.update(mirror_metadata(row))
        if 'canonical_route' in row:
            if type(row['canonical_route']) is not bool:
                raise ValueError('Invalid canonical route: ' + id_)
            entry['canonical_route'] = row['canonical_route']
            if row['canonical_route']:
                if (not row.get('logical_origin') or not row.get('mirror_entry')
                        or not row['path'].endswith('/references/localization/SKILL.md')):
                    raise ValueError('Invalid canonical localization entry: ' + id_)
                canonical_localization.append(id_)
        if id_ not in ENTRIES:
            entry.update({'not_in_default_route': True, 'conditional': '仅上级技能本次实际分支需要时读取'})
            stages['condition:' + id_] = [id_]
        prompt_contract = row.get('prompt_contract_version')
        if prompt_contract is not None:
            if prompt_contract not in ('1.6.6-a', '1.6.7-a', 'ten-column/1'):
                raise ValueError('Unknown prompt contract version: ' + id_)
            entry['prompt_contract_version'] = prompt_contract
        elif path.is_relative_to(skills / 'drama-prompt-generator'):
            entry['prompt_contract_version'] = '1.6.7-a'
        entries.append(entry)
    if len(canonical_localization) > 1:
        raise ValueError('Multiple canonical localization entries')
    if canonical_localization:
        stages['localization'] = canonical_localization
    if set(ENTRIES) - {entry['id'] for entry in entries}:
        raise ValueError('Bundled entry manifest is incomplete')
    registry_data = {'schema_version': 1, 'objects': [], 'bindings': manifest['bindings']}
    for row in manifest['objects']:
        path = checked(Path('.agents/skills') / row['path'])
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row['sha256']:
            raise ValueError('Bundled reference missing or changed: ' + str(path))
        artifact_kind = row.get('artifact_kind', 'research_input')
        if artifact_kind not in ('research_input', 'runtime_path'):
            raise ValueError('Invalid reference artifact kind: ' + row['id'])
        obj = {'id': row['id'], 'path': str(path), 'sha256': row['sha256'],
            'status': 'active', 'object_type': 'file', 'artifact_kind': artifact_kind,
            'availability': 'available', 'purpose': row.get('purpose', '包内研究资料或模板；仅按引用语境使用，不提升为规则')}
        if not isinstance(obj['purpose'], str) or not obj['purpose'].strip():
            raise ValueError('Invalid reference purpose: ' + row['id'])
        obj.update(mirror_metadata(row))
        registry_data['objects'].append(obj)
    rules = checked('.novel-video/rules')
    catalog = checked('.novel-video/rules/当前规则清单.json')
    registry = checked('.novel-video/rules/reference_registry.json')
    always = ['SETUP', 'SETUP_CORE', 'SETUP_CHECKS']
    data = {'schema_version': 1, 'publication_status': 'active', 'scope_root': str(project),
            'id_policy': 'opaque_sparse', 'entries': entries, 'always': always,
            'required_for_every_task': always, 'stages': stages,
            'required_by_stage': stages, 'projects': {}, 'closed_paths': [str(project / '.novel-video' / '废案')],
            'reference_registry': str(registry)}
    if catalog.exists() != registry.exists():
        raise ValueError('Existing catalog or registry is unpaired; preserve and reconcile it')
    if catalog.exists():
        if (json.loads(catalog.read_text(encoding='utf-8-sig')) != data or
                json.loads(registry.read_text(encoding='utf-8-sig')) != registry_data):
            raise ValueError('Existing catalog or registry differs; preserve and reconcile it')
        return {'status': 'CURRENT_CATALOG', 'catalog': str(catalog), 'scope_root': str(project),
                'registry': str(registry), 'stages': list(stages)}
    rules.mkdir(parents=True, exist_ok=True)
    checked('.novel-video/rules/当前规则清单.json')
    checked('.novel-video/rules/reference_registry.json')
    created = []
    try:
        for target, content in ((registry, registry_data), (catalog, data)):
            with target.open('x', encoding='utf-8') as f:
                created.append(target)
                json.dump(content, f, ensure_ascii=False, indent=2)
                f.write('\n')
    except BaseException:
        for target in reversed(created):
            target.unlink()
        raise
    return {'status': 'CURRENT_CATALOG', 'catalog': str(catalog), 'scope_root': str(project),
            'registry': str(registry), 'stages': list(stages)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['init'])
    parser.add_argument('--project', required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(init(args.project), ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({'status': 'BLOCKED', 'error': str(exc)}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
