"""Initialize an independent asset task. No media, decisions or approvals are fabricated."""
import argparse
import json
from pathlib import Path
from init_task import initialize
from flow_core import file_ref


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True);p.add_argument('--project-id',required=True);p.add_argument('--episode',action='append',required=True)
    p.add_argument('--decision',required=True);p.add_argument('--source',action='append',required=True)
    p.add_argument('--task-kind',choices=('original','remake'),default='remake');p.add_argument('--language',default='');p.add_argument('--setting',default='')
    p.add_argument('--design-profile',choices=('general','neutral-spanish','latam','spain'),default='general')
    p.add_argument('--workflow-intake',help='Existing unified intake record; initialization does not authorize creation')
    p.add_argument('--authorized-action',action='append',choices=('generate','edit'),default=[])
    a=p.parse_args()
    try:
        sources=[x.split('=',1) for x in a.source]
        if any(len(x)!=2 for x in sources):raise ValueError('Use source_id=actual_path')
        result=initialize(a.out,a.project_id,a.task_kind,a.episode,a.decision,sources,a.language,a.setting,workflow_intake=a.workflow_intake)
        root=Path(a.out).resolve();pp=root/'project.json';rp=root/'resources.json'
        project=json.loads(pp.read_text(encoding='utf-8'));resources=json.loads(rp.read_text(encoding='utf-8'))
        project['settings']={'workflow_focus':'assets','image_code_schema':'compact/1','design_profile':a.design_profile,'review_policy':{'mode':'best_available'},'capabilities':{k:{'status':'unknown','evidence':None} for k in ('generate','edit','view_images','save','pass_references')}}
        project['permissions']=sorted(set(a.authorized_action))
        for name in ('downloads','work','outputs'):(root/name).mkdir(exist_ok=True)
        # Visual reference regions do not create a text-language requirement.
        resources.update(asset_intake={'schema_version':1,'scope_note':'','adopted_version':'','baseline_status':'unresolved','source_ids':[],
            'inventory_status':'partial','inventory_reviewed_by':'','inventory_evidence':None,'decisions_note':'','conflicts':[]},requirements=[],visual_decisions=[])
        rp.write_text(json.dumps(resources,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');project['resources']=file_ref(rp,pp)
        pp.write_text(json.dumps(project,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        result['notes']+=['Explicit assets profile: no downstream prompt segments required.','Fill the current adopted baseline and actual requirements; no future image/code rows are created.','Permission flags only record existing authorization; capability and approval facts remain unknown.']
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except (ValueError,OSError) as exc:
        print(json.dumps({'status':'BLOCKED','error':str(exc)},ensure_ascii=False));return 2


if __name__=='__main__':raise SystemExit(main())
