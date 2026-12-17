"""Manage unassociated catalog snapshots by stored product identity, without fetching online."""
import hashlib
import json
from itertools import groupby
from datetime import datetime

from backend.extensions import cache_repository as repo
from backend.library.sources import release_identities
from backend.media.audio_info import row_tag_fields
from ..qobuz_provider.catalog_cache import pending_products
from .identifiers import cache_identity, links_from_identifiers
from .product_facts import text, cached_product_facts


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


def product_signature(rows, reason):
    # Include raw and context digests as well as keys, so a refresh with the
    # same size/date or a newly added locale also invalidates the selection.
    evidence = [[r['scope'], r['locale'], r['retrieved_at'],
                 hashlib.sha256(r['raw']).hexdigest(), hashlib.sha256(r['context'].encode()).hexdigest()] for r in rows]
    return hashlib.sha256(json.dumps([reason, evidence], ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def inspect_products(metadata, library_c, cache_c, active):
    registry = metadata.registry
    protected, uncertain = saved_references(library_c, registry)
    native, catalogs = native_references(library_c, registry)
    protected.update(native | active)
    try:
        protected.update(pending_products(metadata.data_dir))
    except ERRORS:
        uncertain.add('qobuz')
    products, unverified = [], []
    for (provider, ref), group in groupby(repo.snapshots(cache_c), key=lambda row: (row['provider'], row['product_ref'])):
        rows = list(group)
        if (provider, ref) in protected:
            continue
        cfg = registry.configs.get(provider)
        label = cfg.get('label', provider) if cfg else provider
        # A real saved reference or pending task whose identity cannot be read
        # is different from a missing provider or unreadable cache payload.
        if provider in uncertain:
            unverified.append(dict(provider=provider, label=label, ref=ref, reason='已有专辑关联或下载任务无法核验'))
            continue
        reason = '' if cfg else '来源配置不存在'
        details = {}
        if cfg:
            for i, r in enumerate(rows):
                try:
                    details[i] = cached_product_facts(metadata, cfg, ref, r['raw'], r['context'])
                except ERRORS:
                    reason = '缓存内容无法读取'
            # One damaged snapshot must not hide native evidence in a valid one.
            if any(evidence & catalogs for _, _, evidence in details.values()):
                continue
        def stamp(i):
            try:
                return datetime.fromisoformat(rows[i]['retrieved_at']).timestamp()
            except ERRORS:
                return float('-inf')
        latest = max(range(len(rows)), key=stamp)
        title, artist, _ = details[max(details, key=stamp)] if details else ('', '', set())
        products.append(dict(provider=provider, label=label, ref=ref, title=title, artist=artist,
                             reason=reason, retrievedAt=rows[latest]['retrieved_at'], snapshotCount=len(rows),
                             bytes=sum(len(r['raw'])+len(r['context'].encode()) for r in rows),
                             signature=product_signature(rows, reason)))
    products.sort(key=lambda r: (r['label'].casefold(), r['title'].casefold(), r['ref']))
    return dict(products=products, unverified=unverified)


def list_products(metadata, database):
    with database.connect() as c:
        c.execute('BEGIN')
        with metadata.cache.protection() as active, metadata.cache.db() as cache_c:
            cache_c.execute('BEGIN')
            return inspect_products(metadata, c, cache_c, active)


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
        # Keep the library write reservation through the cache commit: no new
        # saved association or native tag can appear between recheck and deletion.
        with metadata.cache.protection() as active, metadata.cache.db() as cache_c:
            cache_c.execute('BEGIN IMMEDIATE')
            current = {(r['provider'], r['ref']): r for r in inspect_products(metadata, c, cache_c, active)['products']}
            if any(k not in current or current[k]['signature'] != sig for k, sig in keys.items()):
                raise ValueError('商品缓存或关联已变化，请刷新后重试')
            count = sum(repo.delete_product(cache_c, *k) for k in keys)
            size = sum(current[k]['bytes'] for k in keys)
            cache_c.commit()  # Keep new cache users outside the verification/commit window.
    return dict(products=len(keys), snapshots=count, bytes=size)
