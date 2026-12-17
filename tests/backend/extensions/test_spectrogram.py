import base64
from io import BytesIO
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image
from backend.extensions.spectrogram import service as s

try:
    import numpy as np
except ImportError:
    np = None


def library(path, **track):
    return SimpleNamespace(tracks=SimpleNamespace(track=lambda _: {'codec':'FLAC','available':1,**track}),
                           settings=SimpleNamespace(path=lambda _: path))


@unittest.skipUnless(np is not None, 'optional NumPy required')
class SpectrogramTests(unittest.TestCase):
    def test_fft_reference_level_fragmentation_and_short_inputs(self):
        n = s.WINDOW*8+3
        x = (.5*np.sin(2*np.pi*137*np.arange(n)/s.WINDOW)).astype('<f4')
        raw = x.tobytes()
        db = s.analyze((raw[i:i+1337] for i in range(0,len(raw),1337)), n, np, time.monotonic()+5)
        self.assertEqual(db.shape, (n//s.WINDOW, s.WINDOW//2+1))
        self.assertAlmostEqual(float(db[2:-2,137].mean()), -18.07, places=2)
        self.assertLess(float(db[2:-2,400].max()), -100)
        for n in (1, 2, s.WINDOW//2-1, s.WINDOW//2, s.WINDOW//2+1, s.WINDOW+1):
            with self.subTest(n=n):
                db = s.analyze([bytes(n*4)], n, np, time.monotonic()+2)
                self.assertTrue(np.all(db==s.MIN_DB))
        for raw,n in ((b'',1),(b'\0'*5,1),(b'\0'*3,1)):
            with self.assertRaisesRegex(ValueError,'采样数'):
                s.analyze([raw],n,np,time.monotonic()+1)
        with self.assertRaisesRegex(ValueError,'超时'):
            s.analyze([bytes(4)],1,np,time.monotonic()-1)
        with self.assertRaisesRegex(ValueError,'无效音频'):
            s.analyze([np.array([float('nan')],dtype='<f4').tobytes()],1,np,time.monotonic()+1)

    def test_full_duration_aggregation_and_palette(self):
        n = s.WINDOW*(s.WIDTH+17)
        x = np.zeros(n,dtype='<f4')
        x[-s.WINDOW*2:] = np.sin(2*np.pi*100*np.arange(s.WINDOW*2)/s.WINDOW)
        db = s.analyze((x[i:i+8192].tobytes() for i in range(0,n,8192)),n,np,time.monotonic()+10)
        self.assertEqual(db.shape,(s.WIDTH,1025))
        self.assertTrue(np.all(db[:10]==s.MIN_DB));self.assertGreater(db[-1,100],-13)
        palette=s.palette(np);self.assertEqual(tuple(palette[0]),(0,0,0));self.assertEqual(tuple(palette[-1]),(255,255,255))
        self.assertEqual(tuple(palette[64]),(79,0,123))
        self.assertEqual(tuple(palette[128]),(211,0,63))

    def test_logarithmic_interval_mean_and_tail(self):
        tone = np.sin(2*np.pi*137*np.arange(s.WINDOW)/s.WINDOW)
        x = np.concatenate((tone, tone*.01)).astype('<f4')
        with patch.object(s,'WIDTH',1):
            db = s.analyze([x.tobytes()],len(x),np,time.monotonic()+2)
        self.assertAlmostEqual(float(db[0,137]), -32.0454, places=3)
        # A non-full final window is included, not silently discarded.
        x = np.concatenate((tone*.01,tone)).astype('<f4')[100:]
        with patch.object(s,'WIDTH',1):
            db = s.analyze([x.tobytes()],len(x),np,time.monotonic()+2)
        self.assertGreater(float(db[0,137]),-34)

    @unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg required')
    def test_real_flac_channel_rate_png_and_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            for rate,bits,high in ((44100,16,17000),(48000,24,18000),(96000,24,35000),(192000,24,70000)):
                with self.subTest(rate=rate):
                    path=Path(tmp)/f'{rate}.flac'
                    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'aevalsrc=0.5*sin(2*PI*1000*t)|0.5*sin(2*PI*{high}*t):s={rate}:d=1', '-c:a','flac','-sample_fmt','s16' if bits==16 else 's32','-bits_per_raw_sample',str(bits),str(path)],check=True,timeout=15)
                    original=hashlib.sha256(path.read_bytes()).digest(); stamp=s.fingerprint(path)
                    plugin=s.create(library(path))
                    for ch,freq in ((0,1000),(1,high)):
                        result=plugin.read({'trackId':'T','channel':ch})
                        self.assertEqual((result['rate'],result['bits'],result['channels'],result['channel'],result['duration']),(rate,bits,2,ch,1))
                        with Image.open(BytesIO(base64.b64decode(result['png']))) as im:
                            self.assertEqual(im.format,'PNG');self.assertEqual(im.size,(s.WIDTH,s.HEIGHT))
                            pixels=np.asarray(im.convert('RGB'))
                            # At the middle of the track, the bright peak must be at the actual source frequency.
                            y=int(np.argmax(pixels[:,600].sum(axis=1)))
                            self.assertLessEqual(abs(y-((s.HEIGHT-1)*(1-freq/(rate/2)))),3)
                    self.assertEqual(s.fingerprint(path),stamp)
                    self.assertEqual(hashlib.sha256(path.read_bytes()).digest(),original)
                    self.assertFalse(list(Path(tmp).glob('*.png')))
                    with self.assertRaisesRegex(ValueError,'无效声道'):
                        plugin.read({'trackId':'T','channel':2})
                    with patch.object(s,'fingerprint',side_effect=[[1],[2]]):
                        with self.assertRaisesRegex(ValueError,'音源已变化'):
                            plugin.read({'trackId':'T','channel':0})
                    with patch.object(s.shutil,'which',return_value=None):
                        with self.assertRaisesRegex(ValueError,'FFmpeg'):
                            plugin.read({'trackId':'T','channel':0})
                    self.assertTrue(plugin.lock.acquire(blocking=False));plugin.lock.release()

    def test_invalid_selection_busy_corrupt_and_limits(self):
        plugin=s.create(library(Path('unused'),codec='AAC'))
        for params in ({},{'trackId':'T','channel':True},{'trackId':'T','channel':-1},{'trackId':'T','channel':0,'path':'/tmp'}):
            with self.assertRaisesRegex(ValueError,'有效的曲目'):
                plugin.read(params)
        with self.assertRaisesRegex(ValueError,'可用的 FLAC'):
            plugin.read({'trackId':'T','channel':0})
        plugin.lock.acquire()
        try:
            with self.assertRaisesRegex(ValueError,'正在处理'):
                plugin.read({'trackId':'T','channel':0})
        finally:plugin.lock.release()
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'bad.flac';p.write_bytes(b'bad')
            with self.assertRaises(ValueError):s.create(library(p)).read({'trackId':'T','channel':0})
            # A STREAMINFO declaring too many samples is rejected before FFmpeg starts.
            with patch.object(s,'read_metadata',return_value=[SimpleNamespace(code=0,length=34)]),patch.object(s,'streaminfo',return_value={'sample_rate':48000,'total_samples':48000*901,'bits_per_sample':24}):
                with self.assertRaisesRegex(ValueError,'15 分钟'):s.source_info(p)

    @unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg required')
    def test_truncated_decode_and_timeout(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'x.flac'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=d=1','-c:a','flac',str(p)],check=True,timeout=10)
            chunks=s.decoded_chunks(shutil.which('ffmpeg'),p,0,time.monotonic()-1)
            with self.assertRaisesRegex(ValueError,'超时'):next(chunks)
            p.write_bytes(p.read_bytes()[:-500])
            with self.assertRaises(ValueError):s.create(library(p)).read({'trackId':'T','channel':0})

    @unittest.skipUnless(shutil.which('ffmpeg'), 'FFmpeg required')
    def test_real_library_dispatch_and_disable_no_persistence(self):
        from backend.library.service import Library
        from backend.extensions.registry import discover_extensions
        from backend.extensions.state import ExtensionState
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);music=root/'music';music.mkdir();path=music/'fixture.flac'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=d=1','-c:a','flac',str(path)],check=True,timeout=10)
            lib=Library(root/'data',root/'config.json')
            lib.settings.set_config({'libraries':[{'name':'Music','path':str(music)}],'lyrics':{}})
            lib.scanner.scan();track=lib.tracks.tracks()['items'][0]
            state=ExtensionState(lib.data/'extensions.json',{'spectrogram':discover_extensions()['spectrogram']},lib)
            self.assertEqual(state.available(),['spectrogram'])
            def dump():
                with lib.database.connect() as c:return list(c.iterdump())
            before=dump();files={p.relative_to(root) for p in root.rglob('*') if p.is_file()};stamp=s.fingerprint(path)
            result=state.dispatch('spectrogram','spectrogram.read',{'trackId':track['id'],'channel':0})
            self.assertEqual(result['name'],path.name);self.assertEqual(result['channels'],1)
            self.assertEqual(dump(),before);self.assertEqual(s.fingerprint(path),stamp)
            self.assertEqual({p.relative_to(root) for p in root.rglob('*') if p.is_file()},files)
            state.set_enabled('spectrogram',False)
            with self.assertRaises(KeyError):state.dispatch('spectrogram','spectrogram.read',{'trackId':track['id'],'channel':0})
