"""Track queries, filters and stable ordering on caller-owned connections."""
from backend.library.artists.rules import parse_artist_id

# Exact stored artist/title equality; no album, source or checksum constraint.
# The covering index keeps this lookup independent of the displayed page.
RELATED_COUNT = """(SELECT count(*) FROM tracks other
        WHERE other.available=1 AND other.artist=tracks.artist AND other.title=tracks.title
        AND other.id<>tracks.id AND trim(tracks.artist)<>'' AND trim(tracks.title)<>'') AS related_count"""

def track_order(sort='', *, folder=False):
    """Shared stable ordering for track listings and collection exports."""
    order='rel COLLATE NOCASE' if folder else 'albumartist COLLATE NOCASE,album COLLATE NOCASE,disc,track,rel'
    sorts={'artist':'artist COLLATE NOCASE,title COLLATE NOCASE',
           'title':'title COLLATE NOCASE,artist COLLATE NOCASE',
           'plays':'(SELECT count(*) FROM play_events e WHERE e.track_id=tracks.id AND e.counted_at IS NOT NULL) DESC',
           'recent':'added_at DESC',
           'favorite_added':'(SELECT f.added FROM favorites f WHERE f.track_id=tracks.id) DESC'}
    if sort in sorts: order=sorts[sort]+','+order
    return order+',id'


def track_filters(q='',album='',artist_id='',source='',root='',folder=None,favorite=False,composer_id=''):
    clauses=[] if favorite else ['available=1']; args=[]
    if favorite: clauses.append('EXISTS (SELECT 1 FROM favorites f WHERE f.track_id=tracks.id)')
    if q:
        clause,pattern=q
        clauses.append(clause); args.append(pattern)
    if artist_id:
        clauses.append('id IN (SELECT track_id FROM track_artists WHERE artist_id=?)'); args.append(parse_artist_id(artist_id))
    if composer_id:
        clauses.append('id IN (SELECT track_id FROM track_composers WHERE artist_id=?)'); args.append(parse_artist_id(composer_id))
    for col,val in [('album_id',album),('source',source),('root',root)]:
        if val: clauses.append(col+'=?'); args.append(val)
    if folder is not None:
        clauses.append("rel LIKE ? ESCAPE '\\'"); args.append((folder.rstrip('/')+'/').replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%' if folder else '%')
    return clauses,args


def credits_rows(c,ids):
    return c.execute('SELECT id,artist,albumartist,tags FROM tracks WHERE id IN ('+','.join('?' for _ in ids)+')',ids).fetchall()

def get(c,id):
    return c.execute('SELECT * FROM tracks WHERE id=?',(id,)).fetchone()

def composer_identities(c,id):
    return c.execute('SELECT a.id,a.name FROM artists a JOIN track_composers m ON m.artist_id=a.id WHERE m.track_id=?',(id,))

def related_identity(c,id):
    return c.execute('SELECT artist,title FROM tracks WHERE id=?',(id,)).fetchone()

def count(c,where,args):
    return c.execute('SELECT count(*) FROM tracks WHERE '+where,args).fetchone()[0]

def page(c,where,order,args,limit,offset):
    return c.execute('SELECT tracks.*, '+RELATED_COUNT+' FROM tracks WHERE '+where+' ORDER BY '+order+' LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()

def playlist_exists(c,playlist):
    return c.execute('SELECT 1 FROM playlists WHERE id=?',(playlist,)).fetchone()

def related(c,row,id):
    return c.execute("""SELECT id,album_id,album,albumartist,artist,title,source,cover,codec,bits,rate,disc,track,rel
                FROM tracks WHERE available=1 AND artist=? AND title=? AND id<>?
                ORDER BY albumartist COLLATE NOCASE,album COLLATE NOCASE,album_id,disc,track,rel,id""",
                (row['artist'],row['title'],id)).fetchall()

def random_page(c,sql,history,order,args,limit):
    return c.execute(sql+(' AND id NOT IN ('+','.join('?' for _ in history)+')' if history else '')+order,args+history+[limit]).fetchall()


def upsert(c,track):
    keys=list(track)
    updates=','.join(f"{k}=excluded.{k}" for k in keys if k not in ('id','added_at'))
    c.execute(f"INSERT INTO tracks({','.join(keys)}) VALUES({','.join('?'*len(keys))}) ON CONFLICT(id) DO UPDATE SET {updates}",[track[k] for k in keys])
