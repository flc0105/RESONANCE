"""User-saved album metadata, independent of the derived album index."""
import json
import re
import unicodedata
from datetime import date
from .metadata_links import save_links, relocate_links

FIELDS = frozenset(('description', 'release_date', 'copyright', 'genre'))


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


def save_meta(library, album_id, meta, sources, track_changes=None, links=None):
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
        source = sources.get(key, 'manual')
        if not isinstance(source, str) or not source.strip() or len(source) > 100:
            raise ValueError('无效元数据来源')
        cleaned[key] = release_date(value) if key == 'release_date' else value
        provenance[key] = source.strip()
    with library.lock, library.db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT 1 FROM tracks WHERE album_id=? AND available=1 LIMIT 1', (album_id,)).fetchone():
            raise KeyError('专辑不存在')
        if links is not None:
            save_links(c, album_id, links)
        if track_changes is not None:
            from .track_meta import save_changes
            save_changes(c, album_id, track_changes)
        if cleaned:
            c.execute('INSERT INTO album_meta(album_id,meta,sources) VALUES(?,?,?) ON CONFLICT(album_id) DO UPDATE SET meta=excluded.meta,sources=excluded.sources',
                      (album_id, json.dumps(cleaned, ensure_ascii=False), json.dumps(provenance, ensure_ascii=False)))
        else:
            c.execute('DELETE FROM album_meta WHERE album_id=?', (album_id,))
    return {'meta': cleaned, 'sources': provenance}


def relocate_meta(c, moves):
    """Only transfer metadata after an entire indexed album moved to one new ID."""
    for old, destinations in moves.items():
        if len(destinations) != 1 or old in destinations or c.execute('SELECT 1 FROM tracks WHERE album_id=? LIMIT 1', (old,)).fetchone():
            continue
        target = next(iter(destinations))
        relocate_links(c, old, target)
        original = get_meta(c, old)
        if not original['meta']:
            continue
        existing = get_meta(c, target)
        if existing['meta'] and existing != original:
            raise ValueError('目标专辑已有不同元数据，请先处理冲突')
        if not existing['meta']:
            c.execute('UPDATE album_meta SET album_id=? WHERE album_id=?', (target, old))
        else:
            c.execute('DELETE FROM album_meta WHERE album_id=?', (old,))
