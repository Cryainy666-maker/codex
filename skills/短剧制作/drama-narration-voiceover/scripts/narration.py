"""Prepare, resume and export project-bound narration. Only generate calls Breeze."""
import argparse
import csv
import difflib
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from contextlib import contextmanager, ExitStack
from collections import Counter


NATURAL_DIRECTION = '自然、连贯地说。'
AUDIO_TAGS = {
    'en': frozenset((
        '(laughs)', '(chuckles)', '(giggles)', '(crying)', '(sobs)', '(whimpers)', '(groans)', '(moans)',
        '(sighs)', '(gasps)', '(inhales)', '(exhales)', '(breathing heavily)',
        '(whispers)', '(shouts)', '(screams)', '(singing)', '(humming)', '(stutters)', '(pause)',
        '(clears throat)', '(coughs)', '(sniffs)', '(smacks lips)', '(clicks tongue)',
        '(yawns)', '(sneezes)', '(hiccups)', '(burps)', '(gulps)', '(gags)', '(grunts)', '(scoffs)', '(snorts)',
    )),
    'es': frozenset((
        '[risas]', '[risita]', '[risita nerviosa]', '[llorando]', '[solloza]', '[lloriquea]', '[quejidos]', '[gime]',
        '[suspirando]', '[jadea]', '[inspira]', '[exhala]', '[respiración agitada]',
        '[susurra]', '[gritos]', '[grita]', '[cantando]', '[tararea]', '[tartamudea]', '[pausa]',
        '[carraspeo]', '[tos]', '[sorbe por la nariz]', '[chasquido de labios]', '[chasquido de lengua]',
        '[bosteza]', '[estornuda]', '[hipo]', '[eructa]', '[traga saliva]', '[arcada]', '[gruñe]', '[bufa]', '[resopla]',
    )),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def encode(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n'


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':')).encode()).hexdigest()


