#!/usr/bin/env python3
"""Asset provenance adapter for drama-flow/1. Python 3.10+, standard library only."""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate_provenance(items, base_dir, mode='plan'):
    """Validate declared relations and bytes, never image meaning or actual service use."""
    errors, warnings, checked = [], [], []
    base = Path(base_dir)

    def issue(code, where, detail='', pending=False):
        (warnings if pending and mode == 'plan' else errors).append(
            {'code': code, 'message': f'{where}: {detail}' if detail else where, 'location': where})

    def identity(value, where):
        if not isinstance(value, dict):
            issue('ASSET_FILE_REFERENCE_INVALID', where)
            return None
        remote = value.get('remote')
        if remote is not None:
            if not isinstance(remote, dict) or not any(isinstance(remote.get(k), str) and remote[k].strip() for k in ('uri', 'native_id')):
                issue('ASSET_REMOTE_ID_REQUIRED', where)
                return None
            evidence = remote.get('evidence')
            if not isinstance(evidence, dict):
                issue('ASSET_REMOTE_EVIDENCE_REQUIRED', where)
                return None
            if identity(evidence, where + '.remote.evidence') is None:
                return None
            return ('remote', remote.get('uri'), remote.get('native_id'))
        path, expected = value.get('path'), value.get('sha256')
        if not isinstance(path, str) or not path.strip():
            issue('ASSET_LOCAL_PATH_REQUIRED', where)
            return None
        if not isinstance(expected, str) or not re.fullmatch(r'[a-fA-F0-9]{64}', expected):
            issue('ASSET_LOCAL_HASH_REQUIRED', where)
            return None
        p = Path(path)
        if not p.is_absolute():
            p = base / p
        p = p.resolve()
        if not p.is_file():
            issue('ASSET_FILE_MISSING', where, str(p))
            return None
        actual = digest(p)
        checked.append({'path': str(p), 'sha256': actual})
        if actual != expected.lower():
            issue('ASSET_FILE_HASH_MISMATCH', where, str(p))
            return None
        return ('local', actual)

    def ref_file(row):
        return row.get('file', row) if isinstance(row, dict) else None

    if not isinstance(items, list):
        return [{'code': 'ASSET_ITEMS_INVALID', 'message': 'Expected items array.'}], warnings, checked
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            issue('ASSET_ITEM_INVALID', f'items[{index}]')
            continue
        label = str(item.get('id', index))
        prov = item.get('provenance')
        if prov is None:
            issue('ASSET_PROVENANCE_UNDECLARED', label,
                  'Declare import+source_index for existing material, or the real operation and source relations.', pending=True)
            continue
        if not isinstance(prov, dict) or type(prov.get('schema_version')) is not int or prov.get('schema_version') != 1:
            issue('ASSET_PROVENANCE_SCHEMA_UNSUPPORTED', label)
            continue
        op = prov.get('operation')
        if op not in ('import', 'plan', 'generate', 'generated', 'edit', 'review'):
            issue('ASSET_OPERATION_INVALID', label)
            continue
        if op == 'import':
            if identity(prov.get('source_index'), label + '.source_index') is None:
                issue('ASSET_IMPORT_SOURCE_INDEX_REQUIRED', label)
            # Existing materials do not require invented historical calls.
        registry, observations = {}, {}

        def source(row, where, require_known=False):
            if not isinstance(row, dict) or not isinstance(row.get('id'), str) or not row['id'].strip():
                issue('ASSET_REFERENCE_ID_REQUIRED', where)
                return None
            rid = row['id']
            ident = identity(ref_file(row), where + '.file')
            if require_known and rid not in registry:
                issue('ASSET_GHOST_REFERENCE', where, rid)
            elif ident is not None and rid in registry and registry[rid] != ident:
                issue('ASSET_REFERENCE_IDENTITY_CHANGED', where, rid)
            elif not require_known and ident is not None:
                registry[rid] = ident
            return rid

        for group in ('research_references', 'edit_sources', 'resource_inputs'):
            rows = prov.get(group, [])
            if not isinstance(rows, list):
                issue('ASSET_REFERENCE_LIST_INVALID', label + '.' + group)
                continue
            seen = set()
            for number, row in enumerate(rows):
                where = f'{label}.{group}[{number}]'
                rid = source(row, where)
                if rid in seen:
                    issue('ASSET_REFERENCE_DUPLICATE_IN_GROUP', where, rid)
                if rid is not None:
                    seen.add(rid)
                if group == 'research_references' and isinstance(row, dict) and rid is not None:
                    observations[rid] = row
                    if not row.get('purpose'):
                        issue('ASSET_REFERENCE_PURPOSE_REQUIRED', where)
                if group == 'edit_sources' and isinstance(row, dict) and not row.get('invariants'):
                    issue('ASSET_EDIT_INVARIANTS_REQUIRED', where, pending=True)
        planned = prov.get('planned_inputs', [])
        if not isinstance(planned, list):
            issue('ASSET_PLANNED_INPUTS_INVALID', label)
        else:
            for number, row in enumerate(planned):
                source(row, f'{label}.planned_inputs[{number}]', require_known=True)
        calls = prov.get('calls', [])
        if not isinstance(calls, list):
            issue('ASSET_CALLS_INVALID', label)
            calls = []
        submitted, native_seen = {}, set()
        for number, call in enumerate(calls):
            where = f'{label}.calls[{number}]'
            if not isinstance(call, dict):
                issue('ASSET_CALL_INVALID', where)
                continue
            trace = call.get('trace_id')
            if not isinstance(trace, str) or not trace.strip():
                issue('ASSET_TRACE_ID_REQUIRED', where,
                      'A task-local trace ID labels a recorded call; it is not a native service ID.')
                trace = f'INVALID-{number}'
            if trace in submitted:
                issue('ASSET_TRACE_ID_DUPLICATE', where, trace)
            actual = call.get('actual_inputs')
            if not isinstance(actual, list):
                issue('ASSET_ACTUAL_INPUTS_REQUIRED', where)
                actual = []
            submitted[trace] = set()
            for k, row in enumerate(actual):
                rid = source(row, f'{where}.actual_inputs[{k}]', require_known=True)
                if rid is not None:
                    if rid in submitted[trace]:
                        issue('ASSET_ACTUAL_INPUT_DUPLICATE', where, rid)
                    submitted[trace].add(rid)
                if isinstance(row, dict) and not row.get('purpose'):
                    issue('ASSET_INPUT_PURPOSE_REQUIRED', where)
            if not isinstance(call.get('tool'), str) or not call['tool'].strip():
                issue('ASSET_CALL_TOOL_REQUIRED', where)
            if not isinstance(call.get('prompt'), str) or not call['prompt'].strip():
                issue('ASSET_CALL_PROMPT_REQUIRED', where)
            native = call.get('native_call_id')
            if native is None:
                if not isinstance(call.get('native_call_id_reason'), str) or not call['native_call_id_reason'].strip():
                    issue('ASSET_NATIVE_ID_UNAVAILABLE_REASON_REQUIRED', where)
            elif not isinstance(native, str) or not native.strip():
                issue('ASSET_NATIVE_ID_INVALID', where)
            elif native in native_seen:
                issue('ASSET_NATIVE_ID_DUPLICATE', where, native)
            else:
                native_seen.add(native)
        if op in ('generate', 'generated', 'edit') and not calls:
            issue('ASSET_REAL_CALLS_NOT_RECORDED', label, pending=True)
        if op == 'edit' and not prov.get('edit_sources'):
            issue('ASSET_EDIT_SOURCE_REQUIRED', label, pending=True)
        if op == 'edit' and calls:
            all_submitted = set().union(*submitted.values()) if submitted else set()
            for row in prov.get('edit_sources', []):
                if isinstance(row, dict) and isinstance(row.get('id'), str) and row['id'] not in all_submitted:
                    issue('ASSET_EDIT_SOURCE_NOT_SUBMITTED', label, row['id'])
        bindings = prov.get('required_reference_bindings', [])
        if not isinstance(bindings, list):
            issue('ASSET_BINDINGS_INVALID', label)
            bindings = []
        for number, binding in enumerate(bindings):
            where = f'{label}.required_reference_bindings[{number}]'
            if (not isinstance(binding, dict) or not isinstance(binding.get('reference_id'), str)
                    or binding.get('reference_id') not in registry):
                issue('ASSET_REQUIRED_REFERENCE_GHOST', where)
                continue
            rid = binding['reference_id']
            if type(binding.get('must_review')) is not bool or type(binding.get('must_pass_to_model')) is not bool:
                issue('ASSET_BINDING_FLAGS_REQUIRED', where)
            if not binding.get('requirement') or not binding.get('reason'):
                issue('ASSET_BINDING_BASIS_REQUIRED', where)
            if binding.get('must_review'):
                review = observations.get(rid, {})
                observed = review.get('observed') is True
                description = review.get('observation') or review.get('observed_content')
                if not observed or not description:
                    issue('ASSET_REQUIRED_REVIEW_PENDING', where, rid, pending=True)
            if binding.get('must_pass_to_model'):
                target_calls = binding.get('call_trace_ids')
                if target_calls is None:
                    if len(submitted) == 1:
                        target_calls = list(submitted)
                    elif not submitted:
                        issue('ASSET_REQUIRED_INPUT_NOT_SUBMITTED', where, rid, pending=True)
                        continue
                    else:
                        issue('ASSET_BINDING_CALL_SCOPE_REQUIRED', where,
                              'For multiple calls, specify actual call_trace_ids rather than forcing every image into every stage.')
                        continue
                if not isinstance(target_calls, list) or not target_calls:
                    issue('ASSET_BINDING_CALL_SCOPE_INVALID', where)
                    continue
                for trace in target_calls:
                    if not isinstance(trace, str) or trace not in submitted:
                        issue('ASSET_BINDING_CALL_GHOST', where, str(trace))
                    elif rid not in submitted[trace]:
                        issue('ASSET_REQUIRED_INPUT_NOT_SUBMITTED', where, rid + '@' + str(trace))
    # Duplicate physical refs are one fact, even when used in several roles.
    checked = list({(x['path'], x['sha256']): x for x in checked}.values())
    return errors, warnings, checked


