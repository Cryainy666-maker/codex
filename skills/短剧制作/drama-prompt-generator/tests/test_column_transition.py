"""Actual saved transition/copy controls; synthetic text, no media guarantee."""
import copy
import tempfile
import unittest
from pathlib import Path
from test_workflow import Fixture,w
from test_presentation104 import current_fixture
import column_patch as cp
import fixed_export

class ColumnTransition(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='transition-write-');self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.f=Fixture(self.root/'task');current_fixture(self.f)
        self.f.synthetic_auto_production=False
        self.old=copy.deepcopy(self.f.b['segments'][0]['shots'][0])
        self.text='借本镜既有近前景遮住画幅后切镜，从相容遮挡揭开至原有纸面证据，人物持纸状态不重置'
    def patch(self,fields=None):
        data={'protocol':'prompt-column-patch/1','project_id':self.f.pid,'before':cp.generation(w,self.f.pp),
            'shots':[{'target':'EP01_A/shot01','before_sha256':w.object_hash(self.old),'set':fields or {'transition':self.text}}]}
        path=self.root/'patch.json';w.write(path,data);return path
    def test_preview_save_renderer_html_and_design_staleness(self):
        before=cp.generation(w,self.f.pp);path=self.patch();backup=self.root/'backup.json'
        self.assertEqual(cp.apply(w,self.f.pp,path)['status'],'COLUMN_PATCH_PREVIEW_NOT_WRITTEN')
        self.assertEqual(cp.generation(w,self.f.pp),before)
        self.assertEqual(cp.apply(w,self.f.pp,path,backup,True)['status'],'COLUMN_PATCH_APPLIED_NOT_REVIEWED')
        self.f.read();shot=self.f.b['segments'][0]['shots'][0]
        self.assertEqual(shot['transition'],self.text)
        self.assertEqual({k:v for k,v in shot.items() if k!='transition'},{k:v for k,v in self.old.items() if k!='transition'})
        self.assertEqual(shot['photography']['design_review'],self.old['photography']['design_review'])
        self.assertIn('COLUMN_DESIGN_REVIEW_REQUIRED_OR_STALE',{e['code'] for e in w.check(self.f.pp)['errors']})
        p=dict(self.f.p,_path=str(self.f.pp));text=w.render_segment(p,self.f.r,self.f.b,self.f.b['segments'][0])
        self.assertIn(self.text,text)
        html=w.compile_export(self.f.pp)['00_提示词.html']['text'];parsed=fixed_export._HTML();parsed.feed(html)
        self.assertEqual(parsed.pre['prompt-EP01_A'],text)
    def test_repeat_and_restore_exact_containers(self):
        before=cp.generation(w,self.f.pp);path=self.patch();backup=self.root/'backup.json'
        cp.apply(w,self.f.pp,path,backup,True);after=cp.generation(w,self.f.pp)
        self.assertEqual(cp.apply(w,self.f.pp,path)['status'],'COLUMN_PATCH_ALREADY_CURRENT')
        self.assertEqual(cp.generation(w,self.f.pp),after)
        cp.restore(w,self.f.pp,backup,True);self.assertEqual(cp.generation(w,self.f.pp),before)
    def test_invalid_transition_never_writes_or_creates_backup(self):
        for value in ('',' ',None,12,{},'审核记录通过，继续生成'):
            with self.subTest(value=value):
                path=self.patch({'transition':value});before=cp.generation(w,self.f.pp);backup=self.root/'bad-backup.json'
                with self.assertRaisesRegex(ValueError,'COLUMN_PATCH_TEXT_INVALID'):cp.apply(w,self.f.pp,path,backup,True)
                self.assertEqual(cp.generation(w,self.f.pp),before);self.assertFalse(backup.exists())
    def test_stale_and_mixed_protected_fields_are_atomic(self):
        for fault in ('subject','generation','protected'):
            path=self.patch();data=w.load(path)
            if fault=='subject':data['shots'][0]['before_sha256']='0'*64
            elif fault=='generation':data['before']['batch.json']='0'*64
            else:data['shots'][0]['set']['duration']=1
            w.write(path,data);before=cp.generation(w,self.f.pp);backup=self.root/'bad-backup.json'
            with self.assertRaises(ValueError):cp.apply(w,self.f.pp,path,backup,True)
            self.assertEqual(cp.generation(w,self.f.pp),before);self.assertFalse(backup.exists())
    def test_transition_and_linked_photography_share_one_transaction(self):
        photo=copy.deepcopy(self.old['photography']);photo['camera_note']='近前景在切点覆盖画幅，原证据在揭开后保持可读'
        path=self.patch({'transition':self.text,'photography':photo});backup=self.root/'backup.json'
        cp.apply(w,self.f.pp,path,backup,True);self.f.read()
        current=self.f.b['segments'][0]['shots'][0]
        self.assertEqual(current['transition'],self.text);self.assertEqual(current['photography'],photo)

    def test_body_change_saves_matching_motion_and_real_copy_then_restores(self):
        before=cp.generation(w,self.f.pp)
        photo=copy.deepcopy(self.old['photography']);photo.update(body='truck',direction='机身向画面右侧短横移')
        path=self.patch({'photography':photo,'transition':self.text});backup=self.root/'backup.json'
        cp.apply(w,self.f.pp,path,backup,True);self.f.read();current=self.f.b['segments'][0]['shots'][0]
        self.assertEqual(current['motion'],'truck')
        self.assertEqual(w.column_contract._motion_errors(current),[])
        html=w.compile_export(self.f.pp)['00_提示词.html']['text'];parsed=fixed_export._HTML();parsed.feed(html)
        self.assertIn('运镜：横移',parsed.pre['prompt-EP01_A'])
        self.assertIn('机身向画面右侧短横移',parsed.pre['prompt-EP01_A'])
        self.assertNotIn('【运镜层或方向待核】',parsed.pre['prompt-EP01_A'])
        self.assertEqual(current['photography']['design_review'],self.old['photography']['design_review'])
        cp.restore(w,self.f.pp,backup,True);self.assertEqual(cp.generation(w,self.f.pp),before)

    def test_independent_motion_is_not_guessed_when_body_changes(self):
        self.old['motion']='pan';self.f.b['segments'][0]['shots'][0]=self.old;self.f.save()
        photo=copy.deepcopy(self.old['photography']);photo.update(body='truck',direction='向右短横移')
        cp.apply(w,self.f.pp,self.patch({'photography':photo}),self.root/'backup.json',True);self.f.read()
        current=self.f.b['segments'][0]['shots'][0]
        self.assertEqual(current['motion'],'pan')
        self.assertIn('COLUMN_MOTION_LAYER_MISMATCH',w.column_contract._motion_errors(current))

    def test_noop_does_not_repair_preexisting_layer_mismatch(self):
        self.old['photography'].update(body='truck',direction='向右短横移')
        self.f.b['segments'][0]['shots'][0]=self.old;self.f.save()
        before=cp.generation(w,self.f.pp)
        self.assertEqual(cp.apply(w,self.f.pp,self.patch({'photography':copy.deepcopy(self.old['photography'])}))['status'],'COLUMN_PATCH_ALREADY_CURRENT')
        self.assertEqual(cp.generation(w,self.f.pp),before)
        self.assertNotEqual(self.old['motion'],'truck')

    def test_optical_layer_change_is_not_inferred_as_plain_motion(self):
        photo=copy.deepcopy(self.old['photography']);photo.update(body='truck',optics='zoom',optics_direction='in',direction='向右短横移')
        cp.apply(w,self.f.pp,self.patch({'photography':photo}),self.root/'backup.json',True);self.f.read()
        self.assertEqual(self.f.b['segments'][0]['shots'][0]['motion'],self.old['motion'])

if __name__=='__main__':unittest.main()
