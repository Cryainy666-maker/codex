"""Offline behavior tests. No credentials, network, platform writes or generation."""
import copy
import hashlib
import html
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import quote

import batch_fill as batch

URL = 'https://' + batch.CDN_HOST + '/audioAssetsBucket/voice/test.mp3'
IMAGE_URL = 'https://' + batch.CDN_HOST + '/jz/ai/test.png'


def node(props):
    return ('<span data-node-type="inline-mention" data-value="" data-extra-props="' +
            quote(json.dumps(props, separators=(',', ':')), safe='') + '"></span>')


class FakeBackend(batch.Backend):
    def __init__(self):
        super().__init__('not-executed')
        self.cards = {}
        self.upload_count = self.save_count = self.assemble_count = 0
        self.upload_error = self.save_timeout = self.tamper = False
        self.protected_tamper = False
        self.wrong_project = False
        self.remote_digest = None
        self.read_count = 0
        self.before_save_change = False
        self.calls = []

    def pin_login(self):
        pass

    def command(self, args):
        self.calls.append(args)
        pair = args[:2]
        if pair == ['config', 'show']:
            return {'environment': 'prod', 'endpoint': batch.API}
        if pair == ['project', 'get']:
            return {'id': 11 if self.wrong_project else 10, 'name': '测试项目', 'promptMode': 'drama'}
        if pair == ['series', 'get']:
            return {'id': 20, 'projectId': 10, 'name': '第10集'}
        if pair == ['storyboard', 'list']:
            ident = int(args[args.index('--id') + 1])
            self.read_count += 1
            if self.before_save_change and self.read_count == 2:
                self.cards[ident]['originText'] = '用户新修改'
            return {'list': [copy.deepcopy(self.cards[ident])] if ident in self.cards else []}
        if pair == ['library', 'list']:
            kind = int(args[args.index('--type') + 1])
            return {'items': [{'assetId': 100 + kind, 'name': f'素材{kind}',
                               'images': [{'imageId': 200 + kind, 'name': f'形象{kind}',
                                           'resourceUrl': [IMAGE_URL]}]}], 'totalCount': 1}
        if pair == ['prompt', 'assemble']:
            self.assemble_count += 1
            _, image, _ = args[args.index('--ref') + 1].split(':')
            image = int(image)
            return {'mode': 'drama', 'prompt': '<p>' + node(
                {'fileType': 1, 'materialId': image, 'materialType': image - 200}) + '</p>'}
        raise AssertionError('Unexpected CLI call: ' + repr(args))

    def remote_hash(self, url):
        batch.resource_url(url)
        return self.remote_digest

    def upload(self, path, expected_hash):
        self.upload_count += 1
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != expected_hash:
            raise batch.BatchError('source changed')
        if self.upload_error:
            raise batch.TransportError('测试上传结果未知')
        return URL

    def save_card(self, payload):
        self.save_count += 1
        self.cards[payload['id']].update(videoPrompt=payload['videoPrompt'], extraJson=payload['extraJson'])
        if self.tamper:
            self.cards[payload['id']]['videoPrompt'] += '被修改'
        if self.protected_tamper:
            self.cards[payload['id']]['duration'] = 99
        if self.save_timeout:
            self.save_timeout = False
            raise batch.TransportError('测试：提交后超时')


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.backend = FakeBackend()
        self.audio = self.root / 'Audio1.mp3'
        self.audio.write_bytes(b'ID3-test-mp3-fixture')
        self.audio_hash = hashlib.sha256(self.audio.read_bytes()).hexdigest()
        self.backend.remote_digest = self.audio_hash
        self.manifest = {'schema_version': 1, 'batch_id': 'test', 'project_id': 10,
                         'project_name': '测试项目', 'prompt_mode': 'drama', 'mapping_confirmed': True,
                         'assets': {'Image1': self.image_spec(1), 'Image10': self.image_spec(2),
                                    'Prop1': self.image_spec(3),
                                    'Audio1': {'kind': 'audio', 'file': str(self.audio)}}, 'cards': []}
        self.info = {'sha256': self.audio_hash, 'bytes': self.audio.stat().st_size, 'duration_seconds': 6.04}
        self.probe = patch.object(batch, 'probe_audio', return_value=self.info)
        self.probe.start()
        self.addCleanup(self.probe.stop)
        self.addCleanup(self.temp.cleanup)

    @staticmethod
    def image_spec(kind):
        return {'kind': 'image', 'asset_type': kind, 'asset_id': 100 + kind, 'image_id': 200 + kind,
                'asset_name': f'素材{kind}', 'image_name': f'形象{kind}'}

    def add_card(self, ident, source):
        path = self.root / f'{ident}.txt'
        path.write_text(source, encoding='utf-8')
        target = {'series_id': 20, 'series_name': '第10集', 'storyboard_id': ident,
                  'name': f'段{ident}', 'source_file': str(path)}
        self.manifest['cards'].append(target)
        self.backend.cards[ident] = {'id': ident, 'projectId': 10, 'seriesId': 20,
                                     'name': target['name'], 'videoPrompt': '', 'extraJson': '',
                                     'originText': '受保护原文', 'duration': -1, 'videoTaskId': 0}
        return target

    def run_batch(self, apply=True):
        return batch.run(self.manifest, self.root / 'state', self.backend, 'not-executed', apply)

    def test_precise_codes_positions_text_and_per_card_sets(self):
        source = 'Image1与Image10；Audio1说：¿Hola <&> "sí"?\nAudio1再说：再见。'
        self.add_card(30, source)
        self.add_card(31, '只有Prop1。')
        result = self.run_batch()
        self.assertEqual(result['status'], 'PASS')
        self.assertEqual([r['code'] for r in result['cards'][0]['checks']['nodes']],
                         ['Image1', 'Image10', 'Audio1', 'Audio1'])
        self.assertEqual([r['checks']['reference_assets'] for r in result['cards']], [3, 1])
        parsed = batch.inspect(self.backend.cards[30]['videoPrompt'])
        self.assertEqual(parsed.text, '与；说：¿Hola <&> "sí"?\n再说：再见。')
        self.assertEqual(self.backend.upload_count, 1)
        self.assertEqual(self.backend.cards[30]['duration'], -1)

    def test_second_run_reuses_no_upload_or_save_and_only_changed_card_updates(self):
        card = self.add_card(30, 'Image1，Audio1。')
        self.add_card(31, 'Prop1。')
        self.assertEqual(self.run_batch()['status'], 'PASS')
        self.assertEqual(self.run_batch()['counts']['unchanged'], 2)
        self.assertEqual((self.backend.upload_count, self.backend.save_count), (1, 2))
        Path(card['source_file']).write_text('新正文Image1，Audio1。', encoding='utf-8')
        result = self.run_batch()
        self.assertEqual(result['counts']['saved'], 1)
        self.assertEqual(result['counts']['unchanged'], 1)
        self.assertEqual((self.backend.upload_count, self.backend.save_count), (1, 3))

    def test_existing_nonempty_requires_exact_fingerprint_and_preserves_other_workspaces(self):
        target = self.add_card(30, 'Image1。')
        previous = {'schemaVersion': 1, 'custom': {'keep': True},
                    'workspaces': {'legacy': {'custom': 'keep'}}}
        self.backend.cards[30].update(videoPrompt='旧正文', extraJson=json.dumps(previous))
        result = self.run_batch()
        self.assertEqual(result['cards'][0]['status'], 'blocked')
        self.assertEqual(self.backend.save_count, 0)
        target['expected_before_sha256'] = batch.fingerprint(self.backend.cards[30])
        self.assertEqual(self.run_batch()['status'], 'PASS')
        extra = json.loads(self.backend.cards[30]['extraJson'])
        self.assertEqual(extra['custom'], previous['custom'])
        self.assertEqual(extra['workspaces']['legacy'], previous['workspaces']['legacy'])

    def test_unknown_workspace_is_preserved(self):
        target = self.add_card(30, 'Image1。')
        self.backend.cards[30]['extraJson'] = '{"schemaVersion":99}'
        target['expected_before_sha256'] = batch.fingerprint(self.backend.cards[30])
        self.assertEqual(self.run_batch()['cards'][0]['status'], 'blocked')
        self.assertEqual(self.backend.save_count, 0)

    def test_user_edit_after_success_and_write_time_change_never_overwritten(self):
        self.add_card(30, 'Image1。')
        self.assertEqual(self.run_batch()['status'], 'PASS')
        self.backend.cards[30]['videoPrompt'] = '用户修改'
        self.assertEqual(self.run_batch()['cards'][0]['status'], 'blocked')
        self.assertEqual(self.backend.cards[30]['videoPrompt'], '用户修改')
        self.assertEqual(self.backend.save_count, 1)

    def test_fresh_read_before_save_detects_changes(self):
        self.add_card(30, 'Image1。')
        self.backend.before_save_change = True
        self.assertEqual(self.run_batch()['cards'][0]['status'], 'blocked')
        self.assertEqual(self.backend.save_count, 0)

    def test_wrong_project_card_identity_and_task_are_blocked(self):
        self.add_card(30, 'Image1。')
        self.backend.wrong_project = True
        with self.assertRaises(batch.BatchError):
            self.run_batch()
        self.backend.wrong_project = False
        self.backend.cards[30]['seriesId'] = 21
        self.assertEqual(self.run_batch()['cards'][0]['status'], 'blocked')
        self.backend.cards[30]['seriesId'] = 20
        self.backend.cards[30]['videoTaskId'] = 9
        self.assertEqual(self.run_batch()['cards'][0]['status'], 'blocked')
        self.assertEqual(self.backend.save_count, 0)

    def test_save_timeout_reconciles_without_resubmit(self):
        self.add_card(30, 'Image1 Audio1。')
        self.backend.save_timeout = True
        self.assertEqual(self.run_batch()['cards'][0]['status'], 'unknown')
        result = self.run_batch()
        self.assertEqual(result['status'], 'PASS')
        self.assertEqual(result['counts']['unchanged'], 1)
        self.assertEqual((self.backend.save_count, self.backend.upload_count), (1, 1))

    def test_unresolved_save_stays_unknown_and_does_not_resubmit(self):
        self.add_card(30, 'Image1。')
        self.backend.tamper = True
        self.assertEqual(self.run_batch()['cards'][0]['status'], 'unknown')
        self.assertEqual(self.run_batch()['cards'][0]['status'], 'unknown')
        self.assertEqual(self.backend.save_count, 1)

    def test_unknown_recovery_also_preserves_protected_fields(self):
        self.add_card(30, 'Image1。')
        self.backend.protected_tamper = True
        self.assertEqual(self.run_batch()['cards'][0]['status'], 'unknown')
        self.assertEqual(self.run_batch()['cards'][0]['status'], 'unknown')
        self.assertEqual(self.backend.save_count, 1)
        self.assertEqual(self.backend.cards[30]['duration'], 99)

    def test_upload_unknown_does_not_repeat_but_independent_card_continues(self):
        self.add_card(30, 'Audio1。')
        self.add_card(31, 'Image1。')
        self.backend.upload_error = True
        result = self.run_batch()
        self.assertEqual(result['cards'][0]['status'], 'blocked')
        self.assertEqual(result['cards'][1]['status'], 'saved')
        self.backend.upload_error = False
        self.run_batch()
        self.assertEqual(self.backend.upload_count, 1)
        self.manifest['assets']['Audio1']['recovery_url'] = URL
        self.assertEqual(self.run_batch()['status'], 'PASS')
        self.assertEqual(self.backend.upload_count, 1)

    def test_remote_hash_failure_never_reuploads(self):
        self.add_card(30, 'Audio1。')
        self.assertEqual(self.run_batch()['status'], 'PASS')
        self.backend.remote_digest = '0' * 64
        self.assertEqual(self.run_batch()['cards'][0]['status'], 'blocked')
        self.assertEqual(self.backend.upload_count, 1)

    def test_same_mp3_content_reuses_upload_across_aliases(self):
        self.manifest['assets']['Audio10'] = dict(self.manifest['assets']['Audio1'])
        self.add_card(30, 'Audio1和Audio10。')
        self.assertEqual(self.run_batch()['status'], 'PASS')
        self.assertEqual(self.backend.upload_count, 1)

    def test_unknown_upload_cannot_be_retried_under_another_alias(self):
        self.manifest['assets']['Audio10'] = dict(self.manifest['assets']['Audio1'])
        self.add_card(30, 'Audio1。')
        self.add_card(31, 'Audio10。')
        self.backend.upload_error = True
        result = self.run_batch()
        self.assertEqual(result['counts']['blocked'], 2)
        self.assertEqual(self.backend.upload_count, 1)

    def test_missing_code_does_not_replace_prefix_or_block_other_card(self):
        self.add_card(30, 'Image100 和 Image1。')
        self.add_card(31, 'Image1。')
        result = self.run_batch()
        self.assertIn('Image100', result['cards'][0]['error'])
        self.assertEqual(result['cards'][1]['status'], 'saved')
        self.assertEqual(self.backend.cards[30]['videoPrompt'], '')

    def test_current_short_codes_have_exact_boundaries(self):
        self.manifest['assets'].update(C1=self.image_spec(1), C10=self.image_spec(2))
        self.add_card(30, 'C10再C1；S99、P99、A99缺失。')
        result = self.run_batch()
        for code in ('S99', 'P99', 'A99'):
            self.assertIn(code, result['cards'][0]['error'])
        self.assertEqual(self.backend.save_count, 0)
        Path(self.manifest['cards'][0]['source_file']).write_text('C10再C1。', encoding='utf-8')
        result = self.run_batch()
        self.assertEqual(result['status'], 'PASS')
        self.assertEqual([n['code'] for n in result['cards'][0]['checks']['nodes']], ['C10', 'C1'])

    def test_history_reference_card_is_left_for_existing_browser_flow(self):
        self.add_card(30, 'Image1延续上一段。')['requires_history_reference'] = True
        self.add_card(31, 'Image1独立段。')
        result = self.run_batch()
        self.assertEqual(result['cards'][0]['status'], 'blocked')
        self.assertEqual(result['cards'][1]['status'], 'saved')
        self.assertEqual(self.backend.save_count, 1)

    def test_persistent_state_failure_happens_before_platform_write(self):
        self.add_card(30, 'Image1。')
        with patch.object(batch.State, 'save', side_effect=OSError('fixture disk error')):
            result = self.run_batch()
        self.assertEqual(result['cards'][0]['status'], 'blocked')
        self.assertEqual(self.backend.save_count, 0)

    def test_check_never_uploads_or_saves_and_apply_requires_yes(self):
        self.add_card(30, 'Image1。')
        self.add_card(31, 'Audio1。')
        result = self.run_batch(apply=False)
        self.assertEqual(result['counts']['needs_apply'], 1)
        self.assertEqual((self.backend.upload_count, self.backend.save_count), (0, 0))
        path = self.root / 'batch.json'
        path.write_text(json.dumps(self.manifest), encoding='utf-8')
        with patch.object(batch.Backend, 'start', side_effect=AssertionError('must not connect')):
            self.assertEqual(batch.main(['apply', '--manifest', str(path)]), 2)

    def test_corrupt_state_cannot_reset_and_duplicate_targets_rejected(self):
        self.add_card(30, 'Image1。')
        directory = self.root / 'state'
        directory.mkdir()
        (directory / 'state.json').write_text('{bad', encoding='utf-8')
        with self.assertRaises(batch.BatchError):
            self.run_batch()
        path = self.root / 'manifest.json'
        self.manifest['cards'].append(copy.deepcopy(self.manifest['cards'][0]))
        path.write_text(json.dumps(self.manifest), encoding='utf-8')
        with self.assertRaises(batch.BatchError):
            batch.load_manifest(path)

    def test_semantically_corrupt_state_never_causes_upload_or_submit(self):
        self.add_card(30, 'Audio1。')
        self.assertEqual(self.run_batch()['status'], 'PASS')
        path = self.root / 'state/state.json'
        valid = batch.read_json(path)
        for damage in ('misspelled_status', 'missing_sha', 'wrong_pending_target'):
            broken = copy.deepcopy(valid)
            if damage == 'misspelled_status':
                broken['assets']['Audio1']['status'] = 'uploadng'
            elif damage == 'missing_sha':
                del broken['assets']['Audio1']['sha256']
            else:
                broken['cards']['20:30']['pending']['id'] = 31
            batch.atomic_json(path, broken)
            with self.subTest(damage=damage), self.assertRaises(batch.BatchError):
                self.run_batch()
            self.assertEqual((self.backend.upload_count, self.backend.save_count), (1, 1))

    def test_same_count_swapped_audio_positions_fails_audit(self):
        self.manifest['assets']['Audio10'] = dict(self.manifest['assets']['Audio1'])
        target = self.add_card(30, 'Audio1先说。Audio10后说。')
        self.assertEqual(self.run_batch()['status'], 'PASS')
        report = batch.read_json(self.root / 'state/report.json')
        assets = report['resolved_assets']
        # Distinct identity even when two aliases share the same bytes.
        assets['Audio10']['props']['fileName'] = 'other.mp3'
        source, matches = batch.source_for(target, self.manifest['assets'])
        prompt = batch.render(source, matches, assets)
        first = batch.mention(assets['Audio1']['props'])
        second = batch.mention(assets['Audio10']['props'])
        swapped = prompt.replace(first, '__FIRST__', 1).replace(second, first, 1).replace('__FIRST__', second, 1)
        with self.assertRaises(batch.BatchError):
            batch.audit(source, matches, swapped, assets,
                        [assets[c]['reference'] for c in ('Audio1', 'Audio10')])

    def test_default_plan_is_offline_and_does_not_read_credentials(self):
        self.add_card(30, 'Image1。')
        path = self.root / 'manifest.json'
        path.write_text(json.dumps(self.manifest), encoding='utf-8')
        with patch.object(batch, 'Backend', side_effect=AssertionError('must not instantiate backend')):
            self.assertEqual(batch.main(['--manifest', str(path), '--ffprobe', 'not-executed']), 0)

    def test_lock_excludes_concurrent_writer(self):
        path = self.root / 'state/batch.lock'
        with batch.run_lock(path):
            with self.assertRaises(batch.ConfigError):
                with batch.run_lock(path):
                    self.fail('same batch acquired twice')

    vo = '（VO 画外旁白；画内人物与动物不说台词、不按本镜旁白或内心声对口型）'
    os = '（画内人物与动物不说台词、不按本镜旁白或内心声对口型）'
    carry = '延续上一镜旁白，平稳讲述；保持同一声线和气息，不重新起句，在本镜自然收尾'

    @staticmethod
    def shot(number, narration, dialogue='无', reactions=None):
        reaction_lane = '' if reactions is None else '\n人声与动物声：' + reactions
        return (f'分镜{number:02d} {number - 1}—{number}秒\n衔接：接前镜\n转场：直切\n镜头：中景'
                '\n运镜：固定\n场景与站位：门前\n画面：看人' + reaction_lane
                + '\n音效：脚步\n旁白：' + narration + '\n对白：' + dialogue)

    def native(self, target, text, lines, contract='sentence-onset/1'):
        page = self.root / '采用.html'
        cues = html.escape(json.dumps(lines, ensure_ascii=False), quote=True)
        page.write_text('<pre id="prompt-else">旁白：无</pre><pre id="prompt-EP10_A" '
                        'data-narration-binding="' + contract + '" data-narration-lines="' + cues + '">'
                        + html.escape(text) + '</pre>', encoding='utf-8')
        target.update(source_file=str(page), segment_id='EP10_A')
        return page

    def test_serial_narration_html_txt_and_readback(self):
        other = URL.replace('test.mp3', 'other.mp3')
        self.manifest['assets']['Audio1']['recovery_url'] = URL
        self.manifest['assets']['Audio2'] = dict(self.manifest['assets']['Audio1'], recovery_url=other)
        mixed = self.vo.replace('画外旁白；', '画外旁白／内心OS；')
        words = '¿“Audio2”? & <p>\n分镜02 1—2秒\n衔接：\n旁白：无\n对白：\n    Audio99（演绎）：“sí”'
        carry = self.carry.replace('上一镜旁白', '上一镜内心独白')
        text = '\n\n'.join([
            self.shot(1, mixed + '本镜0—0.4秒，Audio1（VO；轻声）：“' + words + '”\n'
                      '    本镜0.4—1秒，Audio2（内心OS；低声）：“¿Ya?”'),
            self.shot(2, mixed + '本镜0—0.65秒，' + carry + '\n'
                      '    本镜0.65—1秒，voiceB（轻声线）（VO；放轻）：“Aquí.”'),
            self.shot(3, self.vo + self.carry), self.shot(4, '无')])
        lines = [[['start', words, 'vo', 'Audio1'], ['start', '¿Ya?', 'os', 'Audio2']],
                 [['continue', 'os', 'Audio2'], ['start', 'Aquí.', 'vo', 'voiceB']],
                 [['continue', 'vo', 'voiceB']], []]
        target = self.add_card(30, text)
        page = self.native(target, text, lines, 'sentence-onset/2')
        txt = self.add_card(31, text)
        txt.update(narration_cue_contract='sentence-onset/2', narration_lines=lines)
        derived = self.add_card(32, text)
        derived.update(segment_id='EP10_A', adopted_html=str(page))
        manifest_path = self.root / 'manifest.json'
        batch.atomic_json(manifest_path, self.manifest)
        self.manifest = batch.load_manifest(manifest_path)
        report = self.run_batch()
        self.assertEqual(report['status'], 'PASS', report['cards'])
        for card_id, item in zip((30, 31, 32), report['cards']):
            checks = item['checks']
            self.assertEqual([node['code'] for node in checks['nodes']], ['Audio1', 'Audio2'])
            self.assertEqual([(row['shot'], row.get('ordinal'), row['role'], row['audio_nodes'])
                              for row in checks['narration_cues']],
                             [(1, 1, 'start', [0]), (1, 2, 'start', [1]),
                              (2, 1, 'continue', []), (2, 2, 'start', []),
                              (3, 1, 'continue', []), (4, None, 'none', [])])
            card = self.backend.cards[card_id]
            self.assertIn(words, batch.inspect(card['videoPrompt']).text)
            self.assertEqual(batch.saved_narration(self.manifest, card)['narration_cues'], checks['narration_cues'])
        card = self.backend.cards[30]
        props = report['resolved_assets']
        forged = card['videoPrompt'].replace(batch.mention(props['Audio2']['props']),
                                             batch.mention(props['Audio1']['props']))
        workspace = json.loads(card['extraJson'])
        workspace['workspaces']['omni']['prompt'] = card['videoPrompt'] = forged
        card['extraJson'] = json.dumps(workspace)
        with self.assertRaisesRegex(batch.BatchError, '音频地址'):
            batch.saved_narration(self.manifest, card)

    def test_serial_narration_rejects_wrong_text_voice_order_and_windows(self):
        line = '本镜0—0.5秒，Audio1（平稳）：“Uno.”'
        other = '本镜0.5—1秒，voiceA（轻声线）（平稳）：“Dos.”'
        block = self.shot(1, self.vo + line + '\n    ' + other) + '\n\n' + self.shot(2, self.vo + self.carry)
        target = self.add_card(30, block)
        lines = [[['start', 'Uno.', 'vo', 'Audio1'], ['start', 'Dos.', 'vo', 'voiceA']],
                 [['continue', 'vo', 'voiceA']]]
        target.update(narration_cue_contract='sentence-onset/2', narration_lines=lines)
        for changed in (block.replace('Uno.', 'Uno!'), block.replace('Audio1（', 'voiceA（'),
                        block.replace('轻声线', '轻声线Audio1'), block.replace('轻声线', '轻声线audio1'),
                        block.replace(other, ''),
                        block.replace('0.5—1秒', '0.4—1秒'), block.replace('0.5—1秒', '0.5—1.1秒'),
                        block.replace('0—0.5秒，', ''), block.replace('    本镜', '   本镜'),
                        block.replace('Dos.”', 'Dos.”；Audio1（平稳）：“extra.”'),
                        block.replace(self.carry, self.carry + ' Audio1'), block.replace('旁白，', '内心独白，')):
            Path(target['source_file']).write_text(changed, encoding='utf-8')
            with self.subTest(changed=changed), self.assertRaises(batch.BatchError):
                batch.prepared_source(target, self.manifest['assets'])
        Path(target['source_file']).write_text(block, encoding='utf-8')
        for bad in (None, [], [lines[0]], [lines[0], [['continue', 'vo', 'Audio1']]],
                    [lines[0], [['continue', 'os', 'voiceA']]], [list(reversed(lines[0])), lines[1]],
                    [[['continue', 'vo', 'Audio1']], []], [[['start', 'Uno.']], []]):
            target['narration_lines'] = bad
            with self.subTest(metadata=bad), self.assertRaises(batch.BatchError):
                batch.prepared_source(target, self.manifest['assets'])
        self.assertEqual(self.run_batch()['counts']['blocked'], 1)
        self.assertEqual((self.backend.upload_count, self.backend.save_count), (0, 0))

    def test_segment_clock_preserves_cross_shot_carry_and_rejects_drifted_text_windows(self):
        def onset(start, end, sentence):
            return f'本段{start}—{end}秒，voiceA（低沉声线）（平稳）：“{sentence}”'

        text = '\n\n'.join([
            self.shot(1, self.vo + onset('0.12', '2.91', 'La puerta estaba abierta.')),
            self.shot(2, self.vo + self.carry),
            self.shot(3, self.vo + self.carry),
            self.shot(4, self.vo + onset('3.1', '3.4', 'Era mía.') + '\n    ' + onset('3.6', '3.9', 'La tomé.')),
        ])
        adopted = [[['start', 'La puerta estaba abierta.', 'vo', 'voiceA']],
                   [['continue', 'vo', 'voiceA']], [['continue', 'vo', 'voiceA']],
                   [['start', 'Era mía.', 'vo', 'voiceA'], ['start', 'La tomé.', 'vo', 'voiceA']]]
        target = self.add_card(30, text)
        page = self.native(target, text, adopted, 'sentence-onset/2')
        self.assertEqual([cue['role'] for cue in batch.prepared_source(target, self.manifest['assets'])[2]],
                         ['start', 'continue', 'continue', 'start', 'start'])
        for old, new in (
                ('0.12—2.91', '0.12—2'),       # continuation without an active sentence
                ('0.12—2.91', '0.12—3.2'),     # missing continuation and overlap
                ('3.1—3.4', '2.95—3.4'),      # onset belongs to the preceding shot
                ('3.6—3.9', '3.2—3.9'),       # overlapping sentences inside the last shot
                ('3.6—3.9', '3.6—4.01'),      # tail beyond the segment
                ('本段3.6—3.9', '本镜0.6—0.9'),  # two clocks in the same block
                ('分镜01 0—1秒', '分镜01 0.01—1秒'),  # first shot starts late
                ('分镜03 2—3秒', '分镜03 2.16—3秒'),  # gap between shots
                ('分镜03 2—3秒', '分镜03 1.88—3秒')):  # shot overlap
            with self.subTest(change=new), self.assertRaises(batch.BatchError):
                self.native(target, text.replace(old, new), adopted, 'sentence-onset/2')
                batch.prepared_source(target, self.manifest['assets'])
        self.native(target, text.replace('分镜03 2—', '分镜03 2.00—'), adopted, 'sentence-onset/2')
        self.assertTrue(page.is_file())
        self.assertEqual(self.run_batch()['status'], 'PASS')

    def test_serial_windows_keep_independently_rounded_cut_times(self):
        # Actual cuts at 0, 1.125 and 2.25. Shot 2's relative end rounds to 1.13.
        first = self.shot(1, '无').replace('0—1秒', '0—1.13秒')
        second = self.shot(2, self.vo + '本镜0—0.5秒，Audio1（平稳）：“Uno.”\n'
                           '    本镜0.5—1.13秒，Audio1（平稳）：“Dos.”').replace('1—2秒', '1.13—2.25秒')
        target = self.add_card(30, first + '\n\n' + second)
        target.update(narration_cue_contract='sentence-onset/2', narration_lines=[
            [], [['start', 'Uno.', 'vo', 'Audio1'], ['start', 'Dos.', 'vo', 'Audio1']]])
        _, _, cues = batch.prepared_source(target, self.manifest['assets'])
        self.assertEqual([cue['role'] for cue in cues], ['none', 'start', 'start'])

    def test_native_sentence_bindings_persisted_and_web_readback(self):
        words = '«Audio1» & <p>: respondió “sí”.\n对白：这也是原句”；Audio1（读法）：“字面。'
        other = 'Nora Audio1（现场对白；平稳说）：“Audio1 & Audio99”'
        text = '\n\n'.join(['音频：\nElías=Audio1', self.shot(1, self.vo + 'Audio1（平稳）：“' + words + '”'),
                            self.shot(2, self.vo + self.carry), self.shot(3, '无', other),
                            self.shot(4, self.os + 'voiceA（低沉声线）（内心OS；叹息）：“Ya.”'),
                            self.shot(5, self.os + self.carry.replace('上一镜旁白', '上一镜内心独白'))])
        target = self.add_card(30, text)
        self.native(target, text, [['start', words], ['continue'], ['none'], ['start', 'Ya.'], ['continue']])
        report = self.run_batch()
        self.assertEqual(report['status'], 'PASS', report['cards'])
        checks = report['cards'][0]['checks']
        self.assertEqual([(r['role'], r['audio_nodes']) for r in checks['narration_cues']],
                         [('start', [1]), ('continue', []), ('none', []), ('start', []), ('continue', [])])
        self.assertEqual(len(checks['nodes']), 3)  # resource definition, narration onset, actual dialogue
        card = self.backend.cards[30]
        self.assertIn(words, batch.inspect(card['videoPrompt']).text)
        self.manifest['assets']['Audio1']['recovery_url'] = URL
        self.assertEqual(batch.saved_narration(self.manifest, card)['narration_cues'], checks['narration_cues'])
        self.assertEqual(self.run_batch()['counts']['unchanged'], 1)
        target['requires_history_reference'] = True
        path, saved = self.root / 'manifest.json', self.root / 'saved.json'
        batch.atomic_json(path, self.manifest)
        batch.atomic_json(saved, card)
        with patch.object(batch, 'Backend', side_effect=AssertionError('offline only')):
            self.assertEqual(batch.main(['audit-source', '--manifest', str(path)]), 0)
            self.assertEqual(batch.main(['audit-saved', '--manifest', str(path), '--saved-card', str(saved)]), 0)
        prompt = card['videoPrompt']
        tag = batch.mention(report['resolved_assets']['Audio1']['props'])
        # Same body text, URL, card references and total count; the second tag has moved to a continuation.
        shifted = prompt.replace(tag + '（平稳）', '（平稳）', 1).replace(self.carry, tag + self.carry, 1)
        self.assertEqual(shifted.count(tag), prompt.count(tag))
        bad = copy.deepcopy(card)
        extra = json.loads(card['extraJson'])
        extra['workspaces']['omni']['prompt'] = bad['videoPrompt'] = shifted
        bad['extraJson'] = json.dumps(extra)
        with self.assertRaisesRegex(batch.BatchError, '句中位置'):
            batch.saved_narration(self.manifest, bad)
        self.manifest['assets']['Audio1']['recovery_url'] = URL.replace('test.mp3', 'other.mp3')
        with self.assertRaisesRegex(batch.BatchError, '音频地址'):
            batch.saved_narration(self.manifest, card)

    def test_ten_column_reactions_and_legacy_nine_column_saved_verbatim(self):
        self.manifest['assets'].update(C1=self.image_spec(1), A1=self.image_spec(2))
        speech = 'Nora Audio1（现场对白；放轻）：“Ven, Audio1.”'
        ten = '\n\n'.join([
            self.shot(1, '无', speech, reactions='C1喘了一声，A1开始低鸣。'),
            self.shot(2, '无', reactions='A1的低鸣渐轻，门合上时收住。'),
            self.shot(3, self.vo + 'Audio1（平静）：“Ya.”', reactions='无'),
        ])
        self.native(self.add_card(30, ten), ten, [['none'], ['none'], ['start', 'Ya.']])
        nine = self.shot(1, '无', speech)
        self.add_card(31, nine)['narration_cue_contract'] = 'sentence-onset/1'

        report = self.run_batch()
        self.assertEqual(report['status'], 'PASS', report['cards'])
        self.manifest['assets']['Audio1']['recovery_url'] = URL
        for ident, text, expected_nodes, expected_roles in (
                (30, ten, ['C1', 'A1', 'Audio1', 'A1', 'Audio1'], ['none', 'none', 'start']),
                (31, nine, ['Audio1'], ['none'])):
            with self.subTest(card=ident):
                checks = report['cards'][ident - 30]['checks']
                self.assertEqual([node['code'] for node in checks['nodes']], expected_nodes)
                card = self.backend.cards[ident]
                readback = batch.saved_narration(self.manifest, card)
                self.assertEqual([cue['role'] for cue in readback['narration_cues']], expected_roles)
                self.assertEqual(readback['narration_cues'], checks['narration_cues'])
                visible = text.replace('C1', '').replace('A1', '').replace('Audio1（', '（')
                self.assertEqual(batch.inspect(card['videoPrompt']).text, visible)

    def test_native_adopted_source_and_legacy_txt(self):
        text = self.shot(1, self.vo + 'Audio1（平稳）：“Uno.”')
        target = self.add_card(30, text)
        txt = target['source_file']
        page = self.native(target, text, [['start', 'Uno.']])
        target.update(source_file=txt, adopted_html=str(page))
        self.assertEqual(batch.prepared_source(target, self.manifest['assets'])[2][0]['role'], 'start')
        Path(txt).write_text(text.replace('Uno.', 'Otra.'), encoding='utf-8')
        with self.assertRaisesRegex(batch.BatchError, 'TXT'):
            batch.prepared_source(target, self.manifest['assets'])
        target.update(source_file=str(page))
        del target['adopted_html']
        self.native(target, text, [['start', 'Otra.']])
        with self.assertRaisesRegex(batch.BatchError, '原句'):
            batch.prepared_source(target, self.manifest['assets'])
        self.native(target, text, [['start', 'Uno.']])
        clean = page.read_text(encoding='utf-8')
        for bad in (clean.replace('data-narration-lines=', 'data-old='), clean + clean,
                    clean.replace(' data-narration-binding="sentence-onset/1"', ''),
                    clean.replace('sentence-onset/1', 'sentence-onset/2')):
            page.write_text(bad, encoding='utf-8')
            with self.subTest(bad=bad[:80]), self.assertRaises(batch.BatchError):
                batch.prepared_source(target, self.manifest['assets'])
        page.write_text('<pre id="prompt-EP10_A">' + html.escape(text) + '</pre>', encoding='utf-8')
        self.assertEqual(batch.prepared_source(target, self.manifest['assets'])[2], [])
        target['narration_cue_contract'] = 'sentence-onset/1'
        with self.assertRaisesRegex(batch.BatchError, '不一致'):
            batch.prepared_source(target, self.manifest['assets'])
        self.assertEqual(batch.prepared_source({'source_file': txt}, self.manifest['assets'])[2], [])

    def test_preflight_rejects_mixed_duplicate_or_orphan_narration_before_write(self):
        start = 'Audio1（平稳）：“Uno.”'
        target = self.add_card(30, '')
        target['narration_cue_contract'] = 'sentence-onset/1'
        for block in (self.shot(1, self.vo + self.carry),
                      self.shot(1, '无') + '\n\n' + self.shot(2, self.vo + self.carry),
                      self.shot(1, self.vo + start) + '\n\n'
                      + self.shot(2, self.os + self.carry.replace('旁白', '内心独白')),
                      self.shot(1, self.vo + self.carry + '\n    ' + start),
                      self.shot(1, self.vo + start + '\n    Audio1（回忆）：“Dos.”'),
                      self.shot(1, self.vo + start + '；Audio1（回忆）：“Dos.”'),
                      self.shot(1, self.vo + 'Audio1（Elías使用本人Audio1）：“Uno.”')):
            Path(target['source_file']).write_text(block, encoding='utf-8')
            with self.subTest(block=block), self.assertRaises(batch.BatchError):
                batch.prepared_source(target, self.manifest['assets'])
        self.assertEqual(self.run_batch()['counts']['blocked'], 1)
        self.assertEqual((self.backend.upload_count, self.backend.save_count), (0, 0))


