"""Map Qobuz catalog responses into the existing metadata panel contract."""
from ..qobuz_provider.client import Client, album_id
from ..qobuz_provider.settings import ConnectionSettings, require_credentials
from ..qobuz_provider.catalog_cache import CatalogCache
from ..qobuz_provider.product import display_title, name, tracks
from .results import CatalogError


def require_metadata_credentials(cfg):
    try:
        require_credentials(cfg)
    except ValueError as exc:
        raise CatalogError('auth_required',f'{exc}，请前往设置 → 插件管理 → Metadata Manager → Qobuz 连接设置') from exc


class QobuzMetadata:
    def __init__(self, data_dir):
        self.connection = ConnectionSettings(data_dir)
        self.cache = CatalogCache(data_dir)

    def search(self, keyword):
        cfg = self.connection.snapshot()
        require_metadata_credentials(cfg)
        with Client(cfg) as client:
            items = client.search(keyword)
        hits, seen = [], set()
        for item in items:
            try:
                value = item['id']
                aid = album_id(str(value) if type(value) is int else value)
                if aid in seen:
                    continue
                seen.add(aid)
                hits.append(dict(url='https://play.qobuz.com/album/'+aid, title=display_title(item),
                                 artist=name(item, 'artist'), tracks=item.get('tracks_count'),
                                 date=item.get('release_date_original'), catalog=aid))
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        return hits

    def candidate(self, value, refresh=False, *, cache_only=False):
        aid = album_id(value)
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
                    trackTitles=[display_title(t) for t in tracks(data)],
                    descriptionLanguage=data.get('description_language'), cacheOrigin=origin,
                    raw=raw.decode('utf-8'), filename=aid+'.json', format='json')
