"""Review handoff derived from actual ten-column output. Status never supplies reviewer observations."""
from pathlib import Path
import hashlib
import copy
import json
import re
import batch_runtime
import column_contract
import remake_contract
import shot_design
import visual_rhythm

PROTOCOL = 'prompt-segment-review/1'
ROLES = ('author', 'main', 'partner')
ATTENTION_FIELDS = {
    'SHOT_ADAPTED_POV_REVIEW':('镜头','画面'), 'SHOT_SOURCE_POV_REVIEW':('镜头','画面'),
    'SHOT_FRAMING_FOCUS_COPY_REVIEW':('镜头',), 'SHOT_CAMERA_ANGLE_REPEAT_REVIEW':('镜头',),
    'SHOT_FOCUS_TARGET_REVIEW':('镜头','画面'), 'SHOT_OVER_SHOULDER_AXIS_REVIEW':('镜头','画面'), 'SHOT_MOVING_FRAME_COPIED_REVIEW':('运镜','镜头','画面'),
    'SHOT_VISIBLE_COUNT_REVIEW':('镜头','场景与站位','画面'),
    'SHOT_LOCATION_ASSET_REVIEW':('场景与站位','画面'), 'SHOT_LOCATION_CARRY_REVIEW':('衔接','场景与站位','画面'),
    'SHOT_COMBINED_LOCATION_BOUNDARY_REVIEW':('衔接','转场','场景与站位','画面'),
    'SHOT_LOCATION_BOUNDARY_REVIEW':('衔接','转场','场景与站位','画面'),
    'SHOT_VOCAL_SFX_SOURCE_REVIEW':('人声与动物声','音效'),
    'HANDOFF_INHERITED_CAMERA_NOTE_REVIEW':('衔接','镜头','画面'),
    'CUT_REVEAL_FACT_REVIEW':('转场','画面','镜头'), 'CUT_HARD_CARRY_FACT_REVIEW':('转场','画面','镜头','对白'),
    'CUT_PREFERRED_ENDPOINTS_REVIEW':('画面','镜头','运镜','场景与站位'),
    'SHOT_ACTION_VISIBILITY_REVIEW':('画面',), 'SHOT_ACTION_HANDOFF_REVIEW':('画面',),
    'SPEECH_QUIET_DELIVERY_REVIEW':('对白','source_voice'), 'SPEECH_ENDING_REVIEW':('对白','source_voice'),
    'SPEECH_SLICE_DIRECTION_REVIEW':('source_voice',),
    'SPEECH_REUSED_DIRECTION_REVIEW':('对白','旁白','source_voice')}
TWO_SHOT_EVIDENCE = {'CUT_REVEAL_FACT_REVIEW', 'CUT_HARD_CARRY_FACT_REVIEW', 'CUT_PREFERRED_ENDPOINTS_REVIEW',
                     'SHOT_LOCATION_BOUNDARY_REVIEW', 'SHOT_COMBINED_LOCATION_BOUNDARY_REVIEW',
                     'HANDOFF_INHERITED_CAMERA_NOTE_REVIEW', 'SHOT_ACTION_HANDOFF_REVIEW'}
VISUAL_COLUMNS = ('转场','镜头','运镜','场景与站位','画面')

SHOT_START = re.compile(r'(?m)^分镜(\d+) [^\n]+秒$')
INHERITED_CAMERA_NOTE = re.compile(
    r'(?:^|[，。；：、])\s*((?:当前|本镜)(?:只拍|仅拍|只见|仅见)|保持(?:机身|机位)|焦点(?:越过|移向))')


def _require(ok, code):
    if not ok:
        raise ValueError(code)


def source_ids(shot):
    return list(dict.fromkeys([*shot.get('action_ids', []), *shot.get('source_context_ids', []),
                              *(sp['unit_id'] for sp in shot.get('speech', []))]))


def split_shots(api, segment, text, *, legacy=False):
    starts = list(SHOT_START.finditer(text))
    _require(len(starts) == len(segment['shots']), 'REVIEW_RENDER_SHOT_COUNT:' + segment['id'])
    result = []
    columns = api.COLUMN_LABELS if legacy else api.TEN_COLUMNS
    for index, start in enumerate(starts):
        _require(int(start.group(1)) == index + 1, 'REVIEW_RENDER_SHOT_NUMBER:' + segment['id'])
        end = starts[index+1].start() if index+1 < len(starts) else len(text)
        body = text[start.end():end].split('\n\n', 1)[0].strip()
        fields = {}
        for line in body.splitlines():
            key, sep, value = line.partition('：')
            if sep and key in columns:
                _require(key not in fields, 'REVIEW_RENDER_DUPLICATE_COLUMN:' + key)
                fields[key] = value
            elif fields:
                fields[next(reversed(fields))] += '\n' + line
        valid = {'镜头','画面'} <= fields.keys() if legacy else tuple(fields) == api.TEN_COLUMNS
        _require(valid, 'REVIEW_RENDER_TEN_COLUMNS:' + segment['id'])
        result.append({'id':api.shot_key(segment,index), 'fields':fields})
    return result


def _library_issues(api, p, project, seg, units, names, items, source_targets):
    for i, shot in enumerate(seg['shots']):
        sid = api.shot_key(seg, i)
        for code, detail in shot_design.errors(shot, known_units=units, names=names, items=items,
                                              project=project, verified_transfer=sid in source_targets):
            yield dict(code=code, target=sid, detail=detail)
        graphic = column_contract.source_graphic(shot)
        photo = shot.get('photography')
        photo = photo if isinstance(photo, dict) else {}
        needs_source = shot.get('motion') == 'unknown' or any(photo.get(k) is None for k in ('body', 'optics', 'time_mode'))
        source_camera = needs_source and remake_contract.current_author_camera(project, shot, p.parent)
        camera = column_contract.camera_declaration_errors(shot, graphic=graphic,
                    source=shot.get('motion') == 'unknown' and source_camera,
                    wide=project.get('config', {}).get('wide_shot_contract') == 'ordinary-wide/1')
        if camera and not api.scoped_wide_member(project, shot, seg['episode'], p.parent, units=units):
            yield dict(code=camera[0], target=sid, detail='景别和运镜使用当前库已有选项。')
        for code in column_contract._motion_errors(shot, source=source_camera):
            yield dict(code=code, target=sid, detail='')
        for field in column_contract.NUMERIC_FIELDS:
            if field in photo and not (remake_contract.transfer(shot) and photo[field] is None) and not column_contract._positive(photo[field]):
                yield dict(code='COLUMN_CAMERA_NUMBER_INVALID', target=sid,
                           detail=field + ' must be finite, positive, non-boolean')


