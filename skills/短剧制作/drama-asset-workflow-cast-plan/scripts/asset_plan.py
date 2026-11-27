"""Asset-only script intake and pre-call records. No image generation or semantic certification."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path


def prompt_appearance_issues(plan, location='plan'):
    """Flag known face/identity wording in new model text, not sources or images."""
    import unicodedata
    region = r'(?:east\s+|south\s+|southeast\s+|south\s+east\s+|northeast\s+|north\s+east\s+)?asians?|asiatic[oa]?s?|eurasians?|oriental'
    person = r'(?:faces?|facial|features?|appearance|looking|looks?|people|persons?|models?|beauty|beauties|females?|males?|portraits?|men|women|man|woman|boys?|girls?|child(?:ren)?|actors?|actress(?:es)?|adults?|individuals?|teenagers?|babies|ethnicity|ethnic|descent|cast|eyes?|rostros?|caras?|facciones|rasgos|apariencia|personas?|hombres?|mujer(?:es)?|chicos?|chicas?|ninos?|ninas?|actores?|actrices|ojos?)'
    gap = r'(?:[\s,:]+(?:young|old|elderly|adult|human|looking|inspired|facial|with|an|a|of|de|una|un|con|sin|no)){0,3}[\s,:]+'
    patterns = [
        re.compile(r'\b(?:' + region + r')\b' + gap + person + r'\b'),
        re.compile(r'\b' + person + r'\b' + gap + r'(?:' + region + r')\b'),
        re.compile(r'\b(?:no|not|non|without|exclude|excluding|avoid)\s+(?:' + region + r')\b'),
        re.compile(r'^(?:' + region + r')$'),
        re.compile(r'(?:亚裔|亞裔)|(?:亚洲|亞洲|东亚|東亞|东南亚|東南亞|东北亚|東北亞|南亚|南亞)[^\n。！？；,，]{0,10}(?:面孔|脸|臉|面容|长相|長相|五官|外貌|人脸|人臉|人物|男人|女人|男性|女性|血统|血統|裔)|(?:面孔|脸|臉|面容|长相|長相|五官|外貌)[^\n。！？；,，]{0,8}(?:亚洲|亞洲|东亚|東亞|东南亚|東南亞)'),
        re.compile(r'\b(?:chinese|japanese|korean)\b' + gap + person + r'\b'),
        re.compile(r'(?:中式|日韩|日韓|东方|東方)[^\n。！？；,，]{0,4}(?:面孔|脸|臉|面容|五官)|(?:日本|韩国|韓國|中国|中國)[^\n。！？；,，]{0,4}(?:面孔|脸|臉|面容|五官|女性|女子|男性|男子|女孩|男孩|女人|男人|人物)'),
    ]
    # Accent/width variants are text normalization, never an ethnicity classifier.
    def normalized(text):
        text=unicodedata.normalize('NFKD',unicodedata.normalize('NFKC',text)).casefold()
        text=''.join(' ' if ch in '-_‐‑–—' else ch for ch in text
                     if not unicodedata.combining(ch) and ch not in '\u200b\u200c\u200d\ufeff')
        # Mask only this local species phrase; another human phrase still checks.
        return re.sub(r'\basian\s+elephants?\b',lambda m:' '*len(m.group()),text)
    found=[]
    def walk(value, path, model_text=False):
        if isinstance(value,str):
            if model_text:
                match=next((m for pattern in patterns if (m:=pattern.search(normalized(value)))),None)
                if match:
                    found.append({'code':'ASSET_PROMPT_APPEARANCE_FORBIDDEN','location':path,
                                  'message':'Blocked face/identity wording in model text; report the exact source text, correct it and recheck before calling. Matched: '+match.group(0)})
        elif isinstance(value,list):
            for i,item in enumerate(value):walk(item,f'{path}[{i}]',model_text)
        elif isinstance(value,dict):
            for key,item in value.items():
                name=str(key).casefold().replace('-','_')
                if not model_text and name in ('prompt_review','prompt_reviews','reviews','first_review','discussion','issues','research_references','source_basis'):
                    continue
                model_keys=('prompt','prompts','positive_prompt','negative_prompt','negativeprompt',
                            'system_prompt','user_prompt','planned_prompt','final_prompt','combined_prompt',
                            'prompt_prefix','prompt_suffix','negative','messages','instructions')
                walk(item,path+'.'+str(key),model_text or name in model_keys)
    walk(plan,location)
    return found


def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf-8')).hexdigest()


def file_digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def resolve(ref,base):
    if not isinstance(ref,dict) or not isinstance(ref.get('path'),str):
        raise ValueError('Expected real path/sha256 reference')
    p=Path(ref['path'])
    return (p if p.is_absolute() else Path(base).parent/p).resolve()


def production_context(project, project_path):
    """Bind visual design selection independently of optional text settings."""
    result = {'design_profile': project.get('settings', {}).get('design_profile')}
    if project.get('settings', {}).get('novel_direct_profile') == '1': result['novel_direct_profile'] = '1'
    if project.get('workflow_intake'):
        ref = project['workflow_intake']
        try: actual = file_digest(resolve(ref, project_path))
        except (OSError, ValueError): actual = 'MISSING'
        result['workflow_intake'] = {'ref': ref, 'actual_sha256': actual}
    return result


def plan_fingerprint(project,resources,req,project_path,resource_path):
    """Bind only this requirement and its actual prerequisites, excluding future result mappings."""
    items={i['id']:i for i in resources.get('items',[])}
    plan={k:v for k,v in req.get('plan',{}).items() if k not in ('first_review','discussion')}
    deps={i.get('resource_id') for i in plan.get('inputs',[]) if isinstance(i,dict)}
    sources={s['id']:s for s in project.get('sources',[])}
    def actual(ref,base):
        try:return file_digest(resolve(ref,base))
        except (ValueError,OSError):return 'MISSING'
    decisions=[d for d in resources.get('visual_decisions',[]) if req['id'] in d.get('requirement_ids',[])]
    baseline=resources.get('asset_intake',{})
    scoped_baseline={k:v for k,v in baseline.items() if k not in ('conflicts','pending_text_requirement_ids')}
    scoped_baseline['conflicts']=[c for c in baseline.get('conflicts',[]) if req['id'] in c.get('requirement_ids',[])]
    scoped_baseline['pending_text_requirement']=req['id'] in baseline.get('pending_text_requirement_ids',[])
    return digest({'project_id':project.get('project_id'),'baseline':scoped_baseline,
        'requirement':{k:v for k,v in req.items() if k not in ('plan','resource_ids')},'plan':plan,
        'sources':{s:actual(sources.get(s),project_path) for s in req.get('source_ids',[])},
        'decisions':[dict(d,actual_source=actual(d.get('source'),resource_path)) for d in decisions],
        'inputs':{i:actual(items.get(i,{}).get('file'),resource_path) for i in deps if i is not None},
        'research_bytes':[{'id':x.get('id'),'actual_sha256':actual(x.get('file'),resource_path)} for x in plan.get('research_references',[]) if isinstance(x,dict)],
        'language':project.get('language'),'setting':project.get('setting'),'review_policy':project.get('settings',{}).get('review_policy'),
        'production_context':production_context(project,project_path)})


def validate_intake(project,resources,batch,project_path,resource_path,action='plan',selected_ids=None,task_ids=None):
    errors,warnings,checked=[],[],[]
    strict=action!='plan'
    from guards import concrete
    from media_check import target_spec,validate_image
    from asset_release import call_steps
    policy=project.get('settings',{}).get('review_policy',{})
    if not isinstance(policy,dict) or policy.get('mode','best_available') not in ('best_available','two_reviewers'):
        errors.append({'code':'ASSET_REVIEW_POLICY_INVALID','location':'settings.review_policy','message':'Use best_available or two_reviewers'})
        policy={}
    def issue(code,where,message,pending=False):
        (warnings if pending and not strict else errors).append({'code':code,'location':where,'message':message})
    def text(value,where):
        if not isinstance(value,str) or not value.strip():issue('ASSET_CONCRETE_TEXT',where,'Concrete statement required')
    def source(ref,where):
        try:
            p=resolve(ref,resource_path);h=file_digest(p)
            if not p.stat().st_size:raise ValueError('Nonempty evidence/input file required')
            if not p.read_bytes().strip():raise ValueError('Evidence cannot contain whitespace only')
            if ref.get('sha256')!=h:issue('ASSET_INTAKE_SOURCE_DRIFT',where,str(p))
            checked.append({'path':str(p),'sha256':h})
            return p
        except (OSError,ValueError,TypeError) as exc:issue('ASSET_INTAKE_SOURCE_INVALID',where,str(exc));return None
    def quote(row,where,question=False):
        p=source(row.get('source'),where)
        if p is None:return
        try:
            if p.suffix.lower() not in ('.txt','.md'):raise ValueError('Use UTF-8 TXT/MD decision excerpt')
            lines=p.read_text(encoding='utf-8-sig').splitlines();s=row['source'].get('start_line');e=row['source'].get('end_line')
            if type(s) is not int or type(e) is not int or not 1<=s<=e<=len(lines):raise ValueError('Real inclusive 1-based line window required')
            window='\n'.join(lines[s-1:e]);a=row.get('answer_text')
            if not isinstance(a,str) or not a.strip() or a not in window:raise ValueError('Actual answer/delegation must occur in this source window')
            if question and (not isinstance(row.get('question_text'),str) or not row['question_text'].strip() or row['question_text'] not in window):raise ValueError('Actual question required in the same Q/A window')
        except (OSError,UnicodeError,ValueError,KeyError) as exc:issue('ASSET_VISUAL_DECISION_QUOTE',where,str(exc))
    sources={s['id']:s for s in project.get('sources',[]) if isinstance(s,dict) and 'id'in s}
    items={i['id']:i for i in resources.get('items',[]) if isinstance(i,dict) and 'id'in i}
    raw=resources.get('requirements',[])
    if not isinstance(raw,list):issue('ASSET_REQUIREMENTS_TYPE','requirements','Array required');return errors,warnings,checked
    reqs={}
    for row in raw:
        if not isinstance(row,dict):issue('ASSET_REQUIREMENT_TYPE','requirements','Object required');continue
        rid=row.get('id')
        if not isinstance(rid,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*',rid) or rid in reqs:issue('ASSET_REQUIREMENT_ID','requirements','Unique stable ID required');continue
        reqs[rid]=row
    chosen=set(reqs if selected_ids is None else selected_ids)
    if not chosen.issubset(reqs):issue('ASSET_REQUIREMENT_UNKNOWN','requirements','Unknown selected requirement')
    chosen.intersection_update(reqs)
    baseline=resources.get('asset_intake')
    if not isinstance(baseline,dict):
        issue('ASSET_INTAKE_REQUIRED','asset_intake','Declare adopted source/version and coverage before production',True)
        baseline={}
    if type(baseline.get('schema_version')) is not int or baseline.get('schema_version')!=1:issue('ASSET_INTAKE_SCHEMA','asset_intake','schema_version=1 required',True)
    for k in ('scope_note','adopted_version','decisions_note'):text(baseline.get(k),'asset_intake.'+k)
    base_sources=baseline.get('source_ids',[])
    if not isinstance(base_sources,list) or not base_sources or any(s not in sources for s in base_sources):issue('ASSET_INTAKE_BASELINE','asset_intake.source_ids','Actual adopted source IDs required',True)
    status=baseline.get('baseline_status')
    if status not in ('adopted','approved_design_pending_text','unresolved'):issue('ASSET_INTAKE_BASELINE','asset_intake.baseline_status','Use adopted / approved_design_pending_text / unresolved',True)
    if status=='unresolved':issue('ASSET_INTAKE_UNRESOLVED','asset_intake','Resolve the baseline affecting this task first',True)
    if status=='approved_design_pending_text':
        quote(baseline.get('adoption_basis',{}),'asset_intake.adoption_basis')
        design_ids=baseline.get('design_source_ids',[])
        if not isinstance(design_ids,list) or not design_ids or any(x not in sources for x in design_ids):issue('ASSET_DESIGN_SOURCE','asset_intake','Actual separately adopted design source required')
        for r in chosen:
            if r in baseline.get('pending_text_requirement_ids',[]) and not set(reqs[r].get('source_ids',[])).intersection(design_ids):issue('ASSET_TEXT_DESIGN_CONFLICT',r,'Affected requirement must explicitly use the adopted design source')
        warnings.append({'code':'ASSET_TEXT_NOT_SYNCED','message':'Design basis recorded separately; manuscript/Word has not been synchronized.'})
    if baseline.get('inventory_status')!='complete':issue('ASSET_INVENTORY_PARTIAL','asset_intake.inventory_status','Complete the declared current-scope requirement inventory before release',True)
    if baseline.get('inventory_status')=='complete':
        text(baseline.get('inventory_reviewed_by'),'asset_intake.inventory_reviewed_by');source(baseline.get('inventory_evidence'),'asset_intake.inventory_evidence')
    if not reqs:issue('ASSET_REQUIREMENTS_EMPTY','requirements','Empty inventory is not proof that no assets are needed',True)
    episodes=set()
    for rid,r in reqs.items():
        relevant=rid in chosen
        if selected_ids is not None and not relevant:continue
        for k in ('entity_id','state_id','name','source_locator','purpose','reason'):text(r.get(k),rid+'.'+k)
        if r.get('kind') not in ('character','animal','scene','prop','group'):issue('ASSET_REQUIREMENT_KIND',rid,'Only actual character/animal/scene/prop/group requirements; no dispatch or blocking diagrams')
        eps=r.get('episodes');sids=r.get('source_ids');rids=r.get('resource_ids')
        if not isinstance(eps,list) or not eps or any(e not in project.get('target_episodes',[]) for e in eps):issue('ASSET_REQUIREMENT_EPISODES',rid,'Declare actual current episodes')
        else:episodes.update(eps)
        if not isinstance(sids,list) or not sids or any(s not in sources for s in sids):issue('ASSET_REQUIREMENT_SOURCE',rid,'Actual source IDs required')
        if not isinstance(rids,list) or len(rids)!=len(set(rids)) or any(x not in items for x in rids):issue('ASSET_REQUIREMENT_RESOURCE',rid,'Actual resource IDs required; unknown/future media cannot be mapped');rids=[]
        disp=r.get('disposition')
        if disp not in ('reuse','generate','variant','describe','pending'):issue('ASSET_DISPOSITION',rid,'Use reuse/generate/variant/describe/pending')
        if disp=='pending' and relevant:issue('ASSET_REQUIREMENT_PENDING',rid,'Real unresolved requirement',True)
        if disp=='describe' and rids:issue('ASSET_DESCRIBE_HAS_MEDIA',rid,'Direct description must not claim an independent image')
        for media_id in rids:
            item=items[media_id]
            if any(item.get(k)!=r.get(k) for k in ('kind','entity_id','state_id')):issue('ASSET_REQUIREMENT_IDENTITY',rid,'Mapped actual entity/state/type differs')
            if item.get('file') is None:issue('ASSET_FUTURE_MEDIA_ROW',media_id,'Do not place future images/codes in items; keep the plan in requirements')
        if action=='deliver' and relevant and disp not in ('describe','pending') and not rids:issue('ASSET_REQUIREMENT_UNDELIVERED',rid,'Actual selected output missing')
    if action!='pre_generate' and selected_ids is None and set(project.get('target_episodes',[]))-episodes:issue('ASSET_EPISODE_REQUIREMENTS','requirements','Current-scope episodes missing from the inventory',True)
    conflicts=baseline.get('conflicts',[])
    if not isinstance(conflicts,list):issue('ASSET_CONFLICT_TYPE','asset_intake.conflicts','Array required');conflicts=[]
    for c in conflicts:
        if not isinstance(c,dict) or not isinstance(c.get('requirement_ids'),list) or not set(c.get('requirement_ids',[])).issubset(reqs):issue('ASSET_CONFLICT_SCOPE','asset_intake.conflicts','Known affected requirements required');continue
        if chosen.intersection(c['requirement_ids']) and c.get('status')!='resolved':issue('ASSET_CONFLICT_PENDING',c.get('id','conflict'),str(c.get('detail','Unresolved')),True)
        elif chosen.intersection(c['requirement_ids']):source(c.get('resolution_evidence'),str(c.get('id','conflict'))+'.resolution')
    decisions=resources.get('visual_decisions',[])
    if not isinstance(decisions,list):issue('ASSET_DECISIONS_TYPE','visual_decisions','Array required');decisions=[]
    seen=set()
    for d in decisions:
        if not isinstance(d,dict) or not isinstance(d.get('id'),str) or d['id'] in seen:issue('ASSET_DECISION_ID','visual_decisions','Unique decision objects required');continue
        seen.add(d['id']);targets=d.get('requirement_ids',[])
        if not isinstance(targets,list) or not targets or not set(targets).issubset(reqs):issue('ASSET_DECISION_SCOPE',d['id'],'Known affected requirements required');continue
        if not chosen.intersection(targets):continue
        if d.get('state')=='pending':issue('ASSET_VISUAL_DECISION_PENDING',d['id'],'Wait for this actual user choice; unrelated research can continue',True);continue
        origin=d.get('origin')
        if origin not in ('asked','provided','delegated') or d.get('state')!=('delegated' if origin=='delegated' else 'answered'):issue('ASSET_DECISION_STATE',d['id'],'Direct answers and scoped delegation differ')
        quote(d,d['id'],origin=='asked');text(d.get('application'),d['id']+'.application')
        expected=d.get('applied_plan_sha256',{})
        for rid in chosen.intersection(targets):
            actual=digest(reqs[rid].get('plan',{}).get('design'))
            if not isinstance(expected,dict) or expected.get(rid)!=actual:issue('ASSET_DECISION_APPLICATION_DRIFT',rid,'Review the actual visual design application')
    asset_only=project.get('settings',{}).get('workflow_focus')=='assets'
    tasks=batch.get('tasks',[])
    if asset_only and any(t.get('kind')=='prompt' for t in tasks):issue('ASSET_ONLY_HAS_PROMPT_TASK','batch','Use joint workflow for prompt tasks')
    for task in tasks:
        if task.get('kind')!='asset' or (task_ids is not None and task.get('id') not in task_ids):continue
        ids=task.get('requirement_ids',[])
        if not isinstance(ids,list) or not ids or any(not isinstance(x,str) for x in ids) or not set(ids).issubset(reqs):
            issue('ASSET_TASK_REQUIREMENTS',task.get('id','task'),'Every asset task, including joint workflows, needs actual requirement IDs',True)
            continue
        if selected_ids is not None and not chosen.intersection(ids):continue
        allowed=set()
        for rid in ids:
            req=reqs[rid];allowed.update(req.get('resource_ids',[]))
            plan=req.get('plan',{})
            if isinstance(plan,dict):
                allowed.update(x.get('resource_id') for x in plan.get('inputs',[]) if isinstance(x,dict) and isinstance(x.get('resource_id'),str))
        for media_id in task.get('resource_ids',[]):
            if items.get(media_id,{}).get('kind')!='audio' and media_id not in allowed:
                issue('ASSET_TASK_RESOURCE_UNOWNED',task['id'],'Actual task media must be a mapped output or explicit planned input: '+str(media_id))
    if action=='deliver':
        for rid in chosen:
            owners=[t for t in tasks if t.get('kind')=='asset' and rid in t.get('requirement_ids',[])]
            if not owners:issue('ASSET_REQUIREMENT_TASK_COVERAGE',rid,'A real asset task must cover this requirement')
            for media_id in reqs[rid].get('resource_ids',[]):
                if not any(media_id in t.get('resource_ids',[]) for t in owners):issue('ASSET_TASK_MEDIA_COVERAGE',rid,'Mapped media must enter the actual asset task review scope')
    if action=='pre_generate':
        if not selected_ids:issue('ASSET_PREGENERATE_TARGET','requirements','Select the actual requirement(s) to call')
        for rid in chosen:
            if rid not in reqs:continue
            r=reqs[rid];plan=r.get('plan',{})
            if r.get('disposition') not in ('generate','variant'):issue('ASSET_NO_NEW_GENERATION',rid,'Reuse/direct-description does not authorize regeneration')
            if not isinstance(plan,dict):issue('ASSET_PLAN_REQUIRED',rid,'Actual plan required');continue
            for k in ('design','prompt','tool','target_specification'):text(plan.get(k),rid+'.plan.'+k)
            layout='scene_single' if r.get('kind')=='scene' else ('group_single' if r.get('kind')=='group' else 'single_row_four')
            if r.get('kind')=='character' and plan.get('layout')=='portrait_single' and plan.get('reference_use')=='voice_sample':
                decision_id=plan.get('layout_decision_id')
                decision=next((d for d in decisions if isinstance(d,dict) and concrete(decision_id) and
                    d.get('id')==decision_id and isinstance(d.get('requirement_ids'),list) and rid in d['requirement_ids']),None)
                if decision and decision.get('origin') in ('asked','provided','delegated') and decision.get('state')==('delegated' if decision.get('origin')=='delegated' else 'answered'):
                    layout='portrait_single'
            if plan.get('layout')!=layout:issue('ASSET_LAYOUT_PLAN',rid,'Use current subject-specific format: '+layout+'; a character voice_sample portrait_single also needs its scoped current layout_decision_id')
            try:
                target_spec(plan,r.get('kind'),require_geometry=True);call_steps(plan,resources)
            except (ValueError,TypeError,KeyError) as exc:issue('ASSET_PLAN_CONTRACT',rid,str(exc))
            operation=plan.get('operation')
            if operation not in ('generate','edit'):issue('ASSET_OPERATION_PLAN',rid,'Explicit actual generate/edit operation required')
            if operation not in project.get('permissions',[]):issue('ASSET_OPERATION_NOT_AUTHORIZED_RECORD',rid,'Actual task authorization must be recorded; this field does not grant it')
            research=plan.get('research_references',[])
            if not isinstance(research,list):issue('ASSET_RESEARCH_REFERENCES',rid,'Actual research reference array required');research=[]
            research_map={}
            consumed_references={x.get('reference_id') for x in plan.get('inputs',[]) if isinstance(x,dict) and isinstance(x.get('reference_id'),str)}
            for rr in research:
                if not isinstance(rr,dict) or not isinstance(rr.get('id'),str) or rr['id'] in research_map:issue('ASSET_RESEARCH_REFERENCE_ID',rid,'Unique research reference ID required');continue
                research_map[rr['id']]=rr
                selected=rr.get('selected',True)
                if type(selected) is not bool:issue('ASSET_RESEARCH_SELECTION_INVALID',rid,'selected must be a boolean when provided')
                # Missing selection means current research; consumed inputs cannot opt out.
                if selected is not False or rr['id'] in consumed_references:
                    source(rr.get('file'),rid+'.research.'+rr['id'])
                    try:validate_image(resolve(rr.get('file'),resource_path),{})
                    except (OSError,ValueError,TypeError) as exc:issue('ASSET_RESEARCH_IMAGE_INVALID',rid,str(exc))
                    if rr.get('observed') is not True or not isinstance(rr.get('observation'),str) or not rr['observation'].strip():issue('ASSET_RESEARCH_NOT_OBSERVED',rid,'Selected research must have actual visible observations')
                    text(rr.get('purpose'),rid+'.research.'+rr['id']+'.purpose')
                    for k in ('source_page','use','exclude','design_change'):
                        if k in rr:text(rr[k],rid+'.research.'+rr['id']+'.'+k)
            profile=plan.get('research_profile')
            if profile not in ('new_major_character','wardrobe_change','retained_no_change','other'):issue('ASSET_RESEARCH_PROFILE_REQUIRED',rid,'Declare the actual new-face, wardrobe-change, retained, or other scope')
            design_profile=project.get('settings',{}).get('design_profile')
            if design_profile not in ('general','neutral-spanish','latam','spain'):issue('ASSET_DESIGN_PROFILE_REQUIRED',rid,'Declare actual general or current Spanish design branch; language alone does not select a national setting')
            if r.get('kind')=='character':
                if r.get('role_scope') not in ('major','supporting','temporary') or r.get('identity_mode') not in ('new','retained'):issue('ASSET_CHARACTER_SCOPE_REQUIRED',rid,'Declare source-based role scope and whether identity is new or retained')
                if r.get('role_scope')=='major' and r.get('identity_mode')=='new' and profile!='new_major_character':issue('ASSET_MAJOR_RESEARCH_PROFILE',rid,'Declare the actual new-identity design scope; external references are optional')
            if profile=='new_major_character':
                if r.get('kind')!='character':issue('ASSET_RESEARCH_PROFILE_MISMATCH',rid,'New major character branch is for character identity design')
            if profile in ('new_major_character','wardrobe_change'):
                wardrobe=plan.get('wardrobe_ids',[])
                if not isinstance(wardrobe,list) or not wardrobe:issue('ASSET_WARDROBE_SCOPE_REQUIRED',rid,'Declare the actual new outfit(s)')
            if profile=='retained_no_change':text(plan.get('reuse_basis'),rid+'.reuse_basis')
            inp=plan.get('inputs',[])
            if not isinstance(inp,list):issue('ASSET_PLAN_INPUTS',rid,'Array of actual input resources required');inp=[]
            input_ids=[]
            for ref in inp:
                if isinstance(ref,dict) and 'reference_id' in ref and 'resource_id' not in ref:
                    research_ref=research_map.get(ref['reference_id'])
                    if not research_ref:issue('ASSET_PLAN_REFERENCE_UNKNOWN',rid,'Real research reference ID required');continue
                    source(research_ref.get('file'),rid+'.reference_input.'+ref['reference_id'])
                    try:validate_image(resolve(research_ref.get('file'),resource_path),{})
                    except (OSError,ValueError,TypeError) as exc:issue('ASSET_PLAN_INPUT_TECHNICAL',rid,str(exc))
                    if research_ref.get('observed') is not True or not research_ref.get('observation'):issue('ASSET_RESEARCH_NOT_OBSERVED',rid,'Input reference must be actually viewed, not treated as an adopted asset')
                    text(ref.get('purpose'),rid+'.reference_input.purpose')
                    continue
                if not isinstance(ref,dict) or 'reference_id' in ref or ref.get('resource_id') not in items:issue('ASSET_PLAN_INPUT_UNKNOWN',rid,'Choose one actual resource_id or research reference_id');continue
                iid=ref['resource_id'];input_ids.append(iid);item=items[iid];text(ref.get('purpose'),rid+'.input.purpose')
                if item.get('file') is None:issue('ASSET_PLAN_INPUT_PENDING',rid,'Required input has no actual media')
                else:source(item['file'],rid+'.input.'+iid)
                input_ready = item.get('selection')=='adopted' and all(item.get('reviews',{}).get(role,{}).get('status')=='pass' for role in ('technical','visual'))
                if not input_ready and item.get('kind')=='character':
                    try:
                        from guards import visual_skip_refs
                        actual_hash = file_digest(resolve(item['file'], resource_path))
                        for evidence in visual_skip_refs(item,project,resources,batch,resource_path,actual_hash):
                            source(evidence,rid+'.input_waiver.'+iid)
                        input_ready = True
                        warnings.append({'code':'CHARACTER_BASE_VISUAL_UNVERIFIED','location':rid,'message':'Authorized identity/stage reuse only; no visual-quality pass'})
                    except (OSError,ValueError,TypeError,KeyError,AttributeError):
                        pass
                if not input_ready:issue('ASSET_PLAN_INPUT_UNREVIEWED',rid,'Actual checked input or authorized same-character unreviewed base required')
                if item.get('file'):
                    try:validate_image(resolve(item['file'],resource_path),{})
                    except (OSError,ValueError,TypeError) as exc:issue('ASSET_PLAN_INPUT_TECHNICAL',rid,str(exc))
            if operation=='edit' and not inp:issue('ASSET_EDIT_BASE_REQUIRED',rid,'An actual planned image base is required')
            locks=plan.get('identity_lock_resource_ids',[])
            if not isinstance(locks,list) or not set(locks).issubset(input_ids):issue('ASSET_IDENTITY_LOCK_NOT_INPUT',rid,'Every required approved mother image must actually be in the input plan')
            for lock in locks if isinstance(locks,list) else []:
                if lock in items and any(items[lock].get(k)!=r.get(k) for k in ('entity_id','kind')):
                    issue('ASSET_IDENTITY_LOCK_ENTITY',rid,'Mother image must represent this actual entity and kind')
            retained_character=r.get('kind')=='character' and r.get('identity_mode')=='retained'
            if (r.get('disposition')=='variant' or retained_character) and not locks:issue('ASSET_VARIANT_MOTHER_REQUIRED',rid,'Variant or retained identity generation needs its actual same-entity mother image')
            if r.get('kind')=='scene' and not locks:
                reference_inputs={x.get('reference_id') for x in inp if isinstance(x,dict)}
                if not any(x.get('selected',True) is True or x['id'] in reference_inputs for x in research_map.values()):
                    issue('ASSET_SCENE_REFERENCE_REQUIRED',rid,'Use real-image research appropriate to this script setting, or an actual approved scene mother input; group references may be reused')
            required_caps=([operation] if operation in ('generate','edit') else [])+['view_images','save']+(['pass_references'] if inp else [])
            caps=project.get('settings',{}).get('capabilities',{})
            for cap in required_caps:
                value=caps.get(cap,{}) if isinstance(caps,dict) else {}
                if not isinstance(value,dict) or value.get('status')!='available':issue('ASSET_CAPABILITY_PENDING',rid+'.'+cap,'Check the actual current host capability first')
                else:source(value.get('evidence'),rid+'.capability.'+cap)
            expected=plan_fingerprint(project,resources,r,project_path,resource_path)
            first=plan.get('first_review',{})
            if not isinstance(first,dict) or first.get('status')!='pass' or first.get('plan_sha256')!=expected:issue('ASSET_FIRST_REVIEW_STALE',rid,'First review must bind this actual current plan and dependencies')
            else:text(first.get('reviewer'),rid+'.first_review.reviewer');source(first.get('evidence'),rid+'.first_review.evidence')
            if policy.get('mode')=='two_reviewers':
                discussion=plan.get('discussion',{});reviewers=discussion.get('reviewers',[]) if isinstance(discussion,dict) else []
                if not isinstance(discussion,dict) or discussion.get('plan_sha256')!=expected or discussion.get('status')!='pass' or not isinstance(reviewers,list) or len({x.strip().casefold() for x in reviewers if isinstance(x,str) and x.strip()})<2 or not all(isinstance(x,str) and x.strip() for x in reviewers):issue('ASSET_INDEPENDENT_REVIEW_PENDING',rid,'Actual independent discussion on this frozen plan required')
                else:
                    consensus=policy.get('consensus','ratio' if 'minimum_agreement' in policy else 'per_item')
                    if consensus=='ratio':
                        ratio=discussion.get('agreed_ratio');minimum=policy.get('minimum_agreement')
                        if type(ratio) not in (int,float) or not 0<=ratio<=1 or type(minimum) not in (int,float) or not 0<=minimum<=1 or ratio<minimum:issue('ASSET_CONSENSUS_PENDING',rid,'Explicit project ratio requirement is not satisfied')
                    elif consensus=='per_item':
                        blockers=discussion.get('blocking_issues')
                        if discussion.get('key_judgments_agreed') is not True or discussion.get('acceptance_satisfied') is not True or not isinstance(blockers,list) or blockers:
                            issue('ASSET_CONSENSUS_PENDING',rid,'Require agreement on key judgments, satisfied acceptance and an explicit empty blocker list')
                    else:issue('ASSET_REVIEW_POLICY_INVALID',rid,'Use per_item or explicitly configured ratio consensus')
                    source(discussion.get('evidence'),rid+'.discussion.evidence')
    from novel_direct import validate_novel_direct
    validate_novel_direct(project,resources,action,selected_ids,issue,source)
    return errors,warnings,list({x['path']:x for x in checked}.values())


def _check(project_path,action='plan',selected_ids=None):
    from flow_core import resolved_file,check_flow
    from asset_flow import check_assets
    pp=Path(project_path).resolve();p=load(pp);rp=resolved_file(p['resources'],pp);r=load(rp);bp=resolved_file(p['batch'],pp);b=load(bp)
    report=check_assets(pp,'production') if action=='deliver' else check_flow(pp,'plan',task_kind='asset')
    errors,warnings,checked=([],[],[]) if action=='deliver' else validate_intake(p,r,b,pp,rp,action,selected_ids)
    if action in ('plan', 'pre_generate'):
        from workflow_intake import require_action, production_episodes, episode_scope
        try:
            sources = [{'path': str(resolve(x, pp)), 'sha256': x['sha256']} for x in p.get('sources', [])]
            if not sources:
                raise ValueError('INTAKE_SOURCE_REQUIRED: Asset project needs actual sources')
            intake = require_action(p, pp.parent, 'asset_plan', expected_source=sources)
            scoped_episodes = production_episodes(intake)
            if scoped_episodes is not None and not episode_scope(p.get('target_episodes', [])).issubset(episode_scope(scoped_episodes)):
                raise ValueError('INTAKE_SCOPE_MISMATCH: Asset episodes exceed the adopted scope')
            report['localization_context'] = intake['localization']
            if p.get('language') and p['language'] != intake['localization']['production_language']:
                raise ValueError('INTAKE_LANGUAGE_MISMATCH: Asset language must match the adopted unified production language')
            if action == 'pre_generate':
                require_action(p, pp.parent, 'image', expected_source=sources)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            message = str(exc)
            code = message.split(':', 1)[0]
            if not code.startswith(('INTAKE_', 'PAYWALL_', 'GOAL_', 'AUTHORIZATION_')):
                code = 'INTAKE_INVALID'
            errors.append({'code': code, 'location': 'workflow_intake', 'message': message})
    report['errors'].extend(errors);report['warnings'].extend(warnings);report['checked_inputs'].extend(checked)
    from guards import tool_inputs
    from asset_release import validate_localization,prepare_records
    chosen=set([x['id'] for x in r.get('requirements',[])] if selected_ids is None else selected_ids)
    report['current_plan_fingerprints']={req['id']:plan_fingerprint(p,r,req,pp,rp) for req in r.get('requirements',[]) if req.get('id') in chosen and isinstance(req.get('plan'),dict)}
    if action in ('plan','pre_generate'):
        for req in r.get('requirements',[]):
            if req.get('id') in chosen and isinstance(req.get('plan'),dict):
                report['errors'].extend(prompt_appearance_issues(req['plan'],req['id']+'.plan'))
    if action=='pre_generate':
        from asset_release import validate_generated_input_lineage
        if not report['errors']:
            ge,gc=validate_generated_input_lineage(p,r,b,pp,rp,chosen)
            report['errors'].extend(ge);report['checked_inputs'].extend(gc)
        le,lc,lr=validate_localization(p,r,pp,rp,chosen,'production')
        report['errors'].extend(le);report['checked_inputs'].extend(lc);report['localization_reports']=lr
        if not report['errors']:
            report['precall_contract']=2
            report['prepared_requirements']=prepare_records(p,r,pp,rp,chosen)
    report['tool_inputs']=tool_inputs('asset_plan','pre_generate', unified=True)
    report['checked_inputs'].extend(report['tool_inputs'])
    report['check_kind']='asset_plan';report['action']=action;report['verified_task_ids']=[]
    report['status']='BLOCKED' if report['errors'] else {'plan':'PLAN_RECORDS_CURRENT','pre_generate':'PREGENERATE_RECORDS_CURRENT','deliver':'ASSET_DELIVERY_RECORDS_CURRENT'}[action]
    report['generation_performed_by_tool']=False;report['quality_verified_by_tool']=False;report['binding_verified_by_tool']=False
    report['limits']='Recorded current-scope baseline, requirement mapping, decisions and pre-call/actual-media prerequisites only. Not semantic inventory completeness, image viewing, human identity, actual permission, generation, adoption or native platform certification.'
    return report


def check(project_path,action='plan',selected_ids=None):
    """Invalid input containers are structured refusals for API and CLI alike."""
    try:
        return _check(project_path,action,selected_ids)
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        from guards import tool_inputs
        tools=tool_inputs('asset_plan','pre_generate', unified=True)
        return {'check_kind':'asset_plan','action':action,'status':'BLOCKED',
                'errors':[{'code':'ASSET_INPUT_INVALID','message':str(exc)}],
                'warnings':[],'checked_inputs':tools,'tool_inputs':tools,
                'current_plan_fingerprints':{},'verified_task_ids':[],
                'generation_performed_by_tool':False,'quality_verified_by_tool':False,
                'binding_verified_by_tool':False}


def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='command',required=True)
    c=sub.add_parser('check');c.add_argument('--project',required=True);c.add_argument('--action',choices=('plan','pre_generate','deliver'),default='plan');c.add_argument('--requirement',action='append');c.add_argument('--report')
    args=parser.parse_args()
    try:
        result=check(args.project,args.action,args.requirement)
        if args.report:
            p=Path(args.report).resolve();package=Path(__file__).resolve().parents[1]
            if p==package or package in p.parents:raise ValueError('Write task reports outside the skill package')
            p.parent.mkdir(parents=True,exist_ok=True)
            with p.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
        print(json.dumps(result,ensure_ascii=False,indent=2));return 1 if result['errors'] else 0
    except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
        print(json.dumps({'status':'BLOCKED','error':str(exc)},ensure_ascii=False));return 2


if __name__=='__main__':
    sys.exit(main())
