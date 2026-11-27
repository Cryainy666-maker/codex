"""Explicit 1.6.6 columns. Structural checks are not visual or semantic acceptance.

Only the exact new contract opts in. Candidate suggestions never mutate a task
and never sign their own adoption. Resource references mean local task binding,
not successful native platform binding.
"""
import copy
import remake_contract
import hashlib
import json
import math
import re
from reference_text import literal_parts, LiteralBoundaryError, RESOURCE_CODE, SHORT_CODE

from workflow_contract import effective_items, planning_items, shot_context_ids, generic_review_reason, segment_sound_context, finite_number

VERSION = '1.6.6-a'
NEW_PHOTO_FIELDS = ('camera_pos', 'camera_angle', 'camera_height_m', 'camera_distance_m',
                    'lens_mm', 'aperture', 'dof', 'composition', 'camera_note',
                    'direction', 'optics_direction', 'focus_from', 'focus_to')
BASE_PHOTO_FIELDS = ('unit_id', 'relation', 'viewpoint_key', 'subject_ids', 'body',
                    'optics', 'time_mode', 'path_id')
REQUIRED_FIELDS = ('camera_pos', 'camera_angle', 'camera_height_m', 'camera_distance_m',
                   'lens_mm', 'aperture', 'dof', 'composition')
NUMERIC_FIELDS = ('camera_height_m', 'camera_distance_m', 'lens_mm', 'aperture')
BODY = {'fixed': '固定机位', 'dolly_in': '推轨前进', 'dolly_out': '拉远后退',
        'truck': '横移', 'pan': '摇镜', 'tilt': '俯仰', 'pedestal': '升降',
        'track': '跟拍', 'orbit': '环绕', 'handheld': '手持晃动', 'whip_pan': '甩镜',
        'roll': '滚转', 'continuous_path': '连续路径跟拍'}
OPTICS = {'none', 'zoom', 'rack_focus', 'dolly_zoom'}
TIME = {'normal': '', 'slow_motion': '慢动作', 'time_lapse': '延时', 'speed_ramp': '慢变速'}
MOTIONS = set(BODY) | {'zoom', 'rack_focus', 'dolly_zoom'}
SIZES = ['中全景', '中景', '中近景', '近景', '特写', '大特写']
WIDE_SIZES = ['大远景', '远景', '全景']
ENVIRONMENT_FIELDS = {'kind', 'resource_id', 'label', 'basis'}
GRAPHIC_SIZE = '全屏图文'
GRAPHIC_PHOTO_FIELDS = set(BASE_PHOTO_FIELDS) | {'composition', 'reason', 'design_review'}
PHOTO_FIELDS = set(BASE_PHOTO_FIELDS + NEW_PHOTO_FIELDS) | {'reason', 'unparsed_body_review', 'design_review', 'time_effect'}
EMBEDDED_LABELS = {'photo': '照片内场景', 'screen': '屏幕内场景'}
MOTION_SPEED = re.compile(r'(?<![A-Za-z])fps(?![A-Za-z])|\d\s*秒|慢速|快速|缓慢|慢慢|高速|每秒', re.I)
# Design suggestions, never a required optical truth for a particular shot size.
SUGGESTED = {'中全景': (35, 4, '中景深', 4.0), '中景': (50, 4, '中景深', 3.0),
             '中近景': (50, 2.8, '中浅景深', 2.2), '近景': (70, 2.8, '浅景深', 1.8),
             '特写': (85, 2.8, '浅景深', 1.2), '大特写': (100, 4, '浅景深', 0.8)}


def camera_declaration_errors(shot, *, graphic=False, wide=False, source=False):
    """Current declaration vocabulary, independent of optical suggestions."""
    size, motion = shot.get('size'), shot.get('motion')
    source_size = source and isinstance(size, str) and bool(size.strip())
    valid = ((size, motion) == (GRAPHIC_SIZE, 'graphic') if graphic else
             (size in (SIZES + WIDE_SIZES if wide else SIZES) or source_size) and isinstance(motion, str) and
             (motion in MOTIONS or source and motion == 'unknown'))
    return [] if valid else ['SHOT_CAMERA_DECLARATION_INVALID']


