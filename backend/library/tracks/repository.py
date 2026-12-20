"""Track queries, filters and stable ordering on caller-owned connections."""
from backend.library.visibility import enabled_library, not_disabled_library, visible_personal_track
from backend.library.artists.rules import parse_artist_id
from backend.library.search_filter import metadata_search_filter
from backend.collections import reference_repository as references
from backend.collections.listening.contract import counted_event_sql
from backend.core.text import norm

# Exact stored artist/title equality; no album, source or checksum constraint.
# The covering index keeps this lookup independent of the displayed page.
RELATED_COUNT = f"""(SELECT count(*) FROM tracks AS other WHERE {enabled_library("other")} AND other.available=1 AND other.artist=tracks.artist AND other.title=tracks.title
        AND other.id<>tracks.id AND trim(tracks.artist)<>'' AND trim(tracks.title)<>'') AS related_count"""

def track_order(sort='', *, folder=False):
    """Shared stable ordering for track listings and collection exports."""
    order='rel COLLATE NOCASE' if folder else 'albumartist COLLATE NOCASE,album COLLATE NOCASE,disc,track,rel'
    sorts={'artist':'artist COLLATE NOCASE,title COLLATE NOCASE',
           'title':'title COLLATE NOCASE,artist COLLATE NOCASE',
           'plays':f'(SELECT count(*) FROM play_events e WHERE e.track_id=tracks.id AND {counted_event_sql("e")}) DESC',
           'recent':'added_at DESC',
           'favorite_added':'(SELECT f.added FROM favorites f WHERE f.track_id=tracks.id) DESC'}
    if sort in sorts: order=sorts[sort]+','+order
    return order+',id'