def _visual_code_issues(api, row, names, items, seg, shot):
    scope = api.visual_reference_scope(names, items, seg, shot)
    allowed = {item.get('code') for item in scope['resource_forms'] + scope['temporary_forms']
               if item.get('kind') != 'audio'}
    environment = shot.get('environment')
    # Incoming states have a separate prior-shot scope. The remaining visual directions use this shot's bindings.
    for column in VISUAL_COLUMNS:
        value = row['fields'][column]
        if column == '场景与站位' and isinstance(environment,dict) and environment.get('kind') in ('scene','embedded'):
            head, _, authored = value.partition('｜')
            if head == column_contract.scene_text(shot, items):
                value = authored  # The emitted environment label comes from its structured resource reference.
        codes = api.reference_text.authored_resource_codes(value)
        for unknown in sorted(set(codes) - allowed):
            yield dict(code='UNDECLARED_OR_WRONG_ROLE_CODE', detail=column + '：' + unknown)


_GENERATED_AUDIO_COLUMNS = ('人声与动物声', '音效', '旁白', '对白')

def _planned_voice_only_bridge(row, prior_row):
    """A transition cannot be executed as a generated sound bridge over two silent prompts."""
    if not prior_row:
        return False
    cut = row.get('transition_design') or {}
    if cut.get('kind') not in ('sound_bridge', 'l_cut', 'j_cut') and 'sound' not in (cut.get('basis') or []):
        return False
    pair = (prior_row, row)
    if any(shot['fields'].get(key, '').strip() not in ('', '无', '无。')
           for shot in pair for key in _GENERATED_AUDIO_COLUMNS):
        return False
    return any(part.get('route') == 'post_production'
               for shot in pair for part in shot.get('source_speech', []))


