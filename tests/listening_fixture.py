"""Timestamped playback intervals for tests; no production compatibility API."""
import time
import uuid


def segment(seconds, end=None, id=None):
    end = time.time()-1 if end is None else end
    return {'id': id or str(uuid.uuid4()), 'start': end-seconds, 'end': end, 'seconds': seconds}


def legacy_play(library, track_id, seconds, counted=True):
    """Seed an already-stored pre-v295 history row; never use the new write API."""
    from datetime import datetime, timezone
    key=str(uuid.uuid4()); item=segment(seconds)
    played_at=datetime.fromtimestamp(item['end'],timezone.utc).strftime('%Y-%m-%d %H:%M:%S.%f')[:23]
    with library.database.connect() as c:
        c.execute('INSERT INTO play_events(session_id,track_id,listened,played_at,counted_at) VALUES(?,?,?,?,?)',
                  (key,track_id,seconds,played_at,item['end'] if counted else None))
        c.execute('INSERT INTO listening_segments VALUES(?,?,?,?,?)',(key,item['id'],item['start'],item['end'],seconds))
    return key
