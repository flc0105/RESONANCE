"""Source analysis is independent of playback and does not retain a cache."""
import base64
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys
import shlex
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from backend.extensions.audio_visualizer import service as v

HAS_NUMPY = importlib.util.find_spec('numpy') is not None
HAS_FFMPEG = bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))


def library(path, available=True):
    def track(track_id):
        if track_id != 'song':
            raise KeyError(track_id)
        return {'id': track_id, 'available': available}
    return SimpleNamespace(tracks=SimpleNamespace(track=track), settings=SimpleNamespace(path=lambda t: path))


class VisualizerTests(unittest.TestCase):
    def test_creation_and_invalid_requests_never_analyze(self):
        with patch.object(v.shutil, 'which', side_effect=AssertionError('no discovery at startup')):
            plugin = v.create(library(None))
            for params in ({}, {'trackId': ''}, {'trackId': 1}, {'trackId': 'song', 'path': '/tmp/audio'}):
                with self.assertRaises(ValueError):
                    plugin.read(params)
            plugin.close()

    def test_offline_unknown_and_busy_are_isolated(self):
        plugin = v.create(library(None, False))
        with self.assertRaises(FileNotFoundError): plugin.read({'trackId': 'song'})
        with self.assertRaises(KeyError): plugin.read({'trackId': 'unknown'})
        self.assertTrue(plugin.lock.acquire(blocking=False))
        try:
            with self.assertRaisesRegex(ValueError, '正在处理'): plugin.read({'trackId': 'song'})
        finally: plugin.lock.release()

    @unittest.skipUnless(HAS_NUMPY, 'optional NumPy not installed')
    def test_centered_frames_frequency_and_antiphase(self):
        import numpy as np
        def analyze(hz, amplitude=1):
            samples = amplitude * np.sin(np.arange(v.RATE + 1) * (2*np.pi*hz/v.RATE))
            stereo = np.stack([samples, -samples], axis=1).astype('<f4').tobytes()
            result = v.spectrum((stereo[i:i+7777] for i in range(0,len(stereo),7777)), 2, np, time.monotonic()+5)
            data = np.frombuffer(base64.b64decode(result['frames']), dtype=np.uint8).reshape(-1,32)
            return result, data
        for hz in (65, 1000, 12000):
            result, frames = analyze(hz)
            self.assertEqual(result['frameCount'], 21)
            self.assertAlmostEqual(result['duration'], (v.RATE+1)/v.RATE)
            self.assertEqual(result['frameStart'],0)
            peak = int(frames[10].argmax())
            self.assertLessEqual(result['bandEdges'][peak], hz)
            self.assertGreater(result['bandEdges'][peak+1], hz)
            self.assertGreater(int(frames[10,peak]), 230)
        _, loud = analyze(1000)
        _, quiet = analyze(1000, .01)
        self.assertLess(int(quiet[10].max()), int(loud[10].max())-100)
        silent = v.spectrum([bytes(2*4)], 2, np, time.monotonic()+1)
        self.assertEqual(silent['frameCount'],1)
        self.assertEqual(base64.b64decode(silent['frames']),bytes(32))
        with self.assertRaises(ValueError):v.spectrum([b'123'],2,np,time.monotonic()+1)
        with self.assertRaisesRegex(ValueError,'超时'):v.spectrum([bytes(8)],2,np,time.monotonic()-1)
        with patch.object(v,'MAX_SECONDS',.001):
            with self.assertRaisesRegex(ValueError,'15 分钟'):v.spectrum([bytes(400)],2,np,time.monotonic()+1)

    @unittest.skipUnless(HAS_NUMPY, 'optional NumPy not installed')
    def test_short_window_bands_transient_and_frame_boundaries(self):
        import numpy as np
        self.assertEqual(v.WINDOW, 4096)
        edges = np.geomspace(v.MIN_HZ, v.MAX_HZ, v.BANDS + 1)
        starts = np.searchsorted(np.fft.rfftfreq(v.WINDOW, 1 / v.RATE), edges)
        self.assertTrue(np.all(np.diff(starts) > 0))
        # A 10 ms burst centered on a frame should not smear into the
        # neighboring frames, whose centers are 50 ms away.
        samples = np.zeros(v.RATE, dtype='<f4')
        half = v.RATE // 200
        center = v.RATE // 2
        samples[center-half:center+half] = np.sin(2*np.pi*1000*np.arange(-half,half)/v.RATE)
        result = v.spectrum([samples.tobytes()], 1, np, time.monotonic()+5)
        frames = np.frombuffer(base64.b64decode(result['frames']), dtype=np.uint8).reshape(-1,v.BANDS)
        self.assertEqual(result['frameInterval'], .05)
        self.assertEqual(result['frameStart'], 0)
        self.assertEqual(result['frameCount'], 20)
        self.assertGreater(int(frames[10].max()), 200)
        self.assertEqual(int(frames[9].max()), 0)
        self.assertEqual(int(frames[11].max()), 0)
        for length in (1, v.WINDOW//2, v.HOP-1, v.HOP, v.HOP+1, v.WINDOW, 2*v.HOP+1):
            with self.subTest(samples=length):
                result = v.spectrum([bytes(length*4)], 1, np, time.monotonic()+1)
                count = (length + v.HOP - 1) // v.HOP
                self.assertEqual(result['frameCount'], count)
                self.assertEqual(result['duration'], length/v.RATE)
                self.assertEqual(base64.b64decode(result['frames']), bytes(count*v.BANDS))

    @unittest.skipUnless(HAS_NUMPY and HAS_FFMPEG, 'optional NumPy and FFmpeg/FFprobe required')
    def test_real_flac_formats_source_read_only_and_repeat(self):
        with tempfile.TemporaryDirectory() as tmp:
            for rate,bits in ((44100,16),(96000,24)):
                with self.subTest(rate=rate,bits=bits):
                    path=Path(tmp)/f'{rate}.flac'
                    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'sine=frequency=1000:sample_rate={rate}:duration=1',
                                    '-ac','2','-c:a','flac','-sample_fmt','s16' if bits==16 else 's32','-bits_per_raw_sample',str(bits),str(path)],check=True,timeout=10)
                    stamp=v.fingerprint(path);plugin=v.create(library(path))
                    result=plugin.read({'trackId':'song'})
                    self.assertEqual(result['trackId'],'song');self.assertEqual(result['frameCount'],20)
                    self.assertAlmostEqual(result['duration'],1,places=4)
                    self.assertEqual(len(base64.b64decode(result['frames'])),640)
                    self.assertEqual(plugin.read({'trackId':'song'}),result)
                    self.assertEqual(v.fingerprint(path),stamp)
                    self.assertEqual(list(Path(tmp).glob('*.json')),[])
            bad=Path(tmp)/'broken.flac';bad.write_bytes(b'broken')
            plugin=v.create(library(bad))
            with self.assertRaisesRegex(ValueError,'规格'):plugin.read({'trackId':'song'})
            self.assertTrue(plugin.lock.acquire(blocking=False));plugin.lock.release()
            with patch.object(v,'fingerprint',side_effect=[[1],[2]]),patch.object(v,'audio_facts',return_value=1),patch.object(v,'decoded_chunks',return_value=iterable()):
                with self.assertRaisesRegex(ValueError,'音源已变化'):plugin.read({'trackId':'song'})

    @unittest.skipUnless(HAS_FFMPEG,'FFprobe required')
    def test_limits_and_missing_dependency(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'source.wav';path.write_bytes(b'not decoded')
            plugin=v.create(library(path))
            with patch.object(v.shutil,'which',return_value=None):
                with self.assertRaisesRegex(ValueError,'FFmpeg'):plugin.read({'trackId':'song'})
            with patch.dict(sys.modules, {'numpy': None}):
                with self.assertRaisesRegex(ValueError,'NumPy'):plugin.read({'trackId':'song'})
            for channels,duration in ((9,2),(2,901),(2,float('nan'))):
                import json
                output=json.dumps({'streams':[{'channels':channels,'duration':duration}],'format':{}}).encode()
                with patch.object(v.subprocess,'run',return_value=SimpleNamespace(stdout=output)):
                    with self.assertRaises(ValueError):v.audio_facts('ffprobe',path,time.monotonic()+1)

    @unittest.skipUnless(os.name=='posix','POSIX subprocess pipe test')
    def test_stalled_decoder_is_killed_and_reaped(self):
        with tempfile.TemporaryDirectory() as tmp:
            pidfile=Path(tmp)/'pid'; fake=Path(tmp)/'decoder'
            fake.write_text(f'#!/bin/sh\nprintf "%s" "$$" > {shlex.quote(str(pidfile))}\nexec sleep 30\n')
            fake.chmod(0o700)
            started=time.monotonic();chunks=v.decoded_chunks(str(fake),Path(tmp)/'file',1,started+1)
            with self.assertRaisesRegex(ValueError,'超时'):next(chunks)
            self.assertLess(time.monotonic()-started,3)
            pid=int(pidfile.read_text())
            with self.assertRaises(ProcessLookupError):os.kill(pid,0)


def iterable():
    yield bytes(4800*4)
