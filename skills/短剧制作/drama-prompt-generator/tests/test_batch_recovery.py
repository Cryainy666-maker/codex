"""Synthetic recovery/dependency/ledger controls; no actual media/user approval."""
import copy,html,json,tempfile,unittest,subprocess,sys
from pathlib import Path
from unittest import mock
from test_workflow import Fixture,w
from synthetic_quality import approve_synthetic_quality
import batch_runtime as rt

class BatchRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='batch-recovery-');self.root=Path(self.tmp.name)
        self.f=Fixture(self.root/'fixture');self.out=self.root/'export'
    def tearDown(self):self.tmp.cleanup()
    def interrupt(self):
        real=rt.shutil.copyfile;count=[0]
        def fail(a,b,*args,**kwargs):
            count[0]+=1
            if count[0]==2:raise OSError('SYNTHETIC copy interruption')
            return real(a,b,*args,**kwargs)
        with mock.patch.object(rt.shutil,'copyfile',side_effect=fail):
            with self.assertRaises(OSError):w.resume_build(self.f.pp,self.out)
        return self.out.with_name('.'+self.out.name+'.partial')
    def six(self):
        a,b=self.f.b['segments'];base=copy.deepcopy(b)
        for letter in 'CDEF':
            seg=copy.deepcopy(base);seg.update(id='EP01_'+letter,label=letter)
            for sh in seg['shots']:sh['speech']=[];sh['action_ids']=[]
            self.f.b['segments'].append(seg)
        prior=None
        for seg in self.f.b['segments']:
            for i,sh in enumerate(seg['shots']):
                sh['continuity']['from']=prior;prior=w.shot_key(seg,i)
        self.f.save()
    def signed_ledger(self):
        self.f.save();self.f.reviews();ledger=w.review_ledger(self.f.pp)
        ledger.update(status='pass',reviewer='SYNTHETIC real control author')
        for row in ledger['items']:
            for finding in row['checks'].values():finding.update(status='pass',reason='SYNTHETIC current field contract verified; not actual geometry approval')
        approve_synthetic_quality(ledger['quality'])
        q=self.f.pp.parent/'work/ledger.json';w.write(q,ledger)
        self.f.b['reviews']['continuity']={'status':'pass','reviewer':ledger['reviewer'],'subject_sha256':w.snapshot(self.f.pp),'evidence':w.ref(q,self.f.pp.parent)}
        self.f.save();self.assertEqual(self.f.errors('delivery'),set())
        return q,ledger
    def bind(self,q,ledger):
        w.write(q,ledger);self.f.b['reviews']['continuity']['evidence']=w.ref(q,self.f.pp.parent);self.f.save()
    def test_copy_interruption_keeps_formal_absent_and_resumes(self):
        stage=self.interrupt();self.assertFalse(self.out.exists());self.assertTrue((stage/'journal.json').is_file())
        result=w.resume_build(self.f.pp,self.out);self.assertEqual(result['status'],'DRAFT_EXPORT_WRITTEN')
        self.assertGreater(result['reused_files'],0);self.assertEqual(w.verify_export(self.f.pp,self.out)['errors'],[])
        text=(self.out/'第01集/A段/提示词.txt').read_text(encoding='utf-8')
        self.assertIn(html.escape(text),(self.out/'第01集/A段/提示词.html').read_text(encoding='utf-8'))
    def test_resume_published_export_is_idempotent_not_production_release(self):
        w.resume_build(self.f.pp,self.out);before=(self.out/'manifest.json').read_bytes()
        r=w.resume_build(self.f.pp,self.out);self.assertEqual(r['status'],'DRAFT_EXPORT_REUSED')
        self.assertFalse(r['production_released']);self.assertEqual(before,(self.out/'manifest.json').read_bytes())
    def test_default_build_still_refuses_published_overwrite(self):
        w.build(self.f.pp,self.out)
        with self.assertRaises(ValueError):w.build(self.f.pp,self.out)
    def test_changed_input_cannot_resume_old_stage(self):
        self.interrupt();self.f.b['segments'][0]['shots'][0]['picture']+='；目光停住。';self.f.save()
        with self.assertRaisesRegex(ValueError,'BUILD_RESUME_INPUT_CHANGED'):w.resume_build(self.f.pp,self.out)
        self.assertFalse(self.out.exists())
    def test_bad_completed_stage_file_is_not_silently_reused(self):
        stage=self.interrupt();q=next((stage/'files').rglob('*.txt'));q.write_text('SYNTHETIC damaged',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'BUILD_STAGE_FILE_CHANGED'):w.resume_build(self.f.pp,self.out)
    def test_extra_stage_file_blocks(self):
        stage=self.interrupt();(stage/'files/extra.js').write_text('bad',encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'BUILD_STAGE_UNTRACKED_FILE'):w.resume_build(self.f.pp,self.out)
    def test_commit_rename_interruption_resumes_after_verification(self):
        real=Path.rename
        def fail(path,target):
            if path.name=='files':raise OSError('SYNTHETIC commit interruption')
            return real(path,target)
        with mock.patch.object(Path,'rename',fail):
            with self.assertRaises(OSError):w.resume_build(self.f.pp,self.out)
        self.assertFalse(self.out.exists());self.assertEqual(w.resume_build(self.f.pp,self.out)['status'],'DRAFT_EXPORT_WRITTEN')
    def test_abrupt_subprocess_exit_keeps_temp_and_resume_preserves_evidence(self):
        script=self.root/'abrupt.py'
        script.write_text('''import sys,os
sys.path.insert(0,sys.argv[1])
import prompt_workflow as w,batch_runtime as rt
real=rt.shutil.copyfile
count=[0]
def copy_then_exit(src,dst):
    real(src,dst);count[0]+=1
    if count[0]==2:os._exit(97)
rt.shutil.copyfile=copy_then_exit
w.resume_build(sys.argv[2],sys.argv[3])
''',encoding='utf-8')
        r=subprocess.run([sys.executable,'-X','utf8','-B',str(script),str(w.PACKAGE/'scripts'),str(self.f.pp),str(self.out)],capture_output=True,text=True)
        self.assertEqual(r.returncode,97,r.stderr);self.assertFalse(self.out.exists())
        result=w.resume_build(self.f.pp,self.out)
        self.assertEqual(result['status'],'DRAFT_EXPORT_WRITTEN')
        stage=self.out.with_name('.'+self.out.name+'.partial')
        self.assertTrue(list((stage/'interrupted-files').rglob('*.tmp')))
        self.assertEqual(w.verify_export(self.f.pp,self.out)['errors'],[])
    def test_atomic_json_failure_preserves_previous_state(self):
        state=self.root/'state.json';w.write(state,{'old':True});before=state.read_bytes();real=rt.os.replace
        def fail(src,dst):
            if Path(dst)==state:raise OSError('SYNTHETIC state interruption')
            return real(src,dst)
        with mock.patch.object(rt.os,'replace',side_effect=fail):
            with self.assertRaises(OSError):w.write(state,{'new':True})
        self.assertEqual(state.read_bytes(),before)
    def transaction_failure(self):
        real=rt.os.replace
        def fail(src,dst):
            if Path(dst).name=='batch.json':raise OSError('SYNTHETIC container interruption')
            return real(src,dst)
        self.f.b['segments'][0]['shots'][0]['picture']+='；右手未松。'
        with mock.patch.object(rt.os,'replace',side_effect=fail):
            with self.assertRaises(OSError):self.f.save()
    def test_three_container_interruption_is_completed_on_read(self):
        self.transaction_failure();self.assertTrue((self.f.pp.parent/'.task-transaction.json').exists())
        self.f.read();self.assertIn('右手未松',self.f.b['segments'][0]['shots'][0]['picture'])
        self.assertFalse((self.f.pp.parent/'.task-transaction.json').exists());self.assertEqual(self.f.errors(),set())
    def test_redo_does_not_overwrite_third_generation_edit(self):
        self.transaction_failure();q=self.f.pp.parent/'batch.json';data=w.load(q);data['manual_third_generation']=True
        q.write_text(json.dumps(data),encoding='utf-8');before=q.read_bytes()
        with self.assertRaisesRegex(ValueError,'TASK_RECOVERY_CONFLICT'):w.read_task(self.f.pp)
        self.assertEqual(q.read_bytes(),before)
    def test_redo_rejects_invalid_or_escaping_journal(self):
        q=self.f.pp.parent/'.task-transaction.json';w.write(q,{'protocol':'prompt-task-transaction/1','files':[{'name':'../other.json'}]})
        with self.assertRaisesRegex(ValueError,'TASK_RECOVERY_JOURNAL_INVALID'):w.read_task(self.f.pp)
    def test_remote_tail_source_invalidates_local_dependency(self):
        self.six();d=self.f.b['segments'][3];d['continuation'].update(use=True,**{'from':'EP01_A'},status='planned');self.f.save()
        before=w.snapshot(self.f.pp,'EP01_D')
        self.f.b['segments'][0]['shots'][-1]['continuity']['end_state']='Inés已在门外停稳，右手持纸。';self.f.save()
        self.assertNotEqual(before,w.snapshot(self.f.pp,'EP01_D'))
    def test_remote_tail_transitive_dependencies_are_included(self):
        self.six();self.f.b['segments'][3]['continuation'].update(use=True,**{'from':'EP01_A'})
        self.f.b['segments'][5]['continuation'].update(use=True,**{'from':'EP01_D'});self.f.save()
        self.assertIn('EP01_A',{x['id'] for x in rt.dependency_segments(self.f.b,'EP01_F')})
    def test_single_segment_change_does_not_invalidate_unrelated_front(self):
        self.six();before=w.snapshot(self.f.pp,'EP01_A');back=w.snapshot(self.f.pp,'EP01_F')
        self.f.b['segments'][-1]['shots'][-1]['picture']+='；停住。';self.f.save()
        self.assertEqual(before,w.snapshot(self.f.pp,'EP01_A'));self.assertNotEqual(back,w.snapshot(self.f.pp,'EP01_F'))
    def test_unrelated_source_note_is_projected_but_unregistered_bytes_still_block(self):
        self.six();self.f.synthetic_auto_production=False
        before=w.snapshot(self.f.pp,'EP01_A');q=w.resolve(self.f.p['sources']['observations'],self.f.pp.parent)
        facts=w.load(q);facts['items'][-1]['basis']+=' unrelated note';w.write(q,facts)
        self.assertIn('FILE_CHANGED',self.f.errors())
        self.f.p['sources']['observations']=w.ref(q,self.f.pp.parent);self.f.save()
        self.assertEqual(before,w.snapshot(self.f.pp,'EP01_A'))
    def test_v2_triad_source_note_is_local_but_relevant_source_changes_are_stale(self):
        self.six();self.f.synthetic_auto_production=False
        q=w.resolve(self.f.p['sources']['observations'],self.f.pp.parent);facts=w.load(q)
        prior=None
        for seg in self.f.b['segments']:
            first=seg['shots'][0]
            if prior:
                h=seg['continuation']['handoff'];h['protocol']='prompt-triad-review/2'
                h['subject_sha256']=w.triad_content_subject(prior,first,seg['shots'][1],facts)
            prior=seg['shots'][-1]
        self.f.save();self.assertNotIn('BOUNDARY_TRIAD_REVIEW_REQUIRED_OR_STALE',self.f.errors())
        before=w.snapshot(self.f.pp,'EP01_A');facts['items'][-1]['basis']+=' other row note';w.write(q,facts)
        self.f.p['sources']['observations']=w.ref(q,self.f.pp.parent);self.f.save()
        self.assertEqual(before,w.snapshot(self.f.pp,'EP01_A'))
        errors=w.check(self.f.pp,'draft')['errors']
        bad={e['where'] for e in errors if e['code']=='BOUNDARY_TRIAD_REVIEW_REQUIRED_OR_STALE'}
        self.assertNotIn('EP01_B/shot01',bad);self.assertIn('EP01_F/shot01',bad)
    def test_ledger_generated_pending_and_fail_not_washed(self):
        ledger=w.review_ledger(self.f.pp);self.assertEqual(ledger['status'],'pending')
        ledger['items'][0]['checks']['hands'].update(status='fail',reason='Synthetic known impossible hand switch')
        refreshed=w.review_ledger(self.f.pp,ledger)
        self.assertEqual(refreshed['items'][0]['checks']['hands']['status'],'fail')
    def test_ledger_changed_target_pending_and_other_targets_retained(self):
        self.six();ledger=w.review_ledger(self.f.pp)
        self.f.b['segments'][-1]['shots'][-1]['picture']+='；停住。';self.f.save()
        after=w.review_ledger(self.f.pp,ledger)
        self.assertIn('shot:EP01_A/shot01',after['refresh']['retained'])
        self.assertIn('shot:EP01_F/shot02',after['refresh']['recheck'])
        self.assertTrue(all(v['status']=='pending' for r in after['items'] if r['target']=='shot:EP01_F/shot02' for v in r['checks'].values()))
    def test_compact_ledger_validates_current_actual_judgments(self):self.signed_ledger()
    def test_compact_ledger_missing_domain_blocks(self):
        q,ledger=self.signed_ledger();del ledger['items'][0]['checks']['hands'];self.bind(q,ledger)
        self.assertIn('CONTINUITY_DOMAIN_COVERAGE_MISMATCH',self.f.errors('delivery'))
    def test_compact_ledger_missing_required_anchor_blocks(self):
        q,ledger=self.signed_ledger();ledger['items'][0]['checks']['position']['checked_fields'].remove('current.end_state');self.bind(q,ledger)
        self.assertIn('CONTINUITY_CROSS_FIELD_EVIDENCE_REQUIRED',self.f.errors('delivery'))
    def test_compact_ledger_changed_pool_cannot_fake_current(self):
        q,ledger=self.signed_ledger();key=ledger['items'][0]['target'];ledger['evidence_pool'][key]['fields']['current.space']='forged';self.bind(q,ledger)
        self.assertIn('CONTINUITY_LEDGER_INVALID',self.f.errors('delivery'))
    def test_compact_ledger_fail_still_blocks(self):
        q,ledger=self.signed_ledger();ledger['items'][0]['checks']['hands'].update(status='fail',reason='SYNTHETIC independent contradiction found');self.bind(q,ledger)
        self.assertIn('CONTINUITY_FINDING_UNRESOLVED',self.f.errors('delivery'))
    def test_different_story_never_retains_identical_review_targets(self):
        ledger=w.review_ledger(self.f.pp)
        for row in ledger['items']:
            for finding in row['checks'].values():finding.update(status='pass',reason='SYNTHETIC source story judgment only')
        other=Fixture(self.root/'other-story',fantasy=True,user_inventory=True)
        new=w.review_ledger(other.pp,ledger)
        self.assertEqual(new['refresh']['retained'],[])
        self.assertTrue(all(v['status']=='pending' for row in new['items'] for v in row['checks'].values()))
    def test_wrong_ledger_task_identity_cannot_be_relabelled_current(self):
        q,ledger=self.signed_ledger();ledger['task_identity']='D:/SYNTHETIC/another-task/project.json';self.bind(q,ledger)
        self.assertIn('CONTINUITY_LEDGER_INVALID',self.f.errors('delivery'))
    def test_wrong_ledger_policy_cannot_reuse_old_judgments(self):
        ledger=w.review_ledger(self.f.pp);ledger['policy_fingerprint']='0'*64
        refreshed=w.review_ledger(self.f.pp,ledger);self.assertEqual(refreshed['refresh']['retained'],[])
    def test_coarse_inventory_before_detailed_shots(self):
        self.f.b['coarse_segments']=[{'id':'EP01_A','people':['ines']},{'id':'EP01_B','people':['ines','narrator']}]
        self.f.b['segments']=[];plan=w.appearance_template(self.f.p,self.f.b)
        counts={r['entity_id']:r['segments'] for r in plan['entities']};self.assertEqual(counts['ines'],['EP01_A','EP01_B'])
        self.assertEqual(plan['status'],'pending');self.assertEqual(plan['coverage'],'unresolved')
    def test_appearance_mismatch_between_coarse_and_fine_is_not_accepted(self):
        self.f.b['coarse_segments']=[{'id':'EP01_A','people':['ines','narrator']}];self.f.save()
        self.assertIn('APPEARANCE_SEGMENTS_MISMATCH',self.f.errors('delivery'))
    def test_other_project_cannot_reuse_published_or_state(self):
        w.resume_build(self.f.pp,self.out);other=Fixture(self.root/'other',fantasy=True)
        self.assertTrue(w.resume_build(other.pp,self.out)['errors'])
        state=self.root/'state.json';w.write(state,{'project_id':'another-story','records':{}})
        with self.assertRaisesRegex(ValueError,'another project'):w.batch_status(self.f.pp,state)

if __name__=='__main__':unittest.main()
