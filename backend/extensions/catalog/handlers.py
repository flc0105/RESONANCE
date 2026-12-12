"""Named Python capabilities. Manifests reference registered methods, never imports or eval."""
import json
from functools import partial, update_wrapper
from importlib import import_module
from urllib.parse import urlsplit
from .results import CatalogError
from .identifiers import apple_album_id, mora_product_ref
from .meta_fields import release_type_from_title
from ...sources import qobuz_tag_id, mora_local_track_id, mora_track_identity

_HANDLERS = {}
_ADAPTERS = {}

def _invoke(method, /, *args, **kwargs):
    try:
        return method(*args, **kwargs)
    except (ImportError, SyntaxError) as exc:
        raise CatalogError('config_invalid', str(exc)) from exc


def _call_implementation(module, name, /, *args, **kwargs):
    # Import and resolve only the entry point being called; its own imports
    # determine dependencies. Keep import-time errors separate from execution.
    try:
        method = getattr(import_module(module, __package__), name)
    except Exception as exc:
        raise CatalogError('config_invalid', f'{module}: {exc}') from exc
    return method(*args, **kwargs)


def register_adapter(name, factory):
    if name in _ADAPTERS or not callable(factory):
        raise ValueError('无效或重复 Adapter: '+name)
    _ADAPTERS[name] = factory


def create_adapter(name, data_dir):
    return _invoke(_ADAPTERS[name], data_dir)


def register_handler(name, method):
    if name in _HANDLERS or not callable(method):
        raise ValueError('无效或重复 Handler: '+name)
    _HANDLERS[name] = update_wrapper(partial(_invoke, method), method)


def resolve_handler(name):
    if name not in _HANDLERS:
        raise ValueError('未注册 Handler: '+str(name))
    return _HANDLERS[name]


def _mora_cache(ref):
    from ...library import ident
    return ident(urlsplit(ref).path.rstrip('/'))


def _mora_local(unique, tags, row, catalogs):
    return mora_local_track_id(tags)


def _mora_remote(row):
    return mora_track_identity(row.get('materialNo'))


def _qobuz_local(unique, tags, row, catalogs):
    return unique('trackid') if qobuz_tag_id(tags) in catalogs else ''


# Composition only: map manifest capability names to real implementation entry points.
register_adapter('apple', partial(_call_implementation, '.apple', 'create_adapter'))
register_adapter('qobuz', partial(_call_implementation, '.qobuz', 'create_adapter'))
for _name, _method in {
    'apple.id': apple_album_id, 'mora.id': mora_product_ref,
    'mora.cache': _mora_cache, 'json.decode': json.loads,
    'release_type_from_title': release_type_from_title,
    'mora.local_track': _mora_local, 'mora.remote_track': _mora_remote, 'qobuz.local_track': _qobuz_local,
}.items():
    register_handler(_name, _method)

for _name, (_module, _entry) in {
    'mora.decode': ('.mora', 'parse_metadata'),
    'qobuz.id': ('..qobuz_provider.product', 'qobuz_album_id'),
    'qobuz.title': ('..qobuz_provider.product', 'display_title'),
    'qobuz.position': ('..qobuz_provider.product', 'track_pos'),
    'mora.search': ('.mora', 'catalog_search'), 'mora.metadata': ('.mora', 'catalog_candidate'),
    'apple.search': ('.apple', 'catalog_search'), 'apple.metadata': ('.apple', 'catalog_candidate'),
    'qobuz.search': ('.qobuz', 'catalog_search'), 'qobuz.metadata': ('.qobuz', 'catalog_candidate'),
    'apple.album_en': ('.apple', 'album_en'), 'apple.tracks_en': ('.apple', 'tracks_en'),
    'ototoy.search': ('.ototoy', 'search'), 'ototoy.metadata': ('.ototoy', 'candidate'), 'ototoy.description': ('.ototoy', 'description'),
}.items():
    register_handler(_name, partial(_call_implementation, _module, _entry))
