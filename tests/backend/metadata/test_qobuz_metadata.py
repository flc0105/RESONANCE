import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.library.service import Library
from backend.extensions.state import ExtensionState
from backend.extensions.online_metadata_manager.service import MetadataManager
from metadata.test_support import project_for_tests
from backend.extensions.qobuz_downloader.service import QobuzDownloader
from backend.extensions.qobuz_provider.client import Client, ProviderError, validate_catalog
from backend.extensions.qobuz_provider.catalog_cache import CatalogCache, scope
from backend.extensions.catalog.qobuz import QobuzMetadata
from backend.metadata.album import save_meta

AID='n41jgqoxa3swa'
DESC='ソロ10周年の節目に初のベスト・アルバム。<br /><br />©Copyright CD Journal'
URL='https://play.qobuz.com/album/'+AID
CFG={'app_id':'123456789','token':'test-token','proxy':'http://127.0.0.1:7890'}


def response(desc=DESC, aid=AID, app_id=CFG['app_id']):
    data={'id':aid,'artist':{'name':'TK'},'title':'egomaniac feedback','release_date_original':'2021-10-13',
          'tracks_count':1,'tracks':{'items':[{'id':12,'title':'unravel','track_number':1,'media_number':1,'streamable':True}], 'total':1},
          'streamable':True,'copyright':'(P) 2021 Sony Music Labels Inc.','description':desc,'description_language':'ja'}
    raw=json.dumps(data,ensure_ascii=False).encode('utf-8')
    return data,raw,{'album_id':aid,'app_id':app_id,'http_status':200,'x_language_code':'ja','catalog_sha256':hashlib.sha256(raw).hexdigest(),'retrieved_at_utc':'2026-12-07T00:00:00+00:00'}


class MetadataTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        root=Path(tmp.name);self.lib=Library(root/'data',root/'config.json')
        with self.lib.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(self.lib.data.parent / 'fixture-root')))
        registry,policy_path=project_for_tests(self.lib.data.parent)
        self.state=ExtensionState(self.lib.data/'extensions.json',{'online_metadata_manager':lambda lib:MetadataManager(lib,policy_path=policy_path,registry=registry),'qobuz_downloader':QobuzDownloader},self.lib)
        self.addCleanup(lambda:self.state.set_enabled('qobuz_downloader',False));self.addCleanup(lambda:self.state.set_enabled('online_metadata_manager',False))
        self.call=lambda action,params={}:self.state.dispatch('online_metadata_manager',action,params)
        self.call('provider.settings',{'provider':'qobuz','action':'settings.save','params':CFG})
        profile=self.call('settings.get')['profile']
        profile['album']['release_date']=['qobuz']
        self.call('settings.save',{'profile':profile})
        with self.lib.database.connect() as c:
            for i in range(2):
                self.lib.indexer.index_track(c,dict(id=str(i),library_id='root', rel=str(i)+'.flac',album_id='local',artist='TK',albumartist='TK',album='egomaniac feedback',title=str(i),available=1,date='1990',tags=json.dumps([['ALBUMID',AID],['COMMENT',URL]]),duration=100,search='TK'))
        self.params=dict(albumId='local',provider='qobuz',url=AID,field='description')

    def test_shared_settings_independent_plugin_and_raw_cache(self):
        self.assertEqual(self.state.dispatch('qobuz_downloader','settings.get',{})['app_id'],CFG['app_id'])
        self.state.set_enabled('qobuz_downloader',False)
        self.assertEqual(self.call('metadata.context',{'albumId':'local','field':'description'})['native']['qobuzId'],AID)
        self.assertEqual(self.call('metadata.context',{'albumId':'local','field':'identifiers'})['native']['qobuzId'],AID)
        data,raw,ctx=response()
        with patch('backend.extensions.catalog.qobuz.Client') as factory:
            client=factory.return_value.__enter__.return_value
            client.catalog.return_value=(data,raw,ctx);client.search.return_value=[data,data,{'id':'../bad'}]
            results=self.call('metadata.search',dict(self.params,keyword=' TK egomaniac feedback '))
            self.assertEqual(len(results),1);self.assertEqual(results[0]['url'],URL);client.search.assert_called_once_with('TK egomaniac feedback', artist='TK', title='egomaniac feedback')
            result=self.call('metadata.fetch',self.params)
            self.assertEqual(result['meta'],{'description':DESC.replace('<br /><br />','\n\n'),'release_date':'2021-10-13','copyright':'(P) 2021 Sony Music Labels Inc.'})
            self.assertEqual(result['raw'].encode(),raw);self.assertEqual(result['descriptionLanguage'],'ja')
            self.assertEqual(self.call('metadata.fetch',dict(self.params,field='release_date'))['cacheOrigin'],'cache')
            self.assertEqual(result['meta']['copyright'],'(P) 2021 Sony Music Labels Inc.')
            client.catalog.assert_called_once_with(AID)
            self.assertEqual(self.lib.tracks.tracks(album='local')['album_meta']['meta'],{})
            save_meta(self.lib,'local',result['meta'],{'description':'qobuz','release_date':'qobuz','copyright':'qobuz'})
            client.catalog.return_value=response('')
            refreshed=self.call('metadata.fetch',dict(self.params,refresh=True))
            self.assertEqual(refreshed['meta'],{'release_date':'2021-10-13','copyright':'(P) 2021 Sony Music Labels Inc.'})
            self.assertEqual(self.call('metadata.fetch',self.params)['meta'],refreshed['meta']);self.assertEqual(client.catalog.call_count,2)
        self.call('provider.settings',{'provider':'qobuz','action':'settings.save','params':{'token':'new-token'}})
        self.state.set_enabled('qobuz_downloader',True)
        self.assertEqual(self.state.dispatch('qobuz_downloader','settings.get',{})['has_token'],True)
        self.assertEqual(self.state.services['qobuz_downloader'].connection.snapshot()['token'],'new-token')
        self.state.set_enabled('online_metadata_manager',False)
        self.assertEqual(self.lib.tracks.tracks(album='local')['album_meta']['sources']['description'],'qobuz')
        self.assertEqual(self.state.dispatch('qobuz_downloader','task.list',{}),[])

    def test_missing_credentials_point_to_plugin_management_without_network(self):
        self.state.set_enabled('qobuz_downloader',False)
        self.call('provider.settings',{'provider':'qobuz','action':'settings.save','params':{'token':''}})
        with patch('backend.extensions.catalog.qobuz.Client') as factory:
            for action,params in [('metadata.search',dict(self.params,keyword='TK')),('metadata.fetch',dict(self.params,refresh=True))]:
                with self.assertRaisesRegex(ValueError,'插件管理.*Qobuz 连接设置'):
                    self.call(action,params)
            factory.assert_not_called()

    def test_downloader_preview_writes_shared_cache_and_refresh_bypasses(self):
        with patch('backend.extensions.qobuz_downloader.service.Client') as factory:
            factory.return_value.__enter__.return_value.catalog.return_value=response()
            self.state.dispatch('qobuz_downloader','album.preview',{'target':AID})
        self.state.set_enabled('qobuz_downloader',False)
        with patch('backend.extensions.catalog.qobuz.Client') as factory:
            self.assertEqual(self.call('metadata.fetch',self.params)['cacheOrigin'],'cache');factory.assert_not_called()
        # Corruption is not a hit and another token cannot silently reuse this scope.
        cache=CatalogCache(self.lib.data);key=scope(CFG);self.assertEqual(cache.cached(AID,key)[1],response()[1])
        with cache.cache.db() as c:c.execute("UPDATE metadata_cache SET raw=? WHERE provider='qobuz' AND scope=?",(b'{}',key))
        with patch('backend.extensions.catalog.qobuz.Client') as factory:
            factory.return_value.__enter__.return_value.catalog.return_value=response()
            self.assertEqual(self.call('metadata.fetch',self.params)['cacheOrigin'],'online');factory.assert_called_once()
        self.call('provider.settings',{'provider':'qobuz','action':'settings.save','params':{'token':'other'}})
        with patch('backend.extensions.catalog.qobuz.Client') as factory:
            factory.return_value.__enter__.return_value.catalog.return_value=response('different')
            self.assertEqual(self.call('metadata.fetch',self.params)['meta']['description'],'different');factory.assert_called_once()
        self.call('provider.settings',{'provider':'qobuz','action':'settings.save','params':{'token':''}})
        with patch('backend.extensions.catalog.qobuz.Client') as factory:
            self.assertEqual(self.call('metadata.fetch',self.params)['cacheOrigin'],'cache');factory.assert_not_called()

    def test_historical_evidence_is_read_only_and_promoted(self):
        self.state.set_enabled('qobuz_downloader',False)
        cache=CatalogCache(self.lib.data);jobid='a'*32;dir=cache.tasks/jobid;path=dir/'.evidence'/(AID+'.json');path.parent.mkdir(parents=True)
        data,raw,ctx=response();path.write_bytes(raw);sidecar=path.with_suffix('.meta.json');sidecar.write_text(json.dumps(ctx));(dir/'task.json').write_text(json.dumps({'id':jobid,'album':{'id':AID}}))
        with patch('backend.extensions.catalog.qobuz.Client') as factory:
            self.assertEqual(self.call('metadata.fetch',self.params)['cacheOrigin'],'history');factory.assert_not_called()
        self.assertEqual(path.read_bytes(),raw);self.assertEqual(json.loads(sidecar.read_text()),ctx)
        self.assertEqual(cache.cached(AID,'history')[1],raw)
        # History remains usable after evidence is no longer available.
        path.unlink();sidecar.unlink()
        with patch('backend.extensions.catalog.qobuz.Client') as factory:
            self.assertEqual(self.call('metadata.fetch',self.params)['cacheOrigin'],'history');factory.assert_not_called()
            factory.return_value.__enter__.return_value.catalog.return_value=response('fresh')
            self.assertEqual(self.call('metadata.fetch',dict(self.params,refresh=True))['meta']['description'],'fresh');factory.assert_called_once()
        self.assertEqual(self.call('metadata.fetch',self.params)['cacheOrigin'],'cache')

    def test_conflicting_local_tags_do_not_identify_remote_album(self):
        with self.lib.database.connect() as c:c.execute('UPDATE tracks SET tags=? WHERE id=?',(json.dumps([['ALBUMID','other'],['COMMENT',URL]]),'1'))
        self.assertNotIn('qobuzId',self.call('metadata.context',{'albumId':'local','field':'description'})['native'])
        self.assertNotIn('qobuzId',self.call('metadata.context',{'albumId':'local','field':'identifiers'})['native'])
        with self.assertRaises(ValueError):self.call('metadata.fetch',dict(self.params,url='https://evil.example/album/'+AID))

    def test_search_and_get_api_parameters_and_complete_catalog(self):
        data,raw,ctx=response()
        client=Client.__new__(Client);client.config=CFG
        with patch.object(client,'api',return_value=({'albums':{'items':[data]}},b'',None)) as api:
            self.assertEqual(client.search('TK'),[data]);api.assert_called_once_with('catalog/search',method='GET',query='TK',limit=100,offset=0)
        with patch.object(client,'api',return_value=(data,raw,'ja')) as api:
            self.assertEqual(client.catalog(AID)[1],raw);api.assert_called_once_with('album/get',album_id=AID,offset=0,limit=500)
        data['tracks']['total']=2
        with self.assertRaises(ValueError):validate_catalog(AID,data)

    def test_genre_from_shared_cache_without_downloader(self):
        data,_,ctx=response()
        data['genre']={'name':'ロック','slug':'rock'}
        data['genres_list']=['Pop/Rock','Pop/Rock→Rock']
        raw=json.dumps(data,ensure_ascii=False).encode('utf-8')
        ctx['catalog_sha256']=hashlib.sha256(raw).hexdigest()
        with patch('backend.extensions.qobuz_downloader.service.Client') as factory:
            factory.return_value.__enter__.return_value.catalog.return_value=(data,raw,ctx)
            self.state.dispatch('qobuz_downloader','album.preview',{'target':AID})
        self.state.set_enabled('qobuz_downloader',False)
        with patch('backend.extensions.catalog.qobuz.Client') as factory:
            result=self.call('metadata.fetch',self.params)
            self.assertNotIn('genre',result['meta']);self.assertEqual(result['albumFieldResults']['genre']['status'],'unsupported')
            self.assertEqual(result['cacheOrigin'],'cache')
            self.assertEqual(result['raw'].encode(),raw)
            factory.assert_not_called()


