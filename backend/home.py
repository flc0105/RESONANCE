"""Read-only home activity and listening summaries from the existing library index."""
import time


class Home:
    SECTIONS = ('added', 'played', 'artists', 'albums', 'tracks')
    PERIODS = ('7', '30', 'all')

    def __init__(self, library):
        self.library = library

    def read(self, period='30', section='', limit=12, offset=0):
        if period not in self.PERIODS or section not in ('', *self.SECTIONS):
            raise ValueError('Invalid home filter')
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError('Invalid home paging')
        # Clip intervals against one rolling UTC window, not the session's first timestamp.
        end = time.time()
        start = 0 if period == 'all' else end - int(period)*86400
        args = [start, end]
        aggregate = ("""WITH bounds(lo,hi) AS (VALUES (?,?)), listened AS (
            SELECT e.track_id,sum(CASE WHEN s.started_at>=lo AND s.ended_at<=hi THEN s.seconds
                ELSE s.seconds*max(0,min(s.ended_at,hi)-max(s.started_at,lo))/(s.ended_at-s.started_at) END) AS seconds,
                max(e.played_at) AS played_at
            FROM listening_segments s JOIN play_events e ON e.session_id=s.session_id CROSS JOIN bounds
            WHERE s.ended_at>=lo AND s.started_at<=hi
            GROUP BY e.track_id HAVING seconds>0) """)
        lib = self.library
        with lib.db() as c:
            c.execute('BEGIN')
            summary = dict(c.execute(aggregate + """SELECT coalesce((SELECT sum(seconds) FROM listened),0) AS seconds,
                (SELECT count(*) FROM play_events,bounds WHERE counted_at BETWEEN lo AND hi) AS plays""",args).fetchone())
            result = {'summary': summary}
            for key in (section,) if section else self.SECTIONS:
                size = limit if section else {'added': 12, 'played': 12, 'artists': 6, 'albums': 6, 'tracks': 6}[key]
                page = [size + 1, offset if section else 0]
                if key == 'added':
                    rows = c.execute('''SELECT album_id AS id,max(mtime) AS mtime FROM tracks
                        WHERE available=1 AND album_id IS NOT NULL GROUP BY album_id
                        ORDER BY mtime DESC,album_id LIMIT ? OFFSET ?''', page).fetchall()
                    items = self.album_items(c, rows, 'mtime')
                elif key == 'played':
                    # Recent activity ignores the ranking period; each release appears once.
                    rows = c.execute('''SELECT t.album_id AS id,max(e.played_at) AS played_at FROM play_events e
                        JOIN tracks t ON t.id=e.track_id WHERE t.available=1 AND t.album_id IS NOT NULL
                        GROUP BY t.album_id ORDER BY played_at DESC,t.album_id LIMIT ? OFFSET ?''', page).fetchall()
                    items = self.album_items(c, rows, 'played_at')
                elif key == 'tracks':
                    rows = c.execute(aggregate + '''SELECT t.*,s.played_at,s.seconds FROM listened s
                        JOIN tracks t ON t.id=s.track_id WHERE t.available=1
                        ORDER BY s.seconds DESC,t.id LIMIT ? OFFSET ?''', args + page).fetchall()
                    items = [lib.public(r) for r in rows]
                elif key == 'artists':
                    # Credit each Track Artist once per listened track, independently of the global total.
                    rows = c.execute(aggregate + '''SELECT a.id,a.name,a.pinned,a.artwork_key,max(t.cover) AS cover,sum(s.seconds) AS seconds
                        FROM listened s JOIN tracks t ON t.id=s.track_id JOIN track_artists m ON m.track_id=t.id
                        JOIN artists a ON a.id=m.artist_id WHERE t.available=1 GROUP BY a.id
                        ORDER BY seconds DESC,a.id LIMIT ? OFFSET ?''', args + page).fetchall()
                    items = lib.artist_artwork.decorate([dict(r) for r in rows])
                else:
                    rows = c.execute(aggregate + '''SELECT t.album_id AS id,sum(s.seconds) AS seconds FROM listened s
                        JOIN tracks t ON t.id=s.track_id WHERE t.available=1 AND t.album_id IS NOT NULL GROUP BY t.album_id
                        ORDER BY seconds DESC,t.album_id LIMIT ? OFFSET ?''', args + page).fetchall()
                    items = self.album_items(c, rows, 'seconds')
                result[key] = {'items': items[:size], 'more': len(items)>size}
            return result

    def album_items(self, c, rows, metric):
        # Resolve full albums via the same index projection as the album list.
        ids = [r['id'] for r in rows]
        if not ids:
            return []
        albums = self.library.album_page(c, 'available=1 AND album_id IN ('+','.join('?' for _ in ids)+')', ids)['items']
        by_id = {a['id']: a for a in albums}
        return [dict(by_id[r['id']], **{metric: r[metric]}) for r in rows]
