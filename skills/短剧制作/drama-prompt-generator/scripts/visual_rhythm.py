"""Declared camera rhythm and source-bound connection reviews, never pixel judgement."""
import copy
import re

import column_contract
import remake_contract
import shot_design
from workflow_contract import dialogue_only, finite_number, generic_review_reason

PROFILE = 'tension/1'
DESIGN_PROFILE = shot_design.CONTRACT
STATIC_REVIEW_RATIO = 0.25
MAX_UNCONNECTED = 0.25
CONNECTION_BASIS = ('action', 'gaze', 'sound', 'none')
DESIGN_BASIS = ('action', 'gaze', 'sound', 'visual', 'none')
UNSPECIFIC_REVEAL = {'reveal', 'newinformation', '揭示', '揭示信息', '揭示新信息', '新信息', '信息揭示'}
PAIRED_MOVEMENTS = {
    'whip_pan': {'whip_pan'},
    'slide': {'truck', 'track'},
    'spin': {'roll'},
    'zoom': {'zoom', 'dolly'},
}
HORIZONTAL = {'left', 'right'}
ROTATION = {'clockwise', 'counterclockwise'}
SCALE = {'in', 'out'}
PAIRED_DIRECTIONS = {
    'whip_pan': HORIZONTAL,
    'slide': HORIZONTAL,
    'spin': ROTATION,
    'zoom': SCALE,
}


def context(project):
    profile = project.get('config', {}).get('visual_rhythm_profile')
    ten = shot_design.enabled(project)
    if profile is None and not ten:
        return None
    external_narration = dialogue_only(project)
    basis = list(DESIGN_BASIS if ten else CONNECTION_BASIS)
    if external_narration:
        basis.insert(-1, 'reveal')
    return {'profile': DESIGN_PROFILE if ten else profile,
            'status': 'enabled' if profile == PROFILE or (ten and profile is None) else 'unknown',
            'static_max_ratio': STATIC_REVIEW_RATIO,  # Legacy field name for report consumers.
            'static_review_ratio': STATIC_REVIEW_RATIO,
            'unconnected_max_ratio': MAX_UNCONNECTED, 'connection_basis': basis,
            'count_scope': 'actual_camera_units_and_in_segment_editable_boundaries'}


def _moving(shot):
    p = shot.get('photography', {})
    if not isinstance(p, dict):
        return False
    effect = p.get('time_effect', {})
    if (isinstance(effect, dict) and effect.get('kind') == 'freeze'
            and finite_number(effect.get('hold_seconds')) and finite_number(shot.get('duration'))
            and effect['hold_seconds'] >= shot['duration']):
        return False
    body, optics = p.get('body'), p.get('optics')
    if isinstance(body, str) and body in column_contract.BODY and body != 'fixed':
        return True
    if optics in ('zoom', 'dolly_zoom') and isinstance(p.get('optics_direction'), str) and p['optics_direction'].strip():
        return True
    if optics == 'rack_focus':
        a, b = p.get('focus_from'), p.get('focus_to')
        return isinstance(a, str) and isinstance(b, str) and bool(a.strip()) and bool(b.strip()) and a.strip() != b.strip()
    return False


def _main_motion(shot):
    photo = shot.get('photography')
    body = photo.get('body') if isinstance(photo, dict) else None
    if not isinstance(body, str) or body not in column_contract.BODY:
        return None
    if not _moving(shot):
        return 'fixed'
    optics = photo.get('optics')
    if body == 'fixed' or optics == 'dolly_zoom':
        return optics
    return 'dolly' if body in ('dolly_in', 'dolly_out') else body


def _transition(shot):
    design = shot.get('shot_design')
    info = design.get('transition') if isinstance(design, dict) else None
    return info if isinstance(info, dict) else {}


def _valid_basis(value, allowed):
    return (isinstance(value, list) and bool(value)
            and all(isinstance(basis, str) and basis in allowed for basis in value)
            and len(set(value)) == len(value)
            and ('none' not in value or value == ['none']))


