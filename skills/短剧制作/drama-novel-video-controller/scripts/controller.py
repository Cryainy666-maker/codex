"""Novel video controller: records evidence and gates; never invokes paid services."""
import argparse
import contextlib
import copy
import datetime as dt
from decimal import Decimal, InvalidOperation, ROUND_CEILING
import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
from pathlib import Path
import sys
import uuid
import tempfile

VERSION = '0.3.25'
PROMPT_REVIEW_PROTOCOL = 'prompt-segment-review/1'
PROMPT_FULL_RUN_TIMEOUT = 1800
PROMPT_REVIEW_COMMANDS = ('prompt-segment-submit', 'prompt-review-claim', 'prompt-review-submit', 'prompt-review-release')
ACTIVE_CONFIG = {}
EXISTING_PROMPT_MANIFEST = None
GENERATION_SPEECH_TYPES = frozenset(('dialogue', 'offscreen'))

def need(ok, msg):
    if not ok: raise ValueError(msg)

def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1048576), b''): h.update(chunk)
    return h.hexdigest()

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def ref(obj):
    need(isinstance(obj, dict) and set(obj) >= {'path', 'sha256'}, 'FILE_REFERENCE_REQUIRED')
    p = Path(obj['path']).resolve()
    need(p.is_file() and p.stat().st_size > 0 and digest(p) == obj['sha256'], 'FILE_MISSING_OR_CHANGED:' + str(p))
    return p

def money(x):
    try: n = Decimal(str(x))
    except (InvalidOperation, ValueError): raise ValueError('INVALID_AMOUNT')
    need(n.is_finite() and n >= 0, 'INVALID_AMOUNT')
    return n

def task_id_key(value):
    if type(value) not in (int, str) or not value:
        return None
    return str(value).strip() or None

def verify_no_hd_decision(s):
    decision=read(ref(s['settings'].get('require_hd_decision')))
    need(decision.get('project_id')==s['project_id'] and decision.get('source_sha256')==s['source']['sha256'] and decision.get('require_hd') is False and decision.get('authorized_by') and decision.get('user_decision'), 'FINAL_NO_HD_DECISION_REQUIRED')
    ref(decision.get('evidence'))

def timestamp(x):
    try:
        d = dt.datetime.fromisoformat(x.replace('Z', '+00:00'))
        need(d.tzinfo is not None, 'TIMEZONE_REQUIRED')
        return d
    except (AttributeError, ValueError, TypeError): raise ValueError('ISO_TIME_WITH_TIMEZONE_REQUIRED')

def atomic(path, value):
    tmp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        with tmp.open('x', encoding='utf-8') as f:
            json.dump(value, f, ensure_ascii=False, indent=2); f.write('\n'); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists(): tmp.unlink()

@contextlib.contextmanager
def locked(root):
    work = root / 'work'; work.mkdir(parents=True, exist_ok=True)
    path = work / 'novel-video.lock'
    with path.open('x', encoding='utf-8') as f: f.write(str(os.getpid()))
    try: yield
    finally: path.unlink()

def verify_root(s, root):
    need(s.get('project_root') == str(root) and s.get('controller_schema') == 'novel-video/1', 'PROJECT_OR_SCHEMA_MISMATCH')

def save(root, s, action, data):
    records = root / 'work' / 'novel-video-records'; records.mkdir(parents=True, exist_ok=True)
    seq = s.get('sequence', 0) + 1
    event = {'sequence': seq, 'id': uuid.uuid4().hex, 'at': dt.datetime.now(dt.timezone.utc).isoformat(), 'action': action, 'data': data}
    p = records / (f'{seq:08d}-' + event['id'] + '.json')
    with p.open('x', encoding='utf-8') as f:
        json.dump(event, f, ensure_ascii=False, indent=2); f.write('\n'); f.flush(); os.fsync(f.fileno())
    s['sequence'] = seq
    try: atomic(root / 'work' / 'novel-video.json', s)
    except Exception:
        p.unlink(); raise

def probe_media(tool_ref, path, kind, *, extra_fields=''):
    tool=ref(tool_ref)
    result=subprocess.run([str(tool),'-v','error','-show_entries','stream=codec_type,codec_name,width,height'+extra_fields,'-of','json',str(path)],capture_output=True,text=True,encoding='utf8',timeout=30)
    need(result.returncode==0, 'MEDIA_PROBE_FAILED:'+str(path))
    data=json.loads(result.stdout); streams=data.get('streams',[])
    need(any(x.get('codec_type')==kind for x in streams), 'MEDIA_STREAM_REQUIRED:'+kind)
    if kind=='image': raise ValueError('INVALID_PROBE_KIND')
    return streams

def project_ref(base, value):
    need(isinstance(value,dict) and value.get('path') and value.get('sha256'), 'SPECIALIST_FILE_REFERENCE_REQUIRED')
    path=Path(value['path']); return ref({'path':str(path if path.is_absolute() else base / path),'sha256':value['sha256']})

def intake_api():
    # Import lazily so historical projects remain readable without fabricating intake.
    path=Path(__file__).resolve().parent/'workflow_intake.py'
    need(path.is_file(), 'INTAKE_HELPER_REQUIRED')
    spec=importlib.util.spec_from_file_location('controller_workflow_intake',path)
    helper=importlib.util.module_from_spec(spec); spec.loader.exec_module(helper)
    return helper

def intake(s, action=None, expected_source=None):
    helper=intake_api()
    root=Path(s['project_root'])
    sources=[s['source']] + ([expected_source] if expected_source is not None else [])
    if action: return helper.require_action(s, root, action, expected_source=sources)
    record=helper.load_intake(s, root, required=True)
    return helper.validate_intake(record, expected_project_id=s['project_id'], expected_source=sources)

def production_scope(record):
    return intake_api().production_episodes(record)

def episode_scope(values):
    return intake_api().episode_scope(values)

def intake_basis(record, include_paywall=True, include_production=True):
    base=Path(getattr(record,'base',Path.cwd()))
    sources=[x for x in record['sources'] if x.get('role')!='derived' or x.get('text_source') is True]
    localization=copy.deepcopy(record.get('localization')); 
    if isinstance(localization,dict): localization.pop('accent',None)
    scope=copy.deepcopy(record['scope'])
    if not include_production: scope.pop('production_episodes',None)
    basis={'source_kind':record['source_kind'],'sources':sources,'scope':scope,'localization':localization}
    if include_paywall: basis['paywall']=record.get('paywall')
    return normalized_refs(basis,base)

def match_specialist_intake(s, path, project, consumer='content'):
    if s.get('workflow_intake'):
        actual=project_ref(path.parent,project.get('workflow_intake'))
        if digest(actual)==s['workflow_intake']['sha256']: return
        spec=importlib.util.spec_from_file_location('controller_historical_intake',Path(__file__).resolve().parent/'workflow_intake.py')
        helper=importlib.util.module_from_spec(spec); spec.loader.exec_module(helper)
        old=helper.load_intake({'workflow_intake':{'path':str(actual),'sha256':digest(actual)}},actual.parent)
        helper.validate_intake(old,expected_project_id=s['project_id']); current=intake(s)
        kwargs={'include_paywall':consumer=='content','include_production':consumer!='analysis'}
        need(intake_basis(old,**kwargs)==intake_basis(current,**kwargs), 'SPECIALIST_INTAKE_SOURCE_SCOPE_OR_DECISION_CHANGED')

def production_already_started(s):
    for key in ('freeze','freeze_history','production','existing_media','claims','owners','artifacts','reservations','bindings','raw','sfx','renders','goals','prerequisites','finished','finished_history','ever_claimed'):
        if s.get(key): return True
    records=Path(s['project_root'])/'work'/'novel-video-records'
    if records.is_dir():
        for path in records.glob('*.json'):
            event=read(path)
            if event.get('action') in ('freeze','claim','artifact','reserve','resolve','binding','raw','sfx','finalize','goal-record','source-adopt','import-media','project-render','project-segments','prompt-segment-submit','prompt-review-claim','prompt-review-submit','bind-production','extend-plan','plan-repair','repair-stage'):
                return True
    return False

def text_checker(s):
    path=Path(s['project_root'])/'work'/'novel-video.json'; saved=read(path)
    need(saved.get('project_id')==s['project_id'] and saved.get('source')==s['source'] and saved.get('workflow_intake')==s['workflow_intake'], 'GOAL_CURRENT_PROJECT_STATE_REQUIRED')
    pin=s['modules'].get('text'); need(pin and pin.get('contract_major')==1, 'CURRENT_MODULE_PIN_REQUIRED:text')
    checker=ref(pin['producer_file']); ref(pin['contract_file'])
    need(checker==(formal_skill_path('hit-drama-novel-adapter')/'scripts'/'unified_text.py').resolve(), 'TEXT_PROFESSIONAL_CHECKER_REQUIRED')
    shared=formal_skill_path('novel-video-workflow-setup')/'scripts'/'workflow_intake.py'
    need(shared.is_file() and digest(shared)==digest(Path(__file__).resolve().parent/'workflow_intake.py'), 'INTAKE_HELPER_VERSION_MISMATCH')
    return path,checker

def verify_extraction(s, handoff, actual, action):
    project_path,checker=text_checker(s); evidence=ref(handoff)
    result=subprocess.run([sys.executable,'-B',str(checker),'extract','--project',str(project_path),'--handoff',str(evidence),'--action',action],capture_output=True,text=True,encoding='utf8',env=dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONUTF8='1'),timeout=120)
    need(result.returncode==0, 'EXTRACTION_PROFESSIONAL_CHECK_FAILED:'+result.stdout[:400]+result.stderr[:400])
    report=json.loads(result.stdout); need(report.get('status')=='PASS' and report.get('operation')=='extract' and Path(report.get('output_path','')).resolve()==Path(actual).resolve() and report.get('output_sha256')==digest(actual), 'EXTRACTION_OUTPUT_MISMATCH')

def verify_derived_script(s, actual, extraction, action):
    if extraction:
        verify_extraction(s,extraction,actual,'analyze'); return
    for goal in ('script','localization'):
        candidate=s.get('goals',{}).get(goal)
        if not candidate: continue
        handoff=read(ref(candidate.get('handoff')))
        if handoff.get('output',{}).get('sha256')==digest(actual):
            report=verify_goal(s,goal,candidate,readonly=True)
            need(Path(report['output_path']).resolve()==Path(actual).resolve() and report['output_sha256']==digest(actual), 'TEXT_ADOPTED_OUTPUT_MISMATCH'); return
    for goal in ('script','localization'):
        candidate=s.get('prerequisites',{}).get(goal)
        if candidate and read(ref(candidate.get('handoff'))).get('output',{}).get('sha256')==digest(actual):
            report=verify_text_handoff(s,goal,candidate,purpose='prerequisite',readonly=True)
            need(Path(report['output_path']).resolve()==Path(actual).resolve() and report['output_sha256']==digest(actual), 'TEXT_ADOPTED_OUTPUT_MISMATCH'); return
    raise ValueError('PROMPT_ADAPTED_SCRIPT_REVIEW_REQUIRED')

def existing_pointer(value, pointer):
    need(isinstance(pointer,str) and pointer.startswith('/'), 'EXISTING_SOURCE_POINTER_REQUIRED')
    try:
        for part in pointer[1:].split('/'):
            need(not re.search(r'~(?![01])',part), 'EXISTING_SOURCE_POINTER_INVALID:'+pointer)
            part=part.replace('~1','/').replace('~0','~')
            if isinstance(value,list):
                need(re.fullmatch(r'0|[1-9][0-9]*',part), 'EXISTING_SOURCE_POINTER_INVALID:'+pointer)
                value=value[int(part)]
            else: value=value[part]
        return value
    except (KeyError,IndexError,TypeError,ValueError):
        raise ValueError('EXISTING_SOURCE_POINTER_INVALID:'+pointer)


def verify_existing_text(s, prompt_path, actual):
    record=intake(s,'analyze',expected_source=actual)
    need(record['source_kind']=='existing' and set(record['goals'])<= {'prompts','assets'}, 'EXISTING_TEXT_SCOPE_NOT_ALLOWED')
    prompt=read(prompt_path)
    need(prompt.get('protocol')=='prompt-generation/1' and prompt.get('project_id')==s['project_id'], 'EXISTING_TEXT_PROJECT_MISMATCH')
    match_specialist_intake(s,prompt_path,prompt)
    expected=production_scope(record)
    need(expected and episode_scope(prompt.get('target_episodes',[]))==episode_scope(expected), 'EXISTING_TEXT_SCOPE_MISMATCH')
    adoption=prompt.get('adoption',{}); primary=project_ref(prompt_path.parent,adoption.get('source'))
    need(primary==ref(s['source']) and any(row.get('role')=='primary' and row.get('sha256')==digest(primary) and project_ref(Path(getattr(record,'base',s['project_root'])),row)==primary for row in record['sources']), 'EXISTING_TEXT_PRIMARY_MISMATCH')
    mapping=read(project_ref(prompt_path.parent,adoption.get('normalization')))
    need(mapping.get('project_id')==s['project_id'] and ref(mapping.get('source'))==primary, 'EXISTING_TEXT_MAP_SOURCE_MISMATCH')
    parent=ref(mapping.get('output')); intake(s,expected_source=parent)
    current=project_ref(prompt_path.parent,prompt.get('sources',{}).get('script')); intake(s,expected_source=current)
    if current!=parent:
        translation=adoption.get('display_translation',{})
        need(project_ref(prompt_path.parent,translation.get('source'))==current and project_ref(prompt_path.parent,translation.get('parent_normalization'))==parent, 'EXISTING_TEXT_DERIVATION_MISMATCH')
        project_ref(prompt_path.parent,translation.get('root_review')); project_ref(prompt_path.parent,translation.get('buddy_review'))
    need(actual in (primary,parent,current), 'EXISTING_TEXT_SOURCE_MISMATCH')
    project_ref(Path(getattr(record,'base',s['project_root'])),record.get('authorization',{}).get('evidence'))
    original=read(primary); normalized=read(parent); derived=read(current)
    entries=mapping.get('entries'); need(isinstance(entries,list) and entries, 'EXISTING_TEXT_MAP_REQUIRED')
    targets=set(); sources=set()
    for row in entries:
        need(isinstance(row,dict), 'EXISTING_TEXT_MAP_INVALID')
        sp=row.get('source_pointer'); tp=row.get('target_pointer')
        need(sp not in sources and tp not in targets, 'EXISTING_TEXT_MAP_DUPLICATE')
        source=existing_pointer(original,sp); target=existing_pointer(normalized,tp); output=existing_pointer(derived,tp)
        need(isinstance(target,dict) and isinstance(output,dict), 'EXISTING_TEXT_MAP_INVALID')
        need(row.get('kind') in ('adopted_action','adopted_speech') and ((row['kind']=='adopted_action')==(target.get('type')=='action')), 'EXISTING_TEXT_MAP_KIND_MISMATCH')
        source_zh=source if isinstance(source,str) else source.get('zh') if isinstance(source,dict) else None
        need(isinstance(source_zh,str) and source_zh==target.get('zh'), 'EXISTING_TEXT_MAP_CONTENT_MISMATCH')
        if row['kind']=='adopted_speech': need(isinstance(source,dict) and source.get('es')==target.get('es'), 'EXISTING_TEXT_MAP_CONTENT_MISMATCH')
        value=target.get('zh') if row.get('kind')=='adopted_action' else target.get('es')
        need(isinstance(value,str) and hashlib.sha256(value.encode('utf8')).hexdigest()==row.get('text_sha256'), 'EXISTING_TEXT_MAP_HASH_MISMATCH')
        need(all(target.get(k)==output.get(k) for k in ('type','speaker','zh')) and (target.get('type')=='action' or target.get('es')==output.get('es')), 'EXISTING_TEXT_DERIVATION_CHANGED')
        sources.add(sp); targets.add(tp)
    expected_targets={'/episodes/%s/scenes/%s/beats/%s'%(i,j,k) for i,ep in enumerate(normalized.get('episodes',[])) for j,scene in enumerate(ep.get('scenes',[])) for k,_ in enumerate(scene.get('beats',[]))}
    derived_targets={'/episodes/%s/scenes/%s/beats/%s'%(i,j,k) for i,ep in enumerate(derived.get('episodes',[])) for j,scene in enumerate(ep.get('scenes',[])) for k,_ in enumerate(scene.get('beats',[]))}
    need(targets==expected_targets==derived_targets, 'EXISTING_TEXT_MAP_COVERAGE_MISMATCH')
    # Structural provenance only; actual semantic review remains a human responsibility.
    return current


def check_asset_sources(s, path, project, existing_prompt_path=None):
    sources=project.get('sources'); need(isinstance(sources,list) and sources, 'GOAL_ASSET_SOURCE_REQUIRED')
    record=intake(s); video_script=None; found_video_script=False
    if record['source_kind']=='video':
        pre=s.get('remake_preflight'); need(pre, 'REMAKE_PREFLIGHT_REQUIRED')
        video_script=remake_preflight(s,ref(pre['project']),pre['adoption'],'analyze')
    for source in sources:
        actual=project_ref(path.parent,source); record=intake(s,expected_source=actual); base=Path(getattr(record,'base',s['project_root']))
        matched=[x for x in record['sources'] if (Path(x['path']) if Path(x['path']).is_absolute() else base/Path(x['path'])).resolve()==actual and x['sha256']==digest(actual)]
        need(matched, 'INTAKE_SOURCE_MISMATCH')
        if record['source_kind']=='existing':
            need(existing_prompt_path is not None, 'EXISTING_TEXT_PROMPT_PROJECT_REQUIRED')
            verify_existing_text(s,existing_prompt_path,actual)
            continue
        if video_script and Path(video_script.get('script_path','')).resolve()==actual and video_script.get('script_sha256')==digest(actual):
            found_video_script=True
        if matched[0].get('role')=='derived':
            if record['source_kind']=='video':
                need(Path(video_script.get('script_path','')).resolve()==actual and video_script.get('script_sha256')==digest(actual), 'REMAKE_ADOPTED_SCRIPT_MISMATCH')
                continue
            extraction=project.get('extraction_handoff')
            if extraction:
                ep=project_ref(path.parent,extraction); extraction={'path':str(ep),'sha256':digest(ep)}
            verify_derived_script(s,actual,extraction,'asset_plan')
    if video_script: need(found_video_script, 'REMAKE_ADOPTED_SCRIPT_MISMATCH')

def asset_profile(s, project):
    novel=project.get('settings',{}).get('novel_direct_profile')=='1'
    if s.get('workflow_intake') and intake(s)['source_kind']=='novel':
        need(novel, 'NOVEL_DIRECT_PROFILE_REQUIRED')
    return novel

def cast_plan_selected(s):
    pin=s.get('modules',{}).get('asset')
    return bool(pin and read(ref(pin['execution_manifest'])).get('package_name')=='drama-asset-workflow-cast-plan')

def remake_preflight(s, project_path, adoption, action, require_pin=True, stage='both'):
    project_path=Path(project_path).resolve(); project=read(project_path); match_specialist_intake(s,project_path,project,consumer='analysis' if stage=='analysis' or action in ('analyze','voice') else 'content')
    need(project.get('project_id')==s['project_id'], 'REMAKE_PROJECT_MISMATCH')
    adoption_path=ref(adoption); adapter=formal_skill_path('drama-remake-adaptation-pipeline')/'scripts'/'unified_remake.py'
    need(adapter.is_file(), 'REMAKE_PROFESSIONAL_ADAPTER_REQUIRED')
    if require_pin: need((s.get('remake_preflight') or {}).get('adapter_sha256')==digest(adapter), 'REMAKE_ADAPTER_CHANGED_REQUIRES_PREFLIGHT')
    contract=formal_skill_path('drama-prompt-generator')/'scripts'/'remake_contract.py'
    need(contract.is_file(), 'REMAKE_CONTRACT_REQUIRED')
    if require_pin: need((s.get('remake_preflight') or {}).get('contract_sha256')==digest(contract), 'REMAKE_CONTRACT_CHANGED_REQUIRES_PREFLIGHT')
    pipeline=adapter.resolve().parent/'pipeline.py'; need(pipeline.is_file(), 'REMAKE_PIPELINE_REQUIRED')
    if require_pin: need((s.get('remake_preflight') or {}).get('pipeline_sha256')==digest(pipeline), 'REMAKE_PIPELINE_CHANGED_REQUIRES_PREFLIGHT')
    evidence_checker=adapter.resolve().parent/'source_evidence.py'; comparison_checker=adapter.resolve().parent/'generation_review.py'
    need(evidence_checker.is_file() and comparison_checker.is_file(), 'REMAKE_EVIDENCE_CHECKERS_REQUIRED')
    if require_pin:
        need((s.get('remake_preflight') or {}).get('source_evidence_sha256')==digest(evidence_checker), 'REMAKE_EVIDENCE_CHANGED_REQUIRES_PREFLIGHT')
        need((s.get('remake_preflight') or {}).get('generation_review_sha256')==digest(comparison_checker), 'REMAKE_COMPARISON_CHANGED_REQUIRES_PREFLIGHT')
    evidence_sha=digest(evidence_checker); comparison_sha=digest(comparison_checker)
    adapter_sha=digest(adapter); contract_sha=digest(contract); pipeline_sha=digest(pipeline)
    normalizer_manifest_sha=None
    if stage=='both':
        manifest=contract.parent.parent/'bundle-manifest.json'; meta=read(manifest); normalizer=contract.parent/'prompt_workflow.py'
        pin={'producer_version':meta.get('version'),'execution_revision':meta.get('candidate_revision',meta.get('revision')),'execution_manifest':{'path':str(manifest),'sha256':digest(manifest)},'producer_file':{'path':str(normalizer),'sha256':digest(normalizer)},'contract_file':{'path':str(contract),'sha256':digest(contract)}}
        verify_execution_pin(pin); normalizer_manifest_sha=pin['execution_manifest']['sha256']
        if require_pin: need((s.get('remake_preflight') or {}).get('normalizer_manifest_sha256')==normalizer_manifest_sha, 'REMAKE_NORMALIZER_CHANGED_REQUIRES_PREFLIGHT')
    shared=formal_skill_path('novel-video-workflow-setup')/'scripts'/'workflow_intake.py'
    need(shared.is_file() and digest(shared)==digest(Path(__file__).resolve().parent/'workflow_intake.py'), 'INTAKE_HELPER_VERSION_MISMATCH')
    need(stage in ('analysis','both') and (stage=='both' or action in ('analyze','localize','script')), 'REMAKE_PREFLIGHT_STAGE_INVALID')
    command='analysis-preflight' if stage=='analysis' else 'preflight'
    result=subprocess.run([sys.executable,'-B',str(adapter),command,'--project',str(project_path),'--adoption',str(adoption_path),'--action',action,'--require-source-evidence'],capture_output=True,text=True,encoding='utf8',env=dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONUTF8='1'),timeout=120)
    need(result.returncode==0, 'REMAKE_PREFLIGHT_BLOCKED:'+result.stdout[:400]+result.stderr[:400])
    report=json.loads(result.stdout); need(report.get('status')=='PASS', 'REMAKE_PREFLIGHT_BLOCKED')
    need(report.get('source_evidence',{}).get('coverage_verified') is True, 'REMAKE_ACTUAL_SOURCE_COVERAGE_REQUIRED')
    need(digest(adapter)==adapter_sha and digest(contract)==contract_sha and digest(pipeline)==pipeline_sha, 'REMAKE_CHECKER_CHANGED_DURING_PREFLIGHT')
    need(digest(evidence_checker)==evidence_sha and digest(comparison_checker)==comparison_sha, 'REMAKE_CHECKER_CHANGED_DURING_PREFLIGHT')
    if stage=='both': verify_execution_pin(pin)
    report['_adapter_sha256']=adapter_sha; report['_contract_sha256']=contract_sha; report['_pipeline_sha256']=pipeline_sha; report['_normalizer_manifest_sha256']=normalizer_manifest_sha
    report['_source_evidence_sha256']=evidence_sha; report['_generation_review_sha256']=comparison_sha
    return report

def remake_media_context(s):
    project_path=ref(s['production']['prompt_project']); project=read(project_path)
    map_path=project_ref(project_path.parent,project.get('remake',{}).get('source_map')); mapping=read(map_path)
    checker=formal_skill_path('drama-remake-adaptation-pipeline')/'scripts'/'generation_review.py'
    need(checker.is_file() and (s.get('remake_preflight') or {}).get('generation_review_sha256')==digest(checker), 'REMAKE_COMPARISON_CHANGED_REQUIRES_PREFLIGHT')
    spec=importlib.util.spec_from_file_location('controller_remake_generation_review',checker)
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return project_path,project,map_path,mapping,module

def check_prompt_source(s, project_path, project, adoption=None, full=False, preflight_action='prompt'):
    sources=project.get('sources',{}); script=project_ref(project_path.parent,sources.get('script'))
    kind=intake(s)['source_kind'] if s.get('workflow_intake') else 'novel'
    if kind=='novel':
        mode=intake(s).get('localization',{}).get('mode') if s.get('workflow_intake') else None
        if mode=='adapt':
            verify_derived_script(s,script,None,'prompt')
            intake(s,expected_source=script)
        else:
            need(project.get('novel_source',{}).get('protocol')=='prompt-novel-source/1', 'PROMPT_NOVEL_SOURCE_REQUIRED')
            novel=project_ref(project_path.parent,sources.get('novel')); smap=project_ref(project_path.parent,sources.get('novel_map'))
            need(digest(novel)==s['source']['sha256'], 'PROMPT_NOVEL_HASH_MISMATCH')
            mapping=read(smap); need(mapping.get('protocol')=='prompt-novel-source/1' and mapping.get('novel_sha256')==digest(novel) and mapping.get('script_sha256')==digest(script), 'PROMPT_SOURCE_MAP_MISMATCH')
    elif kind=='script':
        if digest(script)!=s['source']['sha256']:
            extraction=sources.get('extraction_handoff')
            if extraction:
                extraction_path=project_ref(project_path.parent,extraction)
                extraction={'path':str(extraction_path),'sha256':digest(extraction_path)}
            verify_derived_script(s,script,extraction,'prompt')
    elif kind=='video':
        need(adoption, 'REMAKE_ADOPTION_REQUIRED')
        pre=s.get('remake_preflight'); need(pre and pre.get('stage','both')=='both' and pre.get('adoption',{}).get('sha256')==adoption.get('sha256'), 'REMAKE_PREFLIGHT_ADOPTION_MISMATCH')
        received=remake_preflight(s,project_path,adoption,preflight_action)
        need(Path(received.get('script_path','')).resolve()==script and received.get('script_sha256')==digest(script), 'REMAKE_ADOPTED_SCRIPT_MISMATCH')
        if not full: return script
        batch=project_ref(project_path.parent,project.get('batch')); adoption_path=ref(adoption)
        adapter=formal_skill_path('drama-remake-adaptation-pipeline')/'scripts'/'unified_remake.py'
        need(adapter.is_file(), 'REMAKE_PROFESSIONAL_ADAPTER_REQUIRED')
        shared=formal_skill_path('novel-video-workflow-setup')/'scripts'/'workflow_intake.py'
        need(shared.is_file() and digest(shared)==digest(Path(__file__).resolve().parent/'workflow_intake.py'), 'INTAKE_HELPER_VERSION_MISMATCH')
        result=subprocess.run([sys.executable,'-B',str(adapter),'check','--project',str(project_path),'--batch',str(batch),'--adoption',str(adoption_path),'--require-source-evidence'],capture_output=True,text=True,encoding='utf8',timeout=120)
        need(result.returncode==0, 'REMAKE_PROFESSIONAL_ADAPTER_BLOCKED:'+result.stdout[:400]+result.stderr[:400])
        report=json.loads(result.stdout); need(report.get('status')=='PASS', 'REMAKE_PROFESSIONAL_ADAPTER_BLOCKED')
        pin=s['modules'].get('prompt'); need(pin and pin.get('contract_major')==1, 'CURRENT_MODULE_PIN_REQUIRED:prompt')
        verify_current_execution_pin('prompt',pin); checker=ref(pin['producer_file'])
        need(checker.name=='prompt_workflow.py', 'PROMPT_NATIVE_CHECKER_REQUIRED')
        result=subprocess.run([sys.executable,'-B',str(checker),'check','--project',str(project_path),'--stage','draft'],capture_output=True,text=True,encoding='utf8',env=dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONUTF8='1'),timeout=120)
        need(result.returncode==0, 'REMAKE_PROMPT_NATIVE_CHECK_FAILED:'+result.stdout[:400]+result.stderr[:400])
        native=json.loads(result.stdout); need(native.get('status')=='PROMPT_RECORDS_CURRENT' and native.get('errors')==[], 'REMAKE_PROMPT_NATIVE_CHECK_FAILED')
    elif kind=='existing':
        verify_existing_text(s,project_path,script)
    else: raise ValueError('GOAL_EXISTING_MEDIA_HAS_NO_PROMPT_SOURCE')
    return script

def creation_gate(s, cmd, data):
    actions=[]
    if cmd=='freeze':
        record=intake(s); goals=set(record['goals'])
        if goals & {'assets','materials','binding','video','hd','final'}: actions.append('asset_plan')
        if goals & {'prompts','materials','binding','video','hd','final'}: actions.append('prompt')
        if 'voice_samples' in goals: actions.append('voice')
    elif cmd=='claim':
        phase=data.get('phase'); team=data.get('team')
        if phase=='creative':
            action={'asset':'asset_plan','prompt':'prompt'}.get(team) or data.get('action')
            need(action in ('localize','script','asset_plan','image','prompt','voice'), 'CREATIVE_ACTION_REQUIRED')
            actions.append(action)
        elif phase=='platform': actions.append('binding')
        elif phase in ('post','render'): actions.append('post')
    elif cmd in ('design-preview','reserve'): actions.append(data.get('kind'))
    elif cmd == 'prompt-segment-submit': actions.append('prompt')
    elif cmd in ('project-segments','project-render','prompt-review-claim','prompt-review-submit'): actions.append('analyze')
    elif cmd in ('binding','platform-action'): actions.append('binding')
    elif cmd=='raw': actions.append(data.get('kind'))
    elif cmd in ('sfx','import-media'): actions.append('post')
    elif cmd=='finalize': actions.append('finalize')
    elif cmd in ('plan-repair','repair-stage','extend-plan','rebind-production','extend-bind'): actions.append(data.get('action') or 'prompt')
    for action in actions:
        need(action in ('analyze','asset_plan','image','prompt','voice','binding','video','hd','post','finalize','localize','script'), 'INTAKE_ACTION_REQUIRED')
        record=intake(s,action)
        if record['source_kind']=='video' and cmd in ('freeze','claim') and action in ('asset_plan','prompt','voice','localize','script'):
            pre=s.get('remake_preflight'); need(pre, 'REMAKE_PREFLIGHT_REQUIRED')
            stage='analysis' if action in ('localize','script') else 'both'
            need(stage=='analysis' or pre.get('stage','both')=='both', 'REMAKE_BOTH_PARENTS_REQUIRED')
            remake_preflight(s,ref(pre['project']),pre['adoption'],action,stage=stage)

def direct_description_rows(reqs, episodes):
    result={}
    for req in reqs:
        if req.get('disposition')!='describe': continue
        need(req.get('id') and req.get('entity_id') and req.get('state_id') and req.get('source_locator') and req.get('role_tier') not in ('lead','major_supporting') and not req.get('resource_ids') and not req.get('prompt_resource_id') and not req.get('formal_prompt_code'), 'INVALID_DIRECT_DESCRIPTION_REQUIREMENT')
        need(isinstance(req.get('episodes'),list) and req['episodes'] and set(req['episodes'])<=set(episodes), 'DIRECT_DESCRIPTION_SCOPE_REQUIRED')
        need(req['id'] not in result, 'DUPLICATE_REQUIREMENT_ID')
        result[req['id']]={k:copy.deepcopy(req.get(k)) for k in ('id','entity_id','state_id','kind','role_tier','source_locator','source_ids','episodes','name','purpose','reason','description','direct_description','disposition')}
    return result

def uses_post_narration(project):
    # Stored projects predating the route field generated narration with the video.
    mode = project.get('config', {}).get('speech_output', 'generated/1')
    need(mode in ('generated/1', 'dialogue-only/1'), 'SPEECH_OUTPUT_INVALID')
    return mode == 'dialogue-only/1'


def dialogue_only_source(project, batch):
    """Index the split script when the project explicitly selects dialogue-only generation."""
    if not uses_post_narration(project):
        return None
    units = batch.get('story_units')
    need(isinstance(units, list) and units, 'GENERATION_SPEECH_SOURCE_REQUIRED')
    source = {unit['id']: unit for unit in units}
    need(len(source) == len(units), 'GENERATION_SPEECH_SOURCE_REQUIRED')
    return source

def segment_generation_speech(segment, source):
    for shot in segment.get('shots', []):
        for speech in shot.get('speech', []):
            if source is not None:
                unit = source.get(speech.get('unit_id'))
                need(unit and unit.get('episode') == segment.get('episode')
                     and unit.get('type') in GENERATION_SPEECH_TYPES | {'vo', 'os'}, 'SPEECH_SOURCE_WRONG')
                if unit['type'] not in GENERATION_SPEECH_TYPES:
                    continue
            yield speech