def packet_rows(api, p, project, resources, batch, compiled=None, segment=None, episode=None):
    project = dict(project, _path=str(p))
    names = api.load(api.resolve(project['sources']['names'],p.parent))
    units = {u['id']:u for u in batch['story_units']}
    items = api.planning_items(resources)[0]
    voice_codes = {r['id']:r.get('code') for r in resources.get('voice_routes', [])}
    segments = [s for s in batch.get('segments', []) if s.get('shots')]
    wanted = {i for i,seg in enumerate(segments) if (not segment or seg['id']==segment)
              and (not episode or api.ep(seg['episode'])==api.ep(episode))}
    window = wanted | {j for i in wanted for j in (i-1,i+1) if 0<=j<len(segments)}
    wanted_ids = {segments[i]['id'] for i in wanted}
    rhythm_errors = {sid:[] for sid in wanted_ids}
    def rhythm_issue(code, target, detail=''):
        if code=='VISUAL_RHYTHM_PROFILE_UNKNOWN':
            for sid in wanted_ids:
                rhythm_errors[sid].append(dict(code=code, target=sid, detail=target))
        else:
            sid = target if target in wanted_ids else target.rsplit('/shot', 1)[0]
            rhythm_errors[sid].append(dict(code=code, target=target, detail=detail))
    source_targets = remake_contract.verified_source_timing(project,batch,p.parent)['targets']
    preferred = visual_rhythm.preferred_transition_counts(project,batch,source_targets,segment_ids=wanted_ids)
    rhythm = visual_rhythm.declared(project,batch,p.parent,rhythm_issue,
                                    verified_targets=source_targets,segment_ids=wanted_ids)
    adopted_sources = {name:project['sources'][name]['sha256'] for name in ('script','names')}
    packets = {}
    previous = None
    previous_shot = None
    for index,seg in enumerate(segments):
        if index not in window:
            previous = None
            previous_shot = seg['shots'][-1]
            continue
        sid = seg['id']
        _require(('segment', sid) not in packets, 'REVIEW_DUPLICATE_SEGMENT:' + sid)
        copy_errors = list(_library_issues(api,p,project,seg,units,names,items,source_targets))
        text, shots = '', []
        if not copy_errors:
            try:
                text = compiled.get(sid) if compiled is not None else None
                if text is None:
                    text = api.render_segment(project, resources, batch, seg)
                shots = split_shots(api, seg, text)
            except (api.VisualReferenceError, api.SentenceProjectionError) as exc:
                copy_errors.append(dict(code=exc.code, target=exc.where, detail=str(exc)))
            except ValueError as exc:
                copy_errors.append(dict(code='REVIEW_COPY_NOT_RENDERABLE', target=sid, detail=str(exc)))
        refs = {uid for shot in seg['shots'] for uid in source_ids(shot)}
        incoming_copy = previous['shots'][-1] if previous and previous['shots'] else None
        for row, shot in zip(shots, seg['shots']):
            ids = source_ids(shot)
            row['source_ids'] = ids
            row['assets'] = api.shot_bindings(resources, names, shot)
            row['transition_design'] = copy.deepcopy((shot.get('shot_design') or {}).get('transition'))
            row['continuity_mode'] = shot.get('continuity', {}).get('mode')
            row['source_speech'] = []
            for part in shot.get('speech',[]):
                unit=units[part['unit_id']]
                post=api.dialogue_only(project) and unit['type'] in ('vo','os')
                row['source_speech'].append(dict(part,source_text=unit['text'][part['start']:part['end']],
                    source_type=unit['type'],speakers=unit.get('speakers') or [unit.get('speaker')],
                    route='post_production' if post else 'generated_in_shot'))
            row['source_voice'] = '\n'.join(part['source_text'] for part in row['source_speech'])
            findings = shot_design.creative_checks(shot, previous=previous_shot, names=names, items=items,
                                                  known_units=units)
            row['errors'] = [{'code':key,'detail':msg} for key,msg in findings['errors']]
            row['errors'].extend(_visual_code_issues(api,row,names,items,seg,shot))
            for part in shot.get('speech', []):
                performance = part.get('performance','')
                if not isinstance(performance, str):
                    continue
                allowed = {voice_codes.get(vid) for vid in api.voice_ids(part)}
                try:
                    stated = {code for literal, phrase in api.reference_text.literal_parts(performance)
                              if not literal for code in api.CODE.findall(phrase)}
                except api.reference_text.LiteralBoundaryError:
                    row['errors'].append(dict(code='VISUAL_LITERAL_BOUNDARY_REQUIRED', detail='表演指令'))
                    continue
                for code in sorted(stated-allowed):
                    row['errors'].append(dict(code='UNDECLARED_OR_WRONG_ROLE_CODE', detail='表演指令：'+code))
            row['attention'] = [{'code':key,'detail':msg} for key,msg in findings['review']]
            if not column_contract.source_graphic(shot) and row['id'] not in source_targets:
                row['attention'].append(dict(code='SHOT_ACTION_VISIBILITY_REVIEW',
                    detail='同条意见引本镜「镜头」和「画面」，指出取景能看清的关键动作阶段、反应或状态。核大小、遮挡和动作余量。'))
                if incoming_copy and 'action' in (row['transition_design'] or {}).get('basis', []):
                    row['attention'].append(dict(code='SHOT_ACTION_HANDOFF_REVIEW',
                        detail='引前镜「画面」中的末态及本镜「画面」中的开幅动作，说明同一动作怎样接上，关键细节两端是否可见。'))
            if sid in preferred and row['id'] in preferred[sid]['preferred_targets']:
                row['attention'].append(dict(code='CUT_PREFERRED_ENDPOINTS_REVIEW',
                    detail='从前镜末幅和本镜开幅各指认实际可见的依据，说明遮挡、图形呼应或轮廓揭开怎样成立。'))
            incoming = shot.get('continuity', {})
            if previous_shot and incoming.get('from'):
                prior_end = previous_shot.get('continuity', {}).get('end_state') or ''
                camera_notes = {m.group(1) for m in INHERITED_CAMERA_NOTE.finditer(prior_end)}
                copied = next((m.group(1) for m in INHERITED_CAMERA_NOTE.finditer(row['fields']['衔接'])
                               if m.group(1) in camera_notes), None)
                if copied:
                    row['attention'].append(dict(code='HANDOFF_INHERITED_CAMERA_NOTE_REVIEW',
                        detail=f'上一镜的「{copied}」进入了本镜衔接。核前镜实际末幅和本镜开幅，确认摄影说明的归属。'))
            if api.dialogue_only(project) and _planned_voice_only_bridge(row, incoming_copy):
                row['errors'].append(dict(code='CUT_POST_VOICE_ONLY_BRIDGE',
                    detail='前后实际十栏没有生成声音，只有另配的旁白或内心声。请按画面两端重新选接法，保留原词后配。'))
            previous_shot = shot
            incoming_copy = row
        previous_shot = seg['shots'][-1]
        packet = {'project_id':project['project_id'], 'scope':'segment','id':sid,'episode':seg['episode'],
                  'copy_text':text if shots else '', 'shots':shots,
                  'adopted_source_sha256':adopted_sources, 'source_units':[u for k,u in units.items() if k in refs],
                  'previous':{k:v for k,v in previous['shots'][-1].items() if k not in ('attention','errors')}
                  if previous and previous['shots'] else None,'next':None}
        if rhythm_errors.get(sid):
            packet['rhythm_errors'] = rhythm_errors[sid]
        fixed_targets = rhythm.get(sid, {}).get('fixed_review_targets')
        if fixed_targets:
            packet['fixed_camera_review'] = {
                'targets': fixed_targets,
                'review_prompt': '逐组给出不同的具体用途，引用各镜「镜头」「画面」并在理由内点出可见的动作、反应或证据。'}
        if sid in preferred:
            packet['preferred_transitions'] = dict(preferred[sid], review_prompt=
                '回看本段已有的实体遮挡、图形呼应和移动轮廓，优先考虑成立的接点；本段不设最低次数。')
        if not shots:
            packet['candidate_sha256'] = api.object_hash(seg)
        if previous and not previous['shots']:
            copy_errors.append(dict(code='REVIEW_PREVIOUS_COPY_UNAVAILABLE', target=api.shot_key(seg,0),
                                    detail=previous['id']))
        if copy_errors:
            packet['copy_errors'] = copy_errors
        if previous:
            previous['next'] = shots[0] if shots else None
        previous = packet
        packets['segment',sid] = packet
    # The incoming boundary belongs to this segment. A future opening is reviewed with its own segment and episode.
    # Project/template compatibility changes are enforced again by the existing policy-bound ledger.
    packets = {('segment',segments[i]['id']):packets['segment',segments[i]['id']] for i in sorted(wanted)}
    for packet in packets.values():
        # The count is derived from reviewed shots; only new required shot evidence invalidates a segment.
        packet['subject_sha256'] = api.object_hash({k:v for k,v in packet.items()
                                                   if k not in ('next','preferred_transitions')})
    if segment:
        return packets
    adopted = api.normalize_script(api.load(api.resolve(project['sources']['script'],p.parent)),names,
                                   api.fixed_export.enabled(project),language=api.production_language(project))
    for eid in dict.fromkeys(row['episode'] for row in packets.values()):
        rows = [packet for (scope,_), packet in packets.items() if scope=='segment' and packet['episode']==eid]
        required = {u['id']:u for u in adopted if api.ep(u['episode'])==api.ep(eid)}
        actual = [shot for seg in segments if seg['episode']==eid for shot in seg['shots']]
        actions = {uid for shot in actual for uid in shot.get('action_ids',[])}
        cursors = {}
        continuous = True
        for shot in actual:
            for part in shot.get('speech',[]):
                uid = part['unit_id']
                if part.get('start')!=cursors.get(uid,0) or type(part.get('end'))!=int or part['end']<=part['start']:
                    continuous = False
                cursors[uid] = part.get('end')
        complete = bool(required) and continuous and all(
            uid in actions if unit['type']=='action' else cursors.get(uid)==len(unit['text'])
            for uid,unit in required.items())
        packet = {'project_id':project['project_id'],'scope':'episode','id':eid,'episode':eid,
                  'coverage':'full_episode' if complete else 'task_segments_only',
                  'segment_ids':[r['id'] for r in rows],
                  'segments':[dict(id=r['id'],subject_sha256=r['subject_sha256'],copy_text=r['copy_text'],
                                   source_speech=[{'id':shot['id'],'source_speech':shot['source_speech']}
                                                  for shot in r['shots'] if shot['source_speech']]) for r in rows]}
        eligible = sum(r['preferred_transitions']['eligible_count'] for r in rows)
        selected = sum(r['preferred_transitions']['preferred_count'] for r in rows)
        minimum = (eligible + 3) // 4
        ratio_status = ('partial_episode' if not complete else 'not_applicable' if not eligible
                        else 'below_minimum' if selected * 4 < eligible else 'meets_minimum')
        packet['preferred_transitions'] = dict(eligible_count=eligible, preferred_count=selected,
                                               minimum_count=minimum, status=ratio_status)
        if ratio_status == 'below_minimum':
            packet['rhythm_errors'] = [dict(code='PREFERRED_TRANSITION_EPISODE_RATIO_LOW', target=eid,
                detail=f'常用转场 {selected}/{eligible}，本集须至少 {minimum} 处。回看各段已有可用的两端。')]
        packet['subject_sha256'] = api.object_hash({k:v for k,v in packet.items() if k!='preferred_transitions'})
        packets['episode',eid] = packet
    return packets


