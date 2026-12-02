"""Read-only FLAC integrity scans. One native decode per file, in CLI batches."""
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from collections import Counter
from pathlib import Path

from ...flac_manager.reader import read, streaminfo, stat_key, Conflict
from ...flac_manager.validators import mora

BATCH_SIZE = 64
PAGE_SIZE = 1000
IDLE_TIMEOUT = 120


def clean_output(line):
    # FLAC rewrites terminal progress with backspaces and carriage returns.
    # Preserve the diagnostic text instead of replaying terminal cursor movement.
    line = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', line)
    line = re.sub(r'[\x00-\x1f\x7f]', '', line).strip()
    return re.sub(r'^(?:(?:testing,\s*)?\d+% complete\s*)+', '', line, flags=re.IGNORECASE).strip()


def file_result(lines, returncode=None):
    errors = [line for line in lines if 'ERROR' in line.upper() or 'md5 signature mismatch' in line.lower()]
    detail = '\n'.join(line for line in lines if 'WARNING' in line.upper() or 'ERROR' in line.upper())[-1500:]
    if errors:
        return ('failed', 'failed' if any('md5 signature mismatch' in line.lower() for line in errors) else 'unknown', detail or errors[-1])
    if any(re.search(r'(?:^|[\s\x08])ok\s*$', line, re.IGNORECASE) for line in lines) or returncode == 0:
        return ('passed', 'no_md5' if any('md5 signature' in line.lower() and 'unset' in line.lower() for line in lines) else 'passed', detail)
    if returncode is not None:
        diagnostic = '\n'.join(lines)[-1000:]
        return ('unknown', 'unknown', detail or f'No conclusive FLAC result (exit {returncode})' + (f': {diagnostic}' if diagnostic else ''))
    return None


class NativeResults:
    """Collect named CLI diagnostics and publish completed files, not batches."""
    def __init__(self, names, on_result):
        self.names = {name: i for i, name in enumerate(names)}
        self.lines = [[] for _ in names]
        self.current = None
        self.results = {}
        self.on_result = on_result
        self.pending = b''
        self.tail = ''

    def line(self, raw):
        line = clean_output(raw.decode('utf-8', 'replace'))
        if not line: return
        self.tail = (self.tail + '\n' + line)[-1500:]
        match = re.match(r'^(\d+\.flac):\s*(.*)$', line)
        if match:
            index = self.names.get(match[1])
            if index != self.current:
                self.publish(self.current)
                self.current = index
            line = clean_output(match[2])
        if self.current is not None and line:
            self.lines[self.current].append(line)
            if re.search(r'(?:^|[\s\x08])ok\s*$', line, re.IGNORECASE): self.publish(self.current)

    def feed(self, chunk):
        parts = re.split(br'[\r\n]', self.pending + chunk)
        self.pending = parts.pop()
        for part in parts: self.line(part)

    def publish(self, index, returncode=None):
        if index is None or index in self.results: return
        result = file_result(self.lines[index], returncode)
        if result is not None:
            self.results[index] = result
            if self.on_result: self.on_result(index, result)

    def finish(self, returncode):
        if self.pending: self.line(self.pending)
        # Exit zero proves that every supplied file was tested, including CLI
        # versions whose success output is overwritten by terminal statistics.
        results = [file_result(lines, returncode) for lines in self.lines]
        if returncode and all(result[0] == 'passed' for result in results):
            raise RuntimeError(f'FLAC process ended unexpectedly (exit {returncode}): {self.tail}')
        for index in range(len(self.lines)): self.publish(index, returncode)
        return results


def native_test(executable, files, stop, on_result=None):
    # Short, unique aliases avoid ambiguous diagnostics for duplicate/unusual filenames
    # and keep argv small even for deeply nested libraries. No audio is copied.
    with tempfile.TemporaryDirectory(prefix='resonance-integrity-') as directory:
        names = [f'{i:04d}.flac' for i in range(len(files))]
        for name, path in zip(names, files):
            (Path(directory) / name).symlink_to(path)
        env = dict(os.environ, LC_ALL='C')
        parser = NativeResults(names, on_result)
        with subprocess.Popen([os.path.abspath(executable), '-t', '--no-silent', '--', *names], cwd=directory,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=env) as proc:
            chunks = queue.Queue()

            def read_output():
                try:
                    while chunk := proc.stderr.read1(65536): chunks.put(chunk)
                except OSError as exc:
                    chunks.put(exc)
                finally:
                    chunks.put(None)

            reader = threading.Thread(target=read_output, daemon=True)
            reader.start()
            deadline = time.monotonic() + 1800
            try:
                while True:
                    if stop(): return None
                    if time.monotonic() >= deadline: raise TimeoutError('FLAC batch timed out')
                    try: chunk = chunks.get(timeout=.25)
                    except queue.Empty: continue
                    if chunk is None: break
                    if isinstance(chunk, OSError): raise chunk
                    parser.feed(chunk)
                return parser.finish(proc.wait(timeout=max(.1, deadline-time.monotonic())))
            finally:
                if proc.poll() is None: proc.kill()
                proc.wait()
                reader.join()


