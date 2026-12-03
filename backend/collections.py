"""User-owned collection data, independent of the read-only file index."""
import math
import uuid


def play_threshold(duration):
    return duration * .9 if 0 < duration <= 30 else 30


class Collections:
    # All user-owned track references share the same cleanup and presence rules.
    TRACK_DATA_TABLES = ('favorites', 'playlist_items', 'play_events', 'lyric_offsets')

    @classmethod
    def personal_track_ids_sql(cls):
        return ' UNION '.join(f'SELECT track_id FROM {table}' for table in cls.TRACK_DATA_TABLES)

    @classmethod
    def remove_track_data(cls, c, ids):
        for start in range(0,len(ids),500):
            batch=ids[start:start+500]; placeholders=','.join('?' for _ in batch)
            for table in cls.TRACK_DATA_TABLES:
                c.execute(f'DELETE FROM {table} WHERE track_id IN ({placeholders})',batch)

    @staticmethod
    def transfer_track_data(c, id, target, offset):
        """Transfer personal references inside the caller’s transaction."""
        c.execute('''INSERT INTO favorites(track_id,added) SELECT ?,added FROM favorites WHERE track_id=?
                     ON CONFLICT(track_id) DO UPDATE SET added=min(favorites.added,excluded.added)''',(target,id))
        c.execute('DELETE FROM favorites WHERE track_id=?',(id,))
        # Preserve the earliest position and item ID within each playlist.
        rows=c.execute('SELECT id,playlist_id FROM playlist_items WHERE track_id IN (?,?) ORDER BY playlist_id,position,id',(id,target)).fetchall()
        seen=set()
        for row in rows:
            if row['playlist_id'] in seen: c.execute('DELETE FROM playlist_items WHERE id=?',(row['id'],))
            else:
                seen.add(row['playlist_id']); c.execute('UPDATE playlist_items SET track_id=? WHERE id=?',(target,row['id']))
        c.execute('UPDATE play_events SET track_id=? WHERE track_id=?',(target,id))
        c.execute('DELETE FROM lyric_offsets WHERE track_id IN (?,?)',(id,target))
        if offset is not None: c.execute('INSERT INTO lyric_offsets(track_id,offset_ms) VALUES(?,?)',(target,offset))

    def __init__(self, library):
        self.library = library
        # No cascading FK to tracks: the scanner uses INSERT OR REPLACE.
        with library.db() as c:
            c.executescript('''
                CREATE TABLE IF NOT EXISTS favorites(track_id TEXT PRIMARY KEY, added TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS play_events(session_id TEXT PRIMARY KEY, track_id TEXT NOT NULL, listened REAL NOT NULL, played_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
                CREATE INDEX IF NOT EXISTS ix_play_events_track ON play_events(track_id);
            ''')

    def state(self):
        with self.library.db() as c:
            return {'favorites':[r[0] for r in c.execute('SELECT track_id FROM favorites ORDER BY added DESC, rowid DESC')],
                    'counts':{r[0]:r[1] for r in c.execute('SELECT track_id,count(*) FROM play_events GROUP BY track_id')}}

    def favorite(self, track_id, enabled):
        if not isinstance(enabled, bool): raise ValueError('favorite must be a boolean')
        with self.library.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if not c.execute('SELECT 1 FROM tracks WHERE id=?',(track_id,)).fetchone(): raise KeyError('Track not found')
            if enabled: c.execute('INSERT OR IGNORE INTO favorites(track_id) VALUES(?)',(track_id,))
            else: c.execute('DELETE FROM favorites WHERE track_id=?',(track_id,))
        return {'id':track_id,'favorite':enabled}

    def record(self, track_id, session_id, listened):
        try:
            key=str(uuid.UUID(session_id))
        except (TypeError, ValueError, AttributeError): raise ValueError('Invalid playback session') from None
        if isinstance(listened,bool) or not isinstance(listened,(int,float)) or not math.isfinite(listened): raise ValueError('Invalid listening time')
        if not isinstance(track_id,str): raise ValueError('Invalid track ID')
        track=self.library.track(track_id)
        duration=track['duration'] or 0
        if duration<=0 or listened<play_threshold(duration) or listened>max(duration*100,86400): raise ValueError('Listening threshold not reached or invalid duration')
        with self.library.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if not c.execute('SELECT 1 FROM tracks WHERE id=?',(track_id,)).fetchone(): raise KeyError('Track not found')
            old=c.execute('SELECT track_id FROM play_events WHERE session_id=?',(key,)).fetchone()
            if old and old[0]!=track_id: raise ValueError('Playback session belongs to another track')
            # A session contributes one play; cumulative updates can arrive out of order.
            c.execute('''INSERT INTO play_events(session_id,track_id,listened) VALUES(?,?,?)
                ON CONFLICT(session_id) DO UPDATE SET listened=max(play_events.listened,excluded.listened)''',(key,track_id,listened))
            count=c.execute('SELECT count(*) FROM play_events WHERE track_id=?',(track_id,)).fetchone()[0]
        return {'id':track_id,'count':count}
