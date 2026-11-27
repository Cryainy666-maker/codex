import importlib.util
from pathlib import Path
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree as ET

SPEC=importlib.util.spec_from_file_location('style_pair',Path(__file__).resolve().parents[1]/'scripts/check_word_pair.py')
pair=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(pair)
W=pair.W

class AppliedStyleTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.file=self.root/'styles.docx'
        self.body='<w:p><w:bookmarkStart w:id="0" w:name="EP01_S01_B001"/><w:r><w:t>Texto visible.</w:t></w:r><w:bookmarkEnd w:id="0"/></w:p>'

    def tearDown(self):self.temp.cleanup()

    def write(self, styles='', body=None, style_target='styles.xml'):
        body=self.body if body is None else body
        document='<w:document xmlns:w="'+pair.NS['w']+'"><w:body>'+body+'</w:body></w:document>'
        types='<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
        rels='<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'
        docrels='<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="styles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="'+style_target+'"/></Relationships>'
        with zipfile.ZipFile(self.file,'w') as z:
            z.writestr('[Content_Types].xml',types);z.writestr('_rels/.rels',rels);z.writestr('word/document.xml',document)
            if styles:
                z.writestr('word/styles.xml','<w:styles xmlns:w="'+pair.NS['w']+'">'+styles+'</w:styles>')
                z.writestr('word/_rels/document.xml.rels',docrels)

    def style(self,identity='A',kind='paragraph',inside='',default=None):
        return '<w:style w:type="'+kind+'" w:styleId="'+identity+'"'+(' w:default="'+default+'"' if default else '')+'>'+inside+'</w:style>'

    def applied(self,tag='pStyle',identity='A'):
        if tag=='pStyle':return self.body.replace('<w:p>','<w:p><w:pPr><w:pStyle w:val="'+identity+'"/></w:pPr>',1)
        return self.body.replace('<w:r>','<w:r><w:rPr><w:rStyle w:val="'+identity+'"/></w:rPr>',1)

    def reject(self,code):
        with self.assertRaisesRegex(ValueError,code):pair.read_docx(self.file)

    def accept(self):self.assertEqual(pair.read_docx(self.file)[0],['Texto visible.'])

    def test_doc_defaults_hidden(self):
        self.write('<w:docDefaults><w:rPrDefault><w:rPr><w:vanish/></w:rPr></w:rPrDefault></w:docDefaults>');self.reject('HIDDEN_OR_NUMBERED')

    def test_applied_paragraph_based_on_hidden(self):
        self.write(self.style(inside='<w:basedOn w:val="B"/>')+self.style('B',inside='<w:rPr><w:vanish/></w:rPr>'),self.applied());self.reject('HIDDEN_OR_NUMBERED')

    def test_applied_character_based_on_web_hidden(self):
        self.write(self.style(kind='character',inside='<w:basedOn w:val="B"/>')+self.style('B','character','<w:rPr><w:webHidden/></w:rPr>'),self.applied('rStyle'));self.reject('HIDDEN_OR_NUMBERED')

    def test_default_paragraph_hidden(self):
        self.write(self.style(inside='<w:rPr><w:vanish/></w:rPr>',default='1'));self.reject('HIDDEN_OR_NUMBERED')

    def test_default_character_hidden(self):
        self.write(self.style(kind='character',inside='<w:rPr><w:webHidden w:val="on"/></w:rPr>',default='true'));self.reject('HIDDEN_OR_NUMBERED')

    def test_linked_style_hidden(self):
        self.write(self.style(inside='<w:link w:val="C"/>')+self.style('C','character','<w:link w:val="A"/><w:rPr><w:vanish/></w:rPr>'),self.applied());self.reject('HIDDEN_OR_NUMBERED')

    def test_normal_linked_pair_and_bold_italic(self):
        self.write(self.style(inside='<w:link w:val="C"/><w:rPr><w:b/><w:i/></w:rPr>')+self.style('C','character','<w:link w:val="A"/>'),self.applied());self.accept()

    def test_hidden_disabled_values(self):
        for value in ('false','off','0'):
            with self.subTest(value=value):
                self.write(self.style(inside='<w:rPr><w:vanish w:val="'+value+'"/><w:webHidden w:val="'+value+'"/></w:rPr>'),self.applied());self.accept()

    def test_hidden_enabled_values(self):
        for value in ('true','on','1'):
            with self.subTest(value=value):
                self.write(self.style(inside='<w:rPr><w:vanish w:val="'+value+'"/></w:rPr>'),self.applied());self.reject('HIDDEN_OR_NUMBERED')

    def test_direct_hidden_disabled_values(self):
        for value in ('false','off','0'):
            with self.subTest(value=value):
                self.write(body=self.body.replace('<w:r>','<w:r><w:rPr><w:vanish w:val="'+value+'"/><w:webHidden w:val="'+value+'"/></w:rPr>',1));self.accept()

    def test_unapplied_hidden_and_numbering_styles_allowed(self):
        self.write(self.style('UnusedHidden',inside='<w:rPr><w:vanish/></w:rPr>')+self.style('UnusedList',inside='<w:pPr><w:numPr><w:numId w:val="3"/></w:numPr></w:pPr>'));self.accept()

    def test_explicitly_nondefault_hidden_style_not_used(self):
        self.write(self.style(inside='<w:rPr><w:vanish/></w:rPr>',default='false'));self.accept()

    def test_applied_numbering_inherited(self):
        self.write(self.style(inside='<w:basedOn w:val="B"/>')+self.style('B',inside='<w:pPr><w:numPr><w:numId w:val="3"/></w:numPr></w:pPr>'),self.applied());self.reject('HIDDEN_OR_NUMBERED')

    def test_numbering_explicit_zero_off(self):
        self.write(self.style(inside='<w:pPr><w:numPr><w:numId w:val="0"/></w:numPr></w:pPr>'),self.applied());self.accept()

    def test_based_on_cycle(self):
        self.write(self.style(inside='<w:basedOn w:val="B"/>')+self.style('B',inside='<w:basedOn w:val="A"/>'),self.applied());self.reject('CYCLIC_DOCX_STYLE_BASED_ON')

    def test_missing_applied_style(self):
        self.write(body=self.applied());self.reject('MISSING_APPLIED_DOCX_STYLE')

    def test_missing_base_style(self):
        self.write(self.style(inside='<w:basedOn w:val="Missing"/>'),self.applied());self.reject('MISSING_APPLIED_DOCX_STYLE')

    def test_wrong_style_type(self):
        self.write(self.style(kind='character'),self.applied());self.reject('UNSUPPORTED_APPLIED_DOCX_STYLE_TYPE')

    def test_duplicate_base_reference(self):
        self.write(self.style(inside='<w:basedOn w:val="B"/><w:basedOn w:val="B"/>')+self.style('B'),self.applied());self.reject('INVALID_DOCX_STYLE_REFERENCE')

    def test_invalid_toggle_value(self):
        self.write(self.style(inside='<w:rPr><w:vanish w:val="maybe"/></w:rPr>'),self.applied());self.reject('INVALID_DOCX_ON_OFF')

    def test_conservative_enabled_base_is_not_erased_by_child_off(self):
        self.write(self.style(inside='<w:basedOn w:val="B"/><w:rPr><w:vanish w:val="off"/></w:rPr>')+self.style('B',inside='<w:rPr><w:vanish/></w:rPr>'),self.applied());self.reject('HIDDEN_OR_NUMBERED')

    def test_alternative_style_part_is_followed(self):
        self.write(self.style(inside='<w:rPr><w:vanish/></w:rPr>'),self.applied())
        with zipfile.ZipFile(self.file) as z:d={n:z.read(n) for n in z.namelist()}
        d['word/alternate.xml']=d.pop('word/styles.xml');d['word/_rels/document.xml.rels']=d['word/_rels/document.xml.rels'].replace(b'Target="styles.xml"',b'Target="alternate.xml"')
        with zipfile.ZipFile(self.file,'w') as z:
            for n,b in d.items():z.writestr(n,b)
        self.reject('HIDDEN_OR_NUMBERED')

    def test_external_style_relationship_rejected(self):
        self.write(self.style(),self.applied(),style_target='https://example.invalid/styles.xml');self.reject('UNSUPPORTED_DOCX_STYLE_RELATIONSHIP')

    def test_applied_table_style_hidden(self):
        body='<w:tbl><w:tblPr><w:tblStyle w:val="A"/></w:tblPr><w:tr><w:tc>'+self.body+'</w:tc></w:tr></w:tbl>'
        self.write(self.style(kind='table',inside='<w:rPr><w:vanish/></w:rPr>'),body);self.reject('HIDDEN_OR_NUMBERED')

    def test_default_table_style_hidden_only_relevant_when_table_present(self):
        styles=self.style(kind='table',inside='<w:rPr><w:webHidden/></w:rPr>',default='1')
        self.write(styles);self.accept()
        body='<w:tbl><w:tr><w:tc>'+self.body+'</w:tc></w:tr></w:tbl>'
        self.write(styles,body);self.reject('HIDDEN_OR_NUMBERED')

    def test_normal_table_style_inheritance(self):
        body='<w:tbl><w:tblPr><w:tblStyle w:val="A"/></w:tblPr><w:tr><w:tc>'+self.body+'</w:tc></w:tr></w:tbl>'
        self.write(self.style(kind='table',inside='<w:basedOn w:val="B"/>')+self.style('B','table','<w:rPr><w:b/></w:rPr>'),body);self.accept()

    def test_full_source_bound_check_rejects_hidden_styles(self):
        import json
        (self.root/'script.json').write_text(json.dumps([{'episode':1,'scenes':[{'id':'S01','beats':[{'type':'action','es':'Texto visible.','zh':'可见文本。'}]}]}]),encoding='utf-8')
        (self.root/'cast.json').write_text('{"characters":[]}',encoding='utf-8')
        self.write(self.style(inside='<w:rPr><w:vanish/></w:rPr>'),self.applied());result=pair.check(self.root,'script.json','cast.json','styles.docx','styles.docx')
        self.assertEqual(result['status'],'FAIL');self.assertTrue(any('HIDDEN_OR_NUMBERED' in e for e in result['errors']))

if __name__=='__main__':unittest.main()
