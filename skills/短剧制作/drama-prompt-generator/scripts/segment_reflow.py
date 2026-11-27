"""Read-only repartition proposal. Keep source units and real camera chains intact."""
import copy
from joint_speech import speaker_ids
import math

from first_draft import (_segments_from_events, _range_text, HEADER_FIELDS,
                         _header_range_marker, _header_shots_subject)
from production_contract import boundary_speech_context
from column_contract import design_subject, source_graphic
from workflow_contract import segment_sound_context


def _header_values(seg):
    context = seg.get('header_context')
    if 'header_context' not in seg:
        if any(_header_range_marker(seg.get(field, '')) for field in HEADER_FIELDS):
            raise ValueError('SEGMENT_REFLOW_HEADER_CONTEXT_REQUIRED:' + seg['id'])
        return [{field: seg.get(field, '') for field in HEADER_FIELDS} for _ in seg['shots']]
    if (not isinstance(context, dict) or context.get('protocol') != 'shot-header-context/1'
            or context.get('shots_sha256') != _header_shots_subject(seg['shots'])
            or not isinstance(context.get('values'), list) or len(context['values']) != len(seg['shots'])
            or any(not isinstance(row, dict) or set(row) != set(HEADER_FIELDS)
                   or any(not isinstance(value, str) for value in row.values()) for row in context['values'])):
        raise ValueError('SEGMENT_REFLOW_HEADER_CONTEXT_STALE:' + seg['id'])
    events = [dict(row, shots=[shot]) for row, shot in zip(context['values'], seg['shots'])]
    if any(_range_text(events, field) != seg.get(field, '') for field in HEADER_FIELDS):
        raise ValueError('SEGMENT_REFLOW_HEADER_CONTEXT_STALE:' + seg['id'])
    return context['values']


def derive_header(seg, values):
    """Derive the lossless per-shot header from explicit author values."""
    if (not isinstance(values, list) or len(values) != len(seg.get('shots', []))
            or not values or any(not isinstance(row, dict) or set(row) != set(HEADER_FIELDS)
                or any(not isinstance(value, str) for value in row.values()) for row in values)):
        raise ValueError('SEGMENT_HEADER_VALUES_REQUIRED')
    events = [dict(row, shots=[shot]) for row, shot in zip(values, seg['shots'])]
    for field in HEADER_FIELDS:
        seg[field] = _range_text(events, field)
    seg['header_context'] = {'protocol': 'shot-header-context/1',
        'shots_sha256': _header_shots_subject(seg['shots']), 'values': copy.deepcopy(values)}
    _header_values(seg)