def enabled(project):
    return isinstance(project, dict) and project.get('workflow_contract_version') in (VERSION, '1.6.7-a')


def _sha(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':'), allow_nan=True).encode('utf-8')).hexdigest()


def shot_subject(shot):
    """Optimistic patch precondition; includes all old facts and review state."""
    return _sha(shot)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _positive(value):
    return finite_number(value) and value > 0


def _items(resources):
    return planning_items(resources)[0]


def _bound_ids(shot):
    values = []
    for key in ('resource_ids', 'context_resource_ids'):
        rows = shot.get(key, [])
        if isinstance(rows, list):
            values.extend(x for x in rows if _text(x))
    return list(dict.fromkeys(values))


def source_graphic(shot):
    return isinstance(shot.get('environment'), dict) and shot['environment'].get('kind') == 'source_graphic'


def graphic_source_errors(shot, units, episode):
    """Check declared anchors, never infer that action prose really is a graphic."""
    env = shot['environment']
    ids = env.get('source_ids')
    if (set(env) - {'kind', 'basis', 'source_ids'} or not _text(env.get('basis'))
            or not isinstance(ids, list) or not ids or not all(_text(x) for x in ids)
            or len(set(ids)) != len(ids) or not isinstance(units, dict) or episode is None):
        return [('COLUMN_GRAPHIC_SOURCE_INVALID', 'Explicit current action anchors and basis required')]
    if any(not isinstance(units.get(uid), dict) or units[uid].get('type') != 'action'
           or str(units[uid].get('episode')).zfill(2) != str(episode).zfill(2) for uid in ids):
        return [('COLUMN_GRAPHIC_SOURCE_INVALID', 'Graphic anchors must be current-episode actions')]
    result = []
    if (any(shot.get(k, []) != [] for k in ('visible_ids', 'resource_ids', 'context_resource_ids', 'speech'))
            or not isinstance(shot.get('visibility'), dict)
            or any(shot['visibility'].get(k, []) != [] for k in
                   ('partial_ids', 'offscreen_ids', 'mouth_visible_ids'))):
        result.append(('COLUMN_GRAPHIC_ACTOR_SOUND_OR_RESOURCE', 'Source graphic has no actors, speech or image references'))
    facts = shot.get('state_facts', {})
    if (not isinstance(facts, dict) or any(facts.get(k, {}) != {} for k in ('start', 'end'))
            or any(facts.get(k, []) != [] for k in ('props', 'contacts'))):
        result.append(('COLUMN_GRAPHIC_ENTITY_STATE_FORBIDDEN', 'Graphic frames do not invent entity state'))
    actions = shot.get('action_ids', [])
    if (not isinstance(actions, list) or not actions or not all(_text(x) and x in ids for x in actions)):
        result.append(('COLUMN_GRAPHIC_SOURCE_INVALID', 'Each graphic phase must bind its actual source action'))
        actions = []
    spans = shot.get('source_literal_spans', [])
    if not isinstance(spans, list):
        return result + [('COLUMN_GRAPHIC_LITERAL_SOURCE_INVALID', 'Literal spans must be a list')]
    for span in spans:
        if not isinstance(span, dict):
            result.append(('COLUMN_GRAPHIC_LITERAL_SOURCE_INVALID', 'Invalid literal span')); continue
        uid, start, end = span.get('unit_id'), span.get('start'), span.get('end')
        full = units.get(uid, {}).get('text') if isinstance(uid, str) else None
        if (uid not in actions or not isinstance(full, str) or type(start) is not int or type(end) is not int
                or not 0 <= start < end <= len(full) or not _text(span.get('label'))):
            result.append(('COLUMN_GRAPHIC_LITERAL_SOURCE_INVALID', 'Literal must select this shot action text exactly'))
    return result


