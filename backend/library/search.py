"""Read-only global metadata search over the existing library and artist memberships."""
from backend.library.tracks.repository import RELATED_COUNT


class GlobalSearch:
    def __init__(self, library, connection, keyword, normalize):
        self.library = library
        self.c = connection
        library.artists.register_search(connection, keyword, normalize)

    def page(self, kind, limit, offset):
        return getattr(self, kind)(limit, offset)

    def artists(self, limit, offset):
        # Match and paginate IDs first; only aggregate and decorate visible cards.
        where = '''artist_search_rank(a.name)<5 AND EXISTS (
            SELECT 1 FROM primary_track_artists m JOIN tracks t ON t.id=m.track_id
            WHERE m.artist_id=a.id AND t.available=1
            UNION ALL
            SELECT 1 FROM track_artists m JOIN tracks t ON t.id=m.track_id
            WHERE m.artist_id=a.id AND t.available=1)'''
        total = self.c.execute('SELECT count(*) FROM artists a WHERE '+where).fetchone()[0]
        ids = [r[0] for r in self.c.execute('SELECT a.id FROM artists a WHERE '+where+
            ' ORDER BY artist_search_rank(a.name),a.name COLLATE NOCASE,a.name,a.id LIMIT ? OFFSET ?', (limit, offset))]
        rows = self.library.artists.facets(self.c, 'all', identities=ids)
        by_id = {row['id']:row for row in rows}
        return {'total':total, 'items':self.library.artist_artwork.decorate([by_id[i] for i in ids])}

    def albums(self, limit, offset):
        primary = self.library.artists.member_match('primary_track_artists')
        # Establish matching release IDs first. The existing album aggregator then
        # receives ALL available tracks of each selected release, including nonmatches.
        ranked = f'''WITH ranked AS (
            SELECT album_id,albumartist,album,min(search_rank(album),
                CASE WHEN search_rank(albumartist)<5 OR {primary} THEN 3 ELSE 5 END) AS rank
            FROM tracks WHERE available=1 AND album_id IS NOT NULL),
            matched AS (SELECT album_id,min(rank) AS rank,min(albumartist) AS artist_order,
                min(album) AS album_order FROM ranked WHERE rank<5 GROUP BY album_id)'''
        total = self.c.execute(ranked+' SELECT count(*) FROM matched').fetchone()[0]
        ids = [row[0] for row in self.c.execute(ranked+''' SELECT album_id FROM matched
            ORDER BY rank,artist_order COLLATE NOCASE,album_order COLLATE NOCASE,album_id LIMIT ? OFFSET ?''', (limit, offset))]
        if not ids: return {'total':total,'items':[]}
        rows = self.library.albums.album_page(self.c, 'available=1 AND album_id IN ('+','.join('?' for _ in ids)+')', ids)['items']
        by_id = {row['id']:row for row in rows}
        return {'total':total,'items':[by_id[i] for i in ids]}

    def tracks(self, limit, offset):
        primary = self.library.artists.member_match('primary_track_artists')
        performer = self.library.artists.member_match('track_artists')
        ranked = f'''WITH ranked AS (SELECT id,min(search_rank(title),
            CASE WHEN min(search_rank(artist),search_rank(album),search_rank(albumartist))<5
                OR {primary} OR {performer} THEN 3 ELSE 5 END,
            CASE WHEN search_rank(search)<5 THEN 4 ELSE 5 END) AS rank
            FROM tracks WHERE available=1)'''
        total = self.c.execute(ranked+' SELECT count(*) FROM ranked WHERE rank<5').fetchone()[0]
        rows = self.c.execute(ranked+' SELECT tracks.*, '+RELATED_COUNT+'''
            FROM ranked JOIN tracks ON tracks.id=ranked.id WHERE rank<5
            ORDER BY rank,albumartist COLLATE NOCASE,album COLLATE NOCASE,disc,track,rel,tracks.id
            LIMIT ? OFFSET ?''', (limit, offset)).fetchall()
        return {'total':total,'items':self.library.tracks.public_tracks(self.c,rows)}
