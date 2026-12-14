import ctypes as C
import unittest
from unittest.mock import patch
from backend.media import audio_diagnostics as audio


class FakeHAL:
    device = 10
    rate = 96000
    transport = 'bltn'
    stream_ids = [20]
    changed = False
    def value(self, obj, selector, kind=C.c_uint32, scope='glob'):
        if selector == 'dOut':
            if self.changed:
                self.device += 1
            return self.device
        if selector in ('sfmt', 'pft '):
            fmt = audio._Format()
            fmt.format = audio._code('lpcm')
            fmt.flags = 1 if selector == 'sfmt' else 4
            fmt.bits = 32 if selector == 'sfmt' else 24
            fmt.channels = 2
            fmt.rate = self.rate
            return fmt
        return {'nsrt':self.rate, 'tran':audio._code(self.transport), 'fsiz':512,
                'ltnc':24, 'asrt':self.rate + .02}.get(selector)
    def name(self, obj):
        return 'MacBook Air Speakers' if self.transport == 'bltn' else 'WF-1000XM4'
    def channels(self, obj):
        return 2
    def streams(self, obj):
        return self.stream_ids


class LocalAudioDiagnosticsTests(unittest.TestCase):
    def test_loopback_origin_and_proxy_deny(self):
        for remote, host in [('127.0.0.1','localhost:5174'), ('::1','[::1]:8080'),
                             ('::ffff:127.0.0.1','127.0.0.1:5174')]:
            self.assertTrue(audio.is_local_request(remote,host))
            self.assertFalse(audio.is_local_request(remote,host,True))
        for remote, host in [('192.168.0.8','localhost:5174'), ('127.0.0.1','192.168.0.2:5174'),
                             ('127.0.0.1','evil.example'), (None,'localhost')]:
            self.assertFalse(audio.is_local_request(remote,host))

    def test_current_device_snapshot_changes_without_caching(self):
        hal = FakeHAL()
        first = audio.read_default_output(hal)
        self.assertEqual((first['name'],first['sampleRate'],first['channels'],first['transport']),
                         ('MacBook Air Speakers',96000,2,'Built-in'))
        self.assertEqual(first['virtualFormat']['type'],'Float')
        self.assertEqual(first['physicalFormat']['bits'],24)
        self.assertEqual(first['bufferFrames'],512)
        self.assertEqual(first['deviceLatencyFrames'],24)
        self.assertAlmostEqual(first['actualSampleRate'],96000.02)
        hal.rate=44100; hal.transport='blue'
        second = audio.read_default_output(hal)
        self.assertEqual((second['name'],second['sampleRate'],second['transport']),('WF-1000XM4',44100,'Bluetooth'))

    def test_optional_formats_and_invalid_snapshot(self):
        hal = FakeHAL(); hal.stream_ids=[20,21]
        data=audio.read_default_output(hal)
        self.assertIsNone(data['virtualFormat']); self.assertIsNone(data['physicalFormat'])
        hal.rate=float('nan'); self.assertIsNone(audio.read_default_output(hal))
        hal.rate=96000; hal.changed=True; self.assertIsNone(audio.read_default_output(hal))

    def test_non_macos_never_loads_native_framework(self):
        with patch.object(audio.sys,'platform','linux'), patch.object(audio,'_hal') as hal:
            self.assertIsNone(audio.local_output()); hal.assert_not_called()
        with patch.object(audio.sys,'platform','darwin'), patch.object(audio,'_hal',side_effect=OSError):
            self.assertIsNone(audio.local_output())

    def test_buffer_list_layout_and_bounds(self):
        hal=object.__new__(audio._HAL)
        class Two(C.Structure):
            _fields_=[('count',C.c_uint32),('buffers',audio._Buffer*2)]
        buf=Two(); buf.count=2;buf.buffers[0].channels=2;buf.buffers[1].channels=1
        hal.array=lambda *args:bytes(buf)
        self.assertEqual(hal.channels(10),3)
        buf.count=100;self.assertIsNone(hal.channels(10))
        self.assertEqual(C.sizeof(audio._Format),40)
        self.assertEqual(C.sizeof(audio._Address),12)

    def test_registered_endpoint_denies_remote_before_native_query(self):
        try:
            from flask import Flask
        except ImportError:
            self.skipTest('Flask unavailable')
        from backend.api import audio_diagnostics as diagnostics_api
        app=Flask(__name__);app.register_blueprint(diagnostics_api.create_blueprint())
        with app.test_client() as client, patch.object(diagnostics_api,'local_output',return_value={'name':'Speaker'}) as native:
            for kwargs in ({'base_url':'http://192.168.0.2'}, {'environ_overrides':{'REMOTE_ADDR':'192.168.0.3'}},
                           {'headers':{'X-Resonance-Proxy-Remote':'1','X-Forwarded-For':'127.0.0.1'}}):
                self.assertEqual(client.get('/api/audio-output',**kwargs).status_code,404)
            native.assert_not_called()
            self.assertEqual(client.get('/api/audio-output').get_json(),{'output':{'name':'Speaker'}})
            native.assert_called_once()

if __name__ == '__main__': unittest.main()
