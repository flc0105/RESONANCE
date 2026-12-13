"""Track queries, filters and stable ordering on caller-owned connections."""
from backend.library.artists.rules import parse_artist_id
from backend.library.search_filter import metadata_search_filter
from backend.collections import reference_repository as references
from backend.core.text import norm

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
        clause,pattern=metadata_search_filter(q)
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

def listing(c, q='', album='', artist_id='', source='', root='', folder=None,
            favorite=False, composer_id='', sort='', limit=100, offset=0):
    clauses,args=track_filters(q,album,artist_id,source,root,folder,favorite,composer_id)
    where=' AND '.join(clauses)
    total=c.execute('SELECT count(*) FROM tracks WHERE '+where,args).fetchone()[0]
    order=track_order(sort,folder=folder is not None)
    rows=c.execute('SELECT tracks.*, '+RELATED_COUNT+' FROM tracks WHERE '+where+' ORDER BY '+order+' LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()
    return total,rows


def playlist_exists(c,playlist):
    return c.execute('SELECT 1 FROM playlists WHERE id=?',(playlist,)).fetchone()

def related(c,row,id):
    return c.execute("""SELECT id,album_id,album,albumartist,artist,title,source,cover,codec,bits,rate,disc,track,rel
                FROM tracks WHERE available=1 AND artist=? AND title=? AND id<>?
                ORDER BY albumartist COLLATE NOCASE,album COLLATE NOCASE,album_id,disc,track,rel,id""",
                (row['artist'],row['title'],id)).fetchall()

def random_candidates(c, selection, exclude, recent, limit):
    clauses,args=track_filters(q=selection.get('q',''),artist_id=selection.get('artist_id',''),
        source=selection.get('source',''),favorite=selection.get('favorite',False),composer_id=selection.get('composer_id',''))
    if selection.get('favorite'): clauses.append('available=1')
    playlist=selection.get('playlist')
    if playlist:
        clauses.append('EXISTS (SELECT 1 FROM playlist_items i WHERE i.playlist_id=? AND i.track_id=tracks.id)')
        args.append(playlist)
    where=' AND '.join(clauses)
    if playlist and not playlist_exists(c,playlist):
        raise KeyError('Playlist not found')
    total=c.execute('SELECT count(*) FROM tracks WHERE '+where,args).fetchone()[0]
    if exclude:
        where+=' AND id NOT IN ('+','.join('?' for _ in exclude)+')'; args+=exclude
    sql='SELECT tracks.* FROM tracks WHERE '+where
    # Prefer tracks outside recent history; relax only if there are no fresh candidates.
    for history in (recent,recent[-20:],[]) if recent else ([],):
        rows=c.execute(sql+(' AND id NOT IN ('+','.join('?' for _ in history)+')' if history else '')+' ORDER BY RANDOM() LIMIT ?',args+history+[limit]).fetchall()
        if rows: break
    return total,rows


def upsert(c,track):
    keys=list(track)
    updates=','.join(f"{k}=excluded.{k}" for k in keys if k not in ('id','added_at'))
    c.execute(f"INSERT INTO tracks({','.join(keys)}) VALUES({','.join('?'*len(keys))}) ON CONFLICT(id) DO UPDATE SET {updates}",[track[k] for k in keys])

def available_album_exists(c, album_id):
    return c.execute('SELECT 1 FROM tracks WHERE album_id=? AND available=1 LIMIT 1', (album_id,)).fetchone()


def album_exists(c, album_id):
    return c.execute('SELECT 1 FROM tracks WHERE album_id=? LIMIT 1', (album_id,)).fetchone()


def available_album_rows(c, album_id):
    return c.execute('SELECT * FROM tracks WHERE album_id=? AND available=1 ORDER BY disc,track,rel,id', (album_id,)).fetchall()


def album_member_ids(c, album_id):
    return {r[0] for r in c.execute('SELECT id FROM tracks WHERE album_id=?',(album_id,))}


def remaining_album_members(c, album_id, excluded):
    return c.execute('SELECT count(*) FROM tracks WHERE album_id=? AND id<>?',(album_id,excluded)).fetchone()[0]


def delete(c, track_id):
    c.execute('DELETE FROM tracks WHERE id=?',(track_id,))


def delete_many(c, ids):
    c.executemany('DELETE FROM tracks WHERE id=?',((id,) for id in ids))


def preserve_added_at(c, track_id, added_at):
    c.execute('UPDATE tracks SET added_at=min(added_at,?) WHERE id=?',(added_at,track_id))


def available_alias_candidates(c, root, excluded):
    return c.execute('SELECT id,root,rel,available FROM tracks WHERE root=? AND available=1 AND id<>?',(root,excluded))


def mark_removed_roots(c, ids):
    if ids: c.execute('UPDATE tracks SET available=0 WHERE available<>0 AND root NOT IN ('+','.join('?'*len(ids))+')',ids)
    else: c.execute('UPDATE tracks SET available=0 WHERE available<>0')


def mark_root_offline(c, root):
    c.execute('UPDATE tracks SET available=0 WHERE root=? AND available<>0',(root,))


def scan_snapshot(c, root, prefix):
    # Binary path range uses ix_root, without LIKE case folding or wildcards.
    where='root=?'; params=[root]
    if prefix:
        where+=' AND rel>=? AND rel<?'; params.extend((prefix,prefix[:-1]+'0'))
    return {x['rel']:x for x in c.execute('SELECT rel,size,mtime,index_stamp,available FROM tracks WHERE '+where,params)}


def set_available(c, root, rel, available):
    c.execute('UPDATE tracks SET available=? WHERE root=? AND rel=?',(available,root,rel))


def mark_missing(c, missing):
    c.executemany('UPDATE tracks SET available=0 WHERE root=? AND rel=?',missing)


def folder_sizes(c, root, prefix):
    return c.execute('SELECT rel,size FROM tracks WHERE root=? AND available=1 AND substr(rel,1,?)=?',(root,len(prefix),prefix))


def folder_tracks(c, root, prefix, *, direct=False):
    sql='SELECT * FROM tracks WHERE root=? AND available=1 AND substr(rel,1,?)=?'
    args=[root,len(prefix),prefix]
    if direct:
        sql+=" AND instr(substr(rel,?),'/')=0"; args.append(len(prefix)+1)
    return c.execute(sql,args)


def _unavailable_filter(q):
    where='available=0'; args=[]
    if q:
        where+=' AND instr(search,?)>0'; args.append(norm(q))
    return where,args


def _personal_filter():
    return 'tracks.id IN ('+references.unavailable_personal_ids_sql()+')'


def unavailable_counts(c, q):
    where,args=_unavailable_filter(q)
    present=_personal_filter()
    return c.execute('SELECT count(*) AS total, coalesce(sum('+present+'),0) AS personal FROM tracks WHERE '+where,args).fetchone()


def unavailable_page(c, q, personal, limit, offset):
    where,args=_unavailable_filter(q)
    present=_personal_filter()
    if personal!='all': where+=' AND '+('NOT ' if personal=='empty' else '')+'('+present+')'
    return c.execute('SELECT tracks.*, '+RELATED_COUNT+', ('+present+') AS has_personal_data FROM tracks WHERE '+where+
                     ' ORDER BY albumartist COLLATE NOCASE,album COLLATE NOCASE,disc,track,rel,id LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()


def unavailable_candidates(c):
    present=_personal_filter()
    track_present='tracks.id IN ('+references.personal_track_ids_sql()+')'
    return c.execute('SELECT id,root,rel,album_id,album,albumartist,size,mtime,('+present+') AS personal,('+track_present+') AS track_personal FROM tracks WHERE available=0 ORDER BY id')


def lyrics_artist(c, track_id):
    return c.execute('SELECT lyrics_artist FROM tracks WHERE id=?',(track_id,)).fetchone()[0]

def all_credit_rows(c):
    return c.execute('SELECT id,artist,albumartist,tags FROM tracks')


def location_exists(c, track_id, root, rel):
    return c.execute('SELECT 1 FROM tracks WHERE id=? OR (root=? AND rel=?)', (track_id,root,rel)).fetchone()


def relocation_source(c, track_id):
    return c.execute('SELECT added_at,album_id FROM tracks WHERE id=?', (track_id,)).fetchone()


def mark_tree_unavailable(c, root, prefix):
    c.execute('UPDATE tracks SET available=0 WHERE root=? AND rel>=? AND rel<?', (root,prefix,prefix[:-1]+'0'))


def indexed_tree_paths(c, root, prefix):
    return c.execute('SELECT rel FROM tracks WHERE root=? AND rel>=? AND rel<?', (root,prefix,prefix[:-1]+'0'))

def apply_configured_roots(c, ids):
    if ids: c.execute('UPDATE tracks SET available=0 WHERE root NOT IN ('+','.join('?'*len(ids))+')',ids)
    else: c.execute('UPDATE tracks SET available=0')


def album_tag_rows(c, album_id):
    return c.execute('SELECT codec,tags FROM tracks WHERE album_id=? AND available=1 ORDER BY disc,track,id', (album_id,))


def import_location(c, track_id):
    return c.execute('SELECT root,rel FROM tracks WHERE id=? AND available=1',(track_id,)).fetchone()


def import_candidates(c):
    return c.execute('''SELECT id,root,rel,title,artist,album,source,codec,bits,rate
                                FROM tracks WHERE available=1 ORDER BY root,rel,id''')


def indexed_release(c, track_id):
    return c.execute('SELECT album_id,album,albumartist FROM tracks WHERE id=? AND available=1', (track_id,)).fetchone()


def metadata_context_rows(c, album_id):
    return c.execute("SELECT id,source,albumartist,album,title,artist,date,disc,track,duration,codec,bits,rate,channels,bitrate,tags FROM tracks WHERE album_id=? AND available=1 ORDER BY disc,track,rel",(album_id,)).fetchall()


def stored_release(c, album_id):
    return c.execute('SELECT albumartist,album FROM tracks WHERE album_id=? LIMIT 1',(album_id,)).fetchone()
