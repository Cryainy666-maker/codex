"""Finite text contradictions, not an automatic story/geometry acceptance system."""
import re
import prompt_presentation
import column_contract
from workflow_contract import effective_items
from production_contract import valid_speech_window
from reference_text import identity_forms, identity_pattern, literal_parts, LiteralBoundaryError, RESOURCE_CODE

INTERNAL = re.compile(r'(?i)[A-Z]:[\\/]|file://|\\\\[^\s\\]+\\|/(?:home|tmp|Users|mnt|workspaces)/|source_id|unit_id|源稿指纹|审核记录|句ID|待核|待验')
WORK_SCOPE = re.compile(r'(?:本|该|当前)(?:测试)?\s*fixture(?![A-Za-z0-9_])|(?:本|该|当前)测试夹具|'
                        r'(?:outside|not\s+in)\s+(?:this|the|current)\s+(?:test\s+)?fixture\b',re.I)
# Explicit authoring status of this shot/prompt, not an in-story draft or unread paper.
AUTHORING_STATUS = re.compile(
    r'(?:^|[。！？；;!\n])\s*(?:本镜(?:头)?|该镜头|(?:本|当前)段提示词)\s*'
    r'(?:(?:仍|还)?(?:为|是)\s*(?:草稿|未审稿)|(?:尚未|暂未|未)\s*(?:审阅|审核))'
    r'(?=\s*(?:[，,。！？；;!\n]|$))')
# A fixed video opening is creative output, not a place for task configuration notes.
# Keep this field-specific: the same words may be legitimate plot dialogue or props.
FIXED_OPENING_WORK = re.compile(
    # Only self-contained work notes, or the actual compound note discovered
    # in the draft. Embedded descriptions can describe an in-story project.
    r'(?:^|[。！？；;!\n])\s*[“‘「『«"]?\s*(?:仅|只)\s*(?:供|用于)\s*'
    r'(?:本次|本轮)?\s*(?:测试|盲测|验证)(?:使用|参考)?\s*'
    r'(?=(?:[。；;!！?？\n”’」』»"]|$)|[,，]\s*(?:不|未|不会)\s*'
    r'(?:对\s*(?:原|正式)?\s*(?:项目|工作区)\s*(?:配置|设置|数据)\s*(?:作|做)(?:任何)?(?:改动|修改)|'
    r'(?:改变|更改|修改|影响)\s*(?:原|正式)?\s*(?:项目|工作区)\s*(?:配置|设置|数据))\s*'
    r'(?=[。；;!！?？\n”’」』»"]|$))|'
    r'(?:(?:测试用设计|测试用方案)\s*[,，]|(?:^|[。！？；;!\n])\s*说明\s*[:：]|'
    r'(?:写实|真人实拍|电影质感|竖屏|横屏)\s*[。！？；;!])'
    r'\s*[“‘「『«"]?\s*'
    r'(?:不|未|不会)\s*(?:改变|更改|修改|影响)\s*(?:原|正式)?\s*'
    r'(?:项目|工作区)\s*(?:配置|设置|数据)\s*(?=[。；;!！?？\n”’」』»"]|$)|'
    r'(?:写实|真人实拍|电影质感|竖屏|横屏)\s*[。！？；;!，,]'
    r'\s*[“‘「『«"]?\s*(?:原|正式)?\s*'
    r'(?:项目|工作区)\s*(?:配置|设置|数据)\s*(?:保持不变|不变|未改动)\s*'
    r'(?=[。；;!！?？\n”’」』»"]|$)|'
    r'(?:^|[.!?;。！？；\n])\s*[“‘「『«"]?\s*'
    r'(?:for|only\s+for)\s+(?:internal\s+)?(?:test|tests|testing|review)\s+only\s*'
    r'(?=[.!?;。！？；\n”’」』»"]|$)', re.I)
POSSIBLE_FIXED_OPENING_WORK = re.compile(
    r'(?:不|未|不会)\s*(?:改变|更改|修改|影响)\s*(?:原|正式)?\s*'
    r'(?:项目|工作区)\s*(?:配置|设置|数据)|'
    r'(?:仅|只)\s*(?:供|用于)\s*(?:本次|本轮)?\s*(?:测试|盲测|验证)|'
    r'(?:原|正式)?\s*(?:项目|工作区)\s*(?:配置|设置|数据)\s*(?:保持不变|不变|未改动)|'
    r'(?:for|only\s+for)\s+(?:internal\s+)?(?:test|tests|testing|review)\s+only|'
    r'(?:本稿|该稿|此稿)\s*(?:仅|只)?\s*(?:作|用于)\s*(?:内部)?\s*(?:演练|测试|验证)', re.I)
IMAGE_WORK = re.compile(r'缺图(?!案)|待补(?:图片|人物图|场景图|道具图|素材)|'
                        r'(?:人物图|场景图|道具图|图片|素材)(?:仍|尚)?(?:待补|未提供|未生成|缺失)|'
                        r'道具(?:仍|尚)?待补|'
                        r'(?:Image|Scene|Prop|Group|C|G|S|P|A)[1-9]\d*\s*待补|无图占位|暂不可生成|素材不可生成|'
                        r'(?:Image|Scene|Prop|Group|C|G|S|P|A)[1-9]\d*\s*(?:为|是|属于|作为)\s*'
                        r'(?:待补(?!偿|充|写|妆|贴|助|给|救|水|丁|课|考|修|漆|漏|的)|'
                        r'[^，,。；;\n]{0,36}?待补(?!偿|充|写|妆|贴|助|给|救|水|丁|课|考|修|漆|漏)'
                        r'[^，,。；;\n]{0,20}?(?:形象|图片|人物图|场景图|道具图|素材|资产|服态|造型|状态))|'
                        # Asset status in visual prose, not ordinary mending or compensation.
                        r'(?:场景|布景|服态|造型|人物状态|资产)(?:仍|尚|还|需要|需)?'
                        r'(?:待补(?!偿|充|写|妆|贴|助|给|救|水|丁)|未提供|未生成)|'
                        r'(?:图片|人物图|场景图|道具图|参考图|素材|资产)(?:仍|尚|还)?未准备好|'
                        r'(?<!等)待补(?!偿|充|写|妆|贴|助|给|救|水|丁)(?:的)?'
                        r'[A-Za-z0-9_\u4e00-\u9fff]{0,18}?(?:场景|布景|人物图|服态|造型|道具图|'
                        r'图片|素材|资产|参考图|图)(?=[，。；、\s]|$|不冒充|未验证)|'
                        r'(?<!等)待补(?!偿|充|写|妆|贴|助|给|救|水|丁)'
                        r'[A-Za-z0-9_\u4e00-\u9fff]{0,18}?(?:厅|室|房)(?=不冒充|未验证)|'
                        r'生成后[^。；;\n]{0,40}待实际(?:画面|视频|媒体)核验|'
                        r'(?:没有|尚无|无)(?:已)?采用尾帧')