def check_assets(project_path, mode='plan', stage='asset_inputs', task_id=None):
    from flow_core import check_flow, resolved_file, sha256_file
    import flow_core
    report = check_flow(project_path, mode=mode, task_kind='asset', task_ids=[task_id] if task_id else None)
    report.update({'check_kind':'asset_flow','stage':stage,'verified_task_ids':[],'outputs':[]})
    report['adapter_sha256']=digest(__file__)
    package=Path(__file__).resolve().parents[1]
    from guards import tool_inputs
    report['tool_inputs']=tool_inputs('asset_flow','asset_inputs')
    report['checked_inputs'].extend(report['tool_inputs'])
    project_file = Path(project_path).resolve()
    try:
        project = json.loads(project_file.read_text(encoding='utf-8-sig'))
        resource_ref = project['resources']
        resource_path = Path(resource_ref['path'])
        if not resource_path.is_absolute():
            resource_path = project_file.parent / resource_path
        resource_path = resource_path.resolve()
        resources = json.loads(resource_path.read_text(encoding='utf-8-sig'))
        batch_path=resolved_file(project['batch'],project_file)
        batch=json.loads(batch_path.read_text(encoding='utf-8-sig'))
        scoped_tasks=report.get('tasks',[])
        selected_requirements={rid for task in scoped_tasks for rid in task.get('requirement_ids',[])} if task_id else {r['id'] for r in resources.get('requirements',[])}
        # Asset professional gates apply equally to standalone and joint workflows.
        from asset_plan import validate_intake
        ie,iw,ic=validate_intake(project,resources,batch,project_file,resource_path,'plan' if mode=='plan' else 'deliver',sorted(selected_requirements) if task_id else None,{t['id'] for t in scoped_tasks} if task_id else None)
        report['errors'].extend(ie);report['warnings'].extend(iw);report['checked_inputs'].extend(ic)
        report['asset_intake_verified_by_tool']=not ie
        used={rid for task in scoped_tasks for rid in task.get('resource_ids',[])}
        input_only_ids=set()
        # Actual use also includes planned inputs, even if not repeated on the task.
        for req in resources.get('requirements',[]):
            if req['id'] in selected_requirements:
                input_only_ids.update(x['resource_id'] for x in req.get('plan',{}).get('inputs',[]) if isinstance(x,dict) and isinstance(x.get('resource_id'),str))
        # Asset tasks may list edit inputs too; mapped outputs are always checked below.
        reference_ids=used-input_only_ids
        used.update(input_only_ids)
        if mode in ('trial','production'):
            from asset_release import validate_generated_links,validate_generated_input_lineage,validate_delivered_images,validate_localization
            ge,gc=validate_generated_links(project,resources,batch,project_file,resource_path,selected_requirements,used)
            de,dc=validate_generated_input_lineage(project,resources,batch,project_file,resource_path,selected_requirements)
            me,mr=validate_delivered_images(resources,resource_path,selected_requirements,used,reference_ids=reference_ids)
            le,lc,lr=validate_localization(project,resources,project_file,resource_path,selected_requirements,'production')
            report['errors'].extend(ge+de+me+le);report['checked_inputs'].extend(gc+dc+lc)
            if project.get('settings',{}).get('novel_direct_profile')=='1' or project.get('settings',{}).get('image_code_schema')=='compact/1':
                from novel_direct import validate_decoded_formats
                report['errors'].extend(validate_decoded_formats(resources,mr))
            report['technical_inspections']=mr;report['localization_reports']=lr
            report['technical_media_verified_by_tool']=bool(mr) and not me
        errors, warnings, checked = [], [], []
        items=resources.get('items')
        if not isinstance(items,list):
            errors=[{'code':'ASSET_ITEMS_INVALID','message':'Expected resources items array.'}]
        else:
            for item in items:
                if isinstance(item,dict) and item.get('kind')=='audio':
                    continue  # Audio identity is checked by core; sound provenance is outside this skill.
                dependent=isinstance(item,dict) and item.get('id') in used
                ee,ww,cc=validate_provenance([item],resource_path.parent,mode if dependent else 'plan')
                if task_id is None or dependent:
                    errors.extend(ee); warnings.extend(ww); checked.extend(cc)
        report.setdefault('errors', []).extend(errors)
        report.setdefault('warnings', []).extend(warnings)
        report['asset_provenance_checked_inputs'] = checked
        report['checked_inputs'] = list({(x['path'], x['sha256']): x for x in
                                        report.get('checked_inputs', []) + checked}.values())
        candidates=[t for t in report.get('tasks',[]) if t.get('stage')==stage and
                    (task_id is None or t.get('id')==task_id)]
        if task_id is not None and not candidates:
            report['errors'].append({'code':'ASSET_TASK_STAGE_MISMATCH','message':str(task_id)+' / '+stage})
        if stage!='asset_inputs':
            report['warnings'].append({'code':'ASSET_STAGE_NOT_VERIFIED','message':'Only asset_inputs is a deterministic completed adapter stage; image generation, visual review and adoption remain separate.'})
        elif len(candidates)>1:
            report['warnings'].append({'code':'ASSET_TASK_SELECTION_REQUIRED','message':'Use --task-id for one task result; a batch check does not merge unrelated output contracts.'})
        elif len(candidates)==1 and not report.get('errors'):
            task=candidates[0]
            outputs=[]
            for out in task.get('outputs',[]):
                op=resolved_file(out,batch_path)
                if not op.is_file():
                    report['warnings'].append({'code':'ASSET_OUTPUT_PENDING','message':str(op)})
                    break
                outputs.append({'path':str(op),'sha256':sha256_file(op)})
            else:
                if outputs and str(resource_path) in {x['path'] for x in outputs}:
                    report['verified_task_ids']=[task['id']]
                    report['outputs']=outputs
                else:
                    report['warnings'].append({'code':'ASSET_CURRENT_RESOURCE_OUTPUT_REQUIRED','message':'A completed asset_inputs task must deliver its current resources JSON; other reports alone do not prove that table.'})
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        report.setdefault('errors', []).append({'code':'ASSET_INPUT_UNREADABLE','message':str(exc)})
    report['status'] = 'BLOCKED' if report.get('errors') else 'STRUCTURE_PASS'
    report['quality_verified_by_tool'] = False
    report['asset_limits'] = 'Declared relations, actual file bytes and records only; no proof of image meaning, viewing, service consumption, platform binding or adoption.'
    return report


