import column_contract
"""Explicit source observations, triads, actual camera units and revision protection.

This checks declarations against separately supplied facts. It does not see pixels,
infer story truth, authenticate human review or execute a camera/platform.
"""
import hashlib
import prompt_presentation
from joint_speech import speaker_ids, voice_ids
import remake_contract
from workflow_contract import generic_review_reason, dialogue_only, FAST_TIMING_PROFILES, pure_reaction, timing_context, recognition_exception, production_language, specific_transition
import json
import math
import re
from types import MappingProxyType
from pathlib import Path


def hashed(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def _source_reset_transition_present(raw):
    return specific_transition(raw.get('transition'))


TERMINAL_DASH = re.compile(r'(?:—+|–)\s*[”"’」』]?\s*$')
_INTERRUPTION_NARRATION = re.compile(
    r'(?:I (?:cut (?:him|her) off|interrupted (?:him|her))(?: again| once more)?'
    r'|我(?:又|再次)?打断(?:了)?[他她](?:的话)?)\s*[。.！!]*', re.I)


def source_interruption(uid, units):
    """Find the adopted interruption only for dash, new speaker and explicit reply narration."""
    line = units.get(uid)
    if (not isinstance(line, dict) or line.get('type') not in ('dialogue', 'offscreen')
            or not TERMINAL_DASH.search(str(line.get('text') or '')) or not line.get('scene_id')):
        return None
    ordering = iter(units)
    for key in ordering:
        if key == uid:
            break
    reply, note = (units.get(next(ordering, None), {}) for _ in range(2))
    if not isinstance(reply, dict) or not isinstance(note, dict):
        return None
    speaker, respondent = speaker_ids(line), speaker_ids(reply)
    if (reply.get('type') not in ('dialogue', 'offscreen') or note.get('type') != 'vo'
            or len(speaker) != 1 or len(respondent) != 1 or not speaker[0] or not respondent[0]
            or speaker == respondent or speaker_ids(note) != respondent
            or any(row.get('scene_id') != line['scene_id'] or row.get('episode') != line.get('episode')
                   for row in (reply, note))):
        return None
    return note if any(_INTERRUPTION_NARRATION.fullmatch(str(note.get(field) or '').strip())
                       for field in ('text', 'text_zh')) else None


def tail_source_errors(continuation, prior_ids):
    """A tail-frame source is distinct from the actual preceding shot state."""
    if type(continuation.get('use')) is not bool:
        return ['CONTINUATION_DECISION_REQUIRED']
    if continuation.get('use') is True:
        errors=[]
        if continuation.get('from') not in prior_ids:
            errors.append('CONTINUATION_SOURCE_INVALID')
        if continuation.get('status') not in ('planned','adopted'):
            errors.append('CONTINUATION_STATUS_INVALID')
        return errors
    return ['NONCONTINUATION_HAS_SOURCE'] if continuation.get('from') else []


def state_continuity_differences(end, start):
    """Compare known facts; newly described components do not change earlier facts."""
    def preserved(old, new):
        if isinstance(old, dict):
            return isinstance(new, dict) and all(k in new and preserved(v, new[k]) for k,v in old.items())
        return old == new
    def omitted(old, new):
        return isinstance(old, dict) and (not isinstance(new, dict) or
            any(k not in new or omitted(v, new[k]) for k,v in old.items()))
    if not isinstance(end, dict) or not isinstance(start, dict):return set(), set()
    return ({k for k in end.keys() & start.keys() if not preserved(end[k], start[k])},
            {k for k in end if k not in start or omitted(end[k], start[k])})


def direct_tail_state_errors(previous, shot):
    """An episode title/source reset cannot change the real initial state of a direct tail."""
    end = previous.get('state_facts', {}).get('end', {})
    start = shot.get('state_facts', {}).get('start', {})
    if not isinstance(end, dict) or not isinstance(start, dict):
        return ['STATE_PHASE_INVALID']
    result = []
    conflicts, missing = state_continuity_differences(end, start)
    if conflicts:
        result.append('DIRECT_TAIL_START_STATE_JUMP')
    if missing:
        result.append('DIRECT_TAIL_REQUIRED_START_STATE_MISSING')
    return result


def continuation_decision_context(segments, decisions=None):
    """Real ordered boundary facts only; never choose a tail from camera style alone."""
    import copy
    by_id = {seg['id']: seg for seg in segments}
    result, previous, elapsed = [], None, 0.0
    for seg in segments:
        c = (decisions or {}).get(seg['id'], seg.get('continuation', {}))
        selected = by_id.get(c.get('from'))
        first_cut = next((i for i, sh in enumerate(seg.get('shots', []), 1)
                          if sh.get('photography', {}).get('relation') == 'cut'), None)
        result.append({'segment_id': seg['id'],
            'decision': copy.deepcopy(c) if type(c.get('use')) is bool else None,
            'actual_previous_segment': previous['id'] if previous else None,
            'actual_previous_tail': copy.deepcopy(previous['shots'][-1]) if previous else None,
            'chosen_source_segment': selected['id'] if selected else None,
            'chosen_source_tail': copy.deepcopy(selected['shots'][-1]) if selected else None,
            'previous_camera_seconds': round(elapsed, 6),
            'current_first': copy.deepcopy(seg['shots'][0]) if seg.get('shots') else None,
            'first_real_cut': seg['id'] + '/shot%02d' % first_cut if first_cut else None,
            'quality_verified_by_tool': False})
        for sh in seg.get('shots', []):
            seconds = sh.get('duration', 0)
            elapsed = elapsed + seconds if sh.get('photography', {}).get('relation') == 'continue' else seconds
        previous = seg
    return result


def number(value):
    return not isinstance(value,bool) and isinstance(value,(int,float)) and math.isfinite(value)


def path_of(ref,root):
    p=Path(ref['path']);return p if p.is_absolute() else Path(root)/p


def read_ref(ref,root,file_check,where):
    file_check(ref,root,where)
    if not isinstance(ref,dict) or not ref.get('path'):return None
    p=path_of(ref,root)
    if not p.is_file():return None
    return json.loads(p.read_text(encoding='utf-8-sig'))


def validate_action_anchors(project, fact, action_path, root, observation_base, file_check, err, where):
    """Validate optional source-frame anchors against the existing observation and route."""
    if 'anchors' not in action_path:
        return
    anchors = action_path['anchors']
    if fact.get('basis_type') != 'source_frame' or not isinstance(anchors, list) or not anchors:
        err('SOURCE_ACTION_ANCHORS_INVALID', where); return
    parent = fact.get('source_span')
    def span_valid(span):
        return (isinstance(span, dict) and number(span.get('start')) and number(span.get('end'))
                and 0 <= span['start'] < span['end'])
    if not span_valid(parent):
        err('SOURCE_ACTION_OBSERVATION_SPAN_INVALID', where); return
    def checked_video(ref, base, label):
        file_check(ref, base, label)
        try:
            if (not isinstance(ref, dict) or not isinstance(ref.get('path'), str) or not ref['path']
                    or not re.fullmatch(r'[a-fA-F0-9]{64}', str(ref.get('sha256', '')))):
                return None
            return path_of(ref, base).resolve()
        except (ValueError, OSError, TypeError, KeyError):
            return None
    video = checked_video(parent.get('video'), observation_base, where+':observation_video')
    if project.get('remake'):
        try:
            map_path, mapping = remake_contract.load_map(project, root)
            targets = [t for e in mapping['entries'] for t in e.get('shots', [])
                       if t.get('target') == where and t.get('source_fact_id') == fact.get('id')]
            pos = targets[0]['source_position'] if len(targets) == 1 else None
            routed_video = checked_video(pos.get('video'), map_path.parent, where+':routed_video') if span_valid(pos) else None
            if (video is None or routed_video != video or not span_valid(pos)
                    or parent['start'] < pos['start'] or parent['end'] > pos['end']):
                err('SOURCE_ACTION_ROUTE_SPAN_CONFLICT', where)
        except (ValueError, OSError, TypeError, KeyError, AttributeError):
            err('SOURCE_ACTION_ROUTE_SPAN_CONFLICT', where)
    for anchor in anchors:
        if not isinstance(anchor, dict):
            err('SOURCE_ACTION_ANCHOR_INVALID', where); continue
        if anchor.get('stage') not in action_path['stages']:
            err('SOURCE_ACTION_ANCHOR_STAGE_INVALID', where)
        span = anchor.get('source_span')
        if not span_valid(span):
            err('SOURCE_ACTION_ANCHOR_SPAN_INVALID', where)
        else:
            anchor_video = checked_video(span.get('video'), observation_base, where+':anchor_video')
            if (video is None or anchor_video != video or span['start'] < parent['start']
                    or span['end'] > parent['end']):
                err('SOURCE_ACTION_ANCHOR_SPAN_CONFLICT', where)
        evidence = anchor.get('evidence')
        if not isinstance(evidence, list) or not evidence:
            err('SOURCE_ACTION_ANCHOR_EVIDENCE_REQUIRED', where)
        else:
            for ref in evidence:
                file_check(ref, observation_base, where+':action_anchor_evidence')


def shots(batch):
    return [(s,i,sh) for s in batch.get('segments',[]) for i,sh in enumerate(s.get('shots',[]))]


def _source_boundary_abbreviation(left):
    return bool(re.search(r'(?:\b(?:Sr|Sra|Dr|Dra|Mr|Mrs|Ms|Prof|Jr|St|etc|p\.ej|a\.m|p\.m|e\.g|i\.e)\.|(?:\b[A-Za-z]\.){2,})$', left, re.I))


def source_boundary_status(full, stop, *, same_unit=True):
    left=full[:stop].rstrip().rstrip('\"\'»”’)]}').rstrip()
    terminal=bool(re.search(r'[.!?。！？]$',left))
    ambiguous=bool(re.search(r'(?:\.\.\.|…)$',left)) or _source_boundary_abbreviation(left)
    if left.endswith('.') and left[-2:-1].isdigit() and full[stop:].lstrip()[:1].isdigit():ambiguous=True
    space=re.search(r'\s*$',full[:stop]).group()+re.match(r'\s*',full[stop:]).group()
    if same_unit and stop<len(full) and full[stop-1:stop].isalnum() and full[stop:stop+1].isalnum():
        return 'mid_word_split'
    if same_unit and stop<len(full) and not terminal and not ambiguous:
        return 'needs_human_sentence_review' if '\n' in space or '\r' in space else 'mid_sentence_split'
    return 'complete_sentence_candidate' if terminal and not ambiguous else 'needs_human_sentence_review'


def valid_speech_window(start, end, duration, previous_end=-1.0, *, epsilon=0.0):
    """Finite range/order only; caller retains its numeric and tolerance contract."""
    return (all(number(x) for x in (start,end,duration,previous_end,epsilon))
            and duration>0 and epsilon>=0 and 0<=start<end<=duration+epsilon
            and start>=previous_end-epsilon)


def short_word_window(project, fragment, length):
    seconds = round(length, 6)
    if not 0 < seconds <= 0.20 or not project or 'production_language' not in project:
        return None
    language = production_language(project).split('-', 1)[0].lower()
    word = fragment.strip().strip("¿¡!?.,;:\"'“”‘’«»()[]{}…")
    if language in ('en', 'es') and re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ]+(?:[’'-][A-Za-zÀ-ÖØ-öø-ÿ]+)*", word):
        return {'text': fragment.strip(), 'seconds': seconds, 'status': 'review_only',
                'instruction': '结合原句及相邻镜声窗连读，核有无词首或尾字被单独切出。'}
    return None


def planned_short_word_windows(project, batch, *, segment_id=None):
    units = {unit['id']: unit['text'] for unit in batch.get('story_units', [])
             if isinstance(unit, dict) and isinstance(unit.get('id'), str) and isinstance(unit.get('text'), str)}
    findings = []
    for seg in batch.get('segments', []):
        if not isinstance(seg, dict) or not isinstance(seg.get('shots'), list):
            continue
        sid = seg.get('id')
        if not isinstance(sid, str) or segment_id is not None and sid != segment_id:
            continue
        for index, shot in enumerate(seg['shots'], 1):
            if not isinstance(shot, dict) or not isinstance(shot.get('speech'), list):
                continue
            previous = -1.0
            for sp in shot['speech']:
                if not isinstance(sp, dict):
                    continue
                uid = sp.get('unit_id')
                full = units.get(uid) if isinstance(uid, str) else None
                a, b = sp.get('start'), sp.get('end')
                wa, wb = sp.get('window_start'), sp.get('window_end')
                if not valid_speech_window(wa, wb, shot.get('duration'), previous):
                    continue
                previous = wb
                if full is None or type(a) is not int or type(b) is not int or not 0 <= a < b <= len(full):
                    continue
                clue = short_word_window(project, full[a:b], wb - wa)
                if clue:
                    findings.append(dict(clue, target=f"{sid}/shot{index:02d}", unit_id=uid,
                                         source_range=[a, b], shot_window=[wa, wb]))
    return findings


def planned_speech_timing(spoken, seconds):
    """Existing finite text/window attention, never natural delivery or a hard limit."""
    if not isinstance(spoken,str) or not number(seconds) or seconds<=1e-9:return None
    spoken=re.sub(r'[“”"\'()（）\[\]【】…—–-]','',spoken).strip()
    if not spoken:return None
    if re.search(r'[\u4e00-\u9fff]',spoken):
        count=len(re.findall(r'[\u4e00-\u9fff]',spoken));lo,hi,unit=3.0,7.5,'字/秒'
    else:
        count=len([x for x in re.split(r'\s+',spoken) if x]);lo,hi,unit=1.5,4.5,'词/秒'
    rate=count/seconds if count else 0.0
    attention=None
    if count>=2 and (rate<lo or rate>hi):
        attention={'code':'SPEECH_RATE_SUSPICIOUS',
            'message':'%.2f %s（%.2f秒内 %d 个单位）'%(rate,unit,seconds,count)}
    return {'count':count,'seconds':seconds,'rate':rate,'unit':unit,'attention':attention}


def planned_speech_chain_timing(batch):
    """Diagnostic over continuous declared source windows; not a listening or review pass."""
    if not isinstance(batch, dict) or not isinstance(batch.get('story_units'), list) or not isinstance(batch.get('segments'), list):
        return {'status': 'unknown', 'reason': 'invalid_batch_structure', 'chains': []}
    units = {u.get('id'): u for u in batch['story_units'] if isinstance(u, dict) and isinstance(u.get('id'), str)}
    chains, active, elapsed, issues = [], None, 0.0, []
    def finish():
        nonlocal active
        if not active: return
        full = units[active['unit_id']].get('text', '')
        a, b = active.pop('_start'), active.pop('_end')
        active['speaker'] = active['_identity'][1][0] if len(active['_identity'][1]) == 1 else None
        active['speakers'] = list(active['_identity'][1]); active['speech_type'] = active['_identity'][2]
        active['voice_ids'] = list(active['_identity'][3])
        active['spoken'] = full[a:b]
        active['source_range'] = [a, b]
        complete_start = a == 0 or source_boundary_status(full, a) == 'complete_sentence_candidate'
        complete_end = b == len(full) or source_boundary_status(full, b) == 'complete_sentence_candidate'
        multiple = bool(re.search(r'[.!?。！？][\"\'»”’)]*\s+\S', active['spoken']))
        if not complete_start or not complete_end or multiple:
            active['status'] = 'unknown'
            active['reason'] = 'incomplete_or_multiple_sentences'
        if active['status'] == 'known':
            active['window_seconds'] = round(active['_window_end'] - active['_window_start'], 6)
            active['timing'] = planned_speech_timing(active['spoken'], active['window_seconds'])
        else:
            active['window_seconds'] = None; active['timing'] = None
        active.pop('_window_start', None); active.pop('_window_end', None)
        chains.append(active); active = None
    for seg in batch['segments']:
        if not isinstance(seg, dict) or not isinstance(seg.get('shots'), list):
            finish(); issues.append({'reason': 'invalid_segment'}); elapsed = None; continue
        sid = seg.get('id')
        for index, shot in enumerate(seg['shots'], 1):
            target = str(sid) + '/shot%02d' % index
            if not isinstance(shot, dict):
                finish(); issues.append({'reason': 'invalid_shot', 'target': target}); elapsed = None; continue
            duration = shot.get('duration')
            if not number(duration) or duration <= 0:
                finish(); issues.append({'reason': 'invalid_duration', 'target': target}); elapsed = None; continue
            speeches = shot.get('speech')
            if not isinstance(speeches, list):
                finish(); issues.append({'reason': 'invalid_speech', 'target': target})
                if elapsed is not None: elapsed += duration
                continue
            for sp in speeches:
                if not isinstance(sp, dict):
                    finish(); issues.append({'reason': 'invalid_speech_item', 'target': target}); continue
                uid = sp.get('unit_id'); unit = units.get(uid, {}) if isinstance(uid, str) else {}; full = unit.get('text')
                a, b = sp.get('start'), sp.get('end'); wa, wb = sp.get('window_start'), sp.get('window_end')
                if not isinstance(full, str) or type(a) is not int or type(b) is not int or not 0 <= a < b <= len(full):
                    finish(); issues.append({'reason': 'invalid_source_range', 'target': target}); continue
                known = elapsed is not None and valid_speech_window(wa, wb, duration, epsilon=1e-7)
                voices = voice_ids(sp)
                speakers = unit.get('speakers', [unit.get('speaker')])
                if not isinstance(speakers, list) or not all(isinstance(x, str) and x for x in speakers + voices) or not voices:
                    finish(); issues.append({'reason': 'invalid_voice_identity', 'target': target}); continue
                identity = (uid, tuple(speakers), unit.get('type'), tuple(voices))
                start = elapsed + wa if known else None; end = elapsed + wb if known else None
                same = (active and active['_identity'] == identity and active['_end'] == a
                        and active['status'] == 'known' and known and abs(active['_window_end'] - start) <= 1e-6
                        and source_boundary_status(full, a) != 'complete_sentence_candidate')
                if not same:
                    finish()
                    active = {'unit_id': uid, 'segment_ids': [], 'targets': [], 'status': 'known' if known else 'unknown',
                              '_identity': identity, '_start': a, '_end': b, '_window_start': start, '_window_end': end}
                else:
                    active['_end'] = b; active['_window_end'] = end
                if sid not in active['segment_ids']: active['segment_ids'].append(sid)
                target = str(sid) + '/shot%02d' % index
                if target not in active['targets']: active['targets'].append(target)
            if elapsed is not None: elapsed += duration
    finish()
    for chain in chains: chain.pop('_identity', None)
    result = {'status': 'planned_windows_only', 'chains': chains}
    if issues: result['status'] = 'unknown'; result['issues'] = issues
    return result


def narration_rate_policy(project):
    """Actual English/Spanish fast-VO policy, or None when out of scope."""
    if not isinstance(project, dict) or not isinstance(project.get('config', {}), dict):
        raise ValueError('PROJECT_INVALID')
    if project.get('config', {}).get('timing_profile') not in FAST_TIMING_PROFILES: return None
    if 'production_language' not in project: raise ValueError('PRODUCTION_LANGUAGE_NOT_EXPLICIT')
    language = production_language(project)
    if language.split('-')[0].lower() not in ('en', 'es'): return None
    return {'protocol': 'narration-rate-target/1', 'language': language, 'type': 'vo',
            'min_seconds_per_word': .30, 'max_seconds_per_word': .33}


class SentenceProjectionError(ValueError):
    def __init__(self, code, where, message=''):
        super().__init__(message or code)
        self.code = code
        self.where = where


def reviewed_ellipses(project, seg, units, *, require_decision=True):
    reviews = seg.get('speech_sentence_reviews', [])
    required = require_decision and project.get('speech_presentation_contract') == prompt_presentation.A_STYLE_CONTRACT
    if not reviews and not required:
        return {}
    sid = seg.get('id', '')
    if not isinstance(reviews, list):
        raise SentenceProjectionError('A_STYLE_SENTENCE_REVIEW_INVALID', sid)

    # Consider only touching source windows of the same voice unit within this segment.
    candidates = {}
    previous = None
    sentence_kinds = {'vo', 'dialogue', 'offscreen'}
    if prompt_presentation.narration_onsets(project):
        sentence_kinds.add('os')
    for index, shot in enumerate(seg['shots'], 1):
        if not isinstance(shot, dict) or not isinstance(shot.get('speech'), list):
            continue
        for piece in shot['speech']:
            if not isinstance(piece, dict):
                continue
            uid, start = piece.get('unit_id'), piece.get('start')
            unit = units.get(uid, {}) if isinstance(uid, str) else {}
            full = unit.get('text')
            if (previous == (uid, start) and type(start) is int and isinstance(full, str)
                    and 0 < start < len(full) and unit.get('type') in sentence_kinds):
                left = full[:start].rstrip().rstrip('"\'»”’)]}》」』】').rstrip()
                right = re.sub(r'^[\W_]+', '', full[start:])
                if right and left.endswith(('…', '...')):
                    needs_review = left.endswith('...') or right[0].isupper()
                    candidates[uid, start] = (f'{sid}/shot{index:02d}', needs_review)
            previous = (uid, piece.get('end'))

    accepted = {}
    root = project.get('_path')
    for review in reviews:
        if not isinstance(review, dict):
            raise SentenceProjectionError('A_STYLE_SENTENCE_REVIEW_INVALID', sid)
        uid, offset = review.get('unit_id'), review.get('offset')
        if not isinstance(uid, str) or type(offset) is not int or (uid, offset) not in candidates:
            raise SentenceProjectionError('A_STYLE_SENTENCE_REVIEW_INVALID', sid, '句界须对应本段的原字、相接声窗及省略号位置。')
        where = candidates[uid, offset][0]
        decision = review.get('decision')
        if (offset in accepted.get(uid, {}) or decision not in ('split', 'continue')
                or not isinstance(review.get('reviewer'), str) or not review['reviewer'].strip() or generic_sentence_reason(review.get('reason'))):
            raise SentenceProjectionError('A_STYLE_SENTENCE_REVIEW_INVALID', where, f'{uid}@{offset}')
        full = units[uid]['text']
        if review.get('source_sha256') != hashlib.sha256(full.encode('utf-8')).hexdigest():
            raise SentenceProjectionError('A_STYLE_SENTENCE_REVIEW_STALE', where, f'{uid}@{offset} 原字摘要不匹配。')
        evidence = review.get('evidence')
        if (not root or not isinstance(evidence, dict) or not isinstance(evidence.get('path'), str)
                or not evidence['path'].strip() or not re.fullmatch(r'[0-9a-fA-F]{64}', str(evidence.get('sha256', '')))):
            raise SentenceProjectionError('A_STYLE_SENTENCE_REVIEW_EVIDENCE_REQUIRED', where, f'{uid}@{offset}')
        path = Path(root).parent / evidence['path']
        try:
            evidence_sha = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:
            raise SentenceProjectionError('A_STYLE_SENTENCE_REVIEW_EVIDENCE_REQUIRED', where, f'{uid}@{offset}') from None
        if evidence_sha != evidence['sha256'].lower():
            raise SentenceProjectionError('A_STYLE_SENTENCE_REVIEW_STALE', where, f'{uid}@{offset} 证据摘要不匹配。')
        accepted.setdefault(uid, {})[offset] = decision

    if required:
        for (uid, offset), (where, needs_review) in candidates.items():
            if needs_review and offset not in accepted.get(uid, {}):
                raise SentenceProjectionError('A_STYLE_SENTENCE_REVIEW_REQUIRED', where, f'{uid}@{offset} 核省略号后是另起完整声句还是续读。')
    return accepted


def source_sentence_ranges(full, *, collapse_ambiguous=True, reviewed_ellipses=None):
    """Return strict sentence bounds, including any validated same-segment ellipsis decisions."""
    reviewed_ellipses = reviewed_ellipses or {}
    stops = {offset for offset, decision in reviewed_ellipses.items()
             if decision == 'split' and 0 < offset < len(full)}
    reviewed_marks = {len(full[:offset].rstrip()) for offset in reviewed_ellipses}
    ambiguous = False
    # A terminal inside a word-like token may hide a sentence boundary; known initials and decimals remain intact.
    for token in full.split():
        core = token.strip('\"\'«»“”‘’()[]{}')
        if re.search(r'[^\W\d_][.!?。！？][^\w\s]*[^\W\d_]', core, re.UNICODE) and not _source_boundary_abbreviation(core):
            ambiguous = True
    for match in re.finditer(r'[.!?。！？]+["\'»”’)\]}》」』】]*(?=\s|$)', full):
        end = match.end()
        if end in reviewed_marks:
            continue
        if end < len(full) and source_boundary_status(full, end) == 'complete_sentence_candidate':
            stops.add(end)
        elif end < len(full):
            left = full[:end].rstrip().rstrip('\"\'»”’)]}').rstrip()
            if not _source_boundary_abbreviation(left):
                ambiguous = True
            elif not re.search(r'\b(?:Sr|Sra|Dr|Dra|Mr|Mrs|Ms|Prof)\.$', left, re.I):
                following = re.sub(r'^[\W_]+', '', full[end:], flags=re.UNICODE)
                if following and (following[0].isupper() or following[0].isdigit()): ambiguous = True
    bounds = [0, *sorted(stops), len(full)]
    if ambiguous and collapse_ambiguous: bounds = [0, len(full)]
    return list(zip(bounds, bounds[1:])), ambiguous


def narration_rate_target(project, batch, *, complete_scope=True):
    """Derived VO plan diagnostic; it neither changes speech nor certifies delivery."""
    result = {'protocol': 'narration-rate-target/1', 'scope': 'complete' if complete_scope else 'prefix',
              'status': 'not_applicable', 'sentences': [], 'issues': []}
    try:
        policy = narration_rate_policy(project)
    except ValueError as exc:
        result.update(status='needs_plan', issues=[str(exc)]); return result
    if policy is None: return result
    result['policy'] = policy
    if not isinstance(batch, dict) or not isinstance(batch.get('story_units'), list) or not isinstance(batch.get('segments'), list):
        result.update(status='needs_plan', issues=['BATCH_INVALID']); return result
    source_units = {u['id']: u for u in batch['story_units'] if isinstance(u, dict) and isinstance(u.get('id'), str)}
    units = {uid: unit for uid, unit in source_units.items() if unit.get('type') == 'vo'}
    segments = batch['segments']
    targets = project.get('target_episodes')
    episodes = ({str(e).zfill(2) for e in targets} if isinstance(targets, list) and targets else
                {str(s['episode']).zfill(2) for s in segments if isinstance(s, dict) and s.get('episode') is not None})
    if episodes:
        units = {uid: unit for uid, unit in units.items() if unit.get('episode') is None or str(unit['episode']).zfill(2) in episodes}
    if not units: return result
    fragments = {uid: [] for uid in units}
    decisions = {}
    elapsed = 0.0
    for seg in segments:
        if not isinstance(seg, dict) or not isinstance(seg.get('shots'), list):
            result['issues'].append('SEGMENT_INVALID'); elapsed = None; continue
        if seg.get('speech_sentence_reviews') and project.get('config', {}).get('presentation_version') == 3:
            try:
                reviewed = reviewed_ellipses(project, seg, source_units, require_decision=False)
            except SentenceProjectionError as exc:
                result['issues'].append(f'{exc.code}:{exc.where}')
            else:
                for uid, offsets in reviewed.items():
                    if uid in units:
                        decisions.setdefault(uid, {}).update(offsets)
        sid = seg.get('id')
        for index, shot in enumerate(seg['shots'], 1):
            target = str(sid) + '/shot%02d' % index
            if not isinstance(shot, dict):
                result['issues'].append('SHOT_INVALID'); elapsed = None; continue
            duration = shot.get('duration')
            duration_ok = number(duration) and duration > 0
            speeches = shot.get('speech')
            if not isinstance(speeches, list):
                result['issues'].append('SPEECH_LIST_INVALID'); speeches = []
            for sp in speeches:
                if not isinstance(sp, dict):
                    result['issues'].append('SPEECH_ITEM_INVALID'); continue
                uid = sp.get('unit_id')
                if not isinstance(uid, str) or uid not in fragments: continue
                a, b = sp.get('start'), sp.get('end')
                wa, wb = sp.get('window_start'), sp.get('window_end')
                known = elapsed is not None and duration_ok and valid_speech_window(wa, wb, duration, epsilon=1e-7)
                voices = voice_ids(sp)
                speakers = units[uid].get('speakers', [units[uid].get('speaker')])
                identity_ok = (isinstance(speakers, list) and bool(speakers) and bool(voices)
                    and all(isinstance(x, str) and x for x in speakers + voices))
                binding = shot.get('remake_binding')
                fragments[uid].append({'start': a, 'end': b, 'window_start': elapsed + wa if known else None,
                    'window_end': elapsed + wb if known else None, 'known': known,
                    'identity': (tuple(speakers), tuple(voices)) if identity_ok else None,
                    'target': target, 'segment_id': sid,
                    'source_transfer_declared': isinstance(binding, dict) and binding.get('execution_mode') == 'source_transfer'})
            if duration_ok and elapsed is not None: elapsed += duration
            else: elapsed = None
    if not complete_scope:
        units = {uid: unit for uid, unit in units.items() if fragments[uid]}
        if not units:
            result['status'] = 'pending' if not result['issues'] else 'needs_plan'
            return result
    for uid, unit in units.items():
        full = unit.get('text')
        if not isinstance(full, str) or not full.strip():
            result['issues'].append('SOURCE_TEXT_INVALID:' + uid); continue
        if not any(ch.isalnum() for ch in full):
            result['issues'].append('SOURCE_WORD_COUNT_ZERO:' + uid); continue
        ranges, ambiguous = source_sentence_ranges(full, reviewed_ellipses=decisions.get(uid))
        for start, end in ranges:
            source = full[start:end]
            count = sum(any(ch.isalnum() for ch in token) for token in source.split())
            if not count: continue
            row = {'unit_id': uid, 'source_range': [start, end], 'word_count': count,
                'window_start': None, 'window_end': None, 'seconds': None, 'seconds_per_word': None,
                'target_min': policy['min_seconds_per_word'], 'target_max': policy['max_seconds_per_word'], 'status': 'needs_plan', 'issue_codes': [],
                'targets': [], 'segment_ids': []}
            pieces = []
            significant = lambda text: any(ch.isalnum() for ch in text)
            for f in fragments[uid]:
                a, b = f['start'], f['end']
                if type(a) is not int or type(b) is not int or not 0 <= a < b <= len(full):
                    row['issue_codes'].append('SOURCE_RANGE_INVALID'); continue
                if a < end and b > start and significant(full[max(a,start):min(b,end)]):
                    if significant(full[a:min(start,b)]) or significant(full[max(end,a):b]):
                        row['issue_codes'].append('SENTENCE_WINDOW_NOT_SEPARATED')
                    pieces.append(dict(f, start=max(a,start), end=min(b,end)))
                    if f['target'] not in row['targets']: row['targets'].append(f['target'])
                    if f['segment_id'] not in row['segment_ids']: row['segment_ids'].append(f['segment_id'])
            if ambiguous: row['issue_codes'].append('SENTENCE_BOUNDARY_UNCERTAIN')
            cursor = start
            for f in pieces:
                if f['start'] < cursor or (f['start'] > cursor and (cursor != start or significant(full[cursor:f['start']]))):
                    row['issue_codes'].append('SOURCE_COVERAGE_NOT_CONTIGUOUS')
                cursor = f['end']
            covered = bool(pieces) and not significant(full[cursor:end]) and not any(
                code in row['issue_codes'] for code in ('SOURCE_COVERAGE_NOT_CONTIGUOUS', 'SENTENCE_WINDOW_NOT_SEPARATED', 'SOURCE_RANGE_INVALID'))
            if not covered:
                prefix_only = (not pieces or (pieces[0]['start'] == start and cursor < end
                    and 'SOURCE_COVERAGE_NOT_CONTIGUOUS' not in row['issue_codes']))
                if not complete_scope and prefix_only and not any(code in row['issue_codes'] for code in ('SENTENCE_WINDOW_NOT_SEPARATED', 'SOURCE_RANGE_INVALID')):
                    row['status'] = 'pending'; row['issue_codes'].append('PREFIX_INCOMPLETE')
                else: row['issue_codes'].append('SENTENCE_COVERAGE_MISSING')
            if pieces and any(not f['known'] for f in pieces): row['issue_codes'].append('SPEECH_WINDOW_MISSING_OR_INVALID')
            identities = [f['identity'] for f in pieces]
            if pieces and (None in identities or any(x != identities[0] for x in identities[1:])): row['issue_codes'].append('VOICE_IDENTITY_INCONSISTENT')
            if len(pieces) > 1 and all(f['known'] for f in pieces) and any(b['window_start'] < a['window_end'] - 1e-7 for a, b in zip(pieces, pieces[1:])):
                row['issue_codes'].append('SPEECH_WINDOW_OVERLAP_OR_REORDER')
            if row['status'] == 'pending' and any(code != 'PREFIX_INCOMPLETE' for code in row['issue_codes']):
                row['status'] = 'needs_plan'
            if covered and not row['issue_codes']:
                first, last = pieces[0]['window_start'], pieces[-1]['window_end']
                seconds = last - first; per_word = seconds / count
                row.update(window_start=first, window_end=last, seconds=seconds, seconds_per_word=per_word)
                if per_word < policy['min_seconds_per_word'] - 1e-9 or per_word > policy['max_seconds_per_word'] + 1e-9:
                    row['status'] = 'needs_modify'; row['issue_codes'].append('NARRATION_RATE_OUTSIDE_TARGET')
                    if any(f['source_transfer_declared'] for f in pieces): row['issue_codes'].append('SOURCE_TRANSFER_DECLARED_RATE_CONFLICT')
                else: row['status'] = 'clear'
            result['sentences'].append(row)
    statuses = {row['status'] for row in result['sentences']}
    result['status'] = ('needs_plan' if result['issues'] or 'needs_plan' in statuses else
                        'needs_modify' if 'needs_modify' in statuses else
                        'pending' if 'pending' in statuses else 'clear')
    return result


def planned_speech_coverage(batch):
    """Summarize declared windows only; unknown windows never become silence."""
    language_types = {'dialogue', 'offscreen', 'vo', 'os'}
    if not isinstance(batch, dict) or not isinstance(batch.get('story_units'), list):
        return {'status': 'unknown', 'reason': 'invalid_story_units'}
    units = {u['id']: u for u in batch['story_units'] if isinstance(u, dict) and isinstance(u.get('id'), str)}

    def merge(spans):
        result = []
        for a, b in sorted(spans):
            if result and a <= result[-1][1] + 1e-7:
                result[-1][1] = max(result[-1][1], b)
            else:
                result.append([a, b])
        return [[round(a, 6), round(b, 6)] for a, b in result]

    def scope(segments):
        if (not segments or any(not isinstance(s, dict) or not isinstance(s.get('shots'), list)
                or not s['shots'] for s in segments)):
            return {'status': 'unknown', 'reason': 'invalid_or_empty_scope'}
        rows = [sh for s in segments for sh in s['shots']]
        if any(not isinstance(sh, dict) or not number(sh.get('duration')) or sh['duration'] <= 0 for sh in rows):
            return {'status': 'unknown', 'reason': 'invalid_duration'}
        elapsed = 0.0
        known = {'language': [], 'vo': []}
        unknown = {'language': [], 'vo': []}
        for sh in rows:
            duration = sh['duration']
            speeches = sh.get('speech')
            if not isinstance(speeches, list):
                for kind in unknown: unknown[kind].append((elapsed, elapsed + duration))
            else:
                for sp in speeches:
                    uid = sp.get('unit_id') if isinstance(sp, dict) else None
                    unit = units.get(uid, {}) if isinstance(uid, str) else {}
                    typ = unit.get('type')
                    is_language = isinstance(typ, str) and typ in language_types
                    relevant = ['language', 'vo'] if not is_language or typ == 'vo' else ['language']
                    text = unit.get('text')
                    a, b = (sp.get('start'), sp.get('end')) if isinstance(sp, dict) else (None, None)
                    valid = (is_language and isinstance(text, str) and type(a) is int and type(b) is int
                             and 0 <= a < b <= len(text) and valid_speech_window(sp.get('window_start'), sp.get('window_end'), duration, epsilon=1e-7))
                    for kind in relevant:
                        if valid:
                            known[kind].append((elapsed + sp['window_start'], min(elapsed + sp['window_end'], elapsed + duration)))
                        else:
                            unknown[kind].append((elapsed, elapsed + duration))
            elapsed += duration
        total = round(elapsed, 6)
        used = {sp.get('unit_id') for sh in rows if isinstance(sh.get('speech'), list)
                for sp in sh['speech'] if isinstance(sp, dict) and isinstance(sp.get('unit_id'), str)}
        result = {'status': 'planned_windows_only', 'duration': total,
                  'input_sha256': hashed({'shots': [{'duration': sh['duration'], 'speech': sh.get('speech')} for sh in rows],
                                          'units': [units[uid] for uid in sorted(used) if uid in units]})}
        for kind in known:
            spans, uncertain = merge(known[kind]), merge(unknown[kind])
            occupied = merge(spans + uncertain)
            gaps, cursor = [], 0.0
            for a, b in occupied:
                if a > cursor + 1e-7: gaps.append([round(cursor, 6), a])
                cursor = max(cursor, b)
            if cursor < total - 1e-7: gaps.append([round(cursor, 6), total])
            first_known = spans[0][0] if spans else None
            earlier_unknown = any(first_known is None or a < first_known for a, _ in uncertain)
            result[kind] = {'first_known_start': first_known,
                'first_start': None if earlier_unknown else first_known,
                'first_start_status': 'unknown' if earlier_unknown else ('known' if spans else 'none_declared'),
                'covered': spans, 'unknown': uncertain,
                'uncovered': [{'start': a, 'end': b, 'position': 'whole' if a == 0 and b == total else
                               'start' if a == 0 else 'end' if b == total else 'middle'} for a, b in gaps]}
        return result

    segments = batch.get('segments')
    if not isinstance(segments, list) or not segments:
        return {'status': 'unknown', 'reason': 'invalid_segments'}
    if any(not isinstance(s, dict) or not isinstance(s.get('id'), str) or not s.get('id')
           or not isinstance(s.get('episode'), str) or not s.get('episode') for s in segments) or len({s['id'] for s in segments}) != len(segments):
        return {'status': 'unknown', 'reason': 'invalid_segment_scope'}
    episodes = list(dict.fromkeys(s['episode'] for s in segments))
    return {'status': 'planned_windows_only', 'scope': 'task_adopted_segments_only',
            'segments': [{'segment_id': s['id'], 'episode': s['episode'], **scope([s])} for s in segments],
            'episodes': [{'episode': ep, **scope([s for s in segments if s['episode'] == ep])} for ep in episodes]}


def speech_gap_findings(batch):
    """Classify planned same-source gaps, without certifying speech or grammar."""
    units={u['id']:u for u in batch.get('story_units',[])}
    windows={};elapsed=0;result=[]
    for seg in batch.get('segments',[]):
        for i,shot in enumerate(seg.get('shots',[])):
            duration=shot.get('duration')
            if not number(duration) or duration<=0:continue
            for sp in shot.get('speech',[]):
                uid=sp.get('unit_id');a,b=sp.get('start'),sp.get('end');wa,wb=sp.get('window_start'),sp.get('window_end')
                full=units.get(uid,{}).get('text','')
                if not isinstance(full,str):continue
                if (type(a)==int and type(b)==int and 0<=a<b<=len(full)
                        and number(wa) and number(wb) and 0<=wa<wb<=duration+1e-7):
                    windows.setdefault(uid,[]).append((elapsed+wa,elapsed+wb,key(seg,i),b))
            elapsed+=duration
    pauses=batch.get('speech_pauses',{})
    if not isinstance(pauses,dict):pauses={}
    for uid,spans in windows.items():
        for before,after in zip(spans,spans[1:]):
            gap=after[0]-before[1]
            if gap<=1e-6:continue
            status=source_boundary_status(units[uid]['text'],before[3])
            if status=='complete_sentence_candidate':continue
            reason=pauses.get(uid)
            if status=='mid_word_split' or status=='mid_sentence_split' and generic_sentence_reason(reason):
                code,level='UNEXPLAINED_IN_SENTENCE_GAP','error'
            elif status=='needs_human_sentence_review':
                code,level='SPEECH_GAP_SENTENCE_REVIEW_REQUIRED','warning'
            else:
                code,level='PLANNED_SOURCE_PAUSE_REQUIRES_HUMAN_CHECK','warning'
            result.append({'code':code,'where':after[2],'detail':'%s %.2fs; %s'%(uid,gap,status),'level':level})
    return result


def _ordered_speech_windows(shot, duration):
    speeches = shot.get('speech')
    if not isinstance(speeches, list):
        return None
    previous_end = -1.0
    for speech in speeches:
        if not isinstance(speech, dict) or not valid_speech_window(
                speech.get('window_start'), speech.get('window_end'), duration, previous_end, epsilon=1e-7):
            return None
        previous_end = speech['window_end']
    return speeches


def planned_narration_joins(project, batch, *, segment_id=None):
    """Locate long known gaps between adjacent complete VO sentences."""
    candidates = []
    if project.get('config', {}).get('timing_profile') not in FAST_TIMING_PROFILES:
        return {'status': 'not_applicable', 'candidates': candidates}
    if not isinstance(batch.get('story_units'), list) or not batch.get('segments') or not isinstance(batch['segments'], list):
        return {'status': 'unknown', 'candidates': candidates}

    review_over_seconds = .30
    units = {u['id']: u for u in batch['story_units'] if isinstance(u, dict) and isinstance(u.get('id'), str)}
    previous = None
    episode = None
    elapsed = 0.0
    for segment in batch['segments']:
        if (not isinstance(segment, dict) or not segment.get('episode')
                or not segment.get('id') or not isinstance(segment.get('shots'), list) or not segment['shots']):
            previous = None
            continue
        sid = segment['id']
        if segment['episode'] != episode:
            episode = segment['episode']
            previous = None
            elapsed = 0.0
        for index, shot in enumerate(segment['shots']):
            duration = shot.get('duration') if isinstance(shot, dict) else None
            if not number(duration) or duration <= 0:
                previous = None
                continue
            shot_start = elapsed
            elapsed += duration
            binding = shot.get('remake_binding', {})
            if not isinstance(binding, dict) or remake_contract.transfer(shot):
                previous = None
                continue
            speeches = _ordered_speech_windows(shot, duration)
            if speeches is None:
                previous = None
                continue
            for speech in speeches:
                uid = speech.get('unit_id')
                unit = units.get(uid, {}) if isinstance(uid, str) else {}
                speaker, voice = unit.get('speaker'), speech.get('voice_id')
                full = unit.get('text')
                start, stop = speech.get('start'), speech.get('end')
                if (unit.get('type') != 'vo' or 'speakers' in unit or 'voice_ids' in speech
                        or (unit.get('episode') is not None and str(unit['episode']).zfill(2) != str(episode).zfill(2))
                        or not all(isinstance(x, str) and x for x in (speaker, voice))
                        or not isinstance(full, str) or type(start) is not int or type(stop) is not int
                        or not 0 <= start < stop <= len(full)):
                    previous = None
                    continue
                anchor = {'segment_id': sid, 'target': key(segment, index), 'unit_id': uid}
                identity = (speaker, voice)
                if previous is not None and previous['identity'] == identity:
                    prior = previous['anchor']
                    same_unit = prior['unit_id'] == uid
                    adjacent = (start == previous['stop'] if same_unit
                                else start == 0 and previous['stop'] == len(previous['text']))
                    gap = shot_start + speech['window_start'] - previous['end']
                    if (adjacent and gap > review_over_seconds + 1e-7
                            and (segment_id is None or segment_id in (prior['segment_id'], sid))
                            and source_boundary_status(previous['text'], previous['stop'], same_unit=same_unit)
                            == 'complete_sentence_candidate'):
                        candidates.append({'episode': episode, 'gap_seconds': round(gap, 6),
                                           'cross_segment': prior['segment_id'] != sid,
                                           'previous': prior, 'next': anchor})
                previous = {'identity': identity, 'anchor': anchor, 'text': full, 'stop': stop,
                            'end': shot_start + speech['window_end']}
    return {'status': 'planned_windows_only', 'review_over_seconds': review_over_seconds, 'candidates': candidates}


def boundary_speech_context(batch):
    """Nearest actual speech on each side, across silent edge shots/segments.

    Punctuation is finite evidence, not a language-comprehension or listening pass.
    """
    units={u.get('id'):u for u in batch.get('story_units',[]) if isinstance(u,dict)}
    segments=batch.get('segments',[]);per=[]
    for seg in segments:
        heard=[]
        for i,sh in enumerate(seg.get('shots',[])):
            for sp in sh.get('speech',[]):
                if not isinstance(sp,dict):continue
                u=units.get(sp.get('unit_id'),{});a,b=sp.get('start'),sp.get('end');text=u.get('text','')
                if not isinstance(text,str) or type(a)!=int or type(b)!=int or not 0<=a<b<=len(text):continue
                row={'target':key(seg,i),'unit_id':sp['unit_id'],'speaker':u.get('speaker'),'type':u.get('type'),
                    'start':a,'end':b,'text':text[a:b],'source_text_sha256':hashed(text)}
                if 'voice_ids' in sp: row['voice_ids'] = sp['voice_ids']
                else: row['voice_id'] = sp.get('voice_id')
                if 'speakers' in u: row['speakers'] = u['speakers']
                heard.append(row)
        per.append(heard)
    result={}
    for n,seg in enumerate(segments):
        if n==0 or segments[n-1].get('episode')!=seg.get('episode'):continue
        before=next((per[j][-1] for j in range(n-1,-1,-1) if segments[j].get('episode')==seg.get('episode') and per[j]),None)
        after=next((per[j][0] for j in range(n,len(segments)) if segments[j].get('episode')==seg.get('episode') and per[j]),None)
        status='no_two_sided_speech'
        if before and after:
            status=source_boundary_status(units[before['unit_id']]['text'],before['end'],
                                          same_unit=before['unit_id']==after['unit_id'])
        result[seg['id']]={'status':status,'previous':before,'following':after,
            'scope':'source_text_punctuation_and_nearest_speech_only_not_listening_or_full_grammar'}
    return result


def sentence_boundary_subject(project,segment_id,context):
    return hashed({'project_id':project['project_id'],'segment':segment_id,'context':context,'script':project.get('sources',{}).get('script')})


def generic_sentence_reason(value):
    if not isinstance(value,str) or not value.strip():return True
    normalized=re.sub(r'[\W_]+','',value).casefold()
    generic={'pass','passed','ok','okay','done','allpass','allpassed','noissue','noissues','noproblem','noproblems',
      'na','notapplicable','sinproblemas','todocorrecto','已检查','已核对','检查完成','无异常','未见异常','一切正常'}
    return normalized in generic or bool(re.fullmatch(r'(?:已检查|已核对|检查|审阅|核对)?(?:全部|全都|均|都|已)?(?:通过|无问题|没问题|没有问题|正常|无异常)',normalized))


def validate_sentence_boundaries(project,batch,root,stage,file_check,err,warn):
    records=[];reviews=batch.get('sentence_boundary_reviews',{})
    if not isinstance(reviews,dict):err('SENTENCE_BOUNDARY_REVIEWS_INVALID');reviews={}
    for sid,context in boundary_speech_context(batch).items():
        review=reviews.get(sid,{}) if isinstance(reviews,dict) else {};status=context['status']
        valid=(isinstance(review,dict) and review.get('status')=='reviewed' and review.get('reviewer')
            and not generic_sentence_reason(review.get('reason'))
            and type(review.get('complete'))==bool
            and str(review.get('subject_sha256','')).lower()==sentence_boundary_subject(project,sid,context))
        if review and not valid:err('SENTENCE_BOUNDARY_REVIEW_INVALID_OR_STALE',sid)
        if valid:file_check(review.get('evidence'),root,sid+':sentence_boundary_review')
        if status=='mid_word_split':err('MID_SENTENCE_GENERATION_BOUNDARY',sid,'Inside a source word; review cannot waive')
        elif valid and not review['complete']:err('MID_SENTENCE_GENERATION_BOUNDARY',sid,'Current reviewer identifies unfinished sentence')
        elif valid:status='reviewed_complete_sentence'
        elif status=='mid_sentence_split':err('MID_SENTENCE_GENERATION_BOUNDARY',sid)
        elif status=='needs_human_sentence_review':
            (err if stage in ('delivery','pre_generate') else warn)('SENTENCE_BOUNDARY_REVIEW_REQUIRED',sid)
        records.append({'segment':sid,**context,'status':status,'review':review or None,'semantic_verified_by_tool':False})
    return records


def key(s,i):return s['id']+'/shot%02d'%(i+1)


def photo_signature(shot):
    p=shot.get('photography',{})
    if not isinstance(p,dict):p={}
    subjects=p.get('subject_ids')
    if isinstance(subjects,list) and all(isinstance(s,str) for s in subjects):subjects=sorted(set(subjects))
    result={k:p.get(k) for k in ('viewpoint_key','body','optics','time_mode','path_id')} | {'subject_ids':subjects,'size':shot.get('size')}
    for k in ('camera_pos','camera_angle','camera_height_m','camera_distance_m','lens_mm','aperture','dof','composition','direction','optics_direction','focus_from','focus_to'):
        if k in p:result[k]=p[k]
    if 'time_effect' in p:result['time_effect']=p['time_effect']
    if 'environment' in shot:
        env=shot['environment']
        result['environment']={k:env.get(k) for k in ('kind','resource_id')} if isinstance(env,dict) else env
    return result


def continuation_errors(previous, shot, *, source_context=None):
    """Shared declared-camera compatibility, also used before first-draft emission."""
    p, pp = shot.get('photography', {}), previous.get('photography', {})
    if not isinstance(p, dict):p={}
    if not isinstance(pp, dict):pp={}
    result = []
    pair = (source_context['pairs'].get(id(shot))
            if isinstance(source_context, MappingProxyType) else None)
    source_phase = (pair is not None and pair[0] is previous and pair[1] is shot
                    and p.get('unit_id') == pp.get('unit_id')
                    and all(p.get(k) == pp.get(k) for k in (
                        'body', 'optics', 'path_id', 'time_mode', 'direction', 'optics_direction',
                        'camera_pos', 'camera_angle', 'camera_height_m', 'camera_distance_m',
                        'lens_mm', 'aperture', 'dof', 'focus_from', 'focus_to')))
    if (p.get('unit_id') != pp.get('unit_id')
            or any(p.get(k) != pp.get(k) for k in ('body', 'optics', 'path_id'))
            or (p.get('viewpoint_key') != pp.get('viewpoint_key') and not source_phase)):
        result.append('CAMERA_UNIT_CONTINUATION_INCOMPATIBLE')
    # People may enter/leave a fixed frame without changing the camera.
    current_frame, previous_frame = photo_signature(shot), photo_signature(previous)
    current_frame.pop('subject_ids', None); previous_frame.pop('subject_ids', None)
    current_frame.pop('time_effect', None); previous_frame.pop('time_effect', None)
    if source_phase:
        current_frame.pop('viewpoint_key', None); previous_frame.pop('viewpoint_key', None)
    if p.get('body') == 'fixed' and p.get('optics') == 'none' and current_frame != previous_frame:
        result.append('STATIC_CAMERA_CONTINUATION_CHANGED_FRAME')
    return result


def adjacency_scope(shot, *, camera_context=False):
    """Derive from actual shot fields; a supplied shadow cannot override them."""
    scope = (shot.get('adjacency_scope') if camera_context else
             {k: shot.get(k) for k in ('duration', 'visible_ids', 'speech')})
    if not isinstance(scope, dict) or not number(scope.get('duration')) or scope['duration'] <= 0:
        return None
    visible, speech = scope.get('visible_ids'), scope.get('speech')
    if (not isinstance(visible, list) or any(not isinstance(x, str) or not x for x in visible)
            or len(visible) != len(set(visible)) or not isinstance(speech, list)):
        return None
    spans = []
    for sp in speech:
        if (not isinstance(sp, dict) or not isinstance(sp.get('unit_id'), str) or not sp['unit_id']
                or not voice_ids(sp) or any(not isinstance(v, str) or not v for v in voice_ids(sp))
                or type(sp.get('start')) is not int or type(sp.get('end')) is not int
                or not 0 <= sp['start'] < sp['end']
                or not valid_speech_window(sp.get('window_start'), sp.get('window_end'), scope['duration'])):
            return None
        span = {k: float(sp[k]) if k in ('window_start','window_end') else sp[k]
                for k in ('unit_id', 'start', 'end', 'window_start', 'window_end')}
        if 'voice_ids' in sp: span['voice_ids'] = list(sp['voice_ids'])
        else: span['voice_id'] = sp['voice_id']
        spans.append(span)
    return {'duration': float(scope['duration']), 'visible_ids': sorted(visible), 'speech': spans}


def adjacency_member_projection(row, *, context=False):
    """The existing pair signature's per-shot source and physical fields."""
    scope = adjacency_scope(row, camera_context=context)
    if scope is None or not scope['speech']:
        return None
    photo = photo_signature(row); photo.pop('subject_ids', None)
    for field in column_contract.NUMERIC_FIELDS:
        if not number(photo.get(field)) or photo[field] <= 0:
            return None
        photo[field] = float(photo[field])
    return {'scope': scope, 'photo': photo, 'motion': row.get('motion'),
            'angle_key': row.get('angle_key'), 'relation': row.get('photography', {}).get('relation')}


def adjacency_pair_projection(previous, shot, *, contexts=False):
    pair = [adjacency_member_projection(row, context=contexts) for row in (previous, shot)]
    return None if any(row is None for row in pair) else pair


def adjacency_pair_subject(previous, shot, *, contexts=False):
    pair = adjacency_pair_projection(previous, shot, contexts=contexts)
    return None if pair is None else hashed(pair)


def _adjacency_rows(project):
    policy = project.get('config', {}).get('camera_policy', {})
    return policy.get('adjacency_exceptions', []) if isinstance(policy, dict) else []


def _current_adjacency_row(row, project, root):
    wide = isinstance(row, dict) and any(k in row for k in ('wide_pair', 'wide_source_units', 'wide_approval_quote', 'wide_scope'))
    if wide:
        source, scope = row.get('source'), row.get('wide_scope')
        if (not isinstance(source, dict) or not isinstance(source.get('path'), str)
                or Path(source['path']).suffix.lower() not in ('.json', '.md', '.txt')
                or not isinstance(scope, dict) or not isinstance(scope.get('path'), str)
                or Path(scope['path']).suffix.lower() != '.json'):
            return False
    if (not isinstance(row, dict) or row.get('project_id') != project.get('project_id')
            or not isinstance(row.get('episode'), str) or not row['episode'].strip()
            or generic_sentence_reason(row.get('reason'))
            or not re.fullmatch('[a-fA-F0-9]{64}', str(row.get('pair_sha256', '')))
            or not _current_reset_source(row, root)):
        return False
    for role in ('script', 'names'):
        ref = project.get('sources', {}).get(role)
        if (wide and isinstance(ref, dict) and isinstance(ref.get('path'), str)
                and Path(ref['path']).suffix.lower() in ('.mp3', '.wav', '.m4a', '.aac', '.flac', '.ogg', '.opus', '.wma', '.aif', '.aiff', '.alac', '.amr')):
            return False
        if (not _current_reset_source({'source': ref}, root)
                or row.get(role + '_sha256') != ref.get('sha256')):
            return False
    return True


def _adjacency_match(previous, shot, row, project, episode, root, *, contexts=False):
    return (isinstance(row, dict) and row.get('episode') == str(episode).zfill(2)
            and shot.get('photography', {}).get('relation') == 'cut'
            and previous.get('size') == shot.get('size')
            and row.get('pair_sha256') == adjacency_pair_subject(previous, shot, contexts=contexts)
            and _current_adjacency_row(row, project, root))


def _valid_scoped_wide_pair(row, project, episode, root, units=None):
    """Optional full-wide exception, bound to the existing ordered pair approval."""
    if root is None or not _current_adjacency_row(row, project, root) or row.get('episode') != str(episode).zfill(2):
        return False
    quote = row.get('wide_approval_quote')
    denial = (r'(?:不(?:可以|可|允许|准许|批准|同意|能)|未(?:被)?(?:批准|允许|准许|同意)|禁止|不得|严禁|拒绝)'
              r'\s*(?:(?:使用|采用|拍摄|出现|添加|设置|任何|这两个)\s*){0,3}全景|'
              r'全景(?:镜头|画面)?\s*(?:不(?:可以|可|允许|准许|批准|同意|能)|未(?:被)?(?:批准|允许|准许|同意)|禁止|不得|严禁|拒绝)|'
              r'\b(?:no|never)\s+(?:\w+\s+){0,3}wide\b|'
              r'\bnot\s+(?:be\s+)?(?:allow(?:ed)?|permit(?:ted)?|authoriz(?:e|ed)|used|shown)\b[^。；;\n]{0,80}\bwide\b|'
              r'\bwide\b[^。；;\n]{0,80}\bnot\s+(?:be\s+)?(?:allow(?:ed)?|permit(?:ted)?|authoriz(?:e|ed)|used|shown)\b')
    if (not isinstance(quote, str) or not quote.strip()
            or re.search(denial, quote, re.I)
            or not re.search(r'(?:允许|同意|批准|可以|可用)[^。；;\n]{0,80}全景|'
                r'全景[^。；;\n]{0,80}(?:允许|同意|批准|可以|可用)|'
                r'(?:\ballow(?:ed)?\b|\bauthorized\b|\bmay\b|\bpermitted\b)[^。；;\n]{0,80}\bwide\b|'
                r'\bwide\b[^。；;\n]{0,80}(?:\ballowed\b|\bauthorized\b|\bmay\b|\bpermitted\b)', quote, re.I)):
        return False
    try:
        if quote not in path_of(row['source'], root).read_text(encoding='utf-8-sig'):
            return False
    except (OSError, UnicodeError, ValueError, TypeError):
        return False
    pair, source_units = row.get('wide_pair'), row.get('wide_source_units')
    if (not isinstance(pair, list) or len(pair) != 2 or any(not isinstance(p, dict) for p in pair)
            or not isinstance(source_units, list) or not source_units
            or any(not isinstance(u, str) or not u for u in source_units)
            or len(source_units) != len(set(source_units)) or hashed(pair) != row.get('pair_sha256')):
        return False
    scope_ref = row['wide_scope']
    if not _current_reset_source({'source': scope_ref}, root):
        return False
    try:
        scope = json.loads(path_of(scope_ref, root).read_text(encoding='utf-8-sig'))
    except (OSError, UnicodeError, ValueError, TypeError):
        return False
    expected = {'kind': 'scoped-wide-pair-v1', 'project_id': row['project_id'],
                'episode': row['episode'], 'script_sha256': row['script_sha256'],
                'names_sha256': row['names_sha256'],
                'approval_quote': quote, 'source_units': source_units, 'pair_sha256': row['pair_sha256']}
    if not isinstance(scope, dict) or any(scope.get(k) != v for k, v in expected.items()):
        return False
    original_source = scope.get('approval_source')
    if (not isinstance(original_source, dict) or not isinstance(original_source.get('path'), str)
            or Path(original_source['path']).suffix.lower() not in ('.json', '.md', '.txt')
            or original_source.get('sha256') != row['source'].get('sha256')):
        return False
    try:
        if (path_of(original_source, path_of(scope_ref, root).parent).resolve()
                != path_of(row['source'], root).resolve()):
            return False
    except (OSError, ValueError, TypeError):
        return False
    fingerprints = scope.get('unit_fingerprints')
    if (not isinstance(fingerprints, dict) or set(fingerprints) != set(source_units)
            or not isinstance(units, dict)
            or any(not isinstance(units.get(u), dict) or hashed(units[u]) != fingerprints[u]
                   or str(units[u].get('episode')).zfill(2) != row['episode'] for u in source_units)):
        return False
    rows = _adjacency_rows(project)
    if not isinstance(rows, list) or sum(isinstance(r, dict) and isinstance(r.get('source'), dict)
            and r['source'].get('sha256') == row['source'].get('sha256')
            and r.get('wide_approval_quote') == quote for r in rows) != 1:
        return False
    try:
        if (any(p['photo']['size'] != '全景' or p['motion'] not in column_contract.MOTIONS
                or not isinstance(p['angle_key'], str) or not p['angle_key']
                or not number(p['scope']['duration'])
                or not 0 < p['scope']['duration'] <= 3 or not p['scope']['speech'] for p in pair)
                or pair[1]['relation'] != 'cut' or pair[0]['motion'] == pair[1]['motion']
                or pair[0]['angle_key'] == pair[1]['angle_key']):
            return False
        return {sp['unit_id'] for p in pair for sp in p['scope']['speech']} == set(source_units)
    except (KeyError, TypeError):
        return False


def scoped_wide_member(project, shot, episode, root, *, context=False, units=None):
    """Only one of the two exact members can use the user's scoped wide shot."""
    if not isinstance(project, dict) or root is None or shot.get('size') != '全景':
        return False
    rows = _adjacency_rows(project)
    if not isinstance(rows, list):
        return False
    member = adjacency_member_projection(shot, context=context)
    return (member is not None and any(_valid_scoped_wide_pair(row, project, episode, root, units)
                                       and member in row['wide_pair'] for row in rows))


def adjacency_exception_errors(project, batch, root):
    rows = _adjacency_rows(project)
    if not isinstance(rows, list):
        return [('ADJACENCY_EXCEPTIONS_INVALID', '')]
    raw_units = batch.get('story_units', [])
    units = {u['id']: u for u in raw_units if isinstance(u, dict) and isinstance(u.get('id'), str)} if isinstance(raw_units, list) else {}
    if not isinstance(raw_units, list) or len(units) != len(raw_units):
        units = {}
    result = []; seen = set()
    for n, row in enumerate(rows):
        where = 'adjacency_exception:%d' % n
        if not _current_adjacency_row(row, project, root):
            result.append(('ADJACENCY_EXCEPTION_INVALID_OR_STALE', where)); continue
        token = (row['episode'], row['pair_sha256'])
        if token in seen:
            result.append(('ADJACENCY_EXCEPTION_DUPLICATE', where))
        seen.add(token)
        count = 0; previous = None; prior_episode = None
        for seg in batch.get('segments', []):
            ep = str(seg.get('episode')).zfill(2)
            if ep != prior_episode: previous = None
            for shot in seg.get('shots', []):
                if previous is not None and _adjacency_match(previous, shot, row, project, ep, root): count += 1
                previous = shot
            prior_episode = ep
        if count != 1:
            result.append(('ADJACENCY_EXCEPTION_USE_COUNT', where + ':%d' % count))
        if any(k in row for k in ('wide_pair', 'wide_source_units', 'wide_approval_quote', 'wide_scope')):
            if not _valid_scoped_wide_pair(row, project, row['episode'], root, units):
                result.append(('ADJACENCY_WIDE_PAIR_INVALID', where)); continue
            occurrences = [0, 0]
            for seg in batch.get('segments', []):
                if str(seg.get('episode')).zfill(2) != row['episode']:
                    continue
                for shot in seg.get('shots', []):
                    actual = adjacency_member_projection(shot)
                    for i, member in enumerate(row['wide_pair']):
                        if actual == member:
                            occurrences[i] += 1
            if occurrences != [1, 1]:
                result.append(('ADJACENCY_WIDE_MEMBERS_USE_COUNT', where + ':' + str(occurrences)))
    return result


def _designed_frame(shot):
    design = shot.get('shot_design')
    if not isinstance(design, dict) or remake_contract.transfer(shot) or column_contract.source_graphic(shot):
        return None
    fields = {key: design[key] for key in ('composition', 'angle', 'dutch', 'framing', 'focus') if key in design}
    view = design.get('view')
    if isinstance(view, dict):
        fields['view'] = {k: view[k] for k in ('kind', 'anchor', 'target', 'foreground') if k in view}
    return fields


def _cut_frame(shot):
    """Stable input shared by author windows, assembled shots and copy-block checks."""
    photography = shot.get('photography', {})
    keys = (*column_contract.REQUIRED_FIELDS, 'body', 'direction', 'optics',
            'optics_direction', 'focus_from', 'focus_to', 'camera_note')
    frame = dict(size=shot.get('size'), environment=shot.get('environment', {}).get('resource_id'))
    if remake_contract.transfer(shot):
        frame.update(source_camera=shot.get('camera'), source_framing=shot.get('framing'))
    else:
        frame.update({k: photography[k] for k in keys if k in photography})
        design = _designed_frame(shot)
        if design:
            frame['shot_design'] = design
    return frame


def visible_cut_subject(previous, current):
    return hashed([{'frame': _cut_frame(shot), 'purpose': shot.get('purpose'),
                    'source_fact_id': shot.get('source_fact_id'), 'cut': shot.get('transition') or
                    {'opening': '开篇', 'continue': '延续当前摄影'}.get(shot.get('photography', {}).get('relation'), '')}
                   for shot in (previous, current)])


def _cut_words(frame, *keys):
    parts = []
    for key in keys:
        value = frame.get(key)
        if isinstance(value, list):
            parts.extend(word for word in value if isinstance(word, str))
        elif isinstance(value, str):
            parts.append(value)
    # Distances and optical settings in prose cannot create a different composition.
    return re.sub(r'(?<![A-Za-z0-9])\d+(?:\.\d+)?', '#', ' '.join(parts).casefold())


def _edge(frame, *, last):
    note = _cut_words(frame, 'camera_note', 'source_camera')
    # Explicit opening/closing observations can name the two frames of a move.
    pair = re.search(r'起幅[：:]([^；;。]+)[；;。]\s*落幅[：:]([^；;。]+)', note)
    if not pair:
        pair = re.search(r'从([^；;。]+?)(?:重新取景到|移至|摇至|推至)([^；;。]+)', note)
    return pair.group(2 if last else 1).strip() if pair else ''


_CUT_DETAIL = re.compile(
    r'(?:(?:image(?:\d+|[a-z])|prop\d+|[cp]\d+|人物|演员)的?)?(?:完整的?|闭合的?)?'
    r'(?:(?P<face>脸嘴|脸部|面部|嘴部|嘴唇|双眼|眼睛|正脸|侧脸|头肩)'
    r'|(?P<hand>双手|左手|右手|手部|手指|指尖|指节|掌心)'
    r'|(?P<object>锁扣|卡面|屏幕|账页))')


def _observed_cut_composition(text):
    # Only a list of visible details and a separately excluded detail are unambiguous.
    # Unknown predicates or overlapping detail groups keep the original review path.
    if '在画外' not in text and '不入画' not in text:
        return text
    clauses = re.split(r'[，,；;。]', text.strip().rstrip('。'))
    if len(clauses) == 2:
        for visible, aside in (clauses, clauses[::-1]):
            note = re.fullmatch(r'(.+?)(?:均|都)?(?:在画外|不入画)', aside.strip())
            hidden = _CUT_DETAIL.fullmatch(note[1]) if note else None
            if hidden:
                nouns = re.sub(r'(?:同框|清晰可见|入画)$', '', visible.strip())
                observed = [_CUT_DETAIL.fullmatch(word.strip()) for word in re.split(r'[、和与及]', nouns)]
                if all(detail and detail.lastgroup != hidden.lastgroup for detail in observed):
                    return visible.strip()
    return text


def _frame_marks(frame, edge):
    # Conservative positive evidence: two clearly different framed subjects or
    # two different observed sides. Novel wording can be reviewed on this pair.
    composition = edge or _cut_words(frame, 'composition', 'source_framing')
    items = frame.get('composition')
    if not edge and isinstance(items, list) and len(items) == 2 and all(isinstance(x, str) for x in items):
        # Keep historical review quotations unless the two declared parts
        # actually form a visible insert plus a separately excluded subject.
        separated = _cut_words({'composition': '，'.join(items)}, 'composition')
        observed = _observed_cut_composition(separated)
        if observed != separated:
            composition = observed
    composition = _observed_cut_composition(composition)
    if not edge and 'shot_design' in frame:
        design = frame['shot_design']
        foreground = _cut_words(design.get('view', {}), 'foreground')
        for detail in (_cut_words(design, 'framing'), foreground):
            if detail and detail not in composition:
                composition = (composition + '，' + _observed_cut_composition(detail)).lstrip('，')
    position = _cut_words(frame, 'camera_pos', 'camera_angle', 'source_camera')
    targets = {key for key, pattern in (
        ('face', r'脸部|面部|双眼|眼睛|脸庞|头肩|侧脸|正脸|表情|眉眼|瞳孔|眼部'),
        ('hand', r'手部|双手|两只手|指尖|手指|拇指|食指|掌心|指节|手掌'),
        ('body', r'身体|上身|前臂|上臂|手臂|肩线'),
        ('device', r'手机|屏幕|显示器'),
        ('paper', r'账页|书页|纸页|登记页|报告单|卡面'),
        ('group', r'双人|两人同框|二人同框|三人同框'),
    ) if re.search(pattern, composition)}
    sides = {key for key, pattern in (
        ('front', r'正面|正前方|迎面'), ('back', r'背面|背后|正后方|肩后|越肩|过肩'),
        ('side', r'正侧|侧面'), ('above', r'顶视|正上方|鸟瞰|俯视|俯看|俯拍'), ('below', r'贴地|虫视|仰视|仰拍'), ('level', r'平视|眼平'),
    ) if re.search(pattern, position)}
    return composition, position, targets, sides


def _note_details(text):
    details = {match.lastgroup for match in _CUT_DETAIL.finditer(text)}
    details.update(re.findall(r'前景|后景|背景|轮廓|纹理|缺口|磨痕|指腹|接触处', text))
    return details


def _visible_note(frame):
    """Only positive framing observations can qualify an otherwise identical fixed insert for review."""
    if frame.get('body') != 'fixed' or frame.get('optics') != 'none':
        return ''
    note = _cut_words(frame, 'camera_note')
    clauses = re.split(r'[，,；;。]', note)
    return '，'.join(clause for clause in clauses if
        not re.search(r'画外|画框外|未|不|没有|模糊|虚化|遮住|挡住', clause)
        and _note_details(clause))


def visible_cut_errors(previous, current):
    """One public number per visible shot. Review is confined to ambiguous prose."""
    if previous is None:
        return []
    if current.get('photography', {}).get('relation') == 'continue':
        return ['VISIBLE_CUT_CONTINUE']
    before, after = _cut_frame(previous), _cut_frame(current)
    end_edge, open_edge = _edge(before, last=True), _edge(after, last=False)
    old, pos, targets, sides = _frame_marks(before, end_edge)
    new, new_pos, new_targets, new_sides = _frame_marks(after, open_edge)
    if end_edge and open_edge and end_edge == open_edge and pos == new_pos:
        return ['VISIBLE_CUT_SAME_VIEW']
    clear_ends = all(edge or (frame.get('body') == 'fixed' and frame.get('optics') == 'none')
                     for frame, edge in ((before, end_edge), (after, open_edge)))
    people = [set(re.findall(r'(?<![a-z0-9])(?:c|image)\d+(?![a-z0-9])', desc))
              for desc in (old, new)]
    reviewed_notes = None
    if old == new and pos == new_pos:
        raw_old = _cut_words(before, 'composition', 'source_framing')
        raw_new = _cut_words(after, 'composition', 'source_framing')
        if end_edge or open_edge or raw_old == raw_new or before['size'] == after['size']:
            return ['VISIBLE_CUT_SAME_VIEW']
        # The offscreen gloss was removed from at least one side. Keep genuine
        # fixed-camera framing observations available to the pair-bound reviewer.
        notes = (_visible_note(before), _visible_note(after))
        details = [_note_details(note) for note in notes]
        if not (details[0] - details[1] and details[1] - details[0]):
            return ['VISIBLE_CUT_SAME_VIEW']
        reviewed_notes = notes
    # A different actor walking through a locked composition is staging, not a cut.
    # Negated/off-screen objects do not prove an observed target.
    negative = any(re.search(r'无人|画外|不入画|不可见|看不见|未见|没有|不见|仅剩|空无', desc) for desc in (old, new))
    axes = ({'front', 'back', 'side'}, {'above', 'below', 'level'})
    viewpoint_changed = any(sides & axis and new_sides & axis and not sides & new_sides & axis
                            for axis in axes)
    scale_changed = before['size'] != after['size']
    if clear_ends and old and new and old != new and not negative and (viewpoint_changed or scale_changed) and (
            (targets and new_targets and targets.isdisjoint(new_targets))
            or (viewpoint_changed and (targets or new_targets or people[0] != people[1]))):
        return []
    review = current.get('visible_cut_review')
    if reviewed_notes:
        old, new = reviewed_notes
    elif not end_edge:
        old += ' ' + _cut_words(before, 'camera_note')
    if not reviewed_notes and not open_edge:
        new += ' ' + _cut_words(after, 'camera_note')
    if isinstance(review, dict) and review.get('pair_sha256') == visible_cut_subject(previous, current):
        end, opening, change = (review.get(k) for k in ('previous_end', 'current_open', 'visible_change'))
        if (not any(generic_review_reason(x) for x in (review.get('reviewer'), end, opening, change))
                and len(end.strip()) >= 2 and len(opening.strip()) >= 2
                and (not reviewed_notes or
                     (_note_details(end.casefold()) - details[1] and _note_details(opening.casefold()) - details[0]))
                and end != opening and end.casefold() in (old + ' ' + pos)
                and opening.casefold() in (new + ' ' + new_pos)
                and end.casefold() not in (new + ' ' + new_pos)
                and opening.casefold() not in (old + ' ' + pos)):
            return []
    return ['VISIBLE_CUT_REVIEW_REQUIRED']


def visible_cut_detail(previous, current):
    def describe(shot, last):
        frame = _cut_frame(shot)
        label = '前镜落幅' if last else '本镜起幅'
        edge = _edge(frame, last=last)
        if edge:
            return label + '「' + edge + '」'
        view = _cut_words(frame, 'composition', 'source_framing', 'camera_pos', 'camera_angle', 'source_camera')
        if 'shot_design' in frame:
            view += ' ' + _cut_words(frame['shot_design'], 'framing')
        if remake_contract.transfer(shot):
            return label + '（原片取景）「' + view + '」'
        if frame.get('body') == 'fixed' and frame.get('optics') == 'none':
            return label + '（固定取景）「' + view + '」'
        return label + '未注明，当前总体取景「' + view + '」'
    return (describe(previous, True) + ' → ' + describe(current, False) +
            '。调整本镜开幅或核这对画面。pair_sha256=' + visible_cut_subject(previous, current))


def adjacent_camera_errors(previous, shot, *, project=None, episode=None, previous_episode=None, root=None, contexts=False,
                           verified_transfer_pair=None):
    """Within-episode size/angle variation; physical camera chains are checked separately."""
    crossed_episode = previous_episode is not None and episode is not None and str(previous_episode).zfill(2) != str(episode).zfill(2)
    if prompt_presentation.distinct_shots(project) and not (crossed_episode and shot.get('photography', {}).get('relation') == 'opening'):
        errors = visible_cut_errors(previous, shot)
        if errors:
            return errors
    if crossed_episode:
        return []
    if previous is None or shot.get('photography', {}).get('relation') == 'continue':
        return []
    import visual_rhythm
    motion_problems = visual_rhythm.adjacent_motion_errors(previous, shot, project=project, episode=episode,
        previous_episode=previous_episode, root=root, verified_transfer_pair=verified_transfer_pair)
    if remake_contract.transfer(previous) or remake_contract.transfer(shot):
        return motion_problems
    if any(column_contract.source_graphic(row) and row.get('motion') == 'graphic'
           and row.get('size') == column_contract.GRAPHIC_SIZE for row in (previous, shot)):
        return []
    result = ['ADJACENT_SAME_SHOT_SIZE'] if shot.get('size') == previous.get('size') else []
    actual_frame = framing_signature(shot)
    prior_frame = framing_signature(previous)
    same_frame = (actual_frame == prior_frame if actual_frame is not None and prior_frame is not None
                  else shot.get('angle_key') == previous.get('angle_key'))
    if same_frame:
        result.append('ADJACENT_SAME_ANGLE_COMPOSITION')
    rows = _adjacency_rows(project) if isinstance(project, dict) else []
    if ('ADJACENT_SAME_SHOT_SIZE' in result and isinstance(rows, list) and root is not None
            and any(_adjacency_match(previous, shot, row, project, episode, root, contexts=contexts) for row in rows)):
        result.remove('ADJACENT_SAME_SHOT_SIZE')
    return result + motion_problems


def camera_unit_cap(project, policy, unit, limit, root, file_check, err, source_caps=None):
    context = timing_context(project)
    if context['profile'] == 'fast-narration/2':
        source_cap = (source_caps or {}).get(unit['unit_id'])
        cap = context['ordinary_max'] if source_cap is None else (min(source_cap, 1.5) if dialogue_only(project) else source_cap)
        hard_limits = [limit, context['project_shot_hard_max']]
        if source_cap is None or context['project_shot_max'] != context['absolute_max']:
            hard_limits.append(context['project_shot_max'])
        reaction = unit.get('reaction_seconds', 0)
        if source_cap is None and reaction:
            if abs(reaction - unit['seconds']) <= 1e-7:
                cap = min(cap, context['pure_reaction_max'])
            elif reaction > context['pure_reaction_max'] + 1e-7:
                err('CONTINUOUS_REACTION_TOO_LONG', unit['targets'][-1] if unit['targets'] else unit['unit_id'])
        return min([cap] + [v for v in hard_limits if number(v) and v > 0])
    if dialogue_only(project):
        hard = context['absolute_max']
        shot_hard = context['project_shot_hard_max']
        if number(shot_hard) and shot_hard > 0:
            hard = min(hard, shot_hard)
        return min(limit, hard) if number(limit) and limit > 0 else hard
    if context['profile'] == 'legacy':
        cap = min(limit, 3) if limit is not None else 3
        specific = False
        for exception in policy.get('exceptions', []) if isinstance(policy, dict) else []:
            if exception.get('unit_id') == unit['unit_id']:
                specific = True
                if (exception.get('project_id') != project['project_id'] or not number(exception.get('max_seconds')) or exception['max_seconds'] <= 0
                    or not exception.get('reason') or set(exception.get('targets', [])) != set(unit['targets'])):
                    err('CAMERA_EXCEPTION_SCOPE_INVALID', unit['unit_id'])
                else:
                    cap = min(3, exception['max_seconds']); file_check(exception.get('source'), root, 'camera_exception:' + unit['unit_id'])
        if not specific and source_caps and unit['unit_id'] in source_caps:
            cap = max(cap, source_caps[unit['unit_id']])
        return cap
    hard = min(limit, context['absolute_max']) if number(limit) and limit > 0 else context['absolute_max']
    cap = min(hard, context['ordinary_max'])
    exception = recognition_exception(project, unit['unit_id'], unit['targets'], root)
    if exception:
        cap = min(hard, exception['max_seconds'])
    if source_caps and unit['unit_id'] in source_caps:
        # Source transfer is exempt from the fast profile; a real project camera hard limit still applies.
        cap = min(limit, source_caps[unit['unit_id']]) if number(limit) and limit > 0 else source_caps[unit['unit_id']]
    return cap


def framing_signature(shot):
    """Complete declared observing frame, independent of motion or display labels."""
    p=shot.get('photography',{});env=shot.get('environment',{})
    if not isinstance(p,dict) or not isinstance(env,dict):return None
    if remake_contract.transfer(shot):return None
    if column_contract.source_graphic(shot):
        composition = p.get('composition')
        if (shot.get('size') != column_contract.GRAPHIC_SIZE or shot.get('motion') != 'graphic'
                or not isinstance(composition, list) or not composition
                or not all(isinstance(x, str) and x.strip() for x in composition)):
            return None
        return {'environment': {'kind': 'source_graphic'},
                'composition': [' '.join(x.split()).casefold() for x in composition]}
    if p.get('optics') == 'rack_focus' and any(not isinstance(p.get(k),str) or not p[k].strip()
                                         for k in ('focus_from','focus_to')):return None
    if any(not number(p.get(k)) or p[k]<=0 for k in column_contract.NUMERIC_FIELDS):return None
    for k in ('camera_pos','camera_angle','dof','composition'):
        value=p.get(k)
        if k=='composition' and isinstance(value,list):
            if not value or any(not isinstance(x,str) or not x.strip() for x in value):return None
        elif not isinstance(value,str) or not value.strip():return None
    subjects=p.get('subject_ids',[])
    if (not isinstance(subjects,list) or any(not isinstance(x,str) or not x for x in subjects)
        or env.get('kind') not in ('scene','embedded') or not isinstance(env.get('resource_id'),str)
        or not env['resource_id']):return None
    def normalized(value):
        if isinstance(value,str):return ' '.join(value.split()).casefold()
        if isinstance(value,list):return [normalized(x) for x in value]
        return value
    result={k:normalized(p[k]) for k in column_contract.REQUIRED_FIELDS}
    # Subject inventory changes are action declarations, not photographic cuts.
    result.update(environment={k:env[k] for k in ('kind','resource_id')})
    design = _designed_frame(shot)
    if design:
        result['observing_frame'] = design
    for k in ('focus_from','focus_to'):
        if k in p:result[k]=normalized(p[k])
    return result


def physical_frame_signature(shot):
    """Complete frame and actual movement; IDs and time presentation cannot create cuts."""
    frame=framing_signature(shot)
    if frame is None or column_contract.source_graphic(shot):return frame
    p=shot['photography']
    if (any(not isinstance(p.get(k),str) for k in ('body','optics','time_mode'))
            or p['body'] not in column_contract.BODY or p['optics'] not in column_contract.OPTICS
            or p['time_mode'] not in column_contract.TIME):return None
    required=(('direction',) if p['body']!='fixed' else ()) + (
        ('optics_direction',) if p['optics'] in ('zoom','dolly_zoom') else ())
    if any(not isinstance(p.get(k),str) or not p[k].strip() for k in required):return None
    frame.update(body=p['body'],optics=p['optics'])
    for k in ('direction','optics_direction'):
        if isinstance(p.get(k),str) and p[k].strip():frame[k]=' '.join(p[k].split()).casefold()
    return frame


def _current_reset_source(reset,root):
    """A reset label alone cannot erase a physically unchanged camera chain."""
    ref=reset.get('source')
    if not isinstance(ref,dict) or not ref.get('path') or not isinstance(ref.get('sha256'),str):return False
    try:
        p=path_of(ref,root)
        return p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==ref['sha256'].lower()
    except (OSError,ValueError,TypeError):return False


def body_for(motion):
    return 'fixed' if motion in ('rack_focus','zoom') else 'dolly_in' if motion=='dolly_zoom' else motion


def optics_for(motion):
    return {'rack_focus':'rack_focus','zoom':'zoom','dolly_zoom':'dolly_zoom'}.get(motion,'none')


def camera_review_subject(shot):
    p=shot.get('photography',{})
    fields={'camera':shot.get('camera'),'body':p.get('body'),'optics':p.get('optics'),'time_mode':p.get('time_mode')}
    if 'time_effect' in p:fields['time_effect']=p['time_effect']
    return hashed(fields)


def frame_transform_subject(shot,fact):
    return hashed({'source_fact':fact,'photography':photo_signature(shot),'visible_ids':shot.get('visible_ids'),'framing':shot.get('framing')})


def camera_meaning(text,actor_names=()):
    """Conservative phrase evidence, scoped to a body/optical subject; unknowns stay reviewable."""
    bodies=set();optics=set();times=set()
    actors=r'人物|角色|主体|男子|女子|乘客|(?:Image|C|A)[1-9]\d*|image[A-Za-z]+'
    if actor_names:actors+='|'+'|'.join(re.escape(n) for n in sorted(actor_names,key=len,reverse=True) if n)
    subjects=re.compile(r'摄影机|机身|机位|镜头|'+actors)
    for clause in re.split(r'[，,。；;\n]',text):
        if re.search(r'(?:机身|摄影机|机位|镜头)\s*(?:固定|不动|保持不动|静止)|(?:固定|静止)(?:机身|摄影机|机位|镜头)|\bfixed\s+camera\b',clause,re.I):bodies.add('fixed')
        optical=re.sub(r'(?:不|禁止|不要|无需|勿)(?:再)?(?:进行)?(?:变焦|移焦|切换焦点|zoom|rack\s*focus)','',clause,flags=re.I)
        if re.search(r'焦点(?:从|由).*(?:转到|转向|移到|切到|到|至)|焦点切换|移焦|rack\s*focus',optical,re.I):optics.add('rack_focus')
        if re.search(r'变焦|zoom',optical,re.I):optics.add('dolly_zoom' if re.search(r'滑动变焦|dolly\s*zoom',optical,re.I) else 'zoom')
        body_clause=re.sub(r'(?:不|勿|不要|禁止|无需)(?:摄影机|机身)?(?:再)?(?:向前)?(?:缓慢|慢速|快速)?(?:前推|推进|推近|后退|横移|横摇|环绕)','',clause)
        patterns={'dolly_in':r'推轨(?:前进)?|(?:(?:摄影机|机身).{0,15}|^(?:向前|缓慢|慢|逐渐).{0,15})(?:前推|推进|推近)|dolly\s*in',
          'dolly_out':r'拉远后退|摄影机.{0,12}(?:后退|远离)|dolly\s*out',
          'truck':r'横移|平移|truck', 'pan':r'横摇|原地摇|\bpan\b',
          'tilt':r'俯仰|仰摇|俯摇|\btilt\b','pedestal':r'机身.{0,8}(?:升起|下降)|垂直上升|垂直下降|pedestal',
          'track':r'跟拍|跟移|\btracking\b','orbit':r'环绕|弧线绕|\borbit\b',
          'handheld':r'手持晃动|handheld','whip_pan':r'甩镜|whip\s*pan','roll':r'滚转|\broll\b'}
        for family,pattern in patterns.items():
            for m in re.finditer(pattern,body_clause,re.I):
                prefix=body_clause[:m.start()]
                if re.search(r'(?:不|勿|禁止|不要|无需|不作|不做|without|no)\s*$',prefix,re.I):continue
                if family=='dolly_in' and re.search(r'变焦|zoom',clause,re.I):continue
                previous_subjects=list(subjects.finditer(prefix))
                if previous_subjects and previous_subjects[-1].group() not in ('摄影机','机身','机位','镜头'):
                    before_actor=prefix[:previous_subjects[-1].start()]
                    if not re.search(r'(?:摄影机|机身|机位|镜头).*(?:随|跟随|跟着|以|向|沿)\s*$',before_actor):continue
                bodies.add(family)
        timing=re.sub(r'(?:不使用|禁止|不用|不做|不要|无需)(?:任何)?(?:慢动作|延时|slow\s*motion|time\s*lapse)','',clause,flags=re.I)
        if re.search(r'慢动作|高速摄影|slow\s*motion',timing,re.I):times.add('slow_motion')
        if re.search(r'延时|time\s*lapse',timing,re.I):times.add('time_lapse')
    if 'whip_pan' in bodies:bodies.discard('pan')
    return {'body':sorted(bodies),'optics':sorted(optics),'time':sorted(times)}


TRIAD_FIELDS=('duration','size','motion','angle_key','camera','framing','space','picture','transition','visibility','visible_ids','state_facts','photography','source_fact_id','state_reset','environment')


def triad_subject(previous,current,following,observation_ref):
    bundle = triad_bundle(previous, current, following)
    return hashed({'previous':bundle['previous'], 'current':bundle['current'],
                   'next':bundle['following'], 'observations':observation_ref})


def triad_bundle(previous,current,following):
    """段界三联的字段快照，供 append-only 分类使用（不参与 subject 计算）。"""
    ten = any(isinstance(sh, dict) and 'shot_design' in sh for sh in (previous, current, following))
    fields = TRIAD_FIELDS + ('shot_design', 'speech', 'sfx') if ten else TRIAD_FIELDS
    def extract(sh):
        if not sh:
            return None
        facts = {key: sh.get(key) for key in fields}
        if ten and isinstance(facts['photography'], dict):
            facts['photography'] = {k:v for k,v in facts['photography'].items()
                                    if k not in ('design_review', 'unparsed_body_review', 'reason')}
        return facts
    return {'previous':extract(previous),'current':extract(current),'following':extract(following)}


def append_only_extension(base,previous,current,following):
    """当前三联相对 base 是否只是追加（字符串首尾延长），没有删除或改写。"""
    now=triad_bundle(previous,current,following)
    if not isinstance(base,dict) or set(base)!=set(now):return False
    for side in base:
        a,b=base[side],now[side]
        if (a is None)!=(b is None):return False
        if a is None:continue
        if not isinstance(a,dict) or not isinstance(b,dict) or set(a)!=set(b):return False
        for key in a:
            x,y=a[key],b[key]
            if x==y:continue
            if isinstance(x,str) and isinstance(y,str) and y.startswith(x):continue
            return False
    return True


def triad_content_subject(previous,current,following,observations):
    """V2 binds actual relevant source rows, not an unrelated whole-file note."""
    ids={sh.get('source_fact_id') for sh in (previous,current,following) if sh}
    source={'protocol':observations.get('protocol'),'project_id':observations.get('project_id'),
            'items':[row for row in observations.get('items',[]) if row.get('id') in ids]}
    return triad_subject(previous,current,following,source)


def pending_template(project,batch,root=None,names=None):
    """Blank observations, never reverse-generated visible facts or approval."""
    result={'status':'pending','project_id':project['project_id'],
      'camera_policy':{'project_id':project['project_id'],'status':'pending','max_seconds':None,'reviewer':'','reason':'','source':None},
      'observations':{'protocol':'prompt-source-facts/1','project_id':project['project_id'],'items':[
         {'id':'observation:'+key(s,i),'target':key(s,i),'status':'pending','reviewer':'','basis':'','basis_type':None,
          'evidence':None,'visible_ids':[],'people':{},'start':{},'end':{},'action_paths':[]} for s,i,sh in shots(batch)]},
      'editing':[{'segment_id':s['id'],'edit_plan':{'entry_relation':None,'first_cut_target':None,'reason':''}}
         for s in batch.get('segments',[])[1:]],
      'note':'Read actual source/design before filling facts; this template does not adopt observations or modify the task.'}
    if root is not None:
        def current_file(ref,base,where):
            if not _current_reset_source({'source':ref},base):
                raise ValueError('CURRENT_REVISION_CONTEXT_FILE_REQUIRED:'+where)
        problems=[]
        try:
            revision=revision_changes(project,batch,root,current_file,lambda *row:problems.append(row),names or {})
        except (OSError,ValueError,KeyError,TypeError,AttributeError) as exc:
            problems.append(('CURRENT_REVISION_CONTEXT_INVALID',str(exc)))
            revision={}
        result['camera_revision_context']={
            'status':'pending' if problems or not revision.get('baseline') else 'identity_resolved_not_authorized',
            'effective_baseline':revision.get('baseline'),
            'original_baseline':project.get('sources',{}).get('protection_baseline'),
            'original_compatible_targets':revision.get('original_compatible_targets',[]),
            'targets':[key(seg,i) for seg,i,shot in shots(batch)],
            'issues':problems,
            'note':'Baseline identities and targets only; obtain actual current authorization, never approve from this template.'}
    return result


def wording_review_subject(project_id,target,baseline_sha256,before,after):
    return hashed({'project_id':project_id,'target':target,'baseline_sha256':baseline_sha256.lower(),
      'before':{k:before.get(k) for k in ('camera','framing','size','motion','photography')},
      'after':{k:after.get(k) for k in ('camera','framing','size','motion','photography')}})


def _protected_speech(value):
    # Performance is editable annotation; every source, timing and voice key stays protected.
    if not isinstance(value,list):return value
    return [{k:v for k,v in item.items() if k!='performance'} if isinstance(item,dict) else item
            for item in value]


def _revision_groups(project, authorization, old_rows, new_rows, baseline, root, file_check, err):
    """Align explicitly authorized silent merges; never waive source protection."""
    def invalid(reason):
        err('REVISION_STRUCTURE_INVALID', 'change_control.structure_authorization', reason)
        return None
    if (not isinstance(authorization,dict) or authorization.get('project_id')!=project['project_id']
        or not isinstance(authorization.get('reason'),str) or not authorization['reason'].strip()
        or not isinstance(authorization.get('baseline_sha256'),str) or not isinstance(baseline.get('sha256'),str)
        or authorization.get('baseline_sha256','').lower()!=baseline['sha256'].lower()
        or not _current_reset_source(authorization,root)):
        return invalid('Current project, original baseline, reason and source are required')
    file_check(authorization['source'],root,'current_structure_authorization')
    old_keys=[key(s,i) for s,i,sh in old_rows];new_keys=[key(s,i) for s,i,sh in new_rows]
    if len(set(old_keys))!=len(old_keys) or len(set(new_keys))!=len(new_keys):
        return invalid('Duplicate actual shot targets')
    groups=authorization.get('shot_groups')
    if (not isinstance(groups,list) or any(not isinstance(g,dict) for g in groups)
        or [g.get('target') for g in groups]!=new_keys):
        return invalid('Groups must cover the complete actual new shot order')
    if any(not isinstance(g.get('sources'),list) or not g['sources']
           or any(not isinstance(t,str) for t in g['sources'])
           or not isinstance(g.get('anchor'),str) or g['anchor'] not in g['sources'] for g in groups):
        return invalid('Each group requires ordered sources and an anchor from those sources')
    if [t for g in groups for t in g['sources']]!=old_keys:
        return invalid('Groups must partition the complete original shot order exactly once')
    old={key(s,i):(s,sh) for s,i,sh in old_rows}
    new={key(s,i):(s,sh) for s,i,sh in new_rows}
    pairs=[]
    for group in groups:
        target,anchor,sources=group['target'],group['anchor'],group['sources']
        segment,_=new[target]
        environment=old[sources[0]][1].get('environment',{})
        actions=[]
        for i,source in enumerate(sources):
            source_segment,shot=old[source]
            if str(source_segment.get('episode')).zfill(2)!=str(segment.get('episode')).zfill(2):
                return invalid('A merge cannot move source shots into another episode')
            if len(sources)>1 and (any(shot.get('environment',{}).get(k)!=environment.get(k)
                                      for k in ('kind','resource_id')) or ((i or source!=anchor) and shot.get('state_reset'))):
                return invalid('A merge cannot absorb a different environment or sourced reset')
            if source!=anchor and (shot.get('speech')!=[] or shot.get('sfx')!='无'):
                return invalid('Only shots without source speech or effects may be absorbed')
            ids=shot.get('action_ids')
            if not isinstance(ids,list) or any(not isinstance(uid,str) or not uid for uid in ids):
                return invalid('Source action IDs must be explicit')
            for uid in ids:
                if uid not in actions:actions.append(uid)
        pairs.append((target,anchor,actions))
    return pairs


def revision_changes(project,batch,root,file_check,err,names,*,_seen=(),_base=None,_legacy_baseline=None):
    control=batch.get('change_control',{})
    if 'segment_replacement' in control and _base is None:
        import segment_patch
        return segment_patch.revision(__import__(__name__),project,batch,root,file_check,err,names,_seen)
    if control.get('mode')=='initial':return {'mode':'initial','camera_changes':[],'protected_unchanged':True}
    if control.get('mode')!='revision':
        err('CHANGE_CONTROL_MODE_REQUIRED');return {'mode':'unresolved','camera_changes':[],'protected_unchanged':False}
    ref=project.get('sources',{}).get('protection_baseline')
    if _base is None:
        base=read_ref(ref,root,file_check,'protection_baseline')
    else:
        ref,base=_base
        base=dict(base,protocol='prompt-protection-baseline/1')
    if not isinstance(base,dict) or base.get('protocol')!='prompt-protection-baseline/1' or base.get('project_id')!=project['project_id']:
        err('PROTECTION_BASELINE_WRONG_PROJECT_OR_PROTOCOL');return {'mode':'revision','camera_changes':[],'protected_unchanged':False}
    old_rows,new_rows=shots(base),shots(batch)
    old={key(s,i):sh for s,i,sh in old_rows};new={key(s,i):sh for s,i,sh in new_rows}
    protected=True;changes=[];wording=[];metadata=[]
    pairs=None
    if 'structure_authorization' in control:
        pairs=_revision_groups(project,control['structure_authorization'],old_rows,new_rows,ref,root,file_check,err)
        if pairs is None:protected=False
    if pairs is None:
        if list(old)!=list(new):err('PROTECTED_SHOT_ORDER_CHANGED');protected=False
        pairs=[(target,target,old[target].get('action_ids')) for target in old.keys()&new.keys()]
    for target,source_target,actions in pairs:
        a,b=old[source_target],new[target]
        for field in ('duration','speech','action_ids'):
            before_value,after_value=(actions if field=='action_ids' else a.get(field)),b.get(field)
            if field=='speech':before_value,after_value=_protected_speech(before_value),_protected_speech(after_value)
            if before_value!=after_value:err('PROTECTED_SOUND_TIMING_OR_SOURCE_CHANGED',target,field);protected=False
        changed=[f for f in ('size','motion','camera','angle_key','photography','framing','environment') if a.get(f)!=b.get(f)]
        physical=(photo_signature(a)!=photo_signature(b) or body_for(a.get('motion'))!=body_for(b.get('motion'))
                  or optics_for(a.get('motion'))!=optics_for(b.get('motion')))
        if physical:changes.append({'target':target,'fields':changed})
        elif changed:
            if a.get('camera')!=b.get('camera') or a.get('framing')!=b.get('framing'):
                actors=[entry.get('name','') for entry in names.values()]
                before_meaning=camera_meaning(a.get('camera',''),actors);after_meaning=camera_meaning(b.get('camera',''),actors)
                clear=(before_meaning==after_meaning and bool(before_meaning['body']) and a.get('framing')==b.get('framing'))
                row={'target':target,'fields':changed,'physical_signature_unchanged':True,'finite_phrase_equivalence':clear}
                if not clear:
                    review=control.get('wording_reviews',{}).get(target,{})
                    subject=wording_review_subject(project['project_id'],target,ref['sha256'],a,b)
                    subjects={subject}
                    if _legacy_baseline and target in _legacy_baseline['targets']:
                        subjects.add(wording_review_subject(project['project_id'],target,
                            _legacy_baseline['reference']['sha256'],_legacy_baseline['targets'][target],b))
                    if (review.get('project_id')!=project['project_id'] or review.get('status')!='reviewed' or not review.get('reviewer') or not review.get('reason')
                        or str(review.get('subject_sha256','')).lower() not in subjects):err('CURRENT_CAMERA_WORDING_REVIEW_REQUIRED',target)
                    else:file_check(review.get('evidence'),root,target+':wording_equivalence')
                wording.append(row)
            else:metadata.append({'target':target,'fields':changed,'physical_signature_unchanged':True})
    auth=control.get('camera_authorization',{})
    if changes:
        grant_targets=auth.get('targets') if isinstance(auth,dict) else None
        target_list=(isinstance(grant_targets,list) and all(isinstance(t,str) for t in grant_targets))
        current_basis=(isinstance(auth,dict) and auth.get('baseline_sha256','').lower()==str((ref or {}).get('sha256','')).lower())
        legacy_basis=bool(_legacy_baseline and target_list and isinstance(auth,dict)
            and auth.get('baseline_sha256','').lower()==_legacy_baseline['reference']['sha256'].lower()
            and set(r['target'] for r in changes)<=set(_legacy_baseline['targets']))
        valid=(isinstance(auth,dict) and auth.get('project_id')==project['project_id'] and auth.get('reason')
            and target_list and (current_basis or legacy_basis)
            and set(r['target'] for r in changes)<=set(grant_targets))
        if not valid:err('CURRENT_CAMERA_CHANGE_AUTHORIZATION_REQUIRED')
        else:file_check(auth.get('source'),root,'current_camera_authorization')
    return {'mode':'revision','camera_changes':sorted(changes,key=lambda r:r['target']),
      'camera_wording_changes':sorted(wording,key=lambda r:r['target']),'review_or_label_metadata_changes':sorted(metadata,key=lambda r:r['target']),
      'protected_unchanged':protected,
      'baseline':ref,'authorization':auth if changes else None,
      'structure_authorization':control.get('structure_authorization')}


def validate_contract(project,batch,names,root,stage,file_check,err,warn, *, source_timing=None):
    """Main stage gate. Returns a derived report; never writes approvals or inputs."""
    rows=shots(batch);policy=project.get('config',{}).get('camera_policy',{})
    result={'project_id':project['project_id'],'scope':'declared_text_and_evidence_only','media_verified':False,
       'camera_units':[],'editing_plan':[],'speech_boundaries':[],'source_pending':[],'direct_tail_plans':sum(s.get('continuation',{}).get('use') is True for s in batch.get('segments',[])),
       'no_direct_tail':sum(s.get('continuation',{}).get('use') is False for s in batch.get('segments',[]))}
    if stage=='plan':return result
    if source_timing is None:
        source_timing = remake_contract.verified_source_timing(project, batch, root)
    import visual_rhythm
    result['visual_rhythm'] = visual_rhythm.declared(project, batch, root, err, verified_targets=source_timing['targets'])
    for code, where in adjacency_exception_errors(project,batch,root):err(code,where)
    result['speech_boundaries']=validate_sentence_boundaries(project,batch,root,stage,file_check,err,warn)
    if (not isinstance(policy,dict) or policy.get('project_id')!=project['project_id'] or policy.get('status')!='reviewed'
        or not policy.get('reviewer') or not policy.get('reason') or not number(policy.get('max_seconds')) or policy['max_seconds']<=0):
        err('CURRENT_PROJECT_CAMERA_POLICY_REQUIRED');limit=None
    else:limit=policy['max_seconds'];file_check(policy.get('source'),root,'camera_policy')
    oref=project.get('sources',{}).get('observations');ledger=None;facts={}
    if oref:
        ledger=read_ref(oref,root,file_check,'source_observations')
        if not isinstance(ledger,dict) or ledger.get('protocol')!='prompt-source-facts/1' or ledger.get('project_id')!=project['project_id']:
            err('SOURCE_FACTS_WRONG_PROJECT_OR_PROTOCOL')
        else:
            entries=ledger.get('items',[])
            if not isinstance(entries,list):err('SOURCE_FACTS_ITEMS_INVALID')
            else:
                for row in entries:
                    if not isinstance(row,dict) or not row.get('id') or row.get('id') in facts:err('SOURCE_FACT_ID_INVALID_OR_DUPLICATE');continue
                    facts[row['id']]=row
    def source_pending(target):
        result['source_pending'].append(target)
        (err if stage=='pre_generate' else warn)('SOURCE_FRAME_OR_DESIGN_PENDING',target)
    previous=None;previous_seg=None;unit=None;seen_units=set();all_targets={key(s,i) for s,i,sh in rows}
    for idx,(seg,i,sh) in enumerate(rows):
        where=key(seg,i);fact=facts.get(sh.get('source_fact_id'));state=sh.get('state_facts',{})
        camera_reset=False;independent_opening=False
        if not isinstance(state,dict):state={}
        if not fact or fact.get('status')!='reviewed':source_pending(where)
        else:
            if fact.get('target')!=where or not fact.get('reviewer') or not fact.get('basis') or fact.get('basis_type') not in ('source_frame','adopted_design','source_script'):
                err('SOURCE_FACT_SCOPE_OR_REVIEW_INVALID',where)
            else:
                observation_base=path_of(oref,root).parent
                file_check(fact.get('evidence'),observation_base,where+':source_fact')
                if fact.get('basis_type')=='source_frame' and fact.get('evidence_role')!='source_reference':err('SOURCE_FRAME_ROLE_INVALID',where)
                visible=set(sh.get('visible_ids',[]));expected=set(fact.get('visible_ids',[]))
                crop=sh.get('frame_transform',{})
                if visible!=expected:
                    if (not isinstance(crop,dict) or crop.get('status')!='reviewed' or not crop.get('reviewer') or not crop.get('reason')
                       or crop.get('source_fact_id')!=fact['id'] or set(crop.get('visible_ids',[]))!=visible
                       or str(crop.get('subject_sha256','')).lower()!=frame_transform_subject(sh,fact)):
                        err('SOURCE_VISIBLE_SET_CONFLICT',where)
                    else:file_check(crop.get('evidence'),root,where+':reviewed_frame_transform')
                for identity,expected_person in fact.get('people',{}).items():
                    actual=state.get('people',{}).get(identity,{})
                    if identity not in names:err('SOURCE_FACT_FOREIGN_IDENTITY',where,identity)
                    for field in ('facing_entity','camera_side','world_position','depth'):
                        if field in expected_person and actual.get(field)!=expected_person[field]:err('SOURCE_ORIENTATION_OR_POSITION_CONFLICT',where,identity+':'+field)
                    for field in ('appearance_state','appearance_resource_id'):
                        if field in expected_person and actual.get(field)!=expected_person[field]:err('SOURCE_APPEARANCE_STATE_CONFLICT',where,identity+':'+field)
                    if (identity in sh.get('visible_ids',[]) and expected_person.get('appearance_resource_id')
                        and expected_person['appearance_resource_id'] not in sh.get('resource_ids',[])):
                        err('SOURCE_APPEARANCE_REFERENCE_CONFLICT',where,identity)
                paths=state.get('action_paths',[])
                for expected_path in fact.get('action_paths',[]):
                    if (not isinstance(expected_path,dict) or not expected_path.get('id') or not isinstance(expected_path.get('stages'),list)
                        or len(expected_path['stages'])<2 or any(not isinstance(x,str) or not x.strip() for x in expected_path['stages'])):
                        err('SOURCE_ACTION_PATH_INVALID',where);continue
                    validate_action_anchors(project,fact,expected_path,root,observation_base,file_check,err,where)
                    actual_paths=[p for p in paths if isinstance(p,dict) and p.get('id')==expected_path['id']] if isinstance(paths,list) else []
                    if len(actual_paths)!=1 or actual_paths[0].get('stages')!=expected_path['stages']:
                        err('SOURCE_ACTION_PROCESS_MISSING_OR_CHANGED',where,expected_path['id'])
                for phase in ('start','end'):
                    for name,value in fact.get(phase,{}).items():
                        if state.get(phase,{}).get(name)!=value:err('SOURCE_ACTION_STATE_CONFLICT',where,phase+':'+name)
        for phase in ('start','end'):
            if not isinstance(state.get(phase,{}),dict):err('STATE_PHASE_INVALID',where,phase)
        if previous is not None:
            end=previous.get('state_facts',{}).get('end',{});start=state.get('start',{})
            conflicts, missing = state_continuity_differences(end, start)
            reset=sh.get('state_reset',{})
            mode=sh.get('continuity',{}).get('mode');kind=reset.get('kind') if isinstance(reset,dict) else None
            valid_reset=(isinstance(reset,dict) and reset.get('project_id')==project['project_id'] and reset.get('reason')
                and kind in ('new_episode','ellipsis','scene_change')
                and ((kind=='new_episode' and seg['episode']!=previous_seg['episode'])
                     or (kind in ('ellipsis','scene_change') and kind==mode)))
            if reset:
                if not valid_reset:err('STATE_RESET_SCOPE_INVALID',where)
                else:file_check(reset.get('source'),root,where+':sourced_state_reset')
            if valid_reset and batch.get('construction_contract') == 'source-sound-packing/2':
                independent = (kind == 'new_episode' and i == 0 and mode == 'opening'
                               and sh.get('photography', {}).get('relation') == 'opening')
                specific = _source_reset_transition_present(sh) and (independent or mode in ('ellipsis','scene_change'))
                if not specific:err('SOURCE_RESET_TRANSITION_REQUIRED',where)
                # A source file proves provenance, not permission to restart continuous action.
                valid_reset = bool(specific and _current_reset_source(reset, root))
            camera_reset=bool(valid_reset and _current_reset_source(reset,root))
            independent_opening=bool(camera_reset and kind=='new_episode' and i==0
                and mode=='opening' and sh.get('photography',{}).get('relation')=='opening')
            if conflicts and not valid_reset:err('CONTINUOUS_ACTION_OR_PROP_STATE_JUMP',where,','.join(sorted(conflicts)))
            if missing and not valid_reset:
                err('CONTINUITY_REQUIRED_START_STATE_MISSING',where,','.join(sorted(missing)))
            if i==0:
                following=seg['shots'][1] if len(seg['shots'])>1 else (rows[idx+1][2] if idx+1<len(rows) else None)
                handoff=seg.get('continuation',{}).get('handoff',{})
                expected_subject=(triad_content_subject(previous,sh,following,ledger or {}) if handoff.get('protocol')=='prompt-triad-review/2' else triad_subject(previous,sh,following,oref))
                stale=(not isinstance(handoff,dict) or handoff.get('status')!='reviewed' or not handoff.get('reviewer') or not handoff.get('reason')
                    or str(handoff.get('subject_sha256','')).lower()!=expected_subject)
                if stale:err('BOUNDARY_TRIAD_REVIEW_REQUIRED_OR_STALE',where)
                else:
                    required=set(end) if isinstance(end,dict) and not valid_reset else set()
                    if not required<=set(handoff.get('state_keys',[])):err('BOUNDARY_REQUIRED_STATE_OMITTED',where)
                    if not required and not handoff.get('no_shared_state_basis'):err('BOUNDARY_NO_SHARED_STATE_BASIS_REQUIRED',where)
                    file_check(handoff.get('evidence'),root,where+':boundary_triad')
                edit=seg.get('continuation',{}).get('edit_plan',{})
                actual_entry=sh.get('photography',{}).get('relation')
                first_cut=next((key(seg,j) for j,q in enumerate(seg['shots']) if q.get('photography',{}).get('relation')=='cut'),None)
                if independent_opening:
                    pass  # Independent sourced episodes have no preceding entry cut to plan.
                elif (not isinstance(edit,dict) or edit.get('entry_relation') not in ('cut','continue')
                    or 'first_cut_target' not in edit or not isinstance(edit.get('reason'),str) or not edit['reason'].strip()):
                    err('BOUNDARY_EDIT_PLAN_REQUIRED',where)
                else:
                    if edit['entry_relation']!=actual_entry or edit['first_cut_target']!=first_cut:
                        err('BOUNDARY_EDIT_PLAN_MISMATCH',where)
                    compact=re.sub(r'[\s，,。；;.!！]+','',edit['reason']).lower()
                    approval=re.sub(r'[\W_]+','',edit['reason'],flags=re.UNICODE).lower()
                    if (re.fullmatch(r'(?:因为|因|为了|直接|继续|保持|沿用|使用|用了|上一段|前段|同一|机位|镜头|尾帧|衔接|延续)+',compact)
                        or compact in ('becauseofthetailframe','usethetailframe','samecamera','continue')
                        or approval in ('pass','passed','ok','done','pending','na','通过','全部通过','无问题','合格','已检查','待定','暂无')):
                        err('BOUNDARY_EDIT_PURPOSE_REQUIRED',where)
                c=seg.get('continuation',{})
                if c.get('use') is True:
                    for code in direct_tail_state_errors(previous, sh):err(code,where)
                    source=next((s for s in batch['segments'] if s['id']==c.get('from')),None)
                    source_sh=source['shots'][-1] if source and source.get('shots') else None
                    if actual_entry!='continue':err('DIRECT_TAIL_START_REQUIRES_CONTINUATION',where)
                    if source_sh:
                        a,b=photo_signature(source_sh),photo_signature(sh)
                        if any(a[k]!=b[k] for k in ('size','viewpoint_key')):
                            err('DIRECT_TAIL_START_FRAME_INCOMPATIBLE',where)
                result['editing_plan'].append({'target':where,'previous_target':key(previous_seg,len(previous_seg['shots'])-1),
                    'entry_relation':actual_entry,'first_cut_target':first_cut,'declared':edit,
                    'tail_reference_used':c.get('use') is True,
                    'preserved_state_keys':sorted(previous.get('state_facts',{}).get('end',{})),
                    'scope':'prompt_design_only_not_real_video_cut_verified'})
        p=sh.get('photography',{})
        if isinstance(p,dict) and p.get('relation') == 'cut' and not specific_transition(sh.get('transition')):
            err('TRANSITION_CONNECTION_REQUIRED',where)
        required=('unit_id','relation','viewpoint_key','subject_ids','body','optics','time_mode','path_id','reason')
        if (not isinstance(p,dict) or any(k not in p for k in required) or p.get('relation') not in ('cut','continue','opening')
            or any(not isinstance(p.get(k),str) or not p[k].strip() for k in ('unit_id','viewpoint_key','path_id','reason'))):
            err('PHOTOGRAPHIC_UNIT_REQUIRED',where);p={}
        else:
            subjects=p['subject_ids']
            if 'time_effect' in p and not column_contract.enabled(project):
                err('CAMERA_TIME_EFFECT_REQUIRES_CURRENT_COLUMNS',where)
            if (not isinstance(subjects,list) or not all(isinstance(s,str) for s in subjects)
                or len(set(subjects))!=len(subjects) or set(subjects)-set(names)):
                err('PHOTOGRAPHIC_SUBJECT_INVALID',where)
            elif set(subjects)-set(sh.get('visible_ids',[])):
                err('PHOTOGRAPHIC_SUBJECT_NOT_VISIBLE',where)
            if (p['time_mode'] not in ('normal','slow_motion','time_lapse','speed_ramp') and
                    not (p['time_mode'] is None and remake_contract.current_author_camera(project, sh, root))):
                err('CAMERA_TIME_MODE_INVALID',where)
            transition=sh.get('transition','')
            positive_cut=re.sub(r'(?:不需要|不应|不必|无须|禁止|不要|无需|勿|不)(?:再)?(?:(?:直接|硬)?(?:切换至|切至|切到|切镜|切)|反打)','',transition)
            positive_cut=re.sub(r"\b(?:do\s+not|don't|never|no)\s+(?:hard\s+cut|cut(?:\s+to)?)\b",'',positive_cut,flags=re.I)
            if p['relation']=='continue' and re.search(r'直接切|硬切|切至|切到|切换至|反打|\b(?:hard\s+cut|cut\s+to)\b',positive_cut,re.I):
                err('CONTINUE_TRANSITION_CLAIMS_CUT',where)
            positive_continue=re.sub(r'(?:不再|不要|无需|禁止|勿)(?:继续|延续)前镜','',transition)
            if p['relation']=='cut' and re.search(r'不切镜|无切镜|延续前镜|继续前镜|\bno\s+cut\b',positive_continue,re.I):
                err('CUT_TRANSITION_CLAIMS_CONTINUATION',where)
            if not column_contract.enabled(project):
                if p['body']!=body_for(sh.get('motion')) or p['optics']!=optics_for(sh.get('motion')):err('CAMERA_LAYER_DECLARATION_MISMATCH',where)
                meaning=camera_meaning(sh.get('camera',''),[row.get('name','') for row in names.values()])
                if len(meaning['body'])>1:err('CONFLICTING_CAMERA_BODY_MOTIONS',where)
                if meaning['body'] and p['body'] not in meaning['body']:err('CAMERA_TEXT_BODY_MISMATCH',where)
                if meaning['optics'] and p['optics'] not in meaning['optics']:err('CAMERA_TEXT_OPTICS_MISMATCH',where)
                if meaning['time'] and p['time_mode'] not in meaning['time']:err('CAMERA_TEXT_TIME_MISMATCH',where)
                if not meaning['body']:
                    review=p.get('unparsed_body_review',{})
                    if (not isinstance(review,dict) or review.get('status')!='reviewed' or not review.get('reviewer') or not review.get('reason')
                        or str(review.get('subject_sha256','')).lower()!=camera_review_subject(sh)):
                        (err if stage in ('delivery','pre_generate') else warn)('CAMERA_BODY_NEEDS_HUMAN_REVIEW',where)
                    else:file_check(review.get('evidence'),root,where+':camera_body_review')
            if previous is None:
                if p['relation']!='opening':err('CAMERA_UNIT_OPENING_REQUIRED',where)
            elif p['relation']=='opening' and not independent_opening:err('SEGMENT_TITLE_NOT_A_CAMERA_CUT',where)
            previous_photo=previous.get('photography') if previous is not None else None
            if not isinstance(previous_photo,dict):previous_photo={}
            same_frame=False
            if previous is not None and column_contract.enabled(project):
                physical=physical_frame_signature(sh)
                same_frame=physical is not None and physical==physical_frame_signature(previous)
            current_cut = photo_signature(sh)
            previous_cut = photo_signature(previous) if previous is not None else None
            current_cut.pop('time_effect', None)
            if previous_cut is not None:previous_cut.pop('time_effect', None)
            unchanged_cut=(previous is not None and not camera_reset
                and (current_cut==previous_cut or same_frame))
            if previous is not None and p['relation']=='continue':
                for code in continuation_errors(previous, sh, source_context=source_timing.get('_continuations')):err(code,where)
            elif previous is not None and not independent_opening:
                if p['unit_id']==previous_photo.get('unit_id') or unchanged_cut:err('CUT_WITHOUT_PHOTOGRAPHIC_CHANGE',where)
            if unit is not None and (independent_opening or p['unit_id']!=unit['unit_id']) and p['unit_id'] in seen_units:
                err('CAMERA_UNIT_REUSED_AFTER_CUT',where)
            actual_new_unit=(unit is None or independent_opening or (previous is not None and p['relation']=='cut'
                and p['unit_id']!=previous_photo.get('unit_id')
                and not unchanged_cut and p['unit_id'] not in seen_units))
            if actual_new_unit:
                seen_units.add(p['unit_id']);unit={'unit_id':p['unit_id'],'targets':[],'seconds':0.0};result['camera_units'].append(unit)
            unit['targets'].append(where)
            if number(sh.get('duration')):
                unit['seconds']+=sh['duration']
                if project.get('config', {}).get('timing_profile') == 'fast-narration/2' and pure_reaction(sh):
                    unit['reaction_seconds'] = unit.get('reaction_seconds', 0) + sh['duration']
        previous,previous_seg=sh,seg
    source_caps = (source_timing['unit_caps']
                   if timing_context(project)['profile'] in FAST_TIMING_PROFILES else
                   (remake_contract.verified_source_unit_caps(project, batch, root)
                    if any(unit['seconds'] > 3 for unit in result['camera_units']) else {}))
    for unit in result['camera_units']:
        unit['seconds']=round(unit['seconds'],9)
        cap=camera_unit_cap(project,policy,unit,limit,root,file_check,err,source_caps)
        if cap is not None and unit['seconds']>cap+1e-7:err('CONTINUOUS_CAMERA_UNIT_TOO_LONG',unit['targets'][-1],json.dumps(prompt_presentation.timing_report(unit),ensure_ascii=False))
        unit['effective_limit']=cap
    result['revision']=revision_changes(project,batch,root,file_check,err,names)
    result['camera_changed_count']=result['revision'].get('camera_changed_count',len(result['revision']['camera_changes']))
    result['all_photography_unchanged']=result['revision'].get('all_photography_unchanged',
        result['camera_changed_count']==0 if result['camera_changed_count'] is not None else None)
    claims=batch.get('public_claims',{})
    expected={'direct_tail_count':result['direct_tail_plans'],'no_direct_tail_count':result['no_direct_tail'],
      'camera_changed_count':result['camera_changed_count'],'all_photography_unchanged':result['all_photography_unchanged']}
    for field,value in claims.items():
        if field not in expected or value!=expected[field] or type(value)!=type(expected.get(field)):err('PUBLIC_CURRENT_FACT_CLAIM_WRONG',field)
    # Reference screenshots are not evidence of a generated/selected tail frame.
    for seg in batch.get('segments',[]):
        c=seg.get('continuation',{})
        if c.get('use') and c.get('status')=='adopted':
            provenance=c.get('provenance',{})
            if (provenance.get('project_id')!=project['project_id'] or provenance.get('role')!='generated_adopted_tail'
                or provenance.get('source_segment')!=c.get('from') or provenance.get('source_segment') not in {s['id'] for s in batch.get('segments',[])}):
                err('TAIL_REFERENCE_IS_NOT_GENERATED_ADOPTION',seg['id'])
            source_frame_hashes={f.get('evidence',{}).get('sha256','').lower() for f in facts.values() if f.get('basis_type')=='source_frame'}
            if str(c.get('frame',{}).get('sha256','')).lower() in source_frame_hashes:err('SOURCE_REFERENCE_CANNOT_BE_GENERATED_TAIL',seg['id'])
    return result
