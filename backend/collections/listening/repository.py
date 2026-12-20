"""Listening persistence; caller owns the transaction."""
from backend.library.visibility import enabled_library
from backend.collections.listening.contract import counted_event_sql

def counts(c):
    return {r[0]:r[1] for r in c.execute(f'SELECT e.track_id,count(*) FROM play_events e JOIN tracks AS t ON {enabled_library("t")} AND t.id=e.track_id WHERE {counted_event_sql("e")} GROUP BY e.track_id')}

def track(c,track_id):
    # Listening facts can arrive after a library was disabled or removed.
    return c.execute('SELECT duration FROM tracks WHERE id=?',(track_id,)).fetchone()

def session(c,key):
    return c.execute('SELECT track_id,counted_at FROM play_events WHERE session_id=?',(key,)).fetchone()

def insert_session(c,key,track_id):
    return c.execute('INSERT OR IGNORE INTO play_events(session_id,track_id,listened) VALUES(?,?,0)',(key,track_id))

def segment(c,row):
    return c.execute('SELECT started_at,ended_at,seconds FROM listening_segments WHERE session_id=? AND segment_id=?',row[:2]).fetchone()

def insert_segment(c,row):
    return c.execute('INSERT OR IGNORE INTO listening_segments VALUES(?,?,?,?,?)',row)

def segments(c,key):
    return c.execute('SELECT started_at,ended_at,seconds FROM listening_segments WHERE session_id=? ORDER BY started_at,ended_at,segment_id',(key,))

def update_session(c,total,played_at,counted_at,key):
    return c.execute('UPDATE play_events SET listened=?,played_at=?,counted_at=? WHERE session_id=?',(total,played_at,counted_at,key))

def count(c,track_id):
    return c.execute(f'SELECT count(*) FROM play_events e WHERE e.track_id=? AND {counted_event_sql("e")}',(track_id,)).fetchone()[0]

def transfer_track(c,id,target):
    return c.execute('UPDATE play_events SET track_id=? WHERE track_id=?',(target,id))


def track_summary(c, track_id):
    row = c.execute(f'''SELECT
        COALESCE(SUM(CASE WHEN {counted_event_sql("e")} THEN 1 ELSE 0 END),0) AS plays,
        COALESCE(SUM(e.listened),0) AS listened_seconds
        FROM play_events e WHERE e.track_id=?''', (track_id,)).fetchone()
    return dict(row)
