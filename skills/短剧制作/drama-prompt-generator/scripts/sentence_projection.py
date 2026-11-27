"""Strict, non-mutating sentence projection for a single generation segment."""
from copy import deepcopy
import re
import prompt_presentation
from joint_speech import speaker_ids, voice_ids
from production_contract import SentenceProjectionError, number, reviewed_ellipses, source_interruption, source_sentence_ranges, valid_speech_window


_A = {'vo', 'dialogue', 'offscreen'}


def has_audio_tag(value):
    return isinstance(value, str) and bool(re.search(r'Audio[0-9]+', value, re.I))


def _narration_bounds(unit, speech, reviewed):
    full = unit.get('text')
    start, end = speech.get('start'), speech.get('end')
    if (not isinstance(full, str) or type(start) is not int or type(end) is not int
            or not 0 <= start < end <= len(full)):
        raise ValueError('invalid source range')
    ranges, _ = source_sentence_ranges(full, collapse_ambiguous=False, reviewed_ellipses=reviewed)
    # CJK sentence endings do not require whitespace before the next sentence.
    if re.search(r'[。！？]', full):
        stops = {b for _, b in ranges}
        stops.update(match.end() for match in re.finditer(r'[。！？]+[”’」』】》）]*', full))
        bounds = [0, *sorted(stops)]
        ranges = list(zip(bounds, bounds[1:]))
    return [(a, b) for a, b in ranges if full[max(start, a):min(end, b)].strip()]


def check_narration_cues(speeches, units, where, decisions=None, *, sequential=False, duration=None,
                         generated_narration=True):
    """Return each narration fragment's sentence identity, also during first-draft authoring."""
    identities = {}
    if not isinstance(speeches, list):
        raise ValueError('invalid speech list')
    previous_end = 0.0
    previous_source = None
    ranks = {uid: index for index, uid in enumerate(units)} if sequential and len(speeches) > 1 else {}
    for index, speech in enumerate(speeches):
        uid = speech.get('unit_id') if isinstance(speech, dict) else None
        if not isinstance(uid, str) or uid not in units:
            raise ValueError('unknown speech unit')
        unit = units[uid]
        if sequential:
            start, end = speech.get('window_start'), speech.get('window_end')
            if not valid_speech_window(start, end, duration, previous_end):
                raise SentenceProjectionError('SPEECH_WINDOW_INVALID', where,
                    f'{uid}@{speech.get("start")}: 每段原声须有镜内起止时刻，依次说完。')
            previous_end = end
        narration = isinstance(unit, dict) and unit.get('type') in ('vo', 'os')
        if not narration and not (sequential and isinstance(unit, dict) and unit.get('type') in ('dialogue', 'offscreen')):
            continue
        if narration and generated_narration and len(voice_ids(speech)) > 1:
            raise SentenceProjectionError('NARRATION_MULTIPLE_VOICE_TAGS', where,
                f'{uid}: 当前旁白栏只能挂一个音色，请核联合声主的原声设计。')
        direction = speech.get('performance')
        if (generated_narration or not narration) and has_audio_tag(direction):
            code = 'NARRATION_VOICE_TAG_IN_DIRECTION' if narration else 'SPEECH_VOICE_TAG_IN_DIRECTION'
            raise SentenceProjectionError(code, where,
                f'{uid}: 说法里重复指定音色，请保留原词及绑定，仅写演绎。')
        ranges = _narration_bounds(unit, speech, (decisions or {}).get(uid))
        if len(ranges) != 1:
            if sequential:
                raise SentenceProjectionError('SPEECH_SEPARATE_SENTENCE_WINDOWS_REQUIRED', where,
                    f'{uid}@{speech["start"]}: 同镜的每个源句须单独标出起声和收声时间。')
            raise SentenceProjectionError('NARRATION_SENTENCE_CUT_REQUIRED', where,
                f'{uid}@{speech["start"]}: 请在下一句起声处对齐画面切点，保留前句尾音。')
        identities[index] = (uid, *ranges[0])
        if ranks:
            position = (ranks[uid], speech['start'])
            if previous_source is not None and position < previous_source:
                raise SentenceProjectionError('SPEECH_SENTENCE_SOURCE_ORDER', where,
                    f'{uid}@{speech["start"]}: 本镜声片须按采用台本原字顺序放置。')
            previous_source = (ranks[uid], speech['end'])
    if not sequential and len(set(identities.values())) > 1:
        old = next(iter(identities.values()))
        index, new = next((i, key) for i, key in identities.items() if key != old)
        when = speeches[index].get('window_start')
        at = f'，新句在本镜第{prompt_presentation.seconds_text(when)}秒起声' if number(when) else ''
        raise SentenceProjectionError('NARRATION_SENTENCE_CUT_REQUIRED', where,
            f'{old[0]}[{old[1]}:{old[2]}] → {new[0]}[{new[1]}:{new[2]}]{at}。'
            '请按原声窗对齐邻镜切点，保留前句尾音和总时长。')
    return identities


