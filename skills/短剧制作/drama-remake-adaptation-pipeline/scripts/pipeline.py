"""Five user gates; versioned specialist handoffs and scoped repairs through editing."""
import argparse
import contextlib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid
import zipfile
from html.parser import HTMLParser
from xml.etree import ElementTree

STAGES = ('analysis', 'script', 'assets', 'prompts', 'bgm')
LABELS = ('原片分析与改编方案', '西语剧本', '资产制作', '分镜提示词', 'BGM候选')
REQUIRED = {
    'analysis': ('source_analysis', 'source_map', 'localization_proposal', 'adaptation_plan'),
    'script': ('spanish_docx', 'bilingual_docx', 'asset_proposal', 'source_map'),
    'assets': ('asset_inventory', 'actual_assets', 'code_map'),
    'prompts': ('prompt_project', 'prompt_html', 'segment_asset_maps', 'voice_design', 'bgm_direction'),
    'bgm': ('candidate_overview', 'tracks', 'emotion_cues', 'music_regions', 'candidate_json'),
}
VIDEO_SUFFIXES = {'.mp4', '.mov', '.mkv', '.webm', '.m4v', '.avi'}
PACKAGE_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_ROOT = PACKAGE_ROOT / 'scripts/governance'
GATE_TOOL = WORKFLOW_ROOT / 'workflow_gate.py'
SOURCE_ROOT = PACKAGE_ROOT.parent
PROJECTS_ROOT = PACKAGE_ROOT.parent / 'projects'
CONTRACT_VERSION = '1.6.7-a'
BRANCH_ID = 'controlled-remake'
STATE_NAME = 'adaptation-pipeline.json'
LOCK_NAME = 'adaptation-pipeline.lock'
POLICY = PACKAGE_ROOT / 'references/adaptation-policy.md'
RUNTIME = PACKAGE_ROOT / 'references/runtime.json'
RUNTIME_CONFIG = json.loads(RUNTIME.read_text(encoding='utf-8-sig')) if RUNTIME.exists() else {}


