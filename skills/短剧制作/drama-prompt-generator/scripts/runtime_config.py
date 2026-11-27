"""Bootstrap the workflow-owned resolver only when a professional handoff needs it."""
import importlib.util
import hashlib
import os
from pathlib import Path


def handoff_dependencies():
    config = os.environ.get('NOVEL_VIDEO_CONFIG')
    if config:
        config_path = Path(config).expanduser().absolute()
        if config_path.name != 'novel-video.config.json' or not config_path.is_file():
            raise ValueError('CONFIG_FILE_NOT_FOUND:' + str(config_path))
        bootstrap_root = config_path.parent / '.agents/skills'
    elif os.environ.get('NOVEL_VIDEO_SKILLS_ROOT'):
        bootstrap_root = Path(os.environ['NOVEL_VIDEO_SKILLS_ROOT']).expanduser().absolute()
    else:
        logical = Path(__file__).absolute().parents[2]
        bootstrap_root = (logical if logical.name.lower() == 'skills' else
                          Path(os.environ.get('CODEX_HOME', Path.home() / '.codex')).expanduser().absolute() / 'skills')
    resolver = bootstrap_root / 'novel-video-workflow-setup/scripts/skills_root.py'
    if not resolver.is_file():
        raise ValueError('SKILLS_ROOT_DEPENDENCY_UNAVAILABLE:' + str(resolver))
    before = resolver.read_bytes()
    spec = importlib.util.spec_from_file_location('prompt_skills_root', resolver)
    if not spec or not spec.loader:
        raise ValueError('SKILLS_ROOT_DEPENDENCY_UNAVAILABLE:' + str(resolver))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    root = module.skills_root(__file__)
    if resolver.read_bytes() != before:
        raise ValueError('SKILLS_ROOT_RESOLVER_CHANGED')
    return {'resolver_sha256': hashlib.sha256(before).hexdigest(), 'resolver': resolver,
            'validator': root / 'hit-drama-novel-adapter/scripts/unified_text.py',
            'shared': root / 'novel-video-workflow-setup/scripts/workflow_intake.py'}
