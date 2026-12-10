import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.extensions.catalog.registry import registry_for
from backend.extensions.catalog.identifiers import links_for, normalize_links
from backend.library import Library
from backend.album_meta import save_meta, relocate_meta
from backend.metadata_cache import MetadataCache
from backend.extensions.catalog.identifiers import cache_key

from backend.extensions.metadata_manager.service import MetadataManager
from backend.extensions.qobuz_provider.catalog_cache import CatalogCache
from migrate_metadata_cache import migrate


AID = 'n41jgqoxa3swa'
MORA_URL = 'https://mora.jp/package/43000074/TCJPR0000393903/'
APPLE_URL = 'https://music.apple.com/jp/album/test/123'


def apple_raw():
    return json.dumps({'data':[{'id':'123','type':'albums','attributes':{'url':APPLE_URL,'name':'Album','artistName':'Artist','trackCount':1,'copyright':'℗ 2025 Label'},'relationships':{'tracks':{'data':[{'id':'321','type':'songs','attributes':{'name':'Song','composerName':'鎖那 & 岸田勇気','discNumber':1,'trackNumber':1,'durationInMillis':100000}}]}}}]},ensure_ascii=False).encode()


def qobuz_raw():
    raw=json.dumps({'id':AID,'title':'Album','artist':{'name':'Artist'},'tracks_count':1,'tracks':{'items':[{'id':12,'title':'Song','track_number':1,'media_number':1,'streamable':True}], 'total':1},'streamable':True},ensure_ascii=False).encode()
    ctx={'album_id':AID,'app_id':'test','http_status':200,'catalog_sha256':hashlib.sha256(raw).hexdigest(),'retrieved_at_utc':'2026-12-07T00:00:00+00:00'}
    return raw,ctx


class MigrationTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.data=Path(temp.name)/'data'
        self.lib=Library(self.data,self.data/'config.json')
        with self.lib.db() as c:
            self.lib.index_track(c,dict(id='song',root='root',rel='song.flac',album_id='local',artist='Artist',albumartist='Artist',album='Album',title='Song',disc=1,track=1,available=1,duration=100,tags='[]',search='Song'))
        self.old=self.data/'metadata_cache'

    def write(self,rel,raw):
        p=self.old/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);return p

    def test_migration_copies_all_formats_and_preserves_evidence_and_user_data(self):
        # Simulate the exact v158 schema without the two new tables.
        save_meta(self.lib,'local',{'copyright':'existing'},{'copyright':'manual'})
        with self.lib.db() as c:
            c.execute('DROP TABLE metadata_cache')
        apple=apple_raw(); english=b'{"data":[{"id":"123","type":"albums","attributes":{"genreNames":["Rock"]}}]}'
        mora='moraCallback({"title":"Album","trackList":[{"composer":"鎖那","trackNo":1}]});'.encode()
        qobuz,ctx=qobuz_raw(); qscope='a'*64
        self.write('apple/jp/123.json',apple);self.write('apple/jp/en-US/123.json',english)
        self.write('mora/'+cache_key('mora',MORA_URL)[1]+'.jsonp',mora)
        for scope in (qscope,'history'):
            self.write('qobuz/'+scope+'/'+AID+'.json',qobuz)
            self.write('qobuz/'+scope+'/'+AID+'.meta.json',json.dumps(ctx).encode())
        evidence=self.data/'extensions/qobuz/tasks/job/.evidence'/f'{AID}.json';evidence.parent.mkdir(parents=True);evidence.write_bytes(b'untouched evidence')
        self.assertEqual(migrate(self.data),(5,0))
        cache=MetadataCache(self.data)
        self.assertEqual(cache.load(*cache_key('apple',APPLE_URL))[0],apple)
        self.assertEqual(cache.load('apple','123','jp','en-US')[0],english)
        self.assertEqual(cache.load(*cache_key('mora',MORA_URL))[0],mora)
        self.assertEqual(cache.load('qobuz',AID,qscope,''),(qobuz,ctx))
        self.assertEqual(CatalogCache(self.data).cached(AID,'history')[1],qobuz)
        self.assertEqual(evidence.read_bytes(),b'untouched evidence')
        self.assertFalse(self.old.exists());self.assertEqual(len(list(self.data.glob('metadata_cache.pre-v159.*'))),1)
        self.assertEqual(self.lib.tracks(album='local')['album_meta']['meta'],{'copyright':'existing'})
        self.assertEqual(migrate(self.data),(0,0))

    def test_corrupt_legacy_row_rolls_back_and_keeps_files(self):
        self.write('apple/jp/123.json',apple_raw())
        broken=self.write('mora/'+'b'*32+'.jsonp',b'bad')
        with self.assertRaises(ValueError):migrate(self.data)
        with self.lib.db() as c:self.assertEqual(c.execute('SELECT count(*) FROM metadata_cache').fetchone()[0],0)
        self.assertTrue(broken.is_file())
        self.assertEqual(len(list(self.data.glob('metadata_cache.pre-v159.*'))),0)

    def test_links_are_confirmed_atomic_reused_after_restart_and_relocated(self):
        svc=MetadataManager(self.lib);self.addCleanup(svc.close)
        raw=apple_raw()
        params={'albumId':'local','provider':'apple','url':APPLE_URL,'field':'copyright'}
        with patch.object(svc.metadata.apple.client,'catalog',return_value=json.loads(raw)) as network:
            candidate=svc.fetch_metadata(params);network.assert_called_once()
        self.assertEqual(svc.metadata_context(params)['links'],{})
        save_meta(self.lib,'local',candidate['meta'],{'copyright':'apple'},identifier_changes=normalize_links({'apple':candidate['url'],'mora':MORA_URL+'?test=1'}, registry_for(self.lib.data)))
        self.lib=Library(self.data,self.data/'config.json');svc2=MetadataManager(self.lib);self.addCleanup(svc2.close)
        links=svc2.metadata_context(params)['links'];self.assertEqual(links,{'apple':'123','mora':MORA_URL})
        profile=svc2.get_settings({})['profile'];profile['track']['composer']=['apple'];svc2.save_settings({'profile':profile})
        with patch.object(svc2.metadata.apple.client,'catalog',side_effect=AssertionError('network forbidden')):
            again=svc2.fetch_metadata(dict(params,url=links['apple'],field='composer'))
            self.assertEqual(again['cacheOrigin'],'cache');self.assertEqual(again['trackCredits'][0]['composer'],['鎖那','岸田勇気'])
        with self.assertRaises(ValueError):save_meta(self.lib,'local',{}, {},identifier_changes=normalize_links({'apple':'456','mora':'https://evil.test/package/a/b/'}, registry_for(self.lib.data)))
        with self.lib.db() as c:self.assertEqual(links_for(c,'local', registry_for(self.lib.data)),links)
        save_meta(self.lib,'local',{}, {}) # clear metadata but not links
        with self.lib.db() as c:
            c.execute("UPDATE tracks SET album_id='new' WHERE id='song'");relocate_meta(c,{'local':{'new'}})
            self.assertEqual(links_for(c,'local', registry_for(self.lib.data)),{});self.assertEqual(links_for(c,'new', registry_for(self.lib.data)),links)
