"""Synthetic extraction fixture, never a real user decision or human review."""
import hashlib,json,zipfile
from pathlib import Path

def write(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if isinstance(value,(dict,list)):value=json.dumps(value,ensure_ascii=False,indent=2)+'\n'
    path.write_text(value,encoding='utf-8');return path

def ref(path):
    path=Path(path).resolve();return {'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}

def extraction_fixture(base,action='prompt',source_format='txt',readonly=False):
    base=Path(base);base.mkdir(parents=True,exist_ok=True);pid='SYNTHETIC-extraction';scope={'description':'SYNTHETIC only','episodes':['1']}
    if source_format == 'docx':
        source=base/'source.docx'
        with zipfile.ZipFile(source,'w') as archive:
            archive.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Bonjour.</w:t></w:r></w:p></w:body></w:document>')
    else: source=write(base/'source.txt','Bonjour.')
    output=write(base/'script.json',{'episodes':[{'episode':'1','production_language':'fr','scenes':[{'beats':[{'type':'vo','speaker':'Narrator','text':'Bonjour.'}]}]}]})
    evidence=write(base/'SYNTHETIC-user-evidence.txt','SYNTHETIC not a real user decision')
    scan={'coverage':'complete','finding':'found','sources':[ref(source)],'scope':scope,'locations':['synthetic location'],'evidence':ref(evidence)}
    intake=write(base/'intake.json',{'protocol':'workflow-intake/1','project_id':pid,'source_kind':'script','sources':[{**ref(source),'role':'primary'},{**ref(output),'role':'derived'}],
        'scope':scope,'goals':['video' if readonly else ('prompts' if action=='prompt' else 'assets')],
        'localization':{'mode':'preserve','production_language':'fr','target_readers':['synthetic'],
                        'setting':{'country':'fictional','period':'modern'},'decision':ref(evidence)},
        'paywall':{'status':'confirmed','basis':'source','last_free_episode':'1','first_paid_episode':'2','scan':scan},
        'authorization':{'actions':['video' if readonly else action],'evidence':ref(evidence)}})
    snapshot=base/'intake-snapshot.json';snapshot.write_bytes(intake.read_bytes())
    project=write(base/'project.json',{'project_id':pid,'workflow_intake':ref(intake)})
    mapping=write(base/'mapping.json',{'protocol':'unified-extraction-map/1','project_id':pid,'scope':scope,'action':action,
        'sources':[{'source':ref(source),'projection':ref(source),'units':[{'id':'s1','start':0,'end':8,'role':'content'}]}],
        'target_units':[{'id':'t1','pointer':'/episodes/0/scenes/0/beats/0/text','voice':'vo','speaker':'Narrator'}],
        'entries':[{'id':'m1','source_units':['s1'],'target_units':['t1'],'reason':'SYNTHETIC exact source text'}]})
    common={'project_id':pid,'goal':'extraction','purpose':'prerequisite','mode':'extract','action':action,'scope':scope,
            'paywall_sensitive':False,'output_sha256':ref(output)['sha256'],'mapping_sha256':ref(mapping)['sha256'],'intake_sha256':ref(intake)['sha256']}
    adopted=write(base/'internal-adoption.json',{**common,'kind':'internal_adoption','version':'SYNTHETIC-v1',
                'actor':'SYNTHETIC actor','decision':'SYNTHETIC only','authorization':ref(evidence)})
    reviews={}
    for phase in ('author','main','buddy'):
        ev=write(base/(phase+'-evidence.txt'),'SYNTHETIC distinct notes')
        obj={**common,'phase':phase,'status':'PASS','open_issues':[],'reviewer':'SYNTHETIC-'+phase,
             'created_at':'2026-01-01T00:00:00+00:00','evidence':ref(ev),
             'findings':[{'mapping_id':'m1','source_units':['s1'],'target_units':['t1'],'observation':'SYNTHETIC comparison only'}]}
        reviews[phase]=ref(write(base/(phase+'.json'),obj))
    ev=write(base/'discussion-evidence.txt','SYNTHETIC independent discussion notes')
    discussion={**common,'phase':'discussion','status':'PASS','open_issues':[],'agreement':True,
        'main':'SYNTHETIC-main','buddy':'SYNTHETIC-buddy','created_at':'2026-01-01T00:01:00+00:00',
        'main_initial':reviews['main'],'buddy_initial':reviews['buddy'],'evidence':ref(ev),'observation':'SYNTHETIC discussion only'}
    reviews['discussion']=ref(write(base/'discussion.json',discussion))
    handoff=write(base/'handoff.json',{'protocol':'unified-extraction-handoff/1','project_id':pid,'scope':scope,'action':action,
         'source_language':'fr','production_language':'fr','adopted_version':'SYNTHETIC-v1',
         'intake_snapshot':ref(snapshot),'output':ref(output),'mapping':ref(mapping),'adoption_evidence':ref(adopted),'reviews':reviews})
    return {'project':project,'handoff':handoff,'intake':intake,'output':output,'source':source,'mapping':mapping,
            'adoption':adopted,'evidence':evidence,'scope':scope,'action':action,'reviews':reviews}
