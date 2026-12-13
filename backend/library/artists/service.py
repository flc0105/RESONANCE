"""Artist and composer presentation read service."""
from backend.core.text import norm
from backend.library.artists.rules import ArtistRules, parse_artist_id, name_key
from backend.library.artists import repository as repo
from backend.library.indexes import composers as composer_index


class ArtistService:
    def __init__(self,database,artists,artwork,albums,tracks):
        self.database=database
        self.artists=artists
        self.artwork=artwork
        self.albums=albums
        self.tracks=tracks

    def artist_detail(self,identity,role='artist'):
        composer=role=='composer'
        identity=parse_artist_id(identity)
        with self.database.connect() as c:
            c.execute('BEGIN IMMEDIATE' if composer else 'BEGIN')
            if composer: composer_index.refresh(c,self.artists)
            self.artists.require(c,identity)
            rows=self.artists.facets(c,'composer' if composer else 'all',identity)
            if composer:
                for row in rows: row['cover']=None
            if not rows: raise KeyError('Artist not found')
            presentation=self.artwork.presentation(c,identity,rows[0]['artwork_key'])
            artist=self.artwork.decorate(rows,hero=True)[0]
            artist['presentation']=presentation
            artist['aliases']=self.artists.rules.aliases_for(artist['name'])
            main='SELECT t.album_id FROM primary_track_artists m JOIN tracks t ON t.id=m.track_id WHERE m.artist_id=? AND t.available=1 AND t.album_id IS NOT NULL'
            guest='SELECT t.album_id FROM track_artists m JOIN tracks t ON t.id=m.track_id WHERE m.artist_id=? AND t.available=1 AND t.album_id IS NOT NULL'
            if composer:
                main='SELECT t.album_id FROM track_composers m JOIN tracks t ON t.id=m.track_id WHERE m.artist_id=? AND t.available=1 AND t.album_id IS NOT NULL'
            primary=self.albums.album_page(c,'available=1 AND album_id IN ('+main+')',[identity])['items']
            if not composer and primary:
                release_types=dict(repo.release_types(c,main,identity))
                for album in primary: album['release_type']=release_types.get(album['id'])
            appearances=[] if composer else self.albums.album_page(c,'available=1 AND album_id IN ('+guest+') AND album_id NOT IN ('+main+')',[identity,identity])['items']
            # Detail playback and track links still use Track Artist, not discovery scope.
            membership='track_composers' if composer else 'track_artists'
            track_where=f'available=1 AND id IN (SELECT track_id FROM {membership} WHERE artist_id=?)'
            artist['count']=repo.count_tracks(c,track_where,identity)
            where=track_where+' AND EXISTS (SELECT 1 FROM favorites f WHERE f.track_id=tracks.id)'
            favorite_count=repo.count_favorites(c,where,identity)
            favorites=repo.favorites(c,where,identity)
            return dict(artist=artist,primary=primary,appearances=appearances,favorites=self.tracks.public_tracks(c,favorites),favorite_count=favorite_count)


    def facets(self,field,scope='primary',q='',pinned=False,sort=''):
        assert field in ('artist','composer')
        if field=='artist' and scope not in ('primary','all'):
            raise ValueError('Invalid artist scope')
        with self.database.connect() as c:
            if field in ('artist','composer'):
                if field=='composer':
                    c.execute('BEGIN IMMEDIATE')
                    composer_index.refresh(c,self.artists)
                    scope='composer'
                rows=self.artists.facets(c,scope,pinned=pinned,sort=sort)
                if field=='composer':
                    for row in rows: row['cover']=None
                if q:
                    normalize=name_key if field=='composer' else norm
                    _,rank=self.artists.rules.search_rankers(normalize(q.strip() or q),normalize)
                    rows=[row for row in rows if rank(row['name'])<ArtistRules.NO_MATCH]
                return self.artwork.decorate(rows)