def propose(project, resources, batch, names):
    """Return an unreviewed candidate, never mutate or approve the input task.

    Existing source-unit membership is conservative: a repeated action reference
    can make an atom too large. The author must inspect it, not discard the link.
    """
    limit = project.get('config', {}).get('segment_max')
    if not project.get('project_id') or any(x.get('project_id') != project['project_id'] for x in (resources, batch)):
        raise ValueError('SEGMENT_REFLOW_PROJECT_MISMATCH')
    if isinstance(limit, bool) or not isinstance(limit, (int, float)) or not math.isfinite(limit) or limit <= 0:
        raise ValueError('SEGMENT_REFLOW_LIMIT_INVALID')
    segments = batch.get('segments', [])
    if not segments or len({s['id'] for s in segments}) != len(segments):
        raise ValueError('SEGMENT_REFLOW_SEGMENTS_INVALID')
    units = {u['id']: u for u in batch.get('story_units', [])}
    if not units:
        raise ValueError('SEGMENT_REFLOW_SOURCE_REQUIRED')
    from workflow_contract import actual_appearances
    oneoffs = {person for person, occurrences in actual_appearances(batch).items() if len(occurrences) == 1}
    flat, events, old_ends = [], [], set()
    opening_states, episode_anchors = {}, {}
    for seg in segments:
        if not seg.get('shots'):
            raise ValueError('SEGMENT_REFLOW_SEGMENTS_INVALID')
        episode = seg['episode']
        if episode not in episode_anchors:
            first = seg['shots'][0]
            if not source_graphic(first) and 'state_facts' not in first:
                state = seg.get('continuation', {}).get('state')
                if not isinstance(state, str) or not state.strip():
                    raise ValueError('SEGMENT_REFLOW_OPENING_STATE_REQUIRED')
                opening_states[episode] = state
            episode_anchors[episode] = False
        for n, shot in enumerate(seg['shots'], 1):
            seconds = shot.get('duration')
            if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(seconds) or seconds <= 0:
                raise ValueError('SEGMENT_REFLOW_DURATION_INVALID')
            refs = shot.get('action_ids', []) + [s['unit_id'] for s in shot.get('speech', [])]
            anchors = refs + shot.get('source_context_ids', [])
            if source_graphic(shot):
                anchors += shot['environment'].get('source_ids', [])
            if any(uid not in units for uid in anchors):
                raise ValueError('SEGMENT_REFLOW_SOURCE_UNKNOWN')
            if any(str(units[uid]['episode']).zfill(2) != str(seg['episode']).zfill(2) for uid in anchors):
                raise ValueError('SEGMENT_REFLOW_WRONG_EPISODE_SOURCE')
            episode_anchors[episode] = episode_anchors[episode] or bool(anchors)
            flat.append((seg, shot, seg['id'] + '/shot%02d' % n, refs))
            events.append(dict(episode=seg['episode'], shots=[copy.deepcopy(shot)], seconds=seconds,
                source_ids=refs, constraints=seg.get('constraints', ''),
                global_scene=seg.get('global_scene', ''), sound=seg.get('sound', '')))
        old_ends.add(len(flat))
    if not all(episode_anchors.values()):
        raise ValueError('SEGMENT_REFLOW_SOURCE_REQUIRED')
    boundary = boundary_speech_context({'story_units': list(units.values()), 'segments': [
        dict(id=str(i), episode=seg['episode'], shots=[shot]) for i, (seg, shot, _, _) in enumerate(flat)]})
    ranges, totals, start = [], [], 0
    while start < len(flat):
        stop = start + 1
        while stop < len(flat) and flat[stop][0]['episode'] == flat[start][0]['episode']:
            stop += 1
        last = {}
        for i in range(start, stop):
            for uid in flat[i][3]:
                last[uid] = i
            seg, shot, _, _ = flat[i]
            people = set(shot.get('visible_ids', []) + shot.get('visibility', {}).get('offscreen_ids', []))
            people.update(identity for s in shot.get('speech', []) for identity in speaker_ids(units[s['unit_id']]))
            for person in people & oneoffs:
                last['person:' + person] = i
        atoms, begin, close = [], start, start
        for i in range(start, stop):
            close = max([close, i] + [last[u] for u in flat[i][3]])
            shot = flat[i][1]
            people = set(shot.get('visible_ids', []) + shot.get('visibility', {}).get('offscreen_ids', []))
            people.update(identity for s in shot.get('speech', []) for identity in speaker_ids(units[s['unit_id']]))
            close = max([close] + [last['person:' + person] for person in people & oneoffs])
            if i + 1 < stop:
                next_shot = flat[i + 1][1]
                if (boundary.get(str(i + 1), {}).get('status') in ('mid_word_split', 'mid_sentence_split', 'needs_human_sentence_review')
                        or next_shot.get('photography', {}).get('relation') == 'continue'):
                    close = max(close, i + 1)
            if i == close:
                seconds = sum(events[j]['seconds'] for j in range(begin, i + 1))
                if seconds > limit + 1e-7:
                    raise ValueError('SEGMENT_REFLOW_INDIVISIBLE_CHAIN_EXCEEDS_LIMIT:' + flat[begin][2])
                atoms.append((begin, i + 1, seconds)); begin = i + 1
        # Prefer fewer segments, then fewer short segments, then original cuts.
        # The final tuple provides deterministic source-order tie-breaking.
        dp = {0: (0, 0, 0, ())}
        for end in range(1, len(atoms) + 1):
            seconds, candidates = 0.0, []
            for begin in range(end - 1, -1, -1):
                seconds += atoms[begin][2]
                if seconds > limit + 1e-7:
                    break
                prior = dp[begin]
                candidates.append((prior[0] + 1, prior[1] + int(seconds <= 10 + 1e-7),
                    prior[2] + int(begin > 0 and atoms[begin][0] not in old_ends), prior[3] + (-end,)))
            dp[end] = min(candidates)
        begin = 0
        for negative_end in dp[len(atoms)][3]:
            end = -negative_end
            ranges.append((atoms[begin][0], atoms[end - 1][1]))
            totals.append(round(sum(a[2] for a in atoms[begin:end]), 6))
            begin = end
        start = stop
    from workflow_contract import planning_items
    items, problems = planning_items(resources)
    if problems:
        raise ValueError('SEGMENT_REFLOW_RESOURCE_INVALID:' + str(problems))
    new_segments = _segments_from_events([events[a:b] for a, b in ranges], names, items, {},
                                         opening_states=opening_states)
    changed = [[s['id'], len(s['shots'])] for s in new_segments] != [[s['id'], len(s['shots'])] for s in segments]
    if changed:
        cursor = 0
        for seg in segments:
            for values in _header_values(seg):
                events[cursor].update(copy.deepcopy(values))
                cursor += 1
        new_segments = _segments_from_events([events[a:b] for a, b in ranges], names, items, {},
                                             opening_states=opening_states)
    candidate = copy.deepcopy(batch)
    mapping = {}
    for seg, (a, b) in zip(new_segments, ranges):
        # No old tailframe decision or review may silently attach to a new range.
        seg['continuation']['use'] = None
        seg['continuation']['reason'] = '段界候选：须对照实际前段末态与本段开镜逐段判断，尚未签署。'
        for n, i in enumerate(range(a, b), 1):
            mapping[flat[i][2]] = seg['id'] + '/shot%02d' % n
    if changed:
        candidate['segments'] = new_segments
        candidate['appearances'] = {'status': 'pending', 'coverage': 'unresolved', 'entities': []}
        candidate['coarse_segments'] = []
        # Keep old evidence in the original task; never re-sign it for changed ranges.
        candidate['reviews'] = {}
        candidate['sentence_boundary_reviews'] = {}
        for seg, (a, b) in zip(new_segments, ranges):
            sound = segment_sound_context(project, candidate, seg)
            for i, shot in zip(range(a, b), seg['shots']):
                old_seg, old_shot, _, _ = flat[i]
                old_sound = segment_sound_context(project, batch, old_seg)
                if (shot.get('photography', {}).get('design_review')
                        and design_subject(old_shot, items, sound_context=old_sound)
                        != design_subject(shot, items, sound_context=sound)):
                    shot['photography']['design_review'] = {'status': 'pending', 'reviewer': '',
                        'reason': '', 'subject_sha256': ''}
    else:
        candidate['segments'] = copy.deepcopy(segments)
    from production_contract import continuation_decision_context
    return {'continuation_context': continuation_decision_context(candidate['segments']),
        'status': 'SEGMENT_PLAN_NOT_REVIEWED', 'changed': changed, 'candidate': candidate,
        'shot_mapping': mapping, 'before_segments': len(segments), 'after_segments': len(new_segments),
        'durations': totals, 'quality_verified_by_tool': False}


def run(api, project_path):
    p, project, _, resources, _, batch = api.read_task(project_path)
    api.require_prompt_intake(project, p.parent)
    for segment in batch.get('segments', []):
        api.require_prompt_episode(project, segment.get('episode'))
    names = api.load(api.resolve(project['sources']['names'], p.parent))
    result = propose(project, resources, batch, names)
    result['project_id'] = project['project_id']
    result['input_sha256'] = api.snapshot(p)
    return result
