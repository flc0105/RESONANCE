"""Named Python capabilities. Manifests reference registered methods, never imports or eval."""
import json
from functools import partial, update_wrapper
from importlib import import_module
from urllib.parse import urlsplit
from .results import CatalogError
from .identifiers import apple_album_id, mora_product_ref
from .meta_fields import release_type_from_title
from backend.library.sources import qobuz_tag_id, mora_local_track_id, mora_track_identity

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


def register_handler(name, method, *, track_filter=None, settings=None, original_product=None, protected_names=False):
    if name in _HANDLERS or not callable(method):
        raise ValueError('无效或重复 Handler: '+name)
    handler = update_wrapper(partial(_invoke, method), method)
    handler.track_filter = track_filter
    handler.settings = settings
    handler.original_product = original_product
    handler.protected_names = protected_names
    _HANDLERS[name] = handler


def resolve_handler(name):
    if name not in _HANDLERS:
        raise ValueError('未注册 Handler: '+str(name))
    return _HANDLERS[name]


def metadata_capability(cfg, name):
    handler = cfg.get('handlers', {}).get('metadata')
    return getattr(resolve_handler(handler), name, None) if handler else None


def _mora_cache(ref):
    from backend.core.identity import ident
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
    'mora_lyrics.metadata': ('.mora_lyrics', 'metadata'),
    'mora_lyrics.lyrics': ('.mora_lyrics', 'lyrics_resource'),
    'qobuz.id': ('..qobuz_provider.product', 'qobuz_album_id'),
    'qobuz.title': ('..qobuz_provider.product', 'display_title'),
    'qobuz.position': ('..qobuz_provider.product', 'track_pos'),
    'mora.search': ('.mora', 'catalog_search'),
    'apple.search': ('.apple', 'catalog_search'),
    'qobuz.search': ('.qobuz', 'catalog_search'),
    'apple.album_en': ('.apple', 'album_en'), 'apple.tracks_en': ('.apple', 'tracks_en'),
    'apple.credits_value': ('.apple_credits', 'value'),
    'qobuz.credits_value': ('.qobuz_credits', 'value'),
    'ototoy.search': ('.ototoy', 'search'), 'ototoy.metadata': ('.ototoy', 'candidate'), 'ototoy.description': ('.ototoy', 'description'),
    'mora_lyrics.search': ('.mora_lyrics', 'search'),
}.items():
    register_handler(_name, partial(_call_implementation, _module, _entry))

register_handler('mora.credits_value', partial(_call_implementation, '.mora', 'credits_value'),
                 protected_names=True)

register_handler('apple.metadata', partial(_call_implementation, '.apple', 'catalog_candidate'),
                 track_filter=partial(_call_implementation, '.apple', 'song_rows'))
register_handler('mora.metadata', partial(_call_implementation, '.mora', 'catalog_candidate'),
                 original_product=partial(_call_implementation, '.mora', 'original_product_differences'))
register_handler('qobuz.metadata', partial(_call_implementation, '.qobuz', 'catalog_candidate'),
                 settings=('qobuz', partial(_call_implementation, '.qobuz', 'catalog_settings')),
                 original_product=partial(_call_implementation, '.qobuz', 'original_product_differences'))
