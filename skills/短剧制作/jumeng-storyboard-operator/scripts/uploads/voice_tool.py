"""Upload custom voice samples and bind them to explicitly named character cards."""
import argparse
import csv
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import getpass
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import warnings

from dreama_voice_http import BusinessError, Client, TransportError, positive_id


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    project_id: int
    source_dir: Path
    manifest: Path
    use_system_proxy: bool
    base_dir: Path
    language: str = 'zh'
    state_dir: Path | None = None


@dataclass(frozen=True)
class Target:
    asset_id: int
    expected_name: str


@dataclass(frozen=True)
class Voice:
    name: str
    path: Path
    sha256: str
    targets: tuple[Target, ...]


def load_config(path):
    path = Path(path).resolve()
    try:
        raw = json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        raise ConfigError('无法读取配置，请按 config.example.json 创建 config.json') from None
    allowed = {'project_id', 'source_dir', 'manifest', 'use_system_proxy', 'language', 'state_dir'}
    if not isinstance(raw, dict) or set(raw) - allowed:
        raise ConfigError('配置字段不符合示例；禁止把令牌、密码或其他凭证写入配置')
    if type(raw.get('project_id')) is not int or raw['project_id'] <= 0:
        raise ConfigError('project_id 必须是已确认的正整数项目 ID')
    for key in ('source_dir', 'manifest'):
        if not isinstance(raw.get(key), str) or not raw[key].strip():
            raise ConfigError(f'{key} 不能为空')
    proxy = raw.get('use_system_proxy', False)
    if type(proxy) is not bool:
        raise ConfigError('use_system_proxy 必须是 true 或 false')
    def resolve(value):
        item = Path(value).expanduser()
        return (path.parent / item).resolve() if not item.is_absolute() else item.resolve()
    source, manifest = resolve(raw['source_dir']), resolve(raw['manifest'])
    if not source.is_dir() or not manifest.is_file():
        raise ConfigError('source_dir 或 manifest 不存在')
    language = raw.get('language', 'zh')
    if language not in ('zh', 'es'):
        raise ConfigError('language 必须为 zh 或 es')
    state = raw.get('state_dir')
    if state is not None and (not isinstance(state, str) or not state.strip()):
        raise ConfigError('state_dir 必须是非空路径')
    return Config(raw['project_id'], source, manifest, proxy, path.parent, language,
                  resolve(state) if state is not None else None)


def _valid_audio(data, suffix):
    if suffix == '.wav':
        return len(data) >= 12 and data[:4] == b'RIFF' and data[8:12] == b'WAVE'
    return data.startswith(b'ID3') or (len(data) >= 2 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0)


def load_manifest(cfg):
    expected = ['voice_name', 'audio_file', 'target_asset_ids', 'target_asset_names']
    try:
        with cfg.manifest.open('r', encoding='utf-8-sig', newline='') as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != expected:
                raise ConfigError('voices.csv 表头必须与示例完全一致')
            rows = list(reader)
    except OSError:
        raise ConfigError('无法读取 voices.csv') from None
    voices, voice_names, target_ids = [], set(), set()
    for line, row in enumerate(rows, 2):
        name, relative = row['voice_name'].strip(), row['audio_file'].strip()
        if not name or not relative:
            raise ConfigError(f'voices.csv 第 {line} 行缺少音色名或音频文件')
        if name.casefold() in voice_names:
            raise ConfigError(f'音色名重复：{name}')
        voice_names.add(name.casefold())
        path = (cfg.source_dir / relative).resolve()
        try:
            path.relative_to(cfg.source_dir)
        except ValueError:
            raise ConfigError(f'音频必须位于 source_dir 内：{relative}') from None
        if path.suffix.lower() not in ('.wav', '.mp3') or not path.is_file():
            raise ConfigError(f'仅支持 source_dir 内现有的 WAV/MP3：{relative}')
        data = path.read_bytes()
        if not _valid_audio(data, path.suffix.lower()):
            raise ConfigError(f'文件扩展名与 WAV/MP3 文件头不符：{relative}')
        ids = [v.strip() for v in row['target_asset_ids'].split(';') if v.strip()]
        names = [v.strip() for v in row['target_asset_names'].split(';') if v.strip()]
        if len(ids) != len(names):
            raise ConfigError(f'{name} 的 assetId 与精确卡名数量不一致')
        targets = []
        for asset_id, expected_name in zip(ids, names):
            if not asset_id.isdigit() or int(asset_id) <= 0 or not expected_name:
                raise ConfigError(f'{name} 的目标人物卡字段无效')
            if int(asset_id) in target_ids:
                raise ConfigError(f'同一人物卡 assetId={asset_id} 被重复分配')
            target_ids.add(int(asset_id))
            targets.append(Target(int(asset_id), expected_name))
        voices.append(Voice(name, path, hashlib.sha256(data).hexdigest(), tuple(targets)))
    if not voices:
        raise ConfigError('voices.csv 没有数据行')
    return voices


