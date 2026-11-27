"""Synthetic-only factory; files do not certify real users, reviews or footage."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import unittest

def write(path, value):
    path = Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    if isinstance(value,(dict,list)): value=json.dumps(value,ensure_ascii=False,indent=2)+'\n'
    path.write_text(value,encoding='utf-8');return path

def ref(path):
    path=Path(path).resolve();return {'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}

def source_media_and_evidence(base, pid):
    # Real, decodable synthetic video and actual evidence; reviews and decisions remain SIMULATED.
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        raise unittest.SkipTest('FFmpeg tools required for synthetic video preflight')
    video = base/'SYNTHETIC-video.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc=size=128x96:rate=10:duration=2',
                    '-c:v','libx264','-pix_fmt','yuv420p','-n',str(video)],check=True)
    shot={'id':'source-shot-1','video':ref(video),'start':0,'end':2}
    analysis=base/'analysis.json'
    mapping={'protocol':'remake-source-map/1','project_id':pid,'stage':'analysis',
             'entries':[{'id':'original-1','execution_mode':'source_transfer','source_shots':[shot]}]}
    write(analysis,mapping)
    skill = Path(__file__).resolve().parents[1]
    spec=importlib.util.spec_from_file_location('fixture_source_evidence',skill/'scripts/source_evidence.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    prepared=module.prepare(analysis,base/'SYNTHETIC-evidence-v01',skill.parent/'ffmpeg-skill/scripts')
    mapping['source_evidence']=prepared['source_evidence'];write(analysis,mapping)
    return video,analysis,shot

def adoption(base,pid,analysis,script,manuscript,source_paths,authorization,scope,intake):
    base=Path(base);base.mkdir(parents=True,exist_ok=True);sources=[ref(x) for x in source_paths]
    record={'protocol':'remake-internal-adoption/1','project_id':pid,'scope':scope,'intake_sha256':ref(intake)['sha256'],
            'authorization':ref(authorization),'decision':ref(authorization),'stages':{}}
    for stage,path in ([('analysis',analysis),('script',script)] if script else [('analysis',analysis)]):
        snapshot=base/(stage+'-intake-snapshot.json');snapshot.write_bytes(Path(intake).read_bytes())
        common={'project_id':pid,'stage':stage,'scope':scope,'intake_sha256':ref(intake)['sha256'],'paywall_sensitive':False,'subject_sha256':ref(path)['sha256']}
        reviews={}
        for phase in ('author','main','buddy'):
            ev=write(base/(stage+'-'+phase+'-evidence.txt'),'SYNTHETIC review notes only')
            obj={**common,'phase':phase,'status':'PASS','open_issues':[],'reviewer':'synthetic-'+phase,
                 'observation':'SYNTHETIC source and stage comparison only',
                 'source_positions':['SYNTHETIC source unit 1'],'sources':sources,
                 'created_at':'2026-01-01T00:00:00+00:00','evidence':ref(ev)}
            reviews[phase]=ref(write(base/(stage+'-'+phase+'.json'),obj))
        ev=write(base/(stage+'-discussion-evidence.txt'),'SYNTHETIC independent discussion only')
        obj={**common,'phase':'discussion','status':'PASS','open_issues':[],'agreement':True,
             'observation':'SYNTHETIC discussion only','created_at':'2026-01-01T00:01:00+00:00','evidence':ref(ev)}
        for phase in ('author','main','buddy'):
            obj[phase]='synthetic-'+phase;obj[phase+'_initial']=reviews[phase]
        reviews['discussion']=ref(write(base/(stage+'-discussion.json'),obj))
        row={'source_map':ref(path),'reviews':reviews,'intake_snapshot':ref(snapshot),'authorization':ref(authorization),'paywall_sensitive':False}
        if stage=='script':row['manuscript']=ref(manuscript)
        record['stages'][stage]=row
    path=write(base/'SYNTHETIC-remake-adoption.json',record)
    return path,record


def video_preflight(base,action='prompt'):
    base=Path(base);base.mkdir(parents=True,exist_ok=True);pid='synthetic-video-project'
    video,analysis,shot=source_media_and_evidence(base,pid)
    manuscript=write(base/'SYNTHETIC-script.json',{'episodes':[{'episode':'1','production_language':'fr','scenes':[{'beats':[{'type':'vo','speaker':'narrator','text':'SYNTHETIC speech.'}]}]}]})
    auth=write(base/'SYNTHETIC-user-scope.txt','SYNTHETIC not real user authorization')
    script=base/'script.json'
    write(script,{'protocol':'remake-source-map/1','project_id':pid,'stage':'script','adopted_script':ref(manuscript),
                  'parent_maps':[{**ref(analysis),'role':'source_map'}],
                  'entries':[{'id':'script-event-1','execution_mode':'source_transfer','source_event_ids':['original-1'],
                              'source_shots':[shot],'unit_ids':['EP01_S01_B001']}]})
    scope={'description':'SYNTHETIC scope','episodes':['1'],'production_episodes':['1']}
    goals={'prompt':'prompts','asset_plan':'assets','voice':'voice_samples','localize':'localization','script':'script','analyze':'script'}
    source={**ref(video),'role':'primary'};derived={**ref(manuscript),'role':'derived'}
    loc={'mode':'preserve','production_language':'fr','target_readers':['synthetic'],
         'setting':{'country':'fictional','period':'modern'},'decision':ref(auth),'accent':'synthetic accent'}
    paywall={'status':'confirmed','basis':'source','last_free_episode':'1','first_paid_episode':'2',
             'scan':{'coverage':'complete','finding':'found','sources':[ref(video)],'scope':scope,
                     'locations':['SYNTHETIC location'],'evidence':ref(auth)}}
    intake=write(base/'intake.json',{'protocol':'workflow-intake/1','project_id':pid,'source_kind':'video',
                 'sources':[source,derived],'scope':scope,'goals':[goals[action]],'localization':loc,'paywall':paywall,
                 'authorization':{'actions':[action],'evidence':ref(auth)}})
    project=write(base/'project.json',{'project_id':pid,'workflow_intake':ref(intake)})
    adoption_path,record=adoption(base,pid,analysis,script,manuscript,[video,manuscript],auth,scope,intake)
    return {'project':project,'adoption':adoption_path,'intake':intake,'analysis':analysis,'script':script,
            'manuscript':manuscript,'video':video,'auth':auth,'record':record,'scope':scope,'pid':pid}

def video_analysis_fixture(base,action='script',paywall_ready=False,production_episodes=('1',)):
    base=Path(base);base.mkdir(parents=True,exist_ok=True);pid='synthetic-video-analysis'
    video,analysis,shot=source_media_and_evidence(base,pid)
    auth=write(base/'SYNTHETIC-user-scope.txt','SYNTHETIC not real user authorization')
    scope={'description':'SYNTHETIC source-only scope','episodes':['1']}
    if production_episodes is not None:scope['production_episodes']=list(production_episodes)
    paywall={'status':'confirmed','basis':'source','last_free_episode':'1','first_paid_episode':'2',
             'scan':{'coverage':'complete','finding':'found','sources':[ref(video)],'scope':scope,
                     'locations':['SYNTHETIC source position'],'evidence':ref(auth)}} if paywall_ready else {'status':'pending'}
    intake=write(base/'intake.json',{'protocol':'workflow-intake/1','project_id':pid,'source_kind':'video',
        'sources':[{**ref(video),'role':'primary'}],'scope':scope,'goals':['localization' if action=='localize' else 'script'],
        'localization':{'mode':'preserve','production_language':'fr','target_readers':['synthetic'],
                        'setting':{'country':'fictional','period':'modern'},'decision':ref(auth)},
        'paywall':paywall,'authorization':{'actions':[action],'evidence':ref(auth)}})
    project=write(base/'project.json',{'project_id':pid,'workflow_intake':ref(intake)})
    adoption_path,record=adoption(base,pid,analysis,None,None,[video],auth,scope,intake)
    return {'project':project,'adoption':adoption_path,'intake':intake,'analysis':analysis,'video':video,
            'auth':auth,'record':record,'scope':scope,'pid':pid}


def advance_analysis_to_script(f,confirm_paywall=False):
    """Create a new stage version; retain every original analysis review unchanged."""
    base=Path(f['project']).parent;old=json.loads(Path(f['adoption']).read_text(encoding='utf-8'))
    manuscript=write(base/'SYNTHETIC-script.json',{'episodes':[{'episode':'1','production_language':'fr','scenes':[{'beats':[{'type':'vo','speaker':'narrator','text':'SYNTHETIC speech.'}]}]}]});script=base/'script.json'
    analysis=json.loads(Path(f['analysis']).read_text(encoding='utf-8'));shot=analysis['entries'][0]['source_shots'][0]
    write(script,{'protocol':'remake-source-map/1','project_id':f['pid'],'stage':'script','adopted_script':ref(manuscript),
        'parent_maps':[{**ref(f['analysis']),'role':'source_map'}],
        'entries':[{'id':'script-event-1','execution_mode':'source_transfer','source_event_ids':['original-1'],
                    'source_shots':[shot],'unit_ids':['EP01_S01_B001']}]})
    intake=json.loads(Path(f['intake']).read_text(encoding='utf-8'));intake['sources'].append({**ref(manuscript),'role':'derived'})
    intake['goals']=['prompts'];intake['authorization']['actions']=['script','prompt']
    if confirm_paywall:
        intake['paywall']={'status':'confirmed','basis':'source','last_free_episode':'1','first_paid_episode':'2',
          'scan':{'coverage':'complete','finding':'found','sources':[ref(f['video'])],'scope':f['scope'],
                  'locations':['SYNTHETIC position'],'evidence':ref(f['auth'])}}
    write(f['intake'],intake)
    project=json.loads(Path(f['project']).read_text(encoding='utf-8'));project['workflow_intake']=ref(f['intake']);write(f['project'],project)
    _,fresh=adoption(base/'SYNTHETIC-script-stage',f['pid'],f['analysis'],script,manuscript,[f['video'],manuscript],f['auth'],f['scope'],f['intake'])
    old['stages']['script']=fresh['stages']['script']
    full=write(base/'SYNTHETIC-remake-full-v2.json',old)
    return {**f,'full_adoption':full,'script':script,'manuscript':manuscript}

