"""Explicit planning and finite state checks. No image, speech or story inference."""
import copy
import prompt_presentation
import image_naming
import reference_text
from joint_speech import voice_ids, speaker_ids
import hashlib
import json
import math
import os
import re
import stat
import unicodedata
from pathlib import Path

VISUAL_KINDS = {'character': ('Image', 1001), 'animal': ('Image', 1001),
                'scene': ('Scene', 2001), 'prop': ('Prop', 3001),
                'group': ('Group', 4001)}
COMPACT_VISUAL_KINDS = {'character': ('C', 1), 'animal': ('A', 1), 'scene': ('S', 1),
                        'prop': ('P', 1), 'group': ('G', 1)}

def visual_kinds(project):
    scheme=project.get('visual_code_scheme')
    # New current tasks carry the consumer asset-scope marker. If an older
    # caller omitted the explicit scheme, keep that task on compact codes so
    # G1/Group4001 cannot split between planning and code validation. Projects
    # without the marker retain their historical legacy interpretation.
    if (scheme is None and project.get('workflow_contract_version') == '1.6.7-a'
            and project.get('asset_scope_contract') == 'consumer/1'):
        scheme = 'compact/1'
    if scheme is None or scheme=='legacy/1': return VISUAL_KINDS
    if scheme=='compact/1': return COMPACT_VISUAL_KINDS
    raise ValueError('VISUAL_CODE_SCHEME_UNKNOWN')

LEGACY_NARRATION_MOUTH = '（画内所有人物与动物不说话、不张嘴、不对口型）'
NARRATION_MOUTH = '（画内人物与动物不说台词、不按本镜旁白或内心声对口型）'
SPEECH_RULES = ('有依据的自然非语言动作与发声按本镜设计执行，不擅自新增发声；'
                '张口不自动添加发声，切镜不重启或截断原声。')


def sound_rules(modes):
    """Only actual source modes contribute policy; a silent/VO segment invents no dialogue."""
    modes = set(modes)
    rules = SPEECH_RULES
    if modes & {'dialogue', 'offscreen'}:
        label = '现场及画外对白' if {'dialogue', 'offscreen'} <= modes else ('现场对白' if 'dialogue' in modes else '画外对白')
        rules += (label + '按对白栏连续发声；口部在画外的真实发言者不补口型、不因切镜停声；'
                  '非发言者不说台词。')
    if modes & {'vo', 'os'}:
        label = '旁白及内心声' if {'vo', 'os'} <= modes else ('旁白' if 'vo' in modes else '内心声')
        rules += label + '按旁白栏连续发声，不因切镜重启或截断。'
    return rules


def specific_transition(value):
    """Reject finite unplanned edit placeholders; this does not judge the connection."""
    if not isinstance(value, str) or not value.strip():
        return False
    compact = re.sub(r'[\W_]+', '', value, flags=re.UNICODE).casefold()
    return bool(compact) and compact not in {
        re.sub(r'[\W_]+', '', item, flags=re.UNICODE).casefold() for item in (
        '切换至本镜设计取景', '切镜至本镜取景', '切换取景', '切镜', '镜头切换',
        '待定', '转场待定', '转场待设计', '正常转场', '普通转场', '正常切换',
        '切到另一机位', '切至另一个镜头', '硬切', '淡入', '淡出',
        '无', '无变化', '无特别变化', '不适用', 'n/a', 'na', 'none',
        '切镜至本镜取景，承接同一次动作与已到达的位置',
        '切镜至本镜取景，接住已完成的动作和当前手物关系',
        '切镜至本镜取景，承接当前状态',
        '承接当前状态',
        '切至本镜不同取景，承接前一状态，不重演已完成的动作')}


def edit_transition(relation, value):
    """Preserve authored connections; an unplanned cut stays visibly unplanned."""
    prefix = {'opening':'开篇取景', 'cut':'切镜至本镜取景',
              'continue':'延续前镜，承接动作与状态，不重演已完成动作'}.get(relation, '')
    if relation == 'cut' and not specific_transition(value):
        return '转场待设计'
    if value in ('切换至本镜设计取景', prefix):
        return prefix or value
    if relation == 'continue' and value.startswith((prefix + '；', prefix + ';')):
        return value
    return prefix + '；' + value if relation == 'continue' else value


def narration_mouth(project):
    """Current narration policy; historical column contracts retain their bytes."""
    import column_contract
    return NARRATION_MOUTH if column_contract.enabled(project or {}) else LEGACY_NARRATION_MOUTH


def generic_review_reason(value):
    """Reject common bare conclusions; punctuation variants are not evidence."""
    if not isinstance(value, str) or not value.strip():
        return True
    key = ''.join(ch for ch in value.casefold() if not ch.isspace() and unicodedata.category(ch)[0] not in 'PZSC')
    generic = {'pass', 'passed', 'ok', 'okay', 'allpass', 'allpassed', 'noissue', 'noissues',
               'noproblem', 'noproblems', 'na', 'notapplicable', 'sinproblemas', 'todocorrecto',
               '不适用', '无问题', '没问题', '没有问题', '已检查', '已核对', '全部正常', '正常', '无异常',
               '未发现问题', '未见异常', '一切正常', '各项通过', '检查完成'}
    return key in generic or re.fullmatch(r'(?:已检查|已核对|检查|审阅|核对)?(?:全部|全都|均|都|已)?(?:通过|无问题|没问题|没有问题|正常|无异常)', key) is not None


def valid_state_usage(value, resource_ids):
    """State-use notes concern actual shot resources, never context-only ones."""
    return (isinstance(value, dict) and not set(value) - set(resource_ids)
            and not any(generic_review_reason(reason) for reason in value.values()))


def state_usage_groups(resource_ids, items):
    """Only simultaneous shot references of the same entity need distinct duties."""
    groups = {}
    for rid in resource_ids:
        item = items.get(rid, {})
        if item.get('kind') in VISUAL_KINDS:
            groups.setdefault((item.get('kind'), item.get('entity_id')), []).append(rid)
    return [group for group in groups.values() if len(group) > 1]

CONSTRUCTION_CONTRACT = 'source-sound-packing/1'
CURRENT_CONSTRUCTION_CONTRACT = 'source-sound-packing/2'
CONSTRUCTION_CONTRACTS = frozenset((CONSTRUCTION_CONTRACT, CURRENT_CONSTRUCTION_CONTRACT))
EMPTY_SHOT_CAPS = {'establishing': 3, 'emotion': 3, 'prop': 3, 'transition': 3}


def visible_mouths(shot):
    """Use the crop declared for this shot, with the existing legacy fallback."""
    visibility = shot.get('visibility') or {}
    partial = set(visibility.get('partial_ids', []))
    return visibility.get('mouth_visible_ids', [v for v in shot.get('visible_ids', []) if v not in partial])


def dialogue_location(unit, speech, visible_ids):
    """Validate an explicit dialogue origin and resolve this fragment's location."""
    if 'dialogue_origin' in speech:
        origin = speech['dialogue_origin']
        if (unit.get('type') != 'dialogue' or not isinstance(origin, dict)
                or set(origin) != {'kind', 'basis'} or origin.get('kind') != 'offscreen'
                or not isinstance(origin.get('basis'), str) or not origin['basis'].strip()):
            raise ValueError('DIALOGUE_ORIGIN_INVALID')
        return 'offscreen'
    if unit.get('type') == 'dialogue':
        return 'onscreen' if any(identity in visible_ids for identity in speaker_ids(unit)) else 'offscreen'
    return 'offscreen' if unit.get('type') == 'offscreen' else None


DIALOGUE_ONLY = 'dialogue-only/1'
GENERATED_SPEECH = 'generated/1'
DIALOGUE_TYPES = frozenset(('dialogue', 'offscreen'))


def dialogue_only(project):
    mode = (project or {}).get('config', {}).get('speech_output', GENERATED_SPEECH)
    if mode not in (DIALOGUE_ONLY, GENERATED_SPEECH):
        raise ValueError('SPEECH_OUTPUT_INVALID')
    return mode == DIALOGUE_ONLY


def generation_speech(project, units, shot):
    speech = shot.get('speech', [])
    if not dialogue_only(project):
        return speech
    # Malformed references remain visible to the caller's normal source validator.
    return [part for part in speech if units.get(part.get('unit_id'), {}).get('type') not in ('vo', 'os')]


def generation_voice_ids(project, batch, segments):
    units = {unit['id']: unit for unit in batch.get('story_units', [])}
    return list(dict.fromkeys(vid for seg in segments for shot in seg.get('shots', [])
                              for part in generation_speech(project, units, shot) for vid in voice_ids(part)))


def sound_mode_collision(types):
    types = set(types)
    return bool(types & {'vo', 'os'} and types & {'dialogue', 'offscreen'})


