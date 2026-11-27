"""Forward first-draft construction. Author decisions are plans, never review passes.

No prose interpretation, automatic camera package, word-count time clamp, or
inference of media adoption. Existing batch/shot fields remain the output contract.
"""
import copy
from joint_speech import voice_ids, speaker_ids, valid_binding
import remake_contract
import hashlib
import json
import math
import re
from pathlib import Path, PureWindowsPath

import column_contract as columns
import fixed_export
import prompt_presentation
import reference_text
import text_contract
import sound_decisions
import shot_design
import visual_rhythm
from sentence_projection import check_narration_cues, has_audio_tag
from handoff_contract import (temporary_references, resolve_visual_text, VisualReferenceError,
                              resource_reference_forms, global_character_references, constraint_scope_context)
from production_contract import (hashed, visible_cut_detail, boundary_speech_context, physical_frame_signature,
                                 continuation_errors, tail_source_errors, adjacent_camera_errors, camera_unit_cap, _current_reset_source, _source_reset_transition_present,
                                 speech_gap_findings, planned_speech_timing, planned_speech_chain_timing, narration_rate_target,
                                 planned_narration_joins, short_word_window, valid_speech_window,
                                 adjacency_scope, adjacency_exception_errors, scoped_wide_member, source_sentence_ranges)
from workflow_contract import (planning_items, visibility_checks, state_fact_checks, production_language, voice_sample_archived,
                               actual_appearances, appearance_template, coarse_appearances, coarse_episode,
                               specific_transition, dialogue_only, DIALOGUE_TYPES,
                               voice_code_owner_matches, has_voice_description, valid_state_usage, state_usage_groups,
                               generic_review_reason, CONSTRUCTION_CONTRACT, CURRENT_CONSTRUCTION_CONTRACT,
                               CONSTRUCTION_CONTRACTS, spoken_language, segment_sound, segment_sound_context,
                               EMPTY_SHOT_CAPS, functional_empty_shot, empty_shot_function_errors, empty_shot_sequence_errors,
                               shot_duration_allowed, FAST_TIMING_PROFILES, pure_reaction, timing_context, sound_mode_collision, source_context_errors, action_budget_error,
                               appearance_classification, appearance_readiness, narration_mouth,
                               appearance_map, person_image_bound, single_voice_findings, single_segment, validate_codes,
                               appearance_classification_readiness, actual_repeated_visible_bindings, image_inventory,
                               unassigned_image_inventory, image_input_snapshot, controller_image_requirements, dialogue_location, visible_mouths)

SPEECH = {'vo', 'os', 'dialogue', 'offscreen'}
STATE_FIELDS = {'space', 'hands', 'state', 'gaze'}
# Change only when actual preparation information changes, not for every release.
WINDOW_VIEW_CONTRACT = 'scene-source-guardrails/60'
COPY_CLARITY = (
    '主要去重复通则、机械快照和重复解释，不以缩短字数为目标。'
    '按本镜需要明确动作主体、身体左右、接触对象、起点终点、视线目标及可见情绪；'
    '站位写位置关系，画面写可执行过程。必要前提可在相邻栏、镜或独立生成段再交代，'
    '不能只用“保持状态”“动作自然”等泛词替代具体事实。')
SHOT_WRITING = (
    '先明确本镜要看清的信息、关系、动作阶段或反应，再按自然速度安排过程与相邻镜接力切点，最后选计划镜长。'
    '动作发生时长、整镜观看时长、生成段时长分别核；动作、声句和反应可同时进行，不机械相加。'
    '快速动作不拉慢、不悬停、不重复表演来凑时长；必要起态、接触及结果可由相邻真实切镜接力，'
    '不要求每镜做完整事件。单镜只要求有限正数且不超过3秒；超过3秒先重设计真实切点。'
    '1.2秒只作普通镜头参考，人物、动作、静态和空镜均可更短，无需特批；0.5或0.6秒也不是新下限。'
    '同一摄影跨段按整链累计，短残片不变成新短镜。计划秒数合规不证明可读或自然。')
def shot_writing(project):
    preferred = ('逐镜从转场库优先看常用接法，两端须有可见依据。每段送审回看可用位置，'
                 '整集连读合计须达到实际可设计接点的25%，含同集段间真实切点。'
                 if shot_design.enabled(project) else '')
    new_timing = timing_context(project or {})['profile'] == 'fast-narration/2'
    timing_note = ('普通真实摄影单元跨段累计≤2秒；只有表情或视线回应、没有动作推进或新信息时，'
                   '用途purpose写“纯反应：具体变化”，同一真实镜头的纯反应累计≤1秒。'
                   '纯反应常用0.5—0.8秒，动作推进0.8—1.5秒，辨识、空间或关键动作1.2—2秒，按需要选。'
                   '换气、句间空档和语气变化可留在同一镜，已有真实切点仍核摄影与转场。')
    if dialogue_only(project):
        fixed = '每段固定摄影超过25%时复核固定镜的观看用途。' if visual_rhythm.context(project or {}) else '固定镜比例只观察。'
        return (preferred + '先按完整台本排动作、对白与后配声窗，再选真实切点。'
                '本镜开幅承接实际前镜末态，换位须让观众看清新的动作阶段、视线、反应或信息。'
                + (timing_note if new_timing else '单镜和同摄影整条连续累计最多1.5秒，按剧情用时。') + fixed +
                '按同次动作、视线、真正生成的声音或有源揭示接刀；后配旁白只定节拍。')
    if timing_context(project or {})['profile'] == 'legacy': return preferred + SHOT_WRITING
    return (preferred + '先按完整声句和自然清楚声窗设计画面，声窗跨镜连续，画面不足增加有效镜头或调整段界；不删字、改序、吞字或加速。'
            + (timing_note if new_timing else '快推普通镜头及连续摄影单元不超过1.2秒，常用0.6—1秒；0.6不是硬下限。'
               '仅必要辨识的具体依据可在项目硬限内至多1.5秒，真实来源转制按完整来源核验。') +
            '真实切镜接力动作、接触与结果，continue跨段累计，不靠假切点清零。'
            '段内无动作、视线或声音承接的镜间直接切换不超过实际接点的25%；固定摄影超过25%时逐个复核观看用途。按真实摄影计，按观看收益选运动。'
            '结合情境变化视点和摄影路径；近身对抗可用本人或对手POV，并与侧面、过肩交代接触和反应。'
            '连读全段摄影，不把始终平视、前推后拉的机械轮换当作镜头张力；按压迫、弱势、接触或揭示的用途选择低仰、高俯、肩后或近前景透视，POV保持真实眼位。'
            '关键声句按剧情放足压力和起落，稳定本人声色且自然清楚，强情绪不等于加快语速。'
            '仅英、西语推文VO按完整句平均0.30—0.33秒/词（含端点）计划起声至收尾，含正常内停，跨镜合算且排首尾画面留白；缺句窗先补计划，不索音频。其他语言和角色对白保持原检查。')


VO_WRITING = (
    '一句VO可跨同段多个有用途的真实镜头：按采用源展示因果行动、证据揭示、已采用的时间概括或关系/待遇对照。'
    '不是每个逗号、名词都切镜，也不固定轮换人脸/听者/道具；有必要的持续反应可以保留。'
    '每镜只取当前实际原句片段，按源序恰一次，保持本人、Audio、声型与连续声窗；生成段末完整收句。'
    '正片VO先核已确认主角的当时感受、画面新信息与前句，再按实际声主写performance的情绪和读法；'
    '外部旁白保留原speaker/Audio/人称，不把配角情绪套给主角，也不为配角新增情绪VO/OS；原源声音不擅删改。'
    '只有音量、语速或气口时补清情绪，主角/视角不明或真实冲突仅相关声句留原账本回源，不凭编号猜定。'
    '没有新触发则接续，转折落在有依据的声片或关键词，picture写对应可见反应。'
    '切镜承接动作阶段、情绪与同次声音的起止，不重演动作、不重新受惊或重新起音；VO不让画内人物提前知情。'
    'VO/OS画面可执行有源自然张口、进食或无词反应，不说台词、不按旁白/内心声对口型；'
    '不自动添加尖叫等发声，有源无词人声仍按本人画面表演，不改声型或为藏嘴挪动原声。')
SOUND_WRITING = ('音效与鼓点节拍同处设计：有依据的物理/环境声、有叙事意义的真实画外声、逐镜明确选用的短设计强调各自判断。'
    '写已有触发点、具体声音和必要质感/次数/结束或延续关系；重叠时按真实声窗交代对白主次，不为音效拆句或造停顿。'
    '衣料/落杯等可由已采纳动作材质支持；门外来人/警报/通知等新增叙事事实须有源。'
    '环境持续、同次短尾、鼓点变化不因切镜或分段重起；不把BGM改称鼓点铺设，不按低音/铃/合成字眼判错。'
    '不同主体起步或有源再次动作可以有新的同类声音；不能把同名声音一律当同次余尾。'
    '声音阶段已变时，后段首不能整抄先前的靠近、渐强或开门过程；按实际镜号范围复用既有声场记录。'
    '不必每镜加声，实际听感待实测；28条只按需参考。')
VISIBLE_PROCESS_ORDER = (
    '本镜按源句/动作与实际起态先选观众需要看见的过程，在同一raw写picture与changes，'
    '再以必要部位和接触点选择composition及摄影，不先套半身/局部镜再把动作塞进去。'
    '终态中的转身、转头或解除接触要有实际过程；画外既有状态可保留，'
    '无头手部镜不新启动可见目光表演。照片/屏幕先实看当前同一矩形区域，'
    '保留的部位与排除的脸嘴必须同时成立，不把部位清单当作可行裁幅。'
    '脚可真实抬入固定画幅或由明确运动揭示，不能仅凭头至小腿就硬判不可见。'
    '转场只写上一镜接本镜的接法及必要匹配点，镜头写取景，运镜写摄影路径或移焦，画面写可见表演。'
    '不把本镜摄影路径塞进转场，也不在画面重抄取景与运镜；按references/format.md的逐镜职责回读实际出口。')
_CAMERA_UNSET = object()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(value):
    return isinstance(value, str) and bool(value.strip())


def _fixed_opening_work_note(project):
    config = project.get('config', {}) if isinstance(project, dict) else {}
    value = config.get('fixed_opening') if isinstance(config, dict) else None
    return bool(isinstance(value, str) and text_contract.internal_work_text(value, field='fixed_opening'))


def _possible_fixed_opening_work_note(project):
    config = project.get('config', {}) if isinstance(project, dict) else {}
    value = config.get('fixed_opening') if isinstance(config, dict) else None
    return bool(isinstance(value, str) and text_contract.possible_fixed_opening_work_note(value))


def _classified_visible_bindings(visible, refs, items, appearances, project=None, resources=None):
    required = controller_image_requirements(project or {}, resources or {})
    for identity in visible:
        require(identity in appearances, 'VISIBLE_PERSON_NOT_IN_CURRENT_INVENTORY:' + identity)
        image_ids = {rid for rid, req in required.items() if req.get('entity_id') == identity}
        require((not image_ids or bool(image_ids.intersection(refs))) and
                (len(appearances[identity].get('segments', [])) <= 1
                 or person_image_bound(identity, refs, items.values())),
                'RECURRING_VISIBLE_PERSON_REQUIRES_IMAGE_OR_PENDING_BINDING:' + identity)


def _face_description(value, field):
    require(not text_contract.forbidden_face_description(value, field),
            'FORBIDDEN_FACE_DESCRIPTION:' + str(field))


def prepare_speech_span(unit, fragment, *, start):
    """Locate the author's exact literal at an explicit source position; no search or cuts."""
    require(isinstance(unit, dict) and text(unit.get('id')) and
            isinstance(unit.get('type'), str) and unit['type'] in SPEECH and
            isinstance(unit.get('text'), str), 'DRAFT_SPEECH_LITERAL_SOURCE')
    require(text(fragment), 'DRAFT_SPEECH_LITERAL_REQUIRED')
    require(type(start) is int and 0 <= start < len(unit['text']), 'DRAFT_SPEECH_LITERAL_START')
    end = start + len(fragment)
    require(unit['text'][start:end] == fragment, 'DRAFT_SPEECH_LITERAL_MISMATCH')
    return {'unit_id': unit['id'], 'start': start, 'end': end}


def _speech_voice_route(speech, unit, routes, code_items, *, project=None, resources=None, names=None, batch=None):
    require(valid_binding(unit, speech, routes), 'DRAFT_VOICE_ROUTE')
    speakers = unit.get('speakers')
    if speakers is not None:
        ids = speech.get('voice_ids')
        require(isinstance(speakers, list) and len(speakers) >= 2 and len(set(speakers)) == len(speakers)
                and isinstance(ids, list) and len(ids) == len(speakers)
                and all(isinstance(v, str) for v in ids) and len(set(ids)) == len(ids)
                and 'voice_id' not in speech, 'DRAFT_VOICE_ROUTE')
        selected = []
        for identity, vid in zip(speakers, ids):
            selected.append(_speech_voice_route({'voice_id': vid}, dict({k: v for k, v in unit.items() if k != 'speakers'}, speaker=identity),
                routes, code_items, project=project, resources=resources, names=names, batch=batch))
        return selected[0]
    require('voice_ids' not in speech, 'DRAFT_VOICE_ROUTE')
    vid = speech.get('voice_id')
    route = routes.get(vid) if isinstance(vid, str) else None
    require(isinstance(route, dict) and route.get('entity_id') == unit['speaker'] and
            isinstance(route.get('modes'), list) and unit['type'] in route['modes'], 'DRAFT_VOICE_ROUTE')
    require(voice_code_owner_matches(route, code_items.get(route.get('code'))),
            'DRAFT_VOICE_CODE_WRONG_OWNER')
    if dialogue_only(project) and unit['type'] not in DIALOGUE_TYPES:
        return route
    require(has_voice_description(route), 'DRAFT_VOICE_DESCRIPTION_REQUIRED:' + vid)
    if (prompt_presentation.narration_onsets(project)
            and (unit['type'] in ('vo', 'os') or prompt_presentation.sequential_cues(project))
            and not route.get('code') and has_audio_tag(route.get('description'))):
        code = 'NARRATION_VOICE_TAG_IN_DIRECTION' if unit['type'] in ('vo', 'os') else 'SPEECH_VOICE_TAG_IN_DIRECTION'
        raise ValueError(f'{code}:{vid}: 临时声线描述里含额外音色码。')
    design = route.get('design')
    if (columns.enabled(project or {}) and isinstance(resources, dict) and isinstance(names, dict)
            and isinstance(batch, dict) and isinstance(design, dict) and design.get('mode') == 'sample_prompt'
            and isinstance(design.get('video'), dict)
            and not any(key in design for key in ('sample_video', 'narration_sample'))
            and not appearance_classification_readiness(project, batch, names)
            and not single_segment(route['entity_id'], batch, names)):
        from voice_video import CONTRACT, findings, REVIEW_WARNINGS
        if design['video'].get('contract') == CONTRACT:
            problems = [row for row in findings(route, project, resources, names) if row[0] not in REVIEW_WARNINGS]
            require(not problems, 'DRAFT_VOICE_VIDEO_INVALID:' + vid + ':' + str(problems))
    return route


def positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def _unbound_codes(value, allowed, *, visual_only=False):
    codes = set(reference_text.authored_resource_codes(value))
    if visual_only:
        # Visual definitions exclude Audio; used speech has its own voice-route check.
        codes = {code for code in codes if not code.startswith('Audio')}
    return codes - allowed


def input_subject(project, resources, batch, names, *, image_snapshot=None, unassigned_snapshot=None,
                  construction_contract=CONSTRUCTION_CONTRACT):
    body = {'construction_contract': construction_contract,
                   'project_id': project.get('project_id'), 'sources': project.get('sources'),
                   'workflow_contract_version':project.get('workflow_contract_version'),
                   'target_episodes':project.get('target_episodes'),
                   'production_language': production_language(project),
                   **({'workflow_intake': project['workflow_intake']} if 'workflow_intake' in project else {}),
                   'config': project.get('config'), 'names': names, 'resources': resources,
                   'story_units': batch.get('story_units'),'coarse_segments':batch.get('coarse_segments'),
                   'speech_pauses':batch.get('speech_pauses'),
                   **({'appearance_classification': appearance_classification(batch)}
                      if 'appearances' in batch else {})}
    if 'distinct_shot_contract' in project:
        body['distinct_shot_contract'] = project['distinct_shot_contract']
    if 'narration_cue_contract' in project:
        body['narration_cue_contract'] = project['narration_cue_contract']
    if 'workflow_intake' in project:
        validator = Path(__file__).with_name('workflow_intake.py')
        body['intake_validator_sha256'] = hashlib.sha256(validator.read_bytes()).hexdigest()
    if any(key in project.get('sources', {}) for key in ('extraction_handoff', 'adaptation_handoff', 'localization_handoff')):
        from runtime_config import handoff_dependencies
        dependencies = handoff_dependencies()
        body['handoff_dependencies'] = {name: {'path': str(path),
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None}
            for name, path in dependencies.items() if name != 'resolver_sha256'}
        require(body['handoff_dependencies']['resolver']['sha256'] == dependencies['resolver_sha256'],
                'SKILLS_ROOT_RESOLVER_CHANGED')
    if 'unassigned_images' in resources.get('upstream', {}):
        root = Path(project['_path']).parent if project.get('_path') else None
        body['unassigned_image_current'] = (unassigned_image_inventory(resources, root)
            if unassigned_snapshot is None else unassigned_snapshot)
    if 'image_inputs' in resources.get('upstream', {}):
        root = Path(project['_path']).parent if project.get('_path') else None
        body['image_inputs_current'] = (image_input_snapshot(resources, root)
            if image_snapshot is None else image_snapshot)
    if project.get('remake'):
        root = Path(project['_path']).parent if project.get('_path') else Path.cwd()
        body['remake'] = project['remake']
        body['remake_dependencies'] = remake_contract.referenced_files(project, root)
    return hashed(body)


def _narration_source_segments(script, *, strict_episodes=()):
    """Read explicit script labels only, without changing stored story units."""
    if script is None:
        return {}
    labels = {}
    episodes = script if isinstance(script, list) else script['episodes']
    for episode in episodes:
        eid = str(int(episode['episode'])).zfill(2)
        for si, scene in enumerate(episode['scenes'], 1):
            scene_label = scene.get('segment', episode.get('segment'))
            for bi, beat in enumerate(scene['beats'], 1):
                label = beat.get('segment', scene_label)
                if isinstance(label, str):
                    label = label.strip().upper().removesuffix('段').strip()
                    if re.fullmatch(r'[A-Z]+', label):
                        labels[f'/{eid}/scenes/{si}/beats/{bi}'] = label
                        continue
                if eid in strict_episodes and any('segment' in item for item in (episode, scene, beat)):
                    raise ValueError(f'SCRIPT_MASTER_SEGMENT_INVALID:/{eid}/scenes/{si}/beats/{bi}')
    return labels


def post_narration_plan(project, units, input_sha256, *, script=None):
    """Break out the external lines before a shot plan or a recording exists."""
    language = production_language(project)
    targets = {str(value).zfill(2) for value in project['target_episodes']}
    labels = _narration_source_segments(script)
    dialogue_since_narration = set()
    rows = []
    for unit in units:
        episode = str(unit['episode']).zfill(2)
        if episode not in targets:
            continue
        kind = unit['type']
        if kind in DIALOGUE_TYPES:
            dialogue_since_narration.add(episode)
        if kind not in ('vo', 'os'):
            continue
        pointer = unit.get('source_pointer')
        for start, end in source_sentence_ranges(unit['text'])[0]:
            line = unit['text'][start:end]
            if not line.strip():
                continue
            if language.split('-')[0].lower() == 'zh':
                count = len(re.findall(r'[\u3400-\u9fff]', line))
                seconds = count / 5 if count else None
            else:
                count = sum(any(ch.isalnum() for ch in token) for token in line.split())
                seconds = count * .315 if count else None
            rows.append({'episode': episode, 'unit_id': unit['id'], 'source_range': [start, end],
                         'source_pointer': pointer, 'type': kind,
                         'speaker_ids': speaker_ids(unit), 'language': language, 'text': line,
                         'estimated_seconds': round(seconds, 3) if seconds is not None else None,
                         'break_before': episode in dialogue_since_narration})
            dialogue_since_narration.discard(episode)
            if pointer in labels:
                rows[-1]['segment'] = labels[pointer]
    return {'input_sha256': input_sha256, 'script_sha256': project['sources']['script']['sha256'],
            'timing_status': 'estimated_not_recorded', 'sentences': rows}


def _source_voice_direction(unit, language):
    return {key: copy.deepcopy(unit[key]) for key in ('tone_zh', 'tone_' + language)
            if text(unit.get(key))}


def _source_voice_directions(units, targets, language, kinds):
    directions = []
    for unit in units:
        if str(unit['episode']).zfill(2) in targets and unit['type'] in kinds:
            supplied = _source_voice_direction(unit, language)
            if supplied:
                directions.append(dict(unit_id=unit['id'], speaker=unit['speaker'], type=unit['type'], **supplied))
    return directions


def _source_scene_rows(batch, targets, layout=None):
    """Group by source scene position, preserving empty scenes as unknown gaps."""
    scenes = []
    for unit in batch['story_units']:
        episode, scene_id = str(unit['episode']).zfill(2), unit.get('scene_id')
        pointer = re.fullmatch(r'/([0-9]+)/scenes/([1-9][0-9]*)/beats/[1-9][0-9]*',
                               str(unit.get('source_pointer', '')))
        source_key = (episode, int(pointer.group(2))) if pointer and pointer.group(1).zfill(2) == episode else None
        key = (episode, scene_id, source_key)
        if not scene_id:
            if not scenes or scenes[-1] is not None:
                scenes.append(None)
            continue
        if not scenes or scenes[-1] is None or (scenes[-1]['episode'], scenes[-1]['scene_id'],
                                                scenes[-1]['_source_key']) != key:
            scenes.append({'episode': episode, 'scene_id': scene_id, '_source_key': source_key,
                           'scene_heading': unit.get('scene_heading', ''), 'units': []})
        scenes[-1]['units'].append(unit)
    by_key = {scene['_source_key']: scene for scene in scenes if scene is not None and scene['_source_key']}
    positions = {tuple(key): i for i, key in enumerate(layout or []) if key is not None}
    def clean(scene):
        return {key: copy.deepcopy(value) for key, value in scene.items() if key != '_source_key'}
    rows = []
    for scene in scenes:
        if scene is not None and scene['episode'] in targets:
            row = clean(scene)
            index = positions.get(scene['_source_key'])
            previous_key = layout[index - 1] if layout is not None and index is not None and index else None
            prior = by_key.get(tuple(previous_key)) if previous_key is not None else None
            if prior is not None and prior['episode'] != scene['episode']:
                a, b = prior['episode'], scene['episode']
                if not (a.isdecimal() and b.isdecimal() and int(b) == int(a) + 1):
                    prior = None
            row['previous_scene'] = clean(prior) if prior is not None else None
            rows.append(row)
    return rows


