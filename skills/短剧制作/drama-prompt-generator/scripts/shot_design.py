"""Ten-column authoring choices, their structural checks and actual display text."""

import copy
import json
import math
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

import column_contract as columns
from production_contract import source_interruption, TERMINAL_DASH
import remake_contract
import reference_text
import text_contract
from workflow_contract import dialogue_only, finite_number, generic_review_reason, specific_transition

CONTRACT = 'ten-column/1'
BASIS = frozenset(('action', 'gaze', 'sound', 'visual', 'none'))
OVER_VIEWS = {'over_shoulder': '肩', 'over_waist': '腰', 'over_hip': '胯'}
VOICE_PHASES = ('point', 'start', 'continue', 'end')
EFFECT_SLOTS = ('scene', 'cut', 'accent')
PHASE_TEXT = {'start': '响起', 'continue': '持续', 'end': '收束'}
ANGLE_DIRECTION = {'top_down': 'down', 'high_angle': 'down', 'eye_level': 'level',
                   'low_angle': 'up', 'worms_eye': 'up'}
DECLARED_DIRECTION = {'俯视': 'down', '俯拍': 'down', '高位俯拍': 'down', '平视': 'level',
                      '仰视': 'up', '仰拍': 'up', '低位仰拍': 'up', '虫视': 'up',
                      '顶视': 'down', '鸟瞰': 'down'}
DIRECTION_TERM = re.compile(r'(?<![不非])(?:俯拍|俯视|仰拍|仰视|平视|鸟瞰|顶视|虫视)')
SPOKEN_QUOTE = re.compile(r'[“「『«"]([^”」』»"\r\n]+)[”」』»"]')


def _angle_direction(text):
    if not isinstance(text, str):
        return None
    matched = {DECLARED_DIRECTION[term] for term in DIRECTION_TERM.findall(text)}
    return matched.pop() if len(matched) == 1 else None
RELATION_BASIS = {'action_match': 'action', 'object_handoff': 'action', 'gaze_match': 'gaze',
                  'j_cut': 'sound', 'l_cut': 'sound', 'sound_bridge': 'sound'}
RELATION_BASIS_LABELS = {'action': '动作', 'gaze': '目线', 'sound': '声音'}


def enabled(project):
    config = project.get('config') if isinstance(project, dict) else None
    if not isinstance(config, dict) or 'shot_design_contract' not in config:
        return False
    if config['shot_design_contract'] != CONTRACT:
        raise ValueError('SHOT_DESIGN_CONTRACT_UNKNOWN')
    return True


@lru_cache(maxsize=1)
def _library():
    path = Path(__file__).resolve().parents[1] / 'references' / 'shot-options.json'
    return json.loads(path.read_text(encoding='utf-8-sig'))


def options(domain=None):
    """Return the actual options, without allowing callers to modify the cache."""
    index = _library()
    if domain is not None:
        if not isinstance(domain, str) or domain not in index:
            raise ValueError('SHOT_OPTIONS_DOMAIN_UNKNOWN: ' + str(domain))
        index = index[domain]
    return copy.deepcopy(index)


def _entry(domain, value):
    return _library()[domain].get(value) if isinstance(value, str) else None


def _name(domain, value):
    entry = _entry(domain, value)
    return entry['label'] if entry else ''


def transition_supports_visual(kind):
    return 'visual' in (_entry('transition', kind) or {}).get('basis', [])


def preferred_transition(kind):
    return (_entry('transition', kind) or {}).get('priority') == '常用'


def _text(value):
    return isinstance(value, str) and bool(value.strip()) and all(ord(c) >= 32 for c in value)


def _positive(value):
    return finite_number(value) and value > 0


def _specific(value):
    return _text(value) and not generic_review_reason(value)


def _photo(shot):
    value = shot.get('photography')
    return value if isinstance(value, dict) else {}


def _reference_rows(names, items):
    refs = {}
    for rows in (names, items):
        if isinstance(rows, dict):
            entries = rows.items()
        elif isinstance(rows, list):
            entries = ((row.get('id'), row) for row in rows if isinstance(row, dict))
        else:
            continue
        for key, row in entries:
            if not isinstance(row, dict):
                continue
            identity = row.get('entity_id') or key
            for alias in (key, row.get('id'), identity, row.get('code'), row.get('name')):
                if _text(alias):
                    refs[alias] = identity
    return refs


def _unknown_codes(value, refs):
    if not _text(value):
        return []
    try:
        return [code for code in reference_text.authored_resource_codes(value) if code not in refs]
    except reference_text.LiteralBoundaryError:
        return []  # The original literal-boundary check still reports malformed text.


def _view_errors(shot, design, refs, has_context):
    view = design.get('view')
    if not isinstance(view, dict) or not _entry('view', view.get('kind')):
        return [('SHOT_VIEW_INVALID', '选择镜头库中的机位观察关系')]
    kind = view['kind']
    anchor, target, foreground = (view.get(k) for k in ('anchor', 'target', 'foreground'))
    errors = []
    if kind != 'third_person' and not all(_specific(x) for x in (anchor, target)):
        errors.append(('SHOT_VIEW_ANCHOR_REQUIRED', '指定参照人及实际观察目标'))
    if has_context:
        for field in ('anchor', 'target', 'foreground'):
            if _unknown_codes(view.get(field), refs):
                errors.append(('SHOT_VIEW_REFERENCE_UNKNOWN', field))
    if kind in OVER_VIEWS:
        if not _specific(foreground) or OVER_VIEWS[kind] not in foreground:
            errors.append(('SHOT_VIEW_FOREGROUND_REQUIRED', '实际前景须包含所选视角对应的身体部位'))
        if has_context and _text(anchor):
            entity = refs.get(anchor, anchor)
            visibility = shot.get('visibility')
            declared_offscreen = visibility.get('offscreen_ids') if isinstance(visibility, dict) else None
            if isinstance(declared_offscreen, list) and entity in declared_offscreen:
                errors.append(('SHOT_VIEW_FOREGROUND_OFFSCREEN', '声明画外的参照人不能构成当前镜头前景'))
    if kind == 'pov':
        eye = view.get('eye_height_m')
        camera = _photo(shot).get('camera_height_m')
        if not _positive(eye):
            errors.append(('SHOT_POV_EYE_HEIGHT_REQUIRED', '记录观察者实际眼位'))
        elif _positive(camera) and not math.isclose(camera, eye, rel_tol=0, abs_tol=1e-6):
            errors.append(('SHOT_POV_EYE_HEIGHT_MISMATCH', '机位高须与声明的主观视角眼高一致'))
    return errors


