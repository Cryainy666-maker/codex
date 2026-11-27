"""Explicit display adoption; never migrate authored facts or canonical state."""
from decimal import Decimal, ROUND_HALF_UP


def seconds_text(value):
    """Round cumulative time for display; never accumulate rounded shot lengths."""
    value = Decimal(str(value))
    if not value.is_finite():
        raise ValueError('FINITE_SECONDS_REQUIRED')
    rounded = value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return format(rounded, '.2f').rstrip('0').rstrip('.') if rounded else '0'


def seconds_interval(start, end):
    left, right = seconds_text(start), seconds_text(end)
    if Decimal(right) <= Decimal(left):
        raise ValueError('TIME_PRECISION_COLLAPSES_INTERVAL:请调整无法以0.01秒表示的镜头或声音窗口')
    return left, right


def timing_report(value):
    """Present timing diagnostics after validation, without changing its decisions."""
    if isinstance(value, dict):
        return {key: timing_report(item) for key, item in value.items()}
    if isinstance(value, list):
        return [timing_report(item) for item in value]
    if isinstance(value, float):
        return float(seconds_text(value))
    return value

UNIFIED_OPENING = ('9:16竖屏，写实电影影像，真人实拍质感。'
    '画面中可见的皮肤、衣料和场景实物保留自然可信的材质细节，光影符合场景时段与实际光源；'
    '表演贴合人物处境和当下情绪，动作具有可信的重心、接触与反馈。'
    '构图突出本镜要看清的主体，保持必要的形象、空间与动作连续性，剧情变化按逐镜内容呈现。')


A_STYLE_CONTRACT = 'a-style/1'
NARRATION_CUE_CONTRACT = 'sentence-onset/1'
SEQUENTIAL_CUE_CONTRACT = 'sentence-onset/2'
DISTINCT_SHOT_CONTRACT = 'visible-cut/1'


def distinct_shots(project):
    if not project or 'distinct_shot_contract' not in project:
        return False
    if project['distinct_shot_contract'] != DISTINCT_SHOT_CONTRACT:
        raise ValueError('DISTINCT_SHOT_CONTRACT_INVALID')
    return True


def narration_onsets(project):
    if not project or 'narration_cue_contract' not in project:
        return False
    config = project.get('config', {})
    contract = project['narration_cue_contract']
    modes = ('generated/1', 'dialogue-only/1') if contract == SEQUENTIAL_CUE_CONTRACT else ('generated/1',)
    if (contract not in (NARRATION_CUE_CONTRACT, SEQUENTIAL_CUE_CONTRACT)
            or project.get('speech_presentation_contract') != A_STYLE_CONTRACT
            or not isinstance(config, dict) or config.get('presentation_version') != 3
            or config.get('speech_output', 'generated/1') not in modes):
        raise ValueError('NARRATION_CUE_CONTRACT_INVALID')
    return True


def sequential_cues(project):
    return (project or {}).get('narration_cue_contract') == SEQUENTIAL_CUE_CONTRACT


def segment_narration_clock(project):
    config = (project or {}).get('config', {})
    return (sequential_cues(project) and config.get('timing_profile') == 'fast-narration/2'
            and config.get('speech_output', 'generated/1') == 'generated/1')


def version(project):
    config = project.get('config', {}) if isinstance(project, dict) else None
    if not isinstance(config, dict):
        raise ValueError('PRESENTATION_CONFIG_REQUIRED')
    value = config.get('presentation_version', 1)
    if type(value) is not int or value not in (1, 2, 3):
        raise ValueError('PRESENTATION_VERSION_INVALID')
    if 'speech_presentation_contract' in project:
        if project['speech_presentation_contract'] != A_STYLE_CONTRACT:
            raise ValueError('SPEECH_PRESENTATION_CONTRACT_INVALID')
        if value != 3:
            raise ValueError('A_STYLE_PRESENTATION_REQUIRED')
    narration_onsets(project)
    distinct_shots(project)
    return value


def continuation_display_version(project):
    config = project.get('config', {}) if isinstance(project, dict) else None
    if not isinstance(config, dict):
        raise ValueError('PRESENTATION_CONFIG_REQUIRED')
    value = config.get('continuation_display_version', 1)
    if type(value) is not int or value not in (1, 2):
        raise ValueError('CONTINUATION_DISPLAY_VERSION_INVALID')
    if value == 2 and project.get('workflow_contract_version') != '1.6.7-a':
        raise ValueError('CONTINUATION_DISPLAY_REQUIRES_CURRENT_CONTRACT')
    return value


def validate(project, *, live_action=True):
    value = version(project)
    continuation_display_version(project)
    if value >= 2:
        if project.get('workflow_contract_version') != '1.6.7-a':
            raise ValueError('PRESENTATION_REQUIRES_CURRENT_CONTRACT')
        if live_action:
            config = project['config']
            if config.get('frame') != '9:16':
                raise ValueError('PRESENTATION_FRAME_MISMATCH')
            if config.get('fixed_opening') != UNIFIED_OPENING:
                raise ValueError('PRESENTATION_OPENING_NOT_CURRENT')
    return value


def opening(project):
    validate(project)
    return project['config']['fixed_opening']


def end_state_suffix(project, rendered_end_state):
    return '' if version(project) >= 2 else '；镜末状态：' + rendered_end_state
