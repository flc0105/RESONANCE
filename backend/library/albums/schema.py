"""Derived album table and track-driven triggers."""

ALBUM_SCHEMA = '''
CREATE TABLE IF NOT EXISTS albums(id TEXT PRIMARY KEY NOT NULL, first_added_at INTEGER NOT NULL, added_at INTEGER);
CREATE INDEX IF NOT EXISTS ix_albums_added ON albums(added_at DESC,id);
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