def _source_index_observation(project, root, batch, names):
    """Observe actual registered source bytes before trusting a predecessor.

    Matching the adopted index does not establish that the adopted source itself
    is complete or that its meaning has been reviewed against the original.
    """
    from prompt_workflow import ep, normalize_script, resolve, sha_equal

    result = {'status': 'source_unavailable', 'observed_sha256': {}}
    if root is None:
        return result
    try:
        sources = project['sources']
        parsed = {}
        for role in ('script', 'names'):
            ref = sources[role]
            data = resolve(ref, root).read_bytes()
            actual = hashlib.sha256(data).hexdigest()
            result['observed_sha256'][role] = actual
            if not sha_equal(actual, ref.get('sha256')):
                result['status'] = 'source_changed'
                return result
            parsed[role] = json.loads(data.decode('utf-8-sig'))
        if parsed['names'] != names:
            result['status'] = 'names_mismatch'
        elif batch.get('story_units') != normalize_script(
                parsed['script'], names, fixed_export.enabled(project), language=production_language(project)):
            result['status'] = 'index_mismatch'
        else:
            episodes = parsed['script'] if isinstance(parsed['script'], list) else parsed['script']['episodes']
            layout = []
            for episode in episodes:
                episode_id = ep(episode['episode'])
                scenes = episode['scenes']
                # Empty scenes and entirely empty episodes are real gaps, not evidence
                # that the next nonempty source can inherit the earlier state.
                layout.extend([(episode_id, i) for i in range(1, len(scenes) + 1)] or [None])
            result['source_layout'] = layout
            result['status'] = 'verified_index'
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        # Unknown source remains unknown; it must not be promoted to a predecessor.
        pass
    return result


def _trusted_source_scene_rows(batch, targets, observation):
    return _source_scene_rows(batch, targets, observation.get('source_layout')
                              if observation['status'] == 'verified_index' else None)


def context(project, resources, batch, names, *, construction_contract=CURRENT_CONSTRUCTION_CONTRACT, script=None):
    require(construction_contract in CONSTRUCTION_CONTRACTS, 'DRAFT_CONSTRUCTION_CONTRACT_REQUIRED')
    items, problems = planning_items(resources)
    require(not problems, 'DRAFT_PENDING_IMAGES:' + str(problems))
    language=production_language(project)
    targets={str(e).zfill(2) for e in project['target_episodes']}
    if any(str(u['episode']).zfill(2) in targets and u['type'] in SPEECH for u in batch['story_units']):
        spoken_language(project)
    directions = _source_voice_directions(batch['story_units'], targets, language, SPEECH)
    source_observation = _source_index_observation(
        project, Path(project['_path']).parent if project.get('_path') else None, batch, names)
    source_scenes = _trusted_source_scene_rows(batch, targets, source_observation)
    source_episodes = sorted({str(u['episode']).zfill(2) for u in batch['story_units']})
    coarse_appearances(batch)
    coarse_episodes = {coarse_episode(row) for row in batch.get('coarse_segments') or []}
    image_root = Path(project['_path']).parent if project.get('_path') else None
    image_inputs = image_input_snapshot(resources, image_root)
    unassigned_images = unassigned_image_inventory(resources, image_root)
    from voice_video import review_view
    routes = resources.get('voice_routes', [])
    video_previews = [review_view(route, project, resources, names) for route in routes
        if (not voice_sample_archived(route) and isinstance(route.get('design'), dict)
            and isinstance(route['design'].get('video'), dict))]
    projected_routes = [dict(route, design={'status': 'archived_4s'}) if voice_sample_archived(route)
                        else copy.deepcopy(route) for route in routes]
    ten = shot_design.enabled(project)
    movement_rule = ('不同取景可连续固定。相邻真实切镜采用同一主运镜时，核切出和切入两端成对动作与方向'
                     if ten else '不同取景的固定镜或同族运动可以相邻，不单因motion相同拒绝')
    view = {'project_id': project['project_id'], 'construction_contract': construction_contract,
            'input_sha256': input_subject(project, resources, batch, names, construction_contract=construction_contract,
                image_snapshot=image_inputs, unassigned_snapshot=unassigned_images),
            'production_language': language,
            'source_units': [u['id'] for u in batch['story_units']],
            'source_scenes': source_scenes,
            'source_index_status': source_observation['status'],
            'source_voice_directions':directions,
            'intake': {'coarse_segments': copy.deepcopy(batch.get('coarse_segments')),
                'appearances': copy.deepcopy(batch.get('appearances')),
                'code_design': copy.deepcopy(resources.get('code_design')),
                'image_inventory': image_inventory(resources, image_root, input_snapshot=image_inputs,
                    unassigned_snapshot=unassigned_images),
                **({'image_input_scope': image_inputs['scopes']} if image_inputs is not None else {}),
                'voice_routes': projected_routes,
                **({'voice_video_previews': video_previews} if video_previews else {}),
                'source_episodes': source_episodes,
                'source_episodes_without_coarse_rows': [e for e in source_episodes if e not in coarse_episodes],
                'next': 'code_design的reviewed只表示完整交接声明映射已核；依据源中的实体/状态及资源声明逐条核码，basis如实列来源，不把未看图写成已看。缺图/未视觉核验保留原媒体待核，身份状态冲突另核，pending不能自动放行。先实核图片代号、全采用范围粗段人物（含静默者）与音色分流，再细写；粗场不等于最终30秒段，字段存在或集覆盖不证明已审。先对完整采用源核人物、场景、道具和确需状态与实际图片，已确认缺口复用pending_images；清单只证明登记文件存在性，不证明源需求齐全或身份适配。写词按图片齐备正常用码，单段人物原规则不变，缺图只在最终汇总。细镜后复核新增状态与重分段差异。缺音频不阻止文字设计。' +
                        ('未归属候选仅是已给图片，按来源实际查看；未核身份或未覆盖的输入范围不能算真缺或采用。' if any(k in resources.get('upstream', {}) for k in ('unassigned_images', 'image_inputs')) else '')},
            'resources': [{'id': r['id'], 'code': r.get('code'), 'name': r.get('name'),
                           'entity_id': r.get('entity_id'), 'kind': r.get('kind'),
                           'state_id': r.get('state_id'), 'usage': r.get('usage', []),
                           'selection': r.get('selection'), 'file': copy.deepcopy(r.get('file')),
                           'embedded_environment': copy.deepcopy(r.get('embedded_environment')),
                           'current_use_limit': r.get('current_use_limit'),
                           **{key: copy.deepcopy(r[key]) for key in
                              ('current_reference_observation', 'reference_board_usage') if key in r},
                           **resource_reference_forms(names, r)}
                          for r in items.values()],
            'construction': {
                 'limits': copy.deepcopy(project['config']),
                  'shot_sizes': list(columns.SIZES + (columns.WIDE_SIZES if project.get('config', {}).get('wide_shot_contract') == 'ordinary-wide/1' else [])),
                  'empty_shot_caps': dict(EMPTY_SHOT_CAPS),
                  'empty_shot_timing': '兼容功能类别值不授予镜长；所有类别仍读取timing_context的普通/绝对上限及真实用途例外，不另设类别硬限。',
                  'timing_context': timing_context(project),
                 'sound': {'language': project.get('config', {}).get('language'),
                           'soundscape': '场次只填必要且在该范围持续成立的声场，允许空字符串；划纸、关门等随动作起止的物理声放当镜sfx。源内无词笑、叹息、呻吟等人声写picture的本人可听自然表演，不造speech/台词/Audio，sfx不重复；有原词仍沿原speech声型。逐镜同读sound_context的当前声场、音效与实际VO/OS口部指令，结束的事件声不能沿场次头部复活。不另写全局语言或替换本人音色。源图文填空声场和无音效。'},
                'camera': '普通真实新切镜按现行景别和机位构图规则选择；' + movement_rule + '；continue保留实际摄影并累计同一摄影单元时长。helper调用prepare_photography核显式摄影，不按景别或位置关键词默认高度/角度，也不把位置拼成移动方向。儿童眼平、蹲坐人物和俯看实物须据实际姿态选择；无依据不补成人高度。composition及含人物的camera_pos逐镜按起态与动作选择。仅将当镜可见部位写入构图：例如眼睛、手和脚位不能在中近景同时硬塞；若确需脚位，选择可容纳的景别或明确运镜何时拍到脚，不因状态保留脚位就要求脚入画。合法脸手组合与真实先后俯仰仍保留。将当前构图与本镜真实姿态和手物对读；腰上裁界若同时要求膝上手可见，先核是否真的抬膝或改取景，不能为保状态把画外部位硬塞入画，也不凭词表自动判几何。',
                 'resources': '本镜可见人物与动物只列所需版本，画外或历史职责用context；道具逐镜选择，不复制全场资源。helper用prepare_visibility显式选择三类列表，缺选择/None拒绝；不得按VO/OS自动设mouth=[]。把本镜构图、visibility与实际状态同屏读，结构正确不证明嘴部与声型相容。视觉仅用当前accepted_forms或明确图码；道具明确对象在原raw构造处直接插入items[已选资源ID]["code"]，不要先写通称再期待解析器按文件名猜码；部件词、普通环境和源原字不作全局替换。同镜末态有一次码不证明其它视觉字段已经对应。未登记简称不自动识别，确需简称先显式登记唯一alias；视线中的画外人物用既有context_resource_ids承接。',
                'environment': {'kind': 'scene、embedded或described；无人物无声的源内平面文字用source_graphic', 'resource_id': '实景/嵌入图才绑定本项目真实资源ID；described不填', 'label': 'described填写有据文字环境，不写资源ID/码', 'basis': '源场与该环境对应的具体依据'},
                 'state': '开场先读source_scenes的当前场和经登记源索引核对后的紧前场；前场未知时实核完整采用原稿，不猜、不自动继承。索引一致不代表原稿提取完整或语义审核通过。全局description只写耐久环境，门开闭等当下物态留initial_state。逐镜用project_state投影，将实际起态、picture、末态就地显示并读完再写入，不把未读的大数组当检查。space只存位置/朝向/姿态，不埋易变持物、视线或展开状态；接触解除同时更新双方身体、手物和实物落点，收合物体后核全部四分量。闭门后的摄影不得凭空穿门，开门过程则按可见阶段设计。未变字段不重抄，静态镜允许{}。gaze省略继承、文字替换、null清除；双向对视分别更新双方，不用身体朝向代目线。本镜最终视线而非中途短暂视线进入末态，内部说明只放工作资料。',
                'speech': '先确定完整旁白和自然清楚声窗，再排镜头和段界；画面不足增加有效镜头或段落，不删词、改序、赶读或机械提速。完整声句连续跨镜不重启，语速提示仅作计划诊断而非试听通过。先选本片实际原文及明确当前源start，用prepare_speech_span严格相等后派生原数字区间，不手算end、不搜索或归一化、不自动分句/切镜，也不新增声音游标表。旧数字区间兼容；刻意词内选择仍须完整声句/声窗判断，不因source_valid为真就签表达通过。同一声片显式写入当前本人及声型对应的voice_id、真实声窗与performance；明确多人齐声用一条speech和按源speakers顺序对应各本人路由的voice_ids，原句和声窗共用，不复制发声；纯定位不替选路由；正式prepare与compose共用绑定核验，不查Audio文件。按声源人物、当下目标和源话轮逐片显式选performance，可自然平静或延续同一语气；不能用语言/原文保护指令或helper默认值代替选择。source_voice_directions及当前source_speech.source_direction保留实际源方向；把本片适用的明确受听/发声对象限定写进现有performance，再选具体表达。不从OS标签或听者反应猜独占听者，不整份复制跨句情绪来重启表演，不把声音对象补为可见人物。VO/OS不让画内人物说台词或按旁白/内心声对口型；有源自然非语言张口可与原声并行，不为藏嘴拆镜或挪VO，不自动新增发声。同句跨镜保持真实连续声窗，不能每镜机械留相同头尾静音；完整句间可自然停顿，明确句内停顿沿用speech_pauses并待审。',
                'action': '先排完整声句包内的观看递进，再选镜头。无语言动作镜沿当前event.unit_ids实读来源，可speech=[]；不为证明动作来源填source_literal_spans，该字段会把原字写进画面，只供源明确要求展示的片名、屏幕、信件或标牌。VO只限制实际口部，不冻结身体过程；源内收拾、整理等动作可按未完成阶段与VO并行，已完成阶段不重做。不要先给动作一镜，再为每个VO片段循环拍同一悬持物体；换景别或改时长小数不产生新的观看用途。静听、等待和有动机的停手仍合法，不强迫每镜动作。完整静态原action保留action_ids，并显式选择action_seconds=0，仅限有源且无动作阶段；不从空changes猜静态，动态/混合过程仍独立正预算。VO或对白承载的真实身体过程也先独立估时；helper原样传显式action_seconds/action_phases，不按源类型过滤，不从duration补值。prepare与compose共用已有声明的预算校验，最终保留预算。已知状态文字差异只提示定位，同义静态改写不强造动作，起末态相同的返回动作仍须实读过程。',
                'review': '来源、可见过程、真实末态和表达仍需逐镜判断，构造成功不代表内容或媒体通过。'},
            'scope': 'Current construction inputs only; not adoption or review.'}
    if ten:
        view['construction']['sound']['soundscape'] = ('持续声场写在本场。分镜选型 vocal 记录有来源的无词人声或动物声，'
            '写明主体、声音及发生时点；effects 记录场内、切镜或强调音效。两栏按真实事件延续，原话仍按原声型处理。')
    if dialogue_only(project):
        view['post_narration'] = post_narration_plan(project, batch['story_units'], view['input_sha256'], script=script)
        view['construction']['speech'] += ('台本先拆完整句。旁白/内心独白的原句和计划声窗留在台本供后配；'
            '画面预留实际内容和时长，正片每镜的旁白栏一律为无。仅现场及原画外对白生成语音。'
            '同镜的后配和对白可顺序安排在不重叠声窗，按台本先后；后配不作为视频生成声桥。')
    if prompt_presentation.distinct_shots(project):
        view['construction']['camera'] += ' 每个公开编号必须有可辨的新开幅。先核上一镜末幅与本镜首幅；摄影改变画幅时在camera_note写首尾取景边界，人物动作及其结果写入画面。'
        if project.get('remake') and image_root is not None:
            view['source_cut_plan'] = remake_contract.source_cut_plan(project, image_root, batch=batch)
    view['intake']['adopted_design_attention'] = _adopted_design_attention(project, batch)
    view['construction']['camera'] = VISIBLE_PROCESS_ORDER + view['construction']['camera']
    view['construction']['camera'] += shot_writing(project)
    if prompt_presentation.sequential_cues(project):
        view['construction']['speech'] += ('先按台本排完整声句，可在句中切换画面，声音沿同一气口接续。'
            '前句在本镜收尾时，下一句可以留在同镜，按原序分写两个互不重叠的声窗。'
            '完整原句与本句音色只在起声镜出现，后配旁白仍只留在参考台本。')
    elif prompt_presentation.narration_onsets(project):
        view['construction']['speech'] += ('先把每句旁白/内心独白的起声与收声落在原声窗，换句处选相邻镜真实切点。'
            '同一句可跨镜，续镜保留声片、声主与说法；由编译器只在首镜挂一次音色。演绎说明只写读法。')
    view['construction']['state'] += (
        '新写raw同时填写end_state，清楚写出后镜及跨段所需真实结果和持续关系；'
        'picture自己写必要手物起态与可见过程，不靠自动全量起态补足。'
        '新末态的视觉主体用当前scope已选正式码/临时代号，或登记全名交原resolver解析；'
        '不新造未登记简称，画外对象按原context绑定；被说出的姓名词与源原字不作出镜身份替换。'
        '完整state_facts保留；未变的画外接触、持物、视线和伤态仍可能必需，不按变化量自动删。'
        '历史未填end_state的计划保留原展开，迁移在副本逐镜复查。')
    view['construction']['state'] += COPY_CLARITY
    view['construction']['sound']['mouth_selection'] = (
        '准备视图sound_context.mouth_subjects列出本镜声明可见嘴部的实际人物及绑定，'
        '先核真实取景再在picture用具体代号写闭口或源自然口部动作；画外对白中同一人的可见回忆形象也不对口型。'
        '画外旁白声主不因发声而变成闭口对象；本人真实入镜且嘴可见仍列入。'
        '不自动全员闭口，不为肩手或无人镜补脸；此投影不是嘴部已可见、已闭口或审核通过。')
    if not dialogue_only(project):
        view['construction']['speech'] += VO_WRITING
    view['construction']['sound']['writing'] = SOUND_WRITING
    if sound_decisions.enabled(project):
        view['source_sound_decision_context'] = sound_decisions.source_context(project, batch)
    view['construction']['expression'] = (
        '画面简写人物代号＋当刻情绪＋主要可见表演，主体/对象用本段已定义的具体C1/C2等，不写泛称主角/对方；'
        '按当刻情绪写愤怒大喊、惊恐呼喊或喜悦欢呼等实际说话动作，压住怒意追问也照实写；大喊不自动是愤怒，不以泛泛讲话或堆微动作代替。'
        'performance写实际声主的情绪＋必要读法，保留原句及声音方向；例如愤怒喝止、字头有力，不能只写低声或句间紧接。'
        '主角VO按本人当时已知和感受讲，配角情绪留其画面/原对白；外部旁白的身份与音色不改，源已有VO/OS不删。'
        '“父亲愤怒、主角害怕”分别表现，不把父亲的怒意套给旁白。“委屈而哽咽，自然收尾”归声音，“望着父亲”归picture。'
        '关键冲突放足但不机械加哭抖喊；简明不按字数压缩，打戏消费专业方案，写足必要来向/肢体或武器/对象/应对/接触落空/受力和落位。'
        '复杂攻防可跨镜接力，保住原手物、接触过程与结果，取景只写可见部位，不新增招式或延长镜头凑动作。'
        '静默不强加声，VO不对旁白口型且允许有源自然口部表演；切镜不重启反应。音色视频可持续同一主情绪。具体判断见emotion-expression.md。')
    view['construction']['action'] += (
        '正式/2准备与恢复从action_history_from_plan读取实际采纳前缀，传入prepare/window；'
        '同集跨事件/场次/段界不清历史。实读action_attention并核原稿触发、同一主体/物体/事件/阶段；'
        '换ID、同义改写、空changes、非空restart_basis都不能替代原稿依据。持续拿着/注视、合法等待与有源再次执行保留。')
    if _fixed_opening_work_note(project):
        view['intake']['fixed_opening_attention'] = (
            '固定开头含项目工作说明，普通视频段会复制它；按实际用途清理，'
            '纯源图文段使用自己的开头，不将未输出字段误作正文。')
    elif _possible_fixed_opening_work_note(project):
        view['intake']['fixed_opening_attention'] = (
            '固定开头有可能属于剧情的测试或项目配置表述；普通视频段会复制它，'
            '对照剧本判断是否为工作说明，不自动判错或改写。')
    policy = project.get('config', {}).get('camera_policy', {})
    exceptions = policy.get('adjacency_exceptions', []) if isinstance(policy, dict) else []
    if isinstance(exceptions, list) and any(isinstance(row, dict) and 'wide_pair' in row for row in exceptions):
        view['construction']['scoped_fullwide_attention'] = (
            '仅本项目有用户明确批准的两镜全景时，逐镜绑定相邻原声句及具体机位；'
            '该提示不证明授权记录有效，普通景别、运动及时长规则不变。')
    if any(k in resources.get('upstream', {}) for k in ('image_inputs', 'unassigned_images')):
        require(view['input_sha256'] == input_subject(project, resources, batch, names, construction_contract=construction_contract),
                'DRAFT_INPUT_CHANGED_DURING_CONTEXT')
    return view


def _facts(value, known, *, initial=False, allow_empty_rows=False):
    require(isinstance(value, dict) and (bool(value) or not initial), 'DRAFT_STATE_OBJECT_REQUIRED')
    for identity, row in value.items():
        require(identity in known and isinstance(row, dict) and (row or allow_empty_rows) and not set(row) - STATE_FIELDS,
                'DRAFT_STATE_ID_OR_FIELDS:' + str(identity))
        require(all(text(v) or (k == 'gaze' and v is None and not initial)
                    for k, v in row.items()), 'DRAFT_STATE_TEXT_REQUIRED:' + identity)
        if initial:
            require(text(row.get('space')), 'DRAFT_INITIAL_SPACE_REQUIRED:' + identity)


def project_state(current, changes, known):
    """Expose the actual before/after for writing; never infer a missing delta."""
    _facts(current, known, allow_empty_rows=True)
    _facts(changes, known)
    require(set(changes) <= set(current), 'DRAFT_NEW_STATE_NEEDS_EXPLICIT_SCENE_ENTRY')
    start = copy.deepcopy(current)
    end = copy.deepcopy(current)
    for identity, values in changes.items():
        for field, value in values.items():
            if field == 'gaze' and value is None:
                end[identity].pop(field, None)
            else:
                end[identity][field] = value
    return {'start': start, 'end': end}


def prepare_photography(photography, *, graphic=False, source_camera=None):
    """Shared author/compose validation; supplies no height, angle or path default."""
    p = copy.deepcopy(photography)
    required = ('composition',) if graphic else (() if source_camera is not None else columns.REQUIRED_FIELDS)
    require(isinstance(p, dict) and all(k in p for k in
            required + ('body', 'optics', 'time_mode', 'relation')),
            'DRAFT_EXPLICIT_CAMERA_REQUIRED')
    require(not graphic or not set(p) - columns.GRAPHIC_PHOTO_FIELDS, 'DRAFT_GRAPHIC_PHYSICAL_CAMERA_FORBIDDEN')
    require(graphic or all((k not in p or p[k] is None) and source_camera is not None
                          or positive(p.get(k)) for k in columns.NUMERIC_FIELDS), 'DRAFT_CAMERA_NUMBERS_REQUIRED')
    require(source_camera is not None or (graphic or all(text(p[k]) for k in ('camera_pos', 'camera_angle', 'dof'))) and
            isinstance(p['composition'], list) and p['composition'] and all(text(x) for x in p['composition']),
            'DRAFT_CAMERA_COMPOSITION_REQUIRED')
    require(p['relation'] in ('opening', 'cut', 'continue'), 'DRAFT_CAMERA_RELATION_REQUIRED')
    motion = ('graphic' if graphic else source_camera['motion'] if source_camera is not None else
              {'zoom': 'zoom', 'rack_focus': 'rack_focus', 'dolly_zoom': 'dolly_zoom'}.get(p['optics'], p['body']))
    errors = columns._motion_errors({'motion': motion, 'photography': p,
                                    'environment': {'kind': 'source_graphic'} if graphic else {}},
                                    source=source_camera is not None)
    require(not errors, 'DRAFT_CAMERA_MOTION:' + str(errors))
    return p, motion


def prepare_visibility(visible, visibility, names, group_ids=()):
    """Shared explicit choices; no VO default, inferred face or semantic pass."""
    fields = ('partial_ids', 'offscreen_ids', 'mouth_visible_ids')
    require(isinstance(visible, list) and all(isinstance(e, str) for e in visible)
            and isinstance(visibility, dict)
            and all(isinstance(visibility.get(k), list)
                    and all(isinstance(e, str) for e in visibility[k]) for k in fields),
            'DRAFT_EXPLICIT_VISIBILITY_REQUIRED')
    require(len(visible) == len(set(visible)) and all(e in names for e in visible),
            'DRAFT_VISIBLE_IDENTITY_INVALID')
    errors = []
    visibility_checks({'visible_ids': visible, 'visibility': visibility}, names, 'new',
                      lambda *a: errors.append(a), group_ids=group_ids)
    require(not errors, 'DRAFT_VISIBILITY:' + str(errors))
    return copy.deepcopy(visibility)


