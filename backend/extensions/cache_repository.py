"""Provider snapshot persistence on a caller-owned connection."""
from backend.metadata.read import all_identifiers

def put(c, provider, ref, scope, locale, raw, context, stamp, *, replace):
    sql = 'INSERT INTO metadata_cache(provider,product_ref,scope,locale,raw,context,retrieved_at) VALUES(?,?,?,?,?,?,?) ON CONFLICT(provider,product_ref,scope,locale) '
    sql += 'DO UPDATE SET raw=excluded.raw,context=excluded.context,retrieved_at=excluded.retrieved_at' if replace else 'DO NOTHING'
    c.execute(sql, (provider, ref, scope, locale, raw, context, stamp))


def load(c, provider, ref, scope, locale, limit):
    return c.execute('SELECT raw,context FROM metadata_cache WHERE provider=? AND product_ref=? AND scope=? AND locale=? AND length(raw)<=?', (provider, ref, scope, locale, limit)).fetchone()

def scopes(c, provider, ref, locale):
    return c.execute('SELECT scope FROM metadata_cache WHERE provider=? AND product_ref=? AND locale=?', (provider,ref,locale))


def snapshots(c):
    return c.execute('SELECT provider,product_ref,scope,locale,raw,context,retrieved_at FROM metadata_cache ORDER BY provider,product_ref,scope,locale')


def product_snapshots(c, provider, ref):
    return c.execute('SELECT raw,context FROM metadata_cache WHERE provider=? AND product_ref=? ORDER BY retrieved_at DESC,scope,locale', (provider, ref))


def delete_product(c, provider, ref):
    return c.execute('DELETE FROM metadata_cache WHERE provider=? AND product_ref=?', (provider, ref)).rowcount


def association_rows(c):
    return all_identifiers(c)


def native_rows(c):
    return c.execute('SELECT tags,source FROM tracks')
