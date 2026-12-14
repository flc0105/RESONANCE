"""macOS device observations, independent of the mpv playback engine."""
import ctypes as C
import os
import platform
import re
import shutil
import subprocess
import struct
from pathlib import Path
from backend.media.audio_formats import precision


def executable(configured=''):
    """Resolve a server-local mpv executable; an explicit path never falls back."""
    if platform.system() != 'Darwin' or not isinstance(configured, str):
        return None
    candidate = configured.strip() or shutil.which('mpv')
    if not candidate:
        return None
    try:
        path = Path(candidate).expanduser()
        if not path.is_absolute() or path.name != 'mpv':
            return None
        target = path.resolve(strict=True)
        if target.name == 'mpv' and target.is_file() and os.access(target, os.X_OK):
            # Preserve PATH symlinks (e.g. Homebrew) across package upgrades.
            return str(path)
    except (OSError, RuntimeError, ValueError):
        pass
    return None


def fourcc(value):
    return int.from_bytes(value.encode('ascii'), 'big')


class Address(C.Structure):
    _fields_ = [('selector', C.c_uint32), ('scope', C.c_uint32), ('element', C.c_uint32)]


class RateRange(C.Structure):
    _fields_ = [('minimum', C.c_double), ('maximum', C.c_double)]


class StreamFormat(C.Structure):
    _fields_ = [('rate', C.c_double), ('format', C.c_uint32), ('flags', C.c_uint32), ('bytes_packet', C.c_uint32), ('frames_packet', C.c_uint32), ('bytes_frame', C.c_uint32), ('channels', C.c_uint32), ('bits', C.c_uint32), ('reserved', C.c_uint32)]


class RangedFormat(C.Structure):
    _fields_ = [('format', StreamFormat), ('rates', RateRange)]


def pcm_format(value):
    if value is None:
        return None
    pcm = value.format == fourcc('lpcm')
    floating = bool(value.flags & 1) if pcm else None
    # ASBD valid bits and storage width are distinct (e.g. 24-in-32 PCM).
    divisor = 1 if value.flags & (1 << 5) else value.channels
    container_bits = value.bytes_frame * 8 // divisor if pcm and divisor and value.bytes_frame * 8 % divisor == 0 else None
    return {'rate': value.rate, 'bits': value.bits, 'container_bits': container_bits, 'channels': value.channels,
            'pcm': pcm, 'float': floating, 'precision': precision(value.bits, floating),
            'format_id': value.format, 'flags': value.flags,
            'bytes_frame': value.bytes_frame, 'bytes_packet': value.bytes_packet,
            'frames_packet': value.frames_packet}