# These can be physical plot facts. Alert a reviewer; never block or alter the prose.
POSSIBLE_IMAGE_WORK = re.compile(
    r'(?:Image|Scene|Prop|Group|C|G|S|P|A)[1-9]\d*\s*(?:为|是|属于|作为)\s*[^，,。；;\n]{0,18}?'
    r'待补(?!偿|充|写|妆|贴|助|给|救|水|丁|课|考|修|漆|漏)|'
    r'(?<!等)待补(?!偿|充|写|妆|贴|助|给|救|水|丁)(?:的)?'
    r'[A-Za-z0-9_\u4e00-\u9fff]{0,18}?(?:厅|室|房)(?=[，。；、\s]|$|用于)|'
    r'(?:场景|布景|服态|造型)(?:尚需|仍需|还需|需|需要)补齐|'
    r'(?:服装|道具)(?:还|尚|仍)?(?:缺(?:少|一|失)|(?:需|需要|待)?补齐)')
SCENE_OPENING_CONSTRAINT = re.compile(r'开场|场景开始时|本场开头|首镜起初')
POSSIBLE_PHYSICAL_WORK = re.compile(
    r'(?:^|[。；;，,])\s*(?:不凭|不要凭|不能根据)[^。；;，,\n]{0,40}?(?:推断|推测)[^。；;，,\n]*')
DEFINITION_WORK = re.compile(
    r'(?:不(?:再)?(?:单独|另行)?(?:新建|新增|生成|制作)|'
    r'(?:无需|不用)(?:单独|另行)?(?:新建|新增|生成|制作)?)'
    r'(?:个人|独立)(?:人物|图片|图像|音色|音频|视频)?(?:资产|素材|文件)')
FORBIDDEN_FACE = re.compile(r'面色惨白|血色褪去|双目放光|脸色煞白|面露铁青|嘴角狂抽|翻白眼|两眼猩红|眼角微红|倒吸一口凉气|神色变冷|眼神变冷')
VISUAL_SCAN_FIELDS = {'transition', 'framing', 'camera', 'space', 'picture', 'end_state', 'global_scene',
                      'constraints', 'fixed_opening', 'continuation.state', 'continuation.reason',
                      'continuation.edit_reason'}


def _positive(text, match):
    return not re.search(r'(?:不|勿|无需|不要|禁止|不再|不把|没有|还没|并未|尚未|未|没|画外)(?:继续|再次|再)?\s*$', text[:match.start()])


def _outside_literals(text):
    try:
        return ''.join(' ' * len(part) if literal else part for literal, part in literal_parts(text))
    except LiteralBoundaryError:
        return ''  # The resolver reports the incomplete literal boundary.


_POST_NARRATION_DIRECTIVE = re.compile(
    r'(?:旁白|内心独白|内心声|VO|OS)(?:继续|接着|接读|持续|声线|音轨|声桥|声音|配音|不间断|先|再|在画外|\s)*'
    r'(?:朗读|读出|念出|说出|播放|发声|说话|配音|延续|继续|响起|出声|对口型)'
    r'|(?:延续|接读|听见|播放|生成|录入|按|随|跟着)(?:上一镜|同一句|原|本镜|外配|后配|\s)*'
    r'(?:旁白|内心独白|内心声|VO|OS)(?:音轨|声线|做对口型|对口型)?(?=[，。；：,:;\s]|$|对口型)',
    re.IGNORECASE,
)


def post_narration_directive(text):
    prose = _outside_literals(text) if isinstance(text, str) else ''
    return any(_positive(prose, match) for match in _POST_NARRATION_DIRECTIVE.finditer(prose))


def template_layout_break(text):
    """Only the compiler creates structural lines; source literal text is retained."""
    return re.search(r'[\r\n\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u0085\u2028\u2029]',
                     _outside_literals(text))


