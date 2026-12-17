"""Shared SQLite catalog snapshots. Task evidence remains separate files."""
import json
import sqlite3
from contextlib import contextmanager
from collections import Counter
from threading import RLock
from datetime import datetime, timezone
from pathlib import Path
from backend.extensions import cache_repository as repo
from backend.extensions.cache_schema import initialize, enable_wal


_ACTIVITY_LOCK = RLock()
_ACTIVE = Counter()

def read_raw(path, limit):
    """Bounded read of immutable task evidence."""
    with path.open('rb') as handle:
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('元数据超过大小限制')
    return raw


class MetadataCache:
    def __init__(self, data_dir):
        self.path = Path(data_dir).resolve() / 'metadata_cache.sqlite3'
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as c:
            enable_wal(c)

    @contextmanager
    def using(self, provider, ref):
        key = (self.path, provider, ref)
        with _ACTIVITY_LOCK:
            _ACTIVE[key] += 1
        try:
            yield
        finally:
            with _ACTIVITY_LOCK:
                _ACTIVE[key] -= 1
                if not _ACTIVE[key]: del _ACTIVE[key]

    @contextmanager
    def protection(self):
        """Keep admission of new cache users outside a cleanup commit."""
        with _ACTIVITY_LOCK:
            yield {(p, r) for (path, p, r) in _ACTIVE if path == self.path}

    @contextmanager
    def db(self):
        # The cache owns its connection and transaction, independent of the library.
        try:
            c = sqlite3.connect(self.path.as_uri()+'?mode=rwc', uri=True, timeout=30)
            c.row_factory = sqlite3.Row
            try:
                with c:
                    initialize(c)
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
        repo.put(c, provider, ref, scope, locale, raw, json.dumps(context or {}, ensure_ascii=False), stamp, replace=replace)

    def save(self, provider, ref, scope, locale, raw, context=None):
        with self.db() as c:
            self.put(c, provider, ref, scope, locale, raw, context, (context or {}).get('retrieved_at_utc'))

    def load(self, provider, ref, scope='', locale='', limit=16*1024*1024):
        with self.db() as c:
            row = repo.load(c, provider, ref, scope, locale, limit)
        if row is None:
            raise FileNotFoundError('没有对应的元数据缓存')
        return row[0], json.loads(row[1])

    def scopes(self, provider, ref, locale):
        with self.db() as c:
            return [r[0] for r in repo.scopes(c, provider, ref, locale)]
