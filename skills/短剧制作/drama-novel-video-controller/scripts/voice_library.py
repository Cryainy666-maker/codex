"""Catalogue reusable voice samples after the existing conversion and listening review."""
import argparse
import csv
from fractions import Fraction
import json
from pathlib import Path, PureWindowsPath
import re
import shutil
import subprocess
import tempfile

from controller import digest, need, probe_media, read, ref, verify_voice_media

SAMPLE_CONTRACT = 'voice-video/2'
MAX_SECONDS = 10
DESCRIPTION_FIELDS = ('language', 'accent', 'mode', 'description', 'emotion')
LISTENING_FIELDS = ('gender', 'age_range')
ARCHIVE_INDEX = '音色索引.csv'
AUDIO_CODE = re.compile(r'(?<![A-Za-z0-9])Audio[0-9]+', re.IGNORECASE | re.ASCII)


def file_ref(path):
    path = Path(path).resolve(strict=True)
    return {'path': str(path), 'sha256': digest(path)}


def voice_entry(library, sample_id):
    need(re.fullmatch('[0-9a-f]{64}', sample_id), 'VOICE_LIBRARY_INVALID_ID')
    folder = library / sample_id
    entry_path = folder / 'entry.json'
    entry = read(entry_path)
    need(entry.get('schema_version') == 1 and entry.get('id') == sample_id,
         'VOICE_LIBRARY_ENTRY_MISMATCH')
    need(entry.get('sample_contract') == SAMPLE_CONTRACT, 'VOICE_SAMPLE_ARCHIVED_4S')
    media = ref({'path': str(folder / 'voice.mp3'), 'sha256': sample_id})
    return dict(entry, file={'path': str(media), 'sha256': sample_id}, entry=file_ref(entry_path))


def measure(audio, sample_contract, probe, ffmpeg):
    need(sample_contract == SAMPLE_CONTRACT, 'CURRENT_VOICE_DESIGN_REQUIRED')
    measured = verify_voice_media(file_ref(probe), file_ref(ffmpeg), audio, measure=True)
    need(0 < measured['duration_seconds'] <= MAX_SECONDS,
         'VOICE_LIBRARY_DECODED_DURATION_OUT_OF_RANGE')
    return measured


def source_duration(video, probe):
    streams = probe_media(file_ref(probe), video, 'video', extra_fields=',duration_ts,time_base,avg_frame_rate')
    videos = [stream for stream in streams if stream.get('codec_type') == 'video']
    need(len(videos) == 1, 'VOICE_LIBRARY_SINGLE_SOURCE_VIDEO_REQUIRED')
    stream = videos[0]
    try:
        seconds = int(stream['duration_ts']) * Fraction(stream['time_base'])
        rate = Fraction(stream['avg_frame_rate'])
    except (KeyError, ValueError, TypeError, ZeroDivisionError) as exc:
        raise ValueError('VOICE_LIBRARY_SOURCE_DURATION_UNVERIFIED') from exc
    need(seconds > 0 and rate > 0 and seconds <= MAX_SECONDS + 1 / rate,
         'VOICE_LIBRARY_SOURCE_VIDEO_OVER_MAXIMUM')
    return float(seconds)


