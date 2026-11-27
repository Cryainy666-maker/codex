"""Install and check an isolated Codex novel-video workspace. Standard library only."""
from __future__ import annotations

import argparse
import ast
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile

NAME = 'novel-video-workflow'
CONFIG = 'novel-video.config.json'
BEGIN = '<!-- novel-video-workflow:begin -->'
END = '<!-- novel-video-workflow:end -->'
BLOCK = '''<!-- novel-video-workflow:begin -->
本项目使用 AI短剧制作工作流包。开始、恢复和阶段交接时：
1. 读取 `.agents/skills/novel-video-workflow-setup/SKILL.md`，再读其 `references/core.md`；按实际阶段读取专业技能及 checks.md / update.md。
2. 读取项目 `novel-video.config.json` 与当前项目记录；运行该技能 `scripts/workflow.py doctor --project .`，核当前实际入口，不能借安装通过宣称平台或媒体通过。
3. 新项目先按 setup 的 `references/intake.md` 登记已经明确的制作路线，未明确时先问：从小说制作、按采用剧本制作、原片复刻、接着已有成果做。有视频附件不推定为原片复刻；原片复刻由实际重拍意图决定。受管项目沿已登记路线续做，明确的单项任务按任务范围走。
4. 按已选路线核材料、终点、本地化和卡点；沿用已有决定。完整找源仍缺卡点才问，明确前不进行资产或提示词创作。新制作从 `$drama-novel-video-controller` 开始；小说不强制经过剧本技能。
5. 保留使用者现有授权、暂停及项目事实；旧版废案不进入默认读取，不读取作者个人规则库。
6. 调用专业脚本使用该技能 `scripts/workflow.py run --project . --skill <技能名> -- <脚本相对路径> <参数>`；所选终点和实际授权共同约束执行，完成后停止，不默认 BGM 或发布。
<!-- novel-video-workflow:end -->'''
BAD_PARTS = {'.git', '.venv', '__pycache__', 'node_modules', '.pytest_cache',
             '废案', '99_废案', 'archive', 'archives', 'backup', 'backups'}
PATH_KEYS = ('skills_root', 'project_root', 'temp_root', 'cache_root',
             'reference_library', 'design_learning_file', 'sfx_library')


class WorkflowError(Exception):
    pass


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(temp, path)


def stamp():
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')


def safe_relative(value):
    if not isinstance(value, str) or not value or '\\' in value:
        raise WorkflowError(f'Invalid relative path: {value!r}')
    p = PurePosixPath(value)
    if p.is_absolute() or any(v in ('..', '') or ':' in v for v in p.parts):
        raise WorkflowError(f'Unsafe package path: {value}')
    return p


def inside(root, relative):
    root = Path(root).resolve()
    target = root.joinpath(*safe_relative(relative).parts)
    if not target.resolve().is_relative_to(root):
        raise WorkflowError(f'Path escapes managed root: {relative}')
    cursor = target
    while cursor != root:
        if cursor.is_symlink() or (hasattr(cursor, 'is_junction') and cursor.is_junction()):
            raise WorkflowError(f'Linked managed path is not accepted: {cursor}')
        cursor = cursor.parent
    return target


def distribution():
    for parent in Path(__file__).resolve().parents:
        if (parent / 'release-manifest.json').is_file():
            return parent
    raise WorkflowError('Install/update must be run from the new extracted distribution.')


def verify_distribution(root):
    root = Path(root).resolve()
    manifest = read(root / 'release-manifest.json')
    if manifest.get('name') != NAME or manifest.get('schema_version') != 1:
        raise WorkflowError('Unsupported release manifest.')
    release_version(manifest.get('version'))
    expected, seen = {}, set()
    for row in manifest['files']:
        rel = row['path']
        parts = safe_relative(rel).parts
        if any(x.lower() in BAD_PARTS for x in parts) or rel.lower().endswith(('.bak', '.pyc', '.zip')):
            raise WorkflowError(f'Excluded artifact in release: {rel}')
        if rel.casefold() in seen:
            raise WorkflowError(f'Duplicate release path: {rel}')
        seen.add(rel.casefold())
        p = inside(root, rel)
        if not p.is_file() or digest(p) != row['sha256'] or p.stat().st_size != row['bytes']:
            raise WorkflowError(f'Release file missing or changed: {rel}')
        expected[rel] = row
    actual = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
    if actual != set(expected) | {'release-manifest.json'}:
        raise WorkflowError('Unlisted or missing release files: ' + repr(sorted(actual ^ (set(expected) | {'release-manifest.json'}))))
    skills = sorted(p.name for p in (root / 'skills').iterdir() if p.is_dir())
    if skills != sorted(manifest['skills']):
        raise WorkflowError('Skill list differs from release manifest.')
    for name in skills:
        if not (root / 'skills' / name / 'SKILL.md').is_file():
            raise WorkflowError(f'Skill entry missing: {name}')
    return manifest


