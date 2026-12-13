"""Canonical library schema for file identities and their collection dates."""

from backend.collections.playlists.schema import PLAYLIST_SCHEMA
from backend.library.tracks.schema import NOW_MS, TRACK_SCHEMA, TRACK_INDEXES
from backend.library.albums.schema import ALBUM_SCHEMA, ALBUM_TRIGGERS

# UTC Unix milliseconds; filesystem mtime remains nanoseconds for change detection.
LIBRARY_SCHEMA = f'''
CREATE TABLE IF NOT EXISTS library(id INTEGER PRIMARY KEY CHECK(id=1), created_at INTEGER);
INSERT INTO library(id,created_at) VALUES(1,{NOW_MS}) ON CONFLICT(id) DO NOTHING;
'''
METADATA_SCHEMA = f'''
CREATE TABLE IF NOT EXISTS track_meta(track_id TEXT PRIMARY KEY NOT NULL, meta TEXT NOT NULL, sources TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS album_meta(album_id TEXT PRIMARY KEY NOT NULL, meta TEXT NOT NULL, sources TEXT NOT NULL, identifiers TEXT NOT NULL DEFAULT '{{}}' CHECK(json_valid(identifiers) AND json_type(identifiers)='object'));
'''


def initialize(database):
    """Create the shared library tables and triggers in their original transaction."""
    with database.connect() as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript("BEGIN;\n" + TRACK_SCHEMA + TRACK_INDEXES + LIBRARY_SCHEMA + ALBUM_SCHEMA + METADATA_SCHEMA + ALBUM_TRIGGERS + '''
            CREATE TABLE IF NOT EXISTS lyric_offsets(track_id TEXT PRIMARY KEY, offset_ms INTEGER NOT NULL);
            ''' + PLAYLIST_SCHEMA + '''
            COMMIT;
            ''')
