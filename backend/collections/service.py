"""User-owned collection data, independent of the read-only file index."""
import math
import uuid
from datetime import datetime, timezone
import time


def play_threshold(duration):
    return duration * .9 if 0 < duration <= 30 else 30


class Collections:
    # All user-owned track references share the same cleanup and presence rules.
    TRACK_DATA_TABLES = ('favorites', 'playlist_items', 'play_events', 'lyric_offsets', 'track_meta')

    @classmethod
    def personal_track_ids_sql(cls):
        return ' UNION '.join(f'SELECT track_id FROM {table}' for table in cls.TRACK_DATA_TABLES)

    @classmethod
    def unavailable_personal_ids_sql(cls):
        # Album data also matters for a fully unavailable release.
        return cls.personal_track_ids_sql()+''' UNION SELECT t.id FROM tracks t
            WHERE t.available=0 AND NOT EXISTS(SELECT 1 FROM tracks live WHERE live.album_id=t.album_id AND live.available=1)
            AND (EXISTS(SELECT 1 FROM album_meta a WHERE a.album_id=t.album_id)
                 OR EXISTS(SELECT 1 FROM album_favorites f WHERE f.album_id=t.album_id))'''

    @classmethod
    def track_data_snapshot(cls, c, ids):
        result = []
        for start in range(0,len(ids),500):
            batch=ids[start:start+500]; placeholders=','.join('?' for _ in batch)
            for table in cls.TRACK_DATA_TABLES:
                rows=[tuple(r) for r in c.execute(f'SELECT * FROM {table} WHERE track_id IN ({placeholders})',batch)]
                result.append((table,sorted(rows,key=repr)))
            rows=[tuple(r) for r in c.execute(f'SELECT s.* FROM listening_segments s JOIN play_events e ON e.session_id=s.session_id WHERE e.track_id IN ({placeholders})',batch)]
            result.append(('listening_segments',sorted(rows,key=repr)))
        return result

    @staticmethod
    def album_favorite(c, album_id):
        row=c.execute('SELECT added FROM album_favorites WHERE album_id=?',(album_id,)).fetchone()
        return row[0] if row else None

    @staticmethod
    def remove_album_data(c, album_ids):
        c.executemany('DELETE FROM album_favorites WHERE album_id=?',((i,) for i in album_ids))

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
        with library.database.connect() as c:
            c.executescript('''
                CREATE TABLE IF NOT EXISTS favorites(track_id TEXT PRIMARY KEY, added TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS album_favorites(album_id TEXT PRIMARY KEY NOT NULL, added TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS play_events(session_id TEXT PRIMARY KEY, track_id TEXT NOT NULL, listened REAL NOT NULL, played_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, counted_at REAL);
                CREATE INDEX IF NOT EXISTS ix_play_events_track ON play_events(track_id);
                CREATE TABLE IF NOT EXISTS listening_segments(
                    session_id TEXT NOT NULL REFERENCES play_events(session_id) ON DELETE CASCADE,
                    segment_id TEXT NOT NULL, started_at REAL NOT NULL, ended_at REAL NOT NULL,
                    seconds REAL NOT NULL, PRIMARY KEY(session_id,segment_id));
                CREATE INDEX IF NOT EXISTS ix_listening_segments_end ON listening_segments(ended_at);
            ''')
            # Existing events already passed the old threshold. Their actual intervals
            # are unknown: preserve the recorded amount at its original timestamp.
            c.execute('BEGIN IMMEDIATE')
            if 'counted_at' not in {r['name'] for r in c.execute('PRAGMA table_info(play_events)')}:
                c.execute('ALTER TABLE play_events ADD COLUMN counted_at REAL')
                c.execute("UPDATE play_events SET counted_at=CAST(strftime('%s',played_at) AS REAL)")
                c.execute('''INSERT INTO listening_segments(session_id,segment_id,started_at,ended_at,seconds)
                    SELECT session_id,session_id,counted_at,counted_at,listened FROM play_events''')
            c.execute('CREATE INDEX IF NOT EXISTS ix_play_events_counted ON play_events(counted_at)')

    def state(self):
        with self.library.database.connect() as c:
            return {'favorites':[r[0] for r in c.execute('SELECT track_id FROM favorites ORDER BY added DESC, rowid DESC')],
                    'album_favorites':[r[0] for r in c.execute('SELECT album_id FROM album_favorites ORDER BY added DESC, rowid DESC')],
                    'counts':{r[0]:r[1] for r in c.execute('SELECT track_id,count(*) FROM play_events WHERE counted_at IS NOT NULL GROUP BY track_id')}}

    @staticmethod
    def insert_favorites(c, ids):
        return c.executemany('INSERT OR IGNORE INTO favorites(track_id) VALUES(?)', ((t,) for t in ids)).rowcount

    def favorite(self, track_id, enabled):
        if not isinstance(enabled, bool): raise ValueError('favorite must be a boolean')
        with self.library.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            if not c.execute('SELECT 1 FROM tracks WHERE id=?',(track_id,)).fetchone(): raise KeyError('Track not found')
            if enabled: self.insert_favorites(c,(track_id,))
            else: c.execute('DELETE FROM favorites WHERE track_id=?',(track_id,))
        return {'id':track_id,'favorite':enabled}

    def favorite_album(self, album_id, enabled):
        if not isinstance(enabled, bool): raise ValueError('favorite must be a boolean')
        with self.library.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            if not c.execute('SELECT 1 FROM albums WHERE id=?',(album_id,)).fetchone(): raise KeyError('Album not found')
            if enabled: c.execute('INSERT INTO album_favorites(album_id) VALUES(?) ON CONFLICT(album_id) DO NOTHING',(album_id,))
            else: c.execute('DELETE FROM album_favorites WHERE album_id=?',(album_id,))
        return {'id':album_id,'favorite':enabled}

    @staticmethod
    def transfer_album_favorites(c, moves):
        for old, target in moves.items():
            c.execute('''INSERT INTO album_favorites(album_id,added) SELECT ?,added FROM album_favorites WHERE album_id=?
                         ON CONFLICT(album_id) DO UPDATE SET added=min(album_favorites.added,excluded.added)''',(target,old))
            c.execute('DELETE FROM album_favorites WHERE album_id=?',(old,))

    def record(self, track_id, session_id, segments):
        try:
            key=str(uuid.UUID(session_id))
        except (TypeError, ValueError, AttributeError): raise ValueError('Invalid playback session') from None
        if not isinstance(track_id,str): raise ValueError('Invalid track ID')
        if not isinstance(segments,list) or not 1 <= len(segments) <= 256: raise ValueError('Invalid listening segments')
        validated=[]
        for segment in segments:
            try:
                sid=str(uuid.UUID(segment['id']))
                start,end,seconds=(segment[k] for k in ('start','end','seconds'))
            except (KeyError, TypeError, ValueError, AttributeError): raise ValueError('Invalid listening segment') from None
            if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in (start,end,seconds)):
                raise ValueError('Invalid listening segment')
            if not 0 < start < end <= time.time()+300 or not 0 < seconds <= (end-start)*16+.5 or end-start>86400:
                raise ValueError('Invalid listening interval')
            validated.append((key,sid,start,end,seconds))
        with self.library.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            track=c.execute('SELECT duration FROM tracks WHERE id=?',(track_id,)).fetchone()
            if not track: raise KeyError('Track not found')
            old=c.execute('SELECT track_id,counted_at FROM play_events WHERE session_id=?',(key,)).fetchone()
            if old and old['track_id']!=track_id: raise ValueError('Playback session belongs to another track')
            c.execute('INSERT OR IGNORE INTO play_events(session_id,track_id,listened) VALUES(?,?,0)',(key,track_id))
            for row in validated:
                previous=c.execute('SELECT started_at,ended_at,seconds FROM listening_segments WHERE session_id=? AND segment_id=?',row[:2]).fetchone()
                if previous and tuple(previous)!=row[2:]: raise ValueError('Conflicting listening segment')
                c.execute('INSERT OR IGNORE INTO listening_segments VALUES(?,?,?,?,?)',row)
            # Derive the first threshold crossing from actual intervals, even when
            # delivery is delayed or out of order. A session can count only once.
            total=0.0; counted_at=None; last=0.0
            threshold=play_threshold(track['duration'] or 0)
            for row in c.execute('SELECT started_at,ended_at,seconds FROM listening_segments WHERE session_id=? ORDER BY started_at,ended_at,segment_id',(key,)):
                start,end,seconds=row
                if counted_at is None and (track['duration'] or 0)>0 and total+seconds>=threshold:
                    counted_at=start+(end-start)*max(0,threshold-total)/seconds
                total+=seconds;last=max(last,end)
            if old and old['counted_at'] is not None:
                counted_at=min(old['counted_at'],counted_at) if counted_at is not None else old['counted_at']
            played_at=datetime.fromtimestamp(last,timezone.utc).strftime('%Y-%m-%d %H:%M:%S.%f')[:23]
            c.execute('UPDATE play_events SET listened=?,played_at=?,counted_at=? WHERE session_id=?',(total,played_at,counted_at,key))
            count=c.execute('SELECT count(*) FROM play_events WHERE track_id=? AND counted_at IS NOT NULL',(track_id,)).fetchone()[0]
        return {'id':track_id,'count':count}
