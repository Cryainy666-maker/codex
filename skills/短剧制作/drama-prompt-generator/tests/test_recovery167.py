"""Synthetic filesystem recovery tests; no media/adoption or viewing claims."""
import hashlib,json,sys,tempfile,unittest
from pathlib import Path
from unittest import mock
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import batch_runtime as rt

class API:
    PROTOCOL='synthetic/1'
    def __init__(self,root):
        self.project=root/'project.json';self.media=root/'source.png'
        self.project.write_text(json.dumps({'workflow_contract_version':'1.6.7-a'}),encoding='utf-8')
        self.media.write_bytes(b'SYNTHETIC IMAGE')
    def load(self,p):return json.loads(Path(p).read_text(encoding='utf-8'))
    def digest(self,p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    def snapshot(self,p):return hashlib.sha256((self.digest(p)+self.digest(self.media)).encode()).hexdigest()
    def presentation_snapshot(self,p):return self.snapshot(p)
    def check(self,p,mode):return {'errors':[],'warnings':[],'subject_sha256':self.snapshot(p)}
    def outside(self,p):return Path(p).resolve()
    def compile_export(self,p,*,package_registered_audio=False):
        assert type(package_registered_audio) is bool
        return {'00_提示词.html':{'kind':'text','text':'SYNTHETIC <p>prompt</p>'},'第01集/图片/Image1_source.png':{'kind':'media','source':self.media}}
    def ref(self,p,base):return {'path':Path(p).relative_to(base).as_posix(),'sha256':self.digest(p)}
    def verify_export(self,p,out,*,work_root=None):
        record=self.load(Path(work_root)/'manifest.json');errors=[]
        for row in record['files']:
            q=Path(out)/row['path']
            if not q.is_file() or self.digest(q)!=row['sha256']:errors.append('CHANGED')
        if record['subject_sha256']!=self.snapshot(p):errors.append('STALE')
        return {'errors':errors}

class Recovery167Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='recovery167-');self.root=Path(self.tmp.name)
        self.api=API(self.root);self.out=self.root/'outputs'/'交付'
        self.work=rt.export_work_root(self.api.project,self.out)
    def tearDown(self):self.tmp.cleanup()
    def build(self,resume=False):return rt.recoverable_build(self.api,self.api.project,self.out,resume)
    def interrupt(self):
        with mock.patch.object(rt.shutil,'copyfile',side_effect=OSError('SYNTHETIC interruption')):
            with self.assertRaisesRegex(OSError,'interruption'):self.build(True)
        return self.work/'partial'/'files'
    def test_external_work_single_html_and_media_only(self):
        self.build();self.assertEqual(sorted(q.relative_to(self.out).as_posix() for q in self.out.rglob('*') if q.is_file()),['00_提示词.html','第01集/图片/Image1_source.png'])
        self.assertTrue((self.work/'manifest.json').is_file());self.assertTrue((self.work/'journal.json').is_file())
        self.assertEqual(self.work.parent,self.root/'work'/'交付工作资料')
    def test_target_identity_distinguishes_same_basename(self):
        other=self.root/'other'/'交付'
        self.assertNotEqual(self.work,rt.export_work_root(self.api.project,other))
    def test_interrupted_copy_reuses_checked_text(self):
        self.interrupt();r=self.build(True);self.assertEqual(r['reused_files'],1);self.assertEqual(r['written_files'],1)
    def test_changed_real_input_refuses_resume(self):
        self.interrupt();self.api.media.write_bytes(b'CHANGED REAL INPUT')
        with self.assertRaisesRegex(ValueError,'BUILD_RESUME_INPUT_CHANGED'):self.build(True)
    def test_changed_project_refuses_resume(self):
        self.interrupt();self.api.project.write_text('{"workflow_contract_version":"1.6.7-a","changed":1}')
        with self.assertRaisesRegex(ValueError,'BUILD_RESUME_INPUT_CHANGED'):self.build(True)
    def test_modified_completed_file_refuses_resume(self):
        folder=self.interrupt();(folder/'00_提示词.html').write_text('MANUAL CHANGE')
        with self.assertRaisesRegex(ValueError,'BUILD_STAGE_FILE_CHANGED'):self.build(True)
    def test_deleted_completed_file_refuses_resume(self):
        folder=self.interrupt();(folder/'00_提示词.html').unlink()
        with self.assertRaisesRegex(ValueError,'BUILD_STAGE_FILE_CHANGED'):self.build(True)
    def test_untracked_file_and_empty_directory_refuse_resume(self):
        folder=self.interrupt();extra=folder/'manual.txt';extra.write_text('unknown')
        with self.assertRaisesRegex(ValueError,'UNTRACKED_FILE'):self.build(True)
        extra.unlink();(folder/'manual').mkdir()
        with self.assertRaisesRegex(ValueError,'UNTRACKED_FILE'):self.build(True)
    def test_rename_then_journal_interruption_validates_and_commits(self):
        real=rt.atomic_text
        def fail(p,text,*args,**kwargs):
            if Path(p)==self.work/'journal.json' and json.loads(text)['status']=='committed':raise OSError('SYNTHETIC after rename')
            return real(p,text,*args,**kwargs)
        with mock.patch.object(rt,'atomic_text',side_effect=fail):
            with self.assertRaisesRegex(OSError,'after rename'):self.build(True)
        self.assertTrue(self.out.is_dir());self.assertEqual(self.api.load(self.work/'journal.json')['status'],'writing')
        self.assertEqual(self.build(True)['status'],'DRAFT_EXPORT_REUSED')
        self.assertEqual(self.api.load(self.work/'journal.json')['status'],'committed')
    def test_rename_then_interruption_does_not_accept_tamper(self):
        real=rt.atomic_text
        def fail(p,text,*args,**kwargs):
            if Path(p)==self.work/'journal.json' and json.loads(text)['status']=='committed':raise OSError('after rename')
            return real(p,text,*args,**kwargs)
        with mock.patch.object(rt,'atomic_text',side_effect=fail):
            with self.assertRaises(OSError):self.build(True)
        (self.out/'00_提示词.html').write_text('MANUAL CHANGE')
        with self.assertRaisesRegex(ValueError,'BUILD_STAGE_FILE_CHANGED'):self.build(True)
        self.assertEqual(self.api.load(self.work/'journal.json')['status'],'writing')
    def test_existing_without_journal_is_never_success(self):
        self.out.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError,'BUILD_UNTRACKED_OUTPUT'):self.build(True)
    def test_default_refuses_overwrite_and_committed_delete_refuses_rebuild(self):
        self.build()
        with self.assertRaisesRegex(ValueError,'refusing overwrite'):self.build()
        rt.shutil.rmtree(self.out)
        with self.assertRaisesRegex(ValueError,'BUILD_COMMITTED_OUTPUT_MISSING'):self.build(True)
    def test_owned_abrupt_temp_preserved_outside_delivery(self):
        folder=self.interrupt();q=folder/'第01集/图片';q.mkdir(parents=True,exist_ok=True)
        (q/('.Image1_source.png.'+'a'*32+'.tmp')).write_bytes(b'PARTIAL')
        self.build(True);self.assertEqual(len(list((self.work/'interrupted-files').rglob('*.tmp'))),1)
        self.assertFalse(list(self.out.rglob('*.tmp')))
    def test_bad_journal_completed_hash_is_not_trusted(self):
        self.interrupt();journal=self.api.load(self.work/'journal.json');journal['completed']['fake']='a'*64
        rt.atomic_text(self.work/'journal.json',rt.json_text(journal))
        with self.assertRaisesRegex(ValueError,'BUILD_JOURNAL_INVALID'):self.build(True)
    def test_work_root_cannot_be_delivery_ancestor(self):
        dest=self.root/'work'/'交付工作资料'
        with self.assertRaisesRegex(ValueError,'PATH_CONFLICT'):rt.export_work_root(self.api.project,dest)

