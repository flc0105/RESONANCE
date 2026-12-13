"""Derived composer memberships sharing the existing artist identities."""
from backend.metadata import track as track_meta

SCHEMA = '''
CREATE TABLE IF NOT EXISTS track_composers (
    artist_id INTEGER NOT NULL REFERENCES artists(id),
    track_id TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
    PRIMARY KEY(artist_id,track_id)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS ix_track_composers_track ON track_composers(track_id);
CREATE TABLE IF NOT EXISTS composer_dirty(id INTEGER PRIMARY KEY CHECK(id=1));
'''
for table, events in [('tracks', ('INSERT', 'DELETE', 'UPDATE OF tags,codec,available,artist,albumartist')),
                      ('track_meta', ('INSERT', 'DELETE', 'UPDATE OF meta')),
                      ('artists', ('UPDATE OF name',))]:
    for event in events:
        name = event.split()[0].lower()
        when = ''
        if table == 'track_meta' and name == 'update':
            when = " WHEN json_extract(OLD.meta,'$.composer') IS NOT json_extract(NEW.meta,'$.composer')"
        if table == 'tracks' and name == 'update':
            when = ' WHEN OLD.tags IS NOT NEW.tags OR OLD.codec IS NOT NEW.codec OR OLD.available IS NOT NEW.available OR OLD.artist IS NOT NEW.artist OR OLD.albumartist IS NOT NEW.albumartist'
        SCHEMA += f'CREATE TRIGGER IF NOT EXISTS composer_{table}_{name} AFTER {event} ON {table}{when} BEGIN INSERT INTO composer_dirty VALUES(1) ON CONFLICT(id) DO NOTHING; END;\n'


def initialize(c):
    c.executescript('BEGIN IMMEDIATE;\n' + SCHEMA + 'INSERT INTO composer_dirty VALUES(1) ON CONFLICT(id) DO NOTHING; COMMIT;')


def invalidate(c):
    c.execute('INSERT INTO composer_dirty VALUES(1) ON CONFLICT(id) DO NOTHING')


def refresh(c, artists, rules=None):
    """Refresh once after changes; explicit empty overrides stay empty."""
    if not c.execute('SELECT 1 FROM composer_dirty').fetchone():
        return
    rules = rules or artists.rules
    identities = {}
    # Prefer a unique active performer identity with the same normalized name.
    # Exact spelling disambiguates existing distinct artist identities.
    active = set(r[0] for r in c.execute('SELECT artist_id FROM track_artists UNION SELECT artist_id FROM primary_track_artists'))
    for row in c.execute('SELECT id,name FROM artists ORDER BY id'):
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
            performers = [r for r in candidates if r[0] in active]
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
    c.execute('DELETE FROM track_composers')
    cursor = c.execute('SELECT id,tags,codec FROM tracks WHERE available=1 ORDER BY id')
    while rows := cursor.fetchmany(500):
        metadata = track_meta.for_rows(c, rows, rules.protected)
        c.executemany('INSERT INTO track_composers(artist_id,track_id) VALUES(?,?) ON CONFLICT DO NOTHING',
                      ((identity(name), r['id']) for r in rows for name in metadata[r['id']]['meta'].get('composer', [])))
    c.execute('DELETE FROM composer_dirty')