def template_findings(project, resources, batch, *, segment=None):
    """Reject layout injection and internal speech indirection before compilation."""
    if project.get('workflow_contract_version') != '1.6.7-a':
        return []
    from workflow_contract import dialogue_only
    external_narration = dialogue_only(project)
    public_codes = {row.get('code') for row in
                    resources.get('items', []) + resources.get('pending_images', [])
                    + resources.get('voice_routes', []) if isinstance(row, dict)}
    identifiers = {row.get('id') for row in batch.get('story_units', [])
                   if isinstance(row, dict)}
    identifiers = [value for value in identifiers if isinstance(value, str)
                   and re.search(r'[A-Za-z_]', value) and re.search(r'[0-9_:./-]', value)
                   and value not in public_codes and not RESOURCE_CODE.fullmatch(value)]
    units = {row.get('id'): row for row in batch.get('story_units', [])
             if isinstance(row, dict)}
    speech_intro = re.compile(r"(?:旁白|对白|台词|声句)(?:原句|内容)?"
                              r"(?:为|是|说|念|读|[：:])\s*[：:]?\s*[“‘「『«\"']?\s*$")
    internal = (re.compile(r'(?<![A-Za-z0-9_])(?:'
                + '|'.join(re.escape(value) for value in sorted(identifiers, key=len, reverse=True))
                + r')(?![A-Za-z0-9_])') if identifiers else None)
    catalog = re.compile(r'(?:(?:旁白|对白|台词|声句)(?:总表|清单|索引|列表|全文|原文|脚本)'
                         r'|(?:本段|全段|整段)?完整(?:旁白|对白|台词|声句))\s*[:：]')
    fields = [('config.fixed_opening', project.get('config', {}).get('fixed_opening')),
              ('config.language', project.get('config', {}).get('language'))]
    header_spoken = {}
    for seg in ([segment] if segment is not None else batch.get('segments', [])):
        prefix = str(seg.get('id', 'segment'))
        spoken = set()
        for shot in seg.get('shots', []):
            for fragment in shot.get('speech', []):
                unit = units.get(fragment.get('unit_id'), {})
                source = unit.get('text')
                start, end = fragment.get('start'), fragment.get('end')
                if (unit.get('type') in ('vo', 'os', 'dialogue', 'offscreen')
                        and isinstance(source, str) and source.strip()
                        and type(start) is int and type(end) is int and 0 <= start < end <= len(source)):
                    spoken.add(source)
        header_spoken[prefix + ':constraints'] = spoken
        header_spoken[prefix + ':sound'] = spoken
        fields.extend((prefix + ':' + field, seg.get(field))
                      for field in ('label', 'constraints', 'global_scene', 'sound'))
        continuation = seg.get('continuation', {})
        fields.extend((prefix + ':continuation.' + field, continuation.get(field))
                      for field in ('state', 'reason'))
        fields.append((prefix + ':continuation.edit_reason',
                       continuation.get('edit_plan', {}).get('reason')))
        for index, shot in enumerate(seg.get('shots', []), 1):
            where = prefix + '/shot%02d:' % index
            fields.extend((where + field, shot.get(field))
                          for field in ('transition', 'framing', 'camera', 'space', 'picture', 'sfx'))
            fields.append((where + 'end_state', shot.get('continuity', {}).get('end_state')))
            fields.extend((where + 'performance/%d' % i, speech.get('performance'))
                          for i, speech in enumerate(shot.get('speech', [])))
            fields.extend((where + 'state_usage.' + str(key), value)
                          for key, value in shot.get('state_usage', {}).items())
    result = []
    for where, value in fields:
        if not isinstance(value, str):
            continue  # The existing schema check owns required fields and types.
        prose = _outside_literals(value)
        if external_narration and ':performance/' not in where and post_narration_directive(value):
            result.append({'code': 'POST_NARRATION_GENERATION_DIRECTIVE', 'where': where,
                           'level': 'error', 'detail': '旁白与内心独白只在台本安排，生成指令使用真实对白或现场声。'})
        # shortcut: only an explicit speech introduction is decisive; ambiguous prose needs review.
        if any(speech_intro.search(prose[:match.start()])
               and (source[-1] in '.!?。！？…' or match.end() == len(value)
                    or value[match.end()] in ' \t,，;；:：.!?。！？…”’」』»\"\'')
               for source in header_spoken.get(where, ())
               for match in re.finditer(re.escape(source), value)):
            result.append({'code': 'PROMPT_TEMPLATE_SPEECH_IN_HEADER', 'where': where,
                           'level': 'error', 'detail': '源台词不能改作段首台词表；'
                           '按源声片编译到对应镜头的旁白／对白栏。'})
        for code, match in (
                ('PROMPT_TEMPLATE_STRUCTURE_IN_FIELD', template_layout_break(value)),
                ('PROMPT_TEMPLATE_INTERNAL_REFERENCE', internal.search(prose) if internal else None),
                ('PROMPT_TEMPLATE_SPEECH_CATALOG', catalog.search(prose))):
            if match:
                result.append({'code': code, 'where': where, 'level': 'error',
                               'detail': '模板结构由编译器生成；原句留在逐镜旁白／对白，'
                                         '内部索引留工作数据。违规片段：' + repr(match.group(0))})
    return result


def image_work_note(text):
    return IMAGE_WORK.search(_outside_literals(text))


def possible_image_work_note(text):
    prose = _outside_literals(text)
    return None if IMAGE_WORK.search(prose) else POSSIBLE_IMAGE_WORK.search(prose)


def scene_opening_constraint(text):
    return SCENE_OPENING_CONSTRAINT.search(_outside_literals(text))


def possible_physical_work_note(text):
    # Omitted character subjects can be valid plot prose; this must remain soft.
    return POSSIBLE_PHYSICAL_WORK.search(_outside_literals(text))


def internal_work_text(text, *, definition=False, field=None):
    prose = _outside_literals(text)
    return (INTERNAL.search(prose) or IMAGE_WORK.search(prose) or WORK_SCOPE.search(prose)
            or AUTHORING_STATUS.search(prose)
            or (DEFINITION_WORK.search(prose) if definition else None)
            or (FIXED_OPENING_WORK.search(prose) if field == 'fixed_opening' else None))


def possible_fixed_opening_work_note(text):
    """Ambiguous embedded phrases require reading, never an automatic rejection."""
    prose = _outside_literals(text)
    return None if FIXED_OPENING_WORK.search(prose) else POSSIBLE_FIXED_OPENING_WORK.search(prose)


def forbidden_face_description(value, field):
    field = {'continuity.end_state': 'end_state', 'lens/framing': 'framing',
             'continuation.edit_plan.reason': 'continuation.edit_reason'}.get(field, field)
    if field in VISUAL_SCAN_FIELDS or field == 'performance' or (isinstance(field, str) and field.startswith('state_usage.')):
        return FORBIDDEN_FACE.search(_outside_literals(value))
    return None


def physical_work_text(value):
    """Finite production notes in physical prose; source literals are excluded."""
    text = _outside_literals(value)
    content = re.sub(r'^保留刚才动作的结果[，,]不重新执行[：:]\s*', '', text).strip('。；; ')
    return (re.fullmatch(r'(?:没有把|不把|不要把).*(?:写成|演成|画成|作为旁白念出).*|两句之间自然收放', content)
            or re.search(r'(?:^|[。；;，,])\s*[^。；;，,\n]{0,24}过程(?:已|已经|被)?'
                         r'(?:省时|压缩|省略)(?:到|至|为)', text)
            or re.search(r'(?:^|[。；;，,])\s*[^。；;，,]*(?:状态|动作|信息|情节)(?:留给|留到)(?:下集|下一集)(?=[。；;，,]|$)', text)
            or re.search(r'(?:^|[。；;，,])\s*(?:(?:女主|男主|本镜|本段)(?:的)?)?旁白'
                         r'(?:继续|随后)?(?:覆盖|铺在|贯穿)', text))


def _state_change_cue(shot):
    """A finite review cue from both the process and its declared result."""
    for raw in (shot.get('picture', ''), shot.get('continuity', {}).get('end_state', '')):
        text = _outside_literals(raw)
        for change in re.finditer(r'转身|起身|站起|落座|离开|走出', text):
            prefix = text[:change.start()]
            if change.group() == '离开':
                clause = re.split(r'[。；;，,]', prefix)[-1]
                # A camera's from-phrase must not swallow a filmed person's predicate.
                if re.search(r'(?:手|掌|目光|视线|镜头)(?:(?:已(?:经)?|仍|正|再|慢慢|缓缓|刚刚|刚|才)|从(?:(?!(?:拍到|拍着|看到|看见|跟拍|跟随))[^。；;，,他她])*|(?:放下|松开)[^。；;，,他她]*后)*$', clause):
                    continue
            if re.search(r'(?:没(?:有|能)?|并未|还未|尚未|未(?:曾|能)?|不(?:曾|会|要|再|得|必|能)?|不用|无需|从未|别|准备|打算|将要|正要|想要|只是想|想|试图)(?:再次|再|重新)?\s*$', prefix):
                continue
            return True
    return False


