"""Synthetic source camera regression; this does not verify actual footage."""
import unittest
from test_remake_compose import RemakeCompose, pw, d

class UnknownSourceCamera(RemakeCompose):
    def test_source_transfer_preserves_legacy_nonempty_size_labels(self):
        for size in ('全身景', '眼部特写', '面部特写', '双人中景'):
            self.assertEqual(d.columns.camera_declaration_errors(
                {'size': size, 'motion': 'unknown'}, source=True), [])

    def test_unknown_source_can_compose(self):
        obs_path = pw.resolve(self.p['sources']['observations'], self.root)
        obs = pw.load(obs_path)
        obs.update(protocol='prompt-source-facts/1', project_id=self.p['project_id'])
        for index, (fact, event) in enumerate(zip(obs['items'], self.plan['scenes'][0]['events'])):
            fact.update(target='EP01_A/shot%02d' % (index + 1), reviewer='SYNTHETIC',
                        basis='SYNTHETIC control, no actual media', evidence_role='source_reference',
                        evidence=pw.ref(self.root/'synthetic-source.bin', self.root))
            camera = fact['source_camera']
            camera['motion'] = 'unknown'
            camera['camera'] = '画面主体与背景连续变化；物理设备运动未知。'
            for key in ('body', 'optics', 'time_mode'):
                camera['photography'][key] = None
                event['shots'][0]['photography'][key] = None
        pw.write(obs_path, obs)
        self.p['sources']['observations'] = pw.ref(obs_path, self.root)
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        result = d.compose(self.p, self.r, self.b, self.n, self.plan)
        self.assertEqual(result['segments'][0]['shots'][0]['motion'], 'unknown')

import copy
import tempfile
from pathlib import Path
from test_remake_routing import routed_fixture, refresh, w
from test_voice_video import sample
import voice_video

class UnknownSourceCheck(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='unknown-source-')
        self.addCleanup(self.temp.cleanup)
        self.f = routed_fixture(Path(self.temp.name)/'fixture')
        self.obs_path = w.resolve(self.f.p['sources']['observations'], self.f.pp.parent)
        self.shot = self.f.b['segments'][0]['shots'][0]
        obs = w.load(self.obs_path)
        fact = next(row for row in obs['items'] if row['id'] == self.shot['source_fact_id'])
        self.shot.update(motion='unknown', camera='主体与背景在连续画面中变化；设备运动未知。')
        self.shot['photography'].update(body=None, optics=None, time_mode=None)
        fact['source_camera'].update(motion='unknown', camera=self.shot['camera'])
        fact['source_camera']['photography'].update(body=None, optics=None, time_mode=None)
        w.write(self.obs_path, obs)
        self.f.p['sources']['observations'] = w.ref(self.obs_path, self.f.pp.parent)
        refresh(self.f)

    def test_compile_and_full_check_preserve_observed_description(self):
        self.assertEqual(self.f.errors(), set())
        files = w.compile_export(self.f.pp)
        self.assertIn('主体与背景在连续画面中变化', files['00_提示词.html']['text'])
        self.assertNotIn('【运镜层或方向待核】', files['00_提示词.html']['text'])
        project = copy.deepcopy(self.f.p)
        project.pop('_path', None)
        findings = d.columns.findings(project, self.f.r, self.f.b, root=self.f.pp.parent)
        self.assertNotIn('COLUMN_MOTION_UNKNOWN', {row['code'] for row in findings})

    def test_stale_and_forged_sources_rejected(self):
        self.obs_path.write_bytes(self.obs_path.read_bytes() + b'\n')
        self.assertTrue(self.f.errors())
        self.assertIn('COLUMN_MOTION_UNKNOWN', self.f.errors())

    def test_stale_map_and_forged_binding_rejected(self):
        self.shot['remake_binding']['source_fact_id'] = 'forged'
        refresh(self.f)
        self.assertIn('COLUMN_MOTION_UNKNOWN', self.f.errors())
        self.shot['remake_binding']['source_fact_id'] = self.shot['source_fact_id']
        refresh(self.f)
        self.f.source_map.write_bytes(self.f.source_map.read_bytes() + b'\n')
        self.assertIn('COLUMN_MOTION_UNKNOWN', self.f.errors())

    def test_missing_evidence_and_mismatched_target_rejected(self):
        original = w.load(self.obs_path)
        for change in ('evidence', 'target'):
            with self.subTest(change=change):
                obs = copy.deepcopy(original)
                fact = next(row for row in obs['items'] if row['id'] == self.shot['source_fact_id'])
                if change == 'evidence': fact['evidence'] = None
                else: fact['target'] = 'EP99_A/shot99'
                w.write(self.obs_path, obs)
                self.f.p['sources']['observations'] = w.ref(self.obs_path, self.f.pp.parent)
                refresh(self.f)
                self.assertIn('COLUMN_MOTION_UNKNOWN', self.f.errors())

    def test_unknown_values_independently_and_invalid_known_combinations(self):
        original = w.load(self.obs_path)
        for key in ('body', 'optics', 'time_mode'):
            with self.subTest(key=key):
                obs = copy.deepcopy(original)
                fact = next(row for row in obs['items'] if row['id'] == self.shot['source_fact_id'])
                photo = {'body': 'fixed', 'optics': 'none', 'time_mode': 'normal'}
                photo[key] = None
                self.shot['photography'].update(photo)
                fact['source_camera']['photography'].update(photo)
                w.write(self.obs_path, obs)
                self.f.p['sources']['observations'] = w.ref(self.obs_path, self.f.pp.parent)
                refresh(self.f)
                self.assertEqual(self.f.errors(), set())
        obs = copy.deepcopy(original)
        fact = next(row for row in obs['items'] if row['id'] == self.shot['source_fact_id'])
        photo = {'body': 'fixed', 'optics': 'dolly_zoom', 'time_mode': None}
        self.shot['photography'].update(photo)
        fact['source_camera']['photography'].update(photo)
        w.write(self.obs_path, obs)
        self.f.p['sources']['observations'] = w.ref(self.obs_path, self.f.pp.parent)
        refresh(self.f)
        self.assertIn('COLUMN_MOTION_LAYER_MISMATCH', self.f.errors())

    def test_inconsistent_known_values_rejected(self):
        self.shot['photography']['body'] = 'fixed'
        refresh(self.f)
        self.assertIn('REMAKE_SOURCE_PHOTOGRAPHY_CHANGED', self.f.errors())

    def test_normal_and_voice_sample_cannot_borrow_transfer(self):
        self.shot['remake_binding']['execution_mode'] = 'redesign'
        refresh(self.f)
        self.assertIn('COLUMN_MOTION_UNKNOWN', self.f.errors())
        project, names, route, resources, _ = sample()
        voice_shot = route['design']['video']['variants'][0]['shots'][0]
        voice_shot.update(motion='unknown', remake_binding={'execution_mode':'source_transfer'})
        voice_shot['photography'].update(body=None, optics=None, time_mode=None)
        codes = {row[0] for row in voice_video.findings(route, project, resources, names)}
        self.assertIn('COLUMN_MOTION_UNKNOWN', codes)
        self.assertIn('SHOT_CAMERA_DECLARATION_INVALID', codes)

