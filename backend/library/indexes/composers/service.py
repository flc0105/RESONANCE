"""Derived composer memberships sharing the existing artist identities."""
from backend.library.artists.rules import name_key
from backend.library.indexes.composers import repository as repo
from backend.library.fields.values import Track
from backend.metadata import read


def refresh(c, artists, rules=None):
    """Refresh identities for the effective composer names."""
    if not repo.dirty(c).fetchone():
        return
    rules = rules or artists.rules
    identities = {}
    # Prefer a unique performer identity with the same normalized name.
    # Exact spelling disambiguates existing distinct artist identities.
    performer_ids = set(r[0] for r in repo.performer_identities(c))
    for row in repo.identities(c):
        identities.setdefault(name_key(row['name']), []).append((row['id'],row['name']))
    resolved = {}
    def identity(name):
        canonical = rules.canonical(name)
        if canonical != name or canonical in rules.aliases.values():
            return artists.ensure(c, canonical)
        name = canonical
        key = name_key(name)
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
        saved = read.tracks(c, rows)
        repo.insert_memberships(c, ((identity(name), row['id']) for row in rows
                                    for name in Track(row, saved[row['id']], protected=rules.protected).get('track.effective.composer') or ()))
    repo.clear_dirty(c)
