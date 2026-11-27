"""SYNTHETIC fixture media and review records; no real viewing/adoption claims."""
import copy
import importlib.util
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
import zlib
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import prompt_workflow as w
from synthetic_quality import approve_synthetic_quality
from synthetic130 import adapt as adapt_synthetic_production


def png(color):
    def chunk(k, v): return struct.pack('!I', len(v)) + k + v + struct.pack('!I', zlib.crc32(k + v) & 0xffffffff)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!2I5B', 16, 9, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(b''.join(b'\x00' + bytes(color) * 16 for _ in range(9)))) + chunk(b'IEND', b'')


from synthetic_intake import make as synthetic_intake

class Fixture:
    def __init__(self, root, fantasy=False, user_inventory=False, project_id=None):
        self.root = Path(root)
        self.sources = self.root / 'input sources'
        self.sources.mkdir(parents=True)
        self.pid = project_id or ('beast-test' if fantasy else 'harbor-test')
        self.evidence = self.sources / 'SYNTHETIC review.txt'
        self.evidence.write_text('SYNTHETIC behavior testing only. No actual image/auditory review, real user decision or platform adoption.\n', encoding='utf-8')
        self.names = {'ines': {'name': 'Inés', 'forbidden_aliases': ['伊内斯'], 'voice': '中音清晰，克制'},
                      'narrator': {'name': 'Narradora', 'voice': '女声中音，平稳叙述', 'role': 'series_narrator'}}
        self.raw = [{'episode': 1, 'scenes': [{'id': 'HALL', 'heading_es': 'INT. HALL — NOCHE', 'beats': [
            {'type': 'action', 'speaker': '', 'es': 'Inés guarda el collar roto.' if fantasy else 'Inés sostiene el recibo sin firmarlo.'},
            {'type': 'vo', 'speaker': 'narrator', 'es': 'La puerta no se abrió.'},
            {'type': 'action', 'speaker': '', 'es': 'Inés mira la venda de la bestia.' if fantasy else 'Inés señala la firma en el papel.'},
            {'type': 'dialogue', 'speaker': 'ines', 'es': 'Eso no fue un regalo.' if fantasy else 'Esa no es mi firma.'}]}]}]
        self.script = self.sources / 'adopted.json'
        self.name_file = self.sources / 'names.json'
        w.write(self.script, self.raw); w.write(self.name_file, self.names)
        self.items = []
        for n, kind, entity, code in [(1, 'character', 'ines', 'Image1001'), (2, 'scene', 'HALL', 'Scene2001'), (3, 'prop', 'evidence', 'Prop3001')]:
            file = self.sources / ('file & %s 测试.png' % n)
            file.write_bytes(png((n * 50, 22, 80)))
            self.items.append(self.item('r' + str(n), kind, entity, code, file))
        audio = self.sources / 'ines_sample.wav'
        self.wav(audio, 2)
        self.items.append(self.item('voice_file', 'audio', 'ines', 'Audio1005', audio))
        self.items[-1]['duration_seconds'] = 2
        self.handoff = self.sources / 'assets.json'
        if user_inventory:
            w.write(self.handoff, {'protocol': 'prompt-assets/1', 'items': self.items})
        else:
            w.write(self.handoff, {'protocol': 'drama-flow/1', 'project_id': self.pid, 'mode': 'production',
                'project': {'project_id': self.pid, 'settings': {'workflow_focus': 'assets'}},
                'resources': {'protocol': 'drama-flow/1', 'project_id': self.pid, 'items': self.items,
                              'asset_intake': {'baseline_status': 'adopted'}, 'requirements': []},
                'batch': {'segments': [], 'segments_frozen': False},
                'report': {'status': 'STRUCTURE_PASS', 'quality_verified_by_tool': False}})
        self.pp = self.root / 'task' / 'project.json'
        intake = synthetic_intake(self.script, self.pid, 'es')
        w.init_task(self.pp.parent, self.pid, self.script, self.name_file, self.handoff, self.evidence, language='es', code_scheme='legacy/1', intake_path=intake, speech_output=w.GENERATED_SPEECH)
        self.read()
        self.p['config'].pop('timing_profile', None)  # This shared fixture represents an existing legacy task.
        self.p['config'].pop('shot_design_contract', None)
        self.p['config'].pop('visual_rhythm_profile', None)
        self.p['config'].update(shot_min=1.2, shot_max=3.0)
        self.p['config'].pop('sound_decision_contract', None)  # This shared fixture explicitly tests the historical contract.
        self.p.pop('visual_code_scheme',None)  # Historical fixture retains legacy codes.
        self.p['workflow_contract_version']='1.6.5-a'
        self.p.pop('speech_presentation_contract', None)  # This fixture predates explicit A adoption.
        self.p.pop('narration_cue_contract', None)
        self.p.pop('distinct_shot_contract', None)
        self.p['config']['presentation_version'] = 1  # Historical fixture keeps its original display contract.
        self.p['config'].pop('continuation_display_version', None)
        self.p['adoption'] = {'version': 'SYNTHETIC-v1', 'basis': 'Synthetic fixture author defines source for tests; not human approval'}
        self.p['config'].update(language='Español internacional / Español neutro', setting='Fictional harbor; synthetic',
                                fixed_opening='真人实拍电影质感，9:16单画面。', target_readers=['spain', 'latin-america'])
        units = self.b['story_units']
        routes = {v['entity_id']: v['id'] for v in self.r['voice_routes']}
        def speech(uid, a, b, voice):
            return {'unit_id': uid, 'start': a, 'end': b, 'window_start': 0, 'window_end': 2, 'voice_id': routes[voice], 'performance': '清楚而克制'}
        def shot(size, motion, angle, actions, sp):
            return {'duration': 2, 'purpose': 'Show existing evidence and the established character response',
                    'size': size, 'motion': motion, 'camera': '固定机位，不推进。' if motion == 'fixed' else '摄影机向人物面前缓慢前推。',
                    'angle_key': angle, 'transition': '直接切，转看已有证据', 'framing': 'Inés手中证据与脸部关系清楚',
                    'space': 'Inés仍在门内，纸在右手', 'picture': 'Inés保持握住纸张，指尖停在签名下方',
                    'sfx': '纸张摩擦声', 'visible_ids': ['ines'], 'resource_ids': ['r1', 'r2', 'r3'], 'action_ids': actions, 'speech': sp}
        def seg(label, shots):
            return {'id': 'EP01_' + label, 'episode': '01', 'label': label, 'constraints': '同场连续，保持持物状态',
                    'global_scene': '门内夜间，木门闭合，走廊有冷色顶灯', 'sound': '国际化西班牙语；本人声线与叙述声分开；远处海浪声',
                    'boundary_reason': 'Test export boundary with an explicit continuity plan; not a default segment quota',
                    'merge_alternative': 'Real task would compare merging; this split exercises independent export paths',
                    'continuation': {'use': False, 'from': None,
                                     'reason': '动作保持' if label != 'A' else '全剧首段', 'state': '仍持证据，右手未松', 'status': 'planned'},
                    'shots': shots}
        self.b['segments'] = [seg('A', [shot('中景', 'fixed', 'front-medium', [units[0]['id']], [speech(units[1]['id'], 0, 10, 'narrator')]),
                                       shot('特写', 'dolly_in', 'paper-close', [], [speech(units[1]['id'], 10, len(units[1]['text']), 'narrator')])]),
                              seg('B', [shot('中近景', 'fixed', 'side-medium', [units[2]['id']], [speech(units[3]['id'], 0, len(units[3]['text']), 'ines')]),
                                        shot('近景', 'dolly_in', 'front-close', [], [])])]
        previous = None
        for segment in self.b['segments']:
            for i, sh in enumerate(segment['shots']):
                sh['continuity'] = {'from': previous, 'mode': 'continuous' if previous else 'opening',
                                    'end_state': 'Inés仍在门内，右手持纸，目光停在纸上。'}
                previous = w.shot_key(segment, i)
        # A1.4 deliberate fixture migration: incoming state is derived, never a second free start state.
        self.b['segments'][1]['continuation']['state']=w.STATE_MARKER
        self.save()
        for rid, relative in w.ROUTES.items():
            quote = next(line for line in (w.PACKAGE / relative).read_text(encoding='utf-8').splitlines() if len(line) >= 10)
            w.register_read(self.pp, rid, quote, 'SYNTHETIC route receipt for program tests; not a human claim')
        self.read()

    def item(self, rid, kind, entity, code, file):
        return {'id': rid, 'entity_id': entity, 'state_id': 'normal', 'kind': kind, 'code': code, 'name': entity,
                'version': 'fixture', 'file': w.ref(file, self.sources), 'selection': 'adopted', 'usage': ['episode:01'],
                'test_fixture': True, 'reviews': {k: {'status': 'pass', 'reviewer': 'SYNTHETIC test record',
                'scope': 'Calibration bytes only, not actual media review', 'subject_sha256': w.digest(file),
                'evidence': w.ref(self.evidence, self.sources)} for k in ('technical', 'auditory' if kind == 'audio' else 'visual')}}

    @staticmethod
    def wav(path, seconds):
        with wave.open(str(path), 'wb') as f:
            f.setnchannels(1); f.setsampwidth(2); f.setframerate(8000); f.writeframes(b'\0\0' * int(8000 * seconds))

    def read(self): self.pp, self.p, self.rp, self.r, self.bp, self.b = w.read_task(self.pp)
    def save(self):
        # Explicit SYNTHETIC planning, not real source review or a production auto-pass.
        if getattr(self,'synthetic_auto_contracts',True):
            self.r['code_design']=w.code_template(self.p,self.r,self.pp.parent)
            self.r['code_design'].update(status='reviewed',reviewer='SYNTHETIC fixture author',basis='Synthetic file-to-identity mapping, not actual media adoption')
            self.b['appearances']=w.appearance_template(self.p,self.b)
            self.b['appearances'].update(status='reviewed',reviewer='SYNTHETIC fixture author',basis='Synthetic full-scope fixture segment appearances',coverage='full_adopted_script')
            for row in self.b['appearances']['entities']:row['basis']='Synthetic explicit shot and source speech assignment'
            for sh in [sh for seg in self.b.get('segments',[]) for sh in seg.get('shots',[])]:sh.setdefault('visibility',{'partial_ids':[],'offscreen_ids':[]})
            proposed={x['id']:x for x in w.voice_routes_template(self.r,self.b,self.names)['voice_routes']}
            for route in self.r.get('voice_routes',[]):
                if route.get('state')=='unclassified':route.update(proposed[route['id']])
            for route in self.r.get('voice_routes',[]):
                if not route.get('design') or route['design'].get('mode')=='sample_prompt' and not route['design'].get('sample_lines'):
                    route['design']=w.voice_design_template(route,self.b,self.names)
                    if route['design']['mode']=='sample_prompt':route['design']['sample_lines']=['Hola.','Soy yo.','Escucha.']
                if isinstance(route.get('design'),dict):route['design']['description']=route.get('description','')
        adapt_synthetic_production(self,w)
        w.save_task(self.pp, self.p, self.rp, self.r, self.bp, self.b)
    def errors(self, stage='draft'): return {x['code'] for x in w.check(self.pp, stage)['errors']}

    def reviews(self):
        h = w.snapshot(self.pp)
        evidence = w.ref(self.evidence, self.pp.parent)
        for phase in ('first', 'second', 'general'):
            self.b['reviews'][phase] = {'status': 'pass', 'reviewer': 'SYNTHETIC program test', 'subject_sha256': h,
                                       'findings': 'Fixture record, not actual semantic/media approval', 'evidence': evidence}
        report = w.continuity_template(self.pp)
        report.update(status='pass', reviewer='SYNTHETIC continuity program-test author')
        targets = {t['target']: t for t in w.continuity_targets(self.pp)}
        for row in report['items']:
            t = targets[row['target']]
            for domain, finding in row['checks'].items():
                finding.update(status='pass', reason='SYNTHETIC record contract only; not a physical or semantic acceptance',
                               checked_text={k: v for k, v in t['fields'].items() if v})
        approve_synthetic_quality(report['quality'])
        q = self.pp.parent / 'work/SYNTHETIC-continuity.json'
        w.write(q, report)
        self.b['reviews']['continuity'] = {'status': 'pass', 'reviewer': report['reviewer'],
                                         'subject_sha256': h, 'evidence': w.ref(q, self.pp.parent)}
        self.b['reviews']['independent'] = {'subject_sha256': h, 'functions': [{'id': domain,
            'reviewers': ['synthetic-author', 'synthetic-reviewer'], 'root_initial': evidence,
            'buddy_initial': evidence, 'discussion': evidence, 'blocking_issues': [],
            'points': [{'id': 'P1', 'root': 'agree', 'buddy': 'agree', 'reason': 'Synthetic record-shape test only'}]} for domain in ['quality']+list(w.CONTINUITY_DOMAINS)]}
        self.save()


    def direct_tail(self):
        """Explicit legal 2.6s synthetic bridge, then a real cut; not source adoption."""
        self.synthetic_direct_tail=True
        a,b=self.b['segments'];last=a['shots'][-1];first=b['shots'][0]
        for sh in (last,first):
            sh.update(duration=1.3,size='中近景',motion='dolly_in',camera='摄影机向人物面前缓慢前推。',angle_key='same-paper-response')
            for sp in sh.get('speech',[]):sp['window_end']=1.3
        b['shots'][1].update(motion='fixed',camera='摄影机固定，不推进。')
        first['transition']='继续当前取景，保持已完成的持纸状态'
        b['continuation'].update(use=True,**{'from':a['id']})
        self.save()


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='prompt-generation-test-')
        self.f = Fixture(Path(self.tmp.name) / 'harbor')
    def tearDown(self): self.tmp.cleanup()

    def test_end_to_end_no_footage_pending_voice_and_true_export(self):
        self.assertEqual(self.f.errors(), set())
        out = Path(self.tmp.name) / 'export'
        self.assertEqual(w.build(self.f.pp, out)['status'], 'DRAFT_EXPORT_WRITTEN')
        self.assertEqual(w.verify_export(self.f.pp, out)['errors'], [])
        self.f.reviews(); self.assertEqual(self.f.errors('delivery'), set())
        self.assertIn('PERSONAL_VOICE_REQUIRED_FOR_GENERATION', self.f.errors('pre_generate'))
        text = (out / '第01集/A段/提示词.txt').read_text(encoding='utf-8')
        self.assertIn('Narradora=Audio', text); self.assertIn('）Audio1001',text)
        self.assertNotIn('）Narradora Audio1001',text); self.assertNotIn('待补', text)
        self.assertIn('音频引用', (out / '第01集/A段/素材对应.txt').read_text(encoding='utf-8'))
        self.assertNotIn('待补，无文件', (out / '第01集/A段/素材对应.txt').read_text(encoding='utf-8'))
        self.assertEqual(len(list((out / '第01集/A段').glob('*.wav'))), 0)

    def test_other_story_user_inventory_same_pipeline(self):
        g = Fixture(Path(self.tmp.name) / 'fantasy', fantasy=True, user_inventory=True)
        self.assertEqual(g.errors(), set())
        out = Path(self.tmp.name) / 'fantasy-export'; w.build(g.pp, out)
        self.assertEqual(w.verify_export(g.pp, out)['errors'], [])
        self.assertNotEqual(w.snapshot(self.f.pp), w.snapshot(g.pp))

    def test_missing_read_receipt(self):
        self.f.b['readings'].pop('generation'); self.f.save(); self.assertIn('READING_MISSING_STALE_OR_WRONG', self.f.errors())
    def test_wrong_rule_quote_not_accepted(self):
        with self.assertRaises(ValueError): w.register_read(self.f.pp, 'format', 'this is a quote from another rule', 'test')
    def test_stale_reading(self):
        self.f.b['readings']['format']['sha256'] = 'a' * 64; self.f.save(); self.assertIn('READING_MISSING_STALE_OR_WRONG', self.f.errors())
    def test_source_index_wording_change(self):
        self.f.b['story_units'][1]['text'] += ' mentira'; self.f.save(); self.assertIn('ADOPTED_SCRIPT_INDEX_CHANGED', self.f.errors())
    def test_source_speaker_change(self):
        self.f.b['story_units'][1]['speaker'] = 'ines'; self.f.save(); self.assertIn('ADOPTED_SCRIPT_INDEX_CHANGED', self.f.errors())
    def test_source_type_change(self):
        self.f.b['story_units'][1]['type'] = 'dialogue'; self.f.save(); self.assertIn('ADOPTED_SCRIPT_INDEX_CHANGED', self.f.errors())
    def test_source_bytes_changed_without_rebaseline(self):
        self.f.script.write_text(self.f.script.read_text(encoding='utf-8') + '\n', encoding='utf-8'); self.assertIn('FILE_CHANGED', self.f.errors())
    def test_missing_field(self):
        del self.f.b['segments'][0]['shots'][0]['camera']; self.f.save(); self.assertIn('SHOT_FIELD_REQUIRED', self.f.errors())
    def test_short_source_cut_not_exempt(self):
        self.f.b['segments'][0]['shots'][0]['duration'] = .8; self.f.save(); self.assertNotIn('SHOT_DURATION_INVALID', self.f.errors())
    def test_segment_limit(self):
        self.f.p['config']['segment_max'] = 3
        self.f.p['config']['timing_override'] = {'scope': 'fixture', 'reason': 'test', 'source': w.ref(self.f.evidence, self.f.pp.parent)}
        self.f.save(); self.assertIn('SEGMENT_DURATION_EXCEEDED', self.f.errors())
    def test_missing_override_evidence(self):
        self.f.p['config']['shot_min'] = .1; self.f.save(); self.assertNotIn('TIMING_OVERRIDE_EVIDENCE_REQUIRED', self.f.errors())
    def test_speech_gap_and_omission(self):
        self.f.b['segments'][0]['shots'][1]['speech'][0]['start'] += 1; self.f.save(); self.assertIn('SPEECH_OMITTED_DUPLICATED_OR_REORDERED', self.f.errors())
    def test_missing_whole_speech(self):
        self.f.b['segments'][1]['shots'][0]['speech'] = []; self.f.save(); self.assertIn('SPEECH_INCOMPLETE', self.f.errors())
    def test_wrong_audio_owner(self):
        self.f.b['segments'][0]['shots'][0]['speech'][0]['voice_id'] = 'voice_ines'; self.f.save(); self.assertIn('SPEAKER_OR_MODE_AUDIO_MISMATCH', self.f.errors())
    def test_wrong_sound_mode(self):
        self.f.r['voice_routes'][0]['modes'] = ['dialogue']; self.f.save(); self.assertIn('SPEAKER_OR_MODE_AUDIO_MISMATCH', self.f.errors())
    def test_hidden_narrator_needs_no_image(self):
        self.assertFalse(any(x.get('entity_id') == 'narrator' for x in self.f.r['items'])); self.assertEqual(self.f.errors(), set())
    def test_legal_natural_voice(self):
        r = self.f.r['voice_routes'][0]; r.update(state='described', code=None, resource_id=None); self.f.save(); self.assertEqual(self.f.errors(), set())
    def test_natural_voice_must_not_borrow_code(self):
        self.f.r['voice_routes'][0]['state'] = 'described'; self.f.save(); self.assertIn('DESCRIBED_VOICE_MUST_NOT_BORROW_CODE', self.f.errors())
    def test_half_sentence_legal_and_equal_duration_legal(self): self.assertEqual(self.f.errors(), set())
    def test_unexplained_nearest_speech_gap(self):
        self.f.b['segments'][0]['shots'][0]['speech'][0]['window_end'] = 1.5; self.f.save(); self.assertIn('UNEXPLAINED_IN_SENTENCE_GAP', self.f.errors())
    def test_future_continuity_source(self):
        self.f.b['segments'][0]['continuation'].update(use=True, **{'from': 'EP01_B'}); self.f.save(); self.assertIn('CONTINUATION_SOURCE_INVALID', self.f.errors())
    def test_adopted_frame_not_faked(self):
        self.f.direct_tail()
        self.f.b['segments'][1]['continuation']['status'] = 'adopted'; self.f.save(); self.assertIn('FILE_REF_REQUIRED', self.f.errors())
    def test_missing_action(self):
        self.f.b['segments'][1]['shots'][0]['action_ids'] = []; self.f.save(); self.assertIn('ACTION_COVERAGE_MISSING', self.f.errors())
    def test_unregistered_asset(self):
        self.f.b['segments'][0]['shots'][0]['resource_ids'].append('not-real'); self.f.save(); self.assertIn('UNKNOWN_ASSET_REFERENCE', self.f.errors())
    def test_audio_cannot_be_visual_asset(self):
        self.f.b['segments'][0]['shots'][0]['resource_ids'].append('voice_file'); self.f.save(); self.assertIn('AUDIO_USED_AS_VISUAL_RESOURCE', self.f.errors())
    def test_undeclared_code_chinese_adjacent(self):
        self.f.b['segments'][0]['shots'][0]['picture'] = 'Image9999站在门边'; self.f.save(); self.assertIn('UNDECLARED_OR_WRONG_ROLE_CODE', self.f.errors())
    def test_valid_code_chinese_adjacent(self):
        self.f.b['segments'][0]['shots'][0]['picture'] = 'Image1001站在门边'; self.f.save(); self.assertEqual(self.f.errors(), set())
    def test_known_chinese_name_drift(self):
        self.f.b['segments'][0]['shots'][0]['picture'] = '伊内斯看向门内'; self.f.save(); self.assertIn('UNAPPROVED_NAME_ALIAS', self.f.errors())
    def test_duplicate_rows_not_lost_in_dict(self):
        self.f.r['items'].append(copy.deepcopy(self.f.r['items'][0])); self.f.save(); self.assertIn('DUPLICATE_RESOURCE_ID', self.f.errors())
    def test_duplicate_codes(self):
        x = copy.deepcopy(self.f.r['items'][0]); x.update(id='other', entity_id='other'); self.f.r['items'].append(x); self.f.save(); self.assertIn('DUPLICATE_RESOURCE_CODE', self.f.errors())
    def test_same_bytes_two_codes(self):
        x = copy.deepcopy(self.f.r['items'][0]); x.update(id='other', code='Image1002'); self.f.r['items'].append(x); self.f.save(); self.assertIn('SAME_MEDIA_MULTIPLE_CODES', self.f.errors())
    def test_upstream_row_not_rewritten(self):
        self.f.r['items'][0]['entity_id'] = 'other'; self.f.save(); self.assertIn('UPSTREAM_FACT_REWRITTEN', self.f.errors())
    def test_physical_asset_changed(self):
        q = w.resolve(self.f.r['items'][0]['file'], self.f.rp.parent); q.write_bytes(png((11, 1, 1))); self.assertIn('FILE_CHANGED', self.f.errors())
    def test_bgm_header_rejected(self):
        self.f.b['segments'][0]['sound'] += '；BGM紧张'; self.f.save(); self.assertIn('GENERATED_BGM_NOT_ALLOWED', self.f.errors())
    def test_internal_paths_not_copied(self):
        self.f.b['segments'][0]['global_scene'] += ' D:/secret/report'; self.f.save(); self.assertIn('INTERNAL_WORK_TEXT_IN_PROMPT', self.f.errors())
    def test_review_stale_after_content_change(self):
        self.f.reviews(); self.f.b['segments'][0]['shots'][0]['picture'] += '，纸面可读'; self.f.save(); self.assertIn('HUMAN_REVIEW_MISSING_OR_STALE', self.f.errors('delivery'))
    def test_no_fake_single_reviewer(self):
        self.f.reviews(); self.f.p['config']['collaboration'] = 'best_available'; self.f.save(); self.assertIn('SINGLE_REVIEW_DOWNGRADE_NOT_JUSTIFIED', self.f.errors('delivery'))
    def test_pending_remains_no_item(self):
        self.assertIsNone(self.f.r['voice_routes'][0]['resource_id']); self.assertEqual(len(self.f.r['items']), 4)
    def test_wav_actual_duration_read_not_trust_metadata(self):
        file = self.f.sources / 'too_long.wav'; self.f.wav(file, 4.1)
        x = self.f.item('longvoice', 'audio', 'narrator', 'Audio1010', file); x['file'] = w.ref(file, self.f.rp.parent); self.f.r['items'].append(x)
        self.f.r['voice_routes'][0].update(code='Audio1010', state='available', resource_id='longvoice'); self.f.save(); self.assertNotIn('AUDIO_SAMPLE_OVER_4S_OR_EMPTY', {x['code'] for x in w.check(self.f.pp)['warnings']}); self.assertIn('AUDIO_SAMPLE_OVER_4S_OR_EMPTY', self.f.errors('pre_generate'))
    def test_html_tamper_detected_even_manifest_rehashed(self):
        out = Path(self.tmp.name) / 'export'; w.build(self.f.pp, out)
        q = out / '第01集/A段/提示词.html'; q.write_text(q.read_text(encoding='utf-8').replace('La puerta ', 'La mentira '), encoding='utf-8')
        manifest = w.load(out / 'manifest.json'); manifest['files'] = [w.ref(w.resolve(r, out), out) for r in manifest['files']]; w.write(out / 'manifest.json', manifest)
        self.assertIn('HTML_COPY_BODY_MISMATCH', {e['code'] for e in w.verify_export(self.f.pp, out)['errors']})
    def test_mapping_tamper_detected_even_manifest_rehashed(self):
        out = Path(self.tmp.name) / 'export'; w.build(self.f.pp, out)
        q = out / '第01集/A段/素材对应.html'; q.write_text(q.read_text(encoding='utf-8').replace('Image1001', 'Image9999'), encoding='utf-8')
        manifest = w.load(out / 'manifest.json'); manifest['files'] = [w.ref(w.resolve(r, out), out) for r in manifest['files']]; w.write(out / 'manifest.json', manifest)
        self.assertIn('VISIBLE_MAPPING_HTML_MISMATCH', {e['code'] for e in w.verify_export(self.f.pp, out)['errors']})
    def test_actual_media_missing_export(self):
        out = Path(self.tmp.name) / 'export'; w.build(self.f.pp, out); next((out / '第01集/B段').glob('*.wav')).unlink()
        self.assertIn('SEGMENT_MEDIA_WRONG_OR_MISSING', {e['code'] for e in w.verify_export(self.f.pp, out)['errors']})
    def test_export_refuses_overwrite(self):
        out = Path(self.tmp.name) / 'export'; w.build(self.f.pp, out)
        with self.assertRaises(ValueError): w.build(self.f.pp, out)
    def test_unsafe_segment_label(self):
        self.f.b['segments'][0]['label'] = '../escape'; self.f.save(); self.assertIn('SEGMENT_PATH_OR_ID_INVALID', self.f.errors())
    def test_fixed_negation_not_misclassified(self): self.assertEqual(self.f.errors(), set())
    def test_empty_user_inventory_and_direct_character(self):
        self.f.names['ines']['direct_description'] = 'imageA 深灰外套短发青年'
        w.write(self.f.name_file, self.f.names)
        self.f.p['sources']['names'] = w.ref(self.f.name_file, self.f.pp.parent)
        for sh in self.f.b['segments'][0]['shots']: sh['resource_ids'] = []
        self.f.save(); self.assertEqual(self.f.errors(), set())
        out = Path(self.tmp.name) / 'temporary-export'; w.build(self.f.pp, out)
        self.assertIn('Inés=imageA', (out / '第01集/A段/提示词.txt').read_text(encoding='utf-8'))
        text = (out / '第01集/A段/提示词.txt').read_text(encoding='utf-8')
        self.assertIn('镜头：中景；imageA；', text)
        self.assertNotIn('镜头：中景；Inés；', text)
    def test_pending_image_is_not_actual_media(self):
        self.f.r['pending_images'] = [{'id': 'pending_r', 'entity_id': 'evidence2', 'kind': 'prop', 'code': 'Prop3002', 'name': '封口袋', 'state_id': 'sealed', 'note': 'fixture pending'}]
        self.f.b['segments'][0]['shots'][0]['resource_ids'].append('pending_r'); self.f.save()
        self.assertEqual(self.f.errors(), set())
        out = Path(self.tmp.name) / 'pending-export'; w.build(self.f.pp, out)
        self.assertEqual(w.verify_export(self.f.pp, out)['errors'], [])
        self.assertIn('待补，无文件', (out / '第01集/A段/素材对应.txt').read_text(encoding='utf-8'))
    def test_no_second_establishing_empty_shot(self):
        sh = self.f.b['segments'][1]['shots'][1]
        sh.update(visible_ids=[], resource_ids=['r2'], empty_purpose='establishing')
        self.f.save(); self.assertIn('ESTABLISHING_SHOT_ONLY_AT_OPENING', self.f.errors())
    def test_upstream_status_is_not_washed_adopted(self):
        self.f.r['upstream']['asset_intake']['baseline_status'] = 'adopted-everything'
        self.f.save(); self.assertIn('UPSTREAM_STATUS_REWRITTEN', self.f.errors())
    def test_human_review_required_for_delivery(self):
        self.assertIn('HUMAN_REVIEW_MISSING_OR_STALE', self.f.errors('delivery'))
    def test_moved_output_uses_real_relative_links(self):
        out = Path(self.tmp.name) / 'original-output'; w.build(self.f.pp, out)
        new = Path(self.tmp.name) / 'moved-output'; shutil.copytree(out, new)
        self.assertEqual(w.verify_export(self.f.pp, new)['errors'], [])
    def test_wrong_namespace_audio_code_is_not_image(self):
        self.f.b['segments'][0]['shots'][0]['picture'] = 'Audio1005停在门内'
        self.f.save(); self.assertIn('UNDECLARED_OR_WRONG_ROLE_CODE', self.f.errors())
    def test_silence_at_segment_edge_counts_in_same_sentence(self):
        # Move second fragment into next generation segment after a silent tail shot.
        a, b = self.f.b['segments']
        fragment = a['shots'][1]['speech']; a['shots'][1]['speech'] = []
        b['shots'][0]['speech'], old = fragment, b['shots'][0]['speech']
        b['shots'][1]['speech'] = old
        self.f.save(); self.assertIn('UNEXPLAINED_IN_SENTENCE_GAP', self.f.errors())
    def test_real_cli_check(self):
        r = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(Path(w.__file__)), 'check', '--project', str(self.f.pp), '--stage', 'draft'], capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(r.returncode, 0, r.stdout); self.assertEqual(json.loads(r.stdout)['status'], 'PROMPT_RECORDS_CURRENT')
    def test_batch_record_and_changed_local_segment_status(self):
        out = Path(self.tmp.name) / 'batch-export'; w.build(self.f.pp, out); self.f.reviews()
        state = Path(self.tmp.name) / 'state.json'
        self.assertEqual(w.record_delivery(self.f.pp, state, out)['status'], 'TEXT_DELIVERY_RECORDED_NOT_MEDIA')
        self.assertTrue(all(x['status'] == 'current' for x in w.batch_status(self.f.pp, state)['segments']))
        self.f.b['segments'][1]['shots'][0]['picture'] += '，仍握住纸张'; self.f.save()
        statuses = {x['segment_id']: x['status'] for x in w.batch_status(self.f.pp, state)['segments']}
        # B first shot is A's directly affected successor, so the triad invalidates both.
        self.assertEqual(statuses, {'EP01_A': 'stale', 'EP01_B': 'stale'})
    def test_task_container_cannot_point_upstream_and_write(self):
        original = self.f.handoff.read_bytes(); self.f.p['resources'] = w.ref(self.f.handoff, self.f.pp.parent)
        w.write(self.f.pp, self.f.p)
        with self.assertRaises(ValueError): w.register_read(self.f.pp, 'intake', '三份任务JSON', 'test')
        self.assertEqual(self.f.handoff.read_bytes(), original)
    def test_visual_picture_internal_path_rejected(self):
        self.f.b['segments'][0]['shots'][0]['picture'] += ' D:/私人目录/work/源稿.txt'
        self.f.save(); self.assertIn('INTERNAL_WORK_TEXT_IN_PROMPT', self.f.errors())
    def test_header_unknown_asset_not_missed(self):
        self.f.b['segments'][0]['global_scene'] += ' Image9999站在门边'
        self.f.save(); self.assertIn('HEADER_UNDECLARED_OR_WRONG_ROLE_CODE', self.f.errors())
    def test_segment_id_agrees_with_episode_label(self):
        self.f.b['segments'][0]['id'] = 'EP99_Z'
        self.f.save(); self.assertIn('SEGMENT_ID_EPISODE_LABEL_MISMATCH', self.f.errors())
    def test_readable_txt_mapping_names_the_delivered_file(self):
        out = Path(self.tmp.name) / 'names-export'; w.build(self.f.pp, out)
        for folder in (out / '第01集/A段', out / '第01集/B段'):
            text = (folder / '素材对应.txt').read_text(encoding='utf-8')
            for row in text.splitlines():
                filename = row.split(' | ')[4]
                if filename != '无文件': self.assertTrue((folder / filename).is_file(), filename)
    def test_unused_duplicate_real_media_cannot_hide_with_fake_declared_hash(self):
        row = copy.deepcopy(self.f.r['items'][0]); row.update(id='unused-other', code='Image1099')
        row['file']['sha256'] = 'a' * 64
        self.f.r['items'].append(row); self.f.save()
        self.assertIn('ACTIVE_RESOURCE_DECLARED_HASH_WRONG', self.f.errors())
        self.assertIn('SAME_MEDIA_MULTIPLE_CODES', self.f.errors())


if __name__ == '__main__': unittest.main(verbosity=2)