def finite_number(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def action_budget_error(shot, *, require_missing=False):
    """Validate a declaration, never infer physical motion from prose or state."""
    actions = shot.get('action_ids', [])
    phases = shot.get('action_phases', [])
    facts = shot.get('state_facts', {})
    final_phases = facts.get('actions', []) if isinstance(facts, dict) else []
    photo = shot.get('photography', {})
    effect = photo.get('time_effect') if isinstance(photo, dict) else None
    if effect is not None:
        duration = shot.get('duration')
        if not finite_number(duration) or duration <= 0 or not isinstance(effect, dict):
            return 'ACTION_TIME_OVERFLOW_NO_CLAMP'
        if effect.get('kind') == 'freeze':
            at, hold = effect.get('frame_at'), effect.get('hold_seconds')
            if (not finite_number(at) or at < 0
                    or not finite_number(hold) or hold <= 0 or at + hold > duration + 1e-9):
                return 'ACTION_TIME_OVERFLOW_NO_CLAMP'
        if (actions or phases or final_phases) and 'action_seconds' not in shot:
            return 'ACTION_SECONDS_REQUIRED_FOR_PLANNED_ACTION'
    if 'action_seconds' not in shot:
        return ('ACTION_SECONDS_REQUIRED_FOR_PLANNED_ACTION'
                if require_missing and (actions or phases or final_phases) else None)
    seconds, duration = shot['action_seconds'], shot.get('duration')
    if (not finite_number(seconds)
            or not finite_number(duration) or duration <= 0):
        return 'ACTION_TIME_OVERFLOW_NO_CLAMP'
    available = duration
    if isinstance(effect, dict) and effect.get('kind') == 'freeze':
        available -= effect['hold_seconds']
    if isinstance(effect, dict) and effect.get('kind') == 'speed':
        rate = effect.get('rate')
        if not finite_number(rate) or rate <= 0:
            return 'ACTION_TIME_OVERFLOW_NO_CLAMP'
        try:
            seconds /= rate
        except OverflowError:
            return 'ACTION_TIME_OVERFLOW_NO_CLAMP'
    if 0 < seconds <= available + (1e-9 if effect is not None else 0):
        return None
    if (seconds == 0 and isinstance(actions, list) and actions
            and all(isinstance(uid, str) and uid for uid in actions)
            and phases == [] and final_phases == []):
        return None
    return 'ACTION_TIME_OVERFLOW_NO_CLAMP'


def source_context_errors(shot, units, episode, *, allowed=None):
    """Additional visible source facts never certify execution of a source action."""
    if 'source_context_ids' not in shot:
        return []
    ids = shot['source_context_ids']
    if (not isinstance(ids, list) or any(not isinstance(uid, str) for uid in ids)
            or len(ids) != len(set(ids))):
        return [('SOURCE_CONTEXT_IDS_INVALID', '')]
    errors = []
    for uid in ids:
        unit = units.get(uid) if isinstance(units, dict) else None
        if not isinstance(unit, dict) or unit.get('type') != 'action':
            errors.append(('SOURCE_CONTEXT_SOURCE_WRONG', uid))
        elif str(unit.get('episode')).zfill(2) != str(episode).zfill(2):
            errors.append(('SOURCE_CONTEXT_EPISODE_WRONG', uid))
        elif allowed is not None and uid not in allowed:
            errors.append(('SOURCE_CONTEXT_OUTSIDE_EVENT', uid))
    return errors


FAST_TIMING_PROFILES = ('fast-narration/1', 'fast-narration/2')


def pure_reaction(shot):
    purpose = shot.get('purpose')
    return isinstance(purpose, str) and purpose.lstrip().startswith(('纯反应：', '纯反应:'))


def timing_context(project):
    cfg = project.get('config', {})
    profile = cfg.get('timing_profile', 'legacy')
    if profile != 'legacy' and profile not in FAST_TIMING_PROFILES:
        raise ValueError('TIMING_PROFILE_UNKNOWN')
    fast = profile == 'fast-narration/1'
    policy = cfg.get('camera_policy', {})
    external_narration = dialogue_only(project)
    if profile == 'fast-narration/2':
        return {'profile': profile, 'ordinary_max': 2.0, 'absolute_max': 2.0, 'pure_reaction_max': 1.0,
                'recommended_seconds': {'pure_reaction': [.5, .8], 'action': [.8, 1.5], 'recognition_space_key_action': [1.2, 2.0]},
                'project_shot_min': cfg.get('shot_min'), 'project_shot_max': cfg.get('shot_max'),
                'project_shot_hard_max': cfg.get('shot_hard_max'),
                'project_camera_max': policy.get('max_seconds') if isinstance(policy, dict) else None}
    return {'profile': profile, 'ordinary_max': 1.5 if external_narration else 1.2 if fast else None,
            'absolute_max': 1.5 if fast or external_narration else None,
            'recommended_min': 0.6 if fast else None, 'recommended_max': 1.0 if fast else None,
            'project_shot_min': cfg.get('shot_min'), 'project_shot_max': cfg.get('shot_max'),
            'project_shot_hard_max': cfg.get('shot_hard_max'),
            'project_camera_max': policy.get('max_seconds') if isinstance(policy, dict) else None}


def recognition_exception(project, unit_id, targets, root):
    """Current, scoped source and explicit recognition need; no hard limit is raised."""
    ordinary = timing_context(project)['ordinary_max']
    if ordinary is None:
        return None
    policy = project.get('config', {}).get('camera_policy', {})
    for row in policy.get('exceptions', []) if isinstance(policy, dict) else []:
        if not isinstance(row, dict) or row.get('unit_id') != unit_id:
            continue
        expected = row.get('targets')
        if (row.get('project_id') != project.get('project_id') or not isinstance(expected, list) or not expected
                or not all(isinstance(x, str) and x for x in expected) or len(set(expected)) != len(expected)
                or (targets is not None and set(targets) != set(expected))
                or not isinstance(row.get('recognition_basis'), str) or not row['recognition_basis'].strip()
                or not isinstance(row.get('reason'), str) or not row['reason'].strip()
                or generic_review_reason(row['recognition_basis']) or generic_review_reason(row['reason'])
                or not finite_number(row.get('max_seconds')) or row['max_seconds'] <= ordinary):
            continue
        ref = row.get('source')
        if not isinstance(ref, dict) or not isinstance(ref.get('path'), str) or not isinstance(ref.get('sha256'), str) or root is None:
            continue
        try:
            path = Path(ref['path'])
            if not path.is_absolute(): path = Path(root) / path
            if hashlib.sha256(path.read_bytes()).hexdigest() != ref['sha256'].lower(): continue
        except (OSError, ValueError, TypeError):
            continue
        return row
    return None


def shot_duration_allowed(shot, units, minimum, maximum, *, epsilon=0, project=None, root=None, targets=None, source_verified=False):
    """Apply project hard bounds and profile; verified transfer is checked separately."""
    duration = shot.get('duration')
    if not all(finite_number(v) and v > 0 for v in (duration, minimum, maximum)): return False
    hard = (project or {}).get('config', {}).get('shot_hard_max')
    if hard is not None and (not finite_number(hard) or hard <= 0 or duration > hard): return False
    context = timing_context(project or {})
    if context['profile'] == 'fast-narration/2':
        if source_verified:
            if dialogue_only(project):
                return duration <= min(maximum, 1.5)
            return maximum == context['absolute_max'] or duration <= maximum
        cap = context['pure_reaction_max'] if pure_reaction(shot) else context['ordinary_max']
        return duration <= min(maximum, cap)
    if dialogue_only(project):
        return duration <= min(maximum, context['absolute_max'])
    if context['profile'] == 'legacy': return duration <= min(maximum, 3)
    if source_verified: return maximum == context['absolute_max'] or duration <= maximum
    if duration > min(maximum, context['absolute_max']): return False
    if duration <= context['ordinary_max']: return True
    unit_id = shot.get('photography', {}).get('unit_id')
    exception = recognition_exception(project, unit_id, targets, root)
    return bool(exception and duration <= exception['max_seconds'])


def functional_empty_shot(shot, units=None, *, episode=None, graphic=False):
    """Pure empty frames exclude current source actions/onsite speech, never prose guesses."""
    if graphic or shot.get('visible_ids'):
        return False
    if isinstance(units, dict) and episode is not None:
        def source(uid, kinds):
            unit = units.get(uid) if isinstance(uid, str) else None
            return (isinstance(unit, dict) and unit.get('type') in kinds
                    and str(unit.get('episode')).zfill(2) == str(episode).zfill(2))
        actions = shot.get('action_ids', [])
        if isinstance(actions, list) and actions and all(source(uid, {'action'}) for uid in actions):
            return False
        speech = shot.get('speech', [])
        if isinstance(speech, list) and any(isinstance(sp, dict)
                and source(sp.get('unit_id'), {'dialogue', 'offscreen'}) for sp in speech):
            return False
    return True


def empty_shot_function_errors(shot, duration, *, graphic=False, units=None, episode=None, source_verified=False):
    """Source-bearing unmanned shots keep ordinary timing and execution review."""
    if not functional_empty_shot(shot, units, episode=episode, graphic=graphic):
        return []
    purpose = shot.get('empty_purpose')
    cap = EMPTY_SHOT_CAPS.get(purpose) if isinstance(purpose, str) else None
    # Duration validity/range remains with the caller's current project limits.
    if cap is None or not source_verified and type(duration) in (int, float) and duration > cap + 1e-7:
        return ['EMPTY_SHOT_FUNCTION_OR_DURATION']
    return []


def empty_shot_sequence_errors(shot, previous, *, graphic=False, previous_graphic=False,
                               at_opening, establishing_count, units=None, episode=None, previous_episode=None):
    """Requires the actual predecessor and episode position; not a per-shot proof."""
    if not functional_empty_shot(shot, units, episode=episode, graphic=graphic):
        return []
    errors = []
    if previous and functional_empty_shot(previous, units,
            episode=previous_episode if previous_episode is not None else episode, graphic=previous_graphic):
        errors.append('CONSECUTIVE_EMPTY_SHOTS')
    if shot.get('empty_purpose') == 'establishing' and (establishing_count > 1 or not at_opening):
        errors.append('ESTABLISHING_SHOT_ONLY_AT_OPENING')
    return errors


def spoken_language(project):
    value = project.get('config', {}).get('language')
    if not isinstance(value, str) or not value.strip():
        raise ValueError('SPOKEN_LANGUAGE_REQUIRED')
    return value


def segment_sound_context(project, batch, segment):
    if 'construction_contract' not in batch:
        return None
    if batch['construction_contract'] not in CONSTRUCTION_CONTRACTS:
        raise ValueError('CONSTRUCTION_CONTRACT_INVALID')
    notes = segment.get('sound')
    if not isinstance(notes, str):
        raise ValueError('SOUNDSCAPE_TEXT_REQUIRED')
    shots = segment.get('shots', [])
    speaking = any(shot.get('speech') for shot in shots)
    graphics = [n for n, shot in enumerate(shots, 1)
                if shot.get('environment', {}).get('kind') == 'source_graphic']
    if any(shots[n-1].get('speech') or shots[n-1].get('sfx') != '无' for n in graphics):
        raise ValueError('SOURCE_GRAPHIC_MUST_BE_SILENT')
    return {'construction_contract': batch['construction_contract'], 'soundscape': notes,
            'language': spoken_language(project) if speaking else None,
            'has_speech': speaking, 'graphic_shots': graphics}


def segment_sound(project, batch, segment, *, generation=False):
    context = segment_sound_context(project, batch, segment)
    if context is None:
        return segment['sound']
    if segment.get('shots') and len(context['graphic_shots']) == len(segment['shots']):
        return '无声'
    speaking = context['has_speech']
    if generation and dialogue_only(project):
        units = {unit['id']: unit for unit in batch['story_units']}
        speaking = any(generation_speech(project, units, shot) for shot in segment.get('shots', []))
    prefix = ('语言与声线仅用于实际发声声片：' + context['language'] +
              '；各声主保持其已定义或参考的音色与年龄感；跨镜、引述或叙述他人时，继续使用本声主的原声线。') if speaking else ''
    return '；'.join(value for value in (prefix, context['soundscape']) if value) or '自然声音按本镜画面与音效执行。'


def production_language(project):
    """Explicit current-project selection; old projects keep the Spanish contract."""
    language = project.get('production_language', 'es')
    if not isinstance(language, str) or not re.fullmatch(r'[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*', language):
        raise ValueError('PRODUCTION_LANGUAGE_REQUIRED_EXPLICIT_TAG')
    return language

def validate_unit_language(unit, language):
    """Guard only normalized source units used by the current preview/read scope."""
    if (language != 'es' or 'production_language' in unit) and unit.get('production_language') != language:
        raise ValueError('UNIT_PRODUCTION_LANGUAGE_MISSING_OR_CONFLICT:' + str(unit.get('id', '')))
    others = {'es', 'en'} - {language}
    if any(key == other or key.endswith('_' + other) for key in unit for other in others):
        raise ValueError('UNIT_PRODUCTION_LANGUAGE_FIELDS_CONFLICT:' + str(unit.get('id', '')))


def hashed(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

def same_sha(left,right):
    return (isinstance(left,str) and isinstance(right,str) and re.fullmatch(r'[a-fA-F0-9]{64}',left) is not None
            and re.fullmatch(r'[a-fA-F0-9]{64}',right) is not None and left.lower()==right.lower())

def image_rows(resources):
    return [x for x in resources.get('items', []) + resources.get('pending_images', [])
            if isinstance(x, dict) and x.get('kind') in VISUAL_KINDS
            and x.get('selection') not in ('retained','rejected','hold','HOLD')]


def controller_image_requirements(project, resources):
    """Read the bound asset plan; never infer a controller role from a name."""
    ref = project.get('sources', {}).get('asset_plan')
    if ref is None:
        return {}
    novel = project.get('novel_source', {}).get('protocol') == 'prompt-novel-source/1'
    if (not isinstance(ref, dict) or not isinstance(ref.get('path'), str)
            or not re.fullmatch(r'[a-fA-F0-9]{64}', str(ref.get('sha256', '')))):
        raise ValueError('CONTROLLER_ASSET_PLAN_REFERENCE_INVALID')
    if project.get('workflow_intake'):
        if not project.get('_path'):
            raise ValueError('CONTROLLER_ASSET_PLAN_ROOT_REQUIRED')
        import workflow_intake
        root = Path(project['_path']).resolve().parent
        record = workflow_intake.load_intake(project, root)
        workflow_intake.validate_intake(record, expected_project_id=project.get('project_id'))
        kind=record.get('source_kind')
        if kind=='novel' and not novel:
            raise ValueError('CONTROLLER_ASSET_PLAN_REFERENCE_INVALID')
        if kind not in ('novel','script','video','existing'):
            raise ValueError('CONTROLLER_ASSET_PLAN_REFERENCE_INVALID')
        if kind == 'existing':
            if set(record.get('goals', [])) != {'prompts', 'assets'}:
                raise ValueError('CONTROLLER_ASSET_PLAN_REFERENCE_INVALID')
            workflow_intake.require_action(project, root, 'prompt')
            workflow_intake.require_action(project, root, 'asset_plan')
            scope = workflow_intake.production_episodes(record)
            targets = project.get('target_episodes')
            if not scope or not targets or not workflow_intake.episode_scope(targets) <= workflow_intake.episode_scope(scope):
                raise ValueError('CONTROLLER_ASSET_PLAN_SCOPE_MISMATCH')
        novel=kind=='novel'
    elif not novel:
        raise ValueError('CONTROLLER_ASSET_PLAN_REFERENCE_INVALID')
    path = Path(ref['path'])
    if not path.is_absolute():
        if not project.get('_path'):
            raise ValueError('CONTROLLER_ASSET_PLAN_ROOT_REQUIRED')
        path = Path(project['_path']).parent / path
    path = path.resolve()
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest().lower() != ref['sha256'].lower():
        raise ValueError('CONTROLLER_ASSET_PLAN_CHANGED')
    plan = json.loads(path.read_text(encoding='utf-8-sig'))
    settings = plan.get('settings', {})
    if (plan.get('protocol') != 'drama-flow/1' or plan.get('project_id') != project.get('project_id')
            or (novel and settings.get('novel_direct_profile') != '1') or settings.get('image_code_schema') != 'compact/1'
            or project.get('visual_code_scheme') != 'compact/1'):
        raise ValueError('CONTROLLER_ASSET_PLAN_IDENTITY_INVALID')
    script_sha = project.get('sources', {}).get('script', {}).get('sha256')
    if not script_sha or not any(isinstance(s, dict) and s.get('sha256') == script_sha for s in plan.get('sources', [])):
        raise ValueError('CONTROLLER_ASSET_PLAN_SCRIPT_MISMATCH')
    if not novel:
        script_ref = project['sources']['script']
        script = workflow_intake.file_ref(script_ref, root)
        workflow_intake.validate_intake(record, expected_project_id=project.get('project_id'), expected_source=script)
        if (hashlib.sha256(script.read_bytes()).hexdigest().lower() != script_sha.lower()
                or not any(isinstance(s,dict) and s.get('kind')=='document' and s.get('path')
                           and s.get('sha256')==script_sha and (Path(s['path']) if Path(s['path']).is_absolute() else path.parent/Path(s['path'])).resolve()==script
                           for s in plan.get('sources',[]))):
            raise ValueError('CONTROLLER_ASSET_PLAN_SCRIPT_MISMATCH')
    rr = plan.get('resources')
    if not isinstance(rr, dict) or not isinstance(rr.get('path'), str) or not re.fullmatch(r'[a-fA-F0-9]{64}', str(rr.get('sha256', ''))):
        raise ValueError('CONTROLLER_ASSET_PLAN_RESOURCES_REQUIRED')
    resource_path = Path(rr['path'])
    resource_path = (resource_path if resource_path.is_absolute() else path.parent / resource_path).resolve()
    if not resource_path.is_file() or hashlib.sha256(resource_path.read_bytes()).hexdigest().lower() != rr['sha256'].lower():
        raise ValueError('CONTROLLER_ASSET_PLAN_RESOURCES_CHANGED')
    asset = json.loads(resource_path.read_text(encoding='utf-8-sig'))
    if asset.get('protocol') != 'drama-flow/1' or asset.get('project_id') != project.get('project_id') or not isinstance(asset.get('requirements'), list):
        raise ValueError('CONTROLLER_ASSET_PLAN_RESOURCES_INVALID')
    image_items = image_rows(resources)
    by_id = {x.get('id'): x for x in image_items}
    if len(by_id) != len(image_items):
        raise ValueError('CONTROLLER_IMAGE_DUPLICATE')
    bindings = resources.get('code_design', {}).get('bindings', [])
    if not isinstance(bindings, list):
        raise ValueError('CONTROLLER_CODE_BINDINGS_INVALID')
    by_binding = {x.get('resource_id'): x for x in bindings if isinstance(x, dict)}
    if len(by_binding) != len(bindings):
        raise ValueError('CONTROLLER_CODE_BINDINGS_INVALID')
    result = {}
    for req in asset['requirements']:
        if not isinstance(req, dict):
            raise ValueError('CONTROLLER_REQUIREMENT_INVALID')
        if not novel and req.get('kind') == 'character' and req.get('role_tier','other') not in ('lead','major_supporting','other'):
            raise ValueError('CONTROLLER_REQUIREMENT_INVALID')
        if req.get('kind') != 'character' or req.get('role_tier') not in ('lead', 'major_supporting') or req.get('disposition') == 'describe':
            continue
        rid = req.get('prompt_resource_id')
        item = by_id.get(rid)
        if (not isinstance(rid, str) or not rid or rid in result or req.get('producer') not in (('user',) if novel or settings.get('novel_direct_profile')=='1' else ('user','system'))
                or req.get('disposition') not in ('reuse', 'generate', 'variant', 'pending')
                or not item or item.get('kind') != 'character'
                or any(not req.get(k) or req.get(k) != item.get(k) for k in ('entity_id', 'state_id'))
                or not re.fullmatch(r'C[1-9][0-9]*', str(req.get('formal_prompt_code', '')))
                or req['formal_prompt_code'] != item.get('code')):
            raise ValueError('CONTROLLER_IMAGE_REQUIREMENT_MISMATCH:' + str(rid))
        if not novel:
            scope=req.get('episodes')
            short=item.get('short_name') or item.get('name')
            extension=item.get('planned_extension') or Path(item.get('proposed_filename') or (item.get('file') or {}).get('path') or '').suffix.lower()
            if (not isinstance(scope,list) or not scope or not workflow_intake.episode_scope(scope)<=workflow_intake.episode_scope(project.get('target_episodes',[]))
                    or req.get('short_name')!=short or req.get('planned_version')!=item.get('version')
                    or req.get('planned_extension')!=extension):
                raise ValueError('CONTROLLER_IMAGE_REQUIREMENT_MISMATCH:' + str(rid))
            filename=req['formal_prompt_code']+'_'+req['short_name']+'_'+req['planned_version']+req['planned_extension']
            if item.get('proposed_filename') and item['proposed_filename']!=filename:
                raise ValueError('CONTROLLER_IMAGE_REQUIREMENT_MISMATCH:' + str(rid))
        if bindings:
            b = by_binding.get(rid)
            if not b or any(b.get(k) != item.get(k) for k in ('entity_id', 'state_id', 'kind', 'code')):
                raise ValueError('CONTROLLER_IMAGE_BINDING_MISMATCH:' + str(rid))
            if not novel and (b.get('version')!=req['planned_version'] or b.get('planned_filename')!=filename):
                raise ValueError('CONTROLLER_IMAGE_BINDING_MISMATCH:' + str(rid))
        result[rid] = req
    return result

def effective_items(resources):
    """Overlay a designed code only on uncoded local copies, never imported facts."""
    codes = {x.get('resource_id'): x.get('code') for x in resources.get('code_design', {}).get('bindings', []) if isinstance(x, dict)}
    return [dict(x, code=x.get('code') or codes.get(x.get('id'))) for x in resources.get('items', [])]


def planning_items(resources):
    """Share valid missing-image identities without inventing files or adoption."""
    items = {r['id']: r for r in effective_items(resources)
             if isinstance(r, dict) and isinstance(r.get('id'), str) and r['id'].strip()}
    codes = {r.get('code') for r in items.values()
             if isinstance(r.get('code'), str) and r.get('selection') not in ('retained', 'rejected', 'hold', 'HOLD')}
    problems = []
    pending = resources.get('pending_images', [])
    if not isinstance(pending, list):
        return items, [('PENDING_IMAGE_ID_OR_CODE_INVALID', 'pending_images')]
    for row in pending:
        if not isinstance(row, dict):
            problems.append(('PENDING_IMAGE_ID_OR_CODE_INVALID', str(row)))
            continue
        rid, code, kind = (row.get(k) for k in ('id', 'code', 'kind'))
        if (not isinstance(rid, str) or not rid.strip() or rid in items
                or not isinstance(code, str) or code in codes
                or not isinstance(kind, str) or kind not in VISUAL_KINDS):
            problems.append(('PENDING_IMAGE_ID_OR_CODE_INVALID', str(rid)))
            continue
        prefix = VISUAL_KINDS[kind][0]
        compact=COMPACT_VISUAL_KINDS[kind][0]
        if not re.fullmatch('(?:'+prefix+'|'+compact+r')[1-9]\d*', code) or row.get('file') is not None:
            problems.append(('PENDING_IMAGE_HAS_FAKE_MEDIA_OR_CODE', rid))
            continue
        items[rid] = dict(row, file=None, selection='pending')
        codes.add(code)
    return items, problems

IMAGE_CANDIDATE_SUFFIXES = {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp', '.tif', '.tiff', '.avif', '.heic'}
NON_IMAGE_MEDIA_SUFFIXES = {'.wav', '.mp3', '.m4a', '.aac', '.flac', '.ogg', '.opus', '.mp4', '.mov', '.mkv', '.avi'}
NON_IMAGE_DOCUMENT_SUFFIXES = {'.md', '.txt', '.json', '.yaml', '.yml', '.toml', '.ini', '.csv', '.tsv',
                               '.doc', '.docx', '.wps', '.xls', '.xlsx', '.ppt', '.pptx'}


def image_stream_sha256(image_file):
    digest = hashlib.sha256()
    for chunk in iter(lambda: image_file.read(1024 * 1024), b''):
        digest.update(chunk)
    return digest.hexdigest()


def validate_unassigned_images(rows):
    """An unassigned file is a candidate, never an entity, code or adoption."""
    if not isinstance(rows, list):
        raise ValueError('UNASSIGNED_IMAGES_MUST_BE_LIST')
    allowed = {'file', 'filename', 'group', 'basis', 'status', 'selection', 'entity_id', 'resource_id', 'code'}
    for row in rows:
        if not isinstance(row, dict) or set(row) - allowed:
            raise ValueError('UNASSIGNED_IMAGE_INVALID_ROW')
        if any(row.get(k) is not None for k in ('entity_id', 'resource_id', 'code')):
            raise ValueError('UNASSIGNED_IMAGE_HAS_IDENTITY_OR_CODE')
        if row.get('status', 'unassigned') != 'unassigned' or row.get('selection', 'candidate') != 'candidate':
            raise ValueError('UNASSIGNED_IMAGE_HAS_ADOPTION')
        ref = row.get('file')
        if (not isinstance(ref, dict) or set(ref) != {'path', 'sha256'}
                or not isinstance(ref.get('path'), str) or not ref['path'].strip()
                or Path(ref['path']).suffix.lower() not in IMAGE_CANDIDATE_SUFFIXES
                or not isinstance(ref.get('sha256'), str) or re.fullmatch(r'[a-fA-F0-9]{64}', ref['sha256']) is None):
            raise ValueError('UNASSIGNED_IMAGE_FILE_INVALID')
        for key in ('filename', 'group', 'basis'):
            if key in row and not isinstance(row[key], str):
                raise ValueError('UNASSIGNED_IMAGE_METADATA_INVALID')
        if row.get('filename') and row['filename'] != Path(ref['path']).name:
            raise ValueError('UNASSIGNED_IMAGE_FILENAME_MISMATCH')


def validate_image_inputs(rows):
    if not isinstance(rows, list):
        raise ValueError('IMAGE_INPUTS_MUST_BE_LIST')
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {'kind', 'path'} or row.get('kind') != 'directory'
                or not isinstance(row.get('path'), str) or not row['path'].strip()
                or Path(row['path']).suffix.lower() in NON_IMAGE_MEDIA_SUFFIXES):
            raise ValueError('IMAGE_INPUT_DIRECTORY_INVALID')


def image_input_snapshot(resources, root=None):
    """Inspect only declared image roots; filenames do not supply identities."""
    upstream = resources.get('upstream', {})
    if not isinstance(upstream, dict) or 'image_inputs' not in upstream:
        return None
    inputs = upstream['image_inputs']
    validate_image_inputs(inputs)
    scopes, images, seen = [], [], set()
    for spec in inputs:
        scope = {'path': spec['path'], 'state': 'not_checked', 'image_count': None}
        scopes.append(scope)
        if root is None:
            continue
        base = Path(spec['path'])
        base = base if base.is_absolute() else Path(root) / base
        try:
            base = base.resolve()
            if not base.exists():
                scope.update(state='missing', image_count=0)
                continue
            if not base.is_dir():
                scope.update(state='not_directory', image_count=0)
                continue
            scope.update(state='complete', image_count=0)
            todo = [base]
            while todo:
                directory = todo.pop()
                try:
                    directory.resolve().relative_to(base)
                    if directory != base and (directory.is_symlink() or
                            getattr(os.stat(directory, follow_symlinks=False), 'st_file_attributes', 0)
                            & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)):
                        scope['state'] = 'partial'
                        continue
                    with os.scandir(directory) as iterator:
                        entries = sorted(iterator, key=lambda x: (x.name.casefold(), x.name))
                except (OSError, ValueError):
                    scope['state'] = 'partial'
                    continue
                for entry in entries:
                    suffix = Path(entry.name).suffix.lower()
                    path = Path(entry.path)
                    try:
                        if suffix in NON_IMAGE_MEDIA_SUFFIXES and not entry.is_dir(follow_symlinks=False):
                            continue
                        info = entry.stat(follow_symlinks=False)
                        if (entry.is_symlink() or getattr(info, 'st_file_attributes', 0)
                                & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)):
                            scope['state'] = 'partial'
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            todo.append(path)
                            continue
                        if suffix in NON_IMAGE_MEDIA_SUFFIXES:
                            continue
                        if suffix not in IMAGE_CANDIDATE_SUFFIXES:
                            if suffix not in NON_IMAGE_DOCUMENT_SUFFIXES:
                                scope['state'] = 'partial'
                                scope.setdefault('uninspected_files', []).append({
                                    'path': path.relative_to(base).as_posix(),
                                    'bytes': info.st_size, 'mtime_ns': info.st_mtime_ns})
                            continue
                        if not entry.is_file(follow_symlinks=False):
                            scope['state'] = 'partial'
                            continue
                        resolved = path.resolve()
                        resolved.relative_to(base)
                        with resolved.open('rb') as image_file:
                            before = os.fstat(image_file.fileno())
                            digest = image_stream_sha256(image_file)
                            after = os.fstat(image_file.fileno())
                        state = 'present' if (before.st_size, before.st_mtime_ns) == (after.st_size, after.st_mtime_ns) else 'changed_during_read'
                        if state != 'present':
                            scope['state'] = 'partial'
                        scope['image_count'] += 1
                        key = os.path.normcase(str(resolved))
                        if key in seen:
                            continue
                        seen.add(key)
                        try:
                            display_path = Path(os.path.relpath(resolved, Path(root).resolve())).as_posix()
                        except ValueError:
                            display_path = str(resolved)
                        images.append({'origin': 'unassigned', 'resource_id': None, 'entity_id': None,
                            'state_id': None, 'kind': None, 'code': None, 'selection': 'candidate',
                            'filename': resolved.name, 'group': path.parent.name,
                            'file': {'path': display_path, 'sha256': digest}, 'file_state': state,
                            'actual_sha256': digest,
                            'project_identity': upstream.get('image_inputs_project_identity', 'unknown')})
                    except (OSError, ValueError):
                        scope['state'] = 'partial'
        except OSError:
            scope.update(state='unreadable', image_count=0)
    return {'scopes': scopes, 'images': images}


