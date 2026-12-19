"""Read-only matching evidence and exact FLAC PCM hashing."""
import hashlib
import os
import selectors
import subprocess
import time
from collections import defaultdict

from backend.core.text import norm
from backend.library.paths import hidden_media_path
from backend.library.sources import MORA_ISRC
from backend.library.tracks.repository import track_filters
from backend.library.visibility import enabled_library
from backend.media.audio_info import row_tag_fields
from backend.media.flac.reader import Conflict, read_metadata, stat_key, streaminfo
from backend.metadata.track import isrc_value
from backend.metadata.read import tracks as saved_tracks

KINDS = ('identity', 'isrc', 'streaminfo', 'pcm')
DISPLAY = ('id', 'library_id', 'rel', 'title', 'artist', 'album', 'album_id', 'source',
           'codec', 'bits', 'rate', 'channels', 'duration', 'size', 'mtime', 'cover', 'disc', 'track', 'available')


def indexed_rows(library, selection):
    clauses, args = track_filters(album=selection.get('albumId', ''), library_id=selection.get('library_id', ''), folder=selection.get('path'))
    # A read-only snapshot, with adopted ISRC rather than live provider caches.
    with library.database.connect() as c:
        c.execute('PRAGMA query_only=ON')
        c.execute('BEGIN')
        sql = 'SELECT ' + ','.join('tracks.'+k for k in DISPLAY) + ',tracks.tags FROM tracks WHERE '
        rows = c.execute(sql + enabled_library() + ' AND ' + ' AND '.join(clauses) + ' ORDER BY tracks.id', args).fetchall()
        rows = [r for r in rows if not hidden_media_path(r['rel'])]
        saved = saved_tracks(c, rows)
        return [dict(row, saved_isrc=saved.get(row['id'], {}).get('meta', {}).get('isrc', [])) for row in rows]


def isrc_evidence(row):
    tags = row_tag_fields(row)
    result = []
    for source, values in (('tag', tags.get('isrc', [])), ('mora', tags.get(MORA_ISRC, [])), ('external', row['saved_isrc'])):
        if not isinstance(values, list): raise ValueError('Invalid ISRC values')
        for value in dict.fromkeys(isrc_value(v) for v in values):
            if value: result.append(dict(source=source, value=value))
    return result


def status(state, detail=''):
    return dict(state=state, detail=detail)


def evidence(row, checks):
    e = dict(track={k:row[k] for k in DISPLAY}, isrc=[], audio=None, streaminfo_md5=None, pcm_md5=None,
             signature=None, stale=False, checks={k:status('pending' if k in checks else 'unchecked') for k in KINDS})
    if 'identity' in checks:
        e['checks']['identity'] = status('valid' if (row['artist'] or '').strip() and (row['title'] or '').strip() else 'missing',
                                         '' if (row['artist'] or '').strip() and (row['title'] or '').strip() else 'Artist / Title 缺失')
    if 'isrc' in checks:
        try:
            e['isrc'] = isrc_evidence(row)
            n = len({v['value'] for v in e['isrc']})
            e['checks']['isrc'] = status('conflict' if n>1 else 'valid' if n else 'missing',
                                        'ISRC 来源冲突' if n>1 else '' if n else '无有效 ISRC')
        except (ValueError, TypeError, AttributeError) as exc:
            e['checks']['isrc'] = status('failed', str(exc))
    return e


def header(path):
    before = stat_key(path.stat())
    blocks = read_metadata(path, {0})
    if not blocks or blocks[0].code != 0 or blocks[0].length != 34 or sum(b.code == 0 for b in blocks) != 1:
        raise ValueError('Invalid STREAMINFO')
    info = streaminfo(blocks[0])
    if not info['sample_rate'] or not 4 <= info['bits_per_sample'] <= 32:
        raise ValueError('Invalid STREAMINFO audio format')
    if stat_key(path.stat()) != before: raise Conflict('File changed while reading')
    audio = dict(rate=info['sample_rate'], bits=info['bits_per_sample'], channels=info['channels'], total_samples=info['total_samples'])
    return before, audio, info['audio_md5'] if info['audio_md5'] != '0'*32 else None


def decode_pcm(executable, path, audio, signature, stop, *, timeout=1800):
    """Hash signed little-endian interleaved PCM; never publish partial output."""
    if stop(): return None
    if stat_key(path.stat()) != signature: raise Conflict('File changed before decoding')
    digest = hashlib.md5(); length = 0; diagnostic = b''
    deadline = time.monotonic() + timeout
    args = [executable, '-d', '-c', '--silent', '--force-raw-format', '--endian=little', '--sign=signed', '--', str(path)]
    # Both pipes are drained with bounded memory; cancellation also works during silence.
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(proc.stdout, selectors.EVENT_READ, 'pcm')
                sel.register(proc.stderr, selectors.EVENT_READ, 'error')
                while sel.get_map() or proc.poll() is None:
                    if stop(): return None
                    if time.monotonic() >= deadline: raise TimeoutError('FLAC decode timed out')
                    if not sel.get_map():
                        try: proc.wait(timeout=.2)
                        except subprocess.TimeoutExpired: pass
                        continue
                    for key, _ in sel.select(.2):
                        chunk = os.read(key.fd, 65536)
                        if not chunk: sel.unregister(key.fileobj); continue
                        if key.data == 'pcm': digest.update(chunk); length += len(chunk)
                        else: diagnostic = (diagnostic + chunk)[-2000:]
            if proc.returncode:
                raise ValueError(f'FLAC decode failed (exit {proc.returncode}): {diagnostic.decode("utf-8", "replace").strip()}')
        finally:
            if proc.poll() is None: proc.kill()
            proc.wait()
    if stop(): return None
    if stat_key(path.stat()) != signature: raise Conflict('File changed during decoding')
    frame_bytes = ((audio['bits']+7)//8)*audio['channels']
    if not length or length % frame_bytes: raise ValueError('Invalid decoded PCM length')
    samples = length // frame_bytes
    if audio['total_samples'] and audio['total_samples'] != samples: raise ValueError('Decoded sample count differs from STREAMINFO')
    return digest.hexdigest(), samples


def group_keys(e, kind):
    if e['stale']: return []
    t=e['track']; state=e['checks'][kind]['state']
    if kind == 'identity': return [(t['artist'], t['title'])] if state == 'valid' else []
    if kind == 'isrc': return [(v,) for v in sorted({x['value'] for x in e['isrc']})] if state in ('valid','conflict') else []
    if state != 'valid': return []
    md5 = e['streaminfo_md5' if kind == 'streaminfo' else 'pcm_md5']
    a = e['audio']
    samples = a['total_samples'] if kind == 'streaminfo' else a['decoded_samples']
    return [(md5, a['rate'], a['bits'], a['channels'], samples)] if md5 and samples else []


def groups(tracks, kind):
    buckets = defaultdict(list)
    for e in tracks.values():
        for key in group_keys(e,kind): buckets[key].append(e['track']['id'])
    return [(key,ids) for key,ids in sorted(buckets.items()) if len(ids)>1]


def matches(e, keyword):
    t=e['track']
    return not keyword or any(keyword in norm(str(t[k] or '')) for k in ('title','artist','album','rel','source')) or any(keyword in norm(x['value']) for x in e['isrc']) or any(keyword in (e[k] or '') for k in ('streaminfo_md5','pcm_md5'))
