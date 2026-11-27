"""Link pre-call, localization and real media records; never proves service/human facts."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path

from guards import checked_evidence, concrete, verify_tool_inputs
from media_check import target_spec, validate_image


def file_path(ref, base):
    if not isinstance(ref,dict) or not isinstance(ref.get('path'),str):
        raise ValueError('Actual local input required')
    return (Path(base).parent / ref['path']).resolve()


def planned_inputs(plan, resources):
    items={x['id']:x for x in resources.get('items',[])}
    research={x['id']:x for x in plan.get('research_references',[])}
    result={}
    for row in plan.get('inputs',[]):
        key=row.get('resource_id') if 'resource_id' in row else row.get('reference_id')
        source=items.get(key) if 'resource_id' in row else research.get(key)
        if key in result or not source or not isinstance(source.get('file'),dict):
            raise ValueError('Unique real planned input required: '+str(key))
        result[key]=source['file']
    return result


def call_steps(plan, resources):
    inputs=planned_inputs(plan,resources)
    rows=plan.get('call_steps',[dict(id='main',tool=plan.get('tool'),prompt=plan.get('prompt'),input_ids=list(inputs))])
    if not isinstance(rows,list) or not rows:raise ValueError('call_steps must be a nonempty list')
    steps={};used=set()
    for step in rows:
        if (not isinstance(step,dict) or not concrete(step.get('id')) or step['id'] in steps or
                not concrete(step.get('tool')) or not concrete(step.get('prompt')) or
                not isinstance(step.get('input_ids'),list) or len(set(step['input_ids']))!=len(step['input_ids']) or
                not set(step['input_ids']).issubset(inputs)):
            raise ValueError('Every call step needs unique id, complete tool/prompt and known unique input_ids')
        steps[step['id']]=step;used.update(step['input_ids'])
    if used!=set(inputs):raise ValueError('All planned actual inputs must enter at least one explicit call step')
    return steps,inputs


def localization_documents(project, requirement, project_path):
    source_ids=set(requirement.get('source_ids',[]))
    sources=[]
    for row in project.get('sources',[]):
        if row['id'] in source_ids:
            sources.append({'id':row['id'],'sha256':hashlib.sha256(file_path(row,project_path).read_bytes()).hexdigest()})
    plan=requirement.get('plan',{})
    prompt=plan.get('prompt','')
    if plan.get('call_steps'):
        prompt+='\n'+ '\n'.join(x.get('prompt','') for x in plan['call_steps'])
    return [dict(id='requirement:'+requirement['id'],text=prompt,role='prompt'),
            dict(id='sources:'+requirement['id'],text=json.dumps(sources,sort_keys=True,separators=(',',':')),role='source')]


def localization_module():
    path=Path(__file__).resolve().parents[1]/'references/localization/scripts/check_localization.py'
    spec=importlib.util.spec_from_file_location('asset_bound_localization',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def validate_localization(project,resources,project_path,resource_path,selected_ids,mode='production'):
    """Compatibility hook: visual asset work has no text-localization gate.

    Text localization is an independently requested writing task. Selecting
    Spain/LatAm visual references does not require a language profile, audio
    samples or semantic-review evidence before asset work can proceed.
    """
    return [], [], []


def prepare_records(project,resources,project_path,resource_path,selected_ids):
    from asset_plan import plan_fingerprint,production_context
    result={}
    for req in resources['requirements']:
        if req['id'] in selected_ids:
            result[req['id']]=dict(plan_sha256=plan_fingerprint(project,resources,req,project_path,resource_path),
                                   plan=copy.deepcopy(req['plan']),permissions=copy.deepcopy(project['permissions']),
                                   capabilities=copy.deepcopy(project['settings']['capabilities']),
                                   production_context=production_context(project,project_path))
    return result


def validate_generated_input_lineage(project,resources,batch,project_path,resource_path,selected_ids):
    """Check existing generated inputs before issuing a new target call receipt.

    Walk input owners once; validate_generated_links calls validate_intake directly,
    so this entrypoint wrapper never recursively issues or validates a target call.
    """
    reqs={r['id']:r for r in resources['requirements']}
    items={i['id']:i for i in resources['items']}
    pending=[x['resource_id'] for rid in selected_ids for x in reqs[rid].get('plan',{}).get('inputs',[]) if isinstance(x,dict) and isinstance(x.get('resource_id'),str)]
    visited=set();owners=set();errors=[]
    from guards import dependency_scope
    tasks=[t for t in batch['tasks'] if t.get('kind')=='asset']
    # A newly generated input has an active task origin. Bind its actual origin
    # before authorizing another call, rather than waiting until delivery.
    for rid in selected_ids:
        targets=[t for t in tasks if rid in t.get('requirement_ids',[])]
        for row in reqs[rid].get('plan',{}).get('inputs',[]):
            mid=row.get('resource_id') if isinstance(row,dict) else None
            prov=items.get(mid,{}).get('provenance',{})
            if not isinstance(prov,dict) or prov.get('operation') not in ('generate','generated','edit'):continue
            origins={t['id'] for t in tasks if mid in t.get('resource_ids',[]) and any(mid in reqs[x].get('resource_ids',[]) for x in t.get('requirement_ids',[]) if x in reqs)}
            if not targets or not origins or any(not origins.intersection(dependency_scope(batch,[t['id']])) for t in targets):
                errors.append(dict(code='ASSET_INPUT_DEPENDENCY_REQUIRED',location=rid,message='Generated input origin must enter the actual task dependency closure: '+str(mid)))
    while pending:
        mid=pending.pop()
        if mid in visited:continue
        visited.add(mid);item=items.get(mid,{})
        prov=item.get('provenance',{})
        if not isinstance(prov,dict) or prov.get('operation') not in ('generate','generated','edit'):continue
        found={rid for rid,r in reqs.items() if mid in r.get('resource_ids',[])}
        if not found:
            errors.append(dict(code='ASSET_GENERATED_RESOURCE_UNOWNED',location=mid,message='Generated input needs its real owning requirement and valid receipt'))
        for rid in found-owners:
            pending.extend(x['resource_id'] for x in reqs[rid].get('plan',{}).get('inputs',[]) if isinstance(x,dict) and isinstance(x.get('resource_id'),str))
        owners.update(found)
    if owners:
        ee,checked=validate_generated_links(project,resources,batch,project_path,resource_path,owners,visited)
        errors.extend(ee)
    else:checked=[]
    return errors,checked


def validate_generated_links(project,resources,batch,project_path,resource_path,selected_ids,used_ids=None):
    from asset_plan import plan_fingerprint,validate_intake,production_context
    errors=[];checked=[]
    reqs={r['id']:r for r in resources['requirements']}
    for item in resources['items']:
        prov=item.get('provenance',{})
        if not isinstance(prov,dict):continue  # provenance adapter reports the malformed row
        owners=[r for r in reqs.values() if r['id'] in selected_ids and item['id'] in r.get('resource_ids',[])]
        operation='generate' if prov.get('operation')=='generated' else prov.get('operation')
        for req in owners:
            if req.get('disposition') in ('generate','variant') and (operation not in ('generate','edit') or operation!=req.get('plan',{}).get('operation')):
                errors.append(dict(code='ASSET_OPERATION_INTENT_MISMATCH',location=item['id'],message='Current generation/variant requirement cannot relabel its output as import/plan/review or change the frozen operation'))
        if prov.get('operation') not in ('generate','generated','edit'):continue
        if not owners:
            if used_ids is not None and item['id'] in used_ids:
                errors.append(dict(code='ASSET_GENERATED_RESOURCE_UNOWNED',location=item['id'],message='Generated task media needs a scoped owning requirement and receipt'))
            continue
        try:
            ref=prov.get('precall_receipt');path=checked_evidence(ref,resource_path)
            checked.append({'path':str(path),'sha256':ref['sha256']})
            receipt=json.loads(path.read_text(encoding='utf-8-sig'))
            if (receipt.get('check_kind')!='asset_plan' or receipt.get('action')!='pre_generate' or
                    receipt.get('status')!='PREGENERATE_RECORDS_CURRENT' or receipt.get('errors') or
                    receipt.get('project_id')!=project['project_id'] or type(receipt.get('precall_contract')) is not int or receipt.get('precall_contract')!=2):
                raise ValueError('Current successful pre-call receipt for this project required')
            prepared_rows = receipt.get('prepared_requirements', {})
            unified = any(isinstance(row, dict) and 'workflow_intake' in row.get('production_context', {}) for row in prepared_rows.values()) if isinstance(prepared_rows, dict) else False
            historical = False
            try:
                verify_tool_inputs(receipt.get('tool_inputs'),path,'asset_plan','pre_generate', unified=unified)
            except (OSError, ValueError):
                from guards import verify_historical_producer
                verify_historical_producer(receipt.get('tool_inputs'), unified=unified)
                # Unified historical receipts retain their original intake context.
                historical = not unified
            historical_project = copy.deepcopy(project)
            if historical: historical_project.pop('workflow_intake', None)
            owner_ids={r['id'] for r in owners}
            recorded_steps={rid:set() for rid in owner_ids}
            calls=prov.get('calls',[])
            if not calls:raise ValueError('Actual calls required')
            for call in calls:
                rid=call.get('requirement_id')
                if rid not in owner_ids:raise ValueError('Call must identify its actual mapped requirement')
                req=reqs[rid];prepared=receipt.get('prepared_requirements',{}).get(rid,{})
                if prepared.get('production_context')!=production_context(historical_project,project_path):
                    raise ValueError('Production design/localization context changed; a new reviewed plan and receipt are required')
                operation='generate' if prov.get('operation')=='generated' else prov.get('operation')
                if operation!=req.get('plan',{}).get('operation'):
                    raise ValueError('Actual operation differs from frozen plan')
                fp=plan_fingerprint(historical_project,resources,req,project_path,resource_path)
                if prepared.get('plan_sha256')!=fp or call.get('plan_sha256')!=fp or prepared.get('plan')!=req.get('plan'):
                    raise ValueError('Frozen plan, receipt and actual call version differ')
                context=copy.deepcopy(historical_project)
                if not isinstance(prepared.get('permissions'),list) or any(not isinstance(x,str) for x in prepared['permissions']):
                    raise ValueError('Historical permission record must be an explicit action list')
                context['permissions']=prepared.get('permissions',[])
                context['settings']['capabilities']=prepared.get('capabilities',{})
                ee,_,cc=validate_intake(context,resources,batch,project_path,resource_path,'pre_generate',[rid])
                if ee:raise ValueError('Frozen pre-call prerequisites no longer validate: '+','.join(x['code'] for x in ee))
                checked.extend(cc)
                steps,inputs=call_steps(req['plan'],resources)
                sid=call.get('step_id','main')
                if sid not in steps:raise ValueError('Actual call references unknown planned step')
                step=steps[sid]
                if call.get('prompt')!=step['prompt'] or call.get('tool')!=step['tool']:
                    raise ValueError('Actual prompt/tool differs from frozen call step')
                rows=call.get('actual_inputs',[])
                if {x.get('id') for x in rows}!=set(step['input_ids']) or len(rows)!=len(step['input_ids']):
                    raise ValueError('Actual image input set differs from frozen step')
                for row in rows:
                    expected=inputs[row['id']]
                    actual=row.get('file',row)
                    if actual.get('sha256')!=expected.get('sha256'):
                        raise ValueError('Actual input bytes differ from frozen input')
                    checked_evidence(actual,resource_path)
                recorded_steps[rid].add(sid)
            for rid,done in recorded_steps.items():
                if not done:raise ValueError('No linked call for mapped generated requirement: '+rid)
                expected,_=call_steps(reqs[rid]['plan'],resources)
                if done!=set(expected):raise ValueError('Required staged call is absent')
        except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
            errors.append(dict(code='ASSET_PRECALL_LINK_REQUIRED',location=item['id'],message=str(exc)))
    return errors,checked


def validate_delivered_images(resources,resource_path,selected_ids,used_ids=None,*,reference_ids=None):
    errors=[];reports=[]
    items={i['id']:i for i in resources['items']}
    for req in resources['requirements']:
        if req['id'] not in selected_ids:continue
        for rid in req.get('resource_ids',[]):
            item=items.get(rid,{})
            if item.get('kind')=='audio' or not item.get('file'):continue
            try:
                spec=target_spec(req.get('plan'),req.get('kind'))
                actual_spec=target_spec({'target_spec':item.get('target_spec',{})})
                if any(k in spec and spec[k]!=v for k,v in actual_spec.items()):
                    raise ValueError('Resource specification contradicts its requirement target')
                spec.update(actual_spec)
                info=validate_image(file_path(item['file'],resource_path),spec,reference_asset=True)
                reports.append(dict(resource_id=rid,requirement_id=req['id'],**info))
            except (OSError,ValueError,KeyError,TypeError) as exc:
                errors.append(dict(code='ASSET_MEDIA_TECHNICAL',location=rid,message=str(exc)))
    covered={r['resource_id'] for r in reports}
    for rid in (set(used_ids or [])-covered):
        item=items.get(rid,{})
        if item.get('kind')=='audio' or not item.get('file'):continue
        if any(rid in req.get('resource_ids',[]) for req in resources['requirements'] if req['id'] in selected_ids):continue
        try:
            platform_reference=reference_ids is None or rid in reference_ids
            spec=target_spec({'target_spec':item.get('target_spec',{})},item.get('kind'),reference_asset=platform_reference)
            reports.append(dict(resource_id=rid,requirement_id=None,input_only=True,**validate_image(file_path(item['file'],resource_path),spec,reference_asset=platform_reference)))
        except (OSError,ValueError,KeyError,TypeError) as exc:
            errors.append(dict(code='ASSET_MEDIA_TECHNICAL',location=rid,message=str(exc)))
    return errors,reports
