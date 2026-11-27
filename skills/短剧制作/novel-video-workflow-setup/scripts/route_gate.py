"""Resolve the initial user decision without inferring intent from media attachments."""
import json
import os
from pathlib import Path

ROUTES = (
    ('novel', '从小说制作'),
    ('script', '按采用剧本制作'),
    ('video', '原片复刻'),
    ('existing', '接着已有成果做'),
)


def route_question():
    return {'id': 'route', 'question': '这次走哪条制作路线？',
            'options': [{'id': key, 'label': label} for key, label in ROUTES]}


def evidence_contains(text, quote):
    try:
        record = json.loads(text)
    except ValueError:
        return quote in text

    def strings(node):
        if isinstance(node, str):
            yield node
        elif isinstance(node, list):
            for value in node:
                yield from strings(value)
        elif isinstance(node, dict):
            author = node.get('author')
            role = node.get('role') or (author.get('role') if isinstance(author, dict) else None)
            if role not in ('assistant', 'system', 'developer', 'tool', 'model'):
                yield from strings(list(node.values()))

    return any(quote in value.replace('\r\n', '\n') for value in strings(record))


def decision_key(record):
    decision = record.get('route_decision')
    if not isinstance(decision, dict) or not isinstance(decision.get('evidence'), dict):
        return None
    evidence = decision['evidence']
    path = evidence.get('path')
    if not isinstance(path, str):
        return None
    base = Path(getattr(record, 'base', Path.cwd()))
    return decision.get('choice'), decision.get('user_decision'), evidence.get('sha256'), os.path.normcase(str((base / path).resolve()))


def decision_pending(record):
    decision = record.get('route_decision')
    return decision is None or (isinstance(decision, dict) and
        all(decision.get(key) in (None, '') for key in ('choice', 'user_decision', 'evidence')))


def selected_route(choice):
    return {'status': 'READY', 'route': choice, 'questions': [], 'blockers': [],
            'quality_verified_by_tool': False}


def inspect_route(record, file_ref):
    decision = record.get('route_decision')
    if decision_pending(record):
        return {'status': 'NEEDS_INPUT', 'route': None, 'questions': [route_question()],
                'blockers': ['ROUTE_DECISION_REQUIRED'], 'quality_verified_by_tool': False}
    try:
        if not isinstance(decision, dict):
            raise ValueError('ROUTE_DECISION_INVALID')
        choice, quote = decision.get('choice'), decision.get('user_decision')
        if choice not in dict(ROUTES) or choice != record.get('source_kind'):
            raise ValueError('ROUTE_DECISION_SOURCE_KIND_MISMATCH')
        if not isinstance(quote, str) or not quote.strip():
            raise ValueError('ROUTE_DECISION_QUOTE_REQUIRED')
        try:
            path = file_ref(decision.get('evidence'), getattr(record, 'base', None))
            has_quote = evidence_contains(path.read_text(encoding='utf-8-sig'), quote.strip().replace('\r\n', '\n'))
        except (OSError, ValueError) as error:
            raise ValueError('ROUTE_DECISION_EVIDENCE_INVALID:' + str(error)) from error
        if not has_quote:
            raise ValueError('ROUTE_DECISION_QUOTE_NOT_IN_EVIDENCE')
    except (OSError, ValueError, TypeError) as error:
        return {'status': 'BLOCKED', 'route': None, 'questions': [], 'blockers': [str(error)],
                'quality_verified_by_tool': False}
    return selected_route(choice)


def bound_route(record, state, file_ref):
    if not decision_pending(record):
        return inspect_route(record, file_ref)
    if record['source_kind'] != 'video':
        return selected_route(record['source_kind'])
    preflight = state.get('remake_preflight')
    # The controller writes this snapshot after a completed, validated remake preflight.
    if (isinstance(preflight, dict) and preflight.get('adapter_sha256') and
            all(isinstance(preflight.get(key), dict) and preflight[key].get('path') and
                preflight[key].get('sha256') for key in ('project', 'adoption'))):
        return selected_route('video')
    migration_ref = state.get('intake_migration_decision')
    if migration_ref:
        try:
            path = file_ref(migration_ref, state.get('project_root'))
            migration = json.loads(path.read_text(encoding='utf-8-sig'))
            if (migration.get('choice') == 'video' and migration.get('project_id') == state.get('project_id')
                    and migration.get('source_sha256') == state.get('source', {}).get('sha256')):
                return inspect_route(dict(record, route_decision=migration),
                                     lambda reference, _: file_ref(reference, path.parent))
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            pass
    return inspect_route(record, file_ref)
