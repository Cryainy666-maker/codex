"""Resolve the existing workflow configuration without following skill junctions."""
import importlib.util
import os
from pathlib import Path


def skills_root(entry_file):
    explicit = os.environ.get('NOVEL_VIDEO_CONFIG')
    override = os.environ.get('NOVEL_VIDEO_SKILLS_ROOT')
    if explicit:
        config = Path(explicit).expanduser().absolute()
        if config.name != 'novel-video.config.json' or not config.is_file():
            raise ValueError('CONFIG_FILE_NOT_FOUND:' + str(config))
        workflow = Path(__file__).with_name('workflow.py')
        spec = importlib.util.spec_from_file_location('novel_video_setup_config', workflow)
        api = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(api)
        root = Path(api.config(config.parent.resolve())['skills_root'])
        if override and Path(override).expanduser().resolve() != root.resolve():
            raise ValueError('SKILLS_ROOT_CONFIG_MISMATCH')
    elif override:
        root = Path(override).expanduser().absolute()
    else:
        logical = Path(entry_file).absolute().parents[2]
        root = (logical if logical.name.lower() == 'skills' else
                Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex').expanduser().absolute() / 'skills')
    if not (root / 'novel-video-workflow-setup/SKILL.md').is_file() or not (root / 'novel-video-workflow-setup/scripts/workflow_intake.py').is_file():
        raise ValueError('SKILLS_ROOT_DEPENDENCY_UNAVAILABLE:' + str(root))
    return root
