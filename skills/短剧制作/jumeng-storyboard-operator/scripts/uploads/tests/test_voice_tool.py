import csv
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import voice_tool as app
from dreama_voice_http import BusinessError, Client, TransportError, multipart

WAV = b'RIFF' + (36).to_bytes(4, 'little') + b'WAVEfmt ' + b'\x00' * 28


class FakeClient:
    def __init__(self):
        self.exact_voice = None
        self.remote = None
        self.uploads = []
        self.creates = []
        self.binds = []
        self.characters = {
            101: {'assetId': 101, 'name': '阿宁-常服', 'voiceId': None},
            102: {'assetId': 102, 'name': '阿宁-礼服', 'voiceId': None},
        }
        self.upload_error = None
        self.create_error = None
        self.bind_error = None
        self.verify_bind = True
        self.before_create = None
        self.before_bind = None

    def find_exact_voice(self, name, digest, language='zh'):
        return self.exact_voice or self.remote

    def verified_voice(self, voice_id):
        return dict(self.remote)

    def upload_audio(self, data, suffix):
        self.uploads.append((data, suffix))
        if self.upload_error:
            raise self.upload_error
        return 'https://jzinnovation.jxbaobian.cn/resourceBucket/voice/test.wav'

    def create_voice(self, payload):
        self.creates.append(payload)
        if self.before_create:
            self.before_create()
        if self.create_error:
            raise self.create_error
        self.remote = {'id': 7001, 'name': payload['name'], 'language': payload['language'],
                       'voiceUrl': payload['voiceUrl'], 'sha256': hashlib.sha256(WAV).hexdigest()}
        return {'id': 7001}

    def remote_hash(self, url):
        return hashlib.sha256(WAV).hexdigest()

    def list_characters(self, project_id):
        return {k: dict(v) for k, v in self.characters.items()}

    def bind_voice(self, project_id, asset_id, voice_id):
        self.binds.append((project_id, asset_id, voice_id))
        if self.before_bind:
            self.before_bind(asset_id)
        if self.bind_error:
            raise self.bind_error
        if self.verify_bind:
            self.characters[asset_id]['voiceId'] = voice_id
        return {}


class VoiceToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.audio = self.root / '音频'
        self.audio.mkdir()
        (self.audio / '阿宁.wav').write_bytes(WAV)
        self.config = self.root / 'config.json'
        self.manifest = self.root / 'voices.csv'
        self.config.write_text(json.dumps({
            'project_id': 42,
            'source_dir': '音频',
            'manifest': 'voices.csv',
            'use_system_proxy': False,
        }, ensure_ascii=False), encoding='utf-8-sig')
        self.write_manifest()

    def tearDown(self):
        self.tmp.cleanup()

    def write_manifest(self, **overrides):
        row = {
            'voice_name': '阿宁音色',
            'audio_file': '阿宁.wav',
            'target_asset_ids': '101;102',
            'target_asset_names': '阿宁-常服;阿宁-礼服',
        }
        row.update(overrides)
        with self.manifest.open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=list(row))
            writer.writeheader()
            writer.writerow(row)

    def context(self):
        cfg = app.load_config(self.config)
        voices = app.load_manifest(cfg)
        receipt = app.Receipt(self.root / 'receipt.json', cfg, voices)
        return cfg, voices, receipt

    def seed_upload(self, receipt, voice_id=7001):
        receipt.set_voice('阿宁音色', {
            'state': 'done', 'sha256': hashlib.sha256(WAV).hexdigest(),
            'voiceId': voice_id,
            'voiceUrl': 'https://jzinnovation.jxbaobian.cn/resourceBucket/voice/test.wav',
        })
        receipt.save()

    def test_config_resolves_relative_paths_and_bom(self):
        cfg, voices, _ = self.context()
        self.assertEqual(cfg.project_id, 42)
        self.assertEqual(cfg.source_dir, self.audio)
        self.assertEqual(voices[0].targets[0].expected_name, '阿宁-常服')

    def test_config_rejects_credentials_and_unknown_fields(self):
        for key, value in [('project_id', 0), ('token', 'secret'), ('source_dir', '')]:
            with self.subTest(key=key):
                raw = {'project_id': 42, 'source_dir': '音频', 'manifest': 'voices.csv',
                       'use_system_proxy': False, key: value}
                self.config.write_text(json.dumps(raw), encoding='utf-8')
                with self.assertRaises(app.ConfigError):
                    app.load_config(self.config)

    def test_manifest_requires_exact_parallel_target_names(self):
        self.write_manifest(target_asset_names='阿宁-常服')
        with self.assertRaises(app.ConfigError):
            app.load_manifest(app.load_config(self.config))

    def test_manifest_allows_upload_only_row(self):
        self.write_manifest(target_asset_ids='', target_asset_names='')
        _, voices, _ = self.context()
        self.assertEqual(voices[0].targets, ())

    def test_manifest_rejects_duplicate_voice_or_target(self):
        content = self.manifest.read_text(encoding='utf-8-sig')
        self.manifest.write_text(content + content.splitlines()[-1] + '\n', encoding='utf-8-sig')
        with self.assertRaises(app.ConfigError):
            app.load_manifest(app.load_config(self.config))

    def test_audio_header_and_extension_are_validated(self):
        (self.audio / '阿宁.wav').write_bytes(b'not audio')
        with self.assertRaises(app.ConfigError):
            app.load_manifest(app.load_config(self.config))
        (self.audio / '阿宁.wav').unlink()
        self.write_manifest(audio_file='../outside.wav')
        with self.assertRaises(app.ConfigError):
            app.load_manifest(app.load_config(self.config))

    def test_upload_preserves_original_bytes_and_payload(self):
        cfg, voices, receipt = self.context()
        client = FakeClient()
        stats = app.run_uploads(cfg, voices, receipt, client, emit=lambda _: None)
        self.assertEqual(stats['done'], 1)
        self.assertEqual(client.uploads, [(WAV, '.wav')])
        self.assertEqual((self.audio / '阿宁.wav').read_bytes(), WAV)
        self.assertEqual(client.creates[0], {
            'name': '阿宁音色', 'voiceUrl': client.uploads and
            'https://jzinnovation.jxbaobian.cn/resourceBucket/voice/test.wav',
            'provider': 'custom', 'category': 1, 'language': 'zh',
            'isDefault': 0, 'status': 1,
        })

    def test_exact_remote_hash_reuses_existing_voice(self):
        cfg, voices, receipt = self.context()
        client = FakeClient()
        client.exact_voice = {'id': 6001, 'name': '阿宁音色',
                              'voiceUrl': 'https://jzinnovation.jxbaobian.cn/x.wav'}
        stats = app.run_uploads(cfg, voices, receipt, client, emit=lambda _: None)
        self.assertEqual(stats['reused'], 1)
        self.assertEqual(client.uploads, [])
        self.assertEqual(receipt.voice('阿宁音色')['voiceId'], 6001)

    def test_done_receipt_skips_duplicate_upload(self):
        cfg, voices, receipt = self.context()
        self.seed_upload(receipt)
        client = FakeClient()
        client.exact_voice = {'id': 7001}
        client.exact_voice = {'id': 7001}
        stats = app.run_uploads(cfg, voices, app.Receipt(receipt.path, cfg, voices), client,
                                emit=lambda _: None)
        self.assertEqual(stats['skipped'], 1)
        self.assertEqual(client.uploads, [])

    def test_receipt_persists_creating_before_remote_create(self):
        cfg, voices, receipt = self.context()
        client = FakeClient()
        def inspect():
            stored = json.loads(receipt.path.read_text(encoding='utf-8'))
            self.assertEqual(stored['voices']['阿宁音色']['state'], 'creating')
        client.before_create = inspect
        app.run_uploads(cfg, voices, receipt, client, emit=lambda _: None)

    def test_ambiguous_create_is_unknown_and_not_repeated(self):
        cfg, voices, receipt = self.context()
        client = FakeClient()
        client.create_error = TransportError('network')
        stats = app.run_uploads(cfg, voices, receipt, client, emit=lambda _: None)
        self.assertEqual(stats['unknown'], 1)
        retry = FakeClient()
        retry.exact_voice = None
        stats = app.run_uploads(cfg, voices, app.Receipt(receipt.path, cfg, voices), retry,
                                emit=lambda _: None)
        self.assertEqual(stats['unknown'], 1)
        self.assertEqual(retry.creates, [])

    def test_business_create_failure_can_retry_same_uploaded_url(self):
        cfg, voices, receipt = self.context()
        client = FakeClient()
        client.create_error = BusinessError('400')
        app.run_uploads(cfg, voices, receipt, client, emit=lambda _: None)
        retry = FakeClient()
        stats = app.run_uploads(cfg, voices, app.Receipt(receipt.path, cfg, voices), retry,
                                emit=lambda _: None)
        self.assertEqual(stats['done'], 1)
        self.assertEqual(retry.uploads, [])
        self.assertEqual(len(retry.creates), 1)

    def test_changed_source_is_blocked_before_network(self):
        cfg, voices, receipt = self.context()
        (self.audio / '阿宁.wav').write_bytes(WAV + b'changed')
        client = FakeClient()
        stats = app.run_uploads(cfg, voices, receipt, client, emit=lambda _: None)
        self.assertEqual(stats['failed'], 1)
        self.assertEqual(client.uploads, [])

    def test_bind_requires_completed_upload(self):
        cfg, voices, receipt = self.context()
        client = FakeClient()
        stats = app.run_bindings(cfg, voices, receipt, client, emit=lambda _: None)
        self.assertEqual(stats['blocked'], 2)
        self.assertEqual(client.binds, [])

    def test_bind_verifies_asset_id_and_exact_name(self):
        cfg, voices, receipt = self.context()
        self.seed_upload(receipt)
        client = FakeClient()
        client.exact_voice = {'id': 7001}
        client.characters[101]['name'] = '错误人物'
        stats = app.run_bindings(cfg, voices, receipt, client, emit=lambda _: None)
        self.assertEqual(stats['blocked'], 1)
        self.assertEqual(client.binds, [(42, 102, 7001)])

    def test_existing_different_voice_is_never_overwritten(self):
        cfg, voices, receipt = self.context()
        self.seed_upload(receipt)
        client = FakeClient()
        client.exact_voice = {'id': 7001}
        client.characters[101]['voiceId'] = 9999
        stats = app.run_bindings(cfg, voices, receipt, client, emit=lambda _: None)
        self.assertEqual(stats['conflict'], 1)
        self.assertNotIn((42, 101, 7001), client.binds)
        self.assertIn((42, 102, 7001), client.binds)

    def test_bind_rejects_wrong_project_or_type(self):
        cfg, voices, receipt = self.context()
        self.seed_upload(receipt)
        client = FakeClient()
        client.exact_voice = {'id': 7001}
        client.characters[101]['projectId'] = 43
        client.characters[102]['type'] = 2
        stats = app.run_bindings(cfg, voices, receipt, client, emit=lambda _: None)
        self.assertEqual(stats['blocked'], 2)
        self.assertEqual(client.binds, [])

    def test_existing_exact_binding_is_skipped(self):
        cfg, voices, receipt = self.context()
        self.seed_upload(receipt)
        client = FakeClient()
        client.exact_voice = {'id': 7001}
        client.characters[101]['voiceId'] = 7001
        stats = app.run_bindings(cfg, voices, receipt, client, emit=lambda _: None)
        self.assertEqual(stats['already'], 1)
        self.assertEqual(client.binds, [(42, 102, 7001)])

    def test_bind_persists_pending_before_write_and_verifies_after(self):
        cfg, voices, receipt = self.context()
        self.seed_upload(receipt)
        client = FakeClient()
        client.exact_voice = {'id': 7001}
        def inspect(asset_id):
            stored = json.loads(receipt.path.read_text(encoding='utf-8'))
            self.assertEqual(stored['bindings'][str(asset_id)]['state'], 'binding')
        client.before_bind = inspect
        stats = app.run_bindings(cfg, voices, receipt, client, emit=lambda _: None)
        self.assertEqual(stats['bound'], 2)

    def test_ambiguous_bind_is_unknown_and_not_repeated(self):
        cfg, voices, receipt = self.context()
        self.seed_upload(receipt)
        client = FakeClient()
        client.exact_voice = {'id': 7001}
        client.bind_error = TransportError('network')
        stats = app.run_bindings(cfg, voices, receipt, client, emit=lambda _: None)
        self.assertEqual(stats['unknown'], 2)
        retry = FakeClient()
        retry.exact_voice = {'id': 7001}
        stats = app.run_bindings(cfg, voices, app.Receipt(receipt.path, cfg, voices), retry,
                                 emit=lambda _: None)
        self.assertEqual(stats['unknown'], 2)
        self.assertEqual(retry.binds, [])

    def test_success_response_but_failed_readback_is_unknown(self):
        cfg, voices, receipt = self.context()
        self.seed_upload(receipt)
        client = FakeClient()
        client.exact_voice = {'id': 7001}
        client.verify_bind = False
        stats = app.run_bindings(cfg, voices, receipt, client, emit=lambda _: None)
        self.assertEqual(stats['unknown'], 2)

    def test_bind_readback_business_error_is_unknown(self):
        cfg, voices, receipt = self.context()
        self.seed_upload(receipt)
        client = FakeClient()
        client.exact_voice = {'id': 7001}
        original = client.list_characters
        calls = []
        def readback(project_id):
            calls.append(project_id)
            if len(calls) == 3:
                raise BusinessError('403')
            return original(project_id)
        client.list_characters = readback
        stats = app.run_bindings(cfg, voices, receipt, client, emit=lambda _: None)
        self.assertEqual(stats['unknown'], 1)
        self.assertEqual(receipt.binding(101)['state'], 'unknown')
        self.assertEqual(stats['failed'], 0)

    def test_receipt_scope_changes_block_resume(self):
        cfg, voices, receipt = self.context()
        self.seed_upload(receipt)
        self.write_manifest(target_asset_ids='101', target_asset_names='阿宁-常服')
        new_voices = app.load_manifest(cfg)
        with self.assertRaises(app.ConfigError):
            app.Receipt(receipt.path, cfg, new_voices)

    def test_spanish_config_and_scope(self):
        raw = json.loads(self.config.read_text(encoding='utf-8-sig'))
        raw.update(language='es', state_dir='shared')
        self.config.write_text(json.dumps(raw), encoding='utf-8')
        cfg, voices, receipt = self.context()
        self.assertEqual(cfg.state_dir, self.root / 'shared')
        client = FakeClient()
        self.assertEqual(app.run_uploads(cfg, voices, receipt, client, emit=lambda _: None)['done'], 1)
        self.assertEqual(client.creates[0]['language'], 'es')
        raw['language'] = 'zh'
        self.config.write_text(json.dumps(raw), encoding='utf-8')
        with self.assertRaises(app.ConfigError):
            app.Receipt(receipt.path, app.load_config(self.config), voices)

    def test_done_missing_remote_becomes_unknown_and_blocks_bind(self):
        cfg, voices, receipt = self.context()
        self.seed_upload(receipt)
        client = FakeClient()
        self.assertEqual(app.run_uploads(cfg, voices, receipt, client, emit=lambda _: None)['unknown'], 1)
        self.assertEqual(receipt.voice(voices[0].name)['state'], 'unknown')
        self.assertEqual(receipt.voice(voices[0].name)['voiceId'], 7001)
        self.assertEqual(app.run_bindings(cfg, voices, receipt, client, emit=lambda _: None)['blocked'], 2)
        self.assertEqual(client.creates, [])
        self.assertEqual(client.binds, [])

    def test_done_source_changed_or_catalog_error_blocks_bind(self):
        for failure in ('source', 'catalog'):
            with self.subTest(failure=failure):
                cfg, voices, receipt = self.context()
                self.seed_upload(receipt)
                client = FakeClient()
                if failure == 'source':
                    voices[0].path.write_bytes(WAV + b'changed')
                else:
                    def fail(*args):
                        raise TransportError('offline')
                    client.find_exact_voice = fail
                self.assertEqual(app.run_uploads(cfg, voices, receipt, client, emit=lambda _: None)['unknown'], 1)
                self.assertEqual(receipt.voice(voices[0].name)['state'], 'unknown')
                self.assertEqual(app.run_bindings(cfg, voices, receipt, client, emit=lambda _: None)['blocked'], 2)
                self.assertEqual(client.binds, [])
                voices[0].path.write_bytes(WAV)

    def test_bind_rereads_before_each_write(self):
        cfg, voices, receipt = self.context()
        self.seed_upload(receipt)
        client = FakeClient()
        client.exact_voice = {'id': 7001}
        original = client.list_characters
        calls = []
        def changing(project_id):
            calls.append(project_id)
            if len(calls) == 2:
                client.characters[101]['voiceId'] = 9999
            return original(project_id)
        client.list_characters = changing
        stats = app.run_bindings(cfg, voices, receipt, client, emit=lambda _: None)
        self.assertEqual(stats['conflict'], 1)
        self.assertNotIn((42, 101, 7001), client.binds)
        self.assertIn((42, 102, 7001), client.binds)

    def test_unknown_catalog_error_preserves_unknown(self):
        cfg, voices, receipt = self.context()
        receipt.set_voice(voices[0].name, {'state': 'unknown'})
        client = FakeClient()
        def fail(*args):
            raise TransportError('offline')
        client.find_exact_voice = fail
        self.assertEqual(app.run_uploads(cfg, voices, receipt, client, emit=lambda _: None)['unknown'], 1)
        self.assertEqual(receipt.voice(voices[0].name)['state'], 'unknown')
        self.assertEqual(client.creates, [])

    def test_creation_detail_failure_is_unknown(self):
        cfg, voices, receipt = self.context()
        client = FakeClient()
        def fail(*args):
            raise BusinessError('403')
        client.verified_voice = fail
        self.assertEqual(app.run_uploads(cfg, voices, receipt, client, emit=lambda _: None)['unknown'], 1)
        self.assertEqual(receipt.voice(voices[0].name)['state'], 'unknown')

    def test_bind_without_verified_remote_is_blocked(self):
        cfg, voices, receipt = self.context()
        self.seed_upload(receipt)
        client = FakeClient()
        self.assertEqual(app.run_bindings(cfg, voices, receipt, client, emit=lambda _: None)['blocked'], 2)
        self.assertEqual(client.binds, [])

    def test_default_and_dry_run_never_request_credentials_or_network(self):
        for flags in [[], ['--dry-run'], ['--phase', 'upload', '--yes', '--dry-run']]:
            with patch.object(app, 'Client', side_effect=AssertionError('network forbidden')), \
                    patch.object(app.getpass, 'getpass', side_effect=AssertionError('credential forbidden')):
                self.assertEqual(app.main(['--config', str(self.config)] + flags), 0)

    def test_cancelled_interactive_phase_never_requests_credentials(self):
        with patch('builtins.input', return_value='cancel'), \
                patch.object(app.getpass, 'getpass', side_effect=AssertionError('credential forbidden')):
            self.assertEqual(app.main(['--config', str(self.config), '--phase', 'upload',
                                       '--interactive']), 0)

    def test_unsafe_unmasked_credential_input_fails_closed(self):
        with patch.dict(os.environ, {'DREAMA_TOKEN': ''}), \
                patch.object(app.sys.stdin, 'isatty', return_value=True), \
                patch.object(app.getpass, 'getpass', side_effect=app.getpass.GetPassWarning('unsafe')), \
                patch.object(app, 'Client', side_effect=AssertionError('network forbidden')):
            self.assertEqual(app.main(['--config', str(self.config), '--phase', 'upload', '--yes']), 2)