def _has_anchor(value):
    if generic_review_reason(value):
        return False
    return re.sub(r'[^\w\u4e00-\u9fff]', '', value).casefold() not in {
        '前镜', '后镜', '前一镜', '后一镜', '前镜末帧', '后镜首帧', '上一镜末帧', '本镜首帧',
        '出幅', '入幅', '遮挡', '转场', '甩镜', '横移', '旋转', '缩放', '匹配', '模糊',
        '已匹配', '有依据', '相容', '接住', 'same', 'previous', 'next',
    }


def _transition_basis(transition, allowed=DESIGN_BASIS):
    basis = transition.get('basis')
    if not _valid_basis(basis, allowed):
        return None
    kind = transition.get('kind')
    if not isinstance(kind, str) or not all(_has_anchor(transition.get(key))
                                          for key in ('instruction', 'exit', 'entry')):
        return None
    if basis == ['none'] and kind != 'hard_cut':
        return None
    if 'visual' in basis and not shot_design.transition_supports_visual(kind):
        return None
    return basis


def _direction(value):
    if not isinstance(value, str):
        return None
    value = value.strip().casefold()
    if value in HORIZONTAL | ROTATION | SCALE:
        return value
    if re.fullmatch(r'counter[\s-]+clockwise', value):
        return 'counterclockwise'
    horizontal = re.match(r'^(?:(?:[自从][左右][向到]|向|往|朝)([左右])|([左右])(?:侧|移|甩|摇|跟|\s|$))', value)
    if horizontal:
        return 'left' if (horizontal[1] or horizontal[2]) == '左' else 'right'
    if value.startswith('逆时针'):
        return 'counterclockwise'
    if value.startswith('顺时针'):
        return 'clockwise'
    if value.startswith(('推进', '推近', '放大')):
        return 'in'
    if value.startswith(('后退', '拉远', '缩小')):
        return 'out'
    return None


def preferred_transition_counts(project, batch, verified_targets, *, segment_ids=None):
    """Count selectable incoming cuts in episode order, including real segment boundaries."""
    if not shot_design.enabled(project):
        return {}
    allowed = context(project)['connection_basis']
    result = {}
    prior_segment = None
    for seg in batch.get('segments', []):
        if not seg.get('shots'):
            continue
        prior, prior_segment = prior_segment, seg
        if segment_ids is not None and seg.get('id') not in segment_ids:
            continue
        sid, episode = seg['id'], str(seg['episode']).zfill(2)
        previous_target = None
        previous_graphic = False
        if prior and str(prior.get('episode')).zfill(2) == episode and isinstance(prior['shots'][-1], dict):
            previous_target = f"{prior['id']}/shot{len(prior['shots']):02d}"
            previous_graphic = column_contract.source_graphic(prior['shots'][-1])
        stats = {'eligible_count': 0, 'preferred_targets': {}}
        result[sid] = stats
        for index, shot in enumerate(seg.get('shots', []), 1):
            target = f'{sid}/shot{index:02d}'
            if not isinstance(shot, dict):
                previous_target = None
                continue
            graphic = column_contract.source_graphic(shot)
            if (previous_target is not None and not (previous_graphic or graphic)
                    and shot_design._photo(shot).get('relation') == 'cut'
                    and not (previous_target in verified_targets and target in verified_targets)):
                stats['eligible_count'] += 1
                transition = _transition(shot)
                kind = transition.get('kind')
                if (shot_design.preferred_transition(kind)
                        and 'visual' in (_transition_basis(transition, allowed) or ())
                        and not shot_design._transition_errors(shot, transition, project)):
                    stats['preferred_targets'][target] = kind
            previous_target, previous_graphic = target, graphic
        stats['preferred_count'] = len(stats['preferred_targets'])
    return result


def _physical_direction(shot, kind):
    photo = shot['photography']
    if kind == 'zoom':
        if photo.get('body') == 'fixed':
            return _direction(photo.get('optics_direction'))
        return {'dolly_in': 'in', 'dolly_out': 'out'}.get(photo.get('body'))
    return _direction(photo.get('direction'))


