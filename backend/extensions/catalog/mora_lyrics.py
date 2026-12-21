"""Independent Mora Lyrics provider with album-scoped product and lyrics caches."""
import json
import re
import ssl
import time
from html.parser import HTMLParser
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from backend.library.sources import mora_track_identity
from .identifiers import MORA_PAGE_HOSTS, cache_key, mora_product_ref, validate_https_url
from .product_facts import TrackMapping, product_preview
from .results import CatalogError

CDN_HOST = 'cf.mora.jp'
MAX_RESPONSE_BYTES = 16 * 1024 * 1024
MAX_LYRICS_CHARS = 65536
USER_AGENT = (
    'Mozilla/5.0 (Windows NT 6.3; Win64; x64; Trident/7.0; rv:11.0) '
    'like Gecko'
)


def search(*args, **kwargs):
    raise CatalogError('operation_unsupported', 'mora Lyrics 不支持独立搜索')


class MoraRedirectHandler(HTTPRedirectHandler):
    def __init__(self, hosts):
        self.hosts = hosts

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_https_url(newurl, self.hosts)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_text(url, hosts, *, referer=None):
    validate_https_url(url, hosts)
    headers = {'User-Agent': 'Mozilla/5.0 RESONANCE Album Organizer/1.0', 'Accept': '*/*'}
    if referer:
        headers['Referer'] = referer
    opener = build_opener(MoraRedirectHandler(hosts), HTTPSHandler(context=ssl.create_default_context()))
    with opener.open(Request(url, headers=headers), timeout=30) as response:
        validate_https_url(response.geturl(), hosts)
        body = response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            raise CatalogError('response_invalid', 'mora 商品响应超过 16 MiB')
        try:
            return body.decode(response.headers.get_content_charset() or 'utf-8-sig')
        except (LookupError, UnicodeDecodeError):
            raise CatalogError('response_invalid', 'mora 商品响应编码无效') from None