def project_path(value):
    p = Path(value).expanduser().resolve()
    if p == Path(p.anchor) or p == Path.home().resolve():
        raise WorkflowError('Choose a dedicated project folder, not a drive root or home directory.')
    return p


def release_version(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d+\.\d+\.\d+', value):
        raise WorkflowError('Release version must be a numeric major.minor.patch.')
    return tuple(int(x) for x in value.split('.'))


def config_path(project):
    return project / CONFIG


def config(project):
    path = config_path(project)
    if not path.is_file():
        raise WorkflowError(f'Configuration missing: {path}')
    raw = read(path)
    if raw.get('schema_version') != 1:
        raise WorkflowError('Unsupported configuration schema.')
    if not isinstance(raw.get('tools', {}), dict):
        raise WorkflowError('tools must be an object with optional program paths.')
    for key, value in raw.get('tools', {}).items():
        if value is not None and (not isinstance(value, str) or not value.strip()):
            raise WorkflowError(f'Invalid tool path: {key}')
    result = dict(raw)
    for key in PATH_KEYS:
        value = raw.get(key)
        if key in PATH_KEYS[:4] and (not isinstance(value, str) or not value.strip()):
            raise WorkflowError(f'Missing configured path: {key}')
        if value is not None and not isinstance(value, str):
            raise WorkflowError(f'Invalid configured path: {key}')
        if value:
            p = Path(value).expanduser()
            result[key] = str((path.parent / p).resolve() if not p.is_absolute() else p.resolve())
    if Path(result['project_root']) != project:
        raise WorkflowError('project_root differs from the opened project; adjust the copied configuration.')
    if Path(result['skills_root']) != project / '.agents/skills':
        raise WorkflowError('This installer manages project .agents/skills; custom tool and data paths remain configurable.')
    return result


def tool(cfg, name):
    value = cfg.get('tools', {}).get(name)
    if value:
        if '/' in value or '\\' in value:
            p = Path(value).expanduser()
            if not p.is_absolute():
                p = Path(cfg['project_root']) / p
            return str(p.resolve()) if p.is_file() else None
        return shutil.which(value)
    return sys.executable if name == 'python' else shutil.which({'ego_browser': 'ego-browser'}.get(name, name))


def environment(project, cfg):
    env = os.environ.copy()
    env['NOVEL_VIDEO_CONFIG'] = str(config_path(project))
    env['NOVEL_VIDEO_SKILLS_ROOT'] = cfg['skills_root']
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    env['PYTHONUTF8'] = '1'
    for key in ('temp_root', 'cache_root'):
        Path(cfg[key]).mkdir(parents=True, exist_ok=True)
    env['TMP'] = env['TEMP'] = env['TMPDIR'] = cfg['temp_root']
    env['HF_HOME'] = str(Path(cfg['cache_root']) / 'huggingface')
    env['XDG_CACHE_HOME'] = cfg['cache_root']
    paths = [str(Path(p).parent) for k in cfg.get('tools', {}) if (p := tool(cfg, k))]
    env['PATH'] = os.pathsep.join(dict.fromkeys(paths + [env.get('PATH', '')]))
    return env


def entry_text(path):
    return path.read_text(encoding='utf-8-sig') if path.exists() else ''


def merge_entry(text):
    if text.count(BEGIN) != text.count(END) or text.count(BEGIN) > 1:
        raise WorkflowError('AGENTS.md managed block is malformed; preserve it and resolve manually.')
    if BEGIN in text:
        if text.index(END) < text.index(BEGIN):
            raise WorkflowError('AGENTS.md managed block markers are reversed.')
        start, end = text.index(BEGIN), text.index(END) + len(END)
        return text[:start] + BLOCK + text[end:]
    return text.rstrip() + ('\n\n' if text.strip() else '') + BLOCK + '\n'


def state_path(project):
    return project / '.novel-video/install-state.json'


def installed_entry_digest(project, state):
    """Verify the adopted entry version, including pre-digest 1.0.1 installs."""
    if 'entry_block_sha256' in state:
        value = state['entry_block_sha256']
        return value if isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value) else None
    rel = '.agents/skills/novel-video-workflow-setup/scripts/workflow.py'
    row = state.get('managed_files', {}).get(rel)
    path = inside(project, rel)
    if not isinstance(row, dict) or not path.is_file() or digest(path) != row.get('sha256'):
        return None
    # Read only the protected old source constant; never execute old workflow code.
    try:
        values = [node.value.value for node in ast.parse(entry_text(path)).body
                  if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'BLOCK' for t in node.targets)
                  and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)]
    except (SyntaxError, ValueError):
        return None
    if len(values) != 1 or not values[0].startswith(BEGIN) or not values[0].endswith(END):
        return None
    return hashlib.sha256(values[0].encode('utf-8')).hexdigest()