class QobuzProviderIsolationTests(unittest.TestCase):
    def test_catalog_runs_without_downloader_code(self):
        import os
        import shutil
        import subprocess
        import sys
        # Fresh process and actual missing directory: cannot pass by cached imports.
        root = Path(__file__).resolve().parents[3]
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp)
            shutil.copytree(root/'backend',target/'backend',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
            shutil.copytree(root/'contracts',target/'contracts')
            shutil.rmtree(target/'backend/extensions/qobuz_downloader')
            code = """
import importlib.util
import tempfile
from pathlib import Path
from unittest.mock import patch
from backend.library.service import Library
from backend.extensions.online_metadata_manager.service import MetadataManager
from backend.extensions.album_organizer.service import AlbumOrganizer
from backend.extensions.catalog.identifiers import product_ref
from backend.extensions.qobuz_provider.product import qobuz_album_id
assert importlib.util.find_spec('backend.extensions.qobuz_downloader') is None
with tempfile.TemporaryDirectory() as directory:
    path=Path(directory)
    library=Library(path/'data',path/'config.json')
    with library.database.connect() as fixture_db: fixture_db.execute("INSERT OR IGNORE INTO library(id,name,path,enabled,position) VALUES(?,?,?,1,0)",('root','root',str(library.data.parent / 'fixture-root')))
    service=MetadataManager(library)
    organizer=AlbumOrganizer(library)
    qobuz=service.metadata.adapter('qobuz')
    qobuz.connection.save_settings({'app_id':'123456789','token':'fixture-token'})
    with patch('backend.extensions.catalog.qobuz.Client') as factory:
        factory.return_value.__enter__.return_value.search.return_value=[{'id':'abc','title':'Album','artist':{'name':'Artist'}}]
        assert qobuz.search('Album')[0]['catalog']=='abc'
    assert organizer.metadata.adapter('qobuz').connection.snapshot()['token']=='fixture-token'
    assert product_ref('qobuz','https://play.qobuz.com/album/abc',service.metadata.registry)==qobuz_album_id('abc')
"""
            run=subprocess.run([sys.executable,'-c',code],cwd=target,env={**os.environ,'PYTHONPATH':str(target)},capture_output=True,text=True,timeout=30)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)


