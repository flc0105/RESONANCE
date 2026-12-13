"""Shared per-track metadata overlay; the original tags remain read-only."""
import json
import re
from backend.library.indexes.artists import ArtistRules, name_key
from backend.media.audio_info import row_tag_fields
from backend.metadata.album import genre_values, release_date

from backend.metadata.contract import TRACK_FIELDS as FIELDS, TAG_SOURCE, TAG_FIELDS, TAG_RECOMMENDATIONS


def isrc_value(value):
    """Normalize a valid 12-character ISRC, including the hyphenated form."""
    if not isinstance(value, str):
        return ''
    value = value.strip().upper()
    if re.fullmatch(r'[A-Z]{2}-[A-Z0-9]{3}-[0-9]{2}-[0-9]{5}', value):
        value = value.replace('-', '')
    return value if re.fullmatch(r'[A-Z]{2}[A-Z0-9]{3}[0-9]{7}', value) else ''


def original_isrc(fields):
    from backend.library.sources import MORA_ISRC
    for key in (MORA_ISRC, 'isrc'):
        values = {isrc_value(v) for v in fields.get(key, [])} - {''}
        if len(values) == 1:
            return [next(iter(values))]
        if len(values) > 1:
            return []
    return []


def isrc_tags(row):
    return original_isrc(row_tag_fields(row))


def field_values(field, values):
    if field == 'genre':
        return genre_values(values)
    if field in ('copyright', 'isrc', 'release_date'):
        if not isinstance(values, list) or len(values) > 1 or any(not isinstance(v, str) or len(v) > 65536 for v in values):
            raise ValueError('无效曲目元数据内容')
        if field == 'release_date':
            return [release_date(values[0])] if values and values[0].strip() else []
        if field == 'isrc' and values:
            value = isrc_value(values[0])
            if not value:
                raise ValueError('无效 ISRC')
            return [value]
        return [v.strip() for v in values if v.strip()]
    return credit_values(values)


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
    rules = ArtistRules({'separators': [',', '，', '、', ';', '；', '&', '＆', '\n', '/'],
                         'protected_names': list(protected)})
    return credit_values(rules.split(value))


def saved(c, track_id):
    row = c.execute('SELECT meta,sources FROM track_meta WHERE track_id=?', (track_id,)).fetchone()
    return {k: json.loads(row[k]) for k in ('meta', 'sources')} if row else {'meta': {}, 'sources': {}}


def effective(row, overlay, protected=()):
    from backend.metadata.effective import track
    return track(row, overlay, protected)


def overlays_for(c, rows):
    ids = [r['id'] for r in rows]
    overlays = {}
    for start in range(0, len(ids), 500):
        batch = ids[start:start+500]
        for row in c.execute('SELECT * FROM track_meta WHERE track_id IN ('+','.join('?' for _ in batch)+')', batch):
            overlays[row['track_id']] = {k: json.loads(row[k]) for k in ('meta', 'sources')}
    return overlays


def for_rows(c, rows, protected=()):
    rows = list(rows)
    overlays = overlays_for(c, rows)
    return {r['id']: effective(r, overlays.get(r['id'], {'meta': {}, 'sources': {}}), protected) for r in rows}


def album_rows(c, album_id):
    rows = c.execute('SELECT * FROM tracks WHERE album_id=? AND available=1 ORDER BY disc,track,rel,id', (album_id,)).fetchall()
    if not rows:
        raise KeyError('专辑不存在')
    return rows


def album_tracks(library, album_id):
    with library.database.connect() as c:
        c.execute('BEGIN')
        rows = album_rows(c, album_id)
        overlays = overlays_for(c, rows)
        from backend.metadata.effective import track_tags, resolve
        result = []
        for r in rows:
            overlay = overlays.get(r['id'], {'meta': {}, 'sources': {}})
            tags = track_tags(r, library.artists.rules.protected)
            result.append(dict({k: r[k] for k in ('id','title','disc','track')}, saved_track_meta=overlay,
                               track_meta=resolve(overlay, tags), tag_meta=tags))
        return result


def put(c, track_id, overlay):
    if not overlay['meta']:
        c.execute('DELETE FROM track_meta WHERE track_id=?', (track_id,))
    else:
        c.execute('INSERT INTO track_meta(track_id,meta,sources) VALUES(?,?,?) ON CONFLICT(track_id) DO UPDATE SET meta=excluded.meta,sources=excluded.sources',
                  (track_id, json.dumps(overlay['meta'], ensure_ascii=False), json.dumps(overlay['sources'], ensure_ascii=False)))


def save_changes(c, album_id, changes, protected=()):
    """Validate the entire batch before saving, inside the album transaction."""
    if not isinstance(changes, list) or len(changes) > 10000:
        raise ValueError('无效曲目元数据')
    rows = {r['id']: r for r in album_rows(c, album_id)}
    seen, cleaned = set(), []
    for change in changes:
        if not isinstance(change, dict) or set(change) != {'id','meta','sources'}:
            raise ValueError('无效曲目元数据')
        tid, meta, sources = change['id'], change['meta'], change['sources']
        if not isinstance(tid, str) or tid not in rows or tid in seen:
            raise ValueError('曲目已变化或不属于当前专辑')
        if not isinstance(meta, dict) or not isinstance(sources, dict) or set(meta) - FIELDS or set(sources) != set(meta):
            raise ValueError('无效曲目元数据字段')
        for field, values in meta.items():
            if not isinstance(sources[field], str) or not sources[field].strip() or len(sources[field]) > 100:
                raise ValueError('无效曲目元数据来源')
        meta = {field: field_values(field, values) for field, values in meta.items()}
        previous = tags = None
        for field, source in sources.items():
            if source.strip() != TAG_SOURCE:
                continue
            if source != TAG_SOURCE or field not in TAG_FIELDS['track'] or not meta[field]:
                raise ValueError('无效曲目元数据来源')
            if field not in TAG_RECOMMENDATIONS:
                if previous is None:
                    previous = saved(c, tid)
                if previous['sources'].get(field) == TAG_SOURCE and previous['meta'].get(field) == meta[field]:
                    continue
                from backend.metadata.effective import track_tags
                if tags is None:
                    tags = track_tags(rows[tid], protected)
                values = tags.get(field, [])
                if not all(value in values for value in meta[field]):
                    raise ValueError('无效曲目元数据来源')
        seen.add(tid)
        cleaned.append((tid, {'meta': meta, 'sources': sources}))
    for tid, overlay in cleaned:
        put(c, tid, overlay)


def metadata_conflicts(a, b):
    return sorted(field for field in a['meta'].keys() & b['meta'].keys()
                  if {name_key(v) for v in a['meta'][field]} != {name_key(v) for v in b['meta'][field]} or a['sources'].get(field)!=b['sources'].get(field))


def transfer_values(a,b,choice=None):
    conflicts=metadata_conflicts(a,b)
    if conflicts and choice not in ('source','target'):
        raise ValueError('请选择保留的曲目元数据')
    result={'meta':{},'sources':{}}
    for field in a['meta'].keys() | b['meta'].keys():
        selected=a if field not in b['meta'] or (field in conflicts and choice=='source') else b
        if field in selected['meta']:
            for key in result:
                result[key][field]=selected[key][field]
    return result


def transfer(c, old, target, choice=None, discard=()):
    if old == target:
        return
    put(c,target,transfer_values(saved(c,old),saved(c,target),choice))
    c.execute('DELETE FROM track_meta WHERE track_id=?', (old,))