def _valid_pair(previous, shot, transition, previous_motion, motion):
    kind, pair = transition.get('kind'), transition.get('pair')
    if not isinstance(kind, str) or kind not in PAIRED_MOVEMENTS or not isinstance(pair, dict):
        return False
    allowed = PAIRED_MOVEMENTS[kind]
    if previous_motion not in allowed or motion not in allowed:
        return False
    direction = _direction(pair.get('direction'))
    return (direction in PAIRED_DIRECTIONS[kind]
            and direction == _physical_direction(previous, kind) == _physical_direction(shot, kind)
            and all(_has_anchor(pair.get(key)) for key in ('exit', 'entry'))
            and 'visual' in (_transition_basis(transition) or ()))


def adjacent_motion_errors(previous, shot, *, project=None, episode=None, previous_episode=None,
                           root=None, verified_transfer_pair=None):
    """Check actual primary movement on one new editable cut; evidence requires real review."""
    if not shot_design.enabled(project):
        return []
    if not isinstance(previous, dict) or not isinstance(shot, dict):
        return []
    if episode is not None and previous_episode is not None and str(episode).zfill(2) != str(previous_episode).zfill(2):
        return []
    photo = shot.get('photography')
    if not isinstance(photo, dict) or photo.get('relation') != 'cut':
        return []
    if any(column_contract.source_graphic(side) for side in (previous, shot)):
        return []
    previous_motion, motion = _main_motion(previous), _main_motion(shot)
    transition = _transition(shot)
    if 'pair' in transition:
        if _valid_pair(previous, shot, transition, previous_motion, motion):
            return []
        problem = 'TRANSITION_MOTION_PAIR_INVALID'
    elif motion not in (None, 'fixed') and previous_motion == motion:
        problem = 'ADJACENT_SAME_MAIN_MOTION'
    else:
        return []
    if verified_transfer_pair is None:
        verified_transfer_pair = all(remake_contract.current_author_camera(project, side, root)
                                     for side in (previous, shot))
    return [] if verified_transfer_pair else [problem]


