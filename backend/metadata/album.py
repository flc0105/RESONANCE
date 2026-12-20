"""User-saved album metadata, independent of the derived album index."""
from backend.metadata import repository as repo
from backend.library.tracks import repository as tracks_repo
import re
import unicodedata
from datetime import date


from backend.metadata.contract import ALBUM_FIELDS as FIELDS, ReleaseType, field_type, visible
from backend.metadata.updates import apply, hidden_conflict, selection


def release_date(value):
    """Validate a complete calendar date and normalize it to YYYY-MM-DD."""
    if not isinstance(value, str):
        raise ValueError('发行日期必须为 YYYY-MM-DD')
    value = value.strip()
    match = re.fullmatch(r'([0-9]{4})([-/.])([0-9]{2})\2([0-9]{2})(?:[ T]00:00:00)?', value)
    if match:
        try:
            return date(*(int(match.group(i)) for i in (1, 3, 4))).isoformat()
        except ValueError:
            pass
    raise ValueError('发行日期必须为有效的 YYYY-MM-DD')


def genre_key(value):
    return unicodedata.normalize('NFC', value.strip()).casefold()


def genre_values(value):
    """Deduplicate names without changing their spelling or translating genres."""
    if not isinstance(value, list) or len(value) > 128 or any(not isinstance(v, str) or len(v) > 256 for v in value):
        raise ValueError('无效 Genre 列表')
    seen, result = set(), []
    for item in value:
        item = item.strip()
        key = genre_key(item)
        if key and key not in seen:
            result.append(item)
            seen.add(key)
    return result


def updated_identifiers(c, album_id, changes):
    """Merge already-normalized identifier records; None removes a record."""
    result = repo.identifiers_for(c, album_id)
    if changes is None:
        return result
    if not isinstance(changes, dict) or any(
        not isinstance(key, str) or not key or
        (value is not None and (not isinstance(value, dict) or not value))
        for key, value in changes.items()
    ):
        raise ValueError('无效平台商品关联')
    for key, value in changes.items():
        if value is None:
            result.pop(key, None)
        else:
            result[key] = value
    return result


def _check_expected_identifiers(current, expected, changes):
    if expected is not None and (not isinstance(expected, dict) or any(
        current.get(key) != expected.get(key) for key in (changes or {})
    )):
        raise ValueError('商品关联已变化，请重新读取后操作')


def put(c, album_id, meta, sources, identifiers):
    if meta or sources or identifiers:
        repo.upsert_album(c, album_id, meta, sources, identifiers)
    else:
        repo.delete_album(c, album_id)


def _require_saved_album(c, album_id):
    if (tracks_repo.album_exists(c,album_id) and not tracks_repo.accessible_album_exists(c,album_id)) or not repo.saved_album_exists(c, album_id):
        raise KeyError('专辑不存在')


def save_identifiers(library, album_id, changes, *, expected=None):
    """Commit an explicit association without modifying saved metadata values."""
    with library.lock, library.database.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        _require_saved_album(c, album_id)
        if not isinstance(changes, dict):
            raise ValueError('无效平台商品关联')
        if any(value is not None for value in changes.values()) and not tracks_repo.available_album_exists(c, album_id):
            raise KeyError('专辑不存在')
        previous = repo.identifiers_for(c, album_id)
        _check_expected_identifiers(previous, expected, changes)
        identifiers = updated_identifiers(c, album_id, changes)
        current = repo.get_meta(c, album_id)
        put(c, album_id, current['meta'], current['sources'], identifiers)
        return identifiers


def validate_meta(meta, sources):
    if not isinstance(meta, dict) or not isinstance(sources, dict):
        raise ValueError('无效专辑元数据')
    cleaned, provenance = {}, {}
    for key, value in meta.items():
        kind = field_type('album', key)
        if kind is None:
            continue
        if kind == 'genre':
            value = genre_values(value)
        else:
            if not isinstance(value, str) or len(value) > 65536:
                raise ValueError('无效专辑元数据内容')
            value = value.strip()
        if not value:
            continue
        if kind == 'release_type' and value not in {kind.value for kind in ReleaseType}:
            raise ValueError('无效 Release Type')
        source = sources.get(key, 'custom')
        if not isinstance(source, str) or not source.strip() or len(source) > 100:
            raise ValueError('无效元数据来源')
        cleaned[key] = release_date(value) if kind == 'date' else value
        provenance[key] = source.strip()
    return cleaned, provenance


def edit(c, album_id, meta, sources, identifiers, *, remove=None):
    cleaned, provenance = validate_meta(meta, sources)
    if remove is None and (meta.keys() | sources.keys()) - FIELDS:
        remove = []
    if remove is not None:
        # Empty album inputs are explicit removals of those fields.
        remove = list(selection('album', remove) | (set(meta) & FIELDS) - set(cleaned))
    current = repo.get_meta(c, album_id)
    overlay = apply('album', current, {'meta': cleaned, 'sources': provenance}, remove)
    if overlay != current or identifiers != repo.identifiers_for(c, album_id):
        put(c, album_id, overlay['meta'], overlay['sources'], identifiers)
    return visible('album', overlay)


