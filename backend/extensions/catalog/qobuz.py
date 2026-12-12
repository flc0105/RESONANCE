"""Map Qobuz catalog responses into the existing metadata panel contract."""
import json
import math
from ..qobuz_provider.client import Client
from ...sources import qobuz_album_id
from ..qobuz_provider.settings import ConnectionSettings, require_credentials
from ..qobuz_provider.catalog_cache import CatalogCache
from ..qobuz_provider.product import display_title, name, tracks
from .track_credits import search_product_match, unique_product_matches
from .product_facts import native_track_mapping, product_upc, positive
from .results import CatalogError


def require_metadata_credentials(cfg):
    try:
        require_credentials(cfg)
    except ValueError as exc:
        raise CatalogError('auth_required',f'{exc}，请前往设置 → 插件管理 → Metadata Manager → Qobuz 连接设置') from exc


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


def summary_details(data):
    details = audio_spec(data)
    if upc := product_upc(data.get('upc')):
        details['upc'] = upc
    relationship = data.get('tracks')
    songs = relationship.get('items') if isinstance(relationship, dict) else None
    if isrc := native_track_mapping('qobuz').first_isrc(songs if isinstance(songs, list) else []):
        details['firstIsrc'] = isrc
    return details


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
                hit = dict(url='https://play.qobuz.com/album/'+aid, title=display_title(item),
                           artist=name(item, 'artist'), tracks=item.get('tracks_count'),
                           date=item.get('release_date_original'), catalog=aid, **summary_details(item))
                relationship = item.get('tracks')
                songs = relationship.get('items') if isinstance(relationship, dict) else None
                if cfg and local and local.get('trackRows'):
                    detailed = [t for t in songs if isinstance(t, dict)] if isinstance(songs, list) else []
                    complete = bool(detailed and len(detailed) == len(songs) == item.get('tracks_count')
                                    and relationship.get('total', len(songs)) == len(songs)
                                    and not relationship.get('next') and relationship.get('offset', 0) == 0)
                    evidence = dict(hit, catalogs=[aid])
                    if detailed:
                        evidence['raw'] = json.dumps(dict(item, tracks={'items':detailed}))
                    cached = None
                    if not complete:
                        try:
                            cached = self.candidate(aid, cache_only=True)
                        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
                            pass
                    if match := search_product_match(cfg, evidence, local, complete=complete, cached=cached, audio_spec=audio_spec):
                        hit['match'] = match
                hits.append(hit)
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        return unique_product_matches(hits, local)

    def candidate(self, value, refresh=False, *, cache_only=False):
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
        return dict(url='https://play.qobuz.com/album/'+aid, title=display_title(data), artist=name(data,'artist'),
                    date=data.get('release_date_original'), tracks=len(tracks(data)), catalogs=[aid],
                    trackTitles=native_track_mapping('qobuz').titles(tracks(data)),
                    descriptionLanguage=data.get('description_language'), cacheOrigin=origin,
                    raw=raw.decode('utf-8'), filename=aid+'.json', format='json', **summary_details(data))
