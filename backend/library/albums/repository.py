"""Album read models and indexed year ranking."""
import json,re
from pathlib import PurePosixPath
from backend.core.text import norm

def album_year_key(raw_tags, date, rel):
    """Rank a display year without changing stored dates or album identities."""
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
        f"SELECT album_id,min(album_year_key(tags,date,rel)) AS year_key FROM tracks WHERE available=1 AND album_id IN ({placeholders}) GROUP BY album_id",ids)}


def count(c,where,args):
    return c.execute('SELECT count(DISTINCT album_id) FROM tracks WHERE '+where,args).fetchone()[0]

def page(c,where,args,orders,sort,limit,offset):
    return c.execute('SELECT album_id AS id,album,albumartist,date,source,(SELECT a.added_at FROM albums a WHERE a.id=tracks.album_id) AS added_at,(SELECT a.first_added_at FROM albums a WHERE a.id=tracks.album_id) AS first_added_at,max(cover) AS cover,max(bits) AS bits,max(rate) AS rate,min(codec) AS codec,count(*) AS count,sum(duration) AS duration FROM tracks WHERE '+where+' GROUP BY album_id ORDER BY '+orders[sort]+(' LIMIT ? OFFSET ?' if limit is not None else ''),args+([limit,offset] if limit is not None else [])).fetchall()

def representatives(c,batch):
    return c.execute('''WITH selected(album_id,albumartist) AS (VALUES '''+','.join('(?,?)' for _ in batch)+''')
                SELECT t.id,t.album_id,t.artist,t.albumartist,t.tags FROM selected s JOIN tracks t ON t.id=(
                    SELECT min(id) FROM tracks WHERE available=1 AND album_id=s.album_id AND albumartist IS s.albumartist)''',[v for row in batch for v in (row['id'],row['albumartist'])]).fetchall()


def indexed_album_ids(c):
    return [r[0] for r in c.execute('SELECT album_id FROM tracks WHERE available=1 AND album_id IS NOT NULL GROUP BY album_id ORDER BY min(albumartist) COLLATE NOCASE,min(album) COLLATE NOCASE,album_id')]
