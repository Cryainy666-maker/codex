"""Novel-direct extension: declared coverage and evidence, never visual certification."""

import re
from pathlib import PureWindowsPath


def planned_filename(req):
    """Return a safe planned basename; this does not create or convert a file."""
    code, short = req.get('formal_prompt_code'), req.get('short_name')
    for value in (code, short):
        if (not isinstance(value, str) or not value or value != value.strip()
            or value.endswith('.') or any(ord(c) < 32 or c in '<>:"/\\|?*_' for c in value)
            or value in ('.','..') or re.fullmatch(r'(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?', value)):
            raise ValueError('Code and short name must be safe single Windows components without underscores')
    prefixes = {'character':'C','scene':'S','prop':'P','animal':'A','group':'G'}
    prefix = prefixes.get(req.get('kind'))
    if prefix is None or not re.fullmatch(prefix+r'[1-9][0-9]*', code):
        raise ValueError('Use the compact image code for the actual asset kind, starting at 1')
    if req.get('kind') == 'character':
        adopted = req.get('adopted_character_name')
        if not isinstance(adopted, str) or not adopted.strip() or not short.startswith(adopted):
            raise ValueError('Character short name must start with the explicitly bound adopted name')
        tail = short[len(adopted):]
    else:
        tail = short
    if tail and (not re.fullmatch(r'[\u3400-\u9fff0-9 ，。、“”‘’（）《》·—-]+', tail) or not re.search(r'[\u3400-\u9fff]', tail)):
        raise ValueError('Except for the adopted character name, short name uses Chinese, numbers and suitable punctuation')
    version, ext = req.get('planned_version'), req.get('planned_extension')
    if not isinstance(version, str) or not re.fullmatch(r'v[0-9]{2,}', version) or int(version[1:]) < 1:
        raise ValueError('Version must be vNN with a positive number')
    if ext not in ('.png','.jpg','.jpeg','.gif','.bmp','.tif','.tiff','.webp'):
        raise ValueError('Use a supported lowercase image extension')
    return f'{code}_{short}_{version}{ext}'


def validate_decoded_formats(resources, reports):
    """Compare the actual decoder format with the required filename extension."""
    formats = {'.png':'PNG','.jpg':'JPEG','.jpeg':'JPEG','.gif':'GIF','.bmp':'BMP','.tif':'TIFF','.tiff':'TIFF','.webp':'WEBP'}
    reqs = {r.get('id'):r for r in resources.get('requirements', []) if isinstance(r, dict)}
    errors = []
    for row in reports:
        req = reqs.get(row.get('requirement_id'))
        if req and formats.get(req.get('planned_extension')) != str(row.get('format', '')).upper():
            errors.append({'code':'NOVEL_IMAGE_FORMAT_MISMATCH','location':row.get('resource_id'), 'message':'Decoded format differs from filename extension; do not rename as conversion'})
    return errors


def validate_compact_names(project, resources, action, selected_ids, issue):
    settings = project.get('settings', {})
    novel = settings.get('novel_direct_profile') == '1'
    schema = settings.get('image_code_schema')
    if novel and schema != 'compact/1':
        issue('COMPACT_SCHEMA_REQUIRED', 'settings.image_code_schema', 'Novel direct requires compact/1')
    if schema != 'compact/1' and not novel:
        return
    reqs = [r for r in resources.get('requirements', []) if isinstance(r, dict)]
    items = {i.get('id'):i for i in resources.get('items', []) if isinstance(i, dict)}
    relevant = None if selected_ids is None else set(selected_ids)
    prompt_ids, filenames, codes = {}, {}, {}
    for req in reqs:
        rid = req.get('id')
        if req.get('disposition') == 'describe': continue
        pid = req.get('prompt_resource_id')
        if (not isinstance(pid, str) or not pid.strip()) and (relevant is None or rid in relevant):
            issue('NOVEL_PROMPT_RESOURCE_REQUIRED', str(rid), 'Stable prompt resource ID required before images exist')
        elif isinstance(pid, str) and pid.strip() and pid in prompt_ids:
            issue('NOVEL_PROMPT_RESOURCE_DUPLICATE', str(rid), 'Each image requirement must have a unique prompt resource ID')
        elif isinstance(pid, str) and pid.strip(): prompt_ids[pid] = rid
        code = req.get('formal_prompt_code')
        if isinstance(code, str) and code.strip():
            if code in codes: issue('NOVEL_FORMAL_CODE_DUPLICATE', str(rid), 'One formal image code cannot be assigned to two requirements')
            else: codes[code] = rid
        if (relevant is None or rid in relevant) and 'planned_code' in req and req['planned_code'] != req.get('formal_prompt_code'):
            issue('NOVEL_PROMPT_CODE_MISMATCH', str(rid), 'Legacy planned_code must match the reviewed formal prompt code')
        try:
            filename = planned_filename(req)
            key = filename.casefold()
            if key in filenames: issue('NOVEL_FILENAME_COLLISION', str(rid), 'Planned names cannot collide on Windows')
            else: filenames[key] = rid
        except ValueError as exc:
            if relevant is None or rid in relevant: issue('NOVEL_FILENAME_INVALID', str(rid), str(exc))
            continue
        if action != 'deliver' or (selected_ids is not None and rid not in selected_ids): continue
        for mid in req.get('resource_ids', []):
            item = items.get(mid, {})
            path = (item.get('file') or {}).get('path')
            if not isinstance(path, str) or PureWindowsPath(path).name != filename or item.get('version') != req.get('planned_version'):
                issue('NOVEL_FILENAME_MISMATCH', str(mid), 'Actual filename, extension and item version must match this requirement')