def verify_installed(project):
    state = read(state_path(project))
    problems = []
    journal = project / '.novel-video/install-transaction.json'
    if journal.exists() and read(journal).get('status') == 'publishing':
        problems.append('An interrupted installation transaction needs recovery; do not resume production.')
    for rel, row in state['managed_files'].items():
        p = inside(project, rel)
        if not p.is_file() or digest(p) != row['sha256']:
            problems.append(f'Installed file changed/missing: {rel}')
    for rel, expected in state.get('governance_files', {}).items():
        p = inside(project, rel)
        if not p.is_file() or digest(p) != expected:
            problems.append(f'Project governance file changed/missing: {rel}')
    for name in state['skills']:
        root = inside(project, '.agents/skills/' + name)
        declared = {r for r in state['managed_files'] if r.startswith('.agents/skills/' + name + '/')}
        actual = {p.relative_to(project).as_posix() for p in root.rglob('*') if p.is_file()}
        if actual != declared:
            problems.append(f'Unmanaged files inside skill: {name}')
    selected = 'AGENTS.override.md' if (project / 'AGENTS.override.md').exists() else 'AGENTS.md'
    if selected != state.get('entry_file', 'AGENTS.md'):
        problems.append('Project instruction override changed; merge the workflow entry into the active instruction file.')
    text = entry_text(inside(project, state.get('entry_file', 'AGENTS.md')))
    expected = installed_entry_digest(project, state)
    markers = text.count(BEGIN) == 1 and text.count(END) == 1 and text.index(BEGIN) < text.index(END)
    actual = text[text.index(BEGIN):text.index(END) + len(END)] if markers else ''
    if not markers or expected is None or hashlib.sha256(actual.encode('utf-8')).hexdigest() != expected:
        problems.append('Project AGENTS.md managed entry changed/missing.')
    return state, problems


@contextmanager
def install_lock(project):
    directory = inside(project, '.novel-video')
    directory.mkdir(parents=True, exist_ok=True)
    path = inside(project, '.novel-video/install.lock')
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise WorkflowError(f'Installation is locked; verify the owner before recovery: {path}')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump({'pid': os.getpid(), 'at': stamp()}, f)
        yield
    finally:
        path.unlink()


def destination(rel):
    if rel.startswith('skills/'):
        return '.agents/' + rel
    return '.novel-video/distribution/' + rel


def relocate_document(text, rel):
    def replace(match):
        label, href = match.group(1), match.group(2)
        if re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*:', href) or href.startswith('#'):
            return match.group(0)
        target, _, fragment = href.partition('#')
        resolved = posixpath.normpath(posixpath.join(posixpath.dirname(rel), target))
        safe_relative(resolved)
        mapped = os.path.relpath(destination(resolved), posixpath.dirname(destination(rel))).replace('\\', '/')
        return '[' + label + '](' + mapped + ('#' + fragment if fragment else '') + ')'
    return re.sub(r'\[([^\]]+)\]\(([^\s)]+)\)', replace, text)


