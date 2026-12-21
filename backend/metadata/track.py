"""Shared per-track metadata overlay; the original tags remain read-only."""
from backend.metadata import repository as repo
from backend.library.tracks import repository as tracks_repo
import re
from functools import lru_cache
from backend.library.artists.rules import ArtistRules, name_key
from backend.media.audio_info import row_tag_fields
from backend.metadata.album import genre_values, release_date

from backend.metadata.contract import TRACK_FIELDS as FIELDS, TAG_SOURCE, field_type, visible
from backend.metadata.updates import apply, hidden_conflict, selection
from backend.metadata import read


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
    kind = field_type('track', field)
    if kind == 'credits':
        return structured_credits(values)
    if kind == 'genre':
        return genre_values(values)
    if kind in ('text', 'long_text', 'isrc', 'date'):
        if not isinstance(values, list) or len(values) > 1 or any(not isinstance(v, str) or len(v) > 65536 for v in values):
            raise ValueError('无效曲目元数据内容')
        if kind == 'date':
            return [release_date(values[0])] if values and values[0].strip() else []
        if kind == 'isrc' and values:
            value = isrc_value(values[0])
            if not value:
                raise ValueError('无效 ISRC')
            return [value]
        return ([v for v in values if v.strip()] if kind == 'long_text'
                else [v.strip() for v in values if v.strip()])
    if kind != 'names':
        raise ValueError('无效曲目元数据字段')
    return credit_values(values)


def structured_credits(values):
    """Canonical role-to-names object; names are already structured, never split."""
    if not isinstance(values, dict) or len(values) > 256:
        raise ValueError('无效制作人员信息')
    result = {}
    for role, names in values.items():
        if not isinstance(role, str) or not role.strip() or role != role.strip() or len(role) > 256:
            raise ValueError('无效制作人员职责')
        if not isinstance(names, list) or not names or len(names) > 128 or any(
                not isinstance(name, str) or not name.strip() or len(name) > 256 for name in names):
            raise ValueError('无效制作人员名单')
        result[role] = list(dict.fromkeys(name.strip() for name in names))
    return result


def empty_field_value(field):
    return {} if field == 'credits' else []


def comparison_value(field, value):
    if field == 'credits':
        return {role: set(names) for role, names in value.items()}
    return {name_key(v) for v in value}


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
    return list(_split_names(value, tuple(protected)))


@lru_cache(maxsize=2048)
def _split_names(value, protected):
    # Names recur across tracks. Keep only immutable results and key on protection rules.
    rules = ArtistRules({'separators': [',', '，', '、', ';', '；', '&', '＆', '\n', '/'],
                         'protected_names': list(protected)})
    return tuple(credit_values(rules.split(value)))


def album_rows(c, album_id):
    rows = tracks_repo.available_album_rows(c, album_id)
    if not rows:
        raise KeyError('专辑不存在')
    return rows


def album_tracks(library, album_id):
    with library.database.connect() as c:
        c.execute('BEGIN')
        rows = album_rows(c, album_id)
        overlays = read.tracks(c, rows)
        from backend.metadata.effective import track_tags
        protected = library.artists.rules.protected
        result = []
        for r in rows:
            overlay = overlays.get(r['id'], {'meta': {}, 'sources': {}})
            result.append(dict({k: r[k] for k in ('id','title','disc','track')}, saved_track_meta=overlay,
                               track_meta=overlay, tag_meta=track_tags(r, protected)))
        return result


def put(c, track_id, overlay):
    if not overlay['meta'] and not overlay['sources']:
        repo.delete_track(c, track_id)
    else:
        repo.upsert_track(c, track_id, overlay)


def clear_album(c, album_id, *, fields=None):
    if fields is not None:
        fields = list(selection('track', fields))
    for track_id, previous in repo.album_overlays(c, album_id):
        overlay = apply('track', previous, {'meta': {}, 'sources': {}}, fields)
        if overlay != previous:
            put(c, track_id, overlay)


def save_changes(c, album_id, changes, protected=()):
    """Validate the entire batch before saving, inside the album transaction."""
    if not isinstance(changes, list) or len(changes) > 10000:
        raise ValueError('无效曲目元数据')
    from backend.metadata.effective import can_read_tags, track_tags
    rows = {r['id']: r for r in album_rows(c, album_id)}
    seen, cleaned = set(), []
    for change in changes:
        if not isinstance(change, dict) or not {'id','meta','sources'} <= change.keys() <= {'id','meta','sources','remove'}:
            raise ValueError('无效曲目元数据')
        tid, meta, sources = change['id'], change['meta'], change['sources']
        if not isinstance(tid, str) or tid not in rows or tid in seen:
            raise ValueError('曲目已变化或不属于当前专辑')
        if not isinstance(meta, dict) or not isinstance(sources, dict):
            raise ValueError('无效曲目元数据字段')
        active = visible('track', {'meta': meta, 'sources': sources})
        meta, sources = active['meta'], active['sources']
        if set(sources) != set(meta):
            raise ValueError('无效曲目元数据字段')
        remove = (list(selection('track', change['remove'])) if 'remove' in change
                  else [] if (change['meta'].keys() | change['sources'].keys()) - FIELDS else None)
        for field in meta:
            if not isinstance(sources[field], str) or not sources[field].strip() or len(sources[field]) > 100:
                raise ValueError('无效曲目元数据来源')
        meta = {field: field_values(field, values) for field, values in meta.items()}
        previous = repo.saved(c, tid)
        tags = None
        for field, source in sources.items():
            if source.strip() != TAG_SOURCE:
                continue
            if source != TAG_SOURCE or not can_read_tags('track', field) or not meta[field]:
                raise ValueError('无效曲目元数据来源')
            if previous['sources'].get(field) == TAG_SOURCE and previous['meta'].get(field) == meta[field]:
                continue
            if tags is None:
                tags = track_tags(rows[tid], protected)
            if not all(value in tags.get(field, []) for value in meta[field]):
                raise ValueError('无效曲目元数据来源')
        seen.add(tid)
        overlay = apply('track', previous, {'meta': meta, 'sources': sources}, remove)
        if overlay != previous:
            cleaned.append((tid, overlay))
    for tid, overlay in cleaned:
        put(c, tid, overlay)


def metadata_conflicts(a, b):
    return sorted(field for field in FIELDS & a['meta'].keys() & b['meta'].keys()
                  if comparison_value(field, a['meta'][field]) != comparison_value(field, b['meta'][field]) or a['sources'].get(field)!=b['sources'].get(field))


def transfer_values(a,b,choice=None):
    hidden_conflict('track', a, b)
    conflicts=metadata_conflicts(a,b)
    if conflicts and choice not in ('source','target'):
        raise ValueError('请选择保留的曲目元数据')
    result={'meta':{},'sources':{}}
    for field in a['meta'].keys() | b['meta'].keys() | a['sources'].keys() | b['sources'].keys():
        selected=a if (field not in b['meta'] and (field in a['meta'] or field not in b['sources'])) or (field in conflicts and choice=='source') else b
        for key in result:
            if field in selected[key]:
                result[key][field]=selected[key][field]
    return result


def transfer(c, old, target, choice=None, discard=()):
    if old == target:
        return
    put(c,target,transfer_values(repo.saved(c,old),repo.saved(c,target),choice))
    repo.delete_track(c, old)
