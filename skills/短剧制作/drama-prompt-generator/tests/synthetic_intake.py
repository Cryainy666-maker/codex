"""Synthetic local intake evidence for tests only; never a real user decision."""
import hashlib
import json
from pathlib import Path

def make(source, project_id, language, *, kind='script', goals=None, actions=None, tag=''):
    source = Path(source).resolve()
    base = source.parent
    evidence = base / ('synthetic_intake_evidence' + tag + '.txt')
    evidence.write_text('SYNTHETIC TEST ONLY: source coverage, boundary and actions are fictional.', encoding='utf-8')
    def ref(path):
        path = Path(path).resolve()
        return {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
    src = dict(ref(source), role='primary')
    scope = {'description': 'synthetic test source'}
    record = {'protocol': 'workflow-intake/1', 'project_id': project_id, 'source_kind': kind,
      'sources': [src], 'scope': scope, 'goals': goals or ['prompts'],
      'localization': {'mode': 'preserve', 'production_language': language, 'target_readers': ['synthetic'],
        'setting': {'country': 'fictional', 'period': 'fictional'}, 'decision': ref(evidence)},
      'paywall': {'status': 'confirmed', 'basis': 'source', 'scan': {'coverage': 'complete',
        'finding': 'found', 'scope': scope, 'sources': [ref(source)], 'evidence': ref(evidence),
        'locations': ['synthetic marker']}, 'last_free_episode': '1', 'first_paid_episode': '2'},
      'authorization': {'actions': actions or ['prompt'], 'evidence': ref(evidence)}}
    path = base / ('synthetic_intake' + tag + '.json')
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
    return path


def rebind_changed(project, base):
    """Assert old intake refuses the changed synthetic project, then issue distinct fixture evidence."""
    import uuid
    import prompt_workflow
    base = Path(base)
    source = Path(project['sources']['script']['path'])
    if not source.is_absolute(): source = base / source
    try:
        prompt_workflow.require_prompt_intake(project, base, source)
    except ValueError as exc:
        assert str(exc).startswith(('INTAKE_', 'PAYWALL_', 'GOAL_', 'AUTHORIZATION_')), str(exc)
    else:
        raise AssertionError('expected old synthetic intake to reject changed project')
    path = make(source, project['project_id'], project.get('production_language', 'es'), tag='-' + uuid.uuid4().hex)
    project['workflow_intake'] = {'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def forbid_audio_io():
    from contextlib import ExitStack
    from unittest import mock
    extensions = {'.wav', '.mp3', '.m4a', '.aac', '.flac', '.ogg', '.opus'}
    check, read = Path.is_file, Path.read_bytes
    def checked(path):
        if path.suffix.lower() in extensions: raise AssertionError('no audio probe')
        return check(path)
    def guarded_read(path):
        if path.suffix.lower() in extensions: raise AssertionError('no audio reads')
        return read(path)
    stack = ExitStack()
    stack.enter_context(mock.patch.object(Path, 'is_file', autospec=True, side_effect=checked))
    stack.enter_context(mock.patch.object(Path, 'read_bytes', autospec=True, side_effect=guarded_read))
    return stack
