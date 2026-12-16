"""Canonical listening tables and indexes."""
LISTENING_SCHEMA = '''                CREATE TABLE IF NOT EXISTS play_events(session_id TEXT PRIMARY KEY, track_id TEXT NOT NULL, listened REAL NOT NULL, played_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, counted_at REAL);
                CREATE INDEX IF NOT EXISTS ix_play_events_track ON play_events(track_id);
                CREATE INDEX IF NOT EXISTS ix_play_events_counted ON play_events(counted_at);
                CREATE TABLE IF NOT EXISTS listening_segments(
                    session_id TEXT NOT NULL REFERENCES play_events(session_id) ON DELETE CASCADE,
                    segment_id TEXT NOT NULL, started_at REAL NOT NULL, ended_at REAL NOT NULL,
                    seconds REAL NOT NULL, PRIMARY KEY(session_id,segment_id));
                CREATE INDEX IF NOT EXISTS ix_listening_segments_end ON listening_segments(ended_at);
            '''
