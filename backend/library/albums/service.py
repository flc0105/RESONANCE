"""Album listing, year and artist credit projections."""
from backend.library.albums import repository as repo
from backend.library.search_filter import metadata_search_filter


class AlbumService:
    def __init__(self,database,artists):
        self.database=database
        self.artists=artists

    def album_page(self,c,where,args,limit=None,offset=0,sort=''):
        orders={'':'albumartist COLLATE NOCASE,album COLLATE NOCASE,id','album':'album COLLATE NOCASE,albumartist COLLATE NOCASE,id',
                'recent':'added_at DESC,albumartist COLLATE NOCASE,album COLLATE NOCASE,id'}
        if sort not in orders: raise ValueError('Invalid album sort')
        total=repo.count(c,where,args)
        rows=repo.page(c,where,args,orders,sort,limit,offset)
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
            where='available=1'; args=[]
            if favorite: where+=' AND EXISTS (SELECT 1 FROM album_favorites f WHERE f.album_id=tracks.album_id)'
            if q:
                clause,pattern=metadata_search_filter(self.artists,c,q)
                where+=' AND '+clause; args.append(pattern)
            return self.album_page(c,where,args,limit,offset,sort=sort)
