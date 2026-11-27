"""Actual local transaction controls; cached-angle alignment is not camera approval."""
import copy
import tempfile
import unittest
from pathlib import Path

from test_workflow import Fixture, w
import column_patch as cp
from production_contract import adjacent_camera_errors


class ColumnAngleMirror(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='angle-mirror-')
        self.root = Path(self.tmp.name)
        self.f = Fixture(self.root / 'fixture')
        self.f.synthetic_auto_production = False
        self.f.p['workflow_contract_version'] = '1.6.7-a'
        self.shot = self.f.b['segments'][0]['shots'][0]
        self.shot.update(angle_key='old-mirror', photography={
            'relation': 'cut', 'viewpoint_key': 'old-mirror', 'body': 'fixed',
            'optics': 'none', 'time_mode': 'normal', 'camera_pos': '门内左侧',
            'camera_angle': '平视', 'camera_height_m': 1.4, 'camera_distance_m': 2,
            'lens_mm': 50, 'aperture': 4, 'dof': '面部清楚',
            'composition': ['Image1001胸部以上']})
        self.f.save()

    def tearDown(self):
        self.tmp.cleanup()

    def patch(self, viewpoint='new-selected', **photo_fields):
        photo = copy.deepcopy(self.shot['photography'])
        photo.update(viewpoint_key=viewpoint, camera_pos='门内右侧', **photo_fields)
        patch = {'protocol': 'prompt-column-patch/1', 'project_id': self.f.pid,
                 'before': cp.generation(w, self.f.pp), 'shots': [{
                     'target': 'EP01_A/shot01', 'before_sha256': w.object_hash(self.shot),
                     'set': {'photography': photo}}]}
        path = self.root / 'patch.json'
        w.write(path, patch)
        return path

    def apply(self, path):
        backup = self.root / 'backup.json'
        cp.apply(w, self.f.pp, path, backup, True)
        self.f.read()
        return self.f.b['segments'][0]['shots'][0], backup

    def test_mirrored_angle_updates_with_selected_view_and_restores_exact_bytes(self):
        before = cp.generation(w, self.f.pp)
        framing, motion = self.shot['framing'], self.shot['motion']
        path = self.patch()
        self.assertEqual(cp.apply(w, self.f.pp, path)['status'], 'COLUMN_PATCH_PREVIEW_NOT_WRITTEN')
        self.assertEqual(cp.generation(w, self.f.pp), before)
        current, backup = self.apply(path)
        self.assertEqual(current['angle_key'], 'new-selected')
        self.assertEqual((current['framing'], current['motion']), (framing, motion))
        applied = cp.generation(w, self.f.pp)
        self.assertEqual(cp.apply(w, self.f.pp, path)['status'], 'COLUMN_PATCH_ALREADY_CURRENT')
        self.assertEqual(cp.generation(w, self.f.pp), applied)
        cp.restore(w, self.f.pp, backup, True)
        self.assertEqual(cp.generation(w, self.f.pp), before)

    def test_different_real_view_no_longer_gets_stale_duplicate_angle(self):
        previous = {'size': '特写', 'motion': 'dolly_in', 'angle_key': 'old-mirror'}
        current, _ = self.apply(self.patch())
        self.assertNotIn('ADJACENT_SAME_ANGLE_COMPOSITION', adjacent_camera_errors(previous, current))

    def test_proven_derived_camera_and_framing_follow_selected_photography(self):
        self.shot.update(camera=w.column_contract.motion_text(self.shot),
                         framing='；'.join(self.shot['photography']['composition']))
        self.f.save()
        protected={k:copy.deepcopy(self.shot[k]) for k in ('picture','speech','duration','action_ids')}
        before=cp.generation(w,self.f.pp)
        current,backup=self.apply(self.patch(body='dolly_in',direction='由门框推近右手',
                                             composition=['Image1001右手与门框']))
        self.assertEqual(current['motion'],'dolly_in')
        self.assertEqual(current['camera'],w.column_contract.motion_text(current))
        self.assertEqual(current['framing'],'Image1001右手与门框')
        self.assertEqual({k:current[k] for k in protected},protected)
        cp.restore(w,self.f.pp,backup,True)
        self.assertEqual(cp.generation(w,self.f.pp),before)

    def test_independent_and_source_camera_framing_are_not_rewritten(self):
        for source in (False,True):
            with self.subTest(source=source):
                self.f.b['segments'][0]['shots'][0]=self.shot
                self.shot.update(camera='独立记录的机身描述',framing='独立来源的取景记录')
                if source:self.shot['remake_binding']={'execution_mode':'source_transfer'}
                self.f.save()
                current,backup=self.apply(self.patch(body='dolly_in',direction='向门边推近',
                                                     composition=['Image1001手与门沿']))
                self.assertEqual(current['camera'],'独立记录的机身描述')
                self.assertEqual(current['framing'],'独立来源的取景记录')
                backup.unlink()

    def test_selected_same_neighbor_view_is_no_longer_missed_by_old_angle(self):
        previous = {'size': '特写', 'motion': 'dolly_in', 'angle_key': 'new-selected'}
        current, _ = self.apply(self.patch())
        self.assertIn('ADJACENT_SAME_ANGLE_COMPOSITION', adjacent_camera_errors(previous, current))

    def test_legacy_independent_empty_nonstring_or_inexact_angle_is_not_guessed(self):
        for value in ('legacy-manual', '', ' ', None, 12, 'old-mirror '):
            with self.subTest(value=value):
                self.shot['angle_key'] = value
                self.f.save()
                path = self.patch()
                current, _ = self.apply(path)
                self.assertEqual(current['angle_key'], value)
                (self.root / 'backup.json').unlink()
                self.f.b['segments'][0]['shots'][0] = self.shot

    def test_blank_old_mirror_and_invalid_new_view_are_not_filled(self):
        self.shot['angle_key'] = self.shot['photography']['viewpoint_key'] = ' '
        self.f.save()
        current, backup = self.apply(self.patch())
        self.assertEqual(current['angle_key'], ' ')
        backup.unlink()
        self.shot['angle_key'] = self.shot['photography']['viewpoint_key'] = 'old-mirror'
        for value in ('', ' ', None, 12):
            with self.subTest(value=value):
                self.f.b['segments'][0]['shots'][0] = self.shot
                self.f.save()
                current, backup = self.apply(self.patch(value))
                self.assertEqual(current['angle_key'], 'old-mirror')
                backup.unlink()

    def test_noop_does_not_heal_preexisting_independent_angle(self):
        self.shot['angle_key'] = 'legacy-manual'
        self.f.save()
        path = self.patch('old-mirror')
        patch = w.load(path)
        patch['shots'][0]['set']['photography'] = copy.deepcopy(self.shot['photography'])
        patch['before']['batch.json'] = '0' * 64
        w.write(path, patch)
        before = cp.generation(w, self.f.pp)
        self.assertEqual(cp.apply(w, self.f.pp, path)['status'], 'COLUMN_PATCH_ALREADY_CURRENT')
        self.assertEqual(cp.generation(w, self.f.pp), before)

    def test_actual_changes_with_stale_before_or_later_bad_row_never_write(self):
        for failure in ('subject', 'generation', 'later_row'):
            with self.subTest(failure=failure):
                path = self.patch()
                patch = w.load(path)
                if failure == 'subject':
                    patch['shots'][0]['before_sha256'] = '0' * 64
                elif failure == 'generation':
                    patch['before']['batch.json'] = '0' * 64
                else:
                    patch['shots'].append({'target': 'EP01_A/shot02', 'before_sha256': '0' * 64,
                                           'set': {'motion': 'dolly_in'}})
                w.write(path, patch)
                before = cp.generation(w, self.f.pp)
                with self.assertRaises(ValueError):
                    cp.apply(w, self.f.pp, path, self.root / 'bad-backup', True)
                self.assertEqual(cp.generation(w, self.f.pp), before)
                self.assertFalse((self.root / 'bad-backup').exists())

    def test_restore_rejects_later_edit_without_changing_it(self):
        _, backup = self.apply(self.patch())
        self.f.b['segments'][0]['shots'][0]['picture'] += '；原人物仍在门边。'
        self.f.save()
        before = cp.generation(w, self.f.pp)
        with self.assertRaisesRegex(ValueError, 'LATER_EDIT_CONFLICT'):
            cp.restore(w, self.f.pp, backup, True)
        self.assertEqual(cp.generation(w, self.f.pp), before)


if __name__ == '__main__':
    unittest.main()
