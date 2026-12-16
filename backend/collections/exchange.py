"""Portable playlist/favorites files and explicit, read-only match previews."""
from backend.library.tracks import repository as track_repo

from backend.library.tracks.repository import track_order
from backend.collections.favorites import repository as favorites_repo
import json
from collections import defaultdict
from pathlib import Path

from backend.core.text import norm
from backend.library.paths import safe_path
from backend.collections.playlists import repository as playlist_repo
from backend.collections.playlists.service import MAX_TRACKS, validate_track_ids

PLAYLIST = 'resonance.playlist'
FAVORITES = 'resonance.favorites'
FIELDS = ('library_id', 'relative_path', 'title', 'artist', 'album')
MAX_FILE_BYTES = 16 * 1024 * 1024


def export_collection(library, target, playlist_id, file_format, sort=''):
    if file_format not in ('json', 'm3u8'):
        raise ValueError('Invalid export format')
    with library.database.connect() as c:
        c.execute('BEGIN')
        if target == 'playlist':
            playlist = playlist_repo.get(c, playlist_id)
            if not playlist:
                raise KeyError('Playlist not found')
            name, kind = playlist['name'], PLAYLIST
            rows = playlist_repo.export_tracks(c, playlist_id)
        elif target == 'favorites':
            name, kind = '我的收藏', FAVORITES
            rows = favorites_repo.export_tracks(c,track_order(sort))
        else:
            raise ValueError('Invalid collection')
    if file_format == 'json':
        tracks = [dict(library_id=r['library_id'], relative_path=r['rel'], title=r['title'] or '',
                       artist=r['artist'] or '', album=r['album'] or '') for r in rows]
        text = json.dumps(dict(format=kind, name=name, tracks=tracks), ensure_ascii=False, indent=2)+'\n'
    else:
        libraries = {r['id']: r['path'] for r in library.settings.enabled_libraries()}
        lines = ['#EXTM3U']
        for r in rows:
            library_path = libraries.get(r['library_id'])
            if library_path is None:
                raise ValueError('存在已移除音乐库的曲目，无法导出绝对路径，请使用 JSON 导出。')
            path = str(Path(library_path) / r['rel'])
            if not Path(path).is_absolute() or any(ch in path for ch in '\r\n\x00'):
                raise ValueError('曲目路径无法写入 M3U8，请使用 JSON 导出。')
            label = ' - '.join(v for v in (r['artist'], r['title']) if v).replace('\r', ' ').replace('\n', ' ')
            lines.extend((f"#EXTINF:{int(r['duration'] or 0)},{label}", path))
        text = '\n'.join(lines)+'\n'
    return {'name': name, 'text': text}


def import_collection(library,target,ids,*,name=None,playlist_id=None):
    """Commit the explicitly selected current track IDs, in preview order."""
    validate_track_ids(ids)
    if not ids: raise ValueError('没有可导入的曲目')
    if target not in ('new','playlist','favorites'): raise ValueError('Invalid import target')
    if target=='new' and not isinstance(name,str): raise ValueError('Invalid playlist name')
    if target=='playlist' and (type(playlist_id) is not int or playlist_id<=0): raise ValueError('Invalid playlist ID')
    if not library.lock.acquire(blocking=False): raise ValueError('音乐库正在更新，请稍后重试')
    try:
        libraries={r['id']:r['path'] for r in library.settings.enabled_libraries() if r['online']}
        with library.database.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            for t in dict.fromkeys(ids):
                row=track_repo.import_location(c,t)
                try:
                    valid=row is not None and row['library_id'] in libraries and safe_path(libraries[row['library_id']],row['rel']).is_file()
                except (OSError,ValueError): valid=False
                if not valid: raise ValueError('曲目已不可用，请重新匹配后导入')
            if target=='favorites':
                added=favorites_repo.insert_favorites(c,reversed(list(dict.fromkeys(ids))))
                playlist_id=None
            else:
                if target=='new': playlist_id=library.playlists.create_in_transaction(c,name)
                added=library.playlists.add_in_transaction(c,playlist_id,ids,skip_duplicates=True)
        return {'playlist_id':playlist_id,'added':added,'duplicates':len(ids)-added}
    finally: library.lock.release()

def parse_collection(text, file_format):
    if file_format == 'json':
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            raise ValueError('无效的 JSON 文件') from None
        if (not isinstance(data, dict) or set(data) != {'format', 'name', 'tracks'}
                or data['format'] not in (PLAYLIST, FAVORITES) or not isinstance(data['name'], str)
                or not isinstance(data['tracks'], list)):
            raise ValueError('无效的 RESONANCE JSON 结构')
        entries = data['tracks']
        if any(not isinstance(row, dict) or set(row) != set(FIELDS)
               or any(not isinstance(row[k], str) for k in FIELDS) for row in entries):
            raise ValueError('无效的 JSON 曲目字段')
        name = data['name']
    elif file_format == 'm3u8':
        entries = []
        for line in text.split('\n'):
            line = line.removesuffix('\r')
            if not line.strip() or line.startswith('#'):
                continue
            path = Path(line)
            if not path.is_absolute() or '..' in path.parts or '\x00' in line:
                raise ValueError('M3U8 仅支持服务器绝对文件路径')
            entries.append({'path': str(path)})
        name = ''
    else:
        raise ValueError('Invalid import format')
    if len(entries) > MAX_TRACKS:
        raise ValueError(f'单次最多导入 {MAX_TRACKS} 首曲目')
    return name, entries


def metadata_key(row):
    values = tuple(norm((row[k] or '').strip()) for k in ('artist', 'title', 'album'))
    return values if all(values) else None


def preview_import(library, text, file_format, mode):
    if mode not in ('path', 'metadata') or (file_format == 'm3u8' and mode != 'path'):
        raise ValueError('Invalid match mode')
    name, entries = parse_collection(text, file_format)
    libraries = {r['id']: r for r in library.settings.enabled_libraries() if r['online']}
    def key(entry):
        if mode == 'metadata':
            return metadata_key(entry)
        if file_format == 'json':
            return entry['library_id'], entry['relative_path']
        return entry['path']
    keys = {key(entry) for entry in entries} - {None}
    matches = defaultdict(list)
    candidates = {}
    with library.database.connect() as c:
        for row in track_repo.import_candidates(c):
            library_row = libraries.get(row['library_id'])
            if library_row is None:
                continue
            if mode == 'metadata':
                candidate_key = metadata_key(row)
            elif file_format == 'json':
                candidate_key = row['library_id'], row['rel']
            else:
                candidate_key = str(Path(library_row['path']) / row['rel'])
            if candidate_key not in keys:
                continue
            # Only check indexed paths within configured music roots. Never open
            # a location supplied by an imported file.
            try:
                if not safe_path(library_row['path'], row['rel']).is_file():
                    continue
            except (OSError, ValueError):
                continue
            matches[candidate_key].append(row['id'])
            candidates[row['id']] = dict(row, library_name=library_row['name'])
    return {'name': name, 'entries': [dict(entry, candidates=matches.get(key(entry), [])) for entry in entries],
            'candidates': candidates}
