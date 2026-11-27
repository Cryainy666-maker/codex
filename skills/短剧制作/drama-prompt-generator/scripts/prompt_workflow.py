"""Creative script-to-prompt compiler. Standard library; does not call a model/platform."""
import argparse
import novel_parallel
import image_naming
import asset_rebind
import remake_contract
import batch_runtime
import quality_contract
import sound_decisions
import column_contract
import column_patch
import segment_patch
import fixed_export
import reference_text
import text_contract
import prompt_presentation
import shot_design
from sentence_projection import has_audio_tag, project_segment
import copy
from joint_speech import voice_ids, speaker_ids, valid_binding
import hashlib
import html
import json
import math
import os
import re
import shutil
import sys
import uuid
import segment_review
import unicodedata
from pathlib import Path
from urllib.parse import quote
from workflow_contract import (effective_items, planning_items, code_template, validate_codes, appearance_template,
    validate_appearances, validate_voices, voice_design_template, voice_routes_template, reused_dialogue_voice, voice_prompt, voice_samples, voice_sample_images, voice_sample_items, voice_sample_notice, voice_sample_archived, single_segment,
    shot_context_ids, segment_resource_ids, visibility_checks, state_fact_checks, existing_voice_files, existing_voice_codes, voice_code_owner_matches, production_language,
    validate_unit_language, generic_review_reason, valid_state_usage, state_usage_groups,
    CONSTRUCTION_CONTRACT, CONSTRUCTION_CONTRACTS, CURRENT_CONSTRUCTION_CONTRACT,
    segment_sound_context, segment_sound, visual_kinds, next_visual_code, LEGACY_NARRATION_MOUTH as MOUTH,
    NARRATION_MOUTH as CURRENT_NARRATION_MOUTH, narration_mouth, sound_rules, edit_transition, dialogue_location, visible_mouths,
    functional_empty_shot, empty_shot_function_errors, empty_shot_sequence_errors, shot_duration_allowed, FAST_TIMING_PROFILES, timing_context, source_context_errors,
    action_budget_error, validate_unassigned_images, unassigned_image_inventory,
    validate_image_inputs, image_input_snapshot, controller_image_requirements,
    DIALOGUE_ONLY, GENERATED_SPEECH, DIALOGUE_TYPES, dialogue_only, generation_speech, generation_voice_ids)

from production_contract import SentenceProjectionError, validate_contract, triad_subject, triad_content_subject, photo_signature, body_for, optics_for, pending_template, boundary_speech_context, visible_cut_detail, adjacent_camera_errors, speech_gap_findings, planned_speech_coverage, planned_speech_chain_timing, planned_speech_timing, narration_rate_target, planned_narration_joins, planned_short_word_windows, valid_speech_window, scoped_wide_member, tail_source_errors
from handoff_contract import (derive as derive_handoff, predecessors, STATE_MARKER, temporary_references,
                             VisualReferenceError, resolve_visual_text, resource_reference_forms, visual_reference_scope,
                             global_character_references)

VERSION = (Path(__file__).resolve().parent / 'version.txt').read_text(encoding='utf-8').strip()
PROTOCOL = 'prompt-generation/1'
PACKAGE = Path(__file__).resolve().parents[1]
# Split signatures (1.6.*): semantic signatures cover facts/inputs, presentation
# signatures cover rendered wording. RENDER_VERSION must be bumped for any change
# that alters meaning of the rendered text; cosmetic phrasing keeps it.
RENDER_VERSION = 61
CHECK_VERSION = 160
SPLIT_CONTRACT_PREFIX = '1.6.'
SHORT_SHOT_REVIEW_BASES = frozenset(('source_frame', 'adopted_design', 'source_script'))
COLUMN_LABELS = ('衔接', '转场', '镜头', '运镜', '站位', '场景与站位', '画面', '音效', '旁白', '对白')
TEN_COLUMNS = ('衔接', '转场', '镜头', '运镜', '场景与站位', '画面', '人声与动物声', '音效', '旁白', '对白')
DESIGN_ROUTES = {'shot_options': 'references/shot-options.json', 'sound_effects': 'references/sound-effects.md',
                 'sound_options': 'references/sound-effects-options.md', 'sound_decisions': 'references/sound-decisions.md'}
SCOPES = ('semantic', 'presentation', 'rules', 'legacy')
ROUTES = {
    'intake': 'references/intake.md', 'novel': 'references/novel-to-prompt.md', 'generation': 'references/generation.md',
    'emotion': 'references/emotion-expression.md', 'fast_narration': 'references/fast-narration.md',
    'planning': 'references/codes-and-voices.md',
    'continuity': 'references/continuity.md',
    'format': 'references/format.md', 'camera': 'references/camera-library.md',
    'transitions': 'references/transitions.md', 'regressions': 'references/issue-regressions.md', 'checks': 'references/checks.md',
    'delivery': 'references/delivery.md', 'production': 'references/source-boundaries-camera.md',
    'warning_cases':'references/action-sentence-warnings.md', 'batch':'references/batch-delivery.md', 'quality':'references/quality-consistency.md', 'remake': 'references/remake-routing.md', 'spanish': 'references/spanish.md',
    'camera_parameters': 'references/camera-parameters.md', 'repairs': 'references/prompt-repairs.md',
    'fight_scenes': 'references/fight-scenes.md'}
# Optional references and language routes must not depend on dictionary order.
DELIVERY_REQUIRED = ('intake', 'generation', 'emotion', 'planning', 'continuity',
                     'format', 'camera', 'transitions', 'regressions', 'checks',
                     'delivery', 'production', 'warning_cases', 'batch', 'quality', 'remake')
REQUIRED = {'plan': ['intake', 'planning', 'generation', 'emotion', 'continuity', 'production','warning_cases','remake'],
            'draft': ['intake', 'planning', 'generation', 'emotion', 'continuity', 'production','warning_cases','remake', 'format', 'camera', 'transitions', 'quality'],
            'delivery': list(DELIVERY_REQUIRED), 'pre_generate': list(DELIVERY_REQUIRED)}
TAIL = '生成约束：不生成背景音乐；所需鼓点与节拍按逐镜音效栏执行，不压过台词与关键音效；不生成字幕、介绍卡或其它非剧情文字；保留有依据的自然物理声与环境声。'
SOURCE_TEXT_TAIL = '生成约束：不生成背景音乐；所需鼓点与节拍按逐镜音效栏执行，不压过台词与关键音效；不额外生成字幕、介绍卡或其它非剧情文字；仅保留采用剧本明确要求展示且本镜按原文指定的片名、屏幕、信件或标牌文字，不自行添加或改写；保留有依据的自然物理声与环境声，以及逐镜明确选用的短设计强调音。'
KINDS = {'character': '出场角色', 'animal': '出场角色', 'scene': '场景', 'prop': '道具',
         'group': '群像参考', 'audio': '音频'}
SIZES = column_contract.SIZES
MOTIONS = column_contract.MOTIONS
SPEECH_TYPES = {'dialogue', 'offscreen', 'vo', 'os'}
CODE = reference_text.RESOURCE_CODE
BGM = re.compile(r'(?i)(?<![A-Za-z])BGM(?![A-Za-z])|背景音乐|背景配乐|背景旋律|旋律|和声(?:床)?|配乐(?:床)?|铺底乐|background\s+music|music\s*bed|melody|harmony|música\s+de\s+fondo')
INTERNAL = text_contract.INTERNAL
BOUND_CLAIM = re.compile(r'(?i)(?:音频|素材|图像|平台|原生引用)已(?:经)?(?:完成)?(?:原生|平台)?绑定|已(?:经)?(?:完成)?(?:原生|平台|音频|素材|图像)绑定|已(?:经)?绑定(?:了)?(?:音频|素材|图像)|(?:原生|平台|音频|素材|图像)绑定已(?:经)?完成|完成(?:了)?(?:原生|平台|音频)绑定|native\s+(?:binding\s+)?(?:is\s+)?(?:complete|bound|verified)')
BGM_DIRECTIVE = re.compile(r'(?i)渐强|渐弱|响起|播放|铺设|铺底|紧张|煽情|加入|添加|安排|生成|持续|crescendo|play|add|generate|swells?')
# 1.6.1：写作层禁用词（AI 易画歪的面部/气质表述）。只查制作字段，不查采用台词。
FORBIDDEN_FACE = text_contract.FORBIDDEN_FACE
VISUAL_SCAN_FIELDS = text_contract.VISUAL_SCAN_FIELDS


def negated_term(text, match):
    prefix = re.split(r'[。；;!?！？\n，,]', text[:match.start()])[-1]
    suffix = text[match.end():]
    negative = re.search(r'(?:禁止|不许|不得|不要|请勿|切勿|勿|不需要|不必|不|无|没有|无需)\s*(?:再)?(?:生成|添加|加入|加|安排|使用|播放|铺设|铺|引入|出现)?(?:任何|额外|新的)?\s*$', prefix)
    negative = negative or re.search(r'(?i)(?:\bno|\bwithout|\bno\s+need\s+for|\bdo\s+not\s+(?:add|generate|play|use)|\bsin|\bno\s+(?:añadir|generar|usar|utilizar))\s*$', prefix)
    negative = negative or re.match(r'(?i)\s*(?:[:：=]\s*)?(?:也)?(?:不生成|不播放|不添加|不使用|不安排|不需要|不要|无|禁止|none|no)(?:[。；;，,\s]|$)', suffix)
    # A single ban can enumerate several music terms, but cannot shield a later clause.
    if not negative:
        reduced = BGM.sub('',prefix)
        reduced = re.sub(r'(?i)(?:\d+(?:\.\d+)?\s*)?BPM|鼓点|节拍|drum\s*beat','',reduced)
        reduced = re.sub(r'背景词语|台词|对白|字幕|音效|人声|旁白','',reduced)
        reduced = re.sub(r'[、或和及与\s]','',reduced)
        negative = re.fullmatch(r'(?:禁止|不生成|不添加|不加入|不加|不安排|不使用|无)(?:任何|额外|新的)?',reduced)
    return bool(negative)


def positive_bgm(text):
    """Reject music arrangements, preserving explicit bans and source speech separately."""
    for match in BGM.finditer(text):
        # “口型和声音” and “语速和声窗” join separate production terms.
        if match.group() == '和声':
            before, after = text[:match.start()], text[match.end():]
            if ((after.startswith('音') and re.search(r'(?:口型|嘴部|嘴|画面|表情|动作|对白|语气)\s*$', before))
                    or (after.startswith('窗') and re.search(r'语速\s*$', before))):
                continue
        if not negated_term(text,match):
            return True
    return False


def beat_placement(text):
    """Identify explicit sound beats; a bare 节拍 can mean narrative pacing."""
    misplaced = ambiguous = False
    term = re.compile(r'(?i)(?<![A-Za-z])(?:\d+(?:\.\d+)?\s*)?BPM(?![A-Za-z])|鼓点|节拍|drum\s*beat')
    boundary = r'[。；;!?！？\n，,]|(?=并|且|而|但|却|同时|以及|然后|随后|接着|转而)'
    for match in term.finditer(text):
        left = re.split(boundary, text[:match.start()])[-1]
        right = re.split(boundary, text[match.end():])[0]
        clause = left + match.group(0) + right
        local_match = term.match(clause, len(left))
        reduced_left = term.sub('', left)
        negative_location = re.search(
            r'(?:不|禁止|不得|不要|请勿)(?:在[^。；;!?！？\n，,]{1,20})?'
            r'(?:生成|添加|加入|安排|使用|播放|铺设|出现)?(?:任何|额外|新的)?\s*$', reduced_left)
        if negated_term(clause, local_match) or negative_location:continue
        restricted_here = re.search(r'(?:只|仅)(?:在|按).*音效(?:栏|落点)', clause)
        following = text[match.end() + len(right):]
        restricted_after = re.match(r'\s*[，,]\s*(?:只|仅)(?:在|按)[^。；;!?！？\n，,]*音效(?:栏|落点)', following)
        qualifier = clause
        if restricted_after:
            qualifier += re.split(r'[。；;!?！？\n，,]', following.lstrip()[1:], maxsplit=1)[0]
        if (restricted_here or restricted_after) and not re.search(r'持续铺|全程|铺设|铺底', qualifier):continue
        if match.group(0) == '节拍':
            before, after = left[-18:], right[:18]
            acoustic = (re.search(r'(?i)(?:鼓声|音乐|配乐|音效|播放|加入|添加|敲打|敲击|打出|铺设|铺底|BPM).{0,8}$', before)
                        or re.match(r'(?:声|音效|BPM|(?:(?:在(?:转场|画面|镜头|场景|开头|结尾|段首|背景|本镜)(?:中|里)?)|'
                                    r'逐渐|渐渐|慢慢|缓缓|突然|忽然|随后|开始|立刻)*(?:响起|播放|敲打|敲击|铺设|铺底))', after, re.I))
            if not acoustic:
                ambiguous = True
                continue
        misplaced = True
    return misplaced, ambiguous


def misplaced_beat(text):
    return beat_placement(text)[0]


def positive_tail_claim(text):
    for match in re.finditer(r'已(?:采纳|采用|生成|绑定).{0,12}(?:尾帧|末帧)|(?:尾帧|末帧).{0,8}已(?:采纳|采用|生成|绑定)',text):
        prefix=re.split(r'[。；;!?！？\n，,]',text[:match.start()])[-1]
        if not re.search(r'(?:不代表|不能|不(?:得|要)?声称|未声称|禁止声称|不使用|不能使用|不直接使用|尚无|没有|暂无|未取得|未获得|并无)\s*$',prefix):return True
    return False


def positive_binding_claim(text):
    for match in BOUND_CLAIM.finditer(text):
        prefix = re.split(r'[。；;!?！？\n，,]', text[:match.start()])[-1]
        if not re.search(r'(?i)(?:不代表|不(?:得|要)?(?:声称|宣称|表示|假称)|不能(?:声称|宣称)|未(?:曾)?(?:声称|宣称)|禁止(?:声称|宣称)|\bnot|\bno|\bnever\s+claim)\s*$', prefix):
            return True
    return False


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def sha_equal(left, right):
    """SHA-256 values are hex digests, not case-sensitive identity labels."""
    return (isinstance(left, str) and isinstance(right, str)
            and re.fullmatch(r'[a-fA-F0-9]{64}', left) is not None
            and re.fullmatch(r'[a-fA-F0-9]{64}', right) is not None
            and left.lower() == right.lower())


def object_hash(o):
    return hashlib.sha256(json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def text_sha(value):
    return hashlib.sha256(str(value).encode('utf-8')).hexdigest()


def contract_version(project):
    return str((project or {}).get('workflow_contract_version') or '')


def split_signatures(project):
    """1.6.* splits semantic/presentation; 1.5.* and unversioned tasks stay legacy."""
    return contract_version(project).startswith(SPLIT_CONTRACT_PREFIX)


def phrasing_ids(project=None):
    """Named presentation constants so a wording change is attributable without reading text."""
    return {'MOUTH': text_sha(MOUTH), 'CURRENT_NARRATION_MOUTH': text_sha(CURRENT_NARRATION_MOUTH), 'TAIL': text_sha(TAIL),
            'SOURCE_TEXT_TAIL': text_sha(SOURCE_TEXT_TAIL),
            'STATE_MARKER': text_sha(STATE_MARKER), 'columns': list(TEN_COLUMNS if shot_design.enabled(project) else COLUMN_LABELS),
            'render_version': render_version(project)}


def render_version(project=None):
    # The legacy wording and presentation signature are still reproducible.
    if prompt_presentation.segment_narration_clock(project):
        return 68
    base = 63 if shot_design.enabled(project) else 57
    if prompt_presentation.sequential_cues(project):
        return base + 3 + int(dialogue_only(project))
    if prompt_presentation.narration_onsets(project):
        return base + 2
    return base + int(dialogue_only(project))


def rendered_texts(project, resources, batch, segments=None):
    return {seg['id']: render_segment(project, resources, batch, seg) for seg in (segments or batch.get('segments', []))}


def presentation_subject(project, resources, batch, segments=None):
    """Presentation signature: rendered wording only, never the reviewed facts."""
    texts = rendered_texts(project, resources, batch, segments)
    return object_hash({'render_version': render_version(project), 'phrasing': phrasing_ids(project),
                        'rendered': [[sid, text_sha(text)] for sid, text in texts.items()]})


def segment_presentation(project, resources, batch, seg):
    """Per-segment presentation digest; same formula as snapshot(..., scope='presentation')."""
    return object_hash({'render_version': render_version(project), 'phrasing': phrasing_ids(project),
                        'rendered': [[seg['id'], text_sha(render_segment(project, resources, batch, seg))]]})


def presentation_snapshot(project_path):
    """Current presentation digest for a whole task (renders every segment once)."""
    p, project, rp, resources, bp, batch = read_task(project_path)
    project['_path'] = str(p)
    return presentation_subject(project, resources, batch)


def load(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))


def write(p, value, fresh=False):
    batch_runtime.atomic_text(p,batch_runtime.json_text(value),fresh=fresh)

def ref(p, base):
    p, base = Path(p).resolve(), Path(base).resolve()
    try:
        name = Path(__import__('os').path.relpath(p, base)).as_posix()
    except ValueError:
        name = str(p)
    return {'path': name, 'sha256': digest(p)}


def resolve(r, base):
    p = Path(r['path'])
    return p.resolve() if p.is_absolute() else (Path(base) / p).resolve()


def audio_reference_path(ref):
    return (isinstance(ref, dict) and isinstance(ref.get('path'), str)
            and Path(ref['path']).suffix.lower() in ('.mp3', '.wav', '.m4a', '.aac', '.flac', '.ogg', '.opus', '.wma', '.aif', '.aiff', '.alac', '.amr'))


def outside(p):
    p = Path(p).resolve()
    if p == PACKAGE or PACKAGE in p.parents:
        raise ValueError('Task writes must stay outside skill directory')
    return p


def num(n):
    return isinstance(n, (float, int)) and not isinstance(n, bool) and math.isfinite(n)


def ep(n):
    if not re.fullmatch(r'[0-9]+', str(n)) or int(n) <= 0:
        raise ValueError('Episode must be a positive integer')
    return '%02d' % int(n)


def normalize_script(raw, names, include_reading=True, *, language='es'):
    """Only explicit adopted episodes/scenes/beats; no speech inference from arbitrary prose."""
    language = production_language({'production_language': language})
    others = {'es', 'en'} - {language}
    def language_fields(obj, where, required=False):
        if (required or 'production_language' in obj) and obj.get('production_language') != language:
            raise ValueError('SOURCE_PRODUCTION_LANGUAGE_MISSING_OR_CONFLICT:' + where)
        if any(key in obj for other in others for key in (other, 'title_' + other, 'heading_' + other,
                                      'tone_' + other, 'delivery_' + other)):
            raise ValueError('SOURCE_PRODUCTION_LANGUAGE_FIELDS_CONFLICT:' + where)
    def source_alias(obj, fields):
        supplied = [obj[key] for key in fields if key in obj]
        if any(not isinstance(value, str) for value in supplied):
            raise ValueError('SOURCE_ALIAS_NOT_TEXT:' + '/'.join(fields))
        values = [value for value in supplied if value.strip()]
        if len(set(values)) > 1:
            raise ValueError('SOURCE_ALIAS_CONFLICT:' + '/'.join(fields))
        return values[0] if values else (supplied[0] if supplied else None)
    if isinstance(raw, dict):
        language_fields(raw, 'script')
    episodes = raw if isinstance(raw, list) else raw.get('episodes')
    if not isinstance(episodes, list) or not episodes:
        raise ValueError('Supported script is episodes/scenes/beats JSON; prose needs reviewed extraction first')
    units = []
    seen = set()
    for e in episodes:
        language_fields(e, 'episode', required=language != 'es')
        eid = ep(e['episode'])
        if eid in seen:
            raise ValueError('Duplicate episode')
        seen.add(eid)
        episode_start = len(units)
        for si, scene in enumerate(e['scenes'], 1):
            language_fields(scene, 'scene')
            if language != 'es':
                heading = source_alias(scene, ('heading_' + language, 'heading', 'title_' + language))
                heading_zh = source_alias(scene, ('heading_zh', 'title_zh'))
            for bi, beat in enumerate(scene['beats'], 1):
                language_fields(beat, 'beat')
                if language != 'es':
                    tone = source_alias(beat, ('tone_' + language, 'delivery_' + language))
                    tone_zh = source_alias(beat, ('tone_zh', 'delivery_zh'))
                    text_zh = source_alias(beat, ('zh', 'text_zh'))
                kind = beat['type']
                if kind not in SPEECH_TYPES | {'action'}:
                    raise ValueError('Unknown adopted beat type: ' + str(kind))
                text = beat.get(language, beat.get('text'))
                if language != 'es' and language in beat and 'text' in beat and beat['text'] != text:
                    raise ValueError('SOURCE_PRODUCTION_TEXT_CONFLICT')
                speaker = beat.get('speaker', '')
                if not isinstance(text, str) or not text.strip():
                    raise ValueError('Empty adopted beat')
                speakers = beat.get('speakers')
                if speakers is not None:
                    if (kind not in ('dialogue', 'offscreen') or not isinstance(speakers, list)
                            or len(speakers) < 2 or any(not isinstance(x, str) or x not in names for x in speakers)
                            or len(set(speakers)) != len(speakers) or speaker not in (None, '', speakers[0])):
                        raise ValueError('SOURCE_JOINT_SPEAKERS_INVALID')
                    speaker = speakers[0]
                if kind in SPEECH_TYPES and speaker not in names:
                    raise ValueError('Unknown speaker in adopted script: ' + str(speaker))
                unit = {'id': 'EP%s_S%02d_B%03d' % (eid, si, bi), 'episode': eid,
                              'scene_id': scene.get('id', 'S%02d' % si),
                              'scene_heading': (heading or '') if language != 'es' else scene.get('heading_es', scene.get('heading', '')),
                              'type': kind, 'speaker': speaker, 'text': text,
                              'source_pointer': '/%s/scenes/%s/beats/%s' % (eid, si, bi)}
                if speakers is not None:
                    unit['speakers'] = list(speakers)
                if language != 'es':
                    unit['production_language'] = language
                reading = {'text_zh': text_zh if language != 'es' else beat.get('zh', beat.get('text_zh')),
                           'episode_title_zh': e.get('title_zh'), 'episode_title_' + language: e.get('title_' + language),
                           'scene_heading_zh': heading_zh if language != 'es' else scene.get('heading_zh', scene.get('title_zh')),
                           'tone_zh': tone_zh if language != 'es' else beat.get('tone_zh', beat.get('delivery_zh')),
                           'tone_' + language: tone if language != 'es' else beat.get('tone_es', beat.get('delivery_es'))}
                for key, value in reading.items() if include_reading else []:
                    if value is not None:
                        if not isinstance(value, str):
                            raise ValueError('Adopted reading field must be text: ' + key)
                        unit[key] = value
                units.append(unit)
        if len(units) == episode_start:
            raise ValueError('SOURCE_EPISODE_EMPTY:' + eid)
    return units


def rebase_refs(value, old_base, new_base, *, _audio_file=False):
    value = copy.deepcopy(value)
    if isinstance(value, dict):
        if 'path' in value and 'sha256' in value:
            # Audio file registration is a reference fact; writing must not probe its target.
            audio_path = _audio_file or audio_reference_path(value)
            p = Path(os.path.abspath(Path(old_base) / value['path'])) if audio_path else resolve(value, old_base)
            try:
                value['path'] = Path(__import__('os').path.relpath(p, Path(new_base).resolve())).as_posix()
            except ValueError:
                value['path'] = str(p)
        for k, v in list(value.items()):
            if k != 'path':
                value[k] = rebase_refs(v, old_base, new_base,
                                       _audio_file=value.get('kind') == 'audio' and k == 'file')
    elif isinstance(value, list):
        value = [rebase_refs(v, old_base, new_base) for v in value]
    return value


def rebase_image_inputs(rows, old_base, new_base):
    validate_image_inputs(rows)
    result = []
    for row in rows:
        path = os.path.abspath(os.path.join(str(old_base), row['path']))
        try:
            path = Path(os.path.relpath(path, str(Path(new_base).resolve()))).as_posix()
        except ValueError:
            pass
        result.append({'kind': row['kind'], 'path': path})
    return result


def _received_review_containers(items):
    # Missing/null inventory reviews mean unreviewed, never adopted or inspected.
    # Keep non-null invalid shapes so ordinary validation still reports them.
    return [dict(item, reviews={}) if isinstance(item, dict)
            and item.get('reviews') is None else item for item in items]


def receive_assets(path, root, expected_id=None, *, raw=None):
    raw = load(path) if raw is None else raw
    raw = asset_rebind.normalize_export(raw)
    if raw.get('protocol') == 'drama-flow/1' and 'resources' in raw:
        if raw.get('mode') not in {'trial', 'production'}:
            raise ValueError('Upstream handoff needs explicit trial/production facts')
        if expected_id and raw.get('project_id') != expected_id:
            raise ValueError('Asset project mismatch; use actual project identity')
        if 'unassigned_images' in raw['resources']:
            validate_unassigned_images(raw['resources']['unassigned_images'])
        if 'image_inputs' in raw['resources']:
            validate_image_inputs(raw['resources']['image_inputs'])
        resources = rebase_refs(raw['resources'], Path(path).resolve().parent, root)
        upstream = {'project_id': raw.get('project_id'),
            'mode': raw.get('mode'), 'asset_intake': resources.get('asset_intake'),
            'requirements': resources.get('requirements', []),
            'source_report': raw.get('report'), 'native_binding_verified': False}
        if 'prompt_retained_visuals' in raw['resources']:
            upstream['retained_visuals']=rebase_refs(raw['resources']['prompt_retained_visuals'],Path(path).resolve().parent,root)
        if 'prompt_pending_images' in raw['resources']:
            upstream['planned_pending_images']=raw['resources']['prompt_pending_images']
        if 'unassigned_images' in resources:
            validate_unassigned_images(resources['unassigned_images'])
            upstream['unassigned_images'] = resources['unassigned_images']
            upstream['unassigned_project_identity'] = 'declared_match' if expected_id and raw.get('project_id') == expected_id else 'unknown'
        if 'image_inputs' in raw['resources']:
            upstream['image_inputs'] = rebase_image_inputs(raw['resources']['image_inputs'], Path(path).resolve().parent, root)
            upstream['image_inputs_project_identity'] = 'declared_match' if expected_id and raw.get('project_id') == expected_id else 'unknown'
        return _received_review_containers(resources.get('items', [])), upstream
    if raw.get('protocol') == 'prompt-assets/1' and isinstance(raw.get('items'), list):
        declared_id = raw.get('project_id')
        if declared_id is not None and not isinstance(declared_id, str):
            raise ValueError('Asset project_id must be text or omitted')
        if expected_id and isinstance(declared_id, str) and declared_id.strip() and declared_id != expected_id:
            raise ValueError('Asset project mismatch; use actual project identity')
        upstream = {'provider': 'user-inventory', 'native_binding_verified': False}
        if 'unassigned_images' in raw:
            validate_unassigned_images(raw['unassigned_images'])
            rows = rebase_refs(raw['unassigned_images'], Path(path).resolve().parent, root)
            validate_unassigned_images(rows)
            upstream['unassigned_images'] = rows
            upstream['unassigned_project_identity'] = 'declared_match' if expected_id and declared_id == expected_id else 'unknown'
        if 'image_inputs' in raw:
            upstream['image_inputs'] = rebase_image_inputs(raw['image_inputs'], Path(path).resolve().parent, root)
            upstream['image_inputs_project_identity'] = 'declared_match' if expected_id and declared_id == expected_id else 'unknown'
        return _received_review_containers(rebase_refs(raw['items'], Path(path).resolve().parent, root)), upstream
    raise ValueError('Not a supported asset handoff or explicit user inventory')


def upstream_fact_errors(project, resources, expected_items, expected_upstream, root):
    local_by_id={r.get('id'):r for r in resources.get('items',[]) if isinstance(r,dict)}
    errors=[]
    for expected in expected_items:
        local=copy.deepcopy(local_by_id.get(expected.get('id')))
        if column_contract.enabled(project) and isinstance(local,dict):
            for key in ('anchors','embedded_environment'):
                if key not in expected:local.pop(key,None)
        if rebase_refs(local,root,root)!=rebase_refs(expected,root,root):
            errors.append(('UPSTREAM_FACT_REWRITTEN',str(expected.get('id'))))
    if rebase_refs(resources.get('upstream'),root,root)!=rebase_refs(expected_upstream,root,root):
        errors.append(('UPSTREAM_STATUS_REWRITTEN',))
    return errors


def prompt_target_episodes(project):
    targets = project.get('target_episodes')
    if not isinstance(targets, list) or not targets:
        raise ValueError('INTAKE_TARGET_EPISODES_REQUIRED')
    try:
        normalized = [ep(value) for value in targets]
    except ValueError as exc:
        raise ValueError('INTAKE_TARGET_EPISODES_INVALID') from exc
    if len(normalized) != len(set(normalized)):
        raise ValueError('INTAKE_TARGET_EPISODES_DUPLICATE')
    return set(normalized)


def require_prompt_episode(project, episode):
    try:
        normalized = ep(episode)
    except ValueError as exc:
        raise ValueError('INTAKE_EPISODE_INVALID') from exc
    if normalized not in prompt_target_episodes(project):
        raise ValueError('INTAKE_EPISODE_OUTSIDE_TARGET:' + normalized)
    return normalized


def prompt_intake_dependency(project, base):
    reference = project.get('workflow_intake')
    if reference is None:
        reference = project.get('sources', {}).get('workflow_intake')
    if not isinstance(reference, dict) or not reference.get('path') or not reference.get('sha256'):
        raise ValueError('INTAKE_RECORD_REQUIRED')
    return {resolve(reference, base): reference['sha256'].lower()}


def require_prompt_intake(project, base, source=None, *, external_dependencies=None):
    import workflow_intake
    if source is None:
        sources = project.get('sources', {})
        source_ref = sources.get('novel') or sources.get('script')
        if not source_ref:
            raise ValueError('INTAKE_SOURCE_REQUIRED')
        source = resolve(source_ref, base)
    record = workflow_intake.load_intake(project, base)
    workflow_intake.require_action(project, base, 'prompt', expected_source=source)
    production = workflow_intake.production_episodes(record)
    if production is not None:
        try:
            allowed = [ep(value) for value in production]
        except ValueError as exc:
            raise ValueError('INTAKE_PRODUCTION_EPISODES_INVALID') from exc
        if len(allowed) != len(set(allowed)):
            raise ValueError('INTAKE_PRODUCTION_EPISODES_DUPLICATE')
        if not prompt_target_episodes(project) <= set(allowed):
            raise ValueError('INTAKE_TARGET_EPISODES_OUTSIDE_PRODUCTION')
    if record.get('localization', {}).get('production_language') != production_language(project):
        raise ValueError('INTAKE_PRODUCTION_LANGUAGE_CONFLICT')
    handoff_keys = ('extraction_handoff', 'adaptation_handoff', 'localization_handoff')
    if record.get('source_kind') not in ('script', 'novel') and any(k in project.get('sources', {}) for k in handoff_keys):
        raise ValueError('INTAKE_TEXT_HANDOFF_SOURCE_KIND_INVALID')
    if record.get('source_kind') in ('script', 'novel'):
        intake_base = getattr(record, 'base', base)
        role = next((row.get('role') for row in record.get('sources', [])
                     if workflow_intake.file_ref(row, intake_base) == Path(source).resolve()), None)
        if record.get('source_kind') == 'novel' and project.get('novel_source'):
            novel_parallel.validate_project(sys.modules[__name__], project, base)
        mode = record['localization']['mode']
        sources = project.get('sources', {})
        present = {key for key in ('extraction_handoff', 'adaptation_handoff', 'localization_handoff') if key in sources}
        if role != 'primary' or mode == 'adapt' or present:
            if record.get('source_kind') == 'novel' and mode != 'adapt':
                raise ValueError('INTAKE_NOVEL_BINDING_REQUIRED')
            allowed = {'preserve': {'extraction_handoff', 'localization_handoff'},
                       'not_applicable': {'extraction_handoff'}, 'adapt': {'adaptation_handoff'},
                       'relocate': {'localization_handoff'}}.get(mode, set())
            if len(present) != 1 or not present <= allowed:
                raise ValueError('INTAKE_TEXT_HANDOFF_REQUIRED_OR_CONFLICT')
            field = next(iter(present))
            ref_value = sources[field]
            handoff = workflow_intake.file_ref(ref_value, base)
            project_path = Path(base).resolve() / 'project.json'
            if not project_path.is_file():
                raise ValueError('INTAKE_PROJECT_PATH_REQUIRED')
            stored = load(project_path)
            if stored.get('project_id') != project.get('project_id') or stored.get('workflow_intake') != project.get('workflow_intake'):
                raise ValueError('INTAKE_PROJECT_CHANGED')
            if external_dependencies is None:
                from runtime_config import handoff_dependencies
                external_dependencies = handoff_dependencies()
            if digest(external_dependencies['resolver']) != external_dependencies['resolver_sha256']:
                raise ValueError('SKILLS_ROOT_RESOLVER_CHANGED')
            validator_path = external_dependencies['validator']
            shared_helper = external_dependencies['shared']
            local_helper = Path(__file__).with_name('workflow_intake.py')
            if not validator_path.is_file():
                raise ValueError('INTAKE_TEXT_VALIDATOR_UNAVAILABLE')
            if not shared_helper.is_file() or digest(shared_helper) != digest(local_helper):
                raise ValueError('INTAKE_SHARED_HELPER_MISMATCH')
            import importlib.util
            spec = importlib.util.spec_from_file_location('prompt_unified_text', validator_path)
            if not spec or not spec.loader:
                raise ValueError('INTAKE_TEXT_VALIDATOR_UNAVAILABLE')
            validator = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(validator)
            if field == 'extraction_handoff':
                checked = validator.validate_extraction(project_path, handoff, 'prompt')
            elif field == 'adaptation_handoff':
                checked = validator.validate_text(project_path, handoff, 'script', 'prerequisite', 'analyze')
            else:
                checked = validator.validate_text(project_path, handoff, 'localization', 'prerequisite', 'analyze')
            if (checked.get('status') != 'PASS' or Path(checked.get('output_path', '')).resolve() != Path(source).resolve()
                    or checked.get('output_sha256') != digest(source)):
                raise ValueError('INTAKE_HANDOFF_OUTPUT_MISMATCH')
    return record


