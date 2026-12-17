"""Independent, in-memory duplicate scan and group verification lifecycle."""
import copy
import json
import shutil
import threading
import time
import uuid
from pathlib import PurePosixPath

from backend.core.text import norm
from backend.library.tracks import repository as track_repo
from backend.media.flac.reader import Conflict, stat_key
from ..scan import IDLE_TIMEOUT
from .evidence import KINDS, DISPLAY, indexed_rows, evidence, header, decode_pcm, groups, group_keys, matches, status

PAGE_SIZE = 20


def group_id(kind, key):
    return json.dumps([kind, key], ensure_ascii=False, separators=(',', ':'))


def group_summary(members):
    result = {}
    for kind in KINDS:
        keys = [set(group_keys(row,kind)) for row in members]
        if all(keys) and set.intersection(*keys): result[kind]='equal'
        elif sum(map(len,keys)) > len(set.union(*keys)): result[kind]='partial'
        elif all(keys): result[kind]='different'
        else: result[kind]='incomplete'
    return result


def report_params(params):
    kind, offset, q = params.get('kind', 'identity'), params.get('offset', 0), params.get('q', '')
    if kind not in (*KINDS,'problems') or type(offset) is not int or offset < 0 or not isinstance(q,str):
        raise ValueError('Invalid report parameters')
    return kind, offset, q


class Task:
    def __init__(self, selection, checks):
        self.id = uuid.uuid4().hex
        self.selection, self.selected = selection, tuple(checks)
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.tracks = {}
        self.state, self.phase = 'running', 'index'
        self.started = self.last_seen = time.monotonic()
        self.created = time.time()
        self.finished = None
        self.total = self.processed = 0
        self.title = self.error = ''
        self.coverage = 'full' if 'pcm' in checks else 'none'

    def cancelled(self):
        if time.monotonic()-self.last_seen > IDLE_TIMEOUT: self.stop.set()
        return self.stop.is_set()

    def begin(self, phase, total):
        with self.lock:
            self.phase, self.total, self.processed, self.title = phase, total, 0, ''

    def publish(self, row):
        with self.lock:
            self.tracks[row['track']['id']] = row
            self.processed += 1

    def report(self, params):
        kind, offset, q = report_params(params)
        with self.lock:
            self.last_seen = time.monotonic()
            all_groups = {k:groups(self.tracks,k) for k in KINDS}
            counts = {k:dict(groups=len(g), tracks=len({i for _,ids in g for i in ids})) for k,g in all_groups.items()}
            coverage = {k:sum(e['checks'][k]['state'] not in ('unchecked','pending') for e in self.tracks.values()) for k in KINDS}
            problems = [e for e in self.tracks.values() if e['stale'] or any(s['state'] in ('missing','failed','unsupported','conflict','stale') for s in e['checks'].values())]
            keyword = norm(q.strip())
            if kind == 'problems':
                filtered = [e for e in problems if matches(e,keyword)]
                items = filtered[offset:offset+PAGE_SIZE]
            else:
                filtered = [(key,ids) for key,ids in all_groups[kind] if any(matches(self.tracks[i],keyword) for i in ids)]
                items = []
                for key,ids in filtered[offset:offset+PAGE_SIZE]:
                    members=[self.tracks[i] for i in ids]
                    items.append(dict(id=group_id(kind,key), key=list(key), members=members, summary=group_summary(members)))
            return copy.deepcopy(dict(id=self.id,selection=self.selection,selected=self.selected,state=self.state,
                phase=self.phase,total=self.total,processed=self.processed,title=self.title,error=self.error,
                track_total=len(self.tracks), created=self.created, elapsed=round((self.finished or time.monotonic())-self.started,1),
                pcm_coverage=self.coverage,checked=coverage,counts=counts,problems=len(problems),
                kind=kind,offset=offset,page_size=PAGE_SIZE,result_total=len(filtered),items=items))


