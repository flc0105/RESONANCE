"""User lyric offset table."""
LYRIC_SCHEMA = '''
            CREATE TABLE IF NOT EXISTS lyric_offsets(track_id TEXT PRIMARY KEY, offset_ms INTEGER NOT NULL);
            '''
