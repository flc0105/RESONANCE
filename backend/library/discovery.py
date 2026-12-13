"""Cross-domain library discovery, source facets and statistics."""
from backend.core.text import norm
from backend.library.indexes import genres as genre_index
from backend.library.tracks.repository import RELATED_COUNT, track_order


class LibraryDiscovery:
    def __init__(self,library):
        self.library=library

    def genres(self, key=None, scope='albums', limit=100, offset=0, sort=''):
        if scope not in ('albums','tracks'):
            raise ValueError('Invalid genre scope')
        with self.library.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            genre_index.refresh(c, self.library.artists.rules.protected)
            listing = genre_index.list_genres(c)
            if key is None:
                return listing
            genre = next((g for g in listing if g['id']==key), None)
            if genre is None:
                raise KeyError('Genre not found')
            if scope == 'albums':
                result = self.library.albums.album_page(c, 'available=1 AND album_id IN (SELECT album_id FROM album_genres WHERE genre_key=?)', [key], limit, offset, sort)
            else:
                where = 'available=1 AND id IN (SELECT track_id FROM track_genres WHERE genre_key=?)'
                rows = c.execute('SELECT tracks.*, '+RELATED_COUNT+' FROM tracks WHERE '+where+' ORDER BY '+track_order(sort)+' LIMIT ? OFFSET ?', (key,limit,offset)).fetchall()
                result = {'items':self.library.tracks.public_tracks(c,rows), 'total':genre['tracks']}
            return dict(result, genre=genre)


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
            from backend.library.search import GlobalSearch
            with self.library.database.connect() as c:
                c.execute('BEGIN')
                search=GlobalSearch(self.library,c,keyword,norm)
                result={kind:search.page(kind,{'artists':6,'albums':6,'tracks':10}[kind] if category=='all' else limit,
                                         0 if category=='all' else offset) for kind in wanted}
        return result if category=='all' else result[category]


    def stats(self):
        with self.library.database.connect() as c:
            c.execute('BEGIN')
            d=dict(c.execute('SELECT count(*) AS tracks,(SELECT count(*) FROM albums WHERE added_at IS NOT NULL) AS albums,sum(duration) AS duration FROM tracks WHERE available=1').fetchone())
            d['artists']=self.library.artists.count(c)
            d['created_at']=c.execute('SELECT created_at FROM library WHERE id=1').fetchone()[0]
        return dict(d,roots=self.library.settings.roots())


    def sources(self):
        with self.library.database.connect() as c:
            return [dict(x) for x in c.execute('SELECT source AS name,count(*) AS count,max(cover) AS cover FROM tracks WHERE available=1 GROUP BY source ORDER BY source COLLATE NOCASE')]
