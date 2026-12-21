"""Local same-file bilingual LRC resolver. Never writes sidecars."""
from backend.media import lyric_repository as repo
from backend.library.tracks import repository as tracks_repo
import re, unicodedata
from pathlib import Path
from backend.core.text import norm
from backend.library.paths import safe_path
from backend.library.paths import hidden_media_path
from backend.media.lyrics_contract import DEFAULT_LYRIC_PRIORITY, normalize_lyric_priority
STAMP=re.compile(r'\[(\d+):(\d{1,2})(?:[.:](\d{1,3}))?\]')
OFFSET=re.compile(r'^\[offset:\s*([+-]?\d+)\s*\]$',re.I)

def parse_lrc(text):
    events=[]; offset=0; previous=None
    for line in text.splitlines():
        line=line.strip('\ufeff\r\n'); off=OFFSET.match(line.strip())
        if off: offset=int(off[1]); previous=None; continue
        stamps=list(STAMP.finditer(line))
        if not stamps: previous=None; continue
        value=line[stamps[-1].end():].strip()
        times=[int(m[1])*60000+int(m[2])*1000+int((m[3] or '0').ljust(3,'0')) for m in stamps]
        if previous and previous[0]==times and previous[1] and value and not previous[2]:
            for row in previous[3]: row['translation']=value
            previous=(times,value,True,[]); continue
        rows=[{'time_ms':t,'text':value,'translation':''} for t in times]; events.extend(rows); previous=(times,value,False,rows)
    for row in events: row['time_ms']=max(0,row['time_ms']+offset)
    return sorted(events,key=lambda x:x['time_ms'])

def find_exact(parent,name):
    if not parent.is_dir(): return None
    if hidden_media_path(name) or '/' in name or '\\' in name or '\x00' in name: return None
    direct=parent/name
    if direct.is_file() and not direct.is_symlink(): return direct
    hits=[p for p in parent.iterdir() if norm(p.name)==norm(name) and p.is_file() and not p.is_symlink()]
    return hits[0] if len(hits)==1 else None

def lyric_filename(artist,title):
    # Original Lyrics Utilities.swift secureFileName convention.
    return re.sub(r'[\\/:*?"<>|\x00]', '_', f'{artist} - {title}.lrc')

def local_identity(library,id):
    with library.database.connect() as c:
        t=tracks_repo.get(c, id)
        if not t: raise KeyError('Track not found')
        artist=tracks_repo.lyrics_artist(c, id)
    return artist or t['artist'],t['title']

def _local_sources(library, id):
    """Build local LRC candidates in the configured source order."""
    with library.database.connect() as c:
        t=tracks_repo.get(c, id)
    if not t: raise KeyError('Track not found')
    p=library.settings.path(t)
    cfg=library.settings.config().get('lyrics',{})
    priority=cfg.get('priority', DEFAULT_LYRIC_PRIORITY)
    sources=[]
    artist_title=None
    for source_id in priority:
        if source_id=='sidecar_lrc':
            sources.append(('sidecar_lrc','sidecar',p.parent,p.stem+'.lrc'))
        elif source_id=='directory_lrc' and cfg.get('directory',''):
            if artist_title is None: artist_title=local_identity(library,id)
            artist,title=artist_title
            filename=lyric_filename(artist,title)
            sources.append(('directory_lrc','directory',Path(cfg['directory']),filename))
            # Keep the previously supported unsanitized filename as a fallback.
            old=f'{artist} - {title}.lrc'
            if old!=filename: sources.append(('directory_lrc','directory',Path(cfg['directory']),old))
    return sources


def resolve_local_source(library, id):
    """Resolve the first valid configured local LRC source."""
    for _,mode,parent,name in _local_sources(library,id):
        f=find_exact(parent,name)
        if f and f.stat().st_size<=2*1024**2:
            return mode,f
    return None,None


def matched_file(library,id):
    """Compatibility wrapper for callers that need the selected LRC file."""
    return resolve_local_source(library,id)

def read_lrc(f):
    data=f.read_bytes()
    return data.decode('utf-16') if data.startswith((b'\xff\xfe',b'\xfe\xff')) else data.decode('utf-8-sig')


def _metadata_lyrics(library, id):
    """Read optional static lyrics metadata without making playback depend on it."""
    from backend.metadata.read import track as read_track
    with library.database.connect() as c:
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='track_meta'").fetchone():
            return ''
        value = read_track(c, id).get('meta', {}).get('lyrics')
    if isinstance(value, list):
        value = value[0] if len(value) == 1 else ''
    return value if isinstance(value, str) and value.strip() else ''


def _plain_lines(text):
    return [{'time_ms': None, 'text': line, 'translation': ''}
            for line in text.splitlines()]


def _metadata_lines(text):
    timed = parse_lrc(text)
    return timed if timed else _plain_lines(text)


def _resolve_lrc_source(library, id, source_id):
    for candidate_id, mode, parent, name in _local_sources(library, id):
        if candidate_id != source_id: continue
        matched=find_exact(parent, name)
        if matched and matched.stat().st_size<=2*1024**2:
            return {'mode': mode, 'file': matched.name, 'lines': parse_lrc(read_lrc(matched))}
    return None


def _resolve_sidecar_lrc(library, id):
    return _resolve_lrc_source(library, id, 'sidecar_lrc')


def _resolve_directory_lrc(library, id):
    return _resolve_lrc_source(library, id, 'directory_lrc')


def _resolve_metadata_lyrics(library, id):
    text = _metadata_lyrics(library, id)
    if not text:
        return None
    return {
        'mode': 'metadata',
        'file': None,
        'lines': _metadata_lines(text),
    }


# Ordered source contract. Each resolver returns a complete lyric result or None.
LYRIC_SOURCE_RESOLVERS = {
    'sidecar_lrc': _resolve_sidecar_lrc,
    'directory_lrc': _resolve_directory_lrc,
    'metadata': _resolve_metadata_lyrics,
}

def lyric_offset(library, id):
    with library.database.connect() as c:
        row = repo.offset_row(c, id)
    return row[0] if row else 0


def save_lyric_offset(library, id, offset_ms):
    # Positive values advance the display. Store separately from the LRC time axis.
    if type(offset_ms) is not int or abs(offset_ms) > 2**53 - 1:
        raise ValueError('offset_ms must be a safe integer')
    with library.database.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if not tracks_repo.get(c, id): raise KeyError('Track not found')
        if offset_ms:
            repo.upsert_offset(c, id, offset_ms)
        else:
            repo.delete_offset(c, id)
    return {'offset_ms': offset_ms}


def resolve(library,id):
    result = None
    priority = library.settings.config().get('lyrics', {}).get('priority', DEFAULT_LYRIC_PRIORITY)
    for source_id in normalize_lyric_priority(priority):
        result = LYRIC_SOURCE_RESOLVERS[source_id](library, id)
        if result is not None:
            break
    return {**(result or {'mode': None, 'file': None, 'lines': []}),
            'offset_ms': lyric_offset(library, id)}
