"""SYNTHETIC readability controls: dialogue names and narrator codes (no narrator name in label) and station-line code prefix. Not media acceptance."""
import re,tempfile,unittest
from pathlib import Path
from test_workflow import Fixture,w

AUDIO=re.compile(r'Audio\d{4}')
CODE_LIST_PREFIX=re.compile(r'^站位：(?:Scene|Image|Prop|Audio)\d{4}[；;]')
SPOKEN=('旁白：','对白：')


class ReadabilityATests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='readability-a-')
        self.root=Path(self.tmp.name);self.f=Fixture(self.root/'fixture')
    def tearDown(self):self.tmp.cleanup()
    def text(self,seg):
        self.f.save();self.f.p['_path']=str(self.f.pp)
        return w.render_segment(self.f.p,self.f.r,self.f.b,seg)
    def blocks(self,seg):return [b for b in re.split(r'\n分镜\d{2} ',self.text(seg))[1:] if b.strip()]
    def sound(self,seg):
        return next(x for x in self.text(seg).splitlines() if x.startswith('声音：'))

    def test_station_line_does_not_start_with_resource_code_list(self):
        for seg in self.f.b['segments']:
            for block in self.blocks(seg):
                with self.subTest(seg=seg['id'],block=block[:40]):
                    station=next(line for line in block.splitlines() if line.startswith('站位：'))
                    self.assertIsNone(CODE_LIST_PREFIX.match(station),station)

    def test_voice_position_keeps_dialogue_name_and_narration_code(self):
        allowed={v['name'] for v in self.f.names.values()}
        for seg in self.f.b['segments']:
            for block in self.blocks(seg):
                for line in block.splitlines():
                    if not line.startswith(SPOKEN) or line.endswith('：无'):continue
                    for m in AUDIO.finditer(line):
                        code=m.group(0)
                        with self.subTest(seg=seg['id'],code=code):
                            prefix=line[:m.start()].rstrip()
                            if line.startswith('旁白：'):
                                self.assertFalse(any(prefix.endswith(n) for n in allowed),line)
                            else:
                                self.assertEqual(line[m.start()-1:m.start()],' ',line)
                                self.assertTrue(any(prefix.endswith(n) for n in allowed),line)

    def test_segment_sound_line_annotates_defined_codes_only(self):
        a=self.f.b['segments'][0]
        a['sound']='Audio1001：叙述声；远处海浪声'
        sound=self.sound(a)
        self.assertIn('Narradora Audio1001：',sound)
        self.assertNotIn('（）：',sound)
        a['sound']='Audio1999：未定义码原样保留'
        sound=self.sound(a)
        self.assertIn('Audio1999：',sound)
        self.assertNotIn('Narradora Audio1999',sound)
        self.assertNotIn('（）：',sound)

    def test_annotation_is_idempotent_on_rerender(self):
        a=self.f.b['segments'][0]
        a['sound']='Audio1001：叙述声'
        first=self.text(a)
        self.assertEqual(first,self.text(a))
        voiced='\n'.join(line for line in first.splitlines() if line.startswith(('旁白：','对白：','声音：')))
        codes=AUDIO.findall(voiced)
        self.assertGreater(len(codes),0)
        named='\n'.join(line for line in voiced.splitlines() if not line.startswith('旁白：'))
        self.assertEqual(named.count('Narradora Audio'),len(AUDIO.findall(named)))


if __name__=='__main__':unittest.main()