def sha(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as source:
        for part in iter(lambda:source.read(1024*1024), b''):
            digest.update(part)
    return digest.hexdigest()


def write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        try:
            out.write(text.encode('utf-8'))
            out.flush()
            os.fsync(out.fileno())
        except BaseException:
            out.close()
            Path(out.name).unlink(missing_ok=True)
            raise
    try:
        os.replace(out.name, path)
    finally:
        Path(out.name).unlink(missing_ok=True)


@contextmanager
def locked(work):
    work = Path(work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    with (work / '.narration.lock').open('a+b') as stream:
        stream.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            path = work / 'narration.json'
            state = read(path) if path.exists() else {'protocol':'narration-work/1','rows':[], 'entries':{}}
            require(state.get('protocol') == 'narration-work/1', 'WORK_SCHEMA_UNKNOWN')
            before = fingerprint(state)
            yield state
            if fingerprint(state) != before:
                write(path, encode(state))
        finally:
            if os.name == 'nt':
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)


def audio(path):
    path = Path(path).resolve()
    with wave.open(str(path), 'rb') as wav:
        count, rate = wav.getnframes(), wav.getframerate()
        stride = wav.getnchannels() * wav.getsampwidth()
        require(count > 0 and rate > 0 and stride > 0, 'EMPTY_WAV')
        remaining = count
        while remaining:
            size = min(remaining, 65536)
            require(len(wav.readframes(size)) == size * stride, 'TRUNCATED_WAV')
            remaining -= size
    return {'wav':str(path), 'wav_sha256':sha(path), 'duration':count / rate}


def audio_ok(info):
    try:
        return audio(info['wav']) == {k:info[k] for k in ('wav','wav_sha256','duration')}
    except (OSError, ValueError, EOFError, wave.Error, KeyError):
        return False


def text_value(value):
    return isinstance(value, str) and bool(value.strip())


def line_ids(state, group, rows):
    # Match within one source unit only. Inserted or lengthened text does not move
    # unchanged recordings onto a different unit or collapse repeated sentences.
    history = state.setdefault('locations', {})
    previous = history.get(group, [])
    ids = [None] * len(rows)
    old_texts, new_texts = ([r['text'] for r in source] for source in (previous, rows))
    old_counts, new_counts = Counter(old_texts), Counter(new_texts)
    matcher = difflib.SequenceMatcher(None, old_texts, new_texts, autojunk=False)
    for tag, a, b, c, d in matcher.get_opcodes():
        if tag == 'equal' or tag == 'replace' and b-a == d-c:
            for offset in range(d-c):
                old, new = previous[a+offset], rows[c+offset]
                repeated = max(old_counts[new['text']],new_counts[new['text']]) > 1
                if (repeated and old_counts[new['text']] != new_counts[new['text']]
                        and (old.get('source_range') != new['source_range'] or old['text'] != new['text'])):
                    continue
                ids[c+offset] = old['id']
    taken = set(state['entries'])
    serial = 0
    for index, key in enumerate(ids):
        if key is not None:
            continue
        while True:
            serial += 1
            key = 'E' + rows[index]['episode'] + '-' + fingerprint(group)[:12] + '-' + str(serial)
            if key not in taken:
                break
        ids[index] = key
        taken.add(key)
    history[group] = [{'id':k,'text':r['text'],'source_range':r['source_range']} for k,r in zip(ids,rows)]
    return ids


def voice_direction(value):
    if isinstance(value, str):
        return {'instruction': value}
    require(isinstance(value, dict) and set(value) <= {'instruction', 'tags'}, 'INVALID_DIRECTION')
    if 'instruction' in value:
        require(isinstance(value['instruction'], str), 'INVALID_DIRECTION')
    if 'tags' in value:
        require(isinstance(value['tags'], list), 'INVALID_AUDIO_TAGS')
    return value


def tts_text(row):
    return row.get('tts_text', row['text'])


def apply_audio_tags(rows, overrides):
    targets, insertions = {}, {}
    for row in rows:
        targets.setdefault(row['unit_id'], []).append(row)
        targets[row['id']] = [row]
    for key, reading in overrides.items():
        if key not in targets:
            continue
        candidates = targets[key]
        for entry in reading.get('tags', []):
            require(isinstance(entry, dict) and set(entry) in ({'before', 'tag'}, {'after', 'tag'})
                    and isinstance(entry['tag'], str), 'INVALID_AUDIO_TAG:'+key)
            before = 'before' in entry
            anchor, tag = entry['before' if before else 'after'], entry['tag']
            require(text_value(anchor), 'AUDIO_TAG_ANCHOR_REQUIRED:'+key)
            prefix = r'(?<!\w)' if anchor[0].isalnum() else ''
            suffix = r'(?!\w)' if anchor[-1].isalnum() else ''
            pattern = prefix + re.escape(anchor) + suffix
            matching = [(r, match.start() if before else match.end()) for r in candidates
                        for match in re.finditer(pattern, r['text'])]
            require(len(matching) == 1, 'AUDIO_TAG_POSITION_NOT_UNIQUE:'+key)
            row, offset = matching[0]
            text = row['text']
            require(tag in AUDIO_TAGS.get(row['language'].split('-')[0].lower(), ()),
                    'AUDIO_TAG_LANGUAGE_OR_VALUE_INVALID:'+key)
            require(offset in (0, len(text)) or text[offset].isspace()
                    or text[offset-1].isspace() or text[offset-1] in '.,!?;:…—，。！？；：',
                    'AUDIO_TAG_MUST_BE_BETWEEN_WORDS:'+key)
            insertions.setdefault(row['id'], []).append((offset, tag))
    for row in rows:
        marks = insertions.get(row['id'])
        if not marks:
            continue
        parts, start = [], 0
        require(len(marks) == len(set(marks)), 'DUPLICATE_AUDIO_TAG:'+row['id'])
        for offset, tag in sorted(marks, key=lambda mark: mark[0]):
            parts.extend((row['text'][start:offset], tag))
            start = offset
        parts.append(row['text'][start:])
        row['tts_text'] = ' '.join(p.strip() for p in parts if p.strip())


def apply_delivery(row, state, direction):
    legacy = row['signature']
    tagged = 'tts_text' in row
    recorded = not tagged and any(t['signature'] == legacy and t['state'] in ('complete', 'pending')
                                  for t in state['entries'].get(row['id'], ()))
    if not recorded and (tagged or direction != row['direction']):
        row.update(direction=direction, signature=fingerprint([legacy, direction, tts_text(row)]))
    row.pop('explicit_direction', None)
    return row


def continuous_rows(rows, state):
    result, block = [], []
    numbered = Counter()
    # Keep legacy rows readable. One unmapped beat can affect numbering throughout that episode.
    incomplete = {row['episode'] for row in rows if not row.get('segment')
                  or type(row.get('break_before')) is not bool}

    def flush():
        if not block:
            return
        first = block[0]
        key = first['episode'], first['segment']
        numbered[key] += 1
        sources = [{k:line[k] for k in ('id','unit_id','source_pointer','source_range','type','text')} for line in block]
        key_id = 'T-' + first['id']
        estimates = [line['estimated_seconds'] for line in block]
        directions = {}
        for i,line in enumerate(block,1):
            directions.setdefault(line['direction'],[]).append(str(i))
        direction = next(iter(directions))
        if len(directions)>1:
            # Reproduce the old request only when it matches a completed or unsettled take.
            direction = '\n'.join(f'第{"、".join(positions)}句：{text}' for text,positions in directions.items())
        explicit = next((line['direction'] for line in block if line.get('explicit_direction')), None)
        whole_direction = explicit.strip() if explicit is not None else (
            direction.strip() if len(directions) == 1 and direction != NATURAL_DIRECTION else '')
        combined = dict(first,id=key_id,number=numbered[key],sources=sources,direction=direction,
            text=' '.join(line['text'].strip() for line in block),
            estimated_seconds=round(sum(estimates),3) if all(type(v) in (int,float) for v in estimates) else None,
            signature=fingerprint([first['segment'],[line['signature'] for line in block]]))
        if any('tts_text' in line for line in block):
            combined['tts_text'] = ' '.join(tts_text(line).strip() for line in block)
        state['entries'].setdefault(key_id,[])
        result.append(apply_delivery(combined, state, whole_direction))
        block.clear()

    for line in rows:
        if line['episode'] in incomplete:
            flush()
            direction = line['direction']
            result.append(apply_delivery(line, state, '' if direction == NATURAL_DIRECTION else direction.strip()))
            continue
        if block and (line['break_before'] or any(line[k]!=block[-1][k]
                          for k in ('episode','segment','speaker_ids','language')) or len(line['speaker_ids'])!=1):
            flush()
        block.append(line)
    flush()
    return result


def verified_json(path, digest):
    payload = Path(path).read_bytes()
    require(hashlib.sha256(payload).hexdigest() == digest, 'SERIES_FILE_CHANGED:'+str(path))
    return json.loads(payload.decode('utf-8-sig'))


def series_scope(binding, work):
    scope = verified_json(binding['scope'], binding['digest'])
    require(scope.get('protocol') == 'series-narration-scope/1'
            and Path(scope['work']).resolve() == Path(work).resolve(), 'SERIES_WORK_MISMATCH')
    controller = read(scope['controller_state_path'])
    series = controller.get('series_narration', {})
    require(controller.get('project_id') == scope['project_id']
            and controller.get('paused') is False
            and series.get('authorization', {}).get('scope_sha256') == binding['digest']
            and controller.get('workflow_intake', {}).get('sha256') == scope['intake_sha256'],
            'SERIES_AUTHORIZATION_CHANGED_OR_PAUSED')
    require(scope['sources'] and all(sha(item['path']) == item['sha256'] for item in scope['sources']),
            'SERIES_SOURCE_CHANGED')
    if 'script_layout' in scope:
        layout = scope['script_layout']
        path = Path(layout['path'])
        require((sha(path) if path.exists() else None) == layout['sha256'], 'SERIES_SCRIPT_LAYOUT_CHANGED')
    prompt = read(scope['prompt_project_path'])
    source_roles = ('script','names','decision','novel','novel_map','workflow_intake',
                    'extraction_handoff','adaptation_handoff','localization_handoff')
    require({k:prompt.get(k) for k in scope['prompt_fields']} == scope['prompt_fields']
            and prompt.get('config', {}).get('speech_output') == scope['speech_output']
            and {k:prompt['sources'][k] for k in source_roles if k in prompt['sources']} == scope['prompt_sources'],
            'SERIES_PROMPT_SOURCE_OR_MODE_CHANGED')
    require(type(scope['budget_millicredits']) is int and scope['budget_millicredits'] >= 0, 'SERIES_BUDGET_REQUIRED')
    require(sha(binding['handoff']) == scope['handoff_sha256']
            and sha(binding['voices']) == scope['voices_sha256'], 'SERIES_INPUT_CHANGED')
    return scope, series


def authorize(state, args, row=None, *, inspect=False):
    binding = state.get('series_binding')
    claim_path = getattr(args, 'claim', None)
    if not binding:
        require(not claim_path, 'SERIES_PREPARE_REQUIRED')
        return None
    scope, series = series_scope(binding, args.work)
    if inspect and not claim_path:
        return None
    require(claim_path, 'SERIES_EPISODE_CLAIM_REQUIRED')
    claim = read(claim_path)
    ep = claim['episode']
    require(claim.get('protocol') == 'series-narration-claim/1' and ep in scope['episodes']
            and claim.get('project_id') == scope['project_id']
            and claim.get('snapshot_id') == scope['snapshot_id']
            and claim.get('authorized') is True and text_value(claim.get('owner'))
            and text_value(claim.get('claim_id')) and claim.get('claim_id') == getattr(args,'claim_id',None)
            and claim.get('scope_sha256') == binding['digest']
            and Path(claim_path).resolve() == Path(scope['claims'][ep]).resolve()
            and series.get('claims', {}).get(ep) == claim, 'SERIES_CLAIM_STALE_OR_UNAUTHORIZED')
    require(row is None or row['episode'] == ep, 'SERIES_EPISODE_MISMATCH')
    return claim


def prepare(work, handoff, settings=None, source_paths=(), scope_path=None):
    binding = None
    if scope_path:
        require(len(source_paths) == 2, 'SERIES_HANDOFF_AND_VOICES_REQUIRED')
        binding = dict(scope=str(Path(scope_path).resolve()), digest=sha(scope_path),
                       handoff=str(Path(source_paths[0]).resolve()), voices=str(Path(source_paths[1]).resolve()))
        scope, _ = series_scope(binding, work)
        handoff = verified_json(binding['handoff'], scope['handoff_sha256'])
        settings = verified_json(binding['voices'], scope['voices_sha256'])
        require(scope['project_id'] == handoff['project_id'] and text_value(scope['snapshot_id']),
                'SERIES_PROJECT_OR_SNAPSHOT_MISMATCH')
        require(isinstance(scope['episodes'], list) and len(set(scope['episodes'])) == len(scope['episodes'])
                and set(scope['claims']) == set(scope['episodes']), 'SERIES_EPISODES_MISMATCH')
    project = handoff.get('project_id')
    require(text_value(project), 'HANDOFF_PROJECT_REQUIRED')
    plan = handoff.get('post_narration')
    require(isinstance(plan,dict) and handoff.get('status') in (None,'NO_NARRATION','NARRATION_HANDOFF_READY'),
            'EXTERNAL_NARRATION_HANDOFF_REQUIRED')
    for key in ('script_sha256','input_sha256'):
        require(re.fullmatch('[0-9a-f]{64}', str(plan.get(key))) is not None, 'SOURCE_DIGEST_REQUIRED:' + key)
    require(handoff.get('input_sha256',plan['input_sha256']) == plan['input_sha256'], 'SOURCE_DIGEST_MISMATCH')
    tones = {d['unit_id']:d for d in handoff.get('source_voice_directions',[])}
    groups = {}
    rows = []
    require(isinstance(plan.get('sentences'),list), 'SENTENCES_REQUIRED')
    for raw in plan['sentences']:
        require(raw.get('type') in ('vo','os'), 'NON_NARRATION_ROW')
        row = {k:raw.get(k) for k in ('episode','unit_id','source_range','source_pointer','type',
                                      'speaker_ids','language','text','estimated_seconds')}
        if raw.get('segment') is not None:
            segment = raw['segment']
            require(isinstance(segment,str) and re.fullmatch('[A-Z]+',segment) is not None,'INVALID_SEGMENT')
            row['segment'] = segment
        if 'break_before' in raw:
            require(type(raw['break_before']) is bool,'INVALID_DIALOGUE_BOUNDARY')
            row['break_before'] = raw['break_before']
        span = row['source_range']
        require(text_value(row['unit_id']) and text_value(row['text']) and re.fullmatch(r'[0-9]+', str(row['episode']))
                and isinstance(span,list) and len(span)==2 and all(type(x) is int for x in span)
                and 0 <= span[0] < span[1] and span[1]-span[0]==len(row['text']), 'INVALID_SOURCE_POSITION')
        require(isinstance(row['speaker_ids'],list) and all(text_value(v) for v in row['speaker_ids']), 'INVALID_SPEAKERS')
        require(re.fullmatch(r'[A-Za-z]{2}(?:-[a-zA-Z0-9]{2,8})*', str(row['language'])), 'INVALID_LANGUAGE')
        row['episode']=str(row['episode']).zfill(2)
        if binding:
            require(row['episode'] in scope['episodes'] and row.get('segment')
                    and type(row.get('break_before')) is bool and len(row['speaker_ids']) == 1
                    and text_value(row['source_pointer']), 'SERIES_NARRATION_POSITION_INCOMPLETE')
        group = encode([row['episode'],row['unit_id'],row['source_pointer']]).strip()
        prior = groups.setdefault(group, [])
        require(not prior or prior[-1]['source_range'][1] <= span[0], 'DUPLICATE_OR_UNORDERED_SOURCE_SPAN')
        prior.append(row)
        rows.append(row)
    with locked(work) as state:
        old = state.get('series_binding')
        require(not old or binding, 'SERIES_SCOPE_REQUIRED_OR_CHANGED')
        require(not binding or old or not state.get('project_id'), 'SERIES_REQUIRES_OWN_WORK_DIRECTORY')
        if old and binding != old:
            previous_controller = state.get('series_controller_path')
            require(str(Path(scope['controller_state_path']).resolve()) == previous_controller, 'SERIES_CONTROLLER_CHANGED')
        if binding:
            series_scope(binding, work)
            state.setdefault('series_receipts', {})
            state['series_binding'] = binding
            state['series_controller_path'] = str(Path(scope['controller_state_path']).resolve())
            state['series_budget_millicredits'] = scope['budget_millicredits']
            state['source_paths'] = sorted(set(state.get('source_paths', [])) | {
                binding['scope'], state['series_controller_path'], str(Path(scope['prompt_project_path']).resolve()),
                *(str(Path(p).resolve()) for p in scope['claims'].values()),
                *(str(Path(item['path']).resolve()) for item in scope['sources'])})
        require(state.get('project_id',project)==project, 'WORK_PROJECT_MISMATCH')
        if settings is None:
            settings=state.get('voice_settings',{'project_id':project})
        require(settings.get('project_id')==project, 'VOICE_PROJECT_MISMATCH')
        voices,overrides=settings.get('voices',{}),settings.get('directions',{})
        require(isinstance(voices,dict) and isinstance(overrides,dict) and isinstance(settings.get('tools',{}),dict),
                'VOICE_SETTINGS_INVALID')
        overrides = {key: voice_direction(value) for key, value in overrides.items()}
        for group, group_rows in groups.items():
            for row, key in zip(group_rows,line_ids(state,group,group_rows)):
                speakers = row['speaker_ids']
                voice = voices.get(speakers[0]) if len(speakers)==1 else None
                if binding:
                    voice = voice.get(row['language']) if isinstance(voice,dict) else None
                voice_id = voice.get('voice_id') if isinstance(voice,dict) else voice
                if voice_id=='':
                    voice_id=None
                require(voice_id is None or text_value(voice_id), 'INVALID_VOICE_ID')
                tone = tones.get(row['unit_id'],{})
                reading = {**overrides.get(row['unit_id'], {}), **overrides.get(key, {})}
                direction = reading.get('instruction', tone.get('tone_zh') or tone.get('tone_'+row['language'])
                                        or NATURAL_DIRECTION)
                require(isinstance(direction, str), 'INVALID_DIRECTION')
                row.update(id=key, voice_id=voice_id, direction=direction,
                           explicit_direction='instruction' in reading,
                           model=settings.get('model','breeze-tts-2-multilingual'),speed=settings.get('speed',1))
                require(text_value(row['model']), 'INVALID_MODEL')
                require(type(row['speed']) in (float,int) and 0.5<=row['speed']<=2, 'INVALID_SPEED')
                # Both the source reading and the actual generation settings are material.
                row['signature'] = fingerprint([row[k] for k in ('id','type','speaker_ids','text','voice_id',
                    'language','direction','model','speed')] + [tone])
                state['entries'].setdefault(key,[])
        apply_audio_tags(rows, overrides)
        grouped = continuous_rows(rows,state)
        if binding != old and old:
            for ep in list(state['series_receipts']):
                previous = [r for r in state['rows'] if r['episode']==ep]
                revised = [r for r in grouped if r['episode']==ep]
                if previous != revised or ep not in scope['episodes']:
                    state['series_receipts'].pop(ep)
        state.update(project_id=project, rows=grouped, script_sha256=plan['script_sha256'],
                     input_sha256=plan['input_sha256'], tools=settings.get('tools',{}), voice_settings=settings)
        state['source_paths']=sorted(set(state.get('source_paths',[])) | {str(Path(p).resolve()) for p in source_paths})
        return table(state)


def selected(state, key):
    return next((r for r in state['rows'] if r['id']==key), None)


def current(state, row):
    attempts = state['entries'][row['id']]
    return next((a for a in reversed(attempts) if a['signature']==row['signature'] and a['state']=='complete'),None)


def pending(state,key):
    return next((r for r in reversed(state['entries'].get(key,[])) if r['state']=='pending'),None)


MAX_DIRECTION_CHARACTERS = 1000


def tts_preflight(state,row):
    if not row.get('sources'):
        return 'ADOPTED_SEGMENTS_AND_DIALOGUE_BOUNDARIES_REQUIRED'
    limit=state.get('voice_settings',{}).get('max_text_characters',1000)
    require(type(limit) is int and limit>0,'INVALID_TTS_CHARACTER_LIMIT')
    if len(tts_text(row))>limit:
        return 'WHOLE_NARRATION_TOO_LONG'
    if len(row['direction'])>MAX_DIRECTION_CHARACTERS:
        return 'NARRATION_DIRECTIONS_TOO_LONG'
    return None


def line(state,row):
    take = current(state,row)
    valid = bool(take and audio_ok(take) and Path(take['receipt']).is_file()
                 and sha(take['receipt']) == take['receipt_sha256'])
    waiting = pending(state,row['id'])
    compact = take.get('compact') if valid else None
    compact_ok = bool(compact and audio_ok(compact))
    active = (compact if compact_ok and take.get('adopted')=='compact' else take) if valid else {}
    status = ('check_history' if waiting else 'missing_voice' if not row['voice_id'] else
              'reuse' if valid else 'invalid_recording' if take else 'to_record')
    result = dict(row, status=status, revision=take['revision'] if valid else None,
        wav=active.get('wav'), wav_sha256=active.get('wav_sha256'), duration=active.get('duration'),
        original_wav=take['wav'] if valid else None, original_seconds=take['duration'] if valid else None,
        original_sha256=take['wav_sha256'] if valid else None, compact_wav=compact['wav'] if compact_ok else None,
        compact_seconds=compact['duration'] if compact_ok else None, compact_sha256=compact['wav_sha256'] if compact_ok else None,
        adopted='compact' if active is compact and compact_ok else 'original' if valid else None,
        receipt=take['receipt'] if valid else None, pending_revision=waiting['revision'] if waiting else None)
    review = (take.get('reviews',{}).get(result['wav_sha256']) or {}) if valid else {}
    if review:
        from readback import review_key
        if review.get('review_key')!=review_key(state['project_id'],row,result['wav_sha256']):
            review={}
    generation_block=tts_preflight(state,row)
    result.update(generation_ready=generation_block is None,generation_block=generation_block,
                  review_status=review.get('status','needs_listening' if valid else 'audio_unavailable'),
                  issues=review.get('issues',[]))
    if state.get('series_binding'):
        listener = review.get('human', {})
        result['review_key'] = review.get('review_key')
        result['quality_review'] = dict(reviewer=listener.get('reviewer'), verdict=listener.get('quality_verdict'),
            note=listener.get('quality_note'), review_key=review.get('review_key'))
    return result


def table(state, episode=None):
    require('project_id' in state, 'PREPARE_FIRST')
    rows = [line(state, r) for r in state['rows'] if episode is None or r['episode']==episode]
    counts = {}
    for row in rows:
        group = counts.setdefault(row['episode'],{})
        group[row['status']] = group.get(row['status'],0)+1
    return {'protocol':'narration-edit/1','project_id':state['project_id'],
            'script_sha256':state['script_sha256'],'input_sha256':state['input_sha256'],'episodes':counts,
            'pending_characters':sum(len(tts_text(r)) for r in rows if r['status'] in ('to_record','invalid_recording','missing_voice')),
            'rows':rows}


def new_take(state,work,row):
    entries = state['entries'][row['id']]
    rev = len(entries)+1
    base = Path(work).resolve() / ('EP'+row['episode']) / (row['id']+'_v%02d'%rev)
    base.parent.mkdir(parents=True,exist_ok=True)
    take = {'revision':rev, 'signature':row['signature'], 'state':'pending',
            'source':dict(row,script_sha256=state['script_sha256'],input_sha256=state['input_sha256']),
            'destination':str(base.with_suffix('.wav')), 'receipt':str(base.with_suffix('.json'))}
    entries.append(take)
    return take


def finish(take,wav,evidence):
    destination = Path(take['destination'])
    source = Path(wav).resolve()
    source_info = audio(source)
    if source != destination:
        if destination.exists():
            require(sha(destination)==source_info['wav_sha256'], 'EXISTING_VERSION_DIFFERENT')
        else:
            with tempfile.NamedTemporaryFile(dir=destination.parent,delete=False) as out:
                tmp=Path(out.name)
            try:
                shutil.copyfile(source,tmp)
                require(audio(tmp)['wav_sha256']==source_info['wav_sha256'],'WAV_CHANGED')
                os.replace(tmp,destination)
            finally:
                tmp.unlink(missing_ok=True)
    info = audio(destination)
    evidence.update(info,source=take['source'])
    write(take['receipt'], encode(evidence))
    take.update(info,state='complete',receipt_sha256=sha(take['receipt']), adopted='original')


def validate_receipt(receipt,row,wav):
    require(isinstance(receipt,dict), 'INVALID_BREEZE_RECEIPT')
    if isinstance(receipt.get('data'),dict):
        receipt=receipt['data']
    require(receipt.get('voice_id')==row['voice_id'], 'RECEIPT_VOICE_MISMATCH')
    if receipt.get('size_bytes') is not None:
        require(receipt['size_bytes']==Path(wav).stat().st_size, 'RECEIPT_SIZE_MISMATCH')
    matches = (receipt.get('wav_sha256')==sha(wav) or
               text_value(receipt.get('output_file')) and Path(receipt['output_file']).resolve()==Path(wav).resolve())
    require(matches, 'RECEIPT_AUDIO_MISMATCH')
    if 'text' in receipt:
        require(receipt['text']==tts_text(row),'RECEIPT_MISMATCH:text')
    for field in ('direction','instructions'):
        if field in receipt:
            require((receipt[field] or '')==row['direction'],'RECEIPT_MISMATCH:'+field)
    if 'model' in receipt:
        require(receipt['model']==row['model'],'RECEIPT_MISMATCH:model')
    if 'language' in receipt:
        require(receipt['language'].lower() in (row['language'].lower(),row['language'].split('-')[0].lower()),
                'RECEIPT_MISMATCH:language')


def source_ids(row):
    return {line['id'] for line in row.get('sources',[])} or {row['id']}


@contextmanager
def attempt_lock(path):
    with Path(path).open('a+b') as stream:
        stream.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def in_flight(take):
    path = take.get('attempt_lock')
    if not path:
        return False
    try:
        with attempt_lock(path):
            return False
    except (BlockingIOError, PermissionError):
        return True


def reserve_budget(state, take, amount, locks):
    require(type(amount) is int and amount > 0, 'SERIES_RESERVATION_REQUIRED')
    confirmed = []
    reserved = 0
    for key, attempts in state['entries'].items():
        for item in attempts:
            if 'cost' not in item:
                continue
            if item['cost']['millicredits'] is not None:
                confirmed.append((key,item))
            else:
                require(item['state']=='pending' and in_flight(item), 'SERIES_BILLING_RECONCILE_FIRST')
                reserved += item['reserved_millicredits']
    committed = cost_summary(state,confirmed)['confirmed_millicredits'] + reserved
    require(committed + amount <= state['series_budget_millicredits'], 'SERIES_SHARED_BUDGET_EXCEEDED')
    take['reserved_millicredits'] = amount
    take['attempt_lock'] = take['receipt'] + '.lock'
    locks.enter_context(attempt_lock(take['attempt_lock']))


def generate(args):
    with ExitStack() as locks:
        return submit_take(args, locks)


def submit_take(args, locks):
    with locked(args.work) as state:
        row=selected(state,args.id)
        require(row and row['voice_id'],'LINE_OR_VOICE_MISSING')
        claim = authorize(state,args,row)
        block=tts_preflight(state,row)
        require(block is None,str(block)+':'+row['id'])
        positions=source_ids(row)
        require(not any(attempt['state']=='pending' and positions&source_ids(attempt['source'])
                       for attempts in state['entries'].values() for attempt in attempts),'CHECK_HISTORY_BEFORE_RETRY')
        view=line(state,row)
        instruction=row['direction']
        retake_instruction=getattr(args,'retake_instruction',None)
        if retake_instruction is not None:
            instruction=retake_instruction.strip()
            require(args.retake and view['status']=='reuse' and instruction,
                    'RETAKE_INSTRUCTION_REQUIRES_CURRENT_TAKE')
            require(len(instruction)<=MAX_DIRECTION_CHARACTERS,'NARRATION_DIRECTIONS_TOO_LONG')
        if view['status']=='reuse' and not args.retake:
            return view
        if claim:
            require(claim.get('allow_paid') is True, 'SERIES_PAID_GENERATION_NOT_AUTHORIZED')
        binary=shutil.which(args.breeze or state.get('tools',{}).get('breeze') or os.getenv('BREEZE_CLI_BIN') or 'breeze')
        require(binary,'BREEZE_CLI_NOT_FOUND')
        take=new_take(state,args.work,row)
        if claim:
            reserve_budget(state,take,args.reserve_millicredits,locks)
            take.update(claim_id=claim['claim_id'],snapshot_id=claim['snapshot_id'])
            state['series_receipts'].pop(row['episode'], None)
        revision=take['revision']
        pending_wav = str(Path(take['destination']).with_suffix('.pending.wav'))
        args_list=[binary,'tts','--text',tts_text(row),'--voice',row['voice_id'],'--language',row['language'].split('-')[0].lower(),
                   '--model',row['model'],'--format','wav','--no-stream',
                   '--no-play','--file',pending_wav,'--agent']
        if instruction:
            args_list += ['--instructions',instruction]
        if row['speed']!=1:
            args_list += ['--speed',str(row['speed'])]
        take['request']={'id':row['id'],'arguments':args_list[1:],
                         'started_at':datetime.now(timezone.utc).isoformat()}
        take['cost']={'method':'breeze', 'millicredits':None}
    # The pending reservation is durable before the paid call, even if this process dies.
    result=subprocess.run(args_list,capture_output=True,text=True,encoding='utf-8')
    write(take['receipt']+'.response', result.stdout or result.stderr or '{}')
    require(result.returncode==0,'BREEZE_OUTCOME_UNCONFIRMED_CHECK_HISTORY')
    evidence=json.loads(result.stdout)
    validate_receipt(evidence,row,pending_wav)
    with locked(args.work) as state:
        item=state['entries'][args.id][revision-1]
        require(item['state']=='pending','ATTEMPT_ALREADY_RESOLVED')
        finish(item,pending_wav,{'kind':'official_breeze','id':args.id,'signature':row['signature'],
                                        'provider':evidence})
        register_provider_cost(item,evidence)
        if item.get('claim_id'):
            state['series_receipts'].pop(item['source']['episode'], None)
        Path(pending_wav).unlink()
        return line(state,selected(state,args.id)) if selected(state,args.id) else item


def record(args):
    with locked(args.work) as state:
        wait=pending(state,args.id)
        row=wait['source'] if wait else selected(state,args.id)
        require(row and row['voice_id'],'LINE_OR_VOICE_MISSING')
        claim = authorize(state,args,row)
        if claim and wait:
            require(not in_flight(wait), 'SERIES_REQUEST_STILL_RUNNING')
        wav_path=str(Path(args.wav).resolve())
        require(not any(t.get('import_path')==wav_path or t.get('destination')==wav_path
                        for key,entries in state['entries'].items() if key!=args.id for t in entries),
                'RECORDING_ALREADY_BOUND_TO_DIFFERENT_POSITION')
        review={}
        if args.reviewed_by or args.evidence:
            require(text_value(args.reviewed_by) and args.evidence and Path(args.evidence).is_file(),
                    'EXISTING_RECORDING_REQUIRES_REVIEWER_AND_EVIDENCE')
            review={'reviewer':args.reviewed_by,'evidence_path':str(Path(args.evidence).resolve()),
                    'evidence_sha256':sha(args.evidence)}
        if args.receipt:
            evidence=read(args.receipt)
            validate_receipt(evidence,row,args.wav)
            raw=evidence.get('data',evidence)
            matches_request=wait and wait.get('request') and wav_path in wait['request']['arguments']
            anchored=raw.get('id')==row['id'] and raw.get('signature')==row['signature']
            specific=(raw.get('text')==tts_text(row) and (raw.get('instructions') or '')==row['direction']
                      and raw.get('language') in (row['language'],row['language'].split('-')[0].lower())
                      and sum(tts_text(r)==tts_text(row) and r['voice_id']==row['voice_id'] for r in state['rows'])==1)
            require(matches_request or anchored or specific or review, 'EXTERNAL_RECEIPT_NEEDS_POSITION_REVIEW')
            basis={'kind':'external_breeze','provider':evidence,'provider_path':str(Path(args.receipt).resolve()),**review}
        else:
            require(review,'EXISTING_RECORDING_REQUIRES_REVIEWER_AND_EVIDENCE')
            basis={'kind':'existing_recording_verified',**review}
        existing=line(state,row)
        if not wait and existing['status']=='reuse' and not args.retake:
            require(sha(args.wav)==existing['original_sha256'],'USE_RETAKE_FOR_NEW_VERSION')
            return existing
        take=wait or new_take(state,args.work,row)
        take['import_path']=wav_path
        take['evidence_inputs']=[basis[k] for k in ('provider_path','evidence_path') if k in basis]
        basis.update(id=args.id,signature=row['signature'],text=row['text'],voice_id=row['voice_id'],
                     language=row['language'],direction=row['direction'])
        finish(take,args.wav,basis)
        if args.receipt:
            register_provider_cost(take,evidence)
        elif not wait:
            take['cost']={'method':'local_or_reused','millicredits':0,'evidence':basis['evidence_path']}
        active=selected(state,args.id)
        if claim:
            state['series_receipts'].pop(row['episode'], None)
        return line(state,active) if active else take


def resolve(args):
    with locked(args.work) as state:
        take=pending(state,args.id)
        require(take and args.not_generated and Path(args.evidence).is_file(), 'CONFIRMED_HISTORY_REQUIRED')
        claim = authorize(state,args,take['source'])
        if claim:
            require(not in_flight(take), 'SERIES_REQUEST_STILL_RUNNING')
            state['series_receipts'].pop(take['source']['episode'], None)
            if args.confirmed_no_charge:
                require(take.get('cost',{}).get('millicredits') in (None,0), 'SERIES_EXISTING_CHARGE')
                take['cost'].update(millicredits=0, evidence=str(Path(args.evidence).resolve()),
                                    evidence_sha256=sha(args.evidence))
        take.update(state='confirmed_not_generated',history_evidence=str(Path(args.evidence).resolve()),
                    history_sha256=sha(args.evidence))
        return {'status':'history_recorded','id':args.id,'revision':take['revision']}


def billed_millicredits(data):
    if 'cost_millicredits' in data:
        milli=data['cost_millicredits']
        return milli if type(milli) is int and milli>=0 else None
    if type(data.get('cost')) in (int,float):
        try:
            milli = Decimal(str(data['cost']))*1000
            if milli.is_finite() and milli>=0 and milli==milli.to_integral_value():
                return int(milli)
        except InvalidOperation:
            pass
    return None


def register_provider_cost(take, evidence):
    data=evidence.get('data',evidence)
    cost=take.setdefault('cost',{'method':'breeze','millicredits':None})
    cost.update({k:data[k] for k in ('request_id','trace_id','history_item_id') if text_value(data.get(k))})
    if type(data.get('cost_millicredits')) is int and data['cost_millicredits']>=0:
        cost.update(millicredits=data['cost_millicredits'],evidence=take['receipt'])


def owned_export(state, work, out, payload, protected=()):
    out=Path(out).resolve()
    require(out.suffix.lower() in ('.csv','.json') and out not in {Path(work).resolve()/name for name in ('narration.json','mp3_exports.json')},
            'INVALID_EXPORT_PATH')
    protected=set(protected)|set(state.get('source_paths',[]))
    for entries in state['entries'].values():
        for take in entries:
            protected.update(take.get('evidence_inputs',[]))
            protected.update(take[k] for k in ('receipt','history_evidence','import_path') if k in take)
            if take.get('cost',{}).get('evidence'):
                protected.add(take['cost']['evidence'])
    require(str(out) not in protected,'EXPORT_WOULD_OVERWRITE_SOURCE_OR_RECEIPT')
    owned=state.setdefault('exports',{})
    if out.exists():
        require(sha(out) in (owned.get(str(out)),hashlib.sha256(payload.encode()).hexdigest()),
                'EXPORT_WOULD_OVERWRITE_UNRELATED_OR_EDITED_FILE')
    write(out,payload)
    owned[str(out)]=sha(out)


def reconcile_costs(takes,args,episode=None):
    items=read(args.usage)['items']
    require(isinstance(items,list) and all(isinstance(item,dict) for item in items),'INVALID_USAGE_RECEIPT')
    manual=args.usage_id
    if manual:
        require(args.id and args.revision,'BILLING_RECORD_NEEDS_ID_AND_REVISION')
        selected=[take for key,take in takes if key==args.id and take['revision']==args.revision]
        require(len(selected)==1 and selected[0]['cost']['method']=='breeze','BILLING_ATTEMPT_NOT_FOUND')
        require(episode is None or selected[0]['source']['episode']==episode, 'SERIES_EPISODE_MISMATCH')
        require(sum(item.get('id')==manual for item in items)==1,'BILLING_USAGE_ID_NOT_UNIQUE')
    for key,take in takes:
        if episode and take['source']['episode'] != episode:
            continue
        cost=take['cost']
        if cost['method']!='breeze':
            continue
        matches=[item for item in items if any(text_value(cost.get(k)) and item.get(k)==cost[k]
                 for k in ('request_id','trace_id'))]
        if manual and key==args.id and take['revision']==args.revision:
            matches=[item for item in items if item.get('id')==manual]
        if len(matches)!=1:
            continue
        item=matches[0]
        require(not any(text_value(cost.get(k)) and text_value(item.get(k)) and cost[k]!=item[k]
                        for k in ('request_id','trace_id')),'BILLING_REQUEST_ID_MISMATCH')
        usage_id=item.get('id')
        amount=billed_millicredits(item)
        require(text_value(usage_id) and amount is not None,'USAGE_AMOUNT_UNVERIFIED')
        endpoint=item.get('endpoint')
        if text_value(endpoint):
            route=re.search(r'/text-to-speech/([^/?]+)',endpoint)
            from urllib.parse import unquote
            require(route is not None and unquote(route[1])==take['source']['voice_id'],'BILLING_VOICE_MISMATCH')
        elif manual and key==args.id and take['revision']==args.revision:
            raise ValueError('MANUAL_BILLING_REQUIRES_VOICE_ENDPOINT')
        if item.get('text_characters') is not None:
            require(item['text_characters']==len(tts_text(take['source'])),'BILLING_TEXT_LENGTH_MISMATCH')
        require(not any(other is not take and other['cost'].get('usage_id')==usage_id
                        for _,other in takes),'USAGE_ALREADY_BOUND_TO_ANOTHER_ATTEMPT')
        if cost.get('usage_id')==usage_id and cost['millicredits']==amount:
            continue
        require(cost.get('usage_id') in (None,usage_id),'BILLING_ATTEMPT_ALREADY_BOUND')
        cost.update(usage_id=usage_id,millicredits=amount,evidence=str(Path(args.usage).resolve()),
                    evidence_sha256=sha(args.usage))


def cost_summary(state, takes):
    records=[]
    seen={}
    pending_count=0
    total=0
    for key,take in takes:
        cost=take['cost']
        amount=cost['millicredits']
        identity=next(((k,cost[k]) for k in ('history_item_id','usage_id','request_id','trace_id') if cost.get(k)),None)
        duplicate=identity is not None and identity in seen
        if duplicate:
            require(amount is None or seen[identity] in (None,amount),'DUPLICATE_BILLING_CONFLICT')
            if seen[identity] is None and amount is not None:
                total+=amount
                pending_count-=1
                seen[identity]=amount
        else:
            if identity is not None:
                seen[identity]=amount
            pending_count+=amount is None
            total+=amount or 0
        source=take['source']
        records.append(dict(id=key,revision=take['revision'],episode=source['episode'],segment=source.get('segment'),
            number=source.get('number'),speaker_ids=source['speaker_ids'],voice_id=source['voice_id'],
            attempt_status=take['state'],billing_status='pending' if amount is None else 'confirmed',
            credits=amount/1000 if amount is not None else None,duplicate=duplicate,**cost))
    summary=dict(project_id=state['project_id'],confirmed_credits=total/1000,confirmed_millicredits=total,
         pending_count=pending_count,actual_credits=total/1000 if not pending_count else None,attempts=records)
    return summary


def costs(args):
    with locked(args.work) as state:
        require('project_id' in state,'PREPARE_FIRST')
        claim = authorize(state,args,inspect=not(args.usage or args.out))
        ep = claim['episode'] if claim else None
        takes=[(key,take) for key,items in state['entries'].items() for take in items if 'cost' in take]
        require(not args.usage_id or args.usage,'USAGE_RECEIPT_REQUIRED')
        if args.usage:
            before = fingerprint(takes) if claim else None
            reconcile_costs(takes,args,ep)
            if claim and before != fingerprint(takes):
                state['series_receipts'].pop(ep,None)
        if ep:
            takes = [(key,take) for key,take in takes if take['source']['episode']==ep]
        summary=cost_summary(state,takes)
        if args.out:
            require(Path(args.out).suffix.lower()=='.json','COST_OUTPUT_NEEDS_JSON')
            require(str(Path(args.out).resolve()) not in state.get('series_export_episodes',{}),
                    'COST_CANNOT_OVERWRITE_EPISODE_RECEIPT')
            owned_export(state,args.work,args.out,encode(summary),
                         [str(Path(args.usage).resolve())] if args.usage else [])
        return summary


def mp3_path(root,row):
    dest=(root / ('第'+row['episode']+'集') / (row['segment']+'段') / ('旁白%02d.mp3'%row['number'])).resolve()
    require(dest.is_relative_to(root),'MP3_DESTINATION_OUTSIDE_ROOT')
    return dest


def publish_mp3(state, args, result):
    root=Path(args.mp3_root).resolve()
    work=Path(args.work).resolve()
    require(root!=work,'MP3_OUTPUT_NEEDS_OWN_DIRECTORY')
    rows=[row for row in result['rows'] if row.get('sources') and row.get('wav')]
    if not rows:
        return
    ffmpeg=shutil.which(state.get('tools',{}).get('ffmpeg') or os.getenv('NOVEL_VIDEO_FFMPEG') or 'ffmpeg')
    require(ffmpeg,'FFMPEG_NOT_FOUND')
    # The file journal survives an error later in the batch, before editing state commits.
    journal=work/'mp3_exports.json'
    owned=read(journal) if journal.exists() else {}
    jobs=[]
    for row in rows:
        dest=mp3_path(root,row)
        record=owned.get(str(dest),{})
        if dest.exists():
            digest=sha(dest)
            staged=record.get('pending')
            if staged and staged['mp3_sha256']==digest:
                record=staged
                owned[str(dest)]=staged
            require(record.get('mp3_sha256')==digest,'MP3_WOULD_OVERWRITE_UNRELATED_OR_EDITED_FILE')
        jobs.append((row,dest,record))
    for row,dest,record in jobs:
        if not dest.exists() or record.get('wav_sha256')!=row['wav_sha256']:
            dest.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=dest.parent,suffix='.mp3',delete=False) as stream:
                temp=Path(stream.name)
            try:
                run=subprocess.run([ffmpeg,'-nostdin','-v','error','-y','-i',row['wav'],'-map','0:a:0',
                    '-c:a','libmp3lame','-q:a','2',str(temp)],capture_output=True)
                require(run.returncode==0 and temp.stat().st_size>0,'MP3_EXPORT_FAILED:'+row['id'])
                if dest.exists():
                    require(sha(dest)==record['mp3_sha256'],'MP3_CHANGED_DURING_EXPORT')
                    archive=work/'previous_mp3'/(record['mp3_sha256']+'.mp3')
                    archive.parent.mkdir(parents=True,exist_ok=True)
                    if not archive.exists():
                        shutil.copyfile(dest,archive)
                    require(sha(archive)==record['mp3_sha256'],'MP3_ARCHIVE_CHANGED')
                next_record={'mp3_sha256':sha(temp),'wav_sha256':row['wav_sha256']}
                owned[str(dest)]={**record,'pending':next_record}
                write(journal,encode(owned))
                os.replace(temp,dest)
                record=next_record
                owned[str(dest)]=record
                write(journal,encode(owned))
            finally:
                temp.unlink(missing_ok=True)
        row.update(mp3=str(dest),mp3_sha256=record['mp3_sha256'])
    active={str(mp3_path(root,row)) for row in result['rows'] if row.get('sources')}
    result['retained_previous_mp3']=[name for name in sorted(set(owned)-active)
       if Path(name).is_relative_to(root) and Path(name).is_file()]


