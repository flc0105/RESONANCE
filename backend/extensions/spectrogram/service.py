"""Read-only, original-rate FLAC spectrograms. No persistent analysis state."""
import base64
from io import BytesIO
import os
import selectors
import shutil
import subprocess
import threading
import time

from PIL import Image
from backend.media.flac.reader import read_metadata, streaminfo
from backend.media.streaming import fingerprint

WINDOW = 2048
WIDTH = 1200
HEIGHT = WINDOW // 2 + 1
MIN_DB = -120
MAX_SECONDS = 15 * 60
MAX_SAMPLES = 180_000_000
TIMEOUT = 60


def remaining(deadline):
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise ValueError('时频谱分析超时，请重试')
    return seconds


def source_info(path):
    blocks = read_metadata(path, {0})
    if (not blocks or blocks[0].code != 0 or blocks[0].length != 34
            or sum(b.code == 0 for b in blocks) != 1):
        raise ValueError('Invalid STREAMINFO')
    info = streaminfo(blocks[0])
    rate, count = info['sample_rate'], info['total_samples']
    if not rate or not 4 <= info['bits_per_sample'] <= 32 or not count:
        raise ValueError('无法确认 FLAC 音源规格或总采样数')
    if count > MAX_SAMPLES or count > rate * MAX_SECONDS:
        raise ValueError('时频谱分析支持 15 分钟且不超过 1.8 亿采样点的音频')
    return info


def decoded_chunks(exe, path, channel, deadline):
    # pan selects one channel by index without mixing or changing sample rate.
    cmd = [exe, '-nostdin', '-hide_banner', '-loglevel', 'error', '-xerror',
           '-protocol_whitelist', 'file,pipe', '-threads', '1', '-i', str(path),
           '-map', '0:a:0', '-vn', '-sn', '-dn', '-filter_threads', '1',
           '-af', f'pan=mono|c0=c{channel}', '-c:a', 'pcm_f32le', '-f', 'f32le', '-']
    try:
        with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
            try:
                with selectors.DefaultSelector() as ready:
                    ready.register(process.stdout, selectors.EVENT_READ)
                    while True:
                        if not ready.select(remaining(deadline)):
                            raise ValueError('时频谱分析超时，请重试')
                        chunk = os.read(process.stdout.fileno(), 65536)
                        if not chunk:
                            break
                        yield chunk
                if process.wait(timeout=remaining(deadline)):
                    raise ValueError('无法完整解码 FLAC')
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
    except subprocess.TimeoutExpired as exc:
        raise ValueError('时频谱分析超时，请重试') from exc
    except OSError as exc:
        raise ValueError('无法解码 FLAC') from exc


