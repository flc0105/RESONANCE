"""Shared artist-aware literal metadata search predicate."""
from backend.core.text import norm

def metadata_search_filter(artists,c,q):
    artists.register_search(c,norm(q.strip() or q),norm)
    primary=artists.member_match('primary_track_artists')
    performer=artists.member_match('track_artists')
    return f"(search LIKE ? ESCAPE '\\' OR {primary} OR {performer})", '%'+norm(q).replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
