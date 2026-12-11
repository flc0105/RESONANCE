"""Apple Music JP album metadata, using the shared catalog client."""
from ...metadata_contract import ReleaseType
import json
import re
import time
from urllib.parse import urlencode, urlsplit, urlunsplit, urljoin, parse_qsl
from ..apple_catalog import AppleCatalog, BASE, API, META_LIMIT
from .track_credits import first_track_isrc, product_upc, search_product_match, unique_product_matches, positive, text


def album_id(value):
    if not isinstance(value, str) or len(value) > 4096:
        raise ValueError('请输入 Apple Music JP 专辑链接或 ID')
    value = value.strip()
    if re.fullmatch(r'[0-9]+', value):
        return value
    u = urlsplit(value)
    m = re.fullmatch(r'/jp/album/(?:[^/]+/)?([0-9]+)/?', u.path)
    if u.scheme != 'https' or u.netloc != 'music.apple.com' or not m:
        raise ValueError('请输入 Apple Music JP 专辑链接或 ID')
    return m.group(1)


def album_url(item):
    aid = str(item['id'])
    url = item['attributes']['url']
    if item['type'] != 'albums' or not isinstance(url,str) or not url.startswith('https://') or album_id(url) != aid:
        raise ValueError('Apple Music 专辑身份不匹配')
    return url


def match_title(value):
    # Apple appends release-type suffixes that are absent in local tags.
    return text(re.sub(r'\s[-–—]\s*(Single|EP)\s*$', '', value, flags=re.I)) if isinstance(value, str) else ''


def song_rows(tracks):
    """Only Song resources contain per-track Apple metadata."""
    return [t for t in tracks if isinstance(t, dict) and t.get('type') == 'songs'
            and isinstance(t.get('attributes'), dict)]


def summary_details(attributes, tracks=()):
    details = {}
    traits = attributes.get('audioTraits')
    if isinstance(traits, list):
        quality = next((label for trait, label in (('hi-res-lossless', 'Hi-Res Lossless'),
                        ('lossless', 'Lossless'), ('lossy-stereo', 'AAC')) if trait in traits), None)
        labels = ([quality] if quality else []) + (['Dolby Atmos'] if 'atmos' in traits else [])
        if labels:
            details['audioQuality'] = labels
    if upc := product_upc(attributes.get('upc')):
        details['upc'] = upc
    attrs = [t['attributes'] for t in song_rows(tracks)]
    if isrc := first_track_isrc(attrs, lambda t: (positive(t.get('discNumber')), positive(t.get('trackNumber'))), lambda t: t.get('isrc')):
        details['firstIsrc'] = isrc
    return details