def _state_text(state, ids, fields, names, items):
    parts=[]
    for identity in dict.fromkeys(ids):
        if identity not in state:continue
        entry=names.get(identity,{})
        bound=[r for r in items.values() if r.get('entity_id')==identity or r.get('id')==identity]
        forms=reference_text.identity_forms(entry)+[r['code'] for r in bound if text(r.get('code'))]
        label=entry.get('name') or next((r.get('code') or r.get('name') for r in bound),identity)
        seen=set()
        for field in fields:
            value=state[identity].get(field)
            if not text(value):continue
            ambiguous_hand = field == 'hands' and re.fullmatch(r'\s*(?:画外未见|画外不可见|未见|未知|不明|未确认|未记录)[。.!！\s]*', value)
            if field=='gaze':
                parts.append(label+'视线：'+value)
            elif value not in seen or ambiguous_hand:
                owned=any(re.match(reference_text.identity_pattern(form),value.lstrip(),re.I) for form in forms)
                parts.append(label+'手部：'+value if ambiguous_hand else value if owned else label+'：'+value)
                seen.add(value)
    return '；'.join(parts)


def _retained_relation_attention(view, names, raw_picture, items):
    """State wording changed: show related retained values, never infer movement."""
    owners, spellings = {}, set()
    for identity, entry in names.items():
        for form in reference_text.identity_forms(entry):
            spellings.add(form)
            owners.setdefault(reference_text.identity_key(form), set()).add(identity)
    for binding in view['bindings']:
        identity = binding.get('entity_id') or binding.get('id')
        for form in binding.get('accepted_forms', []) + ([binding['code']] if text(binding.get('code')) else []):
            spellings.add(form)
            owners.setdefault(reference_text.identity_key(form), set()).add(identity)
    pattern = re.compile('|'.join(reference_text.identity_pattern(form)
                         for form in sorted(spellings, key=lambda form: (-len(form), form))), re.I) if spellings else None
    start, end = view['state_facts']['start'], view['state_facts']['end']
    # Only co-referenced props are relevant; this does not infer contact or containment.
    try:
        picture = '；'.join(part for protected, part in reference_text.literal_parts(raw_picture) if not protected)
    except reference_text.LiteralBoundaryError:
        picture = ''
    props = {}
    for binding in view['bindings']:
        if binding.get('kind') != 'prop' or binding.get('reference_role') != 'visible_reference':
            continue
        forms = binding.get('accepted_forms', []) + [binding.get('code')]
        if any(text(form) and re.search(reference_text.identity_pattern(form), picture, re.I) for form in forms):
            for identity in dict.fromkeys((binding.get('id'), binding.get('entity_id'))):
                if identity in start:
                    props[identity] = binding
    actors = {item.get('entity_id') for item in items.values() if item.get('kind') in ('character', 'animal')}
    nonactors = {item.get('entity_id') for item in items.values() if item.get('kind') not in ('character', 'animal')}
    prop_ids = {identity for item in items.values() if item.get('kind') == 'prop'
                for identity in (item.get('id'), item.get('entity_id')) if identity}
    actors.update(identity for identity, entry in names.items()
                  if text(entry.get('direct_description')) and identity not in nonactors)
    paired, unresolved = set(), set()
    for difference in view['known_state_text_differences']:
        target = difference['entity_id']
        forms = reference_text.identity_forms(names.get(target, {}))
        for binding in view['bindings']:
            if target in (binding.get('id'), binding.get('entity_id')):
                forms += binding.get('accepted_forms', []) + ([binding['code']] if text(binding.get('code')) else [])
        retained = []
        for identity, facts in start.items():
            for field in ('space', 'hands', 'state', 'gaze') if identity == target else ('space', 'hands', 'gaze'):
                value = facts.get(field)
                if not text(value) or value != end.get(identity, {}).get(field):
                    continue
                if identity == target:
                    reference = 'self'
                else:
                    try:
                        authored = '；'.join(part for protected, part in reference_text.literal_parts(value) if not protected)
                    except reference_text.LiteralBoundaryError:
                        continue  # The ordinary visual resolver still checks authored output.
                    keys = {reference_text.identity_key(form) for form in forms}
                    matched = [match.group() for match in pattern.finditer(authored)
                               if reference_text.identity_key(match.group()) in keys] if pattern else []
                    if matched:
                        reference = ('ambiguous_current_name' if all(len(owners.get(reference_text.identity_key(form), ())) > 1
                                     for form in matched) else 'explicit_current_reference')
                    elif (difference['field'] == 'space' and target in actors and identity in actors
                          and field == 'space' and (identity, field, value) not in unresolved
                          and re.search(r'(?:朝向|面对|看向)[^。；;，,\n]{0,32}?(?:蹲着|跪着|坐着|站着)', authored)):
                        reference = 'pose_qualified_direction_unresolved_owner'
                        unresolved.add((identity, field, value))
                    elif (difference['field'] == 'space' and target in prop_ids
                          and identity in actors and field == 'space'):
                        reference = 'moved_prop_position_relation_unresolved'
                    else:
                        continue
                retained.append(dict(entity_id=identity, field=field, value=value, reference=reference))
        if target in props and difference['field'] in ('space', 'state'):
            for rid in props:
                value = start.get(rid, {}).get('state')
                if (rid != target and props[rid] is not props[target] and (target, rid) not in paired
                        and text(value) and value == end.get(rid, {}).get('state')):
                    retained.append(dict(entity_id=rid, field='state', value=value, reference='same_picture_prop'))
                    paired.add((target, rid))
        difference['retained_facts_to_recheck'] = retained
        notes = []
        if difference['field'] == 'space' and any(row['field'] == 'gaze' for row in retained):
            notes.append('位置文字变化后重核本人及相关人物仍未变化的目线；可能仍合理，不自动判错。')
        if (target in prop_ids and difference['field'] == 'space' and
                any(row['field'] == 'space' and row['entity_id'] != target for row in retained)):
            notes.append('实物位置文字改变，以下人物位置文字未变；对照判断是否涉及该物、是否应改为固定落点。'
                         '持续持物、随物注视或真实跟随可成立，不自动移动人物或删除关系。')
        if any(row['reference'] == 'same_picture_prop' for row in retained):
            notes.append('本镜同引的另一道具状态未变；结合实际接触核是否仍成立，不自动判错。')
        if any(row['reference'] == 'pose_qualified_direction_unresolved_owner' for row in retained):
            notes.append('他人方向仍带姿态限定，但指向未确定；可能仍合理，对照实际人物重读，不自动改站位或判错。')
        if notes:
            difference['attention'] = '；'.join(notes)


def _nonverbal_sfx_attention(sfx):
    """Offer a neutral source check for explicit vocal-sound wording, never infer ownership."""
    try:
        authored = '；'.join(part for protected, part in reference_text.literal_parts(sfx) if not protected)
    except reference_text.LiteralBoundaryError:
        return None
    sound = r'(?:笑声|大笑|轻笑|笑出声|笑起来|哭声|哭泣|哭了|啼哭|呜咽|啜泣|抽泣|呻吟声|叹气声|叹息声|叹息|吸气声|呼气声|自然呼吸|呼吸声|鼻息|喘息|尖叫|叫嚷)'
    if re.search(sound, authored):
        return ('音效含明确发声词，请核实际声源与栏目：本人现场无词发声写入画面；'
                '播放、动物等按真实来源保留。本项不判定错误，无须为提示本身改稿。')
    return None


def _audio_reference_attention(sfx, speech, routes):
    codes = {code for code in reference_text.authored_resource_codes(sfx) if code.startswith('Audio')}
    current_voices = {vid for row in speech for vid in voice_ids(row)}
    bound = {row.get('code') for row in routes if row.get('id') in current_voices}
    unknown = sorted(codes - bound)
    if not unknown:
        return None
    return {'unbound_audio_codes': unknown, 'quality_verified_by_tool': False,
            'note': '本镜无对应声片的Audio引用须对原源核声音归属；可能涉及后续同段定义，不在准备时推断错误。本人现场无词叫嚷等放画面，物理音效放sfx；不添speech、不查音频文件，最终沿实际段定义检查。'}


def _source_action_evidence(project, root, raw):
    """Show the separately recorded source stages beside the actual current picture."""
    if not isinstance(project, dict) or root is None or not raw.get('source_fact_id'):
        return None
    ref = project.get('sources', {}).get('observations')
    if not isinstance(ref, dict) or not isinstance(ref.get('path'), str):
        return None
    path = Path(ref['path'])
    path = path if path.is_absolute() else Path(root) / path
    try:
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != str(ref.get('sha256', '')).lower():
            return {'status': 'observation_changed', 'observation_actual_sha256': actual,
                    'quality_verified_by_tool': False}
        ledger = json.loads(path.read_text(encoding='utf-8-sig'))
        if (ledger.get('protocol') != 'prompt-source-facts/1' or
                ledger.get('project_id') != project.get('project_id')):
            return None
        rows = [row for row in ledger.get('items', []) if isinstance(row, dict)
                and row.get('id') == raw['source_fact_id']]
        if len(rows) != 1 or rows[0].get('basis_type') != 'source_frame':
            return None
        fact = rows[0]
        paths = fact.get('action_paths', [])
        if not isinstance(paths, list):
            return None
        current_hashes = {}
        def current(reference):
            if not isinstance(reference, dict) or not isinstance(reference.get('path'), str):
                return {'reference': copy.deepcopy(reference), 'actual_sha256': None, 'current': False}
            source = Path(reference['path'])
            source = source if source.is_absolute() else path.parent / source
            if source not in current_hashes:
                try:
                    h = hashlib.sha256()
                    with source.open('rb') as stream:
                        for block in iter(lambda: stream.read(1024 * 1024), b''):
                            h.update(block)
                    current_hashes[source] = h.hexdigest()
                except OSError:
                    current_hashes[source] = None
            digest = current_hashes[source]
            return {'reference': copy.deepcopy(reference), 'actual_sha256': digest,
                    'current': digest is not None and digest == str(reference.get('sha256', '')).lower()}
        dependencies = [current(fact.get('evidence'))]
        if isinstance(fact.get('source_span'), dict):
            dependencies.append(current(fact['source_span'].get('video')))
        for action in paths:
            if not isinstance(action, dict):
                continue
            for anchor in action.get('anchors', []) if isinstance(action.get('anchors', []), list) else []:
                if not isinstance(anchor, dict):
                    continue
                span = anchor.get('source_span')
                if isinstance(span, dict):
                    dependencies.append(current(span.get('video')))
                evidence = anchor.get('evidence', [])
                if isinstance(evidence, list):
                    dependencies.extend(current(item) for item in evidence)
        return {'source_fact_id': fact['id'], 'registered_review_status': fact.get('status'),
                'source_span': copy.deepcopy(fact.get('source_span')), 'action_paths': copy.deepcopy(paths),
                'evidence_files': dependencies, 'picture': raw.get('picture'),
                'quality_verified_by_tool': False,
                'note': '对照真实源动作与当前画面；文件字节一致或有锚点不证明动作已实现或审阅通过。'}
    except (OSError, ValueError, TypeError, AttributeError):
        return {'status': 'observation_unavailable', 'quality_verified_by_tool': False}


def _adopted_design_attention(project, batch):
    if batch.get('project_id', project.get('project_id')) != project.get('project_id'):
        return {'status': 'unknown', 'targets': [], 'quality_verified_by_tool': False}
    ref = project.get('sources', {}).get('observations')
    root = Path(project['_path']).parent if project.get('_path') else None
    path = root / ref['path'] if root is not None and isinstance(ref, dict) and isinstance(ref.get('path'), str) else None
    if path is None:
        return {'status': 'unknown', 'targets': [], 'quality_verified_by_tool': False}
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return {'status': 'unknown', 'targets': [], 'quality_verified_by_tool': False}
    if (not isinstance(data, dict) or data.get('protocol') != 'prompt-source-facts/1'
            or data.get('project_id') != project.get('project_id') or not isinstance(data.get('items'), list)):
        return {'status': 'unknown', 'targets': [], 'quality_verified_by_tool': False}
    rows = {row.get('id'): row for row in data.get('items', []) if isinstance(row, dict)}
    targets = []
    for segment in batch.get('segments', []):
        for i, shot in enumerate(segment.get('shots', []), 1):
            row = rows.get(shot.get('source_fact_id'), {})
            if row.get('basis_type') != 'adopted_design':
                continue
            if any(not isinstance(row.get(phase, {}), dict) for phase in ('start', 'end')):
                return {'status': 'unknown', 'targets': targets, 'quality_verified_by_tool': False}
            differences = [{'phase': phase, 'entity_id': entity, 'registered': value,
                            'current': shot.get('state_facts', {}).get(phase, {}).get(entity)}
                           for phase in ('start', 'end') for entity, value in row.get(phase, {}).items()
                           if value != shot.get('state_facts', {}).get(phase, {}).get(entity)]
            visible_changed = set(row.get('visible_ids', [])) != set(shot.get('visible_ids', []))
            if differences or visible_changed:
                targets.append({'target': segment['id'] + '/shot%02d' % i,
                                'source_fact_id': row.get('id'), 'registered_review_status': row.get('status'),
                                'differences': differences, 'visible_changed': visible_changed})
    return {'status': 'pending_review' if targets else 'no_declared_design_difference', 'targets': targets,
            'quality_verified_by_tool': False,
            'note': '仅定位既有采用设计与当前正文的差异，不判断新设计正确；逐项核原稿和真实依赖后更新已审字段，未审留pending。相等不等于新验收，不重签未变项，source_frame事实不当本次制作设计改写。'}


def _opening_state(shot, names, items):
    if columns.source_graphic(shot):
        return shot['space']
    # Context identities do not project their entire offscreen state into this view.
    props = [rid for rid in shot['resource_ids']
             if items[rid].get('kind') not in ('character', 'animal', 'audio')]
    ids = shot['visible_ids'] + [items[rid].get('entity_id') for rid in props] + props
    return _state_text(shot['state_facts']['start'], ids,
                       ('space', 'hands', 'state', 'gaze'), names, items) or shot['space']


def _spatial_execution_context(facts, visible, names, items, bindings, shot=None):
    """Expose explicit gaze references and current offscreen facts; never infer sightlines."""
    frame_visible = set(visible)
    for binding in bindings:
        if binding.get('kind') == 'prop' and binding.get('reference_role') == 'visible_reference':
            frame_visible.update(key for key in (binding.get('entity_id'), binding.get('id')) if text(key))
    forms = {}
    for identity, entry in names.items():
        for form in [identity] + reference_text.identity_forms(entry):
            if text(form):
                forms.setdefault(form, set()).add(identity)
    for rid, item in items.items():
        identity = item.get('entity_id') or rid
        if text(item.get('code')):
            forms.setdefault(item['code'], set()).add(identity)
    for binding in bindings:
        if text(binding.get('code')) and text(binding.get('entity_id')):
            forms.setdefault(binding['code'], set()).add(binding['entity_id'])
    pattern = re.compile('|'.join(reference_text.identity_pattern(form)
        for form in sorted(forms, key=lambda form: (-len(form), form))), re.I) if forms else None
    owners = {}
    for form, identities in forms.items():
        owners.setdefault(reference_text.identity_key(form), set()).update(identities)
    gaze_rows = []
    for identity in dict.fromkeys(list(visible) + list(facts['start']) + list(facts['end'])):
        if not any('gaze' in facts[phase].get(identity, {}) for phase in ('start', 'end')):
            continue
        phases = {}
        for phase in ('start', 'end'):
            gaze = facts[phase].get(identity, {}).get('gaze')
            authored = text_contract._outside_literals(gaze) if text(gaze) else ''
            targets = []
            for match in pattern.finditer(authored) if pattern else []:
                candidates = sorted(owners[reference_text.identity_key(match.group())])
                targets.append({'reference': match.group(), 'entity_ids': candidates,
                    'states': [{'entity_id': key, 'in_frame': key in frame_visible,
                                'state': copy.deepcopy(facts[phase].get(key))} for key in candidates]})
            phases[phase] = {'gaze': gaze, 'targets': targets}
        gaze_rows.append({'entity_id': identity, 'owner_visible': identity in frame_visible, 'phases': phases})
    # Read inherited constraints even when picture advances but the author supplied no delta.
    subjects = list(dict.fromkeys(list(visible) + [key for row in bindings
        if row.get('reference_role') == 'visible_reference' and row.get('kind') == 'prop'
        for key in (row.get('entity_id'), row.get('id'))
        if key in facts['start'] or key in facts['end']]))
    body_relations = []
    for identity in dict.fromkeys(list(facts['start']) + list(facts['end'])):
        for field in ('space', 'hands', 'state'):
            phases = {}
            for phase in ('start', 'end'):
                value = facts[phase].get(identity, {}).get(field)
                authored = text_contract._outside_literals(value) if text(value) else ''
                targets = []
                for match in pattern.finditer(authored) if pattern else []:
                    candidates = sorted(owners[reference_text.identity_key(match.group())] - {identity})
                    if candidates:
                        targets.append({'reference': match.group(), 'entity_ids': candidates,
                            'states': [{'entity_id': key, 'in_frame': key in frame_visible,
                                'state': copy.deepcopy(facts[phase].get(key))} for key in candidates]})
                phases[phase] = {'value': value, 'targets': targets}
            if any(row['targets'] for row in phases.values()):
                body_relations.append({'entity_id': identity, 'field': field,
                    'owner_visible': identity in frame_visible, 'phases': phases})
    return {'gaze_targets': gaze_rows,
        'execution_picture': (shot or {}).get('picture'),
        'execution_framing': (shot or {}).get('framing'),
        'execution_states': {phase: {key: copy.deepcopy(facts[phase].get(key)) for key in subjects}
                             for phase in ('start', 'end')},
        'inherited_components': {key: [field for field, value in facts['start'].get(key, {}).items()
            if field in facts['end'].get(key, {}) and value == facts['end'][key][field]] for key in subjects},
        'body_relations': body_relations,
        'photography': copy.deepcopy((shot or {}).get('photography', {})),
        'subject_body_states': {phase: {key: copy.deepcopy(facts[phase].get(key)) for key in visible}
                                for phase in ('start', 'end')},
        'offscreen_states': {key: copy.deepcopy(value) for key, value in facts['start'].items() if key not in frame_visible},
        'offscreen_end_states': {key: copy.deepcopy(value) for key, value in facts['end'].items() if key not in frame_visible},
        'instruction': '逐项核本镜起末目线的真实对象、方向与遮挡；画外不等于不可见，门后人物也不自动可见。'
                       '结合全部当前画外状态和画面过程判断，未变目线也要核；歧义不择人，不自动改状态。'
                       '摄影前侧须注明参照人物还是台阶/门；把camera_pos、camera_angle、composition与同一凝望目标的位置同读。'
                       '正面看人物时，不能不解释就把人物所望的同一目标放在其身后；真实回头看身后可成立，不增造目标补答案。',
        'execution_instruction': '对照当前picture与人物/所选道具四分量，继承不等于已经复核。'
            '空changes也核目光目标、接触双方、同一车门身体侧与道具可操作状态；并读photography.camera_pos、composition与取景文字，不只核画面和末态。解除约束同步核被控者。'
            '腿架锁稳与轮刹是不同状态，不能用音效补造必要动作。相关人物换姿后重核他人仍带姿态限定的关系。'
            '同排精确引用只供定位，未解析的称呼仍须实读；持续接触、保持目线和反打左右变化可成立，不自动修改或判通过。',
        'quality_verified_by_tool': False}


def _prop_reference_attention(bindings, facts, picture):
    """Put selected prop identity and authored state together without judging them."""
    rows = []
    for binding in bindings:
        if binding.get('reference_role') != 'visible_reference' or binding.get('kind') != 'prop':
            continue
        file = binding.get('file')
        path = file.get('path') if isinstance(file, dict) else None
        filename = (PureWindowsPath(path).name if '\\' in path else Path(path).name) if isinstance(path, str) else None
        identities = [key for key in dict.fromkeys((binding.get('entity_id'), binding.get('id'))) if key is not None]
        states = {key: {'start': copy.deepcopy(facts['start'].get(key)),
                        'end': copy.deepcopy(facts['end'].get(key))}
                  for key in identities if key in facts['start'] or key in facts['end']}
        rows.append({'resource_id': binding.get('id'), 'entity_id': binding.get('entity_id'),
                     'code': binding.get('code'), 'filename': filename,
                     'accepted_forms': copy.deepcopy(binding.get('accepted_forms', [])),
                     'reference_observation': binding.get('current_reference_observation'),
                     'current_use_limit': binding.get('current_use_limit'), 'states': states})
    if not rows:
        return None
    return {'picture': picture, 'resources': rows, 'identity_verified_by_tool': False,
            'note': '并排核本镜所选文件、代号与画面/物态是否为同一实物；不自动判断身份或采用。'}


def _global_scene(scene, items):
    prefix = (columns.scene_text(scene, items) if columns.source_graphic(scene) or scene['environment'].get('kind') == 'described' else items[scene['environment']['resource_id']]['code'])
    return prefix + '｜' + scene.get('description', '')


def _scene_constraints(scene):
    return scene.get('constraints', '参考素材只承担其当前身份、服态、环境或实物职责。') or '无'


def camera_context(shot, episode, *, adjacency=False, prepared=False, distinct=False):
    """Project real camera choices; no state, review or fabricated final unit ID."""
    p = copy.deepcopy(shot['photography'])
    if not remake_contract.transfer(shot):
        p['viewpoint_key'] = ('平面图文' if columns.source_graphic(shot) else p['camera_pos']) + '|' + '|'.join(p['composition'])
        p['path_id'] = p.get('direction') or ('平面图文' if columns.source_graphic(shot) else p['camera_pos'])
    for key in ('unit_id', 'subject_ids', 'reason'):
        p.pop(key, None)
    result = {'episode': str(episode).zfill(2) if type(episode) in (str, int) and str(episode).strip() else None,
            'size': shot['size'], 'motion': shot['motion'], 'angle_key': p['viewpoint_key'],
            'photography': p, 'environment': copy.deepcopy(shot['environment'])}
    if 'shot_design' in shot:
        result['shot_design'] = copy.deepcopy(shot['shot_design'])
    if remake_contract.transfer(shot):
        result.update({k: copy.deepcopy(shot[k]) for k in
                       ('remake_binding', 'source_fact_id', 'camera', 'framing')})
    if distinct:
        result.update({k: copy.deepcopy(shot[k]) for k in ('source_fact_id', 'visible_cut_review', 'transition', 'purpose') if k in shot})
    if adjacency:
        scope = adjacency_scope(shot, camera_context=prepared)
        if scope is not None: result['adjacency_scope'] = scope
    return result


_EVENT_UNSET = object()


def _action_in_event(uid, event_ids, units):
    return isinstance(uid, str) and uid in event_ids and units[uid]['type'] == 'action'


def _span_in_event(row, event_ids, units, *, speech=False):
    if not isinstance(row, dict):
        return False
    uid, a, b = row.get('unit_id'), row.get('start'), row.get('end')
    return (isinstance(uid, str) and uid in event_ids and
            (not speech or units[uid]['type'] in SPEECH) and
            type(a) is int and type(b) is int and 0 <= a < b <= len(units[uid]['text']))


