"""Favorites persistence; caller owns the transaction."""
from backend.library.visibility import visible_personal_track

def track_ids(c):
    return [r[0] for r in c.execute(f'SELECT f.track_id FROM favorites f JOIN tracks AS t ON {visible_personal_track("t")} AND t.id=f.track_id ORDER BY f.added DESC, f.rowid DESC')]

def album_ids(c):
    return [r[0] for r in c.execute(f'SELECT f.album_id FROM album_favorites f WHERE EXISTS(SELECT 1 FROM tracks AS t WHERE {visible_personal_track("t")} AND t.album_id=f.album_id) ORDER BY f.added DESC, f.rowid DESC')]

def track_exists(c,track_id):
    return c.execute(f'SELECT 1 FROM tracks WHERE {visible_personal_track()} AND id=?',(track_id,)).fetchone()

def album_exists(c,album_id):
    return c.execute(f'SELECT 1 FROM tracks WHERE {visible_personal_track()} AND album_id=?',(album_id,)).fetchone()

def remove_track(c,track_id):
    return c.execute('DELETE FROM favorites WHERE track_id=?',(track_id,))

def insert_album(c,album_id):
    return c.execute('INSERT INTO album_favorites(album_id) VALUES(?) ON CONFLICT(album_id) DO NOTHING',(album_id,))

def remove_album(c,album_id):
    return c.execute('DELETE FROM album_favorites WHERE album_id=?',(album_id,))

def export_tracks(c,order):
    return c.execute(f'SELECT tracks.* FROM tracks WHERE {visible_personal_track()} AND EXISTS (SELECT 1 FROM favorites f WHERE f.track_id=tracks.id) ORDER BY '+order).fetchall()

def insert_favorites(c, ids):
    return c.executemany('INSERT OR IGNORE INTO favorites(track_id) VALUES(?)', ((t,) for t in ids)).rowcount


def album_favorite(c, album_id):
    row=c.execute('SELECT added FROM album_favorites WHERE album_id=?',(album_id,)).fetchone()
    return row[0] if row else None


def remove_album_data(c, album_ids):
    c.executemany('DELETE FROM album_favorites WHERE album_id=?',((i,) for i in album_ids))


def transfer_album_favorites(c, moves):
    for old, target in moves.items():
        c.execute('''INSERT INTO album_favorites(album_id,added) SELECT ?,added FROM album_favorites WHERE album_id=?
                     ON CONFLICT(album_id) DO UPDATE SET added=min(album_favorites.added,excluded.added)''',(target,old))
        c.execute('DELETE FROM album_favorites WHERE album_id=?',(old,))


def transfer_track(c,id,target):
    c.execute('''INSERT INTO favorites(track_id,added) SELECT ?,added FROM favorites WHERE track_id=?
                 ON CONFLICT(track_id) DO UPDATE SET added=min(favorites.added,excluded.added)''',(target,id))
    c.execute('DELETE FROM favorites WHERE track_id=?',(id,))

def is_favorite(c, track_id):
    return bool(c.execute('SELECT 1 FROM favorites WHERE track_id=?',(track_id,)).fetchone())


def orphan_album_ids(c):
    return {r[0] for r in c.execute('SELECT album_id FROM album_favorites WHERE NOT EXISTS(SELECT 1 FROM tracks WHERE tracks.album_id=album_favorites.album_id)')}
