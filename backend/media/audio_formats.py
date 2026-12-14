"""Media facts and standard PCM representation; codec capabilities for transcoding only."""
from functools import lru_cache
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
from threading import Lock
import time


def _capability_output(exe, option):
    try:
        return subprocess.run([exe, '-v', 'error', option],
                              env=dict(os.environ, LC_ALL='C'), capture_output=True,
                              encoding='utf-8', check=True, timeout=15).stdout
    except (OSError, UnicodeError, subprocess.SubprocessError) as exc:
        logging.getLogger(__name__).warning('FFprobe %s unavailable: %s', option, exc)
        return ''


def _parse_codecs(text):
    # FFmpeg show_codecs(): D/E, media type, I, L (lossy), S (lossless).
    if not all(flag in text for flag in ('..A...', '....L.', '.....S')):
        return {}
    result = {}
    for line in text.splitlines():
        match = re.fullmatch(r'\s*([D.][E.]A[I.][L.][S.])\s+(\S+)\s+.*', line)
        if match:
            flags, name = match.groups()
            if name in result:
                return {}
            lossy, lossless = flags[4] == 'L', flags[5] == 'S'
            result[name] = {'name': name, 'lossless': lossless if lossy != lossless else None,
                            'mixed': lossy and lossless}
    return result


# A successful capability table is stable for this executable. Transient
# failures get a short negative-cache window, shared by concurrent callers.
_CAPABILITY_RETRY_SECONDS = 5


class _CapabilityQuery:
    def __init__(self, exe, option):
        self.exe = exe
        self.option = option
        self.lock = Lock()
        self.value = None
        self.retry_at = None

    def read(self, parse, valid=bool):
        with self.lock:
            if self.value is not None and (self.retry_at is None or time.monotonic() < self.retry_at):
                return self.value
            self.value = parse(_capability_output(self.exe, self.option))
            self.retry_at = None if valid(self.value) else time.monotonic() + _CAPABILITY_RETRY_SECONDS
            if self.retry_at is not None:
                logging.getLogger(__name__).warning('FFprobe returned no recognized capability table: %s', self.option)
            return self.value


@lru_cache(maxsize=24)
def _capability_query(exe, option):
    return _CapabilityQuery(exe, option)


def _codec_table(exe):
    return _capability_query(exe, '-codecs').read(_parse_codecs)


def descriptor(name):
    exe = shutil.which('ffprobe')
    if not exe or not isinstance(name, str):
        return None
    return _codec_table(exe).get(name.lower())


# Small public format contract, shared with the presentation layer. Unknown
# codecs or sample representations are not inferred from filenames/prefixes.
_REPRESENTATION = json.loads((Path(__file__).resolve().parents[2] / 'contracts/audio-representation.json').read_text(encoding='utf-8'))


def known_codec_lossless(codec):
    if not isinstance(codec, str):
        return None
    name = codec.upper()
    if name in _REPRESENTATION['integerCodecs'] or name in _REPRESENTATION['floatCodecs']:
        return True
    if name in _REPRESENTATION['lossyCodecs']:
        return False
    return None


def source_lossless(codec):
    """Transcode policy only: consult FFmpeg for codecs outside the small contract."""
    known = known_codec_lossless(codec)
    if known is not None:
        return known
    d = descriptor(codec)
    return d['lossless'] if d else None


def precision(bits, floating):
    if type(bits) is not int or bits <= 0 or type(floating) is not bool:
        return None
    return _REPRESENTATION['floatPrecision'].get(str(bits)) if floating else bits


def source_precision(source):
    """Effective precision of the indexed source, when its representation is known."""
    name = (source.get('codec') or '').upper()
    bits = source.get('bits')
    if name in _REPRESENTATION['floatCodecs']:
        return precision(bits, True)
    if name in _REPRESENTATION['integerCodecs']:
        return precision(bits, False)
    return None


def sample_format(name):
    """Public mpv/FFmpeg sample identifiers, not a runtime capability query."""
    if not isinstance(name, str):
        return None
    name = name.removesuffix('p')
    name = {'float': 'flt', 'double': 'dbl'}.get(name, name)
    value = _REPRESENTATION['sampleFormats'].get(name)
    if value is None:
        return None
    bits, floating = value
    return {'bits': bits, 'float': floating, 'precision': precision(bits, floating)}


def integer(*values):
    for value in values:
        try:
            n = int(value)
            if n > 0:
                return n
        except (ValueError, TypeError):
            pass
    return 0


def probe_audio(path):
    path = Path(path)
    st = path.stat()
    exe = shutil.which('ffprobe')
    if not exe:
        raise FileNotFoundError('FFprobe 未安装')
    base, sample_name, layout_name = _probe_audio(
        path, (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns), exe)
    return dict(base, sample_fmt=sample_name, channel_layout=layout_name)


@lru_cache(maxsize=512)
def _probe_audio(path, stamp, exe):
    result = subprocess.run([exe, '-v', 'error', '-select_streams', 'a:0', '-show_streams', '-show_format', '-of', 'json', str(path)], capture_output=True, timeout=30, check=True)
    raw = json.loads(result.stdout)
    stream, container = raw['streams'][0], raw['format']
    name = stream['codec_name']
    if not isinstance(name, str) or not name:
        raise ValueError('FFprobe returned no audio codec ID')
    bits = integer(stream.get('bits_per_raw_sample'), stream.get('bits_per_sample'))
    duration = float(stream.get('duration') or container.get('duration') or 0)
    size = path.stat().st_size
    base = dict(codec=name.upper(), codec_id=name, profile=stream.get('profile',''),
                bits=bits, rate=integer(stream.get('sample_rate')), channels=integer(stream.get('channels')),
                bitrate=integer(stream.get('bit_rate'), round(size*8/duration) if duration>0 else 0), duration=duration, size=size)
    return base, stream.get('sample_fmt'), stream.get('channel_layout')