def declared(project, batch, root, err=None, *, verified_targets=None, segment_ids=None):
    profile = context(project)
    if profile is None:
        return {}
    emit = err or (lambda *args: None)
    if profile['status'] != 'enabled':
        emit('VISUAL_RHYTHM_PROFILE_UNKNOWN', str(profile['profile']))
        return {}
    # The shared source resolver must check the complete current map and observations.
    verified = verified_targets
    if verified is None:
        verified = remake_contract.verified_source_timing(project, batch, root)['targets']
    candidate = profile['profile'] == DESIGN_PROFILE
    result = {}
    for seg in batch.get('segments', []):
        if segment_ids is not None and seg['id'] not in segment_ids:
            continue
        groups = []
        shots = {}
        for i, shot in enumerate(seg.get('shots', []), 1):
            target = seg['id'] + '/shot%02d' % i
            photo = shot.get('photography')
            relation = photo.get('relation') if isinstance(photo, dict) else None
            if not groups or relation != 'continue':
                groups.append({'targets': [], 'moving': False, 'source_protected': True})
                if candidate:
                    groups[-1]['graphic'] = True
            group = groups[-1]
            group['targets'].append(target)
            group['source_protected'] = group['source_protected'] and target in verified
            if candidate:
                graphic = column_contract.source_graphic(shot)
                group['graphic'] = group['graphic'] and graphic
                if not graphic and target not in verified:
                    group['moving'] = group['moving'] or _moving(shot)
                shots[target] = (shot, relation)
            else:
                group['moving'] = group['moving'] or _moving(shot)
        editable = [g for g in groups if not g['source_protected'] and not g.get('graphic')]
        fixed = [g['targets'] for g in editable if not g['moving']]
        links = []
        designs = []
        for left, right in zip(groups, groups[1:]):
            if left['source_protected'] and right['source_protected']:
                continue
            link = {'from': left['targets'][-1], 'to': right['targets'][0]}
            if candidate:
                shot, relation = shots[link['to']]
                if left['graphic'] or right['graphic'] or relation != 'cut':
                    continue
                transition = _transition(shot)
                basis = _transition_basis(transition, profile['connection_basis'])
                if basis is None:
                    emit('CONNECTION_DESIGN_REQUIRED', link['to'], link['from'] + ' → ' + link['to'])
                designs.append(dict(link, basis=copy.deepcopy(basis), transition=copy.deepcopy(transition)))
            links.append(link)
        result[seg['id']] = {'profile': profile['profile'], 'camera_units': groups,
            'editable_camera_count': len(editable), 'fixed_camera_count': len(fixed),
            'fixed_targets': fixed, 'static_ratio': len(fixed) / len(editable) if editable else None,
            'connection_targets': links, 'connection_count': len(links),
            'scope': 'declared_photography_only_not_media_verified'}
        if editable and len(fixed) / len(editable) > STATIC_REVIEW_RATIO:
            result[seg['id']]['fixed_review_targets'] = fixed
        if 'reveal' in profile['connection_basis']:
            result[seg['id']]['connection_basis'] = profile['connection_basis']
        if candidate:
            unconnected = [row for row in designs if row['basis'] == ['none']]
            if links and len(unconnected) * 4 > len(links):
                emit('UNCONNECTED_CUT_RATIO_EXCEEDED', seg['id'],
                     '%d/%d; cuts: %s' % (len(unconnected), len(links),
                                          ', '.join(row['from'] + ' → ' + row['to'] for row in unconnected)))
            result[seg['id']].update(connection_designs=designs, unconnected_count=len(unconnected),
                unconnected_ratio=len(unconnected) / len(links) if links else None)
    return result


def pending(declaration):
    basis_by_target = {row['to']: row['basis'] for row in declaration.get('connection_designs', [])}
    result = {'declared': copy.deepcopy(declaration), 'connections': [dict(link,
        basis=copy.deepcopy(basis_by_target.get(link['to']) or []), status='pending', observation='')
        for link in declaration['connection_targets']]}
    if declaration.get('fixed_review_targets'):
        result['fixed_camera_review'] = [
            dict(targets=list(targets), status='pending', observation='', evidence=[
                dict(target=target, framing='', picture='') for target in targets])
            for targets in declaration['fixed_review_targets']]
    return result


def _missing_reveal(observation):
    if not isinstance(observation, str):
        return True
    clean = re.sub(r'[\W_]+', '', observation).casefold()
    if clean in UNSPECIFIC_REVEAL:
        return True
    # Inspect a final explicit denial. A contrast such as “旧镜没有新信息，但此镜首次露出签名”
    # must not be rejected because the first clause describes the earlier shot.
    conclusion = re.split(r'[，,；;。.!！]|(?:但是|但|不过|然而|\bbut\b)', observation.strip().rstrip('。.!！'), flags=re.I)[-1]
    if re.search(r'并非|不是|不能说|并不是|not (?:true|the case)', conclusion, re.I):
        return False
    return bool(re.search(r'(?:没有|并无|无|并未揭示|未提供|看不出|说不出|无法(?:指出|看出|说明))'
                          r'(?:任何|可见的?|具体的?|明确的?)?(?:新增(?:的)?(?:信息|事实)|新的?(?:信息|事实))'
                          r'(?:可供揭示)?\s*$|(?:no new (?:information|fact)|nothing new)(?: is (?:shown|revealed))?\s*$', conclusion, re.I))


