"""A variant: derive incoming states from the narrative predecessor, never a tail-frame selector.

Only reference identity/scope is resolved here. Geometry and source truth require review.
Callbacks avoid a parallel renderer or a second editable incoming-state field.
"""
import re
import reference_text
from reference_text import literal_parts
from workflow_contract import shot_context_ids, segment_resource_ids

STATE_MARKER = '人物起态由首镜衔接派生；本镜起始空间见站位，动作见画面。'
LEGACY_STATE_MARKERS = ('人物起态由首镜衔接派生；本段安排见逐镜站位。',)
TOKEN = re.compile('(?:' + reference_text.RESOURCE_CODE.pattern + '|' + reference_text.SHORT_CODE.pattern + ')')


class VisualReferenceError(ValueError):
    def __init__(self, code, where, name):
        super().__init__(code+': '+name)
        self.code,self.where,self.name=code,where,name


def global_character_references(value, character_codes):
    """Existing finite global-header rule; this does not infer staging from prose."""
    return sorted(set(reference_text.authored_resource_codes(value)) & set(character_codes))


def resource_reference_forms(names, item):
    entry = names.get(item.get('entity_id'), {})
    fallback = entry.get('name') or item.get('name') or item.get('entity_id')
    return reference_text.visual_reference_forms(entry, fallback)


def visual_reference_scope(names, items, seg, shot=None):
    """Exact serializable resolver inputs, shared with current review subjects."""
    ids=shot_context_ids(shot)+seg.get('context_resource_ids',[]) if shot is not None else segment_resource_ids(seg)
    aliases={};compounds=set();complete=set()
    resources=[];initial={};temporary=[]
    for rid in ids:
        item=items.get(rid,{})
        forms=resource_reference_forms(names,item)
        resources.append(dict(resource_id=rid, entity_id=item.get('entity_id'),
                              kind=item.get('kind'), code=item.get('code'), **forms))
        complete.update(forms['complete_visual_forms'])
        for form in forms['accepted_forms']:
            if item.get('code'):
                aliases.setdefault(form,set()).add(item['code'])
                if item.get('kind') in ('prop','scene') and re.search(r'[\u3400-\u9fff]',form) and form not in forms['complete_visual_forms']:
                    compounds.add(form)
    if shot is None and seg.get('shots'):
        for rid in shot_context_ids(seg['shots'][0])+seg.get('context_resource_ids',[]):
            item=items.get(rid,{})
            forms=resource_reference_forms(names,item)
            complete.update(forms['complete_visual_forms'])
            for form in forms['accepted_forms']:
                if item.get('code'):initial.setdefault(form,set()).add(item['code'])
        aliases.update(initial)
    for identity, alias in temporary_references(names, items, seg, shot).items():
        temporary.append(dict(entity_id=identity, code=alias,
                              **reference_text.visual_reference_forms(names[identity])))
        for form in reference_text.identity_forms(names[identity]):
            aliases.setdefault(form, set()).add(alias)
    return {'aliases': {name: sorted(codes) for name,codes in aliases.items()},
            'compound_names': sorted(compounds), 'complete_names': sorted(complete),
            'resource_forms': resources, 'header_initial': {name:sorted(codes) for name,codes in initial.items()},
            'temporary_forms': temporary}


def resolve_visual_text(value, names, items, seg, shot=None, *, field=None, where=None):
    """Same explicit identity scope for preparation and final visual directions."""
    scope=visual_reference_scope(names,items,seg,shot)
    if where is None:
        where=seg.get('id','')+(':header' if shot is None else '/shot%02d'%(next(i for i,s in enumerate(seg['shots'],1) if s is shot)))
    if field:where += ':' + field
    def fail(code,name):raise VisualReferenceError(code,where,name)
    return reference_text.resolve_parts(value,scope['aliases'],
        [name for entry in names.values() for name in reference_text.identity_forms(entry)],fail,
        scope['compound_names'],scope['complete_names'])


