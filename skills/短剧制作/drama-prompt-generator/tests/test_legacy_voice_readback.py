"""SYNTHETIC legacy read compatibility; never current-design or media acceptance."""
import copy,hashlib,html,json,re,unittest
from test_voice_video import sample
import test_voice_video as vv
from workflow_contract import voice_samples,voice_sample_notice,legacy_voice_findings,LEGACY_VOICE_WARNINGS
import prompt_workflow as w
import fixed_export as fx

from workflow_contract import _voice_prompt as render_fixture_voice

def legacy_design(description):
    video=dict(image_code='Image1001',speech_type='dialogue',setting='中性灰背景，无其他人物。',shot='平视胸像，面部清楚。',
        movement='固定机位',position='Image1001站稳，朝向近处谈话对象。',picture='Image1001自然说完，镜末仍站稳。',performance='自然清楚，末句稍坚定。')
    alt=copy.deepcopy(video);alt.update(speech_type='vo',position='Image1001站稳，朝向前方。',picture='Image1001安静站稳，嘴唇闭合。',performance='平稳叙述，不做台词口型。')
    return dict(mode='sample_prompt',description=description,target_seconds=3.8,sample_lines=['Ya lo sé.','Puedes hablar.'],timing_status='estimated_unverified',
        sample_video=video,narration_sample=dict(target_seconds=2.8,sample_lines=['No fue fácil.','Pero sigo aquí.'],sample_video=alt))

class LegacyVoice(unittest.TestCase):
    def setUp(self):
        self.p,self.n,self.v,self.r,self.b=sample();self.v['design']=legacy_design(self.v['description'])
        self.r['items']=[dict(id='actor',code='Image1001',entity_id='a',kind='character',selection='adopted')]
    def findings(self):
        e=[];wa=[];w.validate_voices(self.r,self.b,self.n,'draft',lambda *x:e.append(x),lambda *x:wa.append(x),project=self.p)
        return {x[0] for x in e},{x[0] for x in wa}
    def prompts(self):return [render_fixture_voice(s,self.p,self.r,self.n) for _,_,s in voice_samples(self.v)]
    def test_independent_original_lines_totals_and_nine_columns(self):
        self.assertEqual(self.findings()[0],set());texts=self.prompts();self.assertEqual(len(texts),2)
        for text,seconds,line in zip(texts,('3.8秒','2.8秒'),('Ya lo sé.','No fue fácil.')):
            self.assertIn(seconds,text);self.assertIn(line,text);self.assertNotIn('历史视频预览',text)
            for h in ('衔接','转场','镜头','运镜','场景与站位','画面','音效','旁白','对白'):self.assertIn('\n'+h+'：',text)
        self.assertIn('VOICE_LEGACY_VIDEO_REDESIGN_REQUIRED',self.findings()[1])
    def test_mixed_main_audio_and_independent_video_is_legal(self):
        self.v['design'].pop('sample_video');self.assertEqual(self.findings()[0],set());texts=self.prompts()
        self.assertTrue(texts[0].startswith('旧版纯声音文字设计'));self.assertIn('旁白VO',texts[1]);self.assertIn('No fue fácil.',texts[1])
        notices=[voice_sample_notice(s) for _,_,s in voice_samples(self.v)]
        self.assertEqual(notices[0],'');self.assertIn('历史视频预览',notices[1])
    def test_os_label_is_preserved_in_main_and_independent_sample(self):
        self.v['design']['sample_video']['speech_type']='os';self.v['design']['narration_sample']['sample_video']['speech_type']='os'
        self.assertEqual(self.findings()[0],set())
        for text in self.prompts():self.assertIn('内心OS',text);self.assertNotIn('旁白VO',text);self.assertIn('不对口型',text)
    def test_historical_short_and_four_seconds_are_preview_not_canonical(self):
        for n in (2.8,4):
            self.v['design']['target_seconds']=n;self.assertEqual(self.findings()[0],set());text=self.prompts()[0]
            self.assertIn('全程同一镜头，不切镜',text);self.assertIn('如需新制作',voice_sample_notice(self.v));self.assertNotIn('分镜02',text)
    def test_empty_malformed_legacy_keys_never_fall_back_to_audio(self):
        for key in ('sample_video','narration_sample'):
            for bad in (None,{},[],False):
                with self.subTest(key=key,bad=bad):
                    self.setUp();self.v['design'][key]=bad;self.assertTrue(self.findings()[0])
                    with self.assertRaises(ValueError):self.prompts()
    def test_explicit_new_old_conflict_is_rejected(self):
        self.v['design']['video']=sample()[2]['design']['video'];self.assertIn('VOICE_SAMPLE_CONTRACT_CONFLICT',self.findings()[0])
        with self.assertRaisesRegex(ValueError,'VOICE_SAMPLE_CONTRACT_CONFLICT'):self.prompts()
    def test_each_sample_validates_its_own_target_and_lines(self):
        for nested in (False,True):
            for field,bad,error in [('target_seconds',False,'VOICE_DESIGN_TARGET_AROUND_4S'),('target_seconds',float('nan'),'VOICE_DESIGN_TARGET_AROUND_4S'),
                ('target_seconds',4.1,'VOICE_DESIGN_TARGET_AROUND_4S'),('sample_lines',None,'VOICE_DESIGN_TWO_OR_THREE_LINES'),('sample_lines',['One.'],'VOICE_DESIGN_TWO_OR_THREE_LINES'),
                ('sample_lines',['One.','Bad\nline.'],'VOICE_DEMO_SINGLE_LINE_REQUIRED')]:
                with self.subTest(nested=nested,field=field,bad=bad):
                    self.setUp();d=self.v['design']['narration_sample'] if nested else self.v['design'];d[field]=bad
                    self.assertIn(error,self.findings()[0])
    def test_old_inherited_lines_and_target_remain_legal(self):
        alt=self.v['design']['narration_sample'];alt.pop('sample_lines');alt.pop('target_seconds')
        self.assertEqual(self.findings()[0],set());self.assertIn('Ya lo sé.',self.prompts()[1]);self.assertIn('3.8秒',self.prompts()[1])
    def test_bad_mode_controls_and_wrong_owner_are_not_ignored(self):
        for nested in (False,True):
            for field,bad in [('speech_type','singing'),('picture','Bad\x01text'),('image_code','Image1002')]:
                with self.subTest(nested=nested,field=field):
                    self.setUp();d=self.v['design']['narration_sample'] if nested else self.v['design'];d['sample_video'][field]=bad
                    self.assertTrue(self.findings()[0])
        self.setUp();self.r['items'][0]['entity_id']='other';self.assertIn('VOICE_SAMPLE_VIDEO_WRONG_CHARACTER',self.findings()[0])
    def test_candidate_own_image_warns_without_adopting_or_requiring_audio(self):
        self.r['items'][0]['selection']='candidate';before=copy.deepcopy(self.r)
        e,wa=self.findings();self.assertEqual(e,set());self.assertIn('VOICE_LEGACY_REFERENCE_NOT_ADOPTED',wa);self.prompts();self.assertEqual(self.r,before)
    def test_pending_own_image_with_no_file_is_not_a_wrong_person(self):
        item=self.r['items'].pop();self.r['pending_images']=[dict(item,file=None)]
        self.assertEqual(self.findings()[0],set());self.assertEqual(len(self.prompts()),2)
        self.r['pending_images'][0]['entity_id']='other';self.assertIn('VOICE_SAMPLE_VIDEO_WRONG_CHARACTER',self.findings()[0])
        self.r['pending_images'][0].update(entity_id='a',file={'path':'invented.png'})
        self.assertIn('VOICE_SAMPLE_PENDING_IMAGES_INVALID',self.findings()[0])
    def test_only_real_series_narrator_vo_os_can_have_no_person_image(self):
        for mode in ('vo','os'):
            self.setUp();self.n['a']['role']='series_narrator'
            for d in (self.v['design'],self.v['design']['narration_sample']):d['sample_video'].update(image_code=None,speech_type=mode)
            self.r['items']=[];self.assertEqual(self.findings()[0],set());self.assertEqual(len(self.prompts()),2)
            self.n['a'].pop('role');self.assertIn('VOICE_SAMPLE_VIDEO_CHARACTER_REQUIRED',self.findings()[0])
    def test_single_person_legacy_fields_stay_forbidden_and_unused_are_ignored(self):
        self.b['appearances']['entities'][0]['segments']=['EP01_A'];self.assertIn('SINGLE_SEGMENT_VOICE_MUST_NOT_REQUEST_SAMPLE',self.findings()[0])
        self.b['segments'][0]['shots'][0]['speech']=[];self.assertEqual(self.findings()[0],set())
    def test_current_pure_audio_and_canonical_full_bytes_are_unchanged(self):
        p,n,v,r,b=sample();text=render_fixture_voice(v,p,r,n)
        self.assertEqual(hashlib.sha256(text.encode()).hexdigest(),'54a231cba4e81eeda761564c9e03a98981253a1db0d13d76c5743a7ae702f66c')
        self.assertEqual(voice_sample_notice(v),'')
        v['design'].pop('video');text=render_fixture_voice(v)
        self.assertTrue(text.startswith('旧版纯声音文字设计'));self.assertEqual(voice_sample_notice(v),'')

