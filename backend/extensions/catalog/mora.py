"""mora product search and metadata. Network access is limited to mora hosts."""
import json
import re
import ssl
import unicodedata
from collections import Counter, defaultdict
from html.parser import HTMLParser
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener
from backend.media.audio_info import tag_fields
from backend.metadata.track import split_credit_names
from backend.library.sources import source_id, mora_track_identity, mora_local_track_id
from .identifiers import MORA_PAGE_HOSTS, validate_https_url, mora_product_url, mora_product_ref
from .release_match import native_pairs, classify_release, same_release_summary, unique_product_matches
from .product_facts import TrackMapping, product_preview, same_name, audio_compatible, audio_differences, DURATION_TOLERANCE_SECONDS

# Native response fields; user-defined matching paths are independent.
PREVIEW_TRACKS = TrackMapping({'title':['title','musicTitle']}, title_fallback='')


CDN_HOST = 'cf.mora.jp'
MAX_RESPONSE_BYTES = 16 * 1024 * 1024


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


def credits_value(row, *, protected=()):
    """Project only this mora track's four native credit fields."""
    credits = {}
    for field, role in (('composer', 'Composer'), ('lyrics', 'Lyricist'),
                        ('arranger', 'Arranger'), ('producer', 'Producer')):
        raw = row.get(field)
        if raw is None:
            continue
        if not isinstance(raw, (str, list)):
            raise ValueError('无效 mora 创作者名单: ' + field)
        names = [name for name in split_credit_names(raw, protected)
                 if name.casefold() != 'not applicable']
        if names:
            credits[role] = names
    return credits


def metadata(value):
    url = mora_product_url(value)
    page = ProductPage()
    page.feed(fetch_text(url, MORA_PAGE_HOSTS)); page.close()
    raw = fetch_text(metadata_url(page), {CDN_HOST}, referer=url)
    return parse_metadata(raw), raw


# Observed mora format IDs: 10 AAC, 12 Hi-Res FLAC, 15 standard FLAC.
# AAC bitrate is the published mora delivery specification, not a JSON field.
_MEDIA_CODECS = {'10': 'AAC-LC', '12': 'FLAC', '15': 'FLAC'}


def audio_spec(row):
    codec = _MEDIA_CODECS.get(str(row.get('mediaFormatNo')))
    return dict(codec=codec, bits=row.get('bitPerSample'), rate=row.get('samplingFreq'),
                bitrate=320000 if codec == 'AAC-LC' else None, channels=row.get('channelConf'))


def row_identity(row):
    return mora_local_track_id(tag_fields(json.loads(row.get('tags') or '[]')))

def positive(value):
    try:
        return int(str(value)) if re.fullmatch(r'[0-9]+', str(value)) else 0
    except ValueError:
        return 0


def audio_matches(local, remote):
    codec = remote.get('codec')
    if not codec or str(local.get('codec') or '').upper() != ('AAC' if codec == 'AAC-LC' else codec):
        return False
    if codec == 'AAC-LC':
        return audio_compatible(local, remote, fields=('rate', 'channels'), required=('rate',), number=positive)
    return audio_compatible(local, remote, required=('bits', 'rate'), number=positive)


def local_evidence(local):
    return [(row, row_identity(row)) for row in (local or {}).get('trackRows', [])]


def duration_compatible(local, remote):
    try:
        a, b = float(local or 0), float(remote or 0)
        return not (a > 0 and b > 0) or abs(a - b) <= DURATION_TOLERANCE_SECONDS
    except (TypeError, ValueError, OverflowError):
        return False


def pair_compatible(row, track, summary):
    return (audio_matches(row, summary) and audio_matches(row, audio_spec(track))
            and duration_compatible(row.get('duration'), track.get('duration')))


