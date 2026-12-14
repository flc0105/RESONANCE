"""macOS device observations, independent of the mpv playback engine."""
import ctypes as C
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path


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
            if self.ca.AudioObjectGetPropertyDataSize(obj, C.byref(address), 0, None, C.byref(size)) or not size.value:
                return []
            value = (kind * (size.value // C.sizeof(kind)))()
        else:
            value = kind()
        if self.ca.AudioObjectGetPropertyData(obj, C.byref(address), 0, None, C.byref(size), C.byref(value)):
            return [] if array else None
        return list(value) if array else value

    def text(self, obj, selector):
        ref = self.read(obj, selector, C.c_void_p)
        if not ref or not ref.value:
            return None
        try:
            buf = C.create_string_buffer(4096)
            return buf.value.decode('utf-8') if self.cf.CFStringGetCString(ref, buf, len(buf), 0x08000100) else None
        finally:
            self.cf.CFRelease(ref)

    def state(self, device, include_rates=False):
        uid = device.removeprefix('coreaudio/')
        obj = next((x for x in self.read(1, 'dev#', C.c_uint32, array=True) if self.text(x, 'uid ') == uid), None)
        if obj is None:
            return None
        def scalar(selector, kind):
            value = self.read(obj, selector, kind)
            return value.value if value is not None else None
        streams = self.read(obj, 'stm#', C.c_uint32, 'outp', True)
        physical = self.read(streams[0], 'pft ', StreamFormat) if len(streams) == 1 else None
        result = {'name': self.text(obj, 'lnam'), 'rate': scalar('nsrt', C.c_double), 'hog_pid': scalar('oink', C.c_int32), 'transport': scalar('tran', C.c_uint32), 'alive': scalar('livn', C.c_uint32), 'physical': None}
        if physical is not None:
            result['physical'] = {'rate': physical.rate, 'bits': physical.bits, 'channels': physical.channels, 'pcm': physical.format == fourcc('lpcm'), 'float': bool(physical.flags & 1)}
        if include_rates:
            result['rates'] = [{'min': r.minimum, 'max': r.maximum} for r in self.read(obj, 'nsr#', RateRange, array=True)]
        return result


class Devices:
    def __init__(self):
        self.core = None

    def state(self, device, include_rates=False):
        if self.core is None:
            self.core = CoreAudio()
        return self.core.state(device, include_rates)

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
