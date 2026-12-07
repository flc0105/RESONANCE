"""Map Qobuz catalog responses into the existing metadata panel contract."""
from ..qobuz.client import Client, album_id
from ..qobuz.settings import ConnectionSettings, require_credentials
from ..qobuz.catalog_cache import CatalogCache
from ..qobuz.tagging import display_title, name, tracks
from .meta_fields import mapped_meta


def require_metadata_credentials(cfg):
    try:
        require_credentials(cfg)
    except ValueError as exc:
        raise ValueError(f'{exc}，请前往设置 → 插件管理 → Album Organizer → Qobuz 设置') from exc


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

    def candidate(self, value, refresh=False):
        aid = album_id(value)
        cfg = self.connection.snapshot()
        cached = None if refresh else self.cache.load(cfg, aid)
        if cached:
            data, raw, context, origin = cached
        else:
            require_metadata_credentials(cfg)
            with Client(cfg) as client:
                data, raw, context = client.catalog(aid)
            self.cache.save(cfg, aid, raw, context)
            origin = 'online'
        return dict(url='https://play.qobuz.com/album/'+aid, title=display_title(data), artist=name(data,'artist'),
                    date=data.get('release_date_original'), tracks=len(tracks(data)), catalogs=[aid],
                    trackTitles=[display_title(t) for t in tracks(data)],
                    meta=mapped_meta(data.get('description'), data.get('release_date_original'), copyright=data.get('copyright')),
                    descriptionLanguage=data.get('description_language'), cacheOrigin=origin,
                    raw=raw.decode('utf-8'), filename=aid+'.json', format='json')
