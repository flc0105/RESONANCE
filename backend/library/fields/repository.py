"""Collection field resolution on the current read snapshot."""
from .values import Album
from .contract import spec_label
from backend.library.visibility import enabled_library


def field_members(c, path, protected):
    """Resolve one requested dimension per snapshot, streaming albums in index order."""
    import json
    from itertools import groupby
    from backend.metadata.contract import visible
    from .values import Track
    first_added = (f"(SELECT min(x.added_at) FROM tracks x WHERE x.album_id=t.album_id AND {enabled_library('x')})"
                   if path == 'album.first_added_at' else 'NULL')
    rows = c.execute(f'''SELECT t.*, a.meta am, a.sources ams, m.meta tm, m.sources tms,
        {first_added} first_added_at
        FROM tracks t LEFT JOIN album_meta a ON a.album_id=t.album_id
        LEFT JOIN track_meta m ON m.track_id=t.id
        WHERE t.available=1 AND {enabled_library('t')} ORDER BY t.album_id,t.disc,t.track,t.id''')
    def overlay(row, scope, prefix):
        return visible(scope, {'meta':json.loads(row[prefix] or '{}'),
                               'sources':json.loads(row[prefix+'s'] or '{}')})
    def records():
        for aid, group in groupby(rows, lambda r:r['album_id']):
            tracks = list(group)
            album = Album(overlay(tracks[0], 'album','am'), tracks)
            for row in tracks:
                record = album if path.startswith('album.') else Track(row,overlay(row,'track','tm'),album,protected)
                value = record.get(path)
                values = value if isinstance(value,list) else [value]
                labels = {spec_label(*v) if isinstance(v,tuple) else str(v) for v in values if v is not None}
                for label in labels:
                    if label and label.strip():
                        yield row['id'], aid, label
    c.execute('CREATE TEMP TABLE IF NOT EXISTS browse_members(track_id TEXT, album_id TEXT, value TEXT)')
    c.execute('DELETE FROM temp.browse_members')
    c.executemany('INSERT INTO temp.browse_members VALUES(?,?,?)', records())
    return 'SELECT track_id, album_id, value FROM temp.browse_members', []