class AdapterTests(unittest.TestCase):
    def test_credentials_must_match_cli_standard_path_and_not_change(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            standard = root / 'Dreama/credentials-prod.json'
            batch.atomic_json(standard, {'accessToken': 'synthetic-fixture-token'})
            other = root / 'other.json'
            batch.atomic_json(other, {'accessToken': 'synthetic-fixture-token'})
            with patch.dict(batch.os.environ, {'APPDATA': directory, 'DREAMA_TOKEN': ''}):
                with self.assertRaises(batch.BatchError):
                    batch.Backend('not-executed', str(other)).pin_login()
                backend = batch.Backend('not-executed', str(standard))
                backend.pin_login()
                backend.ensure_login()
                batch.atomic_json(standard, {'accessToken': 'synthetic-different-token'})
                with self.assertRaises(batch.BatchError):
                    backend.ensure_login()

    def test_environment_guard_is_before_project_query(self):
        backend = FakeBackend()
        backend.command = lambda args: {'environment': 'dev', 'endpoint': batch.API}
        with self.assertRaises(batch.BatchError):
            backend.start({'project_id': 10, 'project_name': '测试项目'})

    def test_pagination_short_page_does_not_mean_done(self):
        backend = batch.Backend('not-executed')
        responses = iter([{'items': [{'assetId': 1}], 'totalCount': 2},
                          {'items': [{'assetId': 2}], 'totalCount': 2}])
        backend.command = lambda args: next(responses)
        self.assertEqual([r['assetId'] for r in backend.library(10, 1)], [1, 2])

    def test_wrong_media_type_and_image_name_fail(self):
        backend = FakeBackend()
        spec = BatchTests.image_spec(1)
        spec['image_name'] = '错误形象'
        with self.assertRaises(batch.BatchError):
            backend.image(10, spec)
        backend = FakeBackend()
        original = backend.command
        backend.command = lambda args: ({'mode': 'drama', 'prompt': node({'fileType': 3, 'materialId': 201,
                                                                      'materialType': 1})}
                                         if args[:2] == ['prompt', 'assemble'] else original(args))
        with self.assertRaises(batch.BatchError):
            backend.image(10, BatchTests.image_spec(1))


if __name__ == '__main__':
    unittest.main()
