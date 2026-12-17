"""Read-only classification membership and result queries."""
from backend.library.visibility import enabled_library
from backend.library.discovery import browse
from backend.library.albums.repository import album_tag_year_key
from backend.library.tracks.repository import RELATED_COUNT, track_order


def catalog(c):
    roles = c.execute(f'''SELECT DISTINCT r.key FROM tracks t JOIN track_meta m ON m.track_id=t.id
        JOIN json_each(m.meta,'$.credits') r WHERE {enabled_library('t')} AND t.available=1
        AND r.type='array' AND json_array_length(CASE WHEN r.type='array' THEN r.value ELSE '[]' END)>0 ORDER BY r.key COLLATE NOCASE,r.key''')
    return browse.catalog(r[0] for r in roles)


def release_year_membership(c):
    # Use the same tag ranking as album display, but without its directory fallback.
    c.create_function('album_tag_year_key', 2, album_tag_year_key, deterministic=True)
    return f"""WITH tag_years AS (
        SELECT t.album_id, min(album_tag_year_key(t.tags,t.date)) AS tag_year
        FROM tracks t WHERE {enabled_library('t')} AND t.available=1 GROUP BY t.album_id
    ), years AS (
        SELECT y.album_id, coalesce(
            CASE WHEN json_type(m.meta,'$.release_date')='text'
                AND json_extract(m.meta,'$.release_date') GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
                AND substr(json_extract(m.meta,'$.release_date'),1,4)<>'0000'
                THEN substr(json_extract(m.meta,'$.release_date'),1,4) END,
            substr(y.tag_year,2)) AS value
        FROM tag_years y LEFT JOIN album_meta m ON m.album_id=y.album_id
    ) SELECT t.id AS track_id,t.album_id,y.value FROM tracks t JOIN years y ON y.album_id=t.album_id
        WHERE {enabled_library('t')} AND t.available=1 AND y.value IS NOT NULL""", []


def track_fact_membership(field):
    if field == 'audio_spec':
        # Indexed facts are integer Hz; keep all three possible fractional kHz digits.
        value = "printf('%dbit/',t.bits) || rtrim(rtrim(printf('%.3f',t.rate/1000.0),'0'),'.') || 'kHz'"
        predicate = "typeof(t.bits)='integer' AND t.bits>0 AND typeof(t.rate)='integer' AND t.rate>0"
    elif field == 'source':
        value, predicate = 't.source', "typeof(t.source)='text' AND trim(t.source)<>''"
    else:
        raise ValueError('Invalid browse track fact')
    return f"""SELECT t.id AS track_id,t.album_id,{value} AS value FROM tracks t
        WHERE {enabled_library('t')} AND t.available=1 AND {predicate}""", []


def membership(c, field):
    """Return the distinct (track_id, album_id, value) relation and bound parameters.

    All consumers use the same relation; names are literal stored values, not aliases.
    """
    if field.scope == 'album_fact' and field.field == 'release_year':
        return release_year_membership(c)
    if field.scope == 'track_fact':
        return track_fact_membership(field.field)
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


def matching(c, field_id, value):
    if not isinstance(value, str) or not value.strip() or len(value) > 65536:
        raise ValueError('Invalid browse value')
    sql, args = membership(c, browse.dimension(field_id))
    return f'SELECT track_id,album_id FROM ({sql}) WHERE value=?', [*args, value]


def values(c, field_id):
    sql, args = membership(c, browse.dimension(field_id))
    return [dict(r) for r in c.execute(f'''SELECT value,count(*) AS tracks,count(DISTINCT album_id) AS albums
        FROM ({sql}) GROUP BY value ORDER BY value COLLATE NOCASE,value''', args)]


def counts(c, field_id, value):
    sql, args = matching(c, field_id, value)
    return dict(c.execute(f'SELECT count(*) AS tracks,count(DISTINCT album_id) AS albums FROM ({sql})', args).fetchone())


def album_ids(c, field_id, value):
    sql, args = matching(c, field_id, value)
    return [r[0] for r in c.execute(f'SELECT DISTINCT album_id FROM ({sql}) WHERE album_id IS NOT NULL', args)]


def tracks(c, field_id, value, sort, limit, offset):
    sql, args = matching(c, field_id, value)
    return c.execute(f'SELECT tracks.*, {RELATED_COUNT} FROM tracks WHERE id IN (SELECT track_id FROM ({sql})) ORDER BY {track_order(sort)} LIMIT ? OFFSET ?', [*args, limit, offset]).fetchall()