def photography_facts(shot):
    p = shot.get('photography', {})
    if not isinstance(p, dict):
        return {'invalid_photography': p}
    result = {k: copy.deepcopy(p.get(k)) for k in BASE_PHOTO_FIELDS + NEW_PHOTO_FIELDS + ('reason',)}
    if 'time_effect' in p:
        result['time_effect'] = copy.deepcopy(p['time_effect'])
    return result


def design_subject(shot, items=None, *, sound_context=None):
    """Signs adopted design inputs, never the review's own status/signature.

    Including source resource state/file/anchors prevents a valid design review
    surviving replacement of its environment. This hash cannot verify semantics.
    """
    items = items or {}
    env = shot.get('environment', {})
    rid = env.get('resource_id') if isinstance(env, dict) else None
    ids = set(_bound_ids(shot))
    if isinstance(rid, str):
        ids.add(rid)
    source_rows = {i: {k: copy.deepcopy(items[i].get(k)) for k in
                         ('id', 'kind', 'code', 'selection', 'file', 'anchors', 'embedded_environment')}
                   for i in sorted(ids) if i in items}
    subject = {'photography': photography_facts(shot),
                 'shot': {k: copy.deepcopy(shot.get(k)) for k in
                          ('size', 'motion', 'angle_key', 'camera', 'framing', 'environment',
                           'resource_ids', 'context_resource_ids', 'visible_ids', 'visibility',
                           'space', 'picture', 'continuity', 'state_facts', 'transition',
                           'purpose', 'duration', 'speech', 'action_ids', 'source_literal_spans', 'remake_binding')},
                 'sources': source_rows}
    if isinstance(shot.get('shot_design'), dict):
        design = shot['shot_design']
        subject['shot']['shot_design'] = {key: copy.deepcopy(design[key]) for key in
            ('composition', 'view', 'angle', 'dutch', 'framing', 'focus', 'scene_state', 'time_term', 'time_detail', 'transition')
            if key in design}
    if sound_context is not None:
        subject['sound_context'] = sound_context
    if 'source_context_ids' in shot:
        subject['shot']['source_context_ids'] = copy.deepcopy(shot['source_context_ids'])
    if 'action_seconds' in shot:
        subject['shot']['action_seconds'] = shot['action_seconds']
    return _sha(subject)


def scene_text(shot, items):
    if source_graphic(shot):
        return '源内平面图文'
    env = shot.get('environment', {})
    if not isinstance(env, dict):
        return '【环境引用待核】'
    if env.get('kind') == 'described':
        return env.get('label') if _text(env.get('label')) else '【环境描述待核】'
    row = items.get(env.get('resource_id'), {}) if _text(env.get('resource_id')) else {}
    code = row.get('code')
    if not _text(code):
        return '【环境引用待核】'
    if env.get('kind') == 'embedded':
        return code + str(env.get('label') or '【内嵌环境类型待核】')
    return code if env.get('kind') == 'scene' else '【环境类型待核】'


def _fmt(value):
    if not _positive(value):
        return '【待设计】'
    return format(value, 'g')


def lens_text(shot):
    if remake_contract.transfer(shot):
        return '；'.join(str(shot.get(k) or '') for k in ('size', 'camera', 'framing'))
    p = shot.get('photography', {})
    if not isinstance(p, dict):
        p = {}
    comp = p.get('composition')
    comp = '＋'.join(comp) if isinstance(comp, list) and all(_text(x) for x in comp) else comp
    if source_graphic(shot):
        return GRAPHIC_SIZE + '；' + str(comp or '【图文构图待设计】')
    parts = [str(shot.get('size') or '【景别待核】'),
             '%s，%s，机位高约%sm，距主体约%sm' %
             (p.get('camera_pos') or '【机位待设计】', p.get('camera_angle') or '【角度待设计】',
              _fmt(p.get('camera_height_m')), _fmt(p.get('camera_distance_m'))),
             str(comp or '【构图待设计】'),
             '%smm、f/%s、%s' % (_fmt(p.get('lens_mm')), _fmt(p.get('aperture')), p.get('dof') or '【景深待设计】')]
    if _text(p.get('camera_note')):
        parts.append(p['camera_note'])
    # Old framing remains a source fact in the task/proposal, not blindly copied
    # into adopted composition (it can contain actors' actions and names).
    return '；'.join(parts)


