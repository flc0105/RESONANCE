"""Cross-domain discovery queries."""
from backend.library.tracks.repository import RELATED_COUNT, track_order

def genre_tracks(c, key, sort, limit, offset):
    where = 'available=1 AND id IN (SELECT track_id FROM track_genres WHERE genre_key=?)'
    return c.execute('SELECT tracks.*, '+RELATED_COUNT+' FROM tracks WHERE '+where+' ORDER BY '+track_order(sort)+' LIMIT ? OFFSET ?', (key,limit,offset)).fetchall()


def stats(c):
    return c.execute('SELECT count(*) AS tracks,(SELECT count(*) FROM albums WHERE added_at IS NOT NULL) AS albums,sum(duration) AS duration FROM tracks WHERE available=1').fetchone()


def created_at(c):
    return c.execute('SELECT created_at FROM library WHERE id=1').fetchone()[0]


def sources(c):
    return c.execute('SELECT source AS name,count(*) AS count,max(cover) AS cover FROM tracks WHERE available=1 GROUP BY source ORDER BY source COLLATE NOCASE')
