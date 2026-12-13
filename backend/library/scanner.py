"""Library traversal, scan lifecycle and progress events."""
import json, os, threading
from pathlib import Path
from backend.library.paths import hidden_media_path, safe_path
from backend.media.formats import EXT
from backend.library.tracks.indexing import scan_stamp


class LibraryScanner:
    def __init__(self, library):
        self.library = library
        self.status_lock = threading.Lock()
        self.status = dict(running=False, processed=0, indexed=0, errors=[], error_count=0, message='Ready')
        self.library.events.publish(**{'scan.state': self.status})

    def _update(self, **v):
        with self.status_lock:
            self.status.update(v)
            self.library.events.publish(**{'scan.state': self.status})

    def _error(self,msg):
        with self.status_lock:
            self.status['error_count']+=1
            if len(self.status['errors'])<100: self.status['errors'].append(str(msg))

    def scan_status(self):
        with self.status_lock: return json.loads(json.dumps(self.status))

    def scan_targets(self, root=None, folder=None):
        if root is None:
            if folder is not None: raise ValueError('Folder requires a library root')
            return [(r, '', Path(r['path'])) for r in self.library.settings.roots()]
        if not isinstance(root, str) or not root: raise ValueError('Invalid library root')
        if folder is not None and not isinstance(folder, str): raise ValueError('Invalid folder')
        r=self.library.settings.get_root(root); base=Path(r['path']); rel=Path(folder or '')
        if rel.is_absolute() or '..' in rel.parts or hidden_media_path(rel): raise ValueError('Invalid path')
        if not rel.parts: return [(r, '', base)]
        target=safe_path(base, rel)
        if any(base.joinpath(*rel.parts[:i]).is_symlink() for i in range(1,len(rel.parts)+1)):
            raise ValueError('Symbolic link directories are not scanned')
        if not target.is_dir(): raise NotADirectoryError(str(target))
        return [(r, rel.as_posix()+'/', base/rel)]

    def start_scan(self, force=False, root=None, folder=None):
        if not self.library.lock.acquire(blocking=False): return False
        try:
            if root is not None or folder is not None: self.scan_targets(root,folder)
        except Exception:
            self.library.lock.release(); raise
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
            self.library.lock.release()
            self.library.events.publish(**{'scan.state': self.status, 'library.changed': self.status})

    def scan(self, force=False, locked=False, root=None, folder=None):
        if not locked:
            self.library.lock.acquire(); self._update(running=True,processed=0,indexed=0,errors=[],error_count=0,message='Scanning')
        message='Scan failed'
        try:
            targets=self.scan_targets(root,folder)
            if root is None:
                ids=[r['id'] for r,_,_ in targets]
                with self.library.database.connect() as c:
                    if ids: c.execute('UPDATE tracks SET available=0 WHERE available<>0 AND root NOT IN ('+','.join('?'*len(ids))+')',ids)
                    else: c.execute('UPDATE tracks SET available=0 WHERE available<>0')
            processed=indexed=0
            priority=self.library.settings.config()['artwork']['priority']; artwork_memo={}
            for r,prefix,target in targets:
                base=Path(r['path']); seen=set(); walk_errors=[]
                if not r['online']:
                    if not prefix:
                        with self.library.database.connect() as c: c.execute('UPDATE tracks SET available=0 WHERE root=? AND available<>0',(r['id'],))
                    self._error(f"Offline: {r['name']}"); continue
                # Binary path range uses ix_root, without LIKE case folding or wildcards.
                where='root=?'; params=[r['id']]
                if prefix:
                    where+=' AND rel>=? AND rel<?'; params.extend((prefix,prefix[:-1]+'0'))
                with self.library.database.connect() as c: old={x['rel']:x for x in c.execute('SELECT rel,size,mtime,index_stamp,available FROM tracks WHERE '+where,params)}
                # If the mounted root or target is replaced during traversal, do not
                # infer missing files from the incomplete directory snapshot.
                def directory_identity(path):
                    st=path.stat(); return st.st_dev,st.st_ino
                try:
                    identity=(directory_identity(base),directory_identity(target))
                except OSError as e:
                    self._error(e); continue
                with self.library.database.connect() as c:
                    for entry in self.scan_files(target,walk_errors):
                        p=Path(entry.path); rel=p.relative_to(base).as_posix(); seen.add(rel); processed+=1
                        prev=old.get(rel)
                        try:
                            st=entry.stat(follow_symlinks=False); stamp=scan_stamp(p,priority,artwork_memo)
                            if not force and prev and st.st_size==prev['size'] and st.st_mtime_ns==prev['mtime'] and stamp==prev['index_stamp']:
                                if not prev['available']: c.execute('UPDATE tracks SET available=1 WHERE root=? AND rel=?',(r['id'],rel))
                            else:
                                t=self.library.indexer.read_track(p,r,rel,st,priority,stamp,artwork_memo)
                                self.library.indexer.index_track(c,t); indexed+=1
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