def _transition_errors(shot, value, project):
    relation = _photo(shot).get('relation')
    if value is None and relation in ('opening', 'continue'):
        return []
    if not isinstance(value, dict) or not _entry('transition', value.get('kind')):
        return [('SHOT_TRANSITION_KIND_REQUIRED', '选择实际转场方式')]
    kind = value['kind']
    if relation in ('opening', 'continue'):
        return [] if relation == kind else [('SHOT_TRANSITION_RELATION_MISMATCH', kind)]
    if kind in ('opening', 'continue'):
        return [('SHOT_TRANSITION_RELATION_MISMATCH', kind)]
    errors = []
    names = {_name('transition', key) for key in _library()['transition']}
    if dialogue_only(project) and any(text_contract.post_narration_directive(value.get(key))
                                      for key in ('instruction', 'exit', 'entry')):
        errors.append(('POST_NARRATION_GENERATION_DIRECTIVE', '切镜的声音连接须来自本镜可生成的实际声音'))
    if any(not _specific(value.get(k)) or value[k].strip(' 。；：，') in names
           for k in ('instruction', 'exit', 'entry')):
        errors.append(('SHOT_TRANSITION_ENDPOINTS_REQUIRED', '切镜须交代真实切出、接入和做法'))
    basis = value.get('basis')
    allowed = BASIS | {'reveal'} if dialogue_only(project) else BASIS
    if (not isinstance(basis, list) or not basis
            or any(not isinstance(x, str) or x not in allowed for x in basis)
            or len(set(basis)) != len(basis) or 'none' in basis and basis != ['none']):
        errors.append(('SHOT_TRANSITION_BASIS_INVALID', '标明动作、视线、声音、视觉承接或确为无承接'))
    elif 'visual' in basis and not transition_supports_visual(kind):
        errors.append(('SHOT_TRANSITION_VISUAL_BASIS_INVALID', kind))
    else:
        required = 'visual' if transition_supports_visual(kind) else RELATION_BASIS.get(kind)
        if required is not None and required not in basis or basis == ['none'] and kind != 'hard_cut':
            errors.append(('SHOT_TRANSITION_KIND_BASIS_MISMATCH', kind))
    pair = value.get('pair')
    if pair is not None and (not isinstance(pair, dict) or
                             any(not _specific(pair.get(k)) for k in ('direction', 'exit', 'entry'))):
        errors.append(('SHOT_TRANSITION_PAIR_INCOMPLETE', '明确设计的双端运动、方向与出入画'))
    return errors


def _sound_errors(design, known_units, refs, has_context, *, source_transfer=False):
    vocal = design.get('vocal', [] if source_transfer else None)
    effects = design.get('effects', [] if source_transfer else None)
    if not isinstance(vocal, list) or not isinstance(effects, list):
        return [('SHOT_SOUND_LISTS_REQUIRED', '人声与动物声、音效分别填写列表；本镜无该类则填写空列表')]
    errors = []
    spoken_events, spoken_sounds, vocal_claims = set(), set(), set()
    for row in vocal:
        if (not isinstance(row, dict) or
                not all(_text(row.get(k)) for k in ('source', 'source_id', 'sound', 'when'))):
            errors.append(('SHOT_VOCAL_SOURCE_REQUIRED', '写明无词人声或动物声的指向、声音与时间'))
            continue
        source, source_id, sound, when = (row[k] for k in ('source', 'source_id', 'sound', 'when'))
        phase, event = row.get('phase'), row.get('event')
        if phase not in VOICE_PHASES or (phase != 'point' and not _text(event)):
            errors.append(('SHOT_VOCAL_PHASE_INVALID', sound))
        if has_context and _unknown_codes(source, refs):
            errors.append(('SHOT_VOCAL_ACTOR_UNKNOWN', source))
        if known_units is not None:
            unit = known_units.get(source_id)
            if not isinstance(unit, dict):
                errors.append(('SHOT_VOCAL_SOURCE_ID_UNKNOWN', source_id))
            elif unit.get('type') in ('dialogue', 'offscreen', 'vo', 'os'):
                raw_text = unit.get('text')
                if _text(raw_text):
                    trim = ' “”「」『』«»"¿?¡!。'
                    original = raw_text.strip(trim).casefold()
                    utterance = sound.strip(trim).casefold()
                    quotes = (value.strip(trim).casefold() for value in SPOKEN_QUOTE.findall(sound))
                    if utterance == original or any(value and value in original for value in quotes):
                        errors.append(('SHOT_VOCAL_SPOKEN_WORDS_IN_NONSPEECH', source_id))
        if _text(event):
            spoken_events.add(event)
        spoken_sounds.add((sound.strip(), when.strip()))
        claim = (source, sound.strip(), when.strip(), phase if isinstance(phase, str) else None)
        if claim in vocal_claims:
            errors.append(('SHOT_VOCAL_DUPLICATED', sound))
        vocal_claims.add(claim)

    used = set()
    for row in effects:
        if (not isinstance(row, dict) or row.get('slot') not in EFFECT_SLOTS
                or not all(_text(row.get(k)) for k in ('sound', 'when'))):
            errors.append(('SHOT_SFX_SLOT_INVALID', '场内、切镜或剧情强调音效须写具体声音和入点'))
            continue
        kind, phase, event = row.get('kind'), row.get('phase', 'point'), row.get('event')
        if kind is None and row['slot'] != 'scene' and not source_transfer:
            errors.append(('SHOT_SFX_OPTION_REQUIRED', '已有切镜和剧情强调的音效选型，请选库项并写实际发生点。'))
        elif kind is not None and not _entry('sfx', kind):
            errors.append(('SHOT_SFX_OPTION_UNKNOWN', str(kind)))
        if phase not in VOICE_PHASES or (phase != 'point' and not _text(event)):
            errors.append(('SHOT_SFX_PHASE_INVALID', row['sound']))
        sound = (row['sound'].strip(), row['when'].strip())
        if sound in spoken_sounds or _text(event) and event in spoken_events:
            errors.append(('SHOT_VOCAL_DUPLICATED_IN_SFX', row['sound']))
        if sound in used:
            errors.append(('SHOT_SFX_DUPLICATED', row['sound']))
        used.add(sound)
    return errors