def _actors(resources, names):
    items = effective_items(resources) + resources.get('pending_images', [])
    actors = {item.get('code'): item.get('entity_id') for item in items
              if item.get('kind') in ('character', 'animal') and item.get('code')}
    for identity, entry in names.items():
        for name in identity_forms(entry):
            actors[name] = identity
        desc = entry.get('direct_description', '')
        if desc:
            actors[desc.split()[0]] = identity
    return actors


def _mouth_needs_review(picture, shot, actors):
    """Visible speech risks versus neutral natural-mouth source attention, not passes."""
    picture = _outside_literals(picture)
    attention = set()
    mouths = set(shot.get('visibility', {}).get('mouth_visible_ids', []))
    offscreen = set(shot.get('visibility', {}).get('offscreen_ids', []))
    visible = set(shot.get('visible_ids', []))
    mouth_pattern = (
        r'耳语|窃语|(?:低|轻)声(?:地)?(?:交谈|嘀咕)|'
        r'(?:嘴唇|双唇)(?:(?:随(?:着)?|跟随|跟着)(?:本镜)?(?:原句|旁白|内心声)|轻轻)?(?:开合|翕动)|'
        r'嘴(?:部)?(?:在)?(?:动|开合)|(?:说出|读出|复述)(?:本镜)?(?:旁白|内心声|台词)|'
        r'(?:按照?|跟着|跟随|照着?)(?:本镜)?(?:旁白|内心声)(?:原句)?(?:对|做)口[型形]|'
        r'(?:张口|张开嘴|张嘴)(?:说话|说出|念出|读出|朗读|复述|跟读|骂(?:回去|人|道))|'
        r'(?P<natural>(?<!扩)张口(?!袋|罩|琴|径|供)|张开嘴|张嘴|'
        r'(?:嘴巴|嘴部|双唇|嘴唇)(?:自然|微微|稍稍|轻轻|略微)?(?:微张|张开))')
    for talking in re.finditer(mouth_pattern, picture):
        # shortcut: explicit local negation only; ambiguous scope still needs source review.
        prefix = picture[:talking.start()]
        if re.search(r'(?:不(?:会|曾|应|能|必|要|再|得|是)?|并非|并未|尚未|未曾|从未|从不|'
                     r'未|没有|还没|没|勿|无需|禁止|别|画外)'
                     r'(?:(?:继续|再次|重新|再|在|正在|一直|始终|去|来)\s*)*$', prefix):
            continue
        clause = re.split(r'[。；;]', picture[:talking.start()])[-1]
        forms = '|'.join(re.escape(name) for name in sorted(actors, key=len, reverse=True) if name)
        # Never carry a representation across a comma to a new real-world subject.
        local_clause = re.split(r'[，,：:]', clause)[-1]
        represented = forms and re.search(
                r'(?:纸上|(?:素描|画像|照片|画作|海报|图画|屏幕|相册)[里中上])'
                r'(?:的|一幅|这幅|那幅|素描|画像|照片|图画|\s)*'
                r'(?:' + forms + r')(?:的)?$', local_clause)
        # A standalone "in the drawing, X" locates the represented scene.
        framed_scene = forms and re.fullmatch(
            r'\s*(?:(?:墙上|纸上|桌上)(?:的)?)?(?:素描|画像|照片|画作|海报|图画|屏幕|相册)'
            r'[中里][，,：:\s]+(?:' + forms + r')(?:的)?', clause)
        if represented or framed_scene:
            continue
        if (talking.group() == '张口' and re.search(r'(?:纸袋|布袋|袋子|口袋)(?:的)?$', clause)
                and re.match(r'朝[上下左右]', picture[talking.end():])):
            continue
        sound = re.fullmatch(r'耳语|窃语|(?:低|轻)声(?:地)?(?:交谈|嘀咕)', talking.group()) is not None
        subjects = []
        for name, identity in actors.items():
            for subject in re.finditer(r'(?:^|[，,：:])\s*(?:画外)?' + identity_pattern(name), clause, re.I):
                subjects.append((subject.start(), identity))
            # A named listening object owns this sound only, never a later mouth action.
            if sound:
                heard = re.search(r'(?:听着|听见|听到|静听)(?:画外)?' + identity_pattern(name)
                                  + r'(?:在画外)?(?:的)?(?:现场|低声|轻声|正在|在|正|地)*$', clause, re.I)
                if heard:
                    subjects.append((heard.start(), identity))
        position, owner = max(subjects, key=lambda row: row[0]) if subjects else (0, None)
        local_owner = clause[position:]
        reveal = any(_positive(local_owner, m) for m in re.finditer(
            r'露(?:出)?(?:嘴部|口部|嘴|面部|脸)|显露(?:嘴部|口部|嘴|面部|脸)|'
            r'(?:露出|显露)(?=(?:并|后|再)?[，,；;。]|(?:并|后|再)?$)|'
            r'(?:移开|拿开)(?:口罩|手掌|衣袖)|解除(?:嘴部|口部)?遮挡|[嘴口]部(?:已|重新)?可见', local_owner))
        occlusion = re.search(r'(?:嘴部|口部|嘴)(?:被[^。；;，,]*?)?(?:遮住|遮挡|挡住|不可见|在画外)', local_owner)
        mouth_visible = owner in mouths if owner is not None else bool(mouths)
        hidden = occlusion and not mouth_visible and not reveal
        declared_offscreen = owner in offscreen and owner not in visible and not reveal
        local = re.split(r'[，,]', local_owner)[-1]
        marked_offscreen = '画外' in local and not reveal and (owner is None or not mouth_visible)
        if not (hidden or declared_offscreen or marked_offscreen):
            natural = talking.group('natural') is not None
            # Keep the full predicate and its original negation/owner context.
            # A second bare-verb scan would turn "没有低声嘀咕" into speech.
            attention.add('natural' if natural else 'speech')
    return attention


NARRATION_MOUTH_WARNINGS = frozenset((
    'NARRATION_VISIBLE_MOUTH_ACTION_NEEDS_REVIEW', 'NARRATION_NATURAL_MOUTH_SOURCE_REVIEW',
    'NARRATION_MOUTH_DISPOSITION_NEEDS_REVIEW'))


