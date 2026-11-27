"""Current text-quality review coverage. Never grades creative merit or signs reviews."""
import copy
import sound_decisions
import visual_rhythm
from workflow_contract import timing_context
from shot_design import enabled as ten_columns_enabled
from production_contract import planned_speech_coverage, planned_speech_chain_timing, narration_rate_policy, narration_rate_target
from pathlib import Path
import segment_review

CRITERIA = {
    'story': '剧情表达清楚', 'shot_purpose': '镜头有用途',
    'action': '动作可以执行', 'space_state': '空间与状态连贯',
    'sound_rhythm': '声音与节奏合理：同次音效/鼓点不重起，余尾/环境/有源重复分别核，对白清楚', 'wording': '文字清楚够用'}
PROTOCOL = 'prompt-quality-review/1'
COVERAGE_PROTOCOL = 'planned-speech-coverage/1'


def reference_context(api, project, root):
    """No approved sample is required or fabricated; declared samples bind actual bytes."""
    declared = project.get('quality_reference', {'status': 'none'})
    files = []
    def collect(value):
        if isinstance(value, dict):
            if 'path' in value and 'sha256' in value:
                p = api.resolve(value, root)
                files.append({'path': str(p), 'declared': value['sha256'],
                              'actual': api.digest(p) if p.is_file() else None})
            for v in value.values(): collect(v)
        elif isinstance(value, list):
            for v in value: collect(v)
    collect(declared)
    result = {'criteria': CRITERIA, 'adopted_requirements': project.get('sources', {}).get('decision'),
              'reference': declared, 'reference_bytes': files}
    if project.get('config', {}).get('speech_coverage_contract') == COVERAGE_PROTOCOL:
        result['speech_coverage_contract'] = COVERAGE_PROTOCOL
    if project.get('config', {}).get('timing_profile') is not None:
        result['timing'] = timing_context(project)
        result['timing_camera_policy'] = copy.deepcopy(project.get('config', {}).get('camera_policy'))
        collect(project.get('config', {}).get('camera_policy'))
        result['narration_timing_policy'] = 'narration-leads-picture/1: complete natural-rate speech first; carry across shots; never shorten speech to fit picture'
    rhythm = visual_rhythm.context(project)
    if rhythm is not None:
        result['visual_rhythm'] = rhythm
    rate_policy = narration_rate_policy(project)
    if rate_policy is not None:
        result['narration_rate_policy'] = rate_policy
    return result


