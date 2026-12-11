"""Qobuz catalog and authorized audio transfer. A session belongs to one operation."""
import base64
import hashlib
import ipaddress
import json
import re
import socket
import time
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit

from ...artist_index import name_key
from .product import display_title, name

from PIL import Image
from io import BytesIO

API = 'https://www.qobuz.com/api.json/0.2/'
WEB = 'https://play.qobuz.com'
RETRY_STATUS = {408, 429, 500, 502, 503, 504}
META_LIMIT = 32 * 1024**2
CHUNK = 64 * 1024


class Cancelled(Exception):
    pass


class ProviderError(ValueError):
    def __init__(self, message, status=None, retry=False):
        super().__init__(message)
        self.status, self.retry = status, retry


def album_id(value):
    if not isinstance(value, str):
        raise ValueError('请输入 Qobuz 专辑 URL 或 ID')
    value = value.strip()
    if '://' in value:
        u = urlsplit(value)
        if (u.scheme != 'https' or u.netloc not in ('play.qobuz.com','open.qobuz.com','www.qobuz.com','qobuz.com')
                or '/album/' not in u.path):
            raise ValueError('不是 Qobuz 专辑链接')
        value = u.path.rstrip('/').rsplit('/', 1)[-1]
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', value):
        raise ValueError('无效专辑 ID')
    return value


def validate_catalog(aid, data):
    if not isinstance(data, dict) or str(data.get('id')) != aid:
        raise ValueError('专辑 ID 不一致')
    relationship = data.get('tracks')
    items = relationship.get('items') if isinstance(relationship, dict) else None
    if (not isinstance(items, list) or not items or any(not isinstance(t, dict) for t in items)
            or len(items) != data.get('tracks_count', len(items))
            or len(items) != relationship.get('total', len(items))
            or relationship.get('offset', 0) != 0):
        raise ValueError('专辑曲目列表不完整')


def bundle_url(html):
    # The user's historical Web Player test located the current bundle, not a fixed version.
    matches = re.findall(r'''src\s*=\s*["']([^"']+/bundle\.js(?:\?[^"']*)?)["']''', html)
    for candidate in matches:
        url = urljoin(WEB, candidate)
        u = urlsplit(url)
        if u.scheme == 'https' and u.netloc == 'play.qobuz.com' and u.path.startswith('/resources/'):
            return url
    raise ValueError('未找到 Web Player bundle')


def parse_app_id(bundle):
    matches = set(re.findall(r'''production\s*:\s*\{\s*api\s*:\s*\{\s*appId\s*:\s*["'](\d{9})["']''', bundle))
    if len(matches) != 1:
        raise ValueError('无法唯一识别当前 Web Player App ID')
    return matches.pop()


def parse_secrets(bundle):
    # Same seed/info/extras format as the supplied get_app_secrets.py. Do not
    # assume the first candidate is valid for the user's account or app ID.
    seeds = {m['timezone'].lower(): m['seed'] for m in re.finditer(
        r'\.initialSeed\("(?P<seed>[\w=]+)",window\.utimezone\.(?P<timezone>[a-z]+)\)', bundle)}
    found = {}
    for m in re.finditer(r'name:"\w+/(?P<timezone>[A-Za-z_]+)",info:"(?P<info>[\w=]+)",extras:"(?P<extras>[\w=]+)"', bundle):
        zone = m['timezone'].lower()
        if zone not in seeds:
            continue
        try:
            value = base64.b64decode((seeds[zone] + m['info'] + m['extras'])[:-44], validate=True).decode('utf-8')
        except (ValueError, UnicodeError):
            continue
        if value and not any(c.isspace() or ord(c) < 32 for c in value):
            found[zone] = value
    if not found:
        raise ValueError('未找到 App Secret 候选，请手动填写')
    return [dict(label=k, value=v) for k, v in found.items()]


def public_https(url):
    """Validate provider-returned media locations; never accept client-supplied fetch URLs."""
    u = urlsplit(url)
    if u.scheme != 'https' or not u.hostname or u.username or u.password or u.port not in (None, 443):
        raise ValueError('无效 Qobuz 媒体地址')
    try:
        addresses = socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            raise ValueError('非公网媒体地址')
    except OSError:
        raise ProviderError('媒体地址解析失败', retry=True) from None
    return url


