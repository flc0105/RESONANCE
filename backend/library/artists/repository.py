"""Artist-detail read queries; identity index writes remain in index.py."""
from backend.library.tracks.repository import RELATED_COUNT

def release_types(c,main,identity):
    return c.execute(
                    "SELECT album_id,json_extract(meta,'$.release_type') FROM album_meta WHERE album_id IN ("+main+')',(identity,))

def count_tracks(c,track_where,identity):
    return c.execute('SELECT count(*) FROM tracks WHERE '+track_where,(identity,)).fetchone()[0]

def count_favorites(c,where,identity):
    return c.execute('SELECT count(*) FROM tracks WHERE '+where,(identity,)).fetchone()[0]

def favorites(c,where,identity):
    return c.execute('SELECT tracks.*, '+RELATED_COUNT+' FROM tracks WHERE '+where+' ORDER BY (SELECT count(*) FROM play_events e WHERE e.track_id=tracks.id AND e.counted_at IS NOT NULL) DESC,albumartist COLLATE NOCASE,album COLLATE NOCASE,disc,track,rel,id LIMIT 6',(identity,)).fetchall()


def get_identity(c,identity):
    return c.execute('SELECT * FROM artists WHERE id=?', (identity,)).fetchone()


def identity_by_name(c,name):
    return c.execute('SELECT id FROM artists WHERE name=?', (name,)).fetchone()


def insert_identity(c,name):
    return c.execute('INSERT INTO artists(name) VALUES(?)', (name,)).lastrowid


def all_identities(c):
    return c.execute('SELECT * FROM artists ORDER BY id')


def identity_map(c):
    return c.execute('SELECT name,id FROM artists')
