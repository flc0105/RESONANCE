"""Shared artist-aware literal metadata search predicate."""
from backend.core.text import norm

def member_match(table):
    # Membership table names are internal constants at the call sites.
    return f'''EXISTS (SELECT 1 FROM {table} m JOIN artists a ON a.id=m.artist_id
        WHERE m.track_id=tracks.id AND artist_search_rank(a.name)<5)'''

def metadata_search_filter(q):
    primary=member_match('primary_track_artists')
    performer=member_match('track_artists')
    return f"(search LIKE ? ESCAPE '\\' OR {primary} OR {performer})", '%'+norm(q).replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
