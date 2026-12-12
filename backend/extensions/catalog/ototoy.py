"""OTOTOY public search, Open Graph and track metadata; no HTML persistence."""
import codecs
import gzip
import json
import re
from html.parser import HTMLParser
from urllib.parse import urlencode, quote
from urllib.request import Request, build_opener
from urllib.error import HTTPError
from .results import CatalogError
from .product_facts import TrackMapping, product_preview

# Native response fields; user-defined matching paths are independent.
PREVIEW_TRACKS = TrackMapping({'title':'title'})

BASE = 'https://ototoy.jp'
MARKER = 'ハイレゾ音楽配信と音楽記事はOTOTOYで！'
HEAD_LIMIT = 256 * 1024


def open_response(url, headers=None):
    from .metadata import SameOriginRedirect, origin_of
    req = Request(url, headers={'User-Agent': 'Mozilla/5.0', **(headers or {})})
    try:
        return build_opener(SameOriginRedirect(origin_of(url))).open(req, timeout=10)
    except HTTPError as exc:
        code = 'product_not_found' if exc.code == 404 else 'network_error'
        raise CatalogError(code, f'OTOTOY 请求失败 ({exc.code})') from None


def read_response(url, headers=None):
    from .metadata import MAX_RESPONSE_BYTES
    with open_response(url, headers) as res:
        response_headers = res.headers
        if res.headers.get('Content-Encoding', '').lower() == 'gzip':
            with gzip.GzipFile(fileobj=res) as stream:
                raw = stream.read(MAX_RESPONSE_BYTES + 1)
        else:
            raw = res.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise CatalogError('response_invalid', 'OTOTOY 响应超过大小限制')
    return raw, response_headers


class SearchParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = []
        self.item = None
        self.divs = []
        self.capture = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = set(a.get('class', '').split())
        if tag == 'div':
            if self.item is None and {'find-candidates', 'album'} <= cls:
                self.item = dict(url='', catalog='', title='', artists=[], tracks=0, date='', bits=None, rate=None)
            if self.item is not None:
                self.divs.append(cls)
        if self.item is None:
            return
        if tag == 'a' and self.divs:
            if {'album-name', 'title'} <= self.divs[-1]:
                match = re.fullmatch(r'(?:https://ototoy\.jp)?/_/default/p/([0-9]+)/?', a.get('href', ''))
                if match:
                    pid = match.group(1)
                    self.item.update(url=f'{BASE}/_/default/p/{pid}', catalog=pid, title=a.get('title', ''))
            elif {'album-name', 'artist'} <= self.divs[-1] and a.get('title'):
                self.item['artists'].append(a['title'])
        elif tag == 'button' and a.get('trackcode'):
            self.item['tracks'] += 1
        elif tag == 'span' and self.divs and 'album-info' in self.divs[-1] and cls & {'date', 'badge'}:
            self.capture = ('date' if 'date' in cls else 'badge', [])

    def handle_data(self, data):
        if self.capture:
            self.capture[1].append(data)

    def handle_endtag(self, tag):
        if self.item is None:
            return
        if tag == 'span' and self.capture:
            key, parts = self.capture
            value = ''.join(parts).strip()
            if key == 'date':
                self.item['date'] = value
            else:
                spec = re.fullmatch(r'(\d+)bit/([\d.]+)kHz', value)
                if spec:
                    self.item.update(bits=int(spec[1]), rate=int(float(spec[2])*1000))
            self.capture = None
        if tag == 'div' and self.divs:
            self.divs.pop()
            if not self.divs:
                item, self.item = self.item, None
                if item['catalog'] and item['title']:
                    item['artist'] = ' / '.join(dict.fromkeys(item.pop('artists')))
                    self.items.append(item)


