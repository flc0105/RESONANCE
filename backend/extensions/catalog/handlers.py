"""Named Python capabilities. Manifests reference registered methods, never imports or eval."""
import json
from functools import partial
from importlib import import_module
from importlib.util import find_spec
from urllib.parse import urlsplit
from .results import CatalogError
from ...sources import qobuz_album_id, qobuz_tag_id, mora_local_track_id, mora_track_identity

_HANDLERS = {}
_ADAPTERS = {}

def register_adapter(name, factory, *, modules=()):
    if name in _ADAPTERS or not callable(factory):
        raise ValueError('无效或重复 Adapter: '+name)
    _ADAPTERS[name] = partial(_invoke, factory, tuple(modules))

def create_adapter(name, data_dir):
    return _invoke(_ADAPTERS[name], (), data_dir)



def _invoke(method, modules, /, *args, **kwargs):
    # Optional provider imports fail within the requesting capability, not the registry.
    for module in modules:
        try:
            import_module(module)
        except Exception as exc:
            # Import-time errors are implementation failures, not invalid product/cache data.
            raise CatalogError('config_invalid', f'{module}: {exc}') from exc
    try:
        return method(*args, **kwargs)
    except (ImportError, SyntaxError) as exc:
        raise CatalogError('config_invalid', str(exc)) from exc


def register_handler(name, method, *, modules=()):
    if name in _HANDLERS or not callable(method):
        raise ValueError('无效或重复 Handler: '+name)
    modules = tuple(modules)
    handler = partial(_invoke, method, modules)
    handler.required_modules = modules
    _HANDLERS[name] = handler


def missing_modules(names):
    """Check declared implementation presence without importing online modules."""
    modules = {module for name in names for module in getattr(resolve_handler(name), 'required_modules', ())}
    missing = []
    for module in sorted(modules):
        try:
            present = find_spec(module) is not None
        except Exception:
            # A failing optional parent package cannot abort the other manifests.
            present = False
        if not present:
            missing.append(module)
    return missing


def resolve_handler(name):
    if name not in _HANDLERS:
        raise ValueError('未注册 Handler: '+str(name))
    return _HANDLERS[name]


def _mora_id(value):
    from .mora import canonical_product_url
    return canonical_product_url(value)


def _mora_cache(ref):
    from ...library import ident
    return ident(urlsplit(ref).path.rstrip('/'))


def _apple_id(value):
    from .apple import album_id
    return album_id(value)


def _qobuz_id(value):
    return qobuz_album_id(value)


def _mora_decode(raw):
    from .mora import parse_metadata
    return parse_metadata(raw)


def _release_type(title, compilation):
    from .apple import AppleMetadata
    return AppleMetadata.release_type({'name': title, 'isCompilation': compilation})


def _qobuz_title(row):
    from ..qobuz_provider.product import display_title
    return display_title(row)


def _qobuz_position(row):
    from ..qobuz_provider.product import track_pos
    return track_pos(row)


def _mora_local(unique, tags, row, catalogs):
    return mora_local_track_id(tags)


def _mora_remote(row):
    return mora_track_identity(row.get('materialNo'))


def _qobuz_local(unique, tags, row, catalogs):
    return unique('trackid') if qobuz_tag_id(tags) in catalogs else ''


def _mora_search(service, cfg, keyword, *, local=None):
    from . import mora
    return mora.search(keyword, local=local)


def _mora_metadata(service, cfg, url, local, **kwargs):
    from . import mora
    return mora.candidate(url, local, **kwargs)


def _apple_call(method,*args,**kwargs):
    from ..apple_catalog import AppleTransportError
    try: return method(*args,**kwargs)
    except AppleTransportError as exc:
        message={'timeout':'Apple Music 请求超时','network_error':'Apple Music 连接失败','auth_required':'无法取得 Apple Music 授权'}.get(exc.code,str(exc))
        raise CatalogError(exc.code,message) from exc


def _apple_search(service, cfg, keyword, *, local=None):
    return _apple_call(service.adapter('apple').search,keyword,local=local,cfg=cfg,cache=service.cache)


def _apple_metadata(service, cfg, url, local, **kwargs):
    from .apple import match_title
    from .release_match import product_match
    result = _apple_call(service.adapter('apple').candidate,url,**kwargs)
    if match := product_match(cfg, result, local, title_key=match_title):
        result['match'] = match
    return result


