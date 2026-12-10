"""User-saved album metadata, independent of the derived album index."""
import json
import re
import unicodedata
from datetime import date


FIELDS = frozenset(('description', 'release_date', 'copyright', 'genre', 'record_label', 'release_type'))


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
    if not isinstance(changes, dict) or set(changes) - set(registry.ids(role=None)):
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


def save_meta(library, album_id, meta, sources, track_changes=None, links=None, *, clear_tracks=False):
    if type(clear_tracks) is not bool:
        raise ValueError('无效清空操作')
    cleaned, provenance = validate_meta(meta, sources)
    with library.lock, library.db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT 1 FROM tracks WHERE album_id=? AND available=1 LIMIT 1', (album_id,)).fetchone():
            raise KeyError('专辑不存在')
        identifiers = updated_identifiers(c, album_id, links)
        if clear_tracks:
            c.execute('DELETE FROM track_meta WHERE track_id IN (SELECT id FROM tracks WHERE album_id=?)', (album_id,))
        if track_changes is not None:
            from .track_meta import save_changes
            save_changes(c, album_id, track_changes)
        put(c, album_id, cleaned, provenance, identifiers)
    return {'meta': cleaned, 'sources': provenance}


def snapshot(c, album_id):
    from .collections import Collections
    return dict(get_meta(c,album_id), identifiers=identifiers_for(c,album_id),
                favorite=Collections.album_favorite(c,album_id))


def merge_plan(c, old, target):
    a,b=snapshot(c,old),snapshot(c,target)
    conflicts=sorted(k for k in a['meta'].keys() & b['meta'].keys()
                     if (a['meta'][k],a['sources'].get(k))!=(b['meta'][k],b['sources'].get(k)))
    identifier_conflicts=sorted(k for k in a['identifiers'].keys() & b['identifiers'].keys()
                                if a['identifiers'][k]!=b['identifiers'][k])
    # A newly adopted reference must not silently become evidence for previously
    # unlinked data from the opposite release.
    evidence_conflicts=set()
    for side,other,aid in ((a,b,old),(b,a,target)):
        providers=set(side['sources'].values())
        for row in c.execute('SELECT m.sources FROM track_meta m JOIN tracks t ON t.id=m.track_id WHERE t.album_id=?',(aid,)):
            providers.update(json.loads(row[0]).values())
        evidence_conflicts.update(p for p in providers if p not in ('custom','tag') and p not in side['identifiers'] and p in other['identifiers'])
    return dict(source=a,target=b,conflicts=conflicts,identifier_conflicts=identifier_conflicts,evidence_conflicts=sorted(evidence_conflicts))


def merge_values(plan, choice=None):
    if plan['identifier_conflicts'] or plan['evidence_conflicts']:
        raise ValueError('目标专辑已有不同平台商品关联，请先处理冲突')
    if plan['conflicts'] and choice not in ('source','target'):
        raise ValueError('请选择保留的冲突专辑元数据')
    a,b=plan['source'],plan['target']
    first,second=(b,a) if choice=='source' else (a,b)
    meta={**first['meta'],**second['meta']}
    sources={}
    for k in meta:
        source=(second if k in second['meta'] else first)['sources']
        if k in source:
            sources[k]=source[k]
    return dict(meta=meta,sources=sources,identifiers={**first['identifiers'],**second['identifiers']})


def relocate_meta(c, moves, choice=None):
    """Transfer metadata for complete album moves and return their old/new IDs."""
    moved = {}
    for old, destinations in moves.items():
        if len(destinations) != 1 or old in destinations or c.execute('SELECT 1 FROM tracks WHERE album_id=? LIMIT 1', (old,)).fetchone():
            continue
        target = next(iter(destinations))
        merged=merge_values(merge_plan(c,old,target),choice)
        put(c,target,merged['meta'],merged['sources'],merged['identifiers'])
        c.execute('DELETE FROM album_meta WHERE album_id=?', (old,))
        moved[old] = target
    return moved
