"""Artist identity, membership and detail persistence on caller-owned connections."""
from backend.library.visibility import enabled_library
from backend.library.artists.rules import parse_artist_id
from backend.library.tracks.repository import RELATED_COUNT
from backend.library.albums.repository import artist_album_ids
from backend.library.fields.query import saved
from backend.collections.listening.contract import counted_event_sql

def release_types(c,identity):
    return c.execute(f'''SELECT entity_id,value FROM ({saved('album.saved.release_type')})
        WHERE entity_id IN ({artist_album_ids('primary')})''', (identity,))


def _track_membership(composer):
    membership='track_composers' if composer else 'track_artists'
    return f'available=1 AND id IN (SELECT track_id FROM {membership} WHERE artist_id=?)'


def count_tracks(c,identity,composer):
    return c.execute(f'SELECT count(*) FROM tracks WHERE {enabled_library()} AND '+_track_membership(composer),(identity,)).fetchone()[0]


def _favorite_membership(composer):
    return _track_membership(composer)+' AND EXISTS (SELECT 1 FROM favorites f WHERE f.track_id=tracks.id)'


def count_favorites(c,identity,composer):
    return c.execute(f'SELECT count(*) FROM tracks WHERE {enabled_library()} AND '+_favorite_membership(composer),(identity,)).fetchone()[0]


def favorites(c,identity,composer):
    return c.execute('SELECT tracks.*, '+RELATED_COUNT+
        f' FROM tracks WHERE {enabled_library()} AND '+_favorite_membership(composer)+
        f' ORDER BY (SELECT count(*) FROM play_events e WHERE e.track_id=tracks.id AND {counted_event_sql("e")}) DESC,albumartist COLLATE NOCASE,album COLLATE NOCASE,disc,track,rel,id LIMIT 6',
        (identity,)).fetchall()


def get_identity(c,identity):
    return c.execute('SELECT * FROM artists WHERE id=?', (identity,)).fetchone()


def hidden_by_library(c, identity):
    return bool(c.execute(f"""WITH members AS (
        SELECT track_id FROM track_artists WHERE artist_id=? UNION
        SELECT track_id FROM primary_track_artists WHERE artist_id=? UNION
        SELECT track_id FROM track_composers WHERE artist_id=?
    ) SELECT EXISTS(SELECT 1 FROM members m JOIN tracks t ON t.id=m.track_id)
      AND NOT EXISTS(SELECT 1 FROM members m JOIN tracks t ON t.id=m.track_id
        WHERE {enabled_library("t")})""", (identity,identity,identity)).fetchone()[0])


def identity_by_name(c,name):
    return c.execute('SELECT id FROM artists WHERE name=?', (name,)).fetchone()


def insert_identity(c,name):
    # Never reuse an identity after cleanup, including the highest deleted ID.
    c.execute('UPDATE artist_identity_sequence SET last_id=max(last_id,coalesce((SELECT max(id) FROM artists),0))+1 WHERE id=1')
    return c.execute('INSERT INTO artists(id,name) SELECT last_id,? FROM artist_identity_sequence WHERE id=1', (name,)).lastrowid


def all_identities(c):
    return c.execute('SELECT * FROM artists ORDER BY id')


def identity_map(c):
    return c.execute('SELECT name,id FROM artists')

def count(c, composer=False):
    table = "track_composers" if composer else "primary_track_artists"
    return c.execute(f'''SELECT count(DISTINCT m.artist_id) FROM {table} m
        JOIN tracks AS t ON {enabled_library("t")} AND t.id=m.track_id WHERE t.available=1''').fetchone()[0]

