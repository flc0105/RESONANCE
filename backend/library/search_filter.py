"""Shared artist-aware literal metadata search predicate."""
from backend.library.artists import repository as artist_repo
from backend.core.text import norm

def metadata_search_filter(artists,c,q):
    artists.register_search(c,norm(q.strip() or q),norm)
    primary=artist_repo.member_match('primary_track_artists')
    performer=artist_repo.member_match('track_artists')
    return f"(search LIKE ? ESCAPE '\\' OR {primary} OR {performer})", '%'+norm(q).replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
