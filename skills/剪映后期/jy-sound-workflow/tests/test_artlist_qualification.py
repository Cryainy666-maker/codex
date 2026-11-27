"""Exercise the deployed qualification function with in-memory evidence only."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'runtime/jy-batch-sound/v1'))
from jybatch import engine


class ArtlistQualificationTests(unittest.TestCase):
    def setUp(self):
        self.path=BASE/'_memory_only/qualification.json'
        self.asset={'sha256':'a'*64,'qualification':{'path':str(self.path),'sha256':'b'*64}}
        self.record={'kind':'music_qualification','project_id':'memory','recording_sha256':'a'*64,
            'status':'eligible','no_watermark':True,'platform':'Artlist',
            'track_url':'https://artlist.io/royalty-free-music/song/example/123',
            'source_version':'synthetic','license_reference':'synthetic only; not real permission'}

    def check(self,record=None):
        inputs={}
        with patch.object(Path,'resolve',lambda p,strict=False:p.absolute()), \
             patch.object(engine,'digest',return_value='b'*64), \
             patch.object(engine,'load',return_value=self.record if record is None else record):
            result=engine.qualification(self.asset,'memory',inputs)
        return result,inputs

    def test_artlist_track_and_recording_binding(self):
        result,inputs=self.check()
        self.assertIsNone(result)
        self.assertEqual(inputs,{str(self.path):'b'*64})

    def test_other_platforms_raise_even_with_eligible_record(self):
        for platform,url in [('KindleMusic Essential','https://www.kindlemusic.cn/essential/albums/X?trackId=1'),
                             ('Haifanwu','https://haifanwu.com/song-detail/1'),
                             ('曲多多','https://haifanwu.com/song-detail/1')]:
            record=dict(self.record,platform=platform,track_url=url)
            with self.subTest(platform=platform), self.assertRaisesRegex(engine.BatchError,'BGM_SOURCE_NOT_ARTLIST_TRACK'):
                self.check(record)

    def test_non_track_and_spoofed_artlist_urls_raise(self):
        for url in ['https://artlist.io/royalty-free-music/album/example/123',
                    'https://artlist.io.evil.invalid/royalty-free-music/song/example/123',
                    'https://artlist.io/anything/song/example',
                    'https://name:secret@artlist.io/royalty-free-music/song/example/123']:
            with self.subTest(url=url), self.assertRaisesRegex(engine.BatchError,'BGM_SOURCE_NOT_ARTLIST_TRACK'):
                self.check(dict(self.record,track_url=url))

    def test_wrong_project_or_recording_still_cannot_be_eligible(self):
        for field in ('project_id','recording_sha256'):
            record=deepcopy(self.record);record[field]='wrong'
            result,_=self.check(record)
            self.assertIsInstance(result,str)

    def test_forbidden_source_precedes_pending_or_incomplete_qualification(self):
        forbidden=[{'platform':'KindleMusic Essential'},
                   {'track_url':'https://www.kindlemusic.cn/essential/albums/X?trackId=1'},
                   {'track_url':'https://artlist.io/royalty-free-music/album/example/123'}]
        for source in forbidden:
            for change in ({'status':'pending'},{'no_watermark':False},{'license_reference':None},
                           {'source_version':None},{'project_id':'wrong'}):
                record=dict(self.record,**change);record.update(source)
                with self.subTest(source=source,change=change), self.assertRaisesRegex(engine.BatchError,'BGM_SOURCE_NOT_ARTLIST_TRACK'):
                    self.check(record)
        for record in [{'platform':'KindleMusic Essential'},
                       {'track_url':'https://www.kindlemusic.cn/essential/albums/X?trackId=1'}]:
            with self.assertRaisesRegex(engine.BatchError,'BGM_SOURCE_NOT_ARTLIST_TRACK'):
                self.check(record)

    def test_unknown_source_remains_pending_not_eligible(self):
        record=dict(self.record)
        record.pop('platform');record.pop('track_url')
        result,_=self.check(record)
        self.assertIsInstance(result,str)


if __name__=='__main__': unittest.main(verbosity=2)
