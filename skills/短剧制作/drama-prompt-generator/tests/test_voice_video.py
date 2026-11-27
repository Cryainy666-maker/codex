"""Synthetic voice-video text contracts, never media or listening evidence."""
import copy
import html
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_workflow import w, png
from test_workflow167 import fixed_fixture
import fixed_export as fx


def sample():
    project = {'production_language': 'en', 'config': {'frame': '16:9', 'shot_min': 1.2,
        'shot_max': 3, 'language': 'English spoken text; Chinese comparison'}}
    names = {'a': {'name': 'Maya', 'name_en': 'Maya Hart'}}
    route = {'id': 'v', 'entity_id': 'a', 'code': 'Audio1001', 'resource_id': None,
        'state': 'pending', 'modes': ['dialogue', 'vo'], 'description': '清楚温和的成年女声，英语自然',
        'design': {'mode': 'sample_prompt', 'description': '清楚温和的成年女声，英语自然',
            'target_seconds': 4, 'sample_lines': ['Hello, Tom & Ana.', 'Come here.'],
            'timing_status': 'estimated_unverified', 'video': {'contract': 'voice-video/1',
                'visual_description': '成年女性，深色日常装', 'variants': []}}}
    shots = []
    for i in range(2):
        shots.append({'duration': 2, 'size': ['中景', '近景'][i], 'motion': ['fixed', 'dolly_in'][i],
            'angle_key': ['front', 'side'][i], 'transition': ['开篇', '切至侧面'][i],
            'photography': {'relation': ['opening', 'cut'][i], 'unit_id': 'u'+str(i),
                'viewpoint_key': ['front', 'side'][i], 'path_id': 'p'+str(i), 'subject_ids': ['a'],
                'body': ['fixed', 'dolly_in'][i], 'optics': 'none', 'time_mode': 'normal',
                'camera_pos': ['正前', '右侧'][i], 'camera_angle': '平视', 'camera_height_m': 1.5,
                'camera_distance_m': [3, 1.8][i], 'lens_mm': [50, 70][i], 'aperture': 2.8,
                'dof': '浅景深', 'composition': ['人物居中', '右侧面部清晰'][i]},
            'space': 'imageA站在窗边，面向窗内', 'picture': ['imageA自然抬眼', 'imageA轻轻点头'][i],
            'continuity': {'end_state': ['imageA已抬眼', 'imageA点头后面向窗内'][i]},
            'sfx': '无', 'speech': [{'line_index': i, 'performance': '自然清楚'}]})
    route['design']['video']['variants'] = [{'mode': 'dialogue', 'environment': '安静室内，窗边柔光', 'shots': shots}]
    resources = {'items': [], 'voice_routes': [route]}
    batch = {'appearances': {'coverage': 'full_adopted_script', 'entities': [{'entity_id': 'a',
        'segments': ['EP01_A', 'EP01_B']}]}, 'segments': [{'shots': [{'speech': [{'voice_id': 'v'}]}]}]}
    return project, names, route, resources, batch


def current_design(design):
    from voice_video import CONTRACT, TARGET_SECONDS
    design = copy.deepcopy(design)
    design['target_seconds'] = TARGET_SECONDS
    design['video']['contract'] = CONTRACT
    for variant in design['video']['variants']:
        shots = variant['shots']
        for shot in shots:
            shot['duration'] = 3
    return design


