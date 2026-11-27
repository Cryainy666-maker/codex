"""Existing Dreama image-upload endpoints; no generation calls or stored credentials."""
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
CDN = 'https://jzinnovation.jxbaobian.cn'


class BusinessError(Exception):
    def __init__(self, code):
        self.code = str(code) if re.fullmatch(r'-?\d+', str(code)) else 'unknown'
        hints = {'10': '登录失效', '10001': '登录或权限异常',
                 '401': '登录失效', '403': '权限不足'}
        super().__init__(f"平台拒绝请求 code={self.code}（{hints.get(self.code, '请在网页核对权限及参数')}）")


class TransportError(Exception):
    pass


class ConflictError(TransportError):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def multipart(fields, data, suffix):
    boundary = '----DreamaUpload' + uuid.uuid4().hex
    mime = 'image/png' if suffix == '.png' else 'image/jpeg'
    body = io.BytesIO()
    for key, value in fields.items():
        body.write((f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"'
                    f'\r\n\r\n{value}\r\n').encode('utf-8'))
    body.write((f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                f'filename="upload{suffix}"\r\nContent-Type: {mime}\r\n\r\n').encode('ascii'))
    body.write(data)
    body.write(f'\r\n--{boundary}--\r\n'.encode('ascii'))
    return body.getvalue(), f'multipart/form-data; boundary={boundary}'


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
        self._hashes = {}

    def _post(self, url, body, content_type, authorized=False):
        if authorized and not url.startswith(API + '/'):
            raise TransportError('禁止向其他地址发送剧梦登录信息')
        if not (url.startswith(API + '/') or url == STORAGE):
            raise TransportError('上传地址不在允许列表')
        headers = {'Content-Type': content_type}
        if authorized:
            headers['Authorization'] = self._session
        request = urllib.request.Request(url, data=body, headers=headers, method='POST')
        try:
            with self._opener.open(request, timeout=90) as response:
                result = json.loads(response.read().decode('utf-8'))
        except urllib.error.HTTPError as exc:
            raise TransportError(f'HTTP {exc.code}；未输出响应正文，请核对登录、权限和网络') from None
        except (urllib.error.URLError, OSError, UnicodeError, ValueError):
            raise TransportError('网络、TLS 证书或响应格式异常；未输出凭证及响应正文') from None
        if not isinstance(result, dict):
            raise TransportError('平台响应格式不符合预期')
        return result

    def _api(self, route, payload):
        response = self._post(API + route, json.dumps(payload, ensure_ascii=False).encode('utf-8'),
                              'application/json; charset=utf-8', authorized=True)
        if str(response.get('code')) != '0':
            if response.get('code') is None:
                raise TransportError('平台响应缺少业务状态码')
            raise BusinessError(response['code'])
        return response.get('result')

    def upload(self, data, suffix):
        result = self._api('/user/resource/getOssToken', {'category': 'imageAssets'})
        oss = result.get('item') if isinstance(result, dict) else None
        if not isinstance(oss, dict) or not oss.get('token'):
            raise TransportError('未取得临时图片上传凭据')
        bucket = str(oss.get('bucketName', ''))
        if not re.fullmatch(r'[A-Za-z0-9_-]+', bucket):
            raise TransportError('平台返回的存储桶字段无效')
        key = f'{bucket}/image/{uuid.uuid4().hex}{suffix}'
        body, content_type = multipart({'token': oss['token'], 'key': key}, data, suffix)
        uploaded = self._post(STORAGE, body, content_type)
        if uploaded.get('error'):
            raise TransportError('云存储拒绝图片上传；未输出响应正文')
        return f'{CDN}/{key}'

    def create(self, payload):
        return self._api('/storyboard/api/createProjectLibraryWithImages', payload)

    def list_assets(self, project_id, asset_type):
        rows, seen = [], set()
        for page in range(1, 10001):
            result = self._api('/storyboard/api/projectLibraryList',
                               {'projectId': int(project_id), 'type': int(asset_type),
                                'page': page, 'size': 200})
            if isinstance(result, list):
                batch, total, more = result, None, None
            elif isinstance(result, dict):
                batch = result.get('items') if 'items' in result else result.get('list')
                total, more = result.get('totalCount'), result.get('hasMore')
            else:
                raise TransportError('素材库分页响应格式未知，不能确认查重范围')
            if not isinstance(batch, list):
                raise TransportError('素材库分页缺少列表')
            for row in batch:
                asset_id = (row.get('assetId') or row.get('id')) if isinstance(row, dict) else None
                if type(asset_id) not in (int, str) or not str(asset_id).isdigit() or int(asset_id) <= 0:
                    raise TransportError('素材库返回无效素材ID')
                if int(asset_id) in seen:
                    raise TransportError('素材库分页重复，不能确认完整性')
                if ('projectId' in row and str(row['projectId']) != str(project_id)
                        or 'type' in row and str(row['type']) != str(asset_type)):
                    raise TransportError('素材库返回了其他项目或类别，停止上传')
                seen.add(int(asset_id))
                rows.append(row)
            if more is not None and type(more) is not bool:
                raise TransportError('素材库分页标记无效')
            if total is not None:
                if type(total) is not int or total < len(rows):
                    raise TransportError('素材库总数无效')
                if len(rows) == total:
                    if more is True:
                        raise TransportError('素材库分页完成标记冲突')
                    return rows
            if more is False:
                if total is not None and len(rows) != total:
                    raise TransportError('素材库未读全')
                return rows
            if not batch:
                if total is not None or more is True:
                    raise TransportError('素材库未读全')
                return rows
        raise TransportError('素材库分页超过安全上限，禁止假定不存在重复素材')

    def remote_hash(self, url):
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != 'https' or parsed.hostname != urllib.parse.urlparse(CDN).hostname:
            raise TransportError('图片地址不是已确认的剧梦资源域名，不能核验内容')
        if url not in self._hashes:
            try:
                digest = hashlib.sha256()
                with self._opener.open(urllib.request.Request(url, method='GET'), timeout=90) as response:
                    for chunk in iter(lambda: response.read(1024 * 1024), b''):
                        digest.update(chunk)
                self._hashes[url] = digest.hexdigest()
            except (urllib.error.HTTPError, urllib.error.URLError, OSError):
                raise TransportError('远端图片读取失败；未输出响应正文') from None
        return self._hashes[url]

    def find_asset(self, project_id, asset_type, name, digest):
        exact, same_content = [], []
        for row in self.list_assets(project_id, asset_type):
            images = row.get('images')
            if not isinstance(images, list):
                raise TransportError('素材卡缺少可核对的形象列表')
            if row.get('name') == name and not images:
                raise ConflictError('同名素材卡没有可核图片；请先核对已有卡，禁止再建')
            for image in images:
                if not isinstance(image, dict):
                    raise TransportError('素材形象格式未知')
                image_id = image.get('imageId') or image.get('id')
                names = {image.get('name')}
                if str(image.get('isMain')) == '1' or len(images) == 1:
                    names.add(row.get('name'))
                urls = image.get('resourceUrl')
                if urls is None:
                    urls = image.get('url') or image.get('imageUrl')
                urls = [urls] if isinstance(urls, str) else urls
                if not urls:
                    if name in names:
                        raise ConflictError('同名素材卡尚无图片，不能当作不存在')
                    continue
                if (not isinstance(urls, list) or not all(isinstance(u, str) and u for u in urls)
                        or type(image_id) not in (int, str)
                        or not str(image_id).isdigit() or int(image_id) <= 0):
                    raise TransportError('素材形象的图片ID或地址无法核实')
                hashes = [(url, self.remote_hash(url)) for url in urls]
                item = {'assetId': row.get('assetId') or row.get('id'),
                        'imageIds': [image_id], 'url': hashes[0][0]}
                matching = [url for url, value in hashes if value == digest]
                if matching:
                    item['url'] = matching[0]
                    same_content.append(item)
                if name in names:
                    exact.append((item, bool(matching)))
        if exact:
            if len(exact) != 1 or not exact[0][1]:
                raise ConflictError('同名素材内容不同或名称不唯一；保留原卡，请核对版本和映射')
            other = [item for item in same_content if item != exact[0][0]]
            if other:
                raise ConflictError('相同图片已对应多张素材卡，需先明确采用身份')
            return exact[0][0]
        if same_content:
            raise ConflictError('相同图片已用其他名称入库；请沿用已有名称或先明确映射，禁止重复建卡')
        return None
