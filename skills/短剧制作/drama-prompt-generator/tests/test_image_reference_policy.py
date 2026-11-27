"""Image-reference policy regressions; no real creative/media acceptance."""
import copy
import unittest
from pathlib import Path
from unittest.mock import patch
import test_fixed_export167 as support
from test_first_draft import inputs
import fixed_export as export
import first_draft as draft
import prompt_workflow as api
import text_contract
import workflow_contract as contract

class ImageDeliveryTests(unittest.TestCase):
    setUp=support.FixedExport167.setUp
    tearDown=support.FixedExport167.tearDown
    digest=staticmethod(support.FixedExport167.digest)
    render=staticmethod(support.FixedExport167.render)

    def add_missing(self):
        self.resources['pending_images'] = [dict(id='missing-person',kind='character',code='Image808',name='待补人物形象',file=None)]
        for seg in self.batch['segments']:
            seg['rows'].append(dict(code='Image808',kind='character',resource_id='missing-person',
                file=None,status='pending',reference_role='visible'))

    def test_missing_image_maps_as_normal_reference_and_only_footer_reports_gap(self):
        self.add_missing()
        body=export.compile_export(self.api,self.pp)['00_提示词.html']['text']
        start=body.index('<section id="missing-images"')
        self.assertGreater(start,body.rfind('</article>'))
        self.assertNotIn('待补（无文件）',body[:start])
        self.assertNotIn('素材待生成或待核',body[:start])
        self.assertIn('Image808 = Image808_待补人物形象.png（待补）',body[:start])
        self.assertEqual(body[start:].count('Image808 = '),1)
        self.assertIn('第03集 A段',body[start:])
        self.assertIn('第12集 A段',body[start:])
        parsed=export._HTML();parsed.feed(body)
        for seg in self.batch['segments']:
            self.assertEqual(parsed.pre['prompt-'+seg['id']],self.render(None,None,None,seg))

    def test_temporary_person_history_planned_tail_and_audio_are_not_missing_images(self):
        seg=self.batch['segments'][0]
        seg['rows'] += [dict(code='imageA',kind='character',resource_id=None,file=None,reference_role='visible'),
            dict(code='Image999',kind='character',resource_id='historical',file=None,reference_role='handoff'),
            dict(code='Audio909',kind='audio',resource_id=None,file=None,entity_id='person')]
        self.batch['segments'][1]['continuation'].update(use=True,status='planned',**{'from':'EP03_A'})
        body=export.compile_export(self.api,self.pp)['00_提示词.html']['text']
        footer=body[body.index('<section id="missing-images"'):]
        for code in ('imageA','Image999','Audio909','尾帧依赖'):
            self.assertNotIn(code,footer)
        self.assertIn('imageA = 文字描述（无独立文件）',body)

    def test_scene_and_prop_missing_references_are_reported_without_fake_links(self):
        seg=self.batch['segments'][0]
        self.resources['pending_images']=[dict(id='s',kind='scene',code='Scene808',name='客厅夜景',file=None),
            dict(id='p',kind='prop',code='Prop808',name='桌上信封',file=None)]
        seg['rows'] += [dict(code='Scene808',kind='scene',resource_id='s',file=None,reference_role='visible'),
            dict(code='Prop808',kind='prop',resource_id='p',file=None,reference_role='visible')]
        files=export.compile_export(self.api,self.pp)
        body=files['00_提示词.html']['text'];head,footer=body.split('<section id="missing-images"',1)
        for code, name in (('Scene808','客厅夜景'),('Prop808','桌上信封')):
            self.assertIn(code+' = '+code+'_'+name+'.png（待补）',head)
            self.assertIn(code,footer)
            self.assertNotIn('href="'+code,body)
        self.assertEqual(len(files),3)

    def test_preflight_checks_registered_visual_files_but_never_audio(self):
        rows={'items':[dict(id='present',code='Scene2001',kind='scene',file={'path':self.image.name}),
            dict(id='absent',code='Image1001',kind='character',file={'path':'absent.png'}),
            dict(id='no-file',code='Prop3001',kind='prop',file=None),
            dict(id='audio',code='Audio1001',kind='audio',file={'path':'DO_NOT_TOUCH.wav'})],
            'pending_images':[dict(id='pending',code='Image1002',kind='character',file=None)]}
        old=Path.is_file
        def is_file(path):
            if str(path).endswith('DO_NOT_TOUCH.wav'):raise AssertionError('Audio IO')
            return old(path)
        before=copy.deepcopy(rows)
        with patch.object(Path,'is_file',is_file):
            found={r['resource_id']:r for r in contract.image_inventory(rows,self.root)}
        self.assertEqual(set(found),{'present','absent','no-file','pending'})
        self.assertEqual(found['present']['file_state'],'present')
        for key in ('absent','no-file','pending'):self.assertEqual(found[key]['file_state'],'missing')
        self.assertEqual(rows,before)

    def test_preflight_preserves_designed_code_and_reports_io_error_without_guessing_missing(self):
        rows={'items':[dict(id='x',code=None,kind='character',file={'path':'unreadable.png'})],
              'code_design':{'bindings':[dict(resource_id='x',code='Image1234')]}}
        with patch.object(Path,'is_file',side_effect=PermissionError('synthetic unavailable')):
            row=contract.image_inventory(rows,self.root)[0]
        self.assertEqual(row['code'],'Image1234')
        self.assertEqual(row['file_state'],'unreadable')
        self.assertIsNone(rows['items'][0]['code'])

    def test_preflight_without_root_does_not_claim_registered_file_missing(self):
        rows={'items':[dict(id='x',code='Image1001',kind='character',file={'path':'unknown.png'})]}
        self.assertEqual(contract.image_inventory(rows)[0]['file_state'],'not_checked')

    def test_confirmed_pending_full_source_need_survives_partial_export_without_names_inference(self):
        self.resources['pending_images']=[dict(id='later',code='Image818',kind='character',name='后续访客',entity_id='later',file=None,basis='全源后场确有此访客')]
        body=export.compile_export(self.api,self.pp)['00_提示词.html']['text']
        head,footer=body.split('<section id="missing-images"',1)
        self.assertNotIn('Image818',head)
        self.assertEqual(footer.count('Image818 = '),1)
        self.assertIn('全源已登记需求；本批尚未引用',footer)
        self.assertNotIn('Otra persona',footer)

    def test_same_name_pending_preserves_basis_and_usage_without_exposing_internal_state_ids(self):
        self.resources['pending_images']=[dict(id='night',code='Scene818',kind='scene',name='客厅',state_id='internal-night-burned',file=None,basis='第5集火后客厅',usage=['第05集夜间']),
            dict(id='day',code='Scene819',kind='scene',name='客厅',state_id='internal-day-normal',file=None,basis='第1集完整客厅',usage=['第01集日间'])]
        body=export.compile_export(self.api,self.pp)['00_提示词.html']['text']
        footer=body.split('<section id="missing-images"',1)[1]
        for note in ('第5集火后客厅','第05集夜间','第1集完整客厅','第01集日间'):self.assertIn(note,footer)
        self.assertNotIn('internal-night-burned',footer)

    def test_existing_adopted_image_with_recorded_limit_is_not_silently_treated_as_unrestricted(self):
        self.resources['items']=[dict(id='r',code='Image707',kind='character',entity_id='person',name='当前人物',selection='adopted',current_use_limit='仅为历史照片，不可作当前本人')]
        files=export.compile_export(self.api,self.pp)
        head,footer=files['00_提示词.html']['text'].split('<section id="missing-images"',1)
        self.assertIn('Image707 = 已有图片，须核适用范围',footer)
        self.assertIn('仅为历史照片，不可作当前本人',footer)
        self.assertNotIn('待补（无文件）',footer)
        self.assertIn('Image707_SYNTHETIC &amp; %.png</a>',head)
        self.assertFalse(export.segment_record(self.api,self.pp,self.batch['segments'][0])['mapping'][0]['generation_ready'])

    def test_context_exposes_image_inventory_before_any_shots(self):
        p,r,b,n,plan=inputs()
        r['pending_images']=[dict(id='extra',kind='prop',code='Prop3999',entity_id='extra',file=None)]
        result=draft.context(p,r,b,n)
        found=result['intake']['image_inventory']
        self.assertTrue(any(row['resource_id']=='extra' and row['file_state']=='missing' for row in found))
        self.assertEqual(b.get('segments',[]),[])