_LETTERS = r'[A-Za-zÀ-ÖØ-öø-ÿĀ-ž]'
_WORD = rf'{_LETTERS}(?:{_LETTERS}|[\u0300-\u036f])*(?:[’\'-]{_LETTERS}(?:{_LETTERS}|[\u0300-\u036f])*)*'
_WORDS = re.compile(_WORD)
_TERM = rf'(?:[“「『«"][^”」』»"\r\n]+[”」』»"]|{_WORD}(?:\s+{_WORD})*)'
_TERMS = rf'(?P<terms>{_TERM}(?:\s*(?:和|与|以及|、)\s*{_TERM})*)'
_ACCENT_PREFIX = re.compile(r'(?:重读|重音(?:落在|给|放在)|落重(?:在|到)|加重|咬清(?:楚)?|读清(?:楚)?)\s*'+_TERMS)
_ACCENT_AFTER = re.compile(r'(?:^|本镜|当镜|本声片|在|把|让)\s*'+_TERMS+
    r'\s*(?:上|略|稍|要|应)?(?:着力|加重|落重|重读|读重|咬清(?:楚)?|读清(?:楚)?|发清楚|轻重分明|收下去|不含糊)\s*$')
_NONLOCAL_CUE = re.compile(r'整句|全句|整段|(?:上|下|前|后)(?:一)?镜|后半句|下句')
_NEGATED_CUE = re.compile(r'(?:不(?:要|用|需要?|必|宜|应|能|是(?:要)?)?|别|勿|避免|无需|未|并非|提及|提到|例如|比如)(?:再|刻意|特意|去|把|将|在|让)*\s*$')
_CUE_BOUNDARY = re.compile(SPOKEN_QUOTE.pattern+r'|[，,；;。！？\n]')
_TAIL_CUE = re.compile(r'(?:尾词|句尾|最后一词)(?:落(?:得)?干净|干净收住|落稳|收干净)')
_TRANSLATED_CUE = re.compile(r'把([\u4e00-\u9fff]{2,24}?)的(?:事实|意思|内容)(?:压|说|交代)清楚')
_DEFAULT_PERFORMANCE = re.compile(r'自然清楚[，,\s]+保持本次动作中的语气和气口')


def _word_key(word):
    return unicodedata.normalize('NFC', word).casefold().replace('’', "'")


def _local_cue(clause, match):
    prefix = re.split(r'但(?:是)?|不过|然而', clause[:match.start()].rstrip(' “「『«"'))[-1]
    local = r'本镜|当镜|本声片'
    scope = '' if match[0].startswith(('本镜','当镜','本声片')) else re.split(local, prefix)[-1]
    return not _NONLOCAL_CUE.search(scope) and not _NEGATED_CUE.search(re.sub(local, '', prefix))


def _emphasis_terms(clause):
    for pattern in (_ACCENT_PREFIX, _ACCENT_AFTER):
        for match in pattern.finditer(clause):
            if _local_cue(clause, match):
                for term in re.finditer(_TERM, match['terms']):
                    yield term[0].strip(' “「『«"”」』»')


def _cue_clauses(performance):
    start = 0
    for match in _CUE_BOUNDARY.finditer(performance):
        if match[1] is None:
            yield performance[start:match.start()], match[0]
            start = match.end()
    yield performance[start:], ''


def _word_placement(term, raw, start, end):
    """Compare whole source tokens and their original offsets, including clitics and partial words."""
    target = [_word_key(m[0]) for m in _WORDS.finditer(term)]
    if not target:
        return ('inside' if term in raw[start:end] else 'outside' if term in raw else 'unknown'), ''
    words = list(_WORDS.finditer(raw))
    keys = [_word_key(m[0]) for m in words]
    locations = [(m.start(), words[i+len(target)-1].end()) for i,m in enumerate(words)
                 if keys[i:i+len(target)] == target]
    if any(start <= a and b <= end for a,b in locations):
        return 'inside', ''
    if any(a < end and b > start for a,b in locations):
        return 'partial', ''
    # Different spellings may be an infinitive with an attached pronoun. Never certify identical words from a stem.
    if len(target) == 1 and target[0].endswith(('ar','er','ir')):
        clitic = re.compile(re.escape(target[0]) + r'(?:me|te|se|nos|os|les?|los?|las?){1,2}')
        for word,key in zip(words,keys):
            if clitic.fullmatch(key) and (not locations or word.start() < end and word.end() > start):
                return 'related', word[0]
    return ('outside' if locations else 'unknown'), ''