def _motion_errors(shot, *, source=False):
    p = shot.get('photography', {})
    if not isinstance(p, dict):
        return ['COLUMN_PHOTOGRAPHY_REQUIRED']
    if source_graphic(shot):
        return ([] if shot.get('motion') == 'graphic' and
                (p.get('body'), p.get('optics'), p.get('time_mode')) == ('fixed', 'none', 'normal')
                else ['COLUMN_GRAPHIC_MOTION_INVALID'])
    motion, body, optics, timing = (shot.get('motion'), p.get('body'), p.get('optics'), p.get('time_mode'))
    errors = []
    if 'time_effect' in p:
        effect = p['time_effect']
        valid = isinstance(effect, dict) and effect.get('sound') == 'preserve_original'
        kind = effect.get('kind') if isinstance(effect, dict) else None
        expected_fields = {'freeze': {'kind', 'frame_at', 'hold_seconds', 'sound'},
                           'step_printing': {'kind', 'step_frames', 'sound'},
                           'speed': {'kind', 'rate', 'sound'}}
        valid = valid and isinstance(kind, str) and kind in expected_fields and set(effect) == expected_fields[kind]
        if valid and kind == 'freeze':
            at = effect['frame_at']
            valid = finite_number(at) and at >= 0 and _positive(effect['hold_seconds'])
        elif valid and kind == 'step_printing':
            valid = type(effect['step_frames']) is int and finite_number(effect['step_frames']) and effect['step_frames'] >= 2
        elif valid and kind == 'speed':
            valid = _positive(effect['rate'])
        if not valid or timing != 'normal':
            errors.append('COLUMN_TIME_EFFECT_INVALID')
    if (not isinstance(motion, str) or motion not in MOTIONS and not (source and motion == 'unknown')
            or not (isinstance(body, str) and body in BODY or source and body is None)
            or not (isinstance(optics, str) and optics in OPTICS or source and optics is None)
            or not (isinstance(timing, str) and timing in TIME or source and timing is None)):
        return ['COLUMN_MOTION_UNKNOWN']
    expected = {'zoom': ('fixed', 'zoom'), 'rack_focus': ('fixed', 'rack_focus')}.get(motion)
    if (motion == 'dolly_zoom' and (body is not None and body not in {'dolly_in', 'dolly_out'} or optics is not None and optics != 'dolly_zoom')
            or motion not in ('dolly_zoom', 'unknown') and ((expected and
                (body is not None and body != expected[0] or optics is not None and optics != expected[1]))
                or (not expected and body is not None and body != motion))):
        errors.append('COLUMN_MOTION_LAYER_MISMATCH')
    if optics == 'dolly_zoom' and motion not in ('dolly_zoom', 'unknown'):
        errors.append('COLUMN_MOTION_LAYER_MISMATCH')
    if optics == 'dolly_zoom' and body is not None and body not in {'dolly_in', 'dolly_out'}:
        errors.append('COLUMN_MOTION_LAYER_MISMATCH')
    if body in {'truck', 'pan', 'tilt', 'pedestal', 'orbit', 'whip_pan', 'roll', 'continuous_path'} and not _text(p.get('direction')):
        errors.append('COLUMN_MOTION_DIRECTION_REQUIRED')
    if 'direction' in p and not _text(p.get('direction')):
        errors.append('COLUMN_MOTION_DIRECTION_INVALID')
    if body in {'pan', 'tilt'} and _text(p.get('direction')):
        try:
            direction = ''.join(' ' * len(part) if protected else part
                                for protected, part in literal_parts(p['direction']))
        except LiteralBoundaryError:
            direction = ''  # The normal literal resolver retains its own error.
        def affirmative(pattern):
            # shortcut: a negated/ambiguous clause is left to review; only a new
            # punctuation-delimited affirmative clause asserts an axis here.
            return any(not re.search(
                r'不|未|勿|非|无需|无须|没有|禁止|避免|别|莫',
                re.split(r'[，,。；;：:\n]', direction[:match.start()])[-1])
                for match in re.finditer(pattern, direction))
        endpoint = r'(?=$|[，,。；;：:\s\d]|至|到|向)'
        vertical = affirmative(r'(?:向[上下](?:方)?(?:俯仰|摇镜?)|[上下]摇)' + endpoint)
        horizontal = affirmative(r'(?:向[左右](?:方)?(?:横摇|摇镜?)|[左右](?:横)?摇|横摇)' + endpoint)
        diagonal = affirmative(r'(?:原地|镜头|摄影机)?向(?:左上|左下|右上|右下)(?:方)?(?:俯仰|横摇|摇镜?)' + endpoint)
        # Explicit camera axes conflict with a single-axis body; subject/target positions do not.
        if (body == 'pan' and vertical and not horizontal or
                body == 'tilt' and horizontal and not vertical or diagonal or vertical and horizontal):
            errors.append('COLUMN_MOTION_DIRECTION_AXIS_MISMATCH')
    for field in ('direction','focus_from','focus_to'):
        if _text(p.get(field)) and MOTION_SPEED.search(p[field]):
            errors.append('COLUMN_MOTION_SPEED_OR_DURATION_FORBIDDEN')
    if optics == 'zoom' and p.get('optics_direction') not in ('in', 'out'):
        errors.append('COLUMN_OPTICS_DIRECTION_REQUIRED')
    if 'optics_direction' in p and p.get('optics_direction') not in ('in', 'out'):
        errors.append('COLUMN_OPTICS_DIRECTION_INVALID')
    if optics == 'rack_focus' and ('focus_from' in p or 'focus_to' in p):
        if not all(_text(p.get(k)) for k in ('focus_from', 'focus_to')):
            errors.append('COLUMN_FOCUS_ENDPOINTS_REQUIRED')
    return list(dict.fromkeys(errors))


