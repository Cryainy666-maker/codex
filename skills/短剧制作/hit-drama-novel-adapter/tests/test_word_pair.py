import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from xml.sax.saxutils import escape
import zipfile

spec=importlib.util.spec_from_file_location('pair',Path(__file__).resolve().parents[1]/'scripts/check_word_pair.py')
pair=importlib.util.module_from_spec(spec);spec.loader.exec_module(pair)

class WordPairTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.script=[{'episode':1,'scenes':[{'id':'EP01-S01','beats':[
            {'type':'action','es':'Inés abre la puerta.','zh':'伊内斯打开门。'},
            {'type':'vo','speaker':'ines','es':'Volví por mis cosas.','zh':'我回来拿自己的东西。'}]}]}]
        self.cast={'characters':[{'id':'ines','es':'Inés Valdés','zh':'伊内斯·巴尔德斯'}]}
        (self.root/'script.json').write_text(json.dumps(self.script,ensure_ascii=False),encoding='utf-8')
        (self.root/'cast.json').write_text(json.dumps(self.cast,ensure_ascii=False),encoding='utf-8')
        self.es=['Inés abre la puerta.','Inés Valdés (VO): Volví por mis cosas.']
        self.bi=['伊内斯打开门。','伊内斯·巴尔德斯-Inés Valdés（VO）：Volví por mis cosas.中文：我回来拿自己的东西。']
        self.write('es.docx',self.es);self.write('bi.docx',self.bi,True)
    def tearDown(self):self.temp.cleanup()
    def write(self,name,paragraphs,bilingual=False,reverse=False):
        ids=['EP01_EP01_S01_B001','EP01_EP01_S01_B002']
        if reverse:ids.reverse()
        body='<w:p><w:r><w:t>'+('第01集' if bilingual else 'EPISODIO 01')+'</w:t></w:r></w:p>'
        for i,(key,text) in enumerate(zip(ids,paragraphs)):
            body+='<w:p><w:bookmarkStart w:id="%d" w:name="%s"/><w:r><w:t>%s</w:t></w:r><w:bookmarkEnd w:id="%d"/></w:p>'%(i,key,escape(text),i)
        xml='<w:document xmlns:w="'+pair.NS['w']+'"><w:body>'+body+'</w:body></w:document>'
        types='<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
        rels='<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'
        with zipfile.ZipFile(self.root/name,'w') as z:
            z.writestr('[Content_Types].xml',types);z.writestr('word/document.xml',xml);z.writestr('_rels/.rels',rels)
    def run_check(self):return pair.check(self.root,'script.json','cast.json','es.docx','bi.docx')
    def test_valid_pair(self):self.assertEqual(self.run_check()['status'],'STRUCTURE_PASS')
    def test_translation_removed(self):
        self.write('bi.docx',[self.bi[0],self.bi[1].split('中文：')[0]],True)
        self.assertTrue(any(x.startswith('TRANSLATION:') for x in self.run_check()['errors']))
    def test_speaker_swapped(self):
        self.write('bi.docx',[self.bi[0],self.bi[1].replace('伊内斯·巴尔德斯-Inés Valdés','露西亚-Lucía')],True)
        self.assertTrue(any(x.startswith('SPEAKER_LABEL:') for x in self.run_check()['errors']))
    def test_order_changed(self):
        self.write('bi.docx',self.bi,True,True)
        self.assertTrue(any(x.startswith('BEAT_ORDER_OR_COVERAGE:') for x in self.run_check()['errors']))
    def test_chinese_leak(self):
        self.write('es.docx',[self.es[0]+'中文',self.es[1]])
        self.assertTrue(any(x.startswith('CHINESE_IN_SPANISH:') for x in self.run_check()['errors']))
    def test_outside_path(self):
        with self.assertRaises(ValueError):pair.within(self.root,'../outside.docx')
    def test_broken_docx(self):
        (self.root/'bi.docx').write_bytes(b'not a zip')
        result=self.run_check()
        self.assertEqual(result['status'],'FAIL')
        self.assertTrue(any(x.startswith('INPUT_ERROR:') for x in result['errors']))

if __name__=='__main__':unittest.main()
