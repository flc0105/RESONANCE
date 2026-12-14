"""Artist identity and membership tables."""
ARTIST_SCHEMA = '''
                CREATE TABLE IF NOT EXISTS artists (
                    id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE,
                    pinned INTEGER NOT NULL DEFAULT 0,
                    artwork_key TEXT, extension TEXT, filename TEXT);
                CREATE TABLE IF NOT EXISTS artist_identity_sequence (
                    id INTEGER PRIMARY KEY CHECK(id=1), last_id INTEGER NOT NULL);
                INSERT OR IGNORE INTO artist_identity_sequence(id,last_id) VALUES(1,0);
                CREATE TABLE IF NOT EXISTS composer_pins (
                    artist_id INTEGER PRIMARY KEY REFERENCES artists(id) ON DELETE CASCADE);
                CREATE TABLE IF NOT EXISTS track_artists (
                    artist_id INTEGER NOT NULL REFERENCES artists(id),
                    track_id TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
                    PRIMARY KEY(artist_id, track_id)) WITHOUT ROWID;
                CREATE INDEX IF NOT EXISTS ix_track_artists_track ON track_artists(track_id);
                CREATE TABLE IF NOT EXISTS primary_track_artists (
                    artist_id INTEGER NOT NULL REFERENCES artists(id),
                    track_id TEXT NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
                    PRIMARY KEY(artist_id, track_id)) WITHOUT ROWID;
                CREATE INDEX IF NOT EXISTS ix_primary_track_artists_track ON primary_track_artists(track_id);
                CREATE INDEX IF NOT EXISTS ix_artists_artwork ON artists(artwork_key);
            '''

def initialize(c):
    c.executescript(ARTIST_SCHEMA)


def initialize_presentation(c):
    c.execute("""CREATE TABLE IF NOT EXISTS artist_presentation (
                artist_id INTEGER PRIMARY KEY REFERENCES artists(id) ON DELETE CASCADE,
                mode TEXT NOT NULL, x REAL NOT NULL, y REAL NOT NULL,
                blur REAL NOT NULL, artwork_key TEXT)""")