def template(api, project_path, targets, previous=None, reuse=False, *, rhythm=None):
    p, project, rp, resources, bp, batch = api.read_task(project_path)
    identity = api.batch_runtime.ledger_identity(api, p)
    standard = reference_context(api, project, p.parent)
    bound = project.get('config', {}).get('speech_coverage_contract') == COVERAGE_PROTOCOL
    coverage = planned_speech_coverage(batch) if bound else {}
    if rhythm is None:
        rhythm = visual_rhythm.declared(project, batch, p.parent)
    chains = planned_speech_chain_timing(batch) if project.get('config', {}).get('timing_profile') is not None else None
    rate = narration_rate_target(dict(project, _path=str(p)), batch)
    units_by_id = {u['id']: u for u in batch.get('story_units', [])}
    old = previous if isinstance(previous, dict) else {}
    same = reuse and old.get('protocol') == PROTOCOL and old.get('standard') == standard and all(old.get(k) == v for k, v in identity.items())
    old_segments = {r.get('segment_id'): r for r in old.get('segments', []) if isinstance(r, dict)}
    old_episodes = {r.get('episode'): r for r in old.get('episodes', []) if isinstance(r, dict)}
    segments, episodes, retained, recheck = [], [], [], []
    for seg in batch.get('segments', []):
        sid = seg['id']
        shot_keys = [api.shot_key(seg, i) for i, _ in enumerate(seg.get('shots', []))]
        refs = [{'target': t['target'], 'subject_sha256': t['subject_sha256']} for t in targets
                if t['target'] in ['shot:' + key for key in shot_keys]
                or any(t['target'].endswith('->' + key) for key in shot_keys)]
        unit_ids = [u['id'] for u in batch.get('story_units', []) if any(
            u['id'] in sh.get('action_ids', []) or any(sp.get('unit_id') == u['id'] for sp in sh.get('speech', []))
            for sh in seg.get('shots', []))]
        context = {'segment_id': sid, 'episode': seg.get('episode'), 'anchor_refs': refs,
                   'adopted_unit_ids': unit_ids,
                   'subject_sha256': api.object_hash({'local': api.snapshot(p, sid), 'anchors': refs, 'standard': standard})}
        if bound:
            context['speech_coverage'] = next((r for r in coverage.get('segments', []) if r['segment_id'] == sid), coverage)
            context['subject_sha256'] = api.object_hash({'subject': context['subject_sha256'], 'speech_coverage': context['speech_coverage']})
        if chains is not None:
            context['speech_chain_timing'] = {'status': chains['status'],
                'chains': [r for r in chains['chains'] if sid in r.get('segment_ids', [])]}
            context['subject_sha256'] = api.object_hash({'subject': context['subject_sha256'], 'speech_chain_timing': context['speech_chain_timing']})
        if sid in rhythm:
            context['subject_sha256'] = api.object_hash({'subject': context['subject_sha256'], 'visual_rhythm': rhythm[sid]})
        if rate.get('policy') is not None:
            context['narration_rate'] = {'policy': rate['policy'], 'sentences': [r for r in rate['sentences']
                if sid in r['segment_ids'] or not r['segment_ids'] and str(units_by_id.get(r['unit_id'], {}).get('episode')).zfill(2) == str(seg.get('episode')).zfill(2)]}
            context['subject_sha256'] = api.object_hash({'subject': context['subject_sha256'], 'narration_rate': context['narration_rate']})
        prior = old_segments.get(sid)
        if same and prior and all(prior.get(k) == v for k, v in context.items()):
            row = copy.deepcopy(prior); retained.append('segment:' + sid)
        else:
            row = dict(context, checks={k: 'pending' for k in CRITERIA}, observation='', issues=[])
            if sid in rhythm:
                row['visual_rhythm'] = visual_rhythm.pending(rhythm[sid])
            recheck.append('segment:' + sid)
        segments.append(row)
    # Order and scope are exact; a partial task never claims complete episode coverage.
    for episode in dict.fromkeys(r['episode'] for r in segments):
        rows = [r for r in segments if r['episode'] == episode]
        ids = [r['segment_id'] for r in rows]
        compare = list(dict.fromkeys([ids[0], ids[len(ids)//2], ids[-1]]))
        context = {'episode': episode, 'coverage': 'task_adopted_segments_only', 'segment_ids': ids,
                   'comparison_ids': compare, 'subject_sha256': api.object_hash({
                       'segments': [(r['segment_id'], r['subject_sha256']) for r in rows], 'standard': standard})}
        if bound:
            context['speech_coverage'] = next((r for r in coverage.get('episodes', []) if r['episode'] == episode), coverage)
            context['subject_sha256'] = api.object_hash({'subject': context['subject_sha256'], 'speech_coverage': context['speech_coverage']})
        prior = old_episodes.get(episode)
        if same and prior and all(prior.get(k) == v for k, v in context.items()):
            row = copy.deepcopy(prior); retained.append('episode:' + str(episode))
        else:
            row = dict(context, status='pending', observation='', issues=[])
            recheck.append('episode:' + str(episode))
        episodes.append(row)
    result = {'protocol': PROTOCOL, 'scope': 'prompt_text_only', **identity, 'standard': standard,
            'segments': segments, 'episodes': episodes, 'refresh': {'retained': retained, 'recheck': recheck},
            'limits': 'Coverage and current evidence only. Observations and six verdicts require actual source/text review; no automatic artistic, media or user acceptance.'}
    if sound_decisions.enabled(project):
        result['sound_decisions'] = sound_decisions.template(api, project_path, old.get('sound_decisions') if reuse else None)
    return result


def validate(api, project_path, report, targets, err, file_check, *, rhythm=None):
    """Both legacy review/1 and compact ledger/2 must carry this current layer."""
    q = report.get('quality')
    if not isinstance(q, dict): err('QUALITY_REVIEW_REQUIRED'); return
    p, project, rp, resources, bp, batch = api.read_task(project_path)
    if rhythm is None:
        rhythm = visual_rhythm.declared(project, batch, p.parent, err)
    expected = template(api, project_path, targets, rhythm=rhythm)
    for key in ('protocol', 'scope', 'project_id', 'task_identity', 'policy_fingerprint', 'standard'):
        if q.get(key) != expected[key]: err('QUALITY_CONTEXT_STALE_OR_WRONG', key)
    reference = project.get('quality_reference', {'status': 'none'})
    if not isinstance(reference, dict) or reference.get('status') not in ('none', 'adopted'):
        err('QUALITY_REFERENCE_PENDING_OR_INVALID')
    elif reference['status'] == 'none':
        if set(reference) != {'status'}: err('QUALITY_REFERENCE_NONE_HAS_ADOPTION_DATA')
    else:
        if not isinstance(reference.get('adopted_by'), str) or not reference['adopted_by'].strip() or api.generic_review_reason(reference.get('basis')):
            err('QUALITY_REFERENCE_ADOPTION_REQUIRED')
        for key in ('sample', 'adoption_evidence'):
            file_check(reference.get(key), p.parent, 'quality_reference.' + key)
    segments = {seg['id']: seg for seg in batch['segments']}
    render_project = dict(project, _path=str(p))
    for group, key, context_keys in (
        ('segments', 'segment_id', ('segment_id', 'episode', 'subject_sha256', 'anchor_refs', 'adopted_unit_ids')),
        ('episodes', 'episode', ('episode', 'coverage', 'segment_ids', 'comparison_ids', 'subject_sha256'))):
        rows = q.get(group)
        wanted = expected[group]
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows) or [r.get(key) for r in rows] != [r[key] for r in wanted]:
            err('QUALITY_COVERAGE_OR_ORDER_MISMATCH', group); continue
        for row, current in zip(rows, wanted):
            label = group + ':' + str(current[key])
            if any(row.get(k) != current[k] for k in context_keys): err('QUALITY_SUBJECT_STALE', label)
            if 'speech_coverage' in current and row.get('speech_coverage') != current['speech_coverage']:
                err('QUALITY_SUBJECT_STALE', label + ':speech_coverage')
            if 'speech_chain_timing' in current and row.get('speech_chain_timing') != current['speech_chain_timing']:
                err('QUALITY_SUBJECT_STALE', label + ':speech_chain_timing')
            if 'narration_rate' in current and row.get('narration_rate') != current['narration_rate']:
                err('QUALITY_SUBJECT_STALE', label + ':narration_rate')
            if group == 'segments':
                if current[key] in rhythm:
                    declaration = rhythm[current[key]]
                    fields = {}
                    if declaration.get('fixed_review_targets'):
                        seg = segments[current[key]]
                        try:
                            text = api.render_segment(render_project, resources, batch, seg)
                            shots = segment_review.split_shots(api, seg, text, legacy=not ten_columns_enabled(project))
                            fields = {shot['id']: shot['fields'] for shot in shots}
                        except ValueError as exc:
                            err('FIXED_CAMERA_REVIEW_TEXT_UNAVAILABLE', label + ':' + str(exc))
                    visual_rhythm.validate(api, row.get('visual_rhythm'), declaration, label, err, shot_fields=fields)
                checks = row.get('checks')
                if not isinstance(checks, dict) or set(checks) != set(CRITERIA): err('QUALITY_CRITERIA_COVERAGE_MISMATCH', label)
                elif any(v != 'pass' for v in checks.values()): err('QUALITY_SEGMENT_UNRESOLVED', label)
            elif row.get('status') != 'pass': err('QUALITY_EPISODE_READTHROUGH_UNRESOLVED', label)
            if api.generic_review_reason(row.get('observation')): err('QUALITY_OBSERVATION_REQUIRED', label)
            # Open/opaque issue data cannot be laundered by pass. Keep history in the same file.
            issues = row.get('issues')
            if not isinstance(issues, list) or any(not isinstance(i, dict) or i.get('status') != 'resolved'
                or api.generic_review_reason(i.get('resolution')) for i in issues): err('QUALITY_ISSUES_UNRESOLVED', label)
