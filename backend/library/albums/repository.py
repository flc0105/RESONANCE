"""Album read models and indexed year ranking."""
from backend.library.visibility import enabled_library
from backend.library.fields.query import release_years
from backend.library.search_filter import metadata_search_filter

def album_years(c, ids):
    if not ids:
        return {}
    return {row['entity_id']: row['value'] or '' for row in c.execute(release_years(c, ids), ids)}


def artist_album_ids(scope):
    membership={'primary':'primary_track_artists','appearance':'track_artists','composer':'track_composers'}[scope]
    return f'SELECT t.album_id FROM {membership} m JOIN tracks AS t ON {enabled_library("t")} AND t.id=m.track_id WHERE m.artist_id=? AND t.available=1 AND t.album_id IS NOT NULL'


def album_order(sort):
    orders={'':'albumartist COLLATE NOCASE,album COLLATE NOCASE,id','album':'album COLLATE NOCASE,albumartist COLLATE NOCASE,id',
            'recent':'added_at DESC,albumartist COLLATE NOCASE,album COLLATE NOCASE,id'}
    if sort not in orders: raise ValueError('Invalid album sort')
    return orders[sort]


def matching_page_sql(sort, album_ids_sql):
    # Sort complete albums, even where only one member satisfied the condition.
    return f'''SELECT album_id AS id,album,albumartist,max(added_at) AS added_at
        FROM tracks WHERE {enabled_library()} AND available=1
        AND album_id IN ({album_ids_sql})
        GROUP BY album_id ORDER BY {album_order(sort)} LIMIT ? OFFSET ?'''


def listing(c, *, album_id=None, album_ids=None, artist_id=None, artist_scope='primary',
            genre=None, favorite=False, q='', limit=None, offset=0, sort=''):
    order = album_order(sort)
    where='available=1'; args=[]
    if album_id is not None:
        where+=' AND album_id=?'; args.append(album_id)
    if album_ids is not None:
        if not album_ids: return 0,[]
        where+=' AND album_id IN ('+','.join('?' for _ in album_ids)+')'; args.extend(album_ids)
    if artist_id is not None:
        where+=' AND album_id IN ('+artist_album_ids(artist_scope)+')'; args.append(artist_id)
        if artist_scope=='appearance':
            where+=' AND album_id NOT IN ('+artist_album_ids('primary')+')'; args.append(artist_id)
    if genre is not None:
        where+=' AND album_id IN (SELECT album_id FROM album_genres WHERE genre_key=?)'; args.append(genre)
    if favorite: where+=' AND EXISTS (SELECT 1 FROM album_favorites f WHERE f.album_id=tracks.album_id)'
    if q:
        clause,pattern=metadata_search_filter(q)
        where+=' AND '+clause; args.append(pattern)
    total=c.execute(f'SELECT count(DISTINCT album_id) FROM tracks WHERE {enabled_library()} AND '+where,args).fetchone()[0]
    rows=c.execute(f'SELECT album_id AS id,album,albumartist,date,source,(SELECT max(t.added_at) FROM tracks AS t WHERE {enabled_library("t")} AND t.album_id=tracks.album_id AND t.available=1) AS added_at,(SELECT min(t.added_at) FROM tracks AS t WHERE {enabled_library("t")} AND t.album_id=tracks.album_id) AS first_added_at,max(cover) AS cover,max(bits) AS bits,max(rate) AS rate,min(codec) AS codec,count(*) AS count,sum(duration) AS duration FROM tracks WHERE {enabled_library()} AND '+where+' GROUP BY album_id ORDER BY '+order+(' LIMIT ? OFFSET ?' if limit is not None else ''),args+([limit,offset] if limit is not None else [])).fetchall()
    return total,rows

def representatives(c,batch):
    return c.execute('''WITH selected(album_id,albumartist) AS (VALUES '''+','.join('(?,?)' for _ in batch)+f''')
                SELECT t.id,t.album_id,t.artist,t.albumartist,t.tags FROM selected s JOIN tracks AS t ON {enabled_library("t")} AND t.id=(
                    SELECT min(id) FROM tracks WHERE {enabled_library()} AND available=1 AND album_id=s.album_id AND albumartist IS s.albumartist)''',[v for row in batch for v in (row['id'],row['albumartist'])]).fetchall()
