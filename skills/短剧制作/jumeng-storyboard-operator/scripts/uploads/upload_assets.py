"""Portable, explicit-consent image uploader. Python 3.10+, standard library only."""
import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import getpass
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import sys
import tempfile
import warnings
import zlib

from dreama_http import BusinessError, Client, TransportError

TYPES = {'character': 1, 'scene': 2, 'prop': 3, '1': 1, '2': 2, '3': 3}


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    project_id: int
    series_id: int
    asset_type: int
    source_dir: Path
    model_eid: str
    proportion: str
    use_system_proxy: bool
    base_dir: Path
    state_dir: Path | None = None


@dataclass(frozen=True)
class Asset:
    path: Path
    name: str
    sha256: str
    key: str


def image_dimensions(data, suffix):
    """Read encoded PNG/JPEG dimensions; this is not a pixel-quality decoder."""
    dimensions = None
    if suffix == '.png':
        if (len(data) < 33 or not data.startswith(b'\x89PNG\r\n\x1a\n')
                or data[8:16] != b'\x00\x00\x00\rIHDR'):
            raise ConfigError('PNG 文件头或尺寸字段不完整')
        dimensions = struct.unpack('>II', data[16:24])
        offset, image_data = 8, False
        while offset + 12 <= len(data):
            size = int.from_bytes(data[offset:offset + 4], 'big')
            end = offset + 12 + size
            if end > len(data):
                break
            kind = data[offset + 4:offset + 8]
            if zlib.crc32(data[offset + 4:end - 4]) & 0xffffffff != int.from_bytes(data[end - 4:end], 'big'):
                raise ConfigError('PNG 分块校验失败')
            image_data = image_data or kind == b'IDAT' and size > 0
            if kind == b'IEND':
                if size or not image_data:
                    break
                return dimensions
            offset = end
        raise ConfigError('PNG 图片数据或结束分块不完整')
    if suffix not in ('.jpg', '.jpeg') or not data.startswith(b'\xff\xd8'):
        raise ConfigError('文件扩展名与图片类型不符')
    offset = 2
    while offset < len(data):
        if data[offset] != 0xff:
            break
        while offset < len(data) and data[offset] == 0xff:
            offset += 1
        if offset >= len(data):
            break
        marker = data[offset]
        offset += 1
        if marker in (0xd8, 0xd9, 0x00):
            break
        if marker == 0x01 or 0xd0 <= marker <= 0xd7:
            continue
        if offset + 2 > len(data):
            break
        size = int.from_bytes(data[offset:offset + 2], 'big')
        if size < 2 or offset + size > len(data):
            break
        if marker in (0xc0, 0xc1, 0xc2, 0xc3, 0xc5, 0xc6, 0xc7, 0xc9, 0xca, 0xcb, 0xcd, 0xce, 0xcf):
            if size < 11 or size != 8 + 3 * data[offset + 7]:
                break
            height, width = struct.unpack('>HH', data[offset + 3:offset + 7])
            if dimensions is not None and dimensions != (width, height):
                break
            dimensions = (width, height)
        if marker == 0xda:
            if (dimensions is None or size < 8 or size != 6 + 2 * data[offset + 2]
                    or offset + size >= len(data) - 2 or not data.endswith(b'\xff\xd9')):
                break
            return dimensions
        offset += size
    raise ConfigError('JPEG 图片头、尺寸或扫描数据不完整')


def check_image_geometry(data, suffix):
    width, height = image_dimensions(data, suffix)
    if not width or not height or 5 * width < 2 * height or 2 * width > 5 * height:
        raise ConfigError(f'参考图实际尺寸 {width}×{height}，须满足 0.4 ≤ 宽÷高 ≤ 2.5；配置 proportion 不会改变图片尺寸')
    return width, height