def _prepare_event_sources(raw, scene, event, units):
    require(isinstance(units, dict), 'DRAFT_EVENT_SOURCE_CONTEXT_REQUIRED')
    source_ids = scene.get('source_ids')
    require(isinstance(source_ids, list) and source_ids and all(
        isinstance(uid, str) and uid in units and
        str(units[uid].get('episode')).zfill(2) == str(scene.get('episode')).zfill(2)
        for uid in source_ids), 'DRAFT_SCENE_SOURCE_BASIS_REQUIRED')
    ids = event.get('unit_ids') if isinstance(event, dict) else None
    require(isinstance(ids, list) and ids and all(isinstance(uid, str) for uid in ids)
            and len(ids) == len(set(ids)) and all(uid in source_ids for uid in ids),
            'DRAFT_EVENT_SOURCE_IDS_REQUIRED')
    actions, speeches = raw.get('action_ids', []), raw.get('speech', [])
    require(isinstance(actions, list) and isinstance(speeches, list), 'DRAFT_SOURCE_BINDINGS_LIST')
    require(all(_action_in_event(uid, ids, units) for uid in actions), 'DRAFT_ACTION_SOURCE')
    context_errors = source_context_errors(raw, units, scene.get('episode'), allowed=ids)
    require(not context_errors, 'DRAFT_SOURCE_CONTEXT:' + str(context_errors))
    require(all(_span_in_event(sp, ids, units, speech=True) for sp in speeches), 'DRAFT_SPEECH_SOURCE_SPAN')
    literals = raw.get('source_literal_spans', [])
    require(isinstance(literals, list) and all(_span_in_event(row, ids, units) and
            text(row.get('label')) for row in literals), 'DRAFT_LITERAL_SOURCE_SPAN')


def advance_action_history(history, phases):
    """Check declared transitions; prose, fresh IDs and restart reasons still need source review."""
    require(isinstance(history, dict), 'DRAFT_ACTION_HISTORY_REQUIRED')
    result = copy.deepcopy(history)
    require(isinstance(phases, list), 'DRAFT_ACTION_PHASES_REQUIRED')
    for phase in phases:
        require(isinstance(phase, dict) and text(phase.get('id')) and
                phase.get('phase') in ('start', 'ongoing', 'completed'), 'DRAFT_ACTION_PHASE_INVALID')
        old = result.get(phase['id'])
        require(not (old and old.get('phase') == 'completed' and phase['phase'] != 'completed'
                     and not text(phase.get('restart_basis'))), 'DRAFT_COMPLETED_ACTION_RESTART')
        result[phase['id']] = copy.deepcopy(phase)
    return result


def action_history_from_plan(plan, scene_index, event_index):
    """Rebuild only the accepted writer prefix; scene resets never erase an episode's history."""
    scenes = plan.get('scenes', [])
    require(type(scene_index) is int and 0 <= scene_index < len(scenes), 'DRAFT_WRITER_TARGET_CHANGED')
    require(type(event_index) is int and 0 <= event_index < len(scenes[scene_index]['events']),
            'DRAFT_WRITER_TARGET_CHANGED')
    history, episode = {}, None
    for si, scene in enumerate(scenes[:scene_index + 1]):
        current_episode = str(scene['episode']).zfill(2)
        if episode != current_episode and plan.get('construction_contract') != CURRENT_CONSTRUCTION_CONTRACT:
            history = {}
        stop = event_index + 1 if si == scene_index else len(scene['events'])
        for event in scene['events'][:stop]:
            for raw in event['shots']:
                history = advance_action_history(history, raw.get('action_phases', []))
        episode = current_episode
    return history


def accepted_prefix_from_plan(plan, scene_index, event_index, *, include_camera=False):
    """Read actual accepted shots, including implicit expressions, from the actual accepted prefix; legacy plans remain episode-scoped."""
    action_history_from_plan(plan, scene_index, event_index)  # Validate the same canonical cursor.
    episode = str(plan['scenes'][scene_index]['episode']).zfill(2)
    result = []
    for si, scene in enumerate(plan['scenes'][:scene_index + 1]):
        if (plan.get('construction_contract') != CURRENT_CONSTRUCTION_CONTRACT
                and str(scene['episode']).zfill(2) != episode):
            continue
        stop = event_index + 1 if si == scene_index else len(scene['events'])
        for ei, event in enumerate(scene['events'][:stop]):
            for shot in event['shots']:
                result.append({'scene_id': scene['id'], 'event_index': ei,
                    'source_ids': copy.deepcopy(event.get('unit_ids', [])),
                    **{key: copy.deepcopy(shot.get(key)) for key in
                       ('duration', 'picture', 'changes', 'action_ids', 'action_phases', 'speech', 'sfx')},
                    'soundscape': copy.deepcopy(scene.get('soundscape')),
                    **({'sfx': shot_design.sfx_text(shot), 'shot_design': copy.deepcopy(shot['shot_design'])}
                       if isinstance(shot.get('shot_design'), dict) else {}),
                    **({'purpose': shot['purpose']} if include_camera and pure_reaction(shot) else {}),
                    **({'camera_relation': shot.get('photography', {}).get('relation')} if include_camera else {})})
    return result


def narration_mouth_subjects(shot, bindings):
    """Read-only declared mouth scope; never choose a closed-mouth action or a state image."""
    visible = shot.get('visible_ids', [])
    visibility = shot.get('visibility', {})
    mouths = visibility.get('mouth_visible_ids',
        [entity for entity in visible if entity not in visibility.get('partial_ids', [])])
    rows = []
    for entity in visible:
        if entity not in mouths:
            continue
        refs = [{'code': row['code'], 'resource_id': row.get('id'),
                 'state_id': row.get('state_id'), 'usage_note': copy.deepcopy(row.get('usage_note'))}
                for row in bindings if row.get('entity_id') == entity and row.get('code')
                and row.get('kind') in ('character', 'animal')
                and row.get('reference_role') in ('visible_reference', 'temporary_visible')]
        rows.append({'entity_id': entity, 'references': refs})
    return {'visible_mouths': rows, 'mouth_outside_frame': [entity for entity in visible if entity not in mouths]}


def _preparation_contract(batch, contract):
    if contract is None:
        contract = batch.get('construction_contract', CONSTRUCTION_CONTRACT) if isinstance(batch, dict) else CONSTRUCTION_CONTRACT
    require(contract in CONSTRUCTION_CONTRACTS, 'DRAFT_CONSTRUCTION_CONTRACT_REQUIRED')
    return contract


def _cross_episode_camera(previous, current, units, accepted_prefix, contract, project):
    """Use the existing committed source prefix; camera shape alone is not provenance."""
    if (contract != CURRENT_CONSTRUCTION_CONTRACT or not columns.enabled(project or {})
            or not isinstance(units, dict) or not units or not isinstance(accepted_prefix, list)
            or not accepted_prefix or not isinstance(accepted_prefix[-1], dict)):
        return False
    ids = accepted_prefix[-1].get('source_ids')
    if not isinstance(ids, list) or not ids or any(not isinstance(uid, str) or uid not in units for uid in ids):
        return False
    def episode(value):
        return str(value).zfill(2) if type(value) in (str, int) and str(value).strip() else None
    if any(not isinstance(unit, dict) or episode(unit.get('episode')) is None for unit in units.values()):
        return False
    source_episodes = list(dict.fromkeys(episode(unit['episode']) for unit in units.values()))
    prior, target = previous['episode'], current['episode']
    if target not in source_episodes or source_episodes.index(target) == 0:
        return False
    return (prior == source_episodes[source_episodes.index(target) - 1]
            and all(episode(units[uid].get('episode')) == prior for uid in ids))


