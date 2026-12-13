"""Read-only default output diagnostics using the macOS CoreAudio HAL."""
import ctypes as C
import ipaddress
import math
import sys
from functools import lru_cache


def _code(value):
    return int.from_bytes(value.encode('ascii'), 'big')


class _Address(C.Structure):
    _fields_ = [('selector', C.c_uint32), ('scope', C.c_uint32), ('element', C.c_uint32)]


class _Format(C.Structure):
    # AudioStreamBasicDescription, including the reserved field.
    _fields_ = [('rate', C.c_double)] + [(key, C.c_uint32) for key in (
        'format', 'flags', 'bytes_per_packet', 'frames_per_packet',
        'bytes_per_frame', 'channels', 'bits', 'reserved')]


class _Buffer(C.Structure):
    _fields_ = [('channels', C.c_uint32), ('size', C.c_uint32), ('data', C.c_void_p)]


class _BufferList(C.Structure):
    _fields_ = [('count', C.c_uint32), ('buffers', _Buffer * 1)]


def _positive(value):
    return value if value is not None and math.isfinite(value) and value > 0 else None


class _HAL:
    def __init__(self):
        audio = C.CDLL('/System/Library/Frameworks/CoreAudio.framework/CoreAudio')
        self.cf = C.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
        self.get = audio.AudioObjectGetPropertyData
        self.get.argtypes = [C.c_uint32, C.POINTER(_Address), C.c_uint32, C.c_void_p,
                             C.POINTER(C.c_uint32), C.c_void_p]
        self.get.restype = C.c_int32
        self.size = audio.AudioObjectGetPropertyDataSize
        self.size.argtypes = self.get.argtypes[:-1]
        self.size.restype = C.c_int32
        self.cf.CFStringGetCString.argtypes = [C.c_void_p, C.c_void_p, C.c_long, C.c_uint32]
        self.cf.CFStringGetCString.restype = C.c_ubyte
        self.cf.CFRelease.argtypes = [C.c_void_p]
        self.cf.CFRelease.restype = None

    def value(self, obj, selector, kind=C.c_uint32, scope='glob'):
        addr = _Address(_code(selector), _code(scope), 0)
        data = kind()
        size = C.c_uint32(C.sizeof(data))
        if self.get(obj, C.byref(addr), 0, None, C.byref(size), C.byref(data)) or size.value != C.sizeof(data):
            return None
        return data.value if hasattr(data, 'value') else data

    def array(self, obj, selector, scope='glob'):
        addr = _Address(_code(selector), _code(scope), 0)
        size = C.c_uint32()
        if self.size(obj, C.byref(addr), 0, None, C.byref(size)) or not 0 < size.value <= 65536:
            return None
        data = C.create_string_buffer(size.value)
        if self.get(obj, C.byref(addr), 0, None, C.byref(size), data) or size.value > len(data):
            return None
        return data.raw[:size.value]

    def name(self, obj):
        value = self.value(obj, 'lnam', C.c_void_p)
        if not value:
            return None
        try:
            buf = C.create_string_buffer(4096)
            if self.cf.CFStringGetCString(value, buf, len(buf), 0x08000100):
                return buf.value.decode('utf-8', errors='replace')
            return None
        finally:
            self.cf.CFRelease(value)

    def channels(self, obj):
        data = self.array(obj, 'slay', 'outp')
        start = _BufferList.buffers.offset
        if not data or len(data) < start:
            return None
        count = C.c_uint32.from_buffer_copy(data).value
        if count > (len(data) - start) // C.sizeof(_Buffer):
            return None
        return _positive(sum(_Buffer.from_buffer_copy(data, start + i * C.sizeof(_Buffer)).channels
                             for i in range(count)))

    def streams(self, obj):
        data = self.array(obj, 'stm#', 'outp')
        if not data or len(data) % C.sizeof(C.c_uint32):
            return []
        return list((C.c_uint32 * (len(data) // C.sizeof(C.c_uint32))).from_buffer_copy(data))


@lru_cache(maxsize=1)
def _hal():
    return _HAL()


_TRANSPORT = {_code(k): v for k, v in {'bltn':'Built-in', 'blue':'Bluetooth', 'blea':'Bluetooth LE',
    'usb ':'USB', 'hdmi':'HDMI', 'dprt':'DisplayPort', 'airp':'AirPlay', 'virt':'Virtual',
    'grup':'Aggregate', 'thun':'Thunderbolt', '1394':'FireWire', 'pci ':'PCI'}.items()}


def _pcm(fmt):
    if fmt is None or fmt.format != _code('lpcm') or not fmt.bits:
        return None
    return {'bits': fmt.bits, 'type': 'Float' if fmt.flags & 1 else 'Integer',
            'sampleRate': _positive(fmt.rate), 'channels': _positive(fmt.channels)}


def read_default_output(hal):
    # System object 1; default media output, not the alert/sound-effects output.
    device = hal.value(1, 'dOut')
    if not device:
        return None
    name = hal.name(device)
    rate = _positive(hal.value(device, 'nsrt', C.c_double))
    if not name or not rate:
        return None
    streams = hal.streams(device)
    # Multiple output streams may have different formats. Never pick an arbitrary one.
    virtual = _pcm(hal.value(streams[0], 'sfmt', _Format)) if len(streams) == 1 else None
    physical = _pcm(hal.value(streams[0], 'pft ', _Format)) if len(streams) == 1 else None
    result = {'name': name, 'sampleRate': rate, 'channels': hal.channels(device),
              'transport': _TRANSPORT.get(hal.value(device, 'tran')),
              'virtualFormat': virtual, 'physicalFormat': physical,
              'bufferFrames': _positive(hal.value(device, 'fsiz')),
              'deviceLatencyFrames': hal.value(device, 'ltnc', scope='outp'),
              'actualSampleRate': _positive(hal.value(device, 'asrt', C.c_double))}
    # Discard a snapshot if the default output changed while querying properties.
    return result if hal.value(1, 'dOut') == device else None


def local_output():
    if sys.platform != 'darwin':
        return None
    try:
        return read_default_output(_hal())
    except (OSError, AttributeError, ValueError, OverflowError):
        return None


def _loopback(address):
    try:
        ip = ipaddress.ip_address(address or '')
        return (getattr(ip, 'ipv4_mapped', None) or ip).is_loopback
    except ValueError:
        return False


def is_local_request(remote, host, proxied_remote=False):
    # Require both the direct socket peer and the URL host to be local. The Vite
    # proxy overwrites its deny marker from the incoming socket, not forwarded headers.
    hostname = host.lower().split(']')[0][1:] if host.startswith('[') else host.lower().split(':')[0]
    return not proxied_remote and _loopback(remote) and (hostname == 'localhost' or _loopback(hostname))


def create_diagnostics_blueprint():
    from flask import Blueprint, request, jsonify, abort
    bp = Blueprint('audio_diagnostics', __name__)

    @bp.get('/api/audio-output')
    def audio_output():
        if not is_local_request(request.remote_addr, request.host, request.headers.get('X-Resonance-Proxy-Remote') == '1'):
            abort(404)
        return jsonify(output=local_output())

    return bp
