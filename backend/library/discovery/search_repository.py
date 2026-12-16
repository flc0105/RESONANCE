"""Rank and paginate matching IDs before the service projects public results."""
from backend.library.visibility import enabled_library
from backend.library.search_filter import member_match
from backend.library.tracks.repository import RELATED_COUNT

def artists(c, limit, offset):
    # Match and paginate IDs first; only aggregate and decorate visible cards.
    where = f'''artist_search_rank(a.name)<5 AND EXISTS (
        SELECT 1 FROM primary_track_artists m JOIN tracks AS t ON {enabled_library("t")} AND t.id=m.track_id
        WHERE m.artist_id=a.id AND t.available=1
        UNION ALL
        SELECT 1 FROM track_artists m JOIN tracks AS t ON {enabled_library("t")} AND t.id=m.track_id
        WHERE m.artist_id=a.id AND t.available=1)'''
    total = c.execute('SELECT count(*) FROM artists a WHERE '+where).fetchone()[0]
    ids = [r[0] for r in c.execute('SELECT a.id FROM artists a WHERE '+where+
        ' ORDER BY artist_search_rank(a.name),a.name COLLATE NOCASE,a.name,a.id LIMIT ? OFFSET ?', (limit, offset))]
    return total, ids


def albums(c, limit, offset):
    primary = member_match('primary_track_artists')
    # Establish matching release IDs first. The existing album aggregator then
    # receives ALL available tracks of each selected release, including nonmatches.
    ranked = f'''WITH ranked AS (
        SELECT album_id,albumartist,album,min(search_rank(album),
            CASE WHEN search_rank(albumartist)<5 OR {primary} THEN 3 ELSE 5 END) AS rank
        FROM tracks WHERE {enabled_library()} AND available=1 AND album_id IS NOT NULL),
        matched AS (SELECT album_id,min(rank) AS rank,min(albumartist) AS artist_order,
            min(album) AS album_order FROM ranked WHERE rank<5 GROUP BY album_id)'''
    total = c.execute(ranked+' SELECT count(*) FROM matched').fetchone()[0]
    ids = [row[0] for row in c.execute(ranked+''' SELECT album_id FROM matched
        ORDER BY rank,artist_order COLLATE NOCASE,album_order COLLATE NOCASE,album_id LIMIT ? OFFSET ?''', (limit, offset))]
    return total, ids


def tracks(c, limit, offset):
    primary = member_match('primary_track_artists')
    performer = member_match('track_artists')
    ranked = f'''WITH ranked AS (SELECT id,min(search_rank(title),
        CASE WHEN min(search_rank(artist),search_rank(album),search_rank(albumartist))<5
            OR {primary} OR {performer} THEN 3 ELSE 5 END,
        CASE WHEN search_rank(search)<5 THEN 4 ELSE 5 END) AS rank
        FROM tracks WHERE {enabled_library()} AND available=1)'''
    total = c.execute(ranked+' SELECT count(*) FROM ranked WHERE rank<5').fetchone()[0]
    rows = c.execute(ranked+' SELECT tracks.*, '+RELATED_COUNT+f'''
        FROM ranked JOIN tracks ON {enabled_library()} AND tracks.id=ranked.id WHERE rank<5
        ORDER BY rank,albumartist COLLATE NOCASE,album COLLATE NOCASE,disc,track,rel,tracks.id
        LIMIT ? OFFSET ?''', (limit, offset)).fetchall()
    return total, rows
