"""Metadata protection and opaque snapshots for record maintenance."""
from backend.core.identity import ident
from backend.metadata import repository
from backend.metadata.contract import visible


def has_hidden(scope, overlay):
    return overlay != visible(scope, overlay)


def protect_album(c, album_id):
    return has_hidden('album', repository.get_meta(c, album_id))


def track_protected_ids(c, ids):
    overlays = repository.overlays_for(c, [{'id': key} for key in ids])
    return {key for key, overlay in overlays.items() if has_hidden('track', overlay)}


def track_snapshot(c, ids):
    overlays = repository.overlays_for(c, [{'id': key} for key in ids])
    return ident(sorted(overlays.items()))


def album_snapshot(c, ids):
    return ident([[key, repository.get_meta(c, key)] for key in ids])


def album_transfer_snapshot(c, ids):
    from backend.collections.favorites import repository as favorites_repo
    return ident([[key, repository.get_meta(c, key), repository.identifiers_for(c, key),
                   favorites_repo.album_favorite(c,key)] for key in ids])


def track_owner_ids():
    return 'SELECT track_id FROM track_meta'


def album_owner_ids():
    return """SELECT album_id FROM album_meta WHERE EXISTS(SELECT 1 FROM json_each(meta))
        OR EXISTS(SELECT 1 FROM json_each(sources))"""


def remove_tracks(c, ids):
    if track_protected_ids(c, ids):
        raise ValueError('记录中存在受保护的元数据')
    for track_id in ids:
        repository.delete_track(c, track_id)


def remove_albums(c, ids):
    if any(protect_album(c, album_id) for album_id in ids):
        raise ValueError('记录中存在受保护的元数据')
    repository.delete_albums(c, ids)


def orphan_album_ids(c):
    return repository.orphan_album_ids(c)
