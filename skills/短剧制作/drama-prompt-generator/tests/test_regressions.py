"""Independent acceptance findings converted to regressions. SYNTHETIC data only.
This suite tests deterministic contracts, not real adoption, media quality or users.
"""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from test_workflow import Fixture, png, w


class RegressionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='prompt-regression-')
        self.root = Path(self.tmp.name)
        self.f = Fixture(self.root / 'fixture', user_inventory=True)

    def tearDown(self): self.tmp.cleanup()

    def codes(self, stage='draft'):
        self.f.save()
        return {e['code'] for e in w.check(self.f.pp, stage)['errors']}

    def export(self, label='export'):
        out = self.root / label
        result = w.build(self.f.pp, out)
        self.assertEqual(result['status'], 'DRAFT_EXPORT_WRITTEN', result)
        return out

    def rehash(self, out):
        manifest = w.load(out / 'manifest.json')
        manifest['files'] = [w.ref(p, out) for p in sorted(out.rglob('*')) if p.is_file() and p.name != 'manifest.json']
        w.write(out / 'manifest.json', manifest)

    def adopted(self):
        self.f.direct_tail()
        video = self.f.sources / 'SYNTHETIC_video.bin'; video.write_bytes(b'SYNTHETIC calibration, not a real video')
        frame = self.f.sources / 'SYNTHETIC_frame.png'; frame.write_bytes(png((1, 2, 3)))
        self.f.b['segments'][1]['continuation'].update(status='adopted', video=w.ref(video, self.f.pp.parent), frame=w.ref(frame, self.f.pp.parent), adoption_evidence=w.ref(self.f.evidence, self.f.pp.parent))
        self.f.save()
        return video, frame

    def ready_voice(self):
        v = self.f.r['voice_routes'][0]
        file = self.f.sources / 'SYNTHETIC_narrator.wav'; self.f.wav(file, 1.1)
        item = self.f.item('local_voice', 'audio', v['entity_id'], 'Audio2099', file)
        item = w.rebase_refs(item, self.f.sources, self.f.pp.parent)
        self.f.r['items'].append(item); v.update(state='available', resource_id=item['id'], code=item['code'])
        self.f.save()

    def add_nonwav(self, suffix='.mp3'):
        v = self.f.r['voice_routes'][0]
        file = self.f.sources / ('SYNTHETIC_probe_fixture' + suffix); file.write_bytes(b'SYNTHETIC record contract only; not decoded media')
        item = self.f.item('local_probe', 'audio', v['entity_id'], 'Audio2099', file)
        item['duration_seconds'] = 2
        item['reviews']['technical']['probe'] = {'tool': 'SYNTHETIC fixture probe', 'duration_seconds': 2}
        item = w.rebase_refs(item, self.f.sources, self.f.pp.parent)
        self.f.r['items'].append(item); v.update(state='available', resource_id=item['id'], code=item['code'])
        self.f.save()
        return self.f.r['items'][-1]

    def test_planned_prompt_never_states_adopted(self):
        self.f.direct_tail()
        out = self.export()
        text = (out / '第01集/B段/提示词.txt').read_text(encoding='utf-8')
        self.assertNotIn('已采纳', text)
        self.assertIn('当前仅为文字计划', text)
        self.assertIn('计划待落实', (out / '第01集/B段/素材对应.txt').read_text(encoding='utf-8'))

    def test_adopted_prompt_has_current_file_refs(self):
        self.adopted()
        out = self.export()
        self.assertIn('已采纳视频末帧', (out / '第01集/B段/提示词.txt').read_text(encoding='utf-8'))
        self.assertEqual(w.verify_export(self.f.pp, out)['errors'], [])

    def test_pre_generate_blocks_planned_and_accepts_adopted(self):
        self.f.direct_tail()
        self.ready_voice(); self.f.reviews()
        self.assertIn('CONTINUATION_NOT_READY_FOR_GENERATION', self.f.errors('pre_generate'))
        self.adopted(); self.f.reviews()
        self.assertEqual(self.f.errors('pre_generate'), set())

    def test_each_emitted_instruction_field_is_checked(self):
        fields = [('fixed_opening', self.f.p['config']), ('constraints', self.f.b['segments'][0]), ('global_scene', self.f.b['segments'][0]), ('sound', self.f.b['segments'][0]), ('reason', self.f.b['segments'][0]['continuation']), ('state', self.f.b['segments'][0]['continuation'])]
        shot = self.f.b['segments'][0]['shots'][0]
        fields += [(k, shot) for k in ('transition', 'framing', 'camera', 'space', 'picture', 'sfx')]
        fields.append(('performance', shot['speech'][0]))
        for key, container in fields:
            original = container.get(key)
            for text, expected in [('D:/private/test.txt', 'INTERNAL_WORK_TEXT_IN_PROMPT'), ('背景音乐渐强', 'GENERATED_BGM_NOT_ALLOWED'), ('伊内斯看门', 'UNAPPROVED_NAME_ALIAS'), ('音频已原生绑定', 'UNSUPPORTED_NATIVE_BINDING_CLAIM')]:
                with self.subTest(field=key, text=text):
                    container[key] = text
                    self.assertIn(expected, self.codes())
            container[key] = original
        self.f.save()

    def test_negative_music_and_binding_instructions_are_legal(self):
        shot = self.f.b['segments'][0]['shots'][0]
        for text in ('不生成背景音乐；仅保留脚步声', '禁止背景配乐', '无 BGM', '请勿添加背景音乐', 'No background music', 'without BGM', 'sin música de fondo', 'BGM：无', '不声称音频已原生绑定', '不需要背景音乐', '背景音乐不生成', '背景音乐：不要', '不要再加入背景音乐'):
            with self.subTest(text=text):
                shot['sfx'] = text
                self.assertEqual(self.codes(), set())

    def test_negative_clause_does_not_shield_later_positive_music(self):
        self.f.b['segments'][0]['shots'][0]['sfx'] = '不生成背景音乐；BGM渐强'
        self.assertIn('GENERATED_BGM_NOT_ALLOWED', self.codes())

    def test_binding_claims_do_not_match_unbound_or_physical_actions(self):
        for text in ('已生成，尚未原生绑定', '已生成但未原生绑定', '文字码不代表已原生绑定', '不声称音频已原生绑定', '双手已绑定在栏杆上', 'No native binding verified'):
            with self.subTest(text=text):
                self.f.b['segments'][0]['shots'][0]['sfx'] = text
                self.assertEqual(self.codes(), set())
        for text in ('平台已绑定', '音频已原生绑定', '已绑定音频', '平台绑定已完成', '已经完成原生绑定', 'native binding verified'):
            with self.subTest(text=text):
                self.f.b['segments'][0]['shots'][0]['sfx'] = text
                self.assertIn('UNSUPPORTED_NATIVE_BINDING_CLAIM', self.codes())

    def test_labels_cannot_hide_music_arrangements(self):
        self.f.names['ines']['name'] = '背景音乐渐强'
        w.write(self.f.name_file, self.f.names)
        self.f.p['sources']['names'] = w.ref(self.f.name_file, self.f.pp.parent)
        self.assertIn('GENERATED_BGM_NOT_ALLOWED', self.codes())
        self.f.names['ines']['name'] = 'BGM事务所'
        w.write(self.f.name_file, self.f.names)
        self.f.p['sources']['names'] = w.ref(self.f.name_file, self.f.pp.parent)
        self.assertEqual(self.codes(), set())
        self.f.r['items'][1]['name'] = '背景音乐渐强'
        self.assertIn('GENERATED_BGM_NOT_ALLOWED', self.codes())

    def test_adopted_speech_with_prohibited_words_is_preserved(self):
        raw = w.load(self.f.script); raw[0]['scenes'][0]['beats'][1]['es'] = 'BGM 伊内斯 D:/test 音频已原生绑定'
        w.write(self.f.script, raw); self.f.p['sources']['script'] = w.ref(self.f.script, self.f.pp.parent)
        self.f.b['story_units'] = w.normalize_script(raw, self.f.names)
        u = self.f.b['story_units'][1]
        self.f.b['segments'][0]['shots'][0]['speech'][0].update(start=0, end=10)
        self.f.b['segments'][0]['shots'][1]['speech'][0].update(start=10, end=len(u['text']))
        self.assertEqual(self.codes(), set())
        text = w.render_segment(dict(self.f.p, _path=str(self.f.pp)), self.f.r, self.f.b, self.f.b['segments'][0])
        self.assertIn(u['text'][:10], text); self.assertIn(u['text'][10:], text)

    def test_used_labels_and_natural_voice_are_checked(self):
        route = self.f.r['voice_routes'][0]
        route.update(state='described', code=None, resource_id=None, description='背景音乐渐强')
        self.assertIn('GENERATED_BGM_NOT_ALLOWED', self.codes())
        route['description'] = '低沉平稳女声'
        self.assertEqual(self.codes(), set())
        self.f.r['items'][1]['name'] = 'D:/private/scene.png'
        self.assertIn('INTERNAL_WORK_TEXT_IN_PROMPT', self.codes())

    def test_verify_rejects_rehashed_controls_script_navigation(self):
        changes = [('第01集/A段/提示词.html', "cp('prompt',this)", "cp('wrong',this)"), ('第01集/A段/提示词.html', 'const text=document.getElementById(id).textContent', "const text='WRONG'"), ('00_全部集数.html', '<li>', '<!--'), ('第01集/00_本集提示词.html', '复制整集', '按钮删除')]
        for i, (name, old, new) in enumerate(changes):
            out = self.export('altered' + str(i)); p = out / name
            p.write_text(p.read_text(encoding='utf-8').replace(old, new), encoding='utf-8')
            self.rehash(out)
            self.assertIn('EXPORT_CANONICAL_TEXT_MISMATCH', {e['code'] for e in w.verify_export(self.f.pp, out)['errors']})

    def test_verify_rejects_missing_root_and_extra_script(self):
        for label, mode in [('missing', 'missing'), ('extra', 'extra')]:
            out = self.export(label)
            if mode == 'missing': (out / '00_全部集数.html').unlink()
            else: (out / 'injected.js').write_text('alert(1)', encoding='utf-8')
            self.rehash(out)
            self.assertIn('EXPORT_CANONICAL_FILE_SET_MISMATCH', {e['code'] for e in w.verify_export(self.f.pp, out)['errors']})

    def test_crlf_portability_is_not_content_tampering(self):
        out = self.export()
        p = out / '第01集/A段/提示词.html'; text = p.read_text(encoding='utf-8')
        p.write_bytes(text.replace('\n', '\r\n').encode('utf-8')); self.rehash(out)
        self.assertEqual(w.verify_export(self.f.pp, out)['errors'], [])

    def test_all_continuation_actual_bytes_invalidate(self):
        video, frame = self.adopted()
        for p in (video, frame, self.f.evidence):
            before = w.snapshot(self.f.pp, 'EP01_B'); old = p.read_bytes(); p.write_bytes(old + b'changed')
            self.assertNotEqual(before, w.snapshot(self.f.pp, 'EP01_B'))
            p.write_bytes(old)

    def test_unused_continuation_file_is_not_a_dependency(self):
        q=self.f.sources/'UNUSED_frame.png';q.write_bytes(png((2,3,4)))
        c=self.f.b['segments'][0]['continuation'];c.update(use=False,frame=w.ref(q,self.f.pp.parent))
        self.f.save();before=w.snapshot(self.f.pp,'EP01_A')
        q.write_bytes(png((8,9,10)))
        self.assertEqual(before,w.snapshot(self.f.pp,'EP01_A'))
        self.assertEqual(self.f.errors(),set())

    def test_unemitted_reason_is_not_scanned_as_prompt(self):
        self.f.direct_tail()
        self.f.b['segments'][1]['continuation']['reason']='D:/internal/planning.txt'
        self.assertEqual(self.codes(),set())
        text=w.render_segment(dict(self.f.p,_path=str(self.f.pp)),self.f.r,self.f.b,self.f.b['segments'][1])
        self.assertNotIn('D:/internal',text)

    def test_existing_audio_cannot_hide_temporary_visual_description(self):
        self.f.names['ines']['direct_description']='imageA 深灰外套短发青年'
        w.write(self.f.name_file,self.f.names);self.f.p['sources']['names']=w.ref(self.f.name_file,self.f.pp.parent)
        for seg in self.f.b['segments']:
            for sh in seg['shots']:sh['resource_ids']=[rid for rid in sh['resource_ids'] if rid!='r1']
        self.assertEqual(self.codes(),set())
        out=self.export()
        text=(out/'第01集/B段/提示词.txt').read_text(encoding='utf-8')
        self.assertIn('Inés=imageA 深灰外套短发青年',text)
        self.f.names['ines']['direct_description']='imageA D:/private/character.png'
        w.write(self.f.name_file,self.f.names);self.f.p['sources']['names']=w.ref(self.f.name_file,self.f.pp.parent)
        self.assertIn('INTERNAL_WORK_TEXT_IN_PROMPT',self.codes())

    def test_initial_file_ref_needs_path_and_hash_before_build(self):
        raw=w.load(self.f.handoff)
        for field in ('path','sha256'):
            value=raw['items'][0]['file'].pop(field);w.write(self.f.handoff,raw)
            self.f.p['sources']['assets']=w.ref(self.f.handoff,self.f.pp.parent)
            self.f.r['items']=w.rebase_refs(raw['items'],self.f.sources,self.f.pp.parent)
            self.assertIn('RESOURCE_FILE_REF_INVALID',self.codes())
            result=w.build(self.f.pp,self.root/('missing-'+field));self.assertEqual(result['status'],'BLOCKED')
            raw['items'][0]['file'][field]=value

    def test_sha256_case_is_not_a_media_change(self):
        raw=w.load(self.f.handoff);raw['items'][0]['file']['sha256']=raw['items'][0]['file']['sha256'].upper()
        w.write(self.f.handoff,raw);self.f.p['sources']['assets']=w.ref(self.f.handoff,self.f.pp.parent)
        self.f.r['items']=w.rebase_refs(raw['items'],self.f.sources,self.f.pp.parent)
        self.assertEqual(self.codes(),set())
        self.f.reviews();out=self.export();state=self.root/'state.json'
        self.assertEqual(w.record_delivery(self.f.pp,state,out)['status'],'TEXT_DELIVERY_RECORDED_NOT_MEDIA')
        old=w.load(state);old['code_history']={k:v.upper() for k,v in old['code_history'].items()};w.write(state,old)
        self.assertEqual(w.record_delivery(self.f.pp,state,out)['status'],'TEXT_DELIVERY_RECORDED_NOT_MEDIA')
        self.f.r['items'][0]['file']['sha256']='A'*64
        self.assertIn('ACTIVE_RESOURCE_DECLARED_HASH_WRONG',self.codes())

    def test_nonwav_technical_subject_case_and_true_wrong_hash(self):
        item=self.add_nonwav();item['reviews']['technical']['subject_sha256']=item['reviews']['technical']['subject_sha256'].upper()
        self.f.save();self.f.reviews()
        self.assertEqual(self.f.errors('delivery'),set())
        item['reviews']['technical']['subject_sha256']='A'*64;self.f.save();self.f.reviews()
        self.assertNotIn('AUDIO_PROBE_EVIDENCE_REQUIRED',self.f.errors('delivery'))
        self.assertIn('AUDIO_PROBE_EVIDENCE_REQUIRED',self.f.errors('pre_generate'))

    def test_all_media_review_subject_cases_are_valid(self):
        self.ready_voice();self.adopted()
        raw=w.load(self.f.handoff)
        for item in raw['items']:
            for review in item['reviews'].values():review['subject_sha256']=review['subject_sha256'].upper()
        w.write(self.f.handoff,raw);self.f.p['sources']['assets']=w.ref(self.f.handoff,self.f.pp.parent)
        for item in self.f.r['items']:
            for review in item['reviews'].values():review['subject_sha256']=review['subject_sha256'].upper()
        self.f.save();self.f.reviews()
        for review in self.f.b['reviews'].values():review['subject_sha256']=review['subject_sha256'].upper()
        self.f.save()
        self.assertEqual(self.f.errors('pre_generate'),set())

    def test_manifest_and_state_hash_cases_remain_current(self):
        self.f.reviews();out=self.export();manifest=w.load(out/'manifest.json')
        manifest['subject_sha256']=manifest['subject_sha256'].upper()
        for file in manifest['files']:file['sha256']=file['sha256'].upper()
        w.write(out/'manifest.json',manifest)
        self.assertEqual(w.verify_export(self.f.pp,out)['errors'],[])
        state=self.root/'state.json';w.record_delivery(self.f.pp,state,out);value=w.load(state)
        for record in value['records'].values():
            record['fingerprint']=record['fingerprint'].upper()
            for file in record['outputs']:file['sha256']=file['sha256'].upper()
        for shared in value['shared_outputs'].values():
            shared['file']['sha256']=shared['file']['sha256'].upper()
            if 'compiled_sha256' in shared:shared['compiled_sha256']=shared['compiled_sha256'].upper()
        w.write(state,value)
        self.assertEqual(w.batch_status(self.f.pp,state)['package_status'],'current')
        manifest['files'][0]['sha256']='A'*64;w.write(out/'manifest.json',manifest)
        self.assertIn('EXPORT_FILE_CHANGED_OR_MISSING',{x['code'] for x in w.verify_export(self.f.pp,out)['errors']})

    def test_shared_file_damage_marks_package_stale_only(self):
        self.f.reviews(); out = self.export(); state = self.root / 'state.json'
        self.assertEqual(w.record_delivery(self.f.pp, state, out)['status'], 'TEXT_DELIVERY_RECORDED_NOT_MEDIA')
        self.assertEqual(w.batch_status(self.f.pp, state)['package_status'], 'current')
        for name in ('00_全部集数.html', '第01集/00_本集提示词.html', '第01集/素材对应.html', '第01集/素材对应.txt', 'manifest.json'):
            p = out / name; old = p.read_bytes(); p.write_bytes(old + b'changed')
            result = w.batch_status(self.f.pp, state)
            self.assertTrue(all(r['status'] == 'current' for r in result['segments']))
            self.assertEqual(result['package_status'], 'stale', name)
            p.write_bytes(old)

    def test_old_state_never_claims_shared_package_current(self):
        self.f.reviews(); out = self.export(); state = self.root / 'state.json'
        w.record_delivery(self.f.pp, state, out)
        value = w.load(state); value.pop('shared_outputs'); value.pop('state_version'); w.write(state, value)
        result = w.batch_status(self.f.pp, state)
        self.assertEqual(result['package_status'], 'incomplete_or_untracked')
        self.assertTrue(all(x['status'] == 'untracked' for x in result['shared_outputs']))

    def test_shared_rerecord_preserves_history(self):
        self.f.reviews(); out = self.export(); state = self.root / 'state.json'
        w.record_delivery(self.f.pp, state, out); w.record_delivery(self.f.pp, state, out)
        self.assertEqual(len(w.load(state)['shared_history']), 1)

    def test_nonwav_complete_probe_records_are_accepted(self):
        self.add_nonwav(); self.f.reviews()
        self.assertEqual(self.f.errors('delivery'), set())

    def test_nonwav_probe_missing_mismatch_and_changed_evidence(self):
        item = self.add_nonwav('.m4a'); self.f.reviews()
        original = copy.deepcopy(item['reviews']['technical'])
        for mutation, expected in [(lambda t: t.clear(), 'AUDIO_PROBE_EVIDENCE_REQUIRED'), (lambda t: t.pop('probe'), 'AUDIO_PROBE_MEASUREMENT_REQUIRED'), (lambda t: t['probe'].update(duration_seconds=3), 'AUDIO_PROBE_DURATION_MISMATCH'), (lambda t: t.update(evidence={'path':'missing', 'sha256':'a'*64}), 'FILE_MISSING')]:
            item['reviews']['technical'] = copy.deepcopy(original); mutation(item['reviews']['technical']); self.f.save(); self.f.reviews()
            self.assertNotIn(expected, {x['code'] for x in w.check(self.f.pp,'delivery')['warnings']})
            self.assertIn(expected, self.f.errors('pre_generate'))

    def test_initial_asset_metadata_cannot_omit_state_version(self):
        raw = w.load(self.f.handoff)
        for key in ('state_id', 'version'):
            old = raw['items'][0].pop(key); w.write(self.f.handoff, raw)
            self.f.p['sources']['assets'] = w.ref(self.f.handoff, self.f.pp.parent)
            self.f.r['items'] = w.rebase_refs(raw['items'], self.f.sources, self.f.pp.parent)
            self.assertIn('RESOURCE_FIELD_REQUIRED', self.codes())
            raw['items'][0][key] = old

    def test_constraints_absent_empty_or_explicit_none_text(self):
        seg = self.f.b['segments'][0]; seg.pop('constraints')
        self.assertEqual(self.codes(), set())
        self.assertIn('本段必要约束：无', w.render_segment(dict(self.f.p, _path=str(self.f.pp)), self.f.r, self.f.b, seg))
        seg['constraints'] = ''; self.assertEqual(self.codes(), set())
        seg['constraints'] = 17; self.assertIn('SEGMENT_FIELD_INVALID', self.codes())

    def test_positive_episode_ids(self):
        for n in (0, '00', -1, True, '1.5', '../1'):
            with self.subTest(n=n), self.assertRaises(ValueError): w.ep(n)
        self.assertEqual(w.ep(1), '01'); self.assertEqual(w.ep('012'), '12')

    def test_episode_boundary_resets_camera_but_same_episode_does_not(self):
        raw = w.load(self.f.script); raw.append(copy.deepcopy(raw[0])); raw[1]['episode'] = 2
        w.write(self.f.script, raw); self.f.p['sources']['script'] = w.ref(self.f.script, self.f.pp.parent)
        self.f.p['target_episodes'] = ['01', '02']; self.f.b['story_units'] = w.normalize_script(raw, self.f.names)
        second = copy.deepcopy(self.f.b['segments'])
        for s in second:
            s.update(id=s['id'].replace('EP01_', 'EP02_'), episode='02')
            c=s['continuation']
            if c.get('from'): c['from']=c['from'].replace('EP01_', 'EP02_')
            for sh in s['shots']:
                if sh['continuity']['from']:
                    sh['continuity']['from'] = sh['continuity']['from'].replace('EP01_', 'EP02_')
                sh['action_ids']=[x.replace('EP01_', 'EP02_') for x in sh['action_ids']]
                for sp in sh['speech']:sp['unit_id']=sp['unit_id'].replace('EP01_', 'EP02_')
        first=second[0]['shots'][0]; last=self.f.b['segments'][-1]['shots'][-1]
        first.update(size=last['size'], motion=last['motion'], angle_key=last['angle_key'])
        first['camera']=last['camera']  # Same intended camera at new episode; keep text and declaration aligned.
        if second[0]['shots'][1]['motion'] == first['motion']:
            second[0]['shots'][1].update(motion='pan', camera='摄影机原地从纸张左侧横摇到印刷签名，机身不位移。')
        self.f.b['segments']+=second
        self.assertEqual(self.codes(), set())
        self.f.b['segments'][0]['shots'][1]['size']=self.f.b['segments'][0]['shots'][0]['size']
        self.assertIn('ADJACENT_SAME_SHOT_SIZE', self.codes())


if __name__ == '__main__': unittest.main(verbosity=2)
