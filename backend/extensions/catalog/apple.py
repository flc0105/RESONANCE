"""Apple Music JP album metadata, using the shared catalog client."""
import json
import re
import time
from urllib.parse import urlencode, urlsplit, urlunsplit, urljoin, parse_qsl
from ..apple_catalog import AppleCatalog, AppleTransportError, BASE, API, META_LIMIT
from .identifiers import apple_album_id
from .release_match import product_match, search_product_match, unique_product_matches
from .results import CatalogError
from .apple_credits import project as project_credits
from .product_facts import ProductFacts, TrackMapping, product_preview, product_upc, positive, text

CACHE_SCOPE = 'jp'
LOCALES = ('ja', 'en-US')
CREDITS_QUERY = {'include[songs]': 'credits'}

# Native response fields; user-defined matching paths are independent.
PREVIEW_TRACKS = TrackMapping({'title':'attributes.name', 'disc':'attributes.discNumber', 'track':'attributes.trackNumber', 'isrc':'attributes.isrc'}, title_fallback='')


def album_url(item):
    aid = str(item['id'])
    url = item['attributes']['url']
    if item['type'] != 'albums' or not isinstance(url,str) or not url.startswith('https://') or apple_album_id(url) != aid:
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
    if isrc := PREVIEW_TRACKS.first_isrc(song_rows(tracks)):
        details['firstIsrc'] = isrc
    return details


