"""Listening persistence; caller owns the transaction."""

def counts(c):
    return {r[0]:r[1] for r in c.execute('SELECT track_id,count(*) FROM play_events WHERE counted_at IS NOT NULL GROUP BY track_id')}

def track(c,track_id):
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
    return c.execute('SELECT count(*) FROM play_events WHERE track_id=? AND counted_at IS NOT NULL',(track_id,)).fetchone()[0]

def transfer_track(c,id,target):
    return c.execute('UPDATE play_events SET track_id=? WHERE track_id=?',(target,id))
