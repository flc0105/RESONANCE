"""Derived, incrementally refreshed genre memberships. SQLite records all affected albums."""
from backend.library.indexes.genres import repository as repo
from backend.metadata.album import genre_key
from backend.metadata import effective as effective_metadata, track as track_meta


def refresh(c, protected=()):
    """Called in an immediate transaction: dirty membership and query share one snapshot."""
    for (aid,) in repo.dirty_albums(c).fetchall():
        repo.clear_album(c, aid)
        repo.clear_tracks(c, aid)
        rows = repo.album_rows(c, aid).fetchall()
        if rows:
            album = effective_metadata.album(c, aid, rows)
            repo.insert_album(c, [(aid,genre_key(v),v,int(album['sources'].get('genre')!='tag')) for v in album['meta'].get('genre',[])])
            metadata = track_meta.for_rows(c, rows, protected)
            repo.insert_tracks(c, [(r['id'],aid,genre_key(v),v,int(metadata[r['id']]['sources'].get('genre')!='tag')) for r in rows for v in metadata[r['id']]['meta'].get('genre',[])])
        repo.clear_dirty(c, aid)
