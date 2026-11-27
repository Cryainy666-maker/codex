"""Read-only unified text handoff integrity; not semantic review or user acceptance."""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

sys.dont_write_bytecode = True


def skills_root():
    config = os.environ.get('NOVEL_VIDEO_CONFIG')
    logical = Path(__file__).absolute().parents[2]
    root = (Path(config).expanduser().absolute().parent / '.agents/skills' if config else
            Path(os.environ['NOVEL_VIDEO_SKILLS_ROOT']).expanduser().absolute() if os.environ.get('NOVEL_VIDEO_SKILLS_ROOT') else
            logical if logical.name.lower() == 'skills' else
            Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex').expanduser().absolute() / 'skills')
    path = root / 'novel-video-workflow-setup/scripts/skills_root.py'
    if not path.is_file():
        raise ValueError('SKILLS_ROOT_DEPENDENCY_UNAVAILABLE:' + str(path))
    spec = importlib.util.spec_from_file_location('novel_video_skills_root', path)
    resolver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(resolver)
    return resolver.skills_root(__file__)
SUPPORTED = {'.txt', '.md', '.json', '.docx'}
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'


def need(condition, code):
    if not condition:
        raise ValueError(code)


def load(path):
    with Path(path).open(encoding='utf-8-sig') as stream:
        value = json.load(stream)
    need(isinstance(value, dict), 'TEXT_OBJECT_REQUIRED')
    return value


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def helper():
    path = skills_root() / 'novel-video-workflow-setup/scripts/workflow_intake.py'
    spec = importlib.util.spec_from_file_location('text_workflow_intake', path)
    if not spec or not spec.loader:
        raise ValueError('TEXT_INTAKE_DEPENDENCY_UNAVAILABLE')
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj


def text_content(path):
    """Deterministic text: UTF-8, canonical JSON, or Word main/headers/footnotes."""
    path = Path(path)
    ext = path.suffix.lower()
    need(ext in SUPPORTED, 'TEXT_FORMAT_UNSUPPORTED:' + ext)
    if ext in {'.txt', '.md'}:
        value = path.read_text(encoding='utf-8-sig')
    elif ext == '.json':
        with path.open(encoding='utf-8-sig') as stream:
            value = json.dumps(json.load(stream), ensure_ascii=False, sort_keys=True, indent=2)
    else:
        try:
            with zipfile.ZipFile(path) as archive:
                names = set(archive.namelist())
                need('word/document.xml' in names, 'TEXT_DOCX_DOCUMENT_REQUIRED')
                parts = ['word/document.xml'] + sorted(n for n in names if n.startswith('word/') and
                    (n.startswith('word/header') or n.startswith('word/footer') or
                     n in {'word/footnotes.xml', 'word/endnotes.xml'}) and n.endswith('.xml'))
                rows = []
                for name in parts:
                    root = ET.fromstring(archive.read(name))
                    for para in root.iter(W + 'p'):
                        def own_text(node):
                            result = []
                            for child in node:
                                if child.tag == W + 'p':
                                    continue
                                if child.tag == W + 't':
                                    result.append(child.text or '')
                                elif child.tag == W + 'tab':
                                    result.append('\t')
                                elif child.tag in (W + 'br', W + 'cr'):
                                    result.append('\n')
                                else:
                                    result.extend(own_text(child))
                            return result
                        rows.append(''.join(own_text(para)))
                value = '\n'.join(rows)
        except (zipfile.BadZipFile, KeyError, ET.ParseError) as exc:
            raise ValueError('TEXT_DOCX_INVALID') from exc
    need(isinstance(value, str) and any(c.isalnum() for c in value), 'TEXT_CONTENT_EMPTY')
    return value


def spans(rows, text, label):
    need(isinstance(rows, list) and rows, 'TEXT_UNITS_REQUIRED:' + label)
    cursor = 0
    ids = []
    for row in rows:
        need(isinstance(row, dict) and isinstance(row.get('id'), str) and row['id'].strip()
             and isinstance(row.get('start'), int) and not isinstance(row['start'], bool)
             and isinstance(row.get('end'), int) and not isinstance(row['end'], bool)
             and row['start'] == cursor and row['end'] > cursor and row['end'] <= len(text),
             'TEXT_UNIT_COVERAGE_INVALID:' + label)
        ids.append(row['id']); cursor = row['end']
    need(cursor == len(text) and len(ids) == len(set(ids)), 'TEXT_UNIT_COVERAGE_INVALID:' + label)
    return ids


def timestamp(value):
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError('TEXT_REVIEW_TIMESTAMP_REQUIRED') from exc
    need(parsed.utcoffset() is not None, 'TEXT_REVIEW_TIMESTAMP_TIMEZONE_REQUIRED')
    return parsed


def compatible_intake(api, current, snapshot_ref, base, *, paywall_sensitive=False, voice_sensitive=False):
    """Bind actual historical intake; allow changed permissions and unrelated derived results."""
    historic=api.load_intake({'workflow_intake':snapshot_ref},base)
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
        payload={k:v for k,v in record.items() if k not in ('goals','authorization','sources') and (paywall_sensitive or k != 'paywall')}
        if not voice_sensitive and isinstance(payload.get('localization'),dict):
            payload['localization']={k:v for k,v in payload['localization'].items() if k!='accent'}
        payload['sources']=selected
        return norm(payload)
    need(projection(current)==projection(historic),'TEXT_HISTORICAL_INTAKE_CONTENT_CHANGED')
    return historic


def validate_review_bundle(api, handoff, historic, base, intake_base, common, version, entry_by_id):
    ref = lambda value: api.file_ref(value, base)
    pid, goal = common['project_id'], common['goal']
    adoption_path = ref(handoff.get('adoption_evidence')); adoption = load(adoption_path)
    need(all(adoption.get(k) == v for k, v in common.items()) and adoption.get('kind') == 'internal_adoption'
         and adoption.get('version') == version and isinstance(adoption.get('decision'), str)
         and adoption['decision'].strip() and isinstance(adoption.get('actor'), str) and adoption['actor'].strip(),
         'TEXT_INTERNAL_ADOPTION_REQUIRED')
    auth = api.file_ref(adoption.get('authorization'), adoption_path.parent)
    need(auth == api.file_ref(historic['authorization']['evidence'], intake_base), 'TEXT_AUTHORIZATION_MISMATCH')
    reviews = handoff.get('reviews', {})
    need(isinstance(reviews, dict), 'TEXT_REVIEWS_REQUIRED')
    reviewers, review_paths, review_times, evidence_paths = {}, {}, {}, set()
    for phase in ('author', 'main', 'buddy'):
        review_path = ref(reviews.get(phase)); review = load(review_path)
        need(all(review.get(k) == v for k, v in common.items()) and review.get('phase') == phase
             and review.get('status') == 'PASS' and review.get('open_issues') == []
             and isinstance(review.get('reviewer'), str) and review['reviewer'].strip(),
             'TEXT_PROFESSIONAL_REVIEW_REQUIRED:' + phase)
        evidence = api.file_ref(review.get('evidence'), review_path.parent)
        need(evidence.stat().st_size > 0 and evidence not in evidence_paths, 'TEXT_REVIEW_EVIDENCE_EMPTY_OR_SHARED:' + phase)
        evidence_paths.add(evidence)
        review_times[phase] = timestamp(review.get('created_at'))
        findings = review.get('findings')
        need(isinstance(findings, list) and len(findings) == len(entry_by_id), 'TEXT_REVIEW_COVERAGE_REQUIRED:' + phase)
        checked = set()
        for finding in findings:
            need(isinstance(finding, dict), 'TEXT_REVIEW_FINDING_INVALID:' + phase)
            eid = finding.get('mapping_id'); entry = entry_by_id.get(eid)
            need(entry is not None and eid not in checked and finding.get('source_units') == entry['source_units']
                 and finding.get('target_units') == entry['target_units'] and isinstance(finding.get('observation'), str)
                 and finding['observation'].strip(), 'TEXT_REVIEW_FINDING_INVALID:' + phase)
            checked.add(eid)
        reviewers[phase] = review['reviewer']; review_paths[phase] = review_path
    need(len(set(reviewers.values())) == 3 and len(set(review_paths.values())) == 3, 'TEXT_INDEPENDENT_REVIEWERS_REQUIRED')
    discussion_path = ref(reviews.get('discussion')); discussion = load(discussion_path)
    need(all(discussion.get(k) == v for k, v in common.items()) and discussion.get('phase') == 'discussion'
         and discussion.get('status') == 'PASS' and discussion.get('open_issues') == []
         and discussion.get('main') == reviewers['main'] and discussion.get('buddy') == reviewers['buddy']
         and discussion.get('agreement') is True and isinstance(discussion.get('observation'), str)
         and discussion['observation'].strip(), 'TEXT_DISCUSSION_REQUIRED')
    discussion_time = timestamp(discussion.get('created_at'))
    need(all(when < discussion_time for when in review_times.values()), 'TEXT_DISCUSSION_ORDER_INVALID')
    for phase in ('main', 'buddy'):
        need(api.file_ref(discussion.get(phase + '_initial'), discussion_path.parent) == review_paths[phase],
             'TEXT_DISCUSSION_INITIAL_MISMATCH')
    evidence = api.file_ref(discussion.get('evidence'), discussion_path.parent)
    need(evidence.stat().st_size > 0 and evidence not in evidence_paths and discussion_path not in review_paths.values(), 'TEXT_DISCUSSION_EVIDENCE_REQUIRED')

def validate_localization_config(api, received, base):
    loc=received.get('localization')
    need(isinstance(loc,dict) and loc.get('mode') in ('preserve','relocate','adapt','not_applicable'), 'TEXT_LOCALIZATION_REQUIRED')
    language=loc.get('production_language')
    need(isinstance(language,str) and re.fullmatch(r'[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*',language), 'TEXT_LANGUAGE_REQUIRED')
    api.file_ref(loc.get('decision'),base)
    if loc['mode'] != 'not_applicable':
        need(isinstance(loc.get('target_readers'),list) and loc['target_readers'] and
             all(isinstance(x,str) and x.strip() for x in loc['target_readers']) and
             isinstance(loc.get('setting'),dict) and loc['setting'].get('country') and loc['setting'].get('period'),
             'TEXT_LOCALIZATION_DECISION_INCOMPLETE')
    return loc


def validate_text(project_path, handoff_path, goal, purpose='delivery', action='execute'):
    need(goal in ('localization', 'script') and purpose in ('delivery','prerequisite') and action in ('execute','analyze'), 'TEXT_GOAL_INVALID')
    project_path, handoff_path = Path(project_path).resolve(), Path(handoff_path).resolve()
    project, handoff = load(project_path), load(handoff_path)
    api = helper()
    received = api.require_action(project, project_path.parent, 'analyze' if action == 'analyze' else ('localize' if goal == 'localization' else 'script'))
    if purpose == 'delivery' and action != 'analyze':
        need(goal in received.get('goals', []), 'TEXT_GOAL_NOT_REQUESTED')
    elif purpose == 'prerequisite':
        need((goal == 'script' and (received.get('localization', {}).get('mode') == 'adapt' or received.get('source_kind') == 'video')) or
             (goal == 'localization' and received.get('localization', {}).get('mode') in ('preserve','relocate')),
             'TEXT_PREREQUISITE_SCOPE_INVALID')
    intake_path = getattr(received, 'path', None)
    need(intake_path is not None, 'TEXT_INTAKE_FILE_REQUIRED')
    base, current_base = handoff_path.parent, getattr(received, 'base', project_path.parent)
    early_modes={'preserve':'faithful_translation','not_applicable':'faithful_translation','relocate':'cultural_adaptation','adapt':'adaptation'}
    need(handoff.get('mode') == early_modes.get(received.get('localization',{}).get('mode')), 'TEXT_MODE_LOCALIZATION_CONFLICT')
    paywall_sensitive=handoff.get('paywall_sensitive')
    need(isinstance(paywall_sensitive,bool), 'TEXT_PAYWALL_DEPENDENCY_REQUIRED')
    historic=compatible_intake(api,received,handoff.get('intake_snapshot'),base,paywall_sensitive=paywall_sensitive)
    intake_base=getattr(historic,'base',base);intake_sha=sha(historic.path)
    if purpose == 'delivery' and action == 'analyze':
        need(goal in historic.get('goals', []), 'TEXT_HISTORICAL_GOAL_NOT_REQUESTED')
    pid = project.get('project_id')
    need(handoff.get('protocol') == 'unified-text-handoff/1' and handoff.get('project_id') == pid
         and handoff.get('goal') == goal and handoff.get('purpose') == purpose and handoff.get('scope') == received.get('scope'),
         'TEXT_HANDOFF_PROJECT_GOAL_OR_SCOPE_MISMATCH')
    loc=validate_localization_config(api,received,current_base)
    language = loc['production_language']
    need(handoff.get('production_language') == language, 'TEXT_LANGUAGE_MISMATCH')
    mode = handoff.get('mode')
    need(mode in ('faithful_translation', 'cultural_adaptation', 'adaptation'), 'TEXT_MODE_REQUIRED')
    intake_mode = received['localization']['mode']
    allowed_mode = {'preserve': 'faithful_translation', 'not_applicable': 'faithful_translation',
                    'relocate': 'cultural_adaptation', 'adapt': 'adaptation'}
    need(mode == allowed_mode.get(intake_mode), 'TEXT_MODE_LOCALIZATION_CONFLICT')
    if mode == 'adaptation' and action != 'analyze':
        api.require_action(project, project_path.parent, 'script')
    version = handoff.get('adopted_version')
    need(isinstance(version, str) and version.strip(), 'TEXT_ADOPTED_VERSION_REQUIRED')
    ref = lambda value: api.file_ref(value, base)
    output = ref(handoff.get('output')); output_text = text_content(output)
    map_path = ref(handoff.get('mapping')); mapping = load(map_path)
    need(mapping.get('protocol') == 'unified-text-map/1' and mapping.get('project_id') == pid
         and mapping.get('goal') == goal and mapping.get('scope') == received['scope'], 'TEXT_MAP_SCOPE_MISMATCH')
    sources = mapping.get('sources')
    need(isinstance(sources, list) and sources, 'TEXT_SOURCE_MAP_REQUIRED')
    expected = {str(api.file_ref(row, current_base)).casefold(): row['sha256'].lower() for row in received['sources']}
    required = {str(api.file_ref(row, current_base)).casefold() for row in received['sources']
                if row.get('role') == 'primary' or row.get('text_source') is True}
    found, source_ids = {}, []
    for item in sources:
        need(isinstance(item, dict), 'TEXT_SOURCE_MAP_REQUIRED')
        source = api.file_ref(item.get('source'), map_path.parent)
        key = str(source).casefold()
        need(key in expected and expected[key] == item['source']['sha256'].lower() and key not in found,
             'TEXT_SOURCE_NOT_CURRENT_OR_DUPLICATE')
        projection = api.file_ref(item.get('projection'), map_path.parent)
        if projection != source:
            evidence = api.file_ref(item.get('extraction_evidence'), map_path.parent)
            need(evidence.stat().st_size > 0, 'TEXT_EXTRACTION_EVIDENCE_REQUIRED')
        source_ids.extend(spans(item.get('units'), text_content(projection), 'source'))
        found[key] = expected[key]
    need(required <= set(found), 'TEXT_SOURCE_COVERAGE_MISSING')
    need(len(source_ids) == len(set(source_ids)), 'TEXT_SOURCE_UNIT_DUPLICATE')
    target_ids = spans(mapping.get('target_units'), output_text, 'target')
    entries = mapping.get('entries')
    need(isinstance(entries, list) and entries, 'TEXT_MAPPING_ENTRIES_REQUIRED')
    entry_by_id, used_source, used_target = {}, [], []
    for row in entries:
        need(isinstance(row, dict) and isinstance(row.get('id'), str) and row['id'].strip()
             and row['id'] not in entry_by_id, 'TEXT_MAPPING_ENTRY_ID_REQUIRED')
        src, dst = row.get('source_units'), row.get('target_units')
        need(isinstance(src, list) and isinstance(dst, list) and (src or dst)
             and len(src) == len(set(src)) and len(dst) == len(set(dst))
             and set(src) <= set(source_ids) and set(dst) <= set(target_ids)
             and isinstance(row.get('reason'), str) and row['reason'].strip(), 'TEXT_MAPPING_ENTRY_INVALID')
        if mode == 'faithful_translation':
            need(len(src) == len(dst) == 1 and isinstance(row.get('source_voice'), str)
                 and row['source_voice'].strip() and row.get('source_voice') == row.get('target_voice'),
                 'TEXT_FAITHFUL_STRUCTURE_OR_VOICE_CHANGED')
        entry_by_id[row['id']] = row; used_source.extend(src); used_target.extend(dst)
    need(set(used_source) == set(source_ids) and set(used_target) == set(target_ids), 'TEXT_MAP_UNIT_OMITTED')
    if mode == 'faithful_translation':
        need(used_source == source_ids and used_target == target_ids, 'TEXT_FAITHFUL_ORDER_OR_DUPLICATION')
    out_sha, map_sha = sha(output), sha(map_path)
    common = {'project_id': pid, 'goal': goal, 'purpose': purpose, 'mode': mode, 'paywall_sensitive':paywall_sensitive, 'scope': received['scope'], 'output_sha256': out_sha,
              'mapping_sha256': map_sha, 'intake_sha256': intake_sha}
    validate_review_bundle(api, handoff, historic, base, intake_base, common, version, entry_by_id)
    return {'status': 'PASS', 'goal': goal, 'purpose': purpose, 'project_id': pid, 'production_language': language,
            'action': action, 'adopted_version': version, 'output_path': str(output), 'output_sha256': out_sha, 'source_count': len(found), 'mapping_entries': len(entries),
            'content_review_performed_by_tool': False, 'user_accepted': False,
            'limits': 'Files, coverage and review-record bindings only; actual reading, semantics and user acceptance require real evidence.'}


def json_pointer(document, pointer):
    need(isinstance(pointer, str) and pointer.startswith('/'), 'EXTRACT_POINTER_REQUIRED')
    value = document
    for raw in pointer.split('/')[1:]:
        key = raw.replace('~1','/').replace('~0','~')
        if isinstance(value, list):
            need(key.isdigit() and int(key) < len(value), 'EXTRACT_POINTER_INVALID')
            value = value[int(key)]
        elif isinstance(value, dict) and key in value:
            value = value[key]
        else:
            raise ValueError('EXTRACT_POINTER_INVALID')
    return value


def extraction_fields(document, language):
    episodes = document if isinstance(document, list) else document.get('episodes') if isinstance(document, dict) else None
    need(isinstance(episodes, list) and episodes, 'EXTRACT_EPISODES_REQUIRED')
    prefix = '' if isinstance(document, list) else '/episodes'
    result = {}
    def collect(obj, path, prefixes, voice, speaker):
        for key, value in obj.items():
            if isinstance(value, str) and value.strip() and (key in prefixes or any(key.startswith(x + '_') for x in prefixes)):
                result[path+'/'+key.replace('~','~0').replace('/','~1')] = (value, voice, speaker)
    if isinstance(document, dict): collect(document, '', {'title'}, 'heading', '')
    for ei, ep in enumerate(episodes):
        need(isinstance(ep, dict) and ep.get('episode') is not None and isinstance(ep.get('scenes'), list) and ep['scenes'], 'EXTRACT_EPISODE_INVALID')
        if language != 'es': need(ep.get('production_language') == language, 'EXTRACT_EPISODE_LANGUAGE_MISMATCH')
        ep_path=prefix+'/'+str(ei);collect(ep,ep_path,{'title'},'heading','')
        for si, scene in enumerate(ep['scenes']):
            need(isinstance(scene, dict) and isinstance(scene.get('beats'), list) and scene['beats'], 'EXTRACT_SCENE_INVALID')
            scene_path=ep_path+'/scenes/'+str(si);collect(scene,scene_path,{'heading','title'},'heading','')
            for bi, beat in enumerate(scene['beats']):
                need(isinstance(beat, dict) and beat.get('type') in ('action','dialogue','offscreen','vo','os'), 'EXTRACT_BEAT_INVALID')
                voice=beat['type'];speaker=beat.get('speaker','')
                need(isinstance(speaker,str) and (voice=='action' or speaker.strip()), 'EXTRACT_SPEAKER_REQUIRED')
                value=beat.get(language,beat.get('text'))
                need(isinstance(value,str) and value.strip(), 'EXTRACT_BEAT_TEXT_REQUIRED')
                path=scene_path+'/beats/'+str(bi)
                collect(beat,path,{'text','es','en','fr','zh','tone','delivery',language},voice,speaker)
    need(result, 'EXTRACT_TARGET_CONTENT_REQUIRED')
    return result


def extraction_production_order(document, language):
    episodes=document if isinstance(document,list) else document['episodes']
    prefix='' if isinstance(document,list) else '/episodes'
    return [prefix+'/'+str(ei)+'/scenes/'+str(si)+'/beats/'+str(bi)+'/'+(language if language in beat else 'text')
            for ei,episode in enumerate(episodes) for si,scene in enumerate(episode['scenes'])
            for bi,beat in enumerate(scene['beats'])]


def validate_extraction(project_path, handoff_path, action):
    need(action in ('analyze','prompt','asset_plan'), 'EXTRACT_ACTION_INVALID')
    project_path, handoff_path = Path(project_path).resolve(), Path(handoff_path).resolve()
    project, handoff = load(project_path), load(handoff_path)
    api=helper(); received=api.require_action(project,project_path.parent,action)
    need(received.get('source_kind') == 'script', 'EXTRACT_SCRIPT_SOURCE_REQUIRED')
    loc=validate_localization_config(api,received,getattr(received,'base',project_path.parent))
    need(loc['mode'] in ('preserve','not_applicable'), 'EXTRACT_LOCALIZATION_MODE_CONFLICT')
    intake_path=getattr(received,'path',None);need(intake_path is not None,'TEXT_INTAKE_FILE_REQUIRED')
    base=handoff_path.parent; current_base=getattr(received,'base',project_path.parent)
    historic=compatible_intake(api,received,handoff.get('intake_snapshot'),base)
    intake_base=getattr(historic,'base',base)
    pid=project.get('project_id');language=received['localization']['production_language']
    bound_action=handoff.get('action')
    need(bound_action in ('prompt','asset_plan') and (action == 'analyze' or action == bound_action), 'EXTRACT_ACTION_MISMATCH')
    need(handoff.get('protocol')=='unified-extraction-handoff/1' and handoff.get('project_id')==pid
         and handoff.get('scope')==received['scope']
         and handoff.get('production_language')==language and handoff.get('source_language')==language,
         'EXTRACT_HANDOFF_PROJECT_SCOPE_LANGUAGE_MISMATCH')
    version=handoff.get('adopted_version');need(isinstance(version,str) and version.strip(),'TEXT_ADOPTED_VERSION_REQUIRED')
    output=api.file_ref(handoff.get('output'),base);need(output.suffix.lower()=='.json','EXTRACT_JSON_REQUIRED')
    need(any(row.get('role') == 'derived' and api.file_ref(row,current_base) == output for row in received['sources']),
         'EXTRACT_OUTPUT_NOT_CURRENT_DERIVED_SOURCE')
    with output.open(encoding='utf-8-sig') as stream: document=json.load(stream)
    fields=extraction_fields(document,language)
    map_path=api.file_ref(handoff.get('mapping'),base);mapping=load(map_path)
    need(mapping.get('protocol')=='unified-extraction-map/1' and mapping.get('project_id')==pid
         and mapping.get('scope')==received['scope'] and mapping.get('action')==bound_action, 'EXTRACT_MAP_MISMATCH')
    declared={str(api.file_ref(row,current_base)).casefold():row['sha256'].lower() for row in received['sources']}
    required={str(api.file_ref(row,current_base)).casefold() for row in received['sources'] if row.get('role')=='primary' or row.get('text_source') is True}
    source_data={};found=set();source_order=[]
    for item in mapping.get('sources',[]):
        source=api.file_ref(item.get('source'),map_path.parent);key=str(source).casefold()
        need(key in declared and declared[key]==item['source']['sha256'].lower() and key not in found,'EXTRACT_SOURCE_NOT_CURRENT')
        projection=api.file_ref(item.get('projection'),map_path.parent)
        if projection!=source:api.file_ref(item.get('extraction_evidence'),map_path.parent)
        source_text=text_content(projection);rows=item.get('units');ids=spans(rows,source_text,'extraction-source')
        for row in rows:
            need(row['id'] not in source_data and row.get('role') in ('content','marker','layout'), 'EXTRACT_SOURCE_UNIT_INVALID')
            value=source_text[row['start']:row['end']]
            if row['role']=='layout':need(value.isspace(),'EXTRACT_LAYOUT_MUST_BE_WHITESPACE')
            source_data[row['id']]={'value':value,'role':row['role']};source_order.append(row['id'])
        found.add(key)
    need(required <= found and source_data, 'EXTRACT_SOURCE_COVERAGE_MISSING')
    target_data={};target_pointers={};pointers=set()
    for row in mapping.get('target_units',[]):
        need(isinstance(row,dict) and isinstance(row.get('id'),str) and row['id'] and row['id'] not in target_data,'EXTRACT_TARGET_UNIT_INVALID')
        pointer=row.get('pointer');value=json_pointer(document,pointer)
        need(isinstance(value,str) and value and pointer not in pointers,'EXTRACT_TARGET_UNIT_INVALID')
        if pointer in fields:
            need((value,row.get('voice'),row.get('speaker','')) == fields[pointer],'EXTRACT_VOICE_OR_SPEAKER_CHANGED')
        else:
            need(pointer.startswith('/source_annotations/'),'EXTRACT_UNTRACKED_TARGET')
        target_data[row['id']]=value;target_pointers[row['id']]=pointer;pointers.add(pointer)
    need(set(fields) <= pointers and target_data,'EXTRACT_OUTPUT_CONTENT_OMITTED')
    entries=mapping.get('entries');need(isinstance(entries,list) and entries,'TEXT_MAPPING_ENTRIES_REQUIRED')
    seen_sources=[];seen_targets=[];entry_by_id={}
    for row in entries:
        need(isinstance(row,dict) and isinstance(row.get('id'),str) and row['id'] and row['id'] not in entry_by_id,'TEXT_MAPPING_ENTRY_ID_REQUIRED')
        src,dst=row.get('source_units'),row.get('target_units')
        need(isinstance(src,list) and len(src)==1 and src[0] in source_data and isinstance(dst,list)
             and isinstance(row.get('reason'),str) and row['reason'].strip(),'EXTRACT_MAPPING_ENTRY_INVALID')
        original=source_data[src[0]]
        if original['role']=='layout':need(not dst,'EXTRACT_LAYOUT_TARGET_INVALID')
        else:
            need(len(dst)==1 and dst[0] in target_data and original['value']==target_data[dst[0]], 'EXTRACT_TEXT_CHANGED_OR_TRANSLATED')
        seen_sources+=src;seen_targets+=dst;entry_by_id[row['id']]=row
    need(seen_sources==source_order and len(seen_targets)==len(set(seen_targets))
         and set(seen_targets)==set(target_data),'EXTRACT_MAPPING_COVERAGE_INVALID')
    production_order=extraction_production_order(document,language)
    production_pointers=set(production_order)
    need([target_pointers[target] for target in seen_targets if target_pointers[target] in production_pointers]
         == production_order, 'EXTRACT_TARGET_PRODUCTION_ORDER_CHANGED')
    common={'project_id':pid,'goal':'extraction','purpose':'prerequisite','mode':'extract','action':bound_action,
            'scope':received['scope'],'paywall_sensitive':False,'output_sha256':sha(output),'mapping_sha256':sha(map_path),'intake_sha256':sha(historic.path)}
    validate_review_bundle(api,handoff,historic,base,intake_base,common,version,entry_by_id)
    return {'status':'PASS','operation':'extract','project_id':pid,'action':action,'output_path':str(output),
            'output_sha256':sha(output),'extraction_action':bound_action,'content_review_performed_by_tool':False,'user_accepted':False}


def main():
    parser = argparse.ArgumentParser()
    sub=parser.add_subparsers(dest='command',required=True)
    check=sub.add_parser('check');check.add_argument('--project',required=True);check.add_argument('--handoff',required=True)
    check.add_argument('--goal',required=True,choices=['localization','script']);check.add_argument('--purpose',choices=['delivery','prerequisite'],default='delivery');check.add_argument('--action',choices=['execute','analyze'],default='execute')
    extract=sub.add_parser('extract');extract.add_argument('--project',required=True);extract.add_argument('--handoff',required=True)
    extract.add_argument('--action',required=True,choices=['analyze','prompt','asset_plan'])
    args=parser.parse_args()
    try:
        result=(validate_text(args.project,args.handoff,args.goal,args.purpose,args.action) if args.command=='check'
                else validate_extraction(args.project,args.handoff,args.action))
        print(json.dumps(result,ensure_ascii=False));return 0
    except (ValueError, KeyError, TypeError, OSError, ImportError) as exc:
        print(json.dumps({'status':'BLOCKED','error':str(exc),'content_review_performed_by_tool':False},ensure_ascii=False));return 1


if __name__ == '__main__': sys.exit(main())