def search(service, cfg, keyword, *, local=None):
    params = urlencode(dict(q=keyword, page=1, type='album', limit=10))
    headers = {'Referer': BASE+'/find/?q='+quote(keyword),
               'X-Requested-With': 'XMLHttpRequest', 'Accept-Encoding': 'gzip'}
    raw, response_headers = read_response(BASE+'/find/fetch.php?'+params, headers)
    parser = SearchParser()
    parser.feed(raw.decode('utf-8'))
    parser.close()
    if not parser.items and response_headers.get('X-OTOTOY-Search', '').strip().lower() != 'no results':
        raise CatalogError('response_invalid', 'OTOTOY 搜索响应格式异常')
    return parser.items


class OGParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}
        self.done = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        key = a.get('property', '')
        if not self.done and tag == 'meta' and key.startswith('og:') and 'content' in a:
            if key not in self.meta:
                self.meta[key] = a['content']
            else:
                previous = self.meta[key]
                self.meta[key] = (previous if isinstance(previous, list) else [previous]) + [a['content']]

    def handle_endtag(self, tag):
        if tag == 'head':
            self.done = True


def read_album(pid):
    parser = OGParser()
    decoder = codecs.getincrementaldecoder('utf-8')()
    size = 0
    with open_response(f'{BASE}/_/default/p/{pid}', {'Accept-Encoding': 'identity'}) as res:
        while not parser.done and size < HEAD_LIMIT:
            chunk = res.read1(min(4096, HEAD_LIMIT-size))
            if not chunk:
                break
            size += len(chunk)
            parser.feed(decoder.decode(chunk))
    if not parser.done:
        raise CatalogError('response_invalid', 'OTOTOY 商品元数据不完整')
    return parser.meta


def og_value(album, key):
    value = album.get(key)
    # Open Graph specifies the first declared value as preferred. Preserve repeats in raw.
    return value[0] if isinstance(value, list) and value else value


def description(album):
    value = og_value(album, 'og:description')
    if not isinstance(value, str) or MARKER not in value:
        raise CatalogError('response_invalid', 'OTOTOY 简介格式异常')
    # The shared PlainText normalizer decodes any remaining HTML entities.
    return value.partition(MARKER)[2].strip()


def candidate(service, cfg, url, local, *, raw=None):
    product = service.product_facts(cfg)
    from .identifiers import product_ref
    pid = product_ref(cfg['id'], url, service.registry)
    if raw is None:
        og = read_album(pid)
        if og_value(og, 'og:url') != f'{BASE}/_/default/p/{pid}':
            raise CatalogError('response_invalid', 'OTOTOY 商品身份不匹配')
        response = json.loads(read_response('https://api.ototoy.jp/app/list/tracks/in_album/'+pid)[0])
        data = {'album': og, 'track_response': response}
        raw = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    else:
        data = json.loads(raw)
    og, response = data['album'], data['track_response']
    if og_value(og, 'og:url') != f'{BASE}/_/default/p/{pid}' or not isinstance(og_value(og, 'og:description'), str):
        raise CatalogError('response_invalid', 'OTOTOY 商品元数据不匹配')
    tracks = response.get('tracks')
    if response.get('result') != 'OK' or not isinstance(tracks,list) or not tracks or response.get('count') != len(tracks) or any(t.get('pcode') != pid or not t.get('title') for t in tracks):
        raise CatalogError('response_invalid', 'OTOTOY 曲目列表不完整或商品不匹配')
    first = tracks[0]
    # Product information is for preview/edition verification only; mapping exposes Description alone.
    title = first.get('ptitle', '')
    og_title = (og_value(og, 'og:title') or '').removesuffix(' on OTOTOY Music Store')
    artist = og_title[len(title)+3:] if og_title.startswith(title+' / ') else first.get('aname', '')
    facts = dict(title=title, artist=artist, date='', bits=first.get('bit_depth'), rate=first.get('freq'))
    if product is not None: product.bind_native(raw, data)
    return product_preview(facts, tracks, PREVIEW_TRACKS, url=pid, catalogs=[pid],
                           raw=raw, filename=pid+'.json')
