import ctypes as C
import json
import shutil
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from pathlib import Path
from unittest.mock import patch

from backend.media.audio_formats import (descriptor, source_lossless, sample_format, precision,
                                          probe_audio, _parse_codecs, _codec_table, _capability_query, _probe_audio, _CAPABILITY_RETRY_SECONDS)
from backend.playback.devices import CoreAudio, StreamFormat, RangedFormat, fourcc, pcm_format
from backend.playback.audio_path import negotiate, matches_target
from backend.media.streaming import plan


def fmt(rate, bits, channels, floating=False):
    value = StreamFormat(rate, fourcc('lpcm'), 9 if floating else 12,
                         bits//8*channels, 1, bits//8*channels, channels, bits, 0)
    return dict(pcm_format(value), min_rate=rate, max_rate=rate)


class AudioFormats(unittest.TestCase):
    def test_descriptor_and_pcm(self):
        self.assertTrue(descriptor('FLAC')['lossless'])
        self.assertFalse(descriptor('AAC')['lossless'])
        self.assertTrue(descriptor('PCM_S24LE')['lossless'])
        self.assertFalse(descriptor('PCM_MULAW')['lossless'])
        self.assertIsNone(descriptor('PCM_NOT_REAL'))
        self.assertIsNone(source_lossless('WAVPACK'))
        self.assertIsNone(source_lossless('DTS'))
        self.assertEqual(sample_format('s16p'),{'bits':16,'float':False,'precision':16})
        self.assertEqual(sample_format('float'),sample_format('fltp'))
        self.assertEqual(sample_format('double')['precision'],53)
        self.assertEqual(sample_format('s64')['bits'],64)
        self.assertIsNone(sample_format('made-up'))
        self.assertEqual(precision(32,True),24)
        self.assertEqual(precision(64,True),53)
        self.assertIsNone(precision(24,True))
        self.assertEqual(C.sizeof(StreamFormat),40)
        self.assertEqual(C.sizeof(RangedFormat),56)

    def test_capability_parser_rejects_invalid_rows_and_unknown_types(self):
        header = ' ..A... = Audio codec\n ....L. = Lossy compression\n .....S = Lossless compression\n'
        rows = ' DEAI.S alpha Example\n DEA.L. beta Example\n DEAILS gamma Example\n DEA... delta Example\n'
        facts = _parse_codecs(header + rows)
        self.assertEqual([facts[n]['lossless'] for n in ('alpha','beta','gamma','delta')], [True,False,None,None])
        self.assertEqual(_parse_codecs(rows), {})
        self.assertEqual(_parse_codecs(header + rows + rows), {})
        self.assertIsNone(sample_format('future'))

    def test_missing_codec_capability_never_special_cases_flac(self):
        with patch('backend.media.audio_formats._codec_table', return_value={}):
            self.assertIsNone(source_lossless('flac'))
            self.assertIsNone(source_lossless('wavpack'))
            spec={'codec':'FLAC','codec_id':'flac','lossless':None,'bits':24,'rate':96000,'channels':2,'bitrate':1000000}
            for profile in ('flac96','flac48','flac44'):
                self.assertIsNone(plan(spec,profile,Path('a.flac'))[0])
            self.assertIsNotNone(plan(spec,'aac128',Path('a.flac'))[0])
        with patch('backend.media.audio_formats.shutil.which', return_value=None):
            self.assertIsNone(source_lossless('FLAC'))
            self.assertIsNone(source_lossless('aac'))
        with patch('backend.media.audio_formats.codec_capabilities',return_value={'flac':{'lossless':False},'future':{'lossless':True}}):
            self.assertIs(source_lossless('FLAC'),False)
            self.assertIs(source_lossless('FUTURE'),True)

    @unittest.skipUnless(shutil.which('ffprobe'), 'FFprobe required')
    def test_capabilities_queried_once_per_executable(self):
        _capability_query.cache_clear()
        self.addCleanup(_capability_query.cache_clear)
        with patch('backend.media.audio_formats.subprocess.run', wraps=subprocess.run) as run:
            for _ in range(10):
                self.assertTrue(descriptor('flac')['lossless'])
                self.assertEqual(sample_format('float')['precision'], 24)
            self.assertEqual([c.args[0][-1] for c in run.call_args_list], ['-codecs'])

    def test_codec_capability_retry_after_failure_and_cooldown(self):
        _capability_query.cache_clear()
        self.addCleanup(_capability_query.cache_clear)
        rows=' ..A...\n ....L.\n .....S\n DEAI.S alac Example\n'
        calls=[]
        def query(exe,option):
            calls.append((exe,option))
            return rows if calls.count((exe,option))>1 else ''
        with patch('backend.media.audio_formats._capability_output',side_effect=query), patch('backend.media.audio_formats.time.monotonic',return_value=100) as clock:
            for _ in range(10):self.assertEqual(_codec_table('test-ffprobe'),{})
            self.assertEqual(len(calls),1)
            clock.return_value += _CAPABILITY_RETRY_SECONDS
            value=_codec_table('test-ffprobe')
            self.assertIs(value['alac']['lossless'],True)
            clock.return_value += 100
            self.assertEqual(_codec_table('test-ffprobe'),value)
            self.assertEqual(len(calls),2)
            self.assertEqual(_codec_table('other-ffprobe'),{})
            self.assertEqual(len(calls),3)

    def test_cold_diagnostic_query_does_not_block_transcode_or_overwrite_success(self):
        _capability_query.cache_clear()
        self.addCleanup(_capability_query.cache_clear)
        started, release = Event(), Event()
        header = ' ..A... = Audio codec\n ....L. = Lossy compression\n .....S = Lossless compression\n'
        table = header + ' DEA..S flac FLAC\n'
        def query(exe, option):
            if not started.is_set():
                started.set()
                release.wait(5)
                return ''
            return table
        with patch('backend.media.audio_formats._capability_output',side_effect=query):
            with ThreadPoolExecutor(max_workers=2) as pool:
                first=pool.submit(_codec_table,'concurrent-ffprobe')
                try:
                    self.assertTrue(started.wait(2))
                    second=pool.submit(_codec_table,'concurrent-ffprobe')
                    good=second.result(timeout=2)
                    self.assertIs(good['flac']['lossless'],True)
                finally:
                    release.set()
                self.assertEqual(first.result(timeout=2),good)
                self.assertEqual(_codec_table('concurrent-ffprobe'),good)

    def test_raw_probe_retries_without_querying_capabilities(self):
        _probe_audio.cache_clear();self.addCleanup(_probe_audio.cache_clear)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'a.m4a';path.write_bytes(b'fixture')
            raw={'streams':[{'codec_name':'alac','sample_fmt':'s32','bits_per_raw_sample':'24',
                              'channel_layout':'stereo','channels':2,'sample_rate':'44100'}], 'format':{'duration':'1'}}
            failure=subprocess.CalledProcessError(1,['ffprobe'])
            bad=subprocess.CompletedProcess([],0,stdout=b'{"streams":[],"format":{}}')
            good=subprocess.CompletedProcess([],0,stdout=json.dumps(raw).encode())
            with patch('backend.media.audio_formats.shutil.which',return_value='/test/ffprobe'), patch('backend.media.audio_formats.subprocess.run',side_effect=[failure,bad,good]) as run, patch('backend.media.audio_formats._capability_output',side_effect=AssertionError('diagnostic capability queried')) as caps:
                with self.assertRaises(subprocess.CalledProcessError):probe_audio(path)
                with self.assertRaises(IndexError):probe_audio(path)
                first=probe_audio(path)
                self.assertEqual((first['codec'],first['bits'],first['sample_fmt'],first['channel_layout']),('ALAC',24,'s32','stereo'))
                self.assertEqual(probe_audio(path),first)
                self.assertEqual(run.call_count,3);caps.assert_not_called()

    def test_optional_hal_observations_do_not_invalidate_alive_or_hog(self):
        core=object.__new__(CoreAudio)
        def read(obj, selector, kind, *args, **kwargs):
            if selector=='dev#':return [91]
            if selector=='livn':return kind(1)
            if selector=='oink':return kind(123)
            if selector=='stm#':return [92]
            raise OSError('optional HAL property unavailable')
        core.read=read
        def text(obj,selector):
            if selector=='uid ':return 'test-device'
            raise OSError('optional name unavailable')
        core.text=text
        base=core.state('coreaudio/test-device')
        self.assertNotIn('preferred_layout',base);self.assertNotIn('physical',base);self.assertNotIn('transport',base)
        state=core.state('coreaudio/test-device',include_formats=True,diagnostics=True)
        self.assertEqual((state['alive'],state['hog_pid']),(1,123))
        self.assertIsNone(state['physical']);self.assertIsNone(state['virtual']);self.assertNotIn('preferred_layout',state);self.assertEqual(state['formats'],[])

    def test_measured_xm4_candidates_without_device_identity(self):
        candidates=[fmt(16000,16,1),fmt(44100,32,2,True)]
        for rate,bits in ((44100,16),(44100,24),(96000,24)):
            for order in (candidates, list(reversed(candidates))):
                target=negotiate({'rate':rate,'bits':bits,'precision':bits,'channels':2},order)
                self.assertEqual(target['rate'],44100)
                self.assertEqual(target['channels'],2)
                self.assertIn('--audio-format=float',target['options'])
                self.assertIs(matches_target(target,{'audio-out-params':{'samplerate':44100,'channel-count':2,'format':'float'}}, {'physical':candidates[1],'virtual':candidates[1]}),True)
                self.assertFalse(matches_target(target,{'audio-out-params':{'samplerate':16000,'channel-count':1}}, {'physical':candidates[0]}))
        # Single stereo format / ordinary homogeneous DAC does not get forced options.
        self.assertIsNone(negotiate({'rate':44100,'bits':16,'channels':2},[fmt(44100,24,2),fmt(96000,32,2)]))
        self.assertIsNone(negotiate({'rate':44100,'bits':16,'channels':2},[]))
        self.assertIsNone(negotiate({'rate':44100,'bits':16,'channels':2},[fmt(16000,16,1)]))

    def test_target_verification_is_tristate_and_known_loss_wins(self):
        target={'rate':44100,'channels':2,'precision':24}
        out={'samplerate':44100,'channel-count':2,'format':'float'}
        stereo=fmt(44100,32,2,True)
        hw={'physical':stereo,'virtual':stereo}
        def result(output=out,hardware=hw):
            return matches_target(target,{'audio-out-params':output},hardware)
        self.assertIs(result(),True)
        self.assertIs(result(dict(out,format='unrecognized')),None)
        self.assertIs(result(dict(out,format=None)),None)
        self.assertIs(result(dict(out,format='s16')),False)
        self.assertIs(result(dict(out,samplerate=None)),None)
        self.assertIs(result(dict(out,format='unrecognized',samplerate=16000)),False)
        self.assertIs(result(dict(out,format='unrecognized'),dict(hw,physical=fmt(16000,16,1))),False)
        self.assertIs(result(hardware=dict(hw,virtual=None)),None)
        self.assertIs(result(hardware=dict(hw,physical=None)),None)
        self.assertIs(result(hardware=dict(hw,physical=dict(stereo,precision=None))),None)
        self.assertIs(result(hardware=dict(hw,virtual=dict(stereo,pcm=False))),False)
        self.assertIs(result(hardware=dict(hw,virtual=dict(stereo,precision=16))),False)
        with patch('backend.media.audio_formats._capability_output',side_effect=AssertionError('no CLI for target acceptance')):
            self.assertIs(result(),True)
            self.assertIs(result(hardware=dict(hw,virtual=fmt(16000,16,1))),False)
        self.assertIs(matches_target(None,{},{}),True)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg tools required')
    def test_actual_files_and_wrong_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def create(filename, codec, extra=()):
                path=root/filename
                subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','anullsrc=r=44100:cl=stereo','-t','0.1','-c:a',codec,*extra,str(path)],check=True)
                return path
            flac=create('a.flac','flac',('-sample_fmt','s32','-bits_per_raw_sample','24'))
            wrong=root/'misleading.mp3';wrong.write_bytes(flac.read_bytes())
            a=probe_audio(wrong)
            self.assertEqual((a['codec'],a['bits'],a['sample_fmt'],a['channel_layout']),('FLAC',24,'s32','stereo'))
            wav=create('a.wav','pcm_s24le');b=probe_audio(wav)
            self.assertEqual((b['codec_id'],b['bits'],b['sample_fmt']),('pcm_s24le',24,'s32'))
            floatwav=create('float.wav','pcm_f32le');c=probe_audio(floatwav)
            self.assertEqual((c['bits'],c['sample_fmt']),(32,'flt'))
            aac=create('a.m4a','aac');d=probe_audio(aac)
            self.assertEqual((d['codec'],source_lossless(d['codec_id'])),('AAC',False))
            self.assertIsNone(plan(d,'flac96',aac)[0])
            self.assertIsNone(plan(dict(d,lossless=None),'flac96',aac)[0])
            wv=create('a.wv','wavpack')
            self.assertIsNone(source_lossless(probe_audio(wv)['codec_id']))
            self.assertIsNone(plan(probe_audio(wv),'flac96',wv)[0])


if __name__ == '__main__':
    unittest.main()