class AppleMetadata:
    def __init__(self):
        self.client = AppleCatalog()

    def search(self, keyword, *, local=None, cfg=None, cache=None):
        data = self.client.catalog('jp', 'search?' + urlencode({'term': keyword, 'types': 'albums', 'limit': 25, 'l': 'ja'}), time.monotonic()+45)
        hits = []
        seen = set()
        for item in data.get('results', {}).get('albums', {}).get('data', []):
            try:
                url = album_url(item)
                a = item['attributes']
                if item['id'] in seen:
                    continue
                seen.add(item['id'])
                relationships = item.get('relationships')
                rel = relationships.get('tracks') if isinstance(relationships, dict) else None
                rel = rel if isinstance(rel, dict) else {}
                songs = rel.get('data') if isinstance(rel.get('data'), list) else []
                hit = dict(url=url, title=a.get('name'), artist=a.get('artistName'), tracks=a.get('trackCount'), date=a.get('releaseDate'), catalog=item['id'], **summary_details(a, songs))
                if cfg and local and local.get('trackRows'):
                    # Some search relationships contain only song references.
                    detailed = [t for t in songs if isinstance(t, dict) and t.get('type') == 'songs' and isinstance(t.get('attributes'), dict)]
                    complete = bool(detailed and len(detailed) == len(songs) == a.get('trackCount') and not rel.get('next'))
                    evidence = dict(hit, catalogs=[str(item['id'])])
                    if detailed:
                        evidence['raw'] = json.dumps({'data':[dict(item, relationships={'tracks':{'data':detailed}})]})
                    cached = None
                    if cache is not None and not complete:
                        try:
                            identity = cfg['identity']
                            raw = cache.load('apple', str(item['id']), identity.get('cacheScope', ''), identity.get('cacheLocale', ''), META_LIMIT)[0].decode('utf-8')
                            cached = self.candidate(str(item['id']), raw=raw)
                        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
                            pass
                    if match := search_product_match(cfg, evidence, local, complete=complete, cached=cached, title_key=match_title):
                        hit['match'] = match
                hits.append(hit)
            except (KeyError, TypeError, ValueError):
                continue
        return unique_product_matches(hits, local)

    def candidate(self, value, *, raw=None, locale='ja'):
        aid = album_id(value)
        if raw is not None:
            return self.summarize(aid, json.loads(raw), raw)
        deadline = time.monotonic()+90
        path = f'albums/{aid}'
        data = self.client.catalog('jp', path+'?include=tracks&l='+locale, deadline)
        albums = data.get('data', [])
        if len(albums) != 1 or str(albums[0].get('id')) != aid:
            raise ValueError('Apple Music 专辑身份不匹配')
        album = albums[0]
        url = album_url(album)
        a = album['attributes']
        rel = album['relationships']['tracks']
        tracks = rel['data']
        seen = set()
        # The supplied am_meta.py assembles the complete relationship into the original album JSON.
        while rel.get('next'):
            u = urlsplit(urljoin(API, rel['next']))
            if u.scheme != 'https' or u.netloc != urlsplit(API).netloc or u.path != f'/v1/catalog/jp/{path}/tracks':
                raise ValueError('无效 Apple Music 曲目分页地址')
            key = urlunsplit(('', '', u.path, u.query, ''))
            if key in seen or len(seen) >= 100:
                raise ValueError('Apple Music 曲目分页异常')
            seen.add(key)
            query = dict(parse_qsl(u.query)); query['l'] = locale
            page = self.client.catalog('jp', path+'/tracks?' + urlencode(query), deadline)
            tracks.extend(page['data'])
            rel.pop('next', None)
            if page.get('next'):
                rel['next'] = page['next']
        raw = json.dumps(data, ensure_ascii=False, indent=2)+'\n'
        return self.summarize(aid, data, raw)

    def localized_resource(self, value, cache=None, refresh=False, *, cache_only=False, tracks=False):
        """Validated English resource; full track responses also satisfy album reads."""
        aid = album_id(value)
        def validate(raw):
            data=json.loads(raw)
            albums=data['data']
            if len(albums)!=1 or str(albums[0]['id'])!=aid or albums[0]['type']!='albums':
                raise ValueError('Apple Music 专辑身份不匹配')
            if tracks:
                self.summarize(aid,data,raw)
                ids=[str(t['id']) for t in song_rows(albums[0]['relationships']['tracks']['data'])]
                if len(ids)!=len(set(ids)): raise ValueError('Apple Music 曲目身份重复')
            return data
        old=None
        if cache is not None:
            try:
                old=cache.load('apple',aid,'jp','en-US',META_LIMIT)[0].decode('utf-8')
                if not refresh: return validate(old),'cache'
            except (OSError,ValueError,KeyError,TypeError,AttributeError,IndexError): pass
        if cache_only:
            raise FileNotFoundError('缺少完整 Apple 英文曲目分类缓存' if tracks else '缺少 Apple 英文专辑分类缓存')
        if tracks:
            raw=self.candidate(aid,locale='en-US')['raw']
        else:
            # When a complete resource is already cached, refresh the complete resource
            # rather than replacing its tracks with an album-only response.
            full=False
            if old:
                try: self.summarize(aid,json.loads(old),old); full=True
                except (ValueError,KeyError,TypeError,IndexError,AttributeError): pass
            raw=self.candidate(aid,locale='en-US')['raw'] if full else json.dumps(self.client.catalog('jp',f'albums/{aid}?l=en-US',time.monotonic()+45),ensure_ascii=False)
        data=validate(raw)
        if cache is not None: cache.save('apple',aid,'jp','en-US',raw)
        return data,'online'

    @staticmethod
    def release_type(attributes):
        if attributes.get('isCompilation') is True:
            return ReleaseType.COMPILATION.value
        title = attributes.get('name')
        if not isinstance(title, str) or not title.strip():
            return None
        suffix = re.search(r'\s[-–—]\s*(Single|EP)\s*$', title, re.IGNORECASE)
        return {'single': ReleaseType.SINGLE.value, 'ep': ReleaseType.EP.value}[suffix.group(1).lower()] if suffix else ReleaseType.ALBUM.value

    @staticmethod
    def summarize(aid, data, raw):
        albums = data.get('data', [])
        if len(albums) != 1 or str(albums[0].get('id')) != aid:
            raise ValueError('Apple Music 专辑身份不匹配')
        album = albums[0]
        url = album_url(album)
        a = album['attributes']
        rel = album['relationships']['tracks']
        tracks = rel['data']
        if rel.get('next') or not isinstance(tracks, list):
            raise ValueError('Apple Music 曲目数据不完整')
        tracks = song_rows(tracks)
        if len(raw.encode('utf-8')) > META_LIMIT:
            raise ValueError('Apple Music 元数据超过 16 MiB')
        return dict(url=url, title=a.get('name'), artist=a.get('artistName'), date=a.get('releaseDate'), tracks=positive(a.get('trackCount')) or len(tracks),
                    catalogs=[aid], trackTitles=[t.get('attributes', {}).get('name') or '' for t in tracks],
                    raw=raw, filename=aid+'.json', format='json', **summary_details(a, tracks))
