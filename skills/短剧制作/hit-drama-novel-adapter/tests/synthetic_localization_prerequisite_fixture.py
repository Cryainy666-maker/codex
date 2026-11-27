"""Synthetic localization prerequisite; no real language review or user acceptance."""
from pathlib import Path
import json
from test_unified_text import UnifiedTextTests

def localization_prerequisite_fixture(base,mode='preserve',readonly=False,prompt_ready=False):
    if mode not in ('preserve','relocate'):raise ValueError('mode')
    f=UnifiedTextTests();f.root=Path(base);f.root.mkdir(parents=True,exist_ok=True)
    f.scope={'description':'SYNTHETIC only','episodes':['1']}
    f.source=f.write('source.txt','SYNTHETIC source narrator.\nSYNTHETIC action.')
    f.output=f.root/'output.json'
    payload={'episodes':[{'episode':'1','production_language':'fr','scenes':[{'id':'S1','heading':'SYNTHETIC hall',
             'beats':[{'type':'vo','speaker':'narrator','text':'SYNTHETIC narration.'},
                      {'type':'action','speaker':'','text':'SYNTHETIC action.'}]}]}]}
    f.output.write_text(json.dumps(payload,ensure_ascii=False,sort_keys=True,indent=2),encoding='utf-8')
    f.evidence=f.write('evidence.txt','SYNTHETIC not a real user authorization or review.')
    f.project=f.root/'project.json';f.intake=f.root/'intake.json';f.map=f.root/'map.json';f.handoff=f.root/'handoff.json'
    f.build('localization');hand=f.read(f.handoff);hand['mode']='faithful_translation' if mode=='preserve' else 'cultural_adaptation';hand['purpose']='prerequisite'
    intake=f.read(f.intake);intake['localization']['mode']=mode;intake['goals']=['video' if readonly else 'prompts'];intake['authorization']['actions']=['video'] if readonly else ['localize','prompt']
    intake['sources'].append({**f.ref(f.output),'role':'derived'})
    if prompt_ready:
        intake['paywall']={'status':'confirmed','basis':'source','last_free_episode':'1','first_paid_episode':'2',
          'scan':{'coverage':'complete','finding':'found','sources':[f.ref(f.source)],'scope':f.scope,'locations':['SYNTHETIC position'],'evidence':f.ref(f.evidence)}}
    f.save(f.intake,intake);f.snapshot.write_bytes(f.intake.read_bytes());hand['intake_snapshot']=f.ref(f.snapshot)
    project=f.read(f.project);project['workflow_intake']=f.ref(f.intake);f.save(f.project,project);digest=f.ref(f.intake)['sha256']
    adopted=f.read(f.adoption);adopted.update(mode=hand['mode'],purpose='prerequisite',intake_sha256=digest)
    f.save(f.adoption,adopted);hand['adoption_evidence']=f.ref(f.adoption)
    for phase in ('author','main','buddy'):
        path=Path(hand['reviews'][phase]['path']);review=f.read(path);review.update(mode=hand['mode'],purpose='prerequisite',intake_sha256=digest)
        f.save(path,review);hand['reviews'][phase]=f.ref(path)
    path=Path(hand['reviews']['discussion']['path']);discussion=f.read(path);discussion.update(mode=hand['mode'],purpose='prerequisite',intake_sha256=digest)
    discussion['main_initial']=hand['reviews']['main'];discussion['buddy_initial']=hand['reviews']['buddy'];f.save(path,discussion)
    hand['reviews']['discussion']=f.ref(path);f.save(f.handoff,hand)
    return {'project':f.project,'intake':f.intake,'handoff':f.handoff,'output':f.output,'source':f.source,
            'adoption':f.adoption,'mapping':f.map,'scope':f.scope}
