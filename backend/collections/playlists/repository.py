"""Playlist persistence using the caller's SQLite connection."""
from backend.library.visibility import visible_personal_track
from backend.library.tracks.repository import RELATED_COUNT


def list_playlists(c):
    return c.execute(f'SELECT p.*,count(t.id) AS count FROM playlists p LEFT JOIN playlist_items i ON i.playlist_id=p.id LEFT JOIN tracks AS t ON {visible_personal_track("t")} AND t.id=i.track_id GROUP BY p.id ORDER BY p.id').fetchall()


def get(c, playlist_id):
    return c.execute('SELECT * FROM playlists WHERE id=?', (playlist_id,)).fetchone()


def items(c, playlist_id):
    return c.execute('SELECT tracks.*,i.id AS item_id,(SELECT f.added FROM favorites f WHERE f.track_id=tracks.id) AS favorite_added, '+RELATED_COUNT+f' FROM playlist_items i JOIN tracks ON {visible_personal_track()} AND tracks.id=i.track_id WHERE i.playlist_id=? ORDER BY i.position,i.id', (playlist_id,)).fetchall()


def export_tracks(c, playlist_id):
    return c.execute(f'''SELECT t.* FROM playlist_items i JOIN tracks AS t ON {visible_personal_track("t")} AND t.id=i.track_id
                WHERE i.playlist_id=? ORDER BY i.position,i.id''', (playlist_id,)).fetchall()


def create(c, name):
    return c.execute('INSERT INTO playlists(name) VALUES(?)', (name,)).lastrowid


def rename(c, playlist_id, name):
    c.execute('UPDATE playlists SET name=? WHERE id=?', (name, playlist_id))


def delete(c, playlist_id):
    c.execute('DELETE FROM playlists WHERE id=?', (playlist_id,))


def exists(c, playlist_id):
    return c.execute('SELECT 1 FROM playlists WHERE id=?', (playlist_id,)).fetchone() is not None


def track_ids(c, playlist_id):
    return {row[0] for row in c.execute('SELECT track_id FROM playlist_items WHERE playlist_id=?', (playlist_id,))}


def track_exists(c, track_id):
    return c.execute(f'SELECT 1 FROM tracks WHERE {visible_personal_track()} AND id=?', (track_id,)).fetchone() is not None


def next_position(c, playlist_id):
    return c.execute('SELECT coalesce(max(position),-1)+1 FROM playlist_items WHERE playlist_id=?', (playlist_id,)).fetchone()[0]


def insert_items(c, playlist_id, ids, position):
    c.executemany('INSERT INTO playlist_items(playlist_id,track_id,position) VALUES(?,?,?)',
                  [(playlist_id,t,position+i) for i,t in enumerate(ids)])


def item_ids(c, playlist_id):
    return [row[0] for row in c.execute('SELECT id FROM playlist_items WHERE playlist_id=?', (playlist_id,))]


def remove_items(c, playlist_id, ids):
    c.executemany('DELETE FROM playlist_items WHERE playlist_id=? AND id=?', ((playlist_id,item) for item in ids))


def visible_item_positions(c,playlist_id):
    return c.execute(f'SELECT i.id,i.position FROM playlist_items i JOIN tracks AS t ON {visible_personal_track("t")} AND t.id=i.track_id WHERE i.playlist_id=? ORDER BY i.position,i.id',(playlist_id,)).fetchall()

def reorder(c, playlist_id, ids):
    positions=[r['position'] for r in visible_item_positions(c,playlist_id)]
    c.executemany('UPDATE playlist_items SET position=? WHERE playlist_id=? AND id=?', [(pos,playlist_id,item) for pos,item in zip(positions,ids)])


def track_memberships(c, track_id):
    return c.execute('SELECT DISTINCT p.id,p.name FROM playlists p JOIN playlist_items i ON i.playlist_id=p.id WHERE i.track_id=? ORDER BY p.id', (track_id,)).fetchall()


def transfer_candidates(c, source, target):
    return c.execute('SELECT id,playlist_id FROM playlist_items WHERE track_id IN (?,?) ORDER BY playlist_id,position,id', (source,target)).fetchall()


def delete_item(c, item_id):
    c.execute('DELETE FROM playlist_items WHERE id=?', (item_id,))


def replace_track(c, item_id, target):
    c.execute('UPDATE playlist_items SET track_id=? WHERE id=?', (target,item_id))
