"""Playlist tables and ordering index, initialized with the shared library schema."""

PLAYLIST_SCHEMA = '''
            CREATE TABLE IF NOT EXISTS playlists(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS playlist_items(id INTEGER PRIMARY KEY AUTOINCREMENT, playlist_id INTEGER NOT NULL REFERENCES playlists(id) ON DELETE CASCADE, track_id TEXT NOT NULL, position INTEGER NOT NULL);
            CREATE INDEX IF NOT EXISTS ix_playlist ON playlist_items(playlist_id,position);
'''