def narration_mouth_findings(picture, shot, actors, where=''):
    """One warning projection for authoring, ordinary checking and voice samples."""
    attention = _mouth_needs_review(picture, shot, actors)
    messages = {
        'speech': ('NARRATION_VISIBLE_MOUTH_ACTION_NEEDS_REVIEW',
                   '；核真实声型、可见发声者与台词口型，不让画内人物代说旁白/内心声。'),
        'natural': ('NARRATION_NATURAL_MOUTH_SOURCE_REVIEW',
                    '；自然非语言张口可与VO/OS并行；实读源动作、人物与是否新增声音，不据命中判通过，不必挪旁白或藏嘴。')}
    result = [dict(code=messages[k][0], where=where, detail=picture+messages[k][1], level='warning')
              for k in ('speech', 'natural') if k in attention]
    visible = shot.get('visible_ids', [])
    visibility = shot.get('visibility', {})
    # Missing historical declarations do not prove a face or mouth is in frame.
    mouths = visibility.get('mouth_visible_ids', [])
    mouths = [identity for identity in visible if identity in mouths]
    handled = set()
    # shortcut: explicit clause-leading subjects and finite mouth actions only; ambiguous ownership needs review.
    action = r'(?:闭口|闭嘴|闭唇|双唇合拢|嘴唇合拢|嘴部(?:被[^，,；;。]*?)?(?:遮住|遮挡|挡住)|张嘴|张口|张开嘴|嘴巴微张|咀嚼|吃东西|微笑|笑出|接吻|亲吻|欲言又止)'
    for clause in re.split(r'[。；;，,\n]', _outside_literals(picture)):
        matches = [m for m in re.finditer(action, clause) if _positive(clause, m)]
        if not matches:
            continue
        prefix = clause[:matches[0].start()]
        modifiers = r'(?:的|仍|一直|保持|继续|轻轻|微微|缓缓|自然|已经|正在|在|都|均|一起|\s)*'
        group = re.fullmatch(r'\s*(?:画内)?(所有人|众人|两人|两个人|全员)' + modifiers, prefix)
        if group:
            people = set(visible).intersection(actors.values())
            if group.group(1) not in ('两人', '两个人') or (len(people) == 2 and set(mouths) <= people):
                handled.update(mouths)
            continue
        for alias, identity in actors.items():
            if identity in mouths and re.fullmatch(r'\s*' + identity_pattern(alias) + modifiers, prefix, re.I):
                handled.add(identity)
    for identity in mouths:
        if identity not in handled:
            result.append(dict(code='NARRATION_MOUTH_DISPOSITION_NEEDS_REVIEW', where=where,
                detail=str(identity)+'：可见口部的处置可能遗漏或归属不明，请结合源动作与画面人工核对；不自动补动作。', level='warning'))
    return result


def _visible_action_frame_findings(shot, actors, where):
    """Finite explicit owners/crops only; ordinary cropping is not a geometry proof."""
    photo = shot.get('photography', {})
    composition = photo.get('composition', [])
    frame = _outside_literals('；'.join(composition) if isinstance(composition, list) else str(composition))
    picture = _outside_literals(shot.get('picture', ''))
    result, seen = [], set()

    def asserted(value, match):
        return _positive(value, match) and not re.search(
            r'(?:并非|并不是|不是|不会|不再|非|不(?:露|显示|取|拍|含|包括)|(?:没|未)(?:露出|出现)|准备|打算|计划|将要|正要|想要|试图|等|待)(?:再|先)?\s*$',
            value[:match.start()])

    # shortcut: clause-leading explicit subjects only; do not guess pronoun owners.
    subjects = []
    for name, identity in actors.items():
        for match in re.finditer(r'(?:^|[。；;，,\n])\s*(?:(?:静态)?照片(?:中|里)(?:的)?)?'
                                 + identity_pattern(name), picture, re.I):
            subjects.append((match.start(), match.end(), identity))
    subjects.sort(key=lambda row: (row[0], -row[1]))
    unique = []
    for subject in subjects:
        if not unique or subject[0] != unique[-1][0]:
            unique.append(subject)
    spans = [(identity, picture[end:unique[i+1][0] if i+1<len(unique) else len(picture)])
             for i, (_, end, identity) in enumerate(unique)]
    actor_patterns = '|'.join(identity_pattern(alias) for alias in actors)
    frame_groups = re.split(r'[。；;\n]|[，,](?=\s*(?:先)?(?:只见|仅见|仅取|只取|只拍|仅拍)?(?:'
                            + actor_patterns + r'))', frame, flags=re.I) if actors else [frame]
    for name, identity in actors.items():
        if identity not in shot.get('visible_ids', []):
            continue
        owner = identity_pattern(name)
        frame_clauses = [c for c in frame_groups if re.search(owner, c, re.I)]
        if not frame_clauses:
            continue
        own_frame = '；'.join(frame_clauses)
        frame_owners = {entity for alias, entity in actors.items()
                        if re.search(identity_pattern(alias), own_frame, re.I)}
        def revealed(parts):
            pattern = r'(?:上摇|下摇|移到|拍到)(?:至|到)?\s*' + owner + r'(?:的)?' + parts
            return any(asserted(frame, m) for m in re.finditer(pattern, frame, re.I))
        foot_reveal = revealed(r'(?:左脚|右脚|脚|足|接触点)')
        if len(frame_owners) == 1:
            foot_reveal = foot_reveal or any(asserted(own_frame, m) for m in re.finditer(
                r'(?:左脚|右脚|脚|足|接触点)(?:抬起后|抬起时|随动作)?(?:入画|进入画幅|清楚可见)|抬起(?:时|后)进入画幅', own_frame))
        eye_reveal = revealed(r'(?:眉眼|眼睛|眼部|头部)')
        eyes_visible = any(asserted(own_frame, m) and not re.search(
            r'(?:上摇|下摇|移到|拍到)(?:至|到)?\s*$', own_frame[:m.start()]) for m in re.finditer(owner +
            r'(?:的)?(?:眉眼|眼睛|眼部|正脸|面部)(?![^，,；;。]{0,8}(?:画外|不可见|不入画))', own_frame, re.I))
        no_head = any(asserted(own_frame, m) for m in re.finditer(
            r'无头部|头部全镜始终在画外|(?:所有|全部)(?:脸|头|眼)[^。；;]{0,12}画外', own_frame))
        calf_crop = re.search(owner + r'[^，,；;。]{0,12}头(?:至|到)(?:小腿|膝|腰|胸)', own_frame, re.I)
        hidden_foot = False
        for clause in frame_clauses:
            for m in re.finditer(r'(?:全镜始终|始终|全程)[^。；;，,]{0,6}(?:画外|不可见|不入画)', clause):
                prefix = clause[:m.start()]
                if asserted(clause, m) and re.search(r'脚|足|接触点', prefix):
                    owners = {entity for alias, entity in actors.items()
                              if re.search(identity_pattern(alias), clause, re.I)}
                    hidden_foot |= len(owners) == 1 or bool(re.search(owner + r'(?:的)?(?:左脚|右脚|脚|足)[^，,；;。]{0,8}$', prefix, re.I))
        for subject, body in spans:
            if subject != identity:
                continue
            foot = any(asserted(body, m) for m in re.finditer(
                r'抬脚|用(?:左|右)?脚(?:推|踢|踹)|(?:左|右)?脚(?:抵向|推开)', body))
            gaze = False
            for m in re.finditer(r'转低|转向|移向|移到|抬眼|转眼|抬眸|转头看|抬头看', body):
                prefix = body[:m.start()]
                local_prefix = re.split(r'[，,：:]', prefix)[-1]
                eye_motion = m.group() in ('抬眼','转眼','抬眸','转头看','抬头看') or re.search(r'目光|视线', local_prefix)
                negated_gaze = re.search(r'(?:没有|并未|尚未|未|不|不会|不再)(?:把)?(?:目光|视线)[^。；;]{0,50}$', prefix)
                if eye_motion and asserted(body, m) and not negated_gaze:
                    gaze = True
            finding = None
            if foot and not foot_reveal:
                if hidden_foot:
                    finding = ('FOOT_ACTION_OUTSIDE_DECLARED_CROP', 'error', '同主体脚部动作与全镜始终画外的明确声明冲突')
                elif calf_crop:
                    finding = ('FOOT_CONTACT_CROP_NEEDS_REVIEW', 'warning', '脚是否抬入画幅、必要接触点是否可见须按实际动作/取景核实；不作几何硬判')
            if finding and (identity, finding[0]) not in seen:
                seen.add((identity, finding[0]))
                result.append({'code':finding[0], 'where':where, 'detail':name + ': ' + finding[2], 'level':finding[1]})
            if gaze and no_head and not eyes_visible and not eye_reveal and (identity, 'gaze') not in seen:
                seen.add((identity, 'gaze'))
                result.append({'code':'GAZE_ACTION_OUTSIDE_DECLARED_FRAME', 'where':where,
                               'detail':name + ': 无头局部镜新启动目光表演；既有画外视线状态不因此报错', 'level':'error'})
    return result


