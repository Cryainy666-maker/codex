"""SYNTHETIC structural golden: header order, nine columns, tail and voice format. Not media acceptance."""
import re
import tempfile
import unittest
from pathlib import Path

from test_workflow import Fixture, w

COLUMNS = ['衔接', '转场', '镜头', '运镜', '站位', '画面', '音效', '旁白', '对白']
HEADER_ORDER = ['出场角色：', '场景：', '道具：', '音频：', '全局场景：', '延续画面：', '声音：']
VOICE = re.compile(r'(?<![A-Za-zÀ-ÿ])[A-Za-zÀ-ÿ .\'’-]+ Audio\d{4}：')


class RenderGoldenTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='render-golden-')
        self.root = Path(self.tmp.name)
        self.f = Fixture(self.root / 'fixture')
        self.f.save()
        self.f.p['_path'] = str(self.f.pp)

    def tearDown(self):
        self.tmp.cleanup()

    def rendered(self):
        return [(seg, w.render_segment(self.f.p, self.f.r, self.f.b, seg)) for seg in self.f.b['segments']]

    def test_header_order_and_tail(self):
        for seg, text in self.rendered():
            lines = [x for x in text.splitlines()]
            self.assertRegex(lines[0], r'^第\d+集 [A-Z]段 [\d.]+秒$')
            self.assertTrue(lines[2].startswith('本段必要约束：'))
            positions = []
            for marker in HEADER_ORDER:
                idx = next((i for i, line in enumerate(lines) if line.startswith(marker)), None)
                self.assertIsNotNone(idx, marker)
                positions.append(idx)
            self.assertEqual(positions, sorted(positions), 'header order')
            self.assertTrue(text.rstrip().endswith('保留有依据的自然物理声与环境声。'))
            self.assertEqual(text.count('生成约束：'), 1)

    def test_every_shot_has_nine_columns_in_order(self):
        for seg, text in self.rendered():
            blocks = re.split(r'\n(?=分镜\d{2} )', text)[1:]
            self.assertEqual(len(blocks), len(seg['shots']))
            for block, shot in zip(blocks, seg['shots']):
                labels = [line.split('：', 1)[0] for line in block.splitlines() if '：' in line]
                got = [label for label in labels if label in COLUMNS]
                self.assertEqual(got, COLUMNS)
                self.assertIn('镜末状态：', block)
                self.assertRegex(block.splitlines()[0], r'^分镜\d{2} [\d.]+—[\d.]+秒$')

    def test_voice_positions_keep_narration_codes_and_dialogue_names(self):
        found = 0
        for seg, text in self.rendered():
            for line in text.splitlines():
                if line.startswith(('旁白：', '对白：', '声音：')) and 'Audio' in line:
                    for match in re.finditer(r'Audio\d{4}', line):
                        tail = line[match.end():]
                        self.assertFalse(tail.startswith('（'), line)
                        if not line.startswith('旁白：'):
                            self.assertEqual(line[match.start() - 1:match.start()], ' ', line)
                    found += 1
        self.assertGreater(found, 0)
        for seg, text in self.rendered():
            for line in text.splitlines():
                if line.startswith('声音：') and 'Audio' in line:
                    self.assertTrue(VOICE.search(line), line)

    def test_empty_voice_slots_are_wu(self):
        for seg, text in self.rendered():
            for line in text.splitlines():
                if line.startswith(('旁白：', '对白：')):
                    self.assertTrue(line.endswith('：无') or 'Audio' in line, line)


if __name__ == '__main__':
    unittest.main()
