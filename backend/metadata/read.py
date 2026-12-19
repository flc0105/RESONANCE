"""Read models exposed by metadata. Storage records stay inside the domain."""
from backend.metadata import repository
from backend.metadata.contract import visible


def album(c, album_id):
    return visible('album', repository.get_meta(c, album_id))


def track(c, track_id):
    return visible('track', repository.saved(c, track_id))


def tracks(c, rows):
    rows = list(rows)
    overlays = repository.overlays_for(c, rows)
    return {row['id']: visible('track', overlays.get(row['id'], {'meta': {}, 'sources': {}})) for row in rows}


def identifiers_for(c, album_id):
    return repository.identifiers_for(c, album_id)


def all_identifiers(c):
    return repository.all_identifiers(c)
