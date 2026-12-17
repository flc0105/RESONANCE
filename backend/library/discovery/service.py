"""Cross-domain library discovery, source facets and statistics."""
from backend.library.artists import repository as artist_repo
from backend.core.text import norm
from backend.library.indexes.genres import service as genre_index
from backend.library.indexes.genres import repository as genre_repo
from backend.library.discovery import repository as repo, browse_repository as browse
from backend.library.discovery.browse import dimension


class LibraryDiscovery:
    def __init__(self, database, settings, artists, albums, tracks, artist_artwork):
        self.database = database
        self.settings = settings
        self.artists = artists
        self.albums = albums
        self.tracks = tracks
        self.artist_artwork = artist_artwork

    def genres(self, key=None, scope='albums', limit=100, offset=0, sort=''):
        if scope not in ('albums','tracks'):
            raise ValueError('Invalid genre scope')
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            genre_index.refresh(c, self.artists.rules.protected)
            listing = genre_repo.list_genres(c)
            if key is None:
                return listing
            genre = next((g for g in listing if g['id']==key), None)
            if genre is None:
                raise KeyError('Genre not found')
            if scope == 'albums':
                result = self.albums.album_page(c, genre=key, limit=limit, offset=offset, sort=sort)
            else:
                rows = repo.genre_tracks(c, key, sort, limit, offset)
                result = {'items':self.tracks.public_tracks(c,rows), 'total':genre['tracks']}
            return dict(result, genre=genre)


    def browse_fields(self):
        with self.database.connect() as c:
            return browse.catalog(c)

    def browse_values(self, field):
        with self.database.connect() as c:
            return browse.values(c, field)

    def browse_results(self, field, value, scope='albums', limit=100, offset=0, sort=''):
        if scope not in ('albums', 'tracks'):
            raise ValueError('Invalid browse scope')
        with self.database.connect() as c:
            c.execute('BEGIN')
            counts = browse.counts(c, field, value)
            if scope == 'albums':
                ids = browse.album_ids(c, field, value)
                result = self.albums.album_page(c, album_ids=ids, limit=limit, offset=offset, sort=sort)
                selected = dimension(field)
                if selected.scope == 'album_fact' and selected.field == 'release_year':
                    # Keep year cards consistent with the selected release year.
                    for item in result['items']:
                        item['year'] = value
            else:
                rows = browse.tracks(c, field, value, sort, limit, offset)
                result = {'items': self.tracks.public_tracks(c, rows), 'total': counts['tracks']}
            return dict(result, counts=counts)


    def global_search(self, q, category='all', limit=100, offset=0):
        """Search indexed, available metadata without inheriting list filters."""
        categories=('artists','albums','tracks')
        if category not in ('all',*categories): raise ValueError('Invalid search category')
        if not isinstance(q,str) or len(q)>512: raise ValueError('Invalid search query')
        if type(limit) is not int or not 1<=limit<=500 or type(offset) is not int or not 0<=offset<=2**31-1:
            raise ValueError('Invalid search pagination')
        keyword=norm(q.strip())
        wanted=categories if category=='all' else (category,)
        if not keyword:
            result={kind:{'items':[],'total':0} for kind in wanted}
        else:
            from backend.library.discovery.search import GlobalSearch
            with self.database.connect() as c:
                c.execute('BEGIN')
                search=GlobalSearch(self.artists,self.albums,self.tracks,self.artist_artwork,c,keyword,norm)
                result={kind:search.page(kind,{'artists':6,'albums':6,'tracks':10}[kind] if category=='all' else limit,
                                         0 if category=='all' else offset) for kind in wanted}
        return result if category=='all' else result[category]


    def stats(self):
        with self.database.connect() as c:
            c.execute('BEGIN')
            d=dict(repo.stats(c))
            d['artists']=artist_repo.count(c)
            return dict(d,libraries=self.settings.enabled_libraries(c))


    def sources(self):
        with self.database.connect() as c:
            return [dict(x) for x in repo.sources(c)]
