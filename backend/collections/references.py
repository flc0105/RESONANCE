"""Cross-domain atomic personal-reference transfer."""
from backend.media import lyric_repository
from backend.collections.favorites import repository as favorites
from backend.collections.listening import repository as listening
from backend.collections.playlists.service import transfer_track_references

def transfer_track_data(c, id, target, offset):
    """Transfer personal references inside the caller’s transaction."""
    favorites.transfer_track(c,id,target)
    transfer_track_references(c, id, target)
    listening.transfer_track(c,id,target)
    lyric_repository.transfer_offset(c, id, target, offset)