def install(root, project, updating=False, template=None):
    manifest = verify_distribution(root)
    project.mkdir(parents=True, exist_ok=True)
    for rel in ('.agents/skills', '.novel-video/staging', '.novel-video/distribution', '.novel-video/rules',
                '.novel-video/install-state.json', '.novel-video/废案', CONFIG):
        inside(project, rel)
    with install_lock(project):
        journal = inside(project, '.novel-video/install-transaction.json')
        if journal.exists() and read(journal).get('status') == 'publishing':
            raise WorkflowError('An interrupted installation transaction must be recovered before another install/update.')
        old = None
        if state_path(project).exists():
            old, problems = verify_installed(project)
            if problems:
                raise WorkflowError('Protecting local changes: ' + '; '.join(problems))
            if digest(root / 'release-manifest.json') == old['release_sha256']:
                return {'status': 'ALREADY_CURRENT', 'version': manifest['version'], 'project': str(project)}
            if not updating:
                raise WorkflowError('A workflow is already installed; run update from the new package.')
            if release_version(manifest['version']) <= release_version(old['version']):
                raise WorkflowError('A new release must be strictly newer; downgrade and same-version replacement are blocked.')
            if manifest['interface_major'] != old['interface_major']:
                raise WorkflowError('Incompatible interface update; an explicit migration is required.')
        elif updating:
            raise WorkflowError('No managed installation exists; use install.')
        elif (project / '.novel-video/distribution').exists():
            raise WorkflowError('Existing distribution directory is not owned by a recorded installation.')
        if (project / '.novel-video/rules').exists() and not (old and old.get('governance_files')):
            raise WorkflowError('Existing governance directory is not owned by this installation.')
        for name in manifest['skills']:
            p = inside(project, '.agents/skills/' + name)
            if p.exists() and (not old or name not in old['skills']):
                raise WorkflowError(f'Existing skill is not owned by this package: {p}')
        entry_file = 'AGENTS.override.md' if (project / 'AGENTS.override.md').exists() else 'AGENTS.md'
        entry = inside(project, entry_file)
        previous_entry = entry_text(entry)
        merged = merge_entry(previous_entry)
        cp = config_path(project)
        if not cp.exists():
            raw = read(template or (root / 'config.example.json'))
            raw.setdefault('tools', {})
            raw['tools']['python'] = raw['tools'].get('python') or sys.executable
            write(cp, raw)
        cfg = config(project)
        stage_parent = inside(project, '.novel-video/staging')
        stage_parent.mkdir(parents=True, exist_ok=True)
        archive = inside(project, '.novel-video/废案/' + stamp())
        moved, published = [], []
        with tempfile.TemporaryDirectory(prefix='install-', dir=stage_parent) as temporary:
            staging = Path(temporary)
            managed = {}
            for row in manifest['files']:
                rel = row['path']
                dest = destination(rel)
                p = inside(staging, dest)
                p.parent.mkdir(parents=True, exist_ok=True)
                if not rel.startswith('skills/') and p.suffix == '.md':
                    p.write_text(relocate_document((root / rel).read_text(encoding='utf-8-sig'), rel), encoding='utf-8')
                else:
                    shutil.copyfile(root / rel, p)
                managed[dest] = {'sha256': digest(p), 'source_sha256': row['sha256'], 'release_path': rel}
            targets = ['.agents/skills/' + name for name in manifest['skills']]
            targets += ['.novel-video/distribution']
            has_governance = 'novel-video-workflow-setup' in manifest['skills']
            if has_governance:
                (staging / '.novel-video/rules').mkdir(parents=True)
                targets.append('.novel-video/rules')
            transaction = {'status': 'publishing', 'new_version': manifest['version'],
                           'previous_version': old['version'] if old else None,
                           'archive': str(archive) if old else None,
                           'staging': str(staging), 'targets': targets, 'entry_file': entry_file,
                           'pid': os.getpid(), 'at': stamp()}
            write(journal, transaction)
            # Archive and replace only package-owned directories; never remove a user directory.
            try:
                if old:
                    for name in old['skills']:
                        rel = '.agents/skills/' + name
                        p, dest = inside(project, rel), inside(archive, rel)
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(p), str(dest))
                        moved.append((p, dest))
                    p = inside(project, '.novel-video/distribution')
                    if p.exists():
                        dest = inside(archive, '.novel-video/distribution')
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(p), str(dest))
                        moved.append((p, dest))
                    p = inside(project, '.novel-video/rules')
                    if p.exists():
                        dest = inside(archive, '.novel-video/rules')
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(p), str(dest))
                        moved.append((p, dest))
                    shutil.copyfile(state_path(project), archive / 'install-state.json')
                    (archive / entry_file).write_text(previous_entry, encoding='utf-8')
                    shutil.copyfile(cp, archive / CONFIG)
                for rel in targets:
                    p, staged = inside(project, rel), inside(staging, rel)
                    p.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(staged), str(p))
                    published.append((p, staged))
                entry.write_text(merged, encoding='utf-8')
                governance_files = {}
                if has_governance:
                    helper = project / '.agents/skills/novel-video-workflow-setup/scripts/governance/governance.py'
                    python = tool(cfg, 'python')
                    if not python or not helper.is_file():
                        raise WorkflowError('Project governance initialization requires the configured Python and bundled helper.')
                    check = subprocess.run([python, '-B', '-X', 'utf8', str(helper), 'init', '--project', str(project)],
                                           cwd=project, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
                    if check.returncode:
                        raise WorkflowError('Project governance initialization failed: ' + (check.stdout + check.stderr)[-3000:])
                    governance_files = {p.relative_to(project).as_posix(): digest(p)
                                        for p in (project / '.novel-video/rules').rglob('*') if p.is_file()}
                state = {'schema_version': 1, 'name': NAME, 'version': manifest['version'],
                         'interface_major': manifest['interface_major'],
                         'release_sha256': digest(root / 'release-manifest.json'),
                         'skills': manifest['skills'], 'managed_files': managed,
                         'governance_files': governance_files,
                         'entry_file': entry_file,
                         'entry_block_sha256': hashlib.sha256(BLOCK.encode('utf-8')).hexdigest(),
                         'installed_at': stamp(), 'reload_required': True,
                         'archive': str(archive) if old else None}
                write(state_path(project), state)
            except BaseException:
                for p, staged in reversed(published):
                    if p.exists():
                        staged.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(p), str(staged))
                for p, dest in reversed(moved):
                    if dest.exists():
                        p.parent.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(dest), str(p))
                if previous_entry:
                    entry.write_text(previous_entry, encoding='utf-8')
                elif entry.exists():
                    entry.unlink()
                transaction['status'] = 'rolled_back'
                write(journal, transaction)
                raise
            transaction['status'] = 'complete'
            write(journal, transaction)
        if old:
            write(archive / '归档映射.json', {'replaced_by': manifest['version'], 'previous': old['version'],
                  'files': old['managed_files'], 'default_read': False})
        for p in ('downloads', 'work', 'outputs'):
            (project / p).mkdir(exist_ok=True)
        return {'status': 'INSTALLED_RELOAD_REQUIRED', 'version': manifest['version'],
                'project': str(project), 'config': str(cp), 'skills': len(manifest['skills']),
                'archive': str(archive) if old else None}