def bind_intake(project_path, intake_path, extraction_handoff=None, adaptation_handoff=None, localization_handoff=None):
    import workflow_intake
    p, project, rp, resources, bp, batch = read_task(project_path)
    candidate = copy.deepcopy(project)
    candidate['workflow_intake'] = ref(intake_path, p.parent)
    handoffs = (('extraction_handoff', extraction_handoff), ('adaptation_handoff', adaptation_handoff), ('localization_handoff', localization_handoff))
    if any(path is not None for _, path in handoffs):
        for field, _ in handoffs: candidate.setdefault('sources', {}).pop(field, None)
    for field, path in handoffs:
        if path is not None: candidate.setdefault('sources', {})[field] = ref(path, p.parent)
    record = workflow_intake.load_intake(candidate, p.parent)
    source = resolve(candidate['sources'].get('novel') or candidate['sources']['script'], p.parent)
    workflow_intake.validate_intake(record, base=p.parent, expected_project_id=project['project_id'], expected_source=source)
    if record.get('localization', {}).get('production_language') != production_language(project):
        raise ValueError('INTAKE_PRODUCTION_LANGUAGE_CONFLICT')
    save_task(p, candidate, rp, resources, bp, batch)
    return {'status': 'INTAKE_BOUND_NOT_AUTHORIZATION', 'project': str(p)}


def speech_output_question(out):
    if outside(out).exists():
        raise ValueError('New task directory required; refusing overwrite')
    return {
        'status': 'SPEECH_OUTPUT_CHOICE_REQUIRED',
        'question': '这部剧的旁白怎么做？',
        'choices': [
            {'value': DIALOGUE_ONLY, 'label': '旁白单独后配（视频只出对白）'},
            {'value': GENERATED_SPEECH, 'label': '旁白随视频生成'},
        ],
    }


def init_task(out, project_id, script, names, assets, decision, episodes=None, *, language=None, code_scheme='compact/1', intake_path=None, extraction_handoff=None, adaptation_handoff=None, localization_handoff=None, speech_output=None, preset=None):
    if speech_output is None:
        return speech_output_question(out)
    language = production_language({'production_language': language})
    root = outside(out)
    if root.exists():
        raise ValueError('New task directory required; refusing overwrite')
    preset_doc = preset_get(preset, language=language) if preset is not None else None
    if intake_path is not None:
        import workflow_intake
        intake_ref = ref(intake_path, root)
        record = workflow_intake.load_intake({'workflow_intake': intake_ref}, root)
        workflow_intake.validate_intake(record, base=root, expected_project_id=project_id)
        if record.get('localization', {}).get('production_language') != language:
            raise ValueError('INTAKE_PRODUCTION_LANGUAGE_CONFLICT')
    name_table = load(names)
    if not isinstance(name_table, dict) or not name_table:
        raise ValueError('names JSON object required')
    for identity, entry in name_table.items():
        if not isinstance(entry, dict) or not entry.get('name'):
            raise ValueError('Explicit identity-to-name mapping required: ' + identity)
    units = normalize_script(load(script), name_table, language=language)
    target = [ep(x) for x in episodes] if episodes else list(dict.fromkeys(x['episode'] for x in units))
    if len(target) != len(set(target)) or set(target) - {u['episode'] for u in units}:
        raise ValueError('Unknown or duplicate target episode')
    external_narration = dialogue_only({'config': {'speech_output': speech_output}})
    items, upstream = receive_assets(assets, root, project_id)
    video_speakers = {identity for u in units if u['type'] in DIALOGUE_TYPES and u['episode'] in target
                      for identity in speaker_ids(u)}
    routes = []
    for identity in dict.fromkeys(identity for u in units if u['type'] in SPEECH_TYPES and u['episode'] in target for identity in u.get('speakers', [u['speaker']])):
        modes = sorted({u['type'] for u in units if identity in speaker_ids(u) and u['type'] in SPEECH_TYPES})
        if external_narration and identity not in video_speakers:
            routes.append({'id': 'voice_' + identity, 'entity_id': identity, 'code': None,
                           'state': 'described', 'resource_id': None, 'modes': modes,
                           'description': name_table[identity].get('voice') or '采用台本指定的本人声线，后配',
                           'design': {'mode': 'description_only'}})
            continue
        existing = [i for i in items if i.get('kind') == 'audio' and i.get('entity_id') == identity and i.get('selection') == 'adopted']
        known=existing_voice_codes({'items':items},identity)
        code = existing[0].get('code') if len(existing) == 1 else (next(iter(known)) if len(known)==1 else None)
        routes.append({'id': 'voice_' + identity, 'entity_id': identity, 'code': code,
                       'state': 'available' if len(existing) == 1 else ('pending' if code else 'unclassified'),
                       'resource_id': existing[0]['id'] if len(existing) == 1 else None,
                       'modes': modes,
                       'description': name_table[identity].get('voice', ''),
                       'note': '' if len(existing) == 1 else ('保留已有音频代号；候选文件的时长、听审与采用继续待核' if code else '先核图片代号与全剧按段盘点，再分流单段声色或反复人物样本；未选择个人Audio')})
    sources = {role: ref(p, root) for role, p in [('script', script), ('names', names), ('assets', assets), ('decision', decision)]}
    for field, path in (('extraction_handoff', extraction_handoff), ('adaptation_handoff', adaptation_handoff), ('localization_handoff', localization_handoff)):
        if path is not None: sources[field] = ref(path, root)
    resources = {'protocol': PROTOCOL, 'project_id': project_id, 'items': items,
                 'upstream': upstream, 'voice_routes': routes, 'pending_images': copy.deepcopy(upstream.get('planned_pending_images', []))}
    batch = {'protocol': PROTOCOL, 'project_id': project_id, 'story_units': units,
             'segments': [], 'readings': {}, 'reviews': {}, 'issues': [], 'change_control': {'mode': 'initial'}}
    project = {'protocol': PROTOCOL, 'project_id': project_id, 'sources': sources,
               'workflow_contract_version': VERSION,
               'distinct_shot_contract': prompt_presentation.DISTINCT_SHOT_CONTRACT,
               'speech_presentation_contract': prompt_presentation.A_STYLE_CONTRACT,
               'target_episodes': target, 'visual_code_scheme': code_scheme, 'adoption': {'version': '', 'basis': ''},
               'config': {'language': '', 'setting': '', 'frame': '9:16', 'speech_output': speech_output,
                          'fixed_opening': prompt_presentation.UNIFIED_OPENING, 'presentation_version': 3,
                          'continuation_display_version': 2,
                          'wide_shot_contract': 'ordinary-wide/1', 'shot_design_contract': shot_design.CONTRACT,
                          'shot_min': 0.5, 'shot_max': 2.0, 'segment_max': 30.0,
                          'timing_profile': 'fast-narration/2', 'visual_rhythm_profile': 'tension/1',
                          'target_readers': [], 'collaboration': 'required',
                          'sound_decision_contract': {'protocol': sound_decisions.PROTOCOL, 'scope': {'type': 'task'}},
                          'speech_coverage_contract': quality_contract.COVERAGE_PROTOCOL,
                          'camera_policy': {'project_id': project_id, 'status': 'pending', 'max_seconds': None, 'reviewer': '', 'reason': '', 'source': None}},
               'permissions': ['write_prompts', 'export_files']}
    project['narration_cue_contract'] = prompt_presentation.SEQUENTIAL_CUE_CONTRACT
    if intake_path is not None:
        project['workflow_intake'] = intake_ref
    if code_scheme == 'compact/1':
        project['asset_scope_contract'] = 'consumer/1'
    project['production_language'] = language
    if preset_doc is not None:
        preset_receipt = _set_preset_config(project, preset_doc, write_changes=True)
    root.mkdir(parents=True)
    try:
        # Relative source references are resolved from the new task directory.
        resources['code_design'] = code_template(project, resources, root)
    except Exception:
        root.rmdir()
        raise
    for folder in ('downloads', 'work', 'outputs'):
        (root / folder).mkdir()
    write(root / 'batch.json', batch)
    write(root / 'resources.json', resources)
    project['batch'] = ref(root / 'batch.json', root)
    project['resources'] = ref(root / 'resources.json', root)
    write(root / 'project.json', project)
    receipt = {'status': 'INITIALIZED_NOT_READY', 'project': str(root / 'project.json'),
            'notes': ['First review picture-to-code design; then inventory appearances by segment and design voices before writing shots. Proposals/pending audio are not adopted media.']}
    return {'init': receipt, 'preset': preset_receipt} if preset_doc is not None else receipt


def read_task(p):
    p=Path(p).resolve()
    with batch_runtime.task_lock(p.parent):
        batch_runtime.recover_task(sys.modules[__name__],p.parent)
        project=load(p)
        rp,bp=resolve(project['resources'],p.parent),resolve(project['batch'],p.parent)
        if rp!=p.parent/'resources.json' or bp!=p.parent/'batch.json':
            raise ValueError('Task containers must be task-local resources.json and batch.json; upstream containers are read-only')
        return p,project,rp,load(rp),bp,load(bp)

def save_task(p, project, rp, resources, bp, batch):
    outside(p)
    batch_runtime.save_containers(sys.modules[__name__],p,project,rp,resources,bp,batch)

def register_read(p, rule, excerpt, application):
    routes = ROUTES | DESIGN_ROUTES
    if rule not in routes:
        raise ValueError('Unknown read route')
    source = PACKAGE / routes[rule]
    text = source.read_text(encoding='utf-8-sig')
    if len(excerpt.strip()) < 8 or excerpt not in text or not application.strip():
        raise ValueError('Exact meaningful excerpt from the actual routed file and application required')
    p, project, rp, resources, bp, batch = read_task(p)
    batch['readings'][rule] = {'sha256': digest(source), 'excerpt': excerpt, 'application': application}
    save_task(p, project, rp, resources, bp, batch)
    return {'status': 'READ_RECEIPT_RECORDED_NOT_COMPREHENSION', 'rule': rule}


def snapshot(p, segment_id=None, scope=None):
    """Current bytes and declared content, split by what the digest is allowed to cover.

    `semantic`     facts/inputs/adopted bytes; drives fingerprints and review staleness.
    `presentation` rendered wording (RENDER_VERSION + per-segment text hashes); drives export dirtiness.
    `rules`        tool/rule bytes plus read receipts; policy identity, never a content verdict.
    `legacy`       the pre-1.6 composition, kept so 1.5.* tasks behave exactly as before.
    Default scope follows project.workflow_contract_version (1.6.* -> semantic, else legacy).
    """
    p, project, rp, resources, bp, batch = read_task(p)
    controller_image_requirements(dict(project, _path=str(p)), resources)
    split = split_signatures(project)
    if scope is None:
        scope = 'semantic' if split else 'legacy'
    if scope not in SCOPES:
        raise ValueError('SNAPSHOT_SCOPE_UNKNOWN: ' + str(scope))
    segments = batch.get('segments', [])
    if segment_id:
        return batch_runtime.local_snapshot(sys.modules[__name__],p,segment_id,scope=scope)
    if scope == 'presentation':
        project['_path'] = str(p)
        return presentation_subject(project, resources, batch, segments)
    used = set(rid for s in segments for rid in segment_resource_ids(s))
    all_boundary_contexts=boundary_speech_context(batch)
    boundary_contexts={s['id']:all_boundary_contexts[s['id']] for s in segments if s['id'] in all_boundary_contexts}
    voices = set(vid for s in segments for sh in s.get('shots', []) for sp in sh.get('speech', []) for vid in voice_ids(sp))
    voices.update(vid for context in boundary_contexts.values() for row in (context.get('previous'),context.get('following')) if row for vid in voice_ids(row) if vid)
    selected_routes = [v for v in resources.get('voice_routes', []) if v.get('id') in voices]
    used.update(v['resource_id'] for v in selected_routes if v.get('resource_id'))
    names = load(resolve(project['sources']['names'],p.parent))
    files = []
    def collect(obj, base):
        if isinstance(obj, dict):
            if 'path' in obj and 'sha256' in obj:
                if audio_reference_path(obj):
                    q = Path(os.path.abspath(Path(base) / obj['path']))
                    files.append((str(q), 'reference_only', obj['sha256']))
                else:
                    q = resolve(obj, base)
                    files.append((str(q), digest(q) if q.is_file() else None, obj['sha256']))
            for v in obj.values():
                collect(v, base)
        elif isinstance(obj, list):
            for v in obj:
                collect(v, base)
    collect(project.get('sources', {}), p.parent)
    files.extend(remake_contract.referenced_files(project, p.parent))
    collect(project.get('quality_reference', {}), p.parent)
    collect(project.get('config',{}).get('camera_policy',{}),p.parent)
    collect(batch.get('change_control',{}),p.parent)
    files.extend(segment_patch.referenced_files(batch.get('change_control',{}), p.parent))
    all_sentence_reviews=batch.get('sentence_boundary_reviews',{})
    if not isinstance(all_sentence_reviews,dict):all_sentence_reviews={}
    sentence_reviews={s['id']:all_sentence_reviews[s['id']] for s in segments if s['id'] in all_sentence_reviews}
    collect(sentence_reviews,p.parent)
    collect([seg.get('speech_sentence_reviews', []) for seg in segments], p.parent)
    collect([sh for seg in segments for sh in seg.get('shots',[])],p.parent)
    collect([seg.get('continuation',{}).get('handoff',{}) for seg in segments],p.parent)
    observation_ref=project.get('sources',{}).get('observations')
    if observation_ref and resolve(observation_ref,p.parent).is_file():
        observations=load(resolve(observation_ref,p.parent))
        used_facts={sh.get('source_fact_id') for seg in segments for sh in seg.get('shots',[])}
        collect([row for row in observations.get('items',[]) if row.get('id') in used_facts],resolve(observation_ref,p.parent).parent)
    items = [x for x in effective_items(resources) if x.get('id') in used]
    collect([item for item in items if item.get('kind') != 'audio'], rp.parent)
    collect([s['continuation'] for s in segments
             if s.get('continuation', {}).get('use') is True
             and s['continuation'].get('status') == 'adopted'], p.parent)
    source_files = files
    rule_files = []
    if scope in ('rules', 'legacy'):
        for q in [Path(__file__), Path(__file__).with_name('workflow_contract.py'), Path(__file__).with_name('workflow_intake.py'), Path(__file__).with_name('production_contract.py'), Path(__file__).with_name('handoff_contract.py'), Path(__file__).with_name('batch_runtime.py'), Path(__file__).with_name('quality_contract.py'), Path(__file__).with_name('column_contract.py'), Path(__file__).with_name('segment_patch.py'), Path(__file__).with_name('fixed_export.py'), Path(__file__).with_name('reference_text.py'), Path(__file__).with_name('text_contract.py'), Path(__file__).with_name('attempt_evidence.py'), Path(__file__).with_name('remake_contract.py'), Path(__file__).with_name('novel_parallel.py'), Path(__file__).with_name('image_naming.py'), Path(__file__).with_name('asset_rebind.py'), PACKAGE / 'SKILL.md', PACKAGE / 'assets/write-plan.md'] + [PACKAGE / r for r in ROUTES.values()]:
            value = digest(q)
            rule_files.append((str(q.relative_to(PACKAGE)), value, value))
    if scope in ('rules', 'legacy'):
        rule_files.extend((name, value, value) for name, value in design_rule_digests(project))
    rules = {'files': rule_files, 'readings': batch.get('readings'),
             'check_version': project_check_version(project), 'render_version': RENDER_VERSION}
    body = {'project': {k: v for k, v in project.items() if k not in ('resources', 'batch')},
            'units': batch.get('story_units'), 'segments': segments, 'routes': selected_routes,
            'items': items, 'pending_images': resources.get('pending_images'),
            'code_design': resources.get('code_design'), 'appearances': batch.get('appearances'),
            'identity_conflicts': resources.get('identity_conflicts', []), 'change_control': batch.get('change_control'), 'public_claims': batch.get('public_claims'),
            'sentence_boundary_reviews':sentence_reviews,
            'nearest_speech_contexts':boundary_contexts,
            'upstream': resources.get('upstream'), 'readings': batch.get('readings'), 'actual_bytes': source_files + rule_files}
    if scope != 'rules' and 'unassigned_images' in resources.get('upstream', {}):
        body['unassigned_image_current'] = unassigned_image_inventory(resources, p.parent)
    if scope != 'rules' and 'image_inputs' in resources.get('upstream', {}):
        body['image_inputs_current'] = image_input_snapshot(resources, p.parent)
    if 'construction_contract' in batch:
        body['construction_contract'] = batch['construction_contract']
        if batch['construction_contract'] in CONSTRUCTION_CONTRACTS:
            body['sound_contexts'] = {s['id']: segment_sound_context(project, batch, s) for s in segments}
    if scope == 'legacy':
        return object_hash(body)
    if scope == 'rules':
        return object_hash(rules)
    semantic = {k: v for k, v in body.items() if k != 'readings'}
    semantic['actual_bytes'] = source_files
    return object_hash(semantic)


def _policy_skill_digest(path):
    """Ignore only unambiguous release metadata values in split policy identity."""
    raw = path.read_bytes()
    def raw_digest():
        return hashlib.sha256(raw).hexdigest()
    try:
        lines = raw.decode('utf-8').splitlines(keepends=True)
    except UnicodeDecodeError:
        return raw_digest()
    if not lines or lines[0].rstrip('\r\n') != '---':
        return raw_digest()
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip('\r\n') == '---'), None)
    if end is None:
        return raw_digest()
    if any(re.match(r'^<<\s*:', line) for line in lines[1:end]):
        return raw_digest()
    metadata = [i for i in range(1, end) if re.match(r'^(?:metadata|["\']metadata["\'])\s*:', lines[i])]
    if len(metadata) != 1 or lines[metadata[0]].rstrip('\r\n') != 'metadata:':
        return raw_digest()
    start = metadata[0] + 1
    stop = next((i for i in range(start, end) if lines[i].strip()
                 and not lines[i].startswith((' ', '\t', '#'))), end)
    # Reject ambiguous YAML keys, indentation, merges and non-scalar values.
    if any(re.match(r'^\s*<<\s*:', line) or '\t' in line[:len(line)-len(line.lstrip())]
           for line in lines[start:stop]):
        return raw_digest()
    found = {}
    key_pattern = re.compile(r'^  ["\']?(version|revision)["\']?\s*:')
    scalar_pattern = re.compile(r'^(  (version|revision):[ ]*)("[^"\r\n]*"|\'[^\'\r\n]*\'|[A-Za-z0-9][A-Za-z0-9._-]*)([ ]*(?:\#[^\r\n]*)?)(\r?\n)?$')
    for i in range(start, stop):
        line = lines[i]
        if not key_pattern.match(line):
            continue
        match = scalar_pattern.fullmatch(line)
        if not match or match.group(2) in found:
            return raw_digest()
        scalar = match.group(3)
        value = scalar[1:-1] if scalar.startswith(('"', "'")) else scalar
        if (match.group(2) == 'version' and not re.fullmatch(r'\d+(?:\.\d+)+(?:[-+][A-Za-z0-9._-]+)?', value)
                or match.group(2) == 'version' and not scalar.startswith(('"', "'")) and re.fullmatch(r'\d+\.\d+', value)
                or match.group(2) == 'revision' and not re.fullmatch(r'[1-9]\d*', value)):
            return raw_digest()
        found[match.group(2)] = i
        lines[i] = match.group(1) + '"<release-metadata>"' + match.group(4) + (match.group(5) or '')
    if set(found) != {'version', 'revision'}:
        return raw_digest()
    return hashlib.sha256(''.join(lines).encode('utf-8')).hexdigest()


def project_check_version(project):
    if (project.get('config', {}).get('timing_profile') == 'fast-narration/2' or
            project.get('narration_cue_contract') == prompt_presentation.SEQUENTIAL_CUE_CONTRACT):
        return CHECK_VERSION
    if shot_design.enabled(project):
        return 157
    return 148 if prompt_presentation.distinct_shots(project) else 147


def design_rule_digests(project):
    if not shot_design.enabled(project):
        return []
    return [(name, digest(PACKAGE / name)) for name in
            (*DESIGN_ROUTES.values(), 'scripts/shot_design.py', 'scripts/visual_rhythm.py', 'scripts/segment_review.py')]


def policy_identity(project):
    """Policy bytes that legitimately invalidate reviews/ledgers (docs, not renderer code).

    1.6.* keeps code bytes out of the policy digest: wording-only code changes must not
    invalidate signed judgments, while RENDER_VERSION/CHECK_VERSION record deliberate
    contract changes. 1.5.* keeps the exact legacy order and membership.
    """
    if split_signatures(project):
        rows = [(q.relative_to(PACKAGE).as_posix(), _policy_skill_digest(q) if q == PACKAGE / 'SKILL.md' else digest(q)) for q in
                [PACKAGE / 'SKILL.md', PACKAGE / 'assets/write-plan.md'] + [PACKAGE / r for r in ROUTES.values()]]
        rows.extend(design_rule_digests(project))
        return rows + [('CHECK_VERSION', project_check_version(project))] + ([] if column_contract.enabled(project) else [('RENDER_VERSION', RENDER_VERSION)])
    paths = [PACKAGE / 'SKILL.md', PACKAGE / 'assets/write-plan.md', Path(__file__),
             Path(__file__).with_name('batch_runtime.py'), Path(__file__).with_name('workflow_contract.py'),
             Path(__file__).with_name('production_contract.py'), Path(__file__).with_name('handoff_contract.py'),
             Path(__file__).with_name('quality_contract.py'), Path(__file__).with_name('prompt_presentation.py'),
             Path(__file__).with_name('sentence_projection.py')] + [PACKAGE / x for x in ROUTES.values()]
    return [(q.relative_to(PACKAGE).as_posix(), digest(q)) for q in paths]



CONTINUITY_DOMAINS = ('position', 'axis', 'gaze', 'hands', 'continuity', 'codes')


def shot_key(segment, index):
    return '%s/shot%02d' % (segment['id'], index + 1)


def shot_bindings(resources, names, shot):
    """Exact selected entity/state/version/code facts; no guess from similar names."""
    items = {r['id']: r for r in effective_items(resources)}
    items.update({r['id']: dict(r, file=None, selection='pending') for r in resources.get('pending_images', [])})
    routes = {r['id']: r for r in resources.get('voice_routes', [])}
    rows = []
    for rid in shot_context_ids(shot):
        item = items.get(rid)
        if not item: continue
        rows.append({'role': 'visual' if rid in shot.get('resource_ids',[]) else 'context', 'entity_id': item.get('entity_id'), 'kind': item.get('kind'),
                     'code': item.get('code'), 'state_id': item.get('state_id'), 'version': item.get('version'),
                     'resource_id': rid, 'selection': item.get('selection'),
                     'usage_note': shot.get('state_usage', {}).get(rid), **resource_reference_forms(names,item)})
    for identity in shot.get('visible_ids', []):
        if not any(r['role']=='visual' and r['entity_id'] == identity and r['kind'] in ('character', 'animal') for r in rows):
            description = names.get(identity, {}).get('direct_description')
            if description:
                rows.append({'role': 'visual', 'entity_id': identity, 'kind': 'character',
                             'code': description.split()[0], 'state_id': None, 'version': None,
                             'resource_id': None, 'selection': 'described',
                             **reference_text.visual_reference_forms(names[identity])})
    for vid in dict.fromkeys(vid for sp in shot.get('speech', []) for vid in voice_ids(sp)):
        voice = routes.get(vid)
        if not voice: continue
        item = items.get(voice.get('resource_id'), {})
        rows.append({'role': 'voice', 'entity_id': voice.get('entity_id'), 'kind': 'audio',
                     'code': voice.get('code'), 'state_id': item.get('state_id'), 'version': item.get('version'),
                     'resource_id': voice.get('resource_id'), 'selection': voice.get('state')})
    return sorted(rows, key=lambda r: (r['role'], str(r['entity_id']), str(r['code']), str(r['resource_id'])))


def continuity_targets(project_path):
    """Fresh review subjects for each shot, segment boundary and selected tail-frame source."""
    p, project, rp, resources, bp, batch = read_task(project_path)
    split = split_signatures(project)
    names = load(resolve(project['sources']['names'], p.parent))
    project['_path'] = str(p)
    rendered_segments = {id(seg): render_segment(project, resources, batch, seg) for seg in batch.get('segments', [])}
    rendered = {id(sh): rendered_segments[id(seg)] for seg in batch.get('segments', []) for sh in seg.get('shots', [])}
    by_segment = {s['id']: s for s in batch.get('segments', [])}
    owners={id(sh):seg for seg in batch.get('segments',[]) for sh in seg.get('shots',[])}
    incoming={id(seg): handoff_data(project,resources,batch,seg) for seg in batch.get('segments',[])}
    def bindings_for(shot):
        if shot is None:return []
        context=owners[id(shot)].get('context_resource_ids',[])
        merged=dict(shot,context_resource_ids=list(dict.fromkeys(shot.get('context_resource_ids',[])+context)))
        result=shot_bindings(resources,names,merged)
        result += [{'role':'historical_context','entity_id':r.get('entity_id'),'kind':r['kind'],
                    'code':r['code'],'state_id':r.get('state_id'),'version':r.get('version'),
                    'resource_id':r.get('resource_id'),'selection':r.get('status')}
                   for r in incoming[id(owners[id(shot)])]['rows']]
        return result
    targets, previous, previous_segment = [], None, None
    flat=[sh for seg in batch.get('segments',[]) for sh in seg.get('shots',[])]
    successor={id(sh):flat[i+1] if i+1<len(flat) else None for i,sh in enumerate(flat)}
    observation_ref=project.get('sources',{}).get('observations')
    observation_rows={}
    if observation_ref and resolve(observation_ref,p.parent).is_file():
        observation_rows={row.get('id'):row for row in load(resolve(observation_ref,p.parent)).get('items',[]) if isinstance(row,dict)}
    source_units={u['id']:u for u in batch.get('story_units',[])}
    visual_items={r['id']:r for r in effective_items(resources)+resources.get('pending_images',[])}
    header_scopes={id(seg):visual_reference_scope(names,visual_items,seg) for seg in batch.get('segments',[])}
    speech_contexts=boundary_speech_context(batch)
    sentence_reviews=batch.get('sentence_boundary_reviews',{})
    if not isinstance(sentence_reviews,dict):sentence_reviews={}
    def target(key, current, previous, segment, paired=False):
        has_previous = previous is not None
        has_next = paired and successor.get(id(current)) is not None
        fields = {}
        for prefix, shot in [('current', current), ('previous', previous), ('next',successor.get(id(current)) if paired else None)]:
            if shot is None: continue
            for field in ('transition', 'framing', 'camera', 'space', 'picture', 'sfx'):
                fields[prefix + '.' + field] = shot.get(field, '')
            fields[prefix + '.purpose'] = shot.get('purpose', '')
            fields[prefix + '.duration'] = json.dumps(shot.get('duration'), ensure_ascii=False)
            if 'action_seconds' in shot:
                fields[prefix + '.action_seconds'] = json.dumps(shot['action_seconds'], ensure_ascii=False)
            fields[prefix + '.speech'] = json.dumps([
                dict(sp, source_unit=source_units.get(sp.get('unit_id'), {}))
                for sp in shot.get('speech', [])], ensure_ascii=False, sort_keys=True)
            fields[prefix + '.source_actions'] = json.dumps([
                source_units.get(uid, {'id':uid}) for uid in shot.get('action_ids', [])
            ], ensure_ascii=False, sort_keys=True)
            if 'source_context_ids' in shot:
                fields[prefix + '.source_context'] = json.dumps([
                    source_units.get(uid, {'id':uid}) for uid in shot['source_context_ids']
                ], ensure_ascii=False, sort_keys=True)
            if 'source_literal_spans' in shot:
                fields[prefix + '.source_literals'] = json.dumps(shot['source_literal_spans'], ensure_ascii=False, sort_keys=True)
            fields[prefix + '.end_state'] = shot.get('continuity', {}).get('end_state', '')
            fields[prefix + '.code_map'] = json.dumps(bindings_for(shot), ensure_ascii=False, sort_keys=True)
            fields[prefix + '.visibility'] = json.dumps(shot.get('visibility',{}),ensure_ascii=False,sort_keys=True)
            fields[prefix + '.state_facts'] = json.dumps(shot.get('state_facts',{}),ensure_ascii=False,sort_keys=True)
            fields[prefix + '.source_fact'] = json.dumps(observation_rows.get(shot.get('source_fact_id'),{}),ensure_ascii=False,sort_keys=True)
            fields[prefix + '.photography'] = json.dumps(shot.get('photography',{}),ensure_ascii=False,sort_keys=True)
            if column_contract.enabled(project):
                fields[prefix + '.environment'] = json.dumps(shot.get('environment',{}),ensure_ascii=False,sort_keys=True)
            owner=owners[id(shot)]
            fields[prefix+'.segment.constraints']=owner.get('constraints') or '无'
            fields[prefix+'.segment.global_scene']=owner.get('global_scene','')
            fields[prefix+'.segment.visual_reference_scope']=json.dumps(header_scopes[id(owner)],ensure_ascii=False,sort_keys=True)
            sound_context = segment_sound_context(project, batch, owner)
            if sound_context is not None:
                fields[prefix+'.segment.sound_context'] = json.dumps(sound_context, ensure_ascii=False, sort_keys=True)
            fields[prefix+'.incoming']=incoming[id(owner)]['texts'][id(shot)]
            fields[prefix+'.incoming_origin']=json.dumps(incoming[id(owner)]['origins'][id(shot)],ensure_ascii=False,sort_keys=True)
        fields['segment.continuation.state'] = segment.get('continuation', {}).get('state', '')
        fields['segment.edit_plan'] = json.dumps(segment.get('continuation',{}).get('edit_plan',{}),ensure_ascii=False,sort_keys=True)
        fields['segment.speech_boundary'] = json.dumps({'context':speech_contexts.get(segment.get('id'),{'status':'opening'}),
            'review':sentence_reviews.get(segment.get('id'))},ensure_ascii=False,sort_keys=True)
        bindings = {'current': bindings_for(current), 'previous': bindings_for(previous)}
        rendered_text = {'current': rendered[id(current)],
                         'previous': rendered[id(previous)] if previous is not None else None}
        context = {'key': key, 'fields': fields, 'bindings': bindings, 'rendered_text': rendered_text, 'paired': paired,
                   'current': current, 'previous': previous, 'segment_continuation': segment.get('continuation')}
        if split:
            # Split signatures: the reviewed subject is facts/bindings; wording is evidence.
            subject = object_hash({'key': key, 'fields': fields, 'bindings': bindings,
                                   'paired': paired, 'has_previous': has_previous, 'has_next': has_next})
        else:
            subject = object_hash(context)
        return {'target': key, 'subject_sha256': subject, 'fields': fields,
                'bindings': bindings, 'rendered_text': rendered_text,
                'rendered_sha256': object_hash(rendered_text),
                'paired': paired, 'has_previous': has_previous, 'has_next': has_next}
    for seg in batch.get('segments', []):
        if previous_segment is None or (previous_segment.get('episode') != seg.get('episode')
                and (not column_contract.enabled(project)
                     or (seg.get('shots') or [{}])[0].get('photography', {}).get('relation') == 'opening')):
            previous = None
        for i, sh in enumerate(seg.get('shots', [])):
            key = shot_key(seg, i)
            targets.append(target('shot:' + key, sh, previous, seg))
            if i == 0 and previous is not None:
                prior_key = shot_key(previous_segment, len(previous_segment['shots']) - 1)
                targets.append(target('boundary:' + prior_key + '->' + key, sh, previous, seg, True))
            if i == 0 and seg.get('continuation', {}).get('use') is True:
                source = by_segment.get(seg['continuation'].get('from'))
                if source and source.get('shots'):
                    source_key = shot_key(source, len(source['shots']) - 1)
                    # Tail-frame source is checked even if it is the preceding segment.
                    targets.append(target('tailframe:' + source_key + '->' + key, sh, source['shots'][-1], seg, True))
            previous = sh
        previous_segment = seg
    return targets


def continuity_template(project_path):
    """A pending checklist, never an auto-approved review."""
    targets = continuity_targets(project_path)
    return {'protocol': 'prompt-continuity-review/1', 'scope': 'prompt_text_only',
            'quality': quality_contract.template(sys.modules[__name__], project_path, targets),
            'status': 'pending', 'reviewer': '', 'subject_sha256': snapshot(project_path),
            'items': [{'target': t['target'], 'subject_sha256': t['subject_sha256'],
                       'bindings': t['bindings'], 'rendered_text': t['rendered_text'],
                       'rendered_sha256': t['rendered_sha256'],
                       'checks': {d: {'status': 'pending', 'reason': '', 'checked_text': {}}
                                  for d in CONTINUITY_DOMAINS}}
                      for t in targets],
            'note': 'Template only. Read actual source, adopted assets and exported text. Record concrete observations; do not bulk mark pass. No real footage/geometry/voice/platform approval.'}



