"""Map Qobuz catalog responses into the existing metadata panel contract."""
from ..qobuz.client import Client, album_id
from ..qobuz.settings import ConnectionSettings, require_credentials
from ..qobuz.catalog_cache import CatalogCache
from ..qobuz.tagging import display_title, name, tracks
from .meta_fields import mapped_meta, mapped_genres
from ...album_meta import genre_key


def require_metadata_credentials(cfg):
    try:
        require_credentials(cfg)
    except ValueError as exc:
        raise ValueError(f'{exc}，请前往设置 → 插件管理 → Metadata Manager → Qobuz 连接设置') from exc


def catalog_genres(data):
    genre = data.get('genre')
    if not isinstance(genre, dict):
        return []
    name, slug = genre.get('name'), genre.get('slug')
    # Prefer the supplied leaf spelling when it corresponds to the same slug.
    paths = data.get('genres_list')
    if isinstance(paths, list) and isinstance(slug, str) and slug.strip():
        for path in reversed(paths):
            if not isinstance(path, str):
                continue
            leaf = path.rsplit('→', 1)[-1].strip()
            if leaf.isascii() and genre_key(leaf).replace(' ', '-') == genre_key(slug):
                return mapped_genres([leaf])
    return mapped_genres([name])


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
        meta = mapped_meta(data.get('description'), data.get('release_date_original'), copyright=data.get('copyright'), record_label=name(data, 'label'))
        genres = catalog_genres(data)
        if genres:
            meta['genre'] = genres
        return dict(url='https://play.qobuz.com/album/'+aid, title=display_title(data), artist=name(data,'artist'),
                    date=data.get('release_date_original'), tracks=len(tracks(data)), catalogs=[aid],
                    trackTitles=[display_title(t) for t in tracks(data)],
                    meta=meta,
                    descriptionLanguage=data.get('description_language'), cacheOrigin=origin,
                    raw=raw.decode('utf-8'), filename=aid+'.json', format='json')