def manifest_hash(voices):
    payload = [{'name': v.name, 'file': v.path.name, 'sha256': v.sha256,
                'targets': [{'id': t.asset_id, 'name': t.expected_name} for t in v.targets]}
               for v in voices]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()


class Receipt:
    def __init__(self, path, cfg, voices):
        self.path = Path(path)
        self.scope = {'project_id': cfg.project_id, 'manifest_hash': manifest_hash(voices),
                      'language': cfg.language}
        self.voices, self.bindings = {}, {}
        if self.path.exists():
            try:
                stored = json.loads(self.path.read_text(encoding='utf-8'))
                if (stored['schema'] != 1 or (stored['scope'] != self.scope and not
                        (cfg.language == 'zh' and stored['scope'] ==
                         {k: v for k, v in self.scope.items() if k != 'language'}))):
                    raise ValueError()
                self.voices = stored['voices']
                self.bindings = stored['bindings']
                if not isinstance(self.voices, dict) or not isinstance(self.bindings, dict):
                    raise ValueError()
                for row in self.voices.values():
                    if not isinstance(row, dict) or row.get('state') not in (
                            'uploaded', 'creating', 'unknown', 'failed', 'done'):
                        raise ValueError()
                    if row['state'] == 'done' and not positive_id(row.get('voiceId')):
                        raise ValueError()
            except (OSError, ValueError, KeyError, TypeError):
                raise ConfigError('回执损坏或不属于当前项目/清单；停止执行，不能当作空回执') from None

    def voice(self, name):
        return self.voices.get(name, {})

    def set_voice(self, name, row):
        self.voices[name] = row

    def binding(self, asset_id):
        return self.bindings.get(str(asset_id), {})

    def set_binding(self, asset_id, row):
        self.bindings[str(asset_id)] = row

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {'schema': 1, 'scope': self.scope, 'voices': self.voices,
                'bindings': self.bindings, 'updated_at': datetime.now(timezone.utc).isoformat()}
        with tempfile.NamedTemporaryFile('w', dir=self.path.parent, prefix='.voice-receipt-',
                                         suffix='.tmp', encoding='utf-8', delete=False) as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
            temporary = stream.name
        os.replace(temporary, self.path)


@contextmanager
def run_lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as stream:
        stream.write(b'0')
        stream.flush()
        stream.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ConfigError('同一配置的音色工具正在运行；请先关闭其他进程') from None
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == 'nt':
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def _voice_payload(name, url, language='zh'):
    return {'name': name, 'voiceUrl': url, 'provider': 'custom', 'category': 1,
            'language': language, 'isDefault': 0, 'status': 1}