def execution_identity(verify_members=False):
    """Execution provenance is separate from review/policy invalidation."""
    manifest = PACKAGE / 'bundle-manifest.json'
    result = {'package_root': str(PACKAGE.resolve()), 'entrypoint': str(Path(__file__).resolve()),
              'version': VERSION, 'check_version': CHECK_VERSION, 'render_version': RENDER_VERSION,
              'manifest_sha256': None, 'revision': None}
    if manifest.is_file():
        result['manifest_sha256'] = digest(manifest)
        data = load(manifest)
        result['revision'] = data.get('candidate_revision')
        if verify_members:
            invalid = []
            rows = data.get('files', [])
            for row in rows:
                target = (PACKAGE / row['path']).resolve()
                if (not target.is_relative_to(PACKAGE.resolve()) or not target.is_file()
                        or target.stat().st_size != row['bytes'] or not sha_equal(digest(target), row['sha256'])):
                    invalid.append(row['path'])
            if not rows or object_hash(rows) != data.get('tree_sha256'):
                invalid.append('bundle-manifest.json:tree')
            result['invalid_members'] = invalid
    elif verify_members:
        result['invalid_members'] = ['bundle-manifest.json:missing']
    return result


def reading_errors(project, batch, stage):
    language = production_language(project)
    cfg = project.get('config', {})
    spanish = language == 'es' and ('espa' in str(cfg.get('language', '')).lower() or cfg.get('spanish_project') is True)
    required = [rid for rid in REQUIRED[stage] if rid != 'remake' or project.get('remake')] + (['spanish'] if spanish else []) + (['novel'] if project.get('novel_source') else []) + (['fast_narration'] if cfg.get('timing_profile') in FAST_TIMING_PROFILES else [])
    errors = []
    for rid in required:
        receipt = batch.get('readings', {}).get(rid)
        source = PACKAGE / ROUTES[rid]
        body = source.read_text(encoding='utf-8-sig')
        if (not isinstance(receipt, dict) or not sha_equal(receipt.get('sha256'), digest(source))
                or not receipt.get('application') or len(receipt.get('excerpt', '')) < 8
                or receipt.get('excerpt', '') not in body):
            errors.append({'code': 'READING_MISSING_STALE_OR_WRONG', 'where': rid, 'message': ''})
    return errors


def continuity_header_errors(report, record, current, *, ledger=False):
    if not isinstance(report, dict):
        return [('CONTINUITY_REVIEW_INVALID', 'header', 'Expected a review object')]
    expected = {'protocol': 'prompt-continuity-ledger/2' if ledger else 'prompt-continuity-review/1',
                'scope': 'prompt_text_only', 'status': 'pass', 'reviewer': record.get('reviewer'),
                'subject_sha256': current}
    errors = []
    for key, wanted in expected.items():
        actual = report.get(key)
        equal = sha_equal(actual, wanted) if key == 'subject_sha256' else actual == wanted
        if key == 'reviewer':
            equal = equal and isinstance(actual, str) and bool(actual.strip())
        if not equal:
            errors.append(('CONTINUITY_REVIEW_INVALID', 'header.' + key,
                           'expected=' + repr(wanted) + '; actual=' + repr(actual)))
    return errors


def record_preflight(project_path):
    """Only references, required reading and review headers; no content verdict."""
    p, project, rp, resources, bp, batch = read_task(project_path)
    errors, checked = [], [{'path': str(p), 'sha256': digest(p)}]
    refs = [('resources', project.get('resources')), ('batch', project.get('batch'))]
    refs += [('source:' + key, project.get('sources', {}).get(key)) for key in ('script', 'names', 'assets', 'decision')]
    for label, value in refs:
        if not isinstance(value, dict) or not value.get('path') or not re.fullmatch('[a-fA-F0-9]{64}', str(value.get('sha256', ''))):
            errors.append({'code': 'FILE_REF_REQUIRED', 'where': label, 'message': ''}); continue
        target = resolve(value, p.parent)
        if not target.is_file():
            errors.append({'code': 'FILE_MISSING', 'where': label, 'message': str(target)}); continue
        actual = digest(target); checked.append({'path': str(target), 'sha256': actual})
        if not sha_equal(actual, value['sha256']):
            errors.append({'code': 'FILE_CHANGED', 'where': label, 'message': str(target)})
    errors.extend(reading_errors(project, batch, 'delivery'))
    record = batch.get('reviews', {}).get('continuity', {})
    evidence = record.get('evidence')
    if record.get('status') == 'pass' and isinstance(evidence, dict) and evidence.get('path'):
        target = resolve(evidence, p.parent)
        if target.is_file() and sha_equal(digest(target), evidence.get('sha256')):
            review = load(target)
            for code, where, message in continuity_header_errors(review, record, record.get('subject_sha256'),
                    ledger=isinstance(review, dict) and review.get('protocol') == 'prompt-continuity-ledger/2'):
                errors.append({'code': code, 'where': where, 'message': message})
    return {'status': 'BLOCKED' if errors else 'RECORD_PREFLIGHT_CURRENT', 'stage': 'record_preflight',
            'errors': errors, 'checked_inputs': checked, 'quality_verified_by_tool': False}


def _record_destinations(project_path, state_path, out, report_path):
    p, project, rp, resources, bp, batch = read_task(project_path)
    protected = {p.resolve(), rp.resolve(), bp.resolve()}
    def refs(value, base):
        if isinstance(value, dict):
            if isinstance(value.get('path'), str) and 'sha256' in value:
                protected.add(Path(os.path.abspath(base / value['path'])))
            else:
                for child in value.values(): refs(child, base)
        elif isinstance(value, list):
            for child in value: refs(child, base)
    refs(project.get('sources', {}), p.parent)
    refs(resources, p.parent); refs(batch.get('reviews', {}), p.parent)
    state = outside(state_path)
    export_root = Path(out).resolve()
    if state in protected or state.is_relative_to(export_root):
        raise ValueError('RECORD_STATE_MUST_BE_OUTSIDE_INPUTS_AND_EXPORT')
    if report_path is not None:
        report = outside(report_path)
        if report.exists() or report == state or report in protected or report.is_relative_to(export_root):
            raise ValueError('Report must be a fresh independent file outside inputs, state and export')
    return p, state


def _checked_current(rows):
    return all(Path(row['path']).is_file() and sha_equal(digest(row['path']), row['sha256']) for row in rows)


def validate_continuity_review(project_path, batch, current, root, err, file_check, warn=None, *, rhythm=None):
    project = load(Path(project_path).resolve())
    split = split_signatures(project)
    record = batch.get('reviews', {}).get('continuity', {})
    if (record.get('status') != 'pass' or not record.get('reviewer') or
            not sha_equal(record.get('subject_sha256'), current)):
        err('CONTINUITY_REVIEW_MISSING_OR_STALE'); return
    evidence = file_check(record.get('evidence'), root, 'continuity_review')
    if evidence is None: return
    try:
        report = load(evidence)
    except (ValueError, OSError, UnicodeError):
        err('CONTINUITY_REVIEW_INVALID', 'evidence'); return
    if isinstance(report,dict) and report.get('protocol')=='prompt-continuity-ledger/2':
        try:report=batch_runtime.expand_ledger(sys.modules[__name__],report,continuity_targets(project_path),project_path)
        except (ValueError,TypeError,KeyError) as exc:
            err('CONTINUITY_LEDGER_INVALID','evidence',str(exc));return
    header_errors = continuity_header_errors(report, record, current)
    if header_errors:
        for code, where, message in header_errors: err(code, where, message)
        return
    rows = report.get('items')
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        err('CONTINUITY_REVIEW_INVALID', 'items'); return
    targets = continuity_targets(project_path)
    expected = {t['target']: t for t in targets}
    keys = [r.get('target') for r in rows]
    if any(not isinstance(k, str) for k in keys) or len(keys) != len(set(keys)) or set(keys) != set(expected):
        err('CONTINUITY_REVIEW_COVERAGE_MISMATCH'); return
    quality_contract.validate(sys.modules[__name__], project_path, report, targets, err, file_check, rhythm=rhythm)
    allowed = {
        'position': ('space', 'framing', 'end_state'),
        'axis': ('camera', 'framing', 'transition', 'space'),
        'gaze': ('picture', 'space', 'framing', 'end_state'),
        'hands': ('picture', 'space', 'end_state'),
        'continuity': ('transition', 'end_state', 'space', 'picture'),
        'codes': ('code_map',)}
    for row in rows:
        key, t = row['target'], expected[row['target']]
        if not sha_equal(row.get('subject_sha256'), t['subject_sha256']):
            err('CONTINUITY_TARGET_STALE', key)
        if row.get('bindings') != t['bindings']:
            err('CONTINUITY_CODE_BINDINGS_MISMATCH', key)
        if split:
            evidence_text = row.get('rendered_text')
            if (not isinstance(evidence_text, dict) or not isinstance(evidence_text.get('current'), str)
                    or not sha_equal(row.get('rendered_sha256'), object_hash(evidence_text))):
                err('CONTINUITY_RENDERED_TEXT_MISMATCH', key)
            elif object_hash(evidence_text) != t.get('rendered_sha256'):
                (warn or (lambda *a, **k: None))('CONTINUITY_RENDERED_TEXT_DRIFTED', key,
                                                 'wording changed after signing; reviewed facts unchanged')
        elif row.get('rendered_text') != t['rendered_text']:
            err('CONTINUITY_RENDERED_TEXT_MISMATCH', key)
        checks = row.get('checks')
        if not isinstance(checks, dict) or set(checks) != set(CONTINUITY_DOMAINS):
            err('CONTINUITY_DOMAIN_COVERAGE_MISMATCH', key); continue
        for domain in CONTINUITY_DOMAINS:
            finding = checks[domain]
            if not isinstance(finding, dict):
                err('CONTINUITY_FINDING_INVALID', key + ':' + domain); continue
            reason = finding.get('reason')
            status = finding.get('status')
            if (status not in ('pass', 'not_applicable') or domain == 'codes' and status != 'pass'
                    or generic_review_reason(reason)):
                err('CONTINUITY_FINDING_UNRESOLVED', key + ':' + domain)
            anchors = finding.get('checked_text')
            if not isinstance(anchors, dict) or not anchors:
                err('CONTINUITY_TEXT_EVIDENCE_REQUIRED', key + ':' + domain); continue
            prefixes = ['current']
            if t['has_previous'] and (t['paired'] or domain == 'continuity'):
                prefixes.append('previous')
            if t.get('paired') and t.get('has_next'):prefixes.append('next')
            for prefix in prefixes:
                if not any(k in anchors and isinstance(anchors[k], str) and anchors[k].strip()
                           and k in t['fields'] and anchors[k] == t['fields'][k]
                           for k in (prefix + '.' + f for f in allowed[domain])):
                    err('CONTINUITY_TEXT_EVIDENCE_REQUIRED', key + ':' + domain + ':' + prefix)
                mandatory = {
                    'position': ('space','framing','visibility','picture','end_state'),
                    'axis': ('space','framing','camera','picture','end_state'),
                    'gaze': ('space','picture','end_state'),
                    'hands': ('space','picture','camera','end_state'),
                    'continuity': ('space','picture','camera','end_state','transition'),
                    'codes': ('code_map',)}[domain]
                mandatory+=('segment.constraints','incoming','incoming_origin')
                if domain in ('position','axis','gaze','hands','continuity'):mandatory+=('state_facts','source_fact','segment.global_scene')
                if domain!='codes':mandatory+=('photography','purpose')
                if domain=='continuity':mandatory+=('duration','speech','source_actions')
                if domain=='continuity' and prefix+'.source_context' in t['fields']:
                    mandatory+=('source_context',)
                if any(prefix+'.'+field not in anchors or anchors.get(prefix+'.'+field)!=t['fields'].get(prefix+'.'+field) for field in mandatory):
                    err('CONTINUITY_CROSS_FIELD_EVIDENCE_REQUIRED',key+':'+domain+':'+prefix)
            if domain in ('axis','continuity') and anchors.get('segment.edit_plan')!=t['fields']['segment.edit_plan']:
                err('CONTINUITY_EDIT_PLAN_EVIDENCE_REQUIRED',key+':'+domain)
            if domain=='continuity' and anchors.get('segment.speech_boundary')!=t['fields']['segment.speech_boundary']:
                err('CONTINUITY_SPEECH_BOUNDARY_EVIDENCE_REQUIRED',key+':'+domain)
            for field, quote_text in anchors.items():
                if (field not in t['fields'] or not isinstance(quote_text, str) or not quote_text.strip()
                        or quote_text != t['fields'][field]):
                    err('CONTINUITY_TEXT_EVIDENCE_WRONG', key + ':' + domain, str(field))


def design_sound_findings(segments, names, resources):
    ordered = [(shot_key(seg, index), shot) for seg in segments
               for index, shot in enumerate(seg.get('shots', []))]
    findings = shot_design.sound_sequence_errors([shot for _, shot in ordered],
                                                 names=names, items=planning_items(resources)[0])
    return [(code, ordered[index - 1][0], detail) for index, code, detail in findings]


