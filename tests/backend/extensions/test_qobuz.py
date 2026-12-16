import base64
import hashlib
import json
import os
import sys
try:
    import requests
except ImportError:
    requests = None
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from threading import Event, Thread
from unittest.mock import patch, Mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image
from mutagen.flac import FLAC, Padding
from backend.library.service import Library
from backend.extensions.state import ExtensionState
from backend.extensions.qobuz_provider.client import Client, Cancelled, ProviderError, bundle_url, parse_app_id, parse_secrets, proxy_url
from backend.extensions.qobuz_provider.product import qobuz_album_id
from backend.extensions.qobuz_downloader.service import QobuzDownloader
from backend.extensions.qobuz_provider.settings import DEFAULTS, settings
from backend.extensions.qobuz_downloader.tagging import TAG_ORDER, inspect_audio
from backend.media.flac.reader import read


def fixture_album():
    return dict(id='album123',title='Album',version='Remaster',artist={'name':'Artist'},release_date_original='2026-01-01',
                media_count=2,tracks_count=2,streamable=True,duration=2,maximum_bit_depth=16,maximum_sampling_rate=44.1,
                genre={'name':'Pop'},label={'name':'Label'},image={'large':'https://static.qobuz.com/a_600.jpg'},
                tracks={'items':[dict(id=100+i,track_number=i,media_number=i,title=f'Track {i}',duration=1,streamable=True,
                                       performer={'name':'Artist'},composer={'name':'作曲家'},performers='Artist, Performer\r\nOther, Composer',
                                       release_date_original='2026-01-01') for i in (1,2)]})