def constraint_scope_context(value, names, items, seg):
    """Project actual bindings beside authored constraints; never infer an actor."""
    scope = visual_reference_scope(names, items, seg)
    identities = sorted({row['entity_id'] for row in
        scope['resource_forms'] + scope['temporary_forms'] if row.get('entity_id')})
    try:
        prose = ' '.join(part for protected, part in literal_parts(value) if not protected)
    except reference_text.LiteralBoundaryError:
        prose = ''  # Ordinary resolver owns invalid literal boundaries.
    roles = {}
    for identity, entry in names.items():
        role = entry.get('source_role_zh')
        if isinstance(role, str) and role.strip() and re.search(reference_text.identity_pattern(role), prose):
            roles.setdefault(role, []).append(identity)
    return {'constraints': value, 'bound_entity_ids': identities,
            'resource_forms': scope['resource_forms'], 'temporary_forms': scope['temporary_forms'],
            'role_mentions': [{'text': role, 'possible_entity_ids': sorted(ids),
                'currently_bound_candidates': sorted(set(ids) & set(identities)),
                'identity_inferred': False} for role, ids in sorted(roles.items())],
            'quality_verified_by_tool': False,
            'note': '逐条核约束是否适用于当前范围；角色词可多义，出现/未出现均不自动判错或通过。'
                    '局部人物形象留其段首定义和当镜画面；不能为满足整场约束而在后段添加人物。'}


def predecessors(batch):
    result = {}
    prior, episode = None, None
    for seg in batch.get('segments', []):
        if seg.get('episode') != episode:
            first = seg.get('shots', [None])[0] if seg.get('shots') else None
            # Episode labels cannot erase an explicitly continued actual camera/state.
            expected = (prior[0]['id'] + '/shot%02d' % len(prior[0].get('shots', []))) if prior else None
            continues_actual_prior = (first is not None and prior is not None
                and first.get('photography', {}).get('relation') in ('cut', 'continue')
                and first.get('continuity', {}).get('from') == expected)
            if not continues_actual_prior:
                prior = None
        episode = seg.get('episode')
        for shot in seg.get('shots', []):
            result[id(shot)] = prior
            prior = (seg, shot)
    return result


def temporary_references(names, items, seg, shot=None):
    """Explicit visible/offscreen identities share definitions, never appearances."""
    result = {}
    shots = [shot] if shot is not None else seg.get('shots', [])
    for sh in shots:
        for entity in sh.get('visible_ids', []) + sh.get('visibility', {}).get('offscreen_ids', []):
            entry = names.get(entity, {})
            desc = entry.get('direct_description', '')
            has_image = any(items.get(r, {}).get('entity_id') == entity and
                            items.get(r, {}).get('kind') in ('character', 'animal')
                            for r in sh.get('resource_ids', []) + sh.get('context_resource_ids', []) + seg.get('context_resource_ids', []))
            if desc and not has_image:
                result[entity] = desc.split()[0]
    return result


def _alias(index):
    suffix = ''
    while True:
        index, rem = divmod(index, 26)
        suffix = chr(65 + rem) + suffix
        if not index:
            return 'image' + suffix
        index -= 1