def doctor(project, production=False):
    cfg = config(project)
    state, problems = verify_installed(project)
    tools = {}
    for key in ('python', 'ffmpeg', 'ffprobe', 'ego_browser', 'dreama'):
        p = tool(cfg, key)
        tools[key] = {'path': p, 'found': p is not None}
        if p and key in ('python', 'ffmpeg', 'ffprobe'):
            flag = '--version' if key == 'python' else '-version'
            try:
                proc = subprocess.run([p, flag], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=15)
                output = (proc.stdout or proc.stderr).splitlines()
                tools[key].update({'version_exit_code': proc.returncode, 'version': output[0] if output else ''})
                if proc.returncode:
                    tools[key]['found'] = False
            except (OSError, subprocess.TimeoutExpired) as exc:
                tools[key].update({'found': False, 'error': str(exc)})
    missing = [k for k in ('ffmpeg', 'ffprobe', 'ego_browser') if not tools[k]['found']]
    if cfg.get('image_route') == 'dreama' and not tools['dreama']['found']:
        missing.append('dreama')
    if not tools['python']['found']:
        problems.append('Configured Python is unavailable.')
    elif not re.search(r'Python 3\.(1[0-9]|[2-9][0-9])\.', tools['python'].get('version', '')):
        problems.append('Python 3.10+ is required.')
    subtitle_python = tool(cfg, 'subtitle_python') if cfg.get('tools', {}).get('subtitle_python') else tool(cfg, 'python')
    subtitle_dependencies = 'MISSING'
    if subtitle_python:
        try:
            check = subprocess.run([subtitle_python, '-c', 'import sys; assert (3,10) <= sys.version_info[:2] < (3,14); import PIL, fontTools, av, faster_whisper'],
                                   capture_output=True, timeout=30)
            subtitle_dependencies = 'IMPORT_PASS' if check.returncode == 0 else 'MISSING'
        except (OSError, subprocess.TimeoutExpired):
            pass
    if subtitle_dependencies != 'IMPORT_PASS':
        missing.append('subtitle_python_dependencies')
    if not cfg.get('sfx_library') or not Path(cfg['sfx_library']).exists():
        missing.append('configured_sfx_library_or_documented_existing_effects_plan')
    duplicates = []
    for root in (Path.home() / '.agents/skills', Path(os.environ.get('CODEX_HOME', Path.home() / '.codex')) / 'skills'):
        for name in state['skills']:
            p = root / name / 'SKILL.md'
            if p.exists() and not p.resolve().is_relative_to(project):
                duplicates.append(str(p))
    required_missing, intake_blockers, intake_questions = list(missing), [], []
    selected_goals = None
    context = project_intake(project)
    if context.get('workflow_intake'):
        helper = intake_module()
        try:
            record = helper.load_intake(context, project)
            helper.validate_intake(record, expected_project_id=context.get('project_id'))
            selected_goals = record['goals']
            intake_questions = helper.questions(record)
            actions = helper.allowed_actions(record)
            required = set()
            if actions & {'voice', 'video', 'hd', 'post'}:
                required.update(('ffmpeg', 'ffprobe'))
            elif 'image' in actions:
                required.add('ffprobe')
            if actions & {'voice', 'binding', 'video', 'hd'}:
                required.add('ego_browser')
            if 'image' in actions and cfg.get('image_route') == 'dreama':
                required.add('dreama')
            if 'post' in actions:
                required.add('subtitle_python_dependencies')
            required_missing = [name for name in missing if name in required]
        except (ValueError, OSError, TypeError, KeyError) as exc:
            intake_blockers.append(str(exc))
    elif production:
        intake_blockers.append('INTAKE_RECORD_REQUIRED_FOR_SELECTED_GOAL_CHECK')
    return {'status': 'BLOCKED' if problems or (production and (required_missing or intake_blockers)) else 'PASS',
            'scope': 'installed_files_and_local_tool_discovery', 'version': state['version'],
            'problems': problems, 'tools': tools, 'missing_production_tools': missing,
            'selected_goals': selected_goals, 'required_missing_for_selected_goals': required_missing,
            'selected_goal_blockers': intake_blockers,
            'pending_intake_questions': intake_questions,
            'duplicate_skill_entries': duplicates,
            'host_skill_loading': 'VERIFY_IN_NEW_CODEX_SESSION',
            'platform_authentication': 'NOT_VERIFIED', 'model_and_slots': 'NOT_VERIFIED',
            'subtitles_dependencies': subtitle_dependencies,
            'actual_media_quality': 'NOT_VERIFIED', 'user_acceptance': 'NOT_VERIFIED',
            'ready_for_production': False,
            'note': 'Local integrity is separate from host loading, accounts, model access and actual media review.'}


