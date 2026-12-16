import hashlib
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from backend.library.service import Library
from backend.media.streaming import Streaming, PROFILES, probe, plan

@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg and FFprobe required')
class StreamingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        base=Path(self.tmp.name);music=base/'music';music.mkdir();self.file=music/'test.flac'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=duration=3:sample_rate=96000','-ac','2','-c:a','flac','-sample_fmt','s32','-bits_per_raw_sample','24',str(self.file)],check=True)
        self.lib=Library(base/'data',base/'data/config.json');self.lib.settings.set_config({'libraries':[{'name':'Music','path':str(music)}]});self.lib.scanner.scan();self.track=self.lib.tracks.tracks()['items'][0]
        self.service=Streaming(self.lib.data, self.lib.tracks, self.lib.settings);self.addCleanup(self.service.close)
    def wait(self,r):
        deadline=time.monotonic()+30
        while r['state'] in ('queued','running') and time.monotonic()<deadline:
            time.sleep(.05);r=self.service.status(r['key'],lease=True)
        self.assertEqual(r['state'],'ready',r);return r
    def test_disabled_library_rejects_existing_cache_key(self):
        r=self.wait(self.service.prepare(self.track['id'],'aac256'));key=r['key']
        cfg=self.lib.settings.config();cfg['libraries'][0]['enabled']=False;self.lib.settings.set_config(cfg)
        with self.assertRaises(KeyError):self.service.status(key)
        with self.assertRaises(KeyError):self.service.cached(key)
        with self.assertRaises(KeyError):self.service.prepare(self.track['id'],'original')
        cfg['libraries'][0]['enabled']=True;self.lib.settings.set_config(cfg)
        self.assertEqual(self.service.status(key)['state'],'ready')
    def test_all_profiles_and_cache(self):
        sha=hashlib.sha256(self.file.read_bytes()).digest()
        for q in PROFILES:
            with self.subTest(q=q):
                r=self.wait(self.service.prepare(self.track['id'],q));spec=r['stream'];self.assertGreater(spec['size'],0)
                if q in ('original','flac96'):self.assertEqual(r['mode'],'direct');self.assertEqual(spec['size'],self.file.stat().st_size);continue
                self.assertEqual(r['mode'],'transcoded');p,mime=self.service.cached(r['key']);self.assertEqual(p.stat().st_size,spec['size']);self.assertEqual(spec['channels'],2)
                self.assertEqual(probe(p)['rate'],spec['rate']);self.assertEqual(probe(p)['codec'],spec['codec'])
                if q.startswith('aac'):self.assertEqual(spec['profile'],'LC');self.assertLessEqual(spec['rate'],48000);self.assertEqual(mime,'audio/mp4')
                else:self.assertEqual(spec['bits'],24 if q=='flac48' else 16);self.assertEqual(spec['rate'],48000 if q=='flac48' else 44100)
                self.assertTrue(self.service.prepare(self.track['id'],q)['cache_hit'])
        self.assertEqual(hashlib.sha256(self.file.read_bytes()).digest(),sha)
        self.assertEqual(self.service.stats()['files'],5)
    def test_cache_protection_and_persistence(self):
        r=self.wait(self.service.prepare(self.track['id'],'aac256'));key=r['key'];self.assertEqual(self.service.stats(clear=True)['files'],1)
        self.service.close();self.service=Streaming(self.lib.data, self.lib.tracks, self.lib.settings);self.addCleanup(self.service.close)
        self.assertTrue(self.service.prepare(self.track['id'],'aac256')['cache_hit']);self.service.leases.clear();self.assertEqual(self.service.stats(clear=True)['files'],0)
    def test_no_upsampling_and_lossy_flac_passthrough(self):
        spec=dict(codec='FLAC',lossless=True,bits=16,rate=44100,channels=2,bitrate=700000)
        for q in ('flac96','flac48','flac44'):self.assertIsNone(plan(spec,q,self.file)[0])
        spec.update(codec='AAC',lossless=False,profile='LC',bitrate=128000)
        self.assertIsNone(plan(spec,'flac96',Path('test.m4a'))[0]);self.assertIsNone(plan(spec,'aac256',Path('test.m4a'))[0])
    def test_missing_capability_preserves_original_without_flac_exception(self):
        from unittest.mock import patch
        from backend.media.audio_formats import _probe_audio
        _probe_audio.cache_clear()
        self.addCleanup(_probe_audio.cache_clear)
        sha=hashlib.sha256(self.file.read_bytes()).digest()
        with patch('backend.media.audio_formats.codec_capabilities',return_value={}) as query:
            r=self.service.prepare(self.track['id'],'original')
            self.assertIsNone(r['source']['lossless'])
            query.assert_not_called()
            for profile in ('flac96','flac48','flac44'):
                r=self.service.prepare(self.track['id'],profile)
                self.assertEqual(r['mode'],'direct')
                self.assertIsNone(r['source']['lossless'])
                self.assertEqual(r['stream']['rate'],96000)
            r=self.wait(self.service.prepare(self.track['id'],'aac128'))
            self.assertEqual(r['stream']['codec'],'AAC')
            self.assertIsNone(r['stream']['lossless'])
        self.assertEqual(hashlib.sha256(self.file.read_bytes()).digest(),sha)

    def test_original_scan_and_library_projection_do_not_probe_for_diagnostics(self):
        from unittest.mock import patch
        # FLAC's existing Mutagen metadata suffices, even on a new scan.
        with patch('backend.media.audio_formats._probe_audio',side_effect=AssertionError('unexpected file probe')), patch('backend.media.audio_formats._capability_output',side_effect=AssertionError('unexpected table query')):
            self.lib.scanner.scan(force=True)
            item=self.lib.tracks.track(self.track['id'])
            self.assertEqual(item['codec'],'FLAC')
            r=self.service.prepare(item['id'],'original')
            self.assertEqual((r['mode'],r['stream']['basis'],r['stream']['rate']),('direct','library-index',96000))

    def test_prefetch_dedup(self):
        a=self.service.prepare(self.track['id'],'aac128',False);b=self.service.prepare(self.track['id'],'aac128');self.assertEqual(a['key'],b['key']);self.wait(b);self.assertEqual(self.service.stats()['files'],1)
    def test_original_without_ffmpeg(self):
        from unittest.mock import patch
        with patch('backend.media.streaming.shutil.which',return_value=None):
            self.assertEqual(self.service.prepare(self.track['id'],'original')['mode'],'direct')
            with self.assertRaises(ValueError):self.service.prepare(self.track['id'],'aac256')
    def test_settings_defaults(self):
        cfg=self.lib.settings.config();self.assertEqual(cfg['streaming']['default_quality'],'original');cfg['streaming']['default_quality']='aac256';self.lib.settings.set_config(cfg);self.assertEqual(self.lib.settings.config()['streaming']['default_quality'],'aac256')
        cfg['streaming']['max_cache_mib']=1
        with self.assertRaises(ValueError):self.lib.settings.set_config(cfg)
    def test_high_rate_cap_and_source_replacement(self):
        # Above 96 kHz actually invokes a conversion, not just a renamed profile.
        subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','sine=duration=2:sample_rate=192000','-c:a','flac','-sample_fmt','s32','-bits_per_raw_sample','24',str(self.file)],check=True)
        r=self.wait(self.service.prepare(self.track['id'],'flac96'));self.assertEqual(r['mode'],'transcoded');self.assertEqual(r['stream']['rate'],96000)
        a=self.wait(self.service.prepare(self.track['id'],'aac256'))
        subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','sine=frequency=700:duration=2:sample_rate=96000','-c:a','flac','-sample_fmt','s32','-bits_per_raw_sample','24',str(self.file)],check=True)
        b=self.wait(self.service.prepare(self.track['id'],'aac256'));self.assertNotEqual(a['key'],b['key'])
