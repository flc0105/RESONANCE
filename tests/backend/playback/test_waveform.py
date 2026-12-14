import hashlib
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.media.waveform import Waveforms, WaveformBusy, extract_levels, POINTS


class FixtureLibrary:
    def __init__(self, root, path):
        self.data, self.file, self.available = root, path, True
        self.tracks = self.settings = self

    def track(self, id):
        if id != 'track': raise KeyError(id)
        return {'available': self.available}

    def path(self, track):
        return self.file


class WaveformCacheTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name); self.file = self.root / 'source.flac'; self.file.write_bytes(b'first')
        self.lib = FixtureLibrary(self.root, self.file); self.service = Waveforms(self.lib.data, self.lib.tracks, self.lib.settings)

    def test_cache_persists_and_source_replacement_invalidates(self):
        with patch('backend.media.waveform.extract_levels', side_effect=[[0, 50, 255], [7, 8]]) as analyze:
            self.assertEqual(self.service.get('track'), [0, 50, 255])
            self.assertEqual(Waveforms(self.lib.data, self.lib.tracks, self.lib.settings).get('track'), [0, 50, 255]); self.assertEqual(analyze.call_count, 1)
            self.file.write_bytes(b'replacement')
            self.assertEqual(self.service.get('track'), [7, 8]); self.assertEqual(analyze.call_count, 2)
            self.assertEqual(len(list(self.service.root.iterdir())), 1)

    def test_legacy_peak_cache_recomputed(self):
        self.service.root.mkdir(parents=True)
        import json
        from backend.media.streaming import fingerprint
        cache = self.service.root / (hashlib.sha256(b'track').hexdigest() + '.json')
        cache.write_text(json.dumps({'source': [str(self.file), fingerprint(self.file)], 'peaks': [255]}))
        with patch('backend.media.waveform.extract_levels', return_value=[10, 100]) as analyze:
            self.assertEqual(self.service.get('track'), [10, 100]); analyze.assert_called_once()
        self.assertEqual(json.loads(cache.read_text())['levels'], [10, 100])
        self.assertNotIn('peaks', json.loads(cache.read_text()))

    def test_cache_corruption_and_busy(self):
        with patch('backend.media.waveform.extract_levels', return_value=[0, 255]) as analyze:
            self.service.get('track'); cache = next(self.service.root.iterdir()); cache.write_text('{bad')
            with self.service.lock:
                with self.assertRaises(WaveformBusy): self.service.get('track')
            self.assertEqual(self.service.get('track'), [0, 255]); self.assertEqual(analyze.call_count, 2)
            with self.service.lock: self.assertEqual(self.service.get('track'), [0, 255])

    def test_unavailable_unknown_and_failed_analysis_do_not_cache(self):
        with self.assertRaises(KeyError): self.service.get('unknown')
        self.lib.available = False
        with self.assertRaises(FileNotFoundError): self.service.get('track')
        self.lib.available = True
        with patch('backend.media.waveform.extract_levels', side_effect=ValueError('failed')):
            with self.assertRaises(ValueError): self.service.get('track')
        self.assertFalse(self.service.root.exists())
        with patch('backend.media.waveform.shutil.which', return_value=None):
            with self.assertRaises(ValueError): self.service.get('track')
        self.assertFalse(self.service.root.exists())

    def test_changed_during_analysis_not_cached(self):
        def analyze(path):
            path.write_bytes(b'changed during analysis'); return [99]
        with patch('backend.media.waveform.extract_levels', side_effect=analyze):
            with self.assertRaises(ValueError): self.service.get('track')
        self.assertFalse(self.service.root.exists())


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg and FFprobe required')
class WaveformAudioTests(unittest.TestCase):
    def test_real_stereo_flac_silence_and_opposite_phase(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'wave.flac'
            # Silence, then opposite-phase stereo at 80% peak; mono mixing would cancel.
            expr = 'if(lt(t\\,1)\\,0\\,0.8*sin(2*PI*440*t))'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', f'aevalsrc={expr}|-{expr}:s=96000:d=2', '-c:a', 'flac', '-sample_fmt', 's32', '-bits_per_raw_sample', '24', str(path)], check=True)
            before = hashlib.sha256(path.read_bytes()).digest()
            levels = extract_levels(path)
            self.assertEqual(len(levels), POINTS)
            self.assertEqual(max(levels[:240]), 0)
            self.assertGreater(min(levels[280:]), 230)
            self.assertEqual(max(levels), 255)
            self.assertEqual(hashlib.sha256(path.read_bytes()).digest(), before)

    def test_silent_and_long_block_pooling(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'silent.flac'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'anullsrc=r=96000:cl=stereo', '-t', '1', '-c:a', 'flac', str(path)], check=True)
            self.assertEqual(set(extract_levels(path)), {0})
            # 370s at 96 kHz exceeds 512*65536 decoded samples; still bounded to 512 points.
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'anullsrc=r=96000:cl=mono', '-t', '370', '-c:a', 'flac', str(path)], check=True)
            self.assertEqual(extract_levels(path), [0]*POINTS)

    def test_rms_preserves_dynamics_despite_identical_transient_peaks(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'dynamics.flac'
            # Equal full-height short impulses in both halves, but different sustained energy.
            expr = r'if(lt(mod(t\,0.002)\,0.00002)\,0.98\,if(lt(t\,1)\,0.08\,0.6)*sin(2*PI*440*t))'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', f'aevalsrc={expr}:s=96000:d=2', '-c:a', 'flac', str(path)], check=True)
            levels = extract_levels(path)
            self.assertLess(max(levels[20:230]), 100)
            self.assertGreater(min(levels[280:490]), 230)