def run_skill(project, name, args):
    cfg = config(project)
    state, problems = verify_installed(project)
    if problems:
        raise WorkflowError('; '.join(problems))
    if name not in state['skills'] or not re.fullmatch(r'[a-z0-9-]+', name):
        raise WorkflowError('Skill is not managed by this workflow package.')
    if args and args[0] == '--':
        args = args[1:]
    if not args:
        raise WorkflowError('Provide a relative Python script and its arguments after --.')
    script = inside(Path(cfg['skills_root']) / name, args[0])
    if not script.is_file() or script.suffix != '.py':
        raise WorkflowError('Only an existing skill Python script can be run.')
    python = tool(cfg, 'subtitle_python' if name == 'fixed-two-line-subtitles' and cfg.get('tools', {}).get('subtitle_python') else 'python')
    if not python:
        raise WorkflowError('Configured Python is unavailable.')
    if name == 'fixed-two-line-subtitles':
        supported = subprocess.run([python, '-c', 'import sys; raise SystemExit(not ((3,10) <= sys.version_info[:2] < (3,14)))'], capture_output=True)
        if supported.returncode:
            raise WorkflowError('Subtitle runtime requires Python 3.10-3.13; configure tools.subtitle_python separately.')
    child_args = list(args[1:])
    if name == 'fixed-two-line-subtitles' and script.name == 'subtitles.py':
        child_args = subtitle_arguments(project, cfg, child_args)
    return subprocess.call([python, '-B', '-X', 'utf8', str(script), *child_args],
                           cwd=project, env=environment(project, cfg))


def subtitle_arguments(project, cfg, args):
    """Use the selected language for ASR; accent remains in the project profile."""
    context = project_intake(project)
    if not context.get('workflow_intake') or not args or args[0] not in ('audio', 'text', 'timed'):
        return list(args)
    helper = intake_module()
    record = helper.require_action(context, project, 'post')
    args = list(args)
    if args[0] == 'audio':
        language = record['localization']['production_language'].split('-')[0].lower()
        supplied = [args[i + 1] for i, arg in enumerate(args[:-1]) if arg == '--language']
        supplied += [arg.split('=', 1)[1] for arg in args if arg.startswith('--language=')]
        if len(supplied) > 1 or supplied and supplied[0] != language:
            raise WorkflowError('SUBTITLE_LANGUAGE_CONFLICT_WITH_CURRENT_INTAKE')
        if not supplied:
            args += ['--language', language]
        if not any(arg == '--cache-dir' or arg.startswith('--cache-dir=') for arg in args):
            args += ['--cache-dir', str(Path(cfg['cache_root']) / 'subtitles-models')]
    return args


