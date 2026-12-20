"""Contract-driven transfer of user-owned track and album data."""
from backend.library import data_contract
from backend.collections.favorites import repository as favorites
from backend.collections.playlists.service import transfer_track_references
from backend.collections.listening import repository as listening
from backend.media import lyric_repository


def _transfer_track_favorite(c, source, target, offset, metadata_choice):
    favorites.transfer_track(c, source, target)


def _transfer_playlist_membership(c, source, target, offset, metadata_choice):
    transfer_track_references(c, source, target)


def _transfer_listening_history(c, source, target, offset, metadata_choice):
    listening.transfer_track(c, source, target)


def _transfer_lyric_offset(c, source, target, offset, metadata_choice):
    lyric_repository.transfer_offset(c, source, target, offset)


def _transfer_track_metadata(c, source, target, offset, metadata_choice):
    from backend.metadata.track import transfer as transfer_metadata
    transfer_metadata(c, source, target, metadata_choice)


_TRACK_TRANSFER = {
    'favorite': _transfer_track_favorite,
    'playlist': _transfer_playlist_membership,
    'listening': _transfer_listening_history,
    'lyric_offset': _transfer_lyric_offset,
    'track_metadata': _transfer_track_metadata,
}


def transfer_track_data(c, id, target, offset, metadata_choice=None):
    for source in data_contract.personal_sources('track'):
        action = data_contract.transfer_action(source)
        handler = _TRACK_TRANSFER.get(action)
        if handler is None:
            raise RuntimeError(f'Unsupported track transfer action: {action}')
        handler(c, id, target, offset, metadata_choice)


def _transfer_album_favorite(c, source, target, metadata_choice):
    favorites.transfer_album_favorites(c, {source: target})


def _transfer_album_metadata(c, source, target, metadata_choice):
    from backend.metadata.album import transfer as transfer_metadata
    transfer_metadata(c, source, target, metadata_choice)


_ALBUM_TRANSFER = {
    'album_favorite': _transfer_album_favorite,
    'album_identity': _transfer_album_metadata,
}


def transfer_album_data(c, source, target, metadata_choice=None):
    for item in data_contract.personal_sources('album'):
        action = data_contract.transfer_action(item)
        handler = _ALBUM_TRANSFER.get(action)
        if handler is None:
            raise RuntimeError(f'Unsupported album transfer action: {action}')
        handler(c, source, target, metadata_choice)


def relocate_album_data(c, moves):
    '''Resolve complete album moves and transfer contract-owned relationships.'''
    moved = {}
    for item in data_contract.personal_sources('album'):
        action = data_contract.transfer_action(item)
        if action == 'album_identity':
            from backend.metadata.album import relocate_meta
            moved = relocate_meta(c, moves)
        elif action == 'album_favorite':
            favorites.transfer_album_favorites(c, moved)
        else:
            raise RuntimeError(f'Unsupported album relocation action: {action}')
    return moved