def professional_inventory(s, frozen, preflight_action=None):
    apath=ref(frozen['asset_project']); ppath=ref(frozen['prompt_project'])
    ap=read(apath); pp=read(ppath)
    need(ap.get('protocol')=='drama-flow/1' and pp.get('protocol')=='prompt-generation/1' and ap.get('project_id')==pp.get('project_id')==s['project_id'], 'SPECIALIST_PROJECT_MISMATCH')
    consumer='voice' if frozen.get('mode')=='voice-only' else 'content'
    match_specialist_intake(s,apath,ap,consumer=consumer); match_specialist_intake(s,ppath,pp,consumer=consumer)
    if s.get('workflow_intake') and intake(s)['source_kind']=='script': check_asset_sources(s,apath,ap)
    novel=asset_profile(s,ap); cast_plan=cast_plan_selected(s)
    need(ap.get('settings',{}).get('image_code_schema')=='compact/1', 'NOVEL_DIRECT_COMPACT_PROFILE_REQUIRED')
    need(pp.get('visual_code_scheme')=='compact/1', 'PROMPT_COMPACT_SCHEME_REQUIRED')
    sources=pp.get('sources',{}); script=check_prompt_source(s,ppath,pp,frozen.get('remake_adoption'),preflight_action=preflight_action or ('voice' if frozen.get('mode')=='voice-only' else 'prompt'))
    if s.get('workflow_intake'): intake(s,expected_source=script)
    names=read(project_ref(ppath.parent,sources.get('names')))
    asset_sources=ap.get('sources',[]); need(isinstance(asset_sources,list), 'ASSET_SOURCE_LIST_REQUIRED')
    source_matches=[x for x in asset_sources if isinstance(x,dict) and x.get('sha256')==digest(script) and project_ref(apath.parent,x)==script]
    need(source_matches, 'ASSET_ADOPTED_SCRIPT_MISMATCH')
    arpath=project_ref(apath.parent,ap.get('resources')); ar=read(arpath); pr=read(project_ref(ppath.parent,pp.get('resources'))); batch=read(project_ref(ppath.parent,pp.get('batch')))
    need(ar.get('protocol')=='drama-flow/1' and pr.get('protocol')==batch.get('protocol')=='prompt-generation/1' and ar.get('project_id')==pr.get('project_id')==batch.get('project_id')==s['project_id'], 'SPECIALIST_RESOURCES_MISMATCH')
    episodes=pp.get('target_episodes'); need(isinstance(episodes,list) and episodes and len(set(episodes))==len(episodes) and episode_scope(ap.get('target_episodes',[]))==episode_scope(episodes), 'FULL_EPISODE_SCOPE_MISMATCH')
    if s.get('workflow_intake'):
        record=intake(s); expected=production_scope(record)
        if expected is not None: need(episode_scope(episodes)==episode_scope(expected), 'FULL_EPISODE_SCOPE_MISMATCH')
    asset_intake=ar.get('asset_intake',{}); need(asset_intake.get('inventory_status')=='complete' and asset_intake.get('inventory_reviewed_by') and asset_intake.get('inventory_evidence'), 'REVIEWED_PROFESSIONAL_INVENTORY_REQUIRED')
    project_ref(arpath.parent,asset_intake['inventory_evidence'])
    design=pr.get('code_design',{}); need(isinstance(design,dict), 'CODE_DESIGN_REQUIRED')
    bindings=design.get('bindings'); need(isinstance(bindings,list), 'CODE_BINDINGS_REQUIRED')
    if bindings: need(design.get('status')=='reviewed' and design.get('reviewer') and design.get('basis'), 'REVIEWED_CODE_DESIGN_REQUIRED')
    bind={x.get('resource_id'):x for x in bindings if isinstance(x,dict) and x.get('resource_id')}; need(len(bind)==len(bindings),'DUPLICATE_CODE_BINDING')
    codes=[x.get('code') for x in bindings]; need(all(codes) and len(set(codes))==len(codes), 'UNIQUE_PROMPT_CODES_REQUIRED')
    prefixes={'character':'C','scene':'S','prop':'P','animal':'A','group':'G'}
    for row in bindings:
        prefix=prefixes.get(row.get('kind')); code=row.get('code','')
        need(prefix and re.fullmatch(prefix+r'[1-9][0-9]*',code), 'NEW_PROJECT_CODE_SCHEME_REQUIRED')
    pending=pr.get('pending_images',[])+pr.get('items',[]); pitems={x.get('id'):x for x in pending if x.get('id')}; need(len(pitems)==len(pending), 'DUPLICATE_PROMPT_RESOURCES')
    reqs=ar.get('requirements'); need(isinstance(reqs,list) and reqs,'ASSET_REQUIREMENTS_REQUIRED')
    described=direct_description_rows(reqs,episodes); need(len({r.get('id') for r in reqs})==len(reqs), 'DUPLICATE_REQUIREMENT_ID')
    rows=[]; used=set()
    for req in reqs:
        disposition=req.get('disposition'); need(disposition in ('reuse','generate','variant','describe','pending'), 'ASSET_DISPOSITION_REQUIRED')
        if disposition=='describe': continue
        need(all(req.get(k) for k in ('id','entity_id','state_id','source_locator','producer','prompt_resource_id')), 'ASSET_REQUIREMENT_IDENTITY_REQUIRED')
        rid=req['prompt_resource_id']; need(rid not in used and rid in pitems and rid in bind,'EXPLICIT_PROMPT_RESOURCE_LINK_REQUIRED'); used.add(rid)
        item=pitems[rid]; b=bind[rid]
        short=req.get('short_name'); ext=req.get('planned_extension')
        need(isinstance(short,str) and short.strip()==short and short and not re.search(r'[\\/:*?"<>|_\x00-\x1f]',short) and not short.endswith('.') and not re.fullmatch(r'(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?',short), 'VALID_IMAGE_SHORT_NAME_REQUIRED')
        need(ext in ('.png','.jpg','.jpeg','.gif','.bmp','.tif','.tiff','.webp'), 'IMAGE_EXTENSION_REQUIRED')
        version=req.get('planned_version'); need(isinstance(version,str) and re.fullmatch(r'v[0-9]{2,}',version) and int(version[1:]) > 0, 'IMAGE_VERSION_REQUIRED')
        need(req.get('formal_prompt_code')==b.get('code'), 'FORMAL_PROMPT_CODE_MISMATCH')
        target=b['code']+'_'+short+'_'+version+ext
        need(b.get('version')==version and b.get('planned_filename')==target, 'PROMPT_ASSET_FILENAME_OR_VERSION_MISMATCH')
        if req.get('kind')=='character':
            person=names.get(req['entity_id'],{}); language=pp.get('production_language') or (intake(s).get('localization',{}).get('production_language') if s.get('workflow_intake') else s.get('settings',{}).get('language')); need(isinstance(language,str) and language.strip(), 'PRODUCTION_LANGUAGE_REQUIRED')
            adopted=(person.get('name_'+language) if language!='es' else None) or person.get('name'); need(isinstance(adopted,str) and adopted and req.get('adopted_character_name')==adopted and short.startswith(adopted), 'ADOPTED_CHARACTER_NAME_MISMATCH')
        need(all(x.get('entity_id')==req['entity_id'] and x.get('state_id')==req['state_id'] for x in (item,b)), 'REQUIREMENT_PROMPT_IDENTITY_MISMATCH')
        need(item.get('kind')==b.get('kind')==req.get('kind') and (not item.get('code') or item['code']==b['code']), 'PROMPT_CODE_IDENTITY_MISMATCH')
        scope=req.get('episodes'); need(isinstance(scope,list) and scope and set(scope)<=set(episodes), 'REQUIREMENT_EPISODES_REQUIRED')
        tier=req.get('role_tier','other'); owner=req['producer']; need(tier in ('lead','major_supporting','other') and owner in ('user','system') and (not novel or owner==('user' if tier in ('lead','major_supporting') else 'system')) and (not cast_plan or tier not in ('lead','major_supporting') or owner=='user'), 'IMAGE_OWNER_MISMATCH')
        if not novel and owner=='system' and tier in ('lead','major_supporting'):
            asset_pin=s.get('modules',{}).get('asset'); need(asset_pin, 'ASSET_MAIN_PROFILE_PIN_REQUIRED')
            need(verify_current_execution_pin('asset',asset_pin).get('package_name')=='drama-asset-workflow', 'ASSET_MAIN_PROFILE_PIN_REQUIRED')
        rows.append({'id':req['id'],'code':b['code'],'kind':'image','entity':req['entity_id'],'state':req['state_id'],'owner':owner,'role':('principal' if tier=='lead' else 'supporting' if tier=='major_supporting' else 'other'),'source_locator':req['source_locator'],'scope':scope,'required':True,'dependencies':[],'boundaries':[],'prompt_resource_id':rid,'asset_resource_ids':req.get('resource_ids',[]),'has_design':bool(isinstance(req.get('plan'),dict) and req['plan'].get('design') and req['plan'].get('prompt')),'scope_design_sha256':semantic_hash({k:v for k,v in req['plan'].items() if k not in ('first_review','discussion')}) if isinstance(req.get('plan'),dict) and req['plan'] else None,'short_name':short,'planned_extension':ext,'planned_version':version,'target_filename':target})
    need(used==set(bind), 'PROMPT_IMAGE_REQUIREMENT_COVERAGE_MISMATCH')
    coarse=batch.get('coarse_segments'); appearance=batch.get('appearances',{})
    source_plan=sources.get('asset_plan')
    if source_plan:
        bound=project_ref(ppath.parent,source_plan); need(digest(bound)==digest(apath), 'PROMPT_ASSET_PLAN_MISMATCH'); project_ref(bound.parent,read(bound).get('resources'))
    need(isinstance(coarse,list) and coarse and appearance.get('status')=='reviewed' and appearance.get('coverage')=='full_adopted_script' and appearance.get('reviewer') and appearance.get('basis'), 'FULL_REVIEWED_APPEARANCE_INVENTORY_REQUIRED')
    need(all(isinstance(x,dict) and isinstance(x.get('id'),str) and x['id'] and isinstance(x.get('people'),list) and all(isinstance(v,str) and v for v in x['people']) and len(set(x['people']))==len(x['people']) for x in coarse) and len({x['id'] for x in coarse})==len(coarse) and {x.get('episode') for x in coarse}==set(episodes), 'COARSE_SEGMENT_COVERAGE_REQUIRED')
    ledger=appearance.get('entities',[]); need(isinstance(ledger,list), 'APPEARANCE_LEDGER_INVALID')
    for req in reqs:
        if req.get('disposition')=='describe' or req.get('kind')!='character' or req.get('role_tier') not in ('lead','major_supporting'): continue
        person=req['entity_id']; segments={x['id'] for x in coarse if person in x['people']}; need(segments, 'PRINCIPAL_COARSE_APPEARANCE_REQUIRED:'+person)
        matches=[x for x in ledger if isinstance(x,dict) and x.get('entity_id')==person]
        need(len(matches)<=1 and (not matches or isinstance(matches[0].get('segments'),list) and len(matches[0]['segments'])==len(set(matches[0]['segments'])) and set(matches[0]['segments'])==segments), 'PRINCIPAL_APPEARANCE_MISMATCH:'+person)
        if len(segments)==1: need(source_plan, 'PROMPT_ASSET_PLAN_REQUIRED_FOR_SINGLE_SEGMENT_IMAGE')
    routes=pr.get('voice_routes',[]); need(isinstance(routes,list), 'VOICE_ROUTES_REQUIRED')
    speech_units = dialogue_only_source(pp, batch)
    speech_scope = {}
    if speech_units is not None:
        normalize_episodes = intake_api().episode_scope
        labels = {next(iter(normalize_episodes([episode]))): episode for episode in episodes}
        for unit in speech_units.values():
            episode = labels.get(unit['episode'])
            kind = unit['type']
            if episode is not None and kind in GENERATION_SPEECH_TYPES:
                for identity in unit.get('speakers', [unit.get('speaker')]):
                    speech_scope.setdefault((identity, kind), set()).add(episode)
    for route in routes:
        if route.get('state')=='described': continue
        if speech_units is not None:
            scope = sorted({episode for kind in GENERATION_SPEECH_TYPES.intersection(route.get('modes') or ())
                            for episode in speech_scope.get((route.get('entity_id'), kind), ())})
            if not scope:
                continue
        need(route.get('id') and route.get('entity_id') and route.get('code'), 'VOICE_ROUTE_IDENTITY_REQUIRED')
        if speech_units is None:
            scope=sorted({x['episode'] for x in coarse if route['entity_id'] in x['people']}); need(scope, 'VOICE_SCOPE_MISSING')
        eligible=[r['id'] for r in rows if r['entity']==route['entity_id'] and r['kind']=='image']
        rows.append({'id':route['id'],'code':route['code'],'kind':'voice','entity':route['entity_id'],'state':'voice','owner':'system','source_locator':'voice_routes/'+route['id'],'scope':scope,'required':True,'dependencies':[],'eligible_image_ids':eligible,'has_design':bool(isinstance(route.get('design'),dict) and route['design']),'scope_design_sha256':semantic_hash({k:v for k,v in route['design'].items() if k not in ('first_review','discussion')}) if isinstance(route.get('design'),dict) and route['design'] else None,'boundaries':[]})
    for seg in coarse:
        rows.append({'id':seg['id'],'code':seg['id'],'kind':'prompt','entity':seg['id'],'state':'planned','owner':'system','source_locator':'coarse_segments/'+seg['id'],'scope':[seg['episode']],'required':True,'dependencies':[],'boundaries':[]})
    ids=[r['id'] for r in rows]; codes=[r['code'] for r in rows]
    need(len(set(ids))==len(ids) and len(set(codes))==len(codes), 'CROSS_INTERFACE_ID_OR_CODE_CONFLICT')
    return {'project_id':s['project_id'],'source_sha256':s['source']['sha256'],'coverage_complete':False,'episodes':episodes,'entries':rows,'described':described,'scope_note':'Planning inventory only; segment dependencies and downstream review not yet frozen.'}

def asset_only_inventory(s, frozen):
    path=ref(frozen['asset_project']); project=read(path); match_specialist_intake(s,path,project)
    need(project.get('protocol')=='drama-flow/1' and project.get('project_id')==s['project_id'], 'ASSET_PROJECT_MISMATCH')
    novel=asset_profile(s,project)
    check_asset_sources(s,path,project)
    resources_path=project_ref(path.parent,project.get('resources')); resources=read(resources_path)
    episodes=project.get('target_episodes'); record=intake(s); declared=production_scope(record)
    need(isinstance(episodes,list) and episodes and len(set(episodes))==len(episodes) and (not declared or episode_scope(episodes)==episode_scope(declared)), 'ASSET_SCOPE_MISMATCH')
    pin=s['modules'].get('asset'); need(pin and pin.get('contract_major')==1, 'CURRENT_MODULE_PIN_REQUIRED:asset')
    manifest=verify_current_execution_pin('asset',pin); cast_plan=manifest.get('package_name')=='drama-asset-workflow-cast-plan'; root=Path(pin['execution_manifest']['path']).resolve().parent
    matches=[x for x in manifest['files'] if Path(x.get('path','')).name=='asset_plan.py']; need(len(matches)==1, 'ASSET_PLANNER_NOT_IN_MANIFEST')
    planner=(root/matches[0]['path']).resolve(); result=subprocess.run([sys.executable,'-B',str(planner),'check','--project',str(path),'--action','plan'],capture_output=True,text=True,encoding='utf8',env=dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONUTF8='1'),timeout=120)
    need(result.returncode==0, 'ASSET_PLAN_CHECK_FAILED:'+result.stdout[:400]+result.stderr[:400])
    report=json.loads(result.stdout); need(report.get('status')=='PLAN_RECORDS_CURRENT' and report.get('errors')==[] and report_checks_file(report,resources_path), 'ASSET_PLAN_CHECK_FAILED')
    subject=semantic_hash({'project_sha256':digest(path),'resources_sha256':digest(resources_path),'scope':episodes})
    review=read(ref(frozen.get('review_evidence'))); need(review.get('project_id')==s['project_id'] and review.get('subject_sha256')==subject and review.get('scope')==episodes and review.get('observation') and review.get('open_issues')==[], 'ASSET_PLAN_REVIEW_BINDING_REQUIRED')
    ref(review.get('evidence')); independent_reviews(review,subject)
    requirements=resources.get('requirements'); need(isinstance(requirements,list) and requirements, 'ASSET_REQUIREMENTS_REQUIRED')
    rows=[]
    for req in requirements:
        if req.get('disposition')=='describe': continue
        need(all(req.get(k) for k in ('id','kind','entity_id','state_id','source_locator','producer','formal_prompt_code','short_name','planned_version','planned_extension')), 'ASSET_ONLY_IDENTITY_REQUIRED')
        need(req['producer'] in ('user','system') and req.get('disposition') in ('generate','variant','reuse','pending'), 'ASSET_ONLY_DISPOSITION_REQUIRED')
        scope=req.get('episodes'); need(isinstance(scope,list) and scope and set(scope)<=set(episodes), 'REQUIREMENT_EPISODES_REQUIRED')
        tier=req.get('role_tier','other'); need(tier in ('lead','major_supporting','other') and (not (novel or cast_plan) or tier not in ('lead','major_supporting') or req['producer']=='user'), 'IMAGE_OWNER_MISMATCH')
        version=req['planned_version']; ext=req['planned_extension']; short=req['short_name']; code=req['formal_prompt_code']
        need(re.fullmatch(r'v[0-9]{2,}',version) and int(version[1:])>0 and ext in ('.png','.jpg','.jpeg','.gif','.bmp','.tif','.tiff','.webp') and not re.search(r'[\\/:*?"<>|_\x00-\x1f]',short) and re.fullmatch(r'[CGSPA][1-9][0-9]*',code), 'ASSET_ONLY_FILENAME_INVALID')
        plan=req.get('plan'); plan_hash=semantic_hash({k:v for k,v in plan.items() if k not in ('first_review','discussion')}) if isinstance(plan,dict) and plan else None
        rows.append({'id':req['id'],'code':code,'kind':'image','entity':req['entity_id'],'state':req['state_id'],'owner':req['producer'],'role':('principal' if tier=='lead' else 'supporting' if tier=='major_supporting' else 'other'),'source_locator':req['source_locator'],'scope':scope,'required':True,'dependencies':[],'boundaries':[],'disposition':req['disposition'],'scope_design_sha256':plan_hash,'short_name':short,'planned_version':version,'planned_extension':ext,'target_filename':code+'_'+short+'_'+version+ext})
    need(rows and len({x['id'] for x in rows})==len(rows) and len({x['code'] for x in rows})==len(rows), 'ASSET_ONLY_UNIQUE_REQUIREMENTS_REQUIRED')
    return {'project_id':s['project_id'],'source_sha256':s['source']['sha256'],'coverage_complete':False,'episodes':episodes,'entries':rows,'scope_note':'Asset-only professional planning; no prompt or voice production.'}

def verify_image_media(probe, media):
    streams=probe_media(probe,media,'video'); codecs={'.png':'png','.jpg':'mjpeg','.jpeg':'mjpeg','.gif':'gif','.bmp':'bmp','.tif':'tiff','.tiff':'tiff','.webp':'webp'}
    need(media.suffix.lower() in codecs and any(x.get('codec_type')=='video' and x.get('codec_name')==codecs[media.suffix.lower()] and x.get('width',0)>0 and x.get('height',0)>0 for x in streams), 'IMAGE_FORMAT_MISMATCH')

def verify_voice_media(probe, ffmpeg_ref, media, *, measure=False):
    need(media.suffix.lower()=='.mp3', 'VOICE_MP3_REQUIRED')
    streams=probe_media(probe,media,'audio',extra_fields=',sample_rate,channels' if measure else '')
    need(any(x.get('codec_type')=='audio' and x.get('codec_name')=='mp3' for x in streams), 'VOICE_MP3_DECODE_REQUIRED')
    ffmpeg=ref(ffmpeg_ref)
    result=subprocess.run([str(ffmpeg),'-nostdin','-hide_banner','-i',str(media),'-af','volumedetect','-f','null','-'],capture_output=True,text=True,encoding='utf8',errors='replace',timeout=120)
    need(result.returncode==0, 'VOICE_AUDIO_ANALYSIS_FAILED')
    values=re.findall(r'max_volume:\s*(-?\d+(?:\.\d+)?)\s*dB',result.stderr)
    need(values and float(values[-1])>-80.0, 'VOICE_SILENT_OR_UNDETECTABLE')
    if measure:
        audio = [x for x in streams if x.get('codec_type') == 'audio']
        counts = re.findall(r'n_samples:\s*(\d+)', result.stderr)
        need(len(audio) == 1 and counts, 'VOICE_DECODED_SAMPLE_COUNT_REQUIRED')
        channels = int(audio[0]['channels'])
        rate = int(audio[0]['sample_rate'])
        count = int(counts[-1])
        need(channels > 0 and rate > 0 and count > 0 and count % channels == 0,
             'VOICE_DECODED_SAMPLE_COUNT_INVALID')
        samples = count // channels
        return {'tool': str(ffmpeg), 'measurement': 'decoded_samples', 'samples': samples,
                'sample_rate': rate, 'duration_seconds': samples / rate}

def normalized_refs(value, base):
    if isinstance(value,list): return [normalized_refs(x,base) for x in value]
    if isinstance(value,dict):
        result={k:normalized_refs(v,base) for k,v in value.items()}
        if isinstance(value.get('path'),str) and value.get('sha256'):
            p=Path(value['path']); result['path']=os.path.normcase(str((p if p.is_absolute() else base/p).resolve()))
        return result
    return value

def independent_reviews(record, subject):
    people=[record.get('author_review'),record.get('main_review'),record.get('partner_review')]
    need(all(isinstance(x,dict) and x.get('reviewer') and x.get('observation') and x.get('version')==subject for x in people), 'THREE_ACTUAL_REVIEWS_REQUIRED')
    need(record.get('author') and people[0]['reviewer']==record['author'] and len({x['reviewer'] for x in people})==3, 'DISTINCT_REVIEWERS_REQUIRED')
    for person in people: ref(person.get('evidence'))
    discussion=timestamp(record.get('discussion_at'))
    need(all(timestamp(p.get('at'))<discussion for p in people) and record.get('discussion') and record.get('open_issues')==[], 'INDEPENDENT_REVIEW_BEFORE_DISCUSSION_REQUIRED')

def true_peak(ffmpeg_ref, media):
    ffmpeg=ref(ffmpeg_ref)
    result=subprocess.run([str(ffmpeg),'-nostdin','-hide_banner','-i',str(media),'-filter_complex','ebur128=peak=true','-f','null','-'],capture_output=True,text=True,encoding='utf8',errors='replace',timeout=1800)
    need(result.returncode==0, 'TRUE_PEAK_MEASUREMENT_FAILED')
    values=re.findall(r'Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS',result.stderr)
    need(values, 'TRUE_PEAK_RESULT_MISSING'); peak=float(values[-1]); need(peak<=0, 'FINAL_TRUE_PEAK_ABOVE_ZERO_DBTP'); return peak

def report_checks_file(report, path):
    path=Path(path).resolve(); expected=digest(path)
    for item in report.get('checked_inputs',[]):
        if isinstance(item,dict) and item.get('path') and os.path.normcase(str(Path(item['path']).resolve()))==os.path.normcase(str(path)) and item.get('sha256')==expected: return True
    return False

def report_checks_recorded_ref(report, expected):
    path=os.path.normcase(str(Path(expected['path']).resolve()))
    return any(isinstance(item,dict) and item.get('path') and os.path.normcase(str(Path(item['path']).resolve()))==path and item.get('sha256')==expected['sha256'] for item in report.get('checked_inputs',[]))

def verify_execution_pin(pin):
    manifest_path=ref(pin.get('execution_manifest')); data=read(manifest_path); root=manifest_path.parent.resolve()
    need(data.get('version')==pin.get('producer_version') and isinstance(data.get('files'),list) and data['files'], 'EXECUTION_MANIFEST_VERSION_REQUIRED')
    seen={}
    for item in data['files']:
        need(isinstance(item,dict) and isinstance(item.get('path'),str) and item.get('sha256'), 'EXECUTION_MANIFEST_ENTRY_REQUIRED')
        path=(root/item['path']).resolve(); need(root in path.parents and path.is_file(), 'EXECUTION_MANIFEST_PATH_INVALID')
        key=os.path.normcase(str(path)); need(key not in seen, 'EXECUTION_MANIFEST_DUPLICATE'); seen[key]=item['sha256']
        need(digest(path)==item['sha256'], 'EXECUTION_PACKAGE_FILE_CHANGED:'+str(path))
    for part in ('producer_file','contract_file'):
        path=ref(pin.get(part)); need(seen.get(os.path.normcase(str(path)))==pin[part]['sha256'], 'EXECUTION_FILE_NOT_MANIFESTED:'+part)
    revision=data.get('candidate_revision',data.get('revision')); need(pin.get('execution_revision')==revision, 'EXECUTION_REVISION_MISMATCH')
    return data

def load_config(root):
    explicit=os.environ.get('NOVEL_VIDEO_CONFIG')
    if explicit:
        config_path=Path(explicit).expanduser().resolve()
        need(config_path.is_file(), 'CONFIG_FILE_NOT_FOUND:'+str(config_path))
    else:
        root=Path(root).resolve()
        config_path=next((p/'novel-video.config.json' for p in (root,*root.parents) if (p/'novel-video.config.json').is_file()),None)
    if config_path is None: return {}
    config=read(config_path); need(isinstance(config,dict), 'CONFIG_OBJECT_REQUIRED')
    result={'config_path':str(config_path)}
    for key in ('skills_root','project_root','temp_root','cache_root','reference_library','design_learning_file','sfx_library'):
        value=config.get(key)
        if key in ('skills_root','project_root','temp_root','cache_root') or value is not None:
            need(isinstance(value,str) and bool(value.strip()), 'CONFIG_PATH_REQUIRED:'+key)
            result[key]=str((config_path.parent/Path(value).expanduser()).resolve())
    if 'tools' in config:
        need(isinstance(config['tools'],dict), 'CONFIG_TOOLS_OBJECT_REQUIRED')
        result['tools']={}
        for key,value in config['tools'].items():
            if value is not None:
                need(isinstance(value,str) and bool(value.strip()), 'CONFIG_TOOL_PATH_REQUIRED:'+key)
                program=shutil.which(value) if '/' not in value and '\\' not in value else None
                result['tools'][key]=str(Path(program).resolve()) if program else str((config_path.parent/Path(value).expanduser()).resolve())
    return result

def skills_root():
    override=os.environ.get('NOVEL_VIDEO_SKILLS_ROOT')
    configured=ACTIVE_CONFIG.get('skills_root')
    if configured and override:
        need(Path(override).expanduser().resolve()==Path(configured).expanduser().resolve(), 'SKILLS_ROOT_CONFIG_MISMATCH')
    if configured or override:
        return Path(configured or override).expanduser().resolve()
    logical=Path(__file__).absolute().parents[2]
    return (logical if logical.name.lower()=='skills' else
            Path(os.environ.get('CODEX_HOME') or Path.home()/'.codex').expanduser()/'skills').resolve()

def formal_skill_path(name):
    return skills_root()/name

def verify_current_execution_pin(name, pin):
    manifest=verify_execution_pin(pin)
    identity=manifest.get('package_name') if name=='asset' else manifest.get('name')
    allowed={'asset':('drama-asset-workflow','drama-asset-workflow-cast-plan'),'prompt':('drama-prompt-generator',)}
    need(identity in allowed[name], 'EXECUTION_PACKAGE_IDENTITY_UNKNOWN:'+name)
    official=(formal_skill_path(identity)/'bundle-manifest.json').resolve()
    need(official.is_file() and digest(official)==pin['execution_manifest']['sha256'], 'FORMAL_EXECUTION_PACKAGE_CHANGED:'+name)
    oldroot=Path(pin['execution_manifest']['path']).resolve().parent; newroot=official.parent
    current=copy.deepcopy(pin); current['execution_manifest']={'path':str(official),'sha256':pin['execution_manifest']['sha256']}
    for part in ('producer_file','contract_file'):
        original=Path(pin[part]['path']).resolve(); need(oldroot in original.parents, 'EXECUTION_FILE_NOT_MANIFESTED:'+part)
        current[part]={'path':str(newroot/original.relative_to(oldroot)),'sha256':pin[part]['sha256']}
    verify_execution_pin(current)
    return manifest

def native_prompt_execution(s, render, existing=False):
    current=s['modules'].get('prompt')
    need(current, 'CURRENT_MODULE_PIN_REQUIRED:prompt')
    manifest=verify_current_execution_pin('prompt',current)
    if not existing:
        return current,manifest
    state=read(ref(render.get('prompt_state')))
    recorded=state.get('execution_identity',{})
    if recorded.get('manifest_sha256')==current['execution_manifest']['sha256']:
        return current,manifest

    # An old project file alone must never select a Python executable.
    need(EXISTING_PROMPT_MANIFEST is not None, 'EXISTING_PROMPT_RUNTIME_REQUIRED')
    project_path=ref(render.get('prompt_project'))
    project=read(project_path)
    script=project_ref(project_path.parent,project.get('sources',{}).get('script'))
    verify_existing_text(s,project_path,script)
    basis=project.get('adoption',{}).get('execution_candidate',{}).get('manifest')
    path=Path(EXISTING_PROMPT_MANIFEST['path'])
    need(path.name=='bundle-manifest.json' and '废案' not in path.parts
         and isinstance(basis,dict) and basis.get('sha256')==EXISTING_PROMPT_MANIFEST['sha256']
         and project_ref(project_path.parent,basis)==ref(EXISTING_PROMPT_MANIFEST),
         'EXISTING_PROMPT_RUNTIME_NOT_ADOPTED')
    frozen=read(path)
    root=path.parent
    producer=root/'scripts'/'prompt_workflow.py'
    renderer=root/'scripts'/'fixed_export.py'
    need(frozen.get('name')=='drama-prompt-generator'
         and recorded.get('manifest_sha256')==digest(path)
         and recorded.get('version')==frozen.get('version')
         and Path(recorded.get('package_root','')).resolve()==root
         and Path(recorded.get('entrypoint','')).resolve()==producer,
         'EXISTING_PROMPT_RUNTIME_IDENTITY_MISMATCH')
    pin={'producer_version':recorded['version'],'execution_revision':recorded.get('revision'),
         'execution_manifest':{'path':str(path),'sha256':recorded['manifest_sha256']},
         'producer_file':{'path':str(producer),'sha256':digest(producer)},
         'contract_file':{'path':str(renderer),'sha256':digest(renderer)}}
    verified=verify_execution_pin(pin)
    members={(root/row['path']).resolve() for row in verified['files']}
    for path in (producer.parent,*producer.parent.rglob('*')):
        need(not path.is_symlink() and not getattr(path.lstat(),'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT,
             'EXISTING_PROMPT_RUNTIME_LINK')
        need(not path.is_file() or path.resolve() in members, 'EXISTING_PROMPT_RUNTIME_UNTRACKED_FILE')
    return pin,verified

def native_delivery_snapshot(project, state, export):
    """Recheck the input and export closure of an already verified native delivery."""
    record=read(state)
    paths={project,state,export}
    manifest=project_ref(state.parent,record['shared_outputs']['manifest.json']['file'])
    paths.update((manifest,manifest.with_name('journal.json')))
    for name in ('preflight','delivery','verify'):
        report=project_ref(project.parent,record['native_reports'][name])
        paths.add(report)
        for row in read(report).get('checked_inputs',[]):
            paths.add(ref(row))
    output_root=export.parent
    output_paths={project_ref(output_root,row) for row in read(manifest)['files']}
    actual=set(); directories=[]
    for path in output_root.rglob('*'):
        need(not path.is_symlink() and not getattr(path.lstat(),'st_file_attributes',0)&stat.FILE_ATTRIBUTE_REPARSE_POINT,
             'EXISTING_PROMPT_EXPORT_LINK')
        if path.is_file(): actual.add(path.resolve())
        elif path.is_dir(): directories.append(path.relative_to(output_root).as_posix())
    need(output_paths==actual and export in actual, 'EXISTING_PROMPT_EXPORT_SCOPE_CHANGED')
    return semantic_hash({'files':{str(path):digest(path) for path in paths|actual},'directories':sorted(directories)})

def verify_prompt_creative(project, report):
    """Verify exactly the scopes the specialist reviewed for this copyable export."""
    data = read(project)
    required = data.get('config', {}).get('shot_design_contract') == 'ten-column/1'
    review = report.get('creative_review')
    if not required and (not review or review.get('status') == 'not_applicable'):
        return
    need(isinstance(review, dict) and review.get('protocol') == PROMPT_REVIEW_PROTOCOL
         and review.get('status') == 'reviewed', 'PROMPT_CREATIVE_REVIEW_REQUIRED')
    batch = read(project_ref(project.parent, data.get('batch')))
    by_episode = {}
    segments = batch.get('segments', [])
    for segment in segments:
        by_episode.setdefault(str(segment['episode']), []).append(segment['id'])
    for kind, ids in (('segments', [seg['id'] for seg in segments]), ('episodes', list(by_episode))):
        rows = review.get(kind)
        need(ids and isinstance(rows, list) and [str(row['id']) for row in rows] == ids,
             'PROMPT_CREATIVE_SCOPE_MISMATCH:' + kind)
        for row in rows:
            where = kind + ':' + str(row['id'])
            need(row.get('status') == 'reviewed' and row.get('missing_roles') == []
                 and re.fullmatch('[a-fA-F0-9]{64}', str(row.get('subject_sha256', ''))),
                 'PROMPT_CREATIVE_REVIEW_REQUIRED:' + where)
            if kind == 'episodes':
                need(row.get('segment_ids') == by_episode[str(row['id'])],
                     'PROMPT_CREATIVE_SCOPE_MISMATCH:' + where)


def require_prompt_episodes(report, episodes):
    review = report.get('creative_review')
    if not isinstance(review, dict) or review.get('status') == 'not_applicable':
        return
    complete = [row['id'] for row in review['episodes'] if row.get('coverage') == 'full_episode']
    missing = episode_scope(episodes) - episode_scope(complete)
    need(not missing, 'PROMPT_EPISODE_READTHROUGH_INCOMPLETE:' + ','.join(sorted(missing)))


def verify_prompt_target(project, export, binding):
    if read(project).get('config', {}).get('shot_design_contract') != 'ten-column/1':
        return
    need(isinstance(binding, dict), 'PROMPT_GOVERNANCE_CONTRACT_REQUIRED')
    contract_path = ref(binding.get('contract'))
    contract = read(contract_path)
    def is_export(path):
        return isinstance(path, str) and bool(path) and (contract_path.parent / path).resolve() == export
    flows = contract.get('workflows', [])
    if binding.get('workflow'):
        flows = [row for row in flows if row.get('id') == binding['workflow']]
    elif len(flows) != 1:
        flows = [row for row in flows if any(is_export(path) for path in row.get('outputs', []))]
    need(len(flows) == 1 and flows[0].get('id'), 'PROMPT_GOVERNANCE_WORKFLOW_REQUIRED')
    flow = flows[0]
    workflow = flow['id']
    outputs = flow.get('outputs')
    need(export.name == '00_提示词.html' and isinstance(outputs, list) and
         any(is_export(path) for path in outputs),
         'PROMPT_GOVERNANCE_OUTPUT_MISMATCH')
    requirement = flow.get('source_requirement')
    if flow.get('first_check_timing') == 'after_draft':
        need(requirement, 'PROMPT_GOVERNANCE_SOURCE_REQUIREMENT_REQUIRED')
    linked = [row for row in contract.get('requirements', []) if workflow in row.get('workflows', [])]
    requirement = requirement or binding.get('requirement')
    if not requirement:
        candidates = [row['id'] for row in linked if is_export(row.get('target'))]
        need(len(candidates) == 1, 'PROMPT_GOVERNANCE_SOURCE_REQUIREMENT_REQUIRED')
        requirement = candidates[0]
    need(isinstance(requirement, str) and requirement and binding.get('requirement', requirement) == requirement,
         'PROMPT_GOVERNANCE_SOURCE_REQUIREMENT_REQUIRED')
    rows = [row for row in linked if row.get('id') == requirement]
    need(len(rows) == 1 and is_export(rows[0].get('target')),
         'PROMPT_GOVERNANCE_REQUIREMENT_TARGET_MISMATCH')
    return dict(contract=copy.deepcopy(binding['contract']), workflow=workflow, requirement=requirement)


def prompt_governance_binding(s, project, export, supplied):
    if read(project).get('config', {}).get('shot_design_contract') != 'ten-column/1':
        return None
    if supplied is None:
        for record in reversed(list(s.get('renders', {}).values())):
            if record.get('prompt_project', {}).get('path') == str(project) and record.get('prompt_export', {}).get('path') == str(export):
                supplied = record.get('prompt_governance')
                if supplied:
                    break
    if supplied is None:
        root = Path(s['project_root']).resolve()
        directories = [project.parent, *(p for p in project.parent.parents if p.is_relative_to(root)),
                       root / 'work', root]
        for directory in dict.fromkeys(directories):
            contract = directory / '执行约束.json'
            if contract.is_file():
                supplied = {'contract':{'path':str(contract),'sha256':digest(contract)}}
                break
    return verify_prompt_target(project, export, supplied)


def verify_native_render(s, render, existing=False, include_execution=False, archive_read=False):
    need(isinstance(render, dict), 'VERIFIED_PROMPT_RENDER_REQUIRED')
    project=ref(render.get('prompt_project')); export=ref(render.get('prompt_export')); state=ref(render.get('prompt_state'))
    need(export.name=='00_提示词.html' and read(project).get('project_id')==s['project_id'], 'PROMPT_DELIVERY_IDENTITY_MISMATCH')
    if existing:
        need(not (project.parent/'.task-transaction.json').exists(), 'EXISTING_PROMPT_TRANSACTION_PENDING')
    pin,_=native_prompt_execution(s,render,existing)
    if archive_read:
        need(existing and pin['execution_manifest']['sha256'] != s['modules']['prompt']['execution_manifest']['sha256'],
             'FROZEN_EXISTING_PROMPT_REQUIRED')
    checker=ref(pin['producer_file'])
    snapshot=native_delivery_snapshot(project,state,export) if existing else None
    # A cached technical receipt cannot observe withdrawn or replaced creative reviews.
    ten_column = read(project).get('config', {}).get('shot_design_contract') == 'ten-column/1'
    recorded=render.get('native_verification') if existing and not ten_column and not archive_read else None
    if recorded:
        need(recorded.get('inputs_sha256')==snapshot, 'EXISTING_PROMPT_VERIFICATION_STALE')
        report=recorded['report']
    else:
        options=['-E','-S','-X','utf8'] if existing and pin is not s['modules']['prompt'] else []
        result=subprocess.run([sys.executable,*options,'-B',str(checker),'verify-delivery','--project',str(project),
                               '--state',str(state),'--out',str(export.parent)],capture_output=True,text=True,
                              encoding='utf8',env=dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONUTF8='1'),timeout=PROMPT_FULL_RUN_TIMEOUT if ten_column else (600 if existing else 120))
        need(result.returncode==0, 'PROMPT_DELIVERY_VERIFY_FAILED:'+result.stdout[:500]+result.stderr[:500])
        report=json.loads(result.stdout)
        if existing:
            need(native_delivery_snapshot(project,state,export)==snapshot, 'EXISTING_PROMPT_VERIFICATION_STALE')
    need(report.get('status')=='NATIVE_DELIVERY_CURRENT' and report.get('project_id')==s['project_id']
         and Path(report.get('html_path','')).resolve()==export and report.get('html_sha256')==digest(export)
         and report.get('project_sha256')==digest(project) and report.get('state_sha256')==digest(state),
         'PROMPT_DELIVERY_IDENTITY_MISMATCH')
    if archive_read:
        return {'status':'FROZEN_PROMPT_TECHNICAL_READ', 'native_technical_status':report['status'],
                'creative_status':'not_revalidated', 'prompt_export':copy.deepcopy(render['prompt_export']),
                'execution_manifest':copy.deepcopy(pin['execution_manifest'])}
    verify_prompt_creative(project, report)
    verify_prompt_target(project, export, render.get('prompt_governance'))
    if existing and not recorded and not ten_column:
        render['native_verification']={'inputs_sha256':snapshot,'report':report}
    return (report,pin) if include_execution else report