class LegacyExport(unittest.TestCase):
    def setUp(self):
        vv.VoiceVideoExport.setUp(self)
        self.route['design'] = legacy_design(self.route['description'])
        self.route['modes'] = ['dialogue', 'vo']
        self.f.save()

    def test_both_layouts_hide_archived_content_and_reference(self):
        self.route['design']['sample_lines'] = ['ARCHIVED UNIQUE LINE.', 'ARCHIVED SECOND LINE.']
        self.route['design']['sample_video']['image_code'] = 'Image9999'
        for fixed in (True, False):
            vv.VoiceVideoExport.select_export_contract(self, fixed)
            self.f.reviews()
            report = w.check(self.f.pp, 'delivery')
            self.assertEqual(report['errors'], [])
            self.assertIn('VOICE_SAMPLE_ARCHIVED_4S', {row['code'] for row in report['warnings']})
            files = w.compile_export(self.f.pp)
            key = '00_提示词.html' if fixed else '02_人物音色设计.html'
            self.assertIn('封存', files[key]['text'])
            for row in files.values():
                self.assertNotIn('ARCHIVED UNIQUE LINE', row.get('text', ''))
                self.assertNotIn('Image9999', row.get('text', ''))

    def test_adopted_audio_keeps_its_project_route(self):
        audio = next(row for row in self.f.r['items'] if row['kind'] == 'audio' and row.get('entity_id') == 'ines')
        self.route.update(state='available', resource_id=audio['id'], code=audio['code'])
        self.f.save()
        before = copy.deepcopy(self.route)
        self.f.reviews()
        self.assertEqual(w.check(self.f.pp, 'delivery')['errors'], [])
        w.compile_export(self.f.pp)
        self.assertEqual(self.route, before)

    def test_archived_design_does_not_supply_a_missing_audio(self):
        self.f.reviews()
        self.assertEqual(w.check(self.f.pp, 'delivery')['errors'], [])
        self.assertIn('PERSONAL_VOICE_REQUIRED_FOR_GENERATION',
                      {row['code'] for row in w.check(self.f.pp, 'pre_generate')['errors']})


if __name__=='__main__':unittest.main()