class VoiceVideo(unittest.TestCase):
    def setUp(self):
        self.p, self.names, self.route, self.resources, self.batch = sample()

    def codes(self):
        errors = []
        w.validate_voices(self.resources, self.batch, self.names, 'draft',
            lambda *e: errors.append(e), lambda *e: None, project=self.p)
        return {e[0] for e in errors}

    def prompt(self, variant=None):
        from workflow_contract import _voice_prompt
        return _voice_prompt(self.route, self.p, self.resources, self.names, variant=variant)

    def test_original_tts_is_not_a_video(self):
        # The pre-fix implementation silently ignores video instead of rendering it.
        text = self.prompt()
        self.assertIn('场景与站位：', text)

    def test_complete_video_and_current_project_fields(self):
        self.assertEqual(self.codes(), set())
        text = self.prompt()
        self.assertIn('16:9', text); self.assertIn('English', text)
        self.assertIn('Maya Hart voiceA', text); self.assertNotIn('Audio1001', text)
        self.assertIn('分镜02 2—4秒', text)
        headings = ['衔接', '转场', '镜头', '运镜', '场景与站位', '画面', '音效', '旁白', '对白']
        part = text.split('分镜01', 1)[1].split('分镜02', 1)[0]
        self.assertEqual([line.split('：')[0] for line in part.splitlines() if '：' in line], headings)
        self.assertEqual(text.count('“Hello, Tom & Ana.”'), 1)
        self.assertIn('衔接：imageA已抬眼', text)

    def test_current_sample_has_six_seconds_and_one_performer(self):
        from voice_video import CONTRACT
        from workflow_contract import voice_design_template
        template = voice_design_template(self.route, self.batch, self.names, video=True)
        self.assertEqual((template['video']['contract'], template['target_seconds']), (CONTRACT, 6))
        self.route['design'] = current_design(self.route['design'])
        design = self.route['design']
        design['sample_lines'] = ["You betrayed me!", 'Tell me why!']
        shots = design['video']['variants'][0]['shots']
        shots[0]['speech'][0]['performance'] = '愤怒控诉，咬紧字头'
        shots[1]['speech'][0]['performance'] = '急促追问，重读why'
        self.assertEqual(self.codes(), set())
        text = self.prompt()
        self.assertIn('全片仅此人出镜与发声', text)
        self.assertIn('分镜02 3—6秒', text)
        self.assertIn('急促追问，重读why', text)
        shots[1]['photography']['subject_ids'].append('b')
        self.assertIn('VOICE_VIDEO_PHOTOGRAPHIC_SUBJECT', self.codes())
        shots[1]['photography']['subject_ids'].pop()
        design['target_seconds'] = 4
        self.assertIn('VOICE_VIDEO_TARGET_5_TO_10S', self.codes())
        self.assertIn('VOICE_VIDEO_DURATION_TOTAL', self.codes())

    def test_boundaries_and_nonfinite_values(self):
        for value in (4.1, True, float('nan'), float('inf'), 0, -1):
            with self.subTest(value=value):
                self.route['design']['target_seconds'] = value
                self.assertIn('VOICE_VIDEO_TARGET_MAX_4S', self.codes())

    def test_archived_sample_has_no_public_prompt_or_preview(self):
        from voice_video import review_view
        with self.assertRaisesRegex(ValueError, 'VOICE_SAMPLE_ARCHIVED_4S'):
            w.voice_prompt(self.route, self.p, self.resources, self.names)
        view = review_view(self.route, self.p, self.resources, self.names)
        self.assertEqual(view['preview_error'], 'VOICE_SAMPLE_ARCHIVED_4S')
        self.assertEqual(view['variants'], [])
        self.assertIsNone(view['visual_reference'])

    def test_legal_single_shot_under_three_seconds(self):
        d = self.route['design']; d['target_seconds'] = 2.5
        shot = d['video']['variants'][0]['shots'][0]; shot['duration'] = 2.5
        shot['speech'].append({'line_index': 1, 'performance': '自然清楚'})
        d['video']['variants'][0]['shots'] = [shot]
        self.assertEqual(self.codes(), set())

    def test_four_second_single_shot_and_continuous_four_seconds_fail(self):
        shots = self.route['design']['video']['variants'][0]['shots']
        shots[0]['duration'] = 4; shots[0]['speech'] += shots[1]['speech']; shots.pop()
        self.assertIn('VOICE_VIDEO_SHOT_DURATION', self.codes())
        self.setUp(); shots = self.route['design']['video']['variants'][0]['shots']
        shots[1]['photography']['relation'] = 'continue'
        self.assertIn('VOICE_VIDEO_CAMERA_CHAIN_MAX_3S', self.codes())

    def test_fake_cut_cannot_reset_physical_camera(self):
        shots = self.route['design']['video']['variants'][0]['shots']
        for key in ('size', 'motion', 'angle_key'):
            shots[1][key] = shots[0][key]
        for key in ('body', 'optics', 'time_mode', 'camera_pos', 'camera_angle', 'camera_height_m',
                    'camera_distance_m', 'lens_mm', 'aperture', 'dof', 'composition'):
            shots[1]['photography'][key] = copy.deepcopy(shots[0]['photography'][key])
        self.assertIn('VOICE_VIDEO_FALSE_CUT', self.codes())

    def test_lines_must_be_complete_ordered_and_once(self):
        shots = self.route['design']['video']['variants'][0]['shots']
        for indexes in ((0, 0), (1, 0), (0, 9), (0, True)):
            for shot, index in zip(shots, indexes): shot['speech'][0]['line_index'] = index
            self.assertIn('VOICE_VIDEO_LINES_ONCE_IN_ORDER', self.codes())

    def test_pending_or_malformed_video_never_falls_back(self):
        for value in (None, {}, {'contract': 'voice-video/1', 'variants': []}):
            self.route['design']['video'] = value
            self.assertIn('VOICE_VIDEO_DESIGN_REQUIRED', self.codes())
            with self.assertRaises(ValueError): self.prompt()

    def test_legacy_design_still_works_and_is_labelled(self):
        self.route['design'].pop('video')
        self.assertEqual(self.codes(), set())
        self.assertIn('旧版纯声音文字设计', self.prompt())

    def test_vo_and_dialogue_are_individually_copyable(self):
        variants = self.route['design']['video']['variants']
        variants.append(copy.deepcopy(variants[0])); variants[1]['mode'] = 'vo'
        self.assertEqual(self.codes(), set())
        self.assertIn('仅imageA对台词口型', self.prompt(0))
        self.assertIn('对白：Maya Hart voiceA', self.prompt(0))
        self.route['modes'].append('os')
        self.route['design']['sample_lines'][0]='Hello, Maya Hart.'
        for mode in ('vo','os'):
            variants[1]['mode']=mode
            original=copy.deepcopy(self.route)
            vo = self.prompt(1)
            self.assertIn('不张嘴、不对口型', vo)
            self.assertIn('对白：无', vo); self.assertNotIn('仅imageA对台词口型', vo)
            lines=[line for line in vo.splitlines() if line.startswith('旁白：') and not line.endswith('：无')]
            self.assertEqual(len(lines),2)
            for line in lines:
                self.assertIn('voiceA（',line)
                self.assertNotIn('Maya Hart voiceA',line)
            self.assertIn('“Hello, Maya Hart.”',vo)
            self.assertEqual(self.route,original)

    def test_unknown_mixed_or_offscreen_mode(self):
        variant = self.route['design']['video']['variants'][0]
        variant['mode'] = ['dialogue', 'vo']
        self.assertIn('VOICE_VIDEO_MODE_INVALID', self.codes())
        variant['mode'] = 'offscreen'; self.route['modes'].append('offscreen')
        self.assertEqual(self.codes(), set())
        self.assertIn('口部在画外', self.prompt())
        self.assertNotIn('仅imageA对台词口型', self.prompt())

    def test_visual_reference_owner_and_mutual_exclusion(self):
        video = self.route['design']['video']
        self.resources['items'] = [{'id': 'foreign', 'kind': 'character', 'entity_id': 'b', 'code': 'Image1002'}]
        video['visual_resource_id'] = 'foreign'; video.pop('visual_description')
        self.assertIn('VOICE_VIDEO_VISUAL_IDENTITY', self.codes())
        self.resources['items'][0]['entity_id'] = 'a'
        self.assertEqual(self.codes(), set())
        text=self.prompt()
        self.assertIn('画面：Image1002自然抬眼',text)
        self.assertNotIn('imageA',text)
        video['visual_description'] = '第二个形象'
        self.assertIn('VOICE_VIDEO_VISUAL_REQUIRED', self.codes())

    def test_single_segment_remains_description_only(self):
        self.batch['appearances']['entities'][0]['segments'] = ['EP01_A']
        self.route.update(state='described', code=None, resource_id=None)
        self.route['design'] = {'mode': 'description_only', 'description': self.route['description'], 'video': {}}
        self.assertIn('SINGLE_SEGMENT_VOICE_MUST_NOT_REQUEST_SAMPLE', self.codes())
        with self.assertRaises(ValueError):self.prompt()
        self.route['design'].pop('video')
        self.assertEqual(self.codes(), set()); self.assertEqual(self.prompt(), self.route['description'])

    def test_visual_names_compile_but_spoken_names_stay_literal(self):
        shot=self.route['design']['video']['variants'][0]['shots'][0]
        shot['picture']='Maya Hart自然抬眼'
        self.route['design']['sample_lines'][0]='Hello, Maya Hart.'
        self.assertEqual(self.codes(),set())
        text=self.prompt();self.assertIn('画面：imageA自然抬眼',text)
        self.assertIn('“Hello, Maya Hart.”',text)
        self.names['b']={'name':'Tom'};shot['picture']='Tom抬眼'
        self.assertIn('VISUAL_NAME_WITHOUT_CURRENT_DEFINITION',self.codes())

    def test_contextless_new_video_is_explicitly_refused(self):
        self.route['design'] = current_design(self.route['design'])
        with self.assertRaisesRegex(ValueError, 'VOICE_VIDEO_PROJECT_CONTEXT_REQUIRED'):
            w.voice_prompt(self.route)

    def test_silent_shot_has_no_dialogue_lip_instruction(self):
        shots=self.route['design']['video']['variants'][0]['shots']
        shots[1]['speech']=shots[0]['speech']+shots[1]['speech'];shots[0]['speech']=[]
        self.assertEqual(self.codes(),set())
        silent=self.prompt().split('分镜01',1)[1].split('分镜02',1)[0]
        self.assertNotIn('对台词口型；其余',silent)
        self.assertIn('不做台词口型',silent)

    def test_photography_final_visual_fields_reject_unknown_person_at_check(self):
        self.names['j']={'name':'Jules'}
        photo=self.route['design']['video']['variants'][0]['shots'][0]['photography']
        for field in ('composition','camera_pos','camera_angle','dof','camera_note','direction'):
            prior=photo.get(field);photo[field]='Jules面部清晰'
            self.assertIn('VISUAL_NAME_WITHOUT_CURRENT_DEFINITION',self.codes())
            if prior is None:photo.pop(field)
            else:photo[field]=prior

    def test_static_fields_reject_actual_other_actor_keep_place_and_literal(self):
        self.names['n']={'name':'Narradora'}
        video=self.route['design']['video'];variant=video['variants'][0]
        for field in ('environment','visual_description'):
            owner=variant if field=='environment' else video
            prior=owner[field];owner[field]='Narradora站在墙前'
            self.assertIn('VOICE_VIDEO_STATIC_PERSON_ACTION',self.codes())
            owner[field]=prior
        variant['environment']="Doctor's office，柔和顶灯"
        self.assertEqual(self.codes(),set())
        self.assertIn("Doctor's office",self.prompt())
        variant['environment']='门牌写着“Narradora”'
        self.assertEqual(self.codes(),set())
        self.assertIn('门牌写着“Narradora”',self.prompt())
        self.names['d']={'name':'Doctor'};variant['environment']="Doctor's office，柔和顶灯"
        errors=[];warnings=[]
        w.validate_voices(self.resources,self.batch,self.names,'draft',lambda *x:errors.append(x),
            lambda *x:warnings.append(x),project=self.p)
        self.assertEqual(errors,[])
        self.assertIn('VOICE_VIDEO_STATIC_IDENTITY_NEEDS_REVIEW',{x[0] for x in warnings})
        self.assertIn("Doctor's office",self.prompt())

    def test_sample_opening_does_not_import_formal_speech_source_restriction(self):
        self.p['config']['fixed_opening']='真人实拍电影质感，9:16画幅；按本剧意大利场景设定呈现，有声内容严格使用本剧英文发声稿。'
        text=self.prompt()
        self.assertNotIn('严格使用本剧英文发声稿',text)
        self.assertIn('16:9',text)
        self.assertIn('本份采样短句',text)

    def test_own_named_clothing_is_appearance_in_visual_description(self):
        video=self.route['design']['video']
        for name in ('Maya Hart','Maya','imageA'):
            with self.subTest(name=name):
                video['visual_description']=name+'穿着深色上衣，短发成年女性'
                errors=[];warnings=[]
                w.validate_voices(self.resources,self.batch,self.names,'draft',lambda *x:errors.append(x),
                    lambda *x:warnings.append(x),project=self.p)
                self.assertEqual(errors,[])
                self.assertNotIn('VOICE_VIDEO_STATIC_IDENTITY_NEEDS_REVIEW',{x[0] for x in warnings})
                self.assertIn(video['visual_description'],self.prompt())
        self.names['a']={'name':'Inés'}
        video['visual_description']='Inés穿着深色上衣，短发成年女性'
        self.assertEqual(self.codes(),set())

    def test_named_clothing_exception_does_not_move_or_merge_people(self):
        video=self.route['design']['video'];self.names['j']={'name':'Jules'}
        video['visual_description']='Jules穿着深色上衣，短发成年女性'
        self.assertIn('VOICE_VIDEO_STATIC_PERSON_ACTION',self.codes())
        video['visual_description']='成年女性，深色上衣'
        video['variants'][0]['environment']='Maya Hart穿着深色上衣'
        self.assertIn('VOICE_VIDEO_STATIC_PERSON_ACTION',self.codes())
        video['variants'][0]['environment']='静态墙面，柔光'
        for description in ('Maya Hart站在窗前','Maya Hart穿着深色上衣，转身走出房间'):
            video['visual_description']=description
            self.assertIn('VOICE_VIDEO_STATIC_PERSON_ACTION',self.codes())
        self.names['same_spelling']={'name':'Maya Hart'}
        video['visual_description']='Maya Hart穿着深色上衣，短发成年女性'
        self.assertIn('VOICE_VIDEO_STATIC_PERSON_ACTION',self.codes())