def check(project_path, stage='draft', segment_id=None):
    errors, warnings, checked = [], [], []
    fp = rules_fp = render_fp = None
    task_contract, split = None, False
    effective_checker = None
    sound_readiness = {'program': 'not_checked', 'model': 'pending', 'media': 'not_verified'}
    compiled_by_segment = {}
    creative_review = None
    speech_coverage = {'status': 'unknown', 'reason': 'task_not_read'}
    speech_chains = {'status': 'unknown', 'chains': [], 'reason': 'task_not_read'}
    narration_rate = {'status': 'unknown', 'sentences': [], 'reason': 'task_not_read'}
    narration_joins = {'status': 'unknown', 'candidates': []}
    short_windows = []
    def err(code, where='', message=''):
        errors.append({'code': code, 'where': where, 'message': message})
    def warn(code, where='', message=''):
        warnings.append({'code': code, 'where': where, 'message': message})
    def file_check(r, base, where, required=True, changed_required=True):
        if not isinstance(r, dict) or not r.get('path') or not re.fullmatch('[a-fA-F0-9]{64}', str(r.get('sha256', ''))):
            (err if required else warn)('FILE_REF_REQUIRED', where)
            return None
        q = resolve(r, base)
        if not q.is_file():
            (err if required else warn)('FILE_MISSING', where, str(q))
            return None
        actual = digest(q)
        checked.append({'path': str(q), 'sha256': actual})
        if not sha_equal(actual, r['sha256']):
            (err if changed_required else warn)('FILE_CHANGED', where, str(q))
        return q
    try:
        p, project, rp, resources, bp, batch = read_task(project_path)
        project['_path'] = str(p)
        effective_checker = project_check_version(project)
        speech_coverage = planned_speech_coverage(batch)
        speech_chains = planned_speech_chain_timing(batch)
        narration_rate = narration_rate_target(project, batch)
        narration_joins = planned_narration_joins(project, batch, segment_id=segment_id)
        if stage != 'plan':
            short_windows = planned_short_word_windows(project, batch, segment_id=segment_id)
            for sentence in narration_rate['sentences']:
                if segment_id is not None and sentence.get('segment_ids') and segment_id not in sentence['segment_ids']:
                    continue
                if sentence['status'] != 'clear':
                    err('NARRATION_RATE_TARGET_OUT_OF_RANGE' if sentence['status'] == 'needs_modify' else 'NARRATION_RATE_PLAN_REQUIRED',
                        ' -> '.join(sentence.get('targets', [])) or sentence['unit_id'], json.dumps(prompt_presentation.timing_report(sentence), ensure_ascii=False))
            rate_issues = [issue for issue in narration_rate['issues'] if not issue.startswith('A_STYLE_SENTENCE_REVIEW_')]
            if rate_issues:
                err('NARRATION_RATE_PLAN_REQUIRED', message=json.dumps(rate_issues, ensure_ascii=False))
            for chain in speech_chains['chains']:
                if segment_id is not None and segment_id not in chain.get('segment_ids', []):
                    continue
                attention = (chain.get('timing') or {}).get('attention')
                if attention:
                    warn(attention['code'], ' -> '.join(chain.get('targets', [])),
                         '跨镜完整声句：' + attention['message'])
        task_contract, split = contract_version(project), split_signatures(project)
        root = p.parent
        if 'image_inputs' in resources.get('upstream', {}):
            for image_scope in image_input_snapshot(resources, root)['scopes']:
                if image_scope['state'] != 'complete':
                    warn('IMAGE_INPUT_SCOPE_NOT_CURRENT', image_scope['path'], image_scope['state'])
        if any(o.get('protocol') != PROTOCOL or o.get('project_id') != project.get('project_id') for o in (project, resources, batch)):
            err('PROJECT_PROTOCOL_MISMATCH')
        file_check(project['resources'], root, 'resources')
        file_check(project['batch'], root, 'batch')
        for role in ('script', 'names', 'assets', 'decision'):
            file_check(project.get('sources', {}).get(role), root, 'source:' + role)
        novel_parallel.validate_project(sys.modules[__name__], project, root)
        controller_requirements = controller_image_requirements(project, resources)
        if project.get('sources', {}).get('asset_plan'):
            asset_plan_path = file_check(project['sources']['asset_plan'], root, 'source:asset_plan')
            if asset_plan_path is not None:
                asset_plan = load(asset_plan_path)
                file_check(asset_plan['resources'], Path(asset_plan_path).parent, 'source:asset_plan_resources')
        if project.get('asset_binding') or project.get('sources',{}).get('asset_binding'):
            file_check(project.get('sources',{}).get('asset_binding'),root,'source:asset_binding')
        asset_rebind.validate_binding(sys.modules[__name__],project,resources,root)
        cfg = project.get('config', {})
        external_narration = dialogue_only(project)
        if not sound_decisions.enabled(project):
            sound_readiness = {'program': 'not_enabled', 'model': 'not_enabled', 'media': 'not_verified'}
        live_action = not batch.get('segments') or any(
            not (column_contract.enabled(project) and seg.get('shots')
                 and all(column_contract.source_graphic(shot) for shot in seg['shots']))
            for seg in batch.get('segments', []))
        compact_continuation = False
        presentation_valid = True
        try:
            prompt_presentation.validate(project, live_action=live_action)
            compact_continuation = prompt_presentation.continuation_display_version(project) == 2
        except ValueError as exc:
            err(str(exc), 'config.presentation_version')
            presentation_valid = False
        new_construction = batch.get('construction_contract') in CONSTRUCTION_CONTRACTS
        if 'construction_contract' in batch and not new_construction:
            err('CONSTRUCTION_CONTRACT_INVALID')
        language_required = not new_construction or any(sh.get('speech')
            for seg in batch.get('segments', []) for sh in seg.get('shots', []))
        for field in ('language', 'setting', 'frame', 'fixed_opening'):
            if field == 'language' and not language_required:
                continue
            if not isinstance(cfg.get(field), str) or not cfg[field].strip():
                err('CONFIG_REQUIRED', field)
        if not project.get('adoption', {}).get('version') or not project.get('adoption', {}).get('basis'):
            err('ADOPTION_REQUIRED')
        if not set(('write_prompts', 'export_files')) <= set(project.get('permissions', [])):
            err('ACTION_NOT_AUTHORIZED')
        limits = [cfg.get(x) for x in ('shot_min', 'shot_max', 'segment_max')]
        if cfg.get('shot_hard_max') is not None and (not num(cfg['shot_hard_max']) or cfg['shot_hard_max'] <= 0):
            err('SHOT_HARD_LIMIT_INVALID')
        if not all(num(x) and x > 0 for x in limits):
            err('LIMIT_CONFIG_INVALID')
            limits = [1.2, 3, 30]
        try:
            timing_profile_context = timing_context(project)
        except ValueError:
            err('TIMING_PROFILE_UNKNOWN'); timing_profile_context = {'profile': 'legacy'}
        default_shot = {'fast-narration/1': 1.5, 'fast-narration/2': 2.0}.get(timing_profile_context['profile'], 3.0)
        if limits[1:] != [default_shot, 30.0]:
            authority = cfg.get('timing_override')
            if not isinstance(authority, dict) or not authority.get('scope') or not authority.get('reason'):
                err('TIMING_OVERRIDE_EVIDENCE_REQUIRED')
            else:
                file_check(authority.get('source'), root, 'timing_override')
        language = production_language(project)
        spanish = language == 'es' and ('espa' in str(cfg.get('language', '')).lower() or cfg.get('spanish_project') is True)
        if spanish and not {'spain', 'latin-america'} <= set(cfg.get('target_readers', [])):
            err('SPANISH_AUDIENCE_CONFLICT')
        errors.extend(reading_errors(project, batch, stage))
        names = load(resolve(project['sources']['names'], root))
        original = normalize_script(load(resolve(project['sources']['script'], root)), names, fixed_export.enabled(project), language=language)
        if batch.get('story_units') != original:
            err('ADOPTED_SCRIPT_INDEX_CHANGED', 'story_units', 'Re-import changed adopted source with a reviewed baseline; do not edit source unit copies')
        all_units = {u['id']: u for u in original}
        group_ids = {item.get('entity_id') for item in effective_items(resources)
                     if isinstance(item, dict) and item.get('kind') == 'group'}
        invalid_declarations = False
        for seg in batch.get('segments', []):
            for i, shot in enumerate(seg.get('shots', [])):
                budget_error = action_budget_error(shot)
                if budget_error:
                    err(budget_error, shot_key(seg, i))
                    invalid_declarations = True
                for code, detail in source_context_errors(shot, all_units, seg.get('episode')):
                    err(code, shot_key(seg, i), detail)
                    invalid_declarations = True
        if invalid_declarations:
            raise ValueError('Invalid source or budget declarations; cannot compile review subjects')
        validate_codes(project, resources, root, err)
        validate_appearances(project, resources, batch, names, stage, err, warn)
        validate_voices(resources, batch, names, stage, err, warn, project=project, active_only=True)
        remake_contract.validate(project,batch,root,file_check,err)
        source_timing = remake_contract.verified_source_timing(project, batch, root) if stage != 'plan' else None
        production_report = validate_contract(project, batch, names, root, stage, file_check, err, warn,
                                              source_timing=source_timing)
        if shot_design.enabled(project) and stage != 'plan':
            for code, where, detail in design_sound_findings(batch.get('segments', []), names, resources):
                err(code, where, detail)
        for finding in column_contract.findings(project,resources,batch,require_adopted=stage=='pre_generate',root=root):
            (warn if finding.get('level')=='warning' else err)(finding['code'],finding.get('where',''),finding.get('detail',''))
        for finding in text_contract.findings(project,resources,batch,names):
            (warn if finding.get('level')=='warning' else err)(finding['code'],finding.get('where',''),finding.get('detail',''))
        target = project.get('target_episodes', [])
        if fixed_export.enabled(project):
            for reading in fixed_export.script_reading(batch, names, target, language=language, project=project):
                if reading['pending']:
                    (warn if stage == 'draft' else err)('BILINGUAL_READING_PENDING', reading['unit_id'], '；'.join(reading['pending']))
        if not target or len(target) != len(set(target)) or set(target) - {u['episode'] for u in original}:
            err('TARGET_SCOPE_INVALID')
        raw_items = resources.get('items')
        items = effective_items(resources)
        if not isinstance(items, list):
            raise ValueError('Resource items must be an array')
        by_id, by_code, by_bytes = {}, {}, {}
        for item in items:
            if not isinstance(item, dict):
                err('RESOURCE_ROW_INVALID'); continue
            rid, code, kind = item.get('id'), item.get('code'), item.get('kind')
            for field in ('id', 'entity_id', 'state_id', 'kind', 'code', 'version', 'selection'):
                if not isinstance(item.get(field), str) or not item[field].strip():
                    err('RESOURCE_FIELD_REQUIRED', str(rid), field)
            for field, expected_type in (('usage', list), ('reviews', dict)):
                if not isinstance(item.get(field), expected_type):
                    err('RESOURCE_FIELD_INVALID', str(rid), field)
            if 'file' not in item or item['file'] is not None and not isinstance(item['file'], dict):
                err('RESOURCE_FIELD_INVALID', str(rid), 'file')
            elif isinstance(item.get('file'), dict):
                media_ref = item['file']
                if not isinstance(media_ref.get('path'), str) or not media_ref['path'].strip() or not re.fullmatch(r'[a-fA-F0-9]{64}', str(media_ref.get('sha256', ''))):
                    err('RESOURCE_FILE_REF_INVALID', str(rid), 'file.path and file.sha256 required')
            if not isinstance(rid, str) or not rid or rid in by_id:
                err('DUPLICATE_RESOURCE_ID', str(rid)); continue
            by_id[rid] = item
            if kind not in KINDS:
                err('RESOURCE_KIND_INVALID', rid)
            active = item.get('selection') not in ('retained', 'rejected', 'hold', 'HOLD')
            if active:
                pattern = (r'Audio[1-9]\d*' if kind=='audio' else re.escape(visual_kinds(project).get(kind, ('(?!)',0))[0])+r'[1-9]\d*')
                if not isinstance(code, str) or not re.fullmatch(pattern, code):
                    err('RESOURCE_CODE_INVALID', rid)
                if code in by_code:
                    err('DUPLICATE_RESOURCE_CODE', rid, str(code))
                by_code[code] = item
                rfile = item.get('file')
                if isinstance(rfile, dict):
                    h = rfile.get('sha256')
                    # Active-table identity is based on real bytes even for unused rows.
                    # This is not a visual/auditory re-review of unrelated media.
                    if rfile.get('path') and (item.get('kind') != 'audio' or stage == 'pre_generate'):
                        physical_path = resolve(rfile, rp.parent)
                        if physical_path.is_file():
                            actual_hash = digest(physical_path)
                            if not sha_equal(h, actual_hash):
                                err('ACTIVE_RESOURCE_DECLARED_HASH_WRONG', rid)
                            h = actual_hash
                    if h in by_bytes and h:
                        err('SAME_MEDIA_MULTIPLE_CODES', rid)
                    by_bytes[h] = item
        # Upstream rows are frozen facts; local audio additions are allowed, not rewriting imported identities.
        expected_items, expected_upstream = receive_assets(resolve(project['sources']['assets'], root), root, project['project_id'])
        imported_ids = {x.get('id') for x in expected_items}
        for item in raw_items:
            # Creation belongs to this task only when the resource is absent from
            # the imported source. A historical local_creation flag is not proof
            # that this task created an already adopted source image.
            if (isinstance(item, dict) and item.get('id') not in imported_ids
                    and item.get('kind') in ('character', 'animal')
                    and item.get('id') not in controller_requirements and single_segment(item.get('entity_id'), batch, names)):
                err('SINGLE_SEGMENT_MUST_NOT_CREATE_ASSET', str(item.get('entity_id')))
        for problem in upstream_fact_errors(project,resources,expected_items,expected_upstream,root):err(*problem)
        routes, route_codes = {}, {}
        fixed_opening_notes_warned = set()
        def generated(text, where, allowed=None, music=True, code_error='UNDECLARED_OR_WRONG_ROLE_CODE', definition=False):
            if not isinstance(text, str):
                err('GENERATED_TEXT_INVALID', where)
                return
            try:
                reference_text.check_placeholders(text, lambda code,value:err(code,where,value))
                text=''.join(' '*len(part) if literal else part for literal,part in reference_text.literal_parts(text))
            except reference_text.LiteralBoundaryError:
                err('VISUAL_LITERAL_BOUNDARY_REQUIRED',where)
                return
            field=where.rsplit(':',1)[-1]
            if text_contract.internal_work_text(text, definition=definition, field=field):
                err('INTERNAL_WORK_TEXT_IN_PROMPT', where)
            elif (field == 'fixed_opening' and text not in fixed_opening_notes_warned
                  and text_contract.possible_fixed_opening_work_note(text)):
                fixed_opening_notes_warned.add(text)
                warn('FIXED_OPENING_WORK_NOTE_MAY_BE_PLOT', where,
                     '可能是剧情事实，也可能是工作说明；对照原剧本与实际输出判断。')
            if positive_binding_claim(text):
                err('UNSUPPORTED_NATIVE_BINDING_CLAIM', where)
            music_text=text
            hit=text_contract.forbidden_face_description(text, field)
            if hit:
                (err if stage in ('delivery','pre_generate') else warn)('FORBIDDEN_FACE_DESCRIPTION', where, hit.group(0))
            if field in ('transition','framing','camera','space','picture','end_state','global_scene','constraints','fixed_opening','continuation.state','continuation.reason','continuation.edit_reason') or field.startswith('state_usage.'):
                # A source-approved character named Melody/Harmony is an identity in
                # visual directions. Keep sfx/sound scanning literal; music commands
                # there must not be hidden by a same-named character.
                for entry in sorted(names.values(),key=lambda x:len(x.get('name','')),reverse=True):
                    name=entry.get('name','')
                    if name and BGM.search(name):
                        boundary=r'(?<![A-Za-zÀ-ÿ0-9_])'+re.escape(name)+r'(?![A-Za-zÀ-ÿ0-9_])'
                        music_text=re.sub(boundary,'SOURCE_APPROVED_IDENTITY',music_text)
            if music and positive_bgm(music_text) and (music != 'label' or BGM_DIRECTIVE.search(music_text)):
                err('GENERATED_BGM_NOT_ALLOWED', where)
            if music != 'label' and not where.endswith(':sfx'):
                beat_wrong, beat_ambiguous = beat_placement(text)
                if beat_wrong:
                    err('BEAT_ONLY_IN_SFX', where)
                if beat_ambiguous:
                    warn('AMBIGUOUS_BEAT_NEEDS_REVIEW', where,
                         '“节拍”可能指叙事节奏或声音节拍，结合本句核对；音频节拍仍应在音效栏。')
            for entry in names.values():
                for wrong in entry.get('forbidden_aliases', []):
                    if wrong and wrong in text:
                        err('UNAPPROVED_NAME_ALIAS', where, wrong)
            if allowed is not None:
                for found in CODE.findall(text):
                    if found not in allowed:
                        err(code_error, where, found)
                # Only explicit adjacent name/code associations have a deterministic owner.
                # General prose such as 'A watches B' is left to semantic review.
                for identity, entry in names.items():
                    name = entry.get('name', '')
                    association = r'(?<![A-Za-zÀ-ÿ0-9_])' + re.escape(name) + r'(?![A-Za-zÀ-ÿ0-9_])\s*(=|：|:|\s+)\s*((?:Image|C|A|Audio)[1-9]\d*)(?![A-Za-z0-9_])'
                    for match in re.finditer(association, text):
                        separator, found = match.group(1), match.group(2)
                        # A state-owner heading can introduce a relation to another image.
                        if (separator in (':', '：') and (found.startswith('Image') or re.fullmatch(r'[CA][1-9]\d*',found))
                                and not re.match(r'\s*(?:$|[。.；;\r\n])', text[match.end():])):
                            continue
                        item = by_code.get(found)
                        owner = item.get('entity_id') if item else route_codes.get(found)
                        identities_with_name={i for i,e in names.items() if e.get('name')==name}
                        if owner is not None and owner not in identities_with_name:
                            err('EXPLICIT_NAME_CODE_OWNER_MISMATCH', where, name + '=' + found)
        planned_items, pending_problems = planning_items(resources)
        for problem in pending_problems:
            err(*problem)
        for rid, row in planned_items.items():
            if rid not in by_id:
                by_id[rid] = row
                by_code[row['code']] = row
        target_voice_scope_valid = (isinstance(target, list) and bool(target)
            and all(isinstance(ep, str) and ep for ep in target)
            and len(target) == len(set(target))
            and not set(target) - {u['episode'] for u in original})
        required_voice_identities = {identity for u in original
            if target_voice_scope_valid and u.get('type') in SPEECH_TYPES
            and u.get('episode') in target for identity in speaker_ids(u)}
        actual_voice_routes = {vid for seg in batch.get('segments', [])
            for shot in seg.get('shots', []) for sp in shot.get('speech', []) for vid in voice_ids(sp)}
        for route in resources.get('voice_routes', []):
            vid = route.get('id')
            if not vid or vid in routes:
                err('DUPLICATE_VOICE_ROUTE', str(vid)); continue
            routes[vid] = route
            identity = route.get('entity_id')
            if identity not in names:
                err('VOICE_IDENTITY_UNKNOWN', vid)
            if route.get('state') not in ('available', 'pending', 'described','unclassified'):
                err('VOICE_STATE_INVALID', vid)
            if route.get('state') in ('described','unclassified'):
                if route.get('code') is not None or route.get('state')=='described' and not route.get('description'):
                    err('DESCRIBED_VOICE_MUST_NOT_BORROW_CODE', vid)
                if (route.get('state') == 'unclassified' and stage != 'plan'
                        and (not target_voice_scope_valid or identity in required_voice_identities
                             or vid in actual_voice_routes)):
                    err('VOICE_CLASSIFICATION_REQUIRED', vid)
            else:
                code = route.get('code', '')
                if not re.fullmatch(r'Audio\d+', str(code)):
                    err('VOICE_CODE_INVALID', vid)
                if code in route_codes and route_codes[code] != identity:
                    err('VOICE_CODE_MULTIPLE_IDENTITIES', vid)
                route_codes[code] = identity
                physical = by_code.get(code)
                if not voice_code_owner_matches(route,physical):
                    err('VOICE_CODE_WRONG_OWNER', vid)
            if route.get('state') == 'available':
                item = by_id.get(route.get('resource_id'))
                if not item or item.get('kind') != 'audio' or item.get('entity_id') != identity or item.get('code') != route.get('code'):
                    err('AUDIO_ROUTE_WRONG_RESOURCE', vid)
            elif route.get('resource_id') is not None:
                err('NONAVAILABLE_VOICE_HAS_FAKE_RESOURCE', vid)
            elif stage == 'pre_generate' and route.get('state')=='pending' and existing_voice_files(route,resources,root):
                warn('EXISTING_AUDIO_FILE_AWAITS_ROUTE_REVIEW',vid,
                     'File exists; adoption, duration and auditory review remain separate and pending')
        segments = batch.get('segments', [])
        if not isinstance(segments, list):
            raise ValueError('Segments must be an array')
        short_review_rows = None
        ids, seen_episodes, covered, heard = [], set(), set(), []
        labels, action_order = set(), []
        used_resources, used_voices = set(), set()
        prior_shot = None
        prior_shot_episode = None
        establishing_count = 0
        prior_episode = None
        source_targets = source_timing['targets'] if source_timing is not None else set()
        prior_shot_key = None
        for si, seg in enumerate(segments):
            sid, episode = seg.get('id'), seg.get('episode')
            episode_start = episode != prior_episode
            first_photo = (seg.get('shots') or [{}])[0].get('photography', {})
            if episode_start:
                establishing_count = 0
                legacy_episode = batch.get('construction_contract') == CONSTRUCTION_CONTRACT
                if legacy_episode and first_photo.get('relation') != 'opening' and seg.get('shots'):
                    err('CAMERA_UNIT_OPENING_REQUIRED', str(sid) + '/shot01')
                if not column_contract.enabled(project) or legacy_episode or first_photo.get('relation') == 'opening':
                    prior_shot = None
            prior_episode = episode
            if not isinstance(sid, str) or not re.fullmatch(r'EP\d+_[A-Z]+', sid) or not re.fullmatch(r'[A-Z]+', str(seg.get('label', ''))):
                err('SEGMENT_PATH_OR_ID_INVALID', str(sid))
            if sid != 'EP' + str(episode) + '_' + str(seg.get('label')):
                err('SEGMENT_ID_EPISODE_LABEL_MISMATCH', str(sid))
            if (episode, seg.get('label')) in labels:
                err('SEGMENT_LABEL_DUPLICATE', str(sid))
            labels.add((episode, seg.get('label')))
            if not sid or sid in ids:
                err('SEGMENT_ID_DUPLICATE', str(sid))
            ids.append(sid)
            if episode not in target:
                err('SEGMENT_OUTSIDE_SCOPE', str(sid))
            seen_episodes.add(episode)
            for field in ('label', 'global_scene', 'sound', 'boundary_reason', 'merge_alternative'):
                if not isinstance(seg.get(field), str) or (not seg[field].strip() and not (new_construction and field == 'sound')):
                    err('SEGMENT_FIELD_REQUIRED', str(sid), field)
            if 'constraints' in seg and not isinstance(seg['constraints'], str):
                err('SEGMENT_FIELD_INVALID', str(sid), 'constraints')
            context_ids = seg.get('context_resource_ids', [])
            if not isinstance(context_ids, list) or len(context_ids)!=len(set(context_ids)):
                err('CONTEXT_RESOURCE_LIST_INVALID', str(sid));context_ids=[]
            for rid in context_ids:
                if rid not in by_id or by_id[rid].get('kind') == 'audio':err('CONTEXT_RESOURCE_UNKNOWN_OR_AUDIO',str(sid),str(rid))
            used_resources.update(context_ids)
            c = seg.get('continuation', {})
            if prior_shot is not None and c.get('state') != STATE_MARKER:
                err('A_LEGACY_STATE_MUST_MIGRATE',str(sid),'Non-opening state must be the derived-state marker, not another editable start state')
            if (not isinstance(c.get('use'), bool) or not c.get('reason') or not c.get('state')
                    or compact_continuation and (not isinstance(c.get('reason'), str) or not c['reason'].strip())):
                err('CONTINUATION_REQUIRED', str(sid))
            elif c['use']:
                for code in tail_source_errors(c,ids[:-1]):
                    err(code,str(sid))
                if stage == 'pre_generate' and c.get('status') != 'adopted':
                    err('CONTINUATION_NOT_READY_FOR_GENERATION', str(sid))
                if c.get('status') == 'adopted':
                    file_check(c.get('video'), root, sid + ':adopted_video')
                    file_check(c.get('frame'), root, sid + ':adopted_frame')
                    file_check(c.get('adoption_evidence'), root, sid + ':adoption')
            else:
                for code in tail_source_errors(c,ids[:-1]):
                    err(code,str(sid))
            shots = seg.get('shots', [])
            if not isinstance(shots, list) or not shots:
                if stage != 'plan': err('SEGMENT_SHOTS_REQUIRED', str(sid))
                continue
            equal_duration_runs(shots, str(sid), warn)
            total = 0.0
            for shi, shot in enumerate(shots):
                where = '%s/shot%02d' % (sid, shi + 1)
                link = shot.get('continuity')
                expected_from = None
                if prior_shot is not None:
                    expected_from = prior_shot_key
                if (not isinstance(link, dict) or link.get('mode') not in ('opening', 'continuous', 'ellipsis', 'scene_change')
                        or not isinstance(link.get('end_state'), str) or not link['end_state'].strip()):
                    err('SHOT_CONTINUITY_REQUIRED', where)
                else:
                    if generic_review_reason(link['end_state']):
                        err('SHOT_END_STATE_UNINFORMATIVE', where)
                    if 'from' not in link or link['from'] != expected_from:
                        err('SHOT_CONTINUITY_PREDECESSOR_WRONG', where)
                    if (expected_from is None) != (link['mode'] == 'opening'):
                        err('SHOT_CONTINUITY_MODE_INVALID', where)
                duration = shot.get('duration')
                if timing_profile_context['profile'] in FAST_TIMING_PROFILES and remake_contract.transfer(shot) and where not in source_targets:
                    err('REMAKE_TRANSFER_TIMING_NOT_VERIFIED', where)
                if not num(duration) or duration <= 0:
                    err('SHOT_DURATION_INVALID', where); duration = 0.0
                elif not shot_duration_allowed(shot, all_units, limits[0], limits[1], epsilon=1e-7, project=project, root=root, source_verified=where in source_targets):
                    # Finite out-of-range time still counts toward segment and speech timing.
                    err('SHOT_DURATION_INVALID', where)
                if stage in ('delivery', 'pre_generate') and num(duration) and duration < limits[0] - 1e-7:
                    review = shot.get('short_shot_review')
                    if 'short_shot_review' not in shot:
                        if short_review_rows is None:
                            short_review_rows = batch_runtime.short_shot_reviews(sys.modules[__name__], p, file_check)
                        review = short_review_rows.get(where)
                    valid_review = (isinstance(review, dict) and review.get('status') == 'reviewed'
                                    and isinstance(review.get('reason'), str) and review['reason'].strip()
                                    and review.get('basis') in SHORT_SHOT_REVIEW_BASES)
                    if not valid_review:
                        err('SHORT_SHOT_REVIEW_REQUIRED', where,
                            'duration %.3fs is below shot_min %.3fs; record reviewed reason, basis and evidence' % (duration, limits[0]))
                    elif file_check(review.get('evidence'), root, where + ':short_shot_review') is None:
                        err('SHORT_SHOT_EVIDENCE_REQUIRED', where)
                for field in ('purpose', 'transition', 'framing', 'camera', 'angle_key', 'space', 'picture', 'sfx'):
                    if not isinstance(shot.get(field), str) or not shot[field].strip():
                        err('SHOT_FIELD_REQUIRED', where, field)
                graphic = column_contract.enabled(project) and column_contract.source_graphic(shot)
                declaration_errors = column_contract.camera_declaration_errors(shot, graphic=graphic,
                    wide=project.get('config', {}).get('wide_shot_contract') == 'ordinary-wide/1',
                    source=shot.get('motion') == 'unknown' and remake_contract.current_author_camera(project, shot, root))
                if not scoped_wide_member(project, shot, episode, root, units=all_units):
                    for code in declaration_errors:
                        err(code, where)
                for code in adjacent_camera_errors(prior_shot, shot, project=project, episode=episode,
                                                   previous_episode=prior_shot_episode, root=root,
                                                   verified_transfer_pair=where in source_targets and prior_shot_key in source_targets):
                    message = (f'{prior_shot_key} → {where}：' + visible_cut_detail(prior_shot, shot)
                               if code.startswith('VISIBLE_CUT_') else '')
                    err(code, where, message)
                visible = shot.get('visible_ids', [])
                if not isinstance(visible, list) or len(visible) != len(set(visible)) or set(visible) - set(names):
                    err('VISIBLE_IDENTITY_INVALID', where)
                visibility_checks(shot, names, where, err, group_ids=group_ids)
                if shot_design.enabled(project):
                    for code, detail in shot_design.errors(shot, known_units=all_units, names=names, items=by_id,
                                                          project=project, verified_transfer=where in source_targets):
                        err(code, where, detail)
                    if 'shot_design' in shot and (shot.get('sfx') != shot_design.sfx_text(shot)
                            or shot.get('transition') != shot_design.transition_text(shot)):
                        err('SHOT_DESIGN_PROJECTION_STALE', where)
                state_fact_checks(shot, prior_shot, where, err)
                if functional_empty_shot(shot, all_units, episode=episode, graphic=graphic) and shot.get('empty_purpose') == 'establishing':
                    establishing_count += 1
                for code in empty_shot_sequence_errors(shot, prior_shot, graphic=graphic,
                        previous_graphic=bool(prior_shot and column_contract.enabled(project)
                                              and column_contract.source_graphic(prior_shot)),
                        at_opening=episode_start and shi == 0, establishing_count=establishing_count,
                        units=all_units, episode=episode, previous_episode=prior_shot_episode):
                    err(code, where)
                for code in empty_shot_function_errors(shot, duration, graphic=graphic, units=all_units, episode=episode, source_verified=where in source_targets):
                    err(code, where)
                actions = shot.get('action_ids', [])
                if not isinstance(actions, list):
                    err('ACTION_LIST_INVALID', where); actions = []
                for uid in actions:
                    u = all_units.get(uid)
                    if not u or u['type'] != 'action' or u['episode'] != episode:
                        err('ACTION_SOURCE_WRONG', where, str(uid))
                    else:
                        if uid not in covered: action_order.append(uid)
                        covered.add(uid)
                rids = shot.get('resource_ids', [])
                if not isinstance(rids, list) or len(rids) != len(set(rids)):
                    err('SHOT_RESOURCE_LIST_INVALID', where); rids = []
                used_resources.update(rids)
                contexts=shot.get('context_resource_ids',[])
                if not isinstance(contexts,list) or len(contexts)!=len(set(contexts)):
                    err('CONTEXT_RESOURCE_LIST_INVALID',where);contexts=[]
                for rid in contexts:
                    if rid not in by_id or by_id[rid].get('kind')=='audio':err('CONTEXT_RESOURCE_UNKNOWN_OR_AUDIO',where,str(rid))
                used_resources.update(contexts)
                facts=shot.get('state_facts',{})
                if isinstance(facts,dict):
                    scene=facts.get('scene',{})
                    if isinstance(scene,dict) and scene:
                        rid=scene.get('resource_id');item=by_id.get(rid,{})
                        if rid not in rids or item.get('kind')!='scene':err('SCENE_FACT_WRONG_REFERENCE',where)
                        for key,value in scene.get('fixed_geometry',{}).items():
                            if key in item.get('fixed_geometry',{}) and value!=item['fixed_geometry'][key]:err('SCENE_FIXED_GEOMETRY_MISMATCH',where,key)
                        if scene.get('camera_view') and item.get('camera_view') and scene['camera_view']!=item['camera_view']:err('SCENE_CAMERA_VIEW_MISMATCH',where)
                    for prop in facts.get('props',[]):
                        if isinstance(prop,dict):
                            rid=prop.get('resource_id')
                            if rid not in rids+contexts or by_id.get(rid,{}).get('kind')!='prop':err('PROP_INSTANCE_WRONG_REFERENCE',where,str(rid))
                            if prop.get('holder') is not None and prop['holder'] not in names:err('PROP_HOLDER_UNKNOWN',where)
                for rid in rids:
                    item = by_id.get(rid)
                    if not item:
                        err('UNKNOWN_ASSET_REFERENCE', where, str(rid)); continue
                    if item.get('kind') == 'audio':
                        err('AUDIO_USED_AS_VISUAL_RESOURCE', where)
                    if item.get('kind') in ('character', 'animal') and item.get('entity_id') not in visible:
                        err('VISUAL_ASSET_WRONG_ENTITY', where, rid)
                for identity in visible:
                    matching = [x for x in rids if x in by_id and by_id[x].get('entity_id') == identity and by_id[x].get('kind') in ('character', 'animal')]
                    if not matching and not names.get(identity, {}).get('direct_description'):
                        warn('VISIBLE_IDENTITY_IMAGE_PENDING', where, identity)
                        if single_segment(identity,batch,names):err('SINGLE_SEGMENT_DIRECT_DESCRIPTION_REQUIRED',where,identity)
                        if stage == 'pre_generate': err('VISIBLE_IDENTITY_IMAGE_REQUIRED', where, identity)
                    elif not matching and not single_segment(identity,batch,names):
                        warn('RECURRING_CHARACTER_IMAGE_PENDING',where,identity)
                        if stage=='pre_generate':err('RECURRING_CHARACTER_IMAGE_REQUIRED',where,identity)
                allowed_codes = {by_id[r]['code'] for r in rids+contexts+context_ids if r in by_id}
                usage = shot.get('state_usage', {})
                if not valid_state_usage(usage, rids):
                    err('STATE_USAGE_INVALID', where)
                    usage = {}
                for group in state_usage_groups(rids, by_id):
                    if not set(group) <= set(usage):
                        err('MULTI_STATE_USAGE_REQUIRED', where, ','.join(group))
                for rid, note in usage.items():
                    generated(note, where + ':state_usage.' + rid, allowed_codes)
                for field in ('transition', 'framing', 'camera', 'space', 'picture', 'sfx'):
                    generated(shot.get(field, ''), where + ':' + field, allowed_codes)
                if isinstance(link, dict) and isinstance(link.get('end_state'), str):
                    generated(link['end_state'], where + ':end_state', allowed_codes)
                utterances = shot.get('speech', [])
                if not isinstance(utterances, list):
                    err('SPEECH_LIST_INVALID', where); utterances = []
                kinds, last_window = set(), -1.0
                for sp in utterances:
                    uid = sp.get('unit_id')
                    u = all_units.get(uid)
                    if not u or u['type'] not in SPEECH_TYPES or u['episode'] != episode:
                        err('SPEECH_SOURCE_WRONG', where, str(uid)); continue
                    try:
                        dialogue_location(u, sp, shot.get('visible_ids', []))
                    except ValueError as exc:
                        err(str(exc), where)
                    kinds.add('narration' if u['type'] in ('vo', 'os') else 'dialogue')
                    a, b = sp.get('start'), sp.get('end')
                    if not isinstance(a, int) or isinstance(a, bool) or not isinstance(b, int) or isinstance(b, bool) or not 0 <= a < b <= len(u['text']):
                        err('SPEECH_RANGE_INVALID', where); continue
                    heard.append((uid, a, b))
                    va, vb = sp.get('window_start'), sp.get('window_end')
                    if not valid_speech_window(va,vb,duration,last_window,epsilon=1e-7):
                        err('SPEECH_WINDOW_INVALID', where)
                    else:
                        last_window = vb
                        timing = planned_speech_timing(u['text'][a:b], vb - va)
                        if timing and timing['attention']:
                            warn(timing['attention']['code'], where, timing['attention']['message'])
                    identities = speaker_ids(u)
                    vids = voice_ids(sp)
                    valid_shape = valid_binding(u, sp, routes)
                    voice = routes.get(vids[0]) if vids else None
                    if not valid_shape:
                        err('SPEAKER_OR_MODE_AUDIO_MISMATCH', where, str(vids))
                    else:
                        for identity, vid in zip(identities, vids):
                            route = routes.get(vid)
                            if not route or route.get('entity_id') != identity or u['type'] not in route.get('modes', []):
                                err('SPEAKER_OR_MODE_AUDIO_MISMATCH', where, str(vid))
                            elif not external_narration or u['type'] in DIALOGUE_TYPES:
                                used_voices.add(vid)
                    if not isinstance(sp.get('performance'), str) or not sp['performance'].strip():
                        err('SPEECH_PERFORMANCE_REQUIRED', where)
                    else:
                        generated(sp['performance'], where + ':performance', {routes[v].get('code') for v in vids if v in routes})
                    # Subject, intent and visible acting require current semantic review, not word hits.
                    # Adopted speech slices are deliberately not scanned as generation instructions.
                if len(kinds) > 1 and not external_narration:
                    err('NARRATION_DIALOGUE_COLLISION', where)
                total += duration
                prior_shot = shot
                prior_shot_episode = episode
                prior_shot_key = where
            if total > limits[2] + 1e-7:
                err('SEGMENT_DURATION_EXCEEDED', str(sid))
        if stage != 'plan':
            if set(target) != seen_episodes:
                err('EPISODE_SEGMENT_COVERAGE')
            expected = [u for u in original if u['episode'] in target]
            for u in expected:
                if u['type'] == 'action' and u['id'] not in covered:
                    err('ACTION_COVERAGE_MISSING', u['id'])
            if action_order != [u['id'] for u in expected if u['type'] == 'action']:
                err('ACTION_FIRST_APPEARANCE_ORDER_WRONG')
            cursor, heard_order = {}, []
            for uid, a, b in heard:
                if a != cursor.get(uid, 0):
                    err('SPEECH_OMITTED_DUPLICATED_OR_REORDERED', uid)
                cursor[uid] = b
                if not heard_order or heard_order[-1] != uid: heard_order.append(uid)
            expected_order = [u['id'] for u in expected if u['type'] in SPEECH_TYPES]
            if heard_order != expected_order:
                err('SPEECH_ORDER_OR_COVERAGE_WRONG')
            for u in expected:
                if u['type'] in SPEECH_TYPES and cursor.get(u['id']) != len(u['text']):
                    err('SPEECH_INCOMPLETE', u['id'])
            for gap in speech_gap_findings(batch):
                emit=err if gap['level']=='error' or stage in ('delivery','pre_generate') and gap['code']=='SPEECH_GAP_SENTENCE_REVIEW_REQUIRED' else warn
                emit(gap['code'],gap['where'],gap['detail'])
        for vid in used_voices:
            route = routes[vid]
            video=route.get('design',{}).get('video')
            if not voice_sample_archived(route) and isinstance(video,dict) and video.get('visual_resource_id'):
                used_resources.add(video['visual_resource_id'])
            if route['state'] == 'available': used_resources.add(route['resource_id'])
            elif route['state'] == 'pending' and stage == 'pre_generate':
                warn('PERSONAL_VOICE_PENDING', vid, route.get('note', '待补'))
                if stage == 'pre_generate': err('PERSONAL_VOICE_REQUIRED_FOR_GENERATION', vid)
        for rid in used_resources:
            item = by_id.get(rid)
            if not item: continue
            if item.get('kind') == 'audio' and stage != 'pre_generate': continue
            if item.get('selection') != 'adopted':
                if stage == 'pre_generate': err('ASSET_NOT_ADOPTED', rid)
                else: warn('ASSET_NOT_ADOPTED_TEXT_ONLY', rid)
            media = file_check(item.get('file'), rp.parent, 'asset:' + rid, required=stage == 'pre_generate')
            if media:
                for review_kind in ('technical', 'auditory' if item.get('kind') == 'audio' else 'visual'):
                    rv = item.get('reviews', {}).get(review_kind, {})
                    if rv.get('status') != 'pass' or not sha_equal(rv.get('subject_sha256'), digest(media)) or not rv.get('reviewer') or not rv.get('scope'):
                        (err if stage == 'pre_generate' else warn)('ASSET_REVIEW_NOT_CURRENT', rid, review_kind)
                    elif stage == 'pre_generate': file_check(rv.get('evidence'), rp.parent, rid + ':' + review_kind)
                if item.get('kind') == 'audio':
                    from voice_video import CONTRACT, decoded_duration_matches, sample_duration_limit
                    current_sample = item.get('sample_contract') == CONTRACT
                    sample_limit = sample_duration_limit(item)
                    duration = item.get('duration_seconds')
                    if media.suffix.lower() == '.wav':
                        import wave
                        try:
                            with wave.open(str(media), 'rb') as f:
                                duration = f.getnframes() / f.getframerate()
                                # A declared frame count does not prove the payload exists.
                                expected_bytes = f.getnframes() * f.getnchannels() * f.getsampwidth()
                                if duration <= sample_limit:
                                    actual_bytes = 0
                                    while True:
                                        chunk = f.readframes(4096)
                                        if not chunk: break
                                        actual_bytes += len(chunk)
                                    if actual_bytes != expected_bytes or actual_bytes == 0:
                                        raise wave.Error('Empty or truncated WAV payload')
                        except (wave.Error, EOFError, OSError, ValueError, ZeroDivisionError): (err if stage == 'pre_generate' else warn)('AUDIO_FILE_INVALID', rid)
                    elif stage in ('delivery', 'pre_generate'):
                        technical = item.get('reviews', {}).get('technical', {})
                        probe = technical.get('probe', {})
                        if technical.get('status') != 'pass' or not sha_equal(technical.get('subject_sha256'), digest(media)) or not technical.get('reviewer') or not technical.get('scope'):
                            (err if stage == 'pre_generate' else warn)('AUDIO_PROBE_EVIDENCE_REQUIRED', rid, 'Current technical review required before non-WAV generation')
                        else:
                            file_check(technical.get('evidence'), rp.parent, rid + ':duration_probe', required=stage == 'pre_generate', changed_required=stage == 'pre_generate')
                        if not isinstance(probe, dict) or not isinstance(probe.get('tool'), str) or not probe.get('tool', '').strip() or not num(probe.get('duration_seconds')):
                            (err if stage == 'pre_generate' else warn)('AUDIO_PROBE_MEASUREMENT_REQUIRED', rid)
                        elif not num(duration) or abs(probe['duration_seconds'] - duration) > 1e-6:
                            (err if stage == 'pre_generate' else warn)('AUDIO_PROBE_DURATION_MISMATCH', rid)
                        elif current_sample and not decoded_duration_matches(probe, duration):
                            err('AUDIO_DECODED_DURATION_EVIDENCE_REQUIRED', rid)
                    if not num(duration):
                        (err if stage == 'pre_generate' else warn)('AUDIO_DURATION_UNVERIFIED', rid)
                    elif duration > sample_limit or duration <= 0:
                        code = 'AUDIO_SAMPLE_OVER_10S_OR_EMPTY' if current_sample else 'AUDIO_SAMPLE_OVER_4S_OR_EMPTY'
                        (err if stage == 'pre_generate' else warn)(code, rid)
        if stage in ('delivery', 'pre_generate'):
            current = snapshot(p)
            validate_continuity_review(p, batch, current, root, err, file_check, warn, rhythm=production_report.get('visual_rhythm'))
            for phase in ('first', 'second', 'general'):
                review = batch.get('reviews', {}).get(phase, {})
                if review.get('status') != 'pass' or not sha_equal(review.get('subject_sha256'), current) or not review.get('reviewer') or not review.get('findings'):
                    err('HUMAN_REVIEW_MISSING_OR_STALE', phase)
                else: file_check(review.get('evidence'), root, phase)
            collaboration = cfg.get('collaboration', 'required')
            if collaboration == 'required':
                consensus = batch.get('reviews', {}).get('independent', {})
                if not sha_equal(consensus.get('subject_sha256'), current) or not consensus.get('functions'):
                    err('INDEPENDENT_REVIEW_MISSING_OR_STALE')
                else:
                    function_ids = {f.get('id') for f in consensus['functions'] if isinstance(f, dict)}
                    if not set(CONTINUITY_DOMAINS) <= function_ids:
                        err('INDEPENDENT_CONTINUITY_COVERAGE_MISSING')
                    if 'quality' not in function_ids:
                        err('INDEPENDENT_QUALITY_COVERAGE_MISSING')
                    if len(function_ids) != len(consensus['functions']):
                        err('INDEPENDENT_FUNCTION_ID_INVALID_OR_DUPLICATE')
                    for func in consensus['functions']:
                        points = func.get('points', [])
                        reviewers = func.get('reviewers', [])
                        if len(set(reviewers)) < 2 or not points or len({x.get('id') for x in points}) != len(points):
                            err('INDEPENDENT_POINTS_OR_REVIEWERS_INVALID', func.get('id', ''))
                        if any(x.get('root') != 'agree' or x.get('buddy') != 'agree' or not x.get('reason')
                               for x in points) or func.get('blocking_issues'):
                            err('INDEPENDENT_CONSENSUS_NOT_REACHED', func.get('id', ''))
                        for key in ('root_initial', 'buddy_initial', 'discussion'):
                            file_check(func.get(key), root, func.get('id', '') + ':' + key)
            elif collaboration == 'best_available':
                if cfg.get('host_or_user_requires_independent') is not False or cfg.get('independent_available') is not False or not cfg.get('unavailability_reason'):
                    err('SINGLE_REVIEW_DOWNGRADE_NOT_JUSTIFIED')
                else: warn('INDEPENDENT_NOT_COMPLETED_SINGLE_REVIEW_ONLY')
            else: err('COLLABORATION_CONFIG_INVALID')
            for issue in batch.get('issues', []):
                if issue.get('status') != 'resolved': err('OPEN_BLOCKING_ISSUE', str(issue.get('id')))
        for conflict in resources.get('identity_conflicts', []):
            if not isinstance(conflict,dict):err('IDENTITY_CONFLICT_ROW_INVALID');continue
            if conflict.get('status') != 'resolved':
                (err if stage in ('delivery','pre_generate') else warn)('IDENTITY_PENDING',str(conflict.get('id')),str(conflict.get('reason','')))
            elif not conflict.get('resolution'):
                err('IDENTITY_RESOLUTION_EVIDENCE_REQUIRED',str(conflict.get('id')))
            else:file_check(conflict.get('evidence'),root,str(conflict.get('id'))+':identity_resolution')
        for seg in segments:
            try:
                incoming=handoff_data(project,resources,batch,seg)
            except VisualReferenceError as exc:
                err(exc.code,exc.where,str(exc));continue
            header_visual_codes = {by_id[rid]['code'] for rid in segment_resource_ids(seg) if rid in by_id and by_id[rid].get('kind') != 'audio'}
            header_audio_codes = {routes[vid].get('code') for vid in generation_voice_ids(project, batch, [seg]) if vid in routes}
            for field in ('constraints', 'global_scene', 'sound'):
                allowed = header_audio_codes if field == 'sound' else header_visual_codes
                try:
                    value = segment_sound(project, batch, seg, generation=True) if field == 'sound' else seg.get(field, '')
                except ValueError as exc:
                    err(str(exc), str(seg.get('id')) + ':' + field)
                    continue
                generated(value, str(seg.get('id')) + ':' + field, allowed,
                          code_error='HEADER_UNDECLARED_OR_WRONG_ROLE_CODE')
            graphic_only = column_contract.enabled(project) and seg.get('shots') and all(
                column_contract.source_graphic(sh) for sh in seg['shots'])
            if not graphic_only:
                generated(cfg.get('fixed_opening', ''), str(seg.get('id')) + ':fixed_opening', header_visual_codes | header_audio_codes)
            for field in (('state',) if compact_continuation or seg.get('continuation', {}).get('use') else ('reason', 'state')):
                generated(seg.get('continuation', {}).get(field, ''), str(seg.get('id')) + ':continuation.' + field, header_visual_codes)
            generated(seg.get('continuation',{}).get('edit_plan',{}).get('reason',''),str(seg.get('id'))+':continuation.edit_reason',header_visual_codes)
            handoff_codes=header_visual_codes|{r['code'] for r in incoming['rows']}
            for i,sh in enumerate(seg.get('shots',[]),1):
                generated(incoming['texts'][id(sh)],str(seg.get('id'))+'/shot%02d:incoming'%i,handoff_codes)
            for r in incoming['rows']:
                generated(r.get('purpose',''),str(seg.get('id'))+':handoff_definition',handoff_codes)
                generated(r.get('name',''),str(seg.get('id'))+':handoff_name',music='label')
            # These labels/descriptions are also emitted; only used identities/resources matter.
            used_ids = {i for sh in seg.get('shots', []) for i in sh.get('visible_ids', []) + sh.get('visibility', {}).get('offscreen_ids', [])}
            used_rids = set(segment_resource_ids(seg))
            for sh in seg.get('shots', []):
                for sp in generation_speech(project, all_units, sh):
                    for vid in voice_ids(sp):
                        route = routes.get(vid, {})
                        if route.get('entity_id') in names:
                            used_ids.add(route['entity_id'])
                        if route.get('resource_id'):
                            used_rids.add(route['resource_id'])
                        if route.get('state') == 'described':
                            generated(route.get('description', ''), str(seg.get('id')) + ':voice.description', set())
                        if voice_sample_archived(route):
                            continue
                        design=route.get('design',{})
                        if isinstance(design,dict):
                            generated(design.get('description',''),str(seg.get('id'))+':voice.design',set())
                            for i,line in enumerate(design.get('sample_lines',[]) if isinstance(design.get('sample_lines'),list) else []):
                                generated(line,str(seg.get('id'))+':voice.demo'+str(i+1),set(),music='label')
                            if 'video' in design:
                                from voice_video import texts
                                try:
                                    visual_codes={r.get('code') for r in voice_sample_items(resources).values()
                                        if r.get('id')==design.get('video',{}).get('visual_resource_id')
                                        and r.get('entity_id')==route.get('entity_id') and r.get('kind') in ('character','animal')} if isinstance(design['video'],dict) else set()
                                except ValueError:visual_codes=set()  # The shared validator retains the planning error.
                                for field,value in texts(design['video']):
                                    # New sample directions have no adopted source-literal exemption.
                                    scan=value.translate(str.maketrans('', '', '“”«»「」『』‘’\"\''))
                                    generated(scan,str(seg.get('id'))+':voice.'+field,visual_codes)
                        if isinstance(design,dict) and ('sample_video' in design or 'narration_sample' in design):
                            try:samples=voice_samples(route)
                            except ValueError:samples=[]  # validate_voices already reports the malformed contract.
                            from voice_video import texts
                            for selector,_,sample in samples:
                                sd=sample['design'];prefix=str(seg.get('id'))+':voice.'+('narration_sample.' if selector=='narration' else '')
                                if selector=='narration':
                                    generated(sd.get('description',''),prefix+'description',set())
                                    for i,line in enumerate(sd.get('sample_lines',[]) if isinstance(sd.get('sample_lines'),list) else []):
                                        generated(line,prefix+'demo'+str(i+1),set(),music='label')
                                if 'sample_video' in sd:
                                    try:codes={item.get('code') for item in voice_sample_images(sample,resources)}
                                    except ValueError:codes=set()
                                    for field,value in texts(sd['sample_video'],'sample_video'):
                                        scan=value.translate(str.maketrans('', '', '“”«»「」『』‘’\"\''))
                                        generated(scan,prefix+field,codes)
            for identity in used_ids:
                entry = names.get(identity, {})
                generated(entry.get('name', ''), str(seg.get('id')) + ':name.' + identity, music='label')
            for rid in used_rids:
                item = by_id.get(rid, {})
                label = names.get(item.get('entity_id'), {}).get('name') or item.get('name') or item.get('entity_id', '')
                generated(label, str(seg.get('id')) + ':resource.name.' + str(rid), music='label')
            aliases = {}
            for identity, alias in temporary_references(names, by_id, seg).items():
                # Match actual per-shot definition selection, including mixed formal/temporary use.
                generated(names[identity]['direct_description'], str(seg.get('id')) + ':direct_description.' + identity, header_visual_codes, definition=True)
                if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', alias) or alias in aliases and aliases[alias] != identity:
                    err('TEMP_IDENTITY_ALIAS_AMBIGUOUS', str(seg.get('id')), alias)
                if re.fullmatch(CODE.pattern, alias, re.IGNORECASE):
                    err('TEMP_ALIAS_BORROWS_RESOURCE_CODE', str(seg.get('id')), alias)
                aliases[alias] = identity
            if not presentation_valid:
                continue
            try:compiled_text=render_segment(project,resources,batch,seg)
            except VisualReferenceError as exc:
                err(exc.code,exc.where,str(exc));continue
            compiled_by_segment[seg['id']]=compiled_text
            global_text=visual_text(seg.get('global_scene',''),names,resources,seg)
            character_codes={r['code'] for r in segment_rows(project,resources,batch,seg) if r.get('kind') in ('character','animal')}
            for code in global_character_references(global_text, character_codes):
                err('A_GLOBAL_SCENE_CHARACTER_REFERENCE',str(seg.get('id')),code)
            if seg.get('continuation',{}).get('use') is True and seg['continuation'].get('status')=='planned':
                if positive_tail_claim(compiled_text) or positive_tail_claim(seg['continuation'].get('state','')):
                    err('PLANNED_TAIL_CANNOT_CLAIM_ADOPTED',str(seg.get('id')))
        intake = resources.get('upstream', {}).get('asset_intake') or {}
        if intake.get('baseline_status') == 'approved_design_pending_text':
            warn('UPSTREAM_DESIGN_TEXT_NOT_SYNCED', message='Keep adopted prompt script explicit; upstream status has not been changed')
        if intake.get('baseline_status') == 'unresolved':
            (err if stage == 'pre_generate' else warn)('UPSTREAM_BASELINE_UNRESOLVED')
        for conflict in intake.get('conflicts', []):
            if conflict.get('status') == 'resolved': continue
            requirements = resources.get('upstream', {}).get('requirements', [])
            affected = {r for req in requirements if req.get('id') in conflict.get('requirement_ids', []) for r in req.get('resource_ids', [])}
            if affected & used_resources:
                (err if stage == 'pre_generate' else warn)('UPSTREAM_USED_ASSET_CONFLICT', str(conflict.get('id')))
        if stage in ('draft', 'delivery', 'pre_generate'):
            sound_readiness = sound_decisions.validate_bound(sys.modules[__name__], p, batch, err, file_check)
        if stage in ('delivery','pre_generate') and shot_design.enabled(project):
            submission = segment_review.queue(sys.modules[__name__], p,
                loaded=(p,project,rp,resources,bp,batch), compiled=compiled_by_segment)
            creative_review = submission['creative_review']
            checked.extend(submission['checked_inputs'])
            for code in creative_review['errors']:
                err(code, 'author_plan')
            for row in creative_review['segments'] + creative_review['episodes']:
                if row['status'] != 'reviewed':
                    err('CREATIVE_REVIEW_UNRESOLVED',row['id'],row['status'] + ' ' + ','.join(row['missing_roles']))
                for issue in row.get('errors', []):
                    finding = {'code':issue['code'], 'where':issue['target'], 'message':issue['detail']}
                    if finding not in errors:
                        errors.append(finding)
            if creative_review['status'] != 'reviewed' and not creative_review['segments']:
                err('CREATIVE_REVIEW_EMPTY')
        fp = snapshot(p)
        rules_fp = snapshot(p, scope='rules')
        if split:
            # Presentation comes from the per-segment text already rendered above.
            render_fp = object_hash({'render_version': render_version(project), 'phrasing': phrasing_ids(project),
                                     'rendered': [[seg['id'], text_sha(compiled_by_segment[seg['id']])]
                                                  for seg in batch.get('segments', []) if seg['id'] in compiled_by_segment]})
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError) as exc:
        if isinstance(exc,VisualReferenceError):err(exc.code,exc.where,str(exc))
        else:err('INPUT_UNREADABLE_OR_SCHEMA_INVALID', message=str(exc))
        fp = rules_fp = render_fp = None
    return {'status': 'BLOCKED' if errors else ('PLAN_RECORDS_CURRENT' if stage == 'plan' else 'PROMPT_RECORDS_CURRENT'),
            'check_kind': 'prompt_generation', 'version': VERSION, 'stage': stage, 'check_version': effective_checker,
            'workflow_contract_version': task_contract, 'signature_schema': 2 if split else 1,
            'subject_sha256': fp, 'render_sha256': render_fp, 'rules_sha256': rules_fp,
            'errors': errors, 'warnings': warnings,
            'planned_speech_coverage': prompt_presentation.timing_report(speech_coverage),
            'planned_speech_chain_timing': prompt_presentation.timing_report(speech_chains),
            'planned_narration_rate': prompt_presentation.timing_report(narration_rate),
            'planned_narration_joins': prompt_presentation.timing_report(narration_joins),
            'planned_short_word_windows': prompt_presentation.timing_report(short_windows),
            'creative_review': creative_review,
            'checked_inputs': list({(x['path'], x['sha256']): x for x in checked}.values()),
            'execution': execution_identity(),
            'readiness': {'text_records': 'blocked' if errors else 'current',
                          'sound_decisions': sound_readiness,
                          'material_dependencies': 'pending' if warnings else 'records_only',
                          'media_effects': 'not_tested', 'native_binding': 'unverified'},
            'quality_verified_by_tool': False, 'semantic_verified_by_tool': False, 'native_binding_verified': False,
            'limits': 'Declared source/index equality, reference/timing/coverage and evidence bytes only. Reading, semantic creativity, actual viewing/listening, human independence and user adoption are not proved.'}


