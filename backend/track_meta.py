"""Shared per-track metadata overlay; the original tags remain read-only."""
import json
import unicodedata
from .artist_index import ArtistRules
from .album_meta import genre_values

FIELDS = frozenset(('composer', 'lyricist', 'genre'))
PROVIDERS = {'composer': ('apple', 'mora', 'qobuz'), 'lyricist': ('mora',), 'genre': ('apple',)}


def name_key(value):
    return unicodedata.normalize('NFC', value.strip()).casefold()


def credit_values(values):
    if not isinstance(values, list) or len(values) > 128 or any(not isinstance(v, str) or len(v) > 256 for v in values):
        raise ValueError('无效创作者名单')
    return _unique(values)


def _unique(values):
    result, seen = [], set()
    for value in values:
        key = name_key(value)
        if key and key not in seen:
            seen.add(key)
            result.append(value.strip())
    return result


def split_credit_names(value, protected=()):
    """Reuse literal name boundaries, not artist aliases. Structured lists stay intact."""
    if isinstance(value, list):
        return credit_values(value)
    if not isinstance(value, str) or not value.strip():
        return []
    rules = ArtistRules({'separators': [',', '，', '、', ';', '；', '&', '＆', '\n'],
                         'protected_names': list(protected)})
    return credit_values(rules.split(value))


def tag_composer(tags, protected=()):
    values = [v for k, v in tags if k.casefold() in ('composer', '©wrt', 'tcom') and v.strip()]
    # Never let an unusual or oversized original tag break the library read path.
    try:
        return credit_values(values) if len(values) > 1 else split_credit_names(values[0], protected) if values else []
    except ValueError:
        return []


def saved(c, track_id):
    row = c.execute('SELECT meta,sources FROM track_meta WHERE track_id=?', (track_id,)).fetchone()
    return {k: json.loads(row[k]) for k in ('meta', 'sources')} if row else {'meta': {}, 'sources': {}}


def effective(row, overlay, protected=()):
    if 'composer' in overlay['meta']:
        return overlay
    values = tag_composer(json.loads(row['tags'] or '[]'), protected)
    return {'meta': {**overlay['meta'], 'composer': values}, 'sources': {**overlay['sources'], 'composer': 'tag'}} if values else overlay


def for_rows(c, rows, protected=()):
    rows = list(rows)
    ids = [r['id'] for r in rows]
    overlays = {}
    for start in range(0, len(ids), 500):
        batch = ids[start:start+500]
        for row in c.execute('SELECT * FROM track_meta WHERE track_id IN ('+','.join('?' for _ in batch)+')', batch):
            overlays[row['track_id']] = {k: json.loads(row[k]) for k in ('meta', 'sources')}
    return {r['id']: effective(r, overlays.get(r['id'], {'meta': {}, 'sources': {}}), protected) for r in rows}


def album_rows(c, album_id):
    rows = c.execute('SELECT * FROM tracks WHERE album_id=? AND available=1 ORDER BY disc,track,rel,id', (album_id,)).fetchall()
    if not rows:
        raise KeyError('专辑不存在')
    return rows


def album_tracks(library, album_id):
    with library.db() as c:
        c.execute('BEGIN')
        rows = album_rows(c, album_id)
        values = for_rows(c, rows, library.artists.rules.protected)
        return [dict({k: r[k] for k in ('id','title','disc','track')}, track_meta=values[r['id']], tag_composer=tag_composer(json.loads(r['tags'] or '[]'), library.artists.rules.protected)) for r in rows]


def put(c, track_id, overlay):
    if not overlay['meta']:
        c.execute('DELETE FROM track_meta WHERE track_id=?', (track_id,))
    else:
        c.execute('INSERT INTO track_meta(track_id,meta,sources) VALUES(?,?,?) ON CONFLICT(track_id) DO UPDATE SET meta=excluded.meta,sources=excluded.sources',
                  (track_id, json.dumps(overlay['meta'], ensure_ascii=False), json.dumps(overlay['sources'], ensure_ascii=False)))


def save_changes(c, album_id, changes):
    """Validate the entire batch before saving, inside the album transaction."""
    if not isinstance(changes, list) or len(changes) > 10000:
        raise ValueError('无效曲目元数据')
    ids = {r['id'] for r in album_rows(c, album_id)}
    seen, cleaned = set(), []
    for change in changes:
        if not isinstance(change, dict) or set(change) != {'id','meta','sources'}:
            raise ValueError('无效曲目元数据')
        tid, meta, sources = change['id'], change['meta'], change['sources']
        if not isinstance(tid, str) or tid not in ids or tid in seen:
            raise ValueError('曲目已变化或不属于当前专辑')
        if not isinstance(meta, dict) or not isinstance(sources, dict) or set(meta) - FIELDS or set(sources) != set(meta):
            raise ValueError('无效曲目元数据字段')
        for field, values in meta.items():
            if sources[field] not in ('manual', *PROVIDERS[field]):
                raise ValueError('无效曲目元数据来源')
        meta = {field: (genre_values(values) if field == 'genre' else credit_values(values)) for field, values in meta.items()}
        seen.add(tid)
        cleaned.append((tid, {'meta': meta, 'sources': sources}))
    for tid, overlay in cleaned:
        put(c, tid, overlay)


def metadata_conflicts(a, b):
    return sorted(field for field in a['meta'].keys() & b['meta'].keys()
                  if {name_key(v) for v in a['meta'][field]} != {name_key(v) for v in b['meta'][field]})


def transfer(c, old, target, choice=None):
    if old == target:
        return
    a, b = saved(c, old), saved(c, target)
    conflicts = metadata_conflicts(a, b)
    if conflicts and choice not in ('source', 'target'):
        raise ValueError('请选择保留的曲目元数据')
    result = {'meta': {}, 'sources': {}}
    for field in a['meta'].keys() | b['meta'].keys():
        selected = a if field not in b['meta'] or (field in conflicts and choice == 'source') else b
        for key in result:
            result[key][field] = selected[key][field]
    put(c, target, result)
    c.execute('DELETE FROM track_meta WHERE track_id=?', (old,))
