"""Derived, incrementally refreshed genre memberships. SQLite records all affected albums."""
from backend.library.indexes.genres import repository as repo
from backend.metadata.album import genre_key
from backend.library.fields.values import Album, Track
from backend.metadata import read as metadata_read


def refresh(c, protected=()):
    """Called in an immediate transaction: dirty membership and query share one snapshot."""
    for (aid,) in repo.dirty_albums(c).fetchall():
        repo.clear_album(c, aid)
        repo.clear_tracks(c, aid)
        rows = repo.album_rows(c, aid).fetchall()
        if rows:
            album = Album(metadata_read.album(c, aid), rows)
            genres = album.resolve('album.effective.genre')
            repo.insert_album(c, [(aid, genre_key(v), v, int(genres.source != 'tag'))
                                  for v in genres.value or ()])
            metadata = metadata_read.tracks(c, rows)
            memberships = []
            for row in rows:
                track = Track(row, metadata[row['id']], album)
                genres = track.resolve('track.effective.genre')
                memberships.extend((row['id'], aid, genre_key(v), v, int(genres.source != 'tag'))
                                   for v in genres.value or ())
            repo.insert_tracks(c, memberships)
        repo.clear_dirty(c, aid)


def membership(c, album):
    """Use the exact spelling attached to each member, before genre-page normalization."""
    refresh(c)
    return repo.membership(album)
