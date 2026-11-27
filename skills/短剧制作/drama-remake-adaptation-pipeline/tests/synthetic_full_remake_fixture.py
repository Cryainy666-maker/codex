"""Synthetic media fixture; content and reviews do not certify a real production."""
import importlib.util
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
_adapter_path=Path(__file__).absolute().parent.parent/'scripts/unified_remake.py'
_spec=importlib.util.spec_from_file_location('synthetic_remake_adapter',_adapter_path)
_adapter=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(_adapter)
SKILLS=_adapter.skills_root()
sys.path[:0]=[str(SKILLS/'drama-prompt-generator/tests'),str(SKILLS/'drama-prompt-generator/scripts')]
from test_remake_routing import routed_fixture,attach_script_map,refresh,w
import remake_contract as rc
from synthetic_preflight_fixture import adoption

def full_video_fixture(root):
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        raise unittest.SkipTest('FFmpeg tools required for synthetic video preflight')
    f=routed_fixture(Path(root));attach_script_map(f);base=f.pp.parent
    evidence=base/'SYNTHETIC-user-evidence.txt';evidence.write_text('SYNTHETIC not a real user decision',encoding='utf-8')
    video=base/'SYNTHETIC-video.mp4';mapping=w.load(f.source_map)
    analysis=w.resolve(mapping['parent_maps'][0],base);script=f.script_map
    duration=max(shot['end'] for entry in w.load(analysis)['entries'] for shot in entry.get('source_shots',[]))
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'testsrc=size=128x96:rate=10:duration={duration}',
                    '-c:v','libx264','-pix_fmt','yuv420p','-n',str(video)],check=True)
    vref=w.ref(video,base)
    for path in (analysis,script):
        data=w.load(path)
        for event in data['entries']:
            for shot in event.get('source_shots',[]):shot['video']=vref
        if path==script:
            data['parent_maps']=[{**w.ref(analysis,base),'role':'source_map'}]
            data['adopted_script']=w.ref(f.script,base)
        w.write(path,data)
        if path==analysis:
            source_spec=importlib.util.spec_from_file_location('full_fixture_source_evidence',Path(__file__).resolve().parents[1]/'scripts/source_evidence.py')
            source=importlib.util.module_from_spec(source_spec);source_spec.loader.exec_module(source)
            prepared=source.prepare(analysis,base/'SYNTHETIC-evidence-v01',Path(__file__).resolve().parents[2]/'ffmpeg-skill/scripts')
            data['source_evidence']=prepared['source_evidence'];w.write(analysis,data)
    mapping['parent_maps']=[{**w.ref(analysis,base),'role':'source_map'},{**w.ref(script,base),'role':'source_map'}]
    for event in mapping['entries']:
        for shot in event['shots']:
            if 'source_position' in shot:shot['source_position']['video']=vref
    w.write(f.source_map,mapping);f.p,f.b=rc.bind(f.p,f.b,base,f.source_map)
    scope={'description':'SYNTHETIC full prompt scope','production_episodes':['1']};ev=w.ref(evidence,base)
    intake=base/'SYNTHETIC-intake.json'
    rec={'protocol':'workflow-intake/1','project_id':f.pid,'source_kind':'video',
         'sources':[{**vref,'role':'primary'},{**w.ref(f.script,base),'role':'derived'}],
         'scope':scope,'goals':['prompts'],
         'localization':{'mode':'preserve','production_language':'es','target_readers':['synthetic'],
                         'setting':{'country':'fictional','period':'modern'},'decision':ev},
         'paywall':{'status':'confirmed','basis':'source','last_free_episode':'1','first_paid_episode':'2',
                    'scan':{'coverage':'complete','finding':'found','sources':[vref],'scope':scope,
                            'locations':['SYNTHETIC location'],'evidence':ev}},
         'authorization':{'actions':['prompt'],'evidence':ev}}
    w.write(intake,rec);f.p['workflow_intake']=w.ref(intake,base);refresh(f)
    adoption_path,_=adoption(base,f.pid,analysis,script,f.script,[video,f.script],evidence,scope,intake)
    return {'fixture':f,'project':f.pp,'batch':f.bp,'adoption':adoption_path,'video':video,
            'analysis':analysis,'script_map':script,'manuscript':f.script,'intake':intake}
