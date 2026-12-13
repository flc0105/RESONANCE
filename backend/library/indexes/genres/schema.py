"""Derived index schema and initialization."""
SCHEMA = '''
CREATE TABLE IF NOT EXISTS genre_dirty(album_id TEXT PRIMARY KEY NOT NULL);
CREATE TABLE IF NOT EXISTS album_genres(album_id TEXT NOT NULL, genre_key TEXT NOT NULL, name TEXT NOT NULL, external INTEGER NOT NULL, PRIMARY KEY(album_id,genre_key));
CREATE TABLE IF NOT EXISTS track_genres(track_id TEXT NOT NULL, album_id TEXT NOT NULL, genre_key TEXT NOT NULL, name TEXT NOT NULL, external INTEGER NOT NULL, PRIMARY KEY(track_id,genre_key));
CREATE INDEX IF NOT EXISTS ix_album_genre_key ON album_genres(genre_key,album_id);
CREATE INDEX IF NOT EXISTS ix_track_genre_key ON track_genres(genre_key,track_id);
CREATE INDEX IF NOT EXISTS ix_track_genre_album ON track_genres(album_id);
CREATE TRIGGER IF NOT EXISTS genre_track_insert AFTER INSERT ON tracks BEGIN
 INSERT INTO genre_dirty SELECT NEW.album_id WHERE NEW.album_id IS NOT NULL ON CONFLICT(album_id) DO NOTHING; END;
CREATE TRIGGER IF NOT EXISTS genre_track_delete AFTER DELETE ON tracks BEGIN
 INSERT INTO genre_dirty SELECT OLD.album_id WHERE OLD.album_id IS NOT NULL ON CONFLICT(album_id) DO NOTHING; END;
CREATE TRIGGER IF NOT EXISTS genre_track_update AFTER UPDATE OF album_id,tags,codec,available ON tracks
 WHEN OLD.album_id IS NOT NEW.album_id OR OLD.tags IS NOT NEW.tags OR OLD.codec IS NOT NEW.codec OR OLD.available IS NOT NEW.available BEGIN
 INSERT INTO genre_dirty SELECT OLD.album_id WHERE OLD.album_id IS NOT NULL ON CONFLICT(album_id) DO NOTHING;
 INSERT INTO genre_dirty SELECT NEW.album_id WHERE NEW.album_id IS NOT NULL ON CONFLICT(album_id) DO NOTHING; END;
'''
for table, key in [('album_meta', 'album_id'), ('track_meta', 'track_id')]:
    for event, row in [('INSERT','NEW'), ('UPDATE','NEW'), ('DELETE','OLD')]:
        select = f'SELECT {row}.album_id WHERE {row}.album_id IS NOT NULL' if key == 'album_id' else f'SELECT album_id FROM tracks WHERE id={row}.track_id AND album_id IS NOT NULL'
        when = " WHEN json_extract(OLD.meta,'$.genre') IS NOT json_extract(NEW.meta,'$.genre')" if event == 'UPDATE' else ''
        SCHEMA += f'CREATE TRIGGER IF NOT EXISTS genre_{table}_{event.lower()} AFTER {event} ON {table}{when} BEGIN INSERT INTO genre_dirty {select} ON CONFLICT(album_id) DO NOTHING; END;\n'


def initialize(c):
    fresh = not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='genre_dirty'").fetchone()
    c.executescript('BEGIN IMMEDIATE;\n' + SCHEMA + ('INSERT OR IGNORE INTO genre_dirty SELECT DISTINCT album_id FROM tracks WHERE album_id IS NOT NULL;\n' if fresh else '') + 'COMMIT;')

