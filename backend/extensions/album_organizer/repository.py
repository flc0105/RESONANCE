"""Plugin-specific read projections; the caller owns the transaction."""
from backend.library.visibility import enabled_library

def indexed_release(c, track_id):
    return c.execute(f'SELECT album_id,album,albumartist FROM tracks WHERE {enabled_library()} AND id=? AND available=1', (track_id,)).fetchone()
