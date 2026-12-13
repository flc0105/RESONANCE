"""Plugin-specific read projections; the caller owns the transaction."""

def metadata_context_rows(c, album_id):
    return c.execute("SELECT id,source,albumartist,album,title,artist,date,disc,track,duration,codec,bits,rate,channels,bitrate,tags FROM tracks WHERE album_id=? AND available=1 ORDER BY disc,track,rel",(album_id,)).fetchall()

def stored_release(c, album_id):
    return c.execute('SELECT albumartist,album FROM tracks WHERE album_id=? LIMIT 1',(album_id,)).fetchone()

def indexed_album_ids(c):
    return [r[0] for r in c.execute('SELECT album_id FROM tracks WHERE available=1 AND album_id IS NOT NULL GROUP BY album_id ORDER BY min(albumartist) COLLATE NOCASE,min(album) COLLATE NOCASE,album_id')]
