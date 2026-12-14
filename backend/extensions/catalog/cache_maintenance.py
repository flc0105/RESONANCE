"""Manage unassociated catalog snapshots by stored product identity, without fetching online."""
import hashlib
import json
import re
from itertools import groupby
from datetime import datetime

from backend.extensions import cache_repository as repo
from backend.library.sources import release_identities
from backend.media.audio_info import row_tag_fields
from ..qobuz_provider.catalog_cache import CatalogCache, pending_products
from .identifiers import cache_identity, links_from_identifiers, product_ref
from .mapping import decode, album_root
from .product_facts import text


ERRORS = (ValueError, TypeError, KeyError, AttributeError, IndexError, OSError, OverflowError)


def saved_references(c, registry):
    """Include all saved album records, even if no available tracks remain."""
    protected, uncertain = set(), set()
    for row in repo.association_rows(c):
        identifiers = json.loads(row[0])
        if not isinstance(identifiers, dict):
            raise ValueError('专辑关联无法核验')
        links = links_from_identifiers(identifiers, registry)
        for provider in identifiers:
            if provider not in links:
                uncertain.add(provider)
                continue
            try:
                protected.add(cache_identity(provider, links[provider], registry))
            except ERRORS:
                uncertain.add(provider)
    return protected, uncertain


def native_references(c, registry):
    """All indexed tracks, including unavailable ones, retain native release evidence."""
    protected, catalogs = set(), set()
    product_tags = [(p, cfg['matching']) for p, cfg in registry.configs.items()
                    if cfg['matching'].get('localProductTag')]
    native_links = [(p, cfg['presentation']['nativeLink']) for p, cfg in registry.configs.items()
                    if cfg.get('presentation', {}).get('nativeLink')]
    for row in repo.native_rows(c):
        fields = row_tag_fields(row, canonical=True)
        tags, links = release_identities(fields)
        catalogs.update(tags.get('catalogs', ()))
        for provider, key in native_links:
            if links.get(key):
                protected.add(cache_identity(provider, links[key], registry))
        for provider, spec in product_tags:
            if spec.get('localSources') and text(row['source']).casefold() not in {s.casefold() for s in spec['localSources']}:
                continue
            for value in fields.get(spec['localProductTag'], ()):
                try:
                    protected.add(cache_identity(provider, value, registry))
                except ValueError:
                    # Invalid original tags cannot identify a catalog product.
                    continue
    return protected, catalogs


def facts(metadata, cfg, ref, raw, context):
    """Read the product summary from the same native response contract used for lookup.

    Apple localized album-only responses are valid snapshots. mora keys are
    irreversible URL digests; its native catalog evidence comes from the response.
    """
    provider = cfg['id']
    identity = cfg['identity']
    handler = cfg.get('handlers', {}).get('metadata')
    if identity.get('cacheHandler'):
        if identity['cacheHandler'] != 'mora.cache' or not re.fullmatch(r'[0-9a-f]{32}', ref):
            raise ValueError('商品标识无法核验')
    elif product_ref(provider, ref, metadata.registry) != ref:
        raise ValueError('商品标识无法核验')
    payload = raw.decode('utf-8')
    data = decode(cfg, payload)
    album = album_root(cfg, data)
    catalogs = set()
    if handler == 'apple.metadata':
        from .apple import album_url
        from .identifiers import apple_album_id
        if len(data['data']) != 1 or apple_album_id(album_url(data['data'][0])) != ref:
            raise ValueError('商品标识不一致')
        title, artist = album.get('name'), album.get('artistName')
    elif handler == 'qobuz.metadata':
        from ..qobuz_provider.product import display_title, name
        CatalogCache.validate(ref, raw, json.loads(context))
        title, artist = display_title(album), name(album, 'artist')
    elif handler == 'mora.metadata':
        from .mora import native_catalogs
        if not isinstance(album.get('trackList'), list):
            raise ValueError('商品曲目无法核验')
        catalogs = native_catalogs(album)
        for track in album['trackList']:
            if isinstance(track, dict) and track.get('distPartNo'):
                catalogs.add(str(track['distPartNo']))
        title, artist = album.get('title'), album.get('artistName')
    elif handler == 'ototoy.metadata':
        from .ototoy import candidate
        result = candidate(metadata, cfg, ref, {}, raw=payload)
        title, artist = result.get('title'), result.get('artist')
    elif not handler and 'api' in cfg:
        from .metadata import HttpJsonProvider
        result = HttpJsonProvider(cfg).candidate(ref, raw=payload)
        title, artist = result.get('title'), result.get('artist')
    else:
        raise ValueError('来源商品身份无法核验')
    return (title if isinstance(title, str) else '', artist if isinstance(artist, str) else '', catalogs)


