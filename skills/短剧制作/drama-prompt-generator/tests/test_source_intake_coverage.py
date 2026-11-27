"""SYNTHETIC explicit source-owner coverage; no original-reading or media proof."""
import copy
import contextlib
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import test_firstdraft_readiness_recovery as inventory_fixture
import test_first_draft_cli as cli_fixture
import test_workflow as source_fixture
import workflow_contract as wc
import source_page as paging
from test_first_draft import inputs, d, pw

MISSING='APPEARANCE_SOURCE_SPEAKER_MISSING'


class ExplicitSourceSpeakerCoverage(unittest.TestCase):
    def setUp(self):
        self.p,self.r,self.b,self.n,self.plan=inputs()
        inventory_fixture.confirm(self.p,self.b)

    def resurvey(self):
        self.b['appearances']=wc.appearance_template(self.p,self.b)
        self.b['appearances'].update(status='reviewed',coverage='full_adopted_script',
            reviewer='SYNTHETIC source-owner test',basis='SYNTHETIC declared coarse scope, not original reading')
        for row in self.b['appearances']['entities']:row['basis']='SYNTHETIC current coarse occurrence'

    def findings(self):return wc.appearance_readiness(self.p,self.r,self.b,self.n)

    def fine(self):
        self.b['segments']=[{'id':'EP01_A','episode':'01','shots':[
            {'visible_ids':[], 'speech':[{'unit_id':'u1'}]}]}]

    def final_findings(self,stage='delivery'):
        errors=[]
        wc.validate_appearances(self.p,{'items':[]},self.b,self.n,stage,
            lambda code,where='',message='':errors.append((code,where,message)),lambda *row:None)
        return errors

    def test_four_spoken_modes_omitted_in_matching_coarse_and_ledger_are_refused(self):
        for mode in ('dialogue','offscreen','vo','os'):
            with self.subTest(mode=mode):
                self.setUp();self.b['story_units'][0]['type']=mode
                self.b['coarse_segments'][0]['people']=['b'];self.resurvey()
                missing=[row for row in self.findings() if row[0]==MISSING]
                self.assertEqual(len(missing),1)
                self.assertEqual(missing[0][1:3],('01','a'))
                self.assertIn('u1',str(missing[0]))

    def test_same_owner_in_another_episode_does_not_fill_this_episode(self):
        self.b['story_units'].append(dict(id='far',episode='02',type='action',speaker='',text='Later.'))
        self.b['coarse_segments'][0]['people']=['b']
        self.b['coarse_segments'].append(dict(id='EP02_A',episode='02',people=['a']))
        self.resurvey()
        self.assertIn((MISSING,'01','a'),[row[:3] for row in self.findings()])

    def test_another_coarse_in_the_same_episode_is_enough_without_guessing_placement(self):
        self.b['coarse_segments'][0]['people']=['b']
        self.b['coarse_segments'].append(dict(id='EP01_B',episode='01',people=['a']))
        self.resurvey();self.assertEqual(self.findings(),[])

    def test_full_adopted_source_outside_target_still_requires_explicit_voice_owner(self):
        self.p['target_episodes']=['01']
        self.b['story_units'].append(dict(id='far',episode='02',type='vo',speaker='b',text='Sí.'))
        self.b['coarse_segments'].append(dict(id='EP02_A',episode='02',people=['a']))
        self.resurvey()
        self.assertIn((MISSING,'02','b'),[row[:3] for row in self.findings()])

    def test_no_voice_no_people_remains_legal_despite_action_names(self):
        for unit in self.b['story_units']:
            unit.update(type='action',speaker='',text='Ana recuerda a Beto; paisaje vacío.')
        self.b['coarse_segments'][0]['people']=[];self.resurvey()
        self.assertEqual(self.findings(),[])

    def test_pure_voice_and_series_narrator_need_no_image_or_audio_for_this_check(self):
        for mode in ('offscreen','vo','os'):
            with self.subTest(mode=mode):
                self.setUp();self.b['story_units'][0]['type']=mode
                self.b['coarse_segments'][0]['people']=['a']
                self.n['a']['role']='series_narrator'
                self.r={'items':[],'voice_routes':[],'pending_images':[]};self.resurvey()
                before=copy.deepcopy((self.r,self.b,self.n))
                self.assertEqual(self.findings(),[])
                self.assertEqual((self.r,self.b,self.n),before)

    def test_mentions_do_not_create_another_source_speaker(self):
        self.b['story_units'][0].update(type='vo',text='Beto no está aquí.')
        self.b['coarse_segments'][0]['people']=['a'];self.resurvey()
        self.assertEqual(self.findings(),[])

    def test_repeated_utterances_report_one_owner_with_source_anchors(self):
        second=copy.deepcopy(self.b['story_units'][0]);second['id']='u3'
        self.b['story_units'].append(second)
        self.b['coarse_segments'][0]['people']=['b'];self.resurvey()
        missing=[row for row in self.findings() if row[0]==MISSING]
        self.assertEqual(len(missing),1)
        self.assertIn('u1',str(missing[0]));self.assertIn('u3',str(missing[0]))

    def test_renamed_project_uses_current_structured_identity(self):
        self.p['project_id']='different-desert-play'
        self.n['yusuf']=self.n.pop('a')
        self.b['story_units'][0]['speaker']='yusuf'
        self.b['coarse_segments'][0]['people']=['b'];self.resurvey()
        self.assertIn((MISSING,'01','yusuf'),[row[:3] for row in self.findings()])

    def test_final_validator_catches_non_target_episode_omission(self):
        self.b['coarse_segments'][0]['people']=['a']
        self.b['story_units'].append(dict(id='far',episode='02',type='vo',speaker='b',text='Sí.'))
        self.b['coarse_segments'].append(dict(id='EP02_A',episode='02',people=['a']))
        self.resurvey();self.fine()
        missing=[row for row in self.final_findings() if row[0]==MISSING]
        self.assertEqual(len(missing),1);self.assertEqual(missing[0][1],'02/b')
        self.assertIn('far',missing[0][2])

    def test_legacy_no_none_and_empty_coarse_final_paths_are_preserved(self):
        self.fine();self.b.pop('coarse_segments')
        for value in ('absent',None,[]):
            with self.subTest(value=value):
                self.b.pop('coarse_segments',None)
                self.resurvey()  # Actual fine-shot voice owner, not an empty coarse ledger.
                if value!='absent':self.b['coarse_segments']=value
                self.b['appearances']['subject_sha256']=wc.appearance_subject(self.p,self.b)
                self.assertEqual(self.final_findings(),[])

    def test_plan_empty_early_return_is_not_changed_into_a_delivery_claim(self):
        self.b['coarse_segments'][0]['people']=['b'];self.resurvey()
        self.assertEqual(self.final_findings('plan'),[])
        self.assertIn(MISSING,str(self.findings()))

    def test_bad_people_shape_final_returns_structural_error_without_crashing(self):
        self.fine()
        for people in ('ab',None,True,['a','a'],[[]]):
            with self.subTest(people=people):
                self.b['coarse_segments'][0]['people']=people
                self.assertIn('APPEARANCE_COARSE_SEGMENTS_INVALID',str(self.final_findings()))