def proxy_url(value):
    """A Qobuz-only proxy endpoint, without credentials in the editable setting."""
    if not isinstance(value, str) or len(value) > 2048:
        raise ValueError('无效代理地址')
    value = value.strip()
    if not value:
        return ''
    try:
        u = urlsplit(value)
        valid = (u.scheme in ('http', 'https', 'socks5', 'socks5h') and u.hostname
                 and u.port and u.port > 0 and not u.username and not u.password
                 and u.path in ('', '/') and not u.query and not u.fragment
                 and not any(c.isspace() or ord(c) < 32 for c in value))
    except ValueError:
        valid = False
    if not valid:
        raise ValueError('代理格式错误，请使用 http://、https://、socks5:// 或 socks5h:// 加主机和端口（不含认证信息）')
    return value


def search_key(value):
    # Punctuation is irrelevant for candidate retrieval, not for identity matching.
    return re.sub(r'[\W_]+', '', name_key(value)) if isinstance(value, str) else ''


def artist_name(item):
    value = item.get('name') if isinstance(item, dict) else None
    return value.get('display') if isinstance(value, dict) else value


def album_summary(item, *, release=False):
    if not isinstance(item, dict) or not isinstance(item.get('title'), str):
        return None
    value = item.get('id')
    try:
        aid = album_id(str(value) if type(value) is int else value)
    except ValueError:
        return None
    result = dict(item, id=aid)
    artist = item.get('artist')
    if isinstance(artist, dict):
        result['artist'] = dict(artist, name=artist_name(artist))
    audio = item.get('audio_info')
    for key in ('maximum_bit_depth', 'maximum_sampling_rate', 'maximum_channel_count'):
        if result.get(key) is None and isinstance(audio, dict) and audio.get(key) is not None:
            result[key] = audio[key]
    if not result.get('release_date_original') and isinstance(item.get('dates'), dict):
        result['release_date_original'] = item['dates'].get('original')
    # Release-list tracks are embedded previews in a different schema, not album/get evidence.
    if release:
        result.pop('tracks', None)
    return result


def search_items(page, key):
    group = page.get(key)
    if not isinstance(group, dict) or not isinstance(group.get('items'), list):
        return []
    return [item for item in group['items'] if isinstance(item, dict)]


def search_total(page, key):
    group = page.get(key)
    value = group.get('total') if isinstance(group, dict) else None
    return value if type(value) is int and value > 0 else 0


def search_page_key(page):
    return tuple(tuple(str(item.get('id')) for item in search_items(page, key))
                 for key in ('albums', 'tracks'))


def release_relevant(item, wanted):
    if not wanted:
        return False
    values = [display_title(item)]
    group = item.get('tracks')
    if isinstance(group, dict) and isinstance(group.get('items'), list):
        values.extend(display_title(t) for t in group['items'] if isinstance(t, dict))
    return any(key and (wanted in key or key in wanted) for key in map(search_key, values))