def original_product_differences(local, candidate, product):
    """Compare native material identities and uniquely paired audio facts."""
    rows = local.get('trackRows', [])
    if not rows or {source_id(row['source']) for row in rows} != {'mora'}:
        return []
    data = (product.data if product is not None and product.raw == candidate['raw']
            and product.cfg.get('handlers', {}).get('decode', 'json.decode') == 'mora.decode'
            else parse_metadata(candidate['raw']))
    track_list = data.get('trackList') or []
    remote = [track for track in track_list if isinstance(track, dict)]
    remote_identity = lambda track: mora_track_identity(track.get('materialNo'))
    originals = local_evidence(local)
    pairs = native_pairs(originals, remote, lambda row: row[1], remote_identity)
    differences = []
    # Only a complete, unique native track list can establish an absent identity.
    remote_ids = {remote_identity(track) for track in remote}
    if (isinstance(track_list, list) and remote and len(remote_ids) == len(remote) == len(track_list)
            and all(positive(identity) for identity in remote_ids)
            and ('packageTrack' not in data or positive(data['packageTrack']) == len(remote))):
        counts = Counter(identity for _, identity in originals)
        original_ids = set(counts)
        remaining = [track for track in remote if remote_identity(track) not in original_ids]
        pending = [(row, identity) for row, identity in originals if identity not in remote_ids]
        # Diagnostics can compare different editions. Require a unique title and
        # known compatible duration in both directions; never use audio quality
        # as a pairing condition, since quality is itself being checked.
        def title_key(value):
            return ''.join(c for c in unicodedata.normalize('NFKC', str(value or '')).casefold()
                           if not c.isspace() and not unicodedata.category(c).startswith('P'))

        def corresponds(row, track):
            title = title_key(row.get('title'))
            try:
                known_duration = float(row.get('duration') or 0) > 0 and float(track.get('duration') or 0) > 0
            except (TypeError, ValueError, OverflowError):
                return False
            return (bool(title) and title == title_key(track.get('title') or track.get('musicTitle'))
                    and known_duration and duration_compatible(row.get('duration'), track.get('duration')))

        for row, identity in pending:
            if not positive(identity) or counts[identity] != 1:
                continue
            candidates = [track for track in remaining if corresponds(row, track)]
            item = dict(trackId=row['id'], title=row['title'], original=identity)
            if len(candidates) == 1 and sum(corresponds(other, candidates[0]) for other, _ in pending) == 1:
                track = candidates[0]
                differences.append(dict(item, field='product', linked=remote_identity(track)))
                pairs.append(((row, identity), track))
            else:
                differences.append(dict(item, field='unmatched', linked=None))
    summary = audio_spec(data)
    package_format = positive(data.get('mediaFormatNo'))
    for (row, _), track in pairs:
        item = dict(trackId=row['id'], title=row['title'])
        # Track facts take precedence. Zero is unknown, and an explicitly
        # different delivery format must not inherit package specifications.
        detail = audio_spec(track)
        track_format = positive(track.get('mediaFormatNo'))
        spec = detail
        if not track_format or track_format == package_format:
            spec = dict(codec=detail['codec'] or summary['codec'], **{
                key: positive(detail[key]) or positive(summary[key])
                for key in ('bits', 'rate', 'channels')})
        codec = spec.get('codec')
        local_codec = str(row.get('codec') or '').upper()
        if codec and local_codec and local_codec != ('AAC' if codec == 'AAC-LC' else codec):
            differences.append(dict(item, field='codec', original=local_codec, linked=codec))
        fields = ('rate', 'channels') if local_codec == 'AAC' or codec == 'AAC-LC' else ('bits', 'rate', 'channels')
        differences.extend(dict(item, **difference) for difference in audio_differences(row, spec, fields=fields, number=positive))
    return differences


def best_guess(local, rows, summary, tracks):
    if not rows or not same_release_summary(local, summary, len(rows), number=positive):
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
    payload = json.loads(fetch_text(endpoint, MORA_PAGE_HOSTS, referer='https://mora.jp/'))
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
                url = mora_product_ref(urljoin('https://mora.jp/', row['packagePage']))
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
    for url, item in found.items():
        tracks = evidence[url]
        pairs = native_pairs(rows, tracks, lambda row: row[1], lambda track: mora_track_identity(track.get('materialNo')))
        if match := classify_release(len(rows), pairs, lambda row, track: pair_compatible(row[0], track, item)):
            item['match'] = match
    return unique_product_matches(list(found.values()),
        guess=lambda item: best_guess(local, rows, item, evidence[item['url']]))[:100]


def native_catalogs(data):
    return {str(data[k]) for k in ('distPartNo','cdPartNo','packageId','materialNo') if data.get(k)}


def candidate(value, local, *, raw=None, product=None):
    if raw is None:
        data, raw = metadata(value)
    else:
        data = parse_metadata(raw)
    remote_catalogs = native_catalogs(data)
    tracks = [t for t in (data.get('trackList') or []) if isinstance(t, dict)]
    rows = local_evidence(local)
    pairs = native_pairs(rows, tracks, lambda row: row[1], lambda track: mora_track_identity(track.get('materialNo')))
    facts = dict(title=data.get('title'), artist=data.get('artistName'),
                 date=data.get('dispStartDate') or '', catalog=data.get('distPartNo') or '',
                 **audio_spec(data), catalogMatches=sorted(set(local.get('native', {}).get('catalogs', []))&remote_catalogs),
                 matchedTracks=len(pairs), localTracks=sum(bool(identity) for _, identity in rows))
    result = product_preview(facts, tracks, PREVIEW_TRACKS, url=mora_product_url(value),
                             catalogs=sorted(remote_catalogs), raw=raw,
                             filename='packageMeta.jsonp', raw_format='jsonp')
    if match := classify_release(len(rows), pairs, lambda row, track: pair_compatible(row[0], track, result)):
        result['match'] = match
    if product is not None: product.bind_native(raw, data, 'mora.decode')
    return result


def catalog_search(service, cfg, keyword, *, local=None):
    return search(keyword, local=local)


def catalog_candidate(service, cfg, url, local, **kwargs):
    return candidate(url, local, product=service.product_facts(cfg), **kwargs)