class ProductPage(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.arguments = []

    def handle_starttag(self, tag, attrs):
        if tag == 'meta':
            values = dict(attrs)
            if (values.get('name') or '').casefold() == 'msapplication-arguments':
                self.arguments.append(values.get('content'))


def metadata_url(page):
    if len(page.arguments) != 1 or not page.arguments[0]:
        raise CatalogError('response_invalid', '未找到 mora 商品元数据')
    try:
        args = json.loads(page.arguments[0])
    except (TypeError, ValueError):
        raise CatalogError('response_invalid', 'mora 商品参数不是有效 JSON') from None
    if not isinstance(args, dict) or args.get('type') != 'package':
        raise CatalogError('response_invalid', '无效 mora 商品类型')
    identifiers = []
    for name in ('mountPoint', 'labelId', 'materialNo'):
        value = args.get(name)
        pattern = r'[0-9]+' if name == 'materialNo' else r'[A-Za-z0-9_-]+'
        if isinstance(value, bool) or not isinstance(value, (str, int)) or not re.fullmatch(pattern, str(value)):
            raise CatalogError('response_invalid', f'无效 mora 元数据字段：{name}')
        identifiers.append(str(value))
    mount, label, material = identifiers
    material = material.zfill(10)
    return (f'https://{CDN_HOST}/contents/package/{mount}/{label}/'
            f'{material[:-6]}/{material[-6:-3]}/{material[-3:]}/packageMeta.jsonp')


def parse_metadata(raw):
    match = re.fullmatch(r'\s*moraCallback\s*\(\s*(.*?)\s*\)\s*;?\s*', raw, re.DOTALL)
    if not match:
        raise CatalogError('response_invalid', '无效 mora JSONP 响应')
    try:
        data = json.loads(match.group(1))
    except (TypeError, ValueError):
        raise CatalogError('response_invalid', 'mora 商品元数据不是有效 JSON') from None
    return _validate_package(data)


def _validate_package(data):
    if not isinstance(data, dict) or not isinstance(data.get('trackList'), list):
        raise CatalogError('response_invalid', 'mora 商品响应缺少有效曲目列表')
    if any(not isinstance(track, dict) for track in data['trackList']):
        raise CatalogError('response_invalid', 'mora 商品曲目列表格式异常')
    return data


def load_product_metadata(url):
    """Resolve an already-validated Mora product URL once per album."""
    page = ProductPage()
    page.feed(fetch_text(url, MORA_PAGE_HOSTS))
    page.close()
    raw = fetch_text(metadata_url(page), {CDN_HOST}, referer=url)
    return parse_metadata(raw), raw


def native_catalogs(data):
    return {str(data[key]) for key in ('distPartNo', 'cdPartNo', 'packageId', 'materialNo') if data.get(key)}


def _cached_mora_package(service, ref):
    """Reuse the existing Mora product snapshot without invoking the Mora Provider."""
    if service.cache is None:
        return None
    try:
        key = cache_key('mora', ref, service.registry)
        raw, _ = service.cache.load(*key, limit=MAX_RESPONSE_BYTES)
    except (FileNotFoundError, ValueError, KeyError, TypeError):
        return None
    try:
        return parse_metadata(raw.decode('utf-8'))
    except (UnicodeDecodeError, CatalogError, TypeError, ValueError):
        return None


def metadata(service, cfg, url, local, *, raw=None, **kwargs):
    """Cache the package metadata once per album; lyrics are a separate resource."""
    ref = mora_product_ref(url)
    if raw is None:
        data = _cached_mora_package(service, ref)
        if data is None:
            data, _ = load_product_metadata(ref)
    else:
        try:
            data = _validate_package(json.loads(raw))
        except (TypeError, ValueError):
            raise CatalogError('response_invalid', 'mora Lyrics 商品缓存格式异常') from None
    normalized = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    if len(normalized.encode('utf-8')) > MAX_RESPONSE_BYTES:
        raise CatalogError('response_invalid', 'mora Lyrics 专辑商品缓存超过 16 MiB')
    tracks = data['trackList']
    mapping = TrackMapping(cfg['matching']['remoteTrack'])
    return product_preview(
        dict(title=data.get('title'), artist=data.get('artistName'),
             date=data.get('dispStartDate') or '', catalog=data.get('distPartNo') or ''),
        tracks, mapping, url=ref, catalogs=sorted(native_catalogs(data)), raw=normalized,
        filename='mora-lyrics.json', raw_format='json',
    )


def fetch_lyrics(material_no, referer):
    """Fetch one track's plain-text lyrics from Mora's JSON endpoint."""
    material = mora_track_identity(material_no)
    if not material:
        raise ValueError('无效 mora 曲目标识')
    query = urlencode({'_': str(time.time_ns() // 1_000_000), 'materialNo': material})
    url = 'https://mora.jp/getLyrics?' + query
    headers = {
        'Accept': 'application/json',
        'Accept-Language': 'ja',
        'Referer': referer,  # Canonicalized once for the album before iterating its tracks.
        'User-Agent': USER_AGENT,
        'Pragma': 'no-cache',
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
        'X-Requested-With': 'XMLHttpRequest',
    }
    opener = build_opener(
        MoraRedirectHandler(MORA_PAGE_HOSTS),
        HTTPSHandler(context=ssl.create_default_context()),
    )
    try:
        with opener.open(Request(url, data=b'', headers=headers, method='POST'), timeout=40) as response:
            validate_https_url(response.geturl(), MORA_PAGE_HOSTS)
            body = response.read(MAX_RESPONSE_BYTES + 1)
            charset = response.headers.get_content_charset() or 'utf-8-sig'
    except HTTPError as exc:
        if exc.code == 404:
            return None
        code = 'auth_required' if exc.code in (401, 403) else 'network_error'
        raise CatalogError(code, f'mora Lyrics 请求失败 ({exc.code})') from None
    if len(body) > MAX_RESPONSE_BYTES:
        raise CatalogError('response_invalid', 'mora 歌词响应超过 16 MiB')
    try:
        result = json.loads(body.decode(charset))
    except (LookupError, UnicodeDecodeError, ValueError):
        raise CatalogError('response_invalid', 'mora 歌词响应不是有效 JSON') from None
    if not isinstance(result, dict) or result.get('resultCode') != 'SM0382000':
        raise CatalogError('response_invalid', 'mora 歌词接口返回异常结果')
    lyrics = result.get('lyrics')
    if lyrics is not None and not isinstance(lyrics, str):
        raise CatalogError('response_invalid', 'mora 歌词字段无效')
    if isinstance(lyrics, str) and len(lyrics) > MAX_LYRICS_CHARS:
        raise CatalogError('response_invalid', '单曲歌词超过字段上限 65536 字符')
    return lyrics


def _package_tracks(service, cfg, ref):
    if service.cache is None:
        raise FileNotFoundError('没有可用的商品缓存')
    key = cache_key(cfg['id'], ref, service.registry)
    raw, _ = service.cache.load(*key, limit=MAX_RESPONSE_BYTES)
    try:
        data = _validate_package(json.loads(raw.decode('utf-8')))
    except (UnicodeDecodeError, TypeError, ValueError):
        raise CatalogError('response_invalid', 'mora Lyrics 商品缓存格式异常') from None
    tracks = data['trackList']
    summary = {key: data.get(key) for key in ('title', 'artistName', 'distPartNo', 'dispStartDate')}
    identities = []
    seen = set()
    for track in tracks:
        material = mora_track_identity(track.get('materialNo'))
        if not material:
            continue
        if material in seen:
            raise CatalogError('response_invalid', 'mora 商品包含重复曲目标识')
        seen.add(material)
        identities.append(material)
    if not identities:
        raise CatalogError('response_invalid', 'mora 商品没有可用的曲目标识')
    return key[1], identities, summary


def _read_lyrics_cache(service, provider, key, expected):
    try:
        raw, _ = service.cache.load(provider, key, 'lyrics', '', limit=MAX_RESPONSE_BYTES)
    except FileNotFoundError:
        return {}
    try:
        data = json.loads(raw.decode('utf-8'))
        rows = data.get('trackList') if isinstance(data, dict) else None
        if not isinstance(rows, list):
            raise ValueError('invalid trackList')
        cached = {}
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError('invalid track row')
            material = mora_track_identity(row.get('materialNo'))
            lyrics = row.get('lyrics')
            if not material or (lyrics is not None and not isinstance(lyrics, str)) or (isinstance(lyrics, str) and len(lyrics) > MAX_LYRICS_CHARS):
                raise ValueError('invalid cached lyric')
            if material not in expected:
                continue  # A refreshed package may no longer contain an old cached track.
            if material in cached:
                raise ValueError('duplicate cached lyric')
            cached[material] = lyrics
        return cached
    except (UnicodeDecodeError, TypeError, ValueError):
        raise CatalogError('response_invalid', 'mora Lyrics 歌词缓存格式异常') from None


def _save_lyrics_cache(service, provider, key, expected, values, summary):
    raw = json.dumps(
        {**summary, 'trackList': [{'materialNo': material, 'lyrics': values[material]}
                                 for material in expected if material in values]},
        ensure_ascii=False, separators=(',', ':'),
    )
    if len(raw.encode('utf-8')) > MAX_RESPONSE_BYTES:
        raise CatalogError('response_invalid', 'mora Lyrics 专辑歌词缓存超过 16 MiB')
    service.cache.save(provider, key, 'lyrics', '', raw)


def lyrics_resource(service, cfg, url, refresh, cache_only):
    """Fetch/cache all track lyrics as one album resource, never parse the package URL per track."""
    if service.cache is None:
        raise FileNotFoundError('没有元数据缓存')
    ref = mora_product_ref(url)
    key, expected, summary = _package_tracks(service, cfg, ref)
    provider = cfg['id']
    cached = {} if refresh else _read_lyrics_cache(service, provider, key, set(expected))
    if cache_only:
        if not set(expected).issubset(cached):
            raise FileNotFoundError('没有完整的专辑歌词缓存')
        return {**summary, 'trackList': [{'materialNo': material, 'lyrics': cached[material]} for material in expected]}, 'cache'
    origin = 'cache'
    for material in expected:
        if material in cached:
            continue
        cached[material] = fetch_lyrics(material, ref)
        _save_lyrics_cache(service, provider, key, expected, cached, summary)
        origin = 'online'
    return {**summary, 'trackList': [{'materialNo': material, 'lyrics': cached[material]} for material in expected]}, origin


def cached_summary(data):
    """Provide cache-maintenance summaries from the provider's own product snapshot."""
    return data.get('title'), data.get('artistName'), native_catalogs(data)
