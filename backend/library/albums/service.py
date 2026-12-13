"""Album listing, year and artist credit projections."""
from backend.library.albums import repository as repo
from backend.core.text import norm


class AlbumService:
    def __init__(self,database,artists):
        self.database=database
        self.artists=artists

    def album_page(self,c,*,album_id=None,album_ids=None,artist_id=None,artist_scope='primary',genre=None,
                   favorite=False,q='',limit=None,offset=0,sort=''):
        if q: self.artists.register_search(c,norm(q.strip() or q),norm)
        total,rows=repo.listing(c,album_id=album_id,album_ids=album_ids,artist_id=artist_id,
            artist_scope=artist_scope,genre=genre,favorite=favorite,q=q,limit=limit,offset=offset,sort=sort)
        # Include all tracks of each displayed album, not just search matches.
        ids=[row['id'] for row in rows]; years={}
        credits={}
        for i in range(0,len(ids),400):
            years.update(repo.album_years(c,ids[i:i+400]))
            batch=rows[i:i+400]
            representatives=repo.representatives(c,batch)
            resolved=self.artists.credits(c,representatives)
            credits.update((row['album_id'],resolved[row['id']]['albumartist_links']) for row in representatives)
        items=[dict(row,year=years.get(row['id'],''),albumartist_links=credits.get(row['id'],[])) for row in rows]
        return {'items':items,'total':total}


    def albums(self,q='',limit=100,offset=0,sort='',favorite=False):
        with self.database.connect() as c:
            c.execute('BEGIN')
            return self.album_page(c,q=q,favorite=favorite,limit=limit,offset=offset,sort=sort)