class ImageProseTests(unittest.TestCase):
    def test_known_work_notes_rejected_in_authored_prose(self):
        for text in ('律师只认当前缺图身份','Image1001待补图片','素材待补，暂不可生成'):
            with self.subTest(text=text):self.assertTrue(text_contract.internal_work_text(text))

    def test_source_literal_is_preserved_but_later_work_note_is_rejected(self):
        self.assertFalse(text_contract.internal_work_text('屏幕显示“待补图片”'))
        self.assertTrue(text_contract.internal_work_text('屏幕显示“已收到”；人物图待补'))

    def test_legal_words_are_not_image_work_notes(self):
        for text in ('缺图案的衣料', '等待补偿', '人物等待补偿后离开'):
            with self.subTest(text=text):self.assertFalse(text_contract.internal_work_text(text))

    def test_direct_render_header_opening_and_sound_cannot_bypass_guard(self):
        p,r,b,n,plan=inputs()
        b=draft.compose(p,r,b,n,plan)
        p['_path']='D:/SYNTHETIC-task/project.json'
        p['sources']['names']={'path':'synthetic-names.json'}
        p['config']['fixed_opening']='当前项目画幅'
        for target in ('opening','sound'):
            current=copy.deepcopy(p);seg=copy.deepcopy(b['segments'][0])
            if target=='opening':current['config']['fixed_opening']='本镜图片待补'
            else:seg['sound']='本镜图片待补';b.pop('construction_contract',None)
            with self.subTest(target=target),patch.object(api,'load',return_value=n):
                with self.assertRaisesRegex(ValueError,'IMAGE_WORK_NOTE_IN_PROMPT'):
                    api.render_segment(current,r,b,seg)

    def test_voice_video_and_direct_render_reject_image_work_notes_in_authored_fields(self):
        from test_voice_video import sample, current_design
        import voice_video
        for field in ('environment','picture','performance','description'):
            for entry in ('public','direct'):
                p,n,route,r,b=sample();route['design']=current_design(route['design']);d=route['design'];variant=d['video']['variants'][0]
                if field=='environment':variant['environment']='本镜图片待补'
                elif field=='picture':variant['shots'][0]['picture']='本镜图片待补'
                elif field=='performance':variant['shots'][0]['speech'][0]['performance']='本镜图片待补'
                else:route['description']=d['description']='本镜图片待补'
                with self.subTest(field=field,entry=entry):
                    with self.assertRaisesRegex(ValueError,'IMAGE_WORK_NOTE_IN_PROMPT'):
                        (contract.voice_prompt if entry=='public' else voice_video.render)(route,p,r,n)

    def test_voice_sample_lines_keep_literal_words_and_legacy_description_rejects_work_notes(self):
        from test_voice_video import sample, current_design
        p,n,route,r,b=sample()
        route['design']=current_design(route['design'])
        route['design']['sample_lines'][0]='待补图片，等待补偿。'
        self.assertIn('“待补图片，等待补偿。”',contract.voice_prompt(route,p,r,n))
        for mode in ('description_only','sample_prompt'):
            item=dict(route,description='人物图待补',design=dict(mode=mode,description='人物图待补',sample_lines=['Hola.','Aquí.'],target_seconds=4))
            with self.subTest(mode=mode),self.assertRaisesRegex(ValueError,'IMAGE_WORK_NOTE_IN_PROMPT'):
                contract._voice_prompt(item,p,r,n)

    def test_legacy_layout_mapping_stays_compatible_while_fixed_layout_uses_image_reference(self):
        row=dict(code='Image818',kind='character',file=None,state='missing')
        self.assertIn('Image818 = 待补（无文件）',export._mapping([row]))
        self.assertIn('Image818 = 图片引用',export._mapping([row],image_references=True))

    def test_direct_visual_render_rejects_image_status_without_rewriting_it(self):
        seg={'id':'EP01_A','shots':[]}
        with self.assertRaisesRegex(ValueError,'IMAGE_WORK_NOTE_IN_PROMPT'):
            api.visual_text('人物图待补',{}, {'items':[]},seg,field='constraints')

if __name__=='__main__':unittest.main()
