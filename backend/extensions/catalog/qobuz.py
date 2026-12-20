"""Map Qobuz catalog responses into the existing metadata panel contract."""
import json
import math
from ..qobuz_provider.client import Client, ProviderError
from ..qobuz_provider.settings import ConnectionSettings, require_credentials
from ..qobuz_provider.catalog_cache import CatalogCache
from ..qobuz_provider.product import display_title, name, tracks, qobuz_album_id
from .release_match import native_pairs, product_match, search_product_match, unique_product_matches
from .product_facts import ProductFacts, TrackMapping, product_preview, product_upc, positive, audio_differences
from .results import CatalogError
from ..contracts import SettingsAction
from backend.library.sources import source_id, qobuz_tag_id
from backend.media.audio_info import row_tag_fields

# Native response fields; user-defined matching paths are independent.
PREVIEW_TRACKS = TrackMapping({'title':{'handler':'qobuz.title'}, 'positionHandler':'qobuz.position', 'isrc':'isrc'})


def require_metadata_credentials(cfg):
    try:
        require_credentials(cfg)
    except ValueError as exc:
        raise CatalogError('auth_required',f'{exc}，请前往设置 → 插件管理中的 Qobuz 连接设置') from exc


def audio_spec(data):
    """Qobuz advertises maximum sampling rate in kHz, not Hz."""
    bits = positive(data.get('maximum_bit_depth'))
    try:
        rate = float(data.get('maximum_sampling_rate')) * 1000
        rate = int(rate) if math.isfinite(rate) and rate > 0 and rate.is_integer() else 0
    except (TypeError, ValueError, OverflowError):
        rate = 0
    result = {}
    if bits:
        result['bits'] = bits
    if rate:
        result['rate'] = rate
    if bits and rate:
        result['codec'] = 'FLAC'
    if channels := positive(data.get('maximum_channel_count')):
        result['channels'] = channels
    return result


def original_product_differences(local, candidate, product):
    rows = local.get('trackRows', [])
    if not rows or {source_id(row['source']) for row in rows} != {'qobuz'}:
        return []
    original = local.get('native', {}).get('qobuzId')
    catalogs = candidate.get('catalogs', [])
    if not original or len(catalogs) != 1 or not catalogs[0]:
        return []
    differences = []
    if original != catalogs[0]:
        differences.append(dict(field='product', original=original, linked=catalogs[0]))
    def identity(row):
        tags = row_tag_fields(row)
        ids = set(tags.get('trackid', ())) - {''}
        return next(iter(ids)) if qobuz_tag_id(tags) == original and len(ids) == 1 else ''
    data = (product.data if product is not None and product.raw == candidate['raw']
            and product.cfg.get('handlers', {}).get('decode', 'json.decode') == 'json.decode'
            else json.loads(candidate['raw']))
    pairs = native_pairs(rows, [track for track in tracks(data) if isinstance(track, dict)], identity,
                         lambda track: str(track.get('id') or ''))
    for row, track in pairs:
        # Qobuz exposes per-track advertised maximums, not the downloaded file
        # specification. A smaller maximum proves a conflict; a larger one does not.
        for difference in audio_differences(row, audio_spec(track)):
            if difference['original'] > difference['linked']:
                differences.append(dict(trackId=row['id'], title=row['title'], **difference, linkedMaximum=True))
    return differences


def summary_details(data):
    details = audio_spec(data)
    if upc := product_upc(data.get('upc')):
        details['upc'] = upc
    relationship = data.get('tracks')
    songs = relationship.get('items') if isinstance(relationship, dict) else None
    if isrc := PREVIEW_TRACKS.first_isrc(songs if isinstance(songs, list) else []):
        details['firstIsrc'] = isrc
    return details


def release_facts(data):
    return dict(title=display_title(data), artist=name(data, 'artist'),
                date=data.get('release_date_original'), **summary_details(data))


