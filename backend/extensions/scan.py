"""Common scope, lifecycle and paginated results for independent scanners."""
import threading
import time
import uuid
from collections import Counter
from pathlib import PurePosixPath
from backend.core.text import norm
from backend.library.paths import hidden_media_path

PAGE_SIZE = 1000
IDLE_TIMEOUT = 120

class Scan:
    def __init__(self, selection):
        self.id = uuid.uuid4().hex
        self.selection = selection
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.state = 'running'
        self.started = time.monotonic()
        self.finished = None
        self.total = 0
        self.rows = []
        self.problems = []
        self.last_seen = self.started
        self.counts = Counter()
        self.error = ''

    def cancelled(self):
        if time.monotonic() - self.last_seen > IDLE_TIMEOUT: self.stop.set()
        return self.stop.is_set()

    def add(self, row):
        with self.lock:
            self.rows.append(row)
            self.counts[row['status']] += 1
            if row['status'] in ('failed', 'warning'): self.problems.append(row)

    def report(self, offset=0, problems=True, q=""):
        with self.lock:
            self.last_seen = time.monotonic()
            rows = self.problems if problems else self.rows
            keyword = norm(q.strip())
            if keyword:
                rows = [row for row in rows if keyword in norm(row['title'] or '')
                        or keyword in norm(PurePosixPath(row['rel']).name)]
            return dict(id=self.id, state=self.state, total=self.total, processed=len(self.rows),
                        counts={key:self.counts[key] for key in ('passed','failed','warning','skipped')},
                        elapsed=round((self.finished or time.monotonic())-self.started, 1),
                        error=self.error, result_total=len(rows), items=rows[offset:offset+50])


class Scanner:
    def __init__(self, library):
        self.library = library
        self.lock = threading.Lock()
        self.current = None
        self.worker = None
        self.closed = False
        self.actions = {'scan.start': self.start_action, 'scan.report': self.report_action,
                        'scan.cancel': self.cancel_action}

    def start_action(self, params):
        return self.start(params).report()

    def report_action(self, params):
        scan = self.get(params.get('scanId'))
        offset = params.get('offset', 0)
        q = params.get('q', '')
        if type(offset) is not int or not isinstance(q, str):
            raise ValueError('Invalid report parameters')
        return scan.report(max(0, offset), params.get('filter') != 'all', q)

    def cancel_action(self, params):
        scan = self.get(params.get('scanId'))
        scan.stop.set()
        return scan.report()

    def close(self):
        with self.lock:
            self.closed = True
            if self.current: self.current.stop.set()
            worker = self.worker
        # Native FLAC subprocesses are cancelled and reaped by the existing worker.
        if worker is not None: worker.join()
        with self.lock:
            self.current = self.worker = None

    def start(self, selection):
        if not isinstance(selection, dict): raise ValueError('Invalid selection')
        if isinstance(selection.get('albumId'), str) and selection['albumId']:
            args = {'album': selection['albumId']}
        elif isinstance(selection.get('library_id'), str) and selection['library_id'] and isinstance(selection.get('path'), str):
            self.library.settings.get_library(selection['library_id'])
            args = {'library_id': selection['library_id'], 'folder': selection['path']}
        else: raise ValueError('Select an album or folder')
        with self.lock:
            if self.closed: raise ValueError('Scanner closed')
            if self.worker is not None and self.worker.is_alive():
                raise ValueError('A scan is already running')
            scan = self.current = Scan(args)
            self.worker = threading.Thread(target=self.run, args=(scan,), daemon=True)
            self.worker.start()
        return scan

    def get(self, scan_id):
        with self.lock:
            if not self.current or self.current.id != scan_id: raise KeyError('Scan not found')
            return self.current

    def run(self, scan):
        state, error = 'complete', ''
        try:
            tracks, seen, offset = [], set(), 0
            while not scan.cancelled():
                page = self.library.tracks.tracks(**scan.selection, limit=PAGE_SIZE, offset=offset)
                for t in page['items']:
                    if t['id'] not in seen and not hidden_media_path(t['rel']):
                        tracks.append({key:t[key] for key in ('id','library_id','rel','title','source','codec')}); seen.add(t['id'])
                offset += len(page['items'])
                if offset >= page['total'] or not page['items']: break
            with scan.lock: scan.total = len(tracks)
            self.scan_tracks(scan, tracks)
        except Exception as e:
            state, error = 'failed', str(e)
        finally:
            with scan.lock:
                scan.state = 'cancelled' if scan.stop.is_set() else state
                scan.error = error; scan.finished = time.monotonic()
