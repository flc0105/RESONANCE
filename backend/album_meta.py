"""User-saved album metadata, independent of the derived album index."""
import json
import re
import unicodedata
from datetime import date


FIELDS = frozenset(('description', 'release_date', 'copyright', 'genre', 'record_label', 'release_type'))


def release_date(value):
    """Validate a known year or calendar date without inventing missing precision."""
    if not isinstance(value, str):
        raise ValueError('发行日期必须为 YYYY 或 YYYY-MM-DD')
    value = value.strip()
    if re.fullmatch(r'[0-9]{4}', value) and int(value):
        return value
    match = re.fullmatch(r'([0-9]{4})([-/.])([0-9]{2})\2([0-9]{2})(?:[ T]00:00:00)?', value)
    if match:
        try:
            return date(*(int(match.group(i)) for i in (1, 3, 4))).isoformat()
        except ValueError:
            pass
    raise ValueError('发行日期必须为有效的 YYYY 或 YYYY-MM-DD')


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


def get_meta(c, album_id):
    row = c.execute('SELECT meta,sources FROM album_meta WHERE album_id=?', (album_id,)).fetchone()
    return {key: json.loads(row[key]) if row else {} for key in ('meta', 'sources')}


def identifiers_for(c, album_id):
    row = c.execute('SELECT identifiers FROM album_meta WHERE album_id=?', (album_id,)).fetchone()
    return json.loads(row[0]) if row else {}


def links_for(c, album_id):
    from .extensions.catalog.registry import registry_for_connection
    registry = registry_for_connection(c)
    links={}
    for provider,value in identifiers_for(c,album_id).items():
        if provider in registry.configs and isinstance(value,dict):
            ref=value.get(registry.get(provider)['identity'].get('storageKey','id'))
            if isinstance(ref,str) and ref: links[provider]=ref
    return links


def updated_identifiers(c, album_id, changes):
    from .extensions.catalog.identifiers import product_ref
    from .extensions.catalog.registry import registry_for_connection
    result = identifiers_for(c, album_id)
    if changes is None:
        return result
    registry=registry_for_connection(c)
    if not isinstance(changes, dict) or set(changes) - set(registry.ids()):
        raise ValueError('无效平台商品关联')
    for provider, value in changes.items():
        if value is None:
            result.pop(provider, None)
            continue
        cfg=registry.get(provider)['identity']
        result[provider] = {**cfg.get('extra',{}), cfg.get('storageKey','id'): product_ref(provider,value,registry)}
    return result


def put(c, album_id, meta, sources, identifiers):
    if meta or sources or identifiers:
        c.execute('INSERT INTO album_meta(album_id,meta,sources,identifiers) VALUES(?,?,?,?) ON CONFLICT(album_id) DO UPDATE SET meta=excluded.meta,sources=excluded.sources,identifiers=excluded.identifiers',
                  (album_id, *(json.dumps(value, ensure_ascii=False) for value in (meta, sources, identifiers))))
    else:
        c.execute('DELETE FROM album_meta WHERE album_id=?', (album_id,))


def save_identifiers(library, album_id, changes):
    """Commit an explicit association without modifying saved metadata values."""
    with library.lock, library.db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT 1 FROM tracks WHERE album_id=? AND available=1 LIMIT 1', (album_id,)).fetchone():
            raise KeyError('专辑不存在')
        identifiers = updated_identifiers(c, album_id, changes)
        current = get_meta(c, album_id)
        put(c, album_id, current['meta'], current['sources'], identifiers)
        return links_for(c, album_id)


def validate_meta(meta, sources):
    if not isinstance(meta, dict) or not isinstance(sources, dict) or set(meta) - FIELDS or set(sources) - FIELDS:
        raise ValueError('无效专辑元数据')
    cleaned, provenance = {}, {}
    for key, value in meta.items():
        if key == 'genre':
            value = genre_values(value)
        else:
            if not isinstance(value, str) or len(value) > 65536:
                raise ValueError('无效专辑元数据内容')
            value = value.strip()
        if not value:
            continue
        if key == 'release_type' and value not in ('Album', 'Single', 'EP', 'Compilation'):
            raise ValueError('无效 Release Type')
        source = sources.get(key, 'custom')
        if not isinstance(source, str) or not source.strip() or len(source) > 100:
            raise ValueError('无效元数据来源')
        cleaned[key] = release_date(value) if key == 'release_date' else value
        provenance[key] = source.strip()
    return cleaned, provenance


def save_meta(library, album_id, meta, sources, track_changes=None, links=None):
    cleaned, provenance = validate_meta(meta, sources)
    with library.lock, library.db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT 1 FROM tracks WHERE album_id=? AND available=1 LIMIT 1', (album_id,)).fetchone():
            raise KeyError('专辑不存在')
        identifiers = updated_identifiers(c, album_id, links)
        if track_changes is not None:
            from .track_meta import save_changes
            save_changes(c, album_id, track_changes)
        put(c, album_id, cleaned, provenance, identifiers)
    return {'meta': cleaned, 'sources': provenance}


def relocate_meta(c, moves):
    """Transfer metadata for complete album moves and return their old/new IDs."""
    moved = {}
    for old, destinations in moves.items():
        if len(destinations) != 1 or old in destinations or c.execute('SELECT 1 FROM tracks WHERE album_id=? LIMIT 1', (old,)).fetchone():
            continue
        target = next(iter(destinations))
        original, existing = get_meta(c, old), get_meta(c, target)
        old_ids, new_ids = identifiers_for(c, old), identifiers_for(c, target)
        if any(p in new_ids and new_ids[p] != ref for p, ref in old_ids.items()):
            raise ValueError('目标专辑已有不同平台商品关联，请先处理冲突')
        if original['meta'] and existing['meta'] and existing != original:
            raise ValueError('目标专辑已有不同元数据，请先处理冲突')
        chosen = existing if existing['meta'] else original
        put(c, target, chosen['meta'], chosen['sources'], {**old_ids, **new_ids})
        c.execute('DELETE FROM album_meta WHERE album_id=?', (old,))
        moved[old] = target
    return moved
