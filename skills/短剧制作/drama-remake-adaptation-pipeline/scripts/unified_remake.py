"""Read-only remake handoff checks. Evidence integrity is not a semantic review."""
import argparse
import importlib.util
import json
import math
import os
from datetime import datetime
import sys
from pathlib import Path

sys.dont_write_bytecode = True


def skills_root():
    config = os.environ.get('NOVEL_VIDEO_CONFIG')
    logical = Path(__file__).absolute().parents[2]
    root = (Path(config).expanduser().absolute().parent / '.agents/skills' if config else
            Path(os.environ['NOVEL_VIDEO_SKILLS_ROOT']).expanduser().absolute() if os.environ.get('NOVEL_VIDEO_SKILLS_ROOT') else
            logical if logical.name.lower() == 'skills' else
            Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex').expanduser().absolute() / 'skills')
    path = root / 'novel-video-workflow-setup/scripts/skills_root.py'
    if not path.is_file() or (path.parent.name == 'scripts' and not (path.parent.parent / 'SKILL.md').is_file()):
        raise ValueError('SKILLS_ROOT_DEPENDENCY_UNAVAILABLE:' + str(path))
    spec = importlib.util.spec_from_file_location('novel_video_skills_root', path)
    resolver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(resolver)
    return resolver.skills_root(__file__)


def module(name, path):
    if not path.is_file() or (path.parent.name == 'scripts' and not (path.parent.parent / 'SKILL.md').is_file()):
        raise ValueError('DEPENDENCY_UNAVAILABLE:' + str(path))
    spec = importlib.util.spec_from_file_location(name, path)
    if not spec or not spec.loader:
        raise ValueError('DEPENDENCY_UNAVAILABLE:' + str(path))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def read(path):
    with Path(path).open(encoding='utf-8-sig') as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError('OBJECT_REQUIRED:' + str(path))
    return value


def review_time(value):
    try: stamp = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except (ValueError, TypeError, AttributeError) as exc: raise ValueError('REMAKE_REVIEW_TIME_REQUIRED') from exc
    if stamp.utcoffset() is None: raise ValueError('REMAKE_REVIEW_TIMEZONE_REQUIRED')
    return stamp


def analysis_scope(scope):
    if not isinstance(scope,dict): return scope
    return {key:value for key,value in scope.items() if key != 'production_episodes'}


def compatible_analysis_intake(api, current, snapshot, base):
    """Source analysis does not depend on the later output episode decision."""
    historic=api.load_intake({'workflow_intake':snapshot},base)
    def projection(record):
        root=getattr(record,'base',base)
        def norm(value):
            if isinstance(value,dict):
                if 'path' in value and 'sha256' in value:
                    path=api.file_ref(value,root)
                    return {**{k:norm(v) for k,v in value.items() if k not in ('path','sha256')},
                            'path':str(path).casefold(),'sha256':value['sha256'].lower()}
                return {k:norm(v) for k,v in value.items()}
            if isinstance(value,list):return [norm(x) for x in value]
            return value
        selected=[row for row in record.get('sources',[]) if row.get('role')!='derived' or row.get('text_source') is True]
        payload={k:v for k,v in record.items() if k not in ('goals','authorization','sources','paywall')}
        if isinstance(payload.get('localization'),dict):
            payload['localization']={k:v for k,v in payload['localization'].items() if k!='accent'}
        payload['scope']=analysis_scope(payload.get('scope'))
        payload['sources']=selected
        return norm(payload)
    if projection(current)!=projection(historic):raise ValueError('REMAKE_ANALYSIS_SOURCE_INTAKE_CHANGED')
    return historic


def adoption_refs(project_id, adoption_path, expected_sources=None, expected_scope=None, current_intake=None, intake_api=None, stages=('analysis','script')):
    contract = module('remake_contract_check', skills_root() / 'drama-prompt-generator/scripts/remake_contract.py')
    adoption_path = Path(adoption_path).resolve()
    record = read(adoption_path)
    if record.get('protocol') != 'remake-internal-adoption/1' or record.get('project_id') != project_id:
        raise ValueError('INTERNAL_ADOPTION_PROJECT_OR_PROTOCOL')
    if not isinstance(record.get('scope'), dict) or not isinstance(record['scope'].get('description'), str) or not record['scope']['description'].strip():
        raise ValueError('INTERNAL_ADOPTION_SCOPE_REQUIRED')
    if expected_scope is not None:
        same = (record['scope'] == expected_scope if 'script' in stages else
                analysis_scope(record['scope']) == analysis_scope(expected_scope))
        if not same: raise ValueError('INTERNAL_ADOPTION_SCOPE_OR_INTAKE_STALE')
    for key in ('authorization', 'decision'):
        path = contract.valid_ref(record.get(key), adoption_path.parent)
        if path.stat().st_size == 0:
            raise ValueError('INTERNAL_ADOPTION_EVIDENCE_EMPTY:' + key)
    refs = {}
    intake_api = intake_api or module('remake_history_intake',skills_root() / 'novel-video-workflow-setup/scripts/workflow_intake.py')
    text_api = module('remake_history_compat',skills_root() / 'hit-drama-novel-adapter/scripts/unified_text.py')
    for stage in stages:
        row = record.get('stages', {}).get(stage, {})
        source = contract.valid_ref(row.get('source_map'), adoption_path.parent)
        snapshot = row.get('intake_snapshot')
        sensitive=row.get('paywall_sensitive')
        if not isinstance(sensitive,bool) or (stage=='analysis' and sensitive):
            raise ValueError('REMAKE_PAYWALL_DEPENDENCY_INVALID:' + stage)
        if current_intake is None:
            historic=intake_api.load_intake({'workflow_intake':snapshot},adoption_path.parent)
        elif stage == 'analysis':
            historic=compatible_analysis_intake(intake_api,current_intake,snapshot,adoption_path.parent)
        else:
            historic=text_api.compatible_intake(intake_api,current_intake,snapshot,adoption_path.parent,paywall_sensitive=sensitive)
        history_sha=contract.digest(historic.path)
        stage_scope=historic.get('scope')
        same_scope=(analysis_scope(stage_scope)==analysis_scope(record['scope']) if stage=='analysis' else stage_scope==record['scope'])
        if historic.get('project_id') != project_id or not same_scope:
            raise ValueError('INTERNAL_ADOPTION_SCOPE_OR_INTAKE_STALE')
        history_sources={str(intake_api.file_ref(item,historic.base)).casefold():item['sha256'].lower() for item in historic['sources']}
        if contract.valid_ref(row.get('authorization'),adoption_path.parent) != intake_api.file_ref(historic['authorization']['evidence'],historic.base):
            raise ValueError('REMAKE_HISTORICAL_AUTHORIZATION_MISMATCH')
        if stage == 'script':
            manuscript = contract.valid_ref(row.get('manuscript'), adoption_path.parent)
            manuscript_ref = read(source).get('adopted_script')
            if contract.valid_ref(manuscript_ref, source.parent) != manuscript:
                raise ValueError('REMAKE_CURRENT_SCRIPT_MANUSCRIPT_MISMATCH')
            if expected_sources is not None and expected_sources.get(str(manuscript).casefold()) != row['manuscript']['sha256'].lower():
                raise ValueError('REMAKE_CURRENT_SCRIPT_NOT_IN_INTAKE')
        reviews = row.get('reviews', {})
        if not isinstance(reviews, dict): raise ValueError('REMAKE_THREE_REVIEWS_REQUIRED:' + stage)
        people, paths, stamps, evidence_paths, source_set = {}, {}, {}, set(), None
        for phase in ('author', 'main', 'buddy'):
            review_path = contract.valid_ref(reviews.get(phase), adoption_path.parent)
            review = read(review_path)
            if (review.get('project_id') != project_id or review.get('stage') != stage
                or review.get('phase') != phase or review.get('scope') != stage_scope
                or review.get('intake_sha256') != history_sha or review.get('paywall_sensitive') != sensitive
                or review.get('subject_sha256') != row['source_map']['sha256']
                or str(review.get('status', '')).upper() != 'PASS'
                or not isinstance(review.get('reviewer'), str) or not review['reviewer'].strip()
                or not isinstance(review.get('observation'), str) or not review['observation'].strip()
                or not isinstance(review.get('source_positions'), list) or not review['source_positions']
                or any(not isinstance(x, str) or not x.strip() for x in review['source_positions'])
                or review.get('open_issues') != []):
                raise ValueError('PROFESSIONAL_REVIEW_REQUIRED:' + stage + ':' + phase)
            source_refs = review.get('sources')
            if not isinstance(source_refs, list) or not source_refs: raise ValueError('REMAKE_REVIEW_SOURCES_REQUIRED')
            current = {str(contract.valid_ref(item, review_path.parent)).casefold(): item['sha256'].lower() for item in source_refs}
            if len(current) != len(source_refs) or (source_set is not None and current != source_set) or current != history_sources:
                raise ValueError('REMAKE_REVIEW_SOURCE_VERSION_MISMATCH')
            source_set = current
            evidence = contract.valid_ref(review.get('evidence'), review_path.parent)
            if evidence.stat().st_size == 0 or evidence in evidence_paths: raise ValueError('REMAKE_INDEPENDENT_EVIDENCE_REQUIRED')
            evidence_paths.add(evidence); people[phase] = review['reviewer']; paths[phase] = review_path
            stamps[phase] = review_time(review.get('created_at'))
        if len(set(people.values())) != 3 or len(set(paths.values())) != 3:
            raise ValueError('REMAKE_INDEPENDENT_REVIEWERS_REQUIRED')
        discussion_path = contract.valid_ref(reviews.get('discussion'), adoption_path.parent)
        discussion = read(discussion_path)
        if (discussion.get('project_id') != project_id or discussion.get('stage') != stage
            or discussion.get('phase') != 'discussion' or discussion.get('scope') != stage_scope
            or discussion.get('intake_sha256') != history_sha or discussion.get('paywall_sensitive') != sensitive
            or discussion.get('subject_sha256') != row['source_map']['sha256']
            or discussion.get('status') != 'PASS' or discussion.get('open_issues') != []
            or discussion.get('agreement') is not True or not isinstance(discussion.get('observation'), str)
            or not discussion['observation'].strip() or any(discussion.get(k) != people[k] for k in people)):
            raise ValueError('REMAKE_REVIEW_DISCUSSION_REQUIRED')
        if any(review_time(discussion.get('created_at')) <= stamp for stamp in stamps.values()):
            raise ValueError('REMAKE_REVIEW_ORDER_INVALID')
        for phase in people:
            if contract.valid_ref(discussion.get(phase + '_initial'), discussion_path.parent) != paths[phase]:
                raise ValueError('REMAKE_REVIEW_INITIAL_MISMATCH')
        evidence = contract.valid_ref(discussion.get('evidence'), discussion_path.parent)
        if evidence.stat().st_size == 0 or evidence in evidence_paths or discussion_path in paths.values():
            raise ValueError('REMAKE_INDEPENDENT_EVIDENCE_REQUIRED')
        refs[stage] = [{'path': str(source), 'sha256': row['source_map']['sha256']}]
    return record, refs


def validate_parents(project_id, prompt_map_path, adoption_path):
    pipe = module('remake_pipeline', Path(__file__).with_name('pipeline.py'))
    _, refs = adoption_refs(project_id, adoption_path)
    map_path = Path(prompt_map_path).resolve()
    mapping = read(map_path)
    if mapping.get('protocol') != 'remake-source-map/1' or mapping.get('project_id') != project_id:
        raise ValueError('PROMPT_SOURCE_MAP_PROJECT_OR_PROTOCOL')
    pipe.validate_current_parent_maps(project_id, mapping, map_path, refs)
    return {'status': 'PASS', 'scope': 'parent_and_evidence_integrity',
            'content_review_performed': False, 'project_id': project_id}


def validate_analysis_sources(received, intake, contract, analysis_path, analysis, intake_base):
    declared = {str(intake.file_ref(row, intake_base)).casefold(): row['sha256'].lower() for row in received['sources']}
    videos = {str(intake.file_ref(row, intake_base)).casefold() for row in received['sources']
              if row.get('role') == 'primary' and Path(row['path']).suffix.lower() in
              {'.mp4', '.mov', '.mkv', '.webm', '.m4v', '.avi'}}
    seen, origins = set(), {}
    for event in analysis.get('entries', []):
        if not isinstance(event, dict) or not event.get('id') or event['id'] in origins:
            raise ValueError('REMAKE_ANALYSIS_EVENT_INVALID')
        if event.get('execution_mode') not in ('source_transfer','redesign'):
            raise ValueError('REMAKE_ANALYSIS_MODE_INVALID')
        shots = []
        for shot in event.get('source_shots', []):
            video_ref = shot.get('video'); actual = contract.valid_ref(video_ref, analysis_path.parent)
            key = str(actual).casefold()
            if declared.get(key) != video_ref['sha256'].lower():
                raise ValueError('REMAKE_SOURCE_VIDEO_NOT_IN_CURRENT_INTAKE')
            if not shot.get('id') or not contract.finite(shot.get('start')) or not contract.finite(shot.get('end')) or shot['start'] < 0 or shot['end'] <= shot['start']:
                raise ValueError('REMAKE_ANALYSIS_SHOT_INVALID')
            seen.add(key); shots.append((shot['id'], key, video_ref['sha256'].lower(), shot['start'], shot['end']))
        origins[event['id']] = (event.get('execution_mode'), shots)
    if not origins or received.get('source_kind') != 'video' or not videos or not videos <= seen:
        raise ValueError('REMAKE_PRIMARY_VIDEO_COVERAGE_REQUIRED')
    return origins


def source_evidence_check(pipe, received, intake, path, mapping, intake_base, project_id, required):
    videos = [dict(row, path=str(intake.file_ref(row, intake_base)))
              for row in received['sources'] if row.get('role') == 'primary'
              and Path(row['path']).suffix.lower() in pipe.VIDEO_SUFFIXES]
    return pipe.validate_stage_source_map(path, project_id, 'analysis',
        evidence_required=required, expected_videos=videos)


def validate_analysis_preflight(project_path, adoption_path, action='script', require_source_evidence=False):
    if action not in ('analyze','localize','script'):
        raise ValueError('REMAKE_ANALYSIS_ACTION_INVALID')
    project_path, adoption_path = Path(project_path).resolve(), Path(adoption_path).resolve()
    project = read(project_path)
    intake = module('workflow_intake_analysis_preflight', skills_root() / 'novel-video-workflow-setup/scripts/workflow_intake.py')
    received = intake.require_action(project, project_path.parent, action)
    contract = module('remake_contract_analysis_preflight', skills_root() / 'drama-prompt-generator/scripts/remake_contract.py')
    pipe = module('remake_pipeline_analysis_preflight', Path(__file__).with_name('pipeline.py'))
    intake_base = getattr(received,'base',project_path.parent)
    declared = {str(intake.file_ref(row,intake_base)).casefold():row['sha256'].lower() for row in received['sources']}
    record,refs=adoption_refs(project.get('project_id'),adoption_path,declared,received.get('scope'),received,intake,('analysis',))
    path=Path(refs['analysis'][0]['path'])
    validate_analysis_sources(received,intake,contract,path,read(path),intake_base)
    evidence = source_evidence_check(pipe, received, intake, path, read(path), intake_base,
                                    project['project_id'], require_source_evidence)
    return {'status':'PASS','scope':'analysis_only_preflight','project_id':project['project_id'],'action':action,
            'source_evidence': evidence,
            'script_parent_required':False,'full_sentence_coverage_verified':False,'content_review_performed':False}


def manuscript_unit_ids(manuscript, language, scope):
    """Reuse prompt source normalization; source labels here do not approve voices."""
    path=Path(manuscript)
    if path.suffix.lower() != '.json': raise ValueError('REMAKE_SCRIPT_JSON_REQUIRED')
    with path.open(encoding='utf-8-sig') as stream: raw=json.load(stream)
    episodes=raw if isinstance(raw,list) else raw.get('episodes') if isinstance(raw,dict) else None
    if not isinstance(episodes,list) or not episodes: raise ValueError('REMAKE_SCRIPT_MANUSCRIPT_EMPTY')
    names={}
    for episode in episodes:
        for scene in episode.get('scenes',[]):
            for beat in scene.get('beats',[]):
                for name in [beat.get('speaker'),*(beat.get('speakers') or [])]:
                    if isinstance(name,str) and name: names[name]={}
    scripts=skills_root()/'drama-prompt-generator/scripts'
    sys.path.insert(0,str(scripts))
    try:
        normalizer=module('remake_prompt_source_normalizer',scripts/'prompt_workflow.py')
        units=normalizer.normalize_script(raw,names,language=language)
    finally:
        sys.path.pop(0)
    if isinstance(scope,dict) and 'production_episodes' in scope:
        requested=scope['production_episodes']
        if not isinstance(requested,list) or not requested or any(not isinstance(x,str) for x in requested):
            raise ValueError('REMAKE_SCRIPT_SCOPE_EPISODES_INVALID')
        try:
            canonical=[normalizer.ep(x) for x in requested]
        except ValueError as exc:
            raise ValueError('REMAKE_SCRIPT_SCOPE_EPISODES_INVALID') from exc
        if len(canonical)!=len(set(canonical)):
            raise ValueError('REMAKE_SCRIPT_SCOPE_EPISODES_DUPLICATE')
        selected=set(canonical);units=[u for u in units if u['episode'] in selected]
        if {u['episode'] for u in units} != selected: raise ValueError('REMAKE_SCRIPT_SCOPE_EPISODES_MISSING')
    if not units: raise ValueError('REMAKE_SCRIPT_MANUSCRIPT_EMPTY')
    return {u['id'] for u in units}


def validate_preflight(project_path, adoption_path, action='prompt', require_source_evidence=False):
    if action not in ('analyze', 'localize', 'script', 'asset_plan', 'prompt', 'voice'):
        raise ValueError('REMAKE_PREFLIGHT_ACTION_INVALID')
    project_path, adoption_path = Path(project_path).resolve(), Path(adoption_path).resolve()
    project = read(project_path)
    intake = module('workflow_intake_remake_preflight', skills_root() / 'novel-video-workflow-setup/scripts/workflow_intake.py')
    received = intake.require_action(project, project_path.parent, action)
    contract = module('remake_contract_preflight', skills_root() / 'drama-prompt-generator/scripts/remake_contract.py')
    pipe = module('remake_pipeline_preflight', Path(__file__).with_name('pipeline.py'))
    declared = {str(intake.file_ref(row, getattr(received, 'base', project_path.parent))).casefold(): row['sha256'].lower() for row in received['sources']}
    record, refs = adoption_refs(project.get('project_id'), adoption_path, declared, received.get('scope'), received, intake)
    intake_base = getattr(received, 'base', project_path.parent)
    maps = {}
    for stage in ('analysis', 'script'):
        path = Path(refs[stage][0]['path'])
        if stage != 'analysis':
            pipe.validate_stage_source_map(path, project['project_id'], stage)
        maps[stage] = (path, read(path))
    analysis_path, analysis = maps['analysis']; script_path, script = maps['script']
    parents = script.get('parent_maps')
    if not isinstance(parents, list) or not any(isinstance(r, dict) and r.get('role') == 'source_map'
            and contract.valid_ref(r, script_path.parent) == analysis_path for r in parents):
        raise ValueError('REMAKE_SCRIPT_CURRENT_ANALYSIS_PARENT_REQUIRED')
    origins = validate_analysis_sources(received, intake, contract, analysis_path, analysis, intake_base)
    evidence = source_evidence_check(pipe, received, intake, analysis_path, analysis, intake_base,
                                    project['project_id'], require_source_evidence)
    targets, used, all_units = {}, set(), set()
    for event in script.get('entries', []):
        if not isinstance(event, dict) or not event.get('id') or event['id'] in targets:
            raise ValueError('REMAKE_SCRIPT_EVENT_INVALID')
        source_ids, units = event.get('source_event_ids'), event.get('unit_ids')
        if not isinstance(source_ids, list) or len(source_ids) != len(set(source_ids)) or any(x not in origins for x in source_ids):
            raise ValueError('REMAKE_SCRIPT_LINEAGE_INVALID')
        if not isinstance(units, list) or not units or any(not isinstance(x, str) or not x for x in units) or len(units) != len(set(units)):
            raise ValueError('REMAKE_SCRIPT_UNIT_INVALID')
        mode = event.get('execution_mode')
        if mode not in ('source_transfer', 'redesign') or any(origins[x][0] != mode for x in source_ids):
            raise ValueError('REMAKE_SCRIPT_MODE_INVALID')
        if mode == 'redesign' and not source_ids:
            contract.valid_ref(event.get('decision'), script_path.parent)
        if mode == 'source_transfer':
            if not source_ids: raise ValueError('REMAKE_SCRIPT_LINEAGE_INVALID')
            expected = [shot for origin in source_ids for shot in origins[origin][1]]
            actual = []
            for shot in event.get('source_shots', []):
                video = contract.valid_ref(shot.get('video'), script_path.parent)
                actual.append((shot.get('id'), str(video).casefold(), shot['video']['sha256'].lower(), shot.get('start'), shot.get('end')))
            if not expected or actual != expected: raise ValueError('REMAKE_SCRIPT_SOURCE_SHOT_MISMATCH')
        targets[event['id']] = set(units); used.update(source_ids); all_units.update(units)
    if not targets: raise ValueError('REMAKE_SCRIPT_EVENTS_REQUIRED')
    manuscript = contract.valid_ref(record['stages']['script']['manuscript'], adoption_path.parent)
    expected_units = manuscript_unit_ids(manuscript, received.get('localization',{}).get('production_language'), received.get('scope'))
    if all_units != expected_units: raise ValueError('REMAKE_SCRIPT_MANUSCRIPT_UNIT_COVERAGE_MISMATCH')
    disposed = set()
    for row in script.get('dispositions', []):
        if not isinstance(row, dict) or row.get('source_event_id') not in origins or row['source_event_id'] in used | disposed or row.get('kind') not in ('deleted','merged','replaced') or not isinstance(row.get('reason'), str) or not row['reason'].strip():
            raise ValueError('REMAKE_SCRIPT_DISPOSITION_INVALID')
        dest = row.get('target_event_ids')
        if not isinstance(dest, list) or any(x not in targets for x in dest) or (row['kind'] == 'deleted' and dest) or (row['kind'] != 'deleted' and not dest):
            raise ValueError('REMAKE_SCRIPT_DISPOSITION_INVALID')
        contract.valid_ref(row.get('decision'), script_path.parent); disposed.add(row['source_event_id'])
    if used | disposed != set(origins): raise ValueError('REMAKE_SCRIPT_ANALYSIS_COVERAGE_MISSING')
    route = project.get('remake')
    if route:
        if route.get('protocol') != 'remake-routing/1': raise ValueError('REMAKE_ROUTING_PROTOCOL_REQUIRED')
        map_path = contract.valid_ref(route.get('source_map'),project_path.parent)
        mapping = read(map_path)
        if mapping.get('protocol') != 'remake-source-map/1' or mapping.get('project_id') != project['project_id'] or not isinstance(mapping.get('entries'),list):
            raise ValueError('REMAKE_PARTIAL_PROMPT_MAP_INVALID')
        pipe.validate_current_parent_maps(project['project_id'], mapping, map_path, refs)
        ids = set()
        for event in mapping.get('entries', []):
            if not isinstance(event, dict) or not event.get('id') or event['id'] in ids:
                raise ValueError('REMAKE_PARTIAL_PROMPT_EVENT_INVALID')
            ids.add(event['id']); parents = event.get('source_event_ids'); units = event.get('unit_ids')
            if not isinstance(parents, list) or any(x not in targets for x in parents) or not isinstance(units, list):
                raise ValueError('REMAKE_PARTIAL_PROMPT_LINEAGE_INVALID')
            inherited = set().union(*(targets[x] for x in parents)) if parents else set()
            if not units or len(units) != len(set(units)) or not set(units) <= inherited:
                raise ValueError('REMAKE_PARTIAL_PROMPT_UNIT_INVALID')
    return {'status':'PASS','scope':'read_only_preflight','project_id':project['project_id'],
            'source_evidence': evidence,
            'action':action,'full_sentence_coverage_verified':False,'content_review_performed':False,
            'prompt_map_checked':bool(route),
            'script_path':str(contract.valid_ref(record['stages']['script']['manuscript'], adoption_path.parent)),
            'script_sha256':record['stages']['script']['manuscript']['sha256']}


def validate_handoff(project_path, batch_path, adoption_path, action='analyze', require_source_evidence=False):
    project_path, batch_path = Path(project_path).resolve(), Path(batch_path).resolve()
    project, batch = read(project_path), read(batch_path)
    intake = module('workflow_intake_remake', skills_root() / 'novel-video-workflow-setup/scripts/workflow_intake.py')
    received = intake.require_action(project, project_path.parent, action)
    contract = module('remake_contract_check', skills_root() / 'drama-prompt-generator/scripts/remake_contract.py')
    map_path, _ = contract.load_map(project, project_path.parent)
    result = validate_parents(project.get('project_id'), map_path, adoption_path)
    current_sources = {str(intake.file_ref(row, getattr(received, 'base', project_path.parent))).casefold(): row['sha256'].lower() for row in received['sources']}
    adoption_refs(project.get('project_id'), adoption_path, current_sources, received.get('scope'), received, intake)
    adoption_path = Path(adoption_path).resolve()
    adoption = read(adoption_path)
    analysis_path = contract.valid_ref(adoption['stages']['analysis']['source_map'], adoption_path.parent)
    analysis = read(analysis_path)
    intake_base = getattr(received, 'base', project_path.parent)
    declared = {str(intake.file_ref(row, intake_base)).casefold(): row['sha256'].lower()
                for row in received['sources']}
    videos = {str(intake.file_ref(row, intake_base)).casefold() for row in received['sources']
              if row.get('role') == 'primary' and Path(row['path']).suffix.lower() in
              {'.mp4', '.mov', '.mkv', '.webm', '.m4v', '.avi'}}
    seen = set()
    for event in analysis.get('entries', []):
        for shot in event.get('source_shots', []):
            video_ref = shot.get('video')
            actual = contract.valid_ref(video_ref, analysis_path.parent)
            key = str(actual).casefold()
            if declared.get(key) != video_ref['sha256'].lower():
                raise ValueError('REMAKE_SOURCE_VIDEO_NOT_IN_CURRENT_INTAKE')
            seen.add(key)
    if received.get('source_kind') == 'video' and (not videos or not videos <= seen):
        raise ValueError('REMAKE_PRIMARY_VIDEO_COVERAGE_REQUIRED')
    pipe = module('remake_pipeline_handoff_evidence', Path(__file__).with_name('pipeline.py'))
    result['source_evidence'] = source_evidence_check(pipe, received, intake, analysis_path, analysis,
        intake_base, project['project_id'], require_source_evidence)
    errors = []
    def check_file(ref, base, label):
        try:
            contract.valid_ref(ref, base)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            errors.append([label, str(exc)])
    contract.validate(project, batch, project_path.parent, check_file, lambda *args: errors.append(list(args)))
    if errors:
        raise ValueError('REMAKE_NATIVE_VALIDATION_FAILED:' + json.dumps(errors, ensure_ascii=False))
    result['scope'] = 'parent_evidence_and_native_remake_contract'
    result['full_sentence_coverage_verified'] = False
    result['native_semantic_review_performed'] = False
    return result


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command', required=True)
    parents = sub.add_parser('parents')
    parents.add_argument('--project-id', required=True)
    parents.add_argument('--prompt-map', required=True)
    parents.add_argument('--adoption', required=True)
    analysis_preflight = sub.add_parser('analysis-preflight')
    analysis_preflight.add_argument('--project', required=True)
    analysis_preflight.add_argument('--adoption', required=True)
    analysis_preflight.add_argument('--action', required=True, choices=['analyze','localize','script'])
    preflight = sub.add_parser('preflight')
    preflight.add_argument('--project', required=True)
    preflight.add_argument('--adoption', required=True)
    preflight.add_argument('--action', required=True, choices=['analyze','localize','script','asset_plan','prompt','voice'])
    check = sub.add_parser('check')
    check.add_argument('--project', required=True)
    check.add_argument('--batch', required=True)
    check.add_argument('--adoption', required=True)
    check.add_argument('--action', choices=['analyze','localize','script','asset_plan','prompt','voice'], default='analyze')
    for command in (analysis_preflight, preflight, check):
        command.add_argument('--require-source-evidence', action='store_true',
            help='Require current actual-video coverage evidence for new production; legacy reads remain explicit.')
    args = parser.parse_args()
    try:
        result = (validate_parents(args.project_id, args.prompt_map, args.adoption) if args.command == 'parents'
                  else validate_analysis_preflight(args.project, args.adoption, args.action, args.require_source_evidence) if args.command == 'analysis-preflight'
                  else validate_preflight(args.project, args.adoption, args.action, args.require_source_evidence) if args.command == 'preflight'
                  else validate_handoff(args.project, args.batch, args.adoption, args.action, args.require_source_evidence))
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (ValueError, KeyError, TypeError, OSError, ImportError) as exc:
        print(json.dumps({'status': 'BLOCKED', 'error': str(exc), 'content_review_performed': False}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    sys.exit(main())