def receipt_dir(api, p, packet):
    # No untrusted project/segment labels become filesystem paths.
    key = api.object_hash([packet['scope'], packet['id'], packet['subject_sha256']])
    return p.parent / 'work' / 'segment-review' / key


def validate_receipt(api, receipt, packet):
    for key in ('project_id','id','scope','subject_sha256'):
        _require(receipt.get(key) == packet[key], 'REVIEW_WRONG_SUBJECT:' + key)
    _require(receipt.get('protocol')==PROTOCOL and receipt.get('role') in ROLES, 'REVIEW_RECEIPT_IDENTITY')
    _require(isinstance(receipt.get('reviewer'),str) and receipt['reviewer'].strip(), 'REVIEW_REVIEWER_REQUIRED')
    _require(receipt.get('status') in ('pass','fail') and not api.generic_review_reason(receipt.get('observation')),
             'REVIEW_OBSERVATION_REQUIRED')
    passed = receipt['status']=='pass'
    is_segment = packet['scope']=='segment'
    if is_segment and not packet['shots']:
        raise ValueError('REVIEW_COPY_UNAVAILABLE:' + packet['id'])
    if passed and is_segment and packet.get('copy_errors'):
        raise ValueError('REVIEW_SEGMENT_COPY_CONFLICT:' + packet['copy_errors'][0]['code'] + ':' + packet['id'])
    if passed and is_segment and packet.get('rhythm_errors'):
        problem = packet['rhythm_errors'][0]
        raise ValueError('REVIEW_SEGMENT_RHYTHM_CONFLICT:' + problem['code'] + ':' + problem['target'])
    if passed and not is_segment and packet.get('rhythm_errors'):
        raise ValueError(packet['rhythm_errors'][0]['code'] + ':' + packet['id'])
    targets = {r['id']:r for r in packet['shots' if is_segment else 'segments']}
    rows = receipt.get('findings')
    _require(isinstance(rows,list) and rows,'REVIEW_TARGET_FINDINGS_REQUIRED')
    covered, acknowledged, observations = {}, set(), set()
    for finding in rows:
        obs = finding.get('observation')
        _require(not api.generic_review_reason(obs) and obs.strip() not in observations, 'REVIEW_TARGET_OBSERVATION_REQUIRED')
        observations.add(obs.strip())
        anchors = finding.get('anchors')
        _require(isinstance(anchors,list) and anchors,'REVIEW_TARGET_ANCHORS_REQUIRED')
        ids={a.get('id') for a in anchors}
        if len(ids)>1:
            common=finding.get('shared_quote')
            _require(isinstance(common,str) and len(common.strip())>=2 and common in obs and
                     all(any(common in str(a.get('quote','')) for a in anchors if a.get('id')==target) for target in ids),
                     'REVIEW_GROUP_SHARED_FACT_REQUIRED')
        for anchor in anchors:
            target = anchor.get('id')
            _require(target in targets, 'REVIEW_UNKNOWN_TARGET:' + str(target))
            row = targets[target]
            column = anchor.get('field')
            value = row['fields'].get(column) if is_segment else row['copy_text'] if column=='copy_text' else None
            if is_segment and column=='source_voice':
                value=row.get('source_voice')
            quote = anchor.get('quote')
            _require(isinstance(quote,str) and quote.strip() and isinstance(value,str) and quote in value,
                     'REVIEW_QUOTE_MISMATCH:' + str(target) + ':' + str(column))
            _require(quote.strip() not in ('无','无。','：'), 'REVIEW_SUBSTANTIVE_ANCHOR_REQUIRED:' + target)
            covered.setdefault(target,set()).add(column)
            for code in anchor.get('attention', []):
                _require(is_segment and code in [r['code'] for r in row['attention']], 'REVIEW_UNKNOWN_ATTENTION')
                if passed and code in ATTENTION_FIELDS:
                    _require(column in ATTENTION_FIELDS[code],'REVIEW_ATTENTION_WRONG_FIELD:'+target+':'+code)
                    if code == 'SHOT_ACTION_VISIBILITY_REVIEW':
                        _require(any(a.get('id') == target and a.get('field') == '镜头' for a in anchors),
                                 'REVIEW_ACTION_FRAMING_REQUIRED:' + target)
                    if code=='CUT_REVEAL_FACT_REVIEW':
                        _require(not visual_rhythm._missing_reveal(obs),'REVIEW_REVEAL_FACT_REQUIRED:'+target)
                    if code in TWO_SHOT_EVIDENCE:
                        position=packet['shots'].index(row)
                        prior=packet['shots'][position-1] if position else packet.get('previous')
                        if prior:
                            earlier=anchor.get('previous_quote')
                            _require(isinstance(earlier,str) and len(earlier.strip())>=2
                                and earlier.strip()!='无。'
                                and any(earlier in prior['fields'].get(f,'') for f in ATTENTION_FIELDS[code]),
                                'REVIEW_PREVIOUS_QUOTE_REQUIRED:'+target)
                acknowledged.add((target,code))
    if passed:
        _require(covered.keys()==targets.keys(), 'REVIEW_TARGET_COVERAGE_REQUIRED:' + ','.join(sorted(targets.keys()-covered.keys())))
        if is_segment:
            for key, row in targets.items():
                _require(not row['errors'], 'REVIEW_CREATIVE_CONFLICT:' + key)
                for code in (r['code'] for r in row['attention']):
                    _require((key,code) in acknowledged, 'REVIEW_ATTENTION_UNRESOLVED:' + key + ':' + code)
                _require(covered[key] & {'转场','镜头','运镜','画面','场景与站位','衔接'},
                         'REVIEW_VISUAL_OBSERVATION_REQUIRED:' + key)
                if any(part.get('route')=='post_production' for part in row.get('source_speech',[])):
                    _require('source_voice' in covered[key],'REVIEW_POST_VOICE_OBSERVATION_REQUIRED:' + key)
                if row['fields']['对白']!='无' or row['fields']['旁白']!='无':
                    _require(covered[key] & {'对白','旁白'},'REVIEW_SPEECH_OBSERVATION_REQUIRED:' + key)
    return receipt


