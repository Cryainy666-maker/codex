"""Current-package-only structural and query tests; no source project or network."""
from copy import deepcopy
from contextlib import redirect_stdout
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
API = runpy.run_path(str(BASE / 'scripts/library.py'), run_name='local_library_tests')


def refresh_summary(data):
    data['summary'].update(pool_count=len(data['pools']),
                           candidate_slots=sum(len(p['members']) for p in data['pools']),
                           unique_library_records=len(data['tracks']))


def version_fixture():
    """Synthetic source records; independent of installed catalog song IDs."""
    tracks = []
    for entry, title in [('101', 'Fixture Theme - Instrumental version'),
                         ('102', 'Fixture Theme - Stripped Version'),
                         ('103', 'Fixture Second Theme')]:
        record = {'track_id': 'fixture:' + entry, 'library_entry_id': entry,
                  'source_library': 'FixtureLibrary', 'title': title,
                  'artist': 'Fixture Artist', 'provider': 'Fixture Provider',
                  'library_url': 'https://example.invalid/library', 'observed_date': '2026-10-21',
                  'duration': '2:00', 'duration_s': 120, 'styles': 'Cinematic', 'visible_tags': [],
                  'metadata_status': 'IMPORTED_SNAPSHOT_NOT_LIVE_RECHECKED',
                  'actual_listening_status': 'NOT_LISTENED', 'license_status': 'CHECK_PER_PROJECT',
                  'download_status': 'NOT_DOWNLOADED', 'recording_file_sha256': None,
                  'music_source_in_s': None, 'music_source_out_s': None, 'official_metadata': None}
        record['source_record_sha256'] = sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
        tracks.append(record)
    def member(tid):
        return {'track_id': tid, 'tier': 'METADATA_CANDIDATE', 'audition_focus': 'Fixture: audition required'}
    data = {'schema_version': 1, 'name': 'bgm-emotion-library', 'version': '1.0.1',
            'default_target_per_needed_pool': 12, 'status': 'METADATA_CANDIDATES_NOT_LISTENED',
            'tracks': tracks, 'pools': [
                {'pool_id': 'P01', 'name': 'Fixture emotion', 'usage': 'Fixture usage', 'caution': 'Fixture caution',
                 'members': [member(t['track_id']) for t in tracks]},
                {'pool_id': 'P02', 'name': 'Fixture shared emotion', 'usage': 'Fixture usage', 'caution': 'Fixture caution',
                 'members': [member('fixture:102')]}],
            'summary': {'actual_music_audition_pass_count': 0, 'recording_identity_verified': False}}
    refresh_summary(data)
    return data


def append_alias(data, track, alias, pool_index=0):
    duplicate = deepcopy(track)
    duplicate['track_id'] = alias + ':' + duplicate['library_entry_id']
    data['tracks'].append(duplicate)
    data['pools'][pool_index]['members'].append({
        'track_id': duplicate['track_id'], 'tier': 'METADATA_CANDIDATE', 'audition_focus': 'Fixture alias'})
    refresh_summary(data)
    return duplicate


def remove_record(data, tid):
    data['tracks'] = [t for t in data['tracks'] if t['track_id'] != tid]
    for pool in data['pools']:
        pool['members'] = [m for m in pool['members'] if m['track_id'] != tid]
    refresh_summary(data)


class LibraryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (BASE / 'catalog/library.json').read_bytes()
        cls.original = json.loads(cls.raw.decode('utf-8'))
        cls.sha = sha256(cls.raw).hexdigest()

    def setUp(self):
        self.data = deepcopy(self.original)

    def reject(self, code):
        with self.assertRaisesRegex(ValueError, code):
            API['validate_catalog'](self.data)

    def test_seed_counts_are_slots_and_library_records(self):
        result = API['validate_catalog'](self.data)
        self.assertEqual(result['pool_count'], len(self.data['pools']))
        self.assertEqual(result['candidate_slots'], sum(len(p['members']) for p in self.data['pools']))
        self.assertEqual(result['unique_library_records'], len(self.data['tracks']))
        self.assertEqual(result['actual_music_audition_pass_count'], 0)

    def test_query_returns_preferred_and_reports_conditional_gap(self):
        requested = len(next(p for p in self.data['pools'] if p['pool_id'] == 'P04')['members']) + 1
        result = API['query_catalog'](self.data, 'P04', limit=requested)
        self.assertEqual(result['status'], 'NEEDS_SUPPLEMENT')
        self.assertGreater(result['shortfall_count'], 0)
        self.assertTrue(result['candidates'])
        self.assertTrue(all(t['tier'] == 'METADATA_CANDIDATE' for t in result['candidates']))
        self.assertTrue(all(t['reason'] == 'CONDITIONAL_NOT_ACCEPTED' for t in result['excluded']))

    def test_accepting_conditions_returns_members_without_approval(self):
        requested = len(next(p for p in self.data['pools'] if p['pool_id'] == 'P04')['members'])
        result = API['query_catalog'](self.data, 'P04', limit=requested, include_conditional=True)
        self.assertEqual(result['returned_count'], requested)
        self.assertEqual(result['shortfall_count'], 0)
        self.assertTrue(any(t['tier'] == 'CONDITIONAL_CANDIDATE' and t['audition_focus'] for t in result['candidates']))
        self.assertFalse(result['music_suitability_verified'])
        self.assertFalse(result['license_granted'])

    def test_chinese_pool_name_resolves_same_records(self):
        by_id = API['query_catalog'](self.data, 'P02')
        by_name = API['query_catalog'](self.data, '冷峻悬疑')
        self.assertEqual(by_id['candidates'], by_name['candidates'])

    def test_new_emotion_reports_gap_without_inventing_tracks(self):
        result = API['query_catalog'](self.data, '未知情绪')
        self.assertTrue(result['pool_missing'])
        self.assertEqual(result['shortfall_count'], 10)
        self.assertEqual(result['candidates'], [])

    def test_duration_filter_reports_gap(self):
        result = API['query_catalog'](self.data, 'P01', min_duration=100000, include_conditional=True)
        self.assertEqual(result['returned_count'], 0)
        self.assertEqual(result['shortfall_count'], 10)

    def test_unknown_duration_not_sufficient_for_requested_length(self):
        tid = self.data['pools'][0]['members'][0]['track_id']
        next(t for t in self.data['tracks'] if t['track_id'] == tid)['duration_s'] = None
        result = API['query_catalog'](self.data, 'P01', min_duration=1, include_conditional=True)
        self.assertIn({'track_id': tid, 'reason': 'DURATION_TOO_SHORT_OR_UNKNOWN'}, result['excluded'])

    def test_invalid_query_limits_and_durations_are_rejected(self):
        for value in (0, -1, True, '12', None):
            with self.subTest(limit=value), self.assertRaisesRegex(ValueError, 'LIMIT_INVALID'):
                API['query_catalog'](self.data, 'P01', limit=value)
        for value in (-1, True, '12', None, float('nan'), float('inf')):
            with self.subTest(duration=value), self.assertRaisesRegex(ValueError, 'MIN_DURATION_INVALID'):
                API['query_catalog'](self.data, 'P01', min_duration=value)

    def test_query_does_not_mutate_catalog(self):
        before = deepcopy(self.data)
        API['query_catalog'](self.data, 'P06', include_conditional=True)
        self.assertEqual(self.data, before)

    def test_catalog_load_never_opens_provenance_or_project(self):
        reads = []
        def only_catalog(path):
            self.assertEqual(path, BASE / 'catalog/library.json')
            reads.append(path)
            return self.raw
        with patch.object(Path, 'read_bytes', only_catalog):
            data, identity = API['load_catalog']()
        self.assertEqual(reads, [BASE / 'catalog/library.json'])
        self.assertEqual(data, self.original)
        self.assertEqual(identity, self.sha)

    def test_cli_returns_library_identity_and_gap(self):
        stream = io.StringIO()
        with patch.object(Path, 'read_bytes', lambda p: self.raw), redirect_stdout(stream):
            code = API['main'](['query', '--pool', 'MISSING'])
        result = json.loads(stream.getvalue())
        self.assertEqual(code, 0)
        self.assertEqual(result['catalog_sha256'], self.sha)
        self.assertEqual(result['shortfall_count'], 10)

    def test_default_api_query_requests_ten_metadata_records_only(self):
        result = API['query_catalog'](self.data, 'P01', include_conditional=True)
        self.assertEqual(self.data['default_target_per_needed_pool'], 10)
        self.assertEqual(result['requested_count'], 10)
        self.assertEqual(result['returned_count'], min(10, result['eligible_local_count']))
        self.assertFalse(result['music_suitability_verified'])
        self.assertFalse(result['license_granted'])
        self.assertIn('Historical metadata lookup only', result['next_step'])

    def test_default_cli_query_requests_ten_and_matches_api(self):
        stream = io.StringIO()
        with patch.object(Path, 'read_bytes', lambda p: self.raw), redirect_stdout(stream):
            code = API['main'](['query', '--pool', 'P01'])
        result = json.loads(stream.getvalue())
        expected = API['query_catalog'](self.data, 'P01')
        self.assertEqual(code, 0)
        self.assertEqual(result['requested_count'], 10)
        for key in ('returned_count', 'shortfall_count', 'candidates'):
            self.assertEqual(result[key], expected[key])

    def test_duplicate_track_rejected(self):
        self.data['tracks'].append(deepcopy(self.data['tracks'][0]))
        self.reject('DUPLICATE_TRACK_ID')

    def test_missing_member_target_rejected(self):
        self.data['pools'][0]['members'][0]['track_id'] = 'dreama:missing'
        self.reject('MEMBER_TRACK_MISSING')

    def test_duplicate_member_in_one_pool_rejected(self):
        self.data['pools'][0]['members'].append(deepcopy(self.data['pools'][0]['members'][0]))
        self.reject('DUPLICATE_MEMBER_IN_POOL')

    def test_shared_tracks_across_pools_are_valid(self):
        ids = [m['track_id'] for p in self.data['pools'] for m in p['members']]
        self.assertGreater(len(ids), len(set(ids)))
        API['validate_catalog'](self.data)

    def test_pool_shortage_is_allowed_and_reported(self):
        # Remove orphaned records after intentionally shrinking this pool.
        pool = self.data['pools'][0]
        pool['members'] = pool['members'][:2]
        referenced = {m['track_id'] for p in self.data['pools'] for m in p['members']}
        self.data['tracks'] = [t for t in self.data['tracks'] if t['track_id'] in referenced]
        self.data['summary']['candidate_slots'] = sum(len(p['members']) for p in self.data['pools'])
        self.data['summary']['unique_library_records'] = len(self.data['tracks'])
        result = API['query_catalog'](self.data, 'P01', include_conditional=True)
        self.assertEqual(result['returned_count'], 2)
        self.assertEqual(result['shortfall_count'], 8)

    def test_orphan_track_rejected(self):
        track = deepcopy(self.data['tracks'][0])
        track.update(track_id='dreama:unreferenced', library_entry_id='unreferenced')
        self.data['tracks'].append(track)
        self.reject('ORPHAN_TRACK_RECORDS')

    def test_false_audition_or_license_approval_rejected(self):
        for key, value, error in [('actual_listening_status', 'PASSED', 'LISTENING_EVIDENCE_NOT_SUPPORTED'), ('license_status', 'GRANTED', 'LICENSE_MUST_BE_CHECKED_PER_PROJECT')]:
            with self.subTest(field=key):
                self.data = deepcopy(self.original)
                self.data['tracks'][0][key] = value
                self.reject(error)

    def test_fabricated_audio_hash_or_excerpt_rejected(self):
        for key, value in [('recording_file_sha256', 'a'*64), ('music_source_in_s', 0), ('music_source_out_s', 10)]:
            with self.subTest(field=key):
                self.data = deepcopy(self.original)
                self.data['tracks'][0][key] = value
                self.reject('UNVERIFIED_AUDIO_VALUE')

    def test_project_timeline_data_rejected(self):
        self.data['music_regions'] = []
        self.reject('PROJECT_DATA_NOT_ALLOWED')

    def test_counts_cannot_claim_unique_recordings_or_more_tracks(self):
        self.data['summary']['unique_library_records'] += 1
        self.reject('SUMMARY_MISMATCH')
        self.data = deepcopy(self.original)
        self.data['summary']['recording_identity_verified'] = True
        self.reject('RECORDING_IDENTITY_NOT_VERIFIED')

    def test_invalid_duration_and_source_hash_rejected(self):
        for value in (True, 0, -1, '10', float('nan'), float('inf')):
            with self.subTest(duration=value):
                self.data = deepcopy(self.original)
                self.data['tracks'][0]['duration_s'] = value
                self.reject('DURATION_INVALID')
        self.data = deepcopy(self.original)
        self.data['tracks'][0]['source_record_sha256'] = None
        self.reject('SOURCE_RECORD_HASH_INVALID')

    def test_condition_caution_cannot_be_deleted(self):
        self.data['pools'][0]['members'][0]['audition_focus'] = ''
        self.reject('AUDITION_CAUTION_REQUIRED')

    def test_versioned_title_is_preserved(self):
        data = version_fixture()
        expected = {t['track_id']: t['title'] for t in data['tracks']}
        result = API['query_catalog'](data, 'P01', limit=3)
        self.assertEqual({t['track_id']: t['title'] for t in result['candidates']}, expected)
        table, page = API['render_views'](data, 'a'*64)
        rows = list(csv.DictReader(io.StringIO(table)))
        for tid, title in expected.items():
            self.assertTrue(any(r['曲目ID'] == tid and r['曲名及版本'] == title for r in rows))
            self.assertIn(title, page)

    def test_same_source_alias_in_pool_rejected(self):
        self.data = version_fixture()
        append_alias(self.data, self.data['tracks'][0], 'renamed')
        self.reject('DUPLICATE_SOURCE_RECORD')

    def test_same_source_alias_across_pools_rejected(self):
        self.data = version_fixture()
        append_alias(self.data, self.data['tracks'][0], 'renamed', pool_index=1)
        self.reject('DUPLICATE_SOURCE_RECORD')

    def test_source_library_case_and_outer_whitespace_do_not_hide_duplicate(self):
        for variant in ('source_label', 'source_id'):
            with self.subTest(variant=variant):
                self.data = version_fixture()
                duplicate = append_alias(self.data, self.data['tracks'][0], 'renamed')
                if variant == 'source_label':
                    duplicate['source_library'] = '  FIXTURELIBRARY  '
                else:
                    duplicate['library_entry_id'] = ' 101 '
                    duplicate['track_id'] = 'renamed: 101 '
                    self.data['pools'][0]['members'][-1]['track_id'] = duplicate['track_id']
                self.reject('DUPLICATE_SOURCE_RECORD')

    def test_changing_display_title_does_not_create_new_source_record(self):
        self.data = version_fixture()
        duplicate = append_alias(self.data, self.data['tracks'][0], 'renamed')
        duplicate['title'] = 'A different display title'
        self.reject('DUPLICATE_SOURCE_RECORD')

    def test_two_aliases_cannot_fill_ten_of_twelve_shortfall(self):
        self.data = version_fixture()
        template = self.data['tracks'][0]
        for entry in range(104, 111):
            track = deepcopy(template)
            track.update(track_id='fixture:' + str(entry), library_entry_id=str(entry), title='Fixture ' + str(entry))
            self.data['tracks'].append(track)
            self.data['pools'][0]['members'].append({'track_id': track['track_id'], 'tier': 'METADATA_CANDIDATE', 'audition_focus': 'Fixture'})
        refresh_summary(self.data)
        result = API['query_catalog'](self.data, 'P01', limit=12)
        self.assertEqual((result['returned_count'], result['shortfall_count']), (10, 2))
        append_alias(self.data, template, 'alias-one')
        append_alias(self.data, template, 'alias-two')
        before = deepcopy(self.data)
        with self.assertRaisesRegex(ValueError, 'DUPLICATE_SOURCE_RECORD'):
            API['query_catalog'](self.data, 'P01', limit=12)
        with self.assertRaisesRegex(ValueError, 'DUPLICATE_SOURCE_RECORD'):
            API['render_views'](self.data, 'a'*64)
        self.assertEqual(self.data, before)

    def test_distinct_source_libraries_may_share_entry_id(self):
        self.data = version_fixture()
        separate = append_alias(self.data, self.data['tracks'][0], 'another-source')
        separate['source_library'] = 'AnotherFixtureLibrary'
        API['validate_catalog'](self.data)
        self.assertEqual(API['query_catalog'](self.data, 'P01', limit=4)['returned_count'], 4)

    def test_source_entry_id_case_remains_significant(self):
        self.data = version_fixture()
        template = deepcopy(self.data['tracks'][0])
        for entry in ('CaseID', 'caseid'):
            track = dict(template, track_id='fixture:' + entry, library_entry_id=entry)
            self.data['tracks'].append(track)
            self.data['pools'][0]['members'].append({'track_id': track['track_id'], 'tier': 'METADATA_CANDIDATE', 'audition_focus': 'Fixture'})
        refresh_summary(self.data)
        API['validate_catalog'](self.data)

    def test_legal_removal_of_unavailable_version_updates_query_and_views(self):
        for tid in ('fixture:101', 'fixture:102'):
            with self.subTest(track_id=tid):
                data = version_fixture()
                remove_record(data, tid)
                summary = API['validate_catalog'](data)
                result = API['query_catalog'](data, 'P01', limit=3)
                self.assertEqual(summary['unique_library_records'], 2)
                self.assertEqual((result['returned_count'], result['shortfall_count']), (2, 1))
                self.assertTrue(all(t['track_id'] != tid for t in result['candidates']))
                table, page = API['render_views'](data, 'a'*64)
                self.assertTrue(all(row['曲目ID'] != tid for row in csv.DictReader(io.StringIO(table))))
                self.assertNotIn('data-track="' + tid + '"', page)

    def test_legal_removal_of_shared_version_cleans_every_pool(self):
        data = version_fixture()
        remove_record(data, 'fixture:102')
        API['validate_catalog'](data)
        self.assertTrue(all(m['track_id'] != 'fixture:102' for p in data['pools'] for m in p['members']))
        result = API['query_catalog'](data, 'P02')
        self.assertEqual((result['returned_count'], result['shortfall_count']), (0, 10))
        self.assertEqual(data['summary']['candidate_slots'], 2)

    def test_removal_leaving_dangling_reference_rejected(self):
        self.data = version_fixture()
        self.data['tracks'] = self.data['tracks'][1:]
        refresh_summary(self.data)
        self.reject('MEMBER_TRACK_MISSING')

    def test_removal_leaving_orphan_record_rejected(self):
        self.data = version_fixture()
        for pool in self.data['pools']:
            pool['members'] = [m for m in pool['members'] if m['track_id'] != 'fixture:101']
        refresh_summary(self.data)
        self.reject('ORPHAN_TRACK_RECORDS')

    def test_current_catalog_can_remove_a_record_without_pinning_seed_ids(self):
        data = deepcopy(self.original)
        tid = data['tracks'][0]['track_id']
        remove_record(data, tid)
        API['validate_catalog'](data)
        for pool in data['pools']:
            result = API['query_catalog'](data, pool['pool_id'], include_conditional=True)
            self.assertTrue(all(t['track_id'] != tid for t in result['candidates']))

    def test_javascript_source_link_is_rejected(self):
        self.data['tracks'][0]['library_url'] = 'javascript:alert(1)'
        self.reject('LIBRARY_URL_INVALID')

    def test_rendered_views_escape_titles_and_keep_shared_ids(self):
        self.data['tracks'][0]['title'] = '<script>alert(1)</script>'
        table, page = API['render_views'](self.data, self.sha)
        self.assertNotIn('<script>', page)
        self.assertIn('&lt;script&gt;', page)
        self.assertEqual(len(list(csv.DictReader(io.StringIO(table)))), self.data['summary']['candidate_slots'])
        self.assertEqual(page.count('data-track='), self.data['summary']['candidate_slots'])

    def test_checked_in_views_match_authoritative_json(self):
        table, page = API['render_views'](self.original, self.sha)
        with (BASE/'catalog/candidates.csv').open(encoding='utf-8-sig', newline='') as handle:
            self.assertEqual(handle.read(), table)
        self.assertEqual((BASE/'catalog/index.html').read_text(encoding='utf-8'), page)
        self.assertIn(self.sha, page)
        self.assertEqual(page.count('<section id='), len(self.original['pools']))


if __name__ == '__main__':
    unittest.main(verbosity=2)
