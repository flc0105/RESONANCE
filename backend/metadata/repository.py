"""Saved album and track metadata on caller-owned connections."""
from backend.library.visibility import enabled_library
import json


def get_meta(c, album_id):
    row = c.execute('SELECT meta,sources FROM album_meta WHERE album_id=?', (album_id,)).fetchone()
    return {key: json.loads(row[key]) if row else {} for key in ('meta', 'sources')}


def identifiers_for(c, album_id):
    row = c.execute('SELECT identifiers FROM album_meta WHERE album_id=?', (album_id,)).fetchone()
    return json.loads(row[0]) if row else {}


def upsert_album(c, album_id, meta, sources, identifiers):
    c.execute('INSERT INTO album_meta(album_id,meta,sources,identifiers) VALUES(?,?,?,?) ON CONFLICT(album_id) DO UPDATE SET meta=excluded.meta,sources=excluded.sources,identifiers=excluded.identifiers',
              (album_id, *(json.dumps(value, ensure_ascii=False) for value in (meta, sources, identifiers))))


def delete_album(c, album_id):
    c.execute('DELETE FROM album_meta WHERE album_id=?', (album_id,))


def delete_albums(c, album_ids):
    c.executemany('DELETE FROM album_meta WHERE album_id=?', ((aid,) for aid in album_ids))


def saved_album_exists(c, album_id):
    return c.execute('SELECT 1 FROM tracks WHERE album_id=? UNION ALL SELECT 1 FROM album_meta WHERE album_id=? LIMIT 1', (album_id, album_id)).fetchone()


def album_overlays(c, album_id):
    rows = c.execute(f'''SELECT m.track_id,m.meta,m.sources FROM track_meta m
        JOIN tracks t ON t.id=m.track_id WHERE {enabled_library('t')} AND t.album_id=?''', (album_id,)).fetchall()
    return [(row['track_id'], {key: json.loads(row[key]) for key in ('meta', 'sources')}) for row in rows]


def saved(c, track_id):
    row = c.execute('SELECT meta,sources FROM track_meta WHERE track_id=?', (track_id,)).fetchone()
    return {k: json.loads(row[k]) for k in ('meta', 'sources')} if row else {'meta': {}, 'sources': {}}


def overlays_for(c, rows):
    ids = [r['id'] for r in rows]
    overlays = {}
    for start in range(0, len(ids), 500):
        batch = ids[start:start+500]
        for row in c.execute('SELECT * FROM track_meta WHERE track_id IN ('+','.join('?' for _ in batch)+')', batch):
            overlays[row['track_id']] = {k: json.loads(row[k]) for k in ('meta', 'sources')}
    return overlays


def delete_track(c, track_id):
    c.execute('DELETE FROM track_meta WHERE track_id=?', (track_id,))


def upsert_track(c, track_id, overlay):
    c.execute('INSERT INTO track_meta(track_id,meta,sources) VALUES(?,?,?) ON CONFLICT(track_id) DO UPDATE SET meta=excluded.meta,sources=excluded.sources',
              (track_id, json.dumps(overlay['meta'], ensure_ascii=False), json.dumps(overlay['sources'], ensure_ascii=False)))


def orphan_album_ids(c):
    return {r[0] for r in c.execute('SELECT album_id FROM album_meta WHERE NOT EXISTS(SELECT 1 FROM tracks WHERE tracks.album_id=album_meta.album_id)')}

def all_identifiers(c):
    return c.execute('SELECT identifiers FROM album_meta')
