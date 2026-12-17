"""Read-only classification membership and result queries."""
from backend.library.visibility import enabled_library
from backend.library.discovery import browse
from backend.library.tracks.repository import RELATED_COUNT, track_order


def catalog(c):
    roles = c.execute(f'''SELECT DISTINCT r.key FROM tracks t JOIN track_meta m ON m.track_id=t.id
        JOIN json_each(m.meta,'$.credits') r WHERE {enabled_library('t')} AND t.available=1
        AND r.type='array' AND json_array_length(CASE WHEN r.type='array' THEN r.value ELSE '[]' END)>0 ORDER BY r.key COLLATE NOCASE,r.key''')
    return browse.catalog(r[0] for r in roles)


def membership(field):
    """Return the distinct (track_id, album_id, value) relation and bound parameters.

    All consumers use the same relation; names are literal stored values, not aliases.
    """
    # Guard unrelated scalar fields before invoking json_each on an array value.
    array_join = " JOIN json_each(CASE WHEN f.type='array' THEN f.value ELSE '[]' END) v"
    if field.scope == 'credits':
        joins = "JOIN track_meta m ON m.track_id=t.id JOIN json_each(m.meta,'$.credits') f" + array_join
        predicate = 'f.key IN (' + ','.join('?' for _ in field.roles) + ") AND f.type='array'"
        args = list(field.roles)
        value = 'v'
    else:
        album = field.scope == 'album'
        joins = ('JOIN album_meta m ON m.album_id=t.album_id' if album else 'JOIN track_meta m ON m.track_id=t.id') + ' JOIN json_each(m.meta) f'
        predicate = 'f.key=?'
        args = [field.field]
        if not album or field.field == 'genre':
            joins += array_join
            predicate += " AND f.type='array'"
            value = 'v'
        else:
            value = 'f'
    sql = f'''SELECT DISTINCT t.id AS track_id,t.album_id,{value}.value AS value FROM tracks t {joins}
        WHERE {enabled_library('t')} AND t.available=1 AND {predicate}
        AND {value}.type='text' AND trim({value}.value)<>'' '''
    return sql, args


def matching(field_id, value):
    if not isinstance(value, str) or not value.strip() or len(value) > 65536:
        raise ValueError('Invalid browse value')
    sql, args = membership(browse.dimension(field_id))
    return f'SELECT track_id,album_id FROM ({sql}) WHERE value=?', [*args, value]


def values(c, field_id):
    sql, args = membership(browse.dimension(field_id))
    return [dict(r) for r in c.execute(f'''SELECT value,count(*) AS tracks,count(DISTINCT album_id) AS albums
        FROM ({sql}) GROUP BY value ORDER BY value COLLATE NOCASE,value''', args)]


def counts(c, field_id, value):
    sql, args = matching(field_id, value)
    return dict(c.execute(f'SELECT count(*) AS tracks,count(DISTINCT album_id) AS albums FROM ({sql})', args).fetchone())


def album_ids(c, field_id, value):
    sql, args = matching(field_id, value)
    return [r[0] for r in c.execute(f'SELECT DISTINCT album_id FROM ({sql}) WHERE album_id IS NOT NULL', args)]


def tracks(c, field_id, value, sort, limit, offset):
    sql, args = matching(field_id, value)
    return c.execute(f'SELECT tracks.*, {RELATED_COUNT} FROM tracks WHERE id IN (SELECT track_id FROM ({sql})) ORDER BY {track_order(sort)} LIMIT ? OFFSET ?', [*args, limit, offset]).fetchall()
