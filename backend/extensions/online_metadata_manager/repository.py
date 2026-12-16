"""Plugin-specific read projections; the caller owns the transaction."""
from backend.library.visibility import enabled_library

def metadata_context_rows(c, album_id):
    return c.execute(f"SELECT id,source,albumartist,album,title,artist,date,disc,track,duration,codec,bits,rate,channels,bitrate,tags FROM tracks WHERE {enabled_library()} AND album_id=? AND available=1 ORDER BY disc,track,rel",(album_id,)).fetchall()

def hidden_album(c, album_id):
    return c.execute(f'SELECT 1 FROM tracks WHERE album_id=? AND NOT ({enabled_library()}) LIMIT 1',(album_id,)).fetchone() and not c.execute(f'SELECT 1 FROM tracks WHERE album_id=? AND {enabled_library()} LIMIT 1',(album_id,)).fetchone()

def stored_release(c, album_id):
    return c.execute(f'SELECT albumartist,album FROM tracks WHERE {enabled_library()} AND album_id=? LIMIT 1',(album_id,)).fetchone()

def indexed_album_ids(c):
    return [r[0] for r in c.execute(f'SELECT album_id FROM tracks WHERE {enabled_library()} AND available=1 AND album_id IS NOT NULL GROUP BY album_id ORDER BY min(albumartist) COLLATE NOCASE,min(album) COLLATE NOCASE,album_id')]
