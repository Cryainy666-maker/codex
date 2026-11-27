"""Regression: approval cannot be retargeted by changing an exception row."""
import copy
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import production_contract as pc
import test_scoped_wide_authorization as base


class WideScopeBinding(unittest.TestCase):
    setUp = base.ScopedWideAuthorization.setUp
    camera = base.ScopedWideAuthorization.camera
    authorize = base.ScopedWideAuthorization.authorize
    prepare = base.ScopedWideAuthorization.prepare
    projection = staticmethod(base.ScopedWideAuthorization.projection)
    authorized_pair = base.ScopedWideAuthorization.authorized_pair
    def bound_pair(self):
        a, b, row = self.authorized_pair()
        data = {
            'kind': 'scoped-wide-pair-v1',
            'project_id': row['project_id'],
            'episode': row['episode'],
            'script_sha256': row['script_sha256'],
            'names_sha256': row['names_sha256'],
            'approval_source': copy.deepcopy(row['source']),
            'approval_quote': row['wide_approval_quote'],
            'source_units': copy.deepcopy(row['wide_source_units']),
            'unit_fingerprints': {u['id']: pc.hashed(u) for u in self.b['story_units']
                                  if u['id'] in row['wide_source_units']},
            'pair_sha256': row['pair_sha256'],
        }
        path = self.root / 'wide-scope.json'
        path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        row['wide_scope'] = {'path': path.name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        return a, b, row

    def first_prepare(self):
        return self.prepare(self.raw[0], self.scene['initial_state'], None, self.scene['events'][0])

    def test_valid_matching_scope_remains_usable(self):
        self.bound_pair()
        self.assertEqual(self.first_prepare()['camera_context']['size'], '全景')

    def test_row_rebound_to_other_episode_is_rejected(self):
        _, _, row = self.bound_pair()
        # Keep intake valid while proving the wide-camera approval cannot be retargeted.
        self.p['target_episodes'].append('02')
        row['episode'] = '02'
        self.scene['episode'] = '02'
        self.b['story_units'][0]['episode'] = '02'
        with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_DECLARATION'):
            self.first_prepare()

    def test_row_rebound_to_other_actual_source_unit_is_rejected(self):
        _, _, row = self.bound_pair()
        self.b['story_units'][0]['id'] = 'different_unit'
        self.scene['source_ids'] = ['different_unit']
        for event in self.scene['events']:
            event['unit_ids'] = ['different_unit']
        for shot in self.raw:
            shot['speech'][0]['unit_id'] = 'different_unit'
        a, b = map(self.camera, self.raw)
        row['wide_pair'] = [self.projection(a), self.projection(b)]
        row['wide_source_units'] = ['different_unit']
        row['pair_sha256'] = pc.adjacency_pair_subject(a, b, contexts=True)
        with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_DECLARATION'):
            self.first_prepare()

    def test_same_quote_from_different_source_is_rejected(self):
        _, _, row = self.bound_pair()
        other = self.root / 'unreviewed.txt'
        other.write_text(row['wide_approval_quote'], encoding='utf-8')
        row['source'] = {'path': other.name, 'sha256': hashlib.sha256(other.read_bytes()).hexdigest()}
        with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_DECLARATION'):
            self.first_prepare()

    def test_missing_scope_file_cannot_authorize(self):
        _, _, row = self.bound_pair()
        row.pop('wide_scope')
        with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_DECLARATION'):
            self.first_prepare()

    def test_changed_original_text_with_same_unit_id_is_rejected(self):
        self.bound_pair()
        unit = self.b['story_units'][0]
        unit['text'] = 'X' + unit['text'][1:]
        with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_DECLARATION'):
            self.first_prepare()

    def test_same_grant_cannot_authorize_multiple_pairs(self):
        _, _, row = self.bound_pair()
        other = copy.deepcopy(row)
        other['pair_sha256'] = '0' * 64
        self.p['config']['camera_policy']['adjacency_exceptions'].append(other)
        with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_DECLARATION'):
            self.first_prepare()

    def test_explicit_denial_is_not_approval(self):
        _, _, row = self.bound_pair()
        path = self.root / row['source']['path']
        for statement in ('Wide shots are not permitted.', '不可以使用全景。',
                          '未批准全景。', '全景不允许。'):
            with self.subTest(statement=statement):
                path.write_text(statement, encoding='utf-8')
                row['source']['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
                row['wide_approval_quote'] = statement
                base.attach_scope(self.root, row, self.b['story_units'])
                with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_DECLARATION'):
                    self.first_prepare()

    def test_approval_with_a_duration_limit_is_not_denial(self):
        _, _, row = self.bound_pair()
        path = self.root / row['source']['path']
        statement = '允许两个全景，但每镜不得超过3秒。'
        path.write_text(statement, encoding='utf-8')
        row['source']['sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
        row['wide_approval_quote'] = statement
        base.attach_scope(self.root, row, self.b['story_units'])
        self.assertEqual(self.first_prepare()['camera_context']['size'], '全景')

    def test_equivalent_absolute_source_after_rebase_remains_usable(self):
        _, _, row = self.bound_pair()
        row['source']['path'] = str((self.root / row['source']['path']).absolute())
        self.assertEqual(self.first_prepare()['camera_context']['size'], '全景')

    def test_audio_reference_rejected_without_audio_io(self):
        _, _, row = self.bound_pair()
        old_stat, old_open = os.stat, Path.open

        def guarded_stat(path, *args, **kwargs):
            if Path(path).suffix.lower() == '.mp3':
                raise AssertionError('audio stat')
            return old_stat(path, *args, **kwargs)

        def guarded_open(path, *args, **kwargs):
            if path.suffix.lower() == '.mp3':
                raise AssertionError('audio opened')
            return old_open(path, *args, **kwargs)

        with patch.object(os, 'stat', guarded_stat), patch.object(Path, 'open', guarded_open):
            for field in ('source', 'wide_scope'):
                with self.subTest(field=field):
                    previous = row[field]
                    row[field] = {'path': 'audio.mp3', 'sha256': '0' * 64}
                    with self.assertRaisesRegex(ValueError, 'DRAFT_CAMERA_DECLARATION'):
                        self.first_prepare()
                    base.w.rebase_refs(row, self.root, self.root / 'moved')
                    row[field] = previous

    def test_native_check_and_both_snapshot_scopes_do_not_probe_audio_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            f = base.Fixture(Path(folder) / 'task')
            f.p['workflow_contract_version'] = '1.6.7-a'
            f.p['config']['camera_policy']['adjacency_exceptions'] = [
                {'source': {'path': 'SYNTHETIC-authorization.mp3', 'sha256': '0' * 64},
                 'wide_scope': {'path': 'SYNTHETIC-scope.json', 'sha256': '0' * 64}}]
            base.w.save_task(f.pp, f.p, f.rp, f.r, f.bp, f.b)
            old_open, old_stat = Path.open, os.stat
            def no_audio_open(path, *a, **k):
                if path.suffix.lower() in ('.mp3', '.wav'):
                    raise AssertionError('audio opened')
                return old_open(path, *a, **k)
            def no_audio_stat(path, *a, **k):
                if isinstance(path, (str, os.PathLike)) and Path(path).suffix.lower() in ('.mp3', '.wav'):
                    raise AssertionError('audio stat')
                return old_stat(path, *a, **k)
            with patch.object(Path, 'open', no_audio_open), patch.object(os, 'stat', no_audio_stat):
                self.assertTrue(base.w.snapshot(f.pp))
                self.assertTrue(base.w.snapshot(f.pp, f.b['segments'][0]['id'], scope='semantic'))
                report = base.w.check(f.pp, 'draft')
            self.assertEqual(report['status'], 'BLOCKED')
            self.assertTrue(any(e['code'] == 'ADJACENCY_EXCEPTION_INVALID_OR_STALE' for e in report['errors']))


if __name__ == '__main__':
    unittest.main()