def summary(api,p,packet,checked):
    directory = receipt_dir(api,p,packet)
    states, identities = {}, set()
    for role in ROLES:
        path = directory / (role + '.json')
        if path.is_file():
            raw = path.read_bytes()
            receipt = json.loads(raw.decode('utf-8-sig'))
            validate_receipt(api,receipt,packet)
            _require(receipt['role']==role and receipt['reviewer'].strip().casefold() not in identities,'REVIEW_DISTINCT_REVIEWERS_REQUIRED')
            identities.add(receipt['reviewer'].strip().casefold())
            states[role] = receipt['status']
            checked.append({'path':str(path),'sha256':hashlib.sha256(raw).hexdigest()})
    missing = [role for role in ROLES if role not in states]
    status = 'changes_requested' if 'fail' in states.values() else 'pending' if missing else 'reviewed'
    return {**{k:packet[k] for k in ('id','episode','subject_sha256')}, 'missing_roles':missing,'status':status,
            **({k:packet[k] for k in ('coverage','segment_ids')} if packet['scope']=='episode' else {})}


def authored_subject(api, shot):
    # These author decisions are preserved verbatim by native compose, in source order.
    keys = ('duration','purpose','size','shot_design','visible_ids','speech','action_ids','source_context_ids','state_usage')
    _require(all(key in shot for key in ('duration','purpose','size','picture')), 'CREATIVE_AUTHOR_SHOT_MISSING')
    _require(isinstance(shot.get('shot_design'), dict) or shot.get('remake_binding')
             or api.column_contract.source_graphic(shot),'CREATIVE_AUTHOR_SHOT_MISSING')
    return api.object_hash({key:shot.get(key, [] if key in ('speech','action_ids') else None) for key in keys})


def root_authorship(api,plan,units):
    from first_draft import _prepare_event_sources
    result = []
    for scene in plan['scenes']:
        _require(scene.get('episode') and scene.get('source_ids') and scene.get('events'),'CREATIVE_AUTHOR_SCENE_MISSING')
        for event in scene['events']:
            _require(event.get('unit_ids') and event.get('shots'),'CREATIVE_AUTHOR_EVENT_MISSING')
            for shot in event['shots']:
                _prepare_event_sources(shot,scene,event,units)
                result.append(authored_subject(api,dict(shot,environment=scene.get('environment',{}))))
    return result


def current_authorship(api,batch):
    return [authored_subject(api,shot) for seg in batch['segments'] for shot in seg['shots']]


def emitted_subject(api,batch):
    # External ledgers and reviewer sign-offs may change independently from the created content.
    rows=[]
    for seg in batch['segments']:
        for shot in seg['shots']:
            item=copy.deepcopy(shot)
            for key in ('visible_cut_review','resource_ids','source_fact_id'):
                item.pop(key,None)  # Actual later bindings are independently part of the segment review subject.
            if isinstance(item.get('photography'),dict):
                item['photography'].pop('design_review',None)
            rows.append(item)
    return api.object_hash(rows)


def make_origin(api,plan_path,root,plan,batch):
    source=dict(api.ref(plan_path,root),input_sha256=plan['input_sha256'])
    source['emitted_sha256']=emitted_subject(api,batch)
    source['emission_sha256']=api.object_hash([source['sha256'],source['emitted_sha256']])
    cursor=0
    ranges={}
    for seg in batch['segments']:
        emitted=emitted_subject(api,{'segments':[seg]})
        row=dict(id=seg['id'],episode=seg['episode'],start=cursor,count=len(seg['shots']),emitted_sha256=emitted)
        row['selection_sha256']=api.object_hash([source['sha256'],row])
        ranges[seg['id']]=row
        cursor+=len(seg['shots'])
    source['segment_ranges']=ranges
    return source