def prepare_shot(raw, current, names, items, scene, *, units=None, previous_graphic_frame=None,
                 previous_camera=_CAMERA_UNSET, event=_EVENT_UNSET, project=None, root=None, batch=None, resources=None,
                 action_history=None, accepted_prefix=None, construction_contract=None):
    """Prepare current visual references before advancing state; never certify semantics."""
    if project is not None:
        import prompt_workflow as api
        if root is None and project.get('_path'):
            root = Path(project['_path']).parent
        if root is None:
            raise ValueError('INTAKE_PROJECT_PATH_REQUIRED')
        api.require_prompt_intake(project, root)
        api.require_prompt_episode(project, scene.get('episode'))
    contract = _preparation_contract(batch, construction_contract)
    ten = shot_design.enabled(project)
    if ten:
        raw = shot_design.materialize(project, dict(raw, environment=scene.get('environment', {})),
            known_units=units, names=names, items=items,
            verified_transfer=remake_contract.current_author_camera(project, raw, root) if remake_contract.transfer(raw) else None)
    require(all(text(raw.get(k)) for k in ('purpose', 'picture', 'sfx', 'size')), 'DRAFT_SHOT_TEXT_REQUIRED')
    if event is not _EVENT_UNSET:
        _prepare_event_sources(raw, scene, event, units)
        require(action_history is None or isinstance(accepted_prefix, list),
                'DRAFT_ACCEPTED_PREFIX_REQUIRED')
        if (action_history is not None and project is not None and
                isinstance(batch, dict) and isinstance(resources, dict)):
            problems = appearance_readiness(project, resources, batch, names)
            require(not problems, 'DRAFT_APPEARANCE_NOT_READY:' + str(problems))
    else:
        context_errors = source_context_errors(raw, units, scene.get('episode'))
        require(not context_errors, 'DRAFT_SOURCE_CONTEXT:' + str(context_errors))
    graphic = columns.source_graphic(scene)
    if project is not None and not (columns.enabled(project) and graphic):
        require(not _fixed_opening_work_note(project), 'DRAFT_INTERNAL_WORK_TEXT:fixed_opening')
    events = scene.get('events')
    first = events[0] if isinstance(events, list) and events and isinstance(events[0], dict) else None
    first_in_scene = (event is not _EVENT_UNSET and isinstance(event, dict) and first is not None
                      and first.get('unit_ids') == event.get('unit_ids')
                      and first.get('shots') == [] and event.get('shots') == [])
    if event is not _EVENT_UNSET and project is not None and columns.enabled(project):
        env = scene.get('environment')
        rid = env.get('resource_id') if isinstance(env, dict) else None
        source_ids = env.get('source_ids', []) if isinstance(env, dict) else []
        environment_shot = {'environment': env, 'resource_ids': [rid] if rid is not None else [],
                            'visibility': {}, 'action_ids': source_ids}
        env_errors = columns._environment_errors(environment_shot, items, require_adopted=False,
                                                  source_units=units, episode=scene.get('episode'))
        require(not env_errors, 'DRAFT_ENVIRONMENT:' + str(env_errors))
        if isinstance(scene.get('description'), str):
            require(not reference_text.authored_resource_codes(scene['description']),
                    'DRAFT_SCENE_DESCRIPTION_NO_MANUAL_CODES')
        first_entry = (first_in_scene and scene.get('reset') is True
                       and ((previous_camera is not _CAMERA_UNSET and previous_camera is not None)
                            or isinstance(accepted_prefix, list) and bool(accepted_prefix)))
        require(not first_entry or _source_reset_transition_present(raw),
                'DRAFT_SOURCE_RESET_TRANSITION_REQUIRED')
    if graphic:
        require(not columns.graphic_source_errors(dict(raw, environment=scene['environment']), units, scene.get('episode')),
                'DRAFT_GRAPHIC_SOURCE_OR_ROLE')
        require(current == {} and raw.get('changes') == {} and text(raw.get('end_state'))
                and not generic_review_reason(raw['end_state'])
                and raw['size'] == columns.GRAPHIC_SIZE, 'DRAFT_GRAPHIC_STATE_AND_FINAL_FRAME_REQUIRED')
        require(text(scene.get('empty_space')) and not generic_review_reason(scene['empty_space']),
                'DRAFT_GRAPHIC_OPEN_FRAME_REQUIRED')
        require(previous_graphic_frame is None or text(previous_graphic_frame)
                and not generic_review_reason(previous_graphic_frame), 'DRAFT_GRAPHIC_PREVIOUS_FRAME_REQUIRED')
    visible = raw.get('visible_ids')
    group_ids = {item.get('entity_id') for item in items.values()
                 if isinstance(item, dict) and item.get('kind') == 'group'}
    visibility = prepare_visibility(visible, raw.get('visibility'), names, group_ids=group_ids)
    require(all(e in current for e in visible), 'DRAFT_VISIBLE_STATE_REQUIRED')
    if project is not None:
        cfg = project.get('config') if isinstance(project, dict) else None
        require(isinstance(cfg, dict) and all(positive(cfg.get(k)) for k in ('shot_min', 'shot_max')), 'DRAFT_LIMITS_REQUIRED')
        require(shot_duration_allowed(raw, units, cfg['shot_min'], cfg['shot_max'], project=project, root=root,
                source_verified=(timing_context(project)['profile'] in FAST_TIMING_PROFILES and remake_contract.author_camera(project, raw, root) is not None)),
                'DRAFT_DURATION_OUTSIDE_LIMITS')
    external_narration = dialogue_only(project)
    if prompt_presentation.narration_onsets(project) and units is not None:
        from production_contract import SentenceProjectionError
        try:
            check_narration_cues(raw.get('speech', []), units, scene.get('id', 'shot'),
                sequential=prompt_presentation.sequential_cues(project), duration=raw['duration'],
                generated_narration=not external_narration)
        except SentenceProjectionError as exc:
            raise ValueError(f'{exc.code}:{exc.where}: {exc}') from exc
    if event is not _EVENT_UNSET:
        speeches = raw.get('speech', [])
        if external_narration:
            last_end = -1.0
            order = {uid: rank for rank, uid in enumerate(event['unit_ids'])}
            placements = [(order[part['unit_id']], part['start']) for part in speeches]
            require(placements == sorted(placements), 'DRAFT_SPEECH_GAP_REPEAT_OR_ORDER')
            for part in speeches:
                start, end = part.get('window_start'), part.get('window_end')
                require(valid_speech_window(start, end, raw['duration'], last_end), 'DRAFT_SPEECH_WINDOW')
                last_end = end
        else:
            require(not sound_mode_collision(units[sp['unit_id']]['type'] for sp in speeches),
                    'DRAFT_SOUND_MODE_COLLISION')
    source_camera = remake_contract.author_camera(project, raw, root)
    photography = raw.get('photography', {})
    if source_camera is not None:
        photography = dict(source_camera['photography'], **photography)
    p, motion = prepare_photography(photography, graphic=graphic, source_camera=source_camera)
    distinct = prompt_presentation.distinct_shots(project)
    if (distinct and p['relation'] == 'continue'
            and isinstance(previous_camera, dict)):
        prev_size = len(event['shots']) if event is not _EVENT_UNSET else None
        location = (f'{scene["id"]} 当前事件第{prev_size+1}镜' if prev_size is not None else scene['id'])
        raise ValueError('VISIBLE_CUT_CONTINUE:' + location + '：'
                         + visible_cut_detail(previous_camera, dict(raw, photography=p)))
    if p['relation'] == 'cut' and (external_narration or (distinct and event is not _EVENT_UNSET)):
        require(specific_transition(raw.get('transition')), 'DRAFT_TRANSITION_CONNECTION_REQUIRED')
    if external_narration:
        instructions = (scene.get('soundscape'), raw.get('sfx'), raw.get('transition'), raw.get('picture'))
        require(not any(text_contract.post_narration_directive(value) for value in instructions),
                'POST_NARRATION_GENERATION_DIRECTIVE')
    new_timing = project is not None and project['config'].get('timing_profile') == 'fast-narration/2'
    if external_narration or new_timing:
        seconds = raw['duration']
        reaction_seconds = seconds if new_timing and pure_reaction(raw) else 0
        if p['relation'] == 'continue' and isinstance(accepted_prefix, list):
            for prior in reversed(accepted_prefix):
                relation = prior.get('camera_relation')
                if relation is None:
                    break  # A low-level caller may lack the continuous duration context.
                seconds += prior['duration']
                if new_timing and pure_reaction(prior):
                    reaction_seconds += prior['duration']
                if relation != 'continue':
                    break
        policy = project['config'].get('camera_policy', {})
        unit = {'unit_id': p.get('unit_id'), 'targets': [], 'seconds': seconds, 'reaction_seconds': reaction_seconds}
        issues = []
        cap = camera_unit_cap(project, policy, unit, policy.get('max_seconds'), root, None,
                              lambda *issue: issues.append(issue), {unit['unit_id']: seconds} if source_camera else None)
        require(not issues, 'DRAFT_CONTINUOUS_REACTION_TOO_LONG')
        require(seconds <= cap + 1e-7, 'DRAFT_CONTINUOUS_CAMERA_UNIT_TOO_LONG')
    scoped = bool(project and project.get('config', {}).get('camera_policy', {}).get('adjacency_exceptions'))
    camera = camera_context(dict(raw, motion=motion, photography=p,
                                 **({k: source_camera[k] for k in ('camera', 'framing')} if source_camera else {}),
                                 environment=scene['environment']), scene.get('episode'), adjacency=scoped,
                             distinct=distinct)
    p.update(viewpoint_key=camera['photography']['viewpoint_key'], path_id=camera['photography']['path_id'])
    if previous_camera is not _CAMERA_UNSET:
        require(camera['episode'] is not None, 'DRAFT_CAMERA_EPISODE_REQUIRED')
        if previous_camera is None:
            require(p['relation'] == 'opening', 'DRAFT_OPENING_RELATION_WRONG')
        else:
            require(isinstance(previous_camera, dict) and
                    all(key in previous_camera for key in ('episode', 'size', 'motion', 'angle_key', 'photography', 'environment')) and
                    isinstance(previous_camera['photography'], dict) and isinstance(previous_camera['environment'], dict),
                    'DRAFT_PREVIOUS_CAMERA_CONTEXT_REQUIRED')
            require(previous_camera['episode'] == camera['episode'] or
                    _cross_episode_camera(previous_camera, camera, units, accepted_prefix, contract, project),
                    'DRAFT_CAMERA_EPISODE_CONTEXT_STALE')
            prior_source = remake_contract.author_camera(project, previous_camera, root)
            _, prior_motion = prepare_photography(previous_camera['photography'],
                                                 graphic=columns.source_graphic(previous_camera), source_camera=prior_source)
            prior_errors = columns.camera_declaration_errors(previous_camera, graphic=columns.source_graphic(previous_camera),
                wide=bool(project and project.get('config', {}).get('wide_shot_contract') == 'ordinary-wide/1'),
                source=prior_source is not None)
            require(prior_motion == previous_camera['motion'] and (not prior_errors or
                    scoped_wide_member(project, previous_camera, previous_camera['episode'], root, context=True, units=units)),
                    'DRAFT_PREVIOUS_CAMERA_CONTEXT_INVALID')
            require(previous_camera == camera_context(previous_camera, previous_camera['episode'],
                    adjacency=scoped and 'adjacency_scope' in previous_camera, prepared=True,
                    distinct=distinct),
                    'DRAFT_PREVIOUS_CAMERA_CONTEXT_INVALID')
            require(p['relation'] != 'opening', 'DRAFT_OPENING_RELATION_WRONG')
            variation = adjacent_camera_errors(previous_camera, camera, project=project, episode=camera['episode'],
                                               previous_episode=previous_camera['episode'], root=root, contexts=True)
            if variation:
                detail = visible_cut_detail(previous_camera, camera) if variation[0].startswith('VISIBLE_CUT_') else ''
                number = len(event['shots']) + 1 if event is not _EVENT_UNSET else '?'
                raise ValueError(f'DRAFT_CAMERA_VARIATION:{variation} {scene.get("id", "")} 当前事件第{number}镜：{detail}')
            if p['relation'] == 'continue':
                require(not continuation_errors(previous_camera, camera),
                        'DRAFT_CAMERA_CONTINUATION:' + str(continuation_errors(previous_camera, camera)))
    declaration = columns.camera_declaration_errors({'size': raw['size'], 'motion': motion}, graphic=graphic,
        wide=bool(project and project.get('config', {}).get('wide_shot_contract') == 'ordinary-wide/1'),
        source=source_camera is not None)
    require(not declaration or scoped_wide_member(project, camera, camera['episode'], root, context=True, units=units),
            'DRAFT_CAMERA_DECLARATION:' + str(declaration))
    empty_errors = empty_shot_function_errors(raw, raw.get('duration'), graphic=graphic, units=units, episode=scene.get('episode'),
        source_verified=bool(project and timing_context(project)['profile'] in FAST_TIMING_PROFILES and remake_contract.author_camera(project, raw, root) is not None))
    require(not empty_errors, 'DRAFT_EMPTY_SHOT_FUNCTION:' + str(empty_errors))
    p.update(subject_ids=list(visible), reason=raw['purpose'])
    require('changes' in raw, 'DRAFT_EXPLICIT_STATE_DELTA_REQUIRED')
    facts = project_state(current, raw['changes'], set(names) | set(items))
    next_action_history = (advance_action_history(action_history, raw.get('action_phases', []))
                           if action_history is not None else None)
    if columns.enabled(project or {}) and event is not _EVENT_UNSET:
        errors = []
        state_fact_checks({'state_facts': dict(facts, actions=raw.get('action_phases', []))},
                          None, 'preparation', lambda *row: errors.append(row))
        require(not errors, 'DRAFT_STATE_FACTS:' + str(errors))
    hands = _state_text(facts['start'], visible, ('hands', 'state', 'gaze'), names, items)
    refs = list(dict.fromkeys(([scene['environment']['resource_id']] if not graphic and scene['environment'].get('resource_id') else []) + raw.get('resource_ids', [])))
    contexts = list(dict.fromkeys(raw.get('context_resource_ids', [])))
    require(all(r in items for r in refs + contexts) and not set(refs) & set(contexts), 'DRAFT_RESOURCE_BINDING')
    if columns.enabled(project or {}) and not graphic:
        env_errors = columns._environment_errors({'environment': scene.get('environment'), 'resource_ids': refs,
            'context_resource_ids': contexts}, items, require_adopted=False, source_units=units, episode=scene.get('episode'))
        require(not env_errors, 'DRAFT_ENVIRONMENT:' + str(env_errors))
    if event is not _EVENT_UNSET:
        require(valid_state_usage(raw.get('state_usage', {}), refs), 'STATE_USAGE_INVALID')
        for group in state_usage_groups(refs, items):
            require(set(group) <= set(raw.get('state_usage', {})),
                    'MULTI_STATE_USAGE_REQUIRED:' + ','.join(group))
    require(not [r for r in refs if items[r]['kind'] in ('character', 'animal')
                 and items[r].get('entity_id') not in visible], 'DRAFT_NONVISIBLE_ACTOR_RESOURCE')
    for identity in visible:
        require(any(items[r].get('entity_id') == identity and items[r]['kind'] in ('character', 'animal') for r in refs)
                or text(names.get(identity, {}).get('direct_description')), 'DRAFT_VISIBLE_IDENTITY_BINDING:' + identity)
    classified = bool(project is not None and batch is not None and resources is not None
                      and not appearance_classification_readiness(project, batch, names))
    if classified:
        _classified_visible_bindings(visible, refs, items, appearance_map(batch), project, resources)
    bindings = []
    for role, ids in (('visible_reference', refs), ('context_reference', contexts)):
        for rid in ids:
            require(rid in items, 'DRAFT_RESOURCE_BINDING:' + str(rid))
            bindings.append(dict(reference_role=role, **{k: copy.deepcopy(items[rid].get(k))
                for k in ('id', 'entity_id', 'code', 'kind', 'state_id', 'version', 'selection', 'file',
                          'current_use_limit', 'embedded_environment')},
                **{key: copy.deepcopy(items[rid][key]) for key in
                   ('current_reference_observation', 'reference_board_usage') if key in items[rid]},
                usage_note=copy.deepcopy(raw['state_usage'].get(rid)) if isinstance(raw.get('state_usage'), dict) else None,
                **resource_reference_forms(names, items[rid])))
    authored_end = columns.enabled(project or {}) and 'end_state' in raw
    if authored_end:
        require(text(raw['end_state']) and not generic_review_reason(raw['end_state']),
                'DRAFT_END_STATE_REQUIRED')
    # Historical plans retain their full expansion; authored text keeps all facts in state_facts.
    picture = raw['picture'] if authored_end else ('起态：' + hands + '。' if hands else '') + raw['picture']
    for literal in raw.get('source_literal_spans', []):
        uid, a, b = literal.get('unit_id'), literal.get('start'), literal.get('end')
        require(isinstance(units, dict) and uid in units and type(a) is int and type(b) is int and
                0 <= a < b <= len(units[uid]['text']) and text(literal.get('label')), 'DRAFT_LITERAL_SOURCE_SPAN')
        picture += '；' + literal['label'] + '原文：“' + units[uid]['text'][a:b] + '”'
    actions = raw.get('action_ids', [])
    require(isinstance(actions, list), 'DRAFT_SOURCE_BINDINGS_LIST')
    budget_error = action_budget_error(dict(raw, photography=p), require_missing=True)
    require(budget_error is None, 'DRAFT_' + str(budget_error))
    difference_fields = STATE_FIELDS if isinstance(units, dict) and columns.enabled(project or {}) else {'space', 'hands', 'state'}
    differences = [dict(entity_id=identity, field=field, before=current[identity][field], after=value)
        for identity, changes in raw['changes'].items() for field, value in changes.items()
        if field in difference_fields and field in current.get(identity, {})
        and current[identity][field] != value]
    source_actions = None if not isinstance(units, dict) else [
        {'unit_id': uid, 'source_unit': copy.deepcopy(units.get(uid)) if isinstance(uid, str) else None}
        for uid in actions]
    view = {'camera_context': camera, 'source_actions': source_actions, 'state_changes': copy.deepcopy(raw['changes']),
        'purpose': raw['purpose'], 'photography': p, 'motion': motion, 'duration': raw.get('duration'),
        'global_scene': _global_scene(scene, items), 'constraints': _scene_constraints(scene), 'source_speech': None,
        'visible_ids': list(visible), 'visibility': visibility, 'bindings': bindings,
        'resource_ids': refs, 'context_resource_ids': contexts,
        'space': (scene['empty_space'] if previous_graphic_frame is None else previous_graphic_frame) if graphic else
                 _state_text(facts['start'], visible, ('space',), names, items) or scene.get('empty_space', '仅环境或实物入镜'),
        'picture': picture,
        'end_state': raw['end_state'] if graphic or authored_end else _state_text(facts['end'], list(dict.fromkeys(visible + list(raw['changes']))),
                                 ('space', 'hands', 'state', 'gaze'), names, items) or raw['picture'],
        'state_facts': facts, 'speech': copy.deepcopy(raw.get('speech', [])),
        'action_ids': copy.deepcopy(actions), 'action_seconds': raw.get('action_seconds'),
        'action_seconds_provided': 'action_seconds' in raw,
        'action_phases': copy.deepcopy(raw.get('action_phases', [])),
        'known_state_text_differences': copy.deepcopy(differences),
        'action_budget_attention': ('已显式声明无镜内身体过程，仅展示所引原源的静态事实；镜长仍独立。核原句、画面及起末态是否确实静态，0不证明语义通过。'
            if raw.get('action_seconds') == 0 else
            '已声明动作预算；数值合法不等于过程可执行，按真实起点、受伤/持物、移动、停稳与接触过程核实。'
            if 'action_seconds' in raw else
            '核状态文字差异是否为镜内身体过程；若是，独立估时并填action_seconds；若物理不变，不编造运动。'
            if any(row['field'] != 'gaze' for row in differences) else None)}
    source_action_evidence = _source_action_evidence(project, root, raw)
    if source_action_evidence is not None:
        view['source_action_evidence'] = source_action_evidence
    # Join existing facts at the preparation point; this is evidence, not a geometry verdict.
    view['projection_basis'] = {
        'actual_start': copy.deepcopy(facts['start']),
        'actual_end': copy.deepcopy(facts['end']),
        'visible_ids': list(visible), 'visibility': copy.deepcopy(visibility),
        'picture': picture,
        'review_scope': '以当前身体朝向、机位在人物哪侧和裁幅并读画面左右；身体左右不等于屏幕左右。按实际接触核可见手袖与画外责任，不把关键词或状态相同当摄影通过。正面看朝镜头者时，其身体左手通常在画面右；背侧或半侧按实际机位重新投影。持续接压者可只露手袖，不虚构其面部或第三只手；真正紧裁排除接触点也可成立。'
    }
    prop_attention = _prop_reference_attention(bindings, facts, raw['picture'])
    if prop_attention:
        prop_attention.update(photography=copy.deepcopy(p), motion=motion,
            process_note='画面要求看见的过程须被当前取景容纳；实物画外末态可保留，但不能冒充本镜可见接触。')
        view['resource_identity_attention'] = prop_attention
    if previous_camera is not _CAMERA_UNSET:
        view['previous_camera'] = copy.deepcopy(previous_camera)
    if 'source_context_ids' in raw:
        view['source_context_ids'] = copy.deepcopy(raw['source_context_ids'])
        view['source_context'] = [{'unit_id': uid, 'source_unit': copy.deepcopy(units[uid])}
                                  for uid in raw['source_context_ids']]
    if isinstance(units, dict):
        env = scene.get('environment', {})
        reference = items.get(env.get('resource_id'), {})
        headings = []
        for uid in scene.get('source_ids', []):
            unit = units.get(uid, {})
            heading = {k: copy.deepcopy(unit.get(k)) for k in ('episode', 'scene_id', 'scene_heading', 'scene_heading_zh')}
            if heading not in headings:
                headings.append(heading)
        view['scene_context'] = {'scene_id': scene.get('id'), 'basis': copy.deepcopy(scene.get('basis')),
            'reset': copy.deepcopy(scene.get('reset', False)), 'source_headings': headings,
            'environment': copy.deepcopy(env), 'reference': {k: copy.deepcopy(reference[k]) for k in
                ('id', 'code', 'kind', 'state_id', 'version', 'selection', 'anchors', 'current_reference_observation',
                 'reference_board_usage', 'current_use_limit', 'embedded_environment') if k in reference}}
        if columns.enabled(project or {}):
            view['scene_context']['export_role'] = (
                '场景constraints进入复制正文；本镜若成为段首，purpose默认会进入延续及切镜理由。'
                'constraints只放跨本场各生成段仍成立的约束；局部人物形象留其段首定义/当镜画面。'
                '计划预览须按真实打包段重核约束范围；当镜不出现不等于整段不出现。'
                '用具体画面写所需约束与用途，来源依据留在basis；不凭关键词判错。')
            view['scene_context']['constraint_scope'] = constraint_scope_context(
                view['constraints'], names, items, {'shots': [view]})
            if first_in_scene and text_contract.scene_opening_constraint(view['constraints']):
                view['scene_context']['constraint_scope_attention'] = (
                    '本场约束含开场表述，同场跨段时会再次进入正文；对照每段真实起态，'
                    '动态开门、位置和动作阶段按当前画面落实。仅提示，不自动认定矛盾。')
            if previous_camera is None and event is not _EVENT_UNSET and isinstance(batch, dict):
                source_ids = scene.get('source_ids', [])
                first_id = source_ids[0] if isinstance(source_ids, list) and source_ids else None
                observation = _source_index_observation(project, root, batch, names)
                rows = _trusted_source_scene_rows(batch, {str(scene.get('episode', '')).zfill(2)}, observation)
                selected = [row for row in rows if any(u.get('id') == first_id for u in row['units'])]
                current_source = selected[0] if len(selected) == 1 else None
                previous_source = current_source['previous_scene'] if current_source else None
                view['scene_context']['opening_source_context'] = {
                    'current_source_scene_identified': current_source is not None,
                    'previous_scene': copy.deepcopy(previous_source),
                    'previous_source_verified': bool(previous_source and observation['status'] == 'verified_index'),
                    'source_index_status': observation['status'],
                    'hint': '仅在登记源文件与完整当前索引一致时显示紧前源场；不证明原稿提取完整。'
                            '缺源场不猜，须对照完整采用原稿和本镜初态，程序不自动判人物动作或质量。'}
    if source_camera is not None:
        view.update(remake_binding=copy.deepcopy(raw['remake_binding']),
                    source_fact_id=raw['source_fact_id'], source_camera=source_camera,
                    camera=source_camera['camera'], framing=source_camera['framing'])
    if ten:
        view.update(transition=raw.get('transition'), sfx=raw['sfx'])
        if 'shot_design' in raw:
            view['shot_design'] = copy.deepcopy(raw['shot_design'])
    shot = dict(view, size=raw['size'], environment=copy.deepcopy(scene['environment']))
    crop = '；'.join(p.get('composition', [source_camera['framing']] if source_camera else []))
    if re.search(r'头(?:至|到)腰', crop) and '膝' in crop:
        view['action_budget_attention'] = (view['action_budget_attention'] + '；'
            if view['action_budget_attention'] else '') + (
            '本镜同时提到腰上裁界与膝部，结合实际姿态和取景先后核可见部位；'
            '世界手物状态可以留画外，不强塞入画。这里只提示实读，不判几何冲突或通过。')
    authored_crop, dof = text_contract._outside_literals(crop), text_contract._outside_literals(p.get('dof', ''))
    if (re.search(r'头(?:至|到)膝', authored_crop) and '全身' not in authored_crop
            and any(text_contract._positive(dof, match) and not re.search(
                r'(?:不(?:要求|需要|必)|无需|不要|未要求)\s*$', dof[:match.start()])
                for match in re.finditer('全身', dof))):
        view['action_budget_attention'] = (view['action_budget_attention'] + '；'
            if view['action_budget_attention'] else '') + (
            '构图写头至膝而景深提到全身，重读是否为不同主体或运动前后取景；'
            '只核文字对齐，不判几何冲突、不要求扩大画面或改时长。')
    frame_findings = text_contract.frame_visibility_findings(
        resources if resources is not None else {'items': list(items.values())}, shot, names,
        check_empty_space=True)
    frame_errors = [row for row in frame_findings if row['level'] == 'error']
    require(not frame_errors, 'DRAFT_FRAME_VISIBILITY:' + str(frame_errors))
    if frame_findings:
        view['frame_action_findings'] = frame_findings
    seg = {'id': scene.get('id', ''), 'shots': [shot]}
    for identity, code in temporary_references(names, items, seg, shot).items():
        require(not text_contract.internal_work_text(names[identity]['direct_description'], definition=True),
                'DRAFT_INTERNAL_WORK_TEXT:temporary_definition.' + identity)
        bindings.append({'reference_role': 'temporary_visible' if identity in visible else 'temporary_context',
            'entity_id': identity, 'name': names[identity]['name'], 'code': code, 'kind': 'character',
            'purpose': names[identity]['direct_description'], 'selection': '文字描述，无独立文件', 'file': None,
            **reference_text.visual_reference_forms(names[identity])})
    values = {'space': view['space'], 'picture': view['picture'], 'global_scene': view['global_scene'],
              'continuity.end_state': view['end_state'], 'lens/framing': shot_design.lens_text(shot) if ten else columns.lens_text(shot),
              'camera': shot_design.motion_text(shot) if ten else columns.motion_text(shot), 'sfx': raw['sfx'],
              'transition': raw.get('transition') or
                  {'opening':'开篇', 'continue':'延续当前摄影'}.get(p['relation'], '转场待设计')}
    if p['relation'] == 'cut' and not specific_transition(raw.get('transition')):
        view['transition_attention'] = {'status':'pending', 'code':'TRANSITION_CONNECTION_REQUIRED',
            'hint':'写清前镜接本镜的具体动作、视线或声音连接；状态连续及占位词不能代替接法。'}
    if isinstance(raw.get('state_usage'), dict):
        values.update(('state_usage.' + rid, value) for rid, value in raw['state_usage'].items()
                      if rid in refs and isinstance(value, str))
    if ten:
        values['vocal'] = shot_design.vocal_text(shot)
    if p['relation'] == 'opening':
        values['continuation.state'] = _opening_state(shot, names, items)
    attention = []
    for field, value in [('constraints', view['constraints'])] + list(values.items()):
        match = text_contract.possible_image_work_note(value)
        if match:
            attention.append({'field': field, 'text': match.group(),
                'hint': '对照原剧本判断是剧情事实还是素材工作说明；若是素材状态，正文只写实际外观与画面要求，状态留既有外部缺图汇总。歧义仅提示，不自动判错或改写。'})
        if field in ('picture', 'continuity.end_state'):
            match = text_contract.possible_physical_work_note(value)
            if match:
                attention.append({'field': field, 'text': match.group(),
                    'hint': '核是否为制作推理说明，或角色承接主语的正常叙述；只提示实读，不判错、不自动删除。'})
    if attention:
        view['asset_note_attention'] = attention
    view['visual_preview'] = {}
    require(not text_contract.internal_work_text(view['constraints']),
            'DRAFT_INTERNAL_WORK_TEXT:constraints')
    if columns.enabled(project or {}):
        _face_description(view['constraints'], 'constraints')
    for field, value in values.items():
        if columns.enabled(project or {}):
            _face_description(value, field)
        require(not text_contract.internal_work_text(value),
                'DRAFT_INTERNAL_WORK_TEXT:' + field)
        if field in ('picture', 'end_state', 'continuity.end_state'):
            require(not text_contract.physical_work_text(value),
                    'DRAFT_PHYSICAL_WORK_TEXT:' + field)
        try:
            view['visual_preview'][field] = resolve_visual_text(value, names, items, seg, shot,
                field=field, where=scene.get('id', '') + '/preparation')
        except VisualReferenceError as exc:
            if field == 'continuity.end_state' and exc.code == 'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION':
                changed = [identity for identity in raw['changes'] if identity not in visible
                    and exc.name in reference_text.identity_forms(names.get(identity, {}))]
                if len(changed) == 1:
                    identity = changed[0]
                    exc.recovery = {'entity_id': identity,
                        'hint': '保留本镜真实状态变化 changes；为该画外主体在 context_resource_ids 显式选择当前适用参考后重试，不删除 delta、不加入 visible、不自动择图。',
                        'context_candidates': [dict(resource_id=rid, code=item.get('code'),
                            state_id=item.get('state_id'), selection=item.get('selection'))
                            for rid, item in items.items() if item.get('entity_id') == identity
                            and item.get('kind') in ('character', 'animal')
                            and item.get('selection') not in ('retained', 'rejected', 'hold', 'HOLD')]}
                    exc.args = (str(exc) + '；' + exc.recovery['hint'] + ' 候选：' +
                                json.dumps(exc.recovery['context_candidates'], ensure_ascii=False),)
            raise
    if authored_end:
        bound_codes = {row['code'] for row in bindings if row.get('code') and row.get('kind') != 'audio'}
        for field in ('picture', 'continuity.end_state'):
            missing = set(reference_text.authored_resource_codes(view['visual_preview'][field])) - bound_codes
            require(not missing, 'DRAFT_VISUAL_CONTEXT_REQUIRED:' + field + ':' + ','.join(sorted(missing)))
    if columns.enabled(project or {}):
        bad = global_character_references(view['visual_preview']['global_scene'],
            {row['code'] for row in bindings if row.get('kind') in ('character', 'animal')})
        require(not bad, 'A_GLOBAL_SCENE_CHARACTER_REFERENCE:scene=' + str(scene.get('id', '')) +
                ':global_scene:' + ','.join(bad))
        view['purpose_export_preview'] = {
            'condition': '仅本镜成为最终段首且未被plan.continuations覆盖时采用；不是每镜正文。',
            'opening_reason': _continuation_reason(shot, True),
            'later_reason': _continuation_reason(shot, False),
            'edit_plan_reason': raw['purpose'],
            'scope': '仅试投影当前单镜定义；最终按整段真实定义解析。提醒不拦写、不自动补名，也不证明通过。'}
        try:
            view['purpose_export_preview']['current_reference_text'] = resolve_visual_text(
                raw['purpose'], names, items, seg, field='continuation.reason',
                where=scene.get('id', '') + '/preparation/candidate_header')
        except (VisualReferenceError, reference_text.LiteralBoundaryError) as exc:
            view['purpose_export_preview']['current_reference_text'] = None
            view['purpose_export_preview']['reference_attention'] = {
                'code': getattr(exc, 'code', 'VISUAL_LITERAL_BOUNDARY_REQUIRED'),
                'name': getattr(exc, 'name', None), 'detail': str(exc),
                'hint': '核称谓是否为当前真实主体；本段另镜可能合法定义，不以单镜投影失败判最终错误。'}
    if event is not _EVENT_UNSET:
        allowed = {row.get('code') for row in bindings}
        for field, value in view['visual_preview'].items():
            if field == 'global_scene':
                continue  # Full scene/header scope is checked after packing.
            bad = _unbound_codes(value, allowed, visual_only=True)
            require(not bad, 'DRAFT_UNBOUND_CODE:' + ','.join(sorted(bad)) +
                    ':scene=' + str(scene.get('id', '')) + ':field=' + field)
    # Spoken delivery directions keep their existing contract, not visual scope.
    def performance_error(code, value):
        raise VisualReferenceError(code, scene.get('id', '') + '/preparation:performance', value)
    for speech in view['speech']:
        require(text(speech.get('performance')), 'DRAFT_PERFORMANCE_REQUIRED')
        reference_text.check_placeholders(speech['performance'], performance_error)
        if columns.enabled(project or {}):
            _face_description(speech['performance'], 'performance')
    if isinstance(units,dict):
        view['speech_timing']=[]
        view['source_speech']=[]
        last_window=-1.0
        for speech in view['speech']:
            uid=speech.get('unit_id');a,b=speech.get('start'),speech.get('end')
            wa,wb=speech.get('window_start'),speech.get('window_end')
            unit=units.get(uid) if isinstance(uid,str) else None
            full=unit.get('text') if isinstance(unit,dict) else None
            scope = visible_mouths(raw) if shot_design.enabled(project or {}) else raw.get('visible_ids', [])
            location=dialogue_location(unit or {}, speech, scope)
            source_valid=(isinstance(unit,dict) and isinstance(unit.get('type'),str) and unit['type'] in SPEECH
                          and unit.get('episode') is not None and scene.get('episode') is not None
                          and str(unit['episode']).zfill(2)==str(scene['episode']).zfill(2))
            slice_valid=source_valid and isinstance(full,str) and type(a)==int and type(b)==int and 0<=a<b<=len(full)
            view['source_speech'].append(dict(copy.deepcopy(speech), source_unit=copy.deepcopy(unit),
                fragment=full[a:b] if slice_valid else None, source_valid=bool(slice_valid),
                dialogue_location=location,
                source_direction=_source_voice_direction(unit, production_language(project))
                    if source_valid and project is not None else {}))
            timing_row = {'unit_id':uid,'start':a,'end':b,'timing':None}
            if (slice_valid
                    and type(wa) in (int,float) and type(wb) in (int,float)
                    and positive(raw.get('duration'))
                    and valid_speech_window(wa,wb,raw['duration'],last_window)):
                last_window=wb
                fragment = full[a:b]
                timing_row['timing'] = planned_speech_timing(fragment, wb-wa)
                clue = short_word_window(project, fragment, wb-wa)
                if clue:
                    timing_row['short_word_window'] = clue
            view['speech_timing'].append(timing_row)
        prefix = (accepted_prefix if isinstance(accepted_prefix, list) else
                  event.get('shots', []) if isinstance(batch, dict) and isinstance(event, dict) else [])
        prefix = prefix if isinstance(prefix, list) else []
        voice_plan = {'story_units': list(units.values()), 'segments': [
            {'id': str(scene.get('id', 'scene')) + '@prepare', 'episode': scene.get('episode'), 'shots': list(prefix) + [raw]}]}
        view['speech_chain_timing'] = planned_speech_chain_timing(voice_plan)
        view['speech_chain_timing']['scope'] = 'current_accepted_preparation_prefix_only_not_complete_task'
        view['narration_rate_target'] = narration_rate_target(project or {}, voice_plan, complete_scope=False)
        view['planned_narration_joins'] = planned_narration_joins(project or {}, voice_plan)
        view['planned_narration_joins']['scope'] = 'current_accepted_preparation_prefix_only'
    if source_camera is not None and project and timing_context(project)['profile'] in FAST_TIMING_PROFILES:
        view['source_timing'] = {'status': 'pending_complete_map_verification',
            'scope': 'author_camera_candidate_only',
            'instruction': '来源摄影匹配只供作者准备；当前原镜时长、精确语音延时和完整来源资格在compose/check实际全核前未通过，不以本视图签已验证。'}
    modes = None if view['source_speech'] is None else [
        row['source_unit']['type'] if row['source_valid'] else None for row in view['source_speech']]
    # Source modes plan picture timing. Only generated modes govern sound and mouth cues.
    generated_modes = (None if modes is None else [mode for mode in modes if mode in DIALOGUE_TYPES]) if external_narration else modes
    view['sound_context'] = {'soundscape': copy.deepcopy(scene.get('soundscape')),
        'sfx': raw['sfx'], 'source_modes': modes,
        'effective_modes': None if view['source_speech'] is None else [
            ('offscreen' if row['dialogue_location'] == 'offscreen' else row['source_unit']['type'])
            if row['source_valid'] else None for row in view['source_speech']
            if not external_narration or row['source_valid'] and row['source_unit']['type'] in DIALOGUE_TYPES],
        'writing': SOUND_WRITING,
        'narration_mouth_instruction': narration_mouth(project) if generated_modes is not None and
            any(mode in ('vo', 'os') for mode in generated_modes) else None}
    if isinstance(project, dict) and isinstance(batch, dict) and sound_decisions.enabled(project):
        view['source_sound_decision_context'] = sound_decisions.source_context(project, batch,
            event.get('unit_ids') if isinstance(event, dict) else None)
    if columns.enabled(project or {}):
        view['sound_context']['mouth_subjects'] = (
            narration_mouth_subjects(raw, bindings)
            if generated_modes is not None and any(mode in ('vo', 'os') for mode in generated_modes) else None)
        view['sound_context']['dialogue_mouth_subjects'] = (
            narration_mouth_subjects(raw, bindings) if view['source_speech'] is not None
            and any(row['dialogue_location'] == 'offscreen'
                    and ('dialogue_origin' in row or shot_design.enabled(project or {}))
                    for row in view['source_speech']) else None)
        view['sound_context']['writing'] += (
            '后配旁白与内心独白只参与台本对轴，生成声音只安排原有对白与自然声。'
            if external_narration else VO_WRITING) + shot_writing(project)
        actors = {row['code']: row['entity_id'] for row in bindings
                  if row.get('kind') in ('character', 'animal') and row.get('code') and row.get('entity_id')}
        view['sound_context']['mouth_findings'] = (
            None if generated_modes is None or None in generated_modes else
            text_contract.narration_mouth_findings(view['visual_preview']['picture'], raw, actors,
                scene.get('id', '') + '/preparation') if any(mode in ('vo', 'os') for mode in generated_modes) else [])
    if batch is not None:
        require(isinstance(batch, dict) and event is not _EVENT_UNSET and isinstance(event, dict)
                and isinstance(event.get('shots'), list) and all(isinstance(row, dict) for row in event['shots']),
                'DRAFT_COMMITTED_SHOTS_REQUIRED')
    if accepted_prefix is not None:
        require(isinstance(accepted_prefix, list) and all(isinstance(row, dict) for row in accepted_prefix),
                'DRAFT_ACCEPTED_PREFIX_REQUIRED')
    event_prefix = event.get('shots') if isinstance(event, dict) else None
    if not isinstance(event_prefix, list) or not all(isinstance(row, dict) for row in event_prefix):
        event_prefix = None
    sound_prefix = accepted_prefix if accepted_prefix is not None else event_prefix
    view['sound_context']['history_scope'] = 'accepted_episode_prefix' if accepted_prefix is not None else ('event_only' if sound_prefix is not None else 'unknown')
    def sound_record(row):
        ids = row.get('action_ids', [])
        return {key: copy.deepcopy(row.get(key)) for key in ('scene_id', 'soundscape', 'sfx', 'picture', 'speech')} | {
            'source_actions': [copy.deepcopy(units.get(uid, {'id': uid})) for uid in ids]
                              if isinstance(units, dict) and isinstance(ids, list) else None}
    view['sound_context']['previous'] = sound_record(sound_prefix[-1]) if sound_prefix else None
    view['sound_context']['last_declared_event'] = next((sound_record(row) for row in reversed(sound_prefix or []) if row.get('sfx') not in (None, '', '无')), None)
    view['sound_context']['history_note'] = '完整采纳前缀在action_attention.accepted_prefix；最近非空音效不证明仍在响。对照源动作、台词和换场核同次余尾/持续环境/鼓点承接，切镜或换段不重新起音；有源再次敲门等保留。未知不猜，不按同词判重或给通过。'
    previous = sound_prefix[-1] if sound_prefix else None
    current_sfx = raw['sfx'].strip()
    if (previous and current_sfx not in ('', '无') and isinstance(previous.get('sfx'), str)
            and previous['sfx'].strip() == current_sfx):
        source_ids = copy.deepcopy(event.get('unit_ids')) if isinstance(event, dict) else None
        view['sound_context']['repeat_event_attention'] = {
            'previous': {'picture': copy.deepcopy(previous.get('picture')),
                         'source_ids': copy.deepcopy(previous.get('source_ids', source_ids if sound_prefix is event_prefix else None))},
            'current': {'picture': copy.deepcopy(raw['picture']), 'source_ids': source_ids},
            'instruction': '前后音效文字相同；逐项对照两镜画面与原源，核每个声音是持续、同次余尾还是有源重新触发，已结束的事件声不要重起。持续风声、脚步及有源再次敲击可成立；本提示不自动判错、删声或签通过。'}
    audio_attention = _audio_reference_attention(raw['sfx'], view['speech'],
                                                resources.get('voice_routes', []) if isinstance(resources, dict) else [])
    if audio_attention:
        view['sound_context']['audio_reference_attention'] = audio_attention
    if columns.enabled(project or {}):
        attention = _nonverbal_sfx_attention(raw['sfx'])
        if attention:
            view['sound_context']['nonverbal_voice_attention'] = attention
        if modes:
            view['sound_context']['speech_budget_attention'] = (
                '粗词率无提醒不等于说得自然；结合已选原句、声窗、长词、重音与句间停连核本片。'
                '未排的后片及真实听感仍未知，不自动切句或判通过。')
    if batch is not None:
        # shortcut: event-local committed prefix only; compose retains the full cross-event guard.
        gaps = speech_gap_findings({'story_units': list(units.values()),
            'speech_pauses': batch.get('speech_pauses', {}),
            'segments': [{'id': scene.get('id', ''), 'shots': event['shots'] + [raw]}]})
        require(not any(row['level'] == 'error' for row in gaps),
                'DRAFT_UNEXPLAINED_IN_SENTENCE_GAP:' + str(gaps))
        view['speech_gap_findings'] = gaps
    if event is not _EVENT_UNSET and project is not None and resources is not None and isinstance(units, dict):
        routes = {route['id']: route for route in resources.get('voice_routes', [])}
        code_items = {item.get('code'): item for item in items.values() if item.get('code')}
        for speech in raw.get('speech', []):
            route = _speech_voice_route(speech, units[speech['unit_id']], routes, code_items,
                                        project=project, resources=resources, names=names, batch=batch)
            if classified and (not external_narration or units[speech['unit_id']]['type'] in DIALOGUE_TYPES):
                for vid in voice_ids(speech):
                    problems = single_voice_findings(routes[vid], batch, names)
                    require(not problems, 'DRAFT_VOICE_CLASSIFICATION:' + str(problems))
    if isinstance(units, dict) and columns.enabled(project or {}):
        _retained_relation_attention(view, names, raw['picture'], items)
        view['spatial_execution_context'] = _spatial_execution_context(facts, visible, names, items, bindings, shot)
        view['camera_findings'] = text_contract.fixed_camera_follow_findings(
            shot, text_contract._actors(resources if resources is not None else {'items': list(items.values())}, names),
            scene.get('id', '') + '/preparation')
        view = {'speech_completion_findings': text_contract.speech_completion_findings(
            view['picture'], view['end_state'], view['speech'], units,
            scene.get('id', '') + '/preparation', duration=view['duration'],
            action_seconds=raw.get('action_seconds')),
            'scene_context': view['scene_context'],
            'purpose_export_preview': view['purpose_export_preview'],
            'global_scene': view['global_scene'], 'constraints': view['constraints'],
            **({'source_context': view['source_context']} if 'source_context' in view else {}),
            **({'previous_camera': view['previous_camera']} if 'previous_camera' in view else {}),
            'spatial_execution_context': view['spatial_execution_context'],
            'camera_findings': view['camera_findings'],
            **({'resource_identity_attention': view['resource_identity_attention']} if 'resource_identity_attention' in view else {}),
            **({'asset_note_attention': view['asset_note_attention']} if 'asset_note_attention' in view else {}),
            **{key: view[key] for key in ('known_state_text_differences',
                'source_actions', 'source_speech', 'speech_timing', 'sound_context',
                'photography', 'space', 'picture', 'end_state', 'state_facts',
                'action_budget_attention', 'global_scene', 'constraints', 'bindings', 'visual_preview')}, **view}
    if next_action_history is not None:
        view['action_history'] = next_action_history
        view['action_attention'] = {
            'previous': copy.deepcopy(action_history), 'current': copy.deepcopy(raw.get('action_phases', [])),
            'accepted_event_shots': [
                {'picture': shot.get('picture'), 'changes': copy.deepcopy(shot.get('changes', {})),
                 'speech': [{'unit_id': sp.get('unit_id'), 'performance': sp.get('performance')}
                            for sp in shot.get('speech', [])]}
                for shot in (event.get('shots', []) if isinstance(event, dict) else [])],
            'instruction': '对照本镜源触发、前态、用途、画面和末态。已完成动作不重演；持续持物/注视不是重新执行。换编号、同义改写、空changes或填写重启理由均不证明合理；核原稿再次发生的依据。'}
    if accepted_prefix is not None:
        require(isinstance(accepted_prefix, list), 'DRAFT_ACCEPTED_PREFIX_REQUIRED')
        view.setdefault('action_attention', {})['accepted_prefix'] = copy.deepcopy(accepted_prefix)
        view['action_attention']['instruction'] = (
            '先读实际采纳前缀的原动作、画面和本句表达，再核本镜是否推进。'
            '已收笑/抬头等瞬态不得无触发重启；原稿再次触发、持续状态和未完动作分别判断。'
            '换事件、换动作ID或空changes不清历史；这些记录不自动证明语义通过。')
    # Persisted gaze is a real action precondition even when no action ID/delta was authored.
    # Expose the comparison; neither matching states nor a motion word proves correctness.
    held = [{'entity_id': identity, 'gaze': fields['gaze']}
            for identity, fields in view['state_facts']['start'].items()
            if identity in view['visible_ids'] and text(fields.get('gaze'))
            and fields.get('gaze') == view['state_facts']['end'].get(identity, {}).get('gaze')]
    if held:
        view.setdefault('action_attention', {})['held_gaze'] = {
            'entities': held,
            'source_unit_ids': list(dict.fromkeys([s.get('unit_id') for s in raw.get('speech', [])] + raw.get('action_ids', []))),
            'instruction': '这些人物本镜起末保留同一目线。并读实际前缀与当前picture：一直看着同一目标时，不把切镜写成新一次转看/抬眼；期间确有垂眼、转开或原稿再次触发则按真实过程。抬头但持续注视也可合法；此对照不自动判错或签通过。'}
    return view