def run_uploads(cfg, voices, receipt, client, emit=print):
    stats = {'done': 0, 'reused': 0, 'skipped': 0, 'failed': 0, 'unknown': 0}
    for voice in voices:
        row = dict(receipt.voice(voice.name))
        try:
            data = voice.path.read_bytes()
            if hashlib.sha256(data).hexdigest() != voice.sha256:
                raise TransportError('预览后源音频发生变化，请重新预览')
        except (OSError, TransportError) as exc:
            old_state = row.get('state')
            row.update(state='unknown' if old_state in ('done', 'creating', 'unknown') else 'failed',
                       sha256=voice.sha256, error='source_changed_or_unreadable')
            receipt.set_voice(voice.name, row)
            receipt.save()
            stats['unknown' if old_state in ('done', 'creating', 'unknown') else 'failed'] += 1
            emit(f'源音频失败：{voice.name}；{exc if not isinstance(exc, OSError) else "无法读取文件"}')
            continue
        try:
            exact = client.find_exact_voice(voice.name, voice.sha256, cfg.language)
        except (BusinessError, TransportError) as exc:
            previous = row.get('state')
            row.update(state='unknown' if previous in ('creating', 'unknown', 'done') else 'failed',
                       sha256=voice.sha256, error='catalog_check_failed')
            receipt.set_voice(voice.name, row)
            receipt.save()
            stats['unknown' if previous in ('creating', 'unknown', 'done') else 'failed'] += 1
            emit(f'音色库核对失败：{voice.name}；{exc}')
            continue
        if row.get('state') == 'done' and (not exact or int(exact['id']) != int(row['voiceId'])):
            row.update(state='unknown', error='done_remote_missing_or_changed')
            receipt.set_voice(voice.name, row)
            receipt.save()
            stats['unknown'] += 1
            emit(f'已完成音色远端缺失或身份改变，停止：{voice.name}')
            continue
        if exact and positive_id(exact.get('id')):
            was_done = row.get('state') == 'done'
            row.update(state='done', sha256=voice.sha256, voiceId=int(exact['id']),
                       voiceUrl=str(exact.get('voiceUrl') or ''), action='reuse_exact_hash')
            receipt.set_voice(voice.name, row)
            receipt.save()
            stats['skipped' if was_done else 'reused'] += 1
            emit(f'复用同名同哈希音色：{voice.name}；voiceId={row["voiceId"]}')
            continue
        if row.get('state') in ('creating', 'unknown'):
            stats['unknown'] += 1
            emit(f'音色创建结果待核对，禁止自动重建：{voice.name}')
            continue
        row.update(sha256=voice.sha256, file=str(voice.path))
        try:
            if not row.get('voiceUrl'):
                row['voiceUrl'] = client.upload_audio(data, voice.path.suffix.lower())
            row['state'] = 'uploaded'
            receipt.set_voice(voice.name, row)
            receipt.save()
            row['state'] = 'creating'
            receipt.save()  # Persist before ambiguous createMine write.
            result = client.create_voice(_voice_payload(voice.name, row['voiceUrl'], cfg.language))
            voice_id = result.get('id') or result.get('voiceToneId') if isinstance(result, dict) else None
            if not positive_id(voice_id):
                raise TransportError('createMine 未返回有效 voiceId')
            try:
                verified = client.verified_voice(voice_id)
            except BusinessError as exc:
                raise TransportError('创建后详情回读被拒绝') from exc
            if (verified['name'] != voice.name or verified['language'] != cfg.language
                    or verified['sha256'] != voice.sha256):
                raise TransportError('创建后音色详情与本地不一致')
            row['voiceUrl'] = verified['voiceUrl']
        except BusinessError as exc:
            row.update(state='failed', error='business_rejected', code=exc.code)
            stats['failed'] += 1
            emit(f'音色创建被拒绝：{voice.name}；{exc}')
        except (TransportError, OSError) as exc:
            row.update(state='unknown', error='create_result_or_verification_unknown')
            stats['unknown'] += 1
            emit(f'音色创建结果未知：{voice.name}；{exc}；先查音色库，不要盲目重跑')
        else:
            row.update(state='done', voiceId=int(voice_id), action='created')
            row.pop('error', None)
            row.pop('code', None)
            stats['done'] += 1
            emit(f'音色创建成功：{voice.name}；voiceId={voice_id}')
        receipt.set_voice(voice.name, row)
        receipt.save()
    return stats