def group_segments(group,batch):
    if 'segment_ids' in group:
        return [s for s in batch['segments'] if s['id'] in group['segment_ids']]
    return [s for s in batch['segments'] if s['episode'] in group['episodes']]


def selection_origin(api,source,seg):
    row=(source.get('segment_ranges') or {}).get(seg['id'])
    _require(isinstance(row,dict) and row.get('episode')==seg['episode'],'CREATIVE_AUTHOR_SEGMENT_RANGE_REQUIRED')
    result={k:v for k,v in source.items() if k not in ('changes','segment_ranges','emission_sha256','emitted_sha256')}
    result['selection']=row
    return result


def record_patch(api,project,before,after,patch_file,root):
    if not shot_design.enabled(project):
        return
    if before.get('construction_sources'):
        origins=copy.deepcopy(before['construction_sources'])
        for group in origins:
            subset=lambda b: dict(b,segments=group_segments(group,b))
            a,z=subset(before),subset(after)
            a['construction_source']=group['source']; a.pop('construction_sources',None)
            z.pop('construction_sources',None)
            z['construction_source']=group['source']
            record_patch(api,project,a,z,patch_file,root)
            group['source']=z.get('construction_source',group['source'])
        after['construction_sources']=origins
        return
    if not isinstance(before.get('construction_source'),dict):
        return
    first,last=emitted_subject(api,before),emitted_subject(api,after)
    if first!=last:
        source=copy.deepcopy(before['construction_source'])
        source.setdefault('changes',[]).append({'input':api.ref(patch_file,root),'before':first,'after':last,
            'author_before':api.object_hash(current_authorship(api,before)),
            'author_after':api.object_hash(current_authorship(api,after))})
        after['construction_source']=source


def construction_errors(api,p,project,batch,checked):
    if batch.get('construction_contract') not in api.CONSTRUCTION_CONTRACTS:
        return ['CREATIVE_CONSTRUCTION_CONTRACT_REQUIRED']
    if batch.get('construction_sources'):
        covered=set()
        errors=[]
        for group in batch['construction_sources']:
            segments=group_segments(group,batch)
            ids={seg['id'] for seg in segments}
            if (not ids or covered & ids or ('segment_ids' in group and ids!=set(group['segment_ids']))
                    or ('episodes' in group and {s['episode'] for s in segments}!=set(group['episodes']))):
                return ['CREATIVE_AUTHOR_SCOPE_MISMATCH']
            covered.update(ids)
            child=dict(batch,construction_source=group.get('source'),segments=segments)
            child.pop('construction_sources')
            errors.extend(construction_errors(api,p,project,child,checked))
        if covered!={s['id'] for s in batch['segments'] if s.get('shots')}:
            return ['CREATIVE_AUTHOR_SCOPE_MISMATCH']
        return list(dict.fromkeys(errors))
    source = batch.get('construction_source')
    if not isinstance(source,dict) or not isinstance(source.get('path'),str):
        return ['CREATIVE_AUTHOR_PLAN_REQUIRED']
    path = api.resolve(source,p.parent)
    if not path.is_file() or not api.sha_equal(api.digest(path),source.get('sha256')):
        return ['CREATIVE_AUTHOR_PLAN_MISSING_OR_CHANGED']
    plan = api.load(path)
    if (plan.get('project_id')!=project['project_id'] or plan.get('construction_contract')!=batch['construction_contract']
            or not plan.get('scenes') or plan.get('input_sha256')!=source.get('input_sha256')):
        return ['CREATIVE_AUTHOR_PLAN_MISMATCH']
    checked.append({'path':str(path),'sha256':source['sha256']})
    try:
        authored=root_authorship(api,plan,{u['id']:u for u in batch['story_units']})
        if not authored:
            return ['CREATIVE_AUTHOR_PLAN_MISMATCH']
        selection=source.get('selection')
        if selection:
            scoped={k:v for k,v in selection.items() if k!='selection_sha256'}
            if (len(batch['segments'])!=1 or scoped['id']!=batch['segments'][0]['id']
                    or scoped['episode']!=batch['segments'][0]['episode']
                    or type(scoped['start'])!=int or type(scoped['count'])!=int
                    or not 0<=scoped['start']<scoped['start']+scoped['count']<=len(authored)
                    or selection['selection_sha256']!=api.object_hash([source['sha256'],scoped])):
                return ['CREATIVE_AUTHOR_SCOPE_MISMATCH']
            authored=authored[scoped['start']:scoped['start']+scoped['count']]
            emitted=scoped['emitted_sha256']
        else:
            emitted=source.get('emitted_sha256')
            if not emitted or source.get('emission_sha256')!=api.object_hash([source['sha256'],emitted]):
                return ['CREATIVE_AUTHOR_EMISSION_REQUIRED']
        original=api.object_hash(authored)
        for change in source.get('changes',[]):
            patch=change['input']; patch_path=api.resolve(patch,p.parent)
            if (change['before']!=emitted or change['author_before']!=original or not patch_path.is_file()
                    or not api.sha_equal(api.digest(patch_path),patch['sha256'])):
                return ['CREATIVE_AUTHOR_PATCH_STALE']
            checked.append({'path':str(patch_path),'sha256':patch['sha256']})
            original,emitted=change['author_after'],change['after']
        if original!=api.object_hash(current_authorship(api,batch)) or emitted!=emitted_subject(api,batch):
            return ['CREATIVE_AUTHOR_SHOTS_MISMATCH']
    except (KeyError,TypeError,ValueError):
        return ['CREATIVE_AUTHOR_PLAN_MISMATCH']
    return []


