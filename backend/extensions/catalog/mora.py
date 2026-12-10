"""mora product search and metadata. Network access is limited to mora hosts."""
import json
import re
import ssl
from collections import Counter, defaultdict
from html.parser import HTMLParser
from urllib.parse import urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener
from ...sources import MORA_MARKER, MORA_TRACK
from ...artist_index import name_key
from .contracts import ProductMatch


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


def canonical_product_url(value):
    return 'https://mora.jp'+urlsplit(product_url(value)).path.rstrip('/')+'/'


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


# Observed mora format IDs: 10 AAC, 12 Hi-Res FLAC, 15 standard FLAC.
# AAC bitrate is the published mora delivery specification, not a JSON field.
_MEDIA_CODECS = {'10': 'AAC-LC', '12': 'FLAC', '15': 'FLAC'}


def audio_spec(row):
    codec = _MEDIA_CODECS.get(str(row.get('mediaFormatNo')))
    return dict(codec=codec, bits=row.get('bitPerSample'), rate=row.get('samplingFreq'),
                bitrate=320000 if codec == 'AAC-LC' else None, channels=row.get('channelConf'))


def track_identity(material):
    """Native mora track materialNo; distPartNo can change or be shared across formats."""
    return str(material) if re.fullmatch(r'[0-9]+', str(material)) else ''


def local_identity(tags):
    def unique(key):
        values = set(tags.get(key, ()))
        return next(iter(values)) if len(values) == 1 else ''
    if unique(MORA_MARKER) != '10006001':
        return ''
    return track_identity(unique(MORA_TRACK))


def row_identity(row):
    tags = defaultdict(set)
    for key, value in json.loads(row.get('tags') or '[]'):
        tags[key.casefold()].add(value)
    return local_identity(tags)


def same_name(a, b):
    return isinstance(a, str) and isinstance(b, str) and bool(name_key(a)) and name_key(a) == name_key(b)


def positive(value):
    try:
        return int(str(value)) if re.fullmatch(r'[0-9]+', str(value)) else 0
    except ValueError:
        return 0


def audio_matches(local, remote):
    codec = remote.get('codec')
    if not codec or str(local.get('codec') or '').upper() != ('AAC' if codec == 'AAC-LC' else codec):
        return False
    rate = positive(remote.get('rate'))
    bits = positive(remote.get('bits'))
    channels = positive(remote.get('channels'))
    local_channels = positive(local.get('channels'))
    return bool(rate and rate == positive(local.get('rate')) and
                (not channels or not local_channels or channels == local_channels) and
                (codec == 'AAC-LC' or (bits and bits == positive(local.get('bits')))))


def local_evidence(local):
    return [(row, row_identity(row)) for row in (local or {}).get('trackRows', [])]


def native_matches(rows, tracks):
    """Return only unambiguous one-to-one pairs of original track identities."""
    local_counts = Counter(identity for _, identity in rows if identity)
    by_id = defaultdict(list)
    for track in tracks:
        identity = track_identity(track.get('materialNo'))
        if identity:
            by_id[identity].append(track)
    return [(row, by_id[identity][0]) for row, identity in rows
            if identity and local_counts[identity] == 1 and len(by_id[identity]) == 1]


def duration_compatible(local, remote):
    try:
        a, b = float(local or 0), float(remote or 0)
        return not (a > 0 and b > 0) or abs(a - b) <= 3
    except (TypeError, ValueError, OverflowError):
        return False


def exact_match(rows, pairs, summary):
    return bool(rows and len(rows) == len(pairs) and all(
        audio_matches(row, summary) and audio_matches(row, audio_spec(track))
        and duration_compatible(row.get('duration'), track.get('duration'))
        for row, track in pairs))


def best_guess(local, rows, summary, tracks):
    if not rows or positive(summary.get('tracks')) != len(rows):
        return False
    if not (same_name(local.get('album'), summary.get('title')) and same_name(local.get('artist'), summary.get('artist'))):
        return False
    if not all(audio_matches(row, summary) for row, _ in rows):
        return False
    # Any track titles returned by the search must belong to the local release.
    return all(any(same_name(row.get('title'), track.get('trackTitle')) for row, _ in rows)
               for track in tracks if track.get('trackTitle'))


def search(keyword, *, local=None):
    if not isinstance(keyword, str) or not keyword.strip() or len(keyword) > 512:
        raise ValueError('请输入搜索关键词')
    # Search endpoint and packagePage field are used by public mora lookup clients.
    endpoint = 'https://mora.jp/search/getResult?' + urlencode({'keyWord': keyword.strip()})
    payload = json.loads(fetch_text(endpoint, PAGE_HOSTS, referer='https://mora.jp/'))
    data = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(data, dict) or not isinstance(data.get('packageResult'), dict):
        raise ValueError('mora 搜索响应格式异常，请输入商品链接或手填年份')
    found = {}
    evidence = defaultdict(list)
    for key in ('packageResult', 'trackResult'):
        section = data.get(key) or {}
        for row in section.get('list', []):
            if not isinstance(row, dict) or not isinstance(row.get('packagePage'), str):
                continue
            try:
                url = canonical_product_url(urljoin('https://mora.jp/', row['packagePage']))
            except ValueError:
                continue
            package = key == 'packageResult'
            found.setdefault(url, dict(url=url, title=row.get('packageTitle') or row.get('title') or '',
                artist=row.get('artistName') or '', tracks=row.get('packageTrack'),
                catalog=(row.get('distPartNo') if package else None) or row.get('packageId') or '',
                date=row.get('dispStartDate') or '', **audio_spec(row)))
            if not package:
                if not found[url]['catalog']:
                    found[url]['catalog'] = row.get('packageId') or ''
                evidence[url].append(row)
    # Only a unique candidate among all returned products earns a label.
    rows = local_evidence(local)
    exact = [url for url, item in found.items() if exact_match(rows, native_matches(rows, evidence[url]), item)]
    if len(exact) == 1:
        found[exact[0]]['match'] = ProductMatch.EXACT.value
    elif not exact:
        guesses = [url for url, item in found.items() if best_guess(local, rows, item, evidence[url])]
        if len(guesses) == 1:
            found[guesses[0]]['match'] = ProductMatch.BEST_GUESS.value
    return list(found.values())[:100]


def candidate(value, local, *, raw=None):
    if raw is None:
        data, raw = metadata(value)
    else:
        data = parse_metadata(raw)
    remote_catalogs = {str(data[k]) for k in ('distPartNo','cdPartNo','packageId','materialNo') if data.get(k)}
    tracks = [t for t in (data.get('trackList') or []) if isinstance(t, dict)]
    rows = local_evidence(local)
    pairs = native_matches(rows, tracks)
    result = dict(url=product_url(value), raw=raw, filename='packageMeta.jsonp', format='jsonp', title=data.get('title'), artist=data.get('artistName'),
                date=data.get('dispStartDate') or '', catalog=data.get('distPartNo') or '',
                tracks=len(tracks), **audio_spec(data),
                catalogs=sorted(remote_catalogs), catalogMatches=sorted(set(local.get('catalogs', []))&remote_catalogs),
                matchedTracks=len(pairs), localTracks=sum(bool(identity) for _, identity in rows),
                trackTitles=[t.get('title') or t.get('musicTitle') or '' for t in tracks])
    if exact_match(rows, pairs, result):
        result['match'] = ProductMatch.EXACT.value
    return result
