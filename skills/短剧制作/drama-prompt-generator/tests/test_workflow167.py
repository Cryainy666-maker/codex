"""Synthetic integration and failure controls; no real media acceptance."""
import copy,tempfile,unittest
from pathlib import Path
from unittest import mock
from test_workflow import Fixture,w
import column_contract as cc
import fixed_export as fx
import batch_runtime as rt


def fixed_fixture(root, project_id=None):
    f=Fixture(root, project_id=project_id)
    f.synthetic_auto_production=False
    f.p['workflow_contract_version']='1.6.7-a'
    # Four explicit synthetic views; changing only motion is not a new framing.
    views=iter([
        ('门内正前方','平视',2.0,50,['Image1001上身、右手纸张与门同框']),
        ('纸张右上方','俯视',0.9,85,['Image1001右手与纸上签名局部']),
        ('人物右前侧门内','侧面平视',1.6,65,['Image1001侧脸与指向纸张的手']),
        ('人物正前方近处','平视',1.1,85,['Image1001面部近景，纸角留在下沿'])])
    for seg in f.b['segments']:
        for sh in seg['shots']:
            position,angle,distance,lens,composition=next(views)
            sh['environment']={'kind':'scene','resource_id':'r2','basis':'SYNTHETIC explicitly adopted location'}
            sh['photography'].update(camera_pos=position,camera_angle=angle,camera_height_m=1.5,
                camera_distance_m=distance,lens_mm=lens,aperture=2.8,dof='中浅景深',composition=composition)
            sh['photography']['design_review']={'status':'reviewed','reviewer':'SYNTHETIC test author',
                'reason':'SYNTHETIC program contract only, no actual image review',
                'subject_sha256':cc.design_subject(sh,{r['id']:r for r in f.r['items']})}
    a,b=f.b['segments']
    b['continuation']['handoff']['subject_sha256']=w.triad_subject(a['shots'][-1],b['shots'][0],b['shots'][1],f.p['sources']['observations'])
    f.save()
    return f


