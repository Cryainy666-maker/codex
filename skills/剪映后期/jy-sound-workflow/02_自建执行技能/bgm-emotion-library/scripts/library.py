"""Portable, standard-library-only BGM metadata queries. No project or network I/O."""
import argparse
import csv
import hashlib
import html
import io
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit

BASE = Path(__file__).resolve().parents[1]
CATALOG = BASE / 'catalog/library.json'


def require(condition, code):
    if not condition:
        raise ValueError(code)


def finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def source_url(value):
    if not isinstance(value, str):
        return False
    parsed = urlsplit(value)
    return parsed.scheme in ('http', 'https') and bool(parsed.netloc) and not parsed.username and not parsed.password


def validate_catalog(data):
    require(isinstance(data, dict), 'CATALOG_OBJECT_REQUIRED')
    require(data.get('schema_version') == 1 and not isinstance(data.get('schema_version'), bool), 'SCHEMA_INVALID')
    require(data.get('name') == 'bgm-emotion-library', 'NAME_INVALID')
    require(isinstance(data.get('version'), str) and re.fullmatch(r'\d+\.\d+\.\d+', data['version']), 'VERSION_INVALID')
    target = data.get('default_target_per_needed_pool')
    require(type(target) is int and target > 0, 'DEFAULT_TARGET_INVALID')
    require(data.get('status') == 'METADATA_CANDIDATES_NOT_LISTENED', 'STATUS_MUST_NOT_CLAIM_APPROVAL')
    require(not {'project', 'episode_id', 'emotion_cues', 'music_regions', 'timeline', 'source_mapping'} & data.keys(), 'PROJECT_DATA_NOT_ALLOWED')
    tracks, pools = data.get('tracks'), data.get('pools')
    require(isinstance(tracks, list) and isinstance(pools, list) and pools, 'TRACKS_AND_POOLS_REQUIRED')
    by_id = {}
    source_records = set()
    for track in tracks:
        require(isinstance(track, dict), 'TRACK_OBJECT_REQUIRED')
        for key in ('track_id', 'library_entry_id', 'source_library', 'title', 'artist', 'provider', 'library_url', 'observed_date'):
            require(isinstance(track.get(key), str) and track[key].strip(), 'TRACK_FIELD_REQUIRED:' + key)
        tid = track['track_id']
        require(tid not in by_id, 'DUPLICATE_TRACK_ID')
        namespace, separator, entry = tid.partition(':')
        require(separator and re.fullmatch(r'[a-z][a-z0-9-]*', namespace) and entry == track['library_entry_id'], 'TRACK_ID_NAMESPACE_MISMATCH')
        # Internal aliases do not create additional source library records.
        # Source labels ignore outer whitespace/case; IDs retain source case.
        source_key = (track['source_library'].strip().casefold(), track['library_entry_id'].strip())
        require(source_key not in source_records, 'DUPLICATE_SOURCE_RECORD')
        source_records.add(source_key)
        require(source_url(track['library_url']), 'LIBRARY_URL_INVALID')
        require(isinstance(track.get('duration'), str) and isinstance(track.get('styles'), str), 'DISPLAY_METADATA_REQUIRED')
        by_id[tid] = track
        require('duration_s' in track and (track['duration_s'] is None or finite_number(track['duration_s']) and track['duration_s'] > 0), 'DURATION_INVALID')
        require(track.get('metadata_status') == 'IMPORTED_SNAPSHOT_NOT_LIVE_RECHECKED', 'METADATA_STATUS_INVALID')
        require(track.get('actual_listening_status') in ('NOT_LISTENED', 'PENDING'), 'LISTENING_EVIDENCE_NOT_SUPPORTED')
        require(track.get('license_status') in ('CHECK_PER_PROJECT', 'UNKNOWN'), 'LICENSE_MUST_BE_CHECKED_PER_PROJECT')
        require(track.get('download_status') == 'NOT_DOWNLOADED', 'DOWNLOADED_RECORD_EVIDENCE_NOT_SUPPORTED')
        for key in ('recording_file_sha256', 'music_source_in_s', 'music_source_out_s'):
            require(key in track and track[key] is None, 'UNVERIFIED_AUDIO_VALUE:' + key)
        require(isinstance(track.get('source_record_sha256'), str) and re.fullmatch(r'[0-9a-f]{64}', track['source_record_sha256']), 'SOURCE_RECORD_HASH_INVALID')
        require(isinstance(track.get('visible_tags'), list) and all(isinstance(v, str) for v in track['visible_tags']), 'TAGS_INVALID')
        require(track.get('official_metadata') is None or isinstance(track['official_metadata'], dict), 'OFFICIAL_METADATA_INVALID')
        if track.get('official_metadata'):
            require(source_url(track['official_metadata'].get('url')), 'OFFICIAL_URL_INVALID')
    pool_ids, referenced, slots = set(), set(), 0
    for pool in pools:
        require(isinstance(pool, dict), 'POOL_OBJECT_REQUIRED')
        pid = pool.get('pool_id')
        require(isinstance(pid, str) and pid and pid not in pool_ids, 'POOL_ID_INVALID_OR_DUPLICATE')
        pool_ids.add(pid)
        for key in ('name', 'usage', 'caution'):
            require(isinstance(pool.get(key), str) and pool[key].strip(), 'POOL_FIELD_REQUIRED:' + key)
        members = pool.get('members')
        require(isinstance(members, list), 'POOL_MEMBERS_REQUIRED')
        local = set()
        for member in members:
            require(isinstance(member, dict), 'MEMBER_OBJECT_REQUIRED')
            tid = member.get('track_id')
            require(isinstance(tid, str) and tid in by_id, 'MEMBER_TRACK_MISSING')
            require(tid not in local, 'DUPLICATE_MEMBER_IN_POOL')
            local.add(tid)
            referenced.add(tid)
            require(member.get('tier') in ('METADATA_CANDIDATE', 'CONDITIONAL_CANDIDATE'), 'MEMBER_TIER_INVALID')
            require(isinstance(member.get('audition_focus'), str) and member['audition_focus'].strip(), 'AUDITION_CAUTION_REQUIRED')
        slots += len(members)
    require(referenced == set(by_id), 'ORPHAN_TRACK_RECORDS')
    summary = data.get('summary')
    require(isinstance(summary, dict), 'SUMMARY_REQUIRED')
    expected = {'pool_count': len(pools), 'candidate_slots': slots, 'unique_library_records': len(tracks), 'actual_music_audition_pass_count': 0}
    for key, count in expected.items():
        require(type(summary.get(key)) is int and summary[key] == count, 'SUMMARY_MISMATCH:' + key)
    require(summary.get('recording_identity_verified') is False, 'RECORDING_IDENTITY_NOT_VERIFIED')
    return expected


