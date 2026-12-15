"""Bounded source spectrum analysis, owned entirely by the extension."""
import base64
import json
import math
import os
import selectors
import shutil
import subprocess
import threading
import time

from backend.media.streaming import fingerprint

RATE = 48000
WINDOW = 4096
HOP = 2400
BANDS = 32
MIN_HZ = 50
MAX_HZ = 16000
MIN_DB = -80
MAX_SECONDS = 15 * 60
MAX_CHANNELS = 8
TIMEOUT = 15
READ_SIZE = 65536


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise ValueError('频谱分析超时，请重试')
    return seconds


def audio_facts(exe, path, deadline):
    # The shared general-purpose probe has a longer timeout. Here the two
    # subprocesses must share one short deadline and only channel facts are needed.
    try:
        result = subprocess.run(
            [exe, '-v', 'error', '-protocol_whitelist', 'file,pipe',
             '-select_streams', 'a:0', '-show_entries',
             'stream=channels,duration:format=duration', '-of', 'json', str(path)],
            capture_output=True, check=True, timeout=remaining(deadline))
        info = json.loads(result.stdout)
        stream = info['streams'][0]
        channels = stream['channels']
        duration = float(stream.get('duration') or info['format']['duration'])
    except subprocess.TimeoutExpired as exc:
        raise ValueError('频谱分析超时，请重试') from exc
    except (OSError, subprocess.SubprocessError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise ValueError('无法读取音源规格') from exc
    if type(channels) is not int or not 1 <= channels <= MAX_CHANNELS:
        raise ValueError('频谱分析支持 1–8 声道')
    if not math.isfinite(duration) or not 0 < duration <= MAX_SECONDS:
        raise ValueError('频谱分析支持 15 分钟以内的音频')
    return channels


def decoded_chunks(exe, path, channels, deadline):
    """Yield bounded PCM chunks; the caller closes the generator on any error."""
    cmd = [exe, '-nostdin', '-hide_banner', '-loglevel', 'error', '-xerror',
           '-protocol_whitelist', 'file,pipe', '-threads', '1', '-i', str(path),
           '-map', '0:a:0', '-vn', '-sn', '-dn', '-filter_threads', '1',
           '-ar', str(RATE), '-ac', str(channels), '-threads', '1',
           '-t', str(MAX_SECONDS + HOP / RATE), '-c:a', 'pcm_f32le', '-f', 'f32le', '-']
    try:
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
            try:
                with selectors.DefaultSelector() as ready:
                    ready.register(process.stdout, selectors.EVENT_READ)
                    while True:
                        if not ready.select(remaining(deadline)):
                            raise ValueError('频谱分析超时，请重试')
                        chunk = os.read(process.stdout.fileno(), READ_SIZE)
                        if not chunk:
                            break
                        yield chunk
                if process.wait(timeout=remaining(deadline)):
                    raise ValueError('无法解码音频')
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
    except subprocess.TimeoutExpired as exc:
        raise ValueError('频谱分析超时，请重试') from exc
    except OSError as exc:
        raise ValueError('无法解码音频') from exc


def spectrum(chunks, channels, np, deadline):
    """20 centered frames/s; fixed RMS dBFS bands, averaging channel power."""
    edges = np.geomspace(MIN_HZ, MAX_HZ, BANDS + 1)
    frequencies = np.fft.rfftfreq(WINDOW, 1 / RATE)
    starts = np.searchsorted(frequencies, edges)
    window = np.hanning(WINDOW).astype(np.float32)
    normalization = 2 / (WINDOW * float(np.sum(window * window)))
    stride = channels * 4
    # Zero-padding the analysis window at the source edges allows the first
    # frame to correspond to t=0; frame centers never extend past the source.
    pending = bytes(WINDOW // 2 * stride)
    size = 0
    values = bytearray()

    def append_frame():
        remaining(deadline)
        samples = np.frombuffer(pending, dtype='<f4', count=WINDOW * channels).reshape(WINDOW, channels)
        power = np.mean(np.abs(np.fft.rfft(samples * window[:, None], axis=0)) ** 2, axis=1)
        bands = np.add.reduceat(power[starts[0]:starts[-1]], starts[:-1] - starts[0]) * normalization
        if not np.all(np.isfinite(bands)):
            raise ValueError('无效频谱数据')
        db = 10 * np.log10(np.maximum(bands, 10 ** (MIN_DB / 10)))
        values.extend(np.rint(np.clip((db - MIN_DB) / -MIN_DB, 0, 1) * 255).astype(np.uint8).tobytes())

    for chunk in chunks:
        remaining(deadline)
        size += len(chunk)
        if size > MAX_SECONDS * RATE * stride:
            raise ValueError('频谱分析支持 15 分钟以内的音频')
        pending += chunk
        while len(pending) >= WINDOW * stride:
            append_frame()
            pending = pending[HOP * stride:]
    if not size or size % stride:
        raise ValueError('无法读取完整音频')
    samples = size // stride
    pending += bytes(WINDOW // 2 * stride)
    while len(values) // BANDS * HOP < samples:
        append_frame()
        pending = pending[HOP * stride:]
    return dict(bandEdges=edges.tolist(), frameInterval=HOP / RATE, frameStart=0,
                frameCount=len(values) // BANDS, duration=samples / RATE, minDb=MIN_DB,
                frames=base64.b64encode(values).decode('ascii'))


class VisualizerService:
    def __init__(self, library):
        self.library = library
        self.lock = threading.Lock()
        self.actions = {'spectrum.read': self.read}

    def read(self, params):
        track_id = params.get('trackId')
        if set(params) != {'trackId'} or not isinstance(track_id, str) or not track_id.strip():
            raise ValueError('需要有效的曲目 ID')
        if not self.lock.acquire(blocking=False):
            raise ValueError('频谱分析正在处理其他曲目，请重试')
        try:
            track = self.library.tracks.track(track_id)
            if not track['available']:
                raise FileNotFoundError('曲目不可用')
            path = self.library.settings.path(track)
            identity = fingerprint(path)
            ffmpeg, ffprobe = shutil.which('ffmpeg'), shutil.which('ffprobe')
            if not ffmpeg or not ffprobe:
                raise ValueError('频谱分析需要 FFmpeg 和 FFprobe')
            try:
                import numpy as np
            except ImportError as exc:
                raise ValueError('请在服务端 Python 环境中安装 NumPy 后重试') from exc
            deadline = time.monotonic() + TIMEOUT
            channels = audio_facts(ffprobe, path, deadline)
            chunks = decoded_chunks(ffmpeg, path, channels, deadline)
            try:
                result = spectrum(chunks, channels, np, deadline)
            finally:
                chunks.close()
            if fingerprint(path) != identity:
                raise ValueError('音源已变化，请重试')
            remaining(deadline)
            return dict(trackId=track_id, **result)
        finally:
            self.lock.release()

    def close(self):
        # ExtensionState has already waited for the bounded in-flight action.
        pass


create = VisualizerService