class OptionalDependencyTests(unittest.TestCase):
    def test_fresh_process_without_requests_or_socks(self):
        # Fail every attempted import, even when the packages are installed.
        script = r"""
import importlib.abc, sys, tempfile
from pathlib import Path
# Some environments preload requests through sitecustomize.
for name in list(sys.modules):
    if name.split('.')[0] in ('requests', 'socks'):
        del sys.modules[name]
class BlockNetworkDependencies(importlib.abc.MetaPathFinder):
    def __init__(self): self.attempts = []
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in ('requests', 'socks'):
            self.attempts.append(fullname)
            raise ModuleNotFoundError(fullname, name=fullname)
blocker = BlockNetworkDependencies()
sys.meta_path.insert(0, blocker)
from backend.library.service import Library
from backend.extensions.state import ExtensionState
from backend.extensions.qobuz_downloader.service import QobuzDownloader
from backend.extensions.qobuz_provider.client import ProviderError
from backend.extensions.demo.service import DemoService
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    lib = Library(root/'data', root/'data/config.json')
    state = ExtensionState(lib.data/'extensions.json', {'qobuz': QobuzDownloader, 'demo': DemoService}, lib)
    dispatch = lambda action, params={}: state.dispatch('qobuz', action, params)
    assert 'qobuz' in state.available()
    assert dispatch('task.list') == []
    dispatch('settings.save', {'app_id':'798273057', 'token':'fixture-token', 'app_secret':'fixture-secret'})
    assert dispatch('settings.get')['has_token']
    assert lib.settings.enabled_libraries() == []
    state.set_enabled('qobuz', False)
    state.set_enabled('qobuz', True)
    assert dispatch('settings.get')['has_secret']
    assert not blocker.attempts, blocker.attempts
    for action, params in [('settings.discover', {'field':'app_id'}), ('settings.test', {'album':'album123'}), ('album.preview', {'target':'album123'})]:
        try:
            dispatch(action, params)
        except ProviderError as exc:
            assert 'requests[socks]' in str(exc) and not exc.retry
        else:
            raise AssertionError(action)
    assert blocker.attempts == ['requests'] * 3, blocker.attempts
    assert dispatch('task.list') == []
    assert state.dispatch('demo','library.list',{}) == lib.settings.enabled_libraries()
    state.set_enabled('qobuz',False)
    state.set_enabled('demo',False)
"""
        result = subprocess.run([sys.executable, '-c', script], cwd=Path(__file__).resolve().parents[3], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class DiscoveryTests(unittest.TestCase):
    def test_online_product_reference_is_not_a_standard_source_entry(self):
        from backend.library import sources
        from backend.extensions.qobuz_provider import product
        self.assertFalse(hasattr(sources,'qobuz_album_id'))
        self.assertEqual(product.qobuz_album_id(' album123 '),'album123')
        self.assertEqual(product.qobuz_album_id(' https://open.qobuz.com/album/album123 '),'album123')
        for value,message in ((None,'请输入 Qobuz 专辑 URL 或 ID'),('http://play.qobuz.com/album/a','不是 Qobuz 专辑链接'),('https://play.qobuz.com/album/a.b','无效专辑 ID')):
            with self.assertRaisesRegex(ValueError,message):product.qobuz_album_id(value)
        self.assertEqual(sources.qobuz_tag_id({'comment':['https://play.qobuz.com/album/album123'],'albumid':['album123']}),'album123')
        self.assertEqual(sources.qobuz_tag_id({'comment':['https://play.qobuz.com/album/album123 ']}),'album123')
        self.assertIsNone(sources.qobuz_tag_id({'comment':['https://play.qobuz.com/album/album123'],'albumid':['different']}))
        self.assertIsNone(sources.qobuz_tag_id({'comment':['https://evil.example/album/album123','https://play.qobuz.com/album/a.b']}))

    def test_bundle_and_candidates(self):
        self.assertEqual(qobuz_album_id('https://www.qobuz.com/jp-ja/album/x/album123?foo=1'),'album123')
        self.assertEqual(qobuz_album_id('https://play.qobuz.com/album/album123'),'album123')
        for value in ('https://evil.example/album/a','https://play.qobuz.com/artist/a','../x'):
            with self.assertRaises(ValueError): qobuz_album_id(value)
        self.assertEqual(bundle_url('<script src="/resources/8.3.0-b029/bundle.js"></script>'),'https://play.qobuz.com/resources/8.3.0-b029/bundle.js')
        with self.assertRaises(ValueError): bundle_url('<script src="https://evil.example/resources/bundle.js"></script>')
        encoded=base64.b64encode(b'example-test-secret').decode()+'A'*44
        text='production:{api:{appId:"798273057"}};x.initialSeed("'+encoded[:8]+'",window.utimezone.tokyo);{name:"Asia/Tokyo",info:"'+encoded[8:24]+'",extras:"'+encoded[24:]+'"}'
        self.assertEqual(parse_app_id(text),'798273057')
        self.assertEqual(parse_secrets(text),[{'label':'tokyo','value':'example-test-secret'}])
        with self.assertRaises(ValueError): parse_app_id('production:{api:{appId:"111111111"}};production:{api:{appId:"222222222"}}')


class ProxyTests(unittest.TestCase):
    @unittest.skipUnless(requests is not None, "optional requests dependency required")
    def test_proxy_validation_and_precedence(self):
        for scheme in ('http','https','socks5','socks5h'):
            url=f'{scheme}://127.0.0.1:7891'
            self.assertEqual(proxy_url(url),url)
            self.assertEqual(settings(DEFAULTS,{'proxy':url})['proxy'],url)
        for url in ('127.0.0.1:7891','socks://localhost:7891','http://localhost','http://localhost:99999',
                    'http://u:p@localhost:7891','http://localhost:7891/path','http://localhost:7891?q=1',None):
            with self.assertRaises(ValueError): proxy_url(url)
        with patch.dict(os.environ,{'HTTPS_PROXY':'http://127.0.0.1:8800','NO_PROXY':'qobuz.com'},clear=True):
            with Client({'proxy':'socks5h://127.0.0.1:7891'}) as c:
                self.assertFalse(c.session.trust_env)
                self.assertEqual(c.session.merge_environment_settings('https://www.qobuz.com',{},None,None,None)['proxies']['https'],'socks5h://127.0.0.1:7891')
            with Client() as c:
                self.assertTrue(c.session.trust_env)
                self.assertEqual(c.session.merge_environment_settings('https://play.example.com',{},None,None,None)['proxies']['https'],'http://127.0.0.1:8800')
                self.assertFalse(c.session.merge_environment_settings('https://www.qobuz.com',{},None,None,None)['proxies'])

    @unittest.skipUnless(requests is not None, "optional requests dependency required")
    def test_missing_socks_dependency_is_actionable_and_not_retried(self):
        with Client({'proxy':'socks5h://127.0.0.1:7891'}) as c, patch.object(c.session,'request',side_effect=requests.exceptions.InvalidSchema('Missing dependencies for SOCKS support.')) as request:
            with self.assertRaisesRegex(ProviderError,'PySocks') as error: c.request('GET','https://play.qobuz.com/login')
            self.assertFalse(error.exception.retry);self.assertEqual(request.call_count,1)
        with Client() as c, patch.object(c.session,'request',side_effect=requests.exceptions.InvalidSchema('secret invalid proxy')) as request:
            with self.assertRaisesRegex(ProviderError,'协议或代理格式') as error: c.request('GET','https://play.qobuz.com/login')
            self.assertNotIn('secret',str(error.exception));self.assertEqual(request.call_count,1)

    @unittest.skipUnless(requests is not None, "optional requests dependency required")
    def test_real_http_proxy_connect(self):
        seen=[]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_CONNECT(self):
                seen.append(self.path);self.send_error(502)
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            with Client({'proxy':f'http://127.0.0.1:{server.server_port}','max_retries':0}) as c:
                with self.assertRaisesRegex(ProviderError,'ProxyError'):c.request('GET','https://play.qobuz.com/login')
            self.assertEqual(seen,['play.qobuz.com:443'])
        finally:server.shutdown();server.server_close();thread.join(2)

    def test_settings_proxy_persistence_and_unsaved_discovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);lib=Library(root/'data',root/'data/config.json')
            service=QobuzDownloader(lib)
            try:
                first='http://127.0.0.1:7890';second='socks5h://127.0.0.1:7891'
                service.connection.save_settings({'proxy':first,'app_id':'798273057','token':'token'})
                self.assertEqual(service.connection.get_settings({})['proxy'],first)
                with patch('backend.extensions.qobuz_provider.settings.Client') as factory:
                    client=factory.return_value.__enter__.return_value
                    client.web_bundle.return_value='production:{api:{appId:"798273057"}}'
                    client.catalog.return_value=({'title':'Album'},b'',{'x_language_code':'ja'})
                    service.connection.discover({'field':'app_id','proxy':second});self.assertEqual(factory.call_args.args[0]['proxy'],second)
                    service.connection.test_connection({'proxy':second});self.assertEqual(factory.call_args.args[0]['proxy'],second)
                self.assertEqual(service.connection.get_settings({})['proxy'],first)
            finally:service.close()
            restored=QobuzDownloader(lib)
            try:
                self.assertEqual(restored.connection.get_settings({})['proxy'],first)
                restored.connection.save_settings({'proxy':''});self.assertEqual(restored.connection.get_settings({})['proxy'],'')
            finally:restored.close()