def load_catalog():
    raw = CATALOG.read_bytes()
    data = json.loads(raw.decode('utf-8-sig'))
    validate_catalog(data)
    return data, hashlib.sha256(raw).hexdigest()


def query_catalog(data, pool_id, limit=10, min_duration=0, include_conditional=False):
    validate_catalog(data)
    require(type(limit) is int and limit > 0, 'LIMIT_INVALID')
    require(finite_number(min_duration) and min_duration >= 0, 'MIN_DURATION_INVALID')
    require(type(include_conditional) is bool, 'CONDITIONAL_FLAG_INVALID')
    require(isinstance(pool_id, str) and bool(pool_id.strip()), 'POOL_QUERY_INVALID')
    pool = next((p for p in data['pools'] if p['pool_id'] == pool_id or p['name'] == pool_id), None)
    tracks = {t['track_id']: t for t in data['tracks']}
    eligible, excluded = [], []
    for member in pool['members'] if pool else []:
        track = tracks[member['track_id']]
        reason = None
        if member['tier'] == 'CONDITIONAL_CANDIDATE' and not include_conditional:
            reason = 'CONDITIONAL_NOT_ACCEPTED'
        elif min_duration > 0 and (track['duration_s'] is None or track['duration_s'] < min_duration):
            reason = 'DURATION_TOO_SHORT_OR_UNKNOWN'
        if reason:
            excluded.append({'track_id': track['track_id'], 'reason': reason})
        else:
            eligible.append(dict(track, tier=member['tier'], audition_focus=member['audition_focus']))
    eligible.sort(key=lambda t: t['tier'] == 'CONDITIONAL_CANDIDATE')
    selected = eligible[:limit]
    return {'status': 'LOCAL_METADATA_CANDIDATES_AVAILABLE' if len(selected) == limit else 'NEEDS_SUPPLEMENT',
            'pool_id': pool['pool_id'] if pool else None, 'requested_pool': pool_id, 'requested_count': limit,
            'eligible_local_count': len(eligible), 'returned_count': len(selected), 'shortfall_count': max(0, limit-len(selected)),
            'pool_missing': pool is None, 'min_duration_s': min_duration, 'include_conditional': include_conditional,
            'catalog_version': data['version'], 'candidates': selected, 'excluded': excluded,
            'music_suitability_verified': False, 'license_granted': False,
            'next_step': 'Historical metadata lookup only. A designated user audio library uses the parent user_library branch and real external catalog; this snapshot cannot substitute for it. Without a designated user library, the Artlist branch requires direct official searches: 10 per emotion and globally unique works. Lookup status does not approve candidate quotas, suitability or project licensing.'}


CSV_FIELDS = ['情绪池ID', '情绪池', '曲目ID', '曲库ID', '曲名及版本', '作者', '来源', '完整时长秒', '候选层级', '试听重点及限制', '实际试听', '使用资格', '曲库链接', '官网来源', '库版本', '库JSON_SHA256']


