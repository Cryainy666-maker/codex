"""Synthetic segment replacement tests; no generated or inspected media."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch as mock_patch

import test_workflow as fixture_module
from test_workflow import Fixture, w
from test_presentation104 import current_fixture
import column_patch
import production_contract as production
import segment_patch as sp
from first_draft import _header_shots_subject
from segment_reflow import _header_values


class SegmentReplacement(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='segment-replace-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        # Fixture paths are inert byte placeholders, not generated image/audio media.
        with mock_patch.object(fixture_module, 'png', return_value=b'SYNTHETIC IMAGE PLACEHOLDER'), \
             mock_patch.object(Fixture, 'wav', side_effect=lambda p, seconds: p.write_bytes(b'SYNTHETIC AUDIO PLACEHOLDER')):
            self.f = Fixture(self.root / 'fixture')
        current_fixture(self.f)
        self.f.read()
        for segment in self.f.b['segments']:
            for shot in segment['shots']:
                shot['state_facts'] = {'start': {'ines': {'space': '门内'}},
                                       'end': {'ines': {'space': '门内'}}, 'actions': []}
        w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        self.f.read()
        self.auth = self.root / 'authorization.txt'
        self.auth.write_text('SYNTHETIC segment replacement authorization', encoding='utf8')
        self.patch_file = self.root / 'patch.json'
        self.backup = self.root / 'backup.json'

    def files(self):
        return {name: (self.f.pp.parent / name).read_bytes() for name in column_patch.NAMES}

    def template(self):
        item = sp.template(w, self.f.pp, 'EP01_A')
        item.update(reason='SYNTHETIC precise segment change', source=w.ref(self.auth, self.f.pp.parent))
        return item

    @staticmethod
    def renumber(segment):
        previous = segment['shots'][0]['continuity']['from']
        for i, shot in enumerate(segment['shots'], 1):
            shot['continuity']['from'] = previous
            previous = segment['id'] + '/shot%02d' % i

    def insert_silent(self, patch):
        segment = patch['replacement']
        new = copy.deepcopy(segment['shots'][0])
        new['speech'] = []
        new['action_ids'] = []
        new['state_facts']['start'] = copy.deepcopy(new['state_facts']['end'])
        segment['shots'].insert(1, new)
        self.renumber(segment)
        return patch

    def write_patch(self, patch):
        w.write(self.patch_file, patch)
        return self.patch_file

    def cli(self, *args):
        result = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(w.PACKAGE / 'scripts/prompt_workflow.py'),
            *map(str, args)], capture_output=True, text=True, encoding='utf8', cwd=self.root)
        return result.returncode, json.loads(result.stdout)

    def revision(self):
        self.f.read()
        errors = []
        def check(ref, root, where):
            path = production.path_of(ref, root)
            if not path.is_file() or w.digest(path) != ref['sha256']:
                errors.append(('FILE_CHANGED', where))
        result = production.revision_changes(self.f.p, self.f.b, self.f.pp.parent, check,
            lambda *row: errors.append(row), self.f.names)
        return {row[0] for row in errors}, result

    def test_cli_template_preview_apply_and_restore_exact_bytes(self):
        before = self.files()
        self.assertNotIn('plan', self.f.p.get('sources', {}))
        code, template = self.cli('segment-replace', '--project', self.f.pp, '--segment', 'EP01_A')
        self.assertEqual(code, 0, template)
        self.assertEqual(before, self.files())
        template.update(reason='SYNTHETIC authorization', source=w.ref(self.auth, self.f.pp.parent))
        self.insert_silent(template)
        self.write_patch(template)
        code, preview = self.cli('segment-replace', '--project', self.f.pp, '--segment', 'EP01_A', '--patch', self.patch_file)
        self.assertEqual((code, preview['status']), (0, 'SEGMENT_PATCH_PREVIEW_NOT_WRITTEN'))
        self.assertEqual(before, self.files())
        code, result = self.cli('segment-replace', '--project', self.f.pp, '--segment', 'EP01_A',
                                '--patch', self.patch_file, '--backup', self.backup, '--yes')
        self.assertEqual(code, 0, result)
        self.assertEqual(result['status'], 'SEGMENT_PATCH_APPLIED_NOT_REVIEWED')
        self.f.read()
        self.assertEqual(self.f.b['segments'][1]['shots'][0]['continuity']['from'], 'EP01_A/shot03')
        saved_before = w.load(self.backup.with_name(self.backup.name + '.before-batch.json'))
        units = {unit['id']: unit for unit in self.f.b['story_units']}
        self.assertEqual(sp._spoken(self.f.b['segments'][0], units), sp._spoken(saved_before['segments'][0], units))
        code, restored = self.cli('column-restore', '--project', self.f.pp, '--backup', self.backup, '--yes')
        self.assertEqual((code, restored['status']), (0, 'COLUMN_RESTORED_NOT_REVIEWED'))
        self.assertEqual(before, self.files())

    def test_insert_and_delete_silent_and_split_speech_preserve_coverage(self):
        item = self.insert_silent(self.template())
        result, repairs = sp.derive(self.f.b, item)
        self.assertEqual(len(result['segments'][0]['shots']), 3)
        expected_next = copy.deepcopy(self.f.b['segments'][1])
        expected_next['shots'][0]['continuity']['from'] = 'EP01_A/shot03'
        self.assertEqual(result['segments'][1], expected_next)
        self.assertEqual(repairs[0]['field'], 'continuity.from')
        segment = item['replacement']
        del segment['shots'][1]
        self.renumber(segment)
        self.assertEqual(len(sp.derive(self.f.b, item)[0]['segments'][0]['shots']), 2)
        first = segment['shots'][0]
        fragment = first['speech'][0]
        mid = (fragment['start'] + fragment['end']) // 2
        split = copy.deepcopy(first)
        split['action_ids'] = []
        first['speech'][0]['end'] = mid
        first['speech'][0]['window_end'] = 1
        split['speech'][0].update(start=mid, window_start=0, window_end=1)
        split['state_facts']['start'] = copy.deepcopy(first['state_facts']['end'])
        segment['shots'].insert(1, split)
        self.renumber(segment)
        candidate, _ = sp.derive(self.f.b, item)
        units = {unit['id']: unit for unit in self.f.b['story_units']}
        self.assertEqual(sp._spoken(candidate['segments'][0], units), sp._spoken(self.f.b['segments'][0], units))

    def test_delete_existing_silent_shot_keeps_successor_and_other_fields(self):
        inserted, _ = sp.derive(self.f.b, self.insert_silent(self.template()))
        old = copy.deepcopy(inserted['segments'][0])
        replacement = copy.deepcopy(old)
        del replacement['shots'][1]
        self.renumber(replacement)
        item = {'protocol': sp.PROTOCOL, 'project_id': inserted['project_id'],
                'segment_id': old['id'], 'before_segment_sha256': sp.hashed(old), 'replacement': replacement}
        candidate, repairs = sp.derive(inserted, item)
        self.assertEqual(len(candidate['segments'][0]['shots']), 2)
        units = {unit['id']: unit for unit in self.f.b['story_units']}
        self.assertEqual(sp._spoken(candidate['segments'][0], units), sp._spoken(old, units))
        expected = copy.deepcopy(inserted['segments'][1])
        expected['shots'][0]['continuity']['from'] = 'EP01_A/shot02'
        self.assertEqual(candidate['segments'][1], expected)
        self.assertEqual(len(repairs), 1)

    def test_stale_next_header_cannot_be_recertified_by_from_repair(self):
        original = copy.deepcopy(self.f.b)
        next_segment = original['segments'][1]
        next_segment['header_context'] = {'protocol': 'shot-header-context/1', 'shots_sha256': '0' * 64,
            'values': [{key: next_segment.get(key, '') for key in ('global_scene', 'constraints', 'sound')} for _ in next_segment['shots']]}
        item = self.insert_silent(self.template())
        with self.assertRaisesRegex(ValueError, 'HEADER_CONTEXT_STALE'):
            sp.derive(original, item)

    def test_valid_next_header_changes_only_predecessor_and_derived_digest(self):
        original = copy.deepcopy(self.f.b)
        next_segment = original['segments'][1]
        next_segment['header_context'] = {'protocol': 'shot-header-context/1',
            'shots_sha256': _header_shots_subject(next_segment['shots']),
            'values': [{key: next_segment.get(key, '') for key in ('global_scene', 'constraints', 'sound')} for _ in next_segment['shots']]}
        _header_values(next_segment)
        item = self.insert_silent(self.template())
        result, _ = sp.derive(original, item)
        after = result['segments'][1]
        _header_values(after)
        expected = copy.deepcopy(next_segment)
        expected['shots'][0]['continuity']['from'] = 'EP01_A/shot03'
        expected['header_context']['shots_sha256'] = _header_shots_subject(expected['shots'])
        self.assertEqual(after, expected)

    def test_stale_subject_scope_coverage_window_actions_boundary_and_header_rejected(self):
        for case in ('subject', 'scope', 'missing', 'duplicate', 'route', 'short', 'actions', 'boundary', 'header'):
            with self.subTest(case=case):
                item = self.template()
                seg = item['replacement']
                first = seg['shots'][0]
                if case == 'subject': item['before_segment_sha256'] = '0' * 64
                elif case == 'scope': seg['episode'] = '02'
                elif case == 'missing': first['speech'][0]['end'] -= 1
                elif case == 'duplicate': first['speech'].append(copy.deepcopy(first['speech'][0]))
                elif case == 'route': first['speech'][0]['voice_id'] = 'other'
                elif case == 'short': first['speech'][0]['window_end'] -= .1
                elif case == 'actions': first['action_ids'] = []
                elif case == 'boundary': seg['shots'][-1]['state_facts']['end'] = {'unrelated': {}}
                else: seg['header_context'] = {'protocol': 'shot-header-context/1', 'shots_sha256': '0' * 64, 'values': []}
                with self.assertRaises(ValueError): sp.derive(self.f.b, item)

    def test_generation_and_authorization_reject_without_write(self):
        for case in ('generation', 'authorization'):
            with self.subTest(case=case):
                item = self.insert_silent(self.template())
                if case == 'generation': item['before']['batch.json'] = '0' * 64
                else: item['source']['sha256'] = '0' * 64
                self.write_patch(item)
                before = self.files()
                with self.assertRaises(ValueError): sp.apply(w, self.f.pp, 'EP01_A', self.patch_file, self.backup, True)
                self.assertEqual(before, self.files())
                self.assertFalse(self.backup.exists())

    def test_later_edit_not_current_and_restore_refuses_third_generation(self):
        self.write_patch(self.insert_silent(self.template()))
        sp.apply(w, self.f.pp, 'EP01_A', self.patch_file, self.backup, True)
        self.f.read()
        self.f.b['segments'][0]['shots'][0]['picture'] += '；人工后续修改。'
        w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        before = self.files()
        with self.assertRaisesRegex(ValueError, 'SEGMENT_PATCH_LATER_EDIT_CONFLICT'):
            sp.apply(w, self.f.pp, 'EP01_A', self.patch_file)
        with self.assertRaisesRegex(ValueError, 'COLUMN_RESTORE_LATER_EDIT_CONFLICT'):
            column_patch.restore(w, self.f.pp, self.backup, True)
        self.assertEqual(before, self.files())

    def test_changed_authorization_and_before_snapshot_block_protection(self):
        self.write_patch(self.insert_silent(self.template()))
        sp.apply(w, self.f.pp, 'EP01_A', self.patch_file, self.backup, True)
        errors, _ = self.revision()
        self.assertNotIn('SEGMENT_REPLACEMENT_AUTHORIZATION_INVALID', errors)
        old_auth = self.auth.read_bytes()
        self.auth.write_text('CHANGED', encoding='utf8')
        self.assertIn('SEGMENT_REPLACEMENT_AUTHORIZATION_INVALID', self.revision()[0])
        self.auth.write_bytes(old_auth)
        before_file = self.backup.with_name(self.backup.name + '.before-batch.json')
        before_file.write_text('changed', encoding='utf8')
        self.assertIn('SEGMENT_REPLACEMENT_AUTHORIZATION_INVALID', self.revision()[0])

    def test_prior_revision_protection_is_not_bypassed(self):
        baseline = self.root / 'baseline.json'
        original = copy.deepcopy(self.f.b)
        w.write(baseline, {'protocol': 'prompt-protection-baseline/1', 'project_id': self.f.pid,
                           'segments': original['segments']})
        self.f.p['sources']['protection_baseline'] = w.ref(baseline, self.f.pp.parent)
        self.f.b['change_control'] = {'mode': 'revision'}
        self.f.b['segments'][0]['shots'][0]['speech'][0]['end'] -= 1
        w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        self.write_patch(self.insert_silent(self.template()))
        sp.apply(w, self.f.pp, 'EP01_A', self.patch_file, self.backup, True)
        errors, report = self.revision()
        self.assertIn('PROTECTED_SOUND_TIMING_OR_SOURCE_CHANGED', errors)
        self.assertFalse(report['protected_unchanged'])

    def test_replacement_requires_revision_mode(self):
        self.write_patch(self.insert_silent(self.template()))
        sp.apply(w, self.f.pp, 'EP01_A', self.patch_file, self.backup, True)
        self.f.read()
        self.f.b['change_control']['mode'] = 'initial'
        w.save_task(self.f.pp, self.f.p, self.f.rp, self.f.r, self.f.bp, self.f.b)
        errors, report = self.revision()
        self.assertIn('SEGMENT_REPLACEMENT_AUTHORIZATION_INVALID', errors)
        self.assertFalse(report['protected_unchanged'])

    def test_global_and_local_snapshots_bind_actual_authorization_and_ancestor_bytes(self):
        self.write_patch(self.insert_silent(self.template()))
        sp.apply(w, self.f.pp, 'EP01_A', self.patch_file, self.backup, True)
        before_file = self.backup.with_name(self.backup.name + '.before-batch.json')
        def snapshots():
            return (w.snapshot(self.f.pp, scope='semantic'),
                    w.snapshot(self.f.pp, segment_id='EP01_A', scope='semantic'))
        original = snapshots()
        for path in (self.auth, self.patch_file, before_file):
            with self.subTest(path=path.name):
                prior = path.read_bytes()
                path.write_bytes(prior + b' ')
                try:
                    current = snapshots()
                    self.assertNotEqual(original[0], current[0])
                    self.assertNotEqual(original[1], current[1])
                finally:
                    path.write_bytes(prior)

    def test_two_generations_bind_prior_authorization_and_snapshot(self):
        self.write_patch(self.insert_silent(self.template()))
        sp.apply(w, self.f.pp, 'EP01_A', self.patch_file, self.backup, True)
        first_before = self.backup.with_name(self.backup.name + '.before-batch.json')
        auth2 = self.root / 'authorization-2.txt'
        auth2.write_text('SYNTHETIC second authorization', encoding='utf8')
        second = self.template()
        second['source'] = w.ref(auth2, self.f.pp.parent)
        second['replacement']['shots'][1]['picture'] += '；第二次设计。'
        second_file, backup2 = self.root / 'patch-2.json', self.root / 'backup-2.json'
        w.write(second_file, second)
        sp.apply(w, self.f.pp, 'EP01_A', second_file, backup2, True)
        original = (w.snapshot(self.f.pp, scope='semantic'), w.snapshot(self.f.pp, segment_id='EP01_A', scope='semantic'))
        for path in (self.auth, self.patch_file, first_before):
            with self.subTest(path=path.name):
                prior = path.read_bytes()
                path.write_bytes(prior + b' ')
                try:
                    self.assertNotEqual(original[0], w.snapshot(self.f.pp, scope='semantic'))
                    self.assertNotEqual(original[1], w.snapshot(self.f.pp, segment_id='EP01_A', scope='semantic'))
                    self.assertIn('SEGMENT_REPLACEMENT_AUTHORIZATION_INVALID', self.revision()[0])
                finally:
                    path.write_bytes(prior)


if __name__ == '__main__': unittest.main()
