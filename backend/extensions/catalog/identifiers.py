"""Canonical product references and cache identities from provider manifests."""
import re
from ...album_meta import identifiers_for
from .registry import preset_registry
from .handlers import resolve_handler


def product_ref(provider, value, registry=None):
    cfg=(registry or preset_registry()).get(provider)['identity']
    if 'handler' in cfg: return resolve_handler(cfg['handler'])(value)
    if isinstance(value,str) and 'urlPattern' in cfg:
        matched=re.fullmatch(cfg['urlPattern'],value.strip())
        if matched: value=matched.group(1)
    if not isinstance(value,str) or len(value)>512 or not re.fullmatch(cfg.get('pattern',r'[A-Za-z0-9_-]+'),value.strip()):
        raise ValueError('无效商品 ID')
    return value.strip()


def cache_key(provider, value, registry=None):
    registry=registry or preset_registry(); cfg=registry.get(provider)['identity']
    ref=product_ref(provider,value,registry)
    if cfg.get('managedCache'): raise ValueError('此来源使用独立缓存范围')
    if 'cacheHandler' in cfg: ref=resolve_handler(cfg['cacheHandler'])(ref)
    return provider,ref,cfg.get('cacheScope',''),cfg.get('cacheLocale','')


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