def derive(names, resources, batch, seg, effective_items, visual_text, resource_ids, error, *, brief=False):
    """Return incoming text per shot plus context-only rows used by that text.

    Codes retain source resource state/version. Temporary aliases are re-scoped by
    stable entity, with fresh local aliases for historical people absent this segment.
    Context rows never modify visible_ids, offscreen_ids or appearances.
    """
    items = {r['id']: r for r in effective_items(resources) + resources.get('pending_images', [])}
    existing = set(resource_ids(seg))
    current_temp = temporary_references(names, items, seg)
    if len(set(current_temp.values())) != len(current_temp):
        raise error('TEMP_IDENTITY_ALIAS_AMBIGUOUS', seg.get('id', ''), 'Multiple current identities share a temporary code')
    occupied = {r.get('code') for r in items.values()} | set(current_temp.values())
    historical_aliases, rows, texts, origins = {}, {}, {}, {}
    previous = predecessors(batch)
    for shot in seg.get('shots', []):
        prior = previous.get(id(shot))
        if prior is None:
            state = seg.get('continuation', {}).get('state', '')
            if state == STATE_MARKER or state in LEGACY_STATE_MARKERS:
                raise error('A_OPENING_STATE_REQUIRED',seg.get('id',''),'Opening has no previous shot from which to derive a state')
            prefix = '开篇，无上一镜；本镜起态：'
            if brief:  # Only the current ten-column contract changes the exported opening.
                refs = set(shot.get('action_ids', []) + shot.get('source_context_ids', []))
                refs.update(part.get('unit_id') for part in shot.get('speech', []))
                for unit in batch.get('story_units', []):
                    if unit.get('id') not in refs:
                        continue
                    heading = ' '.join(str(unit.get(k) or '') for k in ('scene_heading', 'scene_heading_zh', 'scene_heading_en'))
                    if re.search(r'承接上集|接上集|续上集|[（(]\s*continued\s*[)）]', heading, flags=re.I):
                        prefix = '承接原剧本前场；本镜起态：'
                        break
            texts[id(shot)] = prefix + visual_text(state, names, resources, seg, shot, field='continuation.state')
            origins[id(shot)] = None
            continue
        src_seg, src_shot = prior
        raw = src_shot.get('continuity', {}).get('end_state', '')
        text = visual_text(raw, names, resources, src_seg, src_shot, field='continuity.end_state')
        # Identity scope is the source segment head; shot-level usage is checked separately.
        source_ids = set(resource_ids(src_seg))
        source_codes = {items[r]['code']: r for r in source_ids if r in items and items[r].get('kind') != 'audio'}
        # Segment-head definitions stay in scope after a cut/crop or adopted offscreen departure.
        # This resolves identity only; it does not make the person visible or present in the next segment.
        source_temp = temporary_references(names, items, src_seg)
        by_alias = {}
        for entity, alias in source_temp.items():
            if alias in by_alias and by_alias[alias] != entity:
                raise error('HANDOFF_SOURCE_ALIAS_AMBIGUOUS', seg.get('id', ''), alias)
            by_alias[alias] = entity

        def replace(match):
            token = match.group()
            if token in source_codes:
                rid = source_codes[token]
                if rid not in existing:
                    r = items[rid]
                    rows[('resource', rid)] = dict(r, resource_id=rid, reference_role='handoff',
                        name=names.get(r.get('entity_id'), {}).get('name') or r.get('name') or r.get('entity_id'),
                        status=r.get('selection', '待补，无文件'),
                        purpose='仅解释上镜末态，不表示本镜出镜；' + str(r.get('state_id') or ''))
                return token
            if token not in by_alias:
                raise error('HANDOFF_SOURCE_CODE_UNDEFINED', seg.get('id', ''), token)
            entity = by_alias[token]
            if entity in current_temp:
                return current_temp[entity]
            if entity not in historical_aliases:
                index = 0
                while _alias(index) in occupied:
                    index += 1
                alias = _alias(index)
                historical_aliases[entity] = alias
                occupied.add(alias)
                desc = names[entity]['direct_description']
                # Replace only the leading alias; prose remains the adopted description.
                desc = alias + desc[len(token):] if desc.startswith(token) else alias + ' ' + desc
                rows[('temporary', entity)] = {'code': alias, 'entity_id': entity,
                    'state_id': None, 'version': None, 'kind': 'character', 'resource_id': None,
                    'reference_role': 'handoff', 'name': names[entity]['name'],
                    'purpose': desc+'（仅解释上镜末态，不据此声明本镜在场或出镜）',
                    'file': None, 'status': '文字描述，无独立文件'}
            return historical_aliases[entity]

        pattern=re.compile(TOKEN.pattern+'|'+r'(?<![A-Za-z0-9_])(?:'+('|'.join(re.escape(x) for x in sorted(by_alias,key=len,reverse=True)) or r'(?!)')+r')(?![A-Za-z0-9_])')
        text = ''.join(part if protected else pattern.sub(replace, part)
                       for protected, part in literal_parts(text))
        mode = shot.get('continuity', {}).get('mode')
        if mode == 'scene_change':
            prefix = '换场前，' if brief else '换场前的上一镜末态（本镜按新场站位重建）：'
        elif mode == 'ellipsis':
            prefix = '省时前，' if brief else '省时前的上一镜末态（核对省去过程后仍然有效的状态）：'
        else:
            prefix = '' if brief else '上一镜末态：'
        texts[id(shot)] = prefix + text
        origins[id(shot)] = {'segment_id': src_seg.get('id'),
            'shot_index': next(i for i, s in enumerate(src_seg.get('shots', []), 1) if s is src_shot),
            'source_end_state': raw, 'source_codes': source_codes,
            'source_temporary_entities': source_temp}
    return {'texts': texts, 'rows': list(rows.values()), 'origins': origins}
