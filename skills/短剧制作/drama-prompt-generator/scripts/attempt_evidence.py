"""Retain actual task inputs/outputs for a single author; no media traversal or quality verdict."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path


def archive_file(source, destination):
    data=Path(source).read_bytes()
    destination=Path(destination)
    destination.parent.mkdir(parents=True,exist_ok=True)
    with destination.open('xb') as stream:stream.write(data)
    return {'path':str(Path(source).resolve()),'sha256':hashlib.sha256(data).hexdigest(),
            'snapshot':str(destination.name),'bytes':len(data)}


def capture_inputs(api, project_path, plan_path, attempt):
    attempt=Path(attempt)
    destination=attempt/'input';destination.mkdir(exist_ok=False)
    record={'complete':False,'unchanged_after':False,'files':[],'errors':[]}
    saved={}

    def take(role,path,obj=None):
        try:
            path=Path(path).resolve();data=path.read_bytes()
            if path not in saved:
                target=destination/('%03d.bin'%len(saved))
                with target.open('xb') as stream:stream.write(data)
                saved[path]=target.relative_to(attempt).as_posix()
            record['files'].append({'role':role,'path':str(path),'snapshot':saved[path],
                'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)})
            if obj is not None and json.loads(data.decode('utf-8-sig'))!=obj:
                raise ValueError('Read object changed before byte capture')
        except (OSError,ValueError,TypeError) as error:
            record['errors'].append({'role':role,'path':str(path),'error':type(error).__name__+': '+str(error)})

    try:
        p,project,rp,resources,bp,batch=api.read_task(project_path)
    except (OSError,ValueError,KeyError,TypeError) as error:
        record['errors'].append({'role':'read_task','error':type(error).__name__+': '+str(error)})
        take('project',project_path)
    else:
        for role,path,obj in [('project',p,project),('resources',rp,resources),('batch',bp,batch)]:
            take(role,path,obj)
        sources=project.get('sources')
        if not isinstance(sources,dict):
            record['errors'].append({'role':'sources','error':'Source map is missing or invalid; original CLI still runs'})
            sources={}
        for role,ref in sources.items():
            try:path=api.resolve(ref,p.parent)
            except (OSError,ValueError,TypeError,KeyError) as error:
                record['errors'].append({'role':'source:'+role,'error':type(error).__name__+': '+str(error)})
            else:take('source:'+role,path)
    if plan_path is not None:take('plan',plan_path)
    record['complete']=not record['errors']
    return record


def verify_inputs(record,attempt):
    """Ordinary before/after check, not an atomic snapshot or ABA guarantee."""
    changed=[]
    for row in record['files']:
        try:
            unchanged=(hashlib.sha256(Path(row['path']).read_bytes()).hexdigest()==row['sha256']
                and hashlib.sha256((Path(attempt)/row['snapshot']).read_bytes()).hexdigest()==row['sha256'])
        except OSError:unchanged=False
        if not unchanged:changed.append(row['role'])
    record['changed_roles']=changed
    record['unchanged_after']=bool(record['complete'] and not changed)
    return record['unchanged_after']


def run_attempt(api, project_path, attempt_directory, *, plan_path=None, candidate_path=None, context=False):
    """Default context/compose call: capture before the native CLI, never certify reading."""
    attempt=api.outside(attempt_directory);attempt.mkdir(parents=True,exist_ok=False)
    project_path=api.outside(project_path)
    captured=capture_inputs(api,project_path,plan_path,attempt)
    report=attempt/'report.json'
    is_context=context or plan_path is None
    command=[sys.executable,'-B','-X','utf8',api.__file__,
             'compose-context' if is_context else 'compose','--project',str(project_path)]
    if plan_path is not None:command+=['--plan',str(api.outside(plan_path))]
    if not is_context:
        if candidate_path is None:raise ValueError('Candidate path required for compose')
        command+=['--out',str(api.outside(candidate_path))]
    command+=['--report',str(report)]
    stdout,stderr,exit_code,launch_error=b'',b'',None,None
    try:
        completed=subprocess.run(command,capture_output=True)
        stdout,stderr,exit_code=completed.stdout,completed.stderr,completed.returncode
    except OSError as error:launch_error=type(error).__name__+': '+str(error)
    for name,data in (('stdout.txt',stdout),('stderr.txt',stderr)):(attempt/name).write_bytes(data)
    verify_inputs(captured,attempt)
    candidate,candidate_error=None,None
    if exit_code==0 and not is_context:
        try:candidate=archive_file(api.outside(candidate_path),attempt/'candidate.json')
        except OSError as error:candidate_error=type(error).__name__+': '+str(error)
    api.write(attempt/'attempt.json',{'command':command,'exit_code':exit_code,'launch_error':launch_error,
        'stdout_sha256':hashlib.sha256(stdout).hexdigest(),'stderr_sha256':hashlib.sha256(stderr).hexdigest(),
        'native_report_exists':report.is_file(),'input_capture':captured,'candidate':candidate,
        'candidate_error':candidate_error,'quality_verified_by_tool':False},fresh=True)
    print(stdout.decode('utf-8',errors='replace'),end='')
    sys.stderr.write(stderr.decode('utf-8',errors='replace'))
    if exit_code!=0:raise RuntimeError('构造未成功；保留真实退出码、原返回和输入，不推进或采用候选')
    if not captured['unchanged_after'] or candidate_error or not report.is_file():
        raise RuntimeError('原CLI成功，但输入或候选留存未绑定；保留exit0事实，不推进或采用候选')
    return api.load(report)