def _performance_findings(shot, known_units):
    errors, review = [], []
    speeches = shot.get('speech')
    for speech in speeches if isinstance(speeches, list) else []:
        if not isinstance(speech, dict):
            continue
        performance = speech.get('performance')
        if not isinstance(performance, str):
            continue
        if '克制' in performance:
            errors.append(('SHOT_PERFORMANCE_VAGUE_EMOTION', '写实际情绪及说法，避免使用「克制」'))
        unit_id = speech.get('unit_id')
        unit = known_units.get(unit_id) if known_units is not None and isinstance(unit_id, str) else None
        raw = unit.get('text') if isinstance(unit, dict) else None
        a, b = speech.get('start'), speech.get('end')
        if not isinstance(raw, str) or type(a) is not int or type(b) is not int or not 0 <= a < b <= len(raw):
            continue
        part = raw[a:b]
        general_scope = False
        for clause, separator in _cue_clauses(performance):
            if re.search(r'本镜|当镜|本声片', clause):
                general_scope = False
            elif re.search(r'(?:整句|全句|整段)(?:的)?(?:演法|说法|语气|重音)|^(?:整句|全句|整段)(?:用|按|以)', clause):
                general_scope = True
            if general_scope:
                general_scope = separator in ('，', ',')
                continue
            for term in dict.fromkeys(_emphasis_terms(clause)):
                if not term:
                    continue
                place, source_form = _word_placement(term, raw, a, b)
                detail = f'演法指定「{term}」，本声片为「{part.strip()}」。'
                if place == 'outside':
                    errors.append(('SHOT_PERFORMANCE_ACCENT_OUTSIDE_SLICE', detail))
                elif place != 'inside':
                    if source_form:
                        detail += f'原句有「{source_form}」。'
                    review.append(('SPEECH_SLICE_DIRECTION_REVIEW', detail+'核实际词形、词界或所指原词。'))
            if a or b < len(raw):
                tail = _TAIL_CUE.search(clause)
                if (tail and _local_cue(clause, tail) and raw[b:].strip() and
                        not re.search(r'[.!?…。！？][”»"\s]*$', part.rstrip())):
                    review.append(('SPEECH_SLICE_DIRECTION_REVIEW', f'演法「{clause.strip()}」，本声片止于「{part.strip()}」，核是否确到句尾。'))
                match = _TRANSLATED_CUE.search(clause)
                if match and _local_cue(clause, match) and not re.search(r'[\u4e00-\u9fff]', raw):
                    review.append(('SPEECH_SLICE_DIRECTION_REVIEW', f'对照本声片「{part.strip()}」，核所指含义「{match[1]}」落在哪个原词。'))
    return errors, review


# Compare only facts the author actually declared. A semantic concern remains an
# editorial question even when a camera label or a room name suggests a mismatch.
_FRAME_PAIR = re.compile(r'起幅[：:]\s*([^；;\n]+)[；;]\s*落幅[：:]\s*([^；;\n]+)')
_NEW_LANDING = re.compile(r'(?:镜头|摄影机|画幅)(?:由|从)([^，。；]{1,55}?)(?:上摇|下摇|左摇|右摇|横摇|移镜)(?:并)?(?:落在|落到|停在|摇至|至|到)([^，。；]{1,55})')
_POV_CAMERA = re.compile(r'^(?:(?:从)?C[0-9]+(?:的)?(?:主观视角|视角)|第一人称(?:主观)?镜头|主观视点镜头)', re.I)
_CAMERA_DECLARATION = re.compile(r'^(高角度|低角度|平视|俯拍|仰拍|顶拍)(?:远景|全景|中远景|中近景|中景|近景|特写|机位|镜头|[，、；\s]|$)')
_POSITION_TILT = re.compile(r'^(?:略|稍|微)(俯|仰)(?:到|向|看(?:向)?|拍(?:向)?)[^，。；]+')
_SHOULDER_POSITION = re.compile(r'(?:^|[，；、])\s*(?:在|从|越过|贴着)?([^，。；、]{1,24}?)(?:的)?(?:近侧|一侧|远侧|侧后)?肩(?:后|外|背侧)')
_CAMERA_POSITION = {'高角度': 'down', '低角度': 'up', '平视': 'level', '俯拍': 'down', '仰拍': 'up', '顶拍': 'down'}
_UNNAMED_VOCAL = re.compile(r'(?:(?:一口|一声|一阵|一缕|几声|很轻|轻微|微弱|轻|急促|短促|吃力|虚弱|沉重|很弱|断续|压低|自然|很|的|人物|有人|男子|女人|男人|孩子|女孩|男孩|对方|背景人群|观众|动物|小狗|小猫))*')
_VOICE_SOUND = re.compile(r'(?P<source>.*?)(?:的)?(?:自然|突然|低低的|轻微|轻轻的|急促|短促)?(?:笑声|啜泣声|哭声|喘息(?:声)?|抽泣(?:声)?|呼吸(?:声)?|鼻息(?:声)?|吸气声|呼气声|呜咽(?:声)?|犬吠(?:声)?|猫叫声)(?:延续|渐弱|轻响|轻轻一声|一声|很轻|轻轻响起)?')
_ROOMS = re.compile(r'客餐厅|客厅|餐厅|厨房|卧室|洗手间|浴室|阳台|走廊|楼道|园门|校门|教室|办公室')
_ROOM_PLACEMENT = re.compile(fr'(?:^(?:日间|夜间|清晨|傍晚)?|(?<![不没非])在|位于)({_ROOMS.pattern})')
_LATER_CUT = re.compile(r'[；;。]\s*(?:随后|下一镜)\s*(?:省时)?\s*切')
_QUIET = re.compile(r'低声|小声|轻声|悄声|耳语|压低(?:了)?(?:嗓音|声音|音量)|气声|whisper|quietly|softly', re.I)


