"""Online album metadata lookup; shared by Organizer and album actions."""
from urllib.parse import urlsplit
from . import mora
from .apple import AppleMetadata, album_id
from ...library import ident
from ...album_meta import FIELDS
from ...metadata_cache import read_raw, save_raw


class OnlineMetadata:
    def __init__(self, cache_dir=None, qobuz=None):
        self.apple = AppleMetadata()
        self.cache_dir = cache_dir
        self.qobuz = qobuz

    def provider(self, params):
        provider = params.get('provider')
        if provider not in ('mora', 'apple') and not (provider == 'qobuz' and self.qobuz):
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

    def cache_path(self, provider, url):
        if provider == 'apple':
            return self.cache_dir / 'apple' / 'jp' / (album_id(url)+'.json')
        # The validated product path, not query parameters or the local Album ID,
        # identifies a mora response. No arbitrary URL segment becomes a path.
        path = urlsplit(mora.product_url(url)).path.rstrip('/')
        return self.cache_dir / 'mora' / (ident(path)+'.jsonp')

    def with_genres(self, result, params):
        if params.get('provider') != 'apple' or params.get('field') != 'genre':
            return result
        aid = album_id(result['url'])
        path = self.cache_dir / 'apple' / 'jp' / 'en-US' / (aid+'.json') if self.cache_dir else None
        try:
            genres = self.apple.localized_genres(aid, path, params.get('refresh') is True)
            if genres:
                result['meta']['genre'] = genres
        except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
            pass  # Japanese catalog names remain usable when localization fails.
        result['genreLocaleAttempted'] = True
        return result

    def candidate(self, params, local):
        provider = self.provider(params)
        url = params.get('url')
        if provider == 'qobuz':
            try:
                return self.qobuz.candidate(url, params.get('refresh') is True)
            except (OSError, KeyError, TypeError, AttributeError, IndexError) as exc:
                raise ValueError(f'在线元数据请求失败：{exc}') from None
        def fetch(**kwargs):
            if provider == 'mora':
                return mora.candidate(url, local['catalogs'], local['trackIds'], **kwargs)
            return self.apple.candidate(url, **kwargs)
        try:
            # The edit action opts into caching. Existing read-only lookups and
            # Organizer year selection retain their original request semantics.
            if not self.cache_dir:
                return self.with_genres(fetch(), params)
            path = self.cache_path(provider, url)
            if isinstance(params.get('field'), str) and params['field'] in FIELDS | {'composer'} and not params.get('refresh'):
                try:
                    return self.with_genres(fetch(raw=read_raw(path, mora.MAX_RESPONSE_BYTES).decode('utf-8')), params)
                except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
                    pass  # Missing or damaged cache: obtain a fresh response.
            result = fetch()
            save_raw(path, result['raw'])
            return self.with_genres(result, params)
        except (OSError, KeyError, TypeError, AttributeError, IndexError) as exc:
            raise ValueError(f'在线元数据请求失败：{exc}') from None