class ExplicitSpeakerNativeEntry(unittest.TestCase):
    def fixture(self):
        fixture=cli_fixture.FirstDraftCliTests('runTest');fixture.setUp()
        self.addCleanup(fixture.doCleanups);return fixture

    def omit_owner(self,f):
        cli_fixture.synthetic_inventory(f.p,f.b,[{'id':'EP01_A','episode':'01','people':['b']}])
        pw.write(f.root/'batch.json',f.b);f.p['batch']=pw.ref(f.root/'batch.json',f.root)
        pw.write(f.root/'project.json',f.p)
        f.plan['input_sha256']=d.input_subject(f.p,f.r,f.b,f.n);f.save_plan()

    def run_native(self,f,*args):
        return subprocess.run([sys.executable,'-B','-X','utf8',pw.__file__,*args],capture_output=True)

    def test_context_stays_readable_but_native_compose_refuses_without_half_write(self):
        f=self.fixture();self.omit_owner(f);before=f.containers()
        context=self.run_native(f,'compose-context','--project',str(f.root/'project.json'))
        self.assertEqual(context.returncode,0,context.stderr)
        report=f.root/'refused.json'
        result=self.run_native(f,'compose','--project',str(f.root/'project.json'),
            '--plan',str(f.root/'plan.json'),'--out',str(f.root/'candidate.json'),'--report',str(report))
        self.assertEqual(result.returncode,1)
        self.assertIn(MISSING,(result.stdout+result.stderr).decode('utf-8'))
        self.assertFalse(report.exists());self.assertFalse((f.root/'candidate.json').exists())
        self.assertEqual(f.containers(),before)

    def test_actual_writer_context_refuses_before_any_shot_prepare(self):
        f=self.fixture();self.omit_owner(f)
        import re
        text=(Path(pw.__file__).parents[1]/'assets/write-plan.md').read_text('utf-8')
        block=next(x for x in re.findall(r'```python\n(.*?)\n```',text,re.S) if '# writer-context:' in x)
        scope=dict(project=f.p,project_path=f.root/'project.json',resources=f.r,batch=f.b,names=f.n)
        with self.assertRaisesRegex(ValueError,MISSING):exec(compile(block,'actual writer-context','exec'),scope)
        self.assertNotIn('view',scope);self.assertEqual(f.b['segments'],[])

    def test_native_check_reports_coverage_error_on_existing_fine_content(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        f=source_fixture.Fixture(Path(temp.name))
        f.raw.append({'episode':2,'scenes':[{'id':'FAR','beats':[
            {'type':'vo','speaker':'ines','es':'Sigo aquí.'}]}]})
        pw.write(f.script,f.raw);f.p['sources']['script']=pw.ref(f.script,f.pp.parent)
        f.b['story_units']=pw.normalize_script(f.raw,f.names)
        cli_fixture.synthetic_inventory(f.p,f.b,[
            {'id':'EP01_A','episode':'01','people':['ines','narrator']},
            {'id':'EP01_B','episode':'01','people':['ines']},
            {'id':'EP02_A','episode':'02','people':['narrator']}])
        pw.save_task(f.pp,f.p,f.rp,f.r,f.bp,f.b)
        paths=[f.pp,f.rp,f.bp,f.script,f.name_file]
        before={str(p):p.read_bytes() for p in paths};report=f.root/'check.json'
        result=self.run_native(f,'check','--project',str(f.pp),'--stage','draft','--report',str(report))
        self.assertEqual(result.returncode,1);self.assertTrue(report.exists())
        findings=pw.load(report)['errors']
        self.assertTrue(any(row['code']==MISSING and row['where']=='02/ines' for row in findings),findings)
        self.assertFalse(any(row['code']=='INPUT_UNREADABLE_OR_SCHEMA_INVALID' for row in findings),findings)
        self.assertEqual({str(p):p.read_bytes() for p in paths},before)
        # Other unfinished fixture checks may also fail; no claim of whole-check readiness.


class OriginalSourcePages(unittest.TestCase):
    def setUp(self):
        self.ref={'path':'原始采用稿.docx','sha256':'c'*64}

    def reconstruct(self,paragraphs,budget,position=(0,0)):
        result=['' for _ in paragraphs];visited=set();pages=[]
        while True:
            page=paging.source_page(paragraphs,self.ref,position,max_bytes=budget)
            self.assertEqual(page['start'],list(position));self.assertEqual(page['source'],self.ref)
            self.assertLessEqual(len(paging.page_text(page).encode('utf-8')),budget)
            self.assertEqual(json.loads(paging.page_text(page)),page)
            for part in page['parts']:
                i=part['paragraph']-1;visited.add(i)
                self.assertEqual(part['start'],len(result[i]))
                self.assertEqual(part['text'],paragraphs[i][part['start']:part['end']])
                self.assertEqual(part['end']-part['start'],len(part['text']))
                result[i]+=part['text']
            pages.append(page)
            if page['next'] is None:break
            self.assertGreater(tuple(page['next']),tuple(position))
            position=page['next'];self.assertLess(len(pages),10000)
        self.assertEqual(result,paragraphs);self.assertEqual(visited,set(range(len(paragraphs))))
        return pages

    def test_unicode_long_paragraph_escapes_and_empty_paragraphs_reconstruct_losslessly(self):
        paragraphs=['','长段\n\t"斜线\\ ñé🙂"'*160,'','Fin.','']
        before=copy.deepcopy((paragraphs,self.ref))
        pages=self.reconstruct(paragraphs,700)
        self.assertGreater(len(pages),2)
        self.assertTrue(any(p['next'] and p['next'][1]>0 for p in pages))
        self.assertEqual((paragraphs,self.ref),before)

    def test_empty_input_all_empty_paragraphs_and_terminal_cursor_terminate(self):
        self.reconstruct([],700);self.reconstruct(['','',''],700)
        end=paging.source_page(['Fin.'],self.ref,[1,0],max_bytes=700)
        self.assertEqual(end['parts'],[]);self.assertIsNone(end['next'])

    def test_exact_output_budget_and_repeat_are_deterministic(self):
        source=['原文🙂 ñ'*400]
        page=paging.source_page(source,self.ref,[0,0],max_bytes=900)
        self.assertEqual(page,paging.source_page(source,self.ref,[0,0],max_bytes=900))
        self.assertLessEqual(len(paging.page_text(page).encode('utf-8')),900)
        self.assertIsNotNone(page['next'])

    def test_invalid_cursor_and_too_small_or_invalid_capacity_refuse(self):
        for position in ([-1,0],[2,0],[0,-1],[0,3],[True,0],[0,False],[1,1],[0],None):
            with self.subTest(position=position):
                with self.assertRaises(ValueError):paging.source_page(['abc'],self.ref,position,max_bytes=700)
        for budget in (1,0,-1,True,2.5):
            with self.subTest(budget=budget):
                with self.assertRaises(ValueError):paging.source_page(['abc'],self.ref,max_bytes=budget)

    def test_truncated_display_restarts_same_position_without_using_hidden_next(self):
        paragraphs=['开头🙂'*1000,'尾段。']
        large=paging.source_page(paragraphs,self.ref,[0,0],max_bytes=1800)
        retry=paging.source_page(paragraphs,self.ref,large['start'],max_bytes=600)
        self.assertEqual(retry['start'],large['start'])
        self.assertLess(tuple(retry['next']),tuple(large['next']))
        # Re-read the original start, not the computed end of an incompletely shown page.
        self.reconstruct(paragraphs,600,position=large['start'])

    def test_actual_template_prints_one_bounded_page_and_does_not_advance_position(self):
        text=(Path(pw.__file__).parents[1]/'assets/write-plan.md').read_text('utf-8')
        block=next(b for b in re.findall(r'```python\n(.*?)\n```',text,re.S)
                   if b.startswith('# original-source-page:'))
        scope={'original_paragraphs':['真实原文。'*300], 'original_ref':self.ref,
               'source_position':[0,0],'source_page_bytes':700}
        out=io.StringIO()
        with contextlib.redirect_stdout(out):exec(compile(block,'actual original-source-page','exec'),scope)
        self.assertEqual(json.loads(out.getvalue()),scope['page'])
        self.assertLessEqual(len(out.getvalue().encode('utf-8')),700)
        self.assertEqual(scope['source_position'],[0,0])
        self.assertIsNotNone(scope['page']['next'])
        self.assertFalse(any('read' in key.lower() or 'ack' in key.lower() for key in scope['page']))


if __name__=='__main__':unittest.main()