def unassigned_image_inventory(resources, root=None):
    upstream = resources.get('upstream', {})
    if not isinstance(upstream, dict) or 'unassigned_images' not in upstream:
        return []
    rows = upstream['unassigned_images']
    validate_unassigned_images(rows)
    result = []
    for row in rows:
        ref = copy.deepcopy(row['file'])
        state, actual = 'not_checked', None
        if root is not None:
            path = Path(ref['path'])
            path = path if path.is_absolute() else Path(root) / path
            try:
                resolved = path.resolve()
                if resolved.suffix.lower() not in IMAGE_CANDIDATE_SUFFIXES:
                    state = 'unsupported'
                elif not resolved.is_file():
                    state = 'missing'
                else:
                    with resolved.open('rb') as image_file:
                        before = os.fstat(image_file.fileno())
                        actual = image_stream_sha256(image_file)
                        after = os.fstat(image_file.fileno())
                    state = ('changed_during_read' if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns)
                             else 'present' if same_sha(actual, ref['sha256']) else 'changed')
            except OSError:
                state = 'unreadable'
        result.append({'origin': 'unassigned', 'resource_id': None, 'entity_id': None,
                       'state_id': None, 'kind': None, 'code': None, 'selection': 'candidate',
                       'filename': Path(ref['path']).name, 'group': row.get('group'),
                       'file': ref, 'file_state': state, 'actual_sha256': actual,
                       'project_identity': upstream.get('unassigned_project_identity', 'unknown')})
    return result