def add(library, data, probe, ffmpeg):
    sample_contract = data['sample_contract']
    need(sample_contract == SAMPLE_CONTRACT, 'CURRENT_VOICE_DESIGN_REQUIRED')
    audio = ref(data['file'])
    sample_id = data['file']['sha256']
    description = {key: data[key].strip() for key in DESCRIPTION_FIELDS}
    need(all(description.values()) and description['mode'] in ('dialogue', 'offscreen', 'vo', 'os'),
         'VOICE_LIBRARY_DESCRIPTION_REQUIRED')
    source = data['source']
    kind = source.get('kind', 'generated_video')
    need(kind in ('generated_video', 'provided_audio'), 'VOICE_LIBRARY_SOURCE_KIND_INVALID')
    profiles = {key: data.get(key, '').strip() for key in LISTENING_FIELDS}
    if 'kind' in source or any(key in data for key in LISTENING_FIELDS):
        need(all(profiles.values()), 'VOICE_LIBRARY_LISTENING_PROFILE_REQUIRED')
    description.update({key: value for key, value in profiles.items() if value})
    need(isinstance(source.get('project_id'), str) and source['project_id'].strip(),
         'VOICE_LIBRARY_SOURCE_PROJECT_REQUIRED')
    if kind == 'provided_audio':
        original = ref(source.get('audio'))
        need(digest(original) == sample_id, 'VOICE_LIBRARY_PROVIDED_AUDIO_MISMATCH')
    else:
        need(isinstance(source.get('task_id'), str) and source['task_id'].strip(),
             'VOICE_LIBRARY_GENERATION_SOURCE_REQUIRED')
        original = ref(source.get('video'))
        ref(source.get('prompt'))
    auditory = data['auditory_review']
    need(auditory.get('status') == 'pass' and auditory.get('subject_sha256') == sample_id
         and auditory.get('reviewer') and auditory.get('scope'), 'VOICE_LIBRARY_CURRENT_LISTENING_REVIEW_REQUIRED')
    ref(auditory.get('evidence'))
    library.mkdir(parents=True, exist_ok=True)
    destination = library / sample_id
    if destination.exists():
        return voice_entry(library, sample_id)

    with tempfile.TemporaryDirectory(prefix='.voice-', dir=library) as temp:
        staged = Path(temp) / 'sample'
        staged.mkdir()
        copied = staged / 'voice.mp3'
        shutil.copyfile(audio, copied)
        need(digest(copied) == sample_id, 'VOICE_LIBRARY_INPUT_CHANGED')
        entry = dict(description, schema_version=1, id=sample_id, sample_contract=sample_contract,
                     source=source, auditory_review=auditory,
                     probe=measure(copied, sample_contract, probe, ffmpeg))
        if kind == 'generated_video':
            entry['source_video_seconds'] = source_duration(original, probe)
            ref(source['video'])
        else:
            ref(source['audio'])
        (staged / 'entry.json').write_text(json.dumps(entry, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        try:
            staged.rename(destination)
        except OSError:
            if not destination.is_dir():
                raise
    return voice_entry(library, sample_id)


def archived_samples(library, terms=(), sample_id=None):
    index = library / ARCHIVE_INDEX
    if not index.is_file():
        return
    root = library.resolve()
    with index.open(encoding='utf-8-sig', newline='') as source:
        for row in csv.DictReader(source):
            fingerprint = (row.get('SHA256') or '').strip().lower()
            if not re.fullmatch('[0-9a-f]{64}', fingerprint) or (sample_id and fingerprint != sample_id):
                continue
            relative = Path((row.get('库内路径') or '').strip())
            if relative.is_absolute() or relative.anchor or not relative.parts:
                continue
            original = row.get('来源') or ''
            codes = sorted({code.casefold() for code in AUDIO_CODE.findall(PureWindowsPath(original).name + ' ' + relative.name)})
            fields = {field: (row.get(column) or '').strip() for field, column in
                      (('language', '语种'), ('classification', '年龄性别'), ('project', '项目'),
                       ('character', '角色'), ('classification_basis', '分类依据'))}
            searchable = ' '.join([*fields.values(), relative.name]).casefold()
            if not all(term in codes if AUDIO_CODE.fullmatch(term) else term in searchable for term in terms):
                continue
            try:
                media = (root / relative).resolve(strict=True)
                if not media.is_relative_to(root) or not media.is_file() or digest(media) != fingerprint:
                    continue
            except (OSError, ValueError, RuntimeError):
                continue
            duration = row.get('时长秒')
            try:
                duration = float(duration)
                if not 0 < duration < float('inf'):
                    duration = None
            except (TypeError, ValueError):
                duration = None
            yield dict(fields, id=fingerprint, source_kind='archive_index', availability='candidate',
                       audio_codes=['Audio' + code[5:] for code in codes], duration_seconds=duration,
                       file={'path': str(media), 'sha256': fingerprint})


def get(library, sample_id):
    need(re.fullmatch('[0-9a-f]{64}', sample_id), 'VOICE_LIBRARY_INVALID_ID')
    if (library / sample_id / 'entry.json').exists():
        return voice_entry(library, sample_id)
    archived = next(archived_samples(library, sample_id=sample_id), None)
    need(archived is not None, 'VOICE_LIBRARY_ENTRY_NOT_FOUND')
    return archived


def search(library, terms):
    terms = [term.casefold() for term in terms]
    results = []
    for path in sorted(library.glob('*/entry.json')):
        if not re.fullmatch('[0-9a-f]{64}', path.parent.name):
            continue
        entry = read(path)
        if entry.get('sample_contract') != SAMPLE_CONTRACT:
            continue
        description = {key: entry[key] for key in DESCRIPTION_FIELDS}
        description.update({key: entry[key] for key in LISTENING_FIELDS if key in entry})
        if all(term in ' '.join(description.values()).casefold() for term in terms):
            results.append(dict(description, id=entry['id'], duration_seconds=entry['probe']['duration_seconds']))
    results.extend(archived_samples(library, terms))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--library', type=Path)
    actions = parser.add_subparsers(dest='action', required=True)
    ingest = actions.add_parser('add')
    ingest.add_argument('--data', type=Path, required=True)
    inspect = actions.add_parser('probe')
    inspect.add_argument('--audio', type=Path, required=True)
    inspect.add_argument('--sample-contract', choices=(SAMPLE_CONTRACT,), required=True)
    for action in (ingest, inspect):
        action.add_argument('--ffprobe', type=Path, required=True)
        action.add_argument('--ffmpeg', type=Path, required=True)
    find = actions.add_parser('search')
    find.add_argument('terms', nargs='*')
    show = actions.add_parser('get')
    show.add_argument('id')
    args = parser.parse_args()
    if args.action != 'probe' and args.library is None:
        parser.error('--library is required for add, search and get')
    library = args.library.resolve() if args.library else None
    try:
        if args.action == 'probe':
            audio = file_ref(args.audio)
            measured = measure(Path(audio['path']), args.sample_contract, args.ffprobe, args.ffmpeg)
            ref(audio)
            result = {'file': audio, 'sample_contract': args.sample_contract, 'probe': measured}
        elif args.action == 'add':
            result = add(library, read(args.data), args.ffprobe, args.ffmpeg)
        elif args.action == 'search':
            result = search(library, args.terms)
        else:
            result = get(library, args.id)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
        parser.exit(1, str(exc) + '\n')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
