"""Read-only preflight for an explicitly selected native prompt HTML."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def current_checker():
    root = os.environ.get('NOVEL_VIDEO_SKILLS_ROOT')
    config = os.environ.get('NOVEL_VIDEO_CONFIG')
    if not root and config:
        path = Path(config).expanduser().resolve()
        value = json.loads(path.read_text(encoding='utf-8-sig')).get('skills_root')
        if not isinstance(value, str) or not value.strip():
            raise ValueError('CONFIG_SKILLS_ROOT_REQUIRED')
        root = str((path.parent / value).resolve())
    if not root:
        root = str(Path(os.environ.get('CODEX_HOME', str(Path.home()/'.codex'))) / 'skills')
    return (Path(root).expanduser().resolve()/'drama-prompt-generator/scripts/prompt_workflow.py').resolve()


def main():
    parser = argparse.ArgumentParser()
    for name in ('project', 'state', 'html', 'prompt-workflow'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    html = Path(args.html).resolve()
    try:
        if html.name != '00_提示词.html' or not html.is_file():
            raise ValueError('NATIVE_PROMPT_HTML_REQUIRED')
        checker = Path(args.prompt_workflow).resolve()
        if checker != current_checker() or not checker.is_file():
            raise ValueError('CURRENT_PROMPT_WORKFLOW_REQUIRED')
        result = subprocess.run([sys.executable, '-B', str(checker), 'verify-delivery', '--project', args.project,
                                 '--state', args.state, '--out', str(html.parent)], capture_output=True,
                                text=True, encoding='utf8', env=dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8'), timeout=120)
        if result.returncode:
            raise ValueError('PROMPT_DELIVERY_VERIFY_FAILED:' + result.stdout[:500] + result.stderr[:500])
        report = json.loads(result.stdout)
        if (report.get('status') != 'NATIVE_DELIVERY_CURRENT' or Path(report.get('html_path','')).resolve() != html
                or report.get('html_sha256') != hashlib.sha256(html.read_bytes()).hexdigest()):
            raise ValueError('PROMPT_DELIVERY_HTML_MISMATCH')
        print(json.dumps(report, ensure_ascii=False))
        return 0
    except (OSError, ValueError, TypeError, subprocess.TimeoutExpired) as exc:
        print(json.dumps({'status':'BLOCKED','errors':[{'code':'NATIVE_PROMPT_PREFLIGHT_FAILED','message':str(exc)}]}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    sys.exit(main())
