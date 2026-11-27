"""R191 copy output and transactional local repair on the native offline fixture."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_workflow167 import fixed_fixture, fx, w
import column_contract
import column_patch
import prompt_presentation
import production_contract
import segment_patch


class DistinctCopyTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.f = fixed_fixture(self.root / 'fixture')
        self.f.p['distinct_shot_contract'] = 'visible-cut/1'
        self.a, self.b = self.f.b['segments']
        for shot, composition in zip(self.a['shots'] + self.b['shots'],
                ('Image1001面部近景', '纸页登记栏', 'Image1001侧脸', '右手指尖与笔尖同框')):
            shot['photography']['composition'] = [composition]
            shot['photography'].update(body='fixed', optics='none', camera_note='')
            shot['motion'] = 'fixed'
        self.f.save()
        self.f.p['_path'] = str(self.f.pp)

    def test_native_copy_and_export_keep_reviewed_framing(self):
        files = fx.compile_export(w, self.f.pp)
        parsed = fx._HTML()
        parsed.feed(files['00_提示词.html']['text'])
        for segment in (self.a, self.b):
            body = w.render_segment(self.f.p, self.f.r, self.f.b, segment)
            self.assertEqual(body, parsed.pre['prompt-' + segment['id']])
            for shot in segment['shots']:
                self.assertIn(shot['photography']['composition'][0], body)

    def test_collapsed_public_columns_block_within_and_across_segments(self):
        # Distinct authored shots, but a defective display template renders one view.
        native = column_contract.lens_text
        for seg, first, collapsed, pair in (
                (self.a, self.a['shots'][0], self.a['shots'][1], 'EP01_A/shot01 → EP01_A/shot02'),
                (self.b, self.a['shots'][-1], self.b['shots'][0], 'EP01_A/shot02 → EP01_B/shot01')):
            with mock.patch.object(column_contract, 'lens_text',
                    side_effect=lambda sh: native(first if sh == collapsed else sh)), \
                    mock.patch.object(column_contract, 'motion_text', side_effect=lambda sh:
                                      '轻推' if sh == collapsed else '固定机位'):
                with self.subTest(pair=pair), self.assertRaisesRegex(ValueError,
                        'VISIBLE_CUT_COPY_FRAME_REPEATED:' + pair):
                    w.render_segment(self.f.p, self.f.r, self.f.b, seg)
                with self.assertRaisesRegex(ValueError, 'VISIBLE_CUT_COPY_FRAME_REPEATED'):
                    fx.compile_export(w, self.f.pp)
        with mock.patch.object(column_contract, 'lens_text', return_value='同一桌面中景'):
            self.f.p.pop('distinct_shot_contract')
            self.assertIn('同一桌面中景', w.render_segment(self.f.p, self.f.r, self.f.b, self.b))

    def test_varying_lens_labels_cannot_hide_loss_of_the_reviewed_composition(self):
        with mock.patch.object(column_contract, 'lens_text', side_effect=lambda sh: sh['size'] + '；桌边人物'):
            with self.assertRaisesRegex(ValueError, 'VISIBLE_CUT_COPY_FRAME_LOST:EP01_A/shot01'):
                fx.compile_export(w, self.f.pp)

    def test_column_patch_rechecks_both_sides_before_writing(self):
        # Give the first B shot exactly the preceding A closing view, then its next view.
        target = self.b['shots'][0]
        before = column_patch.generation(w, self.f.pp)
        for duplicate, pair in ((self.a['shots'][-1], 'EP01_A/shot02 → EP01_B/shot01'),
                                (self.b['shots'][1], 'EP01_B/shot01 → EP01_B/shot02')):
            patch = self.root / 'patch.json'
            photo = copy.deepcopy(duplicate['photography'])
            photo['relation'] = 'cut'
            w.write(patch, {'protocol': 'prompt-column-patch/1', 'project_id': self.f.pid,
                'before': before, 'shots': [{'target':'EP01_B/shot01',
                'before_sha256': w.object_hash(target), 'set': {'photography': photo}}]})
            with self.subTest(pair=pair), self.assertRaisesRegex(ValueError, 'VISIBLE_CUT_.*' + pair):
                column_patch.apply(w, self.f.pp, patch, self.root / 'backup.json', True)
            self.assertEqual(before, column_patch.generation(w, self.f.pp))
            self.assertFalse((self.root / 'backup.json').exists())

    def test_segment_repair_checks_outgoing_edge_and_leaves_unrelated_episode_alone(self):
        self.b['shots'][0]['photography'] = copy.deepcopy(self.a['shots'][-1]['photography'])
        with self.assertRaisesRegex(ValueError, 'EP01_A/shot02 → EP01_B/shot01'):
            segment_patch._check_replacement_views(self.f.p, self.f.b, self.a['id'])
        self.b['episode'] = '02'
        with self.assertRaisesRegex(ValueError, 'EP01_A/shot02 → EP01_B/shot01'):
            segment_patch._check_replacement_views(self.f.p, self.f.b, self.a['id'])
        self.b['shots'][0]['photography']['relation'] = 'opening'
        segment_patch._check_replacement_views(self.f.p, self.f.b, self.a['id'])

    def test_local_patch_can_refresh_an_ambiguous_pair_without_a_new_segment(self):
        previous, target = self.b['shots']
        photo = dict(target['photography'], camera_pos=previous['photography']['camera_pos'],
                     camera_angle=previous['photography']['camera_angle'],
                     composition=['门框压住右缘，Image1001左侧脸留在画面左侧'])
        next_shot = dict(target, photography=photo)
        self.assertEqual(production_contract.visible_cut_errors(previous, next_shot),
                         ['VISIBLE_CUT_REVIEW_REQUIRED'])
        review = {'reviewer': 'fixture observer', 'previous_end': 'Image1001侧脸',
                  'current_open': '门框压住右缘', 'visible_change': '开幅用门框框住左侧人物形成新的前后层次',
                  'pair_sha256': production_contract.visible_cut_subject(previous, target)}
        patch = self.root / 'review-patch.json'
        data = {'protocol': 'prompt-column-patch/1', 'project_id': self.f.pid,
                'before': column_patch.generation(w, self.f.pp), 'shots':[{'target': 'EP01_B/shot02',
                'before_sha256': w.object_hash(target), 'set': {'photography': photo, 'visible_cut_review': review}}]}
        w.write(patch, data)
        with self.assertRaisesRegex(ValueError, 'VISIBLE_CUT_REVIEW_REQUIRED'):
            column_patch.apply(w, self.f.pp, patch)
        review['pair_sha256'] = production_contract.visible_cut_subject(previous, next_shot)
        w.write(patch, data)
        result = column_patch.apply(w, self.f.pp, patch, self.root / 'review-backup.json', True)
        self.assertEqual(result['status'], 'COLUMN_PATCH_APPLIED_NOT_REVIEWED')
        saved = w.read_task(self.f.pp)[-1]
        self.assertEqual(saved['segments'][-1]['shots'][-1]['visible_cut_review'], review)

    def test_invalid_marker_cannot_fall_back_to_historical_display(self):
        self.f.p['distinct_shot_contract'] = None
        with self.assertRaisesRegex(ValueError, 'DISTINCT_SHOT_CONTRACT_INVALID'):
            prompt_presentation.version(self.f.p)


if __name__ == '__main__':
    unittest.main()