def _row_index(rows):
    if isinstance(rows, dict):
        return rows
    return {r['id']: r for r in rows or [] if isinstance(r, dict) and isinstance(r.get('id'), str)}


_SOURCE_POV = re.compile(r'^[\s【\[]*[^，。；：:\[【]{1,45}?(?:视角|主观镜头|\bPOV)\s*[：:]', re.I)


_FRAMING_SCOPE = re.compile(r'入画|同框|画内|画外|画幅|取景|(?:从|由).+(?:到|至)|in frame|frame includes', re.I)


def _camera_phrase(text):
    return re.sub(r'\s+', '', text).strip('，。；、？！：,.!?;:（）()【】[]“”"')


def _camera_findings(shot, design, units, errors, review):
    p = _photo(shot)
    pos = str(p.get('camera_pos') or '').strip()
    framing = str(design.get('framing') or '').strip()
    focus = str(design.get('focus') or '').strip()
    picture = str(shot.get('picture') or '')
    view = design.get('view') or {}
    if isinstance(view, dict) and view.get('kind') == 'third_person' and any(_POV_CAMERA.match(s) for s in (pos, framing)):
        if re.search(r'过肩|越肩|肩后|肩侧|肩前景', pos + framing):
            review.append(('SHOT_ADAPTED_POV_REVIEW', f'过肩或肩后设计请核是否保住指定人物的观察目标：{framing}'))
        else:
            errors.append(('SHOT_OBJECTIVE_POV_CONFLICT', f'机位或取景明确指定人物视角，选型却写第三人称：{pos} / {framing}'))
    if isinstance(view, dict) and view.get('kind') != 'pov':
        for uid in shot.get('action_ids') or []:
            unit = units.get(uid) or {}
            source = next((s for s in (unit.get('text_zh'), unit.get('text')) if isinstance(s, str) and _SOURCE_POV.match(s)), None)
            if source:
                review.append(('SHOT_SOURCE_POV_REVIEW', f'源动作 {uid} 明确指定视角：{source}；核本镜主观、过肩或反应设计保留的实际观察信息。'))
    framed = _camera_phrase(framing)
    if _FRAMING_SCOPE.search(framing) and framed == _camera_phrase(focus):
        review.append(('SHOT_FRAMING_FOCUS_COPY_REVIEW', f'取景范围和焦点逐字相同：“{framing}”／“{focus}”。核焦点能否指认具体需清楚的部位。'))
    angle_words = {_camera_phrase(v) for v in (str(p.get('camera_angle') or ''), _name('angle', design.get('angle')) or '')}
    repeated = next((part for part in re.split(r'[，,；;、。]', pos)
                     if _camera_phrase(part) and _camera_phrase(part) in angle_words), None)
    if repeated:
        review.append(('SHOT_CAMERA_ANGLE_REPEAT_REVIEW', f'机位重复写角度短语“{repeated.strip()}”，核实际复制文是否需要两次。'))
    declared = _angle_direction(p.get('camera_angle'))
    for value in [*re.split(r'[，,；;、。]', pos), framing]:
        explicit = _CAMERA_DECLARATION.match(value.strip())
        tilt = _POSITION_TILT.match(value.strip())
        direction = _CAMERA_POSITION[explicit[1]] if explicit else ({'俯':'down','仰':'up'}[tilt[1]] if tilt else None)
        if declared and direction and direction != declared:
            errors.append(('SHOT_FRAMING_ANGLE_CONFLICT', f'明确的机位角度与拍向冲突：{value.strip()} / {p["camera_angle"]}'))
            break
    if isinstance(view, dict) and view.get('kind') == 'over_shoulder':
        shoulder = _SHOULDER_POSITION.search(pos)
        if shoulder:
            owner = shoulder[1].strip()
            if re.fullmatch(r'C[1-9]\d*', owner):
                # An explicit compact code names the physical shoulder in this position.
                anchor = view.get('anchor')
                if isinstance(anchor,str) and re.fullmatch(r'C[1-9]\d*', anchor) and owner != anchor:
                    errors.append(('SHOT_OVER_SHOULDER_ANCHOR_CONFLICT', f'选型以{anchor}为过肩参照，机位实际却在{owner}肩后或肩外。'))
            else:
                review.append(('SHOT_OVER_SHOULDER_AXIS_REVIEW', f'过肩参照是{view.get("anchor")}，核机位文字「{shoulder[0].strip()}」的肩与入画前景是否同属一人。'))
    if re.fullmatch(r'(?:由|从)[^，。；]{1,40}(?:俯看|仰看|望去|往下看|往上看)', focus):
        review.append(('SHOT_FOCUS_TARGET_REVIEW', f'焦点只写观看位置或方向，请指认观众看见的主体：{focus}'))
    pair = _FRAME_PAIR.search(str(p.get('camera_note') or ''))
    if pair and p.get('body') not in ('fixed', None) and pair[1].strip() == pair[2].strip():
        landing = _NEW_LANDING.search(picture)
        if landing and landing[1].strip() != landing[2].strip() and landing[2].strip() not in pair[2]:
            errors.append(('SHOT_DECLARED_MOVE_LANDING_MISSING', f'画面明确由{landing[1]}移至{landing[2]}，起幅和落幅却使用同一句，未交代该落点：{pair[2]}'))
        else:
            review.append(('SHOT_MOVING_FRAME_COPIED_REVIEW', f'运动镜的起幅和落幅完全相同。核稳跟对象、相对背景或镜末可见变化：{pair[2]}'))
    visible = shot.get('visible_ids')
    if isinstance(visible, list) and len(visible) < 2 and re.search(r'双人(?:中近景|近景|中景|全景)|两(?:侧人物|人)同框', pos + '；' + framing):
        review.append(('SHOT_VISIBLE_COUNT_REVIEW', f'双人取景与实际入镜登记需核是否含匿名群体、反射或画外说明：{visible} / {pos}'))


