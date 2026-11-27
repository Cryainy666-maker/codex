import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).parents[1] / 'scripts/rename_episodes.py'
spec = importlib.util.spec_from_file_location('renamer', SCRIPT)
renamer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(renamer)
SCRATCH = Path('D:/ai/chatgpt/CodexData/temp/episode-file-renamer-tests')


class RenameTests(unittest.TestCase):
    def setUp(self):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=SCRATCH)
        self.folder = Path(self.temp.name).resolve()
        assert self.folder.parent == SCRATCH.resolve()
        self.addCleanup(self.temp.cleanup)

    def files(self, *names):
        for name in names:
            (self.folder / name).write_bytes(('video-content-' + name).encode('utf-8'))

    def plan(self, mapping=None):
        return renamer.make_plan(self.folder, '881313', mapping)

    def apply(self, plan):
        return renamer.apply_plan(plan, self.folder / 'logs')

    def test_original_mixed_25_episode_batch_and_content(self):
        names = [f'{i}.mp4' if i <= 18 else f'两个房间没有一个给我_{i}_j_朱霄.mp4' for i in range(1, 26)]
        self.files(*names, '说明.txt')
        before = {i: hashlib.sha256((self.folder / name).read_bytes()).hexdigest() for i, name in enumerate(names, 1)}
        plan = self.plan()
        self.assertEqual([r['episode'] for r in plan['files']], list(range(1, 26)))
        self.assertTrue(all((self.folder / name).exists() for name in names))
        result = self.apply(plan)
        self.assertEqual(result['renamed'], 25)
        for i, digest in before.items():
            self.assertEqual(hashlib.sha256((self.folder / f'881313-{i}.mp4').read_bytes()).hexdigest(), digest)
        self.assertTrue((self.folder / '说明.txt').exists())
        self.assertEqual(json.loads(Path(result['log']).read_text(encoding='utf-8'))['status'], 'VERIFIED')
        self.assertEqual(self.apply(self.plan())['status'], 'NO_CHANGES')

    def test_alternative_names_and_new_prefix(self):
        self.files('EP03.MP4', '第10集.mov', '999999-20.mkv')
        self.apply(self.plan())
        self.assertTrue((self.folder / '881313-3.MP4').exists())
        self.assertTrue((self.folder / '881313-10.mov').exists())
        self.assertTrue((self.folder / '881313-20.mkv').exists())

    def test_duplicate_episode_different_formats_stops(self):
        self.files('5.mp4', '第5集.mov')
        with self.assertRaisesRegex(ValueError, '重复'):
            self.plan()
        self.assertTrue((self.folder / '5.mp4').exists())

    def test_duplicate_exact_target_stops_without_mutation(self):
        self.files('1.mp4', '第1集.mp4')
        with self.assertRaises(ValueError):
            self.plan()
        self.assertTrue((self.folder / '1.mp4').exists())

    def test_explicit_duplicate_mapping_and_idempotence(self):
        self.files('5.mp4', '第5集.mp4')
        mapping = {'5.mp4': '881313-5-A.mp4', '第5集.mp4': '881313-5-B.mp4'}
        self.apply(self.plan(mapping))
        self.assertEqual(self.apply(self.plan())['status'], 'NO_CHANGES')

    def test_unknown_video_stops_whole_batch(self):
        self.files('1.mp4', '成片_final.mp4')
        with self.assertRaisesRegex(ValueError, '无法确定'):
            self.plan()
        self.assertTrue((self.folder / '1.mp4').exists())

    def test_existing_target_and_case_collision_stop(self):
        self.files('1.mp4', '881313-1.mp4')
        with self.assertRaises(ValueError):
            self.plan()

    def test_no_recursive_operation(self):
        self.files('1.mp4')
        child = self.folder / '子目录'
        child.mkdir()
        (child / '2.mp4').write_bytes(b'child')
        self.apply(self.plan())
        self.assertEqual((child / '2.mp4').read_bytes(), b'child')

    def test_invalid_mapping_paths_extensions_and_prefix(self):
        self.files('1.mp4')
        for target in ['../881313-1.mp4', 'D:/881313-1.mp4', '881313-1.mov', '123-1.mp4', '881313-a?.mp4']:
            with self.subTest(target=target), self.assertRaises(ValueError):
                self.plan({'1.mp4': target})

    def test_stale_source_and_late_target_rejected(self):
        self.files('1.mp4')
        plan = self.plan()
        (self.folder / '1.mp4').write_bytes(b'changed')
        with self.assertRaises(ValueError):
            self.apply(plan)
        plan = self.plan()
        (self.folder / '881313-1.mp4').write_bytes(b'external')
        with self.assertRaises(FileExistsError):
            self.apply(plan)
        self.assertEqual((self.folder / '881313-1.mp4').read_bytes(), b'external')

    def test_partial_failure_rolls_back(self):
        self.files('1.mp4', '2.mp4')
        original = renamer.rename_exclusive
        count = 0
        def fail_second(source, target):
            nonlocal count
            count += 1
            if count == 2:
                raise OSError('injected failure')
            return original(source, target)
        with patch.object(renamer, 'rename_exclusive', side_effect=fail_second):
            with self.assertRaisesRegex(RuntimeError, 'ROLLED_BACK'):
                self.apply(self.plan())
        self.assertTrue((self.folder / '1.mp4').exists())
        self.assertTrue((self.folder / '2.mp4').exists())
        self.assertFalse((self.folder / '881313-1.mp4').exists())

    def test_symlink_source_rejected(self):
        self.files('1.mp4')
        try:
            os.symlink(self.folder / '1.mp4', self.folder / '2.mp4')
        except OSError:
            self.skipTest('Windows symlink permission unavailable')
        with self.assertRaises(ValueError):
            self.plan()

    def test_rollback_does_not_overwrite_external_file(self):
        self.files('1.mp4', '2.mp4')
        original = renamer.rename_exclusive
        count = 0
        def conflict_on_second(source, target):
            nonlocal count
            count += 1
            if count == 2:
                (self.folder / '1.mp4').write_bytes(b'external-file')
                raise OSError('injected failure with external conflict')
            return original(source, target)
        with patch.object(renamer, 'rename_exclusive', side_effect=conflict_on_second):
            with self.assertRaisesRegex(RuntimeError, 'PARTIAL_ERROR'):
                self.apply(self.plan())
        self.assertEqual((self.folder / '1.mp4').read_bytes(), b'external-file')
        self.assertTrue((self.folder / '881313-1.mp4').exists())
        self.assertTrue((self.folder / '2.mp4').exists())


if __name__ == '__main__':
    unittest.main()
