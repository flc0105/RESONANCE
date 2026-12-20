"""Canonical library schema for file identities and their collection dates."""

import re
import sqlite3
from contextlib import closing

from backend.collections.playlists.schema import PLAYLIST_SCHEMA
from backend.metadata.schema import METADATA_SCHEMA
from backend.media.lyric_schema import LYRIC_SCHEMA
from backend.library.tracks.schema import NOW_MS, TRACK_SCHEMA, TRACK_INDEXES

MIGRATION_PENDING = '.library-migration-pending.json'

# UTC Unix milliseconds; filesystem mtime remains nanoseconds for change detection.
LIBRARY_SCHEMA = f'''
CREATE TABLE IF NOT EXISTS library(id TEXT PRIMARY KEY NOT NULL, name TEXT NOT NULL, path TEXT NOT NULL UNIQUE, enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)), position INTEGER NOT NULL, created_at INTEGER NOT NULL DEFAULT {NOW_MS});
'''


def validate_schema(c):
    """Reject partial or obsolete schemas before creating any objects."""
    objects = {r[0] for r in c.execute('SELECT name FROM sqlite_master')}
    if objects & {'albums', 'album_track_insert', 'album_track_update', 'album_track_delete', 'library_meta', 'accessible_tracks', 'disabled_library_roots', 'metadata_cache'}:
        raise sqlite3.OperationalError('Obsolete library schema; run the one-time migration')
    if not objects & {'library', 'tracks'}:
        return
    with closing(sqlite3.connect(':memory:')) as canonical:
        canonical.executescript(LIBRARY_SCHEMA + TRACK_SCHEMA + TRACK_INDEXES)
        for table in ('library', 'tracks'):
            pragma = f'PRAGMA table_info({table})'
            if ([tuple(r) for r in c.execute(pragma)] != canonical.execute(pragma).fetchall()
                    or _table_sql(c, table) != _table_sql(canonical, table)
                    or _indexes(c, table) != _indexes(canonical, table)):
                raise sqlite3.OperationalError(f'Invalid {table} schema; run the one-time migration')



def _table_sql(c, table):
    row = c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    if row is None:
        return None
    # SQLite quotes a renamed column in the stored CREATE TABLE statement.
    sql = re.sub(r'"([A-Za-z_][A-Za-z0-9_]*)"', r'\1', row[0])
    return re.sub(r'\s+', '', sql).casefold()


def _indexes(c, table):
    indexes = {}
    for _, name, unique, origin, partial in c.execute(f'PRAGMA index_list({table})'):
        # index_xinfo includes order, collation, expressions and covering columns.
        indexes[name] = (unique, origin, partial, [tuple(r) for r in c.execute('SELECT * FROM pragma_index_xinfo(?)', (name,))])
    return indexes

def initialize(database):
    """Create the shared library tables and triggers in their original transaction."""
    with database.connect() as c:
        validate_schema(c)
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript("BEGIN;\n" + LIBRARY_SCHEMA + TRACK_SCHEMA + TRACK_INDEXES + METADATA_SCHEMA + LYRIC_SCHEMA + PLAYLIST_SCHEMA + '''
            CREATE TABLE IF NOT EXISTS source_album_moves(old_id TEXT NOT NULL, track_id TEXT NOT NULL,
                PRIMARY KEY(old_id,track_id));
            COMMIT;
            ''')