def _number_text(value):
    return str(int(value)) if isinstance(value, float) and value.is_integer() else str(value)


def motion_text(shot):
    if remake_contract.transfer(shot):
        return shot.get('camera') or '【源画面运动待核】'
    if source_graphic(shot):
        return '平面图文，无摄影运镜' if not _motion_errors(shot) else '【图文呈现待核】'
    p = shot.get('photography', {})
    if not isinstance(p, dict) or _motion_errors(shot):
        return '【运镜层或方向待核】'
    body, optics = p['body'], p['optics']
    optical = {'none': '', 'zoom': '变焦推近' if p.get('optics_direction') == 'in' else '变焦拉远',
               'rack_focus': '焦点切换', 'dolly_zoom': '滑动变焦'}[optics]
    if optics == 'dolly_zoom':
        optical = ('滑动变焦：机位向前推轨，同步缩短焦距' if body == 'dolly_in'
                   else '滑动变焦：机位向后退轨，同步增大焦距') + '，主体大小基本保持，背景透视改变'
    if optics == 'rack_focus' and p.get('focus_from') and p.get('focus_to'):
        optical += '（%s至%s）' % (p['focus_from'], p['focus_to'])
    primary = optical if body == 'fixed' and optics != 'none' or optics == 'dolly_zoom' else BODY[body]
    extras = []
    if _text(p.get('direction')):
        extras.append(p['direction'])
    if optical and primary != optical:
        extras.append(optical)
    if TIME[p['time_mode']]:
        extras.append(TIME[p['time_mode']])
    effect = p.get('time_effect')
    if effect:
        if effect['kind'] == 'freeze':
            detail = '选取本镜%s秒画面定格%s秒' % (_number_text(effect['frame_at']), _number_text(effect['hold_seconds']))
        elif effect['kind'] == 'step_printing':
            detail = '每%d帧取一帧并保持至下一帧' % effect['step_frames']
        else:
            detail = '画面按%sx变速' % _number_text(effect['rate'])
        extras.append('后期设计：' + detail + '；原声按原时码连续，不改变语速和声窗')
    return primary + ('（' + '；'.join(extras) + '）' if extras else '')