def release_facts(attributes, tracks):
    return dict(title=attributes.get('name'), artist=attributes.get('artistName'),
                date=attributes.get('releaseDate'), **summary_details(attributes, tracks))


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
                hit = dict(release_facts(a, songs), url=url, tracks=a.get('trackCount'), catalog=item['id'])
                if cfg and local and local.get('trackRows'):
                    # Some search relationships contain only song references.
                    detailed = song_rows(songs)
                    complete = bool(detailed and len(detailed) == len(songs) == a.get('trackCount') and not rel.get('next'))
                    evidence = dict(hit, catalogs=[str(item['id'])])
                    product = ProductFacts(cfg)
                    if detailed:
                        evidence_data = {'data':[dict(item, relationships={'tracks':{'data':detailed}})]}
                        evidence['raw'] = json.dumps(evidence_data)
                        product.bind_native(evidence['raw'], evidence_data)
                    def load_cached(cached_product):
                        raw = self.cached_album(cfg['id'], str(item['id']), cache, LOCALES[0])
                        return self.candidate(str(item['id']), raw=raw, product=cached_product)
                    if match := search_product_match(cfg, evidence, local, complete=complete,
                                                     load_cached=load_cached if cache is not None else None, title_key=match_title, product=product):
                        hit['match'] = match
                hits.append(hit)
            except (KeyError, TypeError, ValueError):
                continue
        return unique_product_matches(hits, local)

    def candidate(self, value, *, raw=None, locale=LOCALES[0], product=None, deadline=None):
        aid = apple_album_id(value)
        if raw is not None:
            return self.summarize(aid, json.loads(raw), raw, product=product)
        deadline = deadline if deadline is not None else time.monotonic()+90
        path = f'albums/{aid}'
        query = {'include': 'tracks', **CREDITS_QUERY, 'l': locale}
        data = self.client.catalog('jp', path+'?' + urlencode(query), deadline)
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
            query = dict(parse_qsl(u.query)); query.update(CREDITS_QUERY, l=locale)
            page = self.client.catalog('jp', path+'/tracks?' + urlencode(query), deadline)
            tracks.extend(page['data'])
            rel.pop('next', None)
            if page.get('next'):
                rel['next'] = page['next']
        raw = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
        return self.summarize(aid, data, raw, product=product)

    @staticmethod
    def cached_album(provider, aid, cache, locale):
        if cache is None:
            raise FileNotFoundError('没有 Apple Music 商品缓存')
        raw, _ = cache.load(provider, aid, CACHE_SCOPE, locale, META_LIMIT)
        return raw.decode('utf-8')

    def acquire(self, provider, value, cache, *, refresh=False, cache_only=False, product=None):
        """Read the product cache, or acquire both localized responses together."""
        aid = apple_album_id(value)
        if not refresh:
            try:
                ja = self.candidate(aid, raw=self.cached_album(provider, aid, cache, LOCALES[0]), product=product)
                if product is not None: product.validate_roots()
            except (FileNotFoundError, ValueError, KeyError, TypeError, AttributeError, IndexError):
                if cache_only:
                    raise
            else:
                return dict(ja, cacheOrigin='cache')
        if cache_only:
            raise FileNotFoundError('缺少完整 Apple Music 商品缓存')
        deadline = time.monotonic()+90
        ja = self.candidate(aid, deadline=deadline, product=product)
        if product is not None: product.validate_roots()
        en = self.candidate(aid, locale=LOCALES[1], deadline=deadline)
        if cache is not None:
            with cache.db() as c:
                for locale, item in zip(LOCALES, (ja, en)):
                    cache.put(c, provider, aid, CACHE_SCOPE, locale, item['raw'])
        return dict(ja, cacheOrigin='online')

    def localized_resource(self, provider, value, cache):
        aid = apple_album_id(value)
        raw = self.cached_album(provider, aid, cache, LOCALES[1])
        data = json.loads(raw)
        albums = data['data']
        if len(albums) != 1 or str(albums[0]['id']) != aid:
            raise ValueError('Apple Music 专辑身份不匹配')
        album_url(albums[0])
        return data, 'cache'

    def localized_tracks(self, provider, value, cache):
        aid = apple_album_id(value)
        en, origin = self.localized_resource(provider, aid, cache)
        ja = json.loads(self.cached_album(provider, aid, cache, LOCALES[0]))
        return project_credits(aid, ja, en), origin

    @staticmethod
    def summarize(aid, data, raw, *, product=None):
        albums = data.get('data', [])
        if len(albums) != 1 or str(albums[0].get('id')) != aid:
            raise ValueError('Apple Music 专辑身份不匹配')
        album = albums[0]
        url = album_url(album)
        a = album['attributes']
        rel = album['relationships']['tracks']
        tracks = rel['data']
        if rel.get('next'):
            raise CatalogError('cache_missing', '缺少完整 Apple Music 曲目缓存')
        if not isinstance(tracks, list):
            raise ValueError('Apple Music 曲目数据不完整')
        tracks = song_rows(tracks)
        if len(raw.encode('utf-8')) > META_LIMIT:
            raise ValueError('Apple Music 元数据超过 16 MiB')
        if product is not None: product.bind_native(raw, data)
        return product_preview(release_facts(a, tracks), tracks, PREVIEW_TRACKS,
                               url=url, catalogs=[aid], raw=raw, filename=aid+'.json',
                               declared_count=positive(a.get('trackCount')) or len(tracks))


def _catalog_call(method,*args,**kwargs):
    try: return method(*args,**kwargs)
    except AppleTransportError as exc:
        message={'timeout':'Apple Music 请求超时','network_error':'Apple Music 连接失败','auth_required':'无法取得 Apple Music 授权'}.get(exc.code,str(exc))
        raise CatalogError(exc.code,message) from exc


def catalog_search(service, cfg, keyword, *, local=None):
    return _catalog_call(service.adapter('apple').search,keyword,local=local,cfg=cfg,cache=service.cache)


def catalog_candidate(service, cfg, url, local, **kwargs):
    product = service.product_facts(cfg)
    result = _catalog_call(service.adapter('apple').acquire,cfg['id'],url,service.cache,product=product,**kwargs)
    if match := product_match(cfg, result, local, title_key=match_title, product=product):
        result['match'] = match
    return result


def album_en(service, cfg, url, refresh, cache_only):
    return service.adapter('apple').localized_resource(cfg['id'], url, service.cache)


def tracks_en(service, cfg, url, refresh, cache_only):
    return service.adapter('apple').localized_tracks(cfg['id'], url, service.cache)


def create_adapter(data_dir):
    return AppleMetadata()