def run_bindings(cfg, voices, receipt, client, emit=print):
    stats = {'bound': 0, 'already': 0, 'blocked': 0, 'conflict': 0,
             'failed': 0, 'unknown': 0}
    try:
        characters = client.list_characters(cfg.project_id)
    except (BusinessError, TransportError) as exc:
        emit(f'人物素材库读取失败：{exc}')
        stats['blocked'] = sum(len(voice.targets) for voice in voices)
        return stats
    for voice in voices:
        voice_row = receipt.voice(voice.name)
        voice_id = voice_row.get('voiceId') if voice_row.get('state') == 'done' else None
        if positive_id(voice_id):
            try:
                exact = client.find_exact_voice(voice.name, voice.sha256, cfg.language)
                if not exact or int(exact['id']) != int(voice_id):
                    raise TransportError('远端音色缺失或身份改变')
            except (BusinessError, TransportError) as exc:
                emit(f'音色回读失败，阻塞绑定：{voice.name}；{exc}')
                voice_id = None
        for target in voice.targets:
            bind_row = dict(receipt.binding(target.asset_id))
            if not positive_id(voice_id):
                stats['blocked'] += 1
                emit(f'缺少已确认音色，阻塞绑定：{voice.name} → assetId={target.asset_id}')
                continue
            try:
                current = client.list_characters(cfg.project_id).get(target.asset_id)
            except (BusinessError, TransportError) as exc:
                stats['blocked'] += 1
                emit(f'人物卡写入前回读失败，阻塞：assetId={target.asset_id}；{exc}')
                continue
            if (not current or str(current.get('name') or '') != target.expected_name
                    or not positive_id(current.get('assetId') or current.get('id'))
                    or int(current.get('assetId') or current.get('id')) != target.asset_id
                    or ('projectId' in current and (not positive_id(current['projectId'])
                        or int(current['projectId']) != cfg.project_id))
                    or ('type' in current and (not positive_id(current['type'])
                        or int(current['type']) != 1))):
                stats['blocked'] += 1
                emit(f'人物卡 ID/名称不匹配，阻塞：assetId={target.asset_id}，期望「{target.expected_name}」')
                continue
            current_voice = current.get('voiceId')
            if positive_id(current_voice) and int(current_voice) == int(voice_id):
                bind_row.update(state='done', voiceId=int(voice_id), voiceName=voice.name,
                                assetName=target.expected_name, action='already_exact')
                receipt.set_binding(target.asset_id, bind_row)
                receipt.save()
                stats['already'] += 1
                continue
            if positive_id(current_voice):
                stats['conflict'] += 1
                emit(f'已有不同音色，禁止覆盖：{target.expected_name}；现 voiceId={current_voice}')
                continue
            if bind_row.get('state') in ('binding', 'unknown'):
                stats['unknown'] += 1
                emit(f'绑定结果待核对，禁止自动重复：{target.expected_name}')
                continue
            bind_row.update(state='binding', voiceId=int(voice_id), voiceName=voice.name,
                            assetName=target.expected_name)
            receipt.set_binding(target.asset_id, bind_row)
            receipt.save()  # Persist before ambiguous updateProjectLibrary write.
            try:
                client.bind_voice(cfg.project_id, target.asset_id, int(voice_id))
                try:
                    refreshed = client.list_characters(cfg.project_id).get(target.asset_id, {})
                except BusinessError as exc:
                    raise TransportError('绑定后人物卡回读被拒绝') from exc
                if (str(refreshed.get('name') or '') != target.expected_name
                        or not positive_id(refreshed.get('assetId') or refreshed.get('id'))
                        or int(refreshed.get('assetId') or refreshed.get('id')) != target.asset_id
                        or ('projectId' in refreshed and (not positive_id(refreshed['projectId'])
                            or int(refreshed['projectId']) != cfg.project_id))
                        or ('type' in refreshed and (not positive_id(refreshed['type'])
                            or int(refreshed['type']) != 1))
                        or not positive_id(refreshed.get('voiceId'))
                        or int(refreshed['voiceId']) != int(voice_id)):
                    raise TransportError('绑定写入后回读未确认目标 voiceId')
            except BusinessError as exc:
                bind_row.update(state='failed', error='business_rejected', code=exc.code)
                stats['failed'] += 1
                emit(f'绑定被拒绝：{target.expected_name}；{exc}')
            except TransportError as exc:
                bind_row.update(state='unknown', error='bind_result_unknown')
                stats['unknown'] += 1
                emit(f'绑定结果未知：{target.expected_name}；{exc}；先查人物卡，不要盲目重跑')
            else:
                bind_row.update(state='done', action='bound_and_readback_verified')
                bind_row.pop('error', None)
                bind_row.pop('code', None)
                stats['bound'] += 1
                characters[target.asset_id] = refreshed
                emit(f'绑定成功：{target.expected_name} → voiceId={voice_id}')
            receipt.set_binding(target.asset_id, bind_row)
            receipt.save()
    return stats


