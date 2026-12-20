"""Read-only classification membership and result queries."""
from dataclasses import dataclass
from backend.library.albums import repository as albums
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


@dataclass(frozen=True)
class Selection:
    field: browse.Dimension
    value: str

    @property
    def needs_refresh(self):
        return query.needs_refresh(self.field.path)

    def members(self, c, protected):
        sql, args = membership(c, self.field, protected)
        return f'SELECT track_id,album_id FROM ({sql}) WHERE value=?', [*args, self.value]


def selection(field_id, value):
    if not isinstance(value, str) or not value.strip() or len(value) > 65536:
        raise ValueError('Invalid browse value')
    return Selection(browse.dimension(field_id), value)


def page(c, relation, scope, sort, limit, offset):
    """Count and page one snapshot. Only the requested IDs leave SQLite."""
    sql, args = relation
    if scope == 'albums':
        page_sql = albums.matching_page_sql(sort, 'SELECT album_id FROM hits')
    else:
        page_sql = f"""SELECT id FROM tracks WHERE id IN (SELECT track_id FROM hits)
            ORDER BY {track_order(sort)} LIMIT ? OFFSET ?"""
    rows = c.execute(f"""WITH hits AS MATERIALIZED ({sql}), page AS ({page_sql}),
        totals AS (SELECT count(*) AS tracks,count(DISTINCT album_id) AS albums FROM hits)
        SELECT totals.*,page.id FROM totals LEFT JOIN page ON 1""", [*args,limit,offset]).fetchall()
    return dict(tracks=rows[0]['tracks'], albums=rows[0]['albums']), [row['id'] for row in rows if row['id'] is not None]


def tracks(c, ids, sort):
    if not ids:
        return []
    marks = ','.join('?' for _ in ids)
    return c.execute(f"""SELECT tracks.*, {RELATED_COUNT} FROM tracks WHERE id IN ({marks})
        ORDER BY {track_order(sort)}""", ids).fetchall()