class DuplicateFinder:
    def __init__(self, library):
        self.library = library
        self.lock = threading.Lock()
        self.current = self.worker = None
        self.closed = False
        self.actions = {'scan.scopes':self.scopes, 'scan.start':self.start, 'scan.current':self.current_report,
                        'scan.report':self.report, 'scan.cancel':self.cancel, 'scan.verify':self.verify, 'scan.clear':self.clear}

    def scopes(self, params):
        return dict(libraries=[dict(id=r['id'],name=r['name']) for r in self.library.settings.enabled_libraries()],
                    pcm_available=bool(shutil.which('flac')))

    def _selection(self, params):
        selection = params.get('selection', {})
        if not isinstance(selection,dict) or set(selection)-{'albumId','library_id','path'} or any(not isinstance(v,str) for v in selection.values()):
            raise ValueError('Invalid scan scope')
        if 'albumId' in selection:
            if not selection['albumId'] or len(selection)!=1: raise ValueError('Invalid album scope')
        if 'library_id' in selection: self.library.settings.get_library(selection['library_id'])
        if 'path' in selection:
            p = PurePosixPath(selection['path'])
            if 'library_id' not in selection or p.is_absolute() or '..' in p.parts: raise ValueError('Invalid folder scope')
        return selection.copy()

    def _idle(self):
        if self.closed: raise ValueError('Scanner closed')
        if self.worker is not None and self.worker.is_alive(): raise ValueError('A scan is already running')

    def _get(self, params):
        task = self.current
        if not task or task.id != params.get('scanId'): raise KeyError('Scan not found')
        return task

    def _launch(self, task, fn, *args):
        self.worker = threading.Thread(target=self._run, args=(task,fn,*args), daemon=True)
        self.worker.start()

    def start(self, params):
        report_params(params)
        selection = self._selection(params)
        checks = params.get('checks', list(KINDS[:3]))
        if not isinstance(checks,list) or not checks or any(k not in KINDS for k in checks) or len(set(checks))!=len(checks):
            raise ValueError('Select valid checks')
        with self.lock:
            self._idle()
            task = self.current = Task(selection,checks)
            self._launch(task,self._scan)
            return task.report(params)

    def current_report(self, params):
        with self.lock: return self.current.report(params) if self.current else None

    def report(self, params):
        with self.lock: return self._get(params).report(params)

    def cancel(self, params):
        report_params(params)
        with self.lock:
            task = self._get(params)
            if task.state == 'running': task.stop.set()
            return task.report(params)

    def clear(self, params):
        with self.lock:
            self._idle(); self._get(params); self.current = self.worker = None
        return None

    def verify(self, params):
        report_params(params)
        with self.lock:
            self._idle(); task = self._get(params)
            if not shutil.which('flac'): raise ValueError('flac CLI unavailable')
            with task.lock:
                ids = next((ids for k in KINDS for key,ids in groups(task.tracks,k) if group_id(k,key)==params.get('groupId')),None)
                if ids is None: raise KeyError('Group not found')
                if not any(task.tracks[i]['track']['codec']=='FLAC' for i in ids): raise ValueError('No FLAC tracks in group')
                task.stop.clear(); task.state='running'; task.finished=None; task.error=''; task.started=task.last_seen=time.monotonic()
                # Full coverage is only retained if a prior full decode completed.
                if task.coverage != 'full' or any(e['checks']['pcm']['state'] in ('pending','unchecked') for e in task.tracks.values()): task.coverage='partial'
            task.begin('verify',len(ids))
            self._launch(task,self._files,ids,'pcm',True)
            return task.report(params)

    def close(self):
        with self.lock:
            self.closed=True
            if self.current: self.current.stop.set()
            worker=self.worker
        if worker: worker.join()
        with self.lock: self.current=self.worker=None

    def _run(self, task, fn, *args):
        state,error='complete',''
        try: fn(task,*args)
        except Exception as exc: state,error='failed',str(exc)
        finally:
            with task.lock:
                task.state='cancelled' if task.stop.is_set() else state
                task.error=error; task.finished=time.monotonic(); task.title=''
                if task.coverage=='full' and (state!='complete' or task.stop.is_set()): task.coverage='partial'

    def _scan(self, task):
        rows = indexed_rows(self.library,task.selection)
        task.begin('index',len(rows))
        for row in rows:
            if task.cancelled(): return
            task.publish(evidence(row,task.selected))
        ids=list(task.tracks)
        for kind in ('streaminfo','pcm'):
            if kind in task.selected and not task.cancelled():
                task.begin(kind,len(ids)); self._files(task,ids,kind,False)

    def _check_location(self, row):
        # Verify that the snapshot still denotes the same indexed track, without raw Track API side effects.
        t=row['track']
        with self.library.database.connect() as c:
            c.execute('PRAGMA query_only=ON')
            live=track_repo.get(c,t['id'])
        if live is None or not live['available'] or any(live[k]!=t[k] for k in DISPLAY):
            row['stale']=True
            raise Conflict('曲目索引已变化，请重新扫描')
        return self.library.settings.path(t)

    def _files(self, task, ids, kind, verify):
        executable=shutil.which('flac') if kind=='pcm' else None
        for i in ids:
            if task.cancelled(): return
            with task.lock:
                row=copy.deepcopy(task.tracks[i]); task.title=row['track']['title'] or row['track']['rel']
            if row['track']['codec']!='FLAC':
                row['checks'][kind]=status('unsupported','非 FLAC')
            else:
                try:
                    path=self._check_location(row) if verify else self.library.settings.path(row['track'])
                    signature=stat_key(path.stat())
                    # If changed after this scan began, discard old file evidence before rereading.
                    if row['signature']!=signature or row['audio'] is None:
                        row['audio']=row['signature']=row['streaminfo_md5']=row['pcm_md5']=None
                        if row['checks']['pcm']['state']!='unchecked': row['checks']['pcm']=status('pending')
                        if row['checks']['streaminfo']['state']!='unchecked': row['checks']['streaminfo']=status('pending')
                        if signature[2]!=row['track']['size'] or signature[3]!=row['track']['mtime']:
                            raise Conflict('文件与索引不同，请刷新曲库后重新扫描')
                        row['signature'],row['audio'],row['streaminfo_md5']=header(path)
                        if row['signature']!=signature: raise Conflict('File changed during scan')
                    if kind=='streaminfo' or row['checks']['streaminfo']['state']!='unchecked':
                        row['checks']['streaminfo']=status('valid' if row['streaminfo_md5'] and row['audio']['total_samples'] else 'missing',
                            '' if row['streaminfo_md5'] and row['audio']['total_samples'] else 'STREAMINFO MD5 或总采样数未提供')
                    if kind=='pcm' and row['checks']['pcm']['state']!='valid':
                        if not executable: row['checks']['pcm']=status('unsupported','flac CLI unavailable')
                        else:
                            decoded=decode_pcm(executable,path,row['audio'],row['signature'],task.cancelled)
                            if decoded is None: return
                            row['pcm_md5'],row['audio']['decoded_samples']=decoded
                            if row['streaminfo_md5'] and row['pcm_md5']!=row['streaminfo_md5']:
                                row['pcm_md5']=None; raise ValueError('Decoded PCM MD5 differs from STREAMINFO')
                            row['checks']['pcm']=status('valid')
                except (OSError,ValueError,KeyError,TimeoutError) as exc:
                    if isinstance(exc,(Conflict,OSError,KeyError)):
                        row['signature']=row['audio']=row['streaminfo_md5']=row['pcm_md5']=None
                        for k in ('streaminfo','pcm'):
                            if row['checks'][k]['state']!='unchecked': row['checks'][k]=status('stale' if isinstance(exc,Conflict) else 'failed',str(exc))
                    row['checks'][kind]=status('stale' if isinstance(exc,Conflict) else 'failed',str(exc))
            if task.cancelled(): return
            task.publish(row)


create = DuplicateFinder
