"""Derived index queries and writes on the caller connection."""
from backend.library.visibility import enabled_library

def invalidate_libraries(c, libraries):
    c.executemany('INSERT OR IGNORE INTO genre_dirty SELECT DISTINCT album_id FROM tracks WHERE library_id=? AND album_id IS NOT NULL', ((library_id,) for library_id in libraries))


def dirty_albums(c):
    return c.execute('SELECT album_id FROM genre_dirty')


def clear_album(c, aid):
    return c.execute('DELETE FROM album_genres WHERE album_id=?', (aid,))


def clear_tracks(c, aid):
    return c.execute('DELETE FROM track_genres WHERE album_id=?', (aid,))


def album_rows(c, aid):
    return c.execute(f'SELECT * FROM tracks WHERE {enabled_library()} AND album_id=? AND available=1 ORDER BY disc,track,id', (aid,))


def insert_album(c, memberships):
    c.executemany('INSERT INTO album_genres VALUES(?,?,?,?)', memberships)


def insert_tracks(c, memberships):
    c.executemany('INSERT INTO track_genres VALUES(?,?,?,?,?)', memberships)


def clear_dirty(c, aid):
    return c.execute('DELETE FROM genre_dirty WHERE album_id=?', (aid,))


GENRE_NAMES = '''names AS (
       SELECT genre_key,name,external FROM album_genres UNION ALL SELECT genre_key,name,external FROM track_genres
    ), spellings AS (SELECT genre_key,name,max(external) AS priority,sum(external) AS saved_count,count(*) AS n FROM names GROUP BY genre_key,name),
    ranked AS (SELECT *,row_number() OVER(PARTITION BY genre_key ORDER BY priority DESC,saved_count DESC,n DESC,name COLLATE BINARY) AS rank FROM spellings)'''


def list_genres(c):
    # Source preference and frequency select the display spelling. Cover rank uses
    # distinct matching tracks, with an album-level membership preferred.
    return [dict(r) for r in c.execute(f'''WITH {GENRE_NAMES},
    ac AS (SELECT genre_key,count(*) AS albums FROM album_genres GROUP BY genre_key),
    tc AS (SELECT genre_key,count(*) AS tracks FROM track_genres GROUP BY genre_key),
    candidates AS (SELECT genre_key,album_id,1 AS album_match,0 AS track_count FROM album_genres UNION ALL
                   SELECT genre_key,album_id,0,count(*) FROM track_genres GROUP BY genre_key,album_id),
    covers AS (SELECT album_id,max(cover) AS cover FROM tracks WHERE {enabled_library()} AND available=1 AND cover IS NOT NULL AND cover<>'' GROUP BY album_id),
    cover_rank AS (SELECT g.genre_key,c.cover,row_number() OVER(PARTITION BY g.genre_key ORDER BY max(g.album_match) DESC,sum(g.track_count) DESC,g.album_id) AS rank
                   FROM candidates g JOIN covers c ON c.album_id=g.album_id GROUP BY g.genre_key,g.album_id)
    SELECT r.genre_key AS id,r.name,coalesce(ac.albums,0) AS albums,coalesce(tc.tracks,0) AS tracks,cr.cover
    FROM ranked r LEFT JOIN ac USING(genre_key) LEFT JOIN tc USING(genre_key)
    LEFT JOIN cover_rank cr ON cr.genre_key=r.genre_key AND cr.rank=1 WHERE r.rank=1 ORDER BY r.genre_key''')]



def track_distribution(c):
    # The index has one membership per (track_id, genre_key); use the same spelling as browsing.
    return [dict(r) for r in c.execute(f'''WITH {GENRE_NAMES}, counts AS (
        SELECT g.genre_key, count(*) AS count FROM track_genres g
        JOIN tracks t ON t.id=g.track_id WHERE {enabled_library('t')} AND t.available=1
        GROUP BY g.genre_key)
        SELECT r.genre_key AS id,r.name,counts.count FROM ranked r JOIN counts USING(genre_key)
        WHERE r.rank=1 ORDER BY counts.count DESC,r.genre_key''')]


def membership(album):
    relation = 'album_genres g ON g.album_id=t.album_id' if album else 'track_genres g ON g.track_id=t.id'
    return f"""SELECT t.id AS track_id,t.album_id,g.name AS value FROM tracks t JOIN {relation}
        WHERE {enabled_library('t')} AND t.available=1"""