def prompt_seconds(rendered):
    text=rendered.read_text(encoding='utf8'); line=text.splitlines()[0] if text else ''
    match=re.fullmatch(r'第.+集 .+段 ([0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)秒',line)
    need(match is not None, 'PROMPT_RENDERED_DURATION_REQUIRED'); value=money(match.group(1)); need(value>0, 'PROMPT_RENDERED_DURATION_REQUIRED')
    return int(value.to_integral_value(rounding=ROUND_CEILING))

def verify_mix_main(sound, source, source_sha256):
    need(all(sound.get(k) and Path(sound[k]).resolve()==source for k in ('input_source','main_source')) and sound.get('main_stream')==0 and type(sound.get('main_stream')) is int and sound.get('main_filters')==[], 'SFX_MAIN_AUDIO_MUST_BE_UNCHANGED')
    post=sound.get('whole_mix_filters'); need(isinstance(post,list) and (post==[] or len(post)==1 and isinstance(post[0],str) and re.fullmatch(r'apad,atrim=0:[0-9]+(?:\.[0-9]+)?',post[0])), 'SFX_MIX_FILTERS_NOT_ALLOWED')
    need(all(sound.get(k)==source_sha256 for k in ('input_sha256_before','input_sha256_after','main_sha256_before','main_sha256_after')), 'SFX_MAIN_AUDIO_HASH_MISMATCH')
    processor=(formal_skill_path('ffmpeg-skill')/'scripts'/'audio.py').resolve(); need(processor.is_file() and sound.get('processor_source') and Path(sound['processor_source']).resolve()==processor, 'SFX_MIX_PROCESSOR_MISMATCH'); expected_processor=digest(processor); need(all(sound.get(k)==expected_processor for k in ('processor_sha256_before','processor_sha256_after')), 'SFX_MIX_PROCESSOR_MISMATCH')

def verify_mix_graph(report, source, effect, mixed, receipt, probe_ref):
    sound=report.get('audio',{}); argv=sound.get('executed_argv'); commands=report.get('commands')
    need(isinstance(argv,list) and argv and all(isinstance(x,str) for x in argv) and isinstance(commands,list), 'SFX_EXECUTED_ARGV_REQUIRED')
    try: recorded=[shlex.split(x,comments=False,posix=True) for x in commands if isinstance(x,str)]
    except ValueError: raise ValueError('SFX_COMMAND_LOG_INVALID')
    need(argv in recorded, 'SFX_EXECUTED_ARGV_LOG_MISMATCH')
    inputs=[argv[i+1] for i,x in enumerate(argv[:-1]) if x=='-i']; maps=[argv[i+1] for i,x in enumerate(argv[:-1]) if x=='-map']
    need(len(inputs)==2 and Path(inputs[0]).resolve()==source and Path(inputs[1]).resolve()==effect and Path(argv[-1]).resolve()==mixed, 'SFX_EXECUTED_INPUT_MISMATCH')
    need(maps in (['[out]','0:v:0'],['[out]','0:v:0','0:s?','0:d?']) and not any(x in argv for x in ('-af','-filter:a','-filter_complex_script','-vn','-an','-shortest')), 'SFX_EXECUTED_MAP_MISMATCH')
    positions=[i for i,x in enumerate(argv) if x=='-filter_complex']; need(len(positions)==1 and positions[0]+1<len(argv), 'SFX_EXECUTED_GRAPH_REQUIRED')
    graph=argv[positions[0]+1]; pattern=r'\[0:a:0\]anull\[main\];\[1:a:0\]volume=0dB,atrim=0:([0-9]+(?:\.[0-9]+)?)\[effects\];\[main\]\[effects\]amix=inputs=2:duration=first:dropout_transition=2:normalize=0\[mixfx\];\[mixfx\]apad,atrim=0:\1\[out\]'
    match=re.fullmatch(pattern,graph); need(match is not None and sound.get('whole_mix_filters')==['apad,atrim=0:'+match.group(1)], 'SFX_EXECUTED_GRAPH_MISMATCH')
    probe=ref(probe_ref); result=subprocess.run([str(probe),'-v','error','-select_streams','v:0','-show_entries','stream=duration_ts,time_base','-of','json',str(source)],capture_output=True,text=True,encoding='utf8',timeout=30)
    need(result.returncode==0, 'SFX_SOURCE_DURATION_PROBE_FAILED'); streams=json.loads(result.stdout).get('streams',[]); need(len(streams)==1 and streams[0].get('duration_ts') is not None and streams[0].get('time_base'), 'SFX_SOURCE_DURATION_REQUIRED')
    tb=streams[0]['time_base'].split('/'); need(len(tb)==2 and all(x.isdigit() and int(x)>0 for x in tb), 'SFX_SOURCE_DURATION_REQUIRED')
    actual=Decimal(str(streams[0]['duration_ts']))*Decimal(tb[0])/Decimal(tb[1]); rate=receipt.get('sample_rate'); samples=receipt.get('duration_samples')
    need(type(rate) is int and rate>0 and type(samples) is int and samples>0 and abs(Decimal(samples)/Decimal(rate)-actual)<=Decimal(1)/Decimal(rate) and abs(money(match.group(1))-actual)<=Decimal('0.002'), 'SFX_SOURCE_DURATION_MISMATCH')

def match_voice_history(s, voice_id, provenance, image_id, image_sha):
    successes=[(key,r) for key,r in s['reservations'].items() if r.get('kind')=='voice' and r.get('logical_id')==voice_id and r.get('status')=='succeeded']
    if not successes: return None
    matches=[(key,r) for key,r in successes if r.get('task_id')==provenance.get('task_id') and r.get('source_image_id')==image_id and r.get('source_image_sha256')==image_sha and r.get('voice_prompt',{}).get('sha256')==provenance.get('voice_prompt_sha256')]
    need(len(matches)==1, 'VOICE_ACTUAL_TASK_HISTORY_MISMATCH:'+voice_id)
    key,record=matches[0]; need(record.get('quality_status') not in ('rejected','superseded'), 'VOICE_TASK_NOT_CURRENT'); ref(record.get('voice_prompt')); ref(record.get('task_evidence')); return key

def production_inventory(s, production):
    planning=professional_inventory(s,s['freeze'],preflight_action='analyze'); rows=planning['entries']
    professional_inventory(s,{'asset_project':production['asset_project'],'prompt_project':production['prompt_project'],'remake_adoption':production.get('remake_adoption') or s['freeze'].get('remake_adoption')},preflight_action='analyze')
    hp=ref(production['asset_handoff']); h=read(hp); pp=ref(production['prompt_project']); project=read(pp); probe=production['ffprobe']; ffmpeg=production['ffmpeg']; ref(probe); ref(ffmpeg)
    report=read(ref(production['prompt_report'])); er=read(ref(production['review_evidence']))
    producer=h.get('producer',{}); need(h.get('protocol')=='drama-flow/1' and h.get('project_id')==s['project_id'] and h.get('mode')=='production' and isinstance(producer,dict) and producer.get('interface')=='drama-flow/1' and producer.get('version'), 'PRODUCTION_ASSET_HANDOFF_REQUIRED')
    pins=production.get('adopted_module_pins',{}); need(set(pins)=={'asset','prompt'} and all(pins[k].get('contract_major')==1 for k in pins), 'ADOPTED_MODULE_PINS_REQUIRED')
    current_asset=s.get('modules',{}).get('asset'); need(current_asset, 'CURRENT_MODULE_PIN_REQUIRED:asset')
    asset_manifest=verify_current_execution_pin('asset',current_asset); need(producer.get('skill') and producer['skill']==asset_manifest.get('package_name'), 'ASSET_PRODUCER_IDENTITY_MISMATCH')
    asset_project=read(ref(production['asset_project'])); novel=asset_profile(s,asset_project)
    need(producer.get('profile')==('novel-direct/1' if novel else None), 'ASSET_PRODUCER_PROFILE_MISMATCH')
    need(h.get('producer',{}).get('version')==pins['asset']['producer_version'] and report.get('version')==pins['prompt']['producer_version'], 'PRODUCER_VERSION_MISMATCH')
    execution=report.get('execution',{}); need(execution.get('manifest_sha256')==pins['prompt']['execution_manifest']['sha256'] and execution.get('revision')==pins['prompt']['execution_revision'], 'PROMPT_EXECUTION_PIN_MISMATCH')
    need(h.get('report',{}).get('status')=='STRUCTURE_PASS' and h['report'].get('errors')==[] and h['report'].get('adapter_sha256')==pins['asset']['producer_file']['sha256'], 'ASSET_PROFESSIONAL_GATE_REQUIRED')
    need(project.get('protocol')=='prompt-generation/1' and project.get('project_id')==s['project_id'] and set(project.get('target_episodes',[]))==set(planning['episodes']), 'PROMPT_PROJECT_SCOPE_REQUIRED')
    script=check_prompt_source(s,pp,project,production.get('remake_adoption') or s['freeze'].get('remake_adoption'),full=True,preflight_action='analyze')
    frozen_prompt=ref(s['freeze']['prompt_project']); fp=read(frozen_prompt); old_script=project_ref(frozen_prompt.parent,fp.get('sources',{}).get('script')); need(digest(script)==digest(old_script), 'ADOPTED_SCRIPT_CHANGED_REQUIRES_SCOPE_REVIEW')
    need(report.get('check_kind')=='prompt_generation' and report.get('stage')=='delivery' and report.get('status')=='PROMPT_RECORDS_CURRENT' and report.get('errors')==[] and report.get('version') and report.get('subject_sha256'), 'PROMPT_DELIVERY_REPORT_REQUIRED')
    need(er.get('project_id')==s['project_id'] and er.get('prompt_project_sha256')==digest(pp) and er.get('prompt_subject_sha256')==report['subject_sha256'] and er.get('prompt_export_sha256')==production['prompt_export']['sha256'] and set(er.get('scope',[]))==set(planning['episodes']) and er.get('reviewer') and er.get('observation') and er.get('open_issues')==[], 'PROMPT_REPORT_BINDING_REQUIRED'); project_ref(Path(production['review_evidence']['path']).resolve().parent,er.get('evidence'))
    rp=project_ref(pp.parent,project.get('resources')); bp=project_ref(pp.parent,project.get('batch')); resources=read(rp); batch=read(bp)
    need(report_checks_file(report,rp) and report_checks_file(report,bp), 'PROMPT_REPORT_INPUTS_MISMATCH')
    ap=ref(production['asset_project']); asset_project=read(ap); need(asset_project.get('project_id')==s['project_id'] and asset_project.get('protocol')=='drama-flow/1', 'ASSET_PROJECT_MISMATCH'); arp=project_ref(ap.parent,asset_project.get('resources'))
    source_matches=[x for x in asset_project.get('sources',[]) if isinstance(x,dict) and x.get('sha256')==digest(script)]; need(source_matches, 'ASSET_ADOPTED_SCRIPT_MISMATCH'); project_ref(ap.parent,source_matches[0])
    need(report_checks_file(h['report'],ap) and report_checks_file(h['report'],arp) and report_checks_recorded_ref(h['report'],pins['asset']['execution_manifest']), 'ASSET_REPORT_INPUTS_MISMATCH')
    need(normalized_refs(h.get('resources'),hp.parent)==normalized_refs(read(arp),arp.parent), 'ASSET_HANDOFF_CONTENT_MISMATCH')
    need(resources.get('project_id')==batch.get('project_id')==s['project_id'], 'PROMPT_PROJECT_RESOURCE_MISMATCH')
    bindings={x.get('resource_id'):x for x in resources.get('code_design',{}).get('bindings',[]) if isinstance(x,dict)}
    prompt_items={x.get('id'):x for x in resources.get('items',[]) if x.get('id')}
    ar=h.get('resources',{}); reqs={r.get('id'):r for r in ar.get('requirements',[]) if r.get('id') and r.get('disposition')!='describe'}; items={r.get('id'):r for r in ar.get('items',[]) if r.get('id')}
    images={r['id']:r for r in rows if r['kind']=='image'}
    need(direct_description_rows(ar.get('requirements',[]),planning['episodes'])==planning['described'], 'DIRECT_DESCRIPTION_CHANGED_REQUIRES_SCOPE_REVIEW')
    need(set(reqs)==set(images), 'ASSET_REQUIREMENT_SCOPE_MISMATCH')
    for rid,row in images.items():
        q=reqs[rid]; binding=bindings.get(row['prompt_resource_id'],{})
        need(q.get('entity_id')==row['entity'] and q.get('state_id')==row['state'] and q.get('producer')==row['owner'] and q.get('prompt_resource_id')==row['prompt_resource_id'] and q.get('formal_prompt_code')==row['code'] and binding.get('code')==row['code'] and binding.get('entity_id')==row['entity'] and binding.get('state_id')==row['state'], 'ASSET_FORMAL_IDENTITY_CHANGED')
        ids=q.get('resource_ids',[]); need(isinstance(ids,list) and len(ids)==1 and ids[0] in items, 'ONE_ADOPTED_IMAGE_REQUIRED:'+rid)
        item=items[ids[0]]; linked=prompt_items.get(row['prompt_resource_id'],{})
        need(linked.get('id')==row['prompt_resource_id'] and linked.get('code')==row['code'] and linked.get('entity_id')==row['entity'] and linked.get('state_id')==row['state'] and linked.get('asset_resource_id')==item.get('id') and linked.get('asset_code')==item.get('code') and linked.get('selection')=='adopted' and linked.get('file',{}).get('sha256')==item.get('file',{}).get('sha256'), 'PROMPT_ASSET_REBIND_REQUIRED:'+rid)
        item=items[ids[0]]; need(item.get('entity_id')==row['entity'] and item.get('state_id')==row['state'] and item.get('selection')=='adopted' and item.get('code') and item.get('version')==row['planned_version'], 'ASSET_ITEM_IDENTITY_OR_VERSION_MISMATCH')
        file=project_ref(hp.parent,item.get('file')); need(file.name==row['target_filename'], 'IMAGE_FILENAME_MISMATCH')
        key='image/1:'+digest(file)+':'+probe['sha256']+':'+file.suffix.lower(); cache=s.setdefault('media_checks',{})
        if key not in cache:
            verify_image_media(probe,file); cache[key]={'kind':'image','file_sha256':digest(file),'ffprobe_sha256':probe['sha256']}
        row['expected_file']={'path':str(file),'sha256':digest(file)}; row['asset_item_id']=item['id']; row['asset_item_code']=item['code']; row['asset_provenance']=copy.deepcopy(item.get('provenance'))
    actual_routes={r.get('id'):r for r in resources.get('voice_routes',[]) if r.get('id')}
    pitems={r.get('id'):r for r in resources.get('items',[]) if r.get('id')}
    voices={r['id']:r for r in rows if r['kind']=='voice'}
    for vid,row in voices.items():
        v=actual_routes.get(vid,{}); need(v.get('entity_id')==row['entity'] and v.get('code')==row['code'] and v.get('state')=='available' and v.get('resource_id') in pitems, 'ADOPTED_VOICE_ROUTE_REQUIRED:'+vid)
        item=pitems[v['resource_id']]; need(item.get('entity_id')==row['entity'] and item.get('kind')=='audio' and item.get('selection')=='adopted' and item.get('code')==row['code'], 'ADOPTED_VOICE_IDENTITY_REQUIRED:'+vid)
        provenance=item.get('provenance',{}); mode=provenance.get('mode'); need(mode in ('image_conditioned','audio_only') and provenance.get('reason'), 'VOICE_ACTUAL_PROVENANCE_REQUIRED:'+vid); project_ref(pp.parent,provenance.get('evidence'))
        if mode=='image_conditioned':
            source=provenance.get('source_image',{}); matches=[r for r in images.values() if r['prompt_resource_id']==source.get('prompt_resource_id') and r['entity']==row['entity']]
            need(len(matches)==1 and source.get('sha256')==matches[0]['expected_file']['sha256'], 'VOICE_ACTUAL_SOURCE_IMAGE_MISMATCH:'+vid); row['dependencies']=[matches[0]['id']]
            match_voice_history(s,vid,provenance,matches[0]['id'],source['sha256'])
        else:
            need(not provenance.get('source_image') and provenance.get('origin') in ('import','synthetic_fixture'), 'VOICE_AUDIO_ONLY_SOURCE_CONFLICT')
            if provenance.get('origin')=='synthetic_fixture': need(item.get('test_fixture') is True and str(s['project_id']).lower().startswith('synthetic'), 'SYNTHETIC_AUDIO_FIXTURE_ONLY')
            need(not any(r['kind']=='voice' and r['logical_id']==vid and r['status']=='succeeded' for r in s['reservations'].values()), 'NEW_VOICE_MUST_USE_ACTUAL_IMAGE_SOURCE')
        file=project_ref(pp.parent,item.get('file')); key='voice-mp3-nonsilent-80/1:'+digest(file)+':'+probe['sha256']+':'+ffmpeg['sha256']; cache=s.setdefault('media_checks',{})
        if key not in cache: verify_voice_media(probe,ffmpeg,file); cache[key]={'kind':'voice','file_sha256':digest(file),'ffprobe_sha256':probe['sha256'],'ffmpeg_sha256':ffmpeg['sha256']}
        row['expected_file']={'path':str(file),'sha256':digest(file)}
    segments=batch.get('segments'); need(isinstance(segments,list) and segments and {x.get('episode') for x in segments}==set(planning['episodes']), 'FULL_PROMPT_SEGMENT_SCOPE_REQUIRED')
    expected={r['prompt_resource_id']:r['id'] for r in images.values()}; unitids=set(); prows=[]
    exported=ref(production['prompt_export'])
    need(exported.suffix.lower() in ('.html','.json','.txt'), 'PROMPT_EXPORT_REQUIRED')
    projections=production.get('segment_files'); need(isinstance(projections,dict) and set(projections)=={x.get('id') for x in segments}, 'EXACT_SEGMENT_PROJECTIONS_REQUIRED')
    render=s.get('renders',{}).get(production.get('render_id')); need(render and render.get('project_sha256')==production['prompt_project']['sha256'] and render.get('export_sha256')==production['prompt_export']['sha256'] and render.get('producer_sha256')==pins['prompt']['producer_file']['sha256'], 'VERIFIED_PROMPT_RENDER_REQUIRED')
    need(ref(render.get('prompt_project'))==pp and ref(render.get('prompt_export'))==exported, 'PROMPT_RENDER_SOURCE_MISMATCH')
    native_report=verify_native_render(s,render)
    require_prompt_episodes(native_report, planning['episodes'])
    need(set(render['files'])=={x.get('id') for x in segments}, 'RENDERED_SEGMENT_SCOPE_MISMATCH')
    speech_units = dialogue_only_source(project, batch)
    described_voices = {vid for vid, route in actual_routes.items()
                        if speech_units is not None and route.get('state') == 'described'}
    for seg in segments:
        sid=seg.get('id'); need(sid and sid not in unitids and isinstance(seg.get('shots'),list) and seg['shots'], 'PROMPT_SEGMENT_ID_AND_SHOTS_REQUIRED'); unitids.add(sid)
        image_ids=set(seg.get('context_resource_ids',[])); voice_ids=set()
        for shot in seg['shots']:
            image_ids.update(shot.get('resource_ids',[])); image_ids.update(shot.get('context_resource_ids',[]))
        for speech in segment_generation_speech(seg, speech_units):
            vv=speech.get('voice_ids') if 'voice_ids' in speech else [speech.get('voice_id')]
            need(isinstance(vv,list) and vv and all(vv), 'SPEECH_VOICE_REFERENCE_REQUIRED')
            voice_ids.update(vv)
        voice_ids.difference_update(described_voices)
        need(image_ids <= set(expected) and voice_ids <= set(voices), 'UNMAPPED_ACTUAL_SEGMENT_DEPENDENCY')
        deps=sorted({expected[x] for x in image_ids}|voice_ids)
        rendered=ref(render['files'][sid]); seconds=prompt_seconds(rendered)
        projection=ref(projections[sid]); need(read(projection)==seg, 'SEGMENT_PROJECTION_MISMATCH:'+sid)
        prows.append({'id':sid,'code':sid,'kind':'prompt','entity':sid,'state':'planned','owner':'system','source_locator':'segments/'+sid,'scope':[seg['episode']],'required':True,'dependencies':deps,'boundaries':[],'expected_file':{'path':str(projection),'sha256':digest(projection)},'rendered_file':{'path':str(rendered),'sha256':digest(rendered)},'seconds':seconds})
    need(len({r['id'] for r in prows}|set(images)|set(voices))==len(prows)+len(images)+len(voices), 'CROSS_INTERFACE_ID_CONFLICT')
    # Adjacent segments are explicit continuity boundaries, not automatic regeneration targets.
    for i,row in enumerate(prows): row['boundaries']=[prows[j]['id'] for j in (i-1,i+1) if 0<=j<len(prows)]
    return {'project_id':s['project_id'],'source_sha256':s['source']['sha256'],'coverage_complete':True,'episodes':planning['episodes'],'entries':list(images.values())+list(voices.values())+prows}

def validate_inventory(s, preflight_action=None):
    fr = s.get('freeze'); need(fr, 'FROZEN_INVENTORY_REQUIRED'); ref(fr['review_evidence'])
    if fr.get('mode')=='remake-preflight':
        pre=s.get('remake_preflight'); need(pre and fr['review_evidence']['sha256']==pre['adoption']['sha256'], 'REMAKE_PREFLIGHT_ADOPTION_MISMATCH')
        remake_preflight(s,ref(pre['project']),pre['adoption'],'prompt')
        return {'episodes':production_scope(intake(s)) or [],'entries':[],'coverage_complete':False,'scope_note':'Source preflight only; no prompt batch has been created.'}
    if fr.get('mode')=='asset-only': return asset_only_inventory(s,fr)
    if fr.get('mode')=='voice-only':
        inv=professional_inventory(s,fr,preflight_action=preflight_action); inv['entries']=[x for x in inv['entries'] if x['kind'] in ('image','voice')]
        return inv
    if fr.get('mode') == 'professional':
        stage=(s.get('repair') or {}).get('stage_freeze')
        if stage: return professional_inventory(s,stage)
        return production_inventory(s,s['production']) if s.get('production') and not s.get('pending_extension') else professional_inventory(s, fr,preflight_action=preflight_action)
    inv = read(ref(fr['file']))
    need(inv.get('project_id') == s['project_id'] and inv.get('source_sha256') == s['source']['sha256'], 'INVENTORY_SOURCE_PROJECT_MISMATCH')
    need(inv.get('coverage_complete') is True and isinstance(inv.get('episodes'), list) and inv['episodes'] and len(set(inv['episodes'])) == len(inv['episodes']), 'INVENTORY_SCOPE_REQUIRED')
    rows = inv.get('entries'); need(isinstance(rows, list) and rows, 'INVENTORY_ENTRIES_REQUIRED')
    ids = set(); codes = set()
    for row in rows:
        need(isinstance(row, dict) and all(row.get(k) for k in ('id','code','kind','entity','state','owner','source_locator')), 'INVENTORY_ENTRY_FIELDS_REQUIRED')
        need(row['id'] not in ids and row['code'] not in codes, 'DUPLICATE_ID_OR_CODE')
        ids.add(row['id']); codes.add(row['code'])
        need(row['kind'] in ('image','voice','prompt') and row['owner'] in ('user','system'), 'BAD_INVENTORY_KIND_OWNER')
        need(isinstance(row.get('required'), bool) and isinstance(row.get('scope'), list) and row['scope'] and set(row['scope']) <= set(inv['episodes']), 'BAD_REQUIREMENT_SCOPE')
        need(isinstance(row.get('dependencies'), list) and isinstance(row.get('boundaries'), list), 'DEPENDENCIES_AND_BOUNDARIES_REQUIRED')
        if row['kind'] == 'image':
            need(row.get('role') in ('principal','supporting','other'), 'IMAGE_ROLE_REQUIRED')
            need(row['owner'] == ('user' if row['role'] in ('principal','supporting') else 'system'), 'IMAGE_OWNER_MISMATCH')
        else: need(row['owner'] == 'system', 'NONIMAGE_SYSTEM_OWNER_REQUIRED')
    need(all(set(r['dependencies'] + r['boundaries']) <= ids for r in rows), 'DANGLING_MAPPING')
    return inv

def check_review(s, artifact_id):
    a = s['artifacts'].get(artifact_id); need(a and not a.get('invalidated'), 'ARTIFACT_MISSING_OR_STALE:' + artifact_id)
    ref(a['file'])
    for dep in a['dependencies']:
        d = s['artifacts'].get(dep); need(d and not d.get('invalidated'), 'DEPENDENCY_MISSING_OR_STALE:' + dep); ref(d['file'])
    r = s['reviews'].get(artifact_id); need(r and r['subject_sha256'] == a['file']['sha256'], 'REVIEW_REQUIRED:' + artifact_id)
    ref(a['stage_evidence']); ref(r['evidence']); independent_reviews(dict(r,author=a['author']), a['file']['sha256'])
    return a

def voice_accent(s):
    record=intake(s); loc=record.get('localization',{}); accent=loc.get('accent')
    need(isinstance(accent,str) and accent.strip(), 'VOICE_ACCENT_REQUIRED')
    decision=project_ref(Path(record.base),loc.get('decision'))
    return {'accent':accent,'decision':{'path':str(decision),'sha256':digest(decision)}}

def check_voice_accent(s, artifact):
    if not s.get('workflow_intake'): return
    binding=artifact.get('accent_binding'); expected=voice_accent(s)
    need(isinstance(binding,dict) and binding.get('accent')==expected['accent'] and binding.get('decision')==expected['decision'], 'VOICE_ACCENT_REVIEW_REQUIRED')
    if binding.get('review'): ref(binding['review'])

def ready(s, require_platform=True):
    need(not s.get('repair'), 'PENDING_LOCAL_REPAIR_REBIND_REQUIRED')
    ref(s['source'])
    if s['settings'].get('authorization'): ref(s['settings']['authorization'])
    inv = validate_inventory(s)
    need(s.get('production'), 'PRODUCTION_SPECIALIST_HANDOFF_REQUIRED')
    need(not s.get('pending_extension'), 'INVENTORY_EXTENSION_PENDING')
    for name in ('asset','prompt'):
        pin=s['modules'].get(name); need(pin and pin.get('contract_major')==1, 'CURRENT_MODULE_PIN_REQUIRED:'+name); verify_current_execution_pin(name,pin)
    need(not s.get('repair'), 'PENDING_LOCAL_REPAIR_REBIND_REQUIRED')
    need(inv.get('coverage_complete') is True, 'COMPLETE_DEPENDENCY_MAPPING_REQUIRED')
    if require_platform: need(s['settings'].get('platform_project_id') and s['settings'].get('platform_kind'), 'PLATFORM_ID_REQUIRED')
    missing = []
    for row in inv['entries']:
        if row['required']:
            try:
                artifact=check_review(s, row['id'])
                if row['kind']=='voice': check_voice_accent(s,artifact)
            except (ValueError, OSError): missing.append(row['id'])
    need(not missing, 'ALL_DRAMA_PREREQUISITES_MISSING:' + ','.join(missing))
    return inv

def verify_existing_media(s, candidate=None):
    record=intake(s); need(record['source_kind']=='existing', 'EXISTING_MEDIA_SOURCE_REQUIRED')
    item=candidate or s.get('existing_media'); need(isinstance(item,dict), 'EXISTING_MEDIA_REGISTRATION_REQUIRED')
    scope=item.get('scope'); episodes=item.get('episodes'); expected=production_scope(record)
    need(isinstance(scope,list) and scope and len(scope)==len(set(scope)) and isinstance(episodes,dict) and set(episodes)==set(scope) and (not expected or episode_scope(scope)==episode_scope(expected)), 'EXISTING_MEDIA_SCOPE_REQUIRED')
    probe=item.get('ffprobe'); ref(probe)
    sources={x['sha256'] for x in record['sources'] if x.get('role') in ('primary','reference')}
    for ep in scope:
        video=ref(episodes[ep]); need(episodes[ep]['sha256'] in sources, 'EXISTING_MEDIA_INTAKE_SOURCE_MISMATCH:'+ep)
        streams=probe_media(probe,video,'video'); probe_media(probe,video,'audio')
        if s['settings'].get('require_hd') is True and 'final' in record['goals']:
            need(any(x.get('codec_type')=='video' and min(x.get('width',0),x.get('height',0))>=720 for x in streams), 'EXISTING_HD_MEDIA_REQUIRED:'+ep)
    subject=semantic_hash({'project_id':s['project_id'],'scope':scope,'episodes':episodes})
    review=read(ref(item.get('review')))
    need(review.get('project_id')==s['project_id'] and review.get('scope')==scope and review.get('subject_sha256')==subject and review.get('evidence_kind')=='actual_view_listen' and review.get('observation') and review.get('open_issues')==[], 'EXISTING_MEDIA_REVIEW_REQUIRED')
    ref(review.get('evidence')); independent_reviews(review,subject)
    return item

def verify_text_handoff(s, goal, entry, purpose='delivery', readonly=False):
    action='localize' if goal=='localization' else 'script'; record=intake(s,'analyze' if readonly else action)
    if record['source_kind']=='video':
        pre=s.get('remake_preflight'); need(pre, 'REMAKE_ANALYSIS_PREFLIGHT_REQUIRED')
        remake_preflight(s,ref(pre['project']),pre['adoption'],'analyze' if readonly else action,stage='analysis')
    if purpose=='prerequisite':
        mode=record.get('localization',{}).get('mode')
        need((goal=='script' and (mode=='adapt' or record['source_kind']=='video')) or (goal=='localization' and mode in ('preserve','relocate')), 'TEXT_PREREQUISITE_NOT_ALLOWED')
    project_path,checker=text_checker(s); handoff=ref(entry.get('handoff'))
    result=subprocess.run([sys.executable,'-B',str(checker),'check','--project',str(project_path),'--handoff',str(handoff),'--goal',goal,'--purpose',purpose,'--action','analyze' if readonly else 'execute'],capture_output=True,text=True,encoding='utf8',env=dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONUTF8='1'),timeout=120)
    need(result.returncode==0, 'TEXT_PROFESSIONAL_CHECK_FAILED:'+result.stdout[:500]+result.stderr[:500])
    report=json.loads(result.stdout); need(report.get('status')=='PASS', 'TEXT_PROFESSIONAL_CHECK_FAILED')
    return {'goal':goal,'purpose':purpose,'professional_status':report['status'],'scope':record['scope'],'output_path':report['output_path'],'output_sha256':report['output_sha256'],'semantic_review_performed_by_tool':False}