class VoiceVideoExport(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='SYNTHETIC-voice-video-')
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.f=fixed_fixture(self.root/'task')
        self.f.raw[0].update(title_zh='合成测试集名',title_es='Título sintético')
        self.f.raw[0]['scenes'][0]['heading_zh']='合成大厅 夜 内'
        for i,beat in enumerate(self.f.raw[0]['scenes'][0]['beats']):beat['zh']='合成测试中文对照'+str(i)
        for person in self.f.names.values():person['zh']='合成中文称谓'
        w.write(self.f.script,self.f.raw);w.write(self.f.name_file,self.f.names)
        self.f.p['sources']['script']=w.ref(self.f.script,self.f.pp.parent)
        self.f.p['sources']['names']=w.ref(self.f.name_file,self.f.pp.parent)
        from synthetic_intake import rebind_changed
        rebind_changed(self.f.p, self.f.pp.parent)
        self.f.b['story_units']=w.normalize_script(self.f.raw,self.f.names)
        self.route=next(r for r in self.f.r['voice_routes'] if r['entity_id']=='ines')
        design=current_design(sample()[2]['design'])
        design['description']=self.route['description']; design['sample_lines']=['Hola, Tom & Ana.','Ven aquí.']
        for shot in design['video']['variants'][0]['shots']:shot['photography']['subject_ids']=['ines']
        self.route.update(design=design,state='pending',resource_id=None)
        self.f.save(); self.f.synthetic_auto_contracts=False

    def test_missing_audio_video_text_build_verify_and_same_html_copy(self):
        audio=next(r for r in self.f.r['items'] if r['kind']=='audio')
        w.resolve(audio['file'],self.f.rp.parent).unlink()
        self.f.reviews()
        self.assertEqual(w.check(self.f.pp,'delivery')['errors'],[])
        out=self.root/'out'; self.assertEqual(w.build(self.f.pp,out)['status'],'DRAFT_EXPORT_WRITTEN')
        self.assertEqual(w.verify_export(self.f.pp,out)['errors'],[])
        parsed=fx._HTML(); parsed.feed((out/'00_提示词.html').read_text(encoding='utf-8'))
        expected=w.voice_prompt(self.route,self.f.p,self.f.r,self.f.names,variant=0)
        self.assertIn('本次生成目标：Audio1005 = Inés；本人声音主样本，不朗读本行。\n'+expected,parsed.pre.values())
        self.assertEqual(list(out.rglob('*.wav')),[])
        self.assertIn('PERSONAL_VOICE_REQUIRED_FOR_GENERATION',{r['code'] for r in w.check(self.f.pp,'pre_generate')['errors']})

    def test_both_export_paths_offer_each_variant_with_identical_copy(self):
        variants=self.route['design']['video']['variants']; variants.append(copy.deepcopy(variants[0])); variants[1]['mode']='vo'
        self.route['modes'].append('vo'); self.f.save()
        for fixed in (True,False):
            self.f.p['workflow_contract_version']='1.6.7-a' if fixed else '1.6.5-a'; self.f.save()
            # Narration mouth instructions deliberately follow this project's contract.
            expected=[w.voice_prompt(self.route,self.f.p,self.f.r,self.f.names,variant=i) for i in range(2)]
            self.assertEqual('旁白：（VO 画外旁白；' in expected[1], fixed)
            self.assertEqual('voiceA（VO；' in expected[1], not fixed)
            files=w.compile_export(self.f.pp)
            body=files['00_提示词.html' if fixed else '02_人物音色设计.html']['text']
            parsed=fx._HTML(); parsed.feed(body)
            for i,text in enumerate(expected):
                copied=('本次生成目标：Audio1005 = Inés；本人声音主样本，不朗读本行。\n'+text
                        if fixed and i==0 else text)
                self.assertIn(copied,parsed.pre.values())
            if not fixed:
                rows=json.loads(files['02_人物音色设计.json']['text'])['voices']
                self.assertEqual([r['prompt'] for r in rows if r['entity_id']=='ines'],expected)
                for text in expected:self.assertIn(text,files['02_人物音色设计.txt']['text'])

    def test_new_video_strings_reach_existing_guards(self):
        video=self.route['design']['video']
        for text,error in [('D:/TEST_FIXTURE/private.json','INTERNAL_WORK_TEXT_IN_PROMPT'),
                           ('显示“D:/TEST_FIXTURE/private.json”','INTERNAL_WORK_TEXT_IN_PROMPT'),
                           ('音频已完成绑定','UNSUPPORTED_NATIVE_BINDING_CLAIM'),
                           ('背景音乐持续铺底','GENERATED_BGM_NOT_ALLOWED'),
                           ('显示“背景音乐持续铺底”','GENERATED_BGM_NOT_ALLOWED'),
                           ('Audio1005','VOICE_VIDEO_SELF_AUDIO_REFERENCE'),
                           ('自然\n动作','VOICE_VIDEO_SINGLE_LINE_REQUIRED')]:
            with self.subTest(text=text):
                video['variants'][0]['shots'][0]['picture']=text; self.f.save()
                self.assertIn(error,self.f.errors())

    def test_real_voice_template_has_empty_pending_video_legacy_helper_unchanged(self):
        out=self.root/'voice-pending.json'
        result=subprocess.run([sys.executable,'-B','-X','utf8',str(w.PACKAGE/'scripts'/'prompt_workflow.py'),
            'voice-template','--project',str(self.f.pp),'--out',str(out)],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        proposal=next(r for r in w.load(out)['voice_routes'] if r['entity_id']=='ines')
        self.assertEqual(proposal['design']['video']['variants'],[])
        self.assertEqual(proposal['design']['sample_lines'],[])
        self.assertNotIn('video',w.voice_design_template(self.route,self.f.b,self.f.names))

    def add_voice_only_image(self,same_basename=False):
        folder=self.f.sources/('voice-stage' if same_basename else '')
        folder.mkdir(exist_ok=True)
        source=folder/('file & 1 测试.png' if same_basename else 'voice sample & stage.png')
        source.write_bytes(png((45,66,89)))
        item=self.f.item('voice-only-image','character','ines','Image1999',source)
        raw=w.load(self.f.handoff);raw['resources']['items'].append(item);w.write(self.f.handoff,raw)
        self.f.r['items'],self.f.r['upstream']=w.receive_assets(self.f.handoff,self.f.pp.parent,self.f.pid)
        self.f.p['sources']['assets']=w.ref(self.f.handoff,self.f.pp.parent)
        self.route['design']['video'].update(visual_resource_id=item['id'])
        self.route['design']['video'].pop('visual_description')
        self.f.synthetic_auto_contracts=True;self.f.save();self.f.synthetic_auto_contracts=False
        return source

    def select_export_contract(self,fixed):
        self.f.p['workflow_contract_version']='1.6.7-a' if fixed else '1.6.5-a'
        self.f.b['story_units']=w.normalize_script(self.f.raw,self.f.names,fixed)
        self.f.synthetic_auto_contracts=True;self.f.save();self.f.synthetic_auto_contracts=False

    def test_voice_only_image_is_copied_mapped_and_verified_without_segment_pollution(self):
        source=self.add_voice_only_image();self.f.reviews()
        self.assertEqual(w.check(self.f.pp,'delivery')['errors'],[])
        out=self.root/'image-out';self.assertEqual(w.build(self.f.pp,out)['status'],'DRAFT_EXPORT_WRITTEN')
        self.assertEqual(w.verify_export(self.f.pp,out)['errors'],[])
        images=[p for p in out.rglob('*') if p.is_file() and p.name.startswith('Image1999_')]
        self.assertEqual(len(images),1)
        self.assertEqual(images[0].read_bytes(),source.read_bytes())
        body=(out/'00_提示词.html').read_text(encoding='utf-8')
        parsed=fx._HTML();parsed.feed(body)
        self.assertIn(images[0].name,html.unescape(body))
        self.assertTrue(any('Image1999_' in link for link in parsed.links))
        for seg in self.f.b['segments']:
            self.assertFalse(any(r.get('code')=='Image1999' for r in fx.segment_record(w,self.f.pp,seg)['mapping']))
        images[0].write_bytes(b'tampered')
        self.assertTrue(w.verify_export(self.f.pp,out)['errors'])

    def test_legacy_voice_only_image_copy_link_json_txt_and_verify(self):
        self.add_voice_only_image();self.select_export_contract(False);self.f.reviews()
        self.assertEqual(w.check(self.f.pp,'delivery')['errors'],[])
        out=self.root/'legacy-image-out'
        self.assertEqual(w.build(self.f.pp,out)['status'],'DRAFT_EXPORT_WRITTEN')
        self.assertEqual(w.verify_export(self.f.pp,out)['errors'],[])
        body=(out/'02_人物音色设计.html').read_text(encoding='utf-8')
        parsed=fx._HTML();parsed.feed(body)
        self.assertTrue(any('Image1999_' in link for link in parsed.links))
        data=json.loads((out/'02_人物音色设计.json').read_text(encoding='utf-8'))
        row=next(r for r in data['voices'] if r['entity_id']=='ines')
        self.assertTrue(row['image_mapping'])
        for mapping in row['image_mapping']:
            self.assertTrue((out/mapping['file']).is_file())
            self.assertIn('Image1999 = '+Path(mapping['file']).name,(out/'02_人物音色设计.txt').read_text(encoding='utf-8'))

    def test_missing_voice_only_image_is_pending_without_fake_file_in_both_exports(self):
        source=self.add_voice_only_image();source.unlink()
        for fixed in (True,False):
            self.select_export_contract(fixed);self.f.reviews()
            self.assertEqual(w.check(self.f.pp,'delivery')['errors'],[])
            out=self.root/('missing-fixed' if fixed else 'missing-legacy')
            self.assertEqual(w.build(self.f.pp,out)['status'],'DRAFT_EXPORT_WRITTEN')
            self.assertEqual(w.verify_export(self.f.pp,out)['errors'],[])
            self.assertFalse(any(p.is_file() and p.name.startswith('Image1999_') for p in out.rglob('*')))
            body=(out/('00_提示词.html' if fixed else '02_人物音色设计.html')).read_text(encoding='utf-8')
            self.assertIn('Image1999 = Image1999_voice sample &amp; stage.png（待补）' if fixed else 'Image1999 = 待补（无文件）',body)

    def test_existing_drama_image_is_reused_without_extra_copy(self):
        video=self.route['design']['video'];video.pop('visual_description');video['visual_resource_id']='r1'
        self.f.save()
        files=w.compile_export(self.f.pp)
        self.assertEqual(len([name for name in files if '/图片/' in name and name.split('/')[-1].startswith('Image1001_')]),1)

    def test_sample_and_drama_equal_basenames_remain_distinct_actual_files(self):
        source=self.add_voice_only_image(same_basename=True)
        files=w.compile_export(self.f.pp)
        ordinary=next(value for name,value in files.items() if name.split('/')[-1]=='Image1001_'+source.name)
        sample_file=next(value for name,value in files.items() if name.split('/')[-1]=='Image1999_'+source.name)
        self.assertNotEqual(w.digest(ordinary['source']),w.digest(sample_file['source']))
        self.assertEqual(sample_file['source'].read_bytes(),source.read_bytes())



class ReusedDialogueVoice(unittest.TestCase):
    def test_adopted_voice_reference_does_not_need_a_video_design(self):
        import workflow_contract as contract
        project = {'config': {'speech_output': 'dialogue-only/1'}}
        route = {'id': 'voice-a', 'entity_id': 'alice', 'state': 'available', 'code': 'Audio1001',
                 'resource_id': 'sample', 'description': '低声美式英语', 'modes': ['dialogue']}
        resources = {'voice_routes': [route], 'items': [
            {'id': 'sample', 'entity_id': 'alice', 'code': 'Audio1001', 'kind': 'audio'}]}
        self.assertEqual(contract.voice_routes_template(resources, {}, {}, project=project)['voice_routes'], [route])
        self.assertEqual(contract.voice_samples(route, project), [])
        from unittest.mock import patch
        with patch.object(contract, 'generation_voice_ids', return_value=['voice-a']):
            findings = []
            fail = lambda *error: findings.append(error[0])
            contract.validate_voices(resources, {}, {}, 'pre_generate', fail, fail, project=project)
            self.assertEqual(findings, [])
            resources['items'][0]['entity_id'] = 'someone-else'
            contract.validate_voices(resources, {}, {}, 'pre_generate', fail, fail, project=project)
            self.assertEqual(findings, ['AUDIO_ROUTE_WRONG_RESOURCE'])
            findings.clear()
            route.update(state='pending', resource_id=None)
            contract.validate_voices(resources, {}, {}, 'pre_generate', fail, fail, project=project)
            self.assertEqual(findings, ['VOICE_DESIGN_REQUIRED'])

if __name__ == '__main__':
    unittest.main()
