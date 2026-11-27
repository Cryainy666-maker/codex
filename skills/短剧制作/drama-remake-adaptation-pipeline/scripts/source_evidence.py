#!/usr/bin/env python3
"""Explicit source-video evidence preparation and read-only coverage validation."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
from fractions import Fraction


def fail(code):
    raise ValueError(code)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def ref(path):
    path = Path(path).resolve()
    return {'path': str(path), 'sha256': digest(path)}


def valid_ref(item, base):
    if (not isinstance(item, dict) or not isinstance(item.get('path'), str) or not item['path']
            or not re.fullmatch(r'[0-9a-fA-F]{64}', str(item.get('sha256', '')))):
        fail('SOURCE_EVIDENCE_REF_INVALID')
    p = Path(item['path'])
    p = (p if p.is_absolute() else Path(base) / p).resolve()
    if not p.is_file() or digest(p) != item['sha256'].lower():
        fail('SOURCE_EVIDENCE_REF_MISSING_OR_CHANGED')
    return p


def key(path):
    stat = Path(path).stat()
    return (stat.st_dev, stat.st_ino) if stat.st_ino else os.path.normcase(str(Path(path).resolve()))


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def run(command):
    try:
        env = dict(os.environ, PYTHONUTF8='1')
        result = subprocess.run([str(x) for x in command], capture_output=True, text=True,
                                encoding='utf-8', errors='replace', timeout=1800, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError('SOURCE_EVIDENCE_TOOL_FAILED: ' + str(exc)) from exc
    if result.returncode:
        fail('SOURCE_EVIDENCE_TOOL_FAILED: ' + result.stderr[-2000:])
    return result.stdout


def probe_video(path, ffmpeg_skill=None):
    """Read the actual video stream; seek its tail only when stream duration is absent."""
    try:
        data = json.loads(run(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
            '-show_entries', 'stream=time_base,start_time,duration,nb_frames,avg_frame_rate,r_frame_rate:'
            'format=start_time,duration', '-of', 'json', path]))
        stream = data['streams'][0]
        time_base = float(Fraction(stream['time_base']))
        first = float(stream.get('start_time') or 0)
        raw_duration = stream.get('duration')
        if raw_duration not in (None, 'N/A'):
            duration, basis = float(raw_duration), 'video_stream_duration'
        else:
            fmt = data['format']
            estimate = float(fmt['duration']) + float(fmt.get('start_time') or 0)
            seek = max(first, estimate - 15)
            tail = json.loads(run(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                '-read_intervals', f'{seek}%', '-show_entries',
                'frame=best_effort_timestamp_time,pkt_duration_time,duration_time', '-of', 'json', path]))['frames']
            last = tail[-1]
            last_duration = float(last.get('duration_time') or last.get('pkt_duration_time'))
            duration = float(last['best_effort_timestamp_time']) + last_duration - first
            if not math.isfinite(last_duration) or last_duration <= 0:
                fail('SOURCE_EVIDENCE_TIMESTAMPS_INVALID')
            basis = 'decoded_tail_pts'
        if not math.isfinite(duration) or duration <= 0 or not math.isfinite(first) or time_base <= 0:
            fail('SOURCE_EVIDENCE_TIMESTAMPS_INVALID')
        return {'first_pts': first, 'duration': duration, 'duration_basis': basis,
                'time_base': stream['time_base'], 'avg_frame_rate': stream.get('avg_frame_rate'),
                'r_frame_rate': stream.get('r_frame_rate')}
    except (KeyError, IndexError, TypeError, ValueError, OverflowError, ZeroDivisionError, json.JSONDecodeError) as exc:
        raise ValueError('SOURCE_EVIDENCE_TIMESTAMPS_INVALID') from exc


def coverage(intervals, exclusions, metadata):
    """Validate continuous source time, allowing only timestamp rounding, not a whole frame."""
    duration = metadata['duration']
    eps = max(0.000001, min(float(Fraction(metadata['time_base'])) / 2, 0.0001))
    spans = []
    for start, end in intervals + exclusions:
        if not number(start) or not number(end) or start < -eps or end <= start or end > duration + eps:
            fail('SOURCE_EVIDENCE_INTERVAL_INVALID')
        spans.append((start, end))
    spans.sort()
    if not spans:
        fail('SOURCE_EVIDENCE_COVERAGE_MISSING')
    cursor = 0.0
    for start, end in spans:
        if start > cursor + eps:
            fail('SOURCE_EVIDENCE_COVERAGE_GAP')
        if start < cursor - eps:
            fail('SOURCE_EVIDENCE_COVERAGE_OVERLAP')
        cursor = end
    if cursor < duration - eps:
        fail('SOURCE_EVIDENCE_COVERAGE_GAP')
    return eps


def shots_by_video(mapping, map_path):
    grouped = {}
    entries = mapping.get('entries')
    if not isinstance(entries, list):
        fail('SOURCE_EVIDENCE_SHOTS_INVALID')
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get('source_shots', []), list):
            fail('SOURCE_EVIDENCE_SHOTS_INVALID')
        for shot in entry.get('source_shots', []):
            if not isinstance(shot, dict) or not isinstance(shot.get('id'), str) or not shot['id']:
                fail('SOURCE_EVIDENCE_SHOTS_INVALID')
            p = valid_ref(shot.get('video'), Path(map_path).parent)
            grouped.setdefault(key(p), {'path': p, 'shots': []})['shots'].append(shot)
    return grouped


def validate_source_evidence(mapping, map_path, *, project_id=None, expected_videos=None, required=False):
    evidence_ref = mapping.get('source_evidence')
    if evidence_ref is None:
        if required:
            fail('SOURCE_EVIDENCE_REQUIRED')
        return {'status': 'LEGACY_UNVERIFIED', 'coverage_verified': False, 'files': []}
    evidence_path = valid_ref(evidence_ref, Path(map_path).parent)
    try:
        data = json.loads(evidence_path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError('SOURCE_EVIDENCE_JSON_INVALID') from exc
    if (not isinstance(data, dict) or data.get('protocol') != 'remake-source-evidence/1'
            or not isinstance(data.get('project_id'), str) or not data['project_id']
            or data['project_id'] != mapping.get('project_id')
            or (project_id is not None and data['project_id'] != project_id)
            or not isinstance(data.get('videos'), list) or not data['videos']):
        fail('SOURCE_EVIDENCE_PROTOCOL_OR_PROJECT_INVALID')
    grouped = shots_by_video(mapping, map_path)
    files = {str(evidence_path)}
    for entry in mapping['entries']:
        for shot in entry.get('source_shots', []):
            files.add(str(valid_ref(shot['video'], Path(map_path).parent)))
    if expected_videos is not None:
        if not isinstance(expected_videos, list) or not expected_videos:
            fail('SOURCE_EVIDENCE_EXPECTED_VIDEOS_INVALID')
        expected = [key(valid_ref(item, Path(map_path).parent)) for item in expected_videos]
        if len(set(expected)) != len(expected):
            fail('SOURCE_EVIDENCE_VIDEO_DUPLICATE')
    else:
        expected = list(grouped)
    seen = set()
    summaries = []
    for item in data['videos']:
        if not isinstance(item, dict):
            fail('SOURCE_EVIDENCE_VIDEO_INVALID')
        p = valid_ref(item.get('video'), evidence_path.parent)
        files.add(str(p))
        k = key(p)
        if k in seen:
            fail('SOURCE_EVIDENCE_VIDEO_DUPLICATE')
        seen.add(k)
        if k not in expected:
            fail('SOURCE_EVIDENCE_VIDEO_SET_MISMATCH')
        video_shots = grouped.get(k, {}).get('shots', [])
        meta = probe_video(p)
        if item.get('probe') != meta:
            fail('SOURCE_EVIDENCE_PROBE_CHANGED')
        files.add(str(valid_ref(item.get('probe_report'), evidence_path.parent)))
        artifacts = item.get('artifacts')
        if not isinstance(artifacts, list) or not artifacts:
            fail('SOURCE_EVIDENCE_ARTIFACTS_REQUIRED')
        for artifact in artifacts:
            if not isinstance(artifact, dict) or artifact.get('kind') not in ('scene_candidates', 'contact_sheet', 'selected_clip'):
                fail('SOURCE_EVIDENCE_ARTIFACT_INVALID')
            files.add(str(valid_ref(artifact.get('file'), evidence_path.parent)))
        if not any(a['kind'] == 'contact_sheet' for a in artifacts) or (video_shots and not any(a['kind'] == 'selected_clip' for a in artifacts)):
            fail('SOURCE_EVIDENCE_ARTIFACTS_REQUIRED')
        selected = [(a.get('source_shot_id'), a.get('start'), a.get('end')) for a in artifacts if a['kind'] == 'selected_clip']
        shot_positions = [(s.get('id'), s.get('start'), s.get('end')) for s in video_shots]
        if any(not isinstance(sid, str) or not number(start) or not number(end) for sid, start, end in selected + shot_positions):
            fail('SOURCE_EVIDENCE_INTERVAL_INVALID')
        if len(set(selected)) != len(selected) or any(value not in shot_positions for value in selected):
            fail('SOURCE_EVIDENCE_SELECTED_CLIPS_MISMATCH')
        excluded = item.get('exclusions', [])
        if not isinstance(excluded, list):
            fail('SOURCE_EVIDENCE_EXCLUSIONS_INVALID')
        intervals = []
        for exclusion in excluded:
            if not isinstance(exclusion, dict) or not isinstance(exclusion.get('reason'), str) or not exclusion['reason'].strip():
                fail('SOURCE_EVIDENCE_EXCLUSIONS_INVALID')
            files.add(str(valid_ref(exclusion.get('decision'), evidence_path.parent)))
            intervals.append((exclusion.get('start'), exclusion.get('end')))
        shots = video_shots
        eps = coverage([(s.get('start'), s.get('end')) for s in shots], intervals, meta)
        summaries.append({'video': str(p), 'duration': meta['duration'], 'duration_basis': meta['duration_basis'],
                          'shot_count': len(shots), 'exclusion_count': len(excluded), 'rounding_tolerance': eps})
    if seen != set(expected) or not set(grouped) <= seen:
        fail('SOURCE_EVIDENCE_VIDEO_SET_MISMATCH')
    return {'status': 'PASS', 'coverage_verified': True, 'content_review_performed': False,
            'videos': summaries, 'files': sorted(files)}


def prepare(map_path, out, skill_scripts, shot_ids=None, extra_videos=None):
    map_path, out, skill_scripts = Path(map_path).resolve(), Path(out).resolve(), Path(skill_scripts).resolve()
    mapping = json.loads(map_path.read_text(encoding='utf-8'))
    if mapping.get('protocol') != 'remake-source-map/1' or not mapping.get('project_id'):
        fail('SOURCE_EVIDENCE_MAP_INVALID')
    grouped = shots_by_video(mapping, map_path)
    for raw in extra_videos or []:
        p = Path(raw).resolve()
        if not p.is_file():
            fail('SOURCE_EVIDENCE_REF_MISSING_OR_CHANGED')
        grouped.setdefault(key(p), {'path': p, 'shots': []})
    if not grouped:
        fail('SOURCE_EVIDENCE_SHOTS_INVALID')
    selected_ids = set(shot_ids or [])
    if selected_ids and selected_ids != {s['id'] for item in grouped.values() for s in item['shots'] if s['id'] in selected_ids}:
        fail('SOURCE_EVIDENCE_SELECTED_SHOT_UNKNOWN')
    if selected_ids and any(item['shots'] and not any(s['id'] in selected_ids for s in item['shots']) for item in grouped.values()):
        fail('SOURCE_EVIDENCE_SELECTED_SHOT_PER_VIDEO_REQUIRED')
    if out.exists():
        fail('SOURCE_EVIDENCE_OUTPUT_EXISTS')
    # A fresh directory cannot contain or replace an existing input or accepted result.
    out.mkdir(parents=True, exist_ok=False)
    videos = []
    for index, value in enumerate(grouped.values(), 1):
        p = value['path']; prefix = f'video-{index:03d}'
        meta = probe_video(p)
        probe_output = run([sys.executable, skill_scripts / 'probe.py', p])
        probe_path = out / f'{prefix}-probe.json'; probe_path.write_text(probe_output, encoding='utf-8')
        scene_path = out / f'{prefix}-scene-candidates.json'
        scene_path.write_text(run([sys.executable, skill_scripts / 'scenes.py', p, '--json']), encoding='utf-8')
        sheet = out / f'{prefix}-contact.png'
        run([sys.executable, skill_scripts / 'look.py', p, '--tiles', '4x3', '--no-timecode', '-o', sheet, '--json'])
        artifacts = [{'kind': 'scene_candidates', 'file': ref(scene_path)}, {'kind': 'contact_sheet', 'file': ref(sheet)}]
        selected_shots = [s for s in value['shots'] if s['id'] in selected_ids] if selected_ids else value['shots'][:1]
        for n, shot in enumerate(selected_shots, 1):
            start, end = shot.get('start'), shot.get('end')
            if not number(start) or not number(end) or start < 0 or end <= start or end > meta['duration'] + 0.0001:
                fail('SOURCE_EVIDENCE_INTERVAL_INVALID')
            clip = out / f'{prefix}-selected-{n:04d}.mp4'
            run([sys.executable, skill_scripts / 'cut.py', p, '--start', start, '--end', end,
                 '--accurate', '-o', clip, '--json'])
            artifacts.append({'kind': 'selected_clip', 'source_shot_id': shot['id'], 'start': start, 'end': end, 'file': ref(clip)})
        videos.append({'video': ref(p), 'probe': meta, 'probe_report': ref(probe_path), 'artifacts': artifacts, 'exclusions': []})
    evidence = out / 'source-evidence.json'
    evidence.write_text(json.dumps({'protocol': 'remake-source-evidence/1', 'project_id': mapping['project_id'],
                                    'videos': videos}, ensure_ascii=False, indent=2), encoding='utf-8')
    return {'source_evidence': ref(evidence), 'reviewed': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['prepare'])
    parser.add_argument('--map', required=True)
    parser.add_argument('--work', required=True, help='existing task work directory')
    parser.add_argument('--version', required=True, help='new version directory name within work')
    parser.add_argument('--shot-id', action='append', help='source shot to extract; repeat for more (default first per video)')
    parser.add_argument('--video', action='append', help='additional actual source video without mapped shots; repeatable')
    parser.add_argument('--ffmpeg-skill-scripts', required=True)
    args = parser.parse_args()
    try:
        work = Path(args.work).resolve()
        if not work.is_dir() or not re.fullmatch(r'[\w.-]+', args.version) or args.version in ('.', '..'):
            fail('SOURCE_EVIDENCE_WORK_OR_VERSION_INVALID')
        print(json.dumps(prepare(args.map, work / args.version, args.ffmpeg_skill_scripts, args.shot_id, args.video), ensure_ascii=False, indent=2))
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