class QobuzSearchTests(unittest.TestCase):
    @staticmethod
    def page(albums=(), tracks=(), artists=(), total=None):
        return {'albums': {'items': list(albums), 'total': len(albums) if total is None else total},
                'tracks': {'items': list(tracks), 'total': len(tracks)},
                'artists': {'items': list(artists), 'total': len(artists)}}

    @staticmethod
    def client():
        client = Client.__new__(Client)
        client.log = lambda _: None
        return client

    def test_catalog_track_album_recall_and_dedup(self):
        target = {'id':'v3dn54t2a69ic','title':'unravel','artist':{'name':'TK from 凛として時雨'}}
        wrong = {'id':'other','title':'unravel cover'}
        page = self.page([wrong], [{'id':123, 'title':'unravel (Acoustic Version)', 'album':target},
                                  {'id':456, 'album':wrong}])
        client = self.client()
        with patch.object(client, 'api', return_value=(page,b'',None)):
            hits = client.search('unravel (Acoustic Version)')
        self.assertEqual({h['id'] for h in hits}, {'other','v3dn54t2a69ic'})
        self.assertNotIn('123', [h['id'] for h in hits])

    def test_local_artist_releases_recall_missing_titles_and_pagination(self):
        cases = [('MYTH & ROID','NOX LUX(English Version)','NOX LUX（English Version）','k550024t3j4kc',7660031),
                 ('『ユイカ』','17さいのうた。','17さいのうた。','stodkoyiysv3b',7724635)]
        for artist,title,remote,aid,artist_id in cases:
            with self.subTest(title=title):
                client=self.client()
                wrong={'id':'wrong','title':'Unrelated'}
                release={'id':aid,'title':remote,'artist':{'name':{'display':artist}}, 'tracks_count':1,
                         'audio_info':{'maximum_bit_depth':24,'maximum_sampling_rate':48},
                         'dates':{'original':'2024-12-02'},
                         'tracks':{'items':[{'id':319209345,'title':remote}], 'has_more':False}}
                responses=[self.page([wrong]), {'artists':{'items':[{'id':artist_id,'name':artist}]}},
                           {'items':[wrong], 'has_more':True}, {'items':[release], 'has_more':False}]
                with patch.object(client,'api',side_effect=[(p,b'',None) for p in responses]) as api:
                    hits=client.search(title,artist=artist,title=title)
                self.assertEqual([h['id'] for h in hits],[aid,'wrong'])
                self.assertEqual(hits[0]['artist']['name'],artist)
                self.assertEqual(hits[0]['maximum_sampling_rate'],48)
                self.assertEqual(hits[0]['release_date_original'],'2024-12-02')
                self.assertNotIn('tracks',hits[0]);self.assertNotIn('319209345',[h['id'] for h in hits])
                self.assertEqual(api.call_args_list[-1].kwargs['offset'],1)
                self.assertEqual(api.call_args_list[-1].args[0],'artist/getReleasesList')

    def test_explicit_artist_search_uses_catalog_artist_and_all_releases(self):
        artist='TK from 凛として時雨'; target={'id':'v3dn54t2a69ic','title':'unravel','artist':{'name':{'display':artist}}}
        client=self.client(); responses=[self.page(artists=[{'id':3562817,'name':artist}]),{'items':[target],'has_more':False}]
        with patch.object(client,'api',side_effect=[(p,b'',None) for p in responses]) as api:
            self.assertEqual(client.search(artist)[0]['id'],target['id'])
        self.assertEqual(api.call_count,2)
        self.assertEqual(api.call_args_list[1].kwargs['artist_id'],3562817)

    def test_catalog_pages_and_duplicate_page_stop(self):
        client=self.client(); first=self.page([{'id':'first','title':'First'}],total=301)
        second=self.page([{'id':'second','title':'Second'}],total=301)
        with patch.object(client,'api',side_effect=[(p,b'',None) for p in [first,second,second]]) as api:
            hits=client.search('Album')
        self.assertEqual([h['id'] for h in hits],['first','second'])
        self.assertEqual([c.kwargs['offset'] for c in api.call_args_list],[0,100,200])

    def test_combined_keyword_preserves_manual_query_and_local_title(self):
        client=self.client(); artist='MYTH & ROID'; title='NOX LUX(English Version)'
        release={'id':'k550024t3j4kc','title':'NOX LUX（English Version）','artist':{'name':{'display':artist}}}
        responses=[self.page(), {'artists':{'items':[{'id':7660031,'name':artist}]}}, {'items':[release],'has_more':False}]
        with patch.object(client,'api',side_effect=[(p,b'',None) for p in responses]) as api:
            hits=client.search(artist+' '+title,artist=artist,title=title)
        self.assertEqual([h['id'] for h in hits],[release['id']])
        self.assertEqual(api.call_args_list[0].kwargs['query'],artist+' '+title)

    def test_optional_artist_failure_preserves_direct_candidates(self):
        client = self.client()
        album = {'id':'direct','title':'Album'}
        with patch.object(client,'api',side_effect=[(self.page([album]),b'',None),ProviderError('artist unavailable')]):
            self.assertEqual(client.search('Album',artist='Artist',title='Album'),[album])
        with patch.object(client,'api',side_effect=[(self.page(),b'',None),ProviderError('artist unavailable')]):
            with self.assertRaises(ProviderError):
                client.search('Album',artist='Artist',title='Album')

    def test_track_candidate_later_album_page_retains_returned_evidence(self):
        client = self.client()
        data,_,_ = response()
        first = self.page(tracks=[{'id':12,'album':{'id':AID,'title':data['title']}}],total=101)
        second = self.page([data],total=101)
        with patch.object(client,'api',side_effect=[(first,b'',None),(second,b'',None)]):
            hits=client.search('Album')
        self.assertEqual(hits,[data])

    def test_local_title_wins_over_unrelated_artist_with_same_name(self):
        client=self.client(); release={'id':'correct','title':'HIKARI','artist':{'name':'内田真礼'}}
        responses=[self.page(artists=[{'id':99,'name':'HIKARI'}]),
                   {'artists':{'items':[{'id':11,'name':'内田真礼'}]}}, {'items':[release],'has_more':False}]
        with patch.object(client,'api',side_effect=[(p,b'',None) for p in responses]) as api:
            self.assertEqual(client.search('HIKARI',artist='内田真礼',title='HIKARI'),[release])
        self.assertEqual(api.call_args_list[-1].kwargs['artist_id'],11)