def fixed_camera_follow_findings(shot, actors, where='new'):
    """Finite camera wording reminder shared by preparation and final checking."""
    photo = shot.get('photography', {})
    if photo.get('body') != 'fixed':
        return []
    for field in ('camera_pos', 'camera_angle', 'viewpoint_key', 'path_id', 'direction'):
        prose = _outside_literals(str(photo.get(field, '')))
        for match in re.finditer(r'随行|跟随|同速随|侧后随|随(?:着)?下蹲', prose):
            if not _positive(prose, match):
                continue
            before = re.split(r'[。；;，,\n]', prose[:match.start()])[-1].strip()
            if any(re.search(identity_pattern(name) + r'\s*$', before, re.I) for name in actors):
                continue
            return [{'code': 'FIXED_CAMERA_FOLLOW_DESCRIPTION_NEEDS_REVIEW', 'where': where,
                     'detail': field + ': ' + prose, 'level': 'warning'}]
    return []


def gaze_camera_findings(shot, where='new'):
    """Finite juxtaposition only: subject-front is not the same as stair-front."""
    photo=shot.get('photography',{})
    side='；'.join(_outside_literals(str(photo.get(k,''))) for k in ('camera_pos','camera_angle'))
    front=re.search(r'(?:人物|主体|跌坐者|坐姿者|站立者|(?:Image|C|A)[1-9]\d*|image[A-Z])(?:的)?(?:左|右)?前(?:侧|方)',side)
    if not front or re.search(r'(?:不是|并非|不在|不从)[^，。；]{0,5}$',side[:front.start()]):return []
    composition=_outside_literals(str(photo.get('composition','')))
    picture=_outside_literals(shot.get('picture',''))
    for target in ('窗','门','灯','屏幕','照片'):
        gaze=re.search(r'(?:看向|望着|凝望|呆望|注视|视线)[^。；;\n]{0,36}'+target,picture)
        background=re.search(target+r'[^。；;\n]{0,16}背景|背景[^。；;\n]{0,16}'+target,composition)
        if background and re.search(r'(?:不|未|没有|无需|不是|并非)[^。；;，,]{0,6}背景|'
                r'背景[^。；;，,]{0,6}(?:不含|没有|不保留|不显示)',
                composition[max(0,background.start()-8):background.end()]):
            continue
        if gaze and background and _positive(picture,gaze):
            return [{'code':'FRONT_CAMERA_BACKGROUND_GAZE_REVIEW','where':where,'level':'warning',
                'detail':'人物前侧机位、所望目标与背景位置并读；核是否同一目标及真实目线，不能增造第二目标消歧。'
                         '人物转头看身后可以成立，台阶前方也不等于人物前方；本提示不判几何通过或失败。'}]
    return []


