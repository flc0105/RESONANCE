"""Confirmed local release -> remote catalog identity; independent of saved fields."""
from urllib.parse import urlsplit


def product_ref(provider, value):
    if provider == 'apple':
        from .extensions.organizer.apple import album_id
        return album_id(value)
    if provider == 'qobuz':
        from .extensions.qobuz.client import album_id
        return album_id(value)
    if provider == 'mora':
        from .extensions.organizer.mora import product_url
        path = urlsplit(product_url(value)).path.rstrip('/')
        return 'https://mora.jp' + path + '/'
    raise ValueError('无效元数据来源')


def cache_key(provider, value):
    ref = product_ref(provider, value)
    if provider == 'apple':
        return provider, ref, 'jp', 'ja'
    if provider == 'mora':
        from .library import ident
        # Stable indexed identity; existing opaque cache keys migrate losslessly.
        return provider, ident(urlsplit(ref).path.rstrip('/')), '', ''
    raise ValueError('Qobuz 缓存需要连接范围')


def links_for(c, album_id):
    return dict(c.execute('SELECT provider,product_ref FROM album_metadata_links WHERE album_id=?', (album_id,)))


def save_links(c, album_id, changes):
    if not isinstance(changes, dict) or set(changes) - {'apple','mora','qobuz'}:
        raise ValueError('无效平台商品关联')
    for provider, value in changes.items():
        ref = product_ref(provider, value)
        c.execute('INSERT INTO album_metadata_links(album_id,provider,product_ref) VALUES(?,?,?) ON CONFLICT(album_id,provider) DO UPDATE SET product_ref=excluded.product_ref', (album_id,provider,ref))


def relocate_links(c, old, target):
    original, existing = links_for(c, old), links_for(c, target)
    if any(p in existing and existing[p] != ref for p, ref in original.items()):
        raise ValueError('目标专辑已有不同平台商品关联，请先处理冲突')
    save_links(c, target, original)
    c.execute('DELETE FROM album_metadata_links WHERE album_id=?', (old,))