class Client:
    def __init__(self, config=None, stop=None, log=None):
        self.config = config or {}
        self.stop = stop
        self.log = log or (lambda _: None)
        # Only network operations construct a Client; plugin startup and local
        # task management must work without this optional dependency.
        try:
            import requests
        except ImportError:
            raise ProviderError('Qobuz 缺少网络依赖，请在后端虚拟环境安装 requests[socks]') from None
        self.requests = requests
        self.session = requests.Session()
        self.session.headers['User-Agent'] = 'RESONANCE Qobuz Downloader'
        proxy = proxy_url(self.config.get('proxy', ''))
        # Explicit plugin settings win over shell variables, including NO_PROXY.
        self.session.trust_env = not bool(proxy)
        if proxy:
            self.session.proxies.update(http=proxy, https=proxy)
        self.retries = self.config.get('max_retries', 5)
        self.delay = self.config.get('retry_delay', 2)

    def __enter__(self): return self
    def __exit__(self, *args): self.session.close()

    def check(self):
        if self.stop is not None and self.stop.is_set():
            raise Cancelled()

    def wait(self):
        if self.stop is not None:
            if self.stop.wait(self.delay): raise Cancelled()
        else: time.sleep(self.delay)

    def request(self, method, url, *, media=False, web=False, retries=None, **kwargs):
        retries = self.retries if retries is None else retries
        for attempt in range(retries + 1):
            self.check()
            try:
                current = url
                for _ in range(4):
                    if media: public_https(current)
                    r = self.session.request(method, current, timeout=(8, 12), stream=True,
                                             allow_redirects=False, **kwargs)
                    if (media or web) and r.is_redirect:
                        next_url = urljoin(current, r.headers['Location']); r.close()
                        if web and (urlsplit(next_url).scheme != 'https' or urlsplit(next_url).netloc != 'play.qobuz.com'):
                            raise ProviderError('Web Player 重定向异常')
                        current = next_url
                        self.check(); continue
                    break
                else: raise ProviderError('媒体重定向次数过多')
            except self.requests.exceptions.InvalidSchema as e:
                # Do not echo proxy URLs or credentials, or retry a configuration error.
                message = ('SOCKS 代理缺少 PySocks，请在后端虚拟环境安装 requests[socks]'
                           if 'SOCKS' in str(e) else '网络协议或代理格式不受支持，请检查 Qobuz 代理设置')
                raise ProviderError(message) from None
            except (self.requests.exceptions.InvalidURL, self.requests.exceptions.InvalidProxyURL):
                raise ProviderError('代理或请求地址格式错误，请检查 Qobuz 代理设置') from None
            except self.requests.RequestException as e:
                error = ProviderError(f'网络请求失败: {type(e).__name__}', retry=True)
            except ProviderError as e:
                error = e
            else:
                if r.status_code in (200, 206): return r
                status = r.status_code
                message = ''
                try:
                    if url.startswith(API):
                        raw = self.read(r, 16 * 1024)
                        candidate = json.loads(raw).get('message')
                        if isinstance(candidate, str):
                            message = re.sub(r'https?://\S+', '[URL]', candidate)
                            for key in ('token','app_secret'):
                                value = self.config.get(key)
                                if value: message = message.replace(value, '[redacted]')
                            message = ' '.join(message.split())[:300]
                except (ValueError, AttributeError):
                    pass
                finally: r.close()
                error = ProviderError(f'Qobuz HTTP {status}' + (f': {message}' if message else ''), status, status in RETRY_STATUS)
            if not error.retry or attempt == retries: raise error
            self.log(f'{error}; retry {attempt + 1}/{retries}')
            self.wait()

    def read(self, response, limit=META_LIMIT):
        data = bytearray()
        deadline = time.monotonic() + 60
        try:
            for chunk in response.iter_content(CHUNK):
                self.check()
                if time.monotonic() > deadline: raise ProviderError('响应读取超时', retry=True)
                data.extend(chunk)
                if len(data) > limit: raise ValueError('响应超出大小限制')
        except self.requests.RequestException as e:
            raise ProviderError(f'网络读取失败: {type(e).__name__}', retry=True) from None
        return bytes(data)

    def web_bundle(self):
        with self.request('GET', WEB + '/login', web=True, retries=0) as r:
            html = self.read(r, 4 * 1024**2).decode('utf-8')
        with self.request('GET', bundle_url(html), web=True, retries=0) as r:
            return self.read(r).decode('utf-8')

    def api(self, endpoint, *, method='POST', **params):
        if not self.config.get('app_id') or not self.config.get('token'):
            raise ValueError('请先填写 App ID 和 App Token')
        headers = {'X-App-Id': self.config['app_id'], 'X-User-Auth-Token': self.config['token']}
        with self.request(method, API + endpoint, headers=headers, params=params) as r:
            if r.status_code != 200: raise ProviderError(f'Qobuz HTTP {r.status_code}')
            raw = self.read(r)
            language = r.headers.get('X-Language-Code')
        try: data = json.loads(raw)
        except ValueError: raise ValueError('Qobuz 返回无效 JSON') from None
        if not isinstance(data, dict) or data.get('status') == 'error':
            raise ValueError('Qobuz API 返回错误')
        return data, raw, language

    def search(self, keyword, *, artist=None, title=None):
        """Collect album candidates from the catalog and the relevant artist's releases."""
        hits, artists = {}, {}
        track_matches = set()
        query = search_key(keyword)
        local_artist, local_title = search_key(artist), search_key(title)
        local_title_query = bool(local_title and query in
                                 (local_title, local_artist + local_title, local_title + local_artist))
        wanted = local_title if local_title_query else query
        artist_only = bool(local_artist and query == local_artist)

        def add(item, *, release=False):
            item = album_summary(item, release=release)
            if item is None:
                return
            aid = item['id']
            if aid not in hits:
                hits[aid] = item
            else:
                # Fill missing summary fields for the same product; keep original track evidence intact.
                for key, value in item.items():
                    if hits[aid].get(key) in (None, '', {}):
                        hits[aid][key] = value
            return aid

        def collect(page):
            for item in search_items(page, 'albums'):
                add(item)
            for track in search_items(page, 'tracks'):
                aid = add(track.get('album'))
                if aid and search_key(display_title(track)) == wanted:
                    track_matches.add(aid)
            for item in search_items(page, 'artists'):
                if item.get('id'):
                    artists[str(item['id'])] = item

        # The first page also supplies artist IDs. Use the release directory before broad paging.
        limit = 100
        page, _, _ = self.api('catalog/search', method='GET', query=keyword, limit=limit, offset=0)
        collect(page)
        release_ids = set()
        try:
            exact = ([] if local_title_query and not artist_only else
                     [a for a in artists.values() if search_key(artist_name(a)) == query])
            if exact:
                artist_only = True
            elif local_artist:
                exact = [a for a in artists.values() if search_key(artist_name(a)) == local_artist]
                if not exact:
                    result, _, _ = self.api('artist/search', method='GET', query=artist, limit=10, offset=0)
                    choices = search_items(result, 'artists')
                    exact = [a for a in choices if search_key(artist_name(a)) == local_artist]
                    # Localized artist names can differ from the original query.
                    if not exact:
                        exact = choices[:1]
            for candidate in exact:
                artist_id = candidate.get('id')
                if not artist_id:
                    continue
                for release in self.artist_releases(artist_id):
                    if artist_only or release_relevant(release, wanted):
                        if aid := add(release, release=True):
                            release_ids.add(aid)
        except ValueError as exc:
            if not hits:
                raise
            self.log(f'Qobuz artist lookup: {exc}')

        # Respect the catalog's reported result window; detect repeated pages rather than
        # assuming that every response contains the requested number of items.
        offset = limit
        seen_pages = {search_page_key(page)}
        while any(search_total(page, key) > offset for key in ('albums', 'tracks')):
            try:
                page, _, _ = self.api('catalog/search', method='GET', query=keyword, limit=limit, offset=offset)
            except ValueError as exc:
                if not hits:
                    raise
                self.log(f'Qobuz search page: {exc}')
                break
            signature = search_page_key(page)
            if not any(signature) or signature in seen_pages:
                break
            seen_pages.add(signature)
            collect(page)
            offset += limit

        # Keep direct search results even when the local title or artist differs.
        # Put relevant releases and title matches first; identity labels are assigned later.
        return sorted(hits.values(), key=lambda item: (
            not (search_key(display_title(item)) == wanted or item['id'] in track_matches or item['id'] in release_ids),
            not (local_artist and search_key(name(item, 'artist')) == local_artist)))

    def artist_releases(self, artist_id):
        offset, seen = 0, set()
        while True:
            page, _, _ = self.api('artist/getReleasesList', method='GET', artist_id=artist_id,
                                  release_type='all', limit=100, offset=offset)
            items = page.get('items')
            if not isinstance(items, list):
                raise ValueError('Qobuz 返回无效艺人发行列表')
            if not items:
                return
            signature = tuple(str(item.get('id')) for item in items if isinstance(item, dict))
            if not signature or signature in seen:
                return
            seen.add(signature)
            yield from (item for item in items if isinstance(item, dict))
            if not page.get('has_more'):
                return
            offset += len(items)

    def catalog(self, aid):
        data, raw, language = self.api('album/get', album_id=aid, offset=0, limit=500)
        validate_catalog(aid, data)
        context = dict(album_id=aid, app_id=self.config['app_id'], x_language_code=language,
                       http_status=200, retrieved_at_utc=datetime.now(timezone.utc).isoformat(),
                       catalog_sha256=hashlib.sha256(raw).hexdigest())
        return data, raw, context

    def cover(self, data, path):
        url = (data.get('image') or {}).get('large')
        if not isinstance(url, str): raise ValueError('缺少专辑封面')
        maximum = url.replace('_600.jpg', '_max.jpg')
        try:
            with self.request('GET', maximum, media=True) as r: raw = self.read(r, 64*1024**2)
        except ProviderError:
            if maximum == url: raise
            with self.request('GET', url, media=True) as r: raw = self.read(r, 64*1024**2)
        with Image.open(BytesIO(raw)) as im:
            if im.width * im.height > 100_000_000: raise ValueError('封面尺寸过大')
            im.verify()
        temp = path.with_suffix('.tmp'); temp.write_bytes(raw); temp.replace(path)

    def download_url(self, tid, fmt):
        secret = self.config.get('app_secret')
        if not secret: raise ValueError('请先填写 App Secret')
        ts = time.time()
        # Preserve the supplied downloader's authenticated request convention.
        signature = hashlib.md5(f'trackgetFileUrlformat_id{fmt}intentstreamtrack_id{tid}{ts}{secret}'.encode()).hexdigest()
        data, _, _ = self.api('track/getFileUrl', request_ts=ts, request_sig=signature,
                               track_id=tid, format_id=fmt, intent='stream')
        if data.get('sample') is True or data.get('preview') is True:
            raise ValueError('Qobuz 仅返回试听片段，下载已拒绝')
        check_mime(data.get('mime_type'))
        if not isinstance(data.get('url'), str): raise ValueError('Qobuz 未返回可用音频地址')
        return data['url']

    def transfer(self, url, part, progress):
        start = part.stat().st_size if part.exists() else 0
        headers = {'Accept-Encoding':'identity'}
        if start: headers['Range'] = f'bytes={start}-'
        try: response = self.request('GET', url, media=True, retries=0, headers=headers)
        except ProviderError as e:
            if not start or e.status != 416: raise
            part.unlink(); start = 0
            response = self.request('GET', url, media=True, retries=0, headers={'Accept-Encoding':'identity'})
        with response as r:
            check_mime(r.headers.get('Content-Type'))
            if r.headers.get('Content-Encoding','identity').lower() != 'identity':
                raise ValueError('音频响应 Content-Encoding 不受支持')
            length = int(r.headers['Content-Length']) if 'Content-Length' in r.headers else None
            if r.status_code == 206:
                match = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', r.headers.get('Content-Range',''))
                if not match: raise ProviderError('无效 Content-Range', retry=True)
                first,last,total = map(int,match.groups())
                if first != start or last < first or last >= total or (length is not None and length != last-first+1):
                    raise ProviderError('Content-Range 与请求不一致', retry=True)
                mode = 'ab' if start else 'wb'
            elif r.status_code == 200:
                if not length or length < 0: raise ProviderError('缺少有效 Content-Length', retry=True)
                start,total,mode = 0,length,'wb'
            else: raise ProviderError(f'音频 HTTP {r.status_code}')
            now = time.monotonic(); count = start
            progress(count,total,0)
            with part.open(mode) as out:
                try:
                    for chunk in r.iter_content(CHUNK):
                        self.check()
                        if count + len(chunk) > total: raise ProviderError('下载长度超过声明长度')
                        out.write(chunk); count += len(chunk)
                        speed = (count-start)/max(time.monotonic()-now,0.001)
                        progress(count,total,speed)
                except self.requests.RequestException as e:
                    raise ProviderError(f'音频连接中断: {type(e).__name__}', retry=True) from None
            if count != total: raise ProviderError(f'下载不完整: {count}/{total}', retry=True)

    def download(self, tid, fmt, path, progress, inspect):
        if path.exists(): return inspect(path)
        part = path.with_name(f'.{path.name}.{fmt}.downloading')
        for attempt in range(self.retries + 1):
            self.check()
            url = self.download_url(tid, fmt)
            try:
                self.transfer(url, part, progress)
            except ProviderError as e:
                if (not e.retry and e.status != 403) or attempt == self.retries: raise
                self.log(f'{tid}: {e}; retry {attempt+1}/{self.retries}'); self.wait()
            else:
                info = inspect(part); part.replace(path); return info


def check_mime(value):
    mime = (value or '').split(';',1)[0].strip().lower()
    if mime and mime not in ('audio/flac','audio/x-flac','application/flac','application/x-flac','application/octet-stream','binary/octet-stream'):
        raise ValueError('音频响应不是 FLAC')
