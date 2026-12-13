"""Read-only home activity and listening summaries from the existing library index."""
import time
from backend.library.home import repository as repo


class Home:
    SECTIONS = ('added', 'played', 'artists', 'albums', 'tracks')
    PERIODS = ('7', '30', 'all')

    def __init__(self, database, albums, tracks, artist_artwork):
        self.database = database
        self.albums = albums
        self.tracks = tracks
        self.artist_artwork = artist_artwork

    def read(self, period='30', section='', limit=12, offset=0):
        if period not in self.PERIODS or section not in ('', *self.SECTIONS):
            raise ValueError('Invalid home filter')
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError('Invalid home paging')
        # Clip intervals against one rolling UTC window, not the session's first timestamp.
        end = time.time()
        start = 0 if period == 'all' else end - int(period)*86400
        args = [start, end]
        with self.database.connect() as c:
            c.execute('BEGIN')
            summary = dict(repo.summary(c, args).fetchone())
            result = {'summary': summary}
            for key in (section,) if section else self.SECTIONS:
                size = limit if section else {'added': 12, 'played': 12, 'artists': 6, 'albums': 6, 'tracks': 6}[key]
                page = [size + 1, offset if section else 0]
                if key == 'added':
                    rows = repo.added(c, page).fetchall()
                    items = self.album_items(c, rows, 'added_at')
                elif key == 'played':
                    # Recent activity ignores the ranking period; each release appears once.
                    rows = repo.played(c, page).fetchall()
                    items = self.album_items(c, rows, 'played_at')
                elif key == 'tracks':
                    rows = repo.tracks(c, args, page).fetchall()
                    items = self.tracks.public_tracks(c, rows)
                elif key == 'artists':
                    # Credit each Track Artist once per listened track, independently of the global total.
                    rows = repo.artists(c, args, page).fetchall()
                    items = self.artist_artwork.decorate([dict(r) for r in rows])
                else:
                    rows = repo.albums(c, args, page).fetchall()
                    items = self.album_items(c, rows, 'seconds')
                result[key] = {'items': items[:size], 'more': len(items)>size}
            return result

    def album_items(self, c, rows, metric):
        # Resolve full albums via the same index projection as the album list.
        ids = [r['id'] for r in rows]
        if not ids:
            return []
        albums = self.albums.album_page(c, 'available=1 AND album_id IN ('+','.join('?' for _ in ids)+')', ids)['items']
        by_id = {a['id']: a for a in albums}
        return [dict(by_id[r['id']], **{metric: r[metric]}) for r in rows]