def queue(api,project_path,segment=None,episode=None,*,loaded=None,compiled=None):
    p,project,rp,resources,bp,batch = loaded or api.read_task(project_path)
    checked=[]
    review={'protocol':PROTOCOL,'status':'not_applicable','segments':[],'episodes':[],'errors':[]}
    output={'status':'REVIEW_QUEUE_CURRENT','creative_review':review,'checked_inputs':checked}
    if not shot_design.enabled(project):
        return output
    for name in ('script','names'):
        ref=project['sources'][name]
        source_path=api.resolve(ref,p.parent)
        expected={'path':str(source_path),'sha256':ref['sha256']}
        _require(api._checked_current([expected]),'REVIEW_ADOPTED_SOURCE_STALE:' + name)
        checked.append(expected)
    packets=packet_rows(api,p,project,resources,batch,compiled,segment,episode)
    review['scope'] = 'selected_segment' if segment else 'selected_episode' if episode else 'project'
    review['errors']=construction_errors(api,p,project,batch,checked)
    by_id={}
    for (scope,key),packet in packets.items():
        row=summary(api,p,packet,checked)
        if scope=='segment':
            issues=packet.get('rhythm_errors', []) + packet.get('copy_errors', [])
            issues.extend({'target':s['id'],**e} for s in packet['shots'] for e in s['errors'])
            if issues:
                row.update(status='changes_requested',errors=issues)
            by_id[key]=row
        elif packet.get('rhythm_errors'):
            row.update(status='changes_requested', errors=packet['rhythm_errors'])
        elif any(by_id[sid]['status']!='reviewed' for sid in packet['segment_ids']):
            row['status']='waiting_segments'
        row['preferred_transitions'] = packet['preferred_transitions']
        review['segments' if scope=='segment' else 'episodes'].append(row)
    allrows=review['segments']+review['episodes']
    if review['errors'] or any(r['status']=='changes_requested' for r in allrows):
        review['status']='changes_requested'
    else:
        review['status']='reviewed' if allrows and all(r['status']=='reviewed' for r in allrows) else 'pending'
    if segment or episode:
        key=('segment',segment) if segment else ('episode',api.ep(episode))
        _require(key in packets,'REVIEW_TARGET_UNKNOWN:' + str(key))
        output['packet']=packets[key]
    return output


def submit(api,project_path,receipt):
    """An individual role can amend its own receipt explicitly; interrupted identical retries succeed."""
    p=Path(project_path).resolve()
    _require(receipt.get('scope') in ('segment','episode'),'REVIEW_SCOPE_REQUIRED')
    expected={name:api.digest(p.parent/name) for name in ('project.json','resources.json','batch.json')}
    result=queue(api,p,**{receipt['scope']:receipt['id']})
    packet=result['packet']
    validate_receipt(api,receipt,packet)
    if receipt['scope']=='episode' and receipt['status']=='pass':
        selected=[r for r in result['creative_review']['segments'] if r['id'] in packet['segment_ids']]
        _require(all(row['status']=='reviewed' for row in selected),'REVIEW_EPISODE_SEGMENTS_PENDING')
    directory=receipt_dir(api,p,packet)
    with batch_runtime.task_lock(p.parent):
        batch_runtime.recover_task(api,p.parent)
        _require(all(api.digest(p.parent/n)==v for n,v in expected.items()),'REVIEW_INPUT_CHANGED')
        _require(api._checked_current(result['checked_inputs']),'REVIEW_CONCURRENT_CHANGE')
        path=directory/(receipt['role']+'.json')
        if path.is_file():
            old=api.load(path)
            if old==receipt:
                return {'status':'REVIEW_RECEIPT_CURRENT','file':str(path)}
            _require(old['reviewer']==receipt['reviewer'] and api.sha_equal(api.digest(path),receipt.get('supersedes_sha256')),
                     'REVIEW_RECEIPT_CONFLICT')
            backup=directory/(receipt['role']+'-'+api.digest(path)+'.json')
            if not backup.exists():
                api.write(backup,old,fresh=True)
        for role in ROLES:
            other=directory/(role+'.json')
            if role!=receipt['role'] and other.is_file():
                _require(api.load(other)['reviewer'].strip().casefold()!=receipt['reviewer'].strip().casefold(),'REVIEW_DISTINCT_REVIEWERS_REQUIRED')
        api.write(path,receipt)
    return {'status':'REVIEW_RECEIPT_SAVED','scope':packet['scope'],'id':packet['id'],'file':str(path),
            'quality_verified_by_tool':False}




def affected_queue(api,p,project,batch,ids):
    if not shot_design.enabled(project):
        return {}
    segs=batch.get('segments',[])
    direct=set(ids)
    selected={s['id'] for i,s in enumerate(segs) if s['id'] in direct or (i and segs[i-1]['id'] in direct)}
    rows=[]
    for sid in (s['id'] for s in segs if s['id'] in selected):
        try:
            row=queue(api,p,segment=sid)['creative_review']['segments'][0]
        except (ValueError,KeyError,IndexError,TypeError,OSError) as exc:
            row={'id':sid,'status':'changes_requested','errors':[str(exc)]}
        rows.append(row)
    return {'creative_review_affected':rows}


def freeze_origin(api,p,origin):
    actual=api.resolve(origin,p.parent)
    raw=actual.read_bytes()
    digest=hashlib.sha256(raw).hexdigest()
    _require(api.sha_equal(digest,origin['sha256']),'CREATIVE_AUTHOR_PLAN_MISSING_OR_CHANGED')
    target=p.parent/'work'/'segment-review'/'author-plans'/(digest+'.json')
    if not target.exists():
        batch_runtime.atomic_text(target,raw.decode('utf8'),fresh=False)
    _require(api.digest(target)==digest,'CREATIVE_AUTHOR_FROZEN_SOURCE_CHANGED')
    return dict(origin,**api.ref(target,p.parent))