def facets(c, scope='primary', identity=None, *, pinned=False, sort='', identities=None):
    if scope not in ('primary', 'all', 'composer'):
        raise ValueError('Invalid artist scope')
    # Discovery and card counts share the same membership scope.
    membership_filter = ' WHERE artist_id=:identity' if identity is not None else ''
    args = {'identity':parse_artist_id(identity)} if identity is not None else {}
    if identities is not None:
        if not identities: return []
        if identity is not None: raise ValueError('Conflicting artist filters')
        names = [f'artist{i}' for i in range(len(identities))]
        args.update(zip(names, map(parse_artist_id, identities)))
        membership_filter = ' WHERE artist_id IN ('+','.join(':'+name for name in names)+')'
    table = 'track_composers' if scope == 'composer' else 'primary_track_artists'
    members = f'SELECT artist_id,track_id FROM {table}'+membership_filter
    if scope == 'all':
        members += ' UNION SELECT artist_id,track_id FROM track_artists'+membership_filter
    if sort not in ('','plays','count'): raise ValueError('Invalid artist sort')
    pin_value = 'EXISTS (SELECT 1 FROM composer_pins cp WHERE cp.artist_id=a.id)' if scope == 'composer' else 'a.pinned'
    pinned_filter = f' AND {pin_value}=1' if pinned else ''
    sort_order = {'': '', 'plays': 'total_plays DESC,',
                  'count': 'count DESC,' if scope == 'composer' else 'album_count DESC,'}[sort]
    return [dict(row) for row in c.execute(f'''
        WITH members AS ({members}), plays AS (SELECT track_id,count(*) AS n FROM play_events e WHERE {counted_event_sql("e")} GROUP BY track_id)
        SELECT a.id,a.name,{pin_value} AS pinned,a.artwork_key,count(*) AS count,
            count(DISTINCT t.album_id) AS album_count,max(t.cover) AS cover,
            sum(coalesce(plays.n,0)) AS total_plays
        FROM artists a JOIN members m ON m.artist_id=a.id
        JOIN tracks AS t ON {enabled_library("t")} AND t.id=m.track_id LEFT JOIN plays ON plays.track_id=t.id
        WHERE t.available=1{pinned_filter}
        GROUP BY a.id ORDER BY pinned DESC,{sort_order}a.name COLLATE NOCASE,a.name,a.id''',args)]

def merge_identity(c, row):
    result = dict(row)
    aid = row['id']
    result['tracks'] = c.execute(f'''SELECT count(DISTINCT m.track_id) FROM (
        SELECT track_id FROM track_artists WHERE artist_id=? UNION
        SELECT track_id FROM primary_track_artists WHERE artist_id=? UNION
        SELECT track_id FROM track_composers WHERE artist_id=?) m JOIN tracks t ON t.id=m.track_id
        WHERE t.available=1 AND {enabled_library("t")}''', (aid, aid, aid)).fetchone()[0]
    result['composer_pinned'] = bool(c.execute('SELECT 1 FROM composer_pins WHERE artist_id=?', (aid,)).fetchone())
    presentation = presentation_row(c, aid)
    result['presentation'] = dict(presentation) if presentation else None
    return result

def credit_members(c, table, batch):
    placeholders = ','.join('?' for _ in batch)
    return c.execute(f"""SELECT m.track_id,a.name,a.id FROM {table} m
        JOIN artists a ON a.id=m.artist_id JOIN tracks AS t ON {enabled_library("t")} AND t.id=m.track_id
        WHERE m.track_id IN ({placeholders}) AND (t.available=1 OR EXISTS (
          SELECT 1 FROM track_artists x JOIN tracks AS live ON {enabled_library("live")} AND live.id=x.track_id
          WHERE x.artist_id=a.id AND live.available=1
          UNION ALL
          SELECT 1 FROM primary_track_artists x JOIN tracks AS live ON {enabled_library("live")} AND live.id=x.track_id
          WHERE x.artist_id=a.id AND live.available=1))""", list(batch))


def delete_track_memberships(c, table, track_id):
    c.execute(f'DELETE FROM {table} WHERE track_id=?', (track_id,))


def clear_memberships(c, table):
    c.execute(f'DELETE FROM {table}')


def insert_memberships(c, table, memberships):
    c.executemany(f'INSERT INTO {table}(artist_id,track_id) VALUES(?,?)', memberships)


def update_merged_identity(c, target, pinned, artwork_key, extension, filename):
    c.execute('UPDATE artists SET pinned=?,artwork_key=?,extension=?,filename=? WHERE id=?',
              (pinned, artwork_key, extension, filename, target))


