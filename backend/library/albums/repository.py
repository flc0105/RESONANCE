"""Album read models and indexed year ranking."""
from backend.library.visibility import enabled_library
import json,re
from pathlib import PurePosixPath
from backend.core.text import norm

from backend.library.search_filter import metadata_search_filter

def album_tag_year_key(raw_tags, date):
    """Rank tag-derived years independently of directory naming."""
    def year(value):
        match = re.match(r'^([0-9]{4})(?=$|[-/. T])', str(value or '').strip())
        return match[1] if match and match[1] != '0000' else ''

    fields = {}
    aliases = {'©day': 'date', 'tdrc': 'date', 'tyer': 'year', 'tdor': 'originaldate'}
    for key, value in json.loads(raw_tags or '[]'):
        key = norm(key)
        fields.setdefault(aliases.get(key, key), []).append(value)
    for rank, key in enumerate(('year', 'date', 'originaldate')):
        for value in fields.get(key, []):
            if result := year(value):
                return str(rank) + result
    if result := year(date):
        return '3' + result
    return None


def album_year_key(raw_tags, date, rel):
    """Rank a display year without changing stored dates or album identities."""
    if result := album_tag_year_key(raw_tags, date):
        return result
    # Same closest-directory fallback as source detection; never inspect filenames.
    for part in reversed(PurePosixPath(rel).parts[:-1]):
        for result in re.findall(r'\(([0-9]{4})\)', part):
            if result != '0000':
                return '4' + result
    return None


def album_years(c,ids):
    if not ids: return {}
    c.create_function('album_year_key',3,album_year_key,deterministic=True)
    placeholders=','.join('?'*len(ids))
    return {row['album_id']:(row['year_key'] or '')[1:] for row in c.execute(
        f"SELECT album_id,min(album_year_key(tags,date,rel)) AS year_key FROM tracks WHERE {enabled_library()} AND available=1 AND album_id IN ({placeholders}) GROUP BY album_id",ids)}


def artist_album_ids(scope):
    membership={'primary':'primary_track_artists','appearance':'track_artists','composer':'track_composers'}[scope]
    return f'SELECT t.album_id FROM {membership} m JOIN tracks AS t ON {enabled_library("t")} AND t.id=m.track_id WHERE m.artist_id=? AND t.available=1 AND t.album_id IS NOT NULL'


def listing(c, *, album_id=None, album_ids=None, artist_id=None, artist_scope='primary',
            genre=None, favorite=False, q='', limit=None, offset=0, sort=''):
    orders={'':'albumartist COLLATE NOCASE,album COLLATE NOCASE,id','album':'album COLLATE NOCASE,albumartist COLLATE NOCASE,id',
            'recent':'added_at DESC,albumartist COLLATE NOCASE,album COLLATE NOCASE,id'}
    if sort not in orders: raise ValueError('Invalid album sort')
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
    rows=c.execute(f'SELECT album_id AS id,album,albumartist,date,source,(SELECT max(t.added_at) FROM tracks AS t WHERE {enabled_library("t")} AND t.album_id=tracks.album_id AND t.available=1) AS added_at,(SELECT min(t.added_at) FROM tracks AS t WHERE {enabled_library("t")} AND t.album_id=tracks.album_id) AS first_added_at,max(cover) AS cover,max(bits) AS bits,max(rate) AS rate,min(codec) AS codec,count(*) AS count,sum(duration) AS duration FROM tracks WHERE {enabled_library()} AND '+where+' GROUP BY album_id ORDER BY '+orders[sort]+(' LIMIT ? OFFSET ?' if limit is not None else ''),args+([limit,offset] if limit is not None else [])).fetchall()
    return total,rows

def representatives(c,batch):
    return c.execute('''WITH selected(album_id,albumartist) AS (VALUES '''+','.join('(?,?)' for _ in batch)+f''')
                SELECT t.id,t.album_id,t.artist,t.albumartist,t.tags FROM selected s JOIN tracks AS t ON {enabled_library("t")} AND t.id=(
                    SELECT min(id) FROM tracks WHERE {enabled_library()} AND available=1 AND album_id=s.album_id AND albumartist IS s.albumartist)''',[v for row in batch for v in (row['id'],row['albumartist'])]).fetchall()