class HttpTests(unittest.TestCase):
    def test_multipart_contains_original_audio(self):
        body, content_type = multipart({'token': 'storage-only', 'key': 'bucket/voice/a.wav'}, WAV, '.wav')
        self.assertIn(WAV, body)
        self.assertIn(b'audio/wav', body)
        self.assertIn('multipart/form-data; boundary=', content_type)

    def test_only_confirmed_endpoints_are_used(self):
        client = Client('session-only')
        calls = []
        def post(url, body, content_type, authorized=False):
            calls.append((url, body, authorized))
            if url.endswith('/getOssToken'):
                return {'code': 0, 'result': {'item': {'token': 'storage-only', 'bucketName': 'bucket'}}}
            if url.endswith('/projectLibraryList'):
                return {'code': 0, 'result': {'items': []}}
            if url.endswith('/createMine'):
                return {'code': 0, 'result': {'id': 7}}
            return {'code': 0, 'result': {}} if authorized else {}
        client._post = post
        client.upload_audio(WAV, '.wav')
        client.create_voice({'name': 'a'})
        client.list_characters(42)
        client.bind_voice(42, 101, 7)
        urls = [item[0] for item in calls]
        self.assertTrue(any(url.endswith('/user/resource/getOssToken') for url in urls))
        self.assertIn('https://up-z2.qiniup.com', urls)
        self.assertTrue(any(url.endswith('/storyboard/voiceTone/createMine') for url in urls))
        self.assertTrue(any(url.endswith('/storyboard/api/projectLibraryList') for url in urls))
        self.assertTrue(any(url.endswith('/storyboard/api/updateProjectLibrary') for url in urls))

    def test_remote_hash_rejects_non_platform_host(self):
        client = Client('session-only')
        with self.assertRaises(TransportError):
            client.remote_hash('https://example.invalid/voice.wav')

    def test_api_error_does_not_expose_remote_message_or_session(self):
        client = Client('session-only')
        client._post = lambda *a, **k: {'code': 10, 'msg': 'token=session-only'}
        with self.assertRaises(BusinessError) as caught:
            client.create_voice({})
        self.assertNotIn('session-only', str(caught.exception))
        self.assertNotIn('token=', str(caught.exception))

    def test_all_pages_even_when_server_caps_page_size(self):
        client = Client('session-only')
        calls = []
        def api(route, payload):
            page = payload['page']
            calls.append(page)
            start = (page - 1) * 200
            return {'items': [{'id': i} for i in range(start + 1, min(start + 201, 602))]}
        client._api = api
        self.assertEqual(len(client._list_mine()), 601)
        self.assertEqual(calls, [1, 2, 3, 4, 5])

    def test_pagination_repetition_and_incomplete_total_block(self):
        client = Client('session-only')
        client._api = lambda *args: {'items': [{'id': 1}]}
        with self.assertRaises(TransportError):
            client._list_mine()
        client._api = lambda route, p: {'items': [{'id': 1}] if p['page'] == 1 else [], 'totalCount': 2}
        with self.assertRaises(TransportError):
            client._list_mine()
        client._api = lambda *args: {'items': 'unexpected'}
        with self.assertRaises(TransportError):
            client._list_mine()

    def test_character_short_pages_continue_to_empty(self):
        client = Client('session-only')
        pages = []
        def api(route, payload):
            page = payload['page']
            pages.append(page)
            return [{'assetId': page, 'projectId': 42, 'type': 1}] if page <= 3 else []
        client._api = api
        self.assertEqual(set(client.list_characters(42)), {1, 2, 3})
        self.assertEqual(pages, [1, 2, 3, 4])

    def test_character_pagination_and_scope_fail_closed(self):
        client = Client('session-only')
        cases = [
            lambda p: {'items': [{'assetId': 1}]},
            lambda p: {'items': [{'assetId': 1}] if p['page'] == 1 else [], 'totalCount': 2},
            lambda p: {'items': 'invalid'},
            lambda p: {'items': [{'assetId': 1, 'projectId': 43}], 'totalCount': 1},
            lambda p: {'items': [{'assetId': 1, 'type': 2}], 'totalCount': 1},
            lambda p: {'items': [], 'hasMore': True},
        ]
        for response in cases:
            client._api = lambda route, payload: response(payload)
            with self.subTest(response=response), self.assertRaises(TransportError):
                client.list_characters(42)
        client._api = lambda route, p: {'list': [{'assetId': 1, 'projectId': '42', 'type': '1'}], 'totalCount': 1, 'hasMore': False}
        self.assertEqual(set(client.list_characters(42)), {1})

    def test_remote_conflicts_and_recovery(self):
        client = Client('session-only')
        client._list_mine = lambda: [{'id': 1}]
        row = {'id': 1, 'name': 'A', 'language': 'es', 'voiceUrl': 'https://jzinnovation.jxbaobian.cn/a', 'sha256': 'hash'}
        client.verified_voice = lambda voice_id: dict(row)
        self.assertEqual(client.find_exact_voice('A', 'hash', 'es')['id'], 1)
        for name, digest, language in [('A', 'other', 'es'), ('B', 'hash', 'es'), ('A', 'hash', 'zh')]:
            with self.subTest(name=name, digest=digest, language=language):
                with self.assertRaises(TransportError):
                    client.find_exact_voice(name, digest, language)
        client._list_mine = lambda: [{'id': 1}, {'id': 2}]
        with self.assertRaises(TransportError):
            client.find_exact_voice('A', 'hash', 'es')

    def test_exact_voice_uses_detail_when_list_omits_url(self):
        client = Client('session-only')
        client._list_mine = lambda: [{'id': 7, 'name': '阿宁音色'}]
        client.detail_voice = lambda voice_id: {
            'id': voice_id, 'name': '阿宁音色',
            'voiceUrl': 'https://jzinnovation.jxbaobian.cn/x.wav', 'language': 'zh'}
        client.remote_hash = lambda url: 'digest'
        self.assertEqual(client.find_exact_voice('阿宁音色', 'digest')['id'], 7)


if __name__ == '__main__':
    unittest.main(verbosity=2)
