"""Local same-file bilingual LRC resolver. Never writes sidecars."""
import re, unicodedata
from pathlib import Path
from backend.core.text import norm
from backend.library.paths import safe_path
from backend.library.paths import hidden_media_path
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
    t=library.queries.track(id)
    with library.database.connect() as c:
        artist=c.execute('SELECT lyrics_artist FROM tracks WHERE id=?',(id,)).fetchone()[0]
    return artist or t['artist'],t['title']

def matched_file(library,id):
    t=library.queries.track(id); p=library.settings.path(t); cfg=library.settings.config().get('lyrics',{}); choices=[]
    if cfg.get('sidecar',True): choices.append(('sidecar',p.parent,p.stem+'.lrc'))
    directory=cfg.get('directory','')
    if directory:
        artist,title=local_identity(library,id)
        choices.append(('directory',Path(directory),lyric_filename(artist,title)))
        # Keep previously supported filenames as fallback (e.g. colon on Linux).
        old=f'{artist} - {title}.lrc'
        if old!=lyric_filename(artist,title): choices.append(('directory',Path(directory),old))
    if cfg.get('priority')=='directory': choices.sort(key=lambda v:v[0]!='directory')
    for mode,parent,name in choices:
        f=find_exact(parent,name)
        if f and f.stat().st_size<=2*1024**2: return mode,f
    return None,None

def read_lrc(f):
    data=f.read_bytes()
    return data.decode('utf-16') if data.startswith((b'\xff\xfe',b'\xfe\xff')) else data.decode('utf-8-sig')

def lyric_offset(library, id):
    with library.database.connect() as c:
        row = c.execute('SELECT offset_ms FROM lyric_offsets WHERE track_id=?', (id,)).fetchone()
    return row[0] if row else 0


def save_lyric_offset(library, id, offset_ms):
    # Positive values advance the display. Store separately from the LRC time axis.
    if type(offset_ms) is not int or abs(offset_ms) > 2**53 - 1:
        raise ValueError('offset_ms must be a safe integer')
    with library.database.connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT 1 FROM tracks WHERE id=?',(id,)).fetchone(): raise KeyError('Track not found')
        if offset_ms:
            c.execute('INSERT INTO lyric_offsets(track_id,offset_ms) VALUES(?,?) '
                      'ON CONFLICT(track_id) DO UPDATE SET offset_ms=excluded.offset_ms', (id, offset_ms))
        else:
            c.execute('DELETE FROM lyric_offsets WHERE track_id=?', (id,))
    return {'offset_ms': offset_ms}


def resolve(library,id):
    mode,f=matched_file(library,id)
    return {'mode':mode,'file':f.name if f else None,
            'lines':parse_lrc(read_lrc(f)) if f else [],
            'offset_ms':lyric_offset(library,id)}
