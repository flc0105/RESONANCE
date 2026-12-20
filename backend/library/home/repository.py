"""Home activity read queries; the caller owns the snapshot."""
from backend.library.visibility import enabled_library
from backend.library.fields.query import saved
from backend.collections.listening.contract import counted_event_sql, qualified_history_event_sql

# Legacy uncounted short sessions are hidden, never deleted. Counted legacy
# sessions (including short tracks) remain visible.
QUALIFIED = qualified_history_event_sql('e')
LISTENED = (f"""WITH bounds(lo,hi) AS (VALUES (?,?)), listened AS (
            SELECT e.track_id,sum(CASE WHEN s.started_at>=lo AND s.ended_at<=hi THEN s.seconds
                ELSE s.seconds*max(0,min(s.ended_at,hi)-max(s.started_at,lo))/(s.ended_at-s.started_at) END) AS seconds,
                max(e.played_at) AS played_at
            FROM listening_segments s JOIN play_events e ON e.session_id=s.session_id JOIN tracks AS t ON {enabled_library("t")} AND t.id=e.track_id CROSS JOIN bounds
            WHERE s.ended_at>=lo AND s.started_at<=hi AND {QUALIFIED}
            GROUP BY e.track_id HAVING seconds>0) """)

def summary(c, args):
    return c.execute(LISTENED + f"""SELECT coalesce((SELECT sum(seconds) FROM listened),0) AS seconds,
                (SELECT count(*) FROM play_events e JOIN tracks AS t ON {enabled_library("t")} AND t.id=e.track_id CROSS JOIN bounds WHERE {counted_event_sql('e')} AND e.counted_at BETWEEN lo AND hi) AS plays""",args)


def added(c, page):
    return c.execute(f'''SELECT album_id AS id,max(added_at) AS added_at FROM tracks WHERE {enabled_library()} AND available=1 AND album_id IS NOT NULL GROUP BY album_id
                        ORDER BY added_at DESC,id LIMIT ? OFFSET ?''', page)


def played(c, page):
    return c.execute(f'''SELECT t.album_id AS id,max(e.played_at) AS played_at FROM play_events e
                        JOIN tracks AS t ON {enabled_library("t")} AND t.id=e.track_id WHERE t.available=1 AND t.album_id IS NOT NULL AND {QUALIFIED}
                        GROUP BY t.album_id ORDER BY played_at DESC,t.album_id LIMIT ? OFFSET ?''', page)


def tracks(c, args, page):
    return c.execute(LISTENED + f'''SELECT t.*,s.played_at,s.seconds FROM listened s
                        JOIN tracks AS t ON {enabled_library("t")} AND t.id=s.track_id WHERE t.available=1
                        ORDER BY s.seconds DESC,t.id LIMIT ? OFFSET ?''', args + page)


def artists(c, args, page):
    return people(c, args, page, "track_artists")

def composers(c, args, page):
    return people(c, args, page, "track_composers")

def people(c, args, page, membership):
    return c.execute(LISTENED + f'''SELECT a.id,a.name,a.pinned,a.artwork_key,max(t.cover) AS cover,sum(s.seconds) AS seconds
                        FROM listened s JOIN tracks AS t ON {enabled_library("t")} AND t.id=s.track_id JOIN {membership} m ON m.track_id=t.id
                        JOIN artists a ON a.id=m.artist_id WHERE t.available=1 GROUP BY a.id
                        ORDER BY seconds DESC,a.id LIMIT ? OFFSET ?''', args + page)


def genres(c, args, page):
    # Each distinct indexed genre receives the track's listening duration once.
    return c.execute(LISTENED + f"""SELECT g.genre_key AS id,min(g.name) AS name,sum(s.seconds) AS seconds,
        sum(sum(s.seconds)) OVER () AS total_seconds FROM listened s JOIN tracks t ON t.id=s.track_id AND {enabled_library('t')}
        JOIN track_genres g ON g.track_id=t.id WHERE t.available=1 GROUP BY g.genre_key
        ORDER BY seconds DESC,g.genre_key LIMIT ? OFFSET ?""", args + page)


def albums(c, args, page):
    return c.execute(LISTENED + f'''SELECT t.album_id AS id,sum(s.seconds) AS seconds FROM listened s
                        JOIN tracks AS t ON {enabled_library("t")} AND t.id=s.track_id WHERE t.available=1 AND t.album_id IS NOT NULL GROUP BY t.album_id
                        ORDER BY seconds DESC,t.album_id LIMIT ? OFFSET ?''', args + page)


# All shelves resolve the same available album projection as recent activity.
def favorites(c, page):
    return c.execute(f"""SELECT f.album_id AS id,f.added AS favorite_at FROM album_favorites f
        WHERE EXISTS (SELECT 1 FROM tracks t WHERE {enabled_library('t')} AND t.available=1 AND t.album_id=f.album_id)
        ORDER BY f.added DESC,f.rowid DESC LIMIT ? OFFSET ?""", page)


def random_albums(c, day, page):
    # A daily seed keeps the carousel and expanded pagination in the same order.
    from hashlib import sha256
    c.create_function('home_daily_order', 1, lambda value: sha256((day+'\0'+value).encode()).hexdigest(), deterministic=True)
    return c.execute(f"""SELECT album_id AS id FROM tracks WHERE {enabled_library()} AND available=1 AND album_id IS NOT NULL
        GROUP BY album_id ORDER BY home_daily_order(album_id),album_id LIMIT ? OFFSET ?""", page)


def rediscover(c, cutoff, page):
    return c.execute(f"""SELECT f.album_id AS id,max(e.played_at) AS played_at FROM album_favorites f
        JOIN tracks t ON t.album_id=f.album_id AND {enabled_library('t')}
        JOIN play_events e ON e.track_id=t.id AND {QUALIFIED}
        WHERE EXISTS (SELECT 1 FROM tracks a WHERE {enabled_library('a')} AND a.available=1 AND a.album_id=f.album_id)
        GROUP BY f.album_id HAVING julianday(max(e.played_at))<julianday(?,'unixepoch')
        ORDER BY played_at,f.album_id LIMIT ? OFFSET ?""", [cutoff,*page])


def anniversary(c, day, page):
    return c.execute(f"""WITH releases AS (SELECT entity_id AS id,value AS release_date FROM ({saved('album.saved.release_date')}) WHERE type='text')
        SELECT id,release_date FROM releases WHERE release_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
        AND date(release_date,'+0 days')=release_date AND substr(release_date,1,4)<>'0000'
        AND substr(release_date,6)=substr(?,6) AND release_date<?
        AND EXISTS (SELECT 1 FROM tracks t WHERE {enabled_library('t')} AND t.available=1 AND t.album_id=releases.id)
        ORDER BY release_date DESC,id LIMIT ? OFFSET ?""", [day,day,*page])


def calendar_segments(c, start, end):
    return c.execute(f"""SELECT s.started_at,s.ended_at,s.seconds FROM listening_segments s
        JOIN play_events e ON e.session_id=s.session_id JOIN tracks t ON t.id=e.track_id AND {enabled_library('t')}
        WHERE s.ended_at>=? AND s.started_at<=? AND {QUALIFIED}""", (start,end))


def calendar_first(c, end):
    return c.execute(f"""SELECT min(s.started_at) FROM listening_segments s
        JOIN play_events e ON e.session_id=s.session_id JOIN tracks t ON t.id=e.track_id AND {enabled_library('t')}
        WHERE s.started_at<=? AND s.seconds>0 AND {QUALIFIED}""", (end,)).fetchone()[0]