def handoff_data(project,resources,batch,seg):
    names=load(resolve(project['sources']['names'],Path(project['_path']).parent))
    result=derive_handoff(names,resources,batch,seg,effective_items,visual_text,segment_resource_ids,VisualReferenceError,
                         brief=shot_design.enabled(project))
    if column_contract.enabled(project):
        items={r['id']:r for r in effective_items(resources)+resources.get('pending_images',[])}
        for row in result['rows']:
            item=items.get(row.get('resource_id'),{})
            if row['kind'] in ('prop','scene') and item.get('name'):
                row['name']=item['name']
    return result


def segment_rows(project, resources, batch, seg):
    names = load(resolve(project['sources']['names'], Path(project['_path']).parent))
    items = {r['id']: r for r in effective_items(resources)}
    items.update({r['id']: dict(r, file=None, selection='待补，无文件') for r in resources.get('pending_images', [])})
    routes = {r['id']: r for r in resources['voice_routes']}
    used = segment_resource_ids(seg)
    on_screen = {r for sh in seg['shots'] for r in sh.get('resource_ids', [])}
    vids = generation_voice_ids(project, batch, [seg])
    display_audio={}
    for vid in vids:
        route=routes[vid]
        if route.get('resource_id'):
            display_audio[vid]=route['resource_id']
    used = list(dict.fromkeys(used + list(display_audio.values())))
    rows = []
    for rid in used:
        r = items[rid]
        name=names.get(r.get('entity_id'), {}).get('name') or r.get('name') or r['entity_id']
        if column_contract.enabled(project) and r['kind'] in ('prop','scene') and r.get('name'):
            name=r['name']
        rows.append({'code': r['code'], 'name': name,
                     'entity_id': r['entity_id'], 'state_id': r.get('state_id'), 'version': r.get('version'),
                     'kind': r['kind'], 'purpose': ('画外/关系参考，不新增出镜；' if rid not in on_screen and r['kind']!='audio' else '') + str(r.get('state_id') or '') + ' / ' + str(r.get('usage', [])),
                     'reference_role': 'visible' if rid in on_screen else ('voice' if r['kind']=='audio' else 'context'),
                     'file': r.get('file'), 'status': r.get('selection'), 'resource_id': rid,
                     'delivery_filename': r['code'] + '_' + Path(r['file']['path']).name if r.get('file') else None})
    for vi,v in enumerate(vids):
        route = routes[v]
        if v not in display_audio and not any(row['kind'] == 'audio' and row['code'] == route.get('code')
                and row.get('entity_id') == route.get('entity_id') for row in rows):
            rows.append({'code': route.get('code') or 'voice'+chr(65+vi), 'name': names[route['entity_id']]['name'], 'kind': 'audio',
                         'entity_id': route['entity_id'], 'state_id': None, 'version': None,
                         'purpose': ','.join(route['modes']) + ' / ' + route['description'], 'file': None,
                         'status': '文字描述，无独立文件' if single_segment(route['entity_id'],batch,names) else '音频引用',
                         'existing_filenames': [], 'resource_id': None})
    for identity, alias in temporary_references(names, items, seg).items():
        visible = any(identity in sh.get('visible_ids', []) for sh in seg['shots'])
        rows.append({'code': alias, 'name': names[identity]['name'], 'kind': 'character', 'entity_id': identity,
                     'state_id': None, 'version': None, 'purpose': names[identity]['direct_description'],
                     'reference_role': 'visible' if visible else 'context',
                     'file': None, 'status': '文字描述，无独立文件', 'resource_id': None})
    c = seg.get('continuation', {})
    if c.get('use'):
        rows.append({'code': '尾帧依赖', 'name': c.get('from', ''), 'kind': 'continuation',
                     'entity_id': None, 'state_id': None, 'version': None,
                     'purpose': c.get('reason', '') + '；' + c.get('state', ''), 'file': None,
                     'status': '已采用，实物与依据已登记' if fixed_export.adopted_ready(sys.modules[__name__], project.get('_path'), c) else ('采用依据待核，无已确认尾帧；不代表绑定' if c.get('status') == 'adopted' else '计划待落实，无已采用尾帧；不代表绑定'),
                     'resource_id': None})
    for r in handoff_data(project,resources,batch,seg)['rows']:
        row=dict(r)
        row['delivery_filename']=r['code']+'_'+Path(r['file']['path']).name if r.get('file') and resolve(r['file'],Path(project['_path']).parent).is_file() else None
        rows.append(row)
    if column_contract.enabled(project):
        for row in rows:
            if row['kind'] in ('character', 'animal', 'audio'):
                row['name'] = reference_text.public_label(names.get(row.get('entity_id'), {}),
                    row['name'], language=production_language(project))
    return rows


def visual_text(text, names, resources, seg, shot=None, *, field=None):
    """Resolve only current selected references; source speech is never sent here."""
    if text_contract.image_work_note(text):
        raise VisualReferenceError('IMAGE_WORK_NOTE_IN_PROMPT', seg.get('id', '') + ':' + str(field), text)
    items={x['id']:x for x in effective_items(resources)+resources.get('pending_images',[])}
    return resolve_visual_text(text,names,items,seg,shot,field=field)


def text_character_aliases(rows):
    return {r['entity_id']: r['code'] for r in rows if r['kind'] == 'character'
            and r['status'] == '文字描述，无独立文件' and r.get('reference_role') != 'handoff'}


def shot_identity_label(identity, shot, names, items, aliases):
    codes = [items[r]['code'] for r in shot['resource_ids'] if items[r].get('entity_id') == identity
             and items[r].get('kind') in ('character', 'animal')]
    if len(codes) > 1:
        return '同一人物参考（' + '/'.join(codes) + '）'
    return codes[0] if codes else aliases.get(identity, names[identity]['name'])


def render_segment(project, resources, batch, seg):
    prompt_presentation.validate(project, live_action=False)
    template_errors = text_contract.template_findings(project, resources, batch, segment=seg)
    if template_errors:
        first = template_errors[0]
        raise ValueError(first['code'] + ':' + first['where'])
    language = production_language(project)
    used = {uid for shot in seg.get('shots', []) for uid in shot.get('action_ids', [])}
    units_by_id = {u['id']: u for u in batch['story_units']}
    for shot in seg.get('shots', []):
        budget_error = action_budget_error(shot)
        if budget_error:
            raise ValueError(budget_error)
        errors = source_context_errors(shot, units_by_id, seg['episode'])
        if errors:
            raise ValueError('SOURCE_CONTEXT:' + str(errors))
        used.update(shot.get('source_context_ids', []))
    used.update(ref['unit_id'] for shot in seg.get('shots', []) for ref in shot.get('speech', []))
    for unit in batch['story_units']:
        if unit['id'] in used:
            validate_unit_language(unit, language)
    root = Path(project['_path']).parent
    names = load(resolve(project['sources']['names'], root))
    units = {u['id']: u for u in batch['story_units']}
    items = {r['id']: r for r in effective_items(resources)}
    items.update({r['id']: dict(r, file=None, selection='待补，无文件') for r in resources.get('pending_images', [])})
    routes = {r['id']: r for r in resources['voice_routes']}
    total = sum(sh['duration'] for sh in seg['shots'])
    graphic = column_contract.enabled(project) and all(column_contract.source_graphic(sh) for sh in seg['shots'])
    opening = (str(project['config'].get('frame') or '按本项目配置') + '画幅；平面图文，按源文字与显隐过程呈现。'
               if graphic else prompt_presentation.opening(project))
    lines = ['第%s集 %s段 %s秒' % (seg['episode'], seg['label'], prompt_presentation.seconds_text(total)),
             opening, '本段必要约束：' + (seg.get('constraints') or '无')]
    rows = segment_rows(project, resources, batch, seg)
    ten = shot_design.enabled(project)
    source_targets = (remake_contract.verified_source_timing(project, batch, root)['targets']
                      if ten and any(remake_contract.transfer(sh) for sh in seg['shots']) else set())
    temp_aliases = text_character_aliases(rows)
    incoming=handoff_data(project,resources,batch,seg)
    for heading, kinds in [('出场角色', ('character', 'animal')), ('群像参考', ('group',)),
                           ('场景', ('scene',)), ('道具', ('prop',)), ('音频', ('audio',))]:
        lines.append(heading + '：')
        relevant = [r for r in rows if r['kind'] in kinds and r.get('reference_role')!='handoff']
        for r in relevant:
            if text_contract.image_work_note(r['name']) or (r['status']=='文字描述，无独立文件' and text_contract.image_work_note(r['purpose'])):
                raise VisualReferenceError('IMAGE_WORK_NOTE_IN_PROMPT', seg['id'] + ':definition', r['name'])
            if r.get('reference_role')=='context' and r['kind'] in ('character','animal'):continue
            value=r['purpose'] if r['status']=='文字描述，无独立文件' and r['kind']=='character' else r['code']
            if r['kind']=='audio' and r['code'].startswith('voice'):value+='（'+r['purpose'].split(' / ',1)[-1]+'）'
            anchors=items.get(r.get('resource_id'),{}).get('anchors',[]) if column_contract.enabled(project) and r['kind']=='scene' else []
            anchor_texts=[a if isinstance(a,str) else a.get('text','') for a in anchors if isinstance(a,(str,dict))]
            lines.append(r['name']+'='+value+('（'+ '、'.join(anchor_texts)+'）' if anchor_texts else ''))
        if not relevant:lines.append('无')
    contexts=[r for r in rows if r.get('reference_role')=='context' and r['kind'] in ('character','animal')]
    if contexts:lines.append('画外关系参考（不新增出镜）：'+'；'.join(r['name']+'='+(r['purpose'] if r['status']=='文字描述，无独立文件' else r['code']) for r in contexts))
    historical=[r for r in rows if r.get('reference_role')=='handoff']
    if historical:lines.append('上镜承接参考（不表示本镜出镜）：'+'；'.join(r['name']+'='+(r['purpose'] if not r.get('resource_id') else r['code']) for r in historical))
    c = seg['continuation']
    compact_continuation = prompt_presentation.continuation_display_version(project) == 2
    if type(c.get('use')) is not bool:
        raise ValueError('CONTINUATION_DECISION_REQUIRED:' + seg['id'])
    previous = next((s for s in batch['segments'] if s['id'] == c.get('from')), None)
    locator = ('开镜状态见首镜场景与站位、画面'
               if batch.get('construction_contract') in CONSTRUCTION_CONTRACTS else '人物起态见首镜衔接')
    adopted_tail = c['use'] and previous is not None and fixed_export.adopted_ready(sys.modules[__name__],project.get('_path'),c)
    if adopted_tail:
        continuity = '使用第%s集%s段已采纳视频末帧；' % (previous['episode'], previous['label']) + locator
    elif c['use']:
        source = ('第'+str(previous['episode'])+'集'+str(previous['label'])+'段视频末帧') if previous is not None else '来源待核的视频末帧'
        continuity = '计划使用'+source+'；须待前段实际视频生成并采用后执行，当前仅为文字计划；' + locator
    elif compact_continuation:
        if not isinstance(c.get('reason'), str) or not c['reason'].strip():
            raise ValueError('CONTINUATION_REQUIRED:' + seg['id'])
        continuity = '不使用尾帧'
    else:
        continuity = '不使用上一段尾帧；' + visual_text(c['reason'],names,resources,seg,field='continuation.reason') + '；' + locator
    edit=c.get('edit_plan',{})
    if compact_continuation and c['use']:
        continuity = ('使用第%s集%s段已采纳视频末帧' % (previous['episode'], previous['label'])
                      if adopted_tail else '计划使用' + source + '；实际采用与引用待核')
    if edit and not compact_continuation:
        first_cut=next((i+1 for i,q in enumerate(seg['shots']) if q.get('photography',{}).get('relation')=='cut'),None)
        entry='段首先承接前镜，接住既有动作与状态' if edit.get('entry_relation')=='continue' else '段首切至新取景，保持必要人物动作与状态'
        continuity+='；切镜安排：'+entry+'；'+('本段首次切镜在分镜%02d'%first_cut if first_cut else '本段暂不切镜，仍按整条连续镜头累计时长')+'；'+visual_text(edit.get('reason',''),names,resources,seg,field='continuation.edit_plan.reason')
    lines[2]='本段必要约束：'+visual_text(seg.get('constraints') or '无',names,resources,seg,field='constraints')
    sound_names = {r['code']: r['name'] for r in rows if r['kind'] == 'audio' and r.get('code')}
    sound_text = segment_sound(project, batch, seg, generation=True)
    def sound_label(m):
        name=sound_names.get(m.group(1))
        if not name or sound_text[:m.start()].rstrip().endswith(name):return m.group(0)
        return name+' '+m.group(1)+'：'
    sound_line = re.sub(r'(Audio\d{4})：(?!（)', sound_label, sound_text)
    lines += ['全局场景：' + visual_text(seg['global_scene'],names,resources,seg,field='global_scene'), '延续画面：' + continuity, '声音：' + sound_line]
    if column_contract.enabled(project):
        def shot_sound_type(sh, sp):
            unit = units[sp['unit_id']]
            scope = visible_mouths(sh) if ten else sh.get('visible_ids', [])
            if (ten or 'dialogue_origin' in sp) and dialogue_location(unit, sp, scope) == 'offscreen':
                return 'offscreen'
            return unit['type']
        lines[-1] += '；' + sound_rules(shot_sound_type(sh, sp) for sh in seg['shots']
                                       for sp in generation_speech(project, units, sh))
    for value in lines:
        if text_contract.image_work_note(value):
            raise VisualReferenceError('IMAGE_WORK_NOTE_IN_PROMPT', seg['id'] + ':header', value)
    voice_tags = fixed_export.segment_voice_tags(project, routes, batch, seg)
    source_voice_lines = set()
    current_columns = column_contract.enabled(project)
    projection = None
    single_onset = prompt_presentation.narration_onsets(project)
    sequential = prompt_presentation.sequential_cues(project)
    if prompt_presentation.version(project) == 3:
        try:
            projection = project_segment(batch, seg, project=project)
        except SentenceProjectionError as exc:
            raise VisualReferenceError(exc.code, exc.where, str(exc)) from exc
        except ValueError as exc:
            raise VisualReferenceError('A_STYLE_SENTENCE_PROJECTION_FAILED', seg['id'], str(exc)) from exc
    segment_clock = prompt_presentation.segment_narration_clock(project)
    sentence_rows = {(row['unit_id'], row['start'], row['end']): row
                     for row in projection['rows']} if projection is not None else {}
    previous_frame = fixed_export.previous_copy_frame(sys.modules[__name__], project, resources, batch, seg, names)
    elapsed = 0.0
    for n, sh in enumerate(seg['shots'], 1):
        end = elapsed + sh['duration']
        def vt(text,field):return visual_text(text,names,resources,seg,sh,field=field)
        def identity_label(identity):
            return shot_identity_label(identity, sh, names, items, temp_aliases)
        identities = '、'.join(identity_label(i) for i in sh['visible_ids']) or '无人物'
        narration, dialogue, live = [], [], set()
        events = projection['by_shot'][n-1] if projection is not None else None
        if events is not None:
            if dialogue_only(project):
                events = [event for event in events if units[event['unit_id']]['type'] in DIALOGUE_TYPES]
            speech = [event['speech'] for event in events]
        else:
            speech = generation_speech(project, units, sh)
        sound_types = {units[sp['unit_id']]['type'] for sp in speech} if current_columns else set()
        vo_only = sound_types == {'vo'}
        def performance_error(code,value):
            raise VisualReferenceError(code,seg['id']+'/shot%02d'%n+':performance',value)
        for speech_index, sp in enumerate(speech):
            event = events[speech_index] if events is not None else None
            for performance_part in (event['performance'] if event is not None else [sp['performance']]):
                reference_text.check_placeholders(performance_part,performance_error)
                if text_contract.image_work_note(performance_part):
                    performance_error('IMAGE_WORK_NOTE_IN_PROMPT', performance_part)
            u = units[sp['unit_id']]
            if ((projection is not None and (u['type'] in ('vo', 'dialogue', 'offscreen') or single_onset)) or 'speakers' in u or 'voice_ids' in sp) and not valid_binding(u, sp, routes):
                raise VisualReferenceError('SPEAKER_OR_MODE_AUDIO_MISMATCH', seg['id']+'/shot%02d'%n, str(voice_ids(sp)))
            tags = []
            for identity, vid in zip(speaker_ids(u), voice_ids(sp)):
                voice = routes[vid]
                if single_onset and (u['type'] in ('vo', 'os') or sequential) and not voice.get('code') and has_audio_tag(voice.get('description')):
                    code = 'NARRATION_VOICE_TAG_IN_DIRECTION' if u['type'] in ('vo', 'os') else 'SPEECH_VOICE_TAG_IN_DIRECTION'
                    performance_error(code, '临时声线描述里含额外音色码：' + vid)
                speaker = reference_text.production_name(names[identity], language)
                if column_contract.enabled(project):
                    speaker = reference_text.public_label(names[identity], speaker, language=language)
                label = voice_tags[vid] if u['type'] in ('vo', 'os') else speaker+' '+voice_tags[vid]
                tags.append(label if voice.get('code') else label+'（'+voice['description']+'）')
            tag = '、'.join(tags) + (' 同时' if len(tags) > 1 else '')
            text = event['text'] if event is not None else u['text'][sp['start']:sp['end']]
            performance = event['performance'] if event is not None else sp['performance']
            if isinstance(performance, list):
                performance = '；'.join(dict.fromkeys(performance))
            faces = visible_mouths(sh)
            location = dialogue_location(u, sp, faces if ten else sh['visible_ids'])
            typ = {'vo': 'VO', 'os': '内心OS'}.get(u['type'], '现场对白' if location == 'onscreen' else '画外现场对白')
            live_prefix = '（' + typ + '）' if ten and u['type'] not in ('vo', 'os') else ''
            expression = performance if vo_only or live_prefix else typ + '；' + performance
            if event and event['first'] and event.get('sentence_ending_text'):
                expression += '；' + event['sentence_ending_text']
            sentence = (sentence_rows.get((event['unit_id'], event['sentence_start'], event['sentence_end']))
                        if event is not None else None)
            if event is not None and not event['first']:
                previous = projection['by_shot'][n-2] if n > 1 else []
                if dialogue_only(project):
                    previous = [item for item in previous if units[item['unit_id']]['type'] in DIALOGUE_TYPES]
                mixed_previous = not sequential and len(previous) > 1 and any(item['first'] for item in previous)
                channel = {'vo': '旁白', 'os': '内心独白'}.get(u['type'], '对白')
                carry = '延续上一镜' + ('最后起声的同一句' if mixed_previous else '') + channel
                connector = '' if single_onset and u['type'] in ('vo', 'os') and performance.rstrip().endswith(tuple('。！？；，：…')) else '；'
                carry += '，' + performance + connector + '保持同一声线和气息，不重新起句'
                if sentence['last_shot'] == n-1:
                    ending = event.get('sentence_ending_text')
                    if ending:
                        carry += '，' + ending
                    elif not ten or u['type'] in ('vo', 'os'):
                        carry += '，在本镜自然收尾'
                expression = carry if vo_only or live_prefix else typ + '；' + carry
                if single_onset and u['type'] in ('vo', 'os'):
                    rendered = carry
                elif sequential:
                    people = '、'.join(reference_text.production_name(names[identity], language)
                                      for identity in speaker_ids(u))
                    rendered = live_prefix + people + '（' + expression + '）'
                else:
                    rendered = live_prefix + tag + '（' + expression + '）'
            else:
                rendered = (live_prefix + tag + '（' + expression + '）：“' + text + '”' if current_columns else
                            tag + '：“' + text + '”（' + expression + '）')
            if segment_clock and u['type'] in ('vo', 'os'):
                if event['first']:
                    begin, finish = prompt_presentation.seconds_interval(sentence['window_start'], sentence['window_end'])
                    rendered = f'本段{begin}—{finish}秒，' + rendered
            elif sequential and len(events) > 1:
                begin, finish = prompt_presentation.seconds_interval(event['voice_window_start'], event['voice_window_end'])
                rendered = f'本镜{begin}—{finish}秒，' + rendered
            if u['type'] in ('vo', 'os'): narration.append(rendered)
            else:
                dialogue.append(rendered)
                if u['type'] == 'dialogue' and location == 'onscreen': live.update(identity for identity in speaker_ids(u) if identity in faces)
        # The normal check rejects this too; direct preview must not emit opposite mouth instructions.
        if narration and dialogue:
            raise VisualReferenceError('NARRATION_DIALOGUE_COLLISION', seg['id']+'/shot%02d'%n,
                                       'Separate narration and live speech into designed shots; source speech stays unchanged')
        mouth = ('仅' + '、'.join(identity_label(i) for i in sorted(live)) + '对口型；其余画内人物不说话、不张嘴、不对口型。') if live else '画内人物不说话、不张嘴、不对口型。'
        if not speech and column_contract.enabled(project):
            mouth='画内人物与动物不说台词、不做台词口型。'
        if dialogue and column_contract.enabled(project):
            mouth = ('仅' + '、'.join(identity_label(i) for i in sorted(live)) + '对口型'
                     + ('；可见发言者的嘴唇自然开合，随当前对白同步' if projection is not None else '')
                     + '；其余画内可见嘴部不做台词口型。' if live
                     else '画内可见嘴部不做台词口型。')
        narration_prefix = narration_mouth(project) if current_columns else MOUTH
        if 'vo' in sound_types:
            voice_label = 'VO 画外旁白' if vo_only else 'VO 画外旁白／内心OS'
            narration_prefix = '（' + voice_label + '；' + narration_prefix[1:]
        if text_contract.image_work_note(incoming['texts'][id(sh)]):
            raise VisualReferenceError('IMAGE_WORK_NOTE_IN_PROMPT', seg['id'] + ':handoff', incoming['texts'][id(sh)])
        state_usage = '；素材状态用途：' + '；'.join(items[r]['code'] + '（' + vt(sh['state_usage'][r],'state_usage.'+r) + '）' for r in sh['resource_ids'] if r in sh['state_usage']) if sh.get('state_usage') else ''
        relation=sh.get('photography',{}).get('relation')
        edit_word={'opening':'开篇取景；','cut':'切镜至本镜取景；','continue':'延续前镜，承接动作与状态，不重演已完成动作；'}.get(relation,'')
        transition = (edit_transition(relation,vt(sh['transition'],'transition')) if column_contract.enabled(project)
                      else edit_word + vt(sh['transition'],'transition'))
        if ten:
            design_errors = shot_design.errors(sh, known_units=units_by_id, names=names, items=items, project=project,
                                               verified_transfer=shot_key(seg, n-1) in source_targets)
            if design_errors:
                code, detail = design_errors[0]
                raise VisualReferenceError(code, shot_key(seg, n-1), detail)
            if 'shot_design' in sh and (sh.get('sfx') != shot_design.sfx_text(sh)
                    or sh.get('transition') != shot_design.transition_text(sh)):
                raise VisualReferenceError('SHOT_DESIGN_PROJECTION_STALE', shot_key(seg, n-1), '转场或音效与本镜选型不一致')
            transition = vt(shot_design.transition_text(sh), 'transition')
        if compact_continuation and n == 1 and edit.get('reason') and not ten:
            instruction = visual_text(edit['reason'], names, resources, seg, field='continuation.edit_plan.reason')
            if instruction not in transition:
                transition += '；段首安排：' + instruction
        shown_start, shown_end = prompt_presentation.seconds_interval(elapsed, end)
        narration_separator = '\n    ' if sequential or projection is not None and any(units[sp['unit_id']]['type'] == 'vo' for sp in speech) else '；'
        for sp in speech:
            window = (sp.get('window_start'), sp.get('window_end'))
            if all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in window):
                prompt_presentation.seconds_interval(*window)
                prompt_presentation.seconds_interval(elapsed + window[0], elapsed + window[1])
        if ten:
            lens = vt(shot_design.lens_text(sh, identity_label), 'lens/framing')
            motion = vt(shot_design.motion_text(sh), 'camera')
            vocal = ['人声与动物声：' + vt(shot_design.vocal_text(sh, identity_label), 'vocal')]
            state = (sh.get('shot_design') or {}).get('scene_state')
            scene = '｜'.join(value for value in (column_contract.scene_text(sh, items),
                vt(state, 'space') if state else '', vt(sh['space'], 'space')) if value)
        else:
            lens = vt(column_contract.lens_text(sh), 'lens/framing') if current_columns else sh['size'] + '；' + identities + '；' + vt(sh['framing'], 'framing')
            motion = vt(column_contract.motion_text(sh) if current_columns else sh['camera'], 'camera')
            vocal = []
            scene = (column_contract.scene_text(sh, items) + '｜' if current_columns else '') + vt(sh['space'], 'space')
        lens_line = '镜头：' + lens
        lines += ['', '分镜%02d %s—%s秒' % (n, shown_start, shown_end),
                  '衔接：' + incoming['texts'][id(sh)],
                  '转场：' + transition, lens_line, '运镜：' + motion,
                  ('场景与站位：' if current_columns else '站位：') + scene,
                  '画面：' + vt(sh['picture'],'picture') + state_usage + prompt_presentation.end_state_suffix(project, vt(sh['continuity']['end_state'],'continuity.end_state')) + ('' if narration else '；' + mouth),
                  *vocal, '音效：' + vt(sh['sfx'],'sfx'),
                  '旁白：' + (narration_prefix + narration_separator.join(narration) if narration else '无'),
                  '对白：' + (('\n    '.join(dialogue) if projection is not None else '；'.join(dialogue)) if dialogue else '无')]
        if prompt_presentation.distinct_shots(project):
            previous_frame = fixed_export.check_copy_frame(previous_frame, sh, seg['id']+'/shot%02d'%n, lens_line, vt)
        source_voice_lines.update((len(lines)-2, len(lines)-1))
        elapsed = end
    lines += ['', SOURCE_TEXT_TAIL if column_contract.enabled(project) else TAIL]
    if project.get('workflow_contract_version') == '1.6.7-a':
        for index, line in enumerate(lines):
            # Speech text is a verbatim source slice; authored performance was checked above.
            if index not in source_voice_lines and text_contract.template_layout_break(line):
                raise ValueError('PROMPT_TEMPLATE_STRUCTURE_IN_FIELD:' + seg['id'] + ':compiled')
    return '\n'.join(lines) + '\n'


COPY_JS = """async function cp(id,button){const text=document.getElementById(id).textContent;try{await navigator.clipboard.writeText(text);button.textContent='已复制';}catch(e){const a=document.createElement('textarea');a.value=text;document.body.appendChild(a);a.select();const ok=document.execCommand('copy');a.remove();button.textContent=ok?'已复制':'复制失败，请手动选择正文';}}"""


def page(title, body):
    return '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>' + html.escape(title) + '</title><style>body{max-width:1100px;margin:2rem auto;padding:1rem;font:16px system-ui}pre{white-space:pre-wrap;line-height:1.7;background:#f4f5f7;padding:1rem}table{border-collapse:collapse;width:100%}td,th{border:1px solid #aaa;padding:.6rem}button{padding:.7rem;margin:.5rem}</style><h1>' + html.escape(title) + '</h1>' + body + '<script>' + COPY_JS + '</script></html>'


def mapping_text(rows):
    return '\n'.join(' | '.join([r['code'], r['name'], r['kind'], r['purpose'], r.get('delivery_filename') or '无文件', r['status'], r.get('entity_id') or '无独立实体', r.get('state_id') or '不适用', r.get('version') or '不适用']) for r in rows) + '\n'


def mapping_html(rows, local_names):
    body = '<table><tr><th>代号</th><th>名称</th><th>类型</th><th>用途/状态</th><th>文件</th><th>实际状态</th><th>实体ID</th><th>状态ID</th><th>版本</th></tr>'
    for r in rows:
        fname = local_names.get(r['resource_id'])
        cell = '<a href="' + quote(fname, safe='/') + '">' + html.escape(Path(fname).name) + '</a>' if fname else '无文件'
        body += '<tr>' + ''.join('<td>' + html.escape(str(v)) + '</td>' for v in (r['code'], r['name'], r['kind'], r['purpose'])) + '<td>' + cell + '</td><td>' + html.escape(r['status']) + '</td>'
        body += ''.join('<td>' + html.escape(str(v)) + '</td>' for v in (r.get('entity_id') or '无独立实体', r.get('state_id') or '不适用', r.get('version') or '不适用')) + '</tr>'
    return body + '</table>'