def self_test(project):
    cfg = config(project)
    state, problems = verify_installed(project)
    if problems:
        raise WorkflowError('; '.join(problems))
    logs = inside(project, '.novel-video/validation/' + stamp())
    logs.mkdir(parents=True)
    skills = Path(cfg['skills_root'])
    python = tool(cfg, 'python')
    if not python:
        raise WorkflowError('Configured Python is unavailable; repair tools.python before self-test.')
    env = environment(project, cfg)
    env['R3_SKILLS_ROOT'] = cfg['skills_root']
    for name in ('ffmpeg', 'ffprobe'):
        p = tool(cfg, name)
        if p:
            env['NOVEL_VIDEO_' + name.upper()] = p
            env['SFX_' + name.upper()] = p
    jobs = [('installer', 'novel-video-workflow-setup', 'test_workflow.py'),
            ('shared-intake', 'novel-video-workflow-setup', 'test_workflow_intake.py'),
            ('skills-root', 'novel-video-workflow-setup', 'test_skills_root.py'),
            ('unified-setup', 'novel-video-workflow-setup', 'test_unified_setup.py'),
            ('governance', 'novel-video-workflow-setup', 'test_governance.py'),
            ('controller', 'drama-novel-video-controller', 'test*.py'),
            ('novel-parallel', 'drama-prompt-generator', 'test_novel_parallel139.py'),
            ('paper-boundary', 'drama-prompt-generator', 'test_resource_code_paper.py'),
            ('remake-source-timing', 'drama-prompt-generator', 'test_remake_source_timing.py'),
            ('local-header-repair', 'drama-prompt-generator', 'test_local_header_author_repair.py'),
            ('remake-prompt-binding', 'drama-prompt-generator', 'test_r3_remake_prompt_binding.py'),
            ('identity-performance', 'drama-prompt-generator', 'test_r4_identity_perf.py'),
            ('asset-intake', 'drama-asset-workflow', 'test_asset_intake.py'),
            ('asset-native', 'drama-asset-workflow', 'scripts/run_tests.py'),
            ('cast-plan-native', 'drama-asset-workflow-cast-plan', 'scripts/run_tests.py'),
            ('text-handoff', 'hit-drama-novel-adapter', 'test_unified_text.py'),
            ('script-extraction', 'hit-drama-novel-adapter', 'test_extraction.py'),
            ('source-analysis', 'drama-remake-adaptation-pipeline', 'test_analysis_preflight.py'),
            ('source-parents', 'drama-remake-adaptation-pipeline', 'test_preflight.py'),
            ('sfx-timeline', 'ffmpeg-skill', 'test_sfx_timeline.py'),
            ('sfx-original-audio', 'ffmpeg-skill', 'test_sfx_audio_preservation.py')]
    results = []
    for label, name, pattern in jobs:
        skill = skills / name
        if label in ('asset-native', 'cast-plan-native'):
            runner = skill / pattern
            if not runner.is_file():
                raise WorkflowError(f'Expected self-test is missing: {name}/{pattern}')
            cmd = [python, '-B', '-X', 'utf8', str(runner), '--work-dir', str(logs / (label + '-work')),
                   '--report', str(logs / (label + '-report.json'))]
        else:
            tests = skill / ('scripts/governance' if label == 'governance' else 'tests')
            if not list(tests.glob(pattern)):
                raise WorkflowError(f'Expected self-test is missing: {name}/{pattern}')
            cmd = [python, '-B', '-X', 'utf8', '-m', 'unittest', 'discover', '-s', str(tests), '-p', pattern]
        job_env = dict(env)
        job_env['PYTHONPATH'] = os.pathsep.join([str(skill), str(skill / 'scripts')] + ([env['PYTHONPATH']] if env.get('PYTHONPATH') else []))
        proc = subprocess.run(cmd, cwd=project, env=job_env, capture_output=True, text=True, encoding='utf-8', errors='replace')
        log = logs / (label + '.log')
        log.write_text(proc.stdout + proc.stderr, encoding='utf-8')
        result_text = proc.stdout + proc.stderr
        results.append({'name': label, 'exit_code': proc.returncode, 'log': str(log),
                        'sha256': digest(log), 'skipped': re.findall(r'skipped=\d+', result_text)})
    subtitle_python = tool(cfg, 'subtitle_python') if cfg.get('tools', {}).get('subtitle_python') else None
    if cfg.get('tools', {}).get('subtitle_python') and not subtitle_python:
        raise WorkflowError('Configured subtitle_python is unavailable.')
    if subtitle_python:
        cmd = [subtitle_python, '-B', '-X', 'utf8', '-m', 'unittest', 'discover',
               '-s', str(skills / 'fixed-two-line-subtitles/tests'), '-p', 'test_subtitles.py']
        proc = subprocess.run(cmd, cwd=project, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
        log = logs / 'subtitle-layout.log'
        log.write_text(proc.stdout + proc.stderr, encoding='utf-8')
        results.append({'name': 'subtitle-layout', 'exit_code': proc.returncode, 'log': str(log),
                        'sha256': digest(log), 'skipped': []})
    else:
        results.append({'name': 'subtitle-layout', 'exit_code': 0, 'skipped': ['tools.subtitle_python not configured']})
    report = {'status': 'PASS' if all(x['exit_code'] == 0 for x in results) else 'BLOCKED',
              'scope': 'offline_synthetic_and_installation', 'checks': results,
              'test_selection_scope': 'selected_integration_jobs; controller tests directory fully discovered',
              'release_sha256': state['release_sha256'],
              'tools': {name: {'path': p, 'sha256': digest(p)} for name in ('ffmpeg', 'ffprobe') if (p := tool(cfg, name))},
              'coverage_complete': not any(x.get('skipped') for x in results),
              'platform': 'NOT_VERIFIED', 'actual_media_quality': 'NOT_VERIFIED'}
    write(logs / 'result.json', report)
    report['report'] = str(logs / 'result.json')
    return report


def intake_module():
    path = Path(__file__).resolve().with_name('workflow_intake.py')
    spec = importlib.util.spec_from_file_location('portable_workflow_intake', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def project_intake(project):
    state = project / 'work/novel-video.json'
    if state.is_file():
        value = read(state)
        if value.get('project_root') != str(project.resolve()):
            raise WorkflowError('Intake state belongs to a different project root.')
        return value
    return {'project_id': None}


def route_module():
    path = Path(__file__).resolve().with_name('route_gate.py')
    spec = importlib.util.spec_from_file_location('portable_route_gate', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def intake_status(project, record=None, action=None):
    helper = intake_module()
    state = project_intake(project)
    bound = state.get('workflow_intake')
    gate = route_module()
    if record:
        path = Path(record).resolve()
        context = helper.load_intake({'workflow_intake': {'path': str(path), 'sha256': digest(path)}}, path.parent)
        if bound:
            prior = helper.load_intake(state, project)
            helper.validate_intake(prior, expected_project_id=state.get('project_id'))
            blocker = None
            if prior['source_kind'] != context.get('source_kind') or prior['project_id'] != context.get('project_id'):
                blocker = 'ROUTE_CONFLICTS_WITH_EXISTING_PROJECT'
            elif not gate.decision_pending(prior):
                if gate.decision_key(prior) != gate.decision_key(context):
                    blocker = 'INTAKE_RECORDED_ROUTE_DECISION_CHANGED'
            if blocker:
                return {'status': 'BLOCKED', 'project': str(project), 'route': prior['source_kind'],
                        'questions': [], 'blockers': [blocker], 'quality_verified_by_tool': False}
    else:
        context = state
        if bound:
            report = helper.check_intake(context, project)
            if report['status'] == 'BLOCKED':
                return dict(report, project=str(project))
            route = gate.bound_route(helper.load_intake(context, project), state, helper.file_ref)
            if route['status'] != 'READY':
                return dict(route, project=str(project))
            if action:
                report = helper.check_intake(context, project, action)
            return dict(report, project=str(project), route=route['route'])
        if state.get('project_id'):
            return dict(gate.inspect_route({},helper.file_ref), project=str(project),
                        blockers=['EXISTING_PROJECT_INTAKE_RECORD_REQUIRED'])
    route = (gate.bound_route(context,state,helper.file_ref) if bound
             else gate.inspect_route(context,helper.file_ref))
    if route['status'] != 'READY':
        return dict(route, project=str(project))
    return dict(helper.check_intake(context, project, action), project=str(project), route=route['route'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for command in ('install', 'update', 'doctor', 'self-test', 'run', 'intake'):
        p = sub.add_parser(command)
        p.add_argument('--project', required=True)
        if command in ('install', 'update'):
            p.add_argument('--config')
        if command == 'doctor':
            p.add_argument('--production', action='store_true')
        if command == 'intake':
            p.add_argument('--record')
            p.add_argument('--action')
        if command == 'run':
            p.add_argument('--skill', required=True)
            p.add_argument('args', nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        project = project_path(args.project)
        if args.command in ('install', 'update'):
            result = install(distribution(), project, args.command == 'update', args.config)
        elif args.command == 'doctor':
            result = doctor(project, args.production)
        elif args.command == 'self-test':
            result = self_test(project)
        elif args.command == 'intake':
            result = intake_status(project, args.record, args.action)
        else:
            return run_skill(project, args.skill, args.args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return int(result['status'] == 'BLOCKED')
    except (WorkflowError, OSError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({'status': 'BLOCKED', 'error': str(exc)}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