def load_config(path):
    path = Path(path).resolve()
    try:
        raw = json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        raise ConfigError('无法读取配置，请按 config.example.json 创建 config.json') from None
    keys = {'project_id', 'series_id', 'asset_type', 'source_dir', 'model_eid',
            'proportion', 'use_system_proxy', 'state_dir'}
    if not isinstance(raw, dict) or set(raw) - keys:
        raise ConfigError('配置字段不符合示例；禁止把令牌、密码或其他凭证写入配置')
    for key in ('project_id', 'series_id'):
        if type(raw.get(key)) is not int or raw[key] <= 0:
            raise ConfigError(f'{key} 必须是目标项目中已确认的正整数 ID')
    kind = TYPES.get(str(raw.get('asset_type')))
    if not kind:
        raise ConfigError('asset_type 必须是 character、scene 或 prop')
    for key in ('source_dir', 'model_eid', 'proportion'):
        if not isinstance(raw.get(key), str) or not raw[key].strip():
            raise ConfigError(f'{key} 不能为空')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', raw['model_eid'].strip()):
        raise ConfigError('model_eid 须填写项目已确认的实际 EID，不能保留中文占位')
    if not re.fullmatch(r'[1-9]\d{0,2}:[1-9]\d{0,2}', raw['proportion']):
        raise ConfigError('proportion 必须是已确认的画幅比例，例如 16:9')
    proxy = raw.get('use_system_proxy', False)
    if type(proxy) is not bool:
        raise ConfigError('use_system_proxy 必须是 true 或 false')
    source = Path(raw['source_dir']).expanduser()
    source = (path.parent / source).resolve() if not source.is_absolute() else source.resolve()
    if not source.is_dir():
        raise ConfigError('source_dir 不存在或不是图片文件夹')
    state_dir = raw.get('state_dir')
    if state_dir is not None:
        if not isinstance(state_dir, str) or not state_dir.strip():
            raise ConfigError('state_dir 必须是当前项目的持久回执目录')
        state_dir = Path(state_dir).expanduser()
        state_dir = (path.parent / state_dir).resolve() if not state_dir.is_absolute() else state_dir.resolve()
    return Config(raw['project_id'], raw['series_id'], kind, source,
                  raw['model_eid'].strip(), raw['proportion'], proxy, path.parent, state_dir)


def plan(cfg):
    assets, names, hashes = [], set(), set()
    for path in sorted(cfg.source_dir.iterdir(), key=lambda p: p.name.casefold()):
        if not path.is_file() or path.suffix.lower() not in ('.png', '.jpg', '.jpeg'):
            continue
        try:
            data = path.read_bytes()
        except OSError:
            raise ConfigError(f'无法读取图片：{path.name}') from None
        try:
            check_image_geometry(data, path.suffix.lower())
        except ConfigError as exc:
            raise ConfigError(f'{path.name}：{exc}') from None
        name = path.stem
        if name.casefold() in names:
            raise ConfigError(f'发现同名素材：{name}；请先改名，避免同一批建出重名卡')
        names.add(name.casefold())
        digest = hashlib.sha256(data).hexdigest()
        if digest in hashes:
            raise ConfigError('本批多个名称使用同一图片；请先明确同一资产的名称和复用关系')
        hashes.add(digest)
        key = hashlib.sha256((name + '\0' + digest).encode('utf-8')).hexdigest()
        assets.append(Asset(path, name, digest, key))
    if not assets:
        raise ConfigError('此文件夹第一层没有 PNG/JPG/JPEG 图片；不会递归上传子文件夹')
    return assets


def make_payload(cfg, asset, url):
    return {'name': asset.name, 'projectId': cfg.project_id, 'seriesId': cfg.series_id,
            'type': cfg.asset_type,
            'images': [{'name': asset.name, 'resourceUrl': [url], 'isMain': 1,
                        'description': '资产卡', 'prompt': '资产卡',
                        'useModel': cfg.model_eid, 'proportion': cfg.proportion,
                        'artStyle': '', 'artStyleId': 0}]}


def valid_ids(asset_id, image_ids):
    def positive_id(value):
        return type(value) in (int, str) and str(value).isdigit() and int(value) > 0
    return (positive_id(asset_id) and isinstance(image_ids, list) and bool(image_ids)
            and all(positive_id(value) for value in image_ids))