def compile_export(project_path, *, package_registered_audio=False):
    """Pure export plan: every required text file and media source, without writing."""
    p, project, rp, resources, bp, batch = read_task(project_path)
    if fixed_export.enabled(project):
        return fixed_export.compile_export(sys.modules[__name__], p, package_registered_audio=package_registered_audio)
    project['_path'] = str(p)
    files, episodes = {}, {}
    def text_file(path, text):
        files[Path(path).as_posix()] = {'kind': 'text', 'text': text}
    subject=snapshot(p)
    design=dict(resources.get('code_design',{}),export_subject_sha256=subject)
    text_file('01_图片代号对应.json',json.dumps(design,ensure_ascii=False,indent=2)+'\n')
    code_lines=['图片代号设计；对应当前输入，不代表媒体采用或原生绑定。']
    for row in design.get('bindings',[]):
        code_lines.append(' | '.join(str(row.get(k) or '待核') for k in ('code','entity_id','state_id','version','selection'))+' | '+(Path(row['file']['path']).name if row.get('file') else '缺真实文件，待核'))
    text_file('01_图片代号对应.txt','\n'.join(code_lines)+'\n')
    text_file('01_图片代号对应.html',page('图片与代号对应','<pre>'+html.escape('\n'.join(code_lines))+'</pre>'))
    names=load(resolve(project['sources']['names'],p.parent))
    voice_rows=[];voice_body='<p>现行音色视频默认6秒、两句连续表达，旧4秒制作方案已封存。无录音及听审证据时保持待生成/待核。</p>'
    voice_media=[]
    for segment in batch['segments']:
        sample_rows=fixed_export._voice_image_rows(sys.modules[__name__],rp,resources,[segment])
        if sample_rows:
            folder=Path('第'+segment['episode']+'集')/(segment['label']+'段')
            _,media=fixed_export._episode_files(sys.modules[__name__],p,rp,project,resources,batch,[segment],
                voice_rows=sample_rows,media_folder=folder,package_registered_audio=True)
            files.update(media);voice_media.extend(sample_rows)
    used_voice_ids={vid for seg in batch['segments'] for sh in seg['shots'] for sp in sh.get('speech',[]) for vid in voice_ids(sp)}
    for i,route in enumerate((r for r in resources.get('voice_routes',[]) if r.get('id') in used_voice_ids),1):
        reference_rows=[r for r in voice_media if r['voice_id']==route['id']]
        if reference_rows:voice_body+='<h2>'+html.escape(str(route.get('entity_id')))+' · 音色视频参考图</h2>'+fixed_export._mapping(reference_rows)
        if voice_sample_archived(route):
            voice_body += '<p>该人物的旧音色样片制作方案已封存。</p>'
            continue
        if reused_dialogue_voice(route, project):
            continue
        for variant,label,sample in voice_samples(route):
            prompt=(voice_prompt(sample,project,resources,names,variant=variant if isinstance(variant,int) else None)
                    if 'video' in sample.get('design',{}) or 'sample_video' in sample.get('design',{}) else voice_prompt(sample))
            row={'entity_id':route.get('entity_id'),'code':route.get('code'),'state':route.get('state'),
                 'design':sample.get('design'),'prompt':prompt,'actual_resource_id':route.get('resource_id'),
                 'design_is_recording_or_listening_proof':False}
            if reference_rows:row['image_mapping']=[fixed_export._public_row(r) for r in reference_rows]
            if variant is not None:row['sample_mode']=label
            notice=voice_sample_notice(sample)
            if notice:row['notice']=notice
            voice_rows.append(row)
            suffix='-'+str(variant) if variant is not None else ''
            voice_body+='<h2>'+html.escape(str(route.get('entity_id')))+'：'+html.escape(str(route.get('code') or '仅描述音色'))+html.escape(' · '+row['sample_mode'] if variant is not None else '')+'</h2>'+('<p>'+html.escape(notice)+'</p>' if notice else '')+'<button onclick="cp(\'voice'+str(i)+suffix+'\',this)">复制音色提示词</button><pre id="voice'+str(i)+suffix+'">'+html.escape(prompt)+'</pre>'
    text_file('02_人物音色设计.json',json.dumps({'subject_sha256':subject,'voices':voice_rows,'media_verified':False},ensure_ascii=False,indent=2)+'\n')
    text_file('02_人物音色设计.html',page('人物音色设计与示例',voice_body))
    text_file('02_人物音色设计.txt','\n\n'.join(str(r['entity_id'])+'='+str(r['code'] or '仅描述音色')+'\n'+
        '\n'.join(x['code']+' = '+(Path(x['file']).name if x['file'] else '待补（无文件）') for x in r.get('image_mapping',[]))+
        ('\n' if r.get('image_mapping') else '')+('历史状态：'+r['notice']+'\n提示词：\n' if r.get('notice') else '')+r['prompt'] for r in voice_rows)+'\n')
    production_errors=[];production_warnings=[]
    production=validate_contract(project,batch,names,p.parent,'draft',lambda *a:None,
       lambda *a:production_errors.append(a),lambda *a:production_warnings.append(a))
    production.update(subject_sha256=subject,errors=production_errors,warnings=production_warnings)
    text_file('03_源事实_连续摄影_变更保护.json',json.dumps(production,ensure_ascii=False,indent=2)+'\n')
    production_text=json.dumps(production,ensure_ascii=False,indent=2)
    text_file('03_源事实_连续摄影_变更保护.txt',production_text+'\n')
    text_file('03_源事实_连续摄影_变更保护.html',page('源事实、连续摄影与当前变更保护','<p>本页核声明与证据；真实画面、声音、尾帧采用及用户验收分别待核。</p><pre>'+html.escape(production_text)+'</pre>'))
    open_identity=[c for c in resources.get('identity_conflicts',[]) if c.get('status')!='resolved']
    notice='文字预览；真实素材、本人音频、尾帧采用及听看效果需分别核验。'
    if open_identity:notice+=' 身份待核：'+'；'.join(str(c.get('reason') or c.get('id')) for c in open_identity)+'；相关段暂不用于生成。'
    text_file('当前检查边界.json',json.dumps({'subject_sha256':subject,'episodes':len({s['episode'] for s in batch['segments']}),
      'segments':len(batch['segments']),'shots':sum(len(s['shots']) for s in batch['segments']),
      'open_identity':open_identity,'scope':'text_preview_not_media_acceptance','media_verified':False,'native_binding_verified':False},ensure_ascii=False,indent=2)+'\n')
    for seg in batch['segments']:
        folder = Path('第' + seg['episode'] + '集') / (seg['label'] + '段')
        text = render_segment(project, resources, batch, seg)
        text_file(folder / '提示词.txt', text)
        rows = segment_rows(project, resources, batch, seg)
        local_names, basenames = {}, set()
        for row in rows:
            if row['file']:
                source = resolve(row['file'], rp.parent)
                if source.is_file():
                    name = row['code'] + '_' + source.name
                    if name.casefold() in basenames:
                        raise ValueError('Media basename collision')
                    basenames.add(name.casefold())
                    files[(folder / name).as_posix()] = {'kind': 'media', 'source': source}
                    local_names[row['resource_id']] = name
        text_file(folder / '素材对应.txt', mapping_text(rows))
        text_file(folder / '素材对应.html', page(seg['id'] + ' 素材', mapping_html(rows, local_names)))
        body = '<p>'+html.escape(notice)+'</p><a href="素材对应.html">素材对应</a> · <a href="素材对应.txt">TXT对应</a><button onclick="cp(\'prompt\',this)">复制本段提示词</button><pre id="prompt">' + html.escape(text) + '</pre>'
        text_file(folder / '提示词.html', page(seg['id'], body))
        episodes.setdefault(seg['episode'], []).append((seg, text, rows, local_names))
    index = []
    for episode, entries in episodes.items():
        folder = Path('第' + episode + '集')
        body = '<p>'+html.escape(notice)+'</p><button onclick="cp(\'episode\',this)">复制整集</button><pre id="episode">' + html.escape('\n'.join(e[1] for e in entries)) + '</pre>'
        maps, txt = [], []
        for seg, text, rows, local_names in entries:
            label = seg['label'] + '段'
            body += '<h2>' + html.escape(label) + '</h2><a href="' + quote(label + '/提示词.html', safe='/') + '">本段与素材</a><button onclick="cp(\'' + html.escape(seg['id'], quote=True) + '\',this)">复制本段</button><pre id="' + html.escape(seg['id'], quote=True) + '">' + html.escape(text) + '</pre>'
            maps.append('<h2>' + html.escape(label) + '</h2>' + mapping_html(rows, {k: label + '/' + v for k, v in local_names.items()}))
            txt.append(label + '\n' + mapping_text(rows))
        body += '<p><a href="素材对应.html">本集逐段素材表</a> · <a href="素材对应.txt">TXT表</a></p>'
        text_file(folder / '00_本集提示词.html', page('第' + episode + '集', body))
        text_file(folder / '素材对应.html', page('第' + episode + '集逐段素材', ''.join(maps)))
        text_file(folder / '素材对应.txt', '\n'.join(txt))
        index.append('<li><a href="' + quote('第' + episode + '集/00_本集提示词.html', safe='/') + '">第' + episode + '集</a></li>')
    text_file('00_全部集数.html', page('提示词与逐段素材', '<p>'+html.escape(notice)+'</p><p><a href="01_图片代号对应.html">先核图片代号</a> · <a href="02_人物音色设计.html">人物音色及短示例</a> · <a href="03_源事实_连续摄影_变更保护.html">源事实、连续摄影与变更保护</a></p><ul>' + ''.join(index) + '</ul>'))
    return files


def build(project_path, out, *, package_registered_audio=None):
    return batch_runtime.recoverable_build(sys.modules[__name__],project_path,out,package_registered_audio=package_registered_audio)

def resume_build(project_path, out, *, package_registered_audio=None):
    return batch_runtime.recoverable_build(sys.modules[__name__],project_path,out,resume=True,package_registered_audio=package_registered_audio)

def review_ledger(project_path, previous=None):
    return batch_runtime.ledger_template(sys.modules[__name__],project_path,previous)


def review_bind(project_path, review_path, write_changes=False):
    """Bind current review evidence; never infer semantic or media approval."""
    api = sys.modules[__name__]
    p = outside(project_path).resolve()
    with batch_runtime.task_lock(p.parent):
        batch_runtime.recover_task(api,p.parent)
        captured = {name:(p.parent/name).read_bytes() for name in ('project.json','resources.json','batch.json')}
    expected = {name:hashlib.sha256(data).hexdigest() for name,data in captured.items()}
    project, resources, batch = [json.loads(captured[name].decode('utf-8-sig')) for name in ('project.json','resources.json','batch.json')]
    rp,bp=resolve(project['resources'],p.parent),resolve(project['batch'],p.parent)
    if rp!=p.parent/'resources.json' or bp!=p.parent/'batch.json':
        raise ValueError('REVIEW_BIND_CONTAINERS_NOT_LOCAL')
    if project['resources'].get('sha256')!=expected['resources.json'] or project['batch'].get('sha256')!=expected['batch.json']:
        raise ValueError('REVIEW_BIND_CONTAINER_REFERENCE_STALE')
    review_path = outside(review_path).resolve()
    if review_path in {p, rp, bp}:
        raise ValueError('REVIEW_BIND_PROTECTED_CONTAINER')
    review_bytes = review_path.read_bytes()
    review_sha = hashlib.sha256(review_bytes).hexdigest()
    report = json.loads(review_bytes.decode('utf-8-sig'))
    if (not isinstance(report, dict) or report.get('protocol') not in ('prompt-continuity-review/1','prompt-continuity-ledger/2')
            or report.get('scope') != 'prompt_text_only' or report.get('status') not in ('pending','pass','fail')):
        raise ValueError('REVIEW_BIND_HEADER_INVALID')
    current = snapshot(p)
    if not sha_equal(report.get('subject_sha256'), current):
        raise ValueError('REVIEW_BIND_SUBJECT_STALE')
    if report['protocol'] == 'prompt-continuity-ledger/2':
        batch_runtime.expand_ledger(api, report, continuity_targets(p), p)
    errors = []
    def err(code, where='', message=''): errors.append({'code':code,'where':where,'message':message})
    checked_inputs = {review_path:review_sha}
    def file_check(value, base, where, required=True, changed_required=True):
        if not isinstance(value,dict) or not value.get('path') or not re.fullmatch('[0-9a-fA-F]{64}',str(value.get('sha256',''))):
            if required: err('FILE_REF_REQUIRED',where)
            return None
        q=resolve(value,base)
        actual = digest(q) if q.is_file() else None
        if not actual or not sha_equal(actual,value['sha256']):
            err('FILE_MISSING_OR_CHANGED',where);return None
        checked_inputs[q]=actual
        return q
    try: review_reference_path = os.path.relpath(review_path,p.parent)
    except ValueError: review_reference_path = str(review_path)
    proposed = {'status':report['status'],'reviewer':report.get('reviewer',''),
                'subject_sha256':current,'evidence':{'path':review_reference_path,'sha256':review_sha}}
    memory_batch = copy.deepcopy(batch)
    memory_batch.setdefault('reviews',{})['continuity'] = proposed
    if report['status'] == 'pass':
        validate_continuity_review(p,memory_batch,current,p.parent,err,file_check)
        sound_decisions.validate(api,p,report.get('quality',{}).get('sound_decisions'),err,file_check)
    elif sound_decisions.enabled(project):
        data = report.get('quality',{}).get('sound_decisions')
        if isinstance(data,dict) and data.get('input_sha256') != sound_decisions.context(api,p)['input_sha256']:
            err('SOUND_DECISION_STALE','quality.sound_decisions')
    if errors:
        return {'status':'BLOCKED','errors':errors,'written':False,'quality_verified_by_tool':False}
    # Capture actual source/constraint bytes as well as the external review before commit.
    def capture(value):
        if isinstance(value,dict):
            if 'path' in value and 'sha256' in value and not audio_reference_path(value):
                q=resolve(value,p.parent)
                actual=digest(q) if q.is_file() else None
                if not actual or not sha_equal(actual,value['sha256']):
                    raise ValueError('REVIEW_BIND_SOURCE_FILE_STALE:'+str(q))
                checked_inputs[q]=actual
            for item in value.values():capture(item)
        elif isinstance(value,list):
            for item in value:capture(item)
    capture(project.get('sources',{}));capture(project.get('config',{}))
    if any(digest(p.parent/name)!=value for name,value in expected.items()) or digest(review_path)!=review_sha or snapshot(p)!=current:
        raise ValueError('REVIEW_BIND_INPUT_CHANGED')
    if write_changes:
        batch_runtime.save_containers(api,p,project,rp,resources,bp,memory_batch,
            expected_files=expected,expected_inputs=checked_inputs)
    return {'status':'REVIEW_BOUND_NOT_APPROVAL' if write_changes else 'REVIEW_BIND_PREVIEW_NOT_WRITTEN',
            'review':str(review_path),'record':proposed,'written':write_changes,'quality_verified_by_tool':False}

def equal_duration_runs(shots, sid, warn):
    """Equal plans are review clues, never an automatic pacing verdict."""
    run=[]
    def flush():
        if len(run)>=3:
            warn('EQUAL_SHOT_DURATIONS_REVIEW',sid, ', '.join(x[0] for x in run)+'; '+str(run[0][1])+'s; inspect purpose, action load and speech beats')
    for i,shot in enumerate(shots):
        duration=shot.get('duration')
        if not num(duration) or (run and abs(duration-run[-1][1])>1e-7):
            flush();run=[]
        if num(duration):run.append((sid+'/shot%02d'%(i+1),duration))
    flush()


def verify_fixed_export(project_path, out, *, work_root=None):
    dest=Path(out).resolve()
    errors=list(check(project_path,'draft')['errors'])
    mode=None
    try:
        root=Path(work_root).resolve() if work_root is not None else batch_runtime.export_work_root(project_path,out)
        manifest=load(root/'manifest.json')
        mode=batch_runtime.recorded_audio_mode(sys.modules[__name__],project_path,out,work_root=root)
        if (manifest.get('protocol')!=PROTOCOL or manifest.get('status')!='DRAFT_EXPORT_NOT_RELEASE'
                or manifest.get('quality_verified_by_tool') is not False or manifest.get('clipboard_tested') is not False):
            errors.append({'code':'EXPORT_MANIFEST_CONTRACT_INVALID'})
        if not sha_equal(manifest.get('subject_sha256'),snapshot(project_path)):
            errors.append({'code':'EXPORT_INPUTS_STALE'})
        expected=set()
        for entry in manifest['files']:
            target=resolve(entry,dest)
            if dest not in target.parents:
                errors.append({'code':'EXPORT_PATH_ESCAPE'});continue
            expected.add(target)
            if not target.is_file() or not sha_equal(digest(target),entry.get('sha256')):
                errors.append({'code':'EXPORT_FILE_CHANGED_OR_MISSING','where':entry.get('path')})
        actual={q for q in dest.rglob('*') if q.is_file()}
        if actual!=expected:errors.append({'code':'EXPORT_FILE_COVERAGE_MISMATCH'})
        compiled=compile_export(project_path,package_registered_audio=mode)
        if actual!={(dest/name).resolve() for name in compiled}:
            errors.append({'code':'EXPORT_CANONICAL_FILE_SET_MISMATCH'})
        for name,item in compiled.items():
            target=dest/name
            if item['kind']=='text':
                if not target.is_file() or target.read_text(encoding='utf-8')!=item['text']:
                    errors.append({'code':'EXPORT_CANONICAL_TEXT_MISMATCH','where':name})
            elif not target.is_file() or digest(target)!=digest(item['source']):
                errors.append({'code':'EXPORT_CANONICAL_MEDIA_MISMATCH','where':name})
        if not sha_equal(manifest.get('render_sha256'),snapshot(project_path,scope='presentation')):
            errors.append({'code':'EXPORT_RENDER_STALE'})
        errors.extend(fixed_export.verify_content(sys.modules[__name__],project_path,dest,package_registered_audio=mode))
    except (OSError,ValueError,TypeError,KeyError) as exc:
        errors.append({'code':'EXPORT_UNREADABLE','message':str(exc)})
    return {'status':'BLOCKED' if errors else 'EXPORT_FILES_CURRENT','errors':errors,
            'package_registered_audio':mode,
            'quality_verified_by_tool':False,'clipboard_tested':False,'other_computer_tested':False}


def verify_export(project_path, out, *, work_root=None):
    _, project, _, _, _, _ = read_task(project_path)
    if fixed_export.enabled(project):
        return verify_fixed_export(project_path, out, work_root=work_root)
    dest = Path(out).resolve()
    errors = []
    report = check(project_path, 'draft')
    errors.extend(report['errors'])
    try:
        manifest = load(dest / 'manifest.json')
        if manifest.get('protocol') != PROTOCOL or manifest.get('status') != 'DRAFT_EXPORT_NOT_RELEASE' or manifest.get('quality_verified_by_tool') is not False or manifest.get('clipboard_tested') is not False:
            errors.append({'code': 'EXPORT_MANIFEST_CONTRACT_INVALID'})
        if not sha_equal(manifest.get('subject_sha256'), snapshot(project_path)):
            errors.append({'code': 'EXPORT_INPUTS_STALE'})
        # Presentation digest is recomputed from the segment texts read below, so a
        # wording-only drift reports EXPORT_RENDER_STALE without a second full render.
        manifest_render = manifest.get('render_sha256')
        expected = set()
        for r in manifest['files']:
            q = resolve(r, dest)
            if dest not in q.parents:
                errors.append({'code': 'EXPORT_PATH_ESCAPE'}); continue
            expected.add(q)
            if not q.is_file() or not sha_equal(digest(q), r['sha256']):
                errors.append({'code': 'EXPORT_FILE_CHANGED_OR_MISSING', 'where': r['path']})
        actual = {q for q in dest.rglob('*') if q.is_file() and q != dest / 'manifest.json'}
        if actual != expected: errors.append({'code': 'EXPORT_FILE_COVERAGE_MISMATCH'})
        compiled = compile_export(project_path)
        canonical_paths = {(dest / name).resolve() for name in compiled}
        if actual != canonical_paths:
            errors.append({'code': 'EXPORT_CANONICAL_FILE_SET_MISMATCH'})
        for name, item in compiled.items():
            target = dest / name
            if item['kind'] == 'text':
                if not target.is_file() or target.read_text(encoding='utf-8') != item['text']:
                    errors.append({'code': 'EXPORT_CANONICAL_TEXT_MISMATCH', 'where': name})
            elif not target.is_file() or digest(target) != digest(item['source']):
                errors.append({'code': 'EXPORT_CANONICAL_MEDIA_MISMATCH', 'where': name})
        p, project, rp, resources, bp, batch = read_task(project_path)
        project['_path'] = str(p)
        rendered_rows = []
        for seg in batch['segments']:
            folder = dest / ('第' + seg['episode'] + '集') / (seg['label'] + '段')
            text = render_segment(project, resources, batch, seg)
            rendered_rows.append([seg['id'], text_sha(text)])
            if (folder / '提示词.txt').read_text(encoding='utf-8') != text:
                errors.append({'code': 'PROMPT_COPY_NOT_CURRENT', 'where': seg['id']})
            for q, expected_copies in [(folder / '提示词.html', 1), (folder.parent / '00_本集提示词.html', 2)]:
                content = q.read_text(encoding='utf-8')
                if content.count(html.escape(text)) != expected_copies:
                    errors.append({'code': 'HTML_COPY_BODY_MISMATCH', 'where': str(q)})
            rows = segment_rows(project, resources, batch, seg)
            local_names = {r['resource_id']: r['code'] + '_' + resolve(r['file'], rp.parent).name for r in rows if r['file'] and resolve(r['file'], rp.parent).is_file()}
            expected_table = mapping_html(rows, local_names)
            if expected_table not in (folder / '素材对应.html').read_text(encoding='utf-8'):
                errors.append({'code': 'VISIBLE_MAPPING_HTML_MISMATCH', 'where': seg['id']})
            episode_table = mapping_html(rows, {k: seg['label'] + '段/' + v for k, v in local_names.items()})
            if episode_table not in (folder.parent / '素材对应.html').read_text(encoding='utf-8'):
                errors.append({'code': 'EPISODE_MAPPING_HTML_MISMATCH', 'where': seg['id']})
            if seg['label'] + '段\n' + mapping_text(rows) not in (folder.parent / '素材对应.txt').read_text(encoding='utf-8'):
                errors.append({'code': 'EPISODE_MAPPING_TXT_MISMATCH', 'where': seg['id']})
            if (folder / '素材对应.txt').read_text(encoding='utf-8') != mapping_text(rows):
                errors.append({'code': 'VISIBLE_MAPPING_TXT_MISMATCH', 'where': seg['id']})
            for row in rows:
                if row['file']:
                    original = resolve(row['file'], rp.parent)
                    if original.is_file():
                        name = row['code'] + '_' + original.name
                        if not (folder / name).is_file() or digest(folder / name) != digest(original):
                            errors.append({'code': 'SEGMENT_MEDIA_WRONG_OR_MISSING', 'where': seg['id'] + '/' + name})
        # Validate every actual relative link, including special characters; never touch network.
        from urllib.parse import unquote
        for q in dest.rglob('*.html'):
            content = q.read_text(encoding='utf-8')
            for href in re.findall(r'href="([^"]+)"', content):
                href = html.unescape(href)
                target = (q.parent / unquote(href)).resolve()
                if ':' in href or dest not in target.parents or not target.is_file():
                    errors.append({'code': 'EXPORT_LINK_INVALID', 'where': str(q), 'message': href})
        if manifest_render is not None:
            current_render = object_hash({'render_version': render_version(project), 'phrasing': phrasing_ids(project),
                                          'rendered': rendered_rows})
            if not sha_equal(manifest_render, current_render):
                errors.append({'code': 'EXPORT_RENDER_STALE'})
    except (OSError, ValueError, TypeError, KeyError) as exc:
        errors.append({'code': 'EXPORT_UNREADABLE', 'message': str(exc)})
    return {'status': 'BLOCKED' if errors else 'EXPORT_FILES_CURRENT', 'errors': errors,
            'quality_verified_by_tool': False, 'clipboard_tested': False, 'other_computer_tested': False}


def shared_export_plan(project_path, compiled=None):
    """Expected shared text only; segment content keeps its own precise state."""
    compiled = compile_export(project_path) if compiled is None else compiled
    return {name: item['text'] for name, item in compiled.items()
            if item['kind'] == 'text' and len(Path(name).parts) <= 2}


def segment_html_hash(out, sid):
    content=(Path(out)/'00_提示词.html').read_text(encoding='utf-8')
    matched=re.findall(r'<article id="segment-'+re.escape(html.escape(sid,quote=True))+r'">.*?</article>',content,re.S)
    if len(matched)!=1:raise ValueError('SEGMENT_HTML_MISSING_OR_DUPLICATED:'+sid)
    return text_sha(matched[0])


def batch_status(project_path, state_path):
    p, project, rp, resources, bp, batch = read_task(project_path)
    split = split_signatures(project)
    fixed = fixed_export.enabled(project)
    state = load(state_path) if Path(state_path).is_file() else {'project_id': project['project_id'], 'records': {}}
    if state.get('project_id') != project['project_id']:
        raise ValueError('Batch state belongs to another project')
    mode=False;mode_error=None
    if fixed and state.get('records'):
        try:
            manifest_ref=state['shared_outputs']['manifest.json']['file']
            work=resolve(manifest_ref,Path(state_path).resolve().parent).parent
            journal=load(work/'journal.json')
            actual_mode=fixed_export.recorded_audio_mode(sys.modules[__name__],load(work/'manifest.json'),journal)
            if 'package_registered_audio' not in state and journal.get('protocol')!='prompt-build-journal/2':
                raise ValueError('EXPORT_AUDIO_PACKAGING_MODE_MISSING')
            mode=fixed_export.audio_packaging_mode(state.get('package_registered_audio',True))
            if mode!=actual_mode:raise ValueError('EXPORT_AUDIO_PACKAGING_MODE_MISMATCH')
        except (OSError,ValueError,KeyError,TypeError) as exc:
            mode=False;mode_error=str(exc)
    fingerprints = {seg['id']:snapshot(p,seg['id']) for seg in batch['segments']}
    if split:
        project['_path'] = str(p)
    renders = ({seg['id']:segment_presentation(project, resources, batch, seg) for seg in batch['segments']} if split else {})
    rows = []
    for seg in batch['segments']:
        sid = seg['id']; old = state.get('records', {}).get(sid)
        status = 'todo'
        if old:
            status = 'current' if not mode_error and sha_equal(old.get('fingerprint'), fingerprints[sid]) else 'stale'
            if status == 'current' and fixed:
                try:
                    record=fixed_export.segment_record(sys.modules[__name__],p,seg,package_registered_audio=mode)
                    output=resolve(old['export_root'],Path(state_path).resolve().parent)
                    if (not sha_equal(old.get('segment_record_sha256'),object_hash(record))
                            or not sha_equal(old.get('segment_html_sha256'),segment_html_hash(output,sid))
                            or fixed_export.baseline_text(output,sid)!=record['prompt']):
                        status='stale'
                    for media in record.get('media',[]):
                        q=(output/media['path']).resolve()
                        if output not in q.parents or not q.is_file() or not sha_equal(digest(q),media['sha256']):status='stale'
                except (OSError,ValueError,KeyError,TypeError):
                    status='stale'
            if status == 'current':
                if not fixed and not old.get('outputs'):status='stale'
                for f in old.get('outputs', []):
                    q = resolve(f, Path(state_path).resolve().parent)
                    if not q.is_file() or not sha_equal(digest(q), f['sha256']):
                        status = 'stale'; break
            # Split signatures: wording drift alone means the export is dirty, not that
            # the reviewed facts changed. Recorded outputs stay bit-identical per the loop above.
            if status == 'current' and split and old.get('render_sha256') and not sha_equal(old['render_sha256'], renders[sid]):
                status = 'export_dirty'
        row = {'segment_id': sid, 'status': status, 'fingerprint': fingerprints[sid]}
        if split: row['render_sha256'] = renders[sid]
        rows.append(row)
    compiled = compile_export(p,package_registered_audio=mode)
    shared, shared_plan = [], shared_export_plan(p, compiled)
    if mode_error:shared.append({'path':'<audio-packaging-mode>','scope':'package','status':'stale','issues':[mode_error]})
    recorded = state.get('shared_outputs', {})
    for name in list(shared_plan) + ['manifest.json']:
        old = recorded.get(name)
        status = 'untracked'
        if old:
            q = resolve(old['file'], Path(state_path).resolve().parent)
            status = 'current' if q.is_file() and sha_equal(digest(q), old['file']['sha256']) else 'stale'
            if name in shared_plan and not sha_equal(old.get('compiled_sha256'), object_hash(shared_plan[name])):
                status = 'export_dirty' if split else 'stale'
        shared.append({'path': name, 'scope': 'root' if len(Path(name).parts) == 1 else 'episode:' + Path(name).parts[0], 'status': status})
    index_record = recorded.get('00_提示词.html' if fixed else '00_全部集数.html')
    if index_record:
        try:
            output = resolve(index_record['file'], Path(state_path).resolve().parent).parent
            issues = fixed_export.path_set_errors(output, set(compiled) | (set() if fixed else {'manifest.json'}))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            issues = ['EXPORT_PATH_SET_UNREADABLE:' + str(exc)]
        shared.append({'path': '<package-path-set>', 'scope': 'package',
                       'status': 'stale' if issues else 'current', 'issues': issues})
    if any(x['status'] == 'stale' for x in rows + shared):
        package_status = 'stale'
    elif any(x['status'] == 'export_dirty' for x in rows + shared):
        package_status = 'export_dirty'
    elif rows and all(x['status'] == 'current' for x in rows + shared):
        package_status = 'current'
    elif not state.get('records'):
        package_status = 'todo'
    else:
        package_status = 'incomplete_or_untracked'
    execution = execution_identity(verify_members=True)
    previous_execution = state.get('execution_identity', {})
    execution_changes = [{'field': key, 'before': previous_execution.get(key), 'after': value}
                         for key, value in execution.items() if key != 'invalid_members'
                         and previous_execution and previous_execution.get(key) != value]
    old_members = state.get('execution_manifest', {})
    manifest = PACKAGE / 'bundle-manifest.json'
    current_members = {r['path']: r['sha256'] for r in load(manifest).get('files', [])} if manifest.is_file() else {}
    changed_members = sorted(key for key in set(old_members) | set(current_members)
                             if old_members and old_members.get(key) != current_members.get(key))
    return {'status': 'BATCH_STATE_READ', 'segments': rows, 'shared_outputs': shared,
            'package_status': package_status, 'signature_schema': 2 if split else 1,
            'execution': execution, 'execution_changes': execution_changes,
            'changed_package_members': changed_members,
            'quality_verified_by_tool': False,
            'meaning': 'stale = reviewed facts/inputs changed; export_dirty = only rendered wording changed (facts intact), re-export required. segment current covers its recorded local files/dependencies; package_status also checks root/episode shared files. Neither means video, native binding or user approval.'}


def verify_delivery(project_path, state_path, out):
    """Read-only acceptance of a recorded fixed export, not a content review."""
    try:
        p, state_path, out = (Path(x).resolve() for x in (project_path, state_path, out))
        if not state_path.is_file():
            raise ValueError('DELIVERY_STATE_REQUIRED')
        before_state, before_project = digest(state_path), digest(p)
        state = load(state_path)
        _, project, _, _, _, batch = read_task(p)
        if not fixed_export.enabled(project) or state.get('product_kind') != 'native_template':
            raise ValueError('NATIVE_TEMPLATE_RECORD_REQUIRED')
        project_ref = state.get('project', {})
        if resolve(project_ref, state_path.parent) != p or not sha_equal(project_ref.get('sha256'), before_project):
            raise ValueError('DELIVERY_PROJECT_MISMATCH')
        if state.get('project_id') != project.get('project_id'):
            raise ValueError('DELIVERY_PROJECT_MISMATCH')
        html_path = out / '00_提示词.html'
        html_ref = state['shared_outputs']['00_提示词.html']['file']
        if resolve(html_ref, state_path.parent) != html_path or not html_path.is_file() or not sha_equal(digest(html_path), html_ref.get('sha256')):
            raise ValueError('DELIVERY_HTML_MISMATCH')
        manifest_ref = state['shared_outputs']['manifest.json']['file']
        manifest_path = batch_runtime.export_work_root(p, out) / 'manifest.json'
        if resolve(manifest_ref, state_path.parent) != manifest_path or not manifest_path.is_file() or not sha_equal(digest(manifest_path), manifest_ref.get('sha256')):
            raise ValueError('DELIVERY_MANIFEST_MISMATCH')
        before_manifest = digest(manifest_path)
        before_outputs = {str(q):digest(q) for q in out.rglob('*') if q.is_file()}
        reports, report_files = {}, []
        for name, expected in (('preflight','RECORD_PREFLIGHT_CURRENT'), ('delivery','PROMPT_RECORDS_CURRENT'), ('verify','EXPORT_FILES_CURRENT')):
            evidence = state['native_reports'][name]
            path = resolve(evidence, p.parent)
            if not path.is_file() or not sha_equal(digest(path), evidence.get('sha256')):
                raise ValueError('DELIVERY_REPORT_MISSING_OR_CHANGED:'+name)
            report_files.append({'path':str(path), 'sha256':evidence['sha256']})
            reports[name] = load(path)
            if reports[name].get('status') != expected or reports[name].get('errors') != []:
                raise ValueError('DELIVERY_REPORT_INVALID:'+name)
        ids = [seg['id'] for seg in batch['segments']]
        if not ids or len(ids) != len(set(ids)) or set(state.get('records', {})) != set(ids):
            raise ValueError('DELIVERY_SEGMENT_SET_MISMATCH')
        status = batch_status(p, state_path)
        if status['package_status'] != 'current' or any(row['status'] != 'current' for row in status['segments']):
            raise ValueError('DELIVERY_STATE_STALE')
        execution = execution_identity(verify_members=True)
        if execution.get('invalid_members') or state.get('execution_identity') != execution:
            raise ValueError('DELIVERY_EXECUTION_CHANGED')
        report = check(p, 'delivery')
        if report.get('status') != 'PROMPT_RECORDS_CURRENT' or report.get('errors'):
            return {'status':'BLOCKED', 'errors':report.get('errors') or [{'code':'DELIVERY_CHECK_FAILED'}], 'quality_verified_by_tool':False}
        if not sha_equal(reports['delivery'].get('subject_sha256'), report.get('subject_sha256')):
            raise ValueError('DELIVERY_REPORT_SOURCE_CHANGED')
        export = verify_export(p, out)
        if export.get('errors'):
            return {'status':'BLOCKED', 'errors':export['errors'], 'quality_verified_by_tool':False}
        if export.get('package_registered_audio') != state.get('package_registered_audio'):
            raise ValueError('DELIVERY_AUDIO_MODE_MISMATCH')
        if (digest(state_path) != before_state or digest(p) != before_project
                or not sha_equal(digest(html_path), html_ref['sha256'])
                or digest(manifest_path) != before_manifest
                or {str(q):digest(q) for q in out.rglob('*') if q.is_file()} != before_outputs
                or execution_identity(verify_members=True) != execution
                or not _checked_current(report.get('checked_inputs', []) + report_files)):
            raise ValueError('DELIVERY_CHANGED_DURING_VERIFY')
        return {'status':'NATIVE_DELIVERY_CURRENT', 'errors':[], 'project_id':project['project_id'],
                'project_sha256':before_project, 'state_sha256':before_state,
                'html_path':str(html_path), 'html_sha256':digest(html_path),
                'package_registered_audio':export['package_registered_audio'],
                'creative_review':report.get('creative_review'), 'quality_verified_by_tool':False}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        return {'status':'BLOCKED', 'errors':[{'code':'DELIVERY_VERIFY_FAILED','message':str(exc)}], 'quality_verified_by_tool':False}