class CoreAudio:
    def __init__(self):
        self.ca = C.CDLL('/System/Library/Frameworks/CoreAudio.framework/CoreAudio')
        self.cf = C.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
        self.ca.AudioObjectGetPropertyDataSize.argtypes = [C.c_uint32, C.POINTER(Address), C.c_uint32, C.c_void_p, C.POINTER(C.c_uint32)]
        self.ca.AudioObjectGetPropertyData.argtypes = [C.c_uint32, C.POINTER(Address), C.c_uint32, C.c_void_p, C.POINTER(C.c_uint32), C.c_void_p]
        self.cf.CFStringGetCString.argtypes = [C.c_void_p, C.c_void_p, C.c_long, C.c_uint32]
        self.cf.CFStringGetCString.restype = C.c_bool
        self.cf.CFRelease.argtypes = [C.c_void_p]
        self.cf.CFRelease.restype = None

    def read(self, obj, selector, kind, scope='glob', array=False):
        address = Address(fourcc(selector), fourcc(scope), 0)
        size = C.c_uint32(C.sizeof(kind))
        if array:
            if self.ca.AudioObjectGetPropertyDataSize(obj, C.byref(address), 0, None, C.byref(size)) or not size.value or size.value % C.sizeof(kind) or size.value > 1048576:
                return []
            value = (kind * (size.value // C.sizeof(kind)))()
        else:
            value = kind()
        if self.ca.AudioObjectGetPropertyData(obj, C.byref(address), 0, None, C.byref(size), C.byref(value)):
            return [] if array else None
        return list(value)[:size.value // C.sizeof(kind)] if array else value

    def preferred_layout(self, obj):
        raw = bytes(self.read(obj, 'srnd', C.c_uint8, 'outp', True))
        stereo = self.read(obj, 'dch2', C.c_uint32, 'outp', True)
        result = {'stereo': stereo if len(stereo) == 2 else None, 'layout': None}
        # AudioChannelLayout header followed by AudioChannelDescription entries.
        if len(raw) >= 12:
            tag, bitmap, count = struct.unpack_from('=III', raw)
            if count <= (len(raw)-12)//20:
                descriptions = [struct.unpack_from('=IIfff',raw,12+i*20) for i in range(count)]
                result['layout'] = {'tag':tag,'bitmap':bitmap,'descriptions':[
                    {'label':d[0],'flags':d[1],'coordinates':list(d[2:])} for d in descriptions]}
        return result

    def text(self, obj, selector):
        ref = self.read(obj, selector, C.c_void_p)
        if not ref or not ref.value:
            return None
        try:
            buf = C.create_string_buffer(4096)
            return buf.value.decode('utf-8') if self.cf.CFStringGetCString(ref, buf, len(buf), 0x08000100) else None
        finally:
            self.cf.CFRelease(ref)

    def state(self, device, include_rates=False, include_formats=False, *, include_stream=False, diagnostics=False):
        uid = device.removeprefix('coreaudio/')
        obj = next((x for x in self.read(1, 'dev#', C.c_uint32, array=True) if self.text(x, 'uid ') == uid), None)
        if obj is None:
            return None
        def scalar(selector, kind):
            value = self.read(obj, selector, kind)
            return value.value if value is not None else None
        # Alive and hog ownership are playback facts; all other property
        # reads are best-effort observations. An unavailable ASBD cannot
        # certify a target, but must not masquerade as a known mismatch.
        alive, hog_pid = scalar('livn', C.c_uint32), scalar('oink', C.c_int32)
        def optional(read, default=None):
            try:
                return read()
            except Exception:
                return default
        streams = (optional(lambda: self.read(obj, 'stm#', C.c_uint32, 'outp', True), []) or []) if include_formats or include_stream or diagnostics else []
        def stream_format(selector):
            return optional(lambda: pcm_format(self.read(streams[0], selector, StreamFormat))) if len(streams) == 1 else None
        result = {'name': optional(lambda: self.text(obj, 'lnam')), 'rate': optional(lambda: scalar('nsrt', C.c_double)),
                  'hog_pid': hog_pid, 'alive': alive}
        if include_stream or diagnostics:
            result.update(physical=stream_format('pft '), virtual=stream_format('sfmt'))
        if diagnostics:
            result.update(transport=optional(lambda: scalar('tran', C.c_uint32)),
                          preferred_layout=optional(lambda: self.preferred_layout(obj)))
        if include_formats:
            result['formats'] = optional(lambda: [dict(pcm_format(r.format), min_rate=r.rates.minimum, max_rate=r.rates.maximum)
                                 for r in self.read(streams[0], 'pfta', RangedFormat, array=True)], []) if len(streams) == 1 else []
        if include_rates:
            result['rates'] = optional(lambda: [{'min': r.minimum, 'max': r.maximum} for r in self.read(obj, 'nsr#', RateRange, array=True)], [])
        return result


class Devices:
    def __init__(self):
        self.core = None

    def state(self, device, include_rates=False, include_formats=False, *, include_stream=False, diagnostics=False):
        if self.core is None:
            self.core = CoreAudio()
        return self.core.state(device, include_rates, include_formats, include_stream=include_stream, diagnostics=diagnostics)

    def capabilities(self, mpv_path=''):
        binary = executable(mpv_path)
        result = {'available': False, 'devices': [], 'exclusive': False, 'error': '', 'mpvPath': binary or ''}
        if not binary:
            result['error'] = 'Native 需要 macOS 和可执行的 mpv，请检查 mpv 路径。'
            return result
        try:
            def run(flag):
                output=subprocess.run([binary, '--no-config', '--load-scripts=no', flag], capture_output=True, text=True, timeout=5, check=True)
                return output.stdout+'\n'+output.stderr
            if not re.search(r'^mpv\s', run('--version'), re.M):
                raise ValueError('不是可识别的 mpv 可执行文件')
            drivers = run('--ao=help')
            result['exclusive'] = bool(re.search(r'^\s*coreaudio_exclusive\s', drivers, re.M))
            for uid, label in re.findall(r"^\s*'([^']+)'\s+\((.*)\)\s*$", run('--audio-device=help'), re.M):
                if not uid.startswith('coreaudio/'):
                    continue
                state = self.state(uid, True)
                if state and state['alive']:
                    result['devices'].append({'id': uid, 'label': label, 'rates': state['rates'], 'rate': state['rate']})
            result['available'] = bool(re.search(r'^\s*coreaudio\s', drivers, re.M))
            if not result['available']:result['error']='mpv CoreAudio driver unavailable'
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            result['error'] = f'Native device enumeration failed: {exc}'
        return result