def _environment_errors(shot, items, *, require_adopted=True, source_units=None, episode=None):
    env = shot.get('environment')
    if not isinstance(env, dict):
        return [('COLUMN_ENVIRONMENT_REQUIRED', 'Explicit adopted environment is required')]
    if source_graphic(shot):
        return graphic_source_errors(shot, source_units, episode)
    result = []
    if set(env) - ENVIRONMENT_FIELDS:
        result.append(('COLUMN_ENVIRONMENT_UNKNOWN_FIELD', ','.join(sorted(set(env) - ENVIRONMENT_FIELDS))))
    if env.get('kind') == 'described':
        if (set(env) != {'kind', 'label', 'basis'} or not _text(env.get('label'))
                or not _text(env.get('basis')) or RESOURCE_CODE.search(env.get('label', ''))
                or SHORT_CODE.search(env.get('label', ''))
                or any(isinstance(rid, str) and rid and re.search(
                    r'(?<![A-Za-z0-9_])' + re.escape(rid) + r'(?![A-Za-z0-9_])', env.get('label', ''))
                    for rid in items)):
            result.append(('COLUMN_DESCRIBED_ENVIRONMENT_INVALID', 'Explicit label and basis; no resource ID or image code'))
        if any(items.get(rid, {}).get('kind') == 'scene' for rid in _bound_ids(shot)):
            result.append(('COLUMN_DESCRIBED_ENVIRONMENT_SCENE_BINDING', 'A bound scene image must retain its environment binding'))
        return result
    if env.get('kind') not in ('scene', 'embedded') or not _text(env.get('resource_id')) or not _text(env.get('basis')):
        result.append(('COLUMN_ENVIRONMENT_INVALID', 'kind/resource_id/basis must be explicit'))
        return result
    rid = env['resource_id']
    row = items.get(rid)
    if not row:
        result.append(('COLUMN_ENVIRONMENT_RESOURCE_UNKNOWN', rid))
        return result
    if (require_adopted and row.get('selection') != 'adopted') or not _text(row.get('code')):
        result.append(('COLUMN_ENVIRONMENT_NOT_ADOPTED', rid))
    if rid not in _bound_ids(shot):
        result.append(('COLUMN_ENVIRONMENT_NOT_BOUND', rid))
    if env['kind'] == 'scene':
        if row.get('kind') != 'scene' or env.get('label'):
            result.append(('COLUMN_ENVIRONMENT_KIND_MISMATCH', 'scene requires an adopted scene resource'))
    else:
        declared = row.get('embedded_environment', {})
        if not isinstance(declared, dict):
            declared = {}
        embedded_kind = declared.get('kind')
        if (row.get('kind') != 'prop' or not isinstance(embedded_kind, str) or embedded_kind not in EMBEDDED_LABELS
                or not _text(declared.get('basis')) or env.get('label') != EMBEDDED_LABELS.get(embedded_kind)):
            result.append(('COLUMN_EMBEDDED_SOURCE_REQUIRED', 'Explicit photo/screen source declaration and matching label required'))
    return result