def _rooms(text):
    return set(_ROOMS.findall(text.replace('客餐厅', '客厅、餐厅')))


def _declared_shot_room(shot, items):
    env = shot.get('environment')
    if not isinstance(env, dict):
        return None
    space = _LATER_CUT.split(str(shot.get('space') or ''), maxsplit=1)[0]
    places = set(_ROOM_PLACEMENT.findall(space))
    if env.get('kind') == 'scene':
        item = items.get(env.get('resource_id')) or {}
        registered = set(_ROOMS.findall(str(item.get('name') or '')))
        if not places:
            places = registered
        elif registered and places.isdisjoint(registered):
            return None
    return next(iter(places)) if len(places) == 1 else None


def _room_findings(shot, previous, items, review):
    env = shot.get('environment')
    if not isinstance(env, dict):
        return
    if env.get('kind') == 'scene':
        item = items.get(env.get('resource_id')) or {}
        label = str(item.get('name') or '') if isinstance(item, dict) else ''
        space = str(shot.get('space') or '')
        registered, staging = _rooms(label), _rooms(space)
        if registered and staging and registered.isdisjoint(staging):
            review.append(('SHOT_LOCATION_ASSET_REVIEW', f'场景资源名称写“{label}”，站位写“{space}”。核实际机位所在房间与被观看位置。'))
        elif not staging and previous and previous.get('environment') == env:
            prior_rooms = _rooms(str(previous.get('space') or ''))
            if registered and prior_rooms and prior_rooms.isdisjoint(registered) and shot.get('continuity', {}).get('mode') == 'continuous':
                review.append(('SHOT_LOCATION_CARRY_REVIEW', f'本镜连续沿用“{label}”；前镜站位写“{previous["space"]}”。请连读两镜核本镜实际处所。'))
    if previous and isinstance(previous.get('environment'), dict):
        prior_room, room = _declared_shot_room(previous, items), _declared_shot_room(shot, items)
        mode = shot.get('continuity', {}).get('mode')
        original = previous['environment']
        distinct_assets = (original.get('kind') == env.get('kind') == 'scene'
                           and original.get('resource_id') != env.get('resource_id'))
        if prior_room and room and ((mode == 'continuous' and prior_room != room)
                                   or (mode == 'scene_change' and prior_room == room and not distinct_assets)):
            review.append(('SHOT_LOCATION_BOUNDARY_REVIEW',
                           f'实际站位从“{prior_room}”到“{room}”，登记方式为'
                           f'“{"连续" if mode == "continuous" else "换场"}”。对照两镜起落、场景和原稿说明真实接续。'))
            return
        labels = [str(s.get('environment', {}).get('label') or '') for s in (previous, shot)]
        if any(len(set(_ROOMS.findall(label))) > 1 for label in labels):
            review.append(('SHOT_COMBINED_LOCATION_BOUNDARY_REVIEW', f'地点描述覆盖多个位置。核前镜“{previous.get("picture", "")}”与本镜“{shot.get("picture", "")}”以及接续方式。'))


def _sound_findings(shot, design, names, items, units, errors, review):
    for effect in design.get('effects') or []:
        if not isinstance(effect, dict):
            continue
        sound = str(effect.get('sound') or '').strip().strip('。')
        match = _VOICE_SOUND.fullmatch(sound)
        if not match:
            continue
        source = match['source'].strip()
        actor_names = {str(name).casefold() for key, actor in names.items() if isinstance(actor, dict)
                       for name in (key, actor.get('name'), actor.get('name_zh'), actor.get('name_en'), *(actor.get('aliases') or []))
                       if isinstance(name, str) and name}
        actor_names.update(str(item.get('code') or '').casefold() for item in items.values()
                           if isinstance(item, dict) and item.get('kind') in ('character', 'animal') and item.get('code'))
        if source and source.casefold() in actor_names:
            errors.append(('SHOT_NAMED_VOCAL_IN_SFX', f'音效栏明确写了角色本人的无词发声“{sound}”，应归入人声与动物声。'))
        elif _UNNAMED_VOCAL.fullmatch(source):
            review.append(('SHOT_VOCAL_SFX_SOURCE_REVIEW', f'音效栏的“{sound}”需要辨明发声者、录音或物件来源。'))
    for speech in shot.get('speech') or []:
        if not isinstance(speech, dict):
            continue
        performance = str(speech.get('performance') or '')
        if _DEFAULT_PERFORMANCE.fullmatch(performance.strip(' \t\r\n。；，,.!！')):
            errors.append(('SHOT_PERFORMANCE_TEMPLATE', '本声片只写了统一占位演法。按原话和当下动作写实际说法。'))
        unit = units.get(speech.get('unit_id'), {})
        if unit.get('type') not in ('dialogue', 'offscreen'):
            continue
        picture = str(shot.get('picture') or '')
        tone = ' '.join(str(unit.get(k) or '') for k in ('tone', 'tone_zh', 'source_direction'))
        if (_QUIET.search(tone) or re.search(r'(?:轻声|小声|低声|悄声)(?:问|说|应)', picture)) and not _QUIET.search(performance):
            review.append(('SPEECH_QUIET_DELIVERY_REVIEW', f'源或画面明确写出声音轻重，核该句实际演法：{unit.get("id", "")} / {performance}'))
        if (speech.get('end') == len(str(unit.get('text') or ''))
                and TERMINAL_DASH.search(str(unit.get('text') or ''))
                and speech.get('sentence_ending') not in ('interrupted', 'trails_off')
                and source_interruption(unit.get('id'), units) is None):
            review.append(('SPEECH_ENDING_REVIEW', f'原话以长横线结束，需从原剧本判断打断、自停或其他读法：{unit.get("id", "")}'))