from test_first_draft_cli import FirstDraftCliTests, synthetic_codes
from test_remake_compose import transfer_plan

class UnknownSourceChain(unittest.TestCase):
    setUp = FirstDraftCliTests.setUp
    save_plan = FirstDraftCliTests.save_plan
    command = FirstDraftCliTests.command

    def test_construct_compile_check_same_candidate(self):
        transfer_plan(self.root, self.p, self.b, self.plan)
        obs_path = pw.resolve(self.p['sources']['observations'], self.root)
        obs = pw.load(obs_path)
        obs.update(protocol='prompt-source-facts/1', project_id=self.p['project_id'])
        for i, (fact, event) in enumerate(zip(obs['items'], self.plan['scenes'][0]['events'])):
            fact.update(target='EP01_A/shot%02d' % (i+1), reviewer='SYNTHETIC',
                        basis='SYNTHETIC source for control only', evidence_role='source_reference',
                        evidence=pw.ref(self.root/'synthetic-source.bin', self.root),
                        visible_ids=event['shots'][0]['visible_ids'])
            camera = fact['source_camera']
            camera.update(motion='unknown', camera='主体与背景连续变化，设备运动未知。')
            for key in ('body', 'optics', 'time_mode'):
                camera['photography'][key] = None
                event['shots'][0]['photography'][key] = None
        pw.write(obs_path, obs)
        self.p['sources']['observations'] = pw.ref(obs_path, self.root)
        pw.write(self.root/'assets.json', {'protocol':'prompt-assets/1', 'items':[]})
        self.p['sources']['assets'] = pw.ref(self.root/'assets.json', self.root)
        self.r['upstream'] = {'provider':'user-inventory', 'native_binding_verified':False}
        synthetic_codes(self.p, self.r, self.root)
        pw.write(self.root/'resources.json', self.r)
        self.p['resources'] = pw.ref(self.root/'resources.json', self.root)
        pw.write(self.root/'project.json', self.p)
        self.plan['input_sha256'] = d.input_subject(self.p, self.r, self.b, self.n)
        self.save_plan()
        code, report = self.command()
        self.assertEqual(code, 0, report)
        candidate = pw.load(self.root/'candidate.json')
        pw.write(self.root/'batch.json', candidate)
        self.p['batch'] = pw.ref(self.root/'batch.json', self.root)
        pw.write(self.root/'project.json', self.p)
        files = pw.compile_export(self.root/'project.json')
        self.assertIn('主体与背景连续变化', files['00_提示词.html']['text'])
        from unittest.mock import patch
        with patch.object(d.columns, 'camera_declaration_errors', wraps=d.columns.camera_declaration_errors) as camera_check:
            checks = pw.check(self.root/'project.json', 'draft')
        print('SYNTHETIC_CHAIN_DECLARATION_CALLS:', camera_check.call_count)
        self.assertGreater(camera_check.call_count, 0, checks['errors'])
        codes = {item['code'] for item in checks['errors']}
        print('SYNTHETIC_CHAIN_REMAINING_ERRORS:', sorted(codes))
        print('SYNTHETIC_CHAIN_INPUT_ERROR:', [item for item in checks['errors'] if item['code'] == 'INPUT_UNREADABLE_OR_SCHEMA_INVALID'])
        self.assertFalse(codes & {'COLUMN_MOTION_UNKNOWN', 'SHOT_CAMERA_DECLARATION_INVALID',
                       'CAMERA_TIME_MODE_INVALID', 'REMAKE_SOURCE_MAP_INVALID',
                       'REMAKE_SOURCE_PHOTOGRAPHY_CHANGED'}, checks['errors'])