def findings(project, resources, batch, *, require_adopted=True, root=None):
    if not enabled(project):
        return []
    result = []
    def add(code, where, detail=''):
        result.append({'code': code, 'where': where, 'detail': detail, 'level': 'error'})
    items = _items(resources)
    rows = effective_items(resources)
    ids = [r.get('id') for r in rows if isinstance(r, dict) and _text(r.get('id'))]
    if len(ids) != len(set(ids)):
        add('COLUMN_RESOURCE_ID_DUPLICATE', 'resources')
    units = {u['id']: u for u in batch.get('story_units', [])}
    graphic_groups = {}
    for seg in batch.get('segments', []):
        try:
            sound_context = segment_sound_context(project, batch, seg)
        except ValueError as exc:
            add(str(exc), str(seg.get('id', '?')))
            sound_context = {'invalid': str(exc)}
        for index, shot in enumerate(seg.get('shots', [])):
            where = str(seg.get('id', '?')) + '/shot%02d' % (index + 1)
            for field in ('resource_ids', 'context_resource_ids'):
                bound = shot.get(field, [])
                if not isinstance(bound, list) or not all(_text(x) for x in bound) or len(bound) != len(set(bound)):
                    add('COLUMN_BOUND_RESOURCES_INVALID', where, field)
            graphic = source_graphic(shot)
            for code, detail in _environment_errors(shot, items, require_adopted=require_adopted,
                                                   source_units=units, episode=seg.get('episode')):
                add(code, where, detail)
            if graphic:
                link = shot.get('continuity', {})
                continuation = seg.get('continuation', {})
                if (generic_review_reason(shot.get('space')) or
                        isinstance(link, dict) and link.get('mode') == 'opening' and
                        generic_review_reason(continuation.get('state') if isinstance(continuation, dict) else None)):
                    add('COLUMN_GRAPHIC_OPEN_FRAME_REQUIRED', where, 'Actual graphic opening frame, not a bare review conclusion')
                anchors = shot['environment'].get('source_ids', [])
                if isinstance(anchors, list) and all(isinstance(x, str) for x in anchors):
                    group = graphic_groups.setdefault((seg.get('episode'), tuple(anchors)), [])
                    group.extend(shot.get('source_literal_spans', []) if isinstance(shot.get('source_literal_spans', []), list) else [])
            visible_refs = shot.get('resource_ids', [])
            context_refs = shot.get('context_resource_ids', [])
            if isinstance(visible_refs, list) and isinstance(context_refs, list):
                overlap = set(x for x in visible_refs if isinstance(x, str)) & set(x for x in context_refs if isinstance(x, str))
                if overlap:
                    add('COLUMN_RESOURCE_ROLE_OVERLAP', where, ','.join(sorted(overlap)))
            p = shot.get('photography')
            if not isinstance(p, dict):
                add('COLUMN_PHOTOGRAPHY_REQUIRED', where)
                continue
            allowed = GRAPHIC_PHOTO_FIELDS if graphic else PHOTO_FIELDS
            if set(p) - allowed:
                add('COLUMN_PHOTOGRAPHY_UNKNOWN_FIELD', where, ','.join(sorted(set(p) - allowed)))
            missing = [k for k in (('composition',) if graphic else (() if remake_contract.transfer(shot) else REQUIRED_FIELDS)) if k not in p]
            if missing:
                add('COLUMN_CAMERA_FIELDS_REQUIRED', where, ','.join(missing))
            for field in NUMERIC_FIELDS:
                if field in p and not (remake_contract.transfer(shot) and p[field] is None) and not _positive(p[field]):
                    add('COLUMN_CAMERA_NUMBER_INVALID', where, field + ' must be finite, positive, non-boolean')
            for field in ('camera_pos', 'camera_angle', 'dof'):
                if field in p and not (remake_contract.transfer(shot) and p[field] is None) and not _text(p[field]):
                    add('COLUMN_CAMERA_TEXT_REQUIRED', where, field)
            comp = p.get('composition')
            if isinstance(comp, list):
                if not comp or not all(_text(x) for x in comp):
                    add('COLUMN_COMPOSITION_INVALID', where)
                elif len(set(x.strip() for x in comp)) != len(comp):
                    add('COLUMN_COMPOSITION_DUPLICATE', where)
            elif not _text(comp) and not remake_contract.transfer(shot):
                add('COLUMN_COMPOSITION_INVALID', where)
            if 'camera_note' in p and not isinstance(p['camera_note'], str):
                add('COLUMN_CAMERA_NOTE_INVALID', where)
            unknown = shot.get('motion') == 'unknown' or any(p.get(k) is None for k in ('body', 'optics', 'time_mode'))
            for code in _motion_errors(shot, source=unknown and remake_contract.current_author_camera(project, shot, root)):
                add(code, where)
            review = p.get('design_review')
            if (not isinstance(review, dict) or review.get('status') != 'reviewed'
                    or not _text(review.get('reviewer')) or not _text(review.get('reason'))
                    or review.get('subject_sha256') != design_subject(shot, items, sound_context=sound_context)):
                add('COLUMN_DESIGN_REVIEW_REQUIRED_OR_STALE', where,
                    'Current human adoption is required; structural checks cannot verify semantics')
    for group, spans in graphic_groups.items():
        if not spans:
            add('COLUMN_GRAPHIC_LITERAL_REQUIRED', str(group), 'Source text graphic requires at least one exact literal; later hold/fade phases need no new literal')
    return result