def image_inventory(resources, root=None, *, input_snapshot=None, unassigned_snapshot=None):
    """Registered images and explicitly supplied, still-unassigned image candidates."""
    result = []
    current = dict(resources, items=effective_items(resources))
    for row in image_rows(current):
        ref = row.get('file')
        state, filename = 'missing', None
        if isinstance(ref, dict) and ref.get('path'):
            path = Path(ref['path'])
            filename, state = path.name, 'not_checked'
            if root is not None:
                path = path if path.is_absolute() else Path(root) / path
                try:
                    state = 'present' if path.is_file() else 'missing'
                except OSError:
                    state = 'unreadable'
        result.append({key: row.get(key) for key in ('code', 'kind', 'entity_id', 'state_id', 'name')}
                      | {'resource_id': row.get('id'), 'file_state': state, 'filename': filename})
    unassigned = (unassigned_image_inventory(resources, root) if unassigned_snapshot is None
                  else copy.deepcopy(unassigned_snapshot))
    if input_snapshot is None:
        input_snapshot = image_input_snapshot(resources, root)
    if input_snapshot is not None:
        known = set()
        for item in image_rows(current) + unassigned:
            ref = item.get('file')
            if isinstance(ref, dict) and ref.get('path'):
                path = Path(ref['path'])
                path = path if path.is_absolute() or root is None else Path(root) / path
                known.add(os.path.normcase(str(path.resolve())))
        for row in input_snapshot['images']:
            path = Path(row['file']['path'])
            path = path if path.is_absolute() or root is None else Path(root) / path
            key = os.path.normcase(str(path.resolve()))
            if key not in known:
                unassigned.append(row)
                known.add(key)
    return result + unassigned


def next_visual_code(project, resources, kind, occupied=()):
    prefix,start=visual_kinds(project)[kind]
    design=resources.get('code_design',{})
    values=set(occupied)
    values.update(x.get('code') for x in resources.get('items',[])+resources.get('pending_images',[]) if isinstance(x,dict))
    values.update(x.get('code') for x in design.get('bindings',[]) if isinstance(x,dict))
    values.update(design.get('retired_codes',[]))
    if project.get('visual_code_scheme')=='compact/1':
        nums=[int(m.group(1)) for value in values if isinstance(value,str) for m in [re.fullmatch(re.escape(prefix)+r'([1-9][0-9]*)',value)] if m]
        return prefix+str(max(nums,default=0)+1)
    while prefix+str(start) in values: start+=1
    return prefix+str(start)