class QobuzMetadata:
    def __init__(self, data_dir):
        self.connection = ConnectionSettings(data_dir)
        self.cache = CatalogCache(data_dir)

    def search(self, keyword, *, local=None, cfg=None):
        connection = self.connection.snapshot()
        require_metadata_credentials(connection)
        with Client(connection) as client:
            items = client.search(keyword, artist=(local or {}).get('artist'), title=(local or {}).get('album'))
        hits, seen = [], set()
        for item in items:
            try:
                value = item['id']
                aid = qobuz_album_id(str(value) if type(value) is int else value)
                if aid in seen:
                    continue
                seen.add(aid)
                hit = dict(release_facts(item), url='https://play.qobuz.com/album/'+aid,
                           tracks=item.get('tracks_count'), catalog=aid)
                relationship = item.get('tracks')
                songs = relationship.get('items') if isinstance(relationship, dict) else None
                if cfg and local and local.get('trackRows'):
                    detailed = [t for t in songs if isinstance(t, dict)] if isinstance(songs, list) else []
                    complete = bool(detailed and len(detailed) == len(songs) == item.get('tracks_count')
                                    and relationship.get('total', len(songs)) == len(songs)
                                    and not relationship.get('next') and relationship.get('offset', 0) == 0)
                    evidence = dict(hit, catalogs=[aid])
                    product = ProductFacts(cfg)
                    if detailed:
                        evidence_data = dict(item, tracks={'items':detailed})
                        evidence['raw'] = json.dumps(evidence_data)
                        product.bind_native(evidence['raw'], evidence_data)
                    if match := search_product_match(cfg, evidence, local, complete=complete,
                                                     load_cached=lambda p: self.candidate(aid, cache_only=True, product=p),
                                                     audio_spec=audio_spec, product=product):
                        hit['match'] = match
                hits.append(hit)
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        return unique_product_matches(hits, local)

    def candidate(self, value, refresh=False, *, cache_only=False, product=None):
        aid = qobuz_album_id(value)
        cfg = self.connection.snapshot()
        cached = None if refresh else self.cache.load(cfg, aid, **({"cache_only": True} if cache_only else {}))
        if cached:
            data, raw, context, origin = cached
        else:
            if cache_only:
                raise FileNotFoundError('没有对应的 Qobuz 元数据缓存')
            require_metadata_credentials(cfg)
            with Client(cfg) as client:
                data, raw, context = client.catalog(aid)
            self.cache.save(cfg, aid, raw, context)
            origin = 'online'
        raw = raw.decode('utf-8')
        if product is not None: product.bind_native(raw, data)
        return product_preview(dict(release_facts(data), descriptionLanguage=data.get('description_language'),
                                    cacheOrigin=origin), tracks(data), PREVIEW_TRACKS,
                               url='https://play.qobuz.com/album/'+aid, catalogs=[aid],
                               raw=raw, filename=aid+'.json')


def _catalog_call(method,*args,**kwargs):
    try: return method(*args,**kwargs)
    except ProviderError as exc:
        code='auth_required' if exc.status in (401,403) else 'product_not_found' if exc.status==404 else 'network_error' if exc.retry or exc.status else 'config_invalid'
        raise CatalogError(code,str(exc)) from exc


def catalog_search(service, cfg, keyword, *, local=None):
    adapter = service.adapter('qobuz')
    if adapter is None:
        raise CatalogError('auth_required','请完成连接设置')
    return _catalog_call(adapter.search,keyword,local=local,cfg=cfg)


def catalog_candidate(service, cfg, url, local, **kwargs):
    adapter = service.adapter('qobuz')
    if adapter is None:
        raise CatalogError('auth_required','请完成连接设置')
    product = service.product_facts(cfg)
    result = _catalog_call(adapter.candidate,url,product=product,**kwargs)
    if match := product_match(cfg, result, local, audio_spec=audio_spec, product=product):
        result['match'] = match
    return result


def catalog_settings(service, action, params):
    connection = service.adapter('qobuz').connection
    return {SettingsAction.GET: connection.get_settings, SettingsAction.SAVE: connection.save_settings,
            SettingsAction.DISCOVER: connection.discover, SettingsAction.TEST: connection.test_connection}[action](params)


def create_adapter(data_dir):
    return QobuzMetadata(data_dir) if data_dir is not None else None
