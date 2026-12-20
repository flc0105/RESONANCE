"""Derived index schema and initialization."""

from backend.metadata.schema import field_change_triggers

SCHEMA = '''
CREATE TABLE IF NOT EXISTS track_composers (
    artist_id INTEGER NOT NULL REFERENCES artists(id),
    track_id TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
    PRIMARY KEY(artist_id,track_id)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS ix_track_composers_track ON track_composers(track_id);
CREATE TABLE IF NOT EXISTS composer_dirty(id INTEGER PRIMARY KEY CHECK(id=1));
'''
for table, events in [('tracks', ('INSERT', 'DELETE', 'UPDATE OF tags,codec,available,artist,albumartist')),
                      ('artists', ('UPDATE OF name',))]:
    for event in events:
        name = event.split()[0].lower()
        when = ''
        if table == 'tracks' and name == 'update':
            when = ' WHEN OLD.tags IS NOT NEW.tags OR OLD.codec IS NOT NEW.codec OR OLD.available IS NOT NEW.available OR OLD.artist IS NOT NEW.artist OR OLD.albumartist IS NOT NEW.albumartist'
        SCHEMA += f'CREATE TRIGGER IF NOT EXISTS composer_{table}_{name} AFTER {event} ON {table}{when} BEGIN INSERT INTO composer_dirty VALUES(1) ON CONFLICT(id) DO NOTHING; END;\n'

# Replace triggers left by the old standalone-composer index on upgrade.
SCHEMA += field_change_triggers('composer', 'track', 'credits', lambda _:
    'INSERT INTO composer_dirty VALUES(1) ON CONFLICT(id) DO NOTHING')
_OBSOLETE_TRIGGERS = ''.join(f'DROP TRIGGER IF EXISTS composer_track_meta_{event};\n'
                             for event in ('insert', 'update', 'delete'))


def initialize(c):
    c.executescript('BEGIN IMMEDIATE;\n' + _OBSOLETE_TRIGGERS + SCHEMA + 'INSERT INTO composer_dirty VALUES(1) ON CONFLICT(id) DO NOTHING; COMMIT;')

