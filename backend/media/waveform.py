"""Read-only waveform analysis, independent of the playback/transcode pipeline."""
import hashlib
import json
import math
import os
import shutil
import subprocess
import tempfile
import threading

from backend.media.streaming import fingerprint, probe

POINTS = 512
MAX_DURATION = 4 * 3600


class WaveformBusy(Exception):
    pass


def extract_levels(path):
    exe = shutil.which('ffmpeg')
    if not exe or not shutil.which('ffprobe'):
        raise ValueError('波形分析需要 FFmpeg 和 FFprobe')
    try:
        spec = probe(path)
        duration, rate = spec['duration'], spec['rate']
        if not math.isfinite(duration) or not 0 < duration <= MAX_DURATION or not 0 < rate <= 768000:
            raise ValueError('无法分析此音频时长或采样率')
        # RMS energy across channels, without a mono mix that cancels opposite-phase audio.
        size = min(65536, max(1, math.ceil(duration * rate / POINTS)))
        filters = (f'asetnsamples=n={size}:p=0,'
                   'astats=metadata=1:reset=1:measure_perchannel=none:measure_overall=RMS_level,'
                   "ametadata=mode=print:key=lavfi.astats.Overall.RMS_level:file='pipe\\:1'")
        result = subprocess.run([exe, '-nostdin', '-hide_banner', '-loglevel', 'error', '-xerror',
                                 '-threads', '1', '-i', str(path), '-map', '0:a:0',
                                 '-vn', '-sn', '-dn', '-filter_threads', '1', '-af', filters,
                                 '-t', str(duration + size / rate), '-f', 'null', '-'],
                                capture_output=True, timeout=30, check=True)
        levels = []
        for line in result.stdout.splitlines():
            if line.startswith(b'lavfi.astats.Overall.RMS_level='):
                db = float(line.split(b'=', 1)[1])
                if math.isnan(db): raise ValueError('无效波形数据')
                levels.append(1 if db >= 0 else 10 ** (db / 20))
        if not levels:
            raise ValueError('无法读取完整波形')
        if len(levels) > POINTS:
            # Combine energy rather than selecting a transient maximum from each interval.
            blocks = [levels[i*len(levels)//POINTS:(i+1)*len(levels)//POINTS] for i in range(POINTS)]
            levels = [math.sqrt(sum(v*v for v in block)/len(block)) for block in blocks]
        # Relative to this track, retaining quiet passages and genuine silence.
        maximum = max(levels)
        return [round(255*v/maximum) for v in levels] if maximum else [0]*len(levels)
    except (OSError, subprocess.SubprocessError, KeyError, IndexError) as exc:
        raise ValueError('波形分析失败') from exc


class Waveforms:
    def __init__(self, data, tracks, settings):
        self.tracks = tracks
        self.settings = settings
        self.root = data / 'cache' / 'waveforms'
        self.lock = threading.Lock()

    def get(self, track_id):
        track = self.tracks.track(track_id)
        if not track['available']:
            raise FileNotFoundError('Track offline')
        path = self.settings.path(track)
        identity = [str(path), fingerprint(path)]
        # One cache record per track; replacing the source invalidates the record.
        cache = self.root / (hashlib.sha256(track_id.encode()).hexdigest() + '.json')
        if self.root.parent.is_symlink() or self.root.is_symlink():
            raise ValueError('Waveform cache directory cannot be a symlink')
        def cached():
            if cache.is_symlink() or not cache.is_file():
                return None
            try:
                with cache.open('rb') as file:
                    data = json.loads(file.read(16384))
                levels = data['levels']
                if (data['source'] == identity and isinstance(levels, list) and
                    0 < len(levels) <= POINTS and all(type(v) is int and 0 <= v <= 255 for v in levels)):
                    return levels
            except (OSError, ValueError, KeyError, TypeError):
                pass
            return None
        levels = cached()
        if levels is not None:
            return levels
        # Do not occupy every HTTP worker when clients request different tracks.
        if not self.lock.acquire(blocking=False):
            raise WaveformBusy()
        try:
            levels = cached()
            if levels is not None:
                return levels
            levels = extract_levels(path)
            if fingerprint(path) != identity[1]:
                raise ValueError('音源已变化，请重试')
            # Cache writes are optional; analysis still works on a read-only cache volume.
            tmp = None
            try:
                self.root.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.root, delete=False) as file:
                    tmp = file.name
                    json.dump({'source': identity, 'levels': levels}, file, separators=(',', ':'))
                os.replace(tmp, cache)
            except OSError:
                pass
            finally:
                if tmp:
                    try: os.unlink(tmp)
                    except OSError: pass
            return levels
        finally:
            self.lock.release()