def compact_retired_codes(resources):
    design=resources.get('code_design',{})
    retired=design.get('retired_codes',[])
    if not isinstance(retired,list) or len(retired)!=len(set(retired)) or any(not isinstance(x,str) or not re.fullmatch(r'[CGSPA][1-9][0-9]*',x) for x in retired):
        raise ValueError('IMAGE_RETIRED_CODES_INVALID')
    rows=image_rows(resources);active={x.get('id'):x for x in rows}
    for old in design.get('bindings',[]):
        if not isinstance(old,dict): raise ValueError('IMAGE_CODE_BINDING_INVALID')
        rid,code=old.get('resource_id'),old.get('code')
        if rid not in active and isinstance(code,str) and re.fullmatch(r'[CGSPA][1-9][0-9]*',code): retired=retired+[code] if code not in retired else retired
        elif rid in active and active[rid].get('code') and active[rid]['code']!=code: raise ValueError('IMAGE_CODE_REASSIGN_FORBIDDEN')
    if any(x.get('code') in retired for x in rows): raise ValueError('IMAGE_RETIRED_CODE_REUSED')
    return sorted(retired)

def code_subject(project, resources, root):
    source = {}
    for key in ('script', 'names', 'assets', 'decision'):
        ref = project.get('sources', {}).get(key, {})
        p = Path(ref.get('path', ''))
        p = p if p.is_absolute() else Path(root)/p
        source[key] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
    rows = []
    for item in image_rows(resources):
        row = {k:item.get(k) for k in ('id','entity_id','state_id','version','kind','code','selection','file')}
        if project.get('visual_code_scheme')=='compact/1':
            row.update({k:item.get(k) for k in ('name','short_name','proposed_filename','planned_extension')})
        f = item.get('file')
        if isinstance(f,dict) and f.get('path'):
            p=Path(f['path']);p=p if p.is_absolute() else Path(root)/p
            row['actual_sha256']=hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
        rows.append(row)
    body={'sources':source,'rows':rows}
    if project.get('visual_code_scheme'): body['visual_code_scheme']=project['visual_code_scheme']
    if project.get('visual_code_scheme')=='compact/1': body['retired_codes']=resources.get('code_design',{}).get('retired_codes',[])
    return hashed(body)

def code_template(project, resources, root):
    occupied = {x.get('code') for x in resources.get('items', []) + resources.get('pending_images', [])}
    previous = {x.get('resource_id'):x.get('code') for x in resources.get('code_design',{}).get('bindings',[]) if isinstance(x,dict)}
    retired=compact_retired_codes(resources) if project.get('visual_code_scheme')=='compact/1' else None
    bindings=[]
    for item in image_rows(resources):
        prefix,n=visual_kinds(project)[item['kind']]
        code=item.get('code') or previous.get(item.get('id'))
        if not code:
            code=next_visual_code(project,resources,item['kind'],occupied)
        occupied.add(code)
        binding={'resource_id':item.get('id'),'entity_id':item.get('entity_id'),
          'state_id':item.get('state_id'),'version':item.get('version'),'kind':item.get('kind'),
          'code':code,'file':copy.deepcopy(item.get('file')),'selection':item.get('selection'),
          'origin':'existing' if item.get('code') else 'proposed'}
        if project.get('visual_code_scheme') == 'compact/1':
            names_ref=project.get('sources',{}).get('names',{})
            names_path=Path(root)/names_ref.get('path','')
            names=json.loads(names_path.read_text(encoding='utf-8-sig'))
            short=item.get('short_name') or item.get('name')
            ext=item.get('planned_extension') or Path(item.get('proposed_filename') or (item.get('file') or {}).get('path') or '').suffix.lower() or '.png'
            binding['planned_filename']=image_naming.planned_filename({'formal_prompt_code':code,'kind':item['kind'],
                'short_name':short,'adopted_character_name':reference_text.production_name(names.get(item.get('entity_id'),{}),production_language(project)),
                'planned_version':item.get('version') or 'v01','planned_extension':ext})
            if item.get('proposed_filename') and item['proposed_filename'] != binding['planned_filename']:
                raise ValueError('IMAGE_PLANNED_FILENAME_CONFLICT')
        bindings.append(binding)
    projected=copy.deepcopy(resources)
    if retired is not None: projected.setdefault('code_design',{})['retired_codes']=retired
    result={'status':'pending','reviewer':'','basis':'','subject_sha256':code_subject(project,projected,root),'bindings':bindings}
    if retired is not None: result['retired_codes']=retired
    return result

def validate_codes(project, resources, root, err):
    plan=resources.get('code_design',{})
    if (not image_rows(resources) and isinstance(plan, dict)
            and isinstance(plan.get('bindings', []), list) and not plan.get('bindings', [])):
        return  # No current image-to-code mapping exists; do not approve an empty table.
    if (not isinstance(plan,dict) or plan.get('status')!='reviewed' or not plan.get('reviewer') or not plan.get('basis')):
        err('IMAGE_CODE_DESIGN_REQUIRED');return
    if not same_sha(plan.get('subject_sha256'),code_subject(project,resources,root)):err('IMAGE_CODE_DESIGN_STALE')
    actual=plan.get('bindings',[])
    if not isinstance(actual,list):err('IMAGE_CODE_BINDINGS_CHANGED_OR_INCOMPLETE');return
    expected=code_template(project,resources,root)['bindings']
    if actual!=expected:err('IMAGE_CODE_BINDINGS_CHANGED_OR_INCOMPLETE')
    seen={}
    for row in actual if isinstance(actual,list) else []:
        if not isinstance(row,dict):err('IMAGE_CODE_BINDING_INVALID');continue
        code=row.get('code','');prefix,_=visual_kinds(project).get(row.get('kind'),('',0))
        if not prefix or not re.fullmatch(prefix+r'[1-9]\d*',str(code)):err('IMAGE_CODE_BINDING_INVALID',str(row.get('resource_id')))
        if code in seen:err('IMAGE_CODE_BINDING_COLLISION',str(row.get('resource_id')))
        seen[code]=row

def shot_context_ids(shot):
    return list(dict.fromkeys(shot.get('resource_ids',[])+shot.get('context_resource_ids',[])))

def segment_resource_ids(seg):
    return list(dict.fromkeys(seg.get('context_resource_ids',[])+[r for sh in seg.get('shots',[]) for r in shot_context_ids(sh)]))

def actual_appearances(batch):
    units={u['id']:u for u in batch.get('story_units',[])}
    result={}
    for seg in batch.get('segments',[]):
        for sh in seg.get('shots',[]):
            people=list(dict.fromkeys(sh.get('visible_ids',[])+sh.get('visibility',{}).get('offscreen_ids',[])+
                [identity for sp in sh.get('speech',[]) for identity in speaker_ids(units.get(sp.get('unit_id'),{}))]))
            for identity in people:
                if identity in (None,''):continue
                result.setdefault(identity,[])
                if seg['id'] not in result[identity]:result[identity].append(seg['id'])
    return result

def appearance_subject(project, batch):
    subject={'script':project.get('sources',{}).get('script'),'names':project.get('sources',{}).get('names'),
             'scope':project.get('target_episodes'),'appearances':coarse_appearances(batch)}
    if batch.get('coarse_segments'):
        subject['coarse_scope']=[(r['id'], coarse_episode(r)) for r in batch['coarse_segments']]
    return hashed(subject)


def coarse_episode(row):
    match=re.fullmatch(r'EP(\d+)_[A-Z]+', str(row.get('id','')))
    declared=row.get('episode')
    if declared is not None:
        if isinstance(declared,bool) or not str(declared).isdigit():raise ValueError('COARSE_EPISODE_INVALID')
        episode=str(declared).zfill(2)
        if match and match[1].zfill(2)!=episode:raise ValueError('COARSE_EPISODE_CONFLICT')
        return episode
    return match[1].zfill(2) if match else None

def coarse_appearances(batch):
    rows=batch.get('coarse_segments')
    if rows is None:return actual_appearances(batch)
    if not isinstance(rows,list):raise ValueError('COARSE_SEGMENTS_INVALID')
    result={};seen=set()
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get('id'),str) or row['id'] in seen or not isinstance(row.get('people'),list) or any(not isinstance(x,str) or not x for x in row['people']) or len(row['people'])!=len(set(row['people'])):
            raise ValueError('COARSE_SEGMENTS_INVALID')
        seen.add(row['id'])
        for person in row['people']:result.setdefault(person,[]).append(row['id'])
    return result

def coarse_speaker_findings(batch):
    """Explicit source owners only; not silent-person inference or proof of reading."""
    rows = batch.get('coarse_segments')
    if rows is None or rows == []:
        return []  # Legacy final checks may use actual fine-shot appearances only.
    try:
        coarse_appearances(batch)
        planned = {(coarse_episode(row), identity) for row in rows for identity in row['people']}
    except (ValueError, KeyError, TypeError) as exc:
        return [('APPEARANCE_COARSE_SEGMENTS_INVALID', str(exc))]
    missing = {}
    for unit in batch.get('story_units', []):
        if unit.get('type') not in ('dialogue', 'offscreen', 'vo', 'os'):
            continue
        for identity in speaker_ids(unit):
            if not isinstance(identity, str) or not identity:
                continue
            key = (str(unit['episode']).zfill(2), identity)
            if key not in planned:
                anchors = missing.setdefault(key, [])
                if unit.get('id') and unit['id'] not in anchors:
                    anchors.append(unit['id'])
    return [('APPEARANCE_SOURCE_SPEAKER_MISSING', episode, identity, ','.join(anchors))
            for (episode, identity), anchors in sorted(missing.items())]


def appearance_template(project, batch):
    return {'status':'pending','reviewer':'','basis':'','coverage':'unresolved',
       'subject_sha256':appearance_subject(project,batch),
       'entities':[{'entity_id':i,'segments':ss,'basis':''} for i,ss in coarse_appearances(batch).items()]}

def appearance_map(batch):
    return {x.get('entity_id'):x for x in batch.get('appearances',{}).get('entities',[]) if isinstance(x,dict)}

def appearance_classification(batch):
    """Bind classification, not review prose; malformed rows remain visible to readiness."""
    ledger = batch.get('appearances')
    if not isinstance(ledger, dict):
        return ledger
    rows = ledger.get('entities')
    if (isinstance(rows, list) and all(isinstance(row, dict)
            and isinstance(row.get('entity_id'), str) and isinstance(row.get('segments'), list)
            and all(isinstance(sid, str) for sid in row['segments']) for row in rows)):
        rows = sorted([{'entity_id': row['entity_id'], 'segments': sorted(row['segments'])}
                       for row in rows], key=lambda row: (row['entity_id'], row['segments']))
    return {'coverage': ledger.get('coverage'), 'entities': copy.deepcopy(rows)}


