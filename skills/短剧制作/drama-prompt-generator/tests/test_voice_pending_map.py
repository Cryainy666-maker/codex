"""SYNTHETIC shared pending sample map; no media/source/content acceptance."""
import copy,json,subprocess,sys,unittest
from pathlib import Path
import test_voice_video as vv
import workflow_contract as wc
import fixed_export as fx
import prompt_workflow as w

class VoicePendingMap(unittest.TestCase):
    def setUp(self):
        self.p,self.n,self.v,self.r,self.b=vv.sample()
        self.v['design']=vv.current_design(self.v['design'])
        video=self.v['design']['video'];video.pop('visual_description');video['visual_resource_id']='actor'
        self.r['pending_images']=[dict(id='actor',entity_id='a',kind='character',code='Image7777',name='本人音色样本形象',file=None,selection='adopted')]
    def errors(self):
        e=[];w.validate_voices(self.r,self.b,self.n,'draft',lambda *x:e.append(x),lambda *x:None,project=self.p);return {x[0] for x in e}
    def test_legal_pending_preserves_code_readonly_and_missing_media_facts(self):
        before=copy.deepcopy(self.r);self.assertEqual(self.errors(),set())
        self.assertIn('Image7777',w.voice_prompt(self.v,self.p,self.r,self.n))
        item=wc.voice_sample_items(self.r)['actor'];self.assertIsNone(item['file']);self.assertEqual(item['selection'],'pending')
        rows=fx._voice_image_rows(w,Path('resources.json'),self.r,self.b['segments']);self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['state'],'missing');self.assertFalse(rows[0]['generation_ready'])
        for k in ('file','source','sha256'):self.assertIsNone(rows[0][k])
        self.assertEqual(before,self.r)
        self.r['items']=[self.r['pending_images'].pop()];self.r['items'][0]['selection']='candidate';self.assertEqual(self.errors(),set())
    def test_wrong_unknown_collision_invalid_code_and_fake_file_refuse_all_readers(self):
        def edit(kind):
            if kind=='owner':self.r['pending_images'][0]['entity_id']='other'
            if kind=='unknown':self.v['design']['video']['visual_resource_id']='unknown'
            if kind=='same_id_item':self.r['items']=[dict(self.r['pending_images'][0],code='Image7778')]
            if kind=='same_code_item':self.r['items']=[dict(self.r['pending_images'][0],id='other-id')]
            if kind=='same_id_pending':self.r['pending_images'].append(dict(self.r['pending_images'][0],code='Image7778'))
            if kind=='same_code_pending':self.r['pending_images'].append(dict(self.r['pending_images'][0],id='other-id'))
            if kind=='invalid_code':self.r['pending_images'][0]['code']='not-an-image'
            if kind=='fake_file':self.r['pending_images'][0]['file']={'path':'invented.png'}
            if kind=='bad_list':self.r['pending_images']=None
        for kind in ('owner','unknown','same_id_item','same_code_item','same_id_pending','same_code_pending','invalid_code','fake_file','bad_list'):
            with self.subTest(kind=kind):
                self.setUp();edit(kind);self.assertTrue(self.errors())
                with self.assertRaises(ValueError):w.voice_prompt(self.v,self.p,self.r,self.n)
                with self.assertRaises(ValueError):fx._voice_image_rows(w,Path('resources.json'),self.r,self.b['segments'])

class PendingExport(unittest.TestCase):
    def test_actual_cli_both_layout_build_copy_verify_and_wrong_owner_zero_partial(self):
        vv.VoiceVideoExport.setUp(self)
        self.f.r['pending_images']=[dict(id='voice-pending',entity_id='ines',kind='character',code='Image1999',name='伊内斯音色形象',file=None,selection='adopted')]
        video=self.route['design']['video'];video.pop('visual_description');video['visual_resource_id']='voice-pending'
        for fixed in (True,False):
            vv.VoiceVideoExport.select_export_contract(self,fixed);self.f.reviews();self.assertEqual(w.check(self.f.pp,'delivery')['errors'],[])
            report=self.root/('check-'+str(fixed)+'.json')
            p=subprocess.run([sys.executable,'-B','-X','utf8',str(w.PACKAGE/'scripts/prompt_workflow.py'),'check','--project',str(self.f.pp),'--stage','draft','--report',str(report)],capture_output=True,text=True,encoding='utf-8')
            self.assertEqual(p.returncode,0,p.stdout+p.stderr)
            out=self.root/('pending-'+str(fixed));w.build(self.f.pp,out);self.assertEqual(w.verify_export(self.f.pp,out)['errors'],[])
            text=(out/('00_提示词.html' if fixed else '02_人物音色设计.html')).read_text('utf-8')
            self.assertIn('Image1999 = Image1999_伊内斯音色形象.png（待补）' if fixed else 'Image1999 = 待补（无文件）',text);self.assertIn('分镜02',text);self.assertFalse(list(out.rglob('Image1999_*')))
            parsed=fx._HTML();parsed.feed(text);self.assertIn(('本次生成目标：Audio1005 = Inés；本人声音主样本，不朗读本行。\n' if fixed else '')+w.voice_prompt(self.route,self.f.p,self.f.r,self.f.names,variant=0),parsed.pre.values())
            for seg in self.f.b['segments']:self.assertNotIn('voice-pending',w.segment_resource_ids(seg))
            for episode in ('01','02'):
                projected=copy.deepcopy(next(s for s in self.f.b['segments'] if any(sp['voice_id']==self.route['id'] for sh in s['shots'] for sp in sh.get('speech',[]))));projected['episode']=episode
                rows=fx._voice_image_rows(w,self.f.rp,self.f.r,[projected]);self.assertEqual(rows[0]['state'],'missing');self.assertFalse(rows[0]['generation_ready'])
        self.f.r['pending_images'][0]['entity_id']='wrong-owner';self.f.save();out=self.root/'wrong-owner-output'
        p=subprocess.run([sys.executable,'-B','-X','utf8',str(w.PACKAGE/'scripts/prompt_workflow.py'),'build','--project',str(self.f.pp),'--out',str(out)],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(p.returncode,1,p.stdout+p.stderr);self.assertIn('VOICE_VIDEO_VISUAL_IDENTITY',p.stdout);self.assertFalse(out.exists())

if __name__=='__main__':unittest.main()
