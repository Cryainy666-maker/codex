"""Embedded voice sample video design. Text checks are not listening evidence."""
import math
import re
import copy
import hashlib
from pathlib import Path

import column_contract as columns
import production_contract as camera
import reference_text
import text_contract
import prompt_presentation as presentation
from workflow_contract import voice_sample_items, production_language, spoken_language, shot_duration_allowed, narration_mouth, sound_rules, edit_transition
from workflow_contract import hashed, voice_sample_archived

LEGACY_CONTRACT = 'voice-video/1'
CONTRACT = 'voice-video/2'
CONTRACTS = (LEGACY_CONTRACT, CONTRACT)
TARGET_SECONDS = 6
MEDIA_MAX_SECONDS = 10
MODES = {'dialogue': '现场对白', 'offscreen': '画外现场对白', 'vo': 'VO', 'os': '内心OS'}
REVIEW_WARNINGS={'VOICE_VIDEO_STATIC_IDENTITY_NEEDS_REVIEW',
                 'VOICE_VIDEO_KNEE_POSTURE_REVIEW', 'VOICE_VIDEO_SOUND_SOURCE_REVIEW',
                 'VOICE_VIDEO_PROPS_ACTION_REVIEW'} | text_contract.NARRATION_MOUTH_WARNINGS


def template():
    return {'contract': CONTRACT, 'visual_resource_id': None, 'visual_description': '', 'variants': []}


def sample_duration_limit(item):
    return MEDIA_MAX_SECONDS if item.get('sample_contract') == CONTRACT else 4


def decoded_duration_matches(probe, duration):
    samples, rate = probe.get('samples'), probe.get('sample_rate')
    return (probe.get('measurement') == 'decoded_samples' and type(samples) is int and samples > 0
            and type(rate) is int and rate > 0 and abs(samples / rate - duration) <= 1e-6)


