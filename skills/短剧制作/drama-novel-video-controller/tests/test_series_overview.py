"""Check the editor-facing view, including review gaps and custody of an existing HTML file."""
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1] / 'scripts'))
from series_overview import write_overview


class Overview(unittest.TestCase):
    def test_editable_files_links_and_pending_episodes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            clip = root / '旁白 01.mp3'
            clip.write_bytes(b'fixture')
            out = root / '总表.html'
            state = {'project_id':'A & B','project_root':str(root)}
            result = {'episodes':[
                {'episode':'01','narration':'needs_review','issues':[{'segment':'A','text':'<line>','wav':str(clip),
                 'issues':[{'code':'words_differ','expected':'dijo','heard':'dejo'}]}]},
                {'episode':'02','narration':'no_narration'},
                {'episode':'03','narration':'audio_ready_for_edit','seconds':1.452,'folder':str(root)}]}
            write_overview(state,result,out)
            body=out.read_text(encoding='utf-8')
            HTMLParser().feed(body)
            for part in ('待复核','无需后配','可剪','1.45 秒','dijo / dejo','&lt;line&gt;',clip.as_uri(),'A &amp; B'):
                self.assertIn(part,body)
            self.assertEqual(body.count('<th scope="row">'),3)
            result['paused']=True
            write_overview(state,result,out)
            self.assertIn('已暂停',out.read_text(encoding='utf-8'))
            out.write_text('编辑自留的版本',encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'OVERWRITE'):
                write_overview(state,result,out)
            self.assertEqual(out.read_text(encoding='utf-8'),'编辑自留的版本')