def record_delivery(project_path, state_path, out, *, report_path=None):
    p, state_path = _record_destinations(project_path, state_path, out, report_path)
    state_generation = digest(state_path) if state_path.is_file() else None
    execution = execution_identity(verify_members=True)
    log_root = p.parent / 'work' / 'record-reports' / uuid.uuid4().hex
    log_root.mkdir(parents=True)
    reports = {}
    def retain(name, value):
        target = log_root / (name + '.json')
        write(target, value, fresh=True)
        reports[name] = ref(target, p.parent)
    def blocked(errors):
        return {'status': 'BLOCKED', 'errors': errors, 'reports': reports,
                'execution': execution, 'quality_verified_by_tool': False}
    if execution.get('invalid_members'):
        return blocked([{'code': 'RUNTIME_PACKAGE_NOT_CURRENT', 'where': 'bundle-manifest.json',
                         'message': str(execution['invalid_members'])}])
    preflight = record_preflight(project_path); retain('preflight', preflight)
    if preflight['errors']:
        reports.update(delivery={'status': 'NOT_RUN'}, verify={'status': 'NOT_RUN'})
        return blocked(preflight['errors'])
    report = check(project_path, 'delivery'); retain('delivery', report)
    if report['errors']:
        reports['verify'] = {'status': 'NOT_RUN'}
        return blocked(report['errors'])
    verified_outputs = {str(q): digest(q) for q in Path(out).resolve().rglob('*') if q.is_file()}
    export = verify_export(project_path, out); retain('verify', export)
    if export['errors']:
        return blocked(export['errors'])
    p, project, rp, resources, bp, batch = read_task(project_path)
    mode=export.get('package_registered_audio',False)
    split = split_signatures(project)
    state = load(state_path) if state_path.is_file() else {'project_id': project['project_id'], 'records': {}, 'code_history': {}, 'history': []}
    if state.get('project_id') != project['project_id']: raise ValueError('Wrong project state')
    for field, default in (('records', {}), ('code_history', {}), ('history', [])):
        state.setdefault(field, default)
    for item in effective_items(resources):
        if item.get('selection') != 'adopted' or not item.get('file'): continue
        code, h = item['code'], item['file']['sha256'].lower()
        if code in state['code_history'] and not sha_equal(state['code_history'][code], h):
            return blocked([{'code': 'KNOWN_CODE_MEDIA_REBOUND', 'message': code}])
        state['code_history'][code] = h
    project['_path'] = str(p)
    for seg in batch['segments']:
        folder = Path(out).resolve() / ('第' + seg['episode'] + '集') / (seg['label'] + '段')
        if seg['id'] in state['records']:
            state['history'].append({'segment_id': seg['id'], **state['records'][seg['id']]})
        record = {'fingerprint': snapshot(p, seg['id']),
                  'outputs': [ref(f, state_path.parent) for f in sorted(folder.rglob('*')) if f.is_file()], 'scope': 'text_delivery_only'}
        if fixed_export.enabled(project):
            detail=fixed_export.segment_record(sys.modules[__name__],p,seg,package_registered_audio=mode)
            record.update(segment_record_sha256=object_hash(detail),segment_html_sha256=segment_html_hash(out,seg['id']),
                          export_root={'path':str(Path(out).resolve())},
                          outputs=[ref(Path(out).resolve()/m['path'],state_path.parent) for m in detail.get('media',[])])
        if split: record['render_sha256'] = segment_presentation(project, resources, batch, seg)
        state['records'][seg['id']] = record
    if state.get('shared_outputs'):
        state.setdefault('shared_history', []).append(state['shared_outputs'])
    state['shared_outputs'] = {name: {'file': ref(Path(out).resolve() / name, state_path.parent),
                                    'compiled_sha256': object_hash(text)}
                               for name, text in shared_export_plan(p,compile_export(p,package_registered_audio=mode)).items()}
    manifest_path=(batch_runtime.export_work_root(p,out)/'manifest.json' if fixed_export.enabled(project) else Path(out).resolve()/'manifest.json')
    state['shared_outputs']['manifest.json'] = {'file': ref(manifest_path, state_path.parent)}
    state['state_version'] = 3 if split else 2
    state['signature_schema'] = 2 if split else 1
    if fixed_export.enabled(project):state['package_registered_audio']=mode
    ending_execution = execution_identity(verify_members=True)
    ending_outputs = {str(q): digest(q) for q in Path(out).resolve().rglob('*') if q.is_file()}
    _record_destinations(project_path, state_path, out, report_path)
    if (ending_execution != execution or ending_execution.get('invalid_members')
            or not _checked_current(preflight['checked_inputs'] + report.get('checked_inputs', []))
            or ending_outputs != verified_outputs
            or (digest(state_path) if state_path.is_file() else None) != state_generation):
        return blocked([{'code': 'RECORD_INPUT_OUTPUT_OR_PACKAGE_CHANGED', 'where': 'record',
                         'message': 'Inputs, execution package or verified outputs changed before state commit'}])
    if fixed_export.enabled(project):
        state['product_kind'] = 'native_template'
        state['project'] = ref(p, state_path.parent)
    state['execution_identity'] = execution
    state['execution_manifest'] = {r['path']: r['sha256'] for r in load(PACKAGE / 'bundle-manifest.json').get('files', [])}
    state['native_reports'] = copy.deepcopy(reports)
    write(state_path, state)
    return {'status': 'TEXT_DELIVERY_RECORDED_NOT_MEDIA', 'segments': len(batch['segments']),
            'signature_schema': 2 if split else 1, 'reports': reports, 'execution': execution,
            'creative_review':report.get('creative_review'), 'quality_verified_by_tool': False}


def _diff_classification(base_text, current_text, current_segment_text):
    """additive / lossy_redundant / lossy_informative for one changed line pair."""
    import difflib
    removed, added = [], []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, base_text, current_text).get_opcodes():
        if tag in ('delete', 'replace'):
            removed.append(base_text[i1:i2])
        if tag in ('insert', 'replace'):
            added.append(current_text[j1:j2])
    removed = ''.join(removed)
    if not removed.strip():
        return 'additive'
    codes = CODE.findall(removed)
    residual = re.sub(r'[\s。；;，,：:、·（）()“”"\'\-—…]', '', CODE.sub('', removed))
    if not residual and all(code in current_segment_text for code in codes):
        return 'lossy_redundant'
    return 'lossy_informative'


RENDER_DIFF_ORDER = {'additive': 0, 'lossy_redundant': 1, 'lossy_informative': 2}


def render_diff(project_path, against):
    """Line-level presentation diff with an explicit redundancy classification.

    `against` is an export directory (its 第XX集/XX段/提示词.txt files) or a
    manifest.json inside one. Classification never approves a loss: it only says
    whether removed wording is recoverable elsewhere in the same segment.
    """
    import difflib
    p, project, rp, resources, bp, batch = read_task(project_path)
    project['_path'] = str(p)
    base = Path(against).resolve()
    if base.name == 'manifest.json':
        base = base.parent
    if not base.is_dir():
        raise ValueError('RENDER_DIFF_BASELINE_NOT_DIRECTORY: ' + str(against))
    split = split_signatures(project)
    report = {'status': 'RENDER_DIFF_READ', 'baseline': str(base), 'signature_schema': 2 if split else 1,
              'render_version': render_version(project), 'segments': [], 'totals': {}, 'columns': {}, 'missing_baseline': []}
    counts = {name: 0 for name in RENDER_DIFF_ORDER}
    columns = {}
    for seg in batch.get('segments', []):
        text = render_segment(project, resources, batch, seg)
        q = base / ('第' + seg['episode'] + '集') / (seg['label'] + '段') / '提示词.txt'
        old = q.read_text(encoding='utf-8') if q.is_file() else fixed_export.baseline_text(base,seg['id'])
        if old is None:
            report['missing_baseline'].append(seg['id'])
            continue
        if old == text:
            continue
        old_lines, new_lines = old.splitlines(), text.splitlines()
        changed, worst, touched = [], 'additive', set()
        matcher = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == 'equal':
                continue
            pairs = max(i2 - i1, j2 - j1)
            for offset in range(pairs):
                old_line = old_lines[i1 + offset] if i1 + offset < i2 else ''
                new_line = new_lines[j1 + offset] if j1 + offset < j2 else ''
                if old_line == new_line:
                    continue
                column = old_line.split('：', 1)[0] if '：' in old_line else (
                    new_line.split('：', 1)[0] if '：' in new_line else '段首')
                if column not in COLUMN_LABELS and column not in TEN_COLUMNS:
                    column = '段首' if '分镜' not in old_line[:2] else '分镜头'
                classification = _diff_classification(old_line, new_line, text)
                touched.add(column)
                columns[column] = columns.get(column, 0) + 1
                if RENDER_DIFF_ORDER[classification] > RENDER_DIFF_ORDER[worst]:
                    worst = classification
                if len(changed) < 6:
                    changed.append({'column': column, 'classification': classification,
                                    'removed': old_line[:200], 'added': new_line[:200]})
        if not touched:
            continue
        counts[worst] += 1
        report['segments'].append({'segment_id': seg['id'], 'classification': worst,
                                   'columns': sorted(touched), 'changes': changed})
    report['totals'] = counts
    report['columns'] = columns
    report['classification'] = ('lossy_informative' if counts['lossy_informative'] else
                                'lossy_redundant' if counts['lossy_redundant'] else
                                'additive' if counts['additive'] else 'identical')
    report['meaning'] = ('Rendered wording only. additive = nothing removed; lossy_redundant = removed code/text still '
                         'reachable elsewhere in the same segment; lossy_informative = information that is gone. '
                         'This is evidence for a reviewer, not an approval or a semantic verdict.')
    return report


def migrate_signatures(project_path, ledger_path, out_path):
    """Recompute split subjects from a ledger's stored fields/bindings; never copy hashes.

    The ledger must already belong to the same task. A target keeps its signed findings
    only when the stored semantic fields and bindings are byte-identical to the current
    task; otherwise its checks are reset to pending. Rendered wording is *evidence*
    here: when it drifted, the migration records that fact instead of re-hashing it away.
    """
    p, project, rp, resources, bp, batch = read_task(project_path)
    if not split_signatures(project):
        raise ValueError('MIGRATION_REQUIRES_SPLIT_CONTRACT: set project.workflow_contract_version to 1.6.* first')
    source = load(ledger_path)
    identity = batch_runtime.ledger_identity(sys.modules[__name__], project_path)
    if not isinstance(source, dict) or any(source.get(k) != v for k, v in identity.items()):
        raise ValueError('MIGRATION_LEDGER_WRONG_TASK_OR_POLICY')
    items = source.get('items')
    if not isinstance(items, list) or any(not isinstance(row, dict) or not isinstance(row.get('target'), str) for row in items):
        raise ValueError('MIGRATION_LEDGER_INVALID')
    targets = continuity_targets(project_path)
    expected = {t['target']: t for t in targets}
    if {row['target'] for row in items} != set(expected):
        raise ValueError('MIGRATION_TARGET_COVERAGE_MISMATCH')
    carried = reset = 0
    rows, retained, recheck = [], [], []
    stored_pool = source.get('evidence_pool') if isinstance(source.get('evidence_pool'), dict) else {}
    for row in items:
        key = row['target']; target = expected[key]
        stored = row if isinstance(row.get('fields'), dict) else (stored_pool.get(key) or {})
        same_fields = stored.get('fields') == target['fields']
        same_bindings = stored.get('bindings') == target['bindings']
        if not isinstance(stored.get('fields'), dict):
            same_fields = same_bindings = False
        new = copy.deepcopy(row)
        previous_subject = row.get('subject_sha256')
        if same_fields and same_bindings:
            new['subject_sha256'] = target['subject_sha256']
            new['rendered_text'] = target['rendered_text']
            new['rendered_sha256'] = target['rendered_sha256']
            new['migrated'] = {'method': 'stored_fields_and_bindings_equal',
                               'from_subject_sha256': previous_subject,
                               'rendered_wording_changed': stored.get('rendered_sha256') not in (None, target['rendered_sha256'])}
            carried += 1; retained.append(key)
        else:
            new['subject_sha256'] = target['subject_sha256']
            new['rendered_text'] = target['rendered_text']
            new['rendered_sha256'] = target['rendered_sha256']
            new['checks'] = {d: {'status': 'pending', 'reason': '', 'anchor_ref': key,
                                 'checked_fields': list(target['fields'])} for d in CONTINUITY_DOMAINS}
            new['migrated'] = {'method': 'semantic_fields_changed',
                               'from_subject_sha256': previous_subject,
                               'reset': 'pending'}
            reset += 1; recheck.append(key)
        rows.append(new)
    pool = {t['target']: batch_runtime.ledger_pool_entry(t) for t in targets}
    out = {'protocol': 'prompt-continuity-ledger/2', **identity, 'scope': 'prompt_text_only',
           'status': 'pending', 'reviewer': source.get('reviewer', ''),
           'subject_sha256': snapshot(project_path),
           'quality': quality_contract.template(sys.modules[__name__], project_path, targets, source.get('quality')),
           'evidence_pool': pool, 'items': rows,
           'refresh': {'retained': retained, 'recheck': recheck},
           'migration': {'method': 'recomputed_from_stored_fields', 'carried': carried, 'reset': reset,
                         'targets': len(targets), 'source_ledger': str(Path(ledger_path).resolve()),
                         'from_signature_schema': source.get('signature_schema', 1)},
           'note': 'Mechanical signature migration. Carried findings were signed against identical semantic fields; '
                   'rendered wording is refreshed as evidence, never used to recompute identity. Reset targets are pending again.'}
    write(out_path, out, fresh=True)
    return {'status': 'SIGNATURES_MIGRATED', 'carried': carried, 'reset': reset, 'targets': len(targets),
            'output': str(Path(out_path).resolve()), 'quality_verified_by_tool': False}


def _visual_code(kind, resources, project=None):
    from workflow_contract import VISUAL_KINDS
    if kind not in VISUAL_KINDS:
        raise ValueError('unsupported asset kind: ' + str(kind))
    planned, problems = planning_items(resources)
    if problems:
        raise ValueError('invalid pending image: ' + str(problems))
    return next_visual_code(project or {}, resources, kind, {x.get('code') for x in planned.values()})


PRESET_DIR = PACKAGE / 'presets'


def preset_list():
    rows = []
    for path in sorted(PRESET_DIR.glob('*.json')):
        doc = load(path)
        rows.append({'name': doc.get('name') or path.stem,
                     'production_language': doc.get('production_language'),
                     'description': doc.get('description', ''),
                     'config': doc.get('config', {})})
    return {'status': 'PRESET_LIST', 'count': len(rows), 'presets': rows}


def preset_get(name, *, language=None):
    if not isinstance(name, str) or Path(name).name != name:
        raise ValueError('unknown preset: ' + str(name))
    path = PRESET_DIR / (str(name) + '.json')
    if not path.is_file():
        raise ValueError('unknown preset: ' + str(name))
    doc = load(path)
    if not isinstance(doc.get('config'), dict):
        raise ValueError('preset config missing: ' + str(name))
    preset_language = production_language({'production_language': doc.get('production_language')})
    if language is not None and preset_language.split('-')[0].lower() != language.split('-')[0].lower():
        raise ValueError(f'PRESET_PRODUCTION_LANGUAGE_CONFLICT: {name} ({preset_language}) / {language}')
    return doc


def _set_preset_config(project, preset, *, write_changes):
    config = project.setdefault('config', {})
    previous = {k: config.get(k) for k in preset['config']}
    config.update(preset['config'])
    return {'status': 'PRESET_APPLIED' if write_changes else 'PRESET_PREVIEW_NOT_WRITTEN',
            'preset': preset.get('name'), 'applied': preset['config'], 'previous': previous,
            'note': 'fixed_opening/setting 属项目专属，未由预设覆盖', 'quality_verified_by_tool': False}


def apply_preset(project_path, name, write_changes=False):
    p, project, rp, resources, bp, batch = read_task(project_path)
    preset = preset_get(name, language=production_language(project))
    result = _set_preset_config(project, preset, write_changes=write_changes)
    if write_changes:
        save_task(p, project, rp, resources, bp, batch)
    return result


def diagnose_check(project_path, stage='draft', top=10):
    """把 check 的错误/警告按代码汇总，便于看长报告。"""
    report = check(project_path, stage)
    errors, warnings = report.get('errors', []), report.get('warnings', [])
    def group(rows, label):
        counts = {}
        for row in rows:
            counts.setdefault(row['code'], []).append(row.get('where', ''))
        out = []
        for code, wheres in sorted(counts.items(), key=lambda kv: -len(kv[1]))[:top]:
            out.append({'kind': label, 'code': code, 'count': len(wheres), 'examples': wheres[:3]})
        return out
    groups = group(errors, 'error') + group(warnings, 'warning')
    return {'status': 'DIAGNOSED', 'stage': stage, 'errors': len(errors), 'warnings': len(warnings),
            'groups': groups, 'subject_sha256': report.get('subject_sha256'),
            'quality_verified_by_tool': False}


def add_asset(project_path, kind, entity_id, state_id, name, file_path, version,
              selection='candidate', usage=None, binds=None, reviewer=None, basis=None,
              write_changes=False):
    """接回明确待接图或新增真实素材；预览不写入，文件到位不认证实图采用。"""
    src = Path(file_path).resolve()
    if not src.is_file():
        raise ValueError('asset file not found: ' + str(src))
    if kind not in ('character', 'animal', 'scene', 'prop', 'group'):
        raise ValueError('kind must be character/animal/scene/prop/group')
    p, project, rp, resources, bp, batch = read_task(project_path)
    project['_path'] = str(p)
    controller_image_requirements(project, resources)
    planned, problems = planning_items(resources)
    if problems:
        raise ValueError('invalid pending image: ' + str(problems))
    pending = resources.get('pending_images', [])
    related = [x for x in pending if x.get('entity_id') == entity_id]
    matches = [x for x in related if x.get('kind') == kind and x.get('state_id') == state_id]
    if len(matches) > 1:
        raise ValueError('pending image identity/state is ambiguous or mismatched')
    existing = [x for x in resources.get('items', [])
                if x.get('kind') == kind and x.get('entity_id') == entity_id and x.get('state_id') == state_id]
    if len(existing) > 1 or matches and existing:
        raise ValueError('asset identity/state already has conflicting records')
    if related and not matches and not existing:
        raise ValueError('pending image identity/state is ambiguous or mismatched')
    sha = digest(src)
    reused = bool(existing)
    replacing = False
    compact = project.get("visual_code_scheme") == "compact/1"
    if reused:
        item = existing[0]
        old_file = item.get('file')
        original = item.get('original_file', old_file)
        same = isinstance(original, dict) and resolve(original, rp.parent).resolve() == src and sha_equal(original.get('sha256'), sha) and item.get('version') == version
        if not same:
            old_version = str(item.get('version',''))
            if not compact or not re.fullmatch(r'v[0-9]{2,}',old_version) or not re.fullmatch(r'v[0-9]{2,}',str(version)) or int(version[1:]) <= int(old_version[1:]):
                raise ValueError('asset already exists with different file/version; review replacement explicitly')
            replacing = True; reused = False
            expected_items, _ = receive_assets(resolve(project['sources']['assets'],p.parent),p.parent,project['project_id'])
            if any(row.get('id') == item.get('id') for row in expected_items):
                raise ValueError('ASSET_REBIND_REQUIRED_FOR_UPSTREAM_ITEM')
        rid = item['id']
        code = planned[rid].get('code')
        if not code:
            raise ValueError('existing asset has no current designed code')
    elif matches:
        original = matches[0]
        rid, code = original['id'], original['code']
    else:
        rid = state_id or entity_id
        if rid in planned:
            raise ValueError('asset id already exists: ' + rid)
        code = _visual_code(kind, resources, project)
    original_src = src
    if compact and not reused:
        base_item = item if replacing else matches[0] if matches else {}
        short = base_item.get('short_name') or base_item.get('name') or name
        names = load(resolve(project['sources']['names'],p.parent))
        adopted_name = reference_text.production_name(names.get(entity_id,{}),production_language(project)) if kind == 'character' else None
        ext = image_naming.decoded_extension(src)
        filename = image_naming.planned_filename({'kind':kind,'formal_prompt_code':code,'short_name':short,
            'adopted_character_name':adopted_name,'planned_version':version,'planned_extension':ext})
        target = p.parent/'work'/'规范图片'/filename
        if write_changes: image_naming.copy_image(src,target,sha)
        src = target
    try:
        rel = str(src.relative_to(p.parent))
    except ValueError:
        rel = str(src)
    if not reused:
        if replacing:
            previous = copy.deepcopy(item); item = dict(item)
            item.setdefault('previous_versions',[]).append({k:previous.get(k) for k in ('version','file','original_file')})
        else:
            item = dict(matches[0]) if matches else {}
        if compact:
            item['proposed_filename'] = filename
            item['short_name'] = short
            item['original_file'] = ref(original_src,p.parent)
        elif matches:
            item['proposed_filename'] = fixed_export._designed_image_name(item, code)
        item.update(id=rid, entity_id=entity_id, state_id=state_id or rid, version=version,
                    kind=kind, code=code, name=item.get('name') or name,
                    file={'path': rel, 'sha256': sha},
                    selection='candidate' if matches else selection,
                    usage=list(dict.fromkeys(item.get('usage', []) + (usage or []))),
                    source='user-added asset; local file only, no platform binding claimed', reviews={})
        if matches:
            resources['pending_images'] = [x for x in pending if x['id'] != rid]
        if replacing:
            resources['items'] = [item if old.get('id') == rid else old for old in resources.get('items', [])]
        else:
            resources.setdefault('items', []).append(item)
    impacted = []
    for spec in binds or []:
        sid, _, shot = spec.partition(':')
        seg = next((s for s in batch['segments'] if s['id'] == sid), None)
        if seg is None:
            raise ValueError('unknown segment for --bind: ' + sid)
        try:
            i = int(shot) - 1 if shot else 0
        except ValueError:
            raise ValueError('bad --bind shot: ' + spec)
        if not 0 <= i < len(seg['shots']):
            raise ValueError('shot out of range: ' + spec)
        ids = seg['shots'][i].setdefault('resource_ids', [])
        if rid not in ids:
            ids.append(rid)
            impacted.append(spec)
    if not reused:
        plan = code_template(project, resources, p.parent)
        reviewed = bool(reviewer and basis) and not matches
        resources['code_design'] = {'status': 'reviewed' if reviewed else 'pending',
                  'reviewer': reviewer if reviewed else '', 'basis': basis if reviewed else '',
                  'subject_sha256': plan['subject_sha256'], 'bindings': plan['bindings']}
        if 'retired_codes' in plan: resources['code_design']['retired_codes']=plan['retired_codes']
    design = resources.get('code_design', {})
    if write_changes and (not reused or impacted):
        controller_image_requirements(project, resources)
        save_task(p, project, rp, resources, bp, batch)
    return {'status': ('ASSET_ALREADY_PRESENT' if reused and not impacted else 'ASSET_ADDED') if write_changes else 'ASSET_ADD_PREVIEW_NOT_WRITTEN',
            'resource_id': rid, 'code': code, 'kind': kind, 'file': item['file'],
            'bound_shots': impacted, 'code_design_status': design['status'],
            'next': 'review code_design and re-check before downstream use' if design['status'] == 'pending' else 're-check impacted segments',
            'quality_verified_by_tool': False}


def media_review_template(project_path, out_path):
    """生成逐段媒体验收清单（视频/尾帧/听音/口型），全部 pending，不冒充已验收。"""
    p, project, rp, resources, bp, batch = read_task(project_path)
    project['_path'] = str(p)
    items = [{'segment': s['id'], 'episode': s['episode'], 'label': s['label'],
              'video': 'pending', 'tail_frame': 'pending', 'audio': 'pending',
              'lip_sync': 'pending', 'reviewer': '', 'status': 'pending', 'notes': ''}
             for s in batch['segments']]
    doc = {'protocol': 'prompt-media-review/1', 'project_id': project['project_id'],
           'subject_sha256': snapshot(project_path), 'items': items,
           'note': 'SYNTHETIC template only. Fill after actually watching the generated video; '
                   'this template does not certify media, platform binding or user acceptance.'}
    write(outside(out_path), doc, fresh=True)
    return {'status': 'PENDING_MEDIA_REVIEW_TEMPLATE_ONLY', 'segments': len(items),
            'output': str(Path(out_path).resolve()), 'quality_verified_by_tool': False}


def rules_search(query, limit=20):
    """在 SKILL.md 与 references/*.md 中按行检索规则原文。"""
    q = str(query or '').strip()
    if not q:
        raise ValueError('query required')
    hits = []
    files = [PACKAGE / 'SKILL.md'] + sorted((PACKAGE / 'references').glob('*.md')) + [PACKAGE / DESIGN_ROUTES['shot_options']]
    for f in files:
        if not f.is_file():
            continue
        for i, line in enumerate(f.read_text(encoding='utf-8-sig').splitlines(), 1):
            if q in line:
                hits.append({'file': f.relative_to(PACKAGE).as_posix(), 'line': i, 'text': line.strip()[:240]})
                if len(hits) >= limit:
                    return {'status': 'RULES_SEARCH', 'query': q, 'hits': hits, 'truncated': True}
    return {'status': 'RULES_SEARCH', 'query': q, 'hits': hits, 'truncated': False}


def bump_version(target, write_changes=False):
    """版本号单一来源：scripts/version.txt + SKILL.md 元数据。"""
    if not re.fullmatch(r'\d+\.\d+\.\d+-[ab]', str(target)):
        raise ValueError('version must look like 1.6.4-a')
    version_file = PACKAGE / 'scripts' / 'version.txt'
    old = version_file.read_text(encoding='utf-8').strip() if version_file.is_file() else None
    if write_changes:
        version_file.write_text(target + '\n', encoding='utf-8')
        skill = PACKAGE / 'SKILL.md'
        text = skill.read_text(encoding='utf-8')
        text = re.sub(r'(?m)^  version: "[^"]+"$', '  version: "' + target + '"', text)
        skill.write_text(text, encoding='utf-8')
    return {'status': 'VERSION_BUMPED' if write_changes else 'VERSION_BUMP_PREVIEW_NOT_WRITTEN',
            'from': old, 'to': target}


ANNOTATE_SFX = ['哗', '嗒', '哐', '锵', '叮', '铃', '窸窣', '沙沙', '咚', '嗡', '唰', '砰']
ANNOTATE_FX = ['雨雾体积光', '尘埃浮动', '冷光边缘', '光晕收束', '慢速飞溅', '阴影加深']


def _annotation_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('ANNOTATION_DUPLICATE_JSON_KEY:' + key)
        result[key] = value
    return result


def _annotation_input_digest(path, inputs=None, data=None):
    path = Path(path)
    actual = hashlib.sha256(data).hexdigest() if data is not None else digest(path) if path.is_file() else None
    if inputs is not None:
        key = str(path.absolute())
        if key in inputs and inputs[key] != actual:
            raise ValueError('ANNOTATION_EXTERNAL_INPUT_CHANGED:' + key)
        inputs[key] = actual
    return actual


def _annotation_load(path, inputs=None):
    data = Path(path).read_bytes()
    _annotation_input_digest(path, inputs, data)
    return json.loads(data.decode('utf-8-sig'))


def _annotation_source(units, speech):
    found = units.get(speech.get('unit_id'), [])
    a, b = speech.get('start'), speech.get('end')
    if (len(found) != 1 or found[0].get('type') not in SPEECH_TYPES
            or not isinstance(found[0].get('text'), str) or type(a) != int or type(b) != int
            or not 0 <= a < b <= len(found[0]['text'])):
        raise ValueError('ANNOTATION_SOURCE_INVALID_OR_AMBIGUOUS')
    return found[0]


def _annotation_adopted_sources(project, names, root, inputs=None):
    units = {}
    for unit in normalize_script(_annotation_load(resolve(project['sources']['script'], root), inputs), names, fixed_export.enabled(project), language=production_language(project)):
        units.setdefault(unit['id'], []).append(unit)
    return units


def annotation_target_hash(unit, speech, resources, names, root, adopted, inputs=None):
    original = adopted.get(unit.get('id'), [])
    if len(original) != 1 or original[0] != unit:
        raise ValueError('ANNOTATION_ADOPTED_SOURCE_STALE')
    route_list = resources.get('voice_routes', [])
    routes = {v.get('id'): v for v in route_list}
    if len(routes) != len(route_list) or not valid_binding(unit, speech, routes):
        raise ValueError('ANNOTATION_VOICE_INVALID_OR_AMBIGUOUS')
    voices = [routes[vid] for vid in voice_ids(speech)]
    audios = []
    for voice in voices:
        matches = [r for r in effective_items(resources) if r.get('id') == voice.get('resource_id')]
        if len(matches) > 1:
            raise ValueError('ANNOTATION_AUDIO_AMBIGUOUS')
        audios.append(matches[0] if matches else None)
    if len(voices) == 1:
        return object_hash({'source_unit': unit, 'speech': {k: v for k, v in speech.items() if k != 'performance'},
                            'speaker': names.get(unit.get('speaker')), 'voice': voices[0], 'audio': audios[0]})
    return object_hash({'source_unit': unit, 'speech': {k: v for k, v in speech.items() if k != 'performance'},
                        'speakers': [names.get(i) for i in speaker_ids(unit)], 'voices': voices, 'audios': audios})


def annotation_targets(project_path):
    """Read-only patch template; source and voice anchors are not review verdicts."""
    p, project, rp, resources, bp, batch = read_task(project_path)
    inputs = {}
    names = _annotation_load(resolve(project['sources']['names'], p.parent), inputs)
    adopted = _annotation_adopted_sources(project, names, p.parent, inputs)
    units, segments = {}, {}
    for unit in batch.get('story_units', []):
        units.setdefault(unit.get('id'), []).append(unit)
    for seg in batch.get('segments', []):
        if seg['id'] in segments:
            raise ValueError('ANNOTATION_SEGMENT_AMBIGUOUS')
        shots = {}
        for i, shot in enumerate(seg.get('shots', []), 1):
            updates, seen = [], set()
            for sp in shot.get('speech', []):
                unit = _annotation_source(units, sp)
                key = (sp['unit_id'], sp['start'], sp['end'])
                if key in seen:
                    raise ValueError('ANNOTATION_SPEECH_AMBIGUOUS')
                seen.add(key)
                updates.append({k: sp[k] for k in ('unit_id', 'start', 'end')})
                updates[-1].update(target_sha256=annotation_target_hash(unit, sp, resources, names, p.parent, adopted, inputs),
                                   before=sp.get('performance', ''), performance=sp.get('performance', ''))
            if updates:
                shots[str(i)] = {'speech_updates': updates}
        segments[seg['id']] = {'shots': shots}
    return {'project_id': project['project_id'], 'segments': segments}