def _get_session():
    session = os.environ.get('DREAMA_TOKEN', '').strip()
    if session:
        return session
    if not sys.stdin.isatty():
        raise ConfigError('非交互执行须由安全环境提供当前进程 DREAMA_TOKEN；不要写入配置或脚本')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            return getpass.getpass('粘贴你自己的剧梦登录令牌（不显示、不保存）：')
    except getpass.GetPassWarning:
        raise ConfigError('当前终端无法隐藏输入；请换本地终端或安全注入 DREAMA_TOKEN') from None


def main(argv=None):
    parser = argparse.ArgumentParser(description='剧梦自定义音色上传及精确人物卡绑定；默认仅本地预览')
    parser.add_argument('--config', default=str(Path(__file__).with_name('config.json')))
    parser.add_argument('--phase', choices=('plan', 'upload', 'bind', 'all'), default='plan')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--interactive', action='store_true')
    parser.add_argument('--yes', action='store_true')
    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
        voices = load_manifest(cfg)
        receipt_path = (cfg.state_dir or cfg.base_dir / 'receipts') / f'project_{cfg.project_id}_voices.json'
        receipt = Receipt(receipt_path, cfg, voices)
        print(f'目标 projectId={cfg.project_id}；音色 {len(voices)} 个；绑定目标 {sum(len(v.targets) for v in voices)} 张人物卡')
        for voice in voices:
            print(f'  {voice.name} <- {voice.path.name}；targets={len(voice.targets)}；state={receipt.voice(voice.name).get("state", "new")}')
        phase = args.phase
        if args.dry_run or (phase == 'plan' and not args.interactive):
            print('仅本地预览完成：未读取登录信息、未联网、未上传、未绑定。')
            return 0
        if args.interactive and phase == 'plan':
            selected = input('输入 UPLOAD 仅上传、BIND 仅绑定、ALL 依次执行；其他输入取消：').strip().upper()
            phase = {'UPLOAD': 'upload', 'BIND': 'bind', 'ALL': 'all'}.get(selected, '')
            if not phase:
                print('已取消，没有联网或写入。')
                return 0
        if phase == 'plan':
            raise ConfigError('执行写操作必须明确 --phase upload、bind 或 all')
        if not args.yes:
            word = input(f'即将执行 {phase.upper()}，输入 CONFIRM 确认：').strip()
            if word != 'CONFIRM':
                print('已取消，没有联网或写入。')
                return 0
        client = Client(_get_session(), cfg.use_system_proxy)
        with run_lock(receipt_path.with_suffix('.lock')):
            receipt = Receipt(receipt_path, cfg, voices)
            upload_stats = run_uploads(cfg, voices, receipt, client) if phase in ('upload', 'all') else None
            bind_stats = run_bindings(cfg, voices, receipt, client) if phase in ('bind', 'all') else None
        if upload_stats is not None:
            print('上传阶段：' + json.dumps(upload_stats, ensure_ascii=False))
        if bind_stats is not None:
            print('绑定阶段：' + json.dumps(bind_stats, ensure_ascii=False))
        print(f'无凭证回执：{receipt_path}')
        bad = ((upload_stats and (upload_stats['failed'] or upload_stats['unknown']))
               or (bind_stats and (bind_stats['blocked'] or bind_stats['conflict']
                                   or bind_stats['failed'] or bind_stats['unknown'])))
        return 1 if bad else 0
    except (ConfigError, TransportError) as exc:
        print(f'停止：{exc}', file=sys.stderr)
        return 2
    except (OSError, EOFError):
        print('停止：文件、磁盘或交互输入异常。保留回执，先核对平台再恢复。', file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print('\n已中止。若中止于创建或绑定阶段，先查平台，禁止盲目重复。', file=sys.stderr)
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