class TransferTests(unittest.TestCase):
    @unittest.skipUnless(requests is not None, "optional requests dependency required")
    def test_local_http_range_and_ignored_range(self):
        body=b'fLaC'+b'abcdef'*40000; seen=[]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_GET(self):
                start=int(self.headers.get('Range','bytes=0-')[6:-1]);seen.append((self.path,start))
                if self.path=='/range' and start:
                    self.send_response(206);self.send_header('Content-Range',f'bytes {start}-{len(body)-1}/{len(body)}');payload=body[start:]
                elif self.path=='/wrong':
                    self.send_response(206);self.send_header('Content-Range',f'bytes 0-{len(body)-1}/{len(body)}');payload=body
                else:
                    self.send_response(200);payload=body
                self.send_header('Content-Type','audio/flac');self.send_header('Content-Length',str(len(payload)));self.end_headers()
                try:self.wfile.write(payload)
                except (BrokenPipeError,ConnectionResetError):pass
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(server.server_close);self.addCleanup(thread.join,2);self.addCleanup(server.shutdown)
        with tempfile.TemporaryDirectory() as tmp, Client(dict(max_retries=0,retry_delay=0)) as client, patch('backend.extensions.qobuz_provider.client.public_https',side_effect=lambda url:url):
            part=Path(tmp)/'x.downloading';url=f'http://127.0.0.1:{server.server_port}'
            for endpoint in ('/range','/ignore'):
                part.write_bytes(body[:1234]);progress=[];client.transfer(url+endpoint,part,lambda *args:progress.append(args))
                self.assertEqual(part.read_bytes(),body);self.assertEqual(progress[-1][:2],(len(body),len(body)))
            part.write_bytes(body[:1234]);before=part.read_bytes()
            with self.assertRaises(ProviderError):client.transfer(url+'/wrong',part,lambda *args:None)
            self.assertEqual(part.read_bytes(),before)
            self.assertEqual(seen,[('/range',1234),('/ignore',1234),('/wrong',1234)])


