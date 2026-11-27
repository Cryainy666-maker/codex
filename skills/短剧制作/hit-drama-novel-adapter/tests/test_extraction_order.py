"""Synthetic extraction-order regressions; no actual user or semantic review."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from synthetic_extraction_fixture import extraction_fixture, ref, write

spec=importlib.util.spec_from_file_location('unified_text',Path(__file__).resolve().parents[1]/'scripts/unified_text.py')
u=importlib.util.module_from_spec(spec);spec.loader.exec_module(u)

class ExtractionOrderTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='SYNTHETIC-extraction-order-');self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.f=extraction_fixture(self.root)
    def load(self,path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    def sequence(self,reordered=False):
        f=self.f;output=self.load(f['output']);scene=output['episodes'][0]['scenes'][0]
        items=[('Bonjour.','vo','Narrator'),('Elle marche.','action',''),('Au revoir.','dialogue','Narrator')]
        arranged=list(reversed(items)) if reordered else items
        scene['heading_fr']='Salle';scene['beats']=[{'type':v,'speaker':speaker,'text':text} for text,v,speaker in arranged]
        vo_index=next(i for i,b in enumerate(scene['beats']) if b['type']=='vo')
        scene['beats'][vo_index]['zh']='你好。';output['source_annotations']={'note':'标记'}
        write(f['output'],output)
        # Chinese and annotation positions are intentionally independent of spoken beat order.
        source_items=[('content','Salle','/episodes/0/scenes/0/heading_fr','heading',''),
                      ('content','Bonjour.',f'/episodes/0/scenes/0/beats/{vo_index}/text','vo','Narrator'),
                      ('marker','标记','/source_annotations/note','','')]
        for text,voice,speaker in items[1:]:
            idx=next(i for i,b in enumerate(scene['beats']) if b['text']==text)
            source_items.append(('content',text,f'/episodes/0/scenes/0/beats/{idx}/text',voice,speaker))
        source_items.append(('content','你好。',f'/episodes/0/scenes/0/beats/{vo_index}/zh','vo','Narrator'))
        source='\n'.join(row[1] for row in source_items);f['source'].write_text(source,encoding='utf-8')
        intake=self.load(f['intake']);intake['sources']=[{**ref(f['source']),'role':'primary'},{**ref(f['output']),'role':'derived'}]
        intake['paywall']['scan']['sources']=[ref(f['source'])];write(f['intake'],intake)
        mapping=self.load(f['mapping']);units=[];targets=[];entries=[];cursor=0
        for index,(role,text,pointer,voice,speaker) in enumerate(source_items):
            if index:
                units.append({'id':'space'+str(index),'start':cursor,'end':cursor+1,'role':'layout'});cursor+=1
                entries.append({'id':'gap'+str(index),'source_units':['space'+str(index)],'target_units':[],'reason':'SYNTHETIC whitespace'})
            sid='s'+str(index);tid='t'+str(index)
            units.append({'id':sid,'start':cursor,'end':cursor+len(text),'role':role});cursor+=len(text)
            target={'id':tid,'pointer':pointer}
            if role!='marker':target.update(voice=voice,speaker=speaker)
            targets.append(target);entries.append({'id':'m'+str(index),'source_units':[sid],'target_units':[tid],'reason':'SYNTHETIC exact text'})
        mapping['sources']=[{'source':ref(f['source']),'projection':ref(f['source']),'units':units}]
        mapping['target_units']=list(reversed(targets));mapping['entries']=entries;write(f['mapping'],mapping)
        hand=self.load(f['handoff']);snapshot=Path(hand['intake_snapshot']['path']);snapshot.write_bytes(f['intake'].read_bytes());hand['intake_snapshot']=ref(snapshot)
        project=self.load(f['project']);project['workflow_intake']=ref(f['intake']);write(f['project'],project)
        common={'intake_sha256':ref(snapshot)['sha256'],'output_sha256':ref(f['output'])['sha256'],'mapping_sha256':ref(f['mapping'])['sha256']}
        adoption=self.load(f['adoption']);adoption.update(common);write(f['adoption'],adoption);hand['adoption_evidence']=ref(f['adoption'])
        for phase in ('author','main','buddy'):
            path=Path(hand['reviews'][phase]['path']);review=self.load(path);review.update(common)
            review['findings']=[{'mapping_id':row['id'],'source_units':row['source_units'],'target_units':row['target_units'],'observation':'SYNTHETIC comparison only'} for row in entries]
            write(path,review);hand['reviews'][phase]=ref(path)
        path=Path(hand['reviews']['discussion']['path']);review=self.load(path);review.update(common)
        review['main_initial']=hand['reviews']['main'];review['buddy_initial']=hand['reviews']['buddy'];write(path,review);hand['reviews']['discussion']=ref(path)
        hand['output']=ref(f['output']);hand['mapping']=ref(f['mapping']);write(f['handoff'],hand)
    def test_actual_voice_action_sequence_with_metadata_and_reversed_target_list(self):
        self.sequence();self.assertEqual(u.validate_extraction(self.f['project'],self.f['handoff'],'prompt')['status'],'PASS')
    def test_actual_reordered_voice_and_action_blocked_even_when_all_refs_rebound(self):
        self.sequence(reordered=True)
        with self.assertRaisesRegex(ValueError,'EXTRACT_TARGET_PRODUCTION_ORDER_CHANGED'):
            u.validate_extraction(self.f['project'],self.f['handoff'],'prompt')

if __name__=='__main__':unittest.main()
