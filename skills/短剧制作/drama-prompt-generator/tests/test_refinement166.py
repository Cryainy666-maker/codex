"""Synthetic counterexamples, never real footage or human acceptance."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from test_workflow import Fixture,w
import column_contract as cc
import column_patch as cp
import batch_runtime as rt
from production_contract import photo_signature,triad_bundle


class RefinementTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='columns166-integration-')
        self.root=Path(self.tmp.name);self.f=Fixture(self.root/'fixture')
        self.f.synthetic_auto_production=False
    def tearDown(self):self.tmp.cleanup()
    def new(self):
        self.f.p['workflow_contract_version']='1.6.6-a';self.f.save()
    def patch(self,change=None):
        self.new();sh=self.f.b['segments'][0]['shots'][0]
        patch={'protocol':'prompt-column-patch/1','project_id':self.f.pid,'before':cp.generation(w,self.f.pp),
               'shots':[{'target':'EP01_A/shot01','before_sha256':w.object_hash(sh),
                         'set':change or {'space':'Image1001站在门内，面向木门。'},
                         'fact_mapping':[{'from':sh['space'],'to':'space+picture','basis':'SYNTHETIC movement test only'}]}]}
        q=self.root/'patch.json';w.write(q,patch);return q
    def test_stale_pending_boundary_not_exempted_by_append(self):
        self.f.reviews();a,b=self.f.b['segments'];sh=b['shots'][0]
        h=b['continuation']['handoff'];h['status']='pending';h.pop('reviewer',None);h.pop('evidence',None)
        h['append_only_base']=triad_bundle(a['shots'][-1],sh,b['shots'][1])
        sh['space']+='；Image1001已在门外。';sh['picture']+='；纸已交给画外接收者。'
        self.f.save();r=w.check(self.f.pp,'draft')
        self.assertIn('BOUNDARY_TRIAD_REVIEW_REQUIRED_OR_STALE',{x['code'] for x in r['errors']})
        self.assertNotIn('BOUNDARY_APPEND_ONLY_ACCEPTED',{x['code'] for x in r['warnings']})
    def test_already_named_sound_is_not_prefixed_twice(self):
        self.f.b['segments'][0]['sound']='Inés Audio1005：清楚克制。'
        self.f.p['_path']=str(self.f.pp)
        text=w.render_segment(self.f.p,self.f.r,self.f.b,self.f.b['segments'][0])
        self.assertIn('声音：Inés Audio1005：',text);self.assertNotIn('Inés Inés',text)
    def test_new_environment_and_lens_enter_signatures(self):
        self.new();before={t['target']:t['subject_sha256'] for t in w.continuity_targets(self.f.pp)}
        sh=self.f.b['segments'][0]['shots'][0];p=copy.deepcopy(sh)
        sh['photography']['lens_mm']=50
        sh['environment']={'kind':'scene','resource_id':'r2','basis':'SYNTHETIC source'}
        self.f.save();after={t['target']:t['subject_sha256'] for t in w.continuity_targets(self.f.pp)}
        self.assertNotEqual(before['shot:EP01_A/shot01'],after['shot:EP01_A/shot01'])
        self.assertNotEqual(photo_signature(p),photo_signature(sh))
    def test_only_new_contract_removes_render_version_from_policy(self):
        self.new();original=w.RENDER_VERSION;before=w.policy_identity(self.f.p)
        w.RENDER_VERSION+=1
        try:self.assertEqual(before,w.policy_identity(self.f.p))
        finally:w.RENDER_VERSION=original
        self.f.p['workflow_contract_version']='1.6.5-a';before=w.policy_identity(self.f.p);w.RENDER_VERSION+=1
        try:self.assertNotEqual(before,w.policy_identity(self.f.p))
        finally:w.RENDER_VERSION=original
    def test_environment_basis_wording_cannot_fake_a_camera_cut(self):
        sh=copy.deepcopy(self.f.b['segments'][0]['shots'][0])
        sh['environment']={'kind':'scene','resource_id':'r2','basis':'Original annotation'}
        before=photo_signature(sh);sh['environment']['basis']='Different annotation only'
        self.assertEqual(before,photo_signature(sh))
    def test_local_scene_annotations_do_not_allow_rewriting_source_identity(self):
        self.new();self.f.r['items'][1]['anchors']=['木门'];self.f.r['items'][1]['name']='SYNTHETIC changed imported name'
        self.f.save()
        self.assertIn('UPSTREAM_FACT_REWRITTEN',{e['code'] for e in w.check(self.f.pp,'draft')['errors']})
    def test_patch_preview_write_repeat_restore(self):
        q=self.patch();before=cp.generation(w,self.f.pp);backup=self.root/'backup.json'
        self.assertEqual(cp.apply(w,self.f.pp,q)['status'],'COLUMN_PATCH_PREVIEW_NOT_WRITTEN')
        self.assertEqual(before,cp.generation(w,self.f.pp))
        self.assertEqual(cp.apply(w,self.f.pp,q,backup,True)['status'],'COLUMN_PATCH_APPLIED_NOT_REVIEWED')
        self.assertEqual(cp.apply(w,self.f.pp,q)['status'],'COLUMN_PATCH_ALREADY_CURRENT')
        self.assertEqual(cp.restore(w,self.f.pp,backup)['status'],'COLUMN_RESTORE_PREVIEW_NOT_WRITTEN')
        cp.restore(w,self.f.pp,backup,True);self.assertEqual(before,cp.generation(w,self.f.pp))
    def test_patch_rejects_protected_speech_and_partial_application(self):
        q=self.patch({'speech':[]});before=cp.generation(w,self.f.pp)
        with self.assertRaisesRegex(ValueError,'FIELD_OR_TARGET'):cp.apply(w,self.f.pp,q,self.root/'backup',True)
        self.assertEqual(before,cp.generation(w,self.f.pp))
    def test_stale_generation_and_duplicate_target_refused(self):
        q=self.patch();patch=w.load(q);patch['before']['batch.json']='0'*64;w.write(q,patch)
        with self.assertRaisesRegex(ValueError,'GENERATION_STALE'):cp.apply(w,self.f.pp,q)
        patch['shots']*=2;w.write(q,patch)
        with self.assertRaisesRegex(ValueError,'DUPLICATE'):cp.apply(w,self.f.pp,q)
    def test_restore_rejects_later_user_edit(self):
        q=self.patch();backup=self.root/'backup';cp.apply(w,self.f.pp,q,backup,True)
        self.f.read();self.f.b['segments'][1]['shots'][0]['picture']+='；SYNTHETIC later edit';self.f.save()
        with self.assertRaisesRegex(ValueError,'LATER_EDIT_CONFLICT'):cp.restore(w,self.f.pp,backup,True)
    def test_task_commit_rejects_concurrent_generation(self):
        before=cp.generation(w,self.f.pp);self.f.b['segments'][0]['shots'][0]['picture']+='；SYNTHETIC newer edit';self.f.save()
        with self.assertRaisesRegex(ValueError,'TASK_EDIT_CONFLICT'):
            rt.save_containers(w,self.f.pp,self.f.p,self.f.pp.parent/'resources.json',self.f.r,self.f.pp.parent/'batch.json',self.f.b,expected_files=before)
    def test_patch_interruption_recovers_complete_generation(self):
        q=self.patch();backup=self.root/'backup';real=rt.os.replace
        def fail(src,dst):
            if Path(dst).name=='batch.json':raise OSError('SYNTHETIC interruption')
            return real(src,dst)
        with mock.patch.object(rt.os,'replace',side_effect=fail):
            with self.assertRaises(OSError):cp.apply(w,self.f.pp,q,backup,True)
        self.f.read();self.assertEqual(self.f.b['segments'][0]['shots'][0]['space'],'Image1001站在门内，面向木门。')
        self.assertFalse((self.f.pp.parent/'.task-transaction.json').exists())
        cp.restore(w,self.f.pp,backup,True)
    def test_cross_project_patch_rejected(self):
        q=self.patch();patch=w.load(q);patch['project_id']='other-drama';w.write(q,patch)
        with self.assertRaisesRegex(ValueError,'WRONG_PROJECT'):cp.apply(w,self.f.pp,q)
    def test_new_contract_real_export_uses_nine_columns_and_shared_text(self):
        self.new();items={r['id']:r for r in self.f.r['items']}
        self.f.r['items'][1]['anchors']=[{'text':'木门','basis':'SYNTHETIC declared scene'}]
        views=iter([('门内左前侧','平视','Image1001面部清晰，纸页在画面下缘'),
                    ('纸页右上方','俯视','Image1001右手与纸上签名局部'),
                    ('人物右前侧门内','侧面平视','Image1001侧脸与指向纸页的手'),
                    ('人物正前方近处','平视','Image1001面部与下沿纸角')])
        for s in self.f.b['segments']:
            for sh in s['shots']:
                position,angle,composition=next(views)
                sh['environment']={'kind':'scene','resource_id':'r2','basis':'SYNTHETIC same adopted scene'}
                sh['photography'].update(camera_pos=position,camera_angle=angle,camera_height_m=1.5,
                  camera_distance_m=2.2,lens_mm=50,aperture=2.8,dof='中浅景深',composition=composition)
                sh['photography']['design_review']={'status':'reviewed','reviewer':'SYNTHETIC design reviewer',
                   'reason':'SYNTHETIC observed fixture facts only','subject_sha256':cc.design_subject(sh,items)}
        # Current triad review is explicit after new facts are fixed, never append-exempted.
        a,b=self.f.b['segments'];b['continuation']['handoff']['subject_sha256']=w.triad_subject(a['shots'][-1],b['shots'][0],b['shots'][1],self.f.p['sources']['observations'])
        self.f.save();self.assertEqual(w.check(self.f.pp,'draft')['errors'],[])
        out=self.root/'new-export';result=w.resume_build(self.f.pp,out)
        self.assertEqual(result['status'],'DRAFT_EXPORT_WRITTEN')
        self.assertEqual(w.verify_export(self.f.pp,out)['errors'],[])
        text=(out/'第01集/A段/提示词.txt').read_text(encoding='utf-8')
        self.assertIn('场景与站位：Scene2001｜',text);self.assertNotIn('\n站位：',text)
        self.assertIn('50mm、f/2.8',text);self.assertNotIn('【',text)
    def test_partial_or_offscreen_speaker_does_not_need_visible_micro_expression(self):
        self.new();sh=self.f.b['segments'][1]['shots'][0]
        sh['picture']='Image1001右手持纸。';sh['speech'][0]['performance']='平静，现场发声。'
        sh['visibility']={'partial_ids':['ines'],'offscreen_ids':[],'mouth_visible_ids':[]};self.f.save()
        def warned():return any(x['code']=='MICRO_EXPRESSION_MISSING' and x.get('where')=='EP01_B/shot01' for x in w.check(self.f.pp,'draft')['warnings'])
        self.assertFalse(warned())
        sh['visibility']={'partial_ids':[],'offscreen_ids':[],'mouth_visible_ids':['ines']};self.f.save()
        self.assertFalse(warned())


if __name__=='__main__':unittest.main()
