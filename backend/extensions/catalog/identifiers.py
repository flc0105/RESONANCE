"""Canonical product references and cache identities from provider manifests."""
import re
from urllib.parse import urlsplit, urlunsplit
from backend.metadata.repository import identifiers_for


MORA_PAGE_HOSTS = frozenset({'mora.jp', 'www.mora.jp'})


def apple_album_id(value):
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


def validate_https_url(url, hosts):
    parts = urlsplit(url)
    if (parts.scheme != 'https' or parts.hostname not in hosts or parts.username is not None
            or parts.password is not None or parts.port not in (None, 443)):
        raise ValueError('无效 mora URL 或重定向地址')
    return parts


def mora_product_url(value):
    if not isinstance(value, str):
        raise ValueError('请输入 mora 商品链接')
    parts = urlsplit(value.strip())
    if parts.scheme == 'http':
        parts = parts._replace(scheme='https')
    url = urlunsplit(parts._replace(fragment=''))
    parts = validate_https_url(url, MORA_PAGE_HOSTS)
    if not re.fullmatch(r'/package/[^/]+/[^/]+/?', parts.path):
        raise ValueError('请输入 mora 商品链接：https://mora.jp/package/.../.../')
    return url


def mora_product_ref(value):
    return 'https://mora.jp'+urlsplit(mora_product_url(value)).path.rstrip('/')+'/'


def product_ref(provider, value, registry=None):
    from .registry import preset_registry
    from .handlers import resolve_handler
    cfg=(registry or preset_registry()).get(provider)['identity']
    if 'handler' in cfg: return resolve_handler(cfg['handler'])(value)
    if isinstance(value,str) and 'urlPattern' in cfg:
        matched=re.fullmatch(cfg['urlPattern'],value.strip())
        if matched: value=matched.group(1)
    if not isinstance(value,str) or len(value)>512 or not re.fullmatch(cfg.get('pattern',r'[A-Za-z0-9_-]+'),value.strip()):
        raise ValueError('无效商品 ID')
    return value.strip()


def cache_identity(provider, value, registry=None):
    """Product identity used by all snapshot scopes and locales."""
    from .registry import preset_registry
    from .handlers import resolve_handler
    registry=registry or preset_registry(); cfg=registry.get(provider)['identity']
    ref=product_ref(provider,value,registry)
    if 'cacheHandler' in cfg: ref=resolve_handler(cfg['cacheHandler'])(ref)
    return provider,ref


def cache_key(provider, value, registry=None):
    from .registry import preset_registry
    registry=registry or preset_registry(); cfg=registry.get(provider)['identity']
    if cfg.get('managedCache'): raise ValueError('此来源使用独立缓存范围')
    return (*cache_identity(provider,value,registry),cfg.get('cacheScope',''),cfg.get('cacheLocale',''))


def links_from_identifiers(identifiers, registry):
    """Decode stored product records using the caller's explicit registry."""
    links = {}
    for provider, value in identifiers.items():
        if provider in registry.configs and isinstance(value, dict):
            ref = value.get(registry.get(provider)['identity'].get('storageKey', 'id'))
            if isinstance(ref, str) and ref:
                links[provider] = ref
    return links


def links_for(c, album_id, registry):
    return links_from_identifiers(identifiers_for(c, album_id), registry)


def normalize_links(changes, registry):
    """Validate product references before passing opaque records to storage."""
    if not isinstance(changes, dict) or set(changes) - set(registry.ids(role=None)):
        raise ValueError('无效平台商品关联')
    result = {}
    for provider, value in changes.items():
        if value is None:
            result[provider] = None
            continue
        cfg = registry.get(provider)['identity']
        result[provider] = {**cfg.get('extra', {}), cfg.get('storageKey', 'id'): product_ref(provider, value, registry)}
    return result
