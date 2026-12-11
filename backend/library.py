"""Source library index. Original writes are isolated in the explicit FLAC Manager."""
import hashlib, json, os, re, sqlite3, unicodedata, threading, stat
from pathlib import Path, PurePosixPath
from contextlib import contextmanager
from mutagen import File, MutagenError
from mutagen.flac import FLAC
from mutagen.mp4 import MP4
from .collections import Collections
from .media_paths import hidden_media_path
from .events import EventBus
from .streaming import settings as streaming_settings
from .sources import detect_source, SOURCE_POLICY_VERSION
from .artwork import index_stamp, select_cover
from .artist_artwork import ArtistArtwork
from .artist_index import ArtistIndex, ArtistRules, parse_artist_id, name_key
from .album_meta import get_meta
from . import album_meta, track_meta, effective_metadata, genre_index, composer_index
from .library_schema import TRACK_SCHEMA, TRACK_INDEXES, LIBRARY_SCHEMA, ALBUM_TRIGGERS

EXT = {'.flac', '.m4a', '.mp4', '.mp3', '.aac', '.wav', '.ogg', '.opus', '.aiff', '.aif'}

def norm(s): return unicodedata.normalize('NFC', str(s)).casefold()
def ident(*parts): return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[:32]
def scan_stamp(path, priority, memo=None): return f"{SOURCE_POLICY_VERSION}:{index_stamp(path,priority,memo)}"
def number(s):
    m = re.match(r'\s*(\d+)', str(s or ''))
    return int(m.group(1)) if m else 0


def album_year_key(raw_tags, date, rel):
    """Rank a display year without changing stored dates or album identities."""
    def year(value):
        match = re.match(r'^([0-9]{4})(?=$|[-/. T])', str(value or '').strip())
        return match[1] if match and match[1] != '0000' else ''

    fields = {}
    aliases = {'©day': 'date', 'tdrc': 'date', 'tyer': 'year', 'tdor': 'originaldate'}
    for key, value in json.loads(raw_tags or '[]'):
        key = norm(key)
        fields.setdefault(aliases.get(key, key), []).append(value)
    for rank, key in enumerate(('year', 'date', 'originaldate')):
        for value in fields.get(key, []):
            if result := year(value):
                return str(rank) + result
    if result := year(date):
        return '3' + result
    # Same closest-directory fallback as source detection; never inspect filenames.
    for part in reversed(PurePosixPath(rel).parts[:-1]):
        for result in re.findall(r'\(([0-9]{4})\)', part):
            if result != '0000':
                return '4' + result
    return None


def safe_path(root, rel):
    base = Path(root).resolve(strict=True)
    rel = Path(rel)
    if rel.is_absolute() or '..' in rel.parts or hidden_media_path(rel): raise ValueError('Invalid path')
    p = (base / rel).resolve(strict=True)
    if not p.is_relative_to(base): raise ValueError('Path outside library')
    if hidden_media_path(p.relative_to(base)): raise ValueError('Invalid path')
    return p

