"""Plugin-specific read projections; the caller owns the transaction."""

def indexed_release(c, track_id):
    return c.execute('SELECT album_id,album,albumartist FROM tracks WHERE id=? AND available=1', (track_id,)).fetchone()
