"""Cross-domain discovery queries."""
from backend.library.visibility import enabled_library
from backend.library.tracks.repository import RELATED_COUNT, track_order

def genre_tracks(c, key, sort, limit, offset):
    where = 'available=1 AND id IN (SELECT track_id FROM track_genres WHERE genre_key=?)'
    return c.execute('SELECT tracks.*, '+RELATED_COUNT+f' FROM tracks WHERE {enabled_library()} AND '+where+' ORDER BY '+track_order(sort)+' LIMIT ? OFFSET ?', (key,limit,offset)).fetchall()


def stats(c):
    return c.execute(f'SELECT count(*) AS tracks,count(DISTINCT album_id) AS albums,sum(duration) AS duration,coalesce(sum(size),0) AS size FROM tracks WHERE {enabled_library()} AND available=1').fetchone()




def sources(c):
    return c.execute(f'SELECT source AS name,count(*) AS count,max(cover) AS cover FROM tracks WHERE {enabled_library()} AND available=1 GROUP BY source ORDER BY source COLLATE NOCASE')
