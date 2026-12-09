"""Online album metadata lookup; shared by Organizer and album actions."""
from . import mora
from .apple import AppleMetadata, album_id
from ...album_meta import FIELDS
from ...metadata_cache import MetadataCache
from .identifiers import cache_key, CATALOG_PROVIDERS
from .track_credits import TRACK_FIELDS


class OnlineMetadata:
    def __init__(self, data_dir=None, qobuz=None):
        self.apple = AppleMetadata()
        self.cache = MetadataCache(data_dir) if data_dir is not None else None
        self.qobuz = qobuz

    def provider(self, params):
        provider = params.get('provider')
        if provider not in CATALOG_PROVIDERS or (provider == 'qobuz' and not self.qobuz):
            raise ValueError('请选择元数据来源')
        return provider

    def search(self, params):
        provider = self.provider(params)
        keyword = params.get('keyword')
        if not isinstance(keyword, str) or not keyword.strip() or len(keyword) > 512:
            raise ValueError('请输入搜索关键词')
        try:
            return {'mora':mora.search, 'apple':self.apple.search, **({'qobuz':self.qobuz.search} if self.qobuz else {})}[provider](keyword.strip())
        except OSError as exc:
            raise ValueError(f'在线搜索失败：{exc}') from None

    def with_genres(self, result, params, *, cache_only=False):
        if params.get('provider') != 'apple' or params.get('field') != 'genre':
            return result
        aid = album_id(result['url'])
        genres = self.apple.localized_genres(aid, self.cache, params.get('refresh') is True, **({'cache_only': True} if cache_only else {}))
        if genres:
            result['meta']['genre'] = genres
        else:
            result['meta'].pop('genre', None)
        result['genreLocaleAttempted'] = True
        return result

    def candidate(self, params, local, *, cache_only=False):
        provider = self.provider(params)
        url = params.get('url')
        if provider == 'qobuz':
            try:
                return self.qobuz.candidate(url, params.get('refresh') is True, **({'cache_only': True} if cache_only else {}))
            except (OSError, KeyError, TypeError, AttributeError, IndexError) as exc:
                raise ValueError(f'在线元数据请求失败：{exc}') from None
        def fetch(**kwargs):
            if provider == 'mora':
                return mora.candidate(url, local['catalogs'], local['trackIds'], **kwargs)
            return self.apple.candidate(url, **kwargs)
        try:
            # The edit action opts into caching. Existing read-only lookups and
            # Organizer year selection retain their original request semantics.
            if not self.cache:
                if cache_only:
                    raise FileNotFoundError('没有元数据缓存')
                return self.with_genres(fetch(), params)
            key = cache_key(provider, url)
            if isinstance(params.get('field'), str) and params['field'] in FIELDS | TRACK_FIELDS.keys() | {'identifiers'} and not params.get('refresh'):
                try:
                    result = fetch(raw=self.cache.load(*key, limit=mora.MAX_RESPONSE_BYTES)[0].decode('utf-8'))
                    result['cacheOrigin'] = 'cache'
                except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
                    if cache_only:
                        raise ValueError('没有可用的元数据缓存') from None
                    pass  # Missing or damaged cache: obtain a fresh response.
                else:
                    return self.with_genres(result, params, **({'cache_only': True} if cache_only else {}))
            if cache_only:
                raise FileNotFoundError('没有对应的元数据缓存')
            result = fetch()
            self.cache.save(*key, result['raw'])
            result['cacheOrigin'] = 'online'
            return self.with_genres(result, params)
        except (OSError, KeyError, TypeError, AttributeError, IndexError) as exc:
            raise ValueError(f'在线元数据请求失败：{exc}') from None