@unittest.skipUnless(shutil.which('ffmpeg'),'ffmpeg required for FLAC fixture')
class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);base=Path(self.temp.name)
        self.music=base/'music';self.music.mkdir();(self.music/'Japanese').mkdir()
        self.lib=Library(base/'data',base/'data/config.json')
        self.lib.settings.set_config({'libraries':[{'name':'Music','path':str(self.music)}],'lyrics':{}})
        self.root_id=self.lib.settings.enabled_libraries()[0]['id'];self.source=base/'source.flac'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=duration=0.15:sample_rate=44100','-c:a','flac',str(self.source)],check=True)
        f=FLAC(self.source);f.tags.vendor='reference libFLAC 1.3.1 20141125';f['TITLE']='Original';f.save()
        self.original=self.source.read_bytes();self.album=fixture_album();self.raw=json.dumps(self.album,ensure_ascii=False).encode()
        self.service=QobuzDownloader(self.lib);self.addCleanup(self.service.close)
        self.service.connection.save_settings(dict(app_id='798273057',app_secret='test-secret',token='test-token',max_retries=0,retry_delay=0))
        outer=self
        class FakeClient:
            def __init__(self,cfg=None,stop=None,log=None):self.stop=stop;self.cfg=cfg
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def catalog(self,aid):return outer.album,outer.raw,dict(album_id=aid,app_id=self.cfg['app_id'],x_language_code='ja',http_status=200,catalog_sha256=hashlib.sha256(outer.raw).hexdigest())
            def cover(self,data,path):Image.new('RGB',(32,32),'red').save(path,'JPEG')
            def download(self,tid,fmt,path,progress,inspect):
                if self.stop.is_set():raise Cancelled()
                path.write_bytes(outer.original);progress(len(outer.original),len(outer.original),1000);return inspect(path)
        self.FakeClient=FakeClient
        self.mock=patch('backend.extensions.qobuz_downloader.service.Client',FakeClient);self.mock.start();self.addCleanup(self.mock.stop)
        shared_mock=patch('backend.extensions.qobuz_provider.settings.Client',FakeClient);shared_mock.start();self.addCleanup(shared_mock.stop)

    def wait(self,job_id,state):
        for _ in range(300):
            row=self.service.detail({'taskId':job_id})
            if row['state']==state:return row
            if row['state'].endswith('failed') and row['state']!=state:self.fail(row['error'])
            time.sleep(.01)
        self.fail(str(row))

    def start(self,ids=('101','102')):
        preview=self.service.preview({'target':'album123'})
        self.assertEqual(preview['album']['language'],'ja')
        return self.service.start(dict(previewId=preview['previewId'],trackIds=list(ids),formatId=27))['id']

    def plan(self,job,cleanup,folder=None):
        return dict(taskId=job['id'],library_id=self.root_id,rel='Japanese',folder=folder or job['folder'],
                    names={t['id']:t['filename'] for t in job['tracks']},cleanup=cleanup)

    def test_two_phases_real_flac_tags_and_preserve_originals(self):
        jid=self.start();job=self.wait(jid,'awaiting');root=Path(job['workspace'])
        self.assertEqual(job['folder'],'Artist - Album (Remaster) (2026) [Qobuz] [FLAC 16-44]')
        self.assertEqual(list(self.music.rglob('*.flac')),[])
        self.assertEqual((root/'.evidence/album123.json').read_bytes(),self.raw)
        self.assertEqual((root/'.work/downloaded/101.flac').read_bytes(),self.original)
        listed=self.service.list_tasks({'taskId':jid})[0];self.assertEqual(listed['tracks'],job['tracks'])
        self.assertNotIn('tracks',self.service.list_tasks({'taskId':''})[0])
        meta=self.service.track_metadata({'taskId':jid,'trackId':'101'})
        self.assertEqual(meta['vendor'],'reference libFLAC 1.3.1 20141125');self.assertEqual(meta['padding'],8192)
        with self.assertRaises(KeyError):self.service.track_metadata({'taskId':jid,'trackId':'missing'})
        plan=self.plan(job,False);plan['names']['101']='01-Edited Name'
        self.service.publish(plan);done=self.wait(jid,'completed');dest=Path(done['destination'])
        final=dest/'CD1/01-Edited Name.flac';self.assertTrue(final.exists());self.assertTrue((dest/'CD2/02-Track 2.flac').exists())
        self.assertEqual((root/'.work/downloaded/101.flac').read_bytes(),self.original)
        tagged=FLAC(final);self.assertEqual(meta['tags'],[dict(key=k,value=v) for k,v in tagged.tags]);self.assertEqual(tagged['TITLE'],['Track 1']);self.assertEqual(tagged['PERFORMERS'],['Artist, Performer\r\nOther, Composer'])
        self.assertEqual(tagged['COMMENT'],['https://play.qobuz.com/album/album123']);self.assertEqual(tagged.tags.vendor,'reference libFLAC 1.3.1 20141125')
        self.assertEqual([k for k,v in tagged.tags], [k for k in TAG_ORDER if k in tagged]);self.assertEqual([b.length for b in tagged.metadata_blocks if isinstance(b,Padding)],[8192])
        self.assertEqual(len(tagged.pictures),1);self.assertEqual(meta['artwork']['width'],tagged.pictures[0].width);self.assertEqual(final.read_bytes()[read(final).audio_offset:],self.original[read(self.source).audio_offset:])
        self.lib.scanner.scan();self.assertEqual(len(self.lib.tracks.tracks()['items']),2)
        for path in (root/'task.json',root/'.evidence/qd.log',root/'.evidence/album123.meta.json'):
            raw=path.read_text();self.assertNotIn('test-token',raw);self.assertNotIn('test-secret',raw)

    def test_cleanup_only_after_success_conflicts_and_restart(self):
        jid=self.start(('101',));job=self.wait(jid,'awaiting');root=Path(job['workspace']);raw=root/'.work/downloaded/101.flac'
        self.service.close();self.service=QobuzDownloader(self.lib);self.addCleanup(self.service.close)
        self.assertEqual(self.service.detail({'taskId':jid})['state'],'awaiting')
        plan=self.plan(job,True);existing=self.music/'Japanese'/job['folder'];existing.mkdir();(existing/'keep.txt').write_text('keep')
        with self.assertRaises(ValueError):self.service.publish(plan)
        self.assertTrue(raw.exists());self.assertEqual((existing/'keep.txt').read_text(),'keep')
        plan['folder']='New Album';plan['names']['101']='../escape'
        with self.assertRaises(ValueError):self.service.publish(plan)
        plan['names']['101']='01-Track 1'
        with patch('backend.extensions.qobuz_downloader.service.write_tags',side_effect=ValueError('tag failure')):
            self.service.publish(plan);self.wait(jid,'publish_failed')
        self.assertTrue(raw.exists());self.assertFalse((self.music/'Japanese/New Album').exists())
        self.service.publish(plan);self.wait(jid,'completed')
        # Cleanup follows the persisted commit, so wait for worker completion.
        for _ in range(100):
            if not raw.exists():break
            time.sleep(.01)
        self.assertFalse(raw.exists());self.assertTrue((root/'.evidence/album123.json').exists());self.assertTrue((root/'.evidence/cover.jpg').exists());self.assertTrue((root/'.evidence/qd.log').exists())
        self.assertTrue((self.music/'Japanese/New Album/CD1/01-Track 1.flac').exists())

    def test_pause_disable_resume_and_unavailable_selection(self):
        preview=self.service.preview({'target':'album123'})
        entered=Event();outer=self;original=self.FakeClient.download
        def blocking(client,tid,fmt,path,progress,inspect):
            entered.set();client.stop.wait(3);raise Cancelled()
        with patch.object(self.FakeClient,'download',blocking):
            jid=self.start(('101',));self.assertTrue(entered.wait(2));self.service.close()
            self.assertEqual(self.service.detail({'taskId':jid})['state'],'paused')
        self.service=QobuzDownloader(self.lib);self.addCleanup(self.service.close)
        self.service.resume({'taskId':jid});self.wait(jid,'awaiting')
        self.album['tracks']['items'][1]['streamable']=False
        preview=self.service.preview({'target':'album123'})
        with self.assertRaises(ValueError):self.service.start(dict(previewId=preview['previewId'],trackIds=['102'],formatId=6))

    def test_masked_credentials_and_discovery_matching(self):
        public=self.service.connection.get_settings({});self.assertTrue(public['has_secret'] and public['has_token']);self.assertNotIn('app_secret',public);self.assertNotIn('token',public)
        self.assertEqual(self.service.connection.path.stat().st_mode & 0o777,0o600)
        self.service.connection.save_settings({'app_id':'111111111'});self.assertFalse(self.service.connection.get_settings({})['has_secret'])
        with patch.object(self.FakeClient,'web_bundle',create=True,return_value='production:{api:{appId:"798273057"}}'):
            self.assertEqual(self.service.connection.discover({'field':'app_id'}),{'app_id':'798273057'})
            with self.assertRaises(ValueError):self.service.connection.discover({'field':'app_secret','app_id':'111111111'})
        self.assertEqual(self.service.connection.test_connection({'app_id':'798273057','album':'album123'})['language'],'ja')


if __name__=='__main__': unittest.main()
