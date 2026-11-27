"""Confirmed Dreama endpoints for custom voices and character bindings."""
import hashlib
import io
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
import uuid

API = 'https://jzzm.duanju.com/gw'
STORAGE = 'https://up-z2.qiniup.com'
CDN_HOST = 'jzinnovation.jxbaobian.cn'
CDN = 'https://' + CDN_HOST


class BusinessError(Exception):
    def __init__(self, code):
        self.code = str(code) if re.fullmatch(r'-?\d+', str(code)) else 'unknown'
        hint = {'10': '登录失效', '401': '登录失效', '403': '权限不足',
                '10001': '登录或权限异常'}.get(self.code, '请核对权限及参数')
        super().__init__(f'平台拒绝请求 code={self.code}（{hint}）')


class TransportError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def multipart(fields, data, suffix):
    boundary = '----DreamaVoice' + uuid.uuid4().hex
    mime = 'audio/mpeg' if suffix == '.mp3' else 'audio/wav'
    body = io.BytesIO()
    for key, value in fields.items():
        body.write((f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"'
                    f'\r\n\r\n{value}\r\n').encode('utf-8'))
    body.write((f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                f'filename="voice{suffix}"\r\nContent-Type: {mime}\r\n\r\n').encode('ascii'))
    body.write(data)
    body.write(f'\r\n--{boundary}--\r\n'.encode('ascii'))
    return body.getvalue(), f'multipart/form-data; boundary={boundary}'


def positive_id(value):
    return type(value) in (int, str) and str(value).isdigit() and int(value) > 0