def verify_existing_asset_link(s, entry, asset_project, resource, manifest, pin):
    """Check the current handoff against the unchanged native image consumers."""
    project=read(asset_project); table=read(resource)
    prompt_path=ref(entry.get('existing_prompt_project')); prompt=read(prompt_path)
    handoff_path=ref(entry.get('asset_handoff')); handoff=read(handoff_path)
    scope=entry['scope']
    script=project_ref(prompt_path.parent,prompt.get('sources',{}).get('script'))
    need(any(project_ref(asset_project.parent,x)==script for x in project['sources']), 'ASSET_ADOPTED_SCRIPT_MISMATCH')
    producer=handoff.get('producer',{}); report=handoff.get('report',{})
    adapters=[x['sha256'] for x in manifest['files'] if x['path']=='scripts/asset_flow.py']
    need(handoff.get('protocol')=='drama-flow/1' and handoff.get('project_id')==s['project_id']
         and handoff.get('mode')=='production' and producer.get('skill')==manifest.get('package_name')
         and producer.get('version')==pin['producer_version'] and producer.get('interface')=='drama-flow/1'
         and producer.get('profile')==('novel-direct/1' if asset_profile(s,project) else None),
         'EXISTING_ASSET_PRODUCER_MISMATCH')
    batch=project_ref(asset_project.parent,project.get('batch'))
    need(report.get('status')=='STRUCTURE_PASS' and report.get('check_kind')=='asset_flow'
         and report.get('mode')=='production' and report.get('project_id')==s['project_id']
         and report.get('errors')==[] and adapters==[report.get('adapter_sha256')]
         and all(report_checks_file(report,p) for p in (asset_project,resource,batch))
         and report_checks_recorded_ref(report,pin['execution_manifest']),
         'EXISTING_ASSET_REPORT_MISMATCH')
    for key,value,base in (('project',project,asset_project.parent),('resources',table,resource.parent),('batch',read(batch),batch.parent)):
        need(normalized_refs(handoff.get(key),handoff_path.parent)==normalized_refs(value,base),
             'EXISTING_ASSET_HANDOFF_MISMATCH:'+key)

    prompt_table=read(project_ref(prompt_path.parent,prompt.get('resources')))
    need(prompt_table.get('project_id')==table.get('project_id')==s['project_id']
         and prompt_table.get('protocol')=='prompt-generation/1' and table.get('protocol')=='drama-flow/1',
         'EXISTING_PROMPT_RESOURCE_MISMATCH')
    requirements=table['requirements']; described=direct_description_rows(requirements,scope)
    image_kinds={'character','animal','scene','prop','group'}
    asset_rows=table['items']
    prompt_rows=[x for x in prompt_table['items'] if x.get('kind') in image_kinds]
    binding_rows=prompt_table['code_design']['bindings']
    asset_items={x['id']:x for x in asset_rows}
    prompt_items={x['id']:x for x in prompt_rows}
    bindings={x['resource_id']:x for x in binding_rows if x['kind'] in image_kinds}
    need(len({x['id'] for x in requirements})==len(requirements), 'DUPLICATE_REQUIREMENT_ID')
    need(len(asset_items)==len(asset_rows) and len(prompt_items)==len(prompt_rows)
         and len({x['resource_id'] for x in binding_rows})==len(binding_rows), 'EXISTING_ASSET_DUPLICATE_IDS')
    prompt_batch=read(project_ref(prompt_path.parent,prompt.get('batch')))
    usage={pid:set() for pid in prompt_items}
    for segment in prompt_batch['segments']:
        episode=segment['episode']
        need(episode in scope, 'EXISTING_ASSET_SCOPE_MISMATCH')
        ids=set(segment.get('context_resource_ids',[]))
        for shot in segment['shots']:
            ids.update(shot.get('resource_ids',[])+shot.get('context_resource_ids',[]))
        for pid in ids & usage.keys(): usage[pid].add(episode)
    used_asset=set(); used_prompt=set(); additional_uses=[]
    for req in requirements:
        if req.get('disposition')=='describe': continue
        ids=req.get('resource_ids'); pid=req.get('prompt_resource_id'); episodes=req.get('episodes')
        need(isinstance(episodes,list) and episodes and set(episodes)<=set(scope), 'EXISTING_ASSET_REQUIREMENT_SCOPE')
        need(isinstance(ids,list) and len(ids)==1 and ids[0] in asset_items and pid in prompt_items and pid in bindings
             and ids[0] not in used_asset and pid not in used_prompt, 'EXISTING_ASSET_IMAGE_MAPPING_REQUIRED')
        item=asset_items[ids[0]]; linked=prompt_items[pid]; binding=bindings[pid]
        need(all(req.get(k) and item.get(k)==linked.get(k)==binding.get(k)==req[k] for k in ('entity_id','state_id','kind')),
             'EXISTING_ASSET_IMAGE_IDENTITY_MISMATCH:'+req['id'])
        code=req['formal_prompt_code']; version=req['planned_version']
        need(item.get('selection')==linked.get('selection')=='adopted' and item['id']==linked.get('asset_resource_id')
             and item.get('code') and item['code']==linked.get('asset_code') and linked.get('code')==binding.get('code')==code
             and item.get('version')==linked.get('version')==binding.get('version')==version,
             'EXISTING_ASSET_IMAGE_VERSION_MISMATCH:'+req['id'])
        asset_file=project_ref(resource.parent,item.get('file'))
        prompt_file=project_ref(prompt_path.parent,linked.get('file'))
        binding_file=project_ref(prompt_path.parent,binding.get('file'))
        need(item['file']['sha256']==linked['file']['sha256']==binding['file']['sha256'],
             'EXISTING_ASSET_IMAGE_BYTES_MISMATCH:'+req['id'])
        name=code+'_'+req['short_name']+'_'+version+req['planned_extension']
        need(asset_file.name==prompt_file.name==binding_file.name==binding.get('planned_filename')==name,
             'EXISTING_ASSET_IMAGE_FILENAME_MISMATCH:'+req['id'])
        extra=sorted(usage[pid]-set(episodes))
        if extra:
            additional_uses.append({'prompt_resource_id':pid,'code':code,'episodes':extra})
        used_asset.add(ids[0]); used_prompt.add(pid)
    need(used_asset==set(asset_items) and used_prompt==set(prompt_items)==set(bindings)
         and not prompt_table.get('pending_images'), 'EXISTING_ASSET_IMAGE_COVERAGE_MISMATCH')
    return {'status':'EXISTING_ASSET_LINK_VERIFIED','images':len(used_asset),'describe':len(described),'scope':scope,
            'additional_native_uses':additional_uses,'unused_prompt_resource_ids':sorted(pid for pid,episodes in usage.items() if not episodes)}

def verify_goal(s, goal, entry, readonly=False):
    record=intake(s)
    if not (readonly and goal in ('localization','script')): need(goal in record['goals'], 'GOAL_NOT_SELECTED')
    if goal in ('localization','script'): return verify_text_handoff(s,goal,entry,readonly=readonly)
    if goal=='post':
        if record['source_kind']=='existing': inputs=verify_existing_media(s)
        else:
            inv=ready(s); ids=require_raw(s); kind='hd' if s['settings'].get('require_hd') else 'video'
            inputs={'scope':inv['episodes'],'episodes':{sid:s['raw'][sid][kind]['file'] for sid in sorted(ids)},'ffprobe':s['production']['ffprobe']}
        scope=entry.get('scope'); outputs=entry.get('outputs')
        need(scope==inputs['scope'] and isinstance(outputs,dict) and set(outputs)==set(scope), 'GOAL_SCOPE_MISMATCH')
        for ep in scope:
            media=ref(outputs[ep]); probe_media(inputs['ffprobe'],media,'video'); probe_media(inputs['ffprobe'],media,'audio')
        subject=semantic_hash({'goal':goal,'project_id':s['project_id'],'inputs':inputs['episodes'],'scope':scope,'outputs':outputs})
        review=read(ref(entry.get('review')))
        need(review.get('project_id')==s['project_id'] and review.get('goal')==goal and review.get('scope')==scope and review.get('subject_sha256')==subject and review.get('evidence_kind')=='actual_view_listen' and review.get('observation') and review.get('open_issues')==[], 'GOAL_REVIEW_BINDING_REQUIRED')
        ref(review.get('evidence')); independent_reviews(review,subject)
        return {'goal':goal,'subject_sha256':subject,'scope':scope,'professional_status':'MEDIA_STREAMS_VERIFIED'}
    need(goal in ('assets','prompts'), 'GOAL_PROFESSIONAL_VALIDATOR_NOT_AVAILABLE:'+str(goal))
    project_path=ref(entry.get('project')); project=read(project_path)
    need(project.get('project_id')==s['project_id'], 'GOAL_PROJECT_INTAKE_MISMATCH'); match_specialist_intake(s,project_path,project)
    scope=entry.get('scope'); expected=production_scope(record)
    need(isinstance(scope,list) and scope and len(set(scope))==len(scope) and set(scope)==set(project.get('target_episodes',[])) and (not expected or episode_scope(scope)==episode_scope(expected)), 'GOAL_SCOPE_MISMATCH')
    outputs=entry.get('outputs'); need(isinstance(outputs,list) and outputs, 'GOAL_OUTPUTS_REQUIRED')
    for item in outputs: ref(item)
    name='asset' if goal=='assets' else 'prompt'; pin=s['modules'].get(name)
    need(pin and pin.get('contract_major')==1, 'CURRENT_MODULE_PIN_REQUIRED:'+name)
    existing=record['source_kind']=='existing'
    manifest=verify_current_execution_pin(name,pin)
    if not (existing and goal=='prompts'):
        root=Path(pin['execution_manifest']['path']).resolve().parent
        script_name='asset_plan.py' if goal=='assets' else 'prompt_workflow.py'
        matches=[x for x in manifest['files'] if Path(x.get('path','')).name==script_name]
        need(len(matches)==1, 'GOAL_CHECKER_NOT_IN_MANIFEST'); checker=(root/matches[0]['path']).resolve()
        need(checker.is_file() and digest(checker)==matches[0]['sha256'], 'GOAL_CHECKER_CHANGED')
        args=[sys.executable,'-B',str(checker),'check','--project',str(project_path)]
        args+=['--action','deliver'] if goal=='assets' else ['--stage','delivery']
        result=subprocess.run(args,capture_output=True,text=True,encoding='utf8',env=dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONUTF8='1'),timeout=PROMPT_FULL_RUN_TIMEOUT if goal=='prompts' and project.get('config',{}).get('shot_design_contract')=='ten-column/1' else 120)
        need(result.returncode==0, 'GOAL_PROFESSIONAL_CHECK_FAILED:'+result.stdout[:500]+result.stderr[:500])
        report=json.loads(result.stdout); expected_status='ASSET_DELIVERY_RECORDS_CURRENT' if goal=='assets' else 'PROMPT_RECORDS_CURRENT'
        need(report.get('status')==expected_status and report.get('errors')==[], 'GOAL_PROFESSIONAL_CHECK_FAILED')
    existing_link=None
    if goal=='assets':
        existing_prompt=ref(entry.get('existing_prompt_project')) if existing else None
        check_asset_sources(s,project_path,project,existing_prompt)
        resource=project_ref(project_path.parent,project.get('resources'))
        need(any(ref(x)==resource for x in outputs) and report_checks_file(report,resource), 'GOAL_ASSET_OUTPUT_BINDING_REQUIRED')
        if existing:
            handoff=ref(entry.get('asset_handoff'))
            need(any(ref(x)==handoff for x in outputs), 'GOAL_ASSET_HANDOFF_OUTPUT_REQUIRED')
            existing_link=verify_existing_asset_link(s,entry,project_path,resource,manifest,pin)
            prompts=s.get('goals',{}).get('prompts')
            if prompts and (readonly or not {'assets','prompts'}<=set(record['goals'])): need(ref(prompts['project'])==existing_prompt, 'EXISTING_HANDOFF_PROMPT_PROJECT_MISMATCH')
        table=read(resource); requirements={x['id']:x for x in table.get('requirements',[]) if isinstance(x,dict) and x.get('id')}
        items={x['id']:x for x in table.get('items',[]) if isinstance(x,dict) and x.get('id')}
        for rid,reservation in s['reservations'].items():
            if reservation.get('kind')!='image': continue
            need(reservation.get('status')!='reserved', 'UNRESOLVED_SUBMISSION_BLOCKS_GOAL')
            if reservation.get('status')=='succeeded' and reservation.get('quality_status') not in ('rejected','superseded'):
                key=reservation['logical_id']; artifact=check_review(s,key); need(artifact.get('reservation_id')==rid, 'GOAL_IMAGE_TASK_BINDING_REQUIRED:'+key)
                actual=requirements.get(key,{}).get('resource_ids',[])
                need(any(x in items and items[x].get('file',{}).get('sha256')==artifact['file']['sha256'] for x in actual), 'GOAL_IMAGE_OUTPUT_BINDING_REQUIRED:'+key)
    else:
        script=check_prompt_source(s,project_path,project,entry.get('remake_adoption'),full=True,preflight_action='analyze'); intake(s,expected_source=script)
        render=s.get('renders',{}).get(entry.get('render_id'))
        need(render and render['project_sha256']==digest(project_path) and ref(render.get('prompt_project'))==project_path and any(ref(x)==ref(render.get('prompt_export')) for x in outputs), 'GOAL_VERIFIED_RENDER_REQUIRED')
        if existing:
            assets=s.get('goals',{}).get('assets')
            if assets and (readonly or not {'assets','prompts'}<=set(record['goals'])): need(ref(assets.get('existing_prompt_project'))==project_path, 'EXISTING_HANDOFF_PROMPT_PROJECT_MISMATCH')
            report,prompt_pin=verify_native_render(s,render,existing=True,include_execution=True)
        else:
            native_report,prompt_pin=verify_native_render(s,render,include_execution=True)
        if existing:
            native_report=report
        require_prompt_episodes(native_report, scope)
        for f in render['files'].values(): ref(f)
    subject_fields={'goal':goal,'project_id':s['project_id'],'source_sha256':s['source']['sha256'],'project_sha256':digest(project_path),'scope':scope,'outputs':outputs}
    if existing_link is not None:
        subject_fields['existing_prompt_project_sha256']=digest(existing_prompt)
    if existing and goal=='prompts':
        recorded_state=read(ref(render.get('prompt_state')))
        subject_fields.update(prompt_state_sha256=render['prompt_state']['sha256'],
                              prompt_execution_manifest_sha256=recorded_state['execution_identity']['manifest_sha256'])
    subject=semantic_hash(subject_fields)
    review=read(ref(entry.get('review')))
    need(review.get('project_id')==s['project_id'] and review.get('goal')==goal and review.get('subject_sha256')==subject and review.get('scope')==scope and review.get('observation') and review.get('open_issues')==[], 'GOAL_REVIEW_BINDING_REQUIRED')
    ref(review.get('evidence')); independent_reviews(review,subject)
    result={'goal':goal,'subject_sha256':subject,'professional_status':report['status'],'scope':scope}
    if existing_link is not None: result['existing_asset_link']=existing_link
    if goal=='prompts':
        if native_report.get('creative_review'):
            result['creative_review']=native_report['creative_review']
        formal=s['modules']['prompt']
        same=all(prompt_pin.get(k)==formal.get(k) for k in ('producer_version','execution_revision')) and prompt_pin['execution_manifest']['sha256']==formal['execution_manifest']['sha256']
        result['prompt_execution']={'execution_manifest':copy.deepcopy(prompt_pin['execution_manifest']),'producer_version':prompt_pin['producer_version'],
                                    'execution_revision':prompt_pin['execution_revision'],'matches_formal_pin':same,
                                    'kind':'current_formal' if same else 'frozen_existing'}
    return result

def verify_final(state, d):
    s=copy.deepcopy(state)
    need(not s.get('paused'), 'PROJECT_PAUSED')
    creation_gate(s,'finalize',d)
    for name in ('asset','prompt'):
        pin=s['modules'].get(name)
        if pin: verify_current_execution_pin(name,pin)
    if s['settings'].get('require_hd') is False: verify_no_hd_decision(s)
    existing=intake(s)['source_kind']=='existing'; existing_inputs=verify_existing_media(s) if existing else None
    inv={'episodes':existing_inputs['scope']} if existing else ready(s)
    if existing: s['production']={'ffprobe':copy.deepcopy(existing_inputs['ffprobe'])}
    need(set(d.get('scope',[])) == set(inv['episodes']), 'FINAL_SCOPE_INCOMPLETE')
    outputs = d.get('outputs',{}); need(set(outputs) == set(inv['episodes']), 'FINAL_OUTPUT_SCOPE_INCOMPLETE')
    for ep, files in outputs.items():
        sfx=s.get('sfx',{}).get(ep); need(sfx and ref(sfx['mixed_video']) and ref(sfx['manifest'] if sfx.get('mode')=='existing' else sfx['receipt']) and ref(sfx['review_evidence']), 'EPISODE_SFX_HANDOFF_REQUIRED:'+ep)
        need(sfx['mixed_video']['sha256']==files.get('mp4',{}).get('sha256'), 'FINAL_SFX_VIDEO_MISMATCH:'+ep)
        need(set(files) == {'mp4','srt','ass'}, 'MP4_SRT_ASS_REQUIRED:' + ep)
        for suffix, f in files.items(): need(ref(f).suffix.lower() == '.'+suffix, 'OUTPUT_EXTENSION_MISMATCH')
        probe_media(s['production']['ffprobe'],ref(files['mp4']),'video'); probe_media(s['production']['ffprobe'],ref(files['mp4']),'audio')
        srt=ref(files['srt']).read_text(encoding='utf-8-sig'); ass=ref(files['ass']).read_text(encoding='utf-8-sig')
        need('-->' in srt and '[Events]' in ass and 'Dialogue:' in ass, 'SUBTITLE_CONTENT_REQUIRED:'+ep)
    qa = d.get('qa',{}); need(qa.get('scope') == inv['episodes'] and qa.get('observation') and qa.get('reviewer') and qa.get('evidence_kind') == 'actual_view_listen', 'FULL_SCOPE_ACTUAL_MEDIA_QA_REQUIRED'); ref(qa.get('evidence'))
    checks=qa.get('episode_checks',{}); need(set(checks)==set(inv['episodes']), 'FULL_EPISODE_MEDIA_QA_REQUIRED')
    for ep in inv['episodes']:
        check=checks[ep]; need(check.get('subtitles_seen') is True and check.get('sfx_heard') is True and check.get('no_bgm') is True and check.get('observation') and check.get('mp4_sha256')==outputs[ep]['mp4']['sha256'] and check.get('srt_sha256')==outputs[ep]['srt']['sha256'] and check.get('ass_sha256')==outputs[ep]['ass']['sha256'], 'EPISODE_FINAL_QA_REQUIRED:'+ep)
    subject=hashlib.sha256(json.dumps(outputs,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode('utf8')).hexdigest(); need(qa.get('subject_sha256')==subject, 'FINAL_QA_OUTPUT_BINDING_REQUIRED'); independent_reviews(qa,subject)
    segment_ids=set() if existing else require_raw(s)
    if not existing:
        need(segment_ids<=set(s.get('bindings',{})), 'NATIVE_BINDING_REQUIRED')
        for sid in segment_ids: validate_binding(s,s['bindings'][sid],sid)
    assembly=read(ref(d.get('assembly_evidence'))); need(assembly.get('project_id')==s['project_id'] and set(assembly.get('scope',[]))==set(inv['episodes']) and assembly.get('kind')=='ffmpeg' and assembly.get('timeline',{}).get('timebase')=='locked_edit' and assembly.get('reviewer') and assembly.get('observation') and assembly.get('open_issues')==[], 'ASSEMBLY_FFMPEG_EVIDENCE_REQUIRED')
    raw_kind='hd' if s['settings'].get('require_hd') is True else 'video'; raw_sha={ep:f['sha256'] for ep,f in existing_inputs['episodes'].items()} if existing else {sid:s['raw'][sid][raw_kind]['file']['sha256'] for sid in segment_ids}; need(assembly.get('raw_sha256')==raw_sha, 'ASSEMBLY_RAW_VIDEO_BINDING_REQUIRED')
    presfx={ep:(s['sfx'][ep]['mixed_video']['sha256'] if s['sfx'][ep].get('mode')=='existing' else read(ref(s['sfx'][ep]['receipt']))['final_video_sha256']) for ep in inv['episodes']}; need(assembly.get('pre_sfx_sha256')==presfx, 'ASSEMBLY_SFX_SOURCE_BINDING_REQUIRED')
    ref(assembly['timeline'].get('file')); ref(assembly.get('manifest')); ref(assembly.get('execution_report')); ref(assembly.get('evidence')); ref(d.get('sfx_evidence'))
    return inv['episodes']

def selected_goal_status(s, final_candidate=None):
    try: record=intake(s)
    except (ValueError,OSError,KeyError,ImportError) as exc:
        return {'complete':False,'goals':{},'blockers':['INTAKE_REQUIRED_FOR_NEW_GOAL:'+str(exc)]}
    result={}; blockers=[]; details={}
    for goal in record['goals']:
        try:
            if goal in ('assets','prompts','post','localization','script'):
                verified=verify_goal(s,goal,s.get('goals',{}).get(goal,{}),readonly=True)
                if goal=='prompts': details[goal]={'prompt_execution':verified['prompt_execution']}
            elif goal=='binding':
                inv=ready(s); ids={r['id'] for r in inv['entries'] if r['kind']=='prompt' and r['required']}
                need(ids and ids<=set(s['bindings']), 'NATIVE_BINDING_REQUIRED')
                for sid in ids: validate_binding(s,s['bindings'][sid],sid)
            elif goal=='materials':
                registered = {'image': 0, 'voice': 0, 'prompt': 0}
                for artifact in s.get('artifacts', {}).values():
                    kind = artifact.get('kind')
                    if kind in registered and not artifact.get('invalidated'):
                        registered[kind] += 1
                details[goal] = {
                    'planning_mode': (s.get('freeze') or {}).get('mode'),
                    'registered_artifacts': registered,
                    'registered_prompt_exports': len(s.get('renders', {})),
                    'production_handoff_registered': bool(s.get('production')),
                }
                ready(s, require_platform=False)
            elif goal=='voice_samples': verify_voice_samples(s)
            elif goal in ('video','hd'): ready(s); require_raw(s,kind=goal)
            elif goal=='final':
                final=final_candidate if final_candidate is not None else s.get('finished')
                need(final, 'FINAL_NOT_FINISHED')
                verify_final(s,final)
            else: raise ValueError('GOAL_PROFESSIONAL_VALIDATOR_NOT_AVAILABLE:'+goal)
            result[goal]='complete'
        except (ValueError,OSError,KeyError,TypeError,subprocess.TimeoutExpired) as exc:
            result[goal]='blocked'; blockers.append(goal+':'+str(exc))
    return {'complete':not blockers,'goals':result,'blockers':blockers,'details':details,
            'binding_in_scope':'binding' in intake_api().allowed_actions(record)}

def verify_voice_samples(s):
    intake(s)
    need((s.get('freeze') or {}).get('mode') in ('voice-only','professional'), 'VOICE_PLANNING_FREEZE_REQUIRED')
    inv=validate_inventory(s,preflight_action='analyze'); voices=[x for x in inv['entries'] if x['kind']=='voice' and x.get('required')]
    need(voices, 'VOICE_ROUTES_REQUIRED')
    for name in ('asset','prompt'):
        pin=s['modules'].get(name); need(pin and pin.get('contract_major')==1, 'CURRENT_MODULE_PIN_REQUIRED:'+name); verify_current_execution_pin(name,pin)
    pp=ref(s['freeze']['prompt_project']); project=read(pp); baseline=read(project_ref(pp.parent,project['resources']))
    originals={x.get('id'):x for x in baseline.get('voice_routes',[])}
    for row in voices:
        artifact=check_review(s,row['id']); check_voice_accent(s,artifact); verify_voice_media(artifact.get('ffprobe'),artifact.get('ffmpeg'),ref(artifact['file']))
        current=voice_source_from_item(s,row,artifact,preflight_action='analyze'); need(current==artifact.get('voice_source'), 'VOICE_PROVENANCE_CHANGED:'+row['id'])
        resources=read(ref(current['audio_resources'])); actual=next((x for x in resources.get('voice_routes',[]) if x.get('id')==row['id']),None); old=originals.get(row['id'])
        need(actual and old and actual.get('design')==old.get('design'), 'VOICE_DESIGN_CHANGED:'+row['id'])
    return {'status':'VOICE_SAMPLES_CURRENT','scope':inv['episodes'],'voices':[x['id'] for x in voices]}

def inspect_professional_map(s, d):
    """Read two specialist files; report unmapped rows, never certify production."""
    asset_project = ref(d.get('asset_project'))
    project = read(asset_project)
    need(project.get('protocol') == 'drama-flow/1' and project.get('project_id') == s['project_id'], 'ASSET_PROJECT_PROTOCOL_OR_ID_MISMATCH')
    novel=asset_profile(s,project); cast_plan=cast_plan_selected(s)
    resource_ref = project.get('resources', {})
    need(resource_ref.get('path') and resource_ref.get('sha256'), 'ASSET_RESOURCES_REFERENCE_REQUIRED')
    candidate = Path(resource_ref['path'])
    asset_resources = ref({'path':str(candidate if candidate.is_absolute() else asset_project.parent / candidate), 'sha256':resource_ref['sha256']})
    assets = read(asset_resources); prompt = read(ref(d.get('prompt_resources')))
    need(assets.get('protocol') == 'drama-flow/1' and assets.get('project_id') == s['project_id'] and prompt.get('project_id') == s['project_id'], 'RESOURCES_PROJECT_MISMATCH')
    requirements = assets.get('requirements'); need(isinstance(requirements,list) and requirements, 'ASSET_REQUIREMENTS_REQUIRED')
    planned = prompt.get('pending_images', []) + prompt.get('items', [])
    by_id = {x.get('id'):x for x in planned if x.get('id')}
    need(len(by_id)==len(planned), 'PROMPT_RESOURCE_IDS_NOT_UNIQUE')
    bindings = prompt.get('code_design',{}).get('bindings',[])
    need(isinstance(bindings,list), 'PROMPT_CODE_DESIGN_REQUIRED')
    bound = {x.get('resource_id') for x in bindings if isinstance(x,dict)}
    actual = {x.get('id'):x for x in assets.get('items',[]) if x.get('id')}
    issues = []; links = []
    for req in requirements:
        if req.get('disposition')=='describe': continue
        need(all(req.get(x) for x in ('id','entity_id','state_id','source_locator','producer')), 'REQUIREMENT_IDENTITY_REQUIRED')
        need(req['producer'] in ('user','system'), 'REQUIREMENT_OWNER_REQUIRED')
        if (novel or cast_plan) and req.get('role_tier') in ('lead','major_supporting'): need(req['producer']=='user', 'USER_IMAGE_OWNER_REQUIRED')
        ids = req.get('resource_ids',[]); need(isinstance(ids,list), 'RESOURCE_LINKS_REQUIRED')
        wanted = req.get('prompt_resource_id'); matched = [by_id[wanted]] if wanted in by_id else []
        if len(matched) != 1:
            issues.append({'requirement_id':req['id'],'reason':'EXPLICIT_PROMPT_RESOURCE_LINK_MISSING_OR_AMBIGUOUS'}); continue
        item = matched[0]
        if item.get('entity_id') != req['entity_id'] or item.get('state_id') != req['state_id'] or not item.get('code') or item['id'] not in bound:
            issues.append({'requirement_id':req['id'],'reason':'IDENTITY_OR_CODE_BINDING_MISMATCH'}); continue
        resource_items = [actual[k] for k in ids if k in actual]
        links.append({'requirement_id':req['id'],'entity_id':req['entity_id'],'state_id':req['state_id'],'prompt_resource_id':item['id'],'prompt_code':item['code'], 'asset_items':[{'id':x['id'],'code':x.get('code'),'version':x.get('version'),'file':x.get('file')} for x in resource_items]})
    return {'status':'NEEDS_SPECIALIST_REVIEW','links':links,'issues':issues,'note':'Read-only diagnostic, not a freeze or approval; requirements, voice/segment scope, evidence and dependency completeness remain unverified.'}

def native_video_model(value):
    name = str(value).replace(' ', '').lower()
    return '九梦2.5pro' if name == '9梦2.5pro' else name

def default_video_quality(segment):
    scope = segment.get('scope')
    need(segment.get('kind') == 'prompt' and isinstance(scope, list) and len(scope) == 1
         and isinstance(scope[0], str) and re.fullmatch('[0-9]+', scope[0]) and int(scope[0]) > 0,
         'PROMPT_PRODUCTION_EPISODE_REQUIRED')
    return '720p' if episode_scope(scope) == {'01'} else '480p'


def validate_binding(s, binding, target=None):
    inv=validate_inventory(s); receipt=read(ref(binding['receipt'])); review=read(ref(binding['review']))
    segments={r['id']:r for r in inv['entries'] if r['kind']=='prompt'}; allrows={r['id']:r for r in inv['entries']}
    need(receipt.get('project_id')==s['project_id'] and receipt.get('platform_project_id')==s['settings'].get('platform_project_id'), 'PLATFORM_BINDING_TARGET_MISMATCH')
    units=receipt.get('segments'); need(isinstance(units,list) and units and len({u.get('id') for u in units})==len(units) and {u.get('id') for u in units}<=set(segments), 'NATIVE_SEGMENT_SCOPE_MISMATCH')
    need(target is None or target in {u['id'] for u in units}, 'NATIVE_TARGET_NOT_IN_RECEIPT')
    for unit in units:
        if target is not None and unit['id']!=target: continue
        need(unit.get('series_id') and unit.get('storyboard_id') and unit.get('readback') is True, 'NATIVE_TARGET_READBACK_REQUIRED'); ref(unit.get('evidence'))
        duration = unit.get('seconds')
        duration_matches = duration == '智能时长' or (
            type(duration) is int and duration == segments[unit['id']]['seconds']
        )
        quality = str(unit.get('quality', '')).lower()
        registered = (s.get('bindings', {}).get(unit['id']) == binding or
                      any(x.get('segment')==unit['id'] and x.get('binding')==binding for x in s.get('binding_history',[])))
        # Preserve registered 480p evidence; new video reservations still require the current default.
        quality_matches = (registered and quality == '480p') or quality == default_video_quality(segments[unit['id']])
        need(native_video_model(unit.get('model')) == '九梦2.5pro'
             and quality_matches
             and duration_matches and money(unit.get('quoted_cost')) > 0,
             'NATIVE_GENERATION_SETTINGS_MISMATCH')
        ref(unit.get('settings_evidence'))
        saved=ref(unit.get('saved_prompt')); need(digest(saved)==segments[unit['id']]['rendered_file']['sha256'] and unit.get('prompt_projection_sha256')==segments[unit['id']]['expected_file']['sha256'], 'NATIVE_PROMPT_READBACK_MISMATCH')
        deps=segments[unit['id']]['dependencies']; refs=unit.get('references')
        if intake(s)['source_kind']=='video':
            ppath,project,_,_,checker=remake_media_context(s)
            plans=project.get('remake',{}).get('temporal_references',{})
            need(isinstance(plans,dict), 'TEMPORAL_REFERENCE_PLAN_INVALID')
            temporal=checker.validate_temporal_reference(plans.get(unit['id']),unit.get('temporal_reference'),ppath.parent,ref(binding['receipt']).parent)
            if temporal.get('native_bound'):
                need(unit.get('model_id')==unit['temporal_reference']['model_id'], 'TEMPORAL_REFERENCE_REQUEST_MODEL_MISMATCH')
        need(isinstance(refs,list) and len(refs)==len(deps) and {x.get('id') for x in refs}==set(deps), 'NATIVE_REFERENCE_COVERAGE_MISMATCH:'+unit['id'])
        for node in refs:
            row=allrows[node['id']]; a=check_review(s,node['id'])
            need(node.get('code')==row['code'] and node.get('entity')==row['entity'] and node.get('native_id') and node.get('file_sha256')==a['file']['sha256'] and node.get('readback') is True, 'NATIVE_REFERENCE_IDENTITY_MISMATCH:'+node['id']); ref(node.get('evidence'))
    need(review.get('project_id')==s['project_id'] and review.get('subject_sha256')==binding['receipt']['sha256'] and set(review.get('scope',[]))=={u['id'] for u in units} and review.get('evidence_kind')=='native_node' and review.get('observation'), 'NATIVE_INDEPENDENT_REVIEW_REQUIRED')
    ref(review.get('evidence')); independent_reviews(review,binding['receipt']['sha256'])
    return receipt

def supersede_raw(s, sid, evidence):
    for kind, record in s.get('raw',{}).get(sid,{}).items():
        r=s['reservations'].get(record.get('reservation_id')); need(r and r.get('status')=='succeeded' and r.get('quality_status')=='adopted', 'RAW_RESERVATION_HISTORY_MISMATCH')
        r['quality_history']={'previous':'adopted','qa':copy.deepcopy(record['qa']),'file':copy.deepcopy(record['file']),'superseded_evidence':copy.deepcopy(evidence)}; r['quality_status']='superseded'
    s['raw'].pop(sid,None)

def supersede_asset(s, key, evidence):
    artifact=s.get('artifacts',{}).get(key)
    if not artifact or artifact.get('kind') not in ('image','voice'): return
    linked=artifact.get('reservation_id') or (artifact.get('voice_source') or {}).get('reservation_id')
    successes=[(rid,r) for rid,r in s['reservations'].items() if r.get('logical_id')==key and r.get('kind')==artifact.get('kind') and r.get('status')=='succeeded' and r.get('quality_status') not in ('rejected','superseded')]
    if successes:
        need(linked and any(rid==linked for rid,_ in successes), 'ASSET_RESERVATION_PROVENANCE_UNKNOWN:'+key)
        record=s['reservations'][linked]; record['quality_history']={'previous':record.get('quality_status'),'file':copy.deepcopy(artifact['file']),'review':copy.deepcopy(s['reviews'].get(key)),'superseded_evidence':copy.deepcopy(evidence)}; record['quality_status']='superseded'

def require_raw(s,kind=None):
    inv=validate_inventory(s); segments={r['id'] for r in inv['entries'] if r['kind']=='prompt'}
    records=s.get('raw',{}); kind=kind or ('hd' if s['settings'].get('require_hd') is True else 'video')
    for sid in segments:
        row=records.get(sid,{}).get(kind); need(row, 'DOWNLOADED_ACCEPTED_VIDEO_REQUIRED:'+sid)
        ref(row['file']); ref(row['qa']); ref(row['native_evidence'])
        for value,expected in row.get('source_comparison_files',{}).items():
            need(Path(value).is_file() and digest(value)==expected, 'REMAKE_COMPARISON_EVIDENCE_CHANGED')
    return segments

def semantic_hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode('utf8')).hexdigest()

def professional_image_design(s, row):
    pin=s['modules'].get('asset'); need(pin, 'ASSET_MODULE_PIN_REQUIRED'); manifest=verify_current_execution_pin('asset',pin)
    module_root=Path(pin['execution_manifest']['path']).resolve().parent; planner=(module_root/'scripts'/'asset_plan.py').resolve()
    need(any((module_root/x['path']).resolve()==planner and x.get('sha256')==digest(planner) for x in manifest['files']), 'ASSET_PLAN_NOT_MANIFESTED')
    current=(s.get('repair') or {}).get('stage_freeze') or s['freeze']; ap=ref(current['asset_project']); project=read(ap); rp=project_ref(ap.parent,project.get('resources')); resources=read(rp); matches=[r for r in resources.get('requirements',[]) if r.get('id')==row['id']]
    need(len(matches)==1 and isinstance(matches[0].get('plan'),dict) and matches[0]['plan'].get('design') and matches[0]['plan'].get('prompt'), 'PROFESSIONAL_IMAGE_DESIGN_REQUIRED')
    code="""import sys,json,copy
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import asset_plan as a
p=Path(sys.argv[2]);r=Path(sys.argv[3]); project=a.load(p); resources=a.load(r); req=copy.deepcopy(next(x for x in resources['requirements'] if x['id']==sys.argv[4]))
for k in ('planned_version','planned_extension'): req.pop(k,None)
print(a.plan_fingerprint(project,resources,req,p,r))"""
    result=subprocess.run([sys.executable,'-c',code,str(planner.parent),str(ap),str(rp),row['id']],capture_output=True,text=True,encoding='utf8',env=dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONUTF8='1'),timeout=60)
    need(result.returncode==0 and re.fullmatch(r'[0-9a-f]{64}',result.stdout.strip()), 'PROFESSIONAL_IMAGE_FINGERPRINT_FAILED'); ref(current['asset_project']); ref(pin['execution_manifest'])
    return result.stdout.strip()