def appearance_classification_readiness(project, batch, names):
    """Input classification facts only; resource requests cannot change their meaning."""
    problems = []
    err = lambda *args: problems.append(args)
    rows = batch.get('coarse_segments')
    if not isinstance(rows, list) or not rows:
        return [('APPEARANCE_COARSE_SEGMENTS_REQUIRED',)]
    try:
        expected = coarse_appearances(batch)
        episodes = {str(unit['episode']).zfill(2) for unit in batch['story_units']}
        coarse_episodes = [coarse_episode(row) for row in rows]
    except (ValueError, KeyError, TypeError) as exc:
        return [('APPEARANCE_COARSE_SEGMENTS_INVALID', str(exc))]
    if any(episode is None or episode not in episodes for episode in coarse_episodes):
        err('APPEARANCE_SEGMENT_OUTSIDE_SOURCE')
    if episodes - set(coarse_episodes):
        err('APPEARANCE_SOURCE_EPISODES_MISSING', ','.join(sorted(episodes - set(coarse_episodes))))
    problems.extend(coarse_speaker_findings(batch))
    ledger = batch.get('appearances')
    if (not isinstance(ledger, dict) or ledger.get('status') != 'reviewed'
            or not isinstance(ledger.get('reviewer'), str) or not ledger['reviewer'].strip()
            or generic_review_reason(ledger.get('basis'))):
        return problems + [('APPEARANCE_LEDGER_REQUIRED',)]
    if ledger.get('coverage') != 'full_adopted_script':
        err('APPEARANCE_COVERAGE_PENDING')
    if not same_sha(ledger.get('subject_sha256'), appearance_subject(project, batch)):
        err('APPEARANCE_LEDGER_STALE')
    entities = ledger.get('entities')
    actual = {}
    if not isinstance(entities, list):
        return problems + [('APPEARANCE_LEDGER_INCOMPLETE',)]
    for row in entities:
        if not isinstance(row, dict):
            err('APPEARANCE_ROW_INVALID'); continue
        identity, segments = row.get('entity_id'), row.get('segments')
        if (not isinstance(identity, str) or identity not in names or identity in actual
                or not isinstance(segments, list) or not segments
                or any(not isinstance(sid, str) or not sid for sid in segments)
                or len(segments) != len(set(segments))
                or generic_review_reason(row.get('basis'))):
            err('APPEARANCE_ROW_INVALID', str(identity)); continue
        actual[identity] = set(segments)
    if actual != {identity: set(segments) for identity, segments in expected.items()}:
        err('APPEARANCE_LEDGER_INCOMPLETE')
    return problems


def appearance_readiness(project, resources, batch, names):
    """Official input inventory and single-person requests, without media adoption."""
    problems = appearance_classification_readiness(project, batch, names)
    if problems:
        return problems
    # pending_images is the task-local request list; imported images remain items.
    required = controller_image_requirements(project, resources)
    for item in resources.get('pending_images', []):
        if (isinstance(item, dict) and item.get('kind') in ('character', 'animal')
                and item.get('id') not in required and single_segment(item.get('entity_id'), batch, names)):
            problems.append(('SINGLE_SEGMENT_MUST_NOT_REQUEST_IMAGE', str(item.get('entity_id'))))
    return problems


def single_segment(identity, batch, names):
    row=appearance_map(batch).get(identity,{})
    return (batch.get('appearances',{}).get('coverage')=='full_adopted_script'
            and len(row.get('segments',[]))==1 and names.get(identity,{}).get('role')!='series_narrator')


def person_image_bound(identity, resource_ids, items):
    """Visible identity binding only; pending media is enough for text design."""
    return any(item.get('entity_id') == identity and item.get('kind') in ('character', 'animal')
               and item.get('id') in resource_ids for item in items)


def actual_repeated_visible_bindings(batch, items):
    """Actual partition, not a trusted coarse single-person classification."""
    appearances = actual_appearances(batch)
    return [('RECURRING_VISIBLE_PERSON_REQUIRES_IMAGE_OR_PENDING_BINDING',
             seg['id'] + '/shot%02d' % index, identity)
            for seg in batch.get('segments', [])
            for index, shot in enumerate(seg.get('shots', []), 1)
            for identity in shot.get('visible_ids', [])
            if len(appearances.get(identity, [])) > 1
            and not person_image_bound(identity, shot.get('resource_ids', []), items)]


def single_voice_findings(route, batch, names):
    if not single_segment(route.get('entity_id'), batch, names):
        return []
    errors = []
    if route.get('state') != 'described' or route.get('code') is not None or route.get('resource_id') is not None:
        errors.append('SINGLE_SEGMENT_VOICE_DESCRIPTION_ONLY')
    design = route.get('design', {})
    if design and (not isinstance(design, dict) or design.get('mode') != 'description_only'
              or design.get('sample_lines') or 'target_seconds' in design
              or any(key in design for key in ('video', 'sample_video', 'narration_sample'))):
        errors.append('SINGLE_SEGMENT_VOICE_MUST_NOT_REQUEST_SAMPLE')
    return errors

def validate_appearances(project, resources, batch, names, stage, err, warn):
    if stage=='plan' and not batch.get('segments'):return
    coarse_problems=coarse_speaker_findings(batch)
    for problem in coarse_problems:
        err(problem[0], '/'.join(str(value) for value in problem[1:3]),
            '; '.join(str(value) for value in problem[3:]))
    if any(problem[0]=='APPEARANCE_COARSE_SEGMENTS_INVALID' for problem in coarse_problems):return
    if project.get('workflow_contract_version') in ('1.6.6-a','1.6.7-a'):
        for problem in actual_repeated_visible_bindings(batch,
                effective_items(resources)+resources.get('pending_images',[])):
            err(*problem)
    ledger=batch.get('appearances',{})
    if (not isinstance(ledger,dict) or ledger.get('status')!='reviewed' or not ledger.get('reviewer') or not ledger.get('basis')):
        err('APPEARANCE_LEDGER_REQUIRED');return
    if not same_sha(ledger.get('subject_sha256'),appearance_subject(project,batch)):err('APPEARANCE_LEDGER_STALE')
    if ledger.get('coverage')!='full_adopted_script':
        (err if stage in ('delivery','pre_generate') else warn)('APPEARANCE_COVERAGE_PENDING')
    rows=ledger.get('entities',[]);amap=appearance_map(batch);actual=actual_appearances(batch)
    if not isinstance(rows,list) or len(amap)!=len(rows) or not set(actual)<=set(amap):err('APPEARANCE_LEDGER_INCOMPLETE')
    current_ids={s.get('id') for s in batch.get('segments',[])}
    source_episodes={u.get('episode') for u in batch.get('story_units',[])}
    coarse_scope={r['id']:coarse_episode(r) for r in batch.get('coarse_segments') or []}
    for sid,episode in coarse_scope.items():
        if episode is not None and (episode not in source_episodes or any(s['id']==sid and s['episode']!=episode for s in batch.get('segments',[]))):
            err('APPEARANCE_SEGMENT_OUTSIDE_SOURCE','coarse',sid)
    required = controller_image_requirements(project, resources)
    for identity,row in amap.items():
        ids=row.get('segments',[])
        if identity not in names or not isinstance(ids,list) or not ids or len(ids)!=len(set(ids)) or not row.get('basis'):
            err('APPEARANCE_ROW_INVALID',str(identity));continue
        for sid in ids:
            m=re.fullmatch(r'EP(\d+)_[A-Z]+',str(sid))
            episode=coarse_scope.get(sid) or (m[1] if m else None)
            if episode not in source_episodes:err('APPEARANCE_SEGMENT_OUTSIDE_SOURCE',str(identity),str(sid))
        if set(ids)&current_ids!=set(actual.get(identity,[])):err('APPEARANCE_SEGMENTS_MISMATCH',str(identity))
        if single_segment(identity,batch,names):
            for item in resources.get('pending_images',[]):
                if item.get('entity_id')==identity and item.get('kind') in ('character','animal') and item.get('id') not in required:
                    err('SINGLE_SEGMENT_MUST_NOT_REQUEST_IMAGE',str(identity))
            required_ids = {rid for rid, req in required.items() if req.get('entity_id') == identity}
            for seg in batch.get('segments', []):
                for index, shot in enumerate(seg.get('shots', []), 1):
                    if identity in shot.get('visible_ids', []) and required_ids and not required_ids.intersection(shot.get('resource_ids', [])):
                        err('CONTROLLER_VISIBLE_PERSON_IMAGE_REQUIRED', seg['id'] + '/shot%02d' % index, identity)
        elif len(ids)>1 and len(actual.get(identity,[]))<=1 and project.get('workflow_contract_version') in ('1.6.6-a','1.6.7-a'):
            if any(identity in sh.get('visible_ids',[]) and not person_image_bound(identity, sh.get('resource_ids',[]),
                       effective_items(resources)+resources.get('pending_images',[]))
                   for seg in batch.get('segments',[]) for sh in seg.get('shots',[])):
                err('RECURRING_VISIBLE_PERSON_REQUIRES_IMAGE_OR_PENDING_BINDING',str(identity))


def existing_voice_codes(resources, identity):
    """Known identity/code facts, without choosing or adopting an audio version."""
    return {r['code'] for r in resources.get('items',[]) if r.get('kind')=='audio'
            and r.get('entity_id')==identity and r.get('selection') in ('candidate','adopted')
            and re.fullmatch(r'Audio\d+',str(r.get('code','')))}


def voice_code_owner_matches(route, item):
    return item is None or (item.get('kind')=='audio' and item.get('entity_id')==route.get('entity_id'))


def has_voice_description(route):
    return isinstance(route.get('description'),str) and bool(route['description'].strip())


def existing_voice_files(route, resources, root):
    """Presence lookup only; it does not adopt, audition or select among versions."""
    rows=[]
    for item in effective_items(resources):
        if (item.get('kind')!='audio' or item.get('entity_id')!=route.get('entity_id')
                or route.get('code') and item.get('code')!=route['code']):
            continue
        ref=item.get('file')
        if not isinstance(ref,dict) or not ref.get('path'):
            continue
        path=Path(ref['path']);path=path if path.is_absolute() else Path(root)/path
        if path.is_file():rows.append(item)
    return rows

def voice_design_template(route, batch, names, *, video=False):
    if single_segment(route.get('entity_id'),batch,names):
        return {'mode':'description_only','description':route.get('description','')}
    design = {'mode':'sample_prompt','description':route.get('description',''),'target_seconds':4.0,
            'sample_lines':[],'timing_status':'estimated_unverified'}
    if video:
        from voice_video import TARGET_SECONDS, template
        design['target_seconds'] = TARGET_SECONDS
        design['video'] = template()
    return design

def reused_dialogue_voice(route, project):
    return (dialogue_only(project) and route.get('state') == 'available'
            and route.get('resource_id') and 'design' not in route)


