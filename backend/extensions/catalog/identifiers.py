"""Canonical platform product references and cache keys."""
from urllib.parse import urlsplit

CATALOG_PROVIDERS = ('apple', 'mora', 'qobuz')


def product_ref(provider, value):
    if provider == 'apple':
        from .apple import album_id
        return album_id(value)
    if provider == 'qobuz':
        from ..qobuz.client import album_id
        return album_id(value)
    if provider == 'mora':
        from .mora import product_url
        path = urlsplit(product_url(value)).path.rstrip('/')
        return 'https://mora.jp' + path + '/'
    raise ValueError('无效元数据来源')


def cache_key(provider, value):
    ref = product_ref(provider, value)
    if provider == 'apple':
        return provider, ref, 'jp', 'ja'
    if provider == 'mora':
        from ...library import ident
        # Stable indexed identity; existing opaque cache keys migrate losslessly.
        return provider, ident(urlsplit(ref).path.rstrip('/')), '', ''
    raise ValueError('Qobuz 缓存需要连接范围')