def texts(value, path='video'):
    """All new free text reaches the existing generated-text trust boundary."""
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, child in value.items():
            yield from texts(child, path + '.' + str(key))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from texts(child, path + '.' + str(index))


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _number(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def explicit_posture_change(text):
    for clause in re.split(r'[，,；;。！？]|但是|但|然而', text):
        for match in re.finditer(r'弯腰|俯身|屈膝|蹲下|坐下|抬膝', clause):
            prefix = clause[:match.start()]
            if not re.search(r'(?:没有|不|未|无|无需|避免|禁止)[^，,；;。！？]{0,6}$', prefix):
                return True
    return False


def visual(video, resources):
    item = voice_sample_items(resources).get(video.get('visual_resource_id'))
    return (item['code'] if _text(item.get('code')) else 'imageA', item) if item else ('imageA', None)


def visual_text(text, route, resources, names):
    from text_contract import image_work_note
    if image_work_note(text) or text_contract.WORK_SCOPE.search(text_contract._outside_literals(text)):
        raise ValueError('IMAGE_WORK_NOTE_IN_PROMPT:' + text)
    code,_=visual(route['design']['video'],resources)
    aliases={'imageA':{code}}
    known=[]
    for identity,person in names.items():
        for name in reference_text.identity_forms(person):
            known.append(name)
            if identity==route['entity_id']:aliases[name]={code}
    # Same-spelled entities cannot be merged by a sample's bare name.
    for identity,person in names.items():
        if identity!=route['entity_id']:
            for name in reference_text.identity_forms(person):aliases.pop(name,None)
    def fail(code,detail):raise ValueError(code+':'+detail)
    return reference_text.resolve_parts(text,aliases,known,fail)


def shot_texts(shot):
    """Check and render the identical final visual projection, including optics."""
    return dict(space=shot.get('space'),picture=shot.get('picture'),sfx=shot.get('sfx'),
        transition=shot.get('transition'),end_state=shot.get('continuity',{}).get('end_state')
            if isinstance(shot.get('continuity'),dict) else None,
        lens=columns.lens_text(shot),motion=columns.motion_text(shot))


def mouth_frame_claim(text):
    """Finite explicit positive crop claims, not a face/geometry classifier.

    Full-face or visible-mouth wording contradicts an explicitly offscreen mouth.
    Partial faces, negative instructions and protected source literals do not.
    """
    positive = re.compile(
        r'(?:面部|脸部|正脸)(?:(?:和|与|及|、)(?:肩部|双肩))?'
        r'(?:全部|完整|整体)(?:地|的)?(?:可见|入画|露出)|'
        r'(?:完整|全部|整个|整张)(?:的)?(?:面部|脸部|正脸)(?:清晰)?(?:可见|入画)|'
        r'(?:全脸|整张脸)(?:清晰)?(?:可见|入画)|'
        r'(?:口部|嘴部|嘴巴|嘴唇|双唇|口唇)(?:在画面内|在画内|在镜内)?'
        r'(?:清晰|清楚|完整|全部|完全)?(?:地)?(?:可见|入画|显露|露出)|'
        r'\b(?:(?:entire|whole|full)\s+face|mouth|lips)\s+'
        r'(?:(?:is|are|remains?)\s+)?(?:(?:clearly|fully)\s+)?(?:visible\b|in\s+frame\b)',
        re.I)
    actor = r'(?:(?:Image|C|A)[1-9]\d*|image[A-Za-z]+)'
    negative = re.compile(
        r'(?:不要求|无需|无须|不必|不要|禁止|不应|不能|不是|并非|不让|避免)'
        r'(?:(?:再|让|使|把|出现|呈现|拍到)\s*)*'
        r'\s*(?:' + actor + r'(?:的)?\s*)?$|'
        r"\b(?:do\s+not|don't|never|no|without|avoid)\s+"
        r"(?:(?:show(?:ing)?|keep(?:ing)?|make|allow)\s+)?"
        r"(?:(?:the|a|an)\s+|" + actor + r"(?:'s)?\s*)?$", re.I)
    negative_after = re.compile(
        r'^\s*(?:不是|并非)(?:本镜|该镜|本次)?(?:的)?(?:要求|目标|需要|安排|取景)|'
        r'^\s+(?:is|are)\s+not\s+(?:required|wanted|desired|intended)\b', re.I)
    try:
        parts = reference_text.literal_parts(text)
    except reference_text.LiteralBoundaryError:
        return False  # The shared text boundary already reports malformed literals.
    for protected, part in parts:
        if protected:
            continue
        for clause in re.split(r'[，,；;。.!?！？\n]|但(?:是)?|然而|\bbut\b|\bhowever\b', part, flags=re.I):
            for match in positive.finditer(clause):
                if not negative.search(clause[:match.start()]) and not negative_after.search(clause[match.end():]):
                    return True
    return False


def static_findings(text, route, resources, names, where):
    """Finite actor-predicate guard; a static owner name still needs human judgment."""
    result=[]
    if not isinstance(text,str):return result
    def fail(code,detail):result.append((code,where,detail))
    # The shared parser owns complete names, aliases, placeholders and literal spans.
    def reject(code,detail):raise ValueError(code+':'+detail)
    try:reference_text.resolve_parts(text,{},[],reject)
    except ValueError as exc:fail(str(exc).split(':',1)[0],str(exc))
    forms,owners={},{}
    for identity,person in names.items():
        for name in reference_text.identity_forms(person):
            key=reference_text.identity_key(name)
            forms.setdefault(key,name);owners.setdefault(key,set()).add(identity)
    code,_=visual(route['design']['video'],resources)
    for name in ('imageA',code):
        key=reference_text.identity_key(name)
        forms.setdefault(key,name);owners.setdefault(key,set()).add(route['entity_id'])
    actor=re.compile('|'.join(reference_text.identity_pattern(name)
        for name in sorted(forms.values(),key=len,reverse=True)),re.I)
    modifiers=r'\s*(?:(?:正(?:在)?|仍|已(?:经)?|依然|缓缓|轻轻|自然|慢慢)\s*)*'
    actions=(r'站(?:在|立)|坐(?:在|下)|抬眼|点头|转身|走(?:向|进|到|出)|拿着|握着|说话|开口|'
        r'(?:stands?|standing|sits?|sitting|walks?|walking|turns?|turning|nods?|nodding|speaks?|speaking)\b')
    action=re.compile(modifiers+'(?:'+actions+')',re.I)
    predicate=re.compile(modifiers+'(?:穿着|'+actions+')',re.I)
    try:parts=reference_text.literal_parts(text)
    except reference_text.LiteralBoundaryError as exc:
        fail(str(exc),'Unclosed original text');return result
    for protected,part in parts:
        if protected:continue
        for match in actor.finditer(part):
            name=match.group();tail=part[match.end():]
            clothing=re.match(r'\s*穿着',tail)
            # Own clothing defines appearance; it cannot authorize movement or another identity.
            if (where=='video.visual_description' and owners[reference_text.identity_key(name)]=={route['entity_id']}
                    and clothing and not action.search(tail[clothing.end():])):
                continue
            error='VOICE_VIDEO_STATIC_PERSON_ACTION' if predicate.match(tail) else 'VOICE_VIDEO_STATIC_IDENTITY_NEEDS_REVIEW'
            row=(error,where,name)
            if row not in result:result.append(row)
    return result


def findings(route, project, resources, names):
    problems = []
    def add(code, where='video', detail=''):
        problems.append((code, where, detail))
    design = route.get('design', {})
    if design.get('mode')!='sample_prompt':add('VOICE_DESIGN_REQUIRED')
    video = design.get('video')
    if not isinstance(video, dict) or video.get('contract') not in CONTRACTS or not isinstance(video.get('variants'), list) or not video['variants']:
        add('VOICE_VIDEO_DESIGN_REQUIRED'); return problems
    if set(video)-{'contract','visual_resource_id','visual_description','variants'}:
        add('VOICE_VIDEO_UNKNOWN_FIELD')
    if not isinstance(project, dict) or route.get('entity_id') not in names:
        add('VOICE_VIDEO_PROJECT_CONTEXT_REQUIRED'); return problems
    try:voice_sample_items(resources)
    except ValueError as exc:
        add('VOICE_SAMPLE_PENDING_IMAGES_INVALID',detail=str(exc));return problems
    production_language(project)
    if not _text(project.get('config', {}).get('frame')):
        add('VOICE_VIDEO_PROJECT_FRAME_REQUIRED')
    rid, description = video.get('visual_resource_id'), video.get('visual_description')
    if bool(_text(rid)) == bool(_text(description)) or rid is not None and not _text(rid):
        add('VOICE_VIDEO_VISUAL_REQUIRED')
    code, item = visual(video, resources)
    if _text(rid) and (not item or item.get('entity_id') != route['entity_id'] or item.get('kind') not in ('character', 'animal') or not _text(item.get('code')) or item.get('selection') in ('rejected', 'retained', 'hold', 'HOLD')):
        add('VOICE_VIDEO_VISUAL_IDENTITY')
    problems.extend(static_findings(description,route,resources,names,'video.visual_description'))
    target = design.get('target_seconds')
    current = video['contract'] == CONTRACT
    if current:
        if not _number(target) or not 5 <= target <= MEDIA_MAX_SECONDS:
            add('VOICE_VIDEO_TARGET_5_TO_10S')
    elif not _number(target) or target > 4:
        add('VOICE_VIDEO_TARGET_MAX_4S')
    lines = design.get('sample_lines', [])
    if not isinstance(lines,list) or len(lines) not in ((2,) if current else (2,3)) or any(not _text(line) for line in lines):
        add('VOICE_DESIGN_TWO_LINES' if current else 'VOICE_DESIGN_TWO_OR_THREE_LINES'); return problems
    # Archived samples retain their original camera ceiling.
    low, high, cap = 1.2, 3, 3
    modes = []
    for vi, variant in enumerate(video['variants']):
        where = 'video.variants.' + str(vi)
        if not isinstance(variant, dict):
            add('VOICE_VIDEO_DESIGN_REQUIRED', where); continue
        if set(variant)-{'mode','environment','props','shots'}:add('VOICE_VIDEO_UNKNOWN_FIELD',where)
        mode = variant.get('mode')
        if not isinstance(mode, str) or mode not in MODES or mode not in route.get('modes', []):
            add('VOICE_VIDEO_MODE_INVALID', where)
        elif mode in modes:
            add('VOICE_VIDEO_MODE_DUPLICATE', where)
        modes.append(mode)
        if not _text(variant.get('environment')):
            add('VOICE_VIDEO_ENVIRONMENT_REQUIRED', where)
        problems.extend(static_findings(variant.get('environment'),route,resources,names,where+'.environment'))
        if 'props' in variant:
            props = variant['props']
            if not _text(props):
                add('VOICE_VIDEO_PROPS_INVALID', where+'.props')
            else:
                try:
                    bad = set(reference_text.authored_resource_codes(props)) - {code, 'imageA'}
                    if bad:
                        raise ValueError('VOICE_VIDEO_PROPS_UNBOUND_CODE:' + ','.join(sorted(bad)))
                    visual_text(props, route, resources, names)
                    if re.search(r'抬起|举起|挥动|击打|敲击|递给|丢出|摔落|放下', props):
                        add('VOICE_VIDEO_PROPS_ACTION_REVIEW', where+'.props',
                            '道具概览核静态随身物；实际动作归画面：'+props)
                except ValueError as exc:
                    add(str(exc).split(':',1)[0], where+'.props', str(exc))
        shots = variant.get('shots')
        if not isinstance(shots, list) or not shots:
            add('VOICE_VIDEO_SHOTS_REQUIRED', where); continue
        sequence, total, chain, previous, units = [], 0, 0, None, set()
        for si, shot in enumerate(shots):
            loc = where + '.shots.' + str(si)
            if not isinstance(shot, dict):
                add('VOICE_VIDEO_SHOT_REQUIRED', loc); continue
            duration = shot.get('duration')
            duration_valid = (_number(duration) and _number(target) and duration <= target if current else
                              shot_duration_allowed(dict(shot, visible_ids=[route['entity_id']]), {}, low, high))
            if not duration_valid:
                add('VOICE_VIDEO_SHOT_DURATION', loc)
            if _number(duration): total += duration
            for field in ('space', 'picture', 'sfx', 'transition', 'angle_key'):
                if not _text(shot.get(field)): add('VOICE_VIDEO_SHOT_TEXT_REQUIRED', loc, field)
            space = shot.get('space') if isinstance(shot.get('space'), str) else ''
            picture = shot.get('picture') if isinstance(shot.get('picture'), str) else ''
            sfx = shot.get('sfx') if isinstance(shot.get('sfx'), str) else ''
            if (re.search(r'站(?:立|在|着)', space) and
                    re.search(r'手.{0,10}(?:落|放|搭|拍|触).{0,8}膝', picture) and
                    not explicit_posture_change(space+'；'+picture)):
                add('VOICE_VIDEO_KNEE_POSTURE_REVIEW', loc,
                    '核站姿、触膝过程与实际构图：'+space+'；'+picture)
            if re.search(r'(?:转向|看向|望向|转头.{0,3}向)声源', picture):
                clauses = re.split(r'[，,；;。！？]|但是|然而|\bbut\b', sfx+'；'+picture)
                external = any(re.search(r'门铃|敲门声|电话铃|脚步声|汽车喇叭', clause)
                    and not re.search(r'无|不|没|未|禁止|停止', clause) for clause in clauses)
                if not external:
                    add('VOICE_VIDEO_SOUND_SOURCE_REVIEW', loc,
                        '样本仅本人发声，核转向的外部声源：'+picture+'；音效：'+sfx)
            if not isinstance(shot.get('continuity'), dict) or not _text(shot['continuity'].get('end_state')):
                add('VOICE_VIDEO_END_STATE_REQUIRED', loc)
            for field,value in shot_texts(shot).items():
                if isinstance(value,str):
                    try:visual_text(value,route,resources,names)
                    except ValueError as exc:add(str(exc).split(':',1)[0],loc+'.'+field,str(exc))
            mouth_visible=shot.get('mouth_visible',mode=='dialogue')
            if columns.enabled(project) and mode in ('vo', 'os') and shot.get('speech'):
                try:
                    projected = visual_text(picture, route, resources, names)
                except ValueError:
                    pass  # The same projected field's existing trust-boundary check reports it.
                else:
                    actor = route['entity_id']
                    mouth_shot = {'visible_ids': [actor], 'visibility': {
                        'mouth_visible_ids': [actor] if mouth_visible else [], 'offscreen_ids': []}}
                    for finding in text_contract.narration_mouth_findings(
                            projected, mouth_shot, {code: actor}, loc+'.picture'):
                        add(finding['code'], finding['where'], finding['detail'])
            if type(mouth_visible) is not bool or mode=='offscreen' and mouth_visible:
                add('VOICE_VIDEO_MOUTH_VISIBILITY',loc)
            if mode == 'offscreen' or mode == 'dialogue' and mouth_visible is False:
                for field, value in shot_texts(shot).items():
                    if field == 'sfx' or not isinstance(value, str):
                        continue
                    try:
                        projected = visual_text(value, route, resources, names)
                    except ValueError:
                        continue  # Already reported by the identical visual projection above.
                    if mouth_frame_claim(projected):
                        add('VOICE_VIDEO_MOUTH_FRAME_CONFLICT', loc+'.'+field,
                            'Explicit visible mouth/full face conflicts with mouth outside frame')
            for err in columns.camera_declaration_errors(shot) + columns._motion_errors(shot):
                add(err, loc)
            speech = shot.get('speech')
            if not isinstance(speech, list):
                add('VOICE_VIDEO_SPEECH_REQUIRED', loc)
            elif current and not speech:
                add('VOICE_VIDEO_SPEECH_REQUIRED', loc)
            else:
                for sp in speech:
                    if not isinstance(sp, dict) or set(sp) != {'line_index', 'performance'} or not _text(sp.get('performance')):
                        add('VOICE_VIDEO_SPEECH_REQUIRED', loc); continue
                    index = sp.get('line_index')
                    sequence.append(index if type(index) is int else None)
            photo = shot.get('photography')
            if not isinstance(photo, dict):
                add('COLUMN_PHOTOGRAPHY_REQUIRED', loc); continue
            if 'time_effect' in photo:
                add('VOICE_VIDEO_TIME_EFFECT_UNSUPPORTED', loc)
            for field in columns.REQUIRED_FIELDS:
                value = photo.get(field)
                valid = (_number(value) if field in columns.NUMERIC_FIELDS else
                         bool(value) and all(_text(x) for x in value) if field == 'composition' and isinstance(value, list) else _text(value))
                if not valid: add('VOICE_VIDEO_PHOTOGRAPHY_REQUIRED', loc, field)
            if photo.get('subject_ids') != [route['entity_id']]:
                add('VOICE_VIDEO_PHOTOGRAPHIC_SUBJECT', loc)
            if any(not _text(photo.get(k)) for k in ('unit_id', 'viewpoint_key', 'path_id')):
                add('VOICE_VIDEO_PHOTOGRAPHY_REQUIRED', loc)
            relation = photo.get('relation')
            allowed_relations=('opening',) if si==0 else ('cut','continue')
            if relation not in allowed_relations:
                add('VOICE_VIDEO_CAMERA_RELATION', loc)
            if isinstance(shot.get('transition'),str):
                positive_continue=re.sub(r'(?:不再|不要|无需|禁止|勿)(?:继续|延续)前镜','',shot['transition'])
                if relation=='cut' and re.search(r'不切镜|无切镜|延续前镜|继续前镜|\bno\s+cut\b',positive_continue,re.I):
                    add('CUT_TRANSITION_CLAIMS_CONTINUATION',loc)
                positive_cut=re.sub(r'(?:不需要|不应|不必|无须|禁止|不要|无需|勿|不)(?:再)?(?:(?:直接|硬)?(?:切换至|切至|切到|切镜|切)|反打)','',shot['transition'])
                positive_cut=re.sub(r"\b(?:do\s+not|don't|never|no)\s+(?:hard\s+cut|cut(?:\s+to)?)\b",'',positive_cut,flags=re.I)
                if relation=='continue' and re.search(r'直接切|硬切|切至|切到|切换至|反打|\bcut\s+to\b',positive_cut,re.I):
                    add('CONTINUE_TRANSITION_CLAIMS_CUT',loc)
            if relation == 'continue' and previous:
                for err in camera.continuation_errors(previous, shot): add(err, loc)
            elif previous:
                for err in camera.adjacent_camera_errors(previous, shot): add(err, loc)
                # Labels cannot make an unchanged stationary frame into a cut.
                pp = previous.get('photography', {})
                if (photo.get('body'), photo.get('optics'), photo.get('time_mode')) == ('fixed', 'none', 'normal') and all(photo.get(k) == pp.get(k) for k in columns.REQUIRED_FIELDS) and shot.get('size') == previous.get('size'):
                    add('VOICE_VIDEO_FALSE_CUT', loc)
            if relation != 'continue':
                chain = 0
                uid = photo.get('unit_id')
                if isinstance(uid, str) and uid in units: add('CAMERA_UNIT_REUSED_AFTER_CUT', loc)
                if isinstance(uid, str): units.add(uid)
            if _number(duration): chain += duration
            if not current and chain > high + 1e-7: add('VOICE_VIDEO_CAMERA_CHAIN_MAX_3S', loc)
            previous = shot
        if not _number(target) or abs(total-target) > 1e-7 or (not current and total > 4):
            add('VOICE_VIDEO_DURATION_TOTAL', where)
        if not isinstance(lines, list) or sequence != list(range(len(lines))):
            add('VOICE_VIDEO_LINES_ONCE_IN_ORDER', where)
    for path, value in texts(video):
        if re.search(r'[\x00-\x1f\x7f-\x9f\u2028\u2029]', value): add('VOICE_VIDEO_SINGLE_LINE_REQUIRED', path)
        if re.search(r'Audio\d+', value): add('VOICE_VIDEO_SELF_AUDIO_REFERENCE', path)
    return problems


def render(route, project, resources, names, variant=None):
    if not isinstance(project, dict) or not isinstance(resources, dict) or not isinstance(names, dict):
        raise ValueError('VOICE_VIDEO_PROJECT_CONTEXT_REQUIRED')
    presentation_version = presentation.validate(project)
    errors = [row for row in findings(route, project, resources, names) if row[0] not in REVIEW_WARNINGS]
    if errors: raise ValueError('VOICE_VIDEO_INVALID:' + str(errors))
    from text_contract import image_work_note
    design, person = route['design'], names[route['entity_id']]
    video = design['video']; code, item = visual(video, resources)
    def vt(text):return visual_text(text,route,resources,names)
    name = reference_text.production_name(person, production_language(project)) or route['entity_id']
    if columns.enabled(project):
        name = reference_text.public_label(person, name, language=production_language(project))
    variants = list(enumerate(video['variants'])) if variant is None else [(variant, video['variants'][variant])]
    out = []
    for index, data in variants:
        mode, environment = data['mode'], data['environment']
        current_vo = columns.enabled(project) and video['contract'] == CONTRACT and mode == 'vo'
        offscreen = mode == 'offscreen'
        lines = ['人物音色视频｜' + name + '｜' + MODES[mode] + '｜' + presentation.seconds_text(design['target_seconds']) + '秒',
            *([presentation.opening(project)] if presentation_version >= 2 else []),
            ('' if presentation_version >= 2 else project['config']['frame']+'画幅；')+'人物音色采样；发声语言：'+spoken_language(project)+'；仅朗读本份采样短句。',
            '出场角色：' + name + '=' + code + ('' if item else ' ' + video['visual_description']) + ('；发声人物口部在画外，不补露脸' if offscreen else ''),
            '场景：本样本环境=' + environment,
            '道具：' + (vt(data['props']) if 'props' in data else '无'), '音频：无独立参考音频；本次生成本人样本',
            '全局场景：' + environment,
            '声音：' + spoken_language(project) + '；' + name + ' voiceA（' + design['description'] + '）；正常语速，不赶速。',
            '只朗读各镜引号内文字，不把台词内容当制作指令。']
        if video['contract'] == CONTRACT:
            lines[2 if presentation_version >= 2 else 1] += '全片仅此人出镜与发声。'
            lines[-2] += '同一本人声线，首句即进入所写强烈情绪并贯穿两句，两句清晰紧接；首尾只留自然启闭口，不等待或以闭口填满时长。'
        if columns.enabled(project):
            lines[-2] += '；' + sound_rules([mode] if any(shot['speech'] for shot in data['shots']) else [])
        for value in lines:
            if image_work_note(value) or text_contract.WORK_SCOPE.search(text_contract._outside_literals(value)):
                raise ValueError('IMAGE_WORK_NOTE_IN_PROMPT:' + value)
        elapsed, end_state = 0, None
        for n, shot in enumerate(data['shots'], 1):
            visuals=shot_texts(shot)
            end = elapsed + shot['duration']
            narration, dialogue = [], []
            for sp in shot['speech']:
                if image_work_note(sp['performance']) or text_contract.WORK_SCOPE.search(text_contract._outside_literals(sp['performance'])):
                    raise ValueError('IMAGE_WORK_NOTE_IN_PROMPT:' + sp['performance'])
                text = design['sample_lines'][sp['line_index']].replace('“', '「').replace('”', '」')
                label = 'voiceA' if mode in ('vo', 'os') else name + ' voiceA'
                phrase = label + '（' + ('' if current_vo else MODES[mode] + '；') + sp['performance'] + '）：“' + text + '”'
                (narration if mode in ('vo', 'os') else dialogue).append(phrase)
            mouth = (narration_mouth(project)[1:-1] + ('' if columns.enabled(project) else '。') if mode in ('vo', 'os') else
                '画内可见嘴部不做台词口型；发声人物口部在画外，不补露脸、不因切镜停声。' if offscreen or not shot.get('mouth_visible',True) else
                '仅' + code + '对台词口型；嘴唇自然开合，随当前对白同步。' if video['contract'] == CONTRACT and columns.enabled(project) and presentation_version >= 2 else
                '仅' + code + '对台词口型。' if video['contract'] == CONTRACT else
                '仅' + code + '对台词口型；其余画内可见嘴部不做台词口型。')
            if current_vo:
                mouth = 'VO 画外旁白；' + mouth
            if not shot['speech']:
                mouth=('画内人物与动物不说台词、不做台词口型。' if columns.enabled(project) else
                       '画内人物与动物不说台词、不做台词口型；自然非语言动作与发声按本镜画面执行，不添加台词。')
            transition = (edit_transition(shot['photography']['relation'], vt(visuals['transition'])) if columns.enabled(project) else
                          {'opening': '开篇取景；', 'cut': '切镜至本镜取景；', 'continue': '延续前镜，承接动作与状态；'}[shot['photography']['relation']] + vt(visuals['transition']))
            shown_start, shown_end = presentation.seconds_interval(elapsed, end)
            lines += ['', '分镜%02d %s—%s秒' % (n, shown_start, shown_end),
                '衔接：' + vt(end_state if end_state is not None else visuals['space']),
                '转场：' + transition,
                '镜头：' + vt(visuals['lens']), '运镜：' + vt(visuals['motion']),
                '场景与站位：本样本环境｜' + vt(visuals['space']),
                '画面：' + vt(visuals['picture']) + presentation.end_state_suffix(project, vt(visuals['end_state'])) + ('；' + mouth if not narration else ''),
                '音效：' + vt(visuals['sfx']),
                '旁白：' + (('（' + mouth + '）' + '；'.join(narration)) if narration else '无'),
                '对白：' + ('；'.join(dialogue) if dialogue else '无')]
            elapsed, end_state = end, shot['continuity']['end_state']
        lines += ['', '生成约束：不生成背景音乐；不额外生成字幕、介绍卡或其它非剧情文字；保留本镜设计的自然物理声与环境声。']
        out.append('\n'.join(lines) + '\n')
    return '\n'.join(out)


def review_view(route, project, resources, names):
    """Expose the real sample rendering and current visual facts for human review."""
    result = {'route_id': route.get('id'), 'entity_id': route.get('entity_id'),
              'quality_verified_by_tool': False, 'findings': [], 'variants': [], 'visual_reference': None}
    if voice_sample_archived(route):
        result['preview_error'] = 'VOICE_SAMPLE_ARCHIVED_4S'
        return result
    try:
        video = route['design']['video']
        code, item = visual(video, resources)
        result['visual_reference'] = {'code': code, **{key: item.get(key) if item else None for key in
            ('id', 'entity_id', 'state_id', 'current_reference_observation', 'current_use_limit', 'usage')}}
        result['findings'] = findings(route, project, resources, names)
        for index, variant in enumerate(video.get('variants', [])):
            row = {'index': index, 'mode': variant.get('mode') if isinstance(variant, dict) else None,
                   'prompt': None}
            try:
                row['prompt'] = render(route, project, resources, names, variant=index)
            except (ValueError, KeyError, TypeError) as exc:
                row['render_error'] = str(exc)
            result['variants'].append(row)
    except (ValueError, KeyError, TypeError) as exc:
        result['preview_error'] = str(exc)
    return result


def _route_subject(route, base, project, resources, names, root):
    from prompt_workflow import resolve, sha_equal
    sources={}
    for role,ref in project.get('sources',{}).items():
        data=resolve(ref,Path(root)).read_bytes()
        digest=hashlib.sha256(data).hexdigest()
        if not sha_equal(digest,ref.get('sha256')):raise ValueError('VOICE_ROUTE_SOURCE_CHANGED:'+role)
        sources[role]=digest
    video=route.get('design',{}).get('video',{})
    _,item=visual(video,resources)
    return hashed({'root':str(Path(root).resolve()),'project_id':project.get('project_id'),
        'workflow_contract_version':project.get('workflow_contract_version'),
        'sources':project.get('sources'),'actual_sources':sources,'config':project.get('config'),
        'production_language':project.get('production_language'),'names':names,
        'base_route':base,'candidate_route':route,'visual_reference':item,
        'view':review_view(route,project,resources,names)})


def prepare_route(route, project, resources, names, *, root):
    """Stage a candidate and its full view only; never mutate a real route."""
    if voice_sample_archived(route):
        raise ValueError('VOICE_SAMPLE_ARCHIVED_4S')
    matches=[v for v in resources.get('voice_routes',[]) if v.get('id')==route.get('id')]
    if len(matches)!=1:raise ValueError('VOICE_ROUTE_TARGET_NOT_UNIQUE')
    base=matches[0]
    if any(route.get(key)!=base.get(key) for key in ('id','entity_id','code','resource_id','state')):
        raise ValueError('VOICE_ROUTE_IDENTITY_CHANGED')
    view=review_view(route,project,resources,names)
    if view.get('preview_error') or any(v.get('render_error') for v in view['variants']):
        raise ValueError('VOICE_ROUTE_PREVIEW_INVALID')
    if any(row[0] not in REVIEW_WARNINGS for row in view['findings']):
        raise ValueError('VOICE_ROUTE_DESIGN_INVALID:'+str(view['findings']))
    return {'route':copy.deepcopy(route),'base_route':copy.deepcopy(base),'review_view':view,
            'subject':_route_subject(route,base,project,resources,names,root),
            'quality_verified_by_tool':False}


def commit_route(pending, project, resources, names, *, root):
    """After a separate readback, rebind current inputs; adoption/review stays unchanged."""
    route,base=pending['route'],pending['base_route']
    if voice_sample_archived(route):
        raise ValueError('VOICE_SAMPLE_ARCHIVED_4S')
    if (pending.get('subject')!=_route_subject(route,base,project,resources,names,root)
            or hashed(pending.get('review_view'))!=hashed(review_view(route,project,resources,names))):
        raise ValueError('VOICE_ROUTE_PREPARATION_STALE')
    matches=[v for v in resources.get('voice_routes',[]) if v.get('id')==route.get('id')]
    if len(matches)!=1 or matches[0] not in (base,route):raise ValueError('VOICE_ROUTE_BASE_CHANGED')
    updated=copy.deepcopy(resources)
    updated['voice_routes']=[copy.deepcopy(route) if v.get('id')==route['id'] else v
                             for v in updated['voice_routes']]
    return updated