def window_subject(raws, current, names, scene, *, project, root, resources, batch,
                   event, previous_camera, previous_graphic_frame, action_history=None, accepted_prefix=None,
                   construction_contract=None):
    """Bind a provisional window to its real writer inputs, not a review pass."""
    require(isinstance(raws, list) and raws and all(isinstance(raw, dict) for raw in raws),
            'DRAFT_WINDOW_SHOTS_REQUIRED')
    require(isinstance(event, dict) and isinstance(event.get('shots'), list),
            'DRAFT_COMMITTED_SHOTS_REQUIRED')
    contract = _preparation_contract(batch, construction_contract)
    return hashed({'preparation_contract': WINDOW_VIEW_CONTRACT, 'construction_contract': contract,
        'input_sha256': input_subject(project, resources, batch, names, construction_contract=contract),
        **({'opening_source_observation': _source_index_observation(project, root, batch, names)}
           if previous_camera is None else {}),
        'root': str(Path(root).resolve()),
        'source_action_evidence': [_source_action_evidence(project, root, raw) for raw in raws],
        # Future events are not dependencies of this event-local projection.
        'scene': {key: value for key, value in scene.items() if key != 'events'},
        'event': {key: value for key, value in event.items() if key != 'shots'},
        'prefix': event['shots'], 'current': current, 'previous_camera': previous_camera,
        'previous_graphic_frame': previous_graphic_frame, 'raws': raws,
        **({'action_history': action_history} if action_history is not None else {}),
        **({'accepted_prefix': accepted_prefix} if accepted_prefix is not None else {})})


def review_view(view):
    """Lossless display projection: exact duplicates become local JSON pointers only."""
    result = copy.deepcopy(view)
    facts = result.get('state_facts', {})
    basis = result.get('projection_basis')
    if isinstance(basis, dict):
        for label, phase in (('actual_start', 'start'), ('actual_end', 'end')):
            if basis.get(label) == facts.get(phase) and phase in facts:
                basis[label] = {'$ref': '#/state_facts/' + phase}
    spatial = result.get('spatial_execution_context')
    if isinstance(spatial, dict):
        for label, phase in (('offscreen_states','start'), ('offscreen_end_states','end')):
            original = spatial.get(label)
            if isinstance(original, dict) and all(key in facts.get(phase, {}) and value == facts[phase][key] for key,value in original.items()):
                spatial[label] = {key:{'$ref':'#/state_facts/'+phase+'/'+key.replace('~','~0').replace('/','~1')} for key in original}
        for label in ('subject_body_states', 'execution_states'):
            for phase, rows in spatial.get(label, {}).items():
                if isinstance(rows, dict):
                    for key,value in list(rows.items()):
                        if key in facts.get(phase, {}) and value == facts[phase][key]:rows[key]={'$ref':'#/state_facts/'+phase+'/'+key.replace('~','~0').replace('/','~1')}
        for owner in spatial.get('gaze_targets', []) + spatial.get('body_relations', []):
            for phase, row in owner.get('phases', {}).items():
                for target in row.get('targets', []):
                    for state in target.get('states', []):
                        key=state.get('entity_id')
                        if isinstance(key,str) and key in facts.get(phase,{}) and state.get('state')==facts[phase][key]:
                            state['state']={'$ref':'#/state_facts/'+phase+'/'+key.replace('~','~0').replace('/','~1')}
    return result


def review_window_page(pending, page_start, page_stop):
    """Lossless, self-contained display projection of one window page."""
    require(type(page_start) is int and type(page_stop) is int and
            0 <= page_start < page_stop <= len(pending['views']), 'DRAFT_WINDOW_PAGE_RANGE')
    page = {'range': [page_start, page_stop], 'total': len(pending['views']),
            'views': [expand_review_view(review_view(v)) for v in pending['views'][page_start:page_stop]]}
    seen = {}
    def compact(value, path):
        if isinstance(value, (dict, list, str)) and not (isinstance(value, dict) and '$ref' in value):
            key = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
            if len(key.encode('utf-8')) >= 120:
                if key in seen:
                    return {'$ref': seen[key]}
                seen[key] = path
        if isinstance(value, dict):
            return {k: compact(v, path + '/' + k.replace('~', '~0').replace('/', '~1')) for k, v in value.items()}
        if isinstance(value, list):
            return [compact(v, path + '/' + str(i)) for i, v in enumerate(value)]
        return value
    page['views'] = [compact(v, '#/views/' + str(i)) for i, v in enumerate(page['views'])]
    return page


def expand_review_view(view):
    """Restore local display references; canonical pending data is never changed."""
    root = copy.deepcopy(view)
    page = isinstance(root, dict) and isinstance(root.get('views'), list) and 'range' in root and 'total' in root
    def expand(value, active):
        if isinstance(value, dict) and set(value) == {'$ref'} and isinstance(value['$ref'], str):
            ref = value['$ref']
            allowed = ref.startswith('#/views/') if page else ref.startswith('#/state_facts/')
            if allowed:
                if ref in active:
                    raise ValueError('DRAFT_REVIEW_REF_CYCLE')
                target = root
                try:
                    for part in ref[2:].split('/'):
                        part = part.replace('~1', '/').replace('~0', '~')
                        if isinstance(target, list) and not part.isdigit():
                            raise ValueError('Invalid array index')
                        target = target[int(part)] if isinstance(target, list) else target[part]
                except (KeyError, IndexError, TypeError, ValueError):
                    raise ValueError('DRAFT_REVIEW_REF_INVALID') from None
                return expand(target, active | {ref})
        if isinstance(value, dict): return {k: expand(v, active) for k, v in value.items()}
        if isinstance(value, list): return [expand(v, active) for v in value]
        return value
    return expand(root, set())


def recompose(project, resources, batch, names, plan, *, preview=False):
    """Repair from the same author plan/prepare/compose path, never from copied summaries."""
    require(bool(batch.get('segments')), 'DRAFT_RECOMPOSE_EXISTING_BATCH_REQUIRED')
    current=copy.deepcopy(batch);current['segments']=[];current['reviews']={}
    result=compose(project,resources,current,names,plan,preview=preview)
    items=planning_items(resources)[0]
    old={seg['id']+'/shot%02d'%i:sh for seg in batch['segments'] for i,sh in enumerate(seg['shots'],1)}
    for seg in result['segments']:
        sound=segment_sound_context(project,result,seg)
        for i,shot in enumerate(seg['shots'],1):
            previous=old.get(seg['id']+'/shot%02d'%i)
            if previous is None:continue
            review=previous.get('photography',{}).get('design_review',{})
            subject=columns.design_subject(shot,items,sound_context=sound)
            if review.get('status')=='reviewed' and review.get('subject_sha256')==subject and columns.design_subject(previous,items,sound_context=sound)==subject:
                shot['photography']['design_review']=copy.deepcopy(review)
    # External per-target ledgers remain untouched; their native refresh retains only unchanged subjects.
    return result


def prepare_window(raws, current, names, scene, *, project, root, resources, batch,
                    event, previous_camera, previous_graphic_frame, action_history=None, accepted_prefix=None,
                    construction_contract=None):
    """Project one event-local window without advancing any caller object."""
    import prompt_workflow as api
    api.require_prompt_intake(project, root)
    api.require_prompt_episode(project, scene.get('episode'))
    contract = _preparation_contract(batch, construction_contract)
    subject = window_subject(raws, current, names, scene, project=project, root=root,
        resources=resources, batch=batch, event=event, previous_camera=previous_camera,
        previous_graphic_frame=previous_graphic_frame, action_history=action_history, accepted_prefix=accepted_prefix,
        construction_contract=contract)
    items, problems = planning_items(resources)
    require(not problems, 'DRAFT_PENDING_IMAGES:' + str(problems))
    units = {unit['id']: unit for unit in batch['story_units']}
    shots, prefix = copy.deepcopy(raws), copy.deepcopy(event)
    state, camera, frame = copy.deepcopy((current, previous_camera, previous_graphic_frame))
    history = copy.deepcopy(action_history)
    accepted = copy.deepcopy(accepted_prefix)
    views = []
    for raw in shots:
        try:
            view = prepare_shot(raw, state, names, items, scene, units=units,
                previous_graphic_frame=frame, previous_camera=camera, event=prefix,
                batch=batch, project=project, root=root, resources=resources, action_history=history,
                accepted_prefix=accepted, construction_contract=contract)
        except ValueError as exc:
            if prompt_presentation.distinct_shots(project) or dialogue_only(project):
                raise ValueError(f'{exc}; {scene["id"]} 本事件第{len(prefix["shots"])+1}镜') from exc
            raise
        views.append(view)
        state = copy.deepcopy(view['state_facts']['end'])
        camera = copy.deepcopy(view['camera_context'])
        if history is not None:
            history = copy.deepcopy(view['action_history'])
        if columns.source_graphic(scene):
            frame = view['end_state']
        prefix['shots'].append(copy.deepcopy(raw))
        if accepted is not None:
            accepted.append({'scene_id': scene['id'], 'source_ids': copy.deepcopy(event.get('unit_ids', [])),
                **{key: copy.deepcopy(raw.get(key)) for key in
                   ('duration', 'picture', 'changes', 'action_ids', 'action_phases', 'speech', 'sfx')},
                    'soundscape': copy.deepcopy(scene.get('soundscape')),
                **({'sfx': view['sfx'], 'shot_design': copy.deepcopy(view['shot_design'])} if 'shot_design' in view else {}),
                **({'purpose': raw['purpose']} if (project or {}).get('config', {}).get('timing_profile') == 'fast-narration/2' and pure_reaction(raw) else {}),
                **({'camera_relation': raw.get('photography', {}).get('relation')}
                   if dialogue_only(project) or (project or {}).get('config', {}).get('timing_profile') == 'fast-narration/2' else {})})
    require(subject == window_subject(raws, current, names, scene, project=project, root=root,
        resources=resources, batch=batch, event=event, previous_camera=previous_camera,
        previous_graphic_frame=previous_graphic_frame, action_history=action_history,
        accepted_prefix=accepted_prefix, construction_contract=contract), 'DRAFT_WINDOW_INPUT_CHANGED')
    return {'subject_sha256': subject, 'shots': shots, 'views': views,
            'next': {'current': state, 'previous_camera': camera, 'graphic_frame': frame,
                     **({'action_history': history} if history is not None else {})}}


def _label(index):
    value = ''
    while True:
        value = chr(65 + index % 26) + value
        index = index // 26 - 1
        if index < 0:
            return value


HEADER_FIELDS = ('constraints', 'global_scene', 'sound')


def _header_range_marker(value):
    return isinstance(value, str) and re.match(r'^\s*镜\s*\d+\s*(?:[—–\-~至到]\s*(?:镜\s*)?\d+\s*)?[：:]', value) is not None


def _header_shots_subject(shots):
    values = copy.deepcopy(shots)
    for shot in values:
        shot.get('photography', {}).pop('design_review', None)
    return hashed(values)


def _range_text(events, field):
    ranges = []
    start = 1
    for event in events:
        stop = start + len(event['shots']) - 1
        value = event[field]
        if ranges and ranges[-1][2] == value:
            ranges[-1] = (ranges[-1][0], stop, value)
        else:
            ranges.append((start, stop, value))
        start = stop + 1
    if len(ranges) == 1:
        return ranges[0][2]
    return '；'.join(('镜%02d' % a if a == b else '镜%02d—%02d' % (a, b)) + '：' +
                     (value or ('自然声音按本镜画面与音效执行' if field == 'sound' else '按本镜音效执行'))
                     for a, b, value in ranges)


def _pack_events(events, units, limit):
    rows = [dict(id='event_%04d' % n, episode=e['episode'], shots=e['shots'])
            for n, e in enumerate(events)]
    boundaries = boundary_speech_context({'story_units': list(units.values()), 'segments': rows})
    atoms = []
    for index, event in enumerate(events):
        status = boundaries.get(rows[index]['id'], {}).get('status')
        if (atoms and atoms[-1][-1]['episode'] == event['episode'] and
                status in ('mid_word_split', 'mid_sentence_split')):
            atoms[-1].append(event)
        else:
            atoms.append([event])
    if any(sum(event['seconds'] for event in atom) > limit for atom in atoms):
        # Only refine oversized containers; nearest speech must still see the full chain.
        flat = [(event, shot) for event in events for shot in event['shots']]
        fine = boundary_speech_context({'story_units': list(units.values()), 'segments': [
            dict(id='shot_%06d' % i, episode=event['episode'], shots=[shot])
            for i, (event, shot) in enumerate(flat)]})
        expanded, cursor = [], 0
        for atom in atoms:
            count = sum(len(event['shots']) for event in atom)
            if sum(event['seconds'] for event in atom) <= limit:
                expanded.append(atom)
                cursor += count
                continue
            parts = []
            for event, shot in flat[cursor:cursor + count]:
                status = fine.get('shot_%06d' % cursor, {}).get('status')
                piece = dict(event, shots=[shot], seconds=shot['duration'])
                if (parts and parts[-1][-1]['episode'] == event['episode'] and
                        status in ('mid_word_split', 'mid_sentence_split')):
                    parts[-1].append(piece)
                else:
                    parts.append([piece])
                cursor += 1
            expanded.extend(parts)
        atoms = expanded
    groups = []
    pending = []
    seconds = 0
    for atom in atoms:
        total = sum(event['seconds'] for event in atom)
        require(total <= limit, 'DRAFT_SENTENCE_ATOM_EXCEEDS_SEGMENT:' +
                ','.join(dict.fromkeys(uid for event in atom for uid in event['source_ids'])) +
                ':existing_shot_chain_seconds=' + str(total))
        if pending and (pending[-1]['episode'] != atom[0]['episode'] or seconds + total > limit):
            groups.append(pending)
            pending = []
            seconds = 0
        pending.extend(atom)
        seconds += total
    if pending:
        groups.append(pending)
    return groups


def _continuation_reason(first, opening):
    return ('开篇按源场起态取景；' if opening else
            '首镜切换取景，按前镜末态重建；' if first['photography']['relation'] == 'cut' else
            '首镜承接当前摄影与前镜末态；') + first['purpose']