def validate_scene_times(project, resources, action, selected_ids, issue):
    """Shared default scene inventory; historical error codes remain compatible."""
    novel = project.get('settings', {}).get('novel_direct_profile') == '1'
    reqs = {r.get('id'): r for r in resources.get('requirements', []) if isinstance(r, dict)}
    all_reqs = reqs
    selected = set(reqs) if selected_ids is None else set(selected_ids)
    scene_ids = {rid for rid, req in reqs.items() if req.get('kind') == 'scene'}
    if not novel:
        # A local non-scene action must not acquire unrelated scene prerequisites.
        if selected_ids is not None and not selected.intersection(scene_ids):
            return
        if not scene_ids and not (isinstance(resources.get('asset_intake'), dict) and resources['asset_intake'].get('scene_occurrences')):
            return
    intake = resources.get('asset_intake', {})
    occurrences = intake.get('scene_occurrences') if isinstance(intake, dict) else None
    if not novel and selected_ids is not None:
        # Local scenes keep only their own records and same-entity/state peers.
        states = {(reqs[rid].get('entity_id'), reqs[rid].get('state_id')) for rid in selected & scene_ids}
        reqs = {rid: req for rid, req in reqs.items() if rid in selected or
                (req.get('kind') == 'scene' and (req.get('entity_id'), req.get('state_id')) in states)}
        occurrence_ids = {sid for req in reqs.values() if req.get('kind') == 'scene'
                          for sid in (req.get('scene_occurrence_ids') if isinstance(req.get('scene_occurrence_ids'), list) else []) if isinstance(sid, str)}
        if isinstance(occurrences, list):
            def alias_key(row):
                values = (row.get('alias_scope'), row.get('location_alias'))
                return tuple(x.strip().casefold() for x in values) if all(isinstance(x, str) and x.strip() for x in values) else None
            local_aliases = {alias_key(row): row.get('entity_id') for row in occurrences
                             if isinstance(row, dict) and row.get('id') in occurrence_ids and alias_key(row) is not None}
            for row in occurrences:
                if not isinstance(row, dict) or row.get('id') in occurrence_ids:
                    continue
                key = alias_key(row)
                if key in local_aliases and isinstance(row.get('entity_id'), str) and row['entity_id'].strip() and row['entity_id'] != local_aliases[key]:
                    issue('NOVEL_SCENE_ALIAS_COLLISION', str(row.get('id')), 'The same location alias cannot map to different entities')
            occurrences = [row for row in occurrences if isinstance(row, dict) and row.get('id') in occurrence_ids]
    if not isinstance(occurrences, list):
        issue('NOVEL_SCENES_REQUIRED', 'asset_intake.scene_occurrences', 'Declare the current source scene inventory, including an explicit empty list', not novel)
        occurrences = []
    scenes, aliases = {}, {}
    for row in occurrences:
        if not isinstance(row, dict) or not isinstance(row.get('id'), str) or not row['id'].strip() or row['id'] in scenes:
            issue('NOVEL_SCENE_ID', 'scene_occurrences', 'Unique scene occurrence ID required'); continue
        sid = row['id']; scenes[sid] = row
        entity, alias = row.get('entity_id'), row.get('location_alias')
        scope = row.get('alias_scope')
        if not all(isinstance(x, str) and x.strip() for x in (entity, alias, scope, row.get('source_id'), row.get('source_locator'))):
            issue('NOVEL_SCENE_SOURCE', sid, 'Entity, alias and actual source ID/locator required'); continue
        if row['source_id'] not in {x.get('id') for x in project.get('sources', []) if isinstance(x, dict)}:
            issue('NOVEL_SCENE_SOURCE', sid, 'Source ID must belong to project sources')
        key = (scope.strip().casefold(), alias.strip().casefold())
        if key in aliases and aliases[key] != entity:
            issue('NOVEL_SCENE_ALIAS_COLLISION', sid, 'The same location alias cannot map to different entities')
        aliases[key] = entity
        if row.get('time_of_day') not in ('day','night','dawn','dusk','unknown','not_applicable') or row.get('time_basis') not in ('explicit','inferred','unknown'):
            issue('NOVEL_SCENE_TIME', sid, 'Declare valid time and basis')
        elif (row['time_of_day'] == 'unknown') != (row['time_basis'] == 'unknown'):
            issue('NOVEL_SCENE_TIME', sid, 'Unknown time and unknown basis must agree')
        if row.get('time_basis') in ('explicit','inferred') and (not isinstance(row.get('time_evidence'), str) or not row['time_evidence'].strip()):
            issue('NOVEL_SCENE_TIME_EVIDENCE', sid, 'Record actual source or inference basis')
    mapped = {}
    scene_states = {}
    for rid, req in reqs.items():
        if req.get('kind') != 'scene': continue
        key = (req.get('entity_id'), req.get('state_id'))
        tod = req.get('time_of_day')
        if tod in ('day','night','dawn','dusk','not_applicable'):
            if key in scene_states and scene_states[key] != tod:
                issue('NOVEL_SCENE_STATE_TIME_COLLISION', str(rid), 'Different known times cannot use the same entity/state')
            scene_states[key] = tod
        ids = req.get('scene_occurrence_ids')
        if not isinstance(ids, list) or not ids or len(ids) != len(set(ids)):
            issue('NOVEL_SCENE_MAPPING', str(rid), 'Scene requirement must map its source occurrences', not novel); continue
        for sid in ids:
            if sid not in scenes:
                issue('NOVEL_SCENE_MAPPING', str(rid), 'Unknown occurrence: '+str(sid)); continue
            mapped.setdefault(sid, []).append(rid)
            row = scenes[sid]
            if req.get('entity_id') != row.get('entity_id') or req.get('time_of_day') != row.get('time_of_day') or row.get('source_id') not in req.get('source_ids', []):
                issue('NOVEL_SCENE_STATE_MISMATCH', str(rid), 'Occurrence entity, time and source must match the requirement')
    if selected_ids is None:
        for sid, row in scenes.items():
            if len(mapped.get(sid, [])) != 1:
                issue('NOVEL_SCENE_COVERAGE', sid, 'Each occurrence must map to exactly one existing scene requirement')
    else:
        selected_occurrences = {sid for rid in selected & scene_ids
                                for sid in (all_reqs[rid].get('scene_occurrence_ids') if isinstance(all_reqs[rid].get('scene_occurrence_ids'), list) else [])}
        for sid in selected_occurrences:
            count = sum(ids.count(sid) for req in all_reqs.values() if req.get('kind') == 'scene'
                        for ids in [req.get('scene_occurrence_ids')] if isinstance(ids, list))
            if count != 1:
                issue('NOVEL_SCENE_COVERAGE', str(sid), 'Each occurrence must map to exactly one existing scene requirement')
    if action != 'plan':
        for rid in selected & scene_ids:
            req = reqs[rid]
            if req.get('time_of_day') == 'unknown':
                ids = req.get('scene_occurrence_ids')
                text_only = (action == 'deliver' and req.get('disposition') == 'describe'
                             and req.get('resource_ids') == []
                             and isinstance(req.get('reason'), str) and req['reason'].strip()
                             and isinstance(ids, list) and bool(ids)
                             and all(sid in scenes and scenes[sid].get('time_of_day') == 'unknown'
                                     and scenes[sid].get('time_basis') == 'unknown'
                                     and isinstance(scenes[sid].get('time_evidence'), str)
                                     and scenes[sid]['time_evidence'].strip() for sid in ids))
                if not text_only:
                    issue('NOVEL_SCENE_TIME_PENDING', str(rid), 'Resolve the source time without guessing from filenames')