def authoritative_design(s, row, kind, data):
    if kind=='image':
        if s['freeze'].get('mode')=='fixture':
            result=row.get('design_sha256'); need(result, 'PROFESSIONAL_IMAGE_DESIGN_REQUIRED'); return result
        return professional_image_design(s,row)
    if kind=='voice':
        if s['freeze'].get('mode')=='fixture': result=row.get('design_sha256')
        else:
            current=(s.get('repair') or {}).get('stage_freeze') or s['freeze']; pp=ref(current['prompt_project']); project=read(pp); resources=read(project_ref(pp.parent,project.get('resources'))); route=next((x for x in resources.get('voice_routes',[]) if x.get('id')==row['id']),None)
            design = route.get('design') if route else None
            need(isinstance(design, dict) and design, 'PROFESSIONAL_VOICE_DESIGN_REQUIRED')
            video = design.get('video')
            seconds = design.get('target_seconds')
            need(isinstance(video, dict) and video.get('contract') == 'voice-video/2'
                 and type(seconds) in (int, float) and 5 <= seconds <= 10,
                 'CURRENT_VOICE_DESIGN_REQUIRED')
            result=semantic_hash({k:v for k,v in design.items() if k not in ('first_review','discussion')})
        need(result, 'PROFESSIONAL_VOICE_DESIGN_REQUIRED')
        selected=data.get('source_image_id'); need(selected in row.get('eligible_image_ids',[]), 'EXPLICIT_PERSON_IMAGE_REQUIRED')
        image=check_review(s,selected)
        prompt=ref(data.get('voice_prompt'))
        return semantic_hash({'voice_design_sha256':result,'source_image_id':selected,'source_image_sha256':image['file']['sha256'],'voice_prompt_sha256':digest(prompt)})
    if kind=='video':
        result=row.get('expected_file',{}).get('sha256'); need(result, 'ACTUAL_SEGMENT_DESIGN_REQUIRED')
        dependencies={key:check_review(s,key)['file']['sha256'] for key in sorted(row.get('dependencies',[]))}
        return semantic_hash({'segment_sha256':result,'dependency_sha256':dependencies})
    if kind=='hd':
        raw=s['raw'].get(row['id'],{}).get('video'); need(raw, 'ACCEPTED_RAW_ACTUAL_QA_REQUIRED'); ref(raw['file']); return raw['file']['sha256']
    raise ValueError('UNKNOWN_OPERATION_KIND')

def plan_repair_preview(s, d, allow_existing_voice=False):
    need(not s.get('production') and (s.get('freeze') or {}).get('mode')=='professional' and not s.get('pending_extension') and not s.get('repair') and not s['claims'], 'PLANNING_REPAIR_REQUIRES_IDLE_PREPRODUCTION')
    ref(d.get('asset_project')); ref(d.get('prompt_project')); targets=d.get('targets')
    need(isinstance(targets,list) and targets and len(targets)==len(set(targets)), 'REPAIR_TARGETS_REQUIRED')
    before=professional_inventory(s,s['freeze']); trial=copy.deepcopy(s); trial['freeze']['asset_project']=copy.deepcopy(d['asset_project']); trial['freeze']['prompt_project']=copy.deepcopy(d['prompt_project']); after=professional_inventory(trial,trial['freeze'])
    need(before['described']==after['described'], 'DIRECT_DESCRIPTION_CHANGED_REQUIRES_SCOPE_REVIEW')
    old={x['id']:x for x in before['entries']}; new={x['id']:x for x in after['entries']}; need(set(old)==set(new) and set(targets)<=set(old) and set(before['episodes'])==set(after['episodes']), 'PLANNING_REPAIR_SCOPE_CHANGED')
    changed=set()
    for key in old:
        a=dict(old[key]); b=dict(new[key])
        if key in targets:
            need(a['kind'] in ('image','voice') and a['kind']==b['kind'], 'PLANNING_REPAIR_ASSET_TARGET_REQUIRED')
            had=a.pop('has_design',False); has=b.pop('has_design',False); old_design=a.pop('scope_design_sha256',None); new_design=b.pop('scope_design_sha256',None)
            untouched=not any(x.get('logical_id')==key for x in s['reservations'].values()) and key not in s['artifacts']
            if a['kind']=='image':
                v1=a['planned_version']; v2=b['planned_version']; increased=int(v2[1:])>int(v1[1:]); same=v1==v2
                if not increased:
                    if not had and has: need(same and untouched, 'FIRST_DESIGN_REQUIRES_UNUSED_LOGICAL_ITEM'); changed.add(key)
                    else:
                        need(same and had and has and professional_image_design(s,old[key])==professional_image_design(trial,new[key]), 'DESIGN_CHANGE_REQUIRES_SCOPE_REVIEW')
                else: changed.add(key)
                for field in ('planned_version','planned_extension','target_filename','asset_resource_ids','scope_design_sha256'): a.pop(field,None); b.pop(field,None)
            else:
                first=not had and has and untouched; retry=allow_existing_voice and had and has and old_design==new_design
                need(first or retry, 'FIRST_VOICE_DESIGN_REQUIRES_UNUSED_LOGICAL_ITEM'); changed.add(key)
        need(a==b, 'PLANNING_REPAIR_UNRELATED_CHANGE:'+key)
    affected=set(changed)
    for row in old.values():
        if row['kind']!='voice' or not any(old[x]['kind']=='image' and old[x]['entity']==row['entity'] for x in changed) or row['id'] not in s['artifacts']: continue
        source=s['artifacts'][row['id']].get('voice_source',{}); mode=source.get('mode')
        need(mode in ('image_conditioned','audio_only') and source.get('reason') and source.get('evidence') and source.get('audio_resources'), 'PLANNING_VOICE_SOURCE_UNKNOWN:'+row['id']); ref(source['evidence']); ref(source['audio_resources'])
        if mode=='image_conditioned':
            image=source.get('source_image_id'); need(image in row.get('eligible_image_ids',[]) and s['artifacts'].get(image,{}).get('file',{}).get('sha256')==source.get('source_image_sha256'), 'PLANNING_VOICE_SOURCE_INVALID'); ref(s['artifacts'][image]['file'])
            if image in changed: affected.add(row['id'])
        else: need(not source.get('source_image_id'), 'PLANNING_VOICE_SOURCE_INVALID')
    prompt_artifacts={key for key,row in old.items() if row['kind']=='prompt' and key in s['artifacts']}
    pp=ref(s.get('_repair_baseline_prompt_project') or s['freeze']['prompt_project']); project=read(pp); batch=read(project_ref(pp.parent,project.get('batch'))); segments=batch.get('segments',[])
    if prompt_artifacts:
        need(isinstance(segments,list) and prompt_artifacts <= {x.get('id') for x in segments}, 'PLANNING_PROMPT_DEPENDENCIES_UNKNOWN')
        image_ids={old[x]['prompt_resource_id'] for x in changed if old[x]['kind']=='image'}; voice_ids={x for x in affected if old[x]['kind']=='voice'}
        speech_units = dialogue_only_source(project, batch)
        for seg in segments:
            used=set(seg.get('context_resource_ids',[])); voices=set()
            for shot in seg.get('shots',[]):
                used.update(shot.get('resource_ids',[])); used.update(shot.get('context_resource_ids',[]))
            for speech in segment_generation_speech(seg, speech_units):
                voices.update(speech.get('voice_ids') if 'voice_ids' in speech else [speech.get('voice_id')])
            if used & image_ids or voices & voice_ids: affected.add(seg['id'])
        boundary={segments[j]['id'] for i,x in enumerate(segments) if x['id'] in affected for j in (i-1,i+1) if 0<=j<len(segments)}; affected |= boundary
    subject=semantic_hash({'old_asset_sha256':s['freeze']['asset_project']['sha256'],'old_prompt_sha256':s['freeze']['prompt_project']['sha256'],'new_asset_sha256':d['asset_project']['sha256'],'new_prompt_sha256':d['prompt_project']['sha256'],'targets':sorted(targets),'affected':sorted(affected)})
    return {'status':'PLANNING_REPAIR_REVIEW_REQUIRED','targets':sorted(targets),'affected':sorted(affected),'subject_sha256':subject}

def voice_source_from_item(s, row, data, preflight_action=None):
    if s.get('production') and not s.get('pending_extension') and not (s.get('repair') or {}).get('stage_freeze'):
        project_path=ref(s['production']['prompt_project']); project=read(project_path); resources_path=project_ref(project_path.parent,project.get('resources'))
    else: resources_path=ref(data.get('audio_resources'))
    resources=read(resources_path); need(resources.get('protocol')=='prompt-generation/1' and resources.get('project_id')==s['project_id'], 'VOICE_RESOURCES_PROJECT_MISMATCH')
    routes=[x for x in resources.get('voice_routes',[]) if x.get('id')==row['id']]; need(len(routes)==1 and routes[0].get('entity_id')==row['entity'] and routes[0].get('code')==row['code'] and routes[0].get('state')=='available', 'VOICE_ROUTE_IDENTITY_MISMATCH')
    items=[x for x in resources.get('items',[]) if x.get('id')==routes[0].get('resource_id')]; need(len(items)==1, 'VOICE_AUDIO_ITEM_REQUIRED'); item=items[0]
    need(item.get('kind')=='audio' and item.get('entity_id')==row['entity'] and item.get('code')==row['code'] and item.get('selection')=='adopted', 'VOICE_AUDIO_ITEM_MISMATCH')
    path=project_ref(resources_path.parent,item.get('file')); need(digest(path)==data['file']['sha256'], 'VOICE_AUDIO_FILE_MISMATCH')
    provenance=item.get('provenance',{}); mode=provenance.get('mode'); need(mode in ('image_conditioned','audio_only') and provenance.get('reason'), 'VOICE_ACTUAL_PROVENANCE_REQUIRED'); evidence_path=project_ref(resources_path.parent,provenance.get('evidence'))
    source={'mode':mode,'reason':provenance['reason'],'evidence':{'path':str(evidence_path),'sha256':digest(evidence_path)},'audio_resources':{'path':str(resources_path),'sha256':digest(resources_path)},'audio_item_id':item['id']}
    if mode=='image_conditioned':
        image_ref=provenance.get('source_image',{}); inv=validate_inventory(s,preflight_action=preflight_action); matches=[x for x in inv['entries'] if x.get('id') in row.get('eligible_image_ids',[]) and x.get('prompt_resource_id')==image_ref.get('prompt_resource_id') and x.get('entity')==row['entity']]
        need(len(matches)==1, 'VOICE_ACTUAL_SOURCE_IMAGE_MISMATCH'); image=check_review(s,matches[0]['id']); need(image_ref.get('sha256')==image['file']['sha256'], 'VOICE_ACTUAL_SOURCE_IMAGE_MISMATCH')
        source.update(source_image_id=matches[0]['id'],source_image_sha256=image['file']['sha256'])
        matched=match_voice_history(s,row['id'],provenance,source['source_image_id'],source['source_image_sha256'])
        if matched:
            need(data.get('reservation_id')==matched, 'VOICE_RESERVATION_SOURCE_REQUIRED'); reservation=s['reservations'][matched]; source.update(reservation_id=matched,voice_prompt=copy.deepcopy(reservation['voice_prompt']))
        else: need(not data.get('reservation_id'), 'VOICE_RESERVATION_SOURCE_MISMATCH')
    else:
        need(not provenance.get('source_image') and provenance.get('origin') in ('import','synthetic_fixture'), 'VOICE_AUDIO_ONLY_SOURCE_CONFLICT')
        if provenance.get('origin')=='synthetic_fixture': need(item.get('test_fixture') is True and str(s['project_id']).lower().startswith('synthetic'), 'SYNTHETIC_AUDIO_FIXTURE_ONLY')
        need(not any(r['kind']=='voice' and r['logical_id']==row['id'] and r['status']=='succeeded' for r in s['reservations'].values()), 'NEW_VOICE_MUST_USE_ACTUAL_IMAGE_SOURCE')
        source['origin']=provenance['origin']
    return source

def verify_portable_metadata(root):
    config=load_config(root)
    need(config.get('config_path')==str((root/'novel-video.config.json').resolve()) and config.get('project_root')==str(root.resolve()) and config.get('skills_root')==str((root/'.agents/skills').resolve()), 'PORTABLE_PROJECT_CONFIG_REQUIRED')
    installation=read(root/'.novel-video/install-state.json')
    need(installation.get('schema_version')==1 and installation.get('name')=='novel-video-workflow' and isinstance(installation.get('managed_files'),dict) and installation['managed_files'], 'PORTABLE_MANAGED_INSTALLATION_REQUIRED')
    expected=installation['managed_files'].get('.agents/skills/drama-novel-video-controller/scripts/controller.py',{}).get('sha256')
    need(expected==digest(Path(__file__)), 'PORTABLE_CONTROLLER_NOT_CURRENT')
    for relative,record in installation['managed_files'].items():
        need(isinstance(relative,str) and not Path(relative).is_absolute() and '..' not in Path(relative).parts, 'PORTABLE_MANAGED_PATH_INVALID')
        path=(root/relative).resolve(); need(root.resolve() in path.parents and path.is_file() and digest(path)==record.get('sha256'), 'PORTABLE_MANAGED_FILE_CHANGED:'+relative)
    for relative,expected in installation.get('governance_files',{}).items():
        path=(root/relative).resolve(); need(root.resolve() in path.parents and path.is_file() and digest(path)==expected, 'PORTABLE_GOVERNANCE_CHANGED:'+relative)
    entry=installation.get('entry_file'); need(entry in ('AGENTS.md','AGENTS.override.md'), 'PORTABLE_ENTRY_REQUIRED')
    active='AGENTS.override.md' if (root/'AGENTS.override.md').exists() else 'AGENTS.md'
    need(entry==active and (root/entry).is_file(), 'PORTABLE_ENTRY_NOT_CURRENT')
    text=(root/entry).read_text(encoding='utf-8-sig'); need('<!-- novel-video-workflow:begin -->' in text and '<!-- novel-video-workflow:end -->' in text, 'PORTABLE_ENTRY_REQUIRED')
    transaction=root/'.novel-video/install-transaction.json'
    need(not transaction.exists() or read(transaction).get('status')!='publishing', 'PORTABLE_INSTALLATION_INCOMPLETE')