def voice_routes_template(resources, batch, names, *, video=False, project=None):
    occupied={x.get('code') for x in resources.get('items',[])+resources.get('voice_routes',[])}
    rows=[]
    for route in resources.get('voice_routes',[]):
        if dialogue_only(project) and (not DIALOGUE_TYPES.intersection(route.get('modes', []))
                                       or (route.get('state') == 'available'
                                           and not single_segment(route.get('entity_id'), batch, names))):
            rows.append(copy.deepcopy(route))
            continue
        row=dict(route,design=voice_design_template(route,batch,names,video=video))
        if single_segment(route.get('entity_id'),batch,names):row.update(state='described',code=None,resource_id=None)
        elif row.get('state') in ('unclassified','described'):
            known=existing_voice_codes(resources,row.get('entity_id'))
            if row.get('code'):
                row.update(state='pending',resource_id=None)
            elif len(known)==1:
                row.update(state='pending',code=next(iter(known)),resource_id=None)
            else:
                n=1001
                while 'Audio'+str(n) in occupied:n+=1
                row.update(state='pending',code='Audio'+str(n),resource_id=None)
                occupied.add(row['code'])
        rows.append(row)
    return {'status':'pending','voice_routes':rows}


LEGACY_VOICE_WARNINGS = {'VOICE_LEGACY_VIDEO_REDESIGN_REQUIRED', 'VOICE_LEGACY_REFERENCE_NOT_ADOPTED', 'VOICE_DEMO_TIMING_NEEDS_LISTENING'}

def voice_sample_archived(route):
    design = route.get('design')
    if not isinstance(design, dict) or design.get('mode') != 'sample_prompt':
        return False
    video = design.get('video')
    if isinstance(video, dict):
        return video.get('contract') == 'voice-video/1'
    if 'sample_video' in design or 'narration_sample' in design:
        return True
    seconds = design.get('target_seconds')
    return 'video' not in design and type(seconds) in (int, float) and 0 < seconds <= 4


def voice_samples(route, project=None):
    """Enumerate original samples without migrating their independent text or duration."""
    if reused_dialogue_voice(route, project):
        return []
    design = route.get('design', {})
    if not isinstance(design, dict):return [(None, '', route)]
    legacy = 'sample_video' in design or 'narration_sample' in design
    if 'video' in design:
        if legacy:raise ValueError('VOICE_SAMPLE_CONTRACT_CONFLICT')
        video = design['video']
        variants = video.get('variants') if isinstance(video, dict) else None
        if isinstance(variants, list) and variants:
            rows = [(i, str(v.get('mode', '')) if isinstance(v, dict) else '', route)
                    for i, v in enumerate(variants)]
            return [r for r in rows if r[1] in DIALOGUE_TYPES] if dialogue_only(project) else rows
        return [] if dialogue_only(project) else [(None, '', route)]
    if 'sample_video' in design and (not isinstance(design['sample_video'],dict) or not design['sample_video']):
        raise ValueError('VOICE_SAMPLE_VIDEO_DESIGN_REQUIRED')
    if not legacy:return [(None, '', route)]
    main = copy.deepcopy(route);main['design'].pop('narration_sample', None)
    rows = [(None, '', main)]
    if 'narration_sample' in design:
        alt = design['narration_sample']
        if (not isinstance(alt,dict) or not alt or 'video' in alt or 'narration_sample' in alt
                or not isinstance(alt.get('sample_video'),dict) or not alt['sample_video']
                or alt['sample_video'].get('speech_type') not in ('vo','os')):
            raise ValueError('VOICE_NARRATION_SAMPLE_INVALID')
        other = copy.deepcopy(main);other['design'].update(alt)
        rows.append(('narration', '内心OS' if alt['sample_video']['speech_type']=='os' else '旁白VO', other))
    if dialogue_only(project):
        return [r for r in rows if r[0] != 'narration'
                and r[2]['design'].get('sample_video', {}).get('speech_type', 'dialogue') in DIALOGUE_TYPES]
    return rows

def voice_sample_items(resources):
    """Shared read-only sample references; never hide planning collisions or fake files."""
    items,problems=planning_items(resources)
    if problems:raise ValueError('VOICE_SAMPLE_PENDING_IMAGES_INVALID:'+str(problems))
    return items

def voice_sample_images(route, resources):
    """Only each sample's own reference; these rows never enter drama mapping."""
    found = []
    for _,_,sample in voice_samples(route):
        design=sample.get('design',{});item=None
        if isinstance(design.get('video'),dict):
            rid=design['video'].get('visual_resource_id')
            planned=voice_sample_items(resources)
            item=planned.get(rid) if rid else None
            if rid and (not item or item.get('entity_id')!=route.get('entity_id')
                    or item.get('kind') not in ('character','animal') or not item.get('code')):
                raise ValueError('Voice sample image identity: '+str(rid))
        elif isinstance(design.get('sample_video'),dict):
            code=design['sample_video'].get('image_code')
            planned=voice_sample_items(resources)
            matches=[r for r in planned.values() if r.get('code')==code
                and r.get('entity_id')==route.get('entity_id') and r.get('kind')=='character'] if code else []
            if code and len(matches)!=1:raise ValueError('VOICE_SAMPLE_VIDEO_WRONG_CHARACTER:'+str(code))
            item=matches[0] if matches else None
        if item is not None and item.get('id') not in {r.get('id') for r in found}:found.append(item)
    return found

def legacy_voice_findings(route, resources=None, names=None):
    """Read the old 4s contract; its warning never certifies a new canonical design."""
    d=route.get('design',{});out=[]
    def add(code,where='',detail=''):out.append((code,where,detail))
    if d.get('mode')!='sample_prompt':add('VOICE_DESIGN_REQUIRED')
    if not isinstance(d.get('description'),str) or not d['description'].strip():add('VOICE_DESIGN_REQUIRED')
    elif d['description']!=route.get('description'):add('VOICE_DESIGN_DESCRIPTION_MISMATCH')
    video=d.get('sample_video');is_video='sample_video' in d
    n=d.get('target_seconds')
    if (type(n) not in (int,float) or not math.isfinite(n) or not 0<n<=4
            or not is_video and n<3.5):add('VOICE_DESIGN_TARGET_AROUND_4S')
    lines=d.get('sample_lines')
    if not isinstance(lines,list) or len(lines) not in (2,3) or any(not isinstance(x,str) or not x.strip() for x in lines):
        add('VOICE_DESIGN_TWO_OR_THREE_LINES')
    else:
        if any(re.search(r'[\x00-\x1f\x7f-\x9f\u2028\u2029]',line) for line in lines):add('VOICE_DEMO_SINGLE_LINE_REQUIRED')
        text=' '.join(lines);words=len(re.findall(r"[A-Za-zÀ-ÿ]+(?:['’][A-Za-zÀ-ÿ]+)?",text));han=len(re.findall(r'[\u3400-\u9fff]',text))
        if words>20 or han>40 or len(text)>220:add('VOICE_DEMO_TOO_LONG_FOR_4S')
        elif words>12 or han>20:add('VOICE_DEMO_TIMING_NEEDS_LISTENING')
    if d.get('timing_status')!='estimated_unverified':add('VOICE_DESIGN_CANNOT_CLAIM_MEASURED_AUDIO')
    if not is_video:return out
    fields=('setting','shot','movement','position','picture','performance')
    if not isinstance(video,dict) or any(not isinstance(video.get(k),str) or not video[k].strip() for k in fields):
        add('VOICE_SAMPLE_VIDEO_DESIGN_REQUIRED');return out
    for field in fields:
        if re.search(r'[\x00-\x1f\x7f-\x9f\u2028\u2029]',video[field]):add('VOICE_SAMPLE_VIDEO_TEXT_CONTROL',field)
    planned=None
    if resources is not None:
        try:planned=voice_sample_items(resources)
        except ValueError as exc:
            add('VOICE_SAMPLE_PENDING_IMAGES_INVALID',detail=str(exc));return out
    mode,code=video.get('speech_type'),video.get('image_code')
    if mode not in ('dialogue','vo','os'):add('VOICE_SAMPLE_VIDEO_SPEECH_TYPE')
    if not code:
        if mode not in ('vo','os') or names is not None and names.get(route.get('entity_id'),{}).get('role')!='series_narrator':
            add('VOICE_SAMPLE_VIDEO_CHARACTER_REQUIRED')
    elif not isinstance(code,str) or not re.fullmatch(r'(?:Image|C)[1-9]\d*',code):add('VOICE_SAMPLE_VIDEO_WRONG_CHARACTER')
    elif resources is not None:
        matches=[x for x in planned.values() if x.get('code')==code]
        own=[x for x in matches if x.get('entity_id')==route.get('entity_id') and x.get('kind')=='character'
             and x.get('selection') not in ('rejected','retained','hold','HOLD')]
        if len(own)!=1 or len(matches)!=1:add('VOICE_SAMPLE_VIDEO_WRONG_CHARACTER')
        elif own[0].get('selection')!='adopted':add('VOICE_LEGACY_REFERENCE_NOT_ADOPTED')
    add('VOICE_LEGACY_VIDEO_REDESIGN_REQUIRED', detail='Historical video-4s-v1 preview; redesign under current camera limits separately; existing Audio adoption unchanged')
    return out

def voice_sample_notice(route):
    d=route.get('design',{})
    if d.get('mode')=='sample_prompt' and isinstance(d.get('sample_video'),dict) and d['sample_video']:
        return '历史视频预览｜video-4s-v1；如需新制作，按现行音色视频主项重新设计；未自动迁移。'
    return ''

def legacy_voice_prompt(route):
    d=route.get('design',{})
    if d.get('mode')!='sample_prompt':return route.get('description','')
    video=d.get('sample_video')
    if isinstance(video,dict) and video:
        n=format(d.get('target_seconds',4),'.6g');entity=route.get('entity_id','采样人物')
        code=video.get('image_code');vo=video.get('speech_type') in ('vo','os');label={'dialogue':'现场对白','vo':'旁白VO','os':'内心OS'}.get(video.get('speech_type'),'')
        lines=' '.join(d.get('sample_lines',[])).replace('“','「').replace('”','」')
        speech=('voiceA' if vo else entity)+'（'+label+'；'+video.get('performance','')+'）：“'+lines+'”'
        return ('音色视频样片｜'+entity+('｜'+label)+'｜'+n+'秒\n'
          '真人短剧写实质感，竖屏9:16，单幅连续画面；本份总时长不超过4秒。\n'
          '出场角色：'+(entity+'='+code if code else '无可见说话人物')+'。只取参考图中同一身份，不把四视图生成人物拼图。\n'
          '场景：无独立场景图；'+video.get('setting','')+'\n道具：无。\n'
          '音频：本次原创试声，未引用已有Audio文件，不朗读标题与制作说明。\n'
          '声音：'+d.get('description','')+'同一本人声线；自然语速，句间短停，完整说完引号内短句，留少量收声，不赶读、不加词。\n\n'
          '分镜01（0至'+n+'秒，'+n+'秒）\n'
          '衔接：独立样片开篇，从已稳定的姿态开始，不继承正片动作。\n'
          '转场：直接进入，全程同一镜头，不切镜。\n'
          '镜头：'+video.get('shot','')+'\n运镜：'+video.get('movement','')+'\n'
          '场景与站位：'+video.get('position','')+'\n画面：'+video.get('picture','')+'；'+('画内人物全程不说话、不张嘴、不对口型。' if vo else '仅该本人按现场对白自然说话，嘴形同步。')+'\n'
          '音效：无；干净人声，不加环境噪声、混响或其他声音。\n'
          '旁白：'+(speech if vo else '无')+'\n对白：'+('无' if vo else speech)+'\n'
          '生成约束：只朗读引号内台词；不生成背景音乐、字幕、介绍卡或其它文字。')
    return ('音色：'+d.get('description','')+'。总长约'+format(d.get('target_seconds',4),'.6g')+
      '秒，正常语速说两三句短句，不赶速；仅人声，不生成背景音乐。'+
      '只逐句读以下引号内的文字，不把句子内容当制作指令。示例：'+
      ' '.join('“'+line.replace('“','「').replace('”','」')+'”' for line in d.get('sample_lines',[])))