def track_filters(q='',album='',artist_id='',source='',library_id='',folder=None,favorite=False,composer_id=''):
    clauses=[] if favorite else ['available=1']; args=[]
    if favorite: clauses.append('EXISTS (SELECT 1 FROM favorites f WHERE f.track_id=tracks.id)')
    if q:
        clause,pattern=metadata_search_filter(q)
        clauses.append(clause); args.append(pattern)
    if artist_id:
        clauses.append('id IN (SELECT track_id FROM track_artists WHERE artist_id=?)'); args.append(parse_artist_id(artist_id))
    if composer_id:
        clauses.append('id IN (SELECT track_id FROM track_composers WHERE artist_id=?)'); args.append(parse_artist_id(composer_id))
    for col,val in [('album_id',album),('source',source),('library_id',library_id)]:
        if val: clauses.append(col+'=?'); args.append(val)
    if folder is not None:
        clauses.append("rel LIKE ? ESCAPE '\\'"); args.append((folder.rstrip('/')+'/').replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%' if folder else '%')
    return clauses,args


def credits_rows(c,ids):
    return c.execute(f'SELECT id,album_id,artist,albumartist,tags FROM tracks WHERE {enabled_library()} AND id IN ('+','.join('?' for _ in ids)+')',ids).fetchall()

def get(c,id):
    return c.execute(f'SELECT * FROM tracks WHERE {enabled_library()} AND id=?',(id,)).fetchone()

def maintenance_track(c,id):
    return c.execute(f'SELECT * FROM tracks WHERE {not_disabled_library()} AND id=?',(id,)).fetchone()

def composer_identities(c,id):
    return c.execute('SELECT a.id,a.name FROM artists a JOIN track_composers m ON m.artist_id=a.id WHERE m.track_id=?',(id,))


def visible_composer_identities(c):
    return c.execute(f"""SELECT a.id,a.name FROM artists a WHERE EXISTS (
        SELECT 1 FROM track_composers m JOIN tracks t ON t.id=m.track_id
        WHERE m.artist_id=a.id AND t.available=1 AND {enabled_library('t')})""")

def related_identity(c,id):
    return c.execute(f'SELECT artist,title FROM tracks WHERE {enabled_library()} AND id=?',(id,)).fetchone()

def listing(c, q='', album='', artist_id='', source='', library_id='', folder=None,
            favorite=False, composer_id='', sort='', limit=100, offset=0):
    clauses,args=track_filters(q,album,artist_id,source,library_id,folder,favorite,composer_id)
    where=' AND '.join(clauses)
    total=c.execute(f'SELECT count(*) FROM tracks WHERE {visible_personal_track()} AND '+where,args).fetchone()[0]
    order=track_order(sort,folder=folder is not None)
    rows=c.execute('SELECT tracks.*, '+RELATED_COUNT+f' FROM tracks WHERE {visible_personal_track()} AND '+where+' ORDER BY '+order+' LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()
    return total,rows


def playlist_exists(c,playlist):
    return c.execute('SELECT 1 FROM playlists WHERE id=?',(playlist,)).fetchone()

def related(c,row,id):
    return c.execute(f"""SELECT id,library_id,album_id,album,albumartist,artist,title,source,cover,codec,bits,rate,disc,track,rel
                FROM tracks WHERE {enabled_library()} AND available=1 AND artist=? AND title=? AND id<>?
                ORDER BY albumartist COLLATE NOCASE,album COLLATE NOCASE,album_id,disc,track,rel,id""",
                (row['artist'],row['title'],id)).fetchall()

def random_candidates(c, selection, exclude, recent, limit, *, members=None):
    clauses,args=track_filters(q=selection.get('q',''),artist_id=selection.get('artist_id',''),
        source=selection.get('source',''),favorite=selection.get('favorite',False),composer_id=selection.get('composer_id',''))
    if selection.get('favorite'): clauses.append('available=1')
    if members is not None:
        sql, params = members
        clauses.append(f'id IN (SELECT track_id FROM ({sql}))')
        args.extend(params)
    playlist=selection.get('playlist')
    if playlist:
        clauses.append('EXISTS (SELECT 1 FROM playlist_items i WHERE i.playlist_id=? AND i.track_id=tracks.id)')
        args.append(playlist)
    where=' AND '.join(clauses)
    if playlist and not playlist_exists(c,playlist):
        raise KeyError('Playlist not found')
    # An excluded ID still counts towards total. Relax recent history only if
    # the entire preferred group is empty, without evaluating membership again.
    tiers, params = [], []
    for ids, tier in ((exclude, 'NULL'), (recent[-20:], '2'), (recent, '1')):
        if ids:
            tiers.append(f"WHEN id IN ({','.join('?' for _ in ids)}) THEN {tier}")
            params.extend(ids)
    priority = 'CASE ' + ' '.join(tiers) + ' ELSE 0 END' if tiers else '0'
    rows = c.execute(f"""WITH candidates AS MATERIALIZED (
            SELECT id,{priority} AS priority FROM tracks WHERE {enabled_library()} AND {where}
        ), summary AS (SELECT count(*) AS total,min(priority) AS best FROM candidates),
        sample AS (SELECT id FROM candidates WHERE priority=(SELECT best FROM summary)
                   ORDER BY random() LIMIT ?)
        SELECT total,id FROM summary LEFT JOIN sample ON 1""", params+args+[limit]).fetchall()
    ids = [r['id'] for r in rows if r['id'] is not None]
    if not ids:
        return rows[0]['total'], []
    marks = ','.join('?' for _ in ids)
    selected = c.execute(f'SELECT * FROM tracks WHERE id IN ({marks}) ORDER BY random()', ids).fetchall()
    return rows[0]['total'], selected


def upsert(c,track):
    keys=list(track)
    updates=','.join(f"{k}=excluded.{k}" for k in keys if k not in ('id','added_at'))
    c.execute(f"INSERT INTO tracks({','.join(keys)}) VALUES({','.join('?'*len(keys))}) ON CONFLICT(id) DO UPDATE SET {updates}",[track[k] for k in keys])

def available_album_exists(c, album_id):
    return c.execute(f'SELECT 1 FROM tracks WHERE {enabled_library()} AND album_id=? AND available=1 LIMIT 1', (album_id,)).fetchone()


def accessible_album_exists(c, album_id):
    return c.execute(f'SELECT 1 FROM tracks WHERE {enabled_library()} AND album_id=? LIMIT 1',(album_id,)).fetchone()


def album_exists(c, album_id):
    return c.execute('SELECT 1 FROM tracks WHERE album_id=? LIMIT 1', (album_id,)).fetchone()


def available_album_rows(c, album_id):
    return c.execute(f'SELECT * FROM tracks WHERE {enabled_library()} AND album_id=? AND available=1 ORDER BY disc,track,rel,id', (album_id,)).fetchall()


def available_album_ids_for_tracks(c, source_rows):
    pairs=list(dict.fromkeys((row['artist'],row['title']) for row in source_rows
                             if row['artist'] and row['title']))
    result=set()
    for start in range(0,len(pairs),300):
        chunk=pairs[start:start+300]
        values=','.join('(?,?)' for _ in chunk)
        args=[value for pair in chunk for value in pair]
        rows=c.execute(f'''WITH source_tracks(artist,title) AS (VALUES {values})
            SELECT DISTINCT t.album_id FROM tracks AS t JOIN source_tracks AS s
            ON t.artist=s.artist COLLATE NOCASE AND t.title=s.title COLLATE NOCASE
            WHERE {enabled_library('t')} AND t.available=1 AND t.album_id IS NOT NULL''',args)
        result.update(row[0] for row in rows)
    return result


def available_album_ids_for_name(c, album, albumartist=''):
    if not album:
        return set()
    where=f'{enabled_library()} AND available=1 AND album_id IS NOT NULL AND album=? COLLATE NOCASE'
    args=[album]
    if albumartist:
        where+=' AND albumartist=? COLLATE NOCASE'
        args.append(albumartist)
    return {row[0] for row in c.execute(f'SELECT DISTINCT album_id FROM tracks WHERE {where}', args)}


def available_album_groups(c, album_ids):
    ids=sorted(set(album_ids))
    result=[]
    for start in range(0,len(ids),300):
        chunk=ids[start:start+300]
        marks=','.join('?' for _ in chunk)
        result.extend(c.execute(f'''SELECT album_id AS id,album,albumartist,source,max(cover) AS cover,count(*) AS tracks
            FROM tracks WHERE {enabled_library()} AND available=1 AND album_id IN ({marks})
            GROUP BY album_id''',chunk).fetchall())
    return result


def album_member_ids(c, album_id):
    return {r[0] for r in c.execute('SELECT id FROM tracks WHERE album_id=?',(album_id,))}


def album_member_count(c, album_id):
    return c.execute('SELECT count(*) FROM tracks WHERE album_id=?',(album_id,)).fetchone()[0]

def unavailable_album_groups(c, q=''):
    """Return each album once, with personal-data counts for its unavailable tracks."""
    matched='available=0'
    args=[]
    if q:
        matched+=' AND instr(search,?)>0'
        args.append(norm(q))
    personal=references.personal_track_ids_sql()
    return c.execute(f'''SELECT album_id,album,albumartist,source,max(cover) AS cover,
            count(*) AS total_tracks,
            sum(CASE WHEN available=0 THEN 1 ELSE 0 END) AS unavailable_tracks,
            sum(CASE WHEN available=1 THEN 1 ELSE 0 END) AS available_tracks,
            sum(CASE WHEN {matched} THEN 1 ELSE 0 END) AS filtered_unavailable_tracks,
            sum(CASE WHEN available=0 AND id IN ({personal}) THEN 1 ELSE 0 END) AS personal_tracks
        FROM tracks WHERE {not_disabled_library()} AND album_id IS NOT NULL
        GROUP BY album_id
        HAVING sum(CASE WHEN {matched} THEN 1 ELSE 0 END)>0''',args+args)


def personal_track_count(c, track_ids):
    ids=list(dict.fromkeys(track_ids))
    if not ids:
        return 0
    marks=','.join('?' for _ in ids)
    personal=references.personal_track_ids_sql()
    return c.execute(f"SELECT count(*) FROM tracks WHERE id IN ({marks}) AND id IN ({personal})",ids).fetchone()[0]


def album_location_rows(c, album_ids, *, available_only=False):
    ids=sorted(set(album_ids))
    if not ids:
        return []
    membership=enabled_library() if available_only else not_disabled_library()
    availability=' AND available=1' if available_only else ''
    result=[]
    for start in range(0,len(ids),300):
        chunk=ids[start:start+300]
        marks=','.join('?' for _ in chunk)
        result.extend(c.execute(f'''SELECT DISTINCT album_id,library_id,rel
            FROM tracks WHERE {membership} AND album_id IN ({marks}){availability}
            ORDER BY album_id,library_id,rel''',chunk).fetchall())
    return result


def unavailable_album_rows(c, album_id):
    return c.execute(f'''SELECT * FROM tracks WHERE {not_disabled_library()} AND album_id=? AND available=0
        ORDER BY disc,track,rel,id''', (album_id,)).fetchall()


def album_available_member_count(c, album_id):
    return c.execute('SELECT count(*) FROM tracks WHERE album_id=? AND available=1', (album_id,)).fetchone()[0]


def available_album_summary(c, album_id):
    return c.execute(f'''SELECT album_id,album,albumartist,source,max(cover) AS cover,count(*) AS tracks
        FROM tracks WHERE {enabled_library()} AND album_id=? AND available=1 GROUP BY album_id''',
        (album_id,)).fetchone()


def remaining_album_members(c, album_id, excluded):
    return c.execute('SELECT count(*) FROM tracks WHERE album_id=? AND id<>?',(album_id,excluded)).fetchone()[0]


def delete(c, track_id):
    c.execute('DELETE FROM tracks WHERE id=?',(track_id,))


def delete_many(c, ids):
    c.executemany('DELETE FROM tracks WHERE id=?',((id,) for id in ids))


def preserve_added_at(c, track_id, added_at):
    c.execute('UPDATE tracks SET added_at=min(added_at,?) WHERE id=?',(added_at,track_id))


def available_alias_candidates(c, library_id, excluded):
    return c.execute(f'SELECT id,library_id,rel,available FROM tracks WHERE {enabled_library()} AND library_id=? AND available=1 AND id<>?',(library_id,excluded))


def mark_removed_libraries(c):
    c.execute('UPDATE tracks SET available=0 WHERE available<>0 AND library_id NOT IN (SELECT id FROM library)')


def mark_library_offline(c, library_id):
    c.execute('UPDATE tracks SET available=0 WHERE library_id=? AND available<>0',(library_id,))


def scan_snapshot(c, library_id, prefix):
    # Binary path range uses ix_library_location, without LIKE case folding or wildcards.
    where='library_id=?'; params=[library_id]
    if prefix:
        where+=' AND rel>=? AND rel<?'; params.extend((prefix,prefix[:-1]+'0'))
    return {x['rel']:x for x in c.execute('SELECT rel,size,mtime,index_stamp,available,source,album_id,album,albumartist FROM tracks WHERE '+where,params)}


def set_available(c, library_id, rel, available):
    c.execute('UPDATE tracks SET available=? WHERE library_id=? AND rel=?',(available,library_id,rel))


def mark_missing(c, missing):
    c.executemany('UPDATE tracks SET available=0 WHERE library_id=? AND rel=?',missing)


def folder_sizes(c, library_id, prefix):
    return c.execute(f'SELECT rel,size FROM tracks WHERE {enabled_library()} AND library_id=? AND available=1 AND substr(rel,1,?)=?',(library_id,len(prefix),prefix))


def folder_tracks(c, library_id, prefix, *, direct=False):
    sql=f'SELECT * FROM tracks WHERE {enabled_library()} AND library_id=? AND available=1 AND substr(rel,1,?)=?'
    args=[library_id,len(prefix),prefix]
    if direct:
        sql+=" AND instr(substr(rel,?),'/')=0"; args.append(len(prefix)+1)
    return c.execute(sql,args)


def _unavailable_filter(q, album_id=None, unassigned=False):
    where='available=0'; args=[]
    if q:
        where+=' AND instr(search,?)>0'; args.append(norm(q))
    if album_id is not None:
        where+=' AND album_id=?'; args.append(album_id)
    elif unassigned:
        where+=' AND album_id IS NULL'
    return where,args


def _personal_filter():
    return 'tracks.id IN ('+references.unavailable_personal_ids_sql()+')'


def unavailable_counts(c, q, album_id=None, unassigned=False):
    where,args=_unavailable_filter(q,album_id,unassigned)
    present='tracks.id IN ('+references.personal_track_ids_sql()+')' if album_id is not None else _personal_filter()
    return c.execute('SELECT count(*) AS total, coalesce(sum('+present+f'),0) AS personal FROM tracks WHERE {not_disabled_library()} AND '+where,args).fetchone()


def unavailable_page(c, q, personal, limit, offset, album_id=None, unassigned=False):
    where,args=_unavailable_filter(q,album_id,unassigned)
    present='tracks.id IN ('+references.personal_track_ids_sql()+')' if album_id is not None else _personal_filter()
    if personal!='all': where+=' AND '+('NOT ' if personal=='empty' else '')+'('+present+')'
    return c.execute('SELECT tracks.*, '+RELATED_COUNT+', ('+present+f') AS has_personal_data FROM tracks WHERE {not_disabled_library()} AND '+where+
                     ' ORDER BY albumartist COLLATE NOCASE,album COLLATE NOCASE,disc,track,rel,id LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()


def unavailable_candidates(c):
    present=_personal_filter()
    track_present='tracks.id IN ('+references.personal_track_ids_sql()+')'
    return c.execute('SELECT id,library_id,rel,album_id,album,albumartist,size,mtime,('+present+') AS personal,('+track_present+f') AS track_personal FROM tracks WHERE {not_disabled_library()} AND available=0 ORDER BY id')


def lyrics_artist(c, track_id):
    return c.execute(f'SELECT lyrics_artist FROM tracks WHERE {enabled_library()} AND id=?',(track_id,)).fetchone()[0]

def all_credit_rows(c):
    return c.execute('SELECT id,artist,albumartist,tags FROM tracks')


def location_exists(c, track_id, library_id, rel):
    return c.execute('SELECT 1 FROM tracks WHERE id=? OR (library_id=? AND rel=?)', (track_id,library_id,rel)).fetchone()


def relocation_source(c, track_id):
    return c.execute('SELECT added_at,album_id FROM tracks WHERE id=?', (track_id,)).fetchone()


def mark_tree_unavailable(c, library_id, prefix):
    c.execute('UPDATE tracks SET available=0 WHERE library_id=? AND rel>=? AND rel<?', (library_id,prefix,prefix[:-1]+'0'))


def indexed_tree_paths(c, library_id, prefix):
    return c.execute('SELECT rel FROM tracks WHERE library_id=? AND rel>=? AND rel<?', (library_id,prefix,prefix[:-1]+'0'))

def album_tag_rows(c, album_id):
    return c.execute(f'SELECT tracks.*,(SELECT MIN(x.added_at) FROM tracks x WHERE x.album_id=tracks.album_id AND {enabled_library("x")}) first_added_at FROM tracks WHERE {enabled_library()} AND album_id=? AND available=1 ORDER BY disc,track,id', (album_id,))


def import_location(c, track_id):
    return c.execute(f'SELECT library_id,rel FROM tracks WHERE {enabled_library()} AND id=? AND available=1',(track_id,)).fetchone()


def import_candidates(c):
    return c.execute(f'''SELECT id,library_id,rel,title,artist,album,source,codec,bits,rate
                                FROM tracks WHERE {enabled_library()} AND available=1 ORDER BY library_id,rel,id''')


def unavailable_composer_rows(c):
    return c.execute('SELECT id,tags,codec FROM tracks WHERE available=0 ORDER BY id')

def media_references(c):
    return c.execute('SELECT id,cover FROM tracks')