def _main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    for name in ('check','export-handoff','status'):
        p=commands.add_parser(name)
        p.add_argument('--project',required=True)
        p.add_argument('--mode',choices=('plan','trial','production'),default='plan')
        p.add_argument('--report')
        p.add_argument('--stage',default='asset_inputs')
        p.add_argument('--task-id')
        if name=='export-handoff': p.add_argument('--out',required=True)
        if name=='status': p.add_argument('--state',required=True)
    args=parser.parse_args()
    result=check_assets(args.project,args.mode,args.stage,args.task_id)
    if not result.get('errors') and args.command=='export-handoff':
        if args.mode=='plan':
            result['status']='BLOCKED'
            result['errors']=[{'code':'ASSET_HANDOFF_MODE_REQUIRED','message':'Choose explicit trial or production.'}]
        else:
            from flow_core import export_handoff
            exported=export_handoff(args.project,args.out,mode=args.mode)
            result['handoff']=exported
            if exported.get('status')=='BLOCKED' or exported.get('errors'):
                result['status']='BLOCKED'
                result['errors'].extend(exported.get('errors',[]))
            elif exported.get('output'):
                result['handoff_output']=exported['output']
    elif args.command=='status' and not result.get('errors'):
        from flow_core import status
        result=status(args.project,args.state)
    payload=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    if args.report:
        path=Path(args.report).expanduser().resolve()
        package=Path(__file__).resolve().parents[1]
        if path==package or package in path.parents:
            raise ValueError('Task reports must be outside the installed skill')
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('x',encoding='utf-8') as stream:
            stream.write(payload)
    print(payload,end='')
    return 1 if result.get('errors') or result.get('status')=='BLOCKED' else 0


def main():
    try:
        return _main()
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        print(json.dumps({'status':'BLOCKED','check_kind':'asset_flow',
                          'errors':[{'code':'ASSET_COMMAND_FAILED','message':str(exc)}],
                          'verified_task_ids':[],'quality_verified_by_tool':False},ensure_ascii=False,indent=2))
        return 1


if __name__=='__main__':
    raise SystemExit(main())