def analyze(chunks, count, np, deadline):
    """Equal time intervals, Hann FFTs normalized by N, then mean dB.

    Like Spek, average logarithmic magnitudes rather than linear power.
    Include a final end-aligned window in each interval when necessary so
    residual samples are represented; short intervals are zero-padded.
    """
    width = min(WIDTH, max(1, count // WINDOW))
    db = np.empty((width, HEIGHT), dtype=np.float64)
    window = np.hanning(WINDOW)
    pending = bytearray()
    received = column = 0

    for chunk in chunks:
        remaining(deadline)
        received += len(chunk)
        if received > count * 4:
            raise ValueError('FLAC 解码采样数与 STREAMINFO 不一致')
        pending.extend(chunk)
        while column < width:
            size = ((column + 1) * count // width - column * count // width)
            if len(pending) < size * 4:
                break
            remaining(deadline)
            samples = np.frombuffer(bytes(pending[:size * 4]), dtype='<f4')
            del pending[:size * 4]
            if not np.isfinite(samples).all():
                raise ValueError('无效音频采样')
            if size < WINDOW:
                left = (WINDOW - size) // 2
                samples = np.pad(samples, (left, WINDOW - size - left))
            windows = np.lib.stride_tricks.sliding_window_view(samples, WINDOW)
            batch = windows[::WINDOW]
            if len(windows) % WINDOW != 1:
                batch = np.concatenate((batch, windows[-1:]), axis=0)
            magnitude = np.abs(np.fft.rfft(batch * window, axis=1)) / WINDOW
            # A finite numerical floor, well below the display range, keeps
            # silent windows from making the logarithmic mean undefined.
            levels = 20 * np.log10(np.maximum(magnitude, 1e-15))
            db[column] = np.clip(levels.mean(axis=0), MIN_DB, 0)
            column += 1
    if received != count * 4:
        raise ValueError('FLAC 解码采样数与 STREAMINFO 不一致')
    if column != width or pending:
        raise ValueError('时频谱分析不完整')
    return db


def palette(np):
    # SoX-style spectral colors (Rob Sykes), also used by Spek.
    # Smooth piecewise intensity curves, sampled at 256 display levels.
    level = np.linspace(0, 1, 256)
    red = np.sin(np.clip((level - .13) / .60, 0, 1) * np.pi / 2)
    green = np.sin(np.clip((level - .60) / .31, 0, 1) * np.pi / 2)
    blue = np.where(level < .60, .5 * np.sin(level / .60 * np.pi),
                    np.clip((level - .78) / .22, 0, 1))
    return np.floor(np.stack((red, green, blue), axis=1) * 255 + .5).astype(np.uint8)


def render(db, colors, np):
    """Only the heatmap, retaining every FFT bin (including DC and Nyquist)."""
    indices = np.rint(np.clip((db.T[::-1] - MIN_DB) / -MIN_DB, 0, 1) * 255).astype(np.uint8)
    plot = Image.fromarray(indices)
    plot.putpalette(colors.ravel().tolist())
    plot = plot.resize((WIDTH, HEIGHT), Image.Resampling.NEAREST)
    output = BytesIO()
    plot.save(output, format='PNG')
    return base64.b64encode(output.getvalue()).decode('ascii')


class SpectrogramService:
    def __init__(self, library):
        self.library = library
        self.lock = threading.Lock()
        self.actions = {'spectrogram.read': self.read}

    def read(self, params):
        track_id, channel = params.get('trackId'), params.get('channel')
        if (set(params) != {'trackId', 'channel'} or not isinstance(track_id, str)
                or not track_id.strip() or type(channel) is not int or channel < 0):
            raise ValueError('需要有效的曲目 ID 和声道')
        if not self.lock.acquire(blocking=False):
            raise ValueError('时频谱分析正在处理其他曲目，请重试')
        try:
            track = self.library.tracks.track(track_id)
            if track['codec'] != 'FLAC' or not track['available']:
                raise ValueError('请选择可用的 FLAC 曲目')
            path = self.library.settings.path(track)
            identity = fingerprint(path)
            info = source_info(path)
            if channel >= info['channels']:
                raise ValueError('无效声道')
            exe = shutil.which('ffmpeg')
            if not exe:
                raise ValueError('时频谱分析需要 FFmpeg')
            try:
                import numpy as np
            except ImportError as exc:
                raise ValueError('请在服务端 Python 环境中安装 NumPy 后重试') from exc
            deadline = time.monotonic() + TIMEOUT
            chunks = decoded_chunks(exe, path, channel, deadline)
            try:
                db = analyze(chunks, info['total_samples'], np, deadline)
            finally:
                chunks.close()
            colors = palette(np)
            png = render(db, colors, np)
            remaining(deadline)
            if fingerprint(path) != identity:
                raise ValueError('音源已变化，请重试')
            return dict(trackId=track_id, name=path.name, channel=channel, channels=info['channels'],
                        rate=info['sample_rate'], bits=info['bits_per_sample'], duration=info['duration'],
                        width=WIDTH, height=HEIGHT, minDb=MIN_DB, fft=WINDOW,
                        palette=['#%02x%02x%02x' % tuple(rgb) for rgb in colors], png=png)
        finally:
            self.lock.release()

    def close(self):
        # ExtensionState waits for bounded in-flight actions before closing.
        pass


create = SpectrogramService