def render_views(data, catalog_sha):
    validate_catalog(data)
    tracks = {t['track_id']: t for t in data['tracks']}
    rows, sections = [], []
    esc = lambda s: html.escape(str(s), quote=True)
    for pool in data['pools']:
        cards = []
        for member in pool['members']:
            t = tracks[member['track_id']]
            official = t['official_metadata'] or {}
            row = dict(zip(CSV_FIELDS, [pool['pool_id'], pool['name'], t['track_id'], t['library_entry_id'], t['title'], t['artist'], t['provider'], t['duration_s'], member['tier'], member['audition_focus'], t['actual_listening_status'], t['license_status'], t['library_url'], official.get('url', ''), data['version'], catalog_sha]))
            rows.append(row)
            cards.append('<tr data-track="' + esc(t['track_id']) + '"><td>' + esc(t['title']) + '<br><small>' + esc(t['artist']) + ' · ' + esc(t['track_id']) + '</small></td><td>' + esc(t['duration']) + '</td><td>' + esc(member['tier']) + '</td><td>' + esc(member['audition_focus']) + '</td><td><a href="' + esc(t['library_url']) + '">曲库</a>' + (' · <a href="' + esc(official['url']) + '">官网来源</a>' if official.get('url') else '') + '</td></tr>')
        sections.append('<section id="' + esc(pool['pool_id']) + '"><h2>' + esc(pool['name']) + ' · ' + str(len(pool['members'])) + '个候选位</h2><p>' + esc(pool['usage']) + '</p><p class="note">' + esc(pool['caution']) + '</p><div class="scroll"><table><thead><tr><th>曲目及版本</th><th>曲长</th><th>状态</th><th>试听重点/限制</th><th>来源</th></tr></thead><tbody>' + ''.join(cards) + '</tbody></table></div></section>')
    buf = io.StringIO(newline='')
    writer = csv.DictWriter(buf, fieldnames=CSV_FIELDS)
    writer.writeheader()
    writer.writerows(rows)
    summary = data['summary']
    page = '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>通用BGM情绪候选库</title><style>body{font:16px/1.65 system-ui,sans-serif;max-width:1180px;margin:32px auto;padding:0 20px;color:#20303d;background:#f6f8fa}h1,h2{color:#153b54}section{background:white;padding:22px;margin:22px 0;border-radius:14px}.note{color:#6b4a17}table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:12px;border-bottom:1px solid #dde5eb;vertical-align:top}th{background:#edf3f7}.scroll{overflow-x:auto}small{color:#5c6c78}a{color:#086a9f}nav a{margin-right:18px}code{overflow-wrap:anywhere}</style><h1>通用BGM情绪候选库</h1><p>' + str(summary['pool_count']) + '类情绪 · ' + str(summary['candidate_slots']) + '个候选位 · ' + str(summary['unique_library_records']) + '条去重库记录</p><p class="note">全部尚未实际试听；条件备选须说明条件。记录来自既有元数据快照，未在本次联网复核。使用资格按项目另核。这里没有项目时间轴或已下载音频。</p><nav>' + ''.join('<a href="#' + esc(p['pool_id']) + '">' + esc(p['name']) + '</a>' for p in data['pools']) + '</nav><p><a href="library.json">权威JSON</a> · <a href="candidates.csv">候选表CSV</a></p><p>库版本 ' + esc(data['version']) + ' · JSON SHA256 <code>' + esc(catalog_sha) + '</code></p>' + ''.join(sections) + '</html>'
    return buf.getvalue(), page


def main(argv=None):
    parser = argparse.ArgumentParser(description='Local metadata library; no network, project or draft access')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('validate')
    sub.add_parser('export')
    query = sub.add_parser('query')
    query.add_argument('--pool', required=True)
    query.add_argument('--limit', type=int, default=10)
    query.add_argument('--min-duration', type=float, default=0)
    query.add_argument('--include-conditional', action='store_true')
    args = parser.parse_args(argv)
    try:
        data, catalog_sha = load_catalog()
        if args.command == 'query':
            result = query_catalog(data, args.pool, args.limit, args.min_duration, args.include_conditional)
            result['catalog_sha256'] = catalog_sha
        elif args.command == 'export':
            csv_text, page = render_views(data, catalog_sha)
            (BASE / 'catalog/candidates.csv').write_text(csv_text, encoding='utf-8-sig', newline='')
            (BASE / 'catalog/index.html').write_text(page, encoding='utf-8')
            result = {'status': 'VIEWS_REBUILT', 'catalog_sha256': catalog_sha}
        else:
            result = {'status': 'STRUCTURE_PASS_NOT_LISTENED_OR_LICENSED', 'summary': validate_catalog(data), 'catalog_sha256': catalog_sha}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError) as exc:
        print(json.dumps({'status': 'ERROR', 'error': str(exc)}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
