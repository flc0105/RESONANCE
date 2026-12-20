"""Library traversal, scan lifecycle and progress events."""
from backend.library.tracks import repository as repo
import json, os, threading
from pathlib import Path
from backend.library.albums import source_migration
from backend.library.paths import hidden_media_path, safe_path
from backend.media.formats import EXT
from backend.library.tracks.indexing import scan_stamp


class LibraryScanner:
    def __init__(self, database, settings, indexer, lock, events):
        self.database = database
        self.settings = settings
        self.indexer = indexer
        self.lock = lock
        self.events = events
        self.status_lock = threading.Lock()
        self.status = dict(running=False, processed=0, indexed=0, errors=[], error_count=0, message='Ready')
        self.events.publish(**{'scan.state': self.status})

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

    def scan_targets(self, library_id=None, folder=None, library_ids=None):
        if library_ids is not None:
            if library_id is not None or folder is not None or not isinstance(library_ids,list) or not library_ids or any(not isinstance(r,str) or not r for r in library_ids) or len(set(library_ids))!=len(library_ids):
                raise ValueError('Invalid scan scope')
            return [target for rid in library_ids for target in self.scan_targets(rid)]
        if library_id is None:
            if folder is not None: raise ValueError('Folder requires a library')
            return [(r, '', Path(r['path'])) for r in self.settings.enabled_libraries()]
        if not isinstance(library_id, str) or not library_id: raise ValueError('Invalid library')
        if folder is not None and not isinstance(folder, str): raise ValueError('Invalid folder')
        r=self.settings.get_library(library_id); base=Path(r['path']); rel=Path(folder or '')
        if rel.is_absolute() or '..' in rel.parts or hidden_media_path(rel): raise ValueError('Invalid path')
        if not rel.parts: return [(r, '', base)]
        target=safe_path(base, rel)
        if any(base.joinpath(*rel.parts[:i]).is_symlink() for i in range(1,len(rel.parts)+1)):
            raise ValueError('Symbolic link directories are not scanned')
        if not target.is_dir(): raise NotADirectoryError(str(target))
        return [(r, rel.as_posix()+'/', base/rel)]

    def start_scan(self, force=False, **scope):
        if type(force) is not bool: raise ValueError('Invalid scan force')
        # Omitted scope means a full scan; explicit null is not a scope.
        if any(value is None for value in scope.values()): raise ValueError('Invalid scan scope')
        if not self.lock.acquire(blocking=False): return False
        try:
            if scope: self.scan_targets(**scope)
        except Exception:
            self.lock.release(); raise
        self._update(running=True,processed=0,indexed=0,errors=[],error_count=0,message='Scanning')
        try:
            threading.Thread(target=self.scan,kwargs=dict(force=force,locked=True,**scope),daemon=True).start()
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

    def scan(self, force=False, locked=False, library_id=None, folder=None, library_ids=None):
        if not locked:
            self.lock.acquire(); self._update(running=True,processed=0,indexed=0,errors=[],error_count=0,message='Scanning')
        message='Scan failed'
        try:
            targets=self.scan_targets(library_id,folder,library_ids)
            if library_id is None and library_ids is None:
                with self.database.connect() as c:
                    repo.mark_removed_libraries(c)
            processed=indexed=0
            priority=self.settings.config()['artwork']['priority']; artwork_memo={}
            for r,prefix,target in targets:
                base=Path(r['path']); seen=set(); walk_errors=[]
                if not r['online']:
                    if not prefix:
                        with self.database.connect() as c: repo.mark_library_offline(c, r['id'])
                    self._error(f"Offline: {r['name']}"); continue
                with self.database.connect() as c: old=repo.scan_snapshot(c, r['id'], prefix)
                # If the mounted root or target is replaced during traversal, do not
                # infer missing files from the incomplete directory snapshot.
                def directory_identity(path):
                    st=path.stat(); return st.st_dev,st.st_ino
                try:
                    identity=(directory_identity(base),directory_identity(target))
                except OSError as e:
                    self._error(e); continue
                with self.database.connect() as c:
                    for entry in self.scan_files(target,walk_errors):
                        p=Path(entry.path); rel=p.relative_to(base).as_posix(); seen.add(rel); processed+=1
                        prev=old.get(rel)
                        try:
                            st=entry.stat(follow_symlinks=False); stamp=scan_stamp(p,priority,artwork_memo)
                            if not force and prev and st.st_size==prev['size'] and st.st_mtime_ns==prev['mtime'] and stamp==prev['index_stamp']:
                                if not prev['available']: repo.set_available(c, r['id'], rel, 1)
                            else:
                                t=self.indexer.read_track(p,r,rel,st,priority,stamp,artwork_memo)
                                self.indexer.index_track(c,t)
                                if (prev and prev['index_stamp'].partition(':')[0] != stamp.partition(':')[0]
                                        and prev['source'] != t['source'] and prev['album_id'] != t['album_id']):
                                    source_migration.record(c,prev['album_id'],t['id'])
                                indexed+=1
                        except Exception as e:
                            self._error(f'{rel}: {e}')
                            if prev and prev['available']: repo.set_available(c, r['id'], rel, 0)
                        if processed%50==0:
                            if c.in_transaction: c.commit()
                            self._update(processed=processed,indexed=indexed)
                    try:
                        if identity!=(directory_identity(base),directory_identity(target)):
                            walk_errors.append(f'Directory changed during scan: {target}')
                    except OSError as e: walk_errors.append(e)
                    if not walk_errors and base.is_dir() and target.is_dir():
                        missing=[(r['id'],rel) for rel in old.keys()-seen if old[rel]['available']]
                        if missing: repo.mark_missing(c, missing)
                    else:
                        for e in walk_errors: self._error(e)
                self._update(processed=processed,indexed=indexed)
            with self.database.connect() as c:
                for warning in source_migration.finish(c):
                    self._error(warning)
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