def route_api():
    path = formal_skill_path('novel-video-workflow-setup')/'scripts'/'route_gate.py'
    need(path.is_file(), 'ROUTE_GATE_REQUIRED')
    spec = importlib.util.spec_from_file_location('controller_route_gate', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def initial_route(root, data):
    helper = intake_api()
    record = helper.load_intake({'workflow_intake': data.get('workflow_intake')}, root, required=False)
    return route_api().inspect_route(record or {}, helper.file_ref)


def initialize(root, d):
    need(not (root / 'work' / 'novel-video.json').exists(), 'PROJECT_ALREADY_EXISTS')
    basic={'downloads','work','outputs'}; metadata={'.agents','.novel-video','novel-video.config.json','AGENTS.md','AGENTS.override.md'}
    children=list(root.iterdir()); need(all(p.name in basic|metadata for p in children), 'NEW_PROJECT_ROOT_REQUIRED')
    need(all(p.is_dir() for p in children if p.name in basic|{'.agents','.novel-video'}), 'NEW_PROJECT_ROOT_REQUIRED')
    if any(p.name in metadata for p in children): verify_portable_metadata(root)
    work=root/'work'; need(not any(p.name!='novel-video.lock' for p in work.iterdir()), 'NEW_PROJECT_WORK_MUST_BE_EMPTY')
    outputs=root/'outputs'; need(not outputs.exists() or (outputs.is_dir() and not any(outputs.iterdir())), 'NEW_PROJECT_OUTPUTS_MUST_BE_EMPTY')
    need(not any((root / 'work' / p).exists() for p in ('pipeline.json','adaptation-pipeline.json','novel-video-records')), 'EXISTING_PROJECT_REQUIRES_NEW_ROOT')
    need(isinstance(d.get('project_id'), str) and d['project_id'].strip(), 'PROJECT_ID_REQUIRED')
    ref(d.get('source')); settings = copy.deepcopy(d.get('settings', {}))
    need(isinstance(settings,dict), 'SETTINGS_REQUIRED')
    if settings.get('image_route') is not None: need(settings['image_route'] in ('builtin','dreama'), 'INVALID_IMAGE_ROUTE')
    if settings.get('authorization'): ref(settings['authorization'])
    if settings.get('approved_budget') is not None: money(settings['approved_budget'])
    intake_path=project_ref(root,d.get('workflow_intake')) if d.get('workflow_intake') else None
    intake_ref={'path':str(intake_path),'sha256':digest(intake_path)} if intake_path else None
    s={'controller_schema':'novel-video/1','controller_version':VERSION,'project_id':d['project_id'],'project_root':str(root), 'source':d['source'],'workflow_intake':intake_ref,'settings':settings,'paused':False,'freeze':None,'artifacts':{},'reviews':{},'sfx':{},'bindings':{},'raw':{},'renders':{},'media_checks':{},'production':None,'repair':None,'pending_extension':None,'retry_decisions':{},'finished':None,'claims':{},'owners':{},'reservations':{},'modules':{},'goals':{},'sequence':0}
    record=intake(s); need(record.get('project_id')==s['project_id'], 'INTAKE_PROJECT_MISMATCH')
    need(any(x.get('role')=='primary' and x.get('sha256')==s['source']['sha256'] for x in record.get('sources',[])), 'INTAKE_PRIMARY_SOURCE_MISMATCH')
    goals=set(record['goals']); settings.setdefault('require_hd',bool(goals & {'hd','final'}))
    need(type(settings['require_hd']) is bool and ('hd' not in goals or settings['require_hd']), 'REQUIRE_HD_BOOLEAN_REQUIRED')
    if 'final' in goals and settings['require_hd'] is False:
        verify_no_hd_decision(s)
    return s

def legacy_missing_goal(s, goal):
    need(goal in intake(s)['goals'] and goal != 'final' and goal not in s.get('goals',{}), 'PROJECT_FINISHED_EXPLICIT_REVISION_REQUIRED')
    records=Path(s['project_root'])/'work'/'novel-video-records'
    paths=sorted(records.glob('*.json')) if records.is_dir() else []
    need(len(paths)==s.get('sequence') and paths, 'LEGACY_FINAL_HISTORY_REQUIRED')
    events=[read(p) for p in paths]
    need(all(e.get('sequence')==i for i,e in enumerate(events,1)), 'LEGACY_FINAL_HISTORY_REQUIRED')
    finals=[e for e in events if e.get('action')=='finalize']
    need(finals and finals[-1].get('data',{}).get('input')==s['finished'] and finals[-1].get('data',{}).get('result',{}).get('status')=='finished', 'LEGACY_FINAL_HISTORY_REQUIRED')
    final=finals[-1]
    need(not any(e.get('action')=='goal-record' and e.get('data',{}).get('input',{}).get('goal')==goal for e in events), 'LEGACY_GOAL_ALREADY_RECORDED')
    bindings=[e.get('data',{}).get('input',{}).get('workflow_intake') for e in events if e['sequence']<=final['sequence'] and e.get('action') in ('init','bind-intake','update-intake')]
    need(bindings and isinstance(bindings[-1],dict), 'LEGACY_FINAL_INTAKE_MISMATCH')
    bound=project_ref(Path(s['project_root']),bindings[-1]); current=ref(s.get('workflow_intake'))
    need(bound==current and bindings[-1]['sha256']==s['workflow_intake']['sha256'], 'LEGACY_FINAL_INTAKE_MISMATCH')
    verify_final(s,s['finished'])
    return final

def execute(s, cmd, d):
    if cmd == 'pause': s['paused'] = True; return {'paused':True}
    if cmd == 'resume': s['paused'] = False; return {'paused':False}
    if cmd == 'series-release':
        return series_execute(s, cmd, d)
    if cmd == 'prompt-review-release':
        return prompt_review_command(s, cmd, d)
    if cmd == 'release':
        need(d.get('owner') in s['claims'], 'CLAIM_NOT_FOUND'); del s['claims'][d['owner']]; return {'released':d['owner']}
    if cmd == 'unlease':
        owner=d.get('owner'); claim=s['claims'].get(owner); values=d.get('resources')
        need(claim and isinstance(values,list) and values and set(values)<=set(claim['resources']), 'LEASE_NOT_HELD')
        claim['resources']=[x for x in claim['resources'] if x not in set(values)]; return {'owner':owner,'released_resources':values}
    need(not s['paused'], 'PROJECT_PAUSED')
    legacy_final=None
    if s.get('finished'):
        if cmd=='goal-record' and 'final' in intake(s)['goals']:
            legacy_final=legacy_missing_goal(s,d.get('goal'))
        else:
            need(cmd=='update-intake' and 'final' not in intake(s)['goals'], 'PROJECT_FINISHED_EXPLICIT_REVISION_REQUIRED')
    creation_gate(s,cmd,d)
    if cmd in SERIES_COMMANDS:
        return series_execute(s, cmd, d)
    if cmd in PROMPT_REVIEW_COMMANDS:
        return prompt_review_command(s, cmd, d)
    if cmd in ('project-segments','project-render','bind-production','rebind-production','extend-bind','artifact','review','claim','platform-action','design-preview','reserve','binding','raw','sfx','finalize'):
        for name in ('asset','prompt'):
            pin=s['modules'].get(name)
            if pin: verify_current_execution_pin(name,pin)
        if cmd in ('design-preview','reserve') and d.get('kind') in ('image','voice') and (s.get('freeze') or {}).get('mode')=='professional':
            need(all(s['modules'].get(name) for name in ('asset','prompt')), 'CURRENT_MODULE_PIN_REQUIRED')
    if cmd == 'platform':
        need(d.get('platform_kind') and d.get('platform_project_id'), 'PLATFORM_ID_REQUIRED')
        need(not s['settings'].get('platform_project_id') and not s['claims'] and not s.get('bindings') and not s.get('raw') and all(r.get('kind') in ('image','voice') and r.get('status') in ('succeeded','failed') for r in s['reservations'].values()), 'PLATFORM_ALREADY_BOUND_OR_PROJECT_ACTIVE')
        for r in s['reservations'].values():
            need(task_id_key(r.get('task_id')) is not None and r.get('charged') is not None, 'SETTLED_TASK_EVIDENCE_REQUIRED')
            money(r['charged'])
            ref(r.get('task_evidence'))
        s['settings']['platform_kind']=d['platform_kind']; s['settings']['platform_project_id']=d['platform_project_id']
        return {'platform_project_id':d['platform_project_id']}
    if cmd == 'source-preflight':
        need(intake(s)['source_kind']=='video' and d.get('action') in ('analyze','localize','script','asset_plan','prompt','voice'), 'REMAKE_PREFLIGHT_ACTION_REQUIRED')
        need(not s['claims'], 'REMAKE_PREFLIGHT_REQUIRES_IDLE_PROJECT')
        stage=d.get('stage') or ('analysis' if d['action'] in ('localize','script') else 'both')
        need(stage in ('analysis','both') and (stage=='analysis' or d['action'] not in ('localize','script')), 'REMAKE_PREFLIGHT_STAGE_INVALID')
        project=ref(d.get('project')); ref(d.get('adoption')); report=remake_preflight(s,project,d['adoption'],d['action'],require_pin=False,stage=stage)
        old=s.get('remake_preflight'); keys=('adapter_sha256','contract_sha256','pipeline_sha256','source_evidence_sha256','generation_review_sha256','normalizer_manifest_sha256')
        new={key:report['_'+key] for key in keys}
        if s.get('production'):
            need(old and old['adoption']['sha256']==d['adoption']['sha256'], 'REMAKE_ADOPTION_CHANGE_REQUIRES_IMPACT')
            before={key:old.get(key) for key in keys}
            if before!=new:
                subjects={}
                for key,item in s['artifacts'].items():
                    if not item.get('invalidated'): ref(item['file']); subjects['artifact:'+key]=item['file']['sha256']
                for sid,records in s['raw'].items():
                    for kind,item in records.items(): ref(item['file']); subjects['raw:'+sid+':'+kind]=item['file']['sha256']
                for key in ('asset_project','asset_handoff','prompt_project','prompt_report','prompt_export'):
                    if s['production'].get(key): ref(s['production'][key]); subjects['production:'+key]=s['production'][key]['sha256']
                evidence=read(ref(d.get('compatibility_evidence')))
                need(evidence.get('project_id')==s['project_id'] and evidence.get('before')==before and evidence.get('after')==new and evidence.get('subjects')==subjects and evidence.get('status')=='pass' and evidence.get('reviewer') and evidence.get('observation') and evidence.get('open_issues')==[], 'REMAKE_COMPATIBILITY_TEST_AND_REVIEW_REQUIRED')
                ref(evidence.get('test_output'))
        s['remake_preflight']={'stage':stage,'project':copy.deepcopy(d['project']),'adoption':copy.deepcopy(d['adoption']),**new}
        return {'status':'REMAKE_PREFLIGHT_CURRENT','stage':stage,'action':d['action'],'content_review_performed':False}
    if cmd == 'bind-intake':
        need(not s.get('workflow_intake'), 'INTAKE_ALREADY_BOUND')
        path=project_ref(Path(s['project_root']),d.get('workflow_intake')); candidate=copy.deepcopy(s); candidate['workflow_intake']={'path':str(path),'sha256':digest(path)}
        record=intake(candidate); decision=read(ref(d.get('decision')))
        need(decision.get('project_id')==s['project_id'] and decision.get('source_sha256')==s['source']['sha256'] and decision.get('intake_sha256')==candidate['workflow_intake']['sha256'] and decision.get('user_decision') and decision.get('authorized_by'), 'INTAKE_MIGRATION_DECISION_REQUIRED')
        ref(decision.get('evidence'))
        if record['source_kind']=='video' or record.get('route_decision') is not None:
            helper=intake_api()
            gate=route_api()
            route_record=record
            if gate.decision_pending(record) and decision.get('choice') is not None:
                route_record=helper.IntakeRecord(dict(record,route_decision=decision))
                route_record.base=Path(d['decision']['path']).resolve().parent
            if record['source_kind']=='video' or not gate.decision_pending(route_record):
                route=gate.inspect_route(route_record,helper.file_ref)
                if route['status']!='READY':
                    raise ValueError(route['blockers'][0])
        s['workflow_intake']=candidate['workflow_intake']; s['intake_migration_decision']=copy.deepcopy(d['decision']); s.setdefault('goals',{})
        return {'status':'INTAKE_BOUND_EXISTING_RESULTS_PRESERVED','goals':record['goals']}
    if cmd == 'update-intake':
        old=intake(s); path=project_ref(Path(s['project_root']),d.get('workflow_intake')); candidate=copy.deepcopy(s); candidate['workflow_intake']={'path':str(path),'sha256':digest(path)}; new=intake(candidate)
        need(candidate['workflow_intake']['sha256']!=s['workflow_intake']['sha256'], 'INTAKE_UNCHANGED')
        if old.get('route_decision') is not None or new.get('route_decision') is not None:
            route=route_api()
            if not route.decision_pending(old):
                need(route.decision_key(old)==route.decision_key(new), 'INTAKE_RECORDED_ROUTE_DECISION_CHANGED')
            elif not route.decision_pending(new):
                check=route.inspect_route(new,intake_api().file_ref)
                need(check['status']=='READY',check['blockers'][0] if check['blockers'] else 'ROUTE_DECISION_REQUIRED')
        add_production=('production_episodes' not in old['scope'] and 'production_episodes' in new['scope'] and production_scope(old) is None)
        if add_production: need(not production_already_started(s), 'PRODUCTION_SCOPE_ADDITION_REQUIRES_IMPACT')
        need(intake_basis(old,include_paywall=False,include_production=not add_production)==intake_basis(new,include_paywall=False,include_production=not add_production), 'INTAKE_SOURCE_SCOPE_OR_LOCALIZATION_CHANGE_REQUIRES_IMPACT')
        decision=read(ref(d.get('decision')))
        need(decision.get('project_id')==s['project_id'] and decision.get('previous_intake_sha256')==s['workflow_intake']['sha256'] and decision.get('intake_sha256')==candidate['workflow_intake']['sha256'] and decision.get('authorized_by') and decision.get('user_decision'), 'INTAKE_UPDATE_DECISION_REQUIRED')
        ref(decision.get('evidence')); changed_wall=normalized_refs(old.get('paywall'),Path(old.base))!=normalized_refs(new.get('paywall'),Path(new.base))
        added_hd=bool(set(new['goals']) & {'hd','final'} and not set(old['goals']) & {'hd','final'})
        if 'require_hd' in d:
            need(type(d['require_hd']) is bool and ('hd' not in new['goals'] or d['require_hd']), 'REQUIRE_HD_BOOLEAN_REQUIRED')
            candidate['settings']['require_hd']=d['require_hd']
            if d['require_hd'] is False and 'final' in new['goals']:
                candidate['settings']['require_hd_decision']=copy.deepcopy(d.get('require_hd_decision')); verify_no_hd_decision(candidate)
        elif added_hd:
            candidate['settings']['require_hd']=True
        need('hd' not in new['goals'] or candidate['settings'].get('require_hd') is True, 'REQUIRE_HD_BOOLEAN_REQUIRED')
        s.setdefault('intake_history',[]).append({'workflow_intake':copy.deepcopy(s['workflow_intake']),'decision':copy.deepcopy(d['decision'])})
        s['workflow_intake']=candidate['workflow_intake']; s['settings']=candidate['settings']
        if s.get('finished'):
            s.setdefault('finished_history',[]).append(s['finished']); s['finished']=None
        return {'status':'INTAKE_UPDATED_RESULTS_PRESERVED','goals':new['goals'],'paywall_changed':changed_wall,'impact_review_required':bool(changed_wall and (s.get('freeze') or s.get('production') or s.get('artifacts')))}
    if cmd == 'goal-record':
        goal=d.get('goal'); candidate=copy.deepcopy(d); verified=verify_goal(s,goal,candidate)
        if legacy_final:
            trial=copy.deepcopy(s); trial.setdefault('goals',{})[goal]=candidate
            verify_goal(trial,goal,candidate,readonly=True); verify_final(trial,trial['finished'])
        s.setdefault('goals',{})[goal]=candidate
        if legacy_final:
            s.setdefault('legacy_goal_recoveries',[]).append({'goal':goal,'final_event_id':legacy_final['id'],'final_sequence':legacy_final['sequence'],'subject_sha256':verified.get('subject_sha256')})
        return verified
    if cmd == 'source-adopt':
        goal=d.get('goal','script'); need(goal in ('script','localization'), 'TEXT_PREREQUISITE_GOAL_REQUIRED')
        candidate={'handoff':copy.deepcopy(d.get('handoff'))}; verified=verify_text_handoff(s,goal,candidate,purpose='prerequisite')
        s.setdefault('prerequisites',{})[goal]=candidate
        return dict(verified,user_accepted=False)
    if cmd == 'import-media':
        need(not s.get('existing_media'), 'EXISTING_MEDIA_ALREADY_REGISTERED')
        verify_existing_media(s,d); s['existing_media']=copy.deepcopy(d)
        return {'status':'EXISTING_MEDIA_REGISTERED','scope':d['scope']}
    if cmd == 'freeze':
        previous=copy.deepcopy(s.get('freeze')); prior=None
        if previous:
            need(previous.get('mode') in ('remake-preflight','asset-only','voice-only') and d.get('mode') in (None,'professional') and not s.get('production') and not s.get('repair') and not s.get('pending_extension') and not s['claims'], 'INVENTORY_ALREADY_FROZEN')
            prior=validate_inventory(s); s['freeze']=None
        ref(s['source']); ref(d.get('review_evidence'))
        if d.get('mode')=='remake-preflight':
            pre=s.get('remake_preflight'); need(intake(s)['source_kind']=='video' and set(intake(s)['goals'])=={'prompts'} and pre and d['review_evidence']['sha256']==pre['adoption']['sha256'], 'REMAKE_PROMPT_PREFLIGHT_REQUIRED')
            s['freeze']={'mode':'remake-preflight','review_evidence':d['review_evidence'],'remake_adoption':copy.deepcopy(pre['adoption'])}
        elif d.get('mode')=='asset-only':
            goals=set(intake(s)['goals']); need(goals<= {'assets'}, 'ASSET_ONLY_FREEZE_REQUIRES_ASSET_TARGET')
            ref(d.get('asset_project')); s['freeze']={'mode':'asset-only','asset_project':d['asset_project'],'review_evidence':d['review_evidence']}
        elif d.get('mode')=='voice-only':
            goals=set(intake(s)['goals']); need(goals=={'voice_samples'}, 'VOICE_ONLY_FREEZE_REQUIRES_VOICE_TARGET')
            ref(d.get('asset_project')); ref(d.get('prompt_project'))
            s['freeze']={'mode':'voice-only','asset_project':d['asset_project'],'prompt_project':d['prompt_project'],'review_evidence':d['review_evidence']}
            if d.get('remake_adoption'): s['freeze']['remake_adoption']=copy.deepcopy(d['remake_adoption'])
        elif d.get('fixture_only') is True:
            ref(d.get('file')); s['freeze'] = {'mode':'fixture','file':d['file'],'review_evidence':d['review_evidence']}
        else:
            ref(d.get('asset_project')); ref(d.get('prompt_project'))
            s['freeze'] = {'mode':'professional','asset_project':d['asset_project'],'prompt_project':d['prompt_project'],'review_evidence':d['review_evidence']}
            if d.get('remake_adoption'): s['freeze']['remake_adoption']=copy.deepcopy(d['remake_adoption'])
        inv = validate_inventory(s)
        if prior is not None:
            if prior['episodes']: need(set(prior['episodes'])==set(inv['episodes']), 'FREEZE_TRANSITION_SCOPE_MISMATCH')
            current={row['id']:row for row in inv['entries']}
            for old in prior['entries']:
                row=current.get(old['id']); need(row and all(row.get(k)==old.get(k) for k in ('id','code','kind','entity','state','owner','scope')), 'FREEZE_TRANSITION_IDENTITY_MISMATCH:'+old['id'])
                if old.get('scope_design_sha256') or row.get('scope_design_sha256'):
                    need(old.get('scope_design_sha256')==row.get('scope_design_sha256'), 'FREEZE_TRANSITION_DESIGN_CHANGED:'+old['id'])
            s.setdefault('freeze_history',[]).append(previous)
        return {'required':sum(r['required'] for r in inv['entries']), 'episodes':inv['episodes'], 'planning_only':s['freeze']['mode'] in ('professional','asset-only','voice-only','remake-preflight'), 'image_targets':[{'requirement_id':r['id'],'entity':r['entity'],'state':r['state'],'owner':r['owner'],'code':r['code'],'filename':r['target_filename']} for r in inv['entries'] if r.get('target_filename')]}
    if cmd == 'project-segments':
        project_path=ref(d.get('prompt_project')); project=read(project_path)
        need(project.get('protocol')=='prompt-generation/1' and project.get('project_id')==s['project_id'], 'PROMPT_PROJECT_MISMATCH')
        batch=read(project_ref(project_path.parent,project.get('batch'))); segments=batch.get('segments')
        need(isinstance(segments,list) and segments and all(x.get('id') for x in segments) and len({x['id'] for x in segments})==len(segments), 'PROMPT_SEGMENTS_REQUIRED')
        directory=Path(s['project_root'])/'work'/'novel-video-projections'; directory.mkdir(parents=True,exist_ok=True)
        result={}
        for seg in segments:
            payload=(json.dumps(seg,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n').encode('utf8'); h=hashlib.sha256(payload).hexdigest(); path=directory/(h+'.json')
            if path.exists(): need(path.is_file() and digest(path)==h, 'PROJECTION_COLLISION')
            else:
                with path.open('xb') as f: f.write(payload); f.flush(); os.fsync(f.fileno())
            result[seg['id']]={'path':str(path),'sha256':h}
        out = {'segment_files':result,'source_batch_sha256':project['batch']['sha256']}
        if project.get('config', {}).get('shot_design_contract') == 'ten-column/1':
            match_specialist_intake(s, project_path, project)
            register_review_project(s, project_path)
            out['creative_review'] = prompt_review_status(s, project_path)['creative_review']
        return out
    if cmd == 'project-render':
        project=ref(d.get('prompt_project')); export=ref(d.get('prompt_export')); renderer=ref(d.get('renderer_file')); ref(d.get('prompt_state'))
        governance=prompt_governance_binding(s, project, export, d.get('prompt_governance'))
        ten_column = governance is not None
        record = intake(s)
        existing = record['source_kind']=='existing'
        if record['source_kind'] == 'video':
            check_prompt_source(s, project, read(project),
                                d.get('remake_adoption') or (s.get('freeze') or {}).get('remake_adoption'),
                                full=True, preflight_action='analyze')
        elif existing:
            need('prompts' in record['goals'], 'GOAL_NOT_SELECTED')
            check_prompt_source(s,project,read(project))
        source={'prompt_project':copy.deepcopy(d['prompt_project']),'prompt_export':copy.deepcopy(d['prompt_export']),'prompt_state':copy.deepcopy(d['prompt_state'])}
        if governance:
            source['prompt_governance']=governance
        pin,manifest=native_prompt_execution(s,source,existing)
        need(Path(pin['producer_file']['path']).name=='prompt_workflow.py' and renderer.name=='fixed_export.py' and renderer.parent==Path(pin['producer_file']['path']).resolve().parent, 'PROMPT_RENDERER_PIN_REQUIRED')
        need(any((Path(pin['execution_manifest']['path']).resolve().parent/x['path']).resolve()==renderer and x.get('sha256')==digest(renderer) for x in manifest['files']), 'RENDERER_NOT_IN_EXECUTION_MANIFEST')
        delivery=verify_native_render(s,source,existing)
        out=Path(s['project_root'])/'work'/'novel-video-rendered'; out.mkdir(parents=True,exist_ok=True)
        code="""import sys,json,hashlib
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import prompt_workflow as w
import fixed_export as f
p=Path(sys.argv[2]); export=Path(sys.argv[3]); out=Path(sys.argv[4]); project=w.load(p); root=p.parent; batch=w.load(w.resolve(project['batch'],root)); errors=f.verify_content(w,p,export.parent,package_registered_audio=(sys.argv[5]=='true'))
if errors: print(json.dumps({'errors':errors},ensure_ascii=False));sys.exit(2)
files={}
for seg in batch['segments']:
 text=f.baseline_text(export,seg['id'])
 if not isinstance(text,str) or not text: raise ValueError('EMPTY_RENDER:'+seg['id'])
 raw=text.encode('utf8'); h=hashlib.sha256(raw).hexdigest(); dst=out/(h+'.txt')
 if dst.exists() and dst.read_bytes()!=raw: raise ValueError('RENDER_COLLISION')
 if not dst.exists(): dst.write_bytes(raw)
 files[seg['id']]={'path':str(dst.resolve()),'sha256':h}
print(json.dumps({'files':files},ensure_ascii=False))"""
        options=['-I','-S','-X','utf8'] if existing and pin is not s['modules']['prompt'] else []
        result=subprocess.run([sys.executable,*options,'-B','-c',code,str(renderer.parent),str(project),str(export),str(out),str(delivery['package_registered_audio']).lower()],capture_output=True,text=True,encoding='utf8',env=dict(os.environ,PYTHONIOENCODING='utf-8',PYTHONUTF8='1'),timeout=PROMPT_FULL_RUN_TIMEOUT if ten_column else (600 if existing else 120))
        need(result.returncode==0, 'PROMPT_RENDER_VERIFY_FAILED:'+result.stdout[:400]); files=json.loads(result.stdout)['files']
        need(isinstance(files,dict) and files, 'PROMPT_RENDER_EMPTY'); [ref(x) for x in files.values()]
        ref(d['prompt_project']); ref(d['prompt_export']); ref(d['renderer_file']); ref(pin['producer_file'])
        verify_native_render(s,source,existing)
        rid=uuid.uuid4().hex; s['renders'][rid]={**source,'project_sha256':d['prompt_project']['sha256'],'export_sha256':d['prompt_export']['sha256'],'producer_sha256':pin['producer_file']['sha256'],'renderer_sha256':d['renderer_file']['sha256'],'files':files}
        output = {'render_id':rid,'files':files}
        if existing:
            output.update(delivery=delivery, execution_manifest=pin['execution_manifest'])
        if delivery.get('creative_review'):
            output['creative_review'] = delivery['creative_review']
        return output
    if cmd == 'bind-production':
        need((s.get('freeze') or {}).get('mode')=='professional' and not s.get('production'), 'PLANNING_FREEZE_REQUIRED')
        for k in ('asset_project','asset_handoff','prompt_project','prompt_report','prompt_export','review_evidence','ffprobe','ffmpeg'): ref(d.get(k))
        need(all(k in s['modules'] for k in ('asset','prompt')), 'MODULE_PINS_REQUIRED')
        d=copy.deepcopy(d); d['adopted_module_pins']={k:copy.deepcopy(s['modules'][k]) for k in ('asset','prompt')}
        for pin in d['adopted_module_pins'].values(): verify_execution_pin(pin)
        candidate=production_inventory(s,d)
        for row in candidate['entries']:
            old=s['artifacts'].get(row['id'])
            if old and (old.get('dependencies')!=row['dependencies'] or old.get('file',{}).get('sha256')!=row['expected_file']['sha256']):
                old['invalidated']=True; s['reviews'].pop(row['id'],None)
        s['production']=copy.deepcopy(d)
        return {'status':'PRODUCTION_INVENTORY_BOUND_NOT_REVIEWED','required':len(candidate['entries'])}
    if cmd == 'repair-stage-preview':
        repair=s.get('repair'); need(repair and not repair.get('stage_freeze') and not s['claims'], 'PENDING_REPAIR_STAGE_REQUIRED')
        need(sorted(d.get('targets',[]))==sorted(repair['targets']), 'REPAIR_TARGET_MISMATCH')
        trial=copy.deepcopy(s); trial['_repair_baseline_prompt_project']=copy.deepcopy(s['production']['prompt_project']); trial['production']=None; trial['repair']=None
        return plan_repair_preview(trial,d,allow_existing_voice=True)
    if cmd == 'repair-stage':
        repair=s.get('repair'); need(repair and not repair.get('stage_freeze') and not s['claims'], 'PENDING_REPAIR_STAGE_REQUIRED')
        need(sorted(d.get('targets',[]))==sorted(repair['targets']), 'REPAIR_TARGET_MISMATCH'); trial=copy.deepcopy(s); trial['_repair_baseline_prompt_project']=copy.deepcopy(s['production']['prompt_project']); trial['production']=None; trial['repair']=None; preview=plan_repair_preview(trial,d,allow_existing_voice=True); review=read(ref(d.get('review')))
        need(review.get('project_id')==s['project_id'] and review.get('subject_sha256')==preview['subject_sha256'] and sorted(review.get('targets',[]))==preview['targets'] and sorted(review.get('affected',[]))==preview['affected'] and review.get('observation'), 'PLANNING_REPAIR_REVIEW_BINDING_REQUIRED'); ref(review.get('evidence')); independent_reviews(review,preview['subject_sha256'])
        stage=copy.deepcopy(s['freeze']); stage['asset_project']=copy.deepcopy(d['asset_project']); stage['prompt_project']=copy.deepcopy(d['prompt_project']); repair['stage_freeze']=stage; repair['stage_review']=copy.deepcopy(d['review'])
        return {'status':'REPAIR_STAGE_OPEN_NOT_READY','targets':preview['targets'],'affected':preview['affected']}
    if cmd == 'rebind-production':
        repair=s.get('repair'); need(repair and s.get('production'), 'SCOPED_REPAIR_PLAN_REQUIRED')
        for k in ('asset_project','asset_handoff','prompt_project','prompt_report','prompt_export','review_evidence','ffprobe','ffmpeg'): ref(d.get(k))
        baseline=copy.deepcopy(s)
        for reservation in baseline['reservations'].values():
            if reservation.get('quality_status')=='superseded' and reservation.get('quality_history'): reservation['quality_status']=reservation['quality_history']['previous']
        old=production_inventory(baseline,baseline['production']); trial=copy.deepcopy(s)
        if d.get('asset_project'):
            ref(d['asset_project']); trial['freeze']['asset_project']=d['asset_project']
        trial['freeze']['prompt_project']=copy.deepcopy(d['prompt_project'])
        old_actual=copy.deepcopy(s['freeze']); old_actual['asset_project']=copy.deepcopy(s['production']['asset_project']); old_actual['prompt_project']=copy.deepcopy(s['production']['prompt_project'])
        old_plan=professional_inventory(s,old_actual); new_plan=professional_inventory(trial,trial['freeze'])
        if repair.get('stage_freeze'):
            ref(repair['stage_review']); staged=professional_inventory(s,repair['stage_freeze']); arows={x['id']:x for x in staged['entries']}; brows={x['id']:x for x in new_plan['entries']}
            need(staged['described']==new_plan['described'] and set(arows)==set(brows) and set(staged['episodes'])==set(new_plan['episodes']), 'REPAIR_STAGED_SCOPE_MISMATCH')
            for key in arows:
                a=dict(arows[key]); b=dict(brows[key]); a.pop('asset_resource_ids',None); b.pop('asset_resource_ids',None)
                need(a==b, 'REPAIR_STAGED_PLAN_MISMATCH:'+key)
        old_plans={x['id']:x for x in old_plan['entries']}; new_plans={x['id']:x for x in new_plan['entries']}
        need(set(old_plans)==set(new_plans), 'PLANNING_SCOPE_CHANGED_REQUIRES_SCOPE_REVIEW')
        for key in old_plans:
            a=dict(old_plans[key]); b=dict(new_plans[key])
            if key in repair['targets'] and a['kind']=='image':
                for field in ('planned_version','planned_extension','target_filename','asset_resource_ids','scope_design_sha256'): a.pop(field,None); b.pop(field,None)
            need(a==b, 'UNPLANNED_REQUIREMENT_CHANGE:'+key)
        need(all(k in s['modules'] for k in ('asset','prompt')), 'MODULE_PINS_REQUIRED')
        d=copy.deepcopy(d); d['adopted_module_pins']={k:copy.deepcopy(s['modules'][k]) for k in ('asset','prompt')}
        for pin in d['adopted_module_pins'].values(): verify_execution_pin(pin)
        candidate=production_inventory(trial,d); before={x['id']:x for x in old['entries']}; after={x['id']:x for x in candidate['entries']}
        need(set(before)==set(after), 'PRODUCTION_SCOPE_CHANGED_REQUIRES_SCOPE_REVIEW')
        for key in before:
            if key not in repair['affected']:
                a,b=before[key],after[key]
                need(a['expected_file']['sha256']==b['expected_file']['sha256'] and a['dependencies']==b['dependencies'] and a['scope']==b['scope'], 'UNEXPECTED_UNAFFECTED_CONTENT_CHANGE:'+key)
        for key in repair['affected']:
            current=s['artifacts'].get(key); expected=after.get(key)
            if current and not current.get('invalidated') and expected and (current.get('file',{}).get('sha256')!=expected['expected_file']['sha256'] or current.get('dependencies')!=expected['dependencies']): current['invalidated']=True; s['reviews'].pop(key,None)
        s['freeze']=trial['freeze']; s['production']=copy.deepcopy(d); s['media_checks']=trial['media_checks']; s['repair']=None
        return {'status':'LOCAL_REPAIR_REBOUND_REVIEW_REQUIRED','affected':repair['affected'],'boundaries':repair['boundaries']}
    if cmd == 'plan-repair-preview': return plan_repair_preview(s,d)
    if cmd == 'plan-repair':
        preview=plan_repair_preview(s,d); review=read(ref(d.get('review')))
        need(review.get('project_id')==s['project_id'] and review.get('subject_sha256')==preview['subject_sha256'] and sorted(review.get('targets',[]))==preview['targets'] and sorted(review.get('affected',[]))==preview['affected'] and review.get('observation'), 'PLANNING_REPAIR_REVIEW_BINDING_REQUIRED')
        ref(review.get('evidence')); independent_reviews(review,preview['subject_sha256'])
        for key in preview['affected']:
            if key in s['artifacts']: s['artifacts'][key]['invalidated']=True
            s['reviews'].pop(key,None)
        s['freeze']['asset_project']=copy.deepcopy(d['asset_project']); s['freeze']['prompt_project']=copy.deepcopy(d['prompt_project'])
        return {'status':'PLANNING_REPAIR_REBOUND_REVIEW_REQUIRED','targets':preview['targets'],'affected':preview['affected']}
    if cmd == 'extend-preview':
        need((s.get('freeze') or {}).get('mode')=='professional' and not s.get('pending_extension') and not s.get('repair'), 'EXTENSION_REQUIRES_FROZEN_PLAN')
        new_asset=ref(d.get('asset_project')); new_prompt=ref(d.get('prompt_project')); old_plan=professional_inventory(s,s['freeze']); trial=copy.deepcopy(s)
        trial['freeze']['asset_project']=copy.deepcopy(d['asset_project']); trial['freeze']['prompt_project']=copy.deepcopy(d['prompt_project']); new_plan=professional_inventory(trial,trial['freeze'])
        need(old_plan['described']==new_plan['described'], 'DIRECT_DESCRIPTION_CHANGED_REQUIRES_SCOPE_REVIEW')
        old={x['id']:x for x in old_plan['entries']}; new={x['id']:x for x in new_plan['entries']}; added=sorted(set(new)-set(old))
        need(added and set(old)<=set(new) and set(old_plan['episodes'])==set(new_plan['episodes']), 'APPEND_ONLY_SCOPE_EXTENSION_REQUIRED')
        for key in old:
            a=dict(old[key]); b=dict(new[key]); ascope=set(a.pop('scope')); bscope=set(b.pop('scope')); adeps=set(a.pop('dependencies')); bdeps=set(b.pop('dependencies')); a.pop('boundaries'); b.pop('boundaries'); aeligible=set(a.pop('eligible_image_ids',[])); beligible=set(b.pop('eligible_image_ids',[]))
            need(a==b and ascope<=bscope and adeps<=bdeps and aeligible<=beligible, 'EXISTING_PLANNING_IDENTITY_CHANGED:'+key)
        subject=hashlib.sha256(json.dumps({'old_asset_sha256':s['freeze']['asset_project']['sha256'],'old_prompt_sha256':s['freeze']['prompt_project']['sha256'],'new_asset_sha256':digest(new_asset),'new_prompt_sha256':digest(new_prompt),'added_ids':added},sort_keys=True,separators=(',',':')).encode('utf8')).hexdigest()
        return {'status':'EXTENSION_REVIEW_REQUIRED','added_ids':added,'subject_sha256':subject}
    if cmd == 'extend-plan':
        need((s.get('freeze') or {}).get('mode')=='professional' and not s.get('pending_extension') and not s.get('repair') and not s['claims'], 'EXTENSION_REQUIRES_IDLE_FROZEN_PLAN')
        new_asset=ref(d.get('asset_project')); new_prompt=ref(d.get('prompt_project')); review=read(ref(d.get('review')))
        old_plan=professional_inventory(s,s['freeze']); trial=copy.deepcopy(s); trial['freeze']['asset_project']=copy.deepcopy(d['asset_project']); trial['freeze']['prompt_project']=copy.deepcopy(d['prompt_project']); new_plan=professional_inventory(trial,trial['freeze'])
        need(old_plan['described']==new_plan['described'], 'DIRECT_DESCRIPTION_CHANGED_REQUIRES_SCOPE_REVIEW')
        old={x['id']:x for x in old_plan['entries']}; new={x['id']:x for x in new_plan['entries']}; added=sorted(set(new)-set(old))
        need(added and set(old)<=set(new) and set(old_plan['episodes'])==set(new_plan['episodes']), 'APPEND_ONLY_SCOPE_EXTENSION_REQUIRED')
        for key in old:
            a=dict(old[key]); b=dict(new[key]); ascope=set(a.pop('scope')); bscope=set(b.pop('scope')); adeps=set(a.pop('dependencies')); bdeps=set(b.pop('dependencies')); a.pop('boundaries'); b.pop('boundaries'); aeligible=set(a.pop('eligible_image_ids',[])); beligible=set(b.pop('eligible_image_ids',[]))
            need(a==b and ascope<=bscope and adeps<=bdeps and aeligible<=beligible, 'EXISTING_PLANNING_IDENTITY_CHANGED:'+key)
        subject=hashlib.sha256(json.dumps({'old_asset_sha256':s['freeze']['asset_project']['sha256'],'old_prompt_sha256':s['freeze']['prompt_project']['sha256'],'new_asset_sha256':digest(new_asset),'new_prompt_sha256':digest(new_prompt),'added_ids':added},sort_keys=True,separators=(',',':')).encode('utf8')).hexdigest()
        need(review.get('project_id')==s['project_id'] and review.get('subject_sha256')==subject and review.get('added_ids')==added and review.get('observation'), 'EXTENSION_REVIEW_BINDING_REQUIRED'); ref(review.get('evidence')); independent_reviews(review,subject)
        if s.get('production'):
            s['pending_extension']={'old_freeze':copy.deepcopy(s['freeze']),'old_production':copy.deepcopy(s['production']),'added_ids':added,'review':copy.deepcopy(d['review'])}
        else:
            affected={key for key in old if old[key]['scope']!=new[key]['scope'] or old[key]['dependencies']!=new[key]['dependencies']}
            added_scope={ep for key in added for ep in new[key]['scope']}
            affected.update(key for key,row in old.items() if row['kind']=='prompt' and set(row['scope']) & added_scope)
            for key in affected:
                if key in s['artifacts']: s['artifacts'][key]['invalidated']=True
                s['reviews'].pop(key,None)
        s['freeze']=trial['freeze']
        return {'status':'EXTENSION_PLANNED_NOT_READY','added_ids':added,'subject_sha256':subject}
    if cmd == 'extend-bind':
        pending=s.get('pending_extension'); need(pending and not s['claims'], 'PENDING_EXTENSION_REQUIRED')
        for key in ('asset_project','asset_handoff','prompt_project','prompt_report','prompt_export','review_evidence','ffprobe','ffmpeg'): ref(d.get(key))
        old_state=copy.deepcopy(s); old_state['freeze']=pending['old_freeze']; old_state['production']=pending['old_production']; old_state['pending_extension']=None
        old=production_inventory(old_state,old_state['production']); trial=copy.deepcopy(s)
        planned=professional_inventory(s,s['freeze']); trial['freeze']['asset_project']=copy.deepcopy(d['asset_project']); trial['freeze']['prompt_project']=copy.deepcopy(d['prompt_project']); actual=professional_inventory(trial,trial['freeze'])
        need(planned['described']==actual['described'], 'DIRECT_DESCRIPTION_CHANGED_REQUIRES_SCOPE_REVIEW')
        plans={x['id']:x for x in planned['entries']}; facts={x['id']:x for x in actual['entries']}; need(set(plans)==set(facts) and set(planned['episodes'])==set(actual['episodes']), 'EXTENSION_PLAN_SCOPE_MISMATCH')
        for key in plans:
            a=dict(plans[key]); b=dict(facts[key]); a.pop('asset_resource_ids',None); b.pop('asset_resource_ids',None)
            need(a==b, 'EXTENSION_PLANNED_IDENTITY_OR_SCOPE_MISMATCH:'+key)
        d=copy.deepcopy(d); need(all(k in s['modules'] for k in ('asset','prompt')), 'MODULE_PINS_REQUIRED'); d['adopted_module_pins']={k:copy.deepcopy(s['modules'][k]) for k in ('asset','prompt')}
        for pin in d['adopted_module_pins'].values(): verify_execution_pin(pin)
        new=production_inventory(trial,d); before={x['id']:x for x in old['entries']}; after={x['id']:x for x in new['entries']}; added=set(pending['added_ids'])
        need(set(before)<=set(after) and set(after)-set(before)==added, 'EXTENSION_PRODUCTION_COVERAGE_MISMATCH')
        affected=set()
        for key,a in before.items():
            b=after[key]; need(all(a[k]==b[k] for k in ('id','code','kind','entity','state','owner')), 'EXISTING_IDENTITY_CHANGED:'+key)
            need(set(a['scope'])<=set(b['scope']) and set(a['dependencies'])<=set(b['dependencies']), 'EXTENSION_REMOVED_OLD_RELATION:'+key)
            newdeps=set(b['dependencies'])-set(a['dependencies']); expanded=set(b['scope'])-set(a['scope']); content_changed=a['expected_file']['sha256']!=b['expected_file']['sha256']
            need(not newdeps or newdeps<=added, 'NON_ADDITIVE_DEPENDENCY_CHANGE:'+key)
            if content_changed: need(a['kind']=='prompt' and newdeps, 'UNRELATED_CONTENT_CHANGED:'+key)
            if newdeps or expanded or content_changed: affected.add(key)
        while True:
            more={key for key,node in after.items() if set(node['dependencies']) & (affected|added)}
            if more<=affected|added: break
            affected |= more-added
        boundary={n for key in affected|added for n in after[key]['boundaries'] if n not in affected and n not in added}
        for key in affected|boundary:
            supersede_asset(s,key,pending['review'])
            if key in s['artifacts']: s['artifacts'][key]['invalidated']=True
            s['reviews'].pop(key,None)
        touched={x for x in affected|boundary|added if after[x]['kind']=='prompt'}
        if touched:
            for sid in touched: s['bindings'].pop(sid,None); supersede_raw(s,sid,pending['review'])
            for ep in {e for sid in touched for e in after[sid]['scope']}: s['sfx'].pop(ep,None)
        s['freeze']=trial['freeze']; s['production']=d; s['media_checks']=trial['media_checks']; s['pending_extension']=None
        return {'status':'EXTENSION_BOUND_REVIEW_REQUIRED','added_ids':sorted(added),'affected':sorted(affected),'boundaries':sorted(boundary)}
    if cmd == 'artifact':
        inv = validate_inventory(s); row = next((r for r in inv['entries'] if r['id'] == d.get('id')), None)
        need(row is not None, 'ARTIFACT_ID_NOT_IN_FROZEN_INVENTORY')
        need(d.get('code') == row['code'] and d.get('kind') == row['kind'] and d.get('entity') == row['entity'] and d.get('state') == row['state'] and d.get('owner') == row['owner'], 'INVENTORY_IDENTITY_MISMATCH')
        need(d.get('scope') == row['scope'] and d.get('dependencies') == row['dependencies'], 'INVENTORY_SCOPE_DEPENDENCIES_MISMATCH')
        need(d.get('producer') and d.get('producer_version') and d.get('interface_version') and d.get('author'), 'PRODUCER_INTERFACE_AUTHOR_REQUIRED')
        need(d.get('evidence_kind') in ('text','media','native_node','actual_view_listen'), 'EVIDENCE_KIND_REQUIRED')
        artifact_path=ref(d.get('file')); ref(d.get('stage_evidence'))
        if s['freeze'].get('mode') in ('professional','asset-only','voice-only') and (not s.get('production') or (s.get('repair') or {}).get('stage_freeze')):
            if row['kind']=='image': verify_image_media(d.get('ffprobe'),artifact_path)
            elif row['kind']=='voice': verify_voice_media(d.get('ffprobe'),d.get('ffmpeg'),artifact_path)
        if row.get('expected_file'): need(d['file']['sha256']==row['expected_file']['sha256'], 'SPECIALIST_ACTUAL_FILE_MISMATCH')
        if s['freeze'].get('mode') in ('professional','asset-only','voice-only') and row['kind']=='image':
            version=d.get('version'); need(isinstance(version,str) and re.fullmatch(r'v[0-9]{2,}',version) and int(version[1:]) > 0, 'IMAGE_VERSION_REQUIRED')
            need(artifact_path.name == row['code']+'_'+row['short_name']+'_'+version+row['planned_extension'], 'IMAGE_FILENAME_MISMATCH')
        if row['kind']=='image' and row['owner']=='system':
            history=[(key,r) for key,r in s['reservations'].items() if r.get('kind')=='image' and r.get('logical_id')==row['id']]
            need(not any(r.get('status')=='reserved' for _,r in history), 'IMAGE_UNRESOLVED_TASK_BLOCKS_ARTIFACT')
            if history:
                record=s['reservations'].get(d.get('reservation_id')); need(record and record.get('kind')=='image' and record.get('logical_id')==row['id'] and record.get('status')=='succeeded' and record.get('quality_status')=='pending', 'IMAGE_CURRENT_RESERVATION_REQUIRED'); ref(record.get('task_evidence'))
            else: need(not d.get('reservation_id'), 'IMAGE_RESERVATION_SOURCE_MISMATCH')
        old = s['artifacts'].get(row['id'])
        need(old is None or old.get('invalidated'), 'REPLACEMENT_REQUIRES_IMPACT')
        artifact=copy.deepcopy(d)
        if row['kind']=='voice':
            artifact['voice_source']=voice_source_from_item(s,row,d)
            if artifact['voice_source']['mode']=='image_conditioned': artifact['dependencies']=[artifact['voice_source']['source_image_id']]
            if s.get('workflow_intake') and intake(s).get('localization',{}).get('accent'): artifact['accent_binding']=voice_accent(s)
        s['artifacts'][row['id']] = artifact; return {'registered':row['id']}
    if cmd == 'voice-accent-bind':
        artifact=check_review(s,d.get('id')); need(artifact.get('kind')=='voice', 'VOICE_ARTIFACT_REQUIRED')
        binding=voice_accent(s); subject=semantic_hash({'project_id':s['project_id'],'id':d['id'],'file_sha256':artifact['file']['sha256'],'scope':artifact['scope'],'accent':binding})
        review=read(ref(d.get('review'))); need(review.get('project_id')==s['project_id'] and review.get('id')==d['id'] and review.get('scope')==artifact['scope'] and review.get('subject_sha256')==subject and review.get('evidence_kind')=='actual_view_listen' and review.get('observation') and review.get('open_issues')==[], 'VOICE_ACCENT_REVIEW_REQUIRED')
        ref(review.get('evidence')); independent_reviews(review,subject); binding['review']=copy.deepcopy(d['review']); artifact['accent_binding']=binding
        return {'id':d['id'],'status':'VOICE_ACCENT_REVIEW_BOUND','subject_sha256':subject}
    if cmd == 'voice-source-preview':
        inv=validate_inventory(s); row=next((r for r in inv['entries'] if r['id']==d.get('id') and r['kind']=='voice'),None); artifact=s['artifacts'].get(d.get('id'))
        need(row and artifact and not artifact.get('invalidated') and not artifact.get('voice_source'), 'VOICE_SOURCE_ATTACH_TARGET_REQUIRED')
        source=voice_source_from_item(s,row,dict(d,file=artifact['file'])); subject=semantic_hash({'artifact_sha256':artifact['file']['sha256'],'source':source})
        return {'id':row['id'],'subject_sha256':subject,'source':source}
    if cmd == 'attach-voice-source':
        inv=validate_inventory(s); row=next((r for r in inv['entries'] if r['id']==d.get('id') and r['kind']=='voice'),None); artifact=s['artifacts'].get(d.get('id'))
        need(row and artifact and not artifact.get('invalidated') and not artifact.get('voice_source'), 'VOICE_SOURCE_ATTACH_TARGET_REQUIRED')
        payload=dict(d,file=artifact['file']); source=voice_source_from_item(s,row,payload); review=read(ref(d.get('review')))
        subject=semantic_hash({'artifact_sha256':artifact['file']['sha256'],'source':source})
        need(review.get('project_id')==s['project_id'] and review.get('subject_sha256')==subject and review.get('observation'), 'VOICE_SOURCE_REVIEW_REQUIRED'); ref(review.get('evidence')); independent_reviews(review,subject)
        artifact['voice_source']=source; s['reviews'].pop(row['id'],None)
        for other in inv['entries']:
            if other['kind']=='prompt' and (row['id'] in other.get('dependencies',[]) or (not s.get('production') and set(other['scope']) & set(row['scope']))):
                if other['id'] in s['artifacts']: s['artifacts'][other['id']]['invalidated']=True
                s['reviews'].pop(other['id'],None)
        return {'id':row['id'],'status':'VOICE_SOURCE_ATTACHED_REVIEW_REQUIRED','subject_sha256':subject}
    if cmd == 'review':
        a = s['artifacts'].get(d.get('id')); need(a and not a.get('invalidated'), 'ARTIFACT_MISSING_OR_STALE')
        ref(a['file']); ref(d.get('evidence'))
        need(d.get('subject_sha256') == a['file']['sha256'] and d.get('scope') == a['scope'], 'REVIEW_VERSION_SCOPE_MISMATCH')
        people = [d.get('author_review'),d.get('main_review'),d.get('partner_review')]
        need(all(isinstance(x,dict) and x.get('reviewer') and x.get('observation') and x.get('version') == a['file']['sha256'] for x in people), 'THREE_ACTUAL_REVIEWS_REQUIRED')
        need(people[0]['reviewer'] == a['author'] and len({x['reviewer'] for x in people}) == 3, 'DISTINCT_REVIEWERS_REQUIRED')
        for person in people: ref(person.get('evidence'))
        times = [timestamp(x.get('at')) for x in people]; discussion = timestamp(d.get('discussion_at'))
        need(all(t < discussion for t in times) and d.get('discussion') and d.get('open_issues') == [], 'INDEPENDENT_REVIEW_BEFORE_DISCUSSION_REQUIRED')
        s['reviews'][d['id']] = copy.deepcopy(d); return {'reviewed':d['id']}
    if cmd == 'claim':
        owner = d.get('owner'); phase = d.get('phase'); need(owner and phase in ('creative','platform','post','render'), 'OWNER_PHASE_REQUIRED')
        execution=d.get('execution'); need(isinstance(execution,dict) and execution.get('model') and execution.get('reasoning_effort') and execution.get('spawn_call_id'), 'ACTUAL_AGENT_EXECUTION_RECORD_REQUIRED'); ref(execution.get('spawn_evidence'))
        slots = d.get('actual_runtime_slots'); need(type(slots) is int and slots >= 2, 'ACTUAL_RUNTIME_SLOTS_REQUIRED')
        claims = s['claims']; need(owner not in claims, 'OWNER_ALREADY_CLAIMED')
        audio_claims = (s.get('series_narration') or {}).get('claims', {}).values()
        need(all(c['owner'] != owner and c['execution'].get('mode') != 'local' for c in audio_claims), 'SERIES_OWNER_ALREADY_WORKING')
        need(len(claims) + len(audio_claims) + 3 <= min(slots, 9), 'RUNTIME_CAPACITY_EXCEEDED')
        limits = {'creative':7,'platform':2,'post':2,'render':1}
        team=d.get('team')
        if phase=='creative':
            need(team in ('asset','prompt','spare'), 'CREATIVE_TEAM_REQUIRED')
            if team in ('asset','prompt'): need(sum(x['phase']=='creative' and x.get('team') in ('asset','prompt') for x in claims.values())<6, 'CREATIVE_POOL_CAPACITY_EXCEEDED')
            need(sum(x.get('team')==team and x['phase']=='creative' for x in claims.values()) < {'asset':4,'prompt':4,'spare':1}[team], 'CREATIVE_TEAM_CAPACITY_EXCEEDED')
        if phase == 'platform' and d.get('platform_three_evidence'):
            evidence=read(ref(d['platform_three_evidence'])); need(evidence.get('project_id')==s['project_id'] and evidence.get('platform_project_id')==s['settings'].get('platform_project_id') and evidence.get('status')=='verified' and evidence.get('reviewer') and evidence.get('observation') and evidence.get('open_issues')==[], 'PLATFORM_THREE_ACTUAL_EVIDENCE_REQUIRED'); ref(evidence.get('evidence')); limits['platform'] = 3
        need(sum(x['phase'] == phase for x in claims.values()) < limits[phase], 'PHASE_CAPACITY_EXCEEDED')
        episode = d.get('episode'); resources = d.get('resources', [])
        need(isinstance(resources,list) and all(isinstance(x,str) and x for x in resources) and len(set(resources)) == len(resources), 'RESOURCE_LIST_REQUIRED')
        if episode:
            episodes=validate_inventory(s)['episodes'] if s.get('freeze') else (production_scope(intake(s)) or (s.get('existing_media') or {}).get('scope',[]))
            need(episode in episodes, 'UNKNOWN_EPISODE')
            need(s['owners'].get(episode,owner) == owner, 'EPISODE_OWNER_TRANSFER_REQUIRED')
            need(not any(c.get('episode') == episode for c in claims.values()), 'EPISODE_ALREADY_CLAIMED'); s['owners'][episode] = owner
        active = {x for c in claims.values() for x in c['resources']}
        need(not active.intersection(resources), 'EXCLUSIVE_RESOURCE_BUSY')
        if phase == 'platform': ready(s); need(episode, 'PLATFORM_EPISODE_REQUIRED')
        if phase == 'render': need('render' in resources, 'RENDER_RESOURCE_REQUIRED')
        claims[owner] = {'phase':phase,'team':team,'episode':episode,'resources':resources,'actual_runtime_slots':slots,'execution':copy.deepcopy(execution)}; s['ever_claimed']=True
        return {'claimed':owner}
    if cmd == 'lease':
        owner=d.get('owner'); claim=s['claims'].get(owner); values=d.get('resources')
        need(claim and isinstance(values,list) and values and all(isinstance(x,str) and x for x in values) and len(values)==len(set(values)), 'OWNER_AND_RESOURCE_LIST_REQUIRED')
        active={x for key,c in s['claims'].items() if key!=owner for x in c['resources']}
        need(not active.intersection(values), 'EXCLUSIVE_RESOURCE_BUSY')
        need(not set(values).intersection(claim['resources']), 'RESOURCE_ALREADY_LEASED')
        claim['resources'].extend(values); return {'owner':owner,'leased':values}
    if cmd == 'platform-action':
        claim=s['claims'].get(d.get('owner')); need(claim and claim['phase']=='platform' and 'account-clipboard-focus' in claim['resources'], 'PLATFORM_FOCUS_LEASE_REQUIRED')
        ready(s); return {'owner':d['owner'],'episode':claim['episode'],'status':'ACTION_PERMITTED_BY_RECORDED_STATE'}
    if cmd == 'transfer':
        episode, old, new = d.get('episode'), d.get('old_owner'), d.get('new_owner')
        need(old and new and old != new and s['owners'].get(episode) == old and old not in s['claims'], 'OWNER_EXIT_REQUIRED')
        ref(d.get('exit_evidence')); s['owners'][episode] = new; return {'episode':episode,'owner':new}
    if cmd == 'design-preview':
        inv=validate_inventory(s); kind=d.get('kind'); row=next((x for x in inv['entries'] if x['id']==d.get('logical_id')),None)
        need(row and kind in ('image','voice','video','hd') and ((kind==row['kind']) if kind in ('image','voice') else row['kind']=='prompt'), 'FROZEN_LOGICAL_ID_REQUIRED')
        need(not(kind=='image' and row['owner']=='user'), 'USER_OWNED_IMAGE_FORBIDDEN')
        return {'logical_id':row['id'],'kind':kind,'design_sha256':authoritative_design(s,row,kind,d)}
    if cmd == 'authorize-retry':
        inv=validate_inventory(s); decision_path=ref(d.get('decision')); decision=read(decision_path)
        need(decision.get('project_id')==s['project_id'] and decision.get('logical_id') in {x['id'] for x in inv['entries']} and decision.get('kind') in ('image','voice','video','hd'), 'RETRY_DECISION_TARGET_REQUIRED')
        n=decision.get('additional_attempts'); h=decision.get('design_sha256')
        need(type(n) is int and 1<=n<=3 and isinstance(h,str) and re.fullmatch(r'[0-9a-f]{64}',h) and decision.get('authorized_by') and decision.get('user_decision'), 'EXPLICIT_RETRY_DECISION_REQUIRED'); ref(decision.get('evidence'))
        key=d['decision']['sha256']; need(key not in s['retry_decisions'], 'RETRY_DECISION_ALREADY_RECORDED')
        s['retry_decisions'][key]=copy.deepcopy(d['decision']); return {'decision_sha256':key,'additional_attempts':n}
    if cmd == 'budget':
        decision=read(ref(d.get('decision'))); old=s['settings'].get('approved_budget','0'); amount=money(decision.get('approved_budget'))
        need(decision.get('project_id')==s['project_id'] and decision.get('previous_budget')==old and decision.get('authorized_by') and decision.get('user_decision') and amount>0, 'EXPLICIT_BUDGET_DECISION_REQUIRED'); ref(decision.get('evidence'))
        used=sum(money(r['amount'] if r['status']=='reserved' else r['charged']) for r in s['reservations'].values()); need(amount>=used, 'BUDGET_BELOW_COMMITTED_AMOUNT')
        s['settings']['approved_budget']=str(amount); s['settings']['authorization']=copy.deepcopy(d['decision']); return {'approved_budget':str(amount),'committed':str(used)}
    if cmd == 'reserve':
        inv = validate_inventory(s); kind = d.get('kind'); target = d.get('logical_id')
        owner = d.get('owner'); claim = s['claims'].get(owner)
        need(claim and 'budget' in claim['resources'], 'BUDGET_LEASE_REQUIRED')
        row = next((r for r in inv['entries'] if r['id'] == target), None)
        need(row and row['required'] and kind in ('image','voice','video','hd'), 'FROZEN_LOGICAL_ID_REQUIRED')
        need((kind == row['kind']) if kind in ('image','voice') else row['kind'] == 'prompt', 'OPERATION_KIND_MISMATCH')
        need(not (kind == 'image' and row['owner'] == 'user'), 'USER_OWNED_IMAGE_FORBIDDEN')
        if kind=='image' and s['freeze'].get('mode')=='asset-only': need(row.get('disposition') in ('generate','variant'), 'IMAGE_GENERATION_DISPOSITION_REQUIRED')
        if kind in ('video','hd'):
            ready(s); bound=s.get('bindings',{}).get(target); need(bound, 'NATIVE_BINDING_REQUIRED'); binding=validate_binding(s,bound,target)
            quote=read(ref(d.get('quote_evidence'))); need(quote.get('project_id')==s['project_id'] and quote.get('platform_project_id')==s['settings']['platform_project_id'] and quote.get('logical_id')==target and quote.get('kind')==kind and money(quote.get('amount'))==money(d.get('amount')) and quote.get('reviewer') and quote.get('observation') and quote.get('observed_at'), 'LIVE_QUOTE_EVIDENCE_REQUIRED'); timestamp(quote['observed_at']); ref(quote.get('evidence'))
            if kind=='video':
                unit = next(x for x in binding['segments'] if x['id'] == target)
                quoted_duration = quote.get('seconds')
                need(money(d.get('amount')) == money(unit['quoted_cost'])
                     and native_video_model(quote.get('model')) == '九梦2.5pro'
                     and str(quote.get('quality', '')).lower() == str(unit.get('quality', '')).lower() == default_video_quality(row)
                     and quoted_duration == unit['seconds'], 'RESERVATION_QUOTE_MISMATCH')
            else: need(quote.get('model') and quote.get('quality') and type(quote.get('seconds')) is int, 'HD_SETTINGS_EVIDENCE_REQUIRED')
        if kind == 'voice':
            candidates = [dep for dep in row.get('eligible_image_ids',[]) if any(r['id']==dep and r['kind']=='image' and r['entity']==row['entity'] for r in inv['entries'])]
            selected=d.get('source_image_id'); need(selected in candidates, 'EXPLICIT_PERSON_IMAGE_REQUIRED'); candidates=[selected]
            accepted = False
            for dep in candidates:
                try: check_review(s,dep); accepted = True; break
                except (ValueError,OSError): pass
            need(accepted, 'PERSON_ADOPTED_IMAGE_REQUIRED')
            ref(d.get('voice_prompt'))
        if kind == 'hd':
            raw=s['raw'].get(target,{}).get('video'); need(raw, 'ACCEPTED_RAW_ACTUAL_QA_REQUIRED'); ref(raw['file']); ref(raw['qa']); ref(raw['native_evidence'])
        design = d.get('design_sha256'); need(isinstance(design,str) and len(design)==64 and all(c in '0123456789abcdef' for c in design), 'DESIGN_HASH_REQUIRED')
        need(design==authoritative_design(s,row,kind,d), 'DESIGN_NOT_BOUND_TO_ADOPTED_INPUT')
        need(s['settings'].get('authorization') and s['settings'].get('approved_budget') is not None, 'BUDGET_AUTHORIZATION_REQUIRED')
        ref(d.get('authorization')); need(d['authorization'] == s['settings']['authorization'], 'BUDGET_AUTHORIZATION_MISMATCH')
        past = [r for r in s['reservations'].values() if r['kind']==kind and r['logical_id']==target]
        need(not any(r['status'] == 'reserved' for r in past), 'UNRESOLVED_SUBMISSION_BLOCKS_RETRY')
        extra=None
        if len(past)>=3 or (past and past[-1]['design_sha256']!=design):
            key=d.get('decision_sha256'); need(key in s['retry_decisions'], 'RETRY_OR_DESIGN_CHANGE_REQUIRES_USER_DECISION')
            decision=read(ref(s['retry_decisions'][key])); need(decision.get('project_id')==s['project_id'] and decision.get('logical_id')==target and decision.get('kind')==kind and decision.get('design_sha256')==design, 'RETRY_DECISION_MISMATCH')
            need(sum(x.get('decision_sha256')==key for x in past)<decision['additional_attempts'], 'RETRY_DECISION_EXHAUSTED'); extra=key
        need(not any(r['status']=='succeeded' and r.get('quality_status') not in ('rejected','superseded') for r in past), 'SUCCESS_PENDING_QA_OR_ALREADY_ADOPTED')
        if kind in ('image','voice') and target in s['artifacts']:
            try: check_review(s,target)
            except (ValueError,OSError,KeyError): pass
            else: raise ValueError('ADOPTED_ASSET_REQUIRES_IMPACT')
        amount = money(d.get('amount')); need(amount > 0, 'POSITIVE_RESERVATION_REQUIRED')
        used = sum(money(r['amount'] if r['status']=='reserved' else r['charged']) for r in s['reservations'].values())
        need(used + amount <= money(s['settings']['approved_budget']), 'APPROVED_BUDGET_EXCEEDED')
        rid = uuid.uuid4().hex; s['reservations'][rid] = {'kind':kind,'logical_id':target,'design_sha256':design,'amount':str(amount),'status':'reserved','charged':None,'authorization':d['authorization'],'decision_sha256':extra}
        if kind=='voice':
            s['reservations'][rid].update(source_image_id=d['source_image_id'],source_image_sha256=check_review(s,d['source_image_id'])['file']['sha256'],voice_prompt=copy.deepcopy(d['voice_prompt']))
        elif kind=='video': s['reservations'][rid]['design_inputs']={'segment':copy.deepcopy(row['expected_file']),'dependencies':{x:copy.deepcopy(check_review(s,x)['file']) for x in row['dependencies']}}
        elif kind=='hd': s['reservations'][rid]['design_inputs']={'raw':copy.deepcopy(s['raw'][target]['video']['file'])}
        else: s['reservations'][rid]['design_inputs']={'asset_project':copy.deepcopy(s['freeze'].get('asset_project'))}
        return {'reservation_id':rid,'attempt':len(past)+1,'status':'reserved'}
    if cmd == 'resolve':
        r = s['reservations'].get(d.get('reservation_id')); need(r, 'OPEN_RESERVATION_REQUIRED')
        task_id=d.get('task_id')
        task_key = task_id_key(task_id)
        need(d.get('status') in ('succeeded','failed') and task_key is not None, 'TASK_RESULT_REQUIRED')
        ref(d.get('task_evidence'))
        charged = money(d.get('charged'))
        if r['status']!='reserved':
            need(r['status']==d['status'] and task_id_key(r.get('task_id'))==task_key and money(r.get('charged'))==charged and (r.get('task_evidence') or {}).get('sha256')==d['task_evidence']['sha256'], 'SETTLEMENT_CONFLICT')
            return {'resolved':d['reservation_id'],'charged':r['charged'],'replayed':True}
        need(not any(key!=d['reservation_id'] and item.get('status') in ('succeeded','failed') and task_id_key(item.get('task_id'))==task_key for key,item in s['reservations'].items()), 'TASK_ALREADY_SETTLED')
        r.update(status=d['status'],charged=str(charged),task_id=task_id,task_evidence=d['task_evidence'],quality_status=('pending' if d['status']=='succeeded' else None))
        return {'resolved':d['reservation_id'],'charged':str(charged)}
    if cmd == 'module':
        name=d.get('name'); fp=d.get('semantic_fingerprint')
        need(name and d.get('producer_version') and isinstance(d.get('contract_major'),int) and isinstance(fp,str) and re.fullmatch(r'[0-9a-f]{64}',fp), 'MODULE_VERSION_CONTRACT_FINGERPRINT_REQUIRED')
        ref(d.get('producer_file')); ref(d.get('contract_file'))
        new={k:copy.deepcopy(d[k]) for k in ('producer_version','contract_major','semantic_fingerprint','producer_file','contract_file')}
        if name in ('asset','prompt'):
            manifest_path=ref(d.get('execution_manifest')); manifest=read(manifest_path); new['execution_manifest']=copy.deepcopy(d['execution_manifest']); new['execution_revision']=manifest.get('candidate_revision',manifest.get('revision')); verify_current_execution_pin(name,new)
        old=s['modules'].get(name)
        if old:
            need(d['contract_major']==old['contract_major'], 'BREAKING_MAJOR_REQUIRES_ADAPTER')
            need(d.get('tested_before')==old, 'EXACT_OLD_MODULE_PIN_REQUIRED')
            test=read(ref(d.get('test_evidence')))
            subjects={key:value['file']['sha256'] for key,value in s['artifacts'].items() if not value.get('invalidated')}
            for value in s['artifacts'].values():
                if not value.get('invalidated'): ref(value['file'])
            need(test.get('before')==old and test.get('after')==new and test.get('subjects')==subjects and test.get('status')=='pass' and test.get('reviewer') and test.get('observation') and test.get('open_issues')==[], 'COMPATIBILITY_TEST_AND_REVIEW_REQUIRED')
            ref(test.get('test_output'))
        s['modules'][name]=new
        return {'module':name,'content_reviews_preserved':True}
    if cmd == 'impact':
        inv = validate_inventory(s); nodes = {r['id']:r for r in inv['entries']}; targets = d.get('targets')
        need(inv['coverage_complete'] and isinstance(targets,list) and targets and set(targets) <= set(nodes), 'COMPLETE_ADOPTED_MAPPING_REQUIRED')
        affected = set(targets)
        while True:
            more = {k for k,v in nodes.items() if set(v['dependencies']) & affected}
            if more <= affected: break
            affected |= more
        boundary = {b for k in affected for b in nodes[k]['boundaries']} - affected
        if d.get('apply'):
            need(not s.get('repair'), 'REPAIR_ALREADY_PENDING')
            ref(d.get('change_evidence'))
            for key in affected | boundary:
                supersede_asset(s,key,d['change_evidence'])
                if key in s['artifacts']: s['artifacts'][key]['invalidated'] = True
                s['reviews'].pop(key,None)
            affected_segments={x for x in affected|boundary if nodes[x]['kind']=='prompt'}
            if affected_segments:
                for sid in affected_segments: s['bindings'].pop(sid,None); supersede_raw(s,sid,d['change_evidence'])
                for episode in {ep for sid in affected_segments for ep in nodes[sid]['scope']}: s['sfx'].pop(episode,None)
            s['repair']={'targets':list(targets),'affected':sorted(affected),'boundaries':sorted(boundary)}
        return {'affected':sorted(affected),'boundary_review':sorted(boundary),'applied':bool(d.get('apply'))}
    if cmd == 'reject-quality':
        r=s['reservations'].get(d.get('reservation_id')); need(r and r['status']=='succeeded' and r.get('quality_status')=='pending', 'SUCCESS_AWAITING_QA_REQUIRED')
        file=ref(d.get('file')); qa=read(ref(d.get('qa'))); ref(d.get('native_evidence'))
        if r['kind'] in ('image','voice'):
            existing=s['artifacts'].get(r['logical_id'])
            if existing and not existing.get('invalidated') and existing.get('file',{}).get('sha256')==digest(file):
                try: check_review(s,r['logical_id'])
                except (ValueError,OSError,KeyError): existing['invalidated']=True; s['reviews'].pop(r['logical_id'],None)
                else: raise ValueError('ADOPTED_ASSET_REQUIRES_IMPACT')
        need(qa.get('project_id')==s['project_id'] and qa.get('logical_id')==r['logical_id'] and qa.get('kind')==r['kind'] and qa.get('task_id')==r['task_id'] and qa.get('file_sha256')==digest(file) and qa.get('adopted') is False and qa.get('evidence_kind')=='actual_view_listen' and qa.get('observation'), 'ACTUAL_QUALITY_REJECTION_REQUIRED')
        ref(qa.get('evidence')); independent_reviews(qa,digest(file)); r['quality_status']='rejected'; r['quality_evidence']=copy.deepcopy(d)
        return {'reservation_id':d['reservation_id'],'quality_status':'rejected'}
    if cmd == 'binding':
        inv=ready(s); ref(d.get('receipt')); ref(d.get('review'))
        binding={k:copy.deepcopy(v) for k,v in d.items() if k!='previous_binding_sha256'}
        receipt=validate_binding(s,binding)
        if 'previous_binding_sha256' in d:
            units=receipt['segments']; need(len(units)==1, 'BINDING_CORRECTION_SINGLE_SEGMENT_REQUIRED')
            unit=units[0]; sid=unit['id']; old=s['bindings'].get(sid)
            need(old and d['previous_binding_sha256']==semantic_hash(old), 'BINDING_CORRECTION_PREVIOUS_MISMATCH')
            previous=validate_binding(s,old,sid); before=next(x for x in previous['segments'] if x['id']==sid)
            need(str(before.get('quality','')).lower()=='480p' and str(unit.get('quality','')).lower()=='720p', 'BINDING_CORRECTION_QUALITY_ONLY')
            def identity(value):
                result=copy.deepcopy(value)
                for key in ('quality','quoted_cost','settings_evidence','evidence'): result.pop(key,None)
                result['model'] = native_video_model(result['model'])
                result['saved_prompt']=result['saved_prompt']['sha256']
                for item in result['references']: item.pop('evidence',None)
                result['references'].sort(key=lambda item:item['id'])
                return result
            need(identity(before)==identity(unit), 'BINDING_CORRECTION_IDENTITY_CHANGED')
            need(not any(r.get('logical_id')==sid and r.get('kind') in ('video','hd') and
                         (r.get('status')=='reserved' or (r.get('status')=='succeeded' and r.get('quality_status')=='pending'))
                         for r in s['reservations'].values()), 'BINDING_CORRECTION_UNRESOLVED_TASK')
            s.setdefault('binding_history',[]).append({'segment':sid,'binding':copy.deepcopy(old),'replacement':copy.deepcopy(binding)})
            s['bindings'][sid]=binding
            return {'binding':'NATIVE_READBACK_CORRECTED','segments':[sid], 'previous_binding_sha256':d['previous_binding_sha256']}
        ids=[u['id'] for u in receipt['segments']]; need(not set(ids).intersection(s['bindings']), 'NATIVE_SEGMENT_ALREADY_REGISTERED')
        rows={r['id']:r for r in inv['entries'] if r['kind']=='prompt'}
        need(all(str(u.get('quality','')).lower()==default_video_quality(rows[u['id']]) for u in receipt['segments']), 'NATIVE_GENERATION_SETTINGS_MISMATCH')
        for sid in ids: s['bindings'][sid]=copy.deepcopy(binding)
        return {'binding':'NATIVE_READBACK_RECORDED','segments':ids}
    if cmd == 'raw':
        inv=ready(s); sid=d.get('logical_id'); bound=s.get('bindings',{}).get(sid); need(bound, 'NATIVE_BINDING_REQUIRED'); validate_binding(s,bound,sid)
        kind=d.get('kind'); need(kind in ('video','hd') and sid in {r['id'] for r in inv['entries'] if r['kind']=='prompt'}, 'RAW_SEGMENT_KIND_REQUIRED')
        r=s['reservations'].get(d.get('reservation_id')); need(r and r['kind']==kind and r['logical_id']==sid and r['status']=='succeeded' and r.get('quality_status')=='pending', 'SUCCESSFUL_GENERATION_RESERVATION_REQUIRED')
        if kind=='hd': need(s['raw'].get(sid,{}).get('video'), 'ACCEPTED_RAW_ACTUAL_QA_REQUIRED')
        file=ref(d.get('file')); need(file.suffix.lower() in ('.mp4','.mov','.mkv','.webm','.m4v'), 'VIDEO_FILE_REQUIRED'); probe_media(s['production']['ffprobe'],file,'video'); probe_media(s['production']['ffprobe'],file,'audio'); ref(d.get('native_evidence'))
        qa=read(ref(d.get('qa'))); need(qa.get('project_id')==s['project_id'] and qa.get('logical_id')==sid and qa.get('kind')==kind and qa.get('task_id')==r['task_id'] and qa.get('file_sha256')==digest(file) and qa.get('adopted') is True and qa.get('evidence_kind')=='actual_view_listen' and qa.get('observation'), 'ACTUAL_VIDEO_QA_REQUIRED')
        ref(qa.get('evidence')); independent_reviews(qa,digest(file)); need(kind not in s['raw'].get(sid,{}), 'VIDEO_ALREADY_REGISTERED')
        if intake(s)['source_kind']=='video':
            _,_,map_path,mapping,checker=remake_media_context(s)
            targets=[shot['target'] for event in mapping.get('entries',[]) for shot in event.get('shots',[]) if shot.get('target','').startswith(sid+'/')]
            comparison=checker.validate_comparison({'file':d['file'],'source_comparison':qa.get('source_comparison')},ref(d['qa']).parent,
                project_id=s['project_id'],source_map=mapping,source_map_path=map_path,targets=targets,video_path=file,required=True)
            d['source_comparison_files']={value:digest(value) for value in comparison['files']}
        r['quality_status']='adopted'; s['raw'].setdefault(sid,{})[kind]=copy.deepcopy(d); return {'logical_id':sid,'kind':kind,'downloaded_accepted':True}
    if cmd == 'sfx':
        existing=intake(s)['source_kind']=='existing'
        existing_inputs=verify_existing_media(s) if existing else None
        inv={'episodes':existing_inputs['scope']} if existing else ready(s)
        if existing: s['production']={'ffprobe':copy.deepcopy(existing_inputs['ffprobe'])}
        ep=d.get('episode'); need(ep in inv['episodes'], 'UNKNOWN_EPISODE')
        if d.get('mode')=='existing':
            manifest=ref(d.get('manifest')); spec=read(manifest); video=ref(d.get('mixed_video')); events=spec.get('events')
            need(spec.get('interface_version')=='sfx-timeline/v1' and (manifest.parent/spec.get('final_video','')).resolve()==video and isinstance(events,list) and events, 'EXISTING_SFX_MANIFEST_REQUIRED')
            ids=[e.get('id') for e in events]; need(all(ids) and len(set(ids))==len(ids), 'SFX_EVENT_IDS_REQUIRED')
            need(all(e.get('existing_audio_check',{}).get('status')=='present' and e.get('existing_audio_check',{}).get('evidence') for e in events), 'ALL_EXISTING_SFX_EVIDENCE_REQUIRED')
            qa=read(ref(d.get('review_evidence'))); need(qa.get('project_id')==s['project_id'] and qa.get('episode')==ep and qa.get('mixed_video_sha256')==digest(video) and qa.get('evidence_kind')=='actual_view_listen' and qa.get('reviewer') and qa.get('observation') and qa.get('open_issues')==[], 'SFX_ACTUAL_QA_BINDING_REQUIRED'); ref(qa.get('evidence')); independent_reviews(qa,digest(video))
            probe_media(s['production']['ffprobe'],video,'video'); probe_media(s['production']['ffprobe'],video,'audio'); peak=true_peak(d.get('ffmpeg'),video)
            record=copy.deepcopy(d); record['true_peak_dbfs']=peak; s['sfx'][ep]=record
            return {'episode':ep,'sfx_recorded':True,'mode':'existing','true_peak_dbfs':peak}
        receipt=read(ref(d.get('receipt'))); need(receipt.get('producer')=='ffmpeg-skill/scripts/_sfx_timeline.py' and receipt.get('interface_version')=='sfx-timeline/v1' and receipt.get('producer_version')==d.get('producer_version'), 'SFX_PROFESSIONAL_RECEIPT_REQUIRED')
        manifest=ref({'path':receipt.get('manifest',''),'sha256':receipt.get('manifest_sha256','')}); spec=read(manifest)
        need(spec.get('interface_version')=='sfx-timeline/v1', 'SFX_MANIFEST_REQUIRED')
        source=ref({'path':receipt.get('final_video',''),'sha256':receipt.get('final_video_sha256','')}); output=ref({'path':receipt.get('output',''),'sha256':receipt.get('output_sha256','')})
        need((manifest.parent / spec.get('final_video','')).resolve()==source, 'SFX_VIDEO_BINDING_MISMATCH')
        events=spec.get('events'); need(isinstance(events,list) and events, 'SFX_EVENTS_REQUIRED')
        ids=[e.get('id') for e in events]; need(all(ids) and len(set(ids))==len(ids), 'SFX_EVENT_IDS_REQUIRED')
        for e in events:
            check=e.get('existing_audio_check',{}); need(check.get('status') in ('absent','present') and check.get('evidence'), 'SFX_EXISTING_AUDIO_EVIDENCE_REQUIRED')
        actual={e['id']:e for e in receipt.get('events',[])}; skipped={e['id']:e for e in receipt.get('skipped_existing',[])}
        need(set(actual)=={e['id'] for e in events if e['existing_audio_check']['status']=='absent'} and set(skipped)=={e['id'] for e in events if e['existing_audio_check']['status']=='present'}, 'SFX_EVENT_COVERAGE_MISMATCH')
        for event in actual.values(): ref({'path':event.get('source',''),'sha256':event.get('source_sha256','')})
        probe_media(s['production']['ffprobe'],output,'audio')
        mix=ref(d.get('mixed_video')); m=read(ref(d.get('mix_report'))); sound=m.get('audio',{})
        need(m.get('status')=='completed' and m.get('verified') is True and m.get('dry_run') is False and Path(m.get('output','')).resolve()==mix and sound.get('effects') is True and sound.get('effects_volume')==0 and 'music_volume' not in sound, 'SFX_MIX_REPORT_REQUIRED')
        commands=m.get('commands',[]); need(isinstance(commands,list) and any(str(source) in str(x) and str(output) in str(x) and str(mix) in str(x) for x in commands), 'SFX_MIX_INPUT_BINDING_REQUIRED')
        verify_mix_main(sound,source,receipt['final_video_sha256'])
        verify_mix_graph(m,source,output,mix,receipt,s['production']['ffprobe'])
        probe_media(s['production']['ffprobe'],mix,'video'); probe_media(s['production']['ffprobe'],mix,'audio')
        qa=read(ref(d.get('review_evidence')))
        need(qa.get('project_id')==s['project_id'] and qa.get('episode')==ep and qa.get('mixed_video_sha256')==digest(mix) and qa.get('source_video_sha256')==digest(source) and qa.get('sfx_sha256')==digest(output) and qa.get('evidence_kind')=='actual_view_listen' and qa.get('reviewer') and qa.get('observation') and qa.get('open_issues')==[], 'SFX_ACTUAL_QA_BINDING_REQUIRED')
        ref(qa.get('evidence')); independent_reviews(qa,digest(mix)); pin=s['modules'].get('sfx'); need(pin and pin.get('contract_major')==1 and d.get('producer_version')==pin.get('producer_version'), 'SFX_PRODUCER_VERSION_REQUIRED'); ref(pin['producer_file']); ref(pin['contract_file'])
        peak=true_peak(d.get('ffmpeg'),mix); record=copy.deepcopy(d); record['true_peak_dbfs']=peak; s['sfx'][ep]=record; return {'episode':ep,'sfx_recorded':True,'true_peak_dbfs':peak,'note':'Evidence recorded; actual quality remains a human judgment.'}
    if cmd == 'finalize':
        if 'final' not in intake(s)['goals']:
            status=selected_goal_status(s); need(status['complete'], 'SELECTED_GOALS_INCOMPLETE:'+','.join(status['blockers']))
            s['finished']={'kind':'selected_goals','input':copy.deepcopy(d),'goals':copy.deepcopy(status['goals']),'details':copy.deepcopy(status['details'])}
            return {'status':'selected_goals_finished','goals':status['goals'],'details':status['details']}
        status=selected_goal_status(s,final_candidate=d)
        need(status['complete'], 'SELECTED_GOALS_INCOMPLETE:'+','.join(status['blockers']))
        if intake(s)['source_kind']=='existing': s['production']={'ffprobe':copy.deepcopy(verify_existing_media(s)['ffprobe'])}
        s['finished']=copy.deepcopy(d)
        return {'status':'finished','scope':d['scope'],'note':'Recorded evidence; actual quality and provenance require human review.'}
    raise ValueError('UNKNOWN_COMMAND')

def register_review_project(s, path):
    projects = s.setdefault('prompt_review_projects', [])
    for project in (s.get('prompt_review_project'), str(path)):
        if project and project not in projects:
            projects.append(project)
    s['prompt_review_project'] = str(path)


def review_project(s, data, claimed_path=None):
    src = data.get('prompt_project')
    frozen = (s.get('freeze') or {}).get('prompt_project') or {}
    bound = claimed_path or s.get('prompt_review_project') or frozen.get('path')
    path = ref(src) if src else (Path(bound).resolve() if bound else None)
    need(path is not None and path.is_file(), 'PROMPT_REVIEW_PROJECT_REQUIRED')
    need(not claimed_path or Path(claimed_path).resolve() == path, 'PROMPT_REVIEW_PROJECT_MISMATCH')
    project = read(path)
    need(project.get('protocol') == 'prompt-generation/1' and project.get('project_id') == s['project_id'],
         'PROMPT_REVIEW_PROJECT_MISMATCH')
    match_specialist_intake(s, path, project)
    if not bound or path != Path(bound).resolve():
        check_prompt_source(s, path, project, data.get('remake_adoption') or
                            (s.get('remake_preflight') or {}).get('adoption'), preflight_action='analyze')
    return path


def prompt_review_cli(s, project, command, *options):
    pin, _ = native_prompt_execution(s, {})
    checker = ref(pin['producer_file'])
    need(checker.name == 'prompt_workflow.py', 'PROMPT_NATIVE_CHECKER_REQUIRED')
    run = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(checker), command, '--project',
                          str(project), *options], capture_output=True, text=True, encoding='utf8', timeout=600)
    need(run.returncode == 0, 'PROMPT_REVIEW_COMMAND_BLOCKED:' + (run.stdout + run.stderr)[:2000])
    return json.loads(run.stdout)


def prompt_review_status(s, project, scope=None, target=None):
    options = []
    if scope is not None or target is not None:
        need(scope in ('segment', 'episode') and isinstance(target, str) and target,
             'PROMPT_REVIEW_TARGET_REQUIRED')
        options = ['--' + scope, target]
    result = prompt_review_cli(s, project, 'review-queue', *options)
    review = result.get('creative_review', {})
    need(result.get('status') == 'REVIEW_QUEUE_CURRENT' and review.get('protocol') == PROMPT_REVIEW_PROTOCOL,
         'PROMPT_REVIEW_QUEUE_REQUIRED')
    active = []
    for claim in s.get('prompt_review_claims', {}).values():
        if claim['project'] != str(project):
            continue
        rows = review.get(claim['scope'] + 's', [])
        row = next((r for r in rows if str(r['id']) == claim['id']), None)
        if row and claim['subject_sha256'] == row['subject_sha256'] and claim['role'] in row['missing_roles']:
            active.append(claim)
    result['claims'] = active
    return result


def prompt_review_command(s, cmd, data):
    if cmd == 'prompt-segment-submit':
        project = review_project(s, data)
        obj = read(project)
        check_prompt_source(s, project, obj, data.get('remake_adoption') or
                            (s.get('remake_preflight') or {}).get('adoption'))
        segment = ref(data.get('input'))
        options = ['--input', str(segment)]
        if 'id' in data:
            need(isinstance(data['id'], str) and data['id'], 'PROMPT_SEGMENT_ID_REQUIRED')
            options.extend(['--segment', data['id']])
        if 'author_plan' in data:
            options.extend(['--author-plan', str(ref(data['author_plan']))])
        result = prompt_review_cli(s, project, 'segment-submit', *options)
        ref(data['input'])
        if 'author_plan' in data:
            ref(data['author_plan'])
        review = result.get('creative_review', {})
        need(review.get('protocol') == PROMPT_REVIEW_PROTOCOL, 'PROMPT_REVIEW_QUEUE_REQUIRED')
        register_review_project(s, project)
        return {'status':result['status'], 'prompt_project':{'path':str(project),'sha256':digest(project)},
                'creative_review':review}
    owner = data.get('owner')
    need(isinstance(owner, str) and owner.strip(), 'PROMPT_REVIEW_OWNER_REQUIRED')
    claims = s.setdefault('prompt_review_claims', {})
    if cmd in ('prompt-review-release', 'prompt-review-submit'):
        token = data.get('claim_id')
        claim = claims.get(token)
        need(claim and claim['owner'] == owner, 'PROMPT_REVIEW_CLAIM_NOT_HELD')
        if cmd == 'prompt-review-release':
            del claims[token]
            return {'released': token}
        project = review_project(s, data, claim['project'])
        receipt = ref(data.get('receipt'))
        value = read(receipt)
        need(value.get('project_id') == s['project_id'] and
             all(value.get(key) == claim[key] for key in ('scope', 'id', 'subject_sha256', 'role')) and
             value.get('reviewer') == owner, 'PROMPT_REVIEW_RECEIPT_SCOPE_MISMATCH')
        result = prompt_review_cli(s, project, 'review-submit', '--receipt', str(receipt))
        ref(data['receipt'])
        del claims[token]
        return {'received': token, 'status': result.get('status'), 'verdict': value['status'],
                'scope': claim['scope'], 'id': claim['id'], 'subject_sha256': claim['subject_sha256']}
    project = review_project(s, data)
    scope, target, role = data.get('scope'), data.get('id'), data.get('role')
    need(scope in ('segment', 'episode') and isinstance(target, str) and target
         and role in ('author', 'main', 'partner'), 'PROMPT_REVIEW_CLAIM_SCOPE_REQUIRED')
    queue = prompt_review_status(s, project, scope, target)
    row = next((r for r in queue['creative_review'][scope + 's'] if str(r['id']) == target), None)
    need(row and role in row['missing_roles'] and row['subject_sha256'] == data.get('subject_sha256'),
         'PROMPT_REVIEW_SCOPE_NOT_PENDING:' + target)
    need(not row.get('errors'), 'PROMPT_SEGMENT_NEEDS_CORRECTION:' + target)
    if scope == 'episode':
        segments = {r['id']: r for r in queue['creative_review']['segments']}
        need(row['segment_ids'] and all(segments.get(i, {}).get('status') == 'reviewed' for i in row['segment_ids']),
             'PROMPT_SEGMENTS_AWAITING_REVIEW:' + target)
    for token, prior in list(claims.items()):
        if prior['project'] == str(project) and prior['scope'] == scope and prior['id'] == target:
            if prior['subject_sha256'] != row['subject_sha256'] or prior['role'] not in row['missing_roles']:
                del claims[token]
            elif prior['role'] == role:
                need(prior['owner'] == owner, 'PROMPT_REVIEW_ALREADY_CLAIMED')
                return dict(status='CLAIM_CURRENT', **prior)
            else:
                need(prior['owner'] != owner, 'DISTINCT_REVIEWERS_REQUIRED')
    token = uuid.uuid4().hex
    claim = dict(claim_id=token, owner=owner, project=str(project), scope=scope, id=target, role=role,
                 subject_sha256=row['subject_sha256'])
    claims[token] = claim
    register_review_project(s, project)
    return dict(status='PROMPT_REVIEW_CLAIMED', **claim)


def narration_handoff(state, data):
    """Read the native pre-storyboard VO/OS list without claiming the episode or starting TTS."""
    need(not state.get('paused'), 'PROJECT_PAUSED')
    record = intake(state)
    project_path = ref(data['prompt_project'])
    project = read(project_path)
    need(project.get('protocol') == 'prompt-generation/1' and
         project.get('project_id') == state['project_id'], 'SPECIALIST_PROJECT_MISMATCH')
    match_specialist_intake(state, project_path, project)
    result = {'project_id': state['project_id'], 'skill': None, 'post_narration': None,
              'source_voice_directions': []}
    if not uses_post_narration(project):
        return dict(result, status='NARRATION_NOT_EXTERNAL')
    script = check_prompt_source(state, project_path, project, (state.get('remake_preflight') or {}).get('adoption'))
    allowed = episode_scope(project['target_episodes'])
    production = production_scope(record)
    if production is not None:
        allowed &= episode_scope(production)
    selected = episode_scope(data['episodes']) if 'episodes' in data else allowed
    need(selected and selected <= allowed, 'NARRATION_EPISODE_OUTSIDE_SCOPE')
    pin = state.get('modules', {}).get('prompt')
    if pin:
        verify_current_execution_pin('prompt', pin)
    producer = formal_skill_path('drama-prompt-generator') / 'scripts' / 'prompt_workflow.py'
    run = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(producer), 'narration-context',
                          '--project', str(project_path)], capture_output=True, text=True,
                         encoding='utf8', timeout=120)
    need(run.returncode == 0, 'NARRATION_CONTEXT_BLOCKED:' + (run.stdout or run.stderr)[:750])
    context = json.loads(run.stdout)
    plan = context['post_narration']
    need(context['project_id'] == state['project_id'] and plan['input_sha256'] == context['input_sha256']
         and plan['script_sha256'] == digest(script) and ref(data['prompt_project']) == project_path,
         'NARRATION_SOURCE_CHANGED')
    rows = [row for row in plan['sentences'] if row['episode'] in selected]
    need(all(row['type'] in ('vo', 'os') for row in rows), 'NARRATION_UNEXPECTED_SPEECH_TYPE')
    unit_ids = {row['unit_id'] for row in rows}
    result.update(post_narration=dict(plan, sentences=rows),
                  source_voice_directions=[d for d in context.get('source_voice_directions', [])
                                           if d['unit_id'] in unit_ids])
    if not rows:
        return dict(result, status='NO_NARRATION')
    need((formal_skill_path('drama-narration-voiceover') / 'SKILL.md').is_file(), 'NARRATION_SKILL_MISSING')
    return dict(result, skill='drama-narration-voiceover', status='NARRATION_HANDOFF_READY')


