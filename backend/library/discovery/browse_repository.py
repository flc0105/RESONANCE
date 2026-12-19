"""Read-only classification membership and result queries."""
from backend.library.visibility import enabled_library
from backend.library.discovery import browse
from backend.metadata import query as metadata
from backend.library.albums.repository import album_tag_year_key
from backend.library.tracks.repository import RELATED_COUNT, track_order


def catalog(c):
    roles = c.execute(f'''SELECT DISTINCT r.role FROM tracks t
        JOIN ({metadata.credit_members()}) r ON r.entity_id=t.id
        WHERE {enabled_library('t')} AND t.available=1 AND r.type='text'
        ORDER BY r.role COLLATE NOCASE,r.role''')
    return browse.catalog(r[0] for r in roles)


def release_year_membership(c):
    # Use the same tag ranking as album display, but without its directory fallback.
    c.create_function('album_tag_year_key', 2, album_tag_year_key, deterministic=True)
    return f"""WITH tag_years AS (
        SELECT t.album_id, min(album_tag_year_key(t.tags,t.date)) AS tag_year
        FROM tracks t WHERE {enabled_library('t')} AND t.available=1 GROUP BY t.album_id
    ), years AS (
        SELECT y.album_id, coalesce(
            CASE WHEN m.type='text'
                AND m.value GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
                AND substr(m.value,1,4)<>'0000'
                THEN substr(m.value,1,4) END,
            substr(y.tag_year,2)) AS value
        FROM tag_years y LEFT JOIN ({metadata.saved_field('album', 'release_date')}) m ON m.entity_id=y.album_id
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
    if not browse.available(field):
        return 'SELECT NULL AS track_id, NULL AS album_id, NULL AS value WHERE 0', []
    if field.scope == 'credits':
        relation, entity = metadata.credit_members(), 'id'
        predicate = 'm.role IN (' + ','.join('?' for _ in field.roles) + ')'
        args = list(field.roles)
    else:
        relation = metadata.members(field.scope, field.field)
        entity = 'album_id' if field.scope == 'album' else 'id'
        predicate, args = '1', []
    sql = f'''SELECT DISTINCT t.id AS track_id,t.album_id,m.value FROM tracks t
        JOIN ({relation}) m ON m.entity_id=t.{entity}
        WHERE {enabled_library('t')} AND t.available=1 AND {predicate}
        AND m.type='text' AND trim(m.value)<>'' '''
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