def _annotate_conflicts(seg, index, change, units, resources, names, root, adopted, inputs=None):
    """校验一条补丁；返回 (problems, normalized)。"""
    problems, norm = [], {}
    shot = seg['shots'][index]
    allowed = {'performance_prefix', 'speech_updates', 'sfx_append', 'picture_append'}
    if not change or set(change) - allowed:
        problems.append('ANNOTATION_FIELDS_INVALID')
    if 'performance_prefix' in change and 'speech_updates' in change:
        problems.append('ANNOTATION_MODES_CONFLICT')
    if 'performance_prefix' in change:
        prefix = change['performance_prefix']
        speech = shot.get('speech', [])
        visibility = shot.get('visibility', {})
        faces = set(shot.get('visible_ids', [])) - set(visibility.get('partial_ids', [])) - set(visibility.get('offscreen_ids', []))
        if 'mouth_visible_ids' in visibility:
            faces &= set(visibility['mouth_visible_ids'])
        if not isinstance(prefix, str) or not prefix.strip():
            problems.append('PERFORMANCE_PREFIX_INVALID')
        elif len(speech) != 1:
            problems.append('PREFIX_REQUIRES_PRECISE_TARGET')
        else:
            try:
                unit = _annotation_source(units, speech[0])
                annotation_target_hash(unit, speech[0], resources, names, root, adopted, inputs)
                if (unit['type'] != 'dialogue' or 'speakers' in unit or unit.get('speaker') not in faces
                        or dialogue_location(unit, speech[0], shot.get('visible_ids', [])) != 'onscreen'):
                    problems.append('PREFIX_REQUIRES_VISIBLE_DIALOGUE_FACE')
                else:
                    norm['performance_prefix'] = prefix.strip()
            except ValueError as exc:
                problems.append(str(exc))
    if 'speech_updates' in change:
        updates = change['speech_updates']
        if not isinstance(updates, list) or not updates:
            problems.append('SPEECH_UPDATES_REQUIRED')
        else:
            seen = set()
            norm['speech_updates'] = []
            for update in updates:
                if (not isinstance(update, dict) or set(update) != {'unit_id', 'start', 'end', 'target_sha256', 'before', 'performance'}
                        or not isinstance(update['unit_id'], str) or type(update['start']) != int or type(update['end']) != int
                        or not isinstance(update['before'], str) or not isinstance(update['performance'], str) or not update['performance'].strip()):
                    problems.append('SPEECH_UPDATE_FIELDS_INVALID')
                    continue
                key = (update['unit_id'], update['start'], update['end'])
                if key in seen:
                    problems.append('DUPLICATE_SPEECH_TARGET')
                    continue
                seen.add(key)
                found = [(n, sp) for n, sp in enumerate(shot.get('speech', []))
                         if (sp.get('unit_id'), sp.get('start'), sp.get('end')) == key]
                if len(found) != 1:
                    problems.append('SPEECH_TARGET_MISSING_OR_AMBIGUOUS')
                    continue
                n, sp = found[0]
                try:
                    unit = _annotation_source(units, sp)
                    current = annotation_target_hash(unit, sp, resources, names, root, adopted, inputs)
                    if not sha_equal(current, update['target_sha256']):
                        problems.append('SPEECH_TARGET_STALE')
                    elif sp.get('performance', '') not in (update['before'], update['performance']):
                        problems.append('SPEECH_PERFORMANCE_STALE')
                    else:
                        norm['speech_updates'].append((n, update['performance']))
                except ValueError as exc:
                    problems.append(str(exc))
    sfx = change.get('sfx_append')
    if 'sfx_append' in change:
        if not isinstance(sfx, str):
            problems.append('SFX_APPEND_INVALID')
            sfx = ''
        sfx = sfx.strip()
        if not (sfx.startswith('（') and sfx.endswith('）') and sfx[1:-1] in ANNOTATE_SFX):
            problems.append('SFX_APPEND_INVALID')
        else:
            norm['sfx_append'] = sfx
    fx = change.get('picture_append')
    if 'picture_append' in change:
        if not isinstance(fx, str):
            problems.append('PICTURE_APPEND_INVALID')
            fx = ''
        fx = fx.strip()
        if not fx.startswith('；特效：') or not any(x in fx for x in ANNOTATE_FX):
            problems.append('PICTURE_APPEND_INVALID')
        else:
            norm['picture_append'] = fx
    return problems, norm


def apply_annotations(project_path, patch_path, write_changes=False):
    """Validate the whole annotation patch before the existing task transaction saves it."""
    patch_file = Path(patch_path).resolve()
    if not patch_file.is_file():
        raise ValueError('annotation patch not found: ' + str(patch_file))
    patch_bytes=patch_file.read_bytes()
    patch = json.loads(patch_bytes.decode('utf-8-sig'), object_pairs_hook=_annotation_json_object)
    if not isinstance(patch, dict) or not isinstance(patch.get('segments'), dict):
        raise ValueError('annotation patch must be {"segments": {...}}')
    p, project, rp, resources, bp, batch = read_task(project_path)
    require_prompt_intake(project, p.parent)
    with batch_runtime.task_lock(p.parent):
        current_files = column_patch.generation(sys.modules[__name__], p)
        if any(load(path) != value for path, value in ((p, project), (rp, resources), (bp, batch))):
            raise ValueError('ANNOTATION_TASK_EDIT_CONFLICT')
    project['_path'] = str(p)
    inputs = {str(path): sha for path, sha in prompt_intake_dependency(project, p.parent).items()}
    names = _annotation_load(resolve(project['sources']['names'], p.parent), inputs)
    adopted = _annotation_adopted_sources(project, names, p.parent, inputs)
    units, segs = {}, {}
    for unit in batch.get('story_units', []):
        units.setdefault(unit.get('id'), []).append(unit)
    for seg in batch.get('segments', []):
        segs.setdefault(seg.get('id'), []).append(seg)
    stat = {'segments': 0, 'performance_prefix': 0, 'speech_updates': 0, 'sfx_append': 0, 'picture_append': 0,
            'rejected': [], 'unknown_segments': []}
    if set(patch) - {'project_id', 'segments'}:
        stat['rejected'].append({'problems': ['ANNOTATION_PATCH_FIELDS_INVALID']})
    if 'project_id' in patch and patch['project_id'] != project['project_id']:
        stat['rejected'].append({'problems': ['ANNOTATION_PROJECT_MISMATCH']})
    staged, touched = [], set()
    for sid, payload in sorted(patch['segments'].items()):
        found = segs.get(sid, [])
        if not found:
            stat['unknown_segments'].append(sid)
            continue
        if len(found) != 1 or not isinstance(payload, dict) or set(payload) != {'shots'} or not isinstance(payload['shots'], dict):
            stat['rejected'].append({'segment': sid, 'problems': ['ANNOTATION_SEGMENT_INVALID_OR_AMBIGUOUS']})
            continue
        seg = found[0]
        require_prompt_episode(project, seg.get('episode'))
        stat['segments'] += 1
        for idx, change in payload['shots'].items():
            try:
                if not str(idx).isdigit():
                    raise ValueError('invalid shot')
                i = int(idx) - 1
            except (ValueError, TypeError):
                stat['rejected'].append({'segment': sid, 'shot': idx, 'problems': ['SHOT_INDEX_INVALID']})
                continue
            if not (0 <= i < len(seg['shots'])) or not isinstance(change, dict):
                stat['rejected'].append({'segment': sid, 'shot': idx, 'problems': ['SHOT_OUT_OF_RANGE']})
                continue
            shot = seg['shots'][i]
            problems, norm = _annotate_conflicts(seg, i, change, units, resources, names, p.parent, adopted, inputs)
            if (sid, i) in touched:
                problems.append('DUPLICATE_SHOT_TARGET')
            touched.add((sid, i))
            if 'speech_updates' in change and patch.get('project_id') != project['project_id']:
                problems.append('ANNOTATION_PROJECT_REQUIRED_OR_MISMATCH')
            if problems:
                stat['rejected'].append({'segment': sid, 'shot': idx, 'problems': problems})
            staged.append((shot, norm))
    if stat['rejected'] or stat['unknown_segments']:
        return dict(stat, status='BLOCKED', quality_verified_by_tool=False)
    for shot, norm in staged:
        for n, value in norm.get('speech_updates', []):
            if shot['speech'][n].get('performance') != value:
                shot['speech'][n]['performance'] = value
                stat['speech_updates'] += 1
        if norm.get('performance_prefix'):
            sp = shot['speech'][0]
            old = str(sp.get('performance', ''))
            if not old.startswith(norm['performance_prefix']):
                sp['performance'] = norm['performance_prefix'] + old.lstrip('；')
                stat['performance_prefix'] += 1
        if norm.get('sfx_append'):
            cur = str(shot.get('sfx', '')).rstrip()
            if norm['sfx_append'] not in cur:
                end = '。' if cur.endswith('。') else ''
                if end:
                    cur = cur[:-1]
                shot['sfx'] = cur + norm['sfx_append'] + end
                stat['sfx_append'] += 1
        if norm.get('picture_append'):
            cur = str(shot.get('picture', '')).rstrip()
            if norm['picture_append'] not in cur:
                if cur.endswith('。'):
                    cur = cur[:-1]
                shot['picture'] = cur + norm['picture_append']
                stat['picture_append'] += 1
    if write_changes and any(stat[k] for k in ('speech_updates', 'performance_prefix', 'sfx_append', 'picture_append')):
        inputs[str(patch_file)]=hashlib.sha256(patch_bytes).hexdigest()
        segment_review.record_patch(sys.modules[__name__],project,load(bp),batch,patch_file,p.parent)
        batch_runtime.save_containers(sys.modules[__name__], p, project, rp, resources, bp, batch,
                                      expected_files=current_files, expected_inputs=inputs)
        stat.update(segment_review.affected_queue(sys.modules[__name__],p,project,batch,{sid for sid,_ in touched}))
    stat['status'] = 'ANNOTATION_APPLIED' if write_changes else 'ANNOTATION_PREVIEW_NOT_WRITTEN'
    stat['quality_verified_by_tool'] = False
    return stat


def boundary_bind(project_path, backup_path, write_changes=False):
    """Store diagnostic baseline only. Any content change still requires current triad review."""
    from production_contract import triad_bundle
    backup = load(Path(backup_path).resolve())
    p, project, rp, resources, bp, batch = read_task(project_path)
    project['_path'] = str(p)
    old_segs = {s['id']: s for s in backup.get('segments', [])}
    rows = [(s['id'], s) for s in batch['segments']]
    bound = []
    for idx, seg in enumerate(batch['segments']):
        handoff = seg.get('continuation', {}).get('handoff')
        if not isinstance(handoff, dict):
            continue
        old = old_segs.get(seg['id'])
        if old is None:
            continue
        previous = old_segs.get(rows[idx - 1][0]) if idx else None
        prev_shot = previous['shots'][-1] if previous and previous.get('shots') else None
        following = old['shots'][1] if len(old.get('shots', [])) > 1 else (
            rows[idx + 1][1]['shots'][0] if idx + 1 < len(rows) and rows[idx + 1][1].get('shots') else None)
        handoff['append_only_base'] = triad_bundle(prev_shot, old['shots'][0], following)
        handoff['append_only_base_note'] = 'diagnostic snapshot only; additions never bypass current review'
        bound.append(seg['id'])
    if write_changes:
        save_task(p, project, rp, resources, bp, batch)
    return {'status': 'BOUNDARY_BASE_BOUND' if write_changes else 'BOUNDARY_BASE_PREVIEW_NOT_WRITTEN',
            'segments': len(bound), 'quality_verified_by_tool': False}


def upgrade_task(project_path, target='1.6.3-a', write_changes=False):
    p, project, rp, resources, bp, batch = read_task(project_path)
    project['_path'] = str(p)
    old = project.get('workflow_contract_version')
    project['workflow_contract_version'] = target
    if write_changes:
        save_task(p, project, rp, resources, bp, batch)
    return {'status': 'TASK_UPGRADED' if write_changes else 'TASK_UPGRADE_PREVIEW_NOT_WRITTEN',
            'from': old, 'to': target, 'quality_verified_by_tool': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    p = commands.add_parser('segment-plan', help='Read-only complete-unit repartition proposal; no continuation or content approval')
    p.add_argument('--project', required=True); p.add_argument('--report', required=True)
    p = commands.add_parser('compose-context', help='Read current inputs for forward first-draft authoring')
    p.add_argument('--project', required=True); p.add_argument('--report'); p.add_argument('--plan')
    p = commands.add_parser('narration-context', help='Read adopted VO/OS sentences for separate recording before storyboarding')
    p.add_argument('--project', required=True); p.add_argument('--report')
    p = commands.add_parser('script-master', help='Read all adopted actions and speech for the requested episodes before storyboarding')
    p.add_argument('--project', required=True); p.add_argument('--episodes', required=True)
    p.add_argument('--out', dest='report', help='Optional fresh JSON file')
    p = commands.add_parser('compose', help='Construct a fresh batch from explicit source events and carried state; never approve')
    p.add_argument('--project', required=True); p.add_argument('--plan', required=True)
    p.add_argument('--out', required=True); p.add_argument('--report')
    p = commands.add_parser('init')
    for k in ('out', 'project-id', 'script', 'names', 'assets', 'decision'): p.add_argument('--' + k, required=True)
    p.add_argument('--episode', action='append')
    p.add_argument('--production-language', required=True, help='explicit language tag, e.g. es, en, fr')
    p.add_argument('--visual-code-scheme',choices=('compact/1','legacy/1'),default='compact/1')
    p.add_argument('--workflow-intake', help='bind a workflow-intake/1 JSON file')
    p.add_argument('--extraction-handoff', help='reviewed source-to-JSON extraction handoff')
    p.add_argument('--adaptation-handoff', help='reviewed adaptation prerequisite handoff')
    p.add_argument('--localization-handoff', help='reviewed localization prerequisite handoff')
    p.add_argument('--speech-output', choices=(DIALOGUE_ONLY, GENERATED_SPEECH), help='新项目按用户选择传入；省略时返回两项供选择')
    p.add_argument('--preset', help='initialize with a matching production-language preset (see preset-list)')
    p = commands.add_parser('novel-init', help='Bind a reviewed internal script and provenance; does not convert prose')
    for k in ('out','project-id','novel','script','source-map','names','assets','decision'): p.add_argument('--'+k, required=True)
    p.add_argument('--episode',action='append'); p.add_argument('--production-language',required=True,help='explicit language tag, e.g. es, en, fr'); p.add_argument('--visual-code-scheme',choices=('compact/1','legacy/1'),default='compact/1')
    p.add_argument('--speech-output', choices=(DIALOGUE_ONLY, GENERATED_SPEECH), help='新项目按用户选择传入；省略时返回两项供选择')
    p.add_argument('--workflow-intake', required=True, help='workflow-intake/1 JSON with prompt authorization')
    p = commands.add_parser('intake-bind', help='bind an existing workflow-intake/1 record')
    p.add_argument('--project', required=True); p.add_argument('--workflow-intake', required=True)
    p.add_argument('--extraction-handoff'); p.add_argument('--adaptation-handoff'); p.add_argument('--localization-handoff')
    p = commands.add_parser('asset-plan-bind', help='Bind the current controller asset plan without claiming media exists')
    p.add_argument('--project', required=True); p.add_argument('--asset-project', required=True)
    p.add_argument('--out', required=True); p.add_argument('--yes', action='store_true')
    p = commands.add_parser('worker-init', help='Create an independent scoped task from frozen global resources')
    p.add_argument('--project',required=True); p.add_argument('--out',required=True); p.add_argument('--episode',action='append',required=True)
    p = commands.add_parser('merge-boundaries', help='Create pending boundary review bound to current segment bytes')
    p.add_argument('--project',required=True); p.add_argument('--worker',action='append',required=True); p.add_argument('--out',required=True)
    p = commands.add_parser('merge-tasks', help='Validate independent workers and optionally atomically save the canonical batch')
    p.add_argument('--project',required=True); p.add_argument('--worker',action='append',required=True)
    p.add_argument('--boundary-review',required=True); p.add_argument('--out',required=True); p.add_argument('--yes',action='store_true')
    p = commands.add_parser('preset-list', help='List configuration presets')
    p = commands.add_parser('preset-show', help='Show one preset')
    p.add_argument('--name', required=True)
    p = commands.add_parser('apply-preset', help='Apply a configuration preset to a project config')
    p.add_argument('--project', required=True); p.add_argument('--name', required=True)
    p.add_argument('--yes', action='store_true'); p.add_argument('--report')
    p = commands.add_parser('diagnose', help='Run check and group errors/warnings by code')
    p.add_argument('--project', required=True); p.add_argument('--stage', choices=list(REQUIRED), default='draft')
    p.add_argument('--top', type=int, default=10); p.add_argument('--report')
    p = commands.add_parser('read')
    for k in ('project', 'rule', 'excerpt', 'application'): p.add_argument('--' + k, required=True)
    p = commands.add_parser('sync', help='Refresh only actual container hashes after intentional edits; not sources or reviews')
    p.add_argument('--project', required=True)
    for command in ('check', 'fingerprint', 'build', 'resume-build', 'review-ledger', 'verify', 'verify-delivery', 'status', 'record', 'continuity-template', 'code-template','appearance-template','voice-template','production-template'):
        p = commands.add_parser(command)
        p.add_argument('--project', required=True)
        if command != 'verify-delivery': p.add_argument('--report')
        if command == 'check': p.add_argument('--stage', choices=list(REQUIRED), default='draft')
        if command == 'fingerprint': p.add_argument('--segment')
        if command in ('build', 'resume-build', 'review-ledger', 'verify', 'verify-delivery', 'record', 'continuity-template','code-template','appearance-template','voice-template','production-template'): p.add_argument('--out', required=True)
        if command in ('build','resume-build'):
            p.add_argument('--package-registered-audio',action=argparse.BooleanOptionalAction,default=None)
        if command in ('status', 'record', 'verify-delivery'): p.add_argument('--state', required=True)
        if command=='review-ledger':p.add_argument('--previous')
    p = commands.add_parser('render-diff', help='Line-level presentation diff; classifies additive / lossy_redundant / lossy_informative')
    p.add_argument('--project', required=True); p.add_argument('--against', required=True); p.add_argument('--report')
    p = commands.add_parser('review-queue', help='List current pending, returned and reviewed ten-column segments or open their full review packet')
    p.add_argument('--project', required=True); p.add_argument('--report')
    selected=p.add_mutually_exclusive_group(); selected.add_argument('--segment'); selected.add_argument('--episode')
    p = commands.add_parser('segment-submit', help='Submit one completed ten-column segment; returns its review packet immediately')
    p.add_argument('--project',required=True); p.add_argument('--input',required=True); p.add_argument('--segment'); p.add_argument('--author-plan'); p.add_argument('--report')
    p = commands.add_parser('review-submit', help='Record one actual independent reading for exactly one version and scope')
    p.add_argument('--project', required=True); p.add_argument('--receipt', required=True); p.add_argument('--report')
    p = commands.add_parser('review-bind', help='Bind a current pending/pass/fail ledger; never infer approval')
    p.add_argument('--project', required=True); p.add_argument('--review', required=True)
    p.add_argument('--yes', action='store_true'); p.add_argument('--report')
    p = commands.add_parser('migrate-signatures', help='Recompute split subjects from a ledger\'s stored fields/bindings')
    p.add_argument('--project', required=True); p.add_argument('--ledger', required=True)
    p.add_argument('--out', required=True); p.add_argument('--report')
    p = commands.add_parser('annotate', help='Preview/apply exact performance annotations, or read current patch targets')
    p.add_argument('--project', required=True)
    annotation_input = p.add_mutually_exclusive_group(required=True)
    annotation_input.add_argument('--patch'); annotation_input.add_argument('--targets', action='store_true')
    p.add_argument('--yes', action='store_true'); p.add_argument('--report')
    p = commands.add_parser('remake-plan', help='Read-only review of source shots split into several public numbers')
    p.add_argument('--project', required=True); p.add_argument('--source-map', required=True)
    p.add_argument('--segment', action='append', help='Inspect these segments and their incoming boundaries')
    p = commands.add_parser('remake-bind', help='Bind a current source map; never approve observations or reviews')
    p.add_argument('--project', required=True); p.add_argument('--source-map', required=True); p.add_argument('--yes', action='store_true')
    p = commands.add_parser('column-plan', help='Propose candidate column designs; never approve')
    p.add_argument('--project', required=True); p.add_argument('--report')
    p = commands.add_parser('column-apply', help='Preview or apply optimistic column patch using existing task transaction')
    p.add_argument('--project', required=True); p.add_argument('--patch', required=True)
    p.add_argument('--backup'); p.add_argument('--yes', action='store_true'); p.add_argument('--report')
    p = commands.add_parser('column-restore', help='Restore exact pre-patch containers only if no later edits')
    p.add_argument('--project', required=True); p.add_argument('--backup', required=True)
    p.add_argument('--yes', action='store_true'); p.add_argument('--report')
    p = commands.add_parser('segment-replace', help='Read or apply one source-preserving segment replacement; never approve content')
    p.add_argument('--project', required=True); p.add_argument('--segment', required=True)
    p.add_argument('--patch'); p.add_argument('--backup'); p.add_argument('--yes', action='store_true'); p.add_argument('--report')
    p = commands.add_parser('segment-prepare', help='Prepare one unreviewed segment patch from explicit per-shot header values')
    for k in ('project', 'segment', 'patch', 'header-values', 'report'):p.add_argument('--'+k, required=True)
    p = commands.add_parser('boundary-bind', help='Store diagnostic triad snapshots; does not waive review')
    p.add_argument('--project', required=True); p.add_argument('--backup', required=True)
    p.add_argument('--yes', action='store_true'); p.add_argument('--report')
    p = commands.add_parser('upgrade-task', help='Upgrade a legacy task to the split-signature protocol')
    p.add_argument('--project', required=True); p.add_argument('--to', default='1.6.4-a')
    p.add_argument('--yes', action='store_true'); p.add_argument('--report')
    p = commands.add_parser('asset-rebind', help='Rebind only named resources to a reviewed newer asset handoff')
    p.add_argument('--project',required=True); p.add_argument('--assets',required=True)
    p.add_argument('--mapping',required=True); p.add_argument('--out',required=True); p.add_argument('--yes',action='store_true')
    p = commands.add_parser('asset-add', help='Add one real asset: allocate code, write resources, optional shot binding')
    for key in ('project', 'kind', 'entity-id', 'state-id', 'name', 'file', 'version'):
        p.add_argument('--' + key, required=True)
    p.add_argument('--usage', action='append'); p.add_argument('--bind', action='append')
    p.add_argument('--reviewer'); p.add_argument('--basis')
    p.add_argument('--yes', action='store_true'); p.add_argument('--report')
    p = commands.add_parser('media-review-template', help='Pending per-segment media review checklist (video/tail frame/audio/lip sync)')
    p.add_argument('--project', required=True); p.add_argument('--out', required=True); p.add_argument('--report')
    p = commands.add_parser('rules-search', help='Search SKILL.md and references for a literal string')
    p.add_argument('--query', required=True); p.add_argument('--limit', type=int, default=20); p.add_argument('--report')
    p = commands.add_parser('shot-options', help='Show the active ten-column shot design options')
    p.add_argument('--domain'); p.add_argument('--report')
    p = commands.add_parser('bump-version', help='Single-source version bump (version.txt + SKILL.md metadata)')
    p.add_argument('--to', required=True); p.add_argument('--yes', action='store_true'); p.add_argument('--report')
    args = parser.parse_args(argv)
    try:
        if args.command == 'segment-plan':
            if outside(args.report).exists():
                raise ValueError('Report must be a fresh independent file')
            import segment_reflow
            result = segment_reflow.run(sys.modules[__name__], args.project)
        elif args.command == 'narration-context':
            import first_draft
            result = first_draft.narration_context(sys.modules[__name__], args.project)
        elif args.command == 'script-master':
            import first_draft
            project_path = Path(args.project)
            if project_path.is_dir():
                project_path = project_path / 'project.json'
            if args.report and outside(args.report) == project_path.resolve().parent / 'script-master-layout.json':
                raise ValueError('SCRIPT_MASTER_OUTPUT_IS_LAYOUT_INPUT')
            episodes = [ep(value.strip()) for value in args.episodes.split(',')]
            if len(set(episodes)) != len(episodes):
                raise ValueError('SCRIPT_MASTER_DUPLICATE_EPISODE')
            result = first_draft.run(sys.modules[__name__], project_path, _master_episodes=episodes)
        elif args.command in ('compose-context', 'compose'):
            # Validate both destinations before the constructor can emit anything.
            report = outside(args.report) if args.report else None
            output = outside(args.out) if args.command == 'compose' else None
            if report is not None and report.exists(): raise ValueError('Report must be a fresh independent file')
            if output is not None and output.exists(): raise ValueError('Candidate must be a fresh independent file')
            if output is not None and report is not None and (output == report or output in report.parents or report in output.parents):
                raise ValueError('Candidate and report must be independent files')
            for destination in (output, report):
                if destination is not None and any(q.exists() and not q.is_dir() for q in destination.parents):
                    raise ValueError('Output parent must be a directory')
            import first_draft
            result = first_draft.run(sys.modules[__name__], args.project,
                args.plan, args.out if args.command == 'compose' else None,
                preview=args.command == 'compose-context' and args.plan is not None)
        elif args.command == 'init':
            result = init_task(args.out, args.project_id, args.script, args.names, args.assets, args.decision, args.episode, language=args.production_language, code_scheme=args.visual_code_scheme, intake_path=args.workflow_intake, extraction_handoff=args.extraction_handoff, adaptation_handoff=args.adaptation_handoff, localization_handoff=args.localization_handoff, speech_output=args.speech_output, preset=args.preset)
        elif args.command == 'novel-init': result = novel_parallel.novel_init(sys.modules[__name__],args)
        elif args.command == 'intake-bind': result = bind_intake(args.project, args.workflow_intake, args.extraction_handoff, args.adaptation_handoff, args.localization_handoff)
        elif args.command == 'asset-plan-bind': result = novel_parallel.bind_asset_plan(sys.modules[__name__],args.project,args.asset_project,args.out,args.yes)
        elif args.command == 'worker-init': result = novel_parallel.worker_init(sys.modules[__name__],args.project,args.out,args.episode)
        elif args.command == 'merge-boundaries': result = novel_parallel.boundary_template(sys.modules[__name__],args.project,args.worker,args.out)
        elif args.command == 'merge-tasks': result = novel_parallel.assemble(sys.modules[__name__],args.project,args.worker,args.boundary_review,args.out,args.yes)
        elif args.command == 'preset-list': result = preset_list()
        elif args.command == 'preset-show': result = preset_get(args.name)
        elif args.command == 'apply-preset': result = apply_preset(args.project, args.name, write_changes=args.yes)
        elif args.command == 'diagnose': result = diagnose_check(args.project, args.stage, args.top)
        elif args.command == 'remake-plan':
            pp = Path(args.project).resolve()
            project = load(pp)
            batch = load(resolve(project['batch'], pp.parent))
            result = remake_contract.source_cut_plan(project, pp.parent, args.source_map, batch=batch, segment_ids=args.segment)
        elif args.command == 'remake-bind':
            pp,project,rp,resources,bp,batch=read_task(args.project)
            project,batch=remake_contract.bind(project,batch,pp.parent,args.source_map)
            if args.yes: save_task(pp,project,rp,resources,bp,batch)
            result={'status':'REMAKE_BINDINGS_SAVED_NOT_REVIEWED' if args.yes else 'REMAKE_BINDINGS_PREVIEW','project':project,'bindings':{s['id']:[sh['remake_binding'] for sh in s['shots']] for s in batch['segments']}}
        elif args.command == 'column-plan':result=column_patch.plan(sys.modules[__name__],args.project)
        elif args.command == 'column-apply':result=column_patch.apply(sys.modules[__name__],args.project,args.patch,args.backup,args.yes)
        elif args.command == 'column-restore':result=column_patch.restore(sys.modules[__name__],args.project,args.backup,args.yes)
        elif args.command == 'segment-replace':
            if args.report and outside(args.report).exists():raise ValueError('Report must be a fresh independent file')
            if not args.patch and (args.yes or args.backup):raise ValueError('Segment template is read-only; provide --patch for changes')
            result=(segment_patch.apply(sys.modules[__name__],args.project,args.segment,args.patch,args.backup,args.yes)
                    if args.patch else segment_patch.template(sys.modules[__name__],args.project,args.segment))
        elif args.command == 'segment-prepare':
            if outside(args.report).exists():raise ValueError('Report must be a fresh independent file')
            result=segment_patch.prepare(sys.modules[__name__],args.project,args.segment,args.patch,args.header_values)
        elif args.command == 'read':
            result = register_read(args.project, args.rule, args.excerpt, args.application)
        elif args.command == 'sync':
            a = read_task(args.project); save_task(*a)
            result = {'status': 'CONTAINER_HASHES_REFRESHED_NOT_REVIEWED'}
        elif args.command == 'fingerprint':
            result = {'status': 'CURRENT_FINGERPRINT', 'sha256': snapshot(args.project, args.segment), 'execution': execution_identity()}
        elif args.command == 'check': result = check(args.project, args.stage)
        elif args.command == 'build': result = build(args.project, args.out,package_registered_audio=args.package_registered_audio)
        elif args.command == 'resume-build':result=resume_build(args.project,args.out,package_registered_audio=args.package_registered_audio)
        elif args.command == 'review-ledger':
            write(outside(args.out),review_ledger(args.project,load(args.previous) if args.previous else None),fresh=True)
            result={'status':'PENDING_LEDGER_NOT_REVIEWED','output':args.out}
        elif args.command == 'review-queue':
            result=segment_review.queue(sys.modules[__name__],args.project,args.segment,args.episode)
        elif args.command == 'segment-submit':
            result=segment_review.submit_segment(sys.modules[__name__],args.project,args.input,args.segment,args.author_plan)
        elif args.command == 'review-submit':
            result=segment_review.submit(sys.modules[__name__],args.project,load(args.receipt))
        elif args.command == 'review-bind': result=review_bind(args.project,args.review,args.yes)
        elif args.command == 'production-template':
            pp,project,rp,resources,bp,batch=read_task(args.project)
            require_prompt_intake(project, pp.parent)
            names=load(resolve(project['sources']['names'],pp.parent))
            value=pending_template(project,batch,root=pp.parent,names=names)
            targets=prompt_target_episodes(project)
            scoped_ids={seg['id'] for seg in batch.get('segments',[]) if ep(seg.get('episode')) in targets}
            value['observations']['items']=[row for row in value['observations']['items']
                if row.get('target','').split('/')[0] in scoped_ids]
            value['editing']=[row for row in value['editing'] if row.get('segment_id') in scoped_ids]
            if isinstance(value.get('camera_revision_context'),dict):
                value['camera_revision_context']['targets']=[target for target in value['camera_revision_context'].get('targets',[])
                    if target.split('/')[0] in scoped_ids]
            write(outside(args.out),value,fresh=True)
            result={'status':'PENDING_SOURCE_AND_CAMERA_TEMPLATE_ONLY','output':args.out}
        elif args.command == 'continuity-template':
            write(outside(args.out), continuity_template(args.project), fresh=True)
            result = {'status': 'PENDING_CONTINUITY_TEMPLATE_ONLY', 'output': args.out}
        elif args.command in ('code-template','appearance-template','voice-template'):
            pp,project,rp,resources,bp,batch=read_task(args.project)
            require_prompt_intake(project, pp.parent)
            if args.command=='code-template':value=code_template(project,resources,pp.parent)
            else:
                problems=[]
                validate_codes(project,resources,pp.parent,lambda *x:problems.append(x))
                if problems:raise ValueError('Review actual image-code mapping before downstream planning: '+str(problems))
                if args.command=='appearance-template':value=appearance_template(project,batch)
                else:
                    names=load(resolve(project['sources']['names'],pp.parent))
                    validate_appearances(project,resources,batch,names,'delivery',lambda *x:problems.append(x),lambda *x:None)
                    if problems:raise ValueError('Review complete segment appearances before voice design: '+str(problems))
                    value=voice_routes_template(resources,batch,names,video=True,project=project)
                    targets=prompt_target_episodes(project)
                    scoped_speakers={identity for unit in batch.get('story_units',[])
                        if unit.get('type') in SPEECH_TYPES and ep(unit.get('episode')) in targets
                        for identity in speaker_ids(unit)}
                    value['voice_routes']=[route for route in value['voice_routes']
                        if route.get('entity_id') in scoped_speakers]
            write(outside(args.out),value,fresh=True)
            result={'status':'PENDING_PLANNING_TEMPLATE_ONLY','output':args.out}
        elif args.command == 'verify': result = verify_export(args.project, args.out)
        elif args.command == 'verify-delivery': result = verify_delivery(args.project, args.state, args.out)
        elif args.command == 'status': result = batch_status(args.project, args.state)
        elif args.command == 'render-diff': result = render_diff(args.project, args.against)
        elif args.command == 'migrate-signatures': result = migrate_signatures(args.project, args.ledger, args.out)
        elif args.command == 'annotate':
            if args.targets and args.yes:
                raise ValueError('--targets is read-only; do not use --yes')
            result = annotation_targets(args.project) if args.targets else apply_annotations(args.project, args.patch, write_changes=args.yes)
        elif args.command == 'boundary-bind': result = boundary_bind(args.project, args.backup, write_changes=args.yes)
        elif args.command == 'upgrade-task': result = upgrade_task(args.project, args.to, write_changes=args.yes)
        elif args.command == 'asset-rebind': result = asset_rebind.rebind(sys.modules[__name__],args.project,args.assets,args.mapping,args.out,args.yes)
        elif args.command == 'asset-add':
            if args.report and outside(args.report).exists():
                raise ValueError('Report must be a fresh independent file')
            result = add_asset(args.project, args.kind, args.entity_id, args.state_id, args.name,
                               args.file, args.version, usage=args.usage, binds=args.bind,
                               reviewer=args.reviewer, basis=args.basis, write_changes=args.yes)
        elif args.command == 'media-review-template': result = media_review_template(args.project, args.out)
        elif args.command == 'rules-search': result = rules_search(args.query, args.limit)
        elif args.command == 'shot-options': result = {'status': 'CURRENT_SHOT_OPTIONS', 'options': shot_design.options(args.domain)}
        elif args.command == 'bump-version': result = bump_version(args.to, args.yes)
        else: result = record_delivery(args.project, args.state, args.out, report_path=args.report)
        if getattr(args, 'report', None):
            path = outside(args.report)
            if path.exists(): raise ValueError('Report must be a fresh independent file')
            write(path, result, fresh=True)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result.get('errors') or result.get('status') in ('BLOCKED', 'SPEECH_OUTPUT_CHOICE_REQUIRED') else 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        detail = {'code': 'COMMAND_FAILED', 'message': str(exc)}
        if isinstance(exc, VisualReferenceError):
            detail.update(detail_code=exc.code, where=exc.where, name=exc.name)
            if exc.code == 'VISUAL_NAME_WITHOUT_CURRENT_DEFINITION':
                detail['hint'] = '此词可能是称谓或姓名；明确当前镜真实实体码或必要依赖，不要仅据裸词新增人物或自动放到画外。'
            if hasattr(exc, 'recovery'):
                detail.update(hint=exc.recovery['hint'], recovery=exc.recovery)
        print(json.dumps({'status': 'BLOCKED', 'errors': [detail], 'quality_verified_by_tool': False}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    sys.exit(main())