SERIES_COMMANDS = ('series-freeze', 'series-authorize', 'series-claim', 'series-release',
                   'series-receive', 'series-status')
SERIES_SOURCE_ROLES = ('script', 'names', 'decision', 'novel', 'novel_map', 'workflow_intake',
                       'extraction_handoff', 'adaptation_handoff', 'localization_handoff')


def file_record(path):
    return {'path': str(Path(path).resolve()), 'sha256': digest(path)}


def series_file(directory, label, content):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (label + '-' + semantic_hash(content) + '.json')
    if path.is_file():
        need(read(path) == content, 'SERIES_ARCHIVE_CHANGED')
    else:
        atomic(path, content)
    return file_record(path)


def series_text(directory, label, lines):
    payload = lines.encode('utf-8-sig')
    checksum = hashlib.sha256(payload).hexdigest()
    path = directory / (label + '-' + checksum[:16] + '.txt')
    if path.exists():
        need(digest(path) == checksum, 'SERIES_TEXT_CHANGED:' + str(path))
    else:
        stream = path.open('xb')
        try:
            with stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
        except OSError:
            path.unlink(missing_ok=True)
            raise
    return file_record(path)


def series_prompt_fields(project):
    return {key: project.get(key) for key in ('protocol', 'project_id', 'workflow_contract_version',
            'production_language', 'target_episodes', 'workflow_intake', 'novel_source', 'remake')}