def _pack_events_v2(events, units, limit):
    """Pack actual sentence chains, never event containers, with deterministic lexicographic costs."""
    flat = [(event, shot) for event in events for shot in event['shots']]
    rows = [dict(id='shot_%06d' % i, episode=e['episode'], shots=[s])
            for i, (e, s) in enumerate(flat)]
    boundaries = boundary_speech_context({'story_units': list(units.values()), 'segments': rows})
    atoms = []
    for i, (event, shot) in enumerate(flat):
        piece = dict(event, shots=[shot], seconds=shot['duration'])
        if (atoms and atoms[-1][-1]['episode'] == event['episode'] and
                boundaries.get(rows[i]['id'], {}).get('status') in ('mid_word_split', 'mid_sentence_split')):
            atoms[-1].append(piece)
        else:
            atoms.append([piece])
    groups, start = [], 0
    while start < len(atoms):
        stop = start + 1
        while stop < len(atoms) and atoms[stop][0]['episode'] == atoms[start][0]['episode']:
            stop += 1
        part = atoms[start:stop]
        totals = [sum(e['seconds'] for e in atom) for atom in part]
        require(all(total <= limit + 1e-7 for total in totals), 'DRAFT_SENTENCE_ATOM_EXCEEDS_SEGMENT')
        greedy, used = set(), 0.0
        for i, seconds in enumerate(totals):
            if i and used + seconds > limit + 1e-7:
                greedy.add(i); used = 0.0
            used += seconds
        # Cost: segment count, short count, moved greedy boundaries, deterministic source order.
        dp = {0: (0, 0, 0, ())}
        for end in range(1, len(part) + 1):
            seconds, best = 0.0, None
            for begin in range(end - 1, -1, -1):
                seconds += totals[begin]
                if seconds > limit + 1e-7:
                    break
                prior = dp[begin]
                cost = (prior[0] + 1, prior[1] + int(seconds <= 10 + 1e-7),
                        prior[2] + int(begin > 0 and begin not in greedy), prior[3] + (-end,))
                if best is None or cost < best:
                    best = cost
            dp[end] = best
        begin = 0
        for negative_end in dp[len(part)][3]:
            end = -negative_end
            groups.append([e for atom in part[begin:end] for e in atom])
            begin = end
        start = stop
    return groups


def packing_subject(plan, segments):
    # Continuation decisions depend on this partition; filling them must not change it.
    return hashed({'input_sha256': plan['input_sha256'], 'segments': [
        dict({key: copy.deepcopy(seg[key]) for key in ('id', 'episode', 'global_scene', 'sound')},
             shots=_header_shots_subject(seg['shots']))
        for seg in segments]})


def _segments_from_events(groups, names, items, plan, *, opening_states=None):
    segments = []
    indices = {}
    previous = None
    previous_episode = None
    for events in groups:
        episode = events[0]['episode']
        if episode != previous_episode and (plan.get('construction_contract') != CURRENT_CONSTRUCTION_CONTRACT
                or events[0]['shots'][0].get('photography', {}).get('relation') == 'opening'):
            previous = None
        index = indices.get(episode, 0)
        indices[episode] = index + 1
        sid = 'EP' + episode + '_' + _label(index)
        shots = [shot for event in events for shot in event['shots']]
        first = shots[0]
        opening = previous is None
        entry = first['photography']['relation']
        continuation = {'use': None if plan.get('construction_contract') == CURRENT_CONSTRUCTION_CONTRACT else False,
            'reason': _continuation_reason(first, opening),
            'state': ((opening_states[episode] if opening_states and episode in opening_states else
                       _opening_state(first, names, items)) if opening else
                     '人物起态由首镜衔接派生；本镜起始空间见站位，动作见画面。')}
        if not opening:
            first_cut = next((n for n, shot in enumerate(shots, 1)
                              if shot['photography']['relation'] == 'cut'), None)
            continuation['edit_plan'] = {'entry_relation': entry,
                'first_cut_target': sid + '/shot%02d' % first_cut if first_cut else None,
                'reason': first['purpose']}
        if sid in plan.get('continuations', {}):
            continuation.update(copy.deepcopy(plan['continuations'][sid]))
        for n, shot in enumerate(shots, 1):
            shot['continuity']['from'] = previous
            if previous is None:
                shot['continuity']['mode'] = 'opening'
            previous = sid + '/shot%02d' % n
        segment = {'id': sid, 'episode': episode, 'label': _label(index),
            'constraints': _range_text(events, 'constraints'), 'global_scene': _range_text(events, 'global_scene'),
            'sound': _range_text(events, 'sound'),
            'boundary_reason': '按源句候选边界与实际事件时长分组，句界歧义另审。',
            'merge_alternative': '保留完整声句事件包；设计换场不单独决定生成段界。',
            'continuation': continuation, 'shots': shots}
        values = [{field: event[field] for field in HEADER_FIELDS}
                  for event in events for _ in event['shots']]
        # The displayed ranges are lossy; retain their actual values, never decode prose.
        if any(value != values[0] for value in values[1:]) or any(
                _header_range_marker(value) for row in values for value in row.values()):
            segment['header_context'] = {'protocol': 'shot-header-context/1',
                'shots_sha256': _header_shots_subject(shots), 'values': values}
        segments.append(segment)
        previous_episode = episode
    return segments


def _require_camera_unit_caps(project, result, root):
    policy = project['config'].get('camera_policy', {})
    limit = policy.get('max_seconds') if isinstance(policy, dict) else None
    limit = limit if positive(limit) else None
    chains = {}
    for seg in result['segments']:
        for n, sh in enumerate(seg['shots'], 1):
            uid = sh['photography']['unit_id']
            unit = chains.setdefault(uid, {'unit_id': uid, 'targets': [], 'seconds': 0})
            unit['targets'].append(seg['id'] + '/shot%02d' % n); unit['seconds'] += sh['duration']
            if project['config'].get('timing_profile') == 'fast-narration/2' and pure_reaction(sh):
                unit['reaction_seconds'] = unit.get('reaction_seconds', 0) + sh['duration']
    source_caps = (remake_contract.verified_source_timing(project, result, root)['unit_caps']
                   if timing_context(project)['profile'] in FAST_TIMING_PROFILES else
                   (remake_contract.verified_source_unit_caps(project, result, root)
                    if any(unit['seconds'] > 3 for unit in chains.values()) else {}))
    if timing_context(project)['profile'] in FAST_TIMING_PROFILES:
        verified = remake_contract.verified_source_timing(project, result, root)['targets']
        for seg in result['segments']:
            for n, sh in enumerate(seg['shots'], 1):
                target = seg['id'] + '/shot%02d' % n
                if remake_contract.transfer(sh):
                    require(target in verified, 'DRAFT_TRANSFER_TIMING_NOT_VERIFIED')
    for unit in chains.values():
        problems = []
        cap = camera_unit_cap(project, policy, unit, limit, root,
            lambda ref, base, where: None if _current_reset_source({'source': ref}, base) else
                problems.append(('DRAFT_CAMERA_EXCEPTION_SOURCE_MISSING_OR_CHANGED', where)),
            lambda *a: problems.append(a), source_caps)
        require(not problems, str(problems))
        require(cap is None or unit['seconds'] <= cap + 1e-7, 'DRAFT_CONTINUOUS_CAMERA_UNIT_TOO_LONG')


def compose(project, resources, batch, names, plan, *, preview=False):
    """Return a new batch; rejection leaves all caller objects untouched."""
    import prompt_workflow as api
    if not project.get('_path'):
        raise ValueError('INTAKE_PROJECT_PATH_REQUIRED')
    api.require_prompt_intake(project, Path(project['_path']).parent)
    if preview:
        plan = dict(plan, continuations={})
    require(columns.enabled(project), 'DRAFT_NEW_COLUMN_CONTRACT_REQUIRED')
    contract = plan.get('construction_contract')
    require(contract in CONSTRUCTION_CONTRACTS, 'DRAFT_CONSTRUCTION_CONTRACT_REQUIRED')
    require(not batch.get('segments'), 'DRAFT_REQUIRES_EMPTY_BATCH')
    require(plan.get('project_id') == project['project_id'] and
            plan.get('input_sha256') == input_subject(project, resources, batch, names,
                construction_contract=contract), 'DRAFT_INPUT_CHANGED')
    scenes = plan.get('scenes')
    if isinstance(scenes, list) and any(isinstance(s, dict) and
            not (columns.enabled(project) and columns.source_graphic(s)) for s in scenes):
        require(not _fixed_opening_work_note(project), 'DRAFT_INTERNAL_WORK_TEXT:fixed_opening')
    units = {u['id']: u for u in batch['story_units']}
    items, problems = planning_items(resources)
    require(not problems, 'DRAFT_PENDING_IMAGES:' + str(problems))
    classified = not appearance_classification_readiness(project, batch, names) if batch.get('appearances') else False
    appearances = appearance_map(batch) if classified else {}
    code_items={r['code']:r for r in items.values() if r.get('code')}
    routes = {v['id']: v for v in resources.get('voice_routes', [])}
    known = set(names) | set(items)
    cfg = project['config']
    root = Path(project['_path']).parent if project.get('_path') else Path.cwd()
    require(all(positive(cfg.get(k)) for k in ('shot_min', 'shot_max', 'segment_max')), 'DRAFT_LIMITS_REQUIRED')
    require(isinstance(plan.get('scenes'), list) and plan['scenes'], 'DRAFT_SCENES_REQUIRED')
    result = copy.deepcopy(batch)
    result['segments'] = []
    result['construction_contract'] = contract
    result['reviews'] = {}
    # Old inventory is not silently signed for a newly constructed partition.
    result['appearances'] = {'status': 'pending', 'coverage': 'unresolved', 'entities': []}
    current = {}; action_history = {}; previous_ep = None; last_shot = None; last_shot_episode = None; events = []
    establishing_count = 0
    voice_cursors = {}; action_seen = []; source_sequence = []; actual_onsets = []; actual_touches = []; serial = 0
    source_rank = {uid: n for n, uid in enumerate(units)}
    seen_scenes = set()
    for scene in plan['scenes']:
        scene_id = scene.get('id'); episode = str(scene.get('episode', '')).zfill(2)
        require(text(scene_id) and scene_id not in seen_scenes, 'DRAFT_SCENE_ID_DUPLICATE_OR_MISSING')
        seen_scenes.add(scene_id)
        require(episode in [str(x).zfill(2) for x in project['target_episodes']], 'DRAFT_EPISODE_OUTSIDE_SCOPE')
        source_ids = scene.get('source_ids', [])
        require(source_ids and all(u in units and str(units[u]['episode']).zfill(2) == episode for u in source_ids)
                and text(scene.get('basis')), 'DRAFT_SCENE_SOURCE_BASIS_REQUIRED')
        env = copy.deepcopy(scene.get('environment', {})); rid = env.get('resource_id')
        graphic = columns.source_graphic(scene)
        environment_shot = {'environment': env, 'resource_ids': [rid] if rid is not None else [],
                            'visibility': {}, 'action_ids': env.get('source_ids', [])}
        env_errors=columns._environment_errors(environment_shot, items, require_adopted=False,
                                               source_units=units, episode=episode)
        require(not env_errors,'DRAFT_ENVIRONMENT:'+str(env_errors))
        require(graphic or env.get('kind') == 'described' or rid in items and text(items[rid].get('code')), 'DRAFT_ENVIRONMENT_BINDING_REQUIRED')
        require(graphic or env.get('kind') == 'described' or (env.get('kind') == 'scene' and items[rid]['kind'] == 'scene') or
                (env.get('kind') == 'embedded' and items[rid]['kind'] == 'prop' and text(env.get('label'))),
                'DRAFT_ENVIRONMENT_KIND')
        require('sound' not in scene, 'DRAFT_LEGACY_SOUND_REQUIRES_MIGRATION')
        require(text(scene.get('description')) and isinstance(scene.get('soundscape'), str),
                'DRAFT_SCENE_DESCRIPTION_AND_SOUNDSCAPE_REQUIRED')
        require(isinstance(scene.get('constraints', ''), str), 'DRAFT_SCENE_CONSTRAINTS_INVALID')
        require(not graphic or scene['soundscape'] == '', 'DRAFT_GRAPHIC_SOUNDSCAPE_MUST_BE_EMPTY')
        require(not reference_text.authored_resource_codes(scene['description']),
                'DRAFT_SCENE_DESCRIPTION_NO_MANUAL_CODES')
        initial = copy.deepcopy(scene.get('initial_state', {}))
        if graphic:
            require(initial == {} and text(scene.get('empty_space')) and not generic_review_reason(scene['empty_space']),
                    'DRAFT_GRAPHIC_OPEN_FRAME_REQUIRED')
            require(set(env['source_ids']) <= set(source_ids), 'DRAFT_GRAPHIC_SOURCE_OUTSIDE_SCENE')
            require(isinstance(scene.get('events'), list) and scene['events']
                    and all(isinstance(event, dict) and isinstance(event.get('shots'), list)
                            for event in scene['events']), 'DRAFT_EVENTS_REQUIRED')
            require(any(raw.get('source_literal_spans') for event in scene.get('events', []) for raw in event.get('shots', [])),
                    'DRAFT_GRAPHIC_LITERAL_REQUIRED')
        else:
            _facts(initial, known, initial=True)
        has_prior_scene = bool(events)
        reset = (not has_prior_scene or scene.get('reset') is True
                 or contract != CURRENT_CONSTRUCTION_CONTRACT and previous_ep != episode)
        if previous_ep != episode:
            establishing_count = 0
        if reset:
            current = initial
            if previous_ep != episode and contract != CURRENT_CONSTRUCTION_CONTRACT:
                last_shot = None
                action_history = {}
        else:
            require(initial == current, 'DRAFT_SCENE_RESET_NEEDS_SOURCE_BASIS')
        scene_shots = 0; graphic_frame = None

        require(isinstance(scene.get('events'), list) and scene['events'], 'DRAFT_EVENTS_REQUIRED')
        for event in scene['events']:
            event_ids = event.get('unit_ids', [])
            require(event_ids and len(event_ids) == len(set(event_ids)) and all(u in source_ids for u in event_ids),
                    'DRAFT_EVENT_SOURCE_IDS_REQUIRED')
            event_shots = []
            require(isinstance(event.get('shots'), list) and event['shots'], 'DRAFT_EVENT_SHOTS_REQUIRED')
            for raw in event['shots']:
                serial += 1; scene_shots += 1
                prepared = prepare_shot(raw, current, names, items, scene, units=units,
                                        previous_graphic_frame=graphic_frame,
                                         action_history=action_history, project=project, root=root,
                                         construction_contract=contract)
                if shot_design.enabled(project):
                    raw = dict(raw, sfx=prepared['sfx'], transition=prepared['transition'])
                visible, visibility = prepared['visible_ids'], prepared['visibility']
                if classified:
                    _classified_visible_bindings(visible, prepared['resource_ids'], items, appearances, project, resources)
                errors = []
                p, motion = prepared['photography'], prepared['motion']
                # A sourced independent episode may start with opening; real cuts retain the actual prior shot.
                independent_opening = (contract == CURRENT_CONSTRUCTION_CONTRACT and reset and scene_shots == 1
                    and previous_ep != episode and p['relation'] == 'opening')
                prior_shot = None if independent_opening else last_shot
                require(not (reset and scene_shots == 1 and previous_ep == episode) or p['relation'] == 'cut',
                        'DRAFT_SOURCE_RESET_REQUIRES_CUT')
                require(not (reset and scene_shots == 1 and (previous_ep == episode
                            or contract == CURRENT_CONSTRUCTION_CONTRACT and has_prior_scene))
                        or _source_reset_transition_present(raw), 'DRAFT_SOURCE_RESET_TRANSITION_REQUIRED')
                require(not graphic or raw['sfx'] == '无', 'SOURCE_GRAPHIC_MUST_BE_SILENT')
                require((prior_shot is None) == (p['relation'] == 'opening'), 'DRAFT_OPENING_RELATION_WRONG')
                p['unit_id'] = prior_shot['photography']['unit_id'] if p['relation'] == 'continue' and prior_shot else ('draft_%s_%04d' % (project['worker_namespace'],serial) if project.get('worker_namespace') else 'draft_%04d' % serial)
                shot = {'size': raw['size'], 'motion': motion, 'photography': p, 'visible_ids': list(visible),
                        'visibility': copy.deepcopy(visibility), 'environment': copy.deepcopy(env)}
                if 'shot_design' in prepared:
                    shot['shot_design'] = prepared['shot_design']
                if prompt_presentation.distinct_shots(project) and prior_shot and p['relation'] == 'continue':
                    raise ValueError(f'VISIBLE_CUT_CONTINUE:{scene_id} 第{serial-1}→{serial}镜：'
                                     + visible_cut_detail(prior_shot, shot))
                if p['relation'] == 'continue':
                    require(prior_shot is not None, 'DRAFT_CONTINUE_WITHOUT_PREDECESSOR')
                    require(not continuation_errors(prior_shot, shot), 'DRAFT_CAMERA_CONTINUATION:' + str(continuation_errors(prior_shot, shot)))
                if p['relation'] == 'cut' and prior_shot:
                    a, b = physical_frame_signature(prior_shot), physical_frame_signature(shot)
                    source_reset = reset and scene_shots == 1 and _current_reset_source(
                        {'source': project['sources']['script']}, root)
                    if a is not None and a == b and prompt_presentation.distinct_shots(project) and not source_reset:
                        raise ValueError(f'VISIBLE_CUT_SAME_VIEW:{scene_id} 第{serial-1}→{serial}镜：'
                                         + visible_cut_detail(prior_shot, shot))
                    require(source_reset or not (a is not None and a == b), 'DRAFT_NO_PHYSICAL_CUT')
                duration = raw.get('duration')
                speeches = copy.deepcopy(raw.get('speech', []))
                actions = copy.deepcopy(raw.get('action_ids', []))
                empty = raw.get('empty_purpose')
                require(shot_duration_allowed(raw, units, cfg['shot_min'], cfg['shot_max'], project=project, root=root,
                source_verified=(timing_context(project)['profile'] in FAST_TIMING_PROFILES and remake_contract.author_camera(project, raw, root) is not None)),
                        'DRAFT_DURATION_OUTSIDE_LIMITS')
                if functional_empty_shot(raw, units, episode=episode, graphic=graphic) and empty == 'establishing':
                    establishing_count += 1
                sequence_errors = empty_shot_sequence_errors(dict(shot, empty_purpose=empty, action_ids=actions, speech=speeches), prior_shot,
                    graphic=graphic, previous_graphic=bool(prior_shot and columns.source_graphic(prior_shot)),
                    at_opening=last_shot_episode != episode, establishing_count=establishing_count, units=units, episode=episode,
                    previous_episode=last_shot_episode)
                require(not sequence_errors, 'DRAFT_EMPTY_SHOT_SEQUENCE:' + str(sequence_errors))
                require(isinstance(speeches, list) and isinstance(actions, list), 'DRAFT_SOURCE_BINDINGS_LIST')
                require(all(_action_in_event(uid, event_ids, units) for uid in actions), 'DRAFT_ACTION_SOURCE')
                context_errors = source_context_errors(raw, units, episode, allowed=event_ids)
                require(not context_errors, 'DRAFT_SOURCE_CONTEXT:' + str(context_errors))
                action_seen.extend(actions)
                last_window=-1.0
                for sp in speeches:
                    uid = sp.get('unit_id'); a = sp.get('start'); b = sp.get('end'); vid = sp.get('voice_id')
                    require(_span_in_event(sp, event_ids, units, speech=True), 'DRAFT_SPEECH_SOURCE_SPAN')
                    dialogue_location(units[uid], sp, raw.get('visible_ids', []))
                    require(a == voice_cursors.get(uid, 0), 'DRAFT_SPEECH_GAP_REPEAT_OR_ORDER')
                    route = _speech_voice_route(sp, units[uid], routes, code_items,
                                                project=project, resources=resources, names=names, batch=batch)
                    if classified and (not dialogue_only(project) or units[uid]['type'] in DIALOGUE_TYPES):
                        for voice in voice_ids(sp):
                            problems = single_voice_findings(routes[voice], batch, names)
                            require(not problems, 'DRAFT_VOICE_CLASSIFICATION:' + str(problems))
                    require(text(sp.get('performance')), 'DRAFT_PERFORMANCE_REQUIRED')
                    wa, wb = sp.get('window_start'), sp.get('window_end')
                    require(type(wa) in (int, float) and type(wb) in (int, float) and
                            valid_speech_window(wa,wb,duration,last_window), 'DRAFT_SPEECH_WINDOW')
                    last_window=wb
                    voice_cursors[uid] = b
                    if not source_sequence or source_sequence[-1] != uid:
                        source_sequence.append(uid)
                types = {units[s['unit_id']]['type'] for s in speeches}
                require(dialogue_only(project) or not sound_mode_collision(types), 'DRAFT_SOUND_MODE_COLLISION')
                # Simultaneous source references in one shot keep source order;
                # later phases may repeat, but declarations cannot reorder onsets.
                for uid in sorted(set(actions) | {sp['unit_id'] for sp in speeches}, key=source_rank.__getitem__):
                    actual_touches.append(uid)
                    if uid not in actual_onsets:
                        actual_onsets.append(uid)
                refs, contexts = prepared['resource_ids'], prepared['context_resource_ids']
                delta = copy.deepcopy(raw['changes'])
                projected = prepared['state_facts']
                start, current = projected['start'], projected['end']
                phases = copy.deepcopy(raw.get('action_phases', []))
                action_history = advance_action_history(action_history, phases)
                facts = {'start': start, 'end': copy.deepcopy(current), 'actions': phases}
                state_fact_checks({'state_facts': facts}, None, 'new', lambda *a: errors.append(a))
                require(not errors, 'DRAFT_STATE_FACTS:' + str(errors))
                picture = prepared['picture']
                for literal in raw.get('source_literal_spans', []):
                    uid, a, b = literal.get('unit_id'), literal.get('start'), literal.get('end')
                    require(_span_in_event(literal, event_ids, units) and text(literal.get('label')), 'DRAFT_LITERAL_SOURCE_SPAN')
                require(p['relation'] != 'cut' or specific_transition(raw.get('transition')),
                        'DRAFT_TRANSITION_CONNECTION_REQUIRED')
                shot.update({'duration': duration, 'purpose': raw['purpose'], 'transition': raw.get('transition') or
                             {'opening':'开篇', 'continue':'延续当前摄影'}.get(p['relation'], ''),
                    'angle_key': p['viewpoint_key'],
                    'framing': prepared['source_camera']['framing'] if remake_contract.transfer(raw) else '；'.join(p['composition']),
                    'camera': prepared['source_camera']['camera'] if remake_contract.transfer(raw) else columns.motion_text(shot),
                     'space': prepared['space'],
                    'picture': picture, 'sfx': raw['sfx'], 'resource_ids': refs, 'context_resource_ids': contexts,
                    'action_ids': actions, 'speech': speeches, 'state_facts': facts,
                    'continuity': {'from': None, 'mode': 'scene_change' if reset and scene_shots == 1 else 'continuous',
                                    'end_state': prepared['end_state']}})
                if graphic:
                    shot['source_literal_spans'] = copy.deepcopy(raw.get('source_literal_spans', []))
                if empty:
                    shot['empty_purpose'] = empty
                if reset and scene_shots == 1:
                    shot['state_reset'] = {'project_id': project['project_id'],
                        'kind': 'new_episode' if previous_ep != episode else 'scene_change',
                        'reason': scene['basis'], 'source': project['sources']['script']}
                for optional in ('state_usage', 'speech_pauses', 'source_fact_id', 'action_seconds', 'source_context_ids', 'remake_binding', 'visible_cut_review', 'shot_design'):
                    if optional in raw:
                        shot[optional] = copy.deepcopy(raw[optional])
                require(valid_state_usage(shot.get('state_usage', {}), refs), 'STATE_USAGE_INVALID')
                for group in state_usage_groups(refs, items):
                    require(set(group) <= set(shot.get('state_usage', {})),
                            'MULTI_STATE_USAGE_REQUIRED:' + ','.join(group) + ':scene=' + scene_id +
                            ':scene_shot=' + str(scene_shots))
                allowed = {items[r].get('code') for r in refs + contexts}
                allowed.update(routes[vid].get('code') for sp in speeches for vid in voice_ids(sp))
                allowed.update(temporary_references(names, items, {}, shot).values())
                authored = [(k,shot[k]) for k in ('space', 'picture', 'camera', 'framing', 'purpose', 'transition', 'sfx')]
                authored.append(('lens',columns.lens_text(shot)))
                authored += [('end_state',shot['continuity']['end_state'])] + [('performance',sp['performance']) for sp in speeches]
                authored += [('state_usage.' + rid, value) for rid, value in shot.get('state_usage', {}).items()]
                for field,value in authored:
                    _face_description(value, field)
                    reference_text.check_placeholders(value, lambda code, value: errors.append((code, value)))
                    if field != 'purpose':
                        require(not text_contract.internal_work_text(value),'DRAFT_INTERNAL_WORK_TEXT')
                    if field in ('picture', 'end_state'):
                        require(not text_contract.physical_work_text(value), 'DRAFT_PHYSICAL_WORK_TEXT')
                    bad = _unbound_codes(value, allowed)
                    require(not bad, 'DRAFT_UNBOUND_CODE:' + ','.join(sorted(bad)) + ':scene=' + scene_id +
                            ':scene_shot=' + str(scene_shots) + ':field=' + field + ':source=' + ','.join(event_ids))
                require(not errors, 'DRAFT_GENERATED_REFERENCE:' + str(errors))
                frame_errors = [x for x in text_contract.frame_visibility_findings(resources, shot, names, check_empty_space=True)
                                if x['level'] == 'error']
                require(not frame_errors, 'DRAFT_FRAME_VISIBILITY:' + str(frame_errors))
                variation = adjacent_camera_errors(prior_shot, shot, project=project, episode=episode,
                                                   previous_episode=last_shot_episode, root=root)
                if variation:
                    detail = visible_cut_detail(prior_shot, shot) if variation[0].startswith('VISIBLE_CUT_') else ''
                    raise ValueError(f'DRAFT_CAMERA_VARIATION:{variation} {scene_id}/第{scene_shots}镜：{detail}')
                event_shots.append(shot)
                last_shot = shot
                last_shot_episode = episode
                if graphic:
                    graphic_frame = prepared['end_state']
            seconds = sum(s['duration'] for s in event_shots)
            events.append({'episode': episode, 'shots': event_shots, 'seconds': seconds, 'source_ids': event_ids,
                'global_scene': _global_scene(scene, items),
                'constraints': _scene_constraints(scene),
                'sound': '无声' if graphic else scene['soundscape'], 'empty_space': scene.get('empty_space', '')})
        previous_ep = episode
    selected = [u for u in batch['story_units'] if str(u['episode']).zfill(2) in
                [str(x).zfill(2) for x in project['target_episodes']]]
    voices = [u for u in selected if u['type'] in SPEECH]
    expected_onsets = [u['id'] for u in selected]
    onset_ok = actual_onsets == expected_onsets
    if (not onset_ok and contract == CURRENT_CONSTRUCTION_CONTRACT
            and timing_context(project)['profile'] in FAST_TIMING_PROFILES
            and all((text(u.get('episode')) or type(u.get('episode')) is int and u['episode'] >= 0)
                    and text(u.get('scene_id')) for u in selected)):
        def scene_blocks(ids):
            blocks = [(str(units[uid]['episode']).zfill(2), units[uid]['scene_id']) for uid in ids]
            return [block for i, block in enumerate(blocks) if i == 0 or block != blocks[i - 1]]
        onset_ok = (len(actual_onsets) == len(expected_onsets) and set(actual_onsets) == set(expected_onsets)
                    and [uid for uid in actual_onsets if units[uid]['type'] != 'vo'] ==
                        [u['id'] for u in selected if u['type'] != 'vo']
                    and scene_blocks(actual_touches) == scene_blocks(expected_onsets))
    require(onset_ok, 'DRAFT_ACTUAL_SOURCE_ONSET_ORDER_OR_COVERAGE')
    require(source_sequence == [u['id'] for u in voices], 'DRAFT_SOURCE_VOICE_ORDER_OR_COVERAGE')
    require(all(voice_cursors.get(u['id']) == len(u['text']) for u in voices), 'DRAFT_SOURCE_VOICE_INCOMPLETE')
    require(set(action_seen) == {u['id'] for u in selected if u['type'] == 'action'}, 'DRAFT_SOURCE_ACTION_COVERAGE')
    packer = _pack_events_v2 if contract == CURRENT_CONSTRUCTION_CONTRACT else _pack_events
    result['segments'] = _segments_from_events(packer(events, units, cfg['segment_max']), names, items, plan)
    if shot_design.enabled(project):
        rhythm_errors = []
        visual_rhythm.declared(project, result, root, lambda *problem: rhythm_errors.append(problem))
        require(not rhythm_errors, 'DRAFT_VISUAL_RHYTHM:' + str(rhythm_errors))
        issues = shot_design.sound_sequence_errors(
            [shot for seg in result['segments'] for shot in seg['shots']], names=names, items=items)
        require(not issues, 'DRAFT_SOUND_EVENT_SEQUENCE:' + str(issues))
    if contract == CURRENT_CONSTRUCTION_CONTRACT and not preview:
        require(plan.get('packing_sha256') == packing_subject(plan, result['segments']), 'DRAFT_PACKING_PREVIEW_CHANGED')
        decisions = plan.get('continuations')
        require(isinstance(decisions, dict) and set(decisions) == {s['id'] for s in result['segments']},
                'DRAFT_CONTINUATION_DECISIONS_REQUIRED')
        prior_ids=[]
        for seg in result['segments']:
            decision = decisions[seg['id']]
            require(isinstance(decision, dict) and type(decision.get('use')) is bool and text(decision.get('reason'))
                    and not generic_review_reason(decision['reason']), 'DRAFT_CONTINUATION_REASON_REQUIRED:' + seg['id'])
            errors=tail_source_errors(decision,prior_ids)
            require(not errors,'DRAFT_CONTINUATION_SOURCE:'+seg['id']+':'+','.join(errors))
            if decision.get('use') is True and prior_ids:
                from production_contract import direct_tail_state_errors
                actual_previous = next(s for s in result['segments'] if s['id'] == prior_ids[-1])
                errors = direct_tail_state_errors(actual_previous['shots'][-1], seg['shots'][0])
                require(not errors, 'DRAFT_DIRECT_TAIL_STATE:' + seg['id'] + ':' + ','.join(errors))
            prior_ids.append(seg['id'])
    binding_gaps = actual_repeated_visible_bindings(result, list(items.values()))
    require(not binding_gaps, 'RECURRING_VISIBLE_PERSON_REQUIRES_IMAGE_OR_PENDING_BINDING:' + str(binding_gaps))
    exceptions = adjacency_exception_errors(project, result, root)
    require(not exceptions, 'DRAFT_ADJACENCY_EXCEPTION:' + str(exceptions))
    boundaries = boundary_speech_context(result)
    require(not any(r['status'] in ('mid_word_split', 'mid_sentence_split') for r in boundaries.values()),
            'DRAFT_MID_SENTENCE_GENERATION_BOUNDARY')
    require(not any(r['level']=='error' for r in speech_gap_findings(result)), 'DRAFT_UNEXPLAINED_IN_SENTENCE_GAP')
    require(not set(plan.get('continuations', {})) - {s['id'] for s in result['segments']}, 'DRAFT_UNKNOWN_CONTINUATION_TARGET')
    for seg in result['segments']:
        current_codes = {items[r].get('code') for sh in seg['shots']
                         for r in sh['resource_ids'] + sh['context_resource_ids']}
        current_codes.update(routes[vid].get('code')
                             for sh in seg['shots'] for sp in sh['speech'] for vid in voice_ids(sp))
        current_codes.update(temporary_references(names, items, seg).values())
        # Header text is authored too; a correctly bound shot cannot sanitize it.
        values = [(seg[k], False, k) for k in ('constraints', 'global_scene')]
        values += [(segment_sound(project, result, seg), False, None)]
        if not (columns.enabled(project) and seg.get('shots') and
                all(columns.source_graphic(sh) for sh in seg['shots'])):
            values.append((cfg.get('fixed_opening',''), False, 'fixed_opening'))
        continuation_fields = ('state',) if prompt_presentation.continuation_display_version(project) == 2 else ('reason', 'state')
        values += [(seg['continuation'].get(k, ''), False, 'continuation.' + k) for k in continuation_fields]
        values.append((seg['continuation'].get('edit_plan', {}).get('reason', ''), False, 'continuation.edit_plan.reason'))
        values += [
            (names[identity]['direct_description'], True, None)
            for identity in temporary_references(names, items, seg)]
        for value, definition, field in values:
            _face_description(value, field)
            if field:
                resolved = resolve_visual_text(value, names, items, seg, field=field)
                if field == 'global_scene':
                    character_codes = {items[r].get('code') for sh in seg['shots']
                        for r in sh['resource_ids'] + sh['context_resource_ids']
                        if items[r].get('kind') in ('character', 'animal')}
                    character_codes.update(temporary_references(names, items, seg).values())
                    bad = global_character_references(resolved, character_codes)
                    require(not bad, 'A_GLOBAL_SCENE_CHARACTER_REFERENCE:segment=' + seg['id'] +
                            ':global_scene:' + ','.join(bad))
            errors = []
            reference_text.check_placeholders(value, lambda *a: errors.append(a))
            require(not text_contract.internal_work_text(value, definition=definition, field=field),'DRAFT_INTERNAL_WORK_TEXT')
            require(not errors, 'DRAFT_GENERATED_REFERENCE:' + str(errors))
            require(not set(reference_text.authored_resource_codes(value)) - current_codes, 'DRAFT_UNBOUND_HEADER_CODE')
    _require_camera_unit_caps(project, result, root)
    actual=actual_appearances(result);outside=[]
    coarse_appearances(batch)  # Validate the existing inventory before preserving it.
    targets={str(e).zfill(2) for e in project['target_episodes']}
    source_episodes={str(u['episode']).zfill(2) for u in batch['story_units']}
    for row in batch.get('coarse_segments') or []:
        episode=coarse_episode(row)
        require(episode is not None or targets==source_episodes,'DRAFT_COARSE_EPISODE_REQUIRED')
        require(episode is None or episode in source_episodes,'DRAFT_COARSE_EPISODE_OUTSIDE_SOURCE')
        if episode is not None and episode not in targets:outside.append(copy.deepcopy(row))
    result['coarse_segments']=outside+[{'id':s['id'],'episode':s['episode'],
        'people':[identity for identity,segments in actual.items() if s['id'] in segments],
        'basis':s['boundary_reason']} for s in result['segments']]
    result['appearances']=appearance_template(project,result)
    errors = [finding for finding in text_contract.findings(project, resources, result, names)
              if finding['level'] == 'error']
    require(not errors, 'DRAFT_TEXT_CONTRACT:' + str(errors))
    remake_errors = []
    remake_contract.validate(project, result, root, lambda *args: None,
                             lambda *args: remake_errors.append(args))
    require(not remake_errors, 'DRAFT_REMAKE_CONTRACT:' + str(remake_errors))
    if any(k in resources.get('upstream', {}) for k in ('image_inputs', 'unassigned_images')):
        require(plan.get('input_sha256') == input_subject(project, resources, batch, names, construction_contract=contract),
                'DRAFT_INPUT_CHANGED_DURING_COMPOSE')
    return result