class Client:
    def __init__(self, session, use_system_proxy=False):
        session = session.strip()
        if session.lower().startswith('bearer '):
            session = session[7:].strip()
        if not session or '\r' in session or '\n' in session:
            raise TransportError('登录令牌为空或格式无效；不会发送请求')
        self._session = session
        proxy = urllib.request.ProxyHandler() if use_system_proxy else urllib.request.ProxyHandler({})
        self._opener = urllib.request.build_opener(
            proxy, NoRedirect(), urllib.request.HTTPSHandler(context=ssl.create_default_context()))

    def _post(self, url, body, content_type, authorized=False):
        if authorized and not url.startswith(API + '/'):
            raise TransportError('禁止向其他地址发送剧梦登录信息')
        if not (url.startswith(API + '/') or url == STORAGE):
            raise TransportError('请求地址不在允许列表')
        headers = {'Content-Type': content_type}
        if authorized:
            headers['Authorization'] = self._session
        request = urllib.request.Request(url, data=body, headers=headers, method='POST')
        try:
            with self._opener.open(request, timeout=120) as response:
                result = json.loads(response.read().decode('utf-8'))
        except urllib.error.HTTPError as exc:
            raise TransportError(f'HTTP {exc.code}；未输出响应正文，请核对登录、权限和网络') from None
        except (urllib.error.URLError, OSError, UnicodeError, ValueError):
            raise TransportError('网络、TLS 证书或响应格式异常；未输出凭证及响应正文') from None
        if not isinstance(result, dict):
            raise TransportError('平台响应格式不符合预期')
        return result

    def _api(self, route, payload):
        result = self._post(API + route,
                            json.dumps(payload, ensure_ascii=False).encode('utf-8'),
                            'application/json; charset=utf-8', authorized=True)
        if str(result.get('code')) != '0':
            if result.get('code') is None:
                raise TransportError('平台响应缺少业务状态码')
            raise BusinessError(result['code'])
        return result.get('result')

    def _api_get(self, route, query):
        url = API + route + '?' + urllib.parse.urlencode(query)
        request = urllib.request.Request(url, headers={'Authorization': self._session}, method='GET')
        try:
            with self._opener.open(request, timeout=90) as response:
                result = json.loads(response.read().decode('utf-8'))
        except urllib.error.HTTPError as exc:
            raise TransportError(f'HTTP {exc.code}；未输出响应正文，请核对登录、权限和网络') from None
        except (urllib.error.URLError, OSError, UnicodeError, ValueError):
            raise TransportError('网络、TLS 证书或响应格式异常；未输出凭证及响应正文') from None
        if not isinstance(result, dict) or result.get('code') is None:
            raise TransportError('平台响应格式不符合预期')
        if str(result.get('code')) != '0':
            raise BusinessError(result['code'])
        return result.get('result')

    def upload_audio(self, data, suffix):
        result = self._api('/user/resource/getOssToken', {'category': 'audioAssets'})
        oss = result.get('item') if isinstance(result, dict) else None
        if not isinstance(oss, dict) or not oss.get('token'):
            raise TransportError('未取得临时音频上传凭据')
        bucket = str(oss.get('bucketName', ''))
        if not re.fullmatch(r'[A-Za-z0-9_-]+', bucket):
            raise TransportError('平台返回的存储桶字段无效')
        key = f'{bucket}/voice/{uuid.uuid4().hex}{suffix}'
        body, content_type = multipart({'token': oss['token'], 'key': key}, data, suffix)
        uploaded = self._post(STORAGE, body, content_type)
        if uploaded.get('error') or (uploaded.get('key') and uploaded.get('key') != key):
            raise TransportError('云存储拒绝上传或返回路径不一致')
        return f'{CDN}/{key}'

    def create_voice(self, payload):
        return self._api('/storyboard/voiceTone/createMine', payload)

    def _list_mine(self):
        rows, seen, page = [], set(), 1
        while page <= 10000:
            result = self._api('/storyboard/voiceTone/listMine',
                               {'page': page, 'size': 500, 'provider': 'custom'})
            if not isinstance(result, dict):
                raise TransportError('音色库分页响应格式未知')
            batch = result.get('items') if 'items' in result else result.get('list')
            if not isinstance(batch, list):
                raise TransportError('音色库分页缺少列表')
            for row in batch:
                voice_id = (row.get('id') or row.get('voiceToneId')) if isinstance(row, dict) else None
                if not positive_id(voice_id) or int(voice_id) in seen:
                    raise TransportError('音色库分页出现无效或重复音色')
                seen.add(int(voice_id))
                rows.append(row)
            total = result.get('totalCount')
            more = result.get('hasMore')
            if more is not None and type(more) is not bool:
                raise TransportError('音色库分页标记无效')
            if total is not None:
                if type(total) is not int or total < 0 or len(rows) > total:
                    raise TransportError('音色库总数无效')
                if len(rows) == total:
                    if more is True:
                        raise TransportError('音色库分页完成标记冲突')
                    return rows
            if more is not None:
                if type(more) is not bool:
                    raise TransportError('音色库分页标记无效')
                if not more:
                    if total is not None and len(rows) != total:
                        raise TransportError('音色库未读全')
                    return rows
            if not batch:
                if total is not None or more is True:
                    raise TransportError('音色库未读全')
                return rows
            page += 1
        raise TransportError('音色库分页超过安全上限')

    def detail_voice(self, voice_id):
        if not positive_id(voice_id):
            raise TransportError('voiceId 无效')
        result = self._api_get('/storyboard/voiceTone/detail', {'id': int(voice_id)})
        if not isinstance(result, dict):
            raise TransportError('音色详情格式未知')
        return result

    def verified_voice(self, voice_id):
        row = self.detail_voice(voice_id)
        actual_id = row.get('id') or row.get('voiceToneId')
        name, language, url = row.get('name'), row.get('language'), row.get('voiceUrl')
        if (not positive_id(actual_id) or int(actual_id) != int(voice_id)
                or not isinstance(name, str) or not name
                or not isinstance(language, str) or not language
                or not isinstance(url, str) or not url):
            raise TransportError('音色详情身份、名称、语种或地址缺失')
        return {'id': int(actual_id), 'name': name, 'language': language,
                'voiceUrl': url, 'sha256': self.remote_hash(url)}

    def find_exact_voice(self, name, digest, language='zh'):
        matches = []
        for row in self._list_mine():
            item = self.verified_voice(row.get('id') or row.get('voiceToneId'))
            if item['name'] == name or item['sha256'] == digest:
                matches.append(item)
        if not matches:
            return None
        if (len(matches) != 1 or matches[0]['name'] != name
                or matches[0]['sha256'] != digest or matches[0]['language'] != language):
            raise TransportError('音色名称、内容或语种冲突；请核对并将清单合并至已有标准名称')
        return matches[0]

    def remote_hash(self, url):
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != 'https' or parsed.hostname != CDN_HOST:
            raise TransportError('远端音频地址不是剧梦已确认的资源域名')
        request = urllib.request.Request(url, method='GET')
        try:
            digest = hashlib.sha256()
            with self._opener.open(request, timeout=180) as response:
                for chunk in iter(lambda: response.read(1024 * 1024), b''):
                    digest.update(chunk)
            return digest.hexdigest()
        except (urllib.error.HTTPError, urllib.error.URLError, OSError):
            raise TransportError('远端音频读取失败；未输出响应正文') from None

    def list_characters(self, project_id):
        output, page, size = {}, 1, 200
        while page <= 100:
            result = self._api('/storyboard/api/projectLibraryList',
                               {'projectId': int(project_id), 'type': 1,
                                'page': page, 'size': size})
            batch = result if isinstance(result, list) else (
                result.get('items') if isinstance(result, dict) and 'items' in result
                else result.get('list') if isinstance(result, dict) else None)
            if not isinstance(batch, list):
                raise TransportError('人物素材库响应格式不符合预期')
            for row in batch:
                asset_id = (row.get('assetId') or row.get('id')) if isinstance(row, dict) else None
                if not positive_id(asset_id) or int(asset_id) in output:
                    raise TransportError('人物素材库出现无效或重复 assetId')
                if ('projectId' in row and (not positive_id(row['projectId'])
                                            or int(row['projectId']) != int(project_id))):
                    raise TransportError('人物素材库项目 ID 不匹配')
                if 'type' in row and (not positive_id(row['type']) or int(row['type']) != 1):
                    raise TransportError('人物素材库类型不匹配')
                output[int(asset_id)] = row
            total = result.get('totalCount') if isinstance(result, dict) else None
            more = result.get('hasMore') if isinstance(result, dict) else None
            if more is not None and type(more) is not bool:
                raise TransportError('人物素材库分页标记无效')
            if total is not None:
                if type(total) is not int or total < 0 or len(output) > total:
                    raise TransportError('人物素材库总数无效')
                if len(output) == total:
                    if more is True:
                        raise TransportError('人物素材库分页完成标记冲突')
                    return output
            if more is False:
                if total is not None and len(output) != total:
                    raise TransportError('人物素材库未读全')
                return output
            if not batch:
                if total is not None or more is True:
                    raise TransportError('人物素材库未读全')
                return output
            page += 1
        raise TransportError('人物素材库分页超过安全上限')

    def bind_voice(self, project_id, asset_id, voice_id):
        return self._api('/storyboard/api/updateProjectLibrary',
                         {'id': int(asset_id), 'projectId': int(project_id),
                          'voiceId': int(voice_id)})
