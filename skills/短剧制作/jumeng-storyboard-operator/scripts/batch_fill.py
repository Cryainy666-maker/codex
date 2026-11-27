"""Fill explicit existing Dreama cards from adopted text and confirmed references.

Python 3.10+, standard library. Default plan is offline. No generation endpoints.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import html
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import quote, unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent / 'uploads'))
from dreama_voice_http import API, CDN_HOST, BusinessError, Client, TransportError
from upload_assets import ConfigError, run_lock
import narration_binding

SCHEMA = 1
CANONICAL_CODE = r'(?:Image|Scene|Prop|Audio|Video|C|S|P|A)\d+'
MEDIA_FIELDS = ('imageTaskId', 'videoTaskId', 'audioTaskId', 'enhanceVideoTaskId',
                'imagePromptTaskId', 'videoPromptTaskId', 'videoList', 'audioList',
                'imageList', 'lastFrameImageList')


class BatchError(Exception):
    pass


def digest(value):
    return hashlib.sha256(value if isinstance(value, bytes) else
                          json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':')).encode('utf-8')).hexdigest()


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        raise BatchError('JSON 文件缺失、不可读或损坏；保留原记录，不按空记录继续') from None


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile('w', dir=path.parent, prefix='.batch-', suffix='.tmp',
                                         encoding='utf-8', delete=False) as stream:
            temporary = stream.name
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def keys(row, allowed, required, label):
    if not isinstance(row, dict) or set(row) - set(allowed) or set(required) - set(row):
        raise BatchError(f'{label} 字段与示例不一致；不要在清单中保存凭证')


def positive(value):
    return type(value) is int and value > 0


def local_path(base, value):
    if not isinstance(value, str) or not value.strip():
        raise BatchError('本地文件路径不能为空')
    path = Path(value).expanduser()
    return (base / path).resolve() if not path.is_absolute() else path.resolve()


def code_pattern(assets):
    codes = sorted((re.escape(code) for code in assets), key=len, reverse=True)
    return re.compile(r'(?<![A-Za-z0-9_])(?:' + '|'.join(codes + [CANONICAL_CODE]) +
                      r')(?![A-Za-z0-9_])')


def load_manifest(path):
    path = Path(path).resolve()
    data = read_json(path)
    keys(data, ('schema_version', 'batch_id', 'project_id', 'project_name', 'prompt_mode',
                'mapping_confirmed', 'assets', 'cards'),
         ('schema_version', 'batch_id', 'project_id', 'project_name', 'prompt_mode',
          'mapping_confirmed', 'assets', 'cards'), '批次')
    if (type(data['schema_version']) is not int or data['schema_version'] != SCHEMA or not positive(data['project_id'])
            or not isinstance(data['batch_id'], str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', data['batch_id'])
            or not isinstance(data['project_name'], str) or not data['project_name'].strip()
            or data['prompt_mode'] != 'drama' or data['mapping_confirmed'] is not True):
        raise BatchError('须填写真实项目身份、drama 模式和已由模型确认的映射；其他模式沿原流程')
    if not isinstance(data['assets'], dict) or not isinstance(data['cards'], list) or not data['cards']:
        raise BatchError('assets 必须是映射表，cards 必须是非空目标列表')
    for code, asset in data['assets'].items():
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,63}', code):
            raise BatchError('素材代号须为完整的字母开头代号')
        if not isinstance(asset, dict) or asset.get('kind') not in ('image', 'audio'):
            raise BatchError(f'{code} 须明确 image 或 audio 类型')
        if asset['kind'] == 'image':
            required = ('kind', 'asset_type', 'asset_id', 'image_id', 'asset_name', 'image_name')
            keys(asset, (*required, 'expected_url'), required, code)
            if (asset['asset_type'] not in (1, 2, 3) or type(asset['asset_type']) is not int
                    or not positive(asset['asset_id']) or not positive(asset['image_id'])
                    or any(not isinstance(asset[k], str) or not asset[k].strip()
                           for k in ('asset_name', 'image_name'))):
                raise BatchError(f'{code} 的素材身份不完整')
        else:
            keys(asset, ('kind', 'file', 'sha256', 'recovery_url'), ('kind', 'file'), code)
            asset['file'] = str(local_path(path.parent, asset['file']))
            if asset.get('sha256') is not None and not re.fullmatch(r'[a-f0-9]{64}', str(asset['sha256'])):
                raise BatchError(f'{code} 的预期 SHA256 无效')
            if asset.get('recovery_url'):
                resource_url(asset['recovery_url'])
    targets = set()
    for card in data['cards']:
        required = ('series_id', 'series_name', 'storyboard_id', 'name', 'source_file')
        keys(card, (*required, 'expected_before_sha256', 'requires_history_reference',
                    'segment_id', 'adopted_html', 'narration_cue_contract', 'narration_lines'), required, '目标卡')
        if (not positive(card['series_id']) or not positive(card['storyboard_id'])
                or any(not isinstance(card[k], str) or not card[k].strip()
                       for k in ('name', 'series_name'))):
            raise BatchError('每张卡须明确真实集/卡 ID 和名称')
        if card.get('expected_before_sha256') is not None and not re.fullmatch(
                r'[a-f0-9]{64}', str(card['expected_before_sha256'])):
            raise BatchError('非空卡写前指纹格式无效')
        if type(card.get('requires_history_reference', False)) is not bool:
            raise BatchError('requires_history_reference 须为 true 或 false')
        target = (card['series_id'], card['storyboard_id'])
        if target in targets:
            raise BatchError('同一目标卡在本批清单重复出现')
        targets.add(target)
        card['source_file'] = str(local_path(path.parent, card['source_file']))
        if 'adopted_html' in card:
            card['adopted_html'] = str(local_path(path.parent, card['adopted_html']))
    return data


def prepared_source(card, assets, *, readback=False):
    if card.get('requires_history_reference') and not readback:
        raise BatchError('本卡依赖历史尾帧或视频引用，沿原网页流程核实后处理；本入口跳过该卡')
    try:
        path = Path(card['source_file'])
        source = path.read_text(encoding='utf-8-sig')
        contract = card.get('narration_cue_contract')
        adopted_lines = card.get('narration_lines')
        if 'narration_cue_contract' in card and contract not in narration_binding.CONTRACTS:
            raise BatchError('未识别的旁白绑定契约')
        html_source = path.suffix.lower() in ('.html', '.htm')
        if 'narration_lines' in card and (contract != narration_binding.SERIAL
                                         or html_source or 'adopted_html' in card):
            raise BatchError('narration_lines 只用于独立采用且明确声明 sentence-onset/2 的 TXT')
        if html_source or 'adopted_html' in card:
            segment = card.get('segment_id')
            if not isinstance(segment, str) or not segment.strip():
                raise BatchError('采用原生 HTML 时须指定复制块的 segment_id')
            if html_source and 'adopted_html' in card:
                raise BatchError('直接采用 HTML 时只选择该 HTML')
            page = source if html_source else Path(card['adopted_html']).read_text(encoding='utf-8-sig')
            try:
                block, marker, adopted_lines = narration_binding.PromptBlock(segment).extract(page)
            except ValueError as exc:
                raise BatchError(str(exc)) from None
            if contract is not None and contract != marker:
                raise BatchError('批次旁白绑定契约与采用 HTML 不一致')
            if not html_source and source != block:
                raise BatchError('拆出的 TXT 与采用 HTML 对应段落不一致')
            source, contract = block, marker
        elif 'segment_id' in card:
            raise BatchError('请提供该段原生 HTML，以核对拆出的 TXT')
    except (OSError, UnicodeError):
        raise BatchError('当前采用正文文件不可读') from None
    if not source.strip() or '\x00' in source:
        raise BatchError('source_file 须为当前采用的完整纯文本复制块，不接收旧引用 HTML')
    # Normalize platform-independent newline encoding, preserve all other content.
    cues, literals = [], []
    if contract:
        try:
            parse = narration_binding.serial_positions if contract == narration_binding.SERIAL else narration_binding.cue_positions
            cues, literals = parse(source, adopted_lines)
        except ValueError as exc:
            raise BatchError(str(exc)) from None
    if any(not any(a <= m.start() < b for a, b in literals)
           for m in re.finditer(r'<(?:p|span)\b', source, re.I)):
        raise BatchError('source_file 须为当前采用的完整纯文本复制块，不接收旧引用 HTML')
    matches = [m for m in code_pattern(assets).finditer(source)
               if not any(a <= m.start() and m.end() <= b for a, b in literals)]
    missing = sorted({m.group() for m in matches} - set(assets))
    if missing:
        raise BatchError('正文代号未配置：' + ', '.join(missing))
    for cue in cues:
        positions = [m.start() for m in matches if cue['lane_start'] <= m.start() < cue['lane_end']
                     and assets[m.group()]['kind'] == 'audio']
        expected = cue['audio_offset']
        if positions != ([] if expected is None else [expected]):
            raise BatchError(f"分镜{cue['shot']:02d}的旁白标签与起声位置不一致")
    return source, matches, cues


def source_for(card, assets):
    return prepared_source(card, assets)[:2]


def resource_url(value):
    if not isinstance(value, str):
        raise BatchError('资源地址缺失')
    try:
        parsed = urlparse(value)
        port = parsed.port
    except ValueError:
        raise BatchError('资源地址端口无效') from None
    if (parsed.scheme != 'https' or parsed.hostname != CDN_HOST or parsed.username
            or parsed.password or port not in (None, 443) or parsed.fragment):
        raise BatchError('资源地址不是已确认的剧梦 HTTPS 资源域名')
    return value


class Mentions(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = ''
        self.nodes = []

    def handle_starttag(self, tag, attrs):
        if tag == 'br':
            self.text += '\n'
        fields = dict(attrs)
        if fields.get('data-node-type') == 'inline-mention':
            if tag != 'span' or len(fields) != len(attrs):
                raise BatchError('原生引用节点格式无效')
            try:
                props = json.loads(unquote(fields['data-extra-props']))
            except (KeyError, ValueError):
                raise BatchError('原生引用属性不可解析') from None
            if not isinstance(props, dict):
                raise BatchError('原生引用属性须为对象')
            self.nodes.append({'offset': len(self.text), 'value': fields.get('data-value'), 'props': props})

    def handle_data(self, value):
        self.text += value


def inspect(prompt):
    parsed = Mentions()
    parsed.feed(prompt)
    parsed.close()
    return parsed


def mention(props):
    encoded = quote(json.dumps(props, ensure_ascii=False, separators=(',', ':')), safe='')
    return ('<span data-value="' + html.escape(props.get('url', ''), quote=True) +
            '" data-node-type="inline-mention" data-extra-props="' + encoded +
            '" data-draggable="true"></span>')


def render(source, matches, assets):
    parts, cursor = [], 0
    for match in matches:
        parts.extend((html.escape(source[cursor:match.start()], quote=False),
                      mention(assets[match.group()]['props'])))
        cursor = match.end()
    parts.append(html.escape(source[cursor:], quote=False))
    return '<p>' + ''.join(parts).replace('\n', '<br>') + '</p>'


def located_nodes(source, matches, prompt):
    actual = inspect(prompt)
    expected_text, offsets, cursor = '', [], 0
    for match in matches:
        expected_text += source[cursor:match.start()]
        offsets.append(len(expected_text))
        cursor = match.end()
    expected_text += source[cursor:]
    if actual.text != expected_text or len(actual.nodes) != len(matches):
        raise BatchError('正文、引用数量或未替换代号不符')
    if any(node['offset'] != offset for node, offset in zip(actual.nodes, offsets)):
        raise BatchError('原生引用的句中位置与采用正文不一致')
    return actual.nodes


def audit(source, matches, prompt, assets, reference_assets, cues=()):
    nodes = located_nodes(source, matches, prompt)
    unique = list(dict.fromkeys(m.group() for m in matches))
    if (not isinstance(reference_assets, list) or len(reference_assets) != len(unique)
            or [r.get('autoReferenceEntityName') for r in reference_assets] != unique):
        raise BatchError('卡级资产集合或顺序与本卡正文不一致')
    details = []
    for index, (match, node) in enumerate(zip(matches, nodes)):
        code = match.group()
        wanted = assets[code]
        if node['props'] != wanted['props']:
            raise BatchError(f'第{index + 1}个引用的类型、身份、属性或句中位置不符：{code}')
        value = wanted['props'].get('url', '')
        if node['value'] != value:
            raise BatchError(f'{code} 原生引用地址不符')
        details.append({'code': code, 'index': index, 'text_offset': node['offset'],
                        'file_type': node['props']['fileType'], 'identity_verified': True})
    for code, actual_asset in zip(unique, reference_assets):
        if actual_asset != assets[code]['reference']:
            raise BatchError(f'{code} 卡级资产元数据不符')
    checks = {'text_preserved': True, 'nodes': details, 'reference_assets': len(unique)}
    if cues:
        checked = {m.start(): node for m, node in zip(matches, details)}
        checks['narration_cues'] = cue_evidence(cues, checked)
    return checks


def cue_evidence(cues, checked):
    rows = []
    for cue in cues:
        tags = [node for pos, node in checked.items()
                if cue['lane_start'] <= pos < cue['lane_end'] and node['file_type'] == 3]
        expected = checked.get(cue['audio_offset'])
        if tags != ([expected] if cue['audio_offset'] is not None else []):
            raise BatchError(f"分镜{cue['shot']:02d}的真实旁白音色标签位置或数量不符")
        rows.append({'shot': cue['shot'], **({'ordinal': cue['ordinal']} if 'ordinal' in cue else {}), 'role': cue['role'],
                     'audio_nodes': [node['index'] for node in tags]})
    return rows


def saved_narration(manifest, card):
    """Audit a cloud card already read back after UI save, without writing or logging in."""
    if not isinstance(card, dict):
        raise BatchError('请提供云端回读的单张目标卡对象')
    target = next((item for item in manifest['cards']
                   if item['storyboard_id'] == card.get('id') and item['series_id'] == card.get('seriesId')), None)
    if (target is None or card.get('projectId') != manifest['project_id']
            or card.get('name') != target['name']):
        raise BatchError('回读的项目、集或卡与本次目标不符')
    source, matches, cues = prepared_source(target, manifest['assets'], readback=True)
    if not cues:
        raise BatchError('本项核验要求本卡已采用旁白起声契约')
    prompt = card['videoPrompt']
    workspace = json.loads(card['extraJson'])['workspaces']['omni']
    if workspace['prompt'] != prompt:
        raise BatchError('已保存工作区和视频正文不一致')
    refs = workspace['referenceAssets']
    if not isinstance(refs, list) or not all(isinstance(ref, dict) for ref in refs):
        raise BatchError('缺少已保存的卡级引用列表')
    checked = {}
    for i, (m, node) in enumerate(zip(matches, located_nodes(source, matches, prompt))):
        code = m.group()
        spec = manifest['assets'][code]
        props = node['props']
        file_type = props.get('fileType')
        if spec['kind'] == 'audio':
            url = spec.get('recovery_url')
            if (not url or file_type != 3 or props.get('url') != url or node['value'] != url
                    or not any(r.get('fileType') == 3 and r.get('url') == url for r in refs)):
                raise BatchError(f'{code} 与本剧已确认音频地址或已存卡级引用不符')
        elif file_type != 1 or (props.get('materialId'), props.get('materialType')) != (spec['image_id'], spec['asset_type']):
            raise BatchError(f'{code} 与采用的图片引用不符')
        checked[m.start()] = {'index': i, 'file_type': file_type}
    return {'status': 'SAVED_NARRATION_BINDINGS_CURRENT', 'storyboard_id': card['id'],
            'source_sha256': digest(source.encode()), 'narration_cues': cue_evidence(cues, checked)}


def fields(card):
    return {key: card.get(key) or '' for key in ('videoPrompt', 'extraJson')}


def protected(card):
    return {key: value for key, value in card.items() if key not in ('videoPrompt', 'extraJson')}


def fingerprint(card):
    return digest(fields(card))


def extra_for(raw, prompt, references):
    try:
        extra = json.loads(raw) if raw else {'schemaVersion': 1, 'workspaces': {}}
    except (TypeError, ValueError):
        raise BatchError('现有 extraJson 不可解析，不能覆盖') from None
    if (not isinstance(extra, dict) or extra.get('schemaVersion') != 1
            or not isinstance(extra.get('workspaces'), dict)):
        raise BatchError('现有卡级工作区结构未知，保留原内容')
    workspace = extra['workspaces'].get('omni', {})
    if (not isinstance(workspace, dict) or (workspace and
            (workspace.get('category') != 'omni' or not isinstance(workspace.get('prompt'), str)
             or not isinstance(workspace.get('referenceAssets'), list)))):
        raise BatchError('现有 omni 工作区结构未知，保留原内容')
    workspace = dict(workspace, category='omni', prompt=prompt,
                     referenceAssets=references, source='draft')
    # Preserve unrelated root/workspace data; timestamps do not force rewrites.
    extra['workspaces']['omni'] = workspace
    return json.dumps(extra, ensure_ascii=False, separators=(',', ':'))


def matches_payload(card, payload):
    try:
        return (card.get('videoPrompt') == payload['videoPrompt'] and
                json.loads(card.get('extraJson') or '{}') == json.loads(payload['extraJson']))
    except (TypeError, ValueError):
        return False


def probe_audio(path, ffprobe):
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError:
        raise BatchError('MP3 源文件不可读') from None
    if path.suffix.lower() != '.mp3' or not data:
        raise BatchError('音频须为已准备好的非空 MP3 文件')
    if not ffprobe:
        raise BatchError('处理 MP3 须传入已检测到的 --ffprobe 程序')
    try:
        result = subprocess.run([str(ffprobe), '-v', 'error', '-show_entries',
                                 'format=duration:stream=codec_name,codec_type', '-of', 'json', str(path)],
                                capture_output=True, text=True, encoding='utf-8', timeout=45)
        info = json.loads(result.stdout)
        streams = info['streams']
        duration = float(info['format']['duration'])
        if (result.returncode or len(streams) != 1 or streams[0].get('codec_type') != 'audio'
                or streams[0].get('codec_name') != 'mp3' or not math.isfinite(duration) or duration <= 0):
            raise ValueError()
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        raise BatchError('MP3 编码、音轨或有效时长检查失败；不代表已完成听审') from None
    return {'sha256': digest(data), 'bytes': len(data), 'duration_seconds': duration}


class Backend:
    """Read/assemble with native CLI; reuse the confirmed upload/save transport."""
    def __init__(self, cli, credentials_file=None):
        self.cli = str(cli)
        self.credentials_file = credentials_file
        self.client = None
        self.login_digest = None
        self.libraries = {}
        self.images = {}

    def command(self, args):
        if self.login_digest is not None:
            self.ensure_login()
        try:
            result = subprocess.run([self.cli, *args], capture_output=True, text=True,
                                    encoding='utf-8', timeout=120,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            parsed = json.loads(result.stdout)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            raise BatchError('Dreama 查询失败或结果未知；未输出响应正文及凭证') from None
        if (result.returncode or not isinstance(parsed, dict) or parsed.get('ok') is False
                or str(parsed.get('code', '0')) != '0'):
            raise BatchError('Dreama 拒绝查询；请核对登录、权限与参数，未输出响应正文')
        result = parsed.get('result', parsed)
        if not isinstance(result, dict):
            raise BatchError('Dreama 返回结构未知，停止该项')
        return result

    def start(self, manifest):
        config = self.command(['config', 'show'])
        if config.get('environment') != 'prod' or config.get('endpoint', '').rstrip('/') != API:
            raise BatchError('Dreama 查询环境与补充客户端正式环境不同，停止执行')
        self.pin_login()
        project = self.command(['project', 'get', '--id', str(manifest['project_id'])])
        if ((project.get('id'), project.get('name'), project.get('promptMode')) !=
                (manifest['project_id'], manifest['project_name'], 'drama')):
            raise BatchError('项目身份、名称或 promptMode 与清单不符')

    def series(self, project_id, card):
        result = self.command(['series', 'get', '--id', str(card['series_id'])])
        if ((result.get('id'), result.get('projectId'), result.get('name')) !=
                (card['series_id'], project_id, card['series_name'])):
            raise BatchError('剧集身份或名称与清单不符')

    def card(self, project_id, card):
        result = self.command(['storyboard', 'list', '--series-id', str(card['series_id']),
                               '--id', str(card['storyboard_id']), '--raw'])
        rows = result.get('list', result.get('items'))
        if not isinstance(rows, list) or len(rows) != 1:
            raise BatchError('目标卡查询须精确返回一项')
        row = rows[0]
        if ((row.get('id'), row.get('projectId'), row.get('seriesId'), row.get('name')) !=
                (card['storyboard_id'], project_id, card['series_id'], card['name'])):
            raise BatchError('目标项目/集/卡身份或名称不符')
        return row

    def library(self, project_id, asset_type):
        if asset_type in self.libraries:
            return self.libraries[asset_type]
        rows, seen = [], set()
        for page in range(1, 10001):
            result = self.command(['library', 'list', '--project-id', str(project_id),
                                   '--type', str(asset_type), '--page', str(page), '--page-size', '200'])
            batch = result.get('items', result.get('list'))
            if not isinstance(batch, list):
                raise BatchError('素材库分页结构未知')
            for row in batch:
                ident = row.get('assetId')
                if not positive(ident) or ident in seen:
                    raise BatchError('素材库分页有重复或无效身份')
                if (row.get('projectId', project_id) != project_id
                        or row.get('type', asset_type) != asset_type):
                    raise BatchError('素材库返回了其他项目或类型')
                seen.add(ident)
                rows.append(row)
            total, more = result.get('totalCount', result.get('total')), result.get('hasMore')
            if more is not None and type(more) is not bool:
                raise BatchError('素材库分页完成标记无效')
            if total is not None:
                if type(total) is not int or total < len(rows):
                    raise BatchError('素材库分页总数无效')
                if total == len(rows):
                    if more is True:
                        raise BatchError('素材库分页完成标记冲突')
                    break
            if more is False:
                if total is not None and len(rows) != total:
                    raise BatchError('素材库分页未读全')
                break
            if not batch:
                if total is not None or more is True:
                    raise BatchError('素材库分页未读全')
                break
        else:
            raise BatchError('素材库分页超过上限')
        self.libraries[asset_type] = rows
        return rows

    def image(self, project_id, spec):
        identity = (spec['asset_type'], spec['asset_id'], spec['image_id'])
        if identity in self.images:
            row, image, props = self.images[identity]
        else:
            rows = [row for row in self.library(project_id, spec['asset_type'])
                    if row['assetId'] == spec['asset_id']]
            if len(rows) != 1 or not isinstance(rows[0].get('images'), list):
                raise BatchError('所选图片所属素材身份缺失或有歧义')
            row = rows[0]
            images = [image for image in row['images'] if image.get('imageId') == spec['image_id']]
            if len(images) != 1:
                raise BatchError('所选形象 ID 缺失或有歧义')
            image = images[0]
            assembled = self.command(['prompt', 'assemble', '--project-id', str(project_id),
                                      '--kind', 'image', '--prompt', spec['image_name'], '--ref',
                                      f"{spec['asset_id']}:{spec['image_id']}:{spec['image_name']}"])
            parsed = inspect(assembled.get('prompt', ''))
            if (assembled.get('failed') or len(parsed.nodes) != 1 or parsed.text.strip()
                    or assembled.get('mode', 'drama') != 'drama'):
                raise BatchError('Dreama 图片引用组装结果不唯一或含额外正文')
            props = parsed.nodes[0]['props']
            if (props.get('fileType'), props.get('materialType'), props.get('materialId')) != (
                    1, spec['asset_type'], spec['image_id']):
                raise BatchError('Dreama 组装图片与指定类型/形象 ID 不一致')
            self.images[identity] = (row, image, props)
        urls = image.get('resourceUrl')
        if (row.get('name') != spec['asset_name'] or image.get('name') != spec['image_name']
                or not isinstance(urls, list) or len(urls) != 1):
            raise BatchError('图片实际名称或资源地址有歧义')
        url = resource_url(urls[0])
        if spec.get('expected_url') and url != spec['expected_url']:
            raise BatchError('图片地址已变化，须重新确认采用关系')
        ref = {'url': url, 'fileType': 1, 'materialId': spec['image_id'],
               'materialType': spec['asset_type'], 'pinnedSortId': spec['image_id'],
               'displayName': image['name'], 'name': image['name'], 'fileName': image['name'],
               'sourceMaterialId': spec['asset_id'], 'sourceMaterialType': spec['asset_type'],
               'sourceMaterialName': row['name'], 'displayLabel': image['name']}
        return {'props': props, 'reference': ref}

    def current_token(self):
        appdata = os.environ.get('APPDATA')
        if not appdata:
            raise BatchError('本批处理认证适配目前已验证 Windows Dreama 标准登录；其他环境沿原流程')
        path = (Path(appdata) / 'Dreama/credentials-prod.json').resolve()
        if self.credentials_file and Path(self.credentials_file).resolve() != path:
            raise BatchError('凭据路径必须与当前 Dreama 正式环境标准文件相同，不能混用账号')
        stored = read_json(path)
        token = stored.get('accessToken') if isinstance(stored, dict) else None
        if not isinstance(token, str) or not token.strip():
            raise BatchError('Dreama 当前正式环境凭据缺失；请先按官方入口登录')
        token = token.strip()
        supplied = os.environ.get('DREAMA_TOKEN', '').strip()
        if supplied and supplied != token:
            raise BatchError('当前进程令牌与 Dreama 登录不一致；请统一身份后执行')
        return token

    def pin_login(self):
        token = self.current_token()
        self.login_digest = digest(token.encode('utf-8'))
        self.client = Client(token)

    def ensure_login(self):
        if self.login_digest != digest(self.current_token().encode('utf-8')):
            raise BatchError('运行期间 Dreama 登录已切换，停止本批并保留记录')

    def transport(self):
        if self.client is None:
            raise BatchError('须先核当前 CLI 环境、项目与登录，再进行平台请求')
        self.ensure_login()
        return self.client

    def remote_hash(self, url):
        return self.transport().remote_hash(resource_url(url))

    def upload(self, path, expected_hash):
        data = Path(path).read_bytes()
        if digest(data) != expected_hash:
            raise BatchError('MP3 在预检后已变化，停止该项')
        return self.transport().upload_audio(data, '.mp3')

    def save_card(self, payload):
        return self.transport()._api('/storyboard/api/save', payload)


class State:
    def __init__(self, directory, manifest):
        self.directory = Path(directory)
        self.path = self.directory / 'state.json'
        scope = {'batch_id': manifest['batch_id'], 'project_id': manifest['project_id']}
        self.data = read_json(self.path) if self.path.exists() else {
            'schema_version': SCHEMA, 'scope': scope, 'assets': {}, 'cards': {}}
        if (not isinstance(self.data, dict) or type(self.data.get('schema_version')) is not int
                or self.data.get('schema_version') != SCHEMA
                or self.data.get('scope') != scope
                or any(not isinstance(self.data.get(k), dict) for k in ('assets', 'cards'))
                or any(not isinstance(v, dict) for k in ('assets', 'cards') for v in self.data[k].values())):
            raise BatchError('状态文件属于其他批次或已损坏；不能重置后继续')
        self.validate()

    def validate(self):
        def sha(value):
            return isinstance(value, str) and re.fullmatch(r'[a-f0-9]{64}', value)
        for code, row in self.data['assets'].items():
            if (not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,63}', code)
                    or row.get('status') not in ('uploading', 'uploaded', 'unknown', 'done')
                    or not sha(row.get('sha256')) or not positive(row.get('bytes'))
                    or type(row.get('duration_seconds')) not in (int, float)
                    or not math.isfinite(row['duration_seconds']) or row['duration_seconds'] <= 0):
                raise BatchError('音频状态或必要指纹损坏，停止执行，不重新上传')
            if row.get('status') in ('uploaded', 'done') and not row.get('url'):
                raise BatchError('已上传状态缺少地址，停止执行')
            if row.get('url'):
                resource_url(row['url'])
        for key, row in self.data['cards'].items():
            if (not re.fullmatch(r'[1-9]\d*:[1-9]\d*', key)
                    or row.get('status') not in ('writing', 'unknown', 'done')
                    or not sha(row.get('source_sha256'))):
                raise BatchError('卡片状态或必要指纹损坏，停止执行，不重新提交')
            if row['status'] == 'done' and not sha(row.get('after_sha256')):
                raise BatchError('完成状态缺少保存指纹，停止执行')
            if row['status'] in ('writing', 'unknown') or 'pending' in row:
                payload = row.get('pending')
                series, card = map(int, key.split(':'))
                if (not isinstance(payload, dict)
                        or set(payload) != {'id', 'seriesId', 'videoPrompt', 'extraJson'}
                        or payload['id'] != card or payload['seriesId'] != series
                        or not isinstance(payload['videoPrompt'], str) or not isinstance(payload['extraJson'], str)
                        or not sha(row.get('before_sha256')) or not sha(row.get('protected_sha256'))):
                    raise BatchError('待核写入记录不完整或目标不符，停止执行')

    def save(self):
        self.validate()
        atomic_json(self.path, self.data)


def resolve_audio(code, spec, state, backend, ffprobe, apply):
    info = probe_audio(spec['file'], ffprobe)
    if spec.get('sha256') and spec['sha256'] != info['sha256']:
        raise BatchError('MP3 与已确认的文件指纹不一致')
    old = state.data['assets'].get(code, {})
    if old and old.get('sha256') != info['sha256'] and old.get('status') != 'done':
        raise BatchError('同代号旧上传仍未核清，不覆盖旧状态')
    row = old if old.get('sha256') == info['sha256'] else dict(info, status='new')
    if not row.get('url') and not spec.get('recovery_url'):
        same = [value for value in state.data['assets'].values()
                if value.get('sha256') == info['sha256'] and value.get('url')]
        if same:
            row = dict(row, url=same[0]['url'])
        elif any(value.get('sha256') == info['sha256'] and value.get('status') in ('uploading', 'unknown')
                 for value in state.data['assets'].values()):
            raise BatchError('同内容的历史上传结果未知，先核实原上传，不以新代号重复上传')
    url = row.get('url') or spec.get('recovery_url')
    if row.get('url') and spec.get('recovery_url') and row['url'] != spec['recovery_url']:
        raise BatchError('恢复地址与现有回执冲突')
    if url:
        if backend.remote_hash(url) != info['sha256']:
            raise BatchError('远端 MP3 哈希不符，保留旧回执，不重复上传')
    elif row.get('status') in ('uploading', 'unknown', 'uploaded', 'done'):
        raise BatchError('历史上传结果未知且无地址，须先核实并补 recovery_url；禁止重传')
    elif not apply:
        raise BatchError('MP3 尚未上传；check 不上传文件')
    else:
        row = dict(info, status='uploading')
        state.data['assets'][code] = row
        state.save()
        try:
            url = backend.upload(spec['file'], info['sha256'])
            row.update(status='uploaded', url=resource_url(url))
            state.save()
            if backend.remote_hash(url) != info['sha256']:
                raise BatchError('新上传 MP3 的远端哈希不符')
        except (BatchError, BusinessError, TransportError, OSError):
            row['status'] = 'unknown'
            state.save()
            raise
    row.update(info, url=url, status='done', file=spec['file'])
    state.data['assets'][code] = row
    state.save()
    name = Path(spec['file']).name
    props = {'url': url, 'fileType': 3, 'materialType': 0, 'materialId': 0,
             'displayName': name, 'name': name, 'fileName': name,
             'fileSizeBytes': info['bytes'], 'durationSeconds': info['duration_seconds'],
             'assetSource': 'local-upload'}
    return {'props': props, 'reference': {**props, 'displayLabel': '【音频】' + name}}


def resolve_asset(code, manifest, state, backend, ffprobe, apply):
    spec = manifest['assets'][code]
    asset = (backend.image(manifest['project_id'], spec) if spec['kind'] == 'image' else
             resolve_audio(code, spec, state, backend, ffprobe, apply))
    asset['reference'].update(id='pcli_' + digest([manifest['project_id'], code])[:14],
                              autoReferenceEntityName=code)
    return asset


def run(manifest, directory, backend, ffprobe=None, apply=False):
    state = State(directory, manifest)
    report = {'schema_version': SCHEMA, 'batch_id': manifest['batch_id'], 'project_id': manifest['project_id'],
              'operation': 'apply' if apply else 'check', 'started_at': datetime.now(timezone.utc).isoformat(),
              'cards': [], 'platform_global_mapping_written': False, 'generation_requested': False,
              'generation_settings_verified': False, 'media_quality_verified': False}
    report['status'] = 'RUNNING'
    atomic_json(state.directory / 'report.json', report)
    try:
        backend.start(manifest)
    except (BatchError, BusinessError, TransportError, OSError) as exc:
        report.update(status='STOPPED', error=safe_error(exc))
        atomic_json(state.directory / 'report.json', report)
        raise
    resolved, asset_errors, series_checked = {}, {}, set()
    for target in manifest['cards']:
        key = f"{target['series_id']}:{target['storyboard_id']}"
        item = {'key': key, 'name': target['name'], 'source_file': target['source_file']}
        report['cards'].append(item)
        prior = state.data['cards'].get(key, {})
        submitting = False
        previously_uncertain = prior.get('status') in ('writing', 'unknown')
        try:
            source, occurrences, cues = prepared_source(target, manifest['assets'])
            item.update(source_sha256=digest(source.encode('utf-8')),
                        reference_occurrences=len(occurrences))
            series_key = (target['series_id'], target['series_name'])
            if series_key not in series_checked:
                backend.series(manifest['project_id'], target)
                series_checked.add(series_key)
            current = backend.card(manifest['project_id'], target)
            item['before_sha256'] = fingerprint(current)
            item['before'] = {'fields': fields(current), 'protected_sha256': digest(protected(current))}
            # Reconcile the previous submission before considering a changed manifest.
            if prior.get('status') in ('writing', 'unknown'):
                if (not matches_payload(current, prior['pending'])
                        or prior['protected_sha256'] != digest(protected(current))):
                    raise BatchError('前次写入结果尚未核清；只回读，不重新提交')
                prior.update(status='done', after_sha256=fingerprint(current), action='reconciled')
                state.save()
                previously_uncertain = False
            if any(current.get(k) for k in MEDIA_FIELDS):
                raise BatchError('卡片已有媒体或任务，保留现状，交回当前业务流程核实')
            # Reject unrelated nonempty changes before any upload.
            owned = prior.get('status') == 'done' and prior.get('after_sha256') == fingerprint(current)
            explicit = target.get('expected_before_sha256') == fingerprint(current)
            if not owned and not explicit and any(fields(current).values()):
                raise BatchError('非空卡或人工修改未获当前写前指纹授权，保留原内容')
            codes = list(dict.fromkeys(m.group() for m in occurrences))
            for code in codes:
                if code in asset_errors:
                    raise BatchError(f'{code}：' + asset_errors[code])
                if code not in resolved:
                    try:
                        resolved[code] = resolve_asset(code, manifest, state, backend, ffprobe, apply)
                    except (BatchError, BusinessError, TransportError, OSError) as exc:
                        asset_errors[code] = safe_error(exc)
                        raise BatchError(f'{code}：' + asset_errors[code]) from None
            prompt = render(source, occurrences, resolved)
            references = [resolved[code]['reference'] for code in codes]
            extra = extra_for(current.get('extraJson'), prompt, references)
            payload = {'id': target['storyboard_id'], 'seriesId': target['series_id'],
                       'videoPrompt': prompt, 'extraJson': extra}
            item['checks'] = audit(source, occurrences, prompt, resolved, references, cues)
            if matches_payload(current, payload):
                item['status'] = 'unchanged'
            elif not apply:
                item.update(status='needs_apply', expected_before_sha256=fingerprint(current))
                continue
            else:
                fresh = backend.card(manifest['project_id'], target)
                if fresh != current:
                    raise BatchError('写入前卡片已变化，保留新修改，停止该卡')
                fresh_source, _, fresh_cues = prepared_source(target, manifest['assets'])
                if fresh_source != source or fresh_cues != cues:
                    raise BatchError('写入前采用正文已变化，停止该卡')
                for code in codes:
                    spec = manifest['assets'][code]
                    if spec['kind'] == 'audio' and digest(Path(spec['file']).read_bytes()) != state.data['assets'][code]['sha256']:
                        raise BatchError('写入前本地 MP3 已变化，停止该卡')
                prior = {'status': 'writing', 'pending': payload,
                         'before_sha256': fingerprint(current), 'protected_sha256': digest(protected(current)),
                         'source_sha256': item['source_sha256']}
                state.data['cards'][key] = prior
                state.save()  # Must precede every mutation; failure here performs no write.
                submitting = True
                backend.save_card(payload)
                current = backend.card(manifest['project_id'], target)
                item['after'] = {'fields': fields(current), 'protected_sha256': digest(protected(current))}
                if not matches_payload(current, payload):
                    raise BatchError('提交后正文或卡级资产回读不一致')
                if protected(fresh) != protected(current):
                    raise BatchError('保存后其他卡字段发生变化，须核实，不重提')
                item['status'] = 'saved'
            parsed_extra = json.loads(current['extraJson'])
            actual_workspace = parsed_extra['workspaces']['omni']
            item['checks'] = audit(source, occurrences, current['videoPrompt'], resolved,
                                   actual_workspace['referenceAssets'], cues)
            if actual_workspace['prompt'] != current['videoPrompt']:
                raise BatchError('卡级工作区正文与 videoPrompt 不一致')
            if apply or owned:
                prior.update(status='done', after_sha256=fingerprint(current),
                             source_sha256=item['source_sha256'], action=item['status'])
                state.data['cards'][key] = prior
                state.save()
            item['after_sha256'] = fingerprint(current)
        except (BatchError, BusinessError, TransportError, OSError, KeyError, TypeError, ValueError) as exc:
            item.update(status='unknown' if submitting or previously_uncertain
                        else 'blocked', error=safe_error(exc))
            if submitting:
                state.data['cards'][key]['status'] = 'unknown'
                state.save()
        # Full per-card evidence is local; stdout remains one compact summary.
        atomic_json(state.directory / 'report.json', report)
    report['counts'] = {status: sum(card['status'] == status for card in report['cards'])
                        for status in ('saved', 'unchanged', 'needs_apply', 'blocked', 'unknown')}
    report['status'] = 'PASS' if all(c['status'] in ('saved', 'unchanged') for c in report['cards']) else 'NEEDS_ATTENTION'
    report['asset_errors'] = asset_errors
    report['finished_at'] = datetime.now(timezone.utc).isoformat()
    report['resolved_assets'] = resolved
    atomic_json(state.directory / 'report.json', report)
    atomic_json(state.directory / 'runs' / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '.json'), report)
    return report


def safe_error(exc):
    if isinstance(exc, (BatchError, BusinessError, TransportError)):
        return str(exc)
    return '本地文件、状态或远端结构异常；未输出响应正文及凭证'


def offline_plan(manifest, ffprobe):
    cards, audio, errors = [], {}, []
    for card in manifest['cards']:
        try:
            source, occurrences = source_for(card, manifest['assets'])
            cards.append({'series_id': card['series_id'], 'storyboard_id': card['storyboard_id'],
                          'source_sha256': digest(source.encode()), 'references': [m.group() for m in occurrences]})
        except BatchError as exc:
            errors.append({'card': card['storyboard_id'], 'error': str(exc)})
    for code, spec in manifest['assets'].items():
        if spec['kind'] == 'audio':
            try:
                info = probe_audio(spec['file'], ffprobe)
                if spec.get('sha256') and info['sha256'] != spec['sha256']:
                    raise BatchError('MP3 指纹与预期不符')
                audio[code] = info
            except BatchError as exc:
                errors.append({'asset': code, 'error': str(exc)})
    return {'status': 'PLAN_READY' if not errors else 'NEEDS_ATTENTION', 'cards': cards,
            'audio': audio, 'errors': errors, 'credentials_read': False, 'network_used': False,
            'platform_written': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', nargs='?', choices=('plan', 'check', 'apply', 'audit-source', 'audit-saved'), default='plan')
    parser.add_argument('--saved-card', help='网页保存后由本卡云端回读的 JSON 对象')
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--cli', help='当前工作流 tools.dreama 实际程序')
    parser.add_argument('--ffprobe', help='已检测到的 FFprobe 程序；有 MP3 时必需')
    parser.add_argument('--state-dir', help='本项目持久记录目录；同一批次续做始终复用')
    parser.add_argument('--credentials-file', help='与 CLI 当前 prod 登录一致的凭据文件路径；不接收令牌文本')
    parser.add_argument('--yes', action='store_true', help='仅 apply 的明确执行开关，不代替业务授权')
    args = parser.parse_args(argv)
    try:
        manifest = load_manifest(args.manifest)
        if args.phase == 'audit-source':
            cards = []
            for target in manifest['cards']:
                source, _, cues = prepared_source(target, manifest['assets'], readback=True)
                if not cues:
                    raise BatchError('本项核验要求本卡已采用旁白起声契约')
                cards.append({'storyboard_id': target['storyboard_id'], 'source_sha256': digest(source.encode()),
                              'narration_cues': [{k: c[k] for k in ('shot', 'ordinal', 'role') if k in c} for c in cues]})
            print(json.dumps({'status': 'SOURCE_NARRATION_BINDINGS_CURRENT', 'cards': cards}, ensure_ascii=False))
            return 0
        if args.phase == 'audit-saved':
            if not args.saved_card:
                raise BatchError('请提供已存卡回读 JSON --saved-card')
            print(json.dumps(saved_narration(manifest, read_json(args.saved_card)), ensure_ascii=False))
            return 0
        directory = (Path(args.state_dir).resolve() if args.state_dir else
                     Path(args.manifest).resolve().parent / '剧梦批处理' / manifest['batch_id'])
        if args.phase == 'plan':
            result = offline_plan(manifest, args.ffprobe)
            atomic_json(directory / 'plan.json', result)
            print(json.dumps({'status': result['status'], 'cards': len(result['cards']),
                              'audio': len(result['audio']), 'exceptions': result['errors'],
                              'report': str(directory / 'plan.json'), 'network_used': False,
                              'credentials_read': False, 'platform_written': False}, ensure_ascii=False))
            return 0 if result['status'] == 'PLAN_READY' else 1
        if args.phase == 'apply' and not args.yes:
            raise BatchError('apply 须明确 --yes；默认 plan 完全离线，不弹出逐项确认')
        cli = args.cli or shutil.which('Dreama')
        if not cli:
            raise BatchError('未检测到 Dreama，请传入当前工作流已配置的 --cli 程序')
        with run_lock(directory / 'batch.lock'):
            result = run(manifest, directory, Backend(cli, args.credentials_file), args.ffprobe,
                         apply=args.phase == 'apply')
        print(json.dumps({'status': result['status'], 'counts': result['counts'],
                          'exceptions': [{k: row[k] for k in ('key', 'name', 'status', 'error') if k in row}
                                         for row in result['cards'] if row['status'] not in ('saved', 'unchanged')],
                          'report': str(directory / 'report.json'), 'generation_requested': False}, ensure_ascii=False))
        return 0 if result['status'] == 'PASS' else 1
    except (BatchError, ConfigError, BusinessError, TransportError) as exc:
        print(json.dumps({'status': 'STOPPED', 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    except (OSError, EOFError, ValueError, KeyError, TypeError):
        print('{"status":"STOPPED","error":"文件或磁盘异常；保留状态，先核平台再恢复"}', file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print('{"status":"INTERRUPTED","error":"保留中断记录；先回读对账，禁止盲目重提"}', file=sys.stderr)
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
