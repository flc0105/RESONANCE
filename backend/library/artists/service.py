"""Artist and composer presentation read service."""
from backend.core.text import norm
from backend.library.artists.rules import ArtistRules, parse_artist_id, name_key
from backend.library.artists import repository as repo
from backend.library.indexes.composers import service as composer_index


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
            rows=repo.facets(c,'composer' if composer else 'all',identity)
            if composer:
                for row in rows: row['cover']=None
            if not rows: raise KeyError('Artist not found')
            presentation=self.artwork.presentation(c,identity,rows[0]['artwork_key'])
            artist=self.artwork.decorate(rows,hero=True)[0]
            artist['presentation']=presentation
            artist['aliases']=self.artists.rules.aliases_for(artist['name'])
            primary=self.albums.album_page(c,artist_id=identity,artist_scope='composer' if composer else 'primary')['items']
            if not composer and primary:
                release_types=dict(repo.release_types(c,identity))
                for album in primary: album['release_type']=release_types.get(album['id'])
            appearances=[] if composer else self.albums.album_page(c,artist_id=identity,artist_scope='appearance')['items']
            # Detail playback and track links still use Track Artist, not discovery scope.
            artist['count']=repo.count_tracks(c,identity,composer)
            favorite_count=repo.count_favorites(c,identity,composer)
            favorites=repo.favorites(c,identity,composer)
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
                rows=repo.facets(c,scope,pinned=pinned,sort=sort)
                if field=='composer':
                    for row in rows: row['cover']=None
                if q:
                    normalize=name_key if field=='composer' else norm
                    _,rank=self.artists.rules.search_rankers(normalize(q.strip() or q),normalize)
                    rows=[row for row in rows if rank(row['name'])<ArtistRules.NO_MATCH]
                return self.artwork.decorate(rows)
