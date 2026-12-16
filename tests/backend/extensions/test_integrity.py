from types import SimpleNamespace
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from mutagen.flac import FLAC
from backend.extensions.audio_integrity import service
from backend.extensions.scan import Scan
from backend.extensions.scan import Scan, IDLE_TIMEOUT
from backend.library.sources import MORA_MARKER as MARKER
from backend.library.service import Library


@unittest.skipUnless(shutil.which('flac') and shutil.which('ffmpeg'), 'flac and ffmpeg required')
class IntegrityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.music = self.base/'music'; self.music.mkdir()
        self.good = self.music/'good.flac'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=duration=0.15:sample_rate=96000',
                        '-c:a','flac','-sample_fmt','s32','-bits_per_raw_sample','24',str(self.good)],check=True)
        self.flac = shutil.which('flac')

    def rows(self, paths):
        return [dict(id=str(i), library_id='root', title=p.name, rel=str(p.relative_to(self.music)),
                     source='fixture', codec='FLAC' if p.suffix=='.flac' else 'MP3') for i,p in enumerate(paths)]

    def fixture(self, paths):
        base = self.music
        rows = self.rows(paths)
        class FakeLibrary:
            def __init__(self): self.settings = self; self.tracks = SimpleNamespace(tracks=self.tracks)
            def path(self,t): return base/t['rel']
            def get_library(self,id): return {'path':str(base)}
            def tracks(self,limit,offset,**scope): return {'items':rows[offset:offset+limit], 'total':len(rows)}
        return FakeLibrary(), rows

    def wait(self, scan):
        deadline = time.monotonic()+15
        while time.monotonic()<deadline:
            report = scan.report(problems=False)
            if report['state']!='running': return report
            time.sleep(.02)
        self.fail('scan did not finish')

    def test_mixed_batch_actual_flac_and_pcm_results(self):
        data=self.good.read_bytes()
        first=self.music/'one'; first.mkdir(); second=self.music/'two'; second.mkdir()
        bad=first/'相同: 曲目.flac'; bad.write_bytes(data[:26]+bytes([data[26]^255])+data[27:])
        no_md5=second/bad.name; no_md5.write_bytes(data[:26]+bytes(16)+data[42:])
        truncated=self.music/'truncated.flac'; truncated.write_bytes(data[:-25])
        header=self.music/'header.flac'; header.write_bytes(data[:10])
        missing=self.music/'missing.flac'
        non_flac=self.music/'other.mp3'; non_flac.write_bytes(b'not inspected')
        paths=[self.good,bad,no_md5,truncated,header,missing,non_flac]
        original={p:p.read_bytes() for p in paths if p.exists()}
        lib,rows=self.fixture(paths)
        with patch.object(service.subprocess,'Popen',wraps=subprocess.Popen) as popen:
            results=service.scan_batch(lib,rows,self.flac,lambda:False)
        self.assertEqual(popen.call_count,1)
        self.assertEqual([r['status'] for r in results],['passed','failed','warning','failed','failed','warning','skipped'])
        self.assertEqual(results[1]['pcm'],'failed'); self.assertEqual(results[2]['pcm'],'no_md5')
        self.assertEqual(results[3]['pcm'],'unknown'); self.assertEqual(results[4]['header'],'failed')
        self.assertEqual(results[5]['header'],'unknown'); self.assertEqual(results[6]['flac'],'skipped')
        self.assertEqual({p:p.read_bytes() for p in original},original)

    def test_progress_published_before_batch_returns(self):
        lib,rows=self.fixture([self.good,self.good,self.good])
        scan=Scan({})
        original=service.native_test
        with patch.object(service,'native_test',wraps=original) as native:
            def publish(row):
                scan.add(row)
                self.assertEqual(scan.report(problems=False)['processed'],len(scan.rows))
                self.assertEqual(native.call_count,1)
            results=service.scan_batch(lib,rows,self.flac,lambda:False,publish)
        self.assertEqual(len(results),3)
        self.assertEqual(scan.report()['counts']['passed'],3)

    def test_cancel_after_first_streamed_result_preserves_progress(self):
        lib,rows=self.fixture([self.good,self.good])
        scan=Scan({}); scan.total=2
        real_popen=subprocess.Popen
        children=[]
        def launch(*args,**kwargs):
            # A controlled CLI stream keeps the batch alive after the first file.
            child=real_popen([sys.executable,'-u','-c',
                "import sys,time; print('0000.flac: ok',file=sys.stderr,flush=True); time.sleep(20)"],**kwargs)
            children.append(child)
            return child
        def publish(row):
            self.assertIsNone(children[0].poll())
            scan.add(row); scan.stop.set()
        with patch.object(service.subprocess,'Popen',side_effect=launch):
            service.scan_batch(lib,rows,self.flac,scan.cancelled,publish)
        self.assertEqual(len(children),1)
        self.assertIsNotNone(children[0].poll())
        self.assertEqual(scan.report()['processed'],1)
        self.assertEqual(scan.report()['counts']['passed'],1)

    def test_dispatch_disable_reaps_active_child_even_after_stderr_eof(self):
        from backend.extensions.state import ExtensionState
        lib,_=self.fixture([self.good,self.good])
        state=ExtensionState(self.base/'extensions.json', {'integrity':service.IntegrityScanner}, lib)
        real_popen=subprocess.Popen; children=[]; launched=threading.Event()
        def launch(*args,**kwargs):
            child=real_popen([sys.executable,'-u','-c',
                "import os,sys,time; print('0000.flac: ok',file=sys.stderr,flush=True); os.close(2); time.sleep(20)"],**kwargs)
            children.append(child); launched.set(); return child
        with patch.object(service.subprocess,'Popen',side_effect=launch):
            start=state.dispatch('integrity','scan.start',{'library_id':'root','path':''})
            scanner=state.services['integrity']; scan=scanner.current; worker=scanner.worker
            try:
                self.assertTrue(launched.wait(3))
                deadline=time.monotonic()+3
                while scan.report()['processed']<1 and time.monotonic()<deadline: time.sleep(.01)
                report=state.dispatch('integrity','scan.report',{'scanId':start['id'],'filter':'all','q':'good'})
                self.assertEqual((report['processed'],report['total'],report['result_total']),(1,2,1))
                self.assertEqual(report['state'],'running'); self.assertIsNone(children[0].poll())
                before=time.monotonic();state.set_enabled('integrity',False)
                self.assertLess(time.monotonic()-before,3)
                self.assertIsNotNone(children[0].poll());self.assertFalse(worker.is_alive())
                self.assertEqual(scan.report()['state'],'cancelled');self.assertEqual(scan.report()['processed'],1)
                self.assertNotIn('integrity',state.services)
                state.set_enabled('integrity',True)
                with self.assertRaises(KeyError): state.dispatch('integrity','scan.report',{'scanId':start['id']})
            finally:
                state.set_enabled('integrity',False)

    def test_streaming_progress_and_successful_exit_fallback(self):
        events=[]
        parser=service.NativeResults(['0000.flac','0001.flac','0002.flac'],lambda i,result:events.append((i,result)))
        parser.feed(b'0000.flac: testing, 44% complete\r0000.flac: 100% complete\x08 ok\n')
        self.assertEqual(events,[(0,('passed','passed',''))])
        parser.feed(b'0001.flac: testing, 100% complete\r')
        parser.feed(b'0002.flac: o');parser.feed(b'k\n')
        self.assertEqual(len(events),2)
        self.assertEqual(parser.finish(0),[('passed','passed','')]*3)
        self.assertEqual(len(events),3)
        parser=service.NativeResults(['0000.flac','0001.flac'],None)
        parser.feed(b'0000.flac: ERROR: MD5 signature mismatch\n0001.flac: 100% complete\r')
        results=parser.finish(1)
        self.assertEqual(results[0][:2],('failed','failed'))
        self.assertEqual(results[1][:2],('unknown','unknown'))
        self.assertIn('exit 1',results[1][2])

    def test_terminal_progress_is_not_a_diagnostic(self):
        events = []
        parser = service.NativeResults(['0000.flac', '0001.flac'], lambda i, result: events.append((i, result)))
        warning = 'WARNING, cannot check MD5 signature since it was unset in the STREAMINFO'
        parser.feed(b'0000.flac: testing, 0% complete' + b'\x08'*20 + warning.encode() + b'\n')
        parser.feed(b'\x1b[2Ktesting, 100% complete\x08 ok\n0001.flac: testing, 0% complete\r')
        parser.feed(b'0001.flac: ERROR: corrupt frame\n')
        results = parser.finish(1)
        self.assertEqual(results[0], ('passed', 'no_md5', warning))
        self.assertEqual(results[1], ('failed', 'unknown', 'ERROR: corrupt frame'))
        self.assertEqual(events, list(enumerate(results)))
        self.assertNotIn('testing', parser.lines[0])

    def test_large_scan_batches_and_report_pagination(self):
        paths=[]
        for i in range(130):
            path=self.music/f'{i:03d}.flac'; shutil.copyfile(self.good,path); paths.append(path)
        lib,_=self.fixture(paths); scanner=service.IntegrityScanner(lib)
        with patch.object(service.subprocess,'Popen',wraps=subprocess.Popen) as popen:
            scan=scanner.start({'library_id':'root','path':''}); report=self.wait(scan)
        self.assertEqual(popen.call_count,3)
        self.assertEqual(report['state'],'complete'); self.assertEqual(report['total'],130)
        self.assertEqual(report['processed'],130); self.assertEqual(report['counts']['passed'],130)
        self.assertEqual(len(report['items']),50); self.assertEqual(scan.report(100,False)['result_total'],130)
        self.assertEqual(len(scan.report(100,False)['items']),30); self.assertEqual(scan.report()['items'],[])
        self.assertEqual(scanner.get(scan.id),scan)

    def test_real_library_recursive_folder_and_album_scope(self):
        first=self.music/'folder'; first.mkdir(); child=first/'disc2'; child.mkdir()
        paths=[first/'a.flac',child/'b.flac',self.music/'c.flac']
        for i,path in enumerate(paths):
            shutil.copyfile(self.good,path); tags=FLAC(path); tags['title']=str(i); tags['artist']='Artist'
            tags['album']='Album A' if i<2 else 'Album B'; tags.save()
        self.good.unlink()
        lib=Library(self.base/'data',self.base/'config.json')
        lib.settings.set_config({'libraries':[{'name':'Music','path':str(self.music)}]}); lib.scanner.scan()
        track=next(t for t in lib.tracks.tracks()['items'] if t['title']=='0')
        scanner=service.IntegrityScanner(lib)
        folder=self.wait(scanner.start({'library_id':track['library_id'],'path':'folder'}))
        album=self.wait(scanner.start({'albumId':track['album_id']}))
        for report in (folder,album):
            self.assertEqual(report['total'],2); self.assertEqual(report['counts']['passed'],2)
            self.assertEqual({r['title'] for r in report['items']},{'0','1'})
        self.assertEqual(lib.discovery.stats()['tracks'],3)

    def test_mora_profile_is_separate_and_missing_cli(self):
        a=FLAC(self.good); a[MARKER]='10006001'; a['title']='wrong structure'; a.save()
        lib,rows=self.fixture([self.good]); result=service.scan_batch(lib,rows,self.flac,lambda:False)[0]
        self.assertEqual((result['header'],result['flac'],result['pcm']),('passed','passed','passed'))
        self.assertFalse(any('mora' in line for line in result['detail']))
        a=FLAC(self.good); del a[MARKER]; a.save()
        result=service.scan_batch(lib,rows,None,lambda:False)[0]
        self.assertEqual((result['header'],result['flac'],result['pcm'],result['status']),('passed','unknown','unknown','warning'))

    def test_changed_file_and_cancel(self):
        lib,rows=self.fixture([self.good]); data=self.good.read_bytes()
        def changed(*args):
            self.good.write_bytes(data+b'x'); return [('passed','passed','')]
        with patch.object(service,'native_test',side_effect=changed):
            result=service.scan_batch(lib,rows,self.flac,lambda:False)[0]
        self.assertEqual((result['header'],result['flac'],result['pcm'],result['status']),('unknown','unknown','unknown','warning'))
        stop=threading.Event(); stop.set()
        with patch.object(service,'native_test') as native:
            self.assertEqual(service.scan_batch(lib,rows,self.flac,stop.is_set),[]); native.assert_not_called()
        self.assertIsNone(service.native_test(self.flac,[self.good],stop.is_set))
        scan=Scan({}); scan.last_seen-=IDLE_TIMEOUT+1; self.assertTrue(scan.cancelled())

    def test_single_running_scan_and_empty_scope(self):
        lib,_=self.fixture([]); scanner=service.IntegrityScanner(lib)
        release=threading.Event()
        original=lib.tracks.tracks
        def blocked(**kwargs):
            release.wait(3); return original(**kwargs)
        with patch.object(lib.tracks,'tracks',side_effect=blocked):
            scan=scanner.start({'library_id':'root','path':''})
            with self.assertRaises(ValueError): scanner.start({'albumId':'other'})
            scan.stop.set(); release.set()
            self.assertEqual(self.wait(scan)['state'],'cancelled')
        report=self.wait(scanner.start({'albumId':'empty'}))
        self.assertEqual(report['state'],'complete'); self.assertEqual(report['total'],0)