class Receipt:
    def __init__(self, path, cfg):
        self.path = Path(path)
        self.scope = {'project_id': cfg.project_id, 'series_id': cfg.series_id, 'asset_type': cfg.asset_type}
        self.items = {}
        if self.path.exists():
            try:
                stored = json.loads(self.path.read_text(encoding='utf-8'))
                if stored['schema'] != 1 or stored['scope'] != self.scope or not isinstance(stored['items'], dict):
                    raise ValueError()
                if any(not isinstance(v, dict) or v.get('state') not in
                       ('failed', 'blocked', 'uploaded', 'creating', 'unknown', 'done') for v in stored['items'].values()):
                    raise ValueError()
                if any(v['state'] == 'done' and not valid_ids(v.get('assetId'), v.get('imageIds'))
                       for v in stored['items'].values()):
                    raise ValueError()
                self.items = stored['items']
            except (OSError, ValueError, KeyError, TypeError):
                raise ConfigError('回执损坏或属于其他项目；停止执行，不能当作空回执重传') from None

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {'schema': 1, 'scope': self.scope, 'items': self.items}
        with tempfile.NamedTemporaryFile('w', dir=self.path.parent, prefix='.receipt-',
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
            raise ConfigError('同一项目上传正在运行；请关闭其他上传进程后重试') from None
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == 'nt':
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def run_batch(cfg, assets, receipt, client, emit=print):
    stats = {'done': 0, 'reused': 0, 'skipped': 0, 'failed': 0, 'unknown': 0, 'blocked': 0}
    for asset in assets:
        item = dict(receipt.items.get(asset.key, {}), name=asset.name,
                    file=str(asset.path), sha256=asset.sha256,
                    updated_at=datetime.now(timezone.utc).isoformat())
        receipt.items[asset.key] = item
        previous = item.get('state')
        try:
            data = asset.path.read_bytes()
            if hashlib.sha256(data).hexdigest() != asset.sha256:
                raise OSError('source changed')
        except OSError:
            state = 'unknown' if previous in ('creating', 'unknown', 'done') else 'failed'
            item.update(state=state, error='source_changed_or_unreadable')
            receipt.save()
            stats[state] += 1
            emit(f'源图片不可读或预览后发生变化：{asset.name}；停止此项')
            continue
        try:
            check_image_geometry(data, asset.path.suffix.lower())
        except ConfigError as exc:
            state = 'unknown' if previous in ('creating', 'unknown', 'done') else 'blocked'
            item.update(state=state, error='image_geometry_invalid')
            receipt.save()
            stats[state] += 1
            emit(f'图片尺寸预检未通过：{asset.name}；{exc}')
            continue
        try:
            remote = client.find_asset(cfg.project_id, cfg.asset_type, asset.name, asset.sha256)
        except (BusinessError, TransportError, OSError) as exc:
            # A failed read cannot turn a potentially committed write into a retryable create.
            uncertain = previous in ('creating', 'unknown', 'done')
            state = 'unknown' if uncertain else 'blocked'
            item.update(state=state, error='remote_check_incomplete_or_conflict')
            receipt.save()
            stats[state] += 1
            emit(f'查重或源文件核验未通过：{asset.name}；{exc if not isinstance(exc, OSError) else "无法读取文件"}')
            if isinstance(exc, BusinessError) and exc.code in ('10', '10001', '401', '403'):
                break
            continue
        if remote:
            if not valid_ids(remote.get('assetId'), remote.get('imageIds')):
                item.update(state='unknown', error='remote_ids_invalid')
                receipt.save()
                stats['unknown'] += 1
                continue
            item.update(remote, state='done', action='remote_verified_reuse')
            item.pop('error', None)
            receipt.save()
            stats['skipped' if previous == 'done' else 'reused'] += 1
            emit(f'远端核验后复用：{asset.name}；assetId={item["assetId"]}')
            continue
        if previous in ('creating', 'unknown', 'done'):
            item.update(state='unknown', error='prior_write_not_resolved')
            receipt.save()
            stats['unknown'] += 1
            emit(f'历史写入仍待核对，禁止重复建卡：{asset.name}')
            continue
        related = [old for key, old in receipt.items.items()
                   if key != asset.key and old.get('state') in ('creating', 'unknown', 'done')
                   and (str(old.get('name', '')).casefold() == asset.name.casefold()
                        or old.get('sha256') == asset.sha256)]
        if related:
            # A new name/hash creates a new receipt key, not a new create permission.
            item.update(state='blocked', error='related_prior_write_not_resolved')
            receipt.save()
            stats['blocked'] += 1
            emit(f'同名或同内容的历史写入尚未核清：{asset.name}；保留旧回执，禁止重复建卡')
            continue
        try:
            if not item.get('url'):
                item['url'] = client.upload(data, asset.path.suffix.lower())
            item['state'] = 'uploaded'
        except (BusinessError, TransportError, OSError) as exc:
            item.update(state='failed', error='source_or_upload_failed')
            receipt.save()
            stats['failed'] += 1
            emit(f'读取或上传失败：{asset.name}；{exc if not isinstance(exc, OSError) else "无法读取文件"}')
            if isinstance(exc, BusinessError) and exc.code in ('10', '10001', '401', '403'):
                break
            continue
        receipt.save()
        item['state'] = 'creating'
        receipt.save()  # Persist BEFORE a potentially ambiguous remote write.
        try:
            result = client.create(make_payload(cfg, asset, item['url']))
            if (not isinstance(result, dict)
                    or not valid_ids(result.get('characterId'), result.get('imageIds'))):
                raise TransportError('建卡响应缺少素材 ID 或图片 ID')
            try:
                verified = client.find_asset(cfg.project_id, cfg.asset_type, asset.name, asset.sha256)
            except BusinessError as exc:
                raise TransportError('建卡后回读被拒绝，写入结果仍需核对') from exc
            if (not verified or str(verified['assetId']) != str(result['characterId'])
                    or {str(v) for v in verified['imageIds']} != {str(v) for v in result['imageIds']}):
                raise TransportError('建卡后未能回读相同身份和图片内容，禁止重复创建')
        except BusinessError as exc:
            item.update(state='failed', error='business_rejected', code=exc.code)
            stats['failed'] += 1
            emit(f'建卡被拒绝：{asset.name}；{exc}')
        except TransportError as exc:
            item.update(state='unknown', error='create_result_unknown')
            stats['unknown'] += 1
            emit(f'建卡结果未知：{asset.name}；{exc}；请先在网页核对，不要盲目重跑此项')
        else:
            item.update(verified, state='done', action='created_and_readback_verified')
            item.pop('error', None)
            item.pop('code', None)
            stats['done'] += 1
            emit(f'成功：{asset.name}；assetId={item["assetId"]}')
        receipt.save()
        if item.get('code') in ('10', '10001', '401', '403'):
            break
    return stats


def main(argv=None):
    parser = argparse.ArgumentParser(description='本地图片上传并建剧梦资产卡；默认仅预览，不调用生成接口')
    parser.add_argument('--config', default=str(Path(__file__).with_name('config.json')))
    parser.add_argument('--dry-run', action='store_true', help='仅本地预览，优先于 --yes')
    parser.add_argument('--interactive', action='store_true', help='预览后要求输入 UPLOAD 确认')
    parser.add_argument('--yes', action='store_true', help='明确授权执行上传及新建素材卡')
    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
        assets = plan(cfg)
        receipt_path = (cfg.state_dir or cfg.base_dir / 'receipts') / f'project_{cfg.project_id}_series_{cfg.series_id}_type_{cfg.asset_type}.json'
        receipt = Receipt(receipt_path, cfg)
        print(f'目标 projectId={cfg.project_id} / seriesId={cfg.series_id} / type={cfg.asset_type}')
        print(f'来源：{cfg.source_dir}；共 {len(assets)} 张；原文件不压缩、不裁剪、不覆盖')
        for asset in assets:
            state = receipt.items.get(asset.key, {}).get('state', 'new')
            print(f'  [{state}] {asset.name}')
        if args.dry_run or not (args.yes or args.interactive):
            print('仅预览完成。执行上传请用启动器确认，或加 --yes。没有网络请求。')
            return 0
        if not args.yes and input('确认目标项目和素材类型后，输入 UPLOAD 上传并新建素材卡：').strip() != 'UPLOAD':
            print('已取消，没有上传。')
            return 0
        session = os.environ.get('DREAMA_TOKEN', '').strip()
        if not session:
            if not sys.stdin.isatty():
                raise ConfigError('非交互执行须提供当前进程的 DREAMA_TOKEN；不要写入配置或脚本')
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter('error', getpass.GetPassWarning)
                    session = getpass.getpass('粘贴你自己的剧梦登录令牌（不显示、不保存）：')
            except getpass.GetPassWarning:
                raise ConfigError('当前终端无法隐藏输入；停止读取令牌，请换本地终端或安全注入 DREAMA_TOKEN') from None
        # Same project/type can be imported into different series; share its write lock.
        lock_path = receipt_path.parent / f'project_{cfg.project_id}_type_{cfg.asset_type}.lock'
        with run_lock(lock_path):
            # Re-read inside lock: another process may have completed since preview.
            receipt = Receipt(receipt_path, cfg)
            stats = run_batch(cfg, assets, receipt, Client(session, cfg.use_system_proxy))
        print(f'完成：新增 {stats["done"]}；复用 {stats["reused"]}；跳过 {stats["skipped"]}；失败 {stats["failed"]}；待核对 {stats["unknown"]}；冲突 {stats["blocked"]}')
        print(f'无凭证回执：{receipt_path}')
        return 1 if stats['failed'] or stats['unknown'] or stats['blocked'] else 0
    except (ConfigError, TransportError) as exc:
        print(f'停止：{exc}', file=sys.stderr)
        return 2
    except (OSError, EOFError):
        print('停止：文件权限、磁盘或交互输入异常。保留回执，先核对平台再恢复。', file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print('\n已中止。若中止于建卡阶段，先查平台，禁止盲目重复提交。', file=sys.stderr)
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