def frame_visibility_findings(resources, shot, names, where='new', *, check_empty_space=False):
    """Finite declared framing contradictions; absence of findings is not acceptance."""
    actors = _actors(resources, names)
    visible = set(shot.get('visible_ids', []))
    composition = shot.get('photography', {}).get('composition', [])
    composition = '；'.join(composition) if isinstance(composition, list) else str(composition)
    result = gaze_camera_findings(shot, where)
    if (check_empty_space and visible and isinstance(shot.get('space'), str)
            and re.fullmatch(r'仅环境或实物入镜[。.!！]?', shot['space'].strip())):
        result.append({'code': 'EMPTY_SPACE_WITH_VISIBLE_PERSON', 'where': where,
                       'detail': 'space: ' + shot['space'], 'level': 'error'})
    parts = r'(?:面部|脸部|正脸|全身|身体|双手|左手|右手|手部|手掌|手臂|前臂|衣襟|左掌|右掌|肩缘|肩部|肩膀|左肩|右肩|肩|手)(?:轮廓)?'
    non_assertion = re.compile(
        r'(?:不是|并非|并不是|不|勿|无需|不要|禁止|不再|没有|还没|并未|尚未|未|没|画外|准备|打算|计划|将要|正要|等|待)'
        r'(?:继续|再次|再)?(?:让|把|将|的|显示|露出|保留)*\s*$')
    for field, value in [('composition', composition), ('framing', shot.get('framing', ''))]:
        text = _outside_literals(value)
        for name, identity in actors.items():
            if identity in visible:
                continue
            for match in re.finditer(identity_pattern(name) + r'(?:的)?' + parts, text, re.I):
                before = re.split(r'[。；;，,\n]', text[:match.start()])[-1]
                after = re.split(r'[。；;，,\n]', text[match.end():])[0]
                if not _positive(text, match) or non_assertion.search(before):
                    continue
                explicit = re.match(r'(?:清楚|清晰可见|可见|(?:明确)?入画|占据画面|占据?前景|作为?前景|同框)', after)
                bare = re.fullmatch(r'\s*(?:前景(?:为|是|[:：])?|仅取|只取|只拍|仅留|保留)?\s*', before)
                # Bare body parts are frame subjects only in a composition item,
                # not in a camera-position phrase such as "越过A肩缘看B".
                framed = explicit or (bare and (not after.strip() or re.match(r'[与和及、].*同框', after)))
                if explicit and re.match(r'(?:前|之前|后|之后|时)', after[explicit.end():]):
                    framed = False
                if framed:
                    result.append({'code': 'FRAMED_PERSON_NOT_VISIBLE', 'where': where,
                        'detail': field + ': ' + match.group(),
                        'level': 'error' if field == 'composition' else 'warning'})
    for field, value in [('picture', shot.get('picture', '')), ('composition', composition)]:
        text = _outside_literals(value)
        for match in re.finditer(r'两人关系镜|双人关系镜|两人侧面关系|两人同框', text):
            if _positive(text, match) and not non_assertion.search(text[:match.start()]) and len(visible) < 2:
                result.append({'code': 'TWO_PERSON_FRAME_REQUIRES_TWO_VISIBLE', 'where': where,
                               'detail': field + ': ' + match.group(), 'level': 'error'})
                break
    result.extend(_visible_action_frame_findings(shot, actors, where))
    picture = _outside_literals(shot.get('picture', ''))
    crop = _outside_literals(composition)
    has_prop = any(item.get('kind') == 'prop' and item.get('id') in shot.get('resource_ids', [])
                   for item in effective_items(resources) + resources.get('pending_images', []))
    if (has_prop and re.search(r'(?:大腿(?:中部)?|腰|胸|肩)(?:部)?(?:以上|往上|向上|(?:至|到)头顶)|'
                              r'(?:头顶|头)(?:至|到)(?:大腿(?:中部)?|腰|胸|肩)', crop)
            and any(_positive(picture, m) for m in re.finditer(r'(?:杖尖|接触点)(?:停稳)?(?:落地|触地|清楚可见)', picture))):
        result.append({'code': 'PROP_CONTACT_CROP_NEEDS_REVIEW', 'where': where,
            'detail': '当前上部取景与道具落地/接触过程并读：核接触点是否实际入画，画外末态不可冒充可见过程；不作几何硬判。',
            'level': 'warning'})
    return result


def speech_completion_findings(picture, end_state, speech, units, where, *, duration=None, action_seconds=None):
    """Finite live-speech stage cue shared by preparation and final checking."""
    result = []
    stage = _outside_literals(picture) + '；' + _outside_literals(end_state)
    for index, fragment in enumerate(speech):
        source = units.get(fragment.get('unit_id'), {})
        if not isinstance(source, dict):
            continue
        text, stop = source.get('text'), fragment.get('end')
        window_end = fragment.get('window_end')
        window_begin = fragment.get('window_start')
        if (isinstance(text, str) and type(stop) == int and type(fragment.get('start')) == int
                and 0 <= fragment['start'] < stop <= len(text)
                and valid_speech_window(window_begin, window_end, duration)):
            for later in speech[index+1:]:
                start, end = later.get('start'), later.get('end')
                window_start, next_end = later.get('window_start'), later.get('window_end')
                if (later.get('unit_id') != fragment.get('unit_id') or (later.get('voice_id'), later.get('voice_ids')) != (fragment.get('voice_id'), fragment.get('voice_ids'))
                        or type(start) != int or type(end) != int or start != stop or not start < end <= len(text)
                        or not valid_speech_window(window_start, next_end, duration, window_end)):
                    break
                stop, window_end = end, next_end
        if (source.get('type') in ('dialogue', 'offscreen') and isinstance(text, str)
                and type(stop) == int and 0 < stop < len(text)
                and not re.search(r'[.!?。！？][»”’\"\']*\s*$', text[:stop])):
            for completion in re.finditer(r'说完|问完|听完|拒绝完|已经拒绝|拒绝已经说完', stage):
                if re.match(r'\s*了?\s*(?:上一句|上句|前一句)', stage[completion.end():]):
                    continue
                prefix = re.split(r'[。；;，,]', stage[:completion.start()])[-1]
                if (_positive(stage, completion)
                        and not re.search(r'(?:不|没(?:有)?|未|并非)(?:完全|全部|彻底)\s*$', prefix)
                        and not re.search(r'(?:等|待|准备|打算|将要|正要)[^。；;，,]*$', prefix)):
                    result.append({'code': 'LIVE_SPEECH_COMPLETION_PHASE_NEEDS_REVIEW',
                        'where': where, 'detail': '本镜声片尚未收句：' + text[:stop], 'level': 'warning'})
                    break
        if (source.get('type') in ('dialogue', 'offscreen') and isinstance(text, str)
                and type(stop) == int and stop == len(text)
                and valid_speech_window(window_begin, window_end, duration)):
            # No universal reaction-time threshold: expose the actual remaining window.
            for completion in re.finditer(r'说完|问完|听完', _outside_literals(picture)):
                prose = _outside_literals(picture)
                before = re.split(r'[。；;，,]', prose[:completion.start()])[-1]
                after = prose[completion.end():]
                if (not _positive(prose, completion)
                        or re.search(r'(?:不|没(?:有)?|未|并非|等|待|准备|打算|将要|正要)[^。；;，,]*$', before)
                        or re.match(r'\s*了?\s*(?:上一句|上句|前一句)', after)):
                    continue
                if not re.search(r'[，,]|(?:之后|以后|后)(?!面)', after.split('。')[0]):
                    continue
                result.append(prompt_presentation.timing_report({'code': 'POST_SPEECH_ACTION_WINDOW_NEEDS_REVIEW', 'where': where,
                    'detail': '完整声片结束于%s秒，镜尾余%s秒；整镜动作预算%s秒不是后动作预算。核画面后动作是否实际排得下；若随听进行应明确写出。'
                              % tuple(prompt_presentation.seconds_text(value) if value is not None else '未知' for value in (window_end, duration-window_end, action_seconds)),
                    'speech_end': window_end, 'remaining_seconds': round(duration-window_end, 6),
                    'action_seconds': action_seconds, 'level': 'warning'}))
                break
    return result