def validate(api, actual, expected, label, err, *, shot_fields=None):
    if not isinstance(actual, dict) or actual.get('declared') != expected:
        err('VISUAL_RHYTHM_CONTEXT_STALE', label)
        return
    fixed_targets = expected.get('fixed_review_targets', [])
    fixed_reviews = actual.get('fixed_camera_review', [])
    if (not isinstance(fixed_reviews, list) or any(not isinstance(row, dict) for row in fixed_reviews)
            or [row.get('targets') for row in fixed_reviews] != fixed_targets):
        err('FIXED_CAMERA_REVIEW_COVERAGE_MISMATCH', label)
    else:
        purposes, explanations = set(), set()
        for row in fixed_reviews:
            target_label = ', '.join(row['targets'])
            observation = row.get('observation')
            if row.get('status') != 'reviewed' or api.generic_review_reason(observation):
                err('FIXED_CAMERA_PURPOSE_REVIEW_REQUIRED', target_label)
                continue
            purpose = re.sub(r'[\W_]+', '', observation).casefold()
            duplicate = purpose in purposes
            if duplicate:
                err('FIXED_CAMERA_PURPOSE_REVIEW_DUPLICATE', target_label)
            purposes.add(purpose)

            evidence = row.get('evidence')
            if (not isinstance(evidence, list) or any(not isinstance(anchor, dict) for anchor in evidence)
                    or [anchor.get('target') for anchor in evidence] != row['targets']):
                err('FIXED_CAMERA_EVIDENCE_REQUIRED', target_label)
                continue
            valid = True
            for anchor in evidence:
                fields = (shot_fields or {}).get(anchor['target'], {})
                for key, column in (('framing', '镜头'), ('picture', '画面')):
                    quote = anchor.get(key)
                    if (not isinstance(quote, str) or len(re.sub(r'[\W_]+', '', quote)) < 2
                            or generic_review_reason(quote) or quote.strip() not in fields.get(column, '')):
                        err('FIXED_CAMERA_EVIDENCE_MISMATCH', anchor['target'] + ':' + column)
                        valid = False
            if valid:
                quotes = {anchor[key].strip() for anchor in evidence for key in ('framing', 'picture')}
                remainder = observation
                for quote in sorted(quotes, key=lambda value: (-len(value), value)):
                    remainder = remainder.replace(quote, '')
                explanation = re.sub(r'[\W_]+', '', remainder).casefold()
                if (not any(anchor['picture'].strip() in observation for anchor in evidence)
                        or api.generic_review_reason(explanation)
                        or explanation == '摄影构图与动作都已经确认符合稿件各项验收标准'):
                    err('FIXED_CAMERA_PURPOSE_REVIEW_REQUIRED', target_label)
                elif explanation in explanations and not duplicate:
                    err('FIXED_CAMERA_PURPOSE_REVIEW_DUPLICATE', target_label)
                explanations.add(explanation)
    rows = actual.get('connections')
    wanted = expected['connection_targets']
    if (not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows)
            or [{k: r.get(k) for k in ('from', 'to')} for r in rows] != wanted):
        err('CONNECTION_COVERAGE_OR_ORDER_MISMATCH', label)
        return
    candidate = expected.get('profile') == DESIGN_PROFILE
    allowed = expected.get('connection_basis', DESIGN_BASIS if candidate else CONNECTION_BASIS)
    designs = {row['to']: row['basis'] for row in expected.get('connection_designs', [])}
    unconnected = 0
    for row in rows:
        basis = row.get('basis')
        if not _valid_basis(basis, allowed):
            err('CONNECTION_BASIS_REQUIRED', row['to'])
        elif candidate and set(basis) != set(designs.get(row['to']) or ()):
            err('CONNECTION_DESIGN_NOT_REVIEWED', row['to'])
        elif basis == ['none']:
            unconnected += 1
        observation = row.get('observation')
        if (row.get('status') != 'reviewed' or api.generic_review_reason(observation)
                or ('reveal' in allowed and isinstance(basis, list) and 'reveal' in basis
                    and _missing_reveal(observation))):
            err('CONNECTION_REVIEW_REQUIRED', row['to'])
    if not candidate and rows and unconnected * 4 > len(rows):
        err('UNCONNECTED_CUT_RATIO_EXCEEDED', label)
