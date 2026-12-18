"""Home activity and listening summaries from the existing library index."""
import time
from bisect import bisect_right
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from backend.library.discovery import repository as discovery_repo
from backend.library.discovery import browse_repository
from backend.library.artists import repository as artist_repo
from backend.library.indexes.composers import service as composer_index
from backend.library.home import repository as repo
from backend.library.indexes.genres import repository as genre_repo, service as genre_index


class Home:
    ACTIVITY = ('added', 'played', 'favorites', 'random', 'rediscover', 'anniversary')
    DEFAULT_RANKS = ('artists', 'albums', 'tracks')
    RANKS = (*DEFAULT_RANKS, 'composer-ranking', 'genres')
    SECTIONS = (*ACTIVITY, *RANKS)
    PERIODS = ('7', '30', 'all')

    def __init__(self, database, albums, tracks, artist_artwork, artists):
        self.database = database
        self.albums = albums
        self.tracks = tracks
        self.artist_artwork = artist_artwork
        self.artists = artists

    def read(self, period='30', section='', limit=12, offset=0, *, shelves=(),
             rankings=True, summary=None, rank_keys=None, calendar=False,
             calendar_range='rolling', sources=False, audioSpecs=False,
             libraryGenres=False, composers=False, timezone='UTC'):
        summary = rankings if summary is None else summary
        rank_keys = self.DEFAULT_RANKS if rank_keys is None else tuple(rank_keys)
        if any(key not in self.RANKS for key in rank_keys) or len(set(rank_keys)) != len(rank_keys):
            raise ValueError('Invalid home rankings')
        if period not in self.PERIODS or section not in ('', *self.SECTIONS) or any(key not in self.ACTIVITY for key in shelves) or len(set(shelves)) != len(shelves) or (section and shelves):
            raise ValueError('Invalid home filter')
        if not 1 <= limit <= 100 or offset < 0:
            raise ValueError('Invalid home paging')
        # Clip intervals against one rolling UTC window, not the session's first timestamp.
        end = time.time()
        start = 0 if period == 'all' else end - int(period)*86400
        args = [start, end]
        try:
            zone = ZoneInfo(timezone)
        except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
            raise ValueError('Invalid home timezone') from exc
        today = datetime.fromtimestamp(end, zone).date()
        if calendar_range != 'rolling':
            valid = (isinstance(calendar_range, str) and len(calendar_range) == 4
                     and calendar_range.isascii() and calendar_range.isdecimal()
                     and 1 <= int(calendar_range) <= today.year)
            if not valid:
                raise ValueError('Invalid home calendar range')
        with self.database.connect() as c:
            needs_composers = section == 'composer-ranking' or (not section and (composers or (rankings and 'composer-ranking' in rank_keys)))
            needs_genres = section == 'genres' or (not section and (libraryGenres or (rankings and 'genres' in rank_keys)))
            c.execute('BEGIN IMMEDIATE' if needs_composers or needs_genres else 'BEGIN')
            if needs_genres:
                genre_index.refresh(c, self.artists.rules.protected)
            if needs_composers:
                composer_index.refresh(c, self.artists)
            result = {}
            if section in self.RANKS or (not section and summary):
                result['summary'] = dict(repo.summary(c, args).fetchone())
            if not section:
                if composers:
                    result['composers'] = artist_repo.count(c, composer=True)
                charts = {
                    'calendar': (calendar, lambda: self.calendar(c, today, zone, end, calendar_range)),
                    'sources': (sources, lambda: [dict(name=r['name'], count=r['count']) for r in discovery_repo.sources(c)]),
                    'audioSpecs': (audioSpecs, lambda: [dict(name=r['value'], count=r['tracks']) for r in browse_repository.values(c, 'audio_spec')]),
                    'libraryGenres': (libraryGenres, lambda: {
                        'total': discovery_repo.stats(c)['tracks'],
                        'items': genre_repo.track_distribution(c),
                    }),
                }
                for key, (enabled, read) in charts.items():
                    if enabled:
                        result[key] = read()
            keys = (section,) if section else tuple(shelves) + (rank_keys if rankings else ())
            # Register each query with its projection; pagination is shared by all sections.
            readers = {
                'added': (lambda page: repo.added(c, page), 'album', 'added_at'),
                'played': (lambda page: repo.played(c, page), 'album', 'played_at'),
                'favorites': (lambda page: repo.favorites(c, page), 'album', 'favorite_at'),
                'random': (lambda page: repo.random_albums(c, today.isoformat(), page), 'album', None),
                'rediscover': (lambda page: repo.rediscover(c, end-30*86400, page), 'album', 'played_at'),
                'anniversary': (lambda page: repo.anniversary(c, today.isoformat(), page), 'album', 'release_date'),
                'artists': (lambda page: repo.artists(c, args, page), 'person', None),
                'albums': (lambda page: repo.albums(c, args, page), 'album', 'seconds'),
                'tracks': (lambda page: repo.tracks(c, args, page), 'track', None),
                'composer-ranking': (lambda page: repo.composers(c, args, page), 'person', None),
                'genres': (lambda page: repo.genres(c, args, page), 'plain', None),
            }
            projections = {
                'album': lambda rows, metric: self.album_items(c, rows, metric),
                'person': lambda rows, _: self.artist_artwork.decorate([dict(r) for r in rows]),
                'track': lambda rows, _: self.tracks.public_tracks(c, rows),
                'plain': lambda rows, _: [dict(r) for r in rows],
            }
            for key in keys:
                size = limit if section else 12 if key in self.ACTIVITY else 6
                read, projection, metric = readers[key]
                rows = read([size + 1, offset if section else 0]).fetchall()
                items = projections[projection](rows, metric)
                result[key] = {'items': items[:size], 'more': len(items)>size}
            return result

    def album_items(self, c, rows, metric=None):
        # Resolve full albums via the same index projection as the album list.
        ids = [r['id'] for r in rows]
        if not ids:
            return []
        albums = self.albums.album_page(c, album_ids=ids)['items']
        by_id = {a['id']: a for a in albums}
        return [dict(by_id[r['id']], **({metric: r[metric]} if metric else {})) for r in rows]


    @staticmethod
    def calendar(c, today, zone, end, calendar_range):
        # Use local midnights rather than 86400s steps (DST).
        if calendar_range == 'rolling':
            first, stop = today - timedelta(days=364), today + timedelta(days=1)
        else:
            year = int(calendar_range)
            first, stop = date(year, 1, 1), date(year + 1, 1, 1)
        size = (stop - first).days
        days = [first + timedelta(days=i) for i in range(size + 1)]
        bounds = [datetime(d.year, d.month, d.day, tzinfo=zone).timestamp() for d in days]
        totals = [0.0] * size
        now = end
        end = min(end, bounds[-1])
        for row in repo.calendar_segments(c, bounds[0], end):
            lo, hi, seconds = row['started_at'], row['ended_at'], row['seconds']
            i = max(0, bisect_right(bounds, lo) - 1)
            if hi == lo:
                if bounds[0] <= lo <= end and i < size:
                    totals[i] += seconds
                continue
            while i < size and bounds[i] < min(hi, end):
                overlap = max(0, min(hi, end, bounds[i+1]) - max(lo, bounds[i]))
                totals[i] += seconds * overlap / (hi - lo)
                i += 1
        earliest = repo.calendar_first(c, now)
        first_year = datetime.fromtimestamp(earliest, zone).year if earliest is not None else today.year
        return {
            'days': [dict(date=d.isoformat(), seconds=round(n, 3) if d <= today else None) for d, n in zip(days, totals)],
            'years': list(range(today.year, first_year - 1, -1)),
        }
