"""Synthetic authorized-adaptation prerequisite, no real human review."""
from pathlib import Path
import json
from test_unified_text import UnifiedTextTests

def adapt_prerequisite_fixture(base,prompt_ready=False,source_kind='script'):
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
    f.build('script');hand=f.read(f.handoff);hand['mode']='adaptation';hand['purpose']='prerequisite';hand['paywall_sensitive']=True
    intake=f.read(f.intake);intake['localization']['mode']='adapt';intake['source_kind']=source_kind;intake['goals']=['prompts'];intake['authorization']['actions']=['script','prompt'];intake['sources'].append({**f.ref(f.output),'role':'derived'})
    if prompt_ready:
        intake['paywall']={'status':'confirmed','basis':'source','last_free_episode':'1','first_paid_episode':'2',
          'scan':{'coverage':'complete','finding':'found','sources':[f.ref(f.source)],'scope':f.scope,'locations':['SYNTHETIC position'],'evidence':f.ref(f.evidence)}}
    f.save(f.intake,intake);f.snapshot.write_bytes(f.intake.read_bytes());hand['intake_snapshot']=f.ref(f.snapshot)
    project=f.read(f.project);project['workflow_intake']=f.ref(f.intake);f.save(f.project,project);digest=f.ref(f.intake)['sha256']
    adopted=f.read(f.adoption);adopted.update(mode='adaptation',purpose='prerequisite',paywall_sensitive=True,intake_sha256=digest)
    f.save(f.adoption,adopted);hand['adoption_evidence']=f.ref(f.adoption)
    for phase in ('author','main','buddy'):
        path=Path(hand['reviews'][phase]['path']);review=f.read(path);review.update(mode='adaptation',purpose='prerequisite',paywall_sensitive=True,intake_sha256=digest)
        f.save(path,review);hand['reviews'][phase]=f.ref(path)
    path=Path(hand['reviews']['discussion']['path']);discussion=f.read(path);discussion.update(mode='adaptation',purpose='prerequisite',paywall_sensitive=True,intake_sha256=digest)
    discussion['main_initial']=hand['reviews']['main'];discussion['buddy_initial']=hand['reviews']['buddy'];f.save(path,discussion)
    hand['reviews']['discussion']=f.ref(path);f.save(f.handoff,hand)
    return {'project':f.project,'intake':f.intake,'handoff':f.handoff,'output':f.output,'source':f.source,
            'adoption':f.adoption,'mapping':f.map,'scope':f.scope}