def product_signature(rows):
    # Include raw and context digests as well as keys, so a refresh with the
    # same size/date or a newly added locale also invalidates the selection.
    evidence = [[r['scope'], r['locale'], r['retrieved_at'],
                 hashlib.sha256(r['raw']).hexdigest(), hashlib.sha256(r['context'].encode()).hexdigest()] for r in rows]
    return hashlib.sha256(json.dumps(evidence, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def inspect_products(metadata, c, active):
    registry = metadata.registry
    protected, uncertain = saved_references(c, registry)
    native, catalogs = native_references(c, registry)
    protected.update(native | active)
    try:
        protected.update(pending_products(metadata.data_dir))
    except ERRORS:
        uncertain.add('qobuz')
    products, unverified = [], []
    for (provider, ref), group in groupby(repo.snapshots(c), key=lambda row: (row['provider'], row['product_ref'])):
        rows = list(group)
        if (provider, ref) in protected:
            continue
        cfg = registry.configs.get(provider)
        label = cfg.get('label', provider) if cfg else provider
        if not cfg or not cfg.get('enabled', True) or provider in uncertain:
            unverified.append(dict(provider=provider, label=label, ref=ref, reason='来源或关联无法核验'))
            continue
        try:
            details = [facts(metadata, cfg, ref, r['raw'], r['context']) for r in rows]
            if any(evidence & catalogs for _, _, evidence in details):
                continue
            # ISO timestamps are produced by MetadataCache; parse for chronological order.
            latest = max(range(len(rows)), key=lambda i: datetime.fromisoformat(rows[i]['retrieved_at']).timestamp())
            title, artist, _ = details[latest]
            snapshots = [dict(scope=r['scope'], locale=r['locale'], retrievedAt=r['retrieved_at'],
                              bytes=len(r['raw'])+len(r['context'].encode())) for r in rows]
            products.append(dict(provider=provider, label=label, ref=ref, title=title, artist=artist,
                                 retrievedAt=rows[latest]['retrieved_at'], snapshots=snapshots,
                                 bytes=sum(r['bytes'] for r in snapshots), signature=product_signature(rows)))
        except ERRORS:
            unverified.append(dict(provider=provider, label=label, ref=ref, reason='商品缓存无法核验'))
    products.sort(key=lambda r: (r['label'].casefold(), r['title'].casefold(), r['ref']))
    return dict(products=products, unverified=unverified)


def list_products(metadata, database):
    with database.connect() as c:
        c.execute('BEGIN')
        with metadata.cache.protection() as active:
            return inspect_products(metadata, c, active)


def clean_products(metadata, database, params):
    selected = params.get('products')
    if not isinstance(selected, list) or not selected:
        raise ValueError('请选择商品缓存')
    keys = {}
    for item in selected:
        if (not isinstance(item, dict) or set(item) != {'provider', 'ref', 'signature'}
                or any(not isinstance(item[k], str) or not item[k] for k in item)):
            raise ValueError('无效商品缓存选择')
        key = item['provider'], item['ref']
        if key in keys:
            raise ValueError('商品缓存选择重复')
        keys[key] = item['signature']
    with database.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        with metadata.cache.protection() as active:
            current = {(r['provider'], r['ref']): r for r in inspect_products(metadata, c, active)['products']}
            if any(k not in current or current[k]['signature'] != sig for k, sig in keys.items()):
                raise ValueError('商品缓存或关联已变化，请刷新后重试')
            count = sum(repo.delete_product(c, *k) for k in keys)
            size = sum(current[k]['bytes'] for k in keys)
            c.commit()  # Keep new cache users outside the verification/commit window.
    return dict(products=len(keys), snapshots=count, bytes=size)
