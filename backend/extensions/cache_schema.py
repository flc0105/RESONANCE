METADATA_SCHEMA = """
CREATE TABLE IF NOT EXISTS metadata_cache(
    provider TEXT NOT NULL, product_ref TEXT NOT NULL, scope TEXT NOT NULL,
    locale TEXT NOT NULL, raw BLOB NOT NULL, context TEXT NOT NULL,
    retrieved_at TEXT NOT NULL, PRIMARY KEY(provider,product_ref,scope,locale)
);
"""

def initialize(c):
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='metadata_cache'").fetchone():
        c.execute(METADATA_SCHEMA)


def enable_wal(c):
    c.execute('PRAGMA journal_mode=WAL')