def export(args):
    with locked(args.work) as state:
        claim = authorize(state,args)
        episode = claim['episode'] if claim else None
        rows={r['id']:r for r in state['rows'] if episode is None or r['episode']==episode}
        if claim:
            require(args.out and Path(args.out).suffix.lower()=='.json','SERIES_RECEIPT_REQUIRES_JSON')
            output_path = str(Path(args.out).resolve())
            owners = state.setdefault('series_export_episodes', {})
            require(owners.get(output_path, episode)==episode,'SERIES_RECEIPT_BELONGS_TO_OTHER_EPISODE')
            owners[output_path] = episode
        for path in args.compact:
            data=read(path)
            require(data.get('protocol')=='narration-compact/1','COMPACT_RECEIPT_INVALID')
            targets=[current(state,r) for r in rows.values()]
            pair=[t for t in targets if t and t['wav']==str(Path(data['source_wav']).resolve())
                  and t['wav_sha256']==data['source_sha256'] and audio_ok(t)]
            require(len(pair)==1,'COMPACT_SOURCE_CHANGED')
            compact=audio(data['output_wav'])
            require(compact['wav']!=pair[0]['wav'] and compact['wav_sha256']==data['output_sha256']
                    and compact['duration']<pair[0]['duration'], 'COMPACT_FILE_MISMATCH')
            pair[0].update(compact=compact,adopted='compact')
        for key in args.original:
            take=current(state,rows[key])
            require(take and audio_ok(take),'ORIGINAL_AUDIO_MISSING')
            take['adopted']='original'
        for path in args.readback:
            from readback import review_key
            data=read(path)
            require(data.get('protocol')=='narration-readback/1' and data.get('project_id')==state['project_id'],
                    'READBACK_PROJECT_MISMATCH')
            for reviewed in data['rows']:
                row=rows.get(reviewed['id'])
                require(not claim or row is not None, 'SERIES_REVIEW_OUTSIDE_EPISODE')
                if not row or not reviewed.get('wav_sha256'):
                    continue
                output=line(state,row)
                require(output['wav_sha256']==reviewed['wav_sha256'] and reviewed['text_sha256']
                        ==hashlib.sha256(row['text'].encode()).hexdigest()
                        and reviewed.get('review_key')==review_key(state['project_id'],row,output['wav_sha256']),
                        'READBACK_STALE:'+row['id'])
                require(reviewed['status'] in ('transcript_match','needs_listening','human_match','human_mismatch','audio_unavailable')
                        and isinstance(reviewed['issues'],list),'READBACK_RESULT_INVALID')
                if reviewed['status'].startswith('human_'):
                    listener=reviewed.get('human',{})
                    require(listener.get('verdict')==reviewed['status'].removeprefix('human_')
                            and all(text_value(listener.get(k)) for k in ('reviewer','note')), 'LISTENER_EVIDENCE_REQUIRED')
                current(state,row).setdefault('reviews',{})[output['wav_sha256']] = reviewed
        result=table(state,episode)
        for row in result['rows']:
            row.pop('tts_text', None)
        if args.mp3_root:
            publish_mp3(state,args,result)
        if claim:
            result['retained_previous_mp3'] = [p for p in result.get('retained_previous_mp3', [])
                                               if Path(p).parent.parent.name == '第'+episode+'集']
            takes=[(key,t) for key,items in state['entries'].items() for t in items
                   if 'cost' in t and t['source']['episode']==episode]
            bill = cost_summary(state,takes)
            complete = all(row['status']=='reuse' and row['review_status']=='human_match'
                           and row['quality_review']['verdict']=='pass' and text_value(row['quality_review']['note'])
                           and row['duration'] and row.get('mp3') for row in result['rows'])
            status = ('pending' if bill['pending_count'] or not complete else
                      'complete' if result['rows'] else 'no_narration')
            result['series_episode'] = dict(project_id=state['project_id'],episode=episode,owner=claim['owner'],
                snapshot_id=claim['snapshot_id'],scope_sha256=claim['scope_sha256'],claim_id=claim['claim_id'],
                status=status,actual_millicredits=bill['confirmed_millicredits'] if not bill['pending_count'] else None,
                pending_cost_count=bill['pending_count'])
        if args.out:
            out=Path(args.out).resolve()
            if out.suffix.lower()=='.csv':
                fields=('id','episode','unit_id','source_range','source_pointer','type','speaker_ids','language','text',
                        'voice_id','direction','estimated_seconds','status','revision','wav','duration','adopted',
                        'original_wav','original_seconds','compact_wav','compact_seconds','review_status','issues',
                        'segment','number','sources','mp3','script_sha256','input_sha256')
                buffer=io.StringIO(newline='')
                writer=csv.DictWriter(buffer,fieldnames=fields)
                writer.writeheader()
                for row in result['rows']:
                    joined=dict(row,script_sha256=result['script_sha256'],input_sha256=result['input_sha256'])
                    writer.writerow({k:json.dumps(joined[k],ensure_ascii=False) if isinstance(joined.get(k),(list,dict))
                                     else joined.get(k) for k in fields})
                payload='\ufeff'+buffer.getvalue()
            else:
                payload=encode(result)
            if claim:
                require(authorize(state,args)==claim, 'SERIES_CLAIM_CHANGED_DURING_EXPORT')
            owned_export(state,args.work,out,payload,{str(Path(p).resolve()) for p in args.readback+args.compact})
            if claim:
                state['series_receipts'][episode] = {'path':str(out),'sha256':state['exports'][str(out)]}
        return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='action',required=True)
    for action in ('prepare','status','generate','record','resolve','export','cost'):
        p=commands.add_parser(action)
        p.add_argument('--work',required=True,type=Path)
        if action!='prepare':
            p.add_argument('--claim',help='总控签发的本集当前派工文件')
            p.add_argument('--claim-id',help='领取本集时总控交给该负责人的派工编号')
        if action=='prepare':
            p.add_argument('--scope',help='总控冻结的整剧配音授权')
            p.add_argument('--handoff',required=True)
            p.add_argument('--voices',help='本剧音色与读法；省略时沿用已登记设置，首次缺音色仅暂挂对应句')
        if action in ('generate','record','resolve'):
            p.add_argument('--id',required=True)
        if action in ('generate','record'):
            p.add_argument('--retake',action='store_true')
        if action=='generate':
            p.add_argument('--breeze')
            p.add_argument('--retake-instruction',help='仅给本次整条重配的具体起句、接句或收句指令')
            p.add_argument('--reserve-millicredits',type=int,help='本条已核费用上限，单位为千分之一积分')
        if action=='record':
            p.add_argument('--wav',required=True)
            p.add_argument('--receipt')
            p.add_argument('--reviewed-by')
            p.add_argument('--evidence')
        if action=='resolve':
            p.add_argument('--not-generated',action='store_true',required=True)
            p.add_argument('--confirmed-no-charge',action='store_true',help='核过账单及历史，并在 evidence 记录零扣费')
            p.add_argument('--evidence',required=True)
        if action=='cost':
            p.add_argument('--usage')
            p.add_argument('--usage-id',help='人工核实确为该次请求的账单 ID')
            p.add_argument('--id')
            p.add_argument('--revision',type=int)
            p.add_argument('--out')
        if action=='export':
            p.add_argument('--out',required=True)
            p.add_argument('--mp3-root',type=Path)
            p.add_argument('--compact',action='append',default=[])
            p.add_argument('--original',action='append',default=[])
            p.add_argument('--readback',action='append',default=[])
    args=parser.parse_args(argv)
    try:
        if args.action=='prepare':
            result=prepare(args.work,read(args.handoff),read(args.voices) if args.voices else None,
                           [p for p in (args.handoff,args.voices) if p],args.scope)
        elif args.action=='status':
            with locked(args.work) as state:
                claim=authorize(state,args,inspect=True)
                result=table(state,claim['episode'] if claim else None)
        else:
            result={'generate':generate,'record':record,'resolve':resolve,'export':export,'cost':costs}[args.action](args)
        print(encode(result),end='')
        return 0
    except (OSError,RuntimeError,ValueError,KeyError,TypeError,EOFError,wave.Error) as exc:
        print(encode({'status':'blocked','error':str(exc)}),end='')
        return 1


if __name__=='__main__':
    sys.exit(main())
