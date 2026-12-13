"""Canonical library schema for file identities and their collection dates."""

# UTC Unix milliseconds; filesystem mtime remains nanoseconds for change detection.
NOW_MS = "(CAST(strftime('%s','now') AS INTEGER)*1000+CAST(substr(strftime('%f','now'),4,3) AS INTEGER))"
TRACK_SCHEMA = f'''
CREATE TABLE IF NOT EXISTS tracks(id TEXT PRIMARY KEY, root TEXT NOT NULL, rel TEXT NOT NULL, size INTEGER, mtime INTEGER, title TEXT, artist TEXT, album TEXT, albumartist TEXT, date TEXT, disc INTEGER, track INTEGER, duration REAL, codec TEXT, bits INTEGER, rate INTEGER, channels INTEGER, bitrate INTEGER, cover TEXT, album_id TEXT, source TEXT, search TEXT, tags TEXT, lyrics_artist TEXT, available INTEGER DEFAULT 1, index_stamp TEXT NOT NULL DEFAULT '', added_at INTEGER NOT NULL DEFAULT {NOW_MS});
'''
TRACK_INDEXES = '''
CREATE INDEX IF NOT EXISTS ix_album ON tracks(album_id,disc,track);
CREATE INDEX IF NOT EXISTS ix_root ON tracks(root,rel);
CREATE INDEX IF NOT EXISTS ix_artist ON tracks(artist);
CREATE INDEX IF NOT EXISTS ix_track_identity ON tracks(artist,title,available);
CREATE INDEX IF NOT EXISTS ix_track_added ON tracks(added_at);
CREATE INDEX IF NOT EXISTS ix_album_first_added ON tracks(album_id,added_at);
CREATE INDEX IF NOT EXISTS ix_album_available_added ON tracks(album_id,available,added_at);
'''
LIBRARY_SCHEMA = f'''
CREATE TABLE IF NOT EXISTS library(id INTEGER PRIMARY KEY CHECK(id=1), created_at INTEGER);
INSERT INTO library(id,created_at) VALUES(1,{NOW_MS}) ON CONFLICT(id) DO NOTHING;
CREATE TABLE IF NOT EXISTS albums(id TEXT PRIMARY KEY NOT NULL, first_added_at INTEGER NOT NULL, added_at INTEGER);
CREATE INDEX IF NOT EXISTS ix_albums_added ON albums(added_at DESC,id);
CREATE TABLE IF NOT EXISTS track_meta(track_id TEXT PRIMARY KEY NOT NULL, meta TEXT NOT NULL, sources TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS album_meta(album_id TEXT PRIMARY KEY NOT NULL, meta TEXT NOT NULL, sources TEXT NOT NULL, identifiers TEXT NOT NULL DEFAULT '{{}}' CHECK(json_valid(identifiers) AND json_type(identifiers)='object'));
'''


def _refresh_album(identity):
    # Only affected releases are touched. Both extrema are indexed, including on
    # availability changes; unavailable tracks retain their original dates.
    return f'''
    DELETE FROM albums WHERE id={identity} AND NOT EXISTS(SELECT 1 FROM tracks WHERE album_id={identity});
    INSERT INTO albums(id,first_added_at,added_at)
    SELECT {identity},
        (SELECT min(added_at) FROM tracks WHERE album_id={identity}),
        (SELECT max(added_at) FROM tracks WHERE album_id={identity} AND available=1)
    WHERE {identity} IS NOT NULL AND EXISTS(SELECT 1 FROM tracks WHERE album_id={identity})
    ON CONFLICT(id) DO UPDATE SET first_added_at=excluded.first_added_at,added_at=excluded.added_at;
    '''


ALBUM_TRIGGERS = f'''
CREATE TRIGGER IF NOT EXISTS album_track_insert AFTER INSERT ON tracks
BEGIN {_refresh_album('NEW.album_id')} END;
CREATE TRIGGER IF NOT EXISTS album_track_delete AFTER DELETE ON tracks
BEGIN {_refresh_album('OLD.album_id')} END;
CREATE TRIGGER IF NOT EXISTS album_track_update AFTER UPDATE OF album_id,added_at,available ON tracks
WHEN OLD.album_id IS NOT NEW.album_id OR OLD.added_at IS NOT NEW.added_at OR OLD.available IS NOT NEW.available
BEGIN
    {_refresh_album('CASE WHEN OLD.album_id IS NOT NEW.album_id THEN OLD.album_id END')}
    {_refresh_album('NEW.album_id')}
END;
'''


def initialize(database):
    """Create the shared library tables and triggers in their original transaction."""
    with database.connect() as c:
        c.execute('PRAGMA journal_mode=WAL')
        c.executescript("BEGIN;\n" + TRACK_SCHEMA + TRACK_INDEXES + LIBRARY_SCHEMA + ALBUM_TRIGGERS + '''
            CREATE TABLE IF NOT EXISTS lyric_offsets(track_id TEXT PRIMARY KEY, offset_ms INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS playlists(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS playlist_items(id INTEGER PRIMARY KEY AUTOINCREMENT, playlist_id INTEGER NOT NULL REFERENCES playlists(id) ON DELETE CASCADE, track_id TEXT NOT NULL, position INTEGER NOT NULL);
            CREATE INDEX IF NOT EXISTS ix_playlist ON playlist_items(playlist_id,position);
            COMMIT;
            ''')