def direct_origin(api,p,project,resources,batch,seg,plan_file):
    # Author one segment against the current writer context; future scenes need not exist yet.
    from first_draft import input_subject, prepare_shot, _prepare_event_sources
    plan=api.load(plan_file)
    names=api.load(api.resolve(project['sources']['names'],p.parent))
    items=api.planning_items(resources)[0]
    units={u['id']:u for u in batch['story_units']}
    contract=plan.get('construction_contract')
    _require(contract in api.CONSTRUCTION_CONTRACTS and plan.get('project_id')==project['project_id']
             and plan.get('input_sha256')==input_subject(dict(project,_path=str(p)),resources,batch,names,
             construction_contract=contract),'CREATIVE_AUTHOR_INPUT_MISMATCH')
    _require(all(api.ep(scene['episode'])==api.ep(seg['episode']) for scene in plan['scenes']),
             'CREATIVE_AUTHOR_SCOPE_MISMATCH')
    targets=iter(seg['shots'])
    for scene in plan['scenes']:
        state=copy.deepcopy(scene['initial_state'])
        for event in scene['events']:
            prefix=dict(event,shots=[])
            for raw in event['shots']:
                target=next(targets,None)
                _require(target is not None,'CREATIVE_AUTHOR_SHOTS_MISMATCH')
                _prepare_event_sources(raw,scene,event,units)
                view=prepare_shot(raw,state,names,items,scene,units=units,event=prefix,project=project,
                    root=p.parent,batch=batch,resources=resources,construction_contract=contract)
                for key in ('picture','space','purpose','duration','visible_ids','resource_ids',
                            'context_resource_ids','speech','action_ids','shot_design'):
                    _require(view.get(key)==target.get(key),'CREATIVE_AUTHOR_SHOTS_MISMATCH:'+key)
                photo=target['photography']
                _require(all(photo.get(key)==val for key,val in view['photography'].items()),
                         'CREATIVE_AUTHOR_SHOTS_MISMATCH:photography')
                _require(view['end_state']==target['continuity']['end_state'],'CREATIVE_AUTHOR_SHOTS_MISMATCH:end_state')
                state=view['state_facts']['end']
                prefix['shots'].append(raw)
    _require(next(targets,None) is None,'CREATIVE_AUTHOR_SHOTS_MISMATCH')
    return contract,make_origin(api,plan_file,p.parent,plan,{'segments':[seg]})


def submit_segment(api,project_path,input_file,segment_id=None,author_plan=None):
    """Commit one completed segment before later segments exist; existing edits use optimistic patch commands."""
    p,project,rp,resources,bp,batch=api.read_task(project_path)
    api.require_prompt_intake(project,p.parent)
    _require(all(x.get('project_id')==project['project_id'] and x.get('protocol')==api.PROTOCOL
                 for x in (project,resources,batch)), 'PROJECT_PROTOCOL_MISMATCH')
    _require(shot_design.enabled(project),'REVIEW_TEN_COLUMN_PROJECT_REQUIRED')
    raw=Path(input_file).read_bytes()
    doc=json.loads(raw.decode('utf-8-sig'))
    if 'segments' in doc:
        _require(doc.get('project_id')==project['project_id'] and segment_id,'SEGMENT_INPUT_ID_REQUIRED')
        selected=[s for s in doc['segments'] if s['id']==segment_id]
        _require(len(selected)==1,'REVIEW_TARGET_UNKNOWN:' + segment_id)
        seg=selected[0]
    else:
        seg=doc
        _require(not segment_id or seg.get('id')==segment_id,'SEGMENT_INPUT_MISMATCH')
    sid=seg['id']
    _require(isinstance(sid,str) and seg.get('shots'),'REVIEW_EMPTY_SEGMENT')
    api.require_prompt_episode(project,seg['episode'])
    expected={'project.json':api.digest(p),'resources.json':project['resources']['sha256'],'batch.json':project['batch']['sha256']}
    _require(api.load(p)==project,'REVIEW_INPUT_CHANGED')
    previous=next((s for s in batch.get('segments',[]) if s.get('id')==sid),None)
    _require(previous is None or not previous.get('shots') or previous==seg,'REVIEW_EXISTING_SEGMENT_USE_PATCH:' + sid)
    if previous is None:
        batch.setdefault('segments',[]).append(seg)
    elif previous!=seg:
        batch['segments'][batch['segments'].index(previous)]=seg
    origin=doc.get('construction_source') if 'segments' in doc else None
    contract=doc.get('construction_contract')
    if author_plan is not None:
        _require(origin is None,'CREATIVE_AUTHOR_MULTIPLE_ORIGINS')
        contract,origin=direct_origin(api,p,project,resources,batch,seg,author_plan)
    if origin is not None:
        _require(contract in api.CONSTRUCTION_CONTRACTS and batch.get('construction_contract',contract)==contract,
                 'CREATIVE_AUTHOR_CONTRACT_CONFLICT')
        source=selection_origin(api,freeze_origin(api,p,origin),seg)
        group={'segment_ids':[sid],'source':source}
        issues=construction_errors(api,p,project,dict(batch,segments=[seg],construction_source=source,
            construction_sources=[],construction_contract=contract),[])
        _require(not issues,';'.join(issues))
        groups=batch.setdefault('construction_sources',[])
        if 'construction_source' in batch:
            whole=batch.pop('construction_source')
            for old in batch['segments']:
                if old['id']!=sid and old.get('shots'):
                    groups.append({'segment_ids':[old['id']],'source':selection_origin(api,freeze_origin(api,p,whole),old)})
        existing=next((g for g in groups if any(s['id']==sid for s in group_segments(g,batch))),None)
        if existing:
            _require(existing==group,'CREATIVE_AUTHOR_EXISTING_ORIGIN_CONFLICT')
        else:
            groups.append(group)
        batch['construction_contract']=contract
    report=queue(api,p,segment=sid,loaded=(p,project,rp,resources,bp,batch))
    if previous!=seg or origin is not None:
        api.batch_runtime.save_containers(api,p,project,rp,resources,bp,batch,expected_files=expected,
            expected_inputs={Path(input_file).resolve():hashlib.sha256(raw).hexdigest(),
                             **{e['path']:e['sha256'] for e in report['checked_inputs']}})
    report['status']=('SEGMENT_RETURNED_FOR_REPAIR' if report['creative_review']['segments'][0]['status']=='changes_requested'
                      else 'SEGMENT_SUBMITTED_FOR_REVIEW')
    return report