def series_prompt_sources(project):
    return {key: project['sources'][key] for key in SERIES_SOURCE_ROLES if key in project['sources']}


def series_current(s, series):
    bind = series['binding']
    need(bind['intake_sha256'] == s['workflow_intake']['sha256'], 'SERIES_INTAKE_CHANGED')
    intake(s)
    project = read(bind['prompt_project_path'])
    need({key: project.get(key) for key in bind['prompt_fields']} == bind['prompt_fields'] and series_prompt_sources(project) == bind['prompt_sources']
         and project.get('config', {}).get('speech_output', 'generated/1') == bind['speech_output'],
         'SERIES_PROMPT_SOURCE_CHANGED')
    for item in bind['sources']:
        ref(item)
    layout = bind.get('script_layout')
    if layout:
        path = Path(layout['path'])
        need((digest(path) if path.exists() else None) == layout['sha256'], 'SERIES_SCRIPT_LAYOUT_CHANGED')
    ref(series['master'])
    ref(series['handoff'])


def series_speech_review(master, review):
    hints = master['speech_coverage_hints']
    if not hints:
        return []
    notes = review.get('speech_coverage_notes')
    need(isinstance(notes, list) and len(notes) == len(hints), 'SERIES_SPEECH_COVERAGE_REVIEW_REQUIRED')
    def key(row):
        return row['kind'], row['episode'], tuple(row['unit_ids'])
    notes_by_group = {key(row): row for row in notes}
    speaking = {(r['episode'], r['unit_id']) for r in master['rows'] if r['type'] != 'action'}
    silent = []
    for hint in hints:
        note = notes_by_group.get(key(hint), {})
        resolution = note.get('resolution')
        need(isinstance(note.get('note'), str) and note['note'].strip(), 'SERIES_SPEECH_COVERAGE_NOTE_REQUIRED')
        if resolution == 'existing_speech_spans':
            anchors = note.get('speech_unit_ids')
            need(isinstance(anchors, list) and anchors and all((hint['episode'], uid) in speaking for uid in anchors),
                 'SERIES_EXISTING_SPEECH_UNITS_REQUIRED')
        else:
            need(resolution == 'one_shot', 'SERIES_REVISE_SOURCE_OR_CONFIRM_SHOT_COVERAGE')
        if hint['kind'] == 'episode_without_speech':
            need(resolution == 'one_shot', 'SERIES_SILENT_EPISODE_MUST_BE_ONE_SHOT')
            silent.append(str(hint['episode']).zfill(2))
    return silent


def freeze_series(s, data):
    project_path = ref(data.get('prompt_project'))
    project = read(project_path)
    need(project.get('project_id') == s['project_id'] and project.get('protocol') == 'prompt-generation/1',
         'SPECIALIST_PROJECT_MISMATCH')
    record = intake(s)
    match_specialist_intake(s, project_path, project)
    script = check_prompt_source(s, project_path, project, (s.get('remake_preflight') or {}).get('adoption'))
    episodes = sorted(episode_scope(project['target_episodes']), key=int)
    declared = production_scope(record)
    need(not declared or set(episodes) == episode_scope(declared), 'SERIES_FULL_PRODUCTION_SCOPE_REQUIRED')
    supplied = read(ref(data.get('master')))
    directory = Path(s['project_root']) / 'work' / 'series-narration'
    directory.mkdir(parents=True, exist_ok=True)
    producer = formal_skill_path('drama-prompt-generator') / 'scripts' / 'prompt_workflow.py'
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        layout = project_path.with_name('script-master-layout.json')
        layout_hash = digest(layout) if layout.exists() else None
        output = Path(tmp) / 'master.json'
        run = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(producer), 'script-master',
                              '--project', str(project_path), '--episodes', ','.join(episodes),
                              '--out', str(output)], capture_output=True, text=True, encoding='utf8', timeout=120)
        need(run.returncode == 0, 'SERIES_MASTER_BLOCKED:' + (run.stdout or run.stderr)[:750])
        master = read(output)
    need(master == supplied and master['schema'] == 'script-master/1' and master['project_id'] == s['project_id']
         and master['episodes'] == list(map(int, episodes)) and master['script_sha256'] == digest(script),
         'SERIES_MASTER_STALE_OR_INCOMPLETE')
    review_path = ref(data.get('review'))
    review = read(review_path)
    need(review.get('project_id') == s['project_id'] and review.get('snapshot_id') == master['snapshot']
         and review.get('episodes') == master['episodes'] and review.get('author') and review.get('reviewer')
         and review['author'] != review['reviewer'] and review.get('observation') and review.get('open_issues') == [],
         'SERIES_INDEPENDENT_REVIEW_REQUIRED')
    review_evidence = ref(review.get('evidence'))
    silent = series_speech_review(master, review)
    handoff = narration_handoff(s, {'prompt_project': file_record(project_path), 'episodes': episodes})
    plan = handoff.get('post_narration')
    if plan:
        chosen = [r for r in master['rows'] if r['type'] in ('vo', 'os')]
        sentences = plan['sentences']
        need(len(chosen) == len(sentences) and master['narration_input_sha256'] == plan['input_sha256'],
             'SERIES_NARRATION_SOURCE_MISMATCH')
        for row, line in zip(chosen, sentences):
            need(row['episode'] == int(line['episode']) and all(row[k] == line[k] for k in
                 ('unit_id', 'source_pointer', 'source_range', 'type', 'speaker_ids', 'language', 'text', 'break_before'))
                 and line.get('segment', row['segment']) == row['segment'], 'SERIES_NARRATION_SOURCE_MISMATCH')
            line['segment'] = row['segment']
    paths = [project_ref(project_path.parent, x) for x in series_prompt_sources(project).values()]
    pending = [record]
    while pending:
        node = pending.pop()
        if isinstance(node, dict):
            if 'path' in node and 'sha256' in node:
                paths.append(project_ref(record.base, node))
            else:
                pending.extend(node.values())
        elif isinstance(node, list):
            pending.extend(node)
    if project.get('remake'):
        module_spec = importlib.util.spec_from_file_location('series_remake_sources', producer.with_name('remake_contract.py'))
        remake = importlib.util.module_from_spec(module_spec)
        module_spec.loader.exec_module(remake)
        for path, actual, declared_sha in remake.referenced_files(project, project_path.parent):
            need(actual and actual == declared_sha, 'SERIES_REMAKE_SOURCE_CHANGED')
            paths.append(Path(path))
    need((digest(layout) if layout.exists() else None) == layout_hash, 'SERIES_SCRIPT_LAYOUT_CHANGED')
    ref(data['prompt_project'])
    if layout.exists():
        paths.append(layout)
        paths.extend(project_ref(project_path.parent, v['source']) for v in read(layout).get('visuals', []))
    prior = s.get('series_narration', {})
    binding = dict(intake_sha256=s['workflow_intake']['sha256'], prompt_project_path=str(project_path),
                   script_layout={'path': str(layout), 'sha256': layout_hash},
                   prompt_fields=series_prompt_fields(project), prompt_sources=series_prompt_sources(project),
                   speech_output=project.get('config', {}).get('speech_output', 'generated/1'),
                   sources=[file_record(p) for p in sorted(set(paths + [ref(s['source']), ref(s['workflow_intake']), review_path, review_evidence]))])
    original = plan['sentences'] if plan else []
    counts = {ep: sum(r['episode'] == ep for r in original) for ep in episodes}
    directions = {item['unit_id']: item for item in handoff.get('source_voice_directions', [])}
    fingerprints = {ep: semantic_hash([(r, directions.get(r['unit_id'])) for r in original if r['episode'] == ep])
                    for ep in episodes}
    series = dict(snapshot_id=master['snapshot'], episodes=episodes, binding=binding, counts=counts, silent_single_shot=silent,
                  fingerprints=fingerprints, master=series_file(directory, 'master', master),
                  readable_script=series_text(directory, '全剧台本', master['readable_text']),
                  handoff=series_file(directory, 'handoff', handoff), claims={}, receipts=prior.get('receipts', {}))
    old_auth = prior.get('authorization')
    same = [ep for ep in (old_auth or {}).get('episodes', []) if ep in episodes and
            fingerprints[ep] == prior['fingerprints'].get(ep)]
    if old_auth and same and binding['intake_sha256'] == prior['binding']['intake_sha256'] and plan:
        try:
            make_series_scope(s, series, old_auth['decision'], old_auth['voices'], same)
            if series['authorization']['scope_sha256'] == old_auth['scope_sha256']:
                series['claims'] = prior['claims']
        except (OSError, KeyError, ValueError) as exc:
            series['previous_authorization_issue'] = str(exc)
    s['series_narration'] = series
    for ep, delivery in series['receipts'].items():
        if ep in fingerprints and delivery['fingerprint'] == fingerprints[ep] and prior.get('snapshot_id') != series['snapshot_id']:
            try:
                previous = read(ref(delivery['receipt']))
                series_receipt_files(previous)
                delivery.update(series_edit_note(s, series, ep, delivery['receipt'], previous))
            except (ValueError, KeyError, OSError):
                # The original receipt remains visible for repair; a changed file cannot be re-adopted here.
                delivery.pop('cue_sheet', None)
    return dict(status='SCRIPT_MASTER_FROZEN', snapshot_id=series['snapshot_id'], master=series['master'], readable_script=series['readable_script'],
                episodes=episodes, storyboard='ready', narration='authorize_or_continue' if plan else 'generated_with_video')


def make_series_scope(s, series, decision_ref, voices_ref, episodes):
    decision = read(ref(decision_ref))
    voices = read(ref(voices_ref))
    evidence = ref(decision['evidence'])
    handoff = read(ref(series['handoff']))
    need(handoff['post_narration'] is not None, 'NARRATION_NOT_EXTERNAL')
    plan = handoff['post_narration']
    plan['sentences'] = [r for r in plan['sentences'] if r['episode'] in episodes]
    ids = {r['unit_id'] for r in plan['sentences']}
    handoff['source_voice_directions'] = [r for r in handoff['source_voice_directions'] if r['unit_id'] in ids]
    handoff['status'] = 'NARRATION_HANDOFF_READY' if ids else 'NO_NARRATION'
    for row in plan['sentences']:
        speakers = row['speaker_ids']
        need(len(speakers) == 1 and row['language'] in decision['languages']
             and isinstance(voices['voices'].get(speakers[0]), dict)
             and isinstance(voices['voices'][speakers[0]].get(row['language']), str)
             and voices['voices'][speakers[0]][row['language']].strip(), 'SERIES_VOICE_LANGUAGE_REQUIRED')
    work = Path(s['project_root']) / 'work'
    directory = work / 'series-narration'
    handoff_ref = series_file(directory, 'handoff', handoff)
    scope = dict(series['binding'], protocol='series-narration-scope/1', project_id=s['project_id'],
                 snapshot_id=series['snapshot_id'], controller_state_path=str(work / 'novel-video.json'),
                 episodes=episodes, handoff_sha256=handoff_ref['sha256'], voices_sha256=voices_ref['sha256'],
                 budget_millicredits=decision['budget_millicredits'], allow_paid=decision['allow_paid'],
                 work=str(directory / 'audio'), claims={ep: str(directory / ('claim-' + ep + '.json')) for ep in episodes})
    scope['sources'] = scope['sources'] + [decision_ref, voices_ref, file_record(evidence), series['master'], handoff_ref]
    scope_ref = series_file(directory, 'scope', scope)
    auth = dict(scope_sha256=scope_ref['sha256'], scope=scope_ref, decision=decision_ref, voices=voices_ref,
                handoff=handoff_ref, work=scope['work'], episodes=episodes, allow_paid=decision['allow_paid'])
    auth['voice_fingerprints'] = series_voice_fingerprints(plan, voices, episodes)
    series['authorization'] = auth
    return auth


def series_voice_fingerprints(plan, voices, episodes):
    result = {}
    for ep in episodes:
        rows = [r for r in plan['sentences'] if r['episode'] == ep]
        selected = [(r['unit_id'], r['language'], voices['voices'][r['speaker_ids'][0]][r['language']]) for r in rows]
        units = {r['unit_id'] for r in rows}
        directions = {k:v for k,v in voices.get('directions', {}).items() if k in units or k.startswith('E' + ep + '-')}
        result[ep] = semantic_hash([selected, voices.get('model'), voices.get('speed'), directions])
    return result


def series_authorize(s, series, data):
    decision_ref, voices_ref = (file_record(ref(data.get(key))) for key in ('decision', 'voices'))
    decision = read(ref(decision_ref))
    voices = read(ref(voices_ref))
    selected = decision.get('episodes')
    need(isinstance(selected, list) and selected and set(selected) <= set(series['episodes'])
         and len(selected) == len(set(selected)), 'SERIES_AUTHORIZED_EPISODES_REQUIRED')
    quote = decision.get('user_decision')
    langs = decision.get('languages')
    need(decision.get('project_id') == voices.get('project_id') == s['project_id']
         and decision.get('action') == 'narrate' and decision.get('snapshot_id') == series['snapshot_id']
         and decision.get('voices_sha256') == voices_ref['sha256'] and isinstance(voices.get('voices'), dict)
         and isinstance(langs, list) and langs and all(isinstance(x, str) and x.strip() for x in langs)
         and type(decision.get('allow_paid')) is bool and type(decision.get('budget_millicredits')) is int
         and (decision['budget_millicredits'] > 0 if decision['allow_paid'] else decision['budget_millicredits'] == 0)
         and isinstance(quote, str) and quote.strip()
         and route_api().evidence_contains(ref(decision.get('evidence')).read_text(encoding='utf-8-sig'), quote),
         'SERIES_EXPLICIT_USER_DECISION_REQUIRED')
    old = series.get('authorization', {})
    auth = make_series_scope(s, series, decision_ref, voices_ref, selected)
    if auth['scope_sha256'] != old.get('scope_sha256'):
        series['claims'] = {}
    return dict(status='SERIES_NARRATION_AUTHORIZED', **auth)


def series_claim(s, series, auth, data):
    ep, owner = data.get('episode'), data.get('owner')
    need(ep in auth['episodes'] and isinstance(owner, str) and owner.strip(), 'SERIES_OWNER_SCOPE_REQUIRED')
    current = series['claims'].get(ep)
    scope = read(ref(auth['scope']))
    path = Path(scope['claims'][ep])
    if current:
        need(current['owner'] == owner, 'SERIES_EPISODE_ALREADY_CLAIMED')
        atomic(path, current)
        return dict(status='CLAIM_CURRENT', claim=str(path), **current)
    claims = list(series['claims'].values())
    need(owner not in s['claims'] and all(c['owner'] != owner for c in claims), 'OWNER_ALREADY_CLAIMED')
    execution = data.get('execution', {})
    slots = data.get('actual_runtime_slots')
    need(type(slots) is int and slots > 0, 'ACTUAL_RUNTIME_SLOTS_REQUIRED')
    if execution.get('mode') == 'local':
        need(not claims and not s['claims'], 'SERIES_LOCAL_SERIAL_ONLY')
    else:
        need(all(execution.get(k) for k in ('model', 'reasoning_effort', 'spawn_call_id')),
             'ACTUAL_AGENT_EXECUTION_RECORD_REQUIRED')
        ref(execution.get('spawn_evidence'))
        need(all(c['execution'].get('mode') != 'local' for c in claims)
             and len(s['claims']) + len(claims) + 3 <= min(9, slots), 'RUNTIME_CAPACITY_EXCEEDED')
    claim = dict(protocol='series-narration-claim/1', project_id=s['project_id'], snapshot_id=series['snapshot_id'],
                 episode=ep, owner=owner, claim_id=uuid.uuid4().hex, scope_sha256=auth['scope_sha256'],
                 authorized=True, allow_paid=auth['allow_paid'], execution=execution)
    atomic(path, claim)
    series['claims'][ep] = claim
    return dict(status='SERIES_EPISODE_CLAIMED', claim=str(path), **claim)


def series_receipt_files(receipt):
    for row in receipt['rows']:
        need(row.get('status') == 'reuse' and row.get('review_status') == 'human_match'
             and row.get('quality_review', {}).get('verdict') == 'pass' and row.get('review_key')
             and row['quality_review'].get('review_key') == row['review_key']
             and row['quality_review'].get('reviewer') and row['quality_review'].get('note')
             and isinstance(row.get('duration'), (int, float)) and row['duration'] > 0, 'SERIES_AUDIO_REVIEW_REQUIRED')
        for key in ('wav', 'mp3'):
            ref({'path': row[key], 'sha256': row[key + '_sha256']})


def series_edit_note(s, series, ep, receipt_ref, receipt):
    """Place the cue sheet beside the episode's existing MP3s without copying any audio."""
    parents = {Path(row['mp3']).resolve().parent.parent for row in receipt['rows']}
    receipt_dir = ref(receipt_ref).parent
    if len(parents) == 1:
        folder = parents.pop()
    elif receipt_dir.name == '第' + ep + '集':
        folder = receipt_dir
    else:
        folder = Path(s['project_root']) / 'work' / 'series-narration' / '交剪' / ('第' + ep + '集')
    folder.mkdir(parents=True, exist_ok=True)
    master = read(ref(series['master']))
    rows = [row for row in master['rows'] if row['episode'] == int(ep)]
    lines = ['第' + ep + '集　剪辑台本', '', '本集原文', '']
    labels = {'action':'动作', 'vo':'旁白', 'os':'内心', 'dialogue':'对白', 'offscreen':'画外对白'}
    last_group = None
    last_description = None
    for row in rows:
        group = (row['segment'], row['source_pointer'].rsplit('/beats/', 1)[0])
        if group != last_group:
            lines.extend(['', row['segment'] + '段'])
            last_description = None
        if row['type'] != 'action' and row['description'] != last_description:
            lines.append(row['description'])
        speaker = '、'.join(row['speaker_ids'])
        lines.append('【' + labels[row['type']] + ('｜' + speaker if speaker else '') + '】' + row['text'])
        last_group = group
        last_description = row['description']
    lines.extend(['', '后配录音', ''])
    seconds = 0.0
    for row in receipt['rows']:
        seconds += row['duration']
        lines.extend([f"{row['segment']}段　旁白{row['number']:02d}　{row['duration']:.3f} 秒　{row['mp3']}",
                      row['text']])
    if not receipt['rows']:
        lines.append('整集计划合为单个无词镜头，已逐处复核。' if ep in series.get('silent_single_shot', []) else '本集无需后配。')
    cost = receipt['series_episode']['actual_millicredits']
    lines.extend(['', f'录音合计 {seconds:.3f} 秒，实耗 {cost} 毫积分。', '逐条回读、音质与源位置见 ' + str(ref(receipt_ref))])
    return dict(folder=str(folder), cue_sheet=series_text(folder, '剪辑台本', '\n'.join(lines) + '\n'), seconds=round(seconds, 6))


def series_receive(s, series, auth, claim, data):
    ep = claim['episode']
    path = ref(data.get('receipt'))
    receipt = read(path)
    record = receipt.get('series_episode', {})
    audio_state = read(Path(auth['work']) / 'narration.json')
    need(audio_state.get('series_receipts', {}).get(ep) == file_record(path)
         and audio_state.get('exports', {}).get(str(path)) == digest(path)
         and audio_state.get('series_binding', {}).get('digest') == auth['scope_sha256'],
         'SERIES_NATIVE_EXPORT_REQUIRED')
    need(receipt.get('protocol') == 'narration-edit/1' and receipt.get('project_id') == s['project_id']
         and all(record.get(k) == claim[k] for k in ('project_id', 'episode', 'scope_sha256', 'snapshot_id', 'owner', 'claim_id'))
         and record.get('pending_cost_count') == 0 and type(record.get('actual_millicredits')) is int
         and record['actual_millicredits'] >= 0, 'SERIES_RECEIPT_INVALID_OR_PENDING')
    plan = read(ref(auth['handoff']))['post_narration']
    expected = [r for r in plan['sentences'] if r['episode'] == ep]
    need(record.get('status') == ('complete' if expected else 'no_narration'), 'SERIES_EPISODE_INCOMPLETE')
    actual = []
    for row in receipt['rows']:
        need(row['episode'] == ep, 'SERIES_RECEIPT_WRONG_EPISODE')
        for line in row['sources']:
            actual.append(dict(line, segment=row['segment'], language=row['language'], speaker_ids=row['speaker_ids']))
    keys = ('type', 'unit_id', 'source_pointer', 'source_range', 'text', 'speaker_ids', 'segment', 'language')
    need([[line[k] for k in keys] for line in actual] == [[line[k] for k in keys] for line in expected],
         'SERIES_RECEIPT_COVERAGE_MISMATCH')
    series_receipt_files(receipt)
    if 'voice_fingerprints' not in auth:
        auth['voice_fingerprints'] = series_voice_fingerprints(plan, read(ref(auth['voices'])), auth['episodes'])
    result = dict(receipt=file_record(path), fingerprint=series['fingerprints'][ep], voice_fingerprint=auth['voice_fingerprints'][ep],
                  actual_millicredits=record['actual_millicredits'], count=len(receipt['rows']))
    result.update(series_edit_note(s, series, ep, result['receipt'], receipt))
    series['receipts'][ep] = result
    del series['claims'][ep]
    status = ('AUDIO_READY_FOR_EDIT' if expected else 'SINGLE_SILENT_SHOT' if ep in series.get('silent_single_shot', [])
              else 'NO_NARRATION')
    return dict(status=status, episode=ep, **result)


def series_status(s):
    series = s.get('series_narration')
    if not series:
        return {'status': 'NO_FROZEN_SCRIPT_MASTER'}
    problem = None
    auth = series.get('authorization', {})
    try:
        series_current(s, series)
        if auth:
            for item in read(ref(auth['scope']))['sources']:
                ref(item)
    except (ValueError, KeyError, OSError) as exc:
        problem = str(exc)
    ledger = {}
    if auth:
        ledger_path = Path(auth['work']) / 'narration.json'
        if ledger_path.exists():
            try:
                ledger = read(ledger_path)
                need(ledger.get('project_id') == s['project_id'], 'SERIES_VOICE_WORK_PROJECT_MISMATCH')
            except (ValueError, KeyError, OSError) as exc:
                problem = str(exc)
    overview = []
    for ep in series['episodes']:
        prior = series['receipts'].get(ep)
        owner = series['claims'].get(ep, {}).get('owner')
        output = None
        issue = problem
        if issue:
            status = 'source_changed'
        elif series['binding']['speech_output'] != 'dialogue-only/1':
            status = 'generated_with_video'
        elif ep in series.get('silent_single_shot', []):
            status = 'single_silent_shot'
        elif not series['counts'][ep]:
            status = 'no_narration'
        elif ep not in auth.get('episodes', []):
            status = 'needs_authorization'
        elif prior and prior['fingerprint'] == series['fingerprints'][ep] and prior.get('voice_fingerprint') == auth.get('voice_fingerprints', {}).get(ep):
            try:
                latest = ledger.get('series_receipts', {}).get(ep)
                need(latest == prior['receipt'], 'SERIES_EPISODE_EXPORT_SUPERSEDED')
                series_receipt_files(read(ref(prior['receipt'])))
                ref(prior.get('cue_sheet'))
                output = prior['receipt']
                status = 'audio_ready_for_edit'
            except (OSError, KeyError, ValueError) as exc:
                issue, status = str(exc), 'check_audio'
        else:
            status = 'in_progress' if owner else 'ready_to_claim'
        if status in ('no_narration', 'single_silent_shot') and prior and not prior['count']:
            try:
                ref(prior['receipt'])
                ref(prior.get('cue_sheet'))
                output = prior['receipt']
            except (ValueError, KeyError, OSError) as exc:
                issue = str(exc)
        handoff = {k: prior[k] for k in ('folder', 'cue_sheet', 'count', 'seconds', 'actual_millicredits')} if output else {}
        handoff.update(issues=[], pending_cost_count=0 if output else None)
        exported = ledger.get('series_receipts', {}).get(ep)
        if not output and not problem and ep in auth.get('episodes', []) and exported:
            try:
                latest = read(ref(exported))
                native = latest['series_episode']
                if (native.get('scope_sha256') == auth['scope_sha256'] and native.get('episode') == ep
                        and native['status'] == 'pending' and ledger['exports'].get(exported['path']) == exported['sha256']):
                    gaps = [r for r in latest['rows'] if r['status'] != 'reuse' or r['review_status'] != 'human_match'
                            or r['quality_review']['verdict'] != 'pass' or not r.get('mp3')]
                    keys = ('id', 'segment', 'text', 'mp3', 'wav', 'status', 'review_status', 'quality_review', 'issues')
                    handoff.update(pending_receipt=exported, issues=[{k:r.get(k) for k in keys} for r in gaps],
                                   actual_millicredits=native.get('actual_millicredits'),
                                   pending_cost_count=native['pending_cost_count'], count=len(latest['rows']),
                                   seconds=round(sum((r.get('duration') or 0) for r in latest['rows']), 6))
                    status = ('needs_recording' if any(r['status'] != 'reuse' for r in gaps) else
                              'needs_review' if gaps else 'pending_cost')
            except (ValueError, KeyError, OSError) as exc:
                issue = str(exc)
        overview.append(dict(episode=ep, narration=status, owner=owner, receipt=output, issue=issue, **handoff))
    return dict(status='SERIES_PAUSED' if s.get('paused') else 'SERIES_OVERVIEW', snapshot_id=series['snapshot_id'],
                storyboard='check_source' if problem else 'ready', paused=s['paused'], episodes=overview,
                readable_script=series.get('readable_script'), sources_current=not problem, budget_millicredits=read(ref(auth['scope']))['budget_millicredits']
                if auth and not problem else None)


def series_execute(s, cmd, data):
    if cmd == 'series-freeze':
        return freeze_series(s, data)
    series = s.get('series_narration')
    need(series, 'SERIES_MASTER_REQUIRED')
    ep = data.get('episode')
    if cmd == 'series-release':
        claim = series['claims'].get(ep)
        need(claim and all(data.get(k) == claim[k] for k in ('claim_id', 'owner')), 'SERIES_ACTIVE_CLAIM_REQUIRED')
        del series['claims'][ep]
        return dict(status='SERIES_CLAIM_RELEASED', episode=ep)
    series_current(s, series)
    if cmd == 'series-authorize':
        return series_authorize(s, series, data)
    auth = series.get('authorization')
    need(auth, 'SERIES_NARRATION_AUTHORIZATION_REQUIRED')
    for item in read(ref(auth['scope']))['sources']:
        ref(item)
    if cmd == 'series-claim':
        return series_claim(s, series, auth, data)
    claim = series['claims'].get(ep)
    need(claim and all(data.get(k) == claim[k] for k in ('claim_id', 'owner')), 'SERIES_ACTIVE_CLAIM_REQUIRED')
    return series_receive(s, series, auth, claim, data)

def doctor(root=None):
    package=Path(__file__).resolve().parents[1]; skills=skills_root(); installed=(skills/'drama-novel-video-controller').resolve()
    paths={'asset':skills/'drama-asset-workflow'/'SKILL.md','prompt':skills/'drama-prompt-generator'/'SKILL.md','sfx':skills/'ffmpeg-skill'/'scripts'/'_sfx_timeline.py','narration':skills/'drama-narration-voiceover'/'SKILL.md'}
    detected={key:{'path':str(path),'exists':path.is_file(),'sha256':digest(path) if path.is_file() else None} for key,path in paths.items()}
    return {'controller_version':VERSION,'package_path':str(package),'skills_root':str(skills),'config':ACTIVE_CONFIG,'installed_here':package==installed,'installed_specialists':detected,'offline_interfaces':'NOT_VERIFIED','offline_evidence_issues':['HISTORICAL_EVIDENCE_NOT_MIGRATED'], 'offline_test_command':[sys.executable,'-m','unittest','discover','-s',str(package/'tests'),'-v'],'offline_test_cwd':str(Path(root).resolve() if root else Path.cwd()),'real_project':'NOT_VERIFIED','platform':'NOT_VERIFIED','actual_media_review':'NOT_VERIFIED','paid_services_called':False}

def main(argv=None):
    parser = argparse.ArgumentParser(); parser.add_argument('command', choices=[*SERIES_COMMANDS,*PROMPT_REVIEW_COMMANDS,'prompt-review-status','prompt-archive-read','init','status','doctor','inspect-map','narration-handoff','platform','bind-intake','update-intake','source-preflight','source-adopt','freeze','goal-record','import-media','project-segments','project-render','bind-production','repair-stage-preview','repair-stage','rebind-production','plan-repair-preview','plan-repair','extend-preview','extend-plan','extend-bind','artifact','voice-accent-bind','voice-source-preview','attach-voice-source','review','claim','release','lease','unlease','platform-action','transfer','design-preview','authorize-retry','budget','reserve','resolve','pause','resume','module','impact','reject-quality','binding','raw','sfx','finalize']); parser.add_argument('--root', required=True); parser.add_argument('--data')
    parser.add_argument('--existing-prompt-manifest', nargs=2, metavar=('PATH','SHA256'))
    parser.add_argument('--prompt-contract', type=Path, help='Existing execution contract for project-render')
    parser.add_argument('--prompt-workflow', help='Workflow ID if multiple outputs match the export')
    parser.add_argument('--prompt-requirement', help='Requirement ID for an ambiguous before-work mapping')
    parser.add_argument('--out', type=Path, help='Optional HTML editing overview for series-status')
    args = parser.parse_args(argv); root = Path(args.root).resolve(); path = root / 'work' / 'novel-video.json'
    try:
        global ACTIVE_CONFIG, EXISTING_PROMPT_MANIFEST
        EXISTING_PROMPT_MANIFEST = None
        if args.existing_prompt_manifest:
            manifest_path, manifest_sha = args.existing_prompt_manifest
            need(re.fullmatch(r'[0-9a-f]{64}',manifest_sha), 'EXISTING_PROMPT_RUNTIME_SHA_REQUIRED')
            EXISTING_PROMPT_MANIFEST = {'path':str(Path(manifest_path).resolve()),'sha256':manifest_sha}
        ACTIVE_CONFIG = load_config(root)
        need(args.out is None or args.command == 'series-status', 'HTML_OUTPUT_REQUIRES_SERIES_STATUS')
        if args.command == 'doctor':
            out = doctor(root)
        elif args.command == 'prompt-archive-read':
            s=read(path); verify_root(s, root)
            data=read(args.data) if args.data else {}
            need(intake(s,'analyze')['source_kind']=='existing', 'FROZEN_EXISTING_PROMPT_REQUIRED')
            out=verify_native_render(s, data, existing=True, archive_read=True)
        elif args.command == 'prompt-review-status':
            s=read(path); verify_root(s, root)
            data = read(args.data) if args.data else {}
            intake(s, 'analyze')
            out = prompt_review_status(s, review_project(s, data), data.get('scope'), data.get('id'))
        elif args.command == 'inspect-map':
            s = read(path); verify_root(s,root); out = inspect_professional_map(s,read(args.data))
        elif args.command == 'narration-handoff':
            s = read(path); verify_root(s,root); out = narration_handoff(s,read(args.data) if args.data else {})
        elif args.command == 'series-status':
            s = read(path); verify_root(s,root); out = series_status(s)
            if args.out:
                target = args.out.resolve()
                need(target.suffix.lower() == '.html' and any(target.is_relative_to(root / folder) for folder in
                     ('work', 'outputs')), 'SERIES_HTML_OUTPUT_LOCATION_REQUIRED')
                from series_overview import write_overview
                write_overview(s, out, target)
                out['html'] = str(target)
        elif args.command == 'status':
            s = read(path); verify_root(s,root)
            selected = selected_goal_status(s)
            binding_in_scope = selected.get('binding_in_scope', False)
            issues = list(selected['blockers'])
            if binding_in_scope:
                issues = []
                try: ready(s)
                except (ValueError,OSError,KeyError) as e: issues.append(str(e))
                try: intake(s,'binding')
                except (ValueError,OSError,KeyError,ImportError) as e: issues.append(str(e))
            out = {'project_id':s['project_id'],'paused':s['paused'],'finished':bool(s.get('finished')),'sequence':s['sequence'],'claims':s['claims'],'selected_goals':selected,'formal_ready':binding_in_scope and not issues,'blockers':issues,'reservations':s['reservations']}
            if s.get('series_narration'):
                out['series_narration'] = series_status(s)
            if s.get('prompt_review_project'):
                out['prompt_review_projects'] = sorted({s['prompt_review_project'], *s.get('prompt_review_projects', []),
                    *(claim['project'] for claim in s.get('prompt_review_claims',{}).values())})
                try:
                    queue = prompt_review_status(s, review_project(s, {}))
                    review = queue['creative_review']
                    out['prompt_review'] = {'status':review['status'], 'claims':queue['claims'],
                        'pending_segments':[row['id'] for row in review['segments'] if row['status'] != 'reviewed'],
                        'pending_episodes':[row['id'] for row in review['episodes'] if row['status'] != 'reviewed']}
                except (ValueError, KeyError, OSError, subprocess.TimeoutExpired) as exc:
                    out['prompt_review'] = {'status':'BLOCKED', 'reason':str(exc)}
        else:
            data = read(args.data) if args.data else {}
            if args.prompt_contract or args.prompt_workflow or args.prompt_requirement:
                need(args.command == 'project-render' and args.prompt_contract and 'prompt_governance' not in data,
                     'PROMPT_CONTRACT_ARGUMENT_REQUIRES_PROJECT_RENDER')
                contract = args.prompt_contract.resolve()
                data['prompt_governance'] = {'contract':{'path':str(contract),'sha256':digest(contract)}}
                if args.prompt_workflow:
                    data['prompt_governance']['workflow'] = args.prompt_workflow
                if args.prompt_requirement:
                    data['prompt_governance']['requirement'] = args.prompt_requirement
            with locked(root):
                if args.command == 'init':
                    need(not path.exists(), 'PROJECT_ALREADY_EXISTS')
                    route = initial_route(root, data)
                    if route['status'] != 'READY':
                        print(json.dumps(dict(route, project=str(root)),ensure_ascii=False,indent=2))
                        return 2
                    s = initialize(root,data)
                    out={'project_id':s['project_id'],'route':route['route']}
                else:
                    s = read(path); verify_root(s,root)
                    if args.command in ('source-preflight','source-adopt','freeze','bind-production','binding','raw','reserve','claim','series-freeze','series-authorize','series-claim') and s.get('workflow_intake'):
                        record=intake(s)
                        route=route_api().bound_route(record,s,intake_api().file_ref)
                        if route['status'] != 'READY':
                            print(json.dumps(dict(route, project=str(root)),ensure_ascii=False,indent=2))
                            return 2
                    out = execute(s,args.command,data)
                if not (args.command=='resolve' and out.get('replayed')): save(root,s,args.command,{'input':data,'result':out})
        print(json.dumps(out,ensure_ascii=False,indent=2)); return 0
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError, subprocess.TimeoutExpired) as e:
        print(json.dumps({'status':'BLOCKED','reason':str(e)},ensure_ascii=False),file=sys.stderr); return 2
if __name__ == '__main__': sys.exit(main())