def creative_checks(shot, *, previous=None, names=None, items=None, known_units=None):
    """Inspect a submitted shot and its real predecessor. Review signals are never automatic failures."""
    errors, review = [], []
    design = shot.get('shot_design')
    if isinstance(design, dict) and not columns.source_graphic(shot) and not remake_contract.transfer(shot):
        item_map = _row_index(items)
        units = _row_index(known_units)
        _camera_findings(shot, design, units, errors, review)
        _room_findings(shot, previous, item_map, review)
        _sound_findings(shot, design, _row_index(names), item_map, units, errors, review)
        review.extend(_performance_findings(shot, units)[1])
        transition = design.get('transition')
        if isinstance(transition, dict):
            basis = transition.get('basis') or []
            exits_and_entries = f'对照切出“{transition.get("exit", "")}”与接入“{transition.get("entry", "")}”'
            if 'reveal' in basis:
                review.append(('CUT_REVEAL_FACT_REVIEW', exits_and_entries + '，指认观众新看见的事实。'))
            carried = '、'.join(label for key, label in RELATION_BASIS_LABELS.items() if key in basis)
            if transition.get('kind') == 'hard_cut' and carried:
                review.append(('CUT_HARD_CARRY_FACT_REVIEW', exits_and_entries + f'，核“{carried}”在实际正文两端如何承接。'))
        previous_speech = previous.get('speech') if isinstance(previous, dict) else None
        for old in previous_speech or []:
            for new in shot.get('speech') or []:
                if not isinstance(old, dict) or not isinstance(new, dict):
                    continue
                a, b = old.get('unit_id'), new.get('unit_id')
                if (a != b and all(units.get(k, {}).get('type') in ('dialogue', 'offscreen') for k in (a, b))
                        and _text(old.get('performance')) and old['performance'] == new.get('performance')):
                    review.append(('SPEECH_REUSED_DIRECTION_REVIEW', f'两个独立话轮 {a} 和 {b} 的演法完全相同，核两次说法各自的来源。'))
                    break
    return {'errors': errors, 'review': review}


def errors(shot, *, known_units=None, names=None, items=None, project=None, verified_transfer=None):
    """Return facts the format can check. Editorial/physical feasibility still needs review."""
    design = shot.get('shot_design')
    source_graphic, literal = columns.source_graphic(shot), remake_contract.transfer(shot)
    if literal and verified_transfer is False:
        return [('SHOT_TRANSFER_NOT_VERIFIED', '原镜须通过当前来源映射与观察记录核验')]
    if design is None and (source_graphic or literal):
        return []
    if not isinstance(design, dict):
        return [('SHOT_DESIGN_REQUIRED', '本镜需要十栏选型记录')]
    problems = []
    if not (source_graphic or literal):
        if not _entry('composition', design.get('composition')):
            problems.append(('SHOT_COMPOSITION_UNKNOWN', '从构图库选择实际类型'))
        angle = design.get('angle')
        if not _entry('angle', angle):
            problems.append(('SHOT_ANGLE_UNKNOWN', '从机位库选择实际拍向'))
        else:
            direction = _photo(shot).get('camera_angle')
            declared = _angle_direction(direction)
            if declared and angle in ANGLE_DIRECTION and declared != ANGLE_DIRECTION[angle]:
                problems.append(('SHOT_CAMERA_ANGLE_MISMATCH', '所选角度与声明的实际摄影拍向相冲突'))
        for field in ('framing', 'focus'):
            if not _specific(design.get(field)):
                problems.append(('SHOT_VISUAL_DETAIL_REQUIRED', field))
        if 'dutch' in design and type(design['dutch']) is not bool:
            problems.append(('SHOT_DUTCH_INVALID', '荷兰角作为单独角度选项'))
        if (angle == 'dutch' or design.get('dutch') is True) and _photo(shot).get('body') == 'roll':
            problems.append(('SHOT_DUTCH_ROLL_CONFLICT', '保持倾斜写荷兰角。实际画幅旋转写滚转并交代起幅。'))
        if 'time_term' in design and design['time_term'] != 'bullet_time':
            problems.append(('SHOT_TIME_TERM_INVALID', '复合时间选项使用库内术语'))
        for field in ('scene_state', 'time_detail'):
            if field in design and not _text(design[field]):
                problems.append(('SHOT_DESIGN_TEXT_INVALID', field))
    refs = _reference_rows(names, items)
    has_context = names is not None or items is not None
    if not (source_graphic or literal):
        problems.extend(_view_errors(shot, design, refs, has_context))
    protected = literal and verified_transfer is True
    if protected and 'transition' not in design:
        if _photo(shot).get('relation') == 'cut' and not specific_transition(shot.get('transition')):
            problems.append(('SHOT_SOURCE_CUT_CONNECTION_REQUIRED', '沿用原镜具体切出和接入'))
    else:
        problems.extend(_transition_errors(shot, design.get('transition'), project))
    if source_graphic and (design.get('vocal') or design.get('effects')):
        problems.append(('SOURCE_GRAPHIC_MUST_BE_SILENT', '源图文保留无声'))
    problems.extend(_sound_errors(design, known_units, refs, has_context, source_transfer=protected))
    problems.extend(_performance_findings(shot, known_units)[0])
    return problems


