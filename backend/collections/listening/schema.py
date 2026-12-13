"""Listening tables and legacy counted-at upgrade."""
LISTENING_SCHEMA = '''                CREATE TABLE IF NOT EXISTS play_events(session_id TEXT PRIMARY KEY, track_id TEXT NOT NULL, listened REAL NOT NULL, played_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, counted_at REAL);
                CREATE INDEX IF NOT EXISTS ix_play_events_track ON play_events(track_id);
                CREATE TABLE IF NOT EXISTS listening_segments(
                    session_id TEXT NOT NULL REFERENCES play_events(session_id) ON DELETE CASCADE,
                    segment_id TEXT NOT NULL, started_at REAL NOT NULL, ended_at REAL NOT NULL,
                    seconds REAL NOT NULL, PRIMARY KEY(session_id,segment_id));
                CREATE INDEX IF NOT EXISTS ix_listening_segments_end ON listening_segments(ended_at);
            '''

def upgrade(c):
    # Existing events already passed the old threshold. Their actual intervals
    # are unknown: preserve the recorded amount at its original timestamp.
    c.execute('BEGIN IMMEDIATE')
    if 'counted_at' not in {r['name'] for r in c.execute('PRAGMA table_info(play_events)')}:
        c.execute('ALTER TABLE play_events ADD COLUMN counted_at REAL')
        c.execute("UPDATE play_events SET counted_at=CAST(strftime('%s',played_at) AS REAL)")
        c.execute('''INSERT INTO listening_segments(session_id,segment_id,started_at,ended_at,seconds)
            SELECT session_id,session_id,counted_at,counted_at,listened FROM play_events''')
    c.execute('CREATE INDEX IF NOT EXISTS ix_play_events_counted ON play_events(counted_at)')