# Single writer context. Full compose and any input change still use the native checks.
_writer_cache = None


def writer_inputs(api, project_path, *, construction_contract=CURRENT_CONSTRUCTION_CONTRACT):
    global _writer_cache
    p = Path(project_path).resolve()
    key = (p, construction_contract)
    if _writer_cache is not None and _writer_cache[0] == key:
        _, data, files = _writer_cache
        project = data[2]
        with api.batch_runtime.task_lock(p.parent):
            expected = (api.resolve(project['resources'], p.parent),
                        api.resolve(project['batch'], p.parent))
            sources = [(api.resolve(ref, p.parent), ref['sha256']) for ref in project['sources'].values()]
            if (not (p.parent / '.task-transaction.json').exists()
                    and expected == (p.parent / 'resources.json', p.parent / 'batch.json')
                    and all(path in files and api.sha_equal(files[path], expected_sha)
                            for path, expected_sha in sources)
                    and all(path.is_file() and api.digest(path) == digest
                            for path, digest in files.items())):
                api.require_prompt_intake(project, p.parent)
                return copy.deepcopy(data)
    data, captured = run(api, p, construction_contract=construction_contract, _writer_inputs=True)
    _, _, project, resources, _, _ = data
    _writer_cache = None
    if (dialogue_only(project)
            and not project.get('asset_binding')
            and not project.get('remake')
            and not any(k in resources.get('upstream', {}) for k in ('image_inputs', 'unassigned_images'))
            and not any(k in project.get('sources', {}) for k in
                        ('asset_plan', 'extraction_handoff', 'adaptation_handoff', 'localization_handoff'))):
        _writer_cache = key, copy.deepcopy(data), captured
    return data


def _narration_basis(api, project, batch, *, external_only=True):
    require(project.get('protocol') == batch.get('protocol') == api.PROTOCOL and
            project.get('project_id') and project['project_id'] == batch.get('project_id'), 'NARRATION_PROJECT_MISMATCH')
    if external_only:
        require(dialogue_only(project), 'NARRATION_NOT_EXTERNAL')
    roles = ('script', 'names', 'decision', 'novel', 'novel_map', 'workflow_intake',
             'extraction_handoff', 'adaptation_handoff', 'localization_handoff')
    return {'project_id': project['project_id'], 'production_language': production_language(project),
            'workflow_contract_version': project.get('workflow_contract_version'),
            'target_episodes': sorted(api.prompt_target_episodes(project)), 'workflow_intake': project.get('workflow_intake'),
            'novel_source': project.get('novel_source'),
            'sources': {role: project['sources'][role] for role in roles if role in project['sources']}}


def narration_context(api, project_path):
    """Read the external lines from the adopted script before video authoring is ready."""
    return run(api, project_path, _narration_only=True)


def run(api, project_path, plan_path=None, out=None, *, preview=False,
        construction_contract=CURRENT_CONSTRUCTION_CONTRACT, _writer_inputs=False, _narration_only=False,
        _master_episodes=None):
    p, project, rp, resources, bp, batch = api.read_task(project_path)
    before = {}
    source_only = _narration_only or _master_episodes is not None
    basis = _narration_basis(api, project, batch, external_only=_narration_only) if source_only else None

    def capture(path):
        path = Path(path).resolve()
        data = path.read_bytes()
        before[path] = hashlib.sha256(data).hexdigest()
        return data

    # Bind hashes to the bytes used, not a later resampling of changed inputs.
    for path, expected in api.prompt_intake_dependency(project, p.parent).items():
        require(hashlib.sha256(capture(path)).hexdigest() == expected, 'INTAKE_FILE_CHANGED:' + str(path))
    capture(Path(__file__).with_name('workflow_intake.py'))
    dependencies = None
    if any(key in project.get('sources', {}) for key in ('extraction_handoff', 'adaptation_handoff', 'localization_handoff')):
        from runtime_config import handoff_dependencies
        dependencies = handoff_dependencies()
        for name, path in dependencies.items():
            if name != 'resolver_sha256':
                data = capture(path)
                if name == 'resolver':
                    require(hashlib.sha256(data).hexdigest() == dependencies['resolver_sha256'],
                            'SKILLS_ROOT_RESOLVER_CHANGED')
    api.require_prompt_intake(project, p.parent, external_dependencies=dependencies)
    def verify_inputs(current_project):
        require(all(q.is_file() and api.sha_equal(api.digest(q), h) for q, h in before.items()),
                'DRAFT_INPUT_CHANGED_DURING_COMPOSE')
        if dependencies is not None:
            require(handoff_dependencies() == dependencies, 'DRAFT_SKILLS_ROOT_CHANGED_DURING_COMPOSE')
        api.require_prompt_intake(current_project, p.parent, external_dependencies=dependencies)

    containers = () if source_only else ((p, project), (rp, resources), (bp, batch))
    for path, obj in containers:
        require(json.loads(capture(path).decode('utf-8-sig')) == obj,
                'DRAFT_INPUT_CHANGED_DURING_COMPOSE:' + path.name)
    sources = {}
    references = basis['sources'] if source_only else project['sources']
    for role, ref in references.items():
        q = api.resolve(ref, p.parent)
        require(q.is_file(), 'DRAFT_SOURCE_FILE_CHANGED:' + role)
        data = capture(q)
        require(api.sha_equal(before[q], ref.get('sha256')), 'DRAFT_SOURCE_FILE_CHANGED:' + role)
        if role in ('names', 'script', 'assets'):
            sources[role] = json.loads(data.decode('utf-8-sig'))
        if role == 'asset_plan':
            asset_plan = json.loads(data.decode('utf-8-sig'))
            asset_resources = api.resolve(asset_plan['resources'], q.parent)
            require(asset_resources.is_file(), 'DRAFT_ASSET_PLAN_RESOURCES_CHANGED')
            capture(asset_resources)
            require(api.sha_equal(before[asset_resources], asset_plan['resources'].get('sha256')),
                    'DRAFT_ASSET_PLAN_RESOURCES_CHANGED')
    names = sources['names']
    require(batch['story_units'] == api.normalize_script(sources['script'], names, fixed_export.enabled(project), language=production_language(project)),
            'DRAFT_ADOPTED_SOURCE_INDEX_CHANGED')
    if source_only:
        subject = hashed(basis)
        units = batch['story_units']
        narration = post_narration_plan(project, units, subject, script=sources['script'])
        if _master_episodes is None:
            result = {'project_id': project['project_id'], 'input_sha256': subject, 'post_narration': narration,
                      'source_voice_directions': _source_voice_directions(
                          units, set(basis['target_episodes']), basis['production_language'], ('vo', 'os'))}
        else:
            import script_master
            layout_path = p.parent / 'script-master-layout.json'
            layout = json.loads(capture(layout_path)) if layout_path.is_file() else None
            for visual in layout.get('visuals', []) if isinstance(layout, dict) else []:
                ref = visual['source']
                source_file = api.resolve(ref, p.parent)
                require(source_file.is_file() and api.sha_equal(api.digest(source_file), ref.get('sha256'))
                        and (source_file not in before or api.sha_equal(before[source_file], ref['sha256'])),
                        'SCRIPT_MASTER_VISUAL_SOURCE_CHANGED:' + str(visual.get('unit_id')))
                before[source_file] = ref['sha256']
            labels = _narration_source_segments(sources['script'], strict_episodes=_master_episodes)
            remake_files = None
            if project.get('remake'):
                remake_contract.load_map(project, p.parent)
                remake_files = remake_contract.referenced_files(project, p.parent)
                require(all(actual and api.sha_equal(actual, declared) for _, actual, declared in remake_files),
                        'SCRIPT_MASTER_REMAKE_SOURCE_CHANGED')
            result = script_master.build(project, units, names, _master_episodes, labels, layout, narration,
                                         remake_files=remake_files)
        _, current_project, _, _, _, current_batch = api.read_task(p)
        require(_narration_basis(api, current_project, current_batch, external_only=_narration_only) == basis
                and current_batch.get('story_units') == units,
                'DRAFT_INPUT_CHANGED_DURING_COMPOSE')
        if _master_episodes is not None:
            require(layout_path.is_file() == (layout is not None)
                    and dialogue_only(project) == dialogue_only(current_project)
                    and project.get('remake') == current_project.get('remake')
                    and (remake_files is None or remake_files == remake_contract.referenced_files(current_project, p.parent)),
                    'DRAFT_INPUT_CHANGED_DURING_COMPOSE')
        verify_inputs(current_project)
        return result
    if 'assets' in sources:
        # Parse the captured source bytes, not a second sampling of a mutable file.
        expected,upstream=api.receive_assets(api.resolve(project['sources']['assets'],p.parent),p.parent,
                                             project['project_id'],raw=sources['assets'])
        problems=api.upstream_fact_errors(project,resources,expected,upstream,p.parent)
        require(not problems,'DRAFT_UPSTREAM_FACT_REWRITTEN:'+str(problems))
    api.asset_rebind.validate_binding(api,project,resources,p.parent)
    project['_path'] = str(p)
    api.controller_image_requirements(project, resources)
    if plan_path is None:
        result = context(project, resources, batch, names, construction_contract=construction_contract, script=sources['script'])
    else:
        plan = json.loads(capture(plan_path).decode('utf-8-sig'))
        require(plan.get('project_id') == project['project_id'] and
                plan.get('input_sha256') == input_subject(project, resources, batch, names,
                    construction_contract=plan.get('construction_contract')), 'DRAFT_INPUT_CHANGED')
        problems = []
        validate_codes(project, resources, p.parent, lambda *args: problems.append(args))
        require(not problems, 'DRAFT_IMAGE_CODE_NOT_READY:' + str(problems))
        problems = appearance_readiness(project, resources, batch, names)
        require(not problems, 'DRAFT_APPEARANCE_NOT_READY:' + str(problems))
        result = (recompose if batch.get('segments') else compose)(project, resources, batch, names, plan, preview=preview)
        # Exercise the actual emitter before any candidate is written; no synthetic PASS.
        if not preview:
            for segment in result['segments']:
                api.render_segment(project, resources, result, segment)
    verify_inputs(project)
    if any(k in resources.get('upstream', {}) for k in ('image_inputs', 'unassigned_images')):
        expected = result['input_sha256'] if plan_path is None else plan['input_sha256']
        contract = result['construction_contract'] if plan_path is None else plan.get('construction_contract')
        require(expected == input_subject(project, resources, batch, names, construction_contract=contract), 'DRAFT_INPUT_CHANGED_DURING_COMPOSE')
    if plan_path is not None and project.get('remake'):
        _require_camera_unit_caps(project, result, p.parent)
    if plan_path is None:
        if _writer_inputs:
            return (result, p, project, resources, batch, names), before
        return result
    if preview:
        from production_contract import continuation_decision_context
        contexts = {row['segment_id']: row for row in continuation_decision_context(result['segments'], plan.get('continuations'))}
        packing_sha256 = packing_subject(plan, result['segments'])
        return {'status': 'PACKING_PREVIEW_NOT_REVIEWED', 'construction_contract': plan['construction_contract'],
                'packing_sha256': packing_sha256,
                'segments': [{'id': seg['id'], 'episode': seg['episode'],
                    'seconds': sum(sh['duration'] for sh in seg['shots']), 'shots': len(seg['shots']),
                    'first': seg['shots'][0], 'last': seg['shots'][-1],
                    'constraint_scope': constraint_scope_context(seg.get('constraints', ''), names,
                        planning_items(resources)[0], seg),
                    'decision': copy.deepcopy(plan.get('continuations', {}).get(seg['id'])),
                    'boundary_context': contexts[seg['id']],
                    'decision_matches_packing': plan.get('packing_sha256') == packing_sha256}
                    for seg in result['segments']], 'quality_verified_by_tool': False, 'media_verified': False}
    if api.shot_design.enabled(project):
        result['construction_source'] = api.segment_review.make_origin(api,plan_path,p.parent,plan,result)
    api.write(api.outside(out), result, fresh=True)
    return {'review_segments': [seg['id'] for seg in result['segments']] if api.shot_design.enabled(project) else [],
            'status': 'RECOMPOSE_CANDIDATE_NOT_REVIEWED' if batch.get('segments') else 'FIRST_DRAFT_CANDIDATE_NOT_REVIEWED', 'output': str(out),
            'segments': len(result['segments']), 'shots': sum(len(s['shots']) for s in result['segments']),
            'quality_verified_by_tool': False, 'media_verified': False}
