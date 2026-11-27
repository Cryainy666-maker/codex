"""Synthetic stage/presence regressions; no actual listening or content approval."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_workflow167 import fixed_fixture
from test_workflow import w
import fixed_export as fx
import workflow_contract as contract


from test_voice_video import current_design, sample

class AudioStages(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='SYNTHETIC-audio-stages-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.f = fixed_fixture(self.root/'task')
        self.f.raw[0].update(title_zh='合成测试集名', title_es='Título sintético')
        self.f.raw[0]['scenes'][0]['heading_zh']='合成大厅 夜 内'
        for i, beat in enumerate(self.f.raw[0]['scenes'][0]['beats']):
            beat['zh']='合成测试中文对照'+str(i)
        for person in self.f.names.values():
            person['zh']='合成中文称谓'
        w.write(self.f.script,self.f.raw); w.write(self.f.name_file,self.f.names)
        self.f.p['sources']['script']=w.ref(self.f.script,self.f.pp.parent)
        self.f.p['sources']['names']=w.ref(self.f.name_file,self.f.pp.parent)
        from synthetic_intake import rebind_changed
        rebind_changed(self.f.p, self.f.pp.parent)
        self.f.b['story_units']=w.normalize_script(self.f.raw,self.f.names)
        self.f.save()
        self.f.synthetic_auto_contracts = False
        self.route = next(r for r in self.f.r['voice_routes'] if r['entity_id']=='ines')
        design = current_design(sample()[2]['design'])
        design.update(description=self.route['description'], sample_lines=['Hola.', 'Escucha.'])
        for shot in design['video']['variants'][0]['shots']:
            shot['photography']['subject_ids'] = ['ines']
        self.route['design'] = design
        self.f.save()
        self.item = next(r for r in self.f.r['items'] if r['kind']=='audio')
        self.audio = w.resolve(self.item['file'], self.f.rp.parent)

    def voice_prompt(self):
        return w.voice_prompt(self.route, self.f.p, self.f.r, self.f.names, variant=0)

    def without_sample(self, state):
        if self.audio.exists():
            self.audio.unlink()
        self.route.update(state=state, resource_id=None, code='Audio1005' if state=='pending' else None)
        self.f.save()

    def test_missing_audio_allows_text_delivery_build_verify_and_voice_copy(self):
        for state in ('pending', 'described'):
            with self.subTest(state=state):
                self.without_sample(state)
                self.f.reviews()  # Synthetic record-shape gates, never a semantic approval.
                self.assertEqual(w.check(self.f.pp, 'delivery')['errors'], [])
                out = self.root/'outputs'/state
                self.assertEqual(w.build(self.f.pp, out)['status'], 'DRAFT_EXPORT_WRITTEN')
                self.assertEqual(w.verify_export(self.f.pp, out)['errors'], [])
                result=w.record_delivery(self.f.pp,self.root/('state-'+state+'.json'),out)
                self.assertEqual(result['status'],'TEXT_DELIVERY_RECORDED_NOT_MEDIA',result)
                body = (out/'00_提示词.html').read_text(encoding='utf-8')
                parsed = fx._HTML(); parsed.feed(body)
                self.assertIn('本次生成目标：'+(('Audio1005 = ' if self.route.get('code') else '')+'Inés')+'；本人声音主样本，不朗读本行。\n'+self.voice_prompt(), parsed.pre.values())
                for segment in self.f.b['segments']:
                    self.assertEqual(parsed.pre['prompt-'+segment['id']], w.render_segment(
                        dict(self.f.p, _path=str(self.f.pp)), self.f.r, self.f.b, segment))
                self.assertEqual(list(out.rglob('*.wav')), [])
                self.assertIn('现行音色视频样片默认6秒', body)
                self.assertNotIn('素材待核，暂不可生成。', body)

    def test_source_with_no_audio_rows_can_finish_text_delivery(self):
        raw=w.load(self.f.handoff)
        raw['resources']['items']=[r for r in raw['resources']['items'] if r['kind']!='audio']
        w.write(self.f.handoff,raw)
        self.f.r['items'],self.f.r['upstream']=w.receive_assets(self.f.handoff,self.f.pp.parent,self.f.pid)
        self.f.p['sources']['assets']=w.ref(self.f.handoff,self.f.pp.parent)
        self.route.update(state='pending',code='Audio1005',resource_id=None)
        self.f.synthetic_auto_contracts=True; self.f.save(); self.f.synthetic_auto_contracts=False
        self.audio.unlink(); self.f.reviews()
        self.assertEqual(w.check(self.f.pp,'delivery')['errors'],[])
        out=self.root/'outputs'/'no-audio-source'
        self.assertEqual(w.build(self.f.pp,out)['status'],'DRAFT_EXPORT_WRITTEN')
        self.assertEqual(w.verify_export(self.f.pp,out)['errors'],[])
        self.assertEqual(list(out.rglob('*.wav')),[])
        parsed=fx._HTML(); parsed.feed((out/'00_提示词.html').read_text(encoding='utf-8'))
        self.assertIn('本次生成目标：Audio1005 = Inés；本人声音主样本，不朗读本行。\n'+self.voice_prompt(),parsed.pre.values())

    def test_missing_sample_is_only_a_media_generation_condition(self):
        self.without_sample('pending')
        self.assertEqual(w.check(self.f.pp, 'draft')['errors'], [])
        codes = {r['code'] for r in w.check(self.f.pp, 'pre_generate')['errors']}
        self.assertIn('PERSONAL_VOICE_REQUIRED_FOR_GENERATION', codes)
        record = fx.segment_record(w, self.f.pp, 'EP01_B')
        self.assertFalse(next(r for r in record['mapping'] if r['kind']=='audio')['generation_ready'])

    def test_missing_audio_does_not_excuse_an_incomplete_voice_prompt(self):
        self.without_sample('pending')
        self.route['design']['sample_lines'] = []
        self.f.save()
        self.assertIn('VOICE_DESIGN_TWO_OR_THREE_LINES', self.f.errors())

    def test_described_preview_does_not_query_or_copy_candidates(self):
        self.route.update(state='described', code=None, resource_id=None)
        self.f.save()
        before = copy.deepcopy(self.route)
        row = next(r for r in fx.segment_record(w, self.f.pp, 'EP01_B')['mapping'] if r['kind']=='audio')
        self.assertEqual(row['state'], 'reference')
        self.assertFalse(row['generation_ready'])
        self.assertIsNone(row['resource_id']); self.assertIsNone(row['file'])
        files = w.compile_export(self.f.pp)
        self.assertNotIn(self.audio.name, files['00_提示词.html']['text'])
        self.assertFalse(any('/音频/' in name for name in files))
        self.assertEqual(self.route, before)

    def test_multiple_or_rejected_candidates_are_facts_not_an_automatic_choice(self):
        self.route.update(state='described', code=None, resource_id=None)
        other = copy.deepcopy(self.item)
        extra = self.audio.with_name('other.wav'); self.f.wav(extra, 1.5)
        other.update(id='other-candidate', code='Audio1999', selection='rejected', file=w.ref(extra,self.f.rp.parent))
        self.f.r['items'].append(other); self.f.save()
        rows=contract.existing_voice_files(self.route,self.f.r,self.f.rp.parent)
        self.assertEqual({r['id'] for r in rows},{'voice_file','other-candidate'})
        with mock.patch.object(w,'existing_voice_files',side_effect=AssertionError('text queried candidate files')):
            row=next(r for r in fx.segment_record(w,self.f.pp,'EP01_B')['mapping'] if r['kind']=='audio')
        self.assertEqual(row['state'],'reference'); self.assertFalse(row['generation_ready'])
        self.assertIsNone(row['resource_id']); self.assertIsNone(row['file'])
        self.route['code']='Audio1005'
        self.assertEqual([r['id'] for r in contract.existing_voice_files(self.route,self.f.r,self.f.rp.parent)],['voice_file'])

    def test_multiple_known_codes_allocate_text_reference_without_selecting_media(self):
        extra=self.audio.with_name('other-code.wav'); self.f.wav(extra,1.5)
        other=copy.deepcopy(self.item)
        other.update(id='other-code',code='Audio1999',selection='candidate',file=w.ref(extra,self.f.rp.parent))
        self.f.r['items'].append(other)
        self.route.update(state='unclassified',code=None,resource_id=None)
        proposal=next(r for r in contract.voice_routes_template(self.f.r,self.f.b,self.f.names)['voice_routes'] if r['entity_id']=='ines')
        self.assertEqual((proposal['state'],proposal['resource_id']),('pending',None))
        self.assertRegex(proposal['code'],r'^Audio\d+$'); self.assertNotIn(proposal['code'],('Audio1005','Audio1999'))
        proposal['design']['sample_lines']=['Hola.','Soy yo.']
        self.route.update(proposal); self.f.save(); self.f.reviews()
        self.assertEqual(w.check(self.f.pp,'delivery')['errors'],[])
        out=self.root/'outputs'/'multi-code'
        self.assertEqual(w.build(self.f.pp,out)['status'],'DRAFT_EXPORT_WRITTEN')
        self.assertEqual(w.verify_export(self.f.pp,out)['errors'],[])
        self.assertIsNone(self.route['resource_id'])
        row=next(r for r in fx.segment_record(w,self.f.pp,'EP01_B')['mapping'] if r['kind']=='audio')
        self.assertEqual(row['state'],'reference'); self.assertFalse(row['generation_ready'])

    def test_single_segment_voice_keeps_description_and_needs_no_personal_sample(self):
        self.route.update(state='described', code=None, resource_id=None)
        self.f.save()
        self.f.p['_path']=str(self.f.pp)
        with mock.patch.object(w, 'single_segment', return_value=True):
            rows=w.segment_rows(self.f.p,self.f.r,self.f.b,self.f.b['segments'][1])
            voice=next(r for r in rows if r['kind']=='audio')
            self.assertEqual(voice['existing_filenames'], [])
            self.assertIsNone(voice['resource_id']); self.assertIsNone(voice['file'])

    def test_unselected_candidate_bytes_presence_and_pool_do_not_invalidate_text_scope(self):
        self.route.update(state='described',code=None,resource_id=None); self.f.save()
        before=[w.snapshot(self.f.pp,'EP01_B'),w.snapshot(self.f.pp)]
        original=self.audio.read_bytes(); self.audio.unlink()
        self.assertEqual([w.snapshot(self.f.pp,'EP01_B'),w.snapshot(self.f.pp)],before)
        self.audio.write_bytes(original+b'changed bytes')
        self.assertEqual([w.snapshot(self.f.pp,'EP01_B'),w.snapshot(self.f.pp)],before)
        self.audio.write_bytes(original)
        other=copy.deepcopy(self.item); other.update(id='unselected-other',code='Audio1999')
        self.f.r['items'].append(other); self.f.save()
        self.assertEqual([w.snapshot(self.f.pp,'EP01_B'),w.snapshot(self.f.pp)],before)
        self.route['description']='本人的新文字声色'; self.f.save()
        self.assertNotEqual(w.snapshot(self.f.pp,'EP01_B'),before[0])

    def test_missing_file_does_not_change_rebased_source_facts(self):
        original,_=w.receive_assets(self.f.handoff,self.f.pp.parent,self.f.pid)
        content=self.audio.read_bytes(); self.audio.unlink()
        missing,_=w.receive_assets(self.f.handoff,self.f.pp.parent,self.f.pid)
        self.assertEqual(missing,original)
        self.audio.write_bytes(content)
        restored,_=w.receive_assets(self.f.handoff,self.f.pp.parent,self.f.pid)
        self.assertEqual(restored,original)

    def test_legacy_absolute_reference_is_equal_only_for_same_target_and_hash(self):
        expected,upstream=w.receive_assets(self.f.handoff,self.f.pp.parent,self.f.pid)
        legacy=copy.deepcopy(self.f.r)
        audio=next(r for r in legacy['items'] if r['kind']=='audio')
        audio['file']['path']=str(self.audio)
        args=(self.f.p,legacy,expected,upstream,self.f.pp.parent)
        self.assertEqual(w.upstream_fact_errors(*args),[])
        audio['file']['path']=str(self.audio.with_name('different.wav'))
        self.assertIn(('UPSTREAM_FACT_REWRITTEN','voice_file'),w.upstream_fact_errors(*args))
        audio['file']['path']=str(self.audio); audio['file']['sha256']='0'*64
        self.assertIn(('UPSTREAM_FACT_REWRITTEN','voice_file'),w.upstream_fact_errors(*args))


if __name__=='__main__':
    unittest.main()
