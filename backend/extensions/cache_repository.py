"""Provider snapshot persistence on a caller-owned connection."""

def put(c, provider, ref, scope, locale, raw, context, stamp, *, replace):
    sql = 'INSERT INTO metadata_cache(provider,product_ref,scope,locale,raw,context,retrieved_at) VALUES(?,?,?,?,?,?,?) ON CONFLICT(provider,product_ref,scope,locale) '
    sql += 'DO UPDATE SET raw=excluded.raw,context=excluded.context,retrieved_at=excluded.retrieved_at' if replace else 'DO NOTHING'
    c.execute(sql, (provider, ref, scope, locale, raw, context, stamp))


def load(c, provider, ref, scope, locale, limit):
    return c.execute('SELECT raw,context FROM metadata_cache WHERE provider=? AND product_ref=? AND scope=? AND locale=? AND length(raw)<=?', (provider, ref, scope, locale, limit)).fetchone()

def scopes(c, provider, ref, locale):
    return c.execute('SELECT scope FROM metadata_cache WHERE provider=? AND product_ref=? AND locale=?', (provider,ref,locale))
