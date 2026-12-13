"""Favorite tables; no cascading FK to the file index."""
FAVORITES_SCHEMA = '''
                CREATE TABLE IF NOT EXISTS favorites(track_id TEXT PRIMARY KEY, added TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS album_favorites(album_id TEXT PRIMARY KEY NOT NULL, added TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
'''
