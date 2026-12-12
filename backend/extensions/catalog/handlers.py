"""Named Python capabilities. Manifests reference registered methods, never imports or eval."""
import json
from functools import partial
from urllib.parse import urlsplit
from .results import CatalogError
from ...sources import qobuz_album_id, qobuz_tag_id, mora_local_track_id, mora_track_identity

_HANDLERS = {}
_ADAPTERS = {}

def register_adapter(name, factory):
    if name in _ADAPTERS or not callable(factory):
        raise ValueError('无效或重复 Adapter: '+name)
    _ADAPTERS[name] = factory

def create_adapter(name, data_dir):
    return _invoke(_ADAPTERS[name], data_dir)



def _invoke(method, /, *args, **kwargs):
    # Optional provider imports fail within the requesting capability, not the registry.
    try:
        return method(*args, **kwargs)
    except ImportError as exc:
        raise CatalogError('config_invalid', str(exc)) from exc


def register_handler(name, method):
    if name in _HANDLERS or not callable(method):
        raise ValueError('无效或重复 Handler: '+name)
    _HANDLERS[name] = partial(_invoke, method)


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
    from .track_credits import product_match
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
    from .track_credits import product_match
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


register_adapter('apple', _apple_adapter)
register_adapter('qobuz', _qobuz_adapter)

for _name, _method in {
    'apple.id': _apple_id, 'mora.id': _mora_id, 'qobuz.id': _qobuz_id,
    'mora.cache': _mora_cache, 'json.decode': json.loads, 'mora.decode': _mora_decode,
    'release_type_from_title': _release_type, 'qobuz.title': _qobuz_title, 'qobuz.position': _qobuz_position,
    'mora.local_track': _mora_local, 'mora.remote_track': _mora_remote, 'qobuz.local_track': _qobuz_local,
    'mora.search': _mora_search, 'mora.metadata': _mora_metadata,
    'apple.search': _apple_search, 'apple.metadata': _apple_metadata,
    'qobuz.search': _qobuz_search, 'qobuz.metadata': _qobuz_metadata,
    'apple.album_en': _apple_album_en, 'apple.tracks_en': _apple_tracks_en,
    'ototoy.search': _ototoy_search, 'ototoy.metadata': _ototoy_metadata, 'ototoy.description': _ototoy_description,
}.items():
    register_handler(_name, _method)