def sound_sequence_errors(shots, *, names=None, items=None):
    """Locate contradictions in declared event IDs. Unrepresented source audio is not guessed."""
    refs = _reference_rows(names, items)
    seen = {}
    problems = []
    for index, shot in enumerate(shots, 1):
        design = shot.get('shot_design')
        if not isinstance(design, dict):
            continue
        for category in ('vocal', 'effects'):
            rows = design.get(category)
            for row in rows if isinstance(rows, list) else []:
                if not isinstance(row, dict) or not _text(row.get('event')):
                    continue
                phase, event = row.get('phase', 'point'), row['event']
                if phase not in VOICE_PHASES:
                    continue
                source = row.get('source') if category == 'vocal' else row.get('slot')
                if not _text(source):
                    continue
                owner = (category, refs.get(source, source) if category == 'vocal' else source)
                previous = seen.get(event)
                if previous:
                    prior_owner, prior_phase = previous
                    if prior_owner != owner:
                        problems.append((index, 'SHOT_SOUND_EVENT_REASSIGNED', event))
                    elif phase in ('start', 'point'):
                        problems.append((index, 'SHOT_SOUND_EVENT_RESTARTED', event))
                    elif prior_phase in ('point', 'end'):
                        problems.append((index, 'SHOT_SOUND_EVENT_AFTER_END', event))
                seen[event] = (owner, phase)
    return problems


def transition_text(shot):
    design = shot.get('shot_design')
    if not isinstance(design, dict):
        return shot.get('transition', '')
    transition = design.get('transition')
    if transition is None:
        if remake_contract.transfer(shot) and shot.get('transition'):
            return shot['transition']
        return _name('transition', _photo(shot).get('relation')) or shot.get('transition', '')
    label = _name('transition', transition.get('kind'))
    instruction = transition.get('instruction', '')
    return label + '，' + instruction if instruction and not instruction.startswith(label) else instruction or label


def materialize(project, raw, *, known_units=None, names=None, items=None, verified_transfer=None):
    """Project ten-column author facts into the legacy construction text slots."""
    if not enabled(project):
        return raw
    problems = errors(raw, project=project, known_units=known_units, names=names, items=items, verified_transfer=verified_transfer)
    if problems:
        code, detail = problems[0]
        raise ValueError(f'{code}: {detail}')
    return dict(raw, sfx=sfx_text(raw), transition=transition_text(raw))


def _identity(value, identity_label):
    try:
        return identity_label(value) if identity_label else value
    except KeyError:
        # Codes and documented unnamed groups do not have a named-entity ID.
        return value


def lens_text(shot, identity_label=None):
    design = shot.get('shot_design')
    if not isinstance(design, dict) or columns.source_graphic(shot) or remake_contract.transfer(shot):
        return columns.lens_text(shot)
    p = shot['photography']
    view = design['view']
    read = _name('view', view['kind'])
    if view.get('anchor'):
        read += '，参照' + _identity(view['anchor'], identity_label)
    if view.get('target'):
        read += '，看向' + _identity(view['target'], identity_label)
    if view.get('foreground'):
        read += '，前景为' + view['foreground']
    angle = _name('angle', design['angle'])
    declared_angle = p['camera_angle']
    if declared_angle != angle and declared_angle not in angle:
        angle += '，' + declared_angle
    if design.get('dutch') and '荷兰角' not in angle:
        angle += '、荷兰角'
    camera = f"{p['camera_pos']}，{angle}，机位高约{p['camera_height_m']:g}m，距主体约{p['camera_distance_m']:g}m"
    optics = f"{design['focus']}，{p['lens_mm']:g}mm、f/{p['aperture']:g}、{p['dof']}"
    composition = _name('composition', design['composition'])
    composition_text = '＋'.join(p['composition'])
    if composition_text == design['framing']:
        composition_text = composition
    elif not composition_text.startswith(composition):
        composition_text = composition + '，' + composition_text
    parts = [shot['size'], composition_text, read, camera, design['framing'], optics]
    if p.get('camera_note'):
        parts.append(p['camera_note'])
    return '｜'.join(parts)


def motion_text(shot):
    text = columns.motion_text(shot)
    design = shot.get('shot_design')
    if not isinstance(design, dict) or columns.source_graphic(shot) or remake_contract.transfer(shot):
        return text
    text = re.sub(r'(^|[；（])焦点切换(?=[（）；]|$)', r'\1移焦', text)
    if design.get('time_term') == 'bullet_time':
        detail = design.get('time_detail')
        return text + '｜子弹时间' + ('（' + detail + '）' if detail else '')
    return text


def _sound_text(row):
    phase = PHASE_TEXT.get(row.get('phase'))
    sound = row['sound']
    if row.get('kind') == 'drum' and '鼓点' not in sound:
        sound = '鼓点，' + sound
    return f"{row['when']}，{sound}" + (f'（{phase}）' if phase else '')


def vocal_text(shot, identity_label=None):
    design = shot.get('shot_design')
    rows = design.get('vocal', []) if isinstance(design, dict) else []
    return '；'.join(_identity(row['source'], identity_label) + '：' + _sound_text(row) for row in rows) or '无'


def sfx_text(shot):
    design = shot.get('shot_design')
    if not isinstance(design, dict) or (remake_contract.transfer(shot) and not design.get('effects')):
        return shot.get('sfx') or '无'
    text = []
    for slot in EFFECT_SLOTS:
        rows = [_sound_text(row) for row in design.get('effects', []) if row['slot'] == slot]
        if rows:
            text.append(_name('sfx', slot) + '：' + '；'.join(rows))
    return '｜'.join(text) or '无'
