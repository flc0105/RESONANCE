"""Metadata protection and lifecycle operations for record maintenance."""
from backend.metadata import repository
from backend.metadata.contract import visible


def has_hidden(scope, overlay):
    return overlay != visible(scope, overlay)


def protect_album(c, album_id):
    return has_hidden('album', repository.get_meta(c, album_id))


def track_protected_ids(c, ids):
    overlays = repository.overlays_for(c, [{'id': key} for key in ids])
    return {key for key, overlay in overlays.items() if has_hidden('track', overlay)}


def remove_tracks(c, ids):
    if track_protected_ids(c, ids):
        raise ValueError('记录中存在受保护的元数据')
    for track_id in ids:
        repository.delete_track(c, track_id)


def remove_albums(c, ids):
    if any(protect_album(c, album_id) for album_id in ids):
        raise ValueError('记录中存在受保护的元数据')
    repository.delete_albums(c, ids)