_ENDING_TEXT = {'complete': '在本镜自然收尾', 'interrupted': '话音被打断，截住气尾',
                'trails_off': '说话者自行停住，收住气尾'}


def _ending_text(pieces, kind, *, interruption=None, where=None):
    selected = []
    for piece in pieces:
        speech = piece['speech']
        if 'sentence_ending' in speech:
            value = speech['sentence_ending']
            if kind not in ('dialogue', 'offscreen') or not isinstance(value, str) or value not in _ENDING_TEXT:
                raise ValueError('SPEECH_ENDING_DECISION_INVALID')
            selected.append(value)
    if len(set(selected)) > 1:
        raise ValueError('SPEECH_ENDING_DECISION_CONFLICT')
    if interruption:
        if selected and selected[0] != 'interrupted':
            raise SentenceProjectionError('SPEECH_SOURCE_INTERRUPTION_CONFLICT', where,
                f'采用原稿 {interruption["id"]} 明确交代被对方打断，应写 interrupted。')
        return _ENDING_TEXT['interrupted']
    return _ENDING_TEXT[selected[0]] if selected else None


def project_segment(batch, seg, *, project=None):
    units = {u['id']: u for u in batch.get('story_units', []) if isinstance(u, dict) and isinstance(u.get('id'), str)}
    segments = batch.get('segments', [])
    matches = [i for i, item in enumerate(segments) if item is seg]
    if not matches:
        matches = [i for i, item in enumerate(segments) if item == seg]
    if len(matches) != 1:
        raise ValueError('segment must identify exactly one batch segment')
    selected = matches[0]
    shots = seg.get('shots')
    if not isinstance(shots, list):
        raise ValueError('invalid shots')
    starts, elapsed = [], 0.0
    for shot in shots:
        duration = shot.get('duration') if isinstance(shot, dict) else None
        if not number(duration) or duration <= 0 or not isinstance(shot.get('speech'), list):
            raise ValueError('invalid shot')
        starts.append(elapsed)
        elapsed += duration

    decisions = reviewed_ellipses(project or {}, seg, units)
    single_onset = prompt_presentation.narration_onsets(project)
    sequential = prompt_presentation.sequential_cues(project)
    generated_narration = (project or {}).get('config', {}).get('speech_output') != 'dialogue-only/1'
    records, coverage, by_shot = {}, {}, [[] for _ in shots]
    for i, shot in enumerate(shots):
        previous = -1.0
        where = f'{seg.get("id", "")}/shot{i+1:02d}'
        cue_keys = check_narration_cues(shot['speech'], units, where, decisions, sequential=sequential,
            duration=shot['duration'], generated_narration=generated_narration) if single_onset else {}
        for index, sp in enumerate(shot['speech']):
            if not isinstance(sp, dict) or sp.get('unit_id') not in units:
                raise ValueError('unknown speech unit')
            unit = units[sp['unit_id']]
            kind = unit.get('type')
            if kind == 'os' and not single_onset:
                full = unit.get('text', '')
                by_shot[i].append({'unit_id': sp['unit_id'], 'speech': deepcopy(sp),
                    'text': full[sp['start']:sp['end']], 'first': True,
                    'sentence_start': sp['start'], 'sentence_end': sp['end'],
                    'performance': [sp['performance']] if sp.get('performance') else [],
                    'voice_window_start': sp.get('window_start'), 'voice_window_end': sp.get('window_end')})
                continue
            if kind not in _A and kind != 'os':
                raise ValueError('unknown speech type')
            if not isinstance(sp.get('performance'), str) or not sp['performance'].strip():
                raise ValueError('missing speech performance')
            full = unit.get('text')
            a, b = sp.get('start'), sp.get('end')
            if not isinstance(full, str) or type(a) is not int or type(b) is not int or not 0 <= a < b <= len(full):
                raise ValueError('invalid source range')
            wa, wb = sp.get('window_start'), sp.get('window_end')
            if not valid_speech_window(wa, wb, shot['duration'], previous, epsilon=1e-7):
                raise ValueError('invalid or overlapping speech windows')
            previous = wb
            speakers, voices = speaker_ids(unit), voice_ids(sp)
            if not speakers or not voices or len(speakers) != len(voices) or not all(isinstance(x, str) and x for x in speakers + voices):
                raise ValueError('invalid speech identity')
            reviewed = decisions.get(sp['unit_id'], {})
            if index in cue_keys:
                _, x, y = cue_keys[index]
            else:
                ranges, _ = source_sentence_ranges(full, collapse_ambiguous=False, reviewed_ellipses=reviewed)
                overlapping = [(x, y) for x, y in ranges if full[max(a, x):min(b, y)].strip()]
                if len(overlapping) != 1:
                    raise ValueError('one speech window must belong to exactly one sentence')
                x, y = overlapping[0]
            local_reviews = {offset - x: decision for offset, decision in reviewed.items() if x < offset <= y}
            if source_sentence_ranges(full[x:y], reviewed_ellipses=local_reviews)[1]:
                raise ValueError('ambiguous sentence boundary')
            key = (sp['unit_id'], x, y)
            piece = {'shot': i, 'speech': sp, 'start': a, 'end': b,
                'window_start': starts[i] + wa, 'window_end': starts[i] + wb,
                'speakers': speakers, 'voices': voices}
            records.setdefault(key, []).append(piece)
            coverage.setdefault(sp['unit_id'], []).append(piece)

    rows = []
    for (uid, x, y), pieces in records.items():
        unit, full = units[uid], units[uid]['text']
        identity = (pieces[0]['speakers'], pieces[0]['voices'])
        cursor = x
        for piece in coverage[uid]:
            a, b = max(x, piece['start']), min(y, piece['end'])
            if a >= b:
                continue
            if a != cursor:
                raise ValueError('missing, duplicate or reordered source')
            cursor = b
        for piece in pieces:
            if (piece['speakers'], piece['voices']) != identity:
                raise ValueError('inconsistent voice identity')
        if cursor != y:
            raise ValueError('incomplete sentence')
        # Only inspect the same sentence in other segments; unrelated episodes are irrelevant.
        for j, other in enumerate(segments):
            if j == selected or not isinstance(other, dict):
                continue
            for shot in other.get('shots', []):
                if not isinstance(shot, dict) or not isinstance(shot.get('speech'), list):
                    continue
                for sp in shot['speech']:
                    if not isinstance(sp, dict) or sp.get('unit_id') != uid:
                        continue
                    a, b = sp.get('start'), sp.get('end')
                    if type(a) is int and type(b) is int and a < y and b > x and full[max(a, x):min(b, y)].strip():
                        raise ValueError('sentence crosses generation segments')
        first, last = pieces[0]['shot'], pieces[-1]['shot']
        interruption = source_interruption(uid, units) if y == len(full) else None
        end_text = _ending_text(pieces, unit['type'], interruption=interruption,
                                where=f'{seg["id"]}/shot{last+1:02d}')
        row = {'unit_id': uid, 'type': unit['type'], 'text': full[x:y], 'start': x, 'end': y,
            'speaker_ids': list(identity[0]), 'voice_ids': list(identity[1]),
            'window_start': pieces[0]['window_start'], 'window_end': pieces[-1]['window_end'],
            'first_shot': first, 'last_shot': last,
            'mappings': [{'shot': p['shot'], 'speech': deepcopy(p['speech'])} for p in pieces]}
        rows.append(row)
        for i in range(first, last + 1):
            current = [p for p in pieces if p['shot'] == i]
            ref = current[0] if current else next(p for p in reversed(pieces) if p['shot'] < i)
            by_shot[i].append({'unit_id': uid, 'speech': deepcopy(ref['speech']),
                'text': row['text'] if i == first else None, 'first': i == first,
                'sentence_start': x, 'sentence_end': y,
                'performance': [p['speech']['performance'] for p in current] if current else [ref['speech']['performance']],
                'voice_window_start': current[0]['speech']['window_start'] if current else None,
                'voice_window_end': current[-1]['speech']['window_end'] if current else None,
                '_order': current[0]['speech']['window_start'] if current else 0})
            if end_text and i == last:
                by_shot[i][-1]['sentence_ending_text'] = end_text
    rows.sort(key=lambda row: row['window_start'])
    if sequential:
        ranks = {uid: index for index, uid in enumerate(units)}
        for old, new in zip(rows, rows[1:]):
            where = f'{seg["id"]}/shot{new["first_shot"]+1:02d}'
            detail = (f'{old["unit_id"]}[{old["start"]}:{old["end"]}] → '
                      f'{new["unit_id"]}[{new["start"]}:{new["end"]}]')
            if old['window_end'] > new['window_start'] + 1e-7:
                raise SentenceProjectionError('SPEECH_SENTENCE_WINDOWS_OVERLAP', where,
                    detail + '：前句尚未收声，后句已经起声。')
            if (ranks[old['unit_id']], old['start']) > (ranks[new['unit_id']], new['start']):
                raise SentenceProjectionError('SPEECH_SENTENCE_SOURCE_ORDER', where,
                    detail + '：起声顺序与采用台本不符。')
    for index, events in enumerate(by_shot, 1):
        if single_onset and not sequential and sum(units[e['unit_id']]['type'] in ('vo', 'os') for e in events) > 1:
            # Include inherited narration in silent gaps between two fragments.
            raise SentenceProjectionError('NARRATION_SENTENCE_CUT_REQUIRED', f'{seg["id"]}/shot{index:02d}')
        events.sort(key=lambda event: event.get('_order', event['voice_window_start'] if number(event['voice_window_start']) else float('inf')))
        for event in events:
            event.pop('_order', None)
    return {'rows': rows, 'by_shot': by_shot}
