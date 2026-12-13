"""Canonical library schema for file identities and their collection dates."""

from backend.collections.playlists.schema import PLAYLIST_SCHEMA
from backend.metadata.schema import METADATA_SCHEMA
from backend.media.lyric_schema import LYRIC_SCHEMA
from backend.library.tracks.schema import NOW_MS, TRACK_SCHEMA, TRACK_INDEXES
from backend.library.albums.schema import ALBUM_SCHEMA, ALBUM_TRIGGERS

# UTC Unix milliseconds; filesystem mtime remains nanoseconds for change detection.
LIBRARY_SCHEMA = f'''
CREATE TABLE IF NOT EXISTS library(id INTEGER PRIMARY KEY CHECK(id=1), created_at INTEGER);
INSERT INTO library(id,created_at) VALUES(1,{NOW_MS}) ON CONFLICT(id) DO NOTHING;
'''


def initialize(database):
    """Create the shared library tables and triggers in their original transaction."""
    with database.connect() as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript("BEGIN;\n" + TRACK_SCHEMA + TRACK_INDEXES + LIBRARY_SCHEMA + ALBUM_SCHEMA + METADATA_SCHEMA + ALBUM_TRIGGERS + LYRIC_SCHEMA + PLAYLIST_SCHEMA + '''
            COMMIT;
            ''')
