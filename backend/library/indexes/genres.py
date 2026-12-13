"""Derived, incrementally refreshed genre memberships. SQLite records all affected albums."""
from backend.metadata import effective as effective_metadata, track as track_meta
from backend.metadata.album import genre_key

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


def refresh(c, protected=()):
    """Called in an immediate transaction: dirty membership and query share one snapshot."""
    for (aid,) in c.execute('SELECT album_id FROM genre_dirty').fetchall():
        c.execute('DELETE FROM album_genres WHERE album_id=?', (aid,))
        c.execute('DELETE FROM track_genres WHERE album_id=?', (aid,))
        rows = c.execute('SELECT * FROM tracks WHERE album_id=? AND available=1 ORDER BY disc,track,id', (aid,)).fetchall()
        if rows:
            album = effective_metadata.album(c, aid, rows)
            c.executemany('INSERT INTO album_genres VALUES(?,?,?,?)', [(aid,genre_key(v),v,int(album['sources'].get('genre')!='tag')) for v in album['meta'].get('genre',[])])
            metadata = track_meta.for_rows(c, rows, protected)
            c.executemany('INSERT INTO track_genres VALUES(?,?,?,?,?)', [(r['id'],aid,genre_key(v),v,int(metadata[r['id']]['sources'].get('genre')!='tag')) for r in rows for v in metadata[r['id']]['meta'].get('genre',[])])
        c.execute('DELETE FROM genre_dirty WHERE album_id=?', (aid,))


def list_genres(c):
    # Source preference and frequency select the display spelling. Cover rank uses
    # distinct matching tracks, with an album-level membership preferred.
    return [dict(r) for r in c.execute('''WITH names AS (
       SELECT genre_key,name,external FROM album_genres UNION ALL SELECT genre_key,name,external FROM track_genres
    ), spellings AS (SELECT genre_key,name,max(external) AS priority,sum(external) AS saved_count,count(*) AS n FROM names GROUP BY genre_key,name),
    ranked AS (SELECT *,row_number() OVER(PARTITION BY genre_key ORDER BY priority DESC,saved_count DESC,n DESC,name COLLATE BINARY) AS rank FROM spellings),
    ac AS (SELECT genre_key,count(*) AS albums FROM album_genres GROUP BY genre_key),
    tc AS (SELECT genre_key,count(*) AS tracks FROM track_genres GROUP BY genre_key),
    candidates AS (SELECT genre_key,album_id,1 AS album_match,0 AS track_count FROM album_genres UNION ALL
                   SELECT genre_key,album_id,0,count(*) FROM track_genres GROUP BY genre_key,album_id),
    covers AS (SELECT album_id,max(cover) AS cover FROM tracks WHERE available=1 AND cover IS NOT NULL AND cover<>'' GROUP BY album_id),
    cover_rank AS (SELECT g.genre_key,c.cover,row_number() OVER(PARTITION BY g.genre_key ORDER BY max(g.album_match) DESC,sum(g.track_count) DESC,g.album_id) AS rank
                   FROM candidates g JOIN covers c ON c.album_id=g.album_id GROUP BY g.genre_key,g.album_id)
    SELECT r.genre_key AS id,r.name,coalesce(ac.albums,0) AS albums,coalesce(tc.tracks,0) AS tracks,cr.cover
    FROM ranked r LEFT JOIN ac USING(genre_key) LEFT JOIN tc USING(genre_key)
    LEFT JOIN cover_rank cr ON cr.genre_key=r.genre_key AND cr.rank=1 WHERE r.rank=1 ORDER BY r.genre_key''')]
