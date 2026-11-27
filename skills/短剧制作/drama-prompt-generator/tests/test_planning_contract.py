"""SYNTHETIC inputs only: adversarial planning/false-positive/false-pass regressions."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from test_workflow import Fixture, png, w

from workflow_contract import _voice_prompt as render_fixture_voice

class PlanningTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='prompt-120-')
        self.root=Path(self.tmp.name);self.f=Fixture(self.root/'fixture')
        self.f.synthetic_auto_contracts=False
    def tearDown(self):self.tmp.cleanup()
    def codes(self,stage='draft'):
        self.f.save();return self.f.errors(stage)
    def replan(self):
        f=self.f
        f.r['code_design']=w.code_template(f.p,f.r,f.pp.parent)
        f.r['code_design'].update(status='reviewed',reviewer='SYNTHETIC test',basis='Synthetic explicit file-to-entity oracle')
        f.b['appearances']=w.appearance_template(f.p,f.b)
        f.b['appearances'].update(status='reviewed',reviewer='SYNTHETIC test',basis='Synthetic complete source appearance oracle',coverage='full_adopted_script')
        for row in f.b['appearances']['entities']:row['basis']='Synthetic explicit segment occurrence'
        f.save()
    def source_items(self):
        f=self.f
        w.write(f.handoff,{'protocol':'prompt-assets/1','items':w.rebase_refs(f.r['items'],f.pp.parent,f.sources)})
        f.p['sources']['assets']=w.ref(f.handoff,f.pp.parent)
        f.r['items'],f.r['upstream']=w.receive_assets(f.handoff,f.pp.parent,f.pid)
        self.replan()
    def add_guard(self):
        f=self.f;f.names['guard']={'name':'Guardia','voice':'中低音，短促清楚','direct_description':'imageA 深灰制服短发青年'}
        w.write(f.name_file,f.names);f.p['sources']['names']=w.ref(f.name_file,f.pp.parent)
        f.raw[0]['scenes'][0]['beats'].append({'type':'dialogue','speaker':'guard','es':'Alto. Ven.'})
        w.write(f.script,f.raw);f.p['sources']['script']=w.ref(f.script,f.pp.parent)
        f.b['story_units']=w.normalize_script(f.raw,f.names)
        route={'id':'voice_guard','entity_id':'guard','state':'described','code':None,'resource_id':None,'modes':['dialogue'],'description':'中低音，短促清楚','design':{'mode':'description_only','description':'中低音，短促清楚'}}
        f.r['voice_routes'].append(route)
        sh=f.b['segments'][1]['shots'][-1];sh['visible_ids'].append('guard')
        u=f.b['story_units'][-1]
        sh['speech']=[{'unit_id':u['id'],'start':0,'end':len(u['text']),'window_start':0,'window_end':2,'voice_id':route['id'],'performance':'短促清楚'}]
        sh['picture']+='；Guardia站在门旁，抬眼看向室内'
        self.replan();return route
    def export(self,name='export'):
        self.f.save();out=self.root/name
        report=w.build(self.f.pp,out)
        self.assertEqual(report['status'],'DRAFT_EXPORT_WRITTEN',report)
        self.assertEqual(w.verify_export(self.f.pp,out)['errors'],[])
        return out
    def test_baseline_new_contract_and_readable_voice_design(self):
        self.current_voice()['sample_lines'] = ['Hola.', 'Escucha.']
        self.assertEqual(self.codes(),set());out=self.export()
        voices=w.load(out/'02_人物音色设计.json')
        self.assertFalse(voices['media_verified'])
        self.assertEqual(voices['voices'][0]['design']['sample_lines'],['Hola.','Escucha.'])
        self.assertIn('3—6秒',(out/'02_人物音色设计.txt').read_text(encoding='utf-8'))
    def test_init_does_not_allocate_audio_before_segment_classification(self):
        f=self.f;out=self.root/'fresh_intake'
        w.init_task(out,f.pid,f.script,f.name_file,f.handoff,f.evidence,code_scheme='legacy/1', language='es', speech_output=w.GENERATED_SPEECH)
        resources=w.load(out/'resources.json')
        narrator=next(r for r in resources['voice_routes'] if r['entity_id']=='narrator')
        self.assertEqual(narrator['state'],'unclassified');self.assertIsNone(narrator['code'])
        self.assertEqual(resources['code_design']['status'],'pending')
        adopted=next(r for r in resources['voice_routes'] if r['entity_id']=='ines')
        self.assertEqual(adopted['code'],'Audio1005')
    def test_voice_proposal_allocates_only_after_real_mapping_and_ledger(self):
        self.f.r['voice_routes'][0].update(state='unclassified',code=None,resource_id=None)
        proposed=w.voice_routes_template(self.f.r,self.f.b,self.f.names)
        narrator=proposed['voice_routes'][0]
        self.assertEqual(proposed['status'],'pending');self.assertEqual(narrator['state'],'pending')
        self.assertEqual(narrator['code'],'Audio1001');self.assertEqual(narrator['design']['sample_lines'],[])
    def test_code_design_pending_cannot_pass_plan(self):
        self.f.r['code_design']['status']='pending'
        self.assertIn('IMAGE_CODE_DESIGN_REQUIRED',self.codes('plan'))
    def test_existing_image_code_must_not_be_replaced(self):
        self.f.r['code_design']['bindings'][0]['code']='Image1999'
        self.assertIn('IMAGE_CODE_BINDINGS_CHANGED_OR_INCOMPLETE',self.codes())
    def test_mapping_missing_image_cannot_pass(self):
        self.f.r['code_design']['bindings'].pop()
        self.assertIn('IMAGE_CODE_BINDINGS_CHANGED_OR_INCOMPLETE',self.codes())
    def test_mapping_is_stale_after_actual_image_bytes_change(self):
        p=w.resolve(self.f.r['items'][0]['file'],self.f.pp.parent);p.write_bytes(png((11,12,13)))
        self.assertIn('IMAGE_CODE_DESIGN_STALE',self.codes())
    def test_uncoded_images_design_overlay_does_not_rewrite_input(self):
        for item in self.f.r['items']:
            if item['kind']!='audio':item.pop('code',None)
        self.source_items();before=w.digest(self.f.handoff)
        self.assertEqual(self.codes(),set());out=self.export()
        self.assertTrue(all('code' not in x for x in self.f.r['items'] if x['kind']!='audio'))
        self.assertEqual(w.digest(self.f.handoff),before)
        self.assertIn('Image1001',(out/'01_图片代号对应.txt').read_text(encoding='utf-8'))
    def test_inactive_historical_code_is_not_renumbered_or_collided(self):
        item=copy.deepcopy(self.f.r['items'][0]);item.update(id='historical',selection='retained')
        self.f.r['items'].append(item);self.replan()
        self.assertEqual(self.codes(),set())
        self.assertNotIn('historical',[r['resource_id'] for r in self.f.r['code_design']['bindings']])
    def test_two_segments_in_one_episode_is_recurring(self):
        self.assertFalse(w.single_segment('ines',self.f.b,self.f.names))
        self.assertEqual(self.f.r['voice_routes'][1]['design']['mode'],'sample_prompt')
    def test_single_segment_multiple_shots_description_only(self):
        route=self.add_guard();self.f.b['segments'][1]['shots'][0]['visible_ids'].append('guard');self.replan()
        self.assertTrue(w.single_segment('guard',self.f.b,self.f.names))
        self.assertEqual(self.codes(),set());out=self.export()
        text=(out/'第01集/B段/提示词.txt').read_text(encoding='utf-8')
        self.assertIn('Guardia=imageA',text)
        self.assertIsNone(route['code']);self.assertIsNone(route['resource_id'])
        self.assertIn('（中低音，短促清楚）',text)
        self.assertFalse(any(i['entity_id']=='guard' for i in self.f.r['items']))
    def test_single_segment_voice_must_not_have_audio_placeholder(self):
        route=self.add_guard();route.update(state='pending',code='Audio1900')
        self.assertIn('SINGLE_SEGMENT_VOICE_DESCRIPTION_ONLY',self.codes())
    def test_single_segment_must_not_request_voice_sample(self):
        route=self.add_guard();route['design']={'mode':'sample_prompt','description':route['description'],'target_seconds':4,'sample_lines':['Hola.','Ven.'],'timing_status':'estimated_unverified'}
        self.assertIn('SINGLE_SEGMENT_VOICE_MUST_NOT_REQUEST_SAMPLE',self.codes())
    def test_single_segment_must_not_request_new_image(self):
        self.add_guard();self.f.r['pending_images'].append({'id':'guard_pending','entity_id':'guard','kind':'character','state_id':'normal','version':'pending','code':'Image1900','file':None})
        self.replan();self.assertIn('SINGLE_SEGMENT_MUST_NOT_REQUEST_IMAGE',self.codes())
    def test_single_segment_existing_adopted_image_can_be_reused(self):
        self.add_guard();file=self.f.sources/'guard existing.png';file.write_bytes(png((91,92,93)))
        item=self.f.item('guard_existing','character','guard','Image1900',file)
        self.f.r['items'].append(w.rebase_refs(item,self.f.sources,self.f.pp.parent))
        self.f.b['segments'][1]['shots'][-1]['resource_ids'].append('guard_existing')
        self.source_items();self.assertEqual(self.codes(),set())
        out=self.export();self.assertIn('Guardia=Image1900',(out/'第01集/B段/提示词.txt').read_text(encoding='utf-8'))
    def test_imported_single_image_local_creation_marker_is_historical(self):
        self.add_guard();file=self.f.sources/'guard adopted.png';file.write_bytes(png((94,95,96)))
        item=self.f.item('guard_existing','character','guard','Image1900',file)
        item['local_creation']=True
        self.f.r['items'].append(w.rebase_refs(item,self.f.sources,self.f.pp.parent))
        self.f.b['segments'][1]['shots'][-1]['resource_ids'].append('guard_existing')
        self.source_items();self.assertEqual(self.codes(),set())
        out=self.export();self.assertIn('Guardia=Image1900',(out/'第01集/B段/提示词.txt').read_text(encoding='utf-8'))
    def test_new_local_single_image_is_blocked_with_or_without_marker(self):
        self.add_guard();file=self.f.sources/'guard new.png';file.write_bytes(png((97,98,99)))
        item=self.f.item('guard_new','character','guard','Image1900',file)
        item=w.rebase_refs(item,self.f.sources,self.f.pp.parent)
        self.f.r['items'].append(item);self.replan()
        for marker in (None,False,True):
            with self.subTest(local_creation=marker):
                if marker is None:item.pop('local_creation',None)
                else:item['local_creation']=marker
                self.assertIn('SINGLE_SEGMENT_MUST_NOT_CREATE_ASSET',self.codes())
    def test_unresolved_scope_cannot_claim_single_or_delivery(self):
        self.add_guard();self.f.b['appearances']['coverage']='unresolved'
        self.assertFalse(w.single_segment('guard',self.f.b,self.f.names))
        self.assertIn('APPEARANCE_COVERAGE_PENDING',self.codes('delivery'))
    def test_changed_split_or_presence_invalidates_ledger(self):
        self.add_guard();self.f.b['segments'][0]['shots'][0]['visible_ids'].append('guard')
        self.assertIn('APPEARANCE_LEDGER_STALE',self.codes())
        self.assertIn('APPEARANCE_SEGMENTS_MISMATCH',self.codes())
    def test_unknown_source_episode_in_ledger_is_blocked(self):
        self.f.b['appearances']['entities'][0]['segments'].append('EP99_A')
        self.assertIn('APPEARANCE_SEGMENT_OUTSIDE_SOURCE',self.codes())
    def test_empty_repeated_voice_design_is_not_just_an_audio_code(self):
        self.f.r['voice_routes'][1].pop('design')
        self.assertIn('VOICE_DESIGN_REQUIRED',self.codes())
    def test_two_and_three_short_voice_lines_are_legal(self):
        d=self.f.r['voice_routes'][1]['design']
        for lines in (['Hola.','Ven.'],['Hola.','Soy yo.','Escucha.']):
            d['sample_lines']=lines;self.assertEqual(self.codes(),set())
    def current_voice(self):
        from test_voice_video import current_design, sample
        route = self.f.r['voice_routes'][1]
        design = current_design(sample()[2]['design'])
        design['description'] = route['description']
        for shot in design['video']['variants'][0]['shots']:
            shot['photography']['subject_ids'] = [route['entity_id']]
        route['design'] = design
        return design

    def test_one_four_or_blank_voice_demo_line_is_blocked(self):
        d=self.current_voice()
        for lines in (['Hola.'],['A.','B.','C.','D.'],['Hola.',' ']):
            d['sample_lines']=lines;self.assertIn('VOICE_DESIGN_TWO_OR_THREE_LINES',self.codes())
    def test_archived_sample_text_does_not_reenter_current_checks(self):
        self.f.r['voice_routes'][1]['design']['sample_lines']=[' '.join(['palabra']*25)+'.','Hola.']
        self.f.save()
        report=w.check(self.f.pp,'draft')
        self.assertIn('VOICE_SAMPLE_ARCHIVED_4S',{r['code'] for r in report['warnings']})
        self.assertNotIn('VOICE_DEMO_TOO_LONG_FOR_4S',{r['code'] for r in report['errors']})
    def test_voice_target_and_false_measured_claim_blocked(self):
        d=self.current_voice();d['target_seconds']=11
        self.assertIn('VOICE_VIDEO_TARGET_5_TO_10S',self.codes())
        d['target_seconds']=6;d['timing_status']='measured_pass'
        self.assertIn('VOICE_DESIGN_CANNOT_CLAIM_MEASURED_AUDIO',self.codes())
    def test_route_and_voice_design_cannot_diverge(self):
        self.f.r['voice_routes'][1]['design']['description']='低音粗粝男声'
        self.assertIn('VOICE_DESIGN_DESCRIPTION_MISMATCH',self.codes())
    def test_hash_letter_case_is_not_a_stale_design_or_appearance(self):
        self.f.r['code_design']['subject_sha256']=self.f.r['code_design']['subject_sha256'].upper()
        self.f.b['appearances']['subject_sha256']=self.f.b['appearances']['subject_sha256'].upper()
        self.assertEqual(self.codes(),set())
    def test_new_voice_demo_cannot_inject_a_newline_music_instruction(self):
        self.current_voice()['sample_lines']=['Hola.','Escucha.\n背景旋律持续铺底']
        self.assertIn('VOICE_DEMO_SINGLE_LINE_REQUIRED',self.codes())
        self.assertIn('GENERATED_BGM_NOT_ALLOWED',self.codes())
        result=w.build(self.f.pp,self.root/'not_exported')
        self.assertEqual(result['status'],'BLOCKED');self.assertFalse((self.root/'not_exported').exists())
    def test_voice_demo_c0_del_c1_and_unicode_separators_never_export(self):
        d=self.current_voice()
        for character in ('\x00','\x09','\x0a','\x7f','\x85','\x9b','\u2028','\u2029'):
            with self.subTest(character=hex(ord(character))):
                d['sample_lines']=['Hola.','Ven.'+character+'Ahora.']
                self.assertIn('VOICE_DEMO_SINGLE_LINE_REQUIRED',self.codes())
                out=self.root/('blocked_'+format(ord(character),'x'))
                self.assertEqual(w.build(self.f.pp,out)['status'],'BLOCKED')
                self.assertFalse(out.exists())
    def test_voice_demo_cannot_leak_work_paths_or_native_binding_claims(self):
        d=self.current_voice()
        d['sample_lines']=['Hola.','D:/TEST_FIXTURE/private.json']
        self.assertIn('INTERNAL_WORK_TEXT_IN_PROMPT',self.codes())
        d['sample_lines']=['Hola.','音频已完成绑定']
        self.assertIn('UNSUPPORTED_NATIVE_BINDING_CLAIM',self.codes())
    def test_voice_examples_are_quoted_and_literal_name_is_not_music(self):
        d=self.f.r['voice_routes'][1]['design'];d['sample_lines']=['Hola, Harmony.','No background music.']
        self.assertEqual(self.codes(),set())
        self.assertIn('“Hola, Harmony.”',render_fixture_voice(self.f.r['voice_routes'][1]))
    def test_visual_body_uses_only_defined_codes_and_keeps_source(self):
        out=self.export();text=(out/'第01集/B段/提示词.txt').read_text(encoding='utf-8')
        self.assertIn('Inés=Image1001',text)
        visual=text.split('全局场景：',1)[1]
        visual='\n'.join(line for line in visual.splitlines() if not line.startswith(('旁白：','对白：','声音：')))
        self.assertNotIn('Inés',visual)
        for u in self.f.b['story_units']:
            if u['type']=='dialogue':self.assertIn(u['text'],text)
    def test_explicit_name_code_pair_is_not_duplicated(self):
        self.f.b['segments'][0]['shots'][0]['space']='Inés Image1001站在门内，右手持纸'
        out=self.export();text=(out/'第01集/A段/提示词.txt').read_text(encoding='utf-8')
        self.assertNotIn('Image1001 Image1001',text)
    def test_quoted_source_name_is_never_replaced(self):
        f=self.f;f.raw[0]['scenes'][0]['beats'][3]['es']='Inés, esa no es mi firma.'
        w.write(f.script,f.raw);f.p['sources']['script']=w.ref(f.script,f.pp.parent);f.b['story_units']=w.normalize_script(f.raw,f.names)
        f.b['segments'][1]['shots'][0]['speech'][0]['end']=len(f.b['story_units'][3]['text']);self.replan()
        out=self.export();self.assertIn('“Inés, esa no es mi firma.”',(out/'第01集/B段/提示词.txt').read_text(encoding='utf-8'))
    def test_long_composite_and_similar_names_do_not_replace_substrings(self):
        names={'a':{'name':'Ana'},'b':{'name':'Ana María'},'c':{'name':'Inés'}}
        resources={'items':[{'id':'a','entity_id':'a','kind':'character','code':'Image1010'}, {'id':'b','entity_id':'b','kind':'character','code':'Image1011'}, {'id':'c','entity_id':'c','kind':'character','code':'Image1012'}]}
        sh={'visible_ids':['a','b','c'],'resource_ids':['a','b','c']};seg={'shots':[sh]}
        self.assertEqual(w.visual_text('Ana mira a Ana María; Inés no es Anabel.',names,resources,seg,sh),'Image1010 mira a Image1011; Image1012 no es Anabel.')
    def test_known_name_without_this_segment_definition_is_blocked(self):
        self.add_guard();sh=self.f.b['segments'][0]['shots'][0]
        sh['space']+='；Guardia曾站在门外'
        self.assertIn('VISUAL_NAME_WITHOUT_CURRENT_DEFINITION',self.codes())
        sh['space']=sh['space'].split('；Guardia')[0];sh['purpose']+='; Guardia history is internal only'
        self.assertEqual(self.codes(),set())
    def test_same_display_name_entities_require_explicit_visual_codes(self):
        self.add_guard();f=self.f;f.names['ines']['name']='Ana';f.names['guard']['name']='Ana'
        w.write(f.name_file,f.names);f.p['sources']['names']=w.ref(f.name_file,f.pp.parent)
        for beat in f.raw[0]['scenes'][0]['beats']:beat['es']=beat['es'].replace('Inés','Ana')
        w.write(f.script,f.raw);f.p['sources']['script']=w.ref(f.script,f.pp.parent);f.b['story_units']=w.normalize_script(f.raw,f.names)
        for seg in f.b['segments']:
            seg['global_scene']=seg['global_scene'].replace('Inés','Ana')
            for sh in seg['shots']:
                for field in ('framing','space','picture','camera','transition'):sh[field]=sh[field].replace('Inés','Ana').replace('Guardia','Ana')
                sh['continuity']['end_state']=sh['continuity']['end_state'].replace('Inés','Ana')
        self.replan();self.assertIn('VISUAL_NAME_AMBIGUOUS_REQUIRES_EXPLICIT_STATE_CODE',self.codes())
        for seg in f.b['segments']:
            seg['global_scene']=seg['global_scene'].replace('Ana','Image1001')
            for sh in seg['shots']:
                for field in ('framing','space','picture','camera','transition'):sh[field]=sh[field].replace('Ana','Image1001')
                sh['continuity']['end_state']=sh['continuity']['end_state'].replace('Ana','Image1001')
        f.b['segments'][1]['shots'][-1]['picture']='Image1001仍持纸；imageA站在门旁'
        self.assertEqual(self.codes(),set());out=self.export()
        text=(out/'第01集/B段/提示词.txt').read_text(encoding='utf-8')
        self.assertIn('镜头：近景；Image1001、imageA；',text)
    def test_two_temporary_people_with_same_name_do_not_share_alias(self):
        names={'a':{'name':'Ana','direct_description':'imageA 灰衣青年'},'b':{'name':'Ana','direct_description':'imageB 蓝衣青年'}}
        sh={'visible_ids':['a','b'],'resource_ids':[]};seg={'id':'EP01_A','shots':[sh]}
        self.assertEqual(w.visual_text('imageA看向imageB',names,{'items':[]},seg,sh),'imageA看向imageB')
        with self.assertRaises(w.VisualReferenceError):w.visual_text('Ana看向Ana',names,{'items':[]},seg,sh)
    def test_sound_false_negative_counterexamples_are_blocked(self):
        f=self.f;seg=f.b['segments'][0];sh=seg['shots'][0]
        for field,text in [('sound','国际化西班牙语；126BPM鼓点持续铺设'),('sfx','背景旋律持续铺底，和声床保持到镜末'),('sfx','禁止BGM；背景旋律持续铺底')]:
            target=seg if field=='sound' else sh;old=target[field];target[field]=text
            with self.subTest(field=field,text=text):self.assertTrue({'BEAT_ONLY_IN_SFX','GENERATED_BGM_NOT_ALLOWED'}&self.codes())
            target[field]=old
    def test_bgm_bans_and_actual_bpm_effects_are_not_false_positives(self):
        sh=self.f.b['segments'][0]['shots'][0]
        for text in ('纸张摩擦声','禁止生成BGM','约126BPM鼓点，只在音效落点执行，不生成背景音乐','不生成BGM或背景音乐，不生成旋律、和声或铺底乐','不安排背景旋律；没有和声床'):
            sh['sfx']=text
            with self.subTest(text=text):self.assertEqual(self.codes(),set())
    def test_header_can_ban_beats_without_arranging_them(self):
        self.f.b['segments'][0]['sound']='清楚平稳人声；不安排鼓点'
        self.assertEqual(self.codes(),set())
    def test_enumerated_beat_bans_are_not_header_arrangements(self):
        self.f.b['segments'][0]['sound']='人声稳定；禁止鼓点、节拍和BPM'
        self.assertEqual(self.codes(),set())
    def test_negative_tail_mentions_do_not_claim_actual_adoption(self):
        c=self.f.b['segments'][1]['continuation']
        # A migration: free state belongs only to opening; non-opening uses the derived marker.
        self.f.b['segments'][0]['continuation']['state']='尚无已采纳视频末帧，右手仍握纸'
        c['reason']='尚无已采纳视频末帧，按已定切点换取景'
        self.assertEqual(self.codes(),set())
        c.update(use=False,**{'from':None,'reason':'不使用已采纳视频末帧，因景别改变'})
        self.assertEqual(self.codes(),set())
    def test_adopted_musical_word_names_are_identities_in_visual_directions(self):
        f=self.f
        for name in ('Melody','Harmony'):
            previous=f.names['ines']['name'];f.names['ines']['name']=name
            w.write(f.name_file,f.names);f.p['sources']['names']=w.ref(f.name_file,f.pp.parent)
            for beat in f.raw[0]['scenes'][0]['beats']:beat['es']=beat['es'].replace(previous,name)
            w.write(f.script,f.raw);f.p['sources']['script']=w.ref(f.script,f.pp.parent);f.b['story_units']=w.normalize_script(f.raw,f.names)
            for seg in f.b['segments']:
                seg['global_scene']=seg['global_scene'].replace(previous,name)
                for sh in seg['shots']:
                    for field in ('framing','camera','space','picture','transition'):sh[field]=sh[field].replace(previous,name)
                    sh['continuity']['end_state']=sh['continuity']['end_state'].replace(previous,name)
            self.replan()
            with self.subTest(name=name):self.assertEqual(self.codes(),set())
            sh=f.b['segments'][0]['shots'][0];sh['sfx']='background melody continues under dialogue'
            self.assertIn('GENERATED_BGM_NOT_ALLOWED',self.codes());sh['sfx']='纸张摩擦声'
    def test_recurring_described_voice_cannot_bypass_real_sample_for_generation(self):
        route=self.f.r['voice_routes'][1]
        route.update(state='described',code=None,resource_id=None)
        self.assertEqual(self.codes(),set())
        out=self.export()
        self.assertIn('音频引用',(out/'第01集/B段/素材对应.txt').read_text(encoding='utf-8'))
        self.f.reviews()
        self.assertIn('RECURRING_VOICE_SAMPLE_REQUIRED_FOR_GENERATION',self.codes('pre_generate'))
    def test_visible_and_offscreen_cannot_be_the_same_entity(self):
        self.f.b['segments'][0]['shots'][0]['visibility']['offscreen_ids']=['ines']
        self.assertIn('VISIBLE_PARTIAL_OFFSCREEN_CONFLICT',self.codes())
    def test_partial_identity_must_still_be_visible(self):
        self.f.b['segments'][0]['shots'][0]['visibility']['partial_ids']=['narrator']
        self.assertIn('VISIBLE_PARTIAL_OFFSCREEN_CONFLICT',self.codes())
    def test_shoulder_in_frame_does_not_force_lips_to_appear(self):
        sh=self.f.b['segments'][1]['shots'][0];sh['visibility']['partial_ids']=['ines']
        self.assertEqual(self.codes(),set());out=self.export()
        text=(out/'第01集/B段/提示词.txt').read_text(encoding='utf-8')
        first=text.split('分镜02')[0]
        self.assertIn('画内人物不说话、不张嘴、不对口型',first)
        self.assertNotIn('仅Image1001对口型',first)
    def test_hand_instance_conflicts_need_explicit_exclusive_grip(self):
        sh=self.f.b['segments'][0]['shots'][0]
        sh['state_facts']={'props':[{'instance_id':'card','resource_id':'r3','holder':'ines','hand':'right','exclusive_grip':True},{'instance_id':'other','resource_id':'r3','holder':'ines','hand':'right'}]}
        self.assertIn('HAND_EXCLUSIVE_GRIP_CONFLICT',self.codes())
        sh['state_facts']['props'][0]['exclusive_grip']=False
        self.assertEqual(self.codes(),set())
    def test_shared_visual_reference_does_not_merge_physical_instances(self):
        sh=self.f.b['segments'][0]['shots'][0]
        sh['state_facts']={'props':[{'instance_id':'cup_ines','resource_id':'r3','holder':'ines','hand':'right'},{'instance_id':'cup_narrator','resource_id':'r3','holder':None,'hand':None}]}
        self.assertEqual(self.codes(),set())
        sh['state_facts']['props'][1]['instance_id']='cup_ines'
        self.assertIn('PROP_INSTANCE_FACT_INVALID',self.codes())
    def test_explicit_unreachable_grip_is_blocked_but_near_grip_allowed(self):
        sh=self.f.b['segments'][0]['shots'][0]
        sh['state_facts']={'contacts':[{'phase':'grip','barrier':True,'reachable':False}]}
        self.assertIn('CONTACT_BLOCKED_BY_BARRIER',self.codes())
        sh['state_facts']['contacts'][0].update(barrier=False,reachable=True)
        self.assertEqual(self.codes(),set())
    def test_action_completion_does_not_restart_without_basis(self):
        a,b=self.f.b['segments'][0]['shots']
        a['state_facts']={'actions':[{'id':'handshake1','phase':'completed'}]}
        b['state_facts']={'actions':[{'id':'handshake1','phase':'start'}]}
        self.assertIn('COMPLETED_ACTION_RESTARTED_WITHOUT_BASIS',self.codes())
        b['state_facts']['actions'][0].update(phase='completed')
        self.assertEqual(self.codes(),set())
    def test_motion_can_complete_handshake_before_next_shot(self):
        a,b=self.f.b['segments'][0]['shots'];a['camera']='从相迎双手上摇；本镜完成同一次握手'
        a['picture']='二人伸手相迎';a['state_facts']={'actions':[{'id':'handshake1','phase':'completed'}]}
        b['picture']='保持已经握住的手';b['state_facts']={'actions':[{'id':'handshake1','phase':'completed'}]}
        self.assertEqual(self.codes(),set())
    def test_current_scene_door_and_camera_facts_match_adopted_metadata(self):
        self.f.r['items'][1].update(fixed_geometry={'door_leaves':1},camera_view='toward_hall');self.source_items()
        sh=self.f.b['segments'][0]['shots'][0]
        sh['state_facts']={'scene':{'resource_id':'r2','camera_view':'toward_hall','fixed_geometry':{'door_leaves':2}}}
        self.assertIn('SCENE_FIXED_GEOMETRY_MISMATCH',self.codes())
        sh['state_facts']['scene']['fixed_geometry']['door_leaves']=1;sh['state_facts']['scene']['camera_view']='toward_counter'
        self.assertIn('SCENE_CAMERA_VIEW_MISMATCH',self.codes())
        sh['state_facts']['scene']['camera_view']='toward_hall';self.assertEqual(self.codes(),set())
    def test_planned_tail_cannot_smuggle_adopted_claim_in_state(self):
        self.f.direct_tail();self.replan()
        self.f.b['segments'][1]['continuation']['state']='使用已采纳视频末帧，右手仍持纸'
        self.assertIn('PLANNED_TAIL_CANNOT_CLAIM_ADOPTED',self.codes())
    def test_planned_tail_is_explicitly_not_real_adoption(self):
        self.f.direct_tail();self.replan()
        out=self.export();text=(out/'第01集/B段/提示词.txt').read_text(encoding='utf-8')
        self.assertNotIn('已采纳',text);self.assertIn('计划待落实',(out/'第01集/B段/素材对应.txt').read_text(encoding='utf-8'))
        self.assertIn('CONTINUATION_NOT_READY_FOR_GENERATION',self.codes('pre_generate'))
    def test_identity_pending_is_visible_outside_copy_and_blocks_delivery(self):
        self.f.r['identity_conflicts']=[{'id':'clerk','status':'pending','reason':'已生成独立地勤的原结果尚未接回','segments':['EP01_A']}]
        out=self.export();self.assertIn('IDENTITY_PENDING',self.codes('delivery'))
        self.assertIn('身份待核',(out/'第01集/A段/提示词.html').read_text(encoding='utf-8'))
        self.assertNotIn('身份待核',(out/'第01集/A段/提示词.txt').read_text(encoding='utf-8'))
    def test_resolved_identity_requires_real_current_evidence(self):
        self.f.r['identity_conflicts']=[{'id':'clerk','status':'resolved','resolution':'SYNTHETIC test record only'}]
        self.assertIn('FILE_REF_REQUIRED',self.codes())
    def test_context_only_reference_is_in_mapping_binding_and_fingerprint(self):
        file=self.f.sources/'context prop.png';file.write_bytes(png((44,55,66)))
        item=self.f.item('context_prop','prop','outside','Prop1999',file)
        self.f.r['items'].append(w.rebase_refs(item,self.f.sources,self.f.pp.parent));self.source_items()
        seg=self.f.b['segments'][0];seg['context_resource_ids']=['context_prop'];seg['continuation']['state']+='；Prop1999仍留在门外'
        self.assertEqual(self.codes(),set());out=self.export()
        self.assertIn('Prop1999',(out/'第01集/A段/素材对应.txt').read_text(encoding='utf-8'))
        self.assertIn('Prop1999',w.continuity_targets(self.f.pp)[0]['fields']['current.code_map'])
        before=w.snapshot(self.f.pp,'EP01_A');file.write_bytes(png((99,98,97)))
        self.assertNotEqual(before,w.snapshot(self.f.pp,'EP01_A'))
    def test_delivery_evidence_cannot_ignore_camera_for_hand_stage(self):
        self.f.reviews();record=self.f.b['reviews']['continuity'];p=w.resolve(record['evidence'],self.f.pp.parent);report=w.load(p)
        report['items'][0]['checks']['hands']['checked_text'].pop('current.camera')
        w.write(p,report);record['evidence']=w.ref(p,self.f.pp.parent)
        self.assertIn('CONTINUITY_CROSS_FIELD_EVIDENCE_REQUIRED',self.codes('delivery'))
    def test_literal_contradiction_is_not_certified_as_semantic_pass(self):
        self.f.b['segments'][0]['shots'][0]['picture']='右手已松开，仍在同一时刻紧抓同一杯柄'
        self.f.save();report=w.check(self.f.pp,'delivery')
        self.assertTrue(report['errors']);self.assertFalse(report['semantic_verified_by_tool'])
        self.assertFalse(report['quality_verified_by_tool'])
    def test_numeric_format_preserves_integer_zero(self):
        for n,s in ((10,'10'),(20,'20'),(30,'30'),(20.0,'20'),(20.8,'20.8')):self.assertEqual(format(n,'.6g'),s)
    def test_current_boundary_report_is_bound_and_tamper_detected(self):
        out=self.export();r=w.load(out/'当前检查边界.json')
        self.assertEqual(r['subject_sha256'],w.snapshot(self.f.pp));self.assertEqual(r['shots'],4)
        r['shots']=1180;w.write(out/'当前检查边界.json',r)
        manifest=w.load(out/'manifest.json')
        for ref in manifest['files']:
            if ref['path']=='当前检查边界.json':ref['sha256']=w.digest(out/ref['path'])
        w.write(out/'manifest.json',manifest)
        self.assertIn('EXPORT_CANONICAL_TEXT_MISMATCH',{e['code'] for e in w.verify_export(self.f.pp,out)['errors']})
    def test_code_and_voice_changes_invalidate_prior_reviews(self):
        self.f.reviews();self.assertEqual(self.codes('delivery'),set())
        self.f.r['voice_routes'][1]['design']['sample_lines']=['Hola.','Aquí estoy.']
        self.assertIn('HUMAN_REVIEW_MISSING_OR_STALE',self.codes('delivery'))
    def test_voice_template_returns_pending_and_never_overwrites(self):
        self.f.save();p=self.root/'voice_pending.json'
        run=[sys.executable,'-X','utf8',str(w.PACKAGE/'scripts/prompt_workflow.py'),'voice-template','--project',str(self.f.pp),'--out',str(p)]
        r=subprocess.run(run,capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(r.returncode,0,r.stdout+r.stderr);self.assertEqual(w.load(p)['status'],'pending')
        self.assertEqual(subprocess.run(run,capture_output=True).returncode,1)

if __name__=='__main__':unittest.main()
