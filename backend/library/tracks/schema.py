"""Track table and indexes; timestamps use UTC Unix milliseconds."""
NOW_MS = "(CAST(strftime('%s','now') AS INTEGER)*1000+CAST(substr(strftime('%f','now'),4,3) AS INTEGER))"
TRACK_SCHEMA = f'''
CREATE TABLE IF NOT EXISTS tracks(id TEXT PRIMARY KEY, library_id TEXT NOT NULL, rel TEXT NOT NULL, size INTEGER, mtime INTEGER, title TEXT, artist TEXT, album TEXT, albumartist TEXT, date TEXT, disc INTEGER, track INTEGER, duration REAL, codec TEXT, bits INTEGER, rate INTEGER, channels INTEGER, bitrate INTEGER, cover TEXT, album_id TEXT, source TEXT, search TEXT, tags TEXT, lyrics_artist TEXT, available INTEGER DEFAULT 1, index_stamp TEXT NOT NULL DEFAULT '', added_at INTEGER NOT NULL DEFAULT {NOW_MS});
'''
TRACK_INDEXES = '''
CREATE INDEX IF NOT EXISTS ix_album ON tracks(album_id,disc,track);
CREATE INDEX IF NOT EXISTS ix_library_location ON tracks(library_id,rel);
CREATE INDEX IF NOT EXISTS ix_artist ON tracks(artist);
CREATE INDEX IF NOT EXISTS ix_track_identity ON tracks(artist,title,available);
CREATE INDEX IF NOT EXISTS ix_track_added ON tracks(added_at);
CREATE INDEX IF NOT EXISTS ix_album_first_added ON tracks(album_id,added_at);
CREATE INDEX IF NOT EXISTS ix_album_available_added ON tracks(album_id,available,added_at);
'''