def scan_batch(library, tracks, executable, stop, on_row=None):
    rows, candidates = [], []
    def emit(row):
        if on_row: on_row(row)
    for t in tracks:
        if stop(): return []
        row = dict(id=t['id'], title=t['title'], rel=t['rel'], source=t['source'],
                   header='skipped', flac='skipped', pcm='skipped', status='skipped', detail=[])
        rows.append(row)
        if t['codec'] != 'FLAC':
            row['detail'].append('Non-FLAC'); emit(row); continue
        try:
            path = library.path(t)
            snapshot = read(path)
            info = streaminfo(snapshot.blocks[0])
            check = mora(snapshot)
            row['header'] = 'failed' if check.get('passed') is False else 'passed'
            if row['header'] == 'failed':
                row['detail'].extend(f"mora · {c['name']}: {c['actual']} (expected {c['expected']})"
                                     for c in check['checks'] if not c['passed'])
            row['md5'] = info['audio_md5']
            candidates.append((row, path, stat_key(snapshot.stat)))
        except Conflict as e:
            row.update(header='unknown', status='warning'); row['detail'].append(str(e)); emit(row)
        except (OSError, KeyError) as e:
            row.update(header='unknown', status='warning'); row['detail'].append(getattr(e, 'strerror', None) or 'File unavailable'); emit(row)
        except ValueError as e:
            row.update(header='failed', status='failed'); row['detail'].append(str(e)); emit(row)
    if stop(): return []
    if candidates:
        completed = set()
        def finish(index, result):
            if index in completed: return
            completed.add(index)
            row, path, before = candidates[index]
            flac, pcm, detail = result
            try:
                unchanged = stat_key(path.stat()) == before
            except OSError:
                unchanged = False
            if not unchanged:
                row.update(header='unknown', flac='unknown', pcm='unknown', status='warning')
                row['detail'].append('File changed during scan')
            else:
                row.update(flac=flac, pcm='no_md5' if pcm == 'passed' and row['md5'] == '0'*32 else pcm)
                if detail: row['detail'].append(detail)
                row['status'] = ('failed' if 'failed' in (row['header'], row['flac'], row['pcm']) else
                                 'passed' if (row['header'], row['flac'], row['pcm']) == ('passed',)*3 and not detail else 'warning')
            emit(row)

        if executable:
            try:
                results = native_test(executable, [path for _, path, _ in candidates], stop, finish)
                if results is None: return []
            except (OSError, TimeoutError, subprocess.TimeoutExpired) as e:
                results = [('unknown', 'unknown', str(e))] * len(candidates)
        else:
            results = [('unknown', 'unknown', 'flac CLI unavailable')] * len(candidates)
        for index, result in enumerate(results): finish(index, result)
    return rows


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

    def report(self, offset=0, problems=True):
        with self.lock:
            self.last_seen = time.monotonic()
            rows = self.problems if problems else self.rows
            return dict(id=self.id, state=self.state, total=self.total, processed=len(self.rows),
                        counts={key:self.counts[key] for key in ('passed','failed','warning','skipped')},
                        elapsed=round((self.finished or time.monotonic())-self.started, 1),
                        error=self.error, result_total=len(rows), items=rows[offset:offset+50])


class IntegrityScanner:
    def __init__(self, library):
        self.library = library
        self.lock = threading.Lock()
        self.current = None

    def start(self, selection):
        if not isinstance(selection, dict): raise ValueError('Invalid selection')
        if isinstance(selection.get('albumId'), str) and selection['albumId']:
            args = {'album': selection['albumId']}
        elif isinstance(selection.get('rootId'), str) and selection['rootId'] and isinstance(selection.get('path'), str):
            self.library.get_root(selection['rootId'])
            args = {'root': selection['rootId'], 'folder': selection['path']}
        else: raise ValueError('Select an album or folder')
        with self.lock:
            if self.current and self.current.state == 'running':
                raise ValueError('An integrity scan is already running')
            scan = self.current = Scan(args)
            threading.Thread(target=self.run, args=(scan,), daemon=True).start()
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
                page = self.library.tracks(**scan.selection, limit=PAGE_SIZE, offset=offset)
                for t in page['items']:
                    if t['id'] not in seen:
                        tracks.append({key:t[key] for key in ('id','root','rel','title','source','codec')}); seen.add(t['id'])
                offset += len(page['items'])
                if offset >= page['total'] or not page['items']: break
            # Keep FLAC batches dense in mixed-format libraries.
            tracks.sort(key=lambda t: t['codec'] != 'FLAC')
            with scan.lock: scan.total = len(tracks)
            executable = shutil.which('flac')
            for i in range(0, len(tracks), BATCH_SIZE):
                if scan.cancelled(): break
                scan_batch(self.library, tracks[i:i+BATCH_SIZE], executable, scan.cancelled, scan.add)
        except Exception as e:
            state, error = 'failed', str(e)
        finally:
            with scan.lock:
                scan.state = 'cancelled' if scan.stop.is_set() else state
                scan.error = error; scan.finished = time.monotonic()
