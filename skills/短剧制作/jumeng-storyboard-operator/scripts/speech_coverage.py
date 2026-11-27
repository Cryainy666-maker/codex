"""Summarize existing ASR estimates against the same, locally verified media."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def diagnose(segments, duration, asr_known):
    result = {'status': 'PENDING_REVIEW', 'first_speech_seconds': None,
              'first_vo_seconds': None, 'first_vo_status': 'UNKNOWN_ACTUAL_VOICE_TYPE_MAPPING',
              'recognized_seconds': None, 'recognized_fraction': None,
              'unrecognized_intervals': None, 'warnings': []}
    if not asr_known or not isinstance(segments, list):
        result['status'] = 'UNKNOWN_ASR'
        return result
    if not number(duration) or duration <= 0:
        result['status'] = 'UNKNOWN_ACTUAL_DURATION'
        return result
    spans = []
    for index, segment in enumerate(segments):
        if not isinstance(segment, dict):
            result['status'] = 'UNKNOWN_ASR_INTERVALS'
            return result
        start, end = segment.get('start'), segment.get('end')
        if not number(start) or not number(end) or start >= end:
            result['status'] = 'UNKNOWN_ASR_INTERVALS'
            return result
        if start < 0 or end > duration:
            result['warnings'].append({'segment_index': index, 'issue': 'OUTSIDE_MEDIA_CLIPPED',
                                       'original': [start, end]})
        start, end = max(0, start), min(duration, end)
        if start < end:
            spans.append((start, end, segment))
    spans.sort(key=lambda row: (row[0], row[1]))
    if spans:
        result['first_speech_seconds'] = round(spans[0][0], 6)
        # An earlier unclassified segment makes the first actual VO unknowable.
        for start, _, segment in spans:
            kind = segment.get('actual_speech_type')
            evidence = segment.get('actual_speech_type_evidence')
            if kind not in ('VO', 'dialogue') or not isinstance(evidence, str) or not evidence.strip():
                break
            if kind == 'VO' and all(s.get('actual_speech_type') in ('VO', 'dialogue')
                                    and isinstance(s.get('actual_speech_type_evidence'), str)
                                    and s['actual_speech_type_evidence'].strip()
                                    for a, _, s in spans if a <= start):
                result['first_vo_seconds'] = round(start, 6)
                result['first_vo_status'] = 'MAPPED_ESTIMATE_NOT_LISTENING_PROOF'
                break
        else:
            result['first_vo_status'] = 'NO_VO_IN_MAPPED_ASR_SEGMENTS'
    merged = []
    for start, end, _ in spans:
        if merged and start <= merged[-1][1] + 1e-9:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    gaps, cursor = [], 0.0
    for start, end in merged:
        if start > cursor + 1e-9:
            gaps.append({'position': 'start' if cursor == 0 else 'middle',
                         'start': round(cursor, 6), 'end': round(start, 6),
                         'duration': round(start - cursor, 6)})
        cursor = end
    if cursor < duration - 1e-9:
        gaps.append({'position': 'entire' if not merged else 'end', 'start': round(cursor, 6),
                     'end': round(duration, 6), 'duration': round(duration - cursor, 6)})
    covered = sum(end - start for start, end in merged)
    result.update(recognized_seconds=round(covered, 6), recognized_fraction=round(covered / duration, 6),
                  unrecognized_intervals=gaps)
    return result


def inspect(report_path, ffprobe):
    report_hash = digest(report_path)
    report = json.loads(report_path.read_text(encoding='utf-8'))
    media = Path(report['source']).resolve(strict=True)
    before = digest(media)
    if not report.get('source_sha256') or before.lower() != report['source_sha256'].lower():
        raise ValueError('ASR report and current media hash do not match')
    probe = json.loads(subprocess.run([str(ffprobe), '-v', 'error', '-show_streams', '-show_format',
                                      '-of', 'json', str(media)], check=True, capture_output=True,
                                     timeout=30).stdout)
    fmt = probe.get('format', {})
    audio = [s for s in probe.get('streams', []) if s.get('codec_type') == 'audio']
    def probe_number(value):
        try:
            parsed = float(value)
            return parsed if math.isfinite(parsed) else None
        except (ValueError, TypeError):
            return None
    duration = probe_number(fmt.get('duration'))
    if duration is not None and duration <= 0:
        duration = None
    start = probe_number(fmt.get('start_time'))
    audio_start = probe_number(audio[0].get('start_time')) if audio else None
    if digest(media) != before or digest(report_path) != report_hash:
        raise ValueError('Input changed during inspection')
    known = report.get('status') == 'ASR_ONLY_NOT_EAR_LISTENED'
    diagnosis = diagnose(report.get('segments'), duration, known)
    decoded = report.get('decoded_duration_seconds')
    settings = report.get('settings')
    origin = settings.get('time_origin') if isinstance(settings, dict) else None
    if (known and isinstance(report.get('segments'), list) and duration is not None and
            (start is None or abs(start) > 1e-6 or audio_start is None or abs(audio_start) > 1e-6
             or not number(decoded) or abs(decoded - duration) > 0.1
             or not isinstance(origin, str) or '原素材0秒' not in origin)):
        diagnosis = diagnose(None, duration, False)
        diagnosis['status'] = 'UNKNOWN_ASR_TIME_ALIGNMENT'
    return {'asr_report': str(report_path.resolve()), 'asr_report_sha256': report_hash,
            'media': str(media), 'media_sha256': before, 'actual_format_duration_seconds': duration,
            'format_start_seconds': start, 'first_audio_start_seconds': audio_start,
            'asr_decoded_duration_seconds': decoded, 'asr_time_origin': origin,
            'duration_source': 'current ffprobe format.duration; alignment requires zero format and first audio start',
            'diagnosis': diagnosis,
            'limits': ['ASR segment envelopes are model estimates; words and within-segment gaps are not inferred.',
                       'Unrecognized intervals are not proof of silence or absence of speech.',
                       'No listening, speech content, voice, lip sync, pacing or media acceptance is certified.']}


def main():
    parser = argparse.ArgumentParser(description='Read one existing ASR report and matching local media; JSON to stdout.')
    parser.add_argument('--asr-report', type=Path, required=True)
    parser.add_argument('--ffprobe', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(inspect(args.asr_report.resolve(strict=True), args.ffprobe.resolve(strict=True)),
                     ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