def propose(project, resources, batch):
    """One candidate patch plan. No fact mutation, application, or self-review."""
    items = _items(resources)
    entries = []
    for seg in batch.get('segments', []):
        for index, shot in enumerate(seg.get('shots', [])):
            p = copy.deepcopy(shot.get('photography', {}))
            p = p if isinstance(p, dict) else {}
            gaps, provenance = [], {'old_framing': shot.get('framing'), 'old_camera': shot.get('camera'),
                                    'preserved_facts': ['space', 'picture', 'continuity', 'framing', 'camera'],
                                    'numeric_candidates': 'Shot-size heuristic; human choice required, not physical ground truth'}
            env = copy.deepcopy(shot.get('environment'))
            if env is None:
                scenes = [rid for rid in _bound_ids(shot)
                          if items.get(rid, {}).get('kind') == 'scene' and items[rid].get('selection') == 'adopted']
                if len(scenes) == 1:
                    env = {'kind': 'scene', 'resource_id': scenes[0],
                           'basis': 'Candidate from the unique adopted scene already bound to this shot; confirm scene and state'}
                    provenance['environment'] = 'unique_existing_shot_binding'
                else:
                    gaps.append('environment: ' + ('conflicting_scene_bindings' if scenes else 'missing_scene_binding'))
            proposed = None if remake_contract.transfer(shot) else SUGGESTED.get(shot.get('size'))
            if proposed:
                focal, aperture, dof, distance = proposed
                for k, value in {'lens_mm': focal, 'aperture': aperture, 'dof': dof,
                                 'camera_distance_m': distance, 'camera_height_m': 1.5}.items():
                    p.setdefault(k, value)
            elif not remake_contract.transfer(shot):
                gaps.append('camera: parameters need explicit design' if shot.get('size') in WIDE_SIZES
                            and project.get('config', {}).get('wide_shot_contract') == 'ordinary-wide/1'
                            else 'camera: unsupported size; parameters need design')
            for k in ('camera_pos', 'camera_angle'):
                if not remake_contract.transfer(shot) and not _text(p.get(k)):
                    gaps.append(k + ': concrete design required; not inferred from arbitrary viewpoint key')
            if not p.get('composition') and not remake_contract.transfer(shot):
                framing = shot.get('framing', '')
                choices = [x for x in ('过肩', '主观', '荷兰角', '前景遮挡', '对称', '三分', '居中', '框中框', '单人', '双人', '多人')
                           if isinstance(framing, str) and x in framing]
                p['composition'] = choices or ['常规构图']
                provenance['composition'] = 'keyword candidate only; human must preserve meaningful old framing facts'
            p['design_review'] = {'status': 'pending', 'reviewer': '', 'reason': '', 'subject_sha256': ''}
            changes = {'photography': p}
            if env is not None:
                changes['environment'] = env
            candidate = copy.deepcopy(shot)
            candidate.update(changes)
            p['design_review']['subject_sha256'] = design_subject(candidate, items,
                sound_context=segment_sound_context(project, batch, seg))
            entries.append({'target': str(seg.get('id', '?')) + '/shot%02d' % (index + 1),
                            'before_sha256': shot_subject(shot), 'set': changes, 'gaps': gaps,
                            'provenance': provenance, 'requires_human_review': True})
    return {'schema': 'columns166-plan/1', 'workflow_contract_version': VERSION,
            'semantic_verified_by_tool': False, 'entries': entries}
