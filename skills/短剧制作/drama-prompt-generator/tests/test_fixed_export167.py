"""Synthetic compiler/copy/byte regressions only; no real media or user acceptance."""
import copy
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import fixed_export as f
import shot_design


class FixedExport167(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='SYNTHETIC-fixed-export-')
        self.root = Path(self.tmp.name)
        self.pp = self.root / 'project.json'
        self.names = self.root / 'names.json'
        self.names.write_text(json.dumps({'person': {'name': 'Otra persona'}}), encoding='utf-8')
        self.project = {'project_id': 'synthetic-fixed-export', 'workflow_contract_version': '1.6.7-a', 'sources': {'names': {'path': 'names.json'}}}
        image = self.root / 'SYNTHETIC & %.png'
        image.write_bytes(b'SYNTHETIC image-not-an-actual-picture')
        self.image = image
        self.resources = {'voice_routes': [{'id': 'v', 'entity_id': 'person', 'state': 'described',
                                           'design': {'mode': 'description_only'}, 'description': '中音平稳'}]}
        self.batch = {'segments': []}
        for ep, label in [('03', 'A'), ('03', 'B'), ('12', 'A')]:
            self.batch['segments'].append({'id': 'EP%s_%s' % (ep, label), 'episode': ep, 'label': label,
                'continuation': {'use': False, 'reason': '新取景承接持纸状态', 'status': 'planned'},
                'shots': [{'duration': 2, 'photography': {'relation': 'cut'}, 'speech': [{'voice_id': 'v'}]}],
                'rows': [{'code': 'Image707', 'kind': 'character', 'resource_id': 'r', 'entity_id': 'person',
                          'file': {'path': image.name, 'sha256': self.digest(image)}, 'reference_role': 'visible'},
                         {'code': 'voiceA', 'kind': 'audio', 'entity_id': 'person', 'resource_id': None, 'file': None}]})
        self.api = SimpleNamespace(shot_design=shot_design, read_task=lambda _: (self.pp, copy.deepcopy(self.project), self.root/'resources.json', self.resources, self.root/'batch.json', self.batch),
            load=lambda p: json.loads(p.read_text(encoding='utf-8')), resolve=lambda ref, base: (base/ref['path']).resolve(),
            digest=self.digest, segment_rows=lambda p, r, b, s: copy.deepcopy(s['rows']), voice_prompt=lambda route: route['description'],
            single_segment=lambda entity, batch, names: True,
            effective_items=lambda resources: resources.get('items', []),
            render_segment=self.render, page=lambda title, body: '<!doctype html><meta charset="utf-8">'+body)

    @staticmethod
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    @staticmethod
    def render(project, resources, batch, seg):
        return seg['id'] + '\n延续画面：'+ ('计划尾帧；待核' if seg['continuation']['use'] else '不使用尾帧') + '\n画面：持纸 <抬头> & 停住。\n'

    def tearDown(self):
        self.tmp.cleanup()

    def write_export(self, files):
        out = self.root / 'delivery'
        for name, item in files.items():
            target = out/name
            target.parent.mkdir(parents=True, exist_ok=True)
            if item['kind'] == 'text':
                target.write_bytes(item['text'].encode('utf-8'))
            else:
                shutil.copyfile(item['source'], target)
        return out

    def test_single_html_episode_dedup_dynamic_count_and_exact_copy(self):
        files = f.compile_export(self.api, self.pp)
        self.assertEqual(len(files), 3)  # one HTML + same asset once in each of two episodes
        self.assertEqual([k for k in files if k.endswith('.html')], ['00_提示词.html'])
        body = files['00_提示词.html']['text']
        self.assertIn('SYNTHETIC%20%26%20%25.png', body)
        self.assertNotIn('第01集', body)
        out = self.write_export(files)
        self.assertEqual(f.verify_content(self.api, self.pp, out), [])
        for seg in self.batch['segments']:
            self.assertEqual(f.baseline_text(out, seg['id']), self.render(None, None, None, seg))
        self.assertIn('voiceA = 文字描述（无独立文件）', body)

    def execution_metadata(self, html_text):
        import re
        return [json.loads(x) for x in re.findall(
            r'<script type="application/json" id="episode-execution-\d+-data">(.*?)</script>',
            html_text, re.S)]

    def test_episode_copy_projection_keeps_scope_order_and_asset_selection(self):
        self.project['target_episodes'] = ['03']
        a, b, outside = self.batch['segments']
        self.batch['segments'] = [b, a, outside]
        a['rows'][0]['status'] = 'adopted'
        self.resources['items'] = [{'id': 'r', 'name': 'Inés con abrigo </script> & café'}]
        files = f.compile_export(self.api, self.pp)
        body = files['00_提示词.html']['text']
        data, = self.execution_metadata(body)
        self.assertEqual(data['episode'], '03')
        self.assertEqual([row['id'] for row in data['segments']], ['EP03_B', 'EP03_A'])
        self.assertIn('待选', data['segments'][0]['assets'][0])
        self.assertIn('已采用', data['segments'][1]['assets'][0])
        self.assertIn('Inés con abrigo </script> & café', data['segments'][1]['assets'][0])
        self.assertIn('第03集/图片/', data['segments'][1]['assets'][0])
        self.assertEqual(body.count('复制本集执行内容'), 1)
        self.assertEqual(body.count('画面：持纸 &lt;抬头&gt; &amp; 停住。'), 2)
        self.assertEqual(f.verify_content(self.api, self.pp, self.write_export(files)), [])

    def test_episode_vo_plan_uses_union_and_labels_missing_scope(self):
        self.project['target_episodes'] = ['03']
        a, b = self.batch['segments'][:2]
        self.batch['story_units'] = [
            {'id':'vo','type':'vo','episode':'03','speaker':'person','text':'Hola allí.'},
            {'id':'line','type':'dialogue','episode':'03','speaker':'person','text':'Ya.'}]
        a['shots'][0]['speech'] = [
            {'unit_id':'vo','voice_id':'v','start':0,'end':5,'window_start':.2,'window_end':.8},
            {'unit_id':'vo','voice_id':'v','start':5,'end':10,'window_start':.6,'window_end':1.0}]
        b['shots'][0]['speech'] = [
            {'unit_id':'line','voice_id':'v','start':0,'end':3,'window_start':0,'window_end':1.8}]
        def data():
            return self.execution_metadata(f.compile_export(self.api, self.pp)['00_提示词.html']['text'])[0]
        self.assertEqual(data()['planned'], '0.8 秒')
        self.assertEqual(data()['segments'][1]['planned'], '0 秒（未排旁白）')
        a['shots'][0]['speech'][1].pop('window_end')
        self.assertEqual(data()['segments'][0]['planned'], '未知（已知计划片段 0.6 秒）')
        self.assertEqual(data()['planned'], '未知（已知计划片段 0.6 秒）')
        a['shots'][0]['speech'][1]['window_end'] = 1.0
        self.batch['story_units'].append({'id':'unmapped','type':'vo','episode':'03','speaker':'person','text':'Otra frase.'})
        self.assertEqual(data()['planned'], '未知（已知计划片段 0.8 秒）')

    def test_temporary_description_and_true_missing_do_not_use_display_status(self):
        seg = self.batch['segments'][0]
        self.resources['pending_images'] = [dict(id='pending', kind='character', code='Image808', name='待补人物形象', file=None)]
        seg['rows'] += [dict(code='imageA', kind='character', resource_id=None, file=None, status='待补，错误展示字样'),
                        dict(code='Image808', kind='character', resource_id='pending', file=None, status='文字描述，无独立文件')]
        body = f.compile_export(self.api, self.pp)['00_提示词.html']['text']
        self.assertIn('imageA = 文字描述（无独立文件）', body)
        self.assertIn('Image808 = Image808_待补人物形象.png（待补）', body)

    def test_historical_only_is_not_a_file_dependency(self):
        self.batch['segments'][0]['rows'].append(dict(code='Image999', kind='character', reference_role='handoff', file={'path': 'missing.png'}))
        record = f.segment_record(self.api, self.pp, self.batch['segments'][0])
        self.assertNotIn('Image999', str(record))

    def test_planned_tail_does_not_copy_unadopted_frame(self):
        seg = self.batch['segments'][1]
        seg['continuation'].update(use=True, status='planned', frame={'path': self.image.name}, **{'from': 'EP03_A'})
        record = f.segment_record(self.api, self.pp, seg)
        self.assertEqual(record['continuation']['source'], '第03集 A段')
        self.assertEqual(record['continuation']['status'], '待生成')
        self.assertEqual(record['mapping'][-1]['state'], 'planned')
        self.assertEqual(len(record['media']), 1)
        body = f.compile_export(self.api, self.pp)['00_提示词.html']['text']
        self.assertNotIn('尾帧依赖 =', body)

    def test_adopted_tail_needs_real_file_and_source_hash(self):
        seg = self.batch['segments'][1]
        seg['continuation'].update(use=True, status='adopted', frame={'path': 'missing.png'}, **{'from': 'EP03_A'})
        record = f.segment_record(self.api, self.pp, seg)
        self.assertEqual(record['continuation']['status'], '待核')
        seg['continuation']['frame'] = {'path': self.image.name, 'sha256': self.digest(self.image)}
        record = f.segment_record(self.api, self.pp, seg)
        self.assertEqual(record['continuation']['status'], '待核')
        seg['continuation'].update(video=seg['continuation']['frame'], adoption_evidence=seg['continuation']['frame'])
        seg['continuation']['provenance'] = {'project_id': self.project['project_id'],
            'role': 'generated_adopted_tail', 'source_segment': 'EP03_A'}
        record = f.segment_record(self.api, self.pp, seg)
        self.assertEqual(record['continuation']['status'], '已采用')
        self.assertTrue(record['mapping'][-1]['file'])
        seg['continuation']['frame']['sha256'] = '0' * 64
        record = f.segment_record(self.api, self.pp, seg)
        self.assertEqual(record['continuation']['status'], '待核')
        self.assertIsNone(record['mapping'][-1]['file'])

    def test_single_segment_description_without_optional_design_does_not_demand_audio(self):
        self.resources['voice_routes'][0].pop('design')
        record = f.segment_record(self.api, self.pp, self.batch['segments'][0])
        self.assertEqual(record['mapping'][1]['state'], 'description')
        self.api.single_segment = lambda entity, batch, names: False
        record = f.segment_record(self.api, self.pp, self.batch['segments'][0])
        self.assertEqual(record['mapping'][1]['state'], 'reference')

    def test_present_audio_over_limit_or_without_listening_still_marks_generation_pending(self):
        seg = self.batch['segments'][0]
        seg['rows'][1].update(resource_id='audio', file=copy.deepcopy(seg['rows'][0]['file']))
        seg['rows'][1]['code'] = 'Audio707'
        self.resources['voice_routes'][0].update(state='available', resource_id='audio', code='Audio707')
        review = {'status': 'pass', 'subject_sha256': self.digest(self.image), 'reviewer': 'SYNTHETIC', 'scope': 'synthetic bytes only',
                  'evidence': {'path': self.image.name, 'sha256': self.digest(self.image)}}
        self.resources['items'] = [{'id': 'audio', 'kind': 'audio', 'selection': 'adopted', 'duration_seconds': 4.104,
                                    'reviews': {'technical': dict(review, probe={'tool': 'SYNTHETIC ffprobe', 'duration_seconds': 4.104}),
                                                'auditory': copy.deepcopy(review)}}]
        record = f.segment_record(self.api, self.pp, seg)
        self.assertFalse(record['mapping'][1]['generation_ready'])
        self.resources['items'][0]['duration_seconds'] = 4
        self.resources['items'][0]['reviews']['technical']['probe']['duration_seconds'] = 4
        self.assertFalse(f.segment_record(self.api, self.pp, seg)['mapping'][1]['generation_ready'], 'Text export does not probe or certify audio readiness')
        self.resources['items'][0]['reviews'].pop('auditory')
        self.assertFalse(f.segment_record(self.api, self.pp, seg)['mapping'][1]['generation_ready'])

    def test_real_wav_frames_override_false_duration_metadata_and_reject_bad_payload(self):
        source = self.root / 'SYNTHETIC.wav'
        for seconds in (4.0, 4.1, 0):
            with wave.open(str(source), 'wb') as audio:
                audio.setnchannels(1); audio.setsampwidth(2); audio.setframerate(8000)
                audio.writeframes(b'\0\0' * int(seconds * 8000))
            sha = self.digest(source)
            review = {'status': 'pass', 'subject_sha256': sha, 'reviewer': 'SYNTHETIC', 'scope': 'fixture only',
                      'evidence': {'path': source.name, 'sha256': sha}}
            item = {'kind': 'audio', 'selection': 'adopted', 'duration_seconds': 2.0,
                    'reviews': {'technical': copy.deepcopy(review), 'auditory': copy.deepcopy(review)}}
            self.assertEqual(f._asset_ready(self.api, item, source, sha, self.root), seconds == 4.0)
        for payload in (b'', b'corrupted WAV'):
            source.write_bytes(payload)
            sha = self.digest(source)
            for review in item['reviews'].values():
                review.update(subject_sha256=sha, evidence={'path': source.name, 'sha256': sha})
            self.assertFalse(f._asset_ready(self.api, item, source, sha, self.root))

    def test_nonwav_needs_current_probe_tool_evidence_and_matching_measurement(self):
        sha = self.digest(self.image)
        review = {'status': 'pass', 'subject_sha256': sha, 'reviewer': 'SYNTHETIC', 'scope': 'fixture only',
                  'evidence': {'path': self.image.name, 'sha256': sha}}
        item = {'kind': 'audio', 'selection': 'adopted', 'duration_seconds': 4,
                'reviews': {'technical': dict(review, probe={'tool': 'SYNTHETIC ffprobe', 'duration_seconds': 4}),
                            'auditory': copy.deepcopy(review)}}
        self.assertTrue(f._asset_ready(self.api, item, self.image, sha, self.root))
        cases = [lambda x: x['reviews']['technical'].pop('probe'),
                 lambda x: x['reviews']['technical']['probe'].update(tool=''),
                 lambda x: x['reviews']['technical']['probe'].update(duration_seconds=4.1),
                 lambda x: x['reviews']['technical']['probe'].update(duration_seconds=3.9),
                 lambda x: x['reviews']['auditory'].pop('evidence'),
                 lambda x: x['reviews']['technical']['evidence'].update(sha256='0'*64),
                 lambda x: x['reviews']['auditory'].pop('reviewer')]
        for mutate in cases:
            changed = copy.deepcopy(item)
            mutate(changed)
            self.assertFalse(f._asset_ready(self.api, changed, self.image, sha, self.root))

    def test_current_audio_uses_decoded_duration_and_preserves_old_limit(self):
        from voice_video import CONTRACT
        sha = self.digest(self.image)
        review = {'status': 'pass', 'subject_sha256': sha, 'reviewer': 'SYNTHETIC',
                  'scope': 'fixture only', 'evidence': {'path': self.image.name, 'sha256': sha}}
        probe = {'tool': 'SYNTHETIC probe', 'measurement': 'decoded_samples', 'samples': 441000,
                 'sample_rate': 44100, 'duration_seconds': 10}
        item = {'kind': 'audio', 'selection': 'adopted', 'duration_seconds': 10,
                'reviews': {'technical': dict(review, probe=probe), 'auditory': copy.deepcopy(review)}}
        self.assertFalse(f._asset_ready(self.api, item, self.image, sha, self.root))
        item['sample_contract'] = CONTRACT
        self.assertTrue(f._asset_ready(self.api, item, self.image, sha, self.root))
        probe['samples'] += 2000
        self.assertFalse(f._asset_ready(self.api, item, self.image, sha, self.root))
        item['duration_seconds'] = probe['duration_seconds'] = probe['samples'] / probe['sample_rate']
        self.assertFalse(f._asset_ready(self.api, item, self.image, sha, self.root))

    def test_external_fragment_and_file_corruption_are_detected_without_manifest(self):
        out = self.write_export(f.compile_export(self.api, self.pp))
        path = out/'00_提示词.html'
        body = path.read_text(encoding='utf-8')
        path.write_text(body + '<a href="#ghost">bad</a><a href="../names.json">escape</a>', encoding='utf-8')
        errors = {r['code'] for r in f.verify_content(self.api, self.pp, out)}
        self.assertTrue({'EXPORT_CANONICAL_TEXT_MISMATCH', 'HTML_FRAGMENT_INVALID', 'EXPORT_LOCAL_LINK_INVALID'} <= errors)
        path.write_bytes(body.encode('utf-8'))
        media = next(q for q in out.rglob('*.png'))
        media.write_bytes(b'CORRUPTED')
        self.assertIn('EXPORT_CANONICAL_MEDIA_MISMATCH', {r['code'] for r in f.verify_content(self.api, self.pp, out)})
        (out/'accidental-log.txt').write_text('not delivery', encoding='utf-8')
        self.assertIn('EXPORT_CANONICAL_FILE_SET_MISMATCH', {r['code'] for r in f.verify_content(self.api, self.pp, out)})

    def test_segment_record_changes_only_affected_segment(self):
        first, second = self.batch['segments'][:2]
        before = f.segment_record(self.api, self.pp, first)
        old = f.segment_record(self.api, self.pp, second)
        second['continuation']['reason'] = '只改后一段的判断'
        self.assertEqual(before, f.segment_record(self.api, self.pp, first))
        self.assertNotEqual(old['subject_sha256'], f.segment_record(self.api, self.pp, second)['subject_sha256'])

    def test_same_code_different_content_cannot_be_silently_renamed(self):
        other = self.root/'other.png'
        other.write_bytes(b'OTHER')
        self.batch['segments'][1]['rows'][0]['file'] = {'path': other.name, 'sha256': self.digest(other)}
        with self.assertRaisesRegex(ValueError, 'Same code'):
            f.compile_export(self.api, self.pp)

    def test_existing_task_api_integration_is_same_compiler_contract(self):
        from test_workflow import Fixture, w
        fixture = Fixture(self.root / 'actual-api-SYNTHETIC')
        fixture.p['workflow_contract_version'] = '1.6.7-a'
        fixture.save()
        files = f.compile_export(w, fixture.pp)
        out = self.write_export(files)
        self.assertEqual(f.verify_content(w, fixture.pp, out), [])
        fixture.p['_path'] = str(fixture.pp)
        for seg in fixture.b['segments']:
            record = f.segment_record(w, fixture.pp, seg)
            self.assertEqual(f.baseline_text(out, seg['id']), w.render_segment(fixture.p, fixture.r, fixture.b, seg))
            self.assertTrue(record['media'])


if __name__ == '__main__':
    unittest.main()