def atomic_json(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(tmp, p)

class DuplicatePlaylistTrack(ValueError):
    """A request would insert a track more than once into the same playlist."""


class Library:
    def __init__(self, data, config):
        self.data = Path(data).resolve(); self.data.mkdir(parents=True, exist_ok=True)
        self.art = self.data / 'artwork'; self.art.mkdir(exist_ok=True)
        self.config_file = Path(config).resolve()
        self.lock = threading.Lock(); self.status_lock = threading.Lock()
        self.status = dict(running=False, processed=0, indexed=0, errors=[], error_count=0, message='Ready')
        self.events = EventBus()
        self.events.publish(**{'scan.state': self.status})
        with self.db() as c:
            c.execute('PRAGMA journal_mode=WAL')
            c.executescript("BEGIN;\n" + TRACK_SCHEMA + TRACK_INDEXES + LIBRARY_SCHEMA + ALBUM_TRIGGERS + '''
            CREATE TABLE IF NOT EXISTS lyric_offsets(track_id TEXT PRIMARY KEY, offset_ms INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS playlists(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS playlist_items(id INTEGER PRIMARY KEY AUTOINCREMENT, playlist_id INTEGER NOT NULL REFERENCES playlists(id) ON DELETE CASCADE, track_id TEXT NOT NULL, position INTEGER NOT NULL);
            CREATE INDEX IF NOT EXISTS ix_playlist ON playlist_items(playlist_id,position);
            COMMIT;
            ''')
        with self.db() as c:
            genre_index.initialize(c)
        self.collections = Collections(self)
        self.artists = ArtistIndex(self, ArtistRules(self.config()['artist_rules']))
        with self.db() as c:
            composer_index.initialize(c)
        self.artist_artwork = ArtistArtwork(self)
    @contextmanager
    def db(self):
        c = sqlite3.connect(self.data/'library.sqlite3', timeout=30); c.row_factory=sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON'); c.execute('PRAGMA busy_timeout=30000')
        c.execute('PRAGMA recursive_triggers=ON')
        try:
            with c: yield c
        finally: c.close()
    def config(self):
        cfg=json.loads(self.config_file.read_text(encoding='utf-8')) if self.config_file.exists() else {'roots':[], 'lyrics':{'sidecar':True,'directory':'','priority':'sidecar'}}
        cfg['artwork']={'priority':'embedded' if (cfg.get('artwork') or {}).get('priority')=='embedded' else 'directory'}
        cfg['streaming']=streaming_settings(cfg.get('streaming'))
        cfg['artist_rules']=ArtistRules(cfg.get('artist_rules')).config
        return cfg
    def roots(self):
        return [dict(r, id=ident(r['path']), online=Path(r['path']).is_dir()) for r in self.config().get('roots',[])]
    def set_config(self, v):
        if not isinstance(v,dict) or not isinstance(v.get('roots'),list): raise ValueError('roots must be a list')
        roots=[]; seen=set()
        for r in v['roots']:
            if not isinstance(r,dict) or not isinstance(r.get('path'),str) or not r['path'].strip(): raise ValueError('Invalid root')
            p=Path(r['path']).expanduser()
            if not p.is_absolute(): raise ValueError('Use absolute paths')
            p=str(p.resolve()); name=str(r.get('name') or Path(p).name or p).strip()
            if p in seen: continue
            if Path(p)==self.data or self.data.is_relative_to(Path(p)) or Path(p).is_relative_to(self.data) or self.config_file.is_relative_to(Path(p)): raise ValueError('Library and application data must be separate')
            if any(Path(p).is_relative_to(Path(q)) or Path(q).is_relative_to(Path(p)) for q in seen): raise ValueError('Music roots must not overlap')
            roots.append({'name':name,'path':p}); seen.add(p)
        l=v.get('lyrics',{}); directory=str(l.get('directory','')).strip()
        if directory:
            p=Path(directory).expanduser()
            if not p.is_absolute(): raise ValueError('Lyrics directory must be absolute')
            directory=str(p.resolve())
        artwork=v.get('artwork',self.config()['artwork'])
        if not isinstance(artwork,dict) or artwork.get('priority') not in ('directory','embedded'): raise ValueError('Invalid artwork priority')
        out={'streaming':streaming_settings(v.get('streaming',self.config()['streaming'])),'artwork':{'priority':artwork['priority']},'roots':roots,'lyrics':{'sidecar':bool(l.get('sidecar',True)), 'directory':directory,'priority':'directory' if l.get('priority')=='directory' else 'sidecar'}}
        rules=ArtistRules(v.get('artist_rules',self.config()['artist_rules']))
        out['artist_rules']=rules.config
        with self.lock:
            ids=[ident(r['path']) for r in roots]
            with self.db() as c:
                c.execute('BEGIN IMMEDIATE')
                if rules.config != self.artists.rules.config:
                    plan, pending = self.artists.confirm_plan(c,rules,v.get('artist_merge'))
                    if pending:
                        c.rollback()
                        return pending
                    self.artists.apply_rules(c,rules,plan)
                if ids: c.execute('UPDATE tracks SET available=0 WHERE root NOT IN ('+','.join('?'*len(ids))+')',ids)
                else: c.execute('UPDATE tracks SET available=0')
                self._commit_config(c,out)
            self.artists.rules=rules
        return out
    def _commit_config(self, c, config):
        previous = self.config_file.read_bytes() if self.config_file.exists() else None
        atomic_json(self.config_file, config)
        try:
            c.commit()
        except BaseException:
            if previous is None:
                self.config_file.unlink()
            else:
                atomic_json(self.config_file,json.loads(previous))
            raise

    def set_artist_aliases(self, identity, aliases, confirmed_merges=None):
        if not isinstance(aliases,list) or any(not isinstance(v,str) or not v.strip() for v in aliases):
            raise ValueError('Invalid artist aliases')
        aliases=list(dict.fromkeys(v.strip() for v in aliases))
        if not self.lock.acquire(blocking=False): raise ValueError('Wait for current library operation')
        try:
            config=self.config()
            with self.db() as c:
                c.execute('BEGIN IMMEDIATE')
                artist=self.artists.require(c,identity)
                name=artist['name']
                current=self.artists.rules
                composer_index.refresh(c,self.artists)
                if current.canonical(name)!=name or not (self.artists.facets(c,'all',identity) or self.artists.facets(c,'composer',identity)):
                    raise KeyError('Artist not found')
                other={alias:target for alias,target in current.aliases.items() if target!=name}
                conflicts={name_key(alias):target for alias,target in other.items()}
                for alias in aliases:
                    key=name_key(alias)
                    if alias==name: raise ValueError('别名不能与艺术家名称相同')
                    if key in conflicts:
                        raise ValueError(f'别名 {alias} 已归属于 {conflicts[key]}')
                    if key in {name_key(target) for target in other.values()} and not any(name_key(r[0])==key for r in c.execute('SELECT name FROM artists')):
                        raise ValueError(f'名称 {alias} 仍是其他别名的归并目标')
                rules=ArtistRules(dict(config['artist_rules'],aliases={**other,**dict.fromkeys(aliases,name)}))
                if rules.config!=current.config:
                    plan,pending=self.artists.confirm_plan(c,rules,confirmed_merges)
                    if pending:
                        c.rollback()
                        return pending
                    self.artists.apply_rules(c,rules,plan)
                    composer_index.refresh(c,self.artists,rules)
                    config['artist_rules']=rules.config
                    self._commit_config(c,config)
                active=bool(self.artists.facets(c,'all',identity) or self.artists.facets(c,'composer',identity))
            self.artists.rules=rules
            return {'aliases':rules.aliases_for(name),'active':active}
        finally:
            self.lock.release()

    def get_root(self, root):
        r=next((r for r in self.roots() if r['id']==root),None)
        if not r: raise KeyError('Unknown root')
        return r
    def path(self,t): return safe_path(self.get_root(t['root'])['path'],t['rel'])
    def cover(self, audio, p, priority=None, memo=None):
        return select_cover(audio,p,self.art,priority or self.config()['artwork']['priority'],memo)
    def read_track(self, p, r, rel, st, priority=None, stamp=None, memo=None):
        priority=priority or self.config()['artwork']['priority']
        stamp=stamp if stamp is not None else scan_stamp(p,priority)
        a=File(p)
        if a is None or not getattr(a,'info',None): raise ValueError('Unsupported audio')
        tags=a.tags or []; raw=[]; fields={}
        if isinstance(a,FLAC):
            for k,v in tags: raw.append([k,str(v)]); fields.setdefault(norm(k),[]).append(str(v))
        else:
            aliases={'©nam':'title','©ART':'artist','aART':'albumartist','©alb':'album','©day':'date','trkn':'tracknumber','disk':'discnumber','TIT2':'title','TPE1':'artist','TPE2':'albumartist','TALB':'album','TDRC':'date','TRCK':'tracknumber','TPOS':'discnumber','COMM':'comment','©cmt':'comment'}
            if hasattr(tags,'items'):
                for k,v in tags.items():
                    if k=='covr' or str(k).startswith('APIC'): continue
                    values=getattr(v,'text',v); values=values if isinstance(values,list) else [values]
                    for val in values:
                        if isinstance(val,bytes): continue
                        val='/'.join(map(str,val)) if isinstance(val,tuple) else str(val)
                        raw.append([str(k),val]); fields.setdefault(norm(aliases.get(k,k)),[]).append(val)
        def get(*keys, default=''):
            return next((fields[k][0] for k in keys if fields.get(k) and fields[k][0]),default)
        artist=' / '.join(fields.get('artist',[])) or 'Unknown Artist'; title=get('title',default=p.stem)
        album=get('album'); aa=get('albumartist','album artist',default=artist); date=get('date','year','originaldate')
        info=a.info; bits=int(getattr(info,'bits_per_sample',0) or 0); rate=int(getattr(info,'sample_rate',0) or 0)
        codec='FLAC' if isinstance(a,FLAC) else ('ALAC' if 'alac' in str(getattr(info,'codec','')).lower() else 'AAC') if isinstance(a,MP4) else p.suffix[1:].upper()
        duration=float(getattr(info,'length',0) or 0); bitrate=int(getattr(info,'bitrate',0) or (st.st_size*8/duration if duration else 0))
        source=detect_source(fields,rel)
        release=get('musicbrainz_albumid','albumid','album_id','upc','barcode')
        # Metadata-driven grouping, no required directory naming. Missing album becomes a single.
        album_id=ident(r['id'],norm(aa),norm(album),source,release) if album else ident(r['id'],rel)
        album=album or title
        return dict(id=ident(r['id'],rel),root=r['id'],rel=rel,size=st.st_size,mtime=st.st_mtime_ns,title=title,artist=artist,album=album,albumartist=aa,date=date,disc=number(get('discnumber','disc')),track=number(get('tracknumber','track')),duration=duration,codec=codec,bits=bits,rate=rate,channels=int(getattr(info,'channels',0) or 0),bitrate=bitrate,cover=self.cover(a,p,priority,memo),index_stamp=stamp,album_id=album_id,source=source or 'Unknown',search=norm(' '.join([title,artist,album,aa,date,rel,source])),tags=json.dumps(raw,ensure_ascii=False),lyrics_artist=get('artist',default=artist),available=1)
    def _update(self, **v):
        with self.status_lock:
            self.status.update(v)
            self.events.publish(**{'scan.state': self.status})
    def _error(self,msg):
        with self.status_lock:
            self.status['error_count']+=1
            if len(self.status['errors'])<100: self.status['errors'].append(str(msg))
    def scan_status(self):
        with self.status_lock: return json.loads(json.dumps(self.status))
    def scan_targets(self, root=None, folder=None):
        if root is None:
            if folder is not None: raise ValueError('Folder requires a library root')
            return [(r, '', Path(r['path'])) for r in self.roots()]
        if not isinstance(root, str) or not root: raise ValueError('Invalid library root')
        if folder is not None and not isinstance(folder, str): raise ValueError('Invalid folder')
        r=self.get_root(root); base=Path(r['path']); rel=Path(folder or '')
        if rel.is_absolute() or '..' in rel.parts or hidden_media_path(rel): raise ValueError('Invalid path')
        if not rel.parts: return [(r, '', base)]
        target=safe_path(base, rel)
        if any(base.joinpath(*rel.parts[:i]).is_symlink() for i in range(1,len(rel.parts)+1)):
            raise ValueError('Symbolic link directories are not scanned')
        if not target.is_dir(): raise NotADirectoryError(str(target))
        return [(r, rel.as_posix()+'/', base/rel)]
    def start_scan(self, force=False, root=None, folder=None):
        if not self.lock.acquire(blocking=False): return False
        try:
            if root is not None or folder is not None: self.scan_targets(root,folder)
        except Exception:
            self.lock.release(); raise
        self._update(running=True,processed=0,indexed=0,errors=[],error_count=0,message='Scanning')
        try:
            threading.Thread(target=self.scan,args=(force,True,root,folder),daemon=True).start()
        except Exception as e:
            self._error(e); self._finish_scan('Scan failed'); raise
        return True
    def _finish_scan(self, message):
        # Release the scan lock before notifying clients, but serialize the final
        # state with the next scan's initial state. All index commits are done.
        with self.status_lock:
            self.status.update(running=False, message=message)
            self.lock.release()
            self.events.publish(**{'scan.state': self.status, 'library.changed': self.status})
    def index_track(self, c, track):
        """Shared library write path for scanning and explicit metadata editing."""
        # A failed track write must not leave a partially updated membership.
        if not c.in_transaction: c.execute('BEGIN')
        c.execute('SAVEPOINT index_track')
        try:
            keys=list(track)
            updates=','.join(f"{k}=excluded.{k}" for k in keys if k not in ('id','added_at'))
            c.execute(f"INSERT INTO tracks({','.join(keys)}) VALUES({','.join('?'*len(keys))}) ON CONFLICT(id) DO UPDATE SET {updates}",[track[k] for k in keys])
            self.artists.replace_track(c, track)
        except Exception:
            c.execute('ROLLBACK TO index_track')
            raise
        finally:
            c.execute('RELEASE index_track')
    def scan(self, force=False, locked=False, root=None, folder=None):
        if not locked:
            self.lock.acquire(); self._update(running=True,processed=0,indexed=0,errors=[],error_count=0,message='Scanning')
        message='Scan failed'
        try:
            targets=self.scan_targets(root,folder)
            if root is None:
                ids=[r['id'] for r,_,_ in targets]
                with self.db() as c:
                    if ids: c.execute('UPDATE tracks SET available=0 WHERE available<>0 AND root NOT IN ('+','.join('?'*len(ids))+')',ids)
                    else: c.execute('UPDATE tracks SET available=0 WHERE available<>0')
            processed=indexed=0
            priority=self.config()['artwork']['priority']; artwork_memo={}
            for r,prefix,target in targets:
                base=Path(r['path']); seen=set(); walk_errors=[]
                if not r['online']:
                    if not prefix:
                        with self.db() as c: c.execute('UPDATE tracks SET available=0 WHERE root=? AND available<>0',(r['id'],))
                    self._error(f"Offline: {r['name']}"); continue
                # Binary path range uses ix_root, without LIKE case folding or wildcards.
                where='root=?'; params=[r['id']]
                if prefix:
                    where+=' AND rel>=? AND rel<?'; params.extend((prefix,prefix[:-1]+'0'))
                with self.db() as c: old={x['rel']:x for x in c.execute('SELECT rel,size,mtime,index_stamp,available FROM tracks WHERE '+where,params)}
                # If the mounted root or target is replaced during traversal, do not
                # infer missing files from the incomplete directory snapshot.
                def directory_identity(path):
                    st=path.stat(); return st.st_dev,st.st_ino
                try:
                    identity=(directory_identity(base),directory_identity(target))
                except OSError as e:
                    self._error(e); continue
                with self.db() as c:
                    for entry in self.scan_files(target,walk_errors):
                        p=Path(entry.path); rel=p.relative_to(base).as_posix(); seen.add(rel); processed+=1
                        prev=old.get(rel)
                        try:
                            st=entry.stat(follow_symlinks=False); stamp=scan_stamp(p,priority,artwork_memo)
                            if not force and prev and st.st_size==prev['size'] and st.st_mtime_ns==prev['mtime'] and stamp==prev['index_stamp']:
                                if not prev['available']: c.execute('UPDATE tracks SET available=1 WHERE root=? AND rel=?',(r['id'],rel))
                            else:
                                t=self.read_track(p,r,rel,st,priority,stamp,artwork_memo)
                                self.index_track(c,t); indexed+=1
                        except Exception as e:
                            self._error(f'{rel}: {e}')
                            if prev and prev['available']: c.execute('UPDATE tracks SET available=0 WHERE root=? AND rel=?',(r['id'],rel))
                        if processed%50==0:
                            if c.in_transaction: c.commit()
                            self._update(processed=processed,indexed=indexed)
                    try:
                        if identity!=(directory_identity(base),directory_identity(target)):
                            walk_errors.append(f'Directory changed during scan: {target}')
                    except OSError as e: walk_errors.append(e)
                    if not walk_errors and base.is_dir() and target.is_dir():
                        missing=[(r['id'],rel) for rel in old.keys()-seen if old[rel]['available']]
                        if missing: c.executemany('UPDATE tracks SET available=0 WHERE root=? AND rel=?',missing)
                    else:
                        for e in walk_errors: self._error(e)
                self._update(processed=processed,indexed=indexed)
            message='Scan complete'
        except Exception as e:
            self._error(e); message='Scan failed'
        finally:
            self._finish_scan(message)
    @staticmethod
    def scan_files(target, errors):
        # DirEntry reuses directory-entry attributes; never follow symbolic links.
        pending=[target]
        while pending:
            directory=pending.pop()
            try:
                if directory.is_symlink(): raise ValueError(f'Symbolic link directory: {directory}')
                with os.scandir(directory) as entries:
                    for entry in entries:
                        if hidden_media_path(entry.name): continue
                        try:
                            if entry.is_dir(follow_symlinks=False): pending.append(Path(entry.path))
                            elif Path(entry.name).suffix.lower() in EXT and entry.is_file(follow_symlinks=False): yield entry
                        except OSError as e: errors.append(e)
            except (OSError,ValueError) as e: errors.append(e)
    def public(self,row, raw=False):
        d=dict(row); d.pop('search',None); d.pop('lyrics_artist',None); d.pop('index_stamp',None)
        t=d.pop('tags',None)
        if raw: d['tags']=json.loads(t or '[]')
        return d
    def public_tracks(self,c,rows,raw=False):
        rows=list(rows)
        credits=self.artists.credits(c,rows)
        metadata=track_meta.for_rows(c,rows,self.artists.rules.protected)
        items = [dict(self.public(row,raw),track_meta=metadata[row['id']],**credits[row['id']]) for row in rows]
        if raw:
            albums = {aid:get_meta(c,aid) for aid in {r['album_id'] for r in rows}}
            for row, item in zip(rows,items):
                item['credits'] = effective_metadata.credits(row, metadata[row['id']], albums[row['album_id']])
        return items
    def artist_credits(self, ids):
        if not isinstance(ids,list) or not 1<=len(ids)<=500 or any(not isinstance(t,str) or not t or len(t)>128 for t in ids):
            raise ValueError('Invalid track IDs')
        with self.db() as c:
            c.execute('BEGIN')
            rows=c.execute('SELECT id,artist,albumartist,tags FROM tracks WHERE id IN ('+','.join('?' for _ in ids)+')',ids).fetchall()
            credits=self.artists.credits(c,rows)
            return [dict(id=row['id'],**credits[row['id']]) for row in rows]
    def track(self,id,raw=False):
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE' if raw else 'BEGIN')
            row=c.execute('SELECT * FROM tracks WHERE id=?',(id,)).fetchone()
            if not row: raise KeyError('Track not found')
            result=self.public_tracks(c,[row],raw)[0]
            if raw and row['available'] and result['credits']['composer']:
                composer_index.refresh(c,self.artists)
                identities={track_meta.name_key(r['name']):r['id'] for r in c.execute('SELECT a.id,a.name FROM artists a JOIN track_composers m ON m.artist_id=a.id WHERE m.track_id=?',(id,))}
                result['composer_links']=[{'text':name,'id':identities[track_meta.name_key(self.artists.rules.canonical(name))]} for name in result['credits']['composer'] if track_meta.name_key(self.artists.rules.canonical(name)) in identities]
        if raw and result['codec']=='FLAC' and result['available']:
            # Read only the stored FLAC metadata; no PCM decoding or source writes.
            try:
                audio=FLAC(self.path(result))
                result['audio_md5']=f'{audio.info.md5_signature:032x}'
                result['vendor']=audio.tags.vendor if audio.tags is not None else ''
            except (OSError, ValueError, KeyError, MutagenError):
                pass  # Keep the indexed information usable when the file is unavailable.
        return result
    # Exact stored artist/title equality; no album, source or checksum constraint.
    # The covering index keeps this lookup independent of the displayed page.
    RELATED_COUNT = """(SELECT count(*) FROM tracks other
        WHERE other.available=1 AND other.artist=tracks.artist AND other.title=tracks.title
        AND other.id<>tracks.id AND trim(tracks.artist)<>'' AND trim(tracks.title)<>'') AS related_count"""

    def related_tracks(self,id):
        with self.db() as c:
            row=c.execute('SELECT artist,title FROM tracks WHERE id=?',(id,)).fetchone()
            if not row: raise KeyError('Track not found')
            if not (row['artist'] or '').strip() or not (row['title'] or '').strip(): return []
            rows=c.execute("""SELECT id,album_id,album,albumartist,artist,title,source,cover,codec,bits,rate,disc,track,rel
                FROM tracks WHERE available=1 AND artist=? AND title=? AND id<>?
                ORDER BY albumartist COLLATE NOCASE,album COLLATE NOCASE,album_id,disc,track,rel,id""",
                (row['artist'],row['title'],id)).fetchall()
        return [dict(x) for x in rows]

    def _unavailable_roots(self):
        roots={}
        for root in self.config()['roots']:
            try: online=Path(root['path']).is_dir()
            except OSError: online=None
            roots[ident(root['path'])]=(root['path'],online)
        return roots

    @staticmethod
    def _unavailable_reason(row, roots):
        root=roots.get(row['root'])
        if root is None: return 'removed'
        path,online=root
        if online is None: return 'unknown'
        if not online: return 'offline'
        try: safe_path(path,row['rel'])
        except FileNotFoundError: return 'missing'
        except (OSError,ValueError,RuntimeError): return 'unknown'
        return 'present'

    def _unavailable_reasons(self, rows):
        roots=self._unavailable_roots()
        reasons={r['id']:self._unavailable_reason(r,roots) for r in rows}
        # Do not treat a root that disappeared during the check as missing files.
        current=self._unavailable_roots()
        for row in rows:
            root=row['root']
            if root in roots and roots[root]!=current.get(root): reasons[row['id']]='unknown'
        return reasons

    def unavailable_tracks(self, q='', limit=50, offset=0, personal='all'):
        if personal not in ('all','personal','empty'): raise ValueError('Invalid personal data filter')
        present='tracks.id IN ('+self.collections.unavailable_personal_ids_sql()+')'
        where='available=0'; args=[]
        if q:
            where+=" AND instr(search,?)>0"; args.append(norm(q))
        with self.db() as c:
            c.execute('BEGIN')
            counts=c.execute('SELECT count(*) AS total, coalesce(sum('+present+'),0) AS personal FROM tracks WHERE '+where,args).fetchone()
            if personal!='all': where+=' AND '+('NOT ' if personal=='empty' else '')+'('+present+')'
            total=counts['total'] if personal=='all' else counts['personal'] if personal=='personal' else counts['total']-counts['personal']
            rows=c.execute('SELECT tracks.*, '+self.RELATED_COUNT+', ('+present+') AS has_personal_data FROM tracks WHERE '+where+
                           ' ORDER BY albumartist COLLATE NOCASE,album COLLATE NOCASE,disc,track,rel,id LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()
            items=self.public_tracks(c,rows)
        reasons=self._unavailable_reasons(rows)
        return {'items':[dict(r,has_personal_data=bool(r['has_personal_data']),unavailable_reason=reasons[r['id']]) for r in items],
                'total':total,'counts':{'all':counts['total'],'personal':counts['personal'],'empty':counts['total']-counts['personal']}}

    def _removal_plan(self,c,ids,safe_only):
        if ids is not None and (not isinstance(ids,list) or not ids or any(not isinstance(i,str) or not i for i in ids)):
            raise ValueError('Invalid track selection')
        if type(safe_only) is not bool or (ids is None and not safe_only): raise ValueError('Invalid removal scope')
        selected=set(ids) if ids is not None else None
        present='tracks.id IN ('+self.collections.unavailable_personal_ids_sql()+')'
        track_present='tracks.id IN ('+self.collections.personal_track_ids_sql()+')'
        rows=[r for r in c.execute('SELECT id,root,rel,album_id,album,albumartist,size,mtime,('+present+') AS personal,('+track_present+') AS track_personal FROM tracks WHERE available=0 ORDER BY id') if selected is None or r['id'] in selected]
        if selected is not None and selected!={r['id'] for r in rows}: raise ValueError('曲目状态已变化，请重新选择')
        reasons=self._unavailable_reasons(rows)
        eligible=[r for r in rows if not safe_only or reasons[r['id']] in ('missing','removed')]
        ids=[r['id'] for r in eligible]
        selected_ids=set(ids)
        albums=[]
        for aid in sorted({r['album_id'] for r in eligible if r['album_id']}):
            members={r[0] for r in c.execute('SELECT id FROM tracks WHERE album_id=?',(aid,))}
            if not members<=selected_ids:
                continue
            data=album_meta.snapshot(c,aid)
            row=next(r for r in eligible if r['album_id']==aid)
            albums.append(dict(id=aid,album=row['album'],artist=row['albumartist'],tracks=len(members),**data))
        signature=ident([dict(r) for r in eligible],[(i,reasons[i]) for i in ids],albums,
                        self.collections.track_data_snapshot(c,ids),safe_only)
        return {'ids':ids, 'personal':sum(r['personal'] for r in eligible),
                'albums':albums,'signature':signature,'track_personal':sum(r['track_personal'] for r in eligible),
                'protected':len(rows)-len(eligible),'offline':sum(reasons[r['id']]=='offline' for r in eligible),
                'uncertain':sum(reasons[r['id']] in ('unknown','present') for r in eligible),'safe_only':safe_only}

    def removal_preview(self,ids=None):
        with self.db() as c:
            c.execute('BEGIN')
            return self._removal_plan(c,ids,ids is None)

    def remove_unavailable(self,ids,safe_only=False,personal=None,signature=None):
        if not isinstance(ids,list) or not ids or type(personal) is not int: raise ValueError('Invalid removal preview')
        if not self.lock.acquire(blocking=False): raise ValueError('音乐库正在更新，请稍后重试')
        try:
            with self.db() as c:
                c.execute('BEGIN IMMEDIATE')
                plan=self._removal_plan(c,ids,safe_only)
                if plan['protected'] or plan['personal']!=personal or plan['signature']!=signature: raise ValueError('曲目状态或个人数据已变化，请重新预览')
                self.collections.remove_track_data(c,plan['ids'])
                c.executemany('DELETE FROM tracks WHERE id=?',((id,) for id in plan['ids']))
                album_ids=[a['id'] for a in plan['albums']]
                self.collections.remove_album_data(c,album_ids)
                c.executemany('DELETE FROM album_meta WHERE album_id=?',((aid,) for aid in album_ids))
            self.events.publish(**{'collection.changed': {'removed':len(plan['ids'])}})
            return {'removed':len(plan['ids'])}
        finally: self.lock.release()

    def _merge_summary(self, c, id):
        row=c.execute('SELECT * FROM tracks WHERE id=?',(id,)).fetchone()
        if row is None: raise KeyError('Track not found')
        t=self.public(row)
        t['saved_track_meta']=track_meta.saved(c,id)
        t['track_meta']=track_meta.effective(row,t['saved_track_meta'],self.artists.rules.protected)
        t['favorite']=bool(c.execute('SELECT 1 FROM favorites WHERE track_id=?',(id,)).fetchone())
        t['plays']=c.execute('SELECT count(*) FROM play_events WHERE track_id=? AND counted_at IS NOT NULL',(id,)).fetchone()[0]
        t['playlists']=[dict(r) for r in c.execute('SELECT DISTINCT p.id,p.name FROM playlists p JOIN playlist_items i ON i.playlist_id=p.id WHERE i.track_id=? ORDER BY p.id',(id,))]
        offset=c.execute('SELECT offset_ms FROM lyric_offsets WHERE track_id=?',(id,)).fetchone()
        t['offset_ms']=offset[0] if offset else None
        root=next((r for r in self.config()['roots'] if ident(r['path'])==t['root']),None)
        t['root_name']=root['name'] if root else t['root']
        return t

    def _same_indexed_file(self, old, source_path, target):
        # A case/Unicode spelling change can leave an old path readable on
        # case-insensitive or normalization-insensitive filesystems.
        if (target['id']==old['id'] or target['available']!=1 or
                target['root']!=old['root'] or norm(target['rel'])!=norm(old['rel'])):
            return False
        try:
            p=self.path(target)
            return source_path.is_file() and p.is_file() and source_path.samefile(p)
        except (KeyError,OSError,ValueError,RuntimeError):
            return False

    def _merge_files(self, c, old, target=None):
        # Merge records, not files. A readable source is protected unless the
        # selected available index identifies the same physical file.
        if old['available']!=0: raise ValueError('只能合并失效曲目')
        aliases=[]
        try: source_path=self.path(old)
        except (KeyError,OSError,ValueError): pass
        else:
            if source_path.exists():
                if target is not None:
                    if not self._same_indexed_file(old,source_path,target):
                        raise ValueError('原文件仍存在，只能合并到同一文件的可用记录')
                else:
                    alias_ids=[row['id'] for row in c.execute(
                        'SELECT id,root,rel,available FROM tracks WHERE root=? AND available=1 AND id<>?',(old['root'],old['id']))
                        if self._same_indexed_file(old,source_path,row)]
                    aliases=[self.public(c.execute('SELECT * FROM tracks WHERE id=?',(id,)).fetchone()) for id in alias_ids]
                    if not aliases:
                        raise ValueError('原文件仍存在，但没有对应的可用索引，请检查完整重扫的扫描日志')
        if target is not None:
            if target['id']==old['id'] or target['available']!=1: raise ValueError('请选择可用的目标曲目')
            try: p=self.path(target)
            except (KeyError,OSError,ValueError): raise ValueError('目标文件不可用') from None
            if not p.is_file(): raise ValueError('目标文件不可用')
            with p.open('rb') as f:
                st=os.fstat(f.fileno())
                if not stat.S_ISREG(st.st_mode) or st.st_size==0: raise ValueError('目标文件不可用')
                if (st.st_size,st.st_mtime_ns)!=(target['size'],target['mtime']): raise ValueError('目标文件已变化，请先刷新索引')
        return aliases

    def _track_merge_plan(self,c,old,new):
        a,b=old['album_id'],new['album_id']
        result={'metadata_conflicts':track_meta.metadata_conflicts(old['saved_track_meta'],new['saved_track_meta'])}
        if a!=b:
            album=album_meta.merge_plan(c,a,b)
            album['source_id']=a;album['target_id']=b
            album['remaining']=c.execute('SELECT count(*) FROM tracks WHERE album_id=? AND id<>?',(a,old['id'])).fetchone()[0]
            album['has_data']=bool(album['source']['meta'] or album['source']['identifiers'] or album['source']['favorite'] is not None)
            album['can_merge']=bool(a and b and not album['remaining'] and not album['identifier_conflicts'] and not album['evidence_conflicts'])
            result['album_plan']=album
            source_ids,target_ids=album['source']['identifiers'],album['target']['identifiers']
            result['provenance_conflicts']=track_meta.provenance_conflicts(old['saved_track_meta'],source_ids,target_ids)
            if album['can_merge']:
                result['merged_provenance_conflicts']=track_meta.provenance_conflicts(old['saved_track_meta'],source_ids,{**source_ids,**target_ids})
        result['signature']=ident(old,new,result,self.collections.track_data_snapshot(c,[old['id'],new['id']]))
        return result

    def merge_preview(self, id, target=None):
        with self.db() as c:
            c.execute('BEGIN')
            old=self._merge_summary(c,id)
            new=self._merge_summary(c,target) if target else None
            aliases=self._merge_files(c,old,new)
            result={'source':old,'target':new}
            if new is not None:
                result.update(self._track_merge_plan(c,old,new))
            if aliases: result['same_file_targets']=aliases
            return result

    def merge_tracks(self, id, target, offsets, offset_choice=None, metadata_choice=None, metadata_preview=None, signature=None, album_choice=None, album_metadata_choice=None, discard_source_fields=False):
        if not isinstance(target,str) or not target or target==id: raise ValueError('Invalid target track')
        if not isinstance(offsets,list) or len(offsets)!=2 or any(v is not None and type(v) is not int for v in offsets): raise ValueError('Invalid preview offsets')
        if not self.lock.acquire(blocking=False): raise ValueError('音乐库正在更新，请稍后重试')
        try:
            with self.db() as c:
                c.execute('BEGIN IMMEDIATE')
                old=self._merge_summary(c,id); new=self._merge_summary(c,target)
                self._merge_files(c,old,new)
                plan=self._track_merge_plan(c,old,new)
                if plan['signature']!=signature:
                    raise ValueError('曲目或专辑资料已变化，请重新预览')
                album=plan.get('album_plan')
                merge_album=album_choice=='merge'
                if album_choice not in (None,'keep','merge') or (merge_album and (not album or not album['can_merge'])):
                    raise ValueError('请选择有效的专辑资料处理方式')
                if album and not album['remaining'] and album['has_data'] and album_choice is None:
                    raise ValueError('请选择如何处理旧专辑资料')
                if merge_album:
                    album_meta.merge_values(album,album_metadata_choice)
                provenance=plan.get('merged_provenance_conflicts' if merge_album else 'provenance_conflicts',[])
                selected_conflicts=[f for f in provenance if f not in new['saved_track_meta']['meta'] or (f in plan['metadata_conflicts'] and metadata_choice=='source')]
                if selected_conflicts and discard_source_fields is not True:
                    raise ValueError('曲目元数据的商品关联不同，请确认舍弃不兼容的旧字段')
                a,b=old['offset_ms'],new['offset_ms']
                if offsets!=[a,b]: raise ValueError('歌词偏移已变化，请重新预览')
                if a is not None and b is not None and a!=b:
                    if offset_choice not in ('source','target'): raise ValueError('请选择保留的歌词偏移')
                    offset=a if offset_choice=='source' else b
                else: offset=a if a is not None else b
                overlays=[old['saved_track_meta'],new['saved_track_meta']]
                if (metadata_preview is not None or any(v['meta'] for v in overlays)) and metadata_preview!=overlays:
                    raise ValueError('曲目元数据已变化，请重新预览')
                self.collections.transfer_track_data(c,id,target,offset)
                c.execute('UPDATE tracks SET added_at=min(added_at,?) WHERE id=?',(old['added_at'],target))
                c.execute('DELETE FROM tracks WHERE id=?',(id,))
                if merge_album:
                    self.collections.transfer_album_favorites(c,album_meta.relocate_meta(c,{old['album_id']:{new['album_id']}},album_metadata_choice))
                track_meta.transfer(c,id,target,metadata_choice if metadata_preview is not None else None,selected_conflicts)
                result=self._merge_summary(c,target)
            self.events.publish(**{'collection.changed': {'source':id,'target':target}})
            return result
        finally: self.lock.release()

    def metadata_search_filter(self,c,q):
        self.artists.register_search(c,norm(q.strip() or q),norm)
        primary=self.artists.member_match('primary_track_artists')
        performer=self.artists.member_match('track_artists')
        return f"(search LIKE ? ESCAPE '\\' OR {primary} OR {performer})", '%'+norm(q).replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'

    def track_filters(self,c,q='',album='',artist_id='',source='',root='',folder=None,favorite=False,composer_id=''):
        clauses=[] if favorite else ['available=1']; args=[]
        if favorite: clauses.append('EXISTS (SELECT 1 FROM favorites f WHERE f.track_id=tracks.id)')
        if q:
            clause,pattern=self.metadata_search_filter(c,q)
            clauses.append(clause); args.append(pattern)
        if artist_id:
            clauses.append('id IN (SELECT track_id FROM track_artists WHERE artist_id=?)'); args.append(parse_artist_id(artist_id))
        if composer_id:
            clauses.append('id IN (SELECT track_id FROM track_composers WHERE artist_id=?)'); args.append(parse_artist_id(composer_id))
        for col,val in [('album_id',album),('source',source),('root',root)]:
            if val: clauses.append(col+'=?'); args.append(val)
        if folder is not None:
            clauses.append("rel LIKE ? ESCAPE '\\'"); args.append((folder.rstrip('/')+'/').replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%' if folder else '%')
        return clauses,args

    @staticmethod
    def track_order(sort='', *, folder=False):
        """Shared stable ordering for track listings and collection exports."""
        order='rel COLLATE NOCASE' if folder else 'albumartist COLLATE NOCASE,album COLLATE NOCASE,disc,track,rel'
        sorts={'artist':'artist COLLATE NOCASE,title COLLATE NOCASE',
               'title':'title COLLATE NOCASE,artist COLLATE NOCASE',
               'plays':'(SELECT count(*) FROM play_events e WHERE e.track_id=tracks.id AND e.counted_at IS NOT NULL) DESC',
               'recent':'added_at DESC',
               'favorite_added':'(SELECT f.added FROM favorites f WHERE f.track_id=tracks.id) DESC'}
        if sort in sorts: order=sorts[sort]+','+order
        return order+',id'

    def tracks(self,q='',album='',artist_id='',source='',root='',folder=None,limit=100,offset=0,favorite=False,sort='',composer_id=''):
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE' if composer_id else 'BEGIN')
            if composer_id: composer_index.refresh(c,self.artists)
            clauses,args=self.track_filters(c,q,album,artist_id,source,root,folder,favorite,composer_id)
            where=' AND '.join(clauses)
            total=c.execute('SELECT count(*) FROM tracks WHERE '+where,args).fetchone()[0]
            order=self.track_order(sort,folder=folder is not None)
            rows=c.execute('SELECT tracks.*, '+self.RELATED_COUNT+' FROM tracks WHERE '+where+' ORDER BY '+order+' LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()
            summary=self.album_page(c,'available=1 AND album_id=?',[album])['items'] if album else []
            album_metadata=get_meta(c,album) if album else None
            album_identifiers=album_meta.identifiers_for(c,album) if album else None
            album_effective=effective_metadata.album(c,album,overlay=album_metadata) if album else None
            artist_name=self.artists.require(c,artist_id)['name'] if artist_id else ''
            composer_name=self.artists.require(c,composer_id)['name'] if composer_id else ''
            items=self.public_tracks(c,rows)
        result={'items':items,'total':total}
        if album:
            result['year']=summary[0]['year'] if summary else ''
            result['album_summary']={'count':summary[0]['count'],'duration':summary[0]['duration']} if summary else None
            result['album_meta']=album_metadata
            result['album_identifiers']=album_identifiers
            result['effective_album_meta']=album_effective
        if artist_id: result['artist_name']=artist_name
        if composer_id: result['composer_name']=composer_name
        return result
    def genres(self, key=None, scope='albums', limit=100, offset=0, sort=''):
        if scope not in ('albums','tracks'):
            raise ValueError('Invalid genre scope')
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            genre_index.refresh(c, self.artists.rules.protected)
            listing = genre_index.list_genres(c)
            if key is None:
                return listing
            genre = next((g for g in listing if g['id']==key), None)
            if genre is None:
                raise KeyError('Genre not found')
            if scope == 'albums':
                result = self.album_page(c, 'available=1 AND album_id IN (SELECT album_id FROM album_genres WHERE genre_key=?)', [key], limit, offset, sort)
            else:
                where = 'available=1 AND id IN (SELECT track_id FROM track_genres WHERE genre_key=?)'
                rows = c.execute('SELECT tracks.*, '+self.RELATED_COUNT+' FROM tracks WHERE '+where+' ORDER BY '+self.track_order(sort)+' LIMIT ? OFFSET ?', (key,limit,offset)).fetchall()
                result = {'items':self.public_tracks(c,rows), 'total':genre['tracks']}
            return dict(result, genre=genre)

    def random_tracks(self, selection, exclude, recent, limit):
        """Bounded sample from the same available-track filters as library browsing."""
        if not isinstance(selection,dict) or set(selection)-{'q','artist_id','composer_id','source','favorite','playlist'}:
            raise ValueError('Invalid random selection')
        if any(not isinstance(v,str) for k,v in selection.items() if k!='favorite') or type(selection.get('favorite',False)) is not bool:
            raise ValueError('Invalid random selection')
        if type(limit) is not int or not 1<=limit<=100:
            raise ValueError('Invalid random limit')
        for ids in (exclude,recent):
            if not isinstance(ids,list) or len(ids)>201 or any(not isinstance(i,str) or not i for i in ids):
                raise ValueError('Invalid random exclusions')
        playlist=selection.get('playlist')
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE' if selection.get('composer_id') else 'BEGIN')
            if selection.get('composer_id'): composer_index.refresh(c,self.artists)
            clauses,args=self.track_filters(c,composer_id=selection.get('composer_id',''),q=selection.get('q',''),artist_id=selection.get('artist_id',''),source=selection.get('source',''),favorite=selection.get('favorite',False))
            if selection.get('favorite'): clauses.append('available=1')
            if playlist: clauses.append('EXISTS (SELECT 1 FROM playlist_items i WHERE i.playlist_id=? AND i.track_id=tracks.id)'); args.append(playlist)
            where=' AND '.join(clauses)
            if playlist and not c.execute('SELECT 1 FROM playlists WHERE id=?',(playlist,)).fetchone():
                raise KeyError('Playlist not found')
            total=c.execute('SELECT count(*) FROM tracks WHERE '+where,args).fetchone()[0]
            if exclude:
                where+=' AND id NOT IN ('+','.join('?' for _ in exclude)+')'; args+=exclude
            # Prefer tracks outside recent history; relax only if there are no fresh candidates.
            sql='SELECT tracks.* FROM tracks WHERE '+where
            order=' ORDER BY RANDOM() LIMIT ?'
            for history in (recent,recent[-20:],[]) if recent else ([],):
                rows=c.execute(sql+(' AND id NOT IN ('+','.join('?' for _ in history)+')' if history else '')+order,args+history+[limit]).fetchall()
                if rows: break
            items=self.public_tracks(c,rows)
        return {'items':items,'total':total}

    def album_years(self,c,ids):
        if not ids: return {}
        c.create_function('album_year_key',3,album_year_key,deterministic=True)
        placeholders=','.join('?'*len(ids))
        return {row['album_id']:(row['year_key'] or '')[1:] for row in c.execute(
            f"SELECT album_id,min(album_year_key(tags,date,rel)) AS year_key FROM tracks WHERE available=1 AND album_id IN ({placeholders}) GROUP BY album_id",ids)}
    def album_page(self,c,where,args,limit=None,offset=0,sort=''):
        orders={'':'albumartist COLLATE NOCASE,album COLLATE NOCASE,id','album':'album COLLATE NOCASE,albumartist COLLATE NOCASE,id',
                'recent':'added_at DESC,albumartist COLLATE NOCASE,album COLLATE NOCASE,id'}
        if sort not in orders: raise ValueError('Invalid album sort')
        total=c.execute('SELECT count(DISTINCT album_id) FROM tracks WHERE '+where,args).fetchone()[0]
        rows=c.execute('SELECT album_id AS id,album,albumartist,date,source,(SELECT a.added_at FROM albums a WHERE a.id=tracks.album_id) AS added_at,(SELECT a.first_added_at FROM albums a WHERE a.id=tracks.album_id) AS first_added_at,max(cover) AS cover,max(bits) AS bits,max(rate) AS rate,min(codec) AS codec,count(*) AS count,sum(duration) AS duration FROM tracks WHERE '+where+' GROUP BY album_id ORDER BY '+orders[sort]+(' LIMIT ? OFFSET ?' if limit is not None else ''),args+([limit,offset] if limit is not None else [])).fetchall()
        # Include all tracks of each displayed album, not just search matches.
        ids=[row['id'] for row in rows]; years={}
        credits={}
        for i in range(0,len(ids),400):
            years.update(self.album_years(c,ids[i:i+400]))
            batch=rows[i:i+400]
            representatives=c.execute('''WITH selected(album_id,albumartist) AS (VALUES '''+','.join('(?,?)' for _ in batch)+''')
                SELECT t.id,t.album_id,t.artist,t.albumartist,t.tags FROM selected s JOIN tracks t ON t.id=(
                    SELECT min(id) FROM tracks WHERE available=1 AND album_id=s.album_id AND albumartist IS s.albumartist)''',[v for row in batch for v in (row['id'],row['albumartist'])]).fetchall()
            resolved=self.artists.credits(c,representatives)
            credits.update((row['album_id'],resolved[row['id']]['albumartist_links']) for row in representatives)
        items=[dict(row,year=years.get(row['id'],''),albumartist_links=credits.get(row['id'],[])) for row in rows]
        return {'items':items,'total':total}
    def albums(self,q='',limit=100,offset=0,sort='',favorite=False):
        with self.db() as c:
            c.execute('BEGIN')
            where='available=1'; args=[]
            if favorite: where+=' AND EXISTS (SELECT 1 FROM album_favorites f WHERE f.album_id=tracks.album_id)'
            if q:
                clause,pattern=self.metadata_search_filter(c,q)
                where+=' AND '+clause; args.append(pattern)
            return self.album_page(c,where,args,limit,offset,sort=sort)
    def global_search(self, q, category='all', limit=100, offset=0):
        """Search indexed, available metadata without inheriting list filters."""
        categories=('artists','albums','tracks')
        if category not in ('all',*categories): raise ValueError('Invalid search category')
        if not isinstance(q,str) or len(q)>512: raise ValueError('Invalid search query')
        if type(limit) is not int or not 1<=limit<=500 or type(offset) is not int or not 0<=offset<=2**31-1:
            raise ValueError('Invalid search pagination')
        keyword=norm(q.strip())
        wanted=categories if category=='all' else (category,)
        if not keyword:
            result={kind:{'items':[],'total':0} for kind in wanted}
        else:
            from .global_search import GlobalSearch
            with self.db() as c:
                c.execute('BEGIN')
                search=GlobalSearch(self,c,keyword,norm)
                result={kind:search.page(kind,{'artists':6,'albums':6,'tracks':10}[kind] if category=='all' else limit,
                                         0 if category=='all' else offset) for kind in wanted}
        return result if category=='all' else result[category]
    def artist_detail(self,identity,role='artist'):
        composer=role=='composer'
        identity=parse_artist_id(identity)
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE' if composer else 'BEGIN')
            if composer: composer_index.refresh(c,self.artists)
            self.artists.require(c,identity)
            rows=self.artists.facets(c,'composer' if composer else 'all',identity)
            if composer:
                for row in rows: row['cover']=None
            if not rows: raise KeyError('Artist not found')
            presentation=self.artist_artwork.presentation(c,identity,rows[0]['artwork_key'])
            artist=self.artist_artwork.decorate(rows,hero=True)[0]
            artist['presentation']=presentation
            artist['aliases']=self.artists.rules.aliases_for(artist['name'])
            main='SELECT t.album_id FROM primary_track_artists m JOIN tracks t ON t.id=m.track_id WHERE m.artist_id=? AND t.available=1 AND t.album_id IS NOT NULL'
            guest='SELECT t.album_id FROM track_artists m JOIN tracks t ON t.id=m.track_id WHERE m.artist_id=? AND t.available=1 AND t.album_id IS NOT NULL'
            if composer:
                main='SELECT t.album_id FROM track_composers m JOIN tracks t ON t.id=m.track_id WHERE m.artist_id=? AND t.available=1 AND t.album_id IS NOT NULL'
            primary=self.album_page(c,'available=1 AND album_id IN ('+main+')',[identity])['items']
            if not composer and primary:
                release_types=dict(c.execute(
                    "SELECT album_id,json_extract(meta,'$.release_type') FROM album_meta WHERE album_id IN ("+main+')',(identity,)))
                for album in primary: album['release_type']=release_types.get(album['id'])
            appearances=[] if composer else self.album_page(c,'available=1 AND album_id IN ('+guest+') AND album_id NOT IN ('+main+')',[identity,identity])['items']
            # Detail playback and track links still use Track Artist, not discovery scope.
            membership='track_composers' if composer else 'track_artists'
            track_where=f'available=1 AND id IN (SELECT track_id FROM {membership} WHERE artist_id=?)'
            artist['count']=c.execute('SELECT count(*) FROM tracks WHERE '+track_where,(identity,)).fetchone()[0]
            where=track_where+' AND EXISTS (SELECT 1 FROM favorites f WHERE f.track_id=tracks.id)'
            favorite_count=c.execute('SELECT count(*) FROM tracks WHERE '+where,(identity,)).fetchone()[0]
            favorites=c.execute('SELECT tracks.*, '+self.RELATED_COUNT+' FROM tracks WHERE '+where+' ORDER BY (SELECT count(*) FROM play_events e WHERE e.track_id=tracks.id AND e.counted_at IS NOT NULL) DESC,albumartist COLLATE NOCASE,album COLLATE NOCASE,disc,track,rel,id LIMIT 6',(identity,)).fetchall()
            return dict(artist=artist,primary=primary,appearances=appearances,favorites=self.public_tracks(c,favorites),favorite_count=favorite_count)
    def facets(self,field,scope='primary',q='',pinned=False,sort=''):
        assert field in ('artist','composer','source')
        if field=='artist' and scope not in ('primary','all'):
            raise ValueError('Invalid artist scope')
        with self.db() as c:
            if field in ('artist','composer'):
                if field=='composer':
                    c.execute('BEGIN IMMEDIATE')
                    composer_index.refresh(c,self.artists)
                    scope='composer'
                rows=self.artists.facets(c,scope,pinned=pinned,sort=sort)
                if field=='composer':
                    for row in rows: row['cover']=None
                if q:
                    normalize=name_key if field=='composer' else norm
                    _,rank=self.artists.rules.search_rankers(normalize(q.strip() or q),normalize)
                    rows=[row for row in rows if rank(row['name'])<ArtistRules.NO_MATCH]
                return self.artist_artwork.decorate(rows)
            return [dict(x) for x in c.execute('SELECT source AS name,count(*) AS count,max(cover) AS cover FROM tracks WHERE available=1 GROUP BY source ORDER BY source COLLATE NOCASE')]
    def stats(self):
        with self.db() as c:
            c.execute('BEGIN')
            d=dict(c.execute('SELECT count(*) AS tracks,(SELECT count(*) FROM albums WHERE added_at IS NOT NULL) AS albums,sum(duration) AS duration FROM tracks WHERE available=1').fetchone())
            d['artists']=self.artists.count(c)
            d['created_at']=c.execute('SELECT created_at FROM library WHERE id=1').fetchone()[0]
        return dict(d,roots=self.roots())
    def folder(self,root,rel='',q=''):
        p=safe_path(self.get_root(root)['path'],rel)
        if not p.is_dir(): raise ValueError('Not a directory')
        if q.strip(): return self.search_folder(root,rel,p,norm(q.strip()))
        entries=[]
        prefix=rel.rstrip('/')+'/' if rel else ''
        # Summarize indexed, available audio recursively in one database read.
        # No recursive disk walk or Mutagen parsing on folder expansion.
        totals={}
        with self.db() as c:
            c.execute('BEGIN')
            rows=c.execute("SELECT rel,size FROM tracks WHERE root=? AND available=1 AND substr(rel,1,?)=?",(root,len(prefix),prefix))
            for row in rows:
                suffix=row['rel'][len(prefix):]
                if hidden_media_path(suffix): continue
                head,sep,_=suffix.partition('/')
                if sep:
                    count,size=totals.get(head,(0,0))
                    totals[head]=(count+1,size+(row['size'] or 0))
            rows=c.execute("SELECT * FROM tracks WHERE root=? AND available=1 AND substr(rel,1,?)=? AND instr(substr(rel,?),'/')=0",(root,len(prefix),prefix,len(prefix)+1)).fetchall()
            tracks={r['rel']:r for r in self.public_tracks(c,rows)}
        for f in sorted((x for x in p.iterdir() if not hidden_media_path(x.name) and not x.is_symlink()),key=lambda x:(not x.is_dir(),norm(x.name))):
            path=(Path(rel)/f.name).as_posix(); entry={'name':f.name,'rel':path,'directory':f.is_dir()}
            if entry['directory']:
                count,size=totals.get(f.name,(0,0));entry.update(music_count=count,music_size=size)
            if path in tracks: entry['track']=tracks[path]
            entries.append(entry)
        return entries
    def search_folder(self,root,rel,directory,keyword):
        # Search the real directory tree without following links or reading audio metadata.
        prefix=rel.rstrip('/')+'/' if rel else ''
        tracks={}; totals={}
        with self.db() as c:
            c.execute('BEGIN')
            rows=[row for row in c.execute('SELECT * FROM tracks WHERE root=? AND available=1 AND substr(rel,1,?)=?',(root,len(prefix),prefix)) if not hidden_media_path(row['rel'])]
            for row in self.public_tracks(c,rows):
                tracks[row['rel']]=row
                for parent in PurePosixPath(row['rel']).parents:
                    key=str(parent)
                    if key=='.' or key==rel: break
                    count,size=totals.get(key,(0,0));totals[key]=(count+1,size+(row['size'] or 0))
        def fail(error): raise error
        entries=[]
        for current,dirs,files in os.walk(directory,followlinks=False,onerror=fail):
            dirs[:]=[name for name in dirs if not hidden_media_path(name) and not (Path(current)/name).is_symlink()]
            for name,is_dir in [(name,True) for name in dirs]+[(name,False) for name in files]:
                f=Path(current)/name
                if hidden_media_path(name) or f.is_symlink() or keyword not in norm(name): continue
                path=(Path(rel)/f.relative_to(directory)).as_posix()
                entry={'name':name,'rel':path,'directory':is_dir}
                if is_dir:
                    count,size=totals.get(path,(0,0));entry.update(music_count=count,music_size=size)
                elif path in tracks: entry['track']=tracks[path]
                entries.append(entry)
        return sorted(entries,key=lambda x:(not x['directory'],norm(x['rel']),x['rel']))
    def playlists(self):
        with self.db() as c: return [dict(x) for x in c.execute('SELECT p.*,count(i.id) AS count FROM playlists p LEFT JOIN playlist_items i ON i.playlist_id=p.id GROUP BY p.id ORDER BY p.id')]
    def playlist(self,id):
        with self.db() as c:
            c.execute('BEGIN')
            p=c.execute('SELECT * FROM playlists WHERE id=?',(id,)).fetchone()
            if not p: raise KeyError('Playlist not found')
            rows=c.execute('SELECT tracks.*,i.id AS item_id,(SELECT f.added FROM favorites f WHERE f.track_id=tracks.id) AS favorite_added, '+self.RELATED_COUNT+' FROM playlist_items i JOIN tracks ON tracks.id=i.track_id WHERE i.playlist_id=? ORDER BY i.position,i.id',(id,)).fetchall()
            return dict(p,items=self.public_tracks(c,rows))
    @staticmethod
    def _create_playlist(c,name):
        name=str(name).strip()
        if not name or len(name)>150: raise ValueError('Name must be 1–150 characters')
        return c.execute('INSERT INTO playlists(name) VALUES(?)',(name,)).lastrowid
    def create_playlist(self,name):
        with self.db() as c: id=self._create_playlist(c,name)
        return self.playlist(id)
    def rename_playlist(self,id,name):
        self.playlist(id); name=str(name).strip()
        if not name or len(name)>150: raise ValueError('Invalid name')
        with self.db() as c: c.execute('UPDATE playlists SET name=? WHERE id=?',(name,id))
    def delete_playlist(self,id):
        self.playlist(id)
        with self.db() as c: c.execute('DELETE FROM playlists WHERE id=?',(id,))
    @staticmethod
    def _validate_track_ids(ids):
        if not isinstance(ids,list) or len(ids)>10000 or any(not isinstance(t,str) or not t for t in ids):
            raise ValueError('Invalid track list')
    @staticmethod
    def _add_items(c,id,ids,*,skip_duplicates=False):
        if not c.execute('SELECT 1 FROM playlists WHERE id=?',(id,)).fetchone(): raise KeyError('Playlist not found')
        existing={row[0] for row in c.execute('SELECT track_id FROM playlist_items WHERE playlist_id=?',(id,))}
        requested=set(); insert=[]
        for t in ids:
            if t in requested or t in existing:
                if skip_duplicates: continue
                raise DuplicatePlaylistTrack('歌单中已有相同曲目或本次选择包含重复曲目，不允许重复添加。此次未添加任何曲目。')
            requested.add(t)
            if not c.execute('SELECT 1 FROM tracks WHERE id=?',(t,)).fetchone(): raise KeyError('Track not found')
            insert.append(t)
        pos=c.execute('SELECT coalesce(max(position),-1)+1 FROM playlist_items WHERE playlist_id=?',(id,)).fetchone()[0]
        c.executemany('INSERT INTO playlist_items(playlist_id,track_id,position) VALUES(?,?,?)',
                      [(id,t,pos+i) for i,t in enumerate(insert)])
        return len(insert)
    def add_items(self,id,ids):
        self._validate_track_ids(ids)
        # Validate and insert under the same write transaction, including concurrent requests.
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            self._add_items(c,id,ids)
    def import_collection(self,target,ids,*,name=None,playlist_id=None):
        """Commit the explicitly selected current track IDs, in preview order."""
        self._validate_track_ids(ids)
        if not ids: raise ValueError('没有可导入的曲目')
        if target not in ('new','playlist','favorites'): raise ValueError('Invalid import target')
        if target=='new' and not isinstance(name,str): raise ValueError('Invalid playlist name')
        if target=='playlist' and (type(playlist_id) is not int or playlist_id<=0): raise ValueError('Invalid playlist ID')
        if not self.lock.acquire(blocking=False): raise ValueError('音乐库正在更新，请稍后重试')
        try:
            roots={r['id']:r['path'] for r in self.roots() if r['online']}
            with self.db() as c:
                c.execute('BEGIN IMMEDIATE')
                for t in dict.fromkeys(ids):
                    row=c.execute('SELECT root,rel FROM tracks WHERE id=? AND available=1',(t,)).fetchone()
                    try:
                        valid=row is not None and row['root'] in roots and safe_path(roots[row['root']],row['rel']).is_file()
                    except (OSError,ValueError): valid=False
                    if not valid: raise ValueError('曲目已不可用，请重新匹配后导入')
                if target=='favorites':
                    added=self.collections.insert_favorites(c,reversed(list(dict.fromkeys(ids))))
                    playlist_id=None
                else:
                    if target=='new': playlist_id=self._create_playlist(c,name)
                    added=self._add_items(c,playlist_id,ids,skip_duplicates=True)
            return {'playlist_id':playlist_id,'added':added,'duplicates':len(ids)-added}
        finally: self.lock.release()
    def remove_item(self,id,item):
        self.remove_items(id,[item],require_all=False)
    def remove_items(self,id,items,*,require_all=True):
        if not isinstance(items,list) or not items or len(items)>10000 or any(type(item) is not int or item<=0 for item in items):
            raise ValueError('Invalid playlist item list')
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            existing={row[0] for row in c.execute('SELECT id FROM playlist_items WHERE playlist_id=?',(id,))}
            if require_all and not set(items).issubset(existing): raise ValueError('歌单已变化，请刷新后重试')
            c.executemany('DELETE FROM playlist_items WHERE playlist_id=? AND id=?',((id,item) for item in dict.fromkeys(items)))
    def reorder(self,id,items):
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE'); existing=[x[0] for x in c.execute('SELECT id FROM playlist_items WHERE playlist_id=?',(id,))]
            if not isinstance(items,list) or sorted(existing)!=sorted(items): raise ValueError('Playlist changed; reload')
            c.executemany('UPDATE playlist_items SET position=? WHERE playlist_id=? AND id=?',[(i,id,item) for i,item in enumerate(items)])