def save_meta(library, album_id, meta, sources, track_changes=None, identifier_changes=None, *, clear_tracks=False, expected_identifiers=None, remove=None):
    if type(clear_tracks) is not bool and not isinstance(clear_tracks, list):
        raise ValueError('无效清空操作')
    with library.lock, library.database.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if not tracks_repo.available_album_exists(c, album_id):
            raise KeyError('专辑不存在')
        previous = repo.identifiers_for(c, album_id)
        identifiers = updated_identifiers(c, album_id, identifier_changes)
        _check_expected_identifiers(previous, expected_identifiers, identifier_changes)
        if clear_tracks:
            from backend.metadata.track import clear_album
            clear_album(c, album_id, fields=None if clear_tracks is True else clear_tracks)
        if track_changes is not None:
            from backend.metadata.track import save_changes
            save_changes(c, album_id, track_changes, library.artists.rules.protected)
        result = edit(c, album_id, meta, sources, identifiers, remove=remove)
    if expected_identifiers is not None:
        result['identifiers'] = identifiers
    return result


def snapshot(c, album_id):
    from backend.collections.favorites import repository as favorites_repo
    return dict(visible('album', repo.get_meta(c,album_id)), identifiers=repo.identifiers_for(c,album_id),
                favorite=favorites_repo.album_favorite(c,album_id))


def _merge_plan(c, old, target):
    from backend.collections.favorites import repository as favorites_repo
    a,b=(dict(repo.get_meta(c,aid),identifiers=repo.identifiers_for(c,aid),
              favorite=favorites_repo.album_favorite(c,aid)) for aid in (old,target))
    conflicts=sorted(k for k in FIELDS & a['meta'].keys() & b['meta'].keys()
                     if (a['meta'][k],a['sources'].get(k))!=(b['meta'][k],b['sources'].get(k)))
    identifier_conflicts=sorted(k for k in a['identifiers'].keys() & b['identifiers'].keys()
                                if a['identifiers'][k]!=b['identifiers'][k])
    try:
        hidden_conflict('album',a,b)
        has_hidden_conflict=False
    except ValueError:
        has_hidden_conflict=True
    return dict(source=a,target=b,conflicts=conflicts,identifier_conflicts=identifier_conflicts,
                has_hidden_conflict=has_hidden_conflict)


def merge_plan(c, old, target):
    plan = _merge_plan(c, old, target)
    return dict(plan, **{side: dict(visible('album', plan[side]), identifiers=plan[side]['identifiers'],
                                   favorite=plan[side]['favorite'])
                         for side in ('source', 'target')})


def merge_values(plan, choice=None):
    if choice not in (None,'source','target'):
        raise ValueError('无效专辑元数据选择')
    if plan['conflicts'] and choice not in ('source','target'):
        raise ValueError('请选择保留的冲突专辑元数据')
    a,b=plan['source'],plan['target']
    hidden_conflict('album', a, b)
    first,second=(b,a) if choice=='source' else (a,b)
    meta={**first['meta'],**second['meta']}
    sources={}
    for k in meta.keys() | first['sources'].keys() | second['sources'].keys():
        source=(second if k in second['meta'] or k not in first['meta'] and k in second['sources'] else first)['sources']
        if k in source:
            sources[k]=source[k]
    return dict(meta=meta,sources=sources)


def merge_identifiers(plan, choices=None):
    """Merge platform associations, requiring an explicit choice per conflict."""
    choices={} if choices is None else choices
    conflicts=set(plan['identifier_conflicts'])
    if not isinstance(choices,dict) or set(choices)-conflicts or any(v not in ('source','target') for v in choices.values()):
        raise ValueError('无效平台商品关联选择')
    if set(choices)!=conflicts:
        raise ValueError('请选择保留的冲突商品关联')
    source,target=plan['source']['identifiers'],plan['target']['identifiers']
    result={}
    for provider in source.keys() | target.keys():
        if provider in conflicts:
            result[provider]=(source if choices[provider]=='source' else target)[provider]
        else:
            result[provider]=target.get(provider,source.get(provider))
    return result


def transfer(c, old, target, metadata_choice=None, identifier_choices=None):
    """Move all saved Album data to another Album without losing hidden fields."""
    if not old or not target or old==target:
        raise ValueError('无效专辑资料转移')
    plan=_merge_plan(c,old,target)
    merged=merge_values(plan,metadata_choice)
    identifiers=merge_identifiers(plan,identifier_choices)
    put(c,target,merged['meta'],merged['sources'],identifiers)
    repo.delete_album(c,old)


def relocate_meta(c, moves, choice=None, identifier_choices=None):
    """Transfer Album-owned data for complete, unambiguous filesystem moves."""
    moved={}
    for old,destinations in moves.items():
        if len(destinations)!=1 or old in destinations or tracks_repo.album_exists(c,old):
            continue
        target=next(iter(destinations))
        plan=_merge_plan(c,old,target)
        # Filesystem relocation is not an explicit Album identity merge. Keep
        # the already-existing destination association when both sides point
        # at different products; the maintenance UI exposes per-provider choice.
        choices=identifier_choices
        if choices is None:
            choices={provider:'target' for provider in plan['identifier_conflicts']}
        transfer(c,old,target,choice,choices)
        moved[old]=target
    return moved


def merge_track_album(c, plan, choice=None, identifier_choices=None):
    """Merge Album-owned data when the source Album has no remaining tracks."""
    transfer(c,plan['source_id'],plan['target_id'],choice,identifier_choices)