def _qobuz_call(method,*args,**kwargs):
    from ..qobuz_provider.client import ProviderError
    try: return method(*args,**kwargs)
    except ProviderError as exc:
        code='auth_required' if exc.status in (401,403) else 'product_not_found' if exc.status==404 else 'network_error' if exc.retry or exc.status else 'config_invalid'
        raise CatalogError(code,str(exc)) from exc


def _qobuz_search(service, cfg, keyword, *, local=None):
    adapter = service.adapter('qobuz')
    if adapter is None:
        raise CatalogError('auth_required','请完成连接设置')
    return _qobuz_call(adapter.search,keyword,local=local,cfg=cfg)


def _qobuz_metadata(service, cfg, url, local, **kwargs):
    adapter = service.adapter('qobuz')
    if adapter is None:
        raise CatalogError('auth_required','请完成连接设置')
    from .qobuz import audio_spec
    from .release_match import product_match
    result = _qobuz_call(adapter.candidate,url,**kwargs)
    if match := product_match(cfg, result, local, audio_spec=audio_spec):
        result['match'] = match
    return result


def _apple_album_en(service, url, refresh, cache_only):
    return _apple_call(service.adapter('apple').localized_resource,url,service.cache,refresh,cache_only=cache_only,tracks=False)


def _apple_tracks_en(service, url, refresh, cache_only):
    return _apple_call(service.adapter('apple').localized_resource,url,service.cache,refresh,cache_only=cache_only,tracks=True)


def _apple_adapter(data_dir):
    from .apple import AppleMetadata
    return AppleMetadata()


def _qobuz_adapter(data_dir):
    from .qobuz import QobuzMetadata
    return QobuzMetadata(data_dir) if data_dir is not None else None


def _ototoy_search(service, cfg, keyword, *, local=None):
    from .ototoy import search
    return search(service, cfg, keyword, local=local)


def _ototoy_metadata(service, cfg, url, local, **kwargs):
    from .ototoy import candidate
    return candidate(service, cfg, url, local, **kwargs)


def _ototoy_description(album):
    from .ototoy import description
    return description(album)


# Optional implementation dependencies belong to the registered capability.
# Pure local identity helpers deliberately have no online dependency.
_catalog = __package__
_extensions = _catalog.rsplit('.', 1)[0]
_apple_modules = (_catalog+'.apple', _extensions+'.apple_catalog')
_mora_modules = (_catalog+'.mora',)
_qobuz_product = (_extensions+'.qobuz_provider.product',)
_qobuz_modules = (_catalog+'.qobuz', *(_extensions+'.qobuz_provider.'+name for name in ('client','settings','catalog_cache','product')))
_ototoy_modules = (_catalog+'.ototoy',)
register_adapter('apple', _apple_adapter, modules=_apple_modules)
register_adapter('qobuz', _qobuz_adapter, modules=_qobuz_modules)
for _name, (_method, _modules) in {
    'apple.id': (_apple_id, _apple_modules), 'mora.id': (_mora_id, _mora_modules), 'qobuz.id': (_qobuz_id, ()),
    'mora.cache': (_mora_cache, ()), 'json.decode': (json.loads, ()), 'mora.decode': (_mora_decode, _mora_modules),
    'release_type_from_title': (_release_type, _apple_modules), 'qobuz.title': (_qobuz_title, _qobuz_product), 'qobuz.position': (_qobuz_position, _qobuz_product),
    'mora.local_track': (_mora_local, ()), 'mora.remote_track': (_mora_remote, ()), 'qobuz.local_track': (_qobuz_local, ()),
    'mora.search': (_mora_search, _mora_modules), 'mora.metadata': (_mora_metadata, _mora_modules),
    'apple.search': (_apple_search, _apple_modules), 'apple.metadata': (_apple_metadata, _apple_modules),
    'qobuz.search': (_qobuz_search, _qobuz_modules), 'qobuz.metadata': (_qobuz_metadata, _qobuz_modules),
    'apple.album_en': (_apple_album_en, _apple_modules), 'apple.tracks_en': (_apple_tracks_en, _apple_modules),
    'ototoy.search': (_ototoy_search, _ototoy_modules), 'ototoy.metadata': (_ototoy_metadata, _ototoy_modules), 'ototoy.description': (_ototoy_description, _ototoy_modules),
}.items():
    register_handler(_name, _method, modules=_modules)
