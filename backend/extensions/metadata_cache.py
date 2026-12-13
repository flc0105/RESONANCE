"""Shared SQLite catalog snapshots. Task evidence remains separate files."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


def read_raw(path, limit):
    """Bounded read of immutable task evidence."""
    with path.open('rb') as handle:
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('元数据超过大小限制')
    return raw


METADATA_SCHEMA = """
CREATE TABLE IF NOT EXISTS metadata_cache(
    provider TEXT NOT NULL, product_ref TEXT NOT NULL, scope TEXT NOT NULL,
    locale TEXT NOT NULL, raw BLOB NOT NULL, context TEXT NOT NULL,
    retrieved_at TEXT NOT NULL, PRIMARY KEY(provider,product_ref,scope,locale)
);
"""

class MetadataCache:
    def __init__(self, data_dir):
        self.path = Path(data_dir).resolve() / 'library.sqlite3'
        if self.path.is_file():
            with self.db():
                pass

    @contextmanager
    def db(self):
        # Keep the same database/timeout policy as SQLiteDatabase.connect. No legacy reads.
        try:
            c = sqlite3.connect(self.path.as_uri()+'?mode=rw', uri=True, timeout=30)
            try:
                with c:
                    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='metadata_cache'").fetchone():
                        c.execute(METADATA_SCHEMA)
                    yield c
            finally:
                c.close()
        except sqlite3.Error as exc:
            # Downloader already handles nonfatal cache write errors as OSError.
            raise OSError('元数据缓存数据库操作失败') from exc

    @staticmethod
    def put(c, provider, ref, scope, locale, raw, context=None, retrieved_at=None, *, replace=True):
        if isinstance(raw, str):
            raw = raw.encode('utf-8')
        stamp = retrieved_at or datetime.now(timezone.utc).isoformat()
        sql = 'INSERT INTO metadata_cache(provider,product_ref,scope,locale,raw,context,retrieved_at) VALUES(?,?,?,?,?,?,?) ON CONFLICT(provider,product_ref,scope,locale) '
        sql += 'DO UPDATE SET raw=excluded.raw,context=excluded.context,retrieved_at=excluded.retrieved_at' if replace else 'DO NOTHING'
        c.execute(sql, (provider, ref, scope, locale, raw, json.dumps(context or {}, ensure_ascii=False), stamp))

    def save(self, provider, ref, scope, locale, raw, context=None):
        with self.db() as c:
            self.put(c, provider, ref, scope, locale, raw, context, (context or {}).get('retrieved_at_utc'))

    def load(self, provider, ref, scope='', locale='', limit=16*1024*1024):
        with self.db() as c:
            row = c.execute('SELECT raw,context FROM metadata_cache WHERE provider=? AND product_ref=? AND scope=? AND locale=? AND length(raw)<=?', (provider, ref, scope, locale, limit)).fetchone()
        if row is None:
            raise FileNotFoundError('没有对应的元数据缓存')
        return row[0], json.loads(row[1])

    def scopes(self, provider, ref, locale):
        with self.db() as c:
            return [r[0] for r in c.execute('SELECT scope FROM metadata_cache WHERE provider=? AND product_ref=? AND locale=?', (provider,ref,locale))]
