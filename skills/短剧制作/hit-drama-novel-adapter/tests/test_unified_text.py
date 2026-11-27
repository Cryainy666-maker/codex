"""Synthetic structural fixtures: no real author, user approval or semantic review."""
import copy
import hashlib
import importlib.util
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

spec=importlib.util.spec_from_file_location('unified_text',Path(__file__).resolve().parents[1]/'scripts/unified_text.py')
u=importlib.util.module_from_spec(spec);spec.loader.exec_module(u)

class UnifiedTextTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='SYNTHETIC-unified-text-');self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.scope={'description':'SYNTHETIC only','episodes':['1']}
        self.source=self.write('source.txt','SYNTHETIC source narrator.\nSYNTHETIC action.')
        self.output=self.write('output.txt','SYNTHETIC narratrice française.\nSYNTHETIC action.')
        self.evidence=self.write('evidence.txt','SYNTHETIC only. Not a real user authorization or review.')
        self.project=self.root/'project.json';self.intake=self.root/'intake.json';self.map=self.root/'map.json';self.handoff=self.root/'handoff.json'
        self.goal='localization';self.build()

    def write(self,name,text):
        p=self.root/name;p.write_text(text,encoding='utf-8');return p
    def save(self,path,data): path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    def ref(self,path): return {'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    def read(self,path): return json.loads(path.read_text(encoding='utf-8'))
    def build(self,goal='localization'):
        self.goal=goal
        intake={'protocol':'workflow-intake/1','project_id':'synthetic-project','source_kind':'script',
          'sources':[{**self.ref(self.source),'role':'primary'}],'scope':self.scope,'goals':[goal],
          'localization':{'mode':'preserve','production_language':'fr','target_readers':['synthetic'],
                          'setting':{'country':'fictional','period':'modern'},'decision':self.ref(self.evidence)},
          'paywall':{'status':'pending'},'authorization':{'actions':['localize','script'],'evidence':self.ref(self.evidence)}}
        self.save(self.intake,intake);self.snapshot=self.root/'intake-snapshot.json';self.snapshot.write_bytes(self.intake.read_bytes());self.save(self.project,{'project_id':'synthetic-project','workflow_intake':self.ref(self.intake)})
        src=self.source.read_text(encoding='utf-8');dst=self.output.read_text(encoding='utf-8')
        si=src.index('\n')+1;di=dst.index('\n')+1
        mapping={'protocol':'unified-text-map/1','project_id':'synthetic-project','goal':goal,'scope':self.scope,
          'sources':[{'source':self.ref(self.source),'projection':self.ref(self.source),
                      'units':[{'id':'s1','start':0,'end':si},{'id':'s2','start':si,'end':len(src)}]}],
          'target_units':[{'id':'t1','start':0,'end':di},{'id':'t2','start':di,'end':len(dst)}],
          'entries':[{'id':'m1','source_units':['s1'],'target_units':['t1'],'source_voice':'VO','target_voice':'VO','reason':'synthetic aligned narration'},
                     {'id':'m2','source_units':['s2'],'target_units':['t2'],'source_voice':'action','target_voice':'action','reason':'synthetic aligned action'}]}
        self.save(self.map,mapping)
        common={'project_id':'synthetic-project','goal':goal,'purpose':'delivery','mode':'faithful_translation','paywall_sensitive':False,'scope':self.scope,'output_sha256':self.ref(self.output)['sha256'],
                'mapping_sha256':self.ref(self.map)['sha256'],'intake_sha256':self.ref(self.intake)['sha256']}
        adoption={**common,'kind':'internal_adoption','version':'synthetic-v1','actor':'synthetic author',
                  'decision':'SYNTHETIC internal decision, not real user acceptance','authorization':self.ref(self.evidence)}
        self.adoption=self.root/'adoption.json';self.save(self.adoption,adoption)
        review_refs={}
        for phase in ('author','main','buddy'):
            p=self.root/('review-'+phase+'.json')
            findings=[{'mapping_id':x['id'],'source_units':x['source_units'],'target_units':x['target_units'],
                       'observation':'SYNTHETIC comparison only; no actual professional review.'} for x in mapping['entries']]
            ev=self.write('SYNTHETIC-'+phase+'-notes.txt','SYNTHETIC independent review notes for '+phase)
            self.save(p,{**common,'phase':phase,'status':'PASS','open_issues':[],'reviewer':'synthetic-'+phase,
                         'created_at':'2026-01-01T00:00:00+00:00','evidence':self.ref(ev),'findings':findings})
            review_refs[phase]=self.ref(p)
        disc=self.root/'discussion.json'
        disc_ev=self.write('SYNTHETIC-discussion-notes.txt','SYNTHETIC discussion notes only')
        self.save(disc,{**common,'created_at':'2026-01-01T00:01:00+00:00','phase':'discussion','status':'PASS','open_issues':[],'main':'synthetic-main',
                        'buddy':'synthetic-buddy','agreement':True,'observation':'SYNTHETIC discussion only',
                        'main_initial':review_refs['main'],'buddy_initial':review_refs['buddy'],'evidence':self.ref(disc_ev)})
        review_refs['discussion']=self.ref(disc)
        self.save(self.handoff,{'protocol':'unified-text-handoff/1','project_id':'synthetic-project','goal':goal,
            'scope':self.scope,'production_language':'fr','purpose':'delivery','mode':'faithful_translation','paywall_sensitive':False,'adopted_version':'synthetic-v1',
            'intake_snapshot':self.ref(self.snapshot),'adoption_evidence':self.ref(self.adoption),'output':self.ref(self.output),'mapping':self.ref(self.map),'reviews':review_refs})
    def check(self): return u.validate_text(self.project,self.handoff,self.goal)
    def test_french_localization_and_script(self):
        self.assertEqual(self.check()['production_language'],'fr');self.assertFalse(self.check()['user_accepted'])
        self.build('script');self.assertEqual(self.check()['goal'],'script')
    def test_tampered_output_and_source(self):
        self.output.write_text('modified',encoding='utf-8')
        with self.assertRaises(ValueError): self.check()
        self.output.write_text('SYNTHETIC narratrice française.\nSYNTHETIC action.',encoding='utf-8')
        self.build();self.source.write_text('modified',encoding='utf-8')
        with self.assertRaises(ValueError): self.check()
    def test_changed_language_invalidates_handoff(self):
        intake=self.read(self.intake);intake['localization']['production_language']='de';self.save(self.intake,intake)
        project=self.read(self.project);project['workflow_intake']=self.ref(self.intake);self.save(self.project,project)
        with self.assertRaisesRegex(ValueError,'TEXT_HISTORICAL_INTAKE_CONTENT_CHANGED'): self.check()
    def test_changed_scope_blocks(self):
        hand=self.read(self.handoff);hand['scope']={'description':'different'};self.save(self.handoff,hand)
        with self.assertRaisesRegex(ValueError,'TEXT_HANDOFF_PROJECT_GOAL_OR_SCOPE_MISMATCH'): self.check()
    def test_stale_and_fake_review_block(self):
        hand=self.read(self.handoff);p=Path(hand['reviews']['buddy']['path']);rev=self.read(p);rev['reviewer']='synthetic-main';self.save(p,rev)
        hand['reviews']['buddy']=self.ref(p);self.save(self.handoff,hand)
        with self.assertRaisesRegex(ValueError,'TEXT_INDEPENDENT_REVIEWERS_REQUIRED'): self.check()
        self.build();hand=self.read(self.handoff);p=Path(hand['reviews']['author']['path']);rev=self.read(p);rev['output_sha256']='0'*64;self.save(p,rev)
        hand['reviews']['author']=self.ref(p);self.save(self.handoff,hand)
        with self.assertRaisesRegex(ValueError,'TEXT_PROFESSIONAL_REVIEW_REQUIRED'): self.check()
    def test_voice_or_coverage_cannot_be_hidden_by_rehash(self):
        mapping=self.read(self.map);mapping['entries'][0]['target_voice']='dialogue';self.save(self.map,mapping)
        hand=self.read(self.handoff);hand['mapping']=self.ref(self.map);self.save(self.handoff,hand)
        with self.assertRaisesRegex(ValueError,'TEXT_FAITHFUL_STRUCTURE_OR_VOICE_CHANGED'): self.check()
        self.build();mapping=self.read(self.map);mapping['target_units'][0]['end']-=1;self.save(self.map,mapping)
        hand=self.read(self.handoff);hand['mapping']=self.ref(self.map);self.save(self.handoff,hand)
        with self.assertRaisesRegex(ValueError,'TEXT_UNIT_COVERAGE_INVALID'): self.check()
    def test_empty_observation_and_missing_discussion_initial_block(self):
        hand=self.read(self.handoff);p=Path(hand['reviews']['main']['path']);rev=self.read(p);rev['findings'][0]['observation']='';self.save(p,rev)
        hand['reviews']['main']=self.ref(p);self.save(self.handoff,hand)
        with self.assertRaisesRegex(ValueError,'TEXT_REVIEW_FINDING_INVALID'): self.check()
        self.build();hand=self.read(self.handoff);p=Path(hand['reviews']['discussion']['path']);rev=self.read(p);del rev['buddy_initial'];self.save(p,rev)
        hand['reviews']['discussion']=self.ref(p);self.save(self.handoff,hand)
        with self.assertRaises(ValueError): self.check()
    def test_mode_cannot_be_changed_without_review(self):
        hand=self.read(self.handoff);hand['mode']='adaptation';self.save(self.handoff,hand)
        with self.assertRaises(ValueError): self.check()

    def test_discussion_must_follow_independent_review(self):
        hand=self.read(self.handoff);p=Path(hand['reviews']['discussion']['path']);discussion=self.read(p)
        discussion['created_at']='2025-12-31T23:59:00+00:00';self.save(p,discussion)
        hand['reviews']['discussion']=self.ref(p);self.save(self.handoff,hand)
        with self.assertRaisesRegex(ValueError,'TEXT_DISCUSSION_ORDER_INVALID'):self.check()

    def test_rehashed_output_still_needs_new_adoption_and_reviews(self):
        self.output.write_text('SYNTHETIC replacement text.',encoding='utf-8')
        hand=self.read(self.handoff);hand['output']=self.ref(self.output);self.save(self.handoff,hand)
        with self.assertRaises(ValueError):self.check()

    def test_adaptation_accepts_real_internal_records_without_extra_outputs(self):
        self.build('script');hand=self.read(self.handoff);hand['mode']='adaptation';hand['paywall_sensitive']=True
        intake=self.read(self.intake);intake['localization']['mode']='adapt';self.save(self.intake,intake)
        project=self.read(self.project);project['workflow_intake']=self.ref(self.intake);self.save(self.project,project)
        self.snapshot.write_bytes(self.intake.read_bytes());hand['intake_snapshot']=self.ref(self.snapshot);digest=self.ref(self.intake)['sha256']
        adoption=self.read(self.adoption);adoption['mode']='adaptation';adoption['paywall_sensitive']=True;adoption['intake_sha256']=digest;self.save(self.adoption,adoption)
        hand['adoption_evidence']=self.ref(self.adoption)
        for phase in ('author','main','buddy'):
            path=Path(hand['reviews'][phase]['path']);review=self.read(path);review['mode']='adaptation';review['paywall_sensitive']=True;review['intake_sha256']=digest;self.save(path,review)
            hand['reviews'][phase]=self.ref(path)
        path=Path(hand['reviews']['discussion']['path']);discussion=self.read(path);discussion['mode']='adaptation';discussion['paywall_sensitive']=True;discussion['intake_sha256']=digest
        discussion['main_initial']=hand['reviews']['main'];discussion['buddy_initial']=hand['reviews']['buddy'];self.save(path,discussion)
        hand['reviews']['discussion']=self.ref(path);self.save(self.handoff,hand)
        self.assertEqual(self.check()['status'],'PASS')
        self.assertFalse((self.root/'opening-skit.docx').exists())
        intake['goals']=['prompts'];self.save(self.intake,intake)
        project['workflow_intake']=self.ref(self.intake);self.save(self.project,project);self.snapshot.write_bytes(self.intake.read_bytes());hand['intake_snapshot']=self.ref(self.snapshot);digest=self.ref(self.intake)['sha256']
        hand['purpose']='prerequisite';adoption['purpose']='prerequisite';adoption['intake_sha256']=digest;self.save(self.adoption,adoption);hand['adoption_evidence']=self.ref(self.adoption)
        for phase in ('author','main','buddy'):
            path=Path(hand['reviews'][phase]['path']);review=self.read(path);review['purpose']='prerequisite';review['intake_sha256']=digest;self.save(path,review);hand['reviews'][phase]=self.ref(path)
        path=Path(hand['reviews']['discussion']['path']);discussion=self.read(path);discussion['purpose']='prerequisite';discussion['intake_sha256']=digest
        discussion['main_initial']=hand['reviews']['main'];discussion['buddy_initial']=hand['reviews']['buddy'];self.save(path,discussion);hand['reviews']['discussion']=self.ref(path);self.save(self.handoff,hand)
        self.assertEqual(u.validate_text(self.project,self.handoff,'script','prerequisite')['status'],'PASS')
        intake['authorization']['actions'].remove('script');self.save(self.intake,intake);project['workflow_intake']=self.ref(self.intake);self.save(self.project,project)
        with self.assertRaisesRegex(ValueError,'AUTHORIZATION_ACTION_REQUIRED'):u.validate_text(self.project,self.handoff,'script','prerequisite')

    def test_reference_can_remain_reference_but_primary_cannot_be_omitted(self):
        second=self.write('reference.txt','SYNTHETIC extra source')
        intake=self.read(self.intake);intake['sources'].append({**self.ref(second),'role':'reference'});self.save(self.intake,intake)
        project=self.read(self.project);project['workflow_intake']=self.ref(self.intake);self.save(self.project,project)
        # Updating a real intake invalidates adoption and all reviews, so bind synthetic re-reviewed records.
        hand=self.read(self.handoff);self.snapshot.write_bytes(self.intake.read_bytes());hand['intake_snapshot']=self.ref(self.snapshot); sha=self.ref(self.intake)['sha256']; adoption=self.read(self.adoption);adoption['intake_sha256']=sha;self.save(self.adoption,adoption);hand['adoption_evidence']=self.ref(self.adoption)
        for phase in ('author','main','buddy'):
            path=Path(hand['reviews'][phase]['path']);row=self.read(path);row['intake_sha256']=sha;self.save(path,row);hand['reviews'][phase]=self.ref(path)
        path=Path(hand['reviews']['discussion']['path']);row=self.read(path);row['intake_sha256']=sha;row['main_initial']=hand['reviews']['main'];row['buddy_initial']=hand['reviews']['buddy'];self.save(path,row);hand['reviews']['discussion']=self.ref(path);self.save(self.handoff,hand)
        self.assertEqual(self.check()['status'],'PASS')
        intake['sources'][1]['role']='primary';self.save(self.intake,intake);project['workflow_intake']=self.ref(self.intake);self.save(self.project,project)
        self.snapshot.write_bytes(self.intake.read_bytes());hand=self.read(self.handoff);hand['intake_snapshot']=self.ref(self.snapshot);self.save(self.handoff,hand)
        with self.assertRaisesRegex(ValueError,'TEXT_SOURCE_COVERAGE_MISSING'):self.check()

    def test_delivery_can_be_readonly_reused_under_new_video_goal(self):
        before=self.handoff.read_bytes();intake=self.read(self.intake);intake['goals']=['video'];intake['authorization']['actions']=['video'];self.save(self.intake,intake)
        project=self.read(self.project);project['workflow_intake']=self.ref(self.intake);self.save(self.project,project)
        self.assertEqual(u.validate_text(self.project,self.handoff,'localization','delivery','analyze')['status'],'PASS')
        self.assertEqual(before,self.handoff.read_bytes())
        with self.assertRaises(ValueError):u.validate_text(self.project,self.handoff,'localization','delivery','execute')

    def test_extract_all_supported_types(self):
        j=self.root/'synthetic.json';self.save(j,{'dialogue':'SYNTHETIC bonjour'});self.assertIn('bonjour',u.text_content(j))
        m=self.write('synthetic.md','SYNTHETIC texte');self.assertIn('texte',u.text_content(m))
        d=self.root/'synthetic.docx'
        with zipfile.ZipFile(d,'w') as z:
            z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>SYNTHETIC voix</w:t></w:r></w:p></w:body></w:document>')
        self.assertEqual(u.text_content(d),'SYNTHETIC voix')
        self.write('empty.txt',' \n ')
        with self.assertRaisesRegex(ValueError,'TEXT_CONTENT_EMPTY'):u.text_content(self.root/'empty.txt')

if __name__=='__main__': unittest.main()