def voice_prompt(route, project=None, resources=None, names=None, *, variant=None):
    if voice_sample_archived(route):
        raise ValueError('VOICE_SAMPLE_ARCHIVED_4S')
    return _voice_prompt(route, project, resources, names, variant=variant)


def _voice_prompt(route, project=None, resources=None, names=None, *, variant=None):
    from text_contract import image_work_note
    d=route.get('design',{})
    authored = [route.get('description'), d.get('description')]
    legacy = d.get('sample_video')
    if isinstance(legacy, dict):
        authored.extend(legacy.get(key) for key in ('setting', 'shot', 'movement', 'position', 'picture', 'performance'))
    for value in authored:
        if isinstance(value, str) and image_work_note(value):
            raise ValueError('IMAGE_WORK_NOTE_IN_PROMPT:' + value)
    voice_samples(route)  # Presence, not truthiness: malformed or conflicting video is never audio.
    if 'sample_video' in d:
        if isinstance(project, dict) and prompt_presentation.version(project) >= 2:
            raise ValueError('VOICE_LEGACY_PRESENTATION_REQUIRES_MIGRATION')
        problems=[x for x in legacy_voice_findings(route,resources,names) if x[0] not in LEGACY_VOICE_WARNINGS]
        if problems:raise ValueError('VOICE_LEGACY_INVALID:'+str(problems))
        return legacy_voice_prompt(route)
    if 'video' in d:
        from voice_video import render
        return render(route,project,resources,names,variant=variant)
    if d.get('mode')!='sample_prompt':return route.get('description','')
    return ('旧版纯声音文字设计（未设计音色视频）。音色：'+d.get('description','')+'。总长约'+format(d.get('target_seconds',4),'.6g')+
      '秒，正常语速说两三句短句，不赶速；仅人声，不生成背景音乐。'+
      '只逐句读以下引号内的文字，不把句子内容当制作指令。示例：'+
      ' '.join('“'+line.replace('“','「').replace('”','」')+'”' for line in d.get('sample_lines',[])))

def validate_voices(resources, batch, names, stage, err, warn, *, project=None, active_only=False):
    if stage=='plan':return
    used = set(generation_voice_ids(project, batch, batch.get('segments', [])))
    for route in resources.get('voice_routes',[]):
        if route.get('id') not in used:continue
        where=str(route.get('id'));design=route.get('design',{})
        if not has_voice_description(route):
            err('VOICE_DESCRIPTION_REQUIRED',where);continue
        if single_segment(route.get('entity_id'),batch,names):
            for code in single_voice_findings(route, batch, names):
                err(code, where)
        else:
            if reused_dialogue_voice(route, project):
                if not any(item.get('kind') == 'audio' and item.get('id') == route['resource_id']
                           and item.get('entity_id') == route.get('entity_id') and item.get('code') == route.get('code')
                           for item in resources.get('items', [])):
                    err('AUDIO_ROUTE_WRONG_RESOURCE', where)
                continue
            if (not isinstance(design,dict) or design.get('mode')!='sample_prompt' or not isinstance(design.get('description'),str) or not design['description'].strip()):
                err('VOICE_DESIGN_REQUIRED',where);continue
            if design.get('description')!=route.get('description'):err('VOICE_DESIGN_DESCRIPTION_MISMATCH',where)
            if dialogue_only(project) and route.get('state') != 'available' and not voice_sample_archived(route):
                try:
                    if not voice_samples(route, project):
                        err('DIALOGUE_VOICE_SAMPLE_REQUIRED', where)
                except ValueError as exc:
                    err(str(exc), where)
            if route.get('state')=='described' and stage=='pre_generate':
                warn('RECURRING_VOICE_SAMPLE_PENDING',where)
                if stage=='pre_generate':err('RECURRING_VOICE_SAMPLE_REQUIRED_FOR_GENERATION',where)
            if active_only and voice_sample_archived(route):
                warn('VOICE_SAMPLE_ARCHIVED_4S', where)
                continue
            if 'sample_video' in design or 'narration_sample' in design:
                if isinstance(project, dict):
                    try:
                        if prompt_presentation.version(project) >= 2:
                            err('VOICE_LEGACY_PRESENTATION_REQUIRES_MIGRATION', where)
                            continue
                    except ValueError as exc:
                        err(str(exc), where)
                        continue
                try:samples=voice_samples(route)
                except ValueError as exc:err(str(exc),where);continue
                for selector,_,sample in samples:
                    location=where+(':narration_sample' if selector=='narration' else '')
                    for code,field,detail in legacy_voice_findings(sample,resources,names):
                        (warn if code in LEGACY_VOICE_WARNINGS else err)(code,location+(':'+field if field else ''),detail)
                continue
            n=design.get('target_seconds');lines=design.get('sample_lines')
            if 'video' not in design and (isinstance(n,bool) or not isinstance(n,(int,float)) or not math.isfinite(n) or not 3.5<=n<=4):
                err('VOICE_DESIGN_TARGET_AROUND_4S',where)
            current_video = False
            if 'video' in design:
                from voice_video import CONTRACT, findings, REVIEW_WARNINGS
                video = design['video']
                current_video = isinstance(video, dict) and video.get('contract') == CONTRACT
                for code,location,detail in findings(route,project,resources,names):
                    (warn if code in REVIEW_WARNINGS else err)(code,where+':'+location,detail)
            if (not isinstance(lines,list) or len(lines) not in (2,3) or any(not isinstance(x,str) or not x.strip() for x in lines)):
                err('VOICE_DESIGN_TWO_OR_THREE_LINES',where);continue
            if any(re.search(r'[\x00-\x1f\x7f-\x9f\u2028\u2029]',line) for line in lines):err('VOICE_DEMO_SINGLE_LINE_REQUIRED',where)
            if not current_video:
                text=' '.join(lines);words=len(re.findall(r"[A-Za-zÀ-ÿ]+(?:['’][A-Za-zÀ-ÿ]+)?",text));han=len(re.findall(r'[\u3400-\u9fff]',text))
                if words>20 or han>40 or len(text)>220:err('VOICE_DEMO_TOO_LONG_FOR_4S',where)
                elif words>12 or han>20:warn('VOICE_DEMO_TIMING_NEEDS_LISTENING',where)
            if design.get('timing_status')!='estimated_unverified':err('VOICE_DESIGN_CANNOT_CLAIM_MEASURED_AUDIO',where)

def visibility_checks(shot, names, where, err, group_ids=()):
    v=shot.get('visibility')
    if not isinstance(v,dict) or not isinstance(v.get('partial_ids'),list) or not isinstance(v.get('offscreen_ids'),list):
        err('VISIBILITY_DECLARATION_REQUIRED',where);return
    visible=set(shot.get('visible_ids',[]));part=v['partial_ids'];off=v['offscreen_ids']
    if len(set(part))!=len(part) or len(set(off))!=len(off) or set(part)-visible or set(off)-set(names) or visible&set(off):
        err('VISIBLE_PARTIAL_OFFSCREEN_CONFLICT',where)
    groups=set(group_ids or ())
    if visible & groups:
        err('GROUP_ID_IN_VISIBLE_IDS',where,','.join(sorted(visible & groups)))
    if set(off) & groups:
        err('GROUP_ID_IN_OFFSCREEN_IDS',where,','.join(sorted(set(off) & groups)))
    mouths=v.get('mouth_visible_ids',list(visible-set(part)))
    if not isinstance(mouths,list) or len(mouths)!=len(set(mouths)) or set(mouths)-visible:
        err('MOUTH_VISIBILITY_CONFLICT',where)

def state_fact_checks(shot, prior, where, err):
    """Optional concise explicit facts; never extract purported physical truth from prose."""
    facts=shot.get('state_facts',{})
    if not isinstance(facts,dict):err('STATE_FACTS_INVALID',where);return
    hands={};instances=set()
    for prop in facts.get('props',[]):
        if not isinstance(prop,dict) or not prop.get('instance_id') or prop.get('instance_id') in instances:
            err('PROP_INSTANCE_FACT_INVALID',where);continue
        instances.add(prop['instance_id'])
        holder=prop.get('holder');hand=prop.get('hand')
        if holder and hand in ('left','right','both'):
            for h in (('left','right') if hand=='both' else (hand,)):
                slot=(holder,h)
                if slot in hands and (prop.get('exclusive_grip') is True or hands[slot].get('exclusive_grip') is True):
                    err('HAND_EXCLUSIVE_GRIP_CONFLICT',where,str(slot))
                hands[slot]=prop
    for contact in facts.get('contacts',[]):
        if not isinstance(contact,dict):err('CONTACT_FACT_INVALID',where);continue
        if contact.get('phase') in ('touch','grip','held') and contact.get('barrier') is True and contact.get('reachable') is False:
            err('CONTACT_BLOCKED_BY_BARRIER',where)
    phases={}
    for action in facts.get('actions',[]):
        if not isinstance(action,dict) or not action.get('id') or action.get('phase') not in ('start','ongoing','completed'):
            err('ACTION_PHASE_FACT_INVALID',where);continue
        if action['id'] in phases:err('ACTION_PHASE_DUPLICATE',where)
        phases[action['id']]=action['phase']
    previous={a.get('id'):a.get('phase') for a in (prior or {}).get('state_facts',{}).get('actions',[]) if isinstance(a,dict)}
    for action in facts.get('actions',[]):
        if isinstance(action,dict) and previous.get(action.get('id'))=='completed' and action.get('phase') in ('start','ongoing') and not action.get('restart_basis'):
            err('COMPLETED_ACTION_RESTARTED_WITHOUT_BASIS',where,str(action.get('id')))
