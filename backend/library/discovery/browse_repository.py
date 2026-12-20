"""Read-only classification membership and result queries."""
from backend.library.visibility import enabled_library
from backend.library.discovery import browse
from backend.metadata import query as metadata
from backend.library.fields import query
from backend.library.tracks.repository import RELATED_COUNT, track_order


def catalog(c):
    roles = c.execute(f'''SELECT DISTINCT r.role FROM tracks t
        JOIN ({metadata.credit_members()}) r ON r.entity_id=t.id
        WHERE {enabled_library('t')} AND t.available=1 AND r.type='text'
        ORDER BY r.role COLLATE NOCASE,r.role''')
    return browse.catalog(r[0] for r in roles)


def membership(c, field, protected=()):
    relation,args = query.membership(c, field.path, field.roles, protected)
    if field.format:
        divisor = {'month_ms':1000, 'month_ns':1000000000}[field.format]
        value = f"strftime('%Y-%m', CAST(value AS INTEGER)/{divisor}, 'unixepoch')"
        relation = f"SELECT track_id,album_id,{value} AS value FROM ({relation}) WHERE {value} IS NOT NULL"
    return relation,args


def matching(c, field_id, value, protected=()):
    if not isinstance(value, str) or not value.strip() or len(value) > 65536:
        raise ValueError('Invalid browse value')
    sql, args = membership(c, browse.dimension(field_id), protected)
    return f'SELECT track_id,album_id FROM ({sql}) WHERE value=?', [*args, value]


def values(c, field_id, protected=()):
    sql, args = membership(c, browse.dimension(field_id), protected)
    return [dict(r) for r in c.execute(f'''SELECT value,count(*) AS tracks,count(DISTINCT album_id) AS albums
        FROM ({sql}) GROUP BY value ORDER BY value COLLATE NOCASE,value''', args)]


def counts(c, field_id, value, protected=(), *, relation=None):
    sql, args = relation or matching(c, field_id, value, protected)
    return dict(c.execute(f'SELECT count(*) AS tracks,count(DISTINCT album_id) AS albums FROM ({sql})', args).fetchone())


def album_ids(c, field_id, value, protected=(), *, relation=None):
    sql, args = relation or matching(c, field_id, value, protected)
    return [r[0] for r in c.execute(f'SELECT DISTINCT album_id FROM ({sql}) WHERE album_id IS NOT NULL', args)]


def tracks(c, field_id, value, sort, limit, offset, protected=(), *, relation=None):
    sql, args = relation or matching(c, field_id, value, protected)
    return c.execute(f'SELECT tracks.*, {RELATED_COUNT} FROM tracks WHERE id IN (SELECT track_id FROM ({sql})) ORDER BY {track_order(sort)} LIMIT ? OFFSET ?', [*args, limit, offset]).fetchall()
