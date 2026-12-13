"""Cross-domain personal reference queries and atomic transfer helpers."""
from backend.collections.favorites import repository as favorites
from backend.collections.listening import repository as listening
from backend.collections.playlists.service import transfer_track_references

class PersonalReferences:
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


    @classmethod
    def remove_track_data(cls, c, ids):
        for start in range(0,len(ids),500):
            batch=ids[start:start+500]; placeholders=','.join('?' for _ in batch)
            for table in cls.TRACK_DATA_TABLES:
                c.execute(f'DELETE FROM {table} WHERE track_id IN ({placeholders})',batch)


    @staticmethod
    def transfer_track_data(c, id, target, offset):
        """Transfer personal references inside the caller’s transaction."""
        favorites.transfer_track(c,id,target)
        transfer_track_references(c, id, target)
        listening.transfer_track(c,id,target)
        c.execute('DELETE FROM lyric_offsets WHERE track_id IN (?,?)',(id,target))
        if offset is not None: c.execute('INSERT INTO lyric_offsets(track_id,offset_ms) VALUES(?,?)',(target,offset))
