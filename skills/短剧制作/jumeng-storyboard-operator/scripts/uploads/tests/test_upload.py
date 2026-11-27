import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import struct
import zlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import upload_assets as app
from dreama_http import BusinessError, Client, ConflictError, TransportError, multipart

def png_bytes(width=1, height=1):
    def chunk(kind, payload):
        return (struct.pack('>I', len(payload)) + kind + payload
                + struct.pack('>I', zlib.crc32(kind + payload) & 0xffffffff))
    return (b'\x89PNG\r\n\x1a\n'
            + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress((b'\x00' + b'\x80' * (width * 3)) * height))
            + chunk(b'IEND', b''))


PNG = png_bytes()
JPEG = base64.b64decode(
    '/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAAJABADASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwAooooA/9k='
)
WIDE_JPEG = base64.b64decode(
    '/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAABAAMDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwAooooA/9k='
)


class FakeClient:
    def __init__(self, failure=None, remote=None):
        self.uploads = []
        self.creates = []
        self.failure = failure
        self.on_create = None
        self.remote = remote
        self.checks = 0

    def find_asset(self, *args):
        self.checks += 1
        return self.remote

    def upload(self, data, suffix):
        self.uploads.append((data, suffix))
        return 'https://jzinnovation.jxbaobian.cn/resourceBucket/image/test.png'

    def create(self, payload):
        self.creates.append(payload)
        if self.on_create:
            self.on_create()
        if self.failure:
            raise self.failure
        self.remote = {'assetId': 123, 'imageIds': [456],
                       'url': 'https://jzinnovation.jxbaobian.cn/resourceBucket/image/test.png'}
        return {'characterId': 123, 'imageIds': [456]}


class UploadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root / '图片'
        self.source.mkdir()
        self.image = self.source / '原创人物.png'
        self.image.write_bytes(PNG)
        self.config_path = self.root / 'config.json'
        self.config_data = {
            'project_id': 42, 'series_id': 7, 'asset_type': 'character',
            'source_dir': '图片', 'model_eid': 'confirmed-model',
            'proportion': '16:9', 'use_system_proxy': False,
        }
        self.write_config()

    def tearDown(self):
        self.tmp.cleanup()

    def write_config(self):
        self.config_path.write_text(json.dumps(self.config_data), encoding='utf-8-sig')

    def context(self):
        cfg = app.load_config(self.config_path)
        return cfg, app.plan(cfg), app.Receipt(self.root / 'receipt.json', cfg)

    def test_config_resolves_relative_source_and_bom(self):
        cfg = app.load_config(self.config_path)
        self.assertEqual(cfg.source_dir, self.source)
        self.assertEqual(cfg.asset_type, 1)

    def test_invalid_or_secret_config_fails_closed(self):
        for key, value in [('project_id', 0), ('series_id', True),
                           ('asset_type', 'unknown'), ('model_eid', '填写模型EID'),
                           ('token', 'not-a-real-credential')]:
            with self.subTest(key=key):
                original = self.config_data.copy()
                self.config_data[key] = value
                self.write_config()
                with self.assertRaises(app.ConfigError):
                    app.load_config(self.config_path)
                self.config_data = original

    def test_original_bytes_hash_and_name_are_preserved(self):
        cfg, assets, _ = self.context()
        self.assertEqual(len(assets), 1)
        self.assertEqual(assets[0].name, '原创人物')
        self.assertEqual(assets[0].sha256, hashlib.sha256(PNG).hexdigest())
        client = FakeClient()
        app.run_batch(cfg, assets, app.Receipt(self.root / 'r.json', cfg), client)
        self.assertEqual(client.uploads[0][0], PNG)
        self.assertEqual(self.image.read_bytes(), PNG)

    def test_disguised_video_and_duplicate_names_are_rejected(self):
        self.image.write_bytes(b'not-an-image')
        with self.assertRaises(app.ConfigError):
            app.plan(app.load_config(self.config_path))
        self.image.write_bytes(PNG)
        (self.source / '原创人物.jpg').write_bytes(JPEG)
        with self.assertRaises(app.ConfigError):
            app.plan(app.load_config(self.config_path))

    def test_no_images_is_not_a_success(self):
        self.image.unlink()
        with self.assertRaises(app.ConfigError):
            app.plan(app.load_config(self.config_path))

    def test_card_payload_uses_confirmed_api_fields(self):
        cfg, assets, _ = self.context()
        payload = app.make_payload(cfg, assets[0], 'https://example.invalid/a.png')
        self.assertEqual(payload['projectId'], 42)
        self.assertEqual(payload['seriesId'], 7)
        self.assertEqual(payload['type'], 1)
        self.assertEqual(payload['name'], '原创人物')
        self.assertEqual(payload['images'][0]['resourceUrl'], ['https://example.invalid/a.png'])
        self.assertEqual(payload['images'][0]['isMain'], 1)
        self.assertEqual(payload['images'][0]['useModel'], 'confirmed-model')

    def test_actual_png_ratio_accepts_inclusive_boundaries(self):
        for width, height in ((2, 5), (5, 2), (16, 9), (1, 1)):
            with self.subTest(size=(width, height)):
                self.image.write_bytes(png_bytes(width, height))
                self.assertEqual(app.check_image_geometry(self.image.read_bytes(), '.png'), (width, height))
                self.assertEqual(len(app.plan(app.load_config(self.config_path))), 1)

    def test_actual_ratio_rejects_3_to_1_and_both_outside_boundaries(self):
        for width, height in ((2172, 724), (251, 100), (39, 100), (0, 1)):
            with self.subTest(size=(width, height)):
                self.image.write_bytes(png_bytes(width, height))
                with self.assertRaisesRegex(app.ConfigError, '0.4'):
                    app.plan(app.load_config(self.config_path))
                with patch.object(app, 'Client', side_effect=AssertionError('network forbidden')), \
                        patch.object(app.getpass, 'getpass', side_effect=AssertionError('credential forbidden')):
                    self.assertEqual(app.main(['--config', str(self.config_path), '--yes']), 2)

    def test_real_jpeg_dimensions_are_checked(self):
        self.image.unlink()
        for suffix in ('.jpg', '.jpeg'):
            path = self.source / ('人物' + suffix)
            path.write_bytes(JPEG)
            self.assertEqual(app.check_image_geometry(JPEG, suffix), (16, 9))
            self.assertEqual(len(app.plan(app.load_config(self.config_path))), 1)
            path.write_bytes(WIDE_JPEG)
            with self.assertRaisesRegex(app.ConfigError, '3×1'):
                app.plan(app.load_config(self.config_path))
            path.unlink()

    def test_short_or_corrupt_png_and_jpeg_stop_before_network(self):
        corrupt_png = bytearray(PNG)
        corrupt_png[16] ^= 1
        samples = [(b'\x89PNG\r\n\x1a\n', '.png'),
                   (PNG[:32], '.png'), (PNG[:-1], '.png'), (bytes(corrupt_png), '.png'),
                   (b'\xff\xd8\xfftest\xff\xd9', '.jpg'), (JPEG[:30], '.jpg'), (JPEG[:-1], '.jpg')]
        self.image.unlink()
        for data, suffix in samples:
            with self.subTest(suffix=suffix, size=len(data)):
                path = self.source / ('坏图' + suffix)
                path.write_bytes(data)
                with self.assertRaises(app.ConfigError):
                    app.plan(app.load_config(self.config_path))
                with patch.object(app, 'Client', side_effect=AssertionError('network forbidden')), \
                        patch.object(app.getpass, 'getpass', side_effect=AssertionError('credential forbidden')):
                    self.assertEqual(app.main(['--config', str(self.config_path), '--yes']), 2)
                path.unlink()

    def test_execution_rechecks_dimensions_when_preview_is_bypassed(self):
        cfg = app.load_config(self.config_path)
        for data in (png_bytes(2172, 724), b'\x89PNG\r\n\x1a\n'):
            for previous in (None, 'unknown'):
                with self.subTest(previous=previous, size=len(data)):
                    self.image.write_bytes(data)
                    digest = hashlib.sha256(data).hexdigest()
                    asset = app.Asset(self.image, self.image.stem, digest, digest)
                    receipt = app.Receipt(self.root / 'execution.json', cfg)
                    receipt.items = {} if previous is None else {asset.key: {'state': previous}}
                    client = FakeClient(remote={'assetId': 123, 'imageIds': [456]})
                    stats = app.run_batch(cfg, [asset], receipt, client)
                    self.assertEqual(stats['blocked' if previous is None else 'unknown'], 1)
                    self.assertEqual(client.checks, 0)
                    self.assertEqual(client.uploads + client.creates, [])

    def test_previewed_source_changed_to_bad_ratio_is_not_uploaded(self):
        cfg, assets, receipt = self.context()
        self.image.write_bytes(png_bytes(2172, 724))
        client = FakeClient()
        self.assertEqual(app.run_batch(cfg, assets, receipt, client)['failed'], 1)
        self.assertEqual(client.checks, 0)
        self.assertEqual(client.uploads + client.creates, [])

    def test_success_receipt_resumes_without_duplicate(self):
        cfg, assets, receipt = self.context()
        first = FakeClient()
        stats = app.run_batch(cfg, assets, receipt, first)
        self.assertEqual(stats['done'], 1)
        stored = json.loads(receipt.path.read_text(encoding='utf-8'))
        self.assertEqual(stored['items'][assets[0].key]['assetId'], 123)
        second = FakeClient(remote=first.remote)
        stats = app.run_batch(cfg, assets, app.Receipt(receipt.path, cfg), second)
        self.assertEqual(stats['skipped'], 1)
        self.assertEqual(second.uploads, [])
        self.assertEqual(second.creates, [])
        self.assertEqual(second.checks, 1)

    def test_receipt_is_scoped_and_corrupt_receipt_is_not_ignored(self):
        cfg, assets, receipt = self.context()
        app.run_batch(cfg, assets, receipt, FakeClient())
        self.config_data['project_id'] = 43
        self.write_config()
        with self.assertRaises(app.ConfigError):
            app.Receipt(receipt.path, app.load_config(self.config_path))
        receipt.path.write_text('{broken', encoding='utf-8')
        with self.assertRaises(app.ConfigError):
            app.Receipt(receipt.path, cfg)

    def test_business_rejection_is_recorded_without_retrying_create(self):
        cfg, assets, receipt = self.context()
        client = FakeClient(BusinessError('10'))
        stats = app.run_batch(cfg, assets, receipt, client)
        self.assertEqual(stats['failed'], 1)
        self.assertEqual(len(client.creates), 1)
        self.assertEqual(receipt.items[assets[0].key]['state'], 'failed')
        recovered = FakeClient()
        app.run_batch(cfg, assets, app.Receipt(receipt.path, cfg), recovered)
        self.assertEqual(recovered.uploads, [])
        self.assertEqual(len(recovered.creates), 1)

    def test_unknown_create_is_never_automatically_repeated(self):
        cfg, assets, receipt = self.context()
        client = FakeClient(TransportError('network'))
        stats = app.run_batch(cfg, assets, receipt, client)
        self.assertEqual(stats['unknown'], 1)
        retry = FakeClient()
        stats = app.run_batch(cfg, assets, app.Receipt(receipt.path, cfg), retry)
        self.assertEqual(stats['unknown'], 1)
        self.assertEqual(retry.creates, [])
        self.assertEqual(retry.uploads, [])

    def test_receipt_is_persisted_before_create_and_contains_no_credentials(self):
        cfg, assets, receipt = self.context()
        client = FakeClient()
        def check_before():
            saved = json.loads(receipt.path.read_text(encoding='utf-8'))
            item = saved['items'][assets[0].key]
            self.assertEqual(item['state'], 'creating')
            self.assertTrue(item['url'].startswith('https://'))
        client.on_create = check_before
        app.run_batch(cfg, assets, receipt, client)
        serialized = receipt.path.read_text(encoding='utf-8').lower()
        self.assertNotIn('authorization', serialized)
        self.assertNotIn('token', serialized)

    def test_missing_result_ids_are_unknown_not_done(self):
        cfg, assets, receipt = self.context()
        client = FakeClient()
        client.create = lambda _: {'characterId': None, 'imageIds': []}
        stats = app.run_batch(cfg, assets, receipt, client)
        self.assertEqual(stats['unknown'], 1)

    def test_null_image_id_is_unknown_not_done(self):
        cfg, assets, receipt = self.context()
        client = FakeClient()
        client.create = lambda _: {'characterId': 123, 'imageIds': [None]}
        stats = app.run_batch(cfg, assets, receipt, client)
        self.assertEqual(stats['unknown'], 1)

    def test_done_receipt_without_valid_ids_cannot_skip_upload(self):
        cfg, assets, receipt = self.context()
        receipt.items[assets[0].key] = {'state': 'done', 'assetId': 123, 'imageIds': [None]}
        receipt.save()
        with self.assertRaises(app.ConfigError):
            app.Receipt(receipt.path, cfg)

    def test_process_lock_rejects_overlapping_run(self):
        path = self.root / 'run.lock'
        with app.run_lock(path):
            with self.assertRaises(app.ConfigError):
                with app.run_lock(path):
                    self.fail('lock did not prevent overlap')

    def test_changed_source_is_detected_before_network(self):
        cfg, assets, receipt = self.context()
        self.image.write_bytes(PNG + b'changed')
        client = FakeClient()
        stats = app.run_batch(cfg, assets, receipt, client)
        self.assertEqual(stats['failed'], 1)
        self.assertEqual(client.uploads, [])

    def test_default_and_dry_run_do_not_request_token_or_network(self):
        for flags in [[], ['--dry-run'], ['--yes', '--dry-run']]:
            with patch.object(app, 'Client', side_effect=AssertionError('network forbidden')), \
                    patch.object(app.getpass, 'getpass', side_effect=AssertionError('credential forbidden')):
                self.assertEqual(app.main(['--config', str(self.config_path)] + flags), 0)

    def test_interactive_cancel_never_requests_credentials(self):
        with patch('builtins.input', return_value='cancel'), \
                patch.object(app.getpass, 'getpass', side_effect=AssertionError('credential forbidden')):
            self.assertEqual(app.main(['--config', str(self.config_path), '--interactive']), 0)

    def test_unsafe_unmasked_credential_input_fails_closed(self):
        with patch.dict(os.environ, {'DREAMA_TOKEN': ''}), \
                patch.object(app.sys.stdin, 'isatty', return_value=True), \
                patch.object(app.getpass, 'getpass', side_effect=app.getpass.GetPassWarning('no hidden input')), \
                patch.object(app, 'Client', side_effect=AssertionError('network forbidden')):
            self.assertEqual(app.main(['--config', str(self.config_path), '--yes']), 2)

    def test_state_dir_is_project_relative_and_optional(self):
        self.config_data['state_dir'] = 'shared-state'
        self.write_config()
        self.assertEqual(app.load_config(self.config_path).state_dir, self.root / 'shared-state')

    def test_local_same_bytes_different_names_are_blocked(self):
        (self.source / '另一个名字.png').write_bytes(PNG)
        with self.assertRaises(app.ConfigError):
            self.context()

    def test_lost_receipt_reuses_verified_remote_without_upload(self):
        cfg, assets, receipt = self.context()
        client = FakeClient(remote={'assetId': 321, 'imageIds': [654], 'url': 'https://example.invalid/unused'})
        result = app.run_batch(cfg, assets, receipt, client)
        self.assertEqual(result['reused'], 1)
        self.assertEqual(client.uploads + client.creates, [])
        self.assertEqual(receipt.items[assets[0].key]['assetId'], 321)

    def test_remote_conflict_blocks_new_card(self):
        cfg, assets, receipt = self.context()
        client = FakeClient()
        client.find_asset = lambda *args: (_ for _ in ()).throw(ConflictError('conflict'))
        result = app.run_batch(cfg, assets, receipt, client)
        self.assertEqual(result['blocked'], 1)
        self.assertEqual(client.uploads + client.creates, [])

    def test_unknown_write_recovers_from_remote(self):
        cfg, assets, receipt = self.context()
        app.run_batch(cfg, assets, receipt, FakeClient(TransportError('timeout')))
        client = FakeClient(remote={'assetId': 123, 'imageIds': [456], 'url': 'https://example.invalid/unused'})
        result = app.run_batch(cfg, assets, receipt, client)
        self.assertEqual(result['reused'], 1)
        self.assertEqual(client.creates + client.uploads, [])

    def test_unknown_query_failure_does_not_make_create_retryable(self):
        cfg, assets, receipt = self.context()
        receipt.items[assets[0].key] = {'state': 'unknown'}
        client = FakeClient()
        client.find_asset = lambda *args: (_ for _ in ()).throw(TransportError('query failed'))
        self.assertEqual(app.run_batch(cfg, assets, receipt, client)['unknown'], 1)
        self.assertEqual(receipt.items[assets[0].key]['state'], 'unknown')
        self.assertEqual(client.creates, [])

    def test_stale_done_is_never_a_permission_to_create_again(self):
        cfg, assets, receipt = self.context()
        app.run_batch(cfg, assets, receipt, FakeClient())
        client = FakeClient()
        result = app.run_batch(cfg, assets, receipt, client)
        self.assertEqual(result['unknown'], 1)
        self.assertEqual(client.creates + client.uploads, [])

    def test_renaming_or_changing_content_cannot_bypass_prior_write(self):
        for state in ('unknown','done'):
            for change in ('rename','content'):
                with self.subTest(state=state,change=change):
                    cfg,assets,_=self.context()
                    receipt=app.Receipt(self.root/(state+change+'.json'),cfg)
                    receipt.items[assets[0].key]={'state':state,'name':assets[0].name,
                        'sha256':assets[0].sha256,'assetId':123,'imageIds':[456]}
                    receipt.save()
                    original=self.image
                    if change=='rename':
                        renamed=original.with_name('另一个名称.png'); original.rename(renamed)
                    else:
                        original.write_bytes(PNG+b'new content')
                    fresh_assets=app.plan(cfg); client=FakeClient()
                    result=app.run_batch(cfg,fresh_assets,receipt,client)
                    self.assertEqual(result['blocked'],1)
                    self.assertEqual(client.uploads+client.creates,[])
                    self.assertEqual(receipt.items[assets[0].key]['state'],state)
                    if change=='rename': renamed.rename(original)
                    else: original.write_bytes(PNG)

    def test_explicit_new_version_name_and_content_is_independent(self):
        cfg,assets,receipt=self.context()
        receipt.items[assets[0].key]={'state':'unknown','name':assets[0].name,'sha256':assets[0].sha256}
        version=self.image.with_name('原创人物_v2.png')
        self.image.rename(version); version.write_bytes(PNG+b'new version')
        client=FakeClient()
        self.assertEqual(app.run_batch(cfg,app.plan(cfg),receipt,client)['done'],1)
        self.assertEqual(len(client.creates),1)

    def test_create_success_without_remote_readback_remains_unknown(self):
        cfg, assets, receipt = self.context()
        client = FakeClient()
        client.find_asset = lambda *args: None
        result = app.run_batch(cfg, assets, receipt, client)
        self.assertEqual(result['unknown'], 1)
        self.assertEqual(len(client.creates), 1)

    def test_post_create_business_readback_error_is_not_retryable_create_rejection(self):
        cfg, assets, receipt = self.context()
        client=FakeClient()
        def lookup(*args):
            if client.creates: raise BusinessError('10')
            return None
        client.find_asset=lookup
        self.assertEqual(app.run_batch(cfg,assets,receipt,client)['unknown'],1)
        self.assertEqual(receipt.items[assets[0].key]['state'],'unknown')

    def test_real_python_cli_dry_run_for_images_and_spanish_voice(self):
        (self.source / 'sample.wav').write_bytes(b'RIFF0000WAVEfixture')
        (self.root / 'voices.csv').write_text(
            'voice_name,audio_file,target_asset_ids,target_asset_names\nMarta,sample.wav,,\n', encoding='utf-8')
        voice_config = self.root / 'voices.json'
        voice_config.write_text(json.dumps({'project_id':42,'source_dir':'图片',
            'manifest':'voices.csv','language':'es','state_dir':'state'}), encoding='utf-8')
        parent = Path(__file__).resolve().parents[1]
        child = ('import socket,runpy,sys; '
                 'socket.socket.connect=lambda *a: (_ for _ in ()).throw(RuntimeError("network forbidden")); '
                 'p=sys.argv.pop(1); sys.path.insert(0,str(__import__("pathlib").Path(p).parent)); '
                 'runpy.run_path(p,run_name="__main__")')
        env = {k:v for k,v in os.environ.items() if not any(s in k.upper() for s in ('TOKEN','SECRET','PASSWORD','COOKIE'))}
        for script, config in [('upload_assets.py', self.config_path), ('voice_tool.py', voice_config)]:
            result = subprocess.run([sys.executable,'-B','-X','utf8','-c',child,str(parent/script),
                                     '--config',str(config),'--yes','--dry-run'],
                                    capture_output=True,text=True,encoding='utf-8',env=env,timeout=15)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertNotIn('Authorization', result.stdout)
        self.assertFalse((self.root/'state').exists())


