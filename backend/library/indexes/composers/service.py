"""Derived composer memberships sharing the existing artist identities."""
from backend.library.indexes.composers import repository as repo
from backend.metadata import track as track_meta


def refresh(c, artists, rules=None):
    """Refresh once after changes; explicit empty overrides stay empty."""
    if not repo.dirty(c).fetchone():
        return
    rules = rules or artists.rules
    identities = {}
    # Prefer a unique performer identity with the same normalized name.
    # Exact spelling disambiguates existing distinct artist identities.
    performer_ids = set(r[0] for r in repo.performer_identities(c))
    for row in repo.identities(c):
        identities.setdefault(track_meta.name_key(row['name']), []).append((row['id'],row['name']))
    resolved = {}
    def identity(name):
        canonical = rules.canonical(name)
        if canonical != name or canonical in rules.aliases.values():
            return artists.ensure(c, canonical)
        name = canonical
        key = track_meta.name_key(name)
        if key not in resolved:
            candidates = identities.get(key, [])
            performers = [r for r in candidates if r[0] in performer_ids]
            exact = next((r for r in candidates if r[1]==name), None)
            if len(performers)==1:
                chosen = performers[0][0]
            elif exact:
                chosen = exact[0]
            elif len(candidates)==1:
                chosen = candidates[0][0]
            else:
                chosen = artists.ensure(c, name)
            resolved[key] = chosen
        return resolved[key]
    repo.clear_memberships(c)
    cursor = repo.track_cursor(c)
    while rows := cursor.fetchmany(500):
        metadata = track_meta.for_rows(c, rows, rules.protected)
        repo.insert_memberships(c, ((identity(name), r['id']) for r in rows for name in metadata[r['id']]['meta'].get('composer', [])))
    repo.clear_dirty(c)
