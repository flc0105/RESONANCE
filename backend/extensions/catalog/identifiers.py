"""Canonical product references and cache identities from provider manifests."""
import re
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