def validate_novel_direct(project, resources, action, selected_ids, issue, source):
    validate_compact_names(project, resources, action, selected_ids, issue)
    validate_scene_times(project, resources, action, selected_ids, issue)
    if project.get('settings', {}).get('novel_direct_profile') != '1':
        return
    reqs = {r.get('id'): r for r in resources.get('requirements', []) if isinstance(r, dict)}
    items = {i.get('id'): i for i in resources.get('items', []) if isinstance(i, dict)}
    selected = set(reqs) if selected_ids is None else set(selected_ids)
    for rid in selected & reqs.keys():
        req = reqs[rid]; kind = req.get('kind'); plan = req.get('plan', {})
        if not isinstance(plan, dict): plan = {}
        tier = req.get('role_tier')
        if kind == 'character':
            if tier not in ('lead','major_supporting','other'):
                issue('NOVEL_CHARACTER_TIER', str(rid), 'Declare lead, major_supporting or other')
            if tier in ('lead','major_supporting') and req.get('producer') != 'user':
                issue('NOVEL_USER_CHARACTER_OWNER', str(rid), 'Every lead and major-supporting state is user-produced')
        if req.get('disposition') != 'describe' and req.get('producer') not in ('user','system'):
            issue('NOVEL_PRODUCER_REQUIRED', str(rid), 'Declare user or system for every required image')
        if req.get('producer') == 'user' and action == 'pre_generate':
            issue('NOVEL_USER_GENERATION_FORBIDDEN', str(rid), 'Give feedback for user-produced assets; do not generate or edit')
        parent = req.get('parent_resource_id')
        if kind == 'scene' and req.get('disposition') == 'variant':
            input_ids = [x.get('resource_id') for x in plan.get('inputs', []) if isinstance(x, dict)]
            locks = plan.get('identity_lock_resource_ids', [])
            if not isinstance(parent, str) or parent not in input_ids or parent not in locks or parent not in items:
                issue('NOVEL_SCENE_PARENT_REQUIRED', str(rid), 'Variant parent must be the actual planned input and identity lock', True)
            else:
                base = items[parent]
                if base.get('entity_id') != req.get('entity_id') or base.get('kind') != 'scene' or base.get('reviews', {}).get('visual', {}).get('status') != 'pass':
                    issue('NOVEL_SCENE_PARENT_UNREVIEWED', str(rid), 'Same-entity parent must already have a real visual review', True)
                br = base.get('novel_direct_review', {})
                if not isinstance(br, dict): br = {}
                people = [br.get('author'), br.get('independent_reviewer')]
                if (br.get('status') != 'pass' or br.get('observed') is not True or not isinstance(br.get('observation'), str) or not br['observation'].strip()
                    or not all(isinstance(x, str) and x.strip() for x in people) or people[0].strip().casefold() == people[1].strip().casefold()
                    or br.get('file_sha256') != (base.get('file') or {}).get('sha256')):
                    issue('NOVEL_SCENE_PARENT_DECLARATION', str(rid), 'Parent must have bound author and independent visual review', True)
                elif action != 'plan':
                    source(br.get('evidence'), str(rid)+'.parent_review.evidence')
        if action == 'plan': continue
        if action == 'pre_generate':
            if project.get('settings', {}).get('review_policy', {}).get('mode') != 'two_reviewers':
                issue('NOVEL_INDEPENDENT_REVIEW_REQUIRED', str(rid), 'Author and independent reviewer must review the frozen plan')
            for inp in plan.get('inputs', []):
                item = items.get(inp.get('resource_id'), {}) if isinstance(inp, dict) else {}
                if item and item.get('reviews', {}).get('visual', {}).get('status') != 'pass':
                    issue('NOVEL_INPUT_VISUAL_REQUIRED', str(rid), 'Visual-review skip does not apply to this profile')
            continue
        for mid in req.get('resource_ids', []):
            item = items.get(mid, {}); prov = item.get('provenance', {})
            if not isinstance(prov, dict): prov = {}
            if req.get('producer') == 'user' and prov.get('operation') != 'import':
                issue('NOVEL_USER_ASSET_NOT_IMPORT', str(mid), 'User asset must be recorded as import; never system-regenerated')
            review = item.get('novel_direct_review', {})
            if not isinstance(review, dict): review = {}
            file = item.get('file') or {}
            reviewers = [review.get('author'), review.get('independent_reviewer')]
            if (item.get('reviews', {}).get('visual', {}).get('status') != 'pass' or review.get('status') != 'pass'
                or review.get('observed') is not True or not isinstance(review.get('observation'), str) or not review['observation'].strip()
                or not all(isinstance(x, str) and x.strip() for x in reviewers) or reviewers[0].strip().casefold() == reviewers[1].strip().casefold()
                or review.get('file_sha256') != file.get('sha256')):
                issue('NOVEL_VISUAL_REVIEW_REQUIRED', str(mid), 'Author and independent review declarations must bind current image bytes')
            else:
                source(review.get('evidence'), str(mid)+'.novel_direct_review.evidence')
            if kind == 'scene' and req.get('disposition') == 'variant':
                structure = item.get('structure_review', {})
                base = items.get(parent, {})
                if (not isinstance(structure, dict) or structure.get('status') != 'pass' or structure.get('observed') is not True
                    or structure.get('parent_sha256') != (base.get('file') or {}).get('sha256')
                    or structure.get('file_sha256') != file.get('sha256')
                    or not isinstance(structure.get('observation'), str) or not structure['observation'].strip()):
                    issue('NOVEL_SCENE_STRUCTURE_REVIEW', str(mid), 'Declare actual parent/variant comparison, current bytes and no structural drift')
                else:
                    source(structure.get('evidence'), str(mid)+'.structure_review.evidence')