def selected_skills_root():
    """Reuse the workflow resolver while preserving the logical junction entrance."""
    config = os.environ.get('NOVEL_VIDEO_CONFIG')
    logical = Path(__file__).absolute().parents[2]
    root = (Path(config).expanduser().absolute().parent / '.agents/skills' if config else
            Path(os.environ['NOVEL_VIDEO_SKILLS_ROOT']).expanduser().absolute() if os.environ.get('NOVEL_VIDEO_SKILLS_ROOT') else
            logical if logical.name.lower() == 'skills' else
            Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex').expanduser().absolute() / 'skills')
    path = root / 'novel-video-workflow-setup/scripts/skills_root.py'
    if not path.is_file():
        raise ValueError('SKILLS_ROOT_DEPENDENCY_UNAVAILABLE:' + str(path))
    spec = importlib.util.spec_from_file_location('remake_selected_skills_root', path)
    resolver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(resolver)
    return resolver.skills_root(__file__)


if RUNTIME_CONFIG.get('projects_root'):
    value = Path(RUNTIME_CONFIG['projects_root'])
    PROJECTS_ROOT = (value if value.is_absolute() else PACKAGE_ROOT / value).resolve()
if RUNTIME_CONFIG.get('prompt_root') or RUNTIME_CONFIG.get('skill_roots', {}).get('drama-prompt-generator'):
    value = Path(RUNTIME_CONFIG.get('prompt_root') or RUNTIME_CONFIG['skill_roots']['drama-prompt-generator'])
    PROMPT_ROOT = (value if value.is_absolute() else PACKAGE_ROOT / value).resolve()
else:
    PROMPT_ROOT = selected_skills_root() / 'drama-prompt-generator'
# Retired packages are archives, never execution or continuation sources.
LEGACY_PACKAGES = ()
OPERATIONS = ('binding', 'generation', 'roughcut', 'sound')
ROUTES = {'binding': 'dreama', 'generation': 'dreama',
          'roughcut': 'jy-sound-workflow -> jy-reference-roughcut-subtitles',
          'sound': 'jy-sound-workflow'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def skill_metadata(path):
    text = Path(path).read_text(encoding='utf-8-sig')
    header = re.match(r'\A---\n(.*?)\n---(?:\n|$)', text, re.S)
    block = re.search(r'(?m)^metadata:\s*\n((?:[ \t]+[^\n]*(?:\n|$))*)', header[1]) if header else None
    values = dict(re.findall(r'(?m)^  (version|revision):\s*["\']?([^"\'\s]+)', block[1])) if block else {}
    if header and 'version' not in values:
        version = re.search(r'(?m)^version:\s*["\']?([^"\'\s]+)', header[1])
        if version:
            values['version'] = version[1]
    return {'version': values.get('version'),
            'revision': int(values['revision']) if values.get('revision', '').isdigit() else None}


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def snapshot(paths):
    result = {}
    for value in paths:
        path = Path(value).resolve()
        require(path.is_file() and path.stat().st_size > 0, 'MISSING_OR_EMPTY_FILE:' + str(path))
        result[str(path)] = sha(path)
    return result


def changed(files, cache=None):
    cache = {} if cache is None else cache
    result = []
    for value, digest in files.items():
        path = Path(value)
        key = os.path.normcase(str(path.resolve()))
        if key not in cache:
            cache[key] = sha(path) if path.is_file() else None
        if cache[key] != digest:
            result.append(value)
    return result


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def owned(root, path):
    path = Path(path).resolve()
    require(path != root and root in path.parents, 'PATH_OUTSIDE_PROJECT:' + str(path))
    return path


def validate_root(root, new=False):
    root = Path(root).resolve()
    roots = (PROJECTS_ROOT.resolve(),) if new else (PROJECTS_ROOT.resolve(), *(
        package.parent / 'projects' for package in LEGACY_PACKAGES))
    require(any(parent in root.parents for parent in roots),
            'USE_ISOLATED_PROJECTS_ROOT:' + str(PROJECTS_ROOT))
    for directory in ('downloads', 'work', 'outputs'):
        owned(root, root / directory)
    require(not any((root / 'work' / name).exists() for name in ('pipeline.json', 'pipeline.lock')),
            'LEGACY_STATE_OR_LOCK_PRESENT:use a fresh isolated project')
    for name in (STATE_NAME, LOCK_NAME):
        owned(root, root / 'work' / name)
    return root


def validate_state(state, root=None):
    require(state.get('branch_id') == BRANCH_ID, 'WRONG_OR_MISSING_BRANCH')
    require(state.get('source_evidence_contract') in (None, 'remake-source-evidence/1'),
            'UNKNOWN_SOURCE_EVIDENCE_CONTRACT')
    require(state.get('reconstruction_review_contract') in (None, 'remake-generated-comparison/1'),
            'UNKNOWN_RECONSTRUCTION_REVIEW_CONTRACT')
    stored_root = state.get('project_root')
    require(isinstance(stored_root, str) and Path(stored_root).is_absolute(), 'PROJECT_ROOT_BINDING_REQUIRED')
    root = validate_root(root if root is not None else stored_root)
    require(os.path.normcase(str(root)) == os.path.normcase(str(Path(stored_root).resolve())),
            'PROJECT_ROOT_MISMATCH')
    require(re.fullmatch(r'[0-9a-f]{32}', str(state.get('project_id', ''))), 'PROJECT_ID_REQUIRED')
    require(state.get('workflow_contract_version') == CONTRACT_VERSION, 'NINE_COLUMN_CONTRACT_REQUIRED')
    bindings = [{str(POLICY.resolve()), str(Path(__file__).resolve())}, *[{str((package / 'references/adaptation-policy.md').resolve()),
                 str((package / 'scripts/pipeline.py').resolve())}
                for package in LEGACY_PACKAGES]]
    require(set(state.get('branch_policy', {})) in bindings,
            'BRANCH_POLICY_BINDING_REQUIRED')
    return root


def required_inputs(state, stage):
    """Bind the adopted upstream artifacts to the existing professional gate, without another review."""
    paths = set(state['sources']) | {path for path in state['branch_policy'] if not tool_path(path)}
    upstream = {
        'script': ('analysis',), 'assets': ('analysis', 'script'),
        'prompts': ('analysis', 'script', 'assets'), 'bgm': ('analysis', 'script', 'prompts'),
    }.get(stage, ())
    for key in upstream:
        require(state['stages'][key]['status'] == 'accepted', 'ADOPTED_UPSTREAM_NOT_ACCEPTED:' + key)
        for values in state['stages'][key]['deliverables'].values():
            paths.update(values)
    return paths


@contextlib.contextmanager
def locked(root):
    root = validate_root(root)
    path = root / 'work' / LOCK_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        stream.write(str(os.getpid()))
    try:
        yield
    finally:
        path.unlink()


def video_files(path):
    path = Path(path).resolve()
    files = [path] if path.is_file() else sorted(
        (p for p in path.rglob('*') if p.is_file() and p.suffix.lower() in VIDEO_SUFFIXES),
        key=lambda p: tuple(int(t) if t.isdigit() else t.lower() for t in re.split(r'(\d+)', str(p))))
    require(files and all(p.suffix.lower() in VIDEO_SUFFIXES for p in files), 'NO_SOURCE_VIDEOS')
    return files


def selected_videos(path, episodes=None):
    files = video_files(path)
    if episodes is None:
        return files
    base = Path(path).resolve()
    by_id = {str(p.relative_to(base)) if base.is_dir() else p.name: p for p in files}
    require(episodes and len(episodes) == len(set(episodes)), 'NONEMPTY_UNIQUE_EPISODES_REQUIRED')
    require(set(episodes).issubset(by_id), 'SELECTED_EPISODE_MISSING')
    return [p for key, p in by_id.items() if key in episodes]


def current(state):
    return next((key for key in STAGES if state['stages'][key]['status'] != 'accepted'), None)


def stale(state):
    validate_state(state)
    cache = {}
    problems = changed(state['sources'], cache)
    problems.extend(changed({k: v for k, v in state['branch_policy'].items() if not tool_path(k)}, cache))
    try:
        videos = sorted(map(str, selected_videos(state['video_input'], state.get('selection'))))
    except (ValueError, OSError):
        videos = []
    if videos != state['video_paths']:
        problems.append('SOURCE_VIDEO_SET_CHANGED')
    for key in STAGES:
        record = state['stages'][key]
        if record['status'] in ('awaiting_user_review', 'accepted'):
            problems.extend(changed(content_files(record), cache))
            if record.get('approval'):
                problems.extend(changed(record['approval']['files'], cache))
    for record in state.get('operations', {}).values():
        if record.get('status') == 'verified':
            problems.extend(changed(record['files'], cache))
    return sorted(set(problems))


def tool_path(value):
    """Legacy mixed snapshots: only known execution/rule locations are tools."""
    path = Path(value).resolve()
    installed = Path(os.environ.get('CODEX_HOME', str(Path.home() / '.codex'))) / 'skills'
    roots = (installed.resolve(), SOURCE_ROOT.resolve(), WORKFLOW_ROOT.resolve())
    roots += tuple(Path(value).resolve() for value in RUNTIME_CONFIG.get('skill_roots', {}).values())
    packages = (PACKAGE_ROOT.resolve(), PROMPT_ROOT.resolve(), *LEGACY_PACKAGES)
    if any(root in path.parents for root in roots):
        return True
    return any(root in path.parents and path != root / 'references/adaptation-policy.md'
               for root in packages)


def content_files(record):
    return record.get('content_files', {k: v for k, v in record.get('files', {}).items() if not tool_path(k)})


def pinned_tools(state):
    result = {k: v for k, v in state['branch_policy'].items() if tool_path(k)}
    result.update(state.get('controller_tools', {}))
    for record in state['stages'].values():
        if record.get('status') in ('accepted', 'awaiting_user_review'):
            result.update(record.get('tool_files', {k: v for k, v in record.get('files', {}).items() if tool_path(k)}))
    for record in state.get('operations', {}).values():
        result.update(record.get('tool_files', {}))
    return result


def tool_changes(state):
    return changed(pinned_tools(state))


def tools_current(state):
    require(not tool_changes(state), 'TOOL_VERSION_CHANGED:revalidate-tools; content approval is retained')
    require(state.get('controller_tools'), 'CONTROLLER_ADOPTION_REQUIRED:revalidate-tools')


def content_snapshot(state):
    result = dict(state['sources'])
    result.update({k: v for k, v in state['branch_policy'].items() if not tool_path(k)})
    for record in state['stages'].values():
        if record.get('status') in ('accepted', 'awaiting_user_review'):
            result.update(content_files(record))
            result.update(record.get('approval', {}).get('files', {}))
    for record in state.get('operations', {}).values():
        if record.get('status') == 'verified':
            result.update(record['files'])
    return result


def gate(contract, state, tool=GATE_TOOL):
    require(Path(tool).resolve() == GATE_TOOL.resolve(), 'USE_CURRENT_WORKFLOW_GATE')
    proc = subprocess.run([sys.executable, '-B', str(tool), 'check', '--contract', str(contract),
                           '--state', str(state), '--action', 'deliver'], capture_output=True,
                           encoding='utf-8', errors='replace', timeout=60)
    require(proc.returncode == 0, 'PROFESSIONAL_GATE_FAILED:' + proc.stdout + proc.stderr)


def resolve(base, value):
    path = Path(value)
    return (base / path).resolve() if not path.is_absolute() else path.resolve()


def prompt_dependencies():
    # Pin the release-local entry and route validator, never the shared installation.
    required = [PROMPT_ROOT / name for name in
                ('SKILL.md', 'scripts/prompt_workflow.py', 'scripts/remake_contract.py', 'scripts/doctor.py')]
    return sorted(set(required + specialist_files(PROMPT_ROOT)))

def verify_prompt_delivery(project, html, delivery_state):
    project, html, delivery_state = (Path(x).resolve() for x in (project, html, delivery_state))
    require(html.name == '00_提示词.html', 'PROMPT_NATIVE_HTML_REQUIRED')
    checker = PROMPT_ROOT / 'scripts' / 'prompt_workflow.py'
    result = subprocess.run([sys.executable, '-B', str(checker), 'verify-delivery', '--project', str(project),
                             '--state', str(delivery_state), '--out', str(html.parent)], capture_output=True,
                            text=True, encoding='utf8', env=dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8'), timeout=120)
    require(result.returncode == 0, 'PROMPT_DELIVERY_VERIFY_FAILED:' + result.stdout[:500] + result.stderr[:500])
    report = json.loads(result.stdout)
    require(report.get('status') == 'NATIVE_DELIVERY_CURRENT' and Path(report.get('html_path','')).resolve() == html
            and report.get('html_sha256') == sha(html) and report.get('project_sha256') == sha(project)
            and report.get('state_sha256') == sha(delivery_state), 'PROMPT_DELIVERY_IDENTITY_MISMATCH')
    return report


def skill_root(name):
    """Use the selected runtime entrance, never a similarly named older source copy."""
    configured = RUNTIME_CONFIG.get('skill_roots', {}).get(name)
    if configured:
        path = Path(configured)
        return (path if path.is_absolute() else PACKAGE_ROOT / path).resolve()
    if name == 'localization':
        return skill_root('drama-asset-workflow') / 'references/localization'
    selected = selected_skills_root() / name
    # These optional finishing skills are not shipped in the portable package.
    if name in ('documents', 'jy-sound-workflow', 'jy-reference-roughcut-subtitles') and not selected.exists():
        return Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex') / 'skills' / name
    return selected


def specialist_files(root):
    """Track executable rules and templates so a helper-only update remains visible."""
    root = Path(root)
    return sorted(p for p in root.rglob('*') if p.is_file()
                  and p.suffix.lower() in ('.md', '.py', '.json', '.yaml', '.yml', '.html', '.cmd', '.ps1', '.sh',
                                           '.txt', '.js', '.cjs', '.mjs', '.toml')
                  and not {'tests', '__pycache__', '.git'}.intersection(p.relative_to(root).parts))


def stage_skills(stage, asset_mode='production'):
    return {
        'analysis': [PACKAGE_ROOT, skill_root('ffmpeg-skill'), skill_root('hit-drama-novel-adapter')],
        'script': [skill_root('hit-drama-novel-adapter'), skill_root('localization'), skill_root('documents')],
        'assets': [skill_root('drama-asset-workflow-cast-plan' if asset_mode == 'cast_plan' else 'drama-asset-workflow')],
        'prompts': [PROMPT_ROOT], 'bgm': [skill_root('jy-sound-workflow')],
    }[stage]


def evidence_module(name):
    path = Path(__file__).with_name(name + '.py')
    require(path.is_file(), 'REMAKE_EVIDENCE_CHECKER_REQUIRED:' + name)
    spec = importlib.util.spec_from_file_location('remake_' + name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def validate_stage_source_map(path, project_id, stage, *, evidence_required=False, expected_videos=None):
    mapping = read(path)
    require(isinstance(mapping, dict) and mapping.get('protocol') == 'remake-source-map/1',
            'STAGE_SOURCE_MAP_PROTOCOL_REQUIRED:' + stage)
    require(mapping.get('project_id') == project_id, 'STAGE_SOURCE_MAP_PROJECT_ID_MISMATCH:' + stage)
    require(mapping.get('stage') == stage, 'STAGE_SOURCE_MAP_STAGE_MISMATCH:' + stage)
    if stage == 'analysis':
        return evidence_module('source_evidence').validate_source_evidence(
            mapping, path, project_id=project_id, expected_videos=expected_videos,
            required=evidence_required)
    return {'status': 'STAGE_IDENTITY_CHECKED', 'files': []}


def validate_current_parent_maps(project_id, mapping, map_path, stage_refs):
    """Compare current stage refs to both actual bytes and prompt parent refs."""
    parents = mapping.get('parent_maps')
    require(isinstance(parents, list), 'PROMPT_ACCEPTED_PARENT_MAP_REQUIRED')
    for stage in ('analysis', 'script'):
        refs = stage_refs.get(stage)
        require(isinstance(refs, list) and refs, 'PROMPT_ACCEPTED_PARENT_MAP_REQUIRED:' + stage)
        for ref in refs:
            path = Path(ref['path']).resolve()
            matches = [row for row in parents if isinstance(row, dict) and row.get('role') == 'source_map'
                       and isinstance(row.get('path'), str) and resolve(map_path.parent, row['path']) == path]
            require(matches, 'PROMPT_ACCEPTED_PARENT_MAP_REQUIRED:' + str(path))
            digest = ref.get('sha256')
            require(digest and any(row.get('sha256') == digest for row in matches) and sha(path) == digest,
                    'PROMPT_ACCEPTED_PARENT_MAP_VERSION_MISMATCH:' + str(path))
            validate_stage_source_map(path, project_id, stage)


def validate_prompt_parent_maps(state, mapping, map_path):
    stage_refs = {}
    for stage in ('analysis', 'script'):
        accepted = state['stages'][stage]
        require(accepted.get('status') == 'accepted', 'ADOPTED_UPSTREAM_NOT_ACCEPTED:' + stage)
        stage_refs[stage] = [{'path': value, 'sha256': accepted['files'].get(str(Path(value).resolve()))}
                             for value in accepted.get('deliverables', {}).get('source_map', [])]
    validate_current_parent_maps(state['project_id'], mapping, map_path, stage_refs)


def professional_dependencies(state):
    """Reuse only current gate snapshots, never obsolete check_history versions."""
    result = {}
    reads = state.get('reads', {})
    for record in [reads, *state.get('checks', {}).values()]:
        for field in ('inputs', 'outputs', 'evidence_files', 'summary_files'):
            result.update(record.get(field, {}))
        for rule in record.get('rules', {}).values():
            result[rule['path']] = rule['sha256']
    context = reads.get('reading_context') or {}
    for field in ('catalog', 'plan'):
        if field in context:
            result[context[field]] = context[field + '_sha256']
    require(not changed(result), 'PROFESSIONAL_DEPENDENCY_CHANGED')
    return result


def review_reference(base, ref):
    """Read an existing record or a section of a shared ledger without copying it."""
    path = resolve(base, ref['path'] if isinstance(ref, dict) else ref)
    pointer = ref.get('pointer', '') if isinstance(ref, dict) else ''
    value = read(path)
    require(not pointer or pointer.startswith('/'), 'REVIEW_POINTER_INVALID')
    for part in pointer.split('/')[1:]:
        token = part.replace('~1', '/').replace('~0', '~')
        value = value[int(token)] if isinstance(value, list) else value[token]
    require(isinstance(value, dict), 'REVIEW_RECORD_MUST_BE_OBJECT')
    return path, pointer, value


def review_passed(review):
    items = review.get('items', [])
    if any(row.get('status', '').upper() not in ('PASS', 'NA') for row in items):
        return False
    explicit = str(review.get('status', '')).upper()
    observations = review.get('observation') or any(row.get('observation') for row in items)
    native = review.get('subject_sha256') and isinstance(review.get('findings'), list) and review.get('evidence')
    return bool(review.get('reviewer') and (explicit == 'PASS' or (not explicit and items))
                and (observations or native))


class DocumentHTMLParser(HTMLParser):
    has_document = False

    def handle_starttag(self, tag, attrs):
        self.has_document = self.has_document or tag == 'html'


def check_container(role, path):
    """Cheap role/container checks; semantic, layout and full media QA stay in specialist tools."""
    require(path.is_file() and path.stat().st_size > 0, 'MISSING_OR_EMPTY_FILE:' + str(path))
    if role in ('spanish_docx', 'bilingual_docx'):
        try:
            with zipfile.ZipFile(path) as archive:
                document = ElementTree.fromstring(archive.read('word/document.xml'))
            require(document.tag.endswith('}document'), 'WORD_DOCUMENT_ROOT_INVALID')
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError):
            raise ValueError('DOCX_CONTAINER_REQUIRED:' + str(path))
    elif role == 'actual_assets':
        with path.open('rb') as stream:
            prefix = stream.read(16)
        require(prefix.startswith((b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff', b'GIF87a', b'GIF89a', b'BM', b'II*\x00', b'MM\x00*'))
                or (prefix[:4] == b'RIFF' and prefix[8:12] == b'WEBP'), 'IMAGE_CONTAINER_REQUIRED:' + str(path))
    elif role == 'prompt_project':
        project = read(path)
        require(isinstance(project, dict), 'PROMPT_PROJECT_OBJECT_REQUIRED')
        require(project.get('workflow_contract_version') == CONTRACT_VERSION, 'PROMPT_PROJECT_CONTRACT_REQUIRED')
        remake = project.get('remake', {})
        require(isinstance(remake, dict) and remake.get('protocol') == 'remake-routing/1',
                'PROMPT_REMAKE_ROUTING_REQUIRED')
        source_map = remake.get('source_map', {})
        require(isinstance(source_map, dict) and source_map.get('path') and source_map.get('sha256'),
                'PROMPT_SOURCE_MAP_REFERENCE_REQUIRED')
        require(sha(resolve(path.parent, source_map['path'])) == source_map['sha256'],
                'PROMPT_SOURCE_MAP_CHANGED')
    elif role in ('prompt_html', 'character_plan'):
        html = path.read_text(encoding='utf-8-sig')
        parser = DocumentHTMLParser()
        parser.feed(html)
        require(parser.has_document, 'HTML_DOCUMENT_REQUIRED:' + str(path))
    elif role == 'candidate_json':
        value = read(path)
        require(isinstance(value, dict) and value.get('schema_version') == 1 and
                all(name in value for name in ('sources', 'pools', 'tracks', 'emotion_cues', 'music_regions', 'summary', 'limitations')),
                'BGM_CANDIDATE_SCHEMA_REQUIRED:' + str(path))


def submit(state, root, stage, manifest_path):
    root = validate_state(state, root)
    require(not stale(state), 'INPUTS_OR_ACCEPTED_VERSION_CHANGED:run status, then revise')
    tools_current(state)
    require(current(state) == stage, 'STAGE_NOT_CURRENT')
    record = state['stages'][stage]
    require(record['status'] == 'working', 'REVISE_BEFORE_RESUBMIT')
    path = owned(root, manifest_path)
    manifest = read(path)
    require(manifest.get('stage') == stage, 'MANIFEST_STAGE_MISMATCH')
    coverage = manifest.get('coverage', [])
    require(isinstance(coverage, list) and len(coverage) == len(set(coverage))
            and set(coverage) == set(state['scope']), 'WHOLE_BATCH_COVERAGE_REQUIRED')
    require(manifest.get('open_issues') == [], 'OPEN_ISSUES_MUST_BE_CLOSED')
    base = path.parent
    files = [path]
    if manifest.get('unit_map'):
        files.append(bound_file(root, base, manifest['unit_map']))
    outputs = []
    deliverables = manifest.get('deliverables', {})
    require(isinstance(deliverables, dict), 'DELIVERABLES_MUST_BE_OBJECT')
    asset_mode = manifest.get('asset_mode', 'production') if stage == 'assets' else 'production'
    require(asset_mode in ('production', 'cast_plan'), 'UNKNOWN_ASSET_MODE')
    if asset_mode == 'cast_plan':
        require(deliverables.get('character_plan'), 'CHARACTER_PLAN_REQUIRED')
        require(manifest.get('deferred_images') and isinstance(manifest['deferred_images'], list)
                and all(isinstance(row, str) and row.strip() for row in manifest['deferred_images']),
                'DEFERRED_IMAGE_IDENTITIES_REQUIRED')
    for role in REQUIRED[stage]:
        values = deliverables.get(role)
        require(isinstance(values, list) and (values or (role == 'actual_assets' and asset_mode == 'cast_plan')),
                'DELIVERABLE_REQUIRED:' + role)
    for role, values in deliverables.items():
        require(isinstance(values, list) and (values or (role == 'actual_assets' and asset_mode == 'cast_plan')),
                'DELIVERABLE_LIST_REQUIRED:' + role)
        for value in values:
            output = resolve(base, value)
            if role != 'actual_assets':
                owned(root, output)
            check_container(role, output)
            if role == 'source_map' and stage in ('analysis', 'script'):
                source_check = validate_stage_source_map(output, state['project_id'], stage,
                    evidence_required=True,
                    expected_videos=[{'path': value, 'sha256': state['sources'][value]}
                                     for value in state.get('video_paths', [])])
                if stage == 'analysis':
                    require(source_check.get('coverage_verified') is True, 'SOURCE_EVIDENCE_REQUIRED')
                files.extend(Path(value) for value in source_check.get('files', []))
            if role == 'prompt_project':
                project = read(output)
                require(project.get('project_id') == state['project_id'], 'PROMPT_PROJECT_ID_MISMATCH')
                source_map = project['remake']['source_map']
                map_path = owned(root, resolve(output.parent, source_map['path']))
                mapping = read(map_path)
                require(isinstance(mapping, dict) and mapping.get('project_id') == state['project_id'],
                        'PROMPT_SOURCE_MAP_PROJECT_ID_MISMATCH')
                validate_prompt_parent_maps(state, mapping, map_path)
                files.append(map_path)
            outputs.append(output)
    files.extend(outputs)
    native_delivery = None
    if stage == 'prompts':
        projects, htmls = deliverables['prompt_project'], deliverables['prompt_html']
        require(len(projects) == len(htmls) == 1, 'ONE_NATIVE_PROMPT_DELIVERY_REQUIRED')
        project_path, html_path = resolve(base, projects[0]), resolve(base, htmls[0])
        delivery_state = bound_file(root, base, manifest.get('prompt_delivery_state'))
        verify_prompt_delivery(project_path, html_path, delivery_state)
        files.append(delivery_state)
        native_delivery = {'project':str(project_path),'html':str(html_path),'delivery_state':str(delivery_state)}
    reviews = manifest.get('reviews', {})
    identities = set()
    loaded = {}
    for phase in ('first', 'second', 'independent', 'final'):
        review_path, pointer, review = review_reference(base, reviews[phase])
        owned(root, review_path)
        identities.add((os.path.normcase(str(review_path)), pointer))
        loaded[phase] = review
        items = review.get('items', [])
        require(isinstance(items, list) and all(isinstance(row, dict) and
                str(row.get('status', '')).upper() in ('PASS', 'NA') for row in items),
                'ACTUAL_REVIEW_REQUIRED:' + phase)
        require('status' not in review or str(review['status']).upper() == 'PASS',
                'ACTUAL_REVIEW_REQUIRED:' + phase)
        if phase != 'independent':
            require(review_passed(review), 'ACTUAL_REVIEW_REQUIRED:' + phase)
        files.append(review_path)
        if review.get('evidence') and isinstance(review['evidence'], dict):
            evidence = review['evidence']
            evidence_path = resolve(review_path.parent, evidence['path'])
            require(sha(evidence_path) == evidence['sha256'], 'REVIEW_EVIDENCE_CHANGED:' + phase)
            files.append(evidence_path)
    independent = loaded['independent']
    subjects = {row['subject_sha256'] for row in loaded.values() if row.get('subject_sha256')}
    require(len(subjects) <= 1, 'REVIEW_SUBJECT_VERSION_MISMATCH')
    authors = {loaded[phase]['reviewer'] for phase in ('first', 'second')}
    if independent.get('functions'):
        require(independent.get('subject_sha256'), 'INDEPENDENT_SUBJECT_REQUIRED')
        for function in independent['functions']:
            reviewers = set(function.get('reviewers', []))
            require(len(reviewers) == 2 and reviewers - authors, 'INDEPENDENT_REVIEWER_REQUIRED')
            points = function.get('points', [])
            require(points and not function.get('blocking_issues') and
                    all(row.get('root') == row.get('buddy') == 'agree' for row in points)
                    and function.get('acceptance_satisfied', True) is True,
                    'INDEPENDENT_CONSENSUS_REQUIRED')
            independent_path, _, _ = review_reference(base, reviews['independent'])
            for name in ('root_initial', 'buddy_initial', 'discussion'):
                ref = function[name]
                evidence_path = owned(root, resolve(independent_path.parent, ref['path']))
                require(sha(evidence_path) == ref['sha256'], 'INDEPENDENT_EVIDENCE_CHANGED')
                files.append(evidence_path)
    else:
        require(review_passed(independent), 'ACTUAL_REVIEW_REQUIRED:independent')
        require(independent['reviewer'] not in authors, 'INDEPENDENT_REVIEWER_REQUIRED')
    require(len(identities) == 4, 'DISTINCT_REVIEW_RECORDS_REQUIRED')
    gate_contract = owned(root, resolve(base, manifest['gate']['contract']))
    gate_state = owned(root, resolve(base, manifest['gate']['state']))
    contract = read(gate_contract)
    checked_outputs = {str(Path(p).resolve()) for w in contract['workflows'] for p in w['outputs']}
    require(set(map(str, outputs)).issubset(checked_outputs), 'DELIVERABLE_NOT_IN_PROFESSIONAL_GATE')
    expected_id = state['project_id'] + ':' + stage + ':' + str(record['revision'])
    require(contract.get('task_id') == expected_id, 'NEW_PROJECT_STAGE_CONTRACT_REQUIRED:' + expected_id)
    checked_inputs = {str(Path(p).resolve()) for w in contract['workflows'] for p in w.get('inputs', [])}
    require(required_inputs(state, stage).issubset(checked_inputs), 'ADOPTED_UPSTREAM_INPUTS_REQUIRED')
    gate(gate_contract, gate_state)
    files.extend([gate_contract, gate_state])
    dependencies = professional_dependencies(read(gate_state))
    tools = [GATE_TOOL.with_name(name) for name in
             ('workflow_gate.py', 'rule_reader.py', 'reference_audit.py', 'machine_pass_statuses.json')]
    for requirement in contract.get('requirements', []):
        spec = requirement.get('machine_report', {})
        tools.extend(Path(spec[name]) for name in ('path', 'tool', 'artifact', 'warning_review') if spec.get(name))
    if stage == 'prompts':
        tools.extend(prompt_dependencies())
    producer = stage_producer(stage, asset_mode)
    tools.append(Path(producer['entry']))
    for specialist in stage_skills(stage, asset_mode):
        tools.extend(specialist_files(specialist))
    dependencies.update(snapshot(tools))
    dependencies.update(state['branch_policy'])
    dependencies.update(snapshot(files))
    tool_files = {k: v for k, v in dependencies.items() if tool_path(k)}
    record.update(status='awaiting_user_review', delivery_id=uuid.uuid4().hex,
                  files=dependencies, manifest=str(path),
                  tool_files=tool_files,
                  content_files={k: v for k, v in dependencies.items() if k not in tool_files},
                  producer=producer,
                  deliverables={role: [str(resolve(base, value)) for value in values] for role, values in deliverables.items()},
                  gate={'contract': str(gate_contract), 'state': str(gate_state)})
    if stage == 'assets':
        record.update(asset_mode=asset_mode, deferred_images=manifest.get('deferred_images', []))
    if native_delivery is not None:
        record['native_delivery'] = native_delivery
    state['history'].append({'event': 'submitted', 'stage': stage, 'delivery_id': record['delivery_id']})
    return record['delivery_id']


def accept(state, stage, delivery_id, reply_path, approval_review=None):
    root = validate_state(state)
    owned(root, reply_path)
    if approval_review is not None:
        owned(root, approval_review)
    require(not stale(state), 'INPUTS_OR_REVIEW_VERSION_CHANGED')
    tools_current(state)
    record = state['stages'][stage]
    if stage == 'prompts' and record.get('native_delivery'):
        verify_prompt_delivery(**record['native_delivery'])
    reply = Path(reply_path).read_text(encoding='utf-8-sig').strip()
    if record['status'] == 'accepted' and record.get('delivery_id') == delivery_id:
        require(record['approval']['reply'] == reply, 'ACCEPTED_REPLY_DIFFERS')
        return
    require(current(state) == stage, 'STAGE_NOT_CURRENT')
    require(record['status'] == 'awaiting_user_review' and record['delivery_id'] == delivery_id,
            'CURRENT_WHOLE_BATCH_DELIVERY_REQUIRED')
    # Deliberately conservative: the agent asks about ambiguous or conditional replies.
    normalized = re.sub(r'[\s，,。.!！]', '', reply).lower()
    prefix = r'(?:(?:本|这一|这个)阶段|整批|全批|全部)?'
    approval = prefix + r'(?:通过|验收通过|没问题)(?:继续(?:下一阶段|下个阶段)?)?'
    direct = normalized in {'继续', '按这个做', 'approved', 'approve'} or re.fullmatch(approval, normalized)
    reply_files = [reply_path]
    if not direct:
        require(approval_review is not None, 'EXPLICIT_UNCONDITIONAL_WHOLE_BATCH_APPROVAL_REQUIRED')
        interpreted = read(approval_review)
        require(interpreted.get('decision') == 'approve_whole_batch' and
                interpreted.get('stage') == stage and interpreted.get('delivery_id') == delivery_id and
                interpreted.get('reply_sha256') == sha(reply_path) and
                interpreted.get('scope') == state['scope'] and
                interpreted.get('reviewer') and interpreted.get('rationale'), 'APPROVAL_REVIEW_BINDING_REQUIRED')
        # Only a complete no-edit clause is safe to omit from this lexical guard.
        guard_reply = re.sub(r'(^|[，,。.!！；;])\s*(?:不用|无需|不需要)再改(?:了)?[ \t]*(?=$|[，,。.!！；;])',
                             r'\1', reply)
        conditional_or_partial = re.search(
            r'但|不过|如果|要是|前提|先改|还需|还要|部分|不通过|未通过|没通过|不行|不认可|不接受|'
            r'暂不|别继续|不要继续|先别|(?:只|仅)(?:认可|同意|接受|通过)|再改|[？?]', guard_reply)
        single_episode = re.fullmatch(
            r'第[0-9一二三四五六七八九十百零〇两]+集(?:验收)?通过(?:继续(?:下一阶段|下个阶段)?)?', normalized)
        require(not conditional_or_partial and not (single_episode and len(state['scope']) > 1),
                'CONDITIONAL_OR_PARTIAL_REPLY_REQUIRES_CLARIFICATION')
        reply_files.append(approval_review)
    # All gate inputs, evidence, reports and executable dependencies were frozen at submit.
    record.update(status='accepted', approval={'reply': reply, 'files': snapshot(reply_files)})
    state['history'].append({'event': 'accepted', 'stage': stage, 'delivery_id': delivery_id,
                             'reply': reply, 'reply_file': str(Path(reply_path).resolve())})


def revise(state, stage, reason, targets, videos=None, novel=None, source_script=None, episodes=None):
    validate_state(state)
    require(reason.strip() and targets, 'REPAIR_REASON_AND_EXACT_TARGETS_REQUIRED')
    index = STAGES.index(stage)
    require(not changed({k: v for k, v in state['branch_policy'].items() if not tool_path(k)}) or index == 0,
            'BRANCH_POLICY_CHANGE_REQUIRES_ANALYSIS_REVIEW')
    active_index = STAGES.index(current(state)) if current(state) else len(STAGES)
    require(index <= active_index, 'CANNOT_REVISE_UNSTARTED_FUTURE_STAGE')
    source_edit = any((videos, novel, source_script, episodes is not None))
    require(not source_edit or index == 0, 'SOURCE_CHANGE_REQUIRES_ANALYSIS_REVIEW')
    for key in STAGES[:index]:
        record = state['stages'][key]
        if record['status'] in ('accepted', 'awaiting_user_review'):
            require(not changed(content_files(record)) and not changed(record.get('approval', {}).get('files', {})),
                    'REVISE_EARLIEST_CHANGED_STAGE:' + key)
    candidate_input = str(Path(videos).resolve()) if videos else state['video_input']
    selection = episodes if episodes is not None else (None if videos else state.get('selection'))
    actual_videos = selected_videos(candidate_input, selection)
    if source_edit or changed(state['sources']) or sorted(map(str, actual_videos)) != state['video_paths']:
        require(index == 0, 'SOURCE_CHANGE_REQUIRES_ANALYSIS_REVIEW')
        files = actual_videos
        novel_path = str(Path(novel).resolve()) if novel else state['novel']
        script_path = str(Path(source_script).resolve()) if source_script else state['source_script']
        state['sources'] = snapshot([*files, novel_path, script_path])
        state.update(video_input=candidate_input, selection=selection, novel=novel_path, source_script=script_path)
        state['video_paths'] = sorted(map(str, files))
        state['scope'] = [str(p.relative_to(Path(state['video_input']))) if Path(state['video_input']).is_dir()
                          else p.name for p in files]
    # Every stage in this deliberately serial workflow depends on all earlier stages.
    if index == 0:
        state['branch_policy'] = snapshot(state['branch_policy'])
    for key in STAGES[index:]:
        previous = state['stages'][key]
        state['history'].append({'event': 'invalidated', 'stage': key, 'reason': reason,
                                 'targets': targets, 'previous': previous})
        state['stages'][key] = {'status': 'working', 'revision': previous['revision'] + 1}
    for step, previous in state.get('operations', {}).items():
        if previous.get('status') == 'verified':
            previous['status'] = 'needs_recheck'
            previous['reason'] = reason


def bound_file(root, base, reference, external=False):
    require(isinstance(reference, dict) and reference.get('path') and reference.get('sha256'),
            'HASHED_FILE_REFERENCE_REQUIRED')
    path = resolve(base, reference['path'])
    if not external:
        owned(root, path)
    require(path.is_file() and sha(path) == reference['sha256'], 'REFERENCED_FILE_CHANGED:' + str(path))
    return path


def stage_producer(stage, asset_mode='production'):
    path = {'analysis': PACKAGE_ROOT / 'SKILL.md',
            'script': skill_root('hit-drama-novel-adapter') / 'SKILL.md',
            'assets': skill_root('drama-asset-workflow-cast-plan' if asset_mode == 'cast_plan' else 'drama-asset-workflow') / 'SKILL.md',
            'prompts': PROMPT_ROOT / 'SKILL.md',
            'bgm': skill_root('jy-sound-workflow') / 'SKILL.md'}[stage]
    return {'entry': str(path.resolve()), 'sha256': sha(path), **skill_metadata(path)}


def operation_tools(step):
    paths = [skill_root('dreama' if step in ('binding', 'generation') else 'jy-sound-workflow') / 'SKILL.md']
    if step == 'roughcut':
        paths.append(skill_root('jy-reference-roughcut-subtitles') / 'SKILL.md')
    if step in ('binding', 'generation'):
        paths.extend(Path(__file__).with_name(name) for name in ('source_evidence.py', 'generation_review.py'))
    return paths


def adopted_prompt_map(state, root):
    projects = state['stages']['prompts'].get('deliverables', {}).get('prompt_project', [])
    require(len(projects) == 1, 'ONE_ADOPTED_PROMPT_PROJECT_REQUIRED')
    project_path = Path(projects[0]).resolve()
    require(str(project_path) in state['stages']['prompts']['files'], 'ADOPTED_PROMPT_PROJECT_REQUIRED')
    project = read(project_path)
    path = bound_file(root, project_path.parent, project.get('remake', {}).get('source_map'))
    require(str(path) in state['stages']['prompts']['files'], 'ADOPTED_PROMPT_SOURCE_MAP_REQUIRED')
    return path, read(path)


def revalidate_tools(state, root, manifest_path):
    """Adopt an explicitly reviewed tool change without re-signing any content."""
    validate_state(state, root)
    require(not stale(state), 'CONTENT_CHANGED:repair content before tool adoption')
    path = owned(root, manifest_path)
    manifest = read(path)
    require(manifest.get('project_id') == state['project_id'], 'UPDATE_PROJECT_MISMATCH')
    require(manifest.get('kind') in ('documentation', 'check', 'format', 'platform'),
            'CONTENT_POLICY_UPDATE_REQUIRES_CONTENT_REVIEW')
    require(manifest.get('subjects') == content_snapshot(state), 'UPDATE_CONTENT_SNAPSHOT_MISMATCH')
    deliveries = {key: row.get('delivery_id') for key, row in state['stages'].items()
                  if row.get('status') in ('awaiting_user_review', 'accepted')}
    require(manifest.get('deliveries') == deliveries, 'UPDATE_DELIVERY_BINDING_REQUIRED')
    old = pinned_tools(state)
    expected = set(tool_changes(state))
    controller = [Path(__file__).resolve(), Path(__file__).with_name('source_evidence.py'),
                  Path(__file__).with_name('generation_review.py'),
                  *([RUNTIME.resolve()] if RUNTIME.exists() else [])]
    expected.update(str(file) for file in controller if str(file) not in old)
    rows = manifest.get('changes', [])
    require(isinstance(rows, list) and len(rows) == len({row.get('path') for row in rows})
            and {row.get('path') for row in rows} == expected, 'EXACT_TOOL_CHANGES_REQUIRED')
    updated = {}
    for row in rows:
        file = Path(row['path']).resolve()
        require(tool_path(file) and row.get('before') == old.get(str(file)) and file.is_file()
                and row.get('after') == sha(file), 'TOOL_CHANGE_BINDING_REQUIRED')
        updated[str(file)] = row['after']
    review_path = bound_file(root, path.parent, manifest.get('review'))
    review = read(review_path)
    require(review_passed(review) and review.get('open_issues') == []
            and review.get('subjects') == manifest['subjects']
            and review.get('changes') == rows and review.get('deliveries') == deliveries,
            'SCOPED_TOOL_RECHECK_REQUIRED')
    evidence = review.get('evidence')
    require(isinstance(evidence, dict), 'TOOL_RECHECK_EVIDENCE_REQUIRED')
    evidence_path = bound_file(root, review_path.parent, evidence)
    for record in [*state['stages'].values(), *state.get('operations', {}).values()]:
        for field in ('files', 'tool_files'):
            for key in set(record.get(field, {})) & set(updated):
                record[field][key] = updated[key]
        if set(record.get('tool_files', {})) & set(updated):
            record['last_tool_recheck'] = {'changes': rows, 'review': str(review_path),
                                           'review_sha256': sha(review_path)}
    for key in set(state['branch_policy']) & set(updated):
        state['branch_policy'][key] = updated[key]
    state['controller_tools'] = snapshot(controller)
    state['history'].append({'event': 'tools_revalidated', 'changes': rows,
                             'files': snapshot([path, review_path, evidence_path]),
                             'content_approvals_retained': True})


def impact(state, root, manifest_path):
    """Trace stable units in existing professional maps; missing mappings stay unknown."""
    validate_state(state, root)
    path = owned(root, manifest_path)
    request = read(path)
    require(request.get('project_id') == state['project_id'], 'REPAIR_PROJECT_MISMATCH')
    kind = request.get('kind')
    require(kind in ('story', 'asset', 'audio', 'subtitle', 'sound', 'format', 'check', 'model'),
            'REPAIR_KIND_REQUIRED')
    targets = request.get('targets')
    require(isinstance(targets, list) and targets and len(set(targets)) == len(targets),
            'EXACT_UNIT_TARGETS_REQUIRED')
    nodes, maps = {}, []
    adopted = {}
    for record in [*state['stages'].values(), *state.get('operations', {}).values()]:
        if record.get('status') in ('accepted', 'awaiting_user_review', 'verified'):
            for key, digest in record.get('files', {}).items():
                adopted.setdefault(key, set()).add(digest)
    for ref in request.get('maps', []):
        file = bound_file(root, path.parent, ref)
        require(str(file) in adopted, 'ADOPTED_PROFESSIONAL_UNIT_MAP_REQUIRED')
        require(adopted[str(file)] == {ref['sha256']}, 'ADOPTED_UNIT_MAP_VERSION_CHANGED')
        maps.append(file)
        data = read(file)
        require(data.get('project_id') == state['project_id'], 'UNIT_MAP_PROJECT_MISMATCH')
        for node in data.get('entries', []):
            require(isinstance(node, dict) and isinstance(node.get('id'), str)
                    and node['id'] not in nodes and node.get('stage') in (*STAGES, *OPERATIONS),
                    'UNIQUE_SCOPED_UNIT_REQUIRED')
            require(isinstance(node.get('depends_on'), list) and node.get('locator'),
                    'UNIT_DEPENDENCIES_AND_LOCATOR_REQUIRED')
            nodes[node['id']] = node
    missing = sorted(set(targets) - set(nodes))
    dangling = sorted({ref for node in nodes.values() for ref in
                       [*node['depends_on'], *node.get('boundaries', [])] if ref not in nodes})
    if not nodes or missing or dangling or request.get('coverage_complete') is not True:
        return {'status': 'NEEDS_SCOPE_REVIEW', 'missing_targets': missing, 'unresolved_dependencies': dangling,
                'reason': 'Unknown consumers are not treated as unaffected; annotate the current professional map.'}
    root_steps = {nodes[key]['stage'] for key in targets}
    if kind == 'subtitle':
        require(root_steps <= {'roughcut'}, 'SUBTITLE_TARGET_MUST_BE_EDIT_UNIT')
    if kind == 'asset':
        require(root_steps <= {'assets'}, 'ASSET_TARGET_MUST_BE_ASSET_UNIT')
    if kind == 'audio':
        require(root_steps <= {'binding'}, 'AUDIO_MEDIA_TARGET_MUST_BE_BINDING_UNIT')
    affected = set(targets)
    while True:
        more = {key for key, node in nodes.items() if set(node['depends_on']) & affected}
        if more <= affected:
            break
        affected.update(more)
    if kind == 'model':
        affected = set()  # Capability changes configure new requests; no automatic redo of adopted media.
    elif kind == 'format':
        affected = set(targets)
    # A picture-reference change does not by itself rewrite music choices or upstream writing.
    if kind in ('asset', 'audio', 'subtitle', 'sound', 'format', 'model'):
        allowed = {'asset': {'assets', 'prompts', *OPERATIONS},
                   'audio': set(OPERATIONS), 'subtitle': {'roughcut', 'sound'},
                   'sound': {'sound'}, 'format': set(STAGES) | set(OPERATIONS),
                   'model': set(OPERATIONS)}[kind]
        affected = {key for key in affected if nodes[key]['stage'] in allowed}
    boundary = {key for unit in affected for key in nodes[unit].get('boundaries', [])} - affected
    preserved = False
    if kind == 'subtitle':
        pairs = request.get('preserved_projections', {})
        require(set(pairs) == {'picture', 'dialogue'}, 'SUBTITLE_PICTURE_AND_DIALOGUE_PROJECTIONS_REQUIRED')
        for refs in pairs.values():
            require(set(refs) == {'before', 'after'}, 'BEFORE_AFTER_PROJECTIONS_REQUIRED')
            before = bound_file(root, path.parent, refs['before'])
            after = bound_file(root, path.parent, refs['after'])
            require(sha(before) == sha(after), 'PICTURE_OR_DIALOGUE_CHANGED:use story or sound repair')
        preserved = True
    baseline_only = sorted(key for key in affected if nodes[key]['stage'] == 'sound' and preserved)
    return {'status': 'READY', 'kind': kind, 'targets': targets,
            'affected': [nodes[key] for key in sorted(affected)],
            'boundary_review': [nodes[key] for key in sorted(boundary)],
            'baseline_only': baseline_only,
            'rebuild_required': False, 'mapping_files': snapshot(maps),
            'note': 'Review affected units; regenerate only if a real problem is confirmed.'}


def scoped_repair(state, root, manifest_path):
    path = owned(root, manifest_path)
    request = read(path)
    plan = impact(state, root, path)
    require(plan['status'] == 'READY' and request.get('reason'), 'REPAIR_SCOPE_NOT_READY')
    tools_current(state)
    # Preserve every old artifact. Only stages with mapped consumers are reopened.
    affected_stages = {node['stage'] for node in plan['affected']}
    earliest = next((stage for stage in STAGES if stage in affected_stages), None)
    if earliest:
        require(STAGES.index(earliest) <= (STAGES.index(current(state)) if current(state) else len(STAGES)),
                'CANNOT_REVISE_UNSTARTED_FUTURE_STAGE')
    for stage in STAGES:
        if stage in affected_stages:
            previous = state['stages'][stage]
            state['history'].append({'event': 'scoped_invalidated', 'stage': stage,
                                     'previous': previous, 'reason': request['reason'], 'targets': plan['targets']})
            state['stages'][stage] = {'status': 'working', 'revision': previous['revision'] + 1,
                                      'pending_units': [node['id'] for node in plan['affected'] if node['stage'] == stage]}
    for step in OPERATIONS:
        if step in affected_stages and state.get('operations', {}).get(step):
            record = state['operations'][step]
            record['status'] = 'baseline_refresh_required' if all(
                node['id'] in plan['baseline_only'] for node in plan['affected'] if node['stage'] == step) else 'needs_recheck'
            record['pending_units'] = [node['id'] for node in plan['affected'] if node['stage'] == step]
    require(not stale(state), 'UNMAPPED_CONTENT_CHANGED:scope cannot hide another changed artifact')
    state.setdefault('repairs', []).append({'request': str(path), 'request_sha256': sha(path), 'plan': plan})
    return plan


def media_file(root, base, ref, kind):
    path = bound_file(root, base, ref, external=True)
    prefix = path.read_bytes()[:16] if path.stat().st_size < 32 else None
    if prefix is None:
        with path.open('rb') as stream:
            prefix = stream.read(16)
    if kind == 'image':
        check_container('actual_assets', path)
    elif kind == 'audio':
        require(prefix.startswith((b'ID3', b'fLaC', b'OggS', b'\xff\xfb', b'\xff\xf3', b'\xff\xf2'))
                or (prefix[:4] == b'RIFF' and prefix[8:12] == b'WAVE') or prefix[4:8] == b'ftyp',
                'AUDIO_CONTAINER_REQUIRED')
    else:
        require(prefix[4:8] == b'ftyp' or prefix.startswith(b'\x1aE\xdf\xa3'), 'VIDEO_CONTAINER_REQUIRED')
    return path


def handoff(state, root, manifest_path):
    validate_state(state, root)
    tools_current(state)
    path = owned(root, manifest_path)
    receipt = read(path)
    step = receipt.get('step')
    require(step in OPERATIONS and receipt.get('protocol') == 'specialist-handoff/1', 'SPECIALIST_HANDOFF_REQUIRED')
    endpoint = receipt.get('through', state.get('through', 'bgm'))
    require(endpoint in ('bgm', *OPERATIONS), 'UNKNOWN_DELIVERY_ENDPOINT')
    require(receipt.get('project_id') == state['project_id'] and receipt.get('coverage') == state['scope'],
            'HANDOFF_PROJECT_OR_COVERAGE_MISMATCH')
    existing = state.get('operations', {}).get(step, {})
    if (existing.get('status') == 'verified' and existing.get('manifest') == str(path)
            and existing.get('files', {}).get(str(path)) == sha(path)):
        require(not stale(state), 'CONTENT_CHANGED_BEFORE_HANDOFF')
        return  # Retry of the same frozen specialist result; no duplicate adoption or gate run.
    native_changes = receipt.get('native_changes', {})
    drift = set(stale(state))
    allowed = set()
    if step == 'sound' and native_changes:
        prior = state.get('operations', {}).get('roughcut', {})
        allowed = set(native_changes)
        require(allowed <= set(prior.get('native_files', [])) and drift <= allowed,
                'ONLY_OWNED_NATIVE_DRAFT_BASELINE_MAY_ADVANCE')
        for value, row in native_changes.items():
            require(row.get('before') == prior['files'].get(value) and row.get('after') == sha(value),
                    'NATIVE_BASELINE_BEFORE_AFTER_MISMATCH')
    require(drift <= allowed, 'CONTENT_CHANGED_BEFORE_HANDOFF')
    require(state['stages']['prompts']['status'] == 'accepted', 'ACCEPTED_PROMPTS_REQUIRED')
    previous = {'generation': 'binding', 'roughcut': 'generation', 'sound': 'roughcut'}.get(step)
    if previous:
        require(state.get('operations', {}).get(previous, {}).get('status') == 'verified',
                'VERIFIED_PREVIOUS_HANDOFF_REQUIRED:' + previous)
    if step == 'sound':
        require(state['stages']['bgm']['status'] == 'accepted', 'ACCEPTED_BGM_CANDIDATES_REQUIRED')
    require(receipt.get('producer') == ROUTES[step] and receipt.get('readback') is True
            and receipt.get('open_issues') == [], 'SAVED_SPECIALIST_READBACK_REQUIRED')
    authorization = bound_file(root, path.parent, receipt.get('authorization'))
    evidence = bound_file(root, path.parent, receipt.get('evidence'))
    review = read(evidence)
    require(review_passed(review) and review.get('project_id') == state['project_id']
            and review.get('step') == step and review.get('target') == receipt.get('target'),
            'SPECIALIST_REVIEW_REQUIRED')
    require(not allowed or (review.get('native_changes') == native_changes
            and review.get('picture_projection_preserved') is True), 'SOUND_NATIVE_CHANGE_RECHECK_REQUIRED')
    expected_inputs = dict(state['stages']['prompts']['files'])
    if previous:
        expected_inputs.update(state['operations'][previous]['files'])
    if step == 'sound':
        expected_inputs.update(state['stages']['bgm']['files'])
    require(receipt.get('inputs') == expected_inputs and set(changed(expected_inputs)) <= allowed,
            'HANDOFF_INPUT_VERSION_MISMATCH')
    files = [path, authorization, evidence]
    if step == 'binding':
        plan_path = bound_file(root, path.parent, receipt.get('plan'))
        require(str(plan_path) in state['stages']['prompts']['files'], 'ADOPTED_REFERENCE_PLAN_REQUIRED')
        plan = read(plan_path)
        plan_units = {row['id']: row for row in plan.get('units', [])}
        planned = {row['id']: row['references'] for row in plan.get('units', [])}
        require(planned and len(planned) == len(plan['units']), 'UNIQUE_REFERENCE_UNITS_REQUIRED')
        units = receipt.get('units', [])
        require(len(units) == len(planned) and {row.get('id') for row in units} == set(planned),
                'ALL_REFERENCE_UNITS_REQUIRED')
        require(receipt.get('target', {}).get('platform_project_id'), 'REAL_PLATFORM_PROJECT_ID_REQUIRED')
        media_adoption = {}
        if receipt.get('media_adoption'):
            media_path = bound_file(root, path.parent, receipt['media_adoption'])
            media_adoption = read(media_path)
            require(media_adoption.get('project_id') == state['project_id']
                    and review.get('media_adoption_sha256') == sha(media_path), 'MEDIA_ADOPTION_REVIEW_REQUIRED')
            files.append(media_path)
        for unit in units:
            require(unit.get('series_id') and unit.get('storyboard_id'), 'REAL_SERIES_AND_STORYBOARD_REQUIRED')
            refs = unit.get('references', [])
            temporal = evidence_module('generation_review').validate_temporal_reference(
                plan_units[unit['id']].get('temporal_reference'), unit.get('temporal_reference'),
                plan_path.parent, path.parent)
            files.extend(Path(value) for value in temporal.get('files', []))
            identities = planned[unit['id']]
            require(isinstance(identities, dict), 'REFERENCE_IDENTITY_PLAN_REQUIRED')
            require(len(refs) == len(planned[unit['id']]) and {row.get('code') for row in refs} == set(planned[unit['id']]),
                    'EVERY_IMAGE_AND_AUDIO_CODE_MUST_BE_BOUND')
            for row in refs:
                require(row.get('native_id') and row.get('native_node_verified') is True
                        and row.get('kind') in ('image', 'audio'), 'NATIVE_REFERENCE_NODE_REQUIRED')
                identity = identities[row['code']]
                require(isinstance(identity, dict) and identity.get('kind') == row['kind'], 'REFERENCE_MEDIA_KIND_MISMATCH')
                if identity.get('entity_id'):
                    require(row.get('entity_id') == identity['entity_id'], 'REFERENCE_ENTITY_MISMATCH')
                expected_file = identity.get('file') or media_adoption.get('references', {}).get(row['code'], {}).get('file')
                require(expected_file and row.get('file', {}).get('sha256') == expected_file.get('sha256'),
                        'REFERENCE_FILE_IDENTITY_MISMATCH')
                expected_path = bound_file(root, plan_path.parent if identity.get('file') else media_path.parent,
                                           expected_file, external=True)
                actual_path = media_file(root, path.parent, row.get('file'), row['kind'])
                require(sha(expected_path) == sha(actual_path), 'REFERENCE_FILE_IDENTITY_MISMATCH')
                files.append(actual_path)
        map_path, mapping = adopted_prompt_map(state, root)
        targets = [shot['target'] for entry in mapping.get('entries', []) for shot in entry.get('shots', [])]
        planned_targets = [target for unit in plan_units.values() for target in unit.get('source_targets', [])]
        require(len(planned_targets) == len(set(planned_targets)) and planned_targets == targets,
                'REFERENCE_PLAN_SOURCE_TARGET_COVERAGE_REQUIRED')
        for unit in units:
            require(unit.get('source_targets') == plan_units[unit['id']].get('source_targets')
                    and unit.get('source_targets'), 'BOUND_SOURCE_TARGETS_REQUIRED')
        files.append(map_path)
        files.append(plan_path)
    elif step == 'generation':
        units = receipt.get('units', [])
        previous_receipt = read(state['operations']['binding']['manifest'])
        expected = {row['id']: row for row in previous_receipt['units']}
        require(len(units) == len(expected) and {row.get('id') for row in units} == set(expected), 'ALL_ADOPTED_VIDEO_UNITS_REQUIRED')
        require(receipt.get('target') == previous_receipt['target'] and receipt.get('settings'), 'GENERATION_TARGET_AND_SETTINGS_REQUIRED')
        for row in units:
            require(row.get('adopted') is True and row.get('downloaded') is True and row.get('native_video_id')
                    and row.get('storyboard_id') == expected[row['id']]['storyboard_id'], 'TASK_SUCCESS_IS_NOT_VIDEO_ADOPTION')
            require(not receipt['settings'].get('require_hd') or row.get('hd') is True, 'REQUESTED_HD_REQUIRED')
            video_path = media_file(root, path.parent, row.get('file'), 'video')
            files.append(video_path)
            temporal = expected[row['id']].get('temporal_reference', {})
            if temporal.get('status') == 'native_bound':
                model_id = row.get('model_id') or receipt['settings'].get('model_id') or receipt['settings'].get('llm')
                require(model_id == temporal.get('model_id'), 'TEMPORAL_REFERENCE_REQUEST_MODEL_MISMATCH')
            map_path, mapping = adopted_prompt_map(state, root)
            comparison = evidence_module('generation_review').validate_comparison(
                row, path.parent, project_id=state['project_id'], source_map=mapping,
                source_map_path=map_path, targets=expected[row['id']].get('source_targets', []),
                video_path=video_path, required=True)
            require(comparison.get('comparison_verified') is True, 'GENERATED_COMPARISON_REQUIRED')
            files.extend(Path(value) for value in comparison.get('files', []))
            frame = bound_file(root, path.parent, row.get('last_frame'))
            check_container('actual_assets', frame)
            files.append(frame)
    else:
        timeline = receipt.get('timeline', {})
        require(timeline.get('guid') and timeline.get('picture_version') and timeline.get('fps', 0) > 0
                and timeline.get('duration_us', 0) > 0 and timeline.get('timebase') == 'locked_edit',
                'SAVED_PICTURE_AND_LOCKED_EDIT_TIMEBASE_REQUIRED')
        require(receipt.get('saved') is True and receipt.get('native_readback') is True, 'CANDIDATE_IS_NOT_SAVED_DRAFT')
        previous_receipt = read(state['operations'][previous]['manifest'])
        require(receipt.get('target') == previous_receipt.get('target'), 'EDIT_TARGET_MISMATCH')
        files.extend(bound_file(root, path.parent, ref, external=True) for ref in receipt.get('draft_files', []))
        require(receipt.get('draft_files'), 'ACTUAL_SAVED_DRAFT_REQUIRED')
        files.append(bound_file(root, path.parent, receipt.get('picture_handoff')))
        files.append(bound_file(root, path.parent, receipt.get('time_mapping')))
        if step == 'sound':
            prior = previous_receipt
            require(timeline == prior['timeline'] and receipt.get('music_selection_basis'), 'SOUND_PICTURE_VERSION_OR_SELECTION_MISMATCH')
            require({str(resolve(path.parent, ref['path'])) for ref in receipt['draft_files']} ==
                    set(state['operations']['roughcut']['native_files']), 'SOUND_NATIVE_DRAFT_SET_MISMATCH')
            require(receipt['picture_handoff']['sha256'] == prior['picture_handoff']['sha256']
                    and receipt['time_mapping']['sha256'] == prior['time_mapping']['sha256'],
                    'SOUND_PICTURE_PROJECTION_OR_MAPPING_CHANGED')
            files.append(bound_file(root, path.parent, receipt['music_selection_basis']))
    contract = owned(root, resolve(path.parent, receipt['gate']['contract']))
    gate_state = owned(root, resolve(path.parent, receipt['gate']['state']))
    require(review.get('inputs') == expected_inputs, 'SPECIALIST_REVIEW_INPUTS_REQUIRED')
    contract_data = read(contract)
    require(contract_data.get('task_id') == state['project_id'] + ':' + step,
            'SPECIALIST_HANDOFF_CONTRACT_ID_REQUIRED')
    checked_inputs = {str(Path(value).resolve()) for row in contract_data.get('workflows', []) for value in row.get('inputs', [])}
    checked_outputs = {str(Path(value).resolve()) for row in contract_data.get('workflows', []) for value in row.get('outputs', [])}
    require(set(expected_inputs) <= checked_inputs and str(path) in checked_outputs,
            'HANDOFF_NOT_COVERED_BY_PROFESSIONAL_GATE')
    gate(contract, gate_state)
    files.extend([contract, gate_state])
    require(set(changed(expected_inputs)) <= allowed, 'INPUT_CHANGED_DURING_HANDOFF')
    record = {'status': 'verified', 'manifest': str(path), 'files': snapshot(files),
              'inputs': expected_inputs, 'target': receipt.get('target'), 'timeline': receipt.get('timeline'),
              'producer': receipt['producer'], 'tool_files': snapshot(operation_tools(step)),
              'media_effect_verified_by_controller': False}
    if allowed:
        prior = state['operations']['roughcut']
        state['history'].append({'event': 'native_baseline_advanced', 'step': 'roughcut',
                                 'changes': native_changes, 'evidence': str(evidence)})
        for value, row in native_changes.items():
            prior['files'][value] = row['after']
    if step in ('roughcut', 'sound'):
        record['native_files'] = [str(resolve(path.parent, ref['path'])) for ref in receipt['draft_files']]
    old = state.setdefault('operations', {}).get(step)
    if old:
        state['history'].append({'event': 'handoff_replaced', 'step': step, 'previous': old})
    state['operations'][step] = record
    # Replacing a producer result requires consumer review, never automatic regeneration.
    if old:
        old_receipt = read(old['manifest'])
        signature_keys = {'binding': ('target', 'units'), 'generation': ('target', 'units'),
                          'roughcut': ('target', 'timeline', 'draft_files', 'picture_handoff', 'time_mapping'),
                          'sound': ('timeline', 'draft_files')}[step]
        if any(old_receipt.get(key) != receipt.get(key) for key in signature_keys):
            for consumer in OPERATIONS[OPERATIONS.index(step) + 1:]:
                if consumer in state['operations']:
                    state['operations'][consumer]['status'] = 'needs_recheck'
                    state['operations'][consumer]['reason'] = 'upstream_handoff_replaced:' + step
    state['through'] = endpoint
    state['history'].append({'event': 'specialist_handoff', 'step': step, 'manifest': str(path)})


def init(root, videos, novel, source_script, episodes=None, through='bgm'):
    root = validate_root(root, new=True)
    require(not (root / 'work' / STATE_NAME).exists(), 'PROJECT_ALREADY_EXISTS:use status')
    files = selected_videos(videos, episodes)
    sources = snapshot([*files, novel, source_script])
    for directory in ('downloads', 'work', 'outputs'):
        (root / directory).mkdir(parents=True, exist_ok=True)
    base = Path(videos).resolve()
    require(through in ('bgm', *OPERATIONS), 'UNKNOWN_DELIVERY_ENDPOINT')
    return {'schema_version': 2, 'branch_id': BRANCH_ID, 'project_id': uuid.uuid4().hex,
            'source_evidence_contract': 'remake-source-evidence/1',
            'reconstruction_review_contract': 'remake-generated-comparison/1',
            'project_root': str(root), 'branch_policy': snapshot([POLICY, Path(__file__)]),
            'controller_tools': snapshot([Path(__file__), Path(__file__).with_name('source_evidence.py'),
                Path(__file__).with_name('generation_review.py'), *([RUNTIME] if RUNTIME.exists() else [])]),
            'through': through, 'operations': {},
            'workflow_contract_version': CONTRACT_VERSION, 'video_input': str(base),
            'novel': str(Path(novel).resolve()), 'source_script': str(Path(source_script).resolve()), 'selection': episodes,
            'sources': sources, 'video_paths': sorted(map(str, files)),
            'scope': [str(p.relative_to(base)) if base.is_dir() else p.name for p in files],
            'stages': {key: {'status': 'working', 'revision': 1} for key in STAGES}, 'history': []}


def status(state):
    problems = stale(state)
    updates = tool_changes(state)
    key = current(state)
    endpoint = state.get('through', 'bgm')
    pending = [step for step in OPERATIONS[:OPERATIONS.index(endpoint) + 1]
               if state.get('operations', {}).get(step, {}).get('status') != 'verified'] if endpoint != 'bgm' else []
    return {'status': 'STALE' if problems else ('COMPLETE' if key is None and not pending else
            ('operations_pending' if key is None else state['stages'][key]['status'])),
            'branch_id': state['branch_id'], 'project_id': state['project_id'], 'project_root': state['project_root'],
            'stage': key, 'label': LABELS[STAGES.index(key)] if key else '五阶段均已验收',
            'scope': state['scope'], 'changed_files': problems,
            'tool_updates': updates, 'controller_adoption_required': not bool(state.get('controller_tools')),
            'through': endpoint, 'pending_operations': pending, 'routes': ROUTES,
            'adopted_versions': {key: value.get('producer') for key, value in state['stages'].items()
                                 if value.get('producer')},
            'operation_tools': {key: value.get('tool_files', {}) for key, value in state.get('operations', {}).items()},
            'delivery_id': state['stages'][key].get('delivery_id') if key else None,
            'next_action': ('revise' if problems else 'revalidate_tools' if updates or not state.get('controller_tools') else
                            'record_' + pending[0] if key is None and pending else 'done' if key is None else
                            'ask_user' if state['stages'][key]['status'] == 'awaiting_user_review' else 'execute_stage'),
            'quality_verified_by_tool': False}


def updates():
    """Read only registered project pins, without rehashing source video or adopting anything."""
    roots = {PROJECTS_ROOT.resolve(), *(package.parent / 'projects' for package in LEGACY_PACKAGES)}
    rows = []
    for parent in sorted(roots, key=str):
        if not parent.is_dir():
            continue
        for path in sorted(parent.glob('*/work/' + STATE_NAME)):
            root = path.parent.parent.resolve()
            try:
                state = read(path)
                validate_state(state, root)
                diff = tool_changes(state)
                records = {**state['stages'], **state.get('operations', {})}
                rows.append({'project_id': state['project_id'], 'root': str(root),
                             'status': 'RECHECK_TOOLS' if diff or not state.get('controller_tools') else 'PINNED',
                             'tool_updates': diff,
                             'affected_steps': [key for key, record in records.items()
                                                if set(record.get('tool_files', record.get('files', {}))) & set(diff)],
                             'controller_adoption_required': not bool(state.get('controller_tools'))})
            except (ValueError, OSError, KeyError, TypeError) as exc:
                rows.append({'root': str(root), 'status': 'BLOCKED', 'error': str(exc)})
    return {'status': 'BLOCKED' if any(row['status'] == 'BLOCKED' for row in rows) else 'SCANNED',
            'projects': rows, 'read_only': True, 'content_review_performed': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('init', 'status', 'submit', 'accept', 'revise', 'doctor',
                                             'revalidate-tools', 'impact', 'repair', 'handoff', 'updates'))
    parser.add_argument('--root', type=Path)
    parser.add_argument('--videos', type=Path)
    parser.add_argument('--novel', type=Path)
    parser.add_argument('--script', type=Path)
    parser.add_argument('--stage', choices=STAGES)
    parser.add_argument('--manifest', type=Path)
    parser.add_argument('--delivery-id')
    parser.add_argument('--reply', type=Path)
    parser.add_argument('--approval-review', type=Path, help='Bound human-context interpretation of a longer reply')
    parser.add_argument('--reason')
    parser.add_argument('--target', action='append', default=[])
    parser.add_argument('--episode', action='append', help='Explicit source-relative episode ID; repeat as needed')
    parser.add_argument('--through', choices=('bgm', *OPERATIONS), default='bgm')
    args = parser.parse_args()
    try:
        if args.command == 'updates':
            result = updates()
        elif args.command == 'doctor':
            installed = Path(os.environ.get('CODEX_HOME', str(Path.home() / '.codex'))) / 'skills'
            dependencies = {name: skill_root(name) / 'SKILL.md' for name in
                            ('drama-asset-workflow', 'ffmpeg-skill', 'jy-sound-workflow')}
            dependencies.update({'neutral-spanish-localization': skill_root('localization') / 'SKILL.md',
                                 'adaptation_boundary': POLICY,
                                 'adaptation_analysis_method': skill_root('hit-drama-novel-adapter') / 'references/analysis-and-adaptation.md',
                                 'paywall_method': skill_root('hit-drama-novel-adapter') / 'references/paywall-and-payoff.md',
                                 'workflow_gate': GATE_TOOL})
            dependencies.update({str(path.relative_to(PROMPT_ROOT)): path for path in prompt_dependencies()})
            frozen = snapshot(dependencies.values())
            require(skill_metadata(PROMPT_ROOT / 'SKILL.md')['version'] == CONTRACT_VERSION,
                    'NINE_COLUMN_CONTRACT_UNAVAILABLE')
            proc = subprocess.run([sys.executable, '-B', str(PROMPT_ROOT / 'scripts/doctor.py')],
                                  capture_output=True, encoding='utf-8', errors='replace', timeout=60)
            require(proc.returncode == 0, 'PROMPT_COMPAT_DOCTOR_FAILED:' + proc.stdout + proc.stderr)
            prompt_doctor = json.loads(proc.stdout)
            require(prompt_doctor.get('status') == 'READY', 'PROMPT_COMPAT_DOCTOR_NOT_READY')
            result = {'status': 'READY', 'branch_id': BRANCH_ID, 'projects_root': str(PROJECTS_ROOT),
                      'workflow_contract_version': CONTRACT_VERSION,
                      'prompt_skill': skill_metadata(PROMPT_ROOT / 'SKILL.md'),
                      'installed_prompt_skill': (skill_metadata(installed / 'drama-prompt-generator/SKILL.md')
                                                 if (installed / 'drama-prompt-generator/SKILL.md').is_file() else None),
                      'asset_skill': skill_metadata(dependencies['drama-asset-workflow']),
                      'execution_routes': {step: [{'entry': str(path), 'available': path.is_file(),
                                                 **(skill_metadata(path) if path.is_file() else {})}
                                                for path in operation_tools(step)] for step in OPERATIONS},
                      'prompt_engine': str(PROMPT_ROOT), 'prompt_doctor': prompt_doctor,
                      'dependencies': frozen, 'quality_verified_by_tool': False}
            result['stage_skills'] = {
                stage: [{'entry': str(root / 'SKILL.md'), 'available': (root / 'SKILL.md').is_file(),
                         **(skill_metadata(root / 'SKILL.md') if (root / 'SKILL.md').is_file() else {})}
                        for root in stage_skills(stage)] for stage in STAGES}
            cast = skill_root('drama-asset-workflow-cast-plan') / 'SKILL.md'
            result['asset_cast_plan'] = {'entry': str(cast), 'available': cast.is_file(),
                                        **(skill_metadata(cast) if cast.is_file() else {})}
            result['integration_current'] = (result['installed_prompt_skill'] is None or
                                              result['installed_prompt_skill'] == result['prompt_skill'])
        else:
            require(args.root is not None, 'PROJECT_ROOT_REQUIRED')
            if args.command == 'init':
                require(all((args.videos, args.novel, args.script)), 'THREE_SOURCE_PATHS_REQUIRED')
            if args.command in ('submit', 'accept', 'revise'):
                require(args.stage is not None, 'STAGE_REQUIRED')
            root = validate_root(args.root)
            path = root / 'work' / STATE_NAME
            if args.command in ('status', 'impact'):
                state = read(path)
                validate_state(state, root)
                result = impact(state, root, args.manifest) if args.command == 'impact' else status(state)
            else:
                with locked(root):
                    state = init(root, args.videos, args.novel, args.script, args.episode, args.through) if args.command == 'init' else read(path)
                    validate_state(state, root)
                    if args.command == 'submit':
                        submit(state, root, args.stage, args.manifest)
                    elif args.command == 'accept':
                        accept(state, args.stage, args.delivery_id, args.reply, args.approval_review)
                    elif args.command == 'revise':
                        revise(state, args.stage, args.reason or '', args.target,
                               args.videos, args.novel, args.script, args.episode)
                    elif args.command == 'revalidate-tools':
                        backup = root / 'work' / 'controller-backups' / (uuid.uuid4().hex + '.json')
                        save(backup, state)
                        revalidate_tools(state, root, args.manifest)
                    elif args.command == 'repair':
                        scoped_repair(state, root, args.manifest)
                    elif args.command == 'handoff':
                        handoff(state, root, args.manifest)
                    result = status(state)
                    require(result['status'] != 'STALE', 'UNRESOLVED_STALE_VERSION:state not saved')
                    save(path, state)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result.get('status') in ('STALE', 'BLOCKED', 'NEEDS_SCOPE_REVIEW') else 0
    except (ValueError, OSError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({'status': 'BLOCKED', 'error': str(exc)}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())