class HttpTests(unittest.TestCase):
    def row(self, asset_id=123, image_id=456, name='原创人物', url='https://jzinnovation.jxbaobian.cn/a.png'):
        return {'assetId':asset_id,'name':name,'projectId':42,'type':1,
                'images':[{'imageId':image_id,'name':name,'isMain':1,'resourceUrl':[url]}]}

    def test_pagination_crosses_500_and_does_not_stop_at_short_page(self):
        client = Client('test-session-only')
        all_rows = [self.row(i+1,i+1000) for i in range(503)]
        calls=[]
        def api(route,payload):
            calls.append(payload['page'])
            start=(payload['page']-1)*100
            return {'items':all_rows[start:start+100]}
        client._api=api
        self.assertEqual(len(client.list_assets(42,1)),503)
        self.assertEqual(calls,list(range(1,8)))

    def test_unknown_incomplete_or_repeated_page_fails_closed(self):
        for pages in [[{}],[{'items':[self.row()], 'totalCount':2},{'items':[], 'totalCount':2}],
                      [{'items':[self.row()]},{'items':[self.row()]}],
                      [{'items':[], 'totalCount':0,'hasMore':True}]]:
            client=Client('test-session-only'); iterator=iter(pages)
            client._api=lambda *a:next(iterator)
            with self.assertRaises(TransportError): client.list_assets(42,1)

    def test_remote_scope_mismatch_is_blocked(self):
        client=Client('test-session-only'); row=self.row(); row['projectId']=43
        client._api=lambda *a:{'items':[row],'totalCount':1}
        with self.assertRaises(TransportError): client.list_assets(42,1)

    def test_remote_exact_name_and_content_reuses(self):
        client=Client('test-session-only'); client.list_assets=lambda *a:[self.row()]
        client.remote_hash=lambda url:'digest'
        self.assertEqual(client.find_asset(42,1,'原创人物','digest')['imageIds'],[456])

    def test_same_name_different_content_and_renamed_same_content_conflict(self):
        client=Client('test-session-only'); client.list_assets=lambda *a:[self.row()]
        client.remote_hash=lambda url:'digest'
        with self.assertRaises(ConflictError): client.find_asset(42,1,'原创人物','different')
        with self.assertRaises(ConflictError): client.find_asset(42,1,'改名了','digest')

    def test_same_name_multiple_remote_cards_is_ambiguous(self):
        client=Client('test-session-only'); client.list_assets=lambda *a:[self.row(),self.row(124,457)]
        client.remote_hash=lambda url:'digest'
        with self.assertRaises(ConflictError): client.find_asset(42,1,'原创人物','digest')

    def test_empty_same_name_card_is_not_absence(self):
        client=Client('test-session-only'); row=self.row(); row['images']=[]
        client.list_assets=lambda *a:[row]
        with self.assertRaises(ConflictError): client.find_asset(42,1,'原创人物','digest')

    def test_existing_subimage_can_be_reused_without_new_character(self):
        client=Client('test-session-only'); row=self.row(name='Hale')
        row['images'][0].update(name='Hale_白衣',isMain=0)
        row['images'].append({'imageId':457,'name':'Hale_红衣','isMain':1,'resourceUrl':[]})
        client.list_assets=lambda *a:[row]; client.remote_hash=lambda url:'digest'
        self.assertEqual(client.find_asset(42,1,'Hale_白衣','digest')['assetId'],123)

    def test_remote_hash_rejects_unknown_host(self):
        client=Client('test-session-only')
        with self.assertRaises(TransportError): client.remote_hash('https://example.invalid/a.png')

    def test_multipart_contains_original_bytes_and_required_fields(self):
        body, content_type = multipart({'token': 'test-storage-only', 'key': 'bucket/image/a.png'}, PNG, '.png')
        self.assertIn(PNG, body)
        for field in [b'name="token"', b'name="file"', b'name="key"']:
            self.assertIn(field, body)
        self.assertIn('multipart/form-data; boundary=', content_type)

    def test_upload_and_create_use_only_existing_endpoints(self):
        client = Client('test-session-only')
        calls = []
        def post(url, body, content_type, authorized=False):
            calls.append((url, body, content_type, authorized))
            if url.endswith('/user/resource/getOssToken'):
                return {'code': 0, 'result': {'item': {'token': 'test-storage-only', 'bucketName': 'resourceBucket'}}}
            if url.endswith('/createProjectLibraryWithImages'):
                return {'code': 0, 'result': {'characterId': 123, 'imageIds': [456]}}
            return {'key': 'accepted'}
        client._post = post
        url = client.upload(PNG, '.png')
        self.assertTrue(url.startswith('https://jzinnovation.jxbaobian.cn/resourceBucket/image/'))
        client.create({'projectId': 42})
        self.assertEqual(calls[1][0], 'https://up-z2.qiniup.com')
        self.assertFalse(calls[1][3])
        self.assertTrue(calls[0][3])
        self.assertTrue(calls[2][0].endswith('/storyboard/api/createProjectLibraryWithImages'))

    def test_api_error_does_not_print_remote_message_or_secret(self):
        client = Client('test-session-only')
        client._post = lambda *a, **k: {'code': 10, 'msg': 'token=test-session-only', 'result': None}
        with self.assertRaises(BusinessError) as caught:
            client.create({})
        self.assertNotIn('test-session-only', str(caught.exception))
        self.assertNotIn('token=', str(caught.exception))

    def test_cross_host_auth_is_rejected_before_request(self):
        client = Client('test-session-only')
        with self.assertRaises(TransportError):
            client._post('https://example.invalid', b'{}', 'application/json', authorized=True)

    def test_storage_business_error_does_not_return_success_url(self):
        client = Client('test-session-only')
        def post(url, *args, **kwargs):
            if url.endswith('/getOssToken'):
                return {'code': 0, 'result': {'item': {'token': 'test-storage-only', 'bucketName': 'resourceBucket'}}}
            return {'error': 'simulated upload rejection'}
        client._post = post
        with self.assertRaises(TransportError):
            client.upload(PNG, '.png')


if __name__ == '__main__':
    unittest.main(verbosity=2)