class Workflow167Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='workflow167-');self.root=Path(self.tmp.name)
        self.f=fixed_fixture(self.root/'fixture');self.out=self.root/'outputs'/'剧本_v01'
    def tearDown(self):self.tmp.cleanup()
    def test_default_new_task_and_legacy_fixture_are_distinct(self):
        self.assertEqual(w.VERSION,'1.6.7-a')
        self.assertTrue(fx.enabled(self.f.p));self.assertFalse(fx.enabled({'workflow_contract_version':'1.6.6-a'}))
    def test_real_fixture_build_verify_external_manifest(self):
        self.assertEqual(self.f.errors(),set())
        result=w.build(self.f.pp,self.out);self.assertEqual(result['status'],'DRAFT_EXPORT_WRITTEN',result)
        self.assertEqual(w.verify_export(self.f.pp,self.out)['errors'],[])
        self.assertFalse((self.out/'manifest.json').exists())
        self.assertTrue((rt.export_work_root(self.f.pp,self.out)/'manifest.json').is_file())
        self.assertEqual(list(self.out.rglob('*.html')),[self.out/'00_提示词.html'])
    def test_mixed_narration_keeps_each_source_type_and_order(self):
        f = self.f
        f.p['_path'] = str(f.pp)
        seg = f.b['segments'][0]
        shot = seg['shots'][0]
        vo = shot['speech'][0]
        source = next(unit for unit in f.b['story_units'] if unit['id'] == vo['unit_id'])
        inner = dict(source, id='inner-test', type='os', text='Ya lo sé.')
        f.b['story_units'].append(inner)
        route = next(route for route in f.r['voice_routes'] if route['id'] == vo['voice_id'])
        route['modes'].append('os')
        os_voice = dict(vo, unit_id=inner['id'], start=0, end=len(inner['text']))
        for pieces, labels in (((vo, os_voice), ('VO；', '内心OS；')),
                               ((os_voice, vo), ('内心OS；', 'VO；'))):
            with self.subTest(labels=labels):
                shot['speech'] = [dict(piece, window_start=index, window_end=index + 1)
                                  for index, piece in enumerate(pieces)]
                body = w.render_segment(f.p, f.r, f.b, seg)
                line = next(line for line in body.splitlines() if line.startswith('旁白：'))
                self.assertTrue(line.startswith('旁白：（VO 画外旁白／内心OS；画内人物'))
                self.assertEqual(line.count('不按本镜旁白或内心声对口型'), 1)
                self.assertLess(line.index('（' + labels[0]), line.index('（' + labels[1]))
                self.assertIn('“Ya lo sé.”', line)

    def test_manifest_rehash_cannot_hide_prompt_tamper(self):
        w.build(self.f.pp,self.out)
        q=self.out/'00_提示词.html';q.write_text(q.read_text(encoding='utf-8').replace('La puerta','La mentira'),encoding='utf-8')
        m=rt.export_work_root(self.f.pp,self.out)/'manifest.json';record=w.load(m)
        record['files']=[w.ref(w.resolve(r,self.out),self.out) for r in record['files']];w.write(m,record)
        codes={x['code'] for x in w.verify_export(self.f.pp,self.out)['errors']}
        self.assertIn('HTML_COPY_BODY_MISMATCH',codes)
    def test_new_html_baseline_is_read_without_old_txt(self):
        w.build(self.f.pp,self.out);result=w.render_diff(self.f.pp,self.out)
        self.assertEqual(result['classification'],'identical');self.assertEqual(result['missing_baseline'],[])
    def test_segment_records_do_not_hash_whole_html(self):
        w.build(self.f.pp,self.out);state=self.root/'state.json'
        # Recording gates are exercised elsewhere; here isolate per-segment artifact tracking.
        real=w.check
        with mock.patch.object(w,'check',side_effect=lambda p,stage='draft',*a,**k: {'errors':[]} if stage=='delivery' else real(p,stage,*a,**k)):
            result=w.record_delivery(self.f.pp,state,self.out)
        self.assertEqual(result['status'],'TEXT_DELIVERY_RECORDED_NOT_MEDIA',result)
        self.assertEqual(w.batch_status(self.f.pp,state)['package_status'],'current')
        q=self.out/'00_提示词.html';text=q.read_text(encoding='utf-8')
        begin=text.index('<article id="segment-EP01_B">');text=text[:begin]+text[begin:].replace('本段代号对应','SYNTHETIC tampered',1)
        q.write_text(text,encoding='utf-8')
        status=w.batch_status(self.f.pp,state);rows={x['segment_id']:x['status'] for x in status['segments']}
        self.assertEqual(rows,{'EP01_A':'current','EP01_B':'stale'})
        self.assertEqual(status['package_status'],'stale')
    def test_empty_legacy_outputs_are_not_current(self):
        self.f.p['workflow_contract_version']='1.6.5-a';self.f.save()
        state=self.root/'empty.json';w.write(state,{'project_id':self.f.pid,'records':{'EP01_A':{'fingerprint':w.snapshot(self.f.pp,'EP01_A'),'outputs':[]}}})
        self.assertEqual(w.batch_status(self.f.pp,state)['segments'][0]['status'],'stale')
    def test_equal_duration_warning_has_actual_shot_keys(self):
        findings=[];shots=[{'duration':3} for _ in range(4)]+[{'duration':2}]
        w.equal_duration_runs(shots,'EP09_C',lambda *args:findings.append(args))
        self.assertEqual(len(findings),1);self.assertIn('EP09_C/shot04',findings[0][2])
        findings.clear();w.equal_duration_runs([{'duration':3},{'duration':2},{'duration':3}],'EP09_C',lambda *a:findings.append(a));self.assertEqual(findings,[])
    def test_duration_only_edit_does_not_clear_quality_failure(self):
        old=w.review_ledger(self.f.pp)
        row=old['quality']['segments'][0]
        row['checks']['shot_purpose']='fail'
        row['observation']='SYNTHETIC repeated paper reaction requires actual action rewrite'
        self.f.b['segments'][0]['shots'][1]['duration']=2.8;self.f.save()
        revised=w.review_ledger(self.f.pp,old)
        self.assertNotEqual(revised['quality']['segments'][0]['checks']['shot_purpose'],'pass')
        self.assertEqual(revised['status'],'pending')
    def test_unverified_adopted_tail_never_claims_adoption_in_body(self):
        seg=self.f.b['segments'][1]
        seg['continuation'].update(use=True,status='adopted',**{'from':'EP01_A'})
        self.f.p['_path']=str(self.f.pp)
        text=w.render_segment(self.f.p,self.f.r,self.f.b,seg)
        self.assertNotIn('已采纳视频末帧',text)
        self.assertIn('当前仅为文字计划',text)

    def test_wave_header_without_complete_payload_cannot_pass_generation(self):
        item=next(x for x in self.f.r['items'] if x['kind']=='audio')
        file=self.f.rp.parent/item['file']['path']
        self.f.wav(file,2.0);complete=file.read_bytes()
        for length in (44,45,len(complete)-1):
            with self.subTest(bytes=length):
                file.write_bytes(complete[:length]);item['file']=w.ref(file,self.f.rp.parent);self.f.save()
                text=w.check(self.f.pp,'delivery')
                self.assertNotIn('AUDIO_FILE_INVALID',{x['code'] for x in text['errors']})
                self.assertNotIn('AUDIO_FILE_INVALID',{x['code'] for x in text['warnings']})
                self.assertIn('AUDIO_FILE_INVALID',self.f.errors('pre_generate'))
        self.f.wav(file,0);item['file']=w.ref(file,self.f.rp.parent);self.f.save()
        self.assertIn('AUDIO_FILE_INVALID',self.f.errors('pre_generate'))

    def test_audio_text_warns_generation_blocks_strict_four_seconds(self):
        item=next(x for x in self.f.r['items'] if x['kind']=='audio')
        file=self.f.rp.parent/item['file']['path']
        for seconds,blocked in ((4.0,False),(4.000001,True),(4.080,True),(4.104,True)):
            with self.subTest(seconds=seconds):
                self.f.wav(file,seconds);item['file']=w.ref(file,self.f.rp.parent);self.f.save()
                draft=w.check(self.f.pp,'delivery');codes={x['code'] for x in draft['errors']}
                self.assertNotIn('AUDIO_SAMPLE_OVER_4S_OR_EMPTY',codes)
                generated={x['code'] for x in w.check(self.f.pp,'pre_generate')['errors']}
                # WAV frame granularity may round 4.000001 to precisely 4.0; non-WAV metadata below covers exact boundary.
                if seconds!=4.000001:self.assertEqual('AUDIO_SAMPLE_OVER_4S_OR_EMPTY' in generated,blocked)
        file=self.f.sources/'sample.mp3';file.write_bytes(b'SYNTHETIC mp3 payload')
        item['file']=w.ref(file,self.f.rp.parent);item['duration_seconds']=4.000001;self.f.save()
        self.assertIn('AUDIO_SAMPLE_OVER_4S_OR_EMPTY',self.f.errors('pre_generate'))
        self.assertNotIn('AUDIO_SAMPLE_OVER_4S_OR_EMPTY',self.f.errors('delivery'))

if __name__=='__main__':unittest.main()
