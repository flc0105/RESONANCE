"""Home activity read queries; the caller owns the snapshot."""
from backend.library.visibility import enabled_library
from backend.collections.listening.contract import MINIMUM_HISTORY_SECONDS

# Legacy uncounted short sessions are hidden, never deleted. Counted legacy
# sessions (including short tracks) remain visible.
QUALIFIED = f"(e.counted_at IS NOT NULL OR e.listened >= {float(MINIMUM_HISTORY_SECONDS)})"
LISTENED = (f"""WITH bounds(lo,hi) AS (VALUES (?,?)), listened AS (
            SELECT e.track_id,sum(CASE WHEN s.started_at>=lo AND s.ended_at<=hi THEN s.seconds
                ELSE s.seconds*max(0,min(s.ended_at,hi)-max(s.started_at,lo))/(s.ended_at-s.started_at) END) AS seconds,
                max(e.played_at) AS played_at
            FROM listening_segments s JOIN play_events e ON e.session_id=s.session_id JOIN tracks AS t ON {enabled_library("t")} AND t.id=e.track_id CROSS JOIN bounds
            WHERE s.ended_at>=lo AND s.started_at<=hi AND {QUALIFIED}
            GROUP BY e.track_id HAVING seconds>0) """)

def summary(c, args):
    return c.execute(LISTENED + f"""SELECT coalesce((SELECT sum(seconds) FROM listened),0) AS seconds,
                (SELECT count(*) FROM play_events e JOIN tracks AS t ON {enabled_library("t")} AND t.id=e.track_id CROSS JOIN bounds WHERE counted_at BETWEEN lo AND hi) AS plays""",args)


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
    return c.execute(LISTENED + f'''SELECT a.id,a.name,a.pinned,a.artwork_key,max(t.cover) AS cover,sum(s.seconds) AS seconds
                        FROM listened s JOIN tracks AS t ON {enabled_library("t")} AND t.id=s.track_id JOIN track_artists m ON m.track_id=t.id
                        JOIN artists a ON a.id=m.artist_id WHERE t.available=1 GROUP BY a.id
                        ORDER BY seconds DESC,a.id LIMIT ? OFFSET ?''', args + page)


def albums(c, args, page):
    return c.execute(LISTENED + f'''SELECT t.album_id AS id,sum(s.seconds) AS seconds FROM listened s
                        JOIN tracks AS t ON {enabled_library("t")} AND t.id=s.track_id WHERE t.available=1 AND t.album_id IS NOT NULL GROUP BY t.album_id
                        ORDER BY seconds DESC,t.album_id LIMIT ? OFFSET ?''', args + page)
