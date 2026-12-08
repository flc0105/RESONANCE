"""mora product search and metadata. Network access is limited to mora hosts."""
import json
import re
import ssl
from html.parser import HTMLParser
from urllib.parse import urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from .meta_fields import mapped_meta

PAGE_HOSTS = frozenset({'mora.jp', 'www.mora.jp'})
CDN_HOST = 'cf.mora.jp'
MAX_RESPONSE_BYTES = 16 * 1024 * 1024


def validate_https_url(url, hosts):
    parts = urlsplit(url)
    if (parts.scheme != 'https' or parts.hostname not in hosts or parts.username is not None
            or parts.password is not None or parts.port not in (None, 443)):
        raise ValueError('无效 mora URL 或重定向地址')
    return parts


def product_url(value):
    if not isinstance(value, str):
        raise ValueError('请输入 mora 商品链接')
    parts = urlsplit(value.strip())
    if parts.scheme == 'http':
        parts = parts._replace(scheme='https')
    url = urlunsplit(parts._replace(fragment=''))
    parts = validate_https_url(url, PAGE_HOSTS)
    if not re.fullmatch(r'/package/[^/]+/[^/]+/?', parts.path):
        raise ValueError('请输入 mora 商品链接：https://mora.jp/package/.../.../')
    return url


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
            raise ValueError('mora 响应超过 16 MiB')
        return body.decode(response.headers.get_content_charset() or 'utf-8-sig')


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
        raise ValueError('未找到 mora 商品元数据')
    args = json.loads(page.arguments[0])
    if not isinstance(args, dict) or args.get('type') != 'package':
        raise ValueError('无效 mora 商品类型')
    identifiers = []
    for name in ('mountPoint', 'labelId', 'materialNo'):
        value = args.get(name)
        pattern = r'[0-9]+' if name == 'materialNo' else r'[A-Za-z0-9_-]+'
        if isinstance(value, bool) or not isinstance(value, (str, int)) or not re.fullmatch(pattern, str(value)):
            raise ValueError(f'无效 mora 元数据字段：{name}')
        identifiers.append(str(value))
    mount, label, material = identifiers
    material = material.zfill(10)
    return f'https://{CDN_HOST}/contents/package/{mount}/{label}/{material[:-6]}/{material[-6:-3]}/{material[-3:]}/packageMeta.jsonp'


def parse_metadata(text):
    match = re.fullmatch(r'\s*moraCallback\s*\(\s*(.*?)\s*\)\s*;?\s*', text, re.DOTALL)
    if not match:
        raise ValueError('无效 mora JSONP 响应')
    data = json.loads(match.group(1))
    if not isinstance(data, dict) or not data:
        raise ValueError('无效 mora 商品元数据')
    return data


def metadata(value):
    url = product_url(value)
    page = ProductPage()
    page.feed(fetch_text(url, PAGE_HOSTS)); page.close()
    raw = fetch_text(metadata_url(page), {CDN_HOST}, referer=url)
    return parse_metadata(raw), raw


def search(keyword):
    if not isinstance(keyword, str) or not keyword.strip() or len(keyword) > 512:
        raise ValueError('请输入搜索关键词')
    # Search endpoint and packagePage field are used by public mora lookup clients.
    endpoint = 'https://mora.jp/search/getResult?' + urlencode({'keyWord': keyword.strip()})
    payload = json.loads(fetch_text(endpoint, PAGE_HOSTS, referer='https://mora.jp/'))
    data = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(data, dict) or not isinstance(data.get('packageResult'), dict):
        raise ValueError('mora 搜索响应格式异常，请输入商品链接或手填年份')
    found = {}
    for key in ('packageResult', 'trackResult'):
        section = data.get(key) or {}
        for row in section.get('list', []):
            if not isinstance(row, dict) or not isinstance(row.get('packagePage'), str):
                continue
            try:
                url = product_url(urljoin('https://mora.jp/', row['packagePage']))
            except ValueError:
                continue
            found.setdefault(url, dict(url=url, title=row.get('packageTitle') or row.get('title') or '',
                artist=row.get('artistName') or '', tracks=row.get('packageTrack'), bits=row.get('bitPerSample'),
                rate=row.get('samplingFreq'), catalog=row.get('distPartNo') or row.get('packageId') or '',
                date=row.get('dispStartDate') or row.get('startDate') or ''))
    return list(found.values())[:100]


def candidate(value, catalogs, track_ids, *, raw=None):
    if raw is None:
        data, raw = metadata(value)
    else:
        data = parse_metadata(raw)
    remote_catalogs = {str(data[k]) for k in ('distPartNo','cdPartNo','packageId','materialNo') if data.get(k)}
    tracks = [t for t in (data.get('trackList') or []) if isinstance(t, dict)]
    remote_tracks = {str(t['musicId']) for t in tracks if t.get('musicId') is not None}
    return dict(url=product_url(value), raw=raw, filename='packageMeta.jsonp', format='jsonp', title=data.get('title'), artist=data.get('artistName'),
                date=data.get('dispStartDate') or data.get('startDate') or '',
                meta=mapped_meta(data.get('packageComment'), data.get('startDate') or data.get('dispStartDate'), data.get('metaDescription'), copyright=data.get('master'), record_label=data.get('labelcompanyname')),
                bits=data.get('bitPerSample'), rate=data.get('samplingFreq'), tracks=len(tracks),
                catalogs=sorted(remote_catalogs), catalogMatches=sorted(set(catalogs)&remote_catalogs),
                matchedTracks=len(set(track_ids)&remote_tracks), localTracks=len(set(track_ids)),
                trackTitles=[t.get('title') or t.get('musicTitle') or '' for t in tracks])