class RealWorkflowRecovery167Tests(unittest.TestCase):
    def test_real_compiler_copy_interruption_and_external_verifier_resume(self):
        from test_workflow167 import fixed_fixture,w
        with tempfile.TemporaryDirectory(prefix='real-recovery167-') as tmp:
            root=Path(tmp);f=fixed_fixture(root/'fixture');out=root/'outputs'/'交付'
            real=rt.shutil.copyfile;count=[0]
            def fail(a,b,*args,**kwargs):
                count[0]+=1
                if count[0]==2:raise OSError('SYNTHETIC copy interruption')
                return real(a,b,*args,**kwargs)
            with mock.patch.object(rt.shutil,'copyfile',side_effect=fail):
                with self.assertRaises(OSError):w.resume_build(f.pp,out)
            self.assertFalse(out.exists())
            result=w.resume_build(f.pp,out);self.assertGreater(result['reused_files'],0)
            self.assertEqual(w.verify_export(f.pp,out)['errors'],[])
            self.assertFalse((out/'manifest.json').exists())
            self.assertEqual(len(list(out.rglob('*.html'))),1)
    def test_real_compiler_after_rename_interruption_needs_current_complete_bytes(self):
        from test_workflow167 import fixed_fixture,w
        with tempfile.TemporaryDirectory(prefix='real-publish167-') as tmp:
            root=Path(tmp);f=fixed_fixture(root/'fixture');out=root/'outputs'/'交付'
            work=rt.export_work_root(f.pp,out);real=rt.atomic_text
            def fail(p,text,*args,**kwargs):
                if Path(p)==work/'journal.json' and json.loads(text)['status']=='committed':raise OSError('SYNTHETIC after rename')
                return real(p,text,*args,**kwargs)
            with mock.patch.object(rt,'atomic_text',side_effect=fail):
                with self.assertRaises(OSError):w.resume_build(f.pp,out)
            self.assertEqual(w.resume_build(f.pp,out)['status'],'DRAFT_EXPORT_REUSED')
            self.assertEqual(w.verify_export(f.pp,out)['errors'],[])
            (out/'00_提示词.html').write_text('SYNTHETIC tamper',encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'BUILD_STAGE_FILE_CHANGED'):w.resume_build(f.pp,out)

if __name__=='__main__':unittest.main()