def findings(project, resources, batch, names):
    if not column_contract.enabled(project):
        return []
    result, previous, previous_episode = template_findings(project, resources, batch), None, None
    from workflow_contract import dialogue_only
    external_narration = dialogue_only(project)
    actors = _actors(resources, names)
    units = {u['id']: u for u in batch.get('story_units', [])}
    for seg in batch.get('segments', []):
        shots = seg.get('shots', [])
        constraints = seg.get('constraints', '')
        first = shots[0] if isinstance(shots, list) and shots and isinstance(shots[0], dict) else {}
        continuity = first.get('continuity', {})
        if (isinstance(constraints, str) and scene_opening_constraint(constraints)
                and isinstance(continuity, dict) and continuity.get('mode') != 'opening'
                and not first.get('state_reset')):
            result.append({'code': 'SCENE_OPENING_CONSTRAINT_NEEDS_REVIEW', 'where': seg['id'],
                'detail': '本段首镜并非已标记的场景开场；检查复制的开场约束是否仍适用于当前起态。',
                'level': 'warning'})
        for field in ('global_scene', 'constraints'):
            value = seg.get(field, '')
            if isinstance(value, str) and possible_image_work_note(value):
                result.append({'code': 'AMBIGUOUS_IMAGE_WORK_NEEDS_REVIEW',
                    'where': seg['id'], 'detail': field + ': ' + value, 'level': 'warning'})
                break
        for index, shot in enumerate(seg.get('shots', []), 1):
            where = seg['id'] + '/shot%02d' % index
            def add(code, detail, level='error'):
                result.append({'code': code, 'where': where, 'detail': detail, 'level': level})
            picture = _outside_literals(shot.get('picture', ''))
            end = _outside_literals(shot.get('continuity', {}).get('end_state', ''))
            for field, value in [('picture', shot.get('picture', '')),
                                 ('space', shot.get('space', '')),
                                 ('end_state', shot.get('continuity', {}).get('end_state', ''))]:
                if isinstance(value, str) and possible_image_work_note(value):
                    add('AMBIGUOUS_IMAGE_WORK_NEEDS_REVIEW', field + ': ' + value, 'warning')
                    break
            photo=shot.get('photography',{})
            result.extend(fixed_camera_follow_findings(shot, actors, where))
            mouths=set(shot.get('visibility',{}).get('mouth_visible_ids',[]))
            for name,identity in actors.items():
                crop=re.search(r'(?:只看|只拍|仅取|只取)(?:门内|门外)?'+re.escape(name)+r'(?:的)?(?:右手|左手|双手|右掌|左掌)',picture)
                if identity in mouths and crop and _positive(picture,crop):
                    add('HAND_ONLY_MOUTH_VISIBILITY_NEEDS_REVIEW',picture,'warning')
            result.extend(frame_visibility_findings(resources, shot, names, where, check_empty_space=True))
            for field, value in [('picture', picture), ('space', shot.get('space', '')), ('end_state', end)]:
                if re.search(r'(?<![A-Za-z0-9_])(?:Prop|P)[1-9]\d*(?:台|室|区|间)(?=[，。；,;\s]|$)', value):
                    add('CODE_COMPOUND_NEEDS_REVIEW', field + ': ' + value, 'warning')
            for match in re.finditer(r'切到|切向|切至|切换到', picture):
                prefix = picture[:match.start()].strip()
                directive = re.search(r'(?:^|[，,；;。])\s*(?:(?:随后|接着|然后|再|立即)\s*)?(?:镜头|画面|摄影机)?\s*$', prefix)
                if prefix and directive and _positive(picture, match):
                    add('PICTURE_CONTAINS_UNDECLARED_CUT', picture)
                    break
            for field, value in [('picture', picture), ('end_state', end)]:
                content = re.sub(r'^保留刚才动作的结果[，,]不重新执行[：:]\s*', '', value).strip('。；; ')
                if physical_work_text(value):
                    add('PHYSICAL_TEXT_IS_PRODUCTION_NOTE', field + ': ' + value)
                elif possible_physical_work_note(value):
                    add('AMBIGUOUS_PHYSICAL_WORK_NEEDS_REVIEW', field + ': ' + value
                        + '；核制作推理说明或角色承接主语的叙述，不自动判错或改写。', 'warning')
                elif re.fullmatch(r'(?:没有|不)(?:下跪|回答|靠近|索取胸针)|镜头保留.*可走的路', content):
                    add('NEGATIVE_ONLY_PICTURE_OR_STATE_NEEDS_REVIEW', field + ': ' + value, 'warning')
            voice_types = {units.get(sp.get('unit_id'), {}).get('type') for sp in shot.get('speech', [])}
            if external_narration:
                voice_types -= {'vo', 'os'}
            if voice_types <= {'vo', 'os', 'dialogue', 'offscreen'} and voice_types & {'vo', 'os'}:
                result.extend(narration_mouth_findings(picture, shot, actors, where))
            result.extend(speech_completion_findings(shot.get('picture', ''),
                shot.get('continuity', {}).get('end_state', ''), shot.get('speech', []), units, where,
                duration=shot.get('duration'), action_seconds=shot.get('action_seconds')))
            # Exact old space reused after an explicit change is a review cue, not proof of a jump.
            if (previous is not None and previous_episode == seg.get('episode')
                    and shot.get('continuity', {}).get('mode') not in ('ellipsis', 'scene_change')
                    and shot.get('space') == previous.get('space')
                    and _state_change_cue(previous)):
                add('REUSED_SPACE_AFTER_CHANGE_NEEDS_REVIEW', '前镜: ' + previous.get('picture', '')
                    + '；前镜末态: ' + previous.get('continuity', {}).get('end_state', '')
                    + '；本镜起态: ' + shot.get('space', ''), 'warning')
            previous, previous_episode = shot, seg.get('episode')
    return result
