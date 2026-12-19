"""Shared personal-reference queries, snapshots and deletes."""
from backend.metadata import lifecycle as metadata

TRACK_DATA_TABLES = ('favorites', 'playlist_items', 'play_events', 'lyric_offsets')

def personal_track_ids_sql():
    return ' UNION '.join([*(f'SELECT track_id FROM {table}' for table in TRACK_DATA_TABLES), metadata.track_owner_ids()])

def unavailable_personal_ids_sql():
    # Album data also matters for a fully unavailable release.
    return personal_track_ids_sql()+f''' UNION SELECT t.id FROM tracks t
        WHERE t.available=0 AND NOT EXISTS(SELECT 1 FROM tracks live WHERE live.album_id=t.album_id AND live.available=1)
        AND (t.album_id IN ({metadata.album_owner_ids()})
             OR EXISTS(SELECT 1 FROM album_favorites f WHERE f.album_id=t.album_id))'''

def track_data_snapshot(c, ids):
    result = []
    for start in range(0,len(ids),500):
        batch=ids[start:start+500]; placeholders=','.join('?' for _ in batch)
        for table in TRACK_DATA_TABLES:
            rows=[tuple(r) for r in c.execute(f'SELECT * FROM {table} WHERE track_id IN ({placeholders})',batch)]
            result.append((table,sorted(rows,key=repr)))
        rows=[tuple(r) for r in c.execute(f'SELECT s.* FROM listening_segments s JOIN play_events e ON e.session_id=s.session_id WHERE e.track_id IN ({placeholders})',batch)]
        result.append(('listening_segments',sorted(rows,key=repr)))
    return [*result, metadata.track_snapshot(c, ids)]


def remove_track_data(c, ids):
    metadata.remove_tracks(c, ids)
    for start in range(0,len(ids),500):
        batch=ids[start:start+500]; placeholders=','.join('?' for _ in batch)
        for table in TRACK_DATA_TABLES:
            c.execute(f'DELETE FROM {table} WHERE track_id IN ({placeholders})',batch)