def pin_composer(c, identity):
    c.execute('INSERT INTO composer_pins(artist_id) VALUES(?) ON CONFLICT DO NOTHING', (identity,))


def unpin_composer(c, identity):
    c.execute('DELETE FROM composer_pins WHERE artist_id=?', (identity,))


def set_artist_pin(c, identity, pinned):
    c.execute('UPDATE artists SET pinned=? WHERE id=?', (pinned, identity))

def presentation_row(c, artist):
    return c.execute('SELECT * FROM artist_presentation WHERE artist_id=?', (artist,)).fetchone()


def clear_stale_presentation(c, artist, key):
    c.execute('DELETE FROM artist_presentation WHERE artist_id=? AND artwork_key IS NOT ?', (artist,key))


def upsert_presentation(c, artist, values, key):
    c.execute("""INSERT INTO artist_presentation(artist_id,mode,x,y,blur,artwork_key)
        VALUES(?,?,?,?,?,?) ON CONFLICT(artist_id) DO UPDATE SET
        mode=excluded.mode,x=excluded.x,y=excluded.y,blur=excluded.blur,artwork_key=excluded.artwork_key""",
        (artist, *(values[k] for k in ('mode','x','y','blur')), key))


def artwork_keys(c):
    return {r[0] for r in c.execute('SELECT DISTINCT artwork_key FROM artists WHERE artwork_key IS NOT NULL')}


def track_artwork(c, track_id):
    return c.execute(f"""SELECT a.artwork_key FROM track_artists m
        JOIN artists a ON a.id=m.artist_id JOIN tracks AS t ON {enabled_library("t")} AND t.id=m.track_id
        WHERE m.track_id=? AND a.artwork_key IS NOT NULL
        ORDER BY a.id""", (track_id,)).fetchall()


def reset_changed_crop(c, artist, key, x, y):
    c.execute('UPDATE artist_presentation SET x=?,y=?,artwork_key=? WHERE artist_id=? AND artwork_key IS NOT ?',
              (x,y,key,artist,key))


def set_artwork(c, artist, key, extension, filename):
    c.execute('UPDATE artists SET artwork_key=?,extension=?,filename=? WHERE id=?', (key,extension,filename,artist))


def reset_presentation(c, artist, mode, x, y):
    c.execute('UPDATE artist_presentation SET mode=?,x=?,y=?,artwork_key=NULL WHERE artist_id=?', (mode,x,y,artist))


def clear_artwork(c, artist):
    c.execute('UPDATE artists SET artwork_key=NULL,extension=NULL,filename=NULL WHERE id=?', (artist,))


def artwork_extension(c, key):
    return c.execute('SELECT extension FROM artists WHERE artwork_key=? LIMIT 1',(key,)).fetchone()


def names(c):
    return c.execute('SELECT name FROM artists')


def orphan_identities(c):
    return c.execute("""SELECT a.*, EXISTS(SELECT 1 FROM composer_pins p WHERE p.artist_id=a.id) AS composer_pinned,
        EXISTS(SELECT 1 FROM artist_presentation p WHERE p.artist_id=a.id) AS has_presentation,
        (SELECT json_array(p.mode,p.x,p.y,p.blur,p.artwork_key) FROM artist_presentation p WHERE p.artist_id=a.id) AS presentation_snapshot
        FROM artists a WHERE NOT EXISTS(SELECT 1 FROM track_artists m WHERE m.artist_id=a.id)
        AND NOT EXISTS(SELECT 1 FROM primary_track_artists m WHERE m.artist_id=a.id)
        AND NOT EXISTS(SELECT 1 FROM track_composers m WHERE m.artist_id=a.id)
        ORDER BY a.name COLLATE NOCASE,a.id""")

def remove_identities(c, ids):
    c.execute('UPDATE artist_identity_sequence SET last_id=max(last_id,coalesce((SELECT max(id) FROM artists),0)) WHERE id=1')
    c.executemany('DELETE FROM artists WHERE id=?', ((aid,) for aid in ids))
